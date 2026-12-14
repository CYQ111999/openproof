# OpenProof 开源候选项目：源码与接口审计

- 文档类型：**可接入性审计**（不是选型介绍，回答"今天接入要调哪个入口、传什么、拿到什么"）
- 版本：v1.0（2026-12-14）
- 上游：`OPENPROOF-OPEN-SOURCE-CANDIDATES.md`（评分）、`OPENPROOF-PLATFORM-INTEGRATION-STRATEGY.md`（契约）
- 证据等级：**[A]** 本机实测 / 注册表实际返回 · **[B]** 官方仓库 README / 官方文档原文 · **[D]** 推断 · **[H]** 未验证
- **重要前置声明**：本轮**没有**安装这些第三方工具（执行边界禁止批量引入依赖），因此所有"命令怎么跑"来自官方 README / 官方文档原文，标 **[B]**；"版本号存在"来自本机 `pip index` / `npm view` 的实际返回，标 **[A]**；"实际跑通"一律标 **[H]**，不得当成已验证。

---

## 0. 本轮能证明什么、不能证明什么

| 问题 | 能否回答 | 依据 |
|---|---|---|
| 项目是否存在、是否仍有发布 | ✅ | `pip index versions` / `npm view` 实际返回 [A] |
| 官方仓库地址是否有效 | ✅ | README 原文可达 [B] |
| CLI 入口名与参数 | ✅（文档层面） | 官方 README / 官方文档 [B] |
| 本机能否直接跑 | ❌ | 未安装，不得声称已验证 [H] |
| Windows 上是否有坑 | 部分 | 官方声明支持平台 [B]；具体路径/权限坑 [H] |
| 许可证是否允许商用与再分发 | 部分 | 仓库 README/LICENSE 声明 [B]；**法律解释** [D] |

**审计方法**：① 用注册表查询确认"项目还活着、版本号是什么"；② 用官方 README 与官方文档确认入口、参数、输出；③ 用本机可用环境（Python 3.13 / Node 22 / 已有 pytest·ruff·bandit）做**协议级**验证（见 §6 的 MCP 实测）；④ 对无法验证的点，逐条写进 §7，不猜测。

---

## 1. 审计结论速览

本机实际查询到的版本（2026-12-14，`pip` 走本机 PyPI 源）：

| 项目 | 版本 | 查询方式 | 许可证 | 入口形态 |
|---|---|---|---|---|
| **pr-agent** | **0.51.0** | `pip index versions pr-agent` [A] | MIT [B] | CLI（`pr-agent` / `python -m pr_agent.cli`） |
| **markitdown** | **0.1.10** | `pip index` [A] | MIT（README 未标，见 §7 U-2） | CLI + Python 库 |
| **docling** | **2.158.0** | `pip index` [A] | 代码 MIT / 模型各自许可 [B] | CLI + Python 库 + **docling-serve（HTTP）** + **MCP server** |
| **@playwright/mcp** | **0.0.87**，`engines.node>=20` | `npm view` [A] | **Apache-2.0**（`npm view license`）[A] | MCP（stdio / HTTP） |
| **duckdb** | **2.0.1** | `pip index` [A] | MIT [B] | 单二进制 CLI + 库 |
| **diff-cover** | **12.0.0** | `pip index` [A] | Apache-2.0 [B] | CLI |
| **aider-chat** | 索引返回 0.16.0（**疑为镜像滞后**） | `pip index` [A]→[H] | Apache-2.0 [B] | CLI（交互 + 单次执行） |
| pytest / ruff / bandit | 本机 `.deps` 已存在（pytest 9.2.0 / ruff 0.17.6 / bandit 1.9.4） | 目录直读 [A] | MIT / MIT / Apache-2.0 | CLI |

**三个决定接入方式的结论**（下文逐一给证据）：

