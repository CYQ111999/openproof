"""Read-only HTTP surface for the OpenProof workbench.

The workbench is a viewer, not a second state machine. Every endpoint here
answers a question about data that already exists on disk -- tasks, runs,
events, evidence, module manifests -- and never mutates it. That constraint is
what makes the web UI safe to add: no new writer, no new race, and the CLI
stays the only way a run is started.

Design notes
------------
* **Standard library only.** ``http.server`` is enough for a local, single-user
  viewer, and it keeps the core package at ``dependencies = []``.
* **Loopback by default.** The server binds 127.0.0.1 unless told otherwise. A
  verification tool that leaks a project's findings onto a LAN by accident is
  worse than one that is inconvenient to share.
* **Redaction happens server-side.** Absolute project paths never reach the
  browser: the subject locator is reduced to its last path segment, and every
  free-text field passes through :func:`openproof.privacy.sanitize_text`.
* **Demo data is labelled.** Endpoints that return placeholder content set
  ``"demo": true`` so the UI can print a DEMO chip instead of pretending the
  numbers are real. Anything read from the task store is ``"demo": false``.
* **One shape per resource.** The JSON here is the contract; the TypeScript
  types in ``web/src/lib/types.ts`` mirror it field for field.
"""

from __future__ import annotations

import json
import mimetypes
import os
import re
import socket
import sys
import threading
import time
from email.utils import formatdate
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Iterator, List, Mapping, Optional, Sequence, Tuple
from urllib.parse import parse_qs, unquote, urlparse

from .. import __version__ as APP_VERSION
from ..privacy import sanitize_text
from . import control as control_mod
from . import events as eventbus
from . import mcp as mcp_mod
from . import registry
from .envelope import Envelope
from .evidence import EvidenceStore
from .eventlog import read_all as read_events
from .taskstore import (
    EVENTS_FILENAME,
    RESULT_FILENAME,
    RUNS_DIRNAME,
    TASK_FILENAME,
    Task,
    find_task_directory,
    load_task,
)
from . import workflow as wf

API_PREFIX = "/api"
STATIC_ROOT = Path(__file__).resolve().parent.parent / "webui" / "static"
SNAPSHOT_TTL_SECONDS = 1.5
MAX_EVENT_ACTIVITY = 40
MAX_EVIDENCE_PREVIEW = 64 * 1024
MAX_TASK_RECORDS = 500
#: Anything a browser can make us parse is capped. A workflow body is a handful
#: of nodes; 256 KiB is already two orders of magnitude more than MAX_NODES needs.
MAX_REQUEST_BYTES = 256 * 1024
MAX_LISTED_NODES = 24
# SSE: one long-lived thread per browser tab, bounded so a broken client cannot
# starve the workbench. The browser reconnects on its own after the window ends.
SSE_MAX_SECONDS = 900
SSE_POLL_INTERVAL = 0.4
SSE_HEARTBEAT_SECONDS = 15
SSE_MAX_CONNECTIONS = 6
SSE_MAX_BATCH = 200

_EXEC_STATES = ("queued", "running", "succeeded", "failed", "cancelled")
_VERDICTS = ("PASS", "WARNING", "FAIL", "SKIPPED", "ERROR")
DEFAULT_CONNECTOR_HOST = "127.0.0.1"
DEFAULT_CONNECTOR_PORT = 8765
# Same shape mcpserver.new_session_id() emits; a filter value must match it.
_MCP_SESSION_FILTER_RE = re.compile(r"^mcp-[0-9a-f]{16,64}$")


class ApiError(Exception):
    """A request that cannot be answered, with the status code to use."""

    def __init__(self, status: int, message: str, code: str = "api_error",
                 detail: Any = None) -> None:
        super().__init__(message)
        self.status = status
        self.message = message
        self.code = code
        #: Optional structured explanation (e.g. per-node validation problems).
        #: Only sent when a caller can actually act on it.
        self.detail = detail


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def _iso_now() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _safe_text(value: Any) -> str:
    """Defang a free-text field before it leaves the process."""
    text = "" if value is None else str(value)
    return sanitize_text(text) or ""


def _scrub(value: Any) -> Any:
    """Recursively sanitize a JSON-ish structure.

    Module metrics are free-form: a scanner puts whatever it likes in there, and
    more than one puts ``project_path`` in. Those values must not reach the
    browser, so the whole tree goes through the privacy layer -- not just the
    fields we remembered to name.
    """
    if isinstance(value, str):
        return _safe_text(value)
    if isinstance(value, list):
        return [_scrub(item) for item in value]
    if isinstance(value, tuple):
        return [_scrub(item) for item in value]
    if isinstance(value, dict):
        return {str(_safe_text(k)): _scrub(v) for k, v in value.items()}
    return value


def _locator_label(locator: Any) -> str:
    """Last path segment of the subject locator.

    The absolute path is never sent: the workbench only needs enough to tell
    two subjects apart, and a browser tab is the wrong place for a developer's
    directory layout.
    """
    raw = "" if locator is None else str(locator)
    if not raw:
        return "<unknown>"
    trimmed = raw.rstrip("\\/")
    name = re.split(r"[\\/]", trimmed)[-1] if trimmed else ""
    return name or "<root>"


def _workspace_dirs(root: Path) -> List[Path]:
    base = Path(root) / "workspaces"
    if not base.is_dir():
        return []
    return sorted(p for p in base.iterdir() if p.is_dir())


def _task_dirs(root: Path) -> List[Tuple[str, Path]]:
    """``(workspace_hash, task_dir)`` for every recorded task, newest first."""
    found: List[Tuple[str, Path]] = []
    for workspace in _workspace_dirs(root):
        tasks = workspace / "tasks"
        if not tasks.is_dir():
            continue
        for child in tasks.iterdir():
            if child.is_dir() and (child / TASK_FILENAME).is_file():
                found.append((workspace.name, child))
    found.sort(key=lambda pair: (pair[1].name, pair[0]), reverse=True)
    return found


def _find_task_dir(root: Path, task_id: str) -> Path:
    if not task_id or "/" in task_id or "\\" in task_id or task_id.startswith("."):
        raise ApiError(HTTPStatus.BAD_REQUEST, "invalid task id", "bad_task_id")
    for _workspace, directory in _task_dirs(root):
        if directory.name == task_id:
            return directory
    raise ApiError(HTTPStatus.NOT_FOUND, f"task {task_id!r} not found", "task_not_found")


def _load_envelope(directory: Path) -> Optional[Envelope]:
    runs = Path(directory) / RUNS_DIRNAME
    if not runs.is_dir():
        return None
    for candidate in sorted(runs.iterdir(), reverse=True):
        if not candidate.is_dir():
            continue
        result_file = candidate / RESULT_FILENAME
        if not result_file.is_file():
            continue
        try:
            return Envelope.from_dict(json.loads(result_file.read_text(encoding="utf-8")))
        except (OSError, ValueError, TypeError, KeyError):
            return None
    return None


def _store(directory: Path) -> EvidenceStore:
    return EvidenceStore(Path(directory))


def _integrity(directory: Path) -> Dict[str, Any]:
    """Verify every evidence object for one task.

    ``unchecked`` is not a soft ``ok``: when there is no evidence at all the
    state is ``none``, and a store that cannot be read is ``broken``. Those are
    three different answers and the UI renders them differently.
    """
    try:
        store = _store(directory)
        items = store.all()
        if not items:
            return {"total": 0, "verified": 0, "broken": 0, "state": "none", "ids": []}
        verdicts = store.verify_all()
    except Exception:  # noqa: BLE001 - a corrupt store must not break the page
        return {"total": 0, "verified": 0, "broken": 0, "state": "broken", "ids": []}
    broken = [eid for eid, ok in verdicts.items() if not ok]
    verified = len(verdicts) - len(broken)
    state = "broken" if broken else "ok"
    return {
        "total": len(items),
        "verified": verified,
        "broken": len(broken),
        "state": state,
        "ids": broken,
    }


def _task_summary(task: Task, directory: Path, workspace: str,
                  with_integrity: bool = True) -> Dict[str, Any]:
    envelope = _load_envelope(directory)
    integrity = (_integrity(directory) if with_integrity
                 else {"total": 0, "verified": 0, "broken": 0, "state": "unchecked", "ids": []})
    subject = task.subject or {}
    return {
        "task_id": task.task_id,
        "module_id": task.module_id,
        "module_version": task.module_version,
        "capability": task.capability,
        "state": task.state,
        "verdict": task.verdict,
        "verdict_code": task.verdict_code,
        "created_at": task.created_at,
        "subject_kind": str(subject.get("kind") or "unknown"),
        "subject_label": _locator_label(subject.get("locator")),
        "parent_task_id": task.parent_task_id,
        "counts": dict(task.counts),
        "workspace": workspace,
        "duration_ms": int(envelope.duration_ms) if envelope else None,
        "timed_out": bool(envelope.timed_out) if envelope else None,
        "error": _safe_text(envelope.error) if envelope and envelope.error else None,
        "evidence": integrity,
        "has_report": (Path(directory) / "reports").is_dir(),
        "demo": False,
    }


def _all_tasks(root: Path, with_integrity: bool = True) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for workspace, directory in _task_dirs(root)[:MAX_TASK_RECORDS]:
        try:
            task = load_task(directory)
        except Exception:  # noqa: BLE001 - one corrupt record must not hide the rest
            out.append({
                "task_id": directory.name,
                "module_id": "<unreadable>",
                "module_version": "",
                "capability": "",
                "state": "failed",
                "verdict": None,
                "verdict_code": None,
                "created_at": "",
                "subject_kind": "unknown",
                "subject_label": "<unreadable task record>",
                "parent_task_id": None,
                "counts": {},
                "workspace": workspace,
                "duration_ms": None,
                "timed_out": None,
                "error": "task record could not be parsed",
                "evidence": {"total": 0, "verified": 0, "broken": 0,
                             "state": "unchecked", "ids": []},
                "has_report": False,
                "corrupt": True,
                "demo": False,
            })
            continue
        summary = _task_summary(task, directory, workspace, with_integrity)
        out.append(summary)
    out.sort(key=lambda item: (item["created_at"], item["task_id"]), reverse=True)
    return out


# ---------------------------------------------------------------------------
# resources
# ---------------------------------------------------------------------------

