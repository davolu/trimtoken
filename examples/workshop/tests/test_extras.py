import pytest
from errors import NotFoundError, ValidationError
from repo import BikeRepository, InvoiceRepository, JobRepository
from services import BikeService, InvoiceService, JobService, labour_charge


def test_add_mileage():
    service = BikeService(BikeRepository())
    bike = service.create(owner_id=1, model="Tour", mileage=10)
    assert service.add_mileage(bike.id, 5).mileage == 15
    assert service.get(bike.id).mileage == 15
    for bad in (0, -1):
        with pytest.raises(ValidationError):
            service.add_mileage(bike.id, bad)
    assert service.get(bike.id).mileage == 15
    with pytest.raises(NotFoundError):
        service.add_mileage(99, 1)


def test_complete_and_cancel():
    service = JobService(JobRepository())
    job = service.create(bike_id=1, mechanic_id=1, hours=2)
    assert service.complete(job.id).status == "done"
    with pytest.raises(ValidationError):
        service.complete(job.id)
    assert service.get(job.id).status == "done"
    other = service.create(bike_id=1, mechanic_id=1, hours=3)
    assert service.cancel(other.id).status == "cancelled"
    with pytest.raises(ValidationError):
        service.cancel(other.id)
    with pytest.raises(NotFoundError):
        service.complete(99)


def test_open_jobs_for_bike():
    service = JobService(JobRepository())
    service.create(bike_id=1, mechanic_id=1, hours=5)
    service.create(bike_id=1, mechanic_id=1, hours=2)
    service.create(bike_id=2, mechanic_id=1, hours=1)
    closed = service.create(bike_id=1, mechanic_id=1, hours=2)
    service.create(bike_id=1, mechanic_id=1, hours=2)
    service.complete(closed.id)
    assert [(job.hours, job.id) for job in service.open_jobs_for_bike(1)] == [(2, 2), (2, 5), (5, 1)]
    assert service.open_jobs_for_bike(9) == []


def test_total_for_job():
    service = InvoiceService(InvoiceRepository())
    service.create(job_id=1, amount=2.5, note="labour")
    service.create(job_id=1, amount=0.35, note="parts")
    service.create(job_id=2, amount=4.0, note="labour")
    assert service.total_for_job(1) == 2.85
    assert service.total_for_job(2) == 4.0
    assert service.total_for_job(9) == 0.0


def test_labour_charge():
    assert labour_charge(0) == 0.0
    assert labour_charge(-2) == 0.0
    assert labour_charge(2) == 90.0
    assert labour_charge(1, 10.5) == 10.5
    with pytest.raises(ValueError):
        labour_charge(1, -0.5)
