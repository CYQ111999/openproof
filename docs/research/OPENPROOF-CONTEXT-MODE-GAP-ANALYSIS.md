# OpenProof × Context Mode 差距分析与改进路线

> 日期：2026-12-13；配套报告：`CONTEXT-MODE-STUDY.md`
> 原则：以 OpenProof 真实源码/文档为准；不重复已有功能；不改 CLI 契约、不换许可证、不加付费依赖；零费用优先。
> 标记：[A] 源码/文件确认；[C] 分析推断。

---

## 1. OpenProof 现状（本地实测）

| 能力 | 状态 | 证据 |
|---|---|---|
| 五类检查（git/secrets/static/deps/tests） | 已有 | `openproof/scanner.py`、16 模块 [A] |
| 敏感信息检测（内置正则 + gitleaks 映射） | 已有 | `secrets_scanner.py` [A] |
| 风险评级 + 报告（Markdown/JSON） | 已有；JSON `schema_version=1.0`，字段稳定 | `risk_engine.py`、`report_generator.py`、实测报告 [A] |
| CI 门禁退出码 0–5 + `--fail-on` | 已有，39 专项测试 | `exit_codes.py` [A] |
| Baseline 精确认可 + 冲突 fail-closed | 已有，专项安全测试 | `baseline.py` [A] |
| 路径脱敏 + 原子写入 | 已有 | `privacy.py`、`report_io.py` [A] |
| 双语 README 20 节 + 用户指南 16×2 + launch 材料 | 已有 | 实际文件 [A] |
| 测试 265 unittest / 262 pytest | 已有（审计记录） | `docs/RELEASE-0.1.0rc1/TEST-RESULTS.md` [A] |
| 本机 doctor 自检命令 | **无** | CLI 只有 `scan` [A] |
| 可复跑公开基准脚本 | **无** | 无 `bench/` 目录 [A] |
| `.github/workflows/` 真实 CI | **无** | 目录不存在（上一轮审计发现）[A] |
| MCP Server / Agent 插件 | **无** | 无相关源码 [A] |
| 真实演示 GIF/视频 | **无** | `docs/launch/demo.sh` 为终端脚本 [A] |

---

## 2. 差距清单（相对 Context Mode）

| 差距 | 严重度 | 是否值得补 | 理由 |
|---|---|---|---|
| 首页缺一句话/Hero/证据链接 | 中 | 高 | 陌生开发者 10 秒理解，成本近零 |
| 数字未逐项附复跑命令/commit | 中 | 高 | 直接套用 CM 的"证据化"方法 |
| 无 doctor 自检 | 中 | 高 | 可复用现有 check 状态，纯 Python 新增命令 |
| 无可复跑基准 | 中 | 高 | 现有测试可改为基准；不卡门禁 |
| 无真实 CI workflow | 高（阻断方案 B） | 高 | 已单独列为发布方案 B |
| 多平台未验证 | 中 | 中（P1） | 需 GitHub Actions 真实跑，非本地可闭环 |
| 无 MCP / Agent hooks | 低（定位不同） | 低/暂缓 | 见第 4 节差异化 |
| 无插件生态 | 低 | 暂缓 | 与定位无关 |
| 无采用数据自动化 | 低 | 暂缓 | 项目未发布，无数据可统计 |

---

## 3. P0–P3 改进路线

每项：解决什么 / 用户需求 / 对应 CM 设计 / OpenProof 基础 / 修改文件 / 难度 / 测试 / 风险 / 依赖 / 费用 / 是否值得。

### P0：低成本、高价值

**P0-1 README 首屏重构（一句话 + 能力表 + 证据链接）**
- 解决：陌生开发者无法 10 秒理解 OpenProof 是什么、和已有工具区别。
- 用户需要：快速判断"这工具是否为我所用"。
- CM 对应：README L3 一句话 + Hero 图 + Contents。
- 基础：README 已有 20 节双语内容，只是缺浓缩层。
- 文件：`README.md`（顶部中英各加一段 + 表）。
- 难度：低。测试：链接/锚点检查（现有 205 链接脚本）。风险：与正文重复；无。依赖/费用：无/0。
- 值得：**是**。

