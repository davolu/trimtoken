"""The spec fix loop, with a scripted Claude and a scripted local model."""

from trimtoken.edits import map_unit_names
from trimtoken.errors import BudgetExceeded
from trimtoken.languages.python.backend import PythonBackend
from trimtoken.loop import run_spec_build
from tests.support import ScriptedArchitect

NOTE_SPEC = """```yaml
architecture: layered
entities:
  - name: Note
    plural: notes
    fields:
      - title: str
    finders: [title]
    rules:
      - title: not_blank
```
"""

NOTE_TESTS = {
    "test_note.py": """
from services import NoteService
from repo import NoteRepository
from handlers import create_note

def test_create():
    service = NoteService(NoteRepository())
    note = service.create(title="Ada")
    assert note.id == 1
    assert create_note(service, {"title": "  "})["status"] == 400
"""
}

DOUBLE_SPEC = """```yaml
architecture: layered
entities:
  - name: Note
    plural: notes
    fields:
      - title: str
extras:
  - owner: "module:services.py"
    sig: "double(n: int) -> int"
    logic: "return n plus 2"
```
"""

DOUBLE_SPEC_2 = DOUBLE_SPEC.replace("n plus 2", "n plus two")
DOUBLE_SPEC_3 = DOUBLE_SPEC.replace("n plus 2", "still wrong")

DOUBLE_TESTS = {
    "test_double.py": """
from services import double

def test_double():
    assert double(3) == 6
"""
}

LAST_RESORT = """### UNIT double
```python
def double(n: int) -> int:
    return n * 2
```
"""


def test_passing_spec_does_not_ask_for_a_fix():
    backend = PythonBackend()
    architect = ScriptedArchitect([NOTE_SPEC])
    calls = []
    result = run_spec_build(backend, architect, lambda spec: calls.append(spec), "brief", NOTE_TESTS, "claude-haiku-5-5")
    assert result.stopped == "passed"
    assert result.tests_passed == result.tests_total == 1
    assert result.fix_rounds == 0
    assert architect.seen == ["spec"]
    assert calls == []
    assert result.spend.calls == 1


def test_spec_edits_then_a_last_resort_rewrite():
    backend = PythonBackend()
    architect = ScriptedArchitect([DOUBLE_SPEC, DOUBLE_SPEC_2, DOUBLE_SPEC_3, LAST_RESORT])

    def bad_model(_spec):
        return "def double(n: int) -> int:\n    return n + 2\n"

    result = run_spec_build(backend, architect, bad_model, "brief", DOUBLE_TESTS, "claude-haiku-5-5", max_fix_rounds=2)
    assert result.stopped == "passed", result.log
    assert result.fix_rounds == 2
    assert result.last_resort_units == ["double"]
    assert architect.seen == ["spec", "fix1", "fix2", "last_resort"]
    assert "return n * 2" in result.files["services.py"]


def test_unqualified_last_resort_name_maps_to_the_method():
    spec = """```yaml
architecture: layered
entities:
  - name: Note
    plural: notes
    fields:
      - title: str
      - copies: int
extras:
  - owner: NoteService
    sig: "remove_copies(self, item_id: int, qty: int) -> Note"
    logic: "subtract qty from copies"
```
"""
    tests = {
        "test_copies.py": """
from services import NoteService
from repo import NoteRepository

def test_remove_copies():
    service = NoteService(NoteRepository())
    note = service.create(title="Ada", copies=3)
    assert service.remove_copies(note.id, 1).copies == 2
"""
    }
    reply = """### UNIT remove_copies
```python
def remove_copies(self, item_id: int, qty: int) -> Note:
    item = self.repo.get(item_id)
    from dataclasses import replace
    item = replace(item, copies=item.copies - qty)
    return self.repo.update(item)
```
"""
    backend = PythonBackend()
    # The fix reply repeats the unchanged spec, so it applies 0 edits and the loop
    # goes straight to the last resort.
    architect = ScriptedArchitect([spec, spec, reply])
    result = run_spec_build(
        backend,
        architect,
        lambda _spec: "def remove_copies(self, item_id: int, qty: int) -> Note:\n    return None\n",
        "brief",
        tests,
        "claude-haiku-5-5",
    )
    assert result.stopped == "passed", result.log
    assert result.last_resort_units == ["NoteService.remove_copies"]


def test_two_methods_with_the_same_name_are_not_collapsed():
    mapped = map_unit_names(
        {"handle": "def handle(self):\n    return 1\n"},
        ["EventTicketsHandler.handle", "EventRevenueHandler.handle"],
    )
    assert "handle" in mapped
    assert "EventTicketsHandler.handle" not in mapped


def test_budget_stops_before_a_spec_call():
    backend = PythonBackend()
    architect = ScriptedArchitect([NOTE_SPEC], fail_on="spec")
    result = run_spec_build(backend, architect, lambda _spec: "", "brief", NOTE_TESTS, "claude-haiku-5-5")
    assert result.stopped == "budget"
    assert result.files is None
    assert result.spend.calls == 0
    assert isinstance(result.error, str) and result.error


def test_empty_last_resort_does_not_loop():
    backend = PythonBackend()
    architect = ScriptedArchitect([DOUBLE_SPEC, DOUBLE_SPEC, DOUBLE_SPEC, "no units here"])
    result = run_spec_build(
        backend,
        architect,
        lambda _spec: "def double(n: int) -> int:\n    return n + 2\n",
        "brief",
        DOUBLE_TESTS,
        "claude-haiku-5-5",
    )
    assert result.stopped == "gave_up"
    assert architect.seen.count("last_resort") == 1
    assert result.tests_passed == 0


def test_fix_prompt_includes_pytest_output_and_not_the_hidden_test_source():
    backend = PythonBackend()
    architect = ScriptedArchitect([DOUBLE_SPEC, DOUBLE_SPEC, DOUBLE_SPEC, LAST_RESORT])
    seen = {}

    original = architect.complete

    def spy(*, label, system, messages, max_tokens):
        seen[label] = messages[0]["content"]
        return original(label=label, system=system, messages=messages, max_tokens=max_tokens)

    architect.complete = spy
    run_spec_build(
        backend,
        architect,
        lambda _spec: "def double(n: int) -> int:\n    return n + 2\n",
        "the brief text",
        DOUBLE_TESTS,
        "claude-haiku-5-5",
    )
    assert "the brief text" in seen["fix1"]
    assert "PYTEST OUTPUT:" in seen["fix1"]
    assert "def test_double" not in seen["spec"]
    assert "SECRET_TEST_BODY" not in seen["spec"]
