"""Sample app used only for OpenProof self-tests (contains a fake secret)."""
import os

# Intentionally fake key to verify the secret detector; never used anywhere.
API_KEY = "AKIAIOSFODNN7EXAMPLE"
password = "supersecretvalue123"


def add(a, b):
    return a + b


def risky_eval(user_input):
    # Static analyzers (bandit) should flag this.
    return eval(user_input)
