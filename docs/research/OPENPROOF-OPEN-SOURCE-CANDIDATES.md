# OpenProof 开源候选项目评估清单

- 文档类型：候选池 + 统一评分 + A/B/C/D 分类
- 版本：v1.0（2026-12-14）
- 配套：`OPENPROOF-OPEN-SOURCE-ECOSYSTEM-MAP.md`（领域地图）、`OPENPROOF-PLATFORM-INTEGRATION-STRATEGY.md`（接入方式）
- 证据等级：**[A]** 实测/源码 · **[B]** 官方仓库/文档 · **[D]** 推断 · **[H]** 未验证
- 重要：**评分为 [D] 主观加权结果**，用于排序而非定论；许可证与维护状态标注了核实情况，`待核实` 项在正式引入前必须复核 LICENSE 原文

---

## 1. 评分体系

### 1.1 八个维度（1–5 分）

| 维度 | 权重 | 5 分含义 | 1 分含义 |
|---|---|---|---|
| 功能完整度 | 15% | 覆盖该能力 80%+ 场景，开箱可用 | 只解决一个点 |
| 技术成熟度 | 15% | 生产验证充分、接口稳定、有测试 | 实验性/频繁破坏性变更 |
| 社区活跃度 | 10% | 近 90 天持续提交 + 活跃 issue | 半年无动静 |
| 维护可靠性 | 15% | 有明确维护者/公司背书，版本节奏稳定 | 单人弃坑风险 |
| 集成易度（反向） | 15% | CLI/HTTP + JSON，零改造接入 | 需改上游或深度嵌入 |
| 二次开发成本（反向） | 10% | 无需改代码即可用 | 必须 fork 才能用 |
| 许可证友好度 | 10% | MIT/Apache-2.0 | 专有/源码可见/AGPL 核心 |
| 与 OpenProof 契合度 | 10% | 直接服务"可信交付"主线 | 边缘功能 |

**反向维度**：集成易度、二开成本是"越高越好"（易=5）。

### 1.2 硬门槛（不满足直接 D，不参与加权）

- G1：许可证不属于允许集合，且无法通过"独立进程外部依赖"隔离；
- G2：无法实际运行（无 CLI/API/SDK，或必须云服务）；
- G3：引入后要求内核增加必装依赖（违背零依赖原则）；
- G4：与已有 A 类项目功能重复度 >80%，且无显著优势。

### 1.3 分档

| 档 | 加权分 | 含义 | 处置 |
|---|---|---|---|
| **A** | ≥ 4.0 | 直接集成 | 进入首批路线图，写适配器 |
| **B** | 3.3–3.9 | 轻量适配 | 有条件接入（独立 venv/服务） |
| **C** | 2.6–3.2 | 借鉴设计/部分代码 | 不引入依赖，自研最小实现 |
| **D** | < 2.6 或触发硬门槛 | 暂不采用 | 记录理由，定期重评 |

---

## 2. 总表（按领域）

> 分数列顺序：功能 / 成熟 / 活跃 / 维护 / 集成 / 二开 / 许可 / 契合 → 加权

### 2.1 Agent 与协作

| 项目 | 许可 | 分数 | 加权 | 档 |
|---|---|---|---|---|
| LangGraph | MIT | 5/5/5/5/2/3/5/4 | 4.20 | **A***（仅借鉴，不进依赖） |
| CrewAI | MIT | 4/4/4/4/3/3/5/3 | 3.70 | B |
| Microsoft Agent Framework | MIT | 5/4/4/5/2/2/5/2 | 3.60 | C（生态绑定） |
| OpenAI Agents SDK | MIT | 3/4/5/5/3/4/5/2 | 3.70 | C |
| Google ADK | Apache-2.0 | 4/4/4/4/2/3/5/2 | 3.50 | C |
| OpenHands | MIT | 4/4/5/4/2/2/5/3 | 3.60 | C |
| SWE-agent | MIT | 3/4/4/3/3/3/5/3 | 3.45 | C |
| Aider | Apache-2.0 | 4/4/4/4/3/4/5/3 | 3.85 | C |

\* LangGraph 分高但**不作为依赖**：只借鉴其"图 + checkpoint + interrupt"的状态模型（我们的 Task 状态机与之同构）。

### 2.2 AI 编程与审查

| 项目 | 许可 | 分数 | 加权 | 档 |
|---|---|---|---|---|
| PR-Agent | MIT | 4/4/4/3/5/5/5/5 | 4.35 | **A** |
| Ruff | MIT | 3/5/5/5/5/5/5/4 | 4.60 | **A** |
| Semgrep OSS | LGPL-2.1 | 5/5/5/4/4/5/3/5 | 4.50 | **A**（独立进程） |
| tree-sitter | MIT | 4/5/4/5/3/2/5/4 | 4.05 | B（绑定有编译成本） |
| CodeQL | 专有 | 5/5/4/5/2/1/1/4 | 3.50 | D（硬门槛 G1） |

