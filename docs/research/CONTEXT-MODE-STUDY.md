# Context Mode 深度研究报告

> 研究对象：`https://github.com/mksglu/context-mode`
> 研究日期：2026-12-13
> 研究方式：克隆公开仓库到本机只读研究 + GitHub 公开 API 核实元数据 + 阅读 OpenProof 本地真实源码
> 目的：把 Context Mode 的产品设计、工程方法与开源运营经验，转化为 OpenProof 的具体改进方案。不是复制，也不是改技术栈。
> 证据标记：**[A]** = 已从源码/API 确认；**[B]** = 仅由文档/README 说明；**[C]** = 分析推断（非事实）。

> **口径更新（2026-12-16，用户决策）**：本报告基于当时"禁止复制、只借思想"的项目约定撰写，
> 该约定已放宽。现口径：允许阅读/参考高星仓库源码，允许逐案复用代码（登记来源/许可/归属、
> 满足来源许可证条件），OpenProof 仍保持 Apache-2.0。报告中的历史分析与建议保留作为证据，
> 但 §10.1 中"ELv2 禁止复制代码"的表述不准确——ELv2 原文允许 use/copy/modify/distribute，
> 仅限制托管服务、license key、声明保留与修改标注；正确条款见本报告 §10.1 原文与采用登记册 §3。

---

## 1. 项目概览

| 项目 | 值 | 证据 |
|---|---|---|
| 名称 / 版本 | context-mode / `2.2.17`（`package.json`） | [A] |
| 一句话定位 | "A free, local plugin for 11 coding agents. It keeps tool output out of your agent's context window and keeps all usage data on your machine."（README L3） | [A] |
| 技术栈 | TypeScript + Node（`engines.node >= 24.15.0`）、`node:sqlite`、esbuild、zod、MCP SDK | [A] |
| 许可证 | Elastic License 2.0（source-available），`LICENSE` 全文 | [A] |
| 仓库创建 | 2026-02-23（GitHub API `created_at`） | [A] |
| 最近推送 | 2026-12-13（GitHub API `pushed_at`） | [A] |
| 提交量 | 约 4,953 次（`Link` 头 `rel="last"` 页号，API `per_page=1`） | [A] |
| Stars / Forks / Open issues | 38,387 / 2,748 / 26（GitHub API 2026-12-13） | [A] |
| npm 下载 | 1,123,536（`stats.json`，read_at 2026-12-13） | [A] |
| Topics | 20 个（antigravity、claude-code、codex、mcp-server、skills、zed-extension 等） | [A] |

README 顶部直接展示 stars/npm/Discord/许可证徽章，并用 `stats.json` 自证数据日期；HN 头版 570 points / 107 comments 经 HN Firebase API 核实（item 47193064）[A]。GitHub Trending 14 天为 README 声称并给出第三方 bot issue 链接，未逐条核实 [B]。

---

## 2. GitHub 发展情况

- **增长路径（有证据的部分）**：2026-02-23 建仓 → 2026-02-28 HN 头版（570 points，API 确认）→ 目录/IDE/Agent 插件生态覆盖 → 每日统计自动化（`readme-stats.yml` 每天 03:17 UTC 抓 traffic/stars/npm 并画图）[A]。
- **发布节奏**：近 8 个 Release 从 2026-12-08 到 2026-12-12，几乎每天多次（v2.2.10→v2.2.17）[A]。高发布频率是事实；"因此带来增长"是相关性推断，不能当因果 [C]。
- **协作模式特殊**：`CONTRIBUTING.md` 明确 "takes issues, not pull requests"，维护者写所有代码；GitHub API 搜索合并 PR 数为 0 [A]。Issue 由编码 Agent 按 `.github/AGENT_ISSUE.md` 提交，Action 自动打 `repro-ready`/`needs-info` 标签，修复上 main 后自动 `fixed-on-main` 标签、发布后自动评论并关闭 issue（`.github/workflows/issue-intake.yml`、`fixed-on-main.yml`）[A]。
- **社区入口**：Discord badge + 表单化 issue + 安全 Advisories 链接；无公开贡献代码的常规路径 [A]。
- **README 数据自动化**：`stats.json`、star 历史图、npm 下载图由每日 job 重绘；README 明说数据读取日期与来源 API [A]。这是"公开数据可追溯"的强示范。

