"""Command line: new, build, bench, model fetch, and the MCP server."""

from __future__ import annotations

import argparse
import os
import sys
import traceback
from pathlib import Path

from trimtoken import __version__
from trimtoken.bench import DEFAULT_ARMS, DEFAULT_MODELS, render_summary, run_benchmark
from trimtoken.errors import BudgetExceeded, TrimTokenError
from trimtoken.languages.base import available_languages, get_language
from trimtoken.mcp_server import serve
from trimtoken.models import cache_dir, ensure_model, resolve_model_spec
from trimtoken.pricing import load_prices
from trimtoken.redact import redact
from trimtoken.savings import format_usd
from trimtoken.service import perform_build


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    handler = getattr(args, "handler", None)
    if handler is None:
        parser.print_help()
        return 2
    try:
        return handler(args)
    except BudgetExceeded as exc:
        print(redact(str(exc)), file=sys.stderr)
        return 2
    except TrimTokenError as exc:
        print(redact(str(exc)), file=sys.stderr)
        return 1
    except BrokenPipeError:
        return 0
    except Exception as exc:
        print(redact(f"{type(exc).__name__}: {exc}"), file=sys.stderr)
        if os.environ.get("TRIMTOKEN_DEBUG"):
            buffer = sys.stderr
            print(redact(traceback.format_exc()), file=buffer)
        return 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="trimtoken",
        description="Build Python backends from a brief, with less Claude spend.",
    )
    parser.add_argument("--version", action="version", version=f"trimtoken {__version__}")
    commands = parser.add_subparsers(dest="command")

    build = commands.add_parser("build", help="compile a brief into a Python project")
    build.add_argument("brief", help="path to the project brief (Markdown)")
    build.add_argument("--model", required=True, help="Claude model id or alias, such as sonnet")
    build.add_argument("--out", required=True, help="directory to write the project into")
    build.add_argument(
        "--tests",
        help="directory of pytest files. Without tests the build is unverified and the command exits non-zero",
    )
    build.add_argument("--language", default="python", help="language backend (default: python)")
    build.add_argument("--cap", type=float, help="spend cap in USD for this build")
    build.add_argument("--prices", help="JSON price table. Defaults to the built-in Claude rates")
    build.add_argument("--max-fix-rounds", type=int, default=None, help="spec fix rounds before the last resort (default 2)")
    build.add_argument("--threads", type=int, default=8, help="CPU threads for the local model")
    _model_flags(build)
    build.set_defaults(handler=cmd_build)

    new = commands.add_parser(
        "new",
        help="expand a one-sentence request into a brief and starter tests, then build",
    )
    new.add_argument("request", help="one sentence, for example \"build me a bike shop backend\"")
    new.add_argument("--model", default="sonnet", help="Claude model id or alias (default: sonnet)")
    new.add_argument("--out", help="directory for brief.md, tests/ and the project (default: ./trimtoken-<words>)")
    new.add_argument("--yes", action="store_true", help="build without asking 'Build now?'")
    new.add_argument("--language", default="python", help="language backend (default: python)")
    new.add_argument("--cap", type=float, help="spend cap in USD, expansion call included")
    new.add_argument("--prices", help="JSON price table")
    new.add_argument("--max-fix-rounds", type=int, default=None, help="spec fix rounds before the last resort (default 2)")
    new.add_argument("--threads", type=int, default=8, help="CPU threads for the local model")
    _model_flags(new)
    new.set_defaults(handler=cmd_new)

    bench = commands.add_parser("bench", help="run the fresh benchmark, both arms, under a spend cap")
    bench.add_argument("--cap", type=float, required=True, help="spend cap in USD. The published run used 6")
    bench.add_argument("--out", default="bench-out", help="directory for this run's results (default: bench-out)")
    bench.add_argument("--projects", help="comma-separated project keys (default: the three fresh projects)")
    bench.add_argument("--models", help="comma-separated model aliases (default: haiku,sonnet,opus,fable)")
    bench.add_argument("--reps", type=int, default=2, help="repetitions per cell (default 2)")
    bench.add_argument("--arms", default="alone,spec", help="alone, spec, or both (default: alone,spec)")
    bench.add_argument("--language", default="python")
    bench.add_argument("--prices", help="JSON price table")
    bench.add_argument("--threads", type=int, default=8)
    _model_flags(bench)
    bench.set_defaults(handler=cmd_bench)

    mcp = commands.add_parser("mcp", help="serve the build tool over stdio for an MCP client")
    mcp.set_defaults(handler=cmd_mcp)

    model = commands.add_parser("model", help="manage the local code model")
    model_commands = model.add_subparsers(dest="model_command")
    fetch = model_commands.add_parser("fetch", help="download the GGUF into the user cache and check its sha256")
    fetch.add_argument("--language", default="python")
    _model_flags(fetch)
    fetch.set_defaults(handler=cmd_model_fetch)
    model.set_defaults(handler=cmd_model)

    return parser


