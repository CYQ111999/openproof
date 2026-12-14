"""Tests for the workbench HTTP surface.

The workbench is a viewer, and the tests are written from that angle: what the
JSON promises (three separate signals, no absolute paths, integrity per
object), and what the transport promises (loopback, no traversal, a CSP that
still allows the report iframe).

No test asserts on HTML markup here -- the bundle is built by Vite, not by
Python. What is asserted is the contract the front end codes against.
"""

import json
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from openproof.runtime import webapi
from openproof.runtime.evidence import EvidenceStore
from openproof.runtime.taskstore import create_task, save_task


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


def _write_result(directory: Path, *, rows=(), metrics=None, error=None, notes=()):
    run = directory / "runs" / "r-20260101T000000"
    run.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema": "openproof.envelope/1",
        "module_id": "verify.builtin",
        "capability": "scan",
        "transport": "in_process",
        "status": "FAIL" if rows else "PASS",
        "started_at": "2026-01-01T00:00:00+00:00",
        "finished_at": "2026-01-01T00:00:01+00:00",
        "duration_ms": 412,
        "exit_code": 1 if rows else 0,
        "timed_out": False,
        "rows": list(rows),
        "metrics": metrics or {},
        "evidence": [],
        "error": error,
        "notes": list(notes),
    }
    (run / "result.json").write_text(json.dumps(payload), encoding="utf-8")
    return run


def seed_task(home, *, task_id="t-20260101-000000-aaaa", state="succeeded",
              verdict="FAIL", verdict_code=1, rows=(), metrics=None,
              error=None, parent=None, subject=None):
    workspace = home / "workspaces" / "wsdemo"
    directory = workspace / "tasks" / task_id
    directory.mkdir(parents=True, exist_ok=True)

    task = create_task(
        module_id="verify.builtin",
        capability="scan",
        subject=subject or {"kind": "repo", "locator": "/home/alice/secret-project"},
        inputs={},
        task_id=task_id,
        parent_task_id=parent,
    )
    task = task.replaced(state=state, verdict=verdict, verdict_code=verdict_code)
    save_task(task, directory)
    _write_result(directory, rows=rows, metrics=metrics, error=error)
    return directory


ROW_FAIL = {
    "key": "ext.verify.builtin.secrets",
    "title": "Secret Detection",
    "status": "FAIL",
    "count": 2,
    "summary": "2 potential secrets",
    "items": [
        {"message": "AWS access key id", "file": "src/app.py", "line": 12,
         "severity": "HIGH"},
        {"message": "Generic token", "file": "src/util.py", "line": 4,
         "severity": "MEDIUM"},
    ],
}

ROW_PASS = {
    "key": "ext.verify.builtin.dependencies",
    "title": "Dependency Audit",
    "status": "PASS",
    "count": 0,
    "summary": "No known vulnerable dependencies",
    "items": [],
}


# ---------------------------------------------------------------------------
# resource builders
# ---------------------------------------------------------------------------

def test_overview_keeps_three_signals_separate(home):
    seed_task(home, task_id="t-a", verdict="FAIL", verdict_code=1)
    seed_task(home, task_id="t-b", state="failed", verdict=None, verdict_code=4)

    data = webapi.build_overview(home)

    assert data["tasks"]["total"] == 2
    assert data["tasks"]["states"]["succeeded"] == 1
    assert data["tasks"]["states"]["failed"] == 1
    assert data["tasks"]["verdicts"]["FAIL"] == 1
    # A failed run has no verdict; it must never be counted as WARNING.
    assert data["tasks"]["no_verdict"] == 1
    assert data["tasks"]["verdicts"]["WARNING"] == 0
    assert "evidence" in data and "tasks" in data["evidence"]
    assert data["demo"] is False


def test_task_detail_never_contains_absolute_paths(home):
    seed_task(
        home,
        metrics={"project_path": "/home/alice/secret-project", "risk": {"overall": "CRITICAL"}},
    )
    detail = webapi.build_task_detail(home, "t-20260101-000000-aaaa")
    blob = json.dumps(detail)

    assert "/home/alice/secret-project" not in blob
    assert "/home/alice" not in blob
    # The last path segment is kept on purpose: two subjects must stay
    # distinguishable without revealing where they live.
    assert detail["subject_label"] == "secret-project"
    assert detail["metrics"]["risk"]["overall"] == "CRITICAL"


