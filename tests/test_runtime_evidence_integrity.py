"""Evidence integrity must fail the task, not whisper a warning.

The rule under test: if a module points at evidence that cannot be verified, the
run did **not** produce a trustworthy result. It must end in ``failed`` with exit
4, log ``EVIDENCE_FAILED``, and still keep every artifact it *could* record.

The last four tests cover the post-completion case: verifying an archived task
must report the damage without rewriting history -- a task record is an audit
record, not a cache.
"""

import json

import pytest
from _runtime_helpers import build_script_module

from openproof.runtime import report as report_mod
from openproof.runtime import runner
from openproof.runtime.eventlog import read_all
from openproof.runtime.evidence import EvidenceStore
from openproof.runtime.taskstore import TASK_FILENAME

GOOD_EVIDENCE = (
    "run_dir.mkdir(parents=True, exist_ok=True)\n"
    "(run_dir / 'a.json').write_text('{\"n\": 1}')\n"
    "(run_dir / 'b.json').write_text('{\"n\": 2}')\n"
    "print(json.dumps(envelope(evidence=[{'path': 'a.json', 'type': 'json'},"
    " {'path': 'b.json', 'type': 'json'}])))"
)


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
    (path / "app.py").write_text("print('hi')\n", encoding="utf-8")
    return path


def run(home, mods, module_id="demo.evidence", subject=None, **kwargs):
    return runner.run_capability(module_id=module_id, capability="scan",
                                 subject=subject, root=home, extra_dirs=[mods],
                                 **kwargs)


# ---------------------------------------------------------------- run time

def test_missing_evidence_reference_fails_the_task(home, tmp_path, subject):
    mods = build_script_module(
        tmp_path / "mods", "demo.ghost",
        body="print(json.dumps(envelope(evidence=[{'path': 'never-written.json',"
             " 'type': 'json'}])))")
    outcome = run(home, mods, module_id="demo.ghost", subject=subject)

    assert outcome.exit_code == 4
    assert outcome.task.state == "failed"
    assert outcome.task.verdict is None
    assert outcome.task.verdict_code == 4
    assert "evidence integrity failure" in (outcome.envelope.error or "")


def test_missing_evidence_is_logged_as_an_error_event(home, tmp_path, subject):
    mods = build_script_module(
        tmp_path / "mods", "demo.ghost",
        body="print(json.dumps(envelope(evidence=[{'path': 'nope.json',"
             " 'type': 'json'}])))")
    outcome = run(home, mods, module_id="demo.ghost", subject=subject)
    events = read_all(outcome.task_directory / "events.jsonl")

    failed = [e for e in events if e["type"] == "EVIDENCE_FAILED"]
    assert len(failed) == 1
    assert failed[0]["level"] == "error"
    assert failed[0]["data"]["path"] == "nope.json"

    task_failed = [e for e in events if e["type"] == "TASK_FAILED"]
    assert task_failed and task_failed[-1]["data"]["reason"] == "EVIDENCE_INTEGRITY"
    # A failed task must not also claim success.
    assert not [e for e in events if e["type"] == "TASK_SUCCEEDED"]
    assert not [e for e in events if e["type"] == "VERDICT_DECIDED"]


def test_one_bad_evidence_does_not_drop_the_good_ones(home, tmp_path, subject):
    # 'b.json' is never written; 'a.json' is. The good one must still be stored.
    mods = build_script_module(
        tmp_path / "mods", "demo.mixed",
        body="run_dir.mkdir(parents=True, exist_ok=True)\n"
             "(run_dir / 'a.json').write_text('{\"n\": 1}')\n"
             "print(json.dumps(envelope(evidence=[{'path': 'a.json', 'type': 'json'},"
             " {'path': 'b.json', 'type': 'json'}])))")
    outcome = run(home, mods, module_id="demo.mixed", subject=subject)

    assert outcome.exit_code == 4
    assert outcome.task.state == "failed"
    assert outcome.task.counts["evidence"] == 1
    assert outcome.task.counts["evidence_failed"] == 1

    store = EvidenceStore(outcome.task_directory)
    recorded = store.all()
    assert len(recorded) == 1 and recorded[0].path.endswith("a.json")
    assert store.verify_all() == {recorded[0].evidence_id: True}

    events = read_all(outcome.task_directory / "events.jsonl")
    assert len([e for e in events if e["type"] == "EVIDENCE_CREATED"]) == 1
    assert len([e for e in events if e["type"] == "EVIDENCE_FAILED"]) == 1


def test_corrupt_store_write_fails_the_task_without_losing_the_good_evidence(
        home, tmp_path, subject, monkeypatch):
    """A store-level rejection is a task failure, not a warning.

    The store is per task directory, so a *pre-existing* corrupt object cannot be
    reached by a fresh run -- that scenario is a post-completion one and is
    covered further down. What this pins is the runner's reaction when the store
    refuses a write for any reason: the run fails, and the artifacts it already
    recorded stay recorded.
    """
    from openproof.runtime.evidence import EvidenceError, EvidenceStore

    real_put = EvidenceStore.put_file
    calls = {"n": 0}

    def flaky_put(self, rel_path, *, type_, redacted=True):
        calls["n"] += 1
        if calls["n"] == 2:
            raise EvidenceError(
                f"evidence object for {rel_path} is corrupt (stored bytes hash to "
                f"deadbeef, name claims otherwise)")
        return real_put(self, rel_path, type_=type_, redacted=redacted)

    monkeypatch.setattr(EvidenceStore, "put_file", flaky_put)

    mods = build_script_module(tmp_path / "mods", "demo.evidence", body=GOOD_EVIDENCE)
    outcome = run(home, mods, subject=subject)

    assert calls["n"] == 2
    assert outcome.exit_code == 4
    assert outcome.task.state == "failed"
    assert outcome.task.counts["evidence"] == 1
    assert outcome.task.counts["evidence_failed"] == 1
    assert "corrupt" in (outcome.envelope.error or "")
    # Only the recorded one survives into the envelope.
    assert len(outcome.envelope.evidence) == 1
    assert EvidenceStore(outcome.task_directory).verify_all().popitem()[1] is True


