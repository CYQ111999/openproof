"""Report-write reliability tests for 0.1.0-rc1.

The defect this module locks down: ``write_reports`` called ``Path.write_text``
twice, straight onto the two final files. If the Markdown write failed, the
directory kept a *new* JSON beside an *old* Markdown, and the CLI printed
``Report generated:`` and exited ``2`` (a usage error) -- or ``0``.

Every test here drives real code: real temp directories, real ``os.replace``
unless a failure is being injected, and the real CLI entry point. The only
mocks are deliberate fault injections, and each one is named after the fault it
simulates.
"""

from __future__ import annotations

import io
import json
import os
import shutil
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from openproof import exit_codes as ec
from openproof import report_io
from openproof import secrets_scanner as ss
from openproof.cli import main
from openproof.models import (
    CheckResult, CheckStatus, Finding, RiskAssessment, RiskLevel, ScanResult,
    Severity, ToolInfo,
)
from openproof.report_generator import write_reports
from openproof.report_io import ReportWriteError, write_text_files

CRITICAL_KEY = "AKIAZZ7Q2XK9MN4PQTUV"

JSON_NAME = "openproof-report.json"
MD_NAME = "openproof-report.md"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def sample_result(project_path="<tmp>"):
    return ScanResult(
        project_path=project_path,
        scan_time="2026-12-10T00:00:00+00:00",
        checks={
            "secrets": CheckResult(
                key="secrets", title="Secret Detection", status=CheckStatus.FAIL,
                tool=ToolInfo(name="gitleaks", version="8.0", available=True),
                summary="1 potential secret(s) in 1 file(s) (1 high/critical)",
                findings=[Finding(tool="gitleaks", category="aws", severity=Severity.CRITICAL,
                                  message="AWS access key", file="src/a.py", line=5,
                                  evidence="AKIA…LE (len=20)")],
            ),
            "static": CheckResult(
                key="static", title="Static Analysis", status=CheckStatus.SKIPPED,
                tool=ToolInfo(name="ruff", available=False, note="not installed"),
                summary="no tool",
            ),
        },
        risk=RiskAssessment(overall=RiskLevel.CRITICAL, executed=1, total=4,
                            coverage_percent=25.0,
                            skipped_keys=["static", "dependencies", "tests"]),
    )


def builtin_detector_only():
    """Force the built-in regex detector so results do not depend on gitleaks."""
    return mock.patch.object(ss, "find_tool", return_value=None)


def failing_replace(failing_names, errno_code=13):
    """os.replace that refuses specific target basenames, delegates the rest."""
    real_replace = os.replace
    names = set(failing_names)

    def _replace(src, dst):
        if Path(dst).name in names:
            raise PermissionError(errno_code, "Permission denied")
        return real_replace(src, dst)

    return _replace


def sequenced_replace(failing_calls, errno_code=13):
    """os.replace that fails on the Nth call only (1-based).

    Needed for the "rollback also fails" case: the JSON commit must succeed, the
    Markdown commit must fail, and then the JSON restore must fail too. A
    name-based fault cannot express that, because the restore targets the very
    name that just succeeded.
    """
    real_replace = os.replace
    calls = {"n": 0}

    def _replace(src, dst):
        calls["n"] += 1
        if calls["n"] in failing_calls:
            raise PermissionError(errno_code, "Permission denied")
        return real_replace(src, dst)

    return _replace


def temp_files_in(directory: Path):
    return sorted(p.name for p in directory.iterdir()
                  if p.name.startswith(report_io.TEMP_PREFIX))


