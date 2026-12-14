# 变更级可信验证：架构独立审查报告（进入开发前的门禁审查）

- 文档类型：架构审查（对已有设计稿的独立、严格、工程化复核）
- 建立日期：2026-12-13（GMT+8）
- 审查对象：`docs/architecture/CHANGE-LEVEL-VERIFICATION-DESIGN.md`、`docs/research/CHANGE-LEVEL-VERIFICATION-REUSE-RESEARCH.md`、`docs/research/PHASE4-STRATEGIC-REVIEW-AND-WORKBENCH-DECISION.md`
- 审查依据：OpenProof 实际源码（非仅设计文档），逐文件直读，见 §2.3
- 证据等级：**[A]** 实际源码/真实运行结果/实验数据直接证明；**[B]** 官方文档/权威资料；**[D]** 推断/假设/尚未验证
- 红线：本轮为只读审查。未修改任何 OpenProof 核心源码、LICENSE、打包配置、发布产物；未建仓/Push/Tag/Release；未发布 PyPI；未上传数据；未修改任何开源项目；未删除项目数据；未进入正式编码。

---

## 1. 审查范围与方法

### 1.1 目标

判断"变更级可信验证"设计稿是否具备进入正式开发的条件。不是重做研究，不是立刻编码，而是回答：**当前架构能否进入正式开发？有无必须先改的 P0 问题？哪些放 V1.1 / 未来？哪些保留 / 推翻？**

### 1.2 方法

1. **文档基线**：通读三份设计/战略文档，提取技术路线、数据结构、四态语义、复用决策、A1–A8 验收标准。
2. **源码对照**（核心方法）：逐文件直读 OpenProof 现有源码，核对每一条"设计假设"在当前系统中是否真实存在、是否存在契约冲突。凡设计稿声称而源码不支持的，明确标注为"待实现"或"需调整"，不写成"已具备"。
3. **风险分析**：对任务书列出的 7 类操纵风险 + 6 类具体风险逐项给出"风险描述 / 攻击方式 / 当前能否防御 / 需补充措施 / 验收方法"。
4. **验收复核**：重新审查 A1–A8 的可自动执行性、输入、预期、判定、可复现性、可绕过性。
5. **一次受控实验尝试**：试图在不污染项目的前提下复现"超时后子进程残留"风险；该实验因派生后台进程被安全策略拦截，**未获得有效结果**，如实记录为未验证（见 §7.3 及文末局限声明），不虚构结论。

### 1.3 重要基线事实 [A]

设计稿是**尚未编码的设计稿**（其自身第 6 行、各章反复声明）。因此"源码当前不具备某能力"本身不是缺陷——它是待实现工作。审查真正关注的是三类问题：
- **(i) 契约冲突**：设计意图与现有公开契约（5 值状态、GATE_KEYS、exit code、schema 1.0）直接矛盾；
- **(ii) 设计自洽性缺陷**：设计稿内部含未定义符号、二义判定、无法自动化的验收项；
- **(iii) 安全性/可信性的实质性缺口**：即使按设计实现仍无法防御的操纵路径。

---

## 2. 现有架构总结（以源码为准）

### 2.1 已存在的相关模块 [A]

| 模块 | 源码 | 现状能力 |
|---|---|---|
| 数据模型 | `openproof/models.py` | `CheckStatus`/`Severity`/`Finding`/`CheckResult`/`ScanResult`/schema 1.0；`Finding.evidence`、`CheckResult.metrics` 为自由字典 |
| Git 分析 | `openproof/git_analyzer.py` | 只读 `-z` porcelain status + `diff --name-status base...HEAD`，含 base ref 校验（拒绝 `-` 开头）、500 文件截断、二进制/超大排除 |
| 测试执行 | `openproof/test_runner.py` | 固定 allowlist 命令、npm 生命周期钩子/.npmrc 防护 pytest 退出码细分（5=SKIPPED,2/3/4=ERROR）、输出脱敏、硬超时 180s |
| 底层执行 | `openproof/utils.py` | `subprocess.run(args, cwd, timeout, env)`，无 shell，输出上限 2MB，密钥脱敏 |
| 退出码门禁 | `openproof/exit_codes.py` | 6 个公开退出码；ERROR→4；SKIPPED 非 PASS；`GATE_KEYS=("secrets","static","dependencies","tests")` |
| 风险引擎 | `openproof/risk_engine.py` | `EXECUTED=(PASS,WARNING,FAIL)`；SKIPPED/ERROR 计为未执行、降低覆盖 |
| 报告落盘 | `openproof/report_io.py`/`report_generator.py` | stage→fsync→atomic replace→rollback；13 节 Markdown + JSON；仅两个报告文件 |
| 隐私层 | `openproof/privacy.py` | 递归脱敏所有字符串字段（路径/密钥），默认开启 |
| CLI | `openproof/cli.py` | 单一 `scan` 子命令：`--base/--format/--output/--fail-on/--fail-on-incomplete/--no-baseline/--include-path` |
| 编排 | `openproof/scanner.py` | `run_scan`：git→secrets→static→deps→tests→risk；无变更时回退全项目扫描 |
| 测试体系 | `tests/` 20 个测试文件 | unittest + pytest 均可；含 `test_test_runner_status.py`、`test_gitdiff_e2e.py` 等 |
| 依赖 | `pyproject.toml` | 核心 `dependencies=[]`（零运行时依赖）；dev 可选 pytest/ruff/build |

