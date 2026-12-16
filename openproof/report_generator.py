"""Markdown and JSON report generation from a ScanResult."""

from __future__ import annotations

import json
from pathlib import Path
from typing import List, Optional

from .baseline import render_acknowledged
from .models import CheckResult, CheckStatus, ScanResult
from .privacy import redact_result
from .report_io import ReportWriteError, describe_os_error, write_text_files
from .sarif import render_sarif
from .utils import redact_secrets_in_text


def redact_result_secrets(result: ScanResult) -> ScanResult:
    """Remove secret-shaped tokens from every free-text field of a result.

    Defense in depth: findings are redacted where they are created, but raw
    tool output and third-party messages still pass through here before any
    report (Markdown, JSON, stdout) is produced.
    """
    for check in result.checks.values():
        check.summary = redact_secrets_in_text(check.summary) or ""
        check.detail = redact_secrets_in_text(check.detail) or ""
        for finding in check.findings:
            finding.message = redact_secrets_in_text(finding.message) or ""
            finding.evidence = redact_secrets_in_text(finding.evidence)
    result.recommendations = [
        redact_secrets_in_text(rec) or "" for rec in result.recommendations
    ]
    return result


def _safe_detail(text: str) -> str:
    """Backward-compatible alias for :func:`redact_secrets_in_text`."""
    return redact_secrets_in_text(text)

STATUS_ICON = {
    CheckStatus.PASS: "PASS",
    CheckStatus.WARNING: "WARNING",
    CheckStatus.FAIL: "FAIL",
    CheckStatus.SKIPPED: "SKIPPED",
    CheckStatus.ERROR: "ERROR",
}


# Actionable, per-check advice. Generic "install/enable the tool" text was
# wrong for projects where there is simply nothing to audit (no manifest) and
# useless for users who do not know WHICH tool to install.
_CHECK_HINT = {
    "secrets": "Install gitleaks for higher-fidelity detection, then re-scan.",
    "static": "Install ruff and/or bandit for Python (or the project's own linter), then re-scan.",
    "dependencies": "Install pip-audit / npm / osv-scanner and add a lockfile, then re-scan.",
    "tests": "Install pytest (Python), or use `go test ./...` / `npm test` for Go/Node projects.",
}


def build_recommendations(result: ScanResult) -> List[str]:
    """Derive fix suggestions strictly from findings / skipped checks."""
    recs: List[str] = []
    for key in ("secrets", "static", "dependencies", "tests"):
        check = result.checks.get(key)
        if not check:
            continue
        if check.status in (CheckStatus.SKIPPED, CheckStatus.ERROR):
            if "No recognized dependency manifest" in check.summary:
                # Nothing to audit: telling the user to install a tool would
                # send them chasing a check that cannot produce a result.
                recs.append(
                    f"[{key}] Nothing to audit: {check.summary}. "
                    "Add requirements.txt / package-lock.json / go.mod if the "
                    "project really has dependencies."
                )
            else:
                hint = _CHECK_HINT.get(key, "Install/enable the tool before trusting this area.")
                recs.append(
                    f"[{key}] Check did not run ({check.status.value}): "
                    f"{check.summary}. {hint}"
                )
        for f in check.findings[:10]:
            loc = f"{f.file}:{f.line}" if f.file and f.line else (f.file or "unknown location")
            recs.append(f"[{key}] {f.severity.value} at {loc}: {f.message}")
    if result.risk and result.risk.coverage_percent < 75:
        recs.append(
            f"[coverage] Only {result.risk.coverage_percent}% of checks executed; "
            "results are incomplete. Install the missing tools above and re-scan."
        )
    if not recs:
        recs.append("No concrete issues found in the checks that executed. "
                    "Review the coverage section before relying on this result.")
    return recs


