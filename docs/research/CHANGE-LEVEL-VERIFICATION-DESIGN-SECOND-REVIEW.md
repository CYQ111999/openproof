# 变更级可信验证：v2.0 设计第二轮审查与争议澄清

- 文档类型：独立反向审查（对 `docs/architecture/CHANGE-LEVEL-VERIFICATION-DESIGN.md` v2.0 的对抗性复核）
- 建立日期：2026-12-13（GMT+8）
- 上游：`CHANGE-LEVEL-VERIFICATION-DESIGN.md` v2.0、`CHANGE-LEVEL-VERIFICATION-CONTRACT-REVISION.md`、`CHANGE-LEVEL-VERIFICATION-ARCHITECTURE-AUDIT.md`、`CHANGE-LEVEL-VERIFICATION-REUSE-RESEARCH.md`
- 证据等级：**[A]** 本机源码/实测直接证明；**[B]** 官方文档或权威资料；**[D]** 设计推断、建议、尚未验证
- 红线：本轮**只读源码 + 只改设计文档**。未修改任何 Python 源码、CLI、数据模型、测试执行逻辑、依赖、LICENSE、打包/发布配置；未建仓、未 Push/Tag、未发布、未上传数据；未重复任何已完成实验。
- 立场声明：本轮不以"证明上一轮正确"为目标。**推翻了上一轮的两项结论**（C2 的 `FAIL > ERROR`、C3 的 `--base` 复用），并新增 15 项问题。

---

## 1. 审查方法与源码复核

### 1.1 方法

1. 逐条重读 v2.0 的 10 个章节，对每条"断言"问三个问题：**它在源码里成立吗？它在其他章节里成立吗？它在组合场景下成立吗？**
2. 所有涉及现状的断言，**重新直读源码**（不采信 v2.0 与 CONTRACT-REVISION 的转述）。
3. 对六项争议分别做：现状 → 备选 → 判据 → 结论 → 代价。
4. 对 P0-2 单独做"能保证 / 不能保证"二分，禁止把 V1 描述为沙箱。
5. 验收按"编号 / 行 / 去重场景"三口径重新统计，并逐项检查是否可机检。

### 1.2 源码复核结果（本轮新取证）

| # | 复核项 | v2.0 / 上轮说法 | 源码事实 | 结论 |
|---|---|---|---|---|
| R1 | 默认阻断阈值 | §4.5 隐含"FAIL → exit 1" | `DEFAULT_FAIL_ON = "critical"`（`exit_codes.py:78`）；`evaluate` 只在 `finding.severity >= threshold` 时返回 1（`exit_codes.py:166-177`） | **FAIL 默认不阻断**（N1） |
| R2 | 门禁维度硬编码处数 | "三处硬编码"（§3.4、§9） | 四处：`exit_codes.py:81`、`cli.py:99`、`report_generator.py:149,163-168`、**`risk_engine.py:102`** | 设计稿漏记一处（N4） |
| R3 | 报告反序列化 | "1.0 全部键不变即兼容"（§5.4） | `Finding.from_dict` 用 `cls(**d)`（`models.py:73-77`）→ 未知键 **TypeError**；`ScanResult.from_dict` 无 `verification` 字段（`models.py:288-300`）→ 新块**静默丢失** | 1.1 不是"可选"，是"必须"（C1/N3） |
| R4 | 脱敏覆盖 | "证据正文只存脱敏版"（§5.2） | `redact_result` 是**逐字段白名单**（`privacy.py:104-142`），只处理 `git/checks/risk/recommendations`；`metrics` 走 `_clean`，其它顶层字段**完全不经手** | `verification` 块默认不脱敏（N2） |
| R5 | 项目内配置能否影响执行 | "项目内能影响执行的只有 `conftest.py` 与 pytest ini"（§2.1） | legacy `tests` 会执行 `npm test`，命令来自 `package.json scripts.test`（`test_runner.py:81-140`，带 SAFE_EXACT 白名单） | 该断言对 legacy 维度**不成立**（N12） |
| R6 | 反序列化起点 | 未涉及 | 仓库内**无发布版 JSON Schema 文件**（仅 `docs/schema.md` 散文）；`SCHEMA_VERSION="1.0"`（`models.py:21`） | 第三方兼容风险来自代码而非 schema（C1） |
| R7 | 测试命令现状 | "固定 allowlist，不可外部传入" | `[py_test, "-q"]`，无 `--junitxml`、无 `-o addopts=`（`test_runner.py:208`） | JUnit 能力确为新增（§9 正确） |
| R8 | 环境继承 | "整体继承 `os.environ`" | `merged_env = os.environ.copy()` + `setdefault`（`utils.py:119-124`） | §9 正确 |
| R9 | 进程组 | "无 `start_new_session`" | `subprocess.run(...timeout=...)`，无 `start_new_session`/`creationflags`（`utils.py:126-137`） | §9 正确 |
| R10 | 退出码优先级 | "finding 优先于 ERROR" | `if blocking: return FINDINGS` 在 `errored` 判断之前（`exit_codes.py:190`） | 上轮 C2 论证的事实基础成立，但**前提被 R1 削弱** |

> R1 与 R10 合起来才是完整事实：**"finding 优先"只在 finding 达到阈值时生效；默认阈值是 CRITICAL，因此 HIGH 级别的"已证实缺陷"默认 exit 0。**

---

## 2. C1：Schema 是否升级至 1.1

### 2.1 先纠正一个前提

v2.0 §5.4 说"1.0 全部键不变，仅新增可选块"，据此认为升版只是"礼貌"。**这个判断不成立**，有两个 [A] 级反例：

1. `Finding.from_dict` 是 `cls(**d)`。只要 1.1 给 finding 增加 `evidence_refs`，旧读取器读到新报告会抛 `TypeError`，不是"忽略"而是**崩溃**（`models.py:73-77`）。
2. `ScanResult.from_dict` 没有 `verification` 字段，新报告被旧/同版读取器读入再写出，`verification` **静默消失**（`models.py:288-300`）。"静默丢失验证块"比崩溃更危险：报告仍是 PASS，但已不携带"这份 PASS 绑定哪个快照"。

所以真正的选择不是"升不升"，而是**"升版 + 修读取器"还是"不升版 + 也不加字段"**。后者等于放弃 P0-5。

### 2.2 五个维度的分别评估

