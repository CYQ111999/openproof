# OpenProof 统一平台架构设计（四层体系）

- 文档状态：**设计稿，未实现、不改变现有代码**。对应战略指令·任务四
- 建立日期：2026-12-13
- 前置：`OPEN_SOURCE_ECOSYSTEM.md`、`MODULE_REUSE_DECISIONS.md`、`PHASE4-PRODUCT-VALUE-AND-MVP-STRATEGY.md`
- 设计红线（贯穿全文）：
  1. **不破坏现有 CLI**：`scan` 子命令、退出码语义、报告 schema 1.0、Baseline、四态语义保持不变；
  2. **零运行时依赖优先**：核心层纯标准库；Web/依赖型组件只能是**可选、独立、可缺席**；
  3. **状态诚实**：PASS / FAIL / SKIPPED / ERROR 不混淆，SKIPPED/ERROR 绝不渲染成 PASS；
  4. **不虚构**：不声称读取 Agent 内部思考，不产出无来源的进度/节省指标。
- 证据等级：[A] 实测；[B] 官方一手；[D] 推断；[H] 未验证假设。本文件绝大多数为设计 [D]。

---

## 一、为什么需要架构，但不急着建架构

用户战略要求四层体系（能力库 / 统一引擎 / 可视平台 / 核心能力）。方向成立，但阶段二至四的实测给出两条约束，决定了本设计的形态：

1. **当前内核只有 16 模块、一个 `scan` 命令**，是被独立测试钉死的可信基础 [A]。任何架构必须"包住"它，不能重写它。
2. **生态里已有成熟实现**：agentplay 用 Python + 标准库实现了"事件模型 + 时间线 + 本地 viewer" [B]；Sonar/Skylos 已做统一验证叙事 [B]。因此统一引擎的正确定位是**薄适配层 + 强语义层**，而不是重型插件平台。

**设计结论 [D]**：采用"**内核不变 + 适配器外挂 + 可选呈现层**"的渐进结构。四层是**逻辑分层**，不是四个要立刻建的包。

---

## 二、四层逻辑架构

```
┌─────────────────────────────────────────────────────────┐
│ L3 可选呈现层  CLI(现有) / 本地静态报告 / [远期] 任务工作台 │  ← 可缺席，不进核心依赖
├─────────────────────────────────────────────────────────┤
│ L2 统一引擎   任务模型 · 事件模型 · 结果模型 · 证据模型     │  ← 薄，纯数据 + 语义，无 I/O
│               模块注册表 · 工具适配层(可选外部工具)         │
├─────────────────────────────────────────────────────────┤
│ L4 核心能力    scan 编排 · 扫描范围(D-1) · 四态语义 ·       │  ← 现有 16 模块，冻结契约
│                失败保守(D-5) · 风险评级 · 脱敏              │
├─────────────────────────────────────────────────────────┤
│ L1 能力库      docs/research/OPEN_SOURCE_ECOSYSTEM.md      │  ← 文档，不是运行时代码
│                + MODULE_REUSE_DECISIONS.md                 │
└─────────────────────────────────────────────────────────┘
```

依赖方向：**上层依赖下层，L4 不依赖 L2/L3**。这保证现有 CLI 可以独立运行、独立测试、独立打包 [D]。

---

## 三、统一数据模型（先定数据，再定模块）

### 3.1 统一任务模型 `VerificationTask` [D]

| 字段 | 类型 | 来源 | 说明 |
|---|---|---|---|
| `task_id` | str | 本地生成（uuid4 或内容哈希） | 不依赖 Agent 提供 |
| `created_at` | ISO8601 | 本地时钟 | 复用 `models.utc_now_iso` |
| `repo_root` | Path | 用户输入 | 仅本地路径，报告中脱敏 |
| `base_ref` | str/None | 用户/CLI 指定 | git diff 基线；无仓库时为 None |
| `agent_hint` | str/None | **用户声明** | 仅标注"用户说自己用什么 Agent"，**不是**自动探测的内部状态 [H] |
| `scope` | enum | 本地判定 | `git_diff` / `fallback`（沿用现有逻辑） |
| `checks_requested` | list[str] | 用户配置 | 对应现有 5 检查，默认全选 |

**明确不做**：不自动读取 Agent 会话、不声称任务与 Agent 内部任务一一对应 [D]。

### 3.2 统一事件模型 `ObservableEvent` [D]

只记录**可观察**事件，字段参考 agentplay/CCAM 的最小归一化 schema [B]：

| 字段 | 说明 | 可观察性 |
|---|---|---|
| `event_type` | `scan_start` / `file_checked` / `check_done` / `remediation` / `verified` | OpenProof 自身动作 |
| `source` | `openproof` / `tool:<name>` / `user` | 区分谁产生 |
| `tool_name` | 外部工具名（可选） | 仅实际调用时填充 |
| `target_path` | 相对路径（`as_posix`） | 报告中脱敏 |
| `status` | 四态之一 | 真实结果 |
| `ts_wall` | 墙钟时间 | 本地时钟 |

**禁止字段**：不设 `agent_thought` / `agent_intent` / `progress_percent` 等无法证实的字段 [D]。外部 Agent 事件若接入，须标注 `source: external` 且只作为**旁证**，不参与 PASS 判定 [D]。

### 3.3 统一验证结果 `VerificationResult` [D]

复用现有 `CheckResult` / `ScanResult` 的四态与字段，**新增不改动**：

