"""The first real module: the scanner that already exists, wearing a manifest.

Why this module exists
----------------------
Without it the platform ships only ``demo.echo``, a toy, and ``from_scan_result``
has no caller. With it, ``openproof run --module verify.builtin --capability scan
--subject <repo>`` produces a real task record, real evidence and a real exit code
from the five built-in checks -- with zero external dependencies and no network.

Why it is not discovered from disk
----------------------------------
``in_process_core`` means "this code runs inside the OpenProof process, with our
privileges". That must only ever be decided by code we ship, never by a JSON file
somebody dropped in a modules directory. ``validate_manifest`` refuses
``in_process_core`` unless the caller says ``allow_in_process=True``, and only
this module does that. Anything on disk that claims the id ``verify.builtin`` is
reported as a reserved-id collision instead of being allowed to shadow us.
"""

from __future__ import annotations

import importlib
import json
import sys
import time
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from ..models import CheckStatus, utc_now_iso
from .adapter import build_env
from .envelope import (
    ENVELOPE_SCHEMA,
    Envelope,
    ResultItem,
    ResultRow,
    from_scan_result,
    synthesize_error,
)
from .manifest import (
    MANIFEST_SCHEMA,
    Capability,
    ManifestError,
    ModuleManifest,
    validate_manifest,
)
from .registry import ModuleEntry

BUILTIN_TAG = "in_process_core"

# ---------------------------------------------------------------------------
# entrypoints: capability -> callable(subject, run_dir) -> Envelope
# ---------------------------------------------------------------------------


NAMESPACE = "ext.verify.builtin"

# Where the runner puts captured inputs: ``<task>/input/<name>``. A capability
# only sees ``(subject, run_dir)``, so it reaches its inputs through the layout
# rather than through a second, parallel argument-passing mechanism.
INPUT_DIRNAME = "input"


def _scan(subject: Path, run_dir: Path) -> Envelope:
    """Run the five built-in checks against ``subject``."""
    from ..scanner import run_scan

    if not subject.is_dir():
        raise NotADirectoryError(f"subject {subject} is not a directory")
    result = run_scan(str(subject))
    return from_scan_result(result, module_id="verify.builtin", capability="scan")


def _read_upstream(run_dir: Path) -> Tuple[Optional[Dict[str, object]], str]:
    """Load the envelope a previous node handed to this one.

    Returns ``(payload, problem)``; exactly one of them is empty. The file is
    whatever the workflow wired to this node's ``upstream`` input, so it is
    untrusted input from the engine's point of view: anything that is not a JSON
    object is reported as a problem rather than raising.
    """
    task_dir = Path(run_dir).parents[1]
    path = task_dir / INPUT_DIRNAME / "upstream"
    if not path.is_file():
        return None, ("no upstream artifact was attached to this node "
                      "(wire an upstream node's result.json to input 'upstream')")
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return None, f"upstream artifact is not readable JSON: {exc}"
    if not isinstance(payload, dict):
        return None, "upstream artifact is not a JSON object"
    return payload, ""


def _seed_items(payload: Dict[str, object]) -> Tuple[List[Dict[str, object]], Dict[str, int], str]:
    """Flatten the upstream rows into items, and count them by status."""
    counts: Dict[str, int] = {}
    items: List[Dict[str, object]] = []
    rows = payload.get("rows") or []
    if not isinstance(rows, list):
        return items, counts, "upstream 'rows' is not a list"
    for raw in rows:
        if not isinstance(raw, dict):
            continue
        status = str(raw.get("status") or "SKIPPED").upper()
        counts[status] = counts.get(status, 0) + 1
        if status in ("PASS",):
            continue
        items.append({
            "message": f"{raw.get('key')}: {status}"
                       + (f" ({raw.get('count')})" if raw.get("count") else "")
                       + (f" — {raw.get('summary')}" if raw.get("summary") else ""),
            "severity": {"FAIL": "HIGH", "ERROR": "CRITICAL",
                         "WARNING": "MEDIUM"}.get(status, "INFO"),
        })
    return items, counts, ""


