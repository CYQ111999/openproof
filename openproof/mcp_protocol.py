"""OpenProof capability MCP layer -- JSON-RPC 2.0, standard library only.

This module turns OpenProof's existing, already-audited capability functions
into Model Context Protocol tools.  It is deliberately *not* the workflow based
server in :mod:`openproof.runtime.mcpserver`; that server drives planner/goalrun
and lives in the protected kernel.  This layer instead calls the module level
functions directly (``run_scan``, ``build_explain_document``, ``run_batch``,
``append_records``, ``aggregate_history``, ``build_sarif``) so an AI client gets
the exact same, redacted output the CLI produces -- without spawning a CLI
subprocess and without touching stdout with progress text.

Design invariants
-----------------
* No third-party SDK.  Only ``json``, ``pathlib``, ``typing`` and OpenProof's
  own modules are imported, so ``pyproject.toml`` keeps ``dependencies = []``.
* No network, no upload, no GitHub API, no hook rewrite.  The only write is the
  explicit ``openproof_history_record`` tool, and even that writes local JSONL
  only to a caller supplied (or project local) history directory.
* Privacy reuses the CLI chain verbatim: ``redact_result_secrets`` followed by
  ``redact_result`` for scan/explain/SARIF; batch and history layers redact
  themselves.  ``include_path`` is intentionally NOT exposed by any tool.
* ``dispatch`` is a pure function of ``(frame, root)`` -- no printing.  The
  stdio entry point (:mod:`openproof.mcp_server`) owns all I/O, which is what
  keeps the protocol channel clean even though the CLI reconfigures stdout in
  :func:`openproof.cli._ensure_utf8_output`.

Only the documented MCP wire frames are spoken: ``initialize``,
``notifications/initialized``, ``ping``, ``tools/list`` and ``tools/call``.  Tool
annotations are treated as untrusted input and are validated before use.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Tuple

from . import __version__
from .batch import (
    BatchUsageError,
    build_batch_document,
    load_targets,
    normalize_workers,
    run_batch,
)
from .exit_codes import DEFAULT_FAIL_ON, FAIL_ON_LEVELS, evaluate
from .explain import build_explain_document
from .history import (
    HistoryError,
    aggregate_history,
    append_records,
    default_history_dir,
    load_document,
    records_from_document,
)
from .models import ScanResult
from .privacy import redact_result, sanitize_text
from .report_generator import redact_result_secrets
from .sarif import build_sarif
from .scanner import run_scan

# ---------------------------------------------------------------------------
# Wire constants -- keep protocolVersion in one place so an upgrade is a
# one-line change.  The value mirrors the version OpenProof's MCP client and
# connector already speak (see runtime.adapter.MCP_PROTOCOL_VERSION).
# ---------------------------------------------------------------------------

MCP_PROTOCOL_VERSION = "2024-11-05"
SERVER_NAME = "openproof-capabilities"
JSONRPC_VERSION = "2.0"
TOOL_RESULT_SCHEMA = "openproof.mcp.tool-result/1"

_JSONRPC_INVALID_REQUEST = -32600
_JSONRPC_METHOD_NOT_FOUND = -32601
_JSONRPC_INVALID_PARAMS = -32602
_JSONRPC_INTERNAL = -32603

# Tool error kinds are stable strings; clients switch on ``error_type`` instead
# of parsing human text.  They are never a fabricated PASS.
ERR_INVALID_ARGUMENTS = "invalid-arguments"
ERR_INVALID_PATH = "invalid-path"
ERR_UNKNOWN_TOOL = "unknown-tool"
ERR_SCAN_FAILED = "scan-failed"
ERR_BATCH_FAILED = "batch-failed"
ERR_HISTORY_FAILED = "history-failed"

FAIL_ON_SCHEMA = {"type": "string", "enum": list(FAIL_ON_LEVELS)}

# ---------------------------------------------------------------------------
# Tool catalogue -- stable names and JSON Schemas.  ``inputSchema`` uses the
# JSON-Schema subset MCP clients understand (type/enum/items/required and
# additionalProperties:false).  Descriptions state that output is redacted.
# ---------------------------------------------------------------------------


def tool_definitions() -> List[Dict[str, Any]]:
    """Return the public tool list.  Order is stable and deterministic."""
    return [
        {
            "name": "openproof_scan",
            "description": (
                "Scan one local project directory with all OpenProof checks. "
                "Returns a redacted scan document plus the gate decision. "
                "Nothing is uploaded and no absolute path or secret literal "
                "is emitted."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "minLength": 1,
                             "description": "Local project directory to scan."},
                    "base": {"type": "string",
                             "description": "Optional git ref to diff against."},
                    "fail_on": FAIL_ON_SCHEMA,
                    "use_baseline": {"type": "boolean"},
                },
                "required": ["path"],
                "additionalProperties": False,
            },
        },
        {
            "name": "openproof_explain",
            "description": (
                "Scan one local directory and explain every finding: rule "
                "source, severity basis, redacted evidence and suppression "
                "path. Built from this scan's real findings only."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "minLength": 1},
                    "fail_on": FAIL_ON_SCHEMA,
                    "use_baseline": {"type": "boolean"},
                },
                "required": ["path"],
                "additionalProperties": False,
            },
        },
        {
            "name": "openproof_sarif",
            "description": (
                "Scan one local directory and return a SARIF 2.1.0 document. "
                "Paths are redacted; no report file is written."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "minLength": 1},
                    "fail_on": FAIL_ON_SCHEMA,
                    "use_baseline": {"type": "boolean"},
                },
                "required": ["path"],
                "additionalProperties": False,
            },
        },
        {
            "name": "openproof_batch",
            "description": (
                "Scan multiple local project directories concurrently and "
                "return a deterministic, de-duplicated summary. Failed targets "
                "become recorded outcomes, never a fake PASS."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "paths": {"type": "array", "items": {"type": "string"},
                              "minItems": 1,
                              "description": "Local project directories."},
                    "workers": {"type": "integer", "minimum": 1, "maximum": 8},
                    "fail_on": FAIL_ON_SCHEMA,
                    "use_baseline": {"type": "boolean"},
                },
                "required": ["paths"],
                "additionalProperties": False,
            },
        },
        {
            "name": "openproof_history_record",
            "description": (
                "Append records from an existing OpenProof scan/batch/explain "
                "JSON document to a LOCAL history directory. This is the only "
                "tool that writes to disk; nothing is uploaded."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "inputs": {"type": "array", "items": {"type": "string"},
                               "minItems": 1,
                               "description": "Paths to local JSON documents."},
                    "history_dir": {"type": "string", "minLength": 1},
                    "fail_on": FAIL_ON_SCHEMA,
                },
                "required": ["inputs"],
                "additionalProperties": False,
            },
        },
        {
            "name": "openproof_history_aggregate",
            "description": (
                "Aggregate a LOCAL history directory into a deterministic "
                "trends document. Reads only; never calls the network."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "history_dir": {"type": "string", "minLength": 1},
                    "top_n": {"type": "integer", "minimum": 1, "maximum": 100},
                },
                "required": ["history_dir"],
                "additionalProperties": False,
            },
        },
    ]


_TOOL_SCHEMAS = {tool["name"]: tool["inputSchema"] for tool in tool_definitions()}


# ---------------------------------------------------------------------------
# Input validation -- JSON-Schema subset, stdlib only, no import from the
# protected kernel.  Unknown keys are refused unless explicitly allowed.
# ---------------------------------------------------------------------------


class ToolInputError(ValueError):
    """Raised when a tool's arguments do not match its inputSchema."""


