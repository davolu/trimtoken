"""Stdio MCP server. Exposes ``build`` and ``new_from_sentence``.

Messages use Content-Length framing. A single JSON line is also accepted.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from trimtoken import __version__
from trimtoken.errors import TrimTokenError
from trimtoken.redact import redact
from trimtoken.service import perform_build

PROTOCOL = "2024-11-05"

TOOL = {
    "name": "build",
    "description": (
        "Build a Python backend from a project brief. Claude writes a short YAML spec, "
        "templates compile the full project, and a small local model writes the logic lines. "
        "When tests are included, failures are fed back into the spec for up to two rounds, "
        "then Claude may rewrite the one failing unit. Returns the files and the measured Claude spend."
    ),
    "inputSchema": {
        "type": "object",
        "properties": {
            "brief": {"type": "string", "description": "Project brief in Markdown."},
            "model": {
                "type": "string",
                "description": "Claude model id or alias, for example sonnet or claude-sonnet-5-5.",
            },
            "language": {
                "type": "string",
                "description": "Language backend id. python is the implemented backend.",
                "default": "python",
            },
            "tests": {
                "type": "array",
                "description": "Optional tests. Each item has path and source. Failures drive the fix loop.",
                "items": {
                    "type": "object",
                    "properties": {
                        "path": {"type": "string"},
                        "source": {"type": "string"},
                    },
                    "required": ["path", "source"],
                },
            },
            "out": {"type": "string", "description": "Optional directory to write the project into."},
            "cap": {"type": "number", "description": "Optional spend cap in USD."},
            "max_fix_rounds": {"type": "integer", "description": "Spec fix rounds before the last-resort rewrite. Default 2."},
        },
        "required": ["brief", "model"],
    },
}


NEW_TOOL = {
    "name": "new_from_sentence",
    "description": (
        "Build a Python backend from a one-sentence request, such as 'build me a bike shop backend'. "
        "One Claude call expands the sentence into a full brief and a starter pytest suite; both are written to out "
        "(brief.md and tests/), then the normal TrimToken build runs against those tests. There is no confirmation "
        "step, so the expansion call and the build are both billed. If the request is outside what the templates "
        "support (layered, CQRS or hexagonal in-memory Python backends), the reply says so and nothing is built. "
        "The savings meter includes the expansion call, and its Claude-alone estimate starts from the one sentence."
    ),
    "inputSchema": {
        "type": "object",
        "properties": {
            "request": {"type": "string", "description": "One-sentence description of the backend."},
            "model": {"type": "string", "description": "Claude model id or alias. Default sonnet.", "default": "sonnet"},
            "out": {"type": "string", "description": "Directory for brief.md, tests/ and the project."},
            "cap": {"type": "number", "description": "Optional spend cap in USD, expansion call included."},
            "max_fix_rounds": {"type": "integer", "description": "Spec fix rounds before the last-resort rewrite. Default 2."},
        },
        "required": ["request", "out"],
    },
}


def handle(message: dict, runner=None, new_runner=None) -> dict | None:
    """Answer one JSON-RPC message. Notifications return None."""
    method = message.get("method")
    if isinstance(method, str) and method.startswith("notifications/"):
        return None
    msg_id = message.get("id")
    if method == "initialize":
        client_version = (message.get("params") or {}).get("protocolVersion") or PROTOCOL
        version = client_version if str(client_version).startswith(("2024-", "2025-")) else PROTOCOL
        return _ok(msg_id, {
            "protocolVersion": version,
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "trimtoken", "version": __version__},
        })
    if method == "ping":
        return _ok(msg_id, {})
    if method == "tools/list":
        return _ok(msg_id, {"tools": [TOOL, NEW_TOOL]})
    if method == "tools/call":
        params = message.get("params") or {}
        name = params.get("name")
        if name not in ("build", "new_from_sentence"):
            return _fail(msg_id, -32602, "Unknown tool. TrimToken exposes build and new_from_sentence.")
        arguments = params.get("arguments") or {}
        try:
            if name == "new_from_sentence":
                text = (new_runner or default_new_runner)(arguments)
            else:
                text = (runner or default_runner)(arguments)
        except TrimTokenError as exc:
            return _ok(msg_id, {"content": [{"type": "text", "text": redact(str(exc))}], "isError": True})
        except Exception as exc:
            return _ok(
                msg_id,
                {"content": [{"type": "text", "text": redact(f"{type(exc).__name__}: {exc}")}], "isError": True},
            )
        return _ok(msg_id, {"content": [{"type": "text", "text": redact(text)}], "isError": False})
    return _fail(msg_id, -32601, "Method not found")


def default_runner(arguments: dict) -> str:
    brief = arguments.get("brief")
    model = arguments.get("model")
    if not isinstance(brief, str) or not brief.strip():
        raise TrimTokenError("build needs a brief string.")
    if not isinstance(model, str) or not model.strip():
        raise TrimTokenError("build needs a model string.")
    tests = None
    if arguments.get("tests"):
        tests = {}
        for item in arguments["tests"]:
            tests[str(item["path"])] = str(item["source"])
    result, _estimate, meter = perform_build(
        brief=brief,
        model=model,
        language=str(arguments.get("language") or "python"),
        tests=tests,
        out=arguments.get("out"),
        cap=arguments.get("cap"),
        max_fix_rounds=arguments.get("max_fix_rounds"),
    )
    listing = []
    if result.files:
        for name in sorted(result.files):
            listing.append(f"### FILE: {name}\n```python\n{result.files[name]}```")
    body = meter
    if result.error:
        body += "\n\n" + result.error
    if listing:
        body += "\n\n" + "\n\n".join(listing)
    if arguments.get("out"):
        body += f"\n\nWrote the project to {arguments['out']}."
    return body


def default_new_runner(arguments: dict) -> str:
    import io

    from trimtoken.newcmd import run_new

    request = arguments.get("request")
    out = arguments.get("out")
    if not isinstance(request, str) or not request.strip():
        raise TrimTokenError("new_from_sentence needs a request string.")
    if not isinstance(out, str) or not out.strip():
        raise TrimTokenError("new_from_sentence needs an out directory.")
    shown = io.StringIO()
    outcome = run_new(
        request,
        model=str(arguments.get("model") or "sonnet"),
        out=out,
        yes=True,
        cap=arguments.get("cap"),
        max_fix_rounds=arguments.get("max_fix_rounds"),
        stdout=shown,
    )
    parts = [shown.getvalue().rstrip()]
    result = outcome.result
    if result is not None:
        parts.extend(redact(line) for line in result.log)
        parts.append(outcome.meter)
        if result.files:
            parts.append("\n\n".join(f"### FILE: {name}\n```python\n{result.files[name]}```" for name in sorted(result.files)))
    parts.extend(redact(message) for message in outcome.messages)
    return "\n\n".join(part for part in parts if part)


def read_message(stream):
    """Read one MCP message from a binary stream."""
    line = stream.readline()
    if not line:
        return None
    if line.lstrip().startswith(b"{"):
        return json.loads(line.decode())
    headers = []
    while line and line not in (b"\r\n", b"\n"):
        headers.append(line)
        line = stream.readline()
    length = None
    for item in headers:
        if item.lower().startswith(b"content-length:"):
            length = int(item.split(b":", 1)[1].strip())
    if length is None:
        raise TrimTokenError("MCP message is missing Content-Length.")
    body = stream.read(length)
    if len(body) < length:
        return None
    return json.loads(body.decode())


def write_message(stream, payload: dict | None) -> None:
    if payload is None:
        return
    data = json.dumps(payload).encode()
    stream.write(f"Content-Length: {len(data)}\r\n\r\n".encode() + data)
    stream.flush()


def serve(stdin=None, stdout=None, runner=None) -> None:
    """Serve until stdin closes."""
    incoming = stdin if stdin is not None else sys.stdin.buffer
    outgoing = stdout if stdout is not None else sys.stdout.buffer
    while True:
        message = read_message(incoming)
        if message is None:
            return
        write_message(outgoing, handle(message, runner=runner))


def _ok(msg_id, result) -> dict:
    return {"jsonrpc": "2.0", "id": msg_id, "result": result}


def _fail(msg_id, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": code, "message": message}}
