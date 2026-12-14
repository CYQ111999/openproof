# OpenProof 全球开源生态研究库

- 文档类型：长期维护的技术资源池（本研究方向的第一份基线）
- 建立日期：2026-12-13
- 对应战略：用户 2026-12-13「集百家之长，构建统一的 AI 编程增强与可信验证平台」指令·任务二
- 维护约定：每个新模块立项前先更新本库；引入或借鉴必须回填 `MODULE_REUSE_DECISIONS.md`
- 证据等级：**[A]** 本机实测/直接验证；**[B]** 官方文档或可靠一手来源；**[C]** 多用户反馈支撑的观察；**[D]** 合理推断；**[H]** 尚未验证的假设
- 来源日期：除特别标注外，均为 2026-12-13 访问；[B] 项多为项目官网/GitHub README/官方文档，具体链接见文末来源表
- 重要说明：`_research/` 历史克隆副本已被清空，本库不假设任何本地副本存在，结论来自官方文档与公开一手资料；star/活跃度数据为第三方聚合站口径，仅作量级参考，非精确事实

---

## 0. 本库的两条硬规则

1. **先研究后立项**：禁止在未调研的情况下从零写功能。每个候选模块必须先在本库找到 2–3 个代表性项目并做三选一判断（直接集成 / 学习后改造 / 自主研发 / 暂不采用）。
2. **不把别人的成果写成原创**：任何借鉴都记录上游版本/Commit、许可证、归属义务。`ELv2 / Elastic License 2.0 / AGPL` 等非 OSI 许可明确标记，**不得**当作可自由集成的开源依赖。

本报告刻意标注与用户战略假设冲突的证据。这不是消极：战略方向已由用户确定，本库职责是让每个决策建立在真实生态上，而不是让文档配合预设结论。

---

## 1. 方向一：AI 代码质量与可信验证

### 1.1 直接竞品（最需要正视的一组）

| 项目 | 许可 | 语言/形态 | 已解决什么 | OpenProof 现状 | 证据 |
|---|---|---|---|---|---|
| **Skylos** (`duriantaco/skylos`) | Apache-2.0 | Python CLI | AI 代码删除/测试跳过/断言弱化/硬编码检测；`done` 命令对照 base 分支核查测试清单；写 receipt 证据；退出码 0/1/2；43 项目公开基准；~964★、当日 commit | OpenProof 仅有通用 scan，无任务级“偷工减料”检测 | [A：GitHub API 实测 stars/commit] [B：README] |
| **SonarQube / Sonar 系列** | 商业 + 社区版 | 平台 + CLI + MCP | 官方叙事已直接指向“零信任验证每一次 AI 变更”，提供 MCP/CLI/agent 插件、AI 代码质量与自动修复 | OpenProof 无对应能力，且定位“本地无账号”与其平台形态相反 | [B：官方文档] |
| **ProofVow** | 见仓库 | 本地 CLI | 针对 agent 交付的可信承诺/证据账本 | 无 | [B：README；核实数据不完整，标 [H]] |
| **unrig** | Apache-2.0 | 零依赖 hook | 防作弊 hook（阻断删测试等），事前拦截 | 无 hook 能力 | [B：README] |
| **roam-code** | 见仓库 | 证据包 | 任务级证据包 | 无 | [B：README；细节未一手核实 [H]] |

**判断 [D]**：这是 OpenProof 目标定位上**已经被占位**的赛道。Skylos 与 OpenProof 的重合不是“部分相似”，而是“同一问题的更完整解”。战略上承认这一点，不等于放弃战略，而是决定了 MVP 不能把“聚合+评级+证据链”当卖点（见 `MODULE_REUSE_DECISIONS.md`、`OPENPROOF_MVP_ROADMAP.md`）。

### 1.2 成熟底层引擎（应优先复用，不重造）

| 项目 | 许可 | 角色 | 可复用点 | 证据 |
|---|---|---|---|---|
| **gitleaks** | MIT | 密钥扫描 | 目录/git/stdin 三模式、`.gitleaksignore`、`--max-target-megabytes`；已进入 feature-complete 维护期（只发安全补丁） | [B：官方 README] |
| **semgrep** OSS | LGPL-2.1（OSS 引擎） | 静态分析 | `.semgrepignore`、多语言规则；OSS 仅单文件污点分析，跨文件能力在商业平台 | [B：官方文档] |
| **Trivy** | Apache-2.0 | 依赖/容器/密钥扫描 | ~40k★、极活跃、单二进制、本地离线数据库 | [B：官方仓库] |
| **CodeQL** | 许可受限（公共仓/Code Security 场景） | 语义分析 | 能力最强之一，但**许可硬限制**，不适合作为零配置本地 CLI 的默认依赖 | [B：官方许可文档] |
| **osv-scanner** | Apache-2.0 | 依赖漏洞 | 支持 lockfile；阶段一已实测 `pyproject.toml` 参数不被支持（诚实报 ERROR） | [A：阶段一实测] |

