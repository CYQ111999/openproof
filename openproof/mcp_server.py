"""OpenProof MCP server -- newline-delimited JSON-RPC 2.0 over stdio.

Run with::

    python -m openproof.mcp_server

This is a *separate* entry point.  It deliberately does NOT call
:func:`openproof.cli.main` or :func:`openproof.cli._ensure_utf8_output`: the CLI
reconfigures stdout/stderr and prints progress, gate and report paths, any of
which would corrupt a stdio protocol channel.  Instead this module owns all
I/O itself:

* stdout receives ONLY JSON-RPC frames, serialized with ``ensure_ascii=True``
  so the wire is plain ASCII and immune to cp1252/UTF-8 console differences;
* stderr receives every diagnostic, including any stray ``print`` from a
  reused library, via a redirect installed around each ``dispatch`` call;
* capability functions are imported and called directly -- no CLI subprocess,
  no network, no upload, no hook rewrite.

The protocol logic itself lives in :mod:`openproof.mcp_protocol` as a pure
function so it can be tested without spawning a process.
"""

from __future__ import annotations

import json
import sys
from contextlib import contextmanager
from typing import Any, Optional, TextIO

from .mcp_protocol import dispatch, parse_frame


@contextmanager
def _stdout_to_stderr(diagnostic_stream: TextIO):
    """Route stray library prints to stderr during one dispatch.

    The protocol response is later written to the captured ``stdout`` object,
    not through ``sys.stdout``, so this redirect cannot swallow a response.
    """
    original = sys.stdout
    try:
        sys.stdout = diagnostic_stream
        yield
    finally:
        sys.stdout = original


def serve_stdio(stdin: Optional[TextIO] = None,
                stdout: Optional[TextIO] = None,
                stderr: Optional[TextIO] = None) -> None:
    """Serve newline-delimited JSON-RPC until stdin reaches EOF.

    Blank lines are ignored.  Malformed JSON yields a JSON-RPC error frame
    with ``id: null``; it never terminates the session.  One output line is
    written per request (a batch array yields one array response).
    """
    source = stdin if stdin is not None else sys.stdin
    sink = stdout if stdout is not None else sys.stdout
    diagnostic = stderr if stderr is not None else sys.stderr

    for line in source:
        if not line.strip():
            continue
        frame, parse_error = parse_frame(line)
        with _stdout_to_stderr(diagnostic):
            response = parse_error if parse_error is not None else dispatch(frame)
        if response is None:  # notification -- no reply, by JSON-RPC rule
            continue
        payload = json.dumps(response, ensure_ascii=True,
                             separators=(",", ":")) + "\n"
        sink.write(payload)
        sink.flush()


def run(argv: Any = None) -> None:
    """Console entry point.  ``argv`` is accepted for symmetry but unused."""
    serve_stdio()


def main(argv: Any = None) -> None:
    run(argv)


if __name__ == "__main__":  # pragma: no cover - exercised via subprocess tests
    main()

__all__ = ["serve_stdio", "run", "main"]