**P0-2 数字证据化（每个宣称附来源/复跑命令）**
- 解决："265 tests OK""99% 检出"类数字无出处，易被质疑。
- 用户需要：可自行验证的承诺。
- CM 对应：README 每数字带 commit/哈希/复跑命令。
- 基础：`docs/RELEASE-0.1.0rc1/TEST-RESULTS.md` 已有命令与日期；dist 哈希已记录。
- 文件：`README.md` §Verification 段；新增 `docs/research/REPRO-BENCH.md`（或并入 gap 文档附录）。
- 难度：低。测试：命令逐条实跑一次。风险：数字陈旧（加日期标注即可）。依赖/费用：无/0。
- 值得：**是**。

**P0-3 `doctor` 自检子命令（本机环境诊断）**
- 解决：用户不知道某检查为何 SKIPPED、缺哪个外部工具、报告为何写失败。
- 用户需要：一键知道"安装是否完整、哪些检查会跑"。
- CM 对应：`ctx_doctor` D1–D11 + fix command。
- 基础：`utils.py` 已有工具发现；check 状态已在 result 中；无需新依赖。
- 文件：新增 `openproof/doctor.py`；`cli.py` 加子命令；`tests/test_doctor.py`；用户指南 §14 troubleshooting + 11 CLI reference 双语。
- 难度：中低（不改 scan 契约）。测试：无工具/有工具/权限失败三态。风险：与 scan 输出语义混淆——明确 doctor 只读、不写报告、返回 0/2。依赖/费用：需现有可选工具（可选）/0。
- 值得：**是**（P0 中最有产品价值的一项）。

**P0-4 可复跑公开基准脚本（不卡门禁）**
- 解决：无数据证明工具在假密钥样例上的真实行为与耗时。
- 用户需要：判断"检出率/性能"是否可信。
- CM 对应：`bench/run.mjs` 66 场景 + 输入哈希 + 复跑命令。
- 基础：`tests/` 与 `fixtures/` 已有合成密钥样例； scanner 可直接调用。
- 文件：新增 `bench/`（脚本 + README + results 模板）；README 链接。
- 难度：中低。测试：脚本自身在干净环境跑通。风险：被误读为"安全检测准确率"——必须写明"样例检出演示，非真实检出率"。依赖/费用：无/0。
- 值得：**是**。

**P0-5 安装体验与错误诊断优化**
- 解决：离线 sdist 安装需 `--no-build-isolation` 的说明埋在审计档案；wheel 名带 rc1 需手动改名。
- 用户需要：复制即用的命令。
- CM 对应：每个 Agent 的 install/update/check/remove 四联块。
- 基础：用户指南 `01-installation` 双语已有内容。
- 文件：`docs/user-guide/{en,zh}/01-installation.md`、README §6。
- 难度：低。测试：干净 venv 实跑命令。风险：无。依赖/费用：无/0。
- 值得：**是**。

### P1：中期能力建设

**P1-1 真实 GitHub Actions CI（无 workflow 文件是当前硬缺口）**
- 解决：公开仓库代码无在线验证；发布方案 B 被阻断。
- CM 对应：3OS×2Node 矩阵 CI。
- 基础：README §14 已有 workflow 静态示例（捕获 0–5 退出码）。
- 文件：新增 `.github/workflows/ci.yml`；修正 README 示例的"全仓扫描命中文档合成 key 退出 1"问题（用 `--base` diff 模式或 `scan openproof` 包级扫描）。
- 难度：中。测试：首次真实 push 后观察。风险：Linux/CRLF 未验证、无 `.gitattributes`；先 diff 模式规避。依赖/费用：GitHub Actions 免费额度/0。
- 值得：**是**，但按用户授权单独执行（发布方案 B）。

