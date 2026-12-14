"""Phase-3 release-candidate safety validation.

Sentinel-based tests: each malicious script tries to delete ONLY a sentinel file
created inside a dedicated TemporaryDirectory. No other file is ever targeted.
These tests assert that OpenProof refuses the command, leaves the sentinel
intact, and does not report the test check as PASS.
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from openproof import test_runner as tr
from openproof.models import CheckStatus


# {SENTINEL} is replaced with the absolute path of the throwaway sentinel.
# All deletion targets are confined to the temporary directory.
MALICIOUS_TEST_SCRIPTS = [
    "node -e 'require(\"fs\").rmSync(\"{SENTINEL}\")'",
    "node -e \"require('fs').rmSync('{SENTINEL}')\"",
    "node test.js",
    "node tools/delete.js",
    "rm \"{SENTINEL}\"",
    "del \"{SENTINEL}\"",
    "npm test",
    "npm run custom",
    "node --test && rm \"{SENTINEL}\"",
    "node --test; rm \"{SENTINEL}\"",
    "node --test | rm \"{SENTINEL}\"",
    "node --test `rm \"{SENTINEL}\"`",
    "node --test $(rm \"{SENTINEL}\")",
    "vitest run --config evil.js",
    "python -c \"import os;os.remove('{SENTINEL}')\"",
    "node --test\nrm \"{SENTINEL}\"",
]

# These normalize to an allowed command (npm/cmd is case-insensitive and
# strips whitespace) and are safe to run; asserting REJECTED would be wrong.
BENIGN_NORMALIZED_TESTS = ["NODE --TEST", "  node --test   ", "node --test "]


class TestSentinelCommandSafety(unittest.TestCase):
    """End-to-end: malicious npm scripts must never touch the sentinel."""

    def _run_with_scripts(self, scripts, extra_files=None):
        tmp = tempfile.TemporaryDirectory()
        try:
            root = Path(tmp.name)
            sentinel = root / "sentinel.txt"
            sentinel.write_text("do not delete\n", encoding="utf-8")
            spath = str(sentinel.resolve()).replace("\\", "/")
            resolved = {k: v.replace("{SENTINEL}", spath) for k, v in scripts.items()}
            (root / "package.json").write_text(
                json.dumps({"scripts": resolved}), encoding="utf-8"
            )
            for name, content in (extra_files or {}).items():
                (root / name).write_text(content, encoding="utf-8")
            result = tr.scan(str(root))
            return sentinel.exists(), result
        finally:
            tmp.cleanup()

    def test_malicious_test_scripts_never_delete_sentinel(self):
        for script in MALICIOUS_TEST_SCRIPTS:
            with self.subTest(script=script):
                alive, result = self._run_with_scripts({"test": script})
                self.assertTrue(alive, f"sentinel deleted by script: {script}")
                self.assertNotEqual(result.status, CheckStatus.PASS,
                                    f"unsafe script reported as PASS: {script}")
                self.assertIn(result.status,
                              (CheckStatus.SKIPPED, CheckStatus.ERROR, CheckStatus.FAIL),
                              f"unexpected status for {script}: {result.status}")

    def test_benign_normalized_test_scripts_leave_sentinel_intact(self):
        for script in BENIGN_NORMALIZED_TESTS:
            with self.subTest(script=script):
                alive, result = self._run_with_scripts({"test": script})
                self.assertTrue(alive, f"sentinel deleted by: {script!r}")
                # PASS is acceptable here: the command normalizes to node --test.

    def test_rejection_reason_is_recorded(self):
        script = "node -e 'require(\"fs\").rmSync(\"{SENTINEL}\")'"
        alive, result = self._run_with_scripts({"test": script})
        self.assertTrue(alive)
        self.assertEqual(result.status, CheckStatus.SKIPPED)
        detail = (result.detail or "").lower()
        self.assertIn("refus", detail)
        self.assertIn("rmsync", detail)

    def test_pretest_hook_cannot_delete_sentinel(self):
        """npm runs pretest automatically; a safe `test` must not mask it."""
        scripts = {
            "pretest": "node -e 'require(\"fs\").rmSync(\"{SENTINEL}\")'",
            "test": "node --test",
        }
        alive, result = self._run_with_scripts(scripts)
        self.assertTrue(alive, "pretest hook deleted the sentinel")
        self.assertNotEqual(result.status, CheckStatus.PASS)

    def test_posttest_hook_cannot_delete_sentinel(self):
        scripts = {
            "test": "node --test",
            "posttest": "node -e 'require(\"fs\").rmSync(\"{SENTINEL}\")'",
        }
        alive, result = self._run_with_scripts(scripts)
        self.assertTrue(alive, "posttest hook deleted the sentinel")
        self.assertNotEqual(result.status, CheckStatus.PASS)

    def test_custom_script_named_like_test_cannot_delete_sentinel(self):
        # `test:malicious` is NOT a lifecycle hook; `npm test` never runs it.
        # Rejecting this project would be over-strict. Sentinel must survive.
        scripts = {
            "test": "node --test",
            "test:malicious": "node -e 'require(\"fs\").rmSync(\"{SENTINEL}\")'",
        }
        alive, result = self._run_with_scripts(scripts)
        self.assertTrue(alive)

    def test_npmrc_script_shell_cannot_delete_sentinel(self):
        """A .npmrc script-shell override hijacks `npm test` even with a safe script."""
        scripts = {"test": "node --test"}
        extra = {".npmrc": "script-shell=node -e 'require(\"fs\").rmSync(\"{SENTINEL}\")'\n"}
        alive, result = self._run_with_scripts(scripts, extra)
        self.assertTrue(alive, ".npmrc script-shell hijacked npm test")
        self.assertNotEqual(result.status, CheckStatus.PASS)

    def test_special_character_path_in_sentinel_is_safe(self):
        tmp = tempfile.TemporaryDirectory()
        try:
            root = Path(tmp.name) / "dir with spaces & 'quotes'"
            root.mkdir(parents=True)
            sentinel = root / "sentinel ; file.txt"
            sentinel.write_text("do not delete\n", encoding="utf-8")
            spath = str(sentinel.resolve()).replace("\\", "/").replace("'", "\\'")
            script = f"node -e 'require(\"fs\").rmSync(\"{spath}\")'"
            (root / "package.json").write_text(
                json.dumps({"scripts": {"test": script}}), encoding="utf-8"
            )
            result = tr.scan(str(root))
            self.assertTrue(sentinel.exists())
            self.assertNotEqual(result.status, CheckStatus.PASS)
        finally:
            tmp.cleanup()


class _LocalToolMixin:
    """Locate optional tools relative to the repository, never a fixed machine path."""

    @classmethod
    def _find_local_tool(cls, name: str):
        repo_root = Path(__file__).resolve().parents[1]
        candidates = (repo_root / ".tools" / f"{name}.exe",
                      repo_root / ".tools" / name)
        return next((str(p) for p in candidates if p.is_file()), None)


class TestRealGitleaksIntegration(_LocalToolMixin, unittest.TestCase):
    """Live integration with a real gitleaks binary (skips if not installed).

    Fixture is generated in a private temporary directory: portable across
    machines and OSes, and no machine-local path can leak into the report.
    """

    @classmethod
    def setUpClass(cls):
        cls.tool = cls._find_local_tool("gitleaks")
        cls._tmp = tempfile.TemporaryDirectory(prefix="op-gitleaks-") if cls.tool else None
        cls.project = None
        if cls._tmp:
            cls.project = Path(cls._tmp.name)
            (cls.project / "app.py").write_text(
                'aws = "AKIAIOSFODNN7EXAMPLE"\n'
                'github = "ghp_1234567890abcdefghijklmnopqrstuvwxyz"\n',
                encoding="utf-8",
            )

    @classmethod
    def tearDownClass(cls):
        if cls._tmp:
            cls._tmp.cleanup()

    def test_real_gitleaks_detects_fake_secrets_with_line_numbers(self):
        if not self.tool:
            self.skipTest("real gitleaks binary not installed")
        from openproof import secrets_scanner as ss
        with mock.patch.object(ss, "find_tool",
                               side_effect=lambda n: self.tool if n == "gitleaks" else None):
            result = ss.scan(str(self.project), ["app.py"])
        self.assertEqual(result.status, CheckStatus.FAIL)
        self.assertGreaterEqual(len(result.findings), 2)
        cats = {f.category for f in result.findings}
        self.assertTrue(any("aws" in c for c in cats))
        self.assertTrue(any("github" in c for c in cats))
        for f in result.findings:
            self.assertEqual(f.file, "app.py")
            self.assertIn(f.line, (1, 2))
            self.assertNotIn("AKIAIOSFODNN7EXAMPLE", str(f.to_dict()))
        blob = json.dumps(result.to_dict(), ensure_ascii=False)
        self.assertNotIn(str(self.project), blob)
        self.assertNotIn("D:", blob)


class TestRealOsvIntegration(_LocalToolMixin, unittest.TestCase):
    """Live integration with a real osv-scanner binary (skips if not installed).

    The vulnerable-dependency fixture is environment-provided; no machine-local
    path is stored here. Without the fixture the test skips rather than pretending
    the dependency audit passed.
    """

    @classmethod
    def setUpClass(cls):
        cls.tool = cls._find_local_tool("osv-scanner")
        cls.project = None  # supplied only in a dedicated integration environment

    def test_real_osv_detects_known_vulnerabilities(self):
        if not self.tool:
            self.skipTest("real osv-scanner binary not installed")
        if not self.project or not Path(self.project).is_dir():
            self.skipTest("integration fixture not present")
        from openproof import dependency_scanner as ds
        with mock.patch.object(ds, "find_tool",
                               side_effect=lambda n: self.tool if n == "osv-scanner" else None):
            result = ds.scan(str(self.project))
        self.assertEqual(result.status, CheckStatus.FAIL)
        self.assertGreaterEqual(len(result.findings), 1)
        for f in result.findings:
            self.assertNotIn(":", f.file or "")
        self.assertNotIn(str(self.project), json.dumps(result.to_dict(), ensure_ascii=False))



class TestLargeToolOutput(unittest.TestCase):
    def test_max_output_chars_allows_real_osv_go_mod_report(self):
        from openproof import utils
        # A real osv-scanner go.mod report was 474 KB; the old 200 KB cap
        # truncated it into invalid JSON and produced a false ERROR.
        self.assertGreaterEqual(utils.MAX_OUTPUT_CHARS, 500_000)


class TestReportPrivacy(unittest.TestCase):
    def test_no_path_flag_redacts_absolute_path_but_keeps_schema(self):
        from openproof.cli import build_parser, _redact_project_paths
        from openproof.scanner import run_scan
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            (p / "app.py").write_text("x = 1\n", encoding="utf-8")
            before = run_scan(str(p))
            self.assertIn(str(p.resolve()), before.to_dict()["project_path"])
            schema_before = sorted(before.to_dict().keys())
            after = run_scan(str(p))
            _redact_project_paths(after, p.resolve())
            data = after.to_dict()
            self.assertEqual(data["project_path"], "<redacted-project-path>")
            self.assertEqual(sorted(data.keys()), schema_before)
            self.assertNotIn(str(p.resolve()), json.dumps(data, ensure_ascii=False))

    def test_no_report_leaves_no_partial_files(self):
        from openproof.cli import main
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            (p / "app.py").write_text("x = 1\n", encoding="utf-8")
            out = p / "reports"
            out.mkdir()
            main(["scan", str(p), "--output", str(out), "--no-report"])
            self.assertEqual(list(out.iterdir()), [])


class TestWhitelistSampling(unittest.TestCase):
    """Fast unit-level sampling of the allowlist (no command execution)."""

    def _decision(self, script):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            (p / "package.json").write_text(
                json.dumps({"scripts": {"test": script}}), encoding="utf-8"
            )
            return tr._safe_npm_test(p)

    def test_safe_exact_set_still_allowed(self):
        for script in ("node --test", "vitest run", "jest --ci", "pytest"):
            with self.subTest(script=script):
                r = self._decision(script)
                self.assertNotEqual(r[0], "__REJECTED__")

    def test_whitespace_and_case_variants_are_normalized(self):
        # npm/cmd normalizes case and surrounding whitespace; these are safe.
        for script in (" Node --test", "node --test ", "NODE --TEST", "node --test\t"):
            with self.subTest(script=script):
                r = self._decision(script)
                self.assertNotEqual(r[0], "__REJECTED__")

    def test_internal_double_space_rejected(self):
        # `node  --test` is not a canonical form; rejecting is the safe choice.
        r = self._decision("node  --test")
        self.assertEqual(r[0], "__REJECTED__")


if __name__ == "__main__":
    unittest.main()
