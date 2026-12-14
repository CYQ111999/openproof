# OpenProof 战略评审补充：工作台决策与可执行研发路线

- 文档类型：战略评审补充（阶段四 + 战略升级后）
- 建立日期：2026-12-13（GMT+8）
- 前置（不推翻，只深化）：`OPEN_SOURCE_ECOSYSTEM.md`、`MODULE_REUSE_DECISIONS.md`、`UNIFIED_PLATFORM_ARCHITECTURE.md`、`TASK_CENTER_AND_DASHBOARD.md`、`OPENPROOF_MVP_ROADMAP.md`、`PHASE4-PRODUCT-VALUE-AND-MVP-STRATEGY.md`
- 本轮性质：**纯研究 + 文档**。未改代码、未重构、未建仓、未 Push、未发布、未上传本地数据、未改许可证、未产生收费 API 调用、未做任何对外动作。
- 证据等级：**[A]** 本机实测 / 源码直读 / GitHub REST API 一手直读；**[B]** 官方文档或一手来源；**[C]** 多来源同向观察；**[D]** 基于证据的推断；**[H]** 尚未验证的假设。
- 研究方式：2026-12-13 将 `Entelligence-AI/agentplay` 源码浅克隆到 `D:\workbuddy工作文档\_agentplay-research\agentplay`（只读研究副本），**逐文件阅读** Python 包、viewer 前端、schema、许可证与第三方声明；配合 GitHub REST API 读取仓库元数据、tag、commit。所有源码级结论标 [A]，不再依赖 README 转述。
- 评审纪律：不迎合任何预设（"必须自研"或"必须用 agentplay"）。以源码、许可证、集成成本、真实体验、长期维护为准据。

---

## 1. 执行摘要

1. **agentplay 结论（源码级 [A]）**：它是**成熟、认真、Apache-2.0、Python 零运行时依赖**的"会话回放观察器"，11 个 Agent 适配器、磁盘 transcript 零侵入采集、JSON 文件存储、React 19 前端、严格本机安全设计。**它不是验证工具，也不含 OpenProof 的四态语义**。它已经超出"纯观察器"：带 `fix`/`repos`/`autotune` 回写用户仓库的能力、邮箱订阅网络调用、账号门控 UI。旧文档"完全无网络/纯观察"的表述需据源码修正（第 2、12 节）。

2. **能否作为工作台底座 [A/D]**：技术上可以，但它是**事后回放**（replay），不是"以任务为中心的可信验证工作台"。直接采用会把 OpenProof 不需要的写回/订阅/Autotune 一起带进来，且前端二次开发需 Node 工具链。**不建议整体作为 OpenProof 产品底座**。

3. **能否作为独立可视化组件接入 [A]**：**可以，且成本最低**。viewer 的 `fileSource` 支持拖入任意 `agentplay/v1` JSON 在浏览器内解析、不上传；schema 与前端 zod 均 `additionalProperties/passthrough`。OpenProof 可生成符合该结构的文档（含验证事件 + 扩展字段）直接可视化，**零改上游**。源码推断的修正见第 14 节实测：`kind=verify` **有**独立颜色与 "Verify" 标签（`eventColors.ts`），但**四态没有原生区分**；语义保真的扩展字段前端完全不渲染，四态文案必须借 `verb`/`tool`/`err` 才能显示，证据字段始终不可见。

4. **三种路线推荐（第 4、5 节）**：**分阶段，不二选一**。
   - 近期 **方案 A（直接复用，零改上游）**：OpenProof 输出 agentplay/v1 文档，用其 viewer 展示。验证价值、零维护成本。
   - 中期**条件性方案 B（fork 二次开发）**：仅当真实用户证明"需要专用验证视图"才启动，且 fork + 回馈上游。
   - **方案 C（自研工作台）不推荐**：与成熟项目正面撞车、破坏零依赖、无用户证据。
   - 核心永远保持零依赖 CLI；工作台是**可选呈现层**。

5. **四层 MVP 与依赖（第 6–9 节）**：核心引擎 MVP（已具备，变更级可信验证）→ 可视化 MVP（最小验证视图 / agentplay 文档输出）→ Agent 接入 MVP（互操作，不自研 hook）→ 完整产品 MVP（一次任务闭环）。**最小完整闭环不需要先做 Agent 接入**——靠 scan 自身数据即可让用户"做一次任务、在统一界面看到结果"。

6. **第一个开发的模块（第 10 节）**：**变更级可信验证（含测试完整性核查）**。理由：需求证据最硬、已有 scan 基础、零新增依赖、不与成熟工具正面撞（做深非首创）。开发前先固化最小统一数据模型。

7. **差异化重述（第 11 节）**：护城河不是"聚合/评级/报告"，而是 **"本地零依赖 + 独立验证 + 四态诚实语义 + 可追溯证据"的可信内核**，以"易接入 + 统一任务记录 + 成熟能力整合 + 直观可视化"为体验层；其中可视化走复用、不自研底座。已实现 / 规划 / 假设三分见第 11 节与第 12 节。

---

## 2. agentplay 源码研究（14 项，全部 [A] 源码直读）

### 2.1 官方仓库与维护状态 [A]
- 仓库：`github.com/Entelligence-AI/agentplay`，Owner 为组织 `Entelligence AI, Inc.`，非 fork、未归档、未禁用。
- 创建：2026-10-14；`pushed_at` 2026-12-09；`stargazers` 379；`forks` 51；`open_issues` 27；主语言 Python；size 2346 KB。
- 判断：约 2 个月新项目，活跃度中上（有外部贡献者 PR #69/#71/#72/#73），但**尚属 Alpha**（pyproject `Development Status :: 3 - Alpha`），API/结构未承诺稳定。

