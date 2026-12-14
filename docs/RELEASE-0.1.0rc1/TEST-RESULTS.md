# Test results — OpenProof 0.1.0rc1

All results below were executed locally on **Windows 11 + CPython 3.13.14** on
2026-12-10. The raw logs and machine-readable evidence were produced under
`audit-real-scan/final/` on the audit machine. That directory is **gitignored
and is not part of the public repository, the sdist or the wheel**; file names
below are cited for traceability of the local audit, not as links a fresh
clone can open. The reproducible source of truth is this file's commands and
the test suite in `tests/`, which anyone can re-run.
No result in this file is copied from an older round without re-running it.

## 1. Full test suites

```text
$ python -m unittest discover -s tests
Ran 265 tests in 56.225s
OK (skipped=3)
UNITTEST_EXIT=0

$ PYTHONPATH="$PWD/.deps:$PWD/.deps/tools:$PWD" python -m pytest tests/ -q
262 passed, 3 skipped, 78 subtests passed in 49.72s
PYTEST_EXIT=0
```

Logs: `audit-real-scan/final/unittest_release.log`,
`audit-real-scan/final/pytest_release.log`.

### Skipped tests and reasons

`python -m pytest tests/ -q -rs` reported:

```text
SKIPPED [1] tests\test_phase3_safety.py:159: integration fixture not present
SKIPPED [1] tests\test_phase3_safety.py:189: integration fixture not present
SKIPPED [1] tests\test_report_write.py:263: POSIX directory permissions
```

The two integration fixtures are external-project setups kept out of the
default suite; the POSIX permission test is conditional on a non-Windows
filesystem. No test was deleted or weakened to obtain a pass. Test totals:
225 before the baseline/Git-Diff audit round, +34 in that round, +6 in the
duplicate-conflict/`--no-baseline` round = **265**.

## 2. Baseline security and duplicate handling

`tests/test_baseline_security.py` (now 24 tests) was run as part of both
suites. It covers the 15 security audit items plus duplicate conflicts:

- missing, empty, corrupt and field-invalid baselines → no suppression;
- duplicate entries with identical reason → warning, one acknowledgement;
- duplicate entries with different reason, or different rules on the same
  file+line (including aliases) → whole baseline rejected with status
  `conflict`, zero acknowledged findings and CRITICAL still blocking;
- absolute paths, `../` traversal and mixed-separator bypass → rejected;
- renamed file or one-character edit → old entry no longer matches;
- unreadable baseline → explicit read error, never a safe pass;
- JSON/Markdown record severity, reason, file, line, digest and counts.

Real CLI evidence (`audit-real-scan/final/release_e2e_transcript.txt`):

```text
$ python -m openproof.cli scan . --format text --no-report --fail-on critical
# cwd: local conflict-control project
exit: 1
Baseline:           conflict (raw 1, acknowledged 0, effective 1)
Baseline conflict:  entries 1 and 2 share the same match condition but give different reasons  (no entries applied)
Gate:               BLOCK (exit 1)
```

## 3. Git Diff end-to-end

`tests/test_gitdiff_e2e.py` (16 tests) uses independent temporary git
repositories; it ran green in both suites. It exercises new/modified/deleted/
renamed files, unchanged historical files, clean-tree fallback, non-repo and
invalid-repo cases, injected git failure, `--base`, reports/risk/exit codes
and baseline interaction.

Real CLI evidence (`audit-real-scan/final/gitdiff_release.json`):

```text
exit: 0
git.is_repo: true
git.files: 9 changed files (app.py modified, several added)
git_changes: PASS
secrets: PASS
baseline: active, raw 1 / acknowledged 1 / effective 0
```

Earlier in the same repository, changing the acknowledged line reopened the
CRITICAL finding and produced exit 1 (see `docs/FINAL-BASELINE-GITDIFF-AUDIT.md`).

## 4. Real secret blocking

Control project outside `tests/` with AWS-style keys in `app.py`, a GitHub-style
token in `index.js` and an AWS-style value in `main.go`:

```text
$ python -m openproof.cli scan . --format json --no-report --fail-on critical
exit: 1
secrets: FAIL, 3 findings (3 CRITICAL)
baseline: active, raw 3 / acknowledged 0 / effective 3
```

Evidence: `audit-real-scan/final/realrisk_release.json`. The baseline file was
present in that project; none of the real secrets were acknowledged and
severity/exit code were not lowered.

## 5. `--no-baseline`

```text
$ python -m openproof.cli scan . --format text --no-report --fail-on critical --no-baseline
exit: 1
Baseline:           disabled (raw 1, acknowledged 0, effective 1)
Gate:               BLOCK (exit 1)
```

Verified with source CLI, installed wheel CLI and installed sdist CLI. A unit
test also asserts the terminal text, JSON metrics (`baseline_disabled: true`,
no `acknowledged_findings`) and Markdown `raw 1, acknowledged 0, effective 1`.

## 6. Installed-package tests

Fresh virtual environments, one for each artifact:

```text
$ python -m pip install --no-index --find-links <dist> openproof==0.1.0rc1      # wheel
$ python -m pip install --no-build-isolation --no-index <sdist>                 # offline sdist
$ openproof --version
openproof 0.1.0rc1     (both environments)
```

The wheel scan of the conflict project returned `conflict`, exit 1; the sdist
scan with `--no-baseline` returned `disabled`, exit 1. Details in
`PACKAGE-INTEGRITY.md`.

## 7. Exit codes and reports

| Command | Exit | Evidence |
|---|---|---|
| self-scan `--fail-on critical` | 0 | `audit-real-scan/final/selfscan_release.json`: secrets PASS, 31 raw / 31 acknowledged / 0 effective |
| `scan --bad-flag` | 2 | stderr: `unrecognized arguments: --bad-flag` |
| real-risk scan `--fail-on critical` | 1 | 3 CRITICAL findings |
| baseline conflict scan | 1 | `conflict`, 0 acknowledged |
| `--no-baseline` scan | 1 | `disabled`, 0 acknowledged |
| `scan . --fail-on none` | 0 | threshold disabled |
| `scan . --output <dir>` | 0 | both `openproof-report.md` and `openproof-report.json` written |

Full command/response transcript:
`audit-real-scan/final/release_e2e_transcript.txt`.

## 8. Privacy

The JSON scans above report `"project_path": "<redacted-project-path>"` and
redacted `repo_root`; no local absolute path appears in terminal, JSON or
Markdown output. `--include-path` remains an explicit opt-out and was compared
in earlier rounds. Report evidence is in
`audit-real-scan/final/release-reports/`.