1. **PR-Agent 能在没有 PR 的情况下审本地仓库**——`git_provider` 支持 `local` 与 `plain-diff`。这解除了"必须连 GitHub"的假设，是它进入首批的关键。
2. **Docling 不只是 CLI**——它同时提供 HTTP 服务（docling-serve）与 MCP server。这意味着文档模块可以按"进程内 CLI → 长驻 HTTP"两档演进，不必绑死子进程模型。
3. **Playwright MCP 是 `0.0.x` 版本号**——`0.0.87` 意味着无稳定性承诺；且官方 README 明写"not a security boundary"。它可以做首个浏览器适配器，但**不能**作为可信边界写进产品承诺。

---

## 2. PR-Agent：审查模块的主引擎

**仓库**：https://github.com/The-PR-Agent/pr-agent （`qodo-ai/pr-agent` 已重定向到此）
**许可**：MIT（README badge + LICENSE）[B]
**版本**：PyPI `pr-agent` 最新 `0.51.0` [A]

### 2.1 三个入口（官方文档原文）

```bash
# 入口 1：安装后的 console script
pip install "pr-agent[github]"
export OPENAI__KEY=your_key
export GITHUB__USER_TOKEN=your_token
pr-agent --pr_url https://github.com/owner/repo/pull/123 review

# 入口 2：仓库内不安装直接跑
python -m pr_agent.cli --pr_url=<pr_url> review

# 入口 3：健康检查（不需要 token，不需要 PR）
pr-agent doctor
```
[B] 官方 README + docs.pr-agent.ai/usage-guide/automations_and_usage

**子命令**：`review` / `describe` / `ask "<question>"` / `update_changelog` / `similar_issue`。
**注意**：README 明确写 `After v0.50.0, /improve was folded into /review`——**独立 `improve` 已并入 `review`**，上一版候选文档写的"审查/描述/改进"三件套需更正 [B]。

### 2.2 本地仓库模式（本轮最重要的发现）

官方文档"Local repo (CLI)"章节写明 `configuration.toml` 的 `git_provider` 支持：

```
github（默认）| gitlab | bitbucket | bitbucket_server | azure | codecommit |
local | gerrit | gitea | plain-diff
```

再加两条关键开关：

```toml
[config]
publish_output = false     # 不往 PR 发评论，只在本地打印
verbosity_level = 2        # 打印细节
```
[B] docs.pr-agent.ai/usage-guide/automations_and_usage

**对 OpenProof 的意义** [D]：适配器不必依赖 GitHub token，也不必要求用户先开 PR。`plain-diff` 更进一步——理论上传入一段 diff 即可审查，这对"Agent 改完代码、立刻审查"的场景是刚需。**但 `local`/`plain-diff` 的具体入参（PR URL 位置填什么）官方文档未给出完整示例，必须实测确认**（见 §7 U-1）。

### 2.3 输入/输出契约

| 项 | 事实 | 等级 |
|---|---|---|
| 必需环境变量 | LLM key（如 `OPENAI__KEY`）+ 对应平台 token（GitHub 模式需 `GITHUB__USER_TOKEN`） | [B] |
| 配置文件 | 仓库根 `.pr_agent.toml` / 包内 `pr_agent/settings/configuration.toml` | [B] |
| 命令行覆盖配置 | `review --pr_reviewer.extra_instructions='...'`；但 provider 认证/TLS/endpoint 等"host-controlled"值被拒绝 | [B] |
| 结构化输出 | GitHub Action 模式下 `steps.<id>.outputs.review` 输出 JSON，结构等同 `pr_reviewer_prompts.toml` | [B] |
| 退出码 | 请求失败 → 非 0（文档明确"exit with status 1 when the request fails"） | [B] |
| 是否改仓库 | 审查本身不改；但 `/improve` 历史能力会生成可提交建议 | [B] |

**这是它对本项目最友好的一点**：退出码语义清晰、有 JSON 形状可归一化。适配器只需把 `review` 的 JSON 映射成 `rows[]` + `evidence[]`，不需要解析自然语言。

### 2.4 风险（必须写进 manifest，不能藏）

