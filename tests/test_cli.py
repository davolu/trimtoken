"""CLI help, the missing-key path, and a build that never calls the network."""

import json

import pytest

from trimtoken.architect import CallRecord, Spend
from trimtoken.cli import main
from trimtoken.loop import UNVERIFIED, BuildResult
from trimtoken.savings import AloneEstimate
from trimtoken.service import perform_build
from tests.support import ScriptedArchitect
from tests.test_fix_loop import NOTE_SPEC, NOTE_TESTS


def _help(argv):
    with pytest.raises(SystemExit) as caught:
        main(argv)
    assert caught.value.code == 0


def test_help_lists_the_commands():
    _help(["--help"])
    _help(["build", "--help"])
    _help(["bench", "--help"])
    _help(["mcp", "--help"])
    _help(["model", "fetch", "--help"])


def test_build_without_a_key_fails_cleanly(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    brief = tmp_path / "brief.md"
    brief.write_text("# Notes\n")
    code = main(["build", str(brief), "--model", "haiku", "--out", str(tmp_path / "app")])
    assert code == 1
    err = capsys.readouterr().err
    assert "ANTHROPIC_API_KEY" in err
    assert "sk-ant-" not in err


def test_errors_are_redacted(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-supersecretvalue")

    def boom(*_args, **_kwargs):
        raise RuntimeError("leaked sk-ant-supersecretvalue")

    monkeypatch.setattr("trimtoken.cli.perform_build", boom)
    brief = tmp_path / "brief.md"
    brief.write_text("# Notes\n")
    code = main(["build", str(brief), "--model", "haiku", "--out", str(tmp_path / "app")])
    assert code == 1
    captured = capsys.readouterr()
    assert "sk-ant-supersecretvalue" not in captured.err
    assert "sk-ant-supersecretvalue" not in captured.out
    assert "[redacted]" in captured.err


def test_unverified_build_is_not_a_success(tmp_path, monkeypatch, capsys):
    def fake(**_kwargs):
        result = BuildResult(
            arm="spec",
            language="python",
            model="claude-haiku-5-5",
            files={"services.py": "x = 1\n"},
            spec="architecture: layered\n",
            problems=[],
            tests_passed=None,
            tests_total=None,
            fix_rounds=0,
            last_resort_units=[],
            stopped="unverified",
            spend=Spend(10, 10, 0.01, 1),
            calls=[CallRecord("spec", 10, 10, 0.01)],
            log=[UNVERIFIED],
        )
        estimate = AloneEstimate(0.02, 4, 4, "Estimate, not a measurement.", 0.1, 0.5)
        return result, estimate, "meter\n\n" + UNVERIFIED

    monkeypatch.setattr("trimtoken.cli.perform_build", fake)
    brief = tmp_path / "brief.md"
    brief.write_text("# Workshop\n")
    code = main(["build", str(brief), "--model", "haiku", "--out", str(tmp_path / "app")])
    captured = capsys.readouterr()
    assert code == 1
    assert "Unverified" in captured.out
    assert "Pass --tests" in captured.out


def test_perform_build_writes_the_project_and_the_meter(tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-supersecretvalue")

    def factory(model, prices, ledger):
        architect = ScriptedArchitect([NOTE_SPEC], prices=prices, ledger=ledger)
        architect.model = model
        return architect

    result, estimate, meter = perform_build(
        brief="Make a notes service",
        model="haiku",
        tests=NOTE_TESTS,
        out=tmp_path,
        architect_factory=factory,
        write_unit=lambda _spec: (_ for _ in ()).throw(AssertionError("local model")),
    )
    assert result.stopped == "passed"
    assert (tmp_path / "services.py").is_file()
    report = json.loads((tmp_path / "trimtoken-report.json").read_text())
    assert report["claude_alone_estimate"]["label"] == "estimate"
    assert "Estimate, not a measurement." in report["meter"]
    assert "sk-ant-supersecretvalue" not in json.dumps(report)
    assert "estimate, not a measurement" in meter.lower()
    assert estimate.cost_usd > 0
