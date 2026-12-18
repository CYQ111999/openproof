# 技术采用登记制度与候选清单

建立日期：2026-12-13　证据：[A] LICENSE/源码确认；[B] GitHub API；[C] 推断

> OpenProof 当前许可证：**Apache-2.0**（`LICENSE`，`pyproject.toml`）[A]。
> **可阅读、参考高星仓库源码，并允许逐案复用代码；复用须在登记表记录来源/commit/SPDX/复用文件，
> 保留上游版权与许可声明并满足来源许可证条件（详见 §3）。**
> 不得因参考项目许可证不同而更改 OpenProof 许可证 [A]。

---

## 1. 登记制度（每项技术采用必须填写）

| 字段 | 说明 |
|------|------|
| 来源仓库 | 完整 URL + commit/tag + 采集日期 |
| 许可证 | SPDX 标识；若是 NOASSERTION/自定义需人工法务复核 |
| 技术方案 | 一句话说明解决什么问题 |
| 具体参考文件 | 实际读过的路径/函数（可追溯） |
| 复制程度 | 无 / 仅思想 / 接口参考 / 直接复制（逐案审批 + 登记具体文件与许可证归属） |
| 依赖与安全风险 | 是否引入运行时/构建依赖；供应链与更新风险 |
| 维护成本 | 谁维护、升级频率、失效回退 |
| NOTICE 要求 | Apache-2.0 NOTICE 是否需追加；LGPL/MIT 归属声明位置 |
| 审核状态 | 待研究 / 已研究待批 / 已批准 / 已否决（附理由） |

---

## 2. 候选技术登记表（本轮）

| # | 来源（采集 2026-12-13） | 许可证 | 技术方案 | 参考文件 | 复制程度 | 依赖/风险 | 维护成本 | NOTICE | 状态 |
|---|------------------------|--------|----------|----------|----------|-----------|----------|--------|------|
| 1 | gitleaks/gitleaks v8.30.1 | MIT | 可选密钥检测二进制；严重度映射 | `detect/detect.go`、`_gitleaks_severity()` 对照 | 思想/接口参考 | 可选二进制；feature-complete，作者转向 betterleaks [A] | 低；规则集稳定 | MIT 归属文档 | 已研究待批（维持现状） |
| 2 | google/osv-scanner v2.7.1 | Apache-2.0 | 可选依赖漏洞工具 | `exit_code_redirect.sh`、`dependency_scanner.py` | 接口参考 | 可选二进制；pyproject.toml 参数问题未解 [A] | 中；需跟进 CLI 变更 | Apache 归属 | 已研究待批（修复参数） |
| 3 | trivy | Apache-2.0 | Artifact/Scanner 接口与模块分层 | `pkg/fanal/artifact/artifact.go:87`、`pkg/plugin/` | 仅思想 | 无依赖（不引入二进制） | 低 | 无需 | 已研究（架构参考） |
| 4 | zizmor v1.33.1 | MIT | CI/CD 安全模块参考；yamlpatch 最小改动修复思想 | `crates/` 结构 | 仅思想 | 若未来集成需新二进制 | 中 | MIT 归属（若集成） | 储备 |
| 5 | semgrep v1.189.0 | LGPL-2.1 | SAST 规则兼容思路 | `README.md`、`CLAUDE.md` 存在性 | 仅思想 | **LGPL 与 Apache 混用需法务复核** | 高（规则生态） | LGPL 合规审查 | 仅研究，不采用代码 |
| 6 | opengrep v2.1.0 | LGPL-2.1 | Semgrep 兼容 SAST、SARIF | `README.md`、workflows | 仅思想 | 同上 LGPL 风险 | 中 | LGPL 合规审查 | 仅研究 |
| 7 | reviewdog v0.21.3 | MIT | diff→comment→fail_level 结构化审查；SARIF 严重度 | `diff.go`/`fail_level.go` 文件名 | 思想/格式参考 | 无依赖 | 低 | MIT 归属（若借鉴代码） | 已研究待批（SARIF 格式） |
| 8 | ossf/scorecard v5.7.0 | Apache-2.0 | 一检查一测试+注册表模式 | `ARCHITECTURE.md`、`checks/` | 仅思想 | 无依赖 | 低 | 无需 | 已研究（模式参考） |
| 9 | MCP / modelcontextprotocol/servers | 见仓库 NOASSERTION；SDK 多为 Apache/MIT | STDIO MCP server 作为 Agent 接入 | 官方架构文档、`servers/README.md` | 协议/接口遵循 | 若引入 Python SDK = 新运行时依赖（需授权） | 中 | 依 SDK 许可证 | 待批（阶段三） |
| 10 | Cursor Agent Plugins 开放标准 | 官方文档 | 打包 rules/skills/hooks/MCP | `https://cursor.com/docs/plugins` | 格式遵循 | 无代码依赖 | 低 | 无 | 待批（阶段三） |
| 11 | context-mode | ELv2 | setup/repair/doctor、hooks fail-open、证据化基准 | `CONTEXT-MODE-STUDY.md`（已有报告） | 参考/可逐案复用 | ELv2 允许 use/copy/modify/distribute/商用；禁托管服务、须留声明+标注修改；不得改 OpenProof 许可 | 中 | 复用则保留 ELv2 声明并标注修改 | 已研究（2026-12-16 放宽，可逐案复用） |
| 12 | aider / continue | Apache-2.0 | RepoMap / ContextRetrieval 思路对比 | `aider/repomap.py`、`continue/core/autocomplete/context/` | 仅思想 | aider 停滞；continue 为 TS 栈 | 中-高 | 无需 | 储备，不直接采用 |

---

## 3. 合规红线

- **阅读与参考**：允许阅读、分析任何高星仓库源码作为设计参考（含 ELv2/AGPL 等项目）。
- **逐案复用代码**：允许复用，须单独审批并在本表记录来源 URL/commit、SPDX 许可、具体复用文件、
  保留上游版权/许可声明；满足来源许可证附加条件（见下）。不因复用更改 OpenProof 的 Apache-2.0 许可。