### 2.3 测试与验证

| 项目 | 许可 | 分数 | 加权 | 档 |
|---|---|---|---|---|
| pytest | MIT | 5/5/5/5/5/5/5/5 | 5.00 | **A**（已在用） |
| coverage.py | Apache-2.0 | 4/5/5/5/5/5/5/5 | 4.85 | **A** |
| diff-cover | Apache-2.0 | 4/4/3/4/5/5/5/5 | 4.35 | **A** |
| pytest-testmon | MIT | 3/4/3/4/4/4/5/4 | 3.80 | B |
| mutmut / cosmic-ray | BSD/MIT | 3/3/3/3/3/3/5/3 | 3.25 | C |
| Skylos | Apache-2.0 | 3/3/4/3/4/3/5/5 | 3.70 | C（竞品，借鉴规则清单） |

### 2.4 工作流与编排

| 项目 | 许可 | 分数 | 加权 | 档 |
|---|---|---|---|---|
| Temporal | MIT | 5/5/5/5/2/3/5/3 | 4.05 | B（V2） |
| Prefect | Apache-2.0 | 4/5/5/4/3/3/5/2 | 4.00 | C（借鉴 API 手感） |
| Kestra | Apache-2.0 | 4/4/5/4/3/3/5/2 | 3.85 | C（YAML schema 参考） |
| Dagster | Apache-2.0 | 4/4/4/4/2/2/5/1 | 3.50 | D |
| Airflow | Apache-2.0 | 5/5/5/5/1/2/5/1 | 3.75 | D（过重） |
| Argo Workflows | Apache-2.0 | 4/5/4/5/1/2/5/1 | 3.60 | D（需 K8s） |
| Windmill | AGPL-3.0 + 专有镜像 | 4/4/4/4/3/3/2/2 | 3.35 | D（许可） |
| n8n | Sustainable Use | 5/5/5/4/4/4/1/2 | 4.00 | D（非 OSI） |
| Node-RED | Apache-2.0 | 3/4/3/4/4/4/5/1 | 3.60 | C |

### 2.5 浏览器与计算机操作

| 项目 | 许可 | 分数 | 加权 | 档 |
|---|---|---|---|---|
| Playwright | Apache-2.0 | 5/5/5/5/5/5/5/5 | 5.00 | **A** |
| Playwright MCP | Apache-2.0 | 3/4/5/5/5/5/5/5 | 4.45 | **A** |
| Chrome DevTools MCP | Apache-2.0 | 3/4/5/5/5/5/5/4 | 4.30 | **A** |
| browser-use | MIT | 4/4/5/4/3/4/5/4 | 4.05 | B（依赖重，独立 venv） |
| Stagehand | MIT | 3/4/5/4/4/4/5/3 | 3.85 | C（TS 栈） |
| Skyvern | AGPL-3.0 | 4/3/4/4/3/3/2/3 | 3.35 | D |
| steel-browser | Apache-2.0 | 3/3/4/3/4/4/5/3 | 3.55 | B（V2） |
| Midscene | MIT | 3/3/4/3/4/4/5/3 | 3.55 | C |
| Vercel agent-browser | Apache-2.0 | 3/3/4/3/5/5/5/3 | 3.70 | B（待核实） |

### 2.6 数据与分析

| 项目 | 许可 | 分数 | 加权 | 档 |
|---|---|---|---|---|
| DuckDB | MIT | 5/5/5/5/5/5/5/4 | 4.90 | **A** |
| Polars | MIT | 4/5/5/5/4/4/5/3 | 4.35 | B |
| pandas | BSD-3 | 4/5/5/5/5/5/5/2 | 4.45 | B（按环境已有使用） |
| Great Expectations | Apache-2.0 | 3/4/3/4/3/3/5/3 | 3.45 | C |
| Marimo | Apache-2.0 | 3/3/4/4/4/4/5/2 | 3.50 | C |
| dbt-core | Apache-2.0 | 4/5/4/5/2/2/5/1 | 3.60 | D |
| Metabase | AGPL-3.0 | 5/5/4/5/2/2/2/2 | 3.55 | D |
| Apache Superset | Apache-2.0 | 5/5/4/5/1/1/5/2 | 3.60 | D（过重） |

### 2.7 文档与知识

