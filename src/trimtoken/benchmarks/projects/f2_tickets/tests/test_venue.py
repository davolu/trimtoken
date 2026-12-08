import pytest
from errors import NotFoundError, ValidationError
from models import Venue
from repo import VenueRepository
from commands import validate_venue, CreateVenueHandler, UpdateVenueHandler, DeleteVenueHandler
from queries import GetVenueHandler, ListVenuesHandler

def test_venue_model_and_repo():
    m = Venue(**{'name': 'Hall A', 'capacity': 500})
    assert m.id == 0
    assert m.to_dict() == {'name': 'Hall A', 'capacity': 500, 'id': 0}
    r = VenueRepository()
    a = r.add(Venue(**{'name': 'Hall A', 'capacity': 500})); b = r.add(Venue(**{'name': 'Club B', 'capacity': 120}))
    assert (a.id, b.id) == (1, 2)
    assert r.find_by_name('Hall A') == [a]
    assert r.find_by_name("zzz-none") == []

def test_venue_commands_queries():
    repo = VenueRepository()
    create, update, delete = CreateVenueHandler(repo), UpdateVenueHandler(repo), DeleteVenueHandler(repo)
    get, lst = GetVenueHandler(repo), ListVenuesHandler(repo)
    a = create.handle(**{'name': 'Hall A', 'capacity': 500}); b = create.handle(**{'name': 'Club B', 'capacity': 120})
    assert (a.id, b.id) == (1, 2)
    assert get.handle(1).to_dict() == {'name': 'Hall A', 'capacity': 500, 'id': 1}
    assert [i.id for i in lst.handle()] == [1, 2]
    u = update.handle(1, capacity=650)
    assert u.capacity == 650 and get.handle(1).capacity == 650 and u.id == 1
    assert delete.handle(1) is None
    for call in (lambda: get.handle(1), lambda: delete.handle(1), lambda: update.handle(1, capacity=650)):
        with pytest.raises(NotFoundError):
            call()
    assert [i.id for i in lst.handle()] == [2]
    assert create.handle(**{'name': 'Hall A', 'capacity': 500}).id == 3

def test_venue_validation():
    assert validate_venue(Venue(**{'name': 'Hall A', 'capacity': 500})) is None
    repo = VenueRepository()
    create, update = CreateVenueHandler(repo), UpdateVenueHandler(repo)
    for over in [{'name': ''}, {'capacity': 0}]:
        with pytest.raises(ValidationError):
            validate_venue(Venue(**{**{'name': 'Hall A', 'capacity': 500}, **over}))
        with pytest.raises(ValidationError):
            create.handle(**{**{'name': 'Hall A', 'capacity': 500}, **over})
    assert repo.count() == 0
    a = create.handle(**{'name': 'Hall A', 'capacity': 500})
    for over in [{'name': ''}, {'capacity': 0}]:
        with pytest.raises(ValidationError):
            update.handle(a.id, **over)
    assert repo.get(a.id).to_dict() == {'name': 'Hall A', 'capacity': 500, 'id': 1}
