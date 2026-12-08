import pytest
from errors import NotFoundError, ValidationError
from models import Loan
from repo import LoanRepository
from services import LoanService
from handlers import create_loan, get_loan, list_loans, delete_loan


def test_loan_model_and_repo():
    m = Loan(**{'member_id': 1, 'book_id': 2, 'days': 14})
    assert m.id == 0
    assert m.to_dict() == {'status': 'open', 'member_id': 1, 'book_id': 2, 'days': 14, 'id': 0}
    r = LoanRepository()
    a = r.add(Loan(**{'member_id': 1, 'book_id': 2, 'days': 14})); b = r.add(Loan(**{'member_id': 2, 'book_id': 1, 'days': 7, 'status': 'returned'}))
    assert (a.id, b.id) == (1, 2)
    assert r.find_by_member_id(1) == [a]
    assert r.find_by_member_id("zzz-none") == []

def test_loan_service_crud():
    s = LoanService(LoanRepository())
    a = s.create(**{'member_id': 1, 'book_id': 2, 'days': 14}); b = s.create(**{'member_id': 2, 'book_id': 1, 'days': 7, 'status': 'returned'})
    assert (a.id, b.id) == (1, 2)
    assert s.get(1).to_dict() == {'status': 'open', 'member_id': 1, 'book_id': 2, 'days': 14, 'id': 1}
    assert [i.id for i in s.list_all()] == [1, 2]
    u = s.update(1, days=21)
    assert u.days == 21 and s.get(1).days == 21 and u.id == 1
    s.delete(1)
    with pytest.raises(NotFoundError):
        s.get(1)
    with pytest.raises(NotFoundError):
        s.delete(1)
    with pytest.raises(NotFoundError):
        s.update(1, days=21)
    assert [i.id for i in s.list_all()] == [2]
    assert s.create(**{'member_id': 1, 'book_id': 2, 'days': 14}).id == 3

def test_loan_validation():
    s = LoanService(LoanRepository())
    for over in [{'days': 0}, {'days': 61}, {'status': 'gone'}]:
        with pytest.raises(ValidationError):
            s.create(**{**{'member_id': 1, 'book_id': 2, 'days': 14}, **over})
    assert s.list_all() == []
    a = s.create(**{'member_id': 1, 'book_id': 2, 'days': 14})
    for over in [{'days': 0}, {'days': 61}, {'status': 'gone'}]:
        with pytest.raises(ValidationError):
            s.update(a.id, **over)
    assert s.get(a.id).to_dict() == {'status': 'open', 'member_id': 1, 'book_id': 2, 'days': 14, 'id': 1}

def test_loan_handlers():
    s = LoanService(LoanRepository())
    r = create_loan(s, {'member_id': 1, 'book_id': 2, 'days': 14})
    assert r == {"status": 201, "data": {'status': 'open', 'member_id': 1, 'book_id': 2, 'days': 14, 'id': 1}}
    bad = create_loan(s, {**{'member_id': 1, 'book_id': 2, 'days': 14}, **{'days': 0}})
    assert bad["status"] == 400 and isinstance(bad["error"], str) and "data" not in bad
    create_loan(s, {'member_id': 2, 'book_id': 1, 'days': 7, 'status': 'returned'})
    assert get_loan(s, 1) == {"status": 200, "data": {'status': 'open', 'member_id': 1, 'book_id': 2, 'days': 14, 'id': 1}}
    g = get_loan(s, 99)
    assert g["status"] == 404 and isinstance(g["error"], str)
    l = list_loans(s)
    assert l["status"] == 200 and [d["id"] for d in l["data"]] == [1, 2]
    assert delete_loan(s, 1) == {"status": 200, "data": {"deleted": 1}}
    assert delete_loan(s, 1)["status"] == 404
    assert [d["id"] for d in list_loans(s)["data"]] == [2]


def test_loan_flow():
    s = LoanService(LoanRepository())
    a = s.create(member_id=1, book_id=1, days=14)
    b = s.create(member_id=1, book_id=2, days=7)
    assert s.return_loan(a.id).status == "returned"
    assert s.get(a.id).status == "returned"
    with pytest.raises(ValidationError):
        s.return_loan(a.id)
    with pytest.raises(ValidationError):
        s.mark_lost(a.id)
    assert s.mark_lost(b.id).status == "lost"
    with pytest.raises(ValidationError):
        s.return_loan(b.id)
    assert s.get(b.id).status == "lost"
    with pytest.raises(NotFoundError):
        s.return_loan(99)
