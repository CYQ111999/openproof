"""A-class external analyzers: isolated-venv, subprocess-only capability adapters.

Why a separate module
---------------------
The core modules (``adapters``/``registry``/``manifest``/``adapter``/...) are
reused unchanged. This module only *adds* three :class:`CapabilityAdapter`
implementations that follow the same seam as ``adapters.LocalFileAdapter``:
``discover()`` returns a normal ``openproof.module/1`` manifest and
``materialize()`` writes it where ``registry.discover`` already looks. From
there the existing planner / runner / evidence path consumes them untouched.

Isolation contract
------------------
* Each tool lives in its own venv under ``OPENPROOF_EXTERNAL_TOOLS_ROOT``
  (generated-machine default: ``D:/workbuddy工作文档/openproof-venvs``).
* The venv interpreter is baked into the manifest as ``runtime.executable``;
  the generated-machine path is a real measured value and must be replaced on
  another machine (documented in the adoption register + guide).
* The third-party library is imported **only** by a wrapper script executed by
  the venv interpreter. Nothing in this module imports a tool library, so the
  OpenProof kernel keeps ``dependencies=[]``.
* A missing/broken venv is reported by ``health()`` as ``healthy=False`` with a
  real reason; it is never dressed up as an available capability. Tests that
  need the real tool skip with that reason instead of faking a PASS.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, Mapping, Optional, Tuple

from . import adapter as adapter_mod
from .adapters import (
    ADAPTER_CONTRACT_SCHEMA,
    AdapterDescription,
    AdapterError,
    AdapterHealth,
    CapabilityAdapter,
    InvokeOutcome,
)
from .manifest import (
    MANIFEST_SCHEMA,
    Capability,
    manifest_from_dict,
    validate_manifest,
)

#: Generated-machine root. Override with this env var on another machine.
ENV_TOOLS_ROOT = "OPENPROOF_EXTERNAL_TOOLS_ROOT"
DEFAULT_TOOLS_ROOT = "D:/workbuddy工作文档/openproof-venvs"


def tools_root() -> Path:
    raw = os.environ.get(ENV_TOOLS_ROOT) or DEFAULT_TOOLS_ROOT
    return Path(raw)


def venv_python(tool: str) -> Path:
    base = tools_root() / tool
    if os.name == "nt":
        return base / "Scripts" / "python.exe"
    return base / "bin" / "python"


def _hook_dir(tool: str) -> Path:
    """Local, D-drive model/cache directory kept beside the venv."""
    return tools_root() / (tool + "-cache")


# ---------------------------------------------------------------------------
# wrapper scripts: executed by the venv interpreter, never imported by the core
# ---------------------------------------------------------------------------


def _wrap_header(module_id: str, capability: str, cache_dir: str) -> str:
    return f'''\
"""Isolated wrapper for {module_id}.{capability}; runs under the tool venv."""
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

os.environ.setdefault("HF_HOME", {json.dumps(cache_dir)})
os.environ.setdefault("XDG_CACHE_HOME", {json.dumps(cache_dir)})

NAMESPACE = {json.dumps("ext." + module_id)}
MODULE_ID = {json.dumps(module_id)}
CAPABILITY = {json.dumps(capability)}


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def envelope(status, started, rows, metrics, evidence, error=None, notes=None):
    return {{
        "schema": "openproof-adapter/1",
        "module_id": MODULE_ID,
        "capability": CAPABILITY,
        "transport": "subprocess",
        "status": status,
        "started_at": started,
        "finished_at": now(),
        "duration_ms": int(max(0.0, (time.time() - STARTED) * 1000)),
        "exit_code": 0 if status == "PASS" else 2,
        "timed_out": False,
        "rows": rows,
        "metrics": metrics,
        "evidence": evidence,
        "error": error,
        "notes": notes or [],
    }}


STARTED = time.time()
'''


_DOCLING_BODY = '''\

def run(subject, run_dir):
    import hashlib
    from docling.document_converter import DocumentConverter

    converter = DocumentConverter()
    result = converter.convert(str(subject))
    document = result.document
    markdown = document.export_to_markdown()
    data = document.export_to_dict()
    if not markdown.strip():
        raise RuntimeError("docling returned empty markdown")
    md_path = run_dir / "document.md"
    json_path = run_dir / "document.json"
    md_path.write_text(markdown, encoding="utf-8")
    json_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    row = {
        "key": NAMESPACE + ".parse",
        "title": "Docling document parse",
        "status": "PASS",
        "count": len(markdown),
        "summary": "parsed %s into %d markdown chars" % (subject.name, len(markdown)),
        "items": [],
    }
    metrics = {
        "markdown_chars": len(markdown),
        "json_keys": len(data) if isinstance(data, dict) else 0,
        "sha256": hashlib.sha256(md_path.read_bytes()).hexdigest(),
    }
    evidence = [
        {"path": "document.md", "type": "markdown", "redacted": True},
        {"path": "document.json", "type": "json", "redacted": True},
    ]
    return [row], metrics, evidence


def main(argv):
    import os
    if len(argv) < 3:
        print(json.dumps({"error": "usage: wrapper.py <subject> <run_dir>"}))
        return 2
    subject = Path(argv[1])
    run_dir = Path(argv[2])
    run_dir.mkdir(parents=True, exist_ok=True)
    started = now()
    # transformers emits an informational PyTorch banner on fd 1 at import and
    # again at exit; Python-level redirect_stdout cannot trap the late one.
    # Point fd 1 at devnull for the whole run, then write the envelope directly
    # to the saved original descriptor so transport stdout is pure JSON.
    saved = os.dup(1)
    sink = os.open(os.devnull, os.O_WRONLY)
    os.dup2(sink, 1)
    os.dup2(sink, 2)
    try:
        rows, metrics, evidence = run(subject, run_dir)
        payload = envelope("PASS", started, rows, metrics, evidence)
    except Exception as exc:  # noqa: BLE001 - real failure, never a fake PASS
        payload = envelope(
            "ERROR", started, [], {}, [],
            error="%s: %s" % (type(exc).__name__, exc),
            notes=["docling not available or conversion failed"],
        )
    os.write(saved, (json.dumps(payload, ensure_ascii=False) + chr(10)).encode("utf-8"))
    os.close(saved)
    os.close(sink)
    return 0 if payload["status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
'''


_MARKITDOWN_BODY = '''\

def run(subject, run_dir):
    from markitdown import MarkItDown

    markdown = MarkItDown().convert(str(subject))
    text = getattr(markdown, "markdown", None) or getattr(markdown, "text_content", "")
    if not text or not text.strip():
        raise RuntimeError("markitdown returned empty markdown")
    out = run_dir / "converted.md"
    out.write_text(text, encoding="utf-8")
    row = {
        "key": NAMESPACE + ".convert",
        "title": "MarkItDown conversion",
        "status": "PASS",
        "count": len(text),
        "summary": "converted %s to %d markdown chars" % (subject.name, len(text)),
        "items": [],
    }
    metrics = {"markdown_chars": len(text),
               "sha256": __import__("hashlib").sha256(out.read_bytes()).hexdigest()}
    evidence = [{"path": "converted.md", "type": "markdown", "redacted": True}]
    return [row], metrics, evidence


def main(argv):
    if len(argv) < 3:
        print(json.dumps({"error": "usage: wrapper.py <subject> <run_dir>"}))
        return 2
    subject = Path(argv[1])
    run_dir = Path(argv[2])
    run_dir.mkdir(parents=True, exist_ok=True)
    started = now()
    try:
        rows, metrics, evidence = run(subject, run_dir)
        payload = envelope("PASS", started, rows, metrics, evidence)
    except Exception as exc:  # noqa: BLE001 - real failure, never a fake PASS
        payload = envelope(
            "ERROR", started, [], {}, [],
            error="%s: %s" % (type(exc).__name__, exc),
            notes=["markitdown not available or conversion failed"],
        )
    print(json.dumps(payload, ensure_ascii=False))
    return 0 if payload["status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
'''


_DUCKDB_BODY = '''\

def run(subject, run_dir):
    import duckdb

    con = duckdb.connect()
    rel = con.read_csv(str(subject))
    columns = rel.columns
    total = con.execute(
        "SELECT count(*) FROM read_csv_auto(?)", [str(subject)]
    ).fetchone()[0]
    if total is None or total < 1:
        raise RuntimeError("duckdb read zero rows")
    out = run_dir / "query_result.json"
    out.write_text(
        json.dumps({"columns": columns, "rows": int(total)}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    row = {
        "key": NAMESPACE + ".query",
        "title": "DuckDB CSV analytics",
        "status": "PASS",
        "count": int(total),
        "summary": "%d row(s), %d column(s) from %s" % (total, len(columns), subject.name),
        "items": [],
    }
    metrics = {"rows": int(total), "columns": len(columns),
               "sha256": __import__("hashlib").sha256(out.read_bytes()).hexdigest()}
    evidence = [{"path": "query_result.json", "type": "json", "redacted": True}]
    return [row], metrics, evidence


def main(argv):
    if len(argv) < 3:
        print(json.dumps({"error": "usage: wrapper.py <subject> <run_dir>"}))
        return 2
    subject = Path(argv[1])
    run_dir = Path(argv[2])
    run_dir.mkdir(parents=True, exist_ok=True)
    started = now()
    try:
        rows, metrics, evidence = run(subject, run_dir)
        payload = envelope("PASS", started, rows, metrics, evidence)
    except Exception as exc:  # noqa: BLE001 - real failure, never a fake PASS
        payload = envelope(
            "ERROR", started, [], {}, [],
            error="%s: %s" % (type(exc).__name__, exc),
            notes=["duckdb not available or query failed"],
        )
    print(json.dumps(payload, ensure_ascii=False))
    return 0 if payload["status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
'''


# Browser binary used by Playwright / chrome-devtools-mcp. Generated-machine
# measured path; override with OPENPROOF_CHROMIUM on another machine. We reuse
# the already-installed Chrome-for-Testing instead of downloading ~150 MB.
CHROMIUM_PATH = ("D:/workbuddy工作文档/_browsers/chromium-1255/"
                 "chrome-win64/chrome.exe")

# Node CLI entry points, installed by npm into each venv's node_modules with
# npm cache pinned to the D drive. Generated-machine paths; replace on another
# machine or reinstall with the documented npm command.
PLAYWRIGHT_MCP_CLI = ("D:/workbuddy工作文档/openproof-venvs/playwright-mcp/"
                      "node_modules/@playwright/mcp/cli.js")
CHROME_DEVTOOLS_MCP_CLI = ("D:/workbuddy工作文档/openproof-venvs/"
                           "chrome-devtools-mcp/node_modules/"
                           "chrome-devtools-mcp/out/Default/gen/src/bin/"
                           "chrome-devtools-mcp.js")


_PLAYWRIGHT_BODY = '''\

# Playwright's node package is already installed on this machine. The wrapper
# (running under its own venv interpreter) invokes it as a child process with a
# real headless Chrome; nothing is imported into the OpenProof kernel.
NODE_PLAYWRIGHT = os.environ.get(
    "OPENPROOF_NODE_MODULES",
    "D:/workbuddy工作文档/_node_modules/node_modules",
)

_JS_RENDER = r"""
const pw = require(process.argv[2] + "/playwright");
(async () => {
  const b = await pw.chromium.launch({headless: true, executablePath: process.argv[3]});
  try {
    const p = await b.newPage();
    await p.goto("file:///" + process.argv[4].replace(/\\\\/g, "/"));
    process.stdout.write(JSON.stringify({title: await p.title(), text: await p.locator("body").innerText()}));
  } finally { await b.close(); }
})().catch(e => { console.error(e.message); process.exit(2); });
"""


def run(subject, run_dir):
    import subprocess

    chrome = os.environ.get("OPENPROOF_CHROMIUM", "D:/workbuddy工作文档/_browsers/chromium-1255/chrome-win64/chrome.exe")
    if not Path(chrome).is_file():
        raise RuntimeError("chromium binary not found: " + chrome)
    if not (Path(NODE_PLAYWRIGHT) / "playwright").is_dir():
        raise RuntimeError("node playwright not found at " + NODE_PLAYWRIGHT)
    js = run_dir / "render.js"
    js.write_text(_JS_RENDER, encoding="utf-8")
    proc = subprocess.run(
        ["node", str(js), NODE_PLAYWRIGHT, chrome, str(Path(subject).resolve())],
        capture_output=True, text=True, timeout=120,
    )
    if proc.returncode != 0:
        raise RuntimeError("node playwright failed: " + proc.stderr[:200])
    data = json.loads(proc.stdout or "{}")
    title, text = data.get("title") or "", data.get("text") or ""
    if not text and not title:
        raise RuntimeError("playwright returned empty page")
    payload = {"title": title, "text": text, "url": Path(subject).name}
    out = run_dir / "page.json"
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    row = {
        "key": NAMESPACE + ".render",
        "title": "Playwright headless render",
        "status": "PASS",
        "count": len(text),
        "summary": "rendered %s: title=%r, %d text chars" % (subject.name, title, len(text)),
        "items": [],
    }
    metrics = {"title_chars": len(title), "text_chars": len(text),
               "sha256": __import__("hashlib").sha256(out.read_bytes()).hexdigest()}
    evidence = [{"path": "page.json", "type": "json", "redacted": True}]
    return [row], metrics, evidence


def main(argv):
    if len(argv) < 3:
        print(json.dumps({"error": "usage: wrapper.py <subject> <run_dir>"}))
        return 2
    subject = Path(argv[1]); run_dir = Path(argv[2]); run_dir.mkdir(parents=True, exist_ok=True)
    started = now()
    try:
        rows, metrics, evidence = run(subject, run_dir)
        payload = envelope("PASS", started, rows, metrics, evidence)
    except Exception as exc:  # noqa: BLE001 - real failure only
        payload = envelope("ERROR", started, [], {}, [],
                           error="%s: %s" % (type(exc).__name__, exc),
                           notes=["playwright not available or render failed"])
    print(json.dumps(payload, ensure_ascii=False))
    return 0 if payload["status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
'''


_SEMGREP_BODY = '''\

def run(subject, run_dir):
    import subprocess

    rule = run_dir / "rule.yml"
    rule.write_text(
        "rules:\\n"
        "  - id: openproof.demo-eval\\n"
        "    languages: [python]\\n"
        "    message: use of eval detected\\n"
        "    severity: WARNING\\n"
        "    pattern: eval(...)\\n",
        encoding="utf-8",
    )
    exe = Path(sys.executable).with_name("semgrep.exe" if os.name == "nt" else "semgrep")
    if not exe.is_file():
        raise RuntimeError("semgrep executable not found: " + str(exe))
    proc = subprocess.run(
        [str(exe), "scan", "--config", str(rule), "--json", "--quiet",
         "--metrics=off", str(subject)],
        capture_output=True, text=True, timeout=240,
    )
    if proc.returncode not in (0, 1):
        raise RuntimeError("semgrep exit %d: %s" % (proc.returncode, proc.stderr[:200]))
    data = json.loads(proc.stdout or "{}")
    results = data.get("results") or []
    out = run_dir / "findings.json"
    out.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    row = {
        "key": NAMESPACE + ".scan",
        "title": "Semgrep static scan",
        "status": "PASS",
        "count": len(results),
        "summary": "scanned %s: %d finding(s)" % (subject.name, len(results)),
        "items": [{"check_id": r.get("check_id"), "path": r.get("path")} for r in results[:20]],
    }
    metrics = {"findings": len(results),
               "sha256": __import__("hashlib").sha256(out.read_bytes()).hexdigest()}
    evidence = [{"path": "findings.json", "type": "json", "redacted": True}]
    return [row], metrics, evidence


def main(argv):
    if len(argv) < 3:
        print(json.dumps({"error": "usage: wrapper.py <subject> <run_dir>"}))
        return 2
    subject = Path(argv[1]); run_dir = Path(argv[2]); run_dir.mkdir(parents=True, exist_ok=True)
    started = now()
    try:
        rows, metrics, evidence = run(subject, run_dir)
        payload = envelope("PASS", started, rows, metrics, evidence)
    except Exception as exc:  # noqa: BLE001 - real failure only
        payload = envelope("ERROR", started, [], {}, [],
                           error="%s: %s" % (type(exc).__name__, exc),
                           notes=["semgrep not available or scan failed"])
    print(json.dumps(payload, ensure_ascii=False))
    return 0 if payload["status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
'''


def _mcp_body(cli_path: str, extra_args: str, chrome: bool = False) -> str:
    """Wrapper that starts an MCP server as a child and does a real read-only
    initialize + tools/list handshake using the same JSON-RPC frames as the
    kernel client (protocol idea reused, server code never copied)."""
    chrome_env = ''
    if chrome:
        chrome_env = ('    os.environ["CHROME_PATH"] = os.environ.get(\n'
                      '        "OPENPROOF_CHROMIUM", ' + json.dumps(CHROMIUM_PATH) + ')\n')
    return '''\

def run(subject, run_dir):
    import queue
    import subprocess
    import threading
    import time

    if not Path(subject).exists():
        raise RuntimeError("subject does not exist: " + str(subject))
    cli = os.environ.get("OPENPROOF_MCP_CLI", {cli})
    if not Path(cli).is_file():
        raise RuntimeError("MCP cli not found: " + cli)
{chrome_env}    argv = ["node", cli] + {extra_args}
    proc = subprocess.Popen(
        argv, cwd=str(run_dir),
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        text=True, encoding="utf-8", errors="replace", bufsize=1,
    )
    inbox = queue.Queue()

    def pump():
        try:
            for line in proc.stdout:
                line = line.strip()
                if not line:
                    continue
                try:
                    inbox.put(json.loads(line))
                except ValueError:
                    pass
        except Exception:
            return

    threading.Thread(target=pump, daemon=True).start()

    def rpc(rid, method, params=None, notify=False):
        msg = {{"jsonrpc": "2.0", "method": method, "params": params or {{}}}}
        if not notify:
            msg["id"] = rid
        proc.stdin.write(json.dumps(msg) + chr(10))
        proc.stdin.flush()
        if notify:
            return {{}}
        deadline = time.time() + 60
        while time.time() < deadline:
            try:
                m = inbox.get(timeout=max(0.05, deadline - time.time()))
            except queue.Empty:
                break
            if m.get("id") == rid:
                if "error" in m:
                    raise RuntimeError("MCP %s: %s" % (method, m["error"]))
                return m.get("result") or {{}}
        raise RuntimeError("MCP %s timed out" % method)

    try:
        init = rpc(1, "initialize", {{
            "protocolVersion": "2024-11-05",
            "capabilities": {{}},
            "clientInfo": {{"name": "openproof-probe", "version": "0.1.0"}},
        }})
        proto = init.get("protocolVersion") or ""
        rpc(0, "notifications/initialized", notify=True)
        tools_result = rpc(2, "tools/list", {{}})
        tools = [t for t in (tools_result.get("tools") or []) if isinstance(t, dict)]
    finally:
        try:
            proc.stdin.close()
        except Exception:
            pass
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except Exception:
            proc.kill()
    if not proto and not tools:
        raise RuntimeError("MCP handshake produced no protocol/tools")
    out = run_dir / "mcp_session.json"
    out.write_text(json.dumps({{"protocolVersion": proto, "tools": [
        {{"name": t.get("name"), "description": (t.get("description") or "")[:120]}}
        for t in tools]}}, ensure_ascii=False, indent=2), encoding="utf-8")
    row = {{
        "key": NAMESPACE + ".handshake",
        "title": "MCP server handshake (read-only)",
        "status": "PASS",
        "count": len(tools),
        "summary": "MCP session protocol=%s, %d tool(s) listed" % (proto or "?", len(tools)),
        "items": [{{"name": t.get("name")}} for t in tools[:20]],
    }}
    metrics = {{"tools": len(tools), "protocol_version": proto,
               "sha256": __import__("hashlib").sha256(out.read_bytes()).hexdigest()}}
    evidence = [{{"path": "mcp_session.json", "type": "json", "redacted": True}}]
    return [row], metrics, evidence


def main(argv):
    if len(argv) < 3:
        print(json.dumps({{"error": "usage: wrapper.py <subject> <run_dir>"}}))
        return 2
    subject = Path(argv[1]); run_dir = Path(argv[2]); run_dir.mkdir(parents=True, exist_ok=True)
    started = now()
    try:
        rows, metrics, evidence = run(subject, run_dir)
        payload = envelope("PASS", started, rows, metrics, evidence)
    except Exception as exc:  # noqa: BLE001 - real failure only
        payload = envelope("ERROR", started, [], {{}}, [],
                           error="%s: %s" % (type(exc).__name__, exc),
                           notes=["MCP server unavailable or handshake failed"])
    print(json.dumps(payload, ensure_ascii=False))
    return 0 if payload["status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
'''.format(cli=json.dumps(cli_path), chrome_env=chrome_env,
           extra_args=json.dumps(extra_args.split()))


_PLAYWRIGHT_MCP_BODY = _mcp_body(PLAYWRIGHT_MCP_CLI, "--headless")
_CHROME_DEVTOOLS_MCP_BODY = _mcp_body(CHROME_DEVTOOLS_MCP_CLI, "--headless", chrome=True)


# ---------------------------------------------------------------------------
# adapter implementation
# ---------------------------------------------------------------------------


class _VenvToolAdapter(CapabilityAdapter):
    module_id: str = ""
    capability_name: str = ""
    tool_dir: str = ""
    import_module: str = ""
    name_text: str = ""
    spdx: str = "MIT"
    timeout_s: int = 300
    _body: str = ""
    _materialized_dir: Optional[Path] = None

    def __init__(self, tools_root_override: Optional[Path] = None) -> None:
        self._root = (Path(tools_root_override) if tools_root_override
                      else tools_root())
        self._python = ((self._root / self.tool_dir / "Scripts" / "python.exe")
                        if os.name == "nt"
                        else (self._root / self.tool_dir / "bin" / "python"))

    @property
    def python(self) -> Path:
        return self._python

    def _wrapper_source(self) -> str:
        cache = self._root / (self.tool_dir + "-cache")
        return _wrap_header(self.module_id, self.capability_name,
                            str(cache).replace("\\", "/")) + self._body

    def describe(self) -> AdapterDescription:
        return AdapterDescription(
            schema=ADAPTER_CONTRACT_SCHEMA,
            adapter_id=self.tool_dir,
            name=self.name_text,
            origin="builtin",
            transports=("subprocess",),
            design_state=False,
            detail=(f"Isolated venv subprocess capability installed as module "
                    f"{self.module_id!r}; interpreter {str(self._python)!r} "
                    f"(generated-machine path, replace on another machine)"),
        )

    def discover(self) -> Tuple[Any, ...]:
        capability = Capability(
            name=self.capability_name,
            transport="subprocess",
            command=("{runtime.executable}", "{module.dir}/wrapper.py",
                     "{subject}", "{run_dir}"),
            timeout_s=self.timeout_s,
            inputs=(),
            outputs=(),
            argument_names=(),
        )
        data = {
            "schema": MANIFEST_SCHEMA,
            "id": self.module_id,
            "name": self.name_text,
            "version": "0.1.0",
            "kind": "out_of_process",
            "trust": "reviewed",
            "checks_namespace": "ext." + self.module_id,
            "runtime": {"executable": str(self._python), "kind": "python",
                        "venv": str(self._root / self.tool_dir),
                        "portable": False},
            "capabilities": [capability.to_dict()],
            "permissions": {"fs_read": [">subject", ">run_dir"],
                            "fs_write": [">run_dir"], "network": False},
            "license": {"spdx": self.spdx,
                        "copyright": "See upstream LICENSE; tool invoked, not copied"},
        }
        manifest = manifest_from_dict(data)
        problems = validate_manifest(manifest)
        if problems:
            raise AdapterError(
                f"external tool manifest invalid for {self.module_id!r}: "
                + "; ".join(problems))
        return (manifest,)

    def health(self) -> AdapterHealth:
        if not self._python.is_file():
            return AdapterHealth(
                healthy=False,
                detail=(f"venv interpreter missing at {self._python}; "
                        f"install with the documented command or set "
                        f"{ENV_TOOLS_ROOT}"),
                design_state=False,
            )
        try:
            result = subprocess.run(
                [str(self._python), "-c",
                 f"import {self.import_module}; print('ok')"],
                capture_output=True, text=True, timeout=60,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            return AdapterHealth(healthy=False,
                                 detail=f"venv probe failed: {exc}",
                                 design_state=False)
        if result.returncode != 0 or "ok" not in result.stdout:
            return AdapterHealth(
                healthy=False,
                detail=(f"tool {self.import_module!r} not importable in venv: "
                        + (result.stderr or result.stdout).strip()[:300]),
                design_state=False,
            )
        return AdapterHealth(
            healthy=True,
            detail=f"{self.import_module!r} importable in venv {self._python}",
            design_state=False,
        )

    def invoke(self, capability: str, inputs: Mapping[str, Any], *,
               run_dir: Path, subject: Optional[Path] = None,
               **kwargs: Any) -> InvokeOutcome:
        manifest = self._invocation_manifest()
        if capability not in {c.name for c in manifest.capabilities}:
            raise AdapterError(
                f"module {manifest.id!r} has no capability {capability!r}")
        cap = manifest.capability(capability)
        result = adapter_mod.invoke(
            cap, manifest,
            inputs={k: Path(v) for k, v in (inputs or {}).items()},
            outputs={}, run_dir=Path(run_dir),
            subject=Path(subject) if subject is not None else None,
            **kwargs,
        )
        return InvokeOutcome(result=result, capability=capability,
                             design_state=False)

    def _invocation_manifest(self) -> Any:
        from .manifest import load_manifest

        if self._materialized_dir is not None:
            return load_manifest(self._materialized_dir / "openproof.module.json")
        return self.discover()[0]

    def materialize(self, directory: Path) -> list:
        written = super().materialize(directory)
        for module_dir in written:
            (module_dir / "wrapper.py").write_text(
                self._wrapper_source(), encoding="utf-8")
        if written:
            self._materialized_dir = written[0]
        return written


class DoclingAdapter(_VenvToolAdapter):
    module_id = "docling.parse"
    capability_name = "parse"
    tool_dir = "docling"
    import_module = "docling.document_converter"
    name_text = "Docling document parser (isolated venv)"
    spdx = "MIT"
    timeout_s = 600
    _body = _DOCLING_BODY


class MarkItDownAdapter(_VenvToolAdapter):
    module_id = "markitdown.convert"
    capability_name = "convert"
    tool_dir = "markitdown"
    import_module = "markitdown"
    name_text = "MarkItDown converter (isolated venv)"
    spdx = "MIT"
    timeout_s = 300
    _body = _MARKITDOWN_BODY


class DuckDBAdapter(_VenvToolAdapter):
    module_id = "duckdb.query"
    capability_name = "query"
    tool_dir = "duckdb"
    import_module = "duckdb"
    name_text = "DuckDB CSV analytics (isolated venv)"
    spdx = "MIT"
    timeout_s = 180
    _body = _DUCKDB_BODY


class PlaywrightAdapter(_VenvToolAdapter):
    module_id = "playwright.render"
    capability_name = "render"
    tool_dir = "playwright"
    import_module = "playwright.sync_api"
    name_text = "Playwright headless render (isolated venv)"
    spdx = "Apache-2.0"  # installed node package.json + microsoft/playwright LICENSE
    timeout_s = 180
    _body = _PLAYWRIGHT_BODY

    def health(self) -> AdapterHealth:
        # Playwright runs via its node package in a child process. Probe the
        # real prerequisites: venv interpreter, node playwright module and a
        # real Chrome binary. Never report healthy on a fabricated render.
        if not self._python.is_file():
            return AdapterHealth(
                healthy=False,
                detail=f"venv interpreter missing at {self._python}",
                design_state=False,
            )
        node_modules = os.environ.get(
            "OPENPROOF_NODE_MODULES",
            "D:/workbuddy工作文档/_node_modules/node_modules",
        )
        if not (Path(node_modules) / "playwright").is_dir():
            return AdapterHealth(
                healthy=False,
                detail=f"node playwright missing at {node_modules}; install or set "
                       f"OPENPROOF_NODE_MODULES",
                design_state=False,
            )
        chrome = os.environ.get("OPENPROOF_CHROMIUM", CHROMIUM_PATH)
        if not Path(chrome).is_file():
            return AdapterHealth(
                healthy=False,
                detail=(f"chromium binary missing at {chrome}; set "
                        f"OPENPROOF_CHROMIUM to a real browser (no fake render)"),
                design_state=False,
            )
        return AdapterHealth(
            healthy=True,
            detail=f"node playwright at {node_modules}; chromium {chrome}",
            design_state=False,
        )


class SemgrepAdapter(_VenvToolAdapter):
    module_id = "semgrep.scan"
    capability_name = "scan"
    tool_dir = "semgrep"
    import_module = "semgrep"
    name_text = "Semgrep static scan (isolated venv)"
    spdx = "LGPL-2.1-or-later"
    timeout_s = 300
    _body = _SEMGREP_BODY


class _McpVenvAdapter(_VenvToolAdapter):
    """MCP server is a node CLI in node_modules, not a python import.

    health() probes the node runtime + the real cli.js entry point (and, for
    chrome-devtools-mcp, the local Chrome binary) instead of importing a python
    module. The wrapper itself starts the MCP server as a child and performs a
    real initialize + tools/list handshake.
    """

    cli_path: str = ""
    need_chrome: bool = False

    def health(self) -> AdapterHealth:
        if not self._python.is_file():
            return AdapterHealth(
                healthy=False,
                detail=(f"venv interpreter missing at {self._python}; install "
                        f"with the documented npm/pip command"),
                design_state=False,
            )
        cli = os.environ.get("OPENPROOF_MCP_CLI", self.cli_path)
        if not Path(cli).is_file():
            return AdapterHealth(
                healthy=False,
                detail=f"MCP cli.js missing at {cli}; run the documented npm install",
                design_state=False,
            )
        try:
            r = subprocess.run(["node", "--version"], capture_output=True,
                               text=True, timeout=30)
        except (OSError, subprocess.TimeoutExpired) as exc:
            return AdapterHealth(healthy=False, detail=f"node probe failed: {exc}",
                                 design_state=False)
        if r.returncode != 0:
            return AdapterHealth(healthy=False,
                                 detail="node --version failed: " + r.stderr[:200],
                                 design_state=False)
        if self.need_chrome:
            chrome = os.environ.get("OPENPROOF_CHROMIUM", CHROMIUM_PATH)
            if not Path(chrome).is_file():
                return AdapterHealth(
                    healthy=False,
                    detail=(f"chrome binary missing at {chrome}; "
                            f"chrome-devtools-mcp needs a real local Chrome"),
                    design_state=False,
                )
        return AdapterHealth(
            healthy=True,
            detail=(f"MCP cli.js {cli} present; node {r.stdout.strip()}; "
                    f"handshake verified at invoke time"),
            design_state=False,
        )


class PlaywrightMcpAdapter(_McpVenvAdapter):
    module_id = "playwright_mcp.session"
    capability_name = "session"
    tool_dir = "playwright-mcp"
    import_module = "playwright"
    name_text = "Playwright MCP server session (isolated venv)"
    spdx = "Apache-2.0"
    timeout_s = 180
    _body = _PLAYWRIGHT_MCP_BODY
    cli_path = PLAYWRIGHT_MCP_CLI


class ChromeDevToolsMcpAdapter(_McpVenvAdapter):
    module_id = "chrome_devtools_mcp.session"
    capability_name = "session"
    tool_dir = "chrome-devtools-mcp"
    import_module = "chrome-devtools-mcp"
    name_text = "Chrome DevTools MCP server session (isolated venv)"
    spdx = "Apache-2.0"
    timeout_s = 180
    _body = _CHROME_DEVTOOLS_MCP_BODY
    cli_path = CHROME_DEVTOOLS_MCP_CLI
    need_chrome = True


def external_adapters(tools_root_override: Optional[Path] = None
                      ) -> Tuple[CapabilityAdapter, ...]:
    return (
        DoclingAdapter(tools_root_override),
        MarkItDownAdapter(tools_root_override),
        DuckDBAdapter(tools_root_override),
        PlaywrightAdapter(tools_root_override),
        SemgrepAdapter(tools_root_override),
        PlaywrightMcpAdapter(tools_root_override),
        ChromeDevToolsMcpAdapter(tools_root_override),
    )


def health_external(tools_root_override: Optional[Path] = None) -> list:
    return [{"adapter_id": a.describe().adapter_id, **a.health().to_dict()}
            for a in external_adapters(tools_root_override)]
