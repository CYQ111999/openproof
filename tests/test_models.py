"""Tests for stable data structures and JSON round-trip."""
import unittest

from openproof.models import (
    CheckResult, CheckStatus, Finding, RiskAssessment, RiskLevel,
    ScanResult, Severity, ToolInfo, utc_now_iso,
)


class TestModels(unittest.TestCase):
    def test_json_round_trip(self):
        r = ScanResult(
            project_path="/tmp/p",
            checks={
                "secrets": CheckResult(
                    key="secrets", title="Secret Detection", status=CheckStatus.FAIL,
                    tool=ToolInfo(name="gitleaks", version="8", available=True),
                    findings=[Finding(
                        tool="gitleaks", category="aws", severity=Severity.CRITICAL,
                        message="aws key", file="a.py", line=3, evidence="AKIA…(len=20)",
                    )],
                )
            },
            risk=RiskAssessment(overall=RiskLevel.HIGH, executed=1, total=4),
        )
        data = r.to_dict()
        restored = ScanResult.from_dict(data)
        self.assertEqual(restored.checks["secrets"].status, CheckStatus.FAIL)
        self.assertEqual(restored.checks["secrets"].findings[0].severity, Severity.CRITICAL)
        self.assertEqual(restored.risk.overall, RiskLevel.HIGH)
        self.assertEqual(restored.schema_version, data["schema_version"])

    def test_timestamp_is_utc(self):
        ts = utc_now_iso()
        self.assertIn("+00:00", ts)

    def test_status_is_string_enum(self):
        self.assertEqual(CheckStatus.SKIPPED.value, "SKIPPED")
        self.assertEqual(CheckStatus.SKIPPED, "SKIPPED")


if __name__ == "__main__":
    unittest.main()
