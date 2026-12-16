"""Explicit, reversible pre-commit hook support.

Install is **never** automatic: the user must run ``openproof install-hook``
inside a git work tree. Nothing in the scan path touches ``.git``. The command
only writes ``<git hooks dir>/pre-commit`` when that file does not exist, and
``--uninstall`` only removes a file carrying OpenProof's own markers. An
existing foreign hook is never overwritten or deleted.

Hook-time scanning itself is *not* reimplemented here. The generated script
calls ``openproof hook``, which delegates to the normal ``scan --since HEAD``
path in :mod:`openproof.cli`, so changed-file discovery, the sub-directory
rebase fix, privacy redaction and exit codes are the exact same code paths as
PR mode.

Reuse note (R4): the hook *idea* is borrowed from pre-commit
(pre-commit/pre-commit, MIT). No upstream source was copied; this module is an
independent stdlib implementation. See the adoption register for details.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Sequence, Tuple

from .exit_codes import DEFAULT_FAIL_ON
from .privacy import sanitize_text
from .utils import redact_secrets_in_text

HOOK_NAME = "pre-commit"
MARKER_BEGIN = "# >>> OpenProof agent verification hook (managed) >>>"
MARKER_END = "# <<< OpenProof agent verification hook (managed) <<<"


class HookError(ValueError):
    """Bad git state or unsafe hook file; maps to CLI exit code 2."""


@dataclass(frozen=True)
class InstallOutcome:
    """What happened, plus a path-free message suitable for stdout/stderr."""

    status: str  # installed | present | removed | absent
    message: str


def _git(start: Path, args: Sequence[str]) -> Tuple[int, bytes, str]:
    try:
        cp = subprocess.run(
            ["git", "-C", str(start), *args],
            capture_output=True,
            timeout=60,
        )
    except FileNotFoundError as exc:
        raise HookError("git not found on PATH") from exc
    except subprocess.TimeoutExpired as exc:
        raise HookError("git command timed out") from exc
    except OSError as exc:  # noqa: BLE001 - never present a crash as success
        raise HookError(f"git command failed: {type(exc).__name__}") from exc
    return cp.returncode, cp.stdout, cp.stderr.decode("utf-8", errors="replace")


def _safe_detail(detail: str, root: Path) -> str:
    """Git stderr may echo local paths; sanitize before it reaches a human."""
    cleaned = sanitize_text(detail, root) or ""
    cleaned = redact_secrets_in_text(cleaned) or ""
    return cleaned.strip().splitlines()[0][:160] if cleaned.strip() else ""


def hooks_dir(start: Path) -> Path:
    """Resolve the git hooks directory for ``start`` using read-only git."""
    start = Path(start).resolve()
    rc, out, err = _git(start, ["rev-parse", "--git-path", "hooks"])
    if rc != 0 or not out.strip():
        detail = _safe_detail(err, start)
        raise HookError(
            f"not a git work tree: {detail or 'git rev-parse failed'}"
        )
    raw = out.decode("utf-8", errors="surrogateescape").strip()
    candidate = Path(raw)
    if not candidate.is_absolute():
        candidate = start / candidate
    resolved = candidate.resolve()
    if not resolved.is_dir():
        raise HookError("git hooks directory does not exist")
    return resolved


def has_commit(start: Path) -> bool:
    """True when HEAD resolves to a commit (needed to pick a ``--since`` base)."""
    rc, _out, _err = _git(Path(start).resolve(),
                          ["rev-parse", "--verify", "--quiet", "HEAD^{commit}"])
    return rc == 0


def hook_script(fail_on: str = DEFAULT_FAIL_ON) -> str:
    """Render the exact script bytes OpenProof manages."""
    return "\n".join([
        "#!/bin/sh",
        MARKER_BEGIN,
        "# Managed by openproof install-hook; do not edit this block.",
        "# Reversible with: openproof install-hook --uninstall",
        f'exec openproof hook --fail-on {fail_on} "$@"',
        MARKER_END,
        "",
    ])


def _is_managed(text: str) -> bool:
    """True only when both OpenProof markers are present in this file."""
    return MARKER_BEGIN in text and MARKER_END in text


def install_hook(start: Path, *, uninstall: bool = False,
                 fail_on: str = DEFAULT_FAIL_ON) -> InstallOutcome:
    """Install or remove the managed pre-commit hook.

    Install is idempotent. A foreign ``pre-commit`` file is never overwritten;
    uninstall never removes a file without our markers. Both directions return
    a message that contains no local paths.
    """
    target = hooks_dir(start) / HOOK_NAME
    existing: Optional[str] = None
    if target.exists():
        try:
            existing = target.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:  # noqa: BLE001
            raise HookError(f"cannot read existing hook: {type(exc).__name__}") from exc

    expected = hook_script(fail_on)

    if uninstall:
        if existing is None:
            return InstallOutcome("absent", "OpenProof hook is not installed; nothing to remove.")
        if not _is_managed(existing):
            raise HookError("existing pre-commit hook is not managed by OpenProof; refusing to remove it")
        try:
            target.unlink()
        except OSError as exc:  # noqa: BLE001
            raise HookError(f"cannot remove hook: {type(exc).__name__}") from exc
        return InstallOutcome("removed", "Removed the OpenProof pre-commit hook.")

    if existing is not None:
        if not _is_managed(existing):
            raise HookError("a pre-commit hook already exists; refusing to overwrite it")
        if existing == expected:
            return InstallOutcome("present", "OpenProof hook is already installed; no changes made.")
        raise HookError("managed hook has local changes; run install-hook --uninstall first")

    try:
        # write_bytes keeps LF on every platform; no CRLF surprises in a
        # /bin/sh script, and no dependency on Python 3.10's newline= kwarg.
        target.write_bytes(expected.encode("utf-8"))
        target.chmod(0o755)
    except OSError as exc:  # noqa: BLE001
        raise HookError(f"cannot write hook: {type(exc).__name__}") from exc
    return InstallOutcome(
        "installed",
        "Installed the OpenProof pre-commit hook. Commits now scan files changed since HEAD.",
    )