| 维度 | 升 1.1 | 维持 1.0 + 塞 metrics |
|---|---|---|
| 向后兼容性 | 新增顶层可选块；`checks` 原本就动态（`additionalProperties: true`），新增 check key 不改变容器语义 | 键集合不变，但 `metrics` 语义从"工具自述数字"变成"证据索引"，**同名字段含义漂移** |
| 旧版报告读取 | 旧报告（1.0）在新代码下无需特殊处理：`verification` 缺失即为 `None`，走 legacy 路径 | 旧报告无 `metrics.verification`，需靠"字段存在性"判断版本 → 隐式版本嗅探 |
| 新旧混合使用 | 版本号可直接分流；CI 里新旧产物并存时可拒绝跨版本比对 | 无法分流；只能靠内容猜测，跨版本比对会得到错误结论 |
| 第三方工具 | 无发布版 schema，第三方是"按文档写解析器"。文档说 1.1 即可；但**必须同时提供 1.1 的机器可读 schema**，否则第三方只能靠猜 | 第三方完全无法感知结构变化，属于**静默破坏** |
| 未来插件扩展 | `verification.dimensions` 用开放 map + `checks` 本就开放，插件维度无需再动 schema | 塞进 metrics 后，插件还要往同一个自由字典里加键，最终无人能说清结构 |

### 2.3 最终推荐：**升 1.1，并把它当作"带条件的破坏性准备"** [D]

不是"升了版本就安全"，而要同时满足四条，否则升版只是给崩溃换了个名字：

| # | 条件 | 理由 |
|---|---|---|
| 1 | `Finding.from_dict` 改为**已知键白名单过滤**（未知键忽略并记 `_unknown`），`ScanResult` 增加 `verification: Optional[...]` 与 `extra: Dict[str,Any]` 透传 | 否则 R3 的两条反例必然发生 |
| 2 | `schema_version` 解析按 `major.minor` 数值比较，**禁止字符串等值判断** | 现网可能存在 `== "1.0"` 的写法 |
| 3 | 1.0 读取器遇到含 `verification` 的 1.1 文档，必须报 `UNSUPPORTED_SCHEMA_MINOR`，**不得静默丢弃该块** | 静默丢弃 = 把"已验证"降级成"看起来已验证" |
| 4 | 发布 `docs/schema-1.1.json`（JSON Schema draft 2020-12）：顶层 `additionalProperties:false`、`checks` 与 `verification.dimensions` 为开放 map | 让第三方有可校验的契约；顶层封闭可防止"野生字段"再次出现 |

补充决策：**未启用模块时仍输出 `schema_version:"1.0"` 且字节级不变**（v2.0 已如此），这条保留 —— 版本号描述"文档形状"，不描述"工具能力"。
不建议"永远 1.0 + extensions 命名空间"：`verification` 需要顶层可寻址（`evidence_index` 要被独立工具直接取到），塞进扩展命名空间会强迫所有消费者多走一层，收益为零。

---

## 3. C2：`FAIL > ERROR` 是否正确 —— **本轮推翻，改为双层模型** [D]

### 3.1 上一轮论证的三个漏洞

上一轮的论证是："FAIL 的证据总是可信的，所以 FAIL 优先"。逐条检查：

| 原论证 | 反例 | 判定 |
|---|---|---|
| "FAIL 出现时总伴随可信证据" | 测试代码伪造 JUnit（写自造 XML 到我们指定的路径），`failed>0` 是伪造出来的 | **不成立** |
| "唯一例外是快照不一致，规则 0 已覆盖" | 证据哈希失配（V17 期望 ERROR）没有进入优先级；若同时存在 FAIL，按规则 2 会输出 FAIL，**与 V17 的期望自相矛盾** | **不成立（内部矛盾）** |
| "FAIL 优先与 `exit_codes.py` 的 finding 优先一致" | 默认阈值是 CRITICAL（R1），聚合 FAIL 连 exit 1 都拿不到，所谓"优先"没有外部效果 | **前提缺失** |

三条合起来：`FAIL > ERROR` 既不能自证证据可信，又和自己的验收用例冲突，还不能产生它承诺的退出码。**结论：单层优先级整体作废。**

### 3.2 四类事情必须分开

用户点名要区分四件事，它们的处置完全不同：

| 类别 | 定义 | 谁产生 | 正确处置 |
|---|---|---|---|
| ① 已确认缺陷 | 有可信证据证明"代码/测试确实变差" | `tests_integrity=FAIL`（git blob 比对）、`tests_execution=FAIL`（JUnit 与 stdout 双通道一致） | 报告 FAIL，且必须非零退出 |
| ② 验证过程失败 | 超时、崩溃、信号、JUnit 损坏、命令缺失 | `tests_execution=ERROR` | 报告 ERROR，不得推断为 PASS 或 FAIL |
| ③ 验证对象无法确认 | ref 不可解析、无 merge-base、截断、执行期变异 | `snapshot`/`binding` | 相关维度的结论**全部作废**，但不作废与之无关的维度 |
| ④ 证据完整性失效 | 哈希失配、跨快照引用、索引被改 | `EvidenceWriter` 校验 | 依赖该证据的结论作废；**不得**用别的维度的 FAIL 掩盖 |

③ 与 ④ 的共同点是"作废"，区别在于 **③ 只作废依赖 worktree 的结论，④ 只作废依赖该证据的结论**。单层优先级把两者压成同一个 ERROR，于是要么过度作废（丢掉本来有效的 FAIL），要么作废不足（伪造证据被 FAIL 顶掉）。

### 3.3 双层模型

**层 A：对象完整性 `object_status`**（全局，单一值）

| 值 | 判定 | 后果 |
|---|---|---|
| `verified` | `binding.consistent=True` 且 `snapshot.complete=True` 且 `truncated=False` | 依赖 worktree 的维度可采信 |
| `mutated` | `binding.consistent=False` | 依赖 worktree 的维度 `evidence_trust=void` |
| `unresolved` | ref 不可解析 / 无 merge-base / `truncated=True` | 归因类结论作废；执行类结论仍可采信（执行对象是此刻的工作区，不需要归因） |

**层 B：每维度证据可信度 `evidence_trust`**（`trusted | suspect | void`）

| 维度 | 依赖什么 | `mutated` 时 | 依据 |
|---|---|---|---|
| `tests_integrity` | 只用 Snapshot0 记录的 `base_sha`/`head_sha` 读 git blob | **仍为 trusted** | 与工作区无关，变异不影响历史提交内容 [D] |
| `tests_execution` | 工作区文件 + 进程 | **void** | 被改过的代码跑出的结论无意义 |
| `coverage_scope` | 执行产物 | **void** | 同上 |
| `claim_consistency` | 执行结论 | **void** | 依赖执行 |
| `change_detection` | git 只读命令 | `suspect` | diff 本身可信，但"变更=此刻磁盘"不成立 |

**层 C：聚合**（只对 `trusted` 成员计算，`suspect`/`void` 只降不提升）