def run_cli(argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        rc = main(argv)
    return rc, out.getvalue(), err.getvalue()


class _Base(unittest.TestCase):
    def _dir(self, prefix="op-report-"):
        d = Path(tempfile.mkdtemp(prefix=prefix)).resolve()
        self.addCleanup(shutil.rmtree, d, True)
        return d

    def _project(self, filename="app.py", content="x = 1\n"):
        root = self._dir()
        (root / filename).write_text(content, encoding="utf-8")
        return root

    def _assert_clean(self, directory: Path):
        leftovers = temp_files_in(directory)
        self.assertEqual(leftovers, [],
                         f"temporary files were left behind: {leftovers}")


# ---------------------------------------------------------------------------
# 1. Normal writes
# ---------------------------------------------------------------------------

class TestSuccessfulWrite(_Base):
    def test_json_written_and_parses(self):
        out = self._dir()
        write_reports(sample_result(), str(out))
        data = json.loads((out / JSON_NAME).read_text(encoding="utf-8"))
        self.assertEqual(data["schema_version"], "1.0")
        self.assertEqual(data["checks"]["secrets"]["status"], "FAIL")
        self.assertEqual(data["risk"]["overall"], "CRITICAL")

    def test_markdown_written_with_all_sections(self):
        out = self._dir()
        write_reports(sample_result(), str(out))
        md = (out / MD_NAME).read_text(encoding="utf-8")
        for n in range(1, 14):
            self.assertIn(f"## {n}.", md)
        self.assertIn("CRITICAL", md)

    def test_json_ends_with_a_newline(self):
        # A file that ends mid-line is the classic truncation symptom; the
        # writer must always emit the trailing newline it rendered.
        out = self._dir()
        write_reports(sample_result(), str(out))
        raw = (out / JSON_NAME).read_bytes()
        self.assertTrue(raw.endswith(b"\n"))

    def test_return_value_is_markdown_first_then_json(self):
        # Public API order, relied on by tests and callers: do not reorder.
        out = self._dir()
        written = write_reports(sample_result(), str(out))
        self.assertEqual([p.name for p in written], [MD_NAME, JSON_NAME])

    def test_no_temp_files_left_after_success(self):
        out = self._dir()
        write_reports(sample_result(), str(out))
        self._assert_clean(out)
        self.assertEqual(sorted(p.name for p in out.iterdir()),
                         sorted([JSON_NAME, MD_NAME]))

    def test_creates_a_missing_nested_directory(self):
        # "目标目录不存在" must be created, not treated as a failure.
        out = self._dir() / "a" / "b" / "reports"
        self.assertFalse(out.exists())
        write_reports(sample_result(), str(out))
        self.assertTrue((out / JSON_NAME).is_file())
        self.assertTrue((out / MD_NAME).is_file())

    def test_second_run_replaces_both_files_completely(self):
        out = self._dir()
        write_reports(sample_result(), str(out))
        first_md = (out / MD_NAME).read_text(encoding="utf-8")

        second = sample_result(project_path="<other>")
        second.checks["secrets"].findings.clear()
        second.checks["secrets"].status = CheckStatus.PASS
        second.checks["secrets"].summary = "no secrets"
        second.risk = RiskAssessment(overall=RiskLevel.LOW, executed=1, total=4,
                                     coverage_percent=25.0, skipped_keys=[])
        write_reports(second, str(out))

        new_md = (out / MD_NAME).read_text(encoding="utf-8")
        self.assertNotEqual(first_md, new_md)
        self.assertNotIn("CRITICAL", new_md)
        data = json.loads((out / JSON_NAME).read_text(encoding="utf-8"))
        self.assertEqual(data["checks"]["secrets"]["findings"], [])
        self._assert_clean(out)

    def test_unrelated_files_in_the_output_directory_survive(self):
        out = self._dir()
        (out / "notes.txt").write_text("mine", encoding="utf-8")
        (out / "keep.json").write_text('{"mine": true}', encoding="utf-8")
        write_reports(sample_result(), str(out))
        self.assertEqual((out / "notes.txt").read_text(encoding="utf-8"), "mine")
        self.assertEqual((out / "keep.json").read_text(encoding="utf-8"),
                         '{"mine": true}')

    def test_empty_file_list_is_a_no_op(self):
        self.assertEqual(write_text_files([]), [])


# ---------------------------------------------------------------------------
# 2. Staging failures (temporary file cannot be created / written)
# ---------------------------------------------------------------------------

class TestStagingFailure(_Base):
    def test_temp_file_creation_failure_raises_report_write_error(self):
        out = self._dir()
        boom = mock.Mock(side_effect=PermissionError(13, "Permission denied"))
        fake = SimpleNamespace(mkstemp=boom)
        with mock.patch.object(report_io, "tempfile", fake):
            with self.assertRaises(ReportWriteError) as ctx:
                write_reports(sample_result(), str(out))
        self.assertIn("temporary file", ctx.exception.reason)
        self.assertEqual(ctx.exception.path.name, JSON_NAME)

    def test_targets_untouched_when_staging_fails(self):
        out = self._dir()
        (out / JSON_NAME).write_text('{"old": "json"}', encoding="utf-8")
        (out / MD_NAME).write_text("OLD MARKDOWN", encoding="utf-8")
        fake = SimpleNamespace(mkstemp=mock.Mock(side_effect=OSError(28, "No space left")))
        with mock.patch.object(report_io, "tempfile", fake):
            with self.assertRaises(ReportWriteError):
                write_reports(sample_result(), str(out))
        self.assertEqual((out / JSON_NAME).read_text(encoding="utf-8"),
                         '{"old": "json"}')
        self.assertEqual((out / MD_NAME).read_text(encoding="utf-8"), "OLD MARKDOWN")
        self._assert_clean(out)

    def test_fsync_failure_is_reported_and_temp_removed(self):
        # Disk-full typically surfaces at flush/fsync, not at open().
        out = self._dir()
        with mock.patch.object(report_io.os, "fsync",
                               side_effect=OSError(28, "No space left on device")):
            with self.assertRaises(ReportWriteError) as ctx:
                write_reports(sample_result(), str(out))
        self.assertIn("disk may be full", ctx.exception.reason)
        self.assertFalse((out / JSON_NAME).exists())
        self.assertFalse((out / MD_NAME).exists())
        self._assert_clean(out)

    @unittest.skipUnless(os.name == "posix", "POSIX directory permissions")
    def test_read_only_directory_is_a_report_write_error(self):
        out = self._dir()
        os.chmod(out, 0o555)
        self.addCleanup(os.chmod, out, 0o755)
        with self.assertRaises(ReportWriteError):
            write_reports(sample_result(), str(out))


# ---------------------------------------------------------------------------
# 3. Commit failures (the target cannot be replaced)
# ---------------------------------------------------------------------------

class TestCommitFailure(_Base):
    def test_json_commit_failure_leaves_the_directory_unchanged(self):
        out = self._dir()
        (out / JSON_NAME).write_text('{"old": "json"}', encoding="utf-8")
        (out / MD_NAME).write_text("OLD MARKDOWN", encoding="utf-8")
        with mock.patch.object(report_io.os, "replace", failing_replace([JSON_NAME])):
            with self.assertRaises(ReportWriteError) as ctx:
                write_reports(sample_result(), str(out))
        self.assertEqual(ctx.exception.path.name, JSON_NAME)
        self.assertEqual((out / JSON_NAME).read_text(encoding="utf-8"),
                         '{"old": "json"}')
        self.assertEqual((out / MD_NAME).read_text(encoding="utf-8"), "OLD MARKDOWN")
        self._assert_clean(out)

    def test_markdown_commit_failure_rolls_the_json_back(self):
        # The core scenario: JSON already replaced, Markdown fails. The pair
        # must not end up describing two different runs.
        out = self._dir()
        (out / JSON_NAME).write_text('{"run": "previous"}', encoding="utf-8")
        (out / MD_NAME).write_text("PREVIOUS MARKDOWN", encoding="utf-8")
        with mock.patch.object(report_io.os, "replace", failing_replace([MD_NAME])):
            with self.assertRaises(ReportWriteError) as ctx:
                write_reports(sample_result(), str(out))
        self.assertEqual(ctx.exception.path.name, MD_NAME)
        self.assertEqual((out / JSON_NAME).read_text(encoding="utf-8"),
                         '{"run": "previous"}')
        self.assertEqual((out / MD_NAME).read_text(encoding="utf-8"),
                         "PREVIOUS MARKDOWN")
        self._assert_clean(out)

    def test_markdown_commit_failure_removes_a_json_that_did_not_exist_before(self):
        out = self._dir()
        with mock.patch.object(report_io.os, "replace", failing_replace([MD_NAME])):
            with self.assertRaises(ReportWriteError):
                write_reports(sample_result(), str(out))
        self.assertFalse((out / JSON_NAME).exists())
        self.assertFalse((out / MD_NAME).exists())
        self._assert_clean(out)

    def test_old_report_is_never_truncated(self):
        # Requirement: a failure must not leave half a report where a valid one
        # used to be. The old bytes must survive byte-for-byte.
        out = self._dir()
        old = "# Previous report\n" + ("filler line\n" * 5000)
        (out / MD_NAME).write_text(old, encoding="utf-8")
        with mock.patch.object(report_io.os, "replace", failing_replace([MD_NAME])):
            with self.assertRaises(ReportWriteError):
                write_reports(sample_result(), str(out))
        self.assertEqual((out / MD_NAME).read_text(encoding="utf-8"), old)

    def test_rollback_failure_is_reported_not_hidden(self):
        out = self._dir()
        (out / JSON_NAME).write_text('{"run": "previous"}', encoding="utf-8")
        (out / MD_NAME).write_text("PREVIOUS", encoding="utf-8")
        # call 1 = JSON commit (succeeds), call 2 = Markdown commit (fails),
        # call 3 = JSON restore during rollback (fails too).
        with mock.patch.object(report_io.os, "replace",
                               sequenced_replace({2, 3})):
            with self.assertRaises(ReportWriteError) as ctx:
                write_reports(sample_result(), str(out))
        self.assertIn("Rolling back", ctx.exception.reason)
        self.assertIn("re-run the scan", ctx.exception.reason)
        self.assertIn(JSON_NAME, ctx.exception.reason)
        self._assert_clean(out)

    def test_error_message_names_the_failing_file_and_a_likely_cause(self):
        out = self._dir()
        with mock.patch.object(report_io.os, "replace", failing_replace([MD_NAME])):
            with self.assertRaises(ReportWriteError) as ctx:
                write_reports(sample_result(), str(out))
        reason = ctx.exception.reason
        self.assertIn(MD_NAME, reason)
        self.assertIn("open in another program", reason)

    def test_report_write_error_is_still_an_oserror(self):
        # Backward compatibility: existing callers catch OSError.
        self.assertTrue(issubclass(ReportWriteError, OSError))
        out = self._dir()
        with mock.patch.object(report_io.os, "replace", failing_replace([MD_NAME])):
            with self.assertRaises(OSError):
                write_reports(sample_result(), str(out))

    def test_error_reason_contains_no_absolute_path(self):
        # The reports redact local paths; the error message must not undo that
        # by echoing the OS error, which embeds both full paths.
        out = self._dir()
        with mock.patch.object(report_io.os, "replace", failing_replace([MD_NAME])):
            with self.assertRaises(ReportWriteError) as ctx:
                write_reports(sample_result(), str(out))
        self.assertNotIn(str(out), ctx.exception.reason)
        self.assertNotIn(str(out.parent), ctx.exception.reason)

    def test_describe_keeps_errno_and_system_text_but_drops_paths(self):
        exc = PermissionError(13, "Permission denied", r"C:\Users\someone\secret.md")
        text = report_io.describe_os_error(exc)
        self.assertIn("errno 13", text)
        self.assertIn("Permission denied", text)
        self.assertNotIn("someone", text)
        self.assertNotIn("secret.md", text)


# ---------------------------------------------------------------------------
# 4. Occupied target file
# ---------------------------------------------------------------------------

class TestOccupiedTarget(_Base):
    @unittest.skipUnless(os.name == "nt", "Windows sharing violation")
    def test_open_report_file_cannot_be_replaced(self):
        out = self._dir()
        write_reports(sample_result(), str(out))
        with open(out / MD_NAME, "r", encoding="utf-8") as handle:
            handle.read(1)  # keep the handle open: no FILE_SHARE_DELETE
            with self.assertRaises(ReportWriteError) as ctx:
                write_reports(sample_result(), str(out))
        self.assertEqual(ctx.exception.path.name, MD_NAME)
        self._assert_clean(out)
        # The old report is still a complete, readable file.
        self.assertIn("# OpenProof Audit Report",
                      (out / MD_NAME).read_text(encoding="utf-8"))

    def test_sharing_violation_is_wrapped_with_advice(self):
        # Portable version of the same failure, so the message is tested
        # everywhere even though the OS behaviour is Windows-specific.
        out = self._dir()
        with mock.patch.object(report_io.os, "replace",
                               side_effect=PermissionError(32, "The process cannot "
                                                           "access the file")):
            with self.assertRaises(ReportWriteError) as ctx:
                write_reports(sample_result(), str(out))
        self.assertIn("open in another program", ctx.exception.reason)


# ---------------------------------------------------------------------------
# 5. The output path is the wrong kind of thing
# ---------------------------------------------------------------------------

class TestBadOutputPath(_Base):
    def test_existing_file_as_output_keeps_the_notadirectoryerror_contract(self):
        out = self._dir()
        blocker = out / "reports"
        blocker.write_text("not a dir", encoding="utf-8")
        with self.assertRaises(NotADirectoryError):
            write_reports(sample_result(), str(blocker))

    def test_parent_that_is_a_file_is_a_report_write_error(self):
        out = self._dir()
        blocker = out / "reports"
        blocker.write_text("not a dir", encoding="utf-8")
        with self.assertRaises(ReportWriteError) as ctx:
            write_reports(sample_result(), str(blocker / "nested"))
        self.assertIn("could not create the report directory", ctx.exception.reason)


# ---------------------------------------------------------------------------
# 6. CLI: exit code, honest output, no false success
# ---------------------------------------------------------------------------

class TestCliReportFailure(_Base):
    def test_exit_code_is_five_not_two_and_not_zero(self):
        root = self._project()
        out = root / "reports"
        out.mkdir()
        with mock.patch.object(report_io.os, "replace", failing_replace([MD_NAME])):
            rc, _, err = run_cli(["scan", str(root), "--output", str(out)])
        self.assertEqual(rc, ec.REPORT_FAILED)
        self.assertEqual(rc, 5)
        self.assertNotEqual(rc, ec.USAGE)   # the arguments were fine
        self.assertNotEqual(rc, ec.OK)
        self.assertIn("reports NOT written", err)

    def test_never_prints_report_generated(self):
        root = self._project()
        out = root / "reports"
        out.mkdir()
        with mock.patch.object(report_io.os, "replace", failing_replace([MD_NAME])):
            rc, out_text, err = run_cli(["scan", str(root), "--output", str(out)])
        self.assertEqual(rc, ec.REPORT_FAILED)
        self.assertNotIn("Report generated", out_text)
        self.assertNotIn("Report generated", err)
        self.assertIn("error:", err)

    def test_stderr_names_the_target_and_the_exit_code_meaning(self):
        root = self._project()
        out = root / "reports"
        out.mkdir()
        with mock.patch.object(report_io.os, "replace", failing_replace([MD_NAME])):
            _, _, err = run_cli(["scan", str(root), "--output", str(out)])
        self.assertIn("target:", err)
        self.assertIn(MD_NAME, err)
        self.assertIn("exit 5", err)

    def test_report_failure_outranks_the_findings_gate_but_still_reports_it(self):
        root = self._project(content=f'AWS_KEY = "{CRITICAL_KEY}"\n')
        out = root / "reports"
        out.mkdir()
        with builtin_detector_only(), \
                mock.patch.object(report_io.os, "replace", failing_replace([MD_NAME])):
            rc, out_text, err = run_cli(["scan", str(root), "--output", str(out)])
        self.assertEqual(rc, ec.REPORT_FAILED)
        # The finding is not lost: the gate verdict is still printed.
        self.assertIn("Gate:", out_text)
        self.assertIn("BLOCK", out_text)
        self.assertIn("exit 5", err)

    def test_json_mode_stdout_stays_valid_json_on_failure(self):
        root = self._project()
        out = root / "reports"
        out.mkdir()
        with mock.patch.object(report_io.os, "replace", failing_replace([MD_NAME])):
            rc, out_text, err = run_cli(["scan", str(root), "--output", str(out),
                                        "--format", "json"])
        self.assertEqual(rc, ec.REPORT_FAILED)
        data = json.loads(out_text)  # a single document, nothing appended
        self.assertIn("checks", data)
        self.assertIn("reports NOT written", err)

    def test_no_report_flag_is_unaffected(self):
        root = self._project(content=f'AWS_KEY = "{CRITICAL_KEY}"\n')
        with builtin_detector_only():
            rc, out_text, err = run_cli(["scan", str(root), "--no-report",
                                        "--output", str(root / "reports")])
        self.assertEqual(rc, ec.FINDINGS)      # findings gate, not a write error
        self.assertNotIn("reports NOT written", err)
        self.assertFalse((root / "reports").exists())

    def test_failure_leaves_no_temp_files_in_the_output_directory(self):
        root = self._project()
        out = root / "reports"
        out.mkdir()
        with mock.patch.object(report_io.os, "replace", failing_replace([MD_NAME])):
            run_cli(["scan", str(root), "--output", str(out)])
        self._assert_clean(out)
        self.assertEqual(list(out.iterdir()), [])

    def test_successful_cli_run_still_says_report_generated(self):
        # Guard against "fixing" the false success by removing the true one.
        root = self._project()
        out = root / "reports"
        rc, out_text, _ = run_cli(["scan", str(root), "--output", str(out)])
        self.assertEqual(rc, ec.OK)
        self.assertIn("Report generated:", out_text)
        self.assertTrue((out / JSON_NAME).is_file())
        self.assertTrue((out / MD_NAME).is_file())


# ---------------------------------------------------------------------------
# 7. Privacy is unaffected by any of this
# ---------------------------------------------------------------------------

class TestPrivacyUnaffected(_Base):
    def test_written_reports_never_contain_the_raw_key(self):
        root = self._project(content=f'AWS_KEY = "{CRITICAL_KEY}"\n')
        out = root / "reports"
        with builtin_detector_only():
            rc, _, _ = run_cli(["scan", str(root), "--output", str(out)])
        self.assertEqual(rc, ec.FINDINGS)
        for name in (JSON_NAME, MD_NAME):
            text = (out / name).read_text(encoding="utf-8")
            self.assertNotIn(CRITICAL_KEY, text, f"{name} leaked the raw key")

    def test_default_report_has_no_absolute_path(self):
        root = self._project()
        out = root / "reports"
        with builtin_detector_only():
            run_cli(["scan", str(root), "--output", str(out)])
        text = (out / JSON_NAME).read_text(encoding="utf-8")
        self.assertNotIn(str(root).replace("\\", "\\\\"), text)

    def test_include_path_still_opt_in(self):
        root = self._project()
        out = root / "reports"
        with builtin_detector_only():
            run_cli(["scan", str(root), "--output", str(out), "--include-path"])
        data = json.loads((out / JSON_NAME).read_text(encoding="utf-8"))
        self.assertEqual(Path(data["project_path"]), root)

    def test_redaction_happens_before_a_failed_write_too(self):
        # stdout in JSON mode must not leak the key even when the disk write
        # failed -- the redaction is applied to the result, not to the file.
        root = self._project(content=f'AWS_KEY = "{CRITICAL_KEY}"\n')
        out = root / "reports"
        out.mkdir()
        with builtin_detector_only(), \
                mock.patch.object(report_io.os, "replace", failing_replace([MD_NAME])):
            _, out_text, err = run_cli(["scan", str(root), "--output", str(out),
                                        "--format", "json"])
        self.assertNotIn(CRITICAL_KEY, out_text)
        self.assertNotIn(CRITICAL_KEY, err)


# ---------------------------------------------------------------------------
# 8. The documented limit is actually documented
# ---------------------------------------------------------------------------

class TestLimitIsDocumented(unittest.TestCase):
    def test_readme_states_that_the_pair_is_not_atomic(self):
        root = Path(__file__).resolve().parent.parent
        readme = (root / "README.md").read_text(encoding="utf-8").lower()
        self.assertIn("atomic", readme)
        self.assertIn("two", readme)

    def test_review_document_exists_and_records_the_limit(self):
        root = Path(__file__).resolve().parent.parent
        doc = root / "docs" / "FINAL-REPORT-WRITE-REVIEW.md"
        self.assertTrue(doc.is_file(), "the review document is missing")
        text = doc.read_text(encoding="utf-8").lower()
        self.assertIn("atomic", text)
        self.assertIn("not a transaction", text)


if __name__ == "__main__":
    unittest.main()
