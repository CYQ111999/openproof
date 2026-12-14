# OpenProof — Phase 2 Evidence Report (Core Credibility)

Scope: D-1 independent review, D-4 privacy, D-5 independent verification, D-drive build environment, wheel/sdist rebuild, clean-install verification, local CI, full tests, dogfooding. All work local; no repo/push/release/PyPI/publication. Version remains `0.1.0rc1`.

Evidence labels: **[A]** measured on this machine / official source read directly; **[B]** credible public documentation; **[C]** inference. Non-verified items are marked unknown.

---

## 1. D-1 independent review result

Fourteen independent tests were written in `tests/test_scan_scope_independent.py` from the seven review questions (not reused from the original D-1 test setup). Result: **14/14 OK**[A].

| Review question | Finding | Evidence |
|---|---|---|
| 1. `.gitignore` wrongly excludes source | No. Glob/negation/nested lines are ignored by design; only plain directory names are honoured, and credential files are never excluded by them. | 3 tests pass |
| 2. Nested trees missed | No. Depth-4 trees discovered; paths are POSIX-normalized on Windows. | 1 test pass |
| 3. Same-name dirs at different depths | Exclusion is by directory name at every depth; siblings unaffected. | 1 test pass |
| 4. Cap drops source | **Real defect found and fixed.** With 20 `aaa_src/*.py` and a cap of 4, `tests/test_critical.py` was crowded out — the original D-1 symptom for test code. | red → fixed → green |
| 5. Truncation reaches report | Yes: `scope_summary.truncated`, limits/counts, and an `INCOMPLETE` summary are present. | 2 tests pass |
| 6. Git-diff mode affected | No: changed files stay the primary scope, no `scope_summary` injected. | 2 tests pass |
| 7. New fallback loophole | **Real defect found and fixed.** `*.egg-info` sat in a name-based denylist and could never match a real directory; `.py` files inside `pkg.egg-info/` entered scope. | red → fixed → green |
| Empty tree / self-generated reports / unreadable file | SKIPPED, not PASS; reports never re-enter; no crash on `OSError`. | 3 tests pass |

**Fixes in `openproof/scanner.py`**[A]: introduced `_TEST_PRIORITY` so credential → test → source → other → docs ordering protects tests under a cap; replaced the dead `*.egg-info` literal with a `d.endswith(".egg-info")` directory guard. Detection rules were not relaxed; no ignore list was broadened.

D-1 overall: **resolved, with two residual boundary defects found by independent review and fixed**. Main-scope result unchanged: all real source in scope, no silent truncation.

## 2. D-4 machine-local path privacy

Current file, not historical line numbers, was used**[A]**:

- `tests/test_phase3_safety.py`: 6 machine-local absolute paths (tool paths, fixture paths, two redaction assertions) — all removed.
- Tool lookup now derives from `Path(__file__).resolve().parents[1]/.tools/{gitleaks.exe,gitleaks}`; fixture is generated in a private `TemporaryDirectory`.
- Result: the gitleaks integration test now **really executes and passes** (previously it skipped because the machine-local fixture was absent). Skipped count dropped 3 → 2. Assertion strength kept: FAIL status, ≥2 findings, AWS/GitHub categories, line numbers, no raw secret, no local path in report.
- OSV integration test keeps its honest SKIP when its environment-provided fixture is absent; no machine path embedded.
- `docs/PUBLIC-RELEASE-PREPARATION-REPORT.md`: one machine-local project path replaced with `<project-root>`.
- Public-file scan of all remaining path-like strings found only **synthetic or documented placeholders** (`C:\secret/app.py`, `C:\Users\<name>`, `C:/secret/app.py`, etc.) with genuine test intent — retained, not deleted. Gitignored artifacts (`audit-real-scan/`, `reports/`, `build/`) are not public files and were not modified.
- Final privacy scan over the 151 staged-equivalent public files: **0 machine-local path hits**[A].

## 3. D-5 final verification

