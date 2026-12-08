import json, pytest
from errors import NotFoundError, ValidationError
from ports import Repository, Notifier
from models import Driver
from mappers import driver_to_record, driver_to_domain
from adapters import DriverMemoryRepository, DriverJsonRepository, FakeDriverRepository, FakeNotifier
from services import DriverService

def exercise(r):
    a = r.add(Driver(**{'name': 'Ada', 'license_no': 'AB123456'})); b = r.add(Driver(**{'name': 'Bob', 'license_no': 'CD654321'}))
    assert (a.id, b.id) == (1, 2) and r.count() == 2
    assert r.get(1).to_dict() == {'name': 'Ada', 'license_no': 'AB123456', 'id': 1}
    assert [i.id for i in r.list_all()] == [1, 2]
    assert [i.id for i in r.find_by_license_no('AB123456')] == [1] and r.find_by_license_no("zzz-none") == []
    a.name = 'Ada O'
    assert r.update(a).name == 'Ada O' and r.get(1).name == 'Ada O'
    r.delete(1)
    assert r.count() == 1 and [i.id for i in r.list_all()] == [2]
    assert r.add(Driver(**{'name': 'Ada', 'license_no': 'AB123456'})).id == 3
    for call in (lambda: r.get(1), lambda: r.delete(1), lambda: r.update(Driver(**{'name': 'Ada', 'license_no': 'AB123456'}, id=77))):
        with pytest.raises(NotFoundError):
            call()

def test_driver_model_mappers():
    m = Driver(**{'name': 'Ada', 'license_no': 'AB123456'})
    assert m.id == 0 and m.to_dict() == {'name': 'Ada', 'license_no': 'AB123456', 'id': 0}
    rec = driver_to_record(Driver(**{'name': 'Bob', 'license_no': 'CD654321'}, id=5))
    assert rec == {'name': 'Bob', 'license_no': 'CD654321', 'id': 5}
    back = driver_to_domain(rec)
    assert isinstance(back, Driver) and back == Driver(**{'name': 'Bob', 'license_no': 'CD654321'}, id=5)

def test_driver_memory_repo():
    r = DriverMemoryRepository()
    assert isinstance(r, Repository)
    exercise(r)

def test_driver_json_repo(tmp_path):
    p = str(tmp_path / "driver.json")
    r = DriverJsonRepository(p)
    assert isinstance(r, Repository)
    exercise(r)
    data = json.load(open(p))
    assert data["next_id"] == 4 and [x["id"] for x in data["items"]] == [2, 3]
    r2 = DriverJsonRepository(p)
    assert [i.to_dict() for i in r2.list_all()] == [i.to_dict() for i in r.list_all()]
    assert r2.add(Driver(**{'name': 'Bob', 'license_no': 'CD654321'})).id == 4
    assert DriverJsonRepository(p).count() == 3
    assert DriverJsonRepository(str(tmp_path / "none.json")).count() == 0

def test_driver_fake_repo():
    r = FakeDriverRepository()
    assert isinstance(r, DriverMemoryRepository) and r.calls == []
    a = r.add(Driver(**{'name': 'Ada', 'license_no': 'AB123456'}))
    r.get(1); r.list_all(); r.update(a); r.delete(1)
    assert r.calls == ["add", "get", "list_all", "update", "delete"]
    assert r.count() == 0

def test_driver_service():
    repo, nt = DriverMemoryRepository(), FakeNotifier()
    s = DriverService(repo, nt)
    a = s.create(**{'name': 'Ada', 'license_no': 'AB123456'}); b = s.create(**{'name': 'Bob', 'license_no': 'CD654321'})
    assert (a.id, b.id) == (1, 2)
    assert nt.events == [("driver.created", {'name': 'Ada', 'license_no': 'AB123456', 'id': 1}), ("driver.created", {'name': 'Bob', 'license_no': 'CD654321', 'id': 2})]
    assert s.get(1).to_dict() == {'name': 'Ada', 'license_no': 'AB123456', 'id': 1} and [i.id for i in s.list_all()] == [1, 2]
    u = s.update(1, name='Ada O')
    assert u.name == 'Ada O' and nt.events[-1][0] == "driver.updated" and nt.events[-1][1]["name"] == 'Ada O'
    s.delete(2)
    assert nt.events[-1] == ("driver.deleted", {"id": 2}) and [i.id for i in s.list_all()] == [1]
    n_events = len(nt.events)
    for call in (lambda: s.get(2), lambda: s.delete(2), lambda: s.update(2, name='Ada O')):
        with pytest.raises(NotFoundError):
            call()
    for over in [{'name': ' '}, {'license_no': 'AB12'}, {'license_no': 'AB1234567'}]:
        with pytest.raises(ValidationError):
            s.create(**{**{'name': 'Ada', 'license_no': 'AB123456'}, **over})
        with pytest.raises(ValidationError):
            s.update(1, **over)
    assert len(nt.events) == n_events and repo.count() == 1
    assert s.get(1).name == 'Ada O'
