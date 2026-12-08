"""Reproduce the fresh benchmark: Claude alone, then the spec builder, under one spend cap."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

from trimtoken.alone import run_alone
from trimtoken.architect import ClaudeArchitect, require_api_key
from trimtoken.benchmarks import FRESH_PROJECTS, load_project, project_keys
from trimtoken.codegen import LlamaCodegen
from trimtoken.languages.base import get_language
from trimtoken.loop import BuildResult, run_spec_build
from trimtoken.models import cache_dir, ensure_model, resolve_model_spec
from trimtoken.pricing import PriceTable, SpendLedger
from trimtoken.redact import redact
from trimtoken.savings import format_usd

DEFAULT_MODELS = ("haiku", "sonnet", "opus", "fable")
DEFAULT_ARMS = ("alone", "spec")


def short_name(prices: PriceTable, model_id: str) -> str:
    for alias, target in prices.aliases.items():
        if target == model_id:
            return alias
    return model_id.replace("/", "-")


def run_benchmark(
    *,
    projects: list[str] | None = None,
    models: list[str] | None = None,
    reps: int = 2,
    arms: tuple[str, ...] = DEFAULT_ARMS,
    cap: float,
    out_dir: str | Path,
    prices: PriceTable,
    language: str = "python",
    architect_factory=None,
    write_unit=None,
    max_fix_rounds: int | None = None,
    threads: int = 8,
    gguf: str | None = None,
    hf_repo: str | None = None,
    hf_file: str | None = None,
    model_sha256: str | None = None,
    cache: str | Path | None = None,
) -> tuple[list[dict], SpendLedger]:
    """Run both arms on one ledger. A build that hits the cap stops the rest.

    Existing result files in ``out_dir`` are skipped, so a stopped run can continue.
    Order matches the published run: for each repetition, project, and model,
    Claude alone runs, then the spec builder.
    """
    chosen = projects or project_keys()
    chosen_models = list(models or DEFAULT_MODELS)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    ledger = SpendLedger(cap)
    backend = get_language(language)
    if architect_factory is None:
        require_api_key()
    codegen: dict = {}

    def local_write(unit_spec: dict) -> str:
        if write_unit is not None:
            return write_unit(unit_spec)
        if "codegen" not in codegen:
            spec = resolve_model_spec(backend, repo=hf_repo, filename=hf_file, sha256=model_sha256)
            root = Path(cache) if cache else cache_dir()
            local = gguf or os.environ.get("TRIMTOKEN_GGUF")
            path = ensure_model(spec, root=root, local_file=local)
            codegen["codegen"] = LlamaCodegen(backend, path, threads=threads)
        return codegen["codegen"].write_unit(unit_spec)

    def make_architect(model_id: str):
        if architect_factory is None:
            return ClaudeArchitect(model_id, prices, ledger)
        return architect_factory(model_id, prices, ledger)

    rows: list[dict] = []
    stopped = False
    for rep in range(1, reps + 1):
        for key in chosen:
            brief, tests = load_project(key)
            for model in chosen_models:
                model_id = prices.resolve(model)
                alias = short_name(prices, model_id)
                for arm in arms:
                    if arm not in ("alone", "spec"):
                        raise ValueError(f"Unknown arm {arm!r}. Use alone or spec.")
                    path = out / f"{alias}_{key}_{arm}_r{rep}.json"
                    if path.exists():
                        rows.append(json.loads(path.read_text(encoding="utf-8")))
                        continue
                    if stopped:
                        continue
                    started = time.time()
                    architect = make_architect(model_id)
                    if arm == "alone":
                        result = run_alone(
                            backend,
                            architect,
                            brief,
                            tests,
                            model_id,
                            max_fix_rounds=max_fix_rounds,
                        )
                    else:
                        result = run_spec_build(
                            backend,
                            architect,
                            local_write,
                            brief,
                            tests,
                            model_id,
                            max_fix_rounds=max_fix_rounds,
                        )
                    row = _row(result, key, alias, rep, time.time() - started)
                    path.write_text(json.dumps(row, indent=2) + "\n", encoding="utf-8")
                    rows.append(row)
                    if result.stopped == "budget":
                        stopped = True
    summary = render_summary(rows, cap, ledger.spent)
    (out / "summary.md").write_text(summary, encoding="utf-8")
    return rows, ledger


def _row(result: BuildResult, project: str, alias: str, rep: int, seconds: float) -> dict:
    return {
        "project": project,
        "model": result.model,
        "alias": alias,
        "arm": result.arm,
        "rep": rep,
        "stopped": result.stopped,
        "tests_passed": result.tests_passed,
        "tests_total": result.tests_total,
        "fix_rounds": result.fix_rounds,
        "last_resort_units": result.last_resort_units,
        "failing": result.failing,
        "claude": {
            "input_tokens": result.spend.input_tokens,
            "output_tokens": result.spend.output_tokens,
            "cost_usd": result.spend.cost_usd,
            "calls": result.spend.calls,
        },
        "seconds": round(seconds, 3),
        "error": redact(result.error),
        "log": [redact(line) for line in result.log],
    }


def render_summary(rows: list[dict], cap: float, spent: float) -> str:
    """Markdown summary of this run. It is separate from the published benchmark table."""
    lines = [
        "# TrimToken benchmark (this run)",
        "",
        "These figures are what this command spent. They are separate from the published fresh-benchmark table.",
        f"Spend cap: {format_usd(cap)}. Recorded spend: {format_usd(spent)}.",
        "",
        "| project | model | arm | rep | tests | Claude $ | fix rounds | stopped |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for row in rows:
        passed = row.get("tests_passed")
        total = row.get("tests_total")
        score = f"{passed}/{total}" if passed is not None else "-"
        lines.append(
            f"| {row['project']} | {row['alias']} | {row['arm']} | {row['rep']} | {score} | "
            f"{format_usd(row['claude']['cost_usd'])} | {row['fix_rounds']} | {row['stopped']} |"
        )
    lines.append("")
    architectures = ", ".join(f"{item.key} ({item.architecture})" for item in FRESH_PROJECTS)
    lines.append(f"Projects: {architectures}.")
    lines.append("")
    return "\n".join(lines)
