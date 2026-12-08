import pytest
from errors import NotFoundError, ValidationError
from models import Bike
from repo import BikeRepository
from services import BikeService
from handlers import create_bike, delete_bike, get_bike, list_bikes


def test_bike_model_and_repo():
    model = Bike(owner_id=1, model="Tour", mileage=10)
    assert model.to_dict() == {"owner_id": 1, "model": "Tour", "mileage": 10, "id": 0}
    store = BikeRepository()
    first = store.add(Bike(owner_id=1, model="Tour", mileage=10))
    store.add(Bike(owner_id=2, model="City", mileage=0))
    assert store.find_by_owner_id(1) == [first]
    assert store.find_by_owner_id(9) == []


def test_bike_service_and_handlers():
    service = BikeService(BikeRepository())
    created = create_bike(service, {"owner_id": 1, "model": "Tour", "mileage": 10})
    assert created["status"] == 201 and created["data"]["id"] == 1
    assert create_bike(service, {"owner_id": 1, "model": "  ", "mileage": 1})["status"] == 400
    assert get_bike(service, 1)["status"] == 200
    assert list_bikes(service)["status"] == 200
    assert delete_bike(service, 1)["data"] == {"deleted": 1}
    assert get_bike(service, 1)["status"] == 404


def test_bike_validation_does_not_store_bad_updates():
    service = BikeService(BikeRepository())
    bike = service.create(owner_id=1, model="Tour", mileage=4)
    with pytest.raises(ValidationError):
        service.create(owner_id=1, model="Tour", mileage=-1)
    with pytest.raises(ValidationError):
        service.update(bike.id, mileage=-3)
    assert service.get(bike.id).mileage == 4
    with pytest.raises(NotFoundError):
        service.update(99, mileage=1)
