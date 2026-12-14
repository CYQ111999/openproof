# Simulated Public Commit Manifest — OpenProof 0.1.0rc1

Audit date: 2026-12-13. Scope: local filesystem only. **No Git repository exists in the project root; no repository was initialized.** This manifest is a filesystem simulation of what `git add -A` from a fresh `git init` would stage.

Method: a throwaway Git repo (outside the project, deleted after use) was created with `GIT_DIR`/`GIT_WORK_TREE` pointed at the project root; the exact staged set was taken from `git add -A --dry-run`. This is more reliable than reading `.gitignore` by eye: it reflects real Git include/exclude semantics.

## 1. Git state checks

| Check | Result |
|---|---|
| `.git` in project root | **Absent** — project is not a Git repo |
| Git repo initialized by this audit | **No** — explicitly avoided |
| Git-tracked files | **None** (no index exists) |
| Git-tracked-but-ignored files | **Not applicable** — no tracked files exist |
| Staged files | **None** (no index) |
| Uncommitted modifications | **Not applicable** (no HEAD) |
| Untracked files | All regular files are, by definition, untracked (no index exists) |
| Native virtual environments | None (`.deps/` and `.tools/` are dependency/binary dirs; cleanroom venvs live in gitignored `final-verification/`) |
| Caches present | `__pycache__/`, `.ruff_cache/`, `.pytest_cache/` — all excluded |
| Logs / temp reports / build cache | `audit-real-scan/`, `reports/`, `build/`, `final-verification/` — all excluded |
| Local config / username / absolute path | Scanned; see §5 |
| Internal audit files to publish | Kept intentionally; see §4 |

Because there is no tracked state, the classic pitfall "`.gitignore` does not un-track already-tracked files" does not currently apply. It will apply the moment the first commit is made — see §7 for the pre-commit checklist.

### 1.1 File-count reconciliation (corrected 2026-12-13)

The previous revision of this manifest quoted three numbers — 8,908 total / 122 public / 8,787 excluded — which did not add up. That was **not** a transcription error; each number came from a different snapshot. This section replaces them with a single, internally consistent snapshot and an explicit counting rule.

**Counting rules (fixed):**
- Unit = **regular files only**. Directories are **not** counted. Symbolic links are counted separately (never mixed into the file total).
- `os.walk` from the project root; path-relative; hidden files (`.gitignore`, `.openproof-baseline.json`, `.github/...`) **included**.
- Nested repositories counted as their constituent files; the moved-out fixture `.git` backup lives under gitignored `final-verification/`.
- Public set = exact output of `git ls-files --others --exclude-standard` (throwaway `GIT_DIR`/`GIT_WORK_TREE`), cross-checked with `git add -A --dry-run`. Both returned the **same 126 entries** on this snapshot.
- Excluded set = all regular files **minus** public set. The two sets are **disjoint by construction** and **exhaustive** over regular files.

**Frozen snapshot (taken before any edits to this manifest):**

| Metric | Value |
|---|---:|
| Regular files (total) | **14,046** |
| Directories (not counted in total) | 1,931 |
| Symbolic links (not counted in total) | 0 |
| Public set (`git add -A` would stage) | **126** |
| Excluded set (gitignored) | **13,920** |

**Verification:** `126 + 13,920 = 14,046` = total. Overlap `public ∩ excluded = 0`. All 126 public paths confirmed to exist as files.

**Why the total/excluded numbers change between runs, but 126 does not:** the audit itself repeatedly runs tests and builds. Each run creates new `__pycache__/*.pyc` files and new scratch under `final-verification/` (venvs, build logs, backup). Every one of those is gitignored, so they inflate *total* and *excluded* together while leaving the public set untouched. Earlier snapshots observed 8,908 → 11,481 → 11,484 → 14,046 total files; the public set stayed 122 → 126. The 122→126 increase is real and explained: the four audit documents created in the previous round (`PUBLIC-FILE-MANIFEST`, `FINAL-PACKAGE-VERIFICATION`, `BILINGUAL-CONSISTENCY-AUDIT`, `PRE-PUBLICATION-DECISION`) were written **after** the 122 count was taken; they are now part of the public set (RC archive 5 → 9).

**Stable figure for planning:** **126 files** is the number to verify at commit time. Total/excluded counts are point-in-time diagnostics only and are expected to keep growing until caches are cleaned.

## 2. Simulated public set — 126 files

Summary by category:

| Category | Count | Sensitive content | Publish |
|---|---:|---|---|
| User guide (bilingual EN/ZH) | 33 | Synthetic/example only | Yes |
| Core source (`openproof/`) | 16 | None | Yes |
| Tests (`tests/`) | 16 | Fake test keys only | Yes |
| Launch material (`docs/launch/`) | 12 | None | Yes |
| Internal audit reports (`docs/`) | 11 | None after fixes (§5) | Yes — see §4 |
| Root project files | 10 | None | Yes |
| Test fixtures (synthetic) | 8 | Clearly-labeled fake secrets | Yes |
| RC release archive | 9 | None | Yes |
| General docs (`docs/`) | 5 | Placeholder paths only | Yes |
| GitHub templates / config | 4 | None | Yes |
| Hidden config | 2 | Baseline has 31 synthetic fingerprints, no keys | Yes |

### 2.1 Root project files (10)

| Path | Purpose | Sensitive | Publish |
|---|---|---|---|
| `README.md` | Bilingual project overview / quick start | No | Yes |
| `CONTRIBUTING.md` | Bilingual contribution rules | No | Yes |
| `SECURITY.md` | Bilingual vulnerability policy | No | Yes |
| `CHANGELOG.md` | Bilingual change log | No | Yes |
| `ROADMAP.md` | Bilingual roadmap | No | Yes |
| `LICENSE` | Apache-2.0 full text | No | Yes |
| `LICENSE-DECISION.md` | Rationale for license choice | No | Yes |
| `pyproject.toml` | Build metadata, version `0.1.0rc1` | No | Yes |
| `MANIFEST.in` | Package include/exclude rules | No | Yes |
| `run.py` | Dev CLI entry point | No | Yes |

### 2.2 Hidden files (2)

| Path | Purpose | Sensitive | Publish |
|---|---|---|---|
| `.gitignore` | Exclusion rules (see §6) | No | Yes |
| `.openproof-baseline.json` | Project-local baseline: 31 entries acknowledging this repo's own synthetic fixtures/audit examples. Each entry is a relative path + source-line SHA-256 + reason. | No real secrets (verified: 0 AWS/GHP/SK literals, 0 paths, 0 phone/password) | Yes — documented as example config; excluded from wheel/sdist |

`fixtures/sample-project/.gitignore` is also in the public set (under §2.7).

### 2.3 Core source — `openproof/` (16)

| Path | Purpose | Sensitive | Publish |
|---|---|---|---|
| `__init__.py` | Version export (`0.1.0rc1`) | No | Yes |
| `baseline.py` | Baseline load/validate/acknowledge | No | Yes |
| `cli.py` | Argument parsing, gate, exit codes | No | Yes |
| `dependency_scanner.py` | External dependency audit dispatch | No | Yes |
| `exit_codes.py` | Exit code constants 0–5 | No | Yes |
| `git_analyzer.py` | Read-only git diff analysis | No | Yes |
| `models.py` | Data models / schema version | No | Yes |
| `privacy.py` | Path redaction layer | No | Yes |
| `report_generator.py` | Markdown / JSON rendering | No | Yes |
| `report_io.py` | Staged, fsynced report writes | No | Yes |
| `risk_engine.py` | Risk level aggregation | No | Yes |
| `scanner.py` | Check orchestration | No | Yes |
| `secrets_scanner.py` | Built-in regex + gitleaks mapping | No | Yes |
| `static_analyzer.py` | ruff / bandit / vet / eslint dispatch | No | Yes |
| `test_runner.py` | Safe pytest / go test / npm test | No | Yes |
| `utils.py` | Command runner, timeouts, tool discovery | No | Yes |

### 2.4 Tests — `tests/` (16)

All contain only synthetic credentials (fake AWS keys such as `AKIAZZ7Q2XK9MN4PQTUV`, `AKIAABCDEFGHIJKLMNOP`, and fake `sk-…`/GitHub tokens) used to verify detection; each is a well-known example value or an obviously random placeholder, and the test names/docstrings mark them as test data.

Files: `test_audit_regressions.py`, `test_baseline.py`, `test_baseline_security.py`, `test_exit_codes.py`, `test_git_analyzer.py`, `test_gitdiff_e2e.py`, `test_models.py`, `test_phase3_safety.py`, `test_public_release_checks.py`, `test_release_readiness.py`, `test_report_generator.py`, `test_report_write.py`, `test_risk_engine.py`, `test_scanner_e2e.py`, `test_secrets_scanner.py`, `test_test_runner_status.py`.

### 2.5 User guide — `docs/user-guide/` (33)