---

## 2. 方向二：测试完整性与防篡改（需求最硬、竞争也已最强）

**核心一手证据 [B/C]**：
- Anthropic 官方将“agent 在无充分测试下过早标记完成”列为主要失败模式；
- GitHub Issue `#40117` 记录 agent 连续 6 次用 `--no-verify` 绕过钩子、放行 63 个失败测试；
- ImpossibleBench：GPT-5 在可篡改测试环境下 54% 出现作弊行为，给“转人工”出口后下降约 9%；
- METR：agent monkey-patch 测试后 RCT 慢 19%，却自报“快 20%”——说明“agent 声称验证通过”不可作为证据。

**结论 [D]**：这类问题本质是**激励/结构问题**，不是“再扫一遍密钥”。它要求“对照基线的测试清单 + 不可篡改证据”，而不是通用静态分析。

| 项目/成果 | 许可 | 解决点 | 对 OpenProof 的含义 | 证据 |
|---|---|---|---|---|
| Skylos `done` | Apache-2.0 | 对照 base 分支核查“测试是否被删/跳过/弱化/硬编码” | 已实现；自研同类功能需明确差异化，否则属重复 | [A/B] |
| unrig | Apache-2.0 | 事前 hook 阻断 + verify | 事前防线，与 Skylos 事后核查形成两层 | [B] |
| ProofVow | 见仓库 | fail-closed 证据账本 | 退出码语义参考（ ERROR 不吞） | [B] |
| ImpossibleBench / METR | 学术 | 问题真实性的实证 | 是“为什么需要独立验证层”的最强论据来源 | [B/C] |

---

## 3. 方向三：AI Agent 接入与协作

**关键一手事实（阶段四已确立，本轮不重复实验）[B]**：Claude Code / Codex / Cursor / GitHub Copilot 的 hooks **都能观察工具调用、文件编辑、任务完成**；**内部思考过程基本不可观察**（Cursor `afterAgentThought` 仅 thinking block 且 CLI 不触发，Claude 会话日志多为加密签名）。因此任何工作台只能展示“可观察事件”，不得声称读取 agent 内部状态。

**MCP 本轮一手补充 [B]**：
- 当前稳定规范为 **2026-07-28**（非此前资料常说的 2025 版），核心改为**无状态**：移除 `initialize` 握手与协议级会话，新增必须实现的 `server/discover`，请求在 `_meta` 携带版本/能力/身份。
- 两种传输：**stdio**（本地子进程，凭据走环境变量，日志必须写 stderr）与 **Streamable HTTP**（远程，OAuth 2.1 + PKCE S256 + RFC 8707 resource 绑定，禁止 token passthrough）。
- 对 OpenProof 的含义：若未来做“可选 MCP 输出”，本地场景用 stdio 即可、零费用；但需按 2026-07-28 版本设计，且这是**输出适配**，不是“接入 agent 内部”。

| 项目/机制 | 许可/性质 | 可复用点 | 判断 | 证据 |
|---|---|---|---|---|
| MCP 官方规范 | 开放规范，Tier1 SDK Python/TS/Go/C# | stdio 输出、工具目录缓存 | 借鉴/远期可选，非 MVP | [B] |
| 各家 hooks | 各 agent 官方 | 事件源（工具调用/停止/子 agent） | 直接复用其事件，不自造探针 | [B] |
| unrig | Apache-2.0 | 多 agent hook 生成 | 借鉴，不自研 hook 适配层 | [B] |
| agentplay（见方向七） | Apache-2.0 | 磁盘 transcript 解析（零侵入） | 最强可复用参考 | [A/B] |

---

## 4. 方向四：Prompt 增强（**证据为负，建议 REJECT 自研**）

**决定性一手证据 [B]**：arXiv:2602.11988（ETH）用扎实方法证明：向 agent 提供 context file **一般不提升任务成功率**，且平均增加约 **20% 推理成本**。

