# OpenProof — Final Pre-Release Review

**Version:** `0.1.0-rc1` (PEP 440: `0.1.0rc1`)
**Review date:** 2026-12-10
**Scope:** local release candidate at the project root (path intentionally omitted)
**Reviewer role:** project owner + independent release auditor (same person, two passes)
**Status:** local RC only — nothing was pushed, published, uploaded or paid for.

> **Superseded in part.** This document is the historical record of the
> pre-release review. The clean-room install pass that followed it found three
> further defects (credential files skipped in whole-project scans, npm
> `ENOLOCK` misdiagnosed, misleading status wording) and fixed them. Test counts
> here (98) predate that pass — the current, authoritative numbers and evidence
> are in [`PUBLIC-RELEASE-CHECKLIST.md`](PUBLIC-RELEASE-CHECKLIST.md).

---

## 0. Verdict

| Item | Result |
|---|---|
| License | Apache-2.0, full official text, metadata consistent |
| Path privacy | ON by default, verified across Markdown, JSON, stdout, tool output |
| Distribution packages | wheel 19 files / sdist 35 files, no local, test or secret-bearing files |
| Test suite | **98 tests, 98 pass, 0 fail, 0 skipped** (unittest and pytest) |
| Historical defects | 13/13 have passing regression tests |
| New defects found in this review | 15 (4 HIGH, 5 MEDIUM, 6 LOW) — **all fixed and regression-tested** |
| External tools | 9 of 10 verified against real binaries; `eslint` **not tested** |

**Rating: A — ready to enter formal release preparation, with the conditions in §9.**
No known unfixed defect exists on any path that was actually executed. The
rating is conditional: `eslint` was never run, POSIX was never executed, and
`osv-scanner --no-resolve` does not cover transitive dependencies. If the
project intends to *advertise* ESLint support or "complete dependency
coverage", those claims would be false today and the rating should drop to B
until they are verified.

---

## 1. Changes made in this round

### 1.1 New files

| File | Purpose |
|---|---|
| `LICENSE` | Complete Apache-2.0 text (11,358 bytes, 202 lines) |
| `CHANGELOG.md` | Keep-a-Changelog history for `0.1.0rc1` |
| `MANIFEST.in` | Explicit sdist contents + prune rules |
| `openproof/privacy.py` | Path-redaction layer (every string field) |
| `docs/THIRD-PARTY.md` | Licenses of the optional external tools |
| `docs/FINAL-PRE-RELEASE-REVIEW.md` | This report |
| `tests/test_release_readiness.py` | 35 new tests (license, privacy, packaging, audit fixes) |
| `fixtures/sample-project/conftest.py` | Makes the fixture importable so its deliberate failure actually runs |

### 1.2 Modified files

| File | Change |
|---|---|
| `pyproject.toml` | PEP 639 `license = "Apache-2.0"` + `license-files`; setuptools>=77; keywords; package excludes |
| `openproof/cli.py` | Default redaction, `--include-path`, deprecated `--no-path`, output-dir validation, secret redaction before any output |
| `openproof/report_generator.py` | `include_path` parameter, `redact_result_secrets()`, bounded finding list, surrogate-safe writes |
| `openproof/utils.py` | `redact_secrets_in_text()` (tool output + linter messages) |
| `openproof/git_analyzer.py` | Fixed `.env` path mangling; base-diff failures surfaced; `-` refs rejected |
| `openproof/secrets_scanner.py` | Empty scope is SKIPPED for every detector; gitleaks internal error is ERROR, not PASS |
| `openproof/dependency_scanner.py` | OSV for uncovered manifest families; `pip-audit <project>`; ENOLOCK → SKIPPED |
| `openproof/static_analyzer.py` | Redact credentials echoed by bandit at the source |
| `openproof/test_runner.py` | Detect flat `test_*.py` layout |
| `README.md` | License section, privacy section, honest tool-verification matrix, scope/limitations |
| `LICENSE-DECISION.md` | Now records the decision (Apache-2.0) + conflict check + NOTICE reasoning |
| `ROADMAP.md` | "Release hardening (0.1.0-rc1)" section |
| `docs/schema.md` | Redacted `project_path` example + privacy semantics |
| `docs/architecture.md` | `privacy.py` in the module map and data flow |
| `docs/INDEPENDENT-AUDIT.md`, `docs/RELEASE-CANDIDATE-AUDIT.md` | Historical-status banners pointing here |
| `.gitignore`, `fixtures/sample-project/.gitignore` | `.ruff_cache/`, `.pytest_cache/` |