| 项目 | 许可 | 分数 | 加权 | 档 |
|---|---|---|---|---|
| Docling | MIT | 5/4/5/4/5/5/5/5 | 4.75 | **A** |
| MarkItDown | MIT | 3/4/5/4/5/5/5/4 | 4.30 | **A** |
| Unstructured | Apache-2.0 | 4/4/4/4/3/3/5/3 | 3.85 | B |
| PaddleOCR | Apache-2.0 | 4/4/4/4/3/3/5/4 | 3.90 | B（重，独立进程） |
| Tesseract | Apache-2.0 | 3/5/3/5/4/4/5/3 | 3.90 | B |
| MinerU | 自定义（附营收门槛） | 5/4/5/4/4/4/2/4 | 4.05 | D（许可待核实） |
| Marker | Apache-2.0 代码 / 权重附条件 | 5/4/4/3/4/4/2/4 | 3.85 | D（待核实） |
| PyMuPDF | AGPL-3.0 | 5/5/4/5/5/5/1/3 | 4.20 | D（硬门槛 G1） |
| Qdrant | Apache-2.0 | 4/5/5/5/4/4/5/3 | 4.35 | B（V2） |
| Chroma | Apache-2.0 | 3/4/5/4/5/5/5/3 | 4.05 | B（V2） |
| pgvector | PostgreSQL | 3/5/4/5/5/5/5/3 | 4.20 | B（V2） |
| RAGFlow | Apache-2.0 | 4/4/5/4/3/3/5/3 | 3.85 | C |
| Dify | Apache-2.0 + 附加条款 | 5/4/5/4/3/2/3/3 | 3.75 | D（条款+重叠） |
| AnythingLLM | MIT | 4/4/4/4/4/4/5/3 | 3.95 | C |
| Langflow | MIT | 3/3/4/3/4/4/5/2 | 3.45 | C |

### 2.8 可观测

| 项目 | 许可 | 分数 | 加权 | 档 |
|---|---|---|---|---|
| OpenTelemetry（语义） | Apache-2.0 | 5/5/5/5/3/3/5/5 | 4.55 | **A**（只借语义，不引依赖） |
| Langfuse | MIT | 4/4/5/4/3/3/5/4 | 4.00 | B（V2） |
| MLflow | Apache-2.0 | 4/5/4/5/2/2/5/3 | 3.75 | C |
| Arize Phoenix | ELv2 | 4/4/5/4/4/4/2/4 | 3.80 | D（ELv2） |
| AgentOps | SDK MIT / 面板 ELv2 | 3/3/4/3/4/3/2/3 | 3.10 | D |
| Jaeger | Apache-2.0 | 4/5/4/5/1/2/5/2 | 3.55 | D |
| Grafana / Loki | AGPL-3.0 | 5/5/4/5/1/1/1/2 | 3.40 | D |
| Prometheus | Apache-2.0 | 4/5/4/5/1/2/5/2 | 3.55 | D |

### 2.9 安全与执行

| 项目 | 许可 | 分数 | 加权 | 档 |
|---|---|---|---|---|
| gitleaks | MIT | 4/5/5/5/5/5/5/5 | 4.85 | **A**（已在用） |
| Trivy | Apache-2.0 | 5/5/5/5/5/5/5/4 | 4.95 | **A**（已在用） |
| osv-scanner | Apache-2.0 | 4/4/5/4/5/5/5/4 | 4.45 | **A**（已在用） |
| Syft / Grype | Apache-2.0 | 4/5/4/5/4/4/5/4 | 4.40 | **A**（SBOM，V2） |
| E2B | Apache-2.0 | 4/4/5/4/4/4/5/4 | 4.25 | B（V2） |
| OPA | Apache-2.0 | 5/5/4/5/3/3/5/3 | 4.15 | B（参考策略模型） |
| Casbin | Apache-2.0 | 3/5/4/5/4/4/5/3 | 4.00 | B（模型参考） |
| Firecracker | Apache-2.0 | 4/5/5/5/1/1/5/3 | 3.70 | C（设计参考） |
| gVisor | Apache-2.0 | 4/5/4/5/1/1/5/3 | 3.65 | C |
| Infisical | MIT | 4/4/4/4/3/3/5/2 | 3.65 | C（V2） |
| Keycloak | Apache-2.0 | 5/5/4/5/1/1/5/1 | 3.40 | D |
| Vault | BUSL-1.1 | 5/5/4/5/2/2/1/2 | 3.50 | D（非 OSI） |
| Daytona | 原 AGPL，2026-06 核心闭源 | 3/3/4/2/4/3/1/3 | 2.90 | D（治理风险） |

### 2.10 前端

| 项目 | 许可 | 分数 | 加权 | 档 |
|---|---|---|---|---|
| React + Vite | MIT | 5/5/5/5/5/5/5/5 | 5.00 | **A** |
| TanStack（Router/Query/Table） | MIT | 4/5/5/5/5/5/5/5 | 4.85 | **A** |
| shadcn/ui + Radix + Tailwind | MIT | 4/5/5/4/5/5/5/5 | 4.70 | **A** |
| Monaco Editor | MIT | 4/5/5/5/5/5/5/5 | 4.85 | **A** |
| Shiki | MIT | 3/5/5/5/5/5/5/4 | 4.60 | **A** |
| React Flow（xyflow） | MIT | 4/5/5/5/4/4/5/4 | 4.50 | **A**（V2 画布） |
| ECharts | Apache-2.0 | 5/5/4/5/4/4/5/4 | 4.55 | **A** |
| Recharts | MIT | 3/5/5/5/5/5/5/4 | 4.55 | B |
| CodeMirror 6 | MIT | 3/5/5/5/5/5/5/3 | 4.35 | B |
| AG-UI（协议） | MIT | 3/3/5/4/5/5/5/5 | 4.15 | **A**（借鉴事件模型） |
| CopilotKit | MIT（core） | 4/4/5/4/3/3/5/3 | 3.85 | C |