---

## 3. 产品定位分析

### 3.1 核心痛点
编码 Agent 读文件、跑命令、抓网页，每个结果都进 context window；大输出迅速吃满窗口。插件把工作放在本地 sandbox，完整输出留在本机 SQLite，只把 Agent 真正要的部分回传（README L20-21）[A]。

### 3.2 目标用户
使用 11 类 coding agent（Claude Code / Codex / Gemini CLI / Qwen / Pi / OMP / OpenCode / Copilot CLI / Kiro / VS Code / ZCode）的开发者，尤其长会话、大量工具输出者 [A]。

### 3.3 普遍性
只要 Agent 有 context window 且工具输出大于窗口，问题就存在——与语言/框架无关 [C]。README 用 20 个真实工具场景佐证跨工具普遍性 [A]。

### 3.4 一句话价值
README L3 即一句话：免费、本地、11 个 Agent 插件；工具输出不进 context，数据留本机 [A]。极清晰。

### 3.5 为什么强调本地
README "Why" 列：免费 forever / 本机运行 / 数据留 `~/.context-mode` / zero telemetry / 装后离线可用 [A]。本地 = 隐私卖点 + 离线能力 + 免费边界的技术基础 [C]。

### 3.6 免费插件 vs 独立 Gateway 的边界
README L606-625 + 表格清晰切分：插件本机、单项目、`context.db`，免费；Gateway 托管订阅、跨会话/Agent、Recall/Memory/Live/Analytics，独立账号计费 [A]。两者可共存，Gateway 是加值不是插件前置 [A]。边界用一张表 + "The plugin works on its own" 明示，避免用户困惑 [A]。

### 3.7 如何避免定位复杂
一句话定位 + "Why" 五点 + 明确免费/付费边界 + 工具列表（9 个 ctx_*）；复杂度收进 "How it works" 10 步与 docs，不进首页 [A]。

---

## 4. 技术架构

### 4.1 MCP Server 组织
- 入口 `src/entries/server.ts`；工具注册 `src/core/tools/{execute,search,doctor,stats,upgrade,purge,batch,resume,index}.ts`；参数用 zod strict schema（如 `ctxSearchSchema`/`ctxExecuteSchema`）[A]。
- 11 个适配器 `src/adapters/{claude-code,codex,...}.ts` + `table.ts` 统一表；每个 Agent 的 hook 形状独立（`.codex-plugin/hooks.json`、`plugins/claude-code/hooks/*.json`）[A]。
- 提示词模板在 `src/prompt/tools/ctx_*.md`，由 build 生成 `_generated`（`build/build.mjs --generated-only`）[A]。

### 4.2 Hooks 执行机制
- 入口 `src/entries/hook.ts` → `handleHook()`（`src/core/hooks/dispatch.ts` 861 行）。按事件分路径：SessionStart 打开项目 DB；PreToolUse 按固定顺序检查（用户 deny list → WebFetch/curl/wget → inline HTTP/build → 大 Read > `OUTPUT_CAP`=16384 → shell dump），命中则拒绝并给出精确 `ctx_*` 调用建议；PostToolUse 处理超限输出 [A]。
- **失败永远 fail-open**：`fallback.ts` 注释与实现明确任何内部错误都 exit 0 + 合法 allow 回复 + 一行日志到 `~/.context-mode/hook-errors.log`，绝不阻塞宿主 [A]。spawn hook 超时 `HOOK_TIMEOUT_MS`=5000ms [A]。
- **fail-open 哲学**贯穿：dispatch 中 "Every failure fails open: allow, one stderr line. Never block the host." [A]。