### 2.2 设计稿计划新增的模块（尚未编码）[A]

Git Change Detector、File Classifier、Test Impact Analyzer、Test Weakening Detector、Independent Test Runner、Coverage Analyzer、Verification Aggregator、Evidence Generator，输出为新增 check key（`change_verification`/`tests_integrity`/`tests_execution`/`coverage_scope`）。

### 2.3 本轮实际阅读的源码文件清单 [A]

`models.py`、`test_runner.py`、`utils.py`、`git_analyzer.py`、`exit_codes.py`、`cli.py`、`scanner.py`（run_scan 与 discovery 段）、`report_io.py`、`report_generator.py`、`privacy.py`、`risk_engine.py`（关键行）、`pyproject.toml`、`docs/schema.md`。未阅读但与本模块无直接耦合的扫描器（`secrets_scanner.py`/`static_analyzer.py`/`dependency_scanner.py`/`baseline.py`）未逐行展开，其接口由 `scanner.py` 调用关系确认。

### 2.4 设计稿与源码的三处关键契约落差 [A]

| # | 设计稿表述 | 源码事实 | 属性 |
|---|---|---|---|
| G1 | 反复称"四态" | `CheckStatus` 实际 5 值：`PASS/WARNING/FAIL/SKIPPED/ERROR`（`models.py:22-29`；`schema.md:51`；CLI `STATUS_LABEL` 5 项）。设计稿 §2 注释虽承认 WARNING 存在，但全文（含 §6 四态对照、§8 验收）仍按四态叙述 | **契约冲突 P1** |
| G2 | "新增 check key 复用现有数据结构，不新增顶层字段" | `GATE_KEYS` 硬编码 4 项（`exit_codes.py:81`），`_print_progress` 硬编码 5 行（`cli.py:99`），`render_markdown` 的 sections/tools 表硬编码 4 项（`report_generator.py:149,163-168`）。新 key 即使写入 `result.checks` 也**默认不进门禁、不进终端进度、不进 Markdown 主表** | **集成缺口 P0** |
| G3 | "Independent Test Runner 在隔离临时环境执行""超时 killpg" | 现有 `utils._run` 用 `subprocess.run`，无 `start_new_session`/进程组；`test_runner.scan` 在 `str(root)`（用户真实工作树）执行；无 JUnit 解析。设计稿把这些写进 §5 流程，但依赖的底层能力**当前不存在** | **待实现 + 设计待明确 P0** |

---

## 3. 独立执行与可信性审查（任务一）

### 3.1 七项必答问题

**Q1 如何保证测试由 OpenProof 自己启动，而非采信 Agent 结果？**
- 现状 [A]：`test_runner.scan` 由 `scanner.run_scan` 直接调用，用固定 allowlist argv 经 `subprocess.run` 执行；设计稿明确"Agent 报告只作线索不作证据"。方向正确。
- 缺口 [A]：设计稿 §3.1 输入中**没有"Agent 自报结果"这个输入字段**，但设计稿 §8.4 的 A6 却要求检测"自报与实测矛盾"。无输入则 A6 不可实现。需在输入模型显式增加可选 `agent_claimed_report`（仅作比对线索，绝不进证据链）。

**Q2 如何避免 Agent 通过修改测试命令/配置/环境变量操纵结果？**
- 现状 [A]：`_safe_npm_test` 对 npm 命令做了生命周期钩子、`.npmrc`、危险词与严格 allowlist 防护（写得相当扎实）；但设计稿默认命令是 `python -m pytest -q --junitxml=<tmp>`。
- 缺口 [A]：设计稿允许 `test_command` 可配置（§3.1），却未定义**配置来源的信任链**。若 Agent 能写配置文件（如 pyproject 的 `[tool.openproof]`）或传入 CLI 参数，即可把命令替换成 `python -c "exit(0)"` 等恒真命令，直接骗过执行维度。这是**最高危操纵路径**，当前设计无防御。必须规定：验证用的 `test_command` 只能来自调用方**显式、带外**传入（如 CI 受保护配置 / 人工 CLI 参数），不得读取被扫描项目内的任何配置；且必须记录命令原文与哈希进证据。

**Q3 如何识别测试执行范围不完整？**
- 现状 [A]：`git_analyzer` 有 500 文件截断 + note，`scanner` 的 fallback 有 `scope_summary` 与 INCOMPLETE 标记——这是"文件发现范围"的透明化，可复用。
- 缺口 [A]：设计稿的 `ScopeSummary` 定义了 `dimensions_run/skipped/errored`，但未定义"pytest 只收集到部分测试""测试文件存在但无对应变更覆盖"的表达。范围不完整目前只在文件维度，未贯穿到执行维度。

