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
import re
import sys
import threading
from pathlib import Path

import pytest

from openproof.runtime import connector, mcpserver, webapi
from openproof.runtime.evidence import EvidenceStore
from openproof.runtime.manifest import TRUST_LEVELS
from openproof.runtime.taskstore import find_task_directory

TOOL_NAMES = [
    mcpserver.MCP_TOOL_SCAN,
    mcpserver.MCP_TOOL_TASK_LIST,
    mcpserver.MCP_TOOL_TASK_GET,
    mcpserver.MCP_TOOL_GOVERNANCE_TIMELINE,
]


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


def _post_ex(server, path, payload, headers=None):
    """POST JSON with extra headers; returns (status, payload, response headers)."""
    host, port = server.server_address[:2]
    body = json.dumps(payload)
    merged = {"Content-Type": "application/json", "Host": f"{host}:{port}"}
    merged.update(headers or {})
    conn = http.client.HTTPConnection(host, port, timeout=30)
    conn.request("POST", path, body=body, headers=merged)
    response = conn.getresponse()
    raw = response.read()
    response_headers = {key.lower(): value for key, value in response.getheaders()}
    conn.close()
    return response.status, (json.loads(raw) if raw else None), response_headers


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
# Portable template invite: placeholders + coexistence with the exact package
# ---------------------------------------------------------------------------

def _json_blocks(content):
    return [json.loads(block) for block in
            re.findall(r"```json\s*([\s\S]*?)```", content)]


def test_portable_invite_has_two_parseable_transport_templates(home):
    pkg = connector.invite("workbuddy", root=home, host="127.0.0.1",
                           port=8790, transport="stdio", portable=True)
    assert pkg["schema"] == connector.PORTABLE_INVITE_SCHEMA
    assert pkg["variant"] == "portable" and pkg["portable"] is True
    blocks = _json_blocks(pkg["content"])
    assert len(blocks) == 2
    stdio = blocks[0]["mcpServers"]["openproof"]
    http = blocks[1]["mcpServers"]["openproof"]
    assert stdio["command"] == connector.PLACEHOLDER_PYTHON
    assert stdio["env"]["OPENPROOF_HOME"] == connector.PLACEHOLDER_HOME
    assert "-m" in stdio["args"]
    assert "openproof.runtime.mcpserver" in stdio["args"]
    assert http["url"] == "http://${OPENPROOF_HOST}:${OPENPROOF_PORT}/api/mcp"
    assert http["transport"] == "streamable_http"
    assert set(pkg["placeholders"]) == set(connector.PLACEHOLDERS)


def test_portable_invite_marks_measured_fields_and_never_claims_connection(home):
    pkg = connector.invite("workbuddy", root=home, host="127.0.0.1",
                           port=8791, transport="streamable_http", portable=True)
    content = pkg["content"]
    assert "生成机实测" in content and "需用户确认" in content
    assert str(home) in content and "仅供参照" in content
    assert "模板版" in content and "不是真实连接" in content
    assert "connected" not in {key.lower() for key in pkg}
    assert "health_ok" not in {key.lower() for key in pkg}


def test_portable_and_exact_invites_coexist_with_distinct_outputs(home, tmp_path):
    exact = connector.invite("workbuddy", root=home, port=8792,
                             output=tmp_path, transport="stdio")
    portable = connector.invite("workbuddy", root=home, port=8792,
                                output=tmp_path, transport="stdio", portable=True)
    assert exact["schema"] == connector.INVITE_SCHEMA
    assert exact["variant"] == "exact" and exact["portable"] is False
    assert portable["schema"] == connector.PORTABLE_INVITE_SCHEMA
    assert Path(exact["output_path"]).name == "openproof-workbuddy-invite.md"
    assert Path(portable["output_path"]).name == "openproof-workbuddy-invite-portable.md"
    exact_cfg = connector.extract_mcp_config(exact["content"])["mcpServers"]["openproof"]
    assert exact_cfg["command"] == sys.executable
    assert exact_cfg["env"]["OPENPROOF_HOME"] == str(home)
    portable_cfg = portable["mcp_config"]["mcpServers"]["openproof"]
    assert portable_cfg["command"] == connector.PLACEHOLDER_PYTHON
    assert portable_cfg["env"]["OPENPROOF_HOME"] == connector.PLACEHOLDER_HOME