- **LGPL-2.1（semgrep/opengrep）**：链接其库需法务复核（copyleft 传染性）；复制其代码同样须逐案评估。
- **ELv2（context-mode）**：允许复用；须遵守三条限制——不得作为托管/管理服务向第三方提供、
  不得绕过 license key 或移除其保护功能、不得删改版权/许可声明，且修改版须显著标注已修改。
- **NOASSERTION（MCP servers 仓库）**：其官方声明"参考实现非生产级"，不得直接用于生产。
- **Apache-2.0（OpenProof）**：若采用 Apache 项目代码，需在 NOTICE 中保留归属声明。

---

## 4. 待决事项

1. SARIF 输出是否纳入 schema 1.1（需评估 reviewdog 格式细节与 gh code scanning 兼容）[C]。
2. MCP Python SDK 是否引入为运行时依赖（当前零依赖是核心卖点，需慎重）[C]。
3. betterleaks 是否作为 gitleaks 后继纳入候选（作者已转向，需跟踪）[C]。

---

## 5. 后续双语化需求

登记表若公开，许可证与合规红线部分需英文版（法律相关措辞需谨慎）。

---

## 6. 批次 1 契约借鉴登记（2026-12-14；采集依据：§9 GitHub API + LICENSE 原文）

| 来源 URL | 项目 / 许可 | 具体借鉴 | 复制程度 | 依赖/风险 | 审核状态 |
|---|---|---|---|---|---|
| https://github.com/langchain-ai/langgraph | LangGraph / MIT | `state + checkpoint + interrupt` 思想 → `DirectionChange.state` 与 `transition()` 的显式流转规则 | **仅思想** | 零依赖；不引入其运行时 | 已研究，仅思想采用 |
| https://github.com/mem0ai/mem0 | mem0 / Apache-2.0 | 项目上下文分类思想 → `Memory.category`（chat/skill/wiki/code_graph）与 `retrieval_keys` | **仅思想** | 零依赖；不引入向量库/embedding | 已研究，仅思想采用 |
| https://github.com/TencentCloud/TencentDB-Agent-Memory | TencentDB-Agent-Memory / MIT | 本地优先团队记忆的分类模型 → `Memory` 四分类与版本字段 | **仅思想** | 零依赖；本地文件契约 | 已研究，仅思想采用 |
| https://github.com/open-telemetry/semantic-conventions | OTel Semantic Conventions / Apache-2.0 | GenAI `invoke_agent` / `execute_tool` 字段名 → `contract.semantic_payload()` | **仅思想** | 零依赖；只对齐字段名，不导出 OTLP | 已研究，仅思想采用 |
| https://github.com/ag-ui-protocol/ag-ui | AG-UI / MIT | `RUN_*` / `TOOL_CALL_*` / `STATE_DELTA` 分类 → `EVENT_PROTOCOL.md` §6 对齐表 | **仅思想** | 零依赖；不引入其协议实现 | 已研究，仅思想采用 |
| https://github.com/raga-ai-hub/RagaAI-Catalyst | RagaAI-Catalyst / Apache-2.0 | 执行轨迹时间线思想 → `DirectionAssessment.basis` 五类可追溯依据 | **仅思想** | 零依赖；不复制 UI/组件 | 已研究，仅思想采用 |
| https://github.com/langfuse/langfuse | Langfuse / MIT Expat（`ee/` 等目录为独立商业许可） | 可观测模型思想参考；**不读取、不复制 `ee/`** | **仅思想** | 零依赖；商业许可目录明确排除 | 已研究，仅思想采用 |
| https://github.com/langgenius/dify | Dify / 修改版 Apache-2.0 + 附加条款 | 仅登记为**不采用**：交互设计受外观专利保护，UI 不可照搬 | **仅思想**（本轮未采用） | 零依赖；不复制 UI | 已否决 UI 采用 |
| https://github.com/n8n-io/n8n | n8n / Sustainable Use License | 仅登记为**不采用**：不复制代码 | **仅思想**（本轮未采用） | 零依赖 | 已否决代码采用 |
| https://github.com/microsoft/autogen | AutoGen / archived | 仅历史背景，不作为本轮来源 | **仅思想**（未采用） | 零依赖 | 已否决 |

本轮未直接复制任何第三方源码；未安装任何包；`pyproject.toml` 的 `dependencies` 仍为 `[]`。

---

## 7. 批次 2 规划与执行借鉴登记（2026-12-14）

| 来源 URL | 项目 / 许可 | 具体借鉴 | 复制程度 | 依赖/风险 | 审核状态 |
|---|---|---|---|---|---|
| https://github.com/langchain-ai/langgraph | LangGraph / MIT | 计划步骤的显式状态与确认门控思想 → `PlanStep.needs_approval` / `goalrun._executable_steps` | **仅思想** | 零依赖；未引入其运行时 | 已研究，仅思想采用 |
| https://github.com/open-telemetry/semantic-conventions | OTel Semantic Conventions / Apache-2.0 | `invoke_agent` / `execute_tool` 语义 → `agent.invoked` / `tool.executed` 事件接入 | **仅思想** | 零依赖；只对齐字段名 | 已研究，仅思想采用 |
| https://github.com/ag-ui-protocol/ag-ui | AG-UI / MIT | `RUN_STARTED` / `TOOL_CALL_*` 分类 → 事件触发时机 | **仅思想** | 零依赖 | 已研究，仅思想采用 |

规划器为本地规则/模板实现，未调用任何 LLM API；未复制第三方源码；
`pyproject.toml` 的 `dependencies` 仍为 `[]`。

---

## 8. 批次 4 主线治理借鉴登记（2026-12-14）

