"""Connector centre v1: MCP server + invite package tests.

Everything here runs against real modules: the MCP frames go through the same
``dispatch`` used by stdio and HTTP, tool calls execute a real scan through
goalrun -> workflow -> verdict, and the stdio transport is exercised with a
real child process. The only mock is a deliberately broken peer, which must
*never* be reported as connected.
"""

from __future__ import annotations

import http.client
import json
import threading
from pathlib import Path

import pytest

from openproof.runtime import connector, mcpserver, webapi
from openproof.runtime.evidence import EvidenceStore
from openproof.runtime.manifest import TRUST_LEVELS
from openproof.runtime.taskstore import find_task_directory


# ---------------------------------------------------------------------------
# fixtures
# ---------------------------------------------------------------------------

@pytest.fixture()
def home(tmp_path, monkeypatch):
    root = tmp_path / "home"
    root.mkdir()
    monkeypatch.setenv("OPENPROOF_HOME", str(root))
    monkeypatch.delenv("OPENPROOF_MODULES_DIR", raising=False)
    return root


@pytest.fixture()
def subject(tmp_path):
    target = tmp_path / "subject"
    target.mkdir()
    (target / "app.py").write_text(
        "# TODO: verify me\nprint('hello')\n", encoding="utf-8")
    return target


@pytest.fixture()
def server(home, monkeypatch, tmp_path):
    monkeypatch.setattr(webapi, "STATIC_ROOT", tmp_path / "static")
    instance = webapi.WorkbenchServer(("127.0.0.1", 0), root=home, quiet=True)
    thread = threading.Thread(target=instance.serve_forever,
                              kwargs={"poll_interval": 0.05}, daemon=True)
    thread.start()
    try:
        yield instance
    finally:
        instance.shutdown()
        instance.server_close()
        thread.join(timeout=5)


def _rpc(frame):
    return json.dumps({"jsonrpc": "2.0", **frame})


def _post(server, path, payload):
    host, port = server.server_address[:2]
    body = json.dumps(payload)
    conn = http.client.HTTPConnection(host, port, timeout=20)
    conn.request("POST", path, body=body,
                 headers={"Content-Type": "application/json", "Host": f"{host}:{port}"})
    response = conn.getresponse()
    raw = response.read()
    conn.close()
    return response.status, json.loads(raw) if raw else None


def _get(server, path):
    host, port = server.server_address[:2]
    conn = http.client.HTTPConnection(host, port, timeout=20)
    conn.request("GET", path, headers={"Host": f"{host}:{port}"})
    response = conn.getresponse()
    raw = response.read()
    conn.close()
    return response.status, json.loads(raw) if raw else None


# ---------------------------------------------------------------------------
# ConnectorSpec contract + builtin sample
# ---------------------------------------------------------------------------

def test_connector_spec_contract_and_workbuddy_sample():
    specs = connector.builtin_connectors()
    assert [s.connector_id for s in specs] == ["workbuddy"]
    workbuddy = connector.get_connector("workbuddy")
    assert workbuddy.trust in TRUST_LEVELS
    assert set(workbuddy.transports) <= set(connector.TRANSPORTS)
    assert workbuddy.schema == connector.CONNECTOR_SCHEMA
    as_dict = workbuddy.to_dict()
    assert as_dict["demo"] is False
    assert mcpserver.MCP_TOOL_SCAN in as_dict["capability_map"]

    with pytest.raises(connector.ConnectorError):
        connector.get_connector("no-such-connector")
    with pytest.raises(connector.ConnectorError):
        connector.ConnectorSpec(
            schema=connector.CONNECTOR_SCHEMA, connector_id="Bad-ID",
            name=workbuddy.name, transports=workbuddy.transports,
            trust=workbuddy.trust, command_template=workbuddy.command_template,
            required_params=workbuddy.required_params,
            capability_map=workbuddy.capability_map,
            description=workbuddy.description,
        )


def test_list_connectors_endpoint_has_no_demo(server):
    status, payload = _get(server, "/api/connectors")
    assert status == 200
    assert payload["demo"] is False
    assert payload["connectors"][0]["connector_id"] == "workbuddy"


