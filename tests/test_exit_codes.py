"""Exit-code and CI-gate tests for 0.1.0-rc1.

The defect this module locks down: ``openproof scan`` returned ``0`` even when a
``CRITICAL`` secret had just been reported, so a CI job that only inspects the
exit status saw a green build on a repository with a leaked key.

Every assertion here runs real code -- the real CLI entry point, real scanners
on real temporary projects, real report files on disk. Nothing is hardcoded to
PASS, and no test asserts on a message string that the code cannot justify.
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

from openproof import cli
from openproof import exit_codes as ec
from openproof import secrets_scanner as ss
from openproof import static_analyzer as sa
from openproof.cli import main
from openproof.models import (
    CheckResult, CheckStatus, Finding, ScanResult, Severity, ToolInfo,
)

# A real-looking AWS key id (NOT a placeholder: "EXAMPLE" would be downgraded
# by the placeholder heuristic and would test the wrong branch).
CRITICAL_KEY = "AKIAZZ7Q2XK9MN4PQTUV"
HIGH_KEY = "sk-AbCdEf0123456789AbCdEf012345678"
MEDIUM_VALUE = "Zx9Qw8Er7Ty6Ui5Op4"


def builtin_detector_only():
    """Force the built-in regex detector, so results do not depend on gitleaks."""
    return mock.patch.object(ss, "find_tool", return_value=None)


def check(key: str, status: CheckStatus, findings=(), summary: str = "") -> CheckResult:
    return CheckResult(
        key=key, title=key.title(), status=status,
        tool=ToolInfo(name="test-tool", version="1.0", available=True),
        summary=summary, findings=list(findings),
    )


def finding(severity: Severity, message: str = "issue") -> Finding:
    return Finding(tool="test-tool", category="test", severity=severity,
                   message=message, file="app.py", line=1)


def result_with(**checks) -> ScanResult:
    result = ScanResult(project_path="<tmp>", scan_time="2026-12-10T00:00:00+00:00")
    for key, value in checks.items():
        result.checks[key] = value
    return result


def run_cli(argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        rc = main(argv)
    return rc, out.getvalue(), err.getvalue()


class _TempProject(unittest.TestCase):
    def _dir(self, prefix="op-exit-"):
        d = Path(tempfile.mkdtemp(prefix=prefix)).resolve()
        self.addCleanup(shutil.rmtree, d, True)
        return d

    def _project(self, filename="app.py", content="x = 1\n"):
        root = self._dir()
        (root / filename).write_text(content, encoding="utf-8")
        return root

    def _scan(self, root, *extra):
        out = root / "reports"
        return run_cli(["scan", str(root), "--output", str(out), *extra])


# ---------------------------------------------------------------------------
# 1. The contract itself
# ---------------------------------------------------------------------------

class TestExitCodeContract(unittest.TestCase):
    def test_numbers_are_stable(self):
        # These numbers are a public contract: scripts hardcode them.
        self.assertEqual(ec.OK, 0)
        self.assertEqual(ec.FINDINGS, 1)
        self.assertEqual(ec.USAGE, 2)
        self.assertEqual(ec.SCAN_FAILED, 3)
        self.assertEqual(ec.INCOMPLETE, 4)
        # 5 was ADDED in the report-reliability round (report write failed).
        # Adding a number is not renumbering: 0-4 keep their meaning, which is
        # what the contract promises. Asserted here so nobody reuses 5 for
        # something else later.
        self.assertEqual(ec.REPORT_FAILED, 5)
        self.assertEqual(sorted(ec.EXIT_CODE_MEANINGS), [0, 1, 2, 3, 4, 5])

    def test_every_code_has_a_documented_meaning(self):
        # Iterate the mapping itself so a newly added code cannot be forgotten.
        for code, meaning in ec.EXIT_CODE_MEANINGS.items():
            with self.subTest(code=code):
                self.assertTrue(meaning.strip())

    def test_threshold_parsing(self):
        self.assertIsNone(ec.threshold_severity("none"))
        self.assertEqual(ec.threshold_severity("critical"), Severity.CRITICAL)
        self.assertEqual(ec.threshold_severity("CRITICAL"), Severity.CRITICAL)
        self.assertEqual(ec.threshold_severity("medium"), Severity.MEDIUM)
        self.assertEqual(ec.DEFAULT_FAIL_ON, "critical")

    def test_invalid_threshold_is_rejected_not_treated_as_none(self):
        # A typo in a library call must never silently disable blocking.
        for bad in ("critcal", "", "info", "all"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                ec.threshold_severity(bad)


# ---------------------------------------------------------------------------
# 2. No risk -> 0
# ---------------------------------------------------------------------------

class TestNoRiskExitsZero(_TempProject):
    def test_clean_project_exits_zero(self):
        root = self._project()
        with builtin_detector_only():
            rc, out, _ = self._scan(root)
        self.assertEqual(rc, ec.OK)
        self.assertIn("Gate:", out)
        self.assertIn("ALLOW", out)

    def test_result_without_findings_allows(self):
        result = result_with(
            secrets=check("secrets", CheckStatus.PASS),
            static=check("static", CheckStatus.PASS),
            dependencies=check("dependencies", CheckStatus.PASS),
            tests=check("tests", CheckStatus.PASS),
        )
        decision = ec.evaluate(result)
        self.assertEqual(decision.code, ec.OK)
        self.assertFalse(decision.blocked)
        self.assertIsNone(decision.max_severity)


# ---------------------------------------------------------------------------
# 3. CRITICAL blocks by default
# ---------------------------------------------------------------------------

class TestCriticalBlocksByDefault(_TempProject):
    def test_critical_secret_exits_one(self):
        root = self._project(content=f'AWS_KEY = "{CRITICAL_KEY}"\n')
        with builtin_detector_only():
            rc, out, _ = self._scan(root)
        self.assertEqual(rc, ec.FINDINGS, "a CRITICAL finding must not exit 0")
        self.assertIn("BLOCK", out)

    def test_default_threshold_is_critical_not_high(self):
        # HIGH alone must NOT block with the default policy.
        root = self._project(content=f'OPENAI_KEY = "{HIGH_KEY}"\n')
        with builtin_detector_only():
            rc, _, _ = self._scan(root)
        self.assertEqual(rc, ec.OK)

    def test_decision_reports_the_blocking_severity(self):
        result = result_with(
            secrets=check("secrets", CheckStatus.FAIL,
                          [finding(Severity.CRITICAL), finding(Severity.HIGH)]),
        )
        decision = ec.evaluate(result)
        self.assertEqual(decision.code, ec.FINDINGS)
        self.assertEqual(decision.max_severity, Severity.CRITICAL)
        self.assertEqual(decision.blocking_findings, 1)  # only CRITICAL counts
        self.assertEqual(decision.blocking_by_severity, {"CRITICAL": 1})
        self.assertIn("CRITICAL", decision.reason)


# ---------------------------------------------------------------------------
# 4-5. HIGH / MEDIUM depend on the configured threshold
# ---------------------------------------------------------------------------

class TestHighThreshold(_TempProject):
    def _high_project(self):
        return self._project(content=f'OPENAI_KEY = "{HIGH_KEY}"\n')

    def test_high_blocks_at_high_and_below(self):
        for level in ("high", "medium", "low"):
            with self.subTest(level=level):
                root = self._high_project()
                with builtin_detector_only():
                    rc, _, _ = self._scan(root, "--fail-on", level)
                self.assertEqual(rc, ec.FINDINGS, f"--fail-on {level} must block a HIGH")

    def test_high_passes_at_critical(self):
        root = self._high_project()
        with builtin_detector_only():
            rc, _, _ = self._scan(root, "--fail-on", "critical")
        self.assertEqual(rc, ec.OK)


class TestMediumThreshold(_TempProject):
    def _medium_project(self):
        return self._project(content=f'api_key = "{MEDIUM_VALUE}"\n')

    def test_medium_blocks_at_medium_and_below(self):
        for level in ("medium", "low"):
            with self.subTest(level=level):
                root = self._medium_project()
                with builtin_detector_only():
                    rc, _, _ = self._scan(root, "--fail-on", level)
                self.assertEqual(rc, ec.FINDINGS, f"--fail-on {level} must block a MEDIUM")

    def test_medium_passes_at_high_and_critical(self):
        for level in ("high", "critical"):
            with self.subTest(level=level):
                root = self._medium_project()
                with builtin_detector_only():
                    rc, _, _ = self._scan(root, "--fail-on", level)
                self.assertEqual(rc, ec.OK)


# ---------------------------------------------------------------------------
# 6. --fail-on none
# ---------------------------------------------------------------------------

class TestFailOnNone(_TempProject):
    def test_none_disables_the_findings_gate(self):
        root = self._project(content=f'AWS_KEY = "{CRITICAL_KEY}"\n')
        with builtin_detector_only():
            rc, out, _ = self._scan(root, "--fail-on", "none")
        self.assertEqual(rc, ec.OK)
        self.assertIn("ALLOW", out)

    def test_none_does_not_drop_findings_from_the_report(self):
        root = self._project(content=f'AWS_KEY = "{CRITICAL_KEY}"\n')
        with builtin_detector_only():
            rc, _, _ = self._scan(root, "--fail-on", "none")
        self.assertEqual(rc, ec.OK)
        data = json.loads((root / "reports" / "openproof-report.json").read_text("utf-8"))
        findings = data["checks"]["secrets"]["findings"]
        self.assertTrue(findings, "the finding was deleted to change the exit code")
        self.assertEqual(findings[0]["severity"], "CRITICAL")


# ---------------------------------------------------------------------------
# 7. Scanner ERROR is never a success state
# ---------------------------------------------------------------------------

class TestScannerError(_TempProject):
    def test_error_check_exits_four(self):
        result = result_with(
            secrets=check("secrets", CheckStatus.PASS),
            static=check("static", CheckStatus.ERROR, summary="ruff crashed"),
            dependencies=check("dependencies", CheckStatus.PASS),
            tests=check("tests", CheckStatus.PASS),
        )
        decision = ec.evaluate(result)
        self.assertEqual(decision.code, ec.INCOMPLETE)
        self.assertEqual(decision.errored_checks, ["static"])
        self.assertIn("static", decision.reason)

    def test_error_exits_four_even_with_fail_on_none(self):
        # "none" disables the findings gate, not the integrity gate.
        result = result_with(
            static=check("static", CheckStatus.ERROR, summary="bandit timed out"),
        )
        self.assertEqual(ec.evaluate(result, fail_on="none").code, ec.INCOMPLETE)

    def test_fail_without_any_finding_is_unverifiable(self):
        result = result_with(static=check("static", CheckStatus.FAIL, summary="weird"))
        decision = ec.evaluate(result)
        self.assertEqual(decision.code, ec.INCOMPLETE)
        self.assertEqual(decision.unverifiable_checks, ["static"])

    def test_blocking_finding_wins_over_error_but_stays_non_zero(self):
        result = result_with(
            secrets=check("secrets", CheckStatus.FAIL, [finding(Severity.CRITICAL)]),
            static=check("static", CheckStatus.ERROR, summary="crashed"),
        )
        decision = ec.evaluate(result)
        self.assertEqual(decision.code, ec.FINDINGS)
        self.assertNotEqual(decision.code, ec.OK)
        self.assertEqual(decision.errored_checks, ["static"])

    def test_cli_exits_four_when_a_scanner_errors(self):
        root = self._project()
        errored = check("static", CheckStatus.ERROR, summary="ruff crashed")
        with mock.patch.object(sa, "scan", return_value=errored), \
                builtin_detector_only():
            rc, out, _ = self._scan(root)
        self.assertEqual(rc, ec.INCOMPLETE)
        self.assertIn("INCOMPLETE", out)
        # The report is still produced: the failure must be inspectable.
        self.assertTrue((root / "reports" / "openproof-report.json").is_file())
        data = json.loads((root / "reports" / "openproof-report.json").read_text("utf-8"))
        self.assertEqual(data["checks"]["static"]["status"], "ERROR")


# ---------------------------------------------------------------------------
# 8. SKIPPED is not PASS
# ---------------------------------------------------------------------------

class TestSkippedIsNotPass(_TempProject):
    def _skipped_result(self):
        return result_with(
            secrets=check("secrets", CheckStatus.SKIPPED, summary="no readable files"),
            static=check("static", CheckStatus.SKIPPED, summary="ruff not installed"),
            dependencies=check("dependencies", CheckStatus.SKIPPED, summary="no manifest"),
            tests=check("tests", CheckStatus.SKIPPED, summary="no test framework"),
        )

    def test_default_policy_does_not_fail_a_bare_machine(self):
        decision = ec.evaluate(self._skipped_result())
        self.assertEqual(decision.code, ec.OK)
        # ... but it must not claim the checks passed either.
        self.assertNotIn("PASS", decision.reason)
        self.assertIn("Not executed", decision.reason)
        self.assertEqual(len(decision.skipped_checks), 4)

    def test_fail_on_incomplete_turns_skipped_into_four(self):
        decision = ec.evaluate(self._skipped_result(), fail_on_incomplete=True)
        self.assertEqual(decision.code, ec.INCOMPLETE)
        self.assertIn("did not run", decision.reason)

    def test_cli_fail_on_incomplete_exits_four(self):
        root = self._project()
        with builtin_detector_only():
            rc, _, _ = self._scan(root, "--fail-on-incomplete")
        self.assertEqual(rc, ec.INCOMPLETE)

    def test_skipped_status_is_reported_as_skipped_not_pass(self):
        root = self._project()
        with builtin_detector_only():
            self._scan(root, "--fail-on-incomplete")
        data = json.loads((root / "reports" / "openproof-report.json").read_text("utf-8"))
        statuses = {k: v["status"] for k, v in data["checks"].items()}
        self.assertIn("SKIPPED", statuses.values())
        self.assertNotEqual(statuses["static"], "PASS")
        self.assertNotEqual(statuses["tests"], "PASS")


# ---------------------------------------------------------------------------
# 9. Reports survive a non-zero exit code
# ---------------------------------------------------------------------------

class TestReportsUnderNonZeroExit(_TempProject):
    def test_both_reports_exist_and_parse(self):
        root = self._project(content=f'AWS_KEY = "{CRITICAL_KEY}"\n')
        with builtin_detector_only():
            rc, _, _ = self._scan(root)
        self.assertEqual(rc, ec.FINDINGS)
        md = root / "reports" / "openproof-report.md"
        js = root / "reports" / "openproof-report.json"
        self.assertTrue(md.is_file(), "Markdown report missing on a blocking exit")
        self.assertTrue(js.is_file(), "JSON report missing on a blocking exit")
        self.assertIn("# OpenProof Audit Report", md.read_text("utf-8"))
        data = json.loads(js.read_text("utf-8"))
        self.assertEqual(data["schema_version"], "1.0")
        self.assertEqual(data["risk"]["overall"], "CRITICAL")

    def test_schema_has_no_new_keys(self):
        # The exit code is a process concern; it must not leak into the JSON
        # contract that downstream tools already parse.
        root = self._project(content=f'AWS_KEY = "{CRITICAL_KEY}"\n')
        with builtin_detector_only():
            self._scan(root)
        data = json.loads((root / "reports" / "openproof-report.json").read_text("utf-8"))
        self.assertEqual(sorted(data), [
            "checks", "git", "project_path", "recommendations", "risk",
            "scan_time", "schema_version", "tool", "tool_version",
        ])

    def test_default_privacy_still_applies_on_a_blocking_exit(self):
        root = self._project(content=f'AWS_KEY = "{CRITICAL_KEY}"\n')
        with builtin_detector_only():
            rc, _, _ = self._scan(root)
        self.assertEqual(rc, ec.FINDINGS)
        for name in ("openproof-report.json", "openproof-report.md"):
            blob = (root / "reports" / name).read_text("utf-8")
            self.assertNotIn(str(root), blob, f"{name} leaked the absolute path")
            self.assertNotIn(CRITICAL_KEY, blob, f"{name} leaked the raw secret")

    def test_reports_are_written_before_the_gate_is_decided(self):
        root = self._project(content=f'AWS_KEY = "{CRITICAL_KEY}"\n')
        order = []
        real_write, real_eval = cli.write_reports, cli.evaluate

        def write(*a, **k):
            order.append("write")
            return real_write(*a, **k)

        def evaluate(*a, **k):
            order.append("evaluate")
            return real_eval(*a, **k)

        with mock.patch.object(cli, "write_reports", write), \
                mock.patch.object(cli, "evaluate", evaluate), \
                builtin_detector_only():
            rc, _, _ = self._scan(root)
        self.assertEqual(rc, ec.FINDINGS)
        self.assertEqual(order[:2], ["write", "evaluate"],
                         "the exit code was computed before the reports were on disk")

    def test_gate_does_not_mutate_findings(self):
        result = result_with(
            secrets=check("secrets", CheckStatus.FAIL, [finding(Severity.CRITICAL)]),
        )
        before = [f.to_dict() for c in result.checks.values() for f in c.findings]
        ec.evaluate(result)
        after = [f.to_dict() for c in result.checks.values() for f in c.findings]
        self.assertEqual(before, after)


# ---------------------------------------------------------------------------
# 10-11. Usage errors stay 2; an internal crash is 3
# ---------------------------------------------------------------------------

class TestUsageErrors(_TempProject):
    def test_missing_path_exits_two(self):
        root = self._dir()
        rc, _, err = run_cli(["scan", str(root / "does-not-exist")])
        self.assertEqual(rc, ec.USAGE)
        self.assertIn("path not found", err)

    def test_file_as_path_exits_two(self):
        root = self._dir()
        target = root / "a.txt"
        target.write_text("x", encoding="utf-8")
        rc, _, err = run_cli(["scan", str(target)])
        self.assertEqual(rc, ec.USAGE)
        self.assertIn("not a directory", err)

    def test_output_that_is_a_file_exits_two(self):
        root = self._project()
        target = root / "not-a-dir"
        target.write_text("x", encoding="utf-8")
        rc, _, err = run_cli(["scan", str(root), "--output", str(target)])
        self.assertEqual(rc, ec.USAGE)
        self.assertIn("not a directory", err)

    def test_invalid_fail_on_is_a_usage_error(self):
        root = self._project()
        with self.assertRaises(SystemExit) as ctx:
            with redirect_stderr(io.StringIO()):
                main(["scan", str(root), "--fail-on", "critcal"])
        self.assertEqual(ctx.exception.code, ec.USAGE)

    def test_usage_error_writes_no_reports(self):
        root = self._dir()
        run_cli(["scan", str(root / "nope"), "--output", str(root / "reports")])
        self.assertFalse((root / "reports").exists())

    def test_internal_crash_exits_three(self):
        root = self._project()
        with mock.patch.object(cli, "run_scan", side_effect=RuntimeError("boom")):
            rc, _, err = run_cli(["scan", str(root), "--output", str(root / "reports")])
        self.assertEqual(rc, ec.SCAN_FAILED)
        self.assertIn("scan failed", err)
        self.assertIn("boom", err)


# ---------------------------------------------------------------------------
# 12. Machine-readable stdout stays machine-readable
# ---------------------------------------------------------------------------
class TestJsonStdoutStaysClean(_TempProject):
    def test_json_mode_keeps_stdout_parseable_and_exits_one(self):
        root = self._project(content=f'AWS_KEY = "{CRITICAL_KEY}"\n')
        with builtin_detector_only():
            rc, out, err = run_cli(
                ["scan", str(root), "--format", "json", "--no-report"]
            )
        self.assertEqual(rc, ec.FINDINGS)
        data = json.loads(out)  # a single JSON document, nothing appended
        self.assertEqual(data["checks"]["secrets"]["status"], "FAIL")
        self.assertIn("BLOCK", err)  # the gate goes to stderr


# ---------------------------------------------------------------------------
# 13. The same secret gets the same severity from either detector
# ---------------------------------------------------------------------------

def fake_gitleaks(rows):
    """Patch gitleaks in: a report file with ``rows`` and rc=1 (leaks found)."""

    def fake_run(argv, cwd, timeout=0, env=None):
        report = Path(argv[argv.index("--report-path") + 1])
        report.write_text(json.dumps(rows), encoding="utf-8")
        return 1, "", False

    return (
        mock.patch.object(ss, "find_tool",
                          side_effect=lambda n: "gitleaks" if n == "gitleaks" else None),
        mock.patch.object(ss, "run_command", side_effect=fake_run),
    )


class TestGitleaksSeverityFeedsTheGate(_TempProject):
    """A gate that blocks on CRITICAL must not depend on the installed detector."""

    def test_rule_mapping(self):
        self.assertEqual(ss._gitleaks_severity("aws-access-token"), Severity.CRITICAL)
        self.assertEqual(ss._gitleaks_severity("github-pat"), Severity.CRITICAL)
        self.assertEqual(ss._gitleaks_severity("private-key"), Severity.CRITICAL)
        self.assertEqual(ss._gitleaks_severity("jwt"), Severity.MEDIUM)
        # Unknown rules stay HIGH: gitleaks' rules are high-confidence already.
        self.assertEqual(ss._gitleaks_severity("some-new-rule"), Severity.HIGH)
        self.assertEqual(ss._gitleaks_severity(""), Severity.HIGH)

    def test_gitleaks_critical_secret_blocks_by_default(self):
        root = self._project(content="placeholder\n")
        rows = [{"RuleID": "aws-access-token", "File": "app.py", "StartLine": 1,
                 "Description": "AWS access token", "Secret": "AKIA" + "Z" * 16}]
        patcher_tool, patcher_run = fake_gitleaks(rows)
        with patcher_tool, patcher_run:
            rc, out, _ = self._scan(root)
        self.assertEqual(rc, ec.FINDINGS,
                         "a gitleaks-detected AWS key must block at the default threshold")
        data = json.loads((root / "reports" / "openproof-report.json").read_text("utf-8"))
        self.assertEqual(data["checks"]["secrets"]["findings"][0]["severity"], "CRITICAL")

    def test_gitleaks_unknown_rule_stays_high_and_does_not_block_by_default(self):
        root = self._project(content="placeholder\n")
        rows = [{"RuleID": "some-new-rule", "File": "app.py", "StartLine": 1,
                 "Description": "something", "Secret": "abcdefghijklmnopqrstuvwxyz"}]
        patcher_tool, patcher_run = fake_gitleaks(rows)
        with patcher_tool, patcher_run:
            rc, _, _ = self._scan(root)
        self.assertEqual(rc, ec.OK)
        with patcher_tool, patcher_run:
            rc, _, _ = self._scan(root, "--fail-on", "high")
        self.assertEqual(rc, ec.FINDINGS)


if __name__ == "__main__":
    unittest.main()