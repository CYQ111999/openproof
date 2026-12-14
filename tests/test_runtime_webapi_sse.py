"""SSE over the real workbench server: frames, Last-Event-ID, replay, guards."""

from __future__ import annotations

import http.client
import json
import threading

import pytest

from openproof.runtime import events as bus
from openproof.runtime import webapi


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


def _connect(server, path, headers=None):
    host, port = server.server_address[:2]
    conn = http.client.HTTPConnection(host, port, timeout=10)
    conn.request("GET", path, headers=headers or {})
    return conn, conn.getresponse()


def _frame(response):
    """Read one SSE frame, skipping heartbeat comments."""
    fields = {}
    while True:
        line = response.readline().decode("utf-8", "replace").rstrip("\r\n")
        if not line:
            if fields:
                return fields
            continue
        if line.startswith(":"):
            continue
        if ":" in line:
            key, value = line.split(":", 1)
            fields[key.strip()] = value.strip()


def test_stream_sends_persisted_events_as_sse_frames(home, server):
    first = bus.publish(home, "task.created", task_id="t-1", payload={"n": 1})
    second = bus.publish(home, "task.started", task_id="t-1", payload={"n": 2})
    conn, response = _connect(server, "/api/events?after=0")
    try:
        assert response.status == 200
        assert response.getheader("Content-Type").startswith("text/event-stream")
        a, b = _frame(response), _frame(response)
        assert (int(a["id"]), int(b["id"])) == (first["sequence"], second["sequence"])
        assert a["event"] == "task.created"
        assert b["event"] == "task.started"
        assert json.loads(a["data"])["event_id"] == first["event_id"]
    finally:
        conn.close()


def test_last_event_id_resumes_after_a_disconnect(home, server):
    old = bus.publish(home, "task.created", task_id="t-1", payload={"n": 1})
    conn, response = _connect(server, "/api/events",
                              {"Last-Event-ID": str(old["sequence"])})
    try:
        assert response.status == 200
        new = bus.publish(home, "task.completed", task_id="t-1", payload={"n": 2})
        frame = _frame(response)
        assert int(frame["id"]) == new["sequence"]
        assert json.loads(frame["data"])["event_id"] == new["event_id"]
    finally:
        conn.close()


def test_task_filter_and_json_replay(home, server):
    a = bus.publish(home, "task.created", task_id="t-1", payload={"n": 1})
    b = bus.publish(home, "task.created", task_id="t-2", payload={"n": 2})
    conn, response = _connect(server, "/api/events?task_id=t-2&after=0")
    try:
        frame = _frame(response)
        assert json.loads(frame["data"])["event_id"] == b["event_id"]
    finally:
        conn.close()

    host, port = server.server_address[:2]
    connection = http.client.HTTPConnection(host, port, timeout=10)
    connection.request("GET", f"/api/events/replay?after={a['sequence']}")
    reply = connection.getresponse()
    payload = json.loads(reply.read())
    connection.close()
    assert reply.status == 200
    assert [e["event_id"] for e in payload["events"]] == [b["event_id"]]
    assert payload["next_after"] == b["sequence"]


def test_cursor_endpoint_reports_the_global_position(home, server):
    bus.publish(home, "task.created", task_id="t-1")
    bus.publish(home, "task.started", task_id="t-1")
    host, port = server.server_address[:2]
    connection = http.client.HTTPConnection(host, port, timeout=10)
    connection.request("GET", "/api/events/cursor")
    reply = connection.getresponse()
    payload = json.loads(reply.read())
    connection.close()
    assert reply.status == 200
    assert payload["sequence"] == bus.current_sequence(home) == 2


def test_stream_rejects_a_foreign_host(home, server):
    conn, response = _connect(server, "/api/events",
                              {"Host": "evil.example"})
    try:
        assert response.status == 403
        assert json.loads(response.read())["error"]["code"] == "host_not_allowed"
    finally:
        conn.close()


def test_stream_count_is_bounded(home, server):
    for _ in range(webapi.SSE_MAX_CONNECTIONS):
        assert server.sse_acquire()
    conn, response = _connect(server, "/api/events?after=0")
    try:
        assert response.status == 429
    finally:
        conn.close()
    for _ in range(webapi.SSE_MAX_CONNECTIONS):
        server.sse_release()
