import json, pytest
from errors import NotFoundError, ValidationError
from ports import Repository, Notifier
from adapters import FakeNotifier

def test_ports_are_abstract():
    with pytest.raises(TypeError):
        Repository()
    with pytest.raises(TypeError):
        Notifier()

def test_fake_notifier():
    n = FakeNotifier()
    assert isinstance(n, Notifier) and n.events == []
    n.notify("x.y", {"a": 1})
    assert n.events == [("x.y", {"a": 1})]

def test_errors():
    assert issubclass(NotFoundError, Exception) and issubclass(ValidationError, Exception)
    assert not issubclass(NotFoundError, ValidationError)