---

## 3. A 类候选卡（直接集成，14 问逐条）

> 14 问顺序：①名称/仓库 ②解决什么 ③技术栈 ④维护状态 ⑤社区 ⑥许可证与限制 ⑦可直接运行 ⑧接口 ⑨可复用代码/能力 ⑩需要什么适配 ⑪是否改上游 ⑫与现有架构兼容 ⑬是否与他人重叠 ⑭集成方式

### A1 Playwright（microsoft/playwright）

① https://github.com/microsoft/playwright ② 跨浏览器自动化执行 ③ Node/TS（含 Python/Java/.NET 绑定） ④ 微软维护，节奏稳定 [B] ⑤ 极大，事实标准 [B] ⑥ Apache-2.0，可商用可闭源分发，需保留 NOTICE ⑦ 可（`playwright install chromium`） ⑧ CLI + 库 + trace ⑨ 浏览器驱动、截图、网络拦截、trace viewer ⑩ 适配器需管理浏览器二进制下载（不能塞进内核 wheel） ⑪ 否 ⑫ 完全兼容（独立进程 + 产物文件） ⑬ 与 Selenium 重叠，选它 ⑭ **子进程 CLI**，产物落 `artifacts/`

### A2 Playwright MCP（microsoft/playwright-mcp）

① https://github.com/microsoft/playwright-mcp ② 把浏览器能力以 MCP 暴露给任意 Agent ③ TypeScript，stdio/HTTP ④ 微软维护 [B] ⑤ 高（~38k★ 量级）[B] ⑥ Apache-2.0 ⑦ 可（npx） ⑧ MCP（stdio） ⑨ 无障碍树快照 + 动作原语 ⑩ 需要 Node 运行时；需在 manifest 声明 `requires: node>=20` ⑪ 否 ⑫ 兼容（我们已有 MCP 客户端位） ⑬ 与 A1 同源，互补（A1 是执行层，A2 是 Agent 接口层） ⑭ **MCP 客户端**接入

### A3 PR-Agent（The-PR-Agent/pr-agent）

① https://github.com/The-PR-Agent/pr-agent ② AI PR 审查/描述/改进 ③ Python ④ 社区维护的 Qodo 遗产项目，仍在发版 [B]（维护度中等，需注意） ⑤ ~14.7k★ [B] ⑥ MIT ⑦ 可（`pip install` + CLI / Docker） ⑧ CLI + webhook + Action ⑨ 审查 prompt 体系、PR 压缩、多 Git 平台 provider 抽象 ⑩ 需要 LLM key；输出需归一化为我们的 `Result/Evidence`；需限制其对仓库的写权限 ⑪ 否 ⑫ 兼容（外部进程 + JSON/Markdown 产物） ⑬ 与 CodeRabbit 等商业品重叠；开源侧最佳 ⑭ **子进程 CLI**，只允许读仓库 + 输出到 stdout/文件

### A4 Docling（docling-project/docling）

① https://github.com/docling-project/docling ② PDF/Office → 结构化文档 → Markdown/JSON ③ Python ④ IBM 发起、社区活跃（仓库已迁至 docling-project）[B] ⑤ 高（~60k★ 量级）[B] ⑥ **MIT**（本领域许可最干净）[B] ⑦ 可（`pip install docling` + CLI） ⑧ CLI + 库 + 可选服务 ⑨ 版面分析、表格、阅读顺序、`DoclingDocument` 中间表示 ⑩ 模型权重体积大；需独立 venv；CPU 可跑 ⑪ 否 ⑫ 兼容 ⑬ 与 MinerU/Marker 重叠；许可与集成度胜出 ⑭ **子进程 CLI**，输出 JSON 落 `artifacts/`

### A5 MarkItDown（microsoft/markitdown）

① https://github.com/microsoft/markitdown ② 各类文件 → Markdown（极简） ③ Python ④ 微软维护 [B] ⑤ 极高（~198k★ 量级）[B] ⑥ MIT ⑦ 可 ⑧ CLI + 库 ⑨ 格式识别 + 轻量转换 ⑩ 质量弱于 Docling，作为"快路径" ⑪ 否 ⑫ 兼容 ⑬ 与 A4 重叠但定位不同（快 vs 精） ⑭ 子进程 CLI，按文件类型路由

