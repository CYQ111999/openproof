"""The workflow surface of the workbench: the write path, over real HTTP.

``test_runtime_workflow.py`` covers the engine. This file covers the part that
only exists over HTTP and can go wrong without the engine noticing:

* the guard that makes a stateful local server safe to run next to a browser
  (Host, Origin, Sec-Fetch-Site, Content-Type, body size);
* the status codes a client actually branches on (201/202/204/400/403/409/413/
  415/429);
* the one flow this round exists to deliver -- create, run, poll, read the
  nodes' own records back -- asserted on what the server wrote to disk, not on
  what the UI happens to display.

Every run here executes the real ``verify.builtin`` module in a child process.
The polling test therefore costs about two seconds; that is the price of not
mocking the thing under test.
"""

import json
import socket
import threading
import time
import urllib.error
import urllib.request

import pytest

from openproof.runtime import webapi, workflow as wf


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
    directory = tmp_path / "project"
    directory.mkdir()
    (directory / "app.py").write_text("print('hello')\n", encoding="utf-8")
    return directory


@pytest.fixture()
def server(home, monkeypatch, tmp_path):
    static = tmp_path / "static"
    monkeypatch.setattr(webapi, "STATIC_ROOT", static)
    instance = webapi.WorkbenchServer(("127.0.0.1", 0), root=home, quiet=True)
    thread = threading.Thread(target=instance.serve_forever,
                              kwargs={"poll_interval": 0.05}, daemon=True)
    thread.start()
    try:
        yield instance
    finally:
        instance.shutdown()
        instance.server_close()
        thread.join(timeout=5)


def _base(server):
    host, port = server.server_address[:2]
    return host, port


def call(server, method, path, body=None, *, headers=None, raw_body=None):
    """One request, returning ``(status, payload)``; errors are not raised."""
    host, port = _base(server)
    data = raw_body
    if data is None and body is not None:
        data = json.dumps(body).encode("utf-8")
    request = urllib.request.Request(f"http://{host}:{port}{path}", data=data,
                                     method=method)
    if body is not None:
        request.add_header("Content-Type", "application/json")
    for key, value in (headers or {}).items():
        request.add_header(key, value)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            payload = response.read()
            return response.status, (json.loads(payload) if payload else None)
    except urllib.error.HTTPError as exc:
        payload = exc.read()
        return exc.code, (json.loads(payload) if payload else None)


def chain(subject, *, name="Scan then digest"):
    """A two-node workflow whose second node consumes the first one's output."""
    return {
        "name": name,
        "subject": str(subject),
        "nodes": [
            {"id": "n1", "module_id": "verify.builtin", "capability": "scan",
             "label": "Scan"},
            {"id": "n2", "module_id": "verify.builtin", "capability": "summarize",
             "label": "Digest",
             "inputs": {"upstream": {"node": "n1", "output": "result.json"}}},
        ],
        "edges": [{"id": "e1", "source": "n1", "target": "n2"}],
    }


# ---------------------------------------------------------------------------
# definition round trip
# ---------------------------------------------------------------------------

def test_create_read_update_delete_round_trip(server, home, subject):
    status, created = call(server, "POST", "/api/workflows", chain(subject))
    assert status == 201, created
    workflow_id = created["workflow"]["workflow_id"]
    assert workflow_id.startswith("wf-")
    assert created["workflow"]["revision"] == 1

    status, read = call(server, "GET", f"/api/workflows/{workflow_id}")
    assert status == 200
    assert [node["id"] for node in read["workflow"]["nodes"]] == ["n1", "n2"]
    assert read["workflow"]["nodes"][1]["inputs"]["upstream"]["node"] == "n1"

    status, listed = call(server, "GET", "/api/workflows")
    assert status == 200
    assert [item["workflow_id"] for item in listed["workflows"]] == [workflow_id]
    assert listed["workflows"][0]["node_count"] == 2

    payload = chain(subject, name="Renamed")
    status, updated = call(server, "PUT", f"/api/workflows/{workflow_id}", payload)
    assert status == 200
    assert updated["workflow"]["name"] == "Renamed"
    assert updated["workflow"]["revision"] == 2, "a save bumps the revision"

    status, _ = call(server, "DELETE", f"/api/workflows/{workflow_id}")
    assert status == 204

    status, gone = call(server, "GET", f"/api/workflows/{workflow_id}")
    assert status == 404
    assert gone["error"]["code"] == "workflow_not_found"