### 2.2 最新版本与重要 Commit [A]
- 最新 tag **v0.2.6**（commit `ff5f83e`）；无正式 Release（`releases/latest` 返回 404）。版本见 `python/pyproject.toml` 与 `__init__.py`：`0.2.6`。
- `main` HEAD：`2f34d9b`（2026-11-06，Merge PR #73 fix/error-classes）。`pushed_at`（12-09）晚于 main HEAD，推断为 tag/分支更新所致；**v0.2.6 tag commit 与 main HEAD 的映射关系存在不一致，标记待核实**（不影响本轮结论）。
- 近期 commit 主题（一手）：错误类细分（needs_approval / browser / patch_failed）、工具退出码透传、Goose parser、shell 文件操作修正、`stats` 命令。→ 维护聚焦**解析器健壮性**，不是验证语义。

### 2.3 许可证与商用条件 [A]
- 根 `LICENSE` = Apache License 2.0 全文；`NOTICE`：Copyright 2026 Entelligence AI, Inc.。
- `THIRD_PARTY_NOTICES.md`：仅从 `SuperBased Observer`（Apache-2.0）移植工具分类行与一个设计思路、从 `agentacct`（MIT）借鉴三个产品概念（billed/estimated/unknown 成本标签、Reported-vs-Verified 结果、订阅用量估计），明确"port ideas and data tables, not code"，**无源码复制**。
- 判断：Apache-2.0 商用友好；二次分发须保留 LICENSE/NOTICE/NOTICE 中归属；第三方义务轻（无 GPL/LGPL 传染、无 AGPL/ELv2 风险）。

### 2.4 核心目录结构 [A]
```
agentplay/
  python/src/agentplay/        # 零依赖 Python 包（105 个 .py，含 tests）
    cli.py(745) server.py(755) store.py(210) account.py(220)
    autotune.py(329) builder.py pipeline.py discover.py fixes.py
    health.py facts.py search.py materialize.py pricing.py ...
    _core/ingestion/coding_agent/_sources/local/parsers/   # 11 个 Agent 解析器
  viewer/                      # React 19 + Vite 7 + Tailwind（106 个源文件）
    src/core/ src/data/ src/explorer/ src/insights/ ...
  schema/agentplay-v1.schema.json
  python/tests/                # 48 个测试文件（含大量 parser 夹具）
  docs/ install.md Makefile THIRD_PARTY_NOTICES.md
```

### 2.5 任务事件采集机制 [A]
- **磁盘 transcript 解析、零侵入**：`discover.py` 定义 11 类 Agent 的本地存储路径（Claude Code `~/.claude`、Codex `~/.codex`、Cursor、Copilot/Copilot-VSCode、OpenCode、Kiro、Gemini、Goose、Antigravity、Command Code）；支持 `AGENTPLAY_*_HOMES` 环境变量覆盖。
- 数据库型 Agent（Cursor 等）先解码到 `~/.agentplay/cache/<agent>/` 再解析；构建增量（按 transcript mtime + 版本 + path_mode 判定 fresh）。
- 统一事件模型：`builder.py` 生成 `agentplay/v1` 文档，`events[]` 每项有 `seq`/`t`（相对首事件的 ms）/`kind`（read|search|edit|exec|**verify**|mcp|skill|subagent|web|tool|llm|error|...）/`cat`/`targets`/`exitCode`/`errClass` 等；每 map 硬上限 `MAX_EVENTS=20_000`，超出截断并标记。
- **脱敏契约严格**：无 prompt/输出文本/工具入参/文件内容；shell 命令只留动词（`git log`、`pytest`）不留参数；subagent 只留类型与模型；路径在 git 仓库内相对化，仓库外折叠为粗桶；`path_mode=dirs_only` 去文件名、`hashed` 用 HMAC。

### 2.6 Agent 适配机制 [A]
- 适配器 = `parsers/` 下每 Agent 一个解析器（claude_code / codex / cursor_agent_transcript / cursor_store / copilot / copilot_vscode / gemini / goose / kiro / opencode / antigravity / command_code），统一产出 `SpanData`/`TraceData` 再走 `build_map_from_spans`。
- Claude Code 特殊：直接读 JSONL（主 transcript + `subagents/**/agent-*.jsonl`），因共享 span 解析不覆盖 subagent 工具调用。
- 新增 Agent 成本：需写解析器 + 夹具测试（仓库内每类 Agent 都有大量 `tests/core/fixtures/`），是**持续维护负担**，不是插件式热插拔。

### 2.7 数据存储方式 [A]
- 纯文件，无数据库：`~/.agentplay/`（可用 `AGENTPLAY_HOME` 覆盖）下 `index.json`（session_id → 摘要行）+ `maps/<key>.json`（每会话一个 v1 文档）+ `cache/<agent>/`（解码缓存）+ `account.json`（订阅状态）。
- 原子写 `_atomic_write`：临时文件 + `os.replace`；私有 store 文件 0600；`map_key` 加 SHA-256 前缀防路径穿越；读时用 `_KEY_RE` 校验 + `resolve()` 确认未越界（防 planted symlink）。

