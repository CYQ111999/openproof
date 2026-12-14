"""Project-local, opt-in baseline for known synthetic secrets.

Why this exists
---------------
A security scanner that ships its own test suite will always flag its own fake
credentials. The tempting fixes are all wrong:

* ignore ``tests/`` / ``fixtures/`` globally -> a real key committed to those
  directories would also be invisible;
* hard-code the known fake values into the tool -> every downstream project
  would inherit OpenProof's exceptions, lowering their detection;
* silently delete the findings -> the report can no longer account for them.

This module implements a fourth option: a **baseline file inside the scanned
project**. It is read only from the project being scanned, so installing
OpenProof can never suppress a finding in somebody else's repository. Each
entry is precise to an exact relative path plus the SHA-256 of the full source
line, so editing the line (even replacing a fake value with a real one) stops
the exception from applying. Suppressed findings are not deleted -- they are
moved to ``CheckResult.metrics["acknowledged_findings"]`` with their original
severity, location and the stated reason, and are therefore still visible in
the JSON and Markdown reports.

Trust rules (fail closed on trust, fail open on detection)
----------------------------------------------------------
* A missing baseline is a no-op.
* A malformed baseline suppresses nothing and records why.
* Conflicting duplicate entries (same match condition with a different reason,
  or the same file+line under different rules) reject the whole baseline with
  ``baseline_status: conflict``; no "first wins" ambiguity is allowed.
  Byte-identical duplicates are ignored with an explicit warning.
* Entry paths must be relative, contain no ``..`` segment and no drive letter.
* Only the ``secrets`` check is affected. Static/dependency/test findings can
  never be baselined away.
"""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .models import CheckResult, ScanResult

BASELINE_FILENAME = ".openproof-baseline.json"
BASELINE_VERSION = 1

# gitleaks uses its own RuleID vocabulary for the same secret families. A
# baseline entry written for one detector must also cover the other, otherwise
# installing gitleaks would silently re-open every acknowledged finding.
_CANONICAL_RULES: Dict[str, str] = {
    "aws_access_key": "aws_access_key",
    "aws-access-token": "aws_access_key",
    "aws-secret-access-key": "aws_access_key",
    "aws_access_token": "aws_access_key",
    "aws_secret_access_key": "aws_access_key",
    "github_token": "github_token",
    "github_pat": "github_token",
    "github-pat": "github_token",
    "github-fine-grained-pat": "github_token",
    "github-oauth": "github_token",
    "github-app-token": "github_token",
    "github-refresh-token": "github_token",
    "private_key_block": "private_key_block",
    "private_key": "private_key_block",
    "private-key": "private_key_block",
    "openai_api_key": "openai_api_key",
    "openai-api-key": "openai_api_key",
    "anthropic-api-key": "openai_api_key",
    "anthropic_api_key": "openai_api_key",
    "google_api_key": "google_api_key",
    "gcp-api-key": "google_api_key",
    "gcp_api_key": "google_api_key",
    "slack_token": "slack_token",
    "slack-webhook-url": "slack_token",
    "slack_webhook_url": "slack_token",
    "jwt_token": "jwt_token",
    "jwt": "jwt_token",
    "generic_secret_assignment": "generic_secret_assignment",
    "generic-api-key": "generic_secret_assignment",
    "generic_api_key": "generic_secret_assignment",
    "dotenv_credential": "dotenv_credential",
    "db_connection_uri": "db_connection_uri",
    "database-connection-string": "db_connection_uri",
    "database_connection_string": "db_connection_uri",
    "gcp-service-account": "private_key_block",
    "gcp_service_account": "private_key_block",
}


def canonical_rule(rule: Optional[str]) -> str:
    """Map a built-in or gitleaks rule name onto one canonical family."""
    key = (rule or "").strip().lower()
    return _CANONICAL_RULES.get(key, key)


