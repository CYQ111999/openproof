# OpenProof 多模块架构独立性审查报告

- 文档类型：架构审查（**反向审查，不为既有结论辩护**）
- 审查日期：2026-12-13
- 审查对象：
  - `docs/architecture/OPENPROOF-MULTI-MODULE-ARCHITECTURE.md`（本文同批产出的平台设计）
  - `docs/architecture/CHANGE-LEVEL-VERIFICATION-DESIGN.md`（v2.1，第一个模块）
  - `UNIFIED_PLATFORM_ARCHITECTURE.md` / `TASK_CENTER_AND_DASHBOARD.md` / `MODULAR-ARCHITECTURE-PROPOSAL.md`（旧平台文档）
- 审查方式：**直读源码 + 直读设计文本交叉验证**，不做代码推断；本轮**不运行任何代码**（禁止）
- 证据等级：[A] 源码/实测；[B] 已有研究结论；[D] 设计判断；[H] 未验证假设

---

## 0. 审查方法（可复核）

| 手段 | 具体做法 | 为什么这样做 |
|---|---|---|
| 源码对照 | 逐条核 v2.1 引用的行号与语义（`exit_codes.py:78/81`、`cli.py:99-103`、`report_generator.py:149,163-168`、`risk_engine.py:102-106`、`models.py:22-29,61,73-77,288-300`、`privacy.py:104-142`、`test_runner.py:208`、`utils.py:119-137`） | 上一轮已发现 4 处文档与源码不符；本轮继续抽检 |
| 内部一致性 | 把 v2.1 的 §1.3 指纹算法 × §1.3b 排除表 × §4.2 聚合规则 三者求交 | 规则之间是否存在隐藏矛盾，只能靠交叉求交发现 |
| 平台化压力测试 | 假设"再接入 3 个模块"，逐条问"这条设计还成立吗" | 单模块正确 ≠ 多模块可扩展 |
| 反向举证 | 主动找"如果在平台上这么做会怎样"的反例 | 避免只用 v2.1 自己的假设证明 v2.1 |

---

## 1. 总体结论

**评级：B（可作为平台标准模块，但必须先修 4 个 P0，并裁决 1 项契约形状）**

三条硬结论：

1. **架构方向成立**：v2.1 的核心资产（快照绑定、双层聚合、内容寻址证据、维度注册表）恰好是平台最缺的四样东西，且它们的**语义**是可复用的。
2. **但不能整体外溢**：`DimensionSpec`、`object_status`、`Snapshot` 一旦成为平台概念，会把"对话模块""工作流模块"强行塞进"验证模块"的数据模型——这正是用户明确反对的。
3. **有一处源码级矛盾必须先修**（F1）：v2.1 §1.3b 声称用排除表解决"每次运行都判 mutated"的结构性误报，但 §1.3 的 `status_sha256` 对 `git status` **原始字节**取哈希，排除表在算法上无法作用于它。**该修复在纸面上不成立**。

---

## 2. 审查发现（F1–F16）

### F1 [P0] 排除表与 `status_sha256` 定义冲突：结构性误报未被真正修复

| 项 | 内容 |
|---|---|
| 位置 | v2.1 §1.3（指纹 header）、§1.3b（排除表规则 1） |
| 事实 [D，文本内证] | §1.3 定义 `status_sha256 = sha256(git status --porcelain=v1 -z --untracked-files=all 的**原始字节**)`，且它是 `fingerprint` 的组成部分；§1.3b 规则 1 又写"排除表**只影响指纹与 `mutated_paths` 的计算**" |
| 矛盾 | `status_sha256` 属于指纹。若它取原始字节，则 `.pytest_cache/` 这类新出现的未跟踪文件**必然**改变 `status_sha256`，排除表无论怎么配都无法阻止 `consistent=False` |
| 后果 | §1.3b 开头诊断的"新项目/临时夹具每次运行都 ERROR"**依旧存在**；且这次误报会被记为"工作区被动过"，属**假阳性安全问题**，比原 bug 更糟（用户会开始忽略 ERROR） |
| 触发条件 | 项目**没有** `.gitignore`（或被验证的临时夹具目录）且跑 pytest |
| 建议 | 二选一并写死：**(a)** `status_sha256` 改为对 `git status` 输出**按行过滤排除模式后**的字节取哈希，并在 header 记 `status_filter_version`；**(b)** 保留原始字节哈希，另设 `status_sha256_filtered` 参与指纹，`status_sha256` 仅作审计字段。推荐 (a)，因为"参与指纹的东西必须与判定口径一致" |
| 未验证 | 本轮禁止运行代码，未做实证；此结论为**文本内证**，建议编码首日以夹具 `V28` 复现确认 |

