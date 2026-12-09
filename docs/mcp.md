# MCP server

`trimtoken mcp` speaks the Model Context Protocol on standard input and output. A coding agent that can launch a local stdio server can call the `build` tool or the `new_from_sentence` tool.

The process reads `ANTHROPIC_API_KEY` from its environment. The default local model repo is public. `HF_TOKEN` (or `HUGGING_FACE_HUB_TOKEN`) is optional and only needed for a private or gated model repo. TrimToken does not print those values.

## Tools

`build`

| Argument | Required | Meaning |
|---|---|---|
| `brief` | yes | Project brief in Markdown |
| `model` | yes | Claude model id or alias (`haiku`, `sonnet`, `opus`, `fable`, or a full id that is in the price table) |
| `language` | no | Language backend. `python` is the implemented backend |
| `tests` | no | List of `{path, source}`. When present, failures drive the spec fix loop |
| `out` | no | Directory to write the project into |
| `cap` | no | Spend cap in USD |
| `max_fix_rounds` | no | Spec fix rounds before the last-resort rewrite. Default 2 |

The tool result is the savings meter, then the generated files. The Claude-alone figure in the meter is an estimate. The method line says how it was computed.

`new_from_sentence`

| Argument | Required | Meaning |
|---|---|---|
| `request` | yes | One sentence, such as "build me a bike shop backend" |
| `out` | yes | Directory for `brief.md`, `tests/` and the project |
| `model` | no | Claude model id or alias. Default `sonnet` |
| `cap` | no | Spend cap in USD, expansion call included |
| `max_fix_rounds` | no | Spec fix rounds before the last-resort rewrite. Default 2 |

One Claude call expands the sentence into a full brief, test data per entity and a pytest file for the extra rules. TrimToken writes the standard per-entity tests from the test data with a template. Everything is saved under `out`, and the normal build then runs against those tests. There is no confirmation step, so both the expansion call and the build are billed. If the request is outside the templates (layered, CQRS or hexagonal in-memory Python backends), the result says so and nothing is built. The meter counts the expansion call, and its Claude-alone estimate starts from the one sentence.

## Client configuration

Any MCP client that launches a local process and speaks JSON-RPC over stdio can use the same command. The settings entry has three fields:

- `command`: `trimtoken` (or the full path to the executable in your virtual environment)
- `args`: `["mcp"]`
- `env`: the variables the server needs

```json
{
  "mcpServers": {
    "trimtoken": {
      "command": "trimtoken",
      "args": ["mcp"],
      "env": {
        "ANTHROPIC_API_KEY": "set-this-in-the-client-config",
        "HF_TOKEN": "optional; only for a private or gated model repo"
      }
    }
  }
}
```

Put that object where your client keeps local stdio servers:

- An editor that stores MCP servers in a user or project JSON file uses the `mcpServers` object above (some editors call the key `servers` and use the same `command`, `args`, and `env` fields).
- A desktop chat app that supports local MCP servers uses the same three fields in its developer or connector settings.
- A client that asks for a command line uses `trimtoken mcp` and passes the environment separately.

After the client connects, its tool list includes `build`. Pass the brief as text. Pass tests when you want the fix loop to run.

The server accepts both Content-Length framing and a single JSON object per line.