- 保持 `status ∈ {PASS, FAIL, SKIPPED, ERROR}` [A]；
- 新增（可选，向后兼容）`detector_source`：标明"内置/gitleaks/semgrep/..."，防止把第三方结果冒充自研 [D]；
- 新增（可选）`evidence_ref`：指向证据记录条目 [D]；
- **不新增**"置信度百分比""安全分数"等可能误导的量化指标 [D]。

### 3.4 统一证据记录 `EvidenceRecord` [D]

借鉴 Skylos receipt / ProofVow 证据账本思路，**承认非首创** [B]：

| 字段 | 说明 |
|---|---|
| `evidence_id` | 本地内容哈希（task_id + 结果 + 时间戳） |
| `artifact_hash` | 被验证产物/报告的 SHA-256 |
| `tool_versions` | 参与检测的工具版本（含内置版本） |
| `scope_summary` | 复用 D-1 已有 `scope_summary`（selected/candidates/truncated/limit）[A] |
| `status_snapshot` | 各检查四态快照 |
| `chain_prev` | 前一条证据哈希（哈希链，防篡改，设计） |

**防篡改是设计目标，尚未验证** [H]：需独立测试证明"任何字段改动都会破坏链"，且不能因证据链本身引入新的失败路径（ERROR 不吞）。

### 3.5 统一可视化接口 `IView` [D]

呈现层只读下列结构，不触碰检查逻辑：

```
render(task: VerificationTask,
       events: list[ObservableEvent],
       result: VerificationResult,
       evidence: list[EvidenceRecord]) -> ViewModel
```

`ViewModel` 中所有数值**必须可追溯到上述真实字段**；没有来源的指标（效率/节省/完成率）不允许出现在接口里 [D]。

---

## 四、模块注册机制（轻量）[D]

- 目的：让外部工具适配**可选注册**，核心零依赖不受影响。
- 形态（设计）：一个 `registry` 字典，键为检查名，值为适配器描述（命令模板、参数、报告解析、缺失时降级状态）。
- 注册时机：进程启动时按配置文件/内置默认注册；**不自动执行、不自动联网**。
- 安全：注册表只描述"如何调用"，调用仍走现有 `run_command`（已捕获异常/超时）[A]；新增任何工具需通过复用决策清单（M1–M3）。
- **不采用**：动态加载任意第三方插件代码（安全审计成本高、违背默认只读）[D]。

## 五、工具适配层（可选外部工具）[D]

- 统一仪式：`discover() -> ToolInfo | None` → `run(targets) -> raw` → `normalize(raw) -> list[Finding]` → `to_check_result()`。
- 每个适配器声明 `license_spdx` / `upstream_version` / `detector_source`，写入 `EvidenceRecord` 与报告 [D]。
- 缺失/超时/格式异常 → `SKIPPED` 或 `ERROR`（**不是 PASS**），沿用 D-5 已修的严格解析 [A]。
- 与零依赖的关系：适配器是**纯 Python 标准库代码**，只有用户主动装了外部工具才生效；不装则内置检查继续工作 [D]。

---

## 六、与现有契约的兼容矩阵

| 现有资产 | 架构是否改动 | 保证 |
|---|---|---|
| `scan` CLI 与参数 | 否 | 现有命令原样可用 [A] |
| 退出码（0/1/2 等） | 否 | 新能力不影响门禁 [A] |
| 报告 schema 1.0 | 否（仅可选加字段） | `metrics`/新字段向后兼容 [D] |
| Baseline / 风险等级 | 否 | 不放宽、不隐藏 [A] |
| 四态语义 | 否，且强化 | SKIPPED/ERROR 不判 PASS [A] |
| dist 打包 | 不改（本轮零代码） | 哈希维持 [A] |

---

## 七、分期实施建议（架构落地顺序，非本轮任务）

1. **阶段 1（可选，无依赖）**：引入 `VerificationTask` / `ObservableEvent` / `VerificationResult` 三个纯数据类，让 `scan` 的输出额外可序列化为统一结构——不动 CLI 契约，纯增量 [D]。
2. **阶段 2（可选外部工具适配）**：把现有 gitleaks/osv 调用收拢到适配器接口，统一四态与来源标注 [D]。
3. **阶段 3（证据链，P1 候选）**：任务级哈希链收据；需先解决"防篡改"设计与 Skylos 差异化论证 [D/H]。
4. **阶段 4（远期、需评审）**：呈现层。优先集成 agentplay 思路而非自研；且必须回答零依赖张力 [D/H]。

---

## 四层设计与用户要求的对应（逐条）

| 用户要求 | 本设计落实 | 状态 |
|---|---|---|
| L1 全球能力库 | 两份 docs 研究库 | 已建立（本轮） |
| L2 统一调用/格式/任务/结果/风险/错误/证据/权限/状态 | 第 3 节数据模型 + 适配器 | 设计中 [D]，未实现 |
| L3 统一工作台 | `TASK_CENTER_AND_DASHBOARD.md` | 设计中 [D]，明确不自研底座 |
| L4 核心能力（Agent 关联/可信验证/防篡改/证据/复验） | 第 3/7 节，M5–M9 | 部分已实现 [A]，部分 P1 [D] |
| 轻量、不引入不必要复杂度 | 薄适配层 + 逻辑分层 | 设计约束 [D] |
| 不破坏现有 CLI/引擎 | 依赖方向单向、内核冻结 | 设计约束 [D] |

**结论 [D]**：架构方向可用，但"统一引擎/工作台"属于设计，不是现有能力；不得在对外材料中把本文件描述的功能说成已经实现。
