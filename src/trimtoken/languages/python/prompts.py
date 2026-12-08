"""Architect prompts for the Python backend.

The wording matches the spec-only builder and the Claude-alone baseline
the fresh benchmark measured.
"""

from __future__ import annotations

from pathlib import Path

from trimtoken.testing import trim_output

_FORMAT_PATH = Path(__file__).with_name("SPEC_FORMAT.md")


def spec_format() -> str:
    return _FORMAT_PATH.read_text(encoding="utf-8")


def spec_system() -> str:
    return (
        "You are a software architect. You do NOT write Python. You describe the requested program as a CSPEC: a compact YAML spec "
        "that a template compiler turns into the full code (a small model writes the code for each one-line `logic` entry). "
        "Use exactly the names, signatures and behaviour the requirements ask for; set every option whose default differs from the requirements; "
        "prefer the built-in rules and `transition` template over logic lines when they express the behaviour exactly. "
        "Reply with the CSPEC only, in one fenced ```yaml block, no explanations.\n\n" + spec_format()
    )


def spec_user(brief: str) -> str:
    return f"# REQUIREMENTS\n{brief}"


def fix_system() -> str:
    return (
        "You maintain a CSPEC (format below). The program compiled from it fails some tests. Fix the SPEC, not the code. "
        "Reply ONLY with edits in this exact form (SEARCH must match the current spec text exactly, including indentation), no explanations:\n"
        "<<<<<<< SEARCH spec\n<old lines>\n=======\n<new lines>\n>>>>>>> REPLACE\n\n" + spec_format()
    )


def fix_user(brief: str, spec: str, extra: str, fails: str) -> str:
    return f"# REQUIREMENTS\n{brief}\n\n# CURRENT CSPEC\n```yaml\n{spec}\n```\n\n{extra}# FAILURES\n{fails}"


def last_system(imports: str) -> str:
    return (
        "You write single Python units that the generated code needs. Reply ONLY with one block per unit, no explanations:\n"
        "### UNIT <name>\n```python\n<the complete def, same signature>\n```\n"
        f"Module imports already present: {imports}. For methods, write the def at zero indentation (it is placed inside the class)."
    )


def last_user(brief: str, units: str, fails: str) -> str:
    return f"# REQUIREMENTS\n{brief}\n\n# UNITS TO WRITE\n{units}\n\n# FAILURES\n{fails}"


ALONE_SYSTEM = (
    "You are an expert Python developer. Implement the requirements exactly (names, signatures, behaviour). "
    "Reply with the complete code files only: for each file a header line `### FILE: <name>` followed by one fenced ```python block. No explanations."
)


def alone_fix_user(output: str) -> str:
    shown = trim_output(output)
    return (
        f"These tests fail with your code:\n\n{shown}\n\nFix the code. Reply in whichever form is shortest, with no explanations: either complete changed files "
        "(same `### FILE: <name>` + fenced block format; unchanged files may be omitted), or edits in this exact form (the SEARCH text must match the current code exactly):\n"
        "<<<<<<< SEARCH <file>\n<old lines>\n=======\n<new lines>\n>>>>>>> REPLACE"
    )
