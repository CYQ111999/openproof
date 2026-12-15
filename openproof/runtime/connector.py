"""Connector centre v1: turn OpenProof's MCP server into a one-click invite.

A connector is a *declarative* description of how an external MCP client
(e.g. WorkBuddy) reaches OpenProof's MCP server. Following the mechanism used
by MCP-compatible products (declarative ``{command, args}`` / URL, no code
copied), :func:`invite` renders a self-describing markdown package that any
MCP-capable AI can read and apply itself:

1. natural-language instructions for the AI;
2. a **parseable** MCP config snippet (``mcpServers`` JSON fenced block);
3. the real platform address and a health-check command.

Every value in the package is derived from live runtime parameters (the Python
interpreter, the MCP module, the host/port actually in use) -- there is no
hard-coded fake address and no fabricated demo data.

:func:`verify` performs a real three-frame stdio handshake against our own
MCP server and reports ``connected`` from the observed result. A failed or
injected-broken handshake yields ``connected=False``: an unavailable connector
is never reported as connected.

Only protocol/mechanism ideas were borrowed; see OPEN-SOURCE-ADOPTION-REGISTER
§10. No third-party SDK, no cloud, no network egress from this module.
"""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Mapping, Optional, Sequence, Tuple

from . import adapter as adapter_mod
from . import mcpserver
from .manifest import TRUST_LEVELS

CONNECTOR_SCHEMA = "openproof.connector/1"
INVITE_SCHEMA = "openproof.connector-invite/1"
PORTABLE_INVITE_SCHEMA = "openproof.connector-invite-portable/1"
CONNECTOR_ID_RE = re.compile(r"^[a-z][a-z0-9_]*$")
TRANSPORTS: Tuple[str, ...] = ("stdio", "streamable_http")
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8765
_MCP_JSON_FENCE = "```json"

# Portable template values. They are strings, not paths: an importer must
# replace every one of them before the config can describe a live connection.
PLACEHOLDER_PYTHON = "${OPENPROOF_PYTHON}"
PLACEHOLDER_HOME = "${OPENPROOF_HOME}"
PLACEHOLDER_HOST = "${OPENPROOF_HOST}"
PLACEHOLDER_PORT = "${OPENPROOF_PORT}"
PLACEHOLDERS: Tuple[str, ...] = (
    PLACEHOLDER_PYTHON, PLACEHOLDER_HOME, PLACEHOLDER_HOST, PLACEHOLDER_PORT)
_PLACEHOLDER_RE = re.compile(r"\$\{[A-Z][A-Z0-9_]*\}")


class ConnectorError(ValueError):
    """A connector declaration or invite request is invalid."""


@dataclass(frozen=True)
class ConnectorSpec:
    """Declarative connection recipe; trust reuses ``manifest.TRUST_LEVELS``."""

    schema: str
    connector_id: str
    name: str
    transports: Tuple[str, ...]
    trust: str
    command_template: Tuple[str, ...]
    required_params: Tuple[str, ...]
    capability_map: Mapping[str, str]
    description: str
    homepage: str = ""

    def __post_init__(self) -> None:
        if self.schema != CONNECTOR_SCHEMA:
            raise ConnectorError(f"unsupported connector schema {self.schema!r}")
        if not CONNECTOR_ID_RE.match(self.connector_id or ""):
            raise ConnectorError(f"invalid connector id {self.connector_id!r}")
        if not self.name.strip():
            raise ConnectorError("connector name is required")
        if not self.transports or any(t not in TRANSPORTS for t in self.transports):
            raise ConnectorError(f"invalid transports {self.transports!r}")
        if self.trust not in TRUST_LEVELS:
            raise ConnectorError(f"trust must be one of {TRUST_LEVELS}, got {self.trust!r}")
        if not self.command_template:
            raise ConnectorError("command_template is required")
        if not dict(self.capability_map):
            raise ConnectorError("capability_map must map at least one tool")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": self.schema,
            "connector_id": self.connector_id,
            "name": self.name,
            "transports": list(self.transports),
            "trust": self.trust,
            "command_template": list(self.command_template),
            "required_params": list(self.required_params),
            "capability_map": dict(self.capability_map),
            "description": self.description,
            "homepage": self.homepage,
            "demo": False,
        }


# Declarative workbuddy sample. The command points at OpenProof's own MCP
# server; it is a template resolved from live runtime parameters at invite time.
WORKBUDDY = ConnectorSpec(
    schema=CONNECTOR_SCHEMA,
    connector_id="workbuddy",
    name="WorkBuddy",
    transports=("stdio", "streamable_http"),
    trust="builtin",
    command_template=("{python}", "-m", "openproof.runtime.mcpserver",
                      "--transport", "stdio"),
    required_params=("python", "openproof_home"),
    capability_map={mcpserver.MCP_TOOL_SCAN: "verify.builtin.scan"},
    description=(
        "WorkBuddy is an MCP-capable AI client. Generate an invite package, "
        "send it to WorkBuddy, and it adds OpenProof as an MCP server itself."
    ),
    homepage="https://workbuddy.cn",
)