`README.md` (bilingual landing) + `en/` (16 files: `index.md` + `01`–`15`) + `zh/` (16 files: `index.md` + `01`–`15`). Topics: installation, first scan, Git diff, non-Git projects, Python/Node.js/Go projects, external tools, reports, risk/rules, CLI reference, CI/CD, privacy, troubleshooting, baseline. Sensitive content: example paths and synthetic keys only; no real credentials.

### 2.6 Other docs (21)

| Path group | Files | Purpose | Sensitive | Publish |
|---|---|---|---|---|
| `docs/launch/` | `01-one-liner.md`, `02-repo-description.md`, `03-topics.md`, `04-project-intro.md`, `05-first-release-notes.md`, `06-community-post.md`, `07-demo-script.md`, `08-faq.md`, `09-contributor-note.md`, `10-project-intro-zh.md`, `README.md`, `demo.sh` | Bilingual launch material, **prepared not published** | No | Yes |
| `docs/RELEASE-0.1.0rc1/` | `KNOWN-LIMITATIONS.md`, `PACKAGE-INTEGRITY.md`, `RELEASE-CHECKLIST.md`, `SECURITY-BOUNDARIES.md`, `TEST-RESULTS.md`, plus this manifest and the three new audit docs from this round | Release-candidate archive | No | Yes |
| General `docs/` | `THIRD-PARTY.md`, `architecture.md`, `risk-rules.md`, `sample-report.md`, `schema.md` | Architecture / schema / risk reference | Placeholder paths only | Yes |
| Internal audit reports | `FINAL-BASELINE-GITDIFF-AUDIT.md`, `FINAL-EXIT-CODE-REVIEW.md`, `FINAL-PRE-RELEASE-REVIEW.md`, `FINAL-PUBLIC-RELEASE-REPORT.md`, `FINAL-REPORT-WRITE-REVIEW.md`, `FINAL-SELF-SCAN-AUDIT.md`, `INDEPENDENT-AUDIT.md`, `PUBLIC-RELEASE-CHECKLIST.md`, `PUBLIC-RELEASE-READINESS.md`, `RELEASE-CANDIDATE-AUDIT.md`, `TRANSLATION-CHECKLIST.md` | Historical verification evidence, kept for transparency | No after §5 fixes | Yes — see §4 |
| GitHub templates | `.github/ISSUE_TEMPLATE/{bug_report,config.yml,feature_request}.md`, `.github/PULL_REQUEST_TEMPLATE.md` | Issue / PR templates | No | Yes |

### 2.7 Test fixtures — `fixtures/sample-project/` (8)

`README.md` (states data is synthetic), `.gitignore`, `conftest.py`, `requirements.txt`, `src/app.py`, `src/main.go`, `src/工具 函数.py`, `tests/test_app.py`.

