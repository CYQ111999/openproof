# OpenProof 第一批接入计划：项目组合、优先级与验收

- 文档类型：**执行计划**（可据此排期，不含宏观愿景）
- 版本：v1.0（2026-12-14）
- 前置：`OPENPROOF-OPEN-SOURCE-CODE-AUDIT.md`（入口与契约）、`OPENPROOF-INTEGRATION-DECISIONS.md`（待裁决项）
- 证据等级：**[A]** 实测/注册表实际返回 · **[B]** 官方文档 · **[D]** 推断/估算

---

## 0. 三个原则先立住

1. **按"能力"划模块，不按"项目"划模块。** 用户要的是"能审代码"，不是"装了 PR-Agent"。一个模块可以由两个项目组合（docs），也可以只有一个（review）。
2. **一个模块只有一个主引擎。** 出现两个主引擎就说明该拆模块或该选一个。
3. **首批只接"输入清晰、输出结构化、不改工作区"的项目。** 会改工作区的（Aider）先不进——它需要的隔离与快照成本，比它带来的价值高。

---

## 1. 模块组合总览

```
┌─ 平台底座（自研，无第三方）────────────────────────────────┐
│  module manifest · run_dir · Envelope · events.jsonl        │
│  evidence 内容寻址 · 权限声明 · 许可登记 · MCP stdio 客户端  │
└────────────────────────────────────────────────────────────┘
        │                │               │            │
   ┌────▼────┐     ┌─────▼─────┐   ┌─────▼────┐  ┌────▼─────┐
   │ verify  │     │  review   │   │   docs   │  │ analysis │
   │ (内核)  │     │ PR-Agent  │   │ MarkItDown│  │  DuckDB  │
   │ pytest  │     │  (主引擎) │   │  +Docling │  │ (主引擎) │
   │coverage │     └───────────┘   │  (路由)   │  └──────────┘
   │diff-cover│                    └───────────┘
   └─────────┘
   ┌─────────┐     ┌───────────┐
   │ browser │     │  connect  │
   │Playwright│    │ 自研(无开源│
   │   MCP   │     │  主引擎)  │
   └─────────┘     └───────────┘
```

| 模块 | 主引擎 | 辅助 | 是否改工作区 | 首批 |
|---|---|---|---|---|
| `verify` | 自研内核（已有） | pytest / coverage / **diff-cover** / 既有 gitleaks·osv-scanner | 否（只读 + 独立执行） | ✅ W1 |
| `connect` | 自研（读 transcript、生成交接包、MCP 客户端） | 无 | 否 | ✅ W1 |
| `review` | **PR-Agent** | — | 否（只读 + 输出评论） | ✅ W2 |
| `docs` | **MarkItDown**（快路径）→ **Docling**（精路径，按需） | — | 否 | ✅ W3 |
| `browser` | **Playwright MCP** | Playwright（MCP 内部自带） | 否（操作外部网页） | ✅ W4 |
| `analysis` | **DuckDB** | 前端 ECharts（UI 层，不算模块） | 否 | ✅ W5 |

**组合与去重结论**：

- **组合**：`docs` = MarkItDown + Docling（**路由**，不是并列跑两次）；`verify` = 内核 + pytest + coverage + diff-cover（**流水线**）。
- **重复但都留**：文档两件套（快 vs 精）、静态检查 semgrep vs ruff（按语言分工）。
- **主引擎/插件**：`docs` 主引擎是 MarkItDown，Docling 是"重活插件"；`review` 只有 PR-Agent，没有第二引擎。
- **只借鉴不接入**：LangGraph（借状态模型）、Kestra（借 YAML 声明式思路）、Firecracker/gVisor（借隔离分级）、Skyvern（借失败模式清单，AGPL 不用代码）。
- **不改源码直接跑**：本批 5 个第三方（PR-Agent / MarkItDown / Docling / Playwright MCP / DuckDB）**全部零改造**，只做参数与产物适配。

---

## 2. 优先接入的 7 项（按实施顺序）

### #1 diff-cover（+ coverage.py）：把覆盖率收敛到"改动的行"

| 项 | 内容 |
|---|---|
| 解决什么 | "新增 200 行，只测了 10 行"这件事，全项目覆盖率完全看不出来 |
| 为什么值得 | 变更级验证的核心数字；自研成本极高（需解析 XML + 映射 diff hunk），工具成熟 |
| 复用 | `coverage xml` 产 XML → `diff-cover coverage.xml --compare-branch=<ref> --json-report <p>` 产 JSON |
| 接入难度 | **低**（两个 CLI，输出可解析） |
| 许可 | Apache-2.0 / Apache-2.0 [B] |
| 工作量 | 1–2 人日（含无远端分支的降级路径）[D] |
| 依赖 | `verify` 内核的 git 归因区间 |
| 演示效果 | 详情页显示"本次改动 137 行，覆盖 41 行（30%）"，点开看未覆盖行号 |
| 验收 | ①改 10 行、测 3 行 → 报告 30%±0；②无覆盖率文件 → `coverage_scope=SKIPPED` 而非 0%；③仓库无远端分支 → 降级为"与 HEAD 比较"并明示 |

