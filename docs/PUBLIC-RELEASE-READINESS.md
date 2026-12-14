# Public Release Readiness — OpenProof 0.1.0rc1

Date: 2026-12-10 · Version: `0.1.0rc1` · License: Apache-2.0
Status: **ready to publish locally, not published** — no repository, tag,
release, PyPI upload or announcement exists. Publication requires explicit
authorization.

> **Superseded in part (2026-12-13): bilingual documentation upgrade.**
> The user guide was restructured into `docs/user-guide/en/` (16 files) and
> `docs/user-guide/zh/` (16 files) plus a bilingual `README.md`, and the top-level
> docs became bilingual. Counts of "16 user-guide files" and the package hashes
> below therefore describe the 2026-12-10 build. Current state, evidence and
> hashes: `docs/FINAL-PUBLIC-RELEASE-REPORT.md`. Core Python source was unchanged.

This document records what was checked for a first public release, the evidence,
what is deliberately unfinished, and the risks that remain.

---

## 1. Verdict

| Question | Answer |
|---|---|
| Can a stranger install it from the wheel and run a scan using only the README? | **Yes** — verified in a clean virtual environment |
| Are the CLI, docs and examples consistent? | **Yes** — 64 documented command lines, 0 unknown flags; 70 relative links, 0 broken |
| Does the package contain the user documentation? | **Yes** — the sdist ships `docs/user-guide/` (16 files: index + 15 pages), `CONTRIBUTING.md`, `SECURITY.md` |
| Does the package leak local paths, credentials or test fixtures? | **No** — 0 hits for local-path markers and 0 for credential-shaped strings in the sdist |
| Is the test suite green? | **Yes** — 265 tests (`unittest` OK / 3 skipped, `pytest` 262 passed / 3 skipped); see §3 below and `docs/FINAL-BASELINE-GITDIFF-AUDIT.md` §7 |
| Is the GitHub Actions workflow proven? | **No** — YAML-parsed only; it has never run on GitHub (BLOCKED) |
| Can a conflicting baseline silently acknowledge a finding? | **No** — conflicting duplicates reject the whole baseline (`conflict`, 0 acknowledged); identical duplicates only warn |
| Is a release archive prepared? | **Yes** — `docs/RELEASE-0.1.0rc1/` holds checklist, test results, package integrity, security boundaries and known limitations (source-repository only) |
| Is the build byte-reproducible? | **No** — archive timestamps make hashes build-specific |
| Is the tool safe to present as a security guarantee? | **No** — README, SECURITY.md and launch copy all say so explicitly |

**Recommendation:** publish as a **pre-release** (`v0.1.0rc1`) after the user
authorizes it, with the A/B/C/D matrix in §7 and the known limitations kept in
the release notes. Do not label it stable, and do not describe static-only or
unverified items as supported.

---

## 2. What this round changed

| Area | Change |
|---|---|
| README | Rewritten as a first-user document: 13 sections, table of contents, real terminal output, built-in-vs-external table, verified-environment matrix, FAQ, exit-code table, privacy section, roadmap/contributing, license |
| `docs/user-guide/` | **New**, 15 pages: index, installation, first scan, git diff, non-git, Python, Node.js, Go, external tools, reports, risk rules, CLI reference, CI/CD, privacy, troubleshooting |
| CI | `docs/user-guide/en/12-ci-cd.md` — complete GitHub Actions workflow handling exit `0`–`5`, `--fail-on`, `--fail-on-incomplete`, artifact upload, and the `5 ≠ vulnerability` distinction |
| Community files | `CONTRIBUTING.md`, `SECURITY.md`, `.github/ISSUE_TEMPLATE/bug_report.md`, `feature_request.md`, `config.yml`, `.github/PULL_REQUEST_TEMPLATE.md` |
| Launch | `docs/launch/` — one-liners, repository description, topics, long-form intro, first-release notes, community post, `demo.sh` + demo walkthrough |
| Code fix | `test_runner.py`: pytest exit `5` (no tests collected) is now `SKIPPED`, and `2/3/4` are `ERROR`, instead of all being `FAIL` (which produced exit `4` on a brand-new Python project). New `tests/test_test_runner_status.py` (6 tests) |
| Packaging | sdist now ships the user guide, `CONTRIBUTING.md`, `SECURITY.md`; excludes `docs/launch/` and every `docs/FINAL-*.md` build record |
| Consistency | Version spelling normalised to `0.1.0rc1`; README quickstart numbering fixed; credential-shaped literals removed from shipped docs (the demo key is assembled at runtime) |

