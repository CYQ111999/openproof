"""Zero-dependency platform contracts: goal, direction, task, memory, evidence.

This module is the *contract layer* requested by batch 1. It does not replace
``taskstore``, ``evidence``, ``verdict`` or ``eventlog``; it validates the five
entities those modules exchange and implements the deterministic direction
assessment that later planners/agents will consume.

Design constraints:

* standard library only;
* no AI self-report is accepted as proof -- the assessment folds plan snapshots,
  eventlog facts, tool calls, file changes and explicit user approvals;
* dotted event names follow the OTel GenAI / AG-UI semantic alignment documented
  in ``docs/EVENT_PROTOCOL.md`` but stay an independent implementation.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple, Union

from ..models import utc_now_iso
from . import eventlog

CONTRACT_SCHEMA = "openproof.contract/1"
GOAL_SCHEMA = "openproof.goal/1"
DIRECTION_SCHEMA = "openproof.direction/1"
MEMORY_SCHEMA = "openproof.memory/1"

GOAL_STATES: Tuple[str, ...] = ("approved", "superseded", "deprecated")
DIRECTION_CHANGE_STATES: Tuple[str, ...] = (
    "proposed", "approved", "rejected", "reverted", "superseded",
)
DIRECTION_VERDICTS: Tuple[str, ...] = (
    "normal", "suggested_branch", "unauthorized_deviation", "historical_rollback",
)
DIRECTION_CHECK_VALUES: Tuple[str, ...] = DIRECTION_VERDICTS + ("unchecked",)
APPROVAL_DECISIONS: Tuple[str, ...] = ("pending", "approved", "rejected", "reverted")
MEMORY_CATEGORIES: Tuple[str, ...] = ("chat", "skill", "wiki", "code_graph")
MEMORY_EXPIRY_POLICIES: Tuple[str, ...] = ("never", "session", "ttl")

_UNAUTHORISED_ACTORS = frozenset({"ai", "assistant", "model", "self", "agent"})
_BOOKKEEPING_KINDS = frozenset({"branch", "deviation", "rollback", "execution"})

# Event names are reserved contract values. Publishing them is a later batch;
# keeping them here means planners and tests cannot invent incompatible names.
SEMANTIC_OPERATIONS: Dict[str, str] = {
    "INVOKE_AGENT": "invoke_agent",
    "EXECUTE_TOOL": "execute_tool",
}
SEMANTIC_EVENT_TYPES: Dict[str, str] = {
    "invoke_agent": "agent.invoked",
    "execute_tool": "tool.executed",
}
SEMANTIC_FIELD_NAMES: Tuple[str, ...] = (
    "gen_ai.operation.name",
    "gen_ai.agent.name",
    "gen_ai.tool.name",
    "gen_ai.tool.call.id",
    "gen_ai.tool.arguments",
    "gen_ai.tool.result",
    "ag_ui.event_type",
)

_PROPOSAL_EVENTS = frozenset({
    "direction.proposal", "direction.proposed", "DIRECTION_PROPOSAL",
})
_ROLLBACK_EVENTS = frozenset({
    "direction.rollback", "direction.rolled_back", "DIRECTION_ROLLBACK",
})
_TOOL_EVENTS = frozenset({
    "tool.executed", "execute_tool", "ADAPTER_STARTED", "workflow.node.started",
})


class ContractError(ValueError):
    """A contract entity is malformed or an illegal transition was requested."""


def _text(value: Any, field_name: str, *, allow_empty: bool = False) -> str:
    if not isinstance(value, str):
        raise ContractError(f"{field_name} must be a string")
    if not value.strip() and not allow_empty:
        raise ContractError(f"{field_name} must not be empty")
    return value


def _iso_time(value: Any, field_name: str) -> str:
    text = _text(value, field_name)
    try:
        datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ContractError(f"{field_name} must be an ISO-8601 timestamp") from exc
    return text


def _strings(value: Any, field_name: str, *, required: bool = False) -> Tuple[str, ...]:
    if value is None:
        if required:
            raise ContractError(f"{field_name} must not be empty")
        return ()
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise ContractError(f"{field_name} must be a sequence of strings")
    result = tuple(_text(item, f"{field_name}[{i}]") for i, item in enumerate(value))
    if required and not result:
        raise ContractError(f"{field_name} must not be empty")
    return result


def _mapping(value: Any, field_name: str) -> Dict[str, Any]:
    if not isinstance(value, Mapping):
        raise ContractError(f"{field_name} must be a mapping")
    return dict(value)


def validate_direction_check(value: Any) -> str:
    """Validate the evidence-side direction consistency field."""
    if value not in DIRECTION_CHECK_VALUES:
        raise ContractError(
            f"direction_check must be one of {DIRECTION_CHECK_VALUES}, got {value!r}")
    return value


@dataclass(frozen=True)
class Goal:
    """A user-approved mainline baseline. Versions replace, never rewrite."""

    goal_id: str
    original_text: str
    confirmed_constraints: Tuple[str, ...]
    approved_at: str
    mainline_version: str
    deprecated_versions: Tuple[str, ...] = ()
    state: str = "approved"
    schema: str = GOAL_SCHEMA

    def __post_init__(self) -> None:
        _text(self.goal_id, "goal_id")
        _text(self.original_text, "original_text")
        _strings(self.confirmed_constraints, "confirmed_constraints")
        _iso_time(self.approved_at, "approved_at")
        _text(self.mainline_version, "mainline_version")
        _strings(self.deprecated_versions, "deprecated_versions")
        if self.state not in GOAL_STATES:
            raise ContractError(f"unknown goal state {self.state!r}")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": self.schema,
            "goal_id": self.goal_id,
            "original_text": self.original_text,
            "confirmed_constraints": list(self.confirmed_constraints),
            "approved_at": self.approved_at,
            "mainline_version": self.mainline_version,
            "deprecated_versions": list(self.deprecated_versions),
            "state": self.state,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Goal":
        raw = _mapping(data, "goal")
        return cls(
            goal_id=raw.get("goal_id"),
            original_text=raw.get("original_text"),
            confirmed_constraints=tuple(raw.get("confirmed_constraints") or ()),
            approved_at=raw.get("approved_at"),
            mainline_version=raw.get("mainline_version"),
            deprecated_versions=tuple(raw.get("deprecated_versions") or ()),
            state=str(raw.get("state", "approved")),
            schema=str(raw.get("schema", GOAL_SCHEMA)),
        )

    def supersede(self, new_version: str, *, approved_at: Optional[str] = None) -> "Goal":
        deprecated = list(self.deprecated_versions)
        if self.mainline_version not in deprecated:
            deprecated.append(self.mainline_version)
        return replace(
            self,
            mainline_version=_text(new_version, "new_version"),
            deprecated_versions=tuple(deprecated),
            approved_at=approved_at or utc_now_iso(),
            state="approved",
        )


@dataclass(frozen=True)
class Approval:
    """An explicit, attributable decision. AI actors can never authorize."""

    actor: str
    decision: str
    kind: str = "branch"
    decided_at: str = ""
    target_version: str = ""
    tools: Tuple[str, ...] = ()
    paths: Tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _text(self.actor, "actor")
        if self.decision not in APPROVAL_DECISIONS:
            raise ContractError(f"unknown approval decision {self.decision!r}")
        _text(self.kind, "kind")
        if self.decided_at:
            _iso_time(self.decided_at, "decided_at")
        _strings(self.tools, "tools")
        _strings(self.paths, "paths")

    @property
    def authorised(self) -> bool:
        return (self.decision in ("approved", "reverted")
                and self.actor.strip().lower() not in _UNAUTHORISED_ACTORS
                and self.kind in _BOOKKEEPING_KINDS)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "actor": self.actor,
            "decision": self.decision,
            "kind": self.kind,
            "decided_at": self.decided_at,
            "target_version": self.target_version,
            "tools": list(self.tools),
            "paths": list(self.paths),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Approval":
        raw = _mapping(data, "approval")
        return cls(
            actor=raw.get("actor"),
            decision=str(raw.get("decision", "pending")),
            kind=str(raw.get("kind", "branch")),
            decided_at=str(raw.get("decided_at") or ""),
            target_version=str(raw.get("target_version") or ""),
            tools=tuple(raw.get("tools") or ()),
            paths=tuple(raw.get("paths") or ()),
        )


@dataclass(frozen=True)
class DirectionChange:
    """A proposed or approved move away from the current mainline version."""

    change_id: str
    goal_id: str
    from_version: str
    to_version: str
    reason: str
    proposed_by: str
    state: str = "proposed"
    approvals: Tuple[Approval, ...] = ()
    assessment: Optional[str] = None
    impact: Tuple[str, ...] = ()
    evidence_ids: Tuple[str, ...] = ()
    created_at: str = field(default_factory=utc_now_iso)
    schema: str = DIRECTION_SCHEMA

    def __post_init__(self) -> None:
        for name, value in (("change_id", self.change_id), ("goal_id", self.goal_id),
                            ("from_version", self.from_version),
                            ("to_version", self.to_version), ("reason", self.reason)):
            _text(value, name)
        if self.proposed_by not in ("user", "ai"):
            raise ContractError("proposed_by must be 'user' or 'ai'")
        if self.state not in DIRECTION_CHANGE_STATES:
            raise ContractError(f"unknown direction state {self.state!r}")
        for item in self.approvals:
            if not isinstance(item, Approval):
                raise ContractError("approvals must contain Approval records")
        if self.assessment is not None:
            validate_direction_check(self.assessment)
        _strings(self.impact, "impact")
        _strings(self.evidence_ids, "evidence_ids")
        _iso_time(self.created_at, "created_at")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": self.schema,
            "change_id": self.change_id,
            "goal_id": self.goal_id,
            "from_version": self.from_version,
            "to_version": self.to_version,
            "reason": self.reason,
            "proposed_by": self.proposed_by,
            "state": self.state,
            "approvals": [item.to_dict() for item in self.approvals],
            "assessment": self.assessment,
            "impact": list(self.impact),
            "evidence_ids": list(self.evidence_ids),
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "DirectionChange":
        raw = _mapping(data, "direction_change")
        return cls(
            change_id=raw.get("change_id"),
            goal_id=raw.get("goal_id"),
            from_version=raw.get("from_version"),
            to_version=raw.get("to_version"),
            reason=raw.get("reason"),
            proposed_by=raw.get("proposed_by"),
            state=str(raw.get("state", "proposed")),
            approvals=tuple(Approval.from_dict(a) for a in (raw.get("approvals") or ())),
            assessment=raw.get("assessment"),
            impact=tuple(raw.get("impact") or ()),
            evidence_ids=tuple(raw.get("evidence_ids") or ()),
            created_at=raw.get("created_at") or utc_now_iso(),
            schema=str(raw.get("schema", DIRECTION_SCHEMA)),
        )

    def transition(self, next_state: str, *, approval: Optional[Approval] = None,
                   assessment: Optional[str] = None) -> "DirectionChange":
        if next_state not in DIRECTION_CHANGE_STATES:
            raise ContractError(f"unknown direction state {next_state!r}")
        if next_state not in _DIRECTION_TRANSITIONS[self.state]:
            raise ContractError(
                f"illegal direction transition {self.state!r} -> {next_state!r}")
        approvals = self.approvals + ((approval,) if approval else ())
        expected = {"approved": "approved", "rejected": "rejected",
                    "reverted": "reverted"}.get(next_state)
        if expected and not any(a.decision == expected and a.authorised for a in approvals):
            raise ContractError(f"{next_state} requires an explicit non-AI {expected} approval")
        decided_assessment = assessment if assessment is not None else self.assessment
        if decided_assessment is not None:
            validate_direction_check(decided_assessment)
        return replace(self, state=next_state, approvals=approvals,
                       assessment=decided_assessment)


_DIRECTION_TRANSITIONS: Dict[str, frozenset] = {
    "proposed": frozenset({"approved", "rejected"}),
    "approved": frozenset({"reverted", "superseded"}),
    "rejected": frozenset(),
    "reverted": frozenset(),
    "superseded": frozenset(),
}


@dataclass(frozen=True)
class Memory:
    """A local, versioned project-context record. No vector store, no embedding."""

    memory_id: str
    category: str
    source: str
    project_space: str
    version: str
    retrieval_keys: Tuple[str, ...]
    expiry_policy: str = "never"
    expires_at: Optional[str] = None
    created_at: str = field(default_factory=utc_now_iso)
    schema: str = MEMORY_SCHEMA

    def __post_init__(self) -> None:
        for name, value in (("memory_id", self.memory_id), ("source", self.source),
                            ("project_space", self.project_space),
                            ("version", self.version)):
            _text(value, name)
        if self.category not in MEMORY_CATEGORIES:
            raise ContractError(f"unknown memory category {self.category!r}")
        _strings(self.retrieval_keys, "retrieval_keys", required=True)
        if self.expiry_policy not in MEMORY_EXPIRY_POLICIES:
            raise ContractError(f"unknown memory expiry policy {self.expiry_policy!r}")
        if self.expiry_policy == "ttl":
            _iso_time(self.expires_at, "expires_at")
        elif self.expires_at is not None:
            raise ContractError(f"{self.expiry_policy} memory must not carry expires_at")
        _iso_time(self.created_at, "created_at")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": self.schema,
            "memory_id": self.memory_id,
            "category": self.category,
            "source": self.source,
            "project_space": self.project_space,
            "version": self.version,
            "retrieval_keys": list(self.retrieval_keys),
            "expiry_policy": self.expiry_policy,
            "expires_at": self.expires_at,
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Memory":
        raw = _mapping(data, "memory")
        return cls(
            memory_id=raw.get("memory_id"),
            category=raw.get("category"),
            source=raw.get("source"),
            project_space=raw.get("project_space"),
            version=raw.get("version"),
            retrieval_keys=tuple(raw.get("retrieval_keys") or ()),
            expiry_policy=str(raw.get("expiry_policy", "never")),
            expires_at=raw.get("expires_at"),
            created_at=raw.get("created_at") or utc_now_iso(),
            schema=str(raw.get("schema", MEMORY_SCHEMA)),
        )

    def is_expired(self, now: Optional[datetime] = None) -> bool:
        if self.expiry_policy != "ttl" or not self.expires_at:
            return False
        current = now or datetime.now().astimezone()
        deadline = datetime.fromisoformat(self.expires_at.replace("Z", "+00:00"))
        if deadline.tzinfo is None:
            deadline = deadline.astimezone()
        return current >= deadline


@dataclass(frozen=True)
class DirectionAssessment:
    """Deterministic fold of independent signals; never an AI self-report."""

    state: str
    reasons: Tuple[str, ...]
    basis: Dict[str, int]

    def to_dict(self) -> Dict[str, Any]:
        return {"state": self.state, "reasons": list(self.reasons),
                "basis": dict(self.basis)}


def semantic_payload(operation: str, *, name: str, call_id: Optional[str] = None,
                     arguments: Optional[Mapping[str, Any]] = None,
                     result: Optional[Any] = None) -> Dict[str, Any]:
    """Build the OTel GenAI / AG-UI aligned payload without importing either SDK."""
    canonical = SEMANTIC_OPERATIONS.get(operation, operation)
    if canonical not in SEMANTIC_EVENT_TYPES:
        raise ContractError(f"unknown semantic operation {operation!r}")
    _text(name, "name")
    payload: Dict[str, Any] = {
        "gen_ai.operation.name": canonical,
        "ag_ui.event_type": "TOOL_CALL_START" if canonical == "execute_tool" else "RUN_STARTED",
    }
    if canonical == "invoke_agent":
        payload["gen_ai.agent.name"] = name
    else:
        payload["gen_ai.tool.name"] = name
        if call_id:
            payload["gen_ai.tool.call.id"] = _text(call_id, "call_id")
        if arguments is not None:
            payload["gen_ai.tool.arguments"] = _mapping(arguments, "arguments")
        if result is not None:
            payload["gen_ai.tool.result"] = result
    return payload


def _records(value: Any, label: str) -> List[Mapping[str, Any]]:
    if value is None:
        return []
    if isinstance(value, Mapping):
        return [value]
    if isinstance(value, (str, bytes)) or not isinstance(value, Iterable):
        raise ContractError(f"{label} must be a sequence of records")
    return [_mapping(item, label) for item in value]


def _field(record: Mapping[str, Any], *names: str) -> Any:
    for name in names:
        if record.get(name) is not None:
            return record[name]
    for container in ("payload", "data"):
        nested = record.get(container)
        if isinstance(nested, Mapping):
            for name in names:
                if nested.get(name) is not None:
                    return nested[name]
    return None


def _event_type(record: Mapping[str, Any]) -> str:
    # An eventlog record has a legacy uppercase ``type`` at top level; a
    # planner may put the semantic dotted name in its payload. The specific
    # semantic name wins so direction signals are not hidden by ``TASK_NOTE``.
    for container in ("payload", "data"):
        nested = record.get(container)
        if isinstance(nested, Mapping) and nested.get("event_type"):
            return str(nested["event_type"])
    return str(record.get("event_type") or record.get("type") or "")


def _scope(values: Any, label: str) -> set:
    # Plan steps commonly declare one tool/path as a scalar; scopes also accept
    # lists. Both are a set of names, never a shell command.
    if isinstance(values, str):
        return {_text(values, label)}
    return set(_strings(values, label))


def _approval_from(record: Mapping[str, Any]) -> Approval:
    return Approval(
        actor=str(_field(record, "actor", "user") or ""),
        decision=str(_field(record, "decision", "status") or "pending"),
        kind=str(_field(record, "kind", "scope") or "branch"),
        decided_at=str(_field(record, "decided_at", "timestamp") or ""),
        target_version=str(_field(record, "target_version", "version") or ""),
        tools=tuple(_field(record, "tools") or ()),
        paths=tuple(_field(record, "paths") or ()),
    )


def classify_direction(*, plan_snapshot: Mapping[str, Any],
                       events: Optional[Iterable[Mapping[str, Any]]] = None,
                       events_path: Optional[Union[str, Path]] = None,
                       tool_calls: Optional[Iterable[Mapping[str, Any]]] = None,
                       file_changes: Optional[Iterable[Mapping[str, Any]]] = None,
                       approvals: Optional[Iterable[Mapping[str, Any]]] = None
                       ) -> DirectionAssessment:
    """Classify one direction change from independent, auditable signals.

    ``events_path`` is read through :mod:`eventlog` -- the same append-only
    source the rest of the runtime uses. ``AI`` actors in ``approvals`` are
    counted as input but never treated as authorisation.
    """
    plan = _mapping(plan_snapshot, "plan_snapshot")
    steps = _records(plan.get("steps"), "plan_snapshot.steps")
    allowed_tools = _scope(plan.get("allowed_tools"), "allowed_tools")
    allowed_paths = _scope(plan.get("allowed_paths"), "allowed_paths")
    for step in steps:
        allowed_tools |= _scope(_field(step, "tool", "tools"), "step.tool")
        allowed_paths |= _scope(_field(step, "path", "paths"), "step.path")
    current_version = str(plan.get("direction_version") or "")
    deprecated_versions = _scope(plan.get("deprecated_versions"), "deprecated_versions")

    from_events: List[Mapping[str, Any]] = []
    if events_path is not None:
        from_events.extend(eventlog.read_all(Path(events_path)))
    from_events.extend(_records(events, "events"))

    tool_records = _records(tool_calls, "tool_calls")
    change_records = _records(file_changes, "file_changes")
    approval_records = _records(approvals, "approvals")

    observed_tools: set = set()
    observed_paths: set = set()
    proposal_signals: List[str] = []
    rollback_signals: List[str] = []

    for record in tool_records:
        observed_tools |= _scope(_field(record, "tool", "tool_name", "name"), "tool_calls")
    for record in change_records:
        observed_paths |= _scope(_field(record, "path", "file"), "file_changes")
    for record in from_events:
        event_type = _event_type(record)
        if event_type in _PROPOSAL_EVENTS:
            proposal_signals.append(
                str(_field(record, "target_version", "version") or "proposed"))
            observed_tools |= _scope(_field(record, "tools"), "proposal.tools")
            observed_paths |= _scope(_field(record, "paths"), "proposal.paths")
        if event_type in _ROLLBACK_EVENTS:
            rollback_signals.append(
                str(_field(record, "target_version", "version") or "rollback"))
        if event_type in _TOOL_EVENTS:
            observed_tools |= _scope(_field(record, "tool", "tool_name"), "event.tool")

    parsed_approvals = [_approval_from(record) for record in approval_records]
    approved_tools: set = set()
    approved_paths: set = set()
    rollback_authorised = False
    branch_approved = False
    for approval in parsed_approvals:
        if not approval.authorised:
            continue
        if approval.kind == "rollback":
            rollback_authorised = True
        if approval.kind == "branch" and approval.decision == "approved":
            branch_approved = True
        if approval.kind in ("branch", "deviation", "execution"):
            approved_tools.update(approval.tools)
            approved_paths.update(approval.paths)

    extra_tools = sorted(observed_tools - allowed_tools - approved_tools)
    extra_paths = sorted(observed_paths - allowed_paths - approved_paths)
    reasons: List[str] = []
    basis = {
        "plan_steps": len(steps),
        "events": len(from_events),
        "tool_calls": len(tool_records),
        "file_changes": len(change_records),
        "approvals": len(parsed_approvals),
    }

    if rollback_signals or (current_version and current_version in deprecated_versions):
        if extra_tools or extra_paths:
            state = "unauthorized_deviation"
            reasons.append("rollback target was combined with unapproved tools or paths")
        elif rollback_authorised:
            state = "historical_rollback"
            reasons.append("rollback is recorded in eventlog and explicitly approved by a user")
        else:
            state = "unauthorized_deviation"
            reasons.append("rollback was observed without an explicit non-AI approval")
    elif extra_tools or extra_paths:
        state = "unauthorized_deviation"
        if extra_tools:
            reasons.append("tools outside the plan snapshot: " + ", ".join(extra_tools))
        if extra_paths:
            reasons.append("paths outside the plan snapshot: " + ", ".join(extra_paths))
    elif proposal_signals and not branch_approved:
        state = "suggested_branch"
        reasons.append("a branch was proposed but not executed outside the approved plan")
    else:
        state = "normal"
        reasons.append("observed tools and paths are covered by the plan or explicit approval")

    return DirectionAssessment(state=state, reasons=tuple(reasons), basis=basis)
