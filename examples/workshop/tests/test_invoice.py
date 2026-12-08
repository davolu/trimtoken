import pytest
from errors import ValidationError
from models import Invoice
from repo import InvoiceRepository
from services import InvoiceService
from handlers import create_invoice, list_invoices


def test_invoice_model_and_repo():
    model = Invoice(job_id=1, amount=12.5, note="labour")
    assert model.to_dict() == {"job_id": 1, "amount": 12.5, "note": "labour", "id": 0}
    store = InvoiceRepository()
    first = store.add(Invoice(job_id=1, amount=12.5, note="labour"))
    store.add(Invoice(job_id=2, amount=4.0, note="parts"))
    assert store.find_by_job_id(1) == [first]


def test_invoice_validation_and_handlers():
    service = InvoiceService(InvoiceRepository())
    saved = service.create(job_id=1, amount=12.5, note="labour")
    assert saved.id == 1
    for overrides in ({"amount": 0}, {"amount": -1}, {"note": "  "}):
        payload = {"job_id": 1, "amount": 2.0, "note": "ok"}
        payload.update(overrides)
        with pytest.raises(ValidationError):
            service.create(**payload)
    with pytest.raises(ValidationError):
        service.update(saved.id, amount=0)
    assert service.get(saved.id).amount == 12.5
    assert create_invoice(service, {"job_id": 1, "amount": 3.0, "note": "parts"})["status"] == 201
    assert [row["id"] for row in list_invoices(service)["data"]] == [1, 2]
