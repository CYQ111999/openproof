"""Dependency vulnerability scanning using real tools.

Distinguishes three outcomes that must never be conflated:
- clean (tool ran, no vulnerabilities)           -> PASS
- vulnerabilities found                          -> FAIL / WARNING
- tool missing, network unavailable, or crashed  -> SKIPPED / ERROR

A tool that could not query its database is NEVER reported as "no vulns".
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .models import CheckResult, CheckStatus, Finding, Severity, ToolInfo
from .utils import find_tool, make_tool_info, read_text_safe
from .utils import run_command_stdout_only as run_command  # JSON tools: stdout only

LOCKFILES = {
    "requirements.txt": "python", "requirements-dev.txt": "python",
    "pyproject.toml": "python", "Pipfile.lock": "python", "poetry.lock": "python",
    "package.json": "node", "package-lock.json": "node", "yarn.lock": "node",
    "pnpm-lock.yaml": "node", "go.mod": "go", "Cargo.toml": "rust",
    "Cargo.lock": "rust", "Gemfile.lock": "ruby",
}


def detect_manifests(project_path: str) -> List[str]:
    """Return manifest files present at the project root."""
    root = Path(project_path).resolve()
    found = []
    for name in LOCKFILES:
        if (root / name).is_file():
            found.append(name)
    return sorted(found)


def _determine_severity(value: object) -> Severity:
    s = str(value).lower()
    if s in ("critical", "crITICAL".lower()):
        return Severity.CRITICAL
    if s == "high":
        return Severity.HIGH
    if s == "moderate" or s == "medium":
        return Severity.MEDIUM
    if s == "low":
        return Severity.LOW
    return Severity.MEDIUM


def _npm_audit(root: Path) -> Optional[CheckResult]:
    if not (root / "package.json").exists():
        return None
    npm = find_tool("npm")
    if not npm:
        return CheckResult(
            key="dependencies", title="Dependency Audit", status=CheckStatus.SKIPPED,
            tool=ToolInfo(name="npm audit", available=False, note="npm not installed"),
            summary="npm not available", detail="Cannot audit Node dependencies without npm.",
        )
    tool = make_tool_info("npm", ["--version"], "npm audit --json")
    rc, out, timed_out = run_command(
        [npm, "audit", "--json"], str(root), timeout=180,
    )
    if timed_out or rc < 0:
        return CheckResult(
            key="dependencies", title="Dependency Audit", status=CheckStatus.ERROR,
            tool=tool, summary="npm audit failed to complete", detail=out[-2000:],
        )
    findings: List[Finding] = []
    try:
        data = json.loads(out)
        err = (data.get("error") or {}) if isinstance(data, dict) else {}
        if err:
            code = str(err.get("code", ""))
            if code == "ENOLOCK":
                # A missing lockfile is a precondition, not a tool failure:
                # nothing was queried, so SKIPPED is the honest status. But npm
                # reports the SAME code for a lockfile it cannot parse, and
                # claiming "requires a package-lock.json" while one exists is a
                # misleading diagnosis -- that case is an ERROR, not a skip.
                if any((root / lf).exists() for lf in
                       ("package-lock.json", "npm-shrinkwrap.json", "yarn.lock", "pnpm-lock.yaml")):
                    return CheckResult(
                        key="dependencies", title="Dependency Audit",
                        status=CheckStatus.ERROR, tool=tool,
                        summary=("npm found a lockfile it could not read "
                                 "(invalid or unsupported format); Node dependencies not audited"),
                        detail=str(err)[:2000],
                    )
                return CheckResult(
                    key="dependencies", title="Dependency Audit",
                    status=CheckStatus.SKIPPED, tool=tool,
                    summary="No package-lock.json; npm audit cannot run (Node dependencies not audited)",
                    detail=str(err)[:2000],
                )
            network_err = "ENOTFOUND" in code or "network" in str(err).lower() or "EAI_AGAIN" in code
            return CheckResult(
                key="dependencies", title="Dependency Audit",
                status=CheckStatus.ERROR,
                tool=tool,
                summary=("npm audit could not reach the advisory database"
                         if network_err else "npm audit could not complete")
                        + f" ({code or 'error'})",
                detail=str(err)[:2000],
            )
        vulns = data.get("vulnerabilities", {}) if isinstance(data, dict) else {}
        for name, info in vulns.items():
            if not isinstance(info, dict):
                continue
            sev = _determine_severity(info.get("severity"))
            via = info.get("via", [])
            ids = []
            for v in via:
                if isinstance(v, dict) and v.get("source"):
                    ids.append(str(v.get("source")))
                elif isinstance(v, str):
                    ids.append(v)
            findings.append(
                Finding(
                    tool="npm audit", category="vulnerable-dependency",
                    severity=sev,
                    message=f"{name}: {info.get('title', 'known vulnerability')} "
                            f"(range: {info.get('range', '?')}; advisories: {', '.join(ids[:3]) or '-'})",
                    file="package.json", line=None, evidence=None, confidence="high",
                )
            )
    except json.JSONDecodeError:
        return CheckResult(
            key="dependencies", title="Dependency Audit", status=CheckStatus.ERROR,
            tool=tool, summary="npm audit returned non-JSON output", detail=out[-2000:],
        )

    status = CheckStatus.FAIL if findings else CheckStatus.PASS
    return CheckResult(
        key="dependencies", title="Dependency Audit", status=status, tool=tool,
        summary=(f"{len(findings)} vulnerable dependency/dependencies"
                 if findings else "No known dependency vulnerabilities (npm audit)"),
        detail=out[-1500:], findings=findings,
        metrics={"manifest": "package.json", "vulnerabilities": len(findings)},
    )


def _pip_audit(root: Path) -> Optional[CheckResult]:
    manifests = [m for m in detect_manifests(str(root))
                 if m in ("requirements.txt", "requirements-dev.txt", "pyproject.toml")]
    if not manifests:
        return None
    if not find_tool("pip-audit"):
        return CheckResult(
            key="dependencies", title="Dependency Audit", status=CheckStatus.SKIPPED,
            tool=ToolInfo(name="pip-audit", available=False, note="pip-audit not installed"),
            summary="pip-audit not available; Python deps not audited",
            detail="Cannot claim Python dependencies are safe without pip-audit.",
        )
    tool = make_tool_info("pip-audit", ["--version"])
    # `-r` only accepts a requirements file. Passing pyproject.toml there made
    # pip-audit print a usage error, which OpenProof reported as ERROR on every
    # pyproject-only project. A project path is the supported form for PEP 621
    # projects ("pip-audit <project_path>").
    req_files = [m for m in manifests if m.startswith("requirements")]
    if req_files:
        manifest_name = req_files[0]
        argv = ["pip-audit", "-r", str(root / manifest_name), "-f", "json"]
    else:
        manifest_name = "pyproject.toml"
        argv = ["pip-audit", ".", "-f", "json"]
    rc, out, timed_out = run_command(argv, str(root), timeout=240)
    if timed_out or rc < 0:
        return CheckResult(
            key="dependencies", title="Dependency Audit", status=CheckStatus.ERROR,
            tool=tool, summary="pip-audit failed to complete", detail=out[-2000:],
        )
    findings: List[Finding] = []
    try:
        data = json.loads(out)
        for row in data.get("dependencies", []) if isinstance(data, dict) else []:
            for v in row.get("vulns", []):
                findings.append(
                    Finding(
                        tool="pip-audit", category="vulnerable-dependency",
                        severity=Severity.HIGH,
                        message=f"{row.get('name')} {row.get('version')}: "
                                f"{v.get('id', 'advisory')} "
                                f"(affected: {v.get('ranges', '?')})",
                        file=manifest_name, confidence="high",
                    )
                )
    except json.JSONDecodeError:
        # pip-audit writes human text on some versions; do not fabricate a pass.
        return CheckResult(
            key="dependencies", title="Dependency Audit", status=CheckStatus.ERROR,
            tool=tool, summary="pip-audit output not parseable", detail=out[-2000:],
        )
    status = CheckStatus.FAIL if findings else CheckStatus.PASS
    return CheckResult(
        key="dependencies", title="Dependency Audit", status=status, tool=tool,
        summary=(f"{len(findings)} known vulnerable Python package(s)"
                 if findings else "No known vulnerable Python packages (pip-audit)"),
        detail=out[-1500:], findings=findings,
        metrics={"manifest": manifest_name, "vulnerabilities": len(findings)},
    )


def _relative_path(root: Path, raw: str) -> str:
    """Normalize an absolute tool-reported path to a repo-relative posix path."""
    if not raw:
        return ""
    try:
        return Path(raw).resolve().relative_to(root.resolve()).as_posix()
    except (ValueError, OSError):
        return str(raw).replace("\\", "/")


def _osv_scan(root: Path, manifests: List[str]) -> Optional[CheckResult]:
    """Use OSV-Scanner if available (covers go.mod, Cargo, others)."""
    if not find_tool("osv-scanner"):
        return None
    osv_tool = find_tool("osv-scanner")
    if not osv_tool:
        return None
    tool = make_tool_info("osv-scanner", ["--version"])
    # osv-scanner parses a Windows absolute path as "<extractor>:<path>" and
    # fails. Use paths RELATIVE to the project root (run_command sets cwd).
    # --no-resolve avoids registry queries for transitive dependencies. Those
    # queries fail behind restricted proxies; without this flag the scanner
    # returns rc=127 and no verdict. The limitation is stated in the detail.
    args = [osv_tool, "scan", "source", "--format", "json", "--no-resolve", "--lockfile"]
    # osv-scanner cannot parse a bare package.json (it needs package-lock.json
    # etc.). Feeding it one makes the whole run fail with rc=127. Exclude it.
    osv_supported = ("requirements.txt", "pyproject.toml", "go.mod", "Cargo.toml",
                     "package-lock.json", "yarn.lock", "pnpm-lock.yaml",
                     "Gemfile.lock", "pom.xml", "gradle.lockfile")
    lockfiles = [m for m in manifests if m in osv_supported and (root / m).is_file()]
    if not lockfiles:
        return None
    args += lockfiles
    rc, out, timed_out = run_command(args, str(root), timeout=240)
    # rc=1 means vulnerabilities were found, not a tool failure.
    if timed_out or rc < 0 or rc > 1:
        return CheckResult(
            key="dependencies", title="Dependency Audit", status=CheckStatus.ERROR,
            tool=tool, summary="osv-scanner failed", detail=out[-2000:],
        )
    findings: List[Finding] = []
    try:
        data = json.loads(out)
        for res in data.get("results", []):
            for pkg in res.get("packages", []):
                for v in pkg.get("vulnerabilities", []):
                    findings.append(
                        Finding(
                            tool="osv-scanner", category="vulnerable-dependency",
                            severity=_determine_severity((v.get("database_specific") or {}).get("severity", "MEDIUM")),
                            message=f"{v.get('id')}: {pkg.get('package', {}).get('name', '?')} "
                                    f"@{pkg.get('package', {}).get('version', '?')}",
                            file=_relative_path(root, res.get("source", {}).get("path")),
                            confidence="high",
                        )
                    )
    except json.JSONDecodeError:
        return CheckResult(
            key="dependencies", title="Dependency Audit", status=CheckStatus.ERROR,
            tool=tool, summary="osv-scanner output not parseable", detail=out[-2000:],
        )
    status = CheckStatus.FAIL if findings else CheckStatus.PASS
    return CheckResult(
        key="dependencies", title="Dependency Audit", status=status, tool=tool,
        summary=(f"{len(findings)} OSV vulnerability/ies" if findings
                 else "No OSV vulnerabilities (osv-scanner)"),
        detail=out[-1500:] + "\nNote: transitive dependency resolution disabled (--no-resolve); only listed packages audited.",
        findings=findings,
        metrics={"vulnerabilities": len(findings)},
    )


def _merge_results(results: List[CheckResult]) -> CheckResult:
    """Merge multiple dependency-audit results into one honest CheckResult.

    Worst status wins: FAIL > ERROR > WARNING > PASS > SKIPPED is NOT used
    blindly. Any ERROR/SKIPPED family is surfaced in the detail and note, and
    the overall status becomes ERROR if any auditor errored, otherwise FAIL if
    any found vulnerabilities, otherwise PASS only if every family ran clean.
    """
    status_order = [CheckStatus.FAIL, CheckStatus.ERROR, CheckStatus.WARNING,
                    CheckStatus.PASS, CheckStatus.SKIPPED]
    statuses = {r.status for r in results}
    if CheckStatus.ERROR in statuses:
        status = CheckStatus.ERROR
    elif CheckStatus.FAIL in statuses:
        status = CheckStatus.FAIL
    elif CheckStatus.WARNING in statuses:
        status = CheckStatus.WARNING
    elif CheckStatus.SKIPPED in statuses:
        status = CheckStatus.SKIPPED
    else:
        status = CheckStatus.PASS

    findings: List[Finding] = []
    for r in results:
        findings.extend(r.findings)
    names = ", ".join(r.tool.name for r in results)
    incomplete = [f"{r.tool.name}={r.status.value}" for r in results
                  if r.status in (CheckStatus.SKIPPED, CheckStatus.ERROR)]
    detail = " | ".join(f"{r.tool.name}: {r.summary}" for r in results)
    if incomplete:
        detail += " | Not completed: " + ", ".join(incomplete)
    tool = ToolInfo(
        name="multi-auditor",
        version=", ".join(f"{r.tool.name}={r.tool.version}" for r in results if r.tool.version) or None,
        available=True, command=names,
        note="Some auditors did not complete: " + ", ".join(incomplete) if incomplete else None,
    )
    uncovered_note = next(
        (r.summary for r in results if r.tool.name == "uncovered-manifests"), ""
    )
    # When an auditor did not complete, its reason is the actionable part --
    # "1 auditor(s): ERROR; 0 finding(s)" told the user nothing about what to fix.
    blockers = [r for r in results if r.status == status]
    if status in (CheckStatus.ERROR, CheckStatus.SKIPPED) and blockers:
        # The status is already shown next to this summary; repeat only the
        # reason, which is what the user can act on.
        summary = blockers[0].summary
        if findings:
            summary += f" ({len(findings)} finding(s) from other auditors)"
    else:
        summary = f"{len(results)} auditor(s): {status.value}; {len(findings)} finding(s)"
    if uncovered_note and uncovered_note not in summary:
        summary += f" -- {uncovered_note}"
    return CheckResult(
        key="dependencies", title="Dependency Audit", status=status, tool=tool,
        summary=summary, detail=detail, findings=findings,
        metrics={"auditors": [r.tool.name for r in results],
                 "vulnerabilities": len(findings),
                 "incomplete": incomplete},
    )


def scan(project_path: str) -> CheckResult:
    """Audit dependencies. Reports SKIPPED when no tool can perform the audit."""
    t0 = time.monotonic()
    root = Path(project_path).resolve()
    manifests = detect_manifests(project_path)
    key, title = "dependencies", "Dependency Audit"

    if not manifests:
        return CheckResult(
            key=key, title=title, status=CheckStatus.SKIPPED,
            tool=ToolInfo(name="multi-tool", available=False),
            summary="No recognized dependency manifest found",
            detail="Checked for requirements.txt, pyproject.toml, package.json, go.mod, Cargo.toml; none present.",
            duration_ms=int((time.monotonic() - t0) * 1000),
        )

    # Audit EVERY manifest family present. Auditing only the first one silently
    # drops vulnerabilities in the others (e.g. a project with both npm and
    # Python dependencies reported "clean" after only npm was checked).
    results: List[CheckResult] = []
    audited_families: set = set()
    if any(m in manifests for m in ("package.json", "package-lock.json", "yarn.lock", "pnpm-lock.yaml")):
        r = _npm_audit(root)
        if r:
            results.append(r)
            if r.status != CheckStatus.SKIPPED:
                audited_families.add("node")
    py_manifests = [m for m in manifests if m in ("requirements.txt", "pyproject.toml")]
    if py_manifests:
        r = _pip_audit(root)
        if r:
            results.append(r)
            if r.status != CheckStatus.SKIPPED:
                audited_families.add("python")

    # OSV is a general fallback. Run it when a manifest family has no auditor
    # yet (missing tool, or a language npm/pip-audit cannot cover such as
    # go.mod / Cargo.toml / Gemfile.lock), not only when everything was
    # skipped. Otherwise a polyglot project would report "clean" while its Go
    # or Rust dependencies were never looked at.
    uncovered = [m for m in manifests if LOCKFILES.get(m) not in audited_families]
    if uncovered:
        r = _osv_scan(root, manifests)
        if r:
            results.append(r)
            if r.status in (CheckStatus.PASS, CheckStatus.WARNING, CheckStatus.FAIL):
                osv_covered = {
                    "requirements.txt", "pyproject.toml", "go.mod", "Cargo.toml",
                    "package-lock.json", "yarn.lock", "pnpm-lock.yaml",
                    "Gemfile.lock", "pom.xml", "gradle.lockfile",
                }
                uncovered = [m for m in uncovered if m not in osv_covered]

    if uncovered:
        # Be explicit: these manifests exist but no database was queried for
        # them. A SKIPPED sub-result keeps the overall verdict honest instead
        # of letting another auditor's PASS imply full coverage.
        results.append(CheckResult(
            key=key, title=title, status=CheckStatus.SKIPPED,
            tool=ToolInfo(name="uncovered-manifests", available=False,
                          note="no auditor covered these manifests"),
            summary=f"{len(uncovered)} manifest(s) not audited: {', '.join(uncovered)}",
            detail=("No installed auditor can query advisories for: "
                    f"{', '.join(uncovered)}. Their dependencies are NOT verified."),
            metrics={"uncovered_manifests": uncovered},
        ))

    if results:
        merged = _merge_results(results)
        merged.duration_ms = int((time.monotonic() - t0) * 1000)
        return merged

    # Manifests exist but no auditor is installed.
    tool_names = [n for n in ("npm audit", "pip-audit", "osv-scanner") if not find_tool(n.split()[0])]
    result = CheckResult(
        key=key, title=title, status=CheckStatus.SKIPPED,
        tool=ToolInfo(name="multi-tool", available=False,
                      note="No dependency auditor installed"),
        summary="Dependency manifests found but no auditor available",
        detail=f"Manifests: {', '.join(manifests)}. Missing tools: {', '.join(tool_names)}. "
               "Not reporting 'no vulnerabilities' because no database was queried.",
        metrics={"manifests": manifests},
    )
    result.duration_ms = int((time.monotonic() - t0) * 1000)
    return result
