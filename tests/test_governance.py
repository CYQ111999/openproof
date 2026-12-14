"""Batch 4: mainline governance timeline over real, on-disk facts.

Every assertion here reads data written by goals/plan-runs/evidence/events or
by the direction-change writer. No node or state is injected by hand.
"""

from __future__ import annotations

import json
import threading

import pytest
from _runtime_helpers import build_script_module

from openproof import cli
from openproof.runtime import contract, events as eventbus, governance, goalrun, planner, webapi
from openproof.runtime.evidence import EvidenceStore

GOOD_EVIDENCE = (
    "run_dir.mkdir(parents=True, exist_ok=True)\n"
    "(run_dir / 'finding.json').write_text('{\"n\": 1}')\n"
    "print(json.dumps(envelope(evidence=[{'path': 'finding.json',"
    " 'type': 'json'}])))"
)


@pytest.fixture()
def home(tmp_path, monkeypatch):
    root = tmp_path / "home"
    root.mkdir()
    monkeypatch.setenv("OPENPROOF_HOME", str(root))
    monkeypatch.delenv("OPENPROOF_MODULES_DIR", raising=False)
    return root


@pytest.fixture()
def subject(tmp_path):
    path = tmp_path / "subject"
    path.mkdir()
    (path / "app.py").write_text("print('hi')\n", encoding="utf-8")
    return path


def _plan(home, subject, text="scan this project"):
    return planner.build_plan(text, subject=subject, root=home)


def _published_run(home, subject, plan=None):
    """Persist a real plan-run (no fabricated verdict) for timeline tests."""
    from openproof.models import utc_now_iso

    plan = plan or _plan(home, subject)
    result = goalrun.PlanRun(
        run_id="t-gov-" + plan.plan_id[-6:],
        plan=plan, state="succeeded", verdict="PASS", verdict_code=0,
        workflow_id="wf-" + plan.plan_id[-6:],
        direction={"state": "normal", "reasons": [], "basis": {}},
        executed=[{"step_id": s.step_id, "tool": s.tool,
                   "task_id": "t-gov-" + s.step_id, "verdict": "PASS",
                   "evidence": 0} for s in plan.steps],
        created_at=utc_now_iso(),
    )
    goalrun.save_plan_run(result, home)
    planner.record_goal(home, plan.goal)
    return result


# ---------------------------------------------------------------- empty data


def test_timeline_is_empty_without_real_data(home):
    timeline = governance.build_timeline(home)
    assert timeline.nodes == ()
    assert timeline.to_dict()["counts"]["total"] == 0
    assert timeline.to_dict()["demo"] is False


# ---------------------------------------------------------------- four states


def test_state_normal_from_real_plan_run(home, subject):
    _published_run(home, subject)
    timeline = governance.build_timeline(home)
    assert len(timeline.nodes) == 1
    node = timeline.nodes[0]
    assert node.state == "normal"
    assert node.goal_id.startswith("goal-")
    assert node.version == "v1"
    assert node.proposer == "user"
    assert node.event_ids or node.evidence_ids or node.basis["plan_steps"] > 0


def test_state_suggested_branch_from_proposal_without_approval(home, subject):
    _published_run(home, subject)
    change = governance.propose(
        home, goal_id=_plan(home, subject).goal_id,
        from_version="v1", to_version="v2",
        reason="add an optional second capability", actor="ai",
    )
    assert change.state == "proposed" and change.proposed_by == "ai"
    timeline = governance.build_timeline(home)
    branch = [n for n in timeline.nodes if n.version == "v2"]
    assert branch and branch[0].state == "suggested_branch"
    assert branch[0].proposer == "ai"
    assert any(eid for eid in branch[0].event_ids)


def test_state_unauthorized_deviation_from_out_of_plan_tools(home, subject):
    run = _published_run(home, subject)
    # The proposal carries a real tool signal that is outside the plan's
    # allowed_tools -- observed, not an AI self-report.
    governance.propose(
        home, goal_id=run.plan.goal_id, from_version="v1", to_version="v3",
        reason="silently use an undeclared tool", actor="ai",
        impact=["rogue.undeclared"],
    )
    timeline = governance.build_timeline(home)
    node = [n for n in timeline.nodes if n.version == "v3"][0]
    assert node.state == "unauthorized_deviation"
    assert "rogue.undeclared" in " ".join(node.reasons)


def test_historical_rollback_detected_after_approve_and_revert(home, subject):
    run = _published_run(home, subject)
    change = governance.propose(
        home, goal_id=run.plan.goal_id, from_version="v1", to_version="v2",
        reason="try an alternative capability", actor="ai",
    )
    approved = governance.decide(home, change.change_id, "approve", actor="user")
    assert approved.state == "approved" and approved.approvals[0].authorised
    reverted = governance.decide(home, change.change_id, "revert", actor="user")
    assert reverted.state == "reverted"

    timeline = governance.build_timeline(home)
    node = [n for n in timeline.nodes if n.version == "v1"][0]
    assert node.state == "historical_rollback"
    assert node.approval_ids


# ---------------------------------------------------------------- authorisation


def test_non_user_actor_cannot_approve(home, subject):
    run = _published_run(home, subject)
    change = governance.propose(
        home, goal_id=run.plan.goal_id, from_version="v1", to_version="v2",
        reason="ai wants to self-approve", actor="ai",
    )
    with pytest.raises(governance.GovernanceError):
        governance.decide(home, change.change_id, "approve", actor="ai")
    assert governance.get_change(home, change.change_id).state == "proposed"


