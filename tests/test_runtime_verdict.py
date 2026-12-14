"""The exit-code contract, the state machine, and the two honesty invariants.

The truth table is the whole point: it is what a CI author writes ``if`` against,
so every row is pinned here. In particular SKIPPED must never become 1 ("we did
not check" is not "we found a defect") and ERROR must never become 0.
"""

import pytest

from openproof.runtime.verdict import (
    EXEC_STATES,
    can_transition,
    verdict_to_exit,
    verify_state_consistency,
)

OK, FINDINGS, SCAN_FAILED, INCOMPLETE = 0, 1, 3, 4


@pytest.mark.parametrize(
    "verdict, kwargs, expected",
    [
        ("PASS", {}, OK),
        ("WARNING", {}, OK),
        ("FAIL", {}, FINDINGS),
        ("SKIPPED", {}, OK),
        ("SKIPPED", {"fail_on_incomplete": True}, INCOMPLETE),
        ("ERROR", {}, INCOMPLETE),
        ("ERROR", {"fail_on_incomplete": True}, INCOMPLETE),
        # Precedence: a timeout outranks everything; an internal failure outranks
        # whatever the module managed to say before it died.
        ("PASS", {"timed_out": True}, INCOMPLETE),
        ("FAIL", {"timed_out": True}, INCOMPLETE),
        ("PASS", {"failed": True}, SCAN_FAILED),
        ("FAIL", {"failed": True}, SCAN_FAILED),
        ("ERROR", {"failed": True}, SCAN_FAILED),
        ("FAIL", {"timed_out": True, "failed": True}, INCOMPLETE),
    ],
)
def test_exit_code_truth_table(verdict, kwargs, expected):
    assert verdict_to_exit(verdict, **kwargs) == expected


def test_verdict_is_case_insensitive():
    assert verdict_to_exit("pass") == OK
    assert verdict_to_exit("Fail") == FINDINGS


@pytest.mark.parametrize("verdict", ["", "UNKNOWN", None, "SKIP"])
def test_unknown_verdict_raises_rather_than_defaulting(verdict):
    # Defaulting to 0 here would turn a typo into a green build.
    with pytest.raises(ValueError):
        verdict_to_exit(verdict)


@pytest.mark.parametrize(
    "old, new",
    [
        ("queued", "running"),
        ("queued", "cancelled"),
        ("running", "succeeded"),
        ("running", "failed"),
        ("running", "cancelled"),
    ],
)
def test_legal_transitions(old, new):
    assert can_transition(old, new)


@pytest.mark.parametrize(
    "old, new",
    [
        ("queued", "succeeded"),      # must have run first
        ("queued", "failed"),
        ("running", "queued"),        # no going back
        ("succeeded", "running"),     # terminal
        ("failed", "succeeded"),
        ("cancelled", "running"),
        ("running", "running"),       # not idempotent: a run id changes
    ],
)
def test_illegal_transitions(old, new):
    assert not can_transition(old, new)


def test_exec_states_are_the_documented_five():
    assert EXEC_STATES == ("queued", "running", "succeeded", "failed", "cancelled")


def test_unfinished_task_must_not_carry_a_verdict():
    verify_state_consistency("queued", None, None)
    verify_state_consistency("running", None, None)
    with pytest.raises(ValueError):
        verify_state_consistency("running", "PASS", 0)


def test_succeeded_task_must_carry_both_verdict_and_code():
    verify_state_consistency("succeeded", "PASS", 0)
    with pytest.raises(ValueError):
        verify_state_consistency("succeeded", None, None)
    with pytest.raises(ValueError):
        verify_state_consistency("succeeded", "PASS", None)


@pytest.mark.parametrize("state", ["failed", "cancelled"])
def test_aborted_task_must_not_carry_a_verdict(state):
    verify_state_consistency(state, None, None)
    with pytest.raises(ValueError):
        verify_state_consistency(state, "ERROR", 4)