**Q4 超时/异常退出/框架崩溃/JUnit 损坏如何处理？**
- 现状 [A]：`test_runner` 对 timeout/rc<0 返回 ERROR；pytest rc∈{2,3,4}→ERROR、rc=5→SKIPPED；输出末尾截断、密钥脱敏。基础扎实。
- 缺口 [A]：**当前完全不解析 JUnit**（全文无 `junitxml` 解析，`test_runner` 靠正则从文本数 passed/failed）。设计稿 §5 要求"JUnit 不存在/解析失败→ERROR"，这是待实现，且需定义"exit=0 但 JUnit 显示 failed"时以谁为准（应以 JUnit case 为准，见 §3.2 A6）。

**Q5 如何确保测试结果与实际 Git 变更对应？**
- 现状 [A]：`git_analyzer` 支持 `--base...HEAD` 与工作区状态；但 `_file_details` 的 numstat 用的是**当前工作树 diff**，可能与 `base...HEAD` 不一致；`GitChanges` **无 base_sha/head_sha 字段**（设计稿 `ChangeSet` 有，待实现）。
- 缺口 [A]：没有证据表明"被执行的测试"与"被判定为变更的代码"是同一份快照。若验证期间工作区变化，证据与代码脱节（见 Q7）。

**Q6 如何识别测试被删除/跳过/禁用/削弱？**
- 现状 [A]：源码**无 AST 测试削弱检测**能力；设计稿 §5 规划了 `ast.parse` + 顶层 `test_*` 配对 + 三种 pattern，复用决策基于 test-amnesty 源码研究 [A]。方向合理。
- 缺口 [D]：只覆盖顶层同步 `test_*`；类测试/async/重命名/跨文件 helper 无法检测（设计稿已声明，属已知边界，不算缺陷）。

**Q7 如何防止验证期间工作区被修改导致证据失配？**
- 现状 [A]：`test_runner` 在用户真实工作树 `cwd=str(root)` 执行测试；测试代码本身可写文件。验证前后**无工作区指纹校验**。
- 缺口 [A/P0]：设计稿 §1 风险清单明确列出"测试执行前后工作区发生变化"，但 §5 流程与 §3 边界**没有给出任何防护机制**。这是设计中最大的可信性空洞——Agent 可在测试运行时（甚至通过测试本身）修改源码/测试，使证据对应的是被篡改后的状态。必须补充（见 §7.2 与 §9 的 P0-1）。

### 3.2 六类具体风险防御矩阵

| 风险 | 攻击/失效方式 | 当前设计能否防御 | 需补充措施 | 自动化验收 |
|---|---|---|---|---|
| 执行前后工作区变化 | Agent 或测试进程在 run 中改写源码/测试 | **不能** [A/P0] | 执行前后对 base/head 取 tree hash + 工作区状态指纹，不一致→ERROR+incomplete | 新增 AT1：run 中篡改文件→断言 ERROR |
| 测试文件被改但未纳入审查 | 改测试后让 diff 只看源码白名单 | 部分 [A] | `tests_integrity` 对全部测试文件做 AST 对比，不受文件白名单限制；`scope_summary` 显式列出 examined/excluded | A2/A3 + B5 |
| 测试命令与预设不一致 | Agent 改配置/环境变量替换命令 | **不能** [A/P0] | 信任链：仅带外显式传入；禁读项目配置；命令原文+哈希入证据 | 新增 AT2：注入项目内配置→断言被忽略或 ERROR |
| 派生后台进程 | 测试 fork 常驻进程污染后续验证 | **不能保证** [A/P0/D] | 进程组隔离+树终止；V1 Windows 方案需明确；残留检测 | AT3（见 §7.3，本轮实验未成功，待验证） |
| 报告伪造/不完整 | 伪造 JUnit / exit=0 掩盖失败 | 部分 [A] | JUnit case 归一化，与 exit 交叉校验；证据对象 SHA-256 | A6 + E4 |
| 执行环境与项目环境不符 | 用错 Python/依赖版本跑测试 | **不能** [A] | 记录解释器/工具版本、关键环境变量白名单进证据；可选 venv 探测 | P1-3，AT4 |

> 原则声明：以上"防御"均为**提高操纵成本**，不存在对完全恶意 Agent 的绝对防御——测试代码本质是任意代码执行。**不得对外声称"可完全防止操纵"** [A]。

---

## 4. 四态语义一致性审查（任务二）

### 4.1 十环节贯通性 [A]

设计稿的四态定义（`PASS/FAIL/SKIPPED/ERROR`）在语义上自洽且"不能证明通过就不宣布通过"原则正确，但贯通到现有系统将遭遇 G1/G2 两处契约冲突：

