"""pytest's exit codes are not a binary pass/fail.

A brand-new Python project has a ``pyproject.toml`` and no tests yet. pytest
exits ``5`` ("no tests collected"), which used to be reported as ``FAIL`` and
then turned into process exit ``4`` ("cannot confirm safety") by the gate. These
tests pin the mapping:

    0 -> PASS      1 -> FAIL      5 -> SKIPPED      2/3/4 -> ERROR

and make sure the mapping is only applied to pytest, never to npm/go.
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from openproof import test_runner as tr
from openproof.models import CheckStatus


def _project(with_tests_dir: bool = True) -> tempfile.TemporaryDirectory:
    tmp = tempfile.TemporaryDirectory()
    root = Path(tmp.name)
    (root / "app.py").write_text("x = 1\n", encoding="utf-8")
    if with_tests_dir:
        (root / "tests").mkdir()
    return tmp


def _scan(rc: int, out: str, tool: str = "pytest"):
    """Run tr.scan with a fake toolchain returning ``rc``/``out``."""
    tmp = _project()
    try:
        with mock.patch.object(tr, "find_tool",
                               side_effect=lambda n: tool if n == "pytest" else None), \
                mock.patch.object(tr, "run_command", return_value=(rc, out, False)):
            return tr.scan(tmp.name)
    finally:
        tmp.cleanup()


class TestPytestExitCodeMapping(unittest.TestCase):
    def test_zero_is_pass(self):
        r = _scan(0, "3 passed in 0.12s")
        self.assertEqual(r.status, CheckStatus.PASS)
        self.assertEqual(r.metrics["passed"], 3)

    def test_one_is_fail_with_findings(self):
        r = _scan(1, "FAILED tests/test_x.py::test_x - AssertionError\n1 failed, 2 passed")
        self.assertEqual(r.status, CheckStatus.FAIL)
        self.assertTrue(r.findings)
        self.assertEqual(r.findings[0].severity.value, "HIGH")

    def test_five_no_tests_collected_is_skipped_not_fail(self):
        r = _scan(5, "no tests ran in 0.01s")
        self.assertEqual(r.status, CheckStatus.SKIPPED)
        self.assertIn("collected no tests", r.summary)
        # A skipped check must never be described as a pass.
        self.assertNotIn("passed", r.summary)

    def test_interrupted_is_error(self):
        r = _scan(2, "!!!!!!!!!!!! KeyboardInterrupt !!!!!!!!!!!!")
        self.assertEqual(r.status, CheckStatus.ERROR)
        self.assertIn("could not complete", r.summary)

    def test_internal_and_usage_errors_are_error(self):
        for rc in (3, 4):
            with self.subTest(rc=rc):
                self.assertEqual(_scan(rc, "boom").status, CheckStatus.ERROR)

    def test_mapping_does_not_leak_to_other_runners(self):
        # `npm test` may legitimately exit 5 for its own reasons; only pytest
        # has the documented "5 = nothing collected" meaning.
        tmp = tempfile.TemporaryDirectory()
        try:
            root = Path(tmp.name)
            (root / "package.json").write_text(
                '{"scripts": {"test": "node --test"}}', encoding="utf-8")
            with mock.patch.object(tr, "find_tool",
                                   side_effect=lambda n: n if n == "npm" else None), \
                    mock.patch.object(tr, "run_command", return_value=(5, "npm err", False)):
                r = tr.scan(str(root))
        finally:
            tmp.cleanup()
        self.assertEqual(r.status, CheckStatus.FAIL)
        self.assertNotIn("collected no tests", r.summary)


if __name__ == "__main__":
    unittest.main()
