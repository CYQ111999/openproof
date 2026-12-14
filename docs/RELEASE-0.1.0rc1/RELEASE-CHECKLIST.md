# Release checklist — OpenProof 0.1.0rc1

Status of this candidate: **local only**. No repository, tag, release, PyPI
package, public post or paid service exists. Every item below has one of four
statuses; a static check is never described as a real run.

- **VERIFIED** — actually executed on the local machine; evidence exists.
- **STATIC** — inspected/parsed/reviewed without executing the target system.
- **NOT VERIFIED** — not executed here; must not be claimed as supported.
- **LIMITATION** — known and intentionally unresolved in 0.1.0rc1.

---

## 1. Identity and consistency

| Item | Status | Evidence / note |
|---|---|---|
| Version is `0.1.0rc1` in `pyproject.toml`, `openproof/__init__.py`, CLI `--version`, README, CHANGELOG, ROADMAP and readiness doc | VERIFIED | `openproof 0.1.0rc1` printed by installed CLIs; grep of all files |
| Wheel/sdist source files match the current checkout | VERIFIED | SHA-256 comparison of all 16 `openproof/*.py` files and key docs against extracted artifacts |
| LICENSE is the complete Apache-2.0 text | VERIFIED | byte-compared with canonical text; hash asserted in tests |
| Package metadata uses PEP 639 (`License-Expression`, `License-File`) | STATIC | wheel `METADATA` inspected |
| No runtime dependencies | VERIFIED | wheel installs with `--no-index`; all `Requires-Dist` entries are `extra == "dev"` |
| Relative links in repository docs | STATIC | 205 relative links checked on the 2026-12-13 snapshot, 0 broken (earlier 70 was a smaller pre-bilingual snapshot) |
| Documented `openproof` commands vs CLI flags | STATIC | 64 command lines, 0 unknown flags; re-verified against the live `--help` output on 2026-12-13 |
| README/CHANGELOG/ROADMAP/user-guide synchronized | VERIFIED | current test totals and baseline policy updated in all four |

## 2. Source and hygiene

| Item | Status | Evidence / note |
|---|---|---|
| No personal absolute paths or private identifiers in public docs | VERIFIED | repository-wide scan for workspace-root paths, user-home paths and phone/account-like strings: 0 hits after sanitizing historical audit docs |
| No credential-shaped literal in shipped docs/packages | VERIFIED | regex scan of wheel and sdist: 0 hits; demo keys are assembled at runtime |
| No overclaiming language | STATIC | scanned README, launch copy, CHANGELOG, SECURITY.md for guarantee/all-vulnerability/all-platform/adoption claims; only explicit disclaimers remain |
| Deliberate fake credentials in `tests/` and `fixtures/` | LIMITATION | intentional for a security tool's tests; repository-only, never packaged; handled by a precise project-local baseline, never a global ignore |
| Local scratch dirs (`.tools/`, `.deps/`, `.pytest_cache/`, `.ruff_cache/`, `audit-real-scan/`, `reports/`, `build/`, `dist/`) | STATIC | all covered by `.gitignore` and excluded from sdist; they remain on disk as local evidence |
| `fixtures/sample-project/.git/` | RESOLVED | removed from the public tree because an embedded repo stages as a broken gitlink; real Git Diff coverage is provided by isolated temporary repos in `tests/test_gitdiff_e2e.py`; backup kept in gitignored local scratch |

## 3. Code and behaviour

| Item | Status | Evidence / note |
|---|---|---|
| Full unittest suite | VERIFIED | see `TEST-RESULTS.md` |
| Full pytest suite | VERIFIED | see `TEST-RESULTS.md` |
| Baseline security (15 audit items + duplicate conflicts) | VERIFIED | `tests/test_baseline_security.py`; real CLI conflict run; zero acknowledgement on conflict |
| `--no-baseline` | VERIFIED | installed wheel and sdist CLIs; terminal/JSON/Markdown agree; CRITICAL still exits 1 |
| Git Diff end-to-end | VERIFIED | isolated temporary git repositories; new/modified/deleted/renamed, clean tree, invalid repo, injected git failure |
| Real secret blocking | VERIFIED | AWS/GitHub-style values in Python/JS/Go outside `tests/`; CRITICAL and exit 1 with baseline active |
| Exit codes `0`–`5` | VERIFIED | new-user simulation plus this round; gate text matches the code |
| Privacy default vs `--include-path` | VERIFIED | compared reports; no absolute paths by default |
| Self-scan with built-in detector | VERIFIED | 31 raw / 31 acknowledged / 0 effective, exit 0 |
| Self-scan with gitleaks | VERIFIED | 22 raw / 22 acknowledged / 0 effective; changed line reopens CRITICAL |
| Coverage of self-scan | LIMITATION | 25% (1/4 checks); `UNKNOWN` is not a security certificate |

