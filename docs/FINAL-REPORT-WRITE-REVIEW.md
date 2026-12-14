# OpenProof — Final Report-Write Reliability Review (0.1.0-rc1)

**Scope:** `write_reports` durability and failure handling; re-verification of the
exit-code gate against the new failure mode; final artifact rebuild.
**Version:** `0.1.0-rc1` (PEP 440 `0.1.0rc1`) — unchanged, no new features.
**Date:** 2026-12-10
**Pass type:** reliability audit + release evidence, run against the **installed
wheel in a clean virtualenv**, never against the source tree.
**Scope of operations:** local only. No GitHub repo, no push, no PR, no PyPI, no
release, no cost. Historical audit reports were kept.

---

## 1. The defect

`write_reports` ended like this:

```python
json_path.write_text(json.dumps(result.to_dict(), ...) + "\n", encoding="utf-8")
md_path.write_text(render_markdown(result, recs), encoding="utf-8")
return [md_path, json_path]
```

Three problems, in increasing order of seriousness.

**1.1 `write_text` truncates before it writes.**
`Path.write_text` opens with `"w"`, which truncates the existing file to zero
bytes immediately. Between that moment and the last flushed byte, a valid report
has been destroyed and its replacement does not exist. A crash, a `kill -9`, a
full disk or a power loss in that window leaves a half-written file where the
previous report used to be. The tool's whole promise is "evidence you can trust";
this quietly broke it.

**1.2 A failure after the first write left a mismatched pair.**
JSON is written first. If the Markdown write then failed — read-only file,
file open in another program, permission denied, disk full — the directory held a
**new** JSON beside an **old or missing** Markdown. Two files that claim to
describe the same scan, describing two different scans. Nothing detected it.

**1.3 The failure was reported as success, then as a usage error.**
The CLI printed `Report generated:` and listed both paths *after* the exception
would have been raised, and caught `OSError` as `return 2`. Exit `2` promises
"usage error, nothing was scanned" — while a full scan had just completed. A CI
job reading `2` concludes "bad arguments" and a human reading the transcript
concludes "reports written".

Reproduced before the fix (source tree, Markdown target read-only):

```text
$ openproof scan proj --output out
...
Report generated:
  - out/openproof-report.md
  - out/openproof-report.json
$ echo $?
2
$ ls -l out
-rw-r--r-- openproof-report.json     # new, from this run
-r--r--r-- openproof-report.md       # old, from the previous run
```

---

## 2. Design

New module `openproof/report_io.py`, ~230 lines, no dependencies.

**Phase 1 — stage.** Every payload is rendered in memory first, then written to
`tempfile.mkstemp(dir=<target directory>)`, `flush`-ed and `fsync`-ed. Writing
the temp file in the target directory is deliberate: it makes the later move a
same-filesystem rename, which is what `os.replace` can do atomically. No target
is touched during this phase, so a staging failure leaves the directory exactly
as it was.

**Phase 2 — commit.** `os.replace(tmp, target)` per file: atomic on POSIX
(`rename(2)`) and on Windows (`MoveFileExW` with `MOVEFILE_REPLACE_EXISTING`).
A reader sees either the complete old file or the complete new one.

**Phase 3 — rollback.** If the second commit fails, the first is restored from a
byte snapshot taken before the commit. If that rollback *also* fails, the error
says so explicitly instead of pretending the directory is consistent.

**Cleanup.** Temporary files are removed on every path — staging failure, write
failure, commit failure, rollback failure — via `try/finally` plus explicit
unlinks. The rollback's own temp file is cleaned inside `_rollback`, because it
is not tracked by the caller (this leaked during development; see §5).

**File mode.** `mkstemp` creates `0600`. The new file inherits the previous
file's mode when one exists, else `0644`, so a report does not silently become
unreadable to the rest of the team on a POSIX CI box. Best effort; a `chmod`
failure is not worth failing a scan over.

