"""Local, zero-dependency goal planner (batch 2).

The planner turns a natural-language goal into a *checkable* plan. It never calls
a paid model and never invents a capability: steps are derived only from the
capabilities currently discovered through :mod:`registry`. Anything it cannot
map to a real capability is marked ``needs_approval`` with high risk instead of
being silently treated as a certainty.

The emitted :meth:`Plan.to_snapshot` is deliberately shaped exactly like the
``plan_snapshot`` argument of :func:`contract.classify_direction`, so a plan can
be handed to the independent direction assessor without a translation layer.

Goal records reuse :class:`contract.Goal`. There is no parallel task structure:
goals get their own small append-only store here, while execution still writes
through ``taskstore``/``workflow``/``evidence``.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from ..models import utc_now_iso
from . import contract, registry

PLAN_SCHEMA = "openproof.plan/1"
GOAL_ID_RE = re.compile(r"^goal-[0-9a-f]{12}$")
PLAN_ID_RE = re.compile(r"^plan-[0-9a-f]{12}$")

RISK_LOW = "low"
RISK_MEDIUM = "medium"
RISK_HIGH = "high"
RISK_LEVELS = (RISK_LOW, RISK_MEDIUM, RISK_HIGH)

# Local intent templates. Each entry is (intent, capability hint, keywords).
# Only the *idea* of intent templates is borrowed; there is no external model
# or copied third-party rule table involved.
_INTENT_RULES: Tuple[Tuple[str, Tuple[str, ...], Tuple[str, ...]], ...] = (
    ("verify", ("scan", "verify", "check", "audit"), (
        "scan", "scanner", "verify", "verification", "check", "audit",
        "检查", "扫描", "审计", "验证", "安全", "依赖", "质量",
    )),
    ("summarise", ("summarize", "summarise", "digest"), (
        "summar", "digest", "recap", "总结", "摘要", "汇总", "报告",
    )),
    ("decide", ("gate", "decision", "judge"), (
        "gate", "decision", "judge", "门禁", "判定", "把关", "结论",
    )),
)

_DANGEROUS = (
    "deploy", "publish", "release", "delete", "remove", "wipe", "upload",
    "push", "deploy", "部署", "发布", "上线", "删除", "清理", "上传", "推送",
    "公网", "不可逆",
)


class PlannerError(ValueError):
    """A plan or goal payload is malformed."""


# ---------------------------------------------------------------------------
# goal store: append-only, no rewrite of history
# ---------------------------------------------------------------------------


def goals_dir(root: Path) -> Path:
    return Path(root) / "goals"


def _goal_path(root: Path, goal_id: str) -> Path:
    if not GOAL_ID_RE.match(goal_id or ""):
        raise PlannerError(f"invalid goal id {goal_id!r}")
    base = goals_dir(root).resolve()
    candidate = (base / f"{goal_id}.json").resolve()
    try:
        candidate.relative_to(base)
    except ValueError:
        raise PlannerError("goal path escapes the goals directory") from None
    return candidate


def _history_path(root: Path, goal_id: str) -> Path:
    return _goal_path(root, goal_id).with_suffix(".history.jsonl")


def new_goal_id(seed: str = "") -> str:
    digest = hashlib.sha256(
        (seed + "|" + utc_now_iso()).encode("utf-8", "surrogatepass")
    ).hexdigest()[:12]
    return "goal-" + digest


def load_goal(root: Path, goal_id: str) -> Optional[contract.Goal]:
    path = _goal_path(root, goal_id)
    if not path.is_file():
        return None
    try:
        return contract.Goal.from_dict(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError, contract.ContractError) as exc:
        raise PlannerError(f"goal {goal_id!r} is unreadable: {exc}") from exc


def goal_history(root: Path, goal_id: str) -> List[contract.Goal]:
    path = _history_path(root, goal_id)
    if not path.is_file():
        current = load_goal(root, goal_id)
        return [current] if current else []
    found: List[contract.Goal] = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            found.append(contract.Goal.from_dict(json.loads(line)))
        except (ValueError, contract.ContractError):
            continue
    return found


def record_goal(root: Path, goal: contract.Goal) -> contract.Goal:
    """Persist one goal version without ever rewriting an older version."""
    path = _goal_path(root, goal.goal_id)
    history = _history_path(root, goal.goal_id)
    payload = json.dumps(goal.to_dict(), ensure_ascii=False, sort_keys=True) + "\n"
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        existing = path.read_text(encoding="utf-8") if path.is_file() else ""
        if existing.strip() != payload.strip():
            with history.open("a", encoding="utf-8") as handle:
                handle.write(existing if existing.strip() else "")
                if existing.strip() and not existing.endswith("\n"):
                    handle.write("\n")
                handle.write(payload)
            path.write_text(payload, encoding="utf-8")
    except OSError as exc:
        raise PlannerError(f"could not persist goal {goal.goal_id}: {exc}") from exc
    return goal


def list_goals(root: Path) -> List[contract.Goal]:
    base = goals_dir(root)
    if not base.is_dir():
        return []
    found: List[contract.Goal] = []
    for child in sorted(base.glob("goal-*.json")):
        try:
            found.append(contract.Goal.from_dict(
                json.loads(child.read_text(encoding="utf-8"))))
        except (OSError, ValueError, contract.ContractError):
            continue
    found.sort(key=lambda g: g.approved_at, reverse=True)
    return found


# ---------------------------------------------------------------------------
# plan entities
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PlanStep:
    step_id: str
    tool: str
    path: str
    expected: str
    module_id: str = ""
    capability: str = ""
    risk_level: str = RISK_LOW
    needs_approval: bool = False
    available: bool = True
    reason: str = ""
    inputs: Dict[str, Dict[str, str]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for name, value in (("step_id", self.step_id), ("tool", self.tool),
                            ("path", self.path), ("expected", self.expected)):
            if not isinstance(value, str) or not value.strip():
                raise PlannerError(f"{name} must be a non-empty string")
        if self.risk_level not in RISK_LEVELS:
            raise PlannerError(f"unknown risk level {self.risk_level!r}")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "step_id": self.step_id,
            "tool": self.tool,
            "path": self.path,
            "expected": self.expected,
            "module_id": self.module_id,
            "capability": self.capability,
            "risk_level": self.risk_level,
            "needs_approval": self.needs_approval,
            "available": self.available,
            "reason": self.reason,
            "inputs": {k: dict(v) for k, v in self.inputs.items()},
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "PlanStep":
        raw = dict(data)
        raw["inputs"] = {
            str(k): dict(v) for k, v in (raw.get("inputs") or {}).items()
            if isinstance(v, Mapping)
        }
        allowed = {"step_id", "tool", "path", "expected", "module_id",
                   "capability", "risk_level", "needs_approval", "available",
                   "reason", "inputs"}
        return cls(**{k: v for k, v in raw.items() if k in allowed})


@dataclass(frozen=True)
class Plan:
    plan_id: str
    goal: contract.Goal
    subject: str
    steps: Tuple[PlanStep, ...]
    direction_version: str
    deprecated_versions: Tuple[str, ...] = ()
    created_at: str = field(default_factory=utc_now_iso)
    schema: str = PLAN_SCHEMA

    def __post_init__(self) -> None:
        if not PLAN_ID_RE.match(self.plan_id or ""):
            raise PlannerError(f"invalid plan id {self.plan_id!r}")
        if not isinstance(self.subject, str) or not self.subject.strip():
            raise PlannerError("plan needs a subject")
        if not self.steps:
            raise PlannerError("plan needs at least one step")
        if not self.direction_version:
            raise PlannerError("plan needs a direction_version")

    @property
    def goal_id(self) -> str:
        return self.goal.goal_id

    @property
    def allowed_tools(self) -> Tuple[str, ...]:
        return tuple(dict.fromkeys(s.tool for s in self.steps if s.available))

    @property
    def allowed_paths(self) -> Tuple[str, ...]:
        return tuple(dict.fromkeys(s.path for s in self.steps if s.available))

    @property
    def risk_level(self) -> str:
        if any(s.risk_level == RISK_HIGH for s in self.steps):
            return RISK_HIGH
        if any(s.risk_level == RISK_MEDIUM for s in self.steps):
            return RISK_MEDIUM
        return RISK_LOW

    @property
    def needs_approval(self) -> bool:
        return any(s.needs_approval for s in self.steps)

    def to_snapshot(self) -> Dict[str, Any]:
        """The exact ``plan_snapshot`` consumed by ``classify_direction``."""
        return {
            "schema": self.schema,
            "goal_id": self.goal_id,
            "direction_version": self.direction_version,
            "deprecated_versions": list(self.deprecated_versions),
            "steps": [
                {
                    "step_id": s.step_id,
                    "tool": s.tool,
                    "path": s.path,
                    "expected": s.expected,
                    "module_id": s.module_id,
                    "capability": s.capability,
                    "risk_level": s.risk_level,
                    "needs_approval": s.needs_approval,
                }
                for s in self.steps
            ],
            "allowed_tools": list(self.allowed_tools),
            "allowed_paths": list(self.allowed_paths),
            "risk_level": self.risk_level,
            "needs_approval": self.needs_approval,
        }

    def to_dict(self) -> Dict[str, Any]:
        return {
            "plan_id": self.plan_id,
            "goal": self.goal.to_dict(),
            "goal_id": self.goal_id,
            "subject": self.subject,
            "steps": [s.to_dict() for s in self.steps],
            "snapshot": self.to_snapshot(),
            "direction_version": self.direction_version,
            "deprecated_versions": list(self.deprecated_versions),
            "risk_level": self.risk_level,
            "needs_approval": self.needs_approval,
            "created_at": self.created_at,
            "schema": self.schema,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Plan":
        try:
            goal = contract.Goal.from_dict(data["goal"])
            steps = tuple(PlanStep.from_dict(s) for s in data["steps"])
            return cls(
                plan_id=str(data["plan_id"]),
                goal=goal,
                subject=str(data["subject"]),
                steps=steps,
                direction_version=str(data["direction_version"]),
                deprecated_versions=tuple(data.get("deprecated_versions") or ()),
                created_at=str(data.get("created_at") or utc_now_iso()),
                schema=str(data.get("schema", PLAN_SCHEMA)),
            )
        except (KeyError, TypeError, ValueError, contract.ContractError) as exc:
            raise PlannerError(f"plan is not a valid plan record: {exc}") from exc


# ---------------------------------------------------------------------------
# local rule-based planner
# ---------------------------------------------------------------------------


def _capabilities(root: Path, extra_dirs: Sequence[Path]) -> List[Dict[str, Any]]:
    found: List[Dict[str, Any]] = []
    for entry in registry.discover(root=root, extra_dirs=tuple(extra_dirs)):
        if not entry.healthy:
            continue
        for cap in entry.manifest.capabilities:
            found.append({
                "module_id": entry.id,
                "capability": cap.name,
                "transport": cap.transport,
                "network_hosts": tuple(cap.network_hosts),
                "writes_workspace": bool(cap.writes_workspace),
                "inputs": tuple(cap.inputs),
                "outputs": tuple(cap.outputs),
            })
    found.sort(key=lambda c: (c["module_id"], c["capability"]))
    return found


def _matches(text: str, keywords: Sequence[str]) -> bool:
    lowered = text.lower()
    return any(word.lower() in lowered for word in keywords)


def _choose(text: str, caps: Sequence[Mapping[str, Any]]
            ) -> Optional[Mapping[str, Any]]:
    for _intent, hints, keywords in _INTENT_RULES:
        if not _matches(text, keywords):
            continue
        for cap in caps:
            if str(cap["capability"]).lower() in hints:
                return cap
    return None


def _step_risk(text: str, cap: Optional[Mapping[str, Any]]) -> str:
    if cap is None or _matches(text, _DANGEROUS):
        return RISK_HIGH
    if (cap.get("network_hosts") or cap.get("writes_workspace")
            or cap.get("transport") in ("http", "mcp_stdio")):
        return RISK_HIGH
    return RISK_LOW


def _steps_for(text: str, cap: Mapping[str, Any],
               caps: Sequence[Mapping[str, Any]]) -> Tuple[PlanStep, ...]:
    """Build executable steps, inserting a producer when a consumer needs one."""
    risk = _step_risk(text, cap)
    capability = str(cap["capability"])
    tool = f"{cap['module_id']}.{capability}"
    needs = risk == RISK_HIGH
    reason = ("dangerous intent or transport requires explicit approval"
              if needs else "")
    requires_upstream = "upstream" in cap["inputs"]

    if requires_upstream:
        producer = next((c for c in caps
                         if "scan" in str(c["capability"]).lower()
                         and not c["inputs"] and c is not cap), None)
        if producer is None:
            return (PlanStep(
                step_id="s1", tool=tool, path="result.json",
                expected=f"run {tool} (missing an upstream producer)",
                module_id=str(cap["module_id"]), capability=capability,
                risk_level=RISK_HIGH, needs_approval=True, available=False,
                reason="capability requires an upstream producer that is not installed",
            ),)
        first = PlanStep(
            step_id="s1", tool=f"{producer['module_id']}.{producer['capability']}",
            path="result.json",
            expected="collect a real upstream verdict for the consumer step",
            module_id=str(producer["module_id"]),
            capability=str(producer["capability"]),
            risk_level=RISK_LOW,
        )
        second = PlanStep(
            step_id="s2", tool=tool, path="result.json",
            expected=f"run {tool} on the upstream result and record a verdict",
            module_id=str(cap["module_id"]), capability=capability,
            risk_level=risk, needs_approval=needs, reason=reason,
            inputs={"upstream": {"node": "s1", "output": "result.json"}},
        )
        return (first, second)

    return (PlanStep(
        step_id="s1", tool=tool, path="result.json",
        expected=f"run {tool} and record a verifiable verdict",
        module_id=str(cap["module_id"]), capability=capability,
        risk_level=risk, needs_approval=needs, reason=reason,
    ),)


def build_plan(text: str, *, subject: Any, constraints: Sequence[str] = (),
               root: Any = None, extra_dirs: Sequence[Any] = (),
               goal_id: Optional[str] = None,
               module_ids: Optional[Sequence[str]] = None) -> Plan:
    """Build a plan from a goal using only local rules and real capabilities.

    No disk writes happen here, so ``--dry-run`` is side-effect free. A supplied
    ``goal_id`` that already exists makes the goal move through
    :meth:`contract.Goal.supersede`: the old version stays in the history file.
    """
    if not isinstance(text, str) or not text.strip():
        raise PlannerError("goal text must not be empty")
    subject = Path(subject).expanduser()
    root = Path(root) if root is not None else registry.default_root()
    constraints = tuple(str(c) for c in (constraints or ()) if str(c).strip())
    extra = tuple(Path(p) for p in (extra_dirs or ()))
    caps = _capabilities(root, extra)
    if module_ids is not None:
        allowed = set(module_ids)
        caps = [c for c in caps if c["module_id"] in allowed]

    version = "v1"
    if goal_id:
        previous = load_goal(root, goal_id)
        if previous is not None:
            count = len(goal_history(root, goal_id))
            version = f"v{count + 1}"
            goal = replace(
                previous.supersede(version),
                original_text=text.strip(),
                confirmed_constraints=constraints,
            )
        else:
            goal = contract.Goal(
                goal_id=goal_id, original_text=text.strip(),
                confirmed_constraints=constraints, approved_at=utc_now_iso(),
                mainline_version=version,
            )
    else:
        goal = contract.Goal(
            goal_id=new_goal_id(text), original_text=text.strip(),
            confirmed_constraints=constraints, approved_at=utc_now_iso(),
            mainline_version=version,
        )

    cap = _choose(text.strip(), caps)
    if cap is None:
        # Never fabricate a tool just to make the plan look complete.
        steps = (PlanStep(
            step_id="s1", tool="unresolved.capability", path="result.json",
            expected="capability could not be determined from installed modules",
            risk_level=RISK_HIGH, needs_approval=True, available=False,
            reason="no installed capability matches this goal",
        ),)
    else:
        steps = _steps_for(text.strip(), cap, caps)

    digest = hashlib.sha256(
        (goal.goal_id + "|" + text + "|" + version).encode("utf-8", "surrogatepass")
    ).hexdigest()[:12]
    return Plan(
        plan_id="plan-" + digest,
        goal=goal,
        subject=str(subject),
        steps=steps,
        direction_version=version,
        deprecated_versions=tuple(goal.deprecated_versions),
    )