### 2.8 前端架构 [A]
- React 19.2 + TypeScript 6 + Vite 7 + Tailwind 3 + `@tanstack/react-query` + zod + cmdk + nuqs；pnpm 10；`engines.node >= 22`。
- 三种数据源可切换（`data/source.ts` 的 `SessionMapSource` 接口）：`httpSource`（本地 server `127.0.0.1:7317`）、`fileSource`（拖入文件，浏览器内解析）、`demoSource`（内置合成会话）。
- 视图：Explorer（时间线 `SessionTimeline`、径向地图 `SessionMapSvg`、侧栏 `SidePanels`）、Insights（Run Health、Autotune）、AccountGate 欢迎卡。

### 2.9 扩展接口 [A]
- 数据契约：`agentplay/v1` JSON schema + 前端 zod 解析器。
- `SessionMapSource` 是可替换数据源接口（含可选 `health`/`fixPreview`/`autotune`/`write` 方法）。
- **没有**通用插件系统、自定义页面注册、第三方视图挂载点。扩展 = 改前端源码或换数据源。

### 2.10 自定义页面与数据的可行性 [A/D]
- **数据自定义：可行，零改上游**。schema 与 zod 全部 `additionalProperties: true` / `.passthrough()`，只严格校验 `schema` discriminator（`schema.ts` 顶部注释明确此设计）。OpenProof 可加 `openproof_*` 扩展字段。
- **页面自定义：不可零改**。要新增"验证四态卡片/证据面板"必须改 React 组件。现有 `ReviewLoopBlock` 是 PR 评论块，不是验证卡片；`kind=verify` 事件只显示为通用时间线点。
- 结论：数据层可无痛接入，**呈现层要定制就得 fork + Node 工具链**。

### 2.11 安全性与权限管理 [A]
- Server 仅绑定 `127.0.0.1`；`_is_loopback` 失败关闭（不可解析视为远端）；对 POST 校验 loopback + `Host` + `Origin`（防 DNS rebinding），`AGENTPLAY_DEV_ORIGINS` 白名单；CSP 严格（`default-src 'self'`、动态哈希内联脚本、`connect-src 'self'`、`frame-ancestors 'none'`）；`nosniff` / `X-Frame-Options` 类头齐全；`MAX_BODY=4096`。
- 写回安全：仅 `CLAUDE.md`/`CLAUDE.local.md`/`.claude/settings.json`/`.claude/settings.local.json` 四个文件；需用户 `grant` 仓库；`_atomic_write(within=root)` 阻止 symlink 越界；全部 journal 可 `undo`。
- 隐私：API 无认证，安全性依赖"仅 loopback 绑定"；prompt 文本仅在 loopback peer 才合并进响应（`_with_task_titles` 注释明确）。导出 `export` 会含仓库名与文件路径，CLI 主动提示 `path_mode` 风险。

### 2.12 安装与部署复杂度 [A]
- 使用：`uvx agentplay@latest` 或 `pip install agentplay`，Python ≥ 3.11，**零运行时依赖**；viewer 作为预构建产物随 wheel 打包（hatch `artifacts = src/agentplay/viewer/**`），用户**无需 Node**。
- 源码开发/二次构建：`make setup` → Python venv + `corepack pnpm install`，需 Node 22 + pnpm，CI 在 Windows 跑 Python 测试。→ **使用极简，二开有前端工具链门槛**。

### 2.13 运行时依赖 [A]
- Python 运行：纯标准库，`dependencies = []`；`dev` 可选（pytest/ruff/jsonschema）。
- 前端运行：静态产物，无服务端框架；仅本地 HTTP server（标准库 `http.server`）。
- **唯一网络调用**：`account.py` 的邮箱订阅 POST 到 Google Apps Script（`DEFAULT_SIGNUP_URL`），发送 event/email/installId/version/time，不含会话数据；`DO_NOT_TRACK=1` 或 `AGENTPLAY_NO_NETWORK=1` 关闭。信任主机白名单 + 重定向校验 + `{"ok":true}` 确认，工程认真。→ 严格说"默认零网络"不成立，但"可完全关闭、且不外发会话数据"成立。

### 2.14 与 OpenProof 当前 Python CLI 的集成成本 [A/D]
- **版本错配**：OpenProof `requires-python >=3.9`，agentplay `>=3.11`。若进程内 import，需抬高 OpenProof 下限或分环境——`__init__.py` 只暴露 `__version__`，无稳定公共 API（`pipeline.build_all` 等为内部函数），库化集成**脆弱**。
- **最低成本路径（推荐）**：进程间、文件级集成。OpenProof 生成 `agentplay/v1` JSON（`cmd_import` 接受该文件；或 viewer `fileSource` 直接拖入），不改上游、不 import。**成本：写一个 v1 文档序列化器 + 字段映射**。
- **中成本**：fork viewer 增加验证视图组件（React/TS），需长期同步上游。
- **高成本**：把 agentplay 解析器/存储整体嵌入 OpenProof 作为底座——改写 Python 下限、承担 105 文件 + 前端维护、引入订阅/写回等不需要的功能。**不建议**。

### 2.15 六个必答问题（逐条回答 [A/D]）
| 问题 | 回答 | 依据 |
|---|---|---|
| 直接作为 OpenProof 工作台底座？ | **不建议**。语义是"回放"非"可信验证"；带写回/订阅/Autotune；Python≥3.11；二开需 Node。 | 2.1/2.5/2.11/2.12/2.14 |
| 作为独立可视化组件接入？ | **可以，推荐**。v1 JSON + fileSource/import，零改上游。 | 2.8/2.10/2.14 |
| 不破坏核心功能二次开发？ | 可以（Apache-2.0 允许 fork），但需保留 NOTICE、承担与上游同步成本。 | 2.3 |
| 接入 OpenProof 验证结果与证据记录？ | **结构上可以**（`additionalProperties` + `passthrough` + `kind:verify` + 扩展字段）；但四态/证据需自定义渲染才可见。 | 2.5/2.10 |
| 是否需要大规模修改上游？ | 最小接入**不需要**；要专用验证 UI 则**必须改前端**（非 Python）。 | 2.10/2.14 |
| 是否有更好替代？ | 无"更好"的通用替代：CCAM 更重（见第 3 节）；但从 OpenProof 角度，**最优是"不造工作台"，只做验证结果层**。 | 第 3/4 节 |