def _summarize(subject: Path, run_dir: Path) -> Envelope:
    """Digest an upstream envelope into ``summary.json``.

    This is the second half of a chain: it proves that a node can consume what
    the previous node produced. Everything it reports is derived from the bytes
    it actually read, and the digest is recorded as evidence so the next reader
    does not have to trust this sentence.
    """
    started = utc_now_iso()
    payload, problem = _read_upstream(run_dir)
    if payload is None:
        return synthesize_error(
            module_id="verify.builtin", capability="summarize",
            transport="in_process", error=f"upstream unavailable: {problem}",
            exit_code=-1, started_at=started, finished_at=utc_now_iso(),
        )

    items, counts, rows_problem = _seed_items(payload)
    upstream_status = str(payload.get("status") or "SKIPPED").upper()
    digest = {
        "schema": "openproof.workflow-digest/1",
        "generated_at": started,
        "upstream": {
            "module_id": payload.get("module_id"),
            "capability": payload.get("capability"),
            "status": upstream_status,
            "exit_code": payload.get("exit_code"),
            "duration_ms": payload.get("duration_ms"),
            "rows": len(payload.get("rows") or []),
            "evidence": len(payload.get("evidence") or []),
            "error": payload.get("error"),
        },
        "rows_by_status": counts,
        "non_passing": len(items),
    }
    target = Path(run_dir) / "summary.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(digest, indent=2, ensure_ascii=False) + "\n",
                      encoding="utf-8")

    rows = [
        ResultRow(
            key=f"{NAMESPACE}.upstream",
            title="Upstream envelope",
            status=CheckStatus.PASS if not rows_problem else CheckStatus.ERROR,
            count=len(payload.get("rows") or []),
            summary=(f"read {payload.get('module_id')}/{payload.get('capability')} "
                     f"which concluded {upstream_status}")
                    if not rows_problem else rows_problem,
        ),
        ResultRow(
            key=f"{NAMESPACE}.digest",
            title="Non-passing rows",
            status=CheckStatus.WARNING if items else CheckStatus.PASS,
            count=len(items),
            summary=(f"{len(items)} row(s) did not pass upstream" if items
                     else "every upstream row passed"),
            items=tuple(ResultItem(**item) for item in items),
        ),
        ResultRow(
            key=f"{NAMESPACE}.evidence",
            title="Upstream evidence",
            status=(CheckStatus.PASS if payload.get("evidence")
                    else CheckStatus.SKIPPED),
            count=len(payload.get("evidence") or []),
            summary=("upstream recorded evidence references" if payload.get("evidence")
                     else "upstream recorded no evidence"),
        ),
    ]
    status = CheckStatus.PASS if not rows_problem else CheckStatus.ERROR
    finished = utc_now_iso()
    return Envelope(
        schema=ENVELOPE_SCHEMA,
        module_id="verify.builtin",
        capability="summarize",
        transport="in_process",
        status=status,
        started_at=started,
        finished_at=finished,
        duration_ms=0,
        exit_code=0,
        timed_out=False,
        rows=tuple(rows),
        metrics={"upstream_status": upstream_status,
                 "rows_by_status": counts,
                 "summary_file": "summary.json"},
        evidence=({"path": "summary.json", "type": "digest", "redacted": True},),
        error=None,
        notes=(),
    )


def _gate(subject: Path, run_dir: Path) -> Envelope:
    """Refuse to continue unless the upstream node passed.

    A gate is the one place where a chain is allowed to stop on purpose: the
    downstream nodes are then SKIPPED by the engine, which is a different fact
    from "the next module crashed".
    """
    started = utc_now_iso()
    payload, problem = _read_upstream(run_dir)
    if payload is None:
        return synthesize_error(
            module_id="verify.builtin", capability="gate",
            transport="in_process", error=f"upstream unavailable: {problem}",
            exit_code=-1, started_at=started, finished_at=utc_now_iso(),
        )
    upstream_status = str(payload.get("status") or "SKIPPED").upper()
    status = CheckStatus.PASS if upstream_status == "PASS" else CheckStatus.FAIL
    return Envelope(
        schema=ENVELOPE_SCHEMA,
        module_id="verify.builtin",
        capability="gate",
        transport="in_process",
        status=status,
        started_at=started,
        finished_at=utc_now_iso(),
        duration_ms=0,
        exit_code=0,
        timed_out=False,
        rows=(ResultRow(
            key=f"{NAMESPACE}.gate",
            title="Upstream must pass",
            status=status,
            count=1 if status is CheckStatus.FAIL else 0,
            summary=f"upstream concluded {upstream_status}",
            items=((ResultItem(message=f"upstream concluded {upstream_status}, "
                                       f"expected PASS",
                               severity="HIGH"),)
                   if status is CheckStatus.FAIL else ()),
        ),),
        metrics={"upstream_status": upstream_status},
        evidence=(),
        error=None,
        notes=(),
    )


