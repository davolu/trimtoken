"""Expand a one-sentence request into a full project brief and a starter pytest suite.

One Claude call writes both. The call uses the three reference briefs shipped in
the package (one per architecture) and their test files as style examples, so the
brief has the same exactness as ``examples/workshop/brief.md``.
"""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass, field
from pathlib import Path

from trimtoken.architect import CallRecord

ARCHITECTURES = ("layered", "cqrs", "hexagonal")

_PROJECTS = Path(__file__).resolve().parent / "benchmarks" / "projects"
_REFERENCE = {
    "layered": ("f1_library", "test_member.py"),
    "cqrs": ("f2_tickets", "test_event.py"),
    "hexagonal": ("f3_fleet", "test_vehicle.py"),
}

SUPPORTED = (
    "TrimToken builds small Python backends from three templates: layered, CQRS and hexagonal. "
    "Each template is an in-memory CRUD backend (the hexagonal template also has a JSON-file store) "
    "with entities, fields, per-field validation rules, repository finders and a few extra methods or functions. "
    "It does not build front ends, web servers or HTTP APIs, databases, non-Python projects, "
    "or changes to an existing codebase."
)

EXPAND_MAX_TOKENS = 16000


@dataclass
class Expansion:
    supported: bool
    architecture: str = ""
    reason: str = ""
    brief: str = ""
    tests: dict[str, str] = field(default_factory=dict)
    test_data: dict[str, dict] = field(default_factory=dict)
    claude_test_files: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    call: CallRecord | None = None
    raw_reply: str = ""


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _section(text: str, start_heading: str, end_heading: str | None) -> str:
    lines = text.splitlines()
    out, on = [], False
    for line in lines:
        if line.startswith(start_heading):
            on = True
        elif end_heading and on and line.startswith(end_heading):
            break
        if on:
            out.append(line)
    return "\n".join(out).rstrip() + "\n"


def reference_material() -> str:
    """The layered reference brief in full, the architecture sections of the CQRS and
    hexagonal briefs, and one extras test file, labelled by architecture."""
    layered = _read(_PROJECTS / "f1_library" / "brief.md").rstrip()
    parts = [f"===== REFERENCE BRIEF (layered, full) =====\n{layered}\n"]
    for architecture in ("cqrs", "hexagonal"):
        project = _REFERENCE[architecture][0]
        text = _read(_PROJECTS / project / "brief.md")
        head = "\n".join(text.splitlines()[:4]).rstrip()
        arch = _section(text, "## Architecture", "## Entities").rstrip()
        extras = _section(text, "## Extra rules", None).rstrip()
        parts.append(
            f"===== REFERENCE BRIEF ({architecture}): title, architecture and extra-rules sections =====\n"
            f"{head}\n\n{arch}\n\n{extras}\n"
        )
    extras_tests = _read(_PROJECTS / "f1_library" / "tests" / "test_extras.py").rstrip()
    parts.append(f"===== REFERENCE TESTS (layered): tests/test_extras.py =====\n```python\n{extras_tests}\n```\n")
    return "\n".join(parts)


def expand_system() -> str:
    from trimtoken.languages.python.prompts import spec_format

    return (
        "You turn a one-sentence request into the inputs of TrimToken, a tool that builds small Python backends.\n\n"
        + SUPPORTED
        + "\n\nIf the request asks for something outside that scope (for example a front end, a web app with pages, "
        "a non-Python language, a database-backed service, or a change to existing code), do not fake it. Reply with "
        "exactly:\n===== UNSUPPORTED =====\n<one or two plain sentences saying what was asked and why TrimToken cannot build it>\n\n"
        "Otherwise write three things:\n"
        "1. A full project brief in Markdown, in the same style and exactness as the reference briefs below: the same "
        "title line, the same 'Architecture (same for every entity)' section copied for the chosen architecture, an "
        "'Entities' section with one '### <Entity> (lower-case `<entity>`, plural `<plural>`)' block per entity listing "
        "its fields (with types and defaults, `id: int = 0` last), its validation rules and its repository finder, and an "
        "'Extra rules' section with the extra methods or functions the request needs or that fit the domain naturally "
        "(two to six of them, each with its exact signature, every check, the error raised and what it returns). "
        "Choose the architecture the request names; if it names none, use layered. Use 3 to 5 entities unless the request "
        "names a different number. Use only field types, validation rules and extra-rule forms that the CSPEC format "
        "below can express. Do not invent HTTP endpoints, databases or user interfaces.\n"
        "2. Test data: for each entity, two different valid samples (sample_a, sample_b) with a value for every field "
        "that has no default, a few invalid overrides (invalid: each a dict that breaks exactly one validation rule), "
        "and one valid change (change: a dict with one field and a new valid value different from sample_a). "
        "TrimToken writes the standard per-entity pytest files (model, repository, CRUD, validation) from this data "
        "with a template, so do not write those test files.\n"
        "3. tests/test_extras.py: pytest tests for every extra rule in the brief, in the style of the reference extras "
        "tests: the success case, each rejected case with the right error, and unknown ids. Import the module and class "
        "names exactly as the brief defines them. Use pytest and the standard library only.\n\n"
        "Reply with nothing but these blocks:\n"
        "===== BRIEF =====\n<the brief>\n"
        "===== TEST DATA =====\n```yaml\n<Entity>:\n  sample_a: {...}\n  sample_b: {...}\n  invalid: [{...}, {...}]\n  change: {...}\n```\n"
        "===== TEST FILE: tests/test_extras.py =====\n```python\n<code>\n```\n\n"
        "# CSPEC FORMAT (what the templates can express)\n" + spec_format().rstrip() + "\n\n" + reference_material()
    )