def _model_flags(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--gguf", help="local GGUF path. The checksum is still checked")
    parser.add_argument("--hf-repo", help="Hugging Face repo. Default: davolu/pycodegen-fn-0.5b-v3")
    parser.add_argument("--hf-file", help="file name inside the repo")
    parser.add_argument("--model-sha256", help="expected sha256. Required if you change the repo or file")
    parser.add_argument("--cache", help="cache directory. Default: $XDG_CACHE_HOME/trimtoken or ~/.cache/trimtoken")


def cmd_build(args: argparse.Namespace) -> int:
    brief_path = Path(args.brief)
    if not brief_path.is_file():
        raise TrimTokenError(f"Brief not found: {brief_path}")
    brief = brief_path.read_text(encoding="utf-8")
    tests = _load_tests(args.tests) if args.tests else None
    result, _estimate, meter = perform_build(
        brief=brief,
        model=args.model,
        language=args.language,
        tests=tests,
        out=args.out,
        cap=args.cap,
        prices_path=args.prices,
        gguf=args.gguf,
        hf_repo=args.hf_repo,
        hf_file=args.hf_file,
        model_sha256=args.model_sha256,
        threads=args.threads,
        max_fix_rounds=args.max_fix_rounds,
        cache=args.cache,
    )
    for line in result.log:
        print(redact(line), flush=True)
    print(meter, flush=True)
    if result.stopped == "budget":
        return 2
    if result.stopped == "passed" and result.files:
        return 0
    return 1


def cmd_new(args: argparse.Namespace) -> int:
    from trimtoken.newcmd import run_new

    outcome = run_new(
        args.request,
        model=args.model,
        out=args.out,
        yes=args.yes,
        cap=args.cap,
        prices_path=args.prices,
        language=args.language,
        max_fix_rounds=args.max_fix_rounds,
        threads=args.threads,
        gguf=args.gguf,
        hf_repo=args.hf_repo,
        hf_file=args.hf_file,
        model_sha256=args.model_sha256,
        cache=args.cache,
    )
    result = outcome.result
    if result is not None:
        for line in result.log:
            print(redact(line), flush=True)
        print(outcome.meter, flush=True)
    for message in outcome.messages:
        print(redact(message), flush=True)
    return outcome.exit_code


def cmd_bench(args: argparse.Namespace) -> int:
    prices = load_prices(args.prices)
    projects = [item.strip() for item in args.projects.split(",")] if args.projects else None
    models = [item.strip() for item in args.models.split(",")] if args.models else list(DEFAULT_MODELS)
    arms = tuple(item.strip() for item in args.arms.split(",") if item.strip())
    if not arms:
        arms = DEFAULT_ARMS
    project_list = projects or ["f1_library", "f2_tickets", "f3_fleet"]
    planned = args.reps * len(project_list) * len(models) * len(arms)
    print(
        f"Benchmark plan: {len(project_list)} projects x {len(models)} models x {args.reps} reps "
        f"x {len(arms)} arms = {planned} builds. Spend cap {format_usd(args.cap)}.",
        flush=True,
    )
    print(
        "A call is refused when the spend so far plus that call's worst case would pass the cap. "
        "Results land in " + args.out + ".",
        flush=True,
    )
    rows, ledger = run_benchmark(
        projects=projects,
        models=models,
        reps=args.reps,
        arms=arms,
        cap=args.cap,
        out_dir=args.out,
        prices=prices,
        language=args.language,
        threads=args.threads,
        gguf=args.gguf,
        hf_repo=args.hf_repo,
        hf_file=args.hf_file,
        model_sha256=args.model_sha256,
        cache=args.cache,
    )
    print(render_summary(rows, args.cap, ledger.spent), flush=True)
    if any(row["stopped"] == "budget" for row in rows):
        return 2
    if any(row["stopped"] == "error" for row in rows):
        return 1
    return 0


def cmd_mcp(args: argparse.Namespace) -> int:
    serve()
    return 0


def cmd_model(args: argparse.Namespace) -> int:
    if getattr(args, "model_command", None) is None:
        print("Use `trimtoken model fetch` to download the local GGUF.", file=sys.stderr)
        return 2
    return args.handler(args)


def cmd_model_fetch(args: argparse.Namespace) -> int:
    backend = get_language(args.language)
    spec = resolve_model_spec(backend, repo=args.hf_repo, filename=args.hf_file, sha256=args.model_sha256)
    root = Path(args.cache) if args.cache else cache_dir()
    path = ensure_model(spec, root=root, local_file=args.gguf)
    print(f"Model ready: {path}")
    print(f"sha256: {spec.sha256}")
    print(f"Languages available: {', '.join(available_languages())}")
    return 0


def _load_tests(path: str) -> dict[str, str]:
    root = Path(path)
    if not root.is_dir():
        raise TrimTokenError(f"Tests directory not found: {root}")
    tests = {}
    for item in sorted(root.rglob("*.py")):
        if item.name == "__init__.py":
            continue
        tests[item.relative_to(root).as_posix()] = item.read_text(encoding="utf-8")
    if not tests:
        raise TrimTokenError(f"No Python tests in {root}")
    return tests