> 这条是本次审查最重要的发现：它不是"文档写得不够清楚"，而是**同一份文档里两个算法约定互斥**。任何基于 §1.3b 的验收（V28"缓存写入不误报"）在实现时会直接失败。

### F2 [P0] `gate=False` 不等于"不能影响裁决"——它不是可推广的性质

| 项 | 内容 |
|---|---|
| 位置 | v2.1 §3.3-5（插件硬约束"不得设 `gate=True`"）× §4.2 层 C 规则① |
| 事实 [D] | 规则①为 `FAIL if ∃d ∈ D: d.status==FAIL ∧ d.evidence_trust==trusted`，遍历的是**聚合成员 D**，不是 `gate=True` 的维度 |
| 现状是否出错 | **否**。当前 `D` 是封闭集合（`{change_detection} ∪ {tests_integrity, tests_execution} ∪ {coverage_scope, claim_consistency}`），第三方维度进不去，所以今天安全 |
| 平台化后是否成立 | **不成立**。只要将来的 D 变成"所有已注册的聚合成员"，插件维度就能以 `aggregate=True` 身份，用一条 trusted FAIL 把整体判成 FAIL——**绕过"不得 gate"的全部约束，且完全合法** |
| 结论 | "gate=False ⇒ 无法影响裁决"是**当前封闭集合的偶然性质**，不是设计保证。把它写进平台契约会留下一个后门 |
| 建议 | 用**类型**而不是约定来保证：`ResultRow`（平台视图对象）**不带** `gate/required/aggregate` 字段（见 ARCHITECTURE §4.2）；聚合成员资格由**宿主**按 `capability.gate` 决定，模块无法声明 |
| 评级理由 | 不是 v2.1 的 bug，是**外溢时的陷阱**。因为本轮任务正是"判断能否成为平台标准模块"，所以必须按 P0 处理 |

### F3 [P0] `verification` 顶层单块：每多一个模块就发一次 schema minor

| 项 | 内容 |
|---|---|
| 位置 | v2.1 §5.4 |
| 事实 [D] | 报告顶层出现 `verification: {...}`。第二个模块（如 `license_compliance`）只能再加一个顶层键 |
| 后果 | schema 1.1 → 1.2 → 1.3…；每个消费者（UI、第三方工具）都要为新键写分支；`docs/schema-*.json` 的 `additionalProperties:false` 每版都要改 |
| 建议 | 1.1 直接定为 `modules: { "<module_id>": {...} }`，`verification` 成为 `modules["core.change_verification"]`。**1.1 从未发布**（本轮仍是设计），此刻改的成本是 0；发布后改要发 minor + 通知所有消费者 |
| 反方意见（诚实记录） | "多一层嵌套，人读 JSON 变难看"——成立，但代价远小于每模块一次版本 |

### F4 [P0] 未知维度判定依赖环境 → 同一份报告在两台机器上退出码不同

| 项 | 内容 |
|---|---|
| 位置 | v2.1 §3.3-2（`importlib.metadata.entry_points(group="openproof.dimensions")`） |
| 事实 [D] | 判定"某键是否被合法声明"依赖**本机已安装的包元数据** |
| 后果 | 同一份 `report.json`，在装了某插件的机器上 exit 0，在没装的机器上 exit 4。**报告的结论变成环境函数**，这与"证据可携带、结论可复核"直接冲突（也正是 §5.5 想避免的） |
| 附带问题 | entry point 元数据只能证明"某个已安装的 distribution 声称拥有它"，无法证明"用户知情"；它把安全判定建立在"环境里有什么"之上 |
| 建议 | 改为**纯字符串规则**：check 键必须落在该模块 manifest 的 `checks_namespace` 内（`core.*` 用裸键，非 core 用 `ext.<module>.<key>`）。判定不读环境、不 import、可离线复核 |
| 收益 | 顺带解决键冲突（两个第三方都叫 `lint`）、顺带让"读路径 fail-open"更简单（不认识的前缀一律原样保留） |