def validate_arguments(schema: Mapping[str, Any], arguments: Mapping[str, Any]) -> Dict[str, Any]:
    """Validate and return a copy of ``arguments`` against ``schema``."""
    if not isinstance(schema, Mapping) or schema.get("type", "object") != "object":
        raise ToolInputError("tool inputSchema must be an object")
    properties = schema.get("properties") or {}
    if not isinstance(properties, Mapping):
        raise ToolInputError("tool inputSchema.properties must be an object")
    required = schema.get("required") or []
    if not isinstance(required, (list, tuple)):
        raise ToolInputError("tool inputSchema.required must be a list")
    missing = [str(name) for name in required if name not in arguments]
    if missing:
        raise ToolInputError("missing required argument(s): " + ", ".join(missing))

    def check(name: str, value: Any, spec: Mapping[str, Any]) -> None:
        expected = spec.get("type")
        kinds = {
            "string": str, "integer": int, "number": (int, float),
            "boolean": bool, "object": dict, "array": list, "null": type(None),
        }
        if expected in kinds:
            ok = isinstance(value, kinds[expected])
            if expected in ("integer", "number") and isinstance(value, bool):
                ok = False
            if not ok:
                raise ToolInputError(f"argument {name!r} must be {expected}")
        if "enum" in spec and value not in spec["enum"]:
            raise ToolInputError(f"argument {name!r} is not an allowed value")
        if isinstance(value, str):
            if "minLength" in spec and len(value) < int(spec["minLength"]):
                raise ToolInputError(f"argument {name!r} is too short")
            if "maxLength" in spec and len(value) > int(spec["maxLength"]):
                raise ToolInputError(f"argument {name!r} is too long")
        if isinstance(value, int) and not isinstance(value, bool):
            if "minimum" in spec and value < int(spec["minimum"]):
                raise ToolInputError(f"argument {name!r} is below the minimum")
            if "maximum" in spec and value > int(spec["maximum"]):
                raise ToolInputError(f"argument {name!r} is above the maximum")
        if isinstance(value, list):
            if "minItems" in spec and len(value) < int(spec["minItems"]):
                raise ToolInputError(f"argument {name!r} needs more items")
            item_spec = spec.get("items")
            if isinstance(item_spec, Mapping):
                for index, item in enumerate(value):
                    check(f"{name}[{index}]", item, item_spec)

    for name, value in arguments.items():
        if name not in properties:
            if schema.get("additionalProperties") is True:
                continue
            raise ToolInputError(f"argument {name!r} is not declared by the tool")
        check(str(name), value, properties[name])
    return dict(arguments)


