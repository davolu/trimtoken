"""The test runner does not forward credentials to the child process."""

from trimtoken.languages.python.backend import PythonBackend


def test_child_environment_has_no_api_keys(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-secretvalue")
    monkeypatch.setenv("HF_TOKEN", "hf_secretvalue")
    files = {"app.py": "VALUE = 1\n"}
    tests = {
        "test_env.py": (
            "import os\n"
            "def test_clean():\n"
            "    assert 'ANTHROPIC_API_KEY' not in os.environ\n"
            "    assert 'HF_TOKEN' not in os.environ\n"
            "    assert 'sk-ant-secretvalue' not in ' '.join(os.environ.values())\n"
        )
    }
    result = PythonBackend().run_tests(files, tests, 1)
    assert result.passed == 1, result.output
