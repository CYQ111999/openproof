# OpenProof Public Collaboration: Red Lines & Merge Requirements

[English](#english) | [简体中文](#chinese)

Decision source: user authorization on 2026-12-15 to open the repository and
solicit collaborators, plus an independent review of the governance practices of
Ruff, osv-scanner (Google) and gitleaks. Applies to maintainers and external
contributors alike. This document defines **how contributions are accepted**;
it does not change the technical contracts in `docs/schema.md`.

<a id="english"></a>

## 1. Collaboration model

- **Fork + PR** for external contributors; maintainers branch in the upstream repo.
- **Issue first**: anything larger than a typo opens an issue before code.
- **Claim before coding**: comment on the issue to claim it, avoiding duplicate work.
- **Label gate**: issues labelled `good first issue` or `help wanted` may be
  claimed without asking. Issues labelled `needs-design` or `needs-decision`
  **must not** receive a pull request until the design is discussed and agreed.
- **New features require prior discussion.** Adding a feature creates a
  long-term maintenance burden; consensus comes before implementation.

## 2. Scope whitelist (what may be contributed)

| Tier | Areas | Rule |
| --- | --- | --- |
| Free | Capability adapters (independent venv + subprocess CLI/MCP only), docs (both languages), tests, non-kernel UI, bug fixes | PR accepted with full checks |
| Discuss first | New scan rules, new languages, new CLI flags (schema/exit-code impact) | Design discussion in issue before PR |
| Read-only for externals | `contract`, `planner`, `goalrun`, `governance`, `verdict`, `evidence`, `taskstore`, `workflow`, `registry`, `mcp`, `adapters`, `events.query` | External PRs touching these are closed with a reason; internal changes require two reviewers |
| Not accepted | Paid/LLM-key services (e.g. PR-Agent), cloud or inbound scheduling, copy-restricted source | Rejected outright |

## 3. Non-negotiable red lines (cannot be relaxed by a PR)

- **R1 Zero runtime dependencies.** `pyproject.toml` keeps `dependencies = []`;
  `web/package.json` does not change. A-class tools live in independent venvs and
  are invoked as subprocesses, never imported into the kernel.
- **R2 Kernel is reuse-only.** The read-only module list in §2 is not modified
  by external contributions. Contract, schema and exit codes are append-only.
- **R3 No fabricated results.** `SKIPPED`/`ERROR` are never `PASS`. No fake PASS,
  fake connection, fake session, fake evidence, fake health status. Missing
  capability → `SKIPPED` with the real reason.
- **R4 Licence and attribution.** OpenProof stays Apache-2.0 (a published
  commitment). Reading and referencing source code from high-star repositories
  is permitted. Reusing code is permitted case by case: record source URL,
  commit, SPDX licence and copied files in the adoption register, retain
  upstream copyright/licence notices, and satisfy the source licence's
  conditions (for ELv2: no hosted/managed service, mark modifications, keep
  notices). Contributors declare they have the right to submit and that the
  provenance of reused code is recorded.
- **R5 Privacy.** No chat content is stored. Self-reported client identity is
  labelled as such. Report paths are redacted; credentials are never pasted.
- **R6 Install paths.** All venvs, dependency caches and browser binaries go
  under the contributor's equivalent of `D:/workbuddy工作文档/`. No absolute
  local path or credential may appear in a diff.
- **R7 No inbound scheduling, no cloud, no payment.** Not negotiable.

## 4. Merge requirements

1. Branch from the default branch; one concern per PR; keep the PR in draft
   until ready for review.
2. Use the PR template: what changed, why, how it was tested, breaking changes.
3. CI hard gate (all must pass): `python -m unittest discover -s tests`,
   `python -m pytest tests -q`, dogfood self-scan, wheel build with no
   tests/fixtures packaged, zero-dependency diff check, kernel diff check.
4. Maintainer review; changes to exit codes, schema or the report writer follow
   the higher review bar in `docs/FINAL-*-REVIEW.md`.
5. Squash merge with Conventional Commits (`feat:`, `fix:`, `docs:`, `chore:`,
   `refactor:`).
6. No CLA. In place of a CLA, the PR carries: "I have the right to submit this
   contribution; it contains no code from licences prohibited by OpenProof's
   red lines."

## 5. AI-assisted contributions

AI assistance is allowed. The contributor must review and edit the generated
code and PR summary. Contributions that do not follow this are closed.

## 6. Issue labels

| Label | Meaning | Direct PR? |
| --- | --- | --- |
| `good first issue` | Suitable for a first contribution | Yes |
| `help wanted` | Community contribution welcome | Yes |
| `bug` | Reproducible defect | Yes, after claiming |
| `needs-design` | Design undecided | No — discuss first |
| `needs-decision` | Maintainer decision pending | No — discuss first |

## 7. Release and tags

Maintainers only: freeze code, align versions, run both test runners, inspect
wheel/sdist, record SHA-256, tag only after `docs/PUBLIC-RELEASE-READINESS.md`
sign-off. No tags or pushes from fork contributions.

<a id="chinese"></a>

## 简体中文

决策来源：2026-12-15 用户授权公开仓库并征求合作开发者，以及对 Ruff、
osv-scanner（Google）、gitleaks 治理实践的独立调研。维护者与外部贡献者同等适用。
本文档定义**贡献如何被接受**，不改动 `docs/schema.md` 的技术契约。

### 1. 协作模型

- 外部用 **fork + PR**；维护者在上游仓库建分支。
- **先 issue 后代码**：除拼写错误外先开 issue。
- **先认领再动手**：在 issue 留言认领，避免重复。
- **标签门禁**：`good first issue` / `help wanted` 可直接认领；
  `needs-design` / `needs-decision` 在设计讨论并达成一致前**禁止 PR**。
- **新功能必须先讨论**：新功能带来长期维护负担，先共识后实现。

### 2. 范围白名单

| 层级 | 范围 | 规则 |
| --- | --- | --- |
| 自由贡献 | 能力接入适配器（仅独立 venv + 子进程 CLI/MCP）、双语文档、测试、非内核 UI、bug 修复 | 完整检查通过后接受 |
| 先讨论 | 新扫描规则、新语言、新 CLI 参数（影响 schema/退出码） | issue 中设计讨论后再 PR |
| 外部只读 | `contract`、`planner`、`goalrun`、`governance`、`verdict`、`evidence`、`taskstore`、`workflow`、`registry`、`mcp`、`adapters`、`events.query` | 外部 PR 触及即附理由关闭；内部改动需两人复核 |
| 不接受 | 付费/需 LLM key 服务（如 PR-Agent）、接云、入站调度、复制受限源码 | 直接拒绝 |

### 3. 不可放宽的红线

- **R1 零运行时依赖**：`pyproject.toml` 保持 `dependencies=[]`，
  `web/package.json` 不改；A 类工具只在独立 venv 作子进程调用，不 import 进内核。
- **R2 内核只复用不改**：§2 只读模块清单不接受外部改动；契约、schema、退出码只增不改。
- **R3 无假数据**：`SKIPPED`/`ERROR` 绝不是 `PASS`；不造假 PASS/连接/会话/证据/健康状态；
  能力缺失即 `SKIPPED` + 真实原因。
- **R4 许可与归属**：OpenProof 保持 Apache-2.0（已发布承诺，不因参考项目改许可）；
  允许阅读、参考高星仓库源码；允许逐案复用代码，但须在采用登记册记录来源
  URL/commit、SPDX 许可与复用文件，保留上游版权/许可声明，并满足来源许可证
  条件（ELv2：不得作托管/管理服务、标注修改、保留声明；AGPL/强 copyleft 需
  评估兼容性与传染性）。贡献者声明有权提交，且复用代码来源已登记。
- **R5 隐私**：不存聊天正文；自报客户身份如实标注；报告路径脱敏；不粘贴凭据。
- **R6 安装路径**：venv、依赖缓存、浏览器二进制全部落 D 盘对应位置；
  diff 中不得出现本机绝对路径或凭据。
- **R7 不入站调度、不接云、不付费**：不可协商。

### 4. 合并要求

1. 从默认分支建分支；一个 PR 一件事；未就绪保持 draft。
2. 用 PR 模板：改了什么、为什么、怎么测的、破坏性变更。
3. CI 硬门禁（全部必须通过）：`python -m unittest discover -s tests`、
   `python -m pytest tests -q`、dogfood 自扫、wheel 构建且不含测试/夹具、
   零依赖 diff 检查、内核 diff 检查。
4. 维护者复核；退出码、schema、报告写入器按 `docs/FINAL-*-REVIEW.md` 更高标准评审。
5. Squash merge + Conventional Commits（`feat:`/`fix:`/`docs:`/`chore:`/`refactor:`）。
6. 不要求 CLA；以 PR 内声明替代："我有权提交本贡献；其中复用代码的来源、许可与归属已在采用登记册如实登记。"

### 5. AI 辅助贡献

允许 AI 辅助；贡献者必须审阅并编辑生成的代码与 PR 摘要；不遵守者直接关闭。

### 6. Issue 标签

见上表：`good first issue`/`help wanted` 可直接 PR；`bug` 认领后可 PR；
`needs-design`/`needs-decision` 必须先讨论。

### 7. 发布与标签

仅维护者：冻结代码、版本对齐、两个测试运行器、检查 wheel/sdist、记录 SHA-256、
`docs/PUBLIC-RELEASE-READINESS.md` 签字后才打 tag。fork 贡献不得 push 或打 tag。
