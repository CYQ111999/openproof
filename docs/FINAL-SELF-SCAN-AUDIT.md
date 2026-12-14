# Final Self-Scan & Release Package Audit — OpenProof 0.1.0rc1

**Date:** 2026-12-10
**Scope:** local operations only. No repository creation, push, tag, release,
PyPI upload, community announcement or paid action was performed.
**Verdict:** see [§12](#12-release-recommendation).

This is the last verification round before a public release decision. The goal
was **not** to add features, but to confirm that a security scanner can scan
itself honestly — without hiding real risk to obtain a green result.

---

## 1. Self-scan environment

| Item | Value |
|---|---|
| OS | Windows 11 |
| Python | CPython 3.13.14 |
| Project root | `<project-root>/` (redacted in reports) |
| Git state of the project | **not a git repository** — Git Diff mode cannot run on the project itself; exercised on the bundled fixture repo instead |
| Network | proxy-restricted; osv-scanner cannot resolve dependencies online |
| Shell | Git Bash; external tools live in `.tools/` and were put on PATH with the `/d/...` form |

Clean-room installs used two independent venvs:
`<local-temp>/op-final-wheeltest/venv` (wheel) and
`<local-temp>/op-final-sdisttest/venv` (sdist).

## 2. OpenProof version used

- Installed/scanned version: **0.1.0rc1** (`openproof.__version__`,
  `pyproject.toml`, `models.ScanResult.tool_version`, wheel/sdist METADATA —
  all consistent).
- JSON schema version: **1.0** (unchanged in this round).
- Built artifacts:
  - `dist/openproof-0.1.0rc1-py3-none-any.whl` — 22 files —
    sha256 `99356062f8a004a9b12af41cf5d84b8f5f82f3241a085bd3d5d4442b7247b3a6`
  - `dist/openproof-0.1.0rc1.tar.gz` — 56 files —
    sha256 `0aaa675833f6af9ff8563d8fe74bc444b328d8cbfdc80d0630634e8e0b59c919`

These are the **final** artifacts, rebuilt after the README/CHANGELOG/ROADMAP
and `docs/user-guide/en/15-baseline.md` additions. Earlier hashes recorded during
the audit are superseded.

Builds were produced with setuptools `build_meta` (offline). The hashes above
describe these exact files; they will change on any rebuild.

## 3. External tool versions

| Tool | Version / status | Notes |
|---|---|---|
| gitleaks | `.tools/gitleaks.exe` — build reports `version is set by build process` | binary from `gitleaks@v8.18.4` (module `github.com/zricethezav/gitleaks/v8`); no stable `--version` string |
| osv-scanner | 2.1.0 | installed in `.tools/` |
| bandit | 1.9.4 | in `.deps/tools`, unit-tested; not installed into the clean venvs |
| pip-audit | 2.10.1 | in `.deps/tools`, not on PATH in the self-scan |
| pytest | 9.2.0 | full suite run |
| ruff | import fails as a module in this env; unit-tested via mocks only | listed as **not verified against a real project** in README |
| npm | 10.9.9 | present; no Node manifest in OpenProof itself |
| go | go1.25.5 windows/amd64 | present; no Go manifest in OpenProof itself |
| eslint | **not tested** | documented limitation (unchanged) |

## 4. Scan results (all six required runs)

All runs used the freshly built local package (version 0.1.0rc1). Transcripts
are in `audit-real-scan/final/` (`*.stdout` / `*.stderr`).

| # | Run | Exit | Gate | Secrets check | Notable |
|---|---|---|---|---|---|
| 1 | Default built-in, JSON, no reports | 0 | ALLOW | PASS, 0 findings | 31 raw findings acknowledged via baseline; 85 files scanned |
| 2 | JSON + Markdown reports written | 0 | ALLOW | PASS | both files written; see below |
| 3 | Git Diff (`fixtures/sample-project`, real git repo) | 1 | BLOCK | FAIL, 2 CRITICAL | baseline correctly **not present** there — a real repo gets real findings |
| 4 | External tools on PATH (gitleaks + osv-scanner) | **4** | INCOMPLETE | PASS via gitleaks, 0 findings | 22 gitleaks findings acknowledged; `dependencies` = ERROR |
| 5 | Clean environment (no external tools on PATH) | 0 | ALLOW | PASS via built-in regex | same as run 1 |
| 6 | `--fail-on-incomplete` | 4 | INCOMPLETE | PASS | 3 of 4 gate checks not executed — honest incompleteness |
| 7 | `--fail-on none` | 0 | ALLOW | PASS | findings gate disabled; explicitly reported |
| 8 | `--include-path` (privacy opt-out) | 0 | ALLOW | PASS | only run where the absolute project path is visible |

### Complete accounting of non-PASS results

- **FINDING (raw):** 31 from the built-in detector, 22 from gitleaks. All were
  in `tests/`, `fixtures/` or audit docs and were classified as synthetic
  (§5). None were deleted — see `acknowledged_findings` in the JSON.
- **SKIPPED:** `git_changes` (not a git repo), `static` (no ruff/bandit on PATH),
  `tests` (no pytest on PATH in the clean runs). Run 1/5/6 also had
  `dependencies` SKIPPED. These are **never** treated as PASS; risk coverage is
  25%.
- **ERROR:** `dependencies` in run 4 — `osv-scanner failed`, `pip-audit not
  available`, `1 manifest(s) not audited: pyproject.toml`. Exact detail:
  `pip-audit: pip-audit not available | osv-scanner: osv-scanner failed |
  uncovered-manifests: 1 manifest(s) not audited: pyproject.toml`. This is a
  network/tooling limitation, recorded as exit 4 and **not** suppressed.
- **FALSE POSITIVE (acknowledged):** 31 built-in / 22 gitleaks, each with path,
  line, original severity, redacted evidence and a reason.
- **Cannot be determined:** Linux/macOS behavior; Python 3.9–3.12; eslint;
  ruff/bandit against a real project; OSV results under a networked
  environment; GitHub Actions execution (YAML parses but was never run).
  These remain open limitations (§11).

### Deliberate non-change

Built-in vs gitleaks severity differs for the same fake values: the built-in
detector downgrades keys containing `EXAMPLE` to HIGH/`possible`, while
gitleaks maps `aws-access-token`/`github-pat` to CRITICAL. Before the baseline,
this produced 9 CRITICAL findings under the built-in detector and 21 under
gitleaks. I did **not** edit the severity rules to make the self-scan pass; the
baseline acknowledges specific known lines and records the original severity.

## 5. How fake credentials were handled

### 5.1 Inventory and classification

Searched `tests/`, `fixtures/`, examples, all source extensions and docs for
AWS/GitHub/Slack/OpenAI/Google keys, private-key blocks, JWTs, DB URIs,
dotenv assignments and `password = "…"` patterns.

Literal samples in this table are deliberately masked so this audit document
does not itself become a scanner finding; the classification and decision are
unchanged from the original inventory.

| Sample (masked) | Location | Classification | Decision |
|---|---|---|---|
| `AKIA…EXAMPLE` | `tests/*.py`, `fixtures/.../app.py` | AWS documentation's canonical example key; deliberate scanner input | acknowledged, precise entry |
| `AKIA…QTUV`, `AKIA…MNOP` | `tests/test_exit_codes.py`, `tests/test_report_write.py`, `tests/test_release_readiness.py` | synthetic CRITICAL keys for gate tests | acknowledged, precise entry |
| `ghp_…6789` | `tests/*.py`, `fixtures/.../工具 函数.py` | synthetic GitHub PAT | acknowledged, precise entry |
| `sk-abcdef…`, `sk-AbCdEf…` | `tests/*.py` | synthetic OpenAI-style keys | acknowledged, precise entry |
| `-----BEGIN … PRIVATE KEY-----` | `tests/*.py`, `fixtures/...` | synthetic key block | acknowledged, precise entry |
| `postgres://admin:***@host/db` | `tests/test_secrets_scanner.py` | synthetic DB URI | acknowledged, precise entry |
| `supersecretvalue123` in audit prose | `docs/FINAL-PRE-RELEASE-REVIEW.md` | historical quote in a bug description | acknowledged, precise entry |
| `printf 'AKIA%s' …` in README/docs/launch | docs only | runtime-composed demo, **not** a complete key in source | no finding; nothing to ignore |
| `AKIA…UV (len=20)` in docs/sample reports | docs only | already redacted evidence | no finding |
| `password = get_password()` style | none found | ordinary code, not a credential | no rule change |

No genuine secret was found anywhere in the project.

### 5.2 Mechanism: project-local baseline (not a global ignore)

New module `openproof/baseline.py` + opt-in file `.openproof-baseline.json`
in the project root. Design rules:

1. `tests/` and `fixtures/` are **not** in any ignore list. They are still
   scanned (85 files scanned in run 1).
2. Nothing is baked into the tool. The installed wheel and sdist contain **no**
   baseline file; a user's project gets full detection by default.
3. Each entry = exact relative `path` + SHA-256 of the full source line +
   optional canonical `rule` + a mandatory `reason`. Changing the line voids
   the exception, so replacing a fake with a real value re-creates the finding.
4. Suppressed findings are **moved**, not deleted: they remain in
   `checks.secrets.metrics.acknowledged_findings` with original severity and
   reason, and are rendered in the Markdown report. The gate ignores only
   these recorded items.
5. Only the `secrets` check is affected; static/dependency/test findings can
   never be baselined away.
6. Fail-closed validation: missing/malformed file, wrong version, absolute
   path, `..`, bad digest or missing reason => suppresses nothing, records a
   warning.

The baseline contains 31 entries. Its own content contains no secret-shaped
values (only hashes, paths and reasons), and it is excluded from both
distributions via `MANIFEST.in`.

## 6. Real-key control tests (group B)

Physical control project: `<local-temp>/openproof-ab-control/realrisk/`
— **no `tests/` directory at all**. It copies the 31-entry baseline and places
real-looking keys in ordinary source files:

| File | Injected value | Built-in result | gitleaks result |
|---|---|---|---|
| `app.py` | `AKIA…` + 16 chars (no `EXAMPLE` marker) | CRITICAL `aws_access_key` | CRITICAL `aws-access-token` |
| `index.js` | `ghp_` + 36 chars | CRITICAL `github_token` | CRITICAL `github-pat` |
| `main.go` | `AKIA…` + 16 chars | CRITICAL `aws_access_key` | CRITICAL `aws-access-token` |

Both detectors: **3 findings, all CRITICAL, exit 1 / gate BLOCK** with the
baseline active (status `active`, 31 entries loaded). Severity and exit code
were not lowered. The same result was reproduced from both **installed** clean
CLIs (wheel and sdist), not only from source.

## 7. Test-suite false-positive handling

- 22 new tests in `tests/test_baseline.py`: group A (precise acknowledgement,
  editing the line voids it, other file/line/rule not suppressed, baseline only
  affects secrets) and group B (real AWS/GitHub/Go/JS samples still CRITICAL
  and blocking, severity unchanged).
- 1 new packaging test asserts the baseline is excluded from distributions.
- The new test file assembles secret strings from fragments at runtime, so it
  does not add new self-scan findings.
- No existing test was deleted, weakened or re-scoped to obtain a pass.

**Full suite:** unittest `225 tests, OK (skipped=3)`; pytest on `tests/`
`222 passed, 3 skipped, 51 subtests passed`. A root-level `pytest` invocation
also collects `fixtures/sample-project/tests/test_app.py`, whose deliberate
failure is a fixture used to test OpenProof's failure reporting; it is not
part of the product suite.

## 8. Exit-code verification

| Invocation | Expected | Observed |
|---|---|---|
| default self-scan | 0 (all findings acknowledged) | 0 |
| `--fail-on-incomplete` | 4 (3 gate checks skipped) | 4 |
| external tools on PATH | 4 (dependencies ERROR) | 4 |
| `--fail-on none` | 0 (gate disabled) | 0 |
| real-risk control project | 1 (3 CRITICAL) | 1 (built-in, gitleaks, installed wheel CLI, installed sdist CLI) |
| Git Diff on fixture repo | 1 (2 CRITICAL, no baseline there) | 1 |
| installed CLI, clean project | 0 | 0 |

Precedence and meanings (0/1/2/3/4/5) were unchanged this round.

## 9. Privacy verification

- Default self-scan JSON: `project_path = <redacted-project-path>`; no `D:`,
  no `C:\Users`, no home path in any string field.
- `--include-path` run: absolute path present **only** as the explicit opt-out.
- Wheel/sdist binary scan: 0 AWS/GitHub/Slack/OpenAI/Google/private-key shapes.
  The single `C:\Users\` match in sdist is the documentation example
  `C:\Users\<name>` in `docs/schema.md`, explaining redaction — not a leaked
  local path. No workspace-root or user-home literal in either file.

## 10. wheel / sdist inspection

| Check | Result |
|---|---|
| Complete Apache-2.0 LICENSE | wheel: `licenses/LICENSE`, 11,358 B; sdist: `LICENSE`; METADATA `License-Expression: Apache-2.0` |
| README correct and present | both packages |
| User docs obtainable | sdist: 16 files in `docs/user-guide/` (15 guides + index, including the new `15-baseline.md`), plus risk-rules/schema/architecture/third-party/sample-report |
| FINAL audit docs mixed in | **none** (`FINAL-SELF-SCAN-AUDIT.md` explicitly excluded) |
| Launch/marketing docs mixed in | none (`prune docs/launch`) |
| Baseline file mixed in | none (`exclude .openproof-baseline.json`) |
| tests/fixtures / caches / venv mixed in | none |
| Absolute local paths / real secrets | none (§9) |
| Unrelated project files | none — 22 wheel files, 56 sdist files, all accounted for |
| Version uniform | 0.1.0rc1 across code, metadata, artifacts |
| Dependencies accurate | no required runtime deps; `dev` extras only (`pytest>=7`, `ruff>=0.4`, `build>=1`); `requires-python >=3.9` is a declaration, only 3.13 verified |
| Clean install — wheel | `pip install --no-index --find-links dist openproof==0.1.0rc1` succeeded; `openproof --version` = `0.1.0rc1` |
| Clean install — sdist | offline build via local setuptools 84.2.1 + wheel 0.48.0; installed; `openproof --version` = `0.1.0rc1` |
| CLI actually run from installed packages | both: real-risk project → exit 1 / 3 CRITICAL; clean project → exit 0 |

## 11. Remaining risks / limitations

1. **Coverage of a self-scan is 25%.** Only `secrets` executes without external
   tools; static/dependency/tests are SKIPPED. With gitleaks on PATH,
   `dependencies` ERRORs. A green self-scan is not a full safety certificate.
2. **osv-scanner needs network.** In this environment it failed; dependency
   audit could not be validated end-to-end against live advisory data.
3. **Platforms:** only Windows 11 + CPython 3.13 tested. Linux/macOS and Python
   3.9–3.12 unverified.
4. **eslint** implemented but never run against a real project; **ruff** module
   import failed locally (rules are unit-tested via mocks only).
5. **Baseline is trusted config.** A project can write its own baseline to
   acknowledge its own secrets; review baseline changes in code review. The
   precise path+line-hash scoping and mandatory recorded reasons limit accidents,
   not deliberate abuse.
6. **Two-file reports are not one atomic transaction** (documented; exit 5
   covers write failure).
7. **No third-party security audit** exists. All audits in `docs/` are internal.
8. **GitHub Actions YAML** parses but has never executed online.
9. **Build is not byte-reproducible** across toolchains/versions; hashes are
   for these exact artifacts only.
10. **Severity inconsistency** between built-in and gitleaks for placeholder
    values remains by design (not changed to force a PASS).
11. The `fixtures/sample-project` git repo contains synthetic secrets; if a
    user runs OpenProof on that copied fixture without its baseline, CRITICAL
    findings are expected and correct (observed in run 3).

## 12. Release recommendation

**B — 有条件进入公开发布流程 (conditionally proceed to public release).**

Evidence for proceeding: fake credentials are handled by a precise, opt-in,
project-local, fully recorded exception (§5); real keys in ordinary Python /
JS / Go files outside `tests/` remain CRITICAL with exit 1 under both detectors
and both installed CLIs (§6); no existing test was weakened and all 225 tests
pass (§7); exit codes and privacy behave as documented (§8–9); wheel and sdist
install and run cleanly with correct license, docs, version and zero leaked
secrets or paths (§10); public copy contains explicit "not a guarantee / does
not detect all vulnerabilities / not a replacement for human audit" language.

Why conditional rather than unconditional: the remaining risks in §11 are
real, especially 25% self-scan coverage, unverified platforms/Python versions,
eslint, networked dependency audit, and a baseline mechanism that depends on
project-review discipline. None is a release blocker, but they must be stated
in the release notes and the README's limitations section (they already are).

**Not performed and still requiring explicit user authorization:** creating a
GitHub repository, pushing, tagging, creating a Release, uploading to PyPI,
publishing community announcements, and any paid action. This audit ends here
and waits for user review.