**Error type.** `ReportWriteError(OSError)` carries `reason` (message without
absolute paths), `path` (the target that failed) and `committed` (targets
already replaced). Subclassing `OSError` keeps existing `except OSError` callers
working while new callers can be precise.

### 2.1 What is *not* claimed: two files are not one transaction

**This is not a two-file atomic commit, and the code does not pretend it is.**
There is no portable primitive that replaces two files in one operation. The
implementation is *stage both, then commit both, then compensate on failure*:

| Window | What a reader can observe |
|---|---|
| During staging | both targets still the previous complete files |
| Between commit 1 and commit 2 | one new file, one old file (sub-millisecond) |
| Power loss inside that window | the same mixed pair, permanently |
| Commit 2 fails, rollback succeeds | both previous files, byte-identical |
| Commit 2 fails, rollback fails | mixed pair; exit `5` and an explicit message |

The rollback is a **compensating action, not a transaction**. That distinction is
recorded in the README (Users section "How the files are written"), in the module
docstring, and pinned by
`tests/test_report_write.py::TestLimitIsDocumented`. Callers who must never read
a mixed pair can compare `scan_time` in the JSON with the timestamp in the
Markdown header, or gate on exit `5`.

---

## 3. Behaviour matrix

| Situation | Before | After |
|---|---|---|
| Normal write | 2 files, exit 0/1/4 | same, plus `fsync` + atomic rename |
| Staging fails (read-only dir, ENOSPC, EACCES) | JSON may be truncated, exit 2, "Report generated" | **neither** file touched, exit **5**, `reports NOT written` |
| JSON commit fails | JSON truncated, exit 2 | both files unchanged, exit **5** |
| Markdown commit fails | new JSON + old MD, exit 2, "Report generated" | JSON **rolled back**, both old files, exit **5** |
| Rollback fails too | not detected | exit **5**, message says the directory may mix runs |
| Output path is an existing file | exit 2 (`NotADirectoryError`) | unchanged — that *is* a usage error |
| Output directory missing | created | created (unchanged) |
| Temp files after failure | n/a (none created) | none left (tested) |
| Unrelated files in the output dir | untouched | untouched (tested) |
| Error message content | absolute paths from `OSError` | errno + system text only, no paths |
| Report content / JSON schema | — | byte-identical payloads; schema untouched |

Exit code for a write failure changed from `2` to a new `5`. `2` keeps its
meaning ("bad arguments; nothing was scanned"), which it did not deserve here.

---

## 4. Exit-code re-check (against the new failure mode)

| Requirement | Code path | Test | Clean-room result |
|---|---|---|---|
| `CRITICAL` blocks by default | `evaluate()` → `FINDINGS` | `test_critical_secret_exits_one` | `exit 1` |
| `ERROR` → `4` | `evaluate()` → `INCOMPLETE` | `test_error_check_exits_four` | `exit 4` (`--fail-on-incomplete`) |
| Usage error → `2` | `main()` pre-checks | `test_missing_path_exits_two` | `exit 2` |
| Internal crash → `3` | `try/except` around `run_scan` | `test_internal_crash_exits_three` | covered by unit test (hard to trigger from a clean wheel without a broken install) |
| `--fail-on none` does not disable the `ERROR` gate | `threshold is None` still checks `errored` | `test_error_exits_four_even_with_fail_on_none` | unit test |
| `--fail-on-incomplete` → `4` on `SKIPPED` | `fail_on_incomplete and skipped` | `test_cli_fail_on_incomplete_exits_four` | `exit 4` |
| **Report write failure never returns `0`** | `REPORT_FAILED` | `test_exit_code_is_five_not_two_and_not_zero` | `exit 5` |
| Report failure outranks a blocking finding | `write_error` checked after `evaluate` | `test_report_failure_outranks_the_findings_gate_but_still_reports_it` | `exit 5`, gate line still printed |
| gitleaks severity mapping | `_GITLEAKS_SEVERITY` | `test_rule_mapping`, `test_gitleaks_critical_secret_blocks_by_default` | unit test (gitleaks not installed in the clean venv) |
| JSON schema compatible | `to_dict()` unchanged | `test_schema_has_no_new_keys` | 9 top-level keys, `schema_version 1.0` |

