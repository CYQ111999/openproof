"""Regression tests for the git sub-directory silent-miss defect.

Real git repositories and the real built-in detector are used throughout:
git status/diff emit work-tree-root-relative paths, which used to be joined
onto a sub-directory scan root a second time. Every finding below comes from
a real file, never from a hand-built Finding object.
"""

from __future__ import annotations

import io
import json
import shutil
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from openproof import exit_codes as ec
from openproof import secrets_scanner as ss
from openproof.cli import main

AWS = "AKIA" + "ABCDEFGHIJKLMNOP"
GH = "ghp_" + "B" * 36


def _git(repo: Path, *args: str) -> str:
    cp = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True, text=True, check=True,
    )
    return cp.stdout.strip()


def _init(root: Path) -> None:
    _git(root, "init", "-q")
    _git(root, "config", "user.email", "subdir-fixture@example.invalid")
    _git(root, "config", "user.name", "OpenProof subdir test")
    _git(root, "config", "commit.gpgsign", "false")


def _commit(repo: Path, message: str) -> str:
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", message)
    return _git(repo, "rev-parse", "HEAD")


def _rows(report: dict):
    rows = []
    for check in report.get("checks", {}).values():
        rows.extend(check.get("findings", []))
    return rows


class _Base(unittest.TestCase):
    def _dir(self, prefix="op-subdir-"):
        root = Path(tempfile.mkdtemp(prefix=prefix)).resolve()
        self.addCleanup(shutil.rmtree, root, True)
        return root

    def _repo(self, leaf="sub/deep/app.py"):
        root = self._dir("op-subdir-repo-")
        _init(root)
        target = root / leaf
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("seed = 1\n", encoding="utf-8")
        base = _commit(root, "clean baseline")
        return root, target, base

    def scan_json(self, path, *extra):
        out, err = io.StringIO(), io.StringIO()
        argv = ["scan", str(path), "--format", "json", "--no-report", *extra]
        with _builtin_only(), redirect_stdout(out), redirect_stderr(err):
            try:
                rc = main(argv)
            except SystemExit as exc:
                rc = int(exc.code or 0)
        return rc, out.getvalue(), err.getvalue()

    def assert_clean(self, report: dict, stderr: str):
        self.assertNotIn("error:", stderr.lower())
        self.assertNotIn("failed", report["git"]["note"].lower())
        self.assertNotIn("incomplete", report["git"]["note"].lower())
        self.assertEqual(report["git"]["excluded_binary"], 0)
        self.assertEqual(report["git"]["excluded_oversized"], 0)

    def assert_private(self, stdout: str, root: Path):
        self.assertNotIn(str(root), stdout)
        self.assertNotIn(str(root).replace("\\", "/"), stdout)
        self.assertIn("<redacted-project-path>", stdout)


def _builtin_only():
    return mock.patch.object(ss, "find_tool", return_value=None)


