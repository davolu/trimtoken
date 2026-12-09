"""``trimtoken new``: expansion parsing, the confirm prompt, the meter and the CLI, with scripted replies."""

import io
import json

from trimtoken.cli import main
from trimtoken.expand import detect_architecture, parse_expansion
from trimtoken.mcp_server import handle
from trimtoken.newcmd import confirm_build, run_new, slug_for
from trimtoken.savings import chars_to_tokens
from tests.support import factory
from tests.test_fix_loop import NOTE_SPEC

BRIEF = """# Project: notes backend (layered, in-memory)

## Entities
### Note (lower-case `note`, plural `notes`)
- Fields: `title: str`, then `id: int = 0`
- Validation: title must not be blank (after stripping spaces)
- Repository finder: `find_by_title`
"""

TEST_NOTE = """from services import NoteService
from repo import NoteRepository

def test_create():
    service = NoteService(NoteRepository())
    assert service.create(title="Ada").id == 1
"""

REPLY = f"""===== BRIEF =====
{BRIEF}
===== TEST FILE: tests/test_base.py =====
```python
def test_base():
    assert True
```
===== TEST FILE: tests/test_note.py =====
```python
{TEST_NOTE}```
"""

REQUEST = "build me a notes backend"


def test_parse_brief_and_tests():
    expansion = parse_expansion(REPLY)
    assert expansion.supported
    assert expansion.architecture == "layered"
    assert expansion.brief.startswith("# Project: notes backend")
    assert sorted(expansion.tests) == ["test_base.py", "test_note.py"]
    assert expansion.tests["test_note.py"].startswith("from services import")
    assert "```" not in expansion.tests["test_note.py"]


def test_parse_tolerates_fences_whitespace_and_crlf():
    reply = (
        "```markdown\r\n=====  BRIEF  =====\r\n" + BRIEF + "```\r\n"
        "===== TEST FILE tests/test_note.py =====\r\n" + TEST_NOTE
    )
    expansion = parse_expansion(reply)
    assert expansion.supported
    assert expansion.brief.startswith("# Project: notes backend")
    assert "```" not in expansion.brief
    assert list(expansion.tests) == ["test_note.py"]


def test_parse_unsupported_and_missing_brief():
    expansion = parse_expansion("===== UNSUPPORTED =====\nThis asks for a React front end. TrimToken builds Python backends only.\n")
    assert not expansion.supported
    assert "React" in expansion.reason
    missing = parse_expansion("Sure, here is some text.")
    assert not missing.supported


def test_parse_skips_unsafe_test_paths_and_flags_syntax_errors():
    reply = (
        "===== BRIEF =====\n" + BRIEF
        + "===== TEST FILE: ../../evil.py =====\nx = 1\n"
        + "===== TEST FILE: tests/test_bad.py =====\ndef test_x(:\n"
    )
    expansion = parse_expansion(reply)
    assert list(expansion.tests) == ["test_bad.py"]
    assert any("unsafe" in p for p in expansion.problems)
    assert any("syntax error" in p for p in expansion.problems)


def test_detect_architecture():
    assert detect_architecture("# Project: event ticketing backend (CQRS-style command and query handlers)") == "cqrs"
    assert detect_architecture("# Project: fleet maintenance backend (hexagonal: ports and adapters)") == "hexagonal"
    assert detect_architecture(BRIEF) == "layered"


def test_slug():
    assert slug_for("build me a bike shop backend") == "bike-shop"


def test_confirm_prompt_answers(tmp_path):
    brief = tmp_path / "brief.md"
    brief.write_text("x")
    assert confirm_build(brief, stdin=io.StringIO("\n"), stdout=io.StringIO()) is True
    assert confirm_build(brief, stdin=io.StringIO("n\n"), stdout=io.StringIO()) is False
    edited = []

    def editor(path):
        edited.append(path)
        path.write_text("edited")

    out = io.StringIO()
    assert confirm_build(brief, stdin=io.StringIO("e\nmaybe\ny\n"), stdout=out, editor=editor) is True
    assert edited == [brief] and brief.read_text() == "edited"
    assert "Please answer y, n or e." in out.getvalue()


def _run(tmp_path, replies, **kwargs):
    shown = io.StringIO()
    outcome = run_new(
        REQUEST,
        out=tmp_path / "notes",
        architect_factory=factory(replies, cost=0.002),
        stdout=shown,
        **kwargs,
    )
    return outcome, shown.getvalue()


