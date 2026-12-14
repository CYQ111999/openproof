"""Module manifests: the only thing OpenProof reads before running a module.

A manifest is data, not code. ``load_manifest`` parses JSON; nothing in this
module imports or executes anything found in a module directory. That is the
whole point: a third-party module is an external process with a declared
interface, so a malicious or broken module cannot run inside our process.

Validation is rule-numbered. Every failure string starts with ``E-xx`` so a
user (and a test) can point at exactly one rule instead of "invalid manifest".
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

MANIFEST_SCHEMA = "openproof.module/1"
MANIFEST_FILENAME = "openproof.module.json"

MODULE_ID_RE = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$")
CAPABILITY_NAME_RE = re.compile(r"^[a-z][a-z0-9_]*$")
PLACEHOLDER_RE = re.compile(r"\{([A-Za-z0-9_.]+)\}")

KINDS: Tuple[str, ...] = ("out_of_process", "in_process_core")
TRUST_LEVELS: Tuple[str, ...] = ("builtin", "reviewed", "community", "untrusted")
TRANSPORTS: Tuple[str, ...] = ("subprocess", "mcp_stdio", "http")
HTTP_METHODS: Tuple[str, ...] = ("GET", "POST", "PUT", "DELETE")

# Only these placeholders may appear in a command line. Anything else means the
# manifest is trying to interpolate something we did not offer it.
FIXED_PLACEHOLDERS = frozenset({"runtime.executable", "subject", "run_dir",
                               "module.dir"})

MAX_TIMEOUT_S = 3600
MAX_ID_LEN = 64


class ManifestError(Exception):
    """A manifest could not be read or parsed as JSON."""


@dataclass(frozen=True)
class Capability:
    name: str
    transport: str
    command: Tuple[str, ...]
    timeout_s: int
    inputs: Tuple[str, ...]
    outputs: Tuple[str, ...]
    network_hosts: Tuple[str, ...] = ()
    writes_workspace: bool = False
    tool: Optional[str] = None          # mcp_stdio: tool name
    url: Optional[str] = None           # http: endpoint
    entrypoint: Optional[str] = None    # in_process: "module:function"
    # External-process arguments are declared, not arbitrary: a node can only
    # set values whose names appear here. HTTP nodes use the same names as
    # query parameters / JSON fields.
    argument_names: Tuple[str, ...] = ()
    http_method: str = "POST"
    http_headers: Tuple[str, ...] = ()
    mcp_tools: Tuple[str, ...] = ()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "transport": self.transport,
            "command": list(self.command),
            "timeout_s": self.timeout_s,
            "inputs": list(self.inputs),
            "outputs": list(self.outputs),
            "network_hosts": list(self.network_hosts),
            "writes_workspace": self.writes_workspace,
            "tool": self.tool,
            "url": self.url,
            "entrypoint": self.entrypoint,
            "argument_names": list(self.argument_names),
            "http_method": self.http_method,
            "http_headers": list(self.http_headers),
            "mcp_tools": list(self.mcp_tools),
        }


@dataclass(frozen=True)
class ModuleManifest:
    schema: str
    id: str
    name: str
    version: str
    kind: str
    trust: str
    checks_namespace: str
    runtime: Dict[str, Any]
    capabilities: Tuple[Capability, ...]
    permissions: Dict[str, Any]
    license: Dict[str, Any]
    source_path: Optional[Path] = None
    raw: Optional[Dict[str, Any]] = None

    def capability(self, name: str) -> Capability:
        for cap in self.capabilities:
            if cap.name == name:
                return cap
        raise KeyError(f"module {self.id!r} has no capability {name!r}")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": self.schema,
            "id": self.id,
            "name": self.name,
            "version": self.version,
            "kind": self.kind,
            "trust": self.trust,
            "checks_namespace": self.checks_namespace,
            "runtime": dict(self.runtime),
            "capabilities": [c.to_dict() for c in self.capabilities],
            "permissions": dict(self.permissions),
            "license": dict(self.license),
        }


def _as_tuple(value: Any) -> Tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, str):
        return (value,)
    if isinstance(value, (list, tuple)):
        return tuple(str(v) for v in value)
    raise ManifestError(f"expected a list of strings, got {type(value).__name__}")


def _parse_capability(raw: Dict[str, Any]) -> Capability:
    return Capability(
        name=str(raw.get("name", "")),
        transport=str(raw.get("transport", "")),
        command=_as_tuple(raw.get("command")),
        timeout_s=int(raw.get("timeout_s") or 0),
        inputs=_as_tuple(raw.get("inputs")),
        outputs=_as_tuple(raw.get("outputs")),
        network_hosts=_as_tuple(raw.get("network_hosts")),
        writes_workspace=bool(raw.get("writes_workspace", False)),
        tool=raw.get("tool"),
        url=raw.get("url"),
        entrypoint=raw.get("entrypoint"),
        argument_names=_as_tuple(raw.get("argument_names")),
        http_method=str(raw.get("http_method") or "POST").upper(),
        http_headers=_as_tuple(raw.get("http_headers")),
        mcp_tools=_as_tuple(raw.get("mcp_tools")),
    )


def manifest_from_dict(data: Dict[str, Any], *, source_path: Path = None) -> ModuleManifest:
    """Build a manifest object from already-parsed JSON (no validation)."""
    if not isinstance(data, dict):
        raise ManifestError("manifest root must be a JSON object")
    caps_raw = data.get("capabilities") or []
    if not isinstance(caps_raw, list):
        raise ManifestError("capabilities must be a list")
    try:
        caps = tuple(_parse_capability(c) for c in caps_raw if isinstance(c, dict))
    except (TypeError, ValueError) as exc:
        raise ManifestError(f"capability field has a wrong type: {exc}") from exc
    return ModuleManifest(
        schema=str(data.get("schema", "")),
        id=str(data.get("id", "")),
        name=str(data.get("name", "")),
        version=str(data.get("version", "")),
        kind=str(data.get("kind", "")),
        trust=str(data.get("trust", "")),
        checks_namespace=str(data.get("checks_namespace", "")),
        runtime=dict(data.get("runtime") or {}),
        capabilities=caps,
        permissions=dict(data.get("permissions") or {}),
        license=dict(data.get("license") or {}),
        source_path=source_path,
        raw=data,
    )


def load_manifest(path: Path) -> ModuleManifest:
    """Read and parse a manifest file. Raises :class:`ManifestError`."""
    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ManifestError(f"cannot read manifest: {exc}") from exc
    try:
        data = json.loads(text)
    except ValueError as exc:
        raise ManifestError(f"manifest is not valid JSON: {exc}") from exc
    return manifest_from_dict(data, source_path=path)


def _placeholder_problems(cap: Capability) -> List[str]:
    problems: List[str] = []
    for token in cap.command:
        for name in PLACEHOLDER_RE.findall(token):
            if name in FIXED_PLACEHOLDERS:
                continue
            head, _, tail = name.partition(".")
            if head == "input":
                if tail not in cap.inputs:
                    problems.append(
                        f"E-09 {cap.name}: placeholder {{{name}}} is not declared in inputs"
                    )
                continue
            if head == "out":
                if tail not in cap.outputs:
                    problems.append(
                        f"E-09 {cap.name}: placeholder {{{name}}} is not declared in outputs"
                    )
                continue
            if head == "arg":
                if tail not in cap.argument_names:
                    problems.append(
                        f"E-09 {cap.name}: placeholder {{{name}}} is not declared in argument_names"
                    )
                continue
            problems.append(f"E-09 {cap.name}: placeholder {{{name}}} is not allowed")
    return problems


def validate_manifest(m: ModuleManifest, *, allow_in_process: bool = False) -> List[str]:
    """Return a list of problems. An empty list means the manifest is usable.

    ``allow_in_process`` is passed only by the code that constructs the built-in
    module manifests in ``openproof.runtime.builtin``. A manifest read from disk
    can never set it, which is what keeps ``in_process_core`` from meaning "any
    downloaded JSON may ask to run inside our process".
    """
    problems: List[str] = []

    if m.schema != MANIFEST_SCHEMA:
        problems.append(f"E-01 schema must be {MANIFEST_SCHEMA!r}, got {m.schema!r}")

    if not MODULE_ID_RE.match(m.id or ""):
        problems.append(
            f"E-02 id {m.id!r} must match dotted lower_snake (e.g. review.pr_agent)"
        )
    elif len(m.id) > MAX_ID_LEN:
        problems.append(f"E-02 id is longer than {MAX_ID_LEN} characters")

    if not m.name.strip():
        problems.append("E-03 name is required")
    if not m.version.strip():
        problems.append("E-03 version is required")

    if m.checks_namespace != f"ext.{m.id}":
        problems.append(
            f"E-04 checks_namespace must be {('ext.' + m.id)!r}, got {m.checks_namespace!r}"
        )

    if m.kind not in KINDS:
        problems.append(f"E-05 kind must be one of {KINDS}, got {m.kind!r}")
    elif m.kind == "in_process_core" and not allow_in_process:
        problems.append(
            "E-12 in_process_core is reserved for code shipped inside this "
            "package; a manifest read from disk cannot declare it"
        )
    if m.trust not in TRUST_LEVELS:
        problems.append(f"E-05 trust must be one of {TRUST_LEVELS}, got {m.trust!r}")

    if m.kind == "out_of_process" and not m.capabilities:
        problems.append("E-06 an out_of_process module must declare at least one capability")

    in_process = m.kind == "in_process_core"
    allowed_transports = ("in_process",) if in_process else TRANSPORTS

    seen = set()
    for cap in m.capabilities:
        if not CAPABILITY_NAME_RE.match(cap.name or ""):
            problems.append(f"E-07 capability name {cap.name!r} must be lower_snake")
        if cap.name in seen:
            problems.append(f"E-07 duplicate capability name {cap.name!r}")
        seen.add(cap.name)

        if cap.transport not in allowed_transports:
            problems.append(
                f"E-08 {cap.name}: transport must be one of {allowed_transports}, "
                f"got {cap.transport!r}"
            )
        if not isinstance(cap.timeout_s, int) or not (0 < cap.timeout_s <= MAX_TIMEOUT_S):
            problems.append(
                f"E-08 {cap.name}: timeout_s must be 1..{MAX_TIMEOUT_S}, got {cap.timeout_s!r}"
            )
        if in_process:
            if not cap.entrypoint or ":" not in str(cap.entrypoint):
                problems.append(
                    f"E-08 {cap.name}: in_process requires entrypoint 'module:function'"
                )
            if cap.command:
                problems.append(
                    f"E-08 {cap.name}: in_process must not declare a command"
                )
            continue
        if cap.transport in ("subprocess", "mcp_stdio") and not cap.command:
            problems.append(f"E-08 {cap.name}: {cap.transport} requires a command")
        if cap.transport == "http" and not (cap.url or cap.command):
            problems.append(f"E-08 {cap.name}: http requires a url or a command")
        if cap.transport == "mcp_stdio":
            if not cap.tool and not cap.mcp_tools:
                problems.append(f"E-08 {cap.name}: mcp_stdio requires a tool name")
            if cap.tool and cap.mcp_tools and cap.tool not in cap.mcp_tools:
                problems.append(f"E-08 {cap.name}: tool must be listed in mcp_tools")
            if any(not CAPABILITY_NAME_RE.match(name) for name in cap.mcp_tools):
                problems.append(f"E-08 {cap.name}: mcp_tools must be lower_snake")
        if cap.http_method not in HTTP_METHODS:
            problems.append(f"E-08 {cap.name}: unsupported http_method {cap.http_method!r}")
        if len(cap.argument_names) != len(set(cap.argument_names)):
            problems.append(f"E-08 {cap.name}: duplicate argument_names")
        if any(not CAPABILITY_NAME_RE.match(name) for name in cap.argument_names):
            problems.append(f"E-08 {cap.name}: argument_names must be lower_snake")

        problems.extend(_placeholder_problems(cap))

    writes = m.permissions.get("fs_write")
    if writes is not None:
        allowed = {">run_dir"}
        for value in _as_tuple(writes):
            if value not in allowed:
                problems.append(
                    f"E-10 permissions.fs_write may only contain {sorted(allowed)}, got {value!r}"
                )
        if any(c.writes_workspace for c in m.capabilities):
            problems.append("E-10 writes_workspace=true is not allowed in v1")

    spdx = str(m.license.get("spdx") or "").strip()
    if not spdx:
        problems.append("E-11 license.spdx is required (use NOASSERTION if unknown)")

    return problems


def validate_path(path: Path) -> Tuple[Optional[ModuleManifest], List[str]]:
    """Convenience: load + validate. Returns ``(manifest, problems)``."""
    try:
        m = load_manifest(path)
    except ManifestError as exc:
        return None, [f"E-00 {exc}"]
    return m, validate_manifest(m)
