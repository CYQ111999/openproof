"""Explainability layer for OpenProof findings (stdlib only).

This module does NOT detect, re-score or invent anything. It consumes the
already-scanned :class:`~openproof.models.ScanResult` and the already computed
gate decision, then renders a versioned, machine-readable explanation of:

* which real rule produced each finding (built-in regex / external tool);
* where the severity came from (declared rule metadata, detector parity table,
  or the producing tool's own classification);
* the redacted evidence and the real recorded location (never invented);
* how to verify the finding and which suppression paths actually apply.

Privacy contract: every text value is sanitized again here, so an ``explain``
document never contains a local absolute path or a full credential even when a
caller opted into ``--include-path`` for other output formats. Nothing is
uploaded; the document is returned to the caller for local use or MCP transport.
"""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional, Tuple

from .baseline import BASELINE_FILENAME
from .exit_codes import GATE_KEYS, threshold_severity
from .models import CheckResult, Finding, ScanResult, Severity
from .privacy import sanitize_text
from .utils import redact_secrets_in_text

EXPLAIN_SCHEMA = "openproof.explain/1.0"

SEVERITY_RANK: Dict[str, int] = {
    "INFO": 0,
    "LOW": 1,
    "MEDIUM": 2,
    "HIGH": 3,
    "CRITICAL": 4,
}

_REDACTION_MARKERS = ("<redacted-project-path>", "<redacted-path>", "<redacted-home>")

_STATIC_TOOLS = frozenset({"ruff", "bandit", "go vet", "eslint"})
_DEPENDENCY_TOOLS = frozenset({"npm audit", "pip-audit", "osv-scanner"})


def _safe(value: Any, root: Any) -> Optional[str]:
    """Sanitize path then secret-shaped text; never fabricate a replacement."""
    if value is None:
        return None
    text = sanitize_text(str(value), root) or ""
    text = redact_secrets_in_text(text) or ""
    return text or None


def _rule_meta(finding: Finding) -> Optional[Dict[str, Any]]:
    """Return the REAL metadata used by the detector that produced ``finding``.

    Imports are local so this module stays a pure view layer with no import-time
    dependency on a scanner implementation.
    """
    category = (finding.category or "").strip()
    tool = (finding.tool or "").strip()
    if tool == "openproof-builtin-regex":
        from . import secrets_scanner as detector

        for name, _pattern, severity, confidence, desc in detector.PATTERNS:
            if name == category:
                return {
                    "declared_severity": severity.value,
                    "declared_confidence": confidence,
                    "description": desc,
                    "source_label": f"built-in regex rule '{name}'",
                }
        if category == "dotenv_credential":
            return {
                "declared_severity": Severity.MEDIUM.value,
                "declared_confidence": "possible",
                "description": "credential-looking assignment in a dotenv file",
                "source_label": "built-in dotenv credential rule",
            }
        # Additive multi-language / config rules carry their own declared
        # metadata; surface the real source and basis just like built-ins.
        from . import multilang_rules

        return multilang_rules.find_rule(category)
    if tool == "gitleaks":
        from . import secrets_scanner as detector

        rule = category.lower()
        if rule in detector.GITLEAKS_CRITICAL_RULES:
            expected = Severity.CRITICAL.value
        elif rule in detector.GITLEAKS_MEDIUM_RULES:
            expected = Severity.MEDIUM.value
        else:
            expected = Severity.HIGH.value
        return {
            "declared_severity": expected,
            "declared_confidence": "high",
            "description": (
                "gitleaks rule mapped by OpenProof's detector parity table; rules "
                "without an explicit mapping keep HIGH"
            ),
            "source_label": f"gitleaks rule '{category}' / parity table",
        }
    return None


def _rule_info(finding: Finding, root: Any) -> Dict[str, Any]:
    tool = _safe(finding.tool, root) or "unknown"
    category = _safe(finding.category, root) or "finding"
    if tool == "openproof-builtin-regex":
        source = "builtin-regex"
    elif tool == "gitleaks" or tool in _STATIC_TOOLS or tool in _DEPENDENCY_TOOLS:
        source = "external-tool"
    elif tool == "pytest" or (finding.category or "") == "test-failure":
        source = "test-runner"
    else:
        source = "unknown"
    meta = _rule_meta(finding)
    if meta:
        description = meta["description"]
    elif source == "external-tool":
        description = (
            "Rule id and tool are carried from the external tool's parsed output; "
            "this explain layer has no separate rule catalogue for it."
        )
    elif source == "test-runner":
        description = "A failing test recorded by the project's test runner."
    else:
        description = (
            "No rule metadata is available; the rule id and tool come from the "
            "scan result and are not expanded here."
        )
    return {
        "id": f"{tool}/{category}",
        "tool": tool,
        "category": category,
        "source": source,
        "description": description,
    }