No existing test was deleted, skipped or weakened in this round. The only
earlier assertion changes (from previous rounds) are documented in
`docs/FINAL-EXIT-CODE-REVIEW.md` and `docs/FINAL-REPORT-WRITE-REVIEW.md`.

---

## 3. Test results

```text
$ python -m unittest discover -s tests
Ran 265 tests in 68.131s
OK (skipped=3)

$ python -m pytest tests -q
262 passed, 3 skipped, 78 subtests passed in 76.89s
```

| | Count |
|---|---|
| Tests before the baseline/Git-Diff audit round | 225 |
| Added in that round (`test_baseline_security.py` 18 + `test_gitdiff_e2e.py` 16) | 34 |
| Added in this final check (duplicate-conflict and `--no-baseline` display regressions) | 6 |
| **Total** | **265** |
| Skipped | 3 — platform-conditional (POSIX directory permission, Windows file lock, one historical skip) |
| Deleted or weakened | 0 (one earlier test was *strengthened*: identical duplicates still warn, conflicting duplicates now fail closed) |

---

## 4. New-user simulation

Environment: `<local-temp>/openproof-newuser-sim/`, fresh `venv`, **only
the wheel installed** (`--no-index --no-deps`). Transcript:
`transcript.log` (420 lines, 12 recorded runs: 6×`0`, 2×`1`, 2×`2`, 1×`4`, 1×`5`).

The simulated user followed only the README: install → verify → create a
project → scan → read the report → plant a secret → check the exit code →
trigger and fix an error.

| Step | Command (as documented) | Result |
|---|---|---|
| Install | `pip install openproof-0.1.0rc1-py3-none-any.whl` | installed, no dependencies pulled |
| Verify | `openproof --version` / `openproof scan --help` | `openproof 0.1.0rc1`, exit `0` |
| First scan | `openproof scan . --output reports` | exit **1**, both reports written, CRITICAL finding |
| Read report | `cat reports/openproof-report.md` | 13 sections, redacted evidence `AKIA…UV (len=20)` |
| JSON | `openproof scan . --format json --no-report` | one JSON document on stdout, gate on stderr, exit `1` |
| Fix and re-scan | remove the key | exit **0**, level `UNKNOWN` (25% coverage) |
| Raise coverage | `pip install pytest ruff bandit pip-audit` | static/deps/tests executed, coverage `4/4` |
| Error: bad path | `openproof scan does-not-exist` | exit **2** |
| Error: output is a file | `openproof scan . --output not-a-dir.txt` | exit **2** |
| Error: report locked | `attrib +R` on the Markdown, re-scan | exit **5**, JSON rolled back, no `Report generated` |
| Recover | `attrib -R`, re-scan | exit **0** |
| Privacy | default vs `--include-path` | 0 absolute-path hits by default, 3 with the flag |
| Fallback entry point | `python -m openproof.cli --version` | works |
| Source install | `pip install .` and `pip install -e ".[dev]"` | both succeed; `pytest 9.2.0` available |

### Obstacles found and fixed

1. **A new Python project with a `pyproject.toml` and no tests exited `4`.**
   pytest exits `5` when it collects nothing; that was mapped to `FAIL`, and the
   integrity gate turned it into "cannot confirm safety". Fixed in code
   (`test_runner.py`) with 6 regression tests; documented in the Python guide and
   the troubleshooting table.
2. **A pytest collection error looked like a mystery `ERROR`.** Added a
   troubleshooting row: `pytest could not complete (exit 2)` → usually an import
   path problem, add `conftest.py`. Reproduced for real and fixed in the demo
   project.
3. **"I installed `ruff` but OpenProof says it is missing."** Caused by running
   `openproof` from outside the virtual environment. Added to the README FAQ and
   the external-tools page: OpenProof resolves tools on `PATH`, it does not
   import them.
