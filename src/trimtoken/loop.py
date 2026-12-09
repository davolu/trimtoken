"""Spec, compile, local-model, test, and fix loop.

Claude writes a short spec. The language backend compiles it. Logic lines go
to the local model. On a test failure Claude edits the spec, for up to two
rounds. After that, Claude may rewrite the one failing unit, named by its
qualified Class.method (or function) name.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from trimtoken.architect import CallRecord, Spend, spend_of
from trimtoken.edits import apply_spec_edits, extract_yaml_block, map_unit_names, parse_unit_blocks
from trimtoken.errors import BudgetExceeded, TrimTokenError
from trimtoken.languages.base import LanguageBackend, TestResult
from trimtoken.redact import redact


@dataclass
class BuildResult:
    arm: str
    language: str
    model: str
    files: dict[str, str] | None
    spec: str
    problems: list[str]
    tests_passed: int | None
    tests_total: int | None
    fix_rounds: int
    last_resort_units: list[str]
    stopped: str
    spend: Spend
    calls: list[CallRecord]
    log: list[str] = field(default_factory=list)
    local_units: int = 0
    local_characters: int = 0
    failing: list[str] = field(default_factory=list)
    error: str = ""
    replies: list[dict[str, str]] = field(default_factory=list)


UNVERIFIED = (
    "Unverified: no tests were supplied, so this build was not checked. "
    "Pass --tests so failures can drive the fix loop."
)


def _failure_text(problems: list[str], output: str) -> str:
    from trimtoken.testing import trim_output

    head = ("COMPILER PROBLEMS:\n" + "\n".join(problems) + "\n\n") if problems else ""
    tail = ("PYTEST OUTPUT:\n" + trim_output(output)) if output else ""
    return head + tail


def _generated_block(generated: dict[str, str]) -> str:
    if not generated:
        return ""
    blocks = "\n\n".join(f"```python\n{code}```" for code in generated.values())
    return "# CODE THE SMALL MODEL WROTE FOR YOUR LOGIC LINES\n" + blocks + "\n\n"


class _Memo:
    """Reuse a logic unit's source inside one build. Sampling is temperature 0."""

    def __init__(self, write_unit):
        self.write_unit = write_unit
        self._cache: dict[str, str] = {}

    def __call__(self, unit_spec: dict) -> str:
        key = json.dumps(unit_spec, sort_keys=True, ensure_ascii=False)
        if key not in self._cache:
            self._cache[key] = self.write_unit(unit_spec)
        return self._cache[key]


def full_spec_in_reply(current_spec: str, reply: str) -> str | None:
    """Return a complete CSPEC if the fix reply is a whole fenced spec, not edits.

    Only a fenced block that names an architecture counts. Returns None when the
    reply has no such block or the block is the same spec as before.
    """
    for match in re.finditer(r"```(?:ya?ml)?[ \t]*\n(.*?)```", reply, re.S):
        body = match.group(1)
        if not re.search(r"^architecture:\s*\S+", body, re.M):
            continue
        candidate = body.rstrip() + "\n"
        if candidate.strip() == current_spec.strip():
            return None
        return candidate
    return None