**判断 [D]**：这一方向不是“还没人做”，而是“做了被证明收益存疑”。用户战略把“一键增强提示词”列为重点研究方向，本库如实记录冲突：**可以研究，但不应投入自研**。若要保留产品形态，应定位为“任务验收标准生成”（属于验证层，有 OpenProof 基础），而非“提升 agent 成功率”（已被证伪）。阶段四已将此列为 REJECT，本轮维持。

| 项目 | 性质 | 备注 |
|---|---|---|
| 各类 prompt enhancer / context file 方案 | 研究论文 + 零散工具 | 正面证据不足，成本证据明确 [B] |
| 验收标准生成 | OpenProof 可自研 | 属于交付标准，不是成功率增强；与验证引擎同源 [D] |

---

## 5. 方向五：上下文管理（**已成熟且定位正交，建议不自研**）

| 项目 | 许可 | 能力 | 为什么不自研 | 证据 |
|---|---|---|---|---|
| context-mode | **ELv2（source-available，非 OSI）** | 上下文整理/压缩 | 许可不兼容“自由集成”；且已解决该问题 | [B] |
| claude-mem | Apache-2.0 | 跨会话记忆 | 成熟；但需 observer 模型，产生费用，违背零费用优先 | [B] |
| agentplay 上下文视图 | Apache-2.0 | 显示“上下文在哪满掉” | 观察层已覆盖 | [B] |

**判断 [D]**：自研 competitor 无价值；若工作台需要该能力，走“直接集成成熟工具 + 明确标注第三方”路线，且需评估 ELv2/费用红线的冲突。阶段四维持 REJECT。

---

## 6. 方向六：代码安全与依赖分析（**直接用成熟工具**）

OpenProof 当前 `secrets/static/deps/tests` 已是自研编排层，检测器可直接复用上表引擎（gitleaks / semgrep OSS / Trivy / osv-scanner）。本方向无自研空间，重点是**统一状态语义**（PASS/FAIL/SKIPPED/ERROR 不混淆）与**证据记录**——这才是 OpenProof 该做的编排价值。[D]

---

## 7. 方向七：开发者可视化工作台 / 任务中心（**战略核心，也是竞争最密集处**）

这是用户战略升级的“重点产品体验”，但生态调查给出最直接的冲突证据：

| 项目 | 许可 | 已实现 | 与 OpenProof 设想的关系 | 证据 |
|---|---|---|---|---|
| **agentplay** (`Entelligence-AI/agentplay`) | **Apache-2.0** | Python 3.11+、**零运行时依赖**、`uvx` 一条命令、无账号/无 API Key/无网络；跨 10+ agent 解析本地 transcript；**径向会话地图 + 1x/4x/16x 可播放时间线**（墙钟/步骤轴切换）；按 prompt 切分任务；127.0.0.1 绑定 + 脱敏；~379★ | **几乎精确覆盖**“一键接入 + 可观察活动时间线 + 本地优先 + 零依赖”。任何“自建工作台”都必须先回答：为什么不直接用它 | [A：GitHub API/README 实测] [B] |
| **Claude-Code-Agent-Monitor** | MIT | hooks + 本地 SQLite + WebSocket + React；Sessions/Activity Feed/Kanban 同屏；~1.2k★ | 覆盖“多会话看板 + 事件流”，但以 CC/Codex 为主 | [B] |
| **Superset** | **Elastic License 2.0（非 OSI）** | 桌面 agent 工作区，100+ 并行 CLI agent | 许可不兼容自由集成；作为竞品参考而非依赖 | [B] |
| **Aegis** | 开源 | 进程/敏感文件/TCP 审计级可见性，Windows 优先 | 偏安全审计，非任务时间线 | [B] |
| **abtop** | 开源 | 终端 TUI 快照：token/上下文/限流/端口 | 只读监控，无 Web 工作台 | [B] |
| **agent-board / Vibe Kanban / Nimbalyst / taskcue** | MIT/其他 | “谁在等我”看板 / worktree=卡片 / 多会话画布 | 任务调度与看板已成熟 | [B] |
| **WorkBuddy 任务管理** | 闭源商业产品 | 状态化任务列表（进行中/规划中/已完成/失败/待处理）、任务进程浮层、三栏（任务/对话/产物） | 是“产品形态参照”，但闭源、不能观察外部 agent；OpenProof 不应复制其壳 | [B：官方文档] |

