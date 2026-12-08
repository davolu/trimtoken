import json, pytest
from errors import NotFoundError, ValidationError
from ports import Repository, Notifier
from models import Refuel
from mappers import refuel_to_record, refuel_to_domain
from adapters import RefuelMemoryRepository, RefuelJsonRepository, FakeRefuelRepository, FakeNotifier
from services import RefuelService

def exercise(r):
    a = r.add(Refuel(**{'vehicle_id': 1, 'litres': 40.0, 'price_per_litre': 1.5})); b = r.add(Refuel(**{'vehicle_id': 2, 'litres': 20.5, 'price_per_litre': 1.6}))
    assert (a.id, b.id) == (1, 2) and r.count() == 2
    assert r.get(1).to_dict() == {'vehicle_id': 1, 'litres': 40.0, 'price_per_litre': 1.5, 'id': 1}
    assert [i.id for i in r.list_all()] == [1, 2]
    assert [i.id for i in r.find_by_vehicle_id(1)] == [1] and r.find_by_vehicle_id("zzz-none") == []
    a.litres = 42.0
    assert r.update(a).litres == 42.0 and r.get(1).litres == 42.0
    r.delete(1)
    assert r.count() == 1 and [i.id for i in r.list_all()] == [2]
    assert r.add(Refuel(**{'vehicle_id': 1, 'litres': 40.0, 'price_per_litre': 1.5})).id == 3
    for call in (lambda: r.get(1), lambda: r.delete(1), lambda: r.update(Refuel(**{'vehicle_id': 1, 'litres': 40.0, 'price_per_litre': 1.5}, id=77))):
        with pytest.raises(NotFoundError):
            call()

def test_refuel_model_mappers():
    m = Refuel(**{'vehicle_id': 1, 'litres': 40.0, 'price_per_litre': 1.5})
    assert m.id == 0 and m.to_dict() == {'vehicle_id': 1, 'litres': 40.0, 'price_per_litre': 1.5, 'id': 0}
    rec = refuel_to_record(Refuel(**{'vehicle_id': 2, 'litres': 20.5, 'price_per_litre': 1.6}, id=5))
    assert rec == {'vehicle_id': 2, 'litres': 20.5, 'price_per_litre': 1.6, 'id': 5}
    back = refuel_to_domain(rec)
    assert isinstance(back, Refuel) and back == Refuel(**{'vehicle_id': 2, 'litres': 20.5, 'price_per_litre': 1.6}, id=5)

def test_refuel_memory_repo():
    r = RefuelMemoryRepository()
    assert isinstance(r, Repository)
    exercise(r)

def test_refuel_json_repo(tmp_path):
    p = str(tmp_path / "refuel.json")
    r = RefuelJsonRepository(p)
    assert isinstance(r, Repository)
    exercise(r)
    data = json.load(open(p))
    assert data["next_id"] == 4 and [x["id"] for x in data["items"]] == [2, 3]
    r2 = RefuelJsonRepository(p)
    assert [i.to_dict() for i in r2.list_all()] == [i.to_dict() for i in r.list_all()]
    assert r2.add(Refuel(**{'vehicle_id': 2, 'litres': 20.5, 'price_per_litre': 1.6})).id == 4
    assert RefuelJsonRepository(p).count() == 3
    assert RefuelJsonRepository(str(tmp_path / "none.json")).count() == 0

def test_refuel_fake_repo():
    r = FakeRefuelRepository()
    assert isinstance(r, RefuelMemoryRepository) and r.calls == []
    a = r.add(Refuel(**{'vehicle_id': 1, 'litres': 40.0, 'price_per_litre': 1.5}))
    r.get(1); r.list_all(); r.update(a); r.delete(1)
    assert r.calls == ["add", "get", "list_all", "update", "delete"]
    assert r.count() == 0

def test_refuel_service():
    repo, nt = RefuelMemoryRepository(), FakeNotifier()
    s = RefuelService(repo, nt)
    a = s.create(**{'vehicle_id': 1, 'litres': 40.0, 'price_per_litre': 1.5}); b = s.create(**{'vehicle_id': 2, 'litres': 20.5, 'price_per_litre': 1.6})
    assert (a.id, b.id) == (1, 2)
    assert nt.events == [("refuel.created", {'vehicle_id': 1, 'litres': 40.0, 'price_per_litre': 1.5, 'id': 1}), ("refuel.created", {'vehicle_id': 2, 'litres': 20.5, 'price_per_litre': 1.6, 'id': 2})]
    assert s.get(1).to_dict() == {'vehicle_id': 1, 'litres': 40.0, 'price_per_litre': 1.5, 'id': 1} and [i.id for i in s.list_all()] == [1, 2]
    u = s.update(1, litres=42.0)
    assert u.litres == 42.0 and nt.events[-1][0] == "refuel.updated" and nt.events[-1][1]["litres"] == 42.0
    s.delete(2)
    assert nt.events[-1] == ("refuel.deleted", {"id": 2}) and [i.id for i in s.list_all()] == [1]
    n_events = len(nt.events)
    for call in (lambda: s.get(2), lambda: s.delete(2), lambda: s.update(2, litres=42.0)):
        with pytest.raises(NotFoundError):
            call()
    for over in [{'litres': 0}, {'litres': -3.0}, {'price_per_litre': 0}]:
        with pytest.raises(ValidationError):
            s.create(**{**{'vehicle_id': 1, 'litres': 40.0, 'price_per_litre': 1.5}, **over})
        with pytest.raises(ValidationError):
            s.update(1, **over)
    assert len(nt.events) == n_events and repo.count() == 1
    assert s.get(1).litres == 42.0
