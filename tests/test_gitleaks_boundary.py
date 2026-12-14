"""Independent D-5 verification: gitleaks abnormal-result handling.

D-5 is a DOWNGRADED residual risk, not a confirmed deterministic bug. These
tests probe the existing five guards and the PASS/FAIL/SKIPPED/ERROR contract.
A structural anomaly that yields PASS without a verdict is a real defect and
must be fixed -- never hidden by relaxing assertions.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from openproof import secrets_scanner as ss
from openproof.models import CheckStatus


class _GitleaksHarness(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="op-d5-")
        self.root = Path(self._tmp.name)
        (self.root / "app.py").write_text("x = 1\n", encoding="utf-8")

    def tearDown(self):
        self._tmp.cleanup()

    def scan_with(self, *, rc=0, output="", report=None, write_report=True,
                  timed_out=False, files=None):
        """Drive ss.scan() with a controlled fake gitleaks invocation."""
        def fake_run(args, cwd, timeout=120):
            self.args = args
            if write_report:
                path = Path(args[args.index("--report-path") + 1])
                body = report
                if not isinstance(body, str):
                    body = json.dumps(body)
                path.write_text(body, encoding="utf-8")
            return rc, output, timed_out

        with mock.patch.object(ss, "find_tool", return_value="gitleaks"), \
             mock.patch.object(ss, "run_command", side_effect=fake_run):
            return ss.scan(str(self.root), files if files is not None else ["app.py"])


class TestNormalAndEmpty(_GitleaksHarness):
    def test_clean_report_is_pass_with_verdict(self):
        result = self.scan_with(report=[])
        self.assertEqual(result.status, CheckStatus.PASS)
        self.assertIn("no secrets", result.summary.lower())
        self.assertEqual(result.metrics["findings"], 0)

    def test_real_finding_is_fail_with_redacted_evidence(self):
        result = self.scan_with(report=[{
            "File": "app.py", "RuleID": "generic-api-key", "StartLine": 1,
            "Description": "found", "Secret": "supersecretvalue123",
        }])
        self.assertEqual(result.status, CheckStatus.FAIL)
        self.assertEqual(len(result.findings), 1)
        self.assertNotIn("supersecretvalue123", json.dumps(result.to_dict()))

    def test_empty_file_scope_is_skipped_not_pass(self):
        result = self.scan_with(files=[], report=[])
        self.assertEqual(result.status, CheckStatus.SKIPPED)
        self.assertIn("no readable", result.summary.lower())


class TestAdverseResults(_GitleaksHarness):
    def test_nonzero_exit_is_error(self):
        result = self.scan_with(rc=2, write_report=False, output="fatal: bad config")
        self.assertEqual(result.status, CheckStatus.ERROR)

    def test_missing_report_is_error(self):
        result = self.scan_with(rc=1, write_report=False, output="leaks found")
        self.assertEqual(result.status, CheckStatus.ERROR)

    def test_empty_report_file_is_error(self):
        result = self.scan_with(report="")
        self.assertEqual(result.status, CheckStatus.ERROR)

    def test_invalid_json_is_error(self):
        result = self.scan_with(report="not json at all")
        self.assertEqual(result.status, CheckStatus.ERROR)

    def test_non_list_json_is_error_not_pass(self):
        # A malformed report object carries NO verdict. Treating it as
        # "no secrets" would be an error -> PASS misclassification.
        result = self.scan_with(report={"unexpected": "object"})
        self.assertEqual(result.status, CheckStatus.ERROR)

    def test_non_object_row_is_error_not_pass(self):
        result = self.scan_with(report=["just a string", 42])
        self.assertEqual(result.status, CheckStatus.ERROR)

    def test_timeout_is_error(self):
        result = self.scan_with(timed_out=True, write_report=False,
                                output="partial output")
        self.assertEqual(result.status, CheckStatus.ERROR)

    def test_internal_error_with_empty_report_is_error(self):
        result = self.scan_with(rc=1, report=[], output="ERR error=could not read")
        self.assertEqual(result.status, CheckStatus.ERROR)

    def test_tool_launch_failure_is_error(self):
        # utils._run converts a missing executable to rc=-1; the check must
        # surface that as ERROR, never as "no secrets" PASS.
        with mock.patch.object(ss, "find_tool", return_value="no-such-gitleaks-binary"):
            result = ss.scan(str(self.root), ["app.py"])
        self.assertEqual(result.status, CheckStatus.ERROR)


if __name__ == "__main__":
    unittest.main()
