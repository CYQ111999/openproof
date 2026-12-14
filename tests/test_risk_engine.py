"""Tests for explicit risk rules: no fake passes, critical not cancelled, coverage."""
import unittest

from openproof.models import (
    CheckResult, CheckStatus, Finding, RiskLevel, Severity, ToolInfo,
)
from openproof.risk_engine import assess


def ck(key, status, findings=None):
    return CheckResult(
        key=key, title=key, status=status,
        tool=ToolInfo(name=key, available=True),
        findings=findings or [],
    )


class TestRiskEngine(unittest.TestCase):
    def test_all_pass_low_with_full_coverage(self):
        checks = {k: ck(k, CheckStatus.PASS) for k in ("secrets", "static", "dependencies", "tests")}
        r = assess(checks)
        self.assertEqual(r.overall, RiskLevel.LOW)
        self.assertEqual(r.coverage_percent, 100.0)

    def test_skipped_is_not_pass_and_reduces_coverage(self):
        checks = {
            "secrets": ck("secrets", CheckStatus.PASS),
            "static": ck("static", CheckStatus.SKIPPED),
            "dependencies": ck("dependencies", CheckStatus.SKIPPED),
            "tests": ck("tests", CheckStatus.SKIPPED),
        }
        r = assess(checks)
        self.assertEqual(r.coverage_percent, 25.0)
        self.assertIn("static", r.skipped_keys)
        # 1/4 coverage, no concrete findings -> UNKNOWN (insufficient evidence)
        self.assertEqual(r.overall, RiskLevel.UNKNOWN)
        self.assertNotEqual(r.overall, RiskLevel.LOW)

    def test_critical_finding_not_cancelled_by_passes(self):
        crit = Finding(tool="gitleaks", category="aws", severity=Severity.CRITICAL,
                       message="aws key")
        checks = {
            "secrets": ck("secrets", CheckStatus.FAIL, [crit]),
            "static": ck("static", CheckStatus.PASS),
            "dependencies": ck("dependencies", ck("x", CheckStatus.PASS).status),
            "tests": ck("tests", CheckStatus.PASS),
        }
        checks["dependencies"] = ck("dependencies", CheckStatus.PASS)
        r = assess(checks)
        self.assertEqual(r.overall, RiskLevel.CRITICAL)
        sec = next(d for d in r.dimensions if d.key == "security")
        self.assertEqual(sec.level, RiskLevel.CRITICAL)

    def test_error_is_unknown_dimension(self):
        checks = {
            "secrets": ck("secrets", CheckStatus.ERROR),
            "static": ck("static", CheckStatus.PASS),
            "dependencies": ck("dependencies", CheckStatus.PASS),
            "tests": ck("tests", CheckStatus.PASS),
        }
        r = assess(checks)
        self.assertEqual(r.executed, 3)
        sec = next(d for d in r.dimensions if d.key == "security")
        self.assertEqual(sec.level, RiskLevel.UNKNOWN)

    def test_high_severity_test_failure(self):
        f = Finding(tool="pytest", category="test-failure", severity=Severity.HIGH,
                    message="1 failed")
        checks = {
            "secrets": ck("secrets", CheckStatus.PASS),
            "static": ck("static", CheckStatus.PASS),
            "dependencies": ck("dependencies", CheckStatus.PASS),
            "tests": ck("tests", CheckStatus.FAIL, [f]),
        }
        r = assess(checks)
        self.assertEqual(r.overall, RiskLevel.HIGH)


if __name__ == "__main__":
    unittest.main()
