"""Task reports: one model, two renderers, no network.

Design rules that the code below is built around:

* **The model is the contract.** Markdown and HTML are both generated from
  :class:`ReportModel`; neither renderer reads the task directory. That is what
  makes "the two outputs say the same thing" a testable property instead of a
  hope.
* **Untrusted text is escaped, and secrets are stripped before escaping.** A
  finding message can contain anything a module chose to print -- a token, a
  ``<script>`` tag, a path with the user's name in it.
* **A report never changes a verdict.** Rendering happens after the task record
  is final; if it fails, the caller reports the failure and the task keeps the
  verdict it earned.
* **Verified and unverified evidence look different.** An evidence row whose
  bytes no longer match its digest is rendered as UNVERIFIED, in both formats.
"""

from __future__ import annotations

import html
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from ..models import CheckStatus
from ..privacy import sanitize_text
from ..report_io import ReportWriteError, write_text_files
from ..utils import redact_secrets_in_text
from . import design
from .envelope import Envelope
from .eventlog import read_all
from .evidence import Evidence, EvidenceStore
from .taskstore import RESULT_FILENAME, Task, TaskError, events_path, find_task_directory

REPORT_SCHEMA = "openproof.report/1"
REPORTS_DIRNAME = "reports"
MARKDOWN_NAME = "report.md"
HTML_NAME = "report.html"

STATUS_ORDER = ("FAIL", "ERROR", "WARNING", "PASS", "SKIPPED")

# Human sentences for the event types the runner emits. An unknown type is
# rendered as-is rather than dropped: a report that hides events is worse than
# one that shows a raw identifier.
_EVENT_TEXT = {
    "TASK_CREATED": "task created",
    "TASK_STARTED": "execution started",
    "ADAPTER_STARTED": "module invoked",
    "ADAPTER_LOG": "module output captured",
    "ADAPTER_FINISHED": "module returned",
    "EVIDENCE_CREATED": "evidence recorded",
    "EVIDENCE_FAILED": "evidence could not be verified",
    "VERDICT_DECIDED": "verdict decided",
    "ARTIFACT_CREATED": "artifact written",
    "REPORT_CREATED": "report written",
    "TASK_SUCCEEDED": "task finished",
    "TASK_FAILED": "task failed",
    "TASK_CANCELLED": "task cancelled",
    "TASK_NOTE": "note",
}


class ReportError(Exception):
    """A report could not be built or written."""


# ---------------------------------------------------------------------------
# model
# ---------------------------------------------------------------------------

@dataclass
class ReportModel:
    schema: str
    task_id: str
    module_id: str
    module_version: str
    capability: str
    namespace: str
    transport: str
    subject: str
    created_at: str
    finished_at: str
    duration_ms: int
    state: str
    verdict: str
    exit_code: Optional[int]
    rows: List[Dict[str, Any]] = field(default_factory=list)
    evidence: List[Dict[str, Any]] = field(default_factory=list)
    events: List[Dict[str, Any]] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    not_run: List[Dict[str, str]] = field(default_factory=list)
    integrity_checked: bool = False
    integrity_failures: int = 0
    task_directory: str = ""
    generated_at: str = ""

    # -- derived -----------------------------------------------------------
    @property
    def item_count(self) -> int:
        return sum(r.get("count", 0) for r in self.rows)

    @property
    def evidence_recorded(self) -> int:
        """Rows that describe an artifact we actually stored."""
        return sum(1 for e in self.evidence if e.get("type") != "missing")

    @property
    def evidence_failed(self) -> int:
        return sum(1 for e in self.evidence if e.get("verified") is False)

    @property
    def headline(self) -> str:
        if self.state == "failed":
            return "Execution failed — this run has no verdict"
        if self.verdict == "FAIL":
            return "Defects found"
        if self.verdict == "ERROR":
            return "Could not conclude"
        if self.verdict == "WARNING":
            return "Completed with warnings"
        if self.verdict == "PASS":
            return "Clean"
        if self.verdict == "SKIPPED":
            return "Nothing was checked"
        return "No verdict recorded"

    @property
    def integrity_state(self) -> str:
        if not self.integrity_checked:
            return "unchecked"
        return "broken" if self.integrity_failures else "ok"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": self.schema,
            "task_id": self.task_id,
            "module": {"id": self.module_id, "version": self.module_version,
                       "capability": self.capability, "namespace": self.namespace,
                       "transport": self.transport},
            "subject": self.subject,
            "created_at": self.created_at,
            "finished_at": self.finished_at,
            "duration_ms": self.duration_ms,
            "state": self.state,
            "verdict": self.verdict,
            "exit_code": self.exit_code,
            "headline": self.headline,
            "rows": self.rows,
            "evidence": self.evidence,
            "events": self.events,
            "errors": self.errors,
            "warnings": self.warnings,
            "not_run": self.not_run,
            "integrity": {"checked": self.integrity_checked,
                          "failures": self.integrity_failures,
                          "state": self.integrity_state},
            "generated_at": self.generated_at,
        }


def _clean(text: Any, root: Optional[Path]) -> str:
    """Redact secrets, then local absolute paths, then coerce to str.

    Order matters: a secret that happens to *contain* a path must not survive as
    a half-redacted fragment.
    """
    if text is None:
        return ""
    value = redact_secrets_in_text(str(text)) or ""
    return sanitize_text(value, str(root)) if root else value


