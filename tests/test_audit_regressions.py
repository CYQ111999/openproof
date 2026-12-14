"""Independent audit regression tests.

These tests were written during the phase-2 independent audit to reproduce
real defects found by code review. They assert CORRECT behavior and are
expected to FAIL before the corresponding fixes are applied.

Do not weaken these expectations to make them pass. Fix the product code.
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from openproof.models import CheckStatus, Finding, RiskLevel, Severity, ToolInfo
from openproof import git_analyzer as ga
from openproof import secrets_scanner as ss
from openproof import static_analyzer as sa
from openproof import dependency_scanner as ds
from openproof import test_runner as tr
from openproof.scanner import discover_source_files, run_scan


class TestGitAnalyzerAudit(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _git(self, *args):
        return subprocess.run(["git", "-C", str(self.root), *args],
                              capture_output=True, timeout=30)

    def test_git_status_failure_is_not_silently_ignored(self):
        """BUG-02: git status failing must not yield a clean PASS with 0 files."""
        (self.root / ".git").mkdir()
        (self.root / "a.py").write_text("x=1\n", encoding="utf-8")
        real_git = ga._git

        def fake(repo, args):
            if args[0] == "status":
                return 128, b"", "fatal: simulated failure"
            if args[0] == "rev-parse" and "--is-inside-work-tree" in args:
                return 0, b"true", ""
            return real_git(repo, args)

        with mock.patch.object(ga, "_git", side_effect=fake):
            changes, _ = ga.analyze(self.root)
        self.assertTrue(changes.note, "git status failure must be recorded in note")
        self.assertIn("status", changes.note.lower(), "note should mention the failed command")

    def test_deleted_file_reported_as_deleted_not_modified(self):
        """BUG-11: deleted files keep their numstat +/- but type must remain deleted."""
        self._git("init", "-q")
        self._git("config", "user.email", "t@e.com")
        self._git("config", "user.name", "T")
        f = self.root / "gone.py"
        f.write_text("a\nb\nc\n", encoding="utf-8")
        self._git("add", ".")
        self._git("commit", "-qm", "init")
        f.unlink()
        changes, _ = ga.analyze(self.root)
        deleted = [x for x in changes.files if x.path == "gone.py"]
        self.assertEqual(len(deleted), 1)
        self.assertEqual(deleted[0].change_type, "deleted")

    def test_staged_new_file_is_added_not_modified(self):
        """BUG-13: a staged new file (porcelain 'A ') must be 'added'."""
        self._git("init", "-q")
        self._git("config", "user.email", "t@e.com")
        self._git("config", "user.name", "T")
        (self.root / "base.py").write_text("x=1\n", encoding="utf-8")
        self._git("add", ".")
        self._git("commit", "-qm", "init")
        (self.root / "staged.py").write_text("y=1\n", encoding="utf-8")
        self._git("add", "staged.py")
        changes, _ = ga.analyze(self.root)
        types = {x.path: x.change_type for x in changes.files}
        self.assertEqual(types.get("staged.py"), "added")

    def test_renamed_file_detected(self):
        self._git("init", "-q")
        self._git("config", "user.email", "t@e.com")
        self._git("config", "user.name", "T")
        (self.root / "old.py").write_text("a=1\n", encoding="utf-8")
        self._git("add", ".")
        self._git("commit", "-qm", "init")
        self._git("mv", "old.py", "new.py")
        changes, _ = ga.analyze(self.root)
        types = {x.path: x.change_type for x in changes.files}
        self.assertIn("new.py", types)
        self.assertEqual(types["new.py"], "renamed")

    def test_nested_git_directory_not_treated_as_source(self):
        """BUG-03b: a nested git repo's contents should not leak into parent scan."""
        self._git("init", "-q")
        self._git("config", "user.email", "t@e.com")
        self._git("config", "user.name", "T")
        (self.root / "top.py").write_text("x=1\n", encoding="utf-8")
        self._git("add", ".")
        self._git("commit", "-qm", "init")
        sub = self.root / "vendor" / "inner"
        sub.mkdir(parents=True)
        subprocess.run(["git", "init", "-q"], cwd=sub, capture_output=True)
        (sub / "secret.py").write_text("KEY='AKIAIOSFODNN7EXAMPLE'\n", encoding="utf-8")
        changes, _ = ga.analyze(self.root)
        paths = [x.path for x in changes.files]
        self.assertNotIn("vendor/inner/secret.py", paths)


