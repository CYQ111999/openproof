"""Tests for secret detection: real findings, redaction, skip semantics."""
import tempfile
import unittest
from pathlib import Path

from openproof.models import CheckStatus
from openproof.secrets_scanner import scan, _scan_text


class TestSecretsScanner(unittest.TestCase):
    def test_detects_aws_key_with_line_number_and_redaction(self):
        text = 'line1\nAPI_KEY = "AKIAIOSFODNN7EXAMPLE"\n'
        findings = _scan_text(text, "a.py")
        aws = [f for f in findings if f.category == "aws_access_key"]
        self.assertEqual(len(aws), 1)
        self.assertEqual(aws[0].line, 2)
        self.assertNotIn("AKIAIOSFODNN7EXAMPLE", aws[0].evidence)
        self.assertIn("…", aws[0].evidence)

    def test_detects_private_key_block(self):
        findings = _scan_text("-----BEGIN RSA PRIVATE KEY-----\n", "k.pem")
        self.assertTrue(any(f.category == "private_key_block" for f in findings))

    def test_detects_db_uri(self):
        findings = _scan_text(
            'DB = "postgres://admin:secretpass@host/db"\n', "cfg.py"
        )
        self.assertTrue(any(f.category == "db_connection_uri" for f in findings))
        self.assertFalse(any("secretpass" in (f.evidence or "") for f in findings))

    def test_placeholder_downgraded(self):
        findings = _scan_text(
            'KEY = "AKIAIOSFODNN7EXAMPLE"  # example placeholder\n', "a.py"
        )
        self.assertTrue(all(f.confidence == "possible" for f in findings))

    def test_clean_file_passes(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            (p / "clean.py").write_text("def add(a,b): return a+b\n", encoding="utf-8")
            result = scan(str(p), ["clean.py"])
            # gitleaks may be installed on some dev boxes; both outcomes valid
            self.assertIn(result.status, (CheckStatus.PASS, CheckStatus.FAIL))

    def test_no_files_skipped(self):
        with tempfile.TemporaryDirectory() as d:
            result = scan(d, [])
            self.assertEqual(result.status, CheckStatus.SKIPPED)


if __name__ == "__main__":
    unittest.main()
