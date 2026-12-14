# 变更级可信验证：设计契约修订记录（五个 P0）

- 文档类型：契约修订记录（配套 `docs/architecture/CHANGE-LEVEL-VERIFICATION-DESIGN.md` v2.0）
- 建立日期：2026-12-13（GMT+8）
- 输入依据：`CHANGE-LEVEL-VERIFICATION-ARCHITECTURE-AUDIT.md`（审查结论 B）、`CHANGE-LEVEL-VERIFICATION-DESIGN.md` v1（已归档为 `docs/architecture/archive/CHANGE-LEVEL-VERIFICATION-DESIGN-v1.md`）、`CHANGE-LEVEL-VERIFICATION-REUSE-RESEARCH.md`、`PHASE4-STRATEGIC-REVIEW-AND-WORKBENCH-DECISION.md`、OpenProof 实际源码
- 证据等级：**[A]** 源码/实测直证；**[B]** 官方文档；**[D]** 设计推断或建议（未实现）
- 红线：本轮只改设计/研究文档。**未修改**任何 Python 源码、CLI、数据模型、依赖、LICENSE、打包/发布配置；未建仓、未 Push/Tag/Release、未发布、未上传数据；临时文件与实验均在 D 盘独立目录，无残留进程。

---

## 1. 修订范围与方法

**范围**：只处理审查报告列出的五个 P0（P0-1…P0-5），并把被审查点名的三处验收二义（A1/A4/A6）改为确定性判定。P1/P2 只在设计文档中标注版本边界，不在本轮定义实现契约。

**方法**：
1. 先以源码为准复核五项 P0 的事实基础（逐文件直读，见 §4 的定位表），**不采信设计文档转述**。
2. 对每个 P0 先写"问题 → 为什么必须改 → 备选方案 → 采用方案 → 可验证判据"，再落入设计文档章节。
3. 全文一致性自检：状态取值、维度 key、字段名、失败分类、聚合规则在设计与验收之间必须逐一对应（自检结果见 §7）。

**为什么不能"边写代码边定契约"**：五个 P0 里有两个（P0-1 快照、P0-2 信任链）决定"证据是否可信"，一旦先编码再补，已落盘的证据格式与判定逻辑都要推倒；另三个（P0-3/4/5）是贯穿 CLI/报告/schema 的横切契约，后补会波及全部已有检查的输出。

---

## 2. 原设计存在的问题

### P0-1 验证对象不可变原则缺失

- **原表述**（v1 §5 流程、§3.2 输出）：只写"独立 subprocess 执行 test_command（隔离 cwd/临时 junit）"，未定义验证对象，也未定义执行前后校验。
- **问题**：v1 §1 自己列了"测试执行前后工作区发生变化"的风险，但正文没有任何对应机制。执行在用户真实工作树（`test_runner.py:230` `run_command(argv, str(root))` [A]），测试代码可写盘，Agent 也可并发编辑。此时"证据"与"被验证的代码"可能不是同一份东西。
- **为什么必须改**：模块的全部价值建立在"结论对应哪个对象"上。对象不确定时，PASS 是虚假背书，FAIL 也可能来自被篡改的代码。这是审查裁定 B 的首要理由。

### P0-2 测试命令信任链缺失

- **原表述**（v1 §3.1）：`test_command` 可选，默认 `python -m pytest -q --junitxml=<tmp>`，"必须可配置"。
- **问题**：未定义配置来源。若从被扫描项目读取（`pyproject.toml`、`.openproof.toml`、`OPENPROOF_TEST_COMMAND`），Agent 只要写一行 `test_command = "python -c \"exit(0)\""`，执行维度就恒真通过；改 `pytest.ini` 的 `addopts = --ignore=tests` 可静默缩小范围；设 `PYTEST_ADDOPTS` 同样注入参数（`utils.py:119-121` 整体继承 `os.environ` [A]）。
- **为什么必须改**：这是唯一能"零成本伪造 PASS"的路径，比任何检测算法都关键。

### P0-3 门禁维度与状态不一致

