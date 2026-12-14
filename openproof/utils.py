"""Safe subprocess execution, tool detection and helper utilities.

Security rules enforced here:
- Commands are always passed as an argument list (never ``shell=True``), so
  user-controlled paths cannot inject extra shell commands.
- Only an explicit, fixed allowlist of tools is ever executed. We never run
  arbitrary scripts discovered in the scanned project.
- Every subprocess has a timeout and captured output.
"""

from __future__ import annotations

import os
import re
import shutil
import signal
import subprocess
import sys
import threading
from pathlib import Path
from typing import Callable, List, Optional, Tuple

from .models import ToolInfo


# Bound output so a noisy tool cannot exhaust memory.
# Real osv-scanner JSON for a go.mod can exceed 400 KB (stdlib advisories).
# Truncating it makes valid JSON look malformed -> false ERROR.
MAX_OUTPUT_CHARS = 2_000_000
# Files above this size are never read into memory by scanners.
MAX_FILE_BYTES = 2 * 1024 * 1024  # 2 MiB

# Files that routinely hold credentials but are not "source code" by name or
# extension. Whole-project scans must include them: skipping them means the
# secret check can report PASS without reading the one file that matters most.
CREDENTIAL_FILENAMES = {
    ".env", ".npmrc", ".pypirc", ".netrc", ".git-credentials", ".dockercfg",
    "credentials", "id_rsa", "id_dsa", "id_ecdsa", "id_ed25519",
}
CREDENTIAL_SUFFIXES = (".pem", ".key", ".pfx", ".p12", ".jks", ".keystore", ".ppk")


def is_credential_file(filename: str) -> bool:
    """True for dotfiles/key files that must be secret-scanned regardless."""
    low = filename.lower()
    return (
        low in CREDENTIAL_FILENAMES
        or low.startswith(".env.")
        or low.endswith(CREDENTIAL_SUFFIXES)
    )


def find_tool(name: str) -> Optional[str]:
    """Return absolute path to an executable, or None if not on PATH."""
    return shutil.which(name)


def tool_version(name: str, version_args: List[str] = None) -> Optional[str]:
    """Best-effort version string for a tool; never raises."""
    path = find_tool(name)
    if not path:
        return None
    args = [path] + (version_args if version_args is not None else ["--version"])
    try:
        cp = subprocess.run(
            args, capture_output=True, text=True, timeout=10, errors="replace"
        )
        out = (cp.stdout or "") + (cp.stderr or "")
        first = next((ln.strip() for ln in out.splitlines() if ln.strip()), "")
        return first[:120] or "unknown"
    except Exception:
        return "unknown"


def make_tool_info(name: str, version_args: List[str] = None, command: str = None) -> ToolInfo:
    path = find_tool(name)
    return ToolInfo(
        name=name,
        version=tool_version(name, version_args) if path else None,
        available=bool(path),
        command=command or name,
        note=None if path else f"{name} not found on PATH",
    )


def run_command(
    args: List[str],
    cwd: str,
    timeout: int = 120,
    env: Optional[dict] = None,
) -> Tuple[int, str, bool]:
    """Run a command safely.

    Returns ``(returncode, combined_output, timed_out)``.
    Never uses a shell. Never raises on non-zero exit codes.
    """
    return _run(args, cwd, timeout, env, combine_stderr=True)


def run_command_stdout_only(
    args: List[str],
    cwd: str,
    timeout: int = 120,
    env: Optional[dict] = None,
) -> Tuple[int, str, bool]:
    """Like run_command but returns stdout only.

    For tools whose stdout is machine-readable JSON (osv-scanner, npm audit,
    pip-audit), stderr chatter would otherwise make the JSON unparseable.
    """
    return _run(args, cwd, timeout, env, combine_stderr=False)


def _run(
    args: List[str],
    cwd: str,
    timeout: int,
    env: Optional[dict],
    combine_stderr: bool,
) -> Tuple[int, str, bool]:
    merged_env = os.environ.copy()
    if env:
        merged_env.update(env)
    # Keep tool output deterministic / machine friendly.
    merged_env.setdefault("NO_COLOR", "1")
    merged_env.setdefault("PYTHONIOENCODING", "utf-8")
    try:
        cp = subprocess.run(
            args,
            cwd=cwd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            env=merged_env,
        )
        out = (cp.stdout or "")
        if combine_stderr:
            out += (cp.stderr or "")
        return cp.returncode, out[:MAX_OUTPUT_CHARS], False
    except subprocess.TimeoutExpired as e:
        out = (e.stdout or b"")
        if isinstance(out, bytes):
            out = out.decode("utf-8", errors="replace")
        return -1, (str(out) + "\n[OpenProof] command timed out")[:MAX_OUTPUT_CHARS], True
    except FileNotFoundError:
        return -1, f"[OpenProof] executable not found: {args[0]}", False
    except Exception as e:  # noqa: BLE001 - report, never silently ignore
        return -1, f"[OpenProof] failed to execute {args[0]}: {e}", False