### A6 DuckDB

① https://github.com/duckdb/duckdb ② 嵌入式 OLAP ③ C++（Python/CLI 绑定） ④ 商业公司 + 社区，节奏稳定 ⑤ 高 ⑥ MIT ⑦ 可（单二进制/`pip install duckdb`） ⑧ CLI + 库 ⑨ 直接查 CSV/Parquet/JSON、SQL 分析 ⑩ 适配器把"分析任务"翻译成 SQL + 结果摘要 ⑪ 否 ⑫ 兼容（独立进程） ⑬ 与 Polars/pandas 部分重叠，定位互补 ⑭ 子进程 CLI（`duckdb -json`）

### A7 前端组件组（React 生态）

① React/Vite、TanStack、shadcn/ui+Radix+Tailwind、Monaco、Shiki、React Flow、ECharts ② 应用骨架、数据层、组件、diff、流程图、图表 ③ TypeScript ④ 均为各自领域主流，维护稳定 [B] ⑤ 极高 ⑥ 全部 MIT / Apache-2.0 ⑦ 可（npm） ⑧ 组件库/SDK ⑨ 直接使用，不 fork ⑩ 需要构建产物（静态资源）由内核 HTTP 服务托管 ⑪ 否 ⑫ 兼容（前端与内核解耦，只依赖 JSON API + SSE） ⑬ 内部互补 ⑭ **npm 依赖 + 构建期集成**

### A8 已在使用组（gitleaks / Trivy / osv-scanner / semgrep / ruff / pytest / coverage / diff-cover）

① 见生态地图 §3/§9 ② 密钥/依赖/静态/lint/测试/覆盖率 ③ 多语言 CLI ④ 均活跃或稳定维护 ⑤ 高 ⑥ MIT / Apache-2.0 / LGPL-2.1（semgrep，独立进程使用） ⑦ 可 ⑧ CLI（多数支持 JSON/SARIF） ⑨ 检测能力本身 ⑩ 已有适配经验（缺失即 SKIPPED，绝不假 PASS） ⑪ 否 ⑫ 已在架构内 ⑬ 部分重叠（semgrep vs ruff），按语言/规则分工 ⑭ 已有子进程适配器

### A9 OpenTelemetry（仅语义）

① https://github.com/open-telemetry/opentelemetry-specification ② 可观测语义标准 ③ 规范 + 多语言 SDK ④ CNCF 项目，稳定 ⑤ 极高 ⑥ Apache-2.0 ⑦ 规范（无需运行） ⑧ OTLP 协议 ⑨ **`invoke_agent`/`execute_tool` 等 GenAI span 语义** ⑩ 我们自建 `Event` schema，字段与语义对齐；需要时导出 OTLP ⑪ 否 ⑫ 兼容 ⑬ 与 Langfuse/Phoenix 重叠（它们是后端） ⑭ **只借语义，零依赖**

### A10 AG-UI（仅事件模型）

① https://github.com/ag-ui-protocol/ag-ui ② Agent↔UI 的类型化事件协议（1.0，31 类事件） ③ 规范 + TS/Python/.NET SDK ④ 2026 发布 1.0 稳定版，Google/Microsoft/AWS 采纳 [B] ⑤ 高 ⑥ MIT ⑦ 规范 ⑧ SSE 事件流 ⑨ 事件分类法（run/turn/tool/state/interrupt） ⑩ 我们的 `Event` 采用其分类，但保持独立实现 ⑪ 否 ⑫ 兼容 ⑬ 与 MCP（工具）、A2A（Agent 间）分层互补 ⑭ 借鉴语义

---

## 4. B 类候选卡（轻量适配，8 问速览）

| 项目 | 许可 | 为什么是 B 而不是 A | 适配要点 | 何时用 |
|---|---|---|---|---|
| **browser-use** | MIT | Python 3.11+、依赖树大、库而非 CLI | 独立 venv + 我们写 CLI 包装；只接受"目标 + 结果" | W5 |
| **Temporal** | MIT | 需服务端 + 数据库 + worker | 作为可选执行器；`Task` 映射为 workflow id | V2 长任务 |
| **Qdrant / Chroma / pgvector** | Apache-2.0 / Apache-2.0 / PostgreSQL | 需要额外存储进程 | 知识库模块专用，不进内核 | V2 |
| **PaddleOCR** | Apache-2.0 | 模型大、依赖重 | 独立进程 + JSON；按需下载模型 | 需要中文 OCR 时 |
| **Unstructured** | Apache-2.0 | 与 Docling 重叠，依赖多 | 仅在 Docling 失败时兜底 | 备选 |
| **E2B** | Apache-2.0 | 自托管需 Firecracker/云 | 高风险执行（跑未知代码）才启用 | V2 |
| **Langfuse** | MIT | 自托管 5+ 服务 | 只导出 OTLP，不嵌入 | 团队场景 |
| **Polars / pandas** | MIT / BSD-3 | 与 DuckDB 重叠 | 按环境已有情况使用 | 分析适配器内部 |
| **OPA / Casbin** | Apache-2.0 | 引入服务或依赖 | 只借鉴策略模型（权限用自研） | 设计参考 |
| **steel-browser** | Apache-2.0 | 需部署服务 | 隔离浏览器会话 | V2 |
| **Vercel agent-browser** | Apache-2.0 | 新、成熟度待核实 | JSON CLI 易接 | 待评估 |
| **pytest-testmon** | MIT | 选择正确性需验证 | 只作"建议"不作"依据" | 性能优化 |

