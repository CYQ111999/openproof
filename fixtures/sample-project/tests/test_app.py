"""Intentionally failing test to verify OpenProof records failures honestly."""
from src.app import add


def test_add_ok():
    assert add(1, 2) == 3


def test_add_fail():
    assert add(1, 2) == 4  # deliberate failure