_ENTRYPOINTS: Dict[str, Dict[str, Callable[[Path, Path], Envelope]]] = {
    "verify.builtin": {"scan": _scan, "summarize": _summarize, "gate": _gate},
}


# ---------------------------------------------------------------------------
# manifest, built in code
# ---------------------------------------------------------------------------

_SCAN_CAPABILITY = Capability(
    name="scan",
    transport="in_process",
    command=(),
    timeout_s=900,
    inputs=(),
    outputs=(),
    entrypoint="openproof.runtime.builtin:_scan",
)

# The two chain capabilities. They exist so a workflow can actually pass data
# from one node to the next: `summarize` consumes the envelope a previous node
# produced and records a digest, `gate` turns "upstream did not pass" into a
# refusal. Both take exactly one declared input, which is also what makes the
# editor able to wire them automatically.
_SUMMARIZE_CAPABILITY = Capability(
    name="summarize",
    transport="in_process",
    command=(),
    timeout_s=120,
    inputs=("upstream",),
    outputs=("summary.json",),
    entrypoint="openproof.runtime.builtin:_summarize",
)

_GATE_CAPABILITY = Capability(
    name="gate",
    transport="in_process",
    command=(),
    timeout_s=120,
    inputs=("upstream",),
    outputs=(),
    entrypoint="openproof.runtime.builtin:_gate",
)


def _manifest() -> ModuleManifest:
    return ModuleManifest(
        schema=MANIFEST_SCHEMA,
        id="verify.builtin",
        name="OpenProof built-in scanner",
        version="0.1.0",
        kind=BUILTIN_TAG,
        trust="builtin",
        checks_namespace="ext.verify.builtin",
        runtime={"entrypoint": "openproof.runtime.builtin"},
        capabilities=(_SCAN_CAPABILITY, _SUMMARIZE_CAPABILITY, _GATE_CAPABILITY),
        permissions={"fs_write": []},
        license={"spdx": "Apache-2.0", "copyright": "OpenProof contributors"},
        source_path=None,
    )


def builtin_entries() -> List[ModuleEntry]:
    """One entry per built-in module. Problems are validated with the in-process
    escape hatch, because that is what these are."""
    manifest = _manifest()
    return [ModuleEntry(manifest=manifest,
                        problems=tuple(validate_manifest(manifest,
                                                         allow_in_process=True)))]


def reserved_ids() -> Tuple[str, ...]:
    return tuple(entry.id for entry in builtin_entries())


# ---------------------------------------------------------------------------
# invocation
# ---------------------------------------------------------------------------

def resolve_entrypoint(spec: str) -> Callable[[Path, Path], Envelope]:
    module_name, _, attr = str(spec).partition(":")
    if not module_name or not attr:
        raise ManifestError(f"entrypoint {spec!r} must be 'module:function'")
    try:
        module = importlib.import_module(module_name)
    except ImportError as exc:
        raise ManifestError(f"cannot import entrypoint module {module_name!r}: {exc}") from exc
    target = getattr(module, attr, None)
    if target is None or not callable(target):
        raise ManifestError(f"entrypoint {spec!r} does not resolve to a callable")
    return target


