"""Agent verification hook tests on real git repositories.

Covers the six required cases: finding blocks, clean allows, redacted output,
idempotent install, reversible uninstall, and no-argument regression. The
end-to-end case fires a real ``git commit`` through the generated hook.

Credential-looking literals are assembled at runtime so this test file itself
does not trip OpenProof's own secret scan.
"""

from __future__ import annotations

import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from openproof import exit_codes as ec
from openproof import secrets_scanner as ss
from openproof.agent_hook import MARKER_BEGIN, MARKER_END
from openproof.cli import build_parser, main

AWS = "AKIA" + "ABCDEFGHIJKLMNOP"
REPO_ROOT = Path(__file__).resolve().parents[1]


def _git(repo: Path, *args: str) -> str:
    cp = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True, text=True, check=True,
    )
    return cp.stdout.strip()


def run_cli(argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        try:
            rc = main(argv)
        except SystemExit as exc:  # argparse mutual exclusion
            rc = int(exc.code or 0)
    return rc, out.getvalue(), err.getvalue()


def _builtin_detector_only():
    return mock.patch.object(ss, "find_tool", return_value=None)


def _msys_path(path: Path) -> str:
    """Git for Windows hooks run under sh, which needs /d/... style PATH."""
    text = str(path).replace("\\", "/")
    if os.name == "nt":
        text = re.sub(r"^([A-Za-z]):", lambda m: "/" + m.group(1).lower(), text)
    return text


class _Base(unittest.TestCase):
    def _repo(self, *, initial=False):
        root = Path(tempfile.mkdtemp(prefix="op-hook-")).resolve()
        self.addCleanup(shutil.rmtree, root, True)
        _git(root, "init", "-q")
        _git(root, "config", "user.email", "hook-fixture@example.invalid")
        _git(root, "config", "user.name", "OpenProof hook test")
        _git(root, "config", "commit.gpgsign", "false")
        src = root / "src"
        src.mkdir()
        (src / "app.py").write_text("value = 1 + 1\n", encoding="utf-8")
        if not initial:
            _git(root, "add", "-A")
            _git(root, "commit", "-q", "-m", "clean baseline")
        return root

    def install(self, repo, *extra):
        with _builtin_detector_only():
            return run_cli(["install-hook", "--repo", str(repo), *extra])

    def hook(self, repo):
        with _builtin_detector_only():
            return run_cli(["hook", "--repo", str(repo)])


class TestHookGate(_Base):
    def test_staged_secret_blocks_commit(self):
        repo = self._repo()
        (repo / "src" / "leak.py").write_text(f'AWS_KEY = "{AWS}"\n',
                                               encoding="utf-8")
        _git(repo, "add", "-A")
        rc, out, err = self.hook(repo)
        self.assertEqual(rc, ec.FINDINGS, out + err)
        self.assertIn("BLOCK", out + err)
        self.assertIn("aws_access_key", out)

    def test_clean_change_allows_commit(self):
        repo = self._repo()
        (repo / "src" / "app.py").write_text("value = 2 + 2\n", encoding="utf-8")
        _git(repo, "add", "-A")
        rc, out, err = self.hook(repo)
        self.assertEqual(rc, ec.OK, out + err)
        self.assertIn("ALLOW", out)
        self.assertIn("no new findings", out)

    def test_output_has_no_absolute_path_or_secret_literal(self):
        repo = self._repo()
        (repo / "src" / "leak.py").write_text(f'AWS_KEY = "{AWS}"\n',
                                               encoding="utf-8")
        _git(repo, "add", "-A")
        rc, out, err = self.hook(repo)
        self.assertEqual(rc, ec.FINDINGS)
        combined = out + err
        self.assertNotIn(AWS, combined)
        self.assertNotIn(str(repo), combined)
        self.assertNotIn(str(repo).replace("\\", "/"), combined)
        self.assertNotIn(str(Path.home()), combined)
        self.assertIn("src/leak.py", out)  # repo-relative location survives

    def test_non_utf8_console_still_prints_the_gate(self):
        """cp1252 consoles must not crash on emoji in the PR-style comment."""
        repo = self._repo()
        (repo / "src" / "leak.py").write_text(f'AWS_KEY = "{AWS}"\n',
                                               encoding="utf-8")
        _git(repo, "add", "-A")
        raw_out, raw_err = io.BytesIO(), io.BytesIO()
        wrapped_out = io.TextIOWrapper(raw_out, encoding="cp1252")
        wrapped_err = io.TextIOWrapper(raw_err, encoding="cp1252")
        with mock.patch("sys.stdout", wrapped_out), mock.patch("sys.stderr", wrapped_err):
            with _builtin_detector_only():
                rc = main(["hook", "--repo", str(repo)])
        wrapped_out.flush()
        wrapped_err.flush()
        self.assertEqual(rc, ec.FINDINGS)
        self.assertIn("BLOCK", raw_out.getvalue().decode("utf-8", errors="replace"))

    def test_initial_commit_without_head_still_blocks(self):
        repo = self._repo(initial=True)
        (repo / "src" / "app.py").write_text(f'AWS_KEY = "{AWS}"\n',
                                              encoding="utf-8")
        _git(repo, "add", "-A")
        rc, out, err = self.hook(repo)
        self.assertEqual(rc, ec.FINDINGS, out + err)
        self.assertIn("initial commit", err)
        self.assertNotIn(AWS, out + err)

    def test_out_of_scope_finding_does_not_block(self):
        """Only changed files reach the gate, same as `scan --since`."""
        repo = self._repo()
        (repo / "src" / "leak.py").write_text(f'AWS_KEY = "{AWS}"\n',
                                               encoding="utf-8")
        _git(repo, "add", "-A")
        _git(repo, "commit", "-q", "-m", "old key, already in history")
        (repo / "src" / "app.py").write_text("value = 7 + 7\n", encoding="utf-8")
        _git(repo, "add", "-A")
        rc, out, err = self.hook(repo)
        self.assertEqual(rc, ec.OK, out + err)
        self.assertIn("ALLOW", out)


class TestInstallHook(_Base):
    def test_install_is_idempotent_and_uninstall_is_reversible(self):
        repo = self._repo()
        target = repo / ".git" / "hooks" / "pre-commit"
        self.assertFalse(target.exists())

        rc, out, err = self.install(repo)
        self.assertEqual(rc, 0, out + err)
        self.assertIn("Installed", out)
        content = target.read_text(encoding="utf-8")
        self.assertIn(MARKER_BEGIN, content)
        self.assertIn(MARKER_END, content)
        self.assertIn("openproof hook", content)
        self.assertNotIn(str(repo), content)

        rc, out, err = self.install(repo)
        self.assertEqual(rc, 0, out + err)
        self.assertIn("already installed", out)
        self.assertEqual(target.read_text(encoding="utf-8"), content)

        rc, out, err = self.install(repo, "--uninstall")
        self.assertEqual(rc, 0, out + err)
        self.assertIn("Removed", out)
        self.assertFalse(target.exists())

        # Uninstall is idempotent too.
        rc, out, err = self.install(repo, "--uninstall")
        self.assertEqual(rc, 0, out + err)
        self.assertIn("not installed", out)

    def test_foreign_hook_is_never_overwritten_or_removed(self):
        repo = self._repo()
        target = repo / ".git" / "hooks" / "pre-commit"
        foreign = "#!/bin/sh\necho team-policy-hook\n"
        target.write_text(foreign, encoding="utf-8")

        rc, _out, err = self.install(repo)
        self.assertEqual(rc, ec.USAGE)
        self.assertIn("refusing to overwrite", err)
        self.assertEqual(target.read_text(encoding="utf-8"), foreign)

        rc, _out, err = self.install(repo, "--uninstall")
        self.assertEqual(rc, ec.USAGE)
        self.assertIn("not managed by OpenProof", err)
        self.assertEqual(target.read_text(encoding="utf-8"), foreign)

    def test_custom_fail_on_is_embedded(self):
        repo = self._repo()
        rc, out, err = self.install(repo, "--fail-on", "high")
        self.assertEqual(rc, 0, out + err)
        content = (repo / ".git" / "hooks" / "pre-commit").read_text(encoding="utf-8")
        self.assertIn("--fail-on high", content)


class TestHookEndToEnd(_Base):
    def test_real_git_commit_is_blocked_then_allowed(self):
        repo = self._repo()
        rc, out, err = self.install(repo)
        self.assertEqual(rc, 0, out + err)

        # Git for Windows runs hooks under sh; PATH needs an MSYS-style entry.
        bin_dir = Path(tempfile.mkdtemp(prefix="op-hook-bin-")).resolve()
        self.addCleanup(shutil.rmtree, bin_dir, True)
        shim = bin_dir / "openproof"
        shim.write_text(
            "#!/bin/sh\nexec \"{}\" \"{}\" \"$@\"\n".format(
                sys.executable, REPO_ROOT / "run.py"),
            encoding="utf-8",
        )
        shim.chmod(0o755)

        env = os.environ.copy()
        env["PATH"] = _msys_path(bin_dir) + os.pathsep + env.get("PATH", "")
        env["PYTHONPATH"] = os.pathsep.join(
            [str(REPO_ROOT), env.get("PYTHONPATH", "")])

        def commit(message):
            return subprocess.run(
                ["git", "-C", str(repo), "commit", "-m", message],
                capture_output=True, text=True, env=env, timeout=120,
            )

        (repo / "src" / "leak.py").write_text(f'AWS_KEY = "{AWS}"\n',
                                               encoding="utf-8")
        _git(repo, "add", "-A")
        blocked = commit("secret should be rejected")
        self.assertEqual(blocked.returncode, 1, blocked.stdout + blocked.stderr)
        self.assertIn("BLOCK", blocked.stdout + blocked.stderr)
        self.assertNotIn(AWS, blocked.stdout + blocked.stderr)

        # Keep the hook installed; remove only the offending file.
        (repo / "src" / "leak.py").unlink()
        (repo / "src" / "app.py").write_text("value = 9 + 9\n", encoding="utf-8")
        _git(repo, "add", "-A")
        allowed = commit("clean change should pass")
        self.assertEqual(allowed.returncode, 0, allowed.stdout + allowed.stderr)
        self.assertIn("clean change should pass", _git(repo, "log", "-1", "--pretty=%s"))


class TestNoArgumentRegression(unittest.TestCase):
    def test_no_arguments_still_prints_help_and_exits_zero(self):
        rc, out, _err = run_cli([])
        self.assertEqual(rc, 0)
        self.assertIn("usage: openproof", out)
        self.assertIn("install-hook", out)
        self.assertIn("hook", out)

    def test_hook_defaults_to_current_directory(self):
        args = build_parser().parse_args(["hook"])
        self.assertEqual(args.command, "hook")
        self.assertEqual(args.repo, ".")
        self.assertEqual(args.fail_on, ec.DEFAULT_FAIL_ON)


if __name__ == "__main__":
    unittest.main()