def _scrub_model(model: ReportModel, directory: Path) -> ReportModel:
    """Remove the task directory's absolute path from every rendered string.

    Error messages from the runner and the evidence store quote absolute paths
    ("... does not exist under D:\\..."). That is useful in a terminal and
    unwanted in a file that gets pasted into an issue.
    """
    needles = {str(directory), directory.as_posix(),
               str(directory).replace("\\", "/")}
    needles.discard("")

    def scrub(value: str) -> str:
        for needle in needles:
            if needle in value:
                value = value.replace(needle, "<task-dir>")
        return value

    for row in model.rows:
        row["summary"] = scrub(row["summary"])
        for item in row["items"]:
            item["message"] = scrub(item["message"])
            item["file"] = scrub(item["file"])
    for entry in model.evidence:
        entry["path"] = scrub(entry["path"])
        entry["problems"] = [scrub(p) for p in entry["problems"]]
    for entry in model.not_run:
        entry["reason"] = scrub(entry["reason"])
    for event in model.events:
        event["summary"] = scrub(event["summary"])
    model.errors = [scrub(e) for e in model.errors]
    model.warnings = [scrub(w) for w in model.warnings]
    # ``model.task_directory`` is deliberately left intact: it is not rendered,
    # and ``generate`` needs the real path to decide where to write.
    return model


def _event_summary(event: Dict[str, Any]) -> str:
    text = _EVENT_TEXT.get(event.get("type", ""), str(event.get("type", "")))
    data = event.get("data") or {}
    for key in ("reason", "detail", "note", "path", "verdict"):
        value = data.get(key)
        if value:
            return f"{text}: {value}"
    return text


def build_model(task_id: str, *, root: Optional[Path] = None,
                verify_evidence: bool = True) -> ReportModel:
    """Read a finished task directory and assemble the report model."""
    from . import registry

    root = Path(root) if root is not None else registry.default_root()
    directory = find_task_directory(task_id, root)
    task = _load_task(directory)
    envelope = _load_envelope(directory)
    events = read_all(events_path(directory))
    store = EvidenceStore(directory)

    integrity_checked = False
    failures = 0
    evidence_rows: List[Dict[str, Any]] = []
    if envelope is not None:
        for ref in envelope.evidence:
            evidence_id = str(ref.get("evidence_id", ""))
            record: Optional[Evidence] = store.get(evidence_id)
            problems: List[str] = []
            if record is not None and verify_evidence:
                integrity_checked = True
                if not store.verify_object(evidence_id):
                    problems.append("stored object missing or tampered")
                artifact = directory / record.path
                if not artifact.is_file():
                    problems.append("artifact missing")
                elif not store.recompute(evidence_id):
                    problems.append("artifact content changed")
            failures += 1 if problems else 0
            evidence_rows.append({
                "evidence_id": evidence_id,
                "type": _clean(ref.get("type", "artifact"), None),
                "path": _clean(ref.get("path", ""), None),
                "sha256": str(ref.get("sha256", "")),
                "bytes": record.size_bytes if record else 0,
                "verified": (not problems) if integrity_checked else None,
                "problems": problems,
            })
        # Evidence the module promised but the runner could not record never made
        # it into the envelope; the event log is where that fact lives.
        for event in events:
            if event.get("type") != "EVIDENCE_FAILED":
                continue
            data = event.get("data") or {}
            failures += 1
            integrity_checked = True
            evidence_rows.append({
                "evidence_id": "-",
                "type": "missing",
                "path": _clean(data.get("path", ""), None),
                "sha256": "",
                "bytes": 0,
                "verified": False,
                "problems": [_clean(data.get("reason", "not recorded"), None)],
            })

    finished_at = ""
    for event in reversed(events):
        if event.get("type") in ("TASK_SUCCEEDED", "TASK_FAILED", "TASK_CANCELLED"):
            finished_at = str(event.get("ts", ""))
            break
    if not finished_at and envelope is not None:
        finished_at = envelope.finished_at

    errors: List[str] = []
    warnings: List[str] = []
    if envelope is not None and envelope.error:
        errors.append(_clean(envelope.error, root))
    for event in events:
        data = event.get("data") or {}
        message = _clean(data.get("detail") or data.get("note") or data.get("reason") or "",
                         root)
        if not message:
            continue
        if event.get("level") == "error":
            errors.append(f"{_EVENT_TEXT.get(event.get('type'), event.get('type'))}: {message}")
        elif event.get("level") == "warning":
            warnings.append(f"{_EVENT_TEXT.get(event.get('type'), event.get('type'))}: {message}")

    rows: List[Dict[str, Any]] = []
    not_run: List[Dict[str, str]] = []
    if envelope is not None:
        for row in envelope.rows:
            items = [{
                "message": _clean(i.message, root),
                "file": _clean(i.file or "", root),
                "line": i.line,
                "severity": i.severity,
                "confidence": i.confidence,
            } for i in row.items]
            rows.append({"key": row.key, "title": row.title, "status": row.status.value,
                         "count": row.count, "summary": _clean(row.summary, root),
                         "items": items})
            if row.status is CheckStatus.SKIPPED:
                not_run.append({
                    "key": row.key,
                    "title": row.title,
                    "reason": _clean(row.summary or "no reason given", root),
                })

    # Prefer what the task recorded: a module may have been upgraded since, and
    # the report describes the run, not the current install.
    recorded_version = getattr(task, "module_version", "") or ""
    manifest = None if recorded_version else _manifest_for(task.module_id, root)
    model = ReportModel(
        schema=REPORT_SCHEMA,
        task_id=task.task_id,
        module_id=task.module_id,
        module_version=recorded_version or (manifest.get("version", "") if manifest else ""),
        capability=task.capability,
        namespace=_clean(manifest.get("checks_namespace", ""), None) if manifest else "",
        transport=envelope.transport if envelope else "",
        subject=_clean((task.subject or {}).get("locator", ""), root),
        created_at=task.created_at,
        finished_at=finished_at,
        duration_ms=envelope.duration_ms if envelope else 0,
        state=task.state,
        verdict=task.verdict or "",
        exit_code=task.verdict_code,
        rows=rows,
        evidence=evidence_rows,
        events=[{"seq": e.get("seq"), "ts": e.get("ts"),
                 "type": e.get("type"), "level": e.get("level"),
                 "summary": _clean(_event_summary(e), root)} for e in events],
        errors=_collapse_related(_dedupe(errors)),
        warnings=_collapse_related(_dedupe(warnings)),
        not_run=not_run,
        integrity_checked=integrity_checked,
        integrity_failures=failures,
        task_directory=str(directory),
        generated_at=_now(),
    )
    return _scrub_model(model, directory)