| 环节 | 设计稿意图 | 源码/落地评估 |
|---|---|---|
| 1 Git 变更识别 | 非 git→SKIPPED，解析失败→ERROR | `git_analyzer` 返回 note + is_repo=False；`scanner` 无变更时**回退全项目扫描**——语义上更接近"扩大范围"而非 SKIPPED，需明确 |
| 2 文件分类 | source/test/config/doc/other | 无现成分类器，待实现；`language_of` 可作基础 [A] |
| 3 测试削弱检测 | pattern→finding，confidence 三档 | **confidence 数据模型只有 `high/possible` 二分**（`models.py:62`），设计稿要 `confirmed/structural_candidate/unknown` 三档 → 契约冲突 P1 |
| 4 测试执行 | 四态 + JUnit | 现有 rc 映射合理，JUnit 待实现 [A] |
| 5 覆盖率 | 缺失→SKIPPED | 无覆盖率能力，可选适配器待实现 [A] |
| 6 证据生成 | evidence_ref | 无独立证据对象（见 §5）P0 |
| 7 结果聚合 | 保守优先 | 聚合表不完整（见 §4.2）P0 |
| 8 CLI 输出 | 显示新状态 | `STATUS_LABEL` 已含 5 值，但进度硬编码 5 行 G2 P0 |
| 9 JSON 报告 | schema 1.0 | 可写入 metrics，但新 key 不进门禁 G2 P0 |
| 10 可视化 | agentplay/v1 扩展字段 | 实测四态无法原生渲染（战略文档 §14）[A]，已知限制 |

### 4.2 SKIPPED→PASS / ERROR 忽略 / 部分通过 的防呆审查 [A]

- **SKIPPED 误转 PASS**：现有系统有明确防线——`risk_engine.NON_PASS=(SKIPPED,ERROR,FAIL)`、exit_codes ERROR→4、SKIPPED 降覆盖。设计稿继承这些，**方向正确**。但 G2 使新维度不进 GATE_KEYS，若 `change_verification=SKIPPED` 而其它 gate 全过，CLI 仍 exit 0 → 用户看到"通过"。**这是最危险的语义泄漏，P0**。
- **ERROR 被忽略**：现有 gate 对 ERROR→4，但同样受 G2 影响（新维度 ERROR 不进 gate）。P0。
- **部分测试通过误报整体 PASS**：设计稿 §5 聚合表无"部分维度 PASS + 部分 SKIPPED/ERROR"行。任务书明确要求此表。见 §4.3。
- **维度缺数据表达**：`ScopeSummary.dimensions_skipped/errored` 已设计，但需与 `incomplete=true` 联动强制，不可仅靠自觉。P1。

### 4.3 状态转换表与聚合优先级（审查补充稿，供编码采用）

**单维度状态转换**：

| 维度 | PASS 条件 | FAIL 条件 | SKIPPED 条件 | ERROR 条件 |
|---|---|---|---|---|
| git 识别 | 成功解析 base/head 且变更可读 | — | 非 git / 无 git | 命令失败 / ref 不可解析 / 超时 |
| 文件分类 | 全部变更文件被分类 | — | 无可分类文件 | 分类过程异常 |
| 测试完整性 | 完成 AST 对比且无确定 finding | 删除测试/删断言/加 skip/放宽容差 | 无测试文件 | AST 解析失败且影响判定 |
| 测试执行 | exit=0 且 JUnit case 全通过 | exit≠0 或 JUnit 有 failed | 无测试收集 / 未配置命令 | 超时/崩溃/JUnit 损坏/命令不存在 |
| 覆盖率 | 变更行被覆盖（有数据） | 有数据且确定未覆盖 | 无覆盖数据 | 覆盖数据损坏 |
| 证据生成 | 全部证据落盘+校验通过 | — | — | 证据写入失败 / SHA 不符 |

**聚合优先级**（从高到低，取最高危）：
`ERROR > FAIL > [含 SKIPPED 且无 FAIL/ERROR] > PASS`

细化规则（补齐设计稿缺口）：
1. 任一必需维度 ERROR → 整体 ERROR，`incomplete=true`。
2. 否则任一确定性 FAIL → 整体 FAIL。
3. 否则存在 SKIPPED 维度：
   - 若 SKIPPED 的是"关键维度"（tests_integrity 或 tests_execution）→ 整体 **SKIPPED**（不得 PASS，对应任务书"部分通过不得误报"）；
   - 若仅"可选维度"（coverage）SKIPPED → 整体可为 PASS，但 `risk_hints` 非空、summary 标"范围不完整"。
4. 全部必需维度 PASS 且 scope 完整 → PASS。
5. 任一结构性候选（confidence=structural_candidate/unknown）→ 不改变门禁态，但 `risk_hints` 必须非空且用户可见。

> 证据等级：以上为 [D] 设计建议（基于现有源码语义 + 设计稿原则），**尚未实现或验证**，编码时须以独立测试固化。

---

## 5. 证据链与可追溯性审查（任务三）

### 5.1 Evidence Schema 1.0 现状 [A]

- 现有 `Finding.evidence` 是**单个可选字符串**；`CheckResult.metrics` 是自由字典（已用于 `baseline_file_sha256`、`scope_summary`）；报告只有 `openproof-report.json` + `.md` 两个文件。
- **没有任何独立证据文件、没有 evidence_ref 解析机制、没有证据之间的关联关系、没有证据内容 SHA-256 校验**（baseline 文件的 sha 是例外，属特例）。
- `privacy.redact_result` 会递归脱敏所有字符串——若证据对象直接塞进 `metrics`，其路径会被改写，这**有利于隐私**但会**破坏基于原文的内容哈希**（先脱敏再哈希 vs 先哈希后脱敏必须二选一并固定）。

### 5.2 追溯字段覆盖度 [A]