| 风险 | 事实 | 处置 |
|---|---|---|
| **治理变更** | 已由 Qodo 捐给社区，正在移交给开源基金会；文档标注"community-maintained legacy project" | 版本**锁死**（`==0.51.*`），健康检查 + 失败即 SKIPPED，不做深度定制 [B] |
| **安全事件** | `/help_docs` 自 `v0.36.1` 起因凭据暴露风险被临时禁用（issue #2445） | 不启用该命令；凭证只走环境变量，不落配置 [B] |
| **LLM 成本** | 一次 `review` 可能多次调用（重试/回退/大 PR 分块） | 适配器声明 `max_llm_calls`，超限中断并报 ERROR [D] |
| **网络** | 必须外联 LLM API | manifest `network` 白名单 + UI 明示"会把 diff 发给模型" [D] |

---

## 3. MarkItDown：文档快路径

**仓库**：https://github.com/microsoft/markitdown ｜ **许可**：MIT（仓库 LICENSE，README 未标） ｜ **版本**：0.1.10 [A]

```bash
pip install 'markitdown[all]'          # 或按需：markitdown[pdf,docx,pptx]
markitdown report.pdf -o report.md     # 推荐：显式输出文件
cat report.pdf | markitdown            # 管道输入
markitdown --list-plugins              # 插件清单
```
[B] README

```python
from markitdown import MarkItDown
result = MarkItDown(enable_plugins=False).convert("test.xlsx")
print(result.markdown)
```
[B] README

| 项 | 事实 | 等级 |
|---|---|---|
| Python 版本 | **3.10–3.14**（README 原文） | [B] |
| 依赖 | 核心轻量；各格式为 extras，不装 `[all]` 则只支持已装部分 | [B] |
| 支持格式 | PDF / PPTX / DOCX / XLSX / XLS / 图片 / 音频 / HTML / CSV·JSON·XML / ZIP / EPUB / YouTube | [B] |
| 库级安全建议 | 官方警告：以当前进程权限执行 I/O；不可信输入应"净化输入"并改用更窄的 `convert_local()` / `convert_stream()` | [B] |
| 网络依赖 | 图片描述、语音转写、Azure 增强需托管服务；纯本地只需基础 extras | [B] |

**接入判断** [D]：MarkItDown 定位"快路径"，职责单一（文件 → Markdown），**是首批里接入成本最低的一个**（一条 CLI、一个输出文件、无模型权重）。它的坑不在技术，而在质量：复杂版面/表格会明显弱于 Docling，所以必须**由路由决定谁处理**，而不是两个都跑。

---

## 4. Docling：文档精路径（且不止 CLI）

**仓库**：https://github.com/docling-project/docling ｜ **许可**：**代码 MIT**，模型各自许可（README 原文："For individual model usage, please refer to the model licenses"）[B] ｜ **版本**：2.158.0 [A] ｜ **治理**：LF AI & Data 基金会项目 [B]

```bash
pip install docling                       # Python 3.10+（2.70.0 起不再支持 3.9）
docling report.pdf                        # 默认输出 Markdown 到当前目录
docling report.pdf --to md --output /tmp/
docling report.pdf --to json --output /tmp/      # DoclingDocument JSON（无损）
docling report.pdf --to json --to md --no-ocr
docling ./input/dir --from pdf --from docx --to md --to json --output ./scratch
docling ./input/dir --output ./scratch --abort-on-error
```
[B] README + 官方 CLI 参考（`--from` / `--to` / `--output` / `--output-file` / `--pipeline standard|vlm` / `--vlm-model` / `--image-export-mode placeholder|embedded|referenced`）

**`--from` 取值**：`docx | pptx | html | image | pdf | asciidoc | md | csv | xlsx | xml_uspto | xml_jats | json_docling`
**`--to` 取值**：`md | json | html | html_split_page | text | doctags`

### 4.1 接入形态有三档（这是它比其他候选更有价值的地方）

| 档 | 形态 | 适用 | 依据 |
|---|---|---|---|
| 简单 | **CLI 子进程**，`--to json --output <dir>` | V1 首选：一次调用、产物落盘、无状态 | [B] |
| 服务 | **docling-serve**（HTTP API） | 长文档、批量、需要队列/并发时 | [B] README 明列 |
| Agent | **MCP server** | 将来让外部 Agent 直接调文档能力 | [B] README 明列 |