### F5 [P1] `risk.coverage_percent` 分母从 4 变 8：一个 schema 字段的语义被静默改写

| 项 | 内容 |
|---|---|
| 位置 | v2.1 §3.4（`total = len([d for d in active if d.gate])`） |
| 事实 [A] | `risk.coverage_percent` 是 schema 1.0 的**既有字段**（`docs/schema.md` 中 `risk.coverage_percent` / `executed` / `total`） |
| 后果 | 同一项目、同一代码，`scan`（未启用模块，`total=4`）与 `verify`（启用，`total=8`）给出不同 `coverage_percent`；用户会以为"覆盖率下降了"。v2.1 只在 §3.4 加了一句"不可横向比较"，但**没有阻止两个数字写进同一个字段** |
| 建议 | 分模块：`risk.coverage_percent` 保持 legacy 语义（分母=legacy gate 维度）；模块自身覆盖率写 `modules.<id>.coverage = {executed, total, keys}`。这是 C1/A1 选 `modules` 容器的第二个理由 |
| 相关 | 若坚持单一字段，则必须在 `risk` 里加 `coverage_basis` 说明分母来源——但两个数字共用一个名字本身就是歧义源 |

### F6 [P1] 双裁决点：同一个二进制出现两种退出码哲学

| 项 | 内容 |
|---|---|
| 位置 | v2.1 §4.5（`VerdictGate` 独立门禁，FAIL→1 不经过 `--fail-on` 阈值）× 现有 `exit_codes.evaluate`（阈值驱动）[A] |
| 后果 | 同一项目：`openproof scan` 因 `DEFAULT_FAIL_ON="critical"` 而 exit 0，`openproof verify` 因模块 FAIL 而 exit 1。用户无法解释"为什么多加一个参数就变红"；CI 里两条命令结论相反 |
| 建议 | 收敛为**单点**：`Aggregator` 产 `verdict` → `verdict_to_exit(verdict, policy)`；`evaluate` 降级为 `policy` 的一个实现。C8 的"独立门禁"改为"`capability.gate=="hard"` 时 policy 不看 severity"（ARCHITECTURE §11 C8） |
| 影响 | 这条不修，平台每加一个模块就多一个裁决点，最终无法回答"这次到底算不算通过" |

### F7 [P1] `evidence_id` 字段集含 `dimension`：非验证模块没有这个概念

| 项 | 内容 |
|---|---|
| 位置 | v2.1 §5.1b（`type, dimension, snapshot_id, subject, command_argv_sha256, exit_code, content_sha256, derived_from`） |
| 后果 | 若平台 `Evidence` 直接采用该字段集，则"对话模块""许可证模块"必须伪造一个 `dimension` 才能产出证据 |
| 建议 | 平台 `Evidence` 只取 6 字段（`evidence_id`/`subject_ref`/`content_sha256`/`admissibility`/`produced_by`/`kind,type`）；`evidence_id` 的**字段集由模块在 manifest 声明**，平台只要求"确定性（同输入同 id）"。验证模块继续用它的 8 字段集，不受影响 |

### F8 [P1] 缺 `Task` 锚点：跨模块关联无从建立

| 项 | 内容 |
|---|---|
| 事实 [D] | v2.1 全文没有 `task_id`；`Result`/`Event`/证据索引都以 `snapshot_id` 为唯一锚点 |
| 后果 | ① 无法回答"这个任务一共跑了哪些模块"；② 无法把"用户提示词 → Agent 输出 → 验证结果"串成一条记录；③ 事件体系失去主键 |
| 为什么现在加最便宜 | `snapshot_id` 是内容派生（`vss-` + hash(fingerprint)），**不含时间与任务**，因此加 `task_id` 不会改变任何已有 id 的算法；但一旦报告落盘数百万份再加，就要做回填 |
| 建议 | `Task` 只 4 字段：`task_id` / `created_at` / `goal_digest` / `subject`；`task_id` 进入 `Result`、`Event`、`tasks/<id>/` 目录名。**不进 `evidence_id`**（保持跨任务内容寻址可去重） |