**P1-2 多平台自动化测试**
- GNU/Linux + macOS + Python 3.9/3.12 矩阵；验证路径脱敏与 `splitlines()` 行哈希。
- 文件：CI matrix；`KNOWN-LIMITATIONS.md` 随结果更新。难度：中。费用：0（公开仓免费）。值得：**是**（需真实 CI 后）。

**P1-3 更完整的诊断报告**
- doctor 输出增加"覆盖度/跳过的检查/外部工具版本"结构化字段（JSON）。
- 依赖：P0-3。难度：中。值得：是。

**P1-4 自动化发布验证**
- Release 前自动跑 wheel/sdist 干净 venv 安装 + 哈希核对。
- CM 对应：`release-staging-smoke` 等 live local case。
- 难度：中。值得：是（发布方案 C/D 前置）。

**P1-5 多语言扫描能力扩展**
- 静态分析现支持 Python/Go/JS/TS；扩 Rust/Java 需可选工具，不引入强制依赖。
- 难度：中高。风险：范围蔓延。值得：**仅在有用户需求时**；当前 P1 末尾。

### P2：长期产品方向

**P2-1 MCP Server（谨慎评估）**
- 解决：让 AI Agent 直接调用 OpenProof 验证并读回 JSON。
- CM 对应：MCP + ctx_* 工具。
- 基础：JSON 报告 + 稳定退出码已经是"机器可读接口"的最小形态。
- 文件：新 `openproof/mcp_server.py`；依赖 `mcp` SDK（**打破零运行时依赖**）。
- 难度：高。风险：引入依赖、扩大攻击面、偏离"本地 CLI 可复核"定位。
- 值得：**暂缓**。先靠 `--format json` + 退出码满足机器可读（见第 4 节）。

**P2-2 AI Agent Hooks / 自动修复后二次验证**
- 解决：Agent 生成代码→OpenProof 检查→Agent 修复→再验证闭环。
- CM 对应：PreToolUse/PostToolUse hooks。
- 基础：scan 可重复调用；退出码可判成败。
- 难度：高；风险：从"验证器"变成"自动 fixer"会失去独立可复核性。
- 值得：**只做二次验证脚本示例，不做 hook 自动拦截**（见第 4 节）。

**P2-3 多 Agent 适配 / IDE 集成**
- 仅当真实用户提出；当前无插件宿主需求。值得：暂缓。

**P2-4 完整变更审计工作流**
- 结合 baseline + Git Diff + 报告历史，形成"每次提交的可信证据链"。
- 值得：长期方向，符合定位。

### P3：暂不建议开发

| 项 | 为什么不 |
|---|---|
| 改 TypeScript/Node | 破坏零依赖 Python 核心卖点，与定位无关 |
| 换 ELv2 等 source-available 许可 | 已承诺 Apache-2.0，无托管商业计划 |
| 付费 Gateway / 订阅 | 用户明确零费用优先 |
| 禁用 PR、只收 issue | OpenProof 需欢迎外部贡献 |
| 复制 ctx_* 9 工具全集 | 需求不同，徒增维护 |
| hook 自动拦截/改写 Agent 调用 | 与"只读、可复核"边界冲突 |
| token 节省百分比宣传 | OpenProof 无 token 主张，易不实 |
| 大规模 Discord/社区运营投入 | 项目未发布，无用户基础 |

---

## 4. 差异化定位：与 Context Mode 在同一工作流配合

### 4.1 两者互补
Context Mode 解决**上下文效率**；OpenProof 解决**生成代码的可信验证**。可串行：
```
Agent 生成代码 → OpenProof scan（JSON + 退出码）
→ Agent 读 JSON 修复 → OpenProof 再 scan → 最终审计报告
```

