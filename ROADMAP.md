# Roadmap / 路线图

[English](#roadmap-english) | [简体中文](#roadmap-简体中文)

<a id="roadmap-english"></a>

## MVP (v0.1.0) — complete

- [x] Git diff analysis (worktree, staged, base branch; Unicode/spaced paths)
- [x] Secret detection (gitleaks + built-in regex fallback, redacted evidence)
- [x] Static analysis dispatch (ruff / bandit / go vet / eslint)
- [x] Dependency audit dispatch (npm audit / pip-audit / osv-scanner)
- [x] Safe test execution (pytest / go test / npm test allowlist)
- [x] Risk engine with explicit rules and coverage
- [x] Markdown + versioned JSON reports
- [x] Zero-dependency CLI, unittest suite, real git fixture

## Release hardening (v0.1.0-rc1) — complete

- [x] Apache-2.0 `LICENSE`, license-expression metadata, third-party audit
- [x] Path privacy ON by default; `--include-path` opt-out; schema unchanged
- [x] wheel + sdist content audit (no fixtures, tests, tools or local files)
- [x] Clean-room install test: wheel + sdist in a fresh venv, secrets and
      privacy verified from an installed copy (not the source tree)
- [x] 265-test regression suite, including the 13 historical defects, 22
      baseline tests, 34 baseline-security / Git-Diff end-to-end tests and 6
      duplicate-conflict / `--no-baseline` display regressions (conflicting
      baseline configuration fails closed; real keys still block)
- [x] Honest tool-verification matrix in the README
- [x] Stable CI exit codes (`0/1/2/3/4/5`) and a configurable blocking threshold
      (`--fail-on`), so a `CRITICAL` finding can never exit `0`
- [x] Staged report writing (`fsync` + `os.replace`, rollback of the pair) so a
      failed write never leaves a new report beside a stale one
- [x] First-user documentation: 15-page user guide, CLI reference, CI/CD
      workflow, contributing and security policies, issue/PR templates

## Next (v0.2.0) — highest value first

- [x] **GitHub Actions integration.** `action.yml` (composite, no dependencies)
      wraps `run.py scan` with CLI exit codes intact and exposes JSON/Markdown/
      SARIF paths. `.github/workflows/action-smoke.yml` passes on GitHub-hosted
      Ubuntu and Windows runners (run 49758458938). Uploading is deliberately
      **not** part of the action; handoff to code scanning stays in the user's
      workflow.
- [x] **SARIF output.** `openproof scan --sarif PATH` writes SARIF 2.1.0 JSON
      locally from the same real findings as the JSON report (rules
      de-duplicated, severities mapped honestly, default path privacy, clean
      scans emit `results: []`). Handing the local file to GitHub code scanning
      is left to the user's workflow (the action writes local files only).
- [x] **Baseline / history.** `openproof scan --baseline PATH` writes a
      checksum-sealed local JSON snapshot of real findings; `--since-baseline
      PATH` verifies it and lets only genuinely new finding IDs reach the gate
      (known ones stay as `status: known` in report metrics). Default path
      privacy applies; tampering fails closed with exit `5`. All six CI checks
      passed on `a2992fc` (runs 49766540185 / 49766540068).
- [x] **Pull Request mode.** `openproof scan --since <sha>` scans from the git
      repository root, filters findings to changed files (no sub-directory
      rebase miss), and `--format pr-comment` renders a redacted Markdown
      comment locally with no GitHub API call. Real git fixtures pass; all CI
      and action-smoke jobs passed on `d106b7d` (runs 49784430349 / 49784430536).
- [x] **Agent verification hook.** `openproof install-hook` is an explicit,
      idempotent, reversible opt-in; `openproof hook` reuses `scan --since HEAD
      --format pr-comment --no-report`, so changed-file scope, redaction and
      exit codes are the same code as PR mode. Findings block the commit.
      Real git fixtures (including a real `git commit`) pass; all six CI jobs
      passed on `17cd910` (runs 49817262127 / 49817262051).

- [x] **Result explainability.** `openproof scan --format explain` emits a
      versioned `openproof.explain/1.0` JSON document built from real findings:
      rule source, severity basis, redacted evidence, honest location status,
      verification steps and accurate baseline / `--since` suppression paths.
      Existing formats, schemas and exit codes are unchanged. Six real-fixture
      tests pass; all six CI jobs passed on `fe2cdf7` (runs 49822442676 /
      49822442604).

- [x] **Multi-project batch scanning.** `openproof batch` takes explicit paths
      or a UTF-8 `--targets` manifest, scans each target in isolation with
      bounded concurrency (`1..8`), and emits a deterministic redacted
      `openproof.batch/1.0` summary in text/JSON/explain/SARIF. Failures are
      recorded, never silently passed; blocking findings outrank incomplete
      targets. 16 real-fixture tests (10 subtests) pass; all six CI jobs passed
      on `77f629d` (runs 49828211857 / 49828211784).

- [x] **Local history and trends.** Explicit `openproof history record|aggregate|clear`
      turns real scan/batch/explain JSON into redacted local JSONL records and a
      deterministic `openproof.trends/1.0` aggregate. The bundled React workbench
      gains a Trends page (no new npm package) for timeline, severity mix, top
      rules and target comparison; data is local-only and never uploaded.
      10 real-fixture tests and 8 browser checks pass; all six CI jobs passed on
      `4d8bce0` (runs 49839344729 / 49839344684).
- [x] **Multi-language & config credential rules.** Additive built-in rules for
      real credentials in `.env`, YAML/JSON/TOML/INI/properties config, CI
      variable files and common-language hardcoded assignments. Six
      high-confidence token rules and two `MEDIUM/possible` heuristic rules,
      with placeholder/test-fixture downgrade and an entropy floor to keep
      false positives low. 37 real-fixture tests pass; all six CI jobs passed
      on `9ee21d0` (runs 50049542245 / 50049542236).
- [x] **MCP server (stdio).** Independent stdlib entry point `python -m
      openproof.mcp_server` speaking newline-delimited JSON-RPC 2.0, exposing
      scan / explain / SARIF / batch / history-record / history-aggregate as
      six MCP tools that call the CLI's own module functions. No SDK, no
      subprocess, no protected-kernel change; stdout carries only ASCII-safe
      protocol frames, diagnostics to stderr, redaction unchanged. 25 real
      stdio/unit tests; WorkBuddy/Claude/Cursor config snippets included.
      All six CI jobs passed on `5e9a472` (runs 50058024153 / 50058024227).
- [x] **Community trust infrastructure.** Repository-local contributor and
      security docs plus GitHub issue forms: English/Chinese CONTRIBUTING and
      SECURITY, four issue forms (`bug_report` / `feature_request` /
      `good_first_issue` / `config`), honest comparison matrices against
      gitleaks / detect-secrets / TruffleHog (verifiable facts only, no
      benchmark numbers), and an 8-item good-first-issues candidate list.
      No functional change; no GitHub issue/label/milestone created.
      All six CI jobs passed on `d09c254` (runs 50062008910 / 50062008939).

## Later (v0.3+)

6. Plugin mechanism for custom analyzers (third-party check modules).
7. More languages: Rust (clippy), Java (spotbugs), Ruby (brakeman).

## Deferred — presentation & storytelling (after the feature set is stable)

> Parked on purpose. Do not start until v0.2.0 features (baseline, PR mode,
> agent verification hook) are implemented and validated. Rationale: screenshots
> and UI wiring churn if the underlying modules are still moving.

- [ ] **Web UI that shows what each module actually does.** The current web
      interface does not make each module's job visible (git diff, secrets,
      static analysis, dependency audit, safe test, risk engine, external
      tools, baseline, SARIF). Target: a module map plus a per-run view that
      ties each finding to the module/step that produced it, read-only from
      local reports, no upload. Depends on the module set being stable.