4. **The documented exit-`5` stderr sample did not match the real wording.**
   Corrected to the actual `PermissionError (errno 13)` form.
5. **README quickstart jumped from step 1 to step 3.** Numbering fixed.
6. **Shipped docs contained a complete fake AWS key literal**, which would make
   the package itself trip downstream secret scanners. The demo key is now
   assembled from two parts in every documented command; the sdist has 0
   credential-shaped strings.
7. **One `docs/FINAL-*.md` build record was still shipped** while the README
   said all of them are excluded. It is now excluded, consistent with the rest.
8. **Version spelled `0.1.0-rc1` in some pages, `0.1.0rc1` in the package.**
   Normalised in all current user-facing docs.

### BLOCKED (not faked)

| Item | Why | What was done instead |
|---|---|---|
| GitHub Actions run | no repository may be created this round | workflow written, YAML-parsed locally, explicitly labelled "static example, not executed on GitHub" |
| ESLint real run | no ESLint binary/config available | labelled "not tested" in README, release notes and user guide |
| Linux / macOS | only Windows 11 available | labelled "not verified" everywhere; POSIX path-redaction gap documented |
| CPython 3.9–3.12 | not installed | `requires-python >=3.9` described as a declaration, only 3.13 executed |

---

## 5. Documentation completeness

README sections required for a first-time reader:

| # | Requirement | Where |
|---|---|---|
| 1 | What it is / what problem it solves | §1 |
| 2 | Design goals (local-first, privacy, no paid API) | §2 |
| 3 | Core features (8) | §3 |
| 4 | Built-in vs. external tools | §4 |
| 5 | Supported environments, honest verification matrix | §5, Known limitations |
| 6 | Installation | §6 |
| 7 | Quick start with real commands | §7 |
| 8 | Result explanation (terminal, risk, JSON, Markdown) | §8 |
| 9 | Exit codes `0`–`5` | §9 |
| 10 | FAQ (install, missing tools, skipped, errors, report write) | §10 |
| 11 | Privacy and security | §11 |
| 12 | Roadmap and contributing | §12 |
| 13 | License | §13 |

User guide: 15 pages covering install, first scan, git/non-git, Python,
Node.js, Go, external tools, reports, risk rules, full CLI reference, CI/CD,
privacy, troubleshooting.

Automated consistency checks run locally:

| Check | Result |
|---|---|
| `openproof` command lines in README + user guide | 64 checked, **0 unknown flags** |
| Relative links in all docs | 70 checked, **0 missing** |
| GitHub Actions YAML | parses (`yaml.safe_load`), 6 steps, 1 job |
| Version string in package / README / CHANGELOG / docs | consistent `0.1.0rc1` |

---

## 6. Package audit

> **Superseded (2026-12-13): documentation-only rebuild.** These figures are
> from the 2026-12-10 build. The bilingual docs upgrade changed only docs and
> the artifacts were rebuilt; current values are in
> `docs/FINAL-PUBLIC-RELEASE-REPORT.md`.

| Artifact | Size | SHA-256 |
|---|---|---|
| `openproof-0.1.0rc1-py3-none-any.whl` | 78,329 B | `f6b878c29c2ea6f54d32f54fb9a92974c1ef9781c0da11bbe26475cb37b7f477` |
| `openproof-0.1.0rc1.tar.gz` | 152,612 B | `09332fa6368b6134a837024e3021fa9913eaaa9e2f8c6c3dbd4f73237630c4bf` |

Builds are **not byte-reproducible** (zip/gzip timestamps); the hashes above
belong to this build only.

| Check | Result |
|---|---|
| Wheel files | 22 — 16 modules (incl. `baseline.py`) + `LICENSE` + dist-info |
| Wheel metadata | `Name: openproof`, `Version: 0.1.0rc1`, `License-Expression: Apache-2.0`, `License-File: LICENSE` |
| Runtime dependencies | none unconditional (`Requires-Dist` entries are all `extra == "dev"`) |
| sdist entries | 56 files — source, LICENSE, README, CHANGELOG, ROADMAP, CONTRIBUTING, SECURITY, 16 user-guide files (index + 15 pages), reference docs |
| Tests / fixtures in sdist | none |
| `docs/launch/` in sdist | none (marketing copy, not documentation) |
| `docs/FINAL-*.md` in sdist | none (build records) |
| Local-path markers in sdist | **0** |
| Credential-shaped strings in sdist | **0** |
| Wheel install (clean venv) | exit `0` |
| sdist install (clean venv, offline `--no-build-isolation` with local setuptools/wheel) | exit `0`, `openproof 0.1.0rc1` |