def _resolve_dir(raw: Any) -> Path:
    """Resolve a caller supplied directory; errors never echo the raw path."""
    path = Path(str(raw)).expanduser()
    if not path.exists() or not path.is_dir():
        raise FileNotFoundError("path is not an existing directory")
    return path.resolve()


def _safe_text(value: Any, root: Any) -> str:
    """Sanitize any diagnostic text before it can leave through a tool result."""
    return sanitize_text(str(value), root) or ""


def _gate(decision: Any, root: Any) -> Dict[str, Any]:
    return {
        "code": decision.code,
        "label": decision.label(),
        "threshold": decision.threshold,
        "reason": _safe_text(decision.reason, root),
        "blocking_findings": decision.blocking_findings,
    }


# ---------------------------------------------------------------------------
# Tool implementations -- each returns (structured, text).  All privacy work
# happens here, before any serialization, exactly as in the CLI scan branch.
# ---------------------------------------------------------------------------


def _run_redacted_scan(arguments: Mapping[str, Any]) -> Tuple[ScanResult, Path, Any]:
    path = arguments.get("path")
    root = _resolve_dir(path)
    base = arguments.get("base")
    use_baseline = bool(arguments.get("use_baseline", True))
    fail_on = arguments.get("fail_on", DEFAULT_FAIL_ON)
    result = run_scan(str(root), base=base, use_baseline=use_baseline)
    # Reuse the exact CLI privacy chain before ANY output path.
    redact_result_secrets(result)
    redact_result(result, root)
    decision = evaluate(result, fail_on=fail_on)
    return result, root, decision


def _tool_scan(arguments: Mapping[str, Any]) -> Tuple[Dict[str, Any], str]:
    result, root, decision = _run_redacted_scan(arguments)
    document: Dict[str, Any] = result.to_dict()
    document["gate"] = _gate(decision, root)
    return document, json.dumps(document, indent=2, ensure_ascii=False)


def _tool_explain(arguments: Mapping[str, Any]) -> Tuple[Dict[str, Any], str]:
    result, root, decision = _run_redacted_scan(arguments)
    document = build_explain_document(result, decision, root=root)
    return document, json.dumps(document, indent=2, ensure_ascii=False)


