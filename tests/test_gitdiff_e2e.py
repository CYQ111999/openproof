"""Real end-to-end Git Diff verification in isolated temporary repositories.

Nothing in this file touches the OpenProof working tree or any user file.
Each test creates its own git repo in a TemporaryDirectory, commits a clean
baseline, mutates it, then runs the actual scan orchestration / CLI.
"""
import contextlib
import hashlib
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from openproof import git_analyzer
from openproof.cli import main
from openproof.exit_codes import FINDINGS, OK
from openproof.models import CheckStatus
from openproof.scanner import run_scan

AWS = "AKIA" + "ZZ7Q2XK9MN4PQTUV"


def _digest(line: str) -> str:
    return "sha256:" + hashlib.sha256(line.encode("utf-8")).hexdigest()


class _GitRepo(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self._git(["init", "-q"])
        self._git(["config", "user.email", "e2e@example.com"])
        self._git(["config", "user.name", "E2E"])
        (self.root / "app.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
        # A pre-existing secret in the committed baseline: deliberately out of
        # Git Diff scope. It must not be reported as a newly introduced risk.
        (self.root / "legacy.py").write_text(
            f'OLD = "{AWS}"\n', encoding="utf-8"
        )
        self._git(["add", "."])
        self._git(["commit", "-qm", "initial"])

    def tearDown(self):
        self.tmp.cleanup()

    def _git(self, args, check=True):
        p = subprocess.run(["git", "-C", str(self.root)] + args,
                           capture_output=True, timeout=30)
        if check and p.returncode != 0:
            self.fail(f"git {args} failed: {p.stderr.decode('utf-8', 'replace')[:200]}")
        return p

    def scan(self, **kw):
        return run_scan(str(self.root), **kw)

    def cli(self, *extra):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = main(["scan", str(self.root), "--format", "json",
                       "--no-report", "--fail-on", "critical", *extra])
        data = json.loads(out.getvalue())
        return rc, data, err.getvalue()


class TestGitDiffEndToEnd(_GitRepo):
    def test_01_init_commit_and_modify_is_detected(self):
        (self.root / "app.py").write_text(
            "def add(a, b):\n    return a + b + 0\n", encoding="utf-8"
        )
        result = self.scan()
        self.assertTrue(result.git.is_repo)
        self.assertEqual(result.checks["git_changes"].status, CheckStatus.PASS)
        types = {f.path: f.change_type for f in result.git.files}
        self.assertEqual(types.get("app.py"), "modified")
        app = next(f for f in result.git.files if f.path == "app.py")
        self.assertEqual(app.additions, 1)

    def test_02_added_aws_key_is_critical_and_blocks(self):
        line = f'KEY = "{AWS}"'
        (self.root / "leak.py").write_text(line + "\n", encoding="utf-8")
        rc, data, err = self.cli()
        secrets = data["checks"]["secrets"]
        self.assertEqual(rc, FINDINGS)
        self.assertIn("BLOCK", err)
        types = {f["path"]: f["change_type"] for f in data["git"]["files"]}
        self.assertEqual(types.get("leak.py"), "added")
        aws = [f for f in secrets["findings"] if f["category"] == "aws_access_key"]
        self.assertEqual(len(aws), 1)
        self.assertEqual(aws[0]["severity"], "CRITICAL")
        self.assertEqual(aws[0]["file"], "leak.py")
        self.assertEqual(aws[0]["line"], 1)

    def test_03_unmodified_committed_files_not_treated_as_new_risk(self):
        (self.root / "app.py").write_text("def add(a, b):\n    return a + b + 1\n", encoding="utf-8")
        rc, data, _ = self.cli()
        paths = [f["path"] for f in data["git"]["files"]]
        self.assertIn("app.py", paths)
        self.assertNotIn("legacy.py", paths)
        self.assertEqual(data["checks"]["secrets"]["findings"], [])
        self.assertEqual(rc, OK)

    def test_04_delete_and_rename_are_classified(self):
        (self.root / "app.py").unlink()
        self._git(["mv", "legacy.py", "renamed.py"])
        result = self.scan()
        types = {f.path: f.change_type for f in result.git.files}
        self.assertEqual(types.get("app.py"), "deleted")
        self.assertEqual(types.get("renamed.py"), "renamed")

    def test_05_no_changes_falls_back_and_says_so(self):
        result = self.scan()
        git_check = result.checks["git_changes"]
        paths = [f.path for f in result.git.files]
        self.assertIn("app.py", paths)
        self.assertIn("legacy.py", paths)
        self.assertIn("fallback", git_check.summary)
        # The fallback does see the committed secret; that is honest, and it
        # is labelled as project-source rather than as a Git Diff finding.
        self.assertTrue(any(f.change_type == "project-source" for f in result.git.files))

    def test_06_non_repo_is_skipped_not_pass(self):
        plain = Path(tempfile.mkdtemp())
        (plain / "app.py").write_text("x = 1\n", encoding="utf-8")
        result = run_scan(str(plain))
        self.assertFalse(result.git.is_repo)
        self.assertEqual(result.checks["git_changes"].status, CheckStatus.SKIPPED)
        self.assertTrue(result.checks["git_changes"].detail)

    def test_07_invalid_git_directory_is_not_a_repo(self):
        broken = Path(tempfile.mkdtemp())
        (broken / ".git").write_text("not a repository\n", encoding="utf-8")
        result = run_scan(str(broken))
        self.assertFalse(result.git.is_repo)
        self.assertEqual(result.checks["git_changes"].status, CheckStatus.SKIPPED)
        self.assertIn("Not a git work tree", result.checks["git_changes"].detail)

    def test_08_git_status_failure_is_surfaced(self):
        (self.root / "app.py").write_text("x = 1\n", encoding="utf-8")
        real = git_analyzer._git

        def fail_status(repo, args):
            if args[:1] == ["status"]:
                return 128, b"", "fatal: simulated git failure"
            return real(repo, args)

        with mock.patch.object(git_analyzer, "_git", fail_status):
            changes, tool = git_analyzer.analyze(self.root)
        self.assertTrue(changes.is_repo)
        self.assertIn("git status failed", changes.note)
        self.assertTrue(tool.available)

    def test_09_base_diff_and_invalid_base_note(self):
        (self.root / "app.py").write_text("x = 1\n", encoding="utf-8")
        self._git(["add", "."])
        self._git(["commit", "-qm", "second"])
        changes, _ = git_analyzer.analyze(self.root, base="HEAD~1")
        self.assertEqual(changes.base, "HEAD~1")
        self.assertTrue(any(f.path == "app.py" for f in changes.files))
        changes2, _ = git_analyzer.analyze(self.root, base="no-such-ref")
        self.assertIsNone(changes2.base)
        self.assertIn("not found", changes2.note)
        changes3, _ = git_analyzer.analyze(self.root, base="--output=/tmp/x")
        self.assertIsNone(changes3.base)
        self.assertIn("rejected", changes3.note)

    def test_10_report_and_risk_reflect_diff(self):
        line = f'KEY = "{AWS}"'
        (self.root / "leak.py").write_text(line + "\n", encoding="utf-8")
        rc, data, err = self.cli()
        self.assertEqual(rc, FINDINGS)
        self.assertEqual(data["risk"]["overall"], "CRITICAL")
        self.assertEqual(data["checks"]["secrets"]["status"], "FAIL")
        self.assertIn("high/critical", data["checks"]["secrets"]["summary"])
        from openproof import __version__
        self.assertEqual(data["schema_version"], "1.0")
        self.assertEqual(data["tool_version"], __version__)


class TestBaselineWithGitDiff(_GitRepo):
    def _leak(self):
        line = f'KEY = "{AWS}"'
        (self.root / "leak.py").write_text(line + "\n", encoding="utf-8")
        return line

    def _baseline(self, path, line, rule=None):
        e = {"path": path, "line_sha256": _digest(line), "reason": "synthetic fixture"}
        if rule:
            e["rule"] = rule
        (self.root / ".openproof-baseline.json").write_text(
            json.dumps({"version": 1, "entries": [e]}), encoding="utf-8"
        )

    def test_11_baseline_acknowledges_only_configured_diff_finding(self):
        line = self._leak()
        self._baseline("leak.py", line)
        rc, data, _ = self.cli()
        sec = data["checks"]["secrets"]
        self.assertEqual(rc, OK)
        self.assertEqual(sec["status"], "PASS")
        self.assertEqual(sec["findings"], [])
        self.assertEqual(sec["metrics"]["baseline_raw_findings"], 1)
        self.assertEqual(sec["metrics"]["findings_after_baseline"], 0)
        self.assertEqual(len(sec["metrics"]["acknowledged_findings"]), 1)
        self.assertEqual(sec["metrics"]["acknowledged_findings"][0]["severity"], "CRITICAL")

    def test_12_content_change_after_baseline_reopens_finding(self):
        line = self._leak()
        self._baseline("leak.py", line)
        self.assertEqual(self.cli()[0], OK)
        (self.root / "leak.py").write_text(f'KEY = "{AWS[:-1]}Y"\n', encoding="utf-8")
        rc, data, _ = self.cli()
        sec = data["checks"]["secrets"]
        self.assertEqual(rc, FINDINGS)
        self.assertEqual(len(sec["findings"]), 1)
        self.assertEqual(sec["metrics"]["baseline_raw_findings"], 1)
        self.assertEqual(sec["metrics"]["findings_after_baseline"], 1)
        self.assertNotIn("acknowledged_findings", sec["metrics"])

    def test_13_rename_after_baseline_reopens_finding(self):
        line = self._leak()
        self._baseline("leak.py", line)
        self.assertEqual(self.cli()[0], OK)
        self._git(["add", "leak.py"])
        self._git(["mv", "leak.py", "moved.py"])
        rc, data, _ = self.cli()
        sec = data["checks"]["secrets"]
        self.assertEqual(rc, FINDINGS)
        self.assertEqual(len(sec["findings"]), 1)
        self.assertEqual(sec["findings"][0]["file"], "moved.py")
        self.assertNotIn("acknowledged_findings", sec["metrics"])

    def test_14_baseline_does_not_cover_another_new_secret(self):
        line = self._leak()
        self._baseline("leak.py", line)
        (self.root / "second.py").write_text(f'KEY2 = "{AWS[:-1]}Z"\n', encoding="utf-8")
        rc, data, _ = self.cli()
        sec = data["checks"]["secrets"]
        self.assertEqual(rc, FINDINGS)
        self.assertEqual(len(sec["findings"]), 1)
        self.assertEqual(sec["findings"][0]["file"], "second.py")
        self.assertEqual(len(sec["metrics"]["acknowledged_findings"]), 1)
        self.assertEqual(sec["metrics"]["baseline_raw_findings"], 2)
        self.assertEqual(sec["metrics"]["findings_after_baseline"], 1)

    def test_15_no_baseline_flag_in_git_repo(self):
        line = self._leak()
        self._baseline("leak.py", line)
        self.assertEqual(self.cli()[0], OK)
        rc, data, _ = self.cli("--no-baseline")
        sec = data["checks"]["secrets"]
        self.assertEqual(rc, FINDINGS)
        self.assertEqual(sec["metrics"]["baseline_status"], "disabled")
        self.assertTrue(sec["metrics"]["baseline_disabled"])
        self.assertEqual(len(sec["findings"]), 1)

    def test_16_out_of_scope_committed_secret_not_acknowledged_or_counted(self):
        line = self._leak()
        self._baseline("leak.py", line)
        rc, data, _ = self.cli()
        # legacy.py is committed and unchanged; it is not in the diff, so the
        # baseline entry for leak.py is the only one that can ever apply.
        self.assertEqual(rc, OK)
        acks = data["checks"]["secrets"]["metrics"]["acknowledged_findings"]
        self.assertEqual([a["file"] for a in acks], ["leak.py"])
        self.assertNotIn("legacy.py", [f["path"] for f in data["git"]["files"]])


if __name__ == "__main__":
    unittest.main()
