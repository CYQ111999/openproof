"""Secret detection with real pattern matching and redacted evidence.

Strategy (conservative, no fabricated results):
1. If gitleaks is installed, run it on the changed files -- it is the
   higher-quality detector and is clearly labeled as the tool in the report.
2. Otherwise run a built-in high-confidence regex detector. Every finding
   records file + line + a REDACTED evidence string. A ``possible`` confidence
   label is used for heuristics with a higher false-positive chance.
3. When neither can run (no changed readable files), the check is SKIPPED,
   never PASS.

No secret value is ever emitted in full: ``redact_secret`` truncates it.
"""

from __future__ import annotations

import json
import re
import tempfile
import time
from pathlib import Path
from typing import List, Optional, Tuple

from .models import CheckResult, CheckStatus, Finding, Severity, ToolInfo
from .utils import (
    MAX_FILE_BYTES,
    find_tool,
    is_credential_file,
    make_tool_info,
    read_text_safe,
    redact_secret,
    run_command,
    tool_version,
)
from .git_analyzer import analyze as git_analyze
from . import multilang_rules


# (name, regex, severity, confidence, description)
# Patterns target high-entropy / clearly-named secret material.
PATTERNS: List[Tuple[str, re.Pattern, Severity, str, str]] = [
    (
        "aws_access_key",
        re.compile(r"\b(AKIA|ASIA)[0-9A-Z]{16}\b"),
        Severity.CRITICAL, "high", "AWS access key id",
    ),
    (
        "github_token",
        re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}\b"),
        Severity.CRITICAL, "high", "GitHub personal access token",
    ),
    (
        "slack_token",
        re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b"),
        Severity.HIGH, "high", "Slack token",
    ),
    (
        "openai_api_key",
        re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b"),
        Severity.HIGH, "high", "OpenAI-style API key",
    ),
    (
        "google_api_key",
        re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"),
        Severity.HIGH, "high", "Google API key",
    ),
    (
        "private_key_block",
        re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |PGP )?PRIVATE KEY-----"),
        Severity.CRITICAL, "high", "Private key block",
    ),
    (
        "jwt_token",
        re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"),
        Severity.MEDIUM, "possible", "JWT (may be a test token)",
    ),
    (
        "generic_secret_assignment",
        re.compile(
            r"""(?ix)\b(?:api[_-]?key|secret[_-]?key|access[_-]?token|auth[_-]?token|"""
            r"""password|passwd|client[_-]?secret)\b\s*[:=]\s*"""
            r"""["']([^"'\n]{8,120})["']"""
        ),
        Severity.MEDIUM, "possible", "Generic credential assignment",
    ),
    (
        "db_connection_uri",
        re.compile(
            r"\b(?:postgres(?:ql)?|mysql|mongodb(?:\+srv)?|redis|amqp)://"
            r"[^\s:@/]+:(?:[^\s@/]{6,})@[^\s/]+"
        ),
        Severity.CRITICAL, "high", "Database connection string with password",
    ),
]

# Lines clearly used as placeholders/examples are downgraded in confidence.
PLACEHOLDER_RE = re.compile(
    r"(?i)(example|sample|placeholder|your[_-]?|<[^>]+>|\$\{|xxx+|dummy|test[_-]?key)"
)

# Dotenv syntax (`KEY=value`, no quotes) is invisible to the quoted-value rule
# above, yet `.env` is the most common place a real secret lives. This rule is
# applied ONLY to credential files (see ``is_credential_file``) so ordinary
# source code keeps the stricter quoted-value rule and does not start producing
# false positives on every `password = get_password()` style assignment.
DOTENV_NAME_RE = re.compile(
    r"(?i)(?:^|[._-])(?:secret|token|passwd|password|api[_-]?key|access[_-]?key|"
    r"private[_-]?key|credential)s?(?:[._-]|$)"
)
DOTENV_ASSIGN_RE = re.compile(r"(?m)^[ \t]*(?:export[ \t]+)?([A-Za-z0-9_.-]+)[ \t]*=[ \t]*(.*)$")
DOTENV_SKIP_RE = re.compile(
    r"(?i)^(\$\{?|os\.|process\.|getenv|<|null$|none$|true$|false$)"
)


