import pytest
from errors import NotFoundError, ValidationError
from models import Event
from repo import EventRepository
from commands import validate_event, CreateEventHandler, UpdateEventHandler, DeleteEventHandler
from queries import GetEventHandler, ListEventsHandler

def test_event_model_and_repo():
    m = Event(**{'title': 'Opening Night', 'venue_id': 1, 'date': '2026-05-01', 'seats_left': 100})
    assert m.id == 0
    assert m.to_dict() == {'title': 'Opening Night', 'venue_id': 1, 'date': '2026-05-01', 'seats_left': 100, 'id': 0}
    r = EventRepository()
    a = r.add(Event(**{'title': 'Opening Night', 'venue_id': 1, 'date': '2026-05-01', 'seats_left': 100})); b = r.add(Event(**{'title': 'Late Show', 'venue_id': 2, 'date': '2026-05-02', 'seats_left': 40}))
    assert (a.id, b.id) == (1, 2)
    assert r.find_by_venue_id(1) == [a]
    assert r.find_by_venue_id("zzz-none") == []

def test_event_commands_queries():
    repo = EventRepository()
    create, update, delete = CreateEventHandler(repo), UpdateEventHandler(repo), DeleteEventHandler(repo)
    get, lst = GetEventHandler(repo), ListEventsHandler(repo)
    a = create.handle(**{'title': 'Opening Night', 'venue_id': 1, 'date': '2026-05-01', 'seats_left': 100}); b = create.handle(**{'title': 'Late Show', 'venue_id': 2, 'date': '2026-05-02', 'seats_left': 40})
    assert (a.id, b.id) == (1, 2)
    assert get.handle(1).to_dict() == {'title': 'Opening Night', 'venue_id': 1, 'date': '2026-05-01', 'seats_left': 100, 'id': 1}
    assert [i.id for i in lst.handle()] == [1, 2]
    u = update.handle(1, seats_left=90)
    assert u.seats_left == 90 and get.handle(1).seats_left == 90 and u.id == 1
    assert delete.handle(1) is None
    for call in (lambda: get.handle(1), lambda: delete.handle(1), lambda: update.handle(1, seats_left=90)):
        with pytest.raises(NotFoundError):
            call()
    assert [i.id for i in lst.handle()] == [2]
    assert create.handle(**{'title': 'Opening Night', 'venue_id': 1, 'date': '2026-05-01', 'seats_left': 100}).id == 3

def test_event_validation():
    assert validate_event(Event(**{'title': 'Opening Night', 'venue_id': 1, 'date': '2026-05-01', 'seats_left': 100})) is None
    repo = EventRepository()
    create, update = CreateEventHandler(repo), UpdateEventHandler(repo)
    for over in [{'title': '  '}, {'date': 'May 1'}, {'date': '2026-5-1'}, {'seats_left': -1}]:
        with pytest.raises(ValidationError):
            validate_event(Event(**{**{'title': 'Opening Night', 'venue_id': 1, 'date': '2026-05-01', 'seats_left': 100}, **over}))
        with pytest.raises(ValidationError):
            create.handle(**{**{'title': 'Opening Night', 'venue_id': 1, 'date': '2026-05-01', 'seats_left': 100}, **over})
    assert repo.count() == 0
    a = create.handle(**{'title': 'Opening Night', 'venue_id': 1, 'date': '2026-05-01', 'seats_left': 100})
    for over in [{'title': '  '}, {'date': 'May 1'}, {'date': '2026-5-1'}, {'seats_left': -1}]:
        with pytest.raises(ValidationError):
            update.handle(a.id, **over)
    assert repo.get(a.id).to_dict() == {'title': 'Opening Night', 'venue_id': 1, 'date': '2026-05-01', 'seats_left': 100, 'id': 1}