---

## 3. 竞品与替代方案（一手数据 [A/B]）

| 项目 | 许可 | 形态 / 依赖 | 一手数据（2026-12-13） | 对 OpenProof 的意义 |
|---|---|---|---|---|
| **agentplay** | Apache-2.0 | Python 零依赖 CLI + 预构建 React viewer | 379★/51 fork/27 issue，main HEAD 2026-11-06，Alpha | 最贴合"本地+零依赖+时间线"；可视化接入首选 |
| **Claude-Code-Agent-Monitor (CCAM)** | MIT | Node+Express+SQLite+React+WebSocket | 1257★/286 fork/53 issue，push 2026-12-11，TypeScript | 更活跃、星更多，但需运行时依赖（SQLite/Node）、以 CC/Codex 为主、实时看板；**不适配零依赖目标** |
| **Superset** | Elastic License 2.0（非 OSI） | 桌面工作台 | 见生态库 [B] | 许可不兼容自由集成，仅作竞品参考 |
| **Aegis / abtop / agent-board / Vibe Kanban** | 开源各异 | 审计 / TUI / 看板 | 见 `OPEN_SOURCE_ECOSYSTEM.md` 第 7 节 [B] | 定位正交（安全审计 / 只读监控 / 任务调度），非验证工作台替代 |
| **WorkBuddy 任务中心** | 闭源商业 | 状态化任务列表 + 三栏 | 官方产品形态 [B] | 形态参照，不可集成、不复制其壳 |

**判断 [D]**：agentplay 与 CCAM 代表两条路线——"零依赖回放"与"重型实时看板"。OpenProof 的核心约束（零依赖、离线、无账号）决定其只能走前者，且只走"结果叠加"而非"底座重建"。**替代方案评估结论：不存在需要替换 agentplay 的更优可视化组件；真正的选择是"复用 vs 自研"，而非"选哪家工作台"。**

---

## 4. 三种工作台路线比较

| 维度 | A 直接复用成熟工作台 | B 基于成熟项目二次开发 | C 自主构建轻量界面 |
|---|---|---|---|
| 开发成本 | **最低**：写 v1 文档序列化器 + 字段映射 | 中高：fork viewer、加验证组件、Node 工具链 | 高：选型/布局/交互/可访问性全自建 |
| 维护成本 | **最低**：零改上游，随版本升级 | 高：与上游同步、冲突解决、前端升级 | **最高**：全栈自维护 |
| 许可证风险 | 低（Apache-2.0 使用） | 低-中（fork 需保留 NOTICE、标注改动） | 低（自主代码，但仍依赖前端组件许可） |
| 技术复杂度 | 低（Python 生成 JSON） | 高（React/TS/Vite/pnpm） | 高（前端 + 数据层 + API） |
| 用户体验 | 中：通用时间线，无验证徽标 | **高**：可定制验证卡片/证据面板 | 可控但初期粗糙 |
| 可扩展性 | 低（受 v1 schema 呈现限制） | **高**（fork 完全可控） | 高 |
| 与现有架构兼容 | **高**：核心 CLI 零改动 | 中：需构建/分发前端产物 | 中高：可选层，但引入 Web 栈 |
| 对零运行时依赖影响 | **无**（Python 侧零依赖；viewer 是可选静态文件） | 无运行时依赖，但**构建期**需 Node | 运行时可零依赖，但开发/构建引入 Web 栈 |
| 长期产品控制权 | 低（依赖上游路线） | **中高**（fork 自主 + 可回馈） | **最高** |
| 撞车/差异化风险 | 低（OpenProof 只做验证层） | 中（仍在做"别人做过的工作台"） | **高**（与 agentplay/CCAM 正面撞车） |

**推荐（不预设自研、不预设 agentplay）**：
- **近期 = A**：零改上游、最快让用户看到价值；验证"用户是否需要统一视图"这一核心假设 [H]。
- **中期 = 条件性 B**：仅当用户证据表明"必须看到验证四态/证据面板"时启动 fork，且 fork 开源、回馈上游、保留归属。
- **C = 不推荐**：无用户证据、与成熟项目撞车、破坏轻量原则。
- 无论哪条路，**OpenProof 核心 CLI 与四态语义保持独立、零依赖**；工作台始终是可选呈现层。

---

## 5. 最终技术选型建议

1. **工作台底座 [D]**：近期不自建、不整体采用 agentplay 作底座；采用"**v1 文档输出 + agentplay viewer 展示**"的松耦合互操作（路线 A）。
2. **数据契约 [A/D]**：以 `agentplay/v1` 为输出格式之一，扩展字段用 `openproof_` 前缀；映射 OpenProof `CheckResult` 四态到 `kind:verify` 事件 + 扩展属性（`detectorSource`/`evidenceRef`/`status`/`scopeSummary`）。**实测补充**：这些扩展属性能通过 schema 且被 zod passthrough 保留，但 viewer 不渲染；若需可见必须同时写入 `verb`/`tool`/`err`（第 14 节）。
3. **验证内核 [A]**：坚持自研（四态诚实语义、失败保守、范围透明、独立复验）——这是与 Agent 无关、必须自主掌控的真值层。
4. **检测引擎 [B/D]**：直接用成熟工具（gitleaks/semgrep OSS/Trivy/osv-scanner），可选、缺失时 SKIPPED/ERROR，不伪造 PASS。
5. **前端 [D]**：只有证据充分时才 fork（路线 B），且 fork 与核心仓库分离、Node 工具链隔离在 D 盘构建环境。
6. **明确不做**：整体嵌入 agentplay、自研工作台底座（C）、自研 hook 适配层、提示词增强、上下文压缩、MCP 网关、自研 SAST/密钥/CVE 库。

