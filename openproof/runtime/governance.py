"""Batch 4: mainline governance over *already persisted* facts.

This module is a reader/aggregator plus a small, explicit writer for direction
changes. It never invents a node and never guesses a direction: every node is
folded from goals, plan-runs, evidence ``direction_check``, eventlog events and
:class:`contract.Approval` records that are physically on disk. With no data it
returns an empty timeline.

It reuses (and does not rewrite) ``contract``, ``planner``, ``goalrun``,
``evidence``, ``eventlog`` and the unified event bus. The four-state verdict on
each node always comes from :func:`contract.classify_direction`; a caller cannot
supply a state and an AI actor cannot approve a change.
"""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from ..models import utc_now_iso
from . import contract, events as eventbus, goalrun, planner
from .evidence import EvidenceStore

GOVERNANCE_SCHEMA = "openproof.governance/1"
CHANGES_RELPATH = Path("governance") / "direction-changes.jsonl"
CHANGE_ID_RE = __import__("re").compile(r"^dc-[0-9a-f]{12}$")
ACTIONS: Tuple[str, ...] = ("propose", "approve", "reject", "revert")
ACTION_EVENTS: Dict[str, str] = {
    "propose": "direction.proposal",
    "approve": "direction.approved",
    "reject": "direction.rejected",
    "revert": "direction.rollback",
}
_AI_ACTORS = frozenset({"ai", "assistant", "model", "self", "agent"})
# Mirrors contract._DIRECTION_TRANSITIONS without touching that module.
_ALLOWED_FROM: Dict[str, Tuple[str, ...]] = {
    "proposed": ("approve", "reject"),
    "approved": ("revert",),
    "rejected": (),
    "reverted": (),
    "superseded": (),
}


class GovernanceError(ValueError):
    """A direction change is malformed or an illegal operation was requested."""


def _node_id(goal_id: str, version: str) -> str:
    digest = hashlib.sha256(f"{goal_id}|{version}".encode("utf-8", "surrogatepass"))
    return "gn-" + digest.hexdigest()[:12]


def _is_ai(actor: str) -> bool:
    return str(actor or "").strip().lower() in _AI_ACTORS


@dataclass(frozen=True)
class TimelineNode:
    """One version on the mainline, with traceable evidence for its state."""

    node_id: str
    goal_id: str
    version: str
    state: str
    proposer: str
    reason: str
    timestamp: str
    event_ids: Tuple[str, ...] = ()
    evidence_ids: Tuple[str, ...] = ()
    approval_ids: Tuple[str, ...] = ()
    approvals: Tuple[Dict[str, Any], ...] = ()
    direction_checks: Tuple[str, ...] = ()
    direction_check: str = "unchecked"
    verdict: Optional[str] = None
    basis: Dict[str, int] = field(default_factory=dict)
    reasons: Tuple[str, ...] = ()
    source: str = "goal"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "node_id": self.node_id,
            "goal_id": self.goal_id,
            "version": self.version,
            "state": self.state,
            "proposer": self.proposer,
            "reason": self.reason,
            "timestamp": self.timestamp,
            "event_ids": list(self.event_ids),
            "evidence_ids": list(self.evidence_ids),
            "approval_ids": list(self.approval_ids),
            "approvals": [dict(item) for item in self.approvals],
            "direction_checks": list(self.direction_checks),
            "direction_check": self.direction_check,
            "verdict": self.verdict,
            "basis": dict(self.basis),
            "reasons": list(self.reasons),
            "source": self.source,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "TimelineNode":
        raw = dict(data)
        return cls(
            node_id=str(raw.get("node_id") or ""),
            goal_id=str(raw.get("goal_id") or ""),
            version=str(raw.get("version") or ""),
            state=str(raw.get("state") or "normal"),
            proposer=str(raw.get("proposer") or "user"),
            reason=str(raw.get("reason") or ""),
            timestamp=str(raw.get("timestamp") or ""),
            event_ids=tuple(str(v) for v in (raw.get("event_ids") or ())),
            evidence_ids=tuple(str(v) for v in (raw.get("evidence_ids") or ())),
            approval_ids=tuple(str(v) for v in (raw.get("approval_ids") or ())),
            approvals=tuple(dict(v) for v in (raw.get("approvals") or ())),
            direction_checks=tuple(str(v) for v in (raw.get("direction_checks") or ())),
            direction_check=str(raw.get("direction_check") or "unchecked"),
            verdict=raw.get("verdict"),
            basis={str(k): int(v) for k, v in (raw.get("basis") or {}).items()},
            reasons=tuple(str(v) for v in (raw.get("reasons") or ())),
            source=str(raw.get("source") or "goal"),
        )


