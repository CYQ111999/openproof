"""Append-only event log: one JSON object per line, monotonically numbered.

This file is the source of truth for "what happened, in what order". Two
consequences drive the implementation:

* **Append only.** ``seq`` is read from the last line, so an existing line is
  never rewritten. The SSE endpoint planned for W2 replays from ``after=seq``,
  which only works if history is immutable.
* **Never write a half line.** The payload is serialized before the file is
  opened; a serialization failure therefore cannot truncate the log.

Concurrency is handled with an OS file lock on a sidecar ``.lock`` file. A
spinlock with ``O_EXCL`` would leave the log permanently locked after a crash.
"""

from __future__ import annotations

import json
import os
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

from ..models import utc_now_iso

EVENT_TYPES = frozenset({
    "TASK_CREATED",
    "TASK_QUEUED",
    "TASK_STARTED",
    "TASK_CANCEL_REQUESTED",
    "ADAPTER_STARTED",
    "ADAPTER_LOG",
    "ADAPTER_FINISHED",
    "EVIDENCE_CREATED",
    "EVIDENCE_FAILED",
    "VERDICT_DECIDED",
    "ARTIFACT_CREATED",
    "REPORT_CREATED",
    "TASK_SUCCEEDED",
    "TASK_FAILED",
    "TASK_CANCELLED",
    "AGENT_REGISTERED",
    "AGENT_STATUS_CHANGED",
    # Batch 2: OTel GenAI / AG-UI semantic events (see EVENT_PROTOCOL.md §6).
    "AGENT_INVOKED",
    "TOOL_EXECUTED",
    # MCP JSON-RPC tools/call facts. Distinct from local workflow tool runs so
    # the connector page never mistakes a local call for an MCP invocation.
    "MCP_TOOL_CALLED",
    # MCP initialize handshake metadata (session id + self-declared client
    # info only; never prompts or chat content).
    "MCP_SESSION_STARTED",
    # Batch 4: mainline governance direction changes (EVENT_PROTOCOL.md §8).
    "DIRECTION_PROPOSAL",
    "DIRECTION_APPROVED",
    "DIRECTION_REJECTED",
    "DIRECTION_ROLLBACK",
    # Collaboration session lifecycle (serial relay + independent review).
    "COLLAB_CANCELLED",
    "COLLAB_AGGREGATED",
    "TASK_NOTE",
    # A node received inputs. Recorded so "what did this node consume" is
    # answerable from the log alone.
    "INPUTS_CAPTURED",
    # Workflow-level events. They live on the workflow's own task log, so one
    # file answers "what did this run do" without joining node logs.
    "WORKFLOW_STARTED",
    "WORKFLOW_NODE_STARTED",
    "WORKFLOW_NODE_FINISHED",
    "WORKFLOW_NODE_FAILED",
    "WORKFLOW_NODE_SKIPPED",
    "WORKFLOW_FINISHED",
    "WORKFLOW_FAILED",
})

LEVELS = frozenset({"debug", "info", "warning", "error"})

LOCK_FILENAME = ".events.lock"
LOCK_TIMEOUT_S = 60.0
LOCK_POLL_S = 0.002


class EventLogError(Exception):
    """The event log could not be appended to or read."""


@contextmanager
def _file_lock(lock_path: Path) -> Iterator[None]:
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + LOCK_TIMEOUT_S
    handle = None
    acquired = False
    try:
        if os.name == "nt":
            import msvcrt

            # Concurrent open/close churn on the shared lock file can
            # transiently fail with EACCES on Windows; retry until the same
            # deadline as lock acquisition.
            while True:
                try:
                    handle = open(lock_path, "a+b")
                    break
                except PermissionError as exc:
                    if time.monotonic() >= deadline:
                        raise EventLogError(
                            f"could not open lock file {lock_path}: {exc}") from exc
                    time.sleep(LOCK_POLL_S)
            # LK_LOCK retries inside the CRT once per second for ~10s before
            # raising EDEADLK, so concurrent threads starve in one-second
            # waves. Poll non-blocking instead; acquisition normally happens
            # in a few milliseconds.
            while True:
                try:
                    handle.seek(0)
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                    acquired = True
                    break
                except OSError as exc:
                    if time.monotonic() >= deadline:
                        raise EventLogError(
                            f"could not lock {lock_path} within {LOCK_TIMEOUT_S:g}s"
                        ) from exc
                    time.sleep(LOCK_POLL_S)
        else:
            handle = open(lock_path, "a+b")
            import fcntl

            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
            acquired = True
        yield
    finally:
        try:
            if acquired:
                if os.name == "nt":
                    import msvcrt

                    handle.seek(0)
                    msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        finally:
            if handle is not None:
                handle.close()


# Public alias used by the unified event bus: task logs and the global stream
# must be allocated under the *same* lock convention. Keeping one lock helper
# avoids two subtly different implementations drifting apart.
file_lock = _file_lock


def _last_seq(path: Path) -> int:
    if not path.is_file():
        return 0
    last = 0
    try:
        with path.open("r", encoding="utf-8", errors="replace") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                try:
                    last = int(json.loads(line).get("seq", last))
                except (ValueError, TypeError):
                    continue
    except OSError as exc:
        raise EventLogError(f"could not read {path}: {exc}") from exc
    return last


def append(path: Path, type_: str, *, task_id: str, data: Dict[str, Any] = None,
           module_id: Optional[str] = None, capability: Optional[str] = None,
           level: str = "info", extra: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Append one event and return it (including the assigned local ``seq``).

    ``extra`` carries the unified event fields (event_id, global sequence,
    workflow/task/agent links). It is written verbatim so the task projection
    and the global stream describe exactly the same event. Unknown keys are
    rejected rather than silently dropped: a field that cannot be persisted is
    a field the caller must not rely on.
    """
    if type_ not in EVENT_TYPES:
        raise EventLogError(f"unknown event type {type_!r}")
    if level not in LEVELS:
        raise EventLogError(f"unknown level {level!r}; expected one of {sorted(LEVELS)}")
    allowed_extra = frozenset({"event_id", "event_type", "schema_version", "sequence",
                               "workflow_id", "agent_id", "run_id", "node_id",
                               "dedupe_key"})
    if extra:
        unknown = set(extra) - allowed_extra
        if unknown:
            raise EventLogError(f"unknown event fields: {sorted(unknown)}")
    event = {
        "seq": 0,
        "ts": utc_now_iso(),
        "type": type_,
        "task_id": task_id,
        "module_id": module_id,
        "capability": capability,
        "level": level,
        "data": dict(data or {}),
    }
    if extra:
        event.update(extra)
    try:
        line = json.dumps(event, ensure_ascii=False, sort_keys=False)
    except (TypeError, ValueError) as exc:
        raise EventLogError(f"event is not JSON serializable: {exc}") from exc

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with _file_lock(path.parent / LOCK_FILENAME):
        event["seq"] = _last_seq(path) + 1
        line = json.dumps(event, ensure_ascii=False, sort_keys=False)
        try:
            with path.open("a", encoding="utf-8", newline="\n") as handle:
                handle.write(line + "\n")
                handle.flush()
                os.fsync(handle.fileno())
        except OSError as exc:
            raise EventLogError(f"could not append to {path}: {exc}") from exc
    return event


def read(path: Path, after: int = 0) -> Iterator[Dict[str, Any]]:
    path = Path(path)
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
                continue
            if int(event.get("seq", 0)) > after:
                yield event


def read_all(path: Path) -> List[Dict[str, Any]]:
    return list(read(path, after=0))