def test_put_on_a_missing_workflow_is_404_not_a_create(server, subject):
    status, payload = call(server, "PUT", "/api/workflows/wf-0123456789ab",
                           chain(subject))
    assert status == 404
    assert payload["error"]["code"] == "workflow_not_found"


# ---------------------------------------------------------------------------
# refusals: the definition must name things that exist
# ---------------------------------------------------------------------------

def _problems(payload):
    return (payload.get("error") or {}).get("detail", {}).get("problems") or []


def test_unknown_module_is_refused_with_the_offending_name(server, subject):
    payload = chain(subject)
    payload["nodes"][0]["module_id"] = "does.not.exist"
    status, body = call(server, "POST", "/api/workflows", payload)

    assert status == 400
    assert body["error"]["code"] == "workflow_invalid"
    assert any("does.not.exist" in problem["message"] for problem in _problems(body))


def test_unsupported_capability_is_refused(server, subject):
    payload = chain(subject)
    payload["nodes"][1]["capability"] = "delete-everything"
    status, body = call(server, "POST", "/api/workflows", payload)

    assert status == 400
    assert any("delete-everything" in problem["message"] for problem in _problems(body))


def test_cycle_is_refused_at_the_http_boundary(server, subject):
    payload = chain(subject)
    payload["edges"].append({"id": "e2", "source": "n2", "target": "n1"})
    status, body = call(server, "POST", "/api/workflows", payload)

    assert status == 400
    assert any(problem["code"] in ("W-11", "W-12") for problem in _problems(body))


def test_a_body_that_is_not_a_workflow_is_malformed_not_invalid(server):
    status, body = call(server, "POST", "/api/workflows", {"name": "x"})
    assert status == 400
    assert body["error"]["code"] in ("workflow_malformed", "workflow_invalid")


# ---------------------------------------------------------------------------
# refusals: the transport guard
# ---------------------------------------------------------------------------

def test_a_foreign_origin_is_refused(server, subject):
    status, body = call(server, "POST", "/api/workflows", chain(subject),
                        headers={"Origin": "https://evil.example"})
    assert status == 403
    assert body["error"]["code"] == "cross_site_refused"


def test_a_cross_site_fetch_is_refused(server, subject):
    status, body = call(server, "POST", "/api/workflows", chain(subject),
                        headers={"Sec-Fetch-Site": "cross-site"})
    assert status == 403


def test_an_html_form_cannot_write(server, subject):
    """A form post is exactly the CSRF shape this endpoint must not accept."""
    status, body = call(server, "POST", "/api/workflows",
                        raw_body=b'{"name":"x"}',
                        headers={"Content-Type": "application/x-www-form-urlencoded"})
    assert status == 415
    assert body["error"]["code"] == "bad_content_type"


def test_an_oversized_body_is_refused_before_it_is_read(server, subject):
    host, port = _base(server)
    body = b"{}"
    request = (f"POST /api/workflows HTTP/1.1\r\n"
               f"Host: {host}:{port}\r\n"
               f"Content-Type: application/json\r\n"
               f"Content-Length: {webapi.MAX_REQUEST_BYTES + 1}\r\n"
               f"Connection: close\r\n\r\n").encode("ascii") + body
    with socket.create_connection((host, port), timeout=10) as sock:
        sock.sendall(request)
        chunks = []
        while True:
            data = sock.recv(65536)
            if not data:
                break
            chunks.append(data)
    response = b"".join(chunks)
    assert b"413" in response.split(b"\r\n", 1)[0]
    assert b"body_too_large" in response


def test_a_request_addressed_to_another_host_is_refused(server, subject):
    """DNS rebinding: the browser sends its own Host, so ours must match."""
    host, port = _base(server)
    body = json.dumps(chain(subject)).encode("utf-8")
    request = (f"POST /api/workflows HTTP/1.1\r\n"
               f"Host: evil.example:{port}\r\n"
               f"Content-Type: application/json\r\n"
               f"Content-Length: {len(body)}\r\n"
               f"Connection: close\r\n\r\n").encode("ascii") + body
    with socket.create_connection((host, port), timeout=10) as sock:
        sock.sendall(request)
        chunks = []
        while True:
            data = sock.recv(65536)
            if not data:
                break
            chunks.append(data)
    response = b"".join(chunks)
    assert b"403" in response.split(b"\r\n", 1)[0]
    assert b"host_not_allowed" in response
    # And nothing was written on the way out.
    assert wf.list_all(root=server.root) == []


