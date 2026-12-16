"""Local scan history and deterministic trend aggregation.

This module is deliberately additive:

* nothing writes history unless ``openproof history record`` is called;
* ``scan`` and ``batch`` keep their exact output, schema and exit-code
  behaviour;
* every record is derived from an existing, real OpenProof JSON document
  (single-repo report, batch summary or explain document);
* the only persisted fields are redacted summaries -- no raw finding text,
  absolute path or secret literal is stored;
* nothing here opens a socket or uploads data.

Records are appended as JSON Lines via staged atomic replacement. Aggregation
is a pure function of the record file: the same history always produces the
same document, with no generated-at timestamp to make two runs differ.
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from .exit_codes import (
    DEFAULT_FAIL_ON, FAIL_ON_LEVELS, INCOMPLETE, evaluate,
)
from .models import ScanResult
from .privacy import sanitize_text
from .utils import redact_secrets_in_text

HISTORY_SCHEMA = "openproof.history/1.0"
TRENDS_SCHEMA = "openproof.trends/1.0"
DEFAULT_HISTORY_DIRNAME = ".workbench/history"
RECORD_FILENAME = "records.jsonl"
SEVERITIES: Tuple[str, ...] = ("INFO", "LOW", "MEDIUM", "HIGH", "CRITICAL")
DEFAULT_TOP_N = 10


class HistoryError(ValueError):
    """Base class for local history problems (never a scan failure)."""


class HistoryInputError(HistoryError):
    """An input document is not a real OpenProof JSON output."""


def default_history_dir(root: Optional[Any] = None) -> Path:
    """Project-local default. Callers may pass any explicit D-drive directory."""
    return Path(root or Path.cwd()) / DEFAULT_HISTORY_DIRNAME


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _safe(value: Any, root: Any = None) -> Optional[str]:
    """Text that is safe to persist: paths and secret-shaped values removed."""
    if value is None:
        return None
    text = str(value)
    text = sanitize_text(text, root) or ""
    text = redact_secrets_in_text(text) or ""
    text = " ".join(text.split())
    return text or None


def _fingerprint(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8", errors="replace")).hexdigest()[:12]


def _rule_id(tool: Any, category: Any) -> str:
    tool_text = _safe(tool) or "unknown-tool"
    category_text = _safe(category) or "unknown-category"
    return f"{tool_text}/{category_text}"


def _summarize(entries: Iterable[Dict[str, Any]]) -> Dict[str, Any]:
    """Count real findings; emit fixed severity keys so charts need no guesses."""
    by_severity = {level: 0 for level in SEVERITIES}
    rules: Dict[str, Dict[str, Any]] = {}
    count = 0
    for entry in entries:
        count += 1
        level = str(entry.get("severity") or "INFO").upper()
        if level in by_severity:
            by_severity[level] += 1
        rule = _rule_id(entry.get("tool"), entry.get("category"))
        row = rules.setdefault(rule, {
            "rule_id": rule,
            "tool": _safe(entry.get("tool")) or "unknown-tool",
            "category": _safe(entry.get("category")) or "unknown-category",
            "count": 0,
        })
        row["count"] += 1
    return {
        "finding_count": count,
        "by_severity": by_severity,
        "rules": [rules[key] for key in sorted(rules,
                  key=lambda k: (-rules[k]["count"], k))],
    }


def _gate(code: int, label: str, reason: Optional[str], *,
          threshold: Optional[str] = None,
          blocking_findings: Optional[int] = None,
          max_severity: Optional[str] = None) -> Dict[str, Any]:
    return {
        "code": int(code),
        "label": _safe(label) or "UNKNOWN",
        "threshold": _safe(threshold),
        "reason": _safe(reason) or _safe(label) or "UNKNOWN",
        "blocking_findings": blocking_findings,
        "max_severity": max_severity,
    }


def _finding_views_from_result(document: Dict[str, Any]) -> List[Dict[str, Any]]:
    views: List[Dict[str, Any]] = []
    for check in (document.get("checks") or {}).values():
        if not isinstance(check, dict):
            continue
        for finding in check.get("findings") or ():
            if isinstance(finding, dict):
                views.append({
                    "tool": finding.get("tool"),
                    "category": finding.get("category"),
                    "severity": finding.get("severity"),
                })
    return views


def _scan_records(document: Dict[str, Any], source: str, *,
                  fail_on: str, fail_on_incomplete: bool) -> List[Dict[str, Any]]:
    result = ScanResult.from_dict(document)
    raw_path = str(document.get("project_path") or "")
    stem = Path(source).stem or "scan"
    redacted = not raw_path or "<redacted" in raw_path
    # A default scan report redacts project_path, so a hash of that placeholder
    # would merge different projects. When the path is redacted, correlate by
    # the report file name instead -- still only a digest, never a path.
    seed = f"source:{stem}" if redacted else raw_path
    safe_path = _safe(raw_path, raw_path)
    if redacted:
        label = f"{safe_path}/{stem}" if safe_path else f"<redacted-project-path>/{stem}"
    else:
        label = safe_path or "<redacted-project-path>"
    decision = evaluate(result, fail_on=fail_on,
                        fail_on_incomplete=fail_on_incomplete)
    return [new_record(
        source_kind="scan",
        source_file=source,
        source_schema_version=str(document.get("schema_version") or "1.0"),
        scan_time=document.get("scan_time"),
        target={
            "id": "s-" + _fingerprint(seed)[:8], "label": label,
            "fingerprint": _fingerprint(seed),
        },
        status="scanned",
        gate=_gate(decision.code, decision.label(), decision.reason,
                   threshold=decision.threshold,
                   blocking_findings=decision.blocking_findings,
                   max_severity=(decision.max_severity.value
                                 if decision.max_severity else None)),
        summary=_summarize(_finding_views_from_result(document)),
        error_type=None,
    )]


def _batch_records(document: Dict[str, Any], source: str) -> List[Dict[str, Any]]:
    targets = document.get("targets") or []
    if not isinstance(targets, list):
        raise HistoryInputError("batch document has no targets list")
    records: List[Dict[str, Any]] = []
    for index, item in enumerate(targets, 1):
        if not isinstance(item, dict):
            continue
        ref = item.get("target") or {}
        if not isinstance(ref, dict):
            ref = {}
        gate = item.get("gate") or {}
        code = gate.get("code") if isinstance(gate, dict) else None
        if code is None:
            code = INCOMPLETE
            reason = (item.get("error_type") or "target outcome has no gate")
        else:
            reason = gate.get("reason") if isinstance(gate, dict) else None
        status = item.get("status")
        if status not in ("scanned", "error"):
            status = "scanned" if isinstance(item.get("result"), dict) else "error"
        records.append(new_record(
            source_kind="batch",
            source_file=source,
            source_schema_version=str(document.get("schema") or "unknown"),
            scan_time=(item.get("result") or {}).get("scan_time")
            if isinstance(item.get("result"), dict) else None,
            target={
                "id": _safe(ref.get("id")) or f"t{index:02d}",
                "label": _safe(ref.get("label")) or "<redacted-target>",
                "fingerprint": _safe(ref.get("fingerprint"))
                or _fingerprint(f"{source}:{index}"),
            },
            status=str(status),
            gate=_gate(code, (gate.get("label") if isinstance(gate, dict) else None)
                       or ("INCOMPLETE" if code == INCOMPLETE else "UNKNOWN"),
                       reason,
                       threshold=(gate.get("threshold")
                                  if isinstance(gate, dict) else None),
                       blocking_findings=None,
                       max_severity=None),
            summary={"finding_count": int(item.get("finding_count") or 0),
                     "by_severity": _severity_counts(item.get("by_severity")),
                     "rules": _batch_rules(item.get("result"))},
            error_type=_safe(item.get("error_type")),
        ))
    return records


def _severity_counts(value: Any) -> Dict[str, int]:
    result = {level: 0 for level in SEVERITIES}
    if isinstance(value, dict):
        for key, amount in value.items():
            level = str(key).upper()
            if level in result and isinstance(amount, int):
                result[level] += amount
    return result


def _batch_rules(result: Any) -> List[Dict[str, Any]]:
    if not isinstance(result, dict):
        return []
    return _summarize(_finding_views_from_result(result))["rules"]


def _explain_records(document: Dict[str, Any], source: str) -> List[Dict[str, Any]]:
    gate = document.get("gate") or {}
    if not isinstance(gate, dict):
        gate = {}
    findings = []
    for item in document.get("findings") or ():
        if not isinstance(item, dict):
            continue
        rule = item.get("rule") or {}
        severity = item.get("severity") or {}
        findings.append({
            "tool": rule.get("tool") if isinstance(rule, dict) else None,
            "category": rule.get("category") if isinstance(rule, dict) else None,
            "severity": severity.get("level") if isinstance(severity, dict) else None,
        })
    stem = Path(source).stem or "explain"
    target_seed = f"explain:{stem}"
    return [new_record(
        source_kind="explain",
        source_file=source,
        source_schema_version=str(document.get("schema") or "unknown"),
        scan_time=document.get("scan_time"),
        target={
            "id": "e-" + _fingerprint(target_seed)[:8],
            "label": f"<redacted-explain>/{stem}",
            "fingerprint": _fingerprint(target_seed),
        },
        status="scanned",
        gate=_gate(gate.get("exit_code", INCOMPLETE), gate.get("label", "UNKNOWN"),
                   gate.get("reason"), threshold=gate.get("threshold"),
                   blocking_findings=gate.get("blocking_findings"),
                   max_severity=gate.get("max_severity")),
        summary=_summarize(findings),
        error_type=None,
    )]


def new_record(*, source_kind: str, source_file: str,
               source_schema_version: str, scan_time: Any,
               target: Dict[str, Any], status: str, gate: Dict[str, Any],
               summary: Dict[str, Any], error_type: Optional[str]) -> Dict[str, Any]:
    """Build one versioned record. Every text field is redacted here."""
    recorded_at = _utc_now()
    payload = {
        "source": {
            "kind": _safe(source_kind) or "unknown",
            "file": Path(source_file).name,
            "schema": _safe(source_schema_version) or "unknown",
        },
        "recorded_at": recorded_at,
        "scan_time": _safe(scan_time),
        "target": {
            "id": _safe(target.get("id")) or "unknown",
            "label": _safe(target.get("label")) or "<redacted-target>",
            "fingerprint": _safe(target.get("fingerprint")) or "none",
        },
        "status": _safe(status) or "scanned",
        "gate": gate,
        "summary": {
            "finding_count": int(summary.get("finding_count") or 0),
            "by_severity": _severity_counts(summary.get("by_severity")),
            "rules": [{"rule_id": _safe(r.get("rule_id")) or "unknown",
                       "tool": _safe(r.get("tool")) or "unknown-tool",
                       "category": _safe(r.get("category")) or "unknown-category",
                       "count": int(r.get("count") or 0)}
                      for r in (summary.get("rules") or [])
                      if isinstance(r, dict)],
        },
        "error_type": _safe(error_type),
        "notes": ["Local history only: no upload, no raw finding text."],
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"),
                           ensure_ascii=False)
    payload["schema"] = HISTORY_SCHEMA
    payload["record_id"] = "h-" + hashlib.sha256(
        (canonical + recorded_at).encode("utf-8")).hexdigest()[:16]
    return payload


def load_document(path: Any) -> Dict[str, Any]:
    """Read one real OpenProof JSON document from an explicit local path."""
    source = Path(path)
    if not source.is_file():
        raise HistoryInputError(f"input is not a file: {source.name}")
    try:
        document = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise HistoryInputError(
            f"could not read {source.name}: {type(exc).__name__}") from exc
    if not isinstance(document, dict):
        raise HistoryInputError(f"{source.name} is not a JSON object")
    return document


def records_from_document(document: Dict[str, Any], source: str, *,
                          fail_on: str = DEFAULT_FAIL_ON,
                          fail_on_incomplete: bool = False) -> List[Dict[str, Any]]:
    """Convert a recognized OpenProof document into history records."""
    if fail_on not in FAIL_ON_LEVELS:
        raise HistoryInputError(f"invalid fail-on value: {fail_on}")
    if document.get("schema") == "openproof.batch/1.0":
        return _batch_records(document, source)
    if document.get("schema") == "openproof.explain/1.0":
        return _explain_records(document, source)
    if "checks" in document and "schema_version" in document:
        return _scan_records(document, source, fail_on=fail_on,
                             fail_on_incomplete=fail_on_incomplete)
    raise HistoryInputError("unrecognized document; expected scan/batch/explain JSON")


def _atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=".records-", suffix=".tmp",
                                     dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_name, path)
    finally:
        if os.path.exists(temp_name):
            os.unlink(temp_name)


def append_records(records: Sequence[Dict[str, Any]], *,
                   history_dir: Any) -> Path:
    """Append JSONL records through one staged, atomic file replacement."""
    directory = Path(history_dir).resolve()
    target = directory / RECORD_FILENAME
    existing = b""
    if target.exists():
        if not target.is_file():
            raise HistoryError("history record path is not a file")
        try:
            existing = target.read_bytes()
        except OSError as exc:
            raise HistoryError(f"could not read history: {type(exc).__name__}") from exc
    addition = b"".join(
        (json.dumps(record, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")
        for record in records
    )
    if existing and not existing.endswith(b"\n"):
        existing += b"\n"  # salvage a truncated last line without editing its content
    try:
        _atomic_write(target, existing + addition)
    except OSError as exc:
        raise HistoryError(f"could not write history: {type(exc).__name__}") from exc
    return target


def load_records(history_dir: Any) -> Tuple[List[Dict[str, Any]], int]:
    """Read records; corrupt lines are counted and skipped, never fatal."""
    target = Path(history_dir).resolve() / RECORD_FILENAME
    if not target.is_file():
        return [], 0
    try:
        raw = target.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        raise HistoryError(f"could not read history: {type(exc).__name__}") from exc
    records: List[Dict[str, Any]] = []
    skipped = 0
    for line in raw.splitlines():
        if not line.strip():
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            skipped += 1
            continue
        if not isinstance(item, dict) or item.get("schema") != HISTORY_SCHEMA:
            skipped += 1
            continue
        records.append(item)
    return records, skipped


def clear_history(history_dir: Any) -> bool:
    """Remove all local records. Returns True if something was removed."""
    target = Path(history_dir).resolve() / RECORD_FILENAME
    if not target.exists():
        return False
    if not target.is_file():
        raise HistoryError("history record path is not a file")
    try:
        target.unlink()
    except OSError as exc:
        raise HistoryError(f"could not clear history: {type(exc).__name__}") from exc
    return True


def build_trends_document(records: Sequence[Dict[str, Any]], *,
                          skipped: int = 0,
                          top_n: int = DEFAULT_TOP_N) -> Dict[str, Any]:
    """Pure aggregation: identical history -> identical document bytes."""
    if top_n < 1 or top_n > 100:
        raise HistoryError("top_n must be between 1 and 100")
    timeline: List[Dict[str, Any]] = []
    severity_distribution = {level: 0 for level in SEVERITIES}
    rule_totals: Dict[str, Dict[str, Any]] = {}
    target_rows: Dict[Tuple[str, str], Dict[str, Any]] = {}

    ordered = sorted(records, key=lambda r: (
        str(r.get("recorded_at") or ""), str(r.get("record_id") or "")))
    for record in ordered:
        target = record.get("target") or {}
        gate = record.get("gate") or {}
        summary = record.get("summary") or {}
        if not isinstance(target, dict):
            target = {}
        if not isinstance(gate, dict):
            gate = {}
        if not isinstance(summary, dict):
            summary = {}
        target_id = str(target.get("id") or "unknown")
        fingerprint = str(target.get("fingerprint") or "none")
        by_severity = _severity_counts(summary.get("by_severity"))
        finding_count = int(summary.get("finding_count") or 0)
        view = {
            "record_id": _safe(record.get("record_id")) or "unknown",
            "recorded_at": _safe(record.get("recorded_at")),
            "scan_time": _safe(record.get("scan_time")),
            "source": {
                "kind": _safe((record.get("source") or {}).get("kind"))
                if isinstance(record.get("source"), dict) else None,
                "file": _safe((record.get("source") or {}).get("file"))
                if isinstance(record.get("source"), dict) else None,
            },
            "target": {
                "id": _safe(target_id) or "unknown",
                "label": _safe(target.get("label")) or "<redacted-target>",
                "fingerprint": _safe(fingerprint) or "none",
            },
            "status": _safe(record.get("status")) or "scanned",
            "gate": {
                "code": int(gate.get("code") or 0),
                "label": _safe(gate.get("label")) or "UNKNOWN",
                "threshold": _safe(gate.get("threshold")),
            },
            "finding_count": finding_count,
            "by_severity": by_severity,
            "error_type": _safe(record.get("error_type")),
        }
        timeline.append(view)
        for level, amount in by_severity.items():
            severity_distribution[level] += amount
        for rule in summary.get("rules") or ():
            if not isinstance(rule, dict):
                continue
            rule_id = _safe(rule.get("rule_id"))
            if not rule_id:
                continue
            row = rule_totals.setdefault(rule_id, {
                "rule_id": rule_id,
                "tool": _safe(rule.get("tool")) or "unknown-tool",
                "category": _safe(rule.get("category")) or "unknown-category",
                "count": 0,
            })
            row["count"] += int(rule.get("count") or 0)

        key = (target_id, fingerprint)
        row = target_rows.setdefault(key, {
            "id": view["target"]["id"],
            "label": view["target"]["label"],
            "fingerprint": view["target"]["fingerprint"],
            "scans": 0,
            "finding_count": 0,
            "first_recorded_at": view["recorded_at"],
            "last_recorded_at": view["recorded_at"],
            "first_finding_count": finding_count,
            "last_finding_count": finding_count,
            "delta": 0,
            "last_gate_code": view["gate"]["code"],
            "last_gate_label": view["gate"]["label"],
        })
        row["scans"] += 1
        row["finding_count"] += finding_count
        row["last_recorded_at"] = view["recorded_at"]
        row["last_finding_count"] = finding_count
        row["last_gate_code"] = view["gate"]["code"]
        row["last_gate_label"] = view["gate"]["label"]
        row["delta"] = row["last_finding_count"] - row["first_finding_count"]

    rules_top = sorted(rule_totals.values(),
                       key=lambda r: (-r["count"], r["rule_id"]))[:top_n]
    targets = [target_rows[key] for key in sorted(target_rows)]
    return {
        "schema": TRENDS_SCHEMA,
        "source_count": len(timeline),
        "skipped_records": int(skipped),
        "severity_distribution": severity_distribution,
        "rules_top": rules_top,
        "targets": targets,
        "timeline": timeline,
        "notes": [
            "Built only from local OpenProof history records; no upload and no network call.",
            "Corrupt or foreign records are skipped and counted, never invented.",
        ],
    }


def aggregate_history(history_dir: Any, *, top_n: int = DEFAULT_TOP_N) -> Dict[str, Any]:
    records, skipped = load_records(history_dir)
    return build_trends_document(records, skipped=skipped, top_n=top_n)