| 来源 URL | 项目 / 许可 | 具体借鉴 | 复制程度 | 依赖/风险 | 审核状态 |
|---|---|---|---|---|---|
| https://github.com/langchain-ai/langgraph | LangGraph / MIT | state + checkpoint + interrupt 思想 → `contract.DirectionChange` 状态流转与治理时间线的"已批准主线"不变量 | **仅思想** | 零依赖；未引入其运行时 | 已研究，仅思想采用 |
| https://git-scm.com/doc | Git / GPL-2.0（仅概念） | 主线/分支/PR/合并/撤销的**命名类比** → `docs/schema.md` 概念映射表 | **仅命名类比** | 未引入 git 命令或源码；前端用 CSS 自绘分支图 | 已登记，仅概念采用 |
| https://github.com/raga-ai-hub/RagaAI-Catalyst | RagaAI-Catalyst / Apache-2.0 | 执行轨迹时间线与 basis 思想 → `TimelineNode.basis` / `reasons` 可追溯字段 | **仅思想** | 零依赖；不复制 UI | 已研究，仅思想采用 |

本轮未复制任何第三方源码；未安装任何包；`pyproject.toml` 的 `dependencies` 仍为 `[]`。

---

## 9. 批次 3 能力适配层与画布借鉴登记（2026-12-14）

| 来源 URL | 项目 / 许可 | 具体借鉴 | 复制程度 | 依赖/风险 | 审核状态 |
|---|---|---|---|---|---|
| https://modelcontextprotocol.io/specification | MCP / 官方开放协议（无代码复制） | JSON-RPC `initialize` / `notifications/initialized` / `tools/call` 帧结构 → `adapters.McpStdioAdapter` 的帧构造 | **协议对齐 / 仅思想** | 零第三方 SDK、零网络；仅本地 stdio 帧，标注"设计态，未接真实 server" | 已研究，仅协议对齐采用 |
| https://github.com/modelcontextprotocol/python-sdk | MCP Python SDK / MIT | 仅确认 NOT 采用：引入 SDK 会破坏零依赖承诺 | **未采用**（仅思想参考） | 无依赖引入 | 已否决 SDK 依赖 |
| https://github.com/xyflow/xyflow | React Flow (@xyflow/react) / MIT | 画布沿用**项目已有依赖**（批次前已在 package.json），本轮未新增/未升级；节点位置改由 localStorage 视图状态承载 | **API 使用（非复制）** | 无新增 npm 包；位置不进入 workflow 执行定义 | 已研究，沿用现状 |

本轮新增 `openproof/runtime/adapters.py`（统一 CapabilityAdapter 契约 + 真实内置 subprocess 适配器 + MCP 设计态 stdio 骨架），
复用既有 `registry` / `manifest` / `adapter` / `mcp` / `planner`，未复制任何第三方源码；
`pyproject.toml` 的 `dependencies` 仍为 `[]`，前端 `package.json` 依赖未变。

---

## 10. 批次 5 连接器中心借鉴登记（2026-12-14）

| 来源 URL | 项目 / 许可 | 具体借鉴 | 复制程度 | 依赖/风险 | 审核状态 |
|---|---|---|---|---|---|
| https://modelcontextprotocol.io/specification/2024-11-05/server/tools | MCP Servers / 开放协议（无代码复制） | 声明式连接（command/args 或 URL）、stdio + Streamable HTTP 两 transport、三帧 `initialize`/`tools/list`/`tools/call` → `mcpserver.py` 帧构造与 `connector.py` 的 `mcpServers` 配置片段 | **仅机制 / 协议对齐** | 零第三方 SDK、零网络出站；只暴露本机真实验证能力 | 已研究，仅机制借鉴采用 |
| https://github.com/ComposioHQ/composio | Composio / MIT | `mcp:true` 一行暴露端点、provider adapter 统一多客户端、session 动态发现工具的思想 → 连接包"给 AI 的指令 + 可解析 MCP 配置 + 健康地址"自描述结构 | **仅机制** | 不接其云托管、不复制适配器源码；信任级别复用 manifest.TRUST_LEVELS | 已研究，仅机制借鉴采用 |
| https://docs.n8n.io / https://www.activepieces.com/docs | n8n (Sustainable Use) / Activepieces (MIT+EE) | 仅确认其许可受限/含 EE，**不采用、不复制**任何代码或 UI | **未采用** | 无依赖引入 | 已否决 |

本轮新增 `openproof/runtime/mcpserver.py`（MCP 三帧 + stdio/HTTP 双 transport，复用 mcp/adapter 协议常量）与
`openproof/runtime/connector.py`（ConnectorSpec 声明 + workbuddy 样板 + 真实参数连接包 + 真握手 verify），
复用既有 `registry` / `planner` / `goalrun` / `verdict` / `evidence` / `taskstore`，未复制任何第三方源码；
工具调用走真实执行产出 verdict/evidence，无假 PASS；不入站调度、不接云、不付费。
`pyproject.toml` 的 `dependencies` 仍为 `[]`，前端 `package.json` 依赖未变。

---

## 11. 批次 6 A 类高星能力隔离接入（2026-12-15）

模式：**独立 venv + 子进程 CLI**，工具本体只在 venv 内 import，不进内核依赖、不复制源码。
三工具各真跑小样本产出真实产物（HTML→Markdown / HTML→MD / CSV→JSON），失败路径真实 ERROR 非假 PASS。
venv 与 pip 缓存全部落 D 盘；生成机路径为实测参照，**换机需替换** `OPENPROOF_EXTERNAL_TOOLS_ROOT` 指向本机 venv 根目录。

