"""Workflow definitions and the local engine.

Two things are under test and they are different:

* the **definition** -- what may be stored at all (a node is a registered
  capability, the graph is acyclic, ids are ours, nothing escapes a directory);
* the **run** -- what actually happens to a real chain of real modules: order,
  data passing, what a failure does to the nodes after it, and the fact that a
  workflow verdict is *derived* from node verdicts rather than declared.

The execution tests run the real ``verify.builtin`` module in its child process,
so they cost about a second per node. They are worth it: a mocked runner would
prove nothing about the thing this round exists to deliver.
"""

import json
import sys

import pytest

from openproof.runtime import workflow as wf


# ---------------------------------------------------------------------------
# fixtures
# ---------------------------------------------------------------------------

@pytest.fixture()
def home(tmp_path, monkeypatch):
    root = tmp_path / "home"
    root.mkdir()
    monkeypatch.setenv("OPENPROOF_HOME", str(root))
    monkeypatch.delenv("OPENPROOF_MODULES_DIR", raising=False)
    return root


@pytest.fixture()
def subject(tmp_path):
    """A tiny project the scanner can actually look at."""
    directory = tmp_path / "project"
    directory.mkdir()
    (directory / "app.py").write_text("print('hello')\n", encoding="utf-8")
    return directory


def spec_for(subject, *, nodes, edges=(), name="chain"):
    return wf.parse_spec({
        "name": name,
        "subject": str(subject),
        "nodes": nodes,
        "edges": list(edges),
    })


def scan_then_summarize(subject):
    return spec_for(
        subject,
        nodes=[
            {"id": "n1", "module_id": "verify.builtin", "capability": "scan",
             "label": "Scan"},
            {"id": "n2", "module_id": "verify.builtin", "capability": "summarize",
             "label": "Digest",
             "inputs": {"upstream": {"node": "n1", "output": "result.json"}}},
        ],
        edges=[{"id": "e1", "source": "n1", "target": "n2"}],
    )


# ---------------------------------------------------------------------------
# definitions
# ---------------------------------------------------------------------------

def test_save_and_load_round_trips_with_a_revision(home, subject):
    spec = scan_then_summarize(subject)
    first = wf.save(spec, root=home)
    assert first.revision == 1
    assert first.workflow_id.startswith("wf-")

    loaded = wf.load(first.workflow_id, root=home)
    assert [node.id for node in loaded.nodes] == ["n1", "n2"]
    assert loaded.nodes[1].inputs["upstream"] == {"node": "n1", "output": "result.json"}
    assert loaded.subject == str(subject)

    again = wf.save(loaded, root=home)
    assert again.revision == 2, "saving an existing workflow must bump the revision"


def test_unknown_schema_is_refused_not_guessed(home):
    with pytest.raises(wf.WorkflowError):
        wf.from_record({"schema": "openproof.workflow/999", "workflow_id": "wf-" + "a" * 12})


def test_node_must_name_a_registered_module(home, subject):
    spec = spec_for(subject, nodes=[
        {"id": "n1", "module_id": "does.not.exist", "capability": "scan"}])
    problems = wf.validate(spec, root=home)
    assert any(p.code for p in problems)
    assert any("does.not.exist" in p.message for p in problems)

    with pytest.raises(wf.WorkflowInvalid):
        wf.save(spec, root=home)


def test_capability_must_exist_on_that_module(home, subject):
    spec = spec_for(subject, nodes=[
        {"id": "n1", "module_id": "verify.builtin", "capability": "delete-everything"}])
    problems = wf.validate(spec, root=home)
    assert problems, "an unknown capability must not validate"
    assert any("delete-everything" in p.message for p in problems)


def test_cycle_is_refused(home, subject):
    spec = spec_for(
        subject,
        nodes=[
            {"id": "n1", "module_id": "verify.builtin", "capability": "scan"},
            {"id": "n2", "module_id": "verify.builtin", "capability": "summarize",
             "inputs": {"upstream": {"node": "n1", "output": "result.json"}}},
        ],
        edges=[{"id": "e1", "source": "n1", "target": "n2"},
               {"id": "e2", "source": "n2", "target": "n1"}],
    )
    problems = wf.validate(spec, root=home)
    assert any("cycle" in p.message.lower() or "W-11" in p.code for p in problems)
    with pytest.raises(wf.WorkflowCycle):
        wf.order(spec)


