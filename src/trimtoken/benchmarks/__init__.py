"""Fresh benchmark projects shipped with TrimToken.

The three projects are the frozen set from the published comparison:
library (layered), tickets (CQRS), and fleet (hexagonal). Briefs and hidden
tests are included. Reference solutions are not.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Project:
    key: str
    architecture: str
    tests_expected: int


FRESH_PROJECTS = (
    Project("f1_library", "layered", 27),
    Project("f2_tickets", "CQRS", 21),
    Project("f3_fleet", "hexagonal", 33),
)


def projects_root() -> Path:
    return Path(__file__).resolve().parent / "projects"


def project_keys() -> list[str]:
    return [project.key for project in FRESH_PROJECTS]


def load_project(key: str) -> tuple[str, dict[str, str]]:
    root = projects_root() / key
    if not root.is_dir():
        known = ", ".join(project_keys())
        raise FileNotFoundError(f"Unknown benchmark project {key!r}. Known projects: {known}.")
    brief = (root / "brief.md").read_text(encoding="utf-8")
    tests: dict[str, str] = {}
    test_dir = root / "tests"
    for path in sorted(test_dir.glob("*.py")):
        tests[path.name] = path.read_text(encoding="utf-8")
    return brief, tests
