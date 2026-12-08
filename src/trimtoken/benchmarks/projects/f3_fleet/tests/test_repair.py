import json, pytest
from errors import NotFoundError, ValidationError
from ports import Repository, Notifier
from models import Repair
from mappers import repair_to_record, repair_to_domain
from adapters import RepairMemoryRepository, RepairJsonRepository, FakeRepairRepository, FakeNotifier
from services import RepairService

def exercise(r):
    a = r.add(Repair(**{'vehicle_id': 1, 'description': 'oil change', 'cost': 45.0})); b = r.add(Repair(**{'vehicle_id': 2, 'description': 'brakes', 'cost': 120.5, 'done': True}))
    assert (a.id, b.id) == (1, 2) and r.count() == 2
    assert r.get(1).to_dict() == {'done': False, 'vehicle_id': 1, 'description': 'oil change', 'cost': 45.0, 'id': 1}
    assert [i.id for i in r.list_all()] == [1, 2]
    assert [i.id for i in r.find_by_vehicle_id(1)] == [1] and r.find_by_vehicle_id("zzz-none") == []
    a.cost = 60.0
    assert r.update(a).cost == 60.0 and r.get(1).cost == 60.0
    r.delete(1)
    assert r.count() == 1 and [i.id for i in r.list_all()] == [2]
    assert r.add(Repair(**{'vehicle_id': 1, 'description': 'oil change', 'cost': 45.0})).id == 3
    for call in (lambda: r.get(1), lambda: r.delete(1), lambda: r.update(Repair(**{'vehicle_id': 1, 'description': 'oil change', 'cost': 45.0}, id=77))):
        with pytest.raises(NotFoundError):
            call()

def test_repair_model_mappers():
    m = Repair(**{'vehicle_id': 1, 'description': 'oil change', 'cost': 45.0})
    assert m.id == 0 and m.to_dict() == {'done': False, 'vehicle_id': 1, 'description': 'oil change', 'cost': 45.0, 'id': 0}
    rec = repair_to_record(Repair(**{'vehicle_id': 2, 'description': 'brakes', 'cost': 120.5, 'done': True}, id=5))
    assert rec == {'done': True, 'vehicle_id': 2, 'description': 'brakes', 'cost': 120.5, 'id': 5}
    back = repair_to_domain(rec)
    assert isinstance(back, Repair) and back == Repair(**{'vehicle_id': 2, 'description': 'brakes', 'cost': 120.5, 'done': True}, id=5)

def test_repair_memory_repo():
    r = RepairMemoryRepository()
    assert isinstance(r, Repository)
    exercise(r)

def test_repair_json_repo(tmp_path):
    p = str(tmp_path / "repair.json")
    r = RepairJsonRepository(p)
    assert isinstance(r, Repository)
    exercise(r)
    data = json.load(open(p))
    assert data["next_id"] == 4 and [x["id"] for x in data["items"]] == [2, 3]
    r2 = RepairJsonRepository(p)
    assert [i.to_dict() for i in r2.list_all()] == [i.to_dict() for i in r.list_all()]
    assert r2.add(Repair(**{'vehicle_id': 2, 'description': 'brakes', 'cost': 120.5, 'done': True})).id == 4
    assert RepairJsonRepository(p).count() == 3
    assert RepairJsonRepository(str(tmp_path / "none.json")).count() == 0

def test_repair_fake_repo():
    r = FakeRepairRepository()
    assert isinstance(r, RepairMemoryRepository) and r.calls == []
    a = r.add(Repair(**{'vehicle_id': 1, 'description': 'oil change', 'cost': 45.0}))
    r.get(1); r.list_all(); r.update(a); r.delete(1)
    assert r.calls == ["add", "get", "list_all", "update", "delete"]
    assert r.count() == 0

def test_repair_service():
    repo, nt = RepairMemoryRepository(), FakeNotifier()
    s = RepairService(repo, nt)
    a = s.create(**{'vehicle_id': 1, 'description': 'oil change', 'cost': 45.0}); b = s.create(**{'vehicle_id': 2, 'description': 'brakes', 'cost': 120.5, 'done': True})
    assert (a.id, b.id) == (1, 2)
    assert nt.events == [("repair.created", {'done': False, 'vehicle_id': 1, 'description': 'oil change', 'cost': 45.0, 'id': 1}), ("repair.created", {'done': True, 'vehicle_id': 2, 'description': 'brakes', 'cost': 120.5, 'id': 2})]
    assert s.get(1).to_dict() == {'done': False, 'vehicle_id': 1, 'description': 'oil change', 'cost': 45.0, 'id': 1} and [i.id for i in s.list_all()] == [1, 2]
    u = s.update(1, cost=60.0)
    assert u.cost == 60.0 and nt.events[-1][0] == "repair.updated" and nt.events[-1][1]["cost"] == 60.0
    s.delete(2)
    assert nt.events[-1] == ("repair.deleted", {"id": 2}) and [i.id for i in s.list_all()] == [1]
    n_events = len(nt.events)
    for call in (lambda: s.get(2), lambda: s.delete(2), lambda: s.update(2, cost=60.0)):
        with pytest.raises(NotFoundError):
            call()
    for over in [{'description': ' '}, {'cost': -5.0}]:
        with pytest.raises(ValidationError):
            s.create(**{**{'vehicle_id': 1, 'description': 'oil change', 'cost': 45.0}, **over})
        with pytest.raises(ValidationError):
            s.update(1, **over)
    assert len(nt.events) == n_events and repo.count() == 1
    assert s.get(1).cost == 60.0