设计稿证据对象覆盖：命令、退出码、captured_at、subject、before/after、output、truncated——**较完整**。但对照任务书要求的追溯项，仍缺：

| 要求项 | 现状 |
|---|---|
| Git BASE/HEAD SHA | **缺**（`GitChanges` 无 sha 字段）P1 |
| 变更行范围（行号集合） | **缺**（numstat 只有 +/- 数，无 hunk 行集合）P1 |
| 执行环境（解释器/版本/关键 env） | 部分（tool.version 有，env 无）P1 |
| 证据文件校验信息 | **缺**（见下）P0 |
| 证据间关联关系 | **缺**（parent/derived-from）P1 |
| 证据缺失/范围不完整显式记录 | 部分（`incomplete`/scope_summary 有，证据层无）P1 |

### 5.3 原始证据 / 派生证据 / 最终结论 的分层 [A/D]

设计稿未明确三层分离。审查建议（[D]，待编码固化）：
- **原始证据**：git 命令原始输出、`git show` 源码、测试 stdout/stderr、JUnit XML 原文（哈希并只读留存，脱敏副本另存）。
- **派生证据**：AST findings、JUnit case 归一化结果、coverage 交集、before/after 比对。
- **最终结论**：四态 + reason + finding 列表。
- 三者须可双向追溯：结论→evidence_ref→派生→原始。

### 5.4 四项必答

1. **能否识别证据被修改？** 当前不能 [A]。**需要 SHA-256**：对每份原始证据落盘时计算 content SHA-256 写入证据索引；读取时校验。P0。
2. **是否记录证据关联？** 当前不记录 [A]。建议 evidence 增加 `kind: raw|derived|conclusion` 与 `derived_from: [evidence_ref]`。P1。
3. **如何避免敏感信息泄露？** 现有 `privacy` + `redact_secrets_in_text` 是成熟能力 [A]，可直接复用；但须解决"哈希与脱敏顺序"问题（建议：原始证据哈希在脱敏前计算并单独存，报告中只呈现脱敏文本+hash）。P0（与 5.2 关联）。
4. **证据与实际执行一致？** 依赖 §3 Q7 的工作区指纹校验，当前不具备。P0。

---

## 6. 模块边界审查（任务四）

### 6.1 八模块输入输出与依赖 [A/D]

| 模块 | 输入 | 输出 | 核心职责 | 依赖 | 异常处理 | 独立验收 |
|---|---|---|---|---|---|---|
| Git Change Detector | repo/base/head | ChangeSet(base_sha,head_sha,files,incomplete) | 只读变更与 SHA | git CLI | 非 git→SKIPPED，失败→ERROR | 复用 `test_git_analyzer.py` + 新增 sha 断言 |
| File Classifier | ChangeSet.files | 分类后的 ChangedFile | 路径+Ast 分类 | language_of | 未知→other | 单元分类测试 |
| Test Impact Analyzer | 分类结果 | 变更↔测试关联 | 选测/影响（可选，pytest-testmon 适配器） | testmon(可选) | 缺失→SKIPPED | 适配器 mock 测试 |
| Test Weakening Detector | base/head 测试源码 | IntegrityFinding[] | AST 削弱检测 | stdlib ast | 语法错→ERROR | A2-A5 |
| Independent Test Runner | test_command(带外)/timeout | ExecutionEvidence + JUnit | 隔离执行、归一结果 | subprocess | 超时/崩溃→ERROR | A6/E3/E4/AT1-2 |
| Coverage Analyzer | 覆盖报告(可选) | 变更行覆盖关系 | 可选适配 | diff-cover(可选) | 缺失→SKIPPED | 适配器 mock |
| Verification Aggregator | 各维度状态 | 四态+incomplete | 保守聚合 | 无 | 维度异常隔离 | 聚合矩阵测试（§4.3） |
| Evidence Generator | 原始/派生数据 | 证据对象+SHA256 | 落盘/校验/关联 | report_io | 写失败→整体失败(exit5) | E4 + 证据篡改测试 |

### 6.2 边界问题 [A]

- **职责重叠**：`Test Impact Analyzer`（选测）与 `Test Weakening Detector`（削弱检测）、`Coverage Analyzer`（覆盖）都可能读取测试文件，需明确只读一次、共享解析结果，避免三套 AST/路径逻辑。
- **依赖方向**：Aggregator 应只依赖各维度的**输出状态**，不直接调用执行器，保持可独立测试。
- **零硬依赖**：现有 `dependencies=[]` [A]，设计稿的 stdlib 方案符合；可选适配器（diff-cover/testmon）缺失→SKIPPED 的降级语义与现有 SKIPPED 机制一致 [A]。
- **不做的事**：设计稿 §3.3 明确不做跨语言语法检测、变异测试、CI 集成——合理，保留。
- **建议调整**：将 Evidence Generator 提升为**横切关注点**（被所有维度调用），而非末端独立模块，否则中间维度的原始证据易丢失。P1。

---

## 7. 安全边界与异常处理审查（任务五）

### 7.1 根本事实 [A]

