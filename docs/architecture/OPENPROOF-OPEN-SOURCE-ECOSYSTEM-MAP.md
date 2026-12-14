# OpenProof 全领域开源生态地图

- 文档类型：平台级生态调研基线（长期维护）
- 版本：v1.0（2026-12-14）
- 定位：为「集成全球优秀开源能力 + 自研统一平台底座」提供可执行的选型依据
- 与旧文档的关系：`OPEN_SOURCE_ECOSYSTEM.md` 只覆盖"验证视角"的 7 个方向，本文件是**平台视角**的 11 个领域扩展，不替代它；旧文件继续作为"竞品与验证内核"的深度参考
- 证据等级：**[A]** 本机实测/源码直读 · **[B]** 官方仓库/官方文档/一手资料 · **[D]** 推断与建议 · **[H]** 未验证假设
- 数据口径：star 数与活跃度为 **2026-12 社区聚合站口径，仅作量级参考**；具体数字以仓库为准。凡未能一手核实的许可证细节，统一标 `待核实`

---

## 0. 三条硬规则（本文件所有结论的前提）

1. **许可证先于能力**。能力再强，AGPL/GPL/源码可见许可都不得进入内核或随发行版分发；只能作为"用户自行安装的外部服务/CLI"，并且必须写清归属与限制。
2. **内核零依赖不变**。OpenProof 内核（`openproof/`）保持 Python 标准库、零运行时依赖；一切重能力通过**独立进程 + JSON 契约**接入。
3. **不 fork 上游**。复用优先走 CLI/SDK/HTTP/MCP；需要改上游才能用时，降级为"借鉴设计、自研最小实现"（C 类）。

---

## 1. AI Agent 框架与多智能体协作

**平台需要什么**：不是"再做一个 Agent 框架"，而是①统一接入不同 Agent（观察其可观察事件）；②在需要时能调用一个 Agent 完成子任务；③把 Agent 的产出纳入任务与证据体系。

| 项目 | 许可 | 形态 | 能复用的是什么 | 集成方式 | 判断 |
|---|---|---|---|---|---|
| **LangGraph**（langchain-ai/langgraph） | MIT | Python/JS 库 | 状态图 + checkpoint + human-in-the-loop 语义；**"可暂停/可恢复/可审计"的设计** | 不作为依赖；借鉴其状态模型（我们的 Task 状态机与它同构） | C（借鉴） |
| **CrewAI** | MIT | Python 库 | 角色化多 Agent 编排，原型最快 | 可选：作为"外部 Agent 运行时"被调用 | C |
| **Microsoft Agent Framework** | MIT | .NET/Python SDK | AutoGen + Semantic Kernel 合并后的官方路线（2026 GA）；AutoGen 已转维护、社区分支 AG2 | 不接入（绑定 Azure 生态） | D |
| **OpenAI Agents SDK** | MIT | Python | 极简 handoff 原语 | 不接入（厂商耦合） | D |
| **Google ADK** | Apache-2.0 | Python/Java | 带调试 UI 的 Agent 运行时 | 不接入（GCP 耦合） | D |
| **OpenHands**（All-Hands-AI/OpenHands） | MIT | 平台+容器 | 完整"Agent 在沙箱里改代码"的工程实现；**参考其事件/动作模型** | 不自建同类；如需可作外部 Agent 接入 | C |
| **SWE-agent**（SWE-agent/SWE-agent） | MIT | Python CLI | Agent-Computer Interface 设计 | 参考 | C |
| **Aider** | Apache-2.0 | Python CLI | 仓库地图 + 编辑-测试循环 | 参考 | C |
| **Cline / Continue** | Apache-2.0 | IDE 插件 | 工具调用可观察性 | 通过其日志/事件接入 | C |

**结论 [D]**：Agent 框架层**不自研、不深度绑定**。平台只定义 `AgentConnector`（输入：任务；输出：事件流 + 产出），把不同框架差异关在适配器里。这也是唯一能同时支持"用户已有的 Agent"和"未来新框架"的做法。

---

## 2. AI 编程与代码工程

