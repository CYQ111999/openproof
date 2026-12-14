#!/usr/bin/env python3
"""Direct launcher: run `python run.py scan .` with no install required."""
import sys
from openproof.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
