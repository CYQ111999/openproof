"""The runner: one capability, one task directory, one verdict.

The order of operations is the contract, so it is written down once here:

    create task (queued)  ->  TASK_CREATED
    mark running          ->  TASK_STARTED / ADAPTER_STARTED
    invoke adapter        ->  runs/<run_id>/adapter.log
    parse envelope        ->  (unparseable  =>  ERROR envelope, never SKIPPED)
    record evidence       ->  EVIDENCE_CREATED per artifact
    write result.json     ->  (atomic)
    decide verdict        ->  VERDICT_DECIDED
    mark finished         ->  TASK_SUCCEEDED / TASK_FAILED

Anything that prevents a conclusion produces ``ERROR`` and a non-zero exit. The
runner never invents ``PASS``: a missing module, a missing runtime, a timeout and
an unparseable payload are four different messages and four non-zero codes.
"""

from __future__ import annotations

import dataclasses
import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence

from ..exit_codes import INCOMPLETE
from ..models import CheckStatus, utc_now_iso
from ..report_io import ReportWriteError, write_text_files
from . import registry as registry_mod
from .adapter import AdapterError, InvocationResult, invoke
from .envelope import Envelope, EnvelopeError, parse as parse_envelope, synthesize_error
from . import control as control_mod
from . import events as eventbus
from .evidence import EvidenceError, EvidenceStore
from .manifest import Capability, ModuleManifest
from .taskstore import (
    ADAPTER_LOG_FILENAME,
    RESULT_FILENAME,
    Task,
    TaskError,
    copy_input,
    create_task,
    find_task_directory,
    list_tasks,
    load_task,
    run_dir,
    save_task,
    task_dir,
    workspace_dir,
)
from .verdict import verdict_to_exit

DEFAULT_ENVELOPE_OUTPUT = "result"


@dataclass(frozen=True)
class RunOutcome:
    task: Task
    envelope: Optional[Envelope]
    exit_code: int
    run_id: str
    task_directory: Path


def _write_log(path: Path, text: str) -> None:
    try:
        write_text_files([(path, text)])
    except ReportWriteError:
        # The log is diagnostic only; losing it must not lose the verdict.
        pass


def _diagnostic_tail(text: Optional[str], limit: int = 400) -> str:
    """Last few meaningful lines a worker printed, for a failure message."""
    lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
    if not lines:
        return ""
    body = " | ".join(lines[-3:])
    return body[-limit:]


def _resolve_health_failure(entry, *, subject: Path, root: Path, capability: str,
                            fail_on_incomplete: bool,
                            parent_task_id: Optional[str] = None) -> RunOutcome:
    """A module that cannot run still produces an auditable task record."""
    entry_id = entry.id
    ws = workspace_dir(str(subject), root)
    task = create_task(module_id=entry_id, capability=capability,
                       subject={"kind": "repo", "locator": str(subject)},
                       inputs={}, module_version=entry.manifest.version or "",
                       parent_task_id=parent_task_id)
    directory = task_dir(ws, task.task_id)
    directory.mkdir(parents=True, exist_ok=True)
    save_task(task, directory)
    eventbus.publish(root, "TASK_CREATED", task_id=task.task_id,
                     module_id=entry_id, capability=capability)
    message = "; ".join(entry.problems) or "module is not usable"
    eventbus.publish(root, "TASK_FAILED", task_id=task.task_id,
                     module_id=entry_id, capability=capability, level="error",
                     payload={"reason": "MODULE_UNUSABLE", "problems": list(entry.problems)})
    failed = task.replaced(state="failed", verdict=None, verdict_code=4)
    save_task(failed, directory)
    envelope = synthesize_error(module_id=entry_id, capability=capability,
                                transport="unknown", error=message, exit_code=-1)
    _write_log(directory / "runs" / "unusable" / ADAPTER_LOG_FILENAME, message + "\n")
    return RunOutcome(task=failed, envelope=envelope, exit_code=4,
                      run_id="unusable", task_directory=directory)


