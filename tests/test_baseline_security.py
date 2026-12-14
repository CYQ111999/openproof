"""Security regression tests for the project-local baseline (15 audit items).

These tests deliberately try to make the baseline suppress more than it was
configured to: broken files, unsafe paths, forged entries, rule mismatches,
renames, one-character edits and unreadable files. Every case must either
reject the entry or keep the real finding in the blocking set.

Secret values are assembled from fragments so this file does not become a new
self-scan finding.
"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from openproof import baseline as bl
from openproof.exit_codes import FINDINGS, evaluate
from openproof.models import CheckStatus, Severity
from openproof.report_generator import render_markdown
from openproof.scanner import run_scan

AWS = "AKIA" + "ZZ7Q2XK9MN4PQTUV"
GH = "ghp_" + "abcdefghijklmnopqrstuvwxyz0123456789"


def _digest(line: str) -> str:
    return "sha256:" + hashlib.sha256(line.encode("utf-8")).hexdigest()


def _write(root: Path, payload):
    (root / bl.BASELINE_FILENAME).write_text(
        json.dumps(payload, indent=2), encoding="utf-8"
    )


def _entry(path: str, line: str, reason="synthetic fixture", rule=None):
    e = {"path": path, "line_sha256": _digest(line), "reason": reason}
    if rule:
        e["rule"] = rule
    return e


class _Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def scan(self, **kw):
        return run_scan(str(self.root), **kw)

    def secret(self, name="app.py", value=AWS):
        line = f'KEY = "{value}"'
        (self.root / name).write_text(line + "\n", encoding="utf-8")
        return line


class TestBaselineSecurity(_Base):
    # 1) missing file -> normal scan
    def test_01_missing_baseline_is_noop(self):
        line = self.secret()
        c = self.scan().checks["secrets"]
        self.assertEqual(c.status, CheckStatus.FAIL)
        self.assertEqual(len(c.findings), 1)
        self.assertEqual(c.metrics["baseline_status"], "not-present")
        self.assertEqual(c.metrics["baseline_raw_findings"], 1)
        self.assertEqual(c.metrics["findings_after_baseline"], 1)
        self.assertNotIn("acknowledged_findings", c.metrics)
        self.assertEqual(c.metrics["baseline_entries_loaded"], 0)
        self.assertNotIn("baseline_file_sha256", c.metrics)
        self.assertEqual(_digest(line)[:7], "sha256:")

    # 2) empty file -> explicit invalid, nothing suppressed
    def test_02_empty_file_is_explicit_and_blocks(self):
        self.secret()
        (self.root / bl.BASELINE_FILENAME).write_text("", encoding="utf-8")
        b = bl.load_baseline(self.root)
        self.assertTrue(b.present)
        self.assertEqual(b.size, 0)
        self.assertIn("could not be read", b.warning)
        c = self.scan().checks["secrets"]
        self.assertEqual(c.status, CheckStatus.FAIL)
        self.assertEqual(c.metrics["baseline_status"], "invalid")
        self.assertIn("baseline_warning", c.metrics)

    # 3) malformed JSON -> explicit error, no suppression
    def test_03_corrupt_json_reports_warning_and_blocks(self):
        self.secret()
        (self.root / bl.BASELINE_FILENAME).write_text("{broken", encoding="utf-8")
        c = self.scan().checks["secrets"]
        self.assertEqual(c.status, CheckStatus.FAIL)
        self.assertEqual(c.metrics["baseline_status"], "invalid")
        self.assertIn("could not be read", c.metrics["baseline_warning"])
        self.assertIn("baseline_file_sha256", c.metrics)

    # 4) missing / wrong-typed fields -> explicit rejection
    def test_04_missing_and_wrong_type_fields(self):
        line = self.secret()
        cases = {
            "no_version": {"entries": [_entry("app.py", line)]},
            "no_entries": {"version": 1},
            "entries_not_list": {"version": 1, "entries": {}},
            "entry_missing_path": {"version": 1, "entries": [
                {"line_sha256": _digest(line), "reason": "x"}]},
            "entry_missing_digest": {"version": 1, "entries": [
                {"path": "app.py", "reason": "x"}]},
            "entry_missing_reason": {"version": 1, "entries": [
                {"path": "app.py", "line_sha256": _digest(line)}]},
            "entry_not_object": {"version": 1, "entries": ["junk"]},
            "rule_wrong_type": {"version": 1, "entries": [
                {"path": "app.py", "line_sha256": _digest(line),
                 "reason": "x", "rule": 7}]},
        }
        for name, payload in cases.items():
            with self.subTest(case=name):
                _write(self.root, payload)
                c = self.scan().checks["secrets"]
                self.assertEqual(c.status, CheckStatus.FAIL, name)
                self.assertEqual(len(c.findings), 1, name)
                self.assertEqual(c.metrics["baseline_status"], "invalid", name)
                self.assertEqual(c.metrics["baseline_entries_loaded"], 0, name)

    # 5a) byte-identical duplicates -> warning, one acknowledgement, no ambiguity
    def test_05_identical_duplicates_warn_and_acknowledge_once(self):
        line = self.secret()
        _write(self.root, {"version": 1, "entries": [
            _entry("app.py", line, reason="synthetic fixture"),
            _entry("app.py", line, reason="synthetic fixture"),
        ]})
        c = self.scan().checks["secrets"]
        self.assertEqual(c.findings, [])
        ack = c.metrics["acknowledged_findings"]
        self.assertEqual(len(ack), 1)
        self.assertEqual(ack[0]["reason"], "synthetic fixture")
        self.assertIn("duplicate", c.metrics["baseline_warning"])
        self.assertEqual(c.metrics["baseline_status"], "active")
        self.assertEqual(c.metrics["baseline_entries_loaded"], 1)
        self.assertEqual(c.metrics["baseline_raw_findings"], 1)
        self.assertEqual(c.metrics["findings_after_baseline"], 0)

    # 5b) same match condition, different reason -> CONFLICT, reject everything
    def test_05_conflicting_reason_rejects_whole_baseline(self):
        line = self.secret()
        _write(self.root, {"version": 1, "entries": [
            _entry("app.py", line, reason="first reason"),
            _entry("app.py", line, reason="second reason"),
        ]})
        b = bl.load_baseline(self.root)
        self.assertEqual(b.size, 0)
        self.assertIn("different reasons", b.conflict)
        c = self.scan().checks["secrets"]
        self.assertEqual(len(c.findings), 1)          # nothing suppressed
        self.assertEqual(c.status, CheckStatus.FAIL)
        self.assertEqual(c.metrics["baseline_status"], "conflict")
        self.assertNotIn("acknowledged_findings", c.metrics)
        self.assertEqual(c.metrics["baseline_entries_loaded"], 0)
        self.assertEqual(c.metrics["baseline_raw_findings"], 1)
        self.assertEqual(c.metrics["findings_after_baseline"], 1)
        self.assertIn("different reasons", c.metrics["baseline_conflict"])
        self.assertIn("CONFLICT", c.metrics["baseline_warning"])
        self.assertEqual(evaluate(self.scan(), fail_on="critical").code, FINDINGS)

    # 5c) same file+line, different rule -> CONFLICT (no wildcard/specific mix)
    def test_05_conflicting_rules_on_same_line_reject_baseline(self):
        line = self.secret()
        for first_rule, second_rule in (("aws_access_key", "github_token"),
                                        (None, "aws_access_key")):
            with self.subTest(first=first_rule, second=second_rule):
                _write(self.root, {"version": 1, "entries": [
                    _entry("app.py", line, reason="first", rule=first_rule),
                    _entry("app.py", line, reason="second", rule=second_rule),
                ]})
                bl_result = bl.load_baseline(self.root)
                self.assertEqual(bl_result.size, 0)
                self.assertIn("different rules", bl_result.conflict)
                c = self.scan().checks["secrets"]
                self.assertEqual(len(c.findings), 1)
                self.assertEqual(c.metrics["baseline_status"], "conflict")
                self.assertNotIn("acknowledged_findings", c.metrics)

    # 5d) conflicts canonicalized across detector rule aliases
    def test_05_alias_rule_conflict_is_detected(self):
        line = self.secret()
        _write(self.root, {"version": 1, "entries": [
            _entry("app.py", line, reason="a", rule="aws-secret-access-key"),
            _entry("app.py", line, reason="b", rule="aws_secret_access_key"),
        ]})
        self.assertTrue(bl.load_baseline(self.root).conflict)
        c = self.scan().checks["secrets"]
        self.assertEqual(len(c.findings), 1)
        self.assertEqual(c.metrics["baseline_status"], "conflict")

    # 5e) duplicate count must not inflate/deflate acknowledged statistics
    def test_05_duplicate_does_not_change_ack_statistics(self):
        line = self.secret()
        _write(self.root, {"version": 1, "entries": [
            _entry("app.py", line), _entry("app.py", line),
            _entry("app.py", line),
        ]})
        c = self.scan().checks["secrets"]
        self.assertEqual(c.metrics["baseline_raw_findings"], 1)
        self.assertEqual(len(c.metrics["acknowledged_findings"]), 1)
        self.assertEqual(c.metrics["findings_after_baseline"], 0)
        self.assertEqual(c.metrics["baseline_entries_loaded"], 1)
        self.assertEqual(c.metrics["baseline_status"], "active")
        self.assertIn("2 identical duplicate", c.metrics["baseline_warning"])

    # 5f) conflicting baseline cannot be force-enabled past --no-baseline
    def test_05_no_baseline_ignores_conflicting_file(self):
        line = self.secret()
        _write(self.root, {"version": 1, "entries": [
            _entry("app.py", line, reason="a"),
            _entry("app.py", line, reason="b"),
        ]})
        c = self.scan(use_baseline=False).checks["secrets"]
        self.assertEqual(c.metrics["baseline_status"], "disabled")
        self.assertNotIn("baseline_conflict", c.metrics)
        self.assertEqual(len(c.findings), 1)
        self.assertEqual(c.metrics["baseline_raw_findings"], 1)
        self.assertEqual(c.metrics["findings_after_baseline"], 1)

    # 6) absolute paths -> rejected
    def test_06_absolute_paths_rejected(self):
        line = self.secret()
        for bad in ("/etc/app.py", "C:/secret/app.py", "C:\\secret\\app.py",
                    "\\\\server\\share\\app.py", "//server/share/app.py"):
            with self.subTest(path=bad):
                _write(self.root, {"version": 1, "entries": [_entry(bad, line)]})
                b = bl.load_baseline(self.root)
                self.assertEqual(b.size, 0, bad)
                self.assertEqual(self.scan().checks["secrets"].status, CheckStatus.FAIL)

    # 7) traversal -> rejected
    def test_07_traversal_paths_rejected(self):
        line = self.secret()
        for bad in ("../outside.py", "a/../outside.py", "..\\outside.py",
                    "a\\..\\outside.py", "a/./outside.py", "a//outside.py",
                    "a/b/"):
            with self.subTest(path=bad):
                _write(self.root, {"version": 1, "entries": [_entry(bad, line)]})
                self.assertEqual(bl.load_baseline(self.root).size, 0, bad)
                self.assertEqual(self.scan().checks["secrets"].status, CheckStatus.FAIL)

    # 8) mixed separators cannot bypass path restrictions
    def test_08_mixed_separator_traversal_never_suppresses(self):
        line = self.secret()
        _write(self.root, {"version": 1, "entries": [
            _entry("safe\\..\\..\\outside.py", line)]})
        b = bl.load_baseline(self.root)
        self.assertEqual(b.size, 0)
        self.assertEqual(self.scan().checks["secrets"].status, CheckStatus.FAIL)

    def test_08_mixed_separator_literal_filename_not_aliased(self):
        # On POSIX, 'a\b.py' is a DIFFERENT file from 'a/b.py'. The baseline
        # must not acknowledge a finding from one using an entry for the other.
        (self.root / "a").mkdir(exist_ok=True)
        line = self.secret("a/b.py")
        alias = "a\\b.py" if os.name != "nt" else "a/b.py"
        _write(self.root, {"version": 1, "entries": [_entry(alias, line)]})
        c = self.scan().checks["secrets"]
        if os.name == "nt":
            self.assertEqual(c.findings, [])
        else:
            self.assertEqual(len(c.findings), 1)
            self.assertEqual(c.findings[0].file, "a/b.py")

    # 9) rename invalidates the entry
    def test_09_rename_invalidates_entry(self):
        line = self.secret("old.py")
        _write(self.root, {"version": 1, "entries": [_entry("old.py", line)]})
        self.assertEqual(self.scan().checks["secrets"].findings, [])
        (self.root / "new.py").write_text((self.root / "old.py").read_text(encoding="utf-8"),
                                          encoding="utf-8")
        (self.root / "old.py").unlink()
        c = self.scan().checks["secrets"]
        self.assertEqual(len(c.findings), 1)
        self.assertEqual(c.findings[0].file, "new.py")
        self.assertEqual(c.metrics.get("acknowledged_findings"), None)

    # 10) one-character edit invalidates the entry
    def test_10_one_character_edit_invalidates_entry(self):
        line = self.secret()
        _write(self.root, {"version": 1, "entries": [_entry("app.py", line)]})
        self.assertEqual(self.scan().checks["secrets"].findings, [])
        edited = line.replace(AWS, AWS[:-1] + "Y")
        (self.root / "app.py").write_text(edited + "\n", encoding="utf-8")
        c = self.scan().checks["secrets"]
        self.assertEqual(len(c.findings), 1)
        self.assertEqual(c.findings[0].severity, Severity.CRITICAL)

    # 11) two rules on the same line: only the configured rule is acknowledged
    def test_11_two_rules_on_one_line(self):
        line = f'A = "{AWS}"; B = "{GH}"'
        (self.root / "app.py").write_text(line + "\n", encoding="utf-8")
        _write(self.root, {"version": 1, "entries": [
            _entry("app.py", line, rule="aws_access_key")]})
        c = self.scan().checks["secrets"]
        self.assertEqual([f.category for f in c.findings], ["github_token"])
        self.assertEqual(len(c.metrics["acknowledged_findings"]), 1)
        self.assertEqual(c.metrics["acknowledged_findings"][0]["severity"], "CRITICAL")

    # 12) rule mismatch must not acknowledge; detector aliases must map
    def test_12_rule_mismatch_and_alias(self):
        line = self.secret()
        for wrong in ("github_token", "made-up-rule", "dotenv_credential"):
            with self.subTest(rule=wrong):
                _write(self.root, {"version": 1, "entries": [
                    _entry("app.py", line, rule=wrong)]})
                self.assertEqual(self.scan().checks["secrets"].status, CheckStatus.FAIL)
        for alias in ("aws-access-token", "aws_secret_access_key"):
            with self.subTest(alias=alias):
                _write(self.root, {"version": 1, "entries": [
                    _entry("app.py", line, rule=alias)]})
                self.assertEqual(self.scan().checks["secrets"].findings, [])

    # 13) forgery / edits are visible via the recorded file digest; --no-baseline
    def test_13_baseline_edit_changes_digest_and_outcome(self):
        line = self.secret()
        _write(self.root, {"version": 1, "entries": [_entry("app.py", line)]})
        first = self.scan().checks["secrets"]
        self.assertEqual(first.findings, [])
        digest1 = first.metrics["baseline_file_sha256"]
        # Forge a second entry pointing at the same line but a different rule;
        # the first still wins, yet the file fingerprint changes.
        payload = json.loads((self.root / bl.BASELINE_FILENAME).read_text(encoding="utf-8"))
        payload["entries"].append(_entry("app.py", line, reason="forged"))
        _write(self.root, payload)
        second = self.scan().checks["secrets"]
        self.assertNotEqual(digest1, second.metrics["baseline_file_sha256"])
        self.assertIn("duplicate", second.metrics["baseline_warning"])

    def test_13_no_baseline_flag_disables_all_acknowledgements(self):
        line = self.secret()
        _write(self.root, {"version": 1, "entries": [_entry("app.py", line)]})
        normal = self.scan()
        self.assertEqual(normal.checks["secrets"].findings, [])
        strict = self.scan(use_baseline=False)
        c = strict.checks["secrets"]
        self.assertEqual(len(c.findings), 1)
        self.assertEqual(c.metrics["baseline_status"], "disabled")
        self.assertTrue(c.metrics["baseline_disabled"])
        self.assertNotIn("acknowledged_findings", c.metrics)
        self.assertEqual(evaluate(strict, fail_on="critical").code, FINDINGS)

    # 14) unreadable baseline never returns a safe pass
    def test_14_unreadable_baseline_never_passes(self):
        line = self.secret()
        _write(self.root, {"version": 1, "entries": [_entry("app.py", line)]})
        real_read_bytes = Path.read_bytes

        def deny_baseline(self_path, *args, **kwargs):
            if self_path.name == bl.BASELINE_FILENAME:
                raise OSError("denied")
            return real_read_bytes(self_path, *args, **kwargs)

        with mock.patch.object(Path, "read_bytes", deny_baseline):
            b = bl.load_baseline(self.root)
            self.assertEqual(b.size, 0)
            self.assertTrue(b.read_error)
            result = self.scan()
        c = result.checks["secrets"]
        self.assertEqual(c.status, CheckStatus.FAIL)
        self.assertEqual(c.metrics["baseline_status"], "invalid")
        self.assertEqual(c.metrics["baseline_read_error"], "OSError")

    # 15) reports record acknowledged findings with original severity/reason
    def test_15_json_and_markdown_report_all_acknowledged_details(self):
        line = self.secret()
        _write(self.root, {"version": 1, "entries": [
            _entry("app.py", line, reason="documented synthetic fixture")]})
        result = self.scan()
        c = result.checks["secrets"]
        ack = c.metrics["acknowledged_findings"][0]
        for key in ("severity", "category", "file", "line", "evidence",
                    "line_sha256", "reason"):
            self.assertIn(key, ack)
        self.assertEqual(ack["severity"], "CRITICAL")
        self.assertEqual(ack["reason"], "documented synthetic fixture")
        self.assertEqual(c.metrics["baseline_raw_findings"], 1)
        self.assertEqual(c.metrics["findings_after_baseline"], 0)
        md = render_markdown(result, ["no action"])
        self.assertIn("Acknowledged via project baseline", md)
        self.assertIn("documented synthetic fixture", md)
        self.assertIn("raw 1, acknowledged 1, effective 0", md)
        self.assertIn("CRITICAL", md)
        self.assertIn(c.metrics["baseline_file_sha256"], md)

    def test_15_no_baseline_terminal_and_report_are_explicit(self):
        line = self.secret()
        _write(self.root, {"version": 1, "entries": [_entry("app.py", line)]})
        env = os.environ.copy()
        project = str(Path(__file__).resolve().parents[1])
        env["PYTHONPATH"] = project + os.pathsep + env.get("PYTHONPATH", "")
        common = [sys.executable, "-m", "openproof.cli", "scan", ".",
                  "--no-report", "--no-baseline", "--fail-on", "critical"]
        text = subprocess.run(common + ["--format", "text"], cwd=str(self.root),
                              capture_output=True, text=True, encoding="utf-8",
                              errors="replace", env=env)
        self.assertEqual(text.returncode, 1)
        self.assertIn("Baseline:           disabled", text.stdout)
        self.assertIn("acknowledged 0", text.stdout)
        self.assertIn("Gate:               BLOCK", text.stdout)
        js = subprocess.run(common + ["--format", "json"], cwd=str(self.root),
                            capture_output=True, text=True, encoding="utf-8",
                            errors="replace", env=env)
        self.assertEqual(js.returncode, 1)
        c = json.loads(js.stdout)["checks"]["secrets"]
        self.assertEqual(c["metrics"]["baseline_status"], "disabled")
        self.assertTrue(c["metrics"]["baseline_disabled"])
        self.assertNotIn("acknowledged_findings", c["metrics"])
        self.assertEqual(c["metrics"]["baseline_raw_findings"], 1)
        self.assertEqual(c["metrics"]["findings_after_baseline"], 1)
        md = render_markdown(self.scan(use_baseline=False), [])
        self.assertIn("**Baseline status:** disabled", md)
        self.assertIn("raw 1, acknowledged 0, effective 1", md)

    def test_15_partial_ack_keeps_counts_consistent(self):
        line = self.secret("a.py")
        self.secret("b.py", AWS[:-1] + "Y")
        _write(self.root, {"version": 1, "entries": [_entry("a.py", line)]})
        c = self.scan().checks["secrets"]
        self.assertEqual(c.metrics["baseline_raw_findings"], 2)
        self.assertEqual(len(c.metrics["acknowledged_findings"]), 1)
        self.assertEqual(c.metrics["findings_after_baseline"], 1)
        self.assertEqual(len(c.findings), 1)
        self.assertEqual(c.status, CheckStatus.FAIL)


if __name__ == "__main__":
    unittest.main()
