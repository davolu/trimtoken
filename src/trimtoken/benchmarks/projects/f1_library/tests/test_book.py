import pytest
from errors import NotFoundError, ValidationError
from models import Book
from repo import BookRepository
from services import BookService
from handlers import create_book, get_book, list_books, delete_book


def test_book_model_and_repo():
    m = Book(**{'title': 'Dune', 'author': 'Herbert', 'copies': 3})
    assert m.id == 0
    assert m.to_dict() == {'title': 'Dune', 'author': 'Herbert', 'copies': 3, 'id': 0}
    r = BookRepository()
    a = r.add(Book(**{'title': 'Dune', 'author': 'Herbert', 'copies': 3})); b = r.add(Book(**{'title': 'Emma', 'author': 'Austen', 'copies': 1}))
    assert (a.id, b.id) == (1, 2)
    assert r.find_by_author('Herbert') == [a]
    assert r.find_by_author("zzz-none") == []

def test_book_service_crud():
    s = BookService(BookRepository())
    a = s.create(**{'title': 'Dune', 'author': 'Herbert', 'copies': 3}); b = s.create(**{'title': 'Emma', 'author': 'Austen', 'copies': 1})
    assert (a.id, b.id) == (1, 2)
    assert s.get(1).to_dict() == {'title': 'Dune', 'author': 'Herbert', 'copies': 3, 'id': 1}
    assert [i.id for i in s.list_all()] == [1, 2]
    u = s.update(1, copies=5)
    assert u.copies == 5 and s.get(1).copies == 5 and u.id == 1
    s.delete(1)
    with pytest.raises(NotFoundError):
        s.get(1)
    with pytest.raises(NotFoundError):
        s.delete(1)
    with pytest.raises(NotFoundError):
        s.update(1, copies=5)
    assert [i.id for i in s.list_all()] == [2]
    assert s.create(**{'title': 'Dune', 'author': 'Herbert', 'copies': 3}).id == 3

def test_book_validation():
    s = BookService(BookRepository())
    for over in [{'title': ''}, {'copies': -1}]:
        with pytest.raises(ValidationError):
            s.create(**{**{'title': 'Dune', 'author': 'Herbert', 'copies': 3}, **over})
    assert s.list_all() == []
    a = s.create(**{'title': 'Dune', 'author': 'Herbert', 'copies': 3})
    for over in [{'title': ''}, {'copies': -1}]:
        with pytest.raises(ValidationError):
            s.update(a.id, **over)
    assert s.get(a.id).to_dict() == {'title': 'Dune', 'author': 'Herbert', 'copies': 3, 'id': 1}

def test_book_handlers():
    s = BookService(BookRepository())
    r = create_book(s, {'title': 'Dune', 'author': 'Herbert', 'copies': 3})
    assert r == {"status": 201, "data": {'title': 'Dune', 'author': 'Herbert', 'copies': 3, 'id': 1}}
    bad = create_book(s, {**{'title': 'Dune', 'author': 'Herbert', 'copies': 3}, **{'title': ''}})
    assert bad["status"] == 400 and isinstance(bad["error"], str) and "data" not in bad
    create_book(s, {'title': 'Emma', 'author': 'Austen', 'copies': 1})
    assert get_book(s, 1) == {"status": 200, "data": {'title': 'Dune', 'author': 'Herbert', 'copies': 3, 'id': 1}}
    g = get_book(s, 99)
    assert g["status"] == 404 and isinstance(g["error"], str)
    l = list_books(s)
    assert l["status"] == 200 and [d["id"] for d in l["data"]] == [1, 2]
    assert delete_book(s, 1) == {"status": 200, "data": {"deleted": 1}}
    assert delete_book(s, 1)["status"] == 404
    assert [d["id"] for d in list_books(s)["data"]] == [2]