### F9 [P1] 削弱性输入（排除表、`binding_strength`）只落在验证模块，未泛化

| 项 | 内容 |
|---|---|
| 位置 | v2.1 §1.3b 规则 3、C9 |
| 问题 | "用户可追加排除项，但必须落盘并降 `binding_strength`"是一条**通用原则**（任何削弱结论的输入都必须可审计），但只写在一个模块的字段里。未来的"许可证模块"若允许用户跳过某些目录，同样需要这个机制，却无字段可用 |
| 建议 | 平台 `attestation: { binding_strength, weakening_inputs[], inputs_digest }` 作为 `Result` 的**固定字段**；排除表本身仍是模块私有的输入格式 |

### F10 [P1] 权限在 v2.1 是散落散文，没有声明结构

| 项 | 内容 |
|---|---|
| 事实 [D] | v2.1 的安全约束散落在 §2.3（不读项目配置）、§2.3b（env 白名单）、§2.5（12 条不能保证） |
| 后果 | 平台无法统一回答"这个模块要什么权限""用户批准了没有""报告里怎么记" |
| 建议 | 4 类权限枚举（`fs.read` / `fs.write.tmp` / `proc.exec` / `net`）+ manifest 声明 + 报告记录授予结果；**并明确承认 `proc.exec`/`net` 的"拒绝"是契约层而非内核层**（ARCHITECTURE §8.2） |

### F11 [P2] 三份旧平台文档与 v2.1 冲突 7 处，未裁决

见 §4 冲突清单 C-01–C-07。后果：实现者同时读到两套聚合规则、两套 evidence_id 定义。

### F12 [P2] `MODULAR-ARCHITECTURE-PROPOSAL` 已选"独立进程"，v2.1 全同进程，两文互不引用

读者会以为二者矛盾。实际不矛盾：**v2.1 是 Class A（内核能力），不是 Class B**。需在 v2.1 开头加一句归属声明。

### F13 [P2] 工作台 9 区 ↔ 8 维度无映射表

`TASK_CENTER_AND_DASHBOARD.md` §7 写"5 检查卡片"，v2.1 是 8 行。UI 若照旧文档实现，启用 `verify` 后第 6–8 行无处安放；若按 v2.1 硬编码 8 个键，则第三方模块的行无法显示。必须改为"遍历 `ResultRow`"。

### F14 [P2] `UNVERIFIED` 是渲染态，但未禁止序列化

v2.1 §4.2 I3 引入渲染层专用 `UNVERIFIED`。若某处把它写进 `CheckStatus`，五态变六态，`models.py` 的枚举、`exit_codes` 的集合判断、`report_generator` 的分支全部要改。建议在 schema 里显式禁止：`checks.*.status ∈ {PASS,WARNING,FAIL,SKIPPED,ERROR}`，`UNVERIFIED` 只允许出现在 `modules.<id>.rows[].display_status`。

### F15 [P2] 缺 `docs/events.md` 与 per-module NOTICE 格式

多模块后"事件类型"与"许可证归属"都必须有唯一登记处，否则扩展一次就散一次。两者都是零成本文档。

### F16 [P2] `Capability.determinism` 缺失导致的隐性错误

v2.1 未声明"同一输入两次运行可能不同"。若未来把 `tests_execution` 结果缓存或跨任务复用，会把"上次通过"当成"现在通过"。平台必须在 manifest 层强制声明 `determinism`，并在报告里禁止对 `nondeterministic` 结果做缓存复用。

---

## 3. 对 v2.1 的独立复核（哪些结论我同意、哪些不同意）

