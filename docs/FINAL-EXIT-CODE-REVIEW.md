# Final Exit-Code Review — 0.1.0-rc1

**Scope:** CLI exit codes and the automated blocking gate (`--fail-on`,
`--fail-on-incomplete`), plus one severity-mapping defect found while testing
the gate.
**Version:** `0.1.0rc1` (unchanged).
**Boundaries kept:** no repository created, nothing pushed, no Release, no PyPI,
no code upload, no paid service. Only the project directory and one independent
temporary directory (`<clean-room>`) were touched.

**Verdict: A (with conditions).** The exit status is now a documented, tested
contract; a `CRITICAL` finding can no longer exit `0`; reports are written
before the code is decided; the JSON schema is unchanged. Conditions are listed
in §9.

---

## 1. The problem

`openproof scan` ended with an unconditional `return 0`:

```python
# before (openproof/cli.py)
        if args.format == "json":
            print(json.dumps(result.to_dict(), indent=2, ensure_ascii=False))
        return 0
```

So a scan that reported a leaked AWS key exited `0`. The README documented the
limitation instead of fixing it ("Findings do not change the exit code in
0.1.0-rc1"), and the release-readiness test even pinned it:

```python
# tests/test_release_readiness.py, before
self.assertEqual(rc, 0)   # a CRITICAL GitHub token still exited 0
```

For CI that is the worst possible failure mode: the pipeline is green and the
report nobody reads says `CRITICAL`.

### Before / after, same input

Project: one file, `AWS_KEY = "AKIA…"` (a CRITICAL finding).

| | Before | After (default) |
|---|---|---|
| Exit code | `0` | `1` |
| Terminal verdict | none | `Gate: BLOCK (exit 1)` |
| Reports | written | written (identical content) |
| `risk.overall` | `CRITICAL` | `CRITICAL` |
| Findings in JSON | 1 | 1 (unchanged) |

`--fail-on none` restores the old status for scripts that need it, without
touching the report.

---

## 2. Exit-code design

New module: `openproof/exit_codes.py` (pure, no I/O, 39 tests).

| Code | Name | Meaning | Typical cause |
|---|---|---|---|
| `0` | `OK` | Scan completed; nothing reached the blocking threshold. | clean project, or findings below `--fail-on` |
| `1` | `FINDINGS` | Scan completed; at least one finding reached the threshold. | `CRITICAL` secret with the default policy |
| `2` | `USAGE` | Usage error; nothing was scanned. | missing path, path is a file, `--output` is a file, invalid flag |
| `3` | `SCAN_FAILED` | The scan itself could not complete. | an internal exception in `run_scan` |
| `4` | `INCOMPLETE` | The audit could not confirm safety. | a check in `ERROR`, a `FAIL` with no finding, or (with `--fail-on-incomplete`) skipped checks |
| `5` | `REPORT_FAILED` | The scan finished but the reports could not be written. | read-only/full disk, a report file open in another program, permission denied |

Numbers are a public contract and are never renumbered; the test suite pins all
six values (`TestExitCodeContract.test_numbers_are_stable`).

`5` was **added** in the report-reliability round, not renumbered: `0`–`4` keep
the meaning they had. It exists because the old code returned `2` (usage error)
for a failed report write, which was wrong twice over — the arguments were
valid, and `2` promises "nothing was scanned" while a full scan had just
completed. See `docs/FINAL-REPORT-WRITE-REVIEW.md`.

### Precedence

```
2 (usage)  >  3 (crash)  >  5 (report not written)  >  1 (blocking finding)  >  4 (incomplete)  >  0
```

`2`/`3` are decided before any report exists; `5`/`1`/`4`/`0` are decided *after*
the reports are written (or fail to be). A blocking finding outranks an errored
check because it is the more urgent, directly actionable problem — and every
non-zero code is distinct, so nothing is silent either way.

`5` outranks `1` on purpose: a CI job that cannot save its artifacts is broken
whatever the findings said, and the gate verdict is still printed to the log, so
the finding is not lost — only the evidence file is missing.

### Status vocabulary is not flattened

| Status | Effect on the exit code | Why |
|---|---|---|
| `PASS` | none | a real verdict |
| `WARNING` | via finding severity | the findings gate applies |
| `FAIL` | via finding severity; `FAIL` **without** a finding → `4` | a verdict that cannot name its own finding cannot be trusted |
| `SKIPPED` | none by default; `4` with `--fail-on-incomplete` | not a pass, not a failure: it lowers coverage |
| `ERROR` | `4`, always — even with `--fail-on none` | a crashed scanner is not "no risk" |
| `UNKNOWN` | none directly | it is a risk *level*, not a check status |

`--fail-on none` disables the **findings** gate only. The integrity gate
(`ERROR` → `4`) stays on, so "none" can never mean "ignore a broken scanner".

### Threshold semantics

| `--fail-on` | Blocks on | Default |
|---|---|---|
| `critical` | `CRITICAL` | ✔ |
| `high` | `CRITICAL`, `HIGH` | |
| `medium` | `CRITICAL`, `HIGH`, `MEDIUM` | |
| `low` | `CRITICAL`, `HIGH`, `MEDIUM`, `LOW` | |
| `none` | nothing | |

`INFO` never blocks. The gate reads **finding severities**, not `risk.overall`:
a `CRITICAL` risk level always implies a `CRITICAL` finding, while a `HIGH`
overall produced only by low coverage must not fail a build. This keeps the gate
predictable and keeps the report and the process status independent.

---

## 3. Implementation

| File | Change |
|---|---|
| `openproof/exit_codes.py` | **new.** Constants, `threshold_severity()`, `evaluate()` → `GateDecision(code, reason, evidence)`. No I/O, no mutation of the result. |
| `openproof/cli.py` | `--fail-on` / `--fail-on-incomplete`; `run_scan` wrapped so an internal exception returns `3` instead of a traceback; decision taken after `write_reports`; `Gate:` lines printed in text mode and to stderr in `--format json` mode (stdout stays pure JSON). |
| `openproof/secrets_scanner.py` | gitleaks rule ids now map to the severity the built-in detector already used (see §7). |
| `tests/test_exit_codes.py` | **new.** 39 tests. |
| `tests/test_release_readiness.py` | one assertion updated (`rc == 0` → `rc == 1`) because it pinned the old bug; the detector is now forced with a mock so the case is machine-independent. |
| `README.md` | exit-code table, `--fail-on` table, precedence, behaviour-change note; real terminal sample refreshed. |
| `CHANGELOG.md` | `BREAKING` entry, new flags, gitleaks severity change. |
| `ROADMAP.md`, `docs/risk-rules.md` | test count; "risk level vs. exit code" section. |
| `MANIFEST.in` | this document is excluded from the sdist (it records one build). |

### Compatibility

* `main()` still returns `int`; `run_scan()` and every dataclass are unchanged.
* **JSON schema untouched**: `schema_version: "1.0"`, same nine top-level keys,
  no `exit_code` field (the exit status is a process concern). Pinned by
  `test_schema_has_no_new_keys`.
* Markdown report content unchanged (only the terminal gained two lines).
* No finding is created, dropped, re-ordered or downgraded by the gate —
  `test_gate_does_not_mutate_findings` compares the serialized findings before
  and after `evaluate()`.

---

## 4. New tests (39) against the 12 required scenarios

| # | Requirement | Tests |
|---|---|---|
| 1 | no risk → `0` | `TestNoRiskExitsZero` (2) |
| 2 | `CRITICAL` → non-zero | `TestCriticalBlocksByDefault` (3) |
| 3 | `HIGH` respects the threshold | `TestHighThreshold` (2) |
| 4 | `MEDIUM` respects the threshold | `TestMediumThreshold` (2) |
| 5 | `--fail-on none` does not block | `TestFailOnNone` (2) |
| 6 | scanner `ERROR` ≠ success | `TestScannerError` (5) |
| 7 | `SKIPPED` is not `PASS` | `TestSkippedIsNotPass` (4) |
| 8 | JSON report exists on a non-zero exit | `TestReportsUnderNonZeroExit` (5) |
| 9 | Markdown report exists on a non-zero exit | `TestReportsUnderNonZeroExit` (5) |
| 10 | usage errors stay `2` | `TestUsageErrors` (6) |
| 11 | missing path → `2` | `TestUsageErrors.test_missing_path_exits_two` |
| 12 | default privacy unaffected | `TestReportsUnderNonZeroExit.test_default_privacy_still_applies_on_a_blocking_exit` |

Extra coverage beyond the list: stable numeric contract, invalid `--fail-on`
rejected (`ValueError`, never silently "none"), `FAIL`-without-finding → `4`,
`ERROR` under `--fail-on none` → `4`, report-before-decision ordering,
stdout purity in JSON mode, and gitleaks severity mapping (§7).

Every test executes real code: the real CLI, real scanners, real files on disk.
No test asserts a hardcoded `PASS`, and no test was deleted.

---

## 5. Full regression

| Command | Result |
|---|---|
| `python -m unittest discover -s tests` | `Ran 157 tests … OK` (26.6 s) |
| `PYTHONPATH=.deps python -m pytest tests -q` | `157 passed, 48 subtests passed` (26.2 s) |

157 = 118 pre-existing + 39 new. Nothing skipped: the live gitleaks and
osv-scanner integration tests ran against the real binaries.

---

## 6. Clean-room verification (installed wheel only)

`<clean-room>` = independent directory, `python -m venv`, `pip install
--no-index --no-deps openproof-0.1.0rc1-py3-none-any.whl`. Python 3.13.14.
No gitleaks / ruff / bandit / pytest on `PATH`, so the built-in detector ran —
i.e. the wheel's own code, not the source tree.

| # | Command | Exit | Report |
|---|---|---|---|
| 1 | `openproof scan proj-clean --output out-clean` | `0` | yes |
| 2 | `openproof scan proj-critical --output out-critical` | **`1`** | yes |
| 3 | `openproof scan proj-high --output out-high` | `0` | yes |
| 4 | `openproof scan proj-high --fail-on high` | **`1`** | yes |
| 5 | `openproof scan proj-medium --output out-medium` | `0` | yes |
| 6 | `openproof scan proj-medium --fail-on medium` | **`1`** | yes |
| 7 | `openproof scan proj-critical --fail-on none` | `0` | yes |
| 8 | `openproof scan proj-clean --fail-on-incomplete` | **`4`** | yes |
| 9 | `openproof scan proj-critical --format json --no-report` | **`1`** | n/a (stdout JSON) |
| 10 | `openproof scan does-not-exist` | `2` | no |
| 11 | `openproof scan proj-clean --output not-a-dir.txt` | `2` | no |
| 12 | `openproof scan proj-clean --fail-on critcal` | `2` | no |

Real transcript of case 2 (exit `1`):

```text
$ openproof scan proj-critical --output out-critical

OpenProof Security & Quality Scanner
============================================
[1/5] Git Changes Analysis     SKIPPED  — Not a git repository; scanned all 1 source file(s) instead
[2/5] Secret Detection         FAIL  — 1 potential secret(s) in 1 scanned file(s) (1 high/critical, 0 me…
[3/5] Static Analysis          SKIPPED  — No static analysis tool available for changed languages
[4/5] Dependency Audit         SKIPPED  — No recognized dependency manifest found
[5/5] Automated Tests          SKIPPED  — No recognized test framework configuration

Final Risk Level: CRITICAL
Check Coverage:   1/4 (25.0%)
Not executed:     static, dependencies, tests

Report generated:
  - out-critical/openproof-report.md
  - out-critical/openproof-report.json
Gate:               BLOCK (exit 1)
Gate reason:        1 finding(s) at or above CRITICAL (1 CRITICAL); worst severity CRITICAL.
→ exit 1
```

Report content in that same run (privacy and evidence intact):

```text
- **Path:** `<redacted-project-path>`

## 5. Secret Detection
- **Status:** FAIL
| CRITICAL | high | `app.py` | 1 | AWS access key id (pattern: aws_access_key) — evidence: `AKIA…UV (len=20)` |
```

* `grep -c "AKIA…"` over both reports → `0` (the raw key never appears).
* `grep -c "workbuddy"` over both reports → `0` (no local path).
* JSON keys: `checks, git, project_path, recommendations, risk, scan_time,
  schema_version, tool, tool_version` — unchanged.
* `openproof scan … --format json 2>/dev/null | python -c "json.load(sys.stdin)"`
  → parses, so the gate message did not contaminate stdout.
* `python -m openproof.cli scan proj-critical` → also `1` (module entry point
  behaves like the console script).

Case 8 transcript (exit `4`), showing that the report is written *before* the
code is set:

```text
Report generated:
  - out-incomplete/openproof-report.md
  - out-incomplete/openproof-report.json
Gate:               INCOMPLETE (exit 4)
Gate reason:        3 of 4 gate check(s) did not run (static, dependencies, tests); --fail-on-incomplete requires a complete audit.
→ exit 4
```

---

## 7. Defect found while testing the gate: gitleaks severity

The gate exposed a second bug. `_gitleaks_scan` labelled **every** gitleaks hit
`HIGH`, while the built-in detector classified the same AWS key `CRITICAL`. On a
machine with gitleaks installed, `--fail-on critical` therefore **passed** an AWS
key — the silent pass the whole change is meant to remove.

Fixed by mapping gitleaks rule ids to the severities the built-in patterns
already use (`aws-access-token`, `github-pat`, `private-key`,
`gcp-service-account`, … → `CRITICAL`; `jwt` → `MEDIUM`; unknown rules stay
`HIGH`, since gitleaks' rules are high-confidence by construction).

Verified against the real binary (v8.18.4), same fixture as the integration test:

```text
status: FAIL | tool: gitleaks
  CRITICAL github-pat         line 2
  CRITICAL aws-access-token   line 1
```

---

## 8. Artifacts

Rebuilt after the change (`dist/`), installed and exercised in the clean room:

| File | Size | SHA-256 |
|---|---|---|
| `openproof-0.1.0rc1-py3-none-any.whl` | 60,607 B | `55dcfdeefb54792f5a5927fee771474616742d5c24b78cdc595a9d74d0381bfa` |
| `openproof-0.1.0rc1.tar.gz` | 91,150 B | `2158122381798bda743f9c712fba0935aaabf7e3c4849e9f3f03e8500fd6d62f` |

Wheel: 20 files (adds `openproof/exit_codes.py`), `License-Expression:
Apache-2.0`, no tests/fixtures. sdist: 41 entries, no `tests/`, `fixtures/`,
`.deps/`, `.tools/`, and no build-record documents.

These hashes supersede the ones in `docs/PUBLIC-RELEASE-CHECKLIST.md`, which
describes the previous build. Builds are not byte-reproducible (zip/gzip
timestamps), so a rebuild will produce different hashes; the values above are
the ones that were actually installed and tested.

---

## 9. Remaining risks (honest list)

1. **One deliberate breaking change.** A script that treated "exit 0" as "scan
   ran" now sees `1`/`4`. Mitigation: `--fail-on none` restores the old status;
   documented in README and CHANGELOG. This is the only old assertion that
   changed, and it encoded the bug.
2. **`--fail-on-incomplete` is strict by design.** On a machine without
   ruff/pytest/pip-audit it returns `4` for almost every project. That is the
   honest answer ("3 of 4 areas were never checked"), but it is opt-in for that
   reason.
3. **gitleaks mapping is a curated list.** A new gitleaks rule for a
   critical-grade credential that is not in `GITLEAKS_CRITICAL_RULES` falls back
   to `HIGH`, so it blocks only with `--fail-on high`. The list is tested and
   easy to extend; the fallback is intentionally conservative, not silent.
4. **`--fail-on` is severity-based, not category-based.** With `--fail-on none`
   a `CRITICAL` finding exits `0` by request; the report still says `CRITICAL`.
   A pipeline that sets `none` has explicitly opted out of gating.
5. **Code `3` is only reachable through an internal exception.** No test forces
   a *partial* report write failure (e.g. disk full between the JSON and the
   Markdown file); `write_reports` is not transactional.
6. **Platform coverage is still Windows 11 + CPython 3.13 only.** Exit codes are
   plain integers and the logic is platform-independent, but no POSIX run was
   recorded for this change.
7. **`INFO` findings never block**, even with `--fail-on low`. Intentional, but
   it means a future `INFO`-only rule cannot fail a build.

---

## Appendix — commands used as evidence

```text
python -m unittest discover -s tests                     → Ran 157 tests … OK
PYTHONPATH=.deps python -m pytest tests -q               → 157 passed, 48 subtests
python -m unittest tests.test_exit_codes                 → Ran 39 tests … OK
python -c "from setuptools import build_meta as bm; bm.build_wheel('dist'); bm.build_sdist('dist')"
<clean-room>/venv/Scripts/python -m pip install --no-index --no-deps dist/openproof-0.1.0rc1-py3-none-any.whl
<clean-room>/venv/Scripts/openproof.exe --version        → openproof 0.1.0rc1        (exit 0)
<clean-room>/venv/Scripts/openproof.exe scan proj-critical --output out-critical     (exit 1)
<clean-room>/venv/Scripts/openproof.exe scan proj-clean --fail-on-incomplete         (exit 4)
<clean-room>/venv/Scripts/openproof.exe scan does-not-exist                          (exit 2)
```

Full clean-room transcript: `<clean-room>/evidence.log` (377 lines, 12 cases).