**架构含义** [D]：文档模块**不需要**我们自建 worker。V1 用 CLI（零常驻进程），碰到"一次 50 个 PDF"再切 docling-serve，接口形状不变（都是"文件进、JSON 出"）。

### 4.2 两个真实风险

1. **发布节奏极快**：本机索引可见 2.100 → 2.158 之间几十个版本 [A]。→ 必须**锁精确版本**（`docling==2.158.0`），并把"升级"做成显式动作 + 回归夹具。
2. **首次运行要下模型权重**：README 强调本地/离线能力，但权重需先获取；体积不小 [B/D]。→ 适配器必须**先探测权重是否就绪**，否则 ERROR 文案会变成"跑不动"而不是"缺模型"。

---

## 5. Playwright MCP：浏览器能力

**仓库**：https://github.com/microsoft/playwright-mcp ｜ **许可**：**Apache-2.0**（`npm view @playwright/mcp license` 实际返回）[A] ｜ **版本**：`0.0.87`，`engines.node >= 20` [A]

```bash
# stdio（默认，MCP 客户端拉起）
npx @playwright/mcp@latest

# HTTP 传输（长驻，UI/多客户端共享）
npx @playwright/mcp@latest --port 8931
# 客户端连 http://localhost:8931/mcp

# 常用组合
npx @playwright/mcp@latest --isolated --storage-state=path/to/storage.json
npx @playwright/mcp@latest --headless --browser chromium --output-dir ./artifacts
```
[B] README

| 项 | 事实 | 等级 |
|---|---|---|
| 核心机制 | 用 **Playwright 的无障碍树快照**（`browser_snapshot`），不是像素输入；官方称 `snapshot` 优于 screenshot | [B] |
| 工具数量 | 默认核心约 24 个（`browser_navigate`/`click`/`type`/`fill_form`/`snapshot`/`take_screenshot`/`evaluate`/`network_requests`…）；`--caps` 可开 config/network/storage/devtools/vision/pdf/testing 组 | [B] |
| 产物落盘 | `--output-dir` 自动命名截图/PDF/视频；`--output-max-size` 控制清理 | [B] |
| 会话持久化 | 默认 profile 在 `%USERPROFILE%\AppData\Local\ms-playwright\mcp-{channel}-{workspace-hash}`；并发需 `--isolated` 或不同 `--user-data-dir` | [B] |
| 安全声明 | 官方原文：**"Playwright MCP is not a security boundary."** | [B] |
| 版本成熟度 | `0.0.87`——**0.0.x**，无稳定性承诺 | [A] |

**接入判断** [D]：它是"给 Agent 用的浏览器"，而不是"给我们脚本用的浏览器库"。两种接法：

- **A：MCP 客户端接它**（推荐 V1）——内核零新增 Python 依赖，只需自写 stdio JSON-RPC 客户端（本轮已实测可行，见 §6）；工具语义天然是 `Result.rows`。
- **B：直接用 Playwright Python 库**——需要 `playwright` + 浏览器二进制，属重依赖，且要自建工具抽象。

选 A 的理由不只是依赖：A 的输出（无障碍树 + 动作日志 + 截图）**天然可当证据**；B 要自己造这套。

---

## 6. 协议层实测：零依赖 MCP 客户端可行（[A]，本轮唯一真跑的实验）

**目的**：如果"内核零依赖 + MCP 客户端"不可行，浏览器模块就得改成 Python 重依赖，架构结论完全不同。所以必须实测。

**方法**：在临时目录写一个 ~20 行 Python mock MCP server（stdin/stdout 逐行 JSON-RPC），再写 ~50 行纯标准库客户端（`subprocess` + 后台线程读 stdout + 按 `id` 匹配响应），跑完整握手。

**实测结果**：

