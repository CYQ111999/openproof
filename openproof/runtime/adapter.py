"""Invoking a module capability over one of three transports.

The point of this module is that **the transport is an implementation detail**.
A module declares ``subprocess`` (one-shot CLI), ``mcp_stdio`` (a tool server the
agent talks to) or ``http`` (an already-running service); the caller gets the
same :class:`InvocationResult` back and never branches on transport.

Two deliberate departures from ``utils.run_command``:

* **Minimal environment.** ``run_command`` inherits ``os.environ`` wholesale,
  which is right for the built-in scanners (they are our own code) and wrong for
  a third-party process: an inherited ``AWS_SECRET_ACCESS_KEY`` is one bug away
  from being logged. Here only an allowlist is passed through, plus keys the
  manifest explicitly asks for.
* **Process-group kill.** Uses ``utils.run_command_tree`` so a test runner that
  spawns workers cannot outlive the timeout.
"""

from __future__ import annotations

import ipaddress
import json
import os
import queue
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from ..report_io import ReportWriteError, write_text_files
from ..utils import MAX_OUTPUT_CHARS, run_command_tree_ex
from .manifest import PLACEHOLDER_RE, Capability, ModuleManifest

# Enough for a Python interpreter and Node to start. Anything else a module
# needs must be declared in ``permissions.env``.
ENV_ALLOWLIST = frozenset({
    "PATH", "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "PATHEXT",
    "TEMP", "TMP", "TMPDIR", "HOME", "USERPROFILE", "LANG", "LC_ALL",
    "PYTHONIOENCODING", "NO_COLOR",
})

# The one-time cost of speaking MCP over stdio.
MCP_PROTOCOL_VERSION = "2024-11-05"
MCP_CLIENT_INFO = {"name": "openproof", "version": "0.1.0"}
MCP_CALL_TIMEOUT_S = 300


class AdapterError(Exception):
    """The invocation could not even be assembled."""


@dataclass(frozen=True)
class Invocation:
    argv: Tuple[str, ...]
    cwd: Path
    env: Dict[str, str]
    timeout_s: int
    tool: Optional[str] = None
    arguments: Dict[str, Any] = field(default_factory=dict)
    url: Optional[str] = None
    cancel_check: Optional[Any] = None
    http_headers: Dict[str, str] = field(default_factory=dict)
    module_id: str = ""
    capability: str = ""
    checks_namespace: str = ""


@dataclass(frozen=True)
class InvocationResult:
    exit_code: int
    stdout: str
    timed_out: bool
    killed_tree: bool
    duration_ms: int
    transport: str
    cancelled: bool = False

    @property
    def output(self) -> str:
        return self.stdout


