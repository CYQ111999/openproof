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


def external_adapters(tools_root_override: Optional[Path] = None
                      ) -> Tuple[CapabilityAdapter, ...]:
    return (
        DoclingAdapter(tools_root_override),
        MarkItDownAdapter(tools_root_override),
        DuckDBAdapter(tools_root_override),
    )


def health_external(tools_root_override: Optional[Path] = None) -> list:
    return [{"adapter_id": a.describe().adapter_id, **a.health().to_dict()}
            for a in external_adapters(tools_root_override)]