| # | v2.1 结论 | 我的判断 | 理由 |
|---|---|---|---|
| R1 | 五态模型 / 四态门禁 | **同意，且应收敛为全平台唯一枚举** | 两套状态枚举是多模块系统最经典的腐化点 |
| R2 | 双层聚合（`object_status` + `evidence_trust`） | **同意，但归属要拆** | 层 A 私有、层 B 上升为 `admissibility`（F7/ARCHITECTURE §4.2） |
| R3 | `FAIL > ERROR`（v2.1 结论） | **同意** | 前提是"FAIL 必须 trusted"；这条前提在 v2.1 里成立，因为它要求 FAIL 有可信证据。但**必须同时保证 `mutated` 必渲染**（I2），否则就是掩盖 |
| R4 | 内容寻址 `evidence_id`（§5.1b 排除时间戳） | **同意，且是本轮最有价值的设计之一** | 带时间戳不是寻址；且会破坏去重 |
| R5 | 维度注册表（`DimensionSpec` 单一来源） | **同意其"单一来源"意图，不同意其外溢** | 意图正确；但 `gate/required/aggregate` 属策略，不该与行绑定（F2） |
| R6 | C3 新子命令 `verify` | **同意** | 复用 `--base` 会让旧用户静默开始执行测试 |
| R7 | C5 统一默认 `True` | **不同意，本轮反转** | 平台化后库 API 的调用方是模块/Agent，`execute=True` 默认＝提权；改"CLI True / 库无默认必填"（ARCHITECTURE §11 C5） |
| R8 | C6 按来源分级（entry point） | **同意分级，不同意判定机制** | 退出码随环境变化（F4） |
| R9 | 34 条 V 用例 + 43 编号口径 | **同意口径纪律**，但需新增 4 条 | 见 §6 缺口 |

---

## 4. 旧平台文档冲突清单（本轮只登记，不改旧文档）

| # | 冲突点 | 旧文档 | 以谁为准 | 需改动章节 |
|---|---|---|---|---|
| C-01 | 聚合："任一检查 ERROR → 整体 ERROR" | `TASK_CENTER_AND_DASHBOARD.md` §9 | **v2.1**（双层、可信度过滤） | 旧文档 §9 汇总规则 |
| C-02 | "schema 1.0 不变，仅可选加字段" | `UNIFIED_PLATFORM_ARCHITECTURE.md` §6 | **v2.1**（必须升 1.1） | 旧文档 §6 兼容矩阵 |
| C-03 | "四态语义"（把 `CheckStatus` 说成四态） | 同上 §3.3 | **v2.1**（五态模型/四态门禁） | 旧文档 §3.3 |
| C-04 | `EvidenceRecord.evidence_id` = 哈希(task_id+结果+**时间戳**) | 同上 §3.4 | **v2.1**（内容寻址，不含时间戳） | 旧文档 §3.4 |
| C-05 | "不采用动态加载任意第三方插件代码" | 同上 §4 | **部分保留**：V1 不加载；平台不永久禁止 | 旧文档 §4 加注 |
| C-06 | 统一任务模型 `VerificationTask`（7 字段） | 同上 §3.1 | **收敛为 `Task` 4 字段 + `Subject`** | 旧文档 §3.1 |
| C-07 | 工作台"5 检查卡片" | `TASK_CENTER_AND_DASHBOARD.md` §7 | **遍历 `ResultRow`**（5 或 8 或 N 行） | 旧文档 §7 |

**处置建议**：本轮禁止改非指定文档，故**只登记**。授权后一次性修订，避免"改一半"造成更差的一致性。

---

## 5. 数据契约裁决（12 个候选对象）

| 对象 | 裁决 | 一句话理由 |
|---|---|---|
| `Module`→`ModuleManifest` | **现在实现** | 平台唯一被"接入第三方"直接需要的对象 |
| `Task` | **现在实现（4 字段）** | 跨模块锚点；晚加要回填（F8） |
| `Event` | **现在实现（9 字段）** | 中断可检测、活动可追溯 |
| `Evidence` | **现在实现（6 字段）** | P0-5 已在做；但只取 6 字段（F7） |
| `Subject` | **现在实现** | `snapshot_id` 的上位抽象，非验证模块也需要"我在验证什么" |
| `Result` / `ResultRow` | **现在实现** | 模块输出与渲染投影的分离（F2） |
| `Artifact` | **预留（字段组，不建对象）** | 无多产物场景；`path+sha256+media_type` 足够 |
| `Agent`→`AgentRef` | **预留（3 字段）** | 可观察性有限，建完整对象必然虚构 |
| `TaskExecution` | **预留（= `Result` 多次实例）** | 独立建模会与 `Result` 重复 |
| `Connector` | **预留（不建新类型）** | Connector = `kind=out_of_process` + `connector.*` 命名空间 |
| `Project` | **不要** | 就是一个路径；建对象会引出"项目注册表" |
| `Workspace` | **不要对象，只要配置文件** | 是 config，不是事件源 |
| `DimensionSpec` | **私有** | 外溢＝把未来模块塞进验证模型 |

