"""MCP tools actually participate in a workflow (discover, validate, call)."""

from __future__ import annotations

import json
import sys
import threading
from pathlib import Path

import pytest

from _runtime_helpers import write_module

from openproof.runtime import events as bus
from openproof.runtime import mcp, webapi, workflow as wf


SERVER = r'''
import json, sys

def send(obj):
    sys.stdout.write(json.dumps(obj) + "\n")
    sys.stdout.flush()

for line in sys.stdin:
    try:
        msg = json.loads(line)
    except ValueError:
        continue
    method = msg.get("method")
    if method == "initialize":
        send({"jsonrpc":"2.0","id":msg.get("id"),"result":{
            "protocolVersion":"2024-11-05","capabilities":{"tools":{}},
            "serverInfo":{"name":"test","version":"1"}}})
    elif method == "tools/list":
        send({"jsonrpc":"2.0","id":msg.get("id"),"result":{"tools":[{
            "name":"add","description":"Add two integers",
            "inputSchema":{"type":"object","properties":{
                "a":{"type":"integer"},"b":{"type":"integer"}},
                "required":["a","b"],"additionalProperties":False}}]}})
    elif method == "tools/call":
        args = (msg.get("params") or {}).get("arguments") or {}
        total = int(args["a"]) + int(args["b"])
        send({"jsonrpc":"2.0","id":msg.get("id"),"result":{
            "content":[{"type":"text","text":str(total)}],
            "structuredContent":{"total":total},"isError":False}})
'''


@pytest.fixture()
def home(tmp_path, monkeypatch):
    root = tmp_path / "home"
    root.mkdir()
    monkeypatch.setenv("OPENPROOF_HOME", str(root))
    monkeypatch.delenv("OPENPROOF_MODULES_DIR", raising=False)
    return root


@pytest.fixture()
def mcp_module(tmp_path):
    directory = write_module(
        tmp_path / "mods" / "demo.mcp", id="demo.mcp",
        checks_namespace="ext.demo.mcp",
        capabilities=[{
            "name": "call", "transport": "mcp_stdio",
            "command": ["{runtime.executable}", "{module.dir}/server.py"],
            "timeout_s": 30, "tool": "add", "mcp_tools": ["add"],
            "argument_names": ["a", "b"],
        }],
    )
    (directory / "server.py").write_text(SERVER, encoding="utf-8")
    return directory


@pytest.fixture()
def subject(tmp_path):
    directory = tmp_path / "subject"
    directory.mkdir()
    (directory / "app.py").write_text("print('x')\n", encoding="utf-8")
    return directory


def spec_for(subject, arguments):
    return wf.parse_spec({
        "name": "mcp chain", "subject": str(subject),
        "nodes": [{
            "id": "n1", "module_id": "demo.mcp", "capability": "call",
            "config": {"tool": "add", "arguments": arguments},
        }], "edges": [],
    })


def test_tool_discovery_reads_name_description_and_schema(home, mcp_module):
    tools = mcp.discovered_tools("demo.mcp", root=home,
                                 extra_dirs=(mcp_module.parent,))
    assert [t["name"] for t in tools] == ["add"]
    assert tools[0]["inputSchema"]["required"] == ["a", "b"]


def test_schema_validation_rejects_wrong_argument_type():
    schema = {"type": "object", "properties": {"a": {"type": "integer"}},
              "required": ["a"], "additionalProperties": False}
    mcp.validate_arguments(schema, {"a": 1})
    with pytest.raises(mcp.MCPError) as exc:
        mcp.validate_arguments(schema, {"a": "one", "extra": 2})
    assert "argument 'a' must be integer" in str(exc.value)


def test_mcp_tool_runs_in_a_real_workflow(home, mcp_module, subject):
    spec = spec_for(subject, {"a": 2, "b": 3})
    assert wf.validate(spec, root=home, extra_dirs=(mcp_module.parent,)) == []
    run = wf.run_workflow(
        wf.save(spec, root=home, extra_dirs=(mcp_module.parent,)),
        root=home, extra_dirs=(mcp_module.parent,))
    assert run.state == "succeeded"
    assert run.verdict == "PASS", run.nodes[0].error or run.nodes[0].reason
    node = run.nodes[0]
    assert node.error is None
    assert node.evidence == 1
    assert node.rows == 1

    task_dir = next(home.rglob(node.task_id))
    result_file = next((task_dir / "runs").glob("*/result.json"))
    envelope = json.loads(result_file.read_text(encoding="utf-8"))
    assert envelope["rows"][0]["summary"] == "5"
    assert (task_dir / "evidence" / "objects").is_dir()
    notes = [e for e in bus.query(home, task_id=node.task_id, limit=None)
             if e["event_type"] == "task.progress" and
             e["payload"].get("tool") == "add"]
    assert notes, "the tool call was not recorded in the event stream"


def test_invalid_tool_arguments_fail_honestly(home, mcp_module, subject):
    spec = spec_for(subject, {"a": "not-an-int", "b": 3})
    run = wf.run_workflow(
        wf.save(spec, root=home, extra_dirs=(mcp_module.parent,)),
        root=home, extra_dirs=(mcp_module.parent,))
    # The node reached an honest ERROR conclusion: the workflow itself
    # succeeded at running it, but carries no PASS.
    assert run.verdict == "ERROR"
    assert "must be integer" in (run.nodes[0].error or "")


def test_discovery_endpoint_exposes_real_tools(home, mcp_module, monkeypatch, tmp_path):
    monkeypatch.setenv("OPENPROOF_MODULES_DIR", str(mcp_module.parent))
    monkeypatch.setattr(webapi, "STATIC_ROOT", tmp_path / "static")
    server = webapi.WorkbenchServer(("127.0.0.1", 0), root=home, quiet=True)
    thread = threading.Thread(target=server.serve_forever,
                              kwargs={"poll_interval": 0.05}, daemon=True)
    thread.start()
    try:
        import urllib.request

        host, port = server.server_address[:2]
        with urllib.request.urlopen(
                f"http://{host}:{port}/api/tools/mcp?module_id=demo.mcp",
                timeout=10) as response:
            body = json.loads(response.read())
        assert response.status == 200
        assert body["tools"][0]["name"] == "add"
        assert body["demo"] is False
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
