"""MCP stdio: framing, the build tool, and redacted tool errors."""

import io
import json

from trimtoken.errors import TrimTokenError
from trimtoken.mcp_server import TOOL, handle, read_message, write_message


def test_initialize_and_tools_list():
    init = handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}})
    assert init["result"]["protocolVersion"] == "2025-03-26"
    assert init["result"]["serverInfo"]["name"] == "trimtoken"
    listed = handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    assert listed["result"]["tools"][0]["name"] == "build"
    assert TOOL["inputSchema"]["required"] == ["brief", "model"]
    assert handle({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None


def test_tool_call_uses_the_runner_and_redacts(monkeypatch):
    monkeypatch.setenv("HF_TOKEN", "hf_toolsecret")

    def runner(arguments):
        assert arguments["brief"] == "notes"
        assert arguments["model"] == "haiku"
        return "done hf_toolsecret"

    reply = handle(
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "build", "arguments": {"brief": "notes", "model": "haiku"}}},
        runner=runner,
    )
    text = reply["result"]["content"][0]["text"]
    assert reply["result"]["isError"] is False
    assert "hf_toolsecret" not in text
    assert "done [redacted]" in text


def test_tool_error_is_flagged():
    def runner(_arguments):
        raise TrimTokenError("Set ANTHROPIC_API_KEY in the environment.")

    reply = handle(
        {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "build", "arguments": {"brief": "x", "model": "haiku"}}},
        runner=runner,
    )
    assert reply["result"]["isError"] is True


def test_content_length_framing_round_trip():
    buffer = io.BytesIO()
    write_message(buffer, {"jsonrpc": "2.0", "id": 1, "method": "ping"})
    buffer.seek(0)
    assert read_message(buffer)["method"] == "ping"
    line = io.BytesIO(b'{"jsonrpc":"2.0","id":2,"method":"ping"}\n')
    assert read_message(line)["id"] == 2
    ping = handle({"jsonrpc": "2.0", "id": 9, "method": "ping"})
    assert ping["result"] == {}
    unknown = handle({"jsonrpc": "2.0", "id": 8, "method": "nope"})
    assert unknown["error"]["code"] == -32601
    assert json.loads(json.dumps(ping))["id"] == 9