# gitleaks reports no severity of its own, so every hit used to be labelled HIGH
# here while the built-in detector called the same AWS key CRITICAL. With a gate
# that blocks on CRITICAL (the default), that meant the *same secret* blocked or
# passed depending on which detector happened to be installed -- exactly the
# silent pass the exit-code contract exists to prevent. These rules get the same
# severity the built-in patterns assign; anything unknown stays HIGH, because
# gitleaks' own rules are high-confidence by construction.
GITLEAKS_CRITICAL_RULES = frozenset({
    "aws-access-token", "aws-secret-access-key", "github-pat",
    "github-fine-grained-pat", "github-oauth", "github-app-token",
    "github-refresh-token", "private-key", "gcp-service-account",
    "stripe-access-token", "openai-api-key", "anthropic-api-key",
    "azure-storage-key", "database-connection-string", "slack-webhook-url",
})
GITLEAKS_MEDIUM_RULES = frozenset({"jwt"})


def _gitleaks_severity(rule_id: str) -> Severity:
    """Map a gitleaks rule id to the severity the built-in detector would use."""
    rule = (rule_id or "").strip().lower()
    if rule in GITLEAKS_CRITICAL_RULES:
        return Severity.CRITICAL
    if rule in GITLEAKS_MEDIUM_RULES:
        return Severity.MEDIUM
    return Severity.HIGH


def _scan_dotenv(text: str, relpath: str) -> List[Finding]:
    """Flag credential-looking assignments in a dotenv/ini-style file."""
    findings: List[Finding] = []
    lines = text.splitlines()
    seen_lines = set()
    for m in DOTENV_ASSIGN_RE.finditer(text):
        name = m.group(1)
        value = m.group(2).strip().strip('"').strip("'")
        if not DOTENV_NAME_RE.search(name):
            continue
        # Ignore indirections, empty values and obvious templates.
        if len(value) < 12 or DOTENV_SKIP_RE.match(value):
            continue
        line_no = text.count("\n", 0, m.start()) + 1
        raw_line = lines[line_no - 1] if line_no <= len(lines) else ""
        if PLACEHOLDER_RE.search(raw_line):
            continue
        if line_no in seen_lines:
            continue
        seen_lines.add(line_no)
        findings.append(
            Finding(
                tool="openproof-builtin-regex",
                category="dotenv_credential",
                severity=Severity.MEDIUM,
                message=f"credential-looking value assigned to {name} in a dotenv file",
                file=relpath,
                line=line_no,
                evidence=redact_secret(value),
                confidence="possible",
            )
        )
    return findings


def _scan_text(text: str, relpath: str) -> List[Finding]:
    findings: List[Finding] = []
    lines = text.splitlines()
    for name, pattern, severity, confidence, desc in PATTERNS:
        for m in pattern.finditer(text):
            # Always redact the FULL match. Using group(1) would leak only a
            # fragment (e.g. the "AKIA" prefix of an AWS key) or, worse, show a
            # short fragment that looks like a complete redacted secret.
            # Always redact the FULL match. Using a capture group would leak
            # only a fragment (e.g. "AKIA" from an AWS key) or mislead readers.
            matched = m.group(0)
            replacement = matched
            line_no = text.count("\n", 0, m.start()) + 1
            raw_line = lines[line_no - 1] if line_no <= len(lines) else ""
            conf = confidence
            sev = severity
            if PLACEHOLDER_RE.search(raw_line):
                # A value that is explicitly a placeholder (e.g. '<the role's
                # password>', 'your_key_here', '$ENV', 'xxx') is not a real
                # secret. Only heuristics with a concrete-looking value are
                # downgraded; obvious placeholders are dropped entirely to
                # avoid a FAIL verdict on documentation examples.
                if name == "generic_secret_assignment":
                    continue
                conf = "possible"
                if sev == Severity.CRITICAL:
                    sev = Severity.HIGH
            findings.append(
                Finding(
                    tool="openproof-builtin-regex",
                    category=name,
                    severity=sev,
                    message=f"{desc} (pattern: {name})",
                    file=relpath,
                    line=line_no,
                    evidence=redact_secret(replacement),
                    confidence=conf,
                )
            )
    return findings


