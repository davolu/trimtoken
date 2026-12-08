"""Python language backend: templates, pytest, and the pycodegen prompt format."""

from __future__ import annotations

import ast
import re

from trimtoken.languages.base import CodegenSettings, FillResult, LanguageBackend, LocalModelSpec, TestResult
from trimtoken.languages.python import compiler
from trimtoken.languages.python.blame import failing_test_names, select_failing_units, unit_label
from trimtoken.languages.python.infer import check_unit, extract_code, messages, only_unit, unit_name
from trimtoken.languages.python import prompts
from trimtoken.languages.python.staticcheck import audit_project
from trimtoken.testing import execute_tests, python_executable

DEFAULT_REPO = "davolu/pycodegen-fn-0.5b-v3"
DEFAULT_FILE = "pycodegen-fn-0.5b-v3-q4_k_m.gguf"
# sha256 of pycodegen-fn-0.5b-v3-q4_k_m.gguf recorded with the fresh benchmark freeze.
DEFAULT_SHA256 = "221d8e862da428ab8a19fe1bda6f792e272b9f85a1feb25cf4d8e911c9a64788"

ARCHITECTURES = ("layered", "cqrs", "hexagonal")


class PythonBackend(LanguageBackend):
    language_id = "python"
    display_name = "Python"

    def spec_format(self) -> str:
        return prompts.spec_format()

    def local_model(self) -> LocalModelSpec:
        return LocalModelSpec(repo=DEFAULT_REPO, filename=DEFAULT_FILE, sha256=DEFAULT_SHA256)

    def codegen_settings(self) -> CodegenSettings:
        return CodegenSettings(
            temperature=0.0,
            repeat_penalty=1.1,
            max_new_tokens=1024,
            context_tokens=4096,
            retries=0,
        )

    def codegen_messages(self, unit_spec: dict) -> list[dict]:
        return messages(unit_spec)

    def extract_unit(self, raw: str, unit_spec: dict) -> str:
        name = unit_name(unit_spec["unit"])
        return only_unit(extract_code(raw), name)

    def check_unit(self, unit_spec: dict, code: str) -> dict:
        return check_unit(unit_spec, code)

    def compile_and_fill(self, spec_text: str, overrides: dict[str, str], write_unit) -> FillResult:
        try:
            spec = compiler.parse(spec_text)
            files, units = compiler.compile_spec(spec)
            problems = list(spec.get("_problems") or [])
        except Exception as exc:
            return FillResult(
                None,
                [],
                [f"CSPEC could not be compiled: {type(exc).__name__}: {exc}"],
                {},
            )
        codes: dict[str, str] = {}
        generated: dict[str, str] = {}
        for unit in units:
            if unit.get("author") != "v2":
                continue
            label = unit_label(unit)
            if label in overrides:
                unit["author"] = "claude"
                codes[unit["id"]] = overrides[label]
                continue
            code = write_unit(unit["spec"])
            codes[unit["id"]] = code
            generated[label] = code
        filled = compiler.fill(files, units, codes)
        fixed, notes, extra = audit_project(filled)
        return FillResult(fixed, units, problems + extra, generated, notes)

    def test_command(self) -> list[str]:
        return [
            python_executable(),
            "-m",
            "pytest",
            "-q",
            "--tb=short",
            "-p",
            "no:cacheprovider",
            "-W",
            "ignore",
        ]

    def count_tests(self, tests: dict[str, str]) -> int:
        total = 0
        for source in tests.values():
            try:
                tree = ast.parse(source)
            except SyntaxError:
                continue
            total += sum(1 for node in tree.body if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"))
        return total

    def run_tests(self, files, tests, known_total, timeout=60) -> TestResult:
        if not files:
            return TestResult(0, 0, 0, known_total, "", False)
        output, timed_out = execute_tests(self.test_command(), files, tests, timeout)
        if timed_out:
            return TestResult(0, 0, 1, known_total, output, True)
        return _parse_pytest(output, known_total)

    def blame(self, output, files, units) -> list[str]:
        return select_failing_units(output, files, units)

    def failing_names(self, output: str) -> list[str]:
        return failing_test_names(output)

    def spec_system(self) -> str:
        return prompts.spec_system()

    def spec_user(self, brief: str) -> str:
        return prompts.spec_user(brief)

    def fix_system(self) -> str:
        return prompts.fix_system()

    def fix_user(self, brief: str, spec: str, extra: str, fails: str) -> str:
        return prompts.fix_user(brief, spec, extra, fails)

    def last_system(self, imports: str) -> str:
        return prompts.last_system(imports)

    def last_user(self, brief: str, units: str, fails: str) -> str:
        return prompts.last_user(brief, units, fails)

    def alone_system(self) -> str:
        return prompts.ALONE_SYSTEM

    def alone_fix_user(self, output: str) -> str:
        return prompts.alone_fix_user(output)


def _parse_pytest(output: str, known_total: int) -> TestResult:
    def grab(word: str) -> int:
        match = re.search(r"(\d+) " + word, output)
        return int(match.group(1)) if match else 0

    passed, failed, errors = grab("passed"), grab("failed"), grab("error")
    total = known_total if known_total is not None else passed + failed + errors
    return TestResult(passed, failed, errors, total, output, False)
