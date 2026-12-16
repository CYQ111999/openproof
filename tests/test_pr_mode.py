"""PR mode (--since + pr-comment) end-to-end tests on real git repositories.

Every finding below comes from a real file committed into a temporary git
repository and scanned by the built-in detector. No Finding object is
hand-built and no fake finding is injected into the CLI.

Credential-looking literals are assembled at runtime so this test file itself
does not trip OpenProof's own secret scan.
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
GH = "ghp_" + "A" * 36


def _git(repo: Path, *args: str) -> str:
    cp = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True, text=True, check=True,
    )
    return cp.stdout.strip()


def _commit(repo: Path, message: str) -> str:
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", message)
    return _git(repo, "rev-parse", "HEAD")


def _builtin_detector_only():
    return mock.patch.object(ss, "find_tool", return_value=None)


def run_cli(argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        try:
            rc = main(argv)
        except SystemExit as exc:  # argparse mutual exclusion
            rc = int(exc.code or 0)
    return rc, out.getvalue(), err.getvalue()


def finding_rows(report: dict):
    rows = []
    for check in report.get("checks", {}).values():
        rows.extend(check.get("findings", []))
    return rows


class _Base(unittest.TestCase):
    def _dir(self, prefix="op-pr-"):
        root = Path(tempfile.mkdtemp(prefix=prefix)).resolve()
        self.addCleanup(shutil.rmtree, root, True)
        return root

    def _repo(self, *, with_other=False):
        root = self._dir("op-pr-repo-")
        _git(root, "init", "-q")
        _git(root, "config", "user.email", "pr-fixture@example.invalid")
        _git(root, "config", "user.name", "OpenProof PR test")
        _git(root, "config", "commit.gpgsign", "false")

        src = root / "src"
        src.mkdir()
        (src / "app.py").write_text("value = 1 + 1\n", encoding="utf-8")
        first = _commit(root, "clean baseline")

        (src / "leak.py").write_text(f'AWS_KEY = "{AWS}"\n', encoding="utf-8")
        second = _commit(root, "add real AWS key")

        if with_other:
            other = root / "other"
            other.mkdir()
            (other / "leak2.py").write_text(f'TOKEN = "{GH}"\n', encoding="utf-8")
            _commit(root, "add real GitHub token")
        return root, first, second

    def scan_json(self, path, *extra):
        argv = ["scan", str(path), "--format", "json", "--no-report", *extra]
        with _builtin_detector_only():
            return run_cli(argv)


class TestSinceScope(_Base):
    def test_since_reports_only_new_commit_finding(self):
        repo, first, second = self._repo()
        rc, stdout, stderr = self.scan_json(repo, "--since", first)
        self.assertEqual(rc, ec.FINDINGS, stderr)

        report = json.loads(stdout)
        rows = finding_rows(report)
        self.assertTrue(rows)
        self.assertEqual({r["file"] for r in rows}, {"src/leak.py"})
        self.assertTrue(all("aws_access_key" in r["category"] for r in rows))

        scope = report["checks"]["secrets"]["metrics"]["since_scope"]
        self.assertEqual(scope["sha"], first)
        self.assertGreaterEqual(scope["raw_findings"], scope["matched_findings"])
        self.assertGreaterEqual(scope["matched_findings"], 1)
        self.assertEqual(scope["scope_prefix"], ".")

        git_scope = report["checks"]["git_changes"]["metrics"]["since_scope"]
        self.assertEqual(git_scope["changed_files"], 1)

    def test_since_on_head_reports_no_changed_files_and_passes(self):
        repo, first, second = self._repo()
        rc, stdout, stderr = self.scan_json(repo, "--since", second)
        self.assertEqual(rc, ec.OK, stderr)
        self.assertIn("no changed files since", stderr)
        rows = finding_rows(json.loads(stdout))
        self.assertEqual(rows, [])

    def test_invalid_sha_is_usage_error(self):
        repo, first, second = self._repo()
        rc, stdout, stderr = self.scan_json(repo, "--since", "deadbeefdeadbeef")
        self.assertEqual(rc, ec.USAGE)
        self.assertIn("invalid commit for --since", stderr)
        self.assertEqual(stdout, "")

    def test_non_git_directory_is_usage_error(self):
        plain = self._dir("op-pr-notgit-")
        rc, stdout, stderr = self.scan_json(plain, "--since", "HEAD")
        self.assertEqual(rc, ec.USAGE)
        self.assertIn("not a git repository", stderr)
        self.assertEqual(stdout, "")

    def test_subdirectory_path_does_not_reproduce_double_prefix_miss(self):
        # The known defect: git paths are repo-root-relative. Passing src/ must
        # not make OpenProof look for src/src/leak.py and report zero findings.
        repo, first, second = self._repo(with_other=True)
        rc, stdout, stderr = self.scan_json(repo / "src", "--since", first)
        self.assertEqual(rc, ec.FINDINGS, stderr)
        rows = finding_rows(json.loads(stdout))
        self.assertTrue(rows)
        self.assertEqual({r["file"] for r in rows}, {"src/leak.py"})
        self.assertNotIn("other/leak2.py", {r["file"] for r in rows})

        scope = json.loads(stdout)["checks"]["git_changes"]["metrics"]["since_scope"]
        self.assertEqual(scope["scope_prefix"], "src")

    def test_since_is_mutually_exclusive_with_other_history_flags(self):
        repo, first, second = self._repo()
        for flag, value in (("--base", first),
                            ("--baseline", str(self._dir() / "b.json")),
                            ("--since-baseline", str(self._dir() / "b.json"))):
            with self.subTest(flag=flag):
                rc, stdout, stderr = self.scan_json(repo, "--since", first, flag, value)
                self.assertEqual(rc, ec.USAGE)
                self.assertIn("not allowed with argument", stderr)
                self.assertEqual(stdout, "")

    def test_no_since_keeps_full_scan_behavior(self):
        repo, first, second = self._repo()
        rc, stdout, stderr = self.scan_json(repo)
        self.assertEqual(rc, ec.FINDINGS, stderr)
        rows = finding_rows(json.loads(stdout))
        self.assertTrue(any(r["file"] == "src/leak.py" for r in rows))


class TestPrComment(_Base):
    def _comment(self, path, *extra):
        argv = ["scan", str(path), "--format", "pr-comment", "--no-report", *extra]
        with _builtin_detector_only():
            return run_cli(argv)

    def test_comment_contains_real_finding_and_gate_verdict(self):
        repo, first, second = self._repo()
        rc, stdout, stderr = self._comment(repo, "--since", first)
        self.assertEqual(rc, ec.FINDINGS, stderr)
        self.assertIn("## OpenProof PR review", stdout)
        self.assertIn("🔴", stdout)
        self.assertIn("aws_access_key", stdout)
        self.assertIn("`src/leak.py:1`", stdout)
        self.assertIn("Gate: **BLOCK** (exit 1)", stdout)
        self.assertNotIn(AWS, stdout)
        self.assertNotIn(str(repo), stdout)
        self.assertNotIn("Report generated:", stdout)

    def test_clean_comment_is_explicit_and_not_empty(self):
        repo, first, second = self._repo()
        rc, stdout, stderr = self._comment(repo, "--since", second)
        self.assertEqual(rc, ec.OK, stderr)
        self.assertIn("✅ no new findings.", stdout)
        self.assertIn("Gate: **ALLOW** (exit 0)", stdout)
        self.assertNotIn(AWS, stdout)

    def test_comment_never_leaks_absolute_paths_even_with_include_path(self):
        repo, first, second = self._repo()
        rc, stdout, stderr = self._comment(repo, "--since", first, "--include-path")
        self.assertEqual(rc, ec.FINDINGS, stderr)
        self.assertNotIn(str(repo), stdout)
        self.assertNotIn(AWS, stdout)
        self.assertIn("`src/leak.py:1`", stdout)

    def test_comment_can_be_written_to_file(self):
        repo, first, second = self._repo()
        home = self._dir("op-pr-home-")
        target = home / "comment.md"
        rc, stdout, stderr = self._comment(
            repo, "--since", first, "--comment-output", str(target))
        self.assertEqual(rc, ec.FINDINGS, stderr)
        self.assertEqual(stdout, "")
        text = target.read_text(encoding="utf-8")
        self.assertIn("## OpenProof PR review", text)
        self.assertIn("`src/leak.py:1`", text)
        self.assertNotIn(AWS, text)
        self.assertNotIn(str(repo), text)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
