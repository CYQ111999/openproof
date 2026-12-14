"""Batch 3: capability adapter seam + workflow canvas view state.

The tests here exercise a *real* built-in adapter: its manifest is written to
disk, discovered by the existing registry, selected by the planner, executed by
the real runner and produces verifiable evidence. The MCP stdio adapter is
explicitly design-state: its frames are checked against a mock session only,
never an external server.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from _runtime_helpers import REPO_ROOT

from openproof.runtime import adapters, goalrun, planner, registry
from openproof.runtime.evidence import EvidenceStore
from openproof.runtime.taskstore import find_task_directory


@pytest.fixture()
def home(tmp_path, monkeypatch):
    root = tmp_path / "home"
    root.mkdir()
    monkeypatch.setenv("OPENPROOF_HOME", str(root))
    monkeypatch.delenv("OPENPROOF_MODULES_DIR", raising=False)
    return root


@pytest.fixture()
def subject(tmp_path):
    directory = tmp_path / "subject"
    directory.mkdir()
    (directory / "a.py").write_text("print('a')\n# TODO: clean\n", encoding="utf-8")
    (directory / "b.txt").write_text("hello\nworld\n", encoding="utf-8")
    return directory


# ---------------------------------------------------------------------------
# contract
# ---------------------------------------------------------------------------


def test_all_builtin_adapters_honour_contract():
    for adapter in adapters.builtin_adapters():
        description = adapter.describe()
        assert description.schema == adapters.ADAPTER_CONTRACT_SCHEMA
        assert description.adapter_id
        assert set(description.to_dict()) == {
            "schema", "adapter_id", "name", "origin", "transports",
            "design_state", "detail",
        }
        manifests = adapter.discover()
        assert isinstance(manifests, tuple) and manifests
        assert all(m.schema == "openproof.module/1" for m in manifests)
        health = adapter.health()
        assert isinstance(health.healthy, bool)
        assert set(health.to_dict()) == {"healthy", "detail", "design_state"}


def test_mcp_adapter_is_design_state_and_refuses_real_invocation(tmp_path):
    adapter = adapters.McpStdioAdapter()
    assert adapter.describe().design_state is True
    assert adapter.health().healthy is False
    with pytest.raises(adapters.AdapterError, match="design state"):
        adapter.invoke("call", {}, run_dir=tmp_path)


# ---------------------------------------------------------------------------
# built-in adapter: real invocation
# ---------------------------------------------------------------------------


def test_localfile_adapter_materializes_and_invokes_for_real(home, subject, tmp_path):
    adapter = adapters.LocalFileAdapter()
    written = adapter.materialize(home / "modules")
    assert written == [home / "modules" / adapters.LOCALFILE_MODULE_ID]
    module_dir = written[0]
    assert (module_dir / "openproof.module.json").is_file()
    assert (module_dir / "adapter.py").is_file()

    run_dir = tmp_path / "run"
    outcome = adapter.invoke("scan", {}, run_dir=run_dir, subject=subject)
    assert outcome.design_state is False
    assert outcome.result.exit_code == 0
    assert outcome.result.transport == "subprocess"
    envelope = outcome.envelope
    assert envelope is not None
    assert envelope["module_id"] == adapters.LOCALFILE_MODULE_ID
    assert envelope["capability"] == "scan"
    assert envelope["status"] == "PASS"
    assert envelope["metrics"]["files"] == 2
    assert (run_dir / "inventory.json").is_file()
    recorded = json.loads((run_dir / "inventory.json").read_text(encoding="utf-8"))
    assert recorded["lines"] == 4


# ---------------------------------------------------------------------------
# manifest is consumable by registry + planner + runner (no parallel structure)
# ---------------------------------------------------------------------------


def test_adapter_manifest_discovered_by_existing_registry(home):
    adapters.LocalFileAdapter().materialize(home / "modules")
    entries = registry.discover(root=home)
    by_id = {entry.id: entry for entry in entries}
    assert adapters.LOCALFILE_MODULE_ID in by_id
    assert by_id[adapters.LOCALFILE_MODULE_ID].healthy
    cap_names = {c.name for c in by_id[adapters.LOCALFILE_MODULE_ID].manifest.capabilities}
    assert "scan" in cap_names


def test_planner_selects_adapter_capability_and_executes_with_evidence(home, subject):
    adapters.LocalFileAdapter().materialize(home / "modules")
    plan = planner.build_plan("scan this project", subject=subject, root=home)
    # adapter.localfile sorts before verify.builtin and is a real, installed cap.
    assert plan.steps[0].module_id == adapters.LOCALFILE_MODULE_ID
    assert plan.steps[0].capability == "scan"
    assert plan.steps[0].available

    result = goalrun.run_plan(plan, root=home, confirmed=False)
    assert result.state == "succeeded"
    assert len(result.executed) == 1
    assert result.evidence_checked

    # Evidence lives in the node's own task directory, not the workflow parent.
    directory = find_task_directory(result.executed[0]["task_id"], home)
    store = EvidenceStore(directory)
    evidence = store.all()
    assert evidence, "the adapter produced no recorded evidence"
    assert all(store.verify_object(e.evidence_id) for e in evidence)
    assert all(e.direction_check == result.direction["state"] for e in evidence)


# ---------------------------------------------------------------------------
# MCP stdio skeleton: protocol frames against a mock session (no server)
# ---------------------------------------------------------------------------


class _MockSession:
    """Records RPC calls and returns canned MCP responses; never a subprocess."""

    def __init__(self):
        self.calls = []
        self.notifications = []

    def rpc(self, method, params=None):
        self.calls.append((method, params or {}))
        if method == "initialize":
            return {"protocolVersion": "2024-11-05"}
        if method == "tools/list":
            return {"tools": [{
                "name": "echo",
                "description": "echo text",
                "inputSchema": {"type": "object", "properties": {
                    "text": {"type": "string"}},
                    "required": ["text"], "additionalProperties": False},
            }]}
        if method == "tools/call":
            return {"content": [{"type": "text",
                                 "text": (params or {}).get("arguments", {}).get("text", "")}],
                    "isError": False}
        raise AssertionError(f"unexpected rpc method {method!r}")

    def notify(self, method, params=None):
        self.notifications.append((method, params or {}))


def test_mcp_protocol_frames_match_stdio_shape():
    adapter = adapters.McpStdioAdapter()
    init = adapter.initialize_frame()
    assert init["jsonrpc"] == "2.0"
    assert init["method"] == "initialize"
    assert init["params"]["protocolVersion"] == "2024-11-05"
    assert init["params"]["clientInfo"]["name"] == "openproof"
    assert adapter.initialized_notification() == {
        "jsonrpc": "2.0", "method": "notifications/initialized", "params": {}}
    call = adapter.tool_call_frame("echo", {"text": "hi"}, request_id=7)
    assert call["id"] == 7
    assert call["method"] == "tools/call"
    assert call["params"] == {"name": "echo", "arguments": {"text": "hi"}}
    # Every frame is JSON-serialisable, i.e. valid stdio lines.
    for frame in (init, adapter.initialized_notification(), call):
        assert json.loads(json.dumps(frame)) == frame


def test_mcp_handshake_with_mock_session_returns_normalised_tool():
    adapter = adapters.McpStdioAdapter()
    session = _MockSession()
    outcome = adapter.invoke("call", {"text": "ping"}, run_dir=Path("."), session=session)
    assert outcome.design_state is True
    assert outcome.result.transport == "mcp_stdio"
    assert [name for name, _ in session.calls] == ["initialize", "tools/list", "tools/call"]
    assert session.notifications == [("notifications/initialized", {})]
    envelope = outcome.envelope
    assert envelope["design_state"] is True
    assert envelope["result"]["text"] == "ping"
    assert envelope["result"]["is_error"] is False
