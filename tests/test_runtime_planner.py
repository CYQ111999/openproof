"""Batch 2: natural-language goal -> checkable plan -> confirmed execution.

The tests here exercise the real workflow engine and real evidence files. No
result is set by hand: verdicts come from modules, direction_check comes from
``contract.classify_direction`` over independent facts.
"""

import json

import pytest
from _runtime_helpers import build_script_module

from openproof import cli
from openproof.runtime import contract, goalrun, planner, webapi
from openproof.runtime.evidence import EvidenceStore
from openproof.runtime.taskstore import find_task_directory

GOOD_EVIDENCE = (
    "run_dir.mkdir(parents=True, exist_ok=True)\n"
    "(run_dir / 'finding.json').write_text('{\"n\": 1}')\n"
    "print(json.dumps(envelope(evidence=[{'path': 'finding.json',"
    " 'type': 'json'}])))"
)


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
    (path / "app.py").write_text("print('hi')\n", encoding="utf-8")
    return path


def _plan(home, subject, mods=None, text="scan this project"):
    return planner.build_plan(text, subject=subject, root=home,
                              extra_dirs=(mods,) if mods else ())


# ---------------------------------------------------------------- structure


def test_plan_structure_is_valid(home, subject):
    plan = _plan(home, subject)
    assert planner.PLAN_ID_RE.match(plan.plan_id)
    assert plan.steps
    assert plan.goal.goal_id == plan.goal_id
    assert plan.risk_level in planner.RISK_LEVELS
    snapshot = plan.to_snapshot()
    assert snapshot["schema"] == planner.PLAN_SCHEMA
    assert snapshot["goal_id"] == plan.goal_id
    for step in snapshot["steps"]:
        assert {"tool", "path", "expected"} <= set(step)


def test_plan_snapshot_is_directly_classifiable(home, subject):
    plan = _plan(home, subject)
    assessment = contract.classify_direction(plan_snapshot=plan.to_snapshot())
    assert assessment.state == "normal"
    assert assessment.basis["plan_steps"] == len(plan.steps)


def test_dry_run_cli_has_no_side_effects(home, subject, capsys):
    code = cli.main(["goal", "run", "scan this project", "--subject", str(subject),
                     "--dry-run", "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["goal_id"].startswith("goal-")
    assert not (home / "goals").exists()
    assert not (home / "workspaces").exists()


# ---------------------------------------------------------------- approvals


def test_high_risk_step_skipped_without_confirmation(home, subject, tmp_path):
    mods = build_script_module(tmp_path / "mods", "demo.risk",
                               body=GOOD_EVIDENCE)
    plan = _plan(home, subject, mods=mods, text="deploy and publish this project")
    assert plan.risk_level == planner.RISK_HIGH or plan.needs_approval
    result = goalrun.run_plan(plan, root=home, extra_dirs=(mods,),
                              confirmed=False)
    assert result.executed == []
    assert result.skipped
    assert all(s["verdict"] == "SKIPPED" for s in result.skipped)
    assert result.verdict == "SKIPPED"
    assert (home / "goals" / f"{plan.goal_id}.json").is_file()


def test_ai_self_report_cannot_change_direction_check(home, subject):
    plan = _plan(home, subject)
    snapshot = plan.to_snapshot()
    # An AI actor "approves" an out-of-plan tool; the deterministic fold must
    # still call it an unauthorized deviation.
    assessment = contract.classify_direction(
        plan_snapshot=snapshot,
        tool_calls=[{"tool": "unapproved.tool"}],
        approvals=[{"actor": "ai", "decision": "approved", "kind": "deviation",
                    "tools": ["unapproved.tool"]}],
    )
    assert assessment.state == "unauthorized_deviation"
    from openproof.runtime.goalrun import _confirmation

    with pytest.raises(goalrun.GoalRunError):
        _confirmation(plan, "ai")


def test_missing_capability_is_skipped_not_pass(home, subject):
    from openproof.runtime.planner import PlanStep, replace

    plan = _plan(home, subject)
    plan = replace(
        plan,
        steps=(PlanStep(step_id="s1", tool="ghost.missing", path="result.json",
                        expected="never", module_id="ghost", capability="scan",
                        risk_level=planner.RISK_LOW, available=False,
                        reason="capability not installed"),),
    )
    result = goalrun.run_plan(plan, root=home, confirmed=True)
    assert result.executed == []
    assert result.skipped[0]["verdict"] == "SKIPPED"
    assert result.verdict == "SKIPPED"


# ---------------------------------------------------------------- end to end


def test_end_to_end_goal_to_direction_check(home, subject, tmp_path):
    mods = build_script_module(tmp_path / "mods", "demo.goal", body=GOOD_EVIDENCE)
    plan = _plan(home, subject, mods=mods, text="scan this project for issues")
    assert plan.steps[0].module_id == "demo.goal"

    result = goalrun.run_plan(plan, root=home, extra_dirs=(mods,),
                              confirmed=False)
    assert result.state == "succeeded"
    assert result.verdict in ("PASS", "WARNING", "FAIL")
    assert len(result.executed) == 1
    assert result.direction["state"] == "normal"
    assert result.evidence_checked

    # The task record carries all three batch-1 extension fields.
    directory = find_task_directory(result.run_id, home)
    record = json.loads((directory / "task.json").read_text(encoding="utf-8"))
    assert record["goal_id"] == plan.goal_id
    assert record["direction_version"] == plan.direction_version
    assert record["plan_snapshot"]["goal_id"] == plan.goal_id

    # Every evidence record reports a readable, independent direction_check.
    store = EvidenceStore(directory)
    for ev in store.all():
        assert ev.direction_check in contract.DIRECTION_CHECK_VALUES
        assert ev.direction_check == "normal"


def test_webapi_plans_and_from_plan(home, subject, tmp_path):
    # webapi has no extra_dirs by design: a browser client cannot choose module
    # paths. Put the real test module in the home's own module directory.
    mods = build_script_module(home / "modules", "demo.webplan",
                               body=GOOD_EVIDENCE)
    plan = planner.build_plan("scan this project", subject=subject, root=home,
                              module_ids=["demo.webplan"])
    generated = webapi.create_plan(home, {
        "text": "scan this project", "subject": str(subject),
    })
    assert generated["demo"] is False
    assert generated["plan"]["plan_id"]

    executed = webapi.execute_plan(home, {
        "plan": plan.to_dict(), "confirm": True,
    })
    assert executed["run"]["plan"]["goal_id"] == plan.goal_id
    assert executed["demo"] is False