`EXIT_CODE_MEANINGS` now has six entries. The contract test was **extended**, not
weakened: `test_numbers_are_stable` additionally asserts `REPORT_FAILED == 5`,
and `test_every_code_has_a_documented_meaning` now iterates the mapping itself so
a future code cannot be added without a meaning.

---

## 5. Defects found *while* writing these tests

Both were found by the new tests failing, not by inspection.

**5.1 A rollback temp file leaked on the failure path.** `_rollback` called
`stage_text` to restore the first report; when that restore itself failed, the
temp file it had just created was never unlinked — the caller's `finally` only
knows about files it staged itself. Caught by
`test_rollback_failure_is_reported_not_hidden` asserting "no temp files left".
Fixed by unlinking inside `_rollback` before re-raising.

**5.2 The error message leaked absolute paths.** `str(PermissionError)` from
`os.replace` embeds both the temp path and the target path:

```text
could not replace openproof-report.md (PermissionError: [WinError 5] 拒绝访问。:
'<local-temp>\openproof-rc1-report-test\out-critical\.openproof-tmp-mfw7iyh_.tmp'
-> '<local-temp>\openproof-rc1-report-test\out-critical\openproof-report.md')
```

Reports redact local paths by default; printing them here undid that in the one
artifact users paste into issue trackers. Fixed with `describe_os_error()`, which
keeps the exception type, `errno` and the system message only. Now:

```text
could not replace openproof-report.md (PermissionError (errno 13): 拒绝访问。);
it may be open in another program, or the directory may have become read-only
```

Pinned by `test_error_reason_contains_no_absolute_path` and
`test_describe_keeps_errno_and_system_text_but_drops_paths`.

---

## 6. Tests

New module `tests/test_report_write.py`: **40 tests**, covering the 12 required
scenarios plus the two defects above and the documentation requirement.

| # | Required scenario | Tests |
|---|---|---|
| 1 | JSON written normally | `test_json_written_and_parses`, `test_json_ends_with_a_newline` |
| 2 | Markdown written normally | `test_markdown_written_with_all_sections` |
| 3 | JSON write fails | `TestCommitFailure.test_json_commit_failure_leaves_the_directory_unchanged` |
| 4 | Markdown write fails | `test_markdown_commit_failure_rolls_the_json_back`, `..._removes_a_json_that_did_not_exist_before` |
| 5 | Temp file write fails | `test_temp_file_creation_failure_raises_report_write_error`, `test_fsync_failure_is_reported_and_temp_removed` |
| 6 | Target directory missing | `test_creates_a_missing_nested_directory`, `test_parent_that_is_a_file_is_a_report_write_error` |
| 7 | Target file occupied | `test_open_report_file_cannot_be_replaced` (real Windows share violation), `test_sharing_violation_is_wrapped_with_advice` |
| 8 | Existing reports protected | `test_targets_untouched_when_staging_fails`, `test_old_report_is_never_truncated`, `test_unrelated_files_in_the_output_directory_survive` |
| 9 | Temp files cleaned after failure | `test_failure_leaves_no_temp_files_in_the_output_directory`, `_assert_clean` in every failure test |
| 10 | Correct exit code on write failure | `test_exit_code_is_five_not_two_and_not_zero` |
| 11 | No false success | `test_never_prints_report_generated`, `test_stderr_names_the_target_and_the_exit_code_meaning` |
| 12 | Privacy unaffected | `TestPrivacyUnaffected` (4 tests: no raw key, no absolute path, `--include-path` still opt-in, redaction on the failure path) |

