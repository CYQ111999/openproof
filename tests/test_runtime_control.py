"""Real cancellation: process trees, races, and event integrity."""

from __future__ import annotations

import json
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from _runtime_helpers import write_module

from openproof.runtime import control, events as bus, registry, runner
from openproof.runtime.taskstore import create_task, save_task, task_dir, workspace_dir

WORKER = '''
import subprocess, sys
from pathlib import Path
here = Path(__file__).resolve().parent
child = subprocess.Popen([sys.executable, str(here / "child.py"), str(here)])
(here / "child.pid").write_text(str(child.pid), encoding="utf-8")
child.wait()
'''

CHILD = '''
import sys, time
from pathlib import Path
here = Path(sys.argv[1])
for i in range(600):
    if (here / "stop").exists():
        break
    (here / "heartbeat").write_text(str(i), encoding="utf-8")
    time.sleep(0.1)
'''


@pytest.fixture()
def home(tmp_path, monkeypatch):
    root = tmp_path / "home"
    root.mkdir()
    monkeypatch.setenv("OPENPROOF_HOME", str(root))
    monkeypatch.delenv("OPENPROOF_MODULES_DIR", raising=False)
    return root


def _mods(tmp_path, *, transport="subprocess"):
    directory = write_module(tmp_path / "mods" / "demo.cancel",
                             id="demo.cancel",
                             checks_namespace="ext.demo.cancel",
                             capabilities=[{
                                 "name": "scan", "transport": transport,
                                 "command": ["{runtime.executable}", "{module.dir}/worker.py"],
                                 "timeout_s": 60,
                             }])
    (directory / "worker.py").write_text(WORKER, encoding="utf-8")
    (directory / "child.py").write_text(CHILD, encoding="utf-8")
    return directory


def _wait_for(predicate, timeout=12.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.1)
    return False


def _count(path: Path) -> int:
    """Read a heartbeat counter without tripping over an in-place rewrite.

    The child rewrites the file with ``write_text`` (truncate then write), so
    a concurrent read can observe an empty or partial file. Retry briefly
    rather than reporting a transient read as a lost heartbeat.
    """
    deadline = time.time() + 1.0
    while True:
        try:
            return int(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            if time.time() >= deadline:
                return -1
            time.sleep(0.01)


def test_cancel_terminates_the_process_tree_and_records_a_terminal_state(home, tmp_path):
    mods = _mods(tmp_path)
    subject = tmp_path / "subject"
    subject.mkdir()
    result = {}

    def work():
        try:
            result["outcome"] = runner.run_capability(
                module_id="demo.cancel", capability="scan", subject=subject,
                root=home, extra_dirs=(mods.parent,))
        except Exception as exc:  # noqa: BLE001 - surface it in the assertion
            result["error"] = exc

    thread = threading.Thread(target=work, daemon=True)
    thread.start()
    task_id = None

    def find_task():
        nonlocal task_id
        for event in bus.query(home, event_type="task.created", limit=None):
            if event.get("module_id") == "demo.cancel":
                task_id = event["task_id"]
                return True
        return False

    assert _wait_for(find_task), "runner never recorded the task"
    assert _wait_for(lambda: (mods / "heartbeat").is_file()), "child never started"

    # An unrelated process with the same script must survive the cancellation.
    outsider_dir = tmp_path / "outsider"
    outsider_dir.mkdir()
    (outsider_dir / "child.py").write_text(CHILD, encoding="utf-8")
    outsider = subprocess.Popen([sys.executable, str(outsider_dir / "child.py"),
                                 str(outsider_dir)])
    try:
        assert _wait_for(lambda: _count(outsider_dir / "heartbeat") > 0)
        outsider_before = _count(outsider_dir / "heartbeat")

        assert control.request_cancel(home, task_id)["status"] == "requested"
        # Idempotent: a second request must not create a second state change.
        assert control.request_cancel(home, task_id)["status"] == "already_requested"
        thread.join(timeout=30)
        assert not thread.is_alive(), "cancelled runner did not return"
        assert "error" not in result, result.get("error")
        outcome = result["outcome"]
        assert outcome.task.state == "cancelled"
        assert outcome.task.verdict is None
        assert outcome.task.verdict_code == 4
        assert outcome.exit_code == 4

        # Compare *after* the kill completed: a tick or two between the request
        # and the kill is real execution, not survival.
        at_finish = _count(mods / "heartbeat")
        time.sleep(1.2)
        assert _count(mods / "heartbeat") == at_finish, "child process survived cancellation"
        assert _wait_for(
            lambda: _count(outsider_dir / "heartbeat") > outsider_before
        ), "unrelated process was killed"

        event_types = [e["event_type"] for e in bus.query(home, task_id=task_id, limit=None)]
        assert "task.cancel_requested" in event_types
        assert "task.cancelled" in event_types
        cancelled = next(e for e in bus.query(home, task_id=task_id, limit=None)
                         if e["event_type"] == "task.cancelled")
        assert cancelled["payload"]["killed_process_tree"] is True
        assert cancelled["payload"]["evidence_ok"] is True
        assert control.status(home, task_id)["state"] == "cancelled"
    finally:
        (outsider_dir / "stop").write_text("1", encoding="utf-8")
        try:
            outsider.wait(timeout=5)
        except subprocess.TimeoutExpired:
            outsider.kill()


def test_queued_task_can_be_cancelled_without_spawning_anything(home, tmp_path):
    subject = tmp_path / "subject"
    subject.mkdir()
    record = create_task(module_id="demo.cancel", capability="scan",
                         subject={"kind": "repo", "locator": str(subject)}, inputs={})
    directory = task_dir(workspace_dir(str(subject), home), record.task_id)
    save_task(record, directory)
    assert control.request_cancel(home, record.task_id)["status"] == "requested"
    confirmed = control.confirm_cancel(home, record.task_id, killed=False,
                                       transport="subprocess")
    assert confirmed["status"] == "cancelled"
    assert control.status(home, record.task_id)["state"] == "cancelled"


def test_cancel_after_completion_does_not_relabel_a_real_result(home, tmp_path):
    mods = _mods(tmp_path)
    subject = tmp_path / "subject"
    subject.mkdir()
    # A completed task is a real result; a late request must be refused and
    # no ``task.cancelled`` fact may appear.
    record = create_task(module_id="demo.cancel", capability="scan",
                         subject={"kind": "repo", "locator": str(subject)}, inputs={},
                         module_version="1")
    directory = task_dir(workspace_dir(str(subject), home), record.task_id)
    save_task(record.replaced(state="succeeded", verdict="PASS", verdict_code=0),
              directory)
    with pytest.raises(control.UnsupportedCancel):
        control.request_cancel(home, record.task_id)
    assert not [e for e in bus.query(home, limit=None)
                if e["event_type"] == "task.cancelled"]


def test_http_transport_refuses_a_running_cancellation(home, tmp_path, monkeypatch):
    mods = _mods(tmp_path, transport="http")
    subject = tmp_path / "subject"
    subject.mkdir()
    monkeypatch.setenv("OPENPROOF_MODULES_DIR", str(mods.parent))
    record = create_task(module_id="demo.cancel", capability="scan",
                         subject={"kind": "repo", "locator": str(subject)}, inputs={})
    directory = task_dir(workspace_dir(str(subject), home), record.task_id)
    save_task(record.replaced(state="running"), directory)
    with pytest.raises(control.UnsupportedCancel) as exc:
        control.request_cancel(home, record.task_id)
    assert "http calls cannot be interrupted" in str(exc.value)