| 工具 | 来源 URL / tag / 采集日期 | SPDX（来源） | venv 路径（生成机实测） | 子进程调用命令 | 复制程度 | 依赖/维护风险 | 审核状态 |
|---|---|---|---|---|---|---|---|
| Docling | https://github.com/docling-project/docling · v2.68.0 · 2026-12-15 | **MIT**（仓库 LICENSE + PyPI Classifier `License :: OSI Approved :: MIT License`）[A] | `D:/workbuddy工作文档/openproof-venvs/docling` | `<venv>/Scripts/python.exe <module.dir>/wrapper.py <subject> <run_dir>`；wrapper 内 `DocumentConverter().convert()` → `export_to_markdown()`/`export_to_dict()` | **仅调用工具 / 无代码复制** | 依赖树大（torch/transformers 等）；本机用 `docling-ibm-models>=3.9.1,<4` 元数据 + 轻量依赖支撑 HTML 纯解析路径；PDF/OCR 的 ML 模型需另装 torch，缺失时 `health()` 据实反映 | 已核实许可，已批准（隔离调用） |
| MarkItDown | https://github.com/microsoft/markitdown · v0.1.10 · 2026-12-15 | **MIT**（仓库 LICENSE + PyPI `License-Expression: MIT`）[A] | `D:/workbuddy工作文档/openproof-venvs/markitdown` | `<venv>/Scripts/python.exe <module.dir>/wrapper.py <subject> <run_dir>`；wrapper 内 `MarkItDown().convert()` → `.markdown` | **仅调用工具 / 无代码复制** | 转换器注册表依赖多（magika/markdownify/xml/pptx/docx 等）；部分格式（Azure/OpenAI/语音）需额外依赖，缺失走真实 SKIPPED | 已核实许可，已批准（隔离调用） |
| DuckDB | https://github.com/duckdb/duckdb · v1.5.4 · 2026-12-15 | **MIT**（DuckDB Foundation，仓库 LICENSE + PyPI `License-Expression: MIT`）[A] | `D:/workbuddy工作文档/openproof-venvs/duckdb` | `<venv>/Scripts/python.exe <module.dir>/wrapper.py <subject> <run_dir>`；wrapper 内 `duckdb.sql()` → 真实 CSV 查询结果 JSON | **仅调用工具 / 无代码复制** | 单 wheel 轻量、无重依赖；本地嵌入式查询无网络出站 | 已核实许可，已批准（隔离调用） |

本轮新增 `openproof/runtime/external_tools.py`（三个 `CapabilityAdapter` 子类，复用既有 `adapters.invoke` 的 subprocess transport 与 `registry`/`manifest`/`planner`），
新增 `tests/test_external_tools.py`（契约测试恒跑 + 真实 e2e 按 `health()` 真探测），
新增 `docs/guides/EXTERNAL-TOOLS-GUIDE.md`（安装/启用/卸载/离线回退）。未复制任何第三方源码；
未改内核 11 模块；`pyproject.toml` 的 `dependencies` 仍为 `[]`，前端 `package.json` 未变。
安装/启用/卸载与失败语义详见 `docs/guides/EXTERNAL-TOOLS-GUIDE.md`。

---

## 12. 批次 6 第二批：Playwright 系 + Semgrep 隔离接入（2026-12-15）

沿用 §11 的 `_VenvToolAdapter` + wrapper 字符串 + manifest + `adapter_mod.invoke` subprocess transport，无第二套机制。
四工具各独立 venv（全 D 盘），工具本体只在子进程调用、不 import 进内核、不复制源码。
来源 SPDX 以**已安装包元数据 + 官方仓库 LICENSE** 为准（非任务提示词的转述）。

| 工具 | 来源 URL / 版本 tag / 采集日期 | SPDX（来源实证） | venv / 运行时（生成机，换机替换） | 子进程调用命令 | 复制程度 | 依赖/维护风险 | 审核状态 |
|---|---|---|---|---|---|---|---|
| Playwright (node) | https://github.com/microsoft/playwright · v1.65.2 · 2026-12-15 | **Apache-2.0**（安装包 `package.json` license + 仓库 LICENSE [A]；任务提示词写 MIT 与实证不符，以实证为准） | node 包 `D:/workbuddy工作文档/_node_modules/node_modules/playwright`；venv `D:/workbuddy工作文档/openproof-venvs/playwright`；Chrome `D:/workbuddy工作文档/_browsers/chromium-1255/chrome-win64/chrome.exe` | wrapper 写 `run_dir/render.js`，`node render.js <NODE_PLAYWRIGHT> <chrome> <subject>` → 真实 title/正文 → `page.json` | **仅调用工具 / 无代码复制** | 复用本机已装 node 包，零下载；Chrome 路径经 `OPENPROOF_CHROMIUM` 覆盖；`PLAYWRIGHT_BROWSERS_PATH` 固定 D 盘避免装 C 盘 | 已核实许可，已批准（隔离调用，真跑通过） |
| Playwright MCP | https://github.com/microsoft/playwright-mcp · v0.0.87 · 2026-12-15 | **Apache-2.0**（安装包 `package.json` license + 仓库 package.json [A]） | venv `D:/workbuddy工作文档/openproof-venvs/playwright-mcp`；CLI `D:/workbuddy工作文档/openproof-venvs/playwright-mcp/node_modules/@playwright/mcp/cli.js` | wrapper 内 `node <CLI> --headless` 子进程 → JSON-RPC `initialize` + `tools/list` 只读握手 → `mcp_session.json` | **仅调用工具 / 无代码复制** | npm 安装（cache 落 D 盘）；握手真列工具（browser_close 等），不调用写操作、不接云 | 已核实许可，已批准（隔离调用，真跑通过） |
| Chrome DevTools MCP | https://github.com/ChromeDevTools/chrome-devtools-mcp · v1.16.0 · 2026-12-15 | **Apache-2.0**（安装包 `package.json` license + 仓库 LICENSE [A]） | venv `D:/workbuddy工作文档/openproof-venvs/chrome-devtools-mcp`；CLI `D:/workbuddy工作文档/openproof-venvs/chrome-devtools-mcp/node_modules/chrome-devtools-mcp/out/Default/gen/src/bin/chrome-devtools-mcp.js`（版本相关，换版本查 package.json `bin`） | wrapper 内 `node <CLI> --headless`（设 `CHROME_PATH`）→ 同上握手 → 真列工具（click 等）；需本机真实 Chrome（`OPENPROOF_CHROMIUM`） | **仅调用工具 / 无代码复制** | 依赖本机 Chrome；无 Chrome → `health=false` + SKIPPED，不冒充会话；只读 tools/list | 已核实许可，已批准（隔离调用，真跑通过） |
| Semgrep | https://github.com/semgrep/semgrep · PyPI 1.189.0（2026-12-16 已装 1.189.0）· 2026-12-15 | **LGPL-2.1-or-later**（PyPI `License-Expression` + 官方文档 LGPL-2.1 [A]） | venv `D:/workbuddy工作文档/openproof-venvs/semgrep` | `<venv>/Scripts/python.exe wrapper.py <subject> <run_dir>`：wrapper 写 `run_dir/rule.yml`（rule id `openproof.demo-eval`）→ `<venv>/Scripts/semgrep.exe scan --config <run_dir>/rule.yml --json --quiet --metrics=off <subject>` → `findings.json` | **仅调用工具 / 无代码复制** | wheel 61.8MB，2026-12-15 代理 ~10kB/s 曾 SKIPPED；2026-12-16 设 TMPDIR/PIP_CACHE_DIR 落 D 盘重试 8m18s 装成，health=true，真扫 `findings.json`（`python -m semgrep` 自 1.38.0 弃用且污染 stdout，改用 `semgrep.exe`；`--metrics=off` 关遥测） | 已核实许可，已批准（隔离调用，真跑通过） |

