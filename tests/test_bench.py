"""Benchmark driver: both arms, one shared cap, resume from files already written."""

from trimtoken.bench import run_benchmark
from trimtoken.pricing import SpendLedger, load_prices
from tests.support import ScriptedArchitect

TINY = """```yaml
architecture: layered
entities:
  - name: Note
    plural: notes
    fields:
      - title: str
```
"""


def _factory(replies):
    def make(model, prices, ledger):
        architect = ScriptedArchitect(list(replies), prices=prices, ledger=ledger, cost=0.01)
        architect.model = model
        return architect

    return make


def test_both_arms_share_a_ledger_and_can_resume(tmp_path):
    prices = load_prices()
    calls = {"n": 0}

    def factory(model, prices, ledger):
        calls["n"] += 1
        architect = ScriptedArchitect([TINY, "### FILE: app.py\n```python\nx = 1\n```\n"], prices=prices, ledger=ledger, cost=0.01)
        architect.model = model
        return architect

    rows, ledger = run_benchmark(
        projects=["f1_library"],
        models=["haiku"],
        reps=1,
        arms=("alone", "spec"),
        cap=50,
        out_dir=tmp_path,
        prices=prices,
        architect_factory=factory,
        write_unit=lambda _spec: "",
        max_fix_rounds=0,
    )
    assert [row["arm"] for row in rows] == ["alone", "spec"]
    assert ledger.spent == sum(row["claude"]["cost_usd"] for row in rows)
    assert (tmp_path / "haiku_f1_library_alone_r1.json").is_file()
    assert (tmp_path / "summary.md").is_file()
    assert "this run" in (tmp_path / "summary.md").read_text().lower()
    first_calls = calls["n"]
    again, ledger2 = run_benchmark(
        projects=["f1_library"],
        models=["haiku"],
        reps=1,
        arms=("alone", "spec"),
        cap=50,
        out_dir=tmp_path,
        prices=prices,
        architect_factory=factory,
        write_unit=lambda _spec: (_ for _ in ()).throw(AssertionError("should resume")),
        max_fix_rounds=0,
    )
    assert calls["n"] == first_calls
    assert len(again) == 2
    assert isinstance(ledger2, SpendLedger)


def test_a_tiny_cap_stops_the_matrix(tmp_path):
    prices = load_prices()
    rows, ledger = run_benchmark(
        projects=["f1_library", "f2_tickets"],
        models=["haiku"],
        reps=1,
        arms=("alone", "spec"),
        cap=0.0000001,
        out_dir=tmp_path,
        prices=prices,
        architect_factory=_factory(["### FILE: app.py\n```python\nx = 1\n```\n", TINY]),
        write_unit=lambda _spec: "",
        max_fix_rounds=0,
    )
    assert rows[0]["stopped"] == "budget"
    assert ledger.spent == 0
    assert not (tmp_path / "haiku_f1_library_spec_r1.json").exists()
