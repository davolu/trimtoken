"""The template compiler: three architectures, and source that actually runs."""

import json
from pathlib import Path

from trimtoken.languages.python import compiler
from trimtoken.languages.python.backend import PythonBackend

FIXTURES = Path(__file__).parent / "fixtures" / "specs"
GOLDEN = Path(__file__).parent / "golden"


def _compile(name: str):
    text = (FIXTURES / name).read_text()
    spec = compiler.parse(text)
    files, units = compiler.compile_spec(spec)
    return spec, files, units


def test_golden_files_match_the_research_compiler():
    for path in sorted(FIXTURES.glob("*.yaml")):
        spec, files, _units = _compile(path.name)
        golden = json.loads((GOLDEN / f"{path.stem}.json").read_text())
        assert files == golden["files"]
        assert spec["_problems"] == golden["problems"]


def test_layered_crud_passes_its_tests():
    spec = """
architecture: layered
entities:
  - name: Note
    plural: notes
    fields:
      - title: str
    finders: [title]
    rules:
      - title: not_blank
"""
    parsed = compiler.parse(spec)
    files, units = compiler.compile_spec(parsed)
    assert all(unit["author"] == "template" for unit in units)
    filled = compiler.fill(files, units, {})
    tests = {
        "test_note.py": '''
from errors import NotFoundError, ValidationError
from services import NoteService
from repo import NoteRepository
from handlers import create_note, delete_note, get_note, list_notes

def test_round_trip():
    service = NoteService(NoteRepository())
    note = service.create(title="Ada")
    assert note.id == 1
    assert note.to_dict() == {"title": "Ada", "id": 1}
    assert service.create(title="Bea").id == 2
    assert [item.title for item in service.list_all()] == ["Ada", "Bea"]
    assert get_note(service, 1)["status"] == 200
    assert create_note(service, {"title": "  "})["status"] == 400
    created = create_note(service, {"title": "Cy"})
    assert created["status"] == 201
    assert delete_note(service, created["data"]["id"])["data"] == {"deleted": created["data"]["id"]}
    assert get_note(service, 99)["status"] == 404
    assert [item.id for item in service.repo.find_by_title("Ada")] == [1]

def test_invalid_update_does_not_save():
    service = NoteService(NoteRepository())
    note = service.create(title="Ada")
    try:
        service.update(note.id, title="  ")
        raise AssertionError("expected ValidationError")
    except ValidationError:
        pass
    assert service.get(note.id).title == "Ada"

def test_missing():
    service = NoteService(NoteRepository())
    try:
        service.get(4)
        raise AssertionError("expected NotFoundError")
    except NotFoundError:
        pass
'''
    }
    backend = PythonBackend()
    result = backend.run_tests(filled, tests, backend.count_tests(tests))
    assert result.passed == result.total == 3, result.output


def test_transition_and_logic_placeholder():
    _spec, files, units = _compile("layered.yaml")
    services = files["services.py"]
    assert "def upgrade(self, item_id: int) -> Member:" in services
    assert "item.level not in (1, 2)" in services
    assert "# <<UNIT:services.py::total_levels>>" in services
    logic = [unit for unit in units if unit["author"] == "v2"]
    assert [unit["name"] for unit in logic] == ["total_levels"]
    assert "contract" in logic[0]["spec"]["unit"]
    filled = compiler.fill(files, units, {"services.py::total_levels": "def total_levels(members: list) -> int:\n    return 0\n"})
    assert "def total_levels(members: list) -> int:" in filled["services.py"]
    assert "<<UNIT:" not in filled["services.py"]


def test_cqrs_and_hexagonal_shapes():
    _spec, files, units = _compile("cqrs.yaml")
    assert "class CreateTicketHandler:" in files["commands.py"]
    assert "def validate_ticket(item) -> None:" in files["commands.py"]
    assert "class ListTicketsHandler:" in files["queries.py"]
    assert "# <<UNIT:queries.py::TicketReportHandler.handle>>" in files["queries.py"]
    assert any(unit["author"] == "v2" and unit["name"] == "handle" for unit in units)

    _spec, files, _units = _compile("hexagonal.yaml")
    assert "class Repository(ABC):" in files["ports.py"]
    assert "class Notifier(ABC):" in files["ports.py"]
    assert "class FakeNotifier(Notifier):" in files["adapters.py"]
    assert "self.events.append((event, payload))" in files["adapters.py"]
    assert "def vehicle_to_record(item) -> dict:" in files["mappers.py"]
    assert "class VehicleJsonRepository(Repository):" in files["adapters.py"]
    assert "class FakeVehicleRepository(VehicleMemoryRepository):" in files["adapters.py"]
    assert "self.notifier.notify('vehicle.created'" in files["services.py"]
    assert "def _check(self, e) -> None:" in files["services.py"]
    assert "def retire(self, item_id: int) -> Vehicle:" in files["services.py"]


def test_rules_are_emitted_in_order():
    _spec, files, _units = _compile("rules.yaml")
    source = files["services.py"]
    positions = [
        source.index("name must not be blank"),
        source.index("code must contain digits only"),
        source.index("note must contain '@'"),
        source.index("qty must be > 0"),
        source.index("score must be between 1 and 10"),
        source.index("tag must have at most 4 characters"),
        source.index("email has an invalid format"),
    ]
    assert positions == sorted(positions)


def test_unplaced_extra_is_a_compiler_problem():
    text = """
architecture: layered
entities:
  - name: Note
    fields:
      - title: str
extras:
  - owner: MissingService
    sig: "ping(self) -> None"
    logic: "do nothing"
"""
    spec = compiler.parse(text)
    _files, _units = compiler.compile_spec(spec)
    assert spec["_problems"]
    assert "MissingService" in spec["_problems"][0]


def test_compile_and_fill_reports_a_bad_spec():
    backend = PythonBackend()
    result = backend.compile_and_fill("architecture: microservices\n", {}, lambda _spec: "")
    assert result.files is None
    assert "unknown architecture" in result.problems[0]
