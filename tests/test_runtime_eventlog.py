"""events.jsonl: append-only, monotonic ``seq``, safe under concurrency.

``seq`` is what the UI uses to page and what a resume uses to skip work it has
already seen. A duplicate or gap makes both silently wrong, so the concurrent
append test is the one that matters: 20 writers, no lost event, no repeated
sequence number.
"""

import json
import threading

import pytest

from openproof.runtime.eventlog import (
    EVENT_TYPES,
    EventLogError,
    append,
    read,
    read_all,
)


def test_append_assigns_contiguous_seq(tmp_path):
    path = tmp_path / "events.jsonl"
    for i in range(5):
        event = append(path, "TASK_STARTED", task_id="t-1", data={"i": i})
        assert event["seq"] == i + 1
    assert [e["seq"] for e in read_all(path)] == [1, 2, 3, 4, 5]


def test_read_after_skips_what_the_caller_has_seen(tmp_path):
    path = tmp_path / "events.jsonl"
    for i in range(4):
        append(path, "TASK_STARTED", task_id="t-1", data={"i": i})
    assert [e["seq"] for e in read(path, after=2)] == [3, 4]


def test_read_of_missing_file_yields_nothing(tmp_path):
    assert list(read(tmp_path / "absent.jsonl")) == []


def test_unknown_event_type_is_rejected(tmp_path):
    with pytest.raises(EventLogError):
        append(tmp_path / "events.jsonl", "MADE_UP", task_id="t-1")


def test_unknown_level_is_rejected(tmp_path):
    with pytest.raises(EventLogError):
        append(tmp_path / "events.jsonl", "TASK_STARTED", task_id="t-1",
               level="shout")


def test_event_carries_the_documented_fields(tmp_path):
    path = tmp_path / "events.jsonl"
    append(path, "VERDICT_DECIDED", task_id="t-1", module_id="demo.check",
           capability="scan", data={"verdict": "PASS"})
    event = read_all(path)[0]
    assert set(event) == {"seq", "ts", "type", "task_id", "module_id",
                          "capability", "level", "data"}
    assert event["data"] == {"verdict": "PASS"}


def test_unserializable_data_raises_before_touching_the_file(tmp_path):
    path = tmp_path / "events.jsonl"
    append(path, "TASK_STARTED", task_id="t-1")
    with pytest.raises(EventLogError):
        append(path, "TASK_STARTED", task_id="t-1", data={"bad": object()})
    # The bad append must not have written a partial line.
    assert len(read_all(path)) == 1


def test_concurrent_appends_keep_seq_unique_and_gapless(tmp_path):
    path = tmp_path / "events.jsonl"
    threads, per_thread = 20, 5
    errors = []

    def worker(n):
        try:
            for _ in range(per_thread):
                append(path, "ADAPTER_LOG", task_id="t-1", data={"worker": n})
        except Exception as exc:  # noqa: BLE001 - surfaced by the assertion below
            errors.append(exc)

    workers = [threading.Thread(target=worker, args=(i,)) for i in range(threads)]
    for w in workers:
        w.start()
    for w in workers:
        w.join(timeout=60)

    assert errors == []
    seqs = [e["seq"] for e in read_all(path)]
    total = threads * per_thread
    assert len(seqs) == total
    assert sorted(seqs) == list(range(1, total + 1))


def test_every_line_is_valid_json(tmp_path):
    path = tmp_path / "events.jsonl"
    for _ in range(3):
        append(path, "TASK_STARTED", task_id="t-1")
    for line in path.read_text(encoding="utf-8").splitlines():
        json.loads(line)


def test_event_types_are_the_documented_vocabulary():
    assert "TASK_CREATED" in EVENT_TYPES
    assert "VERDICT_DECIDED" in EVENT_TYPES
    assert all(t.upper() == t for t in EVENT_TYPES)