**平台需要什么**：AI 审查意见、代码理解、补丁生成——都是"任务的一种"，通过适配器接入，不内建模型调用逻辑。

| 项目 | 许可 | 形态 | 复用点 | 集成方式 | 判断 |
|---|---|---|---|---|---|
| **PR-Agent**（The-PR-Agent/pr-agent） | MIT | Python CLI / Action / webhook | 现成的 `/review` `/describe` `/improve`；PR 压缩策略；多 Git 平台 provider 抽象 | **子进程 CLI + JSON**，适配器输出统一 Result | **A** |
| **Semgrep OSS** | LGPL-2.1 | CLI | 规则化静态分析、SARIF 输出 | 已有适配思路 | **A**（独立进程） |
| **Ruff** | MIT | Rust CLI | Python lint/format，极快 | CLI + JSON | **A** |
| **tree-sitter** | MIT | C 库 + 绑定 | 增量语法树，用于"改了哪些结构" | 可选（Python 绑定有编译成本） | B |
| **CodeQL** | 专有（限公共仓/商业授权） | CLI | 语义查询最强 | 不建议默认依赖 | D |
| **OpenHands / SWE-agent** | MIT | 见上 | 自动修复闭环 | 作为可选 Agent | C |

**结论 [D]**：审查能力全部外置。OpenProof 的价值是**把审查意见变成可裁决的证据**（谁说的、基于哪个快照、可信度多少），而不是自己训练/调优审查模型。

---

## 3. 自动化测试与可信验证

**平台需要什么**：执行、覆盖率、变更影响、结果校验。这是 OpenProof 唯一值得"做深"的领域（已有 v2.1 设计与 F1 实测）。

| 项目 | 许可 | 形态 | 复用点 | 判断 |
|---|---|---|---|---|
| **pytest** | MIT | Python | 执行引擎 + JUnit XML + `--cov` 生态 | **A**（已在用） |
| **diff-cover** | Apache-2.0 | Python CLI | 变更行覆盖率（diff 与 coverage.xml 求交） | **A** |
| **pytest-testmon** | MIT | pytest 插件 | 测试选择（只跑受影响的测试） | B（需评估选择正确性） |
| **coverage.py** | Apache-2.0 | Python | 覆盖率数据 | **A** |
| **mutation testing（mutmut / cosmic-ray）** | BSD/MIT | CLI | 测试有效性（比覆盖率更强） | C（成本高，V2 再说） |
| **gitleaks / Trivy / osv-scanner** | MIT/Apache-2.0 | CLI | 密钥/依赖/漏洞 | **A**（已在用） |
| **Skylos**（duriantaco/skylos） | Apache-2.0 | Python CLI | "AI 偷工减料"检测（删测试/跳过/弱化断言） | **C→B**（直接竞品，借鉴其检测规则清单） |

**结论 [D]**：本领域**自研内核 + 复用执行器**。不要重复实现覆盖率/依赖扫描，但"变更级可信裁决"必须自己做——这是差异化所在。

---

## 4. 工作流与任务编排

**平台需要什么**：任务（Task）的生命周期、DAG 编排、失败重试、人工审批、长时间运行。**V1 不要引入重型引擎**。

| 项目 | 许可 | 形态 | 复用点 | 判断 |
|---|---|---|---|---|
| **Temporal** | MIT | Go 服务 + 多语言 SDK | 持久化执行（durable execution）、重试、定时器、信号 | B（V2 接入，作为"长任务执行器"） |
| **Apache Airflow** | Apache-2.0 | Python 平台 | DAG 调度事实标准，但面向数据管道、重 | D（MVP 不用） |
| **Prefect** | Apache-2.0 | Python | 装饰器式流编排，轻 | C（借鉴其"flow/task"API 手感） |
| **Dagster** | Apache-2.0 | Python | 资产化编排 | D |
| **Kestra** | Apache-2.0 | Java，YAML 声明式 | 声明式 YAML 工作流 + 可视化编辑器 | C（**YAML schema 设计参考**） |
| **Windmill** | AGPL-3.0（官方镜像含专有代码，纯 AGPL 需自编译） | Rust + TS/Python 脚本 | 脚本优先的开发者工作流 | D（许可复杂） |
| **n8n** | Sustainable Use License（**非 OSI 开源**） | Node | 400+ 集成、可视化 | D（许可不允许对外提供服务） |
| **Node-RED** | Apache-2.0 | Node | 轻量流式编排 | C（仅参考） |
| **Argo Workflows** | Apache-2.0 | K8s CRD | 容器化 DAG | D（依赖 K8s） |

