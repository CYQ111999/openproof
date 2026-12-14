"""doctor: report what is missing, install nothing.

Every probe is read-only. When something is missing, the probe returns a
``hint`` the user can copy and run themselves -- OpenProof never runs an
installer on the user's behalf. That is not politeness, it is the same reason
modules run out of process: installing a package is a decision, and decisions
belong to the person paying for them.
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Sequence

from ..utils import find_tool, tool_version
from . import licensing, registry as registry_mod

# Environment variables that may hold an LLM credential. We only check that one
# is non-empty; doctor must never print, log or transmit the value.
LLM_KEY_ENV = (
    "OPENAI__KEY", "OPENAI_API_KEY", "ANTHROPIC__KEY", "ANTHROPIC_API_KEY",
    "AZURE_OPENAI__KEY", "GEMINI_API_KEY",
)


@dataclass(frozen=True)
class Probe:
    name: str
    ok: bool
    detail: str
    hint: str = ""
    severity: str = ""        # "" => derived from ``ok``; "warning" downgrades

    @property
    def level(self) -> str:
        """The single word the UI prints.

        Deriving this instead of defaulting ``severity`` to "error" is what stops
        a passing probe from being rendered with an error-level severity, and
        what stops a failing probe from being silently downgraded to info.
        """
        if self.severity:
            return self.severity
        return "info" if self.ok else "error"

    def to_dict(self) -> dict:
        return {"name": self.name, "ok": self.ok, "detail": self.detail,
                "hint": self.hint, "severity": self.level}


def probe_python() -> Probe:
    version = ".".join(str(p) for p in sys.version_info[:3])
    ok = sys.version_info >= (3, 9)
    return Probe(
        name="python", ok=ok,
        detail=f"{version} ({sys.executable})",
        hint="" if ok else "OpenProof needs Python 3.9 or newer",
    )


def probe_node() -> Probe:
    path = find_tool("node")
    if not path:
        return Probe(
            name="node", ok=False,
            detail="node not found on PATH",
            hint="Install Node.js 20+ (needed only by the browser module)",
            severity="warning",
        )
    return Probe(name="node", ok=True, detail=f"{tool_version('node', ['--version'])} ({path})")


def probe_module(entry) -> Probe:
    manifest = entry.manifest
    executable = (manifest.runtime or {}).get("executable")
    if not executable:
        return Probe(name=f"module:{entry.id}", ok=entry.healthy,
                     detail="no runtime.executable declared (in-process module)"
                            if entry.healthy else "; ".join(entry.problems))
    candidate = str(executable)
    if not Path(candidate).exists() and not find_tool(candidate):
        return Probe(
            name=f"module:{entry.id}", ok=False,
            detail=f"runtime executable not found: {candidate}",
            hint=f"Create the module's environment and point runtime.executable at it "
                 f"(declared version: {manifest.runtime.get('min_version', 'unknown')})",
        )
    return Probe(name=f"module:{entry.id}", ok=entry.healthy,
                 detail=f"executable ok; manifest problems: "
                        f"{'; '.join(entry.problems) if entry.problems else 'none'}")


def probe_llm_key() -> Probe:
    present = [name for name in LLM_KEY_ENV if os.environ.get(name, "").strip()]
    if present:
        return Probe(name="llm-key", ok=True, detail=f"set: {', '.join(present)}")
    return Probe(
        name="llm-key", ok=False,
        detail="no LLM key found in the environment",
        hint=f"Export one of: {', '.join(LLM_KEY_ENV[:3])} "
             f"(AI modules will report SKIPPED without it)",
        severity="warning",
    )


def probe_disk(root: Path) -> Probe:
    try:
        root.mkdir(parents=True, exist_ok=True)
        handle = tempfile.NamedTemporaryFile(dir=str(root), delete=True)
        handle.write(b"ok")
        handle.flush()
        handle.close()
    except OSError as exc:
        return Probe(name="storage", ok=False,
                     detail=f"cannot write under {root}: {exc}",
                     hint="Pick another OPENPROOF_HOME with write permission")
    return Probe(name="storage", ok=True, detail=str(root))


def probe_licenses() -> List[Probe]:
    try:
        entries = licensing.load_registry()
    except licensing.LicenseError as exc:
        return [Probe(name="licenses", ok=False, detail=str(exc),
                      hint="Restore openproof/data/third_party.json")]
    probes: List[Probe] = []
    for severity, message in licensing.verify(entries):
        probes.append(Probe(name="licenses", ok=severity != "error", detail=message,
                            severity=severity))
    if not probes:
        probes.append(Probe(name="licenses", ok=True,
                           detail=f"{len(entries)} third-party entries verified"))
    return probes


def run_doctor(root: Path = None) -> List[Probe]:
    root = Path(root) if root is not None else registry_mod.default_root()
    probes: List[Probe] = [probe_python(), probe_node(), probe_disk(root)]
    try:
        for entry in registry_mod.discover(root=root):
            probes.append(probe_module(entry))
    except Exception as exc:  # noqa: BLE001 - doctor must always answer
        probes.append(Probe(name="modules", ok=False,
                            detail=f"module discovery failed: {exc}"))
    probes.append(probe_llm_key())
    probes.extend(probe_licenses())
    return probes


def exit_code(probes: Sequence[Probe]) -> int:
    """0 when nothing is broken; 4 when a *blocking* probe failed.

    Warnings (missing node, missing LLM key, missing license snapshot) never
    fail the command: they describe a degraded install, not a broken one.
    """
    blocking = [p for p in probes if p.level == "error"]
    return 0 if all(p.ok for p in blocking) else 4
