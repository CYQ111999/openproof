"""PR-mode helpers: changed-file scope and compact comment rendering.

Design choice (``--since SHA``)
-------------------------------
OpenProof scans the **git repository root** with its normal discovery, then
keeps only findings whose real file path is in ``git diff --name-only SHA``.
This deliberately avoids the known sub-directory bug: git reports paths
relative to the repository root, while a scanner rooted at a sub-directory
would join those paths a second time and silently see no files. Here the scan
root and the changed-path baseline are both the repository root. If the user
passes a sub-directory as the positional path, it is used only as the repo
locator and as an optional filter on the changed set -- never as the scan root.

No finding is fabricated, no GitHub API is called, and no comment is posted.
The renderer only produces Markdown text for the caller to use.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Set, Tuple

from .models import CheckStatus, ScanResult, Severity
from .privacy import sanitize_text
from .utils import redact_secrets_in_text

GENERATED_REPORT_NAMES = {"openproof-report.md", "openproof-report.json"}
GATE_KEYS: Tuple[str, ...] = ("secrets", "static", "dependencies", "tests")

SEVERITY_ICON = {
    Severity.CRITICAL: "🔴",
    Severity.HIGH: "🟠",
    Severity.MEDIUM: "🟡",
    Severity.LOW: "🔵",
    Severity.INFO: "⚪",
}


class PRUsageError(ValueError):
    """Bad git state / bad commit for ``--since``; maps to exit code 2."""


def _git(repo: Path, args: Sequence[str]) -> Tuple[int, bytes, str]:
    try:
        cp = subprocess.run(
            ["git", "-C", str(repo), *args],
            capture_output=True,
            timeout=60,
        )
    except FileNotFoundError as exc:
        raise PRUsageError("git not found on PATH") from exc
    except subprocess.TimeoutExpired as exc:
        raise PRUsageError("git command timed out") from exc
    except OSError as exc:  # noqa: BLE001 - surface as usage, never as a clean scan
        raise PRUsageError(f"git command failed: {type(exc).__name__}") from exc
    return cp.returncode, cp.stdout, cp.stderr.decode("utf-8", errors="replace")


def _decode(raw: bytes) -> str:
    return raw.decode("utf-8", errors="surrogateescape")


def _normalize(path: str) -> str:
    value = str(path).replace("\\", "/").strip()
    while value.startswith("./"):
        value = value[2:]
    return value


def _short_path(path: Path) -> str:
    """Avoid echoing a full local path in a usage error."""
    try:
        return path.name or str(path)
    except (OSError, ValueError):  # pragma: no cover - defensive
        return "<path>"


def changed_files_since(start: Path, sha: str) -> Tuple[Path, List[str]]:
    """Return ``(repo_root, repo-root-relative changed files)`` for ``sha``.

    Uses only stdlib ``subprocess`` and read-only git commands. ``sha`` must
    resolve to a commit; otherwise :class:`PRUsageError` is raised.
    """
    start = Path(start).resolve()
    rc, out, err = _git(start, ["rev-parse", "--show-toplevel"])
    if rc != 0 or not out.strip():
        detail = err.strip().splitlines()[0] if err.strip() else "not a repository"
        raise PRUsageError(
            f"not a git repository ({_short_path(start)}): {detail[:160]}"
        )
    repo_root = Path(_decode(out).strip()).resolve()

    rc, out, err = _git(repo_root, [
        "rev-parse", "--verify", "--quiet", f"{sha}^{{commit}}",
    ])
    if rc != 0:
        raise PRUsageError(f"invalid commit for --since: {sha!r}")

    rc, out, err = _git(repo_root, ["diff", "--name-only", "-z", sha, "--"])
    if rc != 0:
        detail = err.strip().splitlines()[0] if err.strip() else f"rc={rc}"
        raise PRUsageError(f"git diff since {sha!r} failed: {detail[:160]}")

    changed: List[str] = []
    for raw in out.split(b"\x00"):
        if not raw:
            continue
        rel = _normalize(_decode(raw))
        if not rel or rel in GENERATED_REPORT_NAMES:
            continue
        # Deleted files cannot yield findings. Keep only files that exist now.
        if (repo_root / rel).is_file():
            changed.append(rel)
    return repo_root, sorted(dict.fromkeys(changed))


def scope_prefix(start: Path, repo_root: Path) -> Optional[str]:
    """Return the positional path relative to the repo root, if it is a subdir."""
    try:
        rel = Path(start).resolve().relative_to(repo_root)
    except ValueError:
        return None
    if str(rel) in ("", "."):
        return None
    return _normalize(rel.as_posix())


def _finding_path(finding, repo_root: Path) -> Optional[str]:
    if not finding.file:
        return None
    raw = str(finding.file)
    path = Path(raw)
    if path.is_absolute():
        try:
            return _normalize(path.resolve().relative_to(repo_root).as_posix())
        except ValueError:
            return None
    return _normalize(raw)


def _in_scope(rel: Optional[str], allowed: Set[str], prefix: Optional[str]) -> bool:
    if rel is None or rel not in allowed:
        return False
    if prefix:
        base = prefix.rstrip("/")
        if rel != base and not rel.startswith(base + "/"):
            return False
    return True


def apply_since_scope(result: ScanResult, *, changed: Sequence[str],
                      repo_root: Path, sha: str,
                      prefix: Optional[str] = None) -> Dict[str, int]:
    """Keep only findings in changed files and record the exact scope.

    The full scan still ran; its raw counts are preserved in metrics. A check
    that only had out-of-scope findings becomes PASS with an explicit summary,
    so ``evaluate`` never mistakes 'nothing changed here' for an errored check.
    """
    allowed = set(changed)
    stats = {
        "changed_files": len(allowed),
        "raw_findings": 0,
        "matched_findings": 0,
        "excluded_findings": 0,
    }
    for key in GATE_KEYS:
        check = result.checks.get(key)
        if check is None:
            continue
        original = list(check.findings)
        kept = [
            finding for finding in original
            if _in_scope(_finding_path(finding, repo_root), allowed, prefix)
        ]
        excluded = len(original) - len(kept)
        stats["raw_findings"] += len(original)
        stats["matched_findings"] += len(kept)
        stats["excluded_findings"] += excluded

        check.findings = kept
        check.metrics = dict(check.metrics)
        check.metrics["since_scope"] = {
            "sha": sha,
            "changed_files": len(allowed),
            "scope_prefix": prefix or ".",
            "raw_findings": len(original),
            "matched_findings": len(kept),
            "excluded_findings": excluded,
        }
        if excluded and not kept and check.status in (CheckStatus.FAIL, CheckStatus.WARNING):
            # The check ran successfully; none of its findings are in this PR.
            # Do not leave FAIL with zero findings (that would map to exit 4).
            check.status = CheckStatus.PASS
        if excluded:
            suffix = (
                f" --since scope: {len(kept)} changed-file finding(s), "
                f"{excluded} finding(s) outside this PR."
            )
            check.summary = (check.summary + suffix).strip()

    git_check = result.checks.get("git_changes")
    if git_check is not None:
        git_check.metrics = dict(git_check.metrics)
        git_check.metrics["since_scope"] = {
            "sha": sha,
            "changed_files": len(allowed),
            "scope_prefix": prefix or ".",
            "matched_findings": stats["matched_findings"],
            "excluded_findings": stats["excluded_findings"],
            "strategy": "scan repo root, filter findings to git diff --name-only",
        }
    return stats


def _safe_text(value: Optional[str], root: Path) -> str:
    """Stringify, redact secrets, then redact local paths once more."""
    if value is None:
        return ""
    cleaned = sanitize_text(str(value), root) or ""
    cleaned = redact_secrets_in_text(cleaned) or ""
    return cleaned.replace("`", "'").replace("|", "\\|").replace("\n", " ").strip()


def render_pr_comment(result: ScanResult, decision, *, root: Path,
                      sha: Optional[str] = None,
                      since_stats: Optional[Dict[str, int]] = None) -> str:
    """Render a compact Markdown PR comment from real, already-scanned findings."""
    rows: List[Tuple[Severity, str, str, str, str]] = []
    for key in GATE_KEYS:
        check = result.checks.get(key)
        if check is None:
            continue
        for finding in check.findings:
            rule = _safe_text(finding.category or finding.tool, root) or "finding"
            loc = (
                f"{_safe_text(finding.file, root)}:{finding.line}"
                if finding.file and finding.line
                else _safe_text(finding.file, root) or "unknown location"
            )
            message = _safe_text(finding.message, root) or "no message"
            rows.append((finding.severity, key, rule, loc, message))

    lines = [
        f"## OpenProof PR review — {decision.label()} (exit {decision.code})",
        "",
    ]
    if since_stats is not None:
        lines.append(
            f"Scope: `--since {sha}` · {since_stats['changed_files']} changed "
            f"file(s) · {since_stats['matched_findings']} finding(s) in scope."
        )
    lines.append(f"Gate threshold: `{decision.threshold}`.")
    lines.append("")

    if rows:
        lines.append(f"{len(rows)} finding(s) in this PR scope:")
        lines.append("")
        for severity, _key, rule, loc, message in rows:
            icon = SEVERITY_ICON.get(severity, "⚪")
            lines.append(
                f"- {icon} **{severity.value}** `{rule}` — `{loc}` — {message}"
            )
    else:
        lines.append("✅ no new findings.")
    lines.append("")
    lines.append(
        f"Gate: **{decision.label()}** (exit {decision.code}) — "
        f"{_safe_text(decision.reason, root)}"
    )
    return "\n".join(lines).rstrip() + "\n"