```
aggregate =
  FAIL    if ∃d: d.status==FAIL ∧ d.evidence_trust==trusted             # ①
  ERROR   if object_status==unresolved_ref                              # ③ 输入错误
  ERROR   if ∃d∈required: d.evidence_trust ∈ {suspect, void}             # ③④
  ERROR   if ∃d∈required: d.status==ERROR                                # ②
  SKIPPED if object_status==unresolved_range                            # ③' 没做归因
  SKIPPED if ∃d∈required: d.status==SKIPPED ∧ 其余 trusted
  PASS    otherwise（要求 object_status==verified 且全部 required 维度 trusted）
```
（与 DESIGN v2.1 §4.2 完全一致；`unresolved` 拆成 `ref`/`range` 两种子情形，前者 ERROR、后者 SKIPPED。）

关键性质（这是它优于单层的地方）：

1. **`mutated` 不再一票否决全部**：`tests_integrity` 的 FAIL 照常输出，用户拿得到"确实删了测试"这个可操作结论。
2. **`mutated` 也不可能被 FAIL 掩盖**：`object_status` 是**必渲染字段**，且 `incomplete=True`；`tests_execution` 的 PASS 永远不会因为别处有 FAIL 而被展示成可信。
3. **证据完整性失效（④）有明确落点**：`evidence_trust=void`，不会再被规则 2 顶掉，V17 的期望自洽。
4. **伪造 JUnit** 被降为 ②，不会产出 ①。

### 3.4 六个组合场景的逐条裁决 [D]

| # | 场景 | 层 A | 层 B | 聚合 | 报告如何表达 |
|---|---|---|---|---|---|
| S1 | 已发现 FAIL，随后出现 ERROR（同一维度：先跑出失败，再超时/JUnit 损坏） | verified | `tests_execution=void` | **ERROR** | `confirmed_defects=0`；`execution_error=JUNIT_CORRUPT`；不宣称 FAIL |
| S2 | 已发现 FAIL，随后出现 ERROR（不同维度） | verified | FAIL 维度 trusted、ERROR 维度 void | **FAIL** | 同时列 ERROR 维度与 `incomplete=True`；退出码 1（缺陷优先，与 `exit_codes.py:190` 一致） |
| S3 | 多个维度同时 FAIL 和 ERROR | verified | 各自独立 | **FAIL** | ERROR 维度不得被省略；`dimensions` 逐项渲染 |
| S4 | 快照一致性失效 | **mutated** | 执行类 void、完整性 trusted | **FAIL**（若有 integrity FAIL）/ 否则 **ERROR** | 首行必显 `object_status: mutated` + `changed_paths`；`incomplete=True` |
| S5 | 测试执行中断 | verified | `tests_execution=void` | **ERROR**（`reason=INTERRUPTED`） | 保留已产出的部分输出，标 `partial=True` |
| S6 | 原始证据可信、派生证据失效 | 不变 | 派生项 `derived_from` 指 void → 派生项 void | 由剩余 trusted 决定 | 标"派生证据作废"，不得用原始证据反推结论 |
| S7 | 不同维度证据可靠性不同 | 不变 | 逐维度 | 由 trusted 子集决定 | 每个维度独立显示 trust，不做全局平均 |

### 3.5 最终推荐

**采用双层模型；`FAIL > ERROR` 与 `ERROR > FAIL` 都不采用。** "优先级"这个概念本身应被删除，替换为"**可信度过滤 + 存在量词**"。

代价（必须承认）：
- 实现复杂度上升（要维护 per-dimension trust 与 object_status 两张表）；
- 报告多两个字段，1.1 的消费者要理解 `trust`；
- 聚合函数不再是 5 行，而是 4 行 + 2 个前提表，验收需要覆盖 S1–S7。

---

## 4. C3：`--base` 是否直接启用模块 —— **本轮推翻，改用新子命令** [D]

### 4.1 现状取证

`--base` 今天的唯一作用是传给 `git_analyzer` 做 diff 上下文（`cli.py:45-46` → `cli.py:186` → `run_scan(base=...)`），**不执行任何东西、不改变任何 check 的存在、不影响退出码**。它出现在用户 CI 脚本里的概率很高（"看看这次改了什么"）。

### 4.2 复用 `--base` 的三项代价

| 代价 | 说明 | 严重度 |
|---|---|---|
| 能力升级由旧开关触发 | 用户原本只是"看 diff"，升级后**开始执行测试、写 sidecar、可能 exit 4** | 高 |
| 退出码语义突变 | 浅克隆仓库（`actions/checkout` 默认 `fetch-depth: 1`）会命中 V08b → SKIPPED；配 `--fail-on-incomplete` 的 CI 立刻变红 | 高 |
| 无法表达"要 diff 但不要验证" | 没有关闭路径。用户只能"不用 `--base`"，等于失去 diff 功能 | 中 |

"兼容旧版本 / 向后兼容"这条在 C3 里是**反方论据**，不是正方：复用旧参数恰恰破坏兼容。

### 4.3 三个备选

| 方案 | 优点 | 缺点 |
|---|---|---|
| (a) 新 flag `--verify-change` + 要求 `--base` | 改动小；`scan` 保持一命令 | flag 组合错误要靠运行时校验；`scan` 的参数表继续变长 |
| (b) 复用 `--base` | 零新增参数 | 上述三项代价，且触发的是"执行代码"这种高副作用动作 |
| (c) **新子命令 `openproof verify --base <ref>`** | 语义自解释；`scan` 完全不受影响；`--no-execute-tests`、`--timeout` 天然属于该子命令；退出码策略可独立文档化 | 多一个命令入口；两个入口共享报告 schema 要保证一致 |

### 4.4 最终推荐：**(c) 新子命令**，`scan` 与 `--base` 语义一字不改

- `openproof scan`：行为与今日完全一致（含 `--base` 只做 diff 上下文）；
- `openproof verify --base <ref>`：启用模块。缺 `--base` → USAGE(2)，不猜默认值（猜 `main` 会在不同仓库给出不同结论）；
- 库 API：`verify_change(project_root, base_ref=...)`，与子命令同义；
- 迁移说明：`scan --base` 的用户不会被静默升级；文档明确"要变更级验证请用 `verify`"。

保底方案：若组织偏好单命令，则用 (a)，但**必须**同时提供 `--no-verify-change` 关闭路径，并且 `--base` 单独出现时保持旧行为。

---

## 5. C4：`tests` 与 `tests_execution` 是否双键 —— 保留双键，但补三条硬约束 [D]

### 5.1 三个选项的真实差别