def expand_user(request: str) -> str:
    return f"# REQUEST\n{request.strip()}"


_UNSUPPORTED_RE = re.compile(r"^[ \t]*={3,}[ \t]*UNSUPPORTED[ \t]*={3,}[ \t]*$", re.M | re.I)
_BRIEF_RE = re.compile(r"^[ \t]*={3,}[ \t]*BRIEF[ \t]*={3,}[ \t]*$", re.M | re.I)
_DATA_RE = re.compile(r"^[ \t]*={3,}[ \t]*TEST[ \t]+DATA[ \t]*={3,}[ \t]*$", re.M | re.I)
_TEST_RE = re.compile(
    r"^[ \t]*={3,}[ \t]*TEST[ \t]+FILE[ \t]*:?[ \t]*`?(?P<name>[^\n`=]+?)`?[ \t]*={3,}[ \t]*$", re.M | re.I
)
_FENCE_OPEN = re.compile(r"\A\s*```[^\n]*\n")
_FENCE_CLOSE = re.compile(r"\n```\s*\Z")


def _strip_fence(text: str) -> str:
    """Remove a code fence wrapped around the whole block, when the block has no other fence."""
    text = text.strip()
    lines = text.split("\n")
    fences = [i for i, line in enumerate(lines) if line.strip().startswith("```")]
    if len(fences) == 2 and fences[1] == len(lines) - 1:
        lines = lines[fences[0] + 1 : fences[1]]
    elif len(fences) == 1 and fences[0] == 0:
        lines = lines[1:]
    elif len(fences) == 1 and fences[0] == len(lines) - 1:
        lines = lines[:-1]
    text = "\n".join(lines).strip("\n")
    return text + "\n" if text.strip() else ""


def detect_architecture(brief: str) -> str:
    title = ""
    for line in brief.splitlines():
        if line.lstrip().startswith("#"):
            title = line.lower()
            break
    if "cqrs" in title:
        return "cqrs"
    if "hexagonal" in title:
        return "hexagonal"
    if "layered" in title:
        return "layered"
    lowered = brief.lower()
    if "commands.py" in lowered and "queries.py" in lowered:
        return "cqrs"
    if "ports.py" in lowered and "adapters.py" in lowered:
        return "hexagonal"
    return "layered"


def _safe_test_name(name: str) -> str | None:
    name = name.strip().replace("\\", "/")
    if name.startswith("tests/"):
        name = name[len("tests/"):]
    if not name or name.startswith("/") or ".." in Path(name).parts or not name.endswith(".py"):
        return None
    return name


def parse_expansion(reply: str) -> Expansion:
    """Split the expansion reply into brief and test files, or an unsupported notice."""
    text = reply.replace("\r\n", "\n")
    unsupported = _UNSUPPORTED_RE.search(text)
    brief_marker = _BRIEF_RE.search(text)
    if unsupported and (brief_marker is None or unsupported.start() < brief_marker.start()):
        reason = _strip_fence(text[unsupported.end():]).strip()
        return Expansion(supported=False, reason=reason or "The request is outside what TrimToken's templates support.")
    if brief_marker is None:
        return Expansion(
            supported=False,
            reason="Claude's reply contained neither a brief nor an UNSUPPORTED notice.",
            raw_reply=reply,
        )
    from trimtoken.starter_tests import generate_starter_tests, parse_test_data

    rest = text[brief_marker.end():]
    blocks = [("test", m) for m in _TEST_RE.finditer(rest)] + [("data", m) for m in _DATA_RE.finditer(rest)]
    blocks.sort(key=lambda item: item[1].start())
    brief_text = rest[: blocks[0][1].start()] if blocks else rest
    brief = _strip_fence(brief_text)
    tests: dict[str, str] = {}
    test_data: dict[str, dict] = {}
    problems: list[str] = []
    for index, (kind, marker) in enumerate(blocks):
        end = blocks[index + 1][1].start() if index + 1 < len(blocks) else len(rest)
        if kind == "data":
            test_data = parse_test_data(rest[marker.end():end])
            if not test_data:
                problems.append("the TEST DATA block could not be read as YAML")
            continue
        name = _safe_test_name(marker.group("name"))
        if name is None:
            problems.append(f"skipped a test file with an unsafe name: {marker.group('name').strip()!r}")
            continue
        source = _strip_fence(rest[marker.end():end])
        try:
            ast.parse(source)
        except SyntaxError as exc:
            problems.append(f"tests/{name} has a syntax error on line {exc.lineno}")
        tests[name] = source
    claude_files = sorted(tests)
    if test_data and brief.strip():
        generated, notes = generate_starter_tests(brief, test_data)
        problems.extend(notes)
        for name, source in generated.items():
            tests.setdefault(name, source)
    expansion = Expansion(
        supported=True,
        architecture=detect_architecture(brief),
        brief=brief,
        tests=tests,
        test_data=test_data,
        claude_test_files=claude_files,
        problems=problems,
        raw_reply=reply,
    )
    if not brief.strip():
        expansion.supported = False
        expansion.reason = "Claude's reply had an empty brief."
    elif not tests:
        expansion.problems.append("Claude's reply contained no test files, so the build cannot be verified.")
    return expansion


def expand_request(architect, request: str) -> Expansion:
    text, record = architect.complete(
        label="expand",
        system=expand_system(),
        messages=[{"role": "user", "content": expand_user(request)}],
        max_tokens=EXPAND_MAX_TOKENS,
    )
    expansion = parse_expansion(text)
    expansion.call = record
    expansion.raw_reply = text
    return expansion
