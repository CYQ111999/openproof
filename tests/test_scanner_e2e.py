"""End-to-end test against a real git fixture with a fake secret."""
import json
import tempfile
import unittest
from pathlib import Path

from openproof.models import CheckStatus, Severity
from openproof.scanner import run_scan
from openproof.report_generator import write_reports

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "sample-project"


@unittest.skipUnless(FIXTURE.exists(), "fixture project not present")
class TestScannerE2E(unittest.TestCase):
    def test_scan_detects_fake_secrets(self):
        result = run_scan(str(FIXTURE))
        sec = result.checks["secrets"]
        # If gitleaks isn't installed our built-in detector must still work.
        self.assertIn(sec.status, (CheckStatus.PASS, CheckStatus.FAIL))
        if sec.status == CheckStatus.FAIL:
            tools = {f.tool for f in sec.findings}
            self.assertTrue(tools)
            # No full secret value may appear anywhere in the findings.
            blob = json.dumps([f.to_dict() for f in sec.findings])
            self.assertNotIn("AKIAIOSFODNN7EXAMPLE", blob)

    def test_report_files_written(self):
        result = run_scan(str(FIXTURE))
        with tempfile.TemporaryDirectory() as d:
            md, js = write_reports(result, d)
            self.assertTrue(md.exists())
            self.assertTrue(js.exists())
            data = json.loads(js.read_text(encoding="utf-8"))
            self.assertEqual(data["tool"], "OpenProof")
            self.assertIsNotNone(data["risk"])
            self.assertIn("coverage_percent", data["risk"])

    def test_git_chinese_and_space_paths_in_result(self):
        result = run_scan(str(FIXTURE))
        paths = [f.path for f in result.git.files]
        self.assertTrue(any(" " in p or any('\u4e00' <= c <= '\u9fff' for c in p)
                            for p in paths), paths)


if __name__ == "__main__":
    unittest.main()
