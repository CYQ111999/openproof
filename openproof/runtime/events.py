"""Unified, append-only event bus for the whole workbench.

The design goal is deliberately narrow: **one protocol, one ordered stream,
one set of facts**. :mod:`eventlog` remains the physical append primitive for
per-task logs; this module allocates a home-wide sequence, writes the canonical
global stream, and projects the same event into the owning task's log.

Nothing here decides what an event *means*. It never sets a task verdict and
never accepts state from a caller: an event is a fact that already happened.
Consumers fold events into their own view, deduplicating by ``event_id`` and
ordering by ``sequence``.

See ``docs/EVENT_PROTOCOL.md`` for the wire contract.
"""

from __future__ import annotations

import json
import os
import re
import secrets
from pathlib import Path
from typing import Any, Dict, Iterable, Iterator, List, Optional

from ..models import utc_now_iso
from ..privacy import sanitize_text
from . import eventlog
from .eventlog import EVENT_TYPES as _LEGACY_TYPES
from .taskstore import TaskError, find_task_directory

EVENT_SCHEMA = "openproof.event/1"
STREAM_RELPATH = Path("events") / "stream.jsonl"
SEQUENCE_LOCK = "sequence.lock"
MAX_PAYLOAD_BYTES = 32 * 1024

# Legacy uppercase names are still written into task logs so reports and the
# existing UI keep working. The dotted names are the public protocol.
LEGACY_TO_EVENT = {
    "TASK_CREATED": "task.created",
    "TASK_QUEUED": "task.queued",
    "TASK_CANCEL_REQUESTED": "task.cancel_requested",
    "TASK_STARTED": "task.started",
    "TASK_NOTE": "task.progress",
    "ADAPTER_LOG": "task.progress",
    "ADAPTER_STARTED": "task.progress",
    "ADAPTER_FINISHED": "task.progress",
    "INPUTS_CAPTURED": "task.progress",
    "ARTIFACT_CREATED": "evidence.created",
    "REPORT_CREATED": "task.progress",
    "TASK_SUCCEEDED": "task.completed",
    "TASK_FAILED": "task.failed",
    "TASK_CANCELLED": "task.cancelled",
    "AGENT_REGISTERED": "agent.registered",
    "AGENT_STATUS_CHANGED": "agent.status_changed",
    # Batch 2 semantic events: OTel GenAI / AG-UI aligned names, but still an
    # independent local implementation (no third-party SDK).
    "AGENT_INVOKED": "agent.invoked",
    "TOOL_EXECUTED": "tool.executed",
    "MCP_TOOL_CALLED": "mcp.tool.called",
    "MCP_SESSION_STARTED": "mcp.session.started",
    # Batch 4: mainline governance direction changes.
    "DIRECTION_PROPOSAL": "direction.proposal",
    "DIRECTION_APPROVED": "direction.approved",
    "DIRECTION_REJECTED": "direction.rejected",
    "DIRECTION_ROLLBACK": "direction.rollback",
    # Collaboration sessions: serial relay + independent review.
    "COLLAB_CANCELLED": "collab.cancelled",
    "COLLAB_AGGREGATED": "collab.aggregated",
    "WORKFLOW_STARTED": "workflow.started",
    "WORKFLOW_NODE_STARTED": "workflow.node.started",
    "WORKFLOW_NODE_FINISHED": "workflow.node.completed",
    "WORKFLOW_NODE_FAILED": "workflow.node.failed",
    "WORKFLOW_NODE_SKIPPED": "workflow.node.skipped",
    "WORKFLOW_FINISHED": "workflow.completed",
    "WORKFLOW_FAILED": "workflow.failed",
    "EVIDENCE_CREATED": "evidence.created",
    "EVIDENCE_VERIFIED": "evidence.verified",
    "EVIDENCE_FAILED": "evidence.integrity_broken",
    "VERDICT_DECIDED": "verification.completed",
    "INPUTS_CAPTURED": "task.progress",
    "ADAPTER_STARTED": "task.progress",
}
EVENT_TO_LEGACY = {
    "task.created": "TASK_CREATED",
    "task.queued": "TASK_QUEUED",
    "task.started": "TASK_STARTED",
    "task.progress": "TASK_NOTE",
    "task.completed": "TASK_SUCCEEDED",
    "task.failed": "TASK_FAILED",
    "task.cancel_requested": "TASK_CANCEL_REQUESTED",
    "task.cancelled": "TASK_CANCELLED",
    "agent.registered": "AGENT_REGISTERED",
    "agent.status_changed": "AGENT_STATUS_CHANGED",
    "agent.invoked": "AGENT_INVOKED",
    "tool.executed": "TOOL_EXECUTED",
    "mcp.tool.called": "MCP_TOOL_CALLED",
    "mcp.session.started": "MCP_SESSION_STARTED",
    "direction.proposal": "DIRECTION_PROPOSAL",
    "direction.approved": "DIRECTION_APPROVED",
    "direction.rejected": "DIRECTION_REJECTED",
    "direction.rollback": "DIRECTION_ROLLBACK",
    "collab.cancelled": "COLLAB_CANCELLED",
    "collab.aggregated": "COLLAB_AGGREGATED",
    "workflow.started": "WORKFLOW_STARTED",
    "workflow.node.started": "WORKFLOW_NODE_STARTED",
    "workflow.node.completed": "WORKFLOW_NODE_FINISHED",
    "workflow.node.failed": "WORKFLOW_NODE_FAILED",
    "workflow.node.skipped": "WORKFLOW_NODE_SKIPPED",
    "workflow.node.skipped": "WORKFLOW_NODE_SKIPPED",
    "workflow.completed": "WORKFLOW_FINISHED",
    "workflow.failed": "WORKFLOW_FAILED",
    "evidence.created": "EVIDENCE_CREATED",
    "evidence.verified": "EVIDENCE_VERIFIED",
    "evidence.integrity_broken": "EVIDENCE_FAILED",
    "verification.completed": "VERDICT_DECIDED",
}

