"""Path-privacy layer for OpenProof reports.

Policy (default ON): a report must never contain a local absolute path, the
user's home directory, or a username embedded in a path.

Redaction is applied to **every string field** of a :class:`ScanResult`, not
just ``project_path``. That matters because absolute paths leak through many
channels:

- ``git.repo_root`` and git file paths;
- raw tool stdout/stderr stored in ``CheckResult.detail`` (ruff/bandit/go vet
  print absolute paths, npm and pip print cache paths);
- ``ToolInfo.command`` / ``note``;
- finding ``file`` / ``message`` / ``evidence``;
- ``metrics`` (nested dicts/lists);
- risk ``reason`` / ``rationale`` and recommendations.

Opt-out: ``--include-path`` on the CLI, or ``include_path=True`` in the API.
The JSON schema never changes -- only string *values* are rewritten, field
names and types stay identical.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Iterable, Optional

from .models import ScanResult

PROJECT_ROOT_PLACEHOLDER = "<redacted-project-path>"
PATH_PLACEHOLDER = "<redacted-path>"
HOME_PLACEHOLDER = "<redacted-home>"

# Windows drive path: C:\... or C:/... The lookbehind stops "https://x" from
# being treated as a drive path ("s:/").
_WIN_ABS_RE = re.compile(r"(?<![A-Za-z0-9_/\\:])[A-Za-z]:[\\/][^\s\"'<>|*?,;\r\n]*")
# UNC path: \\server\share\...
_UNC_RE = re.compile(r"(?<!\\)\\\\[^\s\"'<>|]+")
# POSIX home/system path, anchored on well-known roots so ordinary prose that
# contains a slash ("and/or", "I/O") is never rewritten.
_POSIX_ABS_RE = re.compile(
    r"(?<![\w:/])/(?:Users|home|root|tmp|var|opt|mnt|media|private|srv|etc)/[^\s\"'<>|)]*"
)


def _root_variants(root: Any) -> Iterable[str]:
    """Every spelling of the project root that may appear in output."""
    try:
        resolved = Path(root).resolve()
    except (OSError, ValueError):
        resolved = Path(str(root))
    seen = []
    for value in (str(resolved), resolved.as_posix(), str(resolved).replace("/", "\\")):
        if value and value not in seen:
            seen.append(value)
    return seen


def _home_variants() -> Iterable[str]:
    try:
        home = Path.home()
    except (RuntimeError, OSError):
        return []
    seen = []
    for value in (str(home), home.as_posix(), str(home).replace("/", "\\")):
        if value and value not in seen:
            seen.append(value)
    return seen


def sanitize_text(text: Optional[str], root: Any = None) -> Optional[str]:
    """Return ``text`` with local absolute paths replaced by placeholders.

    Non-string input is returned unchanged. The function is idempotent:
    sanitizing an already-sanitized string changes nothing.
    """
    if not text or not isinstance(text, str):
        return text
    if root:
        for variant in _root_variants(root):
            text = re.sub(re.escape(variant), PROJECT_ROOT_PLACEHOLDER, text, flags=re.I)
    for variant in _home_variants():
        text = re.sub(re.escape(variant), HOME_PLACEHOLDER, text, flags=re.I)
    text = _WIN_ABS_RE.sub(PATH_PLACEHOLDER, text)
    text = _UNC_RE.sub(PATH_PLACEHOLDER, text)
    text = _POSIX_ABS_RE.sub(PATH_PLACEHOLDER, text)
    return text


def _clean(value: Any, root: Any) -> Any:
    """Recursively sanitize strings inside dicts, lists and tuples."""
    if isinstance(value, str):
        return sanitize_text(value, root)
    if isinstance(value, list):
        return [_clean(item, root) for item in value]
    if isinstance(value, tuple):
        return tuple(_clean(item, root) for item in value)
    if isinstance(value, dict):
        return {_clean(k, root): _clean(v, root) for k, v in value.items()}
    return value


def redact_result(result: ScanResult, root: Any = None, include_path: bool = False) -> ScanResult:
    """Redact local paths from every field of ``result`` in place.

    ``include_path=True`` is a no-op: the caller explicitly asked for full
    paths. Returns the same object for convenient chaining.
    """
    if include_path:
        return result

    root = root or result.project_path
    result.project_path = PROJECT_ROOT_PLACEHOLDER

    git = result.git
    git.repo_root = sanitize_text(git.repo_root, root)
    git.note = sanitize_text(git.note, root) or ""
    for change in git.files:
        change.path = sanitize_text(change.path, root) or change.path

    for check in result.checks.values():
        check.summary = sanitize_text(check.summary, root) or ""
        check.detail = sanitize_text(check.detail, root) or ""
        check.tool.name = sanitize_text(check.tool.name, root) or check.tool.name
        check.tool.version = sanitize_text(check.tool.version, root)
        check.tool.command = sanitize_text(check.tool.command, root)
        check.tool.note = sanitize_text(check.tool.note, root)
        check.metrics = _clean(check.metrics, root)
        for finding in check.findings:
            finding.file = sanitize_text(finding.file, root)
            finding.message = sanitize_text(finding.message, root) or ""
            finding.evidence = sanitize_text(finding.evidence, root)

    if result.risk:
        for dimension in result.risk.dimensions:
            dimension.reason = sanitize_text(dimension.reason, root) or ""
        result.risk.rationale = sanitize_text(result.risk.rationale, root) or ""

    result.recommendations = [
        sanitize_text(rec, root) or "" for rec in result.recommendations
    ]
    return result
