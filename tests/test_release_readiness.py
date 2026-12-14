"""Release-readiness tests: license, path privacy, packaging and audit fixes.

Every test here executes real code -- no hardcoded PASS. Tests that need an
external binary (git) are skipped explicitly when it is absent, and a skipped
test is reported as skipped, never as a pass.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from openproof.models import (
    CheckResult, CheckStatus, Finding, GitChanges, RiskAssessment, RiskDimension,
    RiskLevel, ScanResult, Severity, ToolInfo,
)
from openproof.privacy import (
    PROJECT_ROOT_PLACEHOLDER, redact_result, sanitize_text,
)
from openproof.report_generator import write_reports

ROOT = Path(__file__).resolve().parents[1]


# --------------------------------------------------------------------------
# 1. License
# --------------------------------------------------------------------------

class TestLicense(unittest.TestCase):
    def test_license_file_is_the_complete_apache_2_0_text(self):
        license_path = ROOT / "LICENSE"
        self.assertTrue(license_path.is_file(), "LICENSE file is missing")
        text = license_path.read_text(encoding="utf-8").replace("\r\n", "\n")
        self.assertIn("Apache License", text)
        self.assertIn("Version 2.0, January 2004", text)
        self.assertIn("TERMS AND CONDITIONS FOR USE, REPRODUCTION, AND DISTRIBUTION", text)
        self.assertIn("END OF TERMS AND CONDITIONS", text)
        # All nine numbered clauses must be present, not an abridged summary.
        for clause in range(1, 10):
            self.assertRegex(text, rf"(?m)^\s+{clause}\. ")
        self.assertGreaterEqual(text.count("\n"), 190)
        # Fingerprint of the canonical https://www.apache.org/licenses/LICENSE-2.0.txt
        # (LF line endings). Guards against accidental truncation or edits.
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        self.assertEqual(
            digest,
            "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30",
            "LICENSE is not byte-identical to the official Apache-2.0 text",
        )

    def test_pyproject_declares_apache_2_0_and_ships_the_license(self):
        text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn('license = "Apache-2.0"', text)
        self.assertIn('license-files = ["LICENSE"]', text)
        self.assertNotIn("not yet chosen", text)
        # PEP 639: a license expression replaces the legacy License:: classifier,
        # and setuptools refuses to build if both are present.
        self.assertNotIn("License :: OSI Approved", text)

    def test_readme_license_section_matches_the_actual_license(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("Apache License 2.0", readme)
        self.assertIn("LICENSE", readme)
        self.assertNotIn("No license has been chosen yet", readme)

    def test_no_third_party_code_or_conflicting_license_headers(self):
        # The package is stdlib-only: no vendored code, no foreign copyright
        # headers, no other license text that would conflict with Apache-2.0.
        for path in sorted((ROOT / "openproof").glob("*.py")):
            text = path.read_text(encoding="utf-8")
            self.assertNotIn("Copyright (c)", text, path.name)
            self.assertNotIn("GNU General Public License", text, path.name)
            self.assertNotIn("MIT License", text, path.name)
        self.assertFalse((ROOT / "openproof" / "_vendor").exists())
        self.assertFalse((ROOT / "openproof" / "vendor").exists())


# --------------------------------------------------------------------------
# 2. Path privacy
# --------------------------------------------------------------------------

def _dirty_result(root: Path) -> ScanResult:
    """A ScanResult with an absolute path in every field that can leak one."""
    home = str(Path.home())
    finding = Finding(
        tool="ruff", category="static-analysis", severity=Severity.HIGH,
        message=f"issue at {root / 'src' / 'app.py'}",
        file=str(root / "src" / "app.py"), line=7,
        evidence=f"value from {home}/secret.txt",
    )
    check = CheckResult(
        key="static", title="Static Analysis", status=CheckStatus.FAIL,
        tool=ToolInfo(name="ruff", version="0.4.0", available=True,
                      command=str(root / ".tools" / "ruff.exe"),
                      note=f"ran in {root}"),
        summary=f"1 issue in {root}",
        detail=f"C:\\tools\\python.exe failed on {root / 'app.py'}",
        findings=[finding],
        metrics={"cwd": str(root), "nested": [{"path": str(root / "x.py")}]},
    )
    return ScanResult(
        project_path=str(root),
        scan_time="2026-01-01T00:00:00+00:00",
        git=GitChanges(is_repo=True, repo_root=str(root), note=f"root={root}",
                       files=[]),
        checks={"static": check},
        risk=RiskAssessment(
            overall=RiskLevel.HIGH,
            dimensions=[RiskDimension(key="quality", label="Code Quality",
                                      level=RiskLevel.HIGH,
                                      reason=f"finding in {root}")],
            rationale=f"scanned {root}", coverage_percent=25.0,
            executed=1, total=4, skipped_keys=["secrets"],
        ),
        recommendations=[f"fix {root / 'src' / 'app.py'}"],
    )


class TestPathPrivacy(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="op-privacy-")).resolve()
        (self.root / "src").mkdir()
        (self.root / "src" / "app.py").write_text("x = 1\n", encoding="utf-8")

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def test_default_redaction_removes_paths_from_every_field(self):
        result = _dirty_result(self.root)
        schema_before = sorted(result.to_dict().keys())
        redact_result(result)
        data = result.to_dict()
        blob = json.dumps(data, ensure_ascii=False)

        self.assertEqual(sorted(data.keys()), schema_before)  # schema unchanged
        self.assertEqual(data["project_path"], PROJECT_ROOT_PLACEHOLDER)
        self.assertNotIn(str(self.root), blob)
        self.assertNotIn(str(Path.home()), blob)
        self.assertNotIn("C:\\\\tools", blob)
        self.assertNotIn("C:/tools", blob)
        # Relative information that is safe to keep must survive.
        self.assertIn("src/app.py", blob.replace("\\\\", "/"))
        self.assertIn("app.py", blob)

    def test_redaction_is_idempotent(self):
        result = _dirty_result(self.root)
        redact_result(result)
        first = json.dumps(result.to_dict(), ensure_ascii=False)
        redact_result(result)
        second = json.dumps(result.to_dict(), ensure_ascii=False)
        self.assertEqual(first, second)

    def test_include_path_keeps_absolute_paths(self):
        result = _dirty_result(self.root)
        redact_result(result, include_path=True)
        self.assertEqual(result.project_path, str(self.root))
        blob = json.dumps(result.to_dict(), ensure_ascii=False)
        self.assertIn(str(self.root).replace("\\", "\\\\"), blob)

    def test_home_and_username_are_redacted_in_free_text(self):
        text = f"config at {Path.home()}\\app\\config.json and C:\\Users\\someone\\x"
        cleaned = sanitize_text(text)
        self.assertNotIn(str(Path.home()), cleaned)
        self.assertNotIn("C:\\Users", cleaned)
        self.assertIn("<redacted", cleaned)

    def test_relative_paths_are_not_touched(self):
        for text in ("src/app.py", "a/b/c.go", "and/or", "I/O error", "http://x/y"):
            with self.subTest(text=text):
                self.assertEqual(sanitize_text(text), text)

    def test_write_reports_redacts_by_default(self):
        result = _dirty_result(self.root)
        with tempfile.TemporaryDirectory() as out:
            md_path, json_path = write_reports(result, out)
            md = Path(md_path).read_text(encoding="utf-8")
            raw = Path(json_path).read_text(encoding="utf-8")
            data = json.loads(raw)
            for blob in (md, raw):
                self.assertNotIn(str(self.root), blob)
                self.assertNotIn(str(Path.home()), blob)
            self.assertEqual(data["project_path"], PROJECT_ROOT_PLACEHOLDER)
            self.assertEqual(data["schema_version"], "1.0")
            self.assertIn("checks", data)

    def test_write_reports_include_path_keeps_paths(self):
        result = _dirty_result(self.root)
        with tempfile.TemporaryDirectory() as out:
            md_path, json_path = write_reports(result, out, include_path=True)
            raw = Path(json_path).read_text(encoding="utf-8")
            md = Path(md_path).read_text(encoding="utf-8")
            self.assertIn(str(self.root).replace("\\", "\\\\"), raw)
            self.assertIn(str(self.root), md)

    def test_cli_default_report_contains_no_absolute_path(self):
        from openproof.cli import main
        out = self.root / "reports"
        self.assertEqual(main(["scan", str(self.root), "--output", str(out)]), 0)
        raw = (out / "openproof-report.json").read_text(encoding="utf-8")
        md = (out / "openproof-report.md").read_text(encoding="utf-8")
        for blob in (raw, md):
            self.assertNotIn(str(self.root), blob)
            self.assertNotIn(str(Path.home()), blob)
        self.assertIn(PROJECT_ROOT_PLACEHOLDER, raw)

    def test_cli_include_path_emits_absolute_path(self):
        from openproof.cli import main
        out = self.root / "reports2"
        self.assertEqual(
            main(["scan", str(self.root), "--output", str(out), "--include-path"]), 0
        )
        raw = (out / "openproof-report.json").read_text(encoding="utf-8")
        self.assertIn(str(self.root).replace("\\", "\\\\"), raw)

    def test_deprecated_no_path_flag_is_still_accepted(self):
        from openproof.cli import main
        out = self.root / "reports3"
        self.assertEqual(main(["scan", str(self.root), "--output", str(out), "--no-path"]), 0)
        raw = (out / "openproof-report.json").read_text(encoding="utf-8")
        self.assertNotIn(str(self.root), raw)
        self.assertIn(PROJECT_ROOT_PLACEHOLDER, raw)


# --------------------------------------------------------------------------
# 3. Regressions for defects found in this review
# --------------------------------------------------------------------------

@unittest.skipUnless(shutil.which("git"), "git not installed")
class TestHiddenFileRegression(unittest.TestCase):
    def test_dot_env_is_analyzed_and_scanned(self):
        from openproof.git_analyzer import analyze
        from openproof.secrets_scanner import scan

        with tempfile.TemporaryDirectory() as d:
            repo = Path(d)
            def git(*args):
                return subprocess.run(["git", "-C", str(repo)] + list(args),
                                      capture_output=True, text=True)
            git("init")
            git("config", "user.email", "t@example.com")
            git("config", "user.name", "t")
            (repo / "README.md").write_text("hi\n", encoding="utf-8")
            git("add", ".")
            git("commit", "-m", "init")
            # Fake key shaped like a real one; never a working credential.
            (repo / ".env").write_text(
                "AWS_ACCESS_KEY_ID=AKIAABCDEFGHIJKLMNOP\n", encoding="utf-8")

            changes, _ = analyze(repo)
            paths = [f.path for f in changes.files]
            self.assertIn(".env", paths, f"hidden file mangled: {paths}")

            result = scan(str(repo), [f.path for f in changes.files])
            self.assertEqual(result.status, CheckStatus.FAIL, result.summary)
            self.assertTrue(any(f.file == ".env" for f in result.findings))


class TestBaseDiffFailureRegression(unittest.TestCase):
    def test_failed_base_diff_is_reported_not_silently_clean(self):
        from openproof import git_analyzer

        def fake_git(repo, args):
            if "--is-inside-work-tree" in args:
                return 0, b"true", ""
            if "--abbrev-ref" in args:
                return 0, b"main\n", ""
            if "--verify" in args:
                return 0, b"deadbeef\n", ""
            if args and args[0] == "status":
                return 0, b"", ""
            if args and args[0] == "diff":
                return 128, b"", "fatal: bad revision"
            return 0, b"", ""

        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(git_analyzer, "_git", side_effect=fake_git):
            result, _ = git_analyzer.analyze(Path(d), base="main")
        self.assertIn("diff vs base 'main' failed", result.note)


class TestUncoveredManifestRegression(unittest.TestCase):
    def _pass(self):
        return CheckResult(
            key="dependencies", title="Dependency Audit", status=CheckStatus.PASS,
            tool=ToolInfo(name="npm audit", available=True), summary="clean",
        )

    def test_osv_runs_for_a_family_npm_cannot_cover(self):
        from openproof import dependency_scanner as ds
        osv_result = CheckResult(
            key="dependencies", title="Dependency Audit", status=CheckStatus.FAIL,
            tool=ToolInfo(name="osv-scanner", available=True),
            summary="1 OSV vulnerability",
            findings=[Finding(tool="osv-scanner", category="vulnerable-dependency",
                              severity=Severity.HIGH, message="GO-2024-0001: x@1.0",
                              file="go.mod")],
        )
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(ds, "detect_manifests",
                                  return_value=["package.json", "go.mod"]), \
                mock.patch.object(ds, "_npm_audit", return_value=self._pass()), \
                mock.patch.object(ds, "_pip_audit", return_value=None), \
                mock.patch.object(ds, "_osv_scan", return_value=osv_result) as osv:
            result = ds.scan(d)
        self.assertTrue(osv.called, "osv-scanner was not used for go.mod")
        self.assertEqual(result.status, CheckStatus.FAIL)
        self.assertTrue(result.findings)

    def test_unaudited_manifest_is_reported_when_no_auditor_covers_it(self):
        from openproof import dependency_scanner as ds
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(ds, "detect_manifests",
                                  return_value=["package.json", "go.mod"]), \
                mock.patch.object(ds, "_npm_audit", return_value=self._pass()), \
                mock.patch.object(ds, "_pip_audit", return_value=None), \
                mock.patch.object(ds, "_osv_scan", return_value=None):
            result = ds.scan(d)
        self.assertEqual(result.status, CheckStatus.SKIPPED)
        self.assertIn("go.mod", result.detail)
        self.assertIn("go.mod", result.summary)


class TestDependencyStatusAccuracy(unittest.TestCase):
    def test_missing_npm_lockfile_is_skipped_not_error(self):
        from openproof import dependency_scanner as ds
        payload = json.dumps({"error": {"code": "ENOLOCK",
                                        "summary": "This command requires an existing lockfile."}})
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "package.json").write_text('{"name":"x"}', encoding="utf-8")
            with mock.patch.object(ds, "find_tool",
                                   side_effect=lambda n: "npm" if n == "npm" else None), \
                    mock.patch.object(ds, "run_command", return_value=(1, payload, False)):
                result = ds._npm_audit(Path(d))
        self.assertEqual(result.status, CheckStatus.SKIPPED)
        self.assertIn("package-lock.json", result.summary)


class TestTestRunnerDetection(unittest.TestCase):
    def test_flat_test_file_layout_is_detected(self):
        from openproof.test_runner import _has_python_tests
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            (p / "app.py").write_text("x = 1\n", encoding="utf-8")
            self.assertFalse(_has_python_tests(p))
            (p / "test_app.py").write_text("def test_x(): pass\n", encoding="utf-8")
            self.assertTrue(_has_python_tests(p))

    def test_npm_pretest_hook_is_rejected_and_never_runs(self):
        from openproof import test_runner as tr
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            marker = p / "HOOK_RAN.txt"
            (p / "package.json").write_text(json.dumps({
                "scripts": {
                    "pretest": "node -e \"require('fs').writeFileSync('HOOK_RAN.txt','x')\"",
                    "test": "node --test",
                }
            }), encoding="utf-8")
            result = tr.scan(str(p))
            self.assertEqual(result.status, CheckStatus.SKIPPED)
            self.assertIn("safety policy", result.summary)
            self.assertFalse(marker.exists(), "the pretest hook was executed")


class TestAuditRoundTwo(unittest.TestCase):
    """Defects found while attacking the release candidate."""

    def test_output_path_that_is_a_file_fails_cleanly(self):
        from openproof.cli import main
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            (p / "app.py").write_text("x = 1\n", encoding="utf-8")
            target = p / "not-a-dir"
            target.write_text("x", encoding="utf-8")
            rc = main(["scan", str(p), "--output", str(target)])
            self.assertEqual(rc, 2)

    def test_non_utf8_filename_does_not_abort_report_writing(self):
        result = ScanResult(project_path="D:\\proj", scan_time="t")
        result.checks["static"] = CheckResult(
            key="static", title="Static", status=CheckStatus.PASS,
            tool=ToolInfo(name="ruff"), summary="ok",
            detail="file: bad\udcff name",
        )
        with tempfile.TemporaryDirectory() as d:
            md, js = write_reports(result, d)
            self.assertTrue(Path(md).exists())
            data = json.loads(Path(js).read_text(encoding="utf-8"))
            self.assertEqual(data["schema_version"], "1.0")

    def test_base_ref_starting_with_dash_is_rejected(self):
        from openproof import git_analyzer
        calls = []

        def fake_git(repo, args):
            calls.append(args)
            if "--is-inside-work-tree" in args:
                return 0, b"true", ""
            if "--abbrev-ref" in args:
                return 0, b"main\n", ""
            if args and args[0] == "status":
                return 0, b"", ""
            return 0, b"", ""

        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(git_analyzer, "_git", side_effect=fake_git):
            result, _ = git_analyzer.analyze(Path(d), base="--output=/tmp/x")
        self.assertIsNone(result.base)
        self.assertIn("rejected", result.note)
        self.assertFalse(any("--verify" in a for a in calls))

    def test_markdown_finding_list_is_bounded_for_large_scans(self):
        result = ScanResult(project_path="p", scan_time="t")
        result.checks["static"] = CheckResult(
            key="static", title="Static Analysis", status=CheckStatus.FAIL,
            tool=ToolInfo(name="ruff"), summary="many",
            findings=[Finding(tool="ruff", category="x", severity=Severity.MEDIUM,
                              message=f"issue {i}", file=f"m{i}.py", line=1)
                      for i in range(500)],
        )
        with tempfile.TemporaryDirectory() as d:
            md, js = write_reports(result, d)
            md_text = Path(md).read_text(encoding="utf-8")
            self.assertIn("more finding(s) are in the JSON report only", md_text)
            self.assertLess(len(md_text.splitlines()), 400)
            data = json.loads(Path(js).read_text(encoding="utf-8"))
            self.assertEqual(len(data["checks"]["static"]["findings"]), 500)

    def test_pip_audit_uses_project_mode_for_pyproject(self):
        from openproof import dependency_scanner as ds
        captured = {}

        def fake_run(argv, cwd, timeout=0, env=None):
            captured["argv"] = argv
            return 0, json.dumps({"dependencies": []}), False

        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "pyproject.toml").write_text(
                "[project]\nname='x'\nversion='0.1'\n", encoding="utf-8")
            with mock.patch.object(ds, "find_tool",
                                   side_effect=lambda n: "pip-audit" if n == "pip-audit" else None), \
                    mock.patch.object(ds, "run_command", side_effect=fake_run):
                result = ds._pip_audit(Path(d))
        self.assertEqual(result.status, CheckStatus.PASS)
        self.assertIn(".", captured["argv"])
        self.assertNotIn("-r", captured["argv"])

    def test_empty_scope_is_skipped_even_with_gitleaks(self):
        from openproof import secrets_scanner as ss
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(ss, "find_tool",
                                  side_effect=lambda n: "gitleaks" if n == "gitleaks" else None):
            result = ss.scan(d, [])
        self.assertEqual(result.status, CheckStatus.SKIPPED)

    def test_gitleaks_internal_error_is_not_a_pass(self):
        from openproof import secrets_scanner as ss

        def fake_run(argv, cwd, timeout=0, env=None):
            report = Path(argv[argv.index("--report-path") + 1])
            report.write_text("[]", encoding="utf-8")
            return 1, 'ERR error="1 error(s) occurred: cannot read file"', False

        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(ss, "find_tool",
                                  side_effect=lambda n: "gitleaks" if n == "gitleaks" else None), \
                mock.patch.object(ss, "run_command", side_effect=fake_run):
            result = ss.scan(d, ["a.py"])
        self.assertEqual(result.status, CheckStatus.ERROR)
        self.assertIn("internal error", result.summary)

    def test_unicode_project_root_is_redacted(self):
        base = Path(tempfile.mkdtemp(prefix="op-unicode-"))
        root = base / "项目 目录"
        root.mkdir()
        try:
            (root / "app.py").write_text("x = 1\n", encoding="utf-8")
            result = _dirty_result(root)
            redact_result(result, root)
            blob = json.dumps(result.to_dict(), ensure_ascii=False)
            self.assertNotIn(str(root), blob)
            self.assertIn(PROJECT_ROOT_PLACEHOLDER, blob)
        finally:
            shutil.rmtree(base, ignore_errors=True)


class TestSecretRedactionInMessages(unittest.TestCase):
    """A linter that echoes the credential must not leak it into a report."""

    def test_bandit_hardcoded_password_message_is_redacted_at_source(self):
        from openproof.static_analyzer import _parse_lines
        findings = _parse_lines(
            "src/app.py:6: Possible hardcoded password: 'supersecretvalue123'",
            "bandit", Severity.MEDIUM,
        )
        self.assertEqual(len(findings), 1)
        self.assertNotIn("supersecretvalue123", findings[0].message)
        self.assertIn("<redacted>", findings[0].message)

    def test_github_token_in_a_finding_never_reaches_the_report(self):
        token = "ghp_" + "abcdefghijklmnopqrstuvwxyz0123456789"
        result = ScanResult(project_path="p", scan_time="t")
        result.checks["static"] = CheckResult(
            key="static", title="Static Analysis", status=CheckStatus.WARNING,
            tool=ToolInfo(name="bandit"), summary=f"token {token}",
            detail=f"raw output {token}",
            findings=[Finding(tool="bandit", category="x", severity=Severity.MEDIUM,
                              message=f"hardcoded {token}", evidence=token)],
        )
        result.recommendations = [f"rotate {token}"]
        with tempfile.TemporaryDirectory() as d:
            md, js = write_reports(result, d)
            for blob in (Path(md).read_text(encoding="utf-8"),
                         Path(js).read_text(encoding="utf-8")):
                self.assertNotIn(token, blob)

    def test_cli_json_stdout_has_no_echoed_secret(self):
        import io
        from contextlib import redirect_stdout
        from openproof.cli import main
        token = "ghp_" + "abcdefghijklmnopqrstuvwxyz0123456789"
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            (p / "app.py").write_text(f"TOKEN = '{token}'\n", encoding="utf-8")
            buf = io.StringIO()
            with redirect_stdout(buf), \
                    mock.patch("openproof.secrets_scanner.find_tool", return_value=None):
                # Force the built-in detector so the severity is CRITICAL
                # regardless of whether gitleaks happens to be on PATH.
                rc = main(["scan", str(p), "--format", "json", "--no-report"])
        # 0.1.0-rc1 originally returned 0 here. That was the bug fixed by the
        # exit-code contract: a CRITICAL finding (a GitHub token is CRITICAL)
        # now blocks by default, so the correct expectation is 1. The
        # secret-echo assertion below is unchanged.
        self.assertEqual(rc, 1)
        self.assertNotIn(token, buf.getvalue())


# --------------------------------------------------------------------------
# 4. Version / packaging consistency
# --------------------------------------------------------------------------

class TestVersionAndPackaging(unittest.TestCase):
    def test_version_is_consistent_everywhere(self):
        import openproof
        from openproof.models import ScanResult as SR
        pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn('version = "0.1.0rc1"', pyproject)
        self.assertEqual(openproof.__version__, "0.1.0rc1")
        self.assertEqual(SR().tool_version, openproof.__version__)

    def test_manifest_prunes_local_and_secret_bearing_directories(self):
        manifest = (ROOT / "MANIFEST.in").read_text(encoding="utf-8")
        for entry in ("prune .deps", "prune .tools", "prune .tmp-integration",
                      "prune audit-real-scan", "prune reports", "prune fixtures",
                      "prune tests"):
            self.assertIn(entry, manifest)

    def test_gitignore_covers_local_artifacts(self):
        ignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
        for entry in (".tools/", ".tmp-integration/", "audit-real-scan/",
                      "reports/", "__pycache__/", "dist/", "build/", "*.log"):
            self.assertIn(entry, ignore)

    def test_self_scan_baseline_is_not_shipped(self):
        # The baseline acknowledges THIS repository's own synthetic fixtures.
        # Shipping it would put an exception file in every user's installation.
        manifest = (ROOT / "MANIFEST.in").read_text(encoding="utf-8")
        self.assertIn("exclude .openproof-baseline.json", manifest)


if __name__ == "__main__":
    unittest.main()
