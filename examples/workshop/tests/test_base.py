import pytest
from errors import NotFoundError, ValidationError
from repo import Repository


class Dummy:
    def __init__(self, **kw):
        self.id = 0
        self.__dict__.update(kw)


def test_repository_base():
    store = Repository()
    first = store.add(Dummy(x=1))
    second = store.add(Dummy(x=2))
    assert (first.id, second.id) == (1, 2) and store.count() == 2
    assert store.get(1) is first and store.list_all() == [first, second]
    second.x = 5
    assert store.update(second) is second and store.get(2).x == 5
    store.delete(1)
    assert store.count() == 1 and store.list_all() == [second]
    third = store.add(Dummy(x=3))
    assert third.id == 3
    for call in (lambda: store.get(1), lambda: store.delete(1), lambda: store.update(Dummy(id=77))):
        with pytest.raises(NotFoundError):
            call()


def test_errors():
    assert issubclass(NotFoundError, Exception) and issubclass(ValidationError, Exception)
    assert not issubclass(NotFoundError, ValidationError)
