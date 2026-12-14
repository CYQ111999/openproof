"""Execution control: cancellation requests, confirmation and status.

A cancel request is a **file in the task's own directory**, never a state
column that somebody edits to make a UI button look effective. The running
adapter polls that file and terminates only the process object it owns; the
runner then writes the terminal ``cancelled`` state and records the events.

The two-phase protocol matters:

1. ``request_cancel`` validates the task and records intent (fast, idempotent).
2. The runner observes the intent, kills the process tree, and calls
   ``confirm_cancel`` with the actual outcome. A process that exited just
   before the kill wins the race: its real result stands, and no ``cancelled``
   event is fabricated.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Optional

from ..exit_codes import INCOMPLETE
from ..report_io import ReportWriteError, write_text_files
from . import events as eventbus
from . import registry as registry_mod
from .eventlog import file_lock
from .evidence import EvidenceStore
from .taskstore import TaskError, find_task_directory, load_task, save_task

CANCEL_FILENAME = "cancel.requested"
CONTROL_LOCK = ".control.lock"


class ControlError(Exception):
    """A control operation was refused or could not be recorded."""


class UnsupportedCancel(ControlError):
    """This task cannot be cancelled safely in its current phase."""


def cancel_marker(task_directory: Path) -> Path:
    return Path(task_directory) / CANCEL_FILENAME


def is_requested(task_directory: Path) -> bool:
    return cancel_marker(task_directory).is_file()


def requested_at(task_directory: Path) -> Optional[str]:
    path = cancel_marker(task_directory)
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return str(data.get("requested_at") or "")
    except (OSError, ValueError):
        return ""


def request_cancel(root: Path, task_id: str, *, reason: str = "user request") -> Dict[str, Any]:
    """Record a cancellation request. Safe to call more than once."""
    root = Path(root)
    directory = find_task_directory(task_id, root)
    with file_lock(directory / CONTROL_LOCK):
        task = load_task(directory)
        if task.state not in ("queued", "running"):
            raise UnsupportedCancel(f"task {task_id} is already {task.state}")
        # A running HTTP call has no cancellable handle: urllib cannot be
        # interrupted without tearing down unrelated sockets. Refuse instead
        # of pretending to cancel.
        if task.state == "running":
            try:
                entry = registry_mod.get(task.module_id, root=root)
                capability = entry.manifest.capability(task.capability)
                if capability.transport == "http":
                    raise UnsupportedCancel(
                        "http calls cannot be interrupted safely once started; "
                        "cancel while the task is queued instead")
            except KeyError:
                pass
        marker = cancel_marker(directory)
        if marker.is_file():
            return {"task_id": task_id, "status": "already_requested",
                    "requested_at": requested_at(directory)}
        from ..models import utc_now_iso

        payload = json.dumps({"task_id": task_id, "requested_at": utc_now_iso(),
                              "reason": reason}, ensure_ascii=False, indent=2) + "\n"
        try:
            write_text_files([(marker, payload)])
        except ReportWriteError as exc:
            raise ControlError(f"could not record cancel request: {exc}") from exc
    eventbus.publish(root, "task.cancel_requested", task_id=task_id,
                     module_id=task.module_id, capability=task.capability,
                     payload={"reason": reason})
    return {"task_id": task_id, "status": "requested",
            "requested_at": requested_at(directory)}


def confirm_cancel(root: Path, task_id: str, *, killed: bool,
                   transport: str = "", detail: str = "") -> Dict[str, Any]:
    """Write the terminal cancelled state after the process tree is gone."""
    root = Path(root)
    directory = find_task_directory(task_id, root)
    with file_lock(directory / CONTROL_LOCK):
        task = load_task(directory)
        if task.state in ("succeeded", "failed", "cancelled"):
            # The process finished first. Its real result is the truth.
            return {"task_id": task_id, "status": "already_terminal",
                    "state": task.state}
        if task.state == "queued":
            # Nothing was ever spawned; still a genuine cancellation.
            pass
        cancelled = task.replaced(state="cancelled", verdict=None,
                                  verdict_code=INCOMPLETE)
        save_task(cancelled, directory)

    store = EvidenceStore(directory)
    broken = [eid for eid, ok in store.verify_all().items() if not ok]
    for eid in broken:
        eventbus.publish(root, "evidence.integrity_broken", task_id=task_id,
                         level="error", payload={"evidence_id": eid,
                                                 "reason": "cancelled task evidence"})
    eventbus.publish(root, "task.cancelled", task_id=task_id,
                     module_id=task.module_id, capability=task.capability,
                     payload={"killed_process_tree": bool(killed),
                              "transport": transport,
                              "detail": detail,
                              "evidence_ok": not broken,
                              "evidence_broken": broken})
    return {"task_id": task_id, "status": "cancelled", "state": "cancelled",
            "evidence_ok": not broken}


def status(root: Path, task_id: str) -> Dict[str, Any]:
    directory = find_task_directory(task_id, root)
    task = load_task(directory)
    out: Dict[str, Any] = {
        "task_id": task_id,
        "state": task.state,
        "cancel_requested": is_requested(directory),
        "requested_at": requested_at(directory),
        "terminal": task.state in ("succeeded", "failed", "cancelled"),
    }
    try:
        entry = registry_mod.get(task.module_id, root=Path(root))
        capability = entry.manifest.capability(task.capability)
        out["cancel_supported"] = capability.transport != "http"
        out["transport"] = capability.transport
    except (KeyError, TaskError):
        out["cancel_supported"] = task.state == "queued"
        out["transport"] = "unknown"
    return out