本轮在 `external_tools.py` 新增 `PlaywrightAdapter` / `SemgrepAdapter` / `PlaywrightMcpAdapter` /
`ChromeDevToolsMcpAdapter`（后两者覆写 `health()` 探测 node CLI + Chrome，而非 python import），
扩展 `tests/test_external_tools.py`（PARAMS2 四工具：每工具 1 契约 + 1 真 e2e + 1 失败路径），
更新 `docs/guides/EXTERNAL-TOOLS-GUIDE.md` §6。未复制任何第三方源码；未改内核 11 模块；
`pyproject.toml` 的 `dependencies` 仍为 `[]`，前端 `package.json` 未变。
Playwright 采用 node 包 + 现成 Chrome（非 Python wheel），因 Python playwright wheel 42.7MB 在本机速率需 ~95 分钟；
该决策仍满足"独立 venv + 子进程 + 零内核依赖"，且工具本体不 import 进内核。

---

## 13. v0.2.0 签名 baseline 采用登记（2026-12-16）

按 [R4 许可与归属](PUBLIC-CONTRIBUTION-GOVERNANCE.md) 逐案登记：本项目只借鉴设计思想，
未复制上游源码，因此无需追加上游 NOTICE 文件；仍记录来源、commit、许可与参考文件以便追溯。

| 字段 | 登记内容 |
|---|---|
| 来源仓库 / commit / 采集日期 | https://github.com/Yelp/detect-secrets · `5e141933554a0b74e7341841f318be21e895339c`（master，2026-04-02）· 采集 2026-12-16 [B] |
| 许可证 | **Apache-2.0**（仓库根 `LICENSE` 原文 "Apache License Version 2.0, January 2004"，版权行 `Copyright 2017-2018 Yelp Inc.`）[A] |
| 技术方案 | 把当前已知发现快照为项目本地 JSON baseline；后续扫描只对新发现报警，避免海量历史密钥阻塞 CI。 |
| 具体参考文件 | `detect_secrets/core/baseline.py`（`create` / `load` / `format_for_output` / `save_to_file`：baseline 的 JSON 快照、版本升级与持久化职责）；`detect_secrets/core/secrets_collection.py`（由 `baseline.py` 引用，承载发现集合的 JSON 归属）[A] |
| 复制程度 | **仅思想**：只借"哈希身份 + 本地 baseline JSON + 与上次对比"思想；OpenProof 的 `signed_baseline.py` 由标准库 `hashlib`/`json` 独立实现，字段、schema、校验和算法与上游不同，无逐行复制。 |
| 依赖与安全风险 | 零新增依赖；未安装/未 vendoring 上游包，不执行其代码；baseline 只含规则、相对路径、行号、严重度与内容摘要，不含密钥字面量；顶层 checksum 只检完整性，不冒充认证签名。 |
| 维护成本 | 上游升级不影响本实现；本仓库维护 `openproof-signed-baseline/1` schema 与测试。若未来格式变更需显式 version bump + 迁移策略。 |
| NOTICE 要求 | 无代码复制，OpenProof 保持 Apache-2.0；无需追加上游 NOTICE。归属说明留在本登记册、`openproof/signed_baseline.py` 模块 docstring 与 README/docs 中。 |
| 审核状态 | **已研究，仅思想采用**（符合 R4 逐案复用纪律）；未引入许可证冲突。 |

---

## 14. v0.2.0 PR 模式采用登记（2026-12-16）

按 R4 许可与归属逐案登记。本轮只借结构化流水线思想，未复制上游源码，不追加
上游 NOTICE 文件；记录来源以便追溯。