def run_capability(*, module_id: str, capability: str, subject: Path,
                   inputs: Dict[str, Path] = None, root: Path = None,
                   extra_dirs: Sequence[Path] = (), arguments: Dict[str, Any] = None,
                   http_payload: Dict[str, Any] = None,
                   timeout_override: int = None,
                   fail_on_incomplete: bool = False,
                   parent_task_id: Optional[str] = None,
                   workflow_id: Optional[str] = None,
                   node_id: Optional[str] = None,
                   env_overrides: Optional[Dict[str, str]] = None,
                   http_headers: Optional[Dict[str, str]] = None,
                   tool_override: Optional[str] = None,
                   cancel_check: Optional[Callable[[], bool]] = None,
                   on_event: Callable[[Dict[str, Any]], None] = None) -> RunOutcome:
    subject = Path(subject)
    root = Path(root) if root is not None else registry_mod.default_root()
    inputs = dict(inputs or {})

    try:
        entry = registry_mod.get(module_id, extra_dirs=extra_dirs, root=root)
    except KeyError:
        ws = workspace_dir(str(subject), root)
        task = create_task(module_id=module_id, capability=capability,
                           subject={"kind": "repo", "locator": str(subject)},
                           inputs={}, parent_task_id=parent_task_id)
        directory = task_dir(ws, task.task_id)
        directory.mkdir(parents=True, exist_ok=True)
        save_task(task, directory)
        eventbus.publish(root, "TASK_FAILED", task_id=task.task_id,
                         module_id=module_id, capability=capability, level="error",
                         payload={"reason": "MODULE_NOT_FOUND"})
        failed = task.replaced(state="failed", verdict=None, verdict_code=2)
        save_task(failed, directory)
        envelope = synthesize_error(
            module_id=module_id, capability=capability, transport="unknown",
            error=f"module {module_id!r} not found in {root}",
        )
        return RunOutcome(task=failed, envelope=envelope, exit_code=2,
                          run_id="missing", task_directory=directory)

    if not entry.healthy:
        return _resolve_health_failure(entry, subject=subject, root=root,
                                       capability=capability,
                                       fail_on_incomplete=fail_on_incomplete,
                                       parent_task_id=parent_task_id)

    manifest: ModuleManifest = entry.manifest
    try:
        cap: Capability = manifest.capability(capability)
    except KeyError as exc:
        return _resolve_health_failure(entry, subject=subject, root=root,
                                       capability=capability,
                                       fail_on_incomplete=fail_on_incomplete,
                                       parent_task_id=parent_task_id)

    ws = workspace_dir(str(subject), root)
    task = create_task(module_id=module_id, capability=capability,
                       subject={"kind": "repo", "locator": str(subject)},
                       inputs={}, module_version=manifest.version or "",
                       parent_task_id=parent_task_id)
    directory = task_dir(ws, task.task_id)
    directory.mkdir(parents=True, exist_ok=True)

    def cancelled_now() -> bool:
        # Either this task's own marker or the parent workflow's marker. The
        # adapter polls this while the child process is alive.
        return control_mod.is_requested(directory) or bool(
            cancel_check and cancel_check())

    def emit(type_: str, **kwargs) -> None:
        # The unified bus writes the canonical global stream first and then
        # projects the same (already redacted) event into this task's log.
        payload = dict(kwargs.pop("data", None) or {})
        level = kwargs.pop("level", "info")
        # Agent Hub and Constellation consume the same stream as Task Center;
        # they need a status fact tied to the module/agent, not a second
        # page-specific poll. It is written *before* the task event so legacy
        # consumers still see the terminal task event last on this task's log.
        agent_status = {
            "TASK_STARTED": "working",
            "TASK_SUCCEEDED": "idle",
            "TASK_FAILED": "idle",
            "TASK_CANCELLED": "idle",
        }.get(type_)
        if agent_status:
            eventbus.publish(
                root, "agent.status_changed", task_id=task.task_id,
                workflow_id=workflow_id, node_id=node_id, agent_id=module_id,
                module_id=module_id, capability=capability,
                payload={"status": agent_status, "of": type_},
            )
        event = eventbus.publish(
            root, type_, task_id=task.task_id, workflow_id=workflow_id,
            node_id=node_id, module_id=module_id, capability=capability,
            payload=payload, level=level, **kwargs,
        )
        if on_event is not None:
            on_event(event)

    save_task(task, directory)
    emit("TASK_CREATED")
    emit("TASK_QUEUED")

    run_id = "r-" + utc_now_iso().replace(":", "").replace("-", "")[:15]
    rd = run_dir(ws, task.task_id, run_id)
    rd.mkdir(parents=True, exist_ok=True)

    if cancelled_now():
        if not control_mod.is_requested(directory):
            emit("TASK_CANCEL_REQUESTED",
                 data={"reason": "parent workflow cancelled"})
        control_mod.confirm_cancel(root, task.task_id, killed=False,
                                   transport=cap.transport,
                                   detail="cancelled before invocation")
        cancelled_envelope = synthesize_error(
            module_id=module_id, capability=capability, transport=cap.transport,
            error="task cancelled before invocation", exit_code=-1)
        return RunOutcome(task=load_task(directory), envelope=cancelled_envelope,
                          exit_code=INCOMPLETE, run_id=run_id,
                          task_directory=directory)

    running = task.replaced(state="running")
    save_task(running, directory)
    emit("TASK_STARTED")
    emit("ADAPTER_STARTED", data={"run_id": run_id, "transport": cap.transport})

    # ---- inputs -----------------------------------------------------------
    input_paths: Dict[str, Path] = {}
    for name, source in inputs.items():
        if name not in cap.inputs:
            # An undeclared input is a caller bug, not a module problem.
            note = f"input {name!r} is not declared by capability {capability!r}"
            emit("TASK_NOTE", level="warning", data={"note": note})
            continue
        # The file is named after the *declared input*, not after whatever the
        # caller's file happened to be called: a capability that declares
        # ``inputs=("upstream",)`` reaches ``input/upstream``, which is the only
        # name it can know. Naming it after the source broke every chain where
        # the upstream artifact was not literally called ``upstream``.
        rel = copy_input(directory, name, Path(source))
        input_paths[name] = directory / rel

    if input_paths:
        # Auditable: the task record names the inputs it was given, so a
        # downstream reader can tell what a node consumed without guessing.
        running = running.replaced(
            inputs={name: path.relative_to(directory).as_posix()
                    for name, path in input_paths.items()})
        save_task(running, directory)
        emit("INPUTS_CAPTURED",
             data={"inputs": sorted(input_paths)})

    output_paths: Dict[str, Path] = {name: rd / name for name in cap.outputs}

    # ---- invoke -----------------------------------------------------------
    started_iso = utc_now_iso()
    started = time.time()
    invocation_error: Optional[str] = None
    result: Optional[InvocationResult] = None
    timeout_s = timeout_override if timeout_override else cap.timeout_s
    try:
        effective = dataclasses.replace(cap, timeout_s=timeout_s)
        result = invoke(effective, manifest, inputs=input_paths,
                        outputs=output_paths, run_dir=rd, subject=subject,
                        arguments=arguments, http_payload=http_payload,
                        env_overrides=env_overrides, http_headers=http_headers,
                        tool_override=tool_override, cancel_check=cancelled_now)
    except (AdapterError, OSError) as exc:
        invocation_error = f"{type(exc).__name__}: {exc}"
    except Exception as exc:  # noqa: BLE001 - a crash must never look like a verdict
        invocation_error = f"{type(exc).__name__}: {exc}"

    duration_ms = int((time.time() - started) * 1000)
    finished_iso = utc_now_iso()

    if cap.transport == "mcp_stdio":
        emit("TASK_NOTE", level="info",
             data={"tool": tool_override or cap.tool,
                   "transport": "mcp_stdio"})

    if result is not None and result.cancelled:
        # The adapter already killed the tree it owned. Confirm once with the
        # real outcome; a process that exited first is never relabelled here.
        if result.transport != "in_process":
            _write_log(rd / ADAPTER_LOG_FILENAME, result.stdout or "")
        state = control_mod.confirm_cancel(
            root, task.task_id, killed=result.killed_tree,
            transport=result.transport,
            detail=f"cancellation observed after {duration_ms}ms")
        cancelled_envelope = synthesize_error(
            module_id=module_id, capability=capability, transport=cap.transport,
            error="task cancelled; no verdict was produced", exit_code=-1,
            started_at=started_iso, finished_at=finished_iso,
            duration_ms=duration_ms,
        )
        if state["status"] == "cancelled":
            return RunOutcome(task=load_task(directory), envelope=cancelled_envelope,
                              exit_code=INCOMPLETE, run_id=run_id,
                              task_directory=directory)
        # A completion won the race: fall through and keep its real envelope.

    if result is not None and result.transport != "in_process":
        # For in-process modules "stdout" *is* the envelope, which is already
        # persisted as result.json; copying it into adapter.log would just be a
        # second, staler copy of the same bytes.
        _write_log(rd / ADAPTER_LOG_FILENAME, result.stdout or "")
        emit("ADAPTER_LOG", data={"run_id": run_id, "chars": len(result.stdout or "")})

    # ---- compute the envelope --------------------------------------------
    envelope: Envelope
    if invocation_error is not None:
        envelope = synthesize_error(
            module_id=module_id, capability=capability, transport=cap.transport,
            error=f"adapter could not run: {invocation_error}",
            exit_code=-1, started_at=started_iso, finished_at=finished_iso,
            duration_ms=duration_ms,
        )
    else:
        assert result is not None
        payload: Optional[Dict[str, Any]] = None
        payload_error = ""
        envelope_output = output_paths.get(DEFAULT_ENVELOPE_OUTPUT)
        if envelope_output is not None and envelope_output.is_file():
            try:
                payload = json.loads(envelope_output.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                payload_error = f"envelope file is not valid JSON: {exc}"
        elif (result.stdout or "").strip().startswith("{"):
            try:
                payload = json.loads(result.stdout)
            except ValueError as exc:
                payload_error = f"stdout is not valid JSON: {exc}"
        else:
            # Whatever the worker printed is the only clue we have; dropping it
            # leaves the user with "no envelope" and no reason.
            tail = _diagnostic_tail(result.stdout)
            payload_error = (
                f"module produced no envelope "
                f"(declared outputs: {sorted(cap.outputs) or 'none'}; "
                f"exit_code={result.exit_code})"
                + (f": {tail}" if tail else "")
            )

        if payload is None:
            if result.timed_out:
                # "no envelope" is technically true but useless: the user needs to
                # know the module was killed, and after how long.
                payload_error = (
                    f"module timed out after {timeout_s}s; its process tree was "
                    f"terminated before it could report"
                    + (f" ({payload_error})" if payload_error else "")
                )
            envelope = synthesize_error(
                module_id=module_id, capability=capability, transport=cap.transport,
                error=payload_error or "no envelope",
                exit_code=result.exit_code, timed_out=result.timed_out,
                started_at=started_iso, finished_at=finished_iso,
                duration_ms=duration_ms,
            )
        else:
            try:
                envelope = parse_envelope(payload, module_id=module_id,
                                          capability=capability,
                                          namespace=manifest.checks_namespace)
            except EnvelopeError as exc:
                envelope = synthesize_error(
                    module_id=module_id, capability=capability,
                    transport=cap.transport,
                    error=f"envelope rejected: {exc}", exit_code=result.exit_code,
                    timed_out=result.timed_out, started_at=started_iso,
                    finished_at=finished_iso, duration_ms=duration_ms,
                )
            else:
                envelope = dataclasses.replace(
                    envelope, transport=cap.transport, exit_code=result.exit_code,
                    timed_out=result.timed_out,
                    started_at=envelope.started_at or started_iso,
                    finished_at=envelope.finished_at or finished_iso,
                    duration_ms=envelope.duration_ms or duration_ms,
                )

    # ---- evidence ---------------------------------------------------------
    # A module that points at evidence it did not write has not produced a
    # verifiable result. That is not a warning: recording it as one lets the run
    # exit 0 while the report cites an artifact that does not exist. So every
    # failure is collected, every *good* artifact is still recorded (one broken
    # reference must not hide the others), and then the task fails.
    store = EvidenceStore(directory)
    recorded: List[Dict[str, Any]] = []
    integrity_problems: List[Dict[str, Any]] = []
    for ref in envelope.evidence:
        rel_in_run = str(ref.get("path", ""))
        rel_to_task = f"runs/{run_id}/{rel_in_run}"
        try:
            record = store.put_file(rel_to_task, type_=str(ref.get("type", "artifact")),
                                    redacted=bool(ref.get("redacted", True)))
        except EvidenceError as exc:
            reason = str(exc)
            integrity_problems.append({"path": rel_in_run, "reason": reason})
            emit("EVIDENCE_FAILED", level="error",
                 data={"run_id": run_id, "path": rel_in_run, "reason": reason})
            continue
        recorded.append({"evidence_id": record.evidence_id,
                         "type": record.type, "path": record.path,
                         "sha256": record.sha256, "redacted": record.redacted})
        emit("EVIDENCE_CREATED", data={"evidence_id": record.evidence_id,
                                       "type": record.type})

    # Re-read what we just wrote. ``put_file`` hashed bytes it read; if the file
    # changed between that read and now, the reference is already stale and the
    # report would link to content nobody verified. Cheap, and it is the whole
    # point of content addressing.
    for entry in recorded:
        if not store.verify_object(entry["evidence_id"]):
            integrity_problems.append({
                "path": entry["path"],
                "reason": f"stored object {entry['evidence_id']} does not hash to its id",
            })
            emit("EVIDENCE_FAILED", level="error",
                 data={"run_id": run_id, "path": entry["path"],
                       "reason": "stored object does not match its digest"})

    # The envelope must only ever describe evidence that was actually recorded:
    # an unverified reference in result.json is exactly the thing the report is
    # not allowed to render as trustworthy. So this replaces, it does not merge.
    envelope = dataclasses.replace(envelope, evidence=tuple(recorded))

    if integrity_problems:
        detail = "; ".join(f"{p['path']}: {p['reason']}" for p in integrity_problems)
        # Keep the module's rows: they are still what it *said*. What changes is
        # the verdict -- an unverifiable result cannot be concluded either way.
        failed_envelope = dataclasses.replace(
            envelope,
            status=CheckStatus.ERROR,
            error=f"evidence integrity failure ({len(integrity_problems)}): {detail}",
        )
        try:
            write_text_files([(rd / RESULT_FILENAME,
                               json.dumps(failed_envelope.to_dict(), indent=2,
                                          ensure_ascii=False) + "\n")])
        except ReportWriteError as exc:
            emit("TASK_NOTE", level="error",
                 data={"note": f"could not persist failed result.json: {exc}"})
        emit("TASK_FAILED", level="error",
             data={"reason": "EVIDENCE_INTEGRITY", "detail": detail,
                   "paths": [p["path"] for p in integrity_problems],
                   "recorded": len(recorded)})
        # ``running`` -- not ``task`` -- is the record that carries the inputs
        # captured above. Finalising from the pre-input task silently wiped
        # ``input: {...}`` out of task.json, so the audit trail only existed
        # while the module was still executing.
        failed = running.replaced(state="failed", verdict=None,
                                  verdict_code=INCOMPLETE,
                                  counts={"rows": len(envelope.rows),
                                          "items": envelope.total_items(),
                                          "evidence": len(recorded),
                                          "evidence_failed": len(integrity_problems)})
        save_task(failed, directory)
        return RunOutcome(task=failed, envelope=failed_envelope,
                          exit_code=INCOMPLETE, run_id=run_id,
                          task_directory=directory)

    # ---- persist + decide -------------------------------------------------
    try:
        payload_json = json.dumps(envelope.to_dict(), indent=2,
                                  ensure_ascii=False) + "\n"
        write_text_files([(rd / RESULT_FILENAME, payload_json)])
    except ReportWriteError as exc:
        emit("TASK_FAILED", level="error",
             data={"reason": "REPORT_WRITE_FAILED", "detail": str(exc)})
        failed = running.replaced(state="failed", verdict=None, verdict_code=5)
        save_task(failed, directory)
        return RunOutcome(task=failed, envelope=envelope, exit_code=5,
                          run_id=run_id, task_directory=directory)

    emit("ADAPTER_FINISHED", data={"exit_code": envelope.exit_code,
                                   "timed_out": envelope.timed_out,
                                   "status": envelope.status.value})
    emit("VERDICT_DECIDED", data={"verdict": envelope.status.value})

    exit_code = verdict_to_exit(
        envelope.status.value, timed_out=envelope.timed_out,
        fail_on_incomplete=fail_on_incomplete,
    )
    counts = {
        "rows": len(envelope.rows),
        "items": envelope.total_items(),
        "evidence": len(envelope.evidence),
    }
    finished = running.replaced(
        state="succeeded", verdict=envelope.status.value, verdict_code=exit_code,
        counts=counts,
    )
    save_task(finished, directory)
    emit("TASK_SUCCEEDED", data={"verdict": envelope.status.value,
                                 "exit_code": exit_code, "counts": counts})
    return RunOutcome(task=finished, envelope=envelope, exit_code=exit_code,
                      run_id=run_id, task_directory=directory)


def show_task(task_id: str, *, root: Path = None,
              verify_evidence: bool = False) -> Dict[str, Any]:
    """Load a task, its envelope, and (optionally) the evidence check result."""
    root = Path(root) if root is not None else registry_mod.default_root()
    directory = find_task_directory(task_id, root)
    task = load_task(directory)
    envelope: Optional[Envelope] = None
    runs = directory / "runs"
    if runs.is_dir():
        for candidate in sorted(runs.iterdir(), reverse=True):
            result_file = candidate / RESULT_FILENAME
            if result_file.is_file():
                try:
                    envelope = Envelope.from_dict(
                        json.loads(result_file.read_text(encoding="utf-8")))
                except (ValueError, TypeError, OSError):
                    envelope = None
                break
    out: Dict[str, Any] = {"task": task.to_dict(), "directory": str(directory)}
    if envelope is not None:
        out["envelope"] = envelope.to_dict()
    if verify_evidence:
        store = EvidenceStore(directory)
        out["evidence_ok"] = store.verify_all()
        out["evidence_problems"] = store.verify_report()
    return out


def recent_tasks(*, root: Path = None, limit: int = 20) -> List[Task]:
    root = Path(root) if root is not None else registry_mod.default_root()
    base = root / "workspaces"
    if not base.is_dir():
        return []
    found: List[Task] = []
    for workspace in base.iterdir():
        found.extend(list_tasks(workspace, limit=limit))
    found.sort(key=lambda t: (t.created_at, t.task_id), reverse=True)
    return found[:limit]