def test_task_detail_exposes_rows_and_items(home):
    seed_task(home, rows=[ROW_FAIL, ROW_PASS])
    detail = webapi.build_task_detail(home, "t-20260101-000000-aaaa")

    assert len(detail["rows"]) == 2
    failing = detail["rows"][0]
    assert failing["status"] == "FAIL"
    assert failing["count"] == 2
    assert failing["items"][0]["file"] == "src/app.py"
    assert detail["rows"][1]["status"] == "PASS"


def test_unknown_task_id_is_a_404_not_an_exception(home):
    with pytest.raises(webapi.ApiError) as caught:
        webapi.build_task_detail(home, "t-does-not-exist")
    assert caught.value.status == 404


def test_agents_come_from_discovered_modules(home):
    data = webapi.build_agents(home)

    ids = [agent["id"] for agent in data["agents"]]
    assert "verify.builtin" in ids
    builtin = next(agent for agent in data["agents"] if agent["id"] == "verify.builtin")
    assert builtin["origin"] == "builtin"
    # Capabilities must be plain JSON objects, not dataclasses: the front end
    # reads `.name` off them.
    assert builtin["capabilities"][0]["name"] == "scan"
    assert isinstance(builtin["capabilities"][0]["transport"], str)
    assert data["totals"]["builtin"] >= 1


def test_agent_run_counts_track_real_tasks(home):
    seed_task(home, task_id="t-a")
    seed_task(home, task_id="t-b")
    seed_task(home, task_id="t-c", state="failed", verdict=None, verdict_code=4)

    data = webapi.build_agents(home)
    builtin = next(agent for agent in data["agents"] if agent["id"] == "verify.builtin")
    assert builtin["tasks"]["total"] == 3
    assert builtin["tasks"]["succeeded"] == 2
    assert builtin["tasks"]["failed"] == 1


def test_evidence_index_reports_per_object_integrity(home):
    directory = seed_task(home, task_id="t-ev")
    store = EvidenceStore(directory)
    item = store.put_bytes(b'{"checked": 3}', type_="json", rel_path="runs/r-1/ok.json")

    data = webapi.build_evidence_index(home)
    assert data["totals"]["total"] == 1
    assert data["totals"]["verified"] == 1
    assert data["items"][0]["evidence_id"] == item.evidence_id
    assert data["items"][0]["task_id"] == "t-ev"

    # Corrupt the object: the index must report it, not hide it.
    store.object_path(item.evidence_id).write_bytes(b"tampered")
    data = webapi.build_evidence_index(home)
    assert data["totals"]["broken"] == 1


def test_checks_are_flattened_across_tasks(home):
    seed_task(home, task_id="t-a", rows=[ROW_FAIL])
    seed_task(home, task_id="t-b", rows=[ROW_PASS])

    data = webapi.build_checks(home)
    assert len(data["checks"]) == 2
    assert data["totals"]["FAIL"] == 1
    assert data["totals"]["PASS"] == 1
    keys = {check["key"] for check in data["checks"]}
    assert "ext.verify.builtin.secrets" in keys


def test_constellation_only_draws_edges_that_exist(home):
    seed_task(home, task_id="t-parent")
    seed_task(home, task_id="t-child", parent="t-parent")

    data = webapi.build_constellation(home)
    kinds = {edge["kind"] for edge in data["edges"]}
    assert "ran" in kinds
    assert "handoff" in kinds
    handoff = next(edge for edge in data["edges"] if edge["kind"] == "handoff")
    assert handoff["source"] == "task:t-parent"
    assert handoff["target"] == "task:t-child"


def test_constellation_with_no_tasks_has_no_invented_nodes(home):
    data = webapi.build_constellation(home)
    task_nodes = [node for node in data["nodes"] if node["kind"] == "task"]
    assert task_nodes == []
    assert all(edge["kind"] == "ran" for edge in data["edges"])


def test_workflows_are_real_or_absent_never_demo(home):
    """The page used to be fed a hard-coded demo graph. Now an empty home is
    empty -- a fabricated workflow in the canvas would be a workflow the user
    cannot find anywhere on disk."""
    data = webapi.build_workflows(home)
    assert data["demo"] is False
    assert data["workflows"] == []


# ---------------------------------------------------------------------------
# HTTP layer
# ---------------------------------------------------------------------------