## 4. Packaging

| Item | Status | Evidence / note |
|---|---|---|
| wheel and sdist rebuilt from current source | VERIFIED | see `PACKAGE-INTEGRITY.md` for sizes and full SHA-256 |
| Clean virtualenv install: wheel | VERIFIED | `pip --no-index`; `openproof --version` and real scans run |
| Clean virtualenv install: sdist | VERIFIED | offline `--no-build-isolation` with local setuptools/wheel; CLI run |
| Package contents | VERIFIED | user docs, LICENSE and metadata present; no baseline file, FINAL/RELEASE audit docs, launch copy, tests/fixtures or caches |
| Build reproducible | LIMITATION | **No** — archive timestamps make hashes build-specific |
| PyPI name availability | NOT VERIFIED | intentionally not checked; no account or network publishing action performed |

## 5. Externally dependent checks

| Item | Status | Evidence / note |
|---|---|---|
| `git` real binary (Windows) | VERIFIED | real repositories, Unicode/spaced paths |
| gitleaks real binary | VERIFIED | local build used in self-scan and control tests; exact version string not printed (provenance records `@v8.18.4`) |
| osv-scanner 2.1.0 | VERIFIED | real binary; network-restricted run produced honest `ERROR`, not a pass |
| pytest / ruff / bandit / pip-audit / npm audit / go vet / go test | VERIFIED (earlier integration) | real fixture runs recorded in README verification matrix; final clean self-scan had them unavailable and reported `SKIPPED` — both facts are recorded |
| ESLint | NOT VERIFIED | implemented and unit-tested; no real binary/config was available |
| GitHub Actions workflow | STATIC | YAML parsed locally (1 job, 6 steps); never executed on GitHub |

## 6. Platform and runtime coverage

| Item | Status | Evidence / note |
|---|---|---|
| Windows 11 + CPython 3.13.14 | VERIFIED | all local execution and clean-room installs |
| Linux, macOS | NOT VERIFIED | pure stdlib expected to work; not executed |
| CPython 3.9–3.12, PyPy | NOT VERIFIED | `requires-python >=3.9` is a declaration only; PyPy unsupported |
| Build on a different machine | NOT VERIFIED | only local offline build path exercised |

## 7. Documents prepared for publication

| Item | Status | Evidence / note |
|---|---|---|
| README homepage structure (19 required points) | VERIFIED locally | see README and `docs/launch/`; no fabricated metrics |
| User guide 16 files, incl. install/first scan/Git Diff/baseline/CI/troubleshooting/uninstall | VERIFIED locally | link check passed |
| Launch materials (description, topics, intro, release notes, community post, demo, FAQ, contributor note) | STATIC | prepared in `docs/launch/`, labelled "not published" |
| Issue and PR templates | STATIC | present under `.github/`, not exercised on a live repository |

## 8. External operations requiring the user's explicit authorization

All of these are **NOT DONE** and must remain so until the user says otherwise:

- [ ] Create a GitHub repository (public or private).
- [ ] Push the default branch.
- [ ] Create a Git tag `v0.1.0rc1`.
- [ ] Create a GitHub Release / attach artifacts.
- [ ] Upload to PyPI (separate decision: name, trusted publishing).
- [ ] Publish to any other host or community.
- [ ] Publish promotional articles, posts or videos.
- [ ] Register accounts, buy services, subscriptions or anything paid.

When authorized, do them in that order, keep the release notes' limitations
section, and verify the first real CI run before tagging.
