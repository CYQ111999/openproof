"""Batch scanning: scan several local projects in one invocation (stdlib only).

Design contract
---------------
* **Additive.** This module never imports into ``scanner.run_scan``'s call path.
  The single-project ``scan`` command keeps its exact output and exit codes.
* **Explicit targets only.** Paths come from positional arguments and/or a
  local manifest file. Nothing is discovered by walking a parent directory,
  nothing is uploaded, and no GitHub API is called.
* **Failure isolation.** Every target is scanned in its own ``run_scan`` call
  with its own :class:`ScanResult`. A bad path, a crash or a timeout produces a
  recorded error outcome; it never drops another target and never turns into a
  fake PASS.
* **Deterministic.** Outcomes are assembled in *input order*, independent of
  completion order, so ``--workers 1`` and ``--workers 4`` produce the same
  document (modulo the documented wall-clock difference). There is no shared
  mutable global: each worker owns its result, and the coordinator collects
  futures by index. If progress logging is added later it must use the same
  ``file_lock`` convention as ``runtime/eventlog.py``; none is needed today.
* **Privacy.** Every target gets a redacted label plus a one-way fingerprint of
  its resolved path. Findings and explanations are serialized only after the
  existing ``redact_result_secrets`` + ``redact_result`` chain has run. An
  absolute path can never reach stdout, a summary file or a SARIF run.

Exit-code policy (single public contract, documented for CI)
------------------------------------------------------------
``USAGE`` (2) is reserved for *batch-level* mistakes (no targets, unreadable
manifest, invalid ``--workers``, bad output path). Per-target problems are
outcomes, not usage errors:

1. any target with a blocking finding  -> ``FINDINGS`` (1)
2. else any target error / incomplete gate -> ``INCOMPLETE`` (4)
3. else any target ``SCAN_FAILED`` gate -> ``SCAN_FAILED`` (3)
4. else                                 -> ``OK`` (0)

A concrete finding outranks an incomplete target, mirroring ``exit_codes.evaluate``:
both are non-zero, so neither can look like a clean batch.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from concurrent.futures import Future, ThreadPoolExecutor, TimeoutError as FutureTimeout
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from . import __version__
from .exit_codes import (
    FINDINGS, INCOMPLETE, OK, SCAN_FAILED, USAGE, evaluate,
)
from .explain import build_explain_document
from .models import ScanResult, Severity
from .privacy import redact_result, sanitize_text
from .report_generator import redact_result_secrets
from .sarif import SARIF_SCHEMA, SARIF_VERSION, TOOL_NAME, build_sarif
from .scanner import run_scan
from .utils import redact_secrets_in_text

BATCH_SCHEMA = "openproof.batch/1.0"
DEFAULT_WORKERS = 4
MAX_WORKERS = 8
DEFAULT_TIMEOUT_S = 300.0

ERROR_TYPES: Tuple[str, ...] = (
    "invalid-path", "not-a-directory", "permission-denied", "timeout", "scan-failed",
)

_SEVERITY_ORDER = {
    Severity.INFO.value: 0, Severity.LOW.value: 1, Severity.MEDIUM.value: 2,
    Severity.HIGH.value: 3, Severity.CRITICAL.value: 4,
}


class BatchUsageError(ValueError):
    """A batch-level argument/manifest problem; maps to exit code 2."""


class BatchTargetError(Exception):
    """A single target could not be scanned; recorded, never fatal to the batch."""

    def __init__(self, error_type: str, message: str) -> None:
        super().__init__(message)
        self.error_type = error_type
        self.message = message


@dataclass(frozen=True)
class TargetRef:
    """One explicit target. ``path`` is resolved but never serialized."""

    id: str
    label: str
    fingerprint: str
    raw: str
    path: Path

    def identity(self) -> Dict[str, str]:
        return {"id": self.id, "label": self.label, "fingerprint": self.fingerprint}


def _fingerprint(path: Path) -> str:
    """One-way, stable identifier; a digest is not a path disclosure."""
    return hashlib.sha256(str(path).encode("utf-8", errors="replace")).hexdigest()[:12]


def _label(raw: str, resolved: Path) -> str:
    """Human hint for a target, with absolute paths redacted and text flattened.

    A redacted absolute path keeps only its final component, so two targets stay
    distinguishable (``<redacted-project-path>/repo-a``) without disclosing the
    local layout. The digest in :class:`TargetRef` is the authoritative id.
    """
    value = sanitize_text(raw, resolved) or "<redacted-path>"
    value = " ".join(str(value).split())
    if any(marker in value for marker in (
            "<redacted-project-path>", "<redacted-path>", "<redacted-home>")):
        name = ""
        try:
            name = resolved.name
        except OSError:  # pragma: no cover - defensive
            name = ""
        if name:
            value = f"{value}/{name}"
    return value[:160]


def _ref(index: int, raw: str, path: Path) -> TargetRef:
    resolved = path.resolve()
    return TargetRef(
        id=f"t{index:02d}", label=_label(raw, resolved),
        fingerprint=_fingerprint(resolved), raw=raw, path=resolved,
    )


def load_targets(positionals: Sequence[str], manifest: Optional[str]) -> List[TargetRef]:
    """Build target refs from explicit args and/or a local UTF-8 manifest.

    Manifest lines: one path per line, blank lines and ``#`` comments ignored.
    Relative manifest entries resolve against the manifest's directory; relative
    positional arguments resolve against the current working directory.
    """
    pairs: List[Tuple[str, Path]] = []
    for raw in positionals or ():
        text = str(raw).strip()
        if not text:
            continue
        pairs.append((text, Path(text)))

    if manifest:
        path = Path(manifest).resolve()
        if not path.is_file():
            raise BatchUsageError(f"targets manifest not found: {path.name}")
        try:
            content = path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            raise BatchUsageError(
                f"could not read targets manifest: {type(exc).__name__}"
            ) from exc
        for line in content.splitlines():
            text = line.strip()
            if not text or text.startswith("#"):
                continue
            candidate = Path(text)
            if not candidate.is_absolute():
                candidate = path.parent / candidate
            pairs.append((text, candidate))

    if not pairs:
        raise BatchUsageError(
            "no targets: pass paths directly or --targets <manifest>")
    return [_ref(index, raw, path) for index, (raw, path) in enumerate(pairs, 1)]


def _safe_error(ref: TargetRef, error_type: str, exc: BaseException) -> str:
    text = f"{type(exc).__name__}: {exc}"
    text = sanitize_text(text, ref.path) or ""
    text = redact_secrets_in_text(text) or ""
    return " ".join(text.split())[:300] or error_type


def _base_outcome(ref: TargetRef) -> Dict[str, Any]:
    return {
        "target": ref.identity(),
        "status": "error",
        "error_type": None,
        "error": None,
        "gate": None,
        "finding_count": 0,
        "by_severity": {},
        "result": None,
        "explain": None,
    }


def _tag_findings(document: Dict[str, Any], ref: TargetRef) -> None:
    """Attach the source target to every finding in a serialized result."""
    for check in (document.get("checks") or {}).values():
        for finding in check.get("findings") or ():
            if isinstance(finding, dict):
                finding["target"] = ref.identity()


def scan_target(
    ref: TargetRef, *, fail_on: str, fail_on_incomplete: bool,
    use_baseline: bool, timeout: float, with_explain: bool = True,
) -> Dict[str, Any]:
    """Scan exactly one target. Never raises; failures become recorded outcomes."""
    outcome = _base_outcome(ref)
    try:
        if not ref.path.exists():
            raise BatchTargetError("invalid-path", "target path does not exist")
        if not ref.path.is_dir():
            raise BatchTargetError("not-a-directory", "target is not a directory")
        try:
            next(ref.path.iterdir())
        except StopIteration:
            pass  # an empty directory is scannable; it simply has no source files
        except PermissionError as exc:
            raise BatchTargetError("permission-denied", "target is not readable") from exc
        except OSError as exc:
            raise BatchTargetError("permission-denied", str(exc)) from exc

        result: ScanResult = run_scan(
            str(ref.path), base=None, use_baseline=use_baseline,
        )
    except BatchTargetError as exc:
        outcome["error_type"] = exc.error_type
        outcome["error"] = _safe_error(ref, exc.error_type, exc)
        return outcome
    except PermissionError as exc:
        outcome["error_type"] = "permission-denied"
        outcome["error"] = _safe_error(ref, "permission-denied", exc)
        return outcome
    except subprocess.TimeoutExpired as exc:
        outcome["error_type"] = "timeout"
        outcome["error"] = _safe_error(ref, "timeout", exc)
        return outcome
    except Exception as exc:  # noqa: BLE001 - a crash must be recorded, never hidden
        outcome["error_type"] = "scan-failed"
        outcome["error"] = _safe_error(ref, "scan-failed", exc)
        return outcome

    # Reuse the exact single-scan privacy chain before ANY serialization.
    redact_result_secrets(result)
    redact_result(result, ref.path)
    decision = evaluate(result, fail_on=fail_on,
                        fail_on_incomplete=fail_on_incomplete)
    by_severity: Dict[str, int] = {}
    for check in result.checks.values():
        for finding in check.findings:
            value = finding.severity.value
            by_severity[value] = by_severity.get(value, 0) + 1

    serialized = result.to_dict()
    _tag_findings(serialized, ref)
    outcome.update({
        "status": "scanned",
        "gate": {
            "code": decision.code,
            "label": decision.label(),
            "reason": sanitize_text(decision.reason, ref.path) or decision.label(),
            "threshold": decision.threshold,
        },
        "finding_count": sum(by_severity.values()),
        "by_severity": dict(sorted(
            by_severity.items(), key=lambda kv: _SEVERITY_ORDER.get(kv[0], -1))),
        "result": serialized,
    })
    if with_explain:
        document = build_explain_document(
            result, decision, root=ref.path,
        )
        for finding in document["findings"]:
            finding["target"] = ref.identity()
        document["target"] = ref.identity()
        outcome["explain"] = document
    return outcome


def _timeout_outcome(ref: TargetRef, timeout: float) -> Dict[str, Any]:
    outcome = _base_outcome(ref)
    outcome["error_type"] = "timeout"
    outcome["error"] = f"target scan exceeded the {timeout:g}s budget"
    return outcome


def normalize_workers(workers: Any) -> int:
    try:
        value = int(workers)
    except (TypeError, ValueError) as exc:
        raise BatchUsageError("--workers must be an integer") from exc
    if value < 1 or value > MAX_WORKERS:
        raise BatchUsageError(f"--workers must be between 1 and {MAX_WORKERS}")
    return value


def run_batch(
    refs: Sequence[TargetRef], *, workers: int = DEFAULT_WORKERS,
    fail_on: str = "critical", fail_on_incomplete: bool = False,
    use_baseline: bool = True, timeout: float = DEFAULT_TIMEOUT_S,
    with_explain: bool = True,
) -> List[Dict[str, Any]]:
    """Scan all targets; return outcomes in input order.

    A per-target timeout is applied while collecting each future. A timed-out
    worker is reported as an error outcome and its late result is discarded;
    the worker owns no shared state, so it cannot corrupt other outcomes.
    """
    count = normalize_workers(workers)
    kwargs = dict(fail_on=fail_on, fail_on_incomplete=fail_on_incomplete,
                  use_baseline=use_baseline, with_explain=with_explain)
    if count == 1:
        return [scan_target(ref, timeout=timeout, **kwargs) for ref in refs]

    outcomes: List[Optional[Dict[str, Any]]] = [None] * len(refs)
    executor = ThreadPoolExecutor(max_workers=count, thread_name_prefix="op-batch")
    futures: List[Tuple[int, Future, TargetRef]] = []
    try:
        for index, ref in enumerate(refs):
            future = executor.submit(scan_target, ref, timeout=timeout, **kwargs)
            futures.append((index, future, ref))
        for index, future, ref in futures:
            try:
                outcomes[index] = future.result(timeout=timeout)
            except FutureTimeout:
                outcomes[index] = _timeout_outcome(ref, timeout)
            except Exception as exc:  # noqa: BLE001 - belt and braces
                outcome = _base_outcome(ref)
                outcome["error_type"] = "scan-failed"
                outcome["error"] = _safe_error(ref, "scan-failed", exc)
                outcomes[index] = outcome
    finally:
        # wait=False: a timed-out worker must not hold the batch open. Workers
        # touch no shared mutable state, so letting one finish late is safe.
        executor.shutdown(wait=False)
    return [item for item in outcomes if item is not None]


def summarize(outcomes: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Aggregate real outcomes into the public summary block."""
    total = len(outcomes)
    errors = [o for o in outcomes if o["status"] == "error"]
    scanned = [o for o in outcomes if o["status"] == "scanned"]
    blocked = [o for o in outcomes if o["gate"] and o["gate"]["code"] == FINDINGS]
    clean = [o for o in scanned if o["gate"] and o["gate"]["code"] == OK]
    by_severity: Dict[str, int] = {}
    for outcome in scanned:
        for level, amount in (outcome["by_severity"] or {}).items():
            by_severity[level] = by_severity.get(level, 0) + amount

    if any(o["gate"] and o["gate"]["code"] == FINDINGS for o in scanned):
        code = FINDINGS
    elif errors or any(o["gate"] and o["gate"]["code"] == INCOMPLETE
                       for o in scanned):
        code = INCOMPLETE
    elif any(o["gate"] and o["gate"]["code"] == SCAN_FAILED for o in scanned):
        code = SCAN_FAILED
    else:
        code = OK
    return {
        "targets": total,
        "scanned": len(scanned),
        "errors": len(errors),
        "blocked": len(blocked),
        "clean": len(clean),
        "findings": sum(by_severity.values()),
        "by_severity": dict(sorted(
            by_severity.items(), key=lambda kv: _SEVERITY_ORDER.get(kv[0], -1))),
        "overall_code": code,
        "overall_label": {OK: "ALLOW", FINDINGS: "BLOCK", USAGE: "USAGE ERROR",
                          SCAN_FAILED: "SCAN FAILED", INCOMPLETE: "INCOMPLETE"}.get(
                              code, f"UNKNOWN({code})"),
        "reason": (
            f"{len(blocked)} target(s) blocked by findings; "
            f"{len(errors)} target(s) could not be scanned; "
            f"{len(clean)} clean."
        ),
    }


