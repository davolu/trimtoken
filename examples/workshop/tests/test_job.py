import pytest
from errors import NotFoundError, ValidationError
from models import Job
from repo import JobRepository
from services import JobService
from handlers import create_job, delete_job, get_job, list_jobs


def test_job_defaults_and_finder():
    model = Job(bike_id=1, mechanic_id=2, hours=3)
    assert model.status == "open" and model.id == 0
    store = JobRepository()
    first = store.add(Job(bike_id=1, mechanic_id=2, hours=3))
    store.add(Job(bike_id=4, mechanic_id=2, hours=2))
    assert store.find_by_bike_id(1) == [first]


def test_job_service_and_handlers():
    service = JobService(JobRepository())
    created = create_job(service, {"bike_id": 1, "mechanic_id": 2, "hours": 3})
    assert created == {
        "status": 201,
        "data": {"bike_id": 1, "mechanic_id": 2, "hours": 3, "status": "open", "id": 1},
    }
    assert create_job(service, {"bike_id": 1, "mechanic_id": 2, "hours": 0})["status"] == 400
    assert get_job(service, 1)["status"] == 200
    assert [row["id"] for row in list_jobs(service)["data"]] == [1]
    assert delete_job(service, 1)["data"] == {"deleted": 1}
    assert delete_job(service, 1)["status"] == 404


def test_job_validation():
    service = JobService(JobRepository())
    saved = service.create(bike_id=1, mechanic_id=2, hours=3)
    for hours in (0, 41):
        with pytest.raises(ValidationError):
            service.update(saved.id, hours=hours)
    with pytest.raises(ValidationError):
        service.update(saved.id, status="nope")
    assert service.get(saved.id).hours == 3 and service.get(saved.id).status == "open"
    with pytest.raises(NotFoundError):
        service.get(8)