**结论 [D]**：V1 用**自研最小任务状态机 + 单进程执行器**（Task/Attempt/Event 三张表 + 幂等键），把"持久化执行"留给 V2 的 Temporal。理由：MVP 的任务是"分钟级、单机、单用户"，Temporal 的运维成本（服务端 + 数据库 + worker）远超收益。

---

## 5. 浏览器自动化与计算机操作

**平台需要什么**：把"打开网页、取数据、点按钮、截图"变成任务的一类能力；不能自研浏览器内核。

| 项目 | 许可 | 形态 | 复用点 | 判断 |
|---|---|---|---|---|
| **Playwright** | Apache-2.0 | Python/Node/Java CLI+库 | 最稳的浏览器驱动、trace、截图、多浏览器 | **A**（作为执行层） |
| **Playwright MCP** | Apache-2.0 | MCP server | 把浏览器能力暴露给任意 Agent（无障碍快照） | **A**（MCP 接入） |
| **Chrome DevTools MCP** | Apache-2.0 | MCP server | Chrome 官方给编码 Agent 的通道 | **A** |
| **browser-use** | MIT | Python 库 | "目标驱动"的浏览器 Agent，社区事实标准（~118k★） | B（Python 3.11+、依赖重，走独立 venv） |
| **Stagehand** | MIT | TypeScript SDK | `act/extract/observe` 三原语，适合已有 Agent 的团队 | C（TS 栈，与内核语言不同） |
| **Skyvern** | AGPL-3.0 | Python + 服务 + 可视化 | 视觉+DOM 混合工作流 | D（AGPL，仅参考） |
| **steel-browser** | Apache-2.0 | 浏览器沙箱服务（可自托管） | 给 Agent 的隔离浏览器会话 | B（V2） |
| **Midscene** | MIT | TS | 视觉驱动 UI 自动化 | C |
| **Vercel agent-browser** | Apache-2.0 | Rust CLI + JSON | 语义定位器、网络拦截，CLI 形态最适合适配 | B（待核实成熟度） |

**结论 [D]**：**Playwright 是唯一必选**（执行层）；Agent 层用 browser-use 或 MCP 二选一，通过适配器隔离。不要自研"网页理解"。

---

## 6. 数据处理与分析

**平台需要什么**：处理任务产生的表格/日志/指标，生成可交付的分析结论；不建数据仓库。

| 项目 | 许可 | 形态 | 复用点 | 判断 |
|---|---|---|---|---|
| **DuckDB** | MIT | 嵌入式库 + CLI | 单文件 OLAP，直接查 CSV/Parquet/JSON | **A**（分析适配器首选） |
| **Polars** | MIT | Rust/Python | 大数据量 DataFrame，比 pandas 快 | B |
| **pandas** | BSD-3 | Python | 生态最广 | B（已在多数环境） |
| **dbt-core** | Apache-2.0 | Python | SQL 转换工程化 | D（面向数仓，非本场景） |
| **Great Expectations** | Apache-2.0 | Python | 数据质量断言 | C（"证据"思路可借鉴） |
| **Marimo** | Apache-2.0 | Python notebook（可存为 .py） | 可复现分析脚本 | C |
| **Streamlit** | Apache-2.0 | Python | 快速数据应用 | C（UI 另选） |
| **Apache Superset** | Apache-2.0 | Python + React | BI 看板 | D（过重） |
| **Metabase** | AGPL-3.0 | Java | BI | D（AGPL） |

**结论 [D]**：**DuckDB 作为唯一分析引擎**（嵌入式、零服务、单文件）。分析结论必须落成 `Artifact + Evidence`（SQL + 结果摘要 + 输入文件哈希），否则不可审计。

---