def test_build_mcp_config_portable_matches_template_contract(home):
    stdio = connector.build_mcp_config("workbuddy", root=home, portable=True)
    http = connector.build_mcp_config("workbuddy", root=home,
                                      transport="streamable_http", portable=True)
    assert stdio["mcpServers"]["openproof"]["command"] == connector.PLACEHOLDER_PYTHON
    assert http["mcpServers"]["openproof"]["url"].startswith("http://${OPENPROOF_HOST}:")


def test_portable_placeholders_are_never_reported_as_connected(home):
    result = connector.verify(Path(connector.PLACEHOLDER_HOME),
                              transport="streamable_http",
                              host=connector.PLACEHOLDER_HOST,
                              port=connector.PLACEHOLDER_PORT)
    assert result["connected"] is False
    assert result["protocol_version"] is None and result["tools"] == []
    assert "placeholders" in result["reason"]


def test_connector_invite_endpoint_portable_toggle(server, home):
    port = server.server_address[1]
    status, portable = _post(server, "/api/connectors/invite", {
        "connector_id": "workbuddy", "transport": "stdio", "portable": True,
    })
    assert status == 201
    assert portable["variant"] == "portable"
    assert portable["port"] == port
    assert _json_blocks(portable["content"])[0]["mcpServers"]["openproof"]["command"] \
        == connector.PLACEHOLDER_PYTHON

    status, exact = _post(server, "/api/connectors/invite", {
        "connector_id": "workbuddy", "transport": "stdio",
    })
    assert status == 201
    assert exact["variant"] == "exact"
    assert exact["mcp_config"]["mcpServers"]["openproof"]["command"] \
        != connector.PLACEHOLDER_PYTHON

    status, rejected = _post(server, "/api/connectors/verify", {
        "transport": "streamable_http", "host": connector.PLACEHOLDER_HOST,
        "port": port,
    })
    assert status == 400
    assert rejected["error"]["code"] == "host_mismatch"
    assert "connected" not in rejected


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
    assert [t["name"] for t in listed["result"]["tools"]] == TOOL_NAMES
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
        assert [t["name"] for t in tools["tools"]] == TOOL_NAMES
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
    assert [t["name"] for t in payload["tools"]] == TOOL_NAMES