---

## 2. License verification

**Command / evidence**

```text
$ python -c "…sha256(LICENSE)…"
bytes 11358  lines 202
has Apache header: True   has END: True   has APPENDIX: True
sha256: cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30
```

The digest is identical to `https://www.apache.org/licenses/LICENSE-2.0.txt`
(downloaded during this review, exit code 0). Sections 1–9 and the appendix are
present; the file is not an abridged summary.

| Check | Result |
|---|---|
| `pyproject.toml` license expression | `License-Expression: Apache-2.0` in wheel METADATA |
| License shipped in wheel | `openproof-0.1.0rc1.dist-info/licenses/LICENSE` (11,358 bytes) |
| README license section | States Apache-2.0 and links `LICENSE` |
| Vendored third-party code | None — `openproof/` imports only stdlib + internal modules |
| Foreign copyright headers | None (`grep Copyright/SPDX/Licensed under` → 0 hits) |
| Runtime dependencies | None (`dependencies = []`) |
| License conflict | None; optional tools are MIT / Apache-2.0 / BSD-3-Clause / Artistic-2.0, all invoked as separate processes |
| NOTICE file | Not required (no bundled third-party code); reasoning recorded in `LICENSE-DECISION.md` |
| Copyright line | **Not added.** No name was invented; the owner may add one before announcing. |

Test coverage: `TestLicense` (4 tests), all passing.

---

## 3. Path-privacy verification

### 3.1 Design

`openproof/privacy.py` rewrites **every string** in a `ScanResult`:
`project_path`, `git.repo_root`, git file paths, `CheckResult.summary`,
`detail` (raw tool stdout/stderr), `ToolInfo.command/note/version`, finding
`file/message/evidence`, `metrics` (recursively), risk `reason`/`rationale`, and
recommendations. Placeholders: `<redacted-project-path>`, `<redacted-path>`,
`<redacted-home>`. Field names, types and `schema_version` are untouched.

### 3.2 Verified behaviour

| # | Check | Command / test | Result |
|---|---|---|---|
| P1 | Default JSON/MD contain no absolute path | `main(["scan", tmp, "--output", out])` → `test_cli_default_report_contains_no_absolute_path` | PASS |
| P2 | `project_path` is `<redacted-project-path>` | same test | PASS |
| P3 | `--include-path` restores the absolute path | `test_cli_include_path_emits_absolute_path` | PASS |
| P4 | `--no-path` still accepted, redacts | `test_deprecated_no_path_flag_is_still_accepted` | PASS |
| P5 | Schema keys unchanged after redaction | `test_default_redaction_removes_paths_from_every_field` | PASS |
| P6 | Home dir / username removed from free text | `test_home_and_username_are_redacted_in_free_text` | PASS |
| P7 | Relative paths and prose (`and/or`, `http://`) untouched | `test_relative_paths_are_not_touched` | PASS |
| P8 | Unicode root (`项目 目录`) redacted | `test_unicode_project_root_is_redacted` | PASS |
| P9 | Real pytest traceback redacted | self-scan report §8: `<redacted-project-path>\tests\test_app.py`, `<redacted-home>\.workbuddy\…` | PASS |
| P10 | Large output performance | 1.8 MB string → 0.13 s, no leak | PASS |
| P11 | Redaction idempotent | `test_redaction_is_idempotent` | PASS |

Real report proof (`fixtures/sample-project` scan):

```text
- **Path:** `<redacted-project-path>`
| MEDIUM | high | `<redacted-project-path>\src\app.py` | 6 | Possible hardcoded password: '<redacted>' |
```

`grep -c "supersecretvalue123\|ghp_<36 chars>" docs/sample-report.md` → `0`.

---

## 4. Distribution package inspection

Built with the declared backend (`setuptools.build_meta.build_sdist/build_wheel`),
`PYTHONPATH=.deps`, exit code 0.

| Artifact | Files | Forbidden matches |
|---|---:|---|
| `openproof-0.1.0rc1-py3-none-any.whl` | 19 | 0 |
| `openproof-0.1.0rc1.tar.gz` | 35 | 0 |