## 7. 文档与知识管理

**平台需要什么**：把用户丢进来的 PDF/Office/网页变成可检索、可引用、可验证的输入；以及把结论导出成文档。

| 项目 | 许可 | 形态 | 复用点 | 判断 |
|---|---|---|---|---|
| **Docling**（docling-project/docling，原 IBM DS4SD） | **MIT** | Python CLI + 库 | PDF/DOCX/PPTX→结构化 `DoclingDocument`→Markdown；纯 CPU 可跑 | **A** |
| **MarkItDown**（microsoft/markitdown） | MIT | Python CLI | 极简"万物转 Markdown"，依赖少 | **A**（轻量首选） |
| **Unstructured** | Apache-2.0（库） | Python | 元素级切分，RAG 友好 | B |
| **PaddleOCR** | Apache-2.0 | Python/CLI | 中文 OCR 最强开源之一（代码与权重均宽松） | B（重，独立进程） |
| **Tesseract** | Apache-2.0 | CLI | 通用 OCR 兜底 | B |
| **MinerU** | 自定义（基于 Apache-2.0，附营收/融资门槛） | Python | 复杂版面/公式/表格 | D（权重条款待核实） |
| **Marker**（datalab-to/marker） | 代码 Apache-2.0 / 权重附条件（多源表述不一致） | Python | 高质量 PDF→MD | D（**许可待核实**） |
| **PyMuPDF** | AGPL-3.0 | Python | PDF 操作最快 | D（AGPL） |
| **Qdrant** | Apache-2.0 | Rust 服务/嵌入式 | 向量检索 | B（V2 知识库） |
| **Chroma** | Apache-2.0 | Python | 轻量向量库，可嵌入式 | B |
| **pgvector** | PostgreSQL License | PG 扩展 | 已有 PG 时的最简方案 | B |
| **RAGFlow** | Apache-2.0 | Python + React | 深度文档理解 RAG | C（重；解析层可用 Docling 替代） |
| **Dify** | Apache-2.0 **+ 附加条款**（多租户/品牌限制） | TS+Python 平台 | 应用编排 + 知识库 + 发布 | D（附加条款需法务确认，且与平台定位重叠） |
| **AnythingLLM** | MIT | Node | 开箱知识库聊天 | C |
| **Langflow** | MIT | Python | 可视化 flow | C |

**结论 [D]**：**Docling + MarkItDown 双选**（前者质量、后者轻量），OCR 用 PaddleOCR/Tesseract 作为可选后端；**知识库（向量检索）推迟到有真实"跨文档问答"需求时再做**，先做"解析 → 引用 → 证据"。

---

## 8. 监控、日志与可观测性

**平台需要什么**：任务执行的可追溯（谁、何时、做了什么、花了多少）。**本地优先 → 不引入服务端栈**。

| 项目 | 许可 | 形态 | 复用点 | 判断 |
|---|---|---|---|---|
| **OpenTelemetry（spec + SDK）** | Apache-2.0 | 规范/库 | span 语义（GenAI 语义约定：`invoke_agent`/`execute_tool`） | **A**（语义借鉴 + 可选导出） |
| **Langfuse** | MIT | TS/Python 服务（PG+ClickHouse） | LLM trace/prompt 管理/评估 | B（自托管需 5+ 服务，V2） |
| **MLflow** | Apache-2.0（Linux Foundation） | Python 服务 | 实验/评估追踪 | C |
| **Arize Phoenix** | **Elastic License 2.0** | Python 服务 | OTel 原生 trace + 评估 | D（ELv2 不得作为托管服务提供） |
| **AgentOps** | SDK MIT / 面板 ELv2 | SDK+面板 | 会话回放 | D（面板许可） |
| **Jaeger** | Apache-2.0 | Go 服务 | 分布式追踪 | D（V1 过重） |
| **Grafana / Loki** | AGPL-3.0 | Go 服务 | 看板/日志 | D（AGPL，且本地优先不需要） |
| **Prometheus** | Apache-2.0 | Go 服务 | 指标 | D（V1 不需要） |

