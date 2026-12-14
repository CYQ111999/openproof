"""Make the fixture importable when pytest runs with this directory as root.

pytest inserts the *test file's* directory (``tests/``) into ``sys.path``, not
the project root, so ``from src.app import add`` failed at collection and the
intentionally failing assertion never executed. Adding the project root here
keeps the fixture's intent: one test passes, one test fails on purpose.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