- [ ] **Repo showcase docs that show what the platform looks like.** README
      and public docs lack real screenshots and an end-to-end walkthrough.
      Target: real captured screenshots, a module architecture diagram, a
      sample JSON/SARIF report excerpt, and a short demo — all generated from
      a real scan. Deferred until the UI above is settled so captures stay
      current.
- [ ] **Context handoff helper (semi-automatic).** Reduce long-session
      "context compaction" cost by emitting a self-contained `HANDOFF.md`
      (commit/sync status, verified-done list, open risks, next task, explicit
      non-goals) plus a copy-ready prompt for a fresh conversation. Reference
      ideas (all MIT/Apache-2.0, low-star niche): `rosehgal/handoff`,
      `who96/claude-code-context-handoff`, `pkmdev-sec/claude-max-context`,
      `JacksenHu/DevCTX`, `yangchenghan2515/claude-handover` — hook-capture →
      disk snapshot → new-session inject. **Hard boundary:** one-click
      *automatic* new-conversation creation requires host hook / session APIs;
      WorkBuddy exposes none publicly, so only the semi-automatic form is
      achievable here. Do not claim automatic injection. Revisit if the host
      adds hooks.

## Explicit non-goals for MVP

- No paid AI API, no telemetry, no cloud service, no code upload.
- No auto-fixing of source code.
- No arbitrary test script execution.


---

<a id="roadmap-简体中文"></a>

# 路线图