**结论 [D]**：**V1 自建最小可观测**：`events.jsonl`（追加写）+ 每任务一个目录 + 统一 `Event` schema（对齐 OTel span 语义但**不引入依赖**）。需要企业对接时再导出 OTLP——这是"零依赖 + 可对接"的唯一解。

---

## 9. 安全、权限与可信执行

**平台需要什么**：模块/Agent/插件的权限边界、命令执行隔离、密钥管理、审计。**这是平台的"硬底座"，必须自研核心，复用原语。**

| 项目 | 许可 | 形态 | 复用点 | 判断 |
|---|---|---|---|---|
| **Firecracker** | Apache-2.0 | Rust VMM | microVM 隔离原语 | C（设计参考；自建成本高） |
| **gVisor** | Apache-2.0 | Go | 用户态内核 | C |
| **E2B**（e2b-dev/E2B + runtime） | Apache-2.0（runtime 为 Go） | 托管/自托管 microVM 沙箱 SDK | "一次调用起一个隔离环境" | B（V2：高风险执行） |
| **Daytona** | 原 AGPL-3.0；**2026-06 核心转闭源**，社区分支 Nightona | 服务 | 快速 workspace | D（**许可与治理风险，待核实**） |
| **OPA / Rego** | Apache-2.0 | Go | 策略即代码（权限判定） | B（策略表达力强，但引入服务） |
| **Casbin** | Apache-2.0 | Go/Python 库 | RBAC/ABAC 模型 | B（轻量；Python 版有依赖） |
| **Keycloak** | Apache-2.0 | Java 服务 | SSO/OIDC | D（本地优先不需要） |
| **Vault** | **BUSL-1.1** | Go 服务 | 密钥管理 | D（非 OSI，不得内置） |
| **Infisical** | MIT | Node 服务 | 密钥管理（自托管） | C（V2 团队场景） |
| **Trivy / Syft / Grype** | Apache-2.0 | CLI | 供应链扫描（SBOM） | **A** |
| **Semgrep / gitleaks** | LGPL-2.1 / MIT | CLI | 代码与密钥扫描 | **A** |

**结论 [D]**：**权限模型自研**（4 类权限 + 4 级信任，见 `OPENPROOF-MULTI-MODULE-ARCHITECTURE.md`），不复用 Keycloak/Vault；**执行隔离分级**：V1 只做"独立进程 + 环境净化 + 明确声明不是沙箱"；V2 才引入 microVM（E2B 或 Firecracker）。

---

## 10. 前端可视化与平台组件

**平台需要什么**：任务台、时间线、证据视图、diff 视图、流程图。**这是 OpenProof 唯一必须自研的"重"部分（因为它是产品差异化的载体）。**

| 项目 | 许可 | 用途 | 判断 |
|---|---|---|---|
| **React + Vite** | MIT | 应用骨架 | **A** |
| **TanStack Router / Query / Table** | MIT | 路由/数据/表格 | **A** |
| **shadcn/ui + Radix + Tailwind** | MIT | 组件与样式基线 | **A** |
| **Monaco Editor** | MIT | diff / 代码查看 | **A** |
| **CodeMirror 6** | MIT | 更轻的编辑器（移动端/嵌入式） | B |
| **Shiki** | MIT | 语法高亮（构建期） | **A** |
| **React Flow（xyflow）** | MIT | 节点画布（工作流/依赖图） | **A**（V2 画布） |
| **ECharts** | Apache-2.0 | 图表 | **A** |
| **Recharts** | MIT | 轻量图表 | B |
| **AG-UI（协议，CopilotKit 发起）** | MIT | Agent↔UI 的事件协议（AG-UI 1.0，已被 Google/Microsoft/AWS 采纳） | **A（借鉴事件模型）** |
| **CopilotKit** | MIT（core） | 现成的 Agent 前端组件 | C（绑定其生态，不如自研薄壳） |

**结论 [D]**：前端**自研页面 + 复用组件库**。事件流直接采用 AG-UI 的"类型化事件 + SSE"思路（不引入其 SDK），这样未来接任何 Agent 前端都能对齐。

---

## 11. 协议层（横切）：MCP / A2A / AG-UI