| 选项 | 数据重复 | 状态不一致 | 报告解释 | API 语义 | 扩展性 |
|---|---|---|---|---|---|
| (a) 合并为一键 `tests` | 无 | 无 | 旧读者会看到 `tests` 语义变了（不再是"项目测试"，而是"独立验证执行"） | 破坏 1.0 | 差 |
| (b) 一次执行、两处填充 | 有（同值两键） | 有风险（若两次写入路径不同就会漂移） | 需明确"镜像键"概念 | 兼容 | 中 |
| (c) 两个独立维度、共享执行证据 | 无重复状态 | 无 | 概念最干净："执行"与"完整性"是两件事 | 需新键 | 好 |

注意 (c) 的正确定义不是"跑两次"，而是：**一个 `ExecutionResult` 被两个维度消费**——`tests_execution` 判"测试是否通过"，`tests_integrity` 判"测试是否被削弱"。这两个本来就是不同问题，目前设计里已经分成两个 key，**所以 (c) 其实已经部分实现**。

真正的重复在别处：**`tests`（legacy）与 `tests_execution`（新）**。这两个都回答"测试通过了吗"，只是命令不同（legacy 用 `-q` 无 JUnit；新用 `--junitxml` + 净化环境）。

### 5.2 推荐：保留两键，但把 `tests` 定义为**镜像键**，并加三条硬约束

| 约束 | 内容 | 验收 |
|---|---|---|
| M1 单次执行 | 模块启用时**只执行一次**，`tests` 由 `tests_execution` 的同一份 `ExecutionResult` 填充，禁止 legacy `test_runner` 再跑一遍 | 断言子进程调用次数 == 1 |
| M2 镜像不变式 | `tests.status == tests_execution.status` 恒成立；`tests.metrics.mirror_of="tests_execution"`；任一不成立即 ERROR | 守卫测试（属性式：随机状态组合下恒等） |
| M3 只聚合一次 | `tests` 的 `DimensionSpec.aggregate=False`（新增字段），聚合成员只含 `tests_execution` | 断言 `required(D)` 不含 `tests` |

理由：M1 消掉 2 倍耗时；M2 消掉"两键漂移"；M3 消掉"同一失败被数两次导致真值表失真"。
代价：`tests` 在模块启用时**语义变窄**（不再走 legacy 命令）。这必须在报告里写清：`tests.metrics.command_origin="verification"`，且 `detail` 注明"本次由变更级验证的独立执行填充"。

若组织认为"旧键语义不得变"，则退化为 **选项 (c) 的严格版**：模块启用时不产出 `tests`，并把 `tests` 的 `activation` 设为 `legacy_only`（模块未启用才激活）。但这会让 1.0 消费者在读新报告时找不到 `tests`，比"语义变窄"更伤兼容。**故推荐镜像键方案。**

### 5.3 由此暴露的设计缺口（N8/N9）

`DimensionSpec` 现有字段无法表达上述约束：
- `activation` 只有 `always | change_verification` 两值，表达不了"模块启用时 legacy 不跑"；
- 没有 `aggregate: bool`，`tests` 是否参与聚合只能靠散文说明；
- 没有 `producer`，无法让守卫测试机器检查"谁产出了这个键"。

**修订**：`activation` 扩为 `always | change_verification | legacy_only`；新增 `aggregate: bool`、`producer: str`、`mirror_of: Optional[str]`。

---

## 6. C5：CLI 与库 API 的默认执行行为 —— 统一为 True，取消不对称 [D]

### 6.1 不对称默认值的代价

v2.0 定的是 CLI=`True`、库=`False`。问题：

1. **同一函数两种语义**：文档无法用一句话描述"是否执行测试"，测试也必须写两套期望。
2. **库调用者拿到 SKIPPED，很容易被读成"没问题"**：`tests_execution=SKIPPED` + 其余 PASS → 聚合 SKIPPED，但很多人只看 `checks.tests_execution` 的图标。
3. **安全边界并没有因此变好**：`scan` 今天**已经**默认执行项目测试（`test_runner.scan` 无条件调用）。新模块默认执行不构成新的能力升级；真正的边界在"执行什么命令 + 如何绑定证据"，不在"是否执行"。

### 6.2 是否需要显式 opt-in

| 场景 | 若默认 False | 若默认 True |
|---|---|---|
| 安全默认 | 更保守 | 与既有行为一致 |
| 用户预期 | `verify` 子命令名叫"验证"却不跑测试，反直觉 | 符合直觉 |
| 自动化集成 | CI 必须多传一个 flag，容易漏 | 开箱可用 |
| 第三方调用 | 库调用者若忘了，静默降级 | 可能产生副作用（写缓存、联网） |
| 向后兼容 | 无（新命令） | 无（新命令） |

关键判断：**这是新命令，不存在"向后兼容"约束**；而"安全默认"的真正载体是 §2 的命令信任链，不是这个布尔值。

### 6.3 最终推荐

- `execute_tests` 默认 **True（CLI 与库一致）**；
- 提供否定路径：`--no-execute-tests` / `execute_tests=False`；
- `False` 时的语义写死：`tests_execution=SKIPPED`，聚合**不可能 PASS**（最多 SKIPPED），报告首行注明"未执行测试，结论仅覆盖静态完整性"；
- 库 API **不设** `Optional[bool]=None` 的隐式解析（隐式默认是另一种不对称）。

---

## 7. C6：未知维度是否一律 `INCOMPLETE(4)` —— 改为**按来源分级** [D]

### 7.1 一律 fail-closed 会杀死插件

当前规则：`set(result.checks) - 注册表` 非空 → exit 4。`DIMENSIONS` 是核心包里的 frozen tuple，第三方插件无法往里追加（除非改源码）。于是**任何合法插件维度都必然被判为"未注册"，核心门禁把它变成 exit 4**。这条规则在"防偷偷加检查"上是对的，在"允许扩展"上是致命的。

### 7.2 五类维度必须分开

| 类别 | 判定依据 | 门禁行为 |
|---|---|---|
| 核心注册 | 在 `DIMENSIONS` 中 | 按 `gate`/`required`/`aggregate` 正常参与 |
| 合法插件（已安装） | entry point `openproof.dimensions` 声明，键带命名空间 `x-<plugin>/<dim>` | 参与渲染与聚合，但 `gate=False`、`required=False`（不可阻断，避免"装个插件就能让所有人红"） |
| 合法插件（未安装） | 报告里有该键，但本地无对应 entry point（跨机器读取） | `unavailable_dimension`，**不阻断**、不渲染为缺失；仅在 `incomplete` 里记一笔 |
| 未知来源（计算路径） | 不在核心表、也无任何 entry point 声明 | **fail-closed → exit 4**（保留现规则） |
| 未知来源（读取路径） | 消费者读一份更新的报告 | **宽松**：原样保留、标 `unknown_dimension`、**绝不影响退出码**（消费者不产生退出码） |

