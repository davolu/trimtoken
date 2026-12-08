import pytest
from errors import NotFoundError, ValidationError
from models import Fine
from repo import FineRepository
from services import FineService
from handlers import create_fine, get_fine, list_fines, delete_fine


def test_fine_model_and_repo():
    m = Fine(**{'member_id': 1, 'amount': 2.5, 'reason': 'late'})
    assert m.id == 0
    assert m.to_dict() == {'member_id': 1, 'amount': 2.5, 'reason': 'late', 'id': 0}
    r = FineRepository()
    a = r.add(Fine(**{'member_id': 1, 'amount': 2.5, 'reason': 'late'})); b = r.add(Fine(**{'member_id': 2, 'amount': 1.0, 'reason': 'damage'}))
    assert (a.id, b.id) == (1, 2)
    assert r.find_by_member_id(1) == [a]
    assert r.find_by_member_id("zzz-none") == []

def test_fine_service_crud():
    s = FineService(FineRepository())
    a = s.create(**{'member_id': 1, 'amount': 2.5, 'reason': 'late'}); b = s.create(**{'member_id': 2, 'amount': 1.0, 'reason': 'damage'})
    assert (a.id, b.id) == (1, 2)
    assert s.get(1).to_dict() == {'member_id': 1, 'amount': 2.5, 'reason': 'late', 'id': 1}
    assert [i.id for i in s.list_all()] == [1, 2]
    u = s.update(1, amount=3.75)
    assert u.amount == 3.75 and s.get(1).amount == 3.75 and u.id == 1
    s.delete(1)
    with pytest.raises(NotFoundError):
        s.get(1)
    with pytest.raises(NotFoundError):
        s.delete(1)
    with pytest.raises(NotFoundError):
        s.update(1, amount=3.75)
    assert [i.id for i in s.list_all()] == [2]
    assert s.create(**{'member_id': 1, 'amount': 2.5, 'reason': 'late'}).id == 3

def test_fine_validation():
    s = FineService(FineRepository())
    for over in [{'amount': 0}, {'amount': -1.5}, {'reason': ' '}]:
        with pytest.raises(ValidationError):
            s.create(**{**{'member_id': 1, 'amount': 2.5, 'reason': 'late'}, **over})
    assert s.list_all() == []
    a = s.create(**{'member_id': 1, 'amount': 2.5, 'reason': 'late'})
    for over in [{'amount': 0}, {'amount': -1.5}, {'reason': ' '}]:
        with pytest.raises(ValidationError):
            s.update(a.id, **over)
    assert s.get(a.id).to_dict() == {'member_id': 1, 'amount': 2.5, 'reason': 'late', 'id': 1}

def test_fine_handlers():
    s = FineService(FineRepository())
    r = create_fine(s, {'member_id': 1, 'amount': 2.5, 'reason': 'late'})
    assert r == {"status": 201, "data": {'member_id': 1, 'amount': 2.5, 'reason': 'late', 'id': 1}}
    bad = create_fine(s, {**{'member_id': 1, 'amount': 2.5, 'reason': 'late'}, **{'amount': 0}})
    assert bad["status"] == 400 and isinstance(bad["error"], str) and "data" not in bad
    create_fine(s, {'member_id': 2, 'amount': 1.0, 'reason': 'damage'})
    assert get_fine(s, 1) == {"status": 200, "data": {'member_id': 1, 'amount': 2.5, 'reason': 'late', 'id': 1}}
    g = get_fine(s, 99)
    assert g["status"] == 404 and isinstance(g["error"], str)
    l = list_fines(s)
    assert l["status"] == 200 and [d["id"] for d in l["data"]] == [1, 2]
    assert delete_fine(s, 1) == {"status": 200, "data": {"deleted": 1}}
    assert delete_fine(s, 1)["status"] == 404
    assert [d["id"] for d in list_fines(s)["data"]] == [2]