def test_new_yes_builds_and_meter_counts_expansion(tmp_path):
    outcome, shown = _run(tmp_path, [REPLY, NOTE_SPEC], yes=True, model="haiku")
    out = tmp_path / "notes"
    assert (out / "brief.md").read_text().startswith("# Project: notes backend")
    assert (out / "tests" / "test_note.py").is_file()
    assert "# Project: notes backend" in shown
    assert outcome.built and outcome.exit_code == 0
    result = outcome.result
    assert result.stopped == "passed" and result.tests_passed == 2
    assert [call.label for call in result.calls] == ["expand", "spec"]
    assert abs(result.spend.cost_usd - 0.004) < 1e-9
    report = json.loads((out / "trimtoken-report.json").read_text())
    assert report["request"] == REQUEST
    assert report["expansion"]["architecture"] == "layered"
    assert "===== BRIEF =====" in report["expansion"]["reply"]
    # The estimate starts from the one-sentence request, not the expanded brief.
    from trimtoken.languages.python.prompts import ALONE_SYSTEM

    expected_input = chars_to_tokens(ALONE_SYSTEM + "\n" + REQUEST)
    assert report["claude_alone_estimate"]["input_tokens"] == expected_input
    assert "one-sentence request" in report["claude_alone_estimate"]["method"]
    assert "expand:" in outcome.meter


def test_new_decline_keeps_brief_and_tests(tmp_path):
    outcome, _shown = _run(
        tmp_path,
        [REPLY],
        model="haiku",
        interactive=True,
        confirm=lambda brief_path, **kw: False,
    )
    assert outcome.declined and not outcome.built
    assert (tmp_path / "notes" / "brief.md").is_file()
    assert "Not building" in outcome.messages[0]


def test_new_without_terminal_does_not_build(tmp_path):
    outcome, _shown = _run(tmp_path, [REPLY], model="haiku", interactive=False)
    assert outcome.declined and not outcome.built
    assert "--yes" in outcome.messages[0]


def test_new_edit_then_build_uses_the_edited_brief(tmp_path):
    def confirm(brief_path, **kw):
        brief_path.write_text(brief_path.read_text() + "\nEdited line.\n")
        return True

    outcome, _shown = _run(tmp_path, [REPLY, NOTE_SPEC], model="haiku", interactive=True, confirm=confirm)
    assert outcome.built
    assert (tmp_path / "notes" / "brief.md").read_text().endswith("Edited line.\n")


def test_new_unsupported_says_so_and_builds_nothing(tmp_path):
    reply = "===== UNSUPPORTED =====\nThis asks for a React front end, which TrimToken's templates do not build.\n"
    outcome, _shown = _run(tmp_path, [reply], yes=True, model="haiku")
    assert not outcome.built and outcome.exit_code == 1
    text = "\n".join(outcome.messages)
    assert "cannot build this request" in text and "React" in text
    assert "layered, CQRS and hexagonal" in text
    assert not (tmp_path / "notes" / "brief.md").exists()


def test_new_non_python_language_makes_no_call(tmp_path):
    outcome, _shown = _run(tmp_path, [], yes=True, language="typescript")
    assert outcome.exit_code == 1
    assert "typescript" in outcome.messages[0]


def test_cli_new_help():
    import pytest

    with pytest.raises(SystemExit) as caught:
        main(["new", "--help"])
    assert caught.value.code == 0


def test_mcp_lists_new_tool_and_calls_it():
    listed = handle({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    assert [tool["name"] for tool in listed["result"]["tools"]] == ["build", "new_from_sentence"]

    def new_runner(arguments):
        assert arguments["request"] == REQUEST
        return "brief written"

    reply = handle(
        {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "new_from_sentence", "arguments": {"request": REQUEST, "out": "x"}}},
        new_runner=new_runner,
    )
    assert reply["result"]["content"][0]["text"] == "brief written"
    unknown = handle({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "other"}})
    assert unknown["error"]["code"] == -32602


DATA_REPLY = f"""===== BRIEF =====
{BRIEF}
===== TEST DATA =====
```yaml
Note:
  sample_a: {{title: Ada}}
  sample_b: {{title: Bob}}
  invalid: [{{title: "  "}}]
  change: {{title: Cy}}
```
===== TEST FILE: tests/test_extras.py =====
```python
def test_extras_placeholder():
    assert True
```
"""


def test_test_data_generates_standard_entity_tests():
    expansion = parse_expansion(DATA_REPLY)
    assert expansion.supported
    assert sorted(expansion.tests) == ["test_base.py", "test_extras.py", "test_note.py"]
    assert expansion.claude_test_files == ["test_extras.py"]
    note = expansion.tests["test_note.py"]
    assert "def test_note_service():" in note and "def test_note_handlers():" in note
    assert "BAD = [{'title': '  '}]" in note
    compile(note, "test_note.py", "exec")


def test_generated_cqrs_tests_use_handlers():
    from trimtoken.starter_tests import generate_starter_tests

    brief = BRIEF.replace("(layered, in-memory)", "(CQRS-style command and query handlers, in-memory)")
    tests, notes = generate_starter_tests(
        brief, {"Note": {"sample_a": {"title": "Ada"}, "sample_b": {"title": "Bob"}, "invalid": [{"title": " "}]}}
    )
    assert notes == []
    assert "from commands import validate_note, CreateNoteHandler" in tests["test_note.py"]
    assert "ListNotesHandler" in tests["test_note.py"]