---

## 6. 核心引擎 MVP

- **目标**：把现有 `scan` 收敛为"变更后独立验证"的可信内核（**已基本实现 [A]**）。
- **范围**：5 检查（git/secrets/static/deps/tests）+ 四态语义 + `scope_summary` + 失败保守 + 报告脱敏 + 退出码门禁。
- **本轮新增的唯一能力**：变更级测试完整性核查（对照 base 分支检测删/跳过/弱化测试，借鉴 Skylos 思路、独立实现、标注启发）——这是 P0 做深项。
- **成功标准**：本地夹具上正确报 FAIL、正常变更不误报、四态与退出码不回归。
- **不做**：任何对外发布、Baseline 放宽、伪造 PASS。

## 7. Agent 接入 MVP

- **定位**：互操作，不是控制 Agent、不自研 hook 探针。
- **最小形态**：① `agent_hint` 由用户声明，不自动探测内部状态；② OpenProof 输出 agentplay/v1 文档（含可观察事件 + 验证事件），供 viewer 消费；③（可选、远期）按 MCP 2026-07-28 规范做 stdio 输出适配。
- **明确边界**：不声称读取 Agent 内部思考；hook 可观察工具调用/文件编辑/完成，内部思考基本不可观察 [B]。
- **依赖**：核心引擎 MVP（先有可信结果，才有可呈现的接入数据）。

## 8. 可视化体验 MVP

- **目标**：让用户"在统一界面看到一次任务的验证结果"，用最少工作量。
- **形态（按成本升序）**：
  1. 增强 Markdown/JSON 报告的"任务级验证摘要"（四态汇总、范围、未验证清单）——零依赖、零新栈；
  2. 生成 agentplay/v1 文档，拖入其 viewer 或本地 server 查看时间线 + 验证事件——零改上游；
  3. （条件性）fork viewer 增加验证徽标卡片——仅在用户证据充分时。
- **真实性纪律**：不显示效率%/Token 节省/完成率/风险下降%；SKIPPED/ERROR 不绿勾；每个数据点可追溯到真实字段。
- **依赖**：核心引擎 MVP；**不依赖** Agent 接入 MVP（scan 自身数据即可呈现）。

## 9. 完整产品 MVP

- **定义**：一次完整 AI 编程任务的闭环——
  用户让 Agent 改代码 →（可选）记录用户声明的 Agent 与任务描述 → OpenProof `scan --base` 做变更级验证 → 生成统一验证结果 + 证据 + agentplay/v1 文档 → 用户在统一界面看到"做了什么（时间线）+ 验过没有（四态）+ 能不能交付（报告）" → 修复后独立复验。
- **最小工作量实现**：核心引擎 MVP + 可视化 MVP（形态 1+2）即可闭环；Agent 接入以"用户声明 + v1 输出"为最低形态，不必先做 hook。
- **成功标准 [H→待验证]**：陌生用户能在不看文档的情况下回答"这次改动能不能合并、为什么"；全流程数据留在本机、无账号、无网络。
- **诚实边界**：本地技术闭环 ≠ 市场需求验证；是否有用户持续使用仍为 [H]。

## 10. 模块开发顺序（严格依赖，逐个独立验收）

上游来源已研究见 `OPEN_SOURCE_ECOSYSTEM.md` / `MODULE_REUSE_DECISIONS.md`；每模块执行"先研究同领域开源 → 三选一（直接集成 / 学习改造 / 自主研发）→ 独立验收 → 才进下一个"。

| 序 | 模块 | 前置 | 复用决策（沿用 M 编号） | 验收要点 |
|---|---|---|---|---|
| 1 | **统一任务数据模型**（最小） | 无 | 自主（纯数据类，借鉴 agentplay v1 字段 [A]） | 四态/范围/证据字段可序列化、向后兼容 schema 1.0 |
| 2 | **变更级可信验证**（含测试完整性） | 1 | 自主研发 M7 + 借鉴 Skylos M4 | 夹具报 FAIL、无误报、四态/退出码不回归 |
| 3 | 任务证据记录 | 2 | 学习改造 M9（承认非首创） | 防篡改哈希链独立测试；ERROR 不吞 |
| 4 | 修复后独立复验 | 2,3 | 自主研发 M8（复用 scan） | 无证据不判"已修复"、前后四态对比 |
| 5 | 任务事件采集 | 1 | 直接集成/借鉴 M11（agentplay v1，不重写解析器） | v1 文档可由 viewer 正常打开 |
| 6 | Agent 接入与适配 | 5 | 学习改造 M10（不自研 hook） | 用户声明 + 可观察事件、内部状态标不可获取 |
| 7 | 可视化工作台 | 5,6 | 路线 A→条件性 B（M12 不自研底座） | 数据可追溯、无虚构指标、SKIPPED/ERROR 不绿 |
| 8 | 任务报告与效果展示 | 2–7 | 自主（现有报告生成器增强） | 陌生用户可理解、指标有来源 |