**净结果**：12 个候选里只新增 **5 个真实对象**（`ModuleManifest`、`Task`、`Event`、`Evidence`、`Subject`）+ 2 个视图对象（`Result`、`ResultRow`）。其余 5 个明确不做或只留字段。这是"不过度设计"的量化答案。

---

## 6. C1–C9 逐项复核

| # | v2.1 | 平台影响 | 建议 | 需改 v2.1？ |
|---|---|---|---|---|
| C1 | 升 1.1 + `verification` 顶层块 | 每模块一次 minor（F3）；`coverage_percent` 语义冲突（F5） | **升 1.1 + `modules` map**；`risk.coverage_percent` 保持 legacy 语义，模块覆盖率进各自块 | **是**（§5.4 形状、§3.4 分母） |
| C2 | 双层聚合 | 层 A 私有、层 B 通用 | 层 A 留模块；`evidence_trust`→平台 `admissibility`（`void`→`inadmissible`） | 是（命名/归属） |
| C3 | `verify` 子命令 | 模块多了子命令爆炸 | 保留 `verify`；加通用逃生口 `openproof run <module_id> <cap>`（V1 返回 USAGE+未实现） | 补一条 |
| C4 | `tests` 镜像 `tests_execution`（M1/M2/M3） | 若成范式，每模块造镜像键 | 保留 V1，**写明移除条件**：`checks` 完全由注册表驱动 + 消费者全部遍历 `rows` 即删 | 补移除条件 |
| C5 | 统一默认 True | 库调用方变成模块/Agent，`True` 默认＝提权 | **CLI True（人授权）/ 库无默认必填** | **是（反转）** |
| C6 | 分级 + entry point 判定 | 退出码随环境变化（F4）；`gate=False` 非普遍保证（F2） | 分级保留，判定改**命名空间字符串**；`ResultRow` 无 gate 字段 | 是（判定机制） |
| C7 | `weak` 仅提示 | 无平台影响（`sufficiency` 私有） | 维持 | 否 |
| C8 | 模块 FAIL 独立门禁 | 全局生效会改 `scan` 行为、造成双哲学（F6） | **只对 `gate=="hard"` 生效**；收敛为单点 `verdict_to_exit` | 补限定 |
| C9 | 排除表可扩展 + 降 `binding_strength` | 需泛化为"削弱性输入必须落盘"（F9） | 泛化 `attestation.weakening_inputs[]`；排除表留模块内 | 补字段 |

**C1 与 C5 是需要负责人明确批准的两项**：C1 改 schema 形状（虽然 1.1 未发布，但属公开契约），C5 是对上一轮结论的第二次反转，必须留下明确裁决记录。

---

## 7. 反向意见：我不同意的四种流行做法

| # | 流行做法 | 为什么我反对 |
|---|---|---|
| O1 | "把所有功能做成插件，核心变成插件宿主" | 核心从此要为所有插件的失败兜底；同进程加载第三方＝信任崩塌（ARCHITECTURE J1）。**正确形态是两类模块，扩展点只有 Class B** |
| O2 | "先建统一事件总线/消息队列，将来多 Agent 要用" | 单进程、同步、单用户 CLI **没有并发生产者**；总线的四项价值（解耦/削峰/广播/重放）一项都兑现不了，成本（依赖、时序调试、运维）立刻兑现。`events.jsonl` + 单调 seq 足够（§7.1） |
| O3 | "跨模块统一评分/健康分，UI 好展示" | 不同模块的分不可比（"3 个 secret" 与 "1 个测试失败" 谁更严重？）。统一分数会制造虚假确定性，进而让人**忽略具体证据**——这与整个产品的立身之本相反 |
| O4 | "把 12 个候选对象都做成平台公共模型，一次设计到位" | 这是典型的"为扩展性过度设计"。5 个对象够用；`Project`/`Workspace` 建对象会引出注册表与元数据管理，纯负债 |

