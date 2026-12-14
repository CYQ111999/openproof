"""Capability adapters: a plug-in seam that reuses the existing module system.

Why this file exists
--------------------
The module registry (``registry``) and the manifest schema (``manifest``) already
define *what a capability is*: a dotted module id, a transport, declared
inputs/outputs and a license. What was missing is a small, uniform seam for
*bringing an external capability into that schema* without growing a second
parallel registry.

An adapter therefore does not invent a new manifest language. Its
:meth:`CapabilityAdapter.discover` returns the very same :class:`ModuleManifest`
that ``registry.discover`` already reads from disk, and
:meth:`CapabilityAdapter.materialize` writes that manifest (plus any companion
script) into a module directory. From that point on the existing registry,
planner, runner and evidence pipeline consume the capability unchanged -- no
forked code path, no special case in the engine.

Two adapters ship here:

* :class:`LocalFileAdapter` -- a *real*, zero-dependency subprocess capability
  that inventories a subject directory. It is installed onto disk, discovered
  by ``registry.discover``, selected by ``planner.build_plan`` and invoked
  through the existing ``adapter.invoke`` transport, producing real evidence.
* :class:`McpStdioAdapter` -- a minimal JSON-RPC-over-stdio protocol seam, built
  on the already-present ``mcp`` / ``adapter._StdioSession`` code. It is
  **design state only**: no external MCP server is contacted, and its
  ``health()`` reports ``design_state=True``. Its protocol frames are exercised
  in unit tests with a mock session, never against a real server.

No third-party source was copied; only protocol ideas were followed. See
``docs/research/OPEN-SOURCE-ADOPTION-REGISTER.md`` §9.
"""

from __future__ import annotations

import hashlib
import json
import sys
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from . import adapter as adapter_mod
from . import mcp as mcp_mod
from .manifest import (
    MANIFEST_SCHEMA,
    Capability,
    ModuleManifest,
    load_manifest,
    manifest_from_dict,
    validate_manifest,
)

ADAPTER_CONTRACT_SCHEMA = "openproof.capability-adapter/1"
LOCALFILE_MODULE_ID = "adapter.localfile"
MCP_MODULE_ID = "adapter.mcp_stdio"


class AdapterError(ValueError):
    """An adapter payload or invocation is malformed."""


# ---------------------------------------------------------------------------
# value objects
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AdapterDescription:
    schema: str
    adapter_id: str
    name: str
    origin: str            # builtin | protocol
    transports: Tuple[str, ...]
    design_state: bool
    detail: str

    def __post_init__(self) -> None:
        if self.schema != ADAPTER_CONTRACT_SCHEMA:
            raise AdapterError(f"unsupported adapter description schema {self.schema!r}")
        if not self.adapter_id or not self.name:
            raise AdapterError("adapter id and name are required")
        if self.origin not in ("builtin", "protocol"):
            raise AdapterError(f"unknown adapter origin {self.origin!r}")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": self.schema,
            "adapter_id": self.adapter_id,
            "name": self.name,
            "origin": self.origin,
            "transports": list(self.transports),
            "design_state": self.design_state,
            "detail": self.detail,
        }


@dataclass(frozen=True)
class AdapterHealth:
    healthy: bool
    detail: str
    design_state: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "healthy": self.healthy,
            "detail": self.detail,
            "design_state": self.design_state,
        }


@dataclass(frozen=True)
class InvokeOutcome:
    """Adapter-level view of an invocation; wraps the existing result type."""

    result: adapter_mod.InvocationResult
    capability: str
    design_state: bool = False

    @property
    def envelope(self) -> Optional[Dict[str, Any]]:
        text = (self.result.stdout or "").strip()
        if not text.startswith("{"):
            return None
        try:
            payload = json.loads(text)
        except ValueError:
            return None
        return payload if isinstance(payload, dict) else None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "capability": self.capability,
            "design_state": self.design_state,
            "exit_code": self.result.exit_code,
            "transport": self.result.transport,
            "timed_out": self.result.timed_out,
            "envelope": self.envelope,
        }


# ---------------------------------------------------------------------------
# contract
# ---------------------------------------------------------------------------


