
from commands import PayTicketHandler, RefundTicketHandler, SellSeatsHandler, CreateTicketHandler, CreateEventHandler
from queries import EventTicketsHandler, EventRevenueHandler, apply_discount
from repo import TicketRepository, EventRepository
from errors import NotFoundError, ValidationError
import pytest

def test_ticket_pay_refund():
    repo = TicketRepository()
    mk = CreateTicketHandler(repo)
    a = mk.handle(event_id=1, holder="Ada", price=25.0)
    b = mk.handle(event_id=1, holder="Bob", price=30.0)
    pay, refund = PayTicketHandler(repo), RefundTicketHandler(repo)
    with pytest.raises(ValidationError):
        refund.handle(a.id)
    assert pay.handle(a.id).status == "paid"
    assert repo.get(a.id).status == "paid"
    with pytest.raises(ValidationError):
        pay.handle(a.id)
    assert refund.handle(a.id).status == "refunded"
    with pytest.raises(ValidationError):
        refund.handle(a.id)
    with pytest.raises(ValidationError):
        pay.handle(a.id)
    assert repo.get(b.id).status == "reserved"
    with pytest.raises(NotFoundError):
        pay.handle(99)

def test_sell_seats():
    repo = EventRepository()
    e = CreateEventHandler(repo).handle(title="Gig", venue_id=1, date="2026-06-01", seats_left=10)
    sell = SellSeatsHandler(repo)
    assert sell.handle(e.id, 4).seats_left == 6
    assert repo.get(e.id).seats_left == 6
    for bad in (0, -2, 7):
        with pytest.raises(ValidationError):
            sell.handle(e.id, bad)
    assert repo.get(e.id).seats_left == 6
    assert sell.handle(e.id, 6).seats_left == 0
    with pytest.raises(ValidationError):
        sell.handle(e.id, 1)
    with pytest.raises(NotFoundError):
        sell.handle(99, 1)

def test_event_tickets_and_revenue():
    repo = TicketRepository()
    mk = CreateTicketHandler(repo)
    a = mk.handle(event_id=1, holder="Ada", price=25.0)
    b = mk.handle(event_id=1, holder="Bob", price=40.0)
    c = mk.handle(event_id=1, holder="Cy", price=25.0)
    d = mk.handle(event_id=2, holder="Di", price=99.0)
    e = mk.handle(event_id=1, holder="Ed", price=60.0)
    pay = PayTicketHandler(repo)
    for t in (a, b, d, e):
        pay.handle(t.id)
    RefundTicketHandler(repo).handle(e.id)
    q = EventTicketsHandler(repo)
    assert [t.holder for t in q.handle(1)] == ["Bob", "Ada", "Cy"]
    assert q.handle(7) == []
    rev = EventRevenueHandler(repo)
    assert rev.handle(1) == 65.0
    assert rev.handle(2) == 99.0
    assert rev.handle(7) == 0.0

def test_apply_discount():
    assert apply_discount(80.0, 25) == 60.0
    assert apply_discount(19.99, 10) == 17.99
    assert apply_discount(50.0, 0) == 50.0
    assert apply_discount(50.0, 100) == 0.0
    for bad in (-1, 101):
        with pytest.raises(ValueError):
            apply_discount(10.0, bad)