```
initialize -> {"name": "mock", "version": "0.0.1"} in 0.440s
tools/list -> ['browser_snapshot']
tools/call -> [{'type': 'text', 'text': 'ok'}]
OK: stdlib-only MCP client works; lines= 3
```

**结论**：**MCP stdio 客户端用标准库就能实现**（`initialize` → `notifications/initialized` → `tools/list` → `tools/call`），核心约 60 行，无第三方依赖 [A]。
**边界**：这只证明**协议层可行**，未证明与真实 `@playwright/mcp` 的兼容性（未安装、未跑真服务）[H]。

---

## 7. DuckDB / diff-cover / Aider / 编排层

### 7.1 DuckDB（数据分析主引擎）

```bash
duckdb -c "SELECT * FROM read_csv_auto('sales.csv') LIMIT 5"        # 一次性查询
duckdb :memory: -json -c "SELECT count(*) AS n FROM 'x.parquet'"    # JSON 输出
duckdb -f analysis.sql                                              # 跑脚本
```
`-c` / `-f` / `-json` / `-jsonlines` / `-csv` / `-markdown` / `-header` / `-bail` / `-nofollow` [B] duckdb.org CLI arguments

**价值** [D]：单二进制、零服务、`-json` 直接给结构化结果——是"数据模块"最短路径。**坑**：它同时提供 Python 库，容易让人误以为要装进内核；正确姿势是**只用二进制 CLI**，把 SQL 当输入、JSON 当输出。

### 7.2 diff-cover（变更覆盖率）

```bash
diff-cover coverage.xml --compare-branch=origin/main
diff-cover coverage.xml --compare-branch=origin/main --json-report diff-cover.json
```
[B] 官方 README（`--compare-branch`、`--json-report`）

**唯一价值**：把"覆盖率"从全项目收敛到"本次改动的行"——这正是变更级验证要的数字，自研成本高、收益明确。**前提**：先有 `coverage.xml`（`coverage run --source=. -m pytest` + `coverage xml`）。

### 7.3 Aider（代码生成/修改，谨慎）

Aider 是**会改文件**的工具，这与"只读审查"是两种风险等级。它确实有非交互用法（`--message` 单次执行、`--yes` 免确认、`--no-auto-commits`），但：

- 本机 `pip index versions aider-chat` 只返回到 **0.16.0**，与公开版本线不一致，**疑为镜像滞后** [A]→[H]；
- 它默认会写工作区，**必须在 `git worktree` 副本里跑**，且快照要在跑前跑后各采一次 [D]。

**结论**：进"候选插件"，不进首批（见决策 D-07）。

### 7.4 编排层：Temporal / LangGraph / 自研状态机

| 方案 | 事实 | V1 结论 |
|---|---|---|
| Temporal | MIT，但需 **服务端 + 数据库 + worker** 三件套 [B] | 不做。引入即等于给本地优先产品加运维面 [D] |
| LangGraph | MIT，状态图 + checkpoint + interrupt 模型成熟 [B] | 不引依赖，**借状态模型**（与既有 Task 状态机同构）[D] |
| Airflow/Dagster/Argo | 面向数据平台/K8s [B] | 不做 |
| **自研最小状态机** | 任务状态 ≤6 个、事件追加写、单机 | **V1 采用**，代码量级几百行 [D] |

---

## 8. "今天接入"调用契约表（编码时照这张表写适配器）

