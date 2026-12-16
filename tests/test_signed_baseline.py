"""Signed baseline (new-findings-only) end-to-end tests.

Every case scans a real temporary project with the built-in secret detector.
No Finding object is hand-built and no fake finding is injected into the CLI.

The credential-looking literals are assembled at runtime so this test file does
not trip OpenProof's own secret scan.
"""

from __future__ import annotations

import io
import json
import shutil
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from openproof import exit_codes as ec
from openproof import secrets_scanner as ss
from openproof import signed_baseline as sb
from openproof.baseline import line_digest
from openproof.cli import main
from openproof.report_io import ReportWriteError

AWS_A = "AKIA" + "ABCDEFGHIJKLMNOP"
AWS_B = "AKIA" + "QRSTUVWXYZABCDEF"
GH = "ghp_" + "A" * 36
LINE_A = f'AWS_KEY = "{AWS_A}"'
LINE_B = f'AWS_KEY = "{AWS_B}"'


def builtin_detector_only():
    return mock.patch.object(ss, "find_tool", return_value=None)


def run_cli(argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        try:
            rc = main(argv)
        except SystemExit as exc:  # argparse usage errors keep their exit code
            rc = int(exc.code or 0)
    return rc, out.getvalue(), err.getvalue()


def report_findings(report: dict):
    rows = []
    for check in report.get("checks", {}).values():
        rows.extend(check.get("findings", []))
    return rows


class _Base(unittest.TestCase):
    def _dir(self, prefix="op-baseline-"):
        root = Path(tempfile.mkdtemp(prefix=prefix)).resolve()
        self.addCleanup(shutil.rmtree, root, True)
        return root

    def _project(self, lines=()):
        root = self._dir("op-baseline-project-")
        src = root / "src"
        src.mkdir()
        (src / "app.py").write_text("\n".join(lines) + "\n", encoding="utf-8")
        return root

    def scan(self, project, *extra):
        argv = ["scan", str(project), "--fail-on", "critical", *extra]
        with builtin_detector_only():
            return run_cli(argv)

    def report(self, out_dir):
        return json.loads(
            (Path(out_dir) / "openproof-report.json").read_text(encoding="utf-8")
        )


class TestSignedBaselineWrite(_Base):
    def test_first_scan_writes_sealed_baseline_of_real_findings(self):
        project = self._project([LINE_A, f'TOKEN = "{GH}"'])
        home = self._dir("op-baseline-home-")
        baseline = home / "baseline.json"
        out = home / "reports"

        rc, stdout, stderr = self.scan(
            project, "--baseline", str(baseline), "--output", str(out))
        self.assertEqual(rc, ec.FINDINGS, stderr)
        self.assertIn("Baseline written:", stdout)
        self.assertTrue(baseline.is_file())

        document = json.loads(baseline.read_text(encoding="utf-8"))
        self.assertEqual(document["schema"], sb.SCHEMA)
        self.assertEqual(document["version"], sb.VERSION)
        self.assertEqual(document["checksum_algorithm"], "sha256")
        self.assertEqual(document["checksum"], sb.checksum_for(document))
        self.assertEqual(sb.load_baseline(baseline), document)
        self.assertEqual(len(document["findings"]), 2)
        for row in document["findings"]:
            self.assertTrue(row["id"].startswith("sha256:"))
            self.assertIn("rule", row)
            self.assertEqual(row["severity"], "CRITICAL")
            self.assertEqual(row["file"], "src/app.py")
            self.assertIsInstance(row["line"], int)
            self.assertTrue(row["content_sha256"].startswith("sha256:"))
        aws_row = next(r for r in document["findings"] if r["rule"] == "aws_access_key")
        self.assertEqual(aws_row["content_sha256"], line_digest(LINE_A))

        raw = baseline.read_text(encoding="utf-8")
        self.assertNotIn(AWS_A, raw)
        self.assertNotIn(GH, raw)
        self.assertNotIn(str(project), raw)
        self.assertNotIn(str(home), raw)

    def test_clean_scan_writes_empty_sealed_baseline(self):
        project = self._project(["value = 1 + 1"])
        home = self._dir("op-baseline-clean-home-")
        baseline = home / "baseline.json"

        rc, _, stderr = self.scan(
            project, "--baseline", str(baseline), "--output", str(home / "reports"))
        self.assertEqual(rc, ec.OK, stderr)
        document = sb.load_baseline(baseline)
        self.assertEqual(document["findings"], [])

    def test_baseline_write_failure_is_exit_5_without_a_partial_file(self):
        project = self._project([LINE_A])
        home = self._dir("op-baseline-fail-home-")
        baseline = home / "baseline.json"

        def fail(*_args, **_kwargs):
            raise ReportWriteError("simulated disk failure")

        with mock.patch.object(sb, "write_text_files", side_effect=fail):
            rc, _, stderr = self.scan(
                project, "--baseline", str(baseline), "--output", str(home / "reports"))
        self.assertEqual(rc, ec.REPORT_FAILED)
        self.assertIn("baseline NOT written", stderr)
        self.assertFalse(baseline.exists())


class TestSignedBaselineSince(_Base):
    def _snapshot(self, project, home):
        baseline = home / "baseline.json"
        rc, _, stderr = self.scan(
            project, "--baseline", str(baseline), "--output", str(home / "first"))
        self.assertEqual(rc, ec.FINDINGS, stderr)
        return baseline

    def test_unchanged_scan_has_no_new_findings_and_does_not_block(self):
        project = self._project([LINE_A, f'TOKEN = "{GH}"'])
        home = self._dir("op-baseline-since-home-")
        baseline = self._snapshot(project, home)

        rc, stdout, stderr = self.scan(
            project, "--since-baseline", str(baseline),
            "--output", str(home / "second"))
        self.assertEqual(rc, ec.OK, stderr)
        self.assertIn("known 2, new 0", stdout)
        report = self.report(home / "second")
        secrets = report["checks"]["secrets"]
        self.assertEqual(secrets["status"], "PASS")
        self.assertEqual(report_findings(report), [])
        known = secrets["metrics"]["since_baseline_known_findings"]
        self.assertEqual(len(known), 2)
        self.assertTrue(all(row["status"] == "known" for row in known))
        self.assertEqual(secrets["metrics"]["since_baseline_new_ids"], [])

    def test_new_finding_is_detected_and_blocks_while_known_stays_visible(self):
        project = self._project([LINE_A])
        home = self._dir("op-baseline-new-home-")
        baseline = self._snapshot(project, home)
        (project / "src" / "app.py").write_text(
            LINE_A + "\n" + LINE_B + "\n", encoding="utf-8")

        rc, stdout, stderr = self.scan(
            project, "--since-baseline", str(baseline),
            "--output", str(home / "third"))
        self.assertEqual(rc, ec.FINDINGS, stderr)
        self.assertIn("new 1", stdout)
        report = self.report(home / "third")
        secrets = report["checks"]["secrets"]
        self.assertEqual(len(report_findings(report)), 1)
        self.assertEqual(secrets["metrics"]["since_baseline_known_findings"][0]["rule"],
                         "aws_access_key")
        new_ids = secrets["metrics"]["since_baseline_new_ids"]
        self.assertEqual(len(new_ids), 1)
        self.assertNotIn(new_ids[0], sb.known_ids(sb.load_baseline(baseline)))

    def test_editing_the_same_line_creates_a_new_identity(self):
        project = self._project([LINE_A])
        home = self._dir("op-baseline-edit-home-")
        baseline = self._snapshot(project, home)
        (project / "src" / "app.py").write_text(LINE_B + "\n", encoding="utf-8")

        rc, _, stderr = self.scan(
            project, "--since-baseline", str(baseline),
            "--output", str(home / "edited"))
        self.assertEqual(rc, ec.FINDINGS, stderr)
        report = self.report(home / "edited")
        self.assertEqual(len(report_findings(report)), 1)
        self.assertEqual(len(self.report(home / "edited")["checks"]["secrets"]
                             ["metrics"]["since_baseline_known_findings"]), 0)

    def test_tampered_baseline_is_rejected_before_the_scan(self):
        project = self._project([LINE_A])
        home = self._dir("op-baseline-tamper-home-")
        baseline = self._snapshot(project, home)
        document = json.loads(baseline.read_text(encoding="utf-8"))
        document["findings"][0]["rule"] = "tampered"
        baseline.write_text(json.dumps(document), encoding="utf-8")
        out = home / "after-tamper"

        rc, _, stderr = self.scan(
            project, "--since-baseline", str(baseline), "--output", str(out))
        self.assertEqual(rc, ec.REPORT_FAILED)
        self.assertIn("checksum mismatch", stderr)
        self.assertFalse(out.exists())

    def test_missing_baseline_uses_the_same_fail_closed_exit(self):
        project = self._project([LINE_A])
        home = self._dir("op-baseline-missing-home-")
        rc, _, stderr = self.scan(
            project, "--since-baseline", str(home / "nope.json"),
            "--output", str(home / "out"))
        self.assertEqual(rc, ec.REPORT_FAILED)
        self.assertIn("baseline not found", stderr)


class TestSignedBaselinePrivacyAndRegression(_Base):
    def test_include_path_adds_absolute_path_but_never_the_secret(self):
        project = self._project([LINE_A])
        home = self._dir("op-baseline-path-home-")
        default_baseline = home / "default.json"
        with_path = home / "with-path.json"

        rc, _, stderr = self.scan(
            project, "--baseline", str(default_baseline),
            "--output", str(home / "r1"))
        self.assertEqual(rc, ec.FINDINGS, stderr)
        rc, _, stderr = self.scan(
            project, "--baseline", str(with_path), "--include-path",
            "--output", str(home / "r2"))
        self.assertEqual(rc, ec.FINDINGS, stderr)

        private = sb.load_baseline(default_baseline)
        public = sb.load_baseline(with_path)
        self.assertNotIn(str(project), default_baseline.read_text(encoding="utf-8"))
        self.assertNotIn(str(project / "src" / "app.py"),
                         default_baseline.read_text(encoding="utf-8"))
        self.assertEqual(public["findings"][0]["file"],
                         str(project / "src" / "app.py"))
        for raw in (default_baseline.read_text(encoding="utf-8"),
                    with_path.read_text(encoding="utf-8")):
            self.assertNotIn(AWS_A, raw)
        self.assertEqual(private["findings"][0]["id"], public["findings"][0]["id"])
        self.assertEqual(private["findings"][0]["file"], "src/app.py")

    def test_no_baseline_flags_preserves_existing_behavior_and_schema(self):
        project = self._project([LINE_A])
        home = self._dir("op-baseline-regression-home-")
        out = home / "reports"

        rc, _, stderr = self.scan(project, "--output", str(out))
        self.assertEqual(rc, ec.FINDINGS, stderr)
        report = self.report(out)
        self.assertEqual(len(report_findings(report)), 1)
        secrets = report["checks"]["secrets"]
        self.assertNotIn("since_baseline_status", secrets["metrics"])
        self.assertNotIn("since_baseline_known_findings", secrets["metrics"])
        self.assertFalse((home / "baseline.json").exists())

    def test_flags_are_mutually_exclusive_and_directories_are_usage_errors(self):
        project = self._project([LINE_A])
        home = self._dir("op-baseline-usage-home-")
        rc, _, stderr = run_cli([
            "scan", str(project), "--baseline", str(home / "b.json"),
            "--since-baseline", str(home / "b.json")])
        self.assertEqual(rc, ec.USAGE)
        self.assertIn("not allowed with argument", stderr)

        rc, _, stderr = self.scan(
            project, "--baseline", str(home), "--output", str(home / "r1"))
        self.assertEqual(rc, ec.USAGE)
        self.assertIn("baseline output path is a directory", stderr)

        rc, _, stderr = self.scan(
            project, "--since-baseline", str(home), "--output", str(home / "r2"))
        self.assertEqual(rc, ec.USAGE)
        self.assertIn("baseline input path is a directory", stderr)


if __name__ == "__main__":
    unittest.main()