def build_env(manifest: Optional[ModuleManifest] = None,
              overrides: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    """Allowlisted environment. Never the caller's whole environ.

    ``overrides`` may only name keys the manifest declares in ``permissions.env``
    and must have been resolved from a ``$ENV_VAR`` reference by the caller.
    """
    allowed = set(ENV_ALLOWLIST)
    declared: List[str] = []
    if manifest is not None:
        raw = manifest.permissions.get("env") or []
        declared = [raw] if isinstance(raw, str) else [str(k) for k in raw]
        allowed.update(str(k).upper() for k in declared)
    env: Dict[str, str] = {}
    for key, value in os.environ.items():
        if key.upper() in allowed:
            env[key] = value
    for key, value in (overrides or {}).items():
        upper = str(key).upper()
        if upper not in [str(k).upper() for k in declared]:
            raise AdapterError(f"environment key {key!r} is not declared by the module")
        env[upper] = str(value)
    env.setdefault("NO_COLOR", "1")
    env.setdefault("PYTHONIOENCODING", "utf-8")
    return env


def _values(manifest: ModuleManifest, inputs: Dict[str, Path],
            outputs: Dict[str, Path], run_dir: Path,
            subject: Optional[Path] = None,
            arguments: Optional[Dict[str, Any]] = None) -> Dict[str, str]:
    values = {
        "runtime.executable": str(manifest.runtime.get("executable") or ""),
        "run_dir": str(run_dir),
        "subject": str(subject if subject is not None else "."),
        "module.dir": str(manifest.source_path.parent) if manifest.source_path else "",
    }
    for name, path in inputs.items():
        values[f"input.{name}"] = str(path)
    for name, path in outputs.items():
        values[f"out.{name}"] = str(path)
    for name, value in (arguments or {}).items():
        values[f"arg.{name}"] = str(value)
    return values


def substitute(template: str, values: Dict[str, str]) -> str:
    missing: List[str] = []

    def replace(match):
        name = match.group(1)
        if name not in values:
            missing.append(name)
            return match.group(0)
        value = values[name]
        if any(ch in value for ch in ("\0", "\n", "\r")):
            raise AdapterError(f"placeholder {{{name}}} contains a control character")
        # Still one argv element: no shell is involved, so a space or a
        # semicolon in a value cannot become another command.
        return value

    result = PLACEHOLDER_RE.sub(replace, template)
    if missing:
        raise AdapterError(f"unresolved placeholder(s): {', '.join(sorted(set(missing)))}")
    return result


def build_invocation(cap: Capability, manifest: ModuleManifest, *,
                     inputs: Dict[str, Path], outputs: Dict[str, Path],
                     run_dir: Path, subject: Path = None,
                     arguments: Dict[str, Any] = None,
                     cancel_check: Optional[Any] = None,
                     env_overrides: Optional[Dict[str, str]] = None,
                     http_headers: Optional[Dict[str, str]] = None,
                     tool_override: Optional[str] = None) -> Invocation:
    if cap.transport == "http":
        return Invocation(argv=(), cwd=Path(run_dir),
                          env=build_env(manifest, env_overrides),
                          timeout_s=cap.timeout_s, url=cap.url,
                          arguments=dict(arguments or {}), cancel_check=cancel_check,
                          http_headers=dict(http_headers or {}),
                          module_id=manifest.id, capability=cap.name,
                          checks_namespace=manifest.checks_namespace)
    if not cap.command:
        raise AdapterError(f"capability {cap.name!r} declares no command")
    if not manifest.runtime.get("executable") and any(
            "{runtime.executable}" in token for token in cap.command):
        raise AdapterError(
            f"module {manifest.id!r} uses {{runtime.executable}} but "
            f"runtime.executable is not set in its manifest"
        )
    values = _values(manifest, inputs, outputs, run_dir, subject, arguments)
    argv = tuple(substitute(token, values) for token in cap.command)
    return Invocation(argv=argv, cwd=Path(run_dir),
                      env=build_env(manifest, env_overrides),
                      timeout_s=cap.timeout_s, tool=tool_override or cap.tool,
                      arguments=dict(arguments or {}), cancel_check=cancel_check,
                      module_id=manifest.id, capability=cap.name,
                      checks_namespace=manifest.checks_namespace)


# ---------------------------------------------------------------------------
# subprocess
# ---------------------------------------------------------------------------

def invoke_subprocess(inv: Invocation) -> InvocationResult:
    started = time.time()
    Path(inv.cwd).mkdir(parents=True, exist_ok=True)
    if inv.cancel_check is not None and inv.cancel_check():
        return InvocationResult(
            exit_code=-1, stdout="[OpenProof] cancelled before start",
            timed_out=False, killed_tree=False,
            duration_ms=int((time.time() - started) * 1000),
            transport="subprocess", cancelled=True,
        )
    rc, output, timed_out, killed, cancelled = run_command_tree_ex(
        list(inv.argv), str(inv.cwd), timeout=inv.timeout_s, env=inv.env,
        cancel_check=inv.cancel_check,
    )
    return InvocationResult(
        exit_code=rc, stdout=output[:MAX_OUTPUT_CHARS], timed_out=timed_out,
        killed_tree=killed, duration_ms=int((time.time() - started) * 1000),
        transport="subprocess", cancelled=cancelled,
    )


# ---------------------------------------------------------------------------
# MCP over stdio
# ---------------------------------------------------------------------------

class _StdioSession:
    """Minimal MCP client: initialize -> notifications/initialized -> tools/call."""

    def __init__(self, inv: Invocation):
        popen_kwargs: Dict[str, Any] = {}
        if os.name == "nt":
            popen_kwargs["creationflags"] = 0x00000200
        else:
            popen_kwargs["start_new_session"] = True
        self.proc = subprocess.Popen(
            list(inv.argv), cwd=str(inv.cwd), env=inv.env,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8", errors="replace", bufsize=1,
            **popen_kwargs,
        )
        self._inbox: "queue.Queue[dict]" = queue.Queue()
        self._next_id = 0
        self._reader = threading.Thread(target=self._pump, daemon=True)
        self._reader.start()

    def _pump(self) -> None:
        try:
            for line in self.proc.stdout:  # type: ignore[union-attr]
                line = line.strip()
                if not line:
                    continue
                try:
                    self._inbox.put(json.loads(line))
                except ValueError:
                    continue
        except Exception:  # noqa: BLE001 - the reader must never crash the caller
            return

    def rpc(self, method: str, params: Dict[str, Any] = None,
            timeout: float = MCP_CALL_TIMEOUT_S) -> Dict[str, Any]:
        self._next_id += 1
        request_id = self._next_id
        payload = {"jsonrpc": "2.0", "id": request_id, "method": method,
                   "params": params or {}}
        self.proc.stdin.write(json.dumps(payload) + "\n")  # type: ignore[union-attr]
        self.proc.stdin.flush()  # type: ignore[union-attr]
        deadline = time.time() + timeout
        while time.time() < deadline:
            remaining = max(0.05, deadline - time.time())
            try:
                message = self._inbox.get(timeout=remaining)
            except queue.Empty:
                break
            if message.get("id") == request_id:
                if "error" in message:
                    raise AdapterError(f"MCP {method} failed: {message['error']}")
                return message.get("result") or {}
        raise AdapterError(f"MCP {method} timed out after {timeout:.0f}s")

    def notify(self, method: str, params: Dict[str, Any] = None) -> None:
        self.proc.stdin.write(  # type: ignore[union-attr]
            json.dumps({"jsonrpc": "2.0", "method": method, "params": params or {}}) + "\n"
        )
        self.proc.stdin.flush()  # type: ignore[union-attr]

    def close(self) -> None:
        for stream in (self.proc.stdin, self.proc.stdout, self.proc.stderr):
            try:
                if stream is not None:
                    stream.close()
            except Exception:  # noqa: BLE001
                pass
        try:
            self.proc.terminate()
        except Exception:  # noqa: BLE001
            pass


def invoke_mcp_stdio(inv: Invocation) -> InvocationResult:
    """Discover, validate, call, then return an OpenProof envelope.

    A raw MCP result is not an OpenProof envelope, so the adapter wraps it here
    instead of asking the workflow author to fake one. The tool's text and
    structured result are also written as evidence inside the run directory.
    """
    from .mcp import MCPError, call_tool

    started = time.time()
    Path(inv.cwd).mkdir(parents=True, exist_ok=True)
    session = _StdioSession(inv)
    try:
        session.rpc("initialize", {
            "protocolVersion": MCP_PROTOCOL_VERSION,
            "capabilities": {},
            "clientInfo": MCP_CLIENT_INFO,
        }, timeout=60)
        session.notify("notifications/initialized")
        result = call_tool(session, inv.tool or "", dict(inv.arguments or {}))
        if result["is_error"]:
            raise MCPError(f"tool {inv.tool!r} reported an execution error: "
                           f"{result['text'][:300]}")
        artifact = Path(inv.cwd) / "mcp_result.json"
        payload = {
            "tool": inv.tool,
            "text": result["text"],
            "structured": result["structured"],
        }
        try:
            write_text_files([(artifact, json.dumps(payload, ensure_ascii=False,
                                                    indent=2) + "\n")])
        except ReportWriteError as exc:
            raise MCPError(f"could not persist MCP result: {exc}") from exc
        namespace = inv.checks_namespace or "ext.mcp.call"
        envelope = {
            "schema": "openproof-adapter/1",
            "module_id": inv.module_id,
            "capability": inv.capability,
            "transport": "mcp_stdio",
            "status": "PASS",
            "rows": [{
                "key": f"{namespace}.{inv.tool}",
                "title": f"MCP tool: {inv.tool}",
                "status": "PASS", "count": 0,
                "summary": result["text"][:200] or "tool returned no text",
                "items": [],
            }],
            "metrics": {"tool": inv.tool,
                        "structured": bool(result["structured"])},
            "evidence": [{"type": "mcp_result", "path": "mcp_result.json",
                          "redacted": True}],
            "error": None, "notes": [],
        }
        return InvocationResult(
            exit_code=0, stdout=json.dumps(envelope, ensure_ascii=False),
            timed_out=False, killed_tree=False,
            duration_ms=int((time.time() - started) * 1000), transport="mcp_stdio",
        )
    except (MCPError, AdapterError) as exc:
        return InvocationResult(
            exit_code=-1, stdout=f"[OpenProof] MCP call failed: {exc}",
            timed_out=False, killed_tree=False,
            duration_ms=int((time.time() - started) * 1000), transport="mcp_stdio",
        )
    finally:
        session.close()


# ---------------------------------------------------------------------------
# HTTP
# ---------------------------------------------------------------------------

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect is a new destination; it must be authorised again."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _assert_url_allowed(url: str, network_hosts: Tuple[str, ...]) -> None:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise AdapterError(f"http transport refuses scheme {parsed.scheme!r}")
    host = (parsed.hostname or "").lower()
    try:
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
    except ValueError as exc:
        raise AdapterError(f"invalid http port: {exc}") from exc
    if not host:
        raise AdapterError("http transport requires a hostname")
    allowed = False
    for entry in network_hosts:
        value = str(entry).lower()
        entry_port = None
        if ":" in value and value.rsplit(":", 1)[1].isdigit():
            value, digits = value.rsplit(":", 1)
            entry_port = int(digits)
        if value == host and (entry_port is None or entry_port == port):
            allowed = True
            break
    if not allowed:
        raise AdapterError(
            f"host {host}:{port} is not declared in network_hosts; "
            "the capability must name it explicitly")
    # A declared hostname must not resolve into a private network (DNS
    # rebinding). Literal private/loopback addresses are fine when they were
    # declared literally, which is how local test servers are used.
    literal = host in ("localhost",) or _is_ip_literal(host)
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise AdapterError(f"could not resolve {host}: {exc}") from exc
    for info in infos:
        address = info[4][0]
        ip = ipaddress.ip_address(address)
        if (ip.is_private or ip.is_loopback or ip.is_link_local) and not (
                literal and str(ip).lower() == host):
            raise AdapterError(
                f"host {host} resolves to private address {ip}; refusing SSRF")


def _is_ip_literal(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return False


def _redact_http_text(text: str, secrets: Dict[str, str]) -> str:
    for value in secrets.values():
        if value:
            text = text.replace(value, "<redacted-secret>")
    # Tokens in a response are not ours to publish either.
    import re

    text = re.sub(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]{8,}", "Bearer <redacted-secret>", text)
    return re.sub(r"\b(?:sk|ghp|gho|glpat|xoxb)-[A-Za-z0-9_-]{12,}\b",
                  "<redacted-secret>", text)


def invoke_http(inv: Invocation, payload: Dict[str, Any] = None,
                cap: Optional[Capability] = None) -> InvocationResult:
    started = time.time()
    if not inv.url:
        raise AdapterError("http transport requires a url")
    hosts = cap.network_hosts if cap is not None else ()
    _assert_url_allowed(inv.url, hosts)
    method = cap.http_method if cap is not None else "POST"

    arguments = dict(inv.arguments or {})
    body_file = arguments.pop("__body_file__", None)
    body_data: Any = dict(payload or {})
    if body_file:
        try:
            raw = Path(str(body_file)).read_text(encoding="utf-8")
            parsed = json.loads(raw)
            body_data = parsed if isinstance(parsed, dict) else {"body": parsed}
        except (OSError, ValueError):
            body_data = {"body": raw[:MAX_OUTPUT_CHARS]}
    if arguments:
        body_data.update(arguments)

    params = urllib.parse.urlencode({k: str(v) for k, v in arguments.items()}) \
        if method == "GET" and arguments else ""
    url = inv.url + (("&" if "?" in inv.url else "?") + params if params else "")
    headers = {"Accept": "application/json",
               "Content-Type": "application/json; charset=utf-8"}
    headers.update(inv.http_headers)
    opaque = json.dumps(body_data, ensure_ascii=False).encode("utf-8") \
        if method in ("POST", "PUT", "DELETE") else None

    opener = urllib.request.build_opener(_NoRedirect)
    last_error = ""
    for attempt in range(2):  # one bounded retry for 5xx / transient network errors
        request = urllib.request.Request(url, data=opaque, method=method, headers=headers)
        try:
            with opener.open(request, timeout=inv.timeout_s) as response:
                text = response.read().decode("utf-8", "replace")
                code = response.status
            stdout = _redact_http_text(text, inv.http_headers)
            return InvocationResult(
                exit_code=0 if 200 <= code < 300 else code,
                stdout=stdout[:MAX_OUTPUT_CHARS], timed_out=False,
                killed_tree=False, duration_ms=int((time.time() - started) * 1000),
                transport="http",
            )
        except urllib.error.HTTPError as exc:
            text = _redact_http_text(exc.read().decode("utf-8", "replace"),
                                     inv.http_headers)
            last_error = f"HTTP {exc.code}: {text[:300]}"
            if exc.code < 500:
                break
        except Exception as exc:  # noqa: BLE001 - network failures are results
            last_error = f"[OpenProof] http call failed: {type(exc).__name__}: {exc}"
        if attempt == 0:
            time.sleep(0.5)
    return InvocationResult(
        exit_code=-1, stdout=_redact_http_text(last_error, inv.http_headers)[:MAX_OUTPUT_CHARS],
        timed_out=False, killed_tree=False,
        duration_ms=int((time.time() - started) * 1000), transport="http",
    )


def invoke(cap: Capability, manifest: ModuleManifest, *, inputs: Dict[str, Path],
           outputs: Dict[str, Path], run_dir: Path, subject: Path = None,
           arguments: Dict[str, Any] = None,
           http_payload: Dict[str, Any] = None,
           cancel_check: Optional[Any] = None,
           env_overrides: Optional[Dict[str, str]] = None,
           http_headers: Optional[Dict[str, str]] = None,
           tool_override: Optional[str] = None) -> InvocationResult:
    """Build and execute one capability, whatever the transport."""
    if manifest.kind == "in_process_core":
        # Built-in code, but not in *our* process: it runs in a child that the
        # timeout can actually kill. The payload still travels as JSON through
        # the same validation an external adapter gets.
        if cancel_check is None:
            from .builtin import invoke_builtin

            rc, output, timed_out, killed, duration_ms = invoke_builtin(
                manifest, cap.name, subject=Path(subject or run_dir),
                run_dir=Path(run_dir), timeout_s=cap.timeout_s)
            cancelled = False
        else:
            from .builtin import invoke_builtin_ex

            rc, output, timed_out, killed, duration_ms, cancelled = invoke_builtin_ex(
                manifest, cap.name, subject=Path(subject or run_dir),
                run_dir=Path(run_dir), timeout_s=cap.timeout_s,
                cancel_check=cancel_check,
            )
        return InvocationResult(
            exit_code=rc, stdout=output[:MAX_OUTPUT_CHARS], timed_out=timed_out,
            killed_tree=killed, duration_ms=duration_ms, transport="in_process",
            cancelled=cancelled,
        )

    inv = build_invocation(cap, manifest, inputs=inputs, outputs=outputs,
                           run_dir=run_dir, subject=subject, arguments=arguments,
                           cancel_check=cancel_check, env_overrides=env_overrides,
                           http_headers=http_headers, tool_override=tool_override)
    if cap.transport == "subprocess":
        return invoke_subprocess(inv)
    if cap.transport == "mcp_stdio":
        return invoke_mcp_stdio(inv)
    if cap.transport == "http":
        return invoke_http(inv, http_payload, cap)
    raise AdapterError(f"unsupported transport {cap.transport!r}")