@pytest.fixture()
def server(home, monkeypatch, tmp_path):
    static = tmp_path / "static"
    monkeypatch.setattr(webapi, "STATIC_ROOT", static)
    instance = webapi.WorkbenchServer(("127.0.0.1", 0), root=home, quiet=True)
    thread = threading.Thread(target=instance.serve_forever, kwargs={"poll_interval": 0.05},
                              daemon=True)
    thread.start()
    try:
        yield instance, static
    finally:
        instance.shutdown()
        instance.server_close()
        thread.join(timeout=5)


def get(server, path):
    host, port = server[0].server_address[:2]
    request = urllib.request.Request(f"http://{host}:{port}{path}")
    with urllib.request.urlopen(request, timeout=10) as response:
        return response.status, dict(response.headers), response.read()


def test_http_health_reports_version_and_no_absolute_home(server):
    status, _, body = get(server, "/api/health")
    payload = json.loads(body)
    assert status == 200
    assert payload["ok"] is True
    assert payload["version"]
    assert str(server[0].root) not in json.dumps(payload)


def test_http_unknown_endpoint_is_json_404(server):
    with pytest.raises(urllib.error.HTTPError) as caught:
        get(server, "/api/nope")
    assert caught.value.code == 404
    body = json.loads(caught.value.read())
    assert body["error"]["code"] == "no_endpoint"


def test_http_rejects_path_traversal(server):
    _, static = server
    static.mkdir(parents=True, exist_ok=True)
    (static / "index.html").write_text("<html></html>", encoding="utf-8")
    with pytest.raises(urllib.error.HTTPError) as caught:
        get(server, "/../../../../etc/passwd")
    assert caught.value.code in (403, 404)


def test_http_serves_spa_fallback_for_client_routes(server):
    _, static = server
    static.mkdir(parents=True, exist_ok=True)
    (static / "index.html").write_text("<!doctype html><title>op</title>", encoding="utf-8")

    status, headers, body = get(server, "/tasks/t-123")
    assert status == 200
    assert "text/html" in headers["Content-Type"]
    assert b"<title>op</title>" in body


def test_http_explains_a_missing_bundle(server):
    with pytest.raises(urllib.error.HTTPError) as caught:
        get(server, "/")
    assert caught.value.code == 503
    body = caught.value.read()
    assert b"npm run build" in body
    assert "text/plain" in caught.value.headers["Content-Type"]


def test_http_csp_allows_same_origin_frames(server):
    _, static = server
    static.mkdir(parents=True, exist_ok=True)
    (static / "index.html").write_text("<html></html>", encoding="utf-8")
    _, headers, _ = get(server, "/")
    csp = headers["Content-Security-Policy"]
    # The reports page embeds the rendered report; 'none' blanked it.
    assert "frame-ancestors 'self'" in csp
    assert "frame-ancestors 'none'" not in csp
    assert "script-src 'self'" in csp


def test_http_evidence_preview_validates_the_id(server):
    with pytest.raises(urllib.error.HTTPError) as caught:
        get(server, "/api/evidence/not-an-id")
    assert caught.value.code == 400


def test_http_evidence_preview_returns_content(server, home):
    directory = seed_task(home, task_id="t-prev")
    store = EvidenceStore(directory)
    item = store.put_bytes(b"hello evidence", type_="text", rel_path="runs/r-1/a.txt")

    status, _, body = get(server, f"/api/evidence/{item.evidence_id}")
    payload = json.loads(body)
    assert status == 200
    assert payload["content"] == "hello evidence"
    assert payload["task_id"] == "t-prev"


def test_http_report_endpoint_returns_scriptless_html(server, home):
    seed_task(home, task_id="t-report", rows=[ROW_FAIL])
    status, headers, body = get(server, "/api/tasks/t-report/report?verify=0")
    html = body.decode("utf-8")
    assert status == 200
    assert "text/html" in headers["Content-Type"]
    assert "<script" not in html.lower()
    assert "Secret Detection" in html


def test_http_task_list_filters_by_verdict(server, home):
    seed_task(home, task_id="t-fail", verdict="FAIL", verdict_code=1)
    seed_task(home, task_id="t-skip", verdict="SKIPPED", verdict_code=0)

    _, _, body = get(server, "/api/tasks?verdict=FAIL")
    payload = json.loads(body)
    assert [item["task_id"] for item in payload["items"]] == ["t-fail"]

    _, _, body = get(server, "/api/tasks?verdict=none")
    payload = json.loads(body)
    assert payload["items"] == []
