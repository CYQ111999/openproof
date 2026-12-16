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
- [ ] **Pull Request mode.** `openproof scan --base main` already exists; add
      a `--since <sha>` and a compact PR comment renderer.

## Later (v0.3+)

5. AI-Agent verification hook: run OpenProof automatically after an agent edits code.
6. Plugin mechanism for custom analyzers (third-party check modules).
7. More languages: Rust (clippy), Java (spotbugs), Ruby (brakeman).
8. Multi-project batch scanning via a config file.
9. sarif-trend dashboard (local HTML) for quality over time.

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
- [ ] **Pull Request 模式。** `openproof scan --base main` 已存在；增加
      `--since <sha>` 和紧凑的 PR 评论渲染器。

## 后续（v0.3+）

5. AI agent 验证钩子：agent 改完代码后自动运行 OpenProof。
6. 插件机制，支持自定义分析器（第三方检查模块）。
7. 更多语言：Rust（clippy）、Java（spotbugs）、Ruby（brakeman）。
8. 通过配置文件实现多项目批量扫描。
9. sarif-trend 仪表盘（本地 HTML），展示质量随时间的变化。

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

## MVP 明确不做的事

- 不用付费 AI API、无遥测、无云服务、不上传代码。
- 不自动修复源码。
- 不执行任意测试脚本。