def build_agents(root: Optional[Path] = None) -> Dict[str, Any]:
    """Agents are modules.

    OpenProof has no separate agent registry yet, and inventing one here would
    be fiction. A module *is* the thing that acts on a task: it has an id, a
    capability list, a trust level and a licence. So the Agent Hub lists the
    real discovered modules, and ``origin`` separates built-ins from manifests
    found on disk.
    """
    root = Path(root) if root is not None else registry.default_root()
    entries = registry.discover(root=root)
    tasks = _all_tasks(root, with_integrity=False)
    by_module: Dict[str, List[Dict[str, Any]]] = {}
    for task in tasks:
        by_module.setdefault(task["module_id"], []).append(task)

    agents: List[Dict[str, Any]] = []
    for entry in entries:
        manifest = entry.manifest
        mine = by_module.get(entry.id, [])
        succeeded = sum(1 for t in mine if t["state"] == "succeeded")
        failed = sum(1 for t in mine if t["state"] == "failed")
        agents.append({
            "id": entry.id,
            "name": _safe_text(manifest.name) or entry.id,
            "version": manifest.version,
            "kind": manifest.kind,
            "trust": manifest.trust or "unknown",
            "capabilities": [c.to_dict() for c in manifest.capabilities],
            "healthy": entry.healthy,
            "problems": [_safe_text(p) for p in entry.problems],
            "license": dict(manifest.license or {}),
            "origin": "builtin" if manifest.trust == "builtin" else "external",
            # ``availability`` is discovery state, not a heartbeat. The UI must
            # not draw a pulsing "online" dot: nothing here proves liveness.
            "availability": "available" if entry.healthy else "degraded",
            "tasks": {
                "total": len(mine),
                "succeeded": succeeded,
                "failed": failed,
                "last_run": mine[0]["created_at"] if mine else None,
            },
            "demo": False,
        })
    agents.sort(key=lambda a: (a["origin"] != "builtin", a["id"]))
    return {
        "generated_at": _iso_now(),
        "agents": agents,
        "totals": {
            "total": len(agents),
            "builtin": sum(1 for a in agents if a["origin"] == "builtin"),
            "external": sum(1 for a in agents if a["origin"] == "external"),
            "degraded": sum(1 for a in agents if not a["healthy"]),
        },
        "demo": False,
    }


def build_overview(root: Optional[Path] = None) -> Dict[str, Any]:
    root = Path(root) if root is not None else registry.default_root()
    tasks = _all_tasks(root)
    agents = build_agents(root)

    states = {state: 0 for state in _EXEC_STATES}
    verdicts = {name: 0 for name in _VERDICTS}
    integrity = {"ok": 0, "broken": 0, "none": 0, "unchecked": 0}
    evidence_total = 0
    evidence_broken = 0
    no_verdict = 0

    for task in tasks:
        if task["state"] in states:
            states[task["state"]] += 1
        verdict = (task["verdict"] or "").upper()
        if verdict in verdicts:
            verdicts[verdict] += 1
        elif task["state"] == "failed":
            no_verdict += 1
        evidence_total += int(task["evidence"]["total"])
        evidence_broken += int(task["evidence"]["broken"])
        state = task["evidence"]["state"]
        if state in integrity:
            integrity[state] += 1

    return {
        "generated_at": _iso_now(),
        "version": APP_VERSION,
        "tasks": {
            "total": len(tasks),
            "states": states,
            "verdicts": verdicts,
            "no_verdict": no_verdict,
        },
        "evidence": {
            "files": evidence_total,
            "broken": evidence_broken,
            "tasks": integrity,
        },
        "agents": agents["totals"],
        "workflows": {
            "total": len(wf.list_all(root=root)),
            "running": len(wf.active_runs()),
        },
        "recent_tasks": tasks[:8],
        "activity": build_activity(root, tasks),
        "demo": False,
    }


def build_activity(root: Path, tasks: Optional[List[Dict[str, Any]]] = None) -> List[Dict[str, Any]]:
    """Merge the newest events from every task into one stream.

    Reading each log fully would be wasteful on a large install, but truncating
    from the head would show the *oldest* events. Taking the tail of each file
    is the cheap correct option: the log is append-only, so the last lines are
    the newest.
    """
    tasks = tasks if tasks is not None else _all_tasks(root, with_integrity=False)
    events: List[Dict[str, Any]] = []
    for task in tasks[:40]:
        directory = _task_dir_for(root, task["task_id"])
        if directory is None:
            continue
        path = Path(directory) / EVENTS_FILENAME
        if not path.is_file():
            continue
        try:
            recorded = read_events(path)
        except Exception:  # noqa: BLE001
            continue
        for event in recorded[-12:]:
            events.append({
                "seq": event.get("seq"),
                "type": _safe_text(event.get("type")),
                "level": _safe_text(event.get("level") or "info"),
                "at": _safe_text(event.get("at") or event.get("ts") or ""),
                "task_id": task["task_id"],
                "module_id": task["module_id"],
                "summary": _safe_text(event.get("summary") or event.get("message") or ""),
            })
    events.sort(key=lambda e: (e["at"], e["task_id"], e["seq"] or 0), reverse=True)
    return events[:MAX_EVENT_ACTIVITY]


def _task_dir_for(root: Path, task_id: str) -> Optional[Path]:
    for _workspace, directory in _task_dirs(root):
        if directory.name == task_id:
            return directory
    return None


def build_task_detail(root: Path, task_id: str) -> Dict[str, Any]:
    directory = _find_task_dir(root, task_id)
    task = load_task(directory)
    workspace = directory.parent.parent.name
    summary = _task_summary(task, directory, workspace)
    envelope = _load_envelope(directory)

    rows: List[Dict[str, Any]] = []
    if envelope is not None:
        for row in envelope.rows:
            rows.append({
                "key": _safe_text(row.key),
                "title": _safe_text(row.title),
                "status": row.status.value if hasattr(row.status, "value") else str(row.status),
                "count": row.count,
                "summary": _safe_text(row.summary),
                "items": [
                    {
                        "message": _safe_text(item.message),
                        "file": _safe_text(item.file) if item.file else None,
                        "line": item.line,
                        "severity": item.severity,
                    }
                    for item in row.items
                ],
            })

    store = _store(directory)
    try:
        evidence = [_evidence_dict(item, store) for item in store.all()]
    except Exception:  # noqa: BLE001
        evidence = []

    summary["rows"] = rows
    summary["notes"] = [_safe_text(n) for n in (envelope.notes if envelope else ())]
    summary["metrics"] = _scrub(dict(envelope.metrics)) if envelope else {}
    summary["transport"] = envelope.transport if envelope else None
    # What the node was handed, as task-relative paths. The bytes themselves are
    # already listed as evidence; this is the wiring, not the content.
    summary["inputs"] = {str(k): _safe_text(v) for k, v in (task.inputs or {}).items()}
    summary["evidence_files"] = evidence
    summary["events"] = build_task_events(directory)
    return summary


def _evidence_dict(item: Any, store: EvidenceStore) -> Dict[str, Any]:
    try:
        ok = store.verify_object(item.evidence_id)
    except Exception:  # noqa: BLE001
        ok = False
    return {
        "evidence_id": item.evidence_id,
        "type": item.type,
        "path": _safe_text(item.path),
        "sha256": item.sha256,
        "size_bytes": item.size_bytes,
        "redacted": item.redacted,
        "created_at": item.created_at,
        "integrity": "ok" if ok else "broken",
    }


def build_task_events(directory: Path) -> List[Dict[str, Any]]:
    path = Path(directory) / EVENTS_FILENAME
    if not path.is_file():
        return []
    try:
        recorded = read_events(path)
    except Exception:  # noqa: BLE001
        return []
    out = []
    for event in recorded:
        out.append({
            "seq": event.get("seq"),
            "type": _safe_text(event.get("type")),
            "level": _safe_text(event.get("level") or "info"),
            "at": _safe_text(event.get("at") or event.get("ts") or ""),
            "summary": _safe_text(event.get("summary") or event.get("message") or ""),
        })
    return out


def build_evidence_index(root: Path) -> Dict[str, Any]:
    """Flatten every evidence object across all tasks.

    This is the view the Evidence Center uses: the question is "which files
    prove this run", asked across the whole install rather than per task.
    """
    items: List[Dict[str, Any]] = []
    for task in _all_tasks(root):
        directory = _task_dir_for(root, task["task_id"])
        if directory is None:
            continue
        store = _store(directory)
        try:
            recorded = store.all()
        except Exception:  # noqa: BLE001
            continue
        for item in recorded:
            entry = _evidence_dict(item, store)
            entry["task_id"] = task["task_id"]
            entry["module_id"] = task["module_id"]
            entry["task_state"] = task["state"]
            items.append(entry)

    verified = sum(1 for i in items if i["integrity"] == "ok")
    return {
        "generated_at": _iso_now(),
        "items": items,
        "totals": {
            "total": len(items),
            "verified": verified,
            "broken": len(items) - verified,
            "bytes": sum(int(i["size_bytes"]) for i in items),
        },
        "demo": False,
    }


def build_checks(root: Path) -> Dict[str, Any]:
    """Every check row from every run, flattened for the Verification Centre."""
    rows: List[Dict[str, Any]] = []
    for task in _all_tasks(root, with_integrity=False):
        directory = _task_dir_for(root, task["task_id"])
        if directory is None:
            continue
        envelope = _load_envelope(directory)
        if envelope is None:
            continue
        for row in envelope.rows:
            rows.append({
                "task_id": task["task_id"],
                "module_id": task["module_id"],
                "created_at": task["created_at"],
                "key": _safe_text(row.key),
                "title": _safe_text(row.title),
                "status": row.status.value if hasattr(row.status, "value") else str(row.status),
                "count": row.count,
                "summary": _safe_text(row.summary),
                "task_verdict": task["verdict"],
                "task_state": task["state"],
            })
    counts = {name: sum(1 for r in rows if r["status"] == name) for name in _VERDICTS}
    return {
        "generated_at": _iso_now(),
        "checks": rows,
        "totals": {"total": len(rows), **counts},
        "demo": False,
    }


def build_constellation(root: Path) -> Dict[str, Any]:
    """A graph of what actually exists: agents, tasks and their edges.

    Edges are only drawn when the data says so -- an agent to a task it ran, a
    task to its parent. Empty space is preferable to invented relationships.
    """
    agents = build_agents(root)
    tasks = _all_tasks(root, with_integrity=False)

    nodes: List[Dict[str, Any]] = []
    edges: List[Dict[str, Any]] = []

    for index, agent in enumerate(agents["agents"]):
        nodes.append({
            "id": f"agent:{agent['id']}",
            "kind": "agent",
            "label": agent["name"],
            "sublabel": agent["id"],
            "status": "available" if agent["healthy"] else "degraded",
            "weight": max(1, agent["tasks"]["total"]),
            "detail": {"capabilities": [c["name"] for c in agent["capabilities"]],
                       "trust": agent["trust"]},
            "orbit": 0,
        })
        for task in tasks:
            if task["module_id"] == agent["id"]:
                edges.append({
                    "id": f"ran:{agent['id']}:{task['task_id']}",
                    "source": f"agent:{agent['id']}",
                    "target": f"task:{task['task_id']}",
                    "kind": "ran",
                })

    for task in tasks:
        verdict = (task["verdict"] or "").upper()
        status = verdict.lower() if verdict else (
            "no-verdict" if task["state"] == "failed" else task["state"])
        nodes.append({
            "id": f"task:{task['task_id']}",
            "kind": "task",
            "label": task["task_id"],
            "sublabel": task["subject_label"],
            "status": status,
            "weight": 1,
            "detail": {
                "module": task["module_id"],
                "state": task["state"],
                "evidence": task["evidence"]["state"],
            },
            "orbit": 1,
        })
        if task["parent_task_id"]:
            edges.append({
                "id": f"parent:{task['parent_task_id']}:{task['task_id']}",
                "source": f"task:{task['parent_task_id']}",
                "target": f"task:{task['task_id']}",
                "kind": "handoff",
            })

    return {
        "generated_at": _iso_now(),
        "nodes": nodes,
        "edges": edges,
        "demo": False,
    }