def _severity_info(finding: Finding, rule: Dict[str, Any],
                   threshold: Optional[Severity], root: Any) -> Dict[str, Any]:
    level = finding.severity.value
    meta = _rule_meta(finding)
    if meta and meta["declared_severity"] == level:
        basis = f"Declared {level} by {meta['source_label']}."
    elif meta:
        basis = (
            f"Severity {level} is carried from the scan result; the rule metadata "
            f"for {rule['id']} declares {meta['declared_severity']}. The mismatch "
            "is reported, not silently re-scored."
        )
    elif finding.tool in _STATIC_TOOLS:
        basis = (
            f"Classified {level} by the OpenProof static analyzer from the real "
            f"diagnostic emitted by {rule['tool']} (error/warning keyword in the "
            "message, otherwise MEDIUM)."
        )
    elif finding.tool in _DEPENDENCY_TOOLS:
        basis = (
            f"Severity {level} was carried from advisory data reported by "
            f"{rule['tool']}; this explain layer does not re-score it."
        )
    elif finding.category == "test-failure":
        basis = (
            "Severity HIGH comes from a real failed test recorded by the test "
            "runner; this explain layer does not re-score it."
        )
    elif rule["source"] == "external-tool":
        basis = (
            f"Severity {level} was carried from the output of {rule['tool']}; "
            "this explain layer does not re-score it."
        )
    else:
        basis = (
            f"Severity {level} comes from the producing check/scan result; this "
            "layer does not assign severity on its own."
        )
    if finding.confidence == "possible":
        basis += " Confidence 'possible' means a higher false-positive chance."
    blocks = False
    if threshold is not None:
        blocks = SEVERITY_RANK.get(level, -1) >= SEVERITY_RANK[threshold.value]
    return {
        "level": level,
        "rank": SEVERITY_RANK.get(level, -1),
        "basis": basis,
        "confidence": _safe(finding.confidence, root) or "unknown",
        "blocks_gate_at_current_threshold": blocks,
    }


def _location_info(finding: Finding, root: Any) -> Dict[str, Any]:
    file = _safe(finding.file, root)
    line = finding.line if isinstance(finding.line, int) and finding.line > 0 else None
    redacted = bool(file and any(marker in file for marker in _REDACTION_MARKERS))
    has_position = bool(file and not redacted and line is not None)
    note = None
    if redacted:
        note = "The recorded path was redacted; no verifiable position is emitted."
    elif not has_position:
        note = "The producing tool did not record a verifiable file+line pair; none is invented here."
    return {
        "file": file,
        "line": line if has_position else None,
        "has_position": has_position,
        "note": note,
    }


def _verification_info(finding: Finding, location: Dict[str, Any],
                       rule: Dict[str, Any], root: Any) -> Dict[str, Any]:
    steps: List[str] = []
    if location["has_position"]:
        steps.append(
            f"Inspect {location['file']}:{location['line']} in the local working tree."
        )
    else:
        steps.append(
            "Inspect the producing check's detail in the full report first; no "
            "file+line was recorded for this finding."
        )
    steps.append(
        f"Re-run {rule['tool']} on the recorded scope and compare its diagnostic "
        "with the message in this document."
    )
    if rule["source"] == "builtin-regex":
        steps.append(
            "Check whether the matched value is a live credential or an intentional "
            "placeholder; the scanner already downgrades placeholder-looking lines "
            "to 'possible' confidence."
        )
    return {
        "steps": steps,
        "rerun": "openproof scan <project> --format explain --no-report",
    }


def _suppression_info(finding: Finding, check_key: str, check: CheckResult,
                      since: Optional[str], root: Any) -> Dict[str, Any]:
    baseline_applicable = check_key == "secrets"
    baseline_state = None
    if baseline_applicable:
        baseline_state = _safe(
            check.metrics.get("baseline_status", "not-present"), root
        ) or "not-present"
    baseline = {
        "mechanism": "baseline",
        "applicable": baseline_applicable,
        "state": baseline_state,
        "file": BASELINE_FILENAME if baseline_applicable else None,
        "how": (
            f"Add an entry to the project-local {BASELINE_FILENAME} with the exact "
            "relative path, the sha256 of the full source line, and a reason; "
            "editing that line voids the entry. --no-baseline disables all entries."
            if baseline_applicable else
            "Baseline acknowledges secret findings only; it cannot suppress this check."
        ),
    }
    since_applicable = check_key in GATE_KEYS
    since_entry = {
        "mechanism": "--since SHA",
        "applicable": since_applicable,
        "current": _safe(since, root) if since else None,
        "how": (
            "Narrow the gate to findings in files changed since a commit; findings "
            "outside that diff do not block. A finding inside a changed file still blocks."
            if since_applicable else
            "Scope flags do not apply to this context-only check."
        ),
    }
    return {"baseline": baseline, "since": since_entry}


