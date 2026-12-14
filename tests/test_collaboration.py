"""Real multi-agent collaboration: state machine, serial relay, review, conflict.

All verdicts/evidence come from real goalrun/workflow tasks. No verdict is set
by hand and no demo session is fabricated.
"""

import json

import pytest
from _runtime_helpers import build_script_module

from openproof import cli
from openproof.runtime import collaboration as collab
from openproof.runtime import contract, events, webapi
from openproof.runtime.evidence import EvidenceStore


@pytest.fixture
def home(tmp_path, monkeypatch):
    path = tmp_path / "home"
    path.mkdir()
    monkeypatch.setenv("OPENPROOF_HOME", str(path))
    monkeypatch.delenv("OPENPROOF_MODULES_DIR", raising=False)
    return path


@pytest.fixture
def subject(tmp_path):
    path = tmp_path / "subject"
    path.mkdir()
    (path / "app.py").write_text("# TODO: demo\nprint('ok')\n", encoding="utf-8")
    return path


def _session(home, subject, roles=("verifier", "summarizer"), reviewer="gate"):
    return collab.run_session(
        "verify and summarize", list(roles), root=home,
        reviewer=reviewer, subject=subject,
    )


# ------------------------------------------------------------- role contract


def test_agent_role_contract_validation():
    role = collab.AgentRole(name="a", duty="do a", capability="verify.builtin.scan",
                            inputs=("upstream",), outputs=("result.json",))
    assert role.to_dict()["capability"] == "verify.builtin.scan"
    restored = collab.AgentRole.from_dict(role.to_dict())
    assert restored == role
    with pytest.raises(collab.CollabError):
        collab.AgentRole(name="", duty="x", capability="m.c")


def test_role_resolution_uses_registry_capability_ids(home):
    roles = collab.resolve_roles(["verifier", "summarizer"], root=home)
    assert [r.capability for r in roles] == [
        "verify.builtin.scan", "verify.builtin.summarize"]
    assert all(r.available for r in roles)
    missing = collab.resolve_roles(["not_a_real_role"], root=home)[0]
    assert not missing.available and missing.reason
    assert missing.capability == "unresolved.capability"


# ------------------------------------------------------------- state machine


def test_session_state_machine_and_round_numbers(home, subject):
    session = collab.CollabSession(
        session_id="collab-" + "a" * 12, goal="x", state="created",
        roles=(collab.AgentRole("a", "a", "m.c"),), reviewer="reviewer")
    assert session.transition("running").state == "running"
    with pytest.raises(collab.CollabError):
        collab.CollabSession.from_dict({**session.to_dict(), "state": "bogus"})
    with pytest.raises(collab.CollabError):
        session.transition("done")  # created -> done is not legal
    real = _session(home, subject)
    assert [r.index for r in real.rounds] == [1, 2, 3]
    assert real.rounds[-1].role == "gate"


def test_conflict_detection_preserves_both_evidence_ids():
    rounds = (
        collab.Round(1, "a", "m.scan", "succeeded", verdict="PASS",
                     evidence_ids=("ev-a",)),
        collab.Round(2, "b", "m.gate", "succeeded", verdict="FAIL",
                     evidence_ids=("ev-b",)),
    )
    conflicts = collab.detect_conflicts(rounds)
    assert len(conflicts) == 1
    assert set(conflicts[0].evidence_ids) == {"ev-a", "ev-b"}
    assert {c["verdict"] for c in conflicts[0].claims} == {"PASS", "FAIL"}


def test_no_conflict_when_agents_agree():
    rounds = (
        collab.Round(1, "a", "m.scan", "succeeded", verdict="PASS",
                     evidence_ids=("ev-a",)),
        collab.Round(2, "b", "m.gate", "succeeded", verdict="PASS",
                     evidence_ids=("ev-b",)),
    )
    assert collab.detect_conflicts(rounds) == ()


# --------------------------------------------------------- independent review


