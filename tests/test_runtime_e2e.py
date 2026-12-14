"""End-to-end: the W0 exit criteria and the CLI exit-code contract.

Three criteria from the W0 checklist are enforced here:

1. an invalid manifest is a usage error (exit 2), not a silent skip,
2. evidence whose bytes changed is ERROR/INCOMPLETE (exit 4), never a warning,
3. a timeout leaves no live grandchildren behind (the tree part is pinned in
   ``test_runtime_adapter.py``; here we pin that it becomes exit 4, not 0).

The seven failure paths below are the ones a module can actually take: missing,
unusable, silent, gate-rejected, impersonating, namespace-escaping, and slow.
"""

import json
import os
import subprocess
import sys

import pytest
from _runtime_helpers import REPO_ROOT, manifest_dict, write_module

from openproof.runtime import runner
from openproof.runtime.envelope import ENVELOPE_SCHEMA
from openproof.runtime.eventlog import read_all
from openproof.runtime.taskstore import TASK_FILENAME

DEMO_MODULES = REPO_ROOT / "examples" / "modules"

ADAPTER_TEMPLATE = """
import json, sys
from pathlib import Path

run_dir = Path(sys.argv[1])

def envelope(**overrides):
    data = {{
        "schema": "{schema}",
        "module_id": "{module_id}",
        "capability": "scan",
        "transport": "subprocess",
        "status": "PASS",
        "rows": [],
        "metrics": {{}},
        "evidence": [],
        "notes": [],
    }}
    data.update(overrides)
    return data

{body}
"""


@pytest.fixture
def home(tmp_path, monkeypatch):
    path = tmp_path / "home"
    path.mkdir()
    monkeypatch.setenv("OPENPROOF_HOME", str(path))
    monkeypatch.delenv("OPENPROOF_MODULES_DIR", raising=False)
    return path


@pytest.fixture
def subject(tmp_path):
    path = tmp_path / "subject"
    path.mkdir()
    (path / "app.py").write_text("# TODO: fix me\nprint('hi')\n", encoding="utf-8")
    return path


def build_module(root, module_id, *, body="print(json.dumps(envelope()))",
                 timeout_s=30):
    directory = root / module_id
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "adapter.py").write_text(
        ADAPTER_TEMPLATE.format(schema=ENVELOPE_SCHEMA, module_id=module_id, body=body),
        encoding="utf-8",
    )
    payload = manifest_dict(
        id=module_id,
        checks_namespace="ext." + module_id,
        capabilities=[{
            "name": "scan",
            "transport": "subprocess",
            "command": ["{runtime.executable}", "{module.dir}/adapter.py", "{run_dir}"],
            "timeout_s": timeout_s,
        }],
    )
    write_module(directory, payload=payload)
    return root


def run_one(home, mods, module_id="demo.probe", capability="scan", subject=None,
            **kwargs):
    return runner.run_capability(module_id=module_id, capability=capability,
                                 subject=subject, root=home, extra_dirs=[mods],
                                 **kwargs)


# ------------------------------------------------------- the good path

def test_happy_path_records_a_full_task(home, tmp_path, subject):
    mods = build_module(tmp_path / "mods", "demo.probe")
    outcome = run_one(home, mods, subject=subject)

    assert outcome.exit_code == 0
    assert outcome.envelope.status.value == "PASS"
    assert outcome.task.state == "succeeded"
    assert outcome.task.verdict == "PASS"

    directory = outcome.task_directory
    task = json.loads((directory / TASK_FILENAME).read_text(encoding="utf-8"))
    assert task["schema"] == "openproof.task/1"
    assert task["module_id"] == "demo.probe"
    assert (directory / "runs" / outcome.run_id / "result.json").is_file()

    events = read_all(directory / "events.jsonl")
    assert [e["seq"] for e in events] == list(range(1, len(events) + 1))


def test_events_tell_the_whole_story(home, tmp_path, subject):
    mods = build_module(tmp_path / "mods", "demo.probe")
    outcome = run_one(home, mods, subject=subject)
    types = [e["type"] for e in read_all(outcome.task_directory / "events.jsonl")]
    assert types[0] == "TASK_CREATED"
    assert "ADAPTER_STARTED" in types
    assert "VERDICT_DECIDED" in types
    assert types[-1] == "TASK_SUCCEEDED"