def invoke_builtin_ex(manifest: ModuleManifest, capability: str, *,
                      subject: Path, run_dir: Path, timeout_s: int,
                      cancel_check=None) -> Tuple[int, str, bool, bool, int, bool]:
    """Run a built-in capability in an isolated child process.

    Why a child process for code we wrote ourselves: ``timeout_s`` has to mean
    something. A thread cannot be killed, and "give up waiting" is not "stop
    running" -- a runaway scan would keep writing into the run directory after
    the CLI already told the user it timed out. ``run_command_tree`` gives a real
    guarantee: on timeout the child *and its descendants* are terminated.

    Returns ``(exit_code, output, timed_out, killed_tree, duration_ms)``; the
    caller wraps it in the same ``InvocationResult`` an external adapter produces,
    so the runner has one code path.
    """
    from ..utils import run_command_tree_ex

    argv = worker_argv(manifest, capability, subject, run_dir)
    env = build_env()
    env["PYTHONPATH"] = _package_root()
    started = time.time()
    cancelled = bool(cancel_check and cancel_check())
    rc = -1 if cancelled else 0
    output = "[OpenProof] cancelled before start" if cancelled else ""
    timed_out = killed = False
    if not cancelled:
        rc, output, timed_out, killed, cancelled = run_command_tree_ex(
            argv, str(run_dir), timeout=timeout_s, env=env,
            cancel_check=cancel_check,
        )
    # A worker that exits non-zero without printing a single byte never reached
    # the entrypoint, so retrying cannot double-execute anything. Windows
    # (security software, process-creation pressure) does return "access denied,
    # no output" in bursts, and a phantom node failure would be indistinguishable
    # from a real one, so we give it two more chances with a short backoff before
    # reporting anything.
    for delay in (1.0, 2.5):
        if not (rc != 0 and not (output or "").strip() and not timed_out):
            break
        time.sleep(delay)
        if not cancelled:
            rc, output, timed_out, killed, cancelled = run_command_tree_ex(
                argv, str(run_dir), timeout=timeout_s, env=env,
                cancel_check=cancel_check,
            )
    return rc, output, timed_out, killed, int((time.time() - started) * 1000), cancelled


def invoke_builtin(manifest: ModuleManifest, capability: str, *,
                   subject: Path, run_dir: Path,
                   timeout_s: int) -> Tuple[int, str, bool, bool, int]:
    """Backward-compatible five-tuple form used by the timeout tests."""
    rc, output, timed_out, killed, duration_ms, _ = invoke_builtin_ex(
        manifest, capability, subject=subject, run_dir=run_dir,
        timeout_s=timeout_s)
    return rc, output, timed_out, killed, duration_ms


def _package_root() -> str:
    """Directory that contains the ``openproof`` package, put on the child's
    ``PYTHONPATH`` so ``python -m openproof.runtime.builtin`` resolves whether we
    run from a source tree or from an installed wheel."""
    return str(Path(__file__).resolve().parents[2])


def worker_argv(manifest: ModuleManifest, capability: str,
                subject: Path, run_dir: Path) -> List[str]:
    return [sys.executable, "-m", "openproof.runtime.builtin", manifest.id,
            capability, str(subject), str(run_dir)]


def entrypoint_for(module_id: str, capability: str) -> Callable[[Path, Path], Envelope]:
    """The callable a built-in module registers for one capability.

    Code wins over the manifest string on purpose: the manifest says what we
    claim, ``_ENTRYPOINTS`` says what actually runs.
    """
    table = _ENTRYPOINTS.get(module_id)
    if not table or capability not in table:
        raise ManifestError(
            f"built-in module {module_id!r} has no entrypoint for {capability!r}"
        )
    return table[capability]


def run_entrypoint(module_id: str, capability: str, subject: Path,
                   run_dir: Path) -> Envelope:
    """Execute one entrypoint, converting a crash into an ERROR envelope."""
    started = time.time()
    try:
        fn = entrypoint_for(module_id, capability)
        return fn(Path(subject), Path(run_dir))
    except Exception as exc:  # noqa: BLE001 - a crash is an ERROR verdict
        now = utc_now_iso()
        return synthesize_error(
            module_id=module_id, capability=capability, transport="in_process",
            error=f"in-process module failed: {type(exc).__name__}: {exc}",
            exit_code=-1, started_at=now, finished_at=now,
            duration_ms=int((time.time() - started) * 1000),
        )


def main(argv: Optional[List[str]] = None) -> int:
    """Child-process entrypoint: resolve, run, print one envelope, exit 0.

    The exit code stays 0 even for a module failure -- the verdict travels in the
    envelope. A non-zero code here means the *worker* broke, which the parent
    reports as "no envelope" rather than guessing.
    """
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 4:
        print("usage: python -m openproof.runtime.builtin "
              "<module_id> <capability> <subject> <run_dir>", file=sys.stderr)
        return 2
    module_id, capability, subject, run_dir = args
    envelope = run_entrypoint(module_id, capability, Path(subject), Path(run_dir))
    print(json.dumps(envelope.to_dict(), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