def _tool_sarif(arguments: Mapping[str, Any]) -> Tuple[Dict[str, Any], str]:
    result, _root, _decision = _run_redacted_scan(arguments)
    # Keep the SARIF document byte-compatible with the CLI's SARIF output: the
    # gate is a transport concern (SARIF carries its own result levels) and is
    # not injected into the standardized schema.
    document = build_sarif(result, include_path=False)
    return document, json.dumps(document, indent=2, ensure_ascii=False)


def _tool_batch(arguments: Mapping[str, Any]) -> Tuple[Dict[str, Any], str]:
    paths = arguments.get("paths") or []
    refs = load_targets([str(p) for p in paths], None)
    workers = normalize_workers(arguments.get("workers", 4))
    fail_on = arguments.get("fail_on", DEFAULT_FAIL_ON)
    use_baseline = bool(arguments.get("use_baseline", True))
    outcomes = run_batch(refs, workers=workers, fail_on=fail_on,
                         use_baseline=use_baseline, timeout=300.0)
    document = build_batch_document(outcomes, fmt="json", workers=workers,
                                    fail_on=fail_on, use_baseline=use_baseline)
    return document, json.dumps(document, indent=2, ensure_ascii=False)


def _tool_history_record(arguments: Mapping[str, Any]) -> Tuple[Dict[str, Any], str]:
    inputs = arguments.get("inputs") or []
    fail_on = arguments.get("fail_on", DEFAULT_FAIL_ON)
    raw_dir = arguments.get("history_dir")
    directory = Path(str(raw_dir)).expanduser().resolve() if raw_dir else default_history_dir()
    records: List[Dict[str, Any]] = []
    for source in inputs:
        document = load_document(source)
        records.extend(records_from_document(
            document, str(source), fail_on=fail_on))
    target = append_records(records, history_dir=directory)
    shown = _safe_text(target.name, directory)
    document = {
        "schema": TOOL_RESULT_SCHEMA,
        "action": "history-record",
        "records_appended": len(records),
        "record_ids": [r.get("record_id", "") for r in records],
        "history_file": shown,
        "notes": ["Local history only: no upload, no network call."],
    }
    return document, json.dumps(document, indent=2, ensure_ascii=False)


def _tool_history_aggregate(arguments: Mapping[str, Any]) -> Tuple[Dict[str, Any], str]:
    raw_dir = arguments.get("history_dir")
    directory = Path(str(raw_dir)).expanduser().resolve() if raw_dir else default_history_dir()
    top_n = int(arguments.get("top_n", 10))
    document = aggregate_history(directory, top_n=top_n)
    return document, json.dumps(document, indent=2, ensure_ascii=False)


_TOOL_IMPLS = {
    "openproof_scan": _tool_scan,
    "openproof_explain": _tool_explain,
    "openproof_sarif": _tool_sarif,
    "openproof_batch": _tool_batch,
    "openproof_history_record": _tool_history_record,
    "openproof_history_aggregate": _tool_history_aggregate,
}


def invoke_tool(name: Any, arguments: Any) -> Dict[str, Any]:
    """Invoke one tool and return an MCP tool-result payload.

    Failures are successful JSON-RPC responses with ``isError=true`` and a
    stable ``error_type``; they are never reported as a passing scan.
    """
    if not isinstance(name, str) or name not in _TOOL_IMPLS:
        return _error_result(ERR_UNKNOWN_TOOL, "unknown tool")
    if not isinstance(arguments, Mapping):
        return _error_result(ERR_INVALID_ARGUMENTS, "tool arguments must be an object")
    impl = _TOOL_IMPLS[name]
    try:
        checked = validate_arguments(_TOOL_SCHEMAS[name], arguments)
        structured, text = impl(checked)
    except ToolInputError as exc:
        return _error_result(ERR_INVALID_ARGUMENTS, str(exc))
    except (FileNotFoundError, NotADirectoryError) as exc:
        return _error_result(ERR_INVALID_PATH, str(exc))
    except BatchUsageError as exc:
        return _error_result(ERR_BATCH_FAILED, str(exc))
    except HistoryError as exc:
        return _error_result(ERR_HISTORY_FAILED, str(exc))
    except Exception as exc:  # noqa: BLE001 - never leak a traceback to a client
        return _error_result(ERR_SCAN_FAILED,
                             f"{type(exc).__name__}: {exc}")
    return {
        "schema": TOOL_RESULT_SCHEMA,
        "tool": name,
        "content": [{"type": "text", "text": text}],
        "structuredContent": structured,
        "isError": False,
    }