_SECRET_KEYS = (r"authorization|x-api-key|api[_-]?key|access[_-]?token|"
                r"refresh[_-]?token|secret|password|passwd|private[_-]?key")
_SECRET_KEY_RE = re.compile(r"(?i)^(?:" + _SECRET_KEYS + r")$")
_QUOTED_SECRET_RE = re.compile(
    r"(?i)(\"(?:" + _SECRET_KEYS + r")\"\s*:\s*\")([^\"]*)(\")"
)
_SECRET_VALUE_RE = re.compile(
    r"(?i)\b(?:" + _SECRET_KEYS + r")\b[\"']?\s*[:=]\s*[\"']?([^\s,\"'}&]+)"
)
_BEARER_RE = re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]{8,}")
_TOKEN_RE = re.compile(r"\b(?:sk|ghp|gho|glpat|xoxb)-[A-Za-z0-9_-]{12,}\b")
# sanitize_text replaces the home/root prefix but leaves the tail. An event
# must not carry the rest of a local path either.
_PATH_TAIL_RE = re.compile(
    r"(?:<redacted-home>|<redacted-project-path>|<redacted-path>)[\\/][^\s\"'<>|]*"
)
REDACTED = "<redacted-secret>"
PATH_REDACTED = "<redacted-path>"


class EventBusError(Exception):
    """An event could not be published or read."""