| 协议 | 归属 | 作用 | OpenProof 用法 | 判断 |
|---|---|---|---|---|
| **MCP** | Anthropic 发起，开放规范（当前稳定版 2026-07-28，无状态化） | Agent ↔ 工具/数据 | ①把 OpenProof 能力暴露为 MCP server（输出适配）；②用 MCP 客户端接外部工具 | **A（输出侧）** |
| **A2A** | Google 发起，开放规范 | Agent ↔ Agent | V2：多 Agent 委派 | C |
| **AG-UI** | CopilotKit 发起，MIT，1.0 | Agent ↔ 用户界面（31 类事件） | 事件契约的语义参考 + 未来 UI 接入 | **A（借鉴）** |

**结论 [D]**：**协议只做适配层，不做内核依赖**。MCP 是"让别的 Agent 用 OpenProof"的最低成本路径，优先级高于 A2A。

---

## 12. 能力 → 项目速查矩阵（做/买/借）

| 平台能力 | 首选复用 | 备选 | 自研？ |
|---|---|---|---|
| 模块注册/生命周期 | — | — | **必须自研**（平台核心） |
| 任务/事件/证据模型 | OTel 语义、AG-UI 事件语义 | — | **必须自研** |
| 适配器运行时（子进程+JSON） | — | — | **必须自研** |
| 测试执行与裁决 | pytest / coverage / diff-cover | testmon | 裁决自研 |
| 密钥/依赖/静态扫描 | gitleaks / Trivy / osv-scanner / semgrep / ruff | CodeQL | 不自研 |
| AI 代码审查 | PR-Agent | — | 不自研 |
| 文档解析 | Docling / MarkItDown | PaddleOCR | 不自研 |
| 数据分析 | DuckDB | Polars | 不自研 |
| 浏览器执行 | Playwright | Playwright MCP / browser-use | 不自研 |
| 长任务持久化 | Temporal（V2） | 自研状态机（V1） | V1 自研最小版 |
| 向量检索 | Qdrant / pgvector（V2） | Chroma | 不自研 |
| 可观测 | 自建 `events.jsonl` + OTLP 导出 | Langfuse（V2） | V1 自研最小版 |
| 权限/审计 | — | OPA/Casbin（参考） | **必须自研** |
| 执行隔离 | 独立进程（V1） | E2B/Firecracker（V2） | 逐级增强 |
| 前端 | React 生态组件 | CopilotKit | **页面自研** |

---

## 13. 与旧文档的关系与冲突登记

| 旧文档 | 关系 | 处理 |
|---|---|---|
| `OPEN_SOURCE_ECOSYSTEM.md` | 验证视角的深度竞品分析（Skylos/ProofVow/unrig 等） | 保留；本文件不重复，只引用其结论 |
| `MODULE_REUSE_DECISIONS.md` | 单模块复用决策记录 | 保留；新模块立项时继续回填 |
| `OPEN-SOURCE-ADOPTION-REGISTER.md` | 许可证登记 | 保留；本文件新增项需回填 |
| `OPENPROOF-MULTI-MODULE-ARCHITECTURE.md` | 平台契约（`Subject`/`Result`/`Evidence`/`Event`） | **本文件服从其裁定**，不新增平台对象 |
| `PHASE4-STRATEGIC-REVIEW-AND-WORKBENCH-DECISION.md` | Viewer 实测（agentplay 集成评估） | 保留；本文件把 agentplay 归为"观察层候选"，不重复实测 |

**新登记的冲突（不改旧文档，只登记）**：

| # | 冲突 | 说明 |
|---|---|---|
| E-01 | 旧文档主张"工作台可集成 agentplay" | 本轮结论：agentplay 可作为**可选观察层**，但平台 UI 必须自研（否则差异化消失） |
| E-02 | 旧文档"零依赖"与平台 Web 化 | 解法：内核零依赖；UI 走标准库 HTTP + 静态资源，FastAPI 仅作可选 extra |
| E-03 | 平台文档"不做插件平台" | 与"集成百家"不冲突：**Class B 外部适配器**就是插件位，只是不加载第三方 Python 代码 |
