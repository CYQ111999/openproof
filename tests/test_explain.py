"""Explainability tests against real scans of real temporary fixtures.

Credential-looking literals are assembled at runtime so this test file itself
does not trip OpenProof's own secret detector. Cases covered: multi-rule and
multi-severity explanations, redaction, missing location (never invented),
accurate suppression paths, zero regression of existing formats, and no impact
on hook / SARIF / baseline / PR-mode paths.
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

from openproof import baseline as baseline_mod
from openproof import exit_codes as ec
from openproof import secrets_scanner as ss
from openproof import signed_baseline as sb
from openproof import static_analyzer
from openproof.cli import main
from openproof.explain import EXPLAIN_SCHEMA, build_explain_document
from openproof.models import (
    CheckResult, CheckStatus, Finding, ScanResult, Severity, ToolInfo,
)

AWS = "AKIA" + "ABCDEFGHIJKLMNOP"
SLACK = "xoxb-" + "1234567890123456"
GENERIC = "api_key = \"" + "nrzqvmpdkhwbxltc" + "\"\n"


def run_cli(argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        try:
            rc = main(argv)
        except SystemExit as exc:  # argparse errors
            rc = int(exc.code or 0)
    return rc, out.getvalue(), err.getvalue()


def git(repo: Path, *args: str) -> str:
    cp = subprocess.run(["git", "-C", str(repo), *args],
                        capture_output=True, text=True, check=True)
    return cp.stdout.strip()


class _ExplainBase(unittest.TestCase):
    def _fixture(self, *, with_secrets=True):
        root = Path(tempfile.mkdtemp(prefix="op-explain-")).resolve()
        self.addCleanup(shutil.rmtree, root, True)
        src = root / "src"
        src.mkdir()
        if with_secrets:
            (src / "keys.py").write_text(
                f"AWS_KEY = \"{AWS}\"\n"
                f"SLACK_TOKEN = \"{SLACK}\"\n" + GENERIC,
                encoding="utf-8",
            )
        else:
            (src / "app.py").write_text("value = 1 + 1\n", encoding="utf-8")
        return root

    def _scan_explain(self, root: Path, *extra):
        with mock.patch.object(ss, "find_tool", return_value=None), \
             mock.patch.object(static_analyzer, "find_tool", return_value=None):
            return run_cli(["scan", str(root), "--format", "explain",
                            "--no-report", *extra])

    @staticmethod
    def _doc(stdout: str):
        return json.loads(stdout)


class ExplainContentTests(_ExplainBase):
    def test_multi_rule_multi_severity_and_real_rule_ids(self):
        root = self._fixture()
        rc, out, err = self._scan_explain(root, "--fail-on", "none")
        self.assertEqual(rc, ec.OK, err)
        doc = self._doc(out)
        self.assertEqual(doc["schema"], EXPLAIN_SCHEMA)
        self.assertEqual(doc["summary"]["findings"], 3)

        by_rule = {f["rule"]["category"]: f for f in doc["findings"]}
        self.assertEqual(by_rule["aws_access_key"]["severity"]["level"], "CRITICAL")
        self.assertEqual(by_rule["slack_token"]["severity"]["level"], "HIGH")
        self.assertEqual(by_rule["generic_secret_assignment"]["severity"]["level"],
                         "MEDIUM")
        self.assertEqual(by_rule["generic_secret_assignment"]["severity"]["confidence"],
                         "possible")
        for finding in doc["findings"]:
            self.assertEqual(finding["rule"]["source"], "builtin-regex")
            self.assertIn("Declared ", finding["severity"]["basis"])
            self.assertTrue(finding["location"]["has_position"])
            self.assertEqual(finding["check"], "secrets")
            self.assertFalse(finding["severity"]["blocks_gate_at_current_threshold"])
        self.assertIn("gate: ALLOW", err)

        # Same real findings, default threshold: CRITICAL blocks, MEDIUM does not.
        rc2, out2, err2 = self._scan_explain(root)
        self.assertEqual(rc2, ec.FINDINGS, err2)
        doc2 = self._doc(out2)
        flags = {f["rule"]["category"]: f["severity"]["blocks_gate_at_current_threshold"]
                 for f in doc2["findings"]}
        self.assertTrue(flags["aws_access_key"])
        self.assertFalse(flags["slack_token"])
        self.assertFalse(flags["generic_secret_assignment"])
        self.assertEqual(doc2["gate"]["exit_code"], ec.FINDINGS)
        self.assertIn("gate: BLOCK", err2)

    def test_redaction_no_secret_or_absolute_path(self):
        root = self._fixture()
        for extra in (("--fail-on", "none"),
                      ("--fail-on", "none", "--include-path")):
            rc, out, err = self._scan_explain(root, *extra)
            self.assertEqual(rc, ec.OK, err)
            self.assertNotIn(AWS, out)
            self.assertNotIn(SLACK, out)
            self.assertNotIn("nrzqvmpdkhwbxltc", out)
            self.assertNotIn(str(root), out)
            self.assertNotIn(str(Path.home()), out)
            self.assertTrue(self._doc(out))  # still parseable
            for finding in self._doc(out)["findings"]:
                evidence = finding["evidence"] or ""
                self.assertNotIn(AWS, evidence)
                self.assertIn("…", evidence)
        self.assertFalse((root / "openproof-report.json").exists())

    def test_no_position_is_not_invented(self):
        check = CheckResult(
            key="tests", title="Automated Tests", status=CheckStatus.FAIL,
            tool=ToolInfo(name="pytest", available=True),
            findings=[Finding(
                tool="pytest", category="test-failure", severity=Severity.HIGH,
                message="real failing test", file=None, line=None,
            )],
        )
        dep = CheckResult(
            key="dependencies", title="Dependency Audit", status=CheckStatus.FAIL,
            tool=ToolInfo(name="npm audit", available=True),
            findings=[Finding(
                tool="npm audit", category="vulnerable-dependency",
                severity=Severity.HIGH, message="advisory", file="package.json",
            )],
        )
        result = ScanResult(checks={"tests": check, "dependencies": dep})
        decision = ec.evaluate(result)
        doc = build_explain_document(result, decision, root="/somewhere/private")
        found = {f["check"]: f for f in doc["findings"]}
        test_f = found["tests"]
        self.assertIsNone(test_f["location"]["file"])
        self.assertIsNone(test_f["location"]["line"])
        self.assertFalse(test_f["location"]["has_position"])
        self.assertIn("no file+line was recorded", test_f["verification"]["steps"][0])
        self.assertNotIn("/somewhere/private", json.dumps(doc, ensure_ascii=False))

        dep_f = found["dependencies"]
        self.assertEqual(dep_f["location"]["file"], "package.json")
        self.assertIsNone(dep_f["location"]["line"])
        self.assertFalse(dep_f["location"]["has_position"])
        self.assertIn("advisory data", dep_f["severity"]["basis"])

    def test_suppression_paths_are_accurate(self):
        # Real scan -> real baseline -> real rescan: state comes from the result.
        root = self._fixture()
        with mock.patch.object(ss, "find_tool", return_value=None), \
             mock.patch.object(static_analyzer, "find_tool", return_value=None):
            rc0, out0, _ = run_cli(["scan", str(root), "--format", "json",
                                    "--no-report", "--fail-on", "none"])
        self.assertEqual(rc0, ec.OK)
        result = ScanResult.from_dict(json.loads(out0))
        baseline_file = root.parent / "explain-baseline.json"
        sb.write_baseline(baseline_file, sb.build_baseline(result, root))
        # A project-local baseline (distinct from the signed --since-baseline)
        # provides the real baseline_status reported in the explain document.
        entries = []
        for finding in result.checks["secrets"].findings:
            entries.append({
                "path": finding.file,
                "line_sha256": baseline_mod.finding_fingerprint(
                    root, finding.file, finding.line),
                "reason": "synthetic fixture key",
                "rule": finding.category,
            })
        (root / baseline_mod.BASELINE_FILENAME).write_text(
            json.dumps({"version": baseline_mod.BASELINE_VERSION,
                        "entries": entries}),
            encoding="utf-8",
        )

        rc, out, err = self._scan_explain(
            root, "--since-baseline", str(baseline_file), "--fail-on", "none")
        self.assertEqual(rc, ec.OK, err)
        doc = self._doc(out)
        self.assertTrue(any("A signed baseline was applied" in n for n in doc["notes"]))
        self.assertTrue(any("Secret baseline state: active" in n for n in doc["notes"]))

        # Second fixture: per-finding suppression flags must match real scope.
        other = self._fixture()
        secrets = CheckResult(
            key="secrets", title="Secret Detection", status=CheckStatus.FAIL,
            tool=ToolInfo(name="openproof-builtin-regex", available=True),
            metrics={"baseline_status": "active"},
            findings=[Finding(
                tool="openproof-builtin-regex", category="aws_access_key",
                severity=Severity.CRITICAL, message="aws key",
                file="src/keys.py", line=1,
            )],
        )
        static_check = CheckResult(
            key="static", title="Static Analysis", status=CheckStatus.FAIL,
            tool=ToolInfo(name="ruff", available=True),
            findings=[Finding(
                tool="ruff", category="static-analysis", severity=Severity.MEDIUM,
                message="issue", file="src/app.py", line=2,
            )],
        )
        result2 = ScanResult(checks={"secrets": secrets, "static": static_check})
        doc2 = build_explain_document(result2, ec.evaluate(result2, "none"),
                                      root=other, since="HEAD")
        found = {f["check"]: f for f in doc2["findings"]}
        s = found["secrets"]["suppression"]
        self.assertTrue(s["baseline"]["applicable"])
        self.assertEqual(s["baseline"]["state"], "active")
        self.assertEqual(s["baseline"]["file"], baseline_mod.BASELINE_FILENAME)
        self.assertIn("sha256", s["baseline"]["how"])
        self.assertIn("--no-baseline", s["baseline"]["how"])
        self.assertTrue(s["since"]["applicable"])
        self.assertEqual(s["since"]["current"], "HEAD")
        st = found["static"]["suppression"]
        self.assertFalse(st["baseline"]["applicable"])
        self.assertTrue(st["since"]["applicable"])
        self.assertIn("secret findings only", st["baseline"]["how"])

    def test_existing_formats_zero_regression(self):
        root = self._fixture()
        expected_json_keys = {
            "schema_version", "tool", "tool_version", "project_path",
            "scan_time", "git", "checks", "risk", "recommendations",
        }
        with mock.patch.object(ss, "find_tool", return_value=None), \
             mock.patch.object(static_analyzer, "find_tool", return_value=None):
            rc_text, text, _ = run_cli(["scan", str(root), "--format", "text",
                                        "--no-report", "--fail-on", "none"])
            rc_json, raw_json, _ = run_cli(["scan", str(root), "--format", "json",
                                            "--no-report", "--fail-on", "none"])
            rc_pr, comment, _ = run_cli(["scan", str(root), "--format", "pr-comment",
                                         "--no-report", "--fail-on", "none"])
            rc_exp, explained, _ = run_cli(["scan", str(root), "--format", "explain",
                                            "--no-report", "--fail-on", "none"])
        self.assertEqual((rc_text, rc_json, rc_pr, rc_exp), (ec.OK,) * 4)
        self.assertIn("OpenProof Security & Quality Scanner", text)
        self.assertIn("Gate:", text)
        json_doc = json.loads(raw_json)
        self.assertEqual(set(json_doc), expected_json_keys)
        self.assertTrue(comment.startswith("## OpenProof PR review"))
        self.assertIn("CRITICAL", comment)
        explain_doc = json.loads(explained)
        self.assertEqual(explain_doc["summary"]["findings"],
                         len(json_doc["checks"]["secrets"]["findings"]))

        # Explain without --no-report still writes the usual two reports.
        report_dir = root.parent / "explain-reports"
        with mock.patch.object(ss, "find_tool", return_value=None), \
             mock.patch.object(static_analyzer, "find_tool", return_value=None):
            rc_w, _, _ = run_cli(["scan", str(root), "--format", "explain",
                                  "--output", str(report_dir),
                                  "--fail-on", "none"])
        self.assertEqual(rc_w, ec.OK)
        self.assertTrue((report_dir / "openproof-report.json").is_file())
        self.assertTrue((report_dir / "openproof-report.md").is_file())


class ExplainIntegrationTests(_ExplainBase):
    def test_hook_sarif_since_and_signed_baseline_unaffected(self):
        root = self._fixture(with_secrets=False)
        git(root, "init", "-q")
        git(root, "config", "user.email", "explain-fixture@example.invalid")
        git(root, "config", "user.name", "OpenProof explain test")
        git(root, "config", "commit.gpgsign", "false")
        git(root, "add", "-A")
        git(root, "commit", "-qm", "clean base")
        leak = root / "src" / "leak.py"
        leak.write_text(f"AWS_KEY = \"{AWS}\"\n", encoding="utf-8")
        git(root, "add", "-A")

        with mock.patch.object(ss, "find_tool", return_value=None), \
             mock.patch.object(static_analyzer, "find_tool", return_value=None):
            rc_hook, hook_out, hook_err = run_cli(["hook", "--repo", str(root)])
            self.assertEqual(rc_hook, ec.FINDINGS, hook_err)
            self.assertIn("BLOCK", hook_out + hook_err)

            # --format explain + explicit SARIF: both outputs, no upload.
            sarif = root.parent / "explain.sarif.json"
            rc_s, exp_out, err_s = run_cli([
                "scan", str(root), "--format", "explain", "--no-report",
                "--fail-on", "none", "--sarif", str(sarif),
            ])
            self.assertEqual(rc_s, ec.OK, err_s)
            self.assertEqual(json.loads(exp_out)["schema"], EXPLAIN_SCHEMA)
            sarif_doc = json.loads(sarif.read_text(encoding="utf-8"))
            self.assertEqual(sarif_doc["version"], "2.1.0")
            self.assertTrue(sarif_doc["runs"][0]["results"])

            # --since HEAD reuses the existing changed-file gate logic.
            rc_since, since_out, err_since = run_cli([
                "scan", str(root), "--format", "explain", "--no-report",
                "--fail-on", "none", "--since", "HEAD",
            ])
            self.assertEqual(rc_since, ec.OK, err_since)
            since_doc = json.loads(since_out)
            self.assertEqual(since_doc["scope"]["since"], "HEAD")
            self.assertEqual(since_doc["summary"]["findings"], 1)

            # Signed baseline: write from real findings, then apply in explain.
            baseline_path = root.parent / "explain-signed.json"
            rc_b, _, err_b = run_cli([
                "scan", str(root), "--format", "json", "--no-report",
                "--fail-on", "none", "--baseline", str(baseline_path),
            ])
            self.assertEqual(rc_b, ec.OK, err_b)
            rc_ab, ab_out, err_ab = run_cli([
                "scan", str(root), "--format", "explain", "--no-report",
                "--fail-on", "none", "--since-baseline", str(baseline_path),
            ])
            self.assertEqual(rc_ab, ec.OK, err_ab)
            ab_doc = json.loads(ab_out)
            self.assertTrue(ab_doc["scope"]["since_baseline_active"])
            self.assertTrue(any("A signed baseline was applied" in n
                                for n in ab_doc["notes"]))


if __name__ == "__main__":
    unittest.main()
