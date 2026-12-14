# Translation Checklist / 翻译对照清单

This file records the English ↔ Simplified Chinese correspondence of every
important OpenProof document and the consistency checks performed. When a
document changes in one language, update its counterpart and tick this list
again.

本文件记录 OpenProof 每份重要文档的英文 ↔ 简体中文对应关系，以及已执行的
一致性检查。任一语言的文档变更时，请同步更新其对应版本并重新核对本清单。

**Rule / 规则:** English first, Chinese second. Both versions must be complete
and semantically identical. If they ever disagree, the English version is
authoritative. Commands, flags, paths, exit codes, severity names, version
numbers and unverified-status statements must match byte for byte where they
appear as literals.

**规则：** 英文在前，中文在后。两版必须完整且语义一致。若出现分歧，以英文版
为准。命令、参数、路径、退出码、严重度名称、版本号，以及"未验证"状态说明，
凡以字面量出现处必须逐字节一致。

---

## 1. Document pairs / 文档对应关系

### Top-level / 顶层

| English | Chinese | Form | Status |
|---|---|---|---|
| `README.md` (English section) | `README.md` (简体中文 section) | one file, two sections, `#english` / `#简体中文` anchors | complete |
| `CONTRIBUTING.md` (English) | `CONTRIBUTING.md` (简体中文) | one file, two sections | complete |
| `SECURITY.md` (English) | `SECURITY.md` (简体中文) | one file, two sections | complete |
| `CHANGELOG.md` (English) | `CHANGELOG.md` (简体中文) | one file, two sections | complete |
| `ROADMAP.md` (English) | `ROADMAP.md` (简体中文) | one file, two sections | complete |

### User guide / 用户指南

`docs/user-guide/README.md` is a bilingual index linking to both language trees.
/ `docs/user-guide/README.md` 是链接到两套语言树的双语索引。

| # | English (`docs/user-guide/en/`) | Chinese (`docs/user-guide/zh/`) | Status |
|---|---|---|---|
| — | `index.md` | `index.md` | complete |
| 1 | `01-installation.md` | `01-installation.md` | complete |
| 2 | `02-first-scan.md` | `02-first-scan.md` | complete |
| 3 | `03-git-diff.md` | `03-git-diff.md` | complete |
| 4 | `04-non-git-projects.md` | `04-non-git-projects.md` | complete |
| 5 | `05-python-projects.md` | `05-python-projects.md` | complete |
| 6 | `06-nodejs-projects.md` | `06-nodejs-projects.md` | complete |
| 7 | `07-go-projects.md` | `07-go-projects.md` | complete |
| 8 | `08-external-tools.md` | `08-external-tools.md` | complete |
| 9 | `09-reports.md` | `09-reports.md` | complete |
| 10 | `10-risk-and-rules.md` | `10-risk-and-rules.md` | complete |
| 11 | `11-cli-reference.md` | `11-cli-reference.md` | complete |
| 12 | `12-ci-cd.md` | `12-ci-cd.md` | complete |
| 13 | `13-privacy.md` | `13-privacy.md` | complete |
| 14 | `14-troubleshooting.md` | `14-troubleshooting.md` | complete |
| 15 | `15-baseline.md` | `15-baseline.md` | complete |

Every page in both trees carries a language-jump line at the top:
`<!-- lang-nav -->`. / 两套目录的每一页顶部都有语言跳转行 `<!-- lang-nav -->`。

### Language-neutral reference docs / 语言中立的参考文档

These are specification/evidence documents, kept in English only. They contain
no user-facing prose that requires translation; they are linked from both
language trees. / 这些是规格/证据文档，仅保留英文。它们不含需要翻译的面向用户
叙述，并从两套语言树链接。

- `docs/schema.md` — JSON schema contract / JSON schema 契约
- `docs/risk-rules.md` — exact rating rules / 精确评级规则
- `docs/architecture.md` — module map / 模块地图
- `docs/sample-report.md` — real generated report / 真实生成的报告
- `docs/THIRD-PARTY.md` — analyzer licenses / 分析器许可证
- `docs/FINAL-*.md`, `docs/PUBLIC-*.md`, `docs/RELEASE-CANDIDATE-AUDIT.md`,
  `docs/RELEASE-0.1.0rc1/` — historical audit records (source repo only,
  excluded from the package) / 历史审计记录（仅源码仓库，不进发布包）

