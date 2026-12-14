"""Reliable report file writing: stage, verify, commit.

Why this module exists
----------------------
``write_reports`` used to call ``Path.write_text`` twice, straight onto the two
final files. Three failures were possible and all of them were silent:

1. ``write_text`` opens with ``"w"``, so the previous report was truncated to
   zero bytes *before* the first new byte existed. A crash mid-write left a
   half-written file where a valid report used to be.
2. The JSON was written, then the Markdown write failed (disk full, file open
   in another program, permission denied). The directory then held a new JSON
   next to an old or missing Markdown, and the CLI still printed
   ``Report generated:``.
3. A failure surfaced as a bare ``OSError``, which the CLI reported as a usage
   error (exit ``2``) -- the arguments were fine, the disk was not.

The fix is staging. Every payload is written to a temporary file *in the target
directory*, flushed and ``fsync``-ed, and only then moved onto the target with
``os.replace``, which is atomic on POSIX and on Windows for a same-directory
rename. A reader therefore sees either the complete old file or the complete
new one, never a truncated one.

Honest limitation -- read this before claiming atomicity
-------------------------------------------------------
Two separate files cannot be replaced by one atomic operation. This module
stages both payloads before touching either target, and if the second commit
fails it rolls the first one back, but that rollback is a *compensating action*,
not a transaction. A power loss between the two ``os.replace`` calls, or a
rollback that itself fails, can still leave one new report beside one old one.
That window is documented in ``README.md`` and
``docs/FINAL-REPORT-WRITE-REVIEW.md``; it is not papered over here.
"""

from __future__ import annotations

import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Sequence, Tuple

# Temp files are created next to their target (same directory = same
# filesystem = ``os.replace`` is a rename, not a copy) and are named so a user
# who sees one after a hard crash knows where it came from.
TEMP_PREFIX = ".openproof-tmp-"
TEMP_SUFFIX = ".tmp"

# A previous report larger than this is not kept in memory for rollback. Real
# reports are tens of kilobytes; refusing to buffer a 2 GB file protects the
# process from an out-of-memory kill on a pathologically large output.
MAX_ROLLBACK_BYTES = 8 * 1024 * 1024


class ReportWriteError(OSError):
    """The report files could not be written completely.

    Subclasses :class:`OSError` so callers that already catch ``OSError`` keep
    working, while new callers can be precise about it. ``reason`` holds the
    message without the absolute path (the CLI prints the path separately, in
    the same relative form it uses for successful runs).
    """

    def __init__(self, reason: str, *, path: Optional[Path] = None,
                 committed: Sequence[Path] = ()) -> None:
        super().__init__(reason)
        self.reason = reason
        self.path = Path(path) if path is not None else None
        self.committed: Tuple[Path, ...] = tuple(committed)

    def __str__(self) -> str:  # keep OSError's repr from adding the errno tuple
        return self.reason


@dataclass
class _Staged:
    target: Path
    tmp: Path
    previous: Optional[bytes]  # bytes of the file that was there before, if any


def _unlink_quietly(path: Path) -> None:
    try:
        os.unlink(str(path))
    except OSError:
        pass


def describe_os_error(exc: OSError) -> str:
    """Describe an OS error without echoing absolute paths.

    ``str(PermissionError)`` from ``os.replace`` embeds both the temp file and
    the target as full paths. Reports redact local paths by default, so leaking
    them here -- into the terminal transcript a user pastes into an issue --
    would undo that. Only the exception type, the errno and the system message
    are kept; the caller prints the target in its own relative form.
    """
    detail = exc.strerror or str(exc)
    if exc.errno is not None:
        return f"{type(exc).__name__} (errno {exc.errno}): {detail}"
    return f"{type(exc).__name__}: {detail}"


def _target_mode(target: Path) -> int:
    """Mode for the new file: keep the old one's, else the usual 0644.

    ``mkstemp`` creates 0600, which would silently make a report unreadable to
    the rest of the team on a POSIX CI box. Best effort: a chmod failure is not
    worth failing a scan over.
    """
    try:
        return target.stat().st_mode & 0o777
    except OSError:
        return 0o644


def _snapshot(target: Path) -> Optional[bytes]:
    """Read the current file so a failed pair-commit can be rolled back."""
    try:
        if not target.is_file():
            return None
        if target.stat().st_size > MAX_ROLLBACK_BYTES:
            return None
        return target.read_bytes()
    except OSError:
        return None


