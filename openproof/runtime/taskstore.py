"""Task records and the on-disk run layout.

Layout (per workspace, keyed by a hash of the real project path)::

    ~/.openproof/workspaces/<ws_hash>/tasks/<task_id>/
        task.json            # the record below
        events.jsonl         # append-only history
        input/               # inputs captured before the run
        runs/<run_id>/
            result.json      # the envelope
            adapter.log
            <module artifacts>
        evidence/index.json

``task.json`` is written through ``report_io.write_text_files`` so a crash
mid-write cannot leave a truncated record: the reader sees the old file or the
new one, never half of either.

Why the project is not used as the storage root: a task must not leave files in
the repository it inspected. That is a product promise, and it also means two
runs on the same project can be compared afterwards.
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from ..report_io import ReportWriteError, write_text_files
from .verdict import EXEC_STATES, verify_state_consistency

TASK_SCHEMA = "openproof.task/1"
TASK_FILENAME = "task.json"
EVENTS_FILENAME = "events.jsonl"
RESULT_FILENAME = "result.json"
ADAPTER_LOG_FILENAME = "adapter.log"
INPUT_DIRNAME = "input"
RUNS_DIRNAME = "runs"
HANDOFF_FILENAME = "handoff.md"


class TaskError(Exception):
    """A task record is missing, unreadable, or inconsistent."""


@dataclass(frozen=True)
class Task:
    task_id: str
    module_id: str
    capability: str
    subject: Dict[str, Any]
    created_at: str
    state: str = "queued"
    verdict: Optional[str] = None
    verdict_code: Optional[int] = None
    inputs: Dict[str, str] = field(default_factory=dict)
    module_version: str = ""
    parent_task_id: Optional[str] = None
    counts: Dict[str, int] = field(default_factory=dict)
    # Platform contract extensions. All three are absent from records written
    # before batch 1; defaults keep every existing reader and CLI command valid.
    goal_id: Optional[str] = None
    direction_version: Optional[str] = None
    plan_snapshot: Dict[str, Any] = field(default_factory=dict)
    schema: str = TASK_SCHEMA

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": self.schema,
            "task_id": self.task_id,
            "created_at": self.created_at,
            "module_id": self.module_id,
            "module_version": self.module_version,
            "capability": self.capability,
            "state": self.state,
            "verdict": self.verdict,
            "verdict_code": self.verdict_code,
            "subject": dict(self.subject),
            "input": dict(self.inputs),
            "parent_task_id": self.parent_task_id,
            "counts": dict(self.counts),
            "goal_id": self.goal_id,
            "direction_version": self.direction_version,
            "plan_snapshot": dict(self.plan_snapshot or {}),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Task":
        try:
            task = cls(
                task_id=str(data["task_id"]),
                module_id=str(data["module_id"]),
                capability=str(data["capability"]),
                subject=dict(data.get("subject") or {}),
                created_at=str(data.get("created_at", "")),
                state=str(data.get("state", "queued")),
                verdict=data.get("verdict"),
                verdict_code=data.get("verdict_code"),
                inputs=dict(data.get("input") or {}),
                # Absent on records written before the field existed: a report
                # then falls back to whatever is installed now, and says so.
                module_version=str(data.get("module_version") or ""),
                parent_task_id=data.get("parent_task_id"),
                counts=dict(data.get("counts") or {}),
                goal_id=data.get("goal_id"),
                direction_version=data.get("direction_version"),
                plan_snapshot=dict(data.get("plan_snapshot") or {}),
                schema=str(data.get("schema", TASK_SCHEMA)),
            )
        except (KeyError, TypeError) as exc:
            raise TaskError(f"task record is missing a required field: {exc}") from exc
        if task.state not in EXEC_STATES:
            raise TaskError(f"task {task.task_id} has unknown state {task.state!r}")
        try:
            verify_state_consistency(task.state, task.verdict, task.verdict_code)
        except ValueError as exc:
            raise TaskError(str(exc)) from exc
        return task

    def replaced(self, **changes: Any) -> "Task":
        data = self.to_dict()
        mapping = {
            "task_id": "task_id", "module_id": "module_id", "capability": "capability",
            "subject": "subject", "created_at": "created_at", "state": "state",
            "verdict": "verdict", "verdict_code": "verdict_code", "inputs": "input",
            "module_version": "module_version",
            "parent_task_id": "parent_task_id", "counts": "counts",
            "goal_id": "goal_id", "direction_version": "direction_version",
            "plan_snapshot": "plan_snapshot",
        }
        for key, value in changes.items():
            column = mapping.get(key)
            if column is None:
                raise KeyError(f"unknown task field {key!r}")
            data[column] = value
        return Task.from_dict(data)


def workspace_dir(locator: str, root: Path) -> Path:
    """``<root>/workspaces/<sha256(realpath)[:12]>``."""
    try:
        resolved = str(Path(locator).expanduser().resolve())
    except OSError:
        resolved = str(locator)
    digest = hashlib.sha256(resolved.encode("utf-8", "surrogatepass")).hexdigest()[:12]
    return Path(root) / "workspaces" / digest


def new_task_id(now: Optional[datetime] = None) -> str:
    now = now or datetime.now(timezone.utc)
    return "t-" + now.strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(2)


def task_dir(workspace: Path, task_id: str) -> Path:
    return Path(workspace) / "tasks" / task_id


def run_dir(workspace: Path, task_id: str, run_id: str) -> Path:
    return task_dir(workspace, task_id) / RUNS_DIRNAME / run_id


def create_task(*, module_id: str, capability: str, subject: Dict[str, Any],
                inputs: Dict[str, str], parent_task_id: Optional[str] = None,
                task_id: Optional[str] = None, module_version: str = "",
                goal_id: Optional[str] = None,
                direction_version: Optional[str] = None,
                plan_snapshot: Optional[Dict[str, Any]] = None) -> Task:
    return Task(
        task_id=task_id or new_task_id(),
        module_id=module_id,
        module_version=str(module_version or ""),
        capability=capability,
        subject=dict(subject),
        created_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        inputs=dict(inputs),
        parent_task_id=parent_task_id,
        goal_id=goal_id,
        direction_version=direction_version,
        plan_snapshot=dict(plan_snapshot or {}),
    )


def save_task(task: Task, directory: Path) -> Path:
    verify_state_consistency(task.state, task.verdict, task.verdict_code)
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / TASK_FILENAME
    payload = json.dumps(task.to_dict(), indent=2, ensure_ascii=False, sort_keys=False) + "\n"
    try:
        write_text_files([(target, payload)])
    except ReportWriteError as exc:
        raise TaskError(f"could not write {target}: {exc}") from exc
    return target


def load_task(directory: Path) -> Task:
    path = Path(directory) / TASK_FILENAME
    if not path.is_file():
        raise TaskError(f"no task record at {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise TaskError(f"task record is unreadable: {exc}") from exc
    return Task.from_dict(data)


def list_tasks(workspace: Path, limit: int = 100) -> List[Task]:
    """Most recent first. A corrupt record is skipped, not fatal."""
    base = Path(workspace) / "tasks"
    if not base.is_dir():
        return []
    found: List[Task] = []
    for child in base.iterdir():
        if not child.is_dir() or not (child / TASK_FILENAME).is_file():
            continue
        try:
            found.append(load_task(child))
        except TaskError:
            continue
    found.sort(key=lambda t: (t.created_at, t.task_id), reverse=True)
    return found[:limit] if limit and limit > 0 else found


def events_path(directory: Path) -> Path:
    return Path(directory) / EVENTS_FILENAME


def find_task_directory(task_id: str, root: Path) -> Path:
    """Locate a task directory by id, without knowing which workspace it is in.

    The workspace name is a hash of the subject path, so a bare task id cannot be
    turned into a path arithmetically. Scanning ``workspaces/*/tasks/<id>`` is the
    only correct lookup, and it is cheap because the id is a directory name.
    """
    base = Path(root) / "workspaces"
    if not base.is_dir():
        raise TaskError(f"no tasks recorded under {root}")
    for workspace in sorted(base.iterdir()):
        candidate = workspace / "tasks" / task_id
        if (candidate / TASK_FILENAME).is_file():
            return candidate
    raise TaskError(f"task {task_id!r} not found under {root}")


def copy_input(task_directory: Path, name: str, source: Path) -> str:
    """Copy an input into ``input/`` and return its task-relative path."""
    target_dir = Path(task_directory) / INPUT_DIRNAME
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / name
    target.write_bytes(Path(source).read_bytes())
    return target.relative_to(Path(task_directory)).as_posix()


def write_handoff(task_directory: Path, markdown: str) -> Path:
    target = Path(task_directory) / HANDOFF_FILENAME
    try:
        write_text_files([(target, markdown)])
    except ReportWriteError as exc:
        raise TaskError(f"could not write handoff: {exc}") from exc
    return target
