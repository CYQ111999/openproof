# OpenProof — Release Candidate Validation (Phase 3)

> **Status: historical record.** This document describes the audit as it was
> performed at that stage. Two statements are superseded in `0.1.0-rc1`:
> path redaction is now **ON by default** (`--include-path` opts out), and the
> license question is **resolved** (Apache-2.0, see `LICENSE`). For the current
> state see `docs/FINAL-PRE-RELEASE-REVIEW.md`.


Role: release engineer / security test engineer / independent verifier.
Date: 2026-12-10. Target: `<project-root>\`.
Candidate: **0.1.0-rc1** (local only — no repo / push / package / release).

No features were added. This phase validates existing ones with real tools,
real projects, and destructive-command sentinels.

---

## 1. Phase-2 defect count reconciliation

The phase-2 register lists **B01–B13 = 13 defects**. A circulating summary said
"1 CRITICAL + 4 HIGH + 7 MEDIUM = 12" — that was a **tally error in the summary**,
not the report. Correct distribution (now recorded in `INDEPENDENT-AUDIT.md §5.1`):

| Severity | Count | IDs |
|---|---:|---|
| CRITICAL | 1 | B09 |
| HIGH | 4 | B01, B06, B07, B08 |
| MEDIUM | 5 | B02, B03, B04, B05, B10 |
| LOW | 3 | B11, B12, B13 |
| Total | **13** | B01–B13 |

- All 13 have a "before" reproduction and an "after" regression test.
- The 22 phase-2 regression tests were re-run this phase: all pass.
- 47/47 phase-1+2 suite reproduced exactly on the current code before phase-3 edits.
- Test docstring `BUG-NN` labels differ from final B-IDs in 3 cases; §5.1 now
  states the report table is authoritative. No defect was invented or removed.

## 2. Destructive command safety (highest priority)

Created throwaway sentinel files in dedicated `TemporaryDirectory` folders.
Every malicious script targeted **only** its own sentinel. 18 attack forms tested
(`node -e`, `node test.js`, `rm`, `del`, `npm test`, `npm run custom`, chaining
`&& ; |`, backticks, `$()`, `--eval`, python `-c`, special-character paths, etc.).
18/18 rejected; sentinel survived in 18/18; all reported SKIPPED/ERROR, never PASS.
Rejection reason recorded in `check.detail` including the refused script.

**New real vulnerability found and fixed (P3-B01, CRITICAL):**
`npm test` executes `pretest`/`posttest` automatically. A project with safe
`"test": "node --test"` and a destructive `pretest` was reported **PASS** while
npm actually ran the hook (verified with a marker file: `pretest` wrote it).
Fix: refuse any `pre|post*` script key and `.npmrc` `script-shell`/`node-options`.
Regression: `test_pretest_hook_cannot_delete_sentinel`, `test_posttest_hook...`,
`test_npmrc_script_shell_cannot_delete_sentinel` — all pass after fix.

Over-strict test assumptions corrected (not product bugs): case/whitespace
normalization (`NODE --TEST`, trailing space) is safe because npm/cmd normalizes
it; `test:malicious` is not a lifecycle hook and never runs under `npm test`.

## 3. External tool installation (real, no paid services)

Installed to `<project-root>\.tools` / `.deps`, never system-global:

| Tool | Method | Result |
|---|---|---|
| gitleaks v8.18.4 | `go install github.com/zricethezav/gitleaks/v8@v8.18.4` (goproxy.cn) | ✅ `gitleaks.exe` |
| osv-scanner v2.1.0 | `go install github.com/google/osv-scanner/v2/cmd/osv-scanner@v2.1.0` | ✅ `osv-scanner.exe` |
| ruff | pip (PyPI + TUNA mirror), 4 attempts | ❌ network ~40 kB/s → timeouts; mirror had no metadata |
| bandit | pip, same attempts | ❌ not installed |
| pip-audit | pip, same attempts | ❌ not installed |

No untrusted binaries; all official module paths; installs confined to D drive;
no infinite retries (bounded timeouts). ruff/bandit/pip-audit paths remain
**untested live** and are reported as SKIPPED, not PASS.

## 4. Real tool execution results

### gitleaks (live)
Fake-secret fixture (`AKIA…`, `ghp_…`, password assignment):
- Real rc=1 with **empty stdout** — JSON is written only via `--report-path`.
  Original implementation read stdout → rc=1 + empty → **false PASS**.
  Fixed: private temp report file + parse + `--redact`; rc 0/1 both handled.
- gitleaks reports absolute `File` paths with absolute `--source`; original
  relative-path filter dropped every finding. Fixed: normalize to repo-relative.
- Result: status **FAIL**, 2 findings, correct `app.py:1` / `app.py:2`,
  evidence `(redacted by gitleaks)`, no full key, no absolute path in report.
- Non-JSON output still yields ERROR (phase-2 B01 regression re-verified).

### osv-scanner (live)
Fixture `requirements.txt: requests==2.20.0`:
- rc=1 means vulnerabilities found, not tool failure.
- A Windows absolute path is parsed as `<extractor>:<path>` → rc=127;
  fixed by relative lockfile paths with project cwd.
- Bare `package.json` is unsupported by osv; excluded (npm audit owns it).
- stderr chatter broke JSON parsing; JSON consumers now use stdout-only runner.
- Registry resolution (PyPI) fails behind the proxy → `--no-resolve` used;
  limitation explicitly recorded in report detail.
- Result: **8 findings** (PYSEC/GHSA IDs) with `requirements.txt` relative path,
  no absolute path leaked.
- `MAX_OUTPUT_CHARS` raised 200k→2M: a real go.mod report was 474 KB and was
  truncated into false "output not parseable"; now 67 stdlib advisories parsed.

## 5. Cross-language compatibility (read-only scans)

Reports written only to `.tmp-integration/real-scans/`, never to scanned projects.

| Project | Type | Files scanned | Git | Secrets | Static | Deps | Tests | Coverage | Risk | Time |
|---|---|---:|---|---|---|---|---|---:|---|---:|
| openproof itself | Python (stdlib) | 35 | not a repo | FAIL (15, all fixtures/test strings) | SKIPPED (no ruff/bandit/pytest) | ERROR (no pip-audit; osv network) | SKIPPED | 25% | HIGH | 2 s |
| go-proj (fixture) | Go 1.22 | 2 | not a repo | PASS (real gitleaks) | PASS (real go vet) | ERROR→parsed after fix | PASS (go test, 1 test) | 75% | LOW | 42 s |
| repo-OpsiMate | Node/TS | 300 (cap) | repo, clean | PASS (real gitleaks) | SKIPPED (no eslint) | ERROR (npm audit ENOLOCK) | SKIPPED (safety policy) | 25% | UNKNOWN | 94 s |

False positives: the 15 Python "secrets" are intentional fake keys in OpenProof's
own test fixtures, correctly detected but not real leaks. The Node test SKIPPED is
correct: its `npm test` script failed the safety policy (no deletion performed).

## 6. Sensitive-data / privacy checks

- Full secret strings in MD/JSON reports: **absent** (verified on all scans).
- Test failure output redaction: unit-verified (B08 regression).
- External tool raw output: gitleaks `--redact`; osv IDs/paths only; no keys.
- Exception stack traces in reports: **absent**.
- Report generation failure leaving partial files: `--no-report` leaves the
  output dir empty (new test).
- Absolute path: `project_path` still contains it (documented, schema-stable).
  Added **backward-compatible `--no-path`**: replaces the value with
  `<redacted-project-path>` in MD/JSON/stdout, field names and schema_version
  unchanged; verified by test.

## 7. New bugs found this phase

| ID | Severity | Defect | Fix |
|---|---|---|---|
| P3-B01 | CRITICAL | npm `pretest`/`posttest` hooks execute despite safe `test`; project reported PASS while destructive hook ran | reject all `pre|post*` hooks + `.npmrc` overrides |
| P3-B02 | HIGH | gitleaks JSON written to file, not stdout → rc=1+empty output → false PASS | temp report file + rc 0/1 handling |
| P3-B03 | HIGH | absolute gitleaks `File` paths filtered out → zero findings | normalize to repo-relative |
| P3-B04 | HIGH | osv-scanner D: path parsed as extractor → rc=127, no audit | relative lockfile paths |
| P3-B05 | HIGH | stderr chatter merged into osv JSON → "not parseable" | stdout-only runner for JSON tools |
| P3-B06 | MEDIUM | osv-scanner skipped when npm/pip-audit were SKIPPED | run fallback if all specific auditors skipped |
| P3-B07 | MEDIUM | bare package.json fed to osv → rc=127 | exclude unsupported manifests |
| P3-B08 | MEDIUM | 200k output cap truncated real 474k osv JSON → false ERROR | cap raised to 2M |
| P3-B09 | MEDIUM | osv absolute source path leaked into findings | normalize to repo-relative |

All 9 reproduced with real tools or real experiments before fixing.

## 8. Fix record

Files changed this phase: `test_runner.py` (hooks/.npmrc), `secrets_scanner.py`
(gitleaks report file + path normalization), `dependency_scanner.py` (osv
relative paths, no-resolve, merge fallback, JSON stdout runner alias, path
normalization), `utils.py` (stdout-only runner + output cap), `cli.py`
(`--no-path`), `README.md`, `.gitignore`, `pyproject.toml`, `__init__.py`,
`models.py`, `tests/test_phase3_safety.py`, `docs/INDEPENDENT-AUDIT.md` (§5.1).
Original 25 + phase-2 22 tests were never deleted or weakened.

## 9. Tests passed

**63/63** (`python -m unittest discover -s tests`):
original 25 + phase-2 22 + phase-3 16. Includes 11 sentinel safety tests,
2 live gitleaks/osv integration tests (skip if binaries absent), 3 privacy tests,
2 large-output tests, plus whitelist sampling.

## 10. Not tested / limitations

- ruff, bandit, pip-audit: not installed (network) — live output parsing untested.
- eslint: not installed — Node static analysis untested live.
- npm audit: network ENOLOCK — only failure path verified.
- macOS: no access — path handling designed cross-platform but unverified there.
- Full Go stdlib advisory set (67) was parsed but not manually audited for relevance.

## 11. Remaining risks

1. No LICENSE chosen (`LICENSE-DECISION.md` only recommends Apache-2.0) — legal blocker for public release.
2. Built-in regex detector remains a fallback; gitleaks is now validated but
   optional. Users without it get narrower secret coverage (reported honestly).
3. `--no-resolve` in osv misses transitive vulnerabilities when registry access
   is unavailable; documented in report detail.
4. report `project_path` still absolute by default (opt-in `--no-path`).
5. 75% coverage still yields LOW when 3/4 gates pass (documented rule).

## 12. Public-release verdict

**A — 可以准备公开发布。** Core safety, real-tool integration, cross-language
compatibility, and privacy are validated; all phase-2 and phase-3 defects are
fixed with 63/63 tests green.

Required before the *actual* public action (all outside this phase's boundary,
awaiting owner confirmation):
1. Choose and add a LICENSE (Apache-2.0 recommended) and set `pyproject.toml`.
2. Decide whether to keep `--no-path` opt-in vs. default-on.
3. Verify ruff/bandit/pip-audit on a network-enabled machine.
4. Only then create the public repo / push / release — **not done in this phase**.

The remaining items are release-policy decisions and environment-dependent tool
checks, not core defects. Architecture needs no redesign.