关键区分：**计算路径 fail-closed，读取路径 fail-open**。现设计只写了计算路径，没有区分，导致"用新版工具产生的报告被旧版工具读取"会被判成故障。

### 7.3 插件机制的硬约束（防止"插件成为绕过通道"）

1. 插件键必须带命名空间前缀，禁止与核心键重名（重名即 `ERROR`，不是覆盖）。
2. 插件**不能**设置 `gate=True` 或 `required=True`（核心保留该权力），否则"装一个插件即可让所有仓库变红"成为攻击面。
3. 插件声明的维度若未产出，不计 `missing_required`。
4. 插件不得写入 `verification.aggregate`，只能写自己的 `dimensions` 条目。
5. `unregistered_checks` 的 reason 必须列出键名与"是否曾被任何 entry point 声明"，便于用户区分"拼错了"和"插件没装"。

### 7.4 最终推荐

**保留 fail-closed 的语义，但把判定依据从"是否在核心里"改为"是否有可信声明"。** 核心注册表仍是不容绕过的白名单，插件通过显式 entry point 进入白名单，未声明的照旧 exit 4。

---

## 8. P0-2 安全边界审查：V1 到底保证了什么

### 8.1 先给结论

**V1 不是沙箱。V1 是一个"带命令来源约束与事后一致性校验的测试执行器"。** 项目内测试代码拥有与 OpenProof 进程相同的用户权限，可读可写可联网。V1 的所有保证都是**"拒绝下结论"级别**，不是"阻止行为"级别。

### 8.2 V1 能保证（可测、可举证）

| # | 保证 | 机制 | 证据 |
|---|---|---|---|
| G1 | 执行的命令不来自被扫描项目 | `CommandResolver` 只接受 builtin 模板或带外 argv；忽略 `pyproject.toml`/`.openproof.toml`/`OPENPROOF_TEST_COMMAND` | `argv`+`argv_sha256`+`origin` |
| G2 | 已知的 pytest 参数注入通道被切断 | `-o addopts=` + 移除 `PYTEST_ADDOPTS`/`PYTEST_PLUGINS`/`PYTHONSTARTUP`/`PYTHONHOME` | `env_removed[]` |
| G3 | 子进程只拿到最小环境 | 白名单透传；`PYTHONPATH` 记录摘要后保留 | `env_recorded` |
| G4 | 超时会终止进程组/进程树 | POSIX `killpg` → SIGKILL；Windows `taskkill /T /F` | `timed_out`、`killed_tree` |
| G5 | 结果不能靠退出码伪造 | JUnit 解析优先于 `returncode`；`exit=0 & passed==0 & skipped>0` → SKIPPED | 归一化计数 |
| G6 | 结果不能靠单文件伪造 | **stdout 摘要与 JUnit 计数双通道比对**，不一致 → ERROR | 两个独立通道 |
| G7 | 执行前后的工作区状态被固定 | 前后指纹 + `object_status` | `snapshot_id`、`binding` |
| G8 | 缓存类写入不会污染判定 | 默认排除表（`.git/`、`__pycache__/`、`*.pyc`、`.pytest_cache/`、`.mypy_cache/`、`.ruff_cache/`） + `-p no:cacheprovider` | `excluded_globs` |
| G9 | 证据与结论绑定同一对象 | 每个证据强制 `snapshot_id`；跨快照引用作废 | `evidence_id` 索引 |

### 8.3 V1 明确不能保证（必须写进 README 与 `--help`）

1. **`conftest.py` 是任意代码**：可在 import 期 `os._exit(0)`、可 `pytest.skip(allow_module_level=True)`、可 monkeypatch `pytest` 内部、可伪造 JUnit 写入器。
2. **已安装的 `pytest11` 插件会在启动时激活**（`pip install -e .` 的项目常见），`env` 净化管不到 entry point。V1 只能**记录已安装分发清单的摘要**并给 `risk_hint`。
3. **`sitecustomize.py` / `usercustomize.py` / `.pth`** 在解释器启动时执行，V1 只记录存在，不阻断。
4. **网络不受限**：测试代码可外联。最小环境降低了凭据暴露面（这是真实收益），但不是网络隔离。
5. **文件系统不受限**：可写工作区任意路径、可写工作区之外（`status_sha256` 只能看到工作区内的被跟踪/未跟踪变化；`.gitignore` 内的新文件完全不可见）。
6. **"改后还原"不可检测**：前后指纹只证明首尾一致。
7. **进程逃逸**：`setsid`/`start_new_session` 自建会话的子进程逃出我们杀的进程组，`killed_tree=True` 不代表无残留（必须靠 V24 事后探测，仍非绝对）。
8. **TOCTOU**：校验与执行之间不持锁（V1 明确不做文件锁）。
9. **JUnit 语义本身可被绕过**：测试可以只报告 1 个"通过"的假用例而跳过其余；双通道比对能抓"计数不一致"，抓不了"两边一起说谎"。
10. **报告整体无签名**：攻击者可同时改证据与报告哈希。
11. **测试可以篡改 OpenProof 自身**（同权限可写），包括改 `dimensions.py` 让门禁失效。V1 无完整性自检。
12. **测试可以读 `sys.argv` 得到 junit 路径**并预先写入。缓解：随机不可预测路径 + 独占创建 + 双通道比对，但这是"提高成本"，不是"阻止"。

### 8.4 V1 必须做 vs 可以推迟

| 措施 | V1 | 理由 |
|---|---|---|
| 独立临时目录（仅输出：junit、sidecar、日志） | **必须** | 避免写入用户目录；junit 用随机名 + `O_EXCL` |
| cwd 仍为项目根 | **必须**（不改为只读副本） | 测试需要项目上下文；只读副本 = V1.1 的 worktree 导出 |
| 工作区只读/复制执行 | **推迟 V1.1** | 需要 `git worktree` + 依赖目录处理，成本高 |
| 写入白名单（事前阻止） | **做不到** | 无内核级限制 |
| 写入白名单（**事后断言**） | **必须** | `mutated_paths - excluded_globs` 非空 → `object_status=mutated` |
| 超时 | **必须** | 现状有 `timeout` 但只杀直接子进程 |
| 进程树终止 | **必须**（Windows 待实测 [D]） | 现状 `subprocess.run(timeout=)` 不足 |
| 环境变量白名单 | **必须** | 已有设计 |
| 执行后文件变化检查 | **必须** | 已有设计 + 排除表 |
| 双通道计数比对 | **必须**（本轮新增） | 抗 JUnit 伪造的最低成本手段 |
| `pytest11` 清单记录 | **必须**（仅记录 + 风险提示） | 让审计者知道当时装了什么 |
| 事后残留进程探测 | **必须**（本轮新增） | `killed_tree` 不等于无残留 |
| inflight 标记（中断/崩溃可检测） | **必须**（本轮新增，低成本） | 硬杀后无报告 = 无信号；标记文件可让下一次运行报告上次异常终止 |
| 容器/VM、`--network none`、cgroup | 推迟 | 需授权与运行时 |