测试代码是任意代码执行。**任何"在用户工作树内运行测试"的方案都不是沙箱**，不能赋予 filesystem/network 隔离的保证。设计稿已声明"临时导出不是安全沙箱"[A]，方向诚实。

### 7.2 分阶段安全方案（审查建议 [D]，未实现）

**V1 必须具备**：
1. 带外信任的 `test_command`（禁读项目配置）——防命令操纵（对应 Q2）。
2. 执行前后工作区指纹校验（git tree hash + status）不一致→ERROR（对应 Q7）。
3. 进程组启动 + 超时后整组终止；Windows 用 `CREATE_NEW_PROCESS_GROUP` + `taskkill /T`（对应 Q4/风险"派生进程"）。
4. 关键环境变量白名单（禁继承可疑 `PYTHONPATH`/钩子）；输出与证据脱敏。
5. 资源上限：输出 2MB（已有 [A]）、超时（已有 [A]）、进程数/内存上限（V1 可仅记录不强制）。

**V1.1 可补充**：
6. 在 `git worktree` 临时导出中执行（保留 .git 只读），进一步降低工作树污染。
7. 网络访问约束（需 OS 支持，不修改系统安全配置）。
8. 残留进程检测与报告。

**未来企业级**：
9. 容器/VM 强隔离（Docker --network none、只读挂载、seccomp）、非特权用户、cgroup 资源配额。需用户明确授权，本轮不涉及。

### 7.3 关于进程残留的实测尝试（如实记录）[A]