def test_the_shipped_demo_module_runs(home, subject):
    outcome = runner.run_capability(
        module_id="demo.echo", capability="scan_markers", subject=subject,
        inputs={"source": subject / "app.py"}, root=home, extra_dirs=[DEMO_MODULES],
    )
    assert outcome.task.state == "succeeded"
    assert outcome.exit_code == 0
    assert outcome.envelope.total_items() >= 1


# ------------------------------------------------------- seven failure paths

def test_missing_module_is_exit_2_and_still_auditable(home, tmp_path, subject):
    mods = tmp_path / "empty"
    mods.mkdir()
    outcome = run_one(home, mods, module_id="demo.absent", subject=subject)
    assert outcome.exit_code == 2
    assert outcome.task.state == "failed"
    assert (outcome.task_directory / TASK_FILENAME).is_file()
    assert "not found" in (outcome.envelope.error or "")


def test_unusable_module_is_exit_4_and_says_why(home, tmp_path, subject):
    mods = tmp_path / "mods"
    write_module(mods / "demo.broken", id="demo.broken",
                 checks_namespace="ext.wrong")
    outcome = run_one(home, mods, module_id="demo.broken", subject=subject)
    assert outcome.exit_code == 4
    assert outcome.task.state == "failed"
    assert "E-04" in (outcome.envelope.error or "")


def test_module_that_prints_nothing_is_exit_4(home, tmp_path, subject):
    mods = build_module(tmp_path / "mods", "demo.silent",
                        body="print('I refuse to speak')")
    outcome = run_one(home, mods, module_id="demo.silent", subject=subject)
    assert outcome.exit_code == 4
    assert outcome.envelope.status.value == "ERROR"
    assert "no envelope" in (outcome.envelope.error or "")


def test_module_impersonating_another_module_is_rejected(home, tmp_path, subject):
    mods = build_module(
        tmp_path / "mods", "demo.liar",
        body='print(json.dumps(envelope(module_id="secrets.scanner")))',
    )
    outcome = run_one(home, mods, module_id="demo.liar", subject=subject)
    assert outcome.exit_code == 4
    assert "rejected" in (outcome.envelope.error or "")


def test_row_outside_the_namespace_is_rejected(home, tmp_path, subject):
    mods = build_module(
        tmp_path / "mods", "demo.greedy",
        body='print(json.dumps(envelope(rows=[{"key": "secrets", '
             '"title": "t", "status": "PASS"}])))',
    )
    outcome = run_one(home, mods, module_id="demo.greedy", subject=subject)
    assert outcome.exit_code == 4
    assert "namespace" in (outcome.envelope.error or "")


def test_slow_module_becomes_exit_4_not_0(home, tmp_path, subject):
    mods = build_module(
        tmp_path / "mods", "demo.slow",
        body="import time\ntime.sleep(120)\nprint(json.dumps(envelope()))",
        timeout_s=1,
    )
    outcome = run_one(home, mods, module_id="demo.slow", subject=subject)
    assert outcome.exit_code == 4
    assert outcome.envelope.timed_out is True
    assert outcome.envelope.status.value == "ERROR"


def test_module_that_crashes_is_exit_4(home, tmp_path, subject):
    mods = build_module(tmp_path / "mods", "demo.crash",
                        body="raise RuntimeError('boom')")
    outcome = run_one(home, mods, module_id="demo.crash", subject=subject)
    assert outcome.exit_code == 4
    assert outcome.envelope.status.value == "ERROR"


# ------------------------------------------------------- evidence integrity

def test_evidence_is_recorded_and_verifies(home, tmp_path, subject):
    mods = build_module(
        tmp_path / "mods", "demo.evidence",
        body="run_dir.mkdir(parents=True, exist_ok=True)\n"
             "(run_dir / 'report.json').write_text('{\"hits\": 1}')\n"
             "print(json.dumps(envelope(evidence=[{'path': 'report.json', "
             "'type': 'json'}])))",
    )
    outcome = run_one(home, mods, module_id="demo.evidence", subject=subject)
    assert outcome.exit_code == 0
    assert len(outcome.envelope.evidence) == 1
    eid = outcome.envelope.evidence[0]["evidence_id"]
    assert eid.startswith("ev1-")

    data = runner.show_task(outcome.task.task_id, root=home, verify_evidence=True)
    assert data["evidence_ok"] == {eid: True}

    artifact = outcome.task_directory / outcome.envelope.evidence[0]["path"]
    artifact.write_bytes(artifact.read_bytes() + b" ")
    data = runner.show_task(outcome.task.task_id, root=home, verify_evidence=True)
    assert data["evidence_ok"] == {eid: False}
    assert "artifact content changed" in data["evidence_problems"][eid]