# ---------------------------------------------------------------------------
# workflows: definitions
# ---------------------------------------------------------------------------


def build_catalogue(root: Path) -> Dict[str, Any]:
    """What the editor may put in a node.

    This is the registry's own list, not a text field: the UI picks from it and
    the server re-checks the pick on save. A node naming a module that is not
    here is refused rather than stored and left to fail at run time.
    """
    modules: List[Dict[str, Any]] = []
    for entry in registry.discover(root=root):
        modules.append({
            "module_id": entry.id,
            "name": _safe_text(entry.manifest.name) or entry.id,
            "version": entry.manifest.version,
            "kind": entry.manifest.kind,
            "trust": entry.manifest.trust or "unknown",
            "healthy": entry.healthy,
            "problems": [_safe_text(p) for p in entry.problems],
            "capabilities": [
                {
                    "name": capability.name,
                    "transport": capability.transport,
                    "inputs": list(capability.inputs),
                    "outputs": list(capability.outputs),
                    "timeout_s": capability.timeout_s,
                    "network_hosts": list(capability.network_hosts),
                    "writes_workspace": capability.writes_workspace,
                    "argument_names": list(capability.argument_names),
                    "http_method": capability.http_method,
                    "mcp_tools": list(capability.mcp_tools),
                }
                for capability in entry.manifest.capabilities
            ],
        })
    modules.sort(key=lambda m: (m["trust"] != "builtin", m["module_id"]))
    return {
        "generated_at": _iso_now(),
        "modules": modules,
        "limits": {
            "max_nodes": wf.MAX_NODES,
            "max_edges": wf.MAX_EDGES,
            "max_literal_bytes": wf.MAX_LITERAL_BYTES,
            "max_concurrent_runs": wf.MAX_CONCURRENT_RUNS,
            "max_workflow_seconds": wf.MAX_WORKFLOW_SECONDS,
        },
        "demo": False,
    }


def _workflow_tasks(root: Path, workflow_id: Optional[str] = None
                    ) -> List[Tuple[Task, Path]]:
    """``(task, dir)`` for every workflow-level run, newest first."""
    found: List[Tuple[Task, Path]] = []
    for _workspace, directory in _task_dirs(root):
        try:
            task = load_task(directory)
        except Exception:  # noqa: BLE001 - a corrupt record must not hide the rest
            continue
        if task.module_id != wf.WORKFLOW_MODULE_ID:
            continue
        subject = task.subject or {}
        if workflow_id is not None and str(subject.get("workflow_id") or "") != workflow_id:
            continue
        found.append((task, directory))
    return found


def _run_brief(task: Task, directory: Path) -> Dict[str, Any]:
    record = wf.load_run(directory) or {}
    nodes = record.get("nodes") or []
    return {
        "run_id": task.task_id,
        "state": task.state,
        "verdict": task.verdict,
        "verdict_code": task.verdict_code,
        "started_at": record.get("started_at") or task.created_at,
        "finished_at": record.get("finished_at") or "",
        "revision": record.get("revision"),
        "counts": dict(task.counts),
        "nodes_total": len(nodes),
        "nodes_failed": sum(1 for n in nodes if n.get("state") == "failed"),
        "nodes_skipped": sum(1 for n in nodes if n.get("state") == "skipped"),
    }


def build_workflows(root: Path) -> Dict[str, Any]:
    """Every stored workflow plus the outcome of its latest run."""
    runs: Dict[str, List[Tuple[Task, Path]]] = {}
    for task, directory in _workflow_tasks(root):
        wid = str((task.subject or {}).get("workflow_id") or "")
        runs.setdefault(wid, []).append((task, directory))

    items: List[Dict[str, Any]] = []
    for spec in wf.list_all(root=root):
        mine = sorted(runs.get(spec.workflow_id, []),
                      key=lambda pair: pair[0].task_id, reverse=True)
        items.append({
            "workflow_id": spec.workflow_id,
            "name": spec.name,
            "description": spec.description,
            "subject_label": _locator_label(spec.subject),
            "revision": spec.revision,
            "node_count": len(spec.nodes),
            "edge_count": len(spec.edges),
            "updated_at": spec.updated_at,
            "last_run_at": spec.last_run_at,
            "runs_total": len(mine),
            "last_run": _run_brief(*mine[0]) if mine else None,
            "running": wf.is_active(spec.workflow_id),
            "demo": False,
        })
    return {"generated_at": _iso_now(), "workflows": items, "demo": False}


def build_workflow(root: Path, workflow_id: str) -> Dict[str, Any]:
    try:
        spec = wf.load(workflow_id, root=root)
    except KeyError:
        raise ApiError(HTTPStatus.NOT_FOUND, f"workflow {workflow_id!r} not found",
                       "workflow_not_found") from None
    except wf.WorkflowError as exc:
        raise ApiError(HTTPStatus.BAD_REQUEST, str(exc), "workflow_unreadable") from None
    runs = sorted(_workflow_tasks(root, workflow_id),
                  key=lambda pair: pair[0].task_id, reverse=True)
    return {
        "workflow": spec.to_dict(),
        "running": wf.is_active(workflow_id),
        "runs": [_run_brief(*pair) for pair in runs[:20]],
        "demo": False,
    }


# ---------------------------------------------------------------------------
# batch 2: goal -> plan -> confirmed execution
# ---------------------------------------------------------------------------


def _plan_preview(root: Path, text: str, subject: str) -> Dict[str, Any]:
    from . import planner

    if not text:
        raise ApiError(HTTPStatus.BAD_REQUEST, "text is required", "bad_request")
    candidate = Path(subject).expanduser()
    if not candidate.is_dir():
        raise ApiError(HTTPStatus.BAD_REQUEST,
                       "subject must be an existing directory", "bad_subject")
    try:
        plan = planner.build_plan(text, subject=candidate, root=root)
    except planner.PlannerError as exc:
        raise ApiError(HTTPStatus.BAD_REQUEST, str(exc), "plan_invalid") from exc
    return {"plan": plan.to_dict(), "demo": False}


def create_plan(root: Path, payload: Any) -> Dict[str, Any]:
    from . import planner

    if not isinstance(payload, Mapping):
        raise ApiError(HTTPStatus.BAD_REQUEST, "request body must be an object",
                       "bad_request")
    text = str(payload.get("text") or "").strip()
    subject = str(payload.get("subject") or root)
    constraints = payload.get("constraints") or []
    if not isinstance(constraints, list):
        raise ApiError(HTTPStatus.BAD_REQUEST, "constraints must be a list",
                       "bad_request")
    candidate = Path(subject).expanduser()
    if not candidate.is_dir():
        raise ApiError(HTTPStatus.BAD_REQUEST,
                       "subject must be an existing directory", "bad_subject")
    try:
        plan = planner.build_plan(text, subject=candidate, root=root,
                                  constraints=[str(c) for c in constraints])
    except planner.PlannerError as exc:
        raise ApiError(HTTPStatus.BAD_REQUEST, str(exc), "plan_invalid") from exc
    return {"plan": plan.to_dict(), "demo": False}


def execute_plan(root: Path, payload: Any) -> Dict[str, Any]:
    from . import goalrun
    from . import planner

    if not isinstance(payload, Mapping):
        raise ApiError(HTTPStatus.BAD_REQUEST, "request body must be an object",
                       "bad_request")
    confirmed = bool(payload.get("confirm") or payload.get("confirmed") or False)
    try:
        plan = planner.Plan.from_dict(payload.get("plan") or {})
    except planner.PlannerError as exc:
        raise ApiError(HTTPStatus.BAD_REQUEST, str(exc), "plan_invalid") from exc
    subject = Path(plan.subject).expanduser()
    if not subject.is_dir():
        raise ApiError(HTTPStatus.BAD_REQUEST,
                       "plan subject is not an existing directory", "bad_subject")
    actor = str(payload.get("actor") or "user")[:80]
    try:
        result = goalrun.run_plan(plan, root=root, confirmed=confirmed,
                                  confirm_actor=actor)
    except goalrun.GoalRunError as exc:
        raise ApiError(HTTPStatus.BAD_REQUEST, str(exc), "plan_run_failed") from exc
    return {"run": result.to_dict(), "demo": False}


def build_governance_timeline(root: Path, goal_id: Optional[str] = None
                              ) -> Dict[str, Any]:
    """Batch 4: real direction timeline folded from on-disk facts only."""
    from . import governance

    return governance.build_timeline(root, goal_id=goal_id).to_dict()


def governance_node(root: Path, node_id: str) -> Dict[str, Any]:
    from . import governance

    node = governance.get_node(root, node_id)
    if node is None:
        raise ApiError(HTTPStatus.NOT_FOUND, f"governance node {node_id!r} not found",
                       "node_not_found")
    return {"node": node.to_dict(), "demo": False}


def change_direction(root: Path, payload: Any) -> Dict[str, Any]:
    from . import governance

    try:
        change = governance.apply_action(root, payload)
    except governance.GovernanceError as exc:
        raise ApiError(HTTPStatus.BAD_REQUEST, str(exc), "direction_invalid") from exc
    return {"change": change, "demo": False}


def _collab_sessions(root: Path) -> Dict[str, Any]:
    from . import collaboration

    return {"sessions": [s.to_dict() for s in collaboration.list_sessions(root)],
            "demo": False}


def collab_session(root: Path, session_id: str) -> Dict[str, Any]:
    from . import collaboration

    session = collaboration.get_session(session_id, root)
    if session is None:
        raise ApiError(HTTPStatus.NOT_FOUND,
                       f"collaboration session {session_id!r} not found",
                       "session_not_found")
    return {"session": session.to_dict(), "demo": False}


