"""Task records: stable workspace identity, atomic-ish writes, honest states.

``workspace_dir`` is derived from the real path of the subject, so the same repo
always lands in the same workspace -- otherwise ``task list`` would show two
histories for one project.
"""

import json
import re

import pytest
from _runtime_helpers import REPO_ROOT  # noqa: F401  (keeps sys.path[0] = repo root)

from openproof.runtime.taskstore import (
    TASK_SCHEMA,
    Task,
    TaskError,
    create_task,
    list_tasks,
    load_task,
    new_task_id,
    run_dir,
    save_task,
    task_dir,
    workspace_dir,
)


def a_task(**overrides):
    kwargs = dict(module_id="demo.check", capability="scan",
                  subject={"kind": "repo", "locator": "/tmp/x"},
                  inputs={"source": "input/source.py"})
    kwargs.update(overrides)
    return create_task(**kwargs)


def test_task_id_is_sortable_and_suffixed():
    task_id = new_task_id()
    assert re.match(r"^t-\d{8}-\d{6}-[0-9a-f]{4}$", task_id), task_id


def test_workspace_dir_is_stable_for_the_same_path(tmp_path):
    a = workspace_dir(str(tmp_path), tmp_path / "home")
    b = workspace_dir(str(tmp_path), tmp_path / "home")
    assert a == b
    assert re.match(r"^[0-9a-f]{12}$", a.name)


def test_workspace_dir_differs_per_subject(tmp_path):
    one = workspace_dir(str(tmp_path / "one"), tmp_path / "home")
    two = workspace_dir(str(tmp_path / "two"), tmp_path / "home")
    assert one != two


def test_save_and_load_round_trip(tmp_path):
    task = a_task()
    directory = task_dir(tmp_path, task.task_id)
    save_task(task, directory)
    loaded = load_task(directory)
    assert loaded.to_dict() == task.to_dict()
    assert loaded.schema == TASK_SCHEMA


def test_new_task_starts_queued_without_a_verdict(tmp_path):
    task = a_task()
    assert task.state == "queued"
    assert task.verdict is None and task.verdict_code is None


def test_replaced_refuses_to_build_an_unfinished_task_with_a_verdict():
    # The state machine bites at construction time, before anything is written:
    # an inconsistent task must not be representable, let alone persistable.
    with pytest.raises(TaskError):
        a_task().replaced(verdict="PASS", verdict_code=0)


def test_replaced_refuses_to_build_a_succeeded_task_without_a_verdict():
    with pytest.raises(TaskError):
        a_task().replaced(state="succeeded")


def test_save_refuses_a_hand_built_inconsistent_task(tmp_path):
    # A caller that assembles a Task directly bypasses ``replaced``; the write
    # path is the second gate.
    task = Task(task_id="t-1", module_id="demo.check", capability="scan",
                subject={}, created_at="2026-01-01T00:00:00+00:00",
                state="succeeded")
    with pytest.raises(ValueError):
        save_task(task, task_dir(tmp_path, task.task_id))


def test_succeeded_task_round_trips_with_its_verdict(tmp_path):
    task = a_task().replaced(state="succeeded", verdict="WARNING", verdict_code=0)
    directory = task_dir(tmp_path, task.task_id)
    save_task(task, directory)
    loaded = load_task(directory)
    assert (loaded.state, loaded.verdict, loaded.verdict_code) == \
        ("succeeded", "WARNING", 0)


def test_load_missing_task_raises(tmp_path):
    with pytest.raises(TaskError):
        load_task(tmp_path / "absent")


def test_load_corrupt_task_raises(tmp_path):
    directory = task_dir(tmp_path, "t-1")
    directory.mkdir(parents=True)
    (directory / "task.json").write_text("{oops", encoding="utf-8")
    with pytest.raises(TaskError):
        load_task(directory)


def test_list_tasks_is_newest_first(tmp_path):
    ids = []
    for ts in ("2026-01-01T00:00:00+00:00", "2026-01-02T00:00:00+00:00"):
        task = a_task().replaced(created_at=ts)
        ids.append(task.task_id)
        save_task(task, task_dir(tmp_path, task.task_id))
    found = [t.created_at for t in list_tasks(tmp_path)]
    assert found == sorted(found, reverse=True)


def test_list_tasks_of_absent_workspace_is_empty(tmp_path):
    assert list_tasks(tmp_path / "nope") == []


def test_run_dir_lives_under_the_task(tmp_path):
    path = run_dir(tmp_path, "t-1", "r-1")
    assert path == tmp_path / "tasks" / "t-1" / "runs" / "r-1"


def test_task_file_is_pretty_printed_utf8(tmp_path):
    task = a_task(subject={"kind": "repo", "locator": "/tmp/中文"})
    directory = task_dir(tmp_path, task.task_id)
    save_task(task, directory)
    raw = (directory / "task.json").read_text(encoding="utf-8")
    assert "中文" in raw
    assert json.loads(raw)["schema"] == TASK_SCHEMA


def test_replaced_rejects_unknown_fields(tmp_path):
    with pytest.raises(KeyError):
        a_task().replaced(not_a_field=1)