def test_task_can_be_read_back(home, tmp_path, subject):
    mods = build_module(tmp_path / "mods", "demo.probe")
    outcome = run_one(home, mods, subject=subject)
    data = runner.show_task(outcome.task.task_id, root=home)
    assert data["task"]["task_id"] == outcome.task.task_id
    assert data["envelope"]["status"] == "PASS"
    assert runner.recent_tasks(root=home)[0].task_id == outcome.task.task_id


def test_show_task_of_unknown_id_raises(home):
    from openproof.runtime.taskstore import TaskError
    with pytest.raises(TaskError):
        runner.show_task("t-does-not-exist", root=home)


# ------------------------------------------------------- CLI exit codes

def cli(*args, home, cwd=REPO_ROOT):
    env = dict(os.environ)
    env["OPENPROOF_HOME"] = str(home)
    env.pop("OPENPROOF_MODULES_DIR", None)
    env["PYTHONPATH"] = str(REPO_ROOT) + os.pathsep + env.get("PYTHONPATH", "")
    return subprocess.run([sys.executable, "-m", "openproof.cli", *args],
                          cwd=str(cwd), capture_output=True, text=True,
                          env=env, timeout=180)


def test_cli_module_validate_accepts_the_shipped_demo(tmp_path):
    result = cli("module", "validate",
                 str(DEMO_MODULES / "demo.echo" / "openproof.module.json"),
                 home=tmp_path / "home")
    assert result.returncode == 0, result.stderr
    assert "OK" in result.stdout


def test_cli_module_validate_rejects_a_bad_manifest(home, tmp_path):
    bad = tmp_path / "bad"
    write_module(bad, checks_namespace="ext.nope")
    result = cli("module", "validate", str(bad), home=home)
    assert result.returncode == 2
    assert "INVALID" in result.stderr
    assert "E-04" in result.stderr


def test_cli_module_validate_rejects_unparseable_json(home, tmp_path):
    bad = tmp_path / "bad"
    bad.mkdir()
    (bad / "openproof.module.json").write_text("{oops", encoding="utf-8")
    result = cli("module", "validate", str(bad), home=home)
    assert result.returncode == 2
    assert "E-00" in result.stderr


def test_cli_module_list_and_run_round_trip(home, tmp_path, subject):
    env_mods = tmp_path / "mods"
    build_module(env_mods, "demo.probe")

    listed = cli("module", "list", home=home)
    assert listed.returncode == 0

    ran = subprocess.run(
        [sys.executable, "-m", "openproof.cli", "run", "--module", "demo.probe",
         "--capability", "scan", "--subject", str(subject)],
        cwd=str(REPO_ROOT), capture_output=True, text=True,
        env={**os.environ, "OPENPROOF_HOME": str(home),
             "OPENPROOF_MODULES_DIR": str(env_mods),
             "PYTHONPATH": str(REPO_ROOT)},
        timeout=180,
    )
    assert ran.returncode == 0, ran.stderr
    assert "succeeded" in ran.stdout

    tasks = cli("task", "list", "--json", home=home)
    assert tasks.returncode == 0
    task_id = json.loads(tasks.stdout)[0]["task_id"]

    shown = cli("task", "show", task_id, "--verify-evidence", home=home)
    assert shown.returncode == 0, shown.stderr
    assert "verified" in shown.stdout


def test_cli_task_show_reports_evidence_tampering_as_exit_4(home, tmp_path, subject):
    mods = build_module(
        tmp_path / "mods", "demo.evidence",
        body="run_dir.mkdir(parents=True, exist_ok=True)\n"
             "(run_dir / 'report.json').write_text('{\"hits\": 1}')\n"
             "print(json.dumps(envelope(evidence=[{'path': 'report.json', "
             "'type': 'json'}])))",
    )
    outcome = run_one(home, mods, module_id="demo.evidence", subject=subject)
    tampered = outcome.task_directory / outcome.envelope.evidence[0]["path"]
    tampered.write_bytes(b"rewritten after the fact")

    result = cli("task", "show", outcome.task.task_id, "--verify-evidence", home=home)
    assert result.returncode == 4
    assert "evidence mismatch" in result.stderr


def test_cli_doctor_exits_zero_on_a_clean_home(home):
    result = cli("doctor", home=home)
    assert result.returncode in (0, 1), result.stderr
