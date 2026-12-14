"""Real multi-agent collaboration: serial relay + independent review.

This module is an *orchestrator* over the existing engine; it never invents a
verdict. Every agent step is a real single entry in a real
:mod:`planner.Plan`, executed once by :func:`goalrun.run_plan` through
:mod:`workflow` and :mod:`runner`. Agent A's persisted ``result.json`` becomes
agent B's ``upstream`` input via the workflow input resolver, and A's
:mod:`taskstore` handoff plus a :class:`contract.Memory` record carry textual
context on disk. Nothing is passed as an in-memory scratch object.

The independent reviewer re-folds :func:`contract.classify_direction` from
eventlog / tool-call facts (never from an agent's self-report) and writes the
result back to every evidence record's ``direction_check`` via :mod:`evidence`.
A reviewer role also runs its own real capability step (``gate``), so the
review verdict comes from an independent execution.

State is a small explicit machine persisted as a session record; cancellation
drops a marker that is folded into the read-back state. Conflicting conclusions
are kept with both evidence ids and are never merged automatically.

Reuses (does not rewrite): ``contract``, ``planner``, ``goalrun``, ``workflow``,
``verdict``, ``evidence``, ``taskstore``, ``registry`` and the unified event bus.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from ..models import utc_now_iso
from . import contract, events, goalrun, planner, registry, taskstore
from .evidence import EvidenceStore

COLLAB_SCHEMA = "openproof.collab/1"
SESSION_ID_RE = re.compile(r"^collab-[0-9a-f]{12}$")
SESSIONS_RELPATH = Path("collab") / "sessions"

STATES: Tuple[str, ...] = (
    "created", "running", "round", "reviewing", "aggregated",
    "done", "failed", "cancelled",
)
TERMINAL_STATES = frozenset({"done", "failed", "cancelled"})
_ALLOWED: Dict[str, frozenset] = {
    "created": frozenset({"running", "cancelled"}),
    "running": frozenset({"round", "reviewing", "failed", "cancelled"}),
    "round": frozenset({"round", "reviewing", "failed", "cancelled"}),
    "reviewing": frozenset({"aggregated", "failed", "cancelled"}),
    "aggregated": frozenset({"done", "failed", "cancelled"}),
    "done": frozenset(),
    "failed": frozenset(),
    "cancelled": frozenset(),
}

# Role aliases map a *role label* to capability-name hints. The actual
# capability id always comes from registry.discover -- no behaviour is
# hard-coded here, and an unmatched role is SKIPPED, never faked.
_ROLE_HINTS: Dict[str, Tuple[str, ...]] = {
    "verifier": ("scan", "verify", "check", "audit"),
    "scanner": ("scan", "verify", "check", "audit"),
    "summarizer": ("summarize", "summarise", "digest"),
    "reviewer": ("gate", "decision", "judge", "verify"),
    "gate": ("gate", "decision", "judge"),
}
_AI_ACTORS = frozenset({"ai", "assistant", "model", "self", "agent"})


class CollabError(ValueError):
    """A collaboration entity or transition is invalid."""


def taskstore_find(task_id: str, root: Path) -> Path:
    """Resolve a real task id to its directory via the existing store."""
    return taskstore.find_task_directory(task_id, root)


def _round_evidence_ids(task_id: str, root: Path) -> Tuple[str, ...]:
    """Evidence ids for a real agent step, from its persisted task directory.

    Capabilities that declare no outputs (e.g. scan/gate) still write a real
    ``result.json`` envelope. We register that file through the existing
    :class:`EvidenceStore` so every agent step carries verifiable evidence;
    nothing is fabricated -- the bytes and their hash come from the artifact.
    """
    directory = taskstore_find(task_id, root)
    store = EvidenceStore(directory)
    existing = tuple(rec.evidence_id for rec in store.all())
    if existing:
        return existing
    candidates = sorted(directory.glob("runs/*/result.json"))
    if not candidates:
        return ()
    rel = candidates[-1].relative_to(directory).as_posix()
    try:
        record = store.put_file(rel, type_="collab.result", redacted=True)
    except Exception:  # noqa: BLE001 - evidence must never make a run look PASS
        return ()
    return (record.evidence_id,)


def _text(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise CollabError(f"{name} must be a non-empty string")
    return value


def _strings(value: Any, name: str) -> Tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise CollabError(f"{name} must be a sequence of strings")
    return tuple(_text(item, f"{name}[{i}]") for i, item in enumerate(value))


# ---------------------------------------------------------------------------
# entities
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AgentRole:
    """One participant: a responsibility plus a real registry capability."""

    name: str
    duty: str
    capability: str              # registry capability id: "<module>.<capability>"
    inputs: Tuple[str, ...] = ()
    outputs: Tuple[str, ...] = ()
    available: bool = True
    reason: str = ""

    def __post_init__(self) -> None:
        _text(self.name, "role name")
        _text(self.duty, "role duty")
        _text(self.capability, "role capability")
        _strings(self.inputs, "role inputs")
        _strings(self.outputs, "role outputs")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name, "duty": self.duty, "capability": self.capability,
            "inputs": list(self.inputs), "outputs": list(self.outputs),
            "available": self.available, "reason": self.reason,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "AgentRole":
        return cls(
            name=str(data.get("name") or ""), duty=str(data.get("duty") or ""),
            capability=str(data.get("capability") or ""),
            inputs=tuple(data.get("inputs") or ()),
            outputs=tuple(data.get("outputs") or ()),
            available=bool(data.get("available", True)),
            reason=str(data.get("reason") or ""),
        )


@dataclass(frozen=True)
class Round:
    """One real agent step: task id, verdict and the evidence it produced."""

    index: int
    role: str
    capability: str
    state: str
    verdict: Optional[str] = None
    task_id: str = ""
    run_id: str = ""
    evidence_ids: Tuple[str, ...] = ()
    handoff_path: str = ""
    reason: str = ""
    self_claim: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "index": self.index, "role": self.role, "capability": self.capability,
            "state": self.state, "verdict": self.verdict, "task_id": self.task_id,
            "run_id": self.run_id, "evidence_ids": list(self.evidence_ids),
            "handoff_path": self.handoff_path, "reason": self.reason,
            "self_claim": self.self_claim,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Round":
        return cls(
            index=int(data.get("index", 0)), role=str(data.get("role") or ""),
            capability=str(data.get("capability") or ""),
            state=str(data.get("state") or "SKIPPED"),
            verdict=data.get("verdict"), task_id=str(data.get("task_id") or ""),
            run_id=str(data.get("run_id") or ""),
            evidence_ids=tuple(data.get("evidence_ids") or ()),
            handoff_path=str(data.get("handoff_path") or ""),
            reason=str(data.get("reason") or ""),
            self_claim=str(data.get("self_claim") or ""),
        )


@dataclass(frozen=True)
class Handoff:
    """A persisted handoff between two roles (handoff.md + memory + evidence)."""

    from_role: str
    to_role: str
    evidence_ids: Tuple[str, ...]
    memory_id: str
    path: str
    reason: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "from_role": self.from_role, "to_role": self.to_role,
            "evidence_ids": list(self.evidence_ids), "memory_id": self.memory_id,
            "path": self.path, "reason": self.reason,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Handoff":
        return cls(
            from_role=str(data.get("from_role") or ""),
            to_role=str(data.get("to_role") or ""),
            evidence_ids=tuple(data.get("evidence_ids") or ()),
            memory_id=str(data.get("memory_id") or ""),
            path=str(data.get("path") or ""), reason=str(data.get("reason") or ""),
        )


@dataclass(frozen=True)
class Conflict:
    """Two roles concluded differently; neither conclusion is auto-merged."""

    claims: Tuple[Dict[str, Any], ...]
    evidence_ids: Tuple[str, ...]

    def to_dict(self) -> Dict[str, Any]:
        return {"claims": [dict(c) for c in self.claims],
                "evidence_ids": list(self.evidence_ids)}

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Conflict":
        return cls(
            claims=tuple(dict(c) for c in (data.get("claims") or ())),
            evidence_ids=tuple(data.get("evidence_ids") or ()),
        )


@dataclass(frozen=True)
class CollabSession:
    """A persisted collaboration run, folded only from real task records."""

    session_id: str
    goal: str
    state: str
    roles: Tuple[AgentRole, ...]
    reviewer: str
    rounds: Tuple[Round, ...] = ()
    handoffs: Tuple[Handoff, ...] = ()
    conflicts: Tuple[Conflict, ...] = ()
    direction_check: str = "unchecked"
    review_verdict: Optional[str] = None
    plan_run_id: str = ""
    workflow_id: str = ""
    task_directory: str = ""
    created_at: str = field(default_factory=utc_now_iso)

    def __post_init__(self) -> None:
        if not SESSION_ID_RE.match(self.session_id or ""):
            raise CollabError(f"invalid session id {self.session_id!r}")
        _text(self.goal, "goal")
        if self.state not in STATES:
            raise CollabError(f"unknown session state {self.state!r}")
        contract.validate_direction_check(self.direction_check)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": COLLAB_SCHEMA, "session_id": self.session_id,
            "goal": self.goal, "state": self.state,
            "roles": [r.to_dict() for r in self.roles],
            "reviewer": self.reviewer,
            "rounds": [r.to_dict() for r in self.rounds],
            "handoffs": [h.to_dict() for h in self.handoffs],
            "conflicts": [c.to_dict() for c in self.conflicts],
            "direction_check": self.direction_check,
            "review_verdict": self.review_verdict,
            "plan_run_id": self.plan_run_id, "workflow_id": self.workflow_id,
            "task_directory": self.task_directory, "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "CollabSession":
        try:
            return cls(
                session_id=str(data["session_id"]), goal=str(data["goal"]),
                state=str(data.get("state") or "created"),
                roles=tuple(AgentRole.from_dict(r) for r in (data.get("roles") or ())),
                reviewer=str(data.get("reviewer") or "reviewer"),
                rounds=tuple(Round.from_dict(r) for r in (data.get("rounds") or ())),
                handoffs=tuple(Handoff.from_dict(h) for h in (data.get("handoffs") or ())),
                conflicts=tuple(Conflict.from_dict(c) for c in (data.get("conflicts") or ())),
                direction_check=str(data.get("direction_check") or "unchecked"),
                review_verdict=data.get("review_verdict"),
                plan_run_id=str(data.get("plan_run_id") or ""),
                workflow_id=str(data.get("workflow_id") or ""),
                task_directory=str(data.get("task_directory") or ""),
                created_at=str(data.get("created_at") or utc_now_iso()),
            )
        except (KeyError, TypeError, ValueError, contract.ContractError) as exc:
            raise CollabError(f"session record is unreadable: {exc}") from exc

    def transition(self, next_state: str) -> "CollabSession":
        if next_state not in STATES:
            raise CollabError(f"unknown state {next_state!r}")
        if next_state not in _ALLOWED[self.state]:
            raise CollabError(
                f"illegal transition {self.state!r} -> {next_state!r}")
        return replace(self, state=next_state)


# ---------------------------------------------------------------------------
# persistence
# ---------------------------------------------------------------------------


def sessions_dir(root: Path) -> Path:
    return Path(root) / SESSIONS_RELPATH


def _session_path(root: Path, session_id: str) -> Path:
    if not SESSION_ID_RE.match(session_id or ""):
        raise CollabError(f"invalid session id {session_id!r}")
    return sessions_dir(root) / f"{session_id}.json"


def _cancel_path(root: Path, session_id: str) -> Path:
    if not SESSION_ID_RE.match(session_id or ""):
        raise CollabError(f"invalid session id {session_id!r}")
    return sessions_dir(root) / f"{session_id}.cancel"


def save_session(session: CollabSession, root: Path) -> None:
    base = sessions_dir(root)
    base.mkdir(parents=True, exist_ok=True)
    _session_path(root, session.session_id).write_text(
        json.dumps(session.to_dict(), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def get_session(session_id: str, root: Path) -> Optional[CollabSession]:
    path = _session_path(root, session_id)
    if not path.is_file():
        return None
    try:
        session = CollabSession.from_dict(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError) as exc:
        raise CollabError(f"session {session_id!r} is corrupt: {exc}") from exc
    marker = _cancel_path(root, session_id)
    if marker.is_file() and session.state not in TERMINAL_STATES:
        # A cancellation marker is a fact; fold it into the read-back state.
        session = replace(session, state="cancelled")
    return session


def list_sessions(root: Path) -> List[CollabSession]:
    base = sessions_dir(root)
    if not base.is_dir():
        return []
    found: List[CollabSession] = []
    for path in sorted(base.glob("collab-*.json")):
        try:
            found.append(get_session(path.stem, root))  # type: ignore[arg-type]
        except CollabError:
            continue
    found = [s for s in found if s is not None]
    found.sort(key=lambda s: s.created_at, reverse=True)
    return found


def cancel_session(session_id: str, root: Path, *, reason: str = "user request"
                   ) -> Optional[CollabSession]:
    """Drop a cancellation marker and return the read-back state."""
    session = get_session(session_id, root)
    if session is None:
        return None
    base = sessions_dir(root)
    base.mkdir(parents=True, exist_ok=True)
    _cancel_path(root, session_id).write_text(
        f"{reason[:200]}\n{utc_now_iso()}\n", encoding="utf-8")
    events.publish(root, "collab.cancelled", task_id=session.plan_run_id or None,
                   agent_id=session.reviewer,
                   payload={"session_id": session_id, "reason": reason[:200]},
                   dedupe_key=f"collab:cancel:{session_id}")
    return get_session(session_id, root)


# ---------------------------------------------------------------------------
# role resolution (capability ids always come from registry)
# ---------------------------------------------------------------------------


def _discover_capabilities(root: Path, extra_dirs: Sequence[Path]
                           ) -> Dict[str, Dict[str, Any]]:
    found: Dict[str, Dict[str, Any]] = {}
    for entry in registry.discover(root=root, extra_dirs=tuple(extra_dirs)):
        for cap in entry.manifest.capabilities:
            full = f"{entry.id}.{cap.name}"
            found[full.lower()] = {
                "id": full, "module_id": entry.id, "capability": cap.name,
                "inputs": tuple(cap.inputs), "outputs": tuple(cap.outputs),
                "healthy": bool(entry.healthy),
            }
    return found


def _resolve_role(label: str, caps: Mapping[str, Dict[str, Any]], *, duty: str = ""
                  ) -> AgentRole:
    """Resolve a role label to a real capability, or return an unavailable role."""
    label = _text(label, "role label")
    lowered = label.strip().lower()
    match: Optional[Dict[str, Any]] = None
    if lowered in caps:
        match = caps[lowered]
    else:
        for full, meta in caps.items():
            if meta["capability"].lower() == lowered:
                match = meta
                break
    if match is None:
        hints = _ROLE_HINTS.get(lowered, (lowered,))
        for hint in hints:
            for meta in caps.values():
                if hint in meta["capability"].lower():
                    match = meta
                    break
            if match is not None:
                break
    if match is None:
        return AgentRole(name=label, duty=duty or label, capability="unresolved.capability",
                         available=False,
                         reason=f"no installed capability matches role {label!r}")
    if not match["healthy"]:
        return AgentRole(name=label, duty=duty or label, capability=match["id"],
                         inputs=match["inputs"], outputs=match["outputs"],
                         available=False, reason=f"capability {match['id']} is not healthy")
    return AgentRole(name=label, duty=duty or label, capability=match["id"],
                     inputs=match["inputs"], outputs=match["outputs"])


def resolve_roles(labels: Sequence[str], *, root: Path,
                  extra_dirs: Sequence[Path] = ()) -> List[AgentRole]:
    """Resolve role labels against the current registry (no disk writes)."""
    caps = _discover_capabilities(Path(root), tuple(Path(p) for p in extra_dirs))
    return [_resolve_role(label, caps, duty=f"participant {i + 1}")
            for i, label in enumerate(labels)]


# ---------------------------------------------------------------------------
# planning + execution
# ---------------------------------------------------------------------------


def _session_id(goal: str, roles: Sequence[str], reviewer: str) -> str:
    seed = "|".join([goal, *roles, reviewer])
    return "collab-" + hashlib.sha256(
        seed.encode("utf-8", "surrogatepass")).hexdigest()[:12]


def build_plan(goal: str, roles: Sequence[AgentRole], reviewer: AgentRole, *,
               subject: Path) -> planner.Plan:
    """Build a real serial-relay plan; unavailable roles become SKIPPED steps.

    Uses :mod:`planner` data structures only; it does not change the planner's
    rules or invent capabilities. A consumer with no upstream producer is
    marked unavailable so the engine records SKIPPED, never a fake PASS.
    """
    subject = Path(subject).expanduser()
    sid = _session_id(goal, [r.name for r in roles], reviewer.name)
    now = utc_now_iso()
    platform_goal = contract.Goal(
        goal_id="goal-" + sid[len("collab-"):],
        original_text=_text(goal, "goal"),
        confirmed_constraints=(), approved_at=now, mainline_version="v1",
    )
    steps: List[planner.PlanStep] = []
    previous: Optional[str] = None
    for index, role in enumerate(list(roles) + [reviewer], start=1):
        step_id = f"s{index}"
        needs_upstream = "upstream" in role.inputs
        available = role.available
        reason = role.reason
        if available and needs_upstream and previous is None:
            available = False
            reason = "role needs an upstream producer that is not in the relay"
        # capability id == "<module_id>.<capability>"; module ids themselves
        # may contain dots (verify.builtin), so split on the LAST separator.
        if "." in role.capability:
            module_id, capability = role.capability.rsplit(".", 1)
        else:
            module_id, capability = "", role.capability
        inputs: Dict[str, Dict[str, str]] = {}
        if available and needs_upstream and previous is not None:
            inputs["upstream"] = {"node": previous, "output": "result.json"}
        steps.append(planner.PlanStep(
            step_id=step_id,
            tool=role.capability,
            path="result.json",
            expected=f"{role.name}: {role.duty}",
            module_id=module_id, capability=capability,
            risk_level=planner.RISK_LOW, needs_approval=False,
            available=available, reason=reason, inputs=inputs,
        ))
        if available:
            previous = step_id
    digest = hashlib.sha256(sid.encode("utf-8")).hexdigest()[:12]
    return planner.Plan(
        plan_id="plan-" + digest, goal=platform_goal, subject=str(subject),
        steps=tuple(steps), direction_version="v1",
    )


def review_from_facts(*, plan_snapshot: Mapping[str, Any],
                      events: Sequence[Mapping[str, Any]],
                      tool_calls: Sequence[Mapping[str, Any]],
                      self_claims: Sequence[str] = ()) -> contract.DirectionAssessment:
    """Independent review: fold facts only; ``self_claims`` is never consulted.

    The explicit ``self_claims`` parameter documents the boundary: an agent's
    own claim is accepted as input but deliberately excluded from the fold, so
    it cannot change the review result.
    """
    del self_claims  # intentionally unused: no self-report reaches the fold
    return contract.classify_direction(
        plan_snapshot=plan_snapshot,
        events=list(events),
        tool_calls=[dict(call) for call in tool_calls],
        approvals=[],
    )


def detect_conflicts(rounds: Sequence[Round]) -> Tuple[Conflict, ...]:
    """Mark disagreement between agents; never merge the conclusions."""
    decisive = [r for r in rounds if r.verdict and r.verdict != "SKIPPED"]
    distinct = sorted({r.verdict for r in decisive})
    if len(distinct) < 2:
        return ()
    claims = tuple(
        {"role": r.role, "verdict": r.verdict,
         "evidence_ids": list(r.evidence_ids)}
        for r in decisive
    )
    evidence = tuple(dict.fromkeys(
        eid for r in decisive for eid in r.evidence_ids))
    return (Conflict(claims=claims, evidence_ids=evidence),)


def _write_relay_memory(root: Path, session: CollabSession,
                        rounds: Sequence[Round]) -> Tuple[Handoff, ...]:
    """Persist handoff.md + contract.Memory for each completed agent step."""
    handoffs: List[Handoff] = []
    base = sessions_dir(root) / session.session_id
    base.mkdir(parents=True, exist_ok=True)
    for index, current in enumerate(rounds):
        # A real task is enough: a SKIPPED task honestly has no evidence, and
        # its handoff must still record that fact rather than disappear.
        if not current.task_id:
            continue
        try:
            directory = taskstore.find_task_directory(current.task_id, root)
        except taskstore.TaskError:
            continue
        next_role = (rounds[index + 1].role
                     if index + 1 < len(rounds) else session.reviewer)
        memory_id = f"mem-{current.index:02d}-" + hashlib.sha256(
            "|".join(current.evidence_ids).encode("utf-8")).hexdigest()[:8]
        memory = contract.Memory(
            memory_id=memory_id, category="code_graph",
            source=f"collab:{session.session_id}:{current.role}",
            project_space=session.session_id, version="v1",
            retrieval_keys=(session.session_id, current.role,
                            *current.evidence_ids),
        )
        (base / f"{memory_id}.json").write_text(
            json.dumps(memory.to_dict(), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        markdown = (
            f"# Handoff: {current.role} -> {next_role}\n\n"
            f"- verdict: {current.verdict or 'none'}\n"
            f"- capability: {current.capability}\n"
            f"- evidence_ids: {', '.join(current.evidence_ids) or 'none'}\n"
            f"- memory_id: {memory_id}\n"
            f"- task_id: {current.task_id}\n"
        )
        path = taskstore.write_handoff(directory, markdown)
        handoffs.append(Handoff(
            from_role=current.role, to_role=next_role,
            evidence_ids=current.evidence_ids, memory_id=memory_id,
            path=str(path),
        ))
    return tuple(handoffs)


def run_session(goal: str, roles: Sequence[str], *, root: Path,
                reviewer: str = "reviewer", subject: Optional[Path] = None,
                extra_dirs: Sequence[Path] = (), dry_run: bool = False,
                self_claims: Sequence[str] = ()) -> CollabSession:
    """Create and execute a real serial-relay + independent-review session."""
    root = Path(root)
    labels = [_text(r, "role") for r in roles]
    if len(labels) < 2:
        raise CollabError("a collaboration needs at least two roles")
    reviewer = _text(reviewer, "reviewer")
    subject = Path(subject).expanduser() if subject is not None else root
    if not subject.is_dir() and not dry_run:
        raise CollabError(f"subject is not an existing directory: {subject}")

    resolved = resolve_roles(labels, root=root, extra_dirs=extra_dirs)
    review_role = _resolve_role(reviewer, _discover_capabilities(root, tuple(
        Path(p) for p in extra_dirs)), duty="independent reviewer")
    sid = _session_id(goal, labels, reviewer)
    session = CollabSession(session_id=sid, goal=goal, state="created",
                            roles=tuple(resolved), reviewer=reviewer)

    if dry_run:
        plan = build_plan(goal, resolved, review_role, subject=subject)
        return replace(
            session,
            rounds=tuple(Round(index=i, role=r.name, capability=r.capability,
                               state="SKIPPED" if not r.available else "planned",
                               reason=r.reason)
                         for i, r in enumerate(resolved + [review_role], start=1)),
        )

    plan = build_plan(goal, resolved, review_role, subject=subject)
    session = session.transition("running")
    session = session.transition("round")
    save_session(session, root)

    result = goalrun.run_plan(
        plan, root=root, extra_dirs=tuple(Path(p) for p in extra_dirs),
        confirmed=False,
    )

    by_step = {item["step_id"]: item for item in result.executed}
    skipped_by_step = {item["step_id"]: item for item in result.skipped}
    all_roles = list(resolved) + [review_role]
    rounds: List[Round] = []
    for index, role in enumerate(all_roles, start=1):
        step_id = f"s{index}"
        done = by_step.get(step_id)
        skipped = skipped_by_step.get(step_id)
        if done:
            # ``executed[].evidence`` is a count; the real ids live in the
            # task's evidence index, which is the only persisted source.
            evidence_ids: Tuple[str, ...] = ()
            node_task = str(done.get("task_id") or "")
            if node_task:
                try:
                    evidence_ids = _round_evidence_ids(node_task, root)
                except (taskstore.TaskError, OSError):
                    evidence_ids = ()
            rounds.append(Round(
                index=index, role=role.name, capability=role.capability,
                state="succeeded", verdict=done.get("verdict"),
                task_id=str(done.get("task_id") or ""), run_id=result.run_id,
                evidence_ids=evidence_ids,
                self_claim=(self_claims[index - 1]
                            if index - 1 < len(self_claims) else ""),
            ))
        else:
            rounds.append(Round(
                index=index, role=role.name, capability=role.capability,
                state="SKIPPED", verdict="SKIPPED", run_id=result.run_id,
                reason=(skipped or {}).get("reason") or role.reason or
                       "step did not produce a conclusion",
                self_claim=(self_claims[index - 1]
                            if index - 1 < len(self_claims) else ""),
            ))

    handoffs = _write_relay_memory(root, session, rounds)
    handoff_by_role = {h.from_role: h.path for h in handoffs}
    rounds = [replace(r, handoff_path=handoff_by_role.get(r.role, r.handoff_path))
              for r in rounds]

    # Independent review: re-fold from persisted facts, then write back.
    session = session.transition("reviewing")
    events_facts = events.query(root, workflow_id=result.workflow_id, limit=2000)
    tool_calls = [{"tool": item["tool"]} for item in result.executed]
    assessment = review_from_facts(
        plan_snapshot=plan.to_snapshot(), events=events_facts,
        tool_calls=tool_calls, self_claims=[r.self_claim for r in rounds],
    )
    checked = goalrun._apply_direction_checks(
        root, result.executed, assessment.state)
    del checked  # evidence write-back is the side effect we need
    # The relay may have registered a real result.json as evidence for steps
    # whose capability declares no outputs; write the review verdict to those
    # too so every visible evidence record carries the independent check.
    for round_ in rounds:
        if not round_.task_id or not round_.evidence_ids:
            continue
        try:
            store = EvidenceStore(taskstore_find(round_.task_id, root))
            for eid in round_.evidence_ids:
                if store.get(eid) is not None:
                    store.set_direction_check(eid, assessment.state)
        except (taskstore.TaskError, OSError):
            continue

    session = session.transition("aggregated")
    conflicts = detect_conflicts(rounds)
    failed = any(r.verdict in ("FAIL", "ERROR") for r in rounds) or \
        result.state == "failed"
    final = "failed" if failed else "done"
    session = replace(
        session, rounds=tuple(rounds), handoffs=handoffs, conflicts=conflicts,
        direction_check=assessment.state,
        review_verdict=rounds[-1].verdict if rounds else None,
        plan_run_id=result.run_id, workflow_id=result.workflow_id,
        task_directory=str(result.task_directory),
    ).transition(final)
    save_session(session, root)

    events.publish(
        root, "collab.aggregated", task_id=result.run_id,
        agent_id=reviewer, workflow_id=result.workflow_id,
        payload={"session_id": sid, "state": session.state,
                 "direction_check": assessment.state,
                 "conflicts": len(conflicts),
                 "evidence_ids": [e for r in rounds for e in r.evidence_ids]},
        dedupe_key=f"collab:aggregate:{sid}",
    )
    return get_session(sid, root) or session