def create_collab_session(root: Path, payload: Any) -> Dict[str, Any]:
    from . import collaboration

    if not isinstance(payload, Mapping):
        raise ApiError(HTTPStatus.BAD_REQUEST, "request body must be an object",
                       "bad_request")
    goal = str(payload.get("goal") or payload.get("text") or "").strip()
    roles_raw = payload.get("roles") or []
    if isinstance(roles_raw, str):
        roles = [r.strip() for r in roles_raw.split(",") if r.strip()]
    elif isinstance(roles_raw, list):
        roles = [str(r).strip() for r in roles_raw if str(r).strip()]
    else:
        roles = []
    if not goal or len(roles) < 2:
        raise ApiError(HTTPStatus.BAD_REQUEST,
                       "goal and at least two roles are required", "bad_request")
    reviewer = str(payload.get("reviewer") or "reviewer").strip()
    subject = Path(str(payload.get("subject") or root)).expanduser()
    if not subject.is_dir():
        raise ApiError(HTTPStatus.BAD_REQUEST,
                       "subject must be an existing directory", "bad_subject")
    try:
        session = collaboration.run_session(
            goal, roles, root=root, reviewer=reviewer, subject=subject,
        )
    except collaboration.CollabError as exc:
        raise ApiError(HTTPStatus.BAD_REQUEST, str(exc), "collab_invalid") from exc
    except OSError as exc:
        raise ApiError(HTTPStatus.INTERNAL_SERVER_ERROR, str(exc), "collab_failed") from exc
    return {"session": session.to_dict(), "demo": False}


def cancel_collab_session(root: Path, session_id: str, payload: Any) -> Dict[str, Any]:
    from . import collaboration

    if isinstance(payload, Mapping):
        reason = str(payload.get("reason") or "user request")[:200]
    else:
        reason = "user request"
    session = collaboration.cancel_session(session_id, root, reason=reason)
    if session is None:
        raise ApiError(HTTPStatus.NOT_FOUND,
                       f"collaboration session {session_id!r} not found",
                       "session_not_found")
    return {"session": session.to_dict(), "demo": False}


def _served_origin(headers: Optional[Mapping[str, str]],
                   served_port: Optional[int]) -> Tuple[str, int]:
    """Resolve the address this request actually reached, never a guessed one."""
    host_header = (headers.get("Host") or "").strip() if headers else ""
    parsed = urlparse("//" + host_header) if host_header else None
    host = (parsed.hostname if parsed else None) or DEFAULT_CONNECTOR_HOST
    if served_port is None:
        served_port = parsed.port if parsed and parsed.port else DEFAULT_CONNECTOR_PORT
    served_port = int(served_port)
    if parsed and parsed.port is not None and parsed.port != served_port:
        raise ApiError(HTTPStatus.BAD_REQUEST,
                       f"Host port {parsed.port} does not match served port {served_port}",
                       "port_mismatch")
    return host, served_port


def _payload_origin(data: Mapping[str, Any], host: str, port: int) -> None:
    """Refuse client-supplied addresses that disagree with the served origin."""
    supplied_host = str(data.get("host") or "").strip()
    if supplied_host and supplied_host != host:
        raise ApiError(HTTPStatus.BAD_REQUEST,
                       f"host must be {host}", "host_mismatch")
    if data.get("port") not in (None, ""):
        try:
            supplied_port = int(data.get("port"))
        except (TypeError, ValueError) as exc:
            raise ApiError(HTTPStatus.BAD_REQUEST,
                           "port must be an integer", "bad_request") from exc
        if supplied_port != port:
            raise ApiError(HTTPStatus.BAD_REQUEST,
                           f"port must be {port}", "port_mismatch")


def connector_invite(root: Path, payload: Any, *,
                     headers: Optional[Mapping[str, str]] = None,
                     served_port: Optional[int] = None) -> Dict[str, Any]:
    """Generate a connection package from the address the browser actually used."""
    from . import connector

    data = payload if isinstance(payload, Mapping) else {}
    connector_id = str(data.get("connector_id") or data.get("connector") or "workbuddy").strip()
    transport = str(data.get("transport") or "stdio").strip()
    flag = data.get("portable", False)
    if isinstance(flag, str):
        flag = flag.strip().lower() in ("1", "true", "yes")
    portable = bool(flag)
    if headers is not None:
        host, port = _served_origin(headers, served_port)
        _payload_origin(data, host, port)
    else:
        host = str(data.get("host") or DEFAULT_CONNECTOR_HOST).strip()
        try:
            port = int(data.get("port") or DEFAULT_CONNECTOR_PORT)
        except (TypeError, ValueError) as exc:
            raise ApiError(HTTPStatus.BAD_REQUEST,
                           "port must be an integer", "bad_request") from exc
    try:
        return connector.invite(connector_id, root=root, host=host, port=port,
                                transport=transport, portable=portable)
    except connector.ConnectorError as exc:
        raise ApiError(HTTPStatus.BAD_REQUEST, str(exc), "connector_error") from exc


def connector_verify(root: Path, payload: Any = None, *,
                     headers: Optional[Mapping[str, str]] = None,
                     served_port: Optional[int] = None) -> Dict[str, Any]:
    """Real MCP handshake on the selected transport; failures stay visible."""
    from . import connector

    data = payload if isinstance(payload, Mapping) else {}
    transport = str(data.get("transport") or "stdio").strip()
    if transport not in connector.TRANSPORTS:
        raise ApiError(HTTPStatus.BAD_REQUEST,
                       f"invalid transport {transport!r}", "connector_error")
    if transport == "streamable_http" and headers is not None:
        host, port = _served_origin(headers, served_port)
        _payload_origin(data, host, port)
    else:
        host = str(data.get("host") or DEFAULT_CONNECTOR_HOST).strip()
        try:
            port = int(data.get("port") or DEFAULT_CONNECTOR_PORT)
        except (TypeError, ValueError) as exc:
            raise ApiError(HTTPStatus.BAD_REQUEST,
                           "port must be an integer", "bad_request") from exc
    try:
        return connector.verify(root, transport=transport, host=host, port=port)
    except connector.ConnectorError as exc:
        raise ApiError(HTTPStatus.BAD_REQUEST, str(exc), "connector_error") from exc


def connector_calls(root: Path, *, limit: int = 50,
                    session_id: str = "") -> Dict[str, Any]:
    """Recent MCP tool calls, read back from the canonical event stream.

    ``session_id`` is an optional exact filter applied before the latest-N
    truncation, so a filtered query still returns the newest N calls of that
    session. Unknown sessions simply yield an empty list, never an error.
    """
    try:
        limit = int(limit)
    except (TypeError, ValueError) as exc:
        raise ApiError(HTTPStatus.BAD_REQUEST, "limit must be an integer",
                       "bad_request") from exc
    limit = max(1, min(limit, 200))
    session_filter = str(session_id or "").strip()
    if session_filter and not _MCP_SESSION_FILTER_RE.fullmatch(session_filter):
        raise ApiError(HTTPStatus.BAD_REQUEST, "invalid session_id",
                       "bad_request")
    # eventbus.query() walks the stream from the oldest event and stops at
    # ``limit``; asking it for only ``limit`` rows would return the stalest
    # batch. Read the full matching set, apply the session filter first, keep
    # the tail, then reverse so the caller always gets "latest N, newest first".
    matched = eventbus.query(root, event_type="mcp.tool.called", limit=None)
    if session_filter:
        filtered: List[Dict[str, Any]] = []
        for event in matched:
            payload = event.get("payload") or event.get("data") or {}
            if not isinstance(payload, dict):
                continue
            if str(payload.get("session_id") or "") == session_filter:
                filtered.append(event)
        matched = filtered
    recent = matched[-limit:]
    calls: List[Dict[str, Any]] = []
    for event in reversed(recent):
        payload = event.get("payload") or event.get("data") or {}
        if not isinstance(payload, dict):
            payload = {}
        task_id = str(payload.get("task_id") or event.get("task_id") or "")
        evidence_count = payload.get("evidence_count", 0)
        if task_id:
            try:
                evidence_count = len(EvidenceStore(
                    find_task_directory(task_id, root)).all())
            except Exception:  # noqa: BLE001 - fall back to the recorded count
                pass
        try:
            evidence_count = int(evidence_count or 0)
        except (TypeError, ValueError):
            evidence_count = 0
        client_name = str(payload.get("client_name") or "unattributed")
        calls.append({
            "event_id": event.get("event_id"),
            "sequence": event.get("sequence", event.get("seq")),
            "at": event.get("timestamp") or event.get("ts"),
            "tool": str(payload.get("tool") or ""),
            "verdict": str(payload.get("verdict") or "UNKNOWN"),
            "task_id": task_id,
            "evidence_count": evidence_count,
            "transport": str(payload.get("transport") or "unattributed"),
            "call_source": str(payload.get("call_source") or "unattributed"),
            "client_identity": str(payload.get("client_identity") or "unattributed"),
            "session_id": str(payload.get("session_id") or ""),
            "client_name": client_name or "unattributed",
            "client_version": str(payload.get("client_version") or ""),
            "is_error": bool(payload.get("is_error")),
        })
    return {
        "schema": "openproof.connector-calls/1",
        "calls": calls,
        "total": len(calls),
        "demo": False,
    }


def connector_sessions(root: Path, *, limit: int = 50) -> Dict[str, Any]:
    """Recent MCP initialize sessions, read back from the canonical stream.

    Only handshake metadata is exposed (session id, transport, self-declared
    clientInfo name/version, start time) plus how many tools/call facts are
    attributed to each session. No prompts or chat content exist to return.
    """
    try:
        limit = int(limit)
    except (TypeError, ValueError) as exc:
        raise ApiError(HTTPStatus.BAD_REQUEST, "limit must be an integer",
                       "bad_request") from exc
    limit = max(1, min(limit, 200))
    # Same latest-N rule as connector_calls: read all, keep the tail, reverse.
    matched = eventbus.query(root, event_type="mcp.session.started", limit=None)
    recent = matched[-limit:]
    counts: Dict[str, int] = {}
    for event in eventbus.query(root, event_type="mcp.tool.called", limit=None):
        payload = event.get("payload") or event.get("data") or {}
        if not isinstance(payload, dict):
            continue
        sid = str(payload.get("session_id") or "")
        if sid:
            counts[sid] = counts.get(sid, 0) + 1
    sessions: List[Dict[str, Any]] = []
    for event in reversed(recent):
        payload = event.get("payload") or event.get("data") or {}
        if not isinstance(payload, dict):
            payload = {}
        sid = str(payload.get("session_id") or "")
        client_name = str(payload.get("client_name") or "unattributed")
        sessions.append({
            "event_id": event.get("event_id"),
            "sequence": event.get("sequence", event.get("seq")),
            "session_id": sid,
            "transport": str(payload.get("transport") or "unattributed"),
            "client_name": client_name or "unattributed",
            "client_version": str(payload.get("client_version") or ""),
            "started_at": str(payload.get("started_at") or
                              event.get("timestamp") or event.get("ts") or ""),
            "call_count": counts.get(sid, 0),
        })
    return {
        "schema": "openproof.connector-sessions/1",
        "sessions": sessions,
        "total": len(sessions),
        "demo": False,
    }