Where the documentation lives: the **sdist** carries the full user guide and
the community files. The **wheel** intentionally does not install `docs/` —
Python wheels install importable packages, not documentation — but it embeds
the README as the package's long description (`METADATA`), so
`pip show openproof` and any package index display the first-user guide. The
Markdown reference is also in the source repository.

Installed-package verification:

```text
openproof --version          -> openproof 0.1.0rc1
openproof scan .             -> exit 1 with a planted CRITICAL secret
openproof scan does-not-exist-> exit 2
read-only report target      -> exit 5, JSON rolled back, no "Report generated"
clean project                -> exit 0
raw key in report            -> False
absolute path in report      -> False
<redacted-project-path>      -> True
LICENSE in dist-info         -> True
```

---

## 7. Verification status — A / B / C / D

The four buckets are deliberately kept separate. Nothing in **B** or **C** is
described as "verified" in README, release notes or announcements.

### A. Actually executed and verified (local machine only)

| Item | Evidence |
|---|---|
| **Windows 11 + CPython 3.13.14** | Full suite and all clean-room installs ran here; no other OS/version was executed. |
| Test suite | `unittest` **265 tests, OK (3 skipped)**; `pytest` **262 passed, 3 skipped, 78 subtests**; logs in `audit-real-scan/final/unittest_final.log` and `pytest_final.log`. |
| Duplicate-conflict policy | Identical duplicates warn and acknowledge once; different reason or different rule rejects the whole baseline (`conflict`, zero acknowledgements, CRITICAL still exits 1). Verified by unit tests and a real CLI run in `op-conflict-check/`. |
| `--no-baseline` | Installed wheel and sdist CLIs both print `disabled (raw 1, acknowledged 0, effective 1)` and exit 1 on a planted CRITICAL key; terminal, JSON and Markdown agree. |
| Baseline fingerprint | `baseline_file_sha256` changes with file bytes; documented as a content fingerprint, **not** a signature. |
| Git Diff | 16 end-to-end tests in isolated temporary git repositories; real new/modified/deleted/renamed files, clean tree, invalid repo and injected git failure; evidence `audit-real-scan/final/gitdiff_e2e_transcript.txt`. |
| Self-scan | Built-in detector: 31 raw → 31 acknowledged → 0 effective, exit 0. gitleaks: 22 raw → 22 acknowledged → 0 effective; with a changed line, CRITICAL reappears and exits 1. |
| Installed packages | Fresh venvs: wheel via `pip --no-index`, sdist offline with local setuptools/wheel; `openproof --version` = `0.1.0rc1`; conflict and `--no-baseline` scans actually executed from both installs. |
| Package content | Wheel 22 files, sdist 56 files; LICENSE/README/16 user-guide files present; no FINAL audit docs, tests/fixtures, caches, venvs, `.openproof-baseline.json`, local absolute paths or credential-shaped strings. |
| Exit codes | `0/1/2/3/4/5` exercised across the new-user simulation and this round; gate text matches the code. |
| Privacy | Default redaction vs `--include-path` compared; no absolute paths in default reports. |

### B. Static checks only (no real execution of the target system)

| Item | What was actually done | What was **not** done |
|---|---|---|
| GitHub Actions workflow | YAML parsed locally (`yaml.safe_load`), 1 job / 6 steps, exit-code handling reviewed | Never run on GitHub Actions; first real push is unproven |
| Documentation consistency | 64 command lines checked against CLI flags (0 unknown), 70 relative links (0 broken), version string checked in package/README/CHANGELOG/docs | No rendered-site or downstream-consumer check |
| License and metadata | LICENSE byte-compared with official Apache-2.0 text; `pyproject.toml` declares `Apache-2.0` and `license-files`; wheel METADATA inspected | No legal review |
| Packaging rules | `MANIFEST.in` exclusions verified by inspecting built archives | No index/publishing service involved |
| ESLint / ruff / bandit / npm audit / go vet / go test integration | Code paths unit-tested; CLI wiring and `SKIPPED` reasons reviewed | No end-to-end scan with these binaries in the final clean environment (static check reported `SKIPPED`) |
| Release notes / launch copy | Scanned for overclaiming language; claims cross-checked against this matrix | Not published anywhere |