def redact(value: Any, root: Any = None) -> Any:
    """Recursively strip absolute paths and credential-like values.

    The same redacted object is used for the global stream and the task
    projection. Redaction is idempotent, so replaying a replay cannot leak a
    value that was already hidden.
    """
    if isinstance(value, str):
        text = sanitize_text(value, root)
        # Bearer must run before the generic key matcher, otherwise the key
        # regex consumes the word "Bearer" and leaves the token untouched.
        text = _BEARER_RE.sub(f"Bearer {REDACTED}", text)
        text = _QUOTED_SECRET_RE.sub(lambda m: m.group(1) + REDACTED + m.group(3), text)
        def _key_value(match: "re.Match[str]") -> str:
            if match.group(1).lower() == "bearer":
                # Already handled by the Bearer rule; do not leave two markers.
                return match.group(0)
            return match.group(0)[: match.start(1) - match.start(0)] + REDACTED

        text = _SECRET_VALUE_RE.sub(_key_value, text)
        text = _TOKEN_RE.sub(REDACTED, text)
        return _PATH_TAIL_RE.sub(PATH_REDACTED, text)
    if isinstance(value, dict):
        # A dict key is itself a declaration of sensitivity ("password": ...),
        # even when the value looks harmless. Handle it here because the value
        # is redacted independently of its key in the recursive branch.
        return {str(k): (REDACTED if _SECRET_KEY_RE.match(str(k)) else redact(v, root))
                for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [redact(v, root) for v in value]
    return value


def stream_path(root: Path) -> Path:
    return Path(root) / STREAM_RELPATH


def _normalise_type(event_type: str) -> str:
    if event_type in EVENT_TO_LEGACY:
        return event_type
    if event_type in LEGACY_TO_EVENT:
        return LEGACY_TO_EVENT[event_type]
    raise EventBusError(f"unknown event type {event_type!r}")


def _read_lines(path: Path) -> Iterator[Dict[str, Any]]:
    if not path.is_file():
        return
    with path.open("r", encoding="utf-8", errors="replace") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                event = json.loads(line)
            except ValueError:
                # A half-written line is never repaired in place. Skipping it
                # here keeps history immutable; fsync under lock makes this
                # exceptionally unlikely.
                continue
            if isinstance(event, dict):
                yield event


def _task_log_path(root: Path, task_id: Optional[str]) -> Path:
    if not task_id:
        return Path(root) / "events" / "system.jsonl"
    try:
        return find_task_directory(task_id, Path(root)) / "events.jsonl"
    except TaskError:
        # An event about a task whose directory vanished still belongs in the
        # global stream (e.g. service restart with a pruned workspace).
        return Path(root) / "events" / "system.jsonl"


def publish(root: Path, event_type: str, *, task_id: Optional[str] = None,
            workflow_id: Optional[str] = None, agent_id: Optional[str] = None,
            run_id: Optional[str] = None, node_id: Optional[str] = None,
            module_id: Optional[str] = None, capability: Optional[str] = None,
            payload: Optional[Dict[str, Any]] = None, level: str = "info",
            dedupe_key: Optional[str] = None) -> Dict[str, Any]:
    """Append one fact to the canonical stream and its task projection.

    ``dedupe_key`` makes retries safe: publishing the same fact twice returns
    the first event. It is deliberately opt-in; ordinary events always get a
    fresh ``event_id``.
    """
    root = Path(root)
    canonical = _normalise_type(event_type)
    # Callers that pass a legacy uppercase name must see that exact name in the
    # task projection: reports and old tests key on it. Dotted callers get the
    # canonical legacy mapping.
    legacy_type = event_type if event_type in _LEGACY_TYPES else EVENT_TO_LEGACY[canonical]
    clean = redact(payload or {}, root)
    try:
        raw_size = len(json.dumps(clean, ensure_ascii=False).encode("utf-8"))
    except (TypeError, ValueError) as exc:
        raise EventBusError(f"event payload is not JSON serializable: {exc}") from exc
    if raw_size > MAX_PAYLOAD_BYTES:
        raise EventBusError(f"event payload exceeds {MAX_PAYLOAD_BYTES} bytes")
    if not any((task_id, workflow_id, agent_id)):
        raise EventBusError("an event must reference a task, workflow or agent")

    stream = stream_path(root)
    stream.parent.mkdir(parents=True, exist_ok=True)
    with eventlog.file_lock(stream.parent / SEQUENCE_LOCK):
        if dedupe_key:
            for prior in _read_lines(stream):
                if prior.get("dedupe_key") == dedupe_key:
                    return prior
        sequence = eventlog._last_seq(stream) + 1
        event: Dict[str, Any] = {
            "schema_version": EVENT_SCHEMA,
            "event_id": "evn-" + secrets.token_hex(6),
            "event_type": canonical,
            "sequence": sequence,
            "timestamp": utc_now_iso(),
            "task_id": task_id,
            "workflow_id": workflow_id,
            "agent_id": agent_id,
            "run_id": run_id,
            "node_id": node_id,
            "module_id": module_id,
            "capability": capability,
            "level": level,
            "payload": clean,
            # Compatibility mirrors for existing event consumers.
            "seq": sequence,
            "type": legacy_type,
            "ts": "",
            "data": clean,
        }
        event["ts"] = event["timestamp"]
        if dedupe_key:
            event["dedupe_key"] = dedupe_key
        line = json.dumps(event, ensure_ascii=False, sort_keys=False)
        try:
            with stream.open("a", encoding="utf-8", newline="\n") as handle:
                handle.write(line + "\n")
                handle.flush()
                os.fsync(handle.fileno())
        except OSError as exc:
            raise EventBusError(f"could not append to {stream}: {exc}") from exc

    # Projection is best-effort: the global stream is the source of truth and
    # a projection can always be rebuilt from it.
    try:
        eventlog.append(_task_log_path(root, task_id), legacy_type,
                        task_id=task_id or "", data=clean, module_id=module_id,
                        capability=capability, level=level,
                        extra={"event_id": event["event_id"],
                               "event_type": canonical,
                               "schema_version": EVENT_SCHEMA,
                               "sequence": sequence,
                               "workflow_id": workflow_id,
                               "agent_id": agent_id,
                               "run_id": run_id,
                               "node_id": node_id,
                               **({"dedupe_key": dedupe_key} if dedupe_key else {})})
    except eventlog.EventLogError as exc:
        print(f"events: projection failed for {event['event_id']}: {exc}", flush=True)
    return event


def query(root: Path, *, after: int = 0, task_id: Optional[str] = None,
          workflow_id: Optional[str] = None, agent_id: Optional[str] = None,
          event_type: Optional[str] = None, limit: Optional[int] = 500,
          events: Optional[Iterable[Dict[str, Any]]] = None) -> List[Dict[str, Any]]:
    """Ordered historical events. ``after`` is a strict global-sequence bound."""
    source = events if events is not None else _read_lines(stream_path(Path(root)))
    found: List[Dict[str, Any]] = []
    seen: set = set()
    wanted = _normalise_type(event_type) if event_type else None
    for event in source:
        try:
            sequence = int(event.get("sequence", event.get("seq", 0)))
        except (TypeError, ValueError):
            continue
        if sequence <= after:
            continue
        if task_id and event.get("task_id") != task_id:
            continue
        if workflow_id and event.get("workflow_id") != workflow_id:
            continue
        if agent_id and event.get("agent_id") != agent_id:
            continue
        if wanted and event.get("event_type") != wanted:
            continue
        identity = event.get("event_id") or (sequence, event.get("type"))
        if identity in seen:
            continue
        seen.add(identity)
        found.append(event)
        if limit and len(found) >= limit:
            break
    found.sort(key=lambda e: int(e.get("sequence", e.get("seq", 0))))
    return found


def replay(root: Path, *, after: int = 0, task_id: Optional[str] = None,
           limit: Optional[int] = 500) -> List[Dict[str, Any]]:
    """Alias of :func:`query`, named for the consumer-facing contract."""
    return query(root, after=after, task_id=task_id, limit=limit)


def current_sequence(root: Path) -> int:
    """Last assigned global sequence; a safe cursor for a fresh subscriber."""
    stream = stream_path(Path(root))
    return eventlog._last_seq(stream)


def rebuild_task_projection(root: Path, task_id: str) -> int:
    """Recreate one task's events.jsonl from the canonical stream.

    Used after a partial write or when a task directory is recovered from a
    backup. Existing events are never rewritten; only missing ids are appended.
    """
    path = _task_log_path(Path(root), task_id)
    present = {e.get("event_id") for e in _read_lines(path)}
    count = 0
    for event in query(root, task_id=task_id, limit=None):
        if event.get("event_id") in present:
            continue
        try:
            eventlog.append(
                path, EVENT_TO_LEGACY.get(event["event_type"], "TASK_NOTE"),
                task_id=task_id, data=event.get("payload") or {},
                module_id=event.get("module_id"), capability=event.get("capability"),
                level=event.get("level", "info"),
                extra={key: event[key] for key in
                       ("event_id", "event_type", "schema_version", "sequence",
                        "workflow_id", "agent_id", "run_id", "node_id")
                       if key in event},
            )
            count += 1
        except (eventlog.EventLogError, KeyError):
            continue
    return count
