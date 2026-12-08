"""SEARCH/REPLACE edits shared by the spec fix loop and the Claude-alone arm."""

from __future__ import annotations

import re

SR_RE = re.compile(
    r"<<<<<<< SEARCH[ \t]+(\S+)[ \t]*\n(.*?)\n=======\n(.*?)\n?>>>>>>> REPLACE",
    re.S,
)
FILE_RE = re.compile(r"###\s*FILE:\s*(\S+)[ \t]*\n```[a-z]*\n(.*?)\n?```", re.S)
UNIT_RE = re.compile(r"###\s*UNIT\s+([\w.]+)[ \t]*\n```[a-z]*\n(.*?)\n?```", re.S)
FENCE_RE = re.compile(r"```(?:ya?ml)?\n(.*?)```", re.S)


def apply_sr(code: str, search: str, replace: str) -> tuple[str, bool]:
    """Replace the first exact match. A second try ignores trailing spaces on each line."""
    if search in code:
        return code.replace(search, replace, 1), True
    stripped_search = "\n".join(line.rstrip() for line in search.split("\n"))
    stripped_code = "\n".join(line.rstrip() for line in code.split("\n"))
    if stripped_search and stripped_search in stripped_code:
        return stripped_code.replace(stripped_search, replace, 1), True
    return code, False


def apply_spec_edits(spec: str, text: str) -> tuple[str, int, int]:
    """Apply every SEARCH block to the spec. The target word is ignored.

    Returns the new spec, how many blocks matched, and how many did not.
    """
    ok = 0
    bad = 0
    for _target, old, new in SR_RE.findall(text):
        spec, applied = apply_sr(spec, old, new)
        if applied:
            ok += 1
        else:
            bad += 1
    return spec, ok, bad


def apply_file_edits(files: dict[str, str], text: str) -> tuple[dict[str, str], int]:
    """Apply ``### FILE:`` rewrites and per-file SEARCH blocks.

    Returns a new mapping and the number of SEARCH blocks that did not apply.
    """
    updated = dict(files)
    missed = 0
    for name, code in FILE_RE.findall(text):
        updated[name] = code.rstrip() + "\n"
    for target, old, new in SR_RE.findall(text):
        if target not in updated:
            missed += 1
            continue
        updated[target], applied = apply_sr(updated[target], old, new)
        if not applied:
            missed += 1
    return updated, missed


def extract_yaml_block(text: str) -> str:
    """Return the first fenced YAML block, or the whole text when there is no fence."""
    match = FENCE_RE.search(text)
    body = match.group(1) if match else text
    return body.rstrip() + "\n"


def parse_unit_blocks(text: str) -> dict[str, str]:
    """Map ``### UNIT name`` blocks to their code."""
    return {name: code.rstrip() + "\n" for name, code in UNIT_RE.findall(text)}


def map_unit_names(overrides: dict[str, str], labels: list[str]) -> dict[str, str]:
    """Attach an unqualified reply name to the one candidate with that method name.

    ``BookService.remove_copies`` stays as it is. ``remove_copies`` is renamed
    only when exactly one candidate ends with that name.
    """
    known = set(labels)
    mapped = dict(overrides)
    for name in list(mapped):
        if name in known:
            continue
        suffix = name.split(".")[-1]
        hits = [label for label in labels if label.split(".")[-1] == suffix]
        if len(hits) == 1:
            mapped[hits[0]] = mapped.pop(name)
    return mapped
