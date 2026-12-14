"""Static assets for the workbench.

This module has no logic. It exists so ``openproof/webui/static`` is part of the
Python package and therefore ships inside a wheel: ``openproof serve`` must work
from an installed package with no Node toolchain present.

The files here are produced by Vite from ``web/``:

    cd web && npm install && npm run build

Do not edit anything under ``static/`` by hand -- the next build replaces it.
"""
