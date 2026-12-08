import pytest
from errors import NotFoundError, ValidationError
from models import Ticket
from repo import TicketRepository
from commands import validate_ticket, CreateTicketHandler, UpdateTicketHandler, DeleteTicketHandler
from queries import GetTicketHandler, ListTicketsHandler

def test_ticket_model_and_repo():
    m = Ticket(**{'event_id': 1, 'holder': 'Ada', 'price': 25.0})
    assert m.id == 0
    assert m.to_dict() == {'status': 'reserved', 'event_id': 1, 'holder': 'Ada', 'price': 25.0, 'id': 0}
    r = TicketRepository()
    a = r.add(Ticket(**{'event_id': 1, 'holder': 'Ada', 'price': 25.0})); b = r.add(Ticket(**{'event_id': 2, 'holder': 'Bob', 'price': 40.0, 'status': 'paid'}))
    assert (a.id, b.id) == (1, 2)
    assert r.find_by_event_id(1) == [a]
    assert r.find_by_event_id("zzz-none") == []

def test_ticket_commands_queries():
    repo = TicketRepository()
    create, update, delete = CreateTicketHandler(repo), UpdateTicketHandler(repo), DeleteTicketHandler(repo)
    get, lst = GetTicketHandler(repo), ListTicketsHandler(repo)
    a = create.handle(**{'event_id': 1, 'holder': 'Ada', 'price': 25.0}); b = create.handle(**{'event_id': 2, 'holder': 'Bob', 'price': 40.0, 'status': 'paid'})
    assert (a.id, b.id) == (1, 2)
    assert get.handle(1).to_dict() == {'status': 'reserved', 'event_id': 1, 'holder': 'Ada', 'price': 25.0, 'id': 1}
    assert [i.id for i in lst.handle()] == [1, 2]
    u = update.handle(1, price=30.0)
    assert u.price == 30.0 and get.handle(1).price == 30.0 and u.id == 1
    assert delete.handle(1) is None
    for call in (lambda: get.handle(1), lambda: delete.handle(1), lambda: update.handle(1, price=30.0)):
        with pytest.raises(NotFoundError):
            call()
    assert [i.id for i in lst.handle()] == [2]
    assert create.handle(**{'event_id': 1, 'holder': 'Ada', 'price': 25.0}).id == 3

def test_ticket_validation():
    assert validate_ticket(Ticket(**{'event_id': 1, 'holder': 'Ada', 'price': 25.0})) is None
    repo = TicketRepository()
    create, update = CreateTicketHandler(repo), UpdateTicketHandler(repo)
    for over in [{'holder': ''}, {'price': -0.01}, {'status': 'lost'}]:
        with pytest.raises(ValidationError):
            validate_ticket(Ticket(**{**{'event_id': 1, 'holder': 'Ada', 'price': 25.0}, **over}))
        with pytest.raises(ValidationError):
            create.handle(**{**{'event_id': 1, 'holder': 'Ada', 'price': 25.0}, **over})
    assert repo.count() == 0
    a = create.handle(**{'event_id': 1, 'holder': 'Ada', 'price': 25.0})
    for over in [{'holder': ''}, {'price': -0.01}, {'status': 'lost'}]:
        with pytest.raises(ValidationError):
            update.handle(a.id, **over)
    assert repo.get(a.id).to_dict() == {'status': 'reserved', 'event_id': 1, 'holder': 'Ada', 'price': 25.0, 'id': 1}