---

## 8. 验收缺口（在 v2.1 的 34 条 V 之外）

| # | 缺口 | 应加的用例 | 对应 P0 |
|---|---|---|---|
| G1 | 排除表在 `status_sha256` 上失效（F1） | `V31`：无 `.gitignore` 的项目跑 pytest，`binding.consistent` 必须为 `True` | P0-1 |
| G2 | `gate=False` 的插件仍能影响聚合（F2） | `V32`：第三方模块产出 trusted FAIL，聚合**不得**变 FAIL | P0-3 |
| G3 | 同一报告跨环境退出码不同（F4） | `V33`：同一 `report.json` 在"装/未装插件"两台机器上 exit code 必须相同 | P0-3 |
| G4 | `coverage_percent` 语义漂移（F5） | `V34`：`scan` 与 `verify` 的 `risk.coverage_percent` 分母各自由 `coverage_basis` 说明，且数值不得互相污染 | P0-3 |
| G5 | 双裁决点（F6） | `V35`：`scan` 与 `verify` 对同一 FAIL 场景的退出码差异必须在文档中有唯一解释表 | P0-4 |

> 若采纳，v2.1 的编号从 43 增至 **48**（A9 + V39），仍按"编号/行/去重"三口径同时写。

---

## 9. 红线与未验证声明

| 项 | 状态 |
|---|---|
| 修改核心源码 | **未做**（本轮仅新建 2 个 md） |
| 修改测试执行逻辑 / CLI / 数据模型实现 / 依赖 | **未做** |
| 运行代码 / 重复实验 / 克隆仓库 | **未做** |
| Push / Tag / Release / 发布 | **未做**（项目目录本身不是 git 仓库） |
| F1 的实证 | **未做**（禁止运行代码）。F1 为**文本内证**，标注 [D]，建议编码首日复现 |
| Windows 进程树终止 | 仍未实测（沿用上轮 [D]） |
| 平台架构的可行性 | 全部为设计 [D]，无一行实现 |

---

## 10. 未解决问题

1. **F1 的实际表现形式**：`git status -z` 的字节流过滤是否会引入新的可复现性差异（不同 git 版本的分隔符）——需实测。
2. **`modules` map 是否需要 `module_version` 冗余**：报告里既有 `tool_version` 又有每模块 `version`，两者可能矛盾（核心升级但模块契约未变）。建议模块版本独立，不继承 `tool_version`。
3. **`Task` 的生命周期归属**：`task.json` 由谁写？CLI 写还是容器写？这决定 `scan` 是否也要建任务（建议：`scan` 也建，成本一个文件，换来统一时间线）。
4. **`determinism` 如何验证**：无法自动判定，只能由模块自述 + 审计。属"契约诚实"问题，不是技术问题。
5. **C4 镜像键的移除时点**：没有客观触发条件，只能靠"消费者全部迁移"这一人工判断，容易无限期保留。

---

## 11. 交付物与下一步

| 文件 | 动作 | 行数 |
|---|---|---|
| `docs/architecture/OPENPROOF-MULTI-MODULE-ARCHITECTURE.md` | 新建（平台架构：15 章 + 交付项索引） | 850 |
| `docs/research/OPENPROOF-MULTI-MODULE-ARCHITECTURE-REVIEW.md` | 新建（本文件：12 章，F1–F16） | 296 |

> 行数为 `wc -l` 实测。两份文档均为**纯设计/审查文本**，不含可执行代码。

**下一步建议（不擅自执行）**：

1. 裁决 D1（`modules` map）、D3（C5 反转）、D4（C8 限定）三项——它们决定 v2.1 的 §3.4/§5.4/§4.5 是否要改；
2. 授权后一次性修订 7 处旧平台文档冲突（§4）；
3. 编码首日先复现 F1，再动其他 P0——如果 F1 成立，模块在真实项目上不可用，其余优化都无意义。
