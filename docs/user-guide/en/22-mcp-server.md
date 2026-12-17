<!-- lang-nav -->
> **Language:** English | [简体中文](../zh/22-mcp-server.md)

# 22. MCP server (stdio)

OpenProof can be driven by an AI client (WorkBuddy, Claude Desktop, Cursor, or
any MCP-compatible host) through a standard **Model Context Protocol** server
over stdio. It is pure Python standard library — no MCP SDK and no new
dependency (`pyproject.toml` keeps `dependencies = []`). The server reuses the
exact same module-level functions as the CLI, so a tool result is byte-for-byte
the same redacted document the CLI would produce.

## 22.1 Start it

```bash
python -m openproof.mcp_server
```

The process speaks **newline-delimited JSON-RPC 2.0**: one JSON object per line
on stdin, one JSON object per line on stdout. Only protocol frames go to stdout;
all diagnostics go to stderr. Frames are serialized with `ensure_ascii=True`,
so stdout is plain ASCII and cannot fail on a cp1252 console — the MCP entry
point never calls the CLI's `_ensure_utf8_output()`, which reconfigures stdout
and would otherwise be a boundary between the two paths.

There is no network listen socket, no upload and no telemetry. The only disk
write is the explicit `openproof_history_record` tool, which appends to a local
JSONL history file in a directory you supply.

## 22.2 Wire methods

| Method | Direction | Response |
|---|---|---|
| `initialize` | request | `protocolVersion`, `capabilities`, `serverInfo`, `instructions` |
| `notifications/initialized` | notification | none (by JSON-RPC rule) |
| `ping` | request | `{}` |
| `tools/list` | request | the six tool descriptors below |
| `tools/call` | request | MCP tool result (`content`, `structuredContent`, `isError`) |

`protocolVersion` is a single constant (`mcp_protocol.MCP_PROTOCOL_VERSION`,
currently `2024-11-05`) so an upgrade is a one-line change. Capabilities and
serverInfo are declared truthfully: `{"tools": {"listChanged": false}}` and the
real OpenProof version. No sampling, prompt or resource capability is claimed.

A JSON-RPC batch (an array of frames) is accepted; notifications inside the
batch are omitted from the reply array. A malformed line returns an error frame
with `id: null` and **does not end the session**. Requests may be pipelined —
many frames written before any response is read — and each reply echoes its
request id.

A minimal handshake:

```jsonc
// stdin
{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}
{"jsonrpc":"2.0","method":"notifications/initialized"}
{"jsonrpc":"2.0","id":2,"method":"tools/list"}
{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{
  "name":"openproof_scan","arguments":{"path":"/abs/or/relative/project"}}}
```

## 22.3 Tool catalogue

Every tool has a stable `name`, a `description` and a JSON Schema
`inputSchema` (`additionalProperties: false` — unknown arguments are refused).
Every `tools/call` result has this stable shape:

```jsonc
{
  "schema": "openproof.mcp.tool-result/1",
  "tool": "openproof_scan",
  "content": [{"type": "text", "text": "<pretty JSON of the document>"}],
  "structuredContent": { /* the parsed document */ },
  "isError": false
}
```

On failure `isError` is `true`, `structuredContent.error_type` is one stable
string, and no fake PASS is ever produced:

| `error_type` | Meaning |
|---|---|
| `invalid-arguments` | arguments failed the inputSchema (including unknown keys) |
| `invalid-path` | path is missing or is not a directory |
| `unknown-tool` | no tool with that name |
| `scan-failed` | an internal scan error (message type is named, no traceback) |
| `batch-failed` | batch arguments invalid |
| `history-failed` | local history read/write error |

### `openproof_scan`

Scan one local project directory with all checks; returns the redacted scan
document plus the gate decision.

- `path` (string, required): local project directory.
- `base` (string, optional): git ref to diff against.
- `fail_on` (enum `none|low|medium|high|critical`, default `critical`).
- `use_baseline` (boolean, default `true`).