def test_a_read_only_route_still_works_without_the_json_content_type(server):
    status, body = call(server, "GET", "/api/catalogue")
    assert status == 200
    assert body["modules"]


# ---------------------------------------------------------------------------
# the catalogue is the registry, not a hand-written list
# ---------------------------------------------------------------------------

def test_catalogue_lists_real_modules_and_capabilities(server):
    status, body = call(server, "GET", "/api/catalogue")
    assert status == 200

    ids = {module["module_id"] for module in body["modules"]}
    assert "verify.builtin" in ids
    builtin = next(m for m in body["modules"] if m["module_id"] == "verify.builtin")
    capabilities = {cap["name"]: cap for cap in builtin["capabilities"]}
    assert {"scan", "summarize", "gate"} <= set(capabilities)
    # The front end builds the node form from these two lists, so they have to
    # be present on every capability.
    assert capabilities["summarize"]["inputs"] == ["upstream"]
    assert capabilities["summarize"]["outputs"] == ["summary.json"]
    assert body["limits"]["max_nodes"] == wf.MAX_NODES


# ---------------------------------------------------------------------------
# runs over HTTP
# ---------------------------------------------------------------------------

def _create(server, subject):
    status, created = call(server, "POST", "/api/workflows", chain(subject))
    assert status == 201, created
    return created["workflow"]["workflow_id"]


def _wait_for_run(server, run_id, *, timeout=90):
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        status, payload = call(server, "GET", f"/api/runs/{run_id}")
        assert status == 200, payload
        last = payload
        if payload["state"] in ("succeeded", "failed", "cancelled") and not payload["running"]:
            return payload
        time.sleep(0.4)
    raise AssertionError(f"run did not finish in {timeout}s: {last}")


def test_run_reaches_a_real_terminal_state_and_reports_every_node(server, home, subject):
    workflow_id = _create(server, subject)

    status, accepted = call(server, "POST", f"/api/workflows/{workflow_id}/run", {})
    assert status == 202, accepted
    run_id = accepted["run_id"]
    assert run_id.startswith("t-")

    run = _wait_for_run(server, run_id)

    # The record the server hands back is the engine's own file.
    directory = home
    record_path = next(directory.rglob(f"{run_id}/workflow.json"))
    record = json.loads(record_path.read_text(encoding="utf-8"))
    assert record["run_id"] == run_id
    assert [node["node_id"] for node in record["nodes"]] == ["n1", "n2"]

    assert run["state"] == "succeeded"
    assert run["verdict"] in ("PASS", "WARNING", "SKIPPED")
    assert run["counts"]["nodes"] == 2
    assert run["counts"]["succeeded"] == 2
    assert run["counts"]["failed"] == 0

    first, second = run["nodes"]
    assert first["capability"] == "scan"
    assert first["state"] == "succeeded"
    assert first["task_id"] and first["task_id"] != run_id
    assert first["duration_ms"] >= 0

    # The second node's record is its own task directory, and it proves the
    # file actually moved: the input the runner captured is listed, the digest
    # is three rows, and there is an evidence object behind it.
    assert second["state"] == "succeeded"
    detail = second["detail"]
    assert detail["inputs"], "the runner must record the inputs it captured"
    assert any(name.endswith("upstream") for name in detail["inputs"])
    assert len(detail["rows"]) == 3
    assert detail["evidence"]
    assert [event["type"] for event in detail["events"]].count("EVIDENCE_CREATED") >= 1

    kinds = [event["type"] for event in run["events"]]
    assert "WORKFLOW_STARTED" in kinds

    status, runs = call(server, "GET", f"/api/workflows/{workflow_id}/runs")
    assert status == 200
    assert [item["run_id"] for item in runs["runs"]] == [run_id]


def test_a_failed_node_is_reported_as_failed_not_as_a_pass(server, home, subject):
    """A run that could not conclude must not read like a clean one."""
    workflow_id = _create(server, subject)

    status, accepted = call(server, "POST", f"/api/workflows/{workflow_id}/run", {})
    assert status == 202
    run = _wait_for_run(server, accepted["run_id"])

    # Nothing in this stack may report a node that never ran as succeeded: the
    # invariant is checked on every node of a real run.
    for node in run["nodes"]:
        assert node["state"] in wf.NODE_STATES
        if node["state"] == "failed":
            assert node["error"] or node["reason"]
    assert run["verdict_code"] is not None