def stage_text(target: Path, payload: str) -> Path:
    """Write ``payload`` to a fresh temp file beside ``target``; return it.

    The data is flushed and ``fsync``-ed before returning, so the bytes are on
    disk before the target is touched. On any failure the temp file is removed
    and a :class:`ReportWriteError` is raised.
    """
    try:
        fd, name = tempfile.mkstemp(
            prefix=TEMP_PREFIX, suffix=TEMP_SUFFIX, dir=str(target.parent)
        )
    except OSError as exc:
        raise ReportWriteError(
            f"could not create a temporary file in the report directory "
            f"({describe_os_error(exc)}); the directory may be read-only, "
            f"full, or not writable by this user",
            path=target,
        ) from exc

    tmp = Path(name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", errors="replace", newline="") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.chmod(tmp, _target_mode(target))
        except OSError:
            pass
        return tmp
    except BaseException as exc:
        # BaseException on purpose: the temp file must be removed even for
        # KeyboardInterrupt / SystemExit, which are not OSError.
        _unlink_quietly(tmp)
        if isinstance(exc, OSError):
            raise ReportWriteError(
                f"could not write the report data ({describe_os_error(exc)}); "
                f"the disk may be full or the file may be locked",
                path=target,
            ) from exc
        raise


def _commit(staged: Path, target: Path) -> None:
    """Atomically move a staged file onto its target."""
    try:
        os.replace(str(staged), str(target))
    except OSError as exc:
        raise ReportWriteError(
            f"could not replace {target.name} ({describe_os_error(exc)}); "
            f"it may be open in another program, or the directory may have "
            f"become read-only",
            path=target,
        ) from exc


def _rollback(committed: Sequence[_Staged]) -> List[str]:
    """Put already-replaced files back. Returns a list of problems.

    Best effort by definition: this runs while the filesystem is already
    misbehaving, so every step is guarded and every failure is reported rather
    than raised (raising here would hide the original error).
    """
    problems: List[str] = []
    for entry in reversed(list(committed)):
        try:
            if entry.previous is None:
                # Nothing was there before, so "restoring" means removing the
                # file this run created. It is one of our own two filenames.
                os.unlink(str(entry.target))
            else:
                tmp = stage_text(entry.target, entry.previous.decode("utf-8", "replace"))
                try:
                    os.replace(str(tmp), str(entry.target))
                except OSError:
                    # A rollback temp file is not tracked by the caller, so it
                    # must be cleaned here or it leaks on the failure path.
                    _unlink_quietly(tmp)
                    raise
        except (OSError, ReportWriteError) as exc:
            problems.append(f"{entry.target.name}: {exc}")
    return problems


def write_text_files(files: Sequence[Tuple[Path, str]]) -> List[Path]:
    """Write ``(target, payload)`` pairs as reliably as two files allow.

    Phases:

    1. **Stage** every payload. No target is touched, so a failure here leaves
       the directory exactly as it was.
    2. **Commit** each staged file with ``os.replace``.
    3. If a commit fails, **roll back** the files already committed and raise
       :class:`ReportWriteError` describing what actually happened.

    Temp files are removed on every path, including failures.
    """
    staged: List[_Staged] = []
    try:
        for target, payload in files:
            staged.append(_Staged(target, stage_text(target, payload), _snapshot(target)))
    except ReportWriteError:
        for entry in staged:
            _unlink_quietly(entry.tmp)
        raise

    committed: List[_Staged] = []
    try:
        for entry in staged:
            try:
                _commit(entry.tmp, entry.target)
            except ReportWriteError as exc:
                problems = _rollback(committed)
                if problems:
                    raise ReportWriteError(
                        f"{exc.reason} Rolling back the report(s) already written "
                        f"also failed ({'; '.join(problems)}), so this directory "
                        f"may mix reports from two different runs -- re-run the "
                        f"scan to replace them",
                        path=exc.path,
                        committed=[c.target for c in committed],
                    ) from exc
                raise
            committed.append(entry)
        return [entry.target for entry in staged]
    finally:
        # Committed temps were moved by os.replace, so this only removes the
        # ones left behind by a failure. Never touches a user's own files: the
        # name is ours and the directory is the one the user pointed us at.
        for entry in staged:
            _unlink_quietly(entry.tmp)