### Launch materials / 发布材料

| English | Chinese | Status |
|---|---|---|
| `04-project-intro.md` | `10-project-intro-zh.md` | complete |
| `08-faq.md` (English section) | `08-faq.md` (简体中文 section) | complete |
| `09-contributor-note.md` (English) | `09-contributor-note.md` (简体中文) | complete |
| `02-repo-description.md` (English) | `02-repo-description.md` (中文简介) | complete |
| `06-community-post.md` (English section) | `06-community-post.md` (中文 section) | complete |
| `README.md` (English) | `README.md` (简体中文) | complete |
| `01-one-liner.md`, `03-topics.md`, `05-first-release-notes.md`, `07-demo-script.md` | language-neutral copy / 语言中立的文案 | as prepared |

All launch material is **prepared, not published** / 所有发布材料均为**已准备，未发布**。

---

## 2. Consistency checks / 一致性检查

Perform these after any documentation change. Record the date and result.
/ 任何文档变更后执行以下检查，并记录日期与结果。

### Literal-level checks (must match exactly) / 字面量级检查（必须完全一致）

- [x] Feature names: `Secret Detection`, `Static Analysis`, `Dependency Audit`,
      `Automated Tests`, `Git Changes Analysis`, `Baseline`
- [x] Status names: `PASS`, `WARNING`, `FAIL`, `SKIPPED`, `ERROR`
- [x] Severity names: `CRITICAL`, `HIGH`, `MEDIUM`, `LOW`, `INFO`, `UNKNOWN`
- [x] Exit codes: `0` OK / `1` FINDINGS / `2` USAGE / `3` SCAN_FAILED /
      `4` INCOMPLETE / `5` REPORT_FAILED; precedence `2 > 3 > 5 > 1 > 4 > 0`
- [x] Flags: `--base`, `--format`, `--output`, `--no-report`, `--fail-on`,
      `--fail-on-incomplete`, `--no-baseline`, `--include-path`, `--no-path`
- [x] `--fail-on` values: `none`, `low`, `medium`, `high`, `critical`
- [x] Version: `0.1.0rc1` everywhere; declared `Python >=3.9`; verified runtime
      `Windows 11 + CPython 3.13.14`
- [x] Report files: `openproof-report.md`, `openproof-report.json`;
      `schema_version: "1.0"`
- [x] Baseline fields: `version`, `entries`, `path`, `line_sha256`, `reason`,
      `rule`; statuses `not-present`/`active`/`invalid`/`conflict`/`disabled`
- [x] Baseline metrics: `baseline_raw_findings`, `acknowledged_findings`,
      `findings_after_baseline`, `baseline_file_sha256`, `baseline_conflict`
- [x] Defaults: fail-on `critical`, output `.`, format `text`, path redaction ON

### Semantic checks / 语义级检查

- [x] Both languages describe `SKIPPED`/`ERROR` as **not** a pass.
- [x] Both languages state that a `CRITICAL` finding cannot exit `0` by default.
- [x] Both languages mark these as **not verified**: Linux/macOS, Python
      3.9–3.12, PyPy, `eslint` real-binary run, GitHub Actions workflow
      (static example only), POSIX path-redaction gap on a real machine.
- [x] Both languages state no telemetry / no upload / no paid API / no auto-fix.
- [x] Both languages state no third-party security audit and no guarantee of
      safety or completeness.
- [x] Both languages give the same install, uninstall, scan and CI commands.
- [x] Both languages describe the same 20 README sections and 15 guide topics.
- [x] No inflated claims (no "detects all", "100%", "certified", "guarantees
      safe", "production-ready", "used by N developers") in either language.

### Verification record / 验证记录

- Date / 日期: 2026-12-13
- Method / 方法: literal grep across `README.md`, `CONTRIBUTING.md`,
  `SECURITY.md`, `CHANGELOG.md`, `ROADMAP.md`, `docs/user-guide/{en,zh}/`,
  `docs/launch/`; manual side-by-side reading of each EN/ZH pair;
  command flags cross-checked against `openproof scan --help`.
- Result / 结果: pass — pairs complete, literals aligned, unverified items
  consistently marked in both languages.
- Tooling note / 工具说明: this checklist is a human-readable record; the
  automated link/privacy/command checks live in the final verification report
  `docs/FINAL-PUBLIC-RELEASE-REPORT.md` (source repository only).