Additional: API contract (`test_return_value_is_markdown_first_then_json`),
`ReportWriteError` is an `OSError`, rollback-failure honesty, empty input, and
the documentation check.

**Existing 157 tests: all kept.** Two assertions in
`tests/test_exit_codes.py` were *extended* (the contract test now also pins `5`;
the meaning test iterates the mapping). No test was deleted, skipped or relaxed.

### Results

```text
$ python -m unittest discover -s tests
Ran 197 tests in 25.884s
OK (skipped=3)

$ PYTHONPATH=.deps python -m pytest tests -q
194 passed, 3 skipped, 49 subtests passed   (197 collected)
```

The 3 skips are platform-conditional, not disabled tests:

| Test | Runs on | Reason |
|---|---|---|
| `test_read_only_directory_is_a_report_write_error` | POSIX only | POSIX directory permissions; Windows uses ACLs, so the equivalent case is covered by the read-only *file* test |
| `test_open_report_file_cannot_be_replaced` | Windows only | requires a Windows sharing violation |
| one pre-existing skip in the earlier suite | — | unchanged from the previous round |

The Windows-only lock test is the real thing, not a mock: it opens
`openproof-report.md` with a plain `open()` (which does not grant
`FILE_SHARE_DELETE`) and asserts the replace fails, the old report is still
readable, and no temp file remains.

---

## 7. Clean-room verification (installed wheel only)

Independent directory `<local-temp>\openproof-rc1-report-test`, fresh
`venv`, `pip install --no-index --no-deps <wheel>` — **no** `gitleaks`, `ruff`,
`pytest` or `bandit` on `PATH`, and no import from the source tree. Full
transcript: `evidence.log` (347 lines; 11 recorded runs — 2×`0`, 3×`1`, 3×`2`,
1×`4`, 2×`5` — plus the recovery run after write permission was restored).

| Case | Command | Exit | Evidence |
|---|---|---|---|
| version | `openproof --version` | `0` | `openproof 0.1.0rc1` |
| clean project | `scan proj-clean --output out-clean` | `0` | both reports written |
| critical secret | `scan proj-critical --output out-critical` | `1` | `Gate: BLOCK`, 1 CRITICAL finding |
| high secret, default | `scan proj-high --output out-high` | `0` | below the default threshold |
| high secret, `--fail-on high` | `... --fail-on high` | `1` | threshold respected |
| incomplete audit | `scan proj-clean --output out-incomplete --fail-on-incomplete` | `4` | 3 of 4 gate checks SKIPPED |
| JSON mode | `scan proj-critical --format json --no-report` | `1` | stdout is one valid JSON document |
| missing path | `scan does-not-exist` | `2` | no report written |
| output is a file | `scan proj-clean --output not-a-dir.txt` | `2` | usage error, unchanged |
| invalid flag | `scan proj-clean --fail-on critcal` | `2` | argparse rejects it |
| **report write fails** | `attrib +R out-critical/openproof-report.md` then `scan proj-critical --output out-critical` | **`5`** | see below |
| JSON mode + write failure | same, `--format json` | **`5`** | stdout still one valid JSON document |

### 7.1 The report-write failure is real, not mocked

The target file was made read-only with `attrib +R`; on Windows
`MoveFileExW(..., MOVEFILE_REPLACE_EXISTING)` onto a read-only file fails with
`ERROR_ACCESS_DENIED`. Observed:

```text
$ openproof scan proj-critical --output out-critical
...
Gate:               BLOCK (exit 1)
Gate reason:        1 finding(s) at or above CRITICAL (1 CRITICAL); worst severity CRITICAL.

error: reports NOT written: could not replace openproof-report.md
  (PermissionError (errno 13): 拒绝访问。); it may be open in another program,
  or the directory may have become read-only
  target: out-critical/openproof-report.md
  the scan itself completed and the gate verdict is BLOCK (exit 1), but no
  report file backs it.
  exit 5 means: scan finished, evidence could not be saved.
$ echo $?
5
```

