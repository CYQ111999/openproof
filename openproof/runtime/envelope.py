"""The adapter envelope: what a module is allowed to tell OpenProof.

``openproof-adapter/1`` is the only shape that crosses a process/transport
boundary. It is deliberately boring: five states, a list of rows, a list of
evidence references. No gate flags, no "required", no nested module objects --
those belong to the caller, not to the module.

Two rules carry most of the safety:

1. A row key must live inside the module's own namespace. A row that claims
   ``secrets`` cannot be produced by ``review.pr_agent``; the whole envelope is
   rejected instead of quietly dropping the row (dropping is how a fake PASS
   gets in).
2. The envelope must echo the module id and capability it was invoked with.
   A module cannot answer a different question than the one asked.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from ..models import CheckResult, CheckStatus, ScanResult, Severity

ENVELOPE_SCHEMA = "openproof-adapter/1"

# Rows are rendered by the UI; these are the only fields it may rely on.
ROW_STATUSES = tuple(s.value for s in CheckStatus)


class EnvelopeError(Exception):
    """The payload is not a valid ``openproof-adapter/1`` envelope."""


@dataclass(frozen=True)
class ResultItem:
    message: str
    file: Optional[str] = None
    line: Optional[int] = None
    severity: str = "INFO"
    confidence: str = "high"
    extra: Dict[str, Any] = field(default_factory=dict, compare=False)

    def to_dict(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {
            "message": self.message,
            "file": self.file,
            "line": self.line,
            "severity": self.severity,
            "confidence": self.confidence,
        }
        if self.extra:
            out["extra"] = dict(self.extra)
        return out


@dataclass(frozen=True)
class ResultRow:
    key: str
    title: str
    status: CheckStatus
    count: int = 0
    summary: str = ""
    items: Tuple[ResultItem, ...] = ()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "key": self.key,
            "title": self.title,
            "status": self.status.value,
            "count": self.count,
            "summary": self.summary,
            "items": [i.to_dict() for i in self.items],
        }


@dataclass(frozen=True)
class Envelope:
    schema: str
    module_id: str
    capability: str
    transport: str
    status: CheckStatus
    started_at: str
    finished_at: str
    duration_ms: int
    exit_code: int
    timed_out: bool
    rows: Tuple[ResultRow, ...]
    metrics: Dict[str, Any] = field(default_factory=dict, compare=False)
    evidence: Tuple[Dict[str, Any], ...] = ()
    error: Optional[str] = None
    notes: Tuple[str, ...] = ()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": self.schema,
            "module_id": self.module_id,
            "capability": self.capability,
            "transport": self.transport,
            "status": self.status.value,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "duration_ms": self.duration_ms,
            "exit_code": self.exit_code,
            "timed_out": self.timed_out,
            "rows": [r.to_dict() for r in self.rows],
            "metrics": dict(self.metrics),
            "evidence": [dict(e) for e in self.evidence],
            "error": self.error,
            "notes": list(self.notes),
        }

    def total_items(self) -> int:
        return sum(len(r.items) for r in self.rows)


    @classmethod
    def from_dict(cls, payload: Dict[str, Any]) -> "Envelope":
        """Rebuild an envelope we already wrote. No contract checks: this is our
        own output, and re-validating it would turn a read path into a gate."""
        rows: List[ResultRow] = []
        for raw in payload.get("rows") or []:
            items = tuple(
                ResultItem(
                    message=str(item.get("message", "")),
                    file=item.get("file"),
                    line=item.get("line"),
                    severity=str(item.get("severity", "INFO")),
                    confidence=str(item.get("confidence", "high")),
                    extra=dict(item.get("extra") or {}),
                )
                for item in (raw.get("items") or [])
            )
            rows.append(ResultRow(
                key=str(raw.get("key", "")),
                title=str(raw.get("title", "")),
                status=CheckStatus(str(raw.get("status", "SKIPPED"))),
                count=int(raw.get("count") or 0),
                summary=str(raw.get("summary") or ""),
                items=items,
            ))
        return cls(
            schema=str(payload.get("schema", ENVELOPE_SCHEMA)),
            module_id=str(payload.get("module_id", "")),
            capability=str(payload.get("capability", "")),
            transport=str(payload.get("transport", "")),
            status=CheckStatus(str(payload.get("status", "SKIPPED"))),
            started_at=str(payload.get("started_at") or ""),
            finished_at=str(payload.get("finished_at") or ""),
            duration_ms=int(payload.get("duration_ms") or 0),
            exit_code=int(payload.get("exit_code") or 0),
            timed_out=bool(payload.get("timed_out", False)),
            rows=tuple(rows),
            metrics=dict(payload.get("metrics") or {}),
            evidence=tuple(dict(e) for e in (payload.get("evidence") or [])),
            error=payload.get("error"),
            notes=tuple(str(n) for n in (payload.get("notes") or [])),
        )


def _require(cond: bool, message: str) -> None:
    if not cond:
        raise EnvelopeError(message)


_DRIVE_RE = re.compile(r"^[A-Za-z]:")


def _require_relative_path(path: Any, where: str) -> None:
    """Reject anything that could resolve outside the run directory.

    Splitting on ``/`` alone is not enough on Windows: ``"..\\evil"`` is a single
    element to ``str.split("/")``, yet ``Path(run_dir) / "..\\evil"`` walks out of
    the run directory. Both separators are treated as separators here, so the
    check means the same thing on every platform.
    """
    _require(isinstance(path, str) and path.strip() != "",
             f"{where} path is required")
    _require(not path.startswith(("/", "\\")), f"{where} path must be relative")
    _require(not _DRIVE_RE.match(path),
             f"{where} path must not carry a drive letter")
    parts = [p for p in re.split(r"[\\/]+", path) if p not in ("", ".")]
    _require(".." not in parts, f"{where} path must stay inside run_dir")


def _parse_items(raw: Any, row_key: str) -> Tuple[ResultItem, ...]:
    if raw is None:
        return ()
    _require(isinstance(raw, list), f"{row_key}: items must be a list")
    items: List[ResultItem] = []
    for i, entry in enumerate(raw):
        _require(isinstance(entry, dict), f"{row_key}: items[{i}] must be an object")
        severity = str(entry.get("severity", "INFO")).upper()
        _require(
            severity in {s.value for s in Severity},
            f"{row_key}: items[{i}] severity {severity!r} is not a known severity",
        )
        message = entry.get("message")
        _require(isinstance(message, str) and message.strip() != "",
                 f"{row_key}: items[{i}] message is required")
        line = entry.get("line")
        _require(line is None or isinstance(line, int),
                 f"{row_key}: items[{i}] line must be an integer or null")
        known = {"message", "file", "line", "severity", "confidence"}
        items.append(
            ResultItem(
                message=message,
                file=entry.get("file"),
                line=line,
                severity=severity,
                confidence=str(entry.get("confidence", "high")),
                extra={k: v for k, v in entry.items() if k not in known},
            )
        )
    return tuple(items)


def _parse_row(raw: Any, namespace: str, index: int) -> ResultRow:
    _require(isinstance(raw, dict), f"rows[{index}] must be an object")
    key = raw.get("key")
    _require(isinstance(key, str) and key, f"rows[{index}] key is required")
    _require(
        key == namespace or key.startswith(namespace + "."),
        f"rows[{index}] key {key!r} is outside the module namespace {namespace!r}",
    )
    status_raw = str(raw.get("status", "")).upper()
    _require(status_raw in ROW_STATUSES,
             f"rows[{index}] status {status_raw!r} is not one of {ROW_STATUSES}")
    count = raw.get("count", 0)
    _require(isinstance(count, int) and count >= 0,
             f"rows[{index}] count must be a non-negative integer")
    items = _parse_items(raw.get("items"), key)
    if count == 0 and items:
        count = len(items)
    return ResultRow(
        key=key,
        title=str(raw.get("title") or key),
        status=CheckStatus(status_raw),
        count=count,
        summary=str(raw.get("summary") or ""),
        items=items,
    )


def parse(payload: Dict[str, Any], *, module_id: str, capability: str,
          namespace: str) -> Envelope:
    """Validate a module payload against the contract.

    ``module_id`` / ``capability`` / ``namespace`` come from the manifest we
    actually invoked, not from the payload -- that is what makes the echo check
    meaningful.
    """
    _require(isinstance(payload, dict), "envelope must be a JSON object")
    _require(payload.get("schema") == ENVELOPE_SCHEMA,
             f"schema must be {ENVELOPE_SCHEMA!r}, got {payload.get('schema')!r}")
    _require(payload.get("module_id") == module_id,
             f"module_id mismatch: invoked {module_id!r}, "
             f"envelope says {payload.get('module_id')!r}")
    _require(payload.get("capability") == capability,
             f"capability mismatch: invoked {capability!r}, "
             f"envelope says {payload.get('capability')!r}")

    status_raw = str(payload.get("status", "")).upper()
    _require(status_raw in ROW_STATUSES,
             f"status {status_raw!r} is not one of {ROW_STATUSES}")

    rows_raw = payload.get("rows") or []
    _require(isinstance(rows_raw, list), "rows must be a list")
    rows = tuple(_parse_row(r, namespace, i) for i, r in enumerate(rows_raw))

    evidence_raw = payload.get("evidence") or []
    _require(isinstance(evidence_raw, list), "evidence must be a list")
    evidence: List[Dict[str, Any]] = []
    for i, ref in enumerate(evidence_raw):
        _require(isinstance(ref, dict), f"evidence[{i}] must be an object")
        _require_relative_path(ref.get("path"), f"evidence[{i}]")
        evidence.append(dict(ref))

    notes_raw = payload.get("notes") or []
    _require(isinstance(notes_raw, list), "notes must be a list")

    return Envelope(
        schema=ENVELOPE_SCHEMA,
        module_id=module_id,
        capability=capability,
        transport=str(payload.get("transport") or "subprocess"),
        status=CheckStatus(status_raw),
        started_at=str(payload.get("started_at") or ""),
        finished_at=str(payload.get("finished_at") or ""),
        duration_ms=int(payload.get("duration_ms") or 0),
        exit_code=int(payload.get("exit_code") or 0),
        timed_out=bool(payload.get("timed_out", False)),
        rows=rows,
        metrics=dict(payload.get("metrics") or {}),
        evidence=tuple(evidence),
        error=payload.get("error"),
        notes=tuple(str(n) for n in notes_raw),
    )


def synthesize_error(*, module_id: str, capability: str, transport: str,
                     error: str, exit_code: int = -1, timed_out: bool = False,
                     started_at: str = "", finished_at: str = "",
                     duration_ms: int = 0) -> Envelope:
    """Build an ERROR envelope for the cases where the module never spoke.

    Used when: the process could not start, it timed out, it exited non-zero
    without a payload, or the payload was unparseable. None of these may ever
    become SKIPPED -- SKIPPED means "we chose not to run", ERROR means "we ran
    and could not conclude".
    """
    return Envelope(
        schema=ENVELOPE_SCHEMA,
        module_id=module_id,
        capability=capability,
        transport=transport,
        status=CheckStatus.ERROR,
        started_at=started_at,
        finished_at=finished_at,
        duration_ms=duration_ms,
        exit_code=exit_code,
        timed_out=timed_out,
        rows=(),
        metrics={},
        evidence=(),
        error=error,
        notes=(),
    )


def from_scan_result(result: ScanResult, *, module_id: str = "verify.builtin",
                     capability: str = "scan") -> Envelope:
    """Wrap an existing :class:`ScanResult` in an envelope.

    This is the bridge that lets the built-in scanner appear as a module without
    changing ``ScanResult``, the reports, or the CLI output at all. Row keys are
    prefixed with the module namespace so they cannot collide with the five
    built-in check keys.

    The prefix must be ``ext.<id>`` with its dots intact -- the same string the
    manifest rule E-04 requires in ``checks_namespace``. Flattening the id to
    ``verify_builtin`` here would produce rows that our own parser rejects.
    """
    namespace = f"ext.{module_id}"
    rows: List[ResultRow] = []
    for key, check in result.checks.items():
        rows.append(_row_from_check(f"{namespace}.{key}", check))
    return Envelope(
        schema=ENVELOPE_SCHEMA,
        module_id=module_id,
        capability=capability,
        transport="in_process",
        status=_aggregate_status(result),
        started_at=result.scan_time,
        finished_at=result.scan_time,
        duration_ms=sum(c.duration_ms for c in result.checks.values()),
        exit_code=0,
        timed_out=False,
        rows=tuple(rows),
        metrics={
            "project_path": result.project_path,
            "risk": result.risk.to_dict() if result.risk else None,
            "recommendations": list(result.recommendations),
        },
        evidence=(),
        error=None,
        notes=(),
    )


def _row_from_check(key: str, check: CheckResult) -> ResultRow:
    items = tuple(
        ResultItem(
            message=f.message,
            file=f.file,
            line=f.line,
            severity=f.severity.value,
            confidence=f.confidence,
            extra={"evidence": f.evidence} if f.evidence else {},
        )
        for f in check.findings
    )
    return ResultRow(
        key=key,
        title=check.title,
        status=check.status,
        count=len(check.findings),
        summary=check.summary,
        items=items,
    )


def _aggregate_status(result: ScanResult) -> CheckStatus:
    """Same precedence as ``exit_codes.evaluate`` where they overlap.

    Kept local on purpose: ``evaluate`` decides an *exit code* from findings and
    thresholds, which is a different question from "what did this module
    conclude".
    """
    statuses = {c.status for c in result.checks.values()}
    if CheckStatus.FAIL in statuses:
        return CheckStatus.FAIL
    if CheckStatus.ERROR in statuses:
        return CheckStatus.ERROR
    if CheckStatus.SKIPPED in statuses:
        return CheckStatus.SKIPPED
    if CheckStatus.WARNING in statuses:
        return CheckStatus.WARNING
    if not statuses:
        return CheckStatus.SKIPPED
    return CheckStatus.PASS
