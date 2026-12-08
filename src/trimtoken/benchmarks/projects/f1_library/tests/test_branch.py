import pytest
from errors import NotFoundError, ValidationError
from models import Branch
from repo import BranchRepository
from services import BranchService
from handlers import create_branch, get_branch, list_branches, delete_branch


def test_branch_model_and_repo():
    m = Branch(**{'name': 'Central', 'city': 'Leeds', 'opening_hour': 9})
    assert m.id == 0
    assert m.to_dict() == {'name': 'Central', 'city': 'Leeds', 'opening_hour': 9, 'id': 0}
    r = BranchRepository()
    a = r.add(Branch(**{'name': 'Central', 'city': 'Leeds', 'opening_hour': 9})); b = r.add(Branch(**{'name': 'Riverside', 'city': 'York', 'opening_hour': 8}))
    assert (a.id, b.id) == (1, 2)
    assert r.find_by_city('Leeds') == [a]
    assert r.find_by_city("zzz-none") == []

def test_branch_service_crud():
    s = BranchService(BranchRepository())
    a = s.create(**{'name': 'Central', 'city': 'Leeds', 'opening_hour': 9}); b = s.create(**{'name': 'Riverside', 'city': 'York', 'opening_hour': 8})
    assert (a.id, b.id) == (1, 2)
    assert s.get(1).to_dict() == {'name': 'Central', 'city': 'Leeds', 'opening_hour': 9, 'id': 1}
    assert [i.id for i in s.list_all()] == [1, 2]
    u = s.update(1, city='Hull')
    assert u.city == 'Hull' and s.get(1).city == 'Hull' and u.id == 1
    s.delete(1)
    with pytest.raises(NotFoundError):
        s.get(1)
    with pytest.raises(NotFoundError):
        s.delete(1)
    with pytest.raises(NotFoundError):
        s.update(1, city='Hull')
    assert [i.id for i in s.list_all()] == [2]
    assert s.create(**{'name': 'Central', 'city': 'Leeds', 'opening_hour': 9}).id == 3

def test_branch_validation():
    s = BranchService(BranchRepository())
    for over in [{'name': '  '}, {'opening_hour': -1}, {'opening_hour': 24}]:
        with pytest.raises(ValidationError):
            s.create(**{**{'name': 'Central', 'city': 'Leeds', 'opening_hour': 9}, **over})
    assert s.list_all() == []
    a = s.create(**{'name': 'Central', 'city': 'Leeds', 'opening_hour': 9})
    for over in [{'name': '  '}, {'opening_hour': -1}, {'opening_hour': 24}]:
        with pytest.raises(ValidationError):
            s.update(a.id, **over)
    assert s.get(a.id).to_dict() == {'name': 'Central', 'city': 'Leeds', 'opening_hour': 9, 'id': 1}

def test_branch_handlers():
    s = BranchService(BranchRepository())
    r = create_branch(s, {'name': 'Central', 'city': 'Leeds', 'opening_hour': 9})
    assert r == {"status": 201, "data": {'name': 'Central', 'city': 'Leeds', 'opening_hour': 9, 'id': 1}}
    bad = create_branch(s, {**{'name': 'Central', 'city': 'Leeds', 'opening_hour': 9}, **{'name': '  '}})
    assert bad["status"] == 400 and isinstance(bad["error"], str) and "data" not in bad
    create_branch(s, {'name': 'Riverside', 'city': 'York', 'opening_hour': 8})
    assert get_branch(s, 1) == {"status": 200, "data": {'name': 'Central', 'city': 'Leeds', 'opening_hour': 9, 'id': 1}}
    g = get_branch(s, 99)
    assert g["status"] == 404 and isinstance(g["error"], str)
    l = list_branches(s)
    assert l["status"] == 200 and [d["id"] for d in l["data"]] == [1, 2]
    assert delete_branch(s, 1) == {"status": 200, "data": {"deleted": 1}}
    assert delete_branch(s, 1)["status"] == 404
    assert [d["id"] for d in list_branches(s)["data"]] == [2]

