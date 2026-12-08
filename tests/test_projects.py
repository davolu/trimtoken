"""The fresh benchmark projects are present, and the reference solutions are not."""

from trimtoken.benchmarks import FRESH_PROJECTS, load_project, projects_root
from trimtoken.languages.python.backend import PythonBackend


def test_fresh_projects_match_the_published_sizes():
    backend = PythonBackend()
    for project in FRESH_PROJECTS:
        brief, tests = load_project(project.key)
        assert brief.strip()
        assert backend.count_tests(tests) == project.tests_expected
        assert not (projects_root() / project.key / "ref").exists()