def _finding_explanation(finding: Finding, check_key: str, check: CheckResult,
                         threshold: Optional[Severity], since: Optional[str],
                         root: Any, index: int) -> Dict[str, Any]:
    rule = _rule_info(finding, root)
    location = _location_info(finding, root)
    return {
        "id": f"exp-{index:04d}",
        "check": check_key,
        "check_title": _safe(check.title, root),
        "rule": rule,
        "severity": _severity_info(finding, rule, threshold, root),
        "message": _safe(finding.message, root) or "no message",
        "evidence": _safe(finding.evidence, root),
        "location": location,
        "verification": _verification_info(finding, location, rule, root),
        "suppression": _suppression_info(finding, check_key, check, since, root),
    }


def build_explain_document(result: ScanResult, decision, *, root: Any = None,
                           since: Optional[str] = None,
                           since_baseline_active: bool = False) -> Dict[str, Any]:
    """Build a stable explanation document from a finished, redacted result.

    ``decision`` is the :class:`~openproof.exit_codes.GateDecision` computed by
    the CLI. It is included verbatim (code / threshold / reason) so an MCP
    client can explain the exit status without re-implementing the gate.
    """
    base = root or result.project_path
    threshold = threshold_severity(decision.threshold)
    keys = [k for k in GATE_KEYS if k in result.checks]
    keys += sorted(k for k in result.checks if k not in GATE_KEYS)

    by_severity: Dict[str, int] = {}
    by_check: Dict[str, int] = {}
    checks_view: List[Dict[str, Any]] = []
    incomplete: List[str] = []
    raw: List[Tuple[int, str, str, Dict[str, Any]]] = []
    for key in keys:
        check = result.checks[key]
        checks_view.append({
            "key": key,
            "title": _safe(check.title, base),
            "status": check.status.value,
            "tool": _safe(check.tool.name, base),
            "summary": _safe(check.summary, base),
        })
        if check.status.value in ("SKIPPED", "ERROR"):
            incomplete.append(f"{key}: {check.status.value}")
        for finding in check.findings:
            sev = finding.severity.value
            by_severity[sev] = by_severity.get(sev, 0) + 1
            by_check[key] = by_check.get(key, 0) + 1
            info = _finding_explanation(finding, key, check, threshold, since,
                                        base, len(raw) + 1)
            raw.append((SEVERITY_RANK.get(sev, -1), key,
                        info["rule"]["id"] + ":" + (info["location"]["file"] or ""),
                        info))
    raw.sort(key=lambda row: (-row[0], row[1], row[2]))
    findings = []
    for index, (_rank, _key, _sort, info) in enumerate(raw, 1):
        info["id"] = f"exp-{index:04d}"
        findings.append(info)

    secrets = result.checks.get("secrets")
    notes: List[str] = [
        "Explanations are derived from this scan's real findings; this layer adds "
        "no detection, no severity and no location.",
    ]
    if secrets is not None:
        state = secrets.metrics.get("baseline_status")
        if state:
            notes.append(f"Secret baseline state: {state}.")
        warning = secrets.metrics.get("baseline_warning")
        if warning:
            notes.append(f"Baseline warning: {_safe(warning, base)}.")
        conflict = secrets.metrics.get("baseline_conflict")
        if conflict:
            notes.append(f"Baseline conflict: {_safe(conflict, base)}; no entries were applied.")
    if incomplete:
        notes.append("Incomplete checks: " + ", ".join(incomplete)
                     + ". Absence of findings there is not a clean verdict.")
    if since_baseline_active:
        notes.append("A signed baseline was applied: known findings remain in "
                     "reports but do not block the gate.")
    if since:
        notes.append(f"Scope flag --since {since} was applied; out-of-scope "
                     "findings were excluded from the gate.")

    return {
        "schema": EXPLAIN_SCHEMA,
        "source_schema_version": result.schema_version,
        "tool": result.tool,
        "tool_version": result.tool_version,
        "scan_time": result.scan_time,
        "generated_by": "OpenProof explain layer (local only; no upload)",
        "gate": {
            "exit_code": decision.code,
            "label": decision.label(),
            "threshold": decision.threshold,
            "reason": _safe(decision.reason, base),
            "blocking_findings": decision.blocking_findings,
            "max_severity": decision.max_severity.value if decision.max_severity else None,
        },
        "scope": {
            "since": _safe(since, base) if since else None,
            "since_baseline_active": bool(since_baseline_active),
            "include_path": False,
        },
        "summary": {
            "findings": len(findings),
            "by_severity": by_severity,
            "by_check": by_check,
            "checks": checks_view,
            "incomplete_checks": incomplete,
        },
        "findings": findings,
        "notes": notes,
    }


def render_explain_json(document: Dict[str, Any]) -> str:
    """Stable JSON rendering: same key order for humans and MCP clients."""
    return json.dumps(document, indent=2, ensure_ascii=False) + "\n"