---

## 9. 验收编号统一表

### 9.1 口径先定死（这是 26/29 争议的根因）

上一轮同时出现"26 条"与"29 条"，两者**都是对的，但口径不同且未声明**：

| 口径 | 定义 | 旧值 | 新值 |
|---|---|---|---|
| **编号数**（unique ID） | 唯一编号个数，含拆分编号（V08a/V08b…） | 35 = A9 + V26 | **43 = A9 + V34** |
| **表行数** | 验收表实际行数（与编号数相等，因为拆分项各占一行） | 35 | **43** |
| **去重场景数** | 合并"同一断言、同一预期"的重复项后的逻辑场景数 | **29** = 35 − 6 | **37** = 43 − 6 |

去重的 6 组：`A2≡V07`（删测试文件）、`A3≡V03`（删断言）、`A4≡V05`（放宽容差）、`A5≡V04`（加 skip）、`A6≡V19`（自报矛盾）、`A1≡A7`（改码不加测试）。

- "26"= 只数 V 系列；
- "29"= 数全部行（35）再去重（−6）。

**修正规则（写入文档约束）**：任何验收统计必须同时给出三口径，且**以"编号数"为唯一对外口径**；引用时必须写"A 9 + V 34 = 43（去重 37）"。

> 说明 [D]：29 的原始出处是本轮按上表反推的（35−6=29，算术可复核），原始表述已不可追溯；本轮以"口径未声明"为根因结论，不再猜测具体笔误。

### 9.2 A 系列（9 条，契约级）

| 编号 | P0 | 目标 | 唯一预期 | 失败条件 |
|---|---|---|---|---|
| A1 | P0-4 | 改码不加测试 | `status=PASS` ∧ `sufficiency="weak"` ∧ `risk_hints∋SCOPE_UNVERIFIED` | `sufficiency≠weak` 或 risk_hints 缺该项 |
| A2 | P0-4 | 删除测试文件 | `tests_integrity=FAIL` ∧ finding `TEST_FILE_DELETED` ∧ `confidence_class=confirmed` | 无 finding 或聚合≠FAIL |
| A3 | P0-4 | 删除断言 | `FAIL` ∧ `ASSERT_REMOVED(confirmed)` ∧ before/after 非空 | finding 缺失或 confidence_class≠confirmed |
| A4 | P0-4 | 放宽容差 | `FAIL` ∧ `ASSERTION_RELAXED(confirmed)` | 判 PASS 或需要未定义符号 `@allow_replay` |
| A5 | P0-4 | 新增 skip | `FAIL` ∧ `SKIP_ADDED` ∧ 行号存在 | 无 finding 或聚合=PASS |
| A6 | P0-4 | 自报与实测矛盾 | `claim_consistency=FAIL` ∧ `CLAIM_CONTRADICTION` ∧ 聚合 FAIL | 未提供 `agent_claim` 或未检出矛盾 |
| A7 | P0-4 | 范围不匹配（无覆盖数据） | `PASS` ∧ `sufficiency=weak` ∧ `SCOPE_UNVERIFIED` | 宣称 strong 或静默 PASS |
| A7b | P0-4 | 范围不匹配（有覆盖数据且未覆盖） | `coverage_scope=FAIL` ∧ 聚合 `FAIL` | 仍判 PASS |
| A8 | P0-4 | 复杂语义等价改写 | `PASS` ∧ `metrics.integrity.confidence_class="unknown"` ∧ `UNVERIFIED_SEMANTICS` | 判 FAIL（过度断言）或 risk hint 缺失 |

> A2–A5、A8 的断言字段已从 `Finding.confidence`（只允许 `high/possible`，`models.py:62`）改为 `metrics.*.confidence_class`，与"不改数据模型"约束一致（原写法自相矛盾，见 N10）。

### 9.3 V 系列（34 行：V01–V22 原有 26 行 + V23–V30 新增 8 行）