# ---------------------------------------------------------------------------
# Invite package: real params + parseable MCP config
# ---------------------------------------------------------------------------

def test_invite_has_real_address_and_parseable_mcp_config(home, tmp_path):
    pkg = connector.invite(
        "workbuddy", root=home, host="127.0.0.1", port=8799,
        transport="stdio", output=tmp_path / "invite.md",
    )
    assert pkg["health_url"] == "http://127.0.0.1:8799/api/health"
    assert pkg["platform_url"] == "http://127.0.0.1:8799/"
    assert pkg["demo"] is False
    written = Path(pkg["output_path"])
    assert written.is_file()
    assert written.read_text(encoding="utf-8") == pkg["content"]

    parsed = connector.extract_mcp_config(pkg["content"])
    server_cfg = parsed["mcpServers"]["openproof"]
    assert server_cfg["command"]
    assert "openproof.runtime.mcpserver" in server_cfg["args"]
    assert server_cfg["env"]["OPENPROOF_HOME"] == str(home)


def test_invite_http_transport_uses_real_url(home):
    pkg = connector.invite("workbuddy", root=home, host="127.0.0.1",
                           port=8780, transport="streamable_http")
    cfg = connector.extract_mcp_config(pkg["content"])["mcpServers"]["openproof"]
    assert cfg["url"] == "http://127.0.0.1:8780/api/mcp"
    assert cfg["transport"] == "streamable_http"


def test_invite_bad_transport_refused(home):
    with pytest.raises(connector.ConnectorError):
        connector.invite("workbuddy", root=home, transport="carrier_pigeon")


def test_connector_invite_endpoint_uses_actual_request_port(server):
    actual_port = server.server_address[1]
    status, payload = _post(server, "/api/connectors/invite", {
        "connector_id": "workbuddy", "transport": "streamable_http",
    })
    assert status == 201
    assert payload["port"] == actual_port
    assert payload["platform_url"] == f"http://127.0.0.1:{actual_port}/"
    assert payload["health_url"] == f"http://127.0.0.1:{actual_port}/api/health"
    cfg = connector.extract_mcp_config(payload["content"])["mcpServers"]["openproof"]
    assert cfg["url"] == f"http://127.0.0.1:{actual_port}/api/mcp"
    assert "mcpServers" in connector.extract_mcp_config(payload["content"])

    status, rejected = _post(server, "/api/connectors/invite", {
        "connector_id": "workbuddy", "port": actual_port + 1,
    })
    assert status == 400
    assert rejected["error"]["code"] == "port_mismatch"
    assert "actual_port" not in json.dumps(rejected)


# ---------------------------------------------------------------------------
# MCP three-frame handshake (in-process dispatch, shared by both transports)
# ---------------------------------------------------------------------------