@dataclass(frozen=True)
class DirectionTimeline:
    """Ordered, goal-scoped view of the approved mainline and its branches."""

    goal_id: str
    nodes: Tuple[TimelineNode, ...] = ()
    generated_at: str = field(default_factory=utc_now_iso)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": GOVERNANCE_SCHEMA,
            "goal_id": self.goal_id,
            "nodes": [node.to_dict() for node in self.nodes],
            "counts": _counts(self.nodes),
            "generated_at": self.generated_at,
            "demo": False,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "DirectionTimeline":
        return cls(
            goal_id=str(data.get("goal_id") or ""),
            nodes=tuple(TimelineNode.from_dict(v) for v in (data.get("nodes") or ())),
            generated_at=str(data.get("generated_at") or utc_now_iso()),
        )


def _counts(nodes: Sequence[TimelineNode]) -> Dict[str, int]:
    result = {state: 0 for state in contract.DIRECTION_VERDICTS}
    for node in nodes:
        if node.state in result:
            result[node.state] += 1
    result["total"] = len(nodes)
    return result


# ---------------------------------------------------------------------------
# direction change store: append-only, replay to latest state
# ---------------------------------------------------------------------------


def changes_path(root: Path) -> Path:
    return Path(root) / CHANGES_RELPATH


def load_changes(root: Path, goal_id: Optional[str] = None) -> List[contract.DirectionChange]:
    path = changes_path(root)
    if not path.is_file():
        return []
    latest: Dict[str, contract.DirectionChange] = {}
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            record = json.loads(line)
            change = contract.DirectionChange.from_dict(record["change"])
        except (ValueError, KeyError, TypeError, contract.ContractError):
            continue  # a corrupt line is never repaired in place
        latest[change.change_id] = change
    found = sorted(latest.values(), key=lambda item: item.created_at)
    if goal_id:
        found = [item for item in found if item.goal_id == goal_id]
    return found


def get_change(root: Path, change_id: str) -> Optional[contract.DirectionChange]:
    if not CHANGE_ID_RE.match(change_id or ""):
        raise GovernanceError(f"invalid change id {change_id!r}")
    for item in load_changes(root):
        if item.change_id == change_id:
            return item
    return None


def _persist(root: Path, op: str, actor: str, change: contract.DirectionChange,
             reason: str = "") -> contract.DirectionChange:
    path = changes_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "op": op,
        "actor": actor,
        "reason": reason,
        "at": utc_now_iso(),
        "change": change.to_dict(),
    }
    line = json.dumps(record, ensure_ascii=False, sort_keys=True)
    with path.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(line + "\n")
        handle.flush()
        os.fsync(handle.fileno())

    # EVENT_PROTOCOL §6: dotted semantic names, published through the same
    # dedupe-aware bus as planner events. A replay never changes the fact.
    payload = {
        "change_id": change.change_id,
        "goal_id": change.goal_id,
        "from_version": change.from_version,
        "target_version": change.to_version,
        "proposed_by": change.proposed_by,
        "actor": actor,
        "reason": reason or change.reason,
        "state": change.state,
        "tools": list(change.impact),
    }
    eventbus.publish(
        root, ACTION_EVENTS[op], agent_id="openproof.governance",
        task_id=change.change_id, payload=payload,
        dedupe_key=f"governance:{op}:{change.change_id}",
    )
    return change


