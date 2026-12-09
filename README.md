# TrimToken

TrimToken cuts the Claude bill for generating Python backend projects. Claude writes a short YAML spec. A deterministic template compiler turns that spec into the full project. A small local model writes the short logic lines inside methods. Tests run, and on a failure Claude edits the spec, not the whole codebase.

The fresh benchmark measured **37.3% lower Claude spend** than Claude writing the project alone, with **48 of 48 builds passing**. See [Measured benchmark](#measured-benchmark) for the real numbers and the limits of that claim.

Python is the implemented language. The package is built so another language can be added as a backend: its own templates and compiler, its own test command, and its own local model and prompt format. TypeScript/JavaScript, Rust, and HTML front ends are the ones planned next. See [Roadmap](#roadmap).

Licence: Apache 2.0. See [LICENSE](LICENSE).

## How it works

1. You give TrimToken a project brief and, when you have them, tests.
2. Claude reads the brief and writes a compact YAML spec (a CSPEC). The vocabulary is fixed: three architectures (layered, CQRS, hexagonal), entities, fields, validation rules, and a few extra methods. The spec format is in `src/trimtoken/languages/python/SPEC_FORMAT.md`.
3. The compiler is ordinary Python. It does not call a model. It fills in errors, models, repositories, services or command handlers, HTTP-style handlers, and, for the hexagonal style, ports, mappers, and adapters.
4. Each one-line `logic` entry becomes a unit for the local model, `pycodegen-fn-0.5b-v3` (a Q4_K_M GGUF, about 398 MB). It runs on CPU through llama.cpp and writes one function or method per call. Rules and status transitions that the templates already know are not sent to the model. A static check then rewrites `self.function()` to `function()` when `function` is defined at module level, and any remaining call to an undefined `self.name()` is sent through the fix loop.
5. Pytest runs in a temporary directory. The child process does not receive API keys.
6. If something fails, Claude edits the spec with search-and-replace, for up to two rounds. The tests themselves are not shown up front. Claude sees pytest's failure output.
7. If the spec edits are not enough, Claude rewrites the one failing unit, identified by its qualified name (`BookService.remove_copies`, or a module function name).

A separate Claude-alone path is included for the benchmark. There, Claude writes the Python files directly and may edit them for up to two rounds. `trimtoken build` uses the spec path.

## Install

Install from a checkout of this repository. Python 3.10 or newer.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

`llama-cpp-python` is a dependency because inference runs on CPU through llama.cpp. The first build that has logic lines downloads the GGUF into the user cache (`~/.cache/trimtoken`, or `$XDG_CACHE_HOME/trimtoken`, or `$TRIMTOKEN_CACHE`) and checks its sha256 before loading it.

The default model repo is `davolu/pycodegen-fn-0.5b-v3`, file `pycodegen-fn-0.5b-v3-q4_k_m.gguf`. The model repo is public, so the download needs no Hugging Face token. `HF_TOKEN` is optional and only matters if you point TrimToken at a private or gated model repo:

```bash
export ANTHROPIC_API_KEY="your key"
export HF_TOKEN="your token"    # optional; only for a private or gated model repo
```

TrimToken reads those variables and does not log or print them. A checksum mismatch deletes a bad download. To point at another build, pass `--hf-repo`, `--hf-file`, and `--model-sha256` together. A local file is `--gguf /path/to/file.gguf`; the checksum is still checked.

You can download the model before the first build:

```bash
trimtoken model fetch
```

## Quickstart

Start from one sentence. `trimtoken new` makes one Claude call that expands the sentence into a full brief (in the style of `examples/workshop/brief.md`) and test data for each entity, plus a pytest file for the extra rules. TrimToken writes the standard per-entity tests (model, repository, CRUD, validation, handlers) from the test data with a template. It saves `brief.md` and `tests/`, shows the brief, and asks `Build now? [Y/n/e=edit]`. `e` opens `$EDITOR` on the brief. Then it runs the normal build against those tests. `--yes` skips the question.

```bash
trimtoken new "build me a bike shop backend" --model sonnet --out ./bike-shop
```

TrimToken builds small Python backends from three templates: layered, CQRS (add "CQRS style" to the sentence) and hexagonal. If the sentence asks for something else, such as a front end or a non-Python app, `trimtoken new` says so and builds nothing.

Three live runs on Sonnet 5.5 on 9 December 2026. The first two used an earlier version of the expansion call, which read all three reference briefs and their tests and had Claude write every test file. For the third, the expansion call was made smaller: it reads the layered reference brief, the architecture and extra-rules sections of the other two, and one extras test file, and Claude writes only the brief, the test data and the extras tests.

| Request | Expansion prompt | Tests | Fix rounds | Last resort | Claude $ (expansion call) | Meter's Claude-alone estimate | Compared with the estimate |
|---|---|---|---|---|---|---|---|
| "build me a backend for a small gym: members, trainers, classes and bookings" | earlier, larger | 23/23 | 1 | no | $0.1994 ($0.1614) | $0.0345 | −477.7% |
| "a library backend with books, members and loans, CQRS style" | earlier, larger | 15/15 | 1 | no | $0.1629 ($0.1216) | $0.0236 | −591.4% |
| "build me a backend for a small gym: members, trainers, classes and bookings" | current, smaller | 30/30 | 1 | no | $0.1313 ($0.0965) | $0.0361 | −263.8% |

`trimtoken new` does not save money on a one-sentence request. The expansion call reads reference briefs and writes a full brief and tests, and in these runs it cost 73% to 81% of the total. The estimate prices one imagined Claude call that writes only the project source from the one sentence, so it does not include writing a brief or tests. All three builds passed their generated tests, and an independent pytest run agreed. In each, one fix round applied edits and no last resort ran.

If you already have a brief, skip the expansion call:

`examples/workshop/` is a layered bike-workshop brief of about the same size as the benchmark projects, with a real pytest suite, so the build is checked by tests. It does not promise a saving. In a live run on 9 December 2026, the workshop build on Sonnet 5.5 passed 21 of 21 tests but cost $0.0590, while the meter's Claude-alone estimate was $0.0406 (−45.2%, meaning dearer). Two spec-fix rounds applied no edits, and Claude then rewrote two units as a last resort. A later Sonnet 5.5 run, with a more tolerant fix-reply parser that accepts a SEARCH marker with no target word, passed 21 of 21 after one fix round for $0.0357, against an estimate of $0.0409 (+12.5%). The same example on Haiku 5.5 passed 21 of 21 on the first try for $0.0019, against an estimate of $0.0020 (+6.5%). These meter comparisons are against an estimate, not a measured Claude-alone run, and one run per setting is not an average.

```bash
trimtoken build examples/workshop/brief.md --model sonnet --out ./app --tests examples/workshop/tests
```

`--model` accepts `haiku`, `sonnet`, `opus`, `fable`, or a full model id that is listed in the price table.

`--cap 1.50` refuses the next Claude call when the spend so far plus that call's worst case (the full output budget, priced from the table) would pass the cap.

A run with no `--tests` still writes the project, then reports it as **unverified** and exits non-zero. Pass a test directory so failures can drive the fix loop.

## Savings meter

After every build, TrimToken prints two figures.

**Claude spend (measured).** Input tokens, output tokens, the number of calls, and the dollars those calls cost. Cache tokens reported by the API are counted as input tokens and priced at the input rate. The rates are base rates.

**Claude-alone cost (estimate, not a measurement).** One imagined Claude call that writes the same source this build produced, with no fix rounds. Input tokens are the character length of the Claude-alone system prompt plus the brief, divided by 4 and rounded up. Output tokens are the character length of the generated source, divided by 4 and rounded up. That is not the API tokenizer. The meter prints this method in full, including the rates it used.

The price table ships at `src/trimtoken/data/prices.json` (USD per million tokens) and is overridden with `--prices prices.json` or by editing a copy. The built-in rates are the ones used for the benchmark below, taken from the Claude price page on 2026-12-08:

| Model | Input | Output |
|---|---|---|
| claude-haiku-5-5 | $0.10 | $0.50 |
| claude-sonnet-5-5 | $2.00 | $10.00 |
| claude-opus-5-5 | $4.00 | $20.00 |
| claude-fable-5-2 | $8.00 | $40.00 |

The project directory also gets `trimtoken-report.json` with the same numbers. It does not contain API keys.

The per-build estimate is a different number from the benchmark below. The benchmark ran Claude alone for real and compared the invoices. The meter does not re-run that baseline.

The saving shows up on real-sized projects and on the larger models. A tiny brief can make the spec longer than the code it replaces, so the meter shows a loss against its estimate. A one-entity notes brief on Haiku did that: the meter read −81% versus the estimate, meaning the build cost more than the estimate. The cheapest model can cost slightly more even on the benchmark projects. In the fresh run, Haiku 5.5 was 4.7% more expensive than Claude alone ($0.0132 versus $0.0126). Sonnet 5.5, Opus 5.5, and Fable 5.2 were cheaper. A single build can still come out dearer than the estimate, as the workshop run on Sonnet above did.

## Benchmark

`trimtoken bench` reruns the fresh comparison on the three projects shipped in the package: `f1_library` (layered), `f2_tickets` (CQRS), and `f3_fleet` (hexagonal). It runs both arms, Claude alone and then the spec builder, and it stops scheduling further builds when the shared spend cap would be passed.

```bash
trimtoken bench --cap 6 --out ./bench-out
```

The published run used `--cap 6`. Defaults are 4 models, 2 repetitions, and both arms (48 builds). Narrow it while you are checking the wiring:

```bash
trimtoken bench --cap 1 --projects f1_library --models haiku --reps 1 --out ./bench-out
```

Results in `--out` are this run's invoices. They are not a copy of the published table. Existing result files are skipped, so a stopped run can continue in the same directory.

The hidden tests travel with the package. Reference solutions do not. Tests are passed to pytest and, on failure, only pytest's output is shown to Claude.

## Measured benchmark

These figures are copied from the fresh run (3 projects, 4 Claude models, 2 repetitions each, both arms). Cost is Claude API dollars per project build, including fix rounds and the last-resort rewrite. The local model ran on CPU. Prices are the base rates above, with no prompt-cache discount. "% change" is the spec arm's mean versus the Claude-alone mean.

### Per cell

| project | model | A n | A mean $ (min-max) | A tests per run | A fix rounds | S n | S mean $ (min-max) | S tests per run | S fix rounds | last resort | change |
|---|---|---|---|---|---|---|---|---|---|---|---|
| f1_library | Haiku 5.5 | 2 | $0.0041 (0.0040-0.0042) | 27, 27 /27 | 0, 0 | 2 | $0.0042 (0.0034-0.0051) | 27, 27 /27 | 2, 1 | 1/2 | +3.4% |
| f1_library | Sonnet 5.5 | 2 | $0.0485 (0.0482-0.0488) | 27, 27 /27 | 0, 0 | 2 | $0.0434 (0.0362-0.0506) | 27, 27 /27 | 1, 2 | 0/2 | -10.4% |
| f1_library | Opus 5.5 | 2 | $0.0925 (0.0910-0.0940) | 27, 27 /27 | 0, 0 | 2 | $0.0700 (0.0698-0.0701) | 27, 27 /27 | 1, 1 | 0/2 | -24.4% |
| f1_library | Fable 5.2 | 2 | $0.2411 (0.2398-0.2424) | 27, 27 /27 | 0, 0 | 2 | $0.1757 (0.1684-0.1830) | 27, 27 /27 | 1, 1 | 0/2 | -27.1% |
| f2_tickets | Haiku 5.5 | 2 | $0.0034 (0.0034-0.0034) | 21, 21 /21 | 0, 0 | 2 | $0.0049 (0.0047-0.0051) | 21, 21 /21 | 2, 2 | 1/2 | +42.9% |
| f2_tickets | Sonnet 5.5 | 2 | $0.0515 (0.0501-0.0530) | 21, 21 /21 | 0, 0 | 2 | $0.0654 (0.0631-0.0676) | 21, 21 /21 | 2, 2 | 2/2 | +26.8% |
| f2_tickets | Opus 5.5 | 2 | $0.0958 (0.0901-0.1015) | 21, 21 /21 | 0, 0 | 2 | $0.1048 (0.0689-0.1407) | 21, 21 /21 | 2, 1 | 1/2 | +9.4% |
| f2_tickets | Fable 5.2 | 2 | $0.3101 (0.3013-0.3189) | 21, 21 /21 | 0, 0 | 2 | $0.2566 (0.2519-0.2613) | 21, 21 /21 | 2, 2 | 0/2 | -17.3% |
| f3_fleet | Haiku 5.5 | 2 | $0.0051 (0.0047-0.0055) | 33, 33 /33 | 0, 0 | 2 | $0.0041 (0.0040-0.0042) | 33, 33 /33 | 1, 1 | 0/2 | -19.8% |
| f3_fleet | Sonnet 5.5 | 2 | $0.0720 (0.0715-0.0724) | 33, 33 /33 | 0, 0 | 2 | $0.0421 (0.0328-0.0515) | 33, 33 /33 | 0, 1 | 0/2 | -41.5% |
| f3_fleet | Opus 5.5 | 2 | $0.1376 (0.1303-0.1449) | 33, 33 /33 | 0, 0 | 2 | $0.0678 (0.0513-0.0844) | 33, 33 /33 | 1, 0 | 0/2 | -50.7% |
| f3_fleet | Fable 5.2 | 2 | $0.5335 (0.5294-0.5376) | 33, 33 /33 | 0, 0 | 2 | $0.1616 (0.1283-0.1948) | 33, 33 /33 | 1, 0 | 0/2 | -69.7% |

A is Claude alone. S is the spec builder.

### Per model (sum of cell means over the 3 projects)

| model | A $ | S $ | change |
|---|---|---|---|
| Haiku 5.5 | $0.0126 | $0.0132 | +4.7% |
| Sonnet 5.5 | $0.1720 | $0.1509 | -12.3% |
| Opus 5.5 | $0.3259 | $0.2426 | -25.6% |
| Fable 5.2 | $1.0847 | $0.5939 | -45.2% |

### Per project (sum of cell means over the 4 models)

| project | architecture | A $ | S $ | change |
|---|---|---|---|---|
| f1_library | layered | $0.3862 | $0.2934 | -24.0% |
| f2_tickets | CQRS | $0.4609 | $0.4316 | -6.3% |
| f3_fleet | hexagonal | $0.7482 | $0.2756 | -63.2% |

**Overall** (sum of cell means, 12 cells): A $1.5952, S $1.0006, change -37.3%.

Runs that passed every hidden test: A 24/24, S 24/24, which is 48/48 builds. Cells where the spec mean was cheaper: 8/12.

Fable 5.2 was 45.2% cheaper across the three projects. Haiku 5.5 was 4.7% more expensive. The savings show up on the larger models, and they are uneven across projects: the hexagonal fleet project dropped 63.2%, the CQRS tickets project 6.3%.

The benchmark's Claude spend was $5.1917 over 83 calls, under a $6.00 cap.

### What this benchmark does and does not say

- It covers Python backends only.
- It covers three architecture styles: layered, CQRS, and hexagonal.
- It is a small benchmark: 3 projects, 21 to 33 hidden tests each, 2 repetitions, 4 Claude models.
- The briefs ask for those three architectures. This is a measure of new domains and new business rules inside the templates, not of arbitrary software.
- A single `trimtoken build` prints an estimate of Claude-alone cost. The percentages in this section were measured by running Claude alone.

## MCP

`trimtoken mcp` serves the build as one stdio tool named `build`, for a coding agent that can launch a local process. Setup for common clients is in [docs/mcp.md](docs/mcp.md): the same `command`, `args`, and `env` fields, placed in whatever settings file the client uses for local stdio servers.

## Licence hook

`trimtoken.license.LicenseHook.evaluate` is the seam for a future Pro tier. In this release it returns a community status, ignores any key, and does not contact the network. There is no payment flow and no online licence check. Set `TRIMTOKEN_LICENSE_KEY` only if you are wiring a replacement hook; the stub does not read it back out and does not log it.

## Limitations

- One language backend: Python. In-memory CRUD in the three architectures above.
- Logic lines have to be short sentences the 0.5B model can implement. The shape check does not retry; temperature is 0, matching the measured run.
- The fix loop edits the spec at most twice, then rewrites only the units a failing test points at.
- Claude is the architect. Other hosts are not wired up.
- The local model download is about 398 MB and runs on CPU, which is slower than a hosted model.
- The default model repo is public. `HF_TOKEN` is optional and only needed for a private or gated model repo.
- The per-build Claude-alone number is an estimate. The 37.3% figure is the benchmark result, with the limits above. It is a saving on real-sized projects and the larger models. Haiku 5.5 was 4.7% more expensive in that run ($0.0132 versus $0.0126), and a tiny project can cost more than the estimate.

## Roadmap

More Python templates: further architectures and a wider rule vocabulary, still compiled without a model call.

More languages, each as a backend registered next to `trimtoken.languages.python`:

- TypeScript and JavaScript
- Rust
- HTML front ends

A backend supplies three things: the templates and compiler, the test-runner command and how to read its output, and the local model plus the prompt format that model was trained with. The spec loop, the Claude client, the price table, the savings meter, and the CLI stay shared. [CONTRIBUTING.md](CONTRIBUTING.md) describes the interface.

The Pro licence hook can grow a real check later. This release leaves it as a stub.

## Development

```bash
pip install -e ".[dev]"
pytest
```

The tests mock Claude and the local model. They do not need `ANTHROPIC_API_KEY` or a GGUF download.
