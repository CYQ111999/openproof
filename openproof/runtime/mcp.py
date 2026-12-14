"""Minimal MCP client built on the official JSON-RPC wire protocol.

The official Python SDK is evaluated in ``docs/EVENT_PROTOCOL.md``: it requires
Python ≥3.11 and pulls pydantic/anyio/httpx, while OpenProof's core promises
Python ≥3.9 with zero required dependencies. This module therefore speaks the
documented MCP protocol with the standard library only, reusing the stdio
session already present in :mod:`adapter`.

Supported surface (the parts OpenProof actually needs):

* ``initialize`` + ``notifications/initialized``
* paginated ``tools/list``
* ``tools/call`` with input-schema validation
* structured text / ``structuredContent`` results

Tool annotations are treated as untrusted, per the MCP security guidance.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

class MCPError(Exception):
    """Tool discovery, validation, or invocation failed."""


def validate_arguments(schema: Dict[str, Any], arguments: Dict[str, Any]) -> None:
    """Validate the JSON-Schema subset MCP tool schemas normally use.

    Unknown keys are refused unless ``additionalProperties`` explicitly allows
    them. This is a validation gate, not a sandbox: a tool can still do what its
    server implements, which is why tools must be declared in the manifest.
    """
    if not isinstance(schema, dict):
        raise MCPError("tool inputSchema must be an object")
    if schema.get("type", "object") != "object":
        raise MCPError("tool inputSchema.type must be 'object'")
    properties = schema.get("properties") or {}
    if not isinstance(properties, dict):
        raise MCPError("tool inputSchema.properties must be an object")
    required = schema.get("required") or []
    if not isinstance(required, list):
        raise MCPError("tool inputSchema.required must be a list")
    missing = [str(name) for name in required if name not in arguments]
    if missing:
        raise MCPError(f"missing required tool argument(s): {', '.join(missing)}")

    def check_type(name: str, value: Any, spec: Dict[str, Any]) -> None:
        expected = spec.get("type")
        types = {
            "string": str, "integer": int, "number": (int, float),
            "boolean": bool, "object": dict, "array": list, "null": type(None),
        }
        if expected in types and not isinstance(value, types[expected]):
            raise MCPError(f"tool argument {name!r} must be {expected}")
        if isinstance(value, bool) and expected in ("integer", "number"):
            raise MCPError(f"tool argument {name!r} must be {expected}")
        if "enum" in spec and value not in spec["enum"]:
            raise MCPError(f"tool argument {name!r} is not an allowed value")
        if isinstance(value, str):
            if "minLength" in spec and len(value) < int(spec["minLength"]):
                raise MCPError(f"tool argument {name!r} is too short")
            if "maxLength" in spec and len(value) > int(spec["maxLength"]):
                raise MCPError(f"tool argument {name!r} is too long")

    for name, value in arguments.items():
        if name not in properties:
            if schema.get("additionalProperties") is True:
                continue
            raise MCPError(f"tool argument {name!r} is not declared by the tool")
        spec = properties[name]
        if not isinstance(spec, dict):
            raise MCPError(f"tool argument {name!r} has an invalid schema")
        check_type(str(name), value, spec)


def list_tools(session: Any) -> List[Dict[str, Any]]:
    """Paginated ``tools/list``, following ``nextCursor``."""
    tools: List[Dict[str, Any]] = []
    cursor: Optional[str] = None
    seen: set = set()
    for _ in range(20):  # bounded pagination
        params = {"cursor": cursor} if cursor else {}
        result = session.rpc("tools/list", params)
        tools.extend(t for t in (result.get("tools") or []) if isinstance(t, dict))
        cursor = result.get("nextCursor")
        if not cursor or cursor in seen:
            break
        seen.add(cursor)
    return tools


def call_tool(session: Any, tool: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
    """Validate then invoke one tool; return the normalised result."""
    tools = list_tools(session)
    definition = next((t for t in tools if t.get("name") == tool), None)
    if definition is None:
        available = ", ".join(str(t.get("name")) for t in tools) or "none"
        raise MCPError(f"tool {tool!r} is not offered by the server (has: {available})")
    validate_arguments(definition.get("inputSchema") or {}, arguments)
    result = session.rpc("tools/call", {"name": tool, "arguments": dict(arguments)})
    content = result.get("content") or []
    texts = [str(part.get("text", "")) for part in content
             if isinstance(part, dict) and part.get("type") == "text"]
    return {
        "text": "\n".join(texts),
        "structured": result.get("structuredContent"),
        "is_error": bool(result.get("isError")),
        "description": str(definition.get("description") or ""),
    }


def discovered_tools(module_id: str, *, root: Any,
                     extra_dirs: Tuple[Any, ...] = ()) -> List[Dict[str, Any]]:
    """Discover tools from a registered mcp_stdio module."""
    from . import adapter as adapter_mod
    from . import registry as registry_mod

    entry = registry_mod.get(module_id, extra_dirs=extra_dirs, root=root)
    caps = [c for c in entry.manifest.capabilities if c.transport == "mcp_stdio"]
    if not caps:
        raise MCPError(f"module {module_id!r} has no mcp_stdio capability")
    cap = caps[0]
    discovery_dir = root / "mcp-discovery"
    discovery_dir.mkdir(parents=True, exist_ok=True)
    inv = adapter_mod.build_invocation(cap, entry.manifest, inputs={}, outputs={},
                                       run_dir=discovery_dir)
    session = adapter_mod._StdioSession(inv)
    try:
        session.rpc("initialize", {
            "protocolVersion": adapter_mod.MCP_PROTOCOL_VERSION,
            "capabilities": {},
            "clientInfo": adapter_mod.MCP_CLIENT_INFO,
        }, timeout=30)
        session.notify("notifications/initialized")
        tools = list_tools(session)
    finally:
        session.close()
    allowed = set(cap.mcp_tools) | ({cap.tool} if cap.tool else set())
    return [t for t in tools if not allowed or t.get("name") in allowed]
