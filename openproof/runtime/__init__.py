"""Platform runtime: modules, tasks, events, evidence.

This package is the platform layer that sits *beside* the existing scanner:

    openproof.scanner   -> the built-in five-dimension scan (unchanged)
    openproof.runtime   -> modules as adapters, tasks, events, evidence

Design rules enforced here
--------------------------
* **Zero third-party dependencies.** Everything imports from the standard
  library plus ``openproof.models`` / ``openproof.report_io`` / ``openproof.privacy``.
* **No module code is ever imported.** A module is a JSON manifest plus an
  external process (or MCP/HTTP endpoint). Discovery reads files only.
* **Two separate states.** ``Task.state`` says how far execution got;
  ``Envelope.status`` says what was concluded. A verdict is never written
  before execution finished.
* **Evidence is content addressed.** ``ev1-<sha256[:16]>`` cannot be swapped
  without the digest changing, and a recompute mismatch is an error, not a
  warning.
"""

from __future__ import annotations

__all__ = [
    "adapter",
    "contract",
    "doctor",
    "envelope",
    "eventlog",
    "evidence",
    "events",
    "goalrun",
    "governance",
    "licensing",
    "planner",
    "manifest",
    "registry",
    "runner",
    "taskstore",
    "verdict",
]