**推荐第一个进入实际开发的模块**：**序 2「变更级可信验证（含测试完整性核查）」**（序 1 数据模型作为其前置的最小铺垫，可与之同批完成）。理由：需求证据最硬 [B/C]、已有 scan 基础 [A]、零新增依赖、符合"独立验证内核"唯一定位。其余模块均为后续、需各自授权与独立验收。

## 11. 模块复用建议（三选一速查）

- **直接集成（可选外部工具）**：gitleaks（密钥）、semgrep OSS（静态）、Trivy/osv-scanner（依赖）——缺失时 SKIPPED/ERROR，标注 detector 来源，不冒充自研 [B]。
- **直接集成（数据/呈现）**：agentplay v1 schema + viewer（数据层零改上游）[A]。
- **学习改造（标注启发、不复制代码）**：Skylos `done`（测试清单对比）、ProofVow（fail-closed 证据）、agentplay 事件/脱敏设计、unrig hook 思路 [A/B]。
- **自主研发（内核）**：变更级验证、四态诚实语义、失败保守、范围透明、复验闭环、任务级证据链 [A]。
- **暂缓 / 拒绝**：自研工作台底座、提示词增强、上下文压缩、MCP 网关、自研 SAST/密钥/CVE 库（理由见 `MODULE_REUSE_DECISIONS.md`）。

## 12. 风险和未验证假设

| 项 | 类型 | 说明 / 依据 |
|---|---|---|
| 用户是否真需要独立验证层 | **[H] 核心假设** | 需求"质"有证据 [B/C]，付费/持续使用无证据 [H] |
| 零依赖/离线属性的决策权重 | [H] | 细分用户可能关键，无量化数据 [D] |
| Skylos 是否已满足目标用户 | [H] | 若已满足则差异消失；需对比验证 [B] |
| 工作台价值 | [H] | 无真实用户证据；agentplay/CCAM 已成熟 [B] |
| agentplay v1 文档能否无痛承载验证语义 | **[A 已实测，结论为否]** | schema 校验通过，但四态扩展字段前端不渲染；需数据级表现适配，证据仍不可见。详见第 14 节 |
| agentplay Alpha 稳定性 | [A/D] | 结构未承诺稳定；最小接入（v1 JSON）可隔离上游变更风险 |
| agentplay 默认邮箱订阅 | [A] | 用 `AGENTPLAY_NO_NETWORK=1` 关闭；OpenProof 若集成须默认关闭并文档化 |
| agentplay tag/commit 映射不一致 | [A/待核实] | v0.2.6=`ff5f83e`，main HEAD=`2f34d9b`；不影响本轮结论 |
| 进程内库化集成脆弱 | [A] | 无稳定公共 API + Python 版本错配（3.9 vs 3.11）；故选择文件级集成 |
| 二次开发前端工具链 | [A] | Node 22 + pnpm；必须隔离在 D 盘构建环境（用户红线） |
| 竞品能力描述 | [B] 局限 | 星标/commit 为 API 一手；parser 质量未逐项复现 [A 限于本机源码阅读] |

## 13. 最终研发建议

1. **战略表述校准**：保留"集百家之长、统一、简洁、直观、可信"目标；把"统一工作台"明确为**可选呈现层**，核心是**独立可信验证内核**。CLI 是基础入口，不是最终形态的等同物——最终形态由用户证据决定，本轮不锁死。
2. **本轮交付**：仅此文档；源码研究报告留在 D 盘只读副本，不写入 OpenProof 代码、不打包、不发布。
3. **下一步（需用户逐项授权，本轮不做）**：
   - A1：**已完成**（2026-12-13 真实运行 + 截图，见第 14 节）；
   - A2：**已完成**（`docs/research/CHANGE-LEVEL-VERIFICATION-REUSE-RESEARCH.md` 与 `docs/architecture/CHANGE-LEVEL-VERIFICATION-DESIGN.md`，仍为设计，未编码）；
   - A3：真实用户可理解性验证（strangers 测试），以决定是否触发路线 B。**此项仍未做**。
4. **长期纪律**：每个模块先研究开源 → 三选一 → 独立验收 → 再进下一个；零运行时依赖、失败保守、状态诚实、不虚构指标、本地优先、数据不外发，作为不可让步的红线。
5. **等待战略评审**：本轮不做任何开发、对外动作或发布，结论供评审裁决。

---

## 14. agentplay Viewer 最小集成实测（2026-12-13，[A] 真实运行）

> 本节为后续补充，**不推翻前 13 节**，只把其中标为 [D] 的渲染推断升级为实测 [A]，并修正与事实不符的表述。

### 14.1 实验设置与可复现步骤

