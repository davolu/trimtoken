"""``trimtoken new``: one sentence in, a brief, starter tests and a built project out."""

from __future__ import annotations

import os
import re
import shlex
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

from trimtoken.architect import ClaudeArchitect, require_api_key
from trimtoken.errors import BudgetExceeded, TrimTokenError
from trimtoken.expand import SUPPORTED, Expansion, expand_request
from trimtoken.pricing import SpendLedger, load_prices
from trimtoken.redact import redact
from trimtoken.savings import format_usd
from trimtoken.service import perform_build

_STOP = {
    "a", "an", "the", "me", "my", "build", "make", "create", "write", "please", "for", "with", "and",
    "of", "in", "to", "backend", "style", "small", "some", "that", "using",
}


def slug_for(request: str) -> str:
    words = [w for w in re.findall(r"[a-z0-9]+", request.lower()) if w not in _STOP]
    return "-".join(words[:4]) or "project"


def default_out(request: str) -> Path:
    return Path(f"trimtoken-{slug_for(request)}")


@dataclass
class NewOutcome:
    expansion: Expansion | None
    out: Path
    brief_path: Path | None = None
    tests_dir: Path | None = None
    built: bool = False
    declined: bool = False
    exit_code: int = 0
    meter: str = ""
    result: object = None
    expansion_cost: float = 0.0
    messages: list[str] = field(default_factory=list)


def write_inputs(out: Path, request: str, expansion: Expansion) -> tuple[Path, Path]:
    out.mkdir(parents=True, exist_ok=True)
    brief_path = out / "brief.md"
    brief_path.write_text(expansion.brief, encoding="utf-8")
    tests_dir = out / "tests"
    tests_dir.mkdir(parents=True, exist_ok=True)
    for name, source in expansion.tests.items():
        path = tests_dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(source, encoding="utf-8")
    (out / "trimtoken-request.txt").write_text(request.strip() + "\n", encoding="utf-8")
    return brief_path, tests_dir


def read_tests(tests_dir: Path) -> dict[str, str]:
    tests = {}
    if tests_dir.is_dir():
        for item in sorted(tests_dir.rglob("*.py")):
            if item.name == "__init__.py":
                continue
            tests[item.relative_to(tests_dir).as_posix()] = item.read_text(encoding="utf-8")
    return tests


def open_editor(path: Path) -> None:
    import shutil

    candidates = [os.environ.get("VISUAL"), os.environ.get("EDITOR")]
    candidates += ["notepad"] if os.name == "nt" else ["nano", "vi", "vim"]
    for editor in candidates:
        if not editor:
            continue
        parts = shlex.split(editor)
        if parts and shutil.which(parts[0]):
            subprocess.call(parts + [str(path)])
            return
    print(f"No editor found. Set $EDITOR, or edit {path} yourself before answering y.", file=sys.stderr)


def confirm_build(brief_path: Path, *, stdin=None, stdout=None, editor=open_editor) -> bool:
    """Ask 'Build now? [Y/n/e=edit]'. Edit opens the editor on the brief and asks again."""
    stdin = stdin or sys.stdin
    stdout = stdout or sys.stdout
    while True:
        stdout.write("Build now? [Y/n/e=edit] ")
        stdout.flush()
        answer = stdin.readline()
        if answer == "":
            return False
        choice = answer.strip().lower()
        if choice in ("", "y", "yes"):
            return True
        if choice in ("n", "no"):
            return False
        if choice in ("e", "edit"):
            editor(brief_path)
            continue
        stdout.write("Please answer y, n or e.\n")


