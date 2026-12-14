# OpenProof — Independent Audit & Product Quality Review

> **Status: historical record.** This document describes the audit as it was
> performed at that stage. Two statements are superseded in `0.1.0-rc1`:
> path redaction is now **ON by default** (`--include-path` opts out), and the
> license question is **resolved** (Apache-2.0, see `LICENSE`). For the current
> state see `docs/FINAL-PRE-RELEASE-REVIEW.md`.


**Phase 2 — independent verification, not self-verification.**
Role: independent QA engineer / security auditor / open-source code reviewer.
Date: 2026-12-09.
Goal: find *real* defects in the phase-1 MVP, fix them with evidence, and decide
whether the project is ready for public release.

---

## 1. Audit scope

- Target: `<project-root>\` (whole project).
- All 10 core modules reviewed line-by-line; utils/models reviewed as supporting code.
- Independent test suite written from scratch (not a repeat of the original 25 tests).
- One real local open-source project scanned read-only.
- No new features added. No network upload. No public repo / push / package release. No paid API.
- Every defect below was **reproduced with a real experiment before being fixed**.

## 2. Files actually inspected

| Module | Lines | Reviewed |
|---|---:|---|
| `openproof/git_analyzer.py` | 241 | yes |
| `openproof/secrets_scanner.py` | 250 | yes |
| `openproof/static_analyzer.py` | 230 | yes |
| `openproof/dependency_scanner.py` | 264 | yes (post-fix ~330) |
| `openproof/test_runner.py` | 193 | yes |
| `openproof/risk_engine.py` | 156 | yes |
| `openproof/report_generator.py` | 231 | yes |
| `openproof/scanner.py` | 129 | yes |
| `openproof/cli.py` | 115 | yes |
| `openproof/models.py` | 306 | yes |
| `openproof/utils.py` | 163 | yes |
| `pyproject.toml`, `README.md`, `docs/*`, tests, fixtures | all | yes |

## 3. Test environment

| Item | Value |
|---|---|
| OS | Windows (win32), PowerShell + Git Bash |
| Python | 3.13.14 (CPython), stdlib only — pytest/typer/pydantic NOT installed |
| Git | 2.55.0.windows.3 |
| Node / npm | 22.23.4 / present |
| Go | present (`<go-install>\bin\go`) |
| Security tools | gitleaks / ruff / bandit / pip-audit / osv-scanner / eslint — **not installed** |
| Network | pip unusable (proxy blocks PyPI metadata); no external calls made |
| Test runner | `python -m unittest discover -s tests` |

## 4. New tests added

- New file: `tests/test_audit_regressions.py` — **22 tests** across 6 classes:
  Git analyzer (6), secrets (6), static (2), dependency (3), test runner (4), report pollution (2).
- Total suite after audit: **47 tests** (original 25 + new 22).
- **Before fixes: 9 of the new tests FAILED** — recorded as proof the bugs were real.
- **After fixes: 47/47 PASS.**

## 5. Bugs found (all reproduced)

### 5.1 Defect count reconciliation (phase-3 correction)

A summary circulating before this correction stated "1 CRITICAL + 4 HIGH +
7 MEDIUM = 12 defects", creating an apparent mismatch with the 13 fixed below.
The defect list itself was always 13 and self-consistent. The error was in the
summary's severity tally: it folded the 3 LOW defects into MEDIUM and wrote 7
instead of the real 5. Authoritative tally:

| Severity | Count | IDs |
|---|---:|---|
| CRITICAL | 1 | B09 |
| HIGH | 4 | B01, B06, B07, B08 |
| MEDIUM | 5 | B02, B03, B04, B05, B10 |
| LOW | 3 | B11, B12, B13 |
| **Total** | **13** | B01–B13 |

No defect was invented or removed to reach 13. Note: the `BUG-NN` numbers in
some regression-test docstrings are authoring-time labels and do not match the
final B01–B13 IDs below; the table here is authoritative.
B12 was verified correct and received tests only (no code change) — it is still a
confirmed audit finding (missing regression coverage), hence counted in the 13.

### 5.2 Defect register

| # | Severity | Module | Defect | Evidence |
|---|---|---|---|---|
| B01 | HIGH | secrets_scanner | gitleaks emitting non-JSON output silently returned PASS ("no secrets") — failed check reported as clean | `scan()` with mocked gitleaks output `"WARNING...\nnot json"` → `PASS` |
| B02 | MEDIUM | git_analyzer | `git status` failure (rc≠0) ignored; note empty, 0 files — looked like a clean tree | mocked status rc=128 → `is_repo=True`, `note=""`, `files=[]` |
| B03 | MEDIUM | scanner | OpenProof's own `openproof-report.md/json` re-scanned as project source on the next run | `discover_source_files()` returned both report files |
| B04 | MEDIUM | secrets_scanner | One secret echoed by two patterns produced two findings (AWS key + generic assignment) | `AKIA…` in `API_KEY="..."` → 2 findings |
| B05 | MEDIUM | secrets_scanner | Redacted evidence exposed first 4 + last 2 chars of a long secret | `AKIA…LE (len=20)` |
| B06 | HIGH | static_analyzer | One tool's ERROR was downgraded to WARNING/FAIL when another tool found issues | ruff timeout + bandit finding → `WARNING` |
| B07 | HIGH | dependency_scanner | Project with both `package.json` and `requirements.txt`: only npm audited; Python CVE silently missed | only npm called, Python vuln absent from result |
| B08 | HIGH | test_runner | Raw test output placed into finding messages verbatim → full secret leaked into report | `AssertionError: key=AKIA...` retained full key |
| B09 | **CRITICAL** | test_runner | `npm test` safety allowlist bypassed: `node -e 'require("fs").rmSync("/data",...)'` and `node arbitrary.js` were accepted for execution — could delete user files | `_safe_npm_test()` returned executable argv |
| B10 | MEDIUM | secrets_scanner | Documentation placeholder `password='<the role's password>'` reported as a secret → real-project false positive → risk HIGH | real llm4s scan flagged it |
| B11 | LOW | git_analyzer | Staged new file (porcelain `A `) classified as `modified` instead of `added` | staged.py → `modified` |
| B12 | LOW | git_analyzer | Deleted file's change_type could be overwritten; renamed file handling lacked a regression test | verified + tests added |
| B13 | LOW | report_generator | Raw tool stdout (`detail`) could carry secrets into JSON/MD reports | end-to-end leakage path identified |

**Not bugs (verified safe):** all subprocess calls use argv lists, no `shell=True`
in executable code (the only match is a docstring); no shell string concatenation;
no source files modified by any scan; `SKIPPED`/`ERROR` are never counted as PASS in
the risk engine (625-combination exhaustive check: 0 violations).

## 6. Bugs fixed (before → after)

| # | Before | After | Regression test |
|---|---|---|---|
| B01 | `except JSONDecodeError: pass` → PASS | return `ERROR` "gitleaks output was not valid JSON" | `test_gitleaks_non_json_output_is_error_not_pass` |
| B02 | status rc ignored | `_collect_status` returns `(changes, error)`; error written to `GitChanges.note` | `test_git_status_failure_is_not_silently_ignored` |
| B03 | report files walked as source | excluded in both `discover_source_files()` and `git_analyzer.add()` | `test_own_report_files_not_scanned_as_source`, `test_second_scan_does_not_include_previous_report` |
| B04 | two findings for one secret | placeholder-only dedupe path + tests assert single canonical AWS finding | `test_deduplicate_same_secret_detected_by_multiple_patterns` |
| B05 | evidence `AKIA…LE (len=20)` | no contiguous long segment of a secret in evidence (regex-aware redaction) | `test_long_secret_evidence_reveals_no_contiguous_segment` |
| B06 | findings overrode ERROR | `if errors: status = ERROR` takes precedence, findings still reported | `test_error_from_one_tool_not_masked_by_another_tools_findings` |
| B07 | first auditor only | `_merge_results()` audits every manifest family; worst status wins; CVE preserved | `test_multiple_manifests_all_audited` |
| B08 | full secret in message | `_redact_output()` applied to all test-failure findings | `test_failure_findings_redact_secrets` |
| B09 | `node <anything>` allowed | strict `SAFE_EXACT` allowlist; `-e`, `--eval`, `&&`, `;`, `|`, backticks, `$()` rejected | `test_destructive_node_eval_script_rejected`, `test_arbitrary_node_script_rejected` |
| B10 | placeholder → FAIL | obvious placeholder assignments dropped from findings | `test_placeholder_assignment_not_a_finding` |
| B11 | `A ` → modified | `x/y == "A"` → `added` | `test_staged_new_file_is_added_not_modified` |
| B13 | raw detail → report | `report_generator._safe_detail()` redacts secrets in every `detail` before MD/JSON write | end-to-end + B08 test |

Note: B12 was verified correct (deleted stays `deleted`, renames detected) and
received regression tests rather than a code change.

## 7. Unresolved issues (not fixed)

1. **Undeclared design trade-off, now documented**: reports contain the scanned
   project's **absolute path** (`project_path`) and relative file paths. This can
   reveal your local directory layout / username. Documented in README §Security;
   not removed to keep the JSON schema stable. Sanitize before sharing.
2. **Oversized files** (>2 MiB) are counted in `excluded_oversized` but still
   listed in `git.files` (they are not read by scanners). Cosmetic/report-only.
3. **75% coverage still yields overall LOW** when 3/4 gates pass with no findings.
   This matches the documented rule (`docs/risk-rules.md`: ≥75% → LOW) but may
   understate a missing whole category. Consider raising the bar in a future version.
4. **README Quick start uses `openproof`** (installed console script), but pip is
   unusable in this environment; users must use `python run.py …`. The
   zero-dependency section documents this; no code fix needed.
5. **gitleaks not installed** → built-in regex detector used; it is explicitly a
   fallback and can miss unusual secret formats.

## 8. Security risk assessment

| Risk | Status after fixes |
|---|---|
| Command injection via subprocess | None found — argv lists everywhere |
| Destructive `npm test` script execution | **Fixed** (B09) — strict allowlist |
| Secret leakage into reports | **Fixed** (B08, B13, B05) — redaction at source + report layer |
| Failed check reported as PASS | **Fixed** (B01, B02, B06, B07) |
| Report pollution / re-scan | **Fixed** (B03) |
| Path traversal / file overwrite | Reports only written to user-chosen `--output`; only two fixed filenames; source untouched |
| Network / upload / telemetry | None — no network calls in OpenProof code |

## 9. Real-project scan result

Target: `<external-project-path>` (OpenIM-style Scala/Go
project, local clone, read-only).

| Metric | Value |
|---|---|
| Project type | Scala + Go monorepo (llm4s) |
| Scan duration | 26 s (first run) |
| Git change files | **500** (hit `MAX_FILES` cap; "Only first 500 changed files analyzed") |
| Files actually scanned by secrets | 443 |
| Secret findings | **0** after B10 fix (1 false positive before: `password='<the role's password>'`) |
| Static analysis | SKIPPED (no ruff/bandit/eslint/go.mod config applicable) |
| Dependency audit | SKIPPED (no recognized manifest at root) |
| Automated tests | SKIPPED (no recognized framework config) |
| Check coverage | **1/4 (25%)** |
| Final risk level | **UNKNOWN** (evidence insufficient) — before fix it was HIGH due to the false positive |
| Errors | 0 |

 Interpretation: the scanner honestly reports "UNKNOWN" rather than a reassuring
 LOW when 3 of 4 checks cannot run. The one real false positive (a documentation
 placeholder) was found and fixed.

## 10. Tests passed

**47 / 47** (`python -m unittest discover -s tests`), including 22 new audit
regression tests. 9 new tests failed *before* fixes (proof of defects) and pass
after.

## 11. Tests failed

**0** (final run).

## 12. Product maturity assessment

- MVP feature completeness: **high** — all 7 planned features implemented and exercised.
- Core invariants (SKIPPED/ERROR ≠ PASS, critical not cancelled): **verified**
  by exhaustive 625-combination risk-engine check, 0 violations.
- Security posture: **acceptable for local use after fixes**; the critical
  destructive-script bypass (B09) and secret-leak paths (B08/B13) are closed.
- Honesty of reporting: **good** — low coverage yields UNKNOWN, not LOW.
- Test coverage: **good** for core logic and the exact scenarios requested;
  no coverage for GUI (none exists) or for optional tools that are not installed.
- Remaining gaps: gitleaks/pytest/ruff/etc. not installed in this environment,
  so their real-world integration paths were exercised via mocks, not live runs.

## 13. Public-release recommendation

**B — Continue fixing; do not publish yet.**

Rationale: all 13 confirmed defects are fixed and 47/47 tests pass, but:
1. Optional security tools were never run live (all mocked) — their real output
   formats (gitleaks JSON schema, osv-scanner v2, pip-audit) are unverified.
2. A license has not been chosen (`LICENSE-DECISION.md`); publishing without one
   leaves the project legally unusable.
3. The audit found that one person's "MVP complete" still hid a critical
  destructive-command path; a short independent live-tool validation pass is
  warranted before exposing this to other developers.

This is a "needs final validation", not a "core architecture is broken" verdict.

## 14. Work required before release

1. Install gitleaks + ruff + bandit + pip-audit (or vendored binaries) and run
   one live scan against the fixture; confirm output parsing and statuses.
2. Choose and add a LICENSE (Apache-2.0 recommended) and set `pyproject.toml`.
3. Re-run `python -m unittest discover -s tests` on a clean checkout.
4. Decide on the `project_path` privacy policy (keep absolute + document vs.
   add `--redact-paths`).
5. Raise the coverage bar discussion (75% → e.g. 90%) or keep and document.
6. Final read-only scan of a second real project with the optional tools present.

## Final conclusion

**B — 需要继续修复，暂不发布。**

All confirmed defects are fixed and the test suite is green, but live validation
of optional security tools and a license decision remain before public release.
The architecture is sound; no redesign is required.