class CapabilityAdapter(ABC):
    """The four-method seam every capability source implements.

    ``discover()`` is the important one: it returns the *common* manifest, so
    the adapter never becomes a parallel registry. ``materialize()`` is a shared
    convenience that writes those manifests where ``registry.discover`` already
    looks, which is what lets ``planner.build_plan`` consume them untouched.
    """

    @abstractmethod
    def describe(self) -> AdapterDescription:
        """Identity and provenance of this adapter."""

    @abstractmethod
    def discover(self) -> Tuple[ModuleManifest, ...]:
        """Return zero or more validated ``openproof.module/1`` manifests."""

    @abstractmethod
    def health(self) -> AdapterHealth:
        """Whether the capability source is usable right now."""

    @abstractmethod
    def invoke(self, capability: str, inputs: Mapping[str, Any], *,
               run_dir: Path, subject: Optional[Path] = None,
               **kwargs: Any) -> InvokeOutcome:
        """Invoke one declared capability through the existing transport."""

    def materialize(self, directory: Path) -> List[Path]:
        """Write discovered manifests into module directories for the registry.

        Layout is the one ``registry._manifest_paths`` already accepts:
        ``<directory>/<module.id>/openproof.module.json``. Companion files (an
        adapter script, for example) are written by subclasses that need them.
        """
        base = Path(directory)
        written: List[Path] = []
        for manifest in self.discover():
            problems = validate_manifest(manifest)
            if problems:
                raise AdapterError(
                    f"adapter {self.describe().adapter_id} produced an invalid "
                    f"manifest for {manifest.id!r}: {'; '.join(problems)}"
                )
            module_dir = base / manifest.id
            module_dir.mkdir(parents=True, exist_ok=True)
            target = module_dir / "openproof.module.json"
            target.write_text(
                json.dumps(manifest.to_dict(), ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            written.append(module_dir)
        return written


# ---------------------------------------------------------------------------
# built-in real adapter: local file inventory (subprocess, zero dependency)
# ---------------------------------------------------------------------------

# A self-contained script: reads only the subject and run_dir it was handed,
# performs a real filesystem inventory, writes a real artifact and prints a
# valid openproof-adapter/1 envelope. No network, no third-party import.
_LOCALFILE_SCRIPT = '''\
"""Local file inventory capability (zero dependency)."""
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

NAMESPACE = "ext.adapter.localfile"


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def main(argv):
    if len(argv) < 3:
        print(json.dumps({"error": "usage: adapter.py <subject> <run_dir>"}))
        return 2
    subject = Path(argv[1])
    run_dir = Path(argv[2])
    started = now()
    run_dir.mkdir(parents=True, exist_ok=True)

    files = []
    if subject.is_dir():
        files = sorted(p for p in subject.rglob("*") if p.is_file())
    lines = 0
    for path in files:
        try:
            with path.open("r", encoding="utf-8", errors="ignore") as handle:
                lines += sum(1 for _ in handle)
        except OSError:
            continue

    payload = {"files": len(files), "lines": lines, "subject": subject.name}
    artifact = run_dir / "inventory.json"
    artifact.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\\n",
                        encoding="utf-8")
    digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
    envelope = {
        "schema": "openproof-adapter/1",
        "module_id": "adapter.localfile",
        "capability": "scan",
        "transport": "subprocess",
        "status": "PASS",
        "started_at": started,
        "finished_at": now(),
        "duration_ms": 0,
        "exit_code": 0,
        "timed_out": False,
        "rows": [{
            "key": NAMESPACE + ".inventory",
            "title": "Local file inventory",
            "status": "PASS",
            "count": len(files),
            "summary": "%d file(s), %d line(s) under %s" % (len(files), lines, subject.name),
            "items": [],
        }],
        "metrics": {"files": len(files), "lines": lines, "sha256": digest},
        "evidence": [{"path": "inventory.json", "type": "json", "redacted": True}],
        "error": None,
        "notes": ["local script adapter: real filesystem inventory; no network"],
    }
    print(json.dumps(envelope, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
'''


class LocalFileAdapter(CapabilityAdapter):
    """A real adapter that inventories a directory via a local Python script."""

    def __init__(self) -> None:
        # Set by materialize(): the on-disk manifest carries ``source_path``,
        # which is what resolves the ``{module.dir}`` placeholder. A detached
        # manifest (discover() on its own) intentionally has no source_path.
        self._materialized_dir: Optional[Path] = None

    def _invocation_manifest(self) -> ModuleManifest:
        """Load the on-disk manifest when available so placeholders resolve."""
        if self._materialized_dir is not None:
            return load_manifest(self._materialized_dir / "openproof.module.json")
        return self.discover()[0]

    def describe(self) -> AdapterDescription:
        return AdapterDescription(
            schema=ADAPTER_CONTRACT_SCHEMA,
            adapter_id="localfile",
            name="Local file inventory",
            origin="builtin",
            transports=("subprocess",),
            design_state=False,
            detail="Real, zero-dependency subprocess capability installed as "
                   f"module {LOCALFILE_MODULE_ID!r}",
        )

    def discover(self) -> Tuple[ModuleManifest, ...]:
        capability = Capability(
            name="scan",
            transport="subprocess",
            command=("{runtime.executable}", "{module.dir}/adapter.py",
                     "{subject}", "{run_dir}"),
            timeout_s=60,
            inputs=(),
            outputs=(),
            argument_names=(),
        )
        data = {
            "schema": MANIFEST_SCHEMA,
            "id": LOCALFILE_MODULE_ID,
            "name": "Local file inventory adapter",
            "version": "0.1.0",
            "kind": "out_of_process",
            "trust": "builtin",
            "checks_namespace": "ext.adapter.localfile",
            "runtime": {"executable": sys.executable, "kind": "python"},
            "capabilities": [capability.to_dict()],
            "permissions": {"fs_read": [">subject", ">run_dir"],
                            "fs_write": [">run_dir"], "network": False},
            "license": {"spdx": "Apache-2.0",
                        "copyright": "OpenProof contributors"},
        }
        manifest = manifest_from_dict(data)
        problems = validate_manifest(manifest)
        if problems:
            raise AdapterError(
                f"built-in adapter manifest is invalid: {'; '.join(problems)}")
        return (manifest,)

    def health(self) -> AdapterHealth:
        executable = sys.executable
        ok = bool(executable) and Path(executable).exists()
        return AdapterHealth(
            healthy=ok,
            detail=(f"interpreter {executable} available" if ok
                    else "no Python interpreter available"),
            design_state=False,
        )

    def invoke(self, capability: str, inputs: Mapping[str, Any], *,
               run_dir: Path, subject: Optional[Path] = None,
               **kwargs: Any) -> InvokeOutcome:
        manifest = self._invocation_manifest()
        if capability not in {c.name for c in manifest.capabilities}:
            raise AdapterError(f"module {manifest.id!r} has no capability {capability!r}")
        cap = manifest.capability(capability)
        result = adapter_mod.invoke(
            cap, manifest,
            inputs={k: Path(v) for k, v in (inputs or {}).items()},
            outputs={},
            run_dir=Path(run_dir),
            subject=Path(subject) if subject is not None else None,
            **kwargs,
        )
        return InvokeOutcome(result=result, capability=capability,
                             design_state=False)

    def materialize(self, directory: Path) -> List[Path]:
        written = super().materialize(directory)
        for module_dir in written:
            (module_dir / "adapter.py").write_text(
                _LOCALFILE_SCRIPT, encoding="utf-8")
        if written:
            self._materialized_dir = written[0]
        return written


# ---------------------------------------------------------------------------
# protocol adapter: MCP over stdio (design state, no real server)
# ---------------------------------------------------------------------------


class McpStdioAdapter(CapabilityAdapter):
    """Minimal MCP-over-stdio protocol seam -- design state only.

    The JSON-RPC framing reuses the already-present ``mcp`` module and the
    local ``adapter._StdioSession`` child process. This adapter intentionally
    never starts a real external MCP server and never contacts a network. Its
    protocol frames are validated with a mock session in unit tests; calling
    :meth:`invoke` without an injected session is refused and reported as
    design state, so no capability can be mistaken for a connected server.
    """

    def describe(self) -> AdapterDescription:
        return AdapterDescription(
            schema=ADAPTER_CONTRACT_SCHEMA,
            adapter_id="mcp_stdio",
            name="MCP stdio protocol adapter (design state)",
            origin="protocol",
            transports=("mcp_stdio",),
            design_state=True,
            detail="Design only: JSON-RPC frames align with the MCP stdio "
                   "protocol; no external MCP server is connected",
        )

    def discover(self) -> Tuple[ModuleManifest, ...]:
        capability = Capability(
            name="call",
            transport="mcp_stdio",
            command=("{runtime.executable}", "-m", "openproof.runtime.mcp"),
            timeout_s=30,
            inputs=(),
            outputs=(),
            tool="echo",
            mcp_tools=("echo",),
            argument_names=(),
        )
        data = {
            "schema": MANIFEST_SCHEMA,
            "id": MCP_MODULE_ID,
            "name": "MCP stdio adapter (design state)",
            "version": "0.1.0",
            "kind": "out_of_process",
            "trust": "builtin",
            "checks_namespace": "ext.adapter.mcp_stdio",
            "runtime": {"executable": sys.executable, "kind": "python"},
            "capabilities": [capability.to_dict()],
            "permissions": {"network": False},
            "license": {"spdx": "Apache-2.0",
                        "copyright": "OpenProof contributors"},
        }
        manifest = manifest_from_dict(data)
        problems = validate_manifest(manifest)
        if problems:
            raise AdapterError(
                f"MCP design manifest is invalid: {'; '.join(problems)}")
        return (manifest,)

    def health(self) -> AdapterHealth:
        return AdapterHealth(
            healthy=False,
            detail="design state: no real MCP server is connected; frames are "
                   "verified only with mock sessions",
            design_state=True,
        )

    # -- protocol frames (pure, no subprocess) ----------------------------
    def initialize_frame(self, request_id: int = 1) -> Dict[str, Any]:
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "method": "initialize",
            "params": {
                "protocolVersion": adapter_mod.MCP_PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": dict(adapter_mod.MCP_CLIENT_INFO),
            },
        }

    def initialized_notification(self) -> Dict[str, Any]:
        return {"jsonrpc": "2.0", "method": "notifications/initialized",
                "params": {}}

    def tool_call_frame(self, name: str, arguments: Mapping[str, Any],
                        request_id: int = 2) -> Dict[str, Any]:
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "method": "tools/call",
            "params": {"name": name, "arguments": dict(arguments)},
        }

    def handshake(self, session: Any, tool: str,
                  arguments: Mapping[str, Any]) -> Dict[str, Any]:
        """Drive the three-frame handshake over any RPC-capable session.

        ``session`` only needs ``rpc(method, params)`` and
        ``notify(method, params)``; a mock satisfies both, so the protocol is
        testable without a server. The tool result is normalized by the existing
        ``mcp.call_tool`` logic.
        """
        session.rpc("initialize", self.initialize_frame()["params"])
        session.notify("notifications/initialized", {})
        return mcp_mod.call_tool(session, tool, dict(arguments))

    def invoke(self, capability: str, inputs: Mapping[str, Any], *,
               run_dir: Path, subject: Optional[Path] = None,
               session: Any = None, **kwargs: Any) -> InvokeOutcome:
        if session is None:
            raise AdapterError(
                "MCP stdio adapter is design state only: no real server is "
                "connected; supply a mock session for protocol tests")
        manifest = self.discover()[0]
        cap = manifest.capability(capability)
        result = self.handshake(session, cap.tool or "", dict(inputs or {}))
        payload = {
            "schema": "openproof-adapter/1",
            "design_state": True,
            "tool": cap.tool,
            "result": result,
        }
        invocation = adapter_mod.InvocationResult(
            exit_code=0, stdout=json.dumps(payload, ensure_ascii=False),
            timed_out=False, killed_tree=False, duration_ms=0,
            transport="mcp_stdio",
        )
        return InvokeOutcome(result=invocation, capability=capability,
                             design_state=True)


# ---------------------------------------------------------------------------
# registry of adapters
# ---------------------------------------------------------------------------


def builtin_adapters() -> Tuple[CapabilityAdapter, ...]:
    """All adapters shipped with OpenProof, in discovery order."""
    return (LocalFileAdapter(), McpStdioAdapter())


def describe_adapters() -> List[Dict[str, Any]]:
    """JSON-ready overview; useful for docs and a future capability centre view."""
    return [a.describe().to_dict() for a in builtin_adapters()]


def health_adapters() -> List[Dict[str, Any]]:
    return [a.health().to_dict() for a in builtin_adapters()]
