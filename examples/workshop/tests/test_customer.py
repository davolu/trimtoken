import pytest
from errors import NotFoundError, ValidationError
from models import Customer
from repo import CustomerRepository
from services import CustomerService
from handlers import create_customer, delete_customer, get_customer, list_customers


def test_customer_model_and_repo():
    model = Customer(name="Ada", phone="5550100")
    assert model.id == 0
    assert model.to_dict() == {"name": "Ada", "phone": "5550100", "id": 0}
    store = CustomerRepository()
    first = store.add(Customer(name="Ada", phone="5550100"))
    second = store.add(Customer(name="Bea", phone="5550199"))
    assert (first.id, second.id) == (1, 2)
    assert store.find_by_phone("5550100") == [first]
    assert store.find_by_phone("000") == []


def test_customer_service_crud():
    service = CustomerService(CustomerRepository())
    first = service.create(name="Ada", phone="5550100")
    second = service.create(name="Bea", phone="5550199")
    assert (first.id, second.id) == (1, 2)
    assert service.get(1).to_dict() == {"name": "Ada", "phone": "5550100", "id": 1}
    assert [item.id for item in service.list_all()] == [1, 2]
    updated = service.update(1, phone="5550111")
    assert updated.phone == "5550111" and service.get(1).phone == "5550111"
    service.delete(1)
    with pytest.raises(NotFoundError):
        service.get(1)
    assert [item.id for item in service.list_all()] == [2]
    assert service.create(name="Cy", phone="5550122").id == 3


def test_customer_validation():
    service = CustomerService(CustomerRepository())
    for overrides in ({"name": "  "}, {"phone": "12a"}):
        payload = {"name": "Ada", "phone": "5550100"}
        payload.update(overrides)
        with pytest.raises(ValidationError):
            service.create(**payload)
    assert service.list_all() == []
    saved = service.create(name="Ada", phone="5550100")
    for overrides in ({"name": ""}, {"phone": "nope"}):
        with pytest.raises(ValidationError):
            service.update(saved.id, **overrides)
    assert service.get(saved.id).phone == "5550100"


def test_customer_handlers():
    service = CustomerService(CustomerRepository())
    created = create_customer(service, {"name": "Ada", "phone": "5550100"})
    assert created == {"status": 201, "data": {"name": "Ada", "phone": "5550100", "id": 1}}
    bad = create_customer(service, {"name": "", "phone": "5550100"})
    assert bad["status"] == 400 and "data" not in bad
    create_customer(service, {"name": "Bea", "phone": "5550199"})
    assert get_customer(service, 1)["status"] == 200
    assert get_customer(service, 99)["status"] == 404
    assert [row["id"] for row in list_customers(service)["data"]] == [1, 2]
    assert delete_customer(service, 1) == {"status": 200, "data": {"deleted": 1}}
    assert delete_customer(service, 1)["status"] == 404