### 4.2 机器可读稳定接口
- **已有**：`--format json --no-report` + `schema_version=1.0` + 稳定退出码 0–5。足够 Agent 判断"是否有阻断发现"。
- **必要改进**：不新增 MCP；只需在用户指南明确"Agent 应如何读 JSON 的哪个字段判断放行/修复"（P0-2 附带）。
- **结论**：**不必增加 MCP**。MCP 会引入强制依赖，破坏零依赖；JSON+退出码已满足最小机器接口 [C]。

### 4.3 自动修复后的二次验证
- **建议**：提供"二次验证示例脚本/工作流"（Agent 修完再跑同一命令，比较退出码），但不内置自动 fix。
- **理由**：保持 OpenProof 只读、独立、可审计；不替 Agent 决定修复内容。

### 4.4 不变成泛化 AI Code Review 工具
- 守住边界：只做 5 类检查 + 风险评级 + 证据报告；不做语义审查、风格建议、自动改码、AI 打分。
- README 与 ROADMAP 已声明边界；新增功能须过"是否产生可复核证据"测试 [C]。

### 4.5 保持独立可复核
- 所有输出可由任何人用现有命令复现（输入哈希/命令/日期/版本）。
- 报告写入原子、baseline 指纹非签名、SKIPPED≠PASS 等原则不变。

---

## 5. 公开宣传方案（基于实际功能与证据）

> 禁止虚构用户/下载量/Stars/性能提升/检出准确率。以下文案只用已实现并可验证的事实。

### 5.1 一句话定位
- 英文：**"OpenProof — a local-first verification layer for AI-generated code. Runs real checks, records what actually ran, and gives CI a stable exit code."**
- 中文：**「OpenProof——面向 AI 生成代码的本地可信验证层：运行真实检查、如实记录哪些检查跑过、给 CI 一个稳定的退出码。」**

### 5.2 README 首页展示方案
- 首屏：一句话 + 纯标准库/零运行时依赖/本地优先徽章（自建 badge 文案，不伪造下载量）。
- 能力表：五类检查 + Baseline + 隐私 + 报告 + 退出码（一行一能力）。
- 三步快速开始：安装 → 放入合成 key 样例扫描 → 读 JSON/Markdown。
- "证据"区：测试命令 + 日期 + 版本 + 链接到 `TEST-RESULTS.md`（P0-2）。
- "未验证"区：直链 `KNOWN-LIMITATIONS.md`（不隐藏）。

### 5.3 三个最有说服力的真实演示案例（均可本地复跑）
1. **阻断演示**：写入合成 AWS key → `openproof scan . --fail-on critical` → 退出 1 / CRITICAL / 报告写出（上一轮已实跑）。
2. **baseline 演示**：同一假 key 精确入 baseline → 退出 0，`acknowledged_findings` 保留原严重级别；改动一行 → 退出 1（现有测试可复现）。
3. **CI 门禁演示**：`--fail-on high` + `--fail-on-incomplete` 让 SKIPPED 变退出码 4，展示"不把跳过当通过"（`test_exit_codes.py` 可复现）。
- 每个案例附：命令、预期退出码、预期输出片段、合成 key 由两部分拼接（README 已有此做法）。

### 5.4 可重复运行的安全测试基准（P0-4）
- 脚本 `bench/run.py`：对固定合成样例集跑 scan，记录退出码/严重级别/耗时/输入 SHA-256。
- 规则明确：这是"样例检出演示"，**不是**真实检出率或安全准确率。
- 输出 JSON + Markdown，附运行命令与版本；不卡 CI 门禁。

### 5.5 GIF/视频演示脚本
- 60–90 秒终端录制：安装 → 放假 key → 扫描（退出 1）→ 展示 JSON 截图 → 读 baseline 后重扫（退出 0）→ 改一行再扫（退出 1）。
- 每步打字幕：命令 / 退出码 / 严重级别；不加速、不剪掉失败输出。
- 工具：任意终端录屏（如 asciinema 若可用；零费用开源工具优先）。