def _signature(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()[-72:]


def _collapse_related(values: Iterable[str]) -> List[str]:
    """Keep one message per fact.

    A single integrity failure is normally reported three times: by the runner,
    by the evidence store and by the task record. They differ only in their
    prefix ("evidence integrity failure: ", "task failed: ", ...), so a report
    that prints all three turns one problem into three. Messages are grouped by
    their last 72 characters and the most informative wording wins.
    """
    items = [v for v in values if v]
    if len(items) < 2:
        return items
    chosen, seen = set(), set()
    for text in sorted(items, key=len, reverse=True):
        sig = _signature(text)
        if sig in seen:
            continue
        seen.add(sig)
        chosen.add(text)
    return [text for text in items if text in chosen]


def _dedupe(values: Iterable[str]) -> List[str]:
    seen: List[str] = []
    for value in values:
        if value and value not in seen:
            seen.append(value)
    return seen


def _now() -> str:
    from ..models import utc_now_iso

    return utc_now_iso()


def _load_task(directory: Path) -> Task:
    from .taskstore import load_task

    return load_task(directory)


def _load_envelope(directory: Path) -> Optional[Envelope]:
    runs = directory / "runs"
    if not runs.is_dir():
        return None
    for candidate in sorted(runs.iterdir(), reverse=True):
        result_file = candidate / RESULT_FILENAME
        if result_file.is_file():
            try:
                return Envelope.from_dict(
                    json.loads(result_file.read_text(encoding="utf-8")))
            except (ValueError, TypeError, OSError):
                return None
    return None


def _manifest_for(module_id: str, root: Path) -> Optional[Dict[str, Any]]:
    """Best-effort version/namespace lookup; a missing module is not an error."""
    from . import registry

    for entry in registry.discover(root=root):
        if entry.id == module_id:
            return {"version": entry.manifest.version,
                    "checks_namespace": entry.manifest.checks_namespace}
    return None


# ---------------------------------------------------------------------------
# markdown
# ---------------------------------------------------------------------------

def _md_text(value: Any) -> str:
    """Neutralise Markdown's dangerous substrate: raw HTML and code-span escapes.

    A finding message is text a module chose. Left alone, ``<script>`` in a
    message executes in any Markdown viewer that allows raw HTML, and a stray
    backtick turns the rest of the line into a code span.
    """
    text = "" if value is None else str(value)
    return (text.replace("\\", "\\\\").replace("`", "\\`")
                .replace("<", "&lt;").replace(">", "&gt;"))


def _md_cell(text: Any) -> str:
    """Escape a value for a table cell: pipes break columns, newlines break rows."""
    return " ".join(_md_text(text).replace("|", "\\|").split())


def render_markdown(model: ReportModel) -> str:
    lines: List[str] = []
    add = lines.append
    add(f"# OpenProof report - {model.task_id}")
    add("")
    add(f"**{_md_text(model.headline)}**")
    add("")

    # -- overview ---------------------------------------------------------
    add("## 1. Task")
    add("")
    add("| Field | Value |")
    add("| --- | --- |")
    add(f"| Task id | `{_md_cell(model.task_id)}` |")
    add(f"| Created | {_md_cell(model.created_at)} |")
    add(f"| Finished | {_md_cell(model.finished_at or '-')} |")
    add(f"| Duration | {model.duration_ms} ms |")
    add(f"| State | **{_md_cell(model.state)}** |")
    add(f"| Verdict | **{_md_cell(model.verdict or 'none')}** |")
    add(f"| Exit code | {'' if model.exit_code is None else model.exit_code} |")
    add(f"| Module | `{_md_cell(model.module_id)}`"
        f"{(' v' + _md_cell(model.module_version)) if model.module_version else ''} |")
    add(f"| Capability | `{_md_cell(model.capability)}` |")
    add(f"| Namespace | `{_md_cell(model.namespace or '-')}` |")
    add(f"| Transport | {_md_cell(model.transport or '-')} |")
    add(f"| Subject | `{_md_cell(model.subject or '-')}` |")
    add("")

    # -- integrity --------------------------------------------------------
    add("## 2. Evidence integrity")
    add("")
    if model.integrity_state == "broken":
        add(f"**BROKEN** - {model.integrity_failures} evidence record(s) failed "
            f"verification. This run cannot be trusted.")
    elif model.integrity_state == "ok":
        add("**OK** - every recorded artifact still matches its digest.")
    else:
        add("Not checked - the run recorded no evidence.")
    add("")

    # -- checks -----------------------------------------------------------
    add("## 3. Checks")
    add("")
    if model.rows:
        add("| Check | Status | Items | Summary |")
        add("| --- | --- | --- | --- |")
        for row in model.rows:
            add(f"| {_md_cell(row['key'])} | **{row['status']}** | {row['count']} "
                f"| {_md_cell(row['summary'] or '-')} |")
    else:
        add("_The module reported no checks._")
    add("")

    # -- findings ---------------------------------------------------------
    add("## 4. Findings")
    add("")
    with_items = [r for r in model.rows if r["items"]]
    if not with_items:
        add("_No findings._")
        add("")
    for row in with_items:
        add(f"### {_md_cell(row['title'])} ({row['status']}, {len(row['items'])})")
        add("")
        for item in row["items"]:
            location = item["file"]
            if item["line"]:
                location = f"{location}:{item['line']}" if location else str(item["line"])
            where = f" `{_md_cell(location)}`" if location else ""
            add(f"- **{_md_text(item['severity'])}**{where} - "
                f"{_md_text(item['message'])} "
                f"_(confidence: {_md_text(item['confidence'])})_")
        add("")

    # -- evidence ---------------------------------------------------------
    add("## 5. Evidence")
    add("")
    if model.evidence:
        add("| Evidence id | Type | Path | Bytes | Status |")
        add("| --- | --- | --- | --- | --- |")
        for item in model.evidence:
            if item["verified"] is True:
                status = "verified"
            elif item["verified"] is False:
                status = "UNVERIFIED: " + "; ".join(item["problems"])
            else:
                status = "not checked"
            add(f"| `{_md_cell(item['evidence_id'])}` | {_md_cell(item['type'])} "
                f"| `{_md_cell(item['path'])}` | {item['bytes']} | {_md_cell(status)} |")
    else:
        add("_No evidence recorded._")
    add("")

    # -- not run ----------------------------------------------------------
    add("## 6. Not run")
    add("")
    if model.not_run:
        for entry in model.not_run:
            add(f"- `{_md_cell(entry['key'])}` - {_md_text(entry['reason'])}")
    else:
        add("_Every declared check ran._")
    add("")

    # -- errors / warnings ------------------------------------------------
    add("## 7. Errors and warnings")
    add("")
    if not model.errors and not model.warnings:
        add("_None._")
    for message in model.errors:
        add(f"- **ERROR** {_md_text(message)}")
    for message in model.warnings:
        add(f"- **WARNING** {_md_text(message)}")
    add("")

    # -- events -----------------------------------------------------------
    add("## 8. Event log")
    add("")
    if model.events:
        add("| Seq | Time | Type | Detail |")
        add("| --- | --- | --- | --- |")
        for event in model.events:
            add(f"| {_md_cell(event['seq'])} | {_md_cell(event['ts'])} | "
                f"`{_md_text(event['type'])}` "
                f"| {_md_cell(event['summary'])} |")
    else:
        add("_No events recorded._")
    add("")

    add("---")
    add("")
    add(f"Generated by OpenProof at {model.generated_at}. "
        f"This report describes one task record; it is not a general verdict on "
        f"the project.")
    add("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# html
# ---------------------------------------------------------------------------

_VERDICT_CLASS = {"PASS": "v-pass", "FAIL": "v-fail", "WARNING": "v-warn",
                  "ERROR": "v-error", "SKIPPED": "v-skip"}
_STATE_CLASS = {"succeeded": "v-pass", "failed": "v-fail", "cancelled": "v-skip",
                "queued": "v-muted", "running": "v-muted"}
_VERDICT_TONE = {"PASS": "pass", "FAIL": "fail", "WARNING": "warn",
                 "ERROR": "error", "SKIPPED": "neutral"}
_SEV_ICON = {"critical": "fail", "high": "fail", "medium": "warn",
             "low": "dot", "info": "dot"}

_VERDICT_NOTE = {
    "PASS": "Every check that ran came back clean.",
    "FAIL": "The checks found problems that need attention.",
    "WARNING": "The checks ran but flagged something to review.",
    "ERROR": "The module ran, but no conclusion can be drawn from it.",
    "SKIPPED": "Nothing was actually checked in this run.",
}


def _verdict_note(model: "ReportModel") -> str:
    """The one-line reading under the verdict word.

    Deliberately not the headline: the headline is already the page title, and
    printing the same sentence twice makes the page feel padded.
    """
    if model.state == "failed":
        return "The run ended before a conclusion could be recorded."
    return _VERDICT_NOTE.get((model.verdict or "").upper(),
                             "No verdict was recorded for this run.")


def _esc(value: Any) -> str:
    return design.escape(value)


def _clock(value: Any) -> str:
    """Trim an ISO timestamp to HH:MM:SS.mmm. The full value stays in a title."""
    text = str(value or "")
    if "T" not in text:
        return text
    clock = text.split("T", 1)[1].rstrip("Z")
    for sep in ("+", "-"):
        clock = clock.split(sep)[0]
    return clock[:12]


def _stamp(value: Any) -> str:
    """A timestamp for a fact cell: no microseconds, no T, no Z.

    Microsecond ISO strings wrap in a 196px cell and read like machine noise;
    the exact value is still one hover away.
    """
    text = str(value or "")
    if "T" not in text:
        return text or "-"
    date, rest = text.split("T", 1)
    clock = rest.rstrip("Z")
    for sep in ("+", "-"):
        clock = clock.split(sep)[0]
    return f"{date} {clock[:8]}"


def _middle(text: str, limit: int = 62) -> str:
    """Shorten a long path in the masthead, keeping both ends recognisable."""
    if len(text) <= limit:
        return text
    head = limit * 2 // 5
    tail = limit - head - 1
    return f"{text[:head]}…{text[-tail:]}"


def _rail(model: ReportModel) -> str:
    trust = ""
    if model.integrity_state == "broken":
        trust = '<span class="badge unverified">untrusted</span>'
    return (
        '<header class="rail"><div class="rail-in">'
        f'<div class="brand"><span class="brand-mark">{design.icon("brand", 18)}</span>'
        '<span class="brand-word">OpenProof</span>'
        '<span class="brand-tag">report</span></div>'
        '<div class="rail-gap"></div>'
        f'<div class="rail-meta">{trust}<code>{_esc(model.task_id)}</code>'
        '<span class="rail-dot"></span>'
        f'<span class="hide-sm">generated {_esc(_clock(model.generated_at))}</span>'
        "</div></div></header>"
    )


def _readings(model: ReportModel) -> List[str]:
    """The three questions this report answers. They are never merged."""
    state = model.state or "unknown"
    verdict = (model.verdict or "").upper()
    state_note = f"{model.duration_ms} ms"
    verdict_note = ("no exit recorded" if model.exit_code is None
                    else f"exit {model.exit_code}")
    integrity = model.integrity_state
    if integrity == "ok":
        integ_value, integ_cls = "verified", "v-pass"
        integ_note = f"{model.evidence_recorded} artifact(s) match their digest"
    elif integrity == "broken":
        integ_value, integ_cls = "BROKEN", "v-fail"
        integ_note = f"{model.integrity_failures} record(s) failed"
    else:
        integ_value, integ_cls = "not checked", "v-muted"
        integ_note = ("no evidence was recorded" if not model.evidence
                      else "verification disabled for this render")

    cells = [
        ("execution", "clock", state, _STATE_CLASS.get(state, "v-muted"), state_note),
        ("verdict", "shield", verdict.lower() or "none",
         _VERDICT_CLASS.get(verdict, "v-muted"), verdict_note),
        ("evidence integrity", "hash", integ_value, integ_cls, integ_note),
    ]
    out = []
    for label, glyph, value, css, note in cells:
        out.append(
            f'<div class="axis"><div class="axis-k">{design.icon(glyph, 12)}'
            f"{_esc(label)}</div>"
            f'<div class="axis-v {css}">{_esc(value)}</div>'
            f'<div class="axis-note">{_esc(note)}</div></div>'
        )
    return out


def _spectrum(model: ReportModel) -> str:
    """A segmented bar of check outcomes: the fastest read of the whole run."""
    counts: Dict[str, int] = {}
    for row in model.rows:
        key = str(row.get("status") or "SKIPPED").upper()
        counts[key] = counts.get(key, 0) + 1
    total = sum(counts.values())
    if not total:
        return ""
    segs = []
    for status in STATUS_ORDER:
        count = counts.get(status, 0)
        if not count:
            continue
        segs.append(f'<span class="seg {status.lower()}" style="flex:{count}"></span>')
    legend = []
    for status in STATUS_ORDER:
        count = counts.get(status, 0)
        if not count:
            continue
        legend.append(
            f'<span><i class="seg {status.lower()}"></i>{_esc(status)} <b>{count}</b></span>'
        )
    label = ", ".join(f"{s} {counts[s]}" for s in STATUS_ORDER if counts.get(s))
    return (
        f'<div class="spectrum"><div class="spec-bar" role="img" '
        f'aria-label="{_esc(label)}">{"".join(segs)}</div>'
        f'<div class="legend">{"".join(legend)}</div></div>'
    )


def _check_table(model: ReportModel) -> List[str]:
    if not model.rows:
        return ['<p class="quiet">The module reported no checks.</p>']
    out = [
        '<div class="panel"><div class="tbl-wrap"><table class="tbl">',
        '<caption class="sr-only">Checks reported by the module</caption>',

        '<thead><tr><th>Check</th><th class="w-st">Status</th>'
        '<th class="num w-num">Items</th>'
        '<th class="w-sum">Summary</th></tr></thead><tbody>',
    ]
    for row in model.rows:
        status = str(row.get("status") or "").upper()
        out.append(
            f'<tr class="row-{_esc(status.lower())}">'
            f'<td><div class="finding-title">{_esc(row.get("title"))}</div>'
            f'<div class="finding-key">{_esc(row.get("key"))}</div></td>'
            f'<td>{design.badge(status)}</td>'
            f'<td class="num">{_esc(row.get("count"))}</td>'
            f'<td class="dim col-sum">{_esc(row.get("summary") or "-")}</td></tr>'
        )
    out.append("</tbody></table></div></div>")
    return out


def _findings(model: ReportModel) -> List[str]:
    groups = [r for r in model.rows if r.get("items")]
    if not groups:
        return ['<p class="quiet">No findings were reported.</p>']
    out = ['<div class="panel">']
    for row in groups:
        status = str(row.get("status") or "").upper()
        items = row["items"]
        opened = " open" if status in ("FAIL", "ERROR", "WARNING") else ""
        out.append(f'<details class="finding-group"{opened}><summary>')
        out.append(f'<span class="chev">{design.icon("chev", 12)}</span>')
        out.append(f'<span class="finding-title">{_esc(row.get("title"))}</span>')
        out.append(design.badge(status))
        out.append(f'<span class="finding-key">{_esc(row.get("key"))}</span>')
        out.append('<span class="grow" style="flex:1"></span>')
        out.append(f'<span class="finding-key">{len(items)} item(s)</span>')
        out.append("</summary><ul class=\"finding-list\">")
        for item in items:
            severity = str(item.get("severity") or "").lower()
            location = item.get("file") or ""
            if item.get("line"):
                location = f"{location}:{item['line']}" if location else str(item["line"])
            loc_html = (f'<code class="loc">{_esc(location)}</code>' if location else "")
            conf = item.get("confidence")
            conf_html = (f'<span class="conf">confidence {_esc(conf)}</span>'
                         if conf not in (None, "") else "")
            out.append(
                f'<li class="finding sev-{_esc(severity or "info")}">'
                f'<span class="finding-ico">{design.icon(_SEV_ICON.get(severity, "dot"), 13)}</span>'
                f'<div><p class="finding-msg">{_esc(item.get("message"))}</p>'
                f'<div class="finding-meta">{loc_html}{conf_html}'
                f'{design.tag(severity or "unspecified", "")}</div></div></li>'
            )
        out.append("</ul></details>")
    out.append("</div>")
    return out


def _evidence(model: ReportModel) -> List[str]:
    state = model.integrity_state
    if state == "ok":
        head_badge = '<span class="badge verified">verified</span>'
        head_text = ("Every recorded artifact still hashes to the digest stored "
                     "with it.")
    elif state == "broken":
        head_badge = '<span class="badge unverified">untrusted</span>'
        head_text = (f"{model.integrity_failures} record(s) failed verification. "
                     "The artifacts below no longer describe what the module "
                     "produced.")
    else:
        head_badge = '<span class="badge unchecked">not checked</span>'
        head_text = ("Nothing was verified for this run, so nothing here should "
                     "be treated as proof.")

    out = ['<div class="panel">',
           '<div class="panel-hd">',
           f'<span class="panel-t">Integrity</span>{head_badge}',
           '<span class="grow" style="flex:1"></span>',
           f'<span class="sec-meta">{model.evidence_recorded} recorded'
           + (f" &middot; {model.evidence_failed} failed"
              if model.evidence_failed else "") + "</span></div>",
           '<div class="panel-bd">',
           f'<p class="lede">{_esc(head_text)}</p>']
    if model.evidence:
        squares = []
        for item in model.evidence:
            if item["verified"] is True:
                cls, note = "ok", "verified"
            elif item["verified"] is False:
                cls, note = "bad", "unverified"
            else:
                cls, note = "un", "not checked"
            squares.append(f'<i class="{cls}" title="{_esc(item["path"])}: {note}"></i>')
        out.append(f'<div class="evmeter" role="img" aria-label="evidence integrity">'
                   f'{"".join(squares)}</div>')

        out.append('<div class="tbl-wrap"><table class="tbl">')
        out.append('<caption class="sr-only">Recorded evidence and its verification '
                   'status</caption>')

        out.append('<thead><tr><th class="w-ev">Evidence</th>'
                   '<th class="w-type">Type</th><th>Path</th>'
                   '<th class="num w-bytes">Bytes</th>'
                   '<th class="w-ver">Verification</th></tr></thead><tbody>')
        for item in model.evidence:
            if item["verified"] is True:
                verdict_cell = '<span class="badge verified">verified</span>'
            elif item["verified"] is False:
                verdict_cell = '<span class="badge unverified">unverified</span>'
                if item["problems"]:
                    verdict_cell += (f'<p class="problem">'
                                     f'{_esc("; ".join(item["problems"]))}</p>')
            else:
                verdict_cell = '<span class="badge unchecked">not checked</span>'
            sha = item.get("sha256") or ""
            sha_html = (f'<div class="hash" title="{_esc(sha)}">{_esc(sha[:16])}…</div>'
                        if sha else "")
            out.append(
                f'<tr><td class="ev-id"><code>{_esc(item["evidence_id"])}</code>'
                f'{sha_html}</td>'
                f'<td class="dim col-type">{_esc(item["type"])}</td>'
                f'<td class="ev-path"><code>{_esc(item["path"])}</code></td>'
                f'<td class="num col-bytes">{_esc(item["bytes"])}</td>'
                f"<td>{verdict_cell}</td></tr>"
            )
        out.append("</tbody></table></div>")
    else:
        out.append('<p class="quiet">This run produced no evidence artifacts.</p>')
    out.append("</div></div>")
    return out


def _not_run(model: ReportModel) -> List[str]:
    if not model.not_run:
        return ['<p class="quiet">Every declared check ran.</p>']
    out = ['<div class="panel"><div class="panel-bd tight"><ul class="finding-list">']
    for entry in model.not_run:
        out.append(
            f'<li class="finding sev-low"><span class="finding-ico">'
            f'{design.icon("skip", 13)}</span><div>'
            f'<p class="finding-msg">{_esc(entry.get("reason"))}</p>'
            f'<div class="finding-meta">'
            f'<code class="loc">{_esc(entry.get("key"))}</code>'
            f'{design.tag("not run")}</div></div></li>'
        )
    out.append("</ul></div></div>")
    return out


def _signals(model: ReportModel) -> List[str]:
    if not model.errors and not model.warnings:
        return ['<p class="quiet">No errors and no warnings were recorded.</p>']
    out = ['<div class="panel"><div class="panel-bd tight"><ul class="finding-list">']
    for message, level in ([(e, "error") for e in model.errors]
                           + [(w, "warn") for w in model.warnings]):
        out.append(
            f'<li class="finding sev-{"critical" if level == "error" else "medium"}">'
            f'<span class="finding-ico">{design.icon(level, 13)}</span>'
            f'<div><p class="finding-msg">{_esc(message)}</p></div></li>'
        )
    out.append("</ul></div></div>")
    return out


def _timeline(model: ReportModel) -> List[str]:
    if not model.events:
        return ['<p class="quiet">No events were recorded for this task.</p>']
    out = ['<div class="panel"><div class="panel-bd"><ol class="timeline">']
    for event in model.events:
        kind = str(event.get("type") or "")
        level = str(event.get("level") or "")
        if level == "error" or kind == "EVIDENCE_FAILED":
            css = "is-error"
        elif level == "warning":
            css = "is-warning"
        elif kind in ("TASK_SUCCEEDED", "VERDICT_DECIDED"):
            css = "is-good"
        elif kind in ("TASK_FAILED", "TASK_CANCELLED"):
            css = "is-bad"
        else:
            css = ""
        label = _EVENT_TEXT.get(kind, kind)
        summary = str(event.get("summary") or "")
        # _event_summary() prefixes the detail with the human label; showing
        # both would print the same sentence twice per event.
        detail = ""
        if summary.startswith(label + ": "):
            detail = summary[len(label) + 2:]
        elif summary and summary != label:
            detail = summary
        detail_html = (f'<p class="tl-detail">{_esc(detail)}</p>' if detail else "")
        out.append(
            f'<li class="tl-item {css}">'
            f'<span class="tl-time" title="{_esc(event.get("ts"))}">'
            f'{_esc(_clock(event.get("ts")))}</span>'
            f'<span class="tl-rail"><span class="tl-dot"></span></span>'
            f'<div class="tl-body"><div class="tl-type">{_esc(label)}'
            f'<code class="tl-code">{_esc(kind)}</code></div>'
            f'{detail_html}</div></li>'
        )
    out.append("</ol></div></div>")
    return out


def render_html(model: ReportModel) -> str:
    """Self-contained HTML: inline CSS, no scripts, no external references.

    Zero JavaScript is a security property, not a convenience: if escaping ever
    failed, there would still be no interpreter in the page to run the payload.
    """
    body: List[str] = []
    add = body.append
    verdict = (model.verdict or "").upper()

    # -- masthead ---------------------------------------------------------
    add('<div class="page-head">')
    add('<div class="page-kicker">task report</div>')
    add(f'<h1 class="page-title">{_esc(model.headline)}</h1>')
    add(f'<p class="page-sub"><code>{_esc(model.task_id)}</code> &middot; '
        f'{_esc(model.module_id)} v{_esc(model.module_version or "?")} &middot; '
        f'{_esc(model.capability)}</p>')
    add("</div>")

    # -- what you must know before reading anything else ------------------
    if model.integrity_state == "broken":
        add('<div class="alert"><span class="alert-ico">'
            f'{design.icon("alert", 18)}</span><div>'
            '<div class="alert-k">evidence integrity broken</div>'
            '<p class="alert-t">This run cannot be trusted.</p>'
            f'<p class="alert-b">{model.integrity_failures} evidence record(s) no '
            "longer match what was recorded. The verdict below describes what the "
            "module claimed, not what it can prove.</p></div></div>")
    elif model.state == "failed":
        add('<div class="alert"><span class="alert-ico">'
            f'{design.icon("alert", 18)}</span><div>'
            '<div class="alert-k">execution failed</div>'
            '<p class="alert-t">No verdict was recorded for this run.</p>'
            '<p class="alert-b">OpenProof could not finish the task, so it has no '
            "conclusion to report. See the signals and timeline below.</p>"
            "</div></div>")

    # -- hero: the verdict readout ---------------------------------------
    tone = "fail" if model.state == "failed" else _VERDICT_TONE.get(verdict, "neutral")
    add(f'<section class="hero tone-{tone}">')
    add('<span class="corner tr"></span><span class="corner bl"></span>')
    add('<div class="hero-main">')
    add(f'<div class="hero-glyph">{design.icon(design.STATUS_ICONS.get(verdict, "shield"), 24)}</div>')
    word = verdict or "NO VERDICT"
    word_cls = "verdict-word" + (" long" if len(word) > 8 else "")
    add(f'<div class="hero-text"><p class="{word_cls}">{_esc(word)}</p>'
        f'<p class="verdict-sub">{_esc(_verdict_note(model))}</p></div>')
    add('<div class="hero-exit"><div class="exit-num">'
        f'{_esc("-" if model.exit_code is None else model.exit_code)}</div>'
        '<div class="exit-note">exit code</div></div>')
    add("</div>")
    add('<div class="axes">' + "".join(_readings(model)) + "</div>")
    add("</section>")

    # -- 01 identity ------------------------------------------------------
    add(design.section(1, "Identity", anchor="identity"))
    facts = [
        ("Task", model.task_id, "mono"),
        ("Module", model.module_id, "mono"),
        ("Version", model.module_version or "-", "mono"),
        ("Capability", model.capability, "mono"),
        ("Namespace", model.namespace or "-", "mono"),
        ("Transport", model.transport or "-", "mono"),
        ("Duration", f"{model.duration_ms} ms", "mono"),
        ("Created", _stamp(model.created_at), "mono"),
        ("Finished", _stamp(model.finished_at), "mono"),
        ("Subject", model.subject or "-", ""),
    ]
    add('<div class="facts">')
    for label, value, kind in facts:
        wide = " wide" if label == "Subject" else ""
        add(f'<div class="fact{wide}"><div class="fact-k">{_esc(label)}</div>'
            f'<div class="fact-v {kind}" title="{_esc(value)}">{_esc(value)}</div></div>')
    add("</div>")

    # -- 02 checks --------------------------------------------------------
    add(design.section(2, "Checks", f"{len(model.rows)} reported", anchor="checks"))
    add(_spectrum(model))
    body.extend(_check_table(model))

    # -- 03 findings ------------------------------------------------------
    total_items = model.item_count
    add(design.section(3, "Findings", f"{total_items} item(s)", anchor="findings"))
    body.extend(_findings(model))

    # -- 04 evidence ------------------------------------------------------
    add(design.section(4, "Evidence", model.integrity_state, anchor="evidence"))
    body.extend(_evidence(model))

    # -- 05 not run -------------------------------------------------------
    add(design.section(5, "Not run", f"{len(model.not_run)} check(s)", anchor="not-run"))
    body.extend(_not_run(model))

    # -- 06 signals -------------------------------------------------------
    add(design.section(6, "Errors and warnings",
                       f"{len(model.errors)} error(s), {len(model.warnings)} warning(s)",
                       anchor="signals"))
    body.extend(_signals(model))

    # -- 07 timeline ------------------------------------------------------
    add(design.section(7, "Event timeline", f"{len(model.events)} event(s)", anchor="timeline"))
    body.extend(_timeline(model))

    add(f'<p class="foot"><strong>OpenProof</strong> &middot; generated '
        f'{_esc(model.generated_at)} &middot; one task record, not a verdict on '
        f"the project. This file loads nothing from the network.</p>")

    return design.document(title=f"OpenProof report - {model.task_id}",
                           body=body, rail=_rail(model))


# ---------------------------------------------------------------------------
# writing
# ---------------------------------------------------------------------------

def _log_report_generated(task_directory: Path, task_id: str,
                          written: Sequence[Path]) -> None:
    """Record that a report exists. A failed append must not fail the report."""
    from .eventlog import EventLogError, append

    try:
        append(events_path(task_directory), "REPORT_CREATED", task_id=task_id,
               data={"files": [p.name for p in written]})
    except (EventLogError, OSError):
        pass


def report_paths(task_directory: Path, out_dir: Optional[Path] = None) -> Tuple[Path, Path]:
    directory = Path(out_dir) if out_dir is not None else Path(task_directory) / REPORTS_DIRNAME
    return directory / MARKDOWN_NAME, directory / HTML_NAME


def generate(task_id: str, *, root: Optional[Path] = None,
             out_dir: Optional[Path] = None,
             formats: Sequence[str] = ("md", "html"),
             verify_evidence: bool = True) -> List[Path]:
    """Build the model once and write the requested formats atomically."""
    model = build_model(task_id, root=root, verify_evidence=verify_evidence)
    markdown_path, html_path = report_paths(Path(model.task_directory), out_dir)
    files: List[Tuple[Path, str]] = []
    if "md" in formats:
        files.append((markdown_path, render_markdown(model)))
    if "html" in formats:
        files.append((html_path, render_html(model)))
    if not files:
        raise ReportError(f"no known format in {list(formats)}")
    try:
        for target, _ in files:
            target.parent.mkdir(parents=True, exist_ok=True)
        written = write_text_files(files)
    except ReportWriteError as exc:
        raise ReportError(f"could not write report: {exc}") from exc
    except OSError as exc:
        # e.g. --output points at an existing file, or the volume is read-only.
        raise ReportError(f"could not write report: {type(exc).__name__}: {exc}") from exc
    _log_report_generated(Path(model.task_directory), task_id, written)
    return written