def normalize_path(path: Optional[str]) -> str:
    """Safe repo-relative path, or '' for anything that is not a safe path.

    Validation treats BOTH separators as separators on every platform, so
    ``..\\..\\key`` cannot slip past the traversal check on POSIX (or
    ``../..\\key`` on Windows). The *returned* form is host-aware: on Windows
    both separators fold to ``/``, because detectors report ``tests\\x.py``
    there; on POSIX a backslash is a legal filename character, so it is kept
    verbatim. Without that distinction a baseline entry for ``a/b.py`` could
    acknowledge a finding from a *different* literal file named ``a\\b.py``.
    """
    if not path or not isinstance(path, str):
        return ""
    value = path.strip()
    probe = value.replace("\\", "/")
    if not probe or probe.startswith("/") or ":" in probe.split("/")[0]:
        return ""
    parts = probe.split("/")
    if any(part in ("", ".", "..") for part in parts):
        # A trailing slash is also rejected -- findings always name a file.
        return ""
    return probe if os.name == "nt" else value


def line_digest(line_text: str) -> str:
    """Stable, non-reversible fingerprint of one exact source line."""
    digest = hashlib.sha256(line_text.encode("utf-8", errors="replace")).hexdigest()
    return "sha256:" + digest


def finding_fingerprint(root: Path, file: Optional[str], line: Optional[int]) -> Optional[str]:
    """Fingerprint the current source line that produced a finding.

    ``None`` means the line could not be read, so no baseline entry may match.
    No secret value is stored; the digest is of the whole source line.
    """
    rel = normalize_path(file)
    if not rel or not isinstance(line, int) or line < 1:
        return None
    try:
        text = (root / rel).read_text(encoding="utf-8", errors="replace")
    except (OSError, ValueError):
        return None
    lines = text.splitlines()
    if line > len(lines):
        return None
    return line_digest(lines[line - 1])


@dataclass(frozen=True)
class BaselineEntry:
    path: str
    line_sha256: str
    reason: str
    rule: Optional[str] = None  # canonical rule; None = any rule on this line

    def to_dict(self) -> Dict[str, Any]:
        d: Dict[str, Any] = {
            "path": self.path,
            "line_sha256": self.line_sha256,
            "reason": self.reason,
        }
        if self.rule:
            d["rule"] = self.rule
        return d


@dataclass
class Baseline:
    entries: List[BaselineEntry] = field(default_factory=list)
    warning: str = ""
    present: bool = False
    file_sha256: Optional[str] = None
    read_error: str = ""
    # True when the file itself, or at least one of its entries, was rejected.
    # A purely informational warning (identical duplicate) leaves this False.
    invalid: bool = False
    # Set when two entries claim the same match condition (or the same
    # file+line under different rules) with conflicting configuration. Such a
    # baseline is rejected in full: ambiguity must never silently acknowledge
    # a finding.
    conflict: str = ""

    @property
    def size(self) -> int:
        return len(self.entries)


def _valid_digest(value: Any) -> bool:
    return (
        isinstance(value, str)
        and value.startswith("sha256:")
        and len(value) == 7 + 64
        and all(c in "0123456789abcdef" for c in value[7:])
    )


