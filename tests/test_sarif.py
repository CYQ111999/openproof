"""SARIF 2.1.0 output tests.

Every end-to-end test here runs a real scan over a real temporary project with
the built-in secret detector (external tools are forced off so results are
identical on every machine) and compares the SARIF document with the JSON
report written by the same scan. No finding is hand-built for those tests.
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
from unittest import mock

from openproof import exit_codes as ec
from openproof import report_io
from openproof import secrets_scanner as ss
from openproof.cli import main
from openproof.models import (
    CheckResult, CheckStatus, Finding, ScanResult, Severity, ToolInfo,
)
from openproof.report_generator import write_reports, write_sarif
from openproof.sarif import (
    SARIF_SCHEMA, SEVERITY_TO_LEVEL, build_sarif, render_sarif,
)

# Deterministic fixture: several severities, several files, and one rule
# (aws_access_key) hit twice so rule de-duplication is exercised for real.
APP_PY = (
    'AWS_KEY = "AKIAABCDEFGHIJKLMNOP"\n'
    'SLACK_TOKEN = "xoxb-1234567890-abcdefghij"\n'
    'JWT_TOKEN = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.'
    'SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c"\n'
    'PASSWORD = "supersecretvalue123"\n'
)
EXTRA_PY = (
    'OTHER_AWS_KEY = "AKIAQRSTUVWXYZABCDEF"\n'
    'password = "anothersecretvalue789"\n'
)


def builtin_detector_only():
    """Force the built-in regex secret detector (no external gitleaks)."""
    return mock.patch.object(ss, "find_tool", return_value=None)


def run_cli(argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        rc = main(argv)
    return rc, out.getvalue(), err.getvalue()


def failing_replace(failing_names, errno_code=13):
    real_replace = os.replace
    names = set(failing_names)

    def _replace(src, dst):
        if Path(dst).name in names:
            raise PermissionError(errno_code, "Permission denied")
        return real_replace(src, dst)

    return _replace


def temp_files_in(directory: Path):
    return sorted(p.name for p in directory.iterdir()
                  if p.name.startswith(report_io.TEMP_PREFIX))


def json_report_findings(report: dict):
    findings = []
    for check in report.get("checks", {}).values():
        findings.extend(check.get("findings", []))
    return findings


class _Base(unittest.TestCase):
    def _dir(self, prefix="op-sarif-"):
        d = Path(tempfile.mkdtemp(prefix=prefix)).resolve()
        self.addCleanup(shutil.rmtree, d, True)
        return d

    def _fixture_project(self):
        root = self._dir("op-sarif-project-")
        src = root / "src"
        src.mkdir(parents=True)
        (src / "app.py").write_text(APP_PY, encoding="utf-8")
        (src / "extra.py").write_text(EXTRA_PY, encoding="utf-8")
        return root

    def _clean_project(self):
        root = self._dir("op-sarif-clean-")
        (root / "clean.py").write_text("value = 1 + 1\n", encoding="utf-8")
        return root

    def assert_valid_sarif(self, doc: dict):
        self.assertIsInstance(doc, dict)
        self.assertEqual(doc.get("$schema"), SARIF_SCHEMA)
        self.assertEqual(doc.get("version"), "2.1.0")
        runs = doc.get("runs")
        self.assertIsInstance(runs, list)
        self.assertGreaterEqual(len(runs), 1)
        run = runs[0]
        tool = run.get("tool")
        self.assertIsInstance(tool, dict)
        driver = tool.get("driver") if isinstance(tool, dict) else None
        self.assertIsInstance(driver, dict)
        self.assertEqual(driver.get("name"), "OpenProof")
        self.assertTrue(isinstance(driver.get("informationUri"), str)
                        and driver["informationUri"].startswith("http"))
        self.assertTrue(isinstance(driver.get("version"), str)
                        and driver["version"])
        rules = driver.get("rules")
        self.assertIsInstance(rules, list)
        rule_ids = []
        for rule in rules:
            self.assertIsInstance(rule, dict)
            self.assertTrue(isinstance(rule.get("id"), str) and rule["id"])
            desc = rule.get("shortDescription")
            self.assertIsInstance(desc, dict)
            self.assertTrue(isinstance(desc.get("text"), str) and desc["text"])
            rule_ids.append(rule["id"])
        self.assertEqual(len(rule_ids), len(set(rule_ids)), "rules must be unique")
        results = run.get("results")
        self.assertIsInstance(results, list)
        for item in results:
            self.assertIn(item.get("ruleId"), rule_ids)
            self.assertIn(item.get("level"), ("error", "warning", "note"))
            message = item.get("message")
            self.assertIsInstance(message, dict)
            self.assertTrue(isinstance(message.get("text"), str) and message["text"])
            locations = item.get("locations")
            if locations is not None:
                self.assertIsInstance(locations, list)
                self.assertTrue(locations)
                for loc in locations:
                    physical = loc.get("physicalLocation")
                    self.assertIsInstance(physical, dict)
                    artifact = physical.get("artifactLocation")
                    self.assertIsInstance(artifact, dict)
                    self.assertTrue(isinstance(artifact.get("uri"), str)
                                    and artifact["uri"])
                    region = physical.get("region")
                    if region is not None:
                        start = region.get("startLine")
                        self.assertIsInstance(start, int)
                        self.assertNotIsInstance(start, bool)
                        self.assertGreaterEqual(start, 1)


class TestRealScanSARIF(_Base):
    def _scan_fixture(self, extra_args=()):
        root = self._fixture_project()
        out = self._dir("op-sarif-out-")
        sarif_path = out / "openproof.sarif"
        with builtin_detector_only():
            rc, stdout, stderr = run_cli([
                "scan", str(root), "--output", str(out),
                "--sarif", str(sarif_path), "--fail-on", "none", *extra_args,
            ])
        return root, out, sarif_path, rc, stdout, stderr

    def test_real_scan_sarif_structure_is_valid(self):
        root, out, sarif_path, rc, stdout, stderr = self._scan_fixture()
        self.assertEqual(rc, ec.OK, stderr)
        self.assertTrue(sarif_path.is_file())
        doc = json.loads(sarif_path.read_text(encoding="utf-8"))
        self.assert_valid_sarif(doc)
        self.assertEqual(doc["runs"][0]["tool"]["driver"]["name"], "OpenProof")
        self.assertTrue(doc["runs"][0]["tool"]["driver"]["version"])
        self.assertIn("openproof.sarif", stdout)
        self.assertEqual(len(json_report_findings(
            json.loads((out / "openproof-report.json").read_text(encoding="utf-8"))
        )), len(doc["runs"][0]["results"]))

    def test_sarif_results_match_json_report_findings_one_to_one(self):
        root, out, sarif_path, rc, _, _ = self._scan_fixture()
        self.assertEqual(rc, ec.OK)
        report = json.loads((out / "openproof-report.json").read_text(encoding="utf-8"))
        findings = json_report_findings(report)
        self.assertGreaterEqual(len(findings), 6)
        doc = json.loads(sarif_path.read_text(encoding="utf-8"))
        results = doc["runs"][0]["results"]
        self.assertEqual(len(results), len(findings),
                         "SARIF results and JSON report findings diverged")
        for finding, item in zip(findings, results):
            self.assertEqual(item["ruleId"],
                             f"{finding['tool']}/{finding['category']}")
            self.assertEqual(item["level"],
                             SEVERITY_TO_LEVEL[Severity(finding["severity"])])
            self.assertEqual(item["message"]["text"], finding["message"])
            location = item["locations"][0]["physicalLocation"]
            self.assertEqual(location["artifactLocation"]["uri"],
                             finding["file"].replace("\\", "/"))
            self.assertEqual(location["region"]["startLine"], finding["line"])
        # Real fixture produced error + warning, not one flat level.
        levels = {item["level"] for item in results}
        self.assertIn("error", levels)
        self.assertIn("warning", levels)
        severities = {f["severity"] for f in findings}
        self.assertTrue({"CRITICAL", "HIGH", "MEDIUM"}.issubset(severities))

    def test_sarif_covers_fixture_rules_with_deduplication(self):
        root, out, sarif_path, rc, _, _ = self._scan_fixture()
        self.assertEqual(rc, ec.OK)
        report = json.loads((out / "openproof-report.json").read_text(encoding="utf-8"))
        findings = json_report_findings(report)
        aws = [f for f in findings if f["category"] == "aws_access_key"]
        self.assertGreaterEqual(len(aws), 2, "fixture should hit aws rule twice")
        doc = json.loads(sarif_path.read_text(encoding="utf-8"))
        rules = doc["runs"][0]["tool"]["driver"]["rules"]
        ids = [r["id"] for r in rules]
        aws_ids = [i for i in ids if i.endswith("/aws_access_key")]
        self.assertEqual(len(aws_ids), 1, "same rule must be listed once")
        expected_ids = {f"{f['tool']}/{f['category']}" for f in findings}
        self.assertEqual(set(ids), expected_ids)
        self.assertEqual(
            len(doc["runs"][0]["results"]),
            len(findings),
        )

    def test_clean_scan_has_empty_results_and_valid_document(self):
        root = self._clean_project()
        sarif_path = self._dir("op-sarif-clean-out-") / "clean.sarif"
        with builtin_detector_only():
            rc, _, err = run_cli([
                "scan", str(root), "--no-report", "--sarif", str(sarif_path),
                "--fail-on", "none",
            ])
        self.assertEqual(rc, ec.OK, err)
        doc = json.loads(sarif_path.read_text(encoding="utf-8"))
        self.assert_valid_sarif(doc)
        self.assertEqual(doc["runs"][0]["results"], [])
        self.assertEqual(doc["runs"][0]["tool"]["driver"]["rules"], [])

    def test_default_privacy_leaks_no_absolute_path_or_secret(self):
        root, out, sarif_path, rc, _, _ = self._scan_fixture()
        self.assertEqual(rc, ec.OK)
        raw = sarif_path.read_text(encoding="utf-8")
        self.assertNotIn(str(root), raw)
        self.assertNotIn(root.as_posix(), raw)
        self.assertNotIn(str(Path.home()), raw)
        self.assertNotIn(Path.home().as_posix(), raw)
        self.assertNotIn("AKIAABCDEFGHIJKLMNOP", raw)
        self.assertNotIn("AKIAQRSTUVWXYZABCDEF", raw)
        doc = json.loads(raw)
        for item in doc["runs"][0]["results"]:
            uri = item["locations"][0]["physicalLocation"]["artifactLocation"]["uri"]
            self.assertFalse(Path(uri).is_absolute(), uri)
            self.assertNotIn(str(root), uri)

    def test_include_path_emits_full_paths(self):
        root, out, sarif_path, rc, _, _ = self._scan_fixture(
            extra_args=("--include-path",)
        )
        self.assertEqual(rc, ec.OK)
        raw = sarif_path.read_text(encoding="utf-8")
        self.assertIn(root.as_posix(), raw)
        report = json.loads((out / "openproof-report.json").read_text(encoding="utf-8"))
        findings = json_report_findings(report)
        doc = json.loads(raw)
        results = doc["runs"][0]["results"]
        self.assertEqual(len(results), len(findings))
        for finding, item in zip(findings, results):
            uri = item["locations"][0]["physicalLocation"]["artifactLocation"]["uri"]
            self.assertEqual(uri, (root / finding["file"]).as_posix())

    def test_no_sarif_flag_keeps_existing_outputs_unchanged(self):
        root = self._fixture_project()
        out = self._dir("op-sarif-none-")
        with builtin_detector_only():
            rc, stdout, err = run_cli([
                "scan", str(root), "--output", str(out), "--fail-on", "none",
            ])
        self.assertEqual(rc, ec.OK, err)
        self.assertEqual(sorted(p.name for p in out.iterdir()),
                         ["openproof-report.json", "openproof-report.md"])
        self.assertNotIn(".sarif", stdout)
        self.assertIn("Report generated:", stdout)

    def test_no_report_with_sarif_writes_only_sarif(self):
        root = self._fixture_project()
        out = self._dir("op-sarif-only-")
        ignored = self._dir("op-sarif-ignored-") / "output"
        sarif_path = out / "nested" / "deep" / "only.sarif"
        with builtin_detector_only():
            rc, _, err = run_cli([
                "scan", str(root), "--no-report", "--output", str(ignored),
                "--sarif", str(sarif_path), "--fail-on", "none",
            ])
        self.assertEqual(rc, ec.OK, err)
        self.assertTrue(sarif_path.is_file())
        self.assertFalse(ignored.exists())
        self.assertEqual(sorted(p.name for p in out.rglob("*") if p.is_file()),
                         ["only.sarif"])
        doc = json.loads(sarif_path.read_text(encoding="utf-8"))
        self.assert_valid_sarif(doc)
        self.assertGreater(len(doc["runs"][0]["results"]), 0)


class TestSARIFWriteSafety(_Base):
    def test_sarif_path_that_is_a_directory_is_usage_error(self):
        root = self._fixture_project()
        out = self._dir("op-sarif-dir-")
        target_dir = self._dir("op-sarif-target-")
        with builtin_detector_only():
            rc, stdout, err = run_cli([
                "scan", str(root), "--output", str(out),
                "--sarif", str(target_dir), "--fail-on", "none",
            ])
        self.assertEqual(rc, ec.USAGE)
        self.assertIn("SARIF output path is a directory", err)
        self.assertNotIn("Report generated", stdout)
        self.assertEqual(list(out.iterdir()), [])

    def test_sarif_write_failure_rolls_back_and_exits_five(self):
        root = self._fixture_project()
        out = self._dir("op-sarif-fail-")
        old_json = '{"old": "json"}\n'
        old_md = "OLD MARKDOWN\n"
        old_sarif = '{"old": "sarif"}\n'
        (out / "openproof-report.json").write_text(old_json, encoding="utf-8")
        (out / "openproof-report.md").write_text(old_md, encoding="utf-8")
        sarif_path = out / "results.sarif"
        sarif_path.write_text(old_sarif, encoding="utf-8")

        with builtin_detector_only(), mock.patch.object(
                report_io.os, "replace",
                side_effect=failing_replace({"results.sarif"})):
            rc, stdout, err = run_cli([
                "scan", str(root), "--output", str(out),
                "--sarif", str(sarif_path), "--fail-on", "none",
            ])
        self.assertEqual(rc, ec.REPORT_FAILED)
        self.assertNotIn("Report generated", stdout)
        self.assertIn("reports NOT written", err)
        self.assertEqual((out / "openproof-report.json").read_text(encoding="utf-8"),
                         old_json)
        self.assertEqual((out / "openproof-report.md").read_text(encoding="utf-8"),
                         old_md)
        self.assertEqual(sarif_path.read_text(encoding="utf-8"), old_sarif)
        self.assertEqual(temp_files_in(out), [])

    def test_sarif_no_report_staging_failure_leaves_no_partial_file(self):
        root = self._fixture_project()
        out = self._dir("op-sarif-stage-")
        sarif_path = out / "results.sarif"
        boom = mock.Mock(side_effect=OSError(28, "No space left on device"))
        with builtin_detector_only(), \
                mock.patch.object(report_io, "tempfile",
                                  mock.Mock(mkstemp=boom)):
            rc, stdout, err = run_cli([
                "scan", str(root), "--no-report",
                "--sarif", str(sarif_path), "--fail-on", "none",
            ])
        self.assertEqual(rc, ec.REPORT_FAILED)
        self.assertIn("reports NOT written", err)
        self.assertNotIn("Report generated", stdout)
        self.assertFalse(sarif_path.exists())
        self.assertEqual(temp_files_in(out), [])


class TestSARIFPrivacyAndMappingContract(_Base):
    def _absolute_result(self, root: Path) -> ScanResult:
        target = root / "src" / "app.py"
        return ScanResult(
            project_path=str(root),
            tool_version="0.1.0rc1",
            checks={
                "static": CheckResult(
                    key="static", title="Static Analysis", status=CheckStatus.FAIL,
                    tool=ToolInfo(name="ruff", available=True),
                    findings=[Finding(
                        tool="ruff", category="static-analysis",
                        severity=Severity.HIGH,
                        message=f"issue at {target}",
                        file=str(target), line=7,
                        evidence=f"line at {target}",
                    )],
                )
            },
        )

    def test_write_sarif_redacts_absolute_paths_by_default(self):
        root = self._dir("op-sarif-priv-")
        sarif_path = self._dir("op-sarif-priv-out-") / "priv.sarif"
        write_sarif(self._absolute_result(root), sarif_path)
        raw = sarif_path.read_text(encoding="utf-8")
        self.assertNotIn(str(root), raw)
        self.assertNotIn(root.as_posix(), raw)
        doc = json.loads(raw)
        self.assert_valid_sarif(doc)
        item = doc["runs"][0]["results"][0]
        # A path reduced to a redaction placeholder is not a real location.
        self.assertNotIn("locations", item)
        self.assertIn("<redacted", item["message"]["text"])
        self.assertNotIn("evidence", raw)

    def test_write_sarif_include_path_keeps_full_path(self):
        root = self._dir("op-sarif-priv2-")
        sarif_path = self._dir("op-sarif-priv2-out-") / "priv.sarif"
        write_sarif(self._absolute_result(root), sarif_path, include_path=True)
        raw = sarif_path.read_text(encoding="utf-8")
        self.assertIn(root.as_posix(), raw)
        doc = json.loads(raw)
        uri = doc["runs"][0]["results"][0]["locations"][0]["physicalLocation"][
            "artifactLocation"]["uri"]
        self.assertEqual(uri, (root / "src" / "app.py").as_posix())

    def test_missing_location_is_never_fabricated(self):
        result = ScanResult(project_path="/redacted", checks={
            "tests": CheckResult(
                key="tests", title="Automated Tests", status=CheckStatus.FAIL,
                tool=ToolInfo(name="pytest", available=True),
                findings=[Finding(
                    tool="pytest -q", category="test-failure",
                    severity=Severity.HIGH, message="AssertionError: boom",
                )],
            ),
            "static": CheckResult(
                key="static", title="Static Analysis", status=CheckStatus.FAIL,
                tool=ToolInfo(name="ruff", available=True),
                findings=[Finding(
                    tool="ruff", category="static-analysis",
                    severity=Severity.MEDIUM, message="no line number",
                    file="src/app.py", line=None,
                )],
            ),
        })
        doc = build_sarif(result)
        self.assert_valid_sarif(doc)
        results = doc["runs"][0]["results"]
        self.assertEqual(results[0]["message"]["text"], "AssertionError: boom")
        self.assertNotIn("locations", results[0])
        physical = results[1]["locations"][0]["physicalLocation"]
        self.assertEqual(physical["artifactLocation"]["uri"], "src/app.py")
        self.assertNotIn("region", physical)

    def test_severity_mapping_is_total_and_honest(self):
        self.assertEqual(SEVERITY_TO_LEVEL, {
            Severity.CRITICAL: "error",
            Severity.HIGH: "error",
            Severity.MEDIUM: "warning",
            Severity.LOW: "note",
            Severity.INFO: "note",
        })
        findings = [
            Finding(tool="t",
                    category=f"cat_{sev.value.lower()}",
                    severity=sev, message=f"m-{sev.value}",
                    file="src/a.py", line=1)
            for sev in Severity
        ]
        result = ScanResult(project_path="/redacted", checks={
            "secrets": CheckResult(
                key="secrets", title="Secret Detection", status=CheckStatus.FAIL,
                tool=ToolInfo(name="t", available=True), findings=findings,
            )
        })
        doc = build_sarif(result)
        self.assert_valid_sarif(doc)
        levels = {r["properties"]["severity"]: r["level"]
                  for r in doc["runs"][0]["results"]}
        self.assertEqual(levels, {
            "CRITICAL": "error", "HIGH": "error", "MEDIUM": "warning",
            "LOW": "note", "INFO": "note",
        })

    def test_render_sarif_ends_with_newline_and_is_utf8_json(self):
        result = ScanResult(project_path="/redacted", checks={})
        text = render_sarif(result)
        self.assertTrue(text.endswith("\n"))
        self.assertEqual(json.loads(text)["version"], "2.1.0")


if __name__ == "__main__":
    unittest.main()
