"""Python is the implemented language backend. The registry is the extension point."""

import pytest

from trimtoken.errors import LanguageError
from trimtoken.languages.base import available_languages, get_language
from trimtoken.languages.python.infer import SYSTEM, messages


def test_python_declares_compiler_tests_and_model():
    backend = get_language("python")
    assert backend.language_id == "python"
    assert "pytest" in " ".join(backend.test_command())
    model = backend.local_model()
    assert model.repo == "davolu/pycodegen-fn-0.5b-v3"
    assert model.sha256
    chat = backend.codegen_messages({"unit": {"kind": "function", "sig": "double(n: int) -> int", "contract": "twice"}})
    assert chat[0]["content"] == SYSTEM
    assert chat[1]["content"].startswith("Unit spec:\n")
    assert "architecture" in backend.spec_format()
    description = backend.describe()
    assert "pytest" in description
    assert model.filename in description


def test_messages_match_the_helper():
    spec = {"unit": {"kind": "function", "sig": "f() -> int"}}
    assert get_language("python").codegen_messages(spec) == messages(spec)


def test_unknown_language_names_the_extension_point():
    with pytest.raises(LanguageError, match="local model"):
        get_language("rust")
    assert available_languages() == ["python"]