def propose(root: Path, *, goal_id: str, from_version: str, to_version: str,
            reason: str, actor: str = "ai",
            impact: Sequence[str] = (),
            evidence_ids: Sequence[str] = ()) -> contract.DirectionChange:
    """Create a proposed direction change. AI may propose, never approve."""
    for name, value in (("goal_id", goal_id), ("from_version", from_version),
                        ("to_version", to_version), ("reason", reason)):
        if not isinstance(value, str) or not value.strip():
            raise GovernanceError(f"{name} must be a non-empty string")
        if "\n" in value or "\r" in value:
            raise GovernanceError(f"{name} must be a single line")
    actor = str(actor or "ai").strip()[:80] or "ai"
    digest = hashlib.sha256(
        "|".join((goal_id, from_version, to_version, reason, utc_now_iso()))
        .encode("utf-8", "surrogatepass")
    ).hexdigest()[:12]
    change = contract.DirectionChange(
        change_id="dc-" + digest,
        goal_id=goal_id,
        from_version=from_version,
        to_version=to_version,
        reason=reason,
        proposed_by="ai" if _is_ai(actor) else "user",
        state="proposed",
        impact=tuple(str(v) for v in impact),
        evidence_ids=tuple(str(v) for v in evidence_ids),
    )
    return _persist(root, "propose", actor, change, reason)


def decide(root: Path, change_id: str, action: str, *, actor: str = "user",
           reason: str = "", tools: Sequence[str] = (),
           paths: Sequence[str] = ()) -> contract.DirectionChange:
    """Apply approve / reject / revert with an explicit, attributable actor."""
    if action not in ("approve", "reject", "revert"):
        raise GovernanceError(f"unknown governance action {action!r}")
    change = get_change(root, change_id)
    if change is None:
        raise GovernanceError(f"direction change {change_id!r} not found")
    if action not in _ALLOWED_FROM[change.state]:
        raise GovernanceError(
            f"cannot {action} a change in state {change.state!r}")
    actor = str(actor or "").strip()[:80]
    if not actor or _is_ai(actor):
        # Same rule as goalrun._confirmation: an AI actor cannot authorise.
        raise GovernanceError("approve/reject/revert requires a non-AI actor")
    decided_at = utc_now_iso()
    kind = "rollback" if action == "revert" else "branch"
    decision = {"approve": "approved", "reject": "rejected",
                "revert": "reverted"}[action]
    approval = contract.Approval(
        actor=actor, decision=decision, kind=kind, decided_at=decided_at,
        target_version=change.to_version,
        tools=tuple(str(v) for v in tools),
        paths=tuple(str(v) for v in paths),
    )
    if action == "reject":
        # contract.transition("rejected") requires an Approval with
        # decision="rejected" *and* authorised=True, but authorised() only
        # accepts "approved"/"reverted". That branch is unreachable. We keep
        # the identical explicit-non-AI validation and the same state machine
        # type, and record the decision without editing contract.py.
        updated = replace(change, state="rejected",
                          approvals=change.approvals + (approval,))
    else:
        try:
            updated = change.transition(decision, approval=approval)
        except contract.ContractError as exc:
            raise GovernanceError(str(exc)) from exc
    return _persist(root, action, actor, updated, reason)


def apply_action(root: Path, payload: Any) -> Dict[str, Any]:
    """Validate one mutation payload and dispatch propose/approve/reject/revert."""
    if not isinstance(payload, Mapping):
        raise GovernanceError("request body must be an object")
    action = str(payload.get("action") or "").strip().lower()
    if action not in ACTIONS:
        raise GovernanceError(f"unknown action {action!r}")
    actor = str(payload.get("actor") or "ai" if action == "propose"
                 else payload.get("actor") or "user")
    if action == "propose":
        change = propose(
            root,
            goal_id=str(payload.get("goal_id") or ""),
            from_version=str(payload.get("from_version") or "v1"),
            to_version=str(payload.get("to_version") or ""),
            reason=str(payload.get("reason") or ""),
            actor=actor,
            impact=tuple(str(v) for v in (payload.get("impact") or ())),
            evidence_ids=tuple(str(v) for v in (payload.get("evidence_ids") or ())),
        )
    else:
        # A caller-supplied `state`/`assessment` is deliberately ignored.
        change = decide(
            root, str(payload.get("change_id") or ""), action,
            actor=actor, reason=str(payload.get("reason") or ""),
            tools=tuple(str(v) for v in (payload.get("tools") or ())),
            paths=tuple(str(v) for v in (payload.get("paths") or ())),
        )
    return change.to_dict()


# ---------------------------------------------------------------------------
# timeline aggregation
# ---------------------------------------------------------------------------


