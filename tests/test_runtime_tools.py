"""External-process and HTTP nodes: real calls, strict boundaries."""

from __future__ import annotations

import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from _runtime_helpers import write_module

from openproof.runtime import adapter, events as bus, manifest as manifest_mod
from openproof.runtime import runner, workflow as wf


@pytest.fixture()
def home(tmp_path, monkeypatch):
    root = tmp_path / "home"
    root.mkdir()
    monkeypatch.setenv("OPENPROOF_HOME", str(root))
    monkeypatch.delenv("OPENPROOF_MODULES_DIR", raising=False)
    return root


def envelope(module_id: str, capability: str, summary: str,
             namespace: str = "ext.demo.http") -> str:
    return json.dumps({
        "schema": "openproof-adapter/1", "module_id": module_id,
        "capability": capability, "transport": "subprocess", "status": "PASS",
        "rows": [{"key": f"{namespace}.result", "title": "Result", "status": "PASS",
                  "count": 1, "summary": summary, "items": []}],
        "metrics": {}, "evidence": [], "error": None, "notes": [],
    })


def test_external_process_arguments_are_bound_safely(home, tmp_path):
    directory = write_module(
        tmp_path / "mods" / "demo.args", id="demo.args",
        checks_namespace="ext.demo.args",
        capabilities=[{
            "name": "run", "transport": "subprocess", "argument_names": ["text"],
            "command": ["{runtime.executable}", "{module.dir}/adapter.py", "{arg.text}"],
            "timeout_s": 30,
        }],
    )
    (directory / "adapter.py").write_text(
        "import json,sys\n"
        "print(json.dumps({'schema':'openproof-adapter/1','module_id':'demo.args',"
        "'capability':'run','status':'PASS','rows':[{'key':'ext.demo.args.value',"
        "'title':'Value','status':'PASS','count':1,'summary':sys.argv[1],'items':[]}],"
        "'metrics':{},'evidence':[],'error':None,'notes':[]}))\n",
        encoding="utf-8",
    )
    subject = tmp_path / "subject"
    subject.mkdir()
    value = "hello world; echo PWNED"
    outcome = runner.run_capability(
        module_id="demo.args", capability="run", subject=subject, root=home,
        extra_dirs=(directory.parent,), arguments={"text": value})
    assert outcome.task.state == "succeeded"
    assert outcome.envelope.rows[0].summary == value
    assert not list(tmp_path.glob("PWNED")), "shell injection happened"


def test_undeclared_argument_is_refused_by_adapter(home, tmp_path):
    directory = write_module(
        tmp_path / "mods" / "demo.args2", id="demo.args2",
        checks_namespace="ext.demo.args2",
        capabilities=[{
            "name": "run", "transport": "subprocess",
            "command": ["{runtime.executable}", "{module.dir}/adapter.py", "{arg.text}"],
            "timeout_s": 30,
        }],
    )
    entry = manifest_mod.load_manifest(directory / "openproof.module.json")
    problems = manifest_mod.validate_manifest(entry)
    assert any("argument_names" in p for p in problems)


class _EchoHandler(BaseHTTPRequestHandler):
    seen_headers = []
    seen_bodies = []

    def do_POST(self):  # noqa: N802
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length).decode("utf-8", "replace")
        _EchoHandler.seen_bodies.append(body)
        _EchoHandler.seen_headers.append(self.headers.get("Authorization") or "")
        payload = envelope("demo.http", "call", f"got {self.headers.get('Authorization')}")
        raw = payload.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, *_args):
        pass