- 实验目录（D 盘独立）：`D:\workbuddy工作文档\_agentplay-research\experiment\`
- agentplay 源码副本：`...\_agentplay-research\agentplay\`（未修改上游一个字节）
- 前端副本：`...\experiment\viewer-build\viewer\`（从克隆复制后 `corepack pnpm install --frozen-lockfile`，pnpm 10.33.0 / Node 22.23.4；所有缓存与 store 在 D 盘）
- 启动：`corepack pnpm dev --host 127.0.0.1 --port 5173 --strictPort`
- 浏览器：Playwright 1.65.2 + Chrome for Testing 159（`D:\workbuddy工作文档\_browsers\chromium-1255\chrome-win64\chrome.exe`），headless，1600×1100
- Schema 校验：jsonschema 4.26.0（`Draft202012Validator`），针对官方 `schema/agentplay-v1.schema.json`
- 导入方式：页面 `input[type=file]` → `fileSource.addFiles()`（浏览器内解析，无网络上传）

复现命令顺序：
1. `cd <experiment>/data && python conversion.py`
2. `python validate_schema.py`
3. 启动 viewer dev server（见上）
4. `cd <experiment> && node run_viewer_test.cjs && node run_viewer_detail.cjs && node run_viewer_chips.cjs`

实验数据为**全合成**：`demo/acme-shop`、`src/cart/empty_state.py` 等，无真实路径、账号、密钥或项目数据。未调用 `fix`/`autotune`，未启用账号/订阅/网络功能（viewer 在 file 模式下 `useAccount` 不请求）。

### 14.2 生成的测试数据

| 文件 | 说明 |
|---|---|
| `<experiment>/data/openproof-native-task.json` | OpenProof 原生任务 + 报告夹具（5 个 check：PASS/PASS/FAIL/SKIPPED/ERROR） |
| `<experiment>/data/openproof-task-faithful.json` | 语义保真映射：四态只写扩展字段，不借 agentplay 字段伪装 |
| `<experiment>/data/openproof-task-presentation.json` | 表现适配映射：在保真基础上把状态写进 `verb`/`tool`/`err` |
| `<experiment>/data/conversion.py` | 数据转换代码（约 230 行，纯标准库） |
| `<experiment>/data/validate_schema.py` | Schema 校验与字段消费分析 |

事件序列：user → edit（代码变更）→ verify STARTED → PASS(Secret Detection) → FAIL(Test Integrity) → SKIPPED(Dependency Audit) → ERROR(Static Analysis)。每态带 `status` / `openproof_status` / `evidenceRef` / `detectorSource` / `scopeSummary` / `openproof_evidence` 六类扩展字段。

### 14.3 A. Schema 兼容性

**实测结果：PASS（0 error）**，两个文档均通过官方 schema。

首次运行曾 **FAIL**：`events/1/targets/0: 'touch' is a required property`。这是实测发现而非源码推断——`$defs/target.required = ['touch']`；修正为 `{"file":0,"op":"modify","touch":"edit"}` 后通过。

- **必须存在**：顶层 `schema` / `session` / `totals` / `events`；`session.id` + `session.startedAt`；每个 event 的 `t` + `kind`；`targets[]` 的 `touch`。
- **可扩展**：顶层 `additionalProperties: true`、`session` 同、`$defs/event.additionalProperties: true`；前端 zod 全部 `.passthrough()`。
- **前端忽略**：`status`、`openproof_status`、`openproof_check_key`、`evidenceRef`、`detectorSource`、`scopeSummary`、`openproof_evidence`、`openproof_summary`、`openproof_task_id`。这些字段**被保留在内存对象中但没有任何渲染代码读取**（`describeEvent()` 对 verify 走 default 分支，只认 `tool`/`verb`/`targets`/`vcs`）。
- 必填字段之外的 `session.agentTool` 等有 zod default，但 official schema 不要求。

### 14.4 B. Viewer 实际渲染

| 检查项 | 保真映射 | 表现适配映射 |
|---|---|---|
| `fileSource` 导入 | 成功，页面显示 `Opened files · 1 map`，无 schemaReject | 同左 |
| 任务与会话显示 | 显示 `openproof session in demo/acme-shop`、`openproof`、`Incomplete` | 同左 |
| 事件与时间线 | 8 个事件按 seq/时间顺序呈现；`8/8 · 13:20` | 同左 |
| 代码变更事件 | 左图出现 `empty_state.py` 路径节点 | 同左 |
| 四种状态 | **完全不可见**：列表只显示 tools 名（`OpenProof/secrets` 等），无 PASS/FAIL/SKIPPED/ERROR 字样 | 点击 Tools 类别后四态文案全部可见：`PASS · Secret Detection · 0/16 findings`、`SKIPPED · Dependency Audit · tool unavailable`、`Failed verify · FAIL ...`、`Failed verify · ERROR ...` |
| FAIL / ERROR 样式 | 不可区分 | 均显示为红色 `Failed verify ·`；左侧错误栏显示 `Hook error · exit 1` 与 `openproof-verify hook error · exit 2` |
| PASS / SKIPPED 样式 | 不可区分 | 与其他普通事件同为绿色圆点，无状态徽标 |
| 验证证据 | **不可见**（`openproof_evidence` 与 evidenceRef 在任何视图都不出现） | **不可见**（事件详情面板只显示 kind/tool/verb，不显示扩展字段） |
| 事件详情 | 点击后显示 `Event #3 / Verify / OpenProof/secrets` 一类文本 | 显示 `Event #3 / Verify / PASS · Secret Detection · 0/16 findings` |

**截图（真实运行产物，非示意图）**：
- `<experiment>/shots/viewer-faithful.png`、`viewer-faithful-list.png`、`viewer-faithful-tools.png`
- `<experiment>/shots/viewer-presentation.png`、`viewer-presentation-list.png`、`viewer-presentation-tools.png`、`viewer-presentation-eventdetail.png`
- 文本转储：`<experiment>/logs/render-*.txt`；运行报告：`<experiment>/logs/viewer-run-report.json`、`viewer-detail-report.json`

**重要渲染细节**：默认 Events 列表只显示 Prompt 与 Errors 两类；verify 事件需要用户点击 "Tools 6" 类别 chip 才出现在列表中。普通用户不会自然发现这一步。

### 14.5 C. 数据适配成本

