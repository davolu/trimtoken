import pytest
from errors import NotFoundError, ValidationError
from models import Member
from repo import MemberRepository
from services import MemberService
from handlers import create_member, get_member, list_members, delete_member


def test_member_model_and_repo():
    m = Member(**{'name': 'Ada', 'email': 'ada@example.com'})
    assert m.id == 0
    assert m.to_dict() == {'name': 'Ada', 'email': 'ada@example.com', 'id': 0}
    r = MemberRepository()
    a = r.add(Member(**{'name': 'Ada', 'email': 'ada@example.com'})); b = r.add(Member(**{'name': 'Bob', 'email': 'bob@example.com'}))
    assert (a.id, b.id) == (1, 2)
    assert r.find_by_email('ada@example.com') == [a]
    assert r.find_by_email("zzz-none") == []

def test_member_service_crud():
    s = MemberService(MemberRepository())
    a = s.create(**{'name': 'Ada', 'email': 'ada@example.com'}); b = s.create(**{'name': 'Bob', 'email': 'bob@example.com'})
    assert (a.id, b.id) == (1, 2)
    assert s.get(1).to_dict() == {'name': 'Ada', 'email': 'ada@example.com', 'id': 1}
    assert [i.id for i in s.list_all()] == [1, 2]
    u = s.update(1, name='Ada K')
    assert u.name == 'Ada K' and s.get(1).name == 'Ada K' and u.id == 1
    s.delete(1)
    with pytest.raises(NotFoundError):
        s.get(1)
    with pytest.raises(NotFoundError):
        s.delete(1)
    with pytest.raises(NotFoundError):
        s.update(1, name='Ada K')
    assert [i.id for i in s.list_all()] == [2]
    assert s.create(**{'name': 'Ada', 'email': 'ada@example.com'}).id == 3

def test_member_validation():
    s = MemberService(MemberRepository())
    for over in [{'name': ' '}, {'email': 'ada.example.com'}]:
        with pytest.raises(ValidationError):
            s.create(**{**{'name': 'Ada', 'email': 'ada@example.com'}, **over})
    assert s.list_all() == []
    a = s.create(**{'name': 'Ada', 'email': 'ada@example.com'})
    for over in [{'name': ' '}, {'email': 'ada.example.com'}]:
        with pytest.raises(ValidationError):
            s.update(a.id, **over)
    assert s.get(a.id).to_dict() == {'name': 'Ada', 'email': 'ada@example.com', 'id': 1}

def test_member_handlers():
    s = MemberService(MemberRepository())
    r = create_member(s, {'name': 'Ada', 'email': 'ada@example.com'})
    assert r == {"status": 201, "data": {'name': 'Ada', 'email': 'ada@example.com', 'id': 1}}
    bad = create_member(s, {**{'name': 'Ada', 'email': 'ada@example.com'}, **{'name': ' '}})
    assert bad["status"] == 400 and isinstance(bad["error"], str) and "data" not in bad
    create_member(s, {'name': 'Bob', 'email': 'bob@example.com'})
    assert get_member(s, 1) == {"status": 200, "data": {'name': 'Ada', 'email': 'ada@example.com', 'id': 1}}
    g = get_member(s, 99)
    assert g["status"] == 404 and isinstance(g["error"], str)
    l = list_members(s)
    assert l["status"] == 200 and [d["id"] for d in l["data"]] == [1, 2]
    assert delete_member(s, 1) == {"status": 200, "data": {"deleted": 1}}
    assert delete_member(s, 1)["status"] == 404
    assert [d["id"] for d in list_members(s)["data"]] == [2]