- **原表述**（v1 §2 注、§3.2）：承认 `CheckStatus` 有五值，但声明"不新增第五种门禁状态"；§3.2 称"只新增 check key，不新增顶层字段"。
- **源码事实** [A]：`GATE_KEYS` 硬编码 4 项（`exit_codes.py:81`）；终端进度硬编码 5 行且分母写死 `[i/5]`（`cli.py:99`）；Markdown 工具表与分节各硬编码 4 项（`report_generator.py:149,163-168`）。
- **问题**：新维度即使 `ERROR`，`evaluate()` 也只遍历 `GATE_KEYS`，**不产生 exit 4**；CLI 仍然只打印 5 行、Markdown 仍然只有 4 节 → 用户看到"通过"。这是审查认定的最危险语义泄漏。
- **为什么必须改**：不解决，"SKIPPED/ERROR 绝不冒充 PASS"的原则在集成层就被绕过；而且该缺陷是结构性的（三处独立硬编码），改一个数组不够。

### P0-4 聚合规则不完整与验收二义

- **原表述**（v1 §5 聚合表 5 行、§8.4 A1/A4/A6）。
- **问题**：
  1. 聚合表没有覆盖"部分维度 PASS + 部分 SKIPPED/ERROR"，也没有"快照不一致""执行中断"两行；
  2. **A1** 期望写"SKIPPED 或 PASS+风险提示"——一个用例两种期望，不可自动判定；
  3. **A4** 出现未定义符号 `@allow_replay`，且把"是否重放测试"与"断言放宽怎么判"混为一谈；
  4. **A6** 要求检测"Agent 自报与实测矛盾"，但 v1 §3.1 的输入表里没有"Agent 自报"这个输入 —— 无输入则该项不可能实现。
- **为什么必须改**：验收是开发的唯一收敛标准；二义的验收等于没有验收，而 A6 缺输入意味着功能本身缺一块。

### P0-5 证据对象与完整性缺失

- **原表述**（v1 §4）：证据写成 `Finding.evidence` 的单字符串，`evidence_ref = ev-<sha256-12>`。
- **源码事实** [A]：`Finding.evidence` 是单个 `Optional[str]`（`models.py:61`）；`CheckResult.metrics` 是自由字典；报告只有 JSON + MD 两个文件（`report_generator.py:337-346`）；全库无证据内容哈希（baseline 文件 sha 是特例）。
- **问题**：`ev-<sha256-12>` 是基于什么算的？v1 没定义；且证据只存在报告字符串里，无法校验、无法关联、无法独立引用；`privacy.redact_result` 会递归改写字符串（`privacy.py:104-142`），若先哈希原文再存脱敏文本，哈希必然永远不符。哈希与脱敏的顺序必须一次性定死。
- **为什么必须改**：证据不可校验 = 证据链不可审计；顺序未定 = 实现时必然出错且很难发现。

---

## 3. 修改后的具体规则（摘要，正文见 DESIGN v2.0）

