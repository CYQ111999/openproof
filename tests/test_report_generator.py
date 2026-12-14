"""Tests for report content and JSON schema stability."""
import json
import tempfile
import unittest
from pathlib import Path

from openproof.models import (
    CheckResult, CheckStatus, Finding, RiskAssessment, RiskLevel,
    ScanResult, Severity, ToolInfo,
)
from openproof.report_generator import build_recommendations, render_markdown, write_reports


def sample_result():
    return ScanResult(
        project_path="/tmp/proj", scan_time="2026-01-01T00:00:00+00:00",
        checks={
            "secrets": CheckResult(
                key="secrets", title="Secret Detection", status=CheckStatus.FAIL,
                tool=ToolInfo(name="gitleaks", version="8.0", available=True),
                findings=[Finding(tool="gitleaks", category="aws", severity=Severity.CRITICAL,
                                  message="AWS key", file="src/a.py", line=5,
                                  evidence="AKIA…(len=20)")],
            ),
            "static": CheckResult(
                key="static", title="Static Analysis", status=CheckStatus.SKIPPED,
                tool=ToolInfo(name="ruff", available=False, note="not installed"),
                summary="no tool",
            ),
        },
        risk=RiskAssessment(overall=RiskLevel.HIGH, executed=1, total=4,
                            coverage_percent=25.0, skipped_keys=["static", "dependencies", "tests"]),
    )


class TestReport(unittest.TestCase):
    def test_markdown_has_all_13_sections(self):
        r = sample_result()
        recs = build_recommendations(r)
        md = render_markdown(r, recs)
        for n in range(1, 14):
            self.assertIn(f"## {n}.", md)
        self.assertIn("CRITICAL", md)
        self.assertIn("SKIPPED", md)
        self.assertIn("src/a.py", md)

    def test_json_stable_and_roundtrips(self):
        r = sample_result()
        with tempfile.TemporaryDirectory() as d:
            paths = write_reports(r, d)
            data = json.loads(Path(paths[1]).read_text(encoding="utf-8"))
            self.assertEqual(data["schema_version"], "1.0")
            self.assertEqual(data["checks"]["secrets"]["status"], "FAIL")
            self.assertEqual(data["risk"]["overall"], "HIGH")
            self.assertEqual(len(data["checks"]["secrets"]["findings"]), 1)

    def test_never_claims_pass_for_skipped(self):
        r = sample_result()
        recs = build_recommendations(r)
        self.assertTrue(any("did not run" in x for x in recs))
        self.assertTrue(any("25.0%" in x for x in recs))


if __name__ == "__main__":
    unittest.main()
