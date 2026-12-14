# OpenProof — Public Release Checklist (0.1.0-rc1)

> **Superseded twice, kept as history.** This document records the build made
> *before* the CI gate existed: findings did not affect the exit code, and the
> hashes in §1 belong to that archive.
>
> Two later rounds changed the shipped code again:
> `docs/FINAL-EXIT-CODE-REVIEW.md` (exit codes `0`–`4`, `--fail-on`) and
> `docs/FINAL-REPORT-WRITE-REVIEW.md` (staged report writes, exit `5`).
> **Those two documents, not this one, describe the current build.** The
> checks below still hold and were re-run in each round; only the hashes and
> the exit-code table are out of date here.

**Version:** `0.1.0-rc1` (PEP 440 `0.1.0rc1`)
**Date:** 2026-12-10
**Pass type:** final independent pre-release verification (no new features)
**Reviewer role:** release auditor — every command below was executed against the
**installed wheel in a clean virtualenv**, never against the source tree.
**Scope of operations:** local only. No GitHub repo, no push, no PR, no PyPI
upload, no release, no cost. Historical audit reports were kept.

**Verdict: A — ready for public-release preparation, with the conditions in §9.**
Four defects were found in this pass; all four are fixed, with regression tests
that fail on the old behaviour and pass on the new one.

Raw evidence for every command quoted below: `evidence.log`, produced by
`collect_evidence.py` against the clean-room venv. Both live in the throwaway
test directory outside this repository (they contain local paths, so they are
deliberately not shipped or committed).

---

## 1. What changed in this pass

The dry run (clean-room install → scan ordinary projects) found four real
defects that the source-tree test suite could not see, because the fixtures were
already shaped like the code expected.

| # | Severity | Defect (reproduced before fixing) | Fix | Regression test |
|---|---|---|---|---|
| N1 | **HIGH** | A whole-project scan never opened `.env`: `discover_source_files()` dropped every dotfile and every file whose language is `unknown`. `Secret Detection` returned **PASS** on a project whose `.env` contained a Stripe key and a DB password. | Credential files (`.env`, `.env.*`, `.npmrc`, `.pypirc`, `.netrc`, `.git-credentials`, `id_rsa*`, `*.pem/.key/.pfx/.p12/.jks/.keystore/.ppk`) are discovered and secret-scanned in fallback mode. | `test_env_is_discovered_in_fallback_scan`, `test_key_material_and_npmrc_are_discovered`, `test_run_scan_flags_secret_in_env_of_non_git_project` |
| N2 | MEDIUM | Even with `.env` in scope, the built-in detector only matched *quoted* assignments, so the standard dotenv form `SECRET_KEY=value` produced no finding. | New dotenv rule, scoped to credential files only (ordinary source keeps the stricter quoted rule, so `password = get_password()` is still not flagged). Reported as `MEDIUM` / `possible`. | `test_unquoted_dotenv_secret_is_reported`, `test_placeholders_and_indirections_are_not_reported`, `test_ordinary_source_assignment_is_not_reported`, `test_no_duplicate_finding_when_pattern_rule_already_matched` |
| N3 | MEDIUM | npm returns `ENOLOCK` for a lockfile it cannot *parse* too. OpenProof reported `SKIPPED` — "requires a package-lock.json" — while the file existed. A real error was hidden behind a skip. | Status now follows the filesystem: no lockfile → `SKIPPED`; lockfile present but unreadable → `ERROR` with the real reason. | `test_unreadable_lockfile_is_error_not_skipped`, `test_missing_lockfile_stays_skipped` |
| N4 | LOW | First-run wording misled new users: `0 changed files; fallback to 3 project source file(s)` (reads like a broken check), `No secrets detected in 3 **changed** file(s)` when there is no git at all, `Install/enable the tool` recommended for a project with **no** manifest, merged audit summary `1 auditor(s): ERROR; 0 finding(s)` with no reason, and the closing `Report generated:` lines printed absolute paths in an otherwise path-private tool. | Summaries lead with the reason; recommendations name the tool to install (or say "Nothing to audit"); merged summaries surface the blocker; report paths print relative to the CWD. | `test_non_git_summary_explains_the_fallback`, `test_secret_summary_says_scanned_not_changed`, `test_no_manifest_does_not_tell_user_to_install_a_tool`, `test_missing_tool_recommendation_names_the_tool`, `test_error_summary` group, `test_path_under_cwd_is_shown_relative` |

