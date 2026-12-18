# Changelog / 更新日志

[English](#changelog-english) | [简体中文](#changelog-简体中文)

<a id="changelog-english"></a>

All notable changes to OpenProof are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[PEP 440](https://peps.python.org/pep-0440/) versions.

## [Unreleased]

### Added

- **30-second information layer on every page.** A reusable `CapabilityExplainer`
  is mounted once by `AppShell` and driven by the shared nav table: each of the
  18 pages shows a one-line positioning, three real actions, and a colour-coded
  data-source label (`Live scan` / `Local sample` / `Design preview`) with a
  hover note naming the real endpoint or the reason it is a sample. Copy lives
  only in `locales/{en,zh-CN}.json` under `capability.pages`; the component adds
  no data and changes no page logic. Added a module-map page reusing the static
  SVG generated from real source modules, with nav-table-driven links to every
  capability. Context is now explicitly a design preview (moved to a Labs /
  Roadmap group, banner + DEMO chip); demo chips explain themselves. Zero new
  dependencies: React + plain CSS/SVG only.
- **Community trust infrastructure.** Contributor and security documentation
  plus GitHub issue forms, all repository-local and non-functional. Split the
  combined English/Chinese `CONTRIBUTING.md` into `CONTRIBUTING.md` and
  `CONTRIBUTING-zh.md` (setup, `python -m pytest tests -q` as the canonical
  runner with a note that bare root-level `pytest` mis-collects deliberately
  failing `fixtures/`, Conventional-Commit style, PR flow, review boundaries,
  a real-scan self-check) and likewise split `SECURITY.md` into `SECURITY.md`
  and `SECURITY-zh.md` (local tool with no server, report scope including scan
  logic / redaction leaks / path traversal / MCP protocol handling, private
  vulnerability reporting, honest no-SLA statement, "never paste a real
  secret"). Added GitHub issue forms `bug_report.yml`, `feature_request.yml`,
  `good_first_issue.yml` (claim-by-comment, no automatic assignment) and
  `config.yml` contact links. Added honest comparison matrices
  `docs/research/COMPARISON.md` / `COMPARISON-zh.md` (gitleaks, detect-secrets,
  TruffleHog; only publicly verifiable facts, unverifiable items marked
  "Not verified", no benchmark numbers, acknowledged gaps) and an 8-item
  `docs/community/GOOD-FIRST-ISSUES.md` candidate list explicitly stating the
  items are not yet real GitHub issues. No functional code, schema, exit code,
  dependency or protected-kernel change; no GitHub issue/label/milestone was
  created.
- **MCP server (stdio).** New independent entry point `python -m
  openproof.mcp_server` speaks newline-delimited JSON-RPC 2.0 (`initialize`,
  `notifications/initialized`, `ping`, `tools/list`, `tools/call`) with a single
  central `protocolVersion` constant and truthful capabilities. Six tools —
  `openproof_scan`, `openproof_explain`, `openproof_sarif`, `openproof_batch`,
  `openproof_history_record`, `openproof_history_aggregate` — call the same
  module-level functions as the CLI (no subprocess, no MCP SDK, pure stdlib,
  `dependencies=[]` unchanged). Protocol frames are ASCII-safe on stdout,
  diagnostics go to stderr, and the entry point never runs the CLI's
  `_ensure_utf8_output()`. Every result reuses the CLI redaction chain; the only
  write is the explicit local history-record tool; no network or upload.
  New `openproof/mcp_protocol.py`, `openproof/mcp_server.py` and
  `tests/test_mcp_server.py` (25 real stdio/unit tests); bilingual README, CLI
  reference, guide 22, adoption register §20 and WorkBuddy/Claude/Cursor config
  snippets included. Protected kernel and all existing schemas/exit codes are
  unchanged.
- **Multi-language & configuration credential rules.** The built-in detector
  now also recognises real credentials in `.env`, YAML/JSON/TOML/INI/properties
  config, CI variable files and hardcoded assignments across common languages.
  New high-confidence token rules: `stripe_live_key`, `anthropic_api_key`,
  `npm_access_token`, `gitlab_pat`, `sendgrid_api_key`, `google_oauth_token`.
  New heuristic assignment rules: `config_credential_assignment`,
  `code_hardcoded_secret` (always `MEDIUM/possible`). False-positive control is
  the design focus: placeholder/example/template values are dropped or
  downgraded, test/fixture paths lose one severity grade, and a Shannon-entropy
  floor plus sequence checks reject filler — so the default `critical` gate is
  never raised by a heuristic. All rules are stdlib-only, independently written
  (no copied rule pack), additive, and resolved by `explain` and SARIF rule ids.
  New `openproof/multilang_rules.py` and `tests/test_multilang_rules.py` (37
  real-fixture tests); bilingual README, CLI reference, guide 21 and adoption
  register §19 included. Every existing rule, output schema and exit code is
  unchanged.
- **Local history and trends.** New explicit `openproof history record|aggregate|clear`
  commands turn existing real scan/batch/explain JSON into redacted local JSONL
  records (`openproof.history/1.0`) and a deterministic, timestamp-free
  `openproof.trends/1.0` aggregate. Writes are staged and atomic; corrupt lines
  are skipped and counted; empty history yields honest empty arrays. `scan` and
  `batch` never write history by default. A Trends page was added to the
  existing React/Vite workbench and `nav.ts` (no new npm package): timeline,
  severity distribution, rule frequency and target comparison from the local
  aggregate only, loaded via an explicit file picker or same-origin `?data=`
  path; no external request and no upload. New `openproof/history.py`,
  `tests/test_history.py` (10 real-fixture tests) and `web/tests/e2e/trends.mjs`
  (8 browser checks, no console errors); bilingual README, CLI reference and
  guide 20 included. All existing output schemas and exit codes are unchanged.
- **Batch scanning (`openproof batch`).** One invocation scans multiple
  explicit local projects and emits one deterministic, privacy-preserving
  summary. Targets come from positional paths or a UTF-8 `--targets` manifest;
  `--workers` is bounded to `1..8`, `--timeout` is per target, and results are
  identical for sequential and parallel execution. Each target is isolated:
  invalid paths, permission errors and timeouts are recorded with an
  `error_type` instead of becoming a fake PASS, and never suppress other
  targets. `--format text|json|explain|sarif` reuses the existing redaction and
  SARIF/explain mappings; every finding is tagged with a redacted target id,
  label and one-way fingerprint (`path_disclosure: false`). New versioned
  schema `openproof.batch/1.0`. Batch exit codes: `0` all clean, `1` blocking
  finding, `4` incomplete/error target, `3` scan failure, `2` usage error;
  a blocking finding outranks an incomplete target. New `openproof/batch.py`
  (stdlib only) and `tests/test_batch.py` (16 real-fixture tests / 10 subtests:
  aggregation, failure isolation, concurrency==sequential, worker cap,
  redaction, output file, manifest determinism, and zero regression for
  single-repo `scan`/hook/SARIF/baseline/PR-mode/explain). Bilingual README,
  CLI reference, new guide 19 and register §17 included; the single-repo
  `scan` path, all output schemas and all exit codes are unchanged.

- **Result explainability (`--format explain`).** `openproof scan .
  --format explain --no-report` prints a versioned, machine-readable
  `openproof.explain/1.0` JSON document on stdout while the gate line stays on
  stderr, exactly as with `--format json`. Each entry is derived from a REAL
  finding: rule id/category and source (built-in regex, gitleaks parity table,
  static analyzer, dependency advisory or test runner), severity with an honest
  `basis`, redacted evidence, recorded file/line with `has_position`, verification
  steps, and suppression paths that actually apply (project-local baseline for
  secrets only, `--since` scope narrowing). No severity, location or fix is
  invented; text is sanitized again even with `--include-path`. Existing `text`,
  `json`, `pr-comment` outputs, JSON/SARIF schemas and every exit code are
  unchanged. Added `openproof/explain.py` (stdlib only) and
  `tests/test_explain.py` (6 real-fixture tests: multi-rule/multi-severity,
  redaction, no invented position, accurate suppression, zero regression of
  existing formats, and hook/SARIF/baseline/PR-mode integration). README (EN/ZH),
  CLI reference (EN/ZH) and new guide 18 (EN/ZH) are in sync. No external code
  or idea was reused — see adoption register §16.

- **Agent verification hook (`install-hook` / `hook`).** `openproof
  install-hook` is an explicit, idempotent, reversible opt-in: it writes only a
  managed `pre-commit` script when no hook exists, refuses to overwrite or
  delete a foreign hook, and `--uninstall` removes only files carrying
  OpenProof's markers. Scans never touch `.git`. The generated script calls
  `openproof hook`, which delegates to the existing `scan . --since HEAD
  --format pr-comment --no-report` path — changed-file discovery, the
  sub-directory rebase fix, redaction and exit codes are the same code, not a
  second implementation. A finding at or above `--fail-on` (`critical` by
  default) exits non-zero and git rejects the commit; a clean change exits `0`.
  Initial commits (no `HEAD`) scan the full tree. Added `openproof/agent_hook.py`
  (stdlib only) and `tests/test_agent_hook.py` (12 real-git-fixture tests:
  block/allow, redaction, non-UTF-8 console, idempotent install, reversible
  uninstall, foreign-hook refusal, initial commit, out-of-scope findings, real
  `git commit` e2e and no-argument regression). README (EN/ZH), CLI reference
  (EN/ZH), new guide 17
  (EN/ZH) and the adoption register §15 document it. The hook idea is borrowed
  from pre-commit/pre-commit (MIT); no upstream source was copied.
- **SARIF 2.1.0 output (`openproof scan --sarif PATH`).** Writes the same real
  findings as the JSON report as a local SARIF 2.1.0 JSON file (no upload, no
  GitHub API calls, no new dependencies). Rule ids are
  de-duplicated with short descriptions; severities map honestly (`CRITICAL`/
  `HIGH` → `error`, `MEDIUM` → `warning`, `LOW`/`INFO` → `note`); findings
  without a real location omit `locations`; clean scans emit `results: []`;
  default path privacy applies (only `--include-path` writes absolute paths).
  The file is staged atomically with the existing report pipeline and a write
  failure exits `5` without leaving a partial file. Works together with
  `--no-report`. Added `tests/test_sarif.py` (16 tests) covering real fixture
  scans, JSON-report correspondence, privacy, clean scans, failure rollback
  and severity mapping. README (EN/ZH), CLI reference (EN/ZH) and the CI/CD
  guide document how to generate the file and hand it to GitHub code scanning
  yourself. ROADMAP v0.2.0 item 2 marked done.
- **Composite GitHub Action (`action.yml`).** Runs this repository's
  `run.py scan` with the runner's preinstalled Python 3.9+: no pip install, no
  downloads, no GitHub API calls and no uploads. Inputs `path` (`.`), `fail-on`
  (`critical`), `output` (`openproof-reports`), optional `sarif` and
  `include-path` (`false`); outputs `json-report`, `markdown-report`,
  `sarif-report` and the original CLI `exit-code`. Exit codes stay `0/1/2/3/4/5`
  and a findings gate failure fails the step (a missing Python maps to `3`).
  Paths are quoted through environment variables so directory names with spaces
  work. Added `.github/workflows/action-smoke.yml` which uses `./` on Ubuntu and
  Windows runners to verify a clean scan (`0`, empty SARIF), a real CRITICAL
  finding (`1`, matching SARIF result) and default path privacy (no absolute
  workspace path or secret literal in SARIF). README (EN/ZH) and the CI/CD guides
  (EN/ZH) document usage and the optional code-scanning handoff.
- **Signed baseline / new findings only (`--baseline` / `--since-baseline`).**
  `--baseline PATH` writes a local JSON snapshot of the current real findings;
  each row carries a stable SHA-256 `id` derived from the canonical rule, a
  safe relative path, line, severity and a digest of the exact source line, so
  no secret literal or local absolute path is stored by default. The document
  is sealed with a canonical SHA-256 checksum (integrity, not authentication);
  `--since-baseline PATH` verifies it before scanning, keeps matching IDs as
  `status: known` in report metrics and lets only genuinely new IDs reach the
  gate. Clean/no-new scans exit `0`; missing, malformed, unsupported-schema or
  tampered baselines fail closed with exit `5` and no reports. The flags are
  mutually exclusive and baseline writes reuse the staged atomic writer;
  `--include-path` is the only switch that adds an absolute file path, while
  IDs remain relative. Added `tests/test_signed_baseline.py` (11 real-fixture
  tests). README (EN/ZH), CLI reference (EN/ZH) and the adoption register §13
  document usage and attribution. Inspired by Yelp/detect-secrets
  (Apache-2.0) hash-based finding identity; no upstream source was copied.
- **PR mode (`--since SHA` / `--format pr-comment`).** `--since` obtains changed
  files with a read-only stdlib `git diff --name-only SHA` call, scans the git
  repository root (so repo-root-relative git paths are never joined onto a
  sub-directory root), and lets only findings in those files reach the gate.
  A positional sub-directory narrows the changed set but never becomes the scan
  root. The underlying sub-directory path bug is now fixed in the scanner
  itself (see Fixed below). No changed files exits `0` with a clear stderr notice; an invalid
  commit or non-git directory exits `2`. `--since` is mutually exclusive with
  `--base`, `--baseline` and `--since-baseline`; without it, behavior is
  unchanged. `--format pr-comment` renders the same real findings as compact
  Markdown (severity icon / rule / `file:line` / redacted message / gate
  verdict) or a non-empty `✅ no new findings.` comment. It reuses existing
  secret and path redaction even with `--include-path`, writes only to stdout
  or `--comment-output PATH`, and makes no GitHub API call, workflow or posted
  comment. Added `tests/test_pr_mode.py` (11 real-git-fixture tests, 3
  subtests). README (EN/ZH), CLI reference (EN/ZH), new PR mode guides (EN/ZH)
  and the adoption register §14 document usage and attribution. The
   diff → comment → fail-level structure borrows from reviewdog/reviewdog
   (MIT); no upstream source was copied.

### Fixed

- **CLI output no longer crashes on non-UTF-8 consoles.** Windows shells
  defaulting to cp1252 raised `UnicodeEncodeError` when a PR-style comment
  printed severity emoji, turning a real blocking verdict into a traceback.
  `main()` now reconfigures stdout/stderr to UTF-8 with replacement when the
  streams support it; StringIO used by tests is unaffected. Regression test in
  `tests/test_agent_hook.py` covers a cp1252-backed stream.
- **Scanning a git repository sub-directory silently missed real findings.**
  `git status` / `git diff` report paths relative to the work-tree top level
  even with `-C <subdir>`; the scanner joined those paths onto the sub-directory
  scan root a second time, so no bytes were read and the secrets check was
  `SKIPPED` with exit `0`. Changed paths are now rebased onto the scan root
  before any check reads them; file metadata is refreshed from the real
  location, and changed files outside the scan root are excluded explicitly
  with `git_changes.metrics.out_of_scope_changed_files` instead of being
  silently dropped. Whole-repository scans are byte-for-byte identical in
  path semantics, exit codes and schema; reported paths stay relative to the
  scan root, so default privacy and `--include-path` are unchanged. Added
  `tests/test_subdir_scan_regression.py` (6 real-git-fixture tests covering
  the original repro, nested paths with spaces, `--since`, `--baseline`,
  out-of-scope accounting and whole-repo invariance).

## [0.1.0rc1] - 2026-12-10

Release candidate. Local-first verification of AI-generated code: five checks
(git changes, secrets, static analysis, dependencies, tests), an explicit risk
engine and Markdown/JSON reports.

### Added

- **Baseline duplicate conflicts fail closed**: byte-identical duplicates are
  ignored with a warning, but the same match condition with a different
  `reason` — or the same file+line under different `rule` values (after alias
  canonicalization) — rejects the whole baseline (`baseline_status: conflict`,
  `baseline_conflict` in JSON/Markdown and on the terminal) and acknowledges
  nothing. There is no "first wins" tie-break. Added 6 regression tests.
  README §8.5 and guide 15 now state that `baseline_file_sha256` is a content
  fingerprint, **not** a digital signature, and spell out `--no-baseline`
  behavior in terminal/reports, risk accounting and exit codes.
- **Baseline safety hardening and Git Diff end-to-end verification**: baseline
  files now record their SHA-256 in both reports; duplicate entries are
  deterministic and warned; `baseline_status` distinguishes `not-present`,
  `active`, `invalid` and `disabled`; mixed-separator traversal is rejected on
  every platform and a POSIX backslash is no longer treated as a separator;
  `--no-baseline` disables all acknowledgements for high-assurance scans;
  raw/acknowledged/effective counts are explicit in terminal, JSON and
  Markdown output. Added `tests/test_baseline_security.py` (18 tests) and
  `tests/test_gitdiff_e2e.py` (16 tests using real isolated git repositories).
  Evidence: `docs/FINAL-BASELINE-GITDIFF-AUDIT.md`.
- **Project-local secret baseline** (`openproof/baseline.py`): an opt-in
  `.openproof-baseline.json` in the scanned project acknowledges known
  synthetic test credentials by exact path + SHA-256 of the source line +
  optional canonical rule + mandatory reason. Nothing is baked into the tool;
  acknowledged findings are recorded (not deleted) in
  `checks.secrets.metrics.acknowledged_findings` and in the Markdown report.
  Only the `secrets` check is affected. Added `tests/test_baseline.py` (22
  tests), `docs/user-guide/en/15-baseline.md` and README §8.5.
- **Exit-code contract and CI gate** (`openproof/exit_codes.py`): `0` ok,
  `1` blocking finding, `2` usage error, `3` scan failed, `4` audit could not
  confirm safety, `5` reports could not be written. Numbers are stable and
  documented in the README.
- `--fail-on {none,low,medium,high,critical}` (default `critical`) and
  `--fail-on-incomplete` CLI flags. `HIGH` and below block only when asked.
- `tests/test_exit_codes.py` (39 tests) and `docs/FINAL-EXIT-CODE-REVIEW.md`.
- **Staged, verified report writing** (`openproof/report_io.py`): each report is
  written to a temporary file in the target directory, flushed and `fsync`-ed,
  then moved onto the real name with `os.replace`. Both payloads are staged
  before either target is touched, and a failed second commit rolls the first
  one back. Temporary files are removed on every failure path.
- `tests/test_report_write.py` (40 tests) and
  `docs/FINAL-REPORT-WRITE-REVIEW.md`.
- **Apache License 2.0** (`LICENSE`, full official text) plus
  `docs/THIRD-PARTY.md` describing the licenses of the optional external tools.
- **Path privacy layer** (`openproof/privacy.py`): every string field of a
  report is sanitized, not just `project_path`.
- `--include-path` CLI flag and `include_path=` API argument to opt out of
  redaction.
- `CHANGELOG.md`, `MANIFEST.in` (explicit distribution contents), and a
  release-readiness test module (`tests/test_release_readiness.py`).
- **User documentation** (`docs/user-guide/`, 15 pages): installation, first
  scan, git/non-git scopes, per-language setup (Python, Node.js, Go), external
  tools, report format, risk rules, full CLI reference, CI/CD with a GitHub
  Actions workflow, privacy boundaries, and troubleshooting.
- `CONTRIBUTING.md`, `SECURITY.md`, GitHub issue templates (bug / feature) and a
  pull-request template.
- `docs/launch/` — release copy prepared but **not published**: one-liners,
  repository description and topics, long-form introduction, first-release
  notes, community post, and a runnable demo script.
- `docs/PUBLIC-RELEASE-READINESS.md` — what was verified for public release,
  with evidence and residual risks.

### Changed

- **BREAKING: the CLI no longer exits `0` when it finds a `CRITICAL` issue.**
  A completed scan returns `1` when a finding reaches the `--fail-on` threshold
  (default: `CRITICAL`), `4` when a check ended in `ERROR` (or, with
  `--fail-on-incomplete`, when gate checks were skipped), and `3` when the scan
  itself failed. Scripts that relied on the old always-`0` behaviour can pass
  `--fail-on none`. Reports are still written in full before the code is set,
  and no finding is removed to change it. See `docs/FINAL-EXIT-CODE-REVIEW.md`.
- **gitleaks findings now carry a real severity.** They were all `HIGH`,
  so the same AWS key was `CRITICAL` from the built-in detector and `HIGH`
  from gitleaks -- and a `--fail-on critical` gate passed whenever gitleaks
  was installed. Known credential rules (`aws-access-token`, `github-pat`,
  `private-key`, ...) now map to `CRITICAL`, `jwt` to `MEDIUM`, unknown rules
  stay `HIGH`.
- **A report-write failure no longer returns `2` or `0`.** It returns the new
  code `5` and prints `reports NOT written` with the failing file and a likely
  cause. `2` is reserved for bad arguments, which is what it always meant.
- **Privacy is now ON by default.** Reports contain
  `<redacted-project-path>` / `<redacted-path>` / `<redacted-home>` instead of
  local absolute paths. The JSON schema (`schema_version: "1.0"`) and all field
  names are unchanged; only string values differ.
- `--no-path` is deprecated and now a no-op (it is still accepted so existing
  scripts do not break). Use `--include-path` for full paths.
- `write_reports()` redacts by default for library callers as well.
- Python test detection also recognizes a flat `test_*.py` layout, not only
  `tests/` or a pytest config file.
- Dependency audit now runs `osv-scanner` for manifest families that
  `npm audit` / `pip-audit` cannot cover (e.g. `go.mod`, `Cargo.toml`), and
  reports those manifests explicitly when no auditor can check them.
- Fix recommendations name the concrete tool to install (ruff/bandit, pytest,
  pip-audit/npm, gitleaks) instead of generic "install/enable the tool" text,
  and stop suggesting a tool install when there is simply no manifest to audit.
- Status summaries read correctly for first-time users: a non-git directory now
  says "Not a git repository; scanned all N source file(s) instead" (it used to
  start with "0 changed files"), and secret counts say "scanned file(s)".
- The report paths printed at the end of a scan are relative to the current
  directory when possible, instead of always echoing an absolute path.

### Fixed

- **A Python project with a `pyproject.toml` and no tests was reported as a
  failed test suite.** pytest exits `5` when it collects nothing; that was
  mapped to `FAIL`, and the gate then returned `4` ("cannot confirm safety") on
  a project where nothing was wrong. Exit `5` is now `SKIPPED` ("pytest
  collected no tests"), and pytest's `2`/`3`/`4` (interrupted, internal error,
  usage error) are `ERROR` instead of `FAIL`. Covered by
  `tests/test_test_runner_status.py`.
- **A failed Markdown write used to leave a new JSON beside a stale Markdown,
  and the CLI printed `Report generated:`.** Reports are now staged and
  committed, the pair is rolled back on a partial failure, and the process
  exits `5` instead of claiming success. `write_text` also truncated the
  previous report before writing, so a crash could destroy a valid report.
- **The report-write error message echoed absolute paths.** `os.replace`
  embeds both full paths in its message; only the errno and the system text are
  kept now, so a pasted terminal transcript stays path-private.
- Hidden files such as `.env` were mangled to `env` by `str.lstrip("./")`,
  so the file most likely to contain a real secret was never scanned.
- **Whole-project scans skipped credential files entirely.** A non-git fallback
  scan filtered out `.env`, `.npmrc`, `.pypirc`, `.netrc`, `id_rsa*` and key
  material, so `Secret Detection` could report PASS without reading them. They
  are now discovered and secret-scanned (regression:
  `tests/test_public_release_checks.py`).
- **Dotenv syntax was invisible to the built-in detector.** `SECRET_KEY=value`
  (no quotes) did not match the quoted-value rule, so scanning `.env` found
  nothing. Credential files are now also checked for dotenv-style assignments
  (`MEDIUM` / `possible` confidence); the rule is scoped to credential files so
  ordinary source code keeps the stricter quoted-value rule.
- `npm audit` reporting `ENOLOCK` is classified by the actual filesystem state:
  no lockfile at all is `SKIPPED`, but a lockfile that exists and cannot be read
  is `ERROR` (it used to claim the lockfile was missing).
- A failed `git diff <base>...HEAD` (e.g. no merge base) was silently treated
  as "no changes"; the failure is now recorded in the report note.
- The test fixture's test module could not be imported, so its deliberate
  failure never executed; a `conftest.py` now makes the fixture importable.
- `pyproject.toml` used a placeholder license and a legacy license classifier;
  it now uses the PEP 639 license expression and ships `LICENSE` in the wheel.

### Security

- npm lifecycle hooks (`pre*`/`post*`) and `.npmrc` `script-shell` /
  `node-options` overrides are rejected before any test command runs; verified
  with a marker file that the hook never executes.
- Raw tool output is redacted for secrets and for local absolute paths before
  it reaches a report.

## [0.1.0] - unreleased

First public version, superseded by `0.1.0rc1`. No artifacts were published.


---

<a id="changelog-简体中文"></a>

# 更新日志

[English](#changelog-english) | [简体中文](#changelog-简体中文)

OpenProof 的所有重要变更都记录于此。格式遵循
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/)，版本遵循
[PEP 440](https://peps.python.org/pep-0440/)。

## [未发布]

### 新增

- **每页 30 秒信息层。** 可复用组件 `CapabilityExplainer` 由 `AppShell` 统一挂载，
  由共享导航表驱动：18 个页面每页展示一句话定位、3 个页面真实存在的动作，以及带颜色区分
  的数据来源标签（`真实扫描` / `本地样例` / `设计预览`），悬停说明写明真实端点或为何是样例。
  文案只放在 `locales/{en,zh-CN}.json` 的 `capability.pages` 下；组件不造数据、不改页面逻辑。
  新增模块地图页，复用由真实源码模块生成的静态 SVG，并用导航表串起所有功能页入口。
  Context 页明确改为设计预览（移入 Labs / Roadmap 分组，加横幅与 DEMO 标记），示例 chip 带说明。
  零新增依赖：只用既有 React + 纯 CSS/SVG。
- **社区信任基础设施。** 全部为仓库内文档与模板，不涉及功能。把原来中英合一的
  `CONTRIBUTING.md` 拆为 `CONTRIBUTING.md` 与 `CONTRIBUTING-zh.md`（开发环境、以
  `python -m pytest tests -q` 为标准测试口径并说明根目录裸 `pytest` 会误收集故意失败的
  `fixtures/`、Conventional Commits 风格、PR 流程、评审边界、真实扫描自验），同样把
  `SECURITY.md` 拆为 `SECURITY.md` 与 `SECURITY-zh.md`（本地工具无服务端、报告范围含扫描
  逻辑/脱敏泄漏/路径穿越/MCP 协议处理、私密漏洞报告通道、不承诺固定 SLA、"绝不粘贴真实
  密钥"）。新增 GitHub issue forms：`bug_report.yml`、`feature_request.yml`、
  `good_first_issue.yml`（评论认领、不自动分配）与 `config.yml` 联系链接。新增诚实对比矩阵
  `docs/research/COMPARISON.md` / `COMPARISON-zh.md`（对标 gitleaks、detect-secrets、
  TruffleHog；只写可公开查证事实，无法核实的标"未核实"，无 benchmark 数字，并承认差距），
  以及 8 条候选的 `docs/community/GOOD-FIRST-ISSUES.md`（明确这些尚未创建为真实 issue）。
  无功能代码、schema、退出码、依赖或受保护 kernel 改动；未在 GitHub 创建任何 issue / 标签 /
  milestone。
- **MCP 服务器（stdio）。** 新增独立入口 `python -m openproof.mcp_server`，使用换行分隔的
  JSON-RPC 2.0（`initialize`、`notifications/initialized`、`ping`、`tools/list`、
  `tools/call`），`protocolVersion` 集中为单一常量，capabilities 如实声明。六个工具：
  `openproof_scan`、`openproof_explain`、`openproof_sarif`、`openproof_batch`、
  `openproof_history_record`、`openproof_history_aggregate`——它们调用与 CLI 相同的模块级
  函数（无子进程、无 MCP SDK、纯标准库，`dependencies=[]` 不变）。协议帧在 stdout 上为
  ASCII-safe，诊断走 stderr，入口绝不运行 CLI 的 `_ensure_utf8_output()`。每个结果都复用
  CLI 脱敏链；唯一写入是显式调用的本地历史记录工具；无网络、不上传。新增
  `openproof/mcp_protocol.py`、`openproof/mcp_server.py` 与 `tests/test_mcp_server.py`
  （25 项真实 stdio/单元测试）；含双语 README、CLI 参考、指南 22、采用登记册 §20 以及
  WorkBuddy/Claude/Cursor 配置片段。受保护 kernel 与所有既有 schema/退出码均未改变。
- **多语言与配置凭证规则。** 内置检测器现在还能识别 `.env`、YAML/JSON/TOML/INI/properties
  配置、CI 变量文件以及常见语言硬编码赋值中的真实凭证。新增高置信 token 规则：
  `stripe_live_key`、`anthropic_api_key`、`npm_access_token`、`gitlab_pat`、
  `sendgrid_api_key`、`google_oauth_token`；新增启发式赋值规则：
  `config_credential_assignment`、`code_hardcoded_secret`（一律 `MEDIUM/possible`）。
  设计重点是误报控制：placeholder / 示例 / 模板值被丢弃或降级，测试 / 夹具路径降低一个
  严重度等级，Shannon 熵下限与序列检测剔除填充值——因此启发式永远不会抬高默认的
  `critical` 门禁。所有规则仅用标准库、独立编写（未复制规则包）、为增量式，并可由
  `explain` 与 SARIF rule id 解析。新增 `openproof/multilang_rules.py` 与
  `tests/test_multilang_rules.py`（37 项真实夹具测试）；含双语 README、CLI 参考、
  新指南 21 与采用登记册 §19。每条既有规则、输出 schema 与退出码均不变。
- **本地历史与趋势。** 新增显式 `openproof history record|aggregate|clear` 命令，
  把已有的真实 scan/batch/explain JSON 转为脱敏本地 JSONL 记录
  （`openproof.history/1.0`）与确定性、无生成时间戳的 `openproof.trends/1.0`
  聚合文档。写入先暂存再原子替换；损坏行跳过并计数；空历史输出诚实的空数组。
  `scan` 与 `batch` 默认绝不写历史。在既有 React/Vite 工作台与 `nav.ts` 中新增
  趋势页（不新增 npm 包）：时间轴、严重度分布、规则频率与目标对比只来自本地
  聚合文档，通过显式文件选择或同源 `?data=` 路径载入；不发起外部请求、不上传。
  新增 `openproof/history.py`、`tests/test_history.py`（10 项真实夹具测试）与
  `web/tests/e2e/trends.mjs`（8 项浏览器检查、无控制台错误）；含双语 README、
  CLI 参考与新指南 20。所有既有输出 schema 与退出码不变。
- **批量扫描（`openproof batch`）。** 一次调用扫描多个显式本地项目，输出确定性、
  脱敏的汇总。目标来自位置参数或 UTF-8 `--targets` 清单；`--workers` 限制在
  `1..8`，`--timeout` 逐目标生效；串行与并发产生相同结果。每个目标独立隔离：
  无效路径、权限错误与超时都会带 `error_type` 如实记录，绝不静默当作 PASS，
  也不影响其他目标。`--format text|json|explain|sarif` 复用既有脱敏与
  SARIF/explain 映射；每条发现都带脱敏的目标 id、标签与单向指纹
  （`path_disclosure: false`）。新增带版本的 `openproof.batch/1.0` schema。
  批次退出码：`0` 全部干净、`1` 命中、`4` 目标不完整/出错、`3` 扫描失败、
  `2` 用法错误；命中优先于不完整。新增 `openproof/batch.py`（仅标准库）与
  `tests/test_batch.py`（16 项真实夹具测试 / 10 个子测试：汇总、失败隔离、
  并发==串行、并发度上限、脱敏、输出文件、清单确定性，以及单仓
  scan/hook/SARIF/baseline/PR 模式/explain 零回归）。含双语 README、CLI 参考、
  新指南 19 与采用登记册 §17；单仓 `scan` 路径、所有输出 schema 与退出码不变。

- **结果可解释性（`--format explain`）。** `openproof scan . --format explain
  --no-report` 在 stdout 输出带版本的机器可读文档 `openproof.explain/1.0`，门禁
  信息仍在 stderr——与 `--format json` 一致。每条都来自**真实**发现：规则
  id/category 与来源（内置正则、gitleaks 对齐表、静态分析器、依赖公告、测试运行器）、
  带真实 `basis` 的严重度、脱敏证据、记录的文件/行号与 `has_position`、核验步骤，
  以及确实适用的抑制路径（项目本地 baseline 仅适用于 secrets，`--since` 只收窄范围）。
  不编造严重度、位置或修复建议；即使设置了 `--include-path` 也再次脱敏。现有
  `text`、`json`、`pr-comment` 输出、JSON/SARIF schema 与全部退出码不变。新增
  `openproof/explain.py`（仅标准库）与 `tests/test_explain.py`（6 项真实夹具测试：
  多规则/多严重度、脱敏、不编造位置、抑制路径准确、现有格式零回归，以及
  hook/SARIF/baseline/PR 模式集成）。README（中英）、CLI 参考（中英）与新指南 18
  （中英）已同步。未复用任何外部代码或思想——见采用登记册 §16。

- **Agent 验证钩子（`install-hook` / `hook`）。** `openproof install-hook` 是显式、
  幂等、可逆的启用动作：只在没有钩子时写入受管理的 `pre-commit` 脚本，拒绝覆盖或
  删除外来钩子；`--uninstall` 只移除带 OpenProof 标记的文件。扫描从不触碰 `.git`。
  脚本调用 `openproof hook`，后者复用既有 `scan . --since HEAD --format
  pr-comment --no-report` 路径——变更文件发现、子目录 rebase 修复、脱敏与退出码
  都是同一份代码，不是第二套实现。命中达到 `--fail-on`（默认 `critical`）的发现时
  非零退出，git 拒绝提交；干净改动退出 `0`。首次提交没有 `HEAD` 时扫描整棵树。
  新增 `openproof/agent_hook.py`（仅标准库）与 `tests/test_agent_hook.py`（12 项真实
  git 夹具测试：拦截/放行、脱敏、非 UTF-8 控制台、幂等安装、可逆卸载、外来钩子拒绝、
  首次提交、范围外发现、真实 `git commit` 端到端、无参数回归）。README（中英）、CLI 参考（中英）、
  新指南 17（中英）和采用登记册 §15 已同步。钩子思想借鉴 pre-commit/pre-commit
  （MIT），未复制上游源码。
- **SARIF 2.1.0 输出（`openproof scan --sarif PATH`）。** 把与 JSON 报告相同的
  真实发现写成 SARIF 2.1.0 JSON 本地文件（不上传、不调用 GitHub API、不提供
  `action.yml`、不新增依赖）。规则 id 去重并带简短描述；严重度如实映射
  （`CRITICAL`/`HIGH` → `error`，`MEDIUM` → `warning`，`LOW`/`INFO` → `note`）；
  没有真实位置的发现省略 `locations`；干净扫描输出 `results: []`；默认路径
  隐私生效（只有 `--include-path` 才写绝对路径）。文件复用现有报告管线原子
  写入，写入失败退出 `5` 且不留下半截文件；可与 `--no-report` 一起使用。
  新增 `tests/test_sarif.py`（16 项测试）覆盖真实夹具扫描、与 JSON 报告逐条
  对应、隐私、干净扫描、失败回滚与严重度映射。README（中英）、CLI 参考
  （中英）和 CI/CD 指南说明如何在本地生成并由用户自行交给 GitHub code
  scanning。ROADMAP v0.2.0 第 2 项标记完成。
- **PR 模式（`--since SHA` / `--format pr-comment`）。** `--since` 用只读的标准库
  `git diff --name-only SHA` 获取变更文件，从 git 仓库根扫描（避免把"相对仓库根"
  的 git 路径再次拼到子目录扫描根），只让这些文件中的发现进入门禁。位置参数若是
  子目录，只收窄变更集合，绝不作为扫描根。底层子目录路径缺陷现已在 scanner 中
  修复（见下方「修复」）。无变更退出 `0` 并在 stderr 明确提示；无效 commit 或非 git 目录退出 `2`。
  `--since` 与 `--base`、`--baseline`、`--since-baseline` 互斥；不传时行为不变。
  `--format pr-comment` 把同一批真实发现渲染成紧凑 Markdown（严重度图标 / 规则 /
  `file:line` / 脱敏消息 / 门禁结论），干净时输出非空 `✅ no new findings.` 评论。
  即使加 `--include-path` 也复用既有密钥与路径脱敏；只写 stdout 或
  `--comment-output PATH`，不调用 GitHub API、不写 workflow、不发评论。新增
  `tests/test_pr_mode.py`（11 项真实 git 夹具测试，3 项 subtest）。README（中英）、
  CLI 参考（中英）、新增 PR 模式指南（中英）与采用登记册 §14 说明用法与归属。
  diff → comment → fail-level 结构借鉴 reviewdog/reviewdog（MIT），未复制源码。

### 修复

- **CLI 输出不再因非 UTF-8 控制台崩溃。** 默认 cp1252 的 Windows 终端在打印 PR
  风格评论的严重度 emoji 时抛出 `UnicodeEncodeError`，把真实的拦截结论变成
  traceback。`main()` 现在在流支持时把 stdout/stderr 重配置为 UTF-8 +
  替换策略；测试用的 StringIO 不受影响。`tests/test_agent_hook.py` 增加了 cp1252
  流的回归测试。
- **扫描 git 仓库子目录时静默漏报真实发现。** `git status` / `git diff` 即使带
  `-C <子目录>` 也返回相对工作树根的路径；scanner 曾把该路径再次拼到子目录
  扫描根，导致读不到任何字节，secrets 检查为 `SKIPPED` 且退出 `0`。现在变更
  路径在任一检查读取前先重定位到扫描根；文件元数据从真实位置刷新；扫描根之外的
  变更文件通过 `git_changes.metrics.out_of_scope_changed_files` 显式排除并记录，
  不再静默丢弃。整仓扫描的路径语义、退出码与 schema 零变化；报告路径仍相对扫描根，
  默认隐私与 `--include-path` 行为不变。新增
  `tests/test_subdir_scan_regression.py`（6 项真实 git 夹具测试：原始复现、含空格的
  嵌套路径、`--since`、`--baseline`、越界记录与整仓不变性）。

## [0.1.0rc1] - 2026-12-10

发布候选版。对 AI 生成代码进行本地优先验证：五项检查（git 改动、密钥、
静态分析、依赖、测试）、明确的风险引擎以及 Markdown/JSON 报告。

### 新增

- **Baseline 重复项冲突时安全地失败**：逐字节相同的重复项会被警告并忽略，
  但相同匹配条件配不同 `reason`，或相同文件+行配不同 `rule` 值（别名规范化
  后）——会拒绝整份 baseline（`baseline_status: conflict`，JSON/Markdown 和
  终端中的 `baseline_conflict`），且不认可任何内容。没有"第一条胜出"的裁决。
  新增 6 项回归测试。README §13 和指南 15 现在说明 `baseline_file_sha256`
  是内容指纹，**不是**数字签名，并详述 `--no-baseline` 在终端/报告、风险
  核算和退出码上的行为。
- **Baseline 安全加固与 Git Diff 端到端验证**：baseline 文件现在在两份报告中
  记录其 SHA-256；重复记录确定性地被警告；`baseline_status` 区分
  `not-present`、`active`、`invalid` 和 `disabled`；各平台都拒绝混合分隔符
  的路径穿越，POSIX 上反斜杠不再被当作分隔符；`--no-baseline` 为高保障扫描
  禁用所有认可；raw/acknowledged/effective 计数在终端、JSON 和 Markdown 中
  明确显示。新增 `tests/test_baseline_security.py`（18 项）和
  `tests/test_gitdiff_e2e.py`（16 项，使用真实隔离 git 仓库）。证据：
  `docs/FINAL-BASELINE-GITDIFF-AUDIT.md`。
- **项目本地密钥 baseline**（`openproof/baseline.py`）：在被扫描项目中选择
  加入 `.openproof-baseline.json`，可按精确路径 + 源码行 SHA-256 + 可选规范规则
  + 必需理由认可已知的合成测试凭据。工具中不内置任何东西；被认可的发现会
  被记录（而非删除）在 `checks.secrets.metrics.acknowledged_findings` 和
  Markdown 报告中。只有 `secrets` 检查受影响。新增 `tests/test_baseline.py`
  （22 项）、`docs/user-guide/zh/15-baseline.md` 和 README §13。
- **退出码契约与 CI 门禁**（`openproof/exit_codes.py`）：`0` 通过、`1` 命中
  阻断项、`2` 用法错误、`3` 扫描失败、`4` 无法确认安全、`5` 报告无法写入。
  编号稳定并记录在 README 中。
- `--fail-on {none,low,medium,high,critical}`（默认 `critical`）和
  `--fail-on-incomplete` CLI 参数。`HIGH` 及以下仅在显式要求时阻断。
- `tests/test_exit_codes.py`（39 项）和 `docs/FINAL-EXIT-CODE-REVIEW.md`。
- **分阶段、经过校验的报告写入**（`openproof/report_io.py`）：每份报告写入
  目标目录的临时文件，flush 并 `fsync`，再用 `os.replace` 移到正式名。两份
  内容都在任一目标被触碰前暂存，第二个提交失败会回滚第一个。所有失败路径
  都会删除临时文件。
- `tests/test_report_write.py`（40 项）和
  `docs/FINAL-REPORT-WRITE-REVIEW.md`。
- **Apache License 2.0**（`LICENSE`，官方完整文本）以及描述可选外部工具许可证
  的 `docs/THIRD-PARTY.md`。
- **路径隐私层**（`openproof/privacy.py`）：报告的每一个字符串字段都会被
  脱敏，而不只是 `project_path`。
- `--include-path` CLI 参数和 `include_path=` API 参数，用于退出脱敏。
- `CHANGELOG.md`、`MANIFEST.in`（明确的发布包内容），以及发布就绪测试模块
  （`tests/test_release_readiness.py`）。
- **用户文档**（`docs/user-guide/`，15 页）：安装、第一次扫描、git/非 git 范围、
  按语言配置（Python、Node.js、Go）、外部工具、报告格式、风险规则、完整 CLI
  参考、含 GitHub Actions 工作流的 CI/CD、隐私边界和故障排查。现已有中英文
  双语版本（`en/` 与 `zh/`）。
- `CONTRIBUTING.md`、`SECURITY.md`、GitHub issue 模板（bug / 功能）和 PR 模板。
- `docs/launch/` —— 发布文案已准备但**未发布**：一句话介绍、仓库描述与
  topics、长篇介绍、首发说明、社区帖和可运行的演示脚本。
- `docs/PUBLIC-RELEASE-READINESS.md` —— 公开发布验证了什么，附证据和剩余风险。

### 变更

- **破坏性变更：CLI 发现 `CRITICAL` 时不再退出 `0`。** 完成的扫描在发现达到
  `--fail-on` 阈值（默认 `CRITICAL`）时返回 `1`，检查以 `ERROR` 结束时（或配合
  `--fail-on-incomplete` 时门禁检查被跳过）返回 `4`，扫描本身失败时返回 `3`。
  依赖旧的"总是 `0`"行为的脚本可传 `--fail-on none`。报告仍在设置退出码前
  完整写入，且不会为改变退出码而移除发现。见 `docs/FINAL-EXIT-CODE-REVIEW.md`。
- **gitleaks 发现现在带真实严重度。** 此前它们全是 `HIGH`，于是同一个 AWS key
  在内置检测器是 `CRITICAL`、在 gitleaks 是 `HIGH`——而安装 gitleaks 时
  `--fail-on critical` 门禁反而通过。已知凭据规则（`aws-access-token`、
  `github-pat`、`private-key` 等）现在映射为 `CRITICAL`，`jwt` 为 `MEDIUM`，
  未知规则保持 `HIGH`。
- **报告写入失败不再返回 `2` 或 `0`。** 它返回新编号 `5`，并打印
  `reports NOT written` 及失败文件和可能原因。`2` 保留给错误参数，这也是它
  一直的含义。
- **隐私现在默认开启。** 报告用 `<redacted-project-path>` / `<redacted-path>` /
  `<redacted-home>` 替代本机绝对路径。JSON schema（`schema_version: "1.0"`）
  和所有字段名不变；只有字符串值不同。
- `--no-path` 已弃用且现在是空操作（仍被接受，以免破坏已有脚本）。要完整路径
  请用 `--include-path`。
- `write_reports()` 对库调用者也默认脱敏。
- Python 测试检测除 `tests/` 和 pytest 配置文件外，也识别扁平的 `test_*.py` 布局。
- 依赖审计现在对 `npm audit` / `pip-audit` 无法覆盖的清单类型（如 `go.mod`、
  `Cargo.toml`）运行 `osv-scanner`，并在没有审计器能检查时明确列出这些清单。
- 修复建议会指出要安装的具体工具（ruff/bandit、pytest、pip-audit/npm、
  gitleaks），而不是笼统的"安装/启用工具"；当根本没有待审计清单时也不再建议
  安装工具。
- 状态摘要对首次使用者更准确：非 git 目录现在说 "Not a git repository;
  scanned all N source file(s) instead"（此前以 "0 changed files" 开头），
  密钥计数会说 "scanned file(s)"。
- 扫描末尾打印的报告路径尽可能相对当前目录，而不是总是回显绝对路径。

### 修复

- **带 `pyproject.toml` 且没有测试的 Python 项目曾被报告为测试套件失败。**
  pytest 收集不到内容时退出 `5`，此前被映射为 `FAIL`，于是门禁在一个没有任何
  问题的项目上返回 `4`（"无法确认安全"）。现在退出 `5` 是 `SKIPPED`
  （"pytest collected no tests"），pytest 的 `2`/`3`/`4`（中断、内部错误、
  用法错误）是 `ERROR` 而非 `FAIL`。由 `tests/test_test_runner_status.py` 覆盖。
- **Markdown 写入失败曾留下新 JSON 挨着旧 Markdown，且 CLI 打印
  `Report generated:`。** 现在报告会暂存并提交，部分失败时成对回滚，进程
  退出 `5` 而不是声称成功。`write_text` 此前还会在写入前截断旧报告，崩溃可能
  毁掉一份有效报告。
- **报告写入错误消息曾回显绝对路径。** `os.replace` 会把两个完整路径嵌入消息；
  现在只保留 errno 和系统文本，因此粘贴的终端记录保持路径隐私。
- 像 `.env` 这样的隐藏文件曾被 `str.lstrip("./")` 破坏成 `env`，因此最可能含
  真实密钥的文件从未被扫描。
- **全项目扫描曾完全跳过凭据文件。** 非 git 回退扫描会过滤掉 `.env`、
  `.npmrc`、`.pypirc`、`.netrc`、`id_rsa*` 和密钥材料，使 `Secret Detection`
  在没读取它们的情况下报告 PASS。现在它们会被发现并做密钥扫描（回归测试：
  `tests/test_public_release_checks.py`）。
- **dotenv 语法对内置检测器不可见。** `SECRET_KEY=value`（无引号）不匹配带引号
  值的规则，因此扫描 `.env` 一无所获。凭据文件现在也检查 dotenv 式赋值
  （`MEDIUM` / `possible` 置信度）；该规则限定在凭据文件内，普通源码继续用
  更严格的带引号值规则。
- `npm audit` 报 `ENOLOCK` 时按真实文件系统状态分类：完全没有锁文件是
  `SKIPPED`，但锁文件存在却无法读取是 `ERROR`（此前错误地声称锁文件缺失）。
- `git diff <base>...HEAD` 失败（例如没有合并基点）此前被静默当作"没有改动"；
  现在失败会记录进报告注记。
- 测试夹具的测试模块无法导入，导致其刻意设置的失败从未执行；现在用
  `conftest.py` 使夹具可导入。
- `pyproject.toml` 此前用占位许可证和旧式许可证 classifier；现在使用 PEP 639
  许可证表达式，并在 wheel 中附带 `LICENSE`。

### 安全

- npm 生命周期钩子（`pre*`/`post*`）和 `.npmrc` 的 `script-shell` /
  `node-options` 覆盖会在任何测试命令运行前被拒绝；已用标记文件验证钩子从不执行。
- 原始工具输出在进入报告前会做密钥脱敏和本机绝对路径脱敏。

## [0.1.0] - 未发布

首个公开版本，已被 `0.1.0rc1` 取代。未发布任何产物。