@pytest.fixture()
def http_server():
    _EchoHandler.seen_headers = []
    _EchoHandler.seen_bodies = []
    server = ThreadingHTTPServer(("127.0.0.1", 0), _EchoHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_http_node_really_calls_and_redacts_secrets(home, tmp_path, http_server,
                                                    monkeypatch):
    port = http_server.server_address[1]
    token = "sk-live-abcdefghijklmnopqrst"
    monkeypatch.setenv("OP_TEST_TOKEN", token)
    directory = write_module(
        tmp_path / "mods" / "demo.http", id="demo.http",
        checks_namespace="ext.demo.http",
        capabilities=[{
            "name": "call", "transport": "http",
            "url": f"http://127.0.0.1:{port}/echo", "http_method": "POST",
            "http_headers": ["authorization"], "argument_names": ["q"],
            "network_hosts": [f"127.0.0.1:{port}"], "timeout_s": 10,
        }],
    )
    subject = tmp_path / "subject"
    subject.mkdir()
    (subject / "app.py").write_text("print('x')\n", encoding="utf-8")
    spec = wf.parse_spec({
        "name": "http chain", "subject": str(subject),
        "nodes": [{
            "id": "n1", "module_id": "demo.http", "capability": "call",
            "config": {"arguments": {"q": "probe"},
                       "headers": {"Authorization": "$OP_TEST_TOKEN"}},
        }],
        "edges": [],
    })
    problems = wf.validate(spec, root=home, extra_dirs=(directory.parent,))
    assert problems == [], [p.message for p in problems]
    run = wf.run_workflow(wf.save(spec, root=home, extra_dirs=(directory.parent,)),
                          root=home, extra_dirs=(directory.parent,))
    assert run.state == "succeeded"
    assert run.verdict == "PASS", run.nodes[0].error or run.nodes[0].reason
    assert _EchoHandler.seen_headers == [token]
    assert json.loads(_EchoHandler.seen_bodies[0])["q"] == "probe"

    node = run.nodes[0]
    blob = "\n".join(
        p.read_text(encoding="utf-8", errors="replace")
        for p in (home.rglob(node.task_id + "/task.json"))
    )
    assert token not in blob
    for event in bus.query(home, limit=None):
        assert token not in json.dumps(event, ensure_ascii=False)
    result_files = list(home.rglob(node.task_id + "/runs/*/result.json"))
    assert result_files
    assert token not in result_files[0].read_text(encoding="utf-8")


def test_http_node_refuses_an_undeclared_host(home, tmp_path, http_server):
    port = http_server.server_address[1]
    entry = manifest_mod.load_manifest(write_module(
        tmp_path / "mods" / "demo.ssrf", id="demo.ssrf",
        checks_namespace="ext.demo.ssrf",
        capabilities=[{
            "name": "call", "transport": "http",
            "url": f"http://127.0.0.1:{port}/echo", "http_method": "POST",
            "network_hosts": ["example.org"], "timeout_s": 10,
        }],
    ) / "openproof.module.json")
    cap = entry.capability("call")
    inv = adapter.build_invocation(cap, entry, inputs={}, outputs={},
                                   run_dir=tmp_path / "run")
    with pytest.raises(adapter.AdapterError) as exc:
        adapter.invoke_http(inv, {}, cap)
    assert "not declared in network_hosts" in str(exc.value)


def test_workflow_config_rejects_undeclared_values(home, tmp_path):
    directory = write_module(
        tmp_path / "mods" / "demo.strict", id="demo.strict",
        checks_namespace="ext.demo.strict",
        capabilities=[{
            "name": "run", "transport": "subprocess", "argument_names": ["safe"],
            "command": ["{runtime.executable}", "-c", "print(1)"], "timeout_s": 5,
        }],
    )
    subject = tmp_path / "subject"
    subject.mkdir()
    payload = {
        "name": "strict", "subject": str(subject),
        "nodes": [{
            "id": "n1", "module_id": "demo.strict", "capability": "run",
            "config": {"arguments": {"unsafe": "x"}, "timeout_s": 99,
                       "headers": {"authorization": "$TOKEN"}},
        }], "edges": [],
    }
    problems = wf.validate(wf.parse_spec(payload), root=home,
                           extra_dirs=(directory.parent,))
    codes = {p.code for p in problems}
    assert {"W-17", "W-19", "W-20"} <= codes