### #2 MarkItDown：文档入口

| 项 | 内容 |
|---|---|
| 解决什么 | PDF/Word/Excel/PPT 进不了流水线（模型与人都读不了二进制） |
| 为什么值得 | 一条命令、一个输出文件、无模型权重、Python 3.10+、MIT [B] |
| 复用 | `markitdown <file> -o <out.md>`；库级 `convert_local()` 更窄更安全 |
| 接入难度 | **最低**（首批里最省事的） |
| 许可 | MIT（README 未标，需读 LICENSE，见审计 U-2） |
| 工作量 | 1 人日 [D] |
| 依赖 | W0 底座（run_dir + Envelope） |
| 演示效果 | 拖入 PDF → 30 秒后得到 Markdown + 可定位的原文页 |
| 验收 | ①PDF/DOCX/XLSX 各 1 个成功；②损坏文件 → `ERROR` 且文案说明原因；③产物哈希可复算 |

### #3 Docling：文档精路径

| 项 | 内容 |
|---|---|
| 解决什么 | 复杂版面、表格、扫描件——MarkItDown 明显力不从心 |
| 为什么值得 | 代码 MIT + LF AI & Data 治理 + 有 `DoclingDocument` 中间表示（可引用到页/框）；还自带 HTTP 服务与 MCP server [B] |
| 复用 | `docling <file> --to json --to md --output <dir>`，JSON 无损、MD 可读 |
| 接入难度 | 中（模型权重、首启耗时、版本锁） |
| 许可 | 代码 MIT / **模型各自许可**（需逐个确认）[B] |
| 工作量 | 2–3 人日 [D] |
| 依赖 | #2 的路由（先跑 MarkItDown，质量不足才升级） |
| 演示效果 | 同一份扫描版 PDF：MarkItDown 出乱码级文本，Docling 出带表格结构的 Markdown |
| 验收 | ①同一 PDF 两条路径都跑，可对比质量；②权重未就绪 → `SKIPPED` 并给"如何准备"提示；③版本锁 `<2.159` 生效 |

### #4 PR-Agent：AI 代码审查

| 项 | 内容 |
|---|---|
| 解决什么 | 人工看 diff 慢；现有 OpenProof 只有规则型检查，没有"语义级意见" |
| 为什么值得 | 唯一成熟的开源 PR 审查引擎；**支持 `git_provider=local` 与 `plain-diff`，不必连 GitHub** [B] |
| 复用 | `pr-agent --pr_url <x> review`，`publish_output=false` 时只在本地打印；Action 模式有 JSON 输出 [B] |
| 接入难度 | 中（LLM key、配置项多、输出需归一化） |
| 许可 | MIT（社区维护、正在移交基金会 → 锁版本）[B] |
| 工作量 | 3–4 人日 [D] |
| 依赖 | W0 底座；无 verify 也可独立跑 |
| 演示效果 | 对本地 diff 出 3–5 条带文件/行号的意见，每条可点开看依据 |
| 验收 | ①本地仓库（无 PR）能跑出结果；②无 LLM key → `SKIPPED` 且说明缺哪个变量；③输出映射后 `rows[].key` 全部在 manifest `outputs` 内；④**AI 意见与规则型 finding 在 UI 上不得同级混排** |

### #5 Playwright MCP：浏览器能力

| 项 | 内容 |
|---|---|
| 解决什么 | Agent 要能干"打开网页、填表、截图、抓数据"的活 |
| 为什么值得 | 无障碍树快照（非像素）+ 产物落盘 + stdio/HTTP 双传输；Apache-2.0 [A] |
| 复用 | `npx @playwright/mcp@latest --headless --output-dir <dir>`，内核用自写 MCP 客户端驱动（**已实测协议层可行** [A]） |
| 接入难度 | 中高（需 MCP 客户端、Node 20+、浏览器二进制） |
| 许可 | Apache-2.0（`npm view license` 实际返回）[A] |
| 工作量 | 4–5 人日 [D] |
| 依赖 | 底座 + MCP 客户端（自研，约 60 行核心 + 重连/超时） |
| 演示效果 | 给一条自然语言任务 → 打开页面 → 截图 + 结构化快照 + 动作日志三件证据 |
| 验收 | ①`initialize`/`tools/list`/`tools/call` 全通；②服务崩溃 → `ERROR` 不挂死；③截图与哈希落 run_dir；④**版本 `0.0.x`，UI 标"实验性"** |

### #6 DuckDB：数据分析