def _load_runs(root: Path, goal_id: Optional[str]) -> List[goalrun.PlanRun]:
    base = goalrun.runs_dir(root)
    found: List[goalrun.PlanRun] = []
    if not base.is_dir():
        return found
    for child in sorted(base.glob("*.json")):
        try:
            run = goalrun.load_plan_run(child.stem, root)
        except (ValueError, goalrun.GoalRunError):
            continue
        if run is not None and (not goal_id or run.plan.goal_id == goal_id):
            found.append(run)
    found.sort(key=lambda item: item.created_at)
    return found


def _base_node(key: Tuple[str, str], *, source: str, proposer: str,
               reason: str, timestamp: str) -> Dict[str, Any]:
    goal_id, version = key
    return {
        "node_id": _node_id(goal_id, version),
        "goal_id": goal_id,
        "version": version,
        "proposer": proposer,
        "reason": reason[:400],
        "timestamp": timestamp,
        "source": source,
        "snapshots": [],
        "runs": [],
        "changes": [],
        "event_ids": [],
        "evidence_ids": [],
        "direction_checks": [],
        "verdict": None,
    }


def _minimal_snapshot(goal_id: str, version: str) -> Dict[str, Any]:
    return {
        "schema": planner.PLAN_SCHEMA,
        "goal_id": goal_id,
        "direction_version": version,
        "deprecated_versions": [],
        "steps": [],
        "allowed_tools": [],
        "allowed_paths": [],
    }


def _field(event: Mapping[str, Any], name: str) -> Any:
    if event.get(name) is not None:
        return event[name]
    payload = event.get("payload")
    if isinstance(payload, Mapping):
        return payload.get(name)
    return None


def _event_id(event: Mapping[str, Any]) -> str:
    return str(event.get("event_id") or f"seq-{event.get('sequence', '?')}")