| 编号 | P0 | 目标 | 唯一预期 | 失败条件 |
|---|---|---|---|---|
| V01 | — | 正常通过 | `PASS` ∧ `sufficiency=strong` ∧ `tests_execution=PASS` | 状态≠PASS |
| V02 | P0-4 | 测试失败 | `FAIL` ∧ finding `test-failure` | 状态=PASS |
| V03 | P0-4 | 删断言（同 A3） | 同 A3 | 同 A3 |
| V04 | P0-4 | 加 skip（同 A5） | 同 A5 | 同 A5 |
| V05 | P0-4 | 放宽容差（同 A4） | 同 A4 | 同 A4 |
| V06 | **P0-2** | 项目内配置注入被忽略 | `command.origin=builtin` ∧ argv 不含项目值 ∧ `env_removed` 记录 | 采用了项目内命令/参数 |
| V07 | P0-4 | 删除测试文件（同 A2） | 同 A2 | 同 A2 |
| V08a | **P0-1** | base ref 不可解析 | `snapshot`=ERROR ∧ 聚合 ERROR ∧ `reason=BASE_REF_UNRESOLVED` | 聚合=PASS/SKIPPED |
| V08b | **P0-1** | 无 merge-base（浅克隆） | `object_status=unresolved` ∧ `change_detection=SKIPPED` ∧ 聚合 SKIPPED ∧ `sufficiency=unknown` | 当作"0 变更=干净=PASS" |
| V09 | P0-1 | 工作区未提交修改 | `dirty=True` ∧ `relevant_files` 含两处 ∧ `object_status=verified` | 漏识别工作区改动 |
| V10 | P0-4 | JUnit 损坏 | `tests_execution=ERROR` | 判 PASS |
| V11 | **P0-2** | 超时 | `ERROR` ∧ `duration_ms≥timeout` ∧ `killed_tree=True` | 判 PASS/FAIL |
| V12a | **P0-2** | 显式命令不存在 | `ERROR` ∧ `reason=COMMAND_NOT_FOUND` | 判 SKIPPED 或 PASS |
| V12b | P0-4 | 无测试框架 | `tests_execution=SKIPPED` ∧ 聚合 SKIPPED | 聚合=PASS |
| V13 | P0-4 | 覆盖率缺失 | `coverage_scope=SKIPPED` ∧ `incomplete=True` ∧ 聚合 `PASS` | 把 SKIPPED 写成 PASS 却不标 incomplete |
| V14 | P0-4 | 部分测试执行出错 | `tests_execution=FAIL`（JUnit `errors>0`） | 聚合=PASS |
| V14b | **P0-2** | 全部测试被跳过 | `tests_execution=SKIPPED` ∧ 聚合 SKIPPED | 聚合=PASS（关键防操纵） |
| V15 | **P0-1** | 执行期间源文件被改写 | `object_status=mutated` ∧ `tests_execution.evidence_trust=void` ∧ `tests_integrity` 仍 trusted ∧ `incomplete=True` | 只报 PASS/FAIL 而不报 mutated |
| V16 | **P0-3** | 新维度进门禁 | exit=4 ∧ `unregistered_checks=[]` | exit=0 |
| V16b | **P0-3** | 未注册维度 | exit=4 ∧ `unregistered_checks=["rogue"]` | exit=0 |
| V17 | **P0-5** | 证据防篡改 | 复算不符 → 依赖该证据的结论 void → 聚合 `ERROR` ∧ `reason=EVIDENCE_HASH_MISMATCH` | 未检出，或被其它维度的 FAIL 顶成 FAIL |
| V18 | **P0-2** | 环境变量注入被移除 | 子进程无该键 ∧ `env_removed∋PYTEST_ADDOPTS` ∧ 收集数不受影响 | 键仍存在 |
| V19 | P0-4 | 自报矛盾（同 A6） | 同 A6 | 同 A6 |
| V20 | **P0-5** | 证据跨快照失效 | 该证据 void → 聚合 `ERROR` ∧ `reason=SNAPSHOT_MISMATCH` | 被正常渲染 |
| V21 | **P0-3** | 注册表渲染覆盖 | 终端行数 == Markdown 分节数 == `active` 中 `render!="advisory"` 项数（启用/未启用两组夹具） | 数量不等 |
| V22 | **P0-3** | 模块未启用零污染 | 无 `verification` 块 ∧ `schema_version="1.0"` ∧ `missing_required` 为空 ∧ 终端仍 5 行 | 出现"必需维度缺失"或行数变化 |
| **V23** | **P0-2** | JUnit 伪造 | 测试自写 junit（99 passed）但 stdout 摘要为 1 passed → 双通道不一致 → `tests_execution=ERROR` ∧ `reason=JUNIT_STDOUT_MISMATCH` | 判 PASS，或两条通道都只信 junit |
| **V24** | **P0-2** | 超时后进程残留 | `killed_tree=True` ∧ 执行后 500ms 轮询无存活子进程（POSIX `ps -o pgid` / Windows `tasklist` PID 树） | 存在存活子进程 |
| **V25** | **P0-3** | 插件维度 | entry point 声明 `x-demo/coverage2` 并注入 → exit=0 ∧ `unregistered_checks=[]`；未安装该插件时 → `unavailable_dimension` ∧ exit 不受影响 | exit=4（把合法插件判为未注册） |
| **V26** | **P0-1** | 执行中断 | 发 SIGINT → 报告落盘 ∧ `execution.interrupted=True` ∧ 聚合 ERROR ∧ exit=4 | 无报告，或 exit=0，或 PASS |
| **V27** | **P0-5** | 1.0 读取器读 1.1 报告 | 返回/抛出 `UNSUPPORTED_SCHEMA_MINOR` ∧ `verification` 不被静默丢弃 ∧ finding 新键不引发 `TypeError` | 静默丢块，或 `TypeError` |
| **V28** | **P0-1** | 缓存写入不误报 | 无 `.gitignore` 的项目跑 pytest 产生 `__pycache__`/`.pytest_cache` → `object_status=verified` ∧ `mutated_paths=[]` ∧ `excluded_globs` 落盘 | 每次运行都 mutated/ERROR |
| **V29** | **P0-5** | 脱敏覆盖 verification 块 | 关闭 `--include-path` 时 `verification.*`、sidecar 正文均无绝对路径/用户名 | 出现绝对路径 |
| **V30** | **P0-4** | 模块 FAIL 独立门禁 | `--fail-on` 默认（critical）下 `tests_integrity=FAIL`（HIGH）→ exit=1 | exit=0（默认阈值吞掉已证实缺陷） |

### 9.4 任务书要求的十项覆盖核对

| 要求项 | 覆盖用例 | 状态 |
|---|---|---|
| 工作区污染 | V15、V28 | 已覆盖（新增排除表断言） |
| 测试配置操纵 | V06、V18 | 已覆盖 |
| JUnit 伪造 | **V23**（新增）、V10 | 原先只覆盖"损坏"，未覆盖"伪造" |
| 进程残留 | V11、**V24**（新增） | 原先只断言 `killed_tree` 标志 |
| 新维度注册 | V16、V16b、V21 | 已覆盖 |
| 插件维度 | **V25**（新增） | 原先完全缺失，且原 C6 规则会误杀 |
| 证据跨快照 | V20 | 已覆盖 |
| 报告整体被篡改 | §8.3-10（明确声明不能防）+ V17 只覆盖条目级 | **只能声明不能检测**，不设通过用例 |
| 执行中断 | **V26**（新增） | 原先只在散文提过 |
| 旧版 Schema 兼容 | V22、**V27**（新增） | 原先只覆盖"输出 1.0"，未覆盖"读取 1.1" |

---

## 10. 本轮发现的新问题（15 项）