Structured output: the normal scan document (`schema_version: "1.0"`) with an
added `gate` block (`code`, `label`, `threshold`, `reason`,
`blocking_findings`). `project_path` is always `<redacted-project-path>`.

### `openproof_explain`

Scan one directory and return the explainability document — rule source,
severity basis, redacted evidence and suppression path, derived from this
scan's real findings only. Same arguments as `openproof_scan` except `base`.
Output `schema: "openproof.explain/1.0"`.

### `openproof_sarif`

Scan one directory and return a SARIF 2.1.0 document. Paths are redacted and
no report file is written. Same arguments as `openproof_explain`. The document
contains exactly `$schema`, `version` and `runs` — identical in shape to the
CLI's SARIF output.

### `openproof_batch`

Scan multiple directories concurrently and return a deterministic summary.

- `paths` (array of strings, required, at least one).
- `workers` (integer 1–8, default 4).
- `fail_on` (enum, default `critical`).
- `use_baseline` (boolean, default `true`).

Output `schema: "openproof.batch/1.0"`. A target that cannot be scanned becomes
a recorded error outcome — it is never silently reported as clean.

### `openproof_history_record`

Append records from an existing OpenProof scan / batch / explain JSON document
to a **local** history directory. This is the only tool that writes to disk.

- `inputs` (array of strings, required): paths to local JSON documents.
- `history_dir` (string, optional): target directory.
- `fail_on` (enum, default `critical`).

Records contain only timestamps, redacted target ids/fingerprints, rule and
severity counts and the gate decision — no absolute paths, no raw finding text.
Nothing is uploaded.

### `openproof_history_aggregate`

Read a local history directory and return a deterministic trends document
(`schema: "openproof.trends/1.0"`). Read-only.

- `history_dir` (string, required).
- `top_n` (integer 1–100, default 10).

## 22.4 Privacy and side effects

* Redaction reuses `redact_result_secrets` + `redact_result` (and the batch /
  history layers' own redaction). No absolute path, no full secret literal.
* `include_path` is deliberately **not** an argument on any tool; it is refused
  as an unknown argument. A client cannot ask the MCP layer to reveal paths.
* No GitHub API call, no cloud upload, no binary write, no `.git/hooks` change.
* Scan tools are read-only. Only `openproof_history_record` writes, and only a
  local JSONL file you choose.

## 22.5 Client configuration snippets

Add one of these blocks to your client. Replace `<ABSOLUTE-PATH-TO-REPO>` with
the local checkout path. Nothing is written to your home directory by
OpenProof — you add the snippet yourself.

**WorkBuddy / generic `mcpServers` (stdio):**

```json
{
  "mcpServers": {
    "openproof": {
      "command": "python",
      "args": ["-m", "openproof.mcp_server"],
      "cwd": "<ABSOLUTE-PATH-TO-REPO>"
    }
  }
}
```

**Claude Desktop** (`claude_desktop_config.json`, same shape):

```json
{
  "mcpServers": {
    "openproof": {
      "command": "python",
      "args": ["-m", "openproof.mcp_server"],
      "cwd": "<ABSOLUTE-PATH-TO-REPO>"
    }
  }
}
```

**Cursor** (`.cursor/mcp.json` in your project, same shape):

```json
{
  "mcpServers": {
    "openproof": {
      "command": "python",
      "args": ["-m", "openproof.mcp_server"],
      "cwd": "<ABSOLUTE-PATH-TO-REPO>"
    }
  }
}
```

If `python` is not on the client's PATH, use the absolute interpreter path.
The server inherits the client's working directory for relative `path`
arguments; passing an absolute `path` is also accepted and is redacted in all
output.

## 22.6 Relationship to the connector centre

OpenProof already ships `openproof connector invite`, whose stdio command
points at `python -m openproof.runtime.mcpserver`. That is a different server:
it drives the protected workflow/planner path and exposes task tools. This
guide's `python -m openproof.mcp_server` is a **direct capability layer** — it
calls scan/explain/batch/history/SARIF functions directly. Both are standard
MCP servers and share the same wire version; configure whichever fits your use
case. This layer touches no protected kernel file.