def load_baseline(project_root: Path) -> Baseline:
    """Load ``<project_root>/.openproof-baseline.json``.

    A missing file is normal (no exceptions). Any problem -- bad JSON, wrong
    version, unsafe path, missing field -- yields a baseline with zero entries
    and an explicit warning. A broken baseline must never suppress findings.
    """
    root = Path(project_root)
    path = root / BASELINE_FILENAME
    try:
        if not path.is_file():
            return Baseline()
    except OSError as exc:  # a broken symlink / permission error is not "missing"
        return Baseline(
            present=True,
            invalid=True,
            read_error=type(exc).__name__,
            warning=f"{BASELINE_FILENAME} could not be read: {type(exc).__name__}",
        )

    # One read: the digest is of the exact bytes on disk, so a later report can
    # be compared with the reviewed baseline to detect edits or forgery.
    try:
        raw_bytes = path.read_bytes()
    except (OSError, ValueError) as exc:
        return Baseline(
            present=True,
            invalid=True,
            read_error=type(exc).__name__,
            warning=f"{BASELINE_FILENAME} could not be read: {type(exc).__name__}",
        )
    file_digest = "sha256:" + hashlib.sha256(raw_bytes).hexdigest()
    try:
        data = json.loads(raw_bytes.decode("utf-8", errors="replace"))
    except (json.JSONDecodeError, ValueError) as exc:
        return Baseline(
            present=True, file_sha256=file_digest,
            invalid=True,
            read_error=type(exc).__name__,
            warning=f"{BASELINE_FILENAME} could not be read: {type(exc).__name__}",
        )
    if not isinstance(data, dict) or data.get("version") != BASELINE_VERSION:
        return Baseline(
            present=True, file_sha256=file_digest, invalid=True,
            warning=f"{BASELINE_FILENAME} has an unsupported version; no entries applied",
        )
    raw_entries = data.get("entries")
    if not isinstance(raw_entries, list):
        return Baseline(
            present=True, file_sha256=file_digest, invalid=True,
            warning=f"{BASELINE_FILENAME} has no entries list; no entries applied",
        )

    entries: List[BaselineEntry] = []
    # key -> (1-based index, entry); location -> (index, canonical rule).
    seen: Dict[Tuple[str, str, Optional[str]], Tuple[int, BaselineEntry]] = {}
    locations: Dict[Tuple[str, str], Tuple[int, Optional[str]]] = {}
    rejected = 0
    duplicates = 0
    conflicts: List[str] = []
    for idx, raw in enumerate(raw_entries, 1):
        if not isinstance(raw, dict):
            rejected += 1
            continue
        rel = normalize_path(raw.get("path"))
        digest = raw.get("line_sha256")
        reason = raw.get("reason")
        if not rel or not _valid_digest(digest) or not isinstance(reason, str) or not reason.strip():
            rejected += 1
            continue
        rule = raw.get("rule")
        if rule is not None and (not isinstance(rule, str) or not rule.strip()):
            rejected += 1
            continue
        canonical = canonical_rule(rule) if rule else None
        normalized_reason = reason.strip()[:300]
        key = (rel, digest, canonical)
        location = (rel, digest)
        prior_location = locations.get(location)
        if prior_location is not None and prior_location[1] != canonical:
            conflicts.append(
                f"entries {prior_location[0]} and {idx} target the same file+line "
                f"with different rules ({prior_location[1] or 'any'} vs "
                f"{canonical or 'any'})"
            )
            continue
        existing = seen.get(key)
        if existing is not None:
            if existing[1].reason == normalized_reason:
                # Exactly the same match condition *and* reason: nothing to
                # choose, so a warning is sufficient.
                duplicates += 1
                continue
            conflicts.append(
                f"entries {existing[0]} and {idx} share the same match condition "
                "but give different reasons"
            )
            continue
        entry = BaselineEntry(path=rel, line_sha256=digest,
                              reason=normalized_reason, rule=canonical)
        seen[key] = (idx, entry)
        locations[location] = (idx, canonical)
        entries.append(entry)
    if conflicts:
        # Fail closed: an ambiguous baseline never suppresses anything.
        detail = "; ".join(conflicts[:5])
        return Baseline(
            present=True,
            file_sha256=file_digest,
            invalid=True,
            conflict=detail,
            warning=(f"{BASELINE_FILENAME}: CONFLICT — duplicate entries with "
                     f"conflicting configuration — {detail}; no entries applied"),
        )
    notes = []
    if rejected:
        notes.append(f"{rejected} invalid entry/entries ignored")
    if duplicates:
        notes.append(f"{duplicates} identical duplicate entry/entries ignored "
                     "(same match condition and reason)")
    return Baseline(
        entries=entries,
        present=True,
        file_sha256=file_digest,
        invalid=bool(rejected),
        warning=f"{BASELINE_FILENAME}: " + "; ".join(notes) if notes else "",
    )


def _matches(entry: BaselineEntry, finding: Any, root: Path) -> bool:
    rel = normalize_path(getattr(finding, "file", None))
    if not rel or rel != entry.path:
        return False
    if entry.rule and canonical_rule(getattr(finding, "category", None)) != entry.rule:
        return False
    return finding_fingerprint(root, rel, getattr(finding, "line", None)) == entry.line_sha256