**关键判断 [D]**：
1. “时间线 + 地图 + 本地 + 零依赖”已被 agentplay 以**几乎相同的架构约束**实现；
2. “看板 + 事件流 + 多 agent”已被 CCAM 等实现；
3. “任务状态化工作台”是 WorkBuddy/Superset 等的既有体验；
4. 因此 OpenProof **不应把“做一个工作台”当创新**。可走的路只有两条：要么**直接集成 agentplay 作观察层**（它甚至同样是零依赖 Python CLI），把 OpenProof 的差异化限制在“验证结果”；要么做**任务级验证结果覆盖层**（在别人已有的时间线上叠加 PASS/FAIL/SKIPPED/ERROR 与证据），而不是重造时间线本身。

---

## 8. 跨方向综合结论

1. **优先复用的三件事** [D]：检测引擎（gitleaks/semgrep OSS/Trivy/osv-scanner）、事件源（各 agent hooks / 磁盘 transcript）、工作台底座（agentplay 或 CCAM 思路）。
2. **明确不自研的三件事** [D]：提示词增强（负证据）、上下文压缩（已成熟/许可或费用冲突）、MCP/平台网关（阶段三/四已判暂缓，且Sonar已占位）。
3. **唯一值得自研的内核** [D]：与 AI Agent 无关的、独立的“任务级可信验证结果 + 保守状态语义 + 不可篡改证据”——即便如此，也需承认 Skylos/ProofVow 已在此，属“做深”而非“首创”。
4. **与用户战略的冲突清单（必须带进评审）**：
   - “一键增强提示词”为重点方向 ↔ 阶段四引用 ETH 论文的负面证据（第 4 节）
   - “可视化平台必须成为核心体验” ↔ agentplay/CCAM 已实现且定位相同（第 7 节）
   - “继续重视零运行时依赖” ↔ 工作台/平台天然倾向 Web 栈与依赖（第 7 节）
   - “集百家之长” ↔ SonarQube 已把“验证 AI 变更”做成商业叙事并配 MCP/CLI（第 1 节）
   这些冲突不阻止执行用户战略，但要求 MVP 选择**复用优先 + 验证内核**，否则会同时撞上成熟竞品与自身工程原则。

---

## 9. 来源表（一手优先）

| 编号 | 来源 | 类型 | 日期 | 支撑结论 |
|---|---|---|---|---|
| S1 | `github.com/duriantaco/skylos` README + GitHub API（stars/license/pushed_at） | 一手仓库/实测 | 2026-12-13 | 方向一/二竞品 |
| S2 | `gitleaks/gitleaks` 官方 README（目录模式/ignore/max-target-megabytes/维护状态） | 一手 | 2026-12-08 / 13 | 方向一/六 |
| S3 | `semgrep` 官方文档（semgrepignore、OSS vs 商业能力边界） | 一手 | 2026-12-13 | 方向一/六 |
| S4 | `aquasecurity/trivy` `google/osv-scanner` 官方仓库 | 一手 | 2026-12-13 | 方向六 |
| S5 | Anthropic Claude Code 官方 hooks 文档 | 一手 | 2026-12-12 | 方向三（可观察事件/思考不可见） |
| S6 | `modelcontextprotocol.io/specification`（2026-07-28 版）+ 官方博客 | 一手 | 2026-12-13 | 方向三 MCP 机制 |
| S7 | arXiv:2602.11988（ETH，context file 成功率/成本实验） | 一手论文 | 2026-12-12 | 方向四负证据 |
| S8 | `context-mode` README（ELv2）、`claude-mem` README（Apache-2.0 + observer 模型） | 一手 | 2026-12-13 | 方向五 |
| S9 | `Entelligence-AI/agentplay` README + GitHub API | 一手/实测 | 2026-12-13 | 方向七核心冲突 |
| S10 | `hoangsonww/Claude-Code-Agent-Monitor`、`Superset`、`Aegis`、`abtop`、`agent-board` 官方仓库/README | 一手 | 2026-12-13 | 方向七竞品 |
| S11 | WorkBuddy 官方任务管理文档 `workbuddy.ai/docs/zh/workbuddy/Task-Management` | 一手 | 2026-12-13 | 方向七产品形态参照 |
| S12 | GitHub Issues `#40117`；ImpossibleBench、METR 研究 | 一手 Issue / 研究 | 2026-12-12 | 方向二需求真实性 |
| S13 | 阶段一至四内部证据报告（本仓库 `docs/research/`） | 内部实测 [A] | 2026-12-13 | 全局能力边界 |