def test_node_ids_and_edges_are_constrained(home, subject):
    bad = spec_for(subject, nodes=[
        {"id": "../etc/passwd", "module_id": "verify.builtin", "capability": "scan"}])
    problems = wf.validate(bad, root=home)
    assert problems, "a node id that looks like a path must not validate"


def test_too_many_nodes_is_refused(home, subject):
    nodes = [
        {"id": f"n{i}", "module_id": "verify.builtin", "capability": "scan"}
        for i in range(wf.MAX_NODES + 2)
    ]
    problems = wf.validate(spec_for(subject, nodes=nodes), root=home)
    assert any(str(wf.MAX_NODES) in p.message for p in problems)


def test_input_may_not_escape_the_run_directory(home, subject):
    spec = spec_for(
        subject,
        nodes=[
            {"id": "n1", "module_id": "verify.builtin", "capability": "scan"},
            {"id": "n2", "module_id": "verify.builtin", "capability": "summarize",
             "inputs": {"upstream": {"node": "n1", "output": "../../../../etc/passwd"}}},
        ],
        edges=[{"id": "e1", "source": "n1", "target": "n2"}],
    )
    problems = wf.validate(spec, root=home)
    assert problems, "an output reference must stay inside the upstream run directory"


def test_a_missing_subject_is_refused(home, tmp_path):
    problems = wf.validate(spec_for(tmp_path / "nope", nodes=[
        {"id": "n1", "module_id": "verify.builtin", "capability": "scan"}]), root=home)
    assert any("subject" in p.message for p in problems)


def test_stored_record_never_contains_a_command(home, subject):
    saved = wf.save(scan_then_summarize(subject), root=home)
    path = home / "workflows" / f"{saved.workflow_id}.json"
    blob = path.read_text(encoding="utf-8")

    assert saved.workflow_id in blob
    assert '"schema"' in blob
    # The whole security story in one assertion: a workflow file cannot carry an
    # executable command, because NodeSpec has no field for one.
    for forbidden in ('"command"', '"argv"', '"shell"', '"entrypoint"'):
        assert forbidden not in blob


def test_workflow_ids_cannot_be_used_to_escape_the_directory(home):
    with pytest.raises(wf.WorkflowError):
        wf.load("../../etc/passwd", root=home)
    with pytest.raises(wf.WorkflowError):
        wf.load("wf-not-hex-at-all", root=home)


def test_a_corrupt_record_is_skipped_not_fatal(home, subject):
    wf.save(scan_then_summarize(subject), root=home)
    (home / "workflows" / "wf-000000000000.json").write_text("{ not json", encoding="utf-8")

    listed = wf.list_all(root=home)
    assert len(listed) == 1, "one unreadable file must not hide the readable ones"


# ---------------------------------------------------------------------------
# runs
# ---------------------------------------------------------------------------

def test_run_executes_in_dependency_order_and_passes_data(home, subject):
    saved = wf.save(scan_then_summarize(subject), root=home)
    run = wf.run_workflow(saved, root=home)

    assert run.order == ["n1", "n2"]
    by_id = {node.node_id: node for node in run.nodes}
    assert by_id["n1"].state == "succeeded"
    assert by_id["n2"].state == "succeeded"
    # The digest node read the scanner's envelope: proof the file moved.
    assert by_id["n2"].rows == 3
    assert by_id["n2"].evidence == 1
    assert by_id["n1"].task_id and by_id["n2"].task_id
    assert by_id["n1"].duration_ms > 0

    # The workflow verdict is folded from node verdicts, not declared.
    assert run.verdict in ("PASS", "SKIPPED", "WARNING")
    assert run.state == "succeeded"