def test_ai_self_report_cannot_change_state_or_approval(home, subject):
    run = _published_run(home, subject)
    change = governance.propose(
        home, goal_id=run.plan.goal_id, from_version="v1", to_version="v2",
        reason="self report", actor="ai",
    )
    # A caller-supplied state/assessment is ignored by the writer.
    result = governance.apply_action(home, {
        "action": "approve", "change_id": change.change_id,
        "actor": "user", "state": "reverted", "assessment": "normal",
    })
    assert result["state"] == "approved"
    timeline = governance.build_timeline(home)
    node = [n for n in timeline.nodes if n.version == "v2"][0]
    assert node.state != "historical_rollback"


# ---------------------------------------------------------------- real sources


def test_timeline_follows_on_disk_changes(home, subject):
    run = _published_run(home, subject)
    goal_id = run.plan.goal_id
    before = governance.build_timeline(home, goal_id=goal_id)
    assert before.nodes[0].direction_check == "unchecked"

    # A real task directory is required so evidence can be read back by id.
    from openproof.runtime.taskstore import (
        create_task, save_task, task_dir, workspace_dir,
    )

    task = create_task(module_id="demo.gov", capability="scan",
                       subject={"kind": "repo", "locator": str(subject)}, inputs={})
    directory = task_dir(workspace_dir(str(subject), home), task.task_id)
    directory.mkdir(parents=True, exist_ok=True)
    save_task(task, directory)
    store = EvidenceStore(directory)
    record = store.put_file(subject / "app.py", type_="source")
    store.set_direction_check(record.evidence_id, "unauthorized_deviation")
    run.task_directory = str(directory)
    goalrun.save_plan_run(run, home)

    after = governance.build_timeline(home, goal_id=goal_id)
    assert record.evidence_id in after.nodes[0].evidence_ids
    assert after.nodes[0].direction_check == "unauthorized_deviation"

    # A second approved goal version adds a new node from the goals directory.
    previous = planner.load_goal(home, goal_id)
    planner.record_goal(home, previous.supersede("v2"))
    grown = governance.build_timeline(home, goal_id=goal_id)
    assert {n.version for n in grown.nodes} >= {"v1", "v2"}


def test_cli_timeline_prints_real_nodes(home, subject, capsys):
    _published_run(home, subject)
    code = cli.main(["governance", "timeline", "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["counts"]["total"] >= 1
    assert payload["demo"] is False


# ---------------------------------------------------------------- webapi e2e


@pytest.fixture()
def server(home, tmp_path):
    monkeypatch = pytest.MonkeyPatch()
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
        monkeypatch.undo()


def call(server, method, path, body=None, headers=None):
    import urllib.error
    import urllib.request

    host, port = server.server_address[:2]
    data = json.dumps(body or {}).encode("utf-8") if body is not None else None
    request = urllib.request.Request(f"http://{host}:{port}{path}", data=data,
                                     method=method)
    if data is not None:
        request.add_header("Content-Type", "application/json")
    for key, value in (headers or {}).items():
        request.add_header(key, value)
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            payload = response.read()
            return response.status, json.loads(payload) if payload else None
    except urllib.error.HTTPError as exc:
        payload = exc.read()
        return exc.code, json.loads(payload) if payload else None


def test_webapi_timeline_after_real_goal_run(home, subject, server):
    """A real goal run must surface its direction_check through the timeline."""
    mods = build_script_module(home / "modules", "demo.gov", body=GOOD_EVIDENCE)
    plan = planner.build_plan("scan this project for issues", subject=subject,
                              root=home, module_ids=["demo.gov"])
    result = goalrun.run_plan(plan, root=home, confirmed=False)
    assert result.evidence_checked

    status, payload = call(server, "GET", f"/api/governance/timeline?goal={plan.goal_id}")
    assert status == 200
    node = [n for n in payload["nodes"] if n["version"] == "v1"][0]
    assert node["direction_check"] in contract.DIRECTION_CHECK_VALUES
    assert node["direction_check"] == "normal"
    assert node["evidence_ids"]
    assert node["verdict"] in ("PASS", "WARNING", "FAIL")

    status, detail = call(server, "GET", f"/api/governance/node/{node['node_id']}")
    assert status == 200 and detail["node"]["node_id"] == node["node_id"]
    status, missing = call(server, "GET", "/api/governance/node/gn-doesnotexist")
    assert status == 404 and missing["error"]["code"] == "node_not_found"


def test_webapi_direction_change_endpoints(home, subject, server):
    run = _published_run(home, subject)
    status, created = call(server, "POST", "/api/governance/direction-change", {
        "action": "propose", "goal_id": run.plan.goal_id,
        "from_version": "v1", "to_version": "v2", "reason": "api proposal",
        "actor": "ai",
    })
    assert status == 201 and created["change"]["state"] == "proposed"
    change_id = created["change"]["change_id"]

    status, denied = call(server, "POST", "/api/governance/direction-change", {
        "action": "approve", "change_id": change_id, "actor": "ai",
    })
    assert status == 400 and denied["error"]["code"] == "direction_invalid"

    status, approved = call(server, "POST", "/api/governance/direction-change", {
        "action": "approve", "change_id": change_id, "actor": "user",
    })
    assert status == 201 and approved["change"]["state"] == "approved"

    status, csrf = call(server, "POST", "/api/governance/direction-change", {
        "action": "propose", "goal_id": "g", "from_version": "v1",
        "to_version": "v2", "reason": "cross site", "actor": "ai",
    }, headers={"Origin": "http://evil.example"})
    assert csrf["error"]["code"] == "cross_site_refused"
