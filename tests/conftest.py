"""Test-local conftest.

The shared helpers live in :mod:`tests._runtime_helpers` -- see the note there
about ``conftest`` not being a unique module name in this repository. This file
exists only so pytest has a collection hook point that puts the repo root on
``sys.path`` before the test modules are imported.
"""

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
