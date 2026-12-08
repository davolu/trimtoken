"""SEARCH/REPLACE application for specs and for whole files."""

from trimtoken.edits import apply_file_edits, apply_spec_edits, apply_sr, extract_yaml_block, map_unit_names


def test_spec_edit_ignores_the_target_word_and_matches_text():
    spec = "architecture: layered\nentities: []\n"
    reply = "<<<<<<< SEARCH spec\nentities: []\n=======\nentities:\n  - name: Note\n>>>>>>> REPLACE\n"
    updated, ok, bad = apply_spec_edits(spec, reply)
    assert ok == 1 and bad == 0
    assert "name: Note" in updated


def test_missed_search_is_counted():
    updated, ok, bad = apply_spec_edits("alpha\n", "<<<<<<< SEARCH spec\nnope\n=======\nyes\n>>>>>>> REPLACE\n")
    assert updated == "alpha\n"
    assert ok == 0 and bad == 1


def test_trailing_space_still_matches():
    updated, applied = apply_sr("title: str  \n", "title: str", "title: text\n")
    assert applied
    assert "title: text" in updated


def test_file_blocks_and_search():
    files, missed = apply_file_edits({}, "### FILE: models.py\n```python\nclass Note:\n    pass\n```\n")
    assert files["models.py"] == "class Note:\n    pass\n"
    files, missed = apply_file_edits(
        files,
        "<<<<<<< SEARCH models.py\n    pass\n=======\n    x = 1\n>>>>>>> REPLACE\n",
    )
    assert missed == 0
    assert "x = 1" in files["models.py"]
    _files, missed = apply_file_edits(files, "<<<<<<< SEARCH missing.py\n    pass\n=======\n    x = 1\n>>>>>>> REPLACE\n")
    assert missed == 1


def test_yaml_fence_and_bare_text():
    assert extract_yaml_block("```yaml\nalpha\n```").strip() == "alpha"
    assert extract_yaml_block("alpha\n").strip() == "alpha"


def test_unique_suffix_maps_and_ambiguous_suffix_does_not():
    one = map_unit_names({"remove_copies": "code\n"}, ["BookService.remove_copies"])
    assert one["BookService.remove_copies"] == "code\n"
    two = map_unit_names({"handle": "code\n"}, ["A.handle", "B.handle"])
    assert set(two) == {"handle"}
