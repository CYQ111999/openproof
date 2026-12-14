"""Content-addressed evidence: the digest must not be able to lie.

Two files back one evidence record: the content-addressed copy under
``evidence/objects/`` (authoritative) and the artifact the module wrote under
``runs/<run_id>/`` (what the report links to). Tampering with *either* must be
detected, and a mismatch must surface as INCOMPLETE (exit 4), never as a warning.
"""

import hashlib

import pytest

from openproof.runtime.evidence import (
    EvidenceError,
    EvidenceStore,
    evidence_id_for,
)


def make_store(tmp_path):
    store = EvidenceStore(tmp_path)
    (tmp_path / "runs" / "r1").mkdir(parents=True)
    return store


def put(store, tmp_path, data=b"abc", rel="runs/r1/out.json"):
    (tmp_path / rel).write_bytes(data)
    return store.put_file(rel, type_="json")


def test_id_is_the_prefix_plus_the_digest(tmp_path):
    store = make_store(tmp_path)
    record = put(store, tmp_path)
    assert record.evidence_id == "ev1-" + hashlib.sha256(b"abc").hexdigest()[:16]
    assert record.evidence_id == evidence_id_for(b"abc")
    assert store.object_path(record.evidence_id).is_file()


def test_same_content_is_stored_once(tmp_path):
    store = make_store(tmp_path)
    first = put(store, tmp_path, b"abc", "runs/r1/a.json")
    second = put(store, tmp_path, b"abc", "runs/r1/b.json")
    assert first.evidence_id == second.evidence_id
    assert len(store.all()) == 1
    assert len(list(store.objects_dir.iterdir())) == 1


def test_clean_store_verifies(tmp_path):
    store = make_store(tmp_path)
    record = put(store, tmp_path)
    assert store.verify_all() == {record.evidence_id: True}
    assert store.verify_report() == {}


def test_tampered_object_is_detected(tmp_path):
    store = make_store(tmp_path)
    record = put(store, tmp_path)
    obj = store.object_path(record.evidence_id)
    obj.write_bytes(obj.read_bytes() + b"X")
    assert store.verify_all() == {record.evidence_id: False}
    assert "stored object missing or tampered" in store.verify_report()[record.evidence_id]


def test_tampered_artifact_is_detected(tmp_path):
    store = make_store(tmp_path)
    record = put(store, tmp_path)
    (tmp_path / "runs" / "r1" / "out.json").write_bytes(b"changed")
    assert store.verify_all() == {record.evidence_id: False}
    assert "artifact content changed" in store.verify_report()[record.evidence_id]


def test_deleted_artifact_is_detected(tmp_path):
    store = make_store(tmp_path)
    record = put(store, tmp_path)
    (tmp_path / "runs" / "r1" / "out.json").unlink()
    assert store.verify_all() == {record.evidence_id: False}
    assert "artifact missing" in store.verify_report()[record.evidence_id]


def test_missing_object_is_detected(tmp_path):
    store = make_store(tmp_path)
    record = put(store, tmp_path)
    store.object_path(record.evidence_id).unlink()
    assert store.verify_object(record.evidence_id) is False


def test_putting_the_same_content_restores_a_lost_object(tmp_path):
    store = make_store(tmp_path)
    record = put(store, tmp_path)
    store.object_path(record.evidence_id).unlink()
    again = put(store, tmp_path)
    assert again.evidence_id == record.evidence_id
    assert store.verify_object(record.evidence_id) is True


def test_corrupt_object_is_never_silently_overwritten(tmp_path):
    store = make_store(tmp_path)
    record = put(store, tmp_path)
    # Simulate something outside this process writing to the store.
    obj = store.object_path(record.evidence_id)
    obj.write_bytes(b"malicious")
    with pytest.raises(EvidenceError):
        put(store, tmp_path)
    assert obj.read_bytes() == b"malicious"


def test_put_file_rejects_a_missing_artifact(tmp_path):
    store = make_store(tmp_path)
    with pytest.raises(EvidenceError):
        store.put_file("runs/r1/nope.json", type_="json")


def test_unknown_evidence_id_verifies_false(tmp_path):
    store = make_store(tmp_path)
    assert store.recompute("ev1-doesnotexist") is False
    assert store.get("ev1-doesnotexist") is None


def test_unreadable_index_raises_instead_of_looking_empty(tmp_path):
    store = make_store(tmp_path)
    store.index_path.parent.mkdir(parents=True, exist_ok=True)
    store.index_path.write_text("{oops", encoding="utf-8")
    with pytest.raises(EvidenceError):
        store.all()


def test_index_records_the_artifact_relative_path(tmp_path):
    store = make_store(tmp_path)
    record = put(store, tmp_path)
    assert record.path == "runs/r1/out.json"
    assert store.artifact_path(record.evidence_id) == tmp_path / "runs/r1/out.json"