def builtin_connectors() -> Tuple[ConnectorSpec, ...]:
    return (WORKBUDDY,)


def get_connector(connector_id: str) -> ConnectorSpec:
    for spec in builtin_connectors():
        if spec.connector_id == connector_id:
            return spec
    raise ConnectorError(f"unknown connector: {connector_id}")


def list_connectors() -> Dict[str, Any]:
    return {
        "schema": CONNECTOR_SCHEMA,
        "connectors": [s.to_dict() for s in builtin_connectors()],
        "demo": False,
    }


# ---------------------------------------------------------------------------
# invite package: real parameters -> self-describing markdown
# ---------------------------------------------------------------------------


def _connection_parameters(root: Path, *, host: str, port: int,
                           transport: str, portable: bool = False) -> Dict[str, Any]:
    """Resolve an MCP config fragment from live values or explicit placeholders."""
    root = Path(root)
    if transport not in TRANSPORTS:
        raise ConnectorError(f"invalid transport {transport!r}")
    if transport == "stdio":
        python = PLACEHOLDER_PYTHON if portable else sys.executable
        argv = [token.format(python=python) for token in WORKBUDDY.command_template]
        home = PLACEHOLDER_HOME if portable else str(root)
        config = {
            "mcpServers": {
                "openproof": {
                    "command": argv[0],
                    "args": list(argv[1:]),
                    "env": {"OPENPROOF_HOME": home},
                },
            },
        }
    else:
        address = (f"{PLACEHOLDER_HOST}:{PLACEHOLDER_PORT}" if portable
                   else f"{host}:{port}")
        config = {
            "mcpServers": {
                "openproof": {
                    "url": f"http://{address}/api/mcp",
                    "transport": "streamable_http",
                },
            },
        }
    return config


def build_mcp_config(connector_id: str, *, root: Path, host: str = DEFAULT_HOST,
                     port: int = DEFAULT_PORT, transport: str = "stdio",
                     portable: bool = False) -> Dict[str, Any]:
    """Public entry: a parseable MCP config (live values or template values)."""
    get_connector(connector_id)  # validate id even though the sample is shared
    return _connection_parameters(root, host=host, port=port, transport=transport,
                                  portable=portable)


def extract_mcp_config(content: str) -> Dict[str, Any]:
    """Parse the ``mcpServers`` JSON block back out of an invite package."""
    lines = content.splitlines()
    for index, line in enumerate(lines):
        if line.strip() == _MCP_JSON_FENCE:
            block: list = []
            for follow in lines[index + 1:]:
                if follow.strip() == "```":
                    break
                block.append(follow)
            try:
                parsed = json.loads("\n".join(block))
            except ValueError as exc:
                raise ConnectorError(f"invite MCP config is not valid JSON: {exc}") from exc
            if not isinstance(parsed, dict) or "mcpServers" not in parsed:
                raise ConnectorError("invite MCP config has no mcpServers key")
            return parsed
    raise ConnectorError("invite package has no MCP config block")


def _portable_content(spec: ConnectorSpec, *, root: Path, host: str,
                      port: int, transport: str,
                      configs: Mapping[str, Dict[str, Any]]) -> str:
    """Render a template package: placeholders in config, measured values as hints."""
    tools = ", ".join(sorted(spec.capability_map))
    return "\n".join([
        f"# OpenProof 可移植连接模板 · {spec.name}",
        "",
        "## 状态",
        "",
        "这是**模板版**：下面的 mcpServers 配置含占位符，不是真实连接，也不是验证回执。",
        "必须先替换全部占位符，再在 WorkBuddy 中导入；verify 只对替换后的真实连接生效。",
        "",
        "## 字段来源",
        "",
        f"- 生成机实测（仅供参照，换机后必须确认）：host={host}，port={port}，"
        f"health=http://{host}:{port}/api/health，"
        f"protocol={mcpserver.PROTOCOL_VERSION}，tools={tools}。",
        f"- 生成机 Python（仅参照，勿照抄）：{sys.executable}。",
        f"- 生成机 OPENPROOF_HOME（仅参照，勿照抄）：{root}。",
        "- 需用户确认并替换：`${OPENPROOF_PYTHON}`（本机 python 可执行文件），"
        "`${OPENPROOF_HOME}`（本机 OpenProof 数据目录），"
        "`${OPENPROOF_HOST}`（通常为 127.0.0.1），`${OPENPROOF_PORT}`（工作台实际端口）。",
        "- 本机探测命令：`python -c \"import sys; print(sys.executable)\"`；"
        "数据目录见 start.bat 输出或环境变量 OPENPROOF_HOME。",
        "",
        "## 给 AI 的指令",
        "",
        "先把全部 `${...}` 占位符替换为真实值，再把对应传输的 mcpServers 加入配置；"
        "调用 initialize、tools/list 和一次 tools/call 验证。"
        "模板本身不表示已导入、不表示已验证；OpenProof 只返回真实裁决与证据，不会给出预设 PASS。",
        "",
        "## stdio 模板",
        "",
        _MCP_JSON_FENCE,
        json.dumps(configs["stdio"], ensure_ascii=False, indent=2),
        "```",
        "",
        "## streamable_http 模板",
        "",
        _MCP_JSON_FENCE,
        json.dumps(configs["streamable_http"], ensure_ascii=False, indent=2),
        "```",
        "",
        f"当前查看的传输：{transport}。两路模板同时给出，任选一路导入即可。",
        "",
        "隐私边界：连接器中心只展示 MCP 握手元数据与工具调用证据，不存聊天正文。",
        "",
    ])


