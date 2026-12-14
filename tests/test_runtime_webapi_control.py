"""HTTP execution-control endpoints: request, status, logs, guards."""

from __future__ import annotations

import json
import threading

import pytest

from openproof.runtime import webapi
from openproof.runtime.taskstore import (
    create_task,
    save_task,
    task_dir,
    workspace_dir,
)


@pytest.fixture()
def home(tmp_path, monkeypatch):
    root = tmp_path / "home"
    root.mkdir()
    monkeypatch.setenv("OPENPROOF_HOME", str(root))
    monkeypatch.delenv("OPENPROOF_MODULES_DIR", raising=False)
    return root


@pytest.fixture()
def server(home, monkeypatch, tmp_path):
    monkeypatch.setattr(webapi, "STATIC_ROOT", tmp_path / "static")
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


def call(server, method, path, body=None, *, headers=None, raw_body=None):
    import urllib.error
    import urllib.request

    host, port = server.server_address[:2]
    data = raw_body if raw_body is not None else (
        json.dumps(body or {}).encode("utf-8") if body is not None else None)
    request = urllib.request.Request(f"http://{host}:{port}{path}", data=data, method=method)
    if data is not None:
        request.add_header("Content-Type", "application/json")
    for key, value in (headers or {}).items():
        request.add_header(key, value)
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            payload = response.read()
            return response.status, json.loads(payload) if payload else None
    except urllib.error.HTTPError as exc:
        payload = exc.read()
        return exc.code, json.loads(payload) if payload else None


@pytest.fixture()
def queued(home, tmp_path):
    subject = tmp_path / "subject"
    subject.mkdir()
    record = create_task(module_id="demo.cancel", capability="scan",
                         subject={"kind": "repo", "locator": str(subject)}, inputs={})
    directory = task_dir(workspace_dir(str(subject), home), record.task_id)
    save_task(record, directory)
    return record, directory


def test_cancel_endpoint_records_intent_and_status(home, server, queued):
    record, directory = queued
    status, body = call(server, "POST", f"/api/tasks/{record.task_id}/cancel",
                        {"reason": "operator"})
    assert status == 202
    assert body["status"] == "requested"
    assert (directory / "cancel.requested").is_file()
    status, body = call(server, "POST", f"/api/tasks/{record.task_id}/cancel", {})
    assert status == 202 and body["status"] == "already_requested"
    status, state = call(server, "GET", f"/api/tasks/{record.task_id}/control")
    assert status == 200
    assert state["state"] == "queued"
    assert state["cancel_requested"] is True
    assert state["requested_at"]
    status, log = call(server, "GET", f"/api/tasks/{record.task_id}/log")
    assert status == 200 and log["log"] == ""


def test_cancel_of_a_terminal_task_is_409(home, server, queued):
    record, directory = queued
    save_task(record.replaced(state="succeeded", verdict="PASS", verdict_code=0),
              directory)
    status, body = call(server, "POST", f"/api/tasks/{record.task_id}/cancel", {})
    assert status == 409
    assert body["error"]["code"] == "cancel_unsupported"


def test_control_endpoints_are_not_reachable_cross_site(home, server, queued):
    record, _ = queued
    status, body = call(server, "POST", f"/api/tasks/{record.task_id}/cancel",
                        headers={"Content-Type": "application/x-www-form-urlencoded"},
                        raw_body=b"reason=x")
    assert status == 415
    assert body["error"]["code"] == "bad_content_type"
    status, body = call(server, "POST", f"/api/tasks/{record.task_id}/cancel",
                        headers={"Origin": "https://evil.example"})
    assert status == 403
    status, body = call(server, "GET", "/api/tasks/t-missing/control")
    assert status == 404