---

## 5. C 类（借鉴设计与部分代码，不引入依赖）

| 项目 | 借鉴什么 | 明确不做什么 |
|---|---|---|
| LangGraph | 状态图 + checkpoint + interrupt（→ 我们的 Task 状态机） | 不引入其运行时 |
| Prefect | `@flow/@task` 的开发者手感 | 不引入其调度器 |
| Kestra | YAML 工作流 schema 的声明式设计 | 不做 YAML DSL（V1） |
| OpenHands / SWE-agent / Aider | Agent 动作空间、仓库地图、编辑-测试循环 | 不自研通用编码 Agent |
| CrewAI | 角色/任务抽象（用于"多 Agent 分工"文案） | 不引入 |
| Skyvern | 视觉+DOM 混合定位的失败模式清单 | 不用其代码（AGPL） |
| Stagehand | `act/extract/observe` 原语划分 | 不引入 TS 栈 |
| RAGFlow | 文档切块与引用溯源的数据结构 | 不用其平台 |
| AnythingLLM / Langflow | 知识库与可视化 flow 的交互范式 | 不做同类 |
| Firecracker / gVisor | 隔离分级模型（进程→容器→microVM） | 不实现 VMM |
| Great Expectations | "断言即证据"的表达方式 | 不用其框架 |
| Marimo | 可复现脚本（.py 存储） | 不引入 notebook |
| CopilotKit | Agent 前端的交互范式 | 不自研通用 SDK |
| Skylos | "AI 偷工减料"检测规则清单（删测试/跳过/弱化断言） | 不复制其实现 |
| Node-RED | 轻量流式编排的节点语义 | 不用 |
| mutmut / cosmic-ray | 变异测试的判据（测试是否真的有效） | V1 不做 |

---

## 6. D 类（暂不采用，附理由）

| 项目 | 理由 |
|---|---|
| **n8n** | Sustainable Use License，非 OSI；禁止对外提供服务；与"平台对外交付"冲突 |
| **Windmill** | AGPL + 官方镜像含专有代码，纯 AGPL 需自编译；治理复杂 |
| **Dify** | Apache-2.0 **附加条款**（多租户/品牌），且与平台定位高度重叠 |
| **MinerU** | 自定义许可附营收/融资门槛，权重条款需法务确认（`待核实`） |
| **Marker** | 代码与权重的许可表述多源不一致（Apache-2.0 / GPL-3.0 / OpenRAIL-M 均有出现），`待核实` |
| **PyMuPDF** | AGPL-3.0，硬门槛 |
| **Arize Phoenix / AgentOps 面板** | Elastic License 2.0，不得作为托管服务提供；且与 A9 语义层重叠 |
| **Grafana / Loki / Metabase** | AGPL-3.0；本地优先场景不需要 |
| **Prometheus / Jaeger** | 服务端栈，V1 运维成本 > 收益 |
| **Airflow / Dagster / Argo / dbt / Superset** | 面向数据平台，体量与定位不匹配 |
| **Keycloak** | Java 服务 + 数据库；单机本地产品不需要 SSO |
| **Vault** | BUSL-1.1，非 OSI |
| **Daytona** | 2026-06 核心转闭源，社区分支 Nightona 成熟度未知（`待核实`） |
| **CodeQL** | 专有许可，不能作为默认依赖 |
| **Modal** | 闭源 SaaS |
| **Microsoft Agent Framework / OpenAI Agents SDK / Google ADK** | 生态绑定强，作为"外部 Agent 的一种"接入即可，不作为平台依赖 |

---

## 7. 重叠与替代关系（避免重复引入）

```
代码质量：semgrep（规则）  vs  ruff（lint）      → 按语言/规则分工，都留
文档解析：MarkItDown（快） vs Docling（精）      → 路由，不是二选一
数据引擎：DuckDB（分析）  vs Polars/pandas（处理）→ DuckDB 为主
浏览器：  Playwright（执行） vs Playwright MCP（Agent 接口） vs browser-use（目标驱动）→ 三层，不重复
编排：     自研状态机（V1） vs Temporal（V2）    → 演进关系，不并存
可观测：   自研 events.jsonl vs OTel 语义 vs Langfuse → 自建 + 语义对齐 + 可选导出
审查：     PR-Agent（开源） vs CodeRabbit/Qodo（商业）→ 选开源，商业仅作对照
```