| 项 | 内容 |
|---|---|
| 解决什么 | CSV/Parquet/JSON 的统计与聚合，不该让模型"读表格猜数字" |
| 为什么值得 | 单二进制、零服务、`-json` 直接出结构化结果、MIT [B] |
| 复用 | `duckdb :memory: -json -c "<sql>"`；只当外部 CLI 用，**不装进内核** |
| 接入难度 | 低（但"把问题翻译成 SQL"是产品的活，不是工具的活） |
| 许可 | MIT |
| 工作量 | 2–3 人日 [D] |
| 依赖 | 底座；建议放在 UI 之后（否则没有地方展示图表） |
| 演示效果 | 上传 CSV → 问"按月汇总" → 表格 + 柱图 + 可复现的 SQL |
| 验收 | ①`-json` 结果可解析；②SQL 报错 → `ERROR` 且回显原始错误；③**展示 SQL 原文**（否则结果不可复核） |

### #7 自研：MCP stdio 客户端（协议能力，不是模块）

| 项 | 内容 |
|---|---|
| 解决什么 | 让内核能接任何 MCP 工具（浏览器、文档、未来第三方），而不引入 Python 依赖 |
| 为什么值得 | 本轮**已实测**：纯标准库可完成 `initialize → tools/list → tools/call` [A] |
| 复用 | 标准库 `subprocess` + 线程读 stdout + `id` 匹配 |
| 接入难度 | 中（协议简单，工程细节多：超时、进程退出、半包、并发调用） |
| 工作量 | 2–3 人日 [D] |
| 依赖 | 无 |
| 验收 | ①与 mock 服务全流程通（已过）；②与真 `@playwright/mcp` 通；③服务中途退出 → `ERROR` + 残留进程清理 |

---

## 3. 波次与出口标准

```
W0 底座        5–8 人日   manifest 校验 · run_dir · Envelope · 证据复算 · 许可登记 · doctor
   ↓
W1 verify+#1   6–8 人日   变更级验证跑通 + diff-cover 接入
   W1 connect  5–7 人日   并行：transcript → Task/Event → 交接包
   ↓
W2 review(#4)  3–4 人日   PR-Agent 本地模式跑通
   W2 UI v1    8–12 人日  三页最小形态（见 MVP 文档）
   ↓
W3 docs(#2#3)  3–4 人日   MarkItDown → Docling 路由
   ↓
W4 browser(#5#7) 6–8 人日 MCP 客户端 + 浏览器适配器
   ↓
W5 analysis(#6) 2–3 人日  DuckDB + 图表
```

**出口标准（缺一条不进下一波）**：

1. 该模块在**无人工干预**下可从 UI 触发并完成一次真实任务；
2. 缺失依赖 / 无凭证 / 超时 → 状态是 `SKIPPED`/`ERROR`，**绝不出现 PASS**；
3. 产物哈希可复算，证据能在详情页点开看到原文；
4. 有 1 个自动化测试守着"失败路径"，不只测 happy path。

**为什么 W1 是 verify + connect 两条一起**：单独 verify 只是"又一个检查工具"，单独 connect 只是"又一个监控面板"。两条合起来才能演示产品的核心命题——**Agent 干的活，可被独立验证，并且能带着证据交接给下一个 Agent**。UI v1 放在 W2 而不是最后，是因为**没有界面的平台无法被评判**，也最容易让内核长出"只有开发者才懂"的接口。

---

## 4. 工作量与风险

| 模块 | 工作量[D] | 主要风险 | 缓解 |
|---|---|---|---|
| W0 底座 | 5–8 | 容易做厚（顺手做数据库/队列/调度器） | 硬上限 8 人日，超了砍功能 |
| verify | 6–8 | 快照完整性的已知边界（见既有设计） | 边界写进文案，不假 PASS |
| connect | 5–7 | 各家 transcript 格式不一 | 只支持 2 种格式起步，其余 `SKIPPED` |
| review | 3–4 | 上游治理变更、LLM 成本 | 锁版本 + 健康检查 + 调用上限 |
| docs | 3–4 | 模型权重体积、版本迭代快 | 锁精确版本 + 权重预检 |
| browser | 6–8 | `0.0.x` 不稳定、浏览器二进制 | 标"实验性" + 崩溃不挂死 |
| analysis | 2–3 | 自然语言→SQL 出错 | 永远展示 SQL 原文 |

**总工作量[D]：约 40–62 人日**（不含 UI 打磨与测试补强）。这是估算，不是实测——本轮未写任何生产代码。

---

## 5. 明确不做（防止范围蔓延）

- ❌ 不接 Temporal / Airflow / n8n / Dify（运维面或许可问题，见决策文档）
- ❌ 不接 Aider 作为首批（会改工作区，需 worktree 隔离 + 双快照）
- ❌ 不接任何向量库 / RAG 平台（无真实需求驱动）
- ❌ 不自研 OCR、不自研 PDF 解析、不自研浏览器驱动
- ❌ 不做"通用工作流画布"（在有 3 个真实模块之前，画布只会是装饰）
- ❌ 不做多 Agent 自主协作（先做"能交接"，再谈"能协作"）