| 字段 | 登记内容 |
|---|---|
| 来源仓库 / commit / 采集日期 | https://github.com/reviewdog/reviewdog · `427d41c9e7e86c439adfdc7ae115d4164089e035`（master，2026-12-16）· 采集 2026-12-16 [A] |
| 许可证 | **MIT**（仓库根 `LICENSE` 原文 `MIT License`，版权行 `Copyright (c) 2016 haya14busa`）[A] |
| 技术方案 | PR 扫描按 diff 限定范围，再把真实 finding 渲染成结构化评论，并由显式 fail level 决定门禁结论，而不是把多步语义塞进一个退出码。 |
| 具体参考文件 | `diff.go`（git diff 结果解析的边界划分）；`comment.go`（comment 作为独立输出通道）；`fail_level.go`（`FailLevel` 枚举与 `ShouldFail(severity)` 的阈值判定向）[A] |
| 复制程度 | **仅思想**：OpenProof 的 `pr_mode.py` 用标准库 `subprocess`/`Path` 独立实现 `--since` 变更集与 Markdown 渲染；`exit_codes.evaluate()` 仍是既有阈值门禁。字段名、schema、渲染文本与上游均不同，无逐行复制。 |
| 依赖与安全风险 | 零新增依赖；未安装/未 vendoring 上游包，不执行其代码。评论只含真实 finding 的严重度、规则、相对 `file:line` 与脱敏消息；路径与密钥再过一层隐私/脱敏，即便 `--include-path` 也不输出绝对路径或密钥字面量。不调用 GitHub API、不发评论。 |
| 维护成本 | 上游升级不影响本实现；本仓库维护 `--since` 的 git 命令契约与 PR 评论文本。若未来格式变更需显式文档更新与测试跟进。 |
| NOTICE 要求 | 无代码复制，OpenProof 保持 Apache-2.0；无需追加上游 NOTICE。归属说明留在本登记册、`openproof/pr_mode.py` 模块 docstring 与 README/docs 中。 |
| 审核状态 | **已研究，仅思想采用**（符合 R4 逐案复用纪律）；未引入许可证冲突。 |

---

## 15. P1 Agent 验证钩子采用登记（2026-12-16）

按 R4 许可与归属逐案登记。本轮只借鉴"显式安装、可卸载的托管式 git 钩子"这一设计思想，
未复制上游源码，也不追加上游 NOTICE 文件；记录来源以便追溯。

| 字段 | 登记内容 |
|---|---|
| 来源仓库 / commit / 采集日期 | https://github.com/pre-commit/pre-commit · `60fc0f46df50e81255d3db66477bcea4222f5155`（main，提交时间 2026-12-11T21:22:16Z）· 采集 2026-12-16 [A]（GitHub REST `GET /repos/pre-commit/pre-commit/commits/main`） |
| 许可证 | **MIT**（GitHub REST `GET /repos/pre-commit/pre-commit/license`：`spdx_id=MIT`，`LICENSE` 首行 `Copyright (c) 2014 pre-commit dev team: Anthony Sottile, Ken Struys`）[A] |
| 技术方案 | 把 git 钩子的安装/卸载作为显式命令，交给用户决定；钩子脚本本身保持最小，只负责调用真正的检查逻辑，检查逻辑继续复用项目既有路径。 |
| 复用文件 | **无源码复制**。思想层面参考 pre-commit 的"托管式 hook 安装 + 用户显式启用 + 可逆卸载"契约；本轮未逐行阅读或引入上游任何代码文件，`openproof/agent_hook.py` 由标准库 `subprocess`/`Path` 独立实现。 |
| 复制程度 | **仅思想，无源码复制**；生成的 `pre-commit` 脚本、标记、状态提示、安装/卸载语义均为 OpenProof 自有设计，与上游脚本文本不同。 |
| 依赖与安全风险 | 零新增依赖；未安装、未 vendoring、未执行上游代码。安装由 `openproof install-hook` 显式触发，扫描路径从不改写 `.git`；已有钩子绝不覆盖，卸载只删除带 OpenProof 标记的文件。钩子通过 `openproof hook` 复用 `scan --since HEAD --no-report`，输出沿用隐私/密钥脱敏，不上传任何内容。 |
| 维护成本 | 上游升级不影响本实现；本仓库维护生成脚本文本、标记与 `--fail-on` 嵌入规则。若未来变更脚本格式需显式版本化与测试跟进。 |
| NOTICE 要求 | 无代码复制，OpenProof 保持 Apache-2.0；无需追加上游 NOTICE。归属说明留在本登记册、`openproof/agent_hook.py` 模块 docstring 与 README/docs 中。 |
| 审核状态 | **已研究，仅思想采用**（符合 R4 逐案复用纪律）；未引入许可证冲突。 |

---

## 16. P1 结果可解释性采用登记（2026-12-16）

本轮**没有复用任何外部仓库的源码或设计思想**，按 R4 逐案登记为"无复用"，以便监督方核对。

| 字段 | 登记内容 |
|---|---|
| 结论 | **无外部采用（no adoption）**。未读取、未复制、未 vendoring、未执行任何第三方仓库源码；也没有把某个上游工具的"可解释性"方案作为模板。 |
| 设计来源 | 完全由 OpenProof 自身既有真实数据推导：`openproof/models.py` 的 `Finding` / `ScanResult`、`openproof/secrets_scanner.py` 的 `PATTERNS` 与 gitleaks 对齐表、`openproof/exit_codes.py` 的 `GateDecision`、`openproof/baseline.py` 与 `signed_baseline.py` 的既有抑制语义、`openproof/privacy.py` / `utils.py` 的既有脱敏函数。未引入新的外部元数据或评分规则。 |
| 为什么无需上游归属 | 输出格式 `openproof.explain/1.0`、字段命名与排序、severity basis 文案、验证/抑制提示均由本仓库新写；不存在需要标注的上游来源，也不产生新的许可证/NOTICE 义务。OpenProof 继续 Apache-2.0。 |
| 依赖与安全 | 零新增依赖，纯标准库；解释层只消费已完成扫描的结果，不重新调用工具、不调用 GitHub API、不上传任何数据，并对所有文本二次脱敏。 |

---

## 17. P2 批量扫描采用登记（2026-12-16）

本轮**没有复用任何外部仓库的源码或设计思想**，按 R4 逐案登记为“无复用”。

