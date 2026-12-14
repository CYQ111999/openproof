"""Regression tests for the project-local secret-finding baseline.

Two groups, as required by the self-scan audit:

A. OpenProof's own synthetic samples are acknowledged precisely, with a
   recorded reason, and nothing else is suppressed.
B. Real-looking credentials OUTSIDE the baseline (including in ordinary
   Python/JavaScript/Go files) are still detected at original severity, and
   the findings gate still returns its blocking exit code.

Secret values are assembled from fragments at runtime so this test file does
not itself become a new secret-shaped finding during OpenProof's self-scan.
"""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from openproof import baseline as bl
from openproof.exit_codes import FINDINGS, evaluate
from openproof.models import CheckStatus, Severity
from openproof.scanner import run_scan

# Built at runtime; no contiguous secret literal in this source file.
AWS = "AKIA" + "ZZ7Q2XK9MN4PQTUV"          # would be CRITICAL, high confidence
AWS_EXAMPLE = "AKIA" + "IOSFODNN7EXAMPLE"  # canonical AWS docs example key
GH = "ghp_" + "abcdefghijklmnopqrstuvwxyz0123456789"


def _digest(line: str) -> str:
    return "sha256:" + hashlib.sha256(line.encode("utf-8")).hexdigest()


def _write_baseline(root: Path, entries):
    payload = {
        "version": 1,
        "entries": entries,
    }
    (root / bl.BASELINE_FILENAME).write_text(
        json.dumps(payload, indent=2), encoding="utf-8"
    )


def _entry(path, line_text, reason="synthetic fixture", rule=None):
    e = {"path": path, "line_sha256": _digest(line_text), "reason": reason}
    if rule:
        e["rule"] = rule
    return e


