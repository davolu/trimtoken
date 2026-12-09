"""Shared build entry used by the CLI and the MCP server."""

from __future__ import annotations

import json
import os
from pathlib import Path

from trimtoken.alone import run_alone
from trimtoken.architect import ClaudeArchitect, require_api_key
from trimtoken.codegen import LlamaCodegen
from trimtoken.languages.base import get_language
from trimtoken.license import LicenseHook
from trimtoken.loop import UNVERIFIED, BuildResult, run_spec_build
from trimtoken.models import cache_dir, ensure_model, resolve_model_spec
from trimtoken.pricing import PriceTable, SpendLedger, load_prices
from trimtoken.redact import redact
from trimtoken.savings import AloneEstimate, estimate_claude_alone, render_meter


def perform_build(
    *,
    brief: str,
    model: str,
    language: str = "python",
    tests: dict[str, str] | None = None,
    out: str | Path | None = None,
    cap: float | None = None,
    prices_path: str | None = None,
    gguf: str | None = None,
    hf_repo: str | None = None,
    hf_file: str | None = None,
    model_sha256: str | None = None,
    threads: int = 8,
    max_fix_rounds: int | None = None,
    cache: str | Path | None = None,
    architect_factory=None,
    write_unit=None,
    ledger: SpendLedger | None = None,
    alone_request: str | None = None,
    report_extra: dict | None = None,
) -> tuple[BuildResult, AloneEstimate, str]:
    """Run one spec build and render the savings meter.

    ``ledger`` shares a spend cap with an earlier call, such as the expansion
    call of ``trimtoken new``. When an earlier call on the same architect wrote
    the brief, pass the original one-sentence request as ``alone_request``: the
    Claude-alone estimate then prices one call from that sentence, and every
    call on the architect (expansion included) is counted as measured spend.

    Pass ``architect_factory`` and ``write_unit`` in tests to avoid the network
    and the local model. The real path reads ``ANTHROPIC_API_KEY`` and, the
    first time a logic line needs code, downloads the GGUF.
    """
    licence = LicenseHook().evaluate(os.environ.get("TRIMTOKEN_LICENSE_KEY"))
    backend = get_language(language)
    prices = load_prices(prices_path)
    model_id = prices.resolve(model)
    ledger = ledger if ledger is not None else SpendLedger(cap)
    if architect_factory is None:
        require_api_key()
        architect = ClaudeArchitect(model_id, prices, ledger)
    else:
        architect = architect_factory(model_id, prices, ledger)

    codegen_box: dict = {}

    def local_write(unit_spec: dict) -> str:
        if write_unit is not None:
            return write_unit(unit_spec)
        if "codegen" not in codegen_box:
            spec = resolve_model_spec(backend, repo=hf_repo, filename=hf_file, sha256=model_sha256)
            root = Path(cache) if cache else cache_dir()
            local = gguf or os.environ.get("TRIMTOKEN_GGUF")
            path = ensure_model(spec, root=root, local_file=local)
            codegen_box["codegen"] = LlamaCodegen(backend, path, threads=threads)
        return codegen_box["codegen"].write_unit(unit_spec)

    result = run_spec_build(
        backend,
        architect,
        local_write,
        brief,
        tests,
        model_id,
        max_fix_rounds=max_fix_rounds,
    )
    estimate = estimate_claude_alone(
        brief=alone_request if alone_request is not None else brief,
        files=result.files,
        system=backend.alone_system(),
        prices=prices,
        model=model_id,
        input_note=(
            "the one-sentence request (not the expanded brief, which is an intermediate TrimToken wrote and paid for)"
            if alone_request is not None
            else "the brief"
        ),
    )
    meter = render_meter(
        model=model_id,
        input_tokens=result.spend.input_tokens,
        output_tokens=result.spend.output_tokens,
        cost_usd=result.spend.cost_usd,
        calls=[(call.label, call.input_tokens, call.output_tokens, call.cost_usd) for call in result.calls],
        estimate=estimate,
        licence_message=licence.message,
        local_units=result.local_units,
        local_characters=result.local_characters,
        price_source=prices.source,
    )
    if result.stopped == "unverified":
        meter += "\n\n" + UNVERIFIED
    codegen = codegen_box.get("codegen")
    if codegen is not None and codegen.shape_failures:
        meter += (
            f"\nLocal model shape check failed for {codegen.shape_failures} unit(s). "
            "That code was still placed in the project."
        )
    meter = redact(meter)
    if out:
        write_output(Path(out), result, estimate, meter, licence.message, prices, extra=report_extra)
    return result, estimate, meter


def perform_alone(
    *,
    brief: str,
    tests: dict[str, str],
    model: str,
    prices: PriceTable,
    ledger: SpendLedger,
    backend,
    architect_factory=None,
    max_fix_rounds: int | None = None,
) -> BuildResult:
    """Claude-alone arm used by the benchmark. Shares ``ledger`` across builds."""
    model_id = prices.resolve(model)
    if architect_factory is None:
        require_api_key()
        architect = ClaudeArchitect(model_id, prices, ledger)
    else:
        architect = architect_factory(model_id, prices, ledger)
    return run_alone(backend, architect, brief, tests, model_id, max_fix_rounds=max_fix_rounds)


def write_output(
    out: Path,
    result: BuildResult,
    estimate: AloneEstimate,
    meter: str,
    licence_message: str,
    prices: PriceTable,
    extra: dict | None = None,
) -> None:
    out.mkdir(parents=True, exist_ok=True)
    if result.files:
        for name, source in result.files.items():
            path = out / name
            if not _inside(out, path):
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(source, encoding="utf-8")
    report = {
        "arm": result.arm,
        "language": result.language,
        "model": result.model,
        "stopped": result.stopped,
        "tests_passed": result.tests_passed,
        "tests_total": result.tests_total,
        "fix_rounds": result.fix_rounds,
        "last_resort_units": result.last_resort_units,
        "failing": result.failing,
        "problems": result.problems,
        "spec_lines": len(result.spec.splitlines()) if result.spec else 0,
        "claude": {
            "input_tokens": result.spend.input_tokens,
            "output_tokens": result.spend.output_tokens,
            "cost_usd": result.spend.cost_usd,
            "calls": [
                {
                    "label": call.label,
                    "input_tokens": call.input_tokens,
                    "output_tokens": call.output_tokens,
                    "cost_usd": call.cost_usd,
                }
                for call in result.calls
            ],
        },
        "claude_alone_estimate": {
            "label": "estimate",
            "cost_usd": estimate.cost_usd,
            "input_tokens": estimate.input_tokens,
            "output_tokens": estimate.output_tokens,
            "method": estimate.method,
            "price_table": prices.source,
        },
        "local_units": result.local_units,
        "local_characters": result.local_characters,
        "licence": licence_message,
        "meter": meter,
        "error": result.error,
        "log": [redact(line) for line in result.log],
        "replies": list(result.replies),
    }
    if extra:
        report.update(extra)
    (out / "trimtoken-report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


def _inside(root: Path, path: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
    except ValueError:
        return False
    return True
