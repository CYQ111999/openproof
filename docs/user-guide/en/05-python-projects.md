<!-- lang-nav -->
> **Language:** English | [简体中文](../zh/05-python-projects.md)

# 5. Python projects

Python gets the widest coverage: two static analyzers, `pip-audit` for
dependencies, and `pytest` for tests. All are optional; each missing one becomes
`SKIPPED` with the reason.

## 5.1 What runs

| Check | Tool | Command OpenProof runs |
|---|---|---|
| Static analysis | `ruff` | `ruff check --output-format concise <changed .py files>` |
| Static analysis | `bandit` | `bandit -q -f custom --msg-template "{abspath}:{line}: {msg}" <files>` |
| Dependencies | `pip-audit` | `pip-audit -r requirements.txt -f json` (preferred) or `pip-audit . -f json` |
| Tests | `pytest` | `pytest -q` |

Both `ruff` and `bandit` run when both are installed; findings are merged into
one `Static Analysis` check. If either crashes, the whole check becomes `ERROR`
— a crashed analyzer is not "no issues".

Two findings that surprise first-time users, both coming from the tools rather
than from OpenProof:

- **`bandit` flags `assert` in test files** (B101, "Use of assert detected").
  It is a `MEDIUM` finding even though asserts are normal in tests. Fix the
  code, or accept the `MEDIUM` — with the default `--fail-on critical` it does
  not block.
- **`ruff` style findings** (import order, formatting) are reported as
  `MEDIUM`. They are real lint findings, not security problems.

## 5.2 Install the tools

```bash
python -m pip install pytest ruff bandit pip-audit
```

Verify each one is visible to OpenProof (it uses `PATH`, not the current
interpreter's packages):

```bash
ruff --version
bandit --version
pytest --version
pip-audit --version
```

If a tool works via `python -m` but not as a command, its scripts directory is
not on `PATH` — OpenProof will report it as missing.

## 5.3 A realistic run

Project: `pyproject.toml`, `app.py`, no tests yet. All four tools installed:

```text
[2/5] Secret Detection         PASS  — No secrets detected in 2 scanned file(s)
[3/5] Static Analysis          PASS  — ruff reported no issues; bandit reported no issues
[4/5] Dependency Audit         PASS  — 1 auditor(s): PASS; 0 finding(s)
[5/5] Automated Tests          SKIPPED  — pytest collected no tests

Final Risk Level: LOW
Check Coverage:   3/4 (75.0%)
Not executed:     tests
```

`pytest collected no tests` is `SKIPPED`, not `FAIL`: pytest exits `5` when it
finds nothing to run, which is "nothing was checked", not "tests failed".

## 5.4 Test detection

`pytest -q` is executed when any of these exist at the project root:

- `pytest.ini`, `pyproject.toml`, `setup.cfg`, `tox.ini`
- a `tests/` directory
- a flat `test_*.py` or `*_test.py` next to the code

If none exist, the check is `SKIPPED` with `No recognized test framework
configuration`. If pytest is not installed, it is `SKIPPED` with `Python project
but pytest unavailable`.

pytest exit codes are mapped honestly:

| pytest exit | OpenProof status | Meaning |
|---|---|---|
| `0` | `PASS` | all collected tests passed |
| `1` | `FAIL` | at least one test failed (failure lines become findings) |
| `2`, `3`, `4` | `ERROR` | interrupted / collection error / internal error / usage error |
| `5` | `SKIPPED` | no tests collected — nothing was verified |

## 5.5 Dependency audit

- `requirements.txt` is preferred; `requirements-dev.txt` is also recognised.
- Otherwise `pyproject.toml` is audited with `pip-audit .`.
- The lookup needs network access to the advisory database. Offline, the check
  is `ERROR`, never "no vulnerabilities".
- Findings are `HIGH` by default (pip-audit does not expose CVSS in its JSON
  output).

`pip-audit` audits the declared requirements, not your virtual environment's
installed set, unless you point it at a requirements file that pins everything.

## 5.6 Monorepos and multiple manifests

Only manifests at the **project root** are detected. For a monorepo, scan the
subproject directly:

```bash
openproof scan services/billing --output reports/billing
```

Each run writes its own pair of reports; use a different `--output` per service
so they do not overwrite each other.

## 5.7 Recommended CI settings for Python

```bash
python -m pip install pytest ruff bandit pip-audit
openproof scan . --fail-on high --output reports
```

`--fail-on high` blocks on HIGH and CRITICAL. Do not add
`--fail-on-incomplete` unless you also guarantee that every tool is installed
in CI — otherwise a missing `bandit` will fail the job with exit `4`.

Next: [Node.js projects](06-nodejs-projects.md).