### 4.3 Code Mode 实现
`ctx_execute`（`src/core/tools/execute.ts` 245 行）：agent 写短脚本 → 写到临时目录 → 用 argv list 在**项目目录** spawn runtime（非 shell 拼接）→ 只返回输出，上限 `OUTPUT_CAP`；超时 `EXEC_TIMEOUT_MS` 默认/最大 600000ms，超时杀整个进程组（Windows `taskkill /F /T`）；子进程环境移除 `NODE_OPTIONS` 等 preload 变量；没有 shell=True [A]。

### 4.4 SQLite FTS5 索引/搜索
`src/core/store/schema.ts`（208 行）：`events`、`sources`、`chunks`（FTS5 porter unicode61）、`chunks_tri`（trigram contentless）、`chunks_vocab`（fts5vocab）、`line_units`；版本化迁移 DDL_V1..V5，WAL + busy_timeout 5000ms [A]。
`src/core/store/fts.ts`（971 行）：分块 `MAX_CHUNK_BYTES`=4096，Markdown 标题内聚；双索引 porter 词表 + trigram 路径/片段；BM25 排序 + RRF（K=60）融合两榜；`SNIPPET_MAX_BYTES`=800；拼写纠错用 `chunks_vocab` [A]。
`src/core/tools/search.ts`（548 行）：strict schema、scope session/worktree/project、timeline/relevance 排序、memory 文件联合搜索、未知 source 给可操作提示 [A]。

### 4.5 长会话状态恢复
`src/core/compaction/{candidates,recall,render,score}.ts` + `src/core/journal/*`：hooks 记录 prompt/edit/cmd/toolerr/decision；压缩后生成 ≤2048B 状态块，长行变 `ctx_resume(seq)` 指针；`ctx_resume` 回复 ≤2048B；下个 prompt 用 BM25 召回相关 journal 行 [A]。README 实测：442,893B transcript → 2,019B 恢复块 [A/B 混合：数字来自 README 指向的 bench case，源码机制为 A]。

### 4.6 数据分块与排序
见 4.4；关键设计：**不截断丢失**——超 `OUTPUT_CAP` 的完整输出先入 FTS，再按整块选择返回，replay 文档明确 "no lossy cut"（`docs/architecture/NO-LOSSY-CUT.md`）[A]。

### 4.7 本地数据库管理
`src/core/store/{db,open-read,ordered-read,owners,cleanup,db-heal}.ts`：每项目一个 `context.db`；WAL + 关闭时 PASSIVE checkpoint；新 DB 临时文件名原子移动；owner 记录用于并发/清理；doctor D8 用 `integrity_check`，失败时唯一写操作是 heal [A]。

### 4.8 执行超时/子进程管理
`src/core/sandbox/{spawn,kill,env,fetch,runtimes,host-node}.ts`：argv list、固定超时、进程组杀、Windows grandchild kill 专项 E2E（CI Windows job 的 `windows-grandchild-kill`）；fetch 阻断私网/链路本地地址并逐跳校验 DNS/重定向（SSRF 防护）[A]。

### 4.9 异常与失败回退
见 4.2 fail-open + fallback.ts。doctor "never isError"：任何检查异常变 UNKNOWN 行而非工具错误（`doctor.ts` guard 函数）[A]。

---

## 5. 测试和质量体系

### 5.1 测试分层（实测文件数）
- 单元测试：35 个 `tests/*.test.mjs` [A]
- E2E 案例：14 个 `e2e/cases/*.e2e.mjs`（GP1–GP11 + SEARCH）[A]
- Golden 文件：115 个 `e2e/golden/**`（CLI 帮助文本、hook fixture replay、边界行为）[A]
- E2E checks：`e2e/checks/*.mjs`（CI 配置、hook budget、Windows kill timing、release-plan bump 等）[A]
- Live 本地 harness：`e2e/live/run.mjs --only ...` 不需 key [A]