[English](#roadmap-english) | [简体中文](#roadmap-简体中文)

## MVP（v0.1.0）—— 已完成

- [x] Git diff 分析（工作区、已暂存、基准分支；Unicode/空格路径）
- [x] 密钥检测（gitleaks + 内置正则回退，证据脱敏）
- [x] 静态分析分派（ruff / bandit / go vet / eslint）
- [x] 依赖审计分派（npm audit / pip-audit / osv-scanner）
- [x] 安全的测试执行（pytest / go test / npm test 允许清单）
- [x] 带明确规则和覆盖率的风险引擎
- [x] Markdown + 版本化 JSON 报告
- [x] 零依赖 CLI、unittest 套件、真实 git 夹具

## 发布加固（v0.1.0-rc1）—— 已完成

- [x] Apache-2.0 `LICENSE`、license-expression 元数据、第三方审计
- [x] 路径隐私默认开启；`--include-path` 退出保护；schema 不变
- [x] wheel + sdist 内容审计（无夹具、测试、工具或本地文件）
- [x] 干净环境安装测试：wheel + sdist 在全新 venv 中，从安装副本（而非源码树）
      验证密钥与隐私
- [x] 265 项测试的回归套件，包括 13 个历史缺陷、22 项 baseline 测试、
      34 项 baseline 安全 / Git Diff 端到端测试，以及 6 项重复冲突 /
      `--no-baseline` 显示回归（冲突的 baseline 配置安全地失败；真实 key
      仍会阻断）
- [x] README 中诚实的工具验证矩阵
- [x] 稳定的 CI 退出码（`0/1/2/3/4/5`）和可配置阻断阈值（`--fail-on`），
      使 `CRITICAL` 发现绝不退出 `0`
- [x] 暂存式报告写入（`fsync` + `os.replace`，成对回滚），使失败的写入
      绝不会留下新报告挨着旧报告
- [x] 首用户文档：15 页用户指南、CLI 参考、CI/CD 工作流、贡献与安全策略、
      issue/PR 模板

## 下一步（v0.2.0）—— 价值从高到低

- [x] **GitHub Actions 集成。** `action.yml`（composite，无额外依赖）封装
      `run.py scan`，保持 CLI 退出码语义并输出 JSON/Markdown/SARIF 文件路径；
      `.github/workflows/action-smoke.yml` 在 GitHub 官方 Ubuntu 与 Windows runner
      上真跑通过（run 49758458938）。上传刻意不属于 action；交给 code scanning
      仍由用户自己的 workflow 完成。
- [x] **SARIF 输出。** `openproof scan --sarif PATH` 从与 JSON 报告相同的
      真实发现生成本地 SARIF 2.1.0 JSON（规则去重、严重度如实映射、默认
      路径隐私、干净扫描输出 `results: []`）。把本地文件交给 GitHub code scanning
      由用户自己的 workflow 完成（action 只写本地文件）。
- [x] **Baseline / 历史。** `openproof scan --baseline PATH` 把真实发现写入
      带校验和的本地 JSON 快照；`--since-baseline PATH` 校验后只让真正新增的
      发现 ID 进入门禁（已知项以 `status: known` 留在报告 metrics）。默认路径
      隐私生效；篡改以退出 `5` 安全失败。`a2992fc` 的六项 CI 检查全绿
      （run 49766540185 / 49766540068）。
- [x] **Pull Request 模式。** `openproof scan --since <sha>` 从 git 仓库根扫描，
      只保留变更文件中的发现（不重定位路径，规避子目录漏报）；`--format
      pr-comment` 在本地渲染脱敏 Markdown 评论，不调用 GitHub API。真实 git 夹具
      通过；`d106b7d` 的 CI 与 action-smoke 全部 job 成功（runs 49784430349 /
      49784430536）。
- [x] **Agent 验证钩子。** `openproof install-hook` 是显式、幂等、可逆的启用动作；
      `openproof hook` 复用 `scan --since HEAD --format pr-comment --no-report`，
      因此变更范围、脱敏和退出码与 PR 模式是同一份代码。命中发现即拒绝提交。
      真实 git 夹具（含真实 `git commit`）通过；`17cd910` 的 6 个 CI job 全绿
      （runs 49817262127 / 49817262051）。

- [x] **结果可解释性。** `openproof scan --format explain` 输出带版本的
      `openproof.explain/1.0` JSON 文档，内容全部来自真实发现：规则来源、严重度依据、
      脱敏证据、如实的位置状态、核验步骤，以及准确的 baseline / `--since` 抑制路径。
      现有格式、schema 与退出码均不变。六项真实夹具测试通过；`fe2cdf7` 的 6 个 CI job
      全绿（runs 49822442676 / 49822442604）。

- [x] **多项目批量扫描。** `openproof batch` 接收显式路径或 UTF-8 `--targets`
      清单，以有上限的并发（`1..8`）隔离扫描每个目标，输出确定性、脱敏的
      `openproof.batch/1.0` 汇总，支持 text/JSON/explain/SARIF。失败如实记录，
      绝不静默 PASS；阻断发现优先于不完整目标。16 项真实夹具测试（10 个子测试）通过；
      `77f629d` 的 6 个 CI job 全绿（runs 49828211857 / 49828211784）。

- [x] **本地历史与趋势。** 显式 `openproof history record|aggregate|clear` 把真实的
      scan/batch/explain JSON 转为脱敏本地 JSONL 记录与确定性 `openproof.trends/1.0`
      聚合文档。随包 React 工作台新增趋势页（不新增 npm 包），展示时间轴、严重度
      分布、Top 规则与目标对比；数据仅本地、绝不上传。10 项真实夹具测试与 8 项
      浏览器检查通过；`4d8bce0` 的 6 个 CI job 全绿（runs 49839344729 / 49839344684）。

- [x] **多语言与配置凭证规则。** 增量式内置规则，识别 `.env`、YAML/JSON/TOML/INI/properties
      配置、CI 变量文件与常见语言硬编码赋值中的真实凭证。6 条高置信 token 规则与 2 条
      `MEDIUM/possible` 启发式规则，配合占位符/测试夹具降级与熵下限控制误报。
      37 项真实夹具测试通过；`9ee21d0` 的 6 个 CI job 全绿（runs 50049542245 / 50049542236）。

- [x] **MCP 服务器（stdio）。** 独立标准库入口 `python -m openproof.mcp_server`，
      使用换行分隔的 JSON-RPC 2.0，把 scan / explain / SARIF / batch / 历史记录 /
      历史聚合暴露为六个 MCP 工具，直接调用 CLI 的模块级函数。无 SDK、无子进程、
      不改动受保护 kernel；stdout 只承载 ASCII-safe 协议帧，诊断走 stderr，脱敏不变。
      25 项真实 stdio/单元测试；含 WorkBuddy/Claude/Cursor 配置片段。
      `5e9a472` 的 6 个 CI job 全绿（runs 50058024153 / 50058024227）。
- [x] **社区信任基础设施。** 仓库内的贡献者与安全文档，以及 GitHub issue forms：
      中英 CONTRIBUTING 与 SECURITY、四个 issue 表单（`bug_report` /
      `feature_request` / `good_first_issue` / `config`）、对标 gitleaks /
      detect-secrets / TruffleHog 的诚实对比矩阵（只写可查证事实、无 benchmark 数字），
      以及 8 条新手友好任务候选清单。无功能改动；未在 GitHub 创建 issue / 标签 / milestone。
      `d09c254` 的 6 个 CI job 全绿（runs 50062008910 / 50062008939）。

## 后续（v0.3+）

6. 插件机制，支持自定义分析器（第三方检查模块）。
7. 更多语言：Rust（clippy）、Java（spotbugs）、Ruby（brakeman）。

## 延后 —— 展示与传播（待功能集稳定后）

> 刻意搁置。等 v0.2.0 各项（baseline、PR 模式、agent 验证钩子）实现并验证后再启动。
> 理由：底层模块仍在变动时，截图与界面接线会反复返工。

- [ ] **能直观看到每个模块作用的网页界面。** 现有网页界面无法直观呈现各模块
      （git diff、密钥检测、静态分析、依赖审计、安全测试、风险引擎、外部工具、
      baseline、SARIF）分别做了什么。目标：模块地图 + 单次运行视图，把每条发现
      关联到产出它的模块/步骤；只读本地报告，不上传。依赖模块集先稳定。
- [ ] **能展示平台真实样貌的仓库宣传文档。** README 与公开文档缺少真实截图和
      端到端演示。目标：真实截取的界面图、模块架构图、样例 JSON/SARIF 报告片段、
      简短 demo——全部来自真实扫描。等上面的界面定型后再做，避免截图过时。
- [ ] **上下文交接助手（半自动）。** 为降低长对话"上下文整理"消耗，产出自包含
      的 `HANDOFF.md`（commit/同步状态、已验收清单、未决风险、下一步、本轮边界）
      + 可直接复制的提示词，用于新开对话继承。参考项目（均 MIT/Apache-2.0、
      低星细分赛道）：`rosehgal/handoff`、`who96/claude-code-context-handoff`、
      `pkmdev-sec/claude-max-context`、`JacksenHu/DevCTX`、
      `yangchenghan2515/claude-handover`——共性为 hook 捕获 → 落盘快照 →
      新会话注入。**硬边界**：真正"一键自动新建对话"需要宿主的 hook / 会话 API，
      WorkBuddy 目前未公开提供，因此此处只能做半自动形式；不得声称能自动注入。
      若宿主后续开放 hook 再重新评估。

## MVP 明确不做的事

- 不用付费 AI API、无遥测、无云服务、不上传代码。
- 不自动修复源码。
- 不执行任意测试脚本。