- **是否必须伪造 Agent 会话信息**：是。必须提供 `session.id`、`agentTool`、`startedAt`，以及一个 `main` agent 记录、`tasks[0]`、`totals`。这些字段语义上是 Agent 会话，OpenProof 需要伪装成"一次 openproof 工具会话"。本实验用 `agentTool: "openproof"` 明确标识，不冒充具体 Agent。
- **转换逻辑规模**：约 230 行 Python（纯标准库），核心是四态 → verify 事件 + 扩展字段 + 可选表现字段；无状态机或复杂映射。
- **是否需改上游**：**基本视图不需要**；本实验零改上游完成导入、渲染、截图。
- **最小修改范围（若要做专用验证卡片）**：需改 viewer 前端 `sessionMapModel.ts:describeEvent()` 增加 verify 状态分支、`eventColors.ts` 增加四态颜色、新增证据面板读取 `openproof_evidence`；并需 Node 22 + pnpm 工具链（D 盘隔离构建）。属于路线 B，不是本轮动作。

### 14.6 D. 产品体验判断

- 普通用户**看不懂**保真映射的验证结果——四态完全不可见，只能看到工具名。
- 表现适配后用户能"读文字"分辨四态，但：没有状态徽标、没有证据详情、没有通过/失败汇总、PASS 与 SKIPPED 视觉相同、FAIL 与 ERROR 都只是红色 Failed verify。
- 现有 Viewer 的强项是**会话回放与因果图**，不是**验证结果看板**；把验证结果塞进时间线是"能看"而非"好看懂"。
- **结论**：现有 Viewer **不足以直接支撑第一个可视化 MVP**。可以作为"附带时间线视图"，但不能作为用户理解验证结果的唯一界面；第一个可视化 MVP 需要 OpenProof 自己的最小验证视图（可由 CLI 生成静态 HTML/Markdown，或后续 fork 前端）。

### 14.7 最终结论

**B. 需要少量适配才能复用**（不是 A，也不是立刻 C）。

技术依据：
1. 数据层零改上游即可导入并通过官方 schema [A]；
2. 语义保真字段前端不渲染，必须做数据级表现适配（`verb`/`tool`/`err`）才能让四态可见 [A]；
3. 证据字段无论如何都无法在现有 Viewer 中呈现 [A]；
4. fork（路线 C）的成本只有在真实用户证明"需要专用验证卡片"后才值得，且需 Node 工具链与长期维护；当前无此证据 [D/H]。

**修正前 13 节的两处推断**：
- 第 1 节与第 5 节："verify 只会显示为普通事件点" → 实际有 `Verify` 标签与独立配色，但四态无原生区分。
- 第 12 节："v1 文档能否无痛承载验证语义 [D→待实测]" → 已实测：**schema 能承载，用户看不见**；这不是"无痛"。

**实验发现的限制**：
1. `targets[].touch` 是隐性必填，文档未突出，转换必须显式写；
2. Events 列表默认只显示 Prompt/Errors，verify 需手动点类别；
3. 四态没有任何原生渲染，证据完全没有渲染入口；
4. 时间粒度为毫秒偏移，若多个 verify 事件在同一秒内，UI 上都显示 `13:20`，只能靠 seq 排序区分；
5. 未验证：不同浏览器/暗色主题下的对比度、大文档（>1000 事件）性能、`.gz` 导入路径。

---

## 附：一手来源表（访问日期 2026-12-13）

| 编号 | 来源 | 类型 / 等级 | 支撑章节 |
|---|---|---|---|
| S1 | `github.com/Entelligence-AI/agentplay` 仓库 API（stars/forks/issues/tags/pushed_at/license） | GitHub REST API 一手 [A] | 2.1/2.2/2.3 |
| S2 | 本地浅克隆 `D:\workbuddy工作文档\_agentplay-research\agentplay` 源码直读：cli.py/server.py/store.py/account.py/builder.py/discover.py/fixes.py/pyproject.toml/schema/viewer/src/** | 源码直读 [A] | 2.4–2.14 |
| S3 | `agentplay/schema/agentplay-v1.schema.json` + `viewer/src/core/schema.ts` | 源码直读 [A] | 2.5/2.10 |
| S4 | `agentplay/account.py` + `docs/signup-endpoint.md` + README Privacy 段 | 源码/文档一手 [A/B] | 2.11/2.13/12 |
| S5 | `agentplay/viewer/package.json` + `viewer/src/data/source.ts/fileSource.ts` | 源码直读 [A] | 2.8/2.10/2.12 |
| S6 | `github.com/hoangsonww/Claude-Code-Agent-Monitor` 仓库 API | GitHub REST API 一手 [A] | 3 |
| S7 | 本项目历史研究报告（阶段二/三/四、战略升级五文档） | 内部一手 [A/B/D] | 1/3/4/11/12 |
| S8 | Anthropic 官方 Agent hooks 文档、arXiv:2602.11988、MCP 2026-07-28 规范 | 官方/论文一手 [B]（承接前序，本轮不重做） | 7/11 |
| S9 | 本轮 Viewer 实测：`D:\workbuddy工作文档\_agentplay-research\experiment\` 下的 conversion.py / validate_schema.py / run_*.cjs / data/*.json / logs/*.txt / shots/*.png | 本机真实运行 [A] | 14 |

**局限声明**：agentplay 解析器的实际准确率未逐 Agent 复现（本轮只做源码阅读，未跑其测试套件）；`kind:verify` 的真实前端渲染效果**已在第 14 节实测确认**（原 [D] 推断已升级为 [A]，并修正为"四态无原生区分"）；所有产品形态结论仍属 [D/H]，等待战略评审与真实用户验证。本轮及实测均未修改 OpenProof 任何代码、Baseline、扫描规则或许可证，dist 哈希未变。
