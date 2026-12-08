"""Cheap checks on generated Python, before pytest.

The local model sometimes writes ``self._validate_note(item)`` when
``_validate_note`` is a module-level function. That raises AttributeError.
When ``self.name(...)`` is not a method on the class or its bases, and
``name`` is a function in the same file, the ``self.`` prefix is removed.
Any other direct ``self.name(...)`` that is not a method or an ``__init__``
attribute is reported so the fix loop can see it.
"""

from __future__ import annotations

import ast


def audit_project(files: dict[str, str]) -> tuple[dict[str, str], list[str], list[str]]:
    """Return rewritten files, notes about automatic edits, and remaining problems."""
    trees: dict[str, ast.AST] = {}
    for name, source in files.items():
        try:
            trees[name] = ast.parse(source)
        except SyntaxError:
            continue
    classes: dict[str, ast.ClassDef] = {}
    for tree in trees.values():
        for node in tree.body:
            if isinstance(node, ast.ClassDef) and node.name not in classes:
                classes[node.name] = node
    rewritten = dict(files)
    notes: list[str] = []
    problems: list[str] = []
    for name, tree in trees.items():
        functions = {
            node.name
            for node in tree.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        }
        new_source, file_notes, file_problems = _audit_file(name, tree, files[name], classes, functions)
        rewritten[name] = new_source
        notes.extend(file_notes)
        problems.extend(file_problems)
    return rewritten, notes, problems


def _methods(node: ast.ClassDef) -> set[str]:
    return {
        stmt.name
        for stmt in node.body
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef))
    }


def _init_attributes(node: ast.ClassDef) -> set[str]:
    found: set[str] = set()
    for stmt in node.body:
        if not isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)) or stmt.name != "__init__":
            continue
        for sub in ast.walk(stmt):
            targets: list[ast.expr] = []
            if isinstance(sub, ast.Assign):
                targets = list(sub.targets)
            elif isinstance(sub, ast.AnnAssign):
                targets = [sub.target]
            for target in targets:
                if (
                    isinstance(target, ast.Attribute)
                    and isinstance(target.value, ast.Name)
                    and target.value.id == "self"
                ):
                    found.add(target.attr)
    return found


def _all_methods(name: str, classes: dict[str, ast.ClassDef], seen: set[str] | None = None) -> set[str]:
    seen = set() if seen is None else seen
    node = classes.get(name)
    if node is None or name in seen:
        return set()
    seen.add(name)
    names = _methods(node)
    for base in node.bases:
        if isinstance(base, ast.Name):
            names |= _all_methods(base.id, classes, seen)
    return names


def _audit_file(
    filename: str,
    tree: ast.AST,
    source: str,
    classes: dict[str, ast.ClassDef],
    functions: set[str],
) -> tuple[str, list[str], list[str]]:
    notes: list[str] = []
    problems: list[str] = []
    positions: list[tuple[int, int]] = []
    for node in tree.body:
        if not isinstance(node, ast.ClassDef):
            continue
        methods = _all_methods(node.name, classes)
        attributes = _init_attributes(node)
        for stmt in node.body:
            if not isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for sub in ast.walk(stmt):
                if not isinstance(sub, ast.Call) or not isinstance(sub.func, ast.Attribute):
                    continue
                owner = sub.func.value
                if not isinstance(owner, ast.Name) or owner.id != "self":
                    continue
                called = sub.func.attr
                if called in methods or called in attributes:
                    continue
                if called.startswith("__") and called.endswith("__"):
                    continue
                where = f"{filename}:{sub.lineno} {node.name}.{stmt.name}"
                if called in functions:
                    positions.append((sub.lineno, sub.func.col_offset))
                    notes.append(
                        f"{where}: called module function {called} as self.{called}(); removed the self. prefix"
                    )
                else:
                    problems.append(
                        f"{where} calls self.{called}(), which is not defined on {node.name} or its bases"
                    )
    return _strip_self_prefixes(source, positions), notes, problems


def _strip_self_prefixes(source: str, positions: list[tuple[int, int]]) -> str:
    if not positions:
        return source
    lines = source.splitlines(keepends=True)
    for lineno, col in sorted(set(positions), reverse=True):
        index = lineno - 1
        if index < 0 or index >= len(lines):
            continue
        line = lines[index]
        if line[col : col + 5] != "self.":
            continue
        lines[index] = line[:col] + line[col + 5 :]
    return "".join(lines)
