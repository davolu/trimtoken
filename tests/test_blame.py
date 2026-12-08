"""Blaming a pytest failure on Class.method."""

from trimtoken.languages.python.blame import select_failing_units, unit_spans


def _unit(name, owner, kind="method"):
    return {
        "author": "v2",
        "kind": kind,
        "name": name,
        "owner": owner,
        "file": "services.py",
        "indent": 4 if kind == "method" else 0,
    }


def test_traceback_inside_the_method_wins():
    files = {
        "services.py": "class BookService:\n"
        "    def remove_copies(self, item_id, qty):\n"
        "        raise ValueError('no')\n"
        "\n"
        "class LoanService:\n"
        "    def remove_copies(self, item_id, qty):\n"
        "        return item_id\n"
    }
    units = [_unit("remove_copies", "BookService"), _unit("remove_copies", "LoanService")]
    spans = unit_spans(files, units)
    assert spans["BookService.remove_copies"][1] == 2
    output = (
        "\n___ test_remove_copies ___\n"
        "services.py:3: in remove_copies\n"
        "    raise ValueError('no')\n"
    )
    assert select_failing_units(output, files, units) == ["BookService.remove_copies"]


def test_call_in_the_test_body_names_the_owner():
    files = {"services.py": "class BookService:\n    def remove_copies(self, item_id, qty):\n        return item_id\n"}
    units = [_unit("remove_copies", "BookService")]
    output = "\n___ test_book ___\nE   assert None\n    service.remove_copies(1, 1)\n"
    assert select_failing_units(output, files, units) == ["BookService.remove_copies"]


def test_module_function_is_named_without_a_class():
    files = {"services.py": "def late_fee(days):\n    return 0\n"}
    units = [_unit("late_fee", None, kind="function")]
    output = "\n___ test_late_fee ___\nE   assert 0 == 0.25\n    late_fee(1)\n"
    assert select_failing_units(output, files, units) == ["late_fee"]