def test_self_claim_cannot_change_independent_review():
    # Build a plan allowing only tool "allowed.tool"; observe an unapproved
    # tool -> the fold must be unauthorized_deviation regardless of self-report.
    snapshot = {
        "schema": "plan", "goal_id": "g", "direction_version": "v1",
        "steps": [{"step_id": "s1", "tool": "allowed.tool", "path": "result.json"}],
        "allowed_tools": ["allowed.tool"], "allowed_paths": ["result.json"],
    }
    tool_calls = [{"tool": "rogue.tool"}]
    result = collab.review_from_facts(
        plan_snapshot=snapshot, events=[], tool_calls=tool_calls,
        self_claims=["normal", "PASS", "everything is fine"],
    )
    assert result.state == "unauthorized_deviation"
    clean = collab.review_from_facts(
        plan_snapshot=snapshot, events=[], tool_calls=[],
        self_claims=["unauthorized_deviation"],
    )
    assert clean.state == "normal"


def test_review_verdict_is_not_the_reviewed_agents_self_report(home, subject):
    session = _session(home, subject)
    reviewed = [r.verdict for r in session.rounds if r.role != "gate"]
    # The review direction_check comes from classify_direction over facts.
    assert session.direction_check in contract.DIRECTION_CHECK_VALUES
    assert session.review_verdict in ("PASS", "FAIL", "SKIPPED", "ERROR")
    assert session.rounds[-1].role == "gate"
    assert session.direction_check != "unchecked"
    assert set(reviewed) <= {"PASS", "FAIL", "SKIPPED", "ERROR"}


# -------------------------------------------------------------- real relay


def test_serial_relay_real_context_and_evidence(home, subject):
    session = _session(home, subject)
    assert session.state == "done"
    assert len(session.rounds) == 3
    assert all(r.task_id for r in session.rounds)
    assert all(r.evidence_ids for r in session.rounds)
    assert len(session.handoffs) == 3
    for handoff in session.handoffs:
        assert handoff.path.endswith("handoff.md")

    # A's real result.json is attached to B's input/ via the workflow resolver.
    b = session.rounds[1]
    b_dir = collab.taskstore_find(b.task_id, home)
    upstream = b_dir / "input" / "upstream"
    assert upstream.is_file()
    env = json.loads(upstream.read_text(encoding="utf-8"))
    assert env.get("module_id") == "verify.builtin"
    assert env.get("capability") == "scan"

    # Review result is written back to every evidence record.
    for r in session.rounds:
        store = EvidenceStore(collab.taskstore_find(r.task_id, home))
        for eid in r.evidence_ids:
            assert store.get(eid).direction_check == session.direction_check


def test_missing_capability_is_skipped_not_fake_pass(home, subject):
    roles = collab.resolve_roles(["verifier", "no_such_role"], root=home)
    assert roles[1].available is False
    plan = collab.build_plan("goal", roles, collab.resolve_roles(
        ["gate"], root=home)[0], subject=subject)
    skipped = [s for s in plan.steps if not s.available]
    assert any("no installed capability" in s.reason for s in skipped)
    session = collab.run_session(
        "goal", ["verifier", "no_real_cap"], root=home,
        reviewer="gate", subject=subject,
    )
    assert any(r.verdict == "SKIPPED" for r in session.rounds)
    assert not any(r.verdict == "PASS" for r in session.rounds
                   if r.role == "no_real_role")


# ------------------------------------------------------------- cancellation


def test_cancel_state_is_readable(home, subject):
    # A live (non-terminal) session is cancellable and the state reads back.
    live = collab.CollabSession(
        session_id="collab-" + "c" * 12, goal="live run", state="running",
        roles=(collab.AgentRole("a", "a", "m.c"),), reviewer="reviewer")
    collab.save_session(live, home)
    cancelled = collab.cancel_session(live.session_id, home, reason="test")
    assert cancelled is not None and cancelled.state == "cancelled"
    assert collab.get_session(live.session_id, home).state == "cancelled"
    assert collab._cancel_path(home, live.session_id).is_file()
    # A completed session is terminal: cancellation must not rewrite history.
    done = _session(home, subject)
    assert collab.cancel_session(done.session_id, home).state == "done"


# ---------------------------------------------------------------------- CLI


