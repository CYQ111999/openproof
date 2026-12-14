"""Regression tests found during the public-release dry run (0.1.0-rc1).

Each test here reproduces a defect that a first-time user hit when installing
the wheel into a clean virtualenv and scanning ordinary projects:

* a non-git project never had its ``.env`` / key files scanned, so the secret
  check could report PASS without reading the one file that matters most;
* the npm audit error for an unreadable lockfile claimed the lockfile was
  missing, hiding a real ERROR behind a SKIPPED;
* terminal/report wording told new users the wrong thing ("0 changed files",
  "install/enable the tool" for a project with nothing to audit).

Every assertion exercises real code; nothing is hardcoded to PASS.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from openproof import dependency_scanner as ds
from openproof import secrets_scanner as ss
from openproof.cli import _display_path
from openproof.models import CheckResult, ScanResult, ToolInfo
from openproof.report_generator import build_recommendations
from openproof.scanner import discover_source_files, run_scan

GIT = shutil.which("git")


def builtin_detector_only():
    """Force the built-in regex path.

    These assertions are about the fallback detector that ships with OpenProof,
    so they must behave the same whether or not gitleaks happens to be on PATH.
    """
    return mock.patch.object(ss, "find_tool", return_value=None)


class TestCredentialFilesAreScanned(unittest.TestCase):
    """A whole-project scan must include credential files, not just source."""

    def _dir(self):
        d = Path(tempfile.mkdtemp(prefix="op-cred-"))
        self.addCleanup(shutil.rmtree, d, True)
        return d

    def test_env_is_discovered_in_fallback_scan(self):
        d = self._dir()
        (d / "app.py").write_text("x = 1\n", encoding="utf-8")
        (d / ".env").write_text("AWS_ACCESS_KEY_ID=AKIAIOSFODNN7EXAMPLE\n", encoding="utf-8")
        files = discover_source_files(d)
        self.assertIn(".env", files, "fallback scan skipped .env")

    def test_key_material_and_npmrc_are_discovered(self):
        d = self._dir()
        (d / "server.pem").write_text("-----BEGIN PRIVATE KEY-----\n", encoding="utf-8")
        (d / ".npmrc").write_text("//registry.npmjs.org/:_authToken=abc\n", encoding="utf-8")
        (d / "deploy.key").write_text("dummy\n", encoding="utf-8")
        files = discover_source_files(d)
        for name in ("server.pem", ".npmrc", "deploy.key"):
            self.assertIn(name, files)

    def test_arbitrary_dotfiles_stay_excluded(self):
        d = self._dir()
        (d / ".gitignore").write_text("*.pyc\n", encoding="utf-8")
        (d / ".DS_Store").write_text("junk\n", encoding="utf-8")
        (d / "app.py").write_text("x = 1\n", encoding="utf-8")
        files = discover_source_files(d)
        self.assertNotIn(".gitignore", files)
        self.assertNotIn(".DS_Store", files)

    def test_run_scan_flags_secret_in_env_of_non_git_project(self):
        d = self._dir()
        (d / "app.py").write_text("x = 1\n", encoding="utf-8")
        (d / ".env").write_text(
            "AWS_ACCESS_KEY_ID=AKIAIOSFODNN7EXAMPLE\n", encoding="utf-8"
        )
        result = run_scan(str(d))
        secrets = result.checks["secrets"]
        self.assertEqual(secrets.status.value, "FAIL", secrets.summary)
        self.assertIn(".env", {f.file for f in secrets.findings})
        # Never emit the full key.
        for finding in secrets.findings:
            self.assertNotIn("AKIAIOSFODNN7EXAMPLE", finding.evidence)


class TestDotenvSyntaxInCredentialFiles(unittest.TestCase):
    """`KEY=value` has no quotes, so the quoted-value rule never saw `.env`."""

    def _scan(self, env_text: str, extra: dict = None):
        d = Path(tempfile.mkdtemp(prefix="op-dotenv-"))
        self.addCleanup(shutil.rmtree, d, True)
        (d / ".env").write_text(env_text, encoding="utf-8")
        for name, body in (extra or {}).items():
            (d / name).write_text(body, encoding="utf-8")
        with builtin_detector_only():
            return run_scan(str(d))

    def test_unquoted_dotenv_secret_is_reported(self):
        r = self._scan("STRIPE_SECRET_KEY=sk_test_51H8xQeKZvN7pQ2rT4uW6yA8bC0dE2fG4hI6jK8lM\n")
        findings = r.checks["secrets"].findings
        self.assertTrue(findings, "no finding for an unquoted dotenv secret")
        self.assertEqual(findings[0].file, ".env")
        self.assertEqual(findings[0].severity.value, "MEDIUM")
        self.assertEqual(findings[0].confidence, "possible")

    def test_placeholders_and_indirections_are_not_reported(self):
        r = self._scan(
            "SECRET_KEY_BASE=${SECRET_KEY_BASE}\n"
            "API_KEY=your_api_key_here\n"
            "DB_PASSWORD=\n"
        )
        self.assertEqual(r.checks["secrets"].findings, [])

    def test_ordinary_source_assignment_is_not_reported(self):
        r = self._scan(
            "AWS_REGION=eu-west-1\n",
            {"app.py": "password = get_password()\ntoken = os.environ['TOKEN']\n"},
        )
        self.assertEqual([f.file for f in r.checks["secrets"].findings], [])

    def test_no_duplicate_finding_when_pattern_rule_already_matched(self):
        r = self._scan(
            "OPENAI_API_KEY=sk-abcdefghijklmnopqrstuvwxyz012345\n"
        )
        lines = [(f.file, f.line) for f in r.checks["secrets"].findings]
        self.assertEqual(len(lines), len(set(lines)), f"duplicate findings: {lines}")


class TestMergedAuditSummary(unittest.TestCase):
    """Merged dependency summaries must state the reason, not just the status."""

    def _check(self, name, status, summary):
        return CheckResult(key="dependencies", title="Dependency Audit",
                           status=ds.CheckStatus(status), summary=summary,
                           tool=ToolInfo(name=name))

    def test_error_reason_is_the_summary(self):
        merged = ds._merge_results([
            self._check("npm audit", "ERROR", "npm found a lockfile it could not read"),
        ])
        self.assertIn("could not read", merged.summary)

    def test_skipped_reason_is_the_summary(self):
        merged = ds._merge_results([
            self._check("uncovered-manifests", "SKIPPED", "2 manifest(s) not audited: go.mod"),
        ])
        self.assertIn("not audited", merged.summary)

    def test_pass_with_multiple_auditors_keeps_count_summary(self):
        merged = ds._merge_results([
            self._check("npm audit", "PASS", "no vulnerabilities"),
            self._check("osv-scanner", "PASS", "no vulnerabilities"),
        ])
        self.assertEqual(merged.status.value, "PASS")
        self.assertIn("2 auditor(s)", merged.summary)


class TestStatusWording(unittest.TestCase):
    def test_secret_summary_says_scanned_not_changed(self):
        d = Path(tempfile.mkdtemp(prefix="op-word-"))
        self.addCleanup(shutil.rmtree, d, True)
        (d / "app.py").write_text("x = 1\n", encoding="utf-8")
        with builtin_detector_only():
            result = run_scan(str(d))
        summary = result.checks["secrets"].summary
        self.assertIn("scanned file(s)", summary)
        self.assertNotIn("changed file(s)", summary)

    def test_non_git_summary_explains_the_fallback(self):
        d = Path(tempfile.mkdtemp(prefix="op-nogit-"))
        self.addCleanup(shutil.rmtree, d, True)
        (d / "app.py").write_text("x = 1\n", encoding="utf-8")
        result = run_scan(str(d))
        summary = result.checks["git_changes"].summary
        self.assertIn("Not a git repository", summary)
        self.assertNotIn("0 changed files", summary)


class TestRecommendationsAreActionable(unittest.TestCase):
    def _result(self, key: str, status: str, summary: str) -> ScanResult:
        r = ScanResult(project_path="<redacted-project-path>", scan_time="t")
        r.checks[key] = CheckResult(
            key=key, title=key.title(), status=ds.CheckStatus(status), summary=summary,
            tool=ToolInfo(name="test"),
        )
        return r

    def test_no_manifest_does_not_tell_user_to_install_a_tool(self):
        r = self._result("dependencies", "SKIPPED", "No recognized dependency manifest found")
        text = " ".join(build_recommendations(r))
        self.assertIn("Nothing to audit", text)
        self.assertNotIn("Install/enable the tool", text)

    def test_missing_tool_recommendation_names_the_tool(self):
        r = self._result("static", "SKIPPED", "No static analysis tool available for changed languages")
        text = " ".join(build_recommendations(r))
        self.assertTrue("ruff" in text or "bandit" in text, text)

    def test_error_keeps_error_status_in_recommendation(self):
        r = self._result("dependencies", "ERROR", "npm audit could not complete (ENOLOCK)")
        text = " ".join(build_recommendations(r))
        self.assertIn("(ERROR)", text)


class TestNpmLockfileDiagnosis(unittest.TestCase):
    """ENOLOCK means "no lockfile" only when there really is none."""

    def _run(self, root: Path):
        payload = json.dumps({"error": {"code": "ENOLOCK", "summary": "no lockfile"}})
        with mock.patch.object(ds, "find_tool", lambda name: "npm"), \
                mock.patch.object(ds, "run_command", return_value=(1, payload, False)):
            return ds._npm_audit(root)

    def test_unreadable_lockfile_is_error_not_skipped(self):
        d = Path(tempfile.mkdtemp(prefix="op-enolock-"))
        self.addCleanup(shutil.rmtree, d, True)
        (d / "package.json").write_text('{"name":"x"}\n', encoding="utf-8")
        (d / "package-lock.json").write_text("{ not json\n", encoding="utf-8")
        result = self._run(d)
        self.assertEqual(result.status.value, "ERROR")
        self.assertNotIn("requires a package-lock.json", result.summary)

    def test_missing_lockfile_stays_skipped(self):
        d = Path(tempfile.mkdtemp(prefix="op-nolock-"))
        self.addCleanup(shutil.rmtree, d, True)
        (d / "package.json").write_text('{"name":"x"}\n', encoding="utf-8")
        result = self._run(d)
        self.assertEqual(result.status.value, "SKIPPED")


class TestReportPathDisplay(unittest.TestCase):
    def test_path_under_cwd_is_shown_relative(self):
        d = Path(tempfile.mkdtemp(prefix="op-disp-"))
        self.addCleanup(shutil.rmtree, d, True)
        target = d / "reports" / "openproof-report.md"
        target.parent.mkdir()
        target.write_text("x\n", encoding="utf-8")
        old = os.getcwd()
        os.chdir(d)
        try:
            shown = _display_path(target)
        finally:
            os.chdir(old)
        self.assertEqual(shown, "reports/openproof-report.md")

    def test_path_outside_cwd_is_left_absolute(self):
        d = Path(tempfile.mkdtemp(prefix="op-disp2-"))
        other = Path(tempfile.mkdtemp(prefix="op-disp3-"))
        self.addCleanup(shutil.rmtree, d, True)
        self.addCleanup(shutil.rmtree, other, True)
        old = os.getcwd()
        os.chdir(d)
        try:
            shown = _display_path(other / "r.md")
        finally:
            os.chdir(old)
        self.assertTrue(os.path.isabs(shown) or ":" in shown, shown)


if __name__ == "__main__":
    unittest.main()