### 5.2 多平台 CI
`.github/workflows/ci.yml`：3 OS（mac/ubuntu/windows）× 2 Node（24.15.0/26）矩阵；pull_request 被禁用（ADR-0014），push 触发；安装真实 Codex / OpenCode 双线 / OMP CLI 做 fire 测试；typecheck、unit、GP cases、live local、fixture bench、bench suite 全进 CI；hook overhead p95 ≤ 15ms 性能门禁；checkpoint 延迟/耐久测试 [A]。

### 5.3 多代理兼容性
CI 装 11 个 Agent 的真实二进制做 setup/doctor/hook/MCP handshake（README L287-294 引 `HOOKS-FIRE.md`）；各 Agent hook payload fixture 在 `e2e/fixtures/{claude-code,codex,kiro}/...` [A]。这是极强的"文档承诺可验证"设计。

### 5.4 性能基准与 README 数字证明（重点）
- `bench/README.md`：66 场景 × 至少 3 次；`cd bench && node run.mjs` 纯 Node、无依赖/网络/API key/model call；每 run 用干净 temp home/project [A]。
- 输出 `results/<date>-<os>-<arch>.json`：原始样本 + median/min/max/sigma/n + node/os/cpu/版本/git commit/dirty flag + 每个输入 sha256；`.md` 每表带脚注，每行链到 case README（含命令、输入哈希、复跑命令）[A]。
- 规则公开：≥10KB 行、每行 5 次中位数、1KB=1024B、token=bytes/4 是估算、负数（省得更多）保留不隐藏 [A]。
- CI 跑 `node bench/run.mjs --runs 1 --no-write` 证明可运行但**不用数字卡门禁**；fixture bench 用 `results.json` 5% 容差 [A]。
- **可复现性判断**：字节数确定且输入哈希固定，其他开发者可复跑同一行；毫秒数依赖机器，文档明说看范围不看单点 [A]。有真实 transcript offline replay（`bench/replay.mjs`），但明确不测答案质量 [A]。这是"不夸大基准"的强证据。

### 5.5 隐私/安全回归
- `tests/0008-enforcement.test.mjs` 的 D-PRIVACY-NET-1 扫描源码中 HTTP client/socket/DNS/git network/gh/npm spawn，新增调用点即报警，保证 README 网络调用表不过期 [A]。
- 37+ PRD 测试覆盖 store/compaction/sandbox/stats/purge/hook fuzz；`e2e/golden/GP4/*` 覆盖子进程树杀、环境变量不泄漏、退出码分类（grep exit 1 不算 error）[A]。
- 发布前检查：`release-staging-smoke`、`release-plan-bump`、`repo-cleanup-gate` 等 live local case 进 CI [A]。

---

## 6. 用户体验

- **安装**：每个 Agent 自己的命令（marketplace/extensions/npm 全局），README 每个 `<details>` 块自带 install/update/check/remove 四段；"npm route works for every agent" 兜底 [A]。
- **setup 即 repair**：显示计划 → 备份旧配置 → 应用 → 任一步失败回滚（`src/setup/engine.ts` 注释 "preflight, detect, plan, apply, verify, rollback per agent"）；`MANIFEST` 记录每文件 before/after/wrote sha256，`--remove` 可撤销 [A]。
- **doctor**：D1–D11 表格，每项 PASS/FAIL/UNKNOWN + fix command；read-only（唯一写是 D8 heal）；报告可生成 issue 链接并脱敏 [A]。
- **stats**：`ctx_stats` 输出 bar 图式节省统计（见 README 真实截图）[A]。
- **upgrade**：保持 channel（next/latest），安装后自动 `setup --repair`；`ctx_upgrade` 命令 [A]。
- **uninstall**：`setup --remove` 确认后按 manifest 还原所有文件 + `npm rm -g` [A]。
- **错误诊断**：hook 错误写 `hook-errors.log` 且 fail-open；doctor 把异常转 UNKNOWN 行；D1 给升级命令 [A]。
- **第一次引导**：README "Try it" 4 个可直接粘贴的 prompt + `/ctx-stats` 自检；每个 prompt 附真实字节数/日期/版本/模型 [A]。
- **最值得借鉴**：① install/update/check/remove 四联块；② setup=repair+备份回滚；③ doctor 每项带 fix command；④ README 给可粘贴的首个任务；⑤ 每个宣称的数字附运行证据与复跑步骤 [C 总结，基于 A 事实]。