def _error_result(error_type: str, message: str) -> Dict[str, Any]:
    safe = sanitize_text(message) or error_type
    return {
        "schema": TOOL_RESULT_SCHEMA,
        "content": [{"type": "text", "text": f"error [{error_type}]: {safe}"}],
        "structuredContent": {"error_type": error_type, "error": safe,
                              "isError": True},
        "isError": True,
    }


# ---------------------------------------------------------------------------
# JSON-RPC frame handling -- pure: no stdout/stderr writes.
# ---------------------------------------------------------------------------


def _error(request_id: Any, code: int, message: str) -> Dict[str, Any]:
    return {"jsonrpc": JSONRPC_VERSION, "id": request_id,
            "error": {"code": code, "message": sanitize_text(message) or "error"}}


def _result(request_id: Any, value: Dict[str, Any]) -> Dict[str, Any]:
    return {"jsonrpc": JSONRPC_VERSION, "id": request_id, "result": value}


def _handle_frame(frame: Any) -> Optional[Dict[str, Any]]:
    """Handle a single JSON-RPC frame.  Returns None for notifications."""
    if not isinstance(frame, dict) or frame.get("jsonrpc") != JSONRPC_VERSION:
        return _error(None, _JSONRPC_INVALID_REQUEST, "jsonrpc must be '2.0'")
    method = frame.get("method")
    request_id = frame.get("id")
    if not isinstance(method, str) or not method:
        return _error(request_id, _JSONRPC_INVALID_REQUEST, "method is required")
    params = frame.get("params") or {}
    if not isinstance(params, Mapping):
        return _error(request_id, _JSONRPC_INVALID_PARAMS,
                      "params must be an object")

    if method == "initialize":
        return _result(request_id, {
            "protocolVersion": MCP_PROTOCOL_VERSION,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": SERVER_NAME, "version": __version__},
            "instructions": (
                "Call tools/list to discover OpenProof's local verification "
                "tools, then tools/call with a local subject directory. "
                "All output is redacted; nothing is uploaded."
            ),
        })
    if method == "notifications/initialized":
        return None
    if method == "ping":
        return _result(request_id, {})
    if method == "tools/list":
        return _result(request_id, {"tools": tool_definitions()})
    if method == "tools/call":
        name = params.get("name")
        if not isinstance(name, str) or not name:
            return _error(request_id, _JSONRPC_INVALID_PARAMS,
                          "tools/call requires a tool name")
        outcome = invoke_tool(name, params.get("arguments") or {})
        return _result(request_id, outcome)
    return _error(request_id, _JSONRPC_METHOD_NOT_FOUND,
                  f"method not found: {method}")


def dispatch(frame: Any) -> Optional[Dict[str, Any]]:
    """Handle a JSON-RPC frame or a batch array of frames.

    A batch returns a list of responses; notifications inside a batch are
    omitted.  An empty batch is an invalid request.  This function never
    writes to stdout or stderr, which is what keeps the stdio entry point's
    protocol channel clean.
    """
    if isinstance(frame, list):
        if not frame:
            return _error(None, _JSONRPC_INVALID_REQUEST, "empty batch")
        responses = []
        for item in frame:
            response = _handle_frame(item)
            if response is not None:
                responses.append(response)
        return responses if responses else None
    return _handle_frame(frame)


def parse_frame(line: str) -> Tuple[Optional[Any], Optional[Dict[str, Any]]]:
    """Parse one stdin line into ``(frame, error)`` (exactly one is non-None)."""
    try:
        return json.loads(line), None
    except (ValueError, UnicodeError):
        return None, _error(None, _JSONRPC_INVALID_REQUEST,
                            "invalid JSON on stdin")



__all__ = [
    "MCP_PROTOCOL_VERSION", "SERVER_NAME", "TOOL_RESULT_SCHEMA",
    "tool_definitions", "validate_arguments", "ToolInputError",
    "invoke_tool", "dispatch", "parse_frame",
]