def invite(connector_id: str, *, root: Path, host: str = DEFAULT_HOST,
           port: int = DEFAULT_PORT, transport: str = "stdio",
           output: Optional[Any] = None, portable: bool = False) -> Dict[str, Any]:
    """Generate a connection package from real parameters, or a portable template."""
    spec = get_connector(connector_id)
    if transport not in spec.transports:
        raise ConnectorError(
            f"connector {connector_id!r} does not support transport {transport!r}")
    root = Path(root)
    config = _connection_parameters(root, host=host, port=port, transport=transport,
                                    portable=portable)
    config_json = json.dumps(config, ensure_ascii=False, indent=2)
    health_url = f"http://{host}:{port}/api/health"
    platform_url = f"http://{host}:{port}/"
    tools = ", ".join(sorted(spec.capability_map))
    if portable:
        configs = {
            name: _connection_parameters(root, host=host, port=port,
                                         transport=name, portable=True)
            for name in TRANSPORTS
        }
        content = _portable_content(spec, root=root, host=host, port=int(port),
                                    transport=transport, configs=configs)
    else:
        content = "\n".join([
            f"# OpenProof 连接包 · {spec.name}",
            "",
            "## 给 AI 的指令",
            "",
            "请把以下 MCP server 加入你的配置并连接；然后调用 tools/list 确认可用工具，",
            "在需要验证代码时用 tools/call 调用它。OpenProof 会返回真实裁决与证据，",
            "不会给出预设的 PASS。",
            "",
            "## MCP 配置（可直接加入你的 mcpServers）",
            "",
            _MCP_JSON_FENCE,
            config_json,
            "```",
            "",
            "## 平台地址与健康检查",
            "",
            f"- 平台首页：{platform_url}",
            f"- 健康检查：GET {health_url}（返回 HTTP 200 且 `ok: true` 即已连接）",
            f"- 可用工具：{tools}",
            f"- MCP 协议版本：{mcpserver.PROTOCOL_VERSION}",
            "",
            "本连接包由 OpenProof 依据当前运行参数生成，不含示例数据或虚构地址。",
            "",
        ])
    payload: Dict[str, Any] = {
        "schema": PORTABLE_INVITE_SCHEMA if portable else INVITE_SCHEMA,
        "connector_id": connector_id,
        "name": spec.name,
        "transport": transport,
        "variant": "portable" if portable else "exact",
        "portable": portable,
        "trust": spec.trust,
        "host": host,
        "port": int(port),
        "platform_url": platform_url,
        "health_url": health_url,
        "mcp_config": config,
        "content": content,
        "demo": False,
    }
    if portable:
        payload["mcp_configs"] = configs
        payload["placeholders"] = list(PLACEHOLDERS)
    if output is not None:
        target = Path(output).expanduser()
        suffix = "-invite-portable.md" if portable else "-invite.md"
        if target.is_dir():
            target = target / f"openproof-{connector_id}{suffix}"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        payload["output_path"] = str(target)
    return payload


# ---------------------------------------------------------------------------
# verify: real handshake, never a fake success
# ---------------------------------------------------------------------------