Twelve independent tests in `tests/test_gitleaks_boundary.py`**[A]**. Existing guards confirmed: `rc ∈ {0,1}`, report file existence, valid JSON, empty-report + `ERR` guard, empty-scope SKIPPED, timeout ERROR, tool-launch failure ERROR, normal PASS/FAIL with redacted evidence.

Two **real defects** were found and fixed, both in `openproof/secrets_scanner.py`:
1. A non-list JSON report (e.g. `{"unexpected":"object"}`) was silently treated as zero findings → **PASS** with no verdict. Now ERROR ("report had unexpected structure").
2. A non-object row (`"string"`, `42`) raised `AttributeError` and crashed the scan. Now ERROR ("report contained malformed entries").

Status mapping after fix**[A]**: normal no-finding → PASS; finding → FAIL; empty readable scope → SKIPPED; nonzero exit / missing report / empty file / invalid JSON / wrong structure / malformed rows / timeout / tool launch failure / internal `ERR` with empty report → ERROR. No error path yields PASS.

D-5 wording: the original downgrade (five guards make the *rc=1 + empty report* scenario a residual theoretical risk, not a confirmed deterministic bug) **still stands for that original scenario**. Separately, two *newly constructed* malformed-report defects were confirmed and fixed this phase; they are not evidence that the original scenario was deterministic.

## 4. D-drive build environment

- venv: `<project-root>/.deps/build-env/` (gitignored). Python 3.13.14.
- `PIP_CACHE_DIR`, `TMPDIR`, `TEMP`, `TMP` all set to `<project-root>/.deps/pip-cache` and `<project-root>/.deps/build-tmp`**[A]**.
- Installed into that venv only: `build 1.6.1`, `setuptools 84.2.1`, `wheel 0.48.0`, `pip 26.3.1`, plus `PyYAML 6.0.4` for local YAML validation. Nothing installed to C drive; no runtime dependency added; license unchanged.
- Build backend from `pyproject.toml`: `setuptools.build_meta`, requires `setuptools>=77` and `wheel`. No build-config change was needed; `MANIFEST.in` gained one exclusion (see §11).
- `_research/` local copies were empty at this phase **[A]**; research used PyPA official packaging guide, GitHub Actions official docs and GitHub REST API for action commit SHAs **[A/B]**.

## 5. wheel and sdist rebuild — hashes

All rebuilds used the D-drive venv with all temp/cache paths on D drive.

| Artifact | Original baseline | After D-1 only | After D-1 + D-5 (previous final) | Final (this report excluded from sdist) |
|---|---|---|---|---|
| `openproof-0.1.0rc1-py3-none-any.whl` | `e9762efa536525e29d8da702090fc1bb53878c3b023bd8d9fc034e44206f9f87` | `ff5e4f94e38db1108f29d3b5cf650977b19af59def41b2c19c40bd771a9d9215` | `9f8edfb82675163e20a02c701f2e9c9f7812ad7157a18d306035140b84f7e1d9` | **see final verification block below** |
| `openproof-0.1.0rc1.tar.gz` | `46ecf8db4b647780b437db12d37093bc2e75589906f70457aebef357f0c33638` | `854d57b9062935b05ac896895c8426ffef4a8f68738c73ac8f1563766b87681c` | `9950eb6418fea685cf2e01968e812cdbdd61dbb6d024f8c0ae01877c11a7a7d9` | **see final verification block below** |

Old and intermediate artifacts are retained in gitignored `final-verification/dist-backup/{old,d1-only}/`. Final hashes are filled in after the last rebuild because this report is excluded from the sdist to avoid self-referential hash staleness.

## 6. Clean-environment installation verification