def mcp_get(root: Path) -> Dict[str, Any]:
    """Read-only MCP server discovery over Streamable HTTP (GET /api/mcp)."""
    from . import mcpserver

    info = mcpserver.server_info(root).to_dict()
    info["protocol_version"] = mcpserver.PROTOCOL_VERSION
    info["tools"] = mcpserver.tool_definitions(root)
    return info


def mcp_frame(root: Path, payload: Any, *,
              session_id: str = "") -> Tuple[Dict[str, Any], str]:
    """Handle one JSON-RPC frame over Streamable HTTP (POST /api/mcp).

    Returns ``(response, session_id)``. ``initialize`` allocates a real session
    id for the ``Mcp-Session-Id`` response header; later frames only keep a
    session when the supplied id matches an existing session fact.
    """
    from . import mcpserver

    response, active = mcpserver.handle_http_session(
        root, payload, transport="streamable_http", session_id=session_id)
    if response is None or not response:
        return {"jsonrpc": "2.0", "result": None}, active
    return response, active


def _plan_runs(root: Path) -> Dict[str, Any]:
    from . import goalrun

    base = goalrun.runs_dir(root)
    items: List[Dict[str, Any]] = []
    if base.is_dir():
        for child in sorted(base.glob("*.json"), reverse=True):
            try:
                items.append(goalrun.PlanRun.from_dict(
                    json.loads(child.read_text(encoding="utf-8"))).to_dict())
            except (OSError, ValueError, goalrun.GoalRunError):
                continue
    return {"runs": items[:200], "total": len(items), "demo": False}


def _spec_from_payload(payload: Any, *, workflow_id: Optional[str] = None):
    try:
        return wf.parse_spec(payload, workflow_id=workflow_id)
    except wf.WorkflowError as exc:
        raise ApiError(HTTPStatus.BAD_REQUEST, str(exc), "workflow_malformed") from None


def _invalid(exc: "wf.WorkflowInvalid") -> ApiError:
    problems = [p.to_dict() for p in exc.problems]
    return ApiError(HTTPStatus.BAD_REQUEST,
                    problems[0]["message"] if problems else "workflow is not valid",
                    "workflow_invalid", detail={"problems": problems})


def create_workflow(root: Path, payload: Any) -> Dict[str, Any]:
    spec = _spec_from_payload(payload, workflow_id=None)
    # A client cannot choose an id it did not get from us: ids are server-minted
    # so the file name is always inside our own namespace.
    spec = wf.WorkflowSpec(
        workflow_id=wf.new_workflow_id(), name=spec.name,
        nodes=spec.nodes, edges=spec.edges, subject=spec.subject,
        description=spec.description, revision=1, created_at=spec.created_at,
        updated_at=spec.updated_at,
    )
    try:
        saved = wf.save(spec, root=root)
    except wf.WorkflowInvalid as exc:
        raise _invalid(exc) from None
    except wf.WorkflowError as exc:
        raise ApiError(HTTPStatus.BAD_REQUEST, str(exc), "workflow_invalid") from None
    return {"workflow": saved.to_dict(), "demo": False}


def update_workflow(root: Path, workflow_id: str, payload: Any) -> Dict[str, Any]:
    try:
        wf.load(workflow_id, root=root)
    except KeyError:
        raise ApiError(HTTPStatus.NOT_FOUND, f"workflow {workflow_id!r} not found",
                       "workflow_not_found") from None
    except wf.WorkflowError as exc:
        raise ApiError(HTTPStatus.BAD_REQUEST, str(exc), "workflow_unreadable") from None
    spec = _spec_from_payload(payload, workflow_id=workflow_id)
    try:
        saved = wf.save(spec, root=root)
    except wf.WorkflowInvalid as exc:
        raise _invalid(exc) from None
    except wf.WorkflowError as exc:
        raise ApiError(HTTPStatus.BAD_REQUEST, str(exc), "workflow_invalid") from None
    return {"workflow": saved.to_dict(), "demo": False}


def delete_workflow(root: Path, workflow_id: str) -> None:
    if wf.is_active(workflow_id):
        # Deleting a definition under a live run would leave a run whose
        # workflow no longer exists; refuse rather than corrupt the record.
        raise ApiError(HTTPStatus.CONFLICT,
                       f"workflow {workflow_id!r} is running", "workflow_running")
    try:
        wf.remove(workflow_id, root=root)
    except KeyError:
        raise ApiError(HTTPStatus.NOT_FOUND, f"workflow {workflow_id!r} not found",
                       "workflow_not_found") from None
    except wf.WorkflowError as exc:
        raise ApiError(HTTPStatus.BAD_REQUEST, str(exc), "workflow_unreadable") from None


# ---------------------------------------------------------------------------
# workflows: runs
# ---------------------------------------------------------------------------


def start_workflow_run(root: Path, workflow_id: str) -> Dict[str, Any]:
    """Validate, reserve, and hand the run to a worker thread.

    Returns a run id that already exists on disk, so the first poll cannot race
    the worker. Nothing here decides a verdict: the engine does, from what the
    modules actually produced.
    """
    try:
        spec = wf.load(workflow_id, root=root)
    except KeyError:
        raise ApiError(HTTPStatus.NOT_FOUND, f"workflow {workflow_id!r} not found",
                       "workflow_not_found") from None
    except wf.WorkflowError as exc:
        raise ApiError(HTTPStatus.BAD_REQUEST, str(exc), "workflow_unreadable") from None
    try:
        run_id = wf.start(spec, root=root)
    except wf.WorkflowInvalid as exc:
        raise _invalid(exc) from None
    except wf.AlreadyRunning:
        raise ApiError(HTTPStatus.CONFLICT,
                       f"workflow {workflow_id!r} is already running",
                       "already_running") from None
    except wf.TooManyRuns as exc:
        raise ApiError(HTTPStatus.TOO_MANY_REQUESTS, str(exc), "too_many_runs") from None
    except wf.WorkflowError as exc:
        raise ApiError(HTTPStatus.BAD_REQUEST, str(exc), "workflow_invalid") from None
    return {"run_id": run_id, "workflow_id": workflow_id, "accepted": True,
            "revision": spec.revision}


def _node_detail(root: Path, task_id: str) -> Optional[Dict[str, Any]]:
    """The full record of one node, assembled from its own task directory."""
    try:
        detail = build_task_detail(root, task_id)
    except Exception:  # noqa: BLE001 - a broken node record is not a server error
        return None
    events = detail.get("events") or []
    return {
        "task_id": task_id,
        "state": detail.get("state"),
        "verdict": detail.get("verdict"),
        "duration_ms": detail.get("duration_ms"),
        "error": detail.get("error"),
        "transport": detail.get("transport"),
        "inputs": dict(detail.get("inputs") or {}),
        "rows": detail.get("rows") or [],
        "metrics": detail.get("metrics") or {},
        "notes": detail.get("notes") or [],
        "evidence": detail.get("evidence_files") or [],
        "integrity": detail.get("evidence") or {},
        # The tail is what explains a failure; the head is boilerplate.
        "events": events[-MAX_EVENT_ACTIVITY:],
        "events_total": len(events),
    }


def build_run(root: Path, run_id: str) -> Dict[str, Any]:
    """One workflow run, with every node's real record attached.

    Node state comes from the engine's ``workflow.json``; the detail under each
    node comes from that node's *own* task directory, so what the UI shows is
    the same evidence the CLI would print.
    """
    directory = _find_task_dir(root, run_id)
    record = wf.load_run(directory)
    if record is None:
        raise ApiError(HTTPStatus.NOT_FOUND,
                       f"task {run_id!r} is not a workflow run", "not_a_workflow_run")
    task = load_task(directory)
    subject = task.subject or {}

    nodes: List[Dict[str, Any]] = []
    for raw in (record.get("nodes") or [])[:MAX_LISTED_NODES]:
        node = {
            "node_id": str(raw.get("node_id") or ""),
            "label": _safe_text(raw.get("label") or raw.get("node_id") or ""),
            "module_id": str(raw.get("module_id") or ""),
            "capability": str(raw.get("capability") or ""),
            "state": str(raw.get("state") or "queued"),
            "verdict": raw.get("verdict"),
            "task_id": raw.get("task_id"),
            "duration_ms": raw.get("duration_ms") or 0,
            "rows": raw.get("rows") or 0,
            "items": raw.get("items") or 0,
            "evidence": raw.get("evidence") or 0,
            "error": _safe_text(raw.get("error")) if raw.get("error") else None,
            "reason": _safe_text(raw.get("reason")) if raw.get("reason") else "",
            "started_at": raw.get("started_at") or "",
            "finished_at": raw.get("finished_at") or "",
            "detail": None,
        }
        if node["task_id"]:
            node["detail"] = _node_detail(root, str(node["task_id"]))
        nodes.append(node)

    return {
        "run_id": run_id,
        "workflow_id": str(subject.get("workflow_id") or ""),
        "workflow_name": _safe_text(subject.get("workflow_name") or ""),
        "revision": subject.get("workflow_revision"),
        "state": task.state,
        "verdict": task.verdict,
        "verdict_code": task.verdict_code,
        "started_at": record.get("started_at") or task.created_at,
        "finished_at": record.get("finished_at") or "",
        "order": record.get("order") or [],
        "nodes": nodes,
        "counts": dict(task.counts),
        "integrity": _integrity(directory),
        "events": build_task_events(directory)[-MAX_EVENT_ACTIVITY:],
        "running": wf.is_active(str(subject.get("workflow_id") or "")),
        "demo": False,
    }


def list_runs(root: Path, workflow_id: str) -> Dict[str, Any]:
    pairs = sorted(_workflow_tasks(root, workflow_id),
                   key=lambda pair: pair[0].task_id, reverse=True)
    return {"workflow_id": workflow_id,
            "runs": [_run_brief(*pair) for pair in pairs],
            "demo": False}


def read_evidence_preview(root: Path, evidence_id: str) -> Dict[str, Any]:
    if not re.fullmatch(r"ev1-[0-9a-f]{16}", evidence_id or ""):
        raise ApiError(HTTPStatus.BAD_REQUEST, "invalid evidence id", "bad_evidence_id")
    for task in _all_tasks(root, with_integrity=False):
        directory = _task_dir_for(root, task["task_id"])
        if directory is None:
            continue
        store = _store(directory)
        try:
            item = store.get(evidence_id)
        except Exception:  # noqa: BLE001
            continue
        if item is None:
            continue
        path = store.object_path(evidence_id)
        try:
            data = path.read_bytes()[:MAX_EVIDENCE_PREVIEW]
        except OSError as exc:
            raise ApiError(HTTPStatus.NOT_FOUND, f"evidence object unreadable: {exc}",
                           "evidence_unreadable")
        truncated = path.stat().st_size > MAX_EVIDENCE_PREVIEW
        try:
            content = data.decode("utf-8")
            binary = False
        except UnicodeDecodeError:
            content = data.decode("utf-8", "replace")
            binary = True
        return {
            "evidence_id": evidence_id,
            "task_id": task["task_id"],
            "path": _safe_text(item.path),
            "type": item.type,
            "bytes": path.stat().st_size,
            "truncated": truncated,
            "binary": binary,
            "content": _safe_text(content),
        }
    raise ApiError(HTTPStatus.NOT_FOUND, "evidence not found", "evidence_not_found")


