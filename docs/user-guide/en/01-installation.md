<!-- lang-nav -->
> **Language:** English | [简体中文](../zh/01-installation.md)

# 1. Installation

OpenProof is a Python package with **zero runtime dependencies**. The analyzers
it calls (`gitleaks`, `ruff`, `pytest`, …) are separate programs you install
yourself — see [08-external-tools.md](08-external-tools.md).

## 1.1 What you need first

| Requirement | Notes |
|---|---|
| Python 3.9 or newer | `requires-python = ">=3.9"`. Only CPython 3.13 was actually executed for this release candidate. |
| pip | `python -m pip --version` |
| git (optional) | Without it, OpenProof scans all source files instead of a diff. |
| `setuptools>=77` + `wheel` | Only when installing from the **source archive** or a checkout, not from the wheel. |

Check your interpreter:

```bash
python --version
python -m pip --version
```

If `python` is not found on Windows, try `py --version`; if `python` is Python 2
on macOS/Linux, use `python3`.

## 1.2 Install from the wheel (recommended)

```bash
python -m pip install openproof-0.1.0rc1-py3-none-any.whl
```

The wheel pulls in nothing. To install into an isolated environment instead:

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

python -m pip install openproof-0.1.0rc1-py3-none-any.whl
```

## 1.3 Install from the source archive

The build backend needs `setuptools>=77` because the license is declared with
PEP 639 metadata (`license = "Apache-2.0"`):

```bash
python -m pip install "setuptools>=77" wheel
python -m pip install openproof-0.1.0rc1.tar.gz
```

If you are offline and the build requirements are not available, install the
wheel instead — it is already built.

## 1.4 Install from a source checkout

```bash
git clone <repository-url> openproof
cd openproof

# A) no install at all — run the launcher
python run.py scan .

# B) regular install
python -m pip install .

# C) editable install with test tools
python -m pip install -e ".[dev]"
```

`python run.py` adds the checkout to `sys.path`, so it always uses the code in
that directory — handy while developing, but it does **not** prove the packaged
artifact works. For that, install the wheel in a clean environment.

## 1.5 Verify the installation

```bash
openproof --version        # openproof 0.1.0rc1
openproof scan --help
```

Both should exit `0`. If `openproof` is not found, the scripts directory is not
on `PATH`. Find it and either add it, or use the module form, which is the same
program:

```bash
python -m openproof.cli --version
python -c "import sysconfig; print(sysconfig.get_path('scripts'))"
```

## 1.6 Upgrade and uninstall

```bash
python -m pip install --upgrade openproof-<newer>-py3-none-any.whl
python -m pip uninstall openproof
```

Upgrading replaces the package only; reports already written are untouched.

## 1.7 Optional analyzers

Nothing else is required, but coverage is low without them. A minimal useful
set:

```bash
python -m pip install pytest ruff bandit pip-audit
```

`gitleaks` and `osv-scanner` are standalone binaries — see
[08-external-tools.md](08-external-tools.md) for install commands and how to
verify them.

## 1.8 Common install problems

| Symptom | Cause | Fix |
|---|---|---|
| `error: invalid command 'bdist_wheel'` | `wheel` missing during a source build | `python -m pip install "setuptools>=77" wheel` |
| `License-Expression` / PEP 639 error while building | setuptools too old | `python -m pip install --upgrade "setuptools>=77"` |
| `openproof: command not found` | scripts dir not on `PATH` | use `python -m openproof.cli`, or add the scripts dir |
| `No module named openproof` | installed into a different interpreter | install with `python -m pip`, not a bare `pip` |
| Permission denied during install | system Python | use a virtual environment |

Next: [your first scan](02-first-scan.md).