def run_new(
    request: str,
    *,
    model: str = "sonnet",
    out: str | Path | None = None,
    yes: bool = False,
    cap: float | None = None,
    prices_path: str | None = None,
    language: str = "python",
    max_fix_rounds: int | None = None,
    threads: int = 8,
    gguf: str | None = None,
    hf_repo: str | None = None,
    hf_file: str | None = None,
    model_sha256: str | None = None,
    cache: str | Path | None = None,
    architect_factory=None,
    write_unit=None,
    interactive: bool | None = None,
    confirm=confirm_build,
    stdin=None,
    stdout=None,
) -> NewOutcome:
    """Expand ``request``, save the brief and tests, confirm, then run the normal build."""
    stdout = stdout or sys.stdout
    if not request or not request.strip():
        raise TrimTokenError("Give a one-sentence request, for example: trimtoken new \"build me a bike shop backend\"")
    out_dir = Path(out) if out else default_out(request)
    if language != "python":
        outcome = NewOutcome(expansion=None, out=out_dir, exit_code=1)
        outcome.messages.append(
            f"TrimToken cannot build a {language} project yet: only the python backend is implemented. "
            "No Claude call was made."
        )
        return outcome

    prices = load_prices(prices_path)
    model_id = prices.resolve(model)
    ledger = SpendLedger(cap)
    if architect_factory is None:
        require_api_key()

        def architect_factory(mid, price_table, spend_ledger):
            return ClaudeArchitect(mid, price_table, spend_ledger)

    architect = architect_factory(model_id, prices, ledger)

    def same_architect(_mid, _prices, _ledger):
        return architect

    expansion = expand_request(architect, request)
    outcome = NewOutcome(expansion=expansion, out=out_dir)
    outcome.expansion_cost = expansion.call.cost_usd if expansion.call else 0.0

    if not expansion.supported:
        outcome.exit_code = 1
        if expansion.call is not None:
            out_dir.mkdir(parents=True, exist_ok=True)
            (out_dir / "trimtoken-expansion-reply.txt").write_text(redact(expansion.raw_reply), encoding="utf-8")
        outcome.messages.append("TrimToken cannot build this request.")
        outcome.messages.append(expansion.reason.strip())
        outcome.messages.append(SUPPORTED)
        outcome.messages.append(
            f"The expansion call cost {format_usd(outcome.expansion_cost)}. Nothing was built."
        )
        return outcome

    brief_path, tests_dir = write_inputs(out_dir, request, expansion)
    outcome.brief_path = brief_path
    outcome.tests_dir = tests_dir
    stdout.write(f"Wrote the brief to {brief_path}\n")
    if expansion.tests:
        stdout.write(f"Wrote {len(expansion.tests)} starter test file(s) to {tests_dir}\n")
    for problem in expansion.problems:
        stdout.write(f"Note: {problem}\n")
    stdout.write(f"Expansion call: {format_usd(outcome.expansion_cost)} ({expansion.architecture} architecture)\n\n")
    stdout.write(expansion.brief.rstrip() + "\n\n")

    if yes:
        proceed = True
    else:
        if interactive is None:
            interactive = bool(getattr(stdin or sys.stdin, "isatty", lambda: False)())
        if not interactive:
            proceed = False
            outcome.messages.append(
                "Not building: there is no terminal to ask 'Build now?'. Edit the brief if you like, then run "
                f"`trimtoken build {brief_path} --model {model} --out {out_dir} --tests {tests_dir}`, "
                "or rerun with --yes."
            )
        else:
            proceed = confirm(brief_path, stdin=stdin, stdout=stdout)
    if not proceed:
        outcome.declined = True
        if not outcome.messages:
            outcome.messages.append(
                f"Not building. The brief is in {brief_path} and the starter tests are in {tests_dir}."
            )
        return outcome

    brief = brief_path.read_text(encoding="utf-8")
    tests = read_tests(tests_dir)
    report_extra = {
        "request": request.strip(),
        "expansion": {
            "architecture": expansion.architecture,
            "cost_usd": outcome.expansion_cost,
            "reply": redact(expansion.raw_reply),
            "test_files_from_claude": expansion.claude_test_files,
            "test_files_from_template": sorted(set(expansion.tests) - set(expansion.claude_test_files)),
        },
    }
    result, _estimate, meter = perform_build(
        brief=brief,
        model=model,
        language=language,
        tests=tests or None,
        out=out_dir,
        cap=cap,
        prices_path=prices_path,
        gguf=gguf,
        hf_repo=hf_repo,
        hf_file=hf_file,
        model_sha256=model_sha256,
        threads=threads,
        max_fix_rounds=max_fix_rounds,
        cache=cache,
        architect_factory=same_architect,
        write_unit=write_unit,
        ledger=ledger,
        alone_request=request.strip(),
        report_extra=report_extra,
    )
    outcome.built = True
    outcome.result = result
    outcome.meter = meter + (
        "\n\nNote for `trimtoken new`: the measured Claude spend includes the expansion call, which wrote the brief"
        + (", the test data" if expansion.test_data else "")
        + (" and " if expansion.test_data and expansion.claude_test_files else "")
        + ("the extras tests" if expansion.claude_test_files else "")
        + ". The Claude-alone estimate prices one call that writes only the project source from the one-sentence "
        "request, so it does not include writing a brief or tests."
    )
    if result.stopped == "budget":
        outcome.exit_code = 2
    elif result.stopped == "passed" and result.files:
        outcome.exit_code = 0
    else:
        outcome.exit_code = 1
    return outcome