def test_task_record_and_exit_code_agree(home, tmp_path, subject):
    mods = build_script_module(
        tmp_path / "mods", "demo.ghost",
        body="print(json.dumps(envelope(evidence=[{'path': 'gone.json',"
             " 'type': 'json'}])))")
    outcome = run(home, mods, module_id="demo.ghost", subject=subject)
    saved = json.loads((outcome.task_directory / TASK_FILENAME).read_text(encoding="utf-8"))

    assert saved["state"] == "failed"
    assert saved["verdict"] is None
    assert saved["verdict_code"] == outcome.exit_code == 4
    assert saved["counts"]["evidence_failed"] == 1


def test_failed_result_json_keeps_the_rows_it_could_read(home, tmp_path, subject):
    body = ("run_dir.mkdir(parents=True, exist_ok=True)\n"
            "print(json.dumps(envelope(\n"
            "    status='FAIL',\n"
            "    rows=[{'key': 'ext.demo.ghost.x', 'title': 'X', 'status': 'FAIL',\n"
            "           'count': 1, 'items': [{'message': 'boom', 'severity': 'HIGH'}]}],\n"
            "    evidence=[{'path': 'gone.json', 'type': 'json'}])))")
    mods = build_script_module(tmp_path / "mods", "demo.ghost", body=body)
    outcome = run(home, mods, module_id="demo.ghost", subject=subject)

    assert outcome.task.state == "failed"
    assert outcome.envelope.status.value == "ERROR"
    assert len(outcome.envelope.rows) == 1
    assert outcome.envelope.rows[0].items[0].message == "boom"
    assert outcome.envelope.evidence == ()


# ------------------------------------------------------- after completion

def test_tampered_artifact_detected_after_completion(home, tmp_path, subject):
    mods = build_script_module(tmp_path / "mods", "demo.evidence", body=GOOD_EVIDENCE)
    outcome = run(home, mods, subject=subject)
    artifact = outcome.task_directory / outcome.envelope.evidence[0]["path"]
    artifact.write_bytes(b"rewritten")

    data = runner.show_task(outcome.task.task_id, root=home, verify_evidence=True)
    bad = [eid for eid, ok in data["evidence_ok"].items() if not ok]
    assert bad == [outcome.envelope.evidence[0]["evidence_id"]]
    assert "artifact content changed" in data["evidence_problems"][bad[0]]


def test_tampered_object_detected_after_completion(home, tmp_path, subject):
    mods = build_script_module(tmp_path / "mods", "demo.evidence", body=GOOD_EVIDENCE)
    outcome = run(home, mods, subject=subject)
    eid = outcome.envelope.evidence[0]["evidence_id"]
    obj = outcome.task_directory / "evidence" / "objects" / f"{eid}.bin"
    obj.write_bytes(b"swapped")

    data = runner.show_task(outcome.task.task_id, root=home, verify_evidence=True)
    assert data["evidence_ok"][eid] is False
    assert "stored object missing or tampered" in data["evidence_problems"][eid]


def test_deleted_object_detected_after_completion(home, tmp_path, subject):
    mods = build_script_module(tmp_path / "mods", "demo.evidence", body=GOOD_EVIDENCE)
    outcome = run(home, mods, subject=subject)
    eid = outcome.envelope.evidence[0]["evidence_id"]
    (outcome.task_directory / "evidence" / "objects" / f"{eid}.bin").unlink()

    data = runner.show_task(outcome.task.task_id, root=home, verify_evidence=True)
    assert data["evidence_ok"][eid] is False


def test_reverification_never_rewrites_the_task_record(home, tmp_path, subject):
    mods = build_script_module(tmp_path / "mods", "demo.evidence", body=GOOD_EVIDENCE)
    outcome = run(home, mods, subject=subject)
    task_file = outcome.task_directory / TASK_FILENAME
    before = task_file.read_bytes()

    artifact = outcome.task_directory / outcome.envelope.evidence[0]["path"]
    artifact.write_bytes(b"changed after the fact")
    runner.show_task(outcome.task.task_id, root=home, verify_evidence=True)

    assert task_file.read_bytes() == before, "verification must not mutate history"


def test_report_marks_damaged_evidence_as_unverified(home, tmp_path, subject):
    mods = build_script_module(tmp_path / "mods", "demo.evidence", body=GOOD_EVIDENCE)
    outcome = run(home, mods, subject=subject)
    artifact = outcome.task_directory / outcome.envelope.evidence[0]["path"]
    artifact.write_bytes(b"changed")

    model = report_mod.build_model(outcome.task.task_id, root=home)
    assert model.integrity_state == "broken"
    assert any(e["verified"] is False for e in model.evidence)
    assert "UNVERIFIED" in report_mod.render_markdown(model)
    assert "unverified" in report_mod.render_html(model)
