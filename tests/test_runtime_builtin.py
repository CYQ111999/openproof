"""The built-in scanner as a module: the platform's first real capability.

Two things are being pinned here:

* ``in_process_core`` is decided by code we ship, never by a file on disk --
  otherwise "drop a JSON in the modules folder" would be a way to run code
  inside our process;
* ``openproof run --module verify.builtin`` produces a genuine verdict through
  the same envelope/evidence/exit-code path as any external module.
"""

import json

import pytest
from _runtime_helpers import manifest_dict, write_module

from openproof.runtime import registry, runner
from openproof.runtime.builtin import builtin_entries, reserved_ids
from openproof.runtime.manifest import manifest_from_dict, validate_manifest


def test_builtin_manifest_is_valid():
    entries = builtin_entries()
    assert [e.id for e in entries] == ["verify.builtin"]
    assert entries[0].healthy, entries[0].problems


def test_builtin_declares_its_own_namespace():
    manifest = builtin_entries()[0].manifest
    assert manifest.checks_namespace == "ext." + manifest.id


def test_in_process_core_is_rejected_from_disk():
    raw = manifest_dict(kind="in_process_core",
                        capabilities=[{
                            "name": "scan", "transport": "in_process",
                            "timeout_s": 60, "entrypoint": "os:system",
                        }])
    problems = validate_manifest(manifest_from_dict(raw))
    assert any(p.startswith("E-12") for p in problems), problems


def test_validate_manifest_can_opt_in_for_shipped_code():
    raw = manifest_dict(kind="in_process_core",
                        capabilities=[{
                            "name": "scan", "transport": "in_process",
                            "timeout_s": 60, "entrypoint": "openproof.runtime.builtin:_scan",
                        }])
    problems = validate_manifest(manifest_from_dict(raw), allow_in_process=True)
    assert problems == []


def test_in_process_capability_needs_an_entrypoint():
    raw = manifest_dict(kind="in_process_core",
                        capabilities=[{"name": "scan", "transport": "in_process",
                                       "timeout_s": 60}])
    problems = validate_manifest(manifest_from_dict(raw), allow_in_process=True)
    assert any(p.startswith("E-08") and "entrypoint" in p for p in problems)


def test_in_process_capability_must_not_declare_a_command():
    raw = manifest_dict(kind="in_process_core",
                        capabilities=[{
                            "name": "scan", "transport": "in_process",
                            "timeout_s": 60, "entrypoint": "openproof.runtime.builtin:_scan",
                            "command": ["{runtime.executable}"],
                        }])
    problems = validate_manifest(manifest_from_dict(raw), allow_in_process=True)
    assert any("must not declare a command" in p for p in problems)


def test_out_of_process_module_cannot_use_the_in_process_transport():
    raw = manifest_dict(capabilities=[{
        "name": "scan", "transport": "in_process", "timeout_s": 60,
        "entrypoint": "os:system",
    }])
    problems = validate_manifest(manifest_from_dict(raw))
    assert any(p.startswith("E-08") for p in problems)


def test_reserved_ids_lists_the_builtins():
    assert reserved_ids() == ("verify.builtin",)


# --------------------------------------------------------------- running it

@pytest.fixture
def home(tmp_path, monkeypatch):
    path = tmp_path / "home"
    path.mkdir()
    monkeypatch.setenv("OPENPROOF_HOME", str(path))
    monkeypatch.delenv("OPENPROOF_MODULES_DIR", raising=False)
    return path


@pytest.fixture
def vulnerable_project(tmp_path):
    """A subject with one hardcoded secret: the scan must find it."""
    project = tmp_path / "project"
    project.mkdir()
    (project / "app.py").write_text(
        'API_KEY = "sk-live-abcdef0123456789abcdef"\nprint("hi")\n', encoding="utf-8")
    return project


def test_clean_project_scans_without_a_failing_verdict(home, tmp_path):
    project = tmp_path / "clean"
    project.mkdir()
    (project / "app.py").write_text("print('hello')\n", encoding="utf-8")
    outcome = runner.run_capability(module_id="verify.builtin", capability="scan",
                                    subject=project, root=home)
    assert outcome.task.state == "succeeded"
    assert outcome.exit_code in (0, 4), outcome.envelope.error


def test_secret_makes_the_scan_fail_with_exit_1(home, vulnerable_project):
    outcome = runner.run_capability(module_id="verify.builtin", capability="scan",
                                    subject=vulnerable_project, root=home)
    assert outcome.task.state == "succeeded"
    assert outcome.envelope.status.value == "FAIL"
    assert outcome.exit_code == 1
    rows = {r.key: r for r in outcome.envelope.rows}
    assert rows["ext.verify.builtin.secrets"].count >= 1


def test_rows_use_the_builtin_namespace(home, vulnerable_project):
    outcome = runner.run_capability(module_id="verify.builtin", capability="scan",
                                    subject=vulnerable_project, root=home)
    assert all(r.key.startswith("ext.verify.builtin.") for r in outcome.envelope.rows)
    assert "ext.verify.builtin.git_changes" in {r.key for r in outcome.envelope.rows}


def test_in_process_run_records_the_transport(home, vulnerable_project):
    outcome = runner.run_capability(module_id="verify.builtin", capability="scan",
                                    subject=vulnerable_project, root=home)
    assert outcome.envelope.transport == "in_process"
    result = json.loads((outcome.task_directory / "runs" / outcome.run_id /
                         "result.json").read_text(encoding="utf-8"))
    assert result["transport"] == "in_process"


def test_in_process_run_writes_no_adapter_log(home, vulnerable_project):
    outcome = runner.run_capability(module_id="verify.builtin", capability="scan",
                                    subject=vulnerable_project, root=home)
    run_dir = outcome.task_directory / "runs" / outcome.run_id
    assert not (run_dir / "adapter.log").exists()
    assert (run_dir / "result.json").is_file()


def test_missing_subject_becomes_an_error_not_a_crash(home, tmp_path):
    outcome = runner.run_capability(module_id="verify.builtin", capability="scan",
                                    subject=tmp_path / "absent", root=home)
    assert outcome.envelope.status.value == "ERROR"
    assert outcome.exit_code == 4


def test_unknown_capability_is_refused(home, tmp_path):
    outcome = runner.run_capability(module_id="verify.builtin", capability="nope",
                                    subject=tmp_path, root=home)
    assert outcome.exit_code == 4
    assert outcome.task.state == "failed"


def test_a_disk_copy_of_the_builtin_id_changes_nothing(home, tmp_path, vulnerable_project):
    mods = tmp_path / "mods"
    write_module(mods / "verify.builtin", id="verify.builtin",
                 checks_namespace="ext.verify.builtin")
    entry = registry.get("verify.builtin", extra_dirs=[mods], root=home)
    assert entry.healthy
    assert entry.manifest.kind == "in_process_core"
