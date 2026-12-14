"""Unified event bus: persistence, ordering, replay, dedupe and redaction."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from openproof.models import utc_now_iso
from openproof.runtime import events as bus
from openproof.runtime import workflow as wf
from openproof.runtime.taskstore import (
    create_task,
    events_path,
    save_task,
    task_dir,
    workspace_dir,
)


@pytest.fixture
def home(tmp_path):
    root = tmp_path / "home"
    root.mkdir()
    return root


@pytest.fixture
def task(home):
    subject = tmp_path_subject = home.parent / "subject"
    subject.mkdir(exist_ok=True)
    record = create_task(module_id="verify.builtin", capability="scan",
                         subject={"kind": "repo", "locator": str(subject)}, inputs={})
    directory = task_dir(workspace_dir(str(subject), home), record.task_id)
    save_task(record, directory)
    return record, directory


def _lines(path: Path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def test_publish_persists_one_event_in_both_projections(home, task):
    record, directory = task
    event = bus.publish(home, "task.started", task_id=record.task_id,
                        module_id="verify.builtin", capability="scan",
                        payload={"note": "hello"})
    assert event["schema_version"] == "openproof.event/1"
    assert event["event_type"] == "task.started"
    assert event["sequence"] >= 1
    assert event["event_id"].startswith("evn-")

    stream = _lines(bus.stream_path(home))
    projection = _lines(events_path(directory))
    assert len(stream) == len(projection) == 1
    assert stream[0]["event_id"] == projection[0]["event_id"] == event["event_id"]
    assert stream[0]["sequence"] == projection[0]["sequence"] == event["sequence"]
    assert stream[0]["data"] == stream[0]["payload"] == {"note": "hello"}


def test_legacy_uppercase_events_keep_their_name(home, task):
    record, _ = task
    event = bus.publish(home, "ADAPTER_STARTED", task_id=record.task_id,
                        payload={"transport": "subprocess"})
    assert event["event_type"] == "task.progress"
    assert event["type"] == "ADAPTER_STARTED"


def test_sequences_are_strictly_increasing_across_tasks(home, task):
    record, _ = task
    second = create_task(module_id="verify.builtin", capability="scan",
                         subject=record.subject, inputs={})
    save_task(second, task_dir(workspace_dir(record.subject["locator"], home),
                               second.task_id))
    events = [bus.publish(home, "task.progress", task_id=tid, payload={"i": i})
              for i, tid in enumerate((record.task_id, second.task_id, record.task_id))]
    assert [e["sequence"] for e in events] == sorted(e["sequence"] for e in events)
    assert len({e["sequence"] for e in events}) == 3


def test_query_filters_by_task_workflow_and_after(home, task):
    record, _ = task
    other = create_task(module_id="verify.builtin", capability="scan",
                        subject=record.subject, inputs={})
    save_task(other, task_dir(workspace_dir(record.subject["locator"], home),
                              other.task_id))
    first = bus.publish(home, "task.created", task_id=record.task_id,
                        workflow_id="wf-1", payload={"n": 1})
    bus.publish(home, "task.started", task_id=other.task_id, payload={"n": 2})
    last = bus.publish(home, "task.completed", task_id=record.task_id,
                       workflow_id="wf-1", payload={"n": 3})

    assert [e["event_id"] for e in bus.query(home, task_id=record.task_id)] == [
        first["event_id"], last["event_id"]]
    assert [e["event_id"] for e in bus.query(home, workflow_id="wf-1")] == [
        first["event_id"], last["event_id"]]
    after_ids = [e["event_id"] for e in bus.query(home, after=first["sequence"])]
    assert first["event_id"] not in after_ids
    assert last["event_id"] in after_ids
    assert bus.replay(home, after=last["sequence"]) == []


def test_dedupe_key_returns_the_first_event_only(home, task):
    record, _ = task
    kwargs = dict(task_id=record.task_id, payload={"state": "running"},
                  dedupe_key=f"task.started:{record.task_id}")
    first = bus.publish(home, "task.started", **kwargs)
    second = bus.publish(home, "task.started", **kwargs)
    assert second["event_id"] == first["event_id"]
    assert len(_lines(bus.stream_path(home))) == 1


def test_payload_is_redacted_before_it_reaches_disk(home, task):
    record, directory = task
    event = bus.publish(home, "task.progress", task_id=record.task_id, payload={
        "command": f"python {home.parent / 'secret.py'} --api_key sk-live-abcdefghijklmno",
        "header": "Authorization: Bearer abcdefghijklmnopqrstuvwxyz",
        "nested": [{"password": "hunter2"}],
    })
    blob = json.dumps(event, ensure_ascii=False)
    assert "sk-live-" not in blob
    assert "hunter2" not in blob
    assert "abcdefghijklmnopqrstuvwxyz" not in blob
    assert str(home.parent / "secret.py") not in blob
    assert bus.REDACTED in blob
    assert bus.REDACTED in events_path(directory).read_text(encoding="utf-8")


def test_invalid_events_are_refused(home, task):
    record, _ = task
    with pytest.raises(bus.EventBusError):
        bus.publish(home, "made.up.event", task_id=record.task_id)
    with pytest.raises(bus.EventBusError):
        bus.publish(home, "task.progress")
    with pytest.raises(bus.EventBusError):
        bus.publish(home, "task.progress", task_id=record.task_id,
                    payload={"big": "x" * (bus.MAX_PAYLOAD_BYTES + 1)})
    assert not bus.stream_path(home).exists()


def test_task_projection_can_be_rebuilt_from_the_canonical_stream(home, task):
    record, directory = task
    bus.publish(home, "task.created", task_id=record.task_id, payload={"n": 1})
    bus.publish(home, "task.completed", task_id=record.task_id, payload={"n": 2})
    events_path(directory).unlink()
    assert bus.rebuild_task_projection(home, record.task_id) == 2
    assert len(_lines(events_path(directory))) == 2
    # Rebuilding twice never duplicates existing entries.
    assert bus.rebuild_task_projection(home, record.task_id) == 0


def test_real_workflow_run_emits_linked_events(home, tmp_path):
    """The bus is wired into runner + workflow, not just exercised in isolation."""
    subject = tmp_path / "subject"
    subject.mkdir()
    (subject / "app.py").write_text("print('ok')\n", encoding="utf-8")
    spec = wf.parse_spec({
        "name": "events chain",
        "subject": str(subject),
        "nodes": [
            {"id": "n1", "module_id": "verify.builtin", "capability": "scan"},
            {"id": "n2", "module_id": "verify.builtin", "capability": "summarize",
             "inputs": {"upstream": {"node": "n1", "output": "result.json"}}},
        ],
        "edges": [{"id": "e1", "source": "n1", "target": "n2"}],
    })
    run = wf.run_workflow(wf.save(spec, root=home), root=home)
    events = bus.query(home, workflow_id=spec.workflow_id, limit=None)
    types = {e["event_type"] for e in events}
    assert {"workflow.started", "workflow.node.started",
            "workflow.node.completed", "workflow.completed"} <= types
    assert all(e["workflow_id"] == spec.workflow_id for e in events)
    node_events = [e for e in events if e["event_type"] == "workflow.node.started"]
    assert {e["node_id"] for e in node_events} == {"n1", "n2"}
    assert [e["sequence"] for e in events] == sorted(e["sequence"] for e in events)
    # The node task ids referenced by the events really exist on disk.
    node_tasks = {e["payload"].get("task_id") for e in events
                  if e["event_type"] == "workflow.node.completed"}
    assert node_tasks <= {n.task_id for n in run.nodes}
    # Agent Hub reads the same stream, filtered by agent_id.
    agents = bus.query(home, agent_id="verify.builtin", limit=None)
    assert {e["payload"].get("status") for e in agents} >= {"working", "idle"}