---

## 8. 需要复核的许可证（正式引入前必做）

| 项目 | 需确认的点 |
|---|---|
| Semgrep OSS | LGPL-2.1 的"独立进程调用"边界（不静态链接、不修改其源码） |
| MinerU | 自定义许可的营收门槛与权重再分发条款 |
| Marker | 代码许可 vs 权重许可的准确表述 |
| Dify | 附加条款是否影响"平台内嵌"与"对外服务" |
| n8n | Sustainable Use 是否允许"内部使用 + 不对第三方提供服务"（与我们的分发形态冲突） |
| E2B | 自托管 runtime 的 Apache-2.0 覆盖范围（是否含模板/镜像） |
| Daytona | 2026-06 后代码库状态与社区分支许可 |

> 以上均标 `待核实`，**在写进依赖清单前必须读 LICENSE 原文并留存快照**（见集成策略 §7）。

---

## 9. 2026-12-14 GitHub 高星实核补充（PM 调研增量）

### 9.1 方法与边界
- 通过 GitHub 仓库检索 API 实时采集，日期 **2026-12-14**；star / license / archived / pushed 均为 API 返回值，LICENSE 结论来自**仓库 LICENSE 原文直读**（非二手总结）。
- 本节**不重复** §2–§8；只做三件事：①修正许可事实 ②补登未登记的高星项目 ③建立"OpenProof 缺失功能 → 候选 → 采纳建议"映射。
- 本轮为**只读调研 + 本文档增量登记**，未改动任何源码、未引入任何依赖。

### 9.2 许可事实修正（以 LICENSE 原文为准）

| 项目 | 原登记 | 实核结论 | 对采纳的影响 |
|---|---|---|---|
| Langfuse | MIT | **MIT Expat**，但 `ee/`、`web/src/ee/`、`worker/src/ee/`、`packages/shared/src/server/ee/` 为独立商业许可（Copyright ClickHouse） | 只借鉴 `ee/` 之外的可观测模型；不复制 EE 目录 |
| Dify | Apache-2.0 + 附加条款 | 修改版 Apache 2.0：禁止多租户、不得移除前端 Logo/版权，**交互设计受外观专利保护** | **UI/交互不可照搬**；仅借鉴工作流模型思想 |
| n8n | Sustainable Use | 原文确认限"internal business purposes 或 non-commercial/personal"；`.ee.` 文件需企业许可 | 维持 D 类，不复制代码 |
| microsoft/autogen | 候选 B/C 类 | GitHub 标记 **archived**（62.0k★，issue 1171） | 从活跃候选移除，仅作历史参考 |

### 9.3 新登记高星候选（§2 总表未收录者）

| 项目 | Stars | LICENSE（原文核实） | 对应 OpenProof 缺失能力 |
|---|---|---|---|
| mem0ai/mem0 | 70,468 | Apache-2.0 | 项目上下文与长期记忆 |
| FoundationAgents/MetaGPT | 71,705 | MIT | 自然语言任务规划 + 多 Agent SOP |
| crewAIInc/crewAI | 61,862 | MIT | 多 Agent 角色/任务分工（补精确数据） |
| TencentCloud/TencentDB-Agent-Memory | 31,501 | MIT | 本地优先团队级记忆（Chat/Skill/Wiki/Code-Graph 四类资产） |
| mastra-ai/mastra | 30,179 | 待核实 | TS Agent + workflows + evals |
| deepset-ai/haystack | 27,229 | 待核实 | 编排/RAG 流水线 |
| activepieces/activepieces | 26,084 | MIT Expat（`packages/ee/` 除外） | 工作流 + MCP 生态 |
| letta-ai/letta | 25,735 | 待核实 | 有状态 Agent 记忆 |
| modelcontextprotocol/servers | 92,856 | NOASSERTION（参考实现） | 能力接入标准示例库 |
| modelcontextprotocol/python-sdk | 25,150 | 待核实 | MCP 接入（Python，契合我们栈） |
| modelcontextprotocol/inspector | 11,480 | 待核实 | MCP 接入自检工具 |
| xyflow/xyflow | 39,382 | MIT | 节点画布（React Flow） |
| raga-ai-hub/RagaAI-Catalyst | 16,192 | Apache-2.0 | **执行轨迹时间线 + 执行图视图**（主线治理直接相关） |
| NirmalScaria/le-git-graph | 5,852 | 待核实 | GitHub Network Graph 交互参考 |
| nicoespeon/gitgraph.js | 3,063 | **archived** | 分支图渲染的交互参考，不复用代码 |

### 9.4 缺失功能 → 候选 → 采纳建议（核心映射）

