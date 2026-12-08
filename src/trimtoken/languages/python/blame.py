"""Map a pytest failure onto the logic units the local model wrote."""

from __future__ import annotations

import re


def unit_label(unit: dict) -> str:
    """Qualified name: ``Class.method`` for a method, otherwise the function name."""
    if unit.get("kind") == "method":
        return f"{unit['owner']}.{unit['name']}"
    return unit["name"]


def _tokens(text: str) -> set[str]:
    words = {token.lower() for token in re.findall(r"[A-Z]?[a-z]+|\d+", text)}
    return words - {"test", "handler", "service", "handle", "self"}


def unit_spans(files: dict[str, str], units: list[dict]) -> dict[str, tuple[str, int, int]]:
    """1-based line span of each local or last-resort unit inside the compiled files.

    The end line is inclusive. It matches pytest traceback line numbers.
    """
    spans: dict[str, tuple[str, int, int]] = {}
    for unit in units:
        if unit.get("author") not in ("v2", "claude"):
            continue
        source = files.get(unit["file"])
        if source is None:
            continue
        lines = source.splitlines()
        indent = unit.get("indent", 0)
        prefix = " " * indent + "def " + unit["name"] + "("
        owner_line = None
        if unit.get("kind") == "method":
            owner_line = next(
                (index for index, line in enumerate(lines) if line.startswith(f"class {unit['owner']}")),
                None,
            )
        start = next(
            (
                index
                for index, line in enumerate(lines)
                if line.startswith(prefix) and (owner_line is None or index > owner_line)
            ),
            None,
        )
        if start is None:
            continue
        end = start + 1
        while end < len(lines) and (not lines[end].strip() or lines[end].startswith(" " * (indent + 1))):
            end += 1
        spans[unit_label(unit)] = (unit["file"], start + 1, end)
    return spans


def select_failing_units(output: str, files: dict[str, str], units: list[dict]) -> list[str]:
    """Qualified units to blame for a pytest run.

    A traceback frame inside a unit wins. Otherwise the failing test's text is
    searched for the call. When several methods share a name, the owner named
    in the test wins, then the owner whose name overlaps the test name.
    """
    spans = unit_spans(files, units)
    hit: set[str] = set()
    pieces = re.split(r"\n_{3,} (\S+) _{3,}\n", output)
    sections = list(zip(pieces[1::2], pieces[2::2]))
    for test, body in sections:
        frames = [(name, int(line)) for name, line in re.findall(r"^(\w+\.py):(\d+): in \w+", body, re.M)]
        direct = {
            label
            for label, (filename, start, end) in spans.items()
            for frame_file, frame_line in frames
            if frame_file == filename and start <= frame_line <= end
        }
        if direct:
            hit |= direct
            continue
        candidates = []
        for unit in units:
            if unit.get("author") not in ("v2", "claude"):
                continue
            pattern = (r"\." if unit.get("kind") == "method" else r"\b") + re.escape(unit["name"]) + r"\("
            if re.search(pattern, body):
                candidates.append(unit)
        grouped: dict[str, list[dict]] = {}
        for unit in candidates:
            grouped.setdefault(unit["name"], []).append(unit)
        for group in grouped.values():
            chosen = group
            if len(group) > 1:
                named = [unit for unit in group if unit.get("owner") and re.search(rf"\b{re.escape(unit['owner'])}\b", body)]
                if named:
                    chosen = named
                else:
                    scores = {id(unit): len(_tokens(unit.get("owner", "")) & _tokens(test)) for unit in group}
                    best = max(scores.values())
                    chosen = [unit for unit in group if scores[id(unit)] == best] if best > 0 else []
            hit |= {unit_label(unit) for unit in chosen}
        if not candidates:
            pool = [unit for unit in units if unit.get("author") in ("v2", "claude")]
            scores = {
                unit_label(unit): len(
                    _tokens(unit.get("owner", "") + " " + unit["name"].replace("_", " "))
                    & _tokens(test.replace("_", " "))
                )
                for unit in pool
            }
            best = max(scores.values() or [0])
            if best > 0:
                hit |= {label for label, score in scores.items() if score == best}
    return sorted(hit)


def failing_test_names(output: str) -> list[str]:
    return sorted(set(re.findall(r"(?:FAILED|ERROR) \S+::(\w+)", output)))
