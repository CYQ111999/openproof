"""A timeout has to mean the work stopped, not that we stopped waiting.

``verify.builtin`` used to run inside the CLI process, where ``timeout_s`` was
decoration: nothing can interrupt a Python function that is already running
without threads (which cannot be killed) or signals (which Windows does not
have). It now runs in a child process, so the guarantee is the same one external
modules get: on timeout the child **and its descendants** are terminated.

These tests prove the claim the hard way -- by watching a grandchild try to keep
writing after the deadline -- instead of trusting the string in the envelope.
"""

import sys
import time

import pytest
from _runtime_helpers import process_alive

from openproof.runtime import adapter, builtin, runner

# Parent: spawns a grandchild that appends to a heartbeat file, then sleeps.
# If the process tree is not really killed, the heartbeat keeps growing.
HANGING_WORKER = """
import subprocess, sys, time
beat = sys.argv[1]
child = subprocess.Popen([sys.executable, "-c", "import sys, time\\n"
                          "p = sys.argv[1]\\n"
                          "for _ in range(600):\\n"
                          "    open(p, 'a').write('x')\\n"
                          "    time.sleep(0.05)\\n", beat])
open(beat + '.pid', 'w').write('%d %d' % (__import__('os').getpid(), child.pid))
time.sleep(120)
"""


@pytest.fixture
def home(tmp_path, monkeypatch):
    path = tmp_path / "home"
    path.mkdir()
    monkeypatch.setenv("OPENPROOF_HOME", str(path))
    monkeypatch.delenv("OPENPROOF_MODULES_DIR", raising=False)
    return path


def _beat_size(path):
    return path.stat().st_size if path.exists() else 0


def test_timeout_stops_the_worker_and_its_grandchild(tmp_path, monkeypatch):
    script = tmp_path / "worker.py"
    script.write_text(HANGING_WORKER, encoding="utf-8")
    beat = tmp_path / "beat.log"
    monkeypatch.setattr(
        builtin, "worker_argv",
        lambda manifest, capability, subject, run_dir: [sys.executable, str(script),
                                                        str(beat)],
    )

    rc, output, timed_out, killed, duration_ms = builtin.invoke_builtin(
        builtin.builtin_entries()[0].manifest, "scan",
        subject=tmp_path, run_dir=tmp_path, timeout_s=2,
    )

    assert timed_out is True
    assert killed is True
    assert rc == -1
    assert "timed out" in output
    assert duration_ms < 60_000

    # The heartbeat must have stopped: read it, wait, read it again.
    after_timeout = _beat_size(beat)
    time.sleep(1.5)
    assert _beat_size(beat) == after_timeout, \
        "the grandchild kept writing after the timeout: the tree was not killed"

    pids = [int(p) for p in (tmp_path / "beat.log.pid").read_text().split()]
    assert len(pids) == 2
    _assert_dead(pids)


def _assert_dead(pids, deadline_s=20.0):
    deadline = time.time() + deadline_s
    while time.time() < deadline:
        if not any(process_alive(pid) for pid in pids):
            return
        time.sleep(0.2)
    pytest.fail("process(es) still alive after timeout: %s"
                % [pid for pid in pids if process_alive(pid)])


def test_timeout_reaches_the_runner_as_exit_4(home, tmp_path, monkeypatch):
    """End to end: a hanging built-in capability becomes ERROR + exit 4."""
    project = tmp_path / "project"
    project.mkdir()
    (project / "app.py").write_text("print('hi')\n", encoding="utf-8")
    script = tmp_path / "worker.py"
    script.write_text("import time\ntime.sleep(120)\n", encoding="utf-8")
    monkeypatch.setattr(
        builtin, "worker_argv",
        lambda manifest, capability, subject, run_dir: [sys.executable, str(script)],
    )

    outcome = runner.run_capability(module_id="verify.builtin", capability="scan",
                                    subject=project, root=home, timeout_override=2)

    assert outcome.envelope.timed_out is True
    assert outcome.envelope.status.value == "ERROR"
    assert outcome.exit_code == 4
    # The run itself completed; it just could not conclude.
    assert outcome.task.state == "succeeded"
    assert outcome.task.verdict == "ERROR"


def test_capability_timeout_is_actually_passed_through(home, tmp_path, monkeypatch):
    """``timeout_s`` from the manifest must reach the executor, not be ignored."""
    seen = {}

    def fake_invoke(manifest, capability, *, subject, run_dir, timeout_s):
        seen["timeout_s"] = timeout_s
        seen["capability"] = capability
        return 0, '{"schema": "openproof-adapter/1"}', False, False, 1

    monkeypatch.setattr(builtin, "invoke_builtin", fake_invoke)
    manifest = builtin.builtin_entries()[0].manifest
    adapter.invoke(manifest.capabilities[0], manifest, inputs={}, outputs={},
                   run_dir=tmp_path, subject=tmp_path)

    assert seen["capability"] == "scan"
    assert seen["timeout_s"] == manifest.capabilities[0].timeout_s
    assert seen["timeout_s"] > 0


def test_builtin_worker_really_is_a_separate_process(tmp_path, monkeypatch):
    """The whole timeout guarantee rests on this: the module is not us."""
    import os

    pidfile = tmp_path / "worker.pid"
    script = tmp_path / "worker.py"
    script.write_text(
        "import os, sys\n"
        "open(sys.argv[1], 'w').write(str(os.getpid()))\n"
        "print('{}')\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(
        builtin, "worker_argv",
        lambda manifest, capability, subject, run_dir: [sys.executable, str(script),
                                                        str(pidfile)],
    )

    builtin.invoke_builtin(builtin.builtin_entries()[0].manifest, "scan",
                           subject=tmp_path, run_dir=tmp_path, timeout_s=30)

    worker_pid = int(pidfile.read_text())
    assert worker_pid != os.getpid(), "the module ran inside the caller's process"
    assert not process_alive(worker_pid), "the worker outlived the call"