def read_text_safe(path: Path) -> Optional[str]:
    """Read a text file if it is small and decodable; else None."""
    try:
        if path.stat().st_size > MAX_FILE_BYTES:
            return None
        data = path.read_bytes()
        if b"\x00" in data:  # likely binary
            return None
        return data.decode("utf-8", errors="replace")
    except Exception:
        return None


def redact_secret(value: str) -> str:
    """Keep only enough of a secret to be identifiable, never the full value."""
    value = value.strip()
    if len(value) <= 8:
        return "*" * len(value)
    return f"{value[:4]}…{value[-2:]} (len={len(value)})"


# Secret shapes that can show up in TOOL OUTPUT and in tool messages, not just
# in scanned source. bandit, for example, prints the value it flagged:
#   "Possible hardcoded password: 'hunter2'"
_SECRET_TEXT_RE = re.compile(
    r"\b(AKIA|ASIA)[0-9A-Z]{16}\b"          # AWS
    r"|\bgh[pousr]_[A-Za-z0-9]{36,}\b"      # GitHub
    r"|\bxox[baprs]-[A-Za-z0-9-]{10,}\b"    # Slack
    r"|\bsk-[A-Za-z0-9_-]{20,}\b"           # OpenAI-style
    r"|\bAIza[0-9A-Za-z_-]{35}\b"           # Google
)
# bandit B105/B106/B107 echo the literal credential in the message.
_HARDCODED_PASSWORD_RE = re.compile(
    r"(?i)(possible hardcoded password:\s*)'[^'\r\n]*'"
)
# ``password=hunter2`` / ``api_key: "abcd1234"`` in a module's own prose. Kept
# deliberately narrow: needs an assignment, a key that names a credential, and a
# value of at least 6 characters, so "password: true" and "token: 3" survive.
_CREDENTIAL_ASSIGNMENT_RE = re.compile(
    r"(?i)\b([A-Za-z0-9_.-]*(?:password|passwd|pwd|secret|token|api[_-]?key)"
    r"[A-Za-z0-9_.-]*)(\s*[:=]\s*)([\"']?)([^\s\"',;)}\]`]{6,})\3"
)


def _mask_credential_assignment(match: "re.Match[str]") -> str:
    value = match.group(4)
    # Already masked by an earlier rule (``<redacted>`` or ``****``): leave it
    # alone, otherwise each pass shrinks the label further.
    if value.startswith("<redacted") or set(value) <= {"*"}:
        return match.group(0)
    quote = match.group(3)
    return f"{match.group(1)}{match.group(2)}{quote}<redacted:{len(value)}>{quote}"


def redact_secrets_in_text(text: Optional[str]) -> Optional[str]:
    """Redact secret-shaped tokens anywhere in a string.

    Used on tool stdout/stderr, finding messages and recommendations, so a
    credential a linter echoes back never reaches a report.
    """
    if not text or not isinstance(text, str):
        return text
    text = _HARDCODED_PASSWORD_RE.sub(lambda m: m.group(1) + "'<redacted>'", text)
    text = _SECRET_TEXT_RE.sub(lambda m: redact_secret(m.group(0)), text)
    return _CREDENTIAL_ASSIGNMENT_RE.sub(_mask_credential_assignment, text)


def language_of(filename: str) -> str:
    """Map a file name/extension to a language bucket."""
    name = filename.lower()
    ext = os.path.splitext(name)[1]
    if name in ("dockerfile", "makefile") or ext in (".sh", ".bash", ".zsh"):
        return "shell"
    mapping = {
        ".py": "python",
        ".pyw": "python",
        ".go": "go",
        ".js": "javascript",
        ".jsx": "javascript",
        ".mjs": "javascript",
        ".ts": "typescript",
        ".tsx": "typescript",
        ".rs": "rust",
        ".java": "java",
        ".kt": "kotlin",
        ".rb": "ruby",
        ".php": "php",
        ".c": "c",
        ".h": "c",
        ".cpp": "cpp",
        ".cc": "cpp",
        ".cs": "csharp",
        ".swift": "swift",
        ".md": "markdown",
        ".json": "json",
        ".yaml": "yaml",
        ".yml": "yaml",
        ".toml": "toml",
        ".sql": "sql",
        ".html": "html",
        ".css": "css",
    }
    return mapping.get(ext, "unknown")


def is_python_3_11() -> bool:
    return sys.version_info >= (3, 11)


# ---------------------------------------------------------------------------
# Process-tree execution
# ---------------------------------------------------------------------------

# Bind these to constants so the behaviour is documented in one place.
# Windows: deliberately *not* passing CREATE_NEW_PROCESS_GROUP. The flag is only
# needed to deliver CTRL_BREAK to a group, which we never do -- tree termination
# goes through `taskkill /T /F`, which walks the parent/child relation. Worse, in
# a process without a console (a server started in the background) the flag makes
# later CreateProcess calls fail with ERROR_ACCESS_DENIED (exit code 5), so every
# node after the first couple died for no visible reason.


