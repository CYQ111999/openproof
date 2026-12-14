"""Transparent, deterministic risk scoring.

No arbitrary points. Rules are explicit and documented in README.

Key invariants:
- SKIPPED / ERROR checks are NOT passes, and they reduce coverage.
- A CRITICAL finding forces at least HIGH overall, never cancelled by passes.
- Insufficient evidence (coverage too low) caps confidence -> UNKNOWN possible.
"""

from __future__ import annotations

from typing import Dict, List, Optional

from .models import (
    CheckResult, CheckStatus, RiskAssessment, RiskDimension, RiskLevel, Severity,
)

DIMENSIONS = [
    ("security", "Security Risk", ["secrets"]),
    ("quality", "Code Quality", ["static"]),
    ("dependencies", "Dependency Risk", ["dependencies"]),
    ("tests", "Test Results", ["tests"]),
    ("coverage", "Check Coverage", []),  # computed separately
]

# Statuses that mean "a real check actually ran and produced a verdict".
EXECUTED = (CheckStatus.PASS, CheckStatus.WARNING, CheckStatus.FAIL)
NON_PASS = (CheckStatus.SKIPPED, CheckStatus.ERROR, CheckStatus.FAIL)


def _max_severity(check: CheckResult) -> Optional[Severity]:
    if not check.findings:
        return None
    order = [Severity.CRITICAL, Severity.HIGH, Severity.MEDIUM, Severity.LOW, Severity.INFO]
    present = {f.severity for f in check.findings}
    for s in order:
        if s in present:
            return s
    return None


def _level_for(check: Optional[CheckResult]) -> RiskLevel:
    """Map one check to a risk level using explicit rules."""
    if check is None or check.status in (CheckStatus.SKIPPED, CheckStatus.ERROR):
        return RiskLevel.UNKNOWN
    if check.status == CheckStatus.PASS:
        return RiskLevel.LOW
    sev = _max_severity(check)
    if check.status == CheckStatus.FAIL:
        if sev == Severity.CRITICAL:
            return RiskLevel.CRITICAL
        if sev == Severity.HIGH:
            return RiskLevel.HIGH
        return RiskLevel.MEDIUM
    if check.status == CheckStatus.WARNING:
        if sev == Severity.HIGH:
            return RiskLevel.HIGH
        return RiskLevel.MEDIUM
    return RiskLevel.UNKNOWN


def _reason(check: Optional[CheckResult]) -> str:
    if check is None:
        return "Check did not run."
    if check.status == CheckStatus.SKIPPED:
        return f"SKIPPED: {check.summary or check.detail}"
    if check.status == CheckStatus.ERROR:
        return f"ERROR: {check.summary or check.detail}"
    if check.status == CheckStatus.PASS:
        return f"PASS: {check.summary}"
    sev = _max_severity(check)
    return f"{check.status.value}: {check.summary}" + (f" (max severity {sev.value})" if sev else "")


def assess(checks: Dict[str, CheckResult]) -> RiskAssessment:
    """Compute risk assessment from real check results."""
    dimensions: List[RiskDimension] = []
    check_levels: Dict[str, RiskLevel] = {}

    for key, label, sources in DIMENSIONS:
        if key == "coverage":
            continue
        relevant = [checks.get(s) for s in sources if checks.get(s)]
        if not relevant:
            level = RiskLevel.UNKNOWN
            reason = "No checks in this dimension."
        else:
            levels = [_level_for(c) for c in relevant]
            order = [RiskLevel.CRITICAL, RiskLevel.HIGH, RiskLevel.MEDIUM, RiskLevel.LOW, RiskLevel.UNKNOWN]
            level = next((lv for lv in order if lv in levels), RiskLevel.UNKNOWN)
            # If any source is unknown, we cannot claim better than unknown evidence.
            reasons = [f"{c.title}: {_reason(c)}" for c in relevant]
            reason = " | ".join(reasons)
        dimensions.append(RiskDimension(key=key, label=label, level=level, reason=reason))
        for s in sources:
            if s in checks:
                check_levels[s] = level

    # Coverage: fraction of checks that actually executed (git excluded -- it is
    # context, not a quality gate). SKIPPED/ERROR count as not executed.
    gate_keys = ["secrets", "static", "dependencies", "tests"]
    executed = sum(1 for k in gate_keys if k in checks and checks[k].status in EXECUTED)
    total = len(gate_keys)
    coverage = round(100.0 * executed / total, 1) if total else 0.0
    skipped_keys = [k for k in gate_keys if k not in checks or checks[k].status not in EXECUTED]

    # Coverage dimension reflects evidence completeness.
    if coverage >= 75:
        cov_level = RiskLevel.LOW
    elif coverage >= 50:
        cov_level = RiskLevel.MEDIUM
    elif coverage > 0:
        cov_level = RiskLevel.HIGH
    else:
        cov_level = RiskLevel.UNKNOWN
    dimensions.append(RiskDimension(
        key="coverage", label="Check Coverage", level=cov_level,
        reason=f"{executed}/{total} checks executed ({coverage}%). "
               f"Not executed: {', '.join(skipped_keys) if skipped_keys else 'none'}.",
    ))

    # Overall: worst dimension wins (conservative -- never cancel a critical).
    order = [RiskLevel.CRITICAL, RiskLevel.HIGH, RiskLevel.MEDIUM, RiskLevel.LOW, RiskLevel.UNKNOWN]
    overall = next((lv for lv in order if any(d.level == lv for d in dimensions)), RiskLevel.UNKNOWN)

    # Evidence-insufficiency: if the only high risk is from missing checks and
    # nothing concrete was found, downgrade to UNKNOWN (evidence insufficient),
    # but do NOT hide concrete findings.
    any_concrete = any(
        c.findings for c in checks.values() if c.status in (CheckStatus.FAIL, CheckStatus.WARNING)
    )
    if overall in (RiskLevel.HIGH, RiskLevel.MEDIUM) and coverage < 50 and not any_concrete:
        overall = RiskLevel.UNKNOWN

    rationale_parts = []
    if any_concrete:
        rationale_parts.append("Concrete issue(s) found; overall reflects worst finding.")
    if skipped_keys:
        rationale_parts.append(
            f"{len(skipped_keys)} check(s) not executed, so PASS is not claimed for them."
        )
    if overall == RiskLevel.UNKNOWN and not any_concrete:
        rationale_parts.append("Evidence insufficient to issue a positive safety verdict.")
    if not rationale_parts:
        rationale_parts.append("All executed checks passed and coverage is adequate.")

    return RiskAssessment(
        overall=overall,
        dimensions=dimensions,
        coverage_percent=coverage,
        executed=executed,
        total=total,
        skipped_keys=skipped_keys,
        rationale=" ".join(rationale_parts),
    )
