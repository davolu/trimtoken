"""Claude-alone baseline: Claude writes the project and edits the code after test failures."""

from __future__ import annotations

from trimtoken.architect import spend_of
from trimtoken.edits import apply_file_edits
from trimtoken.errors import BudgetExceeded, TrimTokenError
from trimtoken.languages.base import LanguageBackend
from trimtoken.loop import BuildResult
from trimtoken.redact import redact


def run_alone(
    backend: LanguageBackend,
    architect,
    brief: str,
    tests: dict[str, str],
    model: str,
    max_fix_rounds: int | None = None,
) -> BuildResult:
    """Write the whole project with Claude, then up to two code fix rounds.

    The conversation is kept, matching the measured baseline: each fix call
    sees the brief, the earlier code, and the pytest output.
    """
    rounds_limit = backend.default_fix_rounds() if max_fix_rounds is None else max_fix_rounds
    messages = [{"role": "user", "content": brief}]
    files: dict[str, str] | None = None
    tests_passed = None
    tests_total = backend.count_tests(tests)
    fix_rounds = 0
    failing: list[str] = []
    stopped = "gave_up"
    error = ""
    log: list[str] = []
    try:
        text, _record = architect.complete(
            label="write",
            system=backend.alone_system(),
            messages=messages,
            max_tokens=backend.alone_max_tokens(),
        )
        messages.append({"role": "assistant", "content": text})
        files, missed = apply_file_edits({}, text)
        if missed:
            log.append(f"write: {missed} edits did not apply")
        result = backend.run_tests(files, tests, tests_total)
        tests_passed = result.passed
        failing = backend.failing_names(result.output)
        log.append(f"round 0: tests {result.passed}/{result.total} failing {failing}")
        while result.passed < result.total and fix_rounds < rounds_limit:
            fix_rounds += 1
            messages.append({"role": "user", "content": backend.alone_fix_user(result.output)})
            text, _record = architect.complete(
                label=f"fix{fix_rounds}",
                system=backend.alone_system(),
                messages=messages,
                max_tokens=backend.alone_max_tokens(),
            )
            messages.append({"role": "assistant", "content": text})
            files, missed = apply_file_edits(files or {}, text)
            log.append(f"fix {fix_rounds}: missed edits {missed}")
            result = backend.run_tests(files, tests, tests_total)
            tests_passed = result.passed
            failing = backend.failing_names(result.output)
            log.append(f"round {fix_rounds}: tests {result.passed}/{result.total} failing {failing}")
        stopped = "passed" if files and tests_passed == tests_total else "gave_up"
    except BudgetExceeded as exc:
        stopped = "budget"
        error = str(exc)
        log.append(error)
    except TrimTokenError as exc:
        stopped = "error"
        error = redact(str(exc))
        log.append(error)
    calls = list(architect.calls)
    return BuildResult(
        arm="alone",
        language=backend.language_id,
        model=model,
        files=files,
        spec="",
        problems=[],
        tests_passed=tests_passed,
        tests_total=tests_total,
        fix_rounds=fix_rounds,
        last_resort_units=[],
        stopped=stopped,
        spend=architect.totals() if hasattr(architect, "totals") else spend_of(calls),
        calls=calls,
        log=log,
        failing=failing,
        error=error,
    )