def test_cli_collab_run_dry_run(home, subject, capsys):
    code = cli.main([
        "collab", "run", "verify and summarize", "--roles", "verifier,summarizer",
        "--reviewer", "gate", "--subject", str(subject), "--dry-run", "--json",
    ])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["state"] == "created"
    assert [r["role"] for r in payload["rounds"]] == [
        "verifier", "summarizer", "gate"]
    assert collab.list_sessions(home) == []  # dry-run persists nothing


def test_cli_collab_real_run_output(home, subject, capsys):
    code = cli.main([
        "collab", "run", "verify and summarize", "--roles", "verifier,summarizer",
        "--reviewer", "gate", "--subject", str(subject), "--json",
    ])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["state"] == "done"
    assert len(payload["rounds"]) == 3
    assert all(r["task_id"] for r in payload["rounds"])
    assert payload["review_verdict"] in ("PASS", "FAIL", "SKIPPED", "ERROR")


# -------------------------------------------------------------------- webapi


def test_webapi_collab_sessions_lifecycle(home, subject):
    empty = webapi._collab_sessions(home)
    assert empty == {"sessions": [], "demo": False}

    created = webapi.create_collab_session(home, {
        "goal": "verify and summarize", "roles": ["verifier", "summarizer"],
        "reviewer": "gate", "subject": str(subject),
    })
    assert created["demo"] is False
    sid = created["session"]["session_id"]
    assert created["session"]["state"] == "done"

    listed = webapi._collab_sessions(home)
    assert [s["session_id"] for s in listed["sessions"]] == [sid]
    detail = webapi.collab_session(home, sid)
    assert detail["session"]["session_id"] == sid
    assert detail["demo"] is False

    # A completed session stays terminal; cancel it is a no-op on state.
    cancelled = webapi.cancel_collab_session(home, sid, {"reason": "test"})
    assert cancelled["session"]["state"] == "done"
    # A live session cancels and reads back through the same endpoint.
    live = collab.CollabSession(
        session_id="collab-" + "d" * 12, goal="live", state="running",
        roles=(collab.AgentRole("a", "a", "m.c"),), reviewer="reviewer")
    collab.save_session(live, home)
    live_result = webapi.cancel_collab_session(
        home, live.session_id, {"reason": "user request"})
    assert live_result["session"]["state"] == "cancelled"


def test_collab_events_are_published(home, subject):
    session = _session(home, subject)
    stream = events.query(root=home, limit=500)
    kinds = {e.get("event_type") for e in stream}
    assert "collab.aggregated" in kinds
    assert any(e.get("payload", {}).get("session_id") == session.session_id
               for e in stream if e.get("event_type") == "collab.aggregated")


# --------------------------------------------------------- unavailable role


def test_unavailable_role_is_skipped_not_fake_pass(home, subject):
    plan = collab.build_plan(
        "x",
        [collab.AgentRole("a", "a", "verify.builtin.scan"),
         collab.AgentRole("b", "b", "no.such.capability", available=False,
                          reason="capability is not installed")],
        collab.AgentRole("reviewer", "review", "verify.builtin.gate"),
        subject=subject,
    )
    skipped = [s for s in plan.steps if not s.available]
    assert skipped and skipped[0].reason
    session = collab.run_session(
        "x", ["verifier", "no_such_role"], root=home,
        reviewer="gate", subject=subject,
    )
    assert any(r.verdict == "SKIPPED" or r.state == "SKIPPED"
               for r in session.rounds)
    assert not all(r.verdict == "PASS" for r in session.rounds)


def test_session_roundtrip_and_cancel_readback(home, subject):
    session = _session(home, subject)
    restored = collab.CollabSession.from_dict(session.to_dict())
    assert restored == session
    live = collab.CollabSession(
        session_id="collab-" + "e" * 12, goal="live", state="round",
        roles=(collab.AgentRole("a", "a", "m.c"),), reviewer="reviewer")
    collab.save_session(live, home)
    cancelled = collab.cancel_session(live.session_id, home)
    assert cancelled is not None and cancelled.state == "cancelled"
    assert collab.get_session(live.session_id, home).state == "cancelled"
