"""Local-model post-processing: one unit, the signature the spec asked for."""

from trimtoken.languages.python.infer import check_unit, extract_code, only_unit


SPEC = {
    "module_imports": ["import re"],
    "unit": {"kind": "function", "sig": "double(n: int) -> int", "contract": "twice n"},
}


def test_extract_and_only_unit_drop_extra_text():
    raw = "Sure.\n```python\nimport os\n\ndef double(n: int) -> int:\n    return n * 2\n\ndef extra():\n    return 1\n```\n"
    code = only_unit(extract_code(raw), "double")
    assert code.strip().startswith("def double")
    assert "extra" not in code
    assert "import os" not in code
    assert check_unit(SPEC, code)["all_ok"]


def test_bad_signature_fails_the_shape_check():
    code = "def double(n: int, extra: int) -> int:\n    return n\n"
    check = check_unit(SPEC, code)
    assert check["parse"] and check["name_ok"]
    assert check["sig_match"] is False
    assert check["all_ok"] is False