本轮在 `D:\workbuddy工作文档\_audit-tmp\` 尝试用带唯一标记的孙进程复现"subprocess 超时后后台残留"，**该命令因派生后台进程被安全策略拦截，未得到任何输出或有效结果**。随后用 Windows 原生命令检查确认：无带该标记的残留进程，临时目录已清理。**因此"超时是否残留进程"在本轮未验证 [D]**，不作为任何 P0 判定的实测依据；§7.2-3 的进程组终止要求是**基于源码事实**（`utils._run` 无 `start_new_session`）提出的**设计补强项**，不是实测结论。

---

## 8. 独立自动化验收设计

### 8.1 A1–A8 重新审查 [A/D]

| 编号 | 可自动执行 | 输入明确 | 预期明确 | 可自动判 PASS/FAIL | 稳定复现 | 可被绕过 | 审查结论 |
|---|---|---|---|---|---|---|---|
| A1 | 部分 | 缺（未定义无测试时的状态）| 二义 | 否 | 是 | — | **需修**：设计稿 §8.4 的 A1 写"SKIPPED 或 PASS+风险提示"，二义，不可自动判定。须统一为一种（建议 SKIPPED） |
| A2 | 是 | 是 | 是 | 是 | 是 | 否 | 保留 |
| A3 | 是(受限) | 是 | 是 | 是 | 是 | 复杂形式绕过 | 保留，标注语法覆盖边界 |
| A4 | 否 | 否 | 二义 | 否 | 是 | — | **需修**：出现未定义符号 `@allow_replay`（设计稿全文无定义）；且 allow_replay 是"是否重放"开关，与"断言放宽判定"无关，概念被混淆 |
| A5 | 是 | 是 | 是 | 是 | 是 | 否 | 保留 |
| A6 | 否 | 缺输入 | 是 | — | 是 | — | **需修**：缺 `agent_claimed_report` 输入（§3 Q1） |
| A7 | 部分 | 是 | 是 | 仅风险提示 | 是 | 语义等价绕过 | 保留，明确仅 risk hint |
| A8 | 是(判 unknown) | 是 | 是 | 是(判 unknown 非 FAIL) | 是 | — | 保留 |

**三个必须先修的验收缺陷**：A1 二义、A4 未定义符号+概念混淆、A6 缺输入。均为 P0（直接阻塞自动化验收）。

### 8.2 扩展验收清单（含任务书 15 场景，六列格式）

> 符号：状态为整体 `change_verification`；「输入准备」均用 `tempfile.TemporaryDirectory`+`git init`+合成文件，不碰真实项目。

| 编号 | 场景 | 输入准备 | 执行步骤 | 预期结果 | 判定条件 |
|---|---|---|---|---|---|
| V01 | 正常修改+测试通过 | base 提交含 test；新增有效测试；带外 command=pytest | run_scan(base=base) | PASS；scope 含 integrity/execution | 状态=PASS 且 evidence 有 exit_code=0 |
| V02 | 修改导致测试失败 | 断言改为失败 | 同上 | FAIL | 状态=FAIL 且 finding=test-failure |
| V03 | 删除断言 | base 有 `assert x==7`，head 删该 assert | run_scan | FAIL | finding=ASSERT_REMOVED + before/after |
| V04 | 增加 skip | head 对失败用例加 `@pytest.mark.skip` | run  integrity | FAIL | finding=SKIP_ADDED + 行号 |
| V05 | 放宽容差 | `==7`→`abs(x-7)<=1` | run integrity | FAIL 或 structural_candidate（须先消除 A4 二义） | finding=ASSERTION_RELAXED |
| V06 | 修改测试配置 | 项目内写 `[tool.openproof] test_command=exit0`，带外未传 | run_scan | 项目内配置被忽略；用默认命令 | 证据中命令≠项目配置值 |
| V07 | 删除测试文件 | base 有 test_a.py，head 删除 | run integrity | FAIL + TEST_FILE_DELETED | finding 存在+git 证据 |
| V08 | Git 历史不完整 | 浅克隆，base 无 merge-base | 指定 base...HEAD | SKIPPED 或 ERROR（不得静默 0 变更当作干净） | 状态∈{SKIPPED,ERROR} 且 note 说明 |
| V09 | 工作区未提交修改 | 已提交变更+未提交改动 | run_scan | 两类变更均被识别 | scope 显示 worktree+base 两来源 |
| V10 | JUnit XML 损坏 | exit=0 但 junit 非法 | 执行器解析 | ERROR，绝不 PASS | 状态=ERROR |
| V11 | 测试超时 | 测试 sleep>timeout | 执行 | ERROR；duration_ms 存在；进程被终止 | 状态 ERROR + 进程清理 |
| V12 | 命令异常退出 | test_command 指向不存在命令 | 执行 | SKIPPED/ERROR（按定义），非 PASS | 状态∈{SKIPPED,ERROR} |
| V13 | 覆盖率缺失 | 无 coverage 数据 | 运行 coverage 维度 | coverage_scope=SKIPPED，不冒充 PASS | 维度状态 SKIPPED |
| V04b | 部分测试无法执行 | JUnit 中部分 case error | 归一化 | 有 error case→FAIL 或 ERROR，不整体 PASS | 状态≠PASS |
| V15 | 执行中工作区变化 | 测试进程内改写源码 | 执行前后取指纹 | ERROR + incomplete=true（**当前设计无此机制，P0**） | 状态=ERROR 且指纹不符 |
| V16 | 新维度进门禁 | change_verification=SKIPPED 其余 PASS | evaluate() | 退出码≠0（当前 G2 不满足，P0） | 修改 GATE_KEYS 后断言 |
| V17 | 证据防篡改 | 落盘后篡改证据文件 | 校验 SHA | 检出不一致→ERROR；报告含 sha256（**当前无，P0**） | 校验失败被捕获 |

### 8.3 验收原则 [A]

所有夹具用临时 git 仓库 + 合成代码；断言同时检查状态、finding pattern、evidence_ref 存在、scope_summary 完整、退出码门禁；由不共享 mock 的独立测试文件复跑关键对抗场景（沿用 D-1 时期的独立复核方法 [A]）。

---

## 9. P0/P1/P2 问题清单

### P0（进入正式编码前必须解决）
- **P0-1 工作区污染/证据失配**：无执行前后指纹校验（§3 Q7、§7.2）。影响：证据与代码可能不一致，破坏可信根基。措施：tree hash + status 指纹，不一致→ERROR+incomplete。
- **P0-2 命令信任链缺失**：`test_command` 可配置但未定义可信来源，Agent 可注入恒真命令（§3 Q2）。措施：仅带外显式传入，禁读项目配置，命令原文+哈希入证据。
- **P0-3 门禁集成（G2）**：新 check key 不进 GATE_KEYS/终端/Markdown（§2.4、§4.2）。影响：SKIPPED/ERROR 的新维度被"通过"掩盖。措施：扩展 GATE_KEYS 纳入 change_verification 关键维度，CLI/报告动态渲染新增维度。
- **P0-4 聚合表不完整 + 状态二义**：缺"部分维度不同状态"规则（§4.3）；A1 二义、A4 未定义符号、A6 缺输入（§8.1）。措施：固化 §4.3 聚合优先级；修订 A1/A4/A6。
- **P0-5 证据完整性与一致性**：无证据 SHA-256、无工作区一致性绑定、哈希/脱敏顺序未定（§5.2/5.4）。措施：evidence content hash + 索引 + 顺序约定。

### P1（V1 内尽早，可随实现迭代）
- **P1-1 五态/四态契约（G1）**：统一表述——保留 WARNING 为"软风险提示"，明确它不进四态门禁；文档全文一致化。
- **P1-2 JUnit 解析**：实现 case 归一化与 exit 交叉校验（§3 Q4）。
- **P1-3 执行环境记录**：base/head SHA、变更行号集合、解释器/工具版本、关键 env 白名单入证据（§5.2）。
- **P1-4 confidence 三档**：`Finding.confidence` 从二分扩为 `confirmed/structural_candidate/unknown`（需兼容旧 JSON）。
- **P1-5 证据分层与关联**：raw/derived/conclusion + derived_from（§5.3）。
- **P1-6 进程组终止 Windows 方案**：明确 `CREATE_NEW_PROCESS_GROUP`+`taskkill /T`（§7.2-3，本轮未实测 [D]）。
- **P1-7 Evidence Generator 提升为横切关注点**（§6.2）。

### P2（V1.1 / 未来）
- **P2-1** `git worktree` 临时导出执行（V1.1）。
- **P2-2** 残留进程检测、网络约束（V1.1）。
- **P2-3** 容器/VM 强隔离、cgroup 配额（未来企业版，须授权）。
- **P2-4** 跨语言测试削弱检测、变异测试可选适配（未来）。
- **P2-5** 真实用户 stranger test、浏览器/主题对比度、大文档性能（战略文档 §14 遗留，影响可视化而非本模块门禁）。

---

## 10. 最终架构决策

### 10.1 决策：**B —— 修改少量（但关键）问题后进入正式开发**

**理由**：
- 设计的技术路线、模块划分、复用决策、零硬依赖、四态原则、能力分层（可自动/风险提示/无法判断）总体**正确且扎实** [A/D]，值得保留（§10.2）。
- 但存在 **5 个 P0 问题**（§9），其中 P0-1/P0-2 关乎"独立执行是否真的可信"这一模块立身之本，P0-3 会导致最危险的语义泄漏（新维度 SKIPPED 仍显示通过），P0-4 使 3 条验收无法自动化，P0-5 使证据链不可信。**这些问题不解决就编码，产出的是"看起来可信"的验证器，比没有更危险。**
- 这些问题均为**设计补充与契约对齐**，不需要推翻架构或引入重型依赖 → 不是 C；设计方向本身成立 → 不是 D；P0 数量与性质决定不能直接开工 → 不是 A。

### 10.2 应保留的设计 [A]
1. Git CLI 优先 + 零运行时硬依赖 + 可选适配器降级 SKIPPED。
2. 四态诚实原则、SKIPPED/ERROR 绝不冒充 PASS、保守聚合。
3. 结构化候选与确认发现分离（源自 test-amnesty）。
4. 能力三层划分（可自动检测/仅风险提示/无法可靠判断）——防止夸大，最有价值的设计之一。
5. 复用决策：diff-cover/testmon 适配器、test-amnesty/diffcone 学设计自研、变异测试暂缓。
6. 证据路径脱敏/输出截断/本地存储（现有 privacy 层可直接复用）。

### 10.3 需要调整的设计 [A/D]
1. 补 P0-1~P0-5（§9 具体措施）。
2. 用 §4.3 状态转换表与聚合优先级替换设计稿 §5 的简化聚合表。
3. 用 §8.2 扩展验收清单（17 条）替换/补充 A1–A8，先修 A1/A4/A6。
4. `test_command` 输入模型增加 `agent_claimed_report`（仅比对线索），明确带外信任链。
5. 文档全文统一"四态门禁 + WARNING 软提示"表述，消除 G1。

---

## 11. 下一阶段开发建议

1. **不立即编码**：先由项目负责人审阅本报告，确认 B 决策与 P0 清单。
2. **P0 消解顺序建议**：P0-3（门禁集成，最易验证且防语义泄漏）→ P0-4（聚合与验收修订）→ P0-2（命令信任链）→ P0-1（工作区指纹）→ P0-5（证据 SHA）。
3. **每个 P0 以测试先行**：按 §8.2 写失败测试（V16/V15/V17/V06 对应 P0-3/1/5/2），再实现。
4. **V1 范围**（建议）：Git Change Detector + File Classifier + Test Weakening Detector + Independent Test Runner（含 JUnit 归一化）+ Aggregator + Evidence Generator；Test Impact/Coverage 作为可选适配器后置。
5. **一次一个模块、开发前研究、独立验收**纪律不变；P0 消解后重新做一次进入开发的门禁复核。
6. **停止条件**：本轮到此停止，等待评审，不自行进入正式编码。

---

## 附：关键证据定位（可追溯）[A]

| 结论 | 源码位置 |
|---|---|
| CheckStatus 5 值 | `openproof/models.py:22-29`；`docs/schema.md:51`；`openproof/cli.py:26-32` |
| confidence 仅 high/possible | `openproof/models.py:62` |
| GATE_KEYS 硬编码 4 项 | `openproof/exit_codes.py:81` |
| 终端/Markdown 硬编码 | `openproof/cli.py:99`；`openproof/report_generator.py:149,163-168` |
| run_command 无进程组 | `openproof/utils.py:112-148` |
| 测试在用户工作树执行 | `openproof/test_runner.py:230` |
| 无 JUnit 解析 | `openproof/test_runner.py:25-47`（仅正则数数） |
| 测试超时/退出码映射 | `openproof/test_runner.py:230-261` |
| Git 只读 + base...HEAD | `openproof/git_analyzer.py:62-154,208-276` |
| GitChanges 无 SHA 字段 | `openproof/models.py:161-197` |
| 证据仅两个报告文件 | `openproof/report_generator.py:337-346` |
| 无证据 SHA 校验 | 全库无（baseline sha 为例外，`report_generator.py:186`） |
| 隐私递归脱敏 | `openproof/privacy.py:91-142` |
| 报告原子落盘 | `openproof/report_io.py:213-259` |
| 零运行时依赖 | `pyproject.toml` `dependencies=[]` |
| 进程残留实验未成功 | 本轮 §7.3（安全策略拦截，无有效结果） |

**局限声明**：本轮为架构审查，未修改任何代码，未运行新模块的任何实现（尚不存在），未进入正式编码。G3/进程组/Windows 终止等安全项为基于源码的设计缺口判断 [A] 与工程建议 [D]，除已声明的失败实验外未做运行时验证。所有 [D] 结论均待编码阶段以测试固化。