Documentation changes (no behavioural effect):

- `README.md` — separate install paths for wheel / sdist / source checkout;
  new **Reading the result** table (`PASS/WARNING/FAIL/SKIPPED/ERROR/UNKNOWN`)
  and an **Exit codes** section that states plainly that findings do **not**
  change the exit code in `0.1.0-rc1` (with a JSON-based CI gate example);
  credential-file behaviour; honest runtime claim (Windows + CPython 3.13 only).
- `CHANGELOG.md` — the four fixes above.
- `ROADMAP.md` — 111 → 118 tests, clean-room install item.
- `docs/FINAL-PRE-RELEASE-REVIEW.md` — banner noting its 98-test counts are
  superseded by this document.
- `docs/INDEPENDENT-AUDIT.md`, `docs/RELEASE-CANDIDATE-AUDIT.md`,
  `docs/FINAL-PRE-RELEASE-REVIEW.md` — machine-specific absolute paths
  (`D:\…\openproof\`, `D:\Go\bin\go`, an unrelated project path) replaced with
  `<project-root>`, `<go-install>`, `<external-project-path>`. Evidence text is
  unchanged; these docs ship inside the sdist, so the paths would have leaked.

---

## 2. Clean-room install test (new user simulation)

Isolation: a fresh `venv` in a separate directory, no source tree on
`sys.path`, no `PYTHONPATH`, offline install (`--no-index`).

| Step | Command | Exit | Result |
|---|---|---|---|
| create env | `python -m venv .venv-ship` | 0 | CPython 3.13.14 |
| install wheel | `pip install --no-index --no-deps --no-cache-dir dist/openproof-0.1.0rc1-py3-none-any.whl` | 0 | `Successfully installed openproof-0.1.0rc1` |
| entry point installed | `ls .venv-ship/Scripts` | — | `openproof.exe` present |
| version | `openproof --version` | 0 | `openproof 0.1.0rc1` |
| module fallback | `python -m openproof.cli --version` | 0 | `openproof 0.1.0rc1` |
| top-level help | `openproof --help` | 0 | lists `scan`, `--version` |
| subcommand help | `openproof scan --help` | 0 | all flags documented, `--no-path` marked deprecated |
| no arguments | `openproof` | 0 | prints help (not a usage error) |

The wheel has **zero runtime dependencies**, so the install works with no
network and no build toolchain. The sdist was verified separately (§7.3).

---

## 3. CLI behaviour and exit codes (installed copy)

| Command | Exit | Observed |
|---|---|---|
| `openproof scan demo-app --output ship-demo` | 0 | 5-line summary + both reports written |
| `openproof scan secret-demo --output ship-secret` | 0 | `Secret Detection FAIL`, risk `CRITICAL` |
| `openproof scan secret-demo-git --format json --no-report` | 0 | JSON on stdout, `project_path` redacted |
| `openproof scan demo-app --output ship-include --include-path` | 0 | absolute path retained (explicit opt-out) |
| `openproof scan ./does-not-exist` | **2** | `error: path not found: …` |
| `openproof scan demo-app --output not-a-dir.txt` | **2** | `error: output path is not a directory: …` |
| `openproof scan demo-app --no-path --no-report` | 0 | deprecation warning on stderr, scan proceeds |
| `openproof` (no args) | 0 | help |

Terminal output of the plain-project scan (verbatim):

```text
OpenProof Security & Quality Scanner
============================================
[1/5] Git Changes Analysis     SKIPPED  — Not a git repository; scanned all 3 source file(s) instead
[2/5] Secret Detection         PASS  — No secrets detected in 3 scanned file(s)
[3/5] Static Analysis          SKIPPED  — No static analysis tool available for changed languages
[4/5] Dependency Audit         SKIPPED  — No recognized dependency manifest found
[5/5] Automated Tests          SKIPPED  — Python project but pytest unavailable

Final Risk Level: UNKNOWN
Check Coverage:   1/4 (25.0%)
Not executed:     static, dependencies, tests

Report generated:
  - ship-demo/openproof-report.md
  - ship-demo/openproof-report.json
```

Note the honest result: a bare machine gets `UNKNOWN`, not `LOW`. That is the
documented contract (`SKIPPED` is never a pass and never counts as coverage).

---

## 4. Report generation

Both files are produced for every scan (unless `--no-report`):

| File | Size (plain project / secret project) | Content |
|---|---|---|
| `openproof-report.md` | 4,386 B / 5,784 B | 13 sections: project, scan time, git, tools+versions, secrets, static, dependencies, tests, risk, coverage, issues & locations, recommendations, incomplete checks |
| `openproof-report.json` | 6,088 B / 8,064 B | same data, `schema_version: "1.0"`, keys unchanged from 0.1.0-rc1 |

JSON top-level keys (parsed from the installed CLI):
`checks`, `git`, `project_path`, `recommendations`, `risk`, `scan_time`,
`schema_version`, `tool`, `tool_version`. No field was removed or renamed by
the privacy layer; only string values differ.

Failure paths verified in the same run: `--output` pointing at a file refuses
*before* scanning (exit 2, no partial files); a corrupt `package-lock.json`
produces `Dependency Audit ERROR` (never `PASS`), and the summary states why:

```text
[4/5] Dependency Audit         ERROR  — npm found a lockfile it could not read (invalid or unsupported format); Node dependencies not audited
```

---

## 5. Privacy verification

Probe: every `.md` / `.json` / stdout payload produced in this session was
regex-scanned for Windows drive paths, `/home/…` and `/Users/…`.

| Artifact | Absolute-path hits |
|---|---|
| `ship-demo/openproof-report.md` / `.json` (default) | **0** / **0** |
| `ship-secret/openproof-report.md` / `.json` (default) | **0** / **0** |
| `--format json` stdout (default) | **0** |
| `--include-path` report / stdout | exactly 1 (the project path, as requested) |

```text
project_path      = <redacted-project-path>
repo_root         = <redacted-project-path>
include project_path = <local-temp>\openproof-rc1-public-test\demo-app
is absolute          = True
```

Redaction covers `project_path`, `git.repo_root`, git file paths, tool
stdout/stderr in `detail`, finding `file`/`message`/`evidence`, `metrics`, risk
reasons and recommendations — not just one field. `schema_version` and all field
names are unchanged; `--no-path` is still accepted as a deprecated no-op.

Secret material in the reports (same probe):

```text
raw secret AKIAIOSFODNN7EXAMP... present = False
raw secret ghp_1234567890abcd... present = False
raw secret sk_test_51H8xQeKZv... present = False
raw secret hunter2-not-a-real... present = False
```

Evidence strings keep only `AKIA…LE (len=20)`-style fragments.

The sdist itself was scanned for machine identifiers: no personal username, no
user-home path, no drive-letter path. Two benign strings remain: the generic
placeholder `C:\Users\<name>` in `docs/schema.md`, and one redaction proof
(`<redacted-home>\.workbuddy\…`) in the historical audit document.

---

## 6. Security checks

| Check | Method | Result |
|---|---|---|
| Dangerous command execution | grep the **installed** package for `shell=True`, `os.system`, `os.popen`, `eval(`, `exec(`, `pickle`, `__import__` | **none**; every `subprocess` call passes an argv list |
| Secret detection actually works | fake AWS / GitHub / Stripe / DB creds in `config.py` + `.env` | 4 findings (`2 high/critical`, `2 medium/low`), risk `CRITICAL` |
| Real detector integration | gitleaks 8.18.4 on the same project | 3 findings, including `.env:1` Stripe token (proves the N1 fix under the real tool) |
| npm lifecycle hook bypass | `pretest` that writes a marker file | `Automated Tests SKIPPED — Test script skipped by safety policy`; detail names `pretest`; **marker file never created** |
| ERROR never reported as PASS | corrupt `package-lock.json` | `ERROR`, overall `UNKNOWN`, 0 coverage credit |
| Empty scope never PASS | no git repo, no source files | `SKIPPED` |
| Path leakage in reports | §5 probes | 0 hits by default |
| Username / home leakage | §5 probes | 0 hits |
| Tool-version echo | tools table | shows `gitleaks version is set by build process` — that is the binary's own stdout, not a leak |

---

## 7. Release artifacts

Built with `setuptools.build_meta` from the final tree; `dist/` was rebuilt
after the last change, so these hashes correspond to the code that passed the
suite below.

### 7.1 Identity

| Field | wheel | sdist |
|---|---|---|
| File | `openproof-0.1.0rc1-py3-none-any.whl` | `openproof-0.1.0rc1.tar.gz` |
| Size | **54,910 bytes** | **83,852 bytes** |
| SHA-256 | `cb4a1ed7d20e9126dbae7d8f2ab22dae58fa57d30e7ecf40342576408ceb8b6c` | `b78a76914980b077c29a422377c90f920b0708d73c70e4734a1b31cfa361f6da` |
| Files inside | 19 | 36 |
| Version (METADATA) | `0.1.0rc1` | `0.1.0rc1` |
| License | `License-Expression: Apache-2.0`, `License-File: LICENSE` | `LICENSE` at archive root |
| Requires-Python | `>=3.9` (only 3.13 executed — see §9) | same |

### 7.2 Wheel contents (19)

`openproof/{__init__,cli,dependency_scanner,git_analyzer,models,privacy,report_generator,risk_engine,scanner,secrets_scanner,static_analyzer,test_runner,utils}.py`
+ `dist-info/{METADATA,RECORD,WHEEL,entry_points.txt,top_level.txt,licenses/LICENSE}`.

No tests, fixtures, docs, logs, `__pycache__`, `.env`, keys or local paths.

### 7.3 sdist contents (36)

`openproof/*.py` (13), `docs/*.md` (8), `LICENSE`, `README.md`, `CHANGELOG.md`,
`ROADMAP.md`, `LICENSE-DECISION.md`, `MANIFEST.in`, `pyproject.toml`,
`PKG-INFO`, plus setuptools build metadata (`openproof.egg-info/*`,
`setup.cfg` — the latter contains only `[egg_info]`). No `.deps`, `.tools`,
`.tmp-integration`, `audit-real-scan`, `reports`, `fixtures`, `tests`, logs,
`.pyc` or credential files.

Deliberate exclusion: `tests/` and `fixtures/` contain *synthetic* credentials
(fake AWS keys / GitHub tokens). Shipping them would hand a ready-made
false-positive to anyone running a secret scanner over the archive.

This checklist itself is written **after** the archives were built (it quotes
their hashes), so it is not inside them — it is the record of the build, not
part of the build.

**sdist install verified** (it must build on the user's machine):

```text
python -m venv .venv-sdist2
pip install --no-index --no-deps --no-build-isolation --no-cache-dir dist/openproof-0.1.0rc1.tar.gz
→ Successfully built openproof / Successfully installed openproof-0.1.0rc1   (exit 0)
openproof --version → openproof 0.1.0rc1
```

(`--no-build-isolation` only because this machine is offline; a normal user
runs plain `pip install` and pip fetches `setuptools>=77` itself.)

### 7.4 Installed CLI

`openproof --version`, `--help`, `scan --help`, `scan <project>`,
`--format json`, `--include-path`, `--no-path`, and the two error paths were all
executed from the installed wheel (§3). No import from the source tree was used
for any recorded result.

---

## 8. Test results

### 8.1 Suite

| Run | Command | Result |
|---|---|---|
| stdlib runner, no external tools | `python -m unittest discover -s tests` | **Ran 118 tests — OK** (29.2 s) |
| pytest, no external tools | `python -m pytest tests -q` | **118 passed, 32 subtests passed** |
| stdlib runner, full toolchain on PATH | same | **Ran 118 tests — OK** (136.4 s) |
| pytest, full toolchain | same | **118 passed, 32 subtests passed** (133.1 s) |

Composition: 63 pre-existing + 35 from the previous release-readiness pass +
**20 new** in `tests/test_public_release_checks.py`. No test was deleted,
skipped, weakened or mocked to a fake PASS; tests that depend on the built-in
detector patch `find_tool` so they behave identically whether or not gitleaks is
installed.

Status vocabulary used honestly: no `SKIPPED` is reported as a pass, and the
run prints real exit codes (0 / 1) rather than fabricated output.

### 8.2 Historical defects B01–B13 → regression tests

All 13 still have a dedicated test, and all of them pass in the 118-test run.

| ID | Defect | Regression test |
|---|---|---|
| B01 | gitleaks non-JSON output silently `PASS` | `test_gitleaks_non_json_output_is_error_not_pass` |
| B02 | `git status` failure ignored | `test_git_status_failure_is_not_silently_ignored` |
| B03 | own reports re-scanned as source | `test_own_report_files_not_scanned_as_source`, `test_second_scan_does_not_include_previous_report` |
| B04 | one secret, two findings | `test_deduplicate_same_secret_detected_by_multiple_patterns` |
| B05 | redacted evidence leaked secret edges | `test_long_secret_evidence_reveals_no_contiguous_segment` |
| B06 | one tool's `ERROR` masked by another's findings | `test_error_from_one_tool_not_masked_by_another_tools_findings` |
| B07 | only first manifest family audited | `test_multiple_manifests_all_audited` |
| B08 | raw test output leaked full secret | `test_failure_findings_redact_secrets` |
| B09 | npm allowlist bypass (`node -e …`) | `test_destructive_node_eval_script_rejected`, `test_arbitrary_node_script_rejected` |
| B10 | documentation placeholder reported as secret | `test_placeholder_assignment_not_a_finding` |
| B11 | staged new file classified `modified` | `test_staged_new_file_is_added_not_modified` |
| B12 | deleted/renamed change types | `test_deleted_file_reported_as_deleted_not_modified`, `test_renamed_file_detected` |
| B13 | raw tool stdout carried secrets into reports | `test_github_token_in_a_finding_never_reaches_the_report`, `test_bandit_hardcoded_password_message_is_redacted_at_source`, `test_cli_json_stdout_has_no_echoed_secret` |

### 8.3 External tools, actually executed

| Tool | Version | Where it ran |
|---|---|---|
| `git` | 2.55.0.windows.3 | real repo, unicode + spaced paths, staged/renamed/deleted |
| `gitleaks` | 8.18.4 (local build string) | real binary, found `.env` Stripe token + 2 more |
| `osv-scanner` | 2.1.0 | real Go module, 73 advisories, `FAIL` not `PASS` |
| `pytest` | 9.2.0 | real pass and real fail |
| `ruff` | 0.17.6 | real findings on the fixture |
| `bandit` | 1.9.4 | real findings, message redaction verified |
| `pip-audit` | 2.10.1 | real advisory lookup |
| `npm audit`, `go vet`, `go test` | npm 10.9.9 / go 1.25.5 | real registry and module |
| `eslint` | — | **NOT TESTED** (no binary/config) |

---

## 9. Known limitations and residual risk

1. **`eslint` never executed.** Implemented and unit-tested only; state is
   `SKIPPED` when no project config exists. Stated in the README.
2. **`osv-scanner` runs with `--no-resolve`.** Transitive dependencies are not
   resolved; only packages in the scanned lockfile are checked. Real coverage
   gap, printed in every dependency detail.
3. **Windows-only execution.** Verified on Windows 11 + CPython 3.13.14. macOS,
   Linux and Python 3.9–3.12 are declared (`requires-python >=3.9`) but not
   executed for this RC.
4. **Archives are not reproducible.** Two builds of the same tree differ
   byte-wise (zip/gzip timestamps); sizes are stable. Do not treat a rebuilt
   hash as a tampering signal — pin the published hash.
5. **Findings do not change the exit code** (`0` even for `CRITICAL`). Documented
   in README §Exit codes with a JSON-based CI gate recipe. Changing it would be
   a behavioural feature, out of scope for this pass.
6. **The built-in secret detector is a heuristic.** Dotenv findings are `MEDIUM`
   / `possible` by construction; unusual formats are still missed. gitleaks
   remains recommended for production.
7. **No third-party security audit, no CI, no fuzzing.** This document is a
   self-review against real execution, not an external certification.
8. **`tests/` and `fixtures/` are excluded from the sdist** — intentional, but
   it means users who want to run the suite must use the source repository.

---

## 10. Recommendation

**A — ready for public-release preparation.**

- Install, help, version, scan, both report formats, privacy default, privacy
  opt-out, error paths and deprecation path were all executed from the
  installed artifacts with recorded exit codes (§2–§4).
- 118/118 tests pass under two runners and two environments, including all 13
  historical defects (§8).
- The four defects found in this pass are fixed, each with a test that fails on
  the previous behaviour.
- Artifacts contain no local paths, no credentials, no test fixtures; the wheel
  carries `Apache-2.0` metadata and the full LICENSE (§7).
- No secrets or absolute paths appear in any default report (§5).

Conditions attached to the rating (unchanged from the previous review, plus one
new): resolve or explicitly accept §9 items 1–3 before calling the release
"generally available"; the release notes should repeat the exit-code behaviour
so CI users are not surprised.

Nothing was published, pushed, tagged or uploaded. Awaiting the owner's review
and explicit go-ahead before any repository, tag or PyPI step.

---

## 附：中文摘要

本轮为发布前最后复核，全部操作在独立虚拟环境中针对**已安装的 wheel** 完成。

- **新发现并修复 4 个缺陷**：① 非 git 项目整目录扫描会跳过 `.env` 等凭据文件，
  密钥检查可能在没读关键文件的情况下报 PASS（修复后已验证能检出）；② 内置正则
  只认带引号的赋值，`.env` 的 `KEY=value` 查不出（新增仅作用于凭据文件的 dotenv
  规则，普通源码不误报）；③ npm 返回 `ENOLOCK` 时把"锁文件存在但读不了"误判为
  SKIPPED（现为 ERROR 并说明原因）；④ 多处新手误导性文案（"0 changed files"、
  "安装工具"用在没有清单的项目、ERROR 摘要无原因、终端回显绝对路径）。
- **测试**：118 项全部通过（unittest 与 pytest，无外部工具与全工具链两种环境），
  13 个历史缺陷 B01–B13 均有对应回归测试。
- **隐私**：默认报告与 stdout 绝对路径命中数为 0；`--include-path` 才输出真实路径。
- **安全**：安装包内无 `shell=True`/`eval`/`os.system`；bandit 与 gitleaks 回显的
  密钥均被脱敏；npm `pretest` 钩子实机未执行（标记文件未生成）；损坏锁文件判 ERROR。
- **产物**：wheel 54,910 B（19 文件）、sdist 83,852 B（36 文件），含 Apache-2.0
  元数据与 LICENSE，无测试/凭据/本机路径；sdist 可离线安装运行。
- **评级 A（附条件）**：未测 eslint、osv `--no-resolve` 不覆盖传递依赖、仅
  Windows + Python 3.13 实机验证。未创建仓库、未 push、未发布，等待你审核。