def _kill_tree(proc: "subprocess.Popen", grace_s: float) -> bool:
    """Terminate a process *and its children*. Returns True if a kill was sent.

    ``subprocess.run(timeout=)`` only kills the direct child. A test runner that
    spawns workers therefore leaves grandchildren behind, and those keep writing
    to the workspace after we have already declared the run finished. That is
    why this helper exists at all.
    """
    if os.name == "nt":
        try:
            subprocess.run(
                ["taskkill", "/T", "/F", "/PID", str(proc.pid)],
                capture_output=True, timeout=15,
            )
            return True
        except Exception:  # noqa: BLE001 - a failed kill must not mask the timeout
            return False

    try:
        pgid = os.getpgid(proc.pid)
    except OSError:
        pgid = None
    killed = False
    if pgid is not None:
        try:
            os.killpg(pgid, signal.SIGTERM)
            killed = True
        except OSError:
            pass
    try:
        proc.wait(timeout=grace_s)
    except subprocess.TimeoutExpired:
        if pgid is not None:
            try:
                os.killpg(pgid, signal.SIGKILL)
            except OSError:
                pass
    return killed


def run_command_tree_ex(
    args: List[str],
    cwd: str,
    timeout: int = 120,
    env: Optional[dict] = None,
    kill_grace_s: float = 3.0,
    cancel_check: Optional[Callable[[], bool]] = None,
) -> Tuple[int, str, bool, bool, bool]:
    """Run a command with timeout *and* cooperative cancellation.

    Returns ``(returncode, combined_output, timed_out, killed_tree, cancelled)``.
    The monitor holds the actual ``Popen`` object and checks ``poll()`` again
    immediately before killing, so a process that finished first keeps its real
    result. It never scans by PID, which is what makes "kill only our tree"
    enforceable.
    """
    merged_env = dict(env) if env is not None else os.environ.copy()
    merged_env.setdefault("NO_COLOR", "1")
    merged_env.setdefault("PYTHONIOENCODING", "utf-8")

    popen_kwargs = {}
    if os.name != "nt":
        # POSIX: a new session is what lets _kill_tree reach the grandchildren
        # through killpg.
        popen_kwargs["start_new_session"] = True

    try:
        proc = subprocess.Popen(
            args,
            cwd=cwd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=merged_env,
            **popen_kwargs,
        )
    except FileNotFoundError:
        return -1, f"[OpenProof] executable not found: {args[0]}", False, False, False
    except Exception as exc:  # noqa: BLE001 - report, never silently ignore
        return -1, f"[OpenProof] failed to execute {args[0]}: {exc}", False, False, False

    cancelled = threading.Event()
    kill_sent = threading.Event()
    stop_monitor = threading.Event()
    monitor_done = threading.Event()
    monitor: Optional[threading.Thread] = None

    if cancel_check is not None:
        def watch() -> None:
            try:
                while not stop_monitor.wait(0.1):
                    if proc.poll() is not None:
                        return
                    try:
                        if not cancel_check():
                            continue
                    except Exception:  # noqa: BLE001 - a broken check must not kill anything
                        continue
                    # Re-check liveness immediately before the kill: a completion
                    # that happened during the poll wins the race.
                    if proc.poll() is None:
                        cancelled.set()
                        kill_sent.set()
                        _kill_tree(proc, kill_grace_s)
                    return
            finally:
                monitor_done.set()

        monitor = threading.Thread(target=watch, name="openproof-cancel", daemon=True)
        monitor.start()

    try:
        out, err = proc.communicate(timeout=timeout)
        combined = (out or "") + (err or "")
        if proc.returncode != 0 and not combined.strip():
            # A child that fails without a word is the worst kind of failure to
            # debug. Say what we tried and what it inherited, once.
            combined = (f"[OpenProof] {Path(args[0]).name} exited {proc.returncode} "
                        f"with no output (cwd={cwd}; env={len(merged_env)} vars: "
                        f"{','.join(sorted(merged_env)[:8])})")
        return proc.returncode, combined, False, kill_sent.is_set(), cancelled.is_set()
    except subprocess.TimeoutExpired:
        killed = _kill_tree(proc, kill_grace_s)
        try:
            out, err = proc.communicate(timeout=5)
        except Exception:  # noqa: BLE001
            out, err = "", ""
        text = ((out or "") + (err or "")).rstrip()
        note = "\n[OpenProof] command timed out; process tree terminated"
        return -1, (text + note)[:MAX_OUTPUT_CHARS], True, killed, cancelled.is_set()
    finally:
        stop_monitor.set()
        if monitor is not None:
            monitor.join(timeout=1)


def run_command_tree(
    args: List[str],
    cwd: str,
    timeout: int = 120,
    env: Optional[dict] = None,
    kill_grace_s: float = 3.0,
) -> Tuple[int, str, bool, bool]:
    """Backward-compatible four-tuple form of :func:`run_command_tree_ex`."""
    rc, output, timed_out, killed, _ = run_command_tree_ex(
        args, cwd, timeout=timeout, env=env, kill_grace_s=kill_grace_s)
    return rc, output, timed_out, killed
