# Package integrity — OpenProof 0.1.0rc1

> **Superseded (2026-12-13): documentation-only rebuild.** The bilingual
> documentation upgrade changed `README.md`, the top-level docs and the user
> guide tree, so the wheel and sdist were rebuilt. The sizes and hashes below
> describe the **2026-12-10 build** and no longer match `dist/`. The current
> values (wheel `85,898 B` / `e9762efa…06f9f87`, sdist `224,784 B` /
> `46ecf8db…f0c33638`) are recorded in `FINAL-PACKAGE-VERIFICATION.md`, which
> is the authoritative source for the shipped artifacts.
> No Python source file changed; only docs were added/translated.

All values below were measured from the actual files in `dist/` after the
final documentation changes. Hashes are the complete SHA-256 values, not
truncated. These artifacts were built on the same machine as the test runs;
they are **not byte-reproducible** because zip/gzip embed timestamps.

## 1. Artifact identity

| Field | Value |
|---|---|
| Build date | 2026-12-10 (local time) |
| Python used to build | CPython 3.13.14 |
| Operating system | Windows 11 |
| Version | `0.1.0rc1` |
| License | Apache-2.0 (`License-Expression` in wheel metadata) |
| Wheel | `openproof-0.1.0rc1-py3-none-any.whl` |
| Wheel size | 78,329 bytes |
| Wheel SHA-256 | `f6b878c29c2ea6f54d32f54fb9a92974c1ef9781c0da11bbe26475cb37b7f477` |
| sdist | `openproof-0.1.0rc1.tar.gz` |
| sdist size | 152,612 bytes |
| sdist SHA-256 | `09332fa6368b6134a837024e3021fa9913eaaa9e2f8c6c3dbd4f73237630c4bf` |

The build was performed offline with setuptools' PEP 517 backend because the
environment has no network and no `build` module:

```python
from setuptools import build_meta
from pathlib import Path
out = Path("dist").resolve(); out.mkdir(exist_ok=True)
build_meta.build_wheel(str(out))
build_meta.build_sdist(str(out))
```

executed with `PYTHONPATH="$PWD/.deps:$PWD/.deps/tools"`.

The two evidence documents in this directory were written after the build;
`prune docs/RELEASE-0.1.0rc1` in `MANIFEST.in` keeps them out of both
artifacts, so the hashes above still describe the final candidate.

`sha256sum dist/*` produced:

```text
f6b878c29c2ea6f54d32f54fb9a92974c1ef9781c0da11bbe26475cb37b7f477 *dist/openproof-0.1.0rc1-py3-none-any.whl
09332fa6368b6134a837024e3021fa9913eaaa9e2f8c6c3dbd4f73237630c4bf *dist/openproof-0.1.0rc1.tar.gz
```

## 2. Source consistency

All 16 `openproof/*.py` files in the wheel were byte-compared (SHA-256) with
the current source tree: **16/16 match**. Key sdist files (`openproof/baseline.py`,
`openproof/cli.py`, `README.md`, `CHANGELOG.md`, `ROADMAP.md`,
`docs/user-guide/en/15-baseline.md`) also match the checkout byte for byte.

Wheel metadata: `Version: 0.1.0rc1`, `License-Expression: Apache-2.0`,
`License-File: LICENSE`. There are **no unconditional runtime dependencies**;
all `Requires-Dist` lines are for the `dev` extra.

## 3. Package contents

| Check | Wheel | sdist |
|---|---|---|
| Total files | 22 | 56 |
| `LICENSE` | yes | yes |
| README / CHANGELOG / ROADMAP / CONTRIBUTING / SECURITY | README embedded in metadata | yes, all five |
| User guide files | no (wheels do not install docs) | 16 (`index.md` + 15 pages) |
| `openproof/baseline.py` module | yes | yes |
| `.openproof-baseline.json` project baseline | **no** | **no** |
| `docs/RELEASE-0.1.0rc1/` release archive | no | **no** (excluded by MANIFEST.in) |
| `docs/FINAL-*.md` audit records | no | **no** |
| `docs/launch/` prepared publicity | no | **no** |
| `tests/` and `fixtures/` (contain synthetic secrets) | no | **no** |
| `__pycache__`, `.venv`, `.pytest_cache`, logs | no | **no** |
| Local absolute path markers (workspace root, user home) | 0 | **0** |
| Credential-shaped literals (AWS/GitHub/etc.) | 0 | **0** |

Exclusions are implemented in `MANIFEST.in`; `.gitignore` covers the local
scratch directories that remain on disk (`.deps/`, `.tools/`, `build/`,
`dist/`, `audit-real-scan/`, `reports/`, caches).

## 4. Installation tests

Fresh virtual environments were created for each artifact:

```text
$ python -m pip install --no-index --find-links <dist> openproof==0.1.0rc1
Successfully installed openproof-0.1.0rc1

$ python -m pip install --no-build-isolation --no-index <sdist>
Successfully installed openproof-0.1.0rc1

$ openproof --version
openproof 0.1.0rc1          # wheel env
openproof 0.1.0rc1          # sdist env
```

The sdist install required local `setuptools`/`wheel` copied into the venv
because the environment is offline; a normal online sdist install was **not**
verified.

Both installed CLIs were run against a control project with a conflicting
baseline:

```text
wheel CLI:  exit 1, Baseline: conflict (raw 1, acknowledged 0, effective 1)
sdist CLI:  exit 1 --no-baseline, Baseline: disabled (raw 1, acknowledged 0, effective 1)
```

This proves the installed artifacts contain the baseline-conflict logic and
the `--no-baseline` switch, and neither ships a baseline file.

## 5. Reproducibility note

Re-running the same build command will produce different bytes because zip and
gzip store timestamps. The hashes above identify **this** build only. Anyone
verifying a later build must recompute them; do not compare against a hash
from an older audit document.