class TestSubdirRegression(_Base):
    def test_subdir_scan_detects_real_secret_like_repo_scan(self):
        root, target, base = self._repo()
        target.write_text(f'AWS_KEY = "{AWS}"\n', encoding="utf-8")

        rc_repo, out_repo, err_repo = self.scan_json(root)
        rc_sub, out_sub, err_sub = self.scan_json(root / "sub")

        self.assertEqual(rc_repo, ec.FINDINGS, err_repo)
        self.assertEqual(rc_sub, ec.FINDINGS, err_sub)  # was 0 before the fix
        repo_report, sub_report = json.loads(out_repo), json.loads(out_sub)
        self.assert_clean(repo_report, err_repo)
        self.assert_clean(sub_report, err_sub)
        self.assert_private(out_repo, root)
        self.assert_private(out_sub, root)

        repo_rows, sub_rows = _rows(repo_report), _rows(sub_report)
        self.assertEqual(len(repo_rows), 1)
        self.assertEqual(len(sub_rows), 1)
        for key in ("category", "severity", "message", "evidence", "line"):
            self.assertEqual(repo_rows[0][key], sub_rows[0][key])
        self.assertEqual(repo_rows[0]["file"], "sub/deep/app.py")
        # Same relative-path semantics: measured from each scan root.
        self.assertEqual(sub_rows[0]["file"], "deep/app.py")
        # Exact byte count, computed from the real file: Windows text mode adds
        # CRLF (34 bytes) while Linux keeps LF (33). Never hardcode either.
        self.assertEqual(sub_report["git"]["files"][0]["size_bytes"],
                         len(target.read_bytes()))
        self.assertNotIn("out_of_scope_changed_files",
                         sub_report["checks"]["git_changes"]["metrics"])

    def test_nested_subdir_with_spaces_in_path(self):
        root, target, base = self._repo("a b/deep dir/app.py")
        target.write_text(f'TOKEN = "{GH}"\n', encoding="utf-8")

        rc, stdout, stderr = self.scan_json(root / "a b")
        self.assertEqual(rc, ec.FINDINGS, stderr)
        report = json.loads(stdout)
        self.assert_clean(report, stderr)
        self.assert_private(stdout, root)
        rows = _rows(report)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["file"], "deep dir/app.py")
        self.assertEqual(rows[0]["category"], "github_token")

    def test_subdir_plus_since_keeps_repo_relative_paths(self):
        root, target, base = self._repo("sub/leak.py")
        target.write_text(f'AWS_KEY = "{AWS}"\n', encoding="utf-8")
        _git(root, "add", "-A")
        _git(root, "commit", "-q", "-m", "real leak")

        rc, stdout, stderr = self.scan_json(root / "sub", "--since", base)
        self.assertEqual(rc, ec.FINDINGS, stderr)
        report = json.loads(stdout)
        self.assert_clean(report, stderr)
        self.assert_private(stdout, root)
        rows = _rows(report)
        self.assertEqual({row["file"] for row in rows}, {"sub/leak.py"})

    def test_subdir_plus_baseline_then_since_baseline(self):
        root, target, base = self._repo("sub/deep/app.py")
        target.write_text(f'AWS_KEY = "{AWS}"\n', encoding="utf-8")
        baseline = root.parent / "subdir-baseline.json"
        self.addCleanup(baseline.unlink, missing_ok=True)

        rc, stdout, stderr = self.scan_json(
            root / "sub", "--baseline", str(baseline))
        self.assertEqual(rc, ec.FINDINGS, stderr)
        self.assertEqual(baseline.is_file(), True)
        self.assert_private(stdout, root)

        rc2, out2, err2 = self.scan_json(
            root / "sub", "--since-baseline", str(baseline))
        self.assertEqual(rc2, ec.OK, err2)  # known finding must not block
        report2 = json.loads(out2)
        self.assert_clean(report2, err2)
        self.assert_private(out2, root)
        self.assertEqual(_rows(report2), [])
        metrics = report2["checks"]["secrets"]["metrics"]
        self.assertEqual(metrics["since_baseline_known_findings"][0]["status"],
                         "known")

    def test_out_of_scope_changed_files_are_excluded_and_recorded(self):
        root, target, base = self._repo("sub/app.py")
        target.write_text(f'AWS_KEY = "{AWS}"\n', encoding="utf-8")
        outside = root / "outside" / "leak.py"
        outside.parent.mkdir()
        outside.write_text(f'TOKEN = "{GH}"\n', encoding="utf-8")

        rc, stdout, stderr = self.scan_json(root / "sub")
        self.assertEqual(rc, ec.FINDINGS, stderr)
        report = json.loads(stdout)
        self.assert_clean(report, stderr)
        self.assert_private(stdout, root)
        rows = _rows(report)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["file"], "app.py")
        git = report["checks"]["git_changes"]
        self.assertEqual(git["metrics"]["out_of_scope_changed_files"],
                         ["outside/leak.py"])
        self.assertIn("outside the scan root excluded", git["summary"])
        self.assertIn("outside the scan root were excluded",
                      report["git"]["note"])

        # All changed files outside the scan root: explicit, not a silent PASS.
        only_outside = self._dir("op-subdir-outside-")
        _init(only_outside)
        (only_outside / "app.py").write_text("x = 1\n", encoding="utf-8")
        _commit(only_outside, "clean")
        (only_outside / "leak.py").write_text(f'TOKEN = "{GH}"\n',
                                              encoding="utf-8")
        rc2, out2, err2 = self.scan_json(only_outside)
        self.assertEqual(rc2, ec.FINDINGS, err2)
        self.assertEqual(len(_rows(json.loads(out2))), 1)

    def test_whole_repo_scan_keeps_repo_relative_paths(self):
        root, target, base = self._repo("sub/deep/app.py")
        target.write_text(f'AWS_KEY = "{AWS}"\n', encoding="utf-8")

        rc, stdout, stderr = self.scan_json(root)
        self.assertEqual(rc, ec.FINDINGS, stderr)
        report = json.loads(stdout)
        self.assert_clean(report, stderr)
        self.assert_private(stdout, root)
        self.assertEqual(_rows(report)[0]["file"], "sub/deep/app.py")
        self.assertNotIn("out_of_scope_changed_files",
                         report["checks"]["git_changes"]["metrics"])
        self.assertEqual(report["git"]["files"][0]["size_bytes"],
                         len(target.read_bytes()))


if __name__ == "__main__":
    unittest.main()
