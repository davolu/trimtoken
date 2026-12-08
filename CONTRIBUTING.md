# Contributing

TrimToken is Apache 2.0. See [LICENSE](LICENSE).

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
pytest
```

The default test run does not call Claude and does not download the local model. Do not commit API keys, Hugging Face tokens, licence keys, `.env` files, spend ledgers, or logs. `bench-out/` and `trimtoken-report.json` are gitignored on purpose.

## Layout

- `src/trimtoken/loop.py` is the spec, compile, test, and fix loop. It does not know Python syntax.
- `src/trimtoken/languages/` holds one backend per output language. Python is the implemented backend.
- `src/trimtoken/languages/python/compiler.py` is the deterministic template compiler. Generated source is locked by `tests/golden/` and by the runtime tests in `tests/test_compiler.py`.
- `src/trimtoken/architect.py` calls Claude. It must not log or print `ANTHROPIC_API_KEY`.
- `src/trimtoken/models.py` downloads the GGUF and checks sha256.
- `src/trimtoken/license.py` is the Pro stub. Keep it free of network calls until a real check is designed.
- `src/trimtoken/benchmarks/projects/` holds the fresh briefs and hidden tests. Do not add reference solutions next to them.

## Adding a language

A language is a backend, not a fork of the loop. Python is the reference in `src/trimtoken/languages/python/`. The contract is `LanguageBackend` in `src/trimtoken/languages/base.py`.

Implement three areas:

1. **Templates and compiler.** Parse the spec for that language and emit source. Logic the templates cannot express becomes a unit spec (`author` of `v2`) with a placeholder the loop will fill. Register the backend with `trimtoken.languages.base.registry.register`. Python registers itself the first time a language is requested.
2. **Tests.** `test_command` is the argv (for Python, pytest). `count_tests`, `run_tests`, `blame`, and `failing_names` turn a failure into qualified unit names such as `Class.method`. The shared runner in `trimtoken/testing.py` writes a temp project and strips credentials from the child environment. Use it, or replace it if the language needs something else, and keep credentials out of the child.
3. **Local model and prompt format.** `local_model` returns the repo, filename, and sha256. `codegen_messages` builds the chat the model was trained on. `extract_unit` and `check_unit` keep a single function or class and report whether the shape matches. Sampling knobs live in `codegen_settings`. The shared CPU runner is `trimtoken.codegen.LlamaCodegen`; a language that cannot use that runner can still plug in through the `write_unit` callable the loop already accepts.

Architect prompts (`spec_system`, `fix_system`, `last_system`, and the Claude-alone prompts) live on the backend too, because they name the language and the spec format.

Add tests that build a tiny project with a scripted architect and a scripted local model, the way `tests/test_fix_loop.py` does. Do not require an API key.

`get_language("python")` is the pattern callers use. An unknown id raises `LanguageError` and names this extension point.

## Compiler changes

Change templates only with a failing test or a new golden file. To refresh a golden, compile the fixture under `tests/fixtures/specs/` with `compiler.compile_spec` and replace `tests/golden/<name>.json`. Review the diff as if it were the product: those strings are what users receive.

## Prices

The built-in table is `src/trimtoken/data/prices.json`, USD per million tokens. The benchmark numbers in the README use that table. If you change the built-in rates, say so in the README and do not leave the old measured percentages looking like they used the new rates.

## Pull requests

- `pytest` passes.
- User-facing text names Claude where Claude is the architect. Talk about other model hosts in generic terms.
- No keys, ledgers, or `.env` files in the diff.