### 5.6 GitHub Topics 建议（≤20，基于真实能力）
`security`, `static-analysis`, `secret-detection`, `dependency-audit`, `ai-generated-code`, `local-first`, `ci-gate`, `python`, `code-quality`, `security-tools`, `supply-chain`, `baseline`, `offline`, `zero-dependency`, `git-diff`, `json-report`, `cli`, `privacy`, `code-trust`, `verification`

### 5.7 Hacker News 发布思路
- 标题用事实：**"OpenProof — a zero-dependency local verifier for AI-generated code (exit codes 0–5 for CI)"**
- 正文首段：定位 + 一句话价值 + "show HN"；链接公开仓库（授权后）。
- 附真实基准/演示链接（P0-4/5.5）与 Known Limitations（主动透明）。
- 不写 stars/downloads/users；回答质疑用可复跑命令。

### 5.8 Reddit 开发者社区宣传思路
- 目标：r/Python、r/DevOps、r/programming、r/opensource（按各版规则发）。
- 角度：不是"AI 安全万能"，而是"我做了个本地 CLI，把工具真实跑过什么写进报告，SKIPPED 不算通过"。
- 附 quickstart 与局限性；避免自我推销式夸张。

### 5.9 英文宣传文案（草稿）
> AI writes code fast. OpenProof checks it locally before you trust it. One command runs real secret/static/dependency/test checks, writes Markdown + JSON evidence, and returns a documented exit code (0–5) your CI can act on. Zero runtime dependencies; paths redacted by default; skipped checks never count as a pass. 0.1.0rc1 — verified on Windows 11 + CPython 3.13, with other platforms explicitly not yet validated.

### 5.10 中文宣传文案（草稿）
> AI 写代码很快，但在信任之前需要验证。OpenProof 用一条命令在本地运行真实的密钥/静态/依赖/测试检查，输出 Markdown + JSON 证据，并给 CI 一个明确的退出码（0–5）。零运行时依赖、默认脱敏路径、跳过的检查绝不算通过。0.1.0rc1——目前仅在 Windows 11 + CPython 3.13 实测，其他平台明确标注未验证。

---

## 6. 验收标准（每项改进的"完成"定义）

| 项 | 验收 |
|---|---|
| P0-1 | 首页一句话 + 能力表 + 证据链接；205 链接 0 断链 |
| P0-2 | 每个数字附命令/日期/版本/来源；抽查 3 条可复跑 |
| P0-3 | `doctor` 在缺工具/有工具/权限失败三态返回正确；不改 scan 退出码；双语文档更新 |
| P0-4 | `bench/run.py` 干净环境跑通；输出含输入哈希；文案写明非检出率 |
| P0-5 | 复制安装命令到干净 venv 成功；错误有明确修复提示 |
| P1-1 | GitHub Actions 首次真实运行通过；退出码捕获正确；无 workflow 缺口 |
| P1-2 | 至少 Linux + 一个 Python 3.x 额外版本跑通；更新限制清单 |
| P1-3 | doctor JSON 含覆盖度/跳过项；测试覆盖 |
| P1-4 | Release 前自动装 wheel/sdist + 哈希核对通过 |
| P2-1 | 若决定做：零依赖不被破坏、威胁模型评审通过；否则保持不做 |

---

## 7. 优先级汇总（给决策者）

- **立即值得做（P0）**：首页重构、数字证据化、doctor、基准脚本、安装体验。
- **授权后做（P1）**：真实 CI、多平台、诊断 JSON、发布验证。
- **暂缓（P2）**：MCP、hooks 闭环、Agent 插件、IDE 集成。
- **不做（P3）**：换栈/换许可证/付费/禁 PR/复制 ctx_*/自动拦截/token 夸张。

本轮仅研究 + 创建这两份文档；**未修改任何核心代码、CLI 契约、许可证或外部状态**。等待审核。