| P0 | 规则 | 落点 |
|---|---|---|
| P0-1 | 验证对象 = **工作区快照**（`worktree`）；`BASE...HEAD` 仅归因；`snapshot_id = vss-<sha256(fingerprint)[:16]>`；指纹 = 规范化清单（header + 逐文件 `state/mode/digest/path`）+ `status_sha256`；T0 采集 → T3 复核 → 不一致即 **ERROR**（覆盖 FAIL）；三层能力（V1 校验、V1.1 worktree 导出、未来容器）逐层声明局限 | DESIGN §1 |
| P0-2 | 五级来源 `builtin / user_explicit / agent_claim / discovered / restored`；**只允许 builtin、discovered、user_explicit 自动执行**；agent_claim 与 restored 永不执行；**绝不读取项目内任何命令配置**；固定追加 `-o addopts=`；移除 `PYTEST_ADDOPTS`/`PYTEST_PLUGINS`；记录 argv+sha256+origin+env_removed；超时按进程树终止（POSIX `killpg`／Windows `taskkill /T`） | DESIGN §2 |
| P0-3 | **五态模型 / 四态门禁**；本模块五个 key 永不产 WARNING；`DIMENSIONS: Tuple[DimensionSpec,...]` 为唯一来源（`gate`/`required`/`render`/**`activation`** 必须显式）；`GATE_KEYS` 改成从 `active` 派生；**未注册维度 → INCOMPLETE(4)**；必需维度缺失显式记 `missing_required`；**模块未启用时零污染**（无 `verification` 块、5 行终端、无缺失告警）；CLI/MD/JSON 全部遍历 `active` + 两条守卫测试 | DESIGN §3 |
| P0-4 | 聚合是集合函数：**快照不一致/中断 → ERROR**；**有 FAIL → FAIL**；**必需维度 ERROR → ERROR**；**必需维度 SKIPPED → SKIPPED**；否则 PASS（advisory 的 SKIPPED/ERROR 只记 `incomplete` + risk hint）；新增 `sufficiency ∈ {strong,weak,na,unknown}`，不改变聚合；A1/A4/A6 改为单值判定 | DESIGN §4、§8 |
| P0-5 | `EvidenceObject` 内容寻址（`ev1-`）；`content_sha256`（脱敏后，校验存储）、`raw_sha256`（脱敏前摘要，不存原文）；三层 `raw/derived/conclusion` + `derived_from`；全部强制 `snapshot_id`；sidecar `openproof-evidence.json` + `evidence_index.sha256`；JSON schema **1.1 增补** `verification` 块；Markdown 用 `[ev:xxxxxxxx]` + 附录表 | DESIGN §5 |

**被否决的选项（记录理由，避免以后反复）**

| 议题 | 否决项 | 理由 |
|---|---|---|
| 验证对象 | 只认 `BASE...HEAD` | 工作区 dirty 是常态，结论会与事实脱节 |
| 指纹实现 | `git write-tree` / `git stash create` | 会写 `.git/objects`，违反只读约束 |
| 执行中轮询指纹 | 定时重算 | 只能发现"瞬时"变化，给出"已校验"的假安全感；且与执行争 I/O |
| 聚合优先级 | `ERROR > FAIL`（上轮建议） | 把已证实缺陷降级为未知，且与 `exit_codes.py:150-238` 既有"finding 优先"契约冲突 |
| 命令来源 | 从项目配置读取（更"方便"） | 等于把验证开关交给被验证方 |
| A1 期望 | `SKIPPED` | 项目有测试且通过，报 SKIPPED 会被读成"工具坏了"；正确表达是 PASS + `sufficiency=weak` |
| 证据哈希 | 只存原文哈希 | 脱敏后必然不符，校验永远失败 |
| 证据存放 | 全塞进 `metrics` | 无法实现"证据不能脱离对象"，且报告体积与可读性失控 |

---

## 4. 与真实源码的差距（逐条可定位）[A]

| # | 能力 | 现状（源码位置） | 目标（DESIGN 章节） | 性质 |
|---|---|---|---|---|
| 1 | `base_sha`/`head_sha`/`head_tree_sha` | `GitChanges` 只有 `base` 字符串，无 sha（`models.py:161-197`） | §1.2 | 新增字段（schema 1.1 增补） |
| 2 | 工作区指纹 | 无 | §1.3 | 新增 |
| 3 | 执行前后一致性校验 | 无 | §1.4 | 新增 |
| 4 | 命令可由外部指定 | 不可：`test_runner.scan` 内部固定 allowlist（`test_runner.py:168-230`） | §2.1 | 改造（新增 `CommandResolver`） |
| 5 | 环境净化 | `_run` 复制 `os.environ` 并 `setdefault`（`utils.py:119-124`） | §2.3 | 改造（白名单 + 移除注入键） |
| 6 | 进程组/树终止 | `subprocess.run(timeout=)`，无 `start_new_session`（`utils.py:126-135`） | §2.2-7 | 改造 |
| 7 | JUnit 解析 | 无，正则数 `passed/failed`（`test_runner.py:25-47`） | §2.4 | 新增 |
| 8 | 测试写盘隔离 | 在 `str(root)` 原地执行（`test_runner.py:230`） | §1.6（V1 只做校验，V1.1 才导出） | 分期 |
| 9 | 维度注册表 | `GATE_KEYS` 硬编码（`exit_codes.py:81`） | §3.2/3.3 | 改造 |
| 10 | 终端渲染 | 5 行、`[i/5]` 写死（`cli.py:99`） | §3.4 | 改造 |
| 11 | Markdown 渲染 | 工具表 4 键、分节 4 个（`report_generator.py:149,163-168`） | §3.4 | 改造 |
| 12 | 模块级聚合 | 无（只有全局 severity 门禁，`exit_codes.py:150-238`） | §4.2 | 新增 |
| 13 | `sufficiency` | 无 | §4.4 | 新增（metrics） |
| 14 | 证据对象 | `Finding.evidence` 单字符串（`models.py:61`） | §5.1 | 新增 |
| 15 | 证据内容哈希 | 无（仅 baseline 文件 sha，`report_generator.py:186`） | §5.2 | 新增 |
| 16 | 报告 schema | 1.0，无 `verification` 块（`docs/schema.md:7`） | §5.4 | 契约增补（待批准，见 C1） |
| 17 | `confidence` 三档 | 仅 `high/possible`（`models.py:62`） | §4.1 用 `confirmed/structural_candidate/unknown` | 改造（P1-4，本轮只要求设计一致；实现时可映射到既有字符串以兼容旧 JSON） |

> 说明第 17 项：设计文档要求三档语义，但**不要求**本轮改 `Finding.confidence` 的类型。实现阶段可以在不改公开字段的前提下用 `metrics.integrity.confidence_class` 承载三档，或做向后兼容的双写；这是编码阶段的决策点，已记入 §6 约束 7。

---

## 5. 尚未解决的问题（不藏）

| # | 问题 | 影响 | 现状 |
|---|---|---|---|
| U1 | "改后还原"式篡改无法检测 | 前后指纹只证明首尾一致 | V1 无解；V1.1 导出执行可降低；未来容器隔离 |
| U2 | Windows 进程树终止未实测 | 超时后可能残留子进程 | 设计给出方案（`CREATE_NEW_PROCESS_GROUP` + `taskkill /T /F`），上轮实验被安全策略拦截，**未验证 [D]** |
| U3 | `pytest` 的 `testpaths`/`conftest` 可收窄收集面 | 只能事后比对收集数 | 风险提示 `SCOPE_NARROWED`，不阻断 |
| U4 | 跨语言 AST 削弱检测 | 仅 Python | V1 明确不做 |
| U5 | 报告整体防篡改 | 无签名 | 仅保证证据↔报告条目一致；签名列 V1.1 可选 |
| U6 | `sufficiency=weak` 是否需要硬门禁 | 可能纵容"不加测试" | V1 仅提示（C7），需产品决策 |
| U7 | `--base` 复用会改变既有行为 | 升级后同一命令多做完整性/执行绑定 | 待批准（C3） |
| U8 | schema 1.1 增补的兼容风险 | 严格校验 1.0 的下游可能报错 | 仓库内无发布版 JSON Schema 文件，风险低但需批准（C1） |

---

## 6. 后续开发必须遵守的约束（硬约束，逐条可检查）

1. **对象先行**：任何证据/结论落盘前，必须先有 `snapshot_id`；没有快照的执行结果一律不得进入报告。
2. **不一致即 ERROR**：`SnapshotBinding.consistent == False` 时，禁止输出 PASS 或 FAIL，只能 ERROR，并保留 findings 标 `untrusted`。
3. **命令来源封闭**：`CommandResolver` 之外不得出现任何"构造测试命令"的代码路径；不得读取项目内配置获取命令（可用静态检查：`grep -r "test_command" openproof/` 仅允许出现在 `command_resolver.py`）。
4. **注册表唯一**：除 `dimensions.py` 外，源码不得出现维度 key 字面量元组；`GATE_KEYS` 必须派生。
5. **未知维度 fail-closed**：`evaluate()` 遇到未注册 key 必须返回 `INCOMPLETE`，不得忽略。
6. **四态输出**：模块产出的 `CheckStatus` 只能是 `PASS/FAIL/SKIPPED/ERROR`；WARNING 仅允许既有检查使用。
7. **兼容不改契约**：`schema_version` 由 1.0 → 1.1 属增补；1.0 的全部键、类型、语义不得改变；`Finding.confidence` 的既有取值 `high/possible` 不得删除。
8. **零硬依赖**：核心包 `dependencies` 保持为空；`pytest`/`coverage`/`diff-cover`/`jsonschema` 只能作为测试夹具或可选适配器。
9. **测试先行**：五个 P0 的落地必须以下表中的失败测试开场（红 → 绿），不得"先实现后补测试"。

| P0 | 首个失败测试 | 期望初始结果 |
|---|---|---|
| P0-3 | V16b（未注册维度） | 现在 exit=0（红） |
| P0-1 | V15（执行期改文件） | 现在无校验（红） |
| P0-2 | V06 / V18（配置与环境注入） | 现在无信任链（红） |
| P0-5 | V17（证据篡改） | 现在无证据文件（红） |
| P0-4 | A1（`sufficiency`） | 现在无该字段（红） |

10. **诚实表述**：任何文档、README、报告不得写"已实现/已验证"，除非有对应测试与证据；`[D]` 项不得升级为 `[A]` 而无实测。

---

## 7. 一致性自检结果（本轮）

> 下表 `§` 均指 `docs/architecture/CHANGE-LEVEL-VERIFICATION-DESIGN.md` v2.0 的章节；本文自身的章节用 `本文 §N`。

| 检查项 | 方法 | 结果 |
|---|---|---|
| 状态取值一致 | 全文检索 `WARNING` 出现位置 | 仅在 §3.1（说明其存在与不参与门禁）与 §4.1（`tests` 既有维度沿用）出现；模块五个 key 全部声明不产 WARNING |
| 维度 key 一致 | 交叉比对 `DIMENSIONS` 与 §4.1/§6.1/§8 用例 | 10 个 key 完全一致（`git_changes/secrets/static/dependencies/tests/change_verification/tests_integrity/tests_execution/coverage_scope/claim_consistency`） |
| 聚合规则一致 | §4.2 函数 ↔ §4.3 真值表 ↔ §8 期望 | 16 行真值表与函数逐条对得上；A1/A4/A6 期望与 §4.6 一致 |
| 失败分类一致 | §2.4 表 ↔ §4.1 `tests_execution` 行 | 一致（命令缺失分 T1→ERROR、T0/T3→SKIPPED） |
| 证据字段一致 | §5.1 结构 ↔ §5.4 JSON ↔ §5.6 七问 | 字段名一致（`evidence_id/content_sha256/raw_sha256/snapshot_id/derived_from`） |
| 版本边界一致 | §7 表 ↔ §1.6 三层 ↔ §10 未决项 | 一致（worktree 导出、签名、容器均不在 V1） |
| 激活条件一致 | `DimensionSpec.activation` ↔ §3.3 规则 0 ↔ §5.4 `enabled` ↔ V22 | 一致（未启用时无 `verification` 块、无 `missing_required`） |
| 与源码定位一致 | 附录 17 行逐条复核 | 全部复核（行号与当前源码一致） |

**未做的检查**：未运行任何代码（本轮禁止）；未验证 schema 1.1 的向后兼容（无发布版 JSON Schema）；未实测进程树终止。

---

## 8. 下一步（不擅自执行）

1. 等待负责人审阅 `DESIGN v2.0` 与本文，重点裁决 §10 的 C1（schema 1.1）、C2（FAIL>ERROR）、C3（`--base` 复用）、C6（未知维度 fail-closed）。
2. 批准后按 §6-9 的"红 → 绿"顺序进入编码，一次只做一个 P0，每个 P0 独立验收。
3. 本轮到此停止，不进入编码、不开始独立验收准备、不推进下一模块。

---

## 9. 第二轮审查对本记录的更正（2026-12-13，保留原文不删）

> 本节由 `CHANGE-LEVEL-VERIFICATION-DESIGN-SECOND-REVIEW.md` 触发。上文保持原样以便追溯，冲突以本节为准。

| 原文位置 | 原文结论 | 更正 |
|---|---|---|
| §3 P0-4 行、§2 P0-4 | 聚合用 **`FAIL > ERROR`** | **作废**。改为双层模型（对象完整性 + 每维度证据可信度），见 DESIGN v2.1 §4.2/§4.3。原论证的漏洞：伪造 JUnit 可造 FAIL；证据完整性失效未进优先级（与 V17 期望冲突）；默认 `--fail-on=critical` 使 FAIL 拿不到 exit 1 |
| §3 被否决选项表 | 否决 `ERROR > FAIL` | 该否决仍成立，但**同时否决 `FAIL > ERROR`**：两者都是单层优先级 |
| §2 P0-3、DESIGN §3.4/§9 | 硬编码 **三处** | 实为**四处**，漏 `risk_engine.py:102`（覆盖率本地硬编码，代码并非"由 scanner 传入"）[A] |
| §3 P0-2 / DESIGN §2.1 | "项目内能影响执行的只有 conftest 与 pytest ini" | 仅对本模块成立；legacy `tests` 会执行 `package.json` 的 `scripts.test`（`test_runner.py:81-140`）[A] |
| §5 U8 | "仓库内无发布版 JSON Schema，风险低" | 风险不在 schema 而在**读取器**：`Finding.from_dict` 用 `cls(**d)`（未知键 `TypeError`）、`ScanResult.from_dict` 丢 `verification` [A]。升 1.1 必须同时改读取器 |

**新增待决项**：C8（模块 FAIL 独立门禁）、C9（排除表可否扩展），见 DESIGN v2.1 §10。