Forbidden set: `.tools/`, `.deps/`, `.tmp-integration/`, `audit-real-scan/`,
`reports/`, `fixtures/`, `tests/`, `__pycache__/`, `*.log`, `*.pyc`, `.env`.

**Wheel contents:** 13 modules (`__init__`, `cli`, `dependency_scanner`,
`git_analyzer`, `models`, `privacy`, `report_generator`, `risk_engine`,
`scanner`, `secrets_scanner`, `static_analyzer`, `test_runner`, `utils`) +
`METADATA`, `WHEEL`, `entry_points.txt`, `top_level.txt`, `RECORD`,
`licenses/LICENSE`.

**Sdist contents:** `LICENSE`, `README.md`, `CHANGELOG.md`, `ROADMAP.md`,
`LICENSE-DECISION.md`, `MANIFEST.in`, `pyproject.toml`, `setup.cfg`, 13 package
modules, 7 `docs/*.md`, `openproof.egg-info/*`. No tests, no fixtures, no
binaries, no logs.

**Why tests and fixtures are excluded:** they intentionally contain synthetic
AWS keys and GitHub tokens. Shipping them would distribute fake credentials and
trip secret scanners downstream. They remain in the source repository.

**Install verification**

```text
$ pip install --target .tmp-integration/wheel-final2 --no-deps --no-index dist/openproof-0.1.0rc1-py3-none-any.whl
Successfully installed openproof-0.1.0rc1
$ PYTHONPATH=… python -m openproof.cli --version
openproof 0.1.0rc1
$ PYTHONPATH=… python -m openproof.cli scan fixtures/sample-project --output … --no-report
[1/5] … PASS   [2/5] Secret Detection FAIL   [3/5] Static Analysis SKIPPED
[4/5] Dependency Audit SKIPPED   [5/5] Automated Tests SKIPPED
```

Entry point `openproof = openproof.cli:main` is present in `entry_points.txt`;
the installed CLI starts and scans.

---

## 5. Test results

**Command:** `python -m unittest discover -s tests` → `Ran 98 tests … OK` (exit 0)
**Command:** `python -m pytest tests -q` → `98 passed, 32 subtests passed` (exit 0)

| File | Tests | Status |
|---|---:|---|
| `test_audit_regressions.py` (phase 2) | 22 | PASS |
| `test_phase3_safety.py` (phase 3) | 16 | PASS |
| `test_git_analyzer.py` | 5 | PASS |
| `test_models.py` | 3 | PASS |
| `test_report_generator.py` | 3 | PASS |
| `test_risk_engine.py` | 5 | PASS |
| `test_scanner_e2e.py` | 3 | PASS |
| `test_secrets_scanner.py` | 6 | PASS |
| **Original subtotal** | **63** | **PASS** |
| `test_release_readiness.py` (this round) | 35 | PASS |
| **Total** | **98** | **PASS** |

- 0 failed, 0 skipped, 0 errors, 0 "not tested" inside the suite.
- No original test was deleted, skipped or weakened. Two original tests changed
  only because the product changed: the license/README assertion and the
  PEP 639 metadata assertion in the **new** module.
- The suite was also run with every external tool on `PATH`
  (`gitleaks`, `osv-scanner`, `ruff`, `bandit`, `pip-audit`, `pytest`, `go`,
  `npm`): `Ran 98 tests … OK` in 126.8 s. This matters because the suite must not
  depend on tools being absent.

Status vocabulary used in this report: **PASS / FAIL / SKIPPED / BLOCKED /
ERROR / NOT TESTED**. `SKIPPED` and `NOT TESTED` are never counted as passing.

---

## 6. External tool verification (real binaries, real runs)

| Tool | Version evidence | What was actually executed | Result |
|---|---|---|---|
| git | `git --version` (mingw64) | real repos, rename, `.env`, `--base HEAD~1` | PASS |
| gitleaks | `.tools/gitleaks.exe` (8.18.4 build; binary prints "version is set by build process") | fixture scan → 2 findings; whole-repo scan → 16 findings, all in tests/fixtures | PASS |
| osv-scanner | `osv-scanner version: 2.1.0` | `go.mod` project → 73 advisories (Go 1.21 stdlib) | PASS |
| ruff | `ruff 0.17.6` | fixture → 1 finding; 300-file project → 600 findings | PASS |
| bandit | `bandit 1.9.4` (Python 3.13.14) | fixture → 5 findings; 300-file project → 900 findings | PASS |
| pip-audit | `pip-audit 2.10.1` | `requirements.txt` with `requests==2.31.0` → 6 CVEs; `pyproject.toml` project → PASS | PASS |
| pytest | `pytest 9.2.0` | 98-test suite; failing test; collection error path | PASS |
| npm audit | npm 10.9.9 / node 22.23.4 | `lodash@4.17.20` → 1 vulnerable dependency | PASS |
| go vet / go test | Go toolchain on PATH | `fmt.Printf("%d", "x")` → vet finding; failing test → FAIL | PASS |
| eslint | not installed | — | **NOT TESTED** |