class _HttpSession:
    """Minimal Streamable-HTTP JSON-RPC peer built on the standard library."""

    def __init__(self, base_url: str, *, timeout: float = 10.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.session_id = ""

    def _request(self, method: str, path: str,
                 payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        data = None if payload is None else json.dumps(payload).encode("utf-8")
        headers = {"Accept": "application/json"}
        if data is not None:
            headers["Content-Type"] = "application/json"
        if self.session_id:
            headers["Mcp-Session-Id"] = self.session_id
        request = urllib.request.Request(
            self.base_url + path, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                status = int(response.status)
                raw = response.read()
                announced = response.headers.get("Mcp-Session-Id")
                if announced:
                    self.session_id = str(announced)
        except (urllib.error.URLError, OSError, ValueError) as exc:
            raise RuntimeError(f"{method} {path} failed: {exc}") from exc
        if status != 200:
            raise RuntimeError(f"{method} {path} returned HTTP {status}")
        try:
            parsed = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError) as exc:
            raise RuntimeError(f"{method} {path} returned invalid JSON") from exc
        if not isinstance(parsed, dict):
            raise RuntimeError(f"{method} {path} returned a non-object body")
        return parsed

    def get(self, path: str) -> Dict[str, Any]:
        return self._request("GET", path)

    def rpc(self, method: str, params: Mapping[str, Any]) -> Dict[str, Any]:
        response = self._request("POST", "/api/mcp", {
            "jsonrpc": "2.0", "id": 1, "method": method, "params": dict(params),
        })
        if "error" in response:
            error = response.get("error")
            message = error.get("message") if isinstance(error, dict) else error
            raise RuntimeError(f"{method} rejected: {message}")
        result = response.get("result") or {}
        return result if isinstance(result, dict) else {}

    def notify(self, method: str, params: Mapping[str, Any]) -> None:
        self._request("POST", "/api/mcp", {
            "jsonrpc": "2.0", "method": method, "params": dict(params),
        })

    def close(self) -> None:
        return None


def verify(root: Path, *, transport: str = "stdio",
           host: str = DEFAULT_HOST, port: int = DEFAULT_PORT,
           session: Any = None) -> Dict[str, Any]:
    """Handshake with OpenProof's MCP server and report the observed state.

    ``stdio`` launches a real child server; ``streamable_http`` performs a real
    ``initialize`` + ``tools/list`` exchange against ``/api/mcp`` and optionally
    reads ``/api/health``. ``session`` is injectable so tests can simulate an
    unreachable/broken peer; a failed handshake returns ``connected=False``.
    """
    if transport not in TRANSPORTS:
        raise ConnectorError(f"invalid transport {transport!r}")
    if any(_PLACEHOLDER_RE.search(str(value)) for value in (root, host, port)):
        return {
            "schema": "openproof.connector-verify/1",
            "transport": transport,
            "connected": False,
            "protocol_version": None,
            "tools": [],
            "health_ok": None,
            "reason": "portable template placeholders are not a live connection; fill them first",
            "demo": False,
        }
    try:
        port = int(port)
    except (TypeError, ValueError) as exc:
        raise ConnectorError("port must be an integer") from exc
    if port < 1 or port > 65535:
        raise ConnectorError(f"port out of range: {port}")

    root = Path(root)
    owns = False
    if session is None:
        if transport == "stdio":
            session = adapter_mod._StdioSession(mcpserver.stdio_invocation(root))
        else:
            session = _HttpSession(f"http://{host}:{port}")
        owns = True
    try:
        init = session.rpc("initialize", {
            "protocolVersion": mcpserver.PROTOCOL_VERSION,
            "capabilities": {},
            "clientInfo": dict(adapter_mod.MCP_CLIENT_INFO),
        })
        session.notify("notifications/initialized", {})
        listed = session.rpc("tools/list", {})
        tools = [str(t.get("name")) for t in (listed.get("tools") or [])
                 if isinstance(t, dict)]
        version_ok = bool(init) and "protocolVersion" in init
        tool_ok = bool(tools)
        connected = bool(version_ok and tool_ok)
        reason = "" if connected else "handshake did not return a protocol version and tools"

        health_ok: Optional[bool] = None
        if transport == "streamable_http" and hasattr(session, "get"):
            try:
                health = session.get("/api/health")
                health_ok = bool(health.get("ok")) if isinstance(health, dict) else False
            except Exception:  # noqa: BLE001 - health is an optional signal
                health_ok = None

        return {
            "schema": "openproof.connector-verify/1",
            "transport": transport,
            "connected": connected,
            "protocol_version": str(init.get("protocolVersion")) if init else None,
            "tools": tools,
            "health_ok": health_ok,
            "reason": reason,
            "demo": False,
        }
    except Exception as exc:  # noqa: BLE001 - a broken peer is not a success
        return {
            "schema": "openproof.connector-verify/1",
            "transport": transport,
            "connected": False,
            "protocol_version": None,
            "tools": [],
            "health_ok": None,
            "reason": f"{type(exc).__name__}: {exc}",
            "demo": False,
        }
    finally:
        if owns:
            try:
                session.close()
            except Exception:  # noqa: BLE001 - best effort cleanup
                pass
