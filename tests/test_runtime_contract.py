"""Batch-1 platform contracts: fields, state machines and deterministic assessment.

Nothing here imports a third-party package or touches the frontend. The tests that
mention CLI/webapi write a real task into a real OPENPROOF_HOME, then read it back
through the existing paths; that is the regression guard for the three additive
Task fields.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from _runtime_helpers import REPO_ROOT  # noqa: F401  (keeps sys.path[0] = repo root)

from openproof.runtime import contract, eventlog, taskstore, webapi
from openproof.runtime.contract import (
    Approval,
    ContractError,
    DirectionChange,
    Goal,
    Memory,
    semantic_payload,
)
from openproof.runtime.evidence import Evidence, EvidenceError, EvidenceStore


def _event(root, payload, *, task_id="t-contract"):
    path = Path(root) / "events.jsonl"
    eventlog.append(path, "TASK_NOTE", task_id=task_id, data=payload)
    return path


def _plan():
    return {
        "steps": [{"id": "n1", "tool": "scan", "path": "app.py"}],
        "allowed_tools": ["scan"],
        "allowed_paths": ["app.py"],
        "direction_version": "v1",
        "deprecated_versions": [],
    }


def test_goal_fields_validate_and_supersede_appends_history():
    goal = Goal(
        goal_id="g-1",
        original_text="Build a verifiable planner",
        confirmed_constraints=["zero dependencies", "user approval required"],
        approved_at="2026-12-14T10:00:00Z",
        mainline_version="v1",
    )
    second = goal.supersede("v2", approved_at="2026-12-14T11:00:00Z")
    assert second.mainline_version == "v2"
    assert second.deprecated_versions == ("v1",)
    assert goal.deprecated_versions == ()
    with pytest.raises(ContractError):
        Goal.from_dict({**goal.to_dict(), "state": "invented"})


def test_direction_change_transition_requires_non_ai_approval():
    change = DirectionChange(
        change_id="dc-1", goal_id="g-1", from_version="v1", to_version="v2",
        reason="cover a new capability", proposed_by="ai",
    )
    ai_claim = Approval(actor="ai", decision="approved", kind="branch")
    with pytest.raises(ContractError):
        change.transition("approved", approval=ai_claim)
    with pytest.raises(ContractError):
        change.transition("reverted")

    approved = change.transition(
        "approved",
        approval=Approval(actor="user", decision="approved", kind="branch"),
    )
    assert approved.state == "approved"
    assert approved.approvals[0].authorised is True
    assert DirectionChange.from_dict(approved.to_dict()).state == "approved"
    with pytest.raises(ContractError):
        approved.transition("approved")


def test_memory_categories_and_expiry_are_validated():
    memory = Memory(
        memory_id="m-1", category="code_graph", source="input/repo.py",
        project_space="ws-1", version="v3", retrieval_keys=["repo", "planner"],
        expiry_policy="ttl", expires_at="2020-01-01T00:00:00Z",
    )
    assert memory.is_expired() is True
    assert Memory.from_dict(memory.to_dict()).category == "code_graph"
    with pytest.raises(ContractError):
        Memory.from_dict({**memory.to_dict(), "category": "vibes"})
    with pytest.raises(ContractError):
        Memory.from_dict({**memory.to_dict(), "expiry_policy": "never"})


def test_task_extension_round_trips_and_keeps_cli_webapi_reads(tmp_path):
    task = taskstore.create_task(
        module_id="demo.check", capability="scan", subject={"kind": "repo", "locator": "x"},
        inputs={}, goal_id="g-1", direction_version="v2",
        plan_snapshot={"steps": [{"tool": "scan", "path": "app.py"}]},
    )
    directory = taskstore.workspace_dir("x", tmp_path) / "tasks" / task.task_id
    taskstore.save_task(task, directory)
    loaded = taskstore.load_task(directory)
    assert (loaded.goal_id, loaded.direction_version) == ("g-1", "v2")
    assert loaded.plan_snapshot["steps"][0]["tool"] == "scan"

    old = task.to_dict()
    old.pop("goal_id"); old.pop("direction_version"); old.pop("plan_snapshot")
    old_dir = directory.parent / "tasks" / "t-legacy"
    old_dir.mkdir(parents=True)
    (old_dir / "task.json").write_text(json.dumps(old), encoding="utf-8")
    legacy = taskstore.load_task(old_dir)
    assert legacy.goal_id is None and legacy.plan_snapshot == {}

    detail = webapi.build_task_detail(tmp_path, task.task_id)
    assert detail["task_id"] == task.task_id
    result = subprocess.run(
        [sys.executable, "-m", "openproof.cli", "task", "list"],
        cwd=REPO_ROOT,
        env={**os.environ, "OPENPROOF_HOME": str(tmp_path)},
        capture_output=True, text=True, timeout=60,
    )
    assert result.returncode == 0, result.stderr


def test_evidence_direction_check_preserves_integrity(tmp_path):
    artifact = tmp_path / "runs/r1/out.json"
    artifact.parent.mkdir(parents=True)
    artifact.write_bytes(b'{"ok": true}')
    store = EvidenceStore(tmp_path)
    record = store.put_file("runs/r1/out.json", type_="result")
    assert record.direction_check == "unchecked"
    assert store.verify_all()[record.evidence_id] is True

    updated = store.set_direction_check(record.evidence_id, "suggested_branch")
    assert updated.direction_check == "suggested_branch"
    assert updated.sha256 == record.sha256
    assert store.verify_all()[record.evidence_id] is True
    with pytest.raises(EvidenceError):
        store.set_direction_check(record.evidence_id, "ai_says_ok")
    raw = (tmp_path / "evidence/index.json").read_text(encoding="utf-8")
    assert "suggested_branch" in raw

    legacy = {**record.to_dict()}
    legacy.pop("direction_check")
    assert Evidence.from_dict(legacy).direction_check == "unchecked"


def test_semantic_payload_aligns_otel_and_ag_ui_field_names():
    agent = semantic_payload("invoke_agent", name="planner")
    tool = semantic_payload("execute_tool", name="scan", call_id="call-1",
                            arguments={"path": "app.py"})
    assert agent["gen_ai.operation.name"] == "invoke_agent"
    assert agent["gen_ai.agent.name"] == "planner"
    assert agent["ag_ui.event_type"] == "RUN_STARTED"
    assert tool["gen_ai.tool.call.id"] == "call-1"
    assert tool["gen_ai.tool.arguments"] == {"path": "app.py"}
    assert contract.SEMANTIC_EVENT_TYPES["execute_tool"] == "tool.executed"


def _assess(tmp_path, *, plan, event_data=None, tool_calls=(), changes=(), approvals=()):
    path = tmp_path / "events.jsonl"
    if event_data:
        eventlog.append(path, "TASK_NOTE", task_id="t-1", data=event_data)
    return contract.classify_direction(
        plan_snapshot=plan, events_path=path, tool_calls=tool_calls,
        file_changes=changes, approvals=approvals,
    )


def test_direction_four_states_normal(tmp_path):
    plan = {"steps": [{"tool": "scan", "path": "app.py"}],
            "allowed_tools": ["scan"], "allowed_paths": ["app.py"],
            "direction_version": "v1", "deprecated_versions": []}
    result = _assess(
        tmp_path, plan=plan,
        event_data={"event_type": "task.progress"},
        tool_calls=[{"tool": "scan"}],
        changes=[{"path": "app.py", "change_type": "modified"}],
        approvals=[{"actor": "user", "decision": "approved", "kind": "branch"}],
    )
    assert result.state == "normal"
    assert all(count > 0 for count in result.basis.values())


def test_direction_four_states_suggested_branch(tmp_path):
    plan = _plan()
    result = _assess(
        tmp_path, plan=plan,
        event_data={"event_type": "direction.proposal", "target_version": "v2"},
        tool_calls=[{"tool": "scan"}],
        changes=[{"path": "app.py", "change_type": "modified"}],
        approvals=[{"actor": "user", "decision": "pending", "kind": "branch"}],
    )
    assert result.state == "suggested_branch"
    assert result.basis["events"] == 1


def test_direction_four_states_unauthorized_deviation(tmp_path):
    plan = _plan()
    result = _assess(
        tmp_path, plan=plan,
        event_data={"event_type": "task.progress", "ai_assessment": "normal"},
        tool_calls=[{"tool": "deploy"}],
        changes=[{"path": "deploy.yaml", "change_type": "added"}],
        approvals=[{"actor": "ai", "decision": "approved", "kind": "deviation",
                    "tools": ["deploy"]}],
    )
    assert result.state == "unauthorized_deviation"
    assert any("deploy" in reason for reason in result.reasons)


def test_direction_four_states_historical_rollback(tmp_path):
    plan = {**_plan(), "direction_version": "v2", "deprecated_versions": ["v1"]}
    result = _assess(
        tmp_path, plan=plan,
        event_data={"event_type": "direction.rollback", "target_version": "v1"},
        tool_calls=[{"tool": "scan"}],
        changes=[{"path": "app.py", "change_type": "modified"}],
        approvals=[{"actor": "user", "decision": "reverted", "kind": "rollback",
                    "target_version": "v1"}],
    )
    assert result.state == "historical_rollback"
    assert "approved by a user" in result.reasons[0]