---

## 7. 安全与隐私

- 本机数据：`~/.context-mode` 每项目一库，`ctx_purge` 按 session/source/project 删除 [A]。
- Zero telemetry：README 列出全部 4 类网络调用及对应源码文件；私网 SSRF 防护；doctor 升级检查只读 npm dist-tags [A]。
- 测试守卫网络调用点（5.5）[A]。
- **诚实边界**：README L601-603 明说 `ctx_execute` 以你的用户身份在你机器上跑、有你的文件/网络/环境，"sandbox" 只指输出不进 context；Agent 的 Bash deny 规则仍适用；运行时动态拼接的命令不在文本匹配范围，由 OS 决定权限 [A]。这种"不夸大沙箱"的表述极值得学习 [C]。
- 安全报告走 GitHub Security Advisories，不发公开 issue [A]。

---

## 8. README 和文档

- README 700 行，结构：Hero + badge + 一句话 + adoption 图 + 11 agent 安装 details + Try it + Use cases 表 + Benchmarks + How it works 10 步 + Tools 表 + Security + Gateway + License + Community [A]。
- 每个性能数字都带：日期、版本/commit、OS、runs、来源文件链接、复跑命令 [A]。
- 深浅色图片 `<picture>` 自动切换；表格与脚注密集但可点开证据 [A]。
- docs/ 有 26+ ADR、15+ module 文档、install 子目录、how-it-works；架构决策可追溯 [A]。
- README 顶部 "The plugin is free forever" + Gateway 独立声明，商业模式透明 [A]。

---

## 9. 社区运营

- Discord 社群 + badge [A]。
- Issue 由 Agent 结构化提交，Action 自动分类/状态流转/修复关闭，减少人工 triage [A]。
- 每日统计自动化把采用数据变成 README 的活内容（stars/npm/traffic 历史）[A]。
- HN 头版（570/107，API 确认）+ Trending 记录 + 公司 stargazer 图（GitHub GraphQL 读 profile company 字段，≥2 人公司才列出，附 data JSON）[A/B：数据文件来自 README 指向的 JSON，此处未逐条打开图片数据]。
- 增长因果不可断言：HN/Trending 与增长时间相关，但无对照实验 [C]。

---

## 10. 许可证与商业模式

### 10.1 ELv2 具体限制（读 LICENSE 全文确认）[A]
1. 不得作为托管/管理服务向第三方提供"实质功能集合"；
2. 不得移动/改变/禁用/绕过 license key 功能，或移除其保护的功能；
3. 不得改动/移除/隐藏许可方版权与其他声明；
4. 专利授权：若你/公司书面主张软件侵权，专利许可立即终止；
5. 修改版必须显著标注已修改；违反即终止，30 天内停止可追溯恢复，再犯永久终止。

### 10.2 为什么不是 Apache-2.0
README L694 自述："We chose ELv2 so the source stays open to all and the hosted service stays with the project."——即保留 SaaS 商业化权利 [A]。Apache-2.0 允许任何人托管服务，无法保留 Gateway 的独占商业空间 [C 结合 LICENSE 条款推断]。

### 10.3 对用户/商业的影响
个人与公司内部使用、修改、分发、商业使用均免费允许；唯一被排除的是"把它做成托管服务卖"与动 license key/声明 [A]。

### 10.4 免费插件 vs 付费 Gateway
插件免费本机完整可用；Gateway 是独立订阅服务，跨会话/Agent、Recall/Memory/Live/Analytics；README 明说 Gateway 请求经过其服务器 [A]。ELv2 保护 Gateway 不被第三方直接托管复制 [C]。