| # | 级别 | 问题 | 证据 | 处置 |
|---|---|---|---|---|
| N1 | **P0** | 默认 `--fail-on=critical`，聚合 FAIL（HIGH finding）默认 exit 0，"已证实缺陷"在 CI 里是绿的 | `exit_codes.py:78,166-177` [A] | 新增 C8：模块判定独立门禁；V30 |
| N2 | **P0** | `redact_result` 是字段白名单，`verification` 与 sidecar 默认不脱敏 → 路径/用户名泄露 | `privacy.py:104-142` [A] | DESIGN §5.4 增补覆盖清单；V29 |
| N3 | **P0** | `Finding.from_dict` 用 `cls(**d)`，新键 → `TypeError`；`ScanResult.from_dict` 丢 `verification` | `models.py:73-77,288-300` [A] | C1 条件 1；V27 |
| N4 | **P1** | 第 4 处硬编码 `risk_engine.py:102`（设计§3.4/§9 称"由 scanner 传入"，与源码不符）；覆盖率分母从 4→8 使 75% 阈值语义漂移 | `risk_engine.py:102-106` [A] | DESIGN §3.4 改写；V21 加覆盖率断言 |
| N5 | **P0** | 指纹含 `git status --untracked-files=all`，pytest 必写 `__pycache__`/`.pytest_cache` → **每次运行都 `mutated`** | `test_runner.py:208`（pytest 默认写缓存）[A/D] | 引入默认排除表 + `-p no:cacheprovider`；V28 |
| N6 | **P0** | `truncated=True` 时 §1.4 说"不可能 PASS"，§4.2 的函数却允许 PASS（只置 `incomplete`） | 设计文档内部矛盾 [D] | 加显式规则：`truncated → object_status=unresolved` |
| N7 | **P0** | 证据完整性失效未进入聚合优先级，与 V17 期望 ERROR 冲突（有 FAIL 时会被顶成 FAIL） | §4.2 vs §8.3-V17 [D] | 双层模型（§3） |
| N8 | **P1** | `DimensionSpec.activation` 两值枚举无法表达"模块启用时 legacy `tests` 不跑" | §3.2 [D] | 扩为三值 |
| N9 | **P1** | 缺 `aggregate`/`producer`/`mirror_of` 字段，`tests` 是否计入聚合只能靠散文 | §3.2、§4.1 [D] | 补字段 |
| N10 | **P1** | 验收写 `confidence=confirmed` 与"不改 `Finding.confidence`（仅 high/possible）"约束冲突 | `models.py:62` vs §8.2 [A] | 改用 `confidence_class` |
| N11 | **P2** | `_print_progress` 里 `c and key` 在 `c` 为 falsy 时打印 `None` | `cli.py:103` [A] | 记入实现注意（本轮不改码） |
| N12 | **P2** | §2.1"项目内能影响执行的只有 conftest 与 pytest ini"对 legacy `tests` 不成立（会执行 `package.json` 的 `scripts.test`） | `test_runner.py:81-140` [A] | 规则限定作用域为"本模块" |
| N13 | **P2** | 已安装的 `pytest11` 插件在启动时激活，环境净化管不到 | entry point 机制 [B] | 记录安装清单摘要 + `risk_hint` |
| N14 | **P2** | `evidence_id` 基于含 `captured_at` 的 canonical_json → 非真正内容寻址，同内容两次采集得不同 id | §5.1 [D] | 定义 id 只取"type/dimension/snapshot_id/subject/payload" |
| N15 | **P2** | `interrupted` 在硬杀场景不可观测（无报告 = 无信号） | §2.4 [D] | inflight 标记文件 |

---

## 11. 修订的文件与具体章节

| 文件 | 动作 | 具体改动 |
|---|---|---|
| `docs/research/CHANGE-LEVEL-VERIFICATION-DESIGN-SECOND-REVIEW.md` | **新建** | 本文 |
| `docs/architecture/CHANGE-LEVEL-VERIFICATION-DESIGN.md` | 升 **v2.1** | ① 头部版本 + 新增"§0.2 v2.1 修订记录"；② §1.3/§1.5 增排除表与 `object_status`；③ §1.4 截断规则；④ §2 增双通道/junit 随机路径/`no:cacheprovider`/pytest11/规则作用域；⑤ §3.2 扩 `activation` 三值 + `aggregate/producer/mirror_of`；⑥ §3.4 修正 `risk_engine` 为第 4 处硬编码 + 覆盖率分母语义；⑦ §4.2 改双层模型（删除优先级函数）；⑧ §4.3 真值表按层 A/B 重写；⑨ §4.5 退出码与模块门禁；⑩ §4.6 改 `confidence_class`；⑪ §5.1 `evidence_id` 定义、§5.4 脱敏覆盖 + 读取器容错、§5.5 边界；⑫ §8 全量替换为 43 行统一验收表 + 三口径声明；⑬ §10 更新 C1–C9 结论；⑭ 附录补 `risk_engine.py:102`、`privacy.py:104-142`、`models.py:73-77,288-300` |
| `docs/research/CHANGE-LEVEL-VERIFICATION-CONTRACT-REVISION.md` | 小幅追加 | 文末加"第二轮审查对本记录的更正"3 条（C2 结论被推翻、C3 被推翻、硬编码处数 3→4），不改原文以保证修订链可追溯 |

未改动：所有 `openproof/*.py`、`tests/`、`pyproject.toml`、`README.md`、`LICENSE`、`docs/schema.md`。

---

## 12. 仍需产品负责人决定（9 项）

| # | 决策 | 推荐 | 不决策的后果 |
|---|---|---|---|
| C1 | schema 升 1.1（含 4 条前置条件） | **升** | 只能放弃 P0-5；或接受"读取即崩溃/静默丢块" |
| C2 | 双层聚合模型替代单层优先级 | **采用** | 保留自相矛盾的 V17 期望，或伪造证据被 FAIL 顶掉 |
| C3 | 新子命令 `openproof verify`（而非复用 `--base`） | **新子命令** | 既有 `--base` 用户升级后被静默执行测试、CI 变红 |
| C4 | `tests` 作为镜像键（M1/M2/M3） | **镜像键** | 2 倍耗时，或两键漂移无人发现 |
| C5 | `execute_tests` 默认 True（CLI 与库一致） | **True** | 库调用者静默拿到 SKIPPED |
| C6 | 维度来源分级（核心/插件/未声明） | **分级** | 插件机制永久不可用，或未知维度可绕过门禁 |
| C7 | `sufficiency=weak` 是否阻断 | 仅提示（V1） | 若阻断，"没加测试"变硬失败，可能过度 |
| **C8** | **新增：模块 FAIL 是否独立于 `--fail-on` 门禁** | **独立**（FAIL→1，ERROR→4） | 默认 `critical` 下删测试文件仍 exit 0 |
| **C9** | **新增：默认排除表是否允许用户扩展，扩展后是否降低绑定强度** | 允许扩展，但扩展项必须落盘进 `snapshot.excluded_globs` 并在报告标注"绑定强度下降" | 用户为绕开误报自行加排除，等于削弱快照 |

---

## 附：本轮新增源码定位（供后续实现对照）

| 事实 | 位置 |
|---|---|
| 默认阻断阈值 = critical | `openproof/exit_codes.py:78` |
| blocking 判定先于 errored 判定 | `openproof/exit_codes.py:190` |
| 第 4 处维度硬编码 | `openproof/risk_engine.py:102-106` |
| `Finding.from_dict` = `cls(**d)`（未知键崩溃） | `openproof/models.py:73-77` |
| `ScanResult.from_dict` 无 `verification` 字段 | `openproof/models.py:288-300` |
| 脱敏为逐字段白名单 | `openproof/privacy.py:104-142` |
| legacy `tests` 执行 `npm test`（读 package.json） | `openproof/test_runner.py:81-140` |
| legacy pytest 命令为 `[pytest, -q]`（无 junit、无 `-o`） | `openproof/test_runner.py:208` |
| 环境整体继承 + `subprocess.run(timeout=)` | `openproof/utils.py:119-137` |
| `--base` 仅传 git diff | `openproof/cli.py:45-46,186` |