| 缺失能力 | 首选候选 | 适用场景 | 产品价值 | 改造成本 | 优先级 | 潜在风险 | 采纳建议 |
|---|---|---|---|---|---|---|---|
| 自然语言任务规划 | MetaGPT(71.7k/MIT)、LangGraph(46.3k/MIT) | 用户描述目标→拆解→生成计划 | 打通"平台 vs 页面堆"的分水岭 | 中（只借 SOP/状态图，自研最小实现） | **P0** | 强依赖 LLM；幻觉计划需用户确认 | **借鉴设计，不引入依赖** |
| 多 Agent 真实协作 | CrewAI(61.9k/MIT)、LangGraph | 角色分工、上下文传递、结果汇总 | 从并列展示变真实协作 | 中高 | P1 | 易退化为聊天窗口；需统一契约 | 借角色/任务模型，落在自研统一 Event 上 |
| 项目上下文与记忆 | mem0(70.5k/Apache-2.0)、TencentDB-Agent-Memory(31.5k/MIT) | 跨任务记住项目背景/决策 | 消除重复介绍项目 | 中（可选独立 venv） | **P0–P1** | 向量库/embedding 引入外部依赖，违背零费用 | **先借记忆分类模型，本地文件实现** |
| 统一能力中心 | MCP servers(92.9k)、python-sdk(25.2k) | 外部 Agent/工具标准接入 | 兑现"集百家之长" | 中（协议遵循 + 可选 SDK） | P1 | servers 仓库为参考实现非生产级；SDK 增依赖 | **先遵循 MCP 协议，SDK 需单独授权** |
| 主线治理与执行轨迹 | RagaAI-Catalyst(16.2k/Apache-2.0)、Langfuse(38.6k/MIT 主体) | 目标→计划→执行→产出偏离对照 | 本轮新增差异化需求 | 中高（数据模型先行） | **P0** | 不能靠 AI 自评；需独立判定 | **借执行图/时间线交互，自研判定逻辑** |
| 工作流可视化画布 | xyflow(39.4k/MIT) | 节点拖拽连线编辑工作流 | 提升可用性 | 低（npm 依赖，MIT） | P1 | 与现有 WorkflowPage 重构冲突 | **采纳为画布组件，不重写执行引擎** |
| 任务恢复/断点续跑 | Temporal(25k/MIT) | 长任务中断恢复 | 可靠性提升 | 极高（服务+DB+worker） | V2 | 破坏本地优先/零依赖 | **只借鉴 durable execution 思想** |
| 人机审批 | Casbin(20.5k/Apache-2.0) | 方向变更/高风险操作确认 | 用户管住 AI | 中（策略模型参考） | P1 | 引入策略引擎增加复杂度 | **只借 ABAC/RBAC 模型，自研最小审批流** |
| 代码验证能力（已有增强） | Semgrep(18.3k/LGPL-2.1) | SAST 规则 | 平台内能力模块 | 低（已有适配器） | P2 | LGPL 混用需复核边界 | 维持独立进程调用，不链接其库 |

### 9.5 实施顺序（四批，契约优先于页面）

1. **批次 1（P0，零依赖）**：先定数据契约，不写 UI。借鉴 LangGraph 状态机、mem0 记忆分类、MCP 工具描述、OTel 事件语义、RagaAI/Langfuse 轨迹树，落 `Task/Goal/DirectionChange/Memory/Evidence` 统一模型。验收：契约文档 + 单测覆盖状态流转。
2. **批次 2（P0）**：自然语言任务入口 + 最小规划器，复用现有 CLI `verify`/workflow 能力，产出可检查计划并要求用户确认。验收：一条端到端真实闭环（描述目标→计划→执行→独立验证→报告）。
3. **批次 3（P1）**：xyflow 画布替换 WorkflowPage 静态图；MCP 协议接入首批 3–5 个标准 server（独立进程，不进内核 wheel）。验收：画布可编辑并真实驱动现有引擎；MCP 工具可被任务调用。
4. **批次 4（P0 差异化，数据已先行）**：主线治理可视化——基于批次 1 的方向变更记录做偏离判定，再呈现执行图/分支图。验收：能区分"正常推进/建议支线/未授权偏离/历史回退"四态并可追溯证据。

**明确否决/暂缓**：Dify 前端（外观专利）、n8n（Sustainable Use）、AutoGen（archived）、Temporal 服务化（V2）、Letta/haystack/mastra（观察，不进首批）。

### 9.6 本轮登记的前端优化项（未实施）

- **F1 内容可达性**：用户难以快速找到想看的内容 → 建议全局搜索 + 命令面板 + 常用入口置顶；P2，待 P0 闭环完成后排期。
- **F2 左侧菜单状态**：每次需重新展开 → 建议展开状态持久化（localStorage）+ 支持常驻展开；P2，与 F1 同批优化。
- 两项均**不影响** P0 闭环，本轮仅登记，不改动前端代码。
