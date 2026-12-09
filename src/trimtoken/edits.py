"""SEARCH/REPLACE edits shared by the spec fix loop and the Claude-alone arm."""

from __future__ import annotations

import re

SEARCH_LINE = r"^[ \t]*<{5,}[ \t]*SEARCH(?:[ \t]+\S+)?[ \t]*$"

# A SEARCH/REPLACE block. Tolerant of: no target word after SEARCH, a label after
# REPLACE (git conflict style), whitespace around the markers, indented markers,
# CRLF line endings, code fences around the block, and a git "|||||||" base section.
SR_RE = re.compile(
    r"^(?P<indent>[ \t]*)<{5,}[ \t]*SEARCH(?:[ \t]+(?P<target>\S+))?[ \t]*$\n"
    r"(?P<old>(?:(?![ \t]*(?:={5,}|\|{5,}))[^\n]*\n)*)"
    r"(?:[ \t]*\|{5,}[^\n]*$\n(?:(?![ \t]*={5,})[^\n]*\n)*)?"
    r"[ \t]*={5,}[ \t]*$\n"
    r"(?P<new>(?:(?![ \t]*>{5,}[ \t]*REPLACE\b)[^\n]*(?:\n|$))*?)"
    r"^[ \t]*>{5,}[ \t]*REPLACE\b[^\n]*$",
    re.M,
)
OPEN_SEARCH_RE = re.compile(SEARCH_LINE, re.M)

FILE_RE = re.compile(r"###\s*FILE:\s*(\S+)[ \t]*\n```[a-z]*\n(.*?)\n?```", re.S)
UNIT_RE = re.compile(r"###\s*UNIT\s+([\w.]+)[ \t]*\n```[a-z]*\n(.*?)\n?```", re.S)
FENCE_RE = re.compile(r"```(?:ya?ml)?\n(.*?)```", re.S)


def _normalize_newlines(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _dedent_by(block: str, indent: str) -> str:
    """Remove up to ``len(indent)`` leading spaces or tabs from each line."""
    width = len(indent)
    if not width or not block:
        return block
    out = []
    for line in block.split("\n"):
        i = 0
        while i < width and i < len(line) and line[i] in " \t":
            i += 1
        out.append(line[i:])
    return "\n".join(out)


def parse_sr_blocks(text: str) -> tuple[list[tuple[str, str, str]], int]:
    """Return ``(blocks, unclosed)``.

    Each block is ``(target, old, new)``. ``unclosed`` counts SEARCH markers that
    never reached a REPLACE marker, so a malformed reply is not mistaken for an
    empty one.
    """
    text = _normalize_newlines(text)
    blocks: list[tuple[str, str, str]] = []
    spans: list[tuple[int, int]] = []
    for match in SR_RE.finditer(text):
        old = match.group("old")
        new = match.group("new")
        if old.endswith("\n"):
            old = old[:-1]
        if new.endswith("\n"):
            new = new[:-1]
        indent = match.group("indent")
        blocks.append((match.group("target") or "", _dedent_by(old, indent), _dedent_by(new, indent)))
        spans.append(match.span())
    unclosed = 0
    for opener in OPEN_SEARCH_RE.finditer(text):
        if not any(start <= opener.start() < end for start, end in spans):
            unclosed += 1
    return blocks, unclosed


def _fuzzy_replace(code: str, search: str, replace: str) -> tuple[str, bool]:
    """Match ignoring leading and trailing whitespace on every line.

    Only used when the exact and trailing-space matches fail. The replacement
    keeps its own indentation.
    """
    code_lines = code.split("\n")
    search_lines = search.split("\n")
    if search_lines and search_lines[-1] == "":
        search_lines = search_lines[:-1]
    if not search_lines or not "".join(search_lines).strip():
        return code, False
    want = [line.strip() for line in search_lines]
    have = [line.strip() for line in code_lines]
    for start in range(0, len(have) - len(want) + 1):
        if have[start : start + len(want)] == want:
            new_lines = code_lines[:start] + replace.split("\n") + code_lines[start + len(want) :]
            return "\n".join(new_lines), True
    return code, False


def apply_sr(code: str, search: str, replace: str) -> tuple[str, bool]:
    """Replace the first exact match. A second try ignores trailing spaces on each line."""
    if search in code:
        return code.replace(search, replace, 1), True
    stripped_search = "\n".join(line.rstrip() for line in search.split("\n"))
    stripped_code = "\n".join(line.rstrip() for line in code.split("\n"))
    if stripped_search and stripped_search in stripped_code:
        return stripped_code.replace(stripped_search, replace, 1), True
    return _fuzzy_replace(code, search, replace)


def apply_spec_edits(spec: str, text: str) -> tuple[str, int, int]:
    """Apply every SEARCH block to the spec. The target word is ignored.

    Returns the new spec, how many blocks matched, and how many did not
    (including SEARCH blocks that were never closed by REPLACE).
    """
    ok = 0
    bad = 0
    blocks, unclosed = parse_sr_blocks(text)
    for _target, old, new in blocks:
        spec, applied = apply_sr(spec, old, new)
        if applied:
            ok += 1
        else:
            bad += 1
    return spec, ok, bad + unclosed


def apply_file_edits(files: dict[str, str], text: str) -> tuple[dict[str, str], int]:
    """Apply ``### FILE:`` rewrites and per-file SEARCH blocks.

    Returns a new mapping and the number of SEARCH blocks that did not apply.
    """
    updated = dict(files)
    missed = 0
    for name, code in FILE_RE.findall(text):
        updated[name] = code.rstrip() + "\n"
    blocks, unclosed = parse_sr_blocks(text)
    missed += unclosed
    for target, old, new in blocks:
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