Honest limitations confirmed during these runs:

- `osv-scanner` runs with `--no-resolve`; transitive dependencies are not
  resolved. Every dependency detail line states this.
- `gitleaks` 8.18.4 has no directory-exclusion flag: it scans the whole project
  root (8.0 s on this repo including `.deps`) and findings are filtered to the
  in-scope files afterwards. On a huge `node_modules` this can hit the 180 s
  timeout, which is reported as `ERROR` — never `PASS`.
- Go projects report stdlib advisories for the pinned Go version (73 findings
  for `go 1.21`), which is noisy but factual.

---

## 7. Historical defects (B01–B13) → regression tests

All 13 from `docs/INDEPENDENT-AUDIT.md` still have a passing regression test:

| ID | Defect | Regression test | Status |
|---|---|---|---|
| B01 | gitleaks non-JSON → false PASS | `test_gitleaks_non_json_output_is_error_not_pass` | PASS |
| B02 | `git status` failure ignored | `test_git_status_failure_is_not_silently_ignored` | PASS |
| B03 | own reports re-scanned | `test_own_report_files_not_scanned_as_source`, `test_second_scan_does_not_include_previous_report` | PASS |
| B04 | one secret → two findings | `test_deduplicate_same_secret_detected_by_multiple_patterns` | PASS |
| B05 | evidence leaked secret fragment | `test_long_secret_evidence_reveals_no_contiguous_segment` | PASS |
| B06 | tool ERROR masked by findings | `test_error_from_one_tool_not_masked_by_another_tools_findings` | PASS |
| B07 | only first manifest audited | `test_multiple_manifests_all_audited` | PASS |
| B08 | test output leaked secret | `test_failure_findings_redact_secrets` | PASS |
| B09 | npm allowlist bypass (CRITICAL) | `test_destructive_node_eval_script_rejected`, `test_arbitrary_node_script_rejected`, `test_pretest_hook_cannot_delete_sentinel`, `test_posttest_hook_cannot_delete_sentinel`, `test_npmrc_script_shell_cannot_delete_sentinel` | PASS |
| B10 | doc placeholder reported as secret | `test_placeholder_assignment_not_a_finding`, `test_placeholder_not_counted_as_high_confidence` | PASS |
| B11 | staged `A ` reported as modified | `test_staged_new_file_is_added_not_modified` | PASS |
| B12 | deleted/renamed handling untested | `test_deleted_file_reported_as_deleted_not_modified`, `test_renamed_file_detected` | PASS |
| B13 | raw `detail` carried secrets | `TestSecretRedactionInMessages` + B08 tests | PASS |

---

## 8. New defects found in this review (all reproduced, fixed, tested)