| 字段 | 登记内容 |
|---|---|
| 结论 | **无外部采用（no adoption）**。未读取、未复制、未 vendoring、未执行任何第三方仓库源码；未把上游批量扫描工具的并发/汇总方案作为模板。 |
| 设计来源 | 完全由 OpenProof 自身既有组件推导：`run_scan` 单仓入口、`Finding`/`ScanResult`、`redact_result_secrets`+`redact_result` 脱敏链、`build_sarif`/`build_explain` 映射、`exit_codes.evaluate` 门禁语义，以及既有 eventlog 文件锁的线程安全经验。`ThreadPoolExecutor` 来自 Python 标准库 `concurrent.futures`。 |
| 为什么无需上游归属 | 输出 schema `openproof.batch/1.0`、目标 id/label/fingerprint 设计、失败隔离与退出码优先级、SARIF 批次属性均为本仓库新写；不存在需要标注的上游来源，也不产生新的许可证/NOTICE 义务。OpenProof 继续 Apache-2.0。 |
| 依赖与安全 | 零新增依赖，纯标准库；批量层不修改 `.git`、不调用 GitHub API、不上传任何数据，所有文本沿用现有脱敏链并额外回显路径脱敏。 |

---

## 18. P2 趋势仪表盘采用登记（2026-12-16）

本轮**没有复用任何外部仓库的源码或设计思想**，按 R4 逐案登记为“无复用”。

| 字段 | 登记内容 |
|---|---|
| 结论 | **无外部采用（no adoption）**。未读取、未复制、未 vendoring、未执行任何第三方仓库源码；未把上游趋势仪表盘或前端图表库作为模板。 |
| 设计来源 | 完全由 OpenProof 自身既有组件推导：`scan`/`batch`/`explain` 的真实 JSON 输出、`exit_codes.evaluate` 门禁、`privacy.sanitize_text` + `utils.redact_secrets_in_text` 脱敏链、既有 `web/src/components/ui/charts.tsx` 的 Spectrum/Legend/Meter 与统一 `nav.ts` 导航表。图表用原生 SVG + 既有组件，未引入图表库。 |
| 为什么无需上游归属 | 历史 schema `openproof.history/1.0`、聚合 schema `openproof.trends/1.0`、原子写/损坏降级规则、趋势页布局与字段映射均为本仓库新写；不存在需要标注的上游来源，也不产生新的许可证/NOTICE 义务。OpenProof 继续 Apache-2.0。 |
| 依赖与安全 | 零新增 Python 依赖、零新增 npm 包；`pyproject.toml dependencies=[]`、`web/package.json` 零 diff。历史层只读本地 JSON、只写本地 JSONL，不调用 GitHub API、不上传、不写二进制。前端只接受同源相对 `?data=` 路径，拒绝 URL scheme / protocol-relative / 父路径穿越。 |

---

## 19. P2 多语言规则扩展采用登记（2026-12-17）

本轮**没有复用任何外部仓库的源码或设计思想**，按 R4 逐案登记为“无复用”。任务明确允许参考
detect-secrets / gitleaks 的规则思想，但本轮选择**自行实现**，未读取、未复制、未 vendoring、
未执行上述或任何其他第三方仓库源码，也未复制其规则库文本。

| 字段 | 登记内容 |
|---|---|
| 结论 | **无外部采用（no adoption）**。6 条高置信 token 前缀规则与 2 条启发式赋值规则均由 OpenProof 依据公开凭证格式（Stripe `sk_live_`、Anthropic `sk-ant_`、npm `npm_`、GitLab `glpat-`、SendGrid `SG.`、Google `ya29.`）自行编写；这些前缀是公开文档化的标识，不是受版权限制的规则库内容。 |
| 设计来源 | 完全由 OpenProof 自身既有组件推导：`secrets_scanner.py` 的 `PATTERNS` 五元组结构与 `PLACEHOLDER_RE` 占位符降级语义、`utils.py` 的 `redact_secret`/`language_of`、`models.py` 的 `Finding`/`Severity`、`explain.py` 的 `_rule_meta` 与 `sarif.py` 的 `tool/category` ruleId 映射。 Shannon 熵下限（3.0 bits/char）依据通用信息论（base64 随机串 >5、hex ≈3.7、自然语言 <3），序列/结构检查为常识性误报控制，均非抄自上游。 |
| 为什么无需上游归属 | 规则 id、元数据表 `MULTILANG_PATTERNS`/`ASSIGN_RULES`、误报控制词表与启发式均为本仓库新写；不存在需要标注的上游来源，也不产生新的许可证/NOTICE 义务。OpenProof 继续 Apache-2.0。 |
| 复制程度 | **无源码复制、无正则文本复制**。未逐行阅读或引入 detect-secrets / gitleaks 任何规则文件；`openproof/multilang_rules.py` 由标准库 `re`/`math`/`collections` 独立实现。 |
| 依赖与安全 | 零新增 Python 依赖、零新增 npm 包；`pyproject.toml dependencies=[]`、`web/package.json` 零 diff。规则为 additive：不改动既有 `PATTERNS`/脱敏链/输出 schema/退出码；证据经 `redact_secret` 脱敏，无绝对路径、无完整密钥字面量、无二进制写入、不调用 GitHub API、不上传任何数据。 |

## 20. MCP Server 协议层采用登记（2026-12-17）