def run_spec_build(
    backend: LanguageBackend,
    architect,
    write_unit,
    brief: str,
    tests: dict[str, str] | None,
    model: str,
    max_fix_rounds: int | None = None,
) -> BuildResult:
    """Run the spec-only builder. ``architect`` and ``write_unit`` are injectable."""
    rounds_limit = backend.default_fix_rounds() if max_fix_rounds is None else max_fix_rounds
    memo = _Memo(write_unit)
    spec = ""
    files: dict[str, str] | None = None
    problems: list[str] = []
    generated: dict[str, str] = {}
    tests_passed = None
    tests_total = backend.count_tests(tests) if tests else None
    fix_rounds = 0
    last_resort_units: list[str] = []
    failing: list[str] = []
    stopped = "gave_up"
    error = ""
    log: list[str] = []
    overrides: dict[str, str] = {}
    last_resort_done = False
    spec_fixes_stopped = False
    replies: list[dict[str, str]] = []

    def finish() -> BuildResult:
        calls = list(architect.calls)
        return BuildResult(
            arm="spec",
            language=backend.language_id,
            model=model,
            files=files,
            spec=spec,
            problems=list(problems),
            tests_passed=tests_passed,
            tests_total=tests_total,
            fix_rounds=fix_rounds,
            last_resort_units=list(last_resort_units),
            stopped=stopped,
            spend=spend_of(calls) if not hasattr(architect, "totals") else architect.totals(),
            calls=calls,
            log=log,
            local_units=len(generated),
            local_characters=sum(len(code) for code in generated.values()),
            failing=list(failing),
            error=error,
            replies=[{"label": item["label"], "text": redact(item["text"])} for item in replies],
        )

    try:
        text, _record = architect.complete(
            label="spec",
            system=backend.spec_system(),
            messages=[{"role": "user", "content": backend.spec_user(brief)}],
            max_tokens=backend.spec_max_tokens(),
        )
        spec = extract_yaml_block(text)
        log.append(f"spec: {len(spec.splitlines())} lines")

        def absorb(filled) -> None:
            nonlocal files, problems, generated
            files, problems, generated = filled.files, list(filled.problems), filled.generated
            for note in filled.notes:
                log.append(note)

        def ask_for_fix(fails: str) -> None:
            nonlocal spec, fix_rounds, spec_fixes_stopped
            fix_rounds += 1
            reply, _record = architect.complete(
                label=f"fix{fix_rounds}",
                system=backend.fix_system(),
                messages=[
                    {
                        "role": "user",
                        "content": backend.fix_user(brief, spec, _generated_block(generated), fails),
                    }
                ],
                max_tokens=backend.spec_max_tokens(),
            )
            replies.append({"label": f"fix{fix_rounds}", "text": reply})
            spec, applied, missed = apply_spec_edits(spec, reply)
            how = "search/replace"
            if applied == 0 and missed == 0:
                replacement = full_spec_in_reply(spec, reply)
                if replacement is not None:
                    spec = replacement
                    applied = 1
                    how = "full spec in the reply"
            log.append(f"fix {fix_rounds}: edits applied {applied}, missed {missed}" + (f" ({how})" if applied else ""))
            if applied == 0:
                spec_fixes_stopped = True
                reason = (
                    "no SEARCH/REPLACE block and no full spec found in the reply"
                    if missed == 0
                    else "the SEARCH text did not match the current spec"
                )
                log.append(
                    f"fix {fix_rounds} applied 0 edits: {reason}. "
                    + (
                        "Skipping further spec-fix rounds and going to the last resort."
                        if tests
                        else "Skipping further spec-fix rounds."
                    )
                )

        if not tests:
            while True:
                absorb(backend.compile_and_fill(spec, overrides, memo))
                if files and not problems:
                    stopped = "unverified"
                    log.append(UNVERIFIED)
                    return finish()
                if problems:
                    log.append("problems: " + "; ".join(problems))
                if not files or fix_rounds >= rounds_limit or spec_fixes_stopped:
                    stopped = "unverified" if files else "error"
                    if files:
                        log.append(UNVERIFIED)
                    return finish()
                ask_for_fix(_failure_text(problems, ""))

        while True:
            filled = backend.compile_and_fill(spec, overrides, memo)
            files, units, problems, generated = filled.files, filled.units, list(filled.problems), filled.generated
            for note in filled.notes:
                log.append(note)
            if files:
                result = backend.run_tests(files, tests, tests_total or 0)
            else:
                result = TestResult(0, 0, 0, tests_total or 0, "", False)
            tests_passed = result.passed
            failing = backend.failing_names(result.output) if result.output else []
            log.append(
                f"round {fix_rounds}: tests {result.passed}/{result.total} "
                f"failing {failing} problems {len(problems)}"
            )
            if files and result.passed == result.total and not problems:
                stopped = "passed"
                break
            fails = _failure_text(problems, result.output)
            if fix_rounds < rounds_limit and not spec_fixes_stopped:
                ask_for_fix(fails)
                continue
            if last_resort_done or not files:
                stopped = "gave_up"
                break
            blamed = backend.blame(result.output, files, units)
            problem_text = "\n".join(problems)
            labels = []
            candidates = []
            for unit in units:
                if unit.get("author") != "v2":
                    continue
                label = backend.unit_label(unit)
                if label in blamed or (not blamed and label in problem_text):
                    candidates.append(unit)
                    labels.append(label)
            last_resort_done = True
            log.append(f"last resort blamed {blamed}")
            if not candidates:
                stopped = "gave_up"
                log.append("last resort: no logic unit to rewrite")
                break
            imports = sorted({line for unit in candidates for line in unit["spec"]["module_imports"]})
            described = "\n".join(
                f"- {backend.unit_label(unit)}: def {unit['sig'].strip()}  "
                f"({'method of ' + unit['owner'] if unit['kind'] == 'method' else 'module function'}): {unit['logic']}"
                for unit in candidates
            )
            reply, _record = architect.complete(
                label="last_resort",
                system=backend.last_system("; ".join(imports)),
                messages=[{"role": "user", "content": backend.last_user(brief, described, fails)}],
                max_tokens=backend.spec_max_tokens(),
            )
            replies.append({"label": "last_resort", "text": reply})
            mapped = map_unit_names(parse_unit_blocks(reply), labels)
            overrides = {name: code for name, code in mapped.items() if name in set(labels)}
            last_resort_units = sorted(overrides)
            log.append(f"last resort rewrote {last_resort_units}")
    except BudgetExceeded as exc:
        stopped = "budget"
        error = str(exc)
        log.append(error)
    except TrimTokenError as exc:
        stopped = "error"
        error = redact(str(exc))
        log.append(error)
    return finish()