def build_batch_document(outcomes: Sequence[Dict[str, Any]], *, fmt: str,
                         workers: int, fail_on: str,
                         use_baseline: bool) -> Dict[str, Any]:
    """Build a versioned, private, machine-readable batch summary."""
    targets: List[Dict[str, Any]] = []
    for outcome in outcomes:
        view = {key: value for key, value in outcome.items()
                if key not in ("result", "explain")}
        if fmt == "explain":
            view["explain"] = outcome["explain"]
        else:
            view["result"] = outcome["result"]
        targets.append(view)
    return {
        "schema": BATCH_SCHEMA,
        "tool": "OpenProof",
        "tool_version": __version__,
        "format": fmt,
        "config": {
            "workers": workers, "fail_on": fail_on,
            "project_baseline": bool(use_baseline),
            "path_disclosure": False,
        },
        "summary": summarize(outcomes),
        "targets": targets,
        "notes": [
            "Targets are explicit local paths; nothing is uploaded and no "
            "GitHub API is called.",
            "Every finding carries its target id, redacted label and a one-way "
            "fingerprint; no absolute path is emitted.",
            "Exit codes: 1 any blocking finding, 4 incomplete target, "
            "3 scan failure, 0 all clean, 2 batch usage error.",
        ],
    }


def build_batch_sarif(outcomes: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Reuse :func:`build_sarif` with one run per successfully scanned target."""
    runs: List[Dict[str, Any]] = []
    failed: List[Dict[str, Any]] = []
    for outcome in outcomes:
        ref = outcome["target"]
        if outcome["status"] != "scanned" or outcome["result"] is None:
            failed.append({
                "id": ref["id"], "label": ref["label"],
                "error_type": outcome["error_type"],
            })
            continue
        # Reconstruct a ScanResult view from the already-redacted serialization
        # so SARIF uses the same mapping as a single-project scan. The injected
        # `target` tag is not a Finding field; strip it before from_dict().
        from .models import ScanResult

        payload = json.loads(json.dumps(outcome["result"]))
        for check in (payload.get("checks") or {}).values():
            for finding in check.get("findings") or ():
                finding.pop("target", None)
        result = ScanResult.from_dict(payload)
        run = build_sarif(result, include_path=False)["runs"][0]
        run["properties"] = {
            "openproofTarget": ref,
            "openproofGate": outcome["gate"]["code"],
            "executionSuccessful": outcome["gate"]["code"] == OK,
        }
        for item in run.get("results") or ():
            item.setdefault("properties", {})["openproofTarget"] = ref
        runs.append(run)
    summary = summarize(outcomes)
    return {
        "$schema": SARIF_SCHEMA,
        "version": SARIF_VERSION,
        "runs": runs,
        "properties": {
            "openproofBatch": {
                "schema": BATCH_SCHEMA,
                "tool": TOOL_NAME,
                "summary": summary,
                "failed_targets": failed,
                "path_disclosure": False,
            },
        },
    }


def render_batch_text(outcomes: Sequence[Dict[str, Any]]) -> str:
    """Compact terminal summary built from real outcomes only."""
    summary = summarize(outcomes)
    lines = [
        "OpenProof Batch Scan",
        "=" * 44,
        (f"Targets: {summary['targets']}  scanned {summary['scanned']}  "
         f"errors {summary['errors']}  findings {summary['findings']}"),
        "",
    ]
    for outcome in outcomes:
        ref = outcome["target"]
        if outcome["status"] == "scanned":
            gate = outcome["gate"] or {}
            detail = (f"{gate.get('label', '?')} (exit {gate.get('code', '?')})"
                      f"  findings {outcome['finding_count']}")
        else:
            detail = f"ERROR {outcome['error_type']}"
        lines.append(f"  {ref['id']}  {ref['label']:<32} {detail}")
        if outcome.get("error"):
            lines.append(f"       {outcome['error']}")
    lines.append("")
    lines.append(f"Batch gate: {summary['overall_label']} "
                 f"(exit {summary['overall_code']})")
    lines.append(f"Gate reason: {summary['reason']}")
    return "\n".join(lines) + "\n"