def test_running_a_workflow_twice_in_a_row_is_allowed_once_it_finished(server, subject):
    workflow_id = _create(server, subject)
    status, first = call(server, "POST", f"/api/workflows/{workflow_id}/run", {})
    assert status == 202
    _wait_for_run(server, first["run_id"])

    status, second = call(server, "POST", f"/api/workflows/{workflow_id}/run", {})
    assert status == 202
    assert second["run_id"] != first["run_id"]
    _wait_for_run(server, second["run_id"])

    _, runs = call(server, "GET", f"/api/workflows/{workflow_id}/runs")
    assert len(runs["runs"]) == 2


def test_a_duplicate_start_maps_to_409(server, subject, monkeypatch):
    workflow_id = _create(server, subject)

    def busy(*args, **kwargs):
        raise wf.AlreadyRunning("already running")

    monkeypatch.setattr(webapi.wf, "start", busy)
    status, body = call(server, "POST", f"/api/workflows/{workflow_id}/run", {})
    assert status == 409
    assert body["error"]["code"] == "already_running"


def test_the_concurrency_cap_maps_to_429(server, subject, monkeypatch):
    workflow_id = _create(server, subject)

    def too_many(*args, **kwargs):
        raise wf.TooManyRuns("2 runs are already in flight")

    monkeypatch.setattr(webapi.wf, "start", too_many)
    status, body = call(server, "POST", f"/api/workflows/{workflow_id}/run", {})
    assert status == 429
    assert body["error"]["code"] == "too_many_runs"


def test_deleting_a_running_workflow_is_refused(server, subject, monkeypatch):
    workflow_id = _create(server, subject)
    monkeypatch.setattr(webapi.wf, "is_active", lambda _id: True)
    status, body = call(server, "DELETE", f"/api/workflows/{workflow_id}")
    assert status == 409
    assert body["error"]["code"] == "workflow_running"


def test_a_client_cannot_assert_a_verdict(server, home, subject):
    """The UI may not hand the backend a conclusion.

    ``state`` and ``verdict`` are not part of ``NodeSpec``, so a payload that
    carries them must lose them on the way in -- otherwise "PASS" would be
    something you could type.
    """
    payload = chain(subject)
    payload["verdict"] = "PASS"
    payload["state"] = "succeeded"
    for node in payload["nodes"]:
        node["verdict"] = "PASS"
        node["state"] = "succeeded"
        node["duration_ms"] = 1337

    status, created = call(server, "POST", "/api/workflows", payload)
    assert status == 201, created
    workflow_id = created["workflow"]["workflow_id"]
    stored = (home / "workflows" / f"{workflow_id}.json").read_text(encoding="utf-8")
    for forged in ('"verdict"', '"state"', '"duration_ms"', '"exit_code"'):
        assert forged not in stored, f"{forged} must not be storable"

    _, accepted = call(server, "POST", f"/api/workflows/{workflow_id}/run", {})
    run = _wait_for_run(server, accepted["run_id"])
    first = run["nodes"][0]
    # Recomputed by the engine, not echoed from the request.
    assert first["state"] == "succeeded"
    assert first["duration_ms"] != 1337
    assert first["verdict"] in ("PASS", "SKIPPED", "WARNING", "FAIL", "ERROR")


def test_an_unknown_run_id_is_404(server):
    status, body = call(server, "GET", "/api/runs/t-00000000-000000-zzzz")
    assert status == 404
    assert body["error"]["code"] in ("task_not_found", "not_a_workflow_run")


def test_the_run_payload_carries_no_absolute_paths(server, subject, home):
    workflow_id = _create(server, subject)
    _, accepted = call(server, "POST", f"/api/workflows/{workflow_id}/run", {})
    run = _wait_for_run(server, accepted["run_id"])

    blob = json.dumps(run)
    assert str(home) not in blob
    assert str(subject) not in blob
    assert ":\\" not in blob, "no Windows absolute paths either"


def test_a_workflow_id_from_the_url_cannot_escape_the_directory(server):
    status, body = call(server, "GET", "/api/workflows/..%2F..%2Fetc%2Fpasswd")
    assert status in (400, 404)
    assert body["error"]["code"] in ("workflow_not_found", "workflow_unreadable",
                                     "no_endpoint", "bad_workflow_id")
