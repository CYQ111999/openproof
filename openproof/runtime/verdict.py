"""Verdicts and exit codes: the only place a module result becomes a status code.

Two different questions live here on purpose:

* ``verdict_to_exit`` -- "a single module concluded X; what does the process
  exit with?" It is a pure function with a truth table, tested row by row.
* ``can_transition`` -- "is this execution-state change legal?" A verdict must
  never be written before execution finished, so ``queued -> succeeded`` is
  rejected.

``openproof.exit_codes.evaluate`` still owns the *scan* decision (four
dimensions, findings, severity threshold). That is a different problem, not a
second philosophy: one asks "did any finding cross the threshold", the other
asks "what did this one module conclude".
"""

from __future__ import annotations

from typing import Tuple

from ..exit_codes import FINDINGS, INCOMPLETE, OK, SCAN_FAILED
from ..models import CheckStatus

EXEC_STATES: Tuple[str, ...] = ("queued", "running", "succeeded", "failed", "cancelled")
VERDICTS: Tuple[str, ...] = tuple(s.value for s in CheckStatus)

_ALLOWED_TRANSITIONS = frozenset({
    ("queued", "running"),
    ("queued", "cancelled"),
    ("running", "succeeded"),
    ("running", "failed"),
    ("running", "cancelled"),
})

_VERDICT_STATUS = {v: CheckStatus(v) for v in VERDICTS}


def can_transition(old: str, new: str) -> bool:
    if old not in EXEC_STATES or new not in EXEC_STATES:
        return False
    return (old, new) in _ALLOWED_TRANSITIONS


def assert_transition(old: str, new: str) -> None:
    if not can_transition(old, new):
        raise ValueError(f"illegal task transition {old!r} -> {new!r}")


def verdict_to_exit(verdict: str, *, timed_out: bool = False, failed: bool = False,
                    fail_on_incomplete: bool = False) -> int:
    """Map one module verdict to a process exit code.

    Precedence (documented because the order is the contract):

    1. ``timed_out``            -> 4  (we ran, we could not conclude in time)
    2. ``failed``               -> 3  (OpenProof itself could not finish)
    3. ``ERROR``                -> 4
    4. ``FAIL``                 -> 1  (a concrete, actionable defect)
    5. ``SKIPPED``              -> 4 when ``fail_on_incomplete`` else 0
    6. ``PASS`` / ``WARNING``   -> 0

    Note that ``SKIPPED`` never maps to 1: "we did not check" is not "we found a
    problem", and it is never 0 in a strict run.
    """
    if timed_out:
        return INCOMPLETE
    if failed:
        return SCAN_FAILED
    status = _VERDICT_STATUS.get((verdict or "").upper())
    if status is None:
        raise ValueError(f"unknown verdict {verdict!r}; expected one of {VERDICTS}")
    if status is CheckStatus.ERROR:
        return INCOMPLETE
    if status is CheckStatus.FAIL:
        return FINDINGS
    if status is CheckStatus.SKIPPED:
        return INCOMPLETE if fail_on_incomplete else OK
    return OK


def verify_state_consistency(state: str, verdict, verdict_code) -> None:
    """Enforce the two invariants that keep the UI honest.

    * A task that did not finish has no verdict and no exit code.
    * A finished task always has both.
    """
    finished = state in ("succeeded", "failed", "cancelled")
    if not finished:
        if verdict is not None or verdict_code is not None:
            raise ValueError(
                f"task in state {state!r} must not carry a verdict "
                f"(got verdict={verdict!r}, code={verdict_code!r})"
            )
        return
    if state == "succeeded":
        if verdict is None or verdict_code is None:
            raise ValueError("a succeeded task must carry verdict and verdict_code")
    else:
        if verdict is not None:
            raise ValueError(f"task in state {state!r} must not have verdict {verdict!r}")
