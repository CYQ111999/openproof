"""OpenProof as a standard MCP server (zero third-party SDK).

This is the *outbound* capability base for the connector centre: OpenProof
exposes its real verification capability as MCP tools over two transports --

* **stdio** (default): newline-delimited JSON-RPC on ``python -m
  openproof.runtime.mcpserver --transport stdio``; used by the generated
  connection package's ``command``/``args``.
* **Streamable HTTP**: one JSON-RPC frame in, one out, mounted by ``webapi`` at
  ``GET/POST /api/mcp``.

Only the documented MCP wire frames are spoken (``initialize``,
``notifications/initialized``, ``tools/list``, ``tools/call``, ``ping``). The
frame shapes mirror :mod:`mcp` (client side) and the protocol constants there;
no third-party SDK is imported, so ``dependencies`` stays ``[]``.

A ``tools/call`` never fabricates a verdict: it builds one real single-step
:class:`planner.Plan`, runs it through :func:`goalrun.run_plan` (workflow ->
runner -> verdict), and reports the verdict plus evidence ids read back from
the persisted task directory. A missing/unhealthy capability or a bad path is
reported as an error result -- never a fake PASS.

Only protocol *ideas* were followed from the MCP specification; no source code
was copied. See ``OPEN-SOURCE-ADOPTION-REGISTER.md`` §10.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from .. import __version__ as APP_VERSION
from ..models import utc_now_iso
from . import adapter as adapter_mod
from . import contract, events as eventbus, goalrun, mcp, planner, registry
from .evidence import EvidenceStore
from .taskstore import TaskError

MCP_SERVER_SCHEMA = "openproof.mcp-server/1"
TOOL_RESULT_SCHEMA = "openproof.mcp.tool-result/1"
SESSION_EVENT = "mcp.session.started"
UNATTRIBUTED = "unattributed"
SERVER_NAME = "openproof-mcp"
PROTOCOL_VERSION = adapter_mod.MCP_PROTOCOL_VERSION

# Session ids are server-allocated; incoming headers are only honoured when they
# match this shape *and* an actual session.started fact exists in the stream.
_SESSION_ID_RE = re.compile(r"^mcp-[0-9a-f]{16,64}$")
_CLIENT_FIELD_MAX = 80

MCP_TOOL_SCAN = "openproof_scan"
# capability id exposed by the built-in module; resolved through the registry
# at call time, never executed from a hard-coded command.
_SCAN_MODULE = "verify.builtin"
_SCAN_CAPABILITY = "scan"

SCAN_INPUT_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "subject": {
            "type": "string",
            "minLength": 1,
            "description": "Existing local directory for OpenProof to verify",
        },
    },
    "required": ["subject"],
    "additionalProperties": False,
}

_JSONRPC_INVALID_REQUEST = -32600
_JSONRPC_METHOD_NOT_FOUND = -32601
_JSONRPC_INVALID_PARAMS = -32602
_JSONRPC_INTERNAL = -32603


class McpServerError(ValueError):
    """A tool name, argument or subject is invalid or unavailable."""


# ---------------------------------------------------------------------------
# discovery / tool definitions
# ---------------------------------------------------------------------------


def _scan_capability(root: Path) -> Optional[Tuple[str, Any]]:
    """Find the real, healthy built-in scan capability via the registry."""
    for entry in registry.discover(root=root):
        if entry.id != _SCAN_MODULE or not entry.healthy:
            continue
        for cap in entry.manifest.capabilities:
            if cap.name == _SCAN_CAPABILITY:
                return entry.id, cap
    return None


def tool_definitions(root: Path) -> List[Dict[str, Any]]:
    """MCP ``tools/list`` payload, derived from real registry capabilities."""
    tools: List[Dict[str, Any]] = []
    found = _scan_capability(root)
    if found is not None:
        module_id, _cap = found
        tools.append({
            "name": MCP_TOOL_SCAN,
            "description": (
                "Run OpenProof's real verification scan on a local directory. "
                "Returns the verdict and verifiable evidence ids. "
                f"Backed by {module_id}.{_SCAN_CAPABILITY}."
            ),
            "inputSchema": dict(SCAN_INPUT_SCHEMA),
        })
    return tools


@dataclass(frozen=True)
class ServerInfo:
    schema: str
    name: str
    version: str
    transports: Tuple[str, ...]
    tools: Tuple[str, ...]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": self.schema,
            "name": self.name,
            "version": self.version,
            "transports": list(self.transports),
            "tools": list(self.tools),
            "demo": False,
        }


def server_info(root: Path) -> ServerInfo:
    return ServerInfo(
        schema=MCP_SERVER_SCHEMA,
        name=SERVER_NAME,
        version=APP_VERSION,
        transports=("stdio", "streamable_http"),
        tools=tuple(t["name"] for t in tool_definitions(root)),
    )


# ---------------------------------------------------------------------------
# real tool execution (reuses planner + goalrun + verdict + evidence)
# ---------------------------------------------------------------------------


def _evidence_ids(task_id: str, root: Path) -> Tuple[str, ...]:
    """Real evidence ids for a step, from its persisted task directory.

    scan declares no outputs, so the runner writes a real ``result.json``
    envelope; we register that file through the existing :class:`EvidenceStore`
    exactly as the collaboration layer does. Bytes and hash come from the
    artifact -- nothing is fabricated.
    """
    directory = goalrun_taskstore_find(task_id, root)
    store = EvidenceStore(directory)
    existing = tuple(rec.evidence_id for rec in store.all())
    if existing:
        return existing
    candidates = sorted(directory.glob("runs/*/result.json"))
    if not candidates:
        return ()
    rel = candidates[-1].relative_to(directory).as_posix()
    try:
        record = store.put_file(rel, type_="mcp.result", redacted=True)
    except Exception:  # noqa: BLE001 - evidence must never make a call look PASS
        return ()
    return (record.evidence_id,)


def goalrun_taskstore_find(task_id: str, root: Path) -> Path:
    """Resolve a real task id via the existing store (kept as a seam for tests)."""
    from . import taskstore

    return taskstore.find_task_directory(task_id, root)


def _scan_plan(subject: Path, goal_text: str) -> planner.Plan:
    digest = hashlib.sha256(
        (goal_text + "|" + str(subject)).encode("utf-8", "surrogatepass")
    ).hexdigest()[:12]
    now = utc_now_iso()
    platform_goal = contract.Goal(
        goal_id="goal-" + digest,
        original_text=goal_text,
        confirmed_constraints=(),
        approved_at=now,
        mainline_version="v1",
    )
    step = planner.PlanStep(
        step_id="s1",
        tool=f"{_SCAN_MODULE}.{_SCAN_CAPABILITY}",
        path="result.json",
        expected="OpenProof real verification scan",
        module_id=_SCAN_MODULE,
        capability=_SCAN_CAPABILITY,
        risk_level=planner.RISK_LOW,
        needs_approval=False,
        available=True,
    )
    return planner.Plan(
        plan_id="plan-" + digest,
        goal=platform_goal,
        subject=str(subject),
        steps=(step,),
        direction_version="v1",
    )


def invoke_scan(root: Path, subject_value: Any) -> Dict[str, Any]:
    """Execute one real scan; return a structured result with evidence ids."""
    if not isinstance(subject_value, str) or not subject_value.strip():
        raise McpServerError("subject must be a non-empty string")
    subject = Path(subject_value).expanduser()
    try:
        subject = subject.resolve()
    except OSError as exc:  # pragma: no cover - defensive on odd paths
        raise McpServerError(f"cannot resolve subject: {exc}") from exc
    if not subject.is_dir():
        raise McpServerError(f"subject is not an existing directory: {subject_value}")
    if _scan_capability(root) is None:
        raise McpServerError("no healthy verification capability is available")

    goal_text = f"MCP tool call: verify {subject.name}"
    plan = _scan_plan(subject, goal_text)
    result = goalrun.run_plan(plan, root=root, confirmed=False, persist_goal=False)
    executed = list(result.executed)
    skipped = list(result.skipped)
    if not executed:
        reason = (skipped[0].get("reason") if skipped else None) or \
            (result.state or "no conclusion")
        raise McpServerError(f"verification produced no conclusion: {reason}")

    node = executed[0]
    task_id = str(node.get("task_id") or "")
    evidence_ids: Tuple[str, ...] = ()
    if task_id:
        try:
            evidence_ids = _evidence_ids(task_id, root)
        except (TaskError, OSError):
            evidence_ids = ()
    verdict = str(node.get("verdict") or result.verdict or "UNKNOWN")
    direction = str((result.direction or {}).get("state") or "unknown")
    structured = {
        "schema": TOOL_RESULT_SCHEMA,
        "tool": MCP_TOOL_SCAN,
        "capability": f"{_SCAN_MODULE}.{_SCAN_CAPABILITY}",
        "verdict": verdict,
        "direction_check": direction,
        "task_id": task_id,
        "run_id": result.run_id,
        "evidence_ids": list(evidence_ids),
        "subject": subject.name,  # location reduced to its last segment
        "demo": False,
    }
    text = (
        f"OpenProof {MCP_TOOL_SCAN}: verdict={verdict} "
        f"direction={direction} evidence={len(evidence_ids)} "
        f"task={task_id or 'none'}"
    )
    is_error = result.state == "failed" or verdict in ("ERROR",)
    return {
        "structured": structured,
        "text": text,
        "is_error": is_error,
    }


def invoke_tool(root: Path, name: str, arguments: Mapping[str, Any]) -> Dict[str, Any]:
    """Validate then invoke one exposed tool (used by tools/call)."""
    definitions = {t["name"]: t for t in tool_definitions(root)}
    definition = definitions.get(name)
    if definition is None:
        available = ", ".join(definitions) or "none"
        raise McpServerError(
            f"tool {name!r} is not exposed by OpenProof (has: {available})")
    args = dict(arguments or {})
    mcp.validate_arguments(definition["inputSchema"], args)
    if name == MCP_TOOL_SCAN:
        return invoke_scan(root, args.get("subject"))
    raise McpServerError(f"tool {name!r} has no execution backend")


# ---------------------------------------------------------------------------
# JSON-RPC dispatch (shared by stdio and Streamable HTTP)
# ---------------------------------------------------------------------------


def _error(request_id: Any, code: int, message: str) -> Dict[str, Any]:
    return {
        "jsonrpc": "2.0",
        "id": request_id,
        "error": {"code": code, "message": message},
    }


def _result(request_id: Any, value: Dict[str, Any]) -> Dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "result": value}


# ---------------------------------------------------------------------------
# MCP sessions (handshake metadata only -- never chat content)
# ---------------------------------------------------------------------------


def _clean_client_field(value: Any) -> str:
    """Client-declared metadata is untrusted input; keep one short line."""
    if not isinstance(value, str):
        return ""
    cleaned = "".join(ch for ch in value if ch.isprintable() and ch not in "\r\n")
    return cleaned.strip()[:_CLIENT_FIELD_MAX]


def _client_info(params: Mapping[str, Any]) -> Tuple[str, str]:
    info = params.get("clientInfo")
    if not isinstance(info, Mapping):
        return UNATTRIBUTED, ""
    name = _clean_client_field(info.get("name"))
    version = _clean_client_field(info.get("version"))
    return (name or UNATTRIBUTED), version


def new_session_id() -> str:
    return "mcp-" + secrets.token_hex(12)


def _session_started_payload(root: Path, session_id: str) -> Optional[Dict[str, Any]]:
    """Return the real started fact for a session id, or None when unknown."""
    if not isinstance(session_id, str) or not _SESSION_ID_RE.match(session_id):
        return None
    for event in eventbus.query(root, event_type=SESSION_EVENT, limit=None):
        payload = event.get("payload") or event.get("data") or {}
        if isinstance(payload, dict) and \
                str(payload.get("session_id") or "") == session_id:
            return payload
    return None


def _record_session_started(root: Path, *, session_id: str, transport: str,
                            params: Mapping[str, Any]) -> None:
    """Record only handshake metadata: id, transport, self-declared client, time."""
    name, version = _client_info(params)
    payload = {
        "session_id": session_id,
        "transport": transport,
        "client_name": name,
        "client_version": version,
        "started_at": utc_now_iso(),
        "protocol_version": PROTOCOL_VERSION,
    }
    try:
        eventbus.publish(root, SESSION_EVENT, agent_id="mcp", payload=payload)
    except Exception as exc:  # noqa: BLE001 - logging must not fake a session
        print(f"mcp: could not record session event: {exc}", file=sys.stderr)


def _record_mcp_call(root: Path, tool: str, transport: str,
                     response: Dict[str, Any], *, session_id: str = "",
                     client_name: str = UNATTRIBUTED,
                     client_version: str = "") -> None:
    """Append one real MCP tools/call fact to the canonical event stream.

    Only this function writes ``mcp.tool.called`` events, and it is called
    exclusively from the JSON-RPC ``tools/call`` branch. A local workflow tool
    execution therefore never appears as an MCP call. ``session_id`` and the
    client fields come from a verified session.started fact (the MCP
    ``clientInfo`` handshake is self-declared); when the handshake carried no
    identity they stay ``unattributed`` rather than naming a WorkBuddy session.
    """
    result = response.get("result") if isinstance(response, dict) else None
    result = result if isinstance(result, dict) else {}
    structured = result.get("structuredContent") or {}
    if not isinstance(structured, dict):
        structured = {}
    task_id = str(structured.get("task_id") or "")
    evidence_ids = structured.get("evidence_ids") or []
    attributed = bool(session_id) and client_name != UNATTRIBUTED
    payload = {
        "tool": tool,
        "verdict": str(structured.get("verdict") or
                       ("ERROR" if result.get("isError") else "UNKNOWN")),
        "task_id": task_id,
        "evidence_count": len(evidence_ids) if isinstance(evidence_ids, list) else 0,
        "transport": transport,
        "call_source": "mcp_jsonrpc_tools_call",
        "client_identity": client_name if attributed else UNATTRIBUTED,
        "session_id": session_id,
        "client_name": client_name or UNATTRIBUTED,
        "client_version": client_version or "",
        "is_error": bool(result.get("isError")),
    }
    try:
        eventbus.publish(root, "mcp.tool.called", task_id=task_id or None,
                         agent_id="mcp", capability=structured.get("capability"),
                         payload=payload)
    except Exception as exc:  # noqa: BLE001 - logging must not fake a verdict
        print(f"mcp: could not record tools/call event: {exc}", file=sys.stderr)


def dispatch_with_meta(root: Path, frame: Any, *,
                       transport: str = "unattributed",
                       session_id: str = "") -> Tuple[Optional[Dict[str, Any]], str]:
    """Handle one JSON-RPC frame and return ``(response, session_id)``.

    ``initialize`` allocates a real session id and records only handshake
    metadata (``mcp.session.started``). Other frames carry a session id only
    when the caller supplied one that matches an existing session fact; a
    missing or unknown header stays unattributed. The second element is the
    session id the transport should surface (e.g. ``Mcp-Session-Id``).
    """
    root = Path(root)
    if not isinstance(frame, dict) or frame.get("jsonrpc") != "2.0":
        return _error(None, _JSONRPC_INVALID_REQUEST, "jsonrpc must be '2.0'"), ""
    method = frame.get("method")
    request_id = frame.get("id")
    if not isinstance(method, str) or not method:
        return _error(request_id, _JSONRPC_INVALID_REQUEST, "method is required"), ""
    params = frame.get("params") or {}
    if not isinstance(params, dict):
        return _error(request_id, _JSONRPC_INVALID_PARAMS,
                      "params must be an object"), ""

    if method == "initialize":
        new_id = new_session_id()
        _record_session_started(root, session_id=new_id, transport=transport,
                                params=params)
        return _result(request_id, {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": SERVER_NAME, "version": APP_VERSION},
            "instructions": (
                "Call tools/list to discover OpenProof's real verification "
                "tools, then tools/call with a local subject directory."
            ),
        }), new_id

    active = session_id if _session_started_payload(root, session_id) is not None else ""
    if method == "notifications/initialized":
        return None, active
    if method == "ping":
        return _result(request_id, {}), active
    if method == "tools/list":
        return _result(request_id, {"tools": tool_definitions(root)}), active
    if method == "tools/call":
        name = params.get("name")
        if not isinstance(name, str) or not name:
            return _error(request_id, _JSONRPC_INVALID_PARAMS,
                          "tools/call requires a tool name"), active
        response: Dict[str, Any]
        try:
            outcome = invoke_tool(root, name, params.get("arguments") or {})
        except (McpServerError, mcp.MCPError) as exc:
            # Tool-level failures are successful protocol responses with
            # isError=true, per MCP semantics; never a fabricated PASS.
            response = _result(request_id, {
                "content": [{"type": "text", "text": f"error: {exc}"}],
                "structuredContent": {"error": str(exc), "demo": False},
                "isError": True,
            })
        except Exception as exc:  # noqa: BLE001 - never leak a traceback
            response = _result(request_id, {
                "content": [{"type": "text",
                             "text": f"error: {type(exc).__name__}: {exc}"}],
                "structuredContent": {"error": type(exc).__name__, "demo": False},
                "isError": True,
            })
        else:
            response = _result(request_id, {
                "content": [{"type": "text", "text": outcome["text"]}],
                "structuredContent": outcome["structured"],
                "isError": bool(outcome["is_error"]),
            })
        meta = _session_started_payload(root, active) if active else None
        client_name = str(meta.get("client_name") or UNATTRIBUTED) if meta else UNATTRIBUTED
        client_version = str(meta.get("client_version") or "") if meta else ""
        _record_mcp_call(root, name, transport, response, session_id=active,
                         client_name=client_name, client_version=client_version)
        return response, active
    return _error(request_id, _JSONRPC_METHOD_NOT_FOUND,
                  f"method not found: {method}"), active


def dispatch(root: Path, frame: Any, *,
             transport: str = "unattributed",
             session_id: str = "") -> Optional[Dict[str, Any]]:
    """Handle one JSON-RPC frame. Returns ``None`` for notifications.

    ``transport`` is provenance only: stdio and HTTP servers pass their real
    transport, while direct in-process callers remain explicitly unattributed.
    """
    response, _ = dispatch_with_meta(root, frame, transport=transport,
                                     session_id=session_id)
    return response


def handle_http(root: Path, frame: Any, *,
                transport: str = "streamable_http",
                session_id: str = "") -> Dict[str, Any]:
    """Streamable-HTTP variant: always a JSON object (notifications -> {})."""
    response, _ = dispatch_with_meta(root, frame, transport=transport,
                                     session_id=session_id)
    return response if response is not None else {}


def handle_http_session(root: Path, frame: Any, *,
                        transport: str = "streamable_http",
                        session_id: str = "") -> Tuple[Dict[str, Any], str]:
    """HTTP variant that also returns the session id for ``Mcp-Session-Id``."""
    response, active = dispatch_with_meta(root, frame, transport=transport,
                                          session_id=session_id)
    return (response if response is not None else {}), active


# ---------------------------------------------------------------------------
# stdio transport
# ---------------------------------------------------------------------------


def serve_stdio(root: Path, stdin: Any = None, stdout: Any = None,
                *, limit: int = 1000, transport: str = "stdio") -> int:
    """Serve newline-delimited JSON-RPC on stdin/stdout until EOF.

    Writes only JSON-RPC frames to stdout; diagnostics go to stderr. ``limit``
    bounds how many frames one process will serve (a defensive cap).
    """
    root = Path(root)
    reader = stdin if stdin is not None else sys.stdin
    writer = stdout if stdout is not None else sys.stdout
    served = 0
    active_session = ""
    for line in reader:
        line = line.strip()
        if not line:
            continue
        try:
            frame = json.loads(line)
        except ValueError:
            response = _error(None, _JSONRPC_INVALID_REQUEST, "invalid JSON")
        else:
            # One stdio process is one MCP session: the id allocated by its
            # initialize frame stays associated with every later tools/call.
            response, active_session = dispatch_with_meta(
                root, frame, transport=transport, session_id=active_session)
        if response is not None:
            writer.write(json.dumps(response, ensure_ascii=False) + "\n")
            writer.flush()
        served += 1
        if served >= limit:
            break
    return 0


def stdio_invocation(root: Path) -> adapter_mod.Invocation:
    """A real Invocation that launches this server over stdio (for verify)."""
    env = os.environ.copy()
    env["OPENPROOF_HOME"] = str(root)
    repo_root = str(Path(__file__).resolve().parents[2])
    existing = env.get("PYTHONPATH")
    env["PYTHONPATH"] = repo_root + (os.pathsep + existing if existing else "")
    env.setdefault("PYTHONIOENCODING", "utf-8")
    # The child creates OPENPROOF_HOME itself on startup, so its *cwd* must be
    # a directory that already exists (Popen refuses a missing cwd).
    cwd = root if root.is_dir() else Path(repo_root)
    return adapter_mod.Invocation(
        argv=(sys.executable, "-m", "openproof.runtime.mcpserver",
              "--transport", "stdio"),
        cwd=cwd,
        env=env,
        timeout_s=30,
        module_id=SERVER_NAME,
        capability=MCP_TOOL_SCAN,
    )


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    transport = "stdio"
    if "--transport" in args:
        index = args.index("--transport")
        if index + 1 < len(args):
            transport = args[index + 1]
    root = Path(os.environ.get("OPENPROOF_HOME", str(Path.home() / ".openproof")))
    root.mkdir(parents=True, exist_ok=True)
    if transport == "stdio":
        return serve_stdio(root)
    print(
        f"{SERVER_NAME} supports stdio via this entry point; "
        f"the streamable_http transport is served by `openproof serve` at /api/mcp",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":  # pragma: no cover - exercised via subprocess
    raise SystemExit(main())
