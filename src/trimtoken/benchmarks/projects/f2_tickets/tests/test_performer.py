import pytest
from errors import NotFoundError, ValidationError
from models import Performer
from repo import PerformerRepository
from commands import validate_performer, CreatePerformerHandler, UpdatePerformerHandler, DeletePerformerHandler
from queries import GetPerformerHandler, ListPerformersHandler

def test_performer_model_and_repo():
    m = Performer(**{'name': 'The Keys', 'genre': 'rock'})
    assert m.id == 0
    assert m.to_dict() == {'name': 'The Keys', 'genre': 'rock', 'id': 0}
    r = PerformerRepository()
    a = r.add(Performer(**{'name': 'The Keys', 'genre': 'rock'})); b = r.add(Performer(**{'name': 'DJ Ola', 'genre': 'afrobeats'}))
    assert (a.id, b.id) == (1, 2)
    assert r.find_by_genre('rock') == [a]
    assert r.find_by_genre("zzz-none") == []

def test_performer_commands_queries():
    repo = PerformerRepository()
    create, update, delete = CreatePerformerHandler(repo), UpdatePerformerHandler(repo), DeletePerformerHandler(repo)
    get, lst = GetPerformerHandler(repo), ListPerformersHandler(repo)
    a = create.handle(**{'name': 'The Keys', 'genre': 'rock'}); b = create.handle(**{'name': 'DJ Ola', 'genre': 'afrobeats'})
    assert (a.id, b.id) == (1, 2)
    assert get.handle(1).to_dict() == {'name': 'The Keys', 'genre': 'rock', 'id': 1}
    assert [i.id for i in lst.handle()] == [1, 2]
    u = update.handle(1, genre='jazz')
    assert u.genre == 'jazz' and get.handle(1).genre == 'jazz' and u.id == 1
    assert delete.handle(1) is None
    for call in (lambda: get.handle(1), lambda: delete.handle(1), lambda: update.handle(1, genre='jazz')):
        with pytest.raises(NotFoundError):
            call()
    assert [i.id for i in lst.handle()] == [2]
    assert create.handle(**{'name': 'The Keys', 'genre': 'rock'}).id == 3

def test_performer_validation():
    assert validate_performer(Performer(**{'name': 'The Keys', 'genre': 'rock'})) is None
    repo = PerformerRepository()
    create, update = CreatePerformerHandler(repo), UpdatePerformerHandler(repo)
    for over in [{'name': ' '}, {'genre': ''}]:
        with pytest.raises(ValidationError):
            validate_performer(Performer(**{**{'name': 'The Keys', 'genre': 'rock'}, **over}))
        with pytest.raises(ValidationError):
            create.handle(**{**{'name': 'The Keys', 'genre': 'rock'}, **over})
    assert repo.count() == 0
    a = create.handle(**{'name': 'The Keys', 'genre': 'rock'})
    for over in [{'name': ' '}, {'genre': ''}]:
        with pytest.raises(ValidationError):
            update.handle(a.id, **over)
    assert repo.get(a.id).to_dict() == {'name': 'The Keys', 'genre': 'rock', 'id': 1}