| ID | Sev | Area | Defect (reproduced) | Fix | Regression test |
|---|---|---|---|---|---|
| B14 | **HIGH** | git_analyzer | `str.lstrip("./")` turned `.env` into `env`; the file most likely to hold a real secret was never scanned (`SKIPPED "binary or too large"`) | strip only a literal `./` prefix | `test_dot_env_is_analyzed_and_scanned` |
| B15 | **HIGH** | secrets_scanner | gitleaks internal error (`ERR error=… cannot find the file`) with an empty report returned **PASS** — a false negative on secrets | detect `ERR`/`error=` in stderr when the report is empty → `ERROR` | `test_gitleaks_internal_error_is_not_a_pass` |
| B16 | **HIGH** | static_analyzer / report | bandit echoes the credential: `Possible hardcoded password: 'supersecretvalue123'` appeared verbatim in Markdown, JSON and recommendations (a full fake GitHub token too) | redact at source + `redact_result_secrets()` on every field before output | `TestSecretRedactionInMessages` (3 tests) |
| B17 | **HIGH** | dependency_scanner | Polyglot project (`package.json` + `go.mod`): npm PASS meant osv-scanner never ran; Go dependencies were silently unaudited and the check reported PASS | run OSV for every manifest family not yet covered; add an explicit `uncovered-manifests` SKIPPED sub-result | `test_osv_runs_for_a_family_npm_cannot_cover`, `test_unaudited_manifest_is_reported_when_no_auditor_covers_it` |
| B18 | MEDIUM | git_analyzer | Failed `git diff base...HEAD` (and the `..` fallback) produced "no changes" with an empty note | record the failure in `GitChanges.note` | `test_failed_base_diff_is_reported_not_silently_clean` |
| B19 | MEDIUM | dependency_scanner | `pip-audit -r pyproject.toml` is invalid → `ERROR` on every PEP 621 project | use `pip-audit <project_path>` for pyproject, `-r` only for requirements files | `test_pip_audit_uses_project_mode_for_pyproject` |
| B20 | MEDIUM | test_runner | Flat layout (`test_app.py` next to the code) not detected → tests `SKIPPED` although pytest was installed | `_has_python_tests()` also matches `test_*.py` / `*_test.py` | `test_flat_test_file_layout_is_detected` |
| B21 | MEDIUM | secrets_scanner | With gitleaks installed, an empty file scope returned PASS ("no secrets") for a scan that read nothing | empty scope → `SKIPPED` before any detector runs | `test_empty_scope_is_skipped_even_with_gitleaks` |
| B22 | MEDIUM | report_generator | A non-UTF-8 filename (surrogate from `surrogateescape`) aborted report writing with `UnicodeEncodeError` — no report at all | write with `errors="replace"` | `test_non_utf8_filename_does_not_abort_report_writing` |
| B23 | LOW | cli | `--output` pointing at an existing file raised a traceback | validated before the scan; `NotADirectoryError` handled → exit 2 | `test_output_path_that_is_a_file_fails_cleanly` |
| B24 | LOW | dependency_scanner | npm `ENOLOCK` (no lockfile) reported as `ERROR` | `SKIPPED` with the real reason | `test_missing_npm_lockfile_is_skipped_not_error` |
| B25 | LOW | report_generator | Recommendations were rendered from the pre-redaction list in Markdown | re-read `result.recommendations` after redaction | covered by B16 tests |
| B26 | LOW | report_generator | 1,500 findings produced a 182 KB Markdown file | list capped at 200 with a pointer to JSON (JSON keeps all) | `test_markdown_finding_list_is_bounded_for_large_scans` |
| B27 | LOW | git_analyzer | A `--base` value starting with `-` was passed to git as an option | rejected with an explicit note | `test_base_ref_starting_with_dash_is_rejected` |
| B28 | LOW | fixtures | Fixture test module was unimportable, so its deliberate failure never executed | `conftest.py` adds the project root to `sys.path` | verified by self-scan (1 real failure) |

Severity tally: **4 HIGH, 5 MEDIUM, 6 LOW.** No defect was left unfixed.

Additional verified negatives (attacked, no defect found):

- No `shell=True`, `os.system`, `os.popen`, `eval`/`exec` in executable code.
- `--base` injection, `--output` traversal, path with spaces/Unicode: handled.
- JSON remains valid at 587 KB / 1,500 findings; no absolute path inside.
- 300-file project: 7.6 s wall, 4/4 checks, 1,500 findings, no leak.

---

## 9. Unresolved risks (documented, not fixed)

| # | Risk | Impact | Mitigation in place |
|---|---|---|---|
| R1 | `eslint` never executed (no binary/config) | JS/TS static analysis may be broken in ways tests cannot see | README marks it **NOT TESTED**; status is `SKIPPED`, never PASS |
| R2 | `osv-scanner --no-resolve` skips transitive dependencies | Under-reports vulnerabilities in deep dependency trees | Stated in every dependency `detail`; README limitation |
| R3 | gitleaks scans the whole project root (no exclude flag in 8.18.4) | Slow on very large `node_modules`; can hit the 180 s timeout | Timeout → `ERROR` (never PASS); findings filtered to in-scope files |
| R4 | Only Windows was executed; POSIX/macOS paths are unit-tested with mocks | A POSIX-only bug could survive | README says Windows/macOS/Linux supported; honest scope note added |
| R5 | Python 3.9–3.12 not executed (only 3.13.12) | `requires-python >= 3.9` is unverified below 3.13 | Code avoids 3.10+ syntax; `from __future__ import annotations` used |
| R6 | No third-party security audit, no fuzzing, no SAST on OpenProof itself | Unknown classes of bugs may remain | This review + 98 tests + self-scan; scope stated in README |
| R7 | No CI pipeline; suite is manual | Regressions can land unnoticed | One-command suite documented in README |
| R8 | Copyright holder line absent from `LICENSE` | Weaker attribution story | Owner decision recorded in `LICENSE-DECISION.md` |
| R9 | Artifacts unsigned, not published | Supply-chain trust | Out of scope by instruction; no upload performed |