def _gitleaks_scan(repo_root: Path, paths: List[str]) -> Optional[CheckResult]:
    """Run gitleaks on changed files if available. None means not usable.

    Real gitleaks writes its JSON report to a FILE (``--report-path``), not to
    stdout. Without that flag stdout is empty even when leaks are found (rc=1),
    which used to produce a false PASS. We write the report into a private
    TemporaryDirectory, read it, and delete it immediately.
    """
    gl_tool = find_tool("gitleaks")
    if not gl_tool:
        return None
    tool = make_tool_info("gitleaks", ["version"])
    started_findings: List[Finding] = []
    detail = ""
    with tempfile.TemporaryDirectory(prefix="openproof-gitleaks-") as td:
        report = Path(td) / "report.json"
        args = [gl_tool, "detect", "--no-git", "--source", str(repo_root),
                "--report-format", "json", "--report-path", str(report),
                "--redact"]
        rc, out, timed_out = run_command(args, str(repo_root), timeout=180)
        detail = (out or "")[-2000:]
        if timed_out:
            return CheckResult(
                key="secrets", title="Secret Detection", status=CheckStatus.ERROR,
                tool=tool, summary="gitleaks timed out", detail=detail,
            )
        if rc not in (0, 1):
            return CheckResult(
                key="secrets", title="Secret Detection", status=CheckStatus.ERROR,
                tool=tool, summary=f"gitleaks exited with code {rc}", detail=detail,
            )
        if not report.is_file():
            # Leaks reported (rc=1) but no parseable report => no verdict.
            return CheckResult(
                key="secrets", title="Secret Detection", status=CheckStatus.ERROR,
                tool=tool, summary="gitleaks produced no JSON report", detail=detail,
            )
        try:
            data = json.loads(report.read_text(encoding="utf-8", errors="replace"))
        except (json.JSONDecodeError, OSError):
            return CheckResult(
                key="secrets", title="Secret Detection", status=CheckStatus.ERROR,
                tool=tool, summary="gitleaks report was not valid JSON", detail=detail,
            )
        # A structurally unexpected report carries no verdict. Treating a
        # non-list object as "zero findings" would turn a tool failure into
        # PASS -- exactly the misclassification D-5 guards against.
        if not isinstance(data, list):
            return CheckResult(
                key="secrets", title="Secret Detection", status=CheckStatus.ERROR,
                tool=tool, summary="gitleaks report had unexpected structure",
                detail=detail,
            )
        if any(not isinstance(row, dict) for row in data):
            return CheckResult(
                key="secrets", title="Secret Detection", status=CheckStatus.ERROR,
                tool=tool, summary="gitleaks report contained malformed entries",
                detail=detail,
            )
        allowed = set(paths) if paths else None
        for row in data:
            raw_file = row.get("File") or ""
            # gitleaks may report an absolute path when --source is absolute.
            # Normalize to a repo-relative posix path: this both matches the
            # changed-file list and avoids leaking local paths into reports.
            try:
                file_path = Path(raw_file).resolve().relative_to(repo_root.resolve()).as_posix()
            except (ValueError, OSError):
                file_path = raw_file.replace("\\", "/")
            # gitleaks scans the whole source root; keep only changed files.
            if allowed is not None and file_path not in allowed:
                continue
            started_findings.append(
                Finding(
                    tool="gitleaks",
                    category=row.get("RuleID", "gitleaks-finding"),
                    severity=_gitleaks_severity(row.get("RuleID", "")),
                    message=row.get("Description", "Secret detected by gitleaks"),
                    file=file_path,
                    line=row.get("StartLine"),
                    evidence=redact_secret(row.get("Secret", "")) if row.get("Secret") and row.get("Secret") != "REDACTED" else "(redacted by gitleaks)",
                    confidence="high",
                )
            )
        # gitleaks exits 1 for "leaks found" but ALSO logs `ERR error=...` and
        # still exits 1 when it could not read a file. An empty report plus an
        # internal error must not become "no secrets found" -- that is a false
        # negative on the one check that matters most.
        if not started_findings and re.search(r"\bERR\b|error=", detail or ""):
            return CheckResult(
                key="secrets", title="Secret Detection", status=CheckStatus.ERROR,
                tool=tool,
                summary="gitleaks reported an internal error; result not trustworthy",
                detail=detail,
            )
    status = CheckStatus.FAIL if started_findings else CheckStatus.PASS
    return CheckResult(
        key="secrets", title="Secret Detection", status=status, tool=tool,
        summary=(f"gitleaks found {len(started_findings)} potential secret(s)"
                 if started_findings else "gitleaks found no secrets in changed files"),
        detail=detail, findings=started_findings,
        metrics={"files_scanned": len(paths), "findings": len(started_findings)},
    )


