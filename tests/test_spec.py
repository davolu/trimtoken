"""Spec parsing: fences, defaults, names, and rejected architectures."""

from pathlib import Path

import pytest

from trimtoken.languages.python import compiler

FIXTURES = Path(__file__).parent / "fixtures" / "specs"


def test_defaults_and_names():
    spec = compiler.parse("architecture: layered\nentities:\n  - name: Branch\n    plural: branches\n    fields:\n      - city: str\n")
    assert spec["arch"] == "layered"
    entity = spec["entities"][0]
    assert entity["snake"] == "branch"
    assert entity["plural"] == "branches"
    assert entity["Plural"] == "Branches"
    assert entity["_fields"] == [("city", "str", None)]
    assert spec["errors"]["not_found"] == "NotFoundError"
    assert spec["repo"]["methods"]["list"] == "list_all"
    assert spec["service"]["class"] == "{Entity}Service"
    assert spec["validator"] == "_validate_{entity}"


def test_plural_default_and_field_default():
    spec = compiler.parse("entities:\n  - name: Cup\n    fields:\n      - color: str = blue\n")
    entity = spec["entities"][0]
    assert spec["arch"] == "layered"
    assert entity["snake"] == "cup"
    assert entity["plural"] == "cups"
    assert entity["Plural"] == "Cups"
    assert entity["_fields"] == [("color", "str", "blue")]


def test_cqrs_validator_name():
    spec = compiler.parse((FIXTURES / "cqrs.yaml").read_text())
    assert spec["arch"] == "cqrs"
    assert spec["validator"] == "validate_{entity}"
    assert spec["cqrs"]["commands"]["create"] == "Create{Entity}Handler"


def test_fenced_yaml_is_extracted():
    text = "notes\n```yaml\narchitecture: hexagonal\nentities:\n  - name: Van\n    fields:\n      - plate: str\n```\ntrailing\n"
    spec = compiler.parse(text)
    assert spec["arch"] == "hexagonal"
    assert spec["entities"][0]["name"] == "Van"


def test_finder_string_becomes_a_list():
    spec = compiler.parse("entities:\n  - name: Item\n    fields:\n      - sku: str\n    finders: sku\n")
    assert spec["entities"][0]["finders"] == ["sku"]


def test_unknown_architecture_is_rejected():
    with pytest.raises(ValueError, match="unknown architecture"):
        compiler.parse("architecture: microservices\nentities: []\n")


def test_unknown_rule_is_rejected():
    with pytest.raises(ValueError, match="unknown rule"):
        compiler.rule_code("title", "looks_nice", "ValidationError")


def test_rule_vocabulary():
    invalid = "ValidationError"
    assert "not isinstance(item.title, str)" in compiler.rule_code("title", "not_blank", invalid)
    assert "isdigit()" in compiler.rule_code("code", "digits", invalid)
    assert "'@' not in str(item.note)" in compiler.rule_code("note", 'contains "@"', invalid)
    assert "item.qty <= 0" in compiler.rule_code("qty", "> 0", invalid)
    assert "1 <= item.score <= 10" in compiler.rule_code("score", "between 1 and 10", invalid)
    assert "len(str(item.tag)) > 4" in compiler.rule_code("tag", "max_len 4", invalid)
    assert "len(str(item.name)) < 3" in compiler.rule_code("name", "min_len 3", invalid)
    assert "item.status not in ('open', 'closed')" in compiler.rule_code("status", "in [open, closed]", invalid)
    assert "re.fullmatch(" in compiler.rule_code("email", 'matches "[^@]+"', invalid)
