"""Claude-alone baseline: write the files, then edit them when tests fail."""

from trimtoken.alone import run_alone
from trimtoken.languages.python.backend import PythonBackend
from tests.support import ScriptedArchitect

TESTS = {"test_app.py": "from app import double\n\ndef test_double():\n    assert double(2) == 4\n"}
BAD = "### FILE: app.py\n```python\ndef double(n):\n    return n + 1\n```\n"
GOOD = "### FILE: app.py\n```python\ndef double(n):\n    return n * 2\n```\n"


def test_alone_fixes_the_code_once():
    architect = ScriptedArchitect([BAD, GOOD])
    result = run_alone(PythonBackend(), architect, "write double", TESTS, "claude-haiku-5-5")
    assert result.stopped == "passed", result.log
    assert result.fix_rounds == 1
    assert result.arm == "alone"
    assert architect.seen == ["write", "fix1"]
    assert "return n * 2" in result.files["app.py"]
