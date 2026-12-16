"""SARIF 2.1.0 output for OpenProof findings.

Hand-written JSON on purpose: OpenProof ships with zero runtime dependencies
and does not pull in a SARIF library just to render a small, fixed document.

Only real findings already present in the :class:`ScanResult` are mapped. No
finding is invented, no line number is guessed, and a clean scan produces a
valid SARIF document with ``results: []``. Everything here is local file
generation -- this module never uploads anything.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import __version__
from .models import Finding, ScanResult, Severity
from .privacy import sanitize_text

SARIF_SCHEMA = "https://json.schemastore.org/sarif-2.1.0.json"
SARIF_VERSION = "2.1.0"
TOOL_NAME = "OpenProof"
INFORMATION_URI = "https://github.com/CYQ111999/openproof"

# SARIF only has error / warning / note (and none). The mapping must not raise
# or lower the existing severity:
#   CRITICAL, HIGH -> error    (blocking-grade findings in OpenProof's gate)
#   MEDIUM         -> warning  (worth attention, not a hard error)
#   LOW, INFO      -> note     (context / minor observations)
SEVERITY_TO_LEVEL: Dict[Severity, str] = {
    Severity.CRITICAL: "error",
    Severity.HIGH: "error",
    Severity.MEDIUM: "warning",
    Severity.LOW: "note",
    Severity.INFO: "note",
}

# Redaction placeholders used by the privacy layer. A path reduced to one of
# these is no longer a real location, so no physicalLocation is emitted for it.
_REDACTION_MARKERS = (
    "<redacted-project-path>",
    "<redacted-path>",
    "<redacted-home>",
)


def _rule_id(finding: Finding) -> str:
    tool = (finding.tool or "openproof").strip()
    category = (finding.category or "finding").strip()
    return f"{tool}/{category}"


def _rule_description(finding: Finding) -> str:
    category = (finding.category or "finding").strip()
    readable = category.replace("_", " ").replace("-", " ").strip() or "finding"
    tool = (finding.tool or "openproof").strip()
    return f"{readable} (tool: {tool})"


def _is_redacted(value: str) -> bool:
    return any(marker in value for marker in _REDACTION_MARKERS)


def _location_uri(finding: Finding, result: ScanResult,
                  include_path: bool) -> Optional[str]:
    raw = (finding.file or "").strip()
    if not raw or _is_redacted(raw):
        return None
    if not include_path:
        # Defense in depth for direct callers that did not run redaction first.
        raw = sanitize_text(raw, result.project_path) or ""
        if not raw or _is_redacted(raw):
            return None
    else:
        candidate = Path(raw)
        if not candidate.is_absolute():
            base = (result.project_path or "").strip()
            if base and not _is_redacted(base) and Path(base).is_absolute():
                candidate = Path(base) / candidate
        raw = str(candidate)
    return raw.replace("\\", "/")


def _physical_location(finding: Finding, result: ScanResult,
                       include_path: bool) -> Optional[Dict[str, Any]]:
    uri = _location_uri(finding, result, include_path)
    if uri is None:
        return None
    physical: Dict[str, Any] = {"artifactLocation": {"uri": uri}}
    line = finding.line
    if isinstance(line, int) and not isinstance(line, bool) and line >= 1:
        physical["region"] = {"startLine": line}
    return {"physicalLocation": physical}


def _message_text(finding: Finding, result: ScanResult,
                  include_path: bool) -> str:
    message = finding.message or finding.category or "finding"
    if not include_path:
        message = sanitize_text(message, result.project_path) or message
    return message


def _level(finding: Finding) -> str:
    severity = finding.severity
    if not isinstance(severity, Severity):
        severity = Severity(severity)
    return SEVERITY_TO_LEVEL[severity]


def build_sarif(result: ScanResult, include_path: bool = False) -> Dict[str, Any]:
    """Map ``result`` findings to a SARIF 2.1.0 log dictionary.

    The caller is expected to have applied secret/path redaction when privacy
    is on (``write_reports`` / ``write_sarif`` do this). Passing
    ``include_path=True`` resolves relative finding paths against the project
    root; the default keeps the relative paths exactly as they appear in the
    JSON report.
    """
    rules: List[Dict[str, Any]] = []
    seen_rules = set()
    results: List[Dict[str, Any]] = []

    for check in result.checks.values():
        for finding in check.findings:
            rid = _rule_id(finding)
            if rid not in seen_rules:
                seen_rules.add(rid)
                rules.append({
                    "id": rid,
                    "shortDescription": {"text": _rule_description(finding)},
                })
            item: Dict[str, Any] = {
                "ruleId": rid,
                "level": _level(finding),
                "message": {"text": _message_text(finding, result, include_path)},
            }
            location = _physical_location(finding, result, include_path)
            if location is not None:
                item["locations"] = [location]
            item["properties"] = {
                "severity": finding.severity.value,
                "confidence": finding.confidence,
                "tool": finding.tool,
                "category": finding.category,
            }
            results.append(item)

    version = result.tool_version or __version__
    return {
        "$schema": SARIF_SCHEMA,
        "version": SARIF_VERSION,
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": TOOL_NAME,
                        "informationUri": INFORMATION_URI,
                        "version": version,
                        "rules": rules,
                    }
                },
                "results": results,
            }
        ],
    }


def render_sarif(result: ScanResult, include_path: bool = False) -> str:
    """Serialize :func:`build_sarif` as UTF-8 JSON ending with a newline."""
    return json.dumps(
        build_sarif(result, include_path=include_path),
        indent=2,
        ensure_ascii=False,
    ) + "\n"
