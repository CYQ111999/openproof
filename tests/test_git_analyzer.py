"""Tests for git change analysis (uses a real temporary git repo)."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from openproof.git_analyzer import analyze, find_repo_root


class TestGitAnalyzer(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self._git(["init", "-q"])
        self._git(["config", "user.email", "t@example.com"])
        self._git(["config", "user.name", "T"])
        (self.root / "README.md").write_text("base\n", encoding="utf-8")
        self._git(["add", "."])
        self._git(["-c", "core.autocrlf=false", "commit", "-qm", "init"])

    def tearDown(self):
        self.tmp.cleanup()

    def _git(self, args):
        return subprocess.run(
            ["git", "-C", str(self.root)] + args,
            capture_output=True, timeout=30,
        )

    def test_detects_added_modified_deleted(self):
        (self.root / "new.py").write_text("x=1\n", encoding="utf-8")
        (self.root / "README.md").write_text("changed\n", encoding="utf-8")
        (self.root / ".gitignore").write_text("x\n", encoding="utf-8")

        changes, tool = analyze(self.root)
        self.assertTrue(changes.is_repo)
        self.assertTrue(tool.available)
        types = {f.path: f.change_type for f in changes.files}
        self.assertIn("new.py", types)
        self.assertEqual(types["new.py"], "added")
        self.assertEqual(types["README.md"], "modified")

    def test_chinese_and_space_paths(self):
        name = "配置 目录/工具 函数.py"
        target = self.root / name
        target.parent.mkdir(exist_ok=True)
        target.write_text("# test\n", encoding="utf-8")
        changes, _ = analyze(self.root)
        paths = [f.path for f in changes.files]
        self.assertIn(name, paths)

    def test_binary_excluded(self):
        (self.root / "blob.bin").write_bytes(b"\x00\x01\x02\xff" * 100)
        changes, _ = analyze(self.root)
        self.assertGreaterEqual(changes.excluded_binary, 1)
        self.assertNotIn("blob.bin", [f.path for f in changes.files if not f.binary])

    def test_not_a_repo(self):
        other = Path(tempfile.mkdtemp())
        changes, tool = analyze(other)
        self.assertFalse(changes.is_repo)
        self.assertTrue(changes.note)

    def test_find_repo_root(self):
        nested = self.root / "a" / "b"
        nested.mkdir(parents=True)
        self.assertEqual(find_repo_root(nested), self.root.resolve())


if __name__ == "__main__":
    unittest.main()
