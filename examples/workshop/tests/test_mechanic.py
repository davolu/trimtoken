import pytest
from errors import ValidationError
from models import Mechanic
from repo import MechanicRepository
from services import MechanicService
from handlers import create_mechanic, list_mechanics


def test_mechanic_model_and_repo():
    model = Mechanic(name="Mo", grade=3)
    assert model.to_dict()["grade"] == 3 and model.id == 0
    store = MechanicRepository()
    first = store.add(Mechanic(name="Mo", grade=3))
    store.add(Mechanic(name="Ned", grade=5))
    assert store.find_by_grade(3) == [first]


def test_mechanic_grade_bounds():
    service = MechanicService(MechanicRepository())
    assert service.create(name="Mo", grade=1).grade == 1
    assert service.create(name="Ned", grade=5).id == 2
    for grade in (0, 6):
        with pytest.raises(ValidationError):
            service.create(name="Ox", grade=grade)
    with pytest.raises(ValidationError):
        service.create(name="  ", grade=2)
    saved = service.create(name="Pat", grade=2)
    with pytest.raises(ValidationError):
        service.update(saved.id, grade=0)
    assert service.get(saved.id).grade == 2
    assert create_mechanic(service, {"name": "Qu", "grade": 4})["status"] == 201
    assert list_mechanics(service)["status"] == 200
