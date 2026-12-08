import pytest
from errors import NotFoundError, ValidationError
from models import Member, Book, Branch, Loan, Fine
from repo import Repository, MemberRepository, BookRepository, BranchRepository, LoanRepository, FineRepository
from services import MemberService, BookService, BranchService, LoanService, FineService, late_fee
from handlers import create_member, get_member, list_members, delete_member, create_book, get_book, list_books, delete_book, create_branch, get_branch, list_branches, delete_branch, create_loan, get_loan, list_loans, delete_loan, create_fine, get_fine, list_fines, delete_fine


def test_add_remove_copies():
    s = BookService(BookRepository())
    b = s.create(title="Dune", author="Herbert", copies=3)
    assert s.add_copies(b.id, 2).copies == 5
    assert s.get(b.id).copies == 5
    with pytest.raises(ValidationError):
        s.add_copies(b.id, 0)
    assert s.remove_copies(b.id, 5).copies == 0
    assert s.get(b.id).copies == 0
    s.add_copies(b.id, 1)
    for bad in (0, -1, 2):
        with pytest.raises(ValidationError):
            s.remove_copies(b.id, bad)
    assert s.get(b.id).copies == 1
    with pytest.raises(NotFoundError):
        s.add_copies(99, 1)
    with pytest.raises(NotFoundError):
        s.remove_copies(99, 1)

def test_open_loans_for_member():
    s = LoanService(LoanRepository())
    s.create(member_id=1, book_id=1, days=21)
    s.create(member_id=1, book_id=2, days=7)
    s.create(member_id=2, book_id=3, days=3)
    c = s.create(member_id=1, book_id=4, days=1)
    s.create(member_id=1, book_id=5, days=7)
    s.return_loan(c.id)
    assert [(i.book_id, i.days) for i in s.open_loans_for_member(1)] == [(2, 7), (5, 7), (1, 21)]
    assert s.open_loans_for_member(9) == []

def test_total_for_member():
    s = FineService(FineRepository())
    s.create(member_id=1, amount=2.5, reason="late")
    s.create(member_id=1, amount=0.35, reason="late")
    s.create(member_id=2, amount=4.0, reason="damage")
    assert s.total_for_member(1) == 2.85
    assert s.total_for_member(2) == 4.0
    assert s.total_for_member(9) == 0.0

def test_late_fee():
    assert [late_fee(d) for d in (-3, 0, 1, 4, 39, 40, 41, 100)] == [0.0, 0.0, 0.25, 1.0, 9.75, 10.0, 10.0, 10.0]