### C. Not verified (do not present as supported)

| Item | Status |
|---|---|
| Linux, macOS | **Not verified** — pure stdlib is expected to work, but no execution. POSIX redaction covers known roots plus the scanned root; a path such as `/workspace/...` may remain unredacted. |
| CPython 3.9 – 3.12, PyPy | **Not verified** — `requires-python >=3.9` is a declaration; only 3.13.14 ran. PyPy unsupported. |
| GitHub Actions online | **Not verified** — see B. |
| ESLint real run | **Not verified** — implemented and unit-tested only; no ESLint binary/config was available. |
| pytest/ruff/bandit/pip-audit as scanner tools in a clean environment | **Not verified in the final clean-environment self-scan** — that run reported `pytest unavailable`, `pip-audit not available`, `No static analysis tool available`. Earlier integration runs with local `.deps` on `PATH` did pass (README verification matrix). Both facts are recorded; neither is presented as the other. |
| Real git-process crash | **Not reproduced** — failure handling was injected in tests, not caused by an actual crashed git binary. |
| gitleaks exact version | **Binary does not print a version string** ("version is set by build process"). Local provenance records `go install github.com/zricethezav/gitleaks/v8@v8.18.4`; the binary itself was not independently re-verified against that tag. osv-scanner 2.1.0 prints its version normally. |
| Build reproducibility | **No** — wheel (zip) and sdist (gzip) embed timestamps; hashes in §6 belong to this build only and are not byte-reproducible. |
| Third-party security audit | **None** — no external audit was performed or claimed. |

### D. Known limitations (verified and documented)

1. Self-scan coverage was **25%** (`1/4` checks executed: only secrets in the
   clean environment); an `UNKNOWN` risk level is not a security certificate.
2. `osv-scanner --no-resolve` does not resolve transitive dependencies; with
   network restricted it produced `ERROR` rather than a pass.
3. Built-in secret regex covers nine rule families only; gitleaks is
   recommended for wider detection.
4. Static severity is a keyword heuristic ("error" → HIGH, otherwise MEDIUM),
   not a per-rule mapping.
5. Two report files are not one atomic transaction; rollback is compensating
   and a crash between the two replacements can leave a mixed pair.
6. Only root manifests are audited; monorepos need per-package scans.
7. The repository's own `tests/` and `fixtures/` contain deliberate fake
   credentials. They are excluded from the packages but will be flagged by
   external scanners scanning the source tree; the project-local baseline is
   the documented, precise exception (never a global `tests/` ignore).
8. A baseline is trusted project configuration. Conflicts now fail closed, and
   the SHA-256 fingerprint makes edits visible, but a reviewer must compare it
   with an independently approved value.

---

## 8. Pre-publish checklist (requires explicit authorization)

Do these in order, and stop at the first failure:

1. [ ] Create the repository (public) and push the default branch.
2. [ ] Confirm the CI workflow runs green on the first real push; if not, fix
       before tagging.
3. [ ] Tag `v0.1.0rc1` and create a **pre-release** with
       `docs/launch/05-first-release-notes.md`.
4. [ ] Attach `openproof-0.1.0rc1-py3-none-any.whl` and `.tar.gz`; publish the
       SHA-256 values from §6.
5. [ ] Set the repository description/topics from `docs/launch/`.
6. [ ] Enable private vulnerability reporting (Security tab) so `SECURITY.md`
       has a real channel.
7. [ ] Only after that, publish the community post.
8. [ ] Keep the "known limitations" section in the release notes; do not let the
       announcement imply a security guarantee.

PyPI publication is **not** part of this checklist. It needs a separate
decision (name reservation, trusted publishing) and was out of scope.
