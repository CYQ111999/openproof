"""Detect and run a project's existing test suite -- safely.

Safety:
- Only a fixed allowlist of canonical test commands is ever run.
- We never run arbitrary npm scripts whose name we did not inspect, and never
  run install / build / deploy / clean / db scripts.
- The scanned project's source is never modified.
- Every run has a hard timeout.
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import List, Optional, Tuple

from .models import CheckResult, CheckStatus, Finding, Severity, ToolInfo
from .utils import find_tool, make_tool_info, redact_secret, run_command

DEFAULT_TIMEOUT = 180


def _parse_counts(output: str) -> Tuple[Optional[int], Optional[int]]:
    """Best-effort (passed, failed) counts from common test runner output."""
    passed = failed = None
    # pytest: "5 passed, 1 failed in 0.4s"
    m = re.search(r"(\d+)\s+passed", output)
    if m:
        passed = int(m.group(1))
    m = re.search(r"(\d+)\s+failed", output)
    if m:
        failed = int(m.group(1))
    # go test: "ok  pkg  0.3s" / "FAIL"
    if passed is None and re.search(r"^ok\s", output, re.M):
        passed = len(re.findall(r"^ok\s", output, re.M))
    if failed is None:
        failed = len(re.findall(r"^FAIL", output, re.M)) or None
    # node:test: "# pass 3" / "# fail 1"
    m = re.search(r"#\s+pass\s+(\d+)", output)
    if m:
        passed = int(m.group(1))
    m = re.search(r"#\s+fail\s+(\d+)", output)
    if m:
        failed = int(m.group(1))
    return passed, failed


# Tool output can echo secrets in assertion messages (e.g. "key=AKIA...").
# Redact common secret shapes before putting any line into a report.
_OUTPUT_SECRET_RE = re.compile(
    r"\b(AKIA|ASIA)[0-9A-Z]{16}\b"          # AWS
    r"|\bgh[pousr]_[A-Za-z0-9]{36,}\b"      # GitHub
    r"|\bxox[baprs]-[A-Za-z0-9-]{10,}\b"    # Slack
    r"|\bsk-[A-Za-z0-9_-]{20,}\b"           # OpenAI-style
    r"|\bAIza[0-9A-Za-z_-]{35}\b"           # Google
)


def _redact_output(line: str) -> str:
    """Replace any secret-shaped token with a redacted marker."""
    return _OUTPUT_SECRET_RE.sub(lambda m: redact_secret(m.group(0)), line)


def _failure_findings(output: str, command_label: str) -> List[Finding]:
    """Extract a bounded set of failure lines as findings (no fabricated data)."""
    findings: List[Finding] = []
    keywords = ("FAILED", "FAIL:", "^FAIL", "AssertionError", "Error:", "panic:", "✗", "not ok")
    for raw in output.splitlines():
        line = raw.strip()
        if any(re.search(k, line) for k in keywords):
            findings.append(
                Finding(
                    tool=command_label, category="test-failure",
                    severity=Severity.HIGH, message=_redact_output(line)[:300],
                    confidence="high",
                )
            )
            if len(findings) >= 20:
                break
    return findings


def _safe_npm_test(root: Path) -> Optional[Tuple[List[str], str]]:
    """Return (argv, label) for a SAFE npm test command, or None.

    Reads package.json scripts.test only if it is a known-safe command.
    We never execute arbitrary script bodies.
    """
    pj = root / "package.json"
    if not pj.is_file():
        return None
    try:
        data = json.loads(pj.read_text(encoding="utf-8", errors="replace"))
    except json.JSONDecodeError:
        return None
    scripts = data.get("scripts", {}) if isinstance(data, dict) else {}

    # npm automatically runs `pretest` / `posttest` (and any pre*/post* hook)
    # around `npm test`. A safe-looking `test` script cannot mask a destructive
    # hook: the hook runs even though we never inspect it. Refuse the whole
    # project if any lifecycle hook exists.
    for hook in scripts:
        if isinstance(hook, str) and (hook.startswith("pre") or hook.startswith("post")):
            return ("__REJECTED__", f"npm lifecycle hook '{hook}' in package.json")

    # .npmrc can redirect the shell that runs scripts (script-shell) or inject
    # node options, bypassing the test-script allowlist. Refuse if present.
    npmrc = root / ".npmrc"
    if npmrc.is_file():
        try:
            rc_text = npmrc.read_text(encoding="utf-8", errors="replace")
            if re.search(r"^\s*(script-shell|node-options)\s*=", rc_text, re.I | re.M):
                return ("__REJECTED__", ".npmrc overrides script execution")
        except OSError:
            pass

    test_cmd = scripts.get("test")
    if not isinstance(test_cmd, str):
        return None
    lowered = test_cmd.strip().lower()
    # Refuse anything that could mutate state, install, deploy, or access network.
    dangerous = ("install", "uninstall", "rm ", "del ", "deploy", "publish",
                 "db:", "migrate", "clean", "build", "git push", "curl", "wget",
                 "sudo", "format", "-e ", "--eval", "-p ", "--print",
                 "&&", ";", "|", "`", "$(")  # shell chaining / eval vectors
    if any(d in lowered for d in dangerous):
        return ("__REJECTED__", test_cmd)
    # Strict allowlist: only canonical runner invocations. A bare `node <file>`
    # could execute ANY project script (including file deletion), so it is not
    # allowed unless the script is the exact `node --test` form.
    SAFE_EXACT = {
        "vitest", "vitest run", "jest", "jest --ci", "jest --runinband",
        "node --test", "node --test .", "mocha", "tsx --test",
        "python -m pytest", "pytest",
    }
    if lowered not in SAFE_EXACT:
        return ("__REJECTED__", test_cmd)
    npm = find_tool("npm")
    if not npm:
        return None
    return ([npm, "test"], "npm test")


def _has_python_tests(root: Path) -> bool:
    """Detect a Python test setup, including the flat ``test_*.py`` layout.

    Config files and a ``tests/`` directory are the common cases, but plenty of
    small projects keep ``test_app.py`` next to the code. Missing that layout
    made OpenProof report SKIPPED even when pytest was installed.
    """
    if any((root / f).exists() for f in ("pytest.ini", "pyproject.toml",
                                        "setup.cfg", "tox.ini", "tests")):
        return True
    try:
        for entry in root.iterdir():
            if not entry.is_file() or entry.suffix != ".py":
                continue
            name = entry.name
            if name.startswith("test_") or name.endswith("_test.py"):
                return True
    except OSError:
        return False
    return False


def scan(project_path: str) -> CheckResult:
    """Run the project's tests using the most appropriate detected framework."""
    t0 = time.monotonic()
    root = Path(project_path).resolve()
    key, title = "tests", "Automated Tests"

    argv: Optional[List[str]] = None
    label = ""
    tool = ToolInfo(name="test-runner", available=False)

    py_test = find_tool("pytest")
    go_tool = find_tool("go")
    npm_tool = find_tool("npm")

    has_py = _has_python_tests(root)
    has_go = (root / "go.mod").is_file()
    npm_result = _safe_npm_test(root)

    if npm_result and npm_result[0] == "__REJECTED__":
        # A test script exists but is not safe to run.
        return CheckResult(
            key=key, title=title, status=CheckStatus.SKIPPED,
            tool=ToolInfo(name="npm test", available=True, note="script rejected by safety policy"),
            summary="Test script skipped by safety policy",
            detail=f"package.json scripts.test = {npm_result[1]!r}; refusing to run potentially unsafe command.",
            duration_ms=int((time.monotonic() - t0) * 1000),
        )

    if has_go and go_tool:
        argv, label = ["go", "test", "./..."], "go test ./..."
        tool = make_tool_info("go", ["version"], label)
    elif has_go and not go_tool:
        return CheckResult(
            key=key, title=title, status=CheckStatus.SKIPPED,
            tool=ToolInfo(name="go test", available=False, note="go not installed"),
            summary="Go project but go tool unavailable",
            detail="Cannot execute go test: go not on PATH.",
            duration_ms=int((time.monotonic() - t0) * 1000),
        )
    elif has_py and py_test:
        argv, label = [py_test, "-q"], "pytest -q"
        tool = make_tool_info("pytest", ["--version"], label)
    elif has_py and not py_test:
        return CheckResult(
            key=key, title=title, status=CheckStatus.SKIPPED,
            tool=ToolInfo(name="pytest", available=False, note="pytest not installed"),
            summary="Python project but pytest unavailable",
            detail="Cannot execute tests: pytest not on PATH.",
            duration_ms=int((time.monotonic() - t0) * 1000),
        )
    elif npm_result:
        argv, label = npm_result
        tool = make_tool_info("npm", ["--version"], label)
    else:
        return CheckResult(
            key=key, title=title, status=CheckStatus.SKIPPED,
            tool=ToolInfo(name="test-runner", available=False),
            summary="No recognized test framework configuration",
            detail="No go.mod, Python test config, or safe npm test script detected.",
            duration_ms=int((time.monotonic() - t0) * 1000),
        )

    rc, out, timed_out = run_command(argv, str(root), timeout=DEFAULT_TIMEOUT)
    if timed_out:
        return CheckResult(
            key=key, title=title, status=CheckStatus.ERROR, tool=tool,
            summary=f"{label} timed out after {DEFAULT_TIMEOUT}s", detail=out[-2500:],
            duration_ms=int((time.monotonic() - t0) * 1000),
        )
    if rc < 0:
        return CheckResult(
            key=key, title=title, status=CheckStatus.ERROR, tool=tool,
            summary=f"{label} could not be executed", detail=out[-2500:],
            duration_ms=int((time.monotonic() - t0) * 1000),
        )

    # pytest exit codes are not a binary pass/fail. Reporting all non-zero codes
    # as FAIL told a brand-new Python project (pyproject.toml, no tests yet)
    # that its tests had failed when pytest had simply collected nothing -- and
    # the default gate then turned that into exit 4, "cannot confirm safety".
    # 5 = no tests collected -> SKIPPED (nothing ran, which is not a pass);
    # 2/3/4 = interrupted / internal error / usage error -> ERROR.
    if label.startswith("pytest") and rc in (2, 3, 4, 5):
        no_tests = rc == 5
        return CheckResult(
            key=key, title=title,
            status=CheckStatus.SKIPPED if no_tests else CheckStatus.ERROR,
            tool=tool,
            summary=("pytest collected no tests" if no_tests
                     else f"pytest could not complete (exit {rc})"),
            detail=out[-2500:],
            metrics={"exit_code": rc, "command": label},
            duration_ms=int((time.monotonic() - t0) * 1000),
        )

    passed, failed = _parse_counts(out)
    findings = _failure_findings(out, label) if rc != 0 else []
    status = CheckStatus.PASS if rc == 0 else CheckStatus.FAIL
    metrics = {"exit_code": rc, "passed": passed, "failed": failed, "command": label}
    summary = (
        f"{label} passed" + (f" ({passed} test(s))" if passed is not None else "")
        if rc == 0 else
        f"{label} failed (exit {rc})" + (f", {failed} failure(s)" if failed else "")
    )
    return CheckResult(
        key=key, title=title, status=status, tool=tool, summary=summary,
        detail=out[-2500:], findings=findings, metrics=metrics,
        duration_ms=int((time.monotonic() - t0) * 1000),
    )
