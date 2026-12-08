import pytest
from errors import NotFoundError, ValidationError
from adapters import VehicleMemoryRepository, RepairMemoryRepository, RefuelMemoryRepository, FakeNotifier
from services import VehicleService, RepairService, RefuelService, service_due

def test_add_mileage():
    nt = FakeNotifier()
    s = VehicleService(VehicleMemoryRepository(), nt)
    v = s.create(plate="LAG-1", model="Hilux", mileage=1000)
    assert s.add_mileage(v.id, 250).mileage == 1250
    assert s.get(v.id).mileage == 1250
    for bad in (0, -5):
        with pytest.raises(ValidationError):
            s.add_mileage(v.id, bad)
    assert s.get(v.id).mileage == 1250
    assert len(nt.events) == 1
    with pytest.raises(NotFoundError):
        s.add_mileage(99, 10)

def test_vehicle_status_flow():
    s = VehicleService(VehicleMemoryRepository(), FakeNotifier())
    v = s.create(plate="LAG-1", model="Hilux", mileage=0)
    with pytest.raises(ValidationError):
        s.release(v.id)
    assert s.send_to_service(v.id).status == "in_service"
    assert s.get(v.id).status == "in_service"
    with pytest.raises(ValidationError):
        s.send_to_service(v.id)
    assert s.release(v.id).status == "active"
    assert s.send_to_service(v.id).status == "in_service"
    assert s.retire(v.id).status == "retired"
    for call in (s.retire, s.send_to_service, s.release):
        with pytest.raises(ValidationError):
            call(v.id)
    assert s.get(v.id).status == "retired"
    w = s.create(plate="ABJ-2", model="Corolla", mileage=0)
    assert s.retire(w.id).status == "retired"
    with pytest.raises(NotFoundError):
        s.retire(99)

def test_open_repairs():
    s = RepairService(RepairMemoryRepository(), FakeNotifier())
    s.create(vehicle_id=1, description="oil", cost=45.0)
    s.create(vehicle_id=1, description="brakes", cost=120.5)
    s.create(vehicle_id=2, description="tyres", cost=300.0)
    s.create(vehicle_id=1, description="wipers", cost=45.0)
    s.create(vehicle_id=1, description="paint", cost=500.0, done=True)
    assert [r.description for r in s.open_repairs(1)] == ["brakes", "oil", "wipers"]
    assert s.open_repairs(9) == []

def test_total_fuel_cost():
    s = RefuelService(RefuelMemoryRepository(), FakeNotifier())
    s.create(vehicle_id=1, litres=40.0, price_per_litre=1.5)
    s.create(vehicle_id=1, litres=10.0, price_per_litre=1.55)
    s.create(vehicle_id=2, litres=20.0, price_per_litre=2.0)
    assert s.total_fuel_cost(1) == 75.5
    assert s.total_fuel_cost(2) == 40.0
    assert s.total_fuel_cost(9) == 0.0

def test_service_due():
    assert service_due(20000, 10000) is True
    assert service_due(19999, 10000) is False
    assert service_due(5000, 0, 5000) is True
    assert service_due(4999, 0, interval=5000) is False
    with pytest.raises(ValueError):
        service_due(100, 200)
