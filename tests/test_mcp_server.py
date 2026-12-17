"""Real stdio-interaction tests for the OpenProof capability MCP layer.

The wire is exercised the way an AI client uses it: newline-delimited JSON-RPC
frames written to a subprocess' stdin, responses read from stdout.  A second
set of in-process tests drives :func:`serve_stdio` with StringIO so we can
assert the exact bytes on each stream, including the stdout-purity rule that
matters for the ``_ensure_utf8_output`` boundary left by the CLI UTF-8 fix.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

import pytest

from openproof import mcp_protocol as protocol
from openproof.mcp_server import serve_stdio

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURE = REPO_ROOT / "fixtures" / "sample-project"
ENTRY = "openproof.mcp_server"


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------


def frame(request_id, method, params=None):
    item = {"jsonrpc": "2.0", "id": request_id, "method": method}
    if params is not None:
        item["params"] = params
    return item


def notify(method, params=None):
    item = {"jsonrpc": "2.0", "method": method}
    if params is not None:
        item["params"] = params
    return item


def stdio_roundtrip(requests):
    """Feed frames through a real ``python -m openproof.mcp_server`` process."""
    payload = "".join(json.dumps(item) + "\n" for item in requests)
    proc = subprocess.run(
        [sys.executable, "-m", ENTRY],
        input=payload.encode("utf-8"),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        cwd=str(REPO_ROOT),
        timeout=180,
    )
    lines = [line for line in proc.stdout.decode("utf-8").splitlines() if line.strip()]
    responses = [json.loads(line) for line in lines]
    return proc, responses, proc.stderr.decode("utf-8")


def call_tool(name, arguments):
    result = protocol.dispatch(
        frame(1, "tools/call", {"name": name, "arguments": arguments}))
    return result["result"]


# ---------------------------------------------------------------------------
# 1. handshake / method surface
# ---------------------------------------------------------------------------


def test_initialize_declares_real_capabilities():
    result = protocol.dispatch(frame("a", "initialize", {}))["result"]
    assert result["protocolVersion"] == protocol.MCP_PROTOCOL_VERSION
    assert result["capabilities"] == {"tools": {"listChanged": False}}
    assert result["serverInfo"]["name"] == protocol.SERVER_NAME
    assert result["serverInfo"]["version"]
    # No fabricated capabilities.
    assert "sampling" not in result["capabilities"]
    assert "prompts" not in result["capabilities"]


def test_protocol_version_is_a_single_constant():
    # Every initialize frame uses the one central constant, so an upgrade is
    # a single-line change.
    assert isinstance(protocol.MCP_PROTOCOL_VERSION, str)
    result = protocol.dispatch(frame(1, "initialize", {}))["result"]
    assert result["protocolVersion"] is protocol.MCP_PROTOCOL_VERSION


def test_notifications_get_no_response():
    assert protocol.dispatch(notify("notifications/initialized")) is None
    assert protocol.dispatch(frame(1, "ping"))["result"] == {}


def test_unknown_method_is_json_rpc_error():
    response = protocol.dispatch(frame(7, "no/such/method"))
    assert response["id"] == 7
    assert response["error"]["code"] == -32601


# ---------------------------------------------------------------------------
# 2. tools/list -- stable schemas
# ---------------------------------------------------------------------------


def test_tools_list_has_stable_schemas():
    tools = protocol.dispatch(frame(2, "tools/list"))["result"]["tools"]
    names = [tool["name"] for tool in tools]
    # Deterministic order: two calls return the identical list.
    again = protocol.dispatch(frame(2, "tools/list"))["result"]["tools"]
    assert names == [t["name"] for t in again]
    assert set(names) == {
        "openproof_scan", "openproof_explain", "openproof_sarif",
        "openproof_batch", "openproof_history_record",
        "openproof_history_aggregate",
    }
    for tool in tools:
        assert tool["description"]
        schema = tool["inputSchema"]
        assert schema["type"] == "object"
        assert schema.get("additionalProperties") is False
        assert isinstance(schema.get("properties"), dict)


def test_scan_schema_declares_fail_on_enum_and_no_include_path():
    tools = {t["name"]: t for t in protocol.tool_definitions()}
    scan = tools["openproof_scan"]["inputSchema"]
    assert scan["required"] == ["path"]
    assert "enum" in scan["properties"]["fail_on"]
    assert "include_path" not in scan["properties"]


# ---------------------------------------------------------------------------
# 3. tools/call -- each tool against real scan data
# ---------------------------------------------------------------------------


@pytest.mark.skipif(not FIXTURE.exists(), reason="fixture project not present")
def test_scan_tool_returns_redacted_structured_document():
    result = call_tool("openproof_scan", {"path": str(FIXTURE)})
    assert result["isError"] is False
    document = result["structuredContent"]
    assert document["schema_version"] == "1.0"
    assert document["project_path"] == "<redacted-project-path>"
    assert document["gate"]["label"] in ("ALLOW", "BLOCK", "INCOMPLETE")
    # Mirrors tool text with structured data.
    assert json.loads(result["content"][0]["text"])["schema_version"] == "1.0"
    blob = json.dumps(document)
    assert "AKIAIOSFODNN7EXAMPLE" not in blob
    assert str(REPO_ROOT).replace("\\", "/") not in blob.replace("\\", "/")


@pytest.mark.skipif(not FIXTURE.exists(), reason="fixture project not present")
def test_explain_tool_explains_real_findings():
    result = call_tool("openproof_explain", {"path": str(FIXTURE)})
    assert result["isError"] is False
    document = result["structuredContent"]
    assert document["schema"] == "openproof.explain/1.0"
    assert "findings" in document and "gate" in document
    blob = json.dumps(document)
    assert "AKIAIOSFODNN7EXAMPLE" not in blob


@pytest.mark.skipif(not FIXTURE.exists(), reason="fixture project not present")
def test_sarif_tool_matches_cli_schema():
    result = call_tool("openproof_sarif", {"path": str(FIXTURE)})
    assert result["isError"] is False
    document = result["structuredContent"]
    assert document["version"] == "2.1.0"
    assert set(document) == {"$schema", "version", "runs"}
    assert document["runs"][0]["tool"]["driver"]["name"] == "OpenProof"


@pytest.mark.skipif(not FIXTURE.exists(), reason="fixture project not present")
def test_batch_tool_returns_deterministic_summary():
    result = call_tool("openproof_batch", {"paths": [str(FIXTURE)], "workers": 1})
    assert result["isError"] is False
    document = result["structuredContent"]
    assert document["schema"] == "openproof.batch/1.0"
    assert document["summary"]["targets"] == 1
    assert document["summary"]["scanned"] + document["summary"]["errors"] == 1


def test_history_record_then_aggregate():
    with tempfile.TemporaryDirectory() as tmp:
        directory = Path(tmp)
        fixture = directory / "proj"
        fixture.mkdir(parents=True, exist_ok=True)
        (fixture / "config.yaml").write_text(
            'api_key: aB3dE5gH7jK9mN2pQ4sT6vX8yZ0\n', encoding="utf-8")
        # Produce a real scan JSON document to feed history record.
        scan = call_tool("openproof_scan", {"path": str(fixture)})
        report = directory / "report.json"
        report.write_text(scan["content"][0]["text"], encoding="utf-8")

        history_dir = directory / "history"
        recorded = call_tool("openproof_history_record", {
            "inputs": [str(report)], "history_dir": str(history_dir)})
        assert recorded["isError"] is False
        assert recorded["structuredContent"]["records_appended"] >= 1
        assert (history_dir / "records.jsonl").is_file()

        trends = call_tool("openproof_history_aggregate", {
            "history_dir": str(history_dir)})
        assert trends["isError"] is False
        assert trends["structuredContent"]["schema"] == "openproof.trends/1.0"


# ---------------------------------------------------------------------------
# 4. errors -- isError with stable error_type, never a fake PASS
# ---------------------------------------------------------------------------


def test_invalid_arguments():
    result = call_tool("openproof_scan", {"path": str(FIXTURE), "fail_on": "bogus"})
    assert result["isError"] is True
    assert result["structuredContent"]["error_type"] == "invalid-arguments"


def test_missing_required_argument():
    result = call_tool("openproof_scan", {})
    assert result["isError"] is True
    assert result["structuredContent"]["error_type"] == "invalid-arguments"


def test_invalid_path_is_error_not_clean_scan():
    result = call_tool("openproof_scan", {"path": "D:/does/not/exist/at/all"})
    assert result["isError"] is True
    assert result["structuredContent"]["error_type"] == "invalid-path"


def test_unknown_tool():
    result = call_tool("no_such_tool", {})
    assert result["isError"] is True
    assert result["structuredContent"]["error_type"] == "unknown-tool"


def test_include_path_argument_is_rejected():
    result = call_tool("openproof_scan", {"path": str(FIXTURE),
                                          "include_path": True})
    assert result["isError"] is True
    assert result["structuredContent"]["error_type"] == "invalid-arguments"


def test_malformed_jsonrpc_frame():
    response = protocol.dispatch({"jsonrpc": "1.0", "method": "initialize"})
    assert response["error"]["code"] == -32600
    assert protocol.dispatch(frame(1, "tools/call", {}))["error"]["code"] == -32602


# ---------------------------------------------------------------------------
# 5. real stdio interaction -- stdout purity, batches, concurrency
# ---------------------------------------------------------------------------


@pytest.mark.skipif(not FIXTURE.exists(), reason="fixture project not present")
def test_real_stdio_handshake_and_call():
    requests = [
        frame(1, "initialize", {}),
        notify("notifications/initialized"),
        frame(2, "tools/list"),
        frame(3, "tools/call", {"name": "openproof_scan",
                                "arguments": {"path": str(FIXTURE)}}),
    ]
    proc, responses, stderr = stdio_roundtrip(requests)
    assert proc.returncode == 0
    assert [r.get("id") for r in responses] == [1, 2, 3]
    assert responses[0]["result"]["protocolVersion"] == protocol.MCP_PROTOCOL_VERSION
    assert len(responses[1]["result"]["tools"]) == 6
    assert responses[2]["result"]["isError"] is False
    # stdout is pure protocol data: every line is a JSON-RPC response.
    assert all(r.get("jsonrpc") == "2.0" for r in responses)
    # No diagnostics leaked onto stderr for a healthy session.
    assert stderr.strip() == ""


def test_real_stdio_malformed_input_does_not_kill_session():
    requests = [
        frame(1, "initialize", {}),
        frame(2, "ping"),
    ]
    payload = "{not json\n" + "".join(json.dumps(r) + "\n" for r in requests)
    proc = subprocess.run(
        [sys.executable, "-m", ENTRY], input=payload.encode("utf-8"),
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=str(REPO_ROOT),
        timeout=60,
    )
    responses = [json.loads(line) for line in proc.stdout.decode("utf-8").splitlines()
                 if line.strip()]
    assert proc.returncode == 0
    assert responses[0]["error"]["code"] == -32600  # malformed line
    assert responses[1]["result"]["protocolVersion"] == protocol.MCP_PROTOCOL_VERSION
    assert responses[2]["result"] == {}


def test_jsonrpc_batch_array():
    batch = [frame(1, "initialize", {}), notify("notifications/initialized"),
             frame(2, "ping")]
    response = protocol.dispatch(batch)
    assert isinstance(response, list)
    assert [r["id"] for r in response] == [1, 2]  # notification omitted


def test_empty_batch_is_error():
    assert protocol.dispatch([])["error"]["code"] == -32600


@pytest.mark.skipif(not FIXTURE.exists(), reason="fixture project not present")
def test_pipelined_requests_are_matched_by_id():
    # "Concurrent" from the client's view: many requests written before any
    # response is read.  stdio processes them in order and echoes each id.
    requests = [frame(i, "ping") for i in range(1, 21)]
    proc, responses, _ = stdio_roundtrip(requests)
    assert proc.returncode == 0
    assert [r["id"] for r in responses] == list(range(1, 21))


def test_stdout_purity_with_stringio_and_stray_print():
    # A reused library that prints during dispatch must go to stderr, never to
    # the protocol channel.  This is the _ensure_utf8_output boundary guard.
    import io
    original = protocol.invoke_tool

    def noisy(name, arguments):
        print("diagnostic that must not touch stdout")
        return original(name, arguments)

    protocol.invoke_tool = noisy
    try:
        # tools/call is the frame that reaches invoke_tool (ping bypasses it).
        call_frame = frame(1, "tools/call",
                           {"name": "openproof_scan",
                            "arguments": {"path": "D:/no/such/dir"}})
        stdin = io.StringIO(json.dumps(call_frame) + "\n")
        stdout, stderr = io.StringIO(), io.StringIO()
        serve_stdio(stdin, stdout, stderr)
    finally:
        protocol.invoke_tool = original

    lines = [line for line in stdout.getvalue().splitlines() if line.strip()]
    assert len(lines) == 1
    response = json.loads(lines[0])
    assert response["jsonrpc"] == "2.0" and response["id"] == 1
    assert response["result"]["isError"] is True  # invalid path, not a fake PASS
    assert stdout.getvalue().isascii()
    assert "diagnostic that must not touch stdout" in stderr.getvalue()


def test_stdout_bytes_are_ascii_even_with_unicode_paths():
    # The wire is ensure_ascii=True so cp1252 consoles cannot raise
    # UnicodeEncodeError -- no reconfigure needed, unlike the CLI.
    import io
    stdin = io.StringIO(json.dumps(frame(1, "initialize", {
        "clientInfo": {"name": "客户端测试", "version": "1.0"}})) + "\n")
    stdout, stderr = io.StringIO(), io.StringIO()
    serve_stdio(stdin, stdout, stderr)
    assert stdout.getvalue().isascii()
    json.loads(stdout.getvalue().strip())  # still valid JSON


def test_subprocess_does_not_import_cli_utf8_reconfigure():
    # The MCP entry point must be independent of the CLI main path. Check the
    # AST for real imports/calls (the docstring may name them for explanation).
    import ast
    source = (REPO_ROOT / "openproof" / "mcp_server.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            assert node.module != "cli", "MCP entry point must not import the CLI"
        if isinstance(node, ast.Attribute) and node.attr in (
                "main", "_ensure_utf8_output"):
            # No ``cli.main()`` / ``cli._ensure_utf8_output()`` call on any object.
            assert not (isinstance(node.value, ast.Name) and node.value.id == "cli")
