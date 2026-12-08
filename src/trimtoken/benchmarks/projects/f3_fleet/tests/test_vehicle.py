import json, pytest
from errors import NotFoundError, ValidationError
from ports import Repository, Notifier
from models import Vehicle
from mappers import vehicle_to_record, vehicle_to_domain
from adapters import VehicleMemoryRepository, VehicleJsonRepository, FakeVehicleRepository, FakeNotifier
from services import VehicleService

def exercise(r):
    a = r.add(Vehicle(**{'plate': 'LAG-123', 'model': 'Hilux', 'mileage': 12000})); b = r.add(Vehicle(**{'plate': 'ABJ-77', 'model': 'Corolla', 'mileage': 500, 'status': 'in_service'}))
    assert (a.id, b.id) == (1, 2) and r.count() == 2
    assert r.get(1).to_dict() == {'status': 'active', 'plate': 'LAG-123', 'model': 'Hilux', 'mileage': 12000, 'id': 1}
    assert [i.id for i in r.list_all()] == [1, 2]
    assert [i.id for i in r.find_by_model('Hilux')] == [1] and r.find_by_model("zzz-none") == []
    a.mileage = 15000
    assert r.update(a).mileage == 15000 and r.get(1).mileage == 15000
    r.delete(1)
    assert r.count() == 1 and [i.id for i in r.list_all()] == [2]
    assert r.add(Vehicle(**{'plate': 'LAG-123', 'model': 'Hilux', 'mileage': 12000})).id == 3
    for call in (lambda: r.get(1), lambda: r.delete(1), lambda: r.update(Vehicle(**{'plate': 'LAG-123', 'model': 'Hilux', 'mileage': 12000}, id=77))):
        with pytest.raises(NotFoundError):
            call()

def test_vehicle_model_mappers():
    m = Vehicle(**{'plate': 'LAG-123', 'model': 'Hilux', 'mileage': 12000})
    assert m.id == 0 and m.to_dict() == {'status': 'active', 'plate': 'LAG-123', 'model': 'Hilux', 'mileage': 12000, 'id': 0}
    rec = vehicle_to_record(Vehicle(**{'plate': 'ABJ-77', 'model': 'Corolla', 'mileage': 500, 'status': 'in_service'}, id=5))
    assert rec == {'status': 'in_service', 'plate': 'ABJ-77', 'model': 'Corolla', 'mileage': 500, 'id': 5}
    back = vehicle_to_domain(rec)
    assert isinstance(back, Vehicle) and back == Vehicle(**{'plate': 'ABJ-77', 'model': 'Corolla', 'mileage': 500, 'status': 'in_service'}, id=5)

def test_vehicle_memory_repo():
    r = VehicleMemoryRepository()
    assert isinstance(r, Repository)
    exercise(r)

def test_vehicle_json_repo(tmp_path):
    p = str(tmp_path / "vehicle.json")
    r = VehicleJsonRepository(p)
    assert isinstance(r, Repository)
    exercise(r)
    data = json.load(open(p))
    assert data["next_id"] == 4 and [x["id"] for x in data["items"]] == [2, 3]
    r2 = VehicleJsonRepository(p)
    assert [i.to_dict() for i in r2.list_all()] == [i.to_dict() for i in r.list_all()]
    assert r2.add(Vehicle(**{'plate': 'ABJ-77', 'model': 'Corolla', 'mileage': 500, 'status': 'in_service'})).id == 4
    assert VehicleJsonRepository(p).count() == 3
    assert VehicleJsonRepository(str(tmp_path / "none.json")).count() == 0

def test_vehicle_fake_repo():
    r = FakeVehicleRepository()
    assert isinstance(r, VehicleMemoryRepository) and r.calls == []
    a = r.add(Vehicle(**{'plate': 'LAG-123', 'model': 'Hilux', 'mileage': 12000}))
    r.get(1); r.list_all(); r.update(a); r.delete(1)
    assert r.calls == ["add", "get", "list_all", "update", "delete"]
    assert r.count() == 0

def test_vehicle_service():
    repo, nt = VehicleMemoryRepository(), FakeNotifier()
    s = VehicleService(repo, nt)
    a = s.create(**{'plate': 'LAG-123', 'model': 'Hilux', 'mileage': 12000}); b = s.create(**{'plate': 'ABJ-77', 'model': 'Corolla', 'mileage': 500, 'status': 'in_service'})
    assert (a.id, b.id) == (1, 2)
    assert nt.events == [("vehicle.created", {'status': 'active', 'plate': 'LAG-123', 'model': 'Hilux', 'mileage': 12000, 'id': 1}), ("vehicle.created", {'status': 'in_service', 'plate': 'ABJ-77', 'model': 'Corolla', 'mileage': 500, 'id': 2})]
    assert s.get(1).to_dict() == {'status': 'active', 'plate': 'LAG-123', 'model': 'Hilux', 'mileage': 12000, 'id': 1} and [i.id for i in s.list_all()] == [1, 2]
    u = s.update(1, mileage=15000)
    assert u.mileage == 15000 and nt.events[-1][0] == "vehicle.updated" and nt.events[-1][1]["mileage"] == 15000
    s.delete(2)
    assert nt.events[-1] == ("vehicle.deleted", {"id": 2}) and [i.id for i in s.list_all()] == [1]
    n_events = len(nt.events)
    for call in (lambda: s.get(2), lambda: s.delete(2), lambda: s.update(2, mileage=15000)):
        with pytest.raises(NotFoundError):
            call()
    for over in [{'plate': ''}, {'mileage': -1}, {'status': 'scrapped'}]:
        with pytest.raises(ValidationError):
            s.create(**{**{'plate': 'LAG-123', 'model': 'Hilux', 'mileage': 12000}, **over})
        with pytest.raises(ValidationError):
            s.update(1, **over)
    assert len(nt.events) == n_events and repo.count() == 1
    assert s.get(1).mileage == 15000
