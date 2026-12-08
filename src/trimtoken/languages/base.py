"""Language backends.

A backend is the pluggable piece for one output language. Python is the only
implementation. A future language supplies:

* templates and a compiler that turn a short spec into source
* the command that runs that language's tests, and how to read the results
* the local model (repo, file, checksum) and the prompt format it expects

The fix loop, the Claude client, the price table, and the CLI stay shared.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass
class LocalModelSpec:
    """Where the small code model for one language lives, and how to sample it."""

    repo: str
    filename: str
    sha256: str
    context_tokens: int = 4096
    max_new_tokens: int = 1024
    temperature: float = 0.0
    repeat_penalty: float = 1.1


@dataclass
class FillResult:
    """Compiled project, plus the logic units the local model wrote."""

    files: dict[str, str] | None
    units: list[dict]
    problems: list[str]
    generated: dict[str, str]
    notes: list[str] = field(default_factory=list)


@dataclass
class TestResult:
    passed: int
    failed: int
    errors: int
    total: int
    output: str
    timeout: bool = False


@dataclass
class CodegenSettings:
    """Sampling knobs the shared llama.cpp runner honours."""

    temperature: float = 0.0
    repeat_penalty: float = 1.1
    max_new_tokens: int = 1024
    context_tokens: int = 4096
    retries: int = 0


class LanguageBackend(ABC):
    """Contract every language implements. See the Python backend for the reference."""

    language_id: str
    display_name: str

    @abstractmethod
    def spec_format(self) -> str:
        """Human-readable spec vocabulary included in the architect prompts."""

    @abstractmethod
    def local_model(self) -> LocalModelSpec:
        """Default GGUF repo, filename, and sha256 for this language."""

    @abstractmethod
    def codegen_settings(self) -> CodegenSettings:
        """Sampling settings for the local model."""

    @abstractmethod
    def codegen_messages(self, unit_spec: dict) -> list[dict]:
        """Chat messages for one logic unit. This is the model's prompt format."""

    @abstractmethod
    def extract_unit(self, raw: str, unit_spec: dict) -> str:
        """Keep the single function or class the model was asked for."""

    @abstractmethod
    def check_unit(self, unit_spec: dict, code: str) -> dict:
        """Shape check (parses, right name). A failure does not drop the code."""

    @abstractmethod
    def compile_and_fill(self, spec_text: str, overrides: dict[str, str], write_unit) -> FillResult:
        """Parse a spec, compile templates, and fill logic lines.

        ``write_unit(unit_spec) -> str`` is the local model. ``overrides`` maps
        a qualified unit name to source that replaces the local model.
        """

    @abstractmethod
    def test_command(self) -> list[str]:
        """Argv of the test runner, without a test path. The working directory holds the project."""

    @abstractmethod
    def count_tests(self, tests: dict[str, str]) -> int:
        """How many tests are in the suite, counted without running them."""

    @abstractmethod
    def run_tests(
        self,
        files: dict[str, str] | None,
        tests: dict[str, str],
        known_total: int,
        timeout: int = 60,
    ) -> TestResult:
        """Run the suite in a temp directory with a stripped environment."""

    @abstractmethod
    def blame(self, output: str, files: dict[str, str], units: list[dict]) -> list[str]:
        """Qualified unit names implicated by a failing test run."""

    @abstractmethod
    def failing_names(self, output: str) -> list[str]:
        """Short test names that failed, for the progress log."""

    def spec_max_tokens(self) -> int:
        return 8000

    def alone_max_tokens(self) -> int:
        return 16000

    def default_fix_rounds(self) -> int:
        return 2

    def unit_label(self, unit: dict) -> str:
        """Qualified name used when a last-resort rewrite names one unit.

        Methods are ``Owner.method``. Module functions are the bare name.
        """
        if unit.get("kind") == "method":
            return f"{unit.get('owner', '')}.{unit['name']}"
        return str(unit["name"])

    @abstractmethod
    def spec_system(self) -> str: ...

    @abstractmethod
    def spec_user(self, brief: str) -> str: ...

    @abstractmethod
    def fix_system(self) -> str: ...

    @abstractmethod
    def fix_user(self, brief: str, spec: str, extra: str, fails: str) -> str: ...

    @abstractmethod
    def last_system(self, imports: str) -> str: ...

    @abstractmethod
    def last_user(self, brief: str, units: str, fails: str) -> str: ...

    @abstractmethod
    def alone_system(self) -> str: ...

    @abstractmethod
    def alone_fix_user(self, output: str) -> str: ...

    def describe(self) -> str:
        model = self.local_model()
        command = " ".join(self.test_command())
        return (
            f"{self.display_name} ({self.language_id}): "
            f"compiler in this backend, tests via `{command}`, "
            f"local model {model.repo} ({model.filename})."
        )


@dataclass
class Registry:
    """Process-wide set of language backends."""

    backends: dict[str, LanguageBackend] = field(default_factory=dict)

    def register(self, backend: LanguageBackend) -> None:
        self.backends[backend.language_id] = backend

    def get(self, language_id: str) -> LanguageBackend:
        self._ensure_defaults()
        backend = self.backends.get(language_id)
        if backend is None:
            known = ", ".join(sorted(self.backends)) or "python"
            from trimtoken.errors import LanguageError

            raise LanguageError(
                f"No language backend {language_id!r}. Registered: {known}. "
                "A language backend supplies templates and a compiler, a test command, "
                "and a local model with its prompt format. Python is the implemented backend."
            )
        return backend

    def names(self) -> list[str]:
        self._ensure_defaults()
        return sorted(self.backends)

    def _ensure_defaults(self) -> None:
        if "python" in self.backends:
            return
        from trimtoken.languages.python.backend import PythonBackend

        self.register(PythonBackend())


registry = Registry()


def get_language(language_id: str = "python") -> LanguageBackend:
    return registry.get(language_id)


def available_languages() -> list[str]:
    return registry.names()
