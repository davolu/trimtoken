"""Prompt format and shape checks for the Python local model.

One function or method per call. The chat messages are the training format:
a fixed system prompt, then ``Unit spec:`` plus the JSON unit spec.
"""

from __future__ import annotations

import ast
import json
import sys

SYSTEM = (
    "You write exactly one Python function or class: the unit described in the spec. "
    "Use the exact name and signature given. The module imports, module names and sibling units "
    "listed in the spec already exist in the same file, so call them as needed but do not repeat them. "
    "Output only the code of that one unit, no explanations."
)

STDLIB = set(sys.stdlib_module_names) | {"__future__"}


def messages(spec: dict) -> list[dict]:
    return [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": "Unit spec:\n" + json.dumps(spec, indent=1, ensure_ascii=False)},
    ]


def extract_code(text: str) -> str:
    import re

    match = re.search(r"```(?:python|py)?\n(.*?)(```|$)", text, re.S)
    return (match.group(1) if match else text).rstrip() + "\n"


def unit_name(unit: dict) -> str:
    if unit.get("kind") == "class":
        return unit["name"]
    return unit["sig"].replace("async ", "", 1).split("(")[0]


def arg_names(function: ast.AST) -> list[str]:
    args = function.args  # type: ignore[attr-defined]
    names = [item.arg for item in args.posonlyargs + args.args]
    if args.vararg:
        names.append("*" + args.vararg.arg)
    names.extend(item.arg for item in args.kwonlyargs)
    if args.kwarg:
        names.append("**" + args.kwarg.arg)
    return names


def _sig_names(sig: str) -> list[str] | None:
    try:
        parsed = ast.parse("def " + sig.replace("async ", "", 1) + ": pass")
    except SyntaxError:
        return None
    return arg_names(parsed.body[0])


def check_unit(spec: dict, code: str) -> dict:
    """Whether ``code`` parses as the requested unit and uses only allowed imports."""
    unit = spec["unit"]
    name = unit_name(unit)
    function_types = (ast.FunctionDef, ast.AsyncFunctionDef)
    result = {
        "parse": False,
        "name_ok": False,
        "sig_match": False,
        "imports_ok": False,
        "all_ok": False,
        "lines": len(code.splitlines()),
    }
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        result["error"] = str(exc)
        return result
    result["parse"] = True
    matches = [node for node in tree.body if isinstance(node, function_types + (ast.ClassDef,)) and node.name == name]
    result["name_ok"] = bool(matches)
    if matches:
        node = matches[0]
        if unit.get("kind") == "class":
            methods = [item for item in node.body if isinstance(item, function_types)] if isinstance(node, ast.ClassDef) else []
            missing = []
            for method in unit.get("methods", []):
                method_name = method["sig"].replace("async ", "", 1).split("(")[0]
                wanted = _sig_names(method["sig"])
                found = any(
                    item.name == method_name and (wanted is None or arg_names(item) == wanted) for item in methods
                )
                if not found:
                    missing.append(method_name)
            result["sig_match"] = isinstance(node, ast.ClassDef) and not missing
            result["missing"] = missing
        else:
            wanted = _sig_names(unit["sig"])
            result["sig_match"] = isinstance(node, function_types) and (wanted is None or arg_names(node) == wanted)
    allowed = set(STDLIB)
    for imp in spec.get("module_imports", []):
        try:
            imported = ast.parse(imp)
        except SyntaxError:
            continue
        for node in ast.walk(imported):
            if isinstance(node, ast.Import):
                allowed |= {alias.name.split(".")[0] for alias in node.names}
            elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
                allowed.add(node.module.split(".")[0])
    bad = [
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.Import)
        for alias in node.names
        if alias.name.split(".")[0] not in allowed
    ]
    bad += [
        node.module
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module and not node.level and node.module.split(".")[0] not in allowed
    ]
    result["bad_imports"] = bad
    result["imports_ok"] = not bad
    result["all_ok"] = all(result[key] for key in ("parse", "name_ok", "sig_match", "imports_ok"))
    return result


def only_unit(code: str, name: str) -> str:
    """Drop stray imports and extra defs, keeping the requested unit."""
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return code
    lines = code.splitlines()
    for node in tree.body:
        if getattr(node, "name", None) == name:
            first = min([node.lineno] + [item.lineno for item in getattr(node, "decorator_list", [])])
            return "\n".join(lines[first - 1 : node.end_lineno]) + "\n"
    return code