def test_mcp_initialize_and_tools_list_frames(home):
    init = mcpserver.dispatch(
        home, {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    assert init["result"]["protocolVersion"] == mcpserver.PROTOCOL_VERSION
    assert init["result"]["serverInfo"]["name"] == mcpserver.SERVER_NAME
    assert mcpserver.dispatch(
        home, {"jsonrpc": "2.0", "method": "notifications/initialized"}) is None
    listed = mcpserver.dispatch(
        home, {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
    assert [t["name"] for t in listed["result"]["tools"]] == [mcpserver.MCP_TOOL_SCAN]
    schema = listed["result"]["tools"][0]["inputSchema"]
    assert schema["required"] == ["subject"]


def test_mcp_tools_call_produces_real_verdict_and_evidence(home, subject):
    response = mcpserver.dispatch(home, {
        "jsonrpc": "2.0", "id": 3, "method": "tools/call",
        "params": {"name": mcpserver.MCP_TOOL_SCAN,
                   "arguments": {"subject": str(subject)}},
    })
    result = response["result"]
    assert result["isError"] is False
    structured = result["structuredContent"]
    assert structured["demo"] is False
    assert structured["verdict"] in ("PASS", "WARNING", "FAIL", "SKIPPED")
    assert structured["capability"] == "verify.builtin.scan"
    assert structured["task_id"] and structured["evidence_ids"]
    # evidence is real: persisted, hashed, verifiable
    directory = find_task_directory(structured["task_id"], home)
    store = EvidenceStore(directory)
    for eid in structured["evidence_ids"]:
        assert store.get(eid) is not None
        assert store.verify_object(eid) is True


def test_mcp_bad_path_and_unknown_tool_refused(home, tmp_path):
    bad_path = mcpserver.dispatch(home, {
        "jsonrpc": "2.0", "id": 4, "method": "tools/call",
        "params": {"name": mcpserver.MCP_TOOL_SCAN,
                   "arguments": {"subject": str(tmp_path / "missing")}},
    })
    assert bad_path["result"]["isError"] is True

    unknown = mcpserver.dispatch(home, {
        "jsonrpc": "2.0", "id": 5, "method": "tools/call",
        "params": {"name": "evil_tool", "arguments": {}},
    })
    assert unknown["result"]["isError"] is True
    assert "not exposed" in unknown["result"]["content"][0]["text"]

    bad_method = mcpserver.dispatch(home, {
        "jsonrpc": "2.0", "id": 6, "method": "admin/reboot", "params": {},
    })
    assert bad_method["error"]["code"] == -32601


def test_mcp_unknown_argument_refused(home, subject):
    response = mcpserver.dispatch(home, {
        "jsonrpc": "2.0", "id": 7, "method": "tools/call",
        "params": {"name": mcpserver.MCP_TOOL_SCAN,
                   "arguments": {"subject": str(subject), "rm_rf": "true"}},
    })
    assert response["result"]["isError"] is True
    assert "not declared" in response["result"]["content"][0]["text"]


# ---------------------------------------------------------------------------
# stdio transport (real child process) + verify distinguishes connected
# ---------------------------------------------------------------------------

def test_stdio_transport_real_handshake(home):
    from openproof.runtime import adapter

    session = adapter._StdioSession(mcpserver.stdio_invocation(home))
    try:
        session.rpc("initialize", {
            "protocolVersion": mcpserver.PROTOCOL_VERSION,
            "capabilities": {}, "clientInfo": {"name": "test", "version": "1"},
        })
        session.notify("notifications/initialized", {})
        tools = session.rpc("tools/list", {})
        assert [t["name"] for t in tools["tools"]] == [mcpserver.MCP_TOOL_SCAN]
    finally:
        session.close()


def test_connector_verify_real_success_and_broken_peer(home):
    result = connector.verify(home)
    assert result["connected"] is True
    assert result["protocol_version"] == mcpserver.PROTOCOL_VERSION
    assert result["demo"] is False

    class BrokenPeer:
        def rpc(self, *_args, **_kwargs):
            raise RuntimeError("peer is gone")

        def notify(self, *_args, **_kwargs):
            pass

    broken = connector.verify(home, session=BrokenPeer())
    assert broken["connected"] is False
    assert broken["reason"]


def test_connector_verify_endpoint_selects_stdio_by_default(server):
    status, payload = _post(server, "/api/connectors/verify", {})
    assert status == 202
    assert payload["connected"] is True
    assert payload["transport"] == "stdio"


def test_http_verify_success_failure_and_cli(server, capsys, monkeypatch):
    from openproof import cli

    port = server.server_address[1]
    result = connector.verify(server.root, transport="streamable_http",
                              host="127.0.0.1", port=port)
    assert result["connected"] is True
    assert result["transport"] == "streamable_http"
    assert mcpserver.MCP_TOOL_SCAN in result["tools"]
    assert result["health_ok"] is True

    broken = connector.verify(server.root, transport="streamable_http",
                              host="127.0.0.1", port=1)
    assert broken["connected"] is False
    assert broken["tools"] == []
    assert broken["reason"]

    status, payload = _post(server, "/api/connectors/verify", {
        "transport": "streamable_http",
    })
    assert status == 202
    assert payload["connected"] is True
    assert payload["transport"] == "streamable_http"

    status, rejected = _post(server, "/api/connectors/verify", {
        "transport": "streamable_http", "port": port + 1,
    })
    assert status == 400
    assert rejected["error"]["code"] == "port_mismatch"

    monkeypatch.setenv("OPENPROOF_HOME", str(server.root))
    assert cli.main(["connector", "verify", "--transport", "streamable_http",
                     "--port", str(port), "--json"]) == 0
    from_cli = json.loads(capsys.readouterr().out)
    assert from_cli["connected"] is True
    assert from_cli["transport"] == "streamable_http"


def test_mcp_call_event_is_source_marked_and_readable(server, subject):
    from openproof.runtime import events as eventbus

    before = len(eventbus.query(server.root, event_type="mcp.tool.called"))
    status, called = _post(server, "/api/mcp", {
        "jsonrpc": "2.0", "id": 11, "method": "tools/call",
        "params": {"name": mcpserver.MCP_TOOL_SCAN,
                   "arguments": {"subject": str(subject)}},
    })
    assert status == 200
    assert called["result"]["structuredContent"]["task_id"]

    status, history = _get(server, "/api/connector/calls?limit=10")
    assert status == 200
    assert history["demo"] is False
    assert len(history["calls"]) == before + 1
    record = history["calls"][0]
    assert record["tool"] == mcpserver.MCP_TOOL_SCAN
    assert record["verdict"] in ("PASS", "WARNING", "FAIL", "SKIPPED", "ERROR")
    assert record["task_id"]
    assert record["evidence_count"] >= 1
    assert record["transport"] == "streamable_http"
    assert record["call_source"] == "mcp_jsonrpc_tools_call"
    assert record["client_identity"] == "unattributed"
    assert "conversation" not in json.dumps(record)
    assert len(eventbus.query(server.root, event_type="mcp.tool.called")) == before + 1

    # A direct capability invocation is not an MCP JSON-RPC call and must not
    # be rewritten as one in the call history.
    mcpserver.invoke_tool(server.root, mcpserver.MCP_TOOL_SCAN,
                          {"subject": str(subject)})
    status, after = _get(server, "/api/connector/calls?limit=10")
    assert status == 200
    assert len(after["calls"]) == before + 1


def test_connector_calls_empty_state_is_real(server):
    status, payload = _get(server, "/api/connector/calls")
    assert status == 200
    assert payload["calls"] == []
    assert payload["total"] == 0
    assert payload["demo"] is False


def _publish_mcp_call(root, tool, *, task_id):
    from openproof.runtime import events as eventbus

    return eventbus.publish(root, "mcp.tool.called", task_id=task_id, payload={
        "tool": tool, "verdict": "SKIPPED", "task_id": task_id,
        "evidence_count": 0, "transport": "streamable_http",
        "call_source": "mcp_jsonrpc_tools_call",
        "client_identity": "unattributed", "is_error": False,
    })


def test_connector_calls_limit_returns_latest_two(server):
    for index in (1, 2, 3):
        _publish_mcp_call(server.root, f"t{index}", task_id=f"task-{index}")
    status, payload = _get(server, "/api/connector/calls?limit=2")
    assert status == 200
    assert [call["tool"] for call in payload["calls"]] == ["t3", "t2"]
    assert payload["total"] == 2


def test_connector_calls_limit_larger_than_total_returns_all_newest_first(server):
    for index in (1, 2, 3):
        _publish_mcp_call(server.root, f"t{index}", task_id=f"task-{index}")
    status, payload = _get(server, "/api/connector/calls?limit=10")
    assert status == 200
    assert [call["tool"] for call in payload["calls"]] == ["t3", "t2", "t1"]
    assert payload["total"] == 3


def test_connector_calls_limit_one_returns_newest(server):
    for index in (1, 2, 3):
        _publish_mcp_call(server.root, f"t{index}", task_id=f"task-{index}")
    status, payload = _get(server, "/api/connector/calls?limit=1")
    assert status == 200
    assert [call["tool"] for call in payload["calls"]] == ["t3"]
    assert payload["total"] == 1


def test_connector_calls_default_order_and_clamped_limit(server):
    for index in (1, 2, 3):
        _publish_mcp_call(server.root, f"t{index}", task_id=f"task-{index}")
    status, payload = _get(server, "/api/connector/calls")
    assert status == 200
    assert [call["tool"] for call in payload["calls"]] == ["t3", "t2", "t1"]

    status, clamped = _get(server, "/api/connector/calls?limit=0")
    assert status == 200
    assert [call["tool"] for call in clamped["calls"]] == ["t3"]

    status, fallback = _get(server, "/api/connector/calls?limit=abc")
    assert status == 200
    assert [call["tool"] for call in fallback["calls"]] == ["t3", "t2", "t1"]


# ---------------------------------------------------------------------------
# Streamable HTTP transport
# ---------------------------------------------------------------------------

def test_http_mcp_get_discovery(server):
    status, payload = _get(server, "/api/mcp")
    assert status == 200
    assert payload["demo"] is False
    assert payload["name"] == mcpserver.SERVER_NAME
    assert payload["protocol_version"] == mcpserver.PROTOCOL_VERSION
    assert [t["name"] for t in payload["tools"]] == [mcpserver.MCP_TOOL_SCAN]


def test_http_mcp_post_three_frames_and_real_evidence(server, subject):
    status, init = _post(server, "/api/mcp", {
        "jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    assert status == 200
    assert init["result"]["protocolVersion"] == mcpserver.PROTOCOL_VERSION

    status, listed = _post(server, "/api/mcp", {
        "jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
    assert status == 200
    assert [t["name"] for t in listed["result"]["tools"]] == [mcpserver.MCP_TOOL_SCAN]

    status, called = _post(server, "/api/mcp", {
        "jsonrpc": "2.0", "id": 3, "method": "tools/call",
        "params": {"name": mcpserver.MCP_TOOL_SCAN,
                   "arguments": {"subject": str(subject)}}})
    assert status == 200
    structured = called["result"]["structuredContent"]
    assert structured["verdict"] in ("PASS", "WARNING", "FAIL", "SKIPPED")
    directory = find_task_directory(structured["task_id"], server.root)
    assert EvidenceStore(directory).verify_all()


# ---------------------------------------------------------------------------
# CLI end-to-end
# ---------------------------------------------------------------------------

def test_cli_connector_list_invite_verify(home, tmp_path, capsys, monkeypatch):
    from openproof import cli

    monkeypatch.setenv("OPENPROOF_HOME", str(home))
    assert cli.main(["connector", "list"]) == 0
    assert "workbuddy" in capsys.readouterr().out

    target = tmp_path / "invite.md"
    assert cli.main([
        "connector", "invite", "workbuddy", "--output", str(target),
        "--port", "8793", "--json",
    ]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["health_url"] == "http://127.0.0.1:8793/api/health"
    assert target.is_file()

    assert cli.main(["connector", "verify", "--json"]) == 0
    verified = json.loads(capsys.readouterr().out)
    assert verified["connected"] is True


# ---------------------------------------------------------------------------
# capability discoverability: exposed capability is in build_catalogue
# and consumable by planner (no parallel capability tree)
# ---------------------------------------------------------------------------

def test_exposed_capability_is_discoverable_by_planner(home, subject):
    from openproof.runtime import planner
    from openproof.runtime import registry

    catalogue = webapi.build_catalogue(home)
    exposed = connector.get_connector("workbuddy").capability_map.values()
    module_by_id = {m["module_id"]: m for m in catalogue["modules"]}
    for capability_id in exposed:
        module_id, capability_name = capability_id.rsplit(".", 1)
        module = module_by_id[module_id]
        assert capability_name in [c["name"] for c in module["capabilities"]]

    entries = {e.id: e for e in registry.discover(root=home)}
    assert any(
        c.name == "scan" for c in entries["verify.builtin"].manifest.capabilities)
    plan = planner.build_plan("verify the project", subject=subject, root=home)
    assert plan.steps