class _TempProject(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _secrets(self):
        return run_scan(str(self.root)).checks["secrets"]


class TestBaselineLoading(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_missing_baseline_is_noop(self):
        b = bl.load_baseline(self.root)
        self.assertEqual(b.size, 0)
        self.assertEqual(b.warning, "")

    def test_valid_baseline_loads(self):
        _write_baseline(self.root, [_entry("a.py", 'KEY="' + AWS + '"')])
        b = bl.load_baseline(self.root)
        self.assertEqual(b.size, 1)
        self.assertEqual(b.warning, "")

    def test_malformed_json_suppresses_nothing(self):
        (self.root / bl.BASELINE_FILENAME).write_text("{not json", encoding="utf-8")
        b = bl.load_baseline(self.root)
        self.assertEqual(b.size, 0)
        self.assertIn("could not be read", b.warning)

    def test_wrong_version_suppresses_nothing(self):
        (self.root / bl.BASELINE_FILENAME).write_text(
            json.dumps({"version": 99, "entries": []}), encoding="utf-8"
        )
        b = bl.load_baseline(self.root)
        self.assertEqual(b.size, 0)
        self.assertIn("unsupported version", b.warning)

    def test_absolute_path_entry_rejected(self):
        bad = _entry("C:/secret/app.py", "x=1")
        bad["path"] = "C:/secret/app.py"
        _write_baseline(self.root, [bad])
        self.assertEqual(bl.load_baseline(self.root).size, 0)

    def test_traversal_path_entry_rejected(self):
        bad = _entry("a.py", "x=1")
        bad["path"] = "../outside.py"
        _write_baseline(self.root, [bad])
        self.assertEqual(bl.load_baseline(self.root).size, 0)

    def test_missing_reason_entry_rejected(self):
        e = _entry("a.py", "x=1")
        del e["reason"]
        _write_baseline(self.root, [e])
        self.assertEqual(bl.load_baseline(self.root).size, 0)

    def test_bad_digest_entry_rejected(self):
        e = _entry("a.py", "x=1")
        e["line_sha256"] = "not-a-digest"
        _write_baseline(self.root, [e])
        self.assertEqual(bl.load_baseline(self.root).size, 0)

    def test_rule_is_canonicalised(self):
        self.assertEqual(bl.canonical_rule("aws-access-token"), "aws_access_key")
        self.assertEqual(bl.canonical_rule("aws_access_key"), "aws_access_key")
        self.assertEqual(bl.canonical_rule("generic-api-key"), "generic_secret_assignment")
        self.assertEqual(bl.canonical_rule("ghp-nonsense"), "ghp-nonsense")


class TestBaselineGroupA(_TempProject):
    """OpenProof's own samples: precise acknowledgement, nothing else hidden."""

    def test_no_baseline_findings_remain(self):
        (self.root / "app.py").write_text("KEY = \"" + AWS + "\"\n", encoding="utf-8")
        c = self._secrets()
        self.assertTrue(any(f.severity == Severity.CRITICAL for f in c.findings))
        self.assertNotIn("acknowledged_findings", c.metrics)

    def test_exact_line_is_acknowledged(self):
        line = "KEY = \"" + AWS + "\""
        (self.root / "app.py").write_text(line + "\n", encoding="utf-8")
        _write_baseline(self.root, [_entry("app.py", line, reason="unit-test input")])
        c = self._secrets()
        self.assertEqual(c.status, CheckStatus.PASS)
        self.assertEqual(c.findings, [])
        ack = c.metrics.get("acknowledged_findings", [])
        self.assertEqual(len(ack), 1)
        self.assertEqual(ack[0]["reason"], "unit-test input")
        self.assertEqual(ack[0]["severity"], "CRITICAL")
        self.assertEqual(ack[0]["file"], "app.py")

    def test_editing_the_line_voids_the_exception(self):
        original = "KEY = \"" + AWS + "\""
        (self.root / "app.py").write_text(original + "\n", encoding="utf-8")
        _write_baseline(self.root, [_entry("app.py", original)])
        # A real, different value replaces the acknowledged fake on that line.
        edited = "KEY = \"" + AWS_EXAMPLE + "\""
        (self.root / "app.py").write_text(edited + "\n", encoding="utf-8")
        c = self._secrets()
        self.assertTrue(c.findings, "changed line must no longer be suppressed")
        self.assertEqual(c.metrics.get("acknowledged_findings"), None)

    def test_same_line_hash_in_other_file_not_suppressed(self):
        line = "KEY = \"" + AWS + "\""
        (self.root / "a.py").write_text(line + "\n", encoding="utf-8")
        (self.root / "b.py").write_text(line + "\n", encoding="utf-8")
        _write_baseline(self.root, [_entry("a.py", line)])
        c = self._secrets()
        self.assertEqual(len(c.findings), 1)
        self.assertEqual(c.findings[0].file, "b.py")

    def test_other_line_in_same_file_not_suppressed(self):
        line = "KEY = \"" + AWS + "\""
        (self.root / "a.py").write_text(
            line + "\nOTHER = \"" + AWS + "\"\n", encoding="utf-8"
        )
        _write_baseline(self.root, [_entry("a.py", line)])
        c = self._secrets()
        self.assertEqual(len(c.findings), 1)
        self.assertEqual(c.findings[0].line, 2)

    def test_rule_scope_does_not_cover_other_rule(self):
        line = "KEY = \"" + AWS + "\""
        (self.root / "a.py").write_text(line + "\n", encoding="utf-8")
        _write_baseline(self.root, [_entry("a.py", line, rule="github_token")])
        c = self._secrets()
        self.assertTrue(c.findings, "rule mismatch must not be suppressed")

    def test_baseline_only_affects_secrets_check(self):
        line = "KEY = \"" + AWS + "\""
        (self.root / "a.py").write_text("eval('x')\n" + line + "\n", encoding="utf-8")
        _write_baseline(self.root, [_entry("a.py", line)])
        result = run_scan(str(self.root))
        # The static check is untouched even though a baseline is active.
        self.assertIn("static", result.checks)


class TestBaselineGroupB(_TempProject):
    """Real risks outside the baseline must still be detected and block."""

    def test_real_aws_key_outside_tests_is_critical_and_blocks(self):
        line = "AWS_KEY = \"" + AWS + "\""
        (self.root / "app.py").write_text(line + "\n", encoding="utf-8")
        # A baseline exists, but for an unrelated file/line.
        _write_baseline(self.root, [_entry("unrelated.py", "x=1")])
        c = self._secrets()
        self.assertEqual(c.status, CheckStatus.FAIL)
        aws = [f for f in c.findings if "aws" in f.category.lower()]
        self.assertTrue(aws)
        self.assertTrue(all(f.severity == Severity.CRITICAL for f in aws))
        decision = evaluate(run_scan(str(self.root)), fail_on="critical")
        self.assertEqual(decision.code, FINDINGS)

    def test_real_github_token_in_javascript_detected(self):
        line = "const token = \"" + GH + "\";"
        (self.root / "index.js").write_text(line + "\n", encoding="utf-8")
        _write_baseline(self.root, [_entry("app.py", "x=1")])
        c = self._secrets()
        gh = [f for f in c.findings if f.category == "github_token"]
        self.assertTrue(gh)
        self.assertTrue(all(f.severity == Severity.CRITICAL for f in gh))

    def test_real_credential_in_go_file_detected(self):
        line = "package main\nvar key = \"" + AWS + "\"\n"
        (self.root / "main.go").write_text(line, encoding="utf-8")
        _write_baseline(self.root, [_entry("app.py", "x=1")])
        c = self._secrets()
        self.assertTrue(any(f.category == "aws_access_key" for f in c.findings))

    def test_severity_not_lowered_by_baseline(self):
        line = "KEY = \"" + AWS + "\""
        (self.root / "app.py").write_text(line + "\n", encoding="utf-8")
        # An entry that acknowledges this very line with a HIGH rule would be
        # wrong; severity recorded in the acknowledged record is the ORIGINAL.
        _write_baseline(self.root, [_entry("app.py", line)])
        c = self._secrets()
        self.assertEqual(c.findings, [])
        ack = c.metrics["acknowledged_findings"][0]
        self.assertEqual(ack["severity"], "CRITICAL")

    def test_fake_value_in_unlisted_file_still_detected(self):
        # Even AWS's canonical EXAMPLE key in a file not covered by the
        # baseline is reported (as HIGH with possible confidence).
        line = "KEY = \"" + AWS_EXAMPLE + "\""
        (self.root / "app.py").write_text(line + "\n", encoding="utf-8")
        _write_baseline(self.root, [_entry("other.py", "x=1")])
        c = self._secrets()
        self.assertTrue(c.findings)
        self.assertTrue(all(f.confidence == "possible" for f in c.findings))


if __name__ == "__main__":
    unittest.main()