def scan(project_path: str, changed_files: Optional[List[str]] = None) -> CheckResult:
    """Detect secrets in changed (or given) files."""
    t0 = time.monotonic()
    repo_root = Path(project_path).resolve()

    if changed_files is None:
        git_changes, _ = git_analyze(repo_root)
        changed_files = [f.path for f in git_changes.files if not f.binary]

    readable = [
        p for p in (changed_files or [])
        if not p.lower().startswith((".lock", "node_modules/"))
    ]

    tool = ToolInfo(
        name="openproof-builtin-regex",
        version="1.0",
        available=True,
        command="built-in",
        note="gitleaks not installed; using conservative built-in patterns",
    )

    # No files in scope means nothing was inspected -- for ANY detector. Doing
    # this before the gitleaks call prevents a PASS on an empty scan (gitleaks
    # would happily report "no leaks" for a directory it never had to read).
    if not readable:
        return CheckResult(
            key="secrets", title="Secret Detection", status=CheckStatus.SKIPPED,
            tool=tool, summary="No readable changed files to inspect",
            detail="No changed source files were available for secret scanning.",
            duration_ms=int((time.monotonic() - t0) * 1000),
        )

    # Prefer gitleaks when present.
    gl = _gitleaks_scan(repo_root, readable)
    if gl is not None:
        gl.duration_ms = int((time.monotonic() - t0) * 1000)
        return gl

    findings: List[Finding] = []
    scanned = 0
    for rel in readable:
        full = repo_root / rel
        text = read_text_safe(full)
        if text is None:
            continue  # binary / oversized -- skip, do not pretend success on it
        scanned += 1
        file_findings = _scan_text(text, rel)
        if is_credential_file(Path(rel).name):
            # Dotenv-style assignments are only meaningful in credential files;
            # do not double-report a line the pattern rules already flagged.
            flagged_lines = {f.line for f in file_findings}
            file_findings.extend(
                f for f in _scan_dotenv(text, rel) if f.line not in flagged_lines
            )
        # Additive multi-language / config rules. Existing findings always win
        # a shared line (no double-report); these only add NEW categories and
        # never re-score or remove an existing finding.
        claimed = {f.line for f in file_findings}
        file_findings.extend(
            f for f in multilang_rules.scan_multilang(text, rel)
            if f.line not in claimed
        )
        findings.extend(file_findings)

    if scanned == 0:
        return CheckResult(
            key="secrets", title="Secret Detection", status=CheckStatus.SKIPPED,
            tool=tool, summary="Changed files were binary or too large to read",
            detail=f"{len(readable)} candidate file(s) but none were readable text.",
            duration_ms=int((time.monotonic() - t0) * 1000),
        )

    status = CheckStatus.FAIL if findings else CheckStatus.PASS
    high = sum(1 for f in findings if f.severity in (Severity.CRITICAL, Severity.HIGH))
    summary = (
        f"{len(findings)} potential secret(s) in {scanned} scanned file(s) "
        f"({high} high/critical, {len(findings) - high} medium/low)"
        if findings else f"No secrets detected in {scanned} scanned file(s)"
    )
    return CheckResult(
        key="secrets", title="Secret Detection", status=status, tool=tool,
        summary=summary, findings=findings,
        metrics={"files_scanned": scanned, "findings": len(findings)},
        duration_ms=int((time.monotonic() - t0) * 1000),
    )
