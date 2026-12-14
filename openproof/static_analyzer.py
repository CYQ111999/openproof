"""Static analysis using real, per-language tools.

Rules:
- Pick tools by detected language, only from a fixed allowlist.
- A tool that is not installed -> SKIPPED (never PASS, never crash).
- Non-zero exit with parsed issues -> FAIL/WARNING based on severity.
- Tool crash / timeout -> ERROR, distinct from a clean pass.
- Never auto-fixes or modifies the scanned project.
"""

from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .models import CheckResult, CheckStatus, Finding, Severity, ToolInfo
from .utils import (find_tool, language_of, make_tool_info, run_command,
                    redact_secrets_in_text)

# Parse "path:line[:col]: message" style output, the common format of these tools.
_LINE_RE = re.compile(r"^(?P<file>.+?):(?P<line>\d+)(?::\d+)?:?\s*(?P<msg>.*)$")


def _parse_lines(output: str, tool_name: str, default_sev: Severity) -> List[Finding]:
    findings: List[Finding] = []
    for raw in output.splitlines():
        line = raw.strip()
        if not line:
            continue
        m = _LINE_RE.match(line)
        if m:
            msg = m.group("msg")
            sev = default_sev
            low = msg.lower()
            if "error" in low or "[e" in low[:4]:
                sev = Severity.HIGH
            elif "warning" in low or "[w" in low[:4]:
                sev = Severity.MEDIUM
            findings.append(
                Finding(
                    tool=tool_name,
                    category="static-analysis",
                    severity=sev,
                    # bandit echoes the literal credential it flagged
                    # ("Possible hardcoded password: '...'"), so redact at the
                    # source: findings feed reports AND recommendations.
                    message=redact_secrets_in_text(msg[:300]) or "static analysis issue",
                    file=m.group("file"),
                    line=int(m.group("line")),
                    evidence=None,
                    confidence="high",
                )
            )
        elif re.match(r"^[^ ]+:\d+:\d+:", raw):
            findings.append(
                Finding(tool=tool_name, category="static-analysis",
                        severity=default_sev,
                        message=redact_secrets_in_text(raw[:300]), confidence="high")
            )
    return findings


def _run_tool(
    args: List[str], cwd: Path, tool: ToolInfo, key: str, title: str,
    cwd_override: Optional[Path] = None, timeout: int = 180,
) -> CheckResult:
    rc, out, timed_out = run_command(args, str(cwd_override or cwd), timeout=timeout)
    if timed_out or rc < 0:
        return CheckResult(
            key=key, title=title, status=CheckStatus.ERROR, tool=tool,
            summary=f"{tool.name} failed to complete (rc={rc})", detail=out[-2500:],
        )
    findings = _parse_lines(out, tool.name, Severity.MEDIUM)
    if rc == 0 and not findings:
        status = CheckStatus.PASS
        summary = f"{tool.name} reported no issues"
    elif findings:
        status = CheckStatus.FAIL if any(
            f.severity in (Severity.HIGH, Severity.CRITICAL) for f in findings
        ) else CheckStatus.WARNING
        summary = f"{tool.name} reported {len(findings)} issue(s)"
    else:
        # Non-zero with unparseable output: do NOT call it a pass.
        status = CheckStatus.ERROR
        summary = f"{tool.name} exited {rc} with unparseable output"
    return CheckResult(
        key=key, title=title, status=status, tool=tool, summary=summary,
        detail=out[-2500:], findings=findings,
        metrics={"exit_code": rc, "tool": tool.name},
    )


def detect_languages(project_path: str, changed_files: List[str]) -> Dict[str, List[str]]:
    """Group changed files by language bucket."""
    by_lang: Dict[str, List[str]] = {}
    for f in changed_files:
        lang = language_of(f)
        by_lang.setdefault(lang, []).append(f)
    return by_lang


