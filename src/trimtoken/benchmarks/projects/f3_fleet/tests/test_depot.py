import json, pytest
from errors import NotFoundError, ValidationError
from ports import Repository, Notifier
from models import Depot
from mappers import depot_to_record, depot_to_domain
from adapters import DepotMemoryRepository, DepotJsonRepository, FakeDepotRepository, FakeNotifier
from services import DepotService

def exercise(r):
    a = r.add(Depot(**{'name': 'North', 'city': 'Lagos', 'bays': 6})); b = r.add(Depot(**{'name': 'East', 'city': 'Abuja', 'bays': 3}))
    assert (a.id, b.id) == (1, 2) and r.count() == 2
    assert r.get(1).to_dict() == {'name': 'North', 'city': 'Lagos', 'bays': 6, 'id': 1}
    assert [i.id for i in r.list_all()] == [1, 2]
    assert [i.id for i in r.find_by_city('Lagos')] == [1] and r.find_by_city("zzz-none") == []
    a.bays = 8
    assert r.update(a).bays == 8 and r.get(1).bays == 8
    r.delete(1)
    assert r.count() == 1 and [i.id for i in r.list_all()] == [2]
    assert r.add(Depot(**{'name': 'North', 'city': 'Lagos', 'bays': 6})).id == 3
    for call in (lambda: r.get(1), lambda: r.delete(1), lambda: r.update(Depot(**{'name': 'North', 'city': 'Lagos', 'bays': 6}, id=77))):
        with pytest.raises(NotFoundError):
            call()

def test_depot_model_mappers():
    m = Depot(**{'name': 'North', 'city': 'Lagos', 'bays': 6})
    assert m.id == 0 and m.to_dict() == {'name': 'North', 'city': 'Lagos', 'bays': 6, 'id': 0}
    rec = depot_to_record(Depot(**{'name': 'East', 'city': 'Abuja', 'bays': 3}, id=5))
    assert rec == {'name': 'East', 'city': 'Abuja', 'bays': 3, 'id': 5}
    back = depot_to_domain(rec)
    assert isinstance(back, Depot) and back == Depot(**{'name': 'East', 'city': 'Abuja', 'bays': 3}, id=5)

def test_depot_memory_repo():
    r = DepotMemoryRepository()
    assert isinstance(r, Repository)
    exercise(r)

def test_depot_json_repo(tmp_path):
    p = str(tmp_path / "depot.json")
    r = DepotJsonRepository(p)
    assert isinstance(r, Repository)
    exercise(r)
    data = json.load(open(p))
    assert data["next_id"] == 4 and [x["id"] for x in data["items"]] == [2, 3]
    r2 = DepotJsonRepository(p)
    assert [i.to_dict() for i in r2.list_all()] == [i.to_dict() for i in r.list_all()]
    assert r2.add(Depot(**{'name': 'East', 'city': 'Abuja', 'bays': 3})).id == 4
    assert DepotJsonRepository(p).count() == 3
    assert DepotJsonRepository(str(tmp_path / "none.json")).count() == 0

def test_depot_fake_repo():
    r = FakeDepotRepository()
    assert isinstance(r, DepotMemoryRepository) and r.calls == []
    a = r.add(Depot(**{'name': 'North', 'city': 'Lagos', 'bays': 6}))
    r.get(1); r.list_all(); r.update(a); r.delete(1)
    assert r.calls == ["add", "get", "list_all", "update", "delete"]
    assert r.count() == 0

def test_depot_service():
    repo, nt = DepotMemoryRepository(), FakeNotifier()
    s = DepotService(repo, nt)
    a = s.create(**{'name': 'North', 'city': 'Lagos', 'bays': 6}); b = s.create(**{'name': 'East', 'city': 'Abuja', 'bays': 3})
    assert (a.id, b.id) == (1, 2)
    assert nt.events == [("depot.created", {'name': 'North', 'city': 'Lagos', 'bays': 6, 'id': 1}), ("depot.created", {'name': 'East', 'city': 'Abuja', 'bays': 3, 'id': 2})]
    assert s.get(1).to_dict() == {'name': 'North', 'city': 'Lagos', 'bays': 6, 'id': 1} and [i.id for i in s.list_all()] == [1, 2]
    u = s.update(1, bays=8)
    assert u.bays == 8 and nt.events[-1][0] == "depot.updated" and nt.events[-1][1]["bays"] == 8
    s.delete(2)
    assert nt.events[-1] == ("depot.deleted", {"id": 2}) and [i.id for i in s.list_all()] == [1]
    n_events = len(nt.events)
    for call in (lambda: s.get(2), lambda: s.delete(2), lambda: s.update(2, bays=8)):
        with pytest.raises(NotFoundError):
            call()
    for over in [{'name': '  '}, {'bays': 0}]:
        with pytest.raises(ValidationError):
            s.create(**{**{'name': 'North', 'city': 'Lagos', 'bays': 6}, **over})
        with pytest.raises(ValidationError):
            s.update(1, **over)
    assert len(nt.events) == n_events and repo.count() == 1
    assert s.get(1).bays == 8
