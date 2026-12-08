"""Static check: self.module_function() is rewritten; other missing calls are reported."""

from trimtoken.languages.python.backend import PythonBackend
from trimtoken.languages.python.staticcheck import audit_project
from trimtoken.loop import UNVERIFIED, run_spec_build
from tests.support import ScriptedArchitect

SERVICES = '''
from dataclasses import replace
from errors import NotFoundError, ValidationError

def _validate_note(item) -> None:
    if not isinstance(item.title, str) or not item.title.strip():
        raise ValidationError("title must not be blank")

class NoteService:
    def __init__(self, repo):
        self.repo = repo

    def retitle(self, item_id, title):
        item = self.repo.get(item_id)
        item = replace(item, title=title)
        self._validate_note(item)
        return self.repo.update(item)

    def ping(self):
        return self.missing()
'''

REPO = '''
class Repository:
    def get(self, item_id):
        return item_id

class NoteRepository(Repository):
    def lookup(self, item_id):
        return self.get(item_id)
'''


def test_rewrites_a_module_function_and_reports_a_missing_call():
    files, notes, problems = audit_project({"services.py": SERVICES, "repo.py": REPO})
    source = files["services.py"]
    assert "self._validate_note" not in source
    assert "_validate_note(item)" in source
    assert "self.repo.get" in source
    assert "self.repo.update" in source
    assert any("removed the self. prefix" in note for note in notes)
    assert files["repo.py"] == REPO
    assert len(problems) == 1
    assert "NoteService.ping" in problems[0]
    assert "self.missing()" in problems[0]


def test_compile_and_fill_applies_the_rewrite():
    spec = """
architecture: layered
entities:
  - name: Note
    plural: notes
    fields:
      - title: str
    rules:
      - title: not_blank
extras:
  - owner: NoteService
    sig: "retitle(self, item_id: int, title: str) -> Note"
    logic: "set the title, validate, save"
"""
    def write(_unit):
        return (
            "def retitle(self, item_id: int, title: str) -> Note:\n"
            "    item = self.repo.get(item_id)\n"
            "    item = replace(item, title=title)\n"
            "    self._validate_note(item)\n"
            "    return self.repo.update(item)\n"
        )

    filled = PythonBackend().compile_and_fill(spec, {}, write)
    source = filled.files["services.py"]
    assert "self._validate_note" not in source
    assert "_validate_note(item)" in source
    assert filled.notes
    assert filled.problems == []


def test_build_without_tests_is_unverified():
    spec = "```yaml\narchitecture: layered\nentities:\n  - name: Note\n    plural: notes\n    fields:\n      - title: str\n```\n"
    architect = ScriptedArchitect([spec])
    result = run_spec_build(PythonBackend(), architect, lambda _spec: "", "brief", None, "claude-haiku-5-5")
    assert result.stopped == "unverified"
    assert result.files
    assert architect.seen == ["spec"]
    assert any(UNVERIFIED in line for line in result.log)


def test_static_problem_without_tests_enters_the_fix_loop():
    spec = """```yaml
architecture: layered
entities:
  - name: Note
    plural: notes
    fields:
      - title: str
extras:
  - owner: NoteService
    sig: "ping(self) -> None"
    logic: "call missing"
```
"""
    fixed = """<<<<<<< SEARCH spec
extras:
  - owner: NoteService
    sig: "ping(self) -> None"
    logic: "call missing"
=======
extras: []
>>>>>>> REPLACE
"""
    architect = ScriptedArchitect([spec, fixed])
    result = run_spec_build(
        PythonBackend(),
        architect,
        lambda _spec: "def ping(self) -> None:\n    self.missing()\n",
        "brief",
        None,
        "claude-haiku-5-5",
    )
    assert result.stopped == "unverified"
    assert result.fix_rounds == 1
    assert architect.seen == ["spec", "fix1"]
    assert "self.missing" not in result.files["services.py"]