class TestSecretsAudit(unittest.TestCase):
    def test_gitleaks_non_json_output_is_error_not_pass(self):
        """BUG-01: gitleaks emitting non-JSON must be ERROR, never PASS."""
        with mock.patch.object(ss, "find_tool", side_effect=lambda n: "/fake/gitleaks" if n == "gitleaks" else None):
            with mock.patch.object(ss, "run_command", return_value=(0, "WARNING: noisy\nnot json", False)):
                result = ss.scan("/tmp/project", ["a.py"])
        self.assertEqual(result.status, CheckStatus.ERROR,
                         "unparseable gitleaks output must be ERROR, not PASS")

    def test_deduplicate_same_secret_detected_by_multiple_patterns(self):
        """BUG-04: one secret value = one finding (dedupe by file+line+redacted value)."""
        findings = ss._scan_text('API_KEY = "AKIAIOSFODNN7EXAMPLE"\n', "a.py")
        aws = [f for f in findings if f.category == "aws_access_key"]
        self.assertEqual(len(aws), 1)

    def test_long_secret_evidence_reveals_no_contiguous_segment(self):
        """SEC: evidence must not expose a long contiguous substring of the secret."""
        secret = "AKIAIOSFODNN7EXAMPLE"
        findings = ss._scan_text(f'KEY = "{secret}"\n', "a.py")
        for f in findings:
            self.assertNotIn(secret, f.evidence or "")
            self.assertNotIn("AKIAIOSFODNN7", f.evidence or "")

    def test_multiple_secrets_in_one_file_all_detected(self):
        text = ('A = "AKIAIOSFODNN7EXAMPLE"\n'
                'B = "ghp_abcdefghijklmnopqrstuvwxyz0123456789"\n'
                'C = "-----BEGIN RSA PRIVATE KEY-----"\n')
        findings = ss._scan_text(text, "a.py")
        cats = {f.category for f in findings}
        self.assertIn("aws_access_key", cats)
        self.assertIn("github_token", cats)
        self.assertIn("private_key_block", cats)

    def test_placeholder_not_counted_as_high_confidence(self):
        findings = ss._scan_text('KEY="AKIAIOSFODNN7EXAMPLE" # your example here\n', "a.py")
        aws = [f for f in findings if f.category == "aws_access_key"]
        self.assertTrue(aws)
        self.assertTrue(all(f.confidence == "possible" for f in aws))

    def test_placeholder_assignment_not_a_finding(self):
        """BUG-12: documentation placeholders must not produce a FAIL."""
        findings = ss._scan_text("password='<the role's password>'\n", "README.md")
        generic = [f for f in findings if f.category == "generic_secret_assignment"]
        self.assertEqual(generic, [], "placeholder value must not be reported as a secret")


