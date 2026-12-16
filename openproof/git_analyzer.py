"""Git working-tree change analysis (read-only).

Uses NUL-delimited output (``-z``) so paths with spaces, Chinese characters or
other special bytes are handled without ambiguity. No git command here writes
to the index or working tree.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .models import FileChange, GitChanges, ToolInfo
from .utils import MAX_FILE_BYTES, find_tool, language_of, tool_version


MAX_FILES = 500  # avoid pathological repositories


def _git(repo: Path, args: List[str]) -> Tuple[int, bytes, str]:
    """Run a read-only git command; return (rc, raw_stdout, stderr_text)."""
    try:
        cp = subprocess.run(
            ["git", "-C", str(repo)] + args,
            capture_output=True,
            timeout=60,
        )
        return cp.returncode, cp.stdout, cp.stderr.decode("utf-8", errors="replace")
    except subprocess.TimeoutExpired:
        return -1, b"", "git command timed out"
    except FileNotFoundError:
        return -1, b"", "git not found on PATH"
    except Exception as e:  # noqa: BLE001
        return -1, b"", f"git command failed: {e}"


def find_repo_root(start: Path) -> Optional[Path]:
    """Walk upwards to find the nearest git repository root."""
    cur = start.resolve()
    for candidate in [cur] + list(cur.parents):
        if (candidate / ".git").exists():
            return candidate
    return None


def git_toplevel(start: Path) -> Optional[Path]:
    """Ask git for the work-tree top level of ``start`` (read-only).

    Unlike :func:`find_repo_root`, this also handles worktrees/submodules
    where ``.git`` is a file rather than a directory. ``git status`` and
    ``git diff`` emit paths relative to this directory even when invoked with
    ``-C <subdir>``, so callers that join changed paths onto a scan root need
    this base to avoid a double-prefix silent miss.
    """
    rc, out, _ = _git(start, ["rev-parse", "--show-toplevel"])
    if rc != 0 or not out.strip():
        return None
    try:
        return Path(_decode_path(out).strip()).resolve()
    except OSError:  # pragma: no cover - defensive
        return None


def _decode_path(raw: bytes) -> str:
    """Decode a git path with surrogateescape fallback for odd bytes."""
    return raw.decode("utf-8", errors="surrogateescape")


# Files produced by OpenProof itself must never be re-scanned as project source.
GENERATED_REPORT_NAMES = {"openproof-report.md", "openproof-report.json"}


def _is_generated(path: str) -> bool:
    """True if the path is an OpenProof-generated report at any depth."""
    name = path.replace("\\", "/").split("/")[-1].lower()
    return name in GENERATED_REPORT_NAMES


def _collect_status(repo: Path, base: Optional[str]) -> Tuple[Dict[str, Tuple[str, str]], str]:
    """Collect changed paths -> (change_type, source), plus an error string.

    Sources: 'worktree' (unstaged/untracked), 'index' (staged),
    'base' (diff vs base branch/committish).
    Returns ``(changes, error)``. ``error`` is non-empty when a git command
    failed; callers must surface it instead of silently reporting a clean tree.
    """
    changes: Dict[str, Tuple[str, str]] = {}
    errors: List[str] = []

    def add(path: str, ctype: str, source: str) -> None:
        if not path or _is_generated(path):
            return
        # Only strip a literal "./" prefix. ``str.lstrip("./")`` would strip
        # ANY leading '.' or '/' characters, turning ".env" into "env" and
        # silently dropping the file that most often holds real secrets.
        while path.startswith("./"):
            path = path[2:]
        if path in changes:
            # A path staged and also modified in worktree stays one entry.
            existing_type, existing_src = changes[path]
            if existing_type == "deleted" or ctype == "deleted":
                changes[path] = ("deleted", f"{existing_src}+{source}")
            else:
                changes[path] = ("modified", f"{existing_src}+{source}")
        else:
            changes[path] = (ctype, source)

    # 1) working tree + index, porcelain v1, NUL separated: XY path\0
    rc, out, status_err = _git(repo, ["status", "--porcelain=v1", "-z", "--untracked-files=all"])
    if rc != 0:
        errors.append(f"git status failed (rc={rc}): {status_err.strip()[:200]}")
    if rc == 0 and out:
        parts = out.split(b"\x00")
        i = 0
        while i < len(parts):
            entry = parts[i]
            i += 1
            if len(entry) < 4:
                continue
            xy = entry[:2].decode("ascii", errors="replace")
            path_raw = entry[3:]
            x, y = xy[0], xy[1]
            # Renames emit an extra NUL field with the original path.
            if x == "R" or y == "R":
                i += 1  # skip the "from" path field
            path = _decode_path(path_raw)
            if "?" in xy or x == "?" or y == "?" or x == "A" or y == "A":
                ctype = "added"
            elif "D" in xy:
                ctype = "deleted"
            elif "R" in xy:
                ctype = "renamed"
            else:
                ctype = "modified"
            add(path, ctype, "worktree/index")

    # 2) diff against base branch (covers committed AI-authored changes too)
    if base:
        rc, out, diff_err = _git(
            repo,
            ["diff", "--name-status", "-z", f"{base}...HEAD"],
        )
        if rc != 0:
            # Fall back to a two-dot diff (e.g. no merge base in a shallow
            # clone). If that also fails, surface it: silently returning "no
            # changes" would look like a clean tree.
            rc, out, diff_err = _git(
                repo, ["diff", "--name-status", "-z", f"{base}..HEAD"]
            )
            if rc != 0:
                errors.append(
                    f"diff vs base '{base}' failed (rc={rc}): "
                    f"{diff_err.strip()[:200]}"
                )
        if rc == 0 and out:
            toks = out.split(b"\x00")
            j = 0
            while j < len(toks):
                status_raw = toks[j]
                j += 1
                if not status_raw or j >= len(toks):
                    break
                path = _decode_path(toks[j])
                j += 1
                st = status_raw.decode("ascii", errors="replace").strip()[:1]
                ctype = {
                    "A": "added", "D": "deleted", "R": "renamed", "M": "modified",
                }.get(st, "modified")
                add(path, ctype, "base")

    return changes, "; ".join(errors)


def _file_details(repo: Path, path: str, ctype: str) -> Tuple[FileChange, bool, bool]:
    """Build FileChange. Returns (change, is_binary, is_oversized)."""
    full = repo / path
    size = 0
    binary = False
    if full.exists() and full.is_file():
        try:
            size = full.stat().st_size
        except OSError:
            size = 0
        try:
            with full.open("rb") as fh:
                chunk = fh.read(4096)
            binary = b"\x00" in chunk
        except OSError:
            binary = True
    oversized = size > MAX_FILE_BYTES

    # Get +/- line counts from git numstat (handles tracked files).
    additions = deletions = 0
    rc, out, _ = _git(repo, ["diff", "--numstat", "-z", "--", path])
    if rc == 0 and out:
        for line in out.decode("utf-8", errors="replace").splitlines():
            bits = line.split("\t")
            if len(bits) >= 3 and bits[0] != "-":
                try:
                    additions += int(bits[0])
                    deletions += int(bits[1])
                except ValueError:
                    pass
    if ctype == "added" and additions == 0 and full.exists() and not binary and not oversized:
        try:
            additions = len(full.read_text(encoding="utf-8", errors="replace").splitlines())
        except OSError:
            pass

    return (
        FileChange(
            path=path,
            change_type=ctype,
            language=language_of(path),
            additions=additions,
            deletions=deletions,
            size_bytes=size,
            binary=binary,
        ),
        binary,
        oversized,
    )


def analyze(repo_root: Optional[Path], base: Optional[str] = None) -> Tuple[GitChanges, ToolInfo]:
    """Analyze changes in ``repo_root``.

    Returns ``(GitChanges, ToolInfo)``. When not a git repository, the result
    has ``is_repo=False`` and a note -- this is never a "pass".
    """
    tool = ToolInfo(
        name="git",
        version=tool_version("git", ["--version"]) if find_tool("git") else None,
        available=bool(find_tool("git")),
        command="git status/diff",
    )
    result = GitChanges(base=base)

    if repo_root is None or not find_tool("git"):
        result.note = "Not a git repository or git unavailable; change analysis skipped."
        return result, tool

    # Verify it is actually a git work tree (a plain temp dir may have a git
    # ancestor; we still must not claim it is a repo without checking).
    rc, out, _ = _git(repo_root, ["rev-parse", "--is-inside-work-tree"])
    if rc != 0 or out.strip() != b"true":
        result.note = "Not a git work tree; change analysis skipped."
        return result, tool

    result.is_repo = True
    try:
        result.repo_root = str(repo_root.resolve())
    except OSError:
        result.repo_root = str(repo_root)

    rc, out, err = _git(repo_root, ["rev-parse", "--abbrev-ref", "HEAD"])
    if rc == 0:
        result.branch = out.decode("utf-8", errors="replace").strip() or None

    # Validate base if provided; fall back silently with a note.
    if base:
        if base.startswith("-"):
            # A ref that starts with "-" would be parsed as a git option
            # (e.g. --output=<file>). Refuse it instead of passing it through.
            result.note = f"Base '{base}' rejected: a ref must not start with '-'."
            result.base = None
        else:
            rc, _, _ = _git(repo_root, ["rev-parse", "--verify", base])
            if rc != 0:
                result.note = f"Base '{base}' not found; compared working tree only."
                result.base = None
            else:
                result.base = base

    changes, collect_error = _collect_status(repo_root, result.base)
    if collect_error:
        result.note = (result.note + " " if result.note else "") + collect_error

    truncated = len(changes) > MAX_FILES
    for path, (ctype, _source) in list(changes.items())[:MAX_FILES]:
        fc, binary, oversized = _file_details(repo_root, path, ctype)
        if binary:
            result.excluded_binary += 1
            fc.binary = True
        if oversized:
            result.excluded_oversized += 1
        result.files.append(fc)

    if truncated:
        result.note = (result.note + " " if result.note else "") + (
            f"Only first {MAX_FILES} changed files analyzed."
        )
    return result, tool