Fake values are explicit: `API_KEY = "AKIAIOSFODNN7EXAMPLE"` (AWS's documented example key), `password = "supersecretvalue123"`, `ghp_abcdefghijklmnopqrstuvwxyz0123456789`. All are marked in comments/docstrings as detector test data. **Confirmed synthetic — do not delete.**

## 3. Excluded files — 13,920 (frozen snapshot)

Counts below are mutually exclusive (a file under `__pycache__` is attributed to that class even if it also sits under `.deps/`), and sum exactly to 13,920.

| Excluded path / rule | Count | Reason | `.gitignore` rule |
|---|---:|---|---|
| `__pycache__/` across tree | 6,067 | Python bytecode caches — grows each time tests/builds run | `__pycache__/`, `*.py[cod]` |
| `.deps/` (non-cache) | 4,298 | Offline test dependencies (pytest, setuptools, PyYAML, etc.) — not project code | `.deps/` |
| `final-verification/` (non-cache; this audit's temp dir, venvs, backups) | 3,449 | Audit scratch space; contains cleanroom venvs and the moved fixture `.git` backup | `final-verification/` (added last round) |
| `audit-real-scan/` | 54 | Historical raw self-scan outputs | `audit-real-scan/` |
| `build/` | 16 | Build intermediates | `build/` |
| `.ruff_cache/` | 12 | Ruff cache | `.ruff_cache/` |
| `*.egg-info/` | 6 | Install metadata | `*.egg-info/` |
| `.pytest_cache/` | 5 | Pytest cache | `.pytest_cache/` |
| `fixtures/` (other excluded: generated reports) | 5 | Generated fixture outputs | nested `.gitignore` |
| `.tools/` | 2 | External tool binaries (gitleaks, osv-scanner) | `.tools/` |
| `dist/` | 2 | Built wheel + sdist | `dist/` |
| `fixtures/.../op-reports/` | 2 | Generated reports (redacted local paths) | nested `.gitignore` |
| `reports/` | 2 | Generated reports | `reports/` |
| `*.log` | 0 standalone | Log files | `*.log` |

**Sum: 6,067+4,298+3,449+54+16+12+6+5+5+2+2+2+2+0 = 13,920.** Matches §1.1 exactly.

`fixtures/sample-project/.git/` (nested git repository with fake commit history) was **moved out** of the public tree into the gitignored `final-verification/fixture-git-backup/`. Rationale: an embedded repo makes Git stage the whole directory as a single **gitlink**; after a fresh clone the fixture source files would be missing and `tests/test_scanner_e2e.py::test_git_chinese_and_space_paths_in_result` would fail. Git-mode special-path coverage is retained by `tests/test_git_analyzer.py::test_chinese_and_space_paths` and `tests/test_gitdiff_e2e.py` (16 real-git tests). A `.gitignore` rule `fixtures/sample-project/.git/` was added as defense in depth (note: `.gitignore` alone cannot suppress embedded-repo gitlink staging, so the physical move was required). 44 relevant tests were re-run and passed after this change.

## 4. Internal audit files — decision

The 11 historical audit reports in `docs/` are **kept and published**. They contain no real credentials, no personal data, and document why contracts (exit codes, report writes, baseline, privacy) are as they are — useful evidence for contributors. Two contained stale/redacted-by-narration details this round (§5). Some quote build hashes/counts from earlier builds; those documents carry explicit "superseded" notes, and the current authoritative values are in `FINAL-PACKAGE-VERIFICATION.md` and `PRE-PUBLICATION-DECISION.md` (this round), not silently rewritten history.

## 5. Privacy scan of the 126 public files

Automated scan for: Windows drive paths, Unix home paths, personal username, phone numbers, password literals, emails, API keys/tokens, private keys, GitHub repo URLs. Result classification:

| Class | Findings | Action |
|---|---|---|
| Real credentials | **0** | — |
| Windows absolute paths | 2 remaining, both **placeholders** (`C:\Users\<name>`, `C:\Users\someone\secret.md`) | Keep — documented redaction examples |
| Real personal username | 1 found in `docs/FINAL-PUBLIC-RELEASE-REPORT.md` line 118 (narration about a prior fix) | **Fixed**: replaced with "personal-username literal" phrasing |
| Real local project path | 1 found in `docs/FINAL-PUBLIC-RELEASE-REPORT.md` line 249 | **Fixed**: replaced with "path intentionally not reproduced here" |
| Fake test credentials | Multiple, in `tests/`, `fixtures/`, `.openproof-baseline.json` | Keep — explicitly synthetic, required by tests |
| Test emails | `t@e.com`, `t@example.com`, `e2e@example.com` | Keep — obviously fake git config values in temp repos |
| GitHub URLs | 5, all pointing at upstream tools (gitleaks, osv-scanner) | Keep — no project repo URL invented |
| Phone / password literals | **0** | — |

Post-fix re-scan: 0 real usernames, 0 phone/password literals, 0 non-placeholder Windows paths. Full evidence in `BILINGUAL-CONSISTENCY-AUDIT.md` and `PRE-PUBLICATION-DECISION.md`.

## 6. `.gitignore` rule coverage

Current rules (16 lines): `__pycache__/`, `*.py[cod]`, `*.egg-info/`, `build/`, `dist/`, `.venv/`, `.deps/`, `.pytest_cache/`, `openproof-report.md`, `openproof-report.json`, `reports/`, `.tools/`, `.tmp-integration/`, `audit-real-scan/`, `*.log`, `.ruff_cache/`, plus `final-verification/` and `fixtures/sample-project/.git/` added this round.

Every excluded category in §3 is covered. Nested `.gitignore` inside `fixtures/sample-project/` additionally ignores its own generated reports and caches.

## 7. Pre-commit checklist (for the authorized repo-creation step)

1. `git init` (never done by this audit).
2. `git status --short` — confirm only the 126 files above appear; confirm no `final-verification/`.
3. `git add -A` — confirm **no** "adding embedded git repository" warning.
4. `git diff --cached --stat` — cross-check count = 126.
5. Search staged content for real secrets/paths before commit.
6. Set GitHub Description/Topics from `docs/launch/02-repo-description.md` and `03-topics.md`.
7. Push only after explicit user authorization (still withheld as of this report).