class TestStaticAudit(unittest.TestCase):
    def test_error_from_one_tool_not_masked_by_another_tools_findings(self):
        """BUG-06: an ERROR tool must keep the overall check as ERROR."""
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            (p / "a.py").write_text("eval('x')\n", encoding="utf-8")
            def fake_run(args, cwd, timeout=180):
                if args[0] == "ruff":
                    return -1, "timeout", True
                if args[0] == "bandit":
                    return 1, "a.py:1: Possible eval use", False
                return 0, "", False
            with mock.patch.object(sa, "run_command", side_effect=fake_run):
                with mock.patch.object(sa, "find_tool", side_effect=lambda n: "/fake/" + n if n in ("ruff", "bandit") else None):
                    result = sa.scan(str(p), ["a.py"])
        self.assertEqual(result.status, CheckStatus.ERROR,
                         "ERROR tool must not be downgraded to WARNING/FAIL by another tool's finding")

    def test_no_findings_but_nonzero_exit_is_error(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            (p / "a.py").write_text("x=1\n", encoding="utf-8")
            with mock.patch.object(sa, "find_tool", side_effect=lambda n: "/fake/ruff" if n == "ruff" else None):
                with mock.patch.object(sa, "run_command", return_value=(2, "internal error", False)):
                    result = sa.scan(str(p), ["a.py"])
        self.assertEqual(result.status, CheckStatus.ERROR)


class TestDependencyAudit(unittest.TestCase):
    def test_multiple_manifests_all_audited(self):
        """BUG-07: package.json + requirements.txt must both be audited."""
        calls = []
        def fake_run(args, cwd, timeout):
            calls.append(args[0])
            if "npm" in str(args[0]):
                return 0, json.dumps({"vulnerabilities": {}}), False
            if "pip-audit" in str(args[0]):
                return 0, json.dumps({"dependencies": [
                    {"name": "vulnpkg", "version": "1.0",
                     "vulns": [{"id": "CVE-TEST-0001"}]}]}), False
            return 0, "", False

        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            (p / "requirements.txt").write_text("vulnpkg==1.0\n", encoding="utf-8")
            (p / "package.json").write_text("{}", encoding="utf-8")
            names = ["npm", "pip-audit", "osv-scanner", "go"]
            with mock.patch.object(ds, "find_tool", side_effect=lambda n: "/fake/" + n if n in names else None):
                with mock.patch.object(ds, "run_command", side_effect=fake_run):
                    result = ds.scan(str(p))
        self.assertTrue(any("pip-audit" in str(c) for c in calls),
                        "Python manifest must also be audited")
        self.assertIn("CVE-TEST-0001", json.dumps(result.to_dict()))

    def test_network_failure_is_error_not_pass(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            (p / "package.json").write_text("{}", encoding="utf-8")
            with mock.patch.object(ds, "find_tool", side_effect=lambda n: "/fake/npm" if n == "npm" else None):
                with mock.patch.object(ds, "run_command",
                                       return_value=(1, json.dumps({"error": {"code": "ENOTFOUND"}}), False)):
                    result = ds.scan(str(p))
        self.assertEqual(result.status, CheckStatus.ERROR)
        self.assertNotEqual(result.status, CheckStatus.PASS)

    def test_empty_manifest_not_reported_as_clean(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            (p / "requirements.txt").write_text("", encoding="utf-8")
            with mock.patch.object(ds, "find_tool", return_value=None):
                result = ds.scan(str(p))
        self.assertNotEqual(result.status, CheckStatus.PASS)


class TestTestRunnerAudit(unittest.TestCase):
    def _script_result(self, script):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            (p / "package.json").write_text(json.dumps({"scripts": {"test": script}}), encoding="utf-8")
            return tr._safe_npm_test(p)

    def test_destructive_node_eval_script_rejected(self):
        """BUG-09: `node -e '...rmSync...'` must be rejected."""
        r = self._script_result("node -e 'require(\"fs\").rmSync(\"/data\",{recursive:true})'")
        self.assertEqual(r[0], "__REJECTED__")

    def test_arbitrary_node_script_rejected(self):
        r = self._script_result("node tools/delete_stuff.js")
        self.assertEqual(r[0], "__REJECTED__")

    def test_legit_node_test_allowed(self):
        r = self._script_result("node --test")
        self.assertNotEqual(r[0], "__REJECTED__")

    def test_failure_findings_redact_secrets(self):
        """BUG-08: raw tool output with secrets must be redacted in findings."""
        out = "FAILED tests/test.py::test - AssertionError: key=AKIAIOSFODNN7EXAMPLE\n"
        findings = tr._failure_findings(out, "pytest -q")
        self.assertTrue(findings)
        for f in findings:
            self.assertNotIn("AKIAIOSFODNN7EXAMPLE", f.message)


class TestReportPollutionAudit(unittest.TestCase):
    def test_own_report_files_not_scanned_as_source(self):
        """BUG-03: openproof-report.* must never be re-scanned as project source."""
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            (p / "app.py").write_text("x=1\n", encoding="utf-8")
            (p / "openproof-report.md").write_text("# report\n", encoding="utf-8")
            (p / "openproof-report.json").write_text("{}\n", encoding="utf-8")
            files = discover_source_files(p)
        self.assertNotIn("openproof-report.md", files)
        self.assertNotIn("openproof-report.json", files)

    def test_second_scan_does_not_include_previous_report(self):
        """Report written into project root must not pollute the next scan."""
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            (p / "app.py").write_text("x=1\n", encoding="utf-8")
            (p / "openproof-report.json").write_text('{"old":true}\n', encoding="utf-8")
            r = run_scan(str(p))
        paths = [f.path for f in r.git.files]
        self.assertNotIn("openproof-report.json", paths)


if __name__ == "__main__":
    unittest.main()