### 10.5 对 OpenProof 的建议
**不建议改许可证。** OpenProof 当前 Apache-2.0 是已发布的公开承诺（`LICENSE`、`pyproject.toml`、wheel metadata），更换会破坏信任与下游；OpenProof 无托管服务商业化意图，ELv2 的商业保护对本项目的收益低于其带来的"非 OSI 开源"认知成本 [C]。保留 Apache-2.0。

---

## 11. Context Mode 成功因素分析

1. **一句话定位极清晰** + Hero 图第一屏讲完价值 [A/C]。
2. **数字全部可追溯**：每个百分比都有日期/版本/commit/输入哈希/复跑命令 [A]。
3. **公开透明讨论局限**：bytes/4 是估算、负数保留、sandbox 不是真隔离、replay 不测答案质量 [A]。
4. **安装体验覆盖 11 个生态**，每个自带 update/check/remove [A]。
5. **setup=repair+备份回滚、doctor 带 fix command**，用户自助排障 [A]。
6. **fail-open 哲学**：hook 永不阻塞宿主，错误留日志 [A]。
7. **自动化增长飞轮**：每日统计进 README，issue 自动 triage/关闭 [A]。
8. **免费/付费边界一张表说清**，商业意图透明 [A]。
9. **文档工程化**：26+ ADR + golden tests + CI 3OS×2Node，宣称与源码对齐 [A]。
10. **发布节奏极高**，近 8 个 release 集中在 5 天 [A]。

---

## 12. OpenProof 当前对照（基于本地真实文件）

OpenProof `0.1.0rc1`，16 个标准库模块、零运行时依赖、18 个测试文件、CLI 入口 `openproof=openproof.cli:main`、退出码 0–5 稳定契约、JSON/Markdown 报告、双语 README/用户指南/launch 材料、baseline、路径脱敏、原子写入 [A]。

| 维度 | Context Mode | OpenProof | 判断 |
|---|---|---|---|
| 定位清晰度 | 一句话 + Hero | README 20 节双语，但首页无 Hero 图/一句话浓缩 | 弱于 CM |
| 数字可追溯 | 每数字带 commit/哈希/复跑命令 | 测试数与哈希在审计报告，README 未逐项附证据链接 | 弱于 CM |
| 安装体验 | 11 agent 四联块 + setup/doctor/upgrade/uninstall | pip/wheel/sdist，干净 venv 验证，无 doctor 命令 | CM 更丰富；OpenProof 场景简单，doctor 可选 |
| 机器可读接口 | 9 ctx_* MCP tools，zod strict | JSON 报告 `schema_version=1.0`，退出码稳定；无 MCP | OpenProof 已有稳定 machine-readable 基础 |
| 自诊断 | doctor D1–D11 + fix command | 无 doctor；错误诊断靠日志/报告 | 明显缺口，可低成本补 |
| 基准 | 66 场景可复跑 + 哈希 | 无公开基准脚本 | 明显缺口，可低成本补 |
| 隐私 | 本地 DB + 网络调用守卫测试 | 路径脱敏默认 + 明确边界 + 审计报告 | 各有侧重，均诚实 |
| 许可证 | ELv2 source-available | Apache-2.0 | 不照搬 |
| 测试体系 | 35 unit + 14 e2e + 115 golden + 3OS CI | unittest 265 / pytest 262 + 专项，仅本机 Windows | 弱在平台覆盖，非测试总量 |
| 差异化 | 上下文效率 | 代码可信验证 | 互补，不竞争 |

---

## 13. 值得学习的设计

1. 首页一句话 + 图 + 证据链接三件套。
2. 每个性能/功能数字附 commit、输入哈希、复跑命令。
3. 明确列出未验证/近似项（bytes/4、replay 边界、sandbox 语义）。
4. install/update/check/remove 四联命令块。
5. setup=repair + manifest 备份/回滚。
6. doctor 表每项带 fix command、异常转 UNKNOWN 不崩。
7. hook fail-open（OpenProof 对应：报告写入失败↔退出 5 的 fail-closed 要区分场景，见第 17 节差异化）。
8. 自动化把采用数据/issue 状态写回 README 与 issue。
9. 免费/付费边界一张表。
10. 架构 ADR 与 golden tests 使"宣称=源码"。

