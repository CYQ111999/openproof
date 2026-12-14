# Pre-Publication Decision — OpenProof 0.1.0rc1

> **Superseded strategy note (public-readiness round).** The gates below were written
> under an earlier "private repository first" working assumption. The project owner
> has since confirmed that the final goal is a **public** open-source repository,
> public release, and PyPI distribution. The A/B/C/D gates remain valuable as a
> record of *why* each step is gated separately, but their ordering and the
> "private-first" wording are historical: they are **not** the current execution
> plan. See `docs/PUBLIC-RELEASE-READINESS.md` and the public-readiness report for
> the current, independently scoped A–E plans. No external action has been taken;
> every step still requires explicit authorization at the time it is performed.

Audit date: 2026-12-13. Task: independent final verification before the **first** GitHub repository creation. All checks local. **No repository, push, tag, release, PyPI upload, announcement, or paid action was performed.**

Evidence from this round: `PUBLIC-FILE-MANIFEST.md`, `FINAL-PACKAGE-VERIFICATION.md`, `BILINGUAL-CONSISTENCY-AUDIT.md`, plus logs in `final-verification/` (gitignored).

## A. Engineering quality

- Code: 16 standard-library-only modules in `openproof/`; no runtime dependencies. CLI flags come from `openproof/cli.py` and matched the docs exactly (`--base --format --output --no-report --fail-on --fail-on-incomplete --no-baseline --include-path --no-path`).
- Exit codes: stable 0–5 contract in `openproof/exit_codes.py`; 39 dedicated tests OK.
- Error handling: staged report writes, fail-closed baseline conflicts, `SKIPPED`/`ERROR` never treated as pass — all covered by regression tests.
- Tests: **unittest 265 OK (3 skipped)**; **pytest 262 passed / 3 skipped / 78 subtests**. Git-diff e2e 16 OK; exit codes 39 OK; baseline conflict + `--no-baseline` 3 targeted OK.
- Invocation note: two initial baseline test runs failed because **I supplied non-existent test method names**; corrected names were run and passed. No product test failed.

**Grade: Good.**

## B. Security & privacy

- Public set: **126 files** (two independent Git methods agree — `ls-files --others --exclude-standard` and `git add -A --dry-run`, no embedded-repo warning); all scanned for paths, usernames, phone/password literals, emails, keys, tokens, private keys, repo URLs.
- File-count reconciliation: total regular files 14,046 = public 126 + excluded 13,920 (disjoint, exhaustive, no symlinks; directories counted separately: 1,931). The prior 8,908/122/8,787 figures were inconsistent snapshots; corrected in `PUBLIC-FILE-MANIFEST.md` §1.1. The stable planning figure is **126**; total/excluded grow as audit caches accumulate.
- Two real leaks **found and fixed**: a personal-username literal and a local absolute project path in `docs/FINAL-PUBLIC-RELEASE-REPORT.md`. Post-fix re-scan: 0 real usernames, 0 phone/password literals, 0 non-placeholder drive paths.
- Test keys in `tests/`, `fixtures/`, `.openproof-baseline.json` confirmed synthetic (AWS example key, obvious placeholders); kept, not deleted.
- Embedded `fixtures/sample-project/.git` would stage as a broken gitlink; moved to gitignored `final-verification/fixture-git-backup/`. 44 relevant tests passed afterward. A `.gitignore` guard was added; `git add -A` now emits **no embedded-repo warning**.
- Baseline is a trusted, project-local, reviewed file; SHA-256 is a fingerprint, not a signature — both languages state this.

**Grade: Good.**

## C. Documentation quality

- README: 20 sections × 2 languages. User guide: 16 EN + 16 ZH pages + bilingual landing.
- Topic-by-topic semantic review (installation, baseline, exit codes/risk, CI/CD): **no divergence**; unverified platforms/examples labeled in both languages.
- 205 relative links, 0 broken; README 50 anchors valid; 8 YAML blocks parse.
- No invented CLI flags. `--since` appears only as a roadmap item, clearly marked.

**Grade: Good.**

## D. Open-source collaboration readiness

- `README.md`, bilingual `CONTRIBUTING.md` / `SECURITY.md`, `CHANGELOG.md`, `ROADMAP.md`, Apache-2.0 `LICENSE`, issue templates (bug/feature/config), PR template all present.
- Launch material (description/topics/intro/FAQ/demo) prepared but explicitly **not published**. No fabricated users, stars, downloads, or enterprise adoption; no "guarantees security"-type claims.

**Grade: Good.**

## E. Release artifact readiness

