"""Independent verification of fallback scan scope (D-1).

These tests build synthetic trees with pathlib/tempfile. Assertions are against
an explicit expected file set -- NOT against OpenProof's own PASS verdict --
so they remain meaningful even if the detector changes.
"""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from openproof.scanner import (
    MAX_FALLBACK_FILES,
    discover_source_files,
    discover_source_files_detailed,
    run_scan,
)


class _Tree(unittest.TestCase):
    def make_root(self):
        d = tempfile.TemporaryDirectory(prefix="op-scope-")
        self.addCleanup(d.cleanup)
        return Path(d.name)

    def write(self, root, rel, text="x = 1\n"):
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        return p


class TestD1ScopeInclusion(_Tree):
    def test_source_and_tests_are_discovered(self):
        root = self.make_root()
        self.write(root, "openproof/app.py")
        self.write(root, "tests/test_app.py")
        files = discover_source_files(root)
        self.assertIn("openproof/app.py", files)
        self.assertIn("tests/test_app.py", files)

    def test_nested_and_hidden_source_dirs(self):
        root = self.make_root()
        self.write(root, "pkg/sub/mod.py")
        files = discover_source_files(root)
        self.assertIn("pkg/sub/mod.py", files)

    def test_credential_files_still_discovered(self):
        root = self.make_root()
        self.write(root, ".env", "AWS_ACCESS_KEY_ID=AKIAIOSFODNN7EXAMPLE\n")
        self.write(root, "certs/server.pem", "-----BEGIN PRIVATE KEY-----\n")
        files = discover_source_files(root)
        self.assertIn(".env", files)
        self.assertIn("certs/server.pem", files)


class TestD1ArtifactExclusion(_Tree):
    def test_builtin_artifact_dirs_excluded(self):
        root = self.make_root()
        for name in ("build", "dist", "__pycache__", "node_modules", ".venv"):
            self.write(root, f"{name}/generated.py")
        self.write(root, "src/app.py")
        files = discover_source_files(root)
        self.assertTrue(all(not f.startswith(name + "/") for f in files
                            for name in ("build", "dist", "__pycache__",
                                         "node_modules", ".venv")))
        self.assertIn("src/app.py", files)

    def test_gitignore_declared_dir_is_excluded(self):
        """The project's own .gitignore is the canonical non-source signal."""
        root = self.make_root()
        self.write(root, ".gitignore", "# audit outputs\nfinal-verification/\naudit-results/\n")
        self.write(root, "final-verification/fake_key_report.md", "AKIA...\n")
        self.write(root, "audit-results/data.json", "{}\n")
        self.write(root, "src/app.py")
        files = discover_source_files(root)
        self.assertNotIn("final-verification/fake_key_report.md", files)
        self.assertNotIn("audit-results/data.json", files)
        self.assertIn("src/app.py", files)

    def test_gitignore_globs_do_not_hide_source(self):
        """We intentionally ignore glob/negation rules rather than guess them."""
        root = self.make_root()
        self.write(root, ".gitignore", "*.py\n!src/keep.py\n")
        self.write(root, "src/keep.py")
        files = discover_source_files(root)
        # A glob rule must NOT cause real source to vanish.
        self.assertIn("src/keep.py", files)

    def test_own_reports_never_rescanned(self):
        root = self.make_root()
        self.write(root, "src/app.py")
        self.write(root, "openproof-report.json", "{}\n")
        files = discover_source_files(root)
        self.assertNotIn("openproof-report.json", files)


class TestD1Truncation(_Tree):
    def test_detailed_reports_truncation_explicitly(self):
        root = self.make_root()
        for i in range(12):
            self.write(root, f"src/m{i}.py")
        for i in range(5):
            self.write(root, f"docs/n{i}.md")
        r = discover_source_files_detailed(root, limit=5)
        self.assertTrue(r.truncated)
        self.assertEqual(r.limit, 5)
        self.assertEqual(r.total_candidates, 17)
        self.assertEqual(len(r.files), 5)

    def test_source_wins_over_docs_when_capped(self):
        """Priority ordering keeps source inside a small cap (D-1 core)."""
        root = self.make_root()
        for i in range(4):
            self.write(root, f"src/m{i}.py")
        for i in range(10):
            self.write(root, f"docs/n{i}.md")
        r = discover_source_files_detailed(root, limit=4)
        self.assertEqual(len(r.files), 4)
        self.assertTrue(all(f.startswith("src/") for f in r.files),
                        f"source crowded out by docs: {r.files}")

    def test_no_truncation_when_under_cap(self):
        root = self.make_root()
        self.write(root, "src/app.py")
        r = discover_source_files_detailed(root)
        self.assertFalse(r.truncated)
        self.assertGreaterEqual(r.total_candidates, 1)

    def test_empty_tree_reports_no_candidates(self):
        root = self.make_root()
        r = discover_source_files_detailed(root)
        self.assertEqual(r.files, [])
        self.assertEqual(r.total_candidates, 0)
        self.assertFalse(r.truncated)

    def test_empty_scan_never_yields_secret_pass(self):
        """A scope with no readable source must be SKIPPED, not PASS."""
        root = self.make_root()
        result = run_scan(str(root))
        self.assertNotEqual(result.checks["secrets"].status.value, "PASS")


class TestD1RunScanScopeReporting(_Tree):
    def test_scope_summary_recorded_in_report(self):
        root = self.make_root()
        self.write(root, "src/app.py")
        self.write(root, ".gitignore", "build/\n")
        result = run_scan(str(root))
        m = result.checks["git_changes"].metrics.get("scope_summary")
        self.assertIsNotNone(m, "scope_summary missing from report metrics")
        self.assertEqual(m["mode"], "fallback")
        self.assertEqual(m["selected"], 1)
        self.assertFalse(m["truncated"])

    def test_truncation_surfaces_in_report_metrics_and_summary(self):
        """A capped scan must be reported as INCOMPLETE end-to-end (D-1)."""
        from unittest import mock
        import openproof.scanner as scanner

        root = self.make_root()
        for i in range(6):
            self.write(root, f"src/m{i}.py")
        with mock.patch.object(scanner, "MAX_FALLBACK_FILES", 2):
            result = run_scan(str(root))
        m = result.checks["git_changes"].metrics.get("scope_summary")
        self.assertTrue(m["truncated"])
        self.assertEqual(m["selected"], 2)
        self.assertEqual(m["total_candidates"], 6)
        self.assertIn("INCOMPLETE", result.checks["git_changes"].summary)
        self.assertIn("INCOMPLETE", result.checks["git_changes"].detail)

    def test_gitdiff_mode_unaffected(self):
        """Fallback changes must not alter git-diff based scans."""
        import shutil

        git = shutil.which("git")
        if not git:
            self.skipTest("git not installed")
        root = self.make_root()
        self.write(root, "app.py")
        import subprocess

        subprocess.run([git, "init", "-q"], cwd=root, check=True)
        subprocess.run([git, "add", "app.py"], cwd=root, check=True)
        result = run_scan(str(root))
        # In a git repo with a staged change, changed files drive scope.
        self.assertIn("app.py", {f.path for f in result.git.files})


class TestD1CrossPlatformPaths(_Tree):
    def test_paths_use_forward_slashes(self):
        root = self.make_root()
        self.write(root, "pkg/sub/app.py")
        files = discover_source_files(root)
        self.assertIn("pkg/sub/app.py", files)
        self.assertTrue(all("\\" not in f for f in files))


if __name__ == "__main__":
    unittest.main()