def render_markdown(result: ScanResult, recommendations: List[str]) -> str:
    """Render the full 13-section Markdown report."""
    risk = result.risk
    lines: List[str] = []
    add = lines.append

    add("# OpenProof Audit Report")
    add("")
    # 1) project info
    add("## 1. Project Information")
    add("")
    add(f"- **Path:** `{result.project_path}`")
    add(f"- **Tool:** OpenProof {result.tool_version}")
    add(f"- **Schema:** `{result.schema_version}`")
    if result.git.branch:
        add(f"- **Branch:** `{result.git.branch}`")
    if result.git.base:
        add(f"- **Base:** `{result.git.base}`")
    add("")

    # 2) scan time
    add("## 2. Scan Time")
    add("")
    add(f"- `{result.scan_time}`")
    add("")

    # 3) git change overview
    add("## 3. Git Change Overview")
    add("")
    g = result.git
    if not g.is_repo:
        add(f"_No git repository detected. {g.note}_")
    else:
        adds = sum(f.additions for f in g.files)
        dels = sum(f.deletions for f in g.files)
        add(f"- **Changed files:** {len(g.files)}")
        add(f"- **Lines:** +{adds} / -{dels}")
        add(f"- **Excluded binary:** {g.excluded_binary}, **oversized:** {g.excluded_oversized}")
        if g.note:
            add(f"- **Note:** {g.note}")
        add("")
        add("| File | Type | Language | + | - |")
        add("|---|---|---|---:|---:|")
        for f in g.files[:60]:
            add(f"| `{f.path}` | {f.change_type} | {f.language} | {f.additions} | {f.deletions} |")
        if len(g.files) > 60:
            add(f"| _... {len(g.files) - 60} more_ | | | | |")
    add("")

    # 4) tools & versions
    add("## 4. Tools & Versions")
    add("")
    add("| Check | Tool | Version | Available | Ran |")
    add("|---|---|---|---|---|")
    for key in ("secrets", "static", "dependencies", "tests"):
        c = result.checks.get(key)
        if not c:
            continue
        ran = c.status in (CheckStatus.PASS, CheckStatus.WARNING, CheckStatus.FAIL, CheckStatus.ERROR)
        add(f"| {c.title} | `{c.tool.name}` | {c.tool.version or '-'} | "
            f"{'yes' if c.tool.available else 'no'} | {'yes' if ran else 'no'} |")
    git_check = result.checks.get("git_changes")
    if git_check:
        add(f"| Git Changes | `{git_check.tool.name}` | {git_check.tool.version or '-'} | "
            f"{'yes' if git_check.tool.available else 'no'} | yes |")
    add("")

    # 5-8) each check
    sections = [
        (5, "Secret Detection", "secrets"),
        (6, "Static Analysis", "static"),
        (7, "Dependency Vulnerabilities", "dependencies"),
        (8, "Automated Tests", "tests"),
    ]
    for num, label, key in sections:
        add(f"## {num}. {label}")
        add("")
        c = result.checks.get(key)
        if not c:
            add("_Check not run._")
            add("")
            continue
        add(f"- **Status:** {STATUS_ICON.get(c.status, c.status.value)}")
        add(f"- **Summary:** {c.summary}")
        if key == "secrets" and "baseline_status" in c.metrics:
            m = c.metrics
            ack_count = len(m.get("acknowledged_findings") or [])
            raw = m.get("baseline_raw_findings", len(c.findings) + ack_count)
            add(f"- **Findings:** raw {raw}, acknowledged {ack_count}, "
                f"effective {len(c.findings)} — only effective findings can block the gate")
            add(f"- **Baseline status:** {m['baseline_status']}"
                + (f"; sha256 `{m['baseline_file_sha256']}`"
                   if m.get("baseline_file_sha256") else ""))
            if m.get("baseline_conflict"):
                add(f"- **Baseline conflict:** {m['baseline_conflict']} "
                    "— no baseline entries were applied")
            if m.get("baseline_warning"):
                add(f"- **Baseline warning:** {m['baseline_warning']}")
        if c.tool.note:
            add(f"- **Tool note:** {c.tool.note}")
        if c.detail:
            add(f"- **Detail:** {_safe_detail(c.detail)[:1500].replace(chr(10), ' ')}")
        add("")
        if c.findings:
            add("| Severity | Confidence | File | Line | Message |")
            add("|---|---|---|---:|---|")
            for f in c.findings[:40]:
                evidence = f" — evidence: `{f.evidence}`" if f.evidence else ""
                add(f"| {f.severity.value} | {f.confidence} | `{f.file or '-'}` | "
                    f"{f.line or '-'} | {f.message[:200]}{evidence} |")
            if len(c.findings) > 40:
                add(f"| _... {len(c.findings) - 40} more findings in JSON_ | | | | | |")
        else:
            add("_No findings reported by the tool that ran._")
        if key == "secrets":
            lines.extend(render_acknowledged(c))
        add("")

    # 9) risk level
    add("## 9. Risk Assessment")
    add("")
    if risk:
        add(f"### Overall: {risk.overall.value}")
        add("")
        add("| Dimension | Level | Reason |")
        add("|---|---|---|")
        for d in risk.dimensions:
            add(f"| {d.label} | {d.level.value} | {d.reason[:300]} |")
        add("")
        add(f"**Rationale:** {risk.rationale}")
    else:
        add("_Risk assessment unavailable._")
    add("")

    # 10) coverage
    add("## 10. Check Coverage")
    add("")
    if risk:
        add(f"- **Executed:** {risk.executed}/{risk.total} ({risk.coverage_percent}%)")
        add(f"- **Not executed:** {', '.join(risk.skipped_keys) if risk.skipped_keys else 'none'}")
        add("")
        add("> SKIPPED and ERROR are never counted as PASS. Low coverage means "
            "the result cannot be treated as a safety certificate.")
    add("")

    # 11) issues & locations (cross-check list)
    add("## 11. Issues & Locations")
    add("")
    any_finding = False
    shown = 0
    MAX_LISTED = 200
    for c in result.checks.values():
        for f in c.findings:
            any_finding = True
            if shown >= MAX_LISTED:
                continue
            shown += 1
            loc = f"{f.file}:{f.line}" if f.file and f.line else (f.file or "-")
            add(f"- **{f.severity.value}** [{c.key}] `{loc}` — {f.message[:200]}")
    if not any_finding:
        add("_No concrete issues reported by tools that executed._")
    elif shown >= MAX_LISTED:
        total = sum(len(c.findings) for c in result.checks.values())
        add("")
        add(f"_... {total - shown} more finding(s) are in the JSON report only; "
            f"this list is capped at {MAX_LISTED} to keep the Markdown usable._")
    add("")

    # 12) recommendations
    add("## 12. Fix Recommendations")
    add("")
    for rec in recommendations:
        add(f"- {rec}")
    add("")

    # 13) incomplete checks
    add("## 13. Incomplete Checks & Reasons")
    add("")
    incomplete = [c for c in result.checks.values()
                  if c.status in (CheckStatus.SKIPPED, CheckStatus.ERROR)]
    if not incomplete:
        add("_All checks executed. No incomplete checks._")
    else:
        for c in incomplete:
            add(f"- **{c.title}** — {c.status.value}: {c.summary}")
            if c.detail:
                add(f"  - Reason: {_safe_detail(c.detail)[:400].replace(chr(10), ' ')}")
    add("")
    add("---")
    add("")
    add("_Generated by OpenProof. Reports evidence from real local tools only; "
        "it does not upload your code._")
    add("")

    return "\n".join(lines)


