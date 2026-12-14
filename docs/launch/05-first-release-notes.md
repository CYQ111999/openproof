# First release notes — v0.1.0rc1

*Draft for the GitHub Releases page. Mark it as a **pre-release**; it is a
release candidate, not a stable 1.0.*

---

## OpenProof v0.1.0rc1

Local-first verification for AI-generated code.

OpenProof runs real local checks against the code you changed, writes the
evidence to Markdown and JSON, and gives CI a stable exit code. It is built
around one rule: a check that did not run is **not** a pass.

### Highlights

- **Five checks in one command** — git changes, secrets, static analysis,
  dependency audit, test execution.
- **Honest status vocabulary** — `PASS`, `WARNING`, `FAIL`, `SKIPPED`, `ERROR`.
  `SKIPPED` and `ERROR` lower coverage and are never reported as passes.
- **Coverage-aware risk rating** — five dimensions, worst-dimension-wins; below
  50% coverage with no concrete finding the verdict is `UNKNOWN`, not `LOW`.
- **CI exit codes `0`–`5`** — `1` blocking finding, `2` usage error, `3` scan
  failed, `4` cannot confirm safety, `5` reports not written. `--fail-on`
  selects the threshold; `--fail-on-incomplete` rejects skipped checks.
- **Privacy on by default** — local absolute paths are replaced with
  placeholders; secret values are redacted before they reach a report.
- **Safe report writing** — staged to a temporary file, `fsync`-ed, moved with
  `os.replace`; the pair is rolled back if the second write fails. The two files
  are *not* one atomic transaction, and the README says so.
- **Zero runtime dependencies** — the core runs on a bare Python interpreter.

### Install

```bash
python -m pip install openproof-0.1.0rc1-py3-none-any.whl
openproof --version
```

From source:

```bash
python -m pip install "setuptools>=77" wheel
python -m pip install openproof-0.1.0rc1.tar.gz
```

Optional analyzers raise coverage; each missing one is reported as `SKIPPED`:

```bash
python -m pip install pytest ruff bandit pip-audit
# gitleaks / osv-scanner: standalone binaries from their releases
```

### Quick start

```bash
mkdir demo && cd demo
printf 'AWS_KEY = "AKIA%s"\n' "ZZ7Q2XK9MN4PQTUV" > app.py
openproof scan . --output reports
echo $?        # 1 — CRITICAL finding blocks by default
```

Read `reports/openproof-report.md`. Remove the key and re-run: the exit code
becomes `0` (the level may stay `UNKNOWN` if no analyzers are installed — that
is coverage, not a finding).

### Exit codes

| Code | Meaning |
|---|---|
| `0` | nothing reached the threshold |
| `1` | a finding reached the threshold |
| `2` | usage error — nothing scanned |
| `3` | the scan failed |
| `4` | the audit could not confirm safety |
| `5` | reports could not be written |

Precedence: `2` → `3` → `5` → `1` → `4` → `0`.

### Verification status

Only these were run against real projects on a real machine: `git`,
`gitleaks` 8.18.4, `osv-scanner` 2.1.0, `pytest` 9.2.0, `ruff` 0.17.6,
`bandit` 1.9.4, `pip-audit` 2.10.1, `npm audit`, `go vet` / `go test`.

**Not verified:** `eslint` (no binary/config available), Linux, macOS,
CPython 3.9–3.12 (declared, not executed).

### Known limitations

- The built-in secret regex is a fallback, not a replacement for gitleaks.
- `osv-scanner` runs with `--no-resolve`: transitive dependencies are not
  resolved.
- Dependency audits need network access; offline they are `ERROR`.
- Static analysis covers Python, Go and JS/TS only.
- Test execution only runs an allowlisted command; custom scripts are
  `SKIPPED` by design.
- Whole-project fallback is capped at 300 files / 2 MiB per file.
- Only the project root is scanned for manifests (no monorepo recursion).
- On POSIX, absolute paths outside common roots are only redacted when they
  start with the scanned project root.
- OpenProof does not detect all vulnerabilities, does not guarantee code is
  safe, and is not a substitute for a professional security audit.

### License

Apache-2.0. Optional analyzers are separate programs under their own licenses;
see `docs/THIRD-PARTY.md`.