---

## 10. Release recommendation

**A — proceed to formal release preparation (still local).**

Rationale:

1. All 13 historical defects and all 15 newly found defects are fixed and
   covered by passing tests; no `FAIL`/`SKIPPED`/`ERROR` is presented as `PASS`.
2. The license is legally coherent: full Apache-2.0 text, PEP 639 metadata,
   no bundled third-party code, no conflicting headers, documented NOTICE
   reasoning.
3. Privacy is enforced by construction (one filter over every string field) and
   verified on real tool output, not only on synthetic strings.
4. Both distribution formats contain exactly what they should, install cleanly
   and start the CLI.

Conditions attached to the rating:

- Do not claim ESLint support until it is executed at least once.
- Do not claim complete dependency coverage: transitive resolution is off.
- Before announcing, decide whether to add a copyright holder line.

**Next actions (require explicit owner approval, not performed):**
create the public repository, push, tag `v0.1.0-rc1`, publish a GitHub
pre-release, publish to PyPI, add CI. None of these were executed.

---

## Appendix A — commands and exit codes used as evidence

| # | Command | Exit | Key output |
|---|---|---:|---|
| 1 | `python -m unittest discover -s tests` | 0 | `Ran 98 tests … OK` |
| 2 | `PYTHONPATH=.deps/tools python -m pytest tests -q` | 0 | `98 passed, 32 subtests passed` |
| 3 | `python -m unittest discover -s tests` (all tools on PATH) | 0 | `Ran 98 tests … OK` in 126.8 s |
| 4 | `python -c "…sha256(LICENSE)…"` | 0 | `cfc7749b…` / 11,358 bytes / 202 lines |
| 5 | `build_meta.build_sdist/build_wheel` | 0 | `openproof-0.1.0rc1.tar.gz`, `…whl` |
| 6 | archive listing script | 0 | sdist 35 / wheel 19 files, 0 forbidden |
| 7 | `pip install --target … --no-deps --no-index dist/*.whl` | 0 | `Successfully installed openproof-0.1.0rc1` |
| 8 | `python -m openproof.cli --version` | 0 | `openproof 0.1.0rc1` |
| 9 | `python run.py scan fixtures/sample-project` | 0 | secrets FAIL (2), static WARNING, deps PASS, tests FAIL (1) |
| 10 | `python run.py scan .` (self-scan, all tools) | 0 | 41 files, 4/4 coverage, 16 secrets all in tests/fixtures, deps PASS |
| 11 | `python run.py scan .tmp-integration/release/pyproj` | 0 | ruff 3, bandit 4, pip-audit 6 CVEs, pytest 1 failure |
| 12 | `python run.py scan .tmp-integration/release/goproj` | 0 | go vet 1, osv 73, go test FAIL |
| 13 | `python run.py scan .tmp-integration/release/nodeproj` | 0 | npm audit 1 vuln, npm test PASS |
| 14 | `python run.py scan .tmp-integration/release/hookproj` | 0 | `pretest` rejected, marker file absent |
| 15 | `python run.py scan .tmp-integration/release/bigproj` | 0 | 300 files, 1,500 findings, 7.6 s |
| 16 | `python run.py scan fixtures/sample-project --base HEAD~1` | 0 | 2 changed files from the diff |

## Appendix B — report artifacts produced during the review

All under `.tmp-integration/release/` (git-ignored, kept as evidence):
`pyproj-out2`, `goproj-out`, `nodeproj-out`, `hookproj-out2`, `fixture-out2`,
`bigproj-out2`, `self-scan-final2`, `wheel-final2-out`, plus the final
`dist/` archives. Nothing outside `<project-root>\` was written
except temporary directories under the OS temp folder created by the test suite.