def test_run_writes_events_evidence_and_a_task_record(home, subject):
    saved = wf.save(scan_then_summarize(subject), root=home)
    run = wf.run_workflow(saved, root=home)

    directory = run.task_directory
    events = [json.loads(line) for line in
              (directory / "events.jsonl").read_text(encoding="utf-8").splitlines() if line]
    kinds = [event["type"] for event in events]
    assert "TASK_CREATED" in kinds
    assert "WORKFLOW_STARTED" in kinds
    assert "WORKFLOW_NODE_STARTED" in kinds
    assert "WORKFLOW_NODE_FINISHED" in kinds
    assert "TASK_SUCCEEDED" in kinds

    task = json.loads((directory / "task.json").read_text(encoding="utf-8"))
    assert task["module_id"] == wf.WORKFLOW_MODULE_ID
    assert task["subject"]["workflow_id"] == saved.workflow_id

    # Node tasks are children of the workflow task, so one query finds them all.
    node_dirs = [p for p in (directory.parent).iterdir()
                 if p.is_dir() and (p / "task.json").is_file()]
    children = [
        json.loads((p / "task.json").read_text(encoding="utf-8"))
        for p in node_dirs
    ]
    assert sum(1 for c in children if c.get("parent_task_id") == run.run_id) == 2


def test_a_reference_to_an_undeclared_output_is_refused(home, subject):
    """The definition layer keeps the runtime layer honest.

    ``scan`` declares no outputs at all, so a downstream node that asks it for
    ``missing.json`` is not a workflow: it is a workflow that will always fail.
    Refusing it at save time is the difference between a typo the user can fix
    and a run that produces a broken record.
    """
    spec = spec_for(
        subject,
        nodes=[
            {"id": "n1", "module_id": "verify.builtin", "capability": "scan"},
            {"id": "n2", "module_id": "verify.builtin", "capability": "summarize",
             "inputs": {"upstream": {"node": "n1", "output": "missing.json"}}},
        ],
        edges=[{"id": "e1", "source": "n1", "target": "n2"}],
    )
    problems = wf.validate(spec, root=home)
    assert any(p.code == "W-14" for p in problems), problems
    assert any("missing.json" in p.message for p in problems)
    with pytest.raises(wf.WorkflowInvalid):
        wf.save(spec, root=home)


#: A subprocess module that *declares* an output and then does not write it.
#: That is not a contrived state: a capability whose artifact is conditional on
#: its findings is normal, and the engine has to survive it without pretending
#: the file exists.
PARTIAL_MODULE_MANIFEST = {
    "schema": "openproof.module/1",
    "id": "demo.partial",
    "name": "Conditional artifact (test fixture)",
    "version": "0.1.0",
    "kind": "out_of_process",
    "trust": "builtin",
    "checks_namespace": "ext.demo.partial",
    "runtime": {"executable": sys.executable},
    "capabilities": [{
        "name": "report",
        "transport": "subprocess",
        "command": ["{runtime.executable}", "{module.dir}/adapter.py"],
        "timeout_s": 60,
        "inputs": [],
        "outputs": ["optional.json"],
        "network_hosts": [],
        "writes_workspace": False,
    }],
    "permissions": {"fs_read": [">subject", ">run_dir"], "fs_write": [">run_dir"],
                    "exec": ["{runtime.executable}"], "network": False},
    "license": {"spdx": "MIT"},
}

PARTIAL_MODULE_ADAPTER = """
import json
print(json.dumps({
    "schema": "openproof-adapter/1",
    "module_id": "demo.partial",
    "capability": "report",
    "transport": "subprocess",
    "status": "PASS",
    "rows": [{"key": "ext.demo.partial.rows", "title": "rows", "status": "PASS",
              "count": 1, "summary": "one row", "items": []}],
    "metrics": {},
    "evidence": [],
    "notes": [],
}))
"""


@pytest.fixture()
def partial_module(home):
    """Register the fixture module where the registry actually looks."""
    directory = home / "modules" / "demo.partial"
    directory.mkdir(parents=True)
    (directory / "openproof.module.json").write_text(
        json.dumps(PARTIAL_MODULE_MANIFEST), encoding="utf-8")
    (directory / "adapter.py").write_text(PARTIAL_MODULE_ADAPTER, encoding="utf-8")
    return directory