def render_task_report(root: Path, task_id: str, verify: bool = True) -> str:
    from .report import build_model, render_html

    _find_task_dir(root, task_id)  # raises 404 before we render anything
    model = build_model(task_id, root=root, verify_evidence=verify)
    return render_html(model)


# ---------------------------------------------------------------------------
# request handling
# ---------------------------------------------------------------------------

_STATIC_MIME = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".webp": "image/webp",
    ".woff2": "font/woff2",
    ".ico": "image/x-icon",
    ".map": "application/json; charset=utf-8",
}


def _json_bytes(payload: Any) -> bytes:
    return json.dumps(payload, ensure_ascii=False, indent=None,
                      separators=(",", ":")).encode("utf-8")


class WorkbenchHandler(BaseHTTPRequestHandler):
    """One handler for the API, the static bundle and the SSE stream."""

    server_version = f"OpenProof/{APP_VERSION}"
    sys_version = ""
    protocol_version = "HTTP/1.1"

    #: The request body, read at most once. ``None`` means "not read yet" --
    #: which is what lets :meth:`_drain_body` know whether there is anything
    #: left in the socket to consume.
    _body: Optional[bytes] = None

    # -- plumbing ----------------------------------------------------------

    def log_message(self, fmt: str, *args: Any) -> None:  # noqa: A003
        if getattr(self.server, "quiet", False):
            return
        super().log_message(fmt, *args)

    def handle_one_request(self) -> None:
        # One handler instance serves every request on a keep-alive connection,
        # so the cached body must not survive into the next one.
        self._body = None
        super().handle_one_request()

    @property
    def root(self) -> Path:
        return self.server.root  # type: ignore[attr-defined]

    def _send(self, status: int, body: bytes, content_type: str,
              extra: Optional[Dict[str, str]] = None) -> None:
        self.send_response(status)
        if status == HTTPStatus.NO_CONTENT:
            # 204 means "no body": sending Content-Length with it makes some
            # clients wait for bytes that will never arrive.
            self.end_headers()
            return
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        # The workbench is local-only; a strict CSP costs nothing and stops the
        # viewer from ever becoming an execution surface.
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
            # frame-ancestors 'self' (not 'none'): the Reports page embeds the
            # rendered report in a same-origin iframe. 'none' blanked it.
            "script-src 'self'; connect-src 'self'; font-src 'self'; frame-ancestors 'self'",
        )
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _send_json(self, payload: Any, status: int = HTTPStatus.OK,
                   extra_headers: Optional[Dict[str, str]] = None) -> None:
        headers = {"Cache-Control": "no-store"}
        if extra_headers:
            headers.update(extra_headers)
        self._send(status, _json_bytes(payload),
                   "application/json; charset=utf-8", headers)

    def _drain_body(self) -> None:
        """Consume an unread request body before we answer.

        A mutation can be refused by the guard *before* its body is parsed. If
        we then close with bytes still in flight, Windows answers the client
        with an RST and the caller sees ``ConnectionAbortedError`` instead of
        the 403 we actually sent. Draining is bounded twice over: never above
        ``MAX_REQUEST_BYTES`` and never for a body already declared too large
        (that one is refused precisely so we do not have to read it).
        """
        if self._body is not None:
            # ``_read_body`` already took the bytes; reading again would block
            # until the client times out.
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return
        if length <= 0 or length > MAX_REQUEST_BYTES:
            return
        remaining = length
        try:
            while remaining > 0:
                chunk = self.rfile.read(min(remaining, 65536))
                if not chunk:
                    return
                remaining -= len(chunk)
        except (OSError, ValueError):
            return

    def _send_error_json(self, status: int, message: str, code: str,
                         detail: Any = None) -> None:
        payload: Dict[str, Any] = {"error": {"code": code, "message": message}}
        if detail is not None:
            payload["error"]["detail"] = detail
        self._send_json(payload, status)

    # -- server-sent events -------------------------------------------------

    def _event_filters(self, query: Dict[str, List[str]]) -> Dict[str, Any]:
        """Shared filters for the stream and the replay endpoint."""
        raw_after = self.headers.get("Last-Event-ID") or _first(query, "after") or "0"
        try:
            after = max(0, int(str(raw_after).strip()))
        except ValueError:
            after = 0
        return {
            "after": after,
            "task_id": _first(query, "task_id"),
            "workflow_id": _first(query, "workflow_id"),
            "agent_id": _first(query, "agent_id"),
            "event_type": _first(query, "event_type"),
        }

    def _serve_event_stream(self, query: Dict[str, List[str]]) -> None:
        self._guard_stream()
        filters = self._event_filters(query)
        server = self.server
        if not server.sse_acquire():  # type: ignore[attr-defined]
            raise ApiError(HTTPStatus.TOO_MANY_REQUESTS,
                           f"at most {SSE_MAX_CONNECTIONS} event streams are allowed",
                           "too_many_streams")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache, no-transform")
        self.send_header("Connection", "keep-alive")
        self.send_header("X-Accel-Buffering", "no")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'none'")
        self.end_headers()
        # This connection is a stream: keep-alive framing must not make the
        # next request wait for a Content-Length that will never arrive.
        self.close_connection = True
        cursor = filters["after"]
        seen: set = set()
        started = time.time()
        last_beat = started
        try:
            while time.time() - started < SSE_MAX_SECONDS:
                batch = eventbus.query(
                    self.root,
                    after=cursor,
                    task_id=filters["task_id"],
                    workflow_id=filters["workflow_id"],
                    agent_id=filters["agent_id"],
                    event_type=filters["event_type"],
                    limit=SSE_MAX_BATCH,
                )
                for event in batch:
                    sequence = int(event.get("sequence", event.get("seq", 0)))
                    cursor = max(cursor, sequence)
                    if event.get("event_id") in seen:
                        continue
                    seen.add(event.get("event_id"))
                    data = json.dumps(event, ensure_ascii=False, separators=(",", ":"))
                    frame = (f"id: {sequence}\n"
                             f"event: {event.get('event_type', 'task.progress')}\n"
                             f"data: {data}\n\n")
                    self.wfile.write(frame.encode("utf-8"))
                self.wfile.flush()
                now = time.time()
                if now - last_beat >= SSE_HEARTBEAT_SECONDS:
                    self.wfile.write(b": heartbeat\n\n")
                    self.wfile.flush()
                    last_beat = now
                time.sleep(SSE_POLL_INTERVAL)
        except (BrokenPipeError, ConnectionResetError, OSError):
            return
        finally:
            server.sse_release()  # type: ignore[attr-defined]

    # -- routing -----------------------------------------------------------

    def do_GET(self) -> None:  # noqa: N802 - http.server API
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        query = parse_qs(parsed.query)
        try:
            if path.startswith(API_PREFIX):
                self._handle_api(path[len(API_PREFIX):] or "/", query)
            else:
                self._serve_static(path)
        except ApiError as exc:
            self._send_error_json(exc.status, exc.message, exc.code, exc.detail)
        except BrokenPipeError:
            return
        except Exception as exc:  # noqa: BLE001 - never leak a traceback to the page
            if os.environ.get("OPENPROOF_DEBUG"):
                import traceback

                traceback.print_exc()
            else:
                print(f"webapi: {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
            self._send_error_json(HTTPStatus.INTERNAL_SERVER_ERROR,
                                  f"internal error: {type(exc).__name__}", "internal")

    do_HEAD = do_GET

    def _handle_api(self, path: str, query: Dict[str, List[str]]) -> None:
        root = self.root

        if path in ("/events", "/events/"):
            # A long-lived stream writes its own headers; it must not fall
            # through to the normal JSON error path after headers are sent.
            self._serve_event_stream(query)
            return

        if path in ("/events/cursor", "/events/cursor/"):
            self._guard_stream()
            self._send_json({"sequence": eventbus.current_sequence(root)})
            return

        if path in ("/events/replay", "/events/replay/"):
            self._guard_stream()
            filters = self._event_filters(query)
            limit = _int_param(query, "limit", 500, 1, 2000)
            events = eventbus.query(
                root, after=filters["after"], task_id=filters["task_id"],
                workflow_id=filters["workflow_id"], agent_id=filters["agent_id"],
                event_type=filters["event_type"], limit=limit,
            )
            self._send_json({
                "events": events,
                "next_after": max((int(e.get("sequence", 0)) for e in events),
                                  default=filters["after"]),
                "count": len(events),
            })
            return

        if path in ("/plans/preview", "/plans/preview/"):
            # Pure planning preview: no goal record, no task, no execution.
            self._guard_stream()
            text = (_first(query, "text") or "").strip()
            subject = _first(query, "subject") or str(root)
            self._send_json(_plan_preview(root, text, subject), HTTPStatus.OK)
            return

        if path in ("/governance/timeline", "/governance/timeline/"):
            self._send_json(build_governance_timeline(
                root, goal_id=_first(query, "goal")))
            return

        match = re.fullmatch(r"/governance/node/([^/]+)", path.rstrip("/"))
        if match:
            self._send_json(governance_node(root, unquote(match.group(1))))
            return

        if path in ("/collab/sessions", "/collab/sessions/"):
            self._send_json(_collab_sessions(root))
            return

        match = re.fullmatch(r"/collab/session/([^/]+)", path.rstrip("/"))
        if match:
            self._send_json(collab_session(root, unquote(match.group(1))))
            return

        if path in ("/plans/runs", "/plans/runs/"):
            self._send_json({"runs": _plan_runs(root), "demo": False})
            return

        match = re.fullmatch(r"/plans/runs/([^/]+)", path.rstrip("/"))
        if match:
            self._send_json(_plan_run_detail(root, match.group(1)))
            return

        if path in ("/health", "/health/"):
            self._send_json({
                "ok": True,
                "version": APP_VERSION,
                # Last segment only: enough to tell two installs apart, not
                # enough to hand a browser tab a directory layout.
                "home": _locator_label(str(root)),
                "started_at": getattr(self.server, "started_at", _iso_now()),
                "python": self.server.python_version,  # type: ignore[attr-defined]
            })
            return

        if path in ("/overview", "/overview/"):
            self._send_json(build_overview(root))
            return

        if path in ("/agents", "/agents/"):
            self._send_json(build_agents(root))
            return

        if path in ("/tasks", "/tasks/"):
            limit = _int_param(query, "limit", 200, 1, MAX_TASK_RECORDS)
            state = _first(query, "state")
            verdict = _first(query, "verdict")
            needle = (_first(query, "q") or "").strip().lower()
            items = _all_tasks(root)
            if state and state != "all":
                items = [t for t in items if t["state"] == state]
            if verdict and verdict != "all":
                if verdict == "none":
                    items = [t for t in items if not t["verdict"]]
                else:
                    items = [t for t in items if (t["verdict"] or "").upper() == verdict.upper()]
            if needle:
                items = [
                    t for t in items
                    if needle in t["task_id"].lower()
                    or needle in t["module_id"].lower()
                    or needle in t["subject_label"].lower()
                ]
            self._send_json({
                "generated_at": _iso_now(),
                "items": items[:limit],
                "total_before_limit": len(items),
                "demo": False,
            })
            return

        match = re.fullmatch(r"/tasks/([^/]+)/(control|log)", path.rstrip("/"))
        if match:
            task_id, suffix = match.group(1), match.group(2)
            try:
                if suffix == "control":
                    self._send_json(control_mod.status(root, task_id))
                else:
                    directory = _find_task_dir(root, task_id)
                    logs = sorted((directory / "runs").glob("*/adapter.log")) \
                        if (directory / "runs").is_dir() else []
                    text = logs[-1].read_text(encoding="utf-8", errors="replace") \
                        if logs else ""
                    self._send_json({
                        "task_id": task_id,
                        "log": sanitize_text(text[:200_000]) or "",
                        "truncated": len(text) > 200_000,
                    })
                return
            except Exception as exc:  # noqa: BLE001 - convert to a clean 404
                raise ApiError(HTTPStatus.NOT_FOUND, f"task {task_id!r} not found",
                               "task_not_found") from exc

        match = re.fullmatch(r"/tasks/([^/]+)(/events|/report)?", path.rstrip("/"))
        if match:
            task_id, suffix = match.group(1), match.group(2) or ""
            if suffix == "/events":
                directory = _find_task_dir(root, task_id)
                self._send_json({
                    "task_id": task_id,
                    "events": build_task_events(directory),
                    "demo": False,
                })
                return
            if suffix == "/report":
                verify = _first(query, "verify") not in ("0", "false")
                try:
                    html = render_task_report(root, task_id, verify=verify)
                except ApiError:
                    raise
                except Exception as exc:  # noqa: BLE001
                    raise ApiError(HTTPStatus.INTERNAL_SERVER_ERROR,
                                   f"report rendering failed: {type(exc).__name__}",
                                   "report_failed")
                self._send(HTTPStatus.OK, html.encode("utf-8"), "text/html; charset=utf-8",
                           {"Cache-Control": "no-store"})
                return
            self._send_json(build_task_detail(root, task_id))
            return

        if path in ("/evidence", "/evidence/"):
            self._send_json(build_evidence_index(root))
            return

        match = re.fullmatch(r"/evidence/([^/]+)", path.rstrip("/"))
        if match:
            self._send_json(read_evidence_preview(root, match.group(1)))
            return

        if path in ("/checks", "/checks/"):
            self._send_json(build_checks(root))
            return

        if path in ("/constellation", "/constellation/"):
            self._send_json(build_constellation(root))
            return

        if path in ("/workflows", "/workflows/"):
            self._send_json(build_workflows(root))
            return

        if path in ("/tools/mcp", "/tools/mcp/"):
            self._guard_stream()
            module_id = (_first(query, "module_id") or "").strip()
            if not module_id:
                raise ApiError(HTTPStatus.BAD_REQUEST, "module_id is required",
                               "bad_request")
            try:
                tools = mcp_mod.discovered_tools(module_id, root=root)
            except mcp_mod.MCPError as exc:
                raise ApiError(HTTPStatus.BAD_REQUEST, str(exc), "mcp_discovery_failed") from exc
            except KeyError as exc:
                raise ApiError(HTTPStatus.NOT_FOUND, f"module {module_id!r} not found",
                               "module_not_found") from exc
            self._send_json({
                "module_id": module_id,
                "tools": [{
                    "name": _safe_text(str(t.get("name") or "")),
                    "description": _safe_text(str(t.get("description") or "")),
                    "inputSchema": t.get("inputSchema") or {},
                } for t in tools],
                "demo": False,
            })
            return

        if path in ("/catalogue", "/catalogue/"):
            self._send_json(build_catalogue(root))
            return

        if path in ("/connector/calls", "/connector/calls/"):
            self._guard_stream()
            limit = _int_param(query, "limit", 50, 1, 200)
            session_id = _first(query, "session_id") or ""
            self._send_json(connector_calls(root, limit=limit,
                                            session_id=session_id))
            return

        if path in ("/connector/sessions", "/connector/sessions/"):
            self._guard_stream()
            limit = _int_param(query, "limit", 50, 1, 200)
            self._send_json(connector_sessions(root, limit=limit))
            return

        if path in ("/connectors", "/connectors/"):
            from . import connector

            self._send_json({
                "schema": "openproof.connector/1",
                "connectors": [
                    {
                        "connector_id": c.connector_id, "name": c.name,
                        "transports": list(c.transports), "trust": c.trust,
                        "description": c.description, "homepage": c.homepage,
                    }
                    for c in connector.builtin_connectors()
                ],
                "demo": False,
            })
            return

        if path in ("/mcp", "/mcp/"):
            self._guard_stream()
            self._send_json(mcp_get(root))
            return

        match = re.fullmatch(r"/workflows/([^/]+)(/runs)?", path.rstrip("/"))
        if match:
            workflow_id, suffix = match.group(1), match.group(2) or ""
            if suffix == "/runs":
                self._send_json(list_runs(root, workflow_id))
                return
            self._send_json(build_workflow(root, workflow_id))
            return

        match = re.fullmatch(r"/runs/([^/]+)", path.rstrip("/"))
        if match:
            self._send_json(build_run(root, match.group(1)))
            return

        if path in ("/modules", "/modules/"):
            payload = build_agents(root)
            self._send_json({
                "generated_at": payload["generated_at"],
                "modules": payload["agents"],
                "demo": False,
            })
            return

        if path in ("/events/stream", "/events/stream/"):
            self._stream_events()
            return

        raise ApiError(HTTPStatus.NOT_FOUND, f"no such endpoint: {path}", "no_endpoint")

    # -- mutations ---------------------------------------------------------
    #
    # These are the first endpoints that change something, so they carry the
    # whole cross-site story themselves. A malicious page cannot reach them:
    #
    # * the socket is bound to loopback, so only this machine can connect;
    # * ``Host`` must be one of our own names, which defeats DNS rebinding (the
    #   attacker's domain resolves to 127.0.0.1, but the browser still sends
    #   ``Host: evil.example``);
    # * ``Origin``, when the browser sends it, must be this exact origin;
    # * ``Content-Type`` must be ``application/json``, which a cross-site HTML
    #   form cannot produce, so no "simple request" can slip through;
    # * the body is capped before it is parsed.
    #
    # None of this is a substitute for the fact that the CLI is the only way to
    # create a module: a workflow node may only name a capability that is
    # already registered, and may not carry a command string at all.

    def _allowed_hosts(self) -> set:
        port = getattr(self.server, "server_address", ("", 0))[1]
        names = {"127.0.0.1", "localhost", "[::1]"}
        return {f"{name}:{port}" for name in names}

    def _guard_stream(self) -> None:
        """Read-only streams are still content: refuse DNS-rebinding lookups.

        EventSource cannot send a custom header and does not send Origin on a
        plain same-origin GET, so Host is the one reliable browser signal here.
        """
        allowed = self._allowed_hosts()
        host = (self.headers.get("Host") or "").strip().lower()
        if host not in allowed:
            raise ApiError(HTTPStatus.FORBIDDEN,
                           "this workbench only answers requests addressed to itself",
                           "host_not_allowed")
        site = (self.headers.get("Sec-Fetch-Site") or "").strip().lower()
        if site and site not in ("same-origin", "none"):
            raise ApiError(HTTPStatus.FORBIDDEN, "cross-site request refused",
                           "cross_site_refused")

    def _guard_mutation(self, *, require_json: bool = True) -> None:
        allowed = self._allowed_hosts()
        host = (self.headers.get("Host") or "").strip().lower()
        if host not in allowed:
            raise ApiError(HTTPStatus.FORBIDDEN,
                           "this workbench only answers requests addressed to itself",
                           "host_not_allowed")
        site = (self.headers.get("Sec-Fetch-Site") or "").strip().lower()
        if site and site not in ("same-origin", "none"):
            raise ApiError(HTTPStatus.FORBIDDEN, "cross-site request refused",
                           "cross_site_refused")
        origin = (self.headers.get("Origin") or "").strip().lower()
        if origin and origin not in {f"http://{name}" for name in allowed}:
            raise ApiError(HTTPStatus.FORBIDDEN, "cross-origin request refused",
                           "cross_site_refused")
        if not require_json:
            return
        content_type = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if content_type != "application/json":
            raise ApiError(HTTPStatus.UNSUPPORTED_MEDIA_TYPE,
                           "request body must be application/json", "bad_content_type")

    def _read_body(self) -> bytes:
        """The request body, read exactly once and never above the cap."""
        if self._body is not None:
            return self._body
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            raise ApiError(HTTPStatus.BAD_REQUEST, "bad Content-Length",
                           "bad_request") from None
        if length <= 0:
            raise ApiError(HTTPStatus.BAD_REQUEST, "empty request body", "bad_request")
        if length > MAX_REQUEST_BYTES:
            raise ApiError(HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                           f"request body exceeds {MAX_REQUEST_BYTES} bytes",
                           "body_too_large")
        self._body = self.rfile.read(length)
        return self._body

    def _read_json(self) -> Any:
        raw = self._read_body()
        try:
            return json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            raise ApiError(HTTPStatus.BAD_REQUEST, "request body is not valid JSON",
                           "bad_json") from None

    def _dispatch_mutation(self, method: str) -> None:
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        try:
            if not path.startswith(API_PREFIX):
                raise ApiError(HTTPStatus.NOT_FOUND, "no such endpoint", "no_endpoint")
            route = path[len(API_PREFIX):].rstrip("/") or "/"
            root = self.root

            if method == "POST":
                if route == "/plans":
                    self._guard_mutation()
                    self._send_json(create_plan(root, self._read_json()),
                                    HTTPStatus.CREATED)
                    return
                if route == "/tasks/from-plan":
                    self._guard_mutation()
                    self._send_json(execute_plan(root, self._read_json()),
                                    HTTPStatus.ACCEPTED)
                    return
                if route == "/governance/direction-change":
                    self._guard_mutation()
                    self._send_json(change_direction(root, self._read_json()),
                                    HTTPStatus.CREATED)
                    return
                if route == "/connectors/invite":
                    self._guard_mutation()
                    payload = self._read_json()
                    self._send_json(connector_invite(
                        root, payload, headers=self.headers,
                        served_port=self.server.server_address[1]),
                        HTTPStatus.CREATED)
                    return
                if route == "/connectors/verify":
                    self._guard_mutation()
                    payload = self._read_json()  # consume body once; no stale bytes
                    self._send_json(connector_verify(
                        root, payload, headers=self.headers,
                        served_port=self.server.server_address[1]),
                        HTTPStatus.ACCEPTED)
                    return
                if route == "/mcp":
                    self._guard_mutation()
                    incoming = (self.headers.get("Mcp-Session-Id") or "").strip()
                    response, session_id = mcp_frame(
                        root, self._read_json(), session_id=incoming)
                    extra = {"Mcp-Session-Id": session_id} if session_id else None
                    self._send_json(response, extra_headers=extra)
                    return
                if route == "/collab/sessions":
                    self._guard_mutation()
                    self._send_json(create_collab_session(root, self._read_json()),
                                    HTTPStatus.CREATED)
                    return
                match = re.fullmatch(r"/collab/session/([^/]+)/cancel", route)
                if match:
                    self._guard_mutation()
                    self._send_json(cancel_collab_session(
                        root, unquote(match.group(1)), self._read_json()))
                    return
                if route == "/workflows":
                    self._guard_mutation()
                    self._send_json(create_workflow(root, self._read_json()),
                                    HTTPStatus.CREATED)
                    return
                match = re.fullmatch(r"/workflows/([^/]+)/run", route)
                if match:
                    self._guard_mutation()
                    self._read_json()  # body is ignored, but must be well-formed
                    self._send_json(start_workflow_run(root, match.group(1)),
                                    HTTPStatus.ACCEPTED)
                    return
                match = re.fullmatch(r"/tasks/([^/]+)/cancel", route)
                if match:
                    self._guard_mutation()
                    payload = self._read_json()
                    reason = str(payload.get("reason") or "user request")[:200]
                    try:
                        result = control_mod.request_cancel(root, match.group(1),
                                                            reason=reason)
                    except control_mod.UnsupportedCancel as exc:
                        raise ApiError(HTTPStatus.CONFLICT, str(exc),
                                       "cancel_unsupported") from exc
                    except control_mod.ControlError as exc:
                        raise ApiError(HTTPStatus.NOT_FOUND, str(exc),
                                       "task_not_found") from exc
                    self._send_json(result, HTTPStatus.ACCEPTED)
                    return
                raise ApiError(HTTPStatus.NOT_FOUND, f"no such endpoint: {route}",
                               "no_endpoint")

            if method == "PUT":
                match = re.fullmatch(r"/workflows/([^/]+)", route)
                if match:
                    self._guard_mutation()
                    self._send_json(update_workflow(root, match.group(1), self._read_json()))
                    return
                raise ApiError(HTTPStatus.NOT_FOUND, f"no such endpoint: {route}",
                               "no_endpoint")

            if method == "DELETE":
                match = re.fullmatch(r"/workflows/([^/]+)", route)
                if match:
                    self._guard_mutation(require_json=False)
                    delete_workflow(root, match.group(1))
                    self._send(HTTPStatus.NO_CONTENT, b"", "application/json; charset=utf-8")
                    return
                raise ApiError(HTTPStatus.NOT_FOUND, f"no such endpoint: {route}",
                               "no_endpoint")

            raise ApiError(HTTPStatus.METHOD_NOT_ALLOWED, "method not allowed",
                           "bad_method")
        except ApiError as exc:
            # Read whatever body the client is still sending: answering a
            # request whose bytes we never consumed makes Windows reset the
            # connection, and the caller loses the error above.
            self._drain_body()
            self._send_error_json(exc.status, exc.message, exc.code, exc.detail)
        except BrokenPipeError:
            return
        except Exception as exc:  # noqa: BLE001 - never leak a traceback
            if os.environ.get("OPENPROOF_DEBUG"):
                import traceback

                traceback.print_exc()
            else:
                print(f"webapi: {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
            self._drain_body()
            self._send_error_json(HTTPStatus.INTERNAL_SERVER_ERROR,
                                  f"internal error: {type(exc).__name__}", "internal")

    def do_POST(self) -> None:  # noqa: N802 - http.server API
        self._dispatch_mutation("POST")

    def do_PUT(self) -> None:  # noqa: N802 - http.server API
        self._dispatch_mutation("PUT")

    def do_DELETE(self) -> None:  # noqa: N802 - http.server API
        self._dispatch_mutation("DELETE")

    # -- sse ---------------------------------------------------------------

    def _stream_events(self) -> None:
        """Heartbeat-only stream, reserved for live task events.

        It sends *nothing but clock ticks* today. That is deliberate: a stream
        that pretended to push task progress would be the exact kind of fake
        real-time the product forbids.
        """
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True
        try:
            self.wfile.write(b"retry: 5000\n\n")
            self.wfile.write(
                f"event: hello\ndata: {json.dumps({'ok': True, 'version': APP_VERSION})}\n\n"
                .encode("utf-8"))
            self.wfile.flush()
            for _ in range(6):
                time.sleep(2.0)
                beat = json.dumps({"at": _iso_now(), "live": False})
                self.wfile.write(f"event: heartbeat\ndata: {beat}\n\n".encode("utf-8"))
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            return

    # -- static ------------------------------------------------------------

    def _serve_static(self, path: str) -> None:
        root = STATIC_ROOT
        if not root.is_dir() or not (root / "index.html").is_file():
            self._send(
                HTTPStatus.SERVICE_UNAVAILABLE,
                ("The workbench bundle is not built yet.\n\n"
                 "  cd web && npm install && npm run build\n\n"
                 "Then reload this page.\n").encode("utf-8"),
                "text/plain; charset=utf-8",
            )
            return

        relative = path.lstrip("/") or "index.html"
        if relative.endswith("/"):
            relative += "index.html"
        candidate = (root / relative).resolve()
        try:
            candidate.relative_to(root.resolve())
        except ValueError:
            raise ApiError(HTTPStatus.FORBIDDEN, "path escapes the bundle", "bad_path")

        if not candidate.is_file():
            # SPA fallback: client-side routes are not files on disk.
            if "." not in Path(relative).name:
                candidate = root / "index.html"
            else:
                raise ApiError(HTTPStatus.NOT_FOUND, "asset not found", "asset_not_found")

        try:
            body = candidate.read_bytes()
        except OSError as exc:
            raise ApiError(HTTPStatus.INTERNAL_SERVER_ERROR, f"could not read asset: {exc}",
                           "asset_unreadable")

        suffix = candidate.suffix.lower()
        content_type = _STATIC_MIME.get(suffix) or mimetypes.guess_type(candidate.name)[0] \
            or "application/octet-stream"
        cache = ("no-cache" if candidate.name == "index.html"
                 else "public, max-age=31536000, immutable")
        self._send(HTTPStatus.OK, body, content_type, {
            "Cache-Control": cache,
            "Last-Modified": formatdate(candidate.stat().st_mtime, usegmt=True),
        })


def _first(query: Dict[str, List[str]], key: str) -> Optional[str]:
    values = query.get(key)
    return values[0] if values else None


def _int_param(query: Dict[str, List[str]], key: str, default: int,
               low: int, high: int) -> int:
    raw = _first(query, key)
    if raw is None:
        return default
    try:
        value = int(raw)
    except ValueError:
        return default
    return max(low, min(high, value))


# ---------------------------------------------------------------------------
# server lifecycle
# ---------------------------------------------------------------------------

class WorkbenchServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address: Tuple[str, int], root: Path, quiet: bool = False) -> None:
        self.root = Path(root)
        self.quiet = quiet
        self.started_at = _iso_now()
        self.python_version = "%d.%d.%d" % sys.version_info[:3]
        self._sse_clients = 0
        self._sse_lock = threading.Lock()
        super().__init__(address, WorkbenchHandler)

    def sse_acquire(self) -> bool:
        with self._sse_lock:
            if self._sse_clients >= SSE_MAX_CONNECTIONS:
                return False
            self._sse_clients += 1
            return True

    def sse_release(self) -> None:
        with self._sse_lock:
            self._sse_clients = max(0, self._sse_clients - 1)


def find_free_port(host: str, preferred: int) -> int:
    """Return ``preferred`` when it is free, else an OS-assigned port."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            probe.bind((host, preferred))
            return preferred
        except OSError:
            pass
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind((host, 0))
        return int(probe.getsockname()[1])


#: The only hosts this server will bind. The workbench can create runs, so
#: exposing it on a LAN interface would be a remote execution surface with extra
#: steps; a reverse proxy is the intended way to publish it, with the operator
#: owning that decision.
LOOPBACK_HOSTS = ("127.0.0.1", "localhost", "::1")


def serve(host: str = "127.0.0.1", port: int = 8765, root: Optional[Path] = None,
          quiet: bool = False, fallback_port: bool = True) -> int:
    if host not in LOOPBACK_HOSTS:
        raise SystemExit(
            f"refusing to bind {host!r}: the workbench may create runs, so it "
            f"only listens on {' / '.join(LOOPBACK_HOSTS)}. "
            f"Put a reverse proxy in front of it if it must be reachable.")
    root = Path(root) if root is not None else registry.default_root()
    root.mkdir(parents=True, exist_ok=True)
    if port == 0 and fallback_port:
        port = find_free_port(host, 8765)
    # A crash inside a background run must reach a human, not vanish with the
    # thread.
    wf.set_logger(lambda message: print(f"workflow: {message}",
                                        file=sys.stderr, flush=True))
    # Publish the registry as agents once per service start. Dedupe keys keep
    # a restart from creating a second "registration" for the same module.
    try:
        for entry in registry.discover(root=root):
            eventbus.publish(root, "agent.registered", agent_id=entry.id,
                             module_id=entry.id,
                             payload={"name": entry.manifest.name,
                                      "healthy": bool(entry.healthy),
                                      "capabilities": [c.name for c in
                                                       entry.manifest.capabilities]},
                             dedupe_key=f"agent.registered:{entry.id}")
    except Exception as exc:  # noqa: BLE001 - event publishing must not block startup
        print(f"webapi: agent registration failed: {exc}", file=sys.stderr, flush=True)
    server = WorkbenchServer((host, port), root=root, quiet=quiet)
    actual = server.server_address[1]
    bundle = "built" if (STATIC_ROOT / "index.html").is_file() else "missing"
    print(f"openproof workbench  http://{host}:{actual}")
    print(f"  home   {sanitize_text(str(root))}")
    print(f"  bundle {bundle}  ({sanitize_text(str(STATIC_ROOT))})")
    print("  stop   Ctrl+C")
    try:
        server.serve_forever(poll_interval=0.25)
    except KeyboardInterrupt:
        print("\nstopping")
    finally:
        server.server_close()
    return 0