- Fresh venv `<project-root>/.deps/install-test/`; `pip install --no-index --find-links dist openproof` succeeded offline**[A]**.
- Verified **from outside the project directory** (otherwise cwd shadows the installed package): `openproof.__file__` resolves to `<venv>/Lib/site-packages/openproof`; version `0.1.0rc1`.
- `hasattr(scanner, "discover_source_files_detailed")`, `DiscoveryResult`, `_TEST_PRIORITY` all True in the *installed* package**[A]** — D-1 and its review fixes are shipped.
- `openproof.exe --version` → `openproof 0.1.0rc1`; `python -m openproof.cli scan <temp project>` → Gate ALLOW, exit 0**[A]**.
- Wheel contains 16 package modules + dist-info only; **no tests, fixtures, reports or local artifacts**. sdist: 103 entries, 0 hits for `tests/`, `fixtures/`, `final-verification/`, `.tools/`, `reports/`, `openproof-report`**[A]**.
- Build side effects (`build/`, `openproof.egg-info/`) are inside the project and already gitignored; `dist/` contains only the two expected archives; no `.git` was created.

## 7. CI workflow design and local validation

Local file: `.github/workflows/ci.yml`. **No repository, push, tag or release was created**[A].

- Triggers: `push` and `pull_request` on `main`; deliberately **no** `pull_request_target` (official docs warn about running untrusted code in a privileged context) **[B]**.
- Permissions: top-level `permissions: contents: read`; no secrets referenced; no paid service.
- Matrix: `ubuntu-latest` × Python 3.9 (declared minimum), `ubuntu-latest` × 3.13 (current), `windows-latest` × 3.13 (cross-platform). `fail-fast: false`.
- Actions pinned to full commit SHAs obtained from the official repos' API: `actions/checkout@11d5960a326750d5838078e36cf38b85af677262` (v4), `actions/setup-python@a26af69be951a213d495a4c3e4e4022e16d87065` (v5)**[A/B]**.
- Tests: `python -m unittest discover -s tests -v` — standard library only, no dev dependencies, full verbose trace for traceability. Includes security suites (phase3_safety, gitleaks_boundary, scan_scope, scan_scope_independent, baseline_security, exit_codes).
- Dogfooding step: `python -m openproof.cli scan openproof` — package-scoped so synthetic secrets in tests/docs do not produce a false red gate. No baseline change, no relaxed rule.
- Build job: `python -m build`, wheel content assertion, clean-venv offline install and CLI smoke test.
- Local validation**[A]**: YAML parsed successfully (`jobs: tests, build`; 3 matrix entries; `contents: read`; all four `uses` SHA-pinned); `scan openproof` exit 0 locally; build/install/CLI steps were executed locally per §5–6. GitHub-side execution was **not** performed (out of scope).

## 8. Full test suite

| Stage | Result |
|---|---|
| Baseline before phase | 281 OK (3 skipped) |
| After D-1 review fixes | 295 OK (3 skipped) |
| After D-4 | 295 OK (**2** skipped — gitleaks integration now really runs) |
| After D-5 fixes / final | **307 OK (2 skipped), exit 0** |

Environment: Python 3.13.14, Windows, Git Bash; logs in gitignored `final-verification/` (`final-full-tests.log`, `d4-full-tests.log`, `d5-full-tests.log`). Targeted: D-1 independent 14/14, original D-1 16/16, gitleaks boundary 12/12, phase3 safety suite green.

## 9. OpenProof self-scan (dogfooding)

`python run.py scan . --format json --output <gitignored dir>`**[A]**:

- Exit **1 / Gate BLOCK**, risk **CRITICAL**; schema `1.0`.
- Scope: `selected=140`, `total_candidates=140`, `limit=300`, `truncated=false`, `excluded_dir_count=32`.
- Breakdown: `docs 91`, `tests 19`, `openproof 16`, `fixtures 6`, root config/docs 8. Both new test files present in scope.
- `secrets: FAIL` with 10 findings (synthetic AWS/GitHub keys and private-key samples in tests and audit docs, including the original D-1 test fixture). `static/dependencies/tests: SKIPPED` with honest reasons (tools unavailable); coverage 25% reported.
- No baseline was expanded and no rule relaxed to make this PASS. Exit 1 here is expected evidence that source and fixtures are genuinely scanned and detection works.