def test_http_mcp_post_three_frames_and_real_evidence(server, subject):
    status, init = _post(server, "/api/mcp", {
        "jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    assert status == 200
    assert init["result"]["protocolVersion"] == mcpserver.PROTOCOL_VERSION

    status, listed = _post(server, "/api/mcp", {
        "jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
    assert status == 200
    assert [t["name"] for t in listed["result"]["tools"]] == TOOL_NAMES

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
# MCP sessions: initialize clientInfo + Mcp-Session-Id association
# ---------------------------------------------------------------------------

def test_http_initialize_client_info_attributes_session_calls(server, subject):
    status, init, headers = _post_ex(server, "/api/mcp", {
        "jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {"clientInfo": {"name": "WorkBuddy", "version": "2.4.1"}},
    })
    assert status == 200
    assert init["result"]["protocolVersion"] == mcpserver.PROTOCOL_VERSION
    session_id = headers.get("mcp-session-id")
    assert session_id and session_id.startswith("mcp-")

    status, _noted, _ = _post_ex(server, "/api/mcp", {
        "jsonrpc": "2.0", "method": "notifications/initialized", "params": {}},
        {"Mcp-Session-Id": session_id})
    assert status == 200

    status, called, _ = _post_ex(server, "/api/mcp", {
        "jsonrpc": "2.0", "id": 2, "method": "tools/call",
        "params": {"name": mcpserver.MCP_TOOL_SCAN,
                   "arguments": {"subject": str(subject)}}},
        {"Mcp-Session-Id": session_id})
    assert status == 200
    assert called["result"]["isError"] is False

    status, payload = _get(server, "/api/connector/sessions?limit=10")
    assert status == 200
    assert payload["demo"] is False
    session = next(s for s in payload["sessions"] if s["session_id"] == session_id)
    assert session["client_name"] == "WorkBuddy"
    assert session["client_version"] == "2.4.1"
    assert session["transport"] == "streamable_http"
    assert session["started_at"]
    assert session["call_count"] == 1

    status, history = _get(server, "/api/connector/calls?limit=5")
    assert status == 200
    record = history["calls"][0]
    assert record["session_id"] == session_id
    assert record["client_name"] == "WorkBuddy"
    assert record["client_version"] == "2.4.1"
    assert record["task_id"] == called["result"]["structuredContent"]["task_id"]


def test_http_mcp_without_client_info_stays_unattributed(server, subject):
    status, _init, headers = _post_ex(server, "/api/mcp", {
        "jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    assert status == 200
    session_id = headers.get("mcp-session-id")
    assert session_id

    status, called, _ = _post_ex(server, "/api/mcp", {
        "jsonrpc": "2.0", "id": 2, "method": "tools/call",
        "params": {"name": mcpserver.MCP_TOOL_SCAN,
                   "arguments": {"subject": str(subject)}}},
        {"Mcp-Session-Id": session_id})
    assert status == 200
    assert called["result"]["isError"] is False

    status, sessions = _get(server, "/api/connector/sessions")
    assert status == 200
    session = sessions["sessions"][0]
    assert session["session_id"] == session_id
    assert session["client_name"] == "unattributed"
    assert session["client_version"] == ""
    assert session["call_count"] == 1

    status, history = _get(server, "/api/connector/calls")
    record = history["calls"][0]
    assert record["session_id"] == session_id
    assert record["client_name"] == "unattributed"
    assert record["client_identity"] == "unattributed"
    assert "WorkBuddy" not in json.dumps(sessions) + json.dumps(history)


def test_http_sessions_do_not_cross_and_missing_header_not_faked(server, subject):
    def initialize(name):
        status, _body, headers = _post_ex(server, "/api/mcp", {
            "jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {"clientInfo": {"name": name, "version": "1"}},
        })
        assert status == 200
        return headers["mcp-session-id"]

    sid_a = initialize("AlphaClient")
    sid_b = initialize("BetaClient")
    assert sid_a != sid_b

    def call(headers=None):
        status, body, _ = _post_ex(server, "/api/mcp", {
            "jsonrpc": "2.0", "id": 9, "method": "tools/call",
            "params": {"name": mcpserver.MCP_TOOL_SCAN,
                       "arguments": {"subject": str(subject)}}}, headers)
        assert status == 200
        assert body["result"]["isError"] is False

    call({"Mcp-Session-Id": sid_a})
    call({"Mcp-Session-Id": sid_a})
    call({"Mcp-Session-Id": sid_b})
    call()
    forged = "mcp-" + "0" * 24
    call({"Mcp-Session-Id": forged})

    status, sessions = _get(server, "/api/connector/sessions?limit=20")
    assert status == 200
    by_id = {s["session_id"]: s for s in sessions["sessions"]}
    assert by_id[sid_a]["call_count"] == 2
    assert by_id[sid_b]["call_count"] == 1
    assert forged not in by_id

    status, history = _get(server, "/api/connector/calls?limit=10")
    assert len(history["calls"]) == 5
    assert history["calls"][0]["session_id"] == ""  # forged header not accepted
    assert history["calls"][0]["client_name"] == "unattributed"
    assert history["calls"][1]["session_id"] == ""  # missing header not faked
    assert history["calls"][1]["client_name"] == "unattributed"
    assert history["calls"][2]["session_id"] == sid_b
    assert history["calls"][2]["client_name"] == "BetaClient"
    assert history["calls"][3]["session_id"] == sid_a
    assert history["calls"][3]["client_name"] == "AlphaClient"
    assert history["calls"][4]["session_id"] == sid_a


def test_connector_sessions_latest_first_and_limit(server):
    from openproof.runtime import events as eventbus

    for index in (1, 2, 3):
        eventbus.publish(server.root, "mcp.session.started", agent_id="mcp", payload={
            "session_id": f"mcp-{index:024x}",
            "transport": "streamable_http",
            "client_name": f"client-{index}",
            "client_version": "1",
            "started_at": f"2026-12-15T00:0{index}:00+00:00",
            "protocol_version": mcpserver.PROTOCOL_VERSION,
        })

    status, payload = _get(server, "/api/connector/sessions?limit=2")
    assert status == 200
    assert [s["session_id"] for s in payload["sessions"]] == [
        f"mcp-{3:024x}", f"mcp-{2:024x}"]
    assert payload["total"] == 2
    assert payload["demo"] is False

    status, one = _get(server, "/api/connector/sessions?limit=1")
    assert [s["session_id"] for s in one["sessions"]] == [f"mcp-{3:024x}"]

    status, all_three = _get(server, "/api/connector/sessions?limit=10")
    assert [s["session_id"] for s in all_three["sessions"]] == [
        f"mcp-{3:024x}", f"mcp-{2:024x}", f"mcp-{1:024x}"]


def test_connector_sessions_empty_and_legacy_call_compat(server):
    status, sessions = _get(server, "/api/connector/sessions")
    assert status == 200
    assert sessions["sessions"] == []
    assert sessions["total"] == 0
    assert sessions["demo"] is False

    from openproof.runtime import events as eventbus

    # Old mcp.tool.called events without session/client fields stay readable.
    eventbus.publish(server.root, "mcp.tool.called", agent_id="mcp", payload={
        "tool": mcpserver.MCP_TOOL_SCAN, "verdict": "SKIPPED", "task_id": "",
        "evidence_count": 0, "transport": "stdio",
        "call_source": "mcp_jsonrpc_tools_call",
        "client_identity": "unattributed", "is_error": False,
    })
    status, history = _get(server, "/api/connector/calls")
    assert status == 200
    record = history["calls"][0]
    assert record["session_id"] == ""
    assert record["client_name"] == "unattributed"
    assert record["client_version"] == ""
    assert record["client_identity"] == "unattributed"


def test_stdio_session_attribution_in_single_process(home, subject):
    from openproof.runtime import adapter
    from openproof.runtime import events as eventbus

    session = adapter._StdioSession(mcpserver.stdio_invocation(home))
    try:
        session.rpc("initialize", {
            "protocolVersion": mcpserver.PROTOCOL_VERSION,
            "capabilities": {},
            "clientInfo": {"name": "StdioPeer", "version": "3.0"},
        })
        session.notify("notifications/initialized", {})
        called = session.rpc("tools/call", {
            "name": mcpserver.MCP_TOOL_SCAN,
            "arguments": {"subject": str(subject)},
        })
        assert called.get("structuredContent", {}).get("task_id")
    finally:
        session.close()

    started = eventbus.query(home, event_type="mcp.session.started", limit=None)
    assert len(started) == 1
    session_payload = started[0]["payload"]
    assert session_payload["transport"] == "stdio"
    assert session_payload["client_name"] == "StdioPeer"
    assert session_payload["client_version"] == "3.0"
    calls = eventbus.query(home, event_type="mcp.tool.called", limit=None)
    assert len(calls) == 1
    call_payload = calls[0]["payload"]
    assert call_payload["session_id"] == session_payload["session_id"]
    assert call_payload["client_name"] == "StdioPeer"
    assert call_payload["client_version"] == "3.0"
    assert call_payload["transport"] == "stdio"


def test_mcp_session_never_stores_chat_content(server, subject):
    from openproof.runtime import events as eventbus

    secret = "SECRET-CHAT-BODY-DO-NOT-STORE"
    status, _init, headers = _post_ex(server, "/api/mcp", {
        "jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {
            "clientInfo": {"name": "ChattyClient", "version": "1.0"},
            "prompt": secret,
            "messages": [{"role": "user", "content": secret}],
            "conversation": secret,
        },
    })
    assert status == 200
    session_id = headers["mcp-session-id"]

    status, called, _ = _post_ex(server, "/api/mcp", {
        "jsonrpc": "2.0", "id": 2, "method": "tools/call",
        "params": {"name": mcpserver.MCP_TOOL_SCAN,
                   "arguments": {"subject": str(subject)},
                   "prompt": secret, "conversation": secret}},
        {"Mcp-Session-Id": session_id})
    assert status == 200
    assert called["result"]["isError"] is False

    status, sessions = _get(server, "/api/connector/sessions")
    assert status == 200
    status, history = _get(server, "/api/connector/calls")
    assert status == 200
    stream_text = eventbus.stream_path(server.root).read_text(encoding="utf-8")
    assert secret not in stream_text
    assert secret not in json.dumps(sessions)
    assert secret not in json.dumps(history)

    started = eventbus.query(server.root, event_type="mcp.session.started", limit=None)
    assert started[0]["payload"]["session_id"] == session_id
    assert set(started[0]["payload"]) == {
        "session_id", "transport", "client_name", "client_version",
        "started_at", "protocol_version",
    }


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


# ---------------------------------------------------------------------------
# v3: read-only MCP tool surface + call-source compatibility
# ---------------------------------------------------------------------------

def _call_tool(root, name, arguments):
    response = mcpserver.dispatch(root, {
        "jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": {"name": name, "arguments": arguments},
    })
    return response["result"]


def test_tools_list_exposes_readonly_tools_with_valid_schemas(home):
    from openproof.runtime import mcp

    listed = mcpserver.dispatch(home, {
        "jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}})
    tools = listed["result"]["tools"]
    assert [t["name"] for t in tools] == TOOL_NAMES
    by_name = {t["name"]: t for t in tools}
    for tool in tools:
        assert tool["description"].strip()
        schema = tool["inputSchema"]
        assert schema["type"] == "object"
        assert schema["additionalProperties"] is False
        assert isinstance(schema["properties"], dict)

    task_list_schema = by_name[mcpserver.MCP_TOOL_TASK_LIST]["inputSchema"]
    limit = task_list_schema["properties"]["limit"]
    assert limit["type"] == "integer"
    assert limit["minimum"] == 1 and limit["maximum"] == 50 and limit["default"] == 10
    assert task_list_schema["properties"]["status"]["enum"] == [
        "queued", "running", "succeeded", "failed", "cancelled"]

    task_get_schema = by_name[mcpserver.MCP_TOOL_TASK_GET]["inputSchema"]
    assert task_get_schema["required"] == ["task_id"]
    timeline_schema = by_name[mcpserver.MCP_TOOL_GOVERNANCE_TIMELINE]["inputSchema"]
    assert timeline_schema["properties"]["limit"]["minimum"] == 1
    assert timeline_schema["properties"]["limit"]["maximum"] == 50
    assert timeline_schema["properties"]["limit"]["default"] == 20

    # The schemas are parseable by the MCP argument validator.
    mcp.validate_arguments(task_list_schema, {})
    mcp.validate_arguments(task_list_schema, {"limit": 5, "status": "succeeded"})
    mcp.validate_arguments(task_get_schema, {"task_id": "t-1"})
    mcp.validate_arguments(timeline_schema, {"limit": 20})
    with pytest.raises(mcp.MCPError):
        mcp.validate_arguments(task_list_schema, {"unknown": 1})


def test_task_list_empty_and_real_tasks_with_filter_and_limit(home, subject):
    empty = _call_tool(home, mcpserver.MCP_TOOL_TASK_LIST, {})
    assert empty["isError"] is False
    structured = empty["structuredContent"]
    assert structured["tasks"] == []
    assert structured["count"] == 0 and structured["total"] == 0
    assert structured["verdict"] == "N/A"
    assert structured["demo"] is False

    scanned = _call_tool(home, mcpserver.MCP_TOOL_SCAN, {"subject": str(subject)})
    scanned_structured = scanned["structuredContent"]
    task_id = scanned_structured["task_id"]
    assert task_id and task_id not in structured["tasks"]

    listed = _call_tool(home, mcpserver.MCP_TOOL_TASK_LIST, {"limit": 10})
    assert listed["isError"] is False
    payload = listed["structuredContent"]
    assert payload["total"] == len(payload["tasks"]) >= 1
    row = next(t for t in payload["tasks"] if t["task_id"] == task_id)
    assert row["verdict"] == scanned_structured["verdict"]
    assert row["state"] in ("queued", "running", "succeeded", "failed", "cancelled")
    assert row["subject_label"] == subject.name
    assert row["created_at"] and row["updated_at"]
    assert str(subject) not in json.dumps(payload)

    filtered = _call_tool(home, mcpserver.MCP_TOOL_TASK_LIST, {
        "status": row["state"], "limit": 50})
    assert filtered["isError"] is False
    filtered_tasks = filtered["structuredContent"]["tasks"]
    assert any(t["task_id"] == task_id for t in filtered_tasks)
    assert all(t["state"] == row["state"] for t in filtered_tasks)

    limited = _call_tool(home, mcpserver.MCP_TOOL_TASK_LIST, {"limit": 1})
    assert len(limited["structuredContent"]["tasks"]) == 1


def test_readonly_tool_invalid_arguments_are_real_errors(home):
    cases = [
        (mcpserver.MCP_TOOL_TASK_LIST, {"limit": 0}),
        (mcpserver.MCP_TOOL_TASK_LIST, {"limit": 51}),
        (mcpserver.MCP_TOOL_TASK_LIST, {"limit": "ten"}),
        (mcpserver.MCP_TOOL_TASK_LIST, {"status": "bogus"}),
        (mcpserver.MCP_TOOL_TASK_LIST, {"bogus": 1}),
        (mcpserver.MCP_TOOL_TASK_GET, {}),
        (mcpserver.MCP_TOOL_TASK_GET, {"task_id": ""}),
        (mcpserver.MCP_TOOL_GOVERNANCE_TIMELINE, {"limit": 0}),
        (mcpserver.MCP_TOOL_GOVERNANCE_TIMELINE, {"limit": 51}),
        (mcpserver.MCP_TOOL_GOVERNANCE_TIMELINE, {"extra": True}),
    ]
    for tool, arguments in cases:
        result = _call_tool(home, tool, arguments)
        assert result["isError"] is True, (tool, arguments)
        assert result["structuredContent"]["demo"] is False


def test_task_get_returns_real_task_and_evidence_metadata(home, subject):
    missing = _call_tool(home, mcpserver.MCP_TOOL_TASK_GET,
                         {"task_id": "t-missing-000"})
    assert missing["isError"] is True
    assert "not found" in missing["content"][0]["text"]

    traversal = _call_tool(home, mcpserver.MCP_TOOL_TASK_GET,
                           {"task_id": "../../etc/passwd"})
    assert traversal["isError"] is True

    scanned = _call_tool(home, mcpserver.MCP_TOOL_SCAN, {"subject": str(subject)})
    scanned_structured = scanned["structuredContent"]
    task_id = scanned_structured["task_id"]
    assert task_id

    result = _call_tool(home, mcpserver.MCP_TOOL_TASK_GET, {"task_id": task_id})
    assert result["isError"] is False
    detail = result["structuredContent"]
    assert detail["verdict"] == "N/A"
    assert detail["task_verdict"] == scanned_structured["verdict"]
    assert detail["task"]["task_id"] == task_id
    assert detail["task"]["verdict"] == scanned_structured["verdict"]
    assert detail["evidence_count"] == len(detail["evidence"]) >= 1
    directory = find_task_directory(task_id, home)
    store = EvidenceStore(directory)
    real_ids = {record.evidence_id for record in store.all()}
    assert {item["evidence_id"] for item in detail["evidence"]} == real_ids
    for item in detail["evidence"]:
        assert item["type"]
        assert len(item["sha256"]) == 64
        assert item["integrity"] == "ok"
    assert str(subject) not in json.dumps(detail)


def test_governance_timeline_empty_real_nodes_and_limit(home, subject, tmp_path):
    empty = _call_tool(home, mcpserver.MCP_TOOL_GOVERNANCE_TIMELINE, {})
    assert empty["isError"] is False
    structured = empty["structuredContent"]
    assert structured["nodes"] == []
    assert structured["node_count"] == 0 and structured["total"] == 0
    assert structured["counts"]["total"] == 0
    assert structured["verdict"] == "N/A"
    assert structured["demo"] is False

    scanned = _call_tool(home, mcpserver.MCP_TOOL_SCAN, {"subject": str(subject)})
    assert scanned["structuredContent"]["task_id"]
    other = tmp_path / "subject-two"
    other.mkdir()
    (other / "b.py").write_text("print('b')\n", encoding="utf-8")
    second = _call_tool(home, mcpserver.MCP_TOOL_SCAN, {"subject": str(other)})
    assert second["structuredContent"]["task_id"]

    full = _call_tool(home, mcpserver.MCP_TOOL_GOVERNANCE_TIMELINE, {"limit": 50})
    assert full["isError"] is False
    all_structured = full["structuredContent"]
    assert all_structured["total"] >= 2
    assert all_structured["node_count"] == len(all_structured["nodes"])
    node = all_structured["nodes"][0]
    for key in ("node_id", "goal_id", "version", "state", "proposer",
                "reason", "timestamp", "direction_check"):
        assert key in node
    timestamps = [item["timestamp"] for item in all_structured["nodes"]]
    assert timestamps == sorted(timestamps, reverse=True)

    limited = _call_tool(home, mcpserver.MCP_TOOL_GOVERNANCE_TIMELINE, {"limit": 1})
    limited_structured = limited["structuredContent"]
    assert limited_structured["node_count"] == 1
    assert len(limited_structured["nodes"]) == 1
    assert limited_structured["total"] == all_structured["total"]
    assert limited_structured["nodes"][0]["node_id"] == \
        all_structured["nodes"][0]["node_id"]


def test_readonly_calls_recorded_with_session_n_a_zero_evidence(server, subject):
    from openproof.runtime import events as eventbus

    status, _init, headers = _post_ex(server, "/api/mcp", {
        "jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {"clientInfo": {"name": "WorkBuddy", "version": "3.1"}},
    })
    assert status == 200
    session_id = headers["mcp-session-id"]

    status, scan, _ = _post_ex(server, "/api/mcp", {
        "jsonrpc": "2.0", "id": 2, "method": "tools/call",
        "params": {"name": mcpserver.MCP_TOOL_SCAN,
                   "arguments": {"subject": str(subject)}},
    }, {"Mcp-Session-Id": session_id})
    assert status == 200
    task_id = scan["result"]["structuredContent"]["task_id"]
    assert task_id

    calls = [
        (mcpserver.MCP_TOOL_TASK_LIST, {"limit": 5}, False),
        (mcpserver.MCP_TOOL_TASK_GET, {"task_id": task_id}, False),
        (mcpserver.MCP_TOOL_TASK_GET, {"task_id": "t-missing-xyz"}, True),
        (mcpserver.MCP_TOOL_GOVERNANCE_TIMELINE, {"limit": 5}, False),
    ]
    for index, (tool, arguments, expect_error) in enumerate(calls, start=10):
        status, called, _ = _post_ex(server, "/api/mcp", {
            "jsonrpc": "2.0", "id": index, "method": "tools/call",
            "params": {"name": tool, "arguments": arguments},
        }, {"Mcp-Session-Id": session_id})
        assert status == 200
        assert called["result"]["isError"] is expect_error

    status, history = _get(server, "/api/connector/calls?limit=20")
    assert status == 200
    records = history["calls"]
    for tool in mcpserver.READ_ONLY_TOOLS:
        matches = [record for record in records if record["tool"] == tool]
        assert matches, tool
        for record in matches:
            assert record["verdict"] == "N/A"
            assert record["evidence_count"] == 0
            assert record["task_id"] == ""
            assert record["call_source"] == "mcp_jsonrpc_tools_call"
            assert record["session_id"] == session_id
            assert record["client_name"] == "WorkBuddy"
            assert record["client_version"] == "3.1"
            assert record["transport"] == "streamable_http"

    scan_records = [r for r in records
                    if r["tool"] == mcpserver.MCP_TOOL_SCAN and r["task_id"] == task_id]
    assert scan_records
    assert scan_records[0]["verdict"] != "N/A"
    assert scan_records[0]["evidence_count"] >= 1

    for event in eventbus.query(server.root, event_type="mcp.tool.called", limit=None):
        payload = event["payload"]
        if payload["tool"] in mcpserver.READ_ONLY_TOOLS:
            assert payload["verdict"] == "N/A"
            assert payload["evidence_count"] == 0
            assert payload["call_source"] == "mcp_jsonrpc_tools_call"


def test_connector_calls_legacy_event_without_source_is_unattributed(server):
    from openproof.runtime import events as eventbus

    eventbus.publish(server.root, "mcp.tool.called", agent_id="mcp", payload={
        "tool": mcpserver.MCP_TOOL_SCAN, "verdict": "SKIPPED", "task_id": "",
        "evidence_count": 0, "transport": "stdio", "is_error": False,
    })
    status, history = _get(server, "/api/connector/calls")
    assert status == 200
    record = history["calls"][0]
    assert record["call_source"] == "unattributed"
    assert record["client_identity"] == "unattributed"
    assert record["client_name"] == "unattributed"
    assert record["session_id"] == ""


# ---------------------------------------------------------------------------
# v4: session filter on calls + drilldown data contract
# ---------------------------------------------------------------------------

def _publish_session_call(root, tool, *, task_id="", session_id="",
                          client_name="unattributed", client_version=""):
    from openproof.runtime import events as eventbus

    return eventbus.publish(root, "mcp.tool.called", task_id=task_id or None,
                             agent_id="mcp", payload={
        "tool": tool, "verdict": "SKIPPED", "task_id": task_id,
        "evidence_count": 0, "transport": "streamable_http",
        "call_source": "mcp_jsonrpc_tools_call",
        "client_identity": client_name if session_id else "unattributed",
        "session_id": session_id,
        "client_name": client_name or "unattributed",
        "client_version": client_version,
        "is_error": False,
    })


def test_connector_calls_filter_by_session_excludes_others_and_unattributed(server):
    sid_a = "mcp-" + "a" * 24
    sid_b = "mcp-" + "b" * 24
    _publish_session_call(server.root, "a1", session_id=sid_a,
                          client_name="WorkBuddy", client_version="1.0")
    _publish_session_call(server.root, "u1")
    _publish_session_call(server.root, "b1", session_id=sid_b,
                          client_name="OtherClient", client_version="2.0")
    _publish_session_call(server.root, "a2", session_id=sid_a,
                          client_name="WorkBuddy", client_version="1.0")

    status, filtered = _get(server, f"/api/connector/calls?session_id={sid_a}")
    assert status == 200
    assert [call["tool"] for call in filtered["calls"]] == ["a2", "a1"]
    assert filtered["total"] == 2
    assert filtered["demo"] is False
    assert all(call["session_id"] == sid_a and call["client_name"] == "WorkBuddy"
               for call in filtered["calls"])

    status, other = _get(server, f"/api/connector/calls?session_id={sid_b}")
    assert status == 200
    assert [call["tool"] for call in other["calls"]] == ["b1"]
    assert all(call["session_id"] == sid_b for call in other["calls"])

    status, all_calls = _get(server, "/api/connector/calls")
    assert status == 200
    assert [call["tool"] for call in all_calls["calls"]] == ["a2", "b1", "u1", "a1"]
    unattributed = [call for call in all_calls["calls"] if call["tool"] == "u1"]
    assert unattributed[0]["session_id"] == ""
    assert unattributed[0]["client_name"] == "unattributed"


def test_connector_calls_filter_limit_is_latest_first_and_truncates_after_filter(server):
    sid_a = "mcp-" + "a" * 24
    sid_b = "mcp-" + "b" * 24
    for index in (1, 2, 3):
        _publish_session_call(server.root, f"a{index}", session_id=sid_a)
        _publish_session_call(server.root, f"b{index}", session_id=sid_b)

    status, limited = _get(server, f"/api/connector/calls?session_id={sid_a}&limit=2")
    assert status == 200
    assert [call["tool"] for call in limited["calls"]] == ["a3", "a2"]
    assert limited["total"] == 2

    status, one = _get(server, f"/api/connector/calls?session_id={sid_a}&limit=1")
    assert status == 200
    assert [call["tool"] for call in one["calls"]] == ["a3"]

    status, full = _get(server, f"/api/connector/calls?session_id={sid_a}&limit=10")
    assert status == 200
    assert [call["tool"] for call in full["calls"]] == ["a3", "a2", "a1"]
    assert full["total"] == 3


def test_connector_calls_filter_unknown_and_invalid_session_id(server):
    sid_a = "mcp-" + "a" * 24
    _publish_session_call(server.root, "a1", session_id=sid_a)

    unknown = "mcp-" + "f" * 24
    status, payload = _get(server, f"/api/connector/calls?session_id={unknown}")
    assert status == 200
    assert payload["calls"] == []
    assert payload["total"] == 0 and payload["demo"] is False

    for bad in ("not-a-session", "mcp-zzzzzzzzzzzzzzzz", "mcp-" + "a" * 80,
                "../etc/passwd"):
        status, error = _get(server, f"/api/connector/calls?session_id={bad}")
        assert status == 400, bad
        assert error["error"]["code"] == "bad_request"


def test_connector_calls_legacy_event_only_shows_without_filter(server):
    from openproof.runtime import events as eventbus

    sid_a = "mcp-" + "a" * 24
    eventbus.publish(server.root, "mcp.tool.called", agent_id="mcp", payload={
        "tool": "legacy-tool", "verdict": "SKIPPED", "task_id": "",
        "evidence_count": 0, "transport": "stdio", "is_error": False,
    })
    _publish_session_call(server.root, "a1", session_id=sid_a)

    status, all_calls = _get(server, "/api/connector/calls")
    assert status == 200
    assert [call["tool"] for call in all_calls["calls"]] == ["a1", "legacy-tool"]
    legacy = all_calls["calls"][1]
    assert legacy["session_id"] == ""
    assert legacy["call_source"] == "unattributed"

    status, filtered = _get(server, f"/api/connector/calls?session_id={sid_a}")
    assert status == 200
    assert [call["tool"] for call in filtered["calls"]] == ["a1"]
    assert all(call["tool"] != "legacy-tool" for call in filtered["calls"])
