"""A-class external tools: isolated-venv subprocess capability adapters.

Contract tests always run (no external dependency). Real end-to-end tests probe
the venv with ``health()`` and skip with the *real* reason when the tool is not
installed -- a missing tool is never dressed up as a passing capability. When a
venv is present, each test feeds a real small sample to the real tool through
the existing ``CapabilityAdapter.invoke`` -> ``adapter.invoke`` subprocess path
and asserts on the real output file + envelope.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from openproof.runtime import adapters as adapter_mod
from openproof.runtime import external_tools as ex
from openproof.runtime.manifest import validate_manifest

PARAMS = [
    (ex.DoclingAdapter, "docling.parse", "parse", "docling"),
    (ex.MarkItDownAdapter, "markitdown.convert", "convert", "markitdown"),
    (ex.DuckDBAdapter, "duckdb.query", "query", "duckdb"),
]

# Batch 2: Playwright + Semgrep + two MCP servers (same seam, new adapters).
PARAMS2 = [
    (ex.PlaywrightAdapter, "playwright.render", "render", "playwright"),
    (ex.SemgrepAdapter, "semgrep.scan", "scan", "semgrep"),
    (ex.PlaywrightMcpAdapter, "playwright_mcp.session", "session", "playwright_mcp"),
    (ex.ChromeDevToolsMcpAdapter, "chrome_devtools_mcp.session", "session",
     "chrome_devtools_mcp"),
]


@pytest.fixture()
def home(tmp_path, monkeypatch):
    root = tmp_path / "home"
    root.mkdir()
    monkeypatch.setenv("OPENPROOF_HOME", str(root))
    monkeypatch.delenv("OPENPROOF_MODULES_DIR", raising=False)
    return root


# ---------------------------------------------------------------------------
# contract (always runs; zero dependency)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("cls,mid,cap,tool", PARAMS)
def test_external_adapter_honours_contract(cls, mid, cap, tool):
    a = cls()
    d = a.describe()
    assert d.schema == adapter_mod.ADAPTER_CONTRACT_SCHEMA
    assert d.origin == "builtin" and d.design_state is False
    assert d.transports == ("subprocess",)
    manifests = a.discover()
    assert isinstance(manifests, tuple) and len(manifests) == 1
    m = manifests[0]
    assert m.id == mid and validate_manifest(m) == []
    assert m.runtime["kind"] == "python" and m.runtime["portable"] is False
    assert cap in {c.name for c in m.capabilities}
    compile(a._wrapper_source(), tool + "/wrapper.py", "exec")
    h = a.health()
    assert isinstance(h.healthy, bool) and h.detail and h.design_state is False


def test_external_adapter_missing_venv_reports_unhealthy(tmp_path):
    a = ex.DuckDBAdapter(tools_root_override=tmp_path / "no-such-root")
    h = a.health()
    assert h.healthy is False
    assert "interpreter missing" in h.detail
    assert h.design_state is False


def test_external_manifest_discovered_by_existing_registry(home):
    for cls, *_ in PARAMS:
        cls().materialize(home / "modules")
    from openproof.runtime import registry

    by_id = {e.id: e for e in registry.discover(root=home)}
    for _, mid, cap, _ in PARAMS:
        assert mid in by_id and by_id[mid].healthy, (mid, by_id[mid].problems)
        assert cap in {c.name for c in by_id[mid].manifest.capabilities}


def test_external_invoker_uses_existing_subprocess_transport(home, tmp_path,
                                                             monkeypatch):
    # A nonexistent interpreter must surface as a real failed subprocess, not
    # a fabricated PASS. The manifest's runtime.executable is patched via env.
    monkeypatch.setenv(ex.ENV_TOOLS_ROOT, str(tmp_path / "missing-root"))
    a = ex.DuckDBAdapter()
    module_dirs = a.materialize(home / "modules")
    assert module_dirs and (module_dirs[0] / "wrapper.py").is_file()
    sample = tmp_path / "data.csv"
    sample.write_text("a,b\n1,2\n", encoding="utf-8")
    outcome = a.invoke("query", {}, run_dir=tmp_path / "run", subject=sample)
    assert outcome.design_state is False
    assert outcome.result.transport == "subprocess"
    assert outcome.result.exit_code != 0


# ---------------------------------------------------------------------------
# real end-to-end: only when the isolated venv actually has the tool
# ---------------------------------------------------------------------------


def _env_or_skip(cls):
    a = cls()
    h = a.health()
    if not h.healthy:
        pytest.skip("isolated venv tool unavailable: " + h.detail)
    return a


def _make_sample(kind: str, directory: Path) -> Path:
    if kind == "docling":
        p = directory / "sample.html"
        p.write_text(
            "<html><head><title>OpenProof A-class sample</title></head>"
            "<body><h1>Docling real parse sample</h1>"
            "<p>Isolated venv subprocess parses this document.</p></body></html>",
            encoding="utf-8",
        )
        return p
    if kind == "markitdown":
        p = directory / "sample.html"
        p.write_text(
            "<html><body><h2>MarkItDown real conversion</h2>"
            "<p>Converted from HTML to Markdown by an isolated venv.</p>"
            "</body></html>",
            encoding="utf-8",
        )
        return p
    if kind == "playwright":
        p = directory / "sample.html"
        p.write_text(
            "<html><head><title>Playwright real render</title></head>"
            "<body><h1>OpenProof headless render sample</h1>"
            "<p>Rendered by an isolated venv subprocess.</p></body></html>",
            encoding="utf-8",
        )
        return p
    if kind == "semgrep":
        p = directory / "sample.py"
        p.write_text(
            "def risky(value):\n    return eval(value)\n",
            encoding="utf-8",
        )
        return p
    if kind in ("playwright_mcp", "chrome_devtools_mcp"):
        p = directory / "subject.txt"
        p.write_text("MCP handshake probe subject (read-only)\n", encoding="utf-8")
        return p
    p = directory / "sample.csv"
    p.write_text("name,score\nalpha,10\nbeta,20\ngamma,30\n", encoding="utf-8")
    return p


@pytest.mark.parametrize("cls,mid,cap,tool", PARAMS)
def test_external_tool_real_e2e(cls, mid, cap, tool, home, tmp_path):
    a = _env_or_skip(cls)
    written = a.materialize(home / "modules")
    assert written and (written[0] / "openproof.module.json").is_file()
    sample = _make_sample(tool, tmp_path)
    run_dir = tmp_path / ("run-" + tool)
    outcome = a.invoke(cap, {}, run_dir=run_dir, subject=sample)

    assert outcome.result.exit_code == 0, (outcome.result.stdout[:800],)
    assert outcome.result.transport == "subprocess"
    envelope = outcome.envelope
    assert envelope is not None, outcome.result.stdout[:800]
    assert envelope["schema"] == "openproof-adapter/1"
    assert envelope["module_id"] == mid
    assert envelope["capability"] == cap
    assert envelope["status"] == "PASS"
    assert envelope["metrics"] and envelope["evidence"]

    if tool == "docling":
        md = (run_dir / "document.md").read_text(encoding="utf-8")
        assert "Docling real parse sample" in md
        data = json.loads((run_dir / "document.json").read_text(encoding="utf-8"))
        assert isinstance(data, dict) and data
    elif tool == "markitdown":
        md = (run_dir / "converted.md").read_text(encoding="utf-8")
        assert md.strip() and "MarkItDown real conversion" in md
    else:
        result = json.loads((run_dir / "query_result.json").read_text(encoding="utf-8"))
        assert result["rows"] == 3 and "score" in result["columns"]


@pytest.mark.parametrize("cls,mid,cap,tool", PARAMS)
def test_external_tool_real_failure_is_error_not_fake_pass(cls, mid, cap, tool,
                                                            home, tmp_path):
    a = _env_or_skip(cls)
    a.materialize(home / "modules")
    missing = tmp_path / "does-not-exist.bin"
    run_dir = tmp_path / ("fail-" + tool)
    outcome = a.invoke(cap, {}, run_dir=run_dir, subject=missing)
    assert outcome.result.exit_code != 0
    envelope = outcome.envelope
    assert envelope is not None and envelope["status"] == "ERROR"
    assert envelope["error"] and envelope["rows"] == []


# ---------------------------------------------------------------------------
# batch 2 (Playwright / Semgrep / two MCP servers)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("cls,mid,cap,tool", PARAMS2)
def test_external_batch2_honours_contract(cls, mid, cap, tool):
    a = cls()
    d = a.describe()
    assert d.schema == adapter_mod.ADAPTER_CONTRACT_SCHEMA
    assert d.origin == "builtin" and d.design_state is False
    assert d.transports == ("subprocess",)
    manifests = a.discover()
    assert isinstance(manifests, tuple) and len(manifests) == 1
    m = manifests[0]
    assert m.id == mid and validate_manifest(m) == []
    assert cap in {c.name for c in m.capabilities}
    compile(a._wrapper_source(), tool + "/wrapper.py", "exec")
    h = a.health()
    assert isinstance(h.healthy, bool) and h.detail and h.design_state is False


@pytest.mark.parametrize("cls,mid,cap,tool", PARAMS2)
def test_external_batch2_real_e2e(cls, mid, cap, tool, home, tmp_path):
    a = _env_or_skip(cls)  # health true only if the real tool is installed
    written = a.materialize(home / "modules")
    assert written and (written[0] / "openproof.module.json").is_file()
    sample = _make_sample(tool, tmp_path)
    run_dir = tmp_path / ("run-" + tool)
    outcome = a.invoke(cap, {}, run_dir=run_dir, subject=sample)

    assert outcome.result.exit_code == 0, (outcome.result.stdout[:800],)
    assert outcome.result.transport == "subprocess"
    envelope = outcome.envelope
    assert envelope is not None, outcome.result.stdout[:800]
    assert envelope["schema"] == "openproof-adapter/1"
    assert envelope["module_id"] == mid
    assert envelope["capability"] == cap
    assert envelope["status"] == "PASS"
    assert envelope["metrics"] and envelope["evidence"]

    if tool == "playwright":
        data = json.loads((run_dir / "page.json").read_text(encoding="utf-8"))
        assert data["title"] == "Playwright real render"
        assert "OpenProof headless render sample" in data["text"]
    elif tool == "semgrep":
        data = json.loads((run_dir / "findings.json").read_text(encoding="utf-8"))
        assert isinstance(data.get("results"), list)
        assert any("eval" in (r.get("extra", {}).get("message", "")).lower()
                   or r.get("check_id") for r in data["results"])
    else:  # MCP servers: real handshake listed tools
        data = json.loads((run_dir / "mcp_session.json").read_text(encoding="utf-8"))
        assert isinstance(data.get("tools"), list) and data["tools"]
        assert all(t.get("name") for t in data["tools"])


@pytest.mark.parametrize("cls,mid,cap,tool", PARAMS2)
def test_external_batch2_real_failure_is_error_not_fake_pass(cls, mid, cap, tool,
                                                              home, tmp_path):
    a = _env_or_skip(cls)
    a.materialize(home / "modules")
    missing = tmp_path / "does-not-exist.bin"
    run_dir = tmp_path / ("fail-" + tool)
    outcome = a.invoke(cap, {}, run_dir=run_dir, subject=missing)
    assert outcome.result.exit_code != 0
    envelope = outcome.envelope
    assert envelope is not None and envelope["status"] == "ERROR"
    assert envelope["error"] and envelope["rows"] == []