def apply_baseline(result: ScanResult, project_root: Path,
                   enabled: bool = True) -> Dict[str, Any]:
    """Move acknowledged secret findings into check metrics.

    Only the ``secrets`` check is touched. Every other check keeps all of its
    findings, so a baseline can never hide a code-quality, dependency or test
    failure. ``enabled=False`` (CLI ``--no-baseline``) acknowledges nothing and
    is recorded in the report, for audits that must not trust a local file.
    Returns a small stats dict for callers/tests.
    """
    root = Path(project_root)
    baseline = load_baseline(root) if enabled else Baseline()
    if baseline.conflict:
        status = "conflict"
    elif baseline.invalid:
        status = "invalid"
    elif not enabled:
        status = "disabled"
    elif baseline.present:
        status = "active"
    else:
        status = "not-present"
    stats: Dict[str, Any] = {
        "status": status,
        "entries_loaded": baseline.size if enabled else 0,
        "acknowledged": 0,
        "warning": baseline.warning,
        "file_sha256": baseline.file_sha256,
        "read_error": baseline.read_error,
        "conflict": baseline.conflict,
    }
    check = result.checks.get("secrets")
    if check is None:
        return stats

    raw_count = len(check.findings)
    check.metrics["baseline_status"] = status
    if baseline.file_sha256 and enabled:
        check.metrics["baseline_file_sha256"] = baseline.file_sha256
    if baseline.read_error and enabled:
        check.metrics["baseline_read_error"] = baseline.read_error
    if baseline.conflict and enabled:
        check.metrics["baseline_conflict"] = baseline.conflict
    if not enabled:
        check.metrics["baseline_disabled"] = True
    check.metrics["baseline_raw_findings"] = raw_count
    if not enabled:
        check.metrics["findings_after_baseline"] = raw_count
        return stats

    kept: List[Any] = []
    acknowledged: List[Dict[str, Any]] = []
    for finding in check.findings:
        matched = next((e for e in baseline.entries if _matches(e, finding, root)), None)
        if matched is None:
            kept.append(finding)
            continue
        fingerprint = finding_fingerprint(root, finding.file, finding.line)
        acknowledged.append({
            "severity": finding.severity.value,
            "category": finding.category,
            "file": finding.file,
            "line": finding.line,
            "evidence": finding.evidence,
            "line_sha256": fingerprint,
            "reason": matched.reason,
        })

    check.findings = kept
    check.metrics["baseline_entries_loaded"] = baseline.size
    # ``baseline_raw_findings`` was captured before any suppression; make the
    # post-baseline count explicit so no reader has to subtract acknowledged
    # entries by hand (and cannot mistake 31 raw findings for 31 blockers).
    check.metrics["findings_after_baseline"] = len(kept)
    if baseline.warning:
        check.metrics["baseline_warning"] = baseline.warning
    if acknowledged:
        check.metrics["acknowledged_findings"] = acknowledged
        stats["acknowledged"] = len(acknowledged)
        suffix = (f" ({len(acknowledged)} known synthetic fixture(s) acknowledged "
                  f"via {BASELINE_FILENAME}; see acknowledged_findings)")
        check.summary = (check.summary or "") + suffix
        if check.status.value == "FAIL" and not kept:
            # The check ran and produced findings; all of them were explicitly
            # acknowledged with a reason. PASS is now accurate, but the
            # acknowledged records remain in the report.
            check.status = check.status.__class__.PASS
    return stats


def render_acknowledged(check: CheckResult) -> List[str]:
    """Render the acknowledged findings as report lines (no schema change)."""
    rows = check.metrics.get("acknowledged_findings") or []
    if not rows:
        return []
    status = check.metrics.get("baseline_status", "-")
    digest = check.metrics.get("baseline_file_sha256")
    out = [
        "",
        f"**Acknowledged via project baseline (`{BASELINE_FILENAME}`): "
        f"{len(rows)}** — known synthetic fixtures. Original severity is kept "
        "for the record; these findings are excluded from the blocking gate.",
        "",
        f"- **Baseline status:** {status}"
        + (f"; **baseline file sha256:** `{digest}`" if digest else ""),
        f"- **Findings:** raw {check.metrics.get('baseline_raw_findings', len(rows))}, "
        f"acknowledged {len(rows)}, effective {len(check.findings)} "
        "(only effective findings can block the gate).",
        "",
        "| Severity | Rule | File | Line | Reason |",
        "|---|---|---|---:|---|",
    ]
    for row in rows[:40]:
        out.append(
            f"| {row.get('severity', '-')} | {row.get('category', '-')} | "
            f"`{row.get('file') or '-'}` | {row.get('line') or '-'} | "
            f"{str(row.get('reason', ''))[:220]} |"
        )
    if len(rows) > 40:
        out.append(f"| _... {len(rows) - 40} more in JSON_ | | | | |")
    out.append("")
    return out