- Wheel `e9762efa536525e29d8da702090fc1bb53878c3b023bd8d9fc034e44206f9f87` (85,898 B).
- sdist `46ecf8db4b647780b437db12d37093bc2e75589906f70457aebef357f0c33638` (224,784 B).
- Full hashes recomputed from current files; identical to prior short values. Both installed in **fresh venvs this round**; installed CLI `--version` = `0.1.0rc1`; fake-key scan exits 1 with CRITICAL and writes redacted reports.
- sdist: 81 files, 0 forbidden hits; release archive, fixtures, tests, baseline, launch docs excluded.
- **Content reproducible, NOT byte-reproducible**: two fresh builds have per-file content hashes identical but different archive SHA-256 (6/22 wheel entries differ only in embedded `date_time`; 0 byte differences). Explicitly NOT implemented — recorded as a limitation, no build-system refactor done. See `FINAL-PACKAGE-VERIFICATION.md` §3.

**Grade: Good (with byte-reproducibility limitation recorded).**

## F. Unverified items (must remain labeled)

| Item | Reason |
|---|---|
| Linux / macOS execution | Not run in this environment |
| Python 3.9–3.12 | Only CPython 3.13 executed |
| GitHub Actions online run | YAML parsed locally only; not executed on GitHub |
| ESLint real-machine run | No Node/ESLint runtime verified |
| Exact gitleaks/osv-scanner versions | Binaries don't print version strings |

None of these are claimed as verified in either language.

## Decision — four distinct gates

The four steps below are **not** a single decision. Each requires its own state and its own authorization; passing one does not authorize the next.

| Gate | Rating | Meaning | Basis / condition |
|---|---|---|---|
| **A. Apply for authorization to create a PRIVATE GitHub repository** | **READY** | Safe to ask the user for authorization and, once granted, to create an empty **private** repo | No blocking privacy/security defect; 126-file staged set verified by two independent Git methods; no embedded repo; no real credentials; no local paths/usernames; complete passing suites; bilingual docs consistent |
| **B. Make the real first commit (push to that private repo)** | **READY — conditional** | Allowed **after** A is authorized and the pre-commit checklist in `PUBLIC-FILE-MANIFEST.md` §7 is executed | Must confirm on the real repo: exactly 126 staged files, no `final-verification/`, no "embedded git repository" warning, staged-content secret/path scan clean. These are *checks to perform at commit time*, not evidence already produced — no `.git` exists locally |
| **C. Make the repository PUBLIC** | **NOT YET — separate authorization required** | Public visibility is **not** implied by A or B | Run a real GitHub Actions workflow first; re-scan the public tree; confirm no cache/scratch file slipped in; obtain explicit user authorization for public visibility. No claim that public release is approved |
| **D. Create Tag / Release / upload to PyPI** | **NOT YET — separate authorization required** | Blocked regardless of A/B/C | Requires: real CI pass, byte-reproducibility decision (currently **not implemented** — archive SHA changes per build; pin `SOURCE_DATE_EPOCH` or document the limitation), at least one additional Python version and one non-Windows OS verified if to be claimed, final version sign-off, and explicit per-action authorization |

Basis for A: no blocking privacy/security defect, no internal-only file in the staged set, no embedded-repo artifact, installable packages with content reproducibility, complete passing test suites, consistent bilingual documentation, honest unverified-item labeling.

The byte-reproducibility gap is a **release-gate (D) concern**, not a repository-creation (A/B) blocker: repository content is source files, which are stable; only generated archive bytes vary.

## Files changed in this audit round

**Previous audit round (2026-12-13, already applied):**
- `.gitignore` — added `final-verification/` and `fixtures/sample-project/.git/`.
- `docs/FINAL-PUBLIC-RELEASE-REPORT.md` — removed personal-name literal and local absolute path.
- `fixtures/sample-project/.git/` — moved to `final-verification/fixture-git-backup/` (preserved, not deleted).
- New: the four `docs/RELEASE-0.1.0rc1/` audit documents.

**This wrap-up round:**
- `PUBLIC-FILE-MANIFEST.md` — corrected file counts (8,908/122/8,787 → 14,046/126/13,920) with explicit counting rules and reconciliation; RC archive 5 → 9.
- `FINAL-PACKAGE-VERIFICATION.md` — added §3.1/§3.2: content-reproducible vs byte-reproducible distinction, two-build archive SHAs, explicit "byte-level reproducibility NOT implemented."
- `PRE-PUBLICATION-DECISION.md` — count correction, reproducibility limitation, four distinct A/B/C/D gates.

No Python source, test logic, CLI contract, test threshold, `.gitignore`, or build config was modified in this wrap-up round. Report documents only.

## External operations status

| Operation | Status |
|---|---|
| Create repo (public or private) | **No** |
| Push | **No** |
| Tag | **No** |
| Release | **No** |
| PyPI upload | **No** |
| Public announcement / post / video | **No** |
| Upload files to external platform | **No** |
| Paid action | **No** |

Project remains local only. Stopped here, awaiting user review and authorization.
