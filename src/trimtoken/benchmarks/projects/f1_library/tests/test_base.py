import pytest
from errors import NotFoundError, ValidationError
from repo import Repository

class Dummy:
    def __init__(self, **kw):
        self.id = 0
        self.__dict__.update(kw)

def test_repository_base():
    r = Repository()
    a = r.add(Dummy(x=1)); b = r.add(Dummy(x=2))
    assert (a.id, b.id) == (1, 2) and r.count() == 2
    assert r.get(1) is a and r.list_all() == [a, b]
    b.x = 5
    assert r.update(b) is b and r.get(2).x == 5
    r.delete(1)
    assert r.count() == 1 and r.list_all() == [b]
    c = r.add(Dummy(x=3))
    assert c.id == 3
    for call in (lambda: r.get(1), lambda: r.delete(1), lambda: r.update(Dummy(id=77))):
        with pytest.raises(NotFoundError):
            call()

def test_errors():
    assert issubclass(NotFoundError, Exception) and issubclass(ValidationError, Exception)
    assert not issubclass(NotFoundError, ValidationError)