def test_upstream_failure_skips_the_rest_without_losing_earlier_work(
        home, subject, partial_module):
    """A missing artifact stops that node, and only that node."""
    spec = spec_for(
        subject,
        nodes=[
            {"id": "n1", "module_id": "demo.partial", "capability": "report"},
            {"id": "n2", "module_id": "verify.builtin", "capability": "summarize",
             "inputs": {"upstream": {"node": "n1", "output": "optional.json"}}},
            {"id": "n3", "module_id": "verify.builtin", "capability": "summarize",
             "inputs": {"upstream": {"node": "n1", "output": "result.json"}}},
            {"id": "n4", "module_id": "verify.builtin", "capability": "summarize",
             "inputs": {"upstream": {"node": "n2", "output": "result.json"}}},
        ],
        edges=[{"id": "e1", "source": "n1", "target": "n2"},
               {"id": "e2", "source": "n1", "target": "n3"},
               {"id": "e3", "source": "n2", "target": "n4"}],
    )
    run = wf.run_workflow(wf.save(spec, root=home), root=home)
    by_id = {node.node_id: node for node in run.nodes}

    assert by_id["n1"].state == "succeeded"
    assert by_id["n2"].state == "failed"
    assert "optional.json" in (by_id["n2"].error or "")
    # n3 was not touched by n2's failure: it only depends on n1.
    assert by_id["n3"].state == "succeeded"
    # n4 does depend on n2, so it is skipped -- and skipped is recorded as a
    # state of its own, not silently dropped from the counts.
    assert by_id["n4"].state == "skipped"
    assert "n2" in by_id["n4"].reason
    # A node that could not run means the workflow reached no conclusion.
    assert run.state == "failed"
    assert run.verdict is None
    assert run.verdict_code != 0


def test_node_with_an_unsatisfied_dependency_is_skipped(home, subject, partial_module):
    """A node downstream of a failure is skipped, never run on half a graph."""
    spec = spec_for(
        subject,
        nodes=[
            {"id": "n1", "module_id": "demo.partial", "capability": "report"},
            # n2 cannot resolve its artifact, so its execution state is *failed*
            # with no verdict at all -- which is what blocks n3 below.
            {"id": "n2", "module_id": "verify.builtin", "capability": "summarize",
             "inputs": {"upstream": {"node": "n1", "output": "optional.json"}}},
            {"id": "n3", "module_id": "verify.builtin", "capability": "scan"},
        ],
        edges=[{"id": "e1", "source": "n1", "target": "n2"},
               {"id": "e2", "source": "n2", "target": "n3"}],
    )
    run = wf.run_workflow(wf.save(spec, root=home), root=home)
    by_id = {node.node_id: node for node in run.nodes}

    assert by_id["n1"].state == "succeeded"
    assert by_id["n2"].state == "failed"
    assert by_id["n3"].state == "skipped"
    assert "n2" in by_id["n3"].reason
    assert by_id["n3"].started_at == "", "a skipped node never started"


def test_second_start_of_the_same_workflow_is_refused(home, subject):
    saved = wf.save(scan_then_summarize(subject), root=home)
    run_id = wf.start(saved, root=home)
    try:
        with pytest.raises(wf.AlreadyRunning):
            wf.start(saved, root=home)
    finally:
        for _ in range(200):
            if not wf.is_active(saved.workflow_id):
                break
            wf.time.sleep(0.1)
    assert run_id.startswith("t-")


def test_concurrency_cap_is_enforced(home, subject, monkeypatch):
    monkeypatch.setattr(wf, "MAX_CONCURRENT_RUNS", 0)
    saved = wf.save(scan_then_summarize(subject), root=home)
    with pytest.raises(wf.TooManyRuns):
        wf.start(saved, root=home)


def test_validate_reports_every_problem_not_just_the_first(home, subject):
    spec = spec_for(subject, nodes=[
        {"id": "n1", "module_id": "nope", "capability": "scan"},
        {"id": "n2", "module_id": "verify.builtin", "capability": "nope"},
    ])
    problems = wf.validate(spec, root=home)
    assert len(problems) >= 2
    payload = [p.to_dict() for p in problems]
    assert all("code" in item and "message" in item for item in payload)
