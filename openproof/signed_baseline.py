"""Signed (checksum-sealed) baseline of real findings for "new only" scans.

This is deliberately separate from :mod:`openproof.baseline`, which acknowledges
known *synthetic* secret fixtures inside a project. Here the baseline is a
portable snapshot of the findings from one scan; a later scan can compare
against it and let only genuinely new findings reach the blocking gate.

Design (stdlib only)
--------------------
* Each finding gets a stable ``id`` = SHA-256 of its canonical rule, safe
  repository-relative path, line, severity and a content digest. The content
  digest is the SHA-256 of the exact source line that produced the finding, or
  of the finding message when no real location exists. Neither the secret
  itself nor a local absolute path is stored.
* The whole document is sealed with a canonical SHA-256 checksum. It detects
  accidental damage and tampering with the JSON, but it is an integrity
  checksum, **not** a digital signature or an authentication guarantee: anyone
  can recompute it. Use ``--no-baseline`` style high-assurance scans when a
  project-local file must not be trusted.
* With ``--include-path`` the displayed ``file`` field may be absolute; the
  ``id`` always uses the repository-relative path, so snapshots stay
  comparable across machines.

Inspiration: Yelp/detect-secrets' baseline idea (hash-based finding identity
and a project-local JSON file). No source code was copied.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from .baseline import canonical_rule, line_digest, normalize_path
from .models import ScanResult
from .report_io import ReportWriteError, describe_os_error, write_text_files
from .risk_engine import assess

SCHEMA = "openproof-signed-baseline/1"
VERSION = 1
CHECKSUM_ALGORITHM = "sha256"


class SignedBaselineError(Exception):
    """The baseline cannot be trusted or written; the scan must not gate on it."""


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False)


def checksum_for(document: Dict[str, Any]) -> str:
    """SHA-256 over every field except ``checksum``, canonically encoded."""
    payload = {k: v for k, v in document.items() if k != "checksum"}
    return "sha256:" + hashlib.sha256(
        _canonical(payload).encode("utf-8", errors="replace")
    ).hexdigest()


def relative_path(file: Optional[str], root: Path) -> str:
    """Repository-relative, traversal-safe path used for finding identity."""
    if not file or not isinstance(file, str):
        return ""
    candidate = file
    if os.path.isabs(candidate):
        try:
            candidate = os.path.relpath(candidate, str(root))
        except (OSError, ValueError):
            return ""
    return normalize_path(candidate)


def content_digest(finding: Any, root: Path) -> str:
    """Digest of the source line, or of the message when no line is available."""
    rel = relative_path(getattr(finding, "file", None), root)
    line = getattr(finding, "line", None)
    if rel and isinstance(line, int) and line >= 1:
        try:
            lines = (root / rel).read_text(
                encoding="utf-8", errors="replace").splitlines()
        except (OSError, ValueError):
            lines = []
        if line <= len(lines):
            return line_digest(lines[line - 1])
    message = getattr(finding, "message", "") or ""
    return "sha256:" + hashlib.sha256(
        ("message:" + str(message)).encode("utf-8", errors="replace")
    ).hexdigest()


def finding_id(rule: str, rel: str, line: Optional[int], severity: str,
               digest: str) -> str:
    """Stable identity of one real finding (never includes the secret value)."""
    payload = [canonical_rule(rule), rel, line if isinstance(line, int) else None,
               severity, digest]
    return "sha256:" + hashlib.sha256(
        _canonical(payload).encode("utf-8", errors="replace")
    ).hexdigest()[:32]


def _finding_row(finding: Any, root: Path, include_path: bool) -> Dict[str, Any]:
    rel = relative_path(getattr(finding, "file", None), root)
    digest = content_digest(finding, root)
    rule = canonical_rule(getattr(finding, "category", None))
    severity = getattr(getattr(finding, "severity", None), "value", "INFO")
    line = getattr(finding, "line", None)
    if not isinstance(line, int) or line < 1:
        line = None
    # --include-path is the only switch that may put an absolute path into the
    # file. The identity itself always uses ``rel``.
    if include_path and rel:
        # Detectors report paths relative to the scanned project, not to the
        # process CWD. Anchor on the project root so the opt-in absolute path
        # really points at the scanned file even when run from elsewhere.
        display = str((root / rel).resolve())
    else:
        display = rel
    row: Dict[str, Any] = {
        "id": finding_id(rule, rel, line, str(severity), digest),
        "rule": rule,
        "severity": str(severity),
        "content_sha256": digest,
    }
    if display:
        row["file"] = display
    if line is not None:
        row["line"] = line
    return row


def build_baseline(result: ScanResult, project_root: Path,
                   include_path: bool = False) -> Dict[str, Any]:
    """Snapshot the *current real findings* of a completed scan."""
    root = Path(project_root)
    rows: List[Dict[str, Any]] = []
    for check in result.checks.values():
        for finding in check.findings:
            rows.append(_finding_row(finding, root, include_path))
    rows.sort(key=lambda row: (row["id"], row.get("file", ""), row.get("line") or 0))
    document: Dict[str, Any] = {
        "schema": SCHEMA,
        "version": VERSION,
        "findings": rows,
    }
    document["checksum_algorithm"] = CHECKSUM_ALGORITHM
    document["checksum"] = checksum_for(document)
    return document


def write_baseline(path: Path, document: Dict[str, Any]) -> Path:
    """Atomically write a sealed baseline; never leave a half-written file."""
    target = Path(path)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise SignedBaselineError(
            f"could not create baseline directory ({describe_os_error(exc)})"
        ) from exc
    try:
        write_text_files([(target, _canonical(document) + "\n")])
    except ReportWriteError as exc:
        raise SignedBaselineError(f"could not write baseline: {exc.reason}") from exc
    except OSError as exc:
        raise SignedBaselineError(
            f"could not write baseline ({describe_os_error(exc)})") from exc
    return target


def load_baseline(path: Path) -> Dict[str, Any]:
    """Load and verify a baseline, failing closed on any inconsistency."""
    target = Path(path)
    try:
        raw = target.read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError as exc:
        raise SignedBaselineError(f"baseline not found: {target.name}") from exc
    except OSError as exc:
        raise SignedBaselineError(
            f"could not read baseline ({describe_os_error(exc)})") from exc
    try:
        document = json.loads(raw)
    except (json.JSONDecodeError, ValueError) as exc:
        raise SignedBaselineError(f"baseline is not valid JSON: {type(exc).__name__}") from exc
    if not isinstance(document, dict):
        raise SignedBaselineError("baseline must be a JSON object")
    if document.get("schema") != SCHEMA or document.get("version") != VERSION:
        raise SignedBaselineError("baseline schema/version is not supported")
    if document.get("checksum_algorithm") != CHECKSUM_ALGORITHM:
        raise SignedBaselineError("baseline checksum algorithm is not supported")
    listed = document.get("findings")
    if not isinstance(listed, list):
        raise SignedBaselineError("baseline has no findings list")
    for row in listed:
        if (not isinstance(row, dict) or not isinstance(row.get("id"), str)
                or not row["id"].startswith("sha256:")):
            raise SignedBaselineError("baseline contains an invalid finding id")
    expected = document.get("checksum")
    if not isinstance(expected, str) or not expected.startswith("sha256:"):
        raise SignedBaselineError("baseline has no checksum")
    actual = checksum_for(document)
    if expected != actual:
        raise SignedBaselineError("baseline checksum mismatch (tampered or truncated)")
    return document


def known_ids(document: Dict[str, Any]) -> set:
    return {row["id"] for row in document["findings"]}


def apply_since_baseline(result: ScanResult, document: Dict[str, Any],
                         project_root: Path) -> Dict[str, Any]:
    """Move findings already present in the baseline into check metrics.

    Only genuinely new findings remain in ``check.findings`` and can reach the
    blocking gate. Known ones are still reported, with ``status: known``, under
    ``check.metrics["since_baseline_known_findings"]``.
    """
    root = Path(project_root)
    baseline_ids = known_ids(document)
    known: List[Dict[str, Any]] = []
    new_ids: List[str] = []
    total = 0
    for check in result.checks.values():
        kept: List[Any] = []
        check_known: List[Dict[str, Any]] = []
        check_new: List[str] = []
        for finding in check.findings:
            total += 1
            row = _finding_row(finding, root, include_path=False)
            if row["id"] in baseline_ids:
                item = dict(row)
                item["status"] = "known"
                check_known.append(item)
                known.append(item)
            else:
                check_new.append(row["id"])
                new_ids.append(row["id"])
                kept.append(finding)
        check.findings = kept
        if kept or check_known:
            check.metrics["since_baseline_status"] = "active"
            check.metrics["since_baseline_known_findings"] = check_known
            check.metrics["since_baseline_new_ids"] = check_new
        if check_known and not kept and check.status.value == "FAIL":
            # The check ran and produced findings; all of them are known. The
            # verdict is now PASS, but the known rows stay in report metrics.
            check.status = check.status.__class__.PASS
    # Keep the displayed risk consistent with the findings that can still
    # block. Without this, a known-only scan would show CRITICAL yet exit 0.
    result.risk = assess(result.checks)
    return {
        "status": "active",
        "raw_findings": total,
        "known": len(known),
        "new": len(new_ids),
        "known_findings": known,
        "new_ids": new_ids,
    }