And the directory afterwards:

| Check | Result |
|---|---|
| JSON rolled back byte-for-byte to the previous run | **yes** (`sha256` identical) |
| Markdown untouched | **yes** (byte-identical, still starts with `# OpenProof Audit Report`) |
| JSON still valid and unchanged in schema | **yes** (`schema_version 1.0`, `CRITICAL`) |
| Temp files left behind | **none** |
| `Report generated:` printed | **no** |
| Absolute path in the error text | **no** |
| After `attrib -R`, re-run | **`exit 1`** (recovers, no manual cleanup) |

The JSON hash is the strongest single piece of evidence: the second run had
already produced a *different* JSON (different `scan_time`), it was committed,
the Markdown commit failed, and the file on disk was restored to the exact
pre-run bytes.

### 7.2 Privacy, licence and version in the clean room

| Check | Result |
|---|---|
| Raw AWS key in `openproof-report.json` / `.md` | absent from both |
| Absolute path in the JSON | absent (`<redacted-project-path>` present) |
| Raw key in stdout (JSON mode) | absent, including on the failure path |
| Absolute path in stderr | absent |
| `Name` / `Version` | `openproof` / `0.1.0rc1` |
| `License-Expression` / `License-File` | `Apache-2.0` / `LICENSE` |
| `LICENSE` shipped in the wheel | `openproof-0.1.0rc1.dist-info/licenses/LICENSE` |
| `Requires-Dist` | `pytest>=7; extra == "dev"` only (no runtime dependency) |

---

## 8. Artifacts

Rebuilt from a clean tree (`build/`, `dist/`, `*.egg-info` removed first) with
`setuptools.build_meta`:

| Artifact | Size | Files | SHA-256 |
|---|---|---|---|
| `openproof-0.1.0rc1-py3-none-any.whl` | 66,962 B | 21 | `29d2f20133435deae3b88dc69a768414f4c0dc88265baad22fef46e2faab56b5` |
| `openproof-0.1.0rc1.tar.gz` | 97,769 B | 42 entries | `6701011d9d51e158bac67ebdfe9c849a019d2f85027776994aa94a2fbfd3bba7` |

Content checks:

- wheel contains `openproof/report_io.py` (21 files, was 20);
- wheel metadata: `License-Expression: Apache-2.0`, `License-File: LICENSE`;
- sdist contains no `tests/`, no `fixtures/`, no `.deps/`, no `.tools/`;
- sdist excludes this document, `FINAL-EXIT-CODE-REVIEW.md` and
  `PUBLIC-RELEASE-CHECKLIST.md`, because each records one specific build and
  would go stale inside the next archive;
- no local absolute path in any sdist file (checked line by line).

**These hashes are not reproducible.** zip/gzip embed timestamps, so a rebuild of
the same sources produces different bytes and different hashes. The values above
identify *this* build; they are not a reproducibility claim.

---

## 9. Remaining risks (honest list)

1. **Two files are still not one atomic commit.** §2.1. A power loss between the
   two `os.replace` calls, or a failing rollback, can leave a mixed pair. Mitigated
   by exit `5`, an explicit message, and `scan_time` in both files — not eliminated.
2. **`fsync` guarantees the file, not the directory.** The rename is durable on
   POSIX only after the *directory* is fsynced, which this code does not do (no
   portable way to open a directory on Windows). A power loss can therefore lose
   the rename even though the data was flushed.
3. **`MAX_ROLLBACK_BYTES` (8 MiB) is a guess.** A previous report larger than
   that is not snapshotted, so a failed second commit cannot roll it back — the
   error still says the pair may be inconsistent. Real reports are tens of
   kilobytes; a project with thousands of findings could exceed it.
4. **The snapshot is read before staging, not under a lock.** Another process
   writing the same report between snapshot and commit would be overwritten. Two
   concurrent `openproof scan` runs into the same directory are not supported and
   not tested.
