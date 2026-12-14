"""Stable exit codes and the blocking-gate policy.

Why this module exists
----------------------
In ``0.1.0-rc1`` the CLI always returned ``0`` after a successful scan, even when
a ``CRITICAL`` secret had just been reported. That is fine for a human reading
the report and dangerous for CI: a pipeline that only looks at the exit status
sees "green" on a repository with a leaked AWS key.

The codes below are a *public contract*. They are numbered once and never
renumbered, because scripts and CI jobs depend on the numbers, not on the
wording of the message next to them.

    0  OK          scan completed; nothing reached the blocking threshold
    1  FINDINGS    scan completed; at least one finding reached the threshold
    2  USAGE       bad arguments / bad paths; nothing was scanned
    3  SCAN_FAILED the scan itself could not complete (internal error)
    4  INCOMPLETE  the audit could not confirm safety (a check errored, a
                   verdict was unexplainable, or --fail-on-incomplete was set
                   and gate checks were skipped)
    5  REPORT_FAILED the scan finished but the reports could not be written, so
                   the verdict has no evidence on disk to back it

Design rules enforced here
--------------------------
* ``CRITICAL`` blocks by default (``DEFAULT_FAIL_ON = "critical"``); a CI job
  cannot silently pass a critical finding.
* ``HIGH`` and below block only when the caller asks for it (``--fail-on``).
* ``ERROR`` is never "no risk": it maps to 4, even with ``--fail-on none``.
  ``none`` disables the *findings* gate only, never the integrity gate.
* ``SKIPPED`` is not a pass and is not a failure: it lowers confidence, which
  the report already shows as reduced coverage. ``--fail-on-incomplete`` turns
  "we could not check 2 of 4 areas" into exit 4 for teams that require it.
* ``5`` outranks ``1``: a CI job whose artifacts failed to upload is broken
  regardless of what the findings said, and the gate reason is still printed so
  the finding is not lost. Both are non-zero, so neither can look like success.
* The decision is computed from the finished result, after reports are written,
  and never mutates or drops a finding.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from .models import CheckStatus, ScanResult, Severity

# ---------------------------------------------------------------------------
# Public contract
# ---------------------------------------------------------------------------

OK = 0
FINDINGS = 1
USAGE = 2
SCAN_FAILED = 3
INCOMPLETE = 4
REPORT_FAILED = 5

EXIT_CODE_MEANINGS: Dict[int, str] = {
    OK: "scan completed; no finding reached the blocking threshold",
    FINDINGS: "scan completed; at least one finding reached the blocking threshold",
    USAGE: "usage error: bad arguments or paths; nothing was scanned",
    SCAN_FAILED: "the scan could not be completed (internal error)",
    INCOMPLETE: "the audit could not confirm safety (errored or incomplete checks)",
    REPORT_FAILED: ("the scan finished but the reports could not be written, "
                    "so there is no evidence on disk for the verdict"),
}

# Severity order, lowest first. ``INFO`` is deliberately below every threshold:
# it is context, never a reason to fail a build.
SEVERITY_ORDER: Tuple[Severity, ...] = (
    Severity.INFO, Severity.LOW, Severity.MEDIUM, Severity.HIGH, Severity.CRITICAL,
)
_SEVERITY_RANK = {sev: i for i, sev in enumerate(SEVERITY_ORDER)}

# Values accepted by ``--fail-on``. "none" disables the findings gate.
FAIL_ON_LEVELS: Tuple[str, ...] = ("none", "low", "medium", "high", "critical")
DEFAULT_FAIL_ON = "critical"

# The four checks that constitute the audit. Git analysis is context, not a gate.
GATE_KEYS: Tuple[str, ...] = ("secrets", "static", "dependencies", "tests")


def threshold_severity(fail_on: str) -> Optional[Severity]:
    """Map a ``--fail-on`` value to the lowest blocking severity.

    Returns ``None`` for ``"none"`` (no findings-based blocking). Raises
    ``ValueError`` for anything else, so a library caller cannot silently get
    "no blocking" from a typo.
    """
    value = (fail_on or "").strip().lower()
    if value == "none":
        return None
    if value in FAIL_ON_LEVELS:
        return Severity(value.upper())
    raise ValueError(
        f"invalid fail_on value {fail_on!r}; expected one of {', '.join(FAIL_ON_LEVELS)}"
    )


@dataclass(frozen=True)
class GateDecision:
    """The exit code plus the evidence used to reach it.

    ``reason`` is written for a human reading CI logs: it names the threshold,
    the worst severity and the checks that did not produce a verdict.
    """

    code: int
    threshold: str
    max_severity: Optional[Severity] = None
    blocking_findings: int = 0
    blocking_by_severity: Dict[str, int] = field(default_factory=dict)
    errored_checks: List[str] = field(default_factory=list)
    unverifiable_checks: List[str] = field(default_factory=list)
    skipped_checks: List[str] = field(default_factory=list)
    reason: str = ""

    @property
    def blocked(self) -> bool:
        return self.code == FINDINGS

    def label(self) -> str:
        return {
            OK: "ALLOW",
            FINDINGS: "BLOCK",
            USAGE: "USAGE ERROR",
            SCAN_FAILED: "SCAN FAILED",
            INCOMPLETE: "INCOMPLETE",
            REPORT_FAILED: "REPORT FAILED",
        }.get(self.code, f"UNKNOWN({self.code})")


def _findings(result: ScanResult) -> List:
    out = []
    for check in result.checks.values():
        out.extend(check.findings)
    return out


def max_finding_severity(result: ScanResult) -> Optional[Severity]:
    """Worst severity across every check, or ``None`` when nothing was found."""
    best: Optional[Severity] = None
    for finding in _findings(result):
        if best is None or _SEVERITY_RANK[finding.severity] > _SEVERITY_RANK[best]:
            best = finding.severity
    return best


def evaluate(result: ScanResult, fail_on: str = DEFAULT_FAIL_ON,
             fail_on_incomplete: bool = False) -> GateDecision:
    """Decide the process exit code for a finished scan.

    Precedence (documented in README and ``docs/FINAL-EXIT-CODE-REVIEW.md``):

    1. a finding at or above the threshold            -> 1
    2. an ERROR check, or a FAIL check with no finding -> 4
    3. skipped gate checks (only with ``fail_on_incomplete``) -> 4
    4. otherwise                                      -> 0

    A concrete blocking finding wins over an errored check because it is the
    more urgent, directly actionable problem; both are non-zero, so neither
    outcome can be mistaken for a clean scan.
    """
    threshold = threshold_severity(fail_on)
    findings = _findings(result)
    worst = max_finding_severity(result)

    by_severity: Dict[str, int] = {}
    blocking = 0
    if threshold is not None:
        for finding in findings:
            if _SEVERITY_RANK[finding.severity] >= _SEVERITY_RANK[threshold]:
                blocking += 1
                by_severity[finding.severity.value] = (
                    by_severity.get(finding.severity.value, 0) + 1
                )

    errored = [k for k in GATE_KEYS
               if k in result.checks and result.checks[k].status is CheckStatus.ERROR]
    # A FAIL with no finding cannot be explained, so it cannot be trusted as a
    # severity either: treat it as an unverifiable verdict, not as "no risk".
    unverifiable = [k for k in GATE_KEYS
                    if k in result.checks
                    and result.checks[k].status is CheckStatus.FAIL
                    and not result.checks[k].findings]
    skipped = [k for k in GATE_KEYS
               if k not in result.checks or result.checks[k].status is CheckStatus.SKIPPED]

    if blocking:
        detail = ", ".join(f"{n} {sev}" for sev, n in sorted(
            by_severity.items(), key=lambda kv: -_SEVERITY_RANK[Severity(kv[0])]))
        return GateDecision(
            code=FINDINGS, threshold=fail_on, max_severity=worst,
            blocking_findings=blocking, blocking_by_severity=by_severity,
            errored_checks=errored, unverifiable_checks=unverifiable,
            skipped_checks=skipped,
            reason=(f"{blocking} finding(s) at or above {threshold.value} ({detail}); "
                    f"worst severity {worst.value if worst else 'none'}."),
        )

    if errored or unverifiable:
        parts = []
        if errored:
            parts.append(f"check(s) errored: {', '.join(errored)}")
        if unverifiable:
            parts.append(f"check(s) reported FAIL without a finding: "
                         f"{', '.join(unverifiable)}")
        return GateDecision(
            code=INCOMPLETE, threshold=fail_on, max_severity=worst,
            errored_checks=errored, unverifiable_checks=unverifiable,
            skipped_checks=skipped,
            reason=("; ".join(parts) + ". A scanner failure is not the same as "
                    "no risk, so this scan cannot certify safety."),
        )

    if fail_on_incomplete and skipped:
        return GateDecision(
            code=INCOMPLETE, threshold=fail_on, max_severity=worst,
            skipped_checks=skipped,
            reason=(f"{len(skipped)} of {len(GATE_KEYS)} gate check(s) did not run "
                    f"({', '.join(skipped)}); --fail-on-incomplete requires a "
                    "complete audit."),
        )

    if threshold is None:
        reason = ("findings gate disabled (--fail-on none); "
                  f"worst severity {worst.value if worst else 'none'}.")
    else:
        reason = (f"no finding at or above {threshold.value}"
                  + (f" (worst {worst.value})" if worst else "")
                  + "; executed checks produced a verdict.")
    if skipped:
        reason += f" Not executed: {', '.join(skipped)}."
    return GateDecision(
        code=OK, threshold=fail_on, max_severity=worst,
        skipped_checks=skipped, reason=reason,
    )