---

## 14. 不应照搬的设计

1. **ELv2 许可证**：OpenProof 已承诺 Apache-2.0，且无托管服务商业计划（见 10.5）。
2. **TypeScript / Node / npm 全局安装**：OpenProof 定位是零依赖 Python CLI，改栈会破坏"纯标准库、易审计"核心卖点。
3. **MCP Server 与 9 个 ctx_* 工具**：跟 OpenProof 的"验证器"定位不同，属 P2/暂缓（见 gap 分析）。
4. **11 个 Agent 插件生态**：OpenProof 无插件宿主关系，强上会分散维护。
5. **hook 自动拦截/改写 Agent 工具调用**：与 OpenProof "只读、可复核"边界冲突。
6. **付费 Gateway / Discord 运营规模**：OpenProof 未商业化，宣传须零费用优先。
7. **禁用 PR、只收 issue**：OpenProof 目标明确要欢迎外部贡献者（`CONTRIBUTING.md`），反其道而行。
8. **以 bytes/4 估算 token 当宣传数字**：OpenProof 无 token 节省主张，引入只会制造不实比较。

---

## 15–17 详见配套文档

P0–P3 改进路线、差异化定位（MCP/机器接口/二次验证）、宣传方案（一句话、Topics、HN/Reddit、中英文案、GIF 脚本、基准设计）集中写在：
`docs/research/OPENPROOF-CONTEXT-MODE-GAP-ANALYSIS.md`。此处不重复，避免两文档相互漂移。

---

## 18. 参考资料与源码路径

### Context Mode（研究时克隆到本机临时研究目录的公开仓库副本，非项目内容）
- `README.md`（L1-700）；`package.json`；`LICENSE`；`CONTRIBUTING.md`；`stats.json`
- `src/core/store/{fts,schema,db}.ts`；`src/core/tools/{search,execute,doctor,stats,upgrade}.ts`
- `src/core/hooks/{dispatch,fallback,decide,read-deny}.ts`
- `src/core/compaction/{candidates,recall,render,score}.ts`；`src/core/journal/*`
- `src/core/sandbox/{spawn,kill,fetch,env}.ts`
- `src/setup/engine.ts`；`src/cli/commands.ts`；`src/adapters/table.ts`
- `bench/README.md`；`bench/results/2026-11-01-darwin-arm64.{json,md}`；`bench/replay.mjs`
- `e2e/cases/*`；`e2e/checks/*`；`tests/0008-enforcement.test.mjs`
- `.github/workflows/{ci,readme-stats,issue-intake,fixed-on-main}.yml`
- `docs/architecture/adr/*`；`docs/architecture/modules/*`

### GitHub / 外部 API（2026-12-13 读取）
- `https://api.github.com/repos/mksglu/context-mode`（stars/forks/topics/dates）
- releases 列表；commits `Link` 头（约 4,953 commits）
- `https://hacker-news.firebaseio.com/v0/item/47193064.json`（score 570 / comments 107）

### OpenProof（项目本地路径，相对于仓库根目录）
- `README.md`（20 节双语）；`openproof/{exit_codes,cli,scanner,baseline,privacy,report_io}.py`
- `tests/`（18 文件）；`docs/user-guide/{en,zh}/`；`docs/launch/`
- `pyproject.toml`；`LICENSE`；`CONTRIBUTING.md`；`SECURITY.md`；`CHANGELOG.md`；`ROADMAP.md`
- `docs/RELEASE-0.1.0rc1/*`；`docs/PUBLIC-RELEASE-PREPARATION-REPORT.md`

### 证据强度统计
本报告绝大多数技术结论为 [A]（源码/API 确认）；增长因果、成功因素、对 OpenProof 的建议为 [C]（分析推断）。未把任何推断写成事实。