def scan(project_path: str, changed_files: List[str]) -> CheckResult:
    """Run available static analyzers for the languages present in changes."""
    t0 = time.monotonic()
    root = Path(project_path).resolve()
    by_lang = detect_languages(project_path, changed_files)
    key, title = "static", "Static Analysis"

    if not changed_files:
        return CheckResult(
            key=key, title=title, status=CheckStatus.SKIPPED,
            tool=ToolInfo(name="multi-tool", available=False),
            summary="No changed files to analyze",
            detail="Static analysis skipped: no source files in scope.",
            duration_ms=int((time.monotonic() - t0) * 1000),
        )

    all_findings = []
    ran: List[str] = []
    skipped: List[Tuple[str, str]] = []
    errors: List[str] = []
    details: List[str] = []
    tools_meta: List[ToolInfo] = []

    # Python: ruff (preferred), then bandit.
    if by_lang.get("python"):
        pyfiles = [f for f in by_lang["python"] if f.endswith(".py")]
        if find_tool("ruff"):
            tool = make_tool_info("ruff", ["--version"])
            tools_meta.append(tool)
            res = _run_tool(
                ["ruff", "check", "--output-format", "concise", *pyfiles],
                root, tool, key, title,
            )
            ran.append("ruff")
            all_findings += res.findings
            details.append(res.summary)
            if res.status == CheckStatus.ERROR:
                errors.append("ruff: " + res.summary)
        else:
            skipped.append(("ruff", "not installed"))
        if find_tool("bandit"):
            tool = make_tool_info("bandit", ["--version"])
            tools_meta.append(tool)
            res = _run_tool(
                ["bandit", "-q", "-f", "custom", "--msg-template",
                 "{abspath}:{line}: {msg}", *pyfiles],
                root, tool, key, title,
            )
            ran.append("bandit")
            all_findings += res.findings
            details.append(res.summary)
            if res.status == CheckStatus.ERROR:
                errors.append("bandit: " + res.summary)
        else:
            skipped.append(("bandit", "not installed"))

    # Go: go vet on the packages containing changed files.
    # `go vet` requires a module (go.mod); running it without one produces a
    # "cannot find main module" error that is not a real code finding.
    has_go_mod = (root / "go.mod").is_file()
    if by_lang.get("go") and find_tool("go") and has_go_mod:
        tool = make_tool_info("go", ["version"], "go vet")
        tools_meta.append(tool)
        dirs = sorted({str(Path(f).parent) for f in by_lang["go"]})
        targets = ["." if d in (".", "") else "./" + d for d in dirs]
        res = _run_tool(["go", "vet", *targets], root, tool, key, title)
        ran.append("go vet")
        all_findings += res.findings
        details.append(res.summary)
        if res.status == CheckStatus.ERROR:
            errors.append("go vet: " + res.summary)
    elif by_lang.get("go") and not find_tool("go"):
        skipped.append(("go vet", "go not installed"))
    elif by_lang.get("go") and not has_go_mod:
        skipped.append(("go vet", "no go.mod (module mode required)"))

    # JS/TS: only if the project already has an eslint config (don't impose one).
    if by_lang.get("javascript") or by_lang.get("typescript"):
        js_files = by_lang.get("javascript", []) + by_lang.get("typescript", [])
        has_cfg = any((root / c).exists() for c in (
            ".eslintrc", ".eslintrc.json", ".eslintrc.js", "eslint.config.js",
            "eslint.config.mjs", ".eslintrc.cjs",
        ))
        if find_tool("eslint") and has_cfg:
            tool = make_tool_info("eslint", ["--version"])
            tools_meta.append(tool)
            res = _run_tool(["eslint", "-f", "unix", *js_files], root, tool, key, title)
            ran.append("eslint")
            all_findings += res.findings
            details.append(res.summary)
            if res.status == CheckStatus.ERROR:
                errors.append("eslint: " + res.summary)
        else:
            skipped.append(("eslint", "not installed or no project config"))

    # Determine status: coverage-aware. If nothing ran -> SKIPPED.
    if not ran:
        return CheckResult(
            key=key, title=title, status=CheckStatus.SKIPPED,
            tool=ToolInfo(name="multi-tool", available=False,
                          note="; ".join(f"{t}: {r}" for t, r in skipped) or "no applicable tool"),
            summary="No static analysis tool available for changed languages",
            detail="Tool availability: " + "; ".join(f"{t}: {r}" for t, r in skipped),
            duration_ms=int((time.monotonic() - t0) * 1000),
            metrics={"languages": list(by_lang.keys())},
        )

    # ERROR takes precedence: a failed/timeout tool means this check did not
    # complete, so it must NOT be downgraded to WARNING/FAIL by another tool's
    # findings. Findings are still reported, but coverage is honestly ERROR.
    if errors:
        status = CheckStatus.ERROR
    elif all_findings:
        status = CheckStatus.FAIL if any(
            f.severity in (Severity.HIGH, Severity.CRITICAL) for f in all_findings
        ) else CheckStatus.WARNING
    else:
        status = CheckStatus.PASS

    tool = ToolInfo(
        name="multi-tool",
        version=", ".join(f"{t.name}={t.version}" for t in tools_meta) or None,
        available=True,
        command=", ".join(ran),
        note="; ".join(f"{t}: {r}" for t, r in skipped) if skipped else None,
    )
    return CheckResult(
        key=key, title=title, status=status, tool=tool,
        summary=("; ".join(details) if details else f"Ran {', '.join(ran)}")[:300],
        detail=" | ".join(details + errors + [f"SKIPPED {t}: {r}" for t, r in skipped]),
        findings=all_findings,
        duration_ms=int((time.monotonic() - t0) * 1000),
        metrics={"ran": ran, "skipped": [t for t, _ in skipped],
                 "languages": list(by_lang.keys())},
    )