| 项目 | 记录 |
|---|---|
| 结论 | **无外部源码采用（no source adoption）**。MCP over stdio 协议层由 OpenProof 依据公开的 MCP 规范（JSON-RPC 2.0 帧、`initialize` / `notifications/initialized` / `tools/list` / `tools/call` 方法名、`content` / `structuredContent` / `isError` 工具结果形状）自行用 Python 标准库实现；未复制任何 SDK 或高星仓库的源码。 |
| 规范依据 | MCP 传输与方法的**思想与帧形状**来自公开协议规范（Model Context Protocol specification, `protocolVersion` 采用 `2024-11-05`，与仓库既有 `runtime/adapter.py` 客户端常量一致）。仅为协议约定，不属于受版权限制的源代码。OpenProof 未引入 MCP SDK：官方 Python SDK 需 Python ≥3.11 且带 pydantic/anyio/httpx 依赖，与本项目 Python ≥3.9、零依赖承诺冲突。 |
| 内部复用（非外部采用） | 全部能力来自 OpenProof 自身既有模块级公共函数：`scanner.run_scan`、`explain.build_explain_document`、`sarif.build_sarif`、`batch.run_batch` / `build_batch_document` / `load_targets` / `normalize_workers`、`history.load_document` / `records_from_document` / `append_records` / `aggregate_history`、`exit_codes.evaluate`，脱敏链 `report_generator.redact_result_secrets` + `privacy.redact_result` / `sanitize_text`。这些是同仓库内部复用，非上游采用。 |
| 与 protected kernel 的边界 | 仓库已有 `runtime/mcp.py`（MCP 客户端）、`runtime/mcpserver.py`（走 workflow/planner 的 MCP server）、`runtime/adapter.py` 的 `MCP_PROTOCOL_VERSION`。本轮**不修改**这些受保护文件；新层 `openproof/mcp_protocol.py` + `openproof/mcp_server.py` 是独立直接能力层，仅共享线路版本取值。 |
| 复制程度 | **无源码复制**。帧处理、工具定义、JSON-Schema 子集校验、stdio 入口与 stdout 隔离均为本仓库新写；`protocolVersion` 数值是为线路兼容而与既有客户端保持一致的公开协议常量，不是源代码复制。 |
| 依赖与安全 | 零新增 Python 依赖、零新增 npm 包；`pyproject.toml dependencies=[]`、`web/package.json` 零 diff。stdout 仅协议帧（ASCII-safe），诊断走 stderr；入口不调用 CLI 的 `_ensure_utf8_output()`。无网络调用、无上传、无二进制写入、不改 `.git/hooks`；唯一写入为显式 `openproof_history_record` 工具写本地 JSONL。OpenProof 继续 Apache-2.0，无新增 NOTICE 义务。 |

---

## 21. D 信任层：社区文档与 issue forms 采用登记（2026-12-17）

| 项目 | 记录 |
|---|---|
| 结论 | **无外部源码采用（no source adoption）**。CONTRIBUTING、SECURITY、对比矩阵与候选清单均为 OpenProof 自行撰写；issue forms 按 GitHub 公开 schema 自行编写。未复制任何高星仓库的文档或模板源码。 |
| GitHub issue forms | 字段结构（`name` / `description` / `title` / `labels` / `body` + `type` ∈ markdown/textarea/input/dropdown/checkboxes、`attributes`、`validations`）来自 GitHub 公开的 issue-forms 语法文档，属**格式遵循**，非受版权限制的源代码复制。`config.yml` 的 `blank_issues_enabled` / `contact_links` 同为公开配置字段。无 SDK、无依赖。 |
| 对比矩阵事实来源 | `docs/research/COMPARISON.md` / `COMPARISON-zh.md` 中关于其他项目的每条事实均取自其**公开 README 与 LICENSE**（2026-12 采集）：gitleaks（MIT，`--report-format sarif`、`gitleaks:allow`、`.gitleaksignore`、baseline）、detect-secrets（Apache-2.0，`--no-verify` 网络验证、baseline、`audit`、熵阈值）、TruffleHog（AGPL-3.0 v3+，默认主动验证 API、`--sarif`、`--concurrency`、`--filter-entropy`、700+ detectors）。这些是事实引用与归因，非源码复用；无法核实项标记 `Not verified`，无 benchmark 数字，未虚构对手缺陷。 |
| 复制程度 | **无源码复制**。所有文件为本仓库新写；仅遵循公开的格式规范并引用公开可查证的许可证/能力事实。 |
| 依赖与安全 | 零新增 Python 依赖、零新增 npm 包；`pyproject.toml dependencies=[]`、`web/package.json` 零 diff。全部文件为仓库内 Markdown/YAML 文本，无二进制、无绝对路径、无凭证字面量、无网络调用/上传。未在 GitHub 实际创建任何 issue / 标签 / milestone。OpenProof 继续 Apache-2.0，无新增 NOTICE 义务。 |


## 22. 前端信息层与模块地图采用登记（2026-12-18）

| 项 | 内容 |
|---|---|
| 结论 | **无外部源码采用（no source adoption）**。`CapabilityExplainer` 组件、`capability` 双语文案、示例页治理与 e2e 脚本均为 OpenProof 本仓库自行编写；未复制任何高星仓库的前端组件或设计系统源码。 |
| 模块地图 SVG | `web/public/module-map.svg` 来自 **OpenProof 自身宣传侧内部产物** `openproof-promotion/assets/module-map.svg`（基线 `cd0a466`，由本仓库 `openproof/` 真实模块的 docstring 与函数签名生成的静态文本 SVG，15 张能力卡）。属同一项目内部资产复用，不是外部第三方素材；无第三方 SPDX 义务，OpenProof 继续 Apache-2.0。SVG 纯文本、无 `<script>`、无外链/外链图片、无扫描数据。 |
| 设计思想 | “一句话定位 + 3 个动作 + 数据来源标签”为本轮针对本项目定位（`SKIPPED ≠ PASS`、本地优先、诚实标注）自行设计的信息层约定，非照搬外部组件库。 |
| 依赖与安全 | 零新增 Python 依赖、零新增 npm 包；`pyproject.toml dependencies=[]`、`web/package.json` 零 diff。仅 React 既有栈 + 纯 CSS/SVG。无绝对路径/凭证字面量进入用户可见文案（新增 202 条文案自检通过）；无网络上传、无二进制入库。 |
