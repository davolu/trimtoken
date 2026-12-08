import pytest
from errors import NotFoundError, ValidationError
from models import Promo
from repo import PromoRepository
from commands import validate_promo, CreatePromoHandler, UpdatePromoHandler, DeletePromoHandler
from queries import GetPromoHandler, ListPromosHandler

def test_promo_model_and_repo():
    m = Promo(**{'code': 'SAVE10', 'percent': 10})
    assert m.id == 0
    assert m.to_dict() == {'code': 'SAVE10', 'percent': 10, 'id': 0}
    r = PromoRepository()
    a = r.add(Promo(**{'code': 'SAVE10', 'percent': 10})); b = r.add(Promo(**{'code': 'VIP50', 'percent': 50}))
    assert (a.id, b.id) == (1, 2)
    assert r.find_by_code('SAVE10') == [a]
    assert r.find_by_code("zzz-none") == []

def test_promo_commands_queries():
    repo = PromoRepository()
    create, update, delete = CreatePromoHandler(repo), UpdatePromoHandler(repo), DeletePromoHandler(repo)
    get, lst = GetPromoHandler(repo), ListPromosHandler(repo)
    a = create.handle(**{'code': 'SAVE10', 'percent': 10}); b = create.handle(**{'code': 'VIP50', 'percent': 50})
    assert (a.id, b.id) == (1, 2)
    assert get.handle(1).to_dict() == {'code': 'SAVE10', 'percent': 10, 'id': 1}
    assert [i.id for i in lst.handle()] == [1, 2]
    u = update.handle(1, percent=15)
    assert u.percent == 15 and get.handle(1).percent == 15 and u.id == 1
    assert delete.handle(1) is None
    for call in (lambda: get.handle(1), lambda: delete.handle(1), lambda: update.handle(1, percent=15)):
        with pytest.raises(NotFoundError):
            call()
    assert [i.id for i in lst.handle()] == [2]
    assert create.handle(**{'code': 'SAVE10', 'percent': 10}).id == 3

def test_promo_validation():
    assert validate_promo(Promo(**{'code': 'SAVE10', 'percent': 10})) is None
    repo = PromoRepository()
    create, update = CreatePromoHandler(repo), UpdatePromoHandler(repo)
    for over in [{'code': 'save10'}, {'code': 'AB1'}, {'code': 'TOOLONGCODE1'}, {'code': 'SAVE-10'}, {'percent': 0}, {'percent': 91}]:
        with pytest.raises(ValidationError):
            validate_promo(Promo(**{**{'code': 'SAVE10', 'percent': 10}, **over}))
        with pytest.raises(ValidationError):
            create.handle(**{**{'code': 'SAVE10', 'percent': 10}, **over})
    assert repo.count() == 0
    a = create.handle(**{'code': 'SAVE10', 'percent': 10})
    for over in [{'code': 'save10'}, {'code': 'AB1'}, {'code': 'TOOLONGCODE1'}, {'code': 'SAVE-10'}, {'percent': 0}, {'percent': 91}]:
        with pytest.raises(ValidationError):
            update.handle(a.id, **over)
    assert repo.get(a.id).to_dict() == {'code': 'SAVE10', 'percent': 10, 'id': 1}
