"""Scan orchestration: run all checks and assemble a ScanResult."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Tuple

from . import __version__
from .models import CheckResult, CheckStatus, FileChange, ScanResult, ToolInfo, utc_now_iso
from . import git_analyzer, secrets_scanner, static_analyzer, dependency_scanner, test_runner
from . import baseline as baseline_module
from .utils import MAX_FILE_BYTES, is_credential_file, language_of
from .risk_engine import assess
from .report_generator import build_recommendations

# Directories never walked when falling back to whole-project scanning.
# Two sources feed this set:
#   1. A conservative built-in list of universal build/cache/venv/output names.
#      These are artifacts on every platform, not project-specific guesses.
# 2. Directory patterns declared by the project's own .gitignore (see
#    _gitignore_excluded_dirs). We deliberately DO NOT hardcode machine-local
#    audit-output names here: those are declared in the project's .gitignore,
#    which is the canonical "this is not source" signal and works for any
#    project without OpenProof knowing its layout.
EXCLUDE_DIRS = {
    ".git", ".hg", ".svn", "node_modules", "__pycache__", ".venv", "venv",
    "env", ".deps", "dist", "build", ".tox", ".mypy_cache", ".pytest_cache",
    ".ruff_cache", ".nox", ".coverage", "htmlcov", "site-packages",
    "openproof-report", "reports", "target", ".idea", ".vscode",
    ".eggs",  # *.egg-info is handled by suffix match in discovery (a literal
              # glob in a denylist can never match a real directory name).
    "op-reports",  # OpenProof's own output must never be re-scanned
}
MAX_FALLBACK_FILES = 300

# Source-like languages are scanned before docs/data so a quota can never push
# real source out of the scope. Credential files rank highest (they are where
# leaks live); test code ranks next (the D-1 review found that alphabetical
# ordering let 20 `src/*` files crowd out `tests/*` under a small cap, exactly
# the original D-1 symptom); documentation ranks lowest (it is the most common
# source of synthetic keys that pollute a fallback scan).
_CREDENTIAL_PRIORITY = 0
_TEST_PRIORITY = 1
_SOURCE_PRIORITY = 2
_OTHER_PRIORITY = 3
_DOC_PRIORITY = 4
_TEST_DIR_NAMES = {"test", "tests", "testing", "spec", "specs"}


@dataclass
class DiscoveryResult:
    """Detailed outcome of fallback source discovery (D-1 fix).

    ``files`` is exactly what downstream checks receive. The remaining fields
    make the scan scope auditable: a caller can tell whether the file cap was
    hit and therefore whether a PASS is based on a complete view of the tree.
    """

    files: List[str]
    total_candidates: int      # files that passed all filters before truncation
    limit: int
    truncated: bool
    excluded_dirs: List[str]   # directory names excluded via .gitignore
    skipped_oversized: int


def _gitignore_excluded_dirs(root: Path) -> set:
    """Read directory names the project itself marks as non-source.

    Only plain, anchored-at-any-level directory entries are honoured (a bare
    name or ``name/``). Glob patterns, negations and nested paths are ignored:
    guessing at gitignore semantics here could hide real source. We never
    *modify* .gitignore and never use this to suppress a detected finding.
    """
    result = set()
    gi = root / ".gitignore"
    try:
        lines = gi.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return result
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#") or line.startswith("!"):
            continue
        # Only simple directory entries: no globs, no nested paths.
        name = line.strip("/")
        if "/" in name or "*" in name or "?" in name or "[" in name:
            continue
        if not name:
            continue
        result.add(name)
    return result


def _discovery_priority(rel: str) -> int:
    """Lower sorts first: credentials, tests, source, other, docs."""
    p = Path(rel)
    if is_credential_file(p.name):
        return _CREDENTIAL_PRIORITY
    if (any(part.lower() in _TEST_DIR_NAMES for part in p.parts[:-1])
            or p.name.startswith("test_") or p.name.endswith("_test.py")):
        return _TEST_PRIORITY
    if language_of(rel) == "markdown":
        return _DOC_PRIORITY
    if language_of(rel) != "unknown":
        return _SOURCE_PRIORITY
    return _OTHER_PRIORITY


def _is_credential_file(name: str) -> bool:
    """Backward-compatible alias; the helper lives in :mod:`openproof.utils`."""
    return is_credential_file(name)


def discover_source_files_detailed(root: Path, limit: int = None) -> DiscoveryResult:
    """Collect scannable files with an explicit, auditable scope.

    D-1 fix. Three changes vs. the old early-return walker:

    1. Project ``.gitignore`` directory entries are honored in addition to the
       built-in denylist, so tool-owned product directories (``dist/``,
       ``build/``, cached audit output) cannot crowd out real source.
    2. All candidates are collected before truncation and sorted by priority
       (credentials > source > other > docs) then by path. This makes the
       selected scope deterministic across OS/filesystem orderings, and keeps
       source inside the cap when a project has many docs.
    3. Truncation is reported, never silent: ``truncated=True`` and counters
       are returned so the report can state the scan was incomplete.

    Credential files (``.env``, ``.npmrc``, ``id_rsa``, ``*.pem`` ...) are
    always included: they are the most common place a leaked secret lives.
    """
    cap = MAX_FALLBACK_FILES if limit is None else limit
    excluded = EXCLUDE_DIRS | _gitignore_excluded_dirs(root)
    out: List[str] = []
    skipped_oversized = 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [
            d for d in dirnames
            if (d not in excluded and not d.startswith(".")
                and not d.endswith(".egg-info"))
        ]
        rel_dir = Path(dirpath).relative_to(root)
        for name in filenames:
            credential = is_credential_file(name)
            if language_of(name) == "unknown" and not credential:
                continue
            if name.startswith(".") and not credential:
                continue
            if name.lower() in ("openproof-report.md", "openproof-report.json"):
                continue
            full = Path(dirpath) / name
            try:
                if full.stat().st_size > MAX_FILE_BYTES:
                    skipped_oversized += 1
                    continue
            except OSError:
                continue
            out.append((rel_dir / name).as_posix())

    out.sort(key=lambda p: (_discovery_priority(p), p))
    total = len(out)
    truncated = total > cap
    selected = out[:cap]
    return DiscoveryResult(
        files=selected,
        total_candidates=total,
        limit=cap,
        truncated=truncated,
        excluded_dirs=sorted(excluded),
        skipped_oversized=skipped_oversized,
    )


def discover_source_files(root: Path) -> List[str]:
    """Backward-compatible wrapper: return only the selected file list."""
    return discover_source_files_detailed(root).files


def _map_changed_paths(root: Path, repo_root: Optional[Path],
                       files: List) -> Tuple[List[str], List[str]]:
    """Rebase git's repo-root-relative paths onto the scan root.

    ``git status`` / ``git diff`` always report paths relative to the work-tree
    top level, even when called with ``-C <subdir>``. Every downstream check
    joins a scan target onto ``root``; passing a repo-relative path unchanged
    makes a sub-directory scan read a non-existent path and silently miss the
    finding. Files outside the scan root are excluded explicitly (and returned
    for the report) rather than being dropped without a trace.

    When ``repo_root == root`` (the normal whole-repository case) this is an
    identity operation: no metadata, ordering or path is changed.
    """
    in_scope = [f.path for f in files if not f.binary]
    if repo_root is None or repo_root == root:
        return in_scope, []

    mapped: List[str] = []
    outside: List[str] = []
    for fc in files:
        if fc.binary:
            continue
        try:
            absolute = (repo_root / fc.path).resolve()
            rel = absolute.relative_to(root).as_posix()
        except (ValueError, OSError):
            outside.append(fc.path)
            continue
        # git_analyzer sized the file against the scan root before rebasing;
        # refresh the metadata from the real location.
        try:
            fc.size_bytes = absolute.stat().st_size
        except OSError:
            fc.size_bytes = 0
        fc.path = rel
        mapped.append(rel)
    return mapped, outside


CHECK_ORDER = [
    ("git_changes", "Git Changes Analysis"),
    ("secrets", "Secret Detection"),
    ("static", "Static Analysis"),
    ("dependencies", "Dependency Audit"),
    ("tests", "Automated Tests"),
]


def run_scan(project_path: str, base: str = None,
             use_baseline: bool = True) -> ScanResult:
    """Run every check against ``project_path`` and return a full result.

    ``use_baseline=False`` is the high-assurance mode: no finding can be
    acknowledged by a project-local file, whatever that file contains.
    """
    root = Path(project_path).resolve()
    started = utc_now_iso()
    result = ScanResult(
        project_path=str(root),
        scan_time=started,
        tool_version=__version__,
    )

    # 1) git analysis (context)
    git_changes, git_tool = git_analyzer.analyze(root, base)
    result.git = git_changes
    git_check = CheckResult(
        key="git_changes", title="Git Changes Analysis",
        status=CheckStatus.PASS if git_changes.is_repo else CheckStatus.SKIPPED,
        tool=git_tool,
        summary=(f"{len(git_changes.files)} changed file(s) analyzed"
                 if git_changes.is_repo else git_changes.note),
        detail=git_changes.note,
        metrics={"files": len(git_changes.files), "branch": git_changes.branch},
    )
    result.checks["git_changes"] = git_check

    # git status/diff paths are work-tree-root-relative even with `-C subdir`.
    # Rebase them onto the scan root before any check joins them onto `root`.
    repo_root = (git_analyzer.git_toplevel(root)
                 if git_changes.is_repo else None)
    changed, outside = _map_changed_paths(root, repo_root, git_changes.files)
    if outside:
        git_changes.note = (git_changes.note + " " if git_changes.note else "") + (
            f"{len(outside)} changed file(s) outside the scan root were excluded."
        )
        git_check.metrics["files"] = len(changed)
        git_check.metrics["out_of_scope_changed_files"] = outside
        git_check.summary = (
            f"{len(changed)} changed file(s) analyzed; "
            f"{len(outside)} outside the scan root excluded"
        )
        git_check.detail = git_changes.note

    # Primary scope = changed files. Fallback = all source files in the project
    # when there is no git repo / no changes (recorded explicitly in the report).
    fallback_used = False
    scan_targets = changed
    discovery = None
    if not scan_targets:
        discovery = discover_source_files_detailed(root)
        scan_targets = discovery.files
        fallback_used = bool(scan_targets)
        note = ("No changed files; scanned all source files in project root "
                f"({len(scan_targets)} of {discovery.total_candidates} candidate(s)).")
        if discovery.truncated:
            note += (f" WARNING: file cap {discovery.limit} reached; "
                     f"{discovery.total_candidates - discovery.limit} file(s) "
                     "were NOT scanned — scope is INCOMPLETE.")
        git_changes.note = (git_changes.note + " " + note).strip()
        # Record the exact, auditable scope in the report (D-1).
        git_check.metrics["scope_summary"] = {
            "mode": "fallback",
            "strategy": "gitignore+denylist, priority-ordered",
            "selected": len(discovery.files),
            "total_candidates": discovery.total_candidates,
            "limit": discovery.limit,
            "truncated": discovery.truncated,
            "skipped_oversized": discovery.skipped_oversized,
            "excluded_dir_count": len(discovery.excluded_dirs),
        }
        # Record fallback files so the report reflects exactly what was scanned.
        for rel in scan_targets:
            full = root / rel
            try:
                size = full.stat().st_size
                lines = len(full.read_text(encoding="utf-8", errors="replace").splitlines())
            except OSError:
                size, lines = 0, 0
            git_changes.files.append(FileChange(
                path=rel, change_type="project-source", language=language_of(rel),
                additions=lines, size_bytes=size,
            ))
        # The summary must lead with WHY git analysis did not produce a diff;
        # "0 changed files; fallback to 3 project source file(s)" read like a
        # broken check to first-time users.
        suffix = ""
        if discovery and discovery.truncated:
            suffix = (f" — INCOMPLETE: {discovery.total_candidates - discovery.limit} "
                      f"of {discovery.total_candidates} candidates not scanned "
                      f"(cap {discovery.limit})")
        if not scan_targets:
            git_check.summary = "No changed files and no scannable source files found"
        elif git_changes.is_repo:
            git_check.summary = (f"Working tree clean; scanned all {len(scan_targets)} "
                                 f"source file(s) as fallback{suffix}")
        else:
            git_check.summary = (f"Not a git repository; scanned all {len(scan_targets)} "
                                 f"source file(s) instead{suffix}")
        git_check.detail = git_changes.note

    # 2) secrets, then apply the project-local baseline (if any). The baseline
    # lives in the scanned project, never in the installed package, so a user
    # who installs OpenProof gets zero exceptions by default.
    result.checks["secrets"] = secrets_scanner.scan(str(root), scan_targets)
    baseline_module.apply_baseline(result, root, enabled=use_baseline)

    # 3) static analysis
    result.checks["static"] = static_analyzer.scan(str(root), scan_targets)

    # 4) dependencies
    result.checks["dependencies"] = dependency_scanner.scan(str(root))

    # 5) tests
    result.checks["tests"] = test_runner.scan(str(root))

    # risk
    result.risk = assess(result.checks)
    result.recommendations = build_recommendations(result)
    return result