| 模块 | 入口命令 | 关键入参 | 产物 | 成功判定 |
|---|---|---|---|---|
| `review.pr_agent` | `pr-agent --pr_url <x> review`（配置 `git_provider=local`、`publish_output=false`） | LLM key、仓库路径/PR/Diff、`extra_instructions` | 审查 JSON（Action 模式）或 stdout 文本 | exit 0 且含 findings 结构；否则 SKIPPED/ERROR |
| `docs.markitdown` | `markitdown <file> -o <out.md>` | 单文件路径 | `.md` | exit 0 且输出非空 |
| `docs.docling` | `docling <file> --to json --output <dir>` | 文件/目录、`--from`、可选 `--pipeline vlm` | `*.json`（DoclingDocument）+ `*.md` | exit 0 且 JSON 可解析 |
| `browser.playwright_mcp` | `npx @playwright/mcp@latest --headless --output-dir <dir>` | 目标 URL / 步骤脚本 | 无障碍树快照、截图、console、网络请求 | 会话结束 + 产物落盘 |
| `analysis.duckdb` | `duckdb :memory: -json -c "<sql>"` | SQL、数据文件路径 | 一行 JSON | exit 0 且 JSON 可解析 |
| `verify.tests`（内核） | `pytest -q --junit-xml=<path>` | 测试目录、超时 | JUnit XML | 解析成功 + 计数一致 |
| `verify.coverage`（内核） | `coverage xml` → `diff-cover coverage.xml --compare-branch=<ref> --json-report <p>` | 覆盖率 XML、比较分支 | JSON 行覆盖率 | 报告可解析 |

---

## 9. 未验证清单（编码前必须补）

| # | 未验证项 | 影响 | 补验方式 |
|---|---|---|---|
| U-1 | PR-Agent `git_provider=local` / `plain-diff` 的**确切入参**（`--pr_url` 填本地路径？还是另需参数） | 决定能否脱离 GitHub | 装 1 个隔离 venv，对本地仓库跑一次 |
| U-2 | MarkItDown 许可证原文（README 无 LICENSE 章节） | 分发合规 | 读仓库 `LICENSE` 并存快照 |
| U-3 | Docling 首次运行模型下载体积与耗时（Windows/CPU） | 首启体验、离线可用性 | 装一次、量一次 |
| U-4 | Playwright MCP 与真实内核客户端的兼容（`0.0.87` 协议版本） | 浏览器模块能否落地 | 起真服务 + 跑 §6 客户端 |
| U-5 | PR-Agent 在 Windows 上的路径/编码问题 | 平台支持 | 同上 U-1 |
| U-6 | diff-cover 与 `origin/main` 不存在时的行为（无远端仓库） | 本地仓库场景 | 本地仓库实测 |
| U-7 | aider-chat 真实最新版本（索引疑滞后） | 版本锁定 | `pip download --no-deps` 或官网核对 |

---

## 10. 对上一轮文档的更正（三处，必须记录）

| # | 上一版说法 | 实际 | 依据 |
|---|---|---|---|
| C-1 | PR-Agent 能力为"审查/描述/改进" | `improve` 自 v0.50.0 起并入 `review` | [B] README |
| C-2 | PR-Agent 需 PR URL 才能用 | 支持 `git_provider=local` 与 `plain-diff` | [B] 官方文档 |
| C-3 | Docling 仅"CLI + 库 + 可选服务" | 明确提供 **docling-serve** 与 **MCP server** 两条常驻形态 | [B] README |
| C-4 | 生态地图中部分 star 数（如 MarkItDown "~198k"） | **数量级明显失真，不可引用**；本站未复核实星数，一律不写具体数字 | [D] 常识性核验 |

> C-4 是纪律问题：**star 数不是事实核验对象**，写进文档只会污染判断。此后所有文档不再引用 star 数，只写"活跃/中等/低"与维护主体。

---

## 11. 与 OpenProof 现有代码的关系

| 现有资产 | 本轮结论 |
|---|---|
| `openproof/`（16 个模块，零依赖，Python ≥3.9） | 不动。它是 `verify` 的内核基础 |
| `.deps/`（pytest 9.2.0 / ruff 0.17.6 / bandit 1.9.4） | 已具备"外部工具探测 + 缺失即 SKIPPED"的模式，**适配器直接复用这套探测逻辑** |
| `.tools/`（gitleaks.exe / osv-scanner.exe） | 同理，二进制型外部工具已有先例 |
| `openproof-report.json` / `.md` | 现有输出形状可继续作为 `Result` 的落地格式，不必推翻 |

**一句话**：适配器层不是从零开始——项目里已经有"发现外部工具、缺失则 SKIPPED、结果归一化"的成熟骨架，新模块要做的是**把 CLI 换成 JSON 契约**，而不是重建执行层。