def _prepare_sarif_path(sarif_path) -> Path:
    """Resolve and validate the SARIF output target, creating its directory."""
    target = Path(sarif_path).resolve()
    if target.exists() and target.is_dir():
        raise NotADirectoryError(f"SARIF output path is a directory: {target}")
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise ReportWriteError(
            f"could not create the SARIF output directory ({describe_os_error(exc)})",
            path=target,
        ) from exc
    return target


def write_sarif(result: ScanResult, sarif_path, include_path: bool = False) -> Path:
    """Write one SARIF 2.1.0 file atomically, with the same privacy contract.

    Secrets and local paths are redacted first (unless ``include_path=True``),
    the document is rendered in memory, then staged and replaced through
    :mod:`openproof.report_io` -- a write failure raises
    :class:`ReportWriteError` and never leaves a half-written file behind.
    """
    redact_result_secrets(result)
    redact_result(result, include_path=include_path)
    payload = render_sarif(result, include_path=include_path)
    target = _prepare_sarif_path(sarif_path)
    write_text_files([(target, payload)])
    return target


def write_reports(result: ScanResult, output_dir: str,
                  recommendations: List[str] = None,
                  include_path: bool = False,
                  sarif_path=None) -> List[Path]:
    """Write both reports into ``output_dir``. Never overwrites source files.

    Path privacy is ON by default: every string field is sanitized first, so a
    report written by any caller (CLI or library) contains no local absolute
    path. Pass ``include_path=True`` to keep them.

    Both payloads are rendered in memory and staged to temporary files before
    either target is replaced (see :mod:`openproof.report_io`), so a failure
    cannot leave a truncated report behind. Two files still cannot be replaced
    in one atomic operation -- that limit is documented, not hidden: if the
    second commit fails the first is rolled back, and if the rollback fails too
    the error says so.

    When ``sarif_path`` is given, a SARIF 2.1.0 document built from the same
    redacted findings is staged and committed together with the two reports.
    The return list stays ``[markdown, json]`` in that order, with the SARIF
    path appended last.

    Raises :class:`openproof.report_io.ReportWriteError` (an ``OSError``) when
    the files could not be written completely, and ``NotADirectoryError`` when
    ``output_dir`` (or ``sarif_path``) points at an existing non-file/dir of the
    wrong kind.
    """
    out = Path(output_dir).resolve()
    if out.exists() and not out.is_dir():
        raise NotADirectoryError(f"output path is not a directory: {out}")
    try:
        out.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        # A parent that is a file, a read-only mount, a permission denial: the
        # caller must be able to tell this apart from a usage error.
        raise ReportWriteError(
            f"could not create the report directory ({describe_os_error(exc)})",
            path=out,
        ) from exc
    # Secrets first: recommendations are derived from finding messages, so a
    # credential echoed by a linter must be gone before they are built.
    redact_result_secrets(result)
    recs = recommendations if recommendations is not None else build_recommendations(result)
    recs = [redact_secrets_in_text(rec) or "" for rec in recs]
    result.recommendations = recs

    # Privacy: value-level rewrite, schema unchanged.
    redact_result(result, include_path=include_path)
    # ``redact_result`` replaces the recommendations list, so re-read it before
    # rendering; otherwise the Markdown report would use the unredacted copy.
    recs = result.recommendations

    json_path = out / "openproof-report.json"
    md_path = out / "openproof-report.md"
    # Render everything BEFORE touching the filesystem: a rendering failure must
    # not leave one new report beside one old one.
    # errors="replace": a git path decoded with surrogateescape (non-UTF-8 file
    # name on POSIX) must not abort the whole report. The bad byte becomes U+FFFD.
    json_payload = json.dumps(result.to_dict(), indent=2, ensure_ascii=False) + "\n"
    md_payload = render_markdown(result, recs)
    sarif_payload = (render_sarif(result, include_path=include_path)
                     if sarif_path is not None else None)

    files = [(json_path, json_payload), (md_path, md_payload)]
    sarif_target = None
    if sarif_path is not None:
        sarif_target = _prepare_sarif_path(sarif_path)
        if sarif_target in (json_path, md_path):
            raise ReportWriteError(
                "SARIF output path collides with a report file name; choose "
                "a different --sarif path",
                path=sarif_target,
            )
        files.append((sarif_target, sarif_payload))

    write_text_files(files)
    written = [md_path, json_path]
    if sarif_target is not None:
        written.append(sarif_target)
    return written
