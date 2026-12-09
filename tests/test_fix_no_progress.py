"""Tolerant SEARCH/REPLACE parsing, skipping fix rounds that change nothing, and saved replies."""

from trimtoken.edits import apply_spec_edits
from trimtoken.languages.python.backend import PythonBackend
from trimtoken.loop import run_spec_build
from tests.support import ScriptedArchitect
from tests.test_fix_loop import DOUBLE_SPEC, DOUBLE_TESTS, LAST_RESORT

SPEC = "architecture: layered\nentities:\n  - name: Note\n    plural: notes\n"


def _edit(body_old="    plural: notes", body_new="    plural: notes  # edited"):
    return body_old, body_new


def test_search_without_target_word():
    reply = "<<<<<<< SEARCH\n    plural: notes\n=======\n    plural: items\n>>>>>>> REPLACE\n"
    updated, ok, bad = apply_spec_edits(SPEC, reply)
    assert ok == 1 and bad == 0
    assert "plural: items" in updated


def test_crlf_and_trailing_spaces_on_markers():
    reply = "<<<<<<< SEARCH spec   \r\n    plural: notes\r\n=======  \r\n    plural: items\r\n>>>>>>> REPLACE  \r\n"
    updated, ok, bad = apply_spec_edits(SPEC, reply)
    assert ok == 1 and bad == 0
    assert "plural: items" in updated


def test_label_after_replace_marker():
    reply = "<<<<<<< SEARCH\n    plural: notes\n=======\n    plural: items\n>>>>>>> REPLACE spec\n"
    updated, ok, bad = apply_spec_edits(SPEC, reply)
    assert ok == 1 and bad == 0
    assert "plural: items" in updated


def test_git_base_section_is_ignored():
    reply = (
        "<<<<<<< SEARCH spec\n    plural: notes\n||||||| original\n    plural: notes\n"
        "=======\n    plural: items\n>>>>>>> REPLACE\n"
    )
    updated, ok, bad = apply_spec_edits(SPEC, reply)
    assert ok == 1 and bad == 0
    assert "plural: items" in updated
    assert "original" not in updated


def test_indented_markers_inside_a_list():
    reply = "  <<<<<<< SEARCH spec\n      plural: notes\n  =======\n      plural: items\n  >>>>>>> REPLACE\n"
    updated, ok, bad = apply_spec_edits(SPEC, reply)
    assert ok == 1 and bad == 0
    assert "    plural: items" in updated


def test_search_text_with_different_leading_indentation_still_matches():
    reply = "<<<<<<< SEARCH spec\nplural: notes\n=======\n    plural: items\n>>>>>>> REPLACE\n"
    updated, ok, bad = apply_spec_edits(SPEC, reply)
    assert ok == 1 and bad == 0
    assert "plural: items" in updated


def test_unclosed_block_counts_as_missed():
    reply = "<<<<<<< SEARCH spec\n    plural: notes\n=======\n    plural: items\n"
    updated, ok, bad = apply_spec_edits(SPEC, reply)
    assert ok == 0 and bad == 1
    assert updated == SPEC


def _bad_model(_spec):
    return "def double(n: int) -> int:\n    return n + 2\n"


def test_fix_round_with_no_edits_goes_straight_to_last_resort():
    architect = ScriptedArchitect([DOUBLE_SPEC, "Sorry, I cannot suggest a spec change.", LAST_RESORT])
    result = run_spec_build(PythonBackend(), architect, _bad_model, "brief", DOUBLE_TESTS, "claude-haiku-5-5")
    assert result.stopped == "passed", result.log
    assert architect.seen == ["spec", "fix1", "last_resort"]
    assert result.fix_rounds == 1
    assert any("applied 0 edits" in line and "last resort" in line for line in result.log)
    assert [item["label"] for item in result.replies] == ["fix1", "last_resort"]
    assert result.replies[0]["text"] == "Sorry, I cannot suggest a spec change."


def test_fix_reply_that_is_a_full_spec_replaces_the_spec():
    changed = DOUBLE_SPEC.replace("n plus 2", "n times 2")
    architect = ScriptedArchitect([DOUBLE_SPEC, changed, LAST_RESORT, LAST_RESORT])
    result = run_spec_build(PythonBackend(), architect, _bad_model, "brief", DOUBLE_TESTS, "claude-haiku-5-5")
    assert any("full spec in the reply" in line for line in result.log), result.log
    assert "n times 2" in result.spec


def test_productive_fix_rounds_still_allow_a_second_round():
    edit1 = "<<<<<<< SEARCH spec\n    logic: \"return n plus 2\"\n=======\n    logic: \"return n plus two\"\n>>>>>>> REPLACE\n"
    edit2 = "<<<<<<< SEARCH spec\n    logic: \"return n plus two\"\n=======\n    logic: \"return n still wrong\"\n>>>>>>> REPLACE\n"
    architect = ScriptedArchitect([DOUBLE_SPEC, edit1, edit2, LAST_RESORT])
    result = run_spec_build(PythonBackend(), architect, _bad_model, "brief", DOUBLE_TESTS, "claude-haiku-5-5")
    assert architect.seen == ["spec", "fix1", "fix2", "last_resort"], result.log
    assert result.stopped == "passed"
