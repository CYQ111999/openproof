"""Independent review of the D-1 fallback-scope fix.

These tests are deliberately written from the seven review questions, not by
reusing the original D-1 test setup. They probe boundary behaviour that could
silently drop source code from the scan scope.
"""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from openproof import scanner
from openproof.models import CheckStatus


class _ScopeFixture(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="op-review-")
        self.root = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def write(self, rel: str, body: str = "x = 1\n") -> Path:
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(body, encoding="utf-8")
        return p


class TestGitignoreBoundary(_ScopeFixture):
    """Q1: can .gitignore rules wrongly exclude real source?"""

    def test_glob_and_negation_lines_do_not_exclude_sources(self):
        self.write(".gitignore", "# comment\n*.log\n!src/keep.py\nconfig/*.json\n")
        self.write("src/keep.py")
        self.write("src/other.py")
        files = scanner.discover_source_files_detailed(self.root).files
        self.assertIn("src/keep.py", files)
        self.assertIn("src/other.py", files)

    def test_plain_directory_entry_excludes_only_that_named_dir(self):
        self.write(".gitignore", "generated/\n")
        self.write("generated/junk.py")
        self.write("src/real.py")
        files = scanner.discover_source_files_detailed(self.root).files
        self.assertNotIn("generated/junk.py", files)
        self.assertIn("src/real.py", files)

    def test_gitignore_never_suppresses_a_credential_file(self):
        self.write(".gitignore", ".env\ndefaults/\n")
        self.write(".env", "NOT_A_REAL_KEY=x\n")
        files = scanner.discover_source_files_detailed(self.root).files
        self.assertIn(".env", files)


class TestNestingAndSameNameDirs(_ScopeFixture):
    """Q2/Q3: nested trees and identically named directories at any depth."""

    def test_deeply_nested_source_is_discovered(self):
        for i in range(4):
            self.write("/".join(["a", "b", "c", "d"][:i + 1]) + f"/m{i}.py")
        files = scanner.discover_source_files_detailed(self.root).files
        self.assertEqual(len(files), 4)
        self.assertTrue(all("\\" not in f for f in files))

    def test_excluded_name_applies_at_every_depth_but_not_to_siblings(self):
        self.write("dist/a.py")
        self.write("pkg/dist/b.py")
        self.write("pkg/src/c.py")
        files = scanner.discover_source_files_detailed(self.root).files
        self.assertNotIn("dist/a.py", files)
        self.assertNotIn("pkg/dist/b.py", files)
        self.assertIn("pkg/src/c.py", files)

    def test_egg_info_dirs_are_excluded_at_any_depth(self):
        # EXCLUDE_DIRS contains the literal "*.egg-info": a name-based check
        # never matches it, so a real egg-info directory can slip into scope.
        self.write("pkg.egg-info/helper.py")
        self.write("src/sub.egg-info/generated.py")
        self.write("src/app.py")
        files = scanner.discover_source_files_detailed(self.root).files
        self.assertFalse(any("egg-info" in f for f in files))
        self.assertIn("src/app.py", files)


class TestCapAndTruncation(_ScopeFixture):
    """Q4/Q5: who survives the cap, and is truncation auditable?"""

    def test_tests_survive_cap_even_when_many_source_files_sort_first(self):
        for i in range(20):
            self.write(f"aaa_src/m{i:02d}.py")
        self.write("tests/test_critical.py")
        self.write("zzz_docs/readme.md")
        r = scanner.discover_source_files_detailed(self.root, limit=4)
        self.assertTrue(r.truncated)
        self.assertIn("tests/test_critical.py", r.files)

    def test_cap_selection_is_deterministic(self):
        for i in range(10):
            self.write(f"src/m{i:02d}.py")
        a = scanner.discover_source_files_detailed(self.root, limit=3).files
        b = scanner.discover_source_files_detailed(self.root, limit=3).files
        self.assertEqual(a, b)

    def test_truncation_reaches_report_metrics_and_summary(self):
        for i in range(8):
            self.write(f"src/m{i:02d}.py")
        with mock.patch.object(scanner, "MAX_FALLBACK_FILES", 2):
            result = scanner.run_scan(str(self.root))
        scope = result.checks["git_changes"].metrics["scope_summary"]
        self.assertTrue(scope["truncated"])
        self.assertEqual(scope["limit"], 2)
        self.assertGreater(scope["total_candidates"], scope["selected"])
        self.assertIn("INCOMPLETE", result.checks["git_changes"].summary)

    def test_empty_tree_is_not_reported_as_pass(self):
        result = scanner.run_scan(str(self.root))
        self.assertEqual(result.checks["secrets"].status, CheckStatus.SKIPPED)
        self.assertEqual(result.checks["git_changes"].summary,
                         "No changed files and no scannable source files found")


class TestGitDiffAndFallback(_ScopeFixture):
    """Q6/Q7: primary git-diff scope untouched; no new fallback loophole."""

    def test_git_diff_files_take_priority_over_fallback(self):
        self.write("src/app.py")
        fake_change = mock.Mock(path="src/app.py", binary=False)
        fake_git = mock.Mock(is_repo=True, branch="main", files=[fake_change], note="")
        with mock.patch.object(scanner.git_analyzer, "analyze",
                               return_value=(fake_git, mock.Mock())), \
             mock.patch.object(scanner.secrets_scanner, "scan",
                               return_value=mock.Mock(findings=[], metrics={})) as sec:
            scanner.run_scan(str(self.root), use_baseline=False)
        args = sec.call_args[0]
        self.assertEqual(args[1], ["src/app.py"])
        fake_git.files.append  # guard: fake object used, not discovered list

    def test_fallback_scope_summary_absent_in_git_diff_mode(self):
        self.write("src/app.py")
        fake_change = mock.Mock(path="src/app.py", binary=False)
        fake_git = mock.Mock(is_repo=True, branch="main", files=[fake_change], note="")
        with mock.patch.object(scanner.git_analyzer, "analyze",
                               return_value=(fake_git, mock.Mock())), \
             mock.patch.object(scanner.secrets_scanner, "scan", return_value=mock.Mock(findings=[], metrics={})), \
             mock.patch.object(scanner.static_analyzer, "scan", return_value=mock.Mock(findings=[], metrics={})), \
             mock.patch.object(scanner.dependency_scanner, "scan", return_value=mock.Mock(findings=[], metrics={})), \
             mock.patch.object(scanner.test_runner, "scan", return_value=mock.Mock(findings=[], metrics={})):
            result = scanner.run_scan(str(self.root), use_baseline=False)
        self.assertNotIn("scope_summary", result.checks["git_changes"].metrics)

    def test_generated_reports_never_reenter_scope(self):
        self.write("openproof-report.md")
        self.write("openproof-report.json")
        self.write("src/app.py")
        files = scanner.discover_source_files_detailed(self.root).files
        self.assertFalse(any("openproof-report" in f for f in files))

    def test_unreadable_file_does_not_crash_discovery(self):
        self.write("src/app.py")
        target = self.root / "src" / "broken.py"
        target.write_text("x=1\n", encoding="utf-8")
        with mock.patch.object(Path, "stat", side_effect=OSError("denied")):
            files = scanner.discover_source_files_detailed(self.root).files
        self.assertEqual(files, [])


if __name__ == "__main__":
    unittest.main()
