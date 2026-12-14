"""Execute a :mod:`planner` Plan through the existing workflow engine.

This module is an *orchestrator*, not a second engine. Every real step still
runs through :mod:`workflow` and :mod:`runner`; nothing here sets a verdict by
hand. What it adds is the bridge from the batch-1 contracts to execution:

* high-risk steps need an explicit, attributable confirmation before they run;
* the workflow task record carries ``goal_id`` / ``direction_version`` /
  ``plan_snapshot`` (written through ``taskstore.replaced``, no engine rewrite);
* OTel GenAI / AG-UI semantic events are emitted with ``contract.semantic_payload``;
* after execution every real Evidence record gets ``direction_check`` from
  ``contract.classify_direction`` -- never from an AI self-report.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from ..exit_codes import INCOMPLETE
from . import contract, events as eventbus, workflow
from .evidence import EvidenceStore
from .verdict import verdict_to_exit
from .planner import Plan, PlannerError, record_goal
from .taskstore import (
    TaskError,
    create_task,
    find_task_directory,
    load_task,
    save_task,
    task_dir,
    workspace_dir,
)

RUN_SCHEMA = "openproof.plan-run/1"
RUN_ID_RE = re.compile(r"^(?:t|planrun)-[0-9a-z-]+$")
PLAN_RUNS_DIR = "plan-runs"


class GoalRunError(ValueError):
    """A plan cannot be executed as requested."""


@dataclass
class PlanRun:
    run_id: str
    plan: Plan
    state: str
    verdict: Optional[str]
    verdict_code: Optional[int]
    workflow_id: str = ""
    direction: Dict[str, Any] = field(default_factory=dict)
    executed: List[Dict[str, Any]] = field(default_factory=list)
    skipped: List[Dict[str, Any]] = field(default_factory=list)
    evidence_checked: List[Dict[str, str]] = field(default_factory=list)
    task_directory: str = ""
    created_at: str = ""

    def __post_init__(self) -> None:
        if not self.run_id or not RUN_ID_RE.match(self.run_id):
            raise GoalRunError(f"invalid run id {self.run_id!r}")
        if not self.created_at:
            from ..models import utc_now_iso

            object.__setattr__(self, "created_at", utc_now_iso())

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": RUN_SCHEMA,
            "run_id": self.run_id,
            "plan": self.plan.to_dict(),
            "goal_id": self.plan.goal_id,
            "direction_version": self.plan.direction_version,
            "state": self.state,
            "verdict": self.verdict,
            "verdict_code": self.verdict_code,
            "workflow_id": self.workflow_id,
            "direction": self.direction,
            "executed": list(self.executed),
            "skipped": list(self.skipped),
            "evidence_checked": list(self.evidence_checked),
            "task_directory": self.task_directory,
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "PlanRun":
        if str(data.get("schema") or "") != RUN_SCHEMA:
            raise GoalRunError("unsupported plan-run schema")
        try:
            return cls(
                run_id=str(data["run_id"]),
                plan=Plan.from_dict(data["plan"]),
                state=str(data["state"]),
                verdict=data.get("verdict"),
                verdict_code=data.get("verdict_code"),
                workflow_id=str(data.get("workflow_id") or ""),
                direction=dict(data.get("direction") or {}),
                executed=list(data.get("executed") or []),
                skipped=list(data.get("skipped") or []),
                evidence_checked=list(data.get("evidence_checked") or []),
                task_directory=str(data.get("task_directory") or ""),
                created_at=str(data.get("created_at") or ""),
            )
        except (KeyError, TypeError, ValueError, PlannerError) as exc:
            raise GoalRunError(f"plan-run record is unreadable: {exc}") from exc


def runs_dir(root: Path) -> Path:
    return Path(root) / PLAN_RUNS_DIR


def save_plan_run(result: PlanRun, root: Path) -> None:
    base = runs_dir(root)
    base.mkdir(parents=True, exist_ok=True)
    target = base / f"{result.run_id}.json"
    target.write_text(
        json.dumps(result.to_dict(), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def load_plan_run(run_id: str, root: Path) -> Optional[PlanRun]:
    if not RUN_ID_RE.match(run_id or ""):
        raise GoalRunError(f"invalid run id {run_id!r}")
    path = runs_dir(root) / f"{run_id}.json"
    if not path.is_file():
        return None
    try:
        return PlanRun.from_dict(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError) as exc:
        raise GoalRunError(f"plan-run {run_id!r} is corrupt: {exc}") from exc


def _confirmation(plan: Plan, actor: str) -> contract.Approval:
    """Build the explicit, attributable record a high-risk step requires."""
    actor = (actor or "user").strip()
    if actor.lower() in ("ai", "assistant", "model", "self", "agent"):
        raise GoalRunError("an AI actor cannot confirm its own plan")
    return contract.Approval(
        actor=actor,
        decision="approved",
        kind="execution",
        target_version=plan.direction_version,
        tools=plan.allowed_tools,
        paths=plan.allowed_paths,
    )


def _executable_steps(plan: Plan, confirmed: bool) -> Tuple[List[Any], List[Dict[str, Any]]]:
    """Decide which steps may run; never silently promote a skipped step."""
    blocked: set = set()
    skipped: List[Dict[str, Any]] = []
    for step in plan.steps:
        reason = ""
        if not step.available:
            reason = step.reason or "capability is not installed"
        elif step.needs_approval and not confirmed:
            reason = "step needs explicit user confirmation"
        elif any(ref.get("node") in blocked for ref in step.inputs.values()):
            reason = "upstream step was skipped"
        if reason:
            blocked.add(step.step_id)
            skipped.append({
                "step_id": step.step_id,
                "tool": step.tool,
                "verdict": "SKIPPED",
                "reason": reason,
            })
    executable = [s for s in plan.steps if s.step_id not in blocked]
    return executable, skipped


def _workflow_payload(plan: Plan, steps: Sequence[Any]) -> Dict[str, Any]:
    ids = {s.step_id for s in steps}
    nodes: List[Dict[str, Any]] = []
    edges: List[Dict[str, str]] = []
    for index, step in enumerate(steps, start=1):
        node_inputs: Dict[str, Dict[str, str]] = {}
        for name, ref in step.inputs.items():
            upstream = str(ref.get("node") or "")
            if upstream in ids:
                node_inputs[name] = {
                    "node": upstream,
                    "output": str(ref.get("output") or "result.json"),
                }
                edges.append({"id": f"e{len(edges) + 1}",
                              "source": upstream, "target": step.step_id})
        nodes.append({
            "id": step.step_id,
            "module_id": step.module_id,
            "capability": step.capability,
            "label": step.tool,
            "inputs": node_inputs,
            "config": {},
        })
    return {
        "name": plan.goal.original_text[:workflow.MAX_NAME],
        "description": f"Generated from goal {plan.goal_id} / plan {plan.plan_id}",
        "subject": plan.subject,
        "nodes": nodes,
        "edges": edges,
    }


def _stamp_task(directory: Path, plan: Plan) -> None:
    """Write batch-1 fields into the real workflow task record."""
    task = load_task(directory)
    save_task(task.replaced(
        goal_id=plan.goal_id,
        direction_version=plan.direction_version,
        plan_snapshot=plan.to_snapshot(),
    ), directory)


def _classify(plan: Plan, root: Path, *, workflow_id: str,
              executed: Sequence[Dict[str, Any]],
              approval: Optional[contract.Approval]) -> Dict[str, Any]:
    """Fold independent signals; an AI self-report is never an approval."""
    events = eventbus.query(root, workflow_id=workflow_id, limit=2000)
    approvals: List[Dict[str, Any]] = []
    if approval is not None and approval.authorised:
        approvals.append(approval.to_dict())
    assessment = contract.classify_direction(
        plan_snapshot=plan.to_snapshot(),
        events=events,
        tool_calls=[{"tool": item["tool"]} for item in executed],
        # No fabricated file changes: if the subject did not change, the
        # observed set is genuinely empty and the basis records zero.
        file_changes=[],
        approvals=approvals,
    )
    return assessment.to_dict()


def _apply_direction_checks(root: Path, executed: Sequence[Dict[str, Any]],
                            state: str) -> List[Dict[str, str]]:
    checked: List[Dict[str, str]] = []
    for item in executed:
        task_id = item.get("task_id")
        if not task_id:
            continue
        try:
            directory = find_task_directory(task_id, root)
        except TaskError:
            continue
        store = EvidenceStore(directory)
        for record in store.all():
            updated = store.set_direction_check(record.evidence_id, state)
            checked.append({
                "evidence_id": updated.evidence_id,
                "task_id": task_id,
                "direction_check": updated.direction_check,
            })
    return checked


def run_plan(plan: Plan, *, root: Path, extra_dirs: Sequence[Path] = (),
             confirmed: bool = False, confirm_actor: str = "user",
             persist_goal: bool = True) -> PlanRun:
    """Execute a plan against real capabilities and record its direction.

    ``confirmed`` is the user's explicit decision for every high-risk step. The
    record written to the task is an :class:`contract.Approval` with a non-AI
    actor; without it high-risk steps are marked SKIPPED, never run.
    """
    root = Path(root)
    extra_dirs = tuple(Path(p) for p in extra_dirs)
    subject = Path(plan.subject).expanduser()
    if not subject.is_dir():
        raise GoalRunError(f"plan subject is not an existing directory: {subject}")

    executable, skipped = _executable_steps(plan, confirmed)
    approval = _confirmation(plan, confirm_actor) if confirmed else None
    if persist_goal:
        record_goal(root, plan.goal)

    if not executable:
        # A fully skipped plan is a real outcome, not a fake execution. Record
        # it as a task with an honest SKIPPED verdict.
        task = create_task(
            module_id="goal.planner", capability="run",
            subject={"kind": "goal", "locator": str(subject),
                     "goal_id": plan.goal_id, "plan_id": plan.plan_id},
            inputs={}, goal_id=plan.goal_id,
            direction_version=plan.direction_version,
            plan_snapshot=plan.to_snapshot(),
        )
        directory = task_dir(workspace_dir(str(subject), root), task.task_id)
        directory.mkdir(parents=True, exist_ok=True)
        verdict, code = "SKIPPED", verdict_to_exit("SKIPPED")
        save_task(task.replaced(state="succeeded", verdict=verdict,
                                verdict_code=code), directory)
        eventbus.publish(root, "TASK_CREATED", task_id=task.task_id,
                         payload={"goal_id": plan.goal_id, "skipped": len(skipped)})
        eventbus.publish(root, "TASK_SUCCEEDED", task_id=task.task_id,
                         payload={"verdict": verdict, "exit_code": code,
                                  "counts": {"skipped": len(skipped)}})
        direction = _classify(plan, root, workflow_id="", executed=[],
                              approval=approval)
        result = PlanRun(
            run_id=task.task_id, plan=plan, state="succeeded",
            verdict=verdict, verdict_code=code, direction=direction,
            skipped=skipped, task_directory=str(directory),
        )
        save_plan_run(result, root)
        return result

    payload = _workflow_payload(plan, executable)
    try:
        spec = workflow.parse_spec(payload)
        saved = workflow.save(spec, root=root, extra_dirs=extra_dirs)
    except (workflow.WorkflowError, workflow.WorkflowInvalid) as exc:
        raise GoalRunError(str(exc)) from exc

    run = workflow.prepare(saved, root=root)
    _stamp_task(run.task_directory, plan)

    eventbus.publish(root, "agent.invoked", task_id=run.run_id,
                     workflow_id=saved.workflow_id,
                     agent_id="openproof.planner",
                     payload=contract.semantic_payload(
                         "invoke_agent", name="openproof.planner"),
                     dedupe_key=f"agent:{plan.plan_id}:{run.run_id}")

    finished = workflow.execute(run, saved, root=root, extra_dirs=extra_dirs)
    by_id = {step.step_id: step for step in executable}
    executed: List[Dict[str, Any]] = []
    for node in finished.nodes:
        step = by_id.get(node.node_id)
        if step is None or node.state != "succeeded" or not node.task_id:
            # A node that did not actually run is not an executed tool call.
            skipped.append({
                "step_id": node.node_id, "tool": step.tool if step else node.module_id,
                "verdict": "SKIPPED",
                "reason": node.reason or "node did not produce a conclusion",
            })
            continue
        eventbus.publish(
            root, "tool.executed", task_id=node.task_id,
            workflow_id=saved.workflow_id, run_id=finished.run_id,
            node_id=node.node_id, module_id=node.module_id,
            capability=node.capability,
            payload=dict(contract.semantic_payload(
                "execute_tool", name=step.tool, call_id=node.node_id,
                result={"verdict": node.verdict}), tool=step.tool),
            dedupe_key=f"tool:{finished.run_id}:{node.node_id}",
        )
        executed.append({
            "step_id": node.node_id, "tool": step.tool,
            "task_id": node.task_id, "verdict": node.verdict,
            "evidence": node.evidence,
        })

    direction = _classify(plan, root, workflow_id=saved.workflow_id,
                          executed=executed, approval=approval)
    checked = _apply_direction_checks(root, executed, direction["state"])

    verdict = finished.verdict or ("ERROR" if finished.state == "failed" else None)
    code = finished.verdict_code
    if verdict is None and finished.state == "failed":
        code = INCOMPLETE
    result = PlanRun(
        run_id=finished.run_id, plan=plan,
        state=finished.state, verdict=verdict, verdict_code=code,
        workflow_id=saved.workflow_id, direction=direction,
        executed=executed, skipped=skipped, evidence_checked=checked,
        task_directory=str(finished.task_directory),
    )
    save_plan_run(result, root)
    return result