## 10. Privacy scan

- All 151 candidate public files enumerated via a temporary GIT_DIR dry-run (gitignored, removed afterwards); **0 hits** for machine-local drive paths, machine-local home paths, phone or password patterns**[A]**.
- Synthetic credentials in tests/fixtures are intentional detection targets; they are excluded from distributions via `MANIFEST.in` and never used to weaken the scanner.
- No `.git` directory exists in the project.

## 11. File modification list

Modified:
- `openproof/scanner.py` — test-priority tier, egg-info suffix guard (D-1 review).
- `openproof/secrets_scanner.py` — malformed-report structure guards (D-5).
- `tests/test_phase3_safety.py` — portable tool/fixture location, dynamic temp fixture, local-path-free redaction assertions (D-4).
- `MANIFEST.in` — exclude this evidence report from sdist (self-referential hash avoidance; same pattern as existing release documents).

Added:
- `tests/test_scan_scope_independent.py` — 14 independent D-1 review tests.
- `tests/test_gitleaks_boundary.py` — 12 D-5 abnormal-result tests.
- `.github/workflows/ci.yml` — local-only CI definition.
- `docs/research/PHASE2-CORE-CREDIBILITY-EVIDENCE-REPORT.md` — this report.
- Rebuilt `dist/openproof-0.1.0rc1-py3-none-any.whl` and `dist/openproof-0.1.0rc1.tar.gz`.

Gitignored local artifacts only: `.deps/build-env`, `.deps/install-test`, `.deps/pip-cache`, `.deps/build-tmp`, `build/`, `openproof.egg-info/`, `final-verification/*`, `openproof-report.{md,json}`. Public file count: 148 → **151** (CI + two test modules; this report excluded from archives but present in source tree).

## 12. Remaining issues and next-stage suggestion

- D-1 original scope defect: **resolved**; the independent review requested by the user was **completed in this phase** (task #12, 14 independent tests, two extra boundary defects found and fixed, full suite 295 OK at that point). The earlier statement "waiting for independent review" described the pre-review state only; it no longer reflects status. Wider third-party review beyond this project remains welcome but is not a pending deliverable.
- D-4: **resolved** for real machine paths in public files; synthetic/placeholder paths intentionally retained.
- D-5: original downgrade **retained**; two new malformed-report defects fixed.
- CI: file created and locally validated; **not executed on GitHub** (requires user-authorized repo creation — not done).
- Self-scan still exits 1 because of intentional synthetic secrets and unavailable optional analyzers; this is honest coverage reporting, not a scanner regression.
- Historic reports quote the original dist hashes; they are records of prior builds and were not rewritten. This report's final hashes are the authoritative current values.
- Next stage suggestion: (1) independent third-party review of D-1 and the two new guards; (2) if authorized, create the official repo and let CI run on Linux/Windows/3.9/3.13; (3) add D-drive-hosted optional analyzers (`ruff`, `bandit`, `pip-audit`) as *optional dev tools* to raise self-scan coverage above 25% — without adding runtime dependencies; (4) only then discuss any platform/MCP work.

## Final verification block (filled after last rebuild)

- Wheel SHA-256: `4824dd2ed5d894fc1700bfba795acf0d47d1f9688ffb4a5eeb0ffa1800ebdb1a`
- sdist SHA-256: `eed63fa4198e01eddd3da0a987f574cd84c03ccbce4cb4c82445789752ae6e60`
- Verification: rebuild exit 0; sdist 103 entries, this report **absent**; wheel 22 entries, 16 package modules + dist-info, no test/fixture payload; `build` / `openproof.egg-info` gitignored; no `.git`. Dist hashes changed from the prior baseline because `scanner.py` (D-1 + review fixes), `secrets_scanner.py` (D-5) and `MANIFEST.in` were edited this phase. Rebuild used only the D-drive venv.