5. **The Windows lock test depends on `open()` semantics.** If CPython ever
   starts passing `FILE_SHARE_DELETE`, that test would fail — which is the correct
   signal, but it means the test is coupled to a CPython implementation detail.
6. **`REPORT_FAILED = 5` is a new number.** Scripts written against the previous
   RC that treat "non-zero" as "findings" will now see `5`. It is documented in
   the README, CHANGELOG and exit-code table, and it is still non-zero, but it is
   a contract change.
7. **Only Windows 11 + CPython 3.13 was executed.** The POSIX branch (directory
   permissions, `rename(2)`, `chmod` inheritance) is implemented and unit-tested
   only where the platform allows; it has not been run on Linux or macOS.
8. **`write_reports` still mutates the `ScanResult` it is given** (redaction,
   `recommendations`). Pre-existing, documented, unchanged by this round — but a
   caller that reuses the object after a failed write sees a redacted result.
9. **A non-`OSError` raised while rendering** (e.g. a future `to_dict` bug) still
   propagates as a traceback rather than exit `5`. Rendering happens before any
   file is touched, so nothing is corrupted; the exit code would be `1` from the
   interpreter, not `5`.
10. **The lint baseline is not clean, and this round did not fix it.** There is
    no `[tool.ruff]` section in `pyproject.toml`, so `ruff check` runs with its
    defaults and reports ~240 findings, overwhelmingly `UP006/UP035` (the
    codebase deliberately uses `typing.List/Dict/Tuple`) plus 8 pre-existing
    unused imports and 3 dead locals (`dependency_scanner.py:289`,
    `scanner.py:109`, `test_runner.py:180`). `ruff check --select F,E9` is clean
    for the new modules. Fixing the baseline is a separate change; doing it here
    would have mixed a refactor into a reliability fix.

---

## 10. Verdict

**Rating: A (conditional).**

The reported defect is fixed at the root, not at the symptom: writes are staged
and committed atomically *per file*, the pair is compensated on partial failure,
the failure surfaces as a distinct non-zero code, and the false success message
is gone. Two further defects were found and fixed by the new tests (temp-file
leak on the rollback path, absolute paths in the error text). All 157 previous
tests still pass, 40 new ones cover the failure matrix including a real Windows
sharing/permission failure, and the behaviour was verified against the installed
wheel in a clean environment.

The condition is the honesty clause: **this is not a two-file atomic commit and
is not claimed to be.** §9 lists nine remaining risks; items 1, 2 and 6 are the
ones a reviewer should read before publishing.

### Release recommendation

**Ship as `0.1.0rc1` after the user's own review — locally, not yet public.**
No blocker was found: no path writes a partial report, no path reports success
without evidence, and no path returns `0` after a failed write. Before a public
release, the README's limitation paragraph (§2.1) and the exit-code table should
be read as part of the release notes, because `5` is new and a stale CI script
may interpret it as "findings".

---

## Appendix — commands used as evidence

```bash
# tests (source tree)
python -m unittest discover -s tests
PYTHONPATH=.deps python -m pytest tests -q
python -m unittest tests.test_report_write -v

# build
rm -rf build dist openproof.egg-info
PYTHONPATH=.deps python -c "from setuptools import build_meta as bm; bm.build_wheel('dist'); bm.build_sdist('dist')"

# clean room
python -m venv venv
./venv/Scripts/python.exe -m pip install --no-index --no-deps dist/openproof-0.1.0rc1-py3-none-any.whl
./venv/Scripts/openproof.exe --version

# real report-write failure (Windows: read-only target)
./venv/Scripts/openproof.exe scan proj-critical --output out-critical   # exit 1
attrib +R out-critical\openproof-report.md
./venv/Scripts/openproof.exe scan proj-critical --output out-critical   # exit 5
attrib -R out-critical\openproof-report.md
```