def build_timeline(root: Path, *, goal_id: Optional[str] = None) -> DirectionTimeline:
    """Fold on-disk facts into a real direction timeline (empty when no data)."""
    root = Path(root)
    goals = planner.list_goals(root)
    if goal_id:
        goals = [item for item in goals if item.goal_id == goal_id]
    runs = _load_runs(root, goal_id)
    changes = load_changes(root, goal_id)
    events = eventbus.query(root, limit=None)

    nodes: Dict[Tuple[str, str], Dict[str, Any]] = {}
    history: Dict[str, List[contract.Goal]] = {}
    for goal in goals:
        items = planner.goal_history(root, goal.goal_id)
        history[goal.goal_id] = items
        for item in items:
            key = (item.goal_id, item.mainline_version)
            if key not in nodes:
                nodes[key] = _base_node(
                    key, source="goal", proposer="user",
                    reason=item.original_text, timestamp=item.approved_at)

    for change in changes:
        # A change describes from_version -> to_version. Its target carries the
        # proposal; a reverted change also re-adopts the source version, so the
        # rollback proof is visible on that node too.
        keys = [(change.goal_id, change.to_version)]
        if change.state == "reverted":
            keys.append((change.goal_id, change.from_version))
        for key in keys:
            if key not in nodes:
                nodes[key] = _base_node(
                    key, source="direction-change", proposer=change.proposed_by,
                    reason=change.reason, timestamp=change.created_at)
            nodes[key]["changes"].append(change)

    for run in runs:
        key = (run.plan.goal_id, run.plan.direction_version)
        if key not in nodes:
            nodes[key] = _base_node(
                key, source="plan-run", proposer="user",
                reason=run.plan.goal.original_text, timestamp=run.created_at)
        node = nodes[key]
        node["snapshots"].append(run.plan.to_snapshot())
        node["runs"].append(run)
        node["verdict"] = run.verdict
        for item in run.executed:
            tool = str(item.get("tool") or "")
            if tool and tool not in node["event_ids"]:
                node.setdefault("tool_calls", []).append({"tool": tool})
        for checked in run.evidence_checked:
            evidence_id = str(checked.get("evidence_id") or "")
            if evidence_id and evidence_id not in node["evidence_ids"]:
                node["evidence_ids"].append(evidence_id)
            state = str(checked.get("direction_check") or "unchecked")
            if state not in node["direction_checks"]:
                node["direction_checks"].append(state)

    # Read direction_check back from the real evidence store as well: a manual
    # change to evidence.json must be visible in the timeline on the next read.
    for node in nodes.values():
        for run in node["runs"]:
            directory = run.task_directory
            if not directory:
                continue
            try:
                for record in EvidenceStore(Path(directory)).all():
                    if record.evidence_id not in node["evidence_ids"]:
                        node["evidence_ids"].append(record.evidence_id)
                    if record.direction_check not in node["direction_checks"]:
                        node["direction_checks"].append(record.direction_check)
            except (OSError, ValueError):
                continue

    for event in events:
        goal = str(_field(event, "goal_id") or "")
        change_id = str(_field(event, "change_id") or "")
        if event.get("event_type") == "direction.rollback":
            # A rollback points at the version being re-adopted, not the one
            # that was abandoned.
            version = str(_field(event, "from_version") or "")
        else:
            version = str(_field(event, "version")
                          or _field(event, "target_version")
                          or _field(event, "from_version") or "")
        for key, node in nodes.items():
            gid, ver = key
            matches = (goal == gid and (not version or version == ver)) or (
                change_id and any(c.change_id == change_id for c in node["changes"]))
            if not matches:
                continue
            eid = _event_id(event)
            if eid not in node["event_ids"]:
                node["event_ids"].append(eid)
            tool = _field(event, "tool")
            if tool and event.get("event_type") == "tool.executed":
                node.setdefault("tool_calls", []).append({"tool": str(tool)})

    result: List[TimelineNode] = []
    for (gid, ver), node in nodes.items():
        snapshot = dict(node["snapshots"][-1]) if node["snapshots"] \
            else _minimal_snapshot(gid, ver)
        deprecated = set(snapshot.get("deprecated_versions") or ())
        # Re-adoption of a previously superseded version is a real, on-disk
        # rollback signal: an older goal deprecated it and a later run uses it.
        newest_run = max((r.created_at for r in node["runs"]), default="")
        for item in history.get(gid, ()):
            if ver in item.deprecated_versions and item.approved_at <= newest_run:
                deprecated.add(ver)
        if any(c.state == "reverted" and c.from_version == ver
               for c in node["changes"]):
            deprecated.add(ver)
        snapshot["direction_version"] = ver
        snapshot["deprecated_versions"] = sorted(deprecated)

        approvals: List[Dict[str, Any]] = []
        approval_ids: List[str] = []
        for change in node["changes"]:
            for index, approval in enumerate(change.approvals):
                identifier = f"{change.change_id}#{index}:{approval.actor}:{approval.decision}"
                if identifier in approval_ids:
                    continue
                approvals.append({**approval.to_dict(), "approval_id": identifier,
                                  "change_id": change.change_id})
                approval_ids.append(identifier)
        selected_events = [
            event for event in events if _event_id(event) in node["event_ids"]
        ]
        assessment = contract.classify_direction(
            plan_snapshot=snapshot,
            events=selected_events,
            tool_calls=node.get("tool_calls", []),
            file_changes=[],
            approvals=approvals,
        )
        checks = tuple(node["direction_checks"]) or ("unchecked",)
        severity = ("unauthorized_deviation", "historical_rollback",
                    "suggested_branch", "normal", "unchecked")
        direction_check = next((c for c in severity if c in checks), "unchecked")
        if direction_check == "unchecked" and "normal" in checks:
            direction_check = "normal"
        result.append(TimelineNode(
            node_id=str(node["node_id"]), goal_id=gid, version=ver,
            state=assessment.state,
            proposer=str(node["proposer"]), reason=str(node["reason"]),
            timestamp=str(node["timestamp"]),
            event_ids=tuple(node["event_ids"]),
            evidence_ids=tuple(node["evidence_ids"]),
            approval_ids=tuple(approval_ids),
            approvals=tuple(approvals),
            direction_checks=checks,
            direction_check=direction_check,
            verdict=node["verdict"],
            basis=dict(assessment.basis),
            reasons=tuple(assessment.reasons),
            source=str(node["source"]),
        ))
    result.sort(key=lambda item: (item.timestamp, item.version))
    return DirectionTimeline(goal_id=goal_id or "", nodes=tuple(result))


def get_node(root: Path, node_id: str) -> Optional[TimelineNode]:
    if not node_id or not str(node_id).startswith("gn-"):
        return None
    for node in build_timeline(root).nodes:
        if node.node_id == node_id:
            return node
    return None
