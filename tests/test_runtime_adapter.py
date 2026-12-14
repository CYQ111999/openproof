"""Adapter process handling: environment hygiene and the process tree.

Two things here are load-bearing:

* the child does **not** inherit our whole environment (an API key in the parent
  must not reach an untrusted module), and
* a timeout kills the **whole tree**, because a test runner that spawns workers
  leaves grandchildren writing into the workspace after we declared the run over.
"""

import os
import subprocess
import sys
import time

import pytest
from _runtime_helpers import REPO_ROOT, capability as cap_dict, manifest_dict, process_alive

from openproof.runtime.adapter import (
    AdapterError,
    ENV_ALLOWLIST,
    build_env,
    build_invocation,
    invoke_subprocess,
    substitute,
)
from openproof.runtime.manifest import manifest_from_dict


def a_manifest(**overrides):
    return manifest_from_dict(manifest_dict(**overrides),
                              source_path=REPO_ROOT / "demo" / "openproof.module.json")


# ------------------------------------------------------------------ substitute

def test_substitute_replaces_known_placeholders():
    assert substitute("{run_dir}/x", {"run_dir": "/tmp/r"}) == "/tmp/r/x"


def test_substitute_raises_on_unknown_placeholder():
    with pytest.raises(AdapterError):
        substitute("{nope}", {"run_dir": "/tmp/r"})


def test_build_invocation_resolves_the_command(tmp_path):
    manifest = a_manifest()
    cap = manifest.capabilities[0]
    inv = build_invocation(cap, manifest, inputs={}, outputs={}, run_dir=tmp_path,
                           subject=tmp_path)
    assert inv.argv[0] == sys.executable
    assert inv.argv[1].endswith("adapter.py")
    assert str(inv.cwd) == str(tmp_path)


def test_build_invocation_requires_runtime_executable_when_used(tmp_path):
    manifest = a_manifest(runtime={})
    cap = manifest.capabilities[0]
    with pytest.raises(AdapterError):
        build_invocation(cap, manifest, inputs={}, outputs={}, run_dir=tmp_path)


# --------------------------------------------------------------------- env

def test_child_env_does_not_inherit_the_parent_wholesale(monkeypatch, tmp_path):
    monkeypatch.setenv("OPENPROOF_TEST_SECRET", "sk-should-not-leak")
    env = build_env()
    assert "OPENPROOF_TEST_SECRET" not in env


def test_child_env_keeps_the_allowlisted_essentials(monkeypatch):
    monkeypatch.setenv("PATH", "/usr/bin:/bin")
    env = build_env()
    assert env.get("PATH") == "/usr/bin:/bin"
    assert set(env) <= set(ENV_ALLOWLIST)


def test_child_env_is_forced_to_utf8():
    env = build_env()
    assert env.get("PYTHONIOENCODING") == "utf-8"
    assert env.get("NO_COLOR") == "1"


# ------------------------------------------------------- process tree on timeout

PARENT = """
import os, subprocess, sys, time
child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
with open(sys.argv[1], "w", encoding="utf-8") as fh:
    fh.write("%d %d" % (os.getpid(), child.pid))
time.sleep(120)
"""


def test_timeout_kills_grandchildren(tmp_path):
    script = tmp_path / "parent.py"
    script.write_text(PARENT, encoding="utf-8")
    pidfile = tmp_path / "pids.txt"

    started = time.time()
    rc, output, timed_out, killed = _run_with_timeout(script, pidfile)
    elapsed = time.time() - started

    assert timed_out is True
    assert killed is True
    assert rc == -1
    assert "timed out" in output
    assert elapsed < 30, "the call should return promptly after the timeout"

    pids = [int(p) for p in pidfile.read_text(encoding="utf-8").split()]
    assert len(pids) == 2
    _wait_until_dead(pids)


def _run_with_timeout(script, pidfile):
    from openproof.utils import run_command_tree

    return run_command_tree([sys.executable, str(script), str(pidfile)],
                            cwd=str(script.parent), timeout=2, kill_grace_s=2.0)


def _wait_until_dead(pids, deadline_s=20.0):
    deadline = time.time() + deadline_s
    while time.time() < deadline:
        if not any(process_alive(pid) for pid in pids):
            return
        time.sleep(0.2)
    still = [pid for pid in pids if process_alive(pid)]
    pytest.fail("process(es) still alive after timeout: %s" % still)


def test_subprocess_result_captures_output_and_exit_code(tmp_path):
    script = tmp_path / "ok.py"
    script.write_text("print('hello')\nraise SystemExit(0)\n", encoding="utf-8")
    manifest = a_manifest(capabilities=[cap_dict(
        command=["{runtime.executable}", str(script)], timeout_s=30)])
    result = invoke_subprocess(build_invocation(
        manifest.capabilities[0], manifest, inputs={}, outputs={}, run_dir=tmp_path))
    assert result.exit_code == 0
    assert "hello" in result.stdout
    assert result.timed_out is False
    assert result.transport == "subprocess"


def test_missing_executable_is_reported_not_raised(tmp_path):
    manifest = a_manifest(capabilities=[cap_dict(
        command=["definitely-not-a-real-binary-xyz"], timeout_s=5)])
    result = invoke_subprocess(build_invocation(
        manifest.capabilities[0], manifest, inputs={}, outputs={}, run_dir=tmp_path))
    assert result.exit_code == -1
    assert "not found" in result.stdout.lower()
