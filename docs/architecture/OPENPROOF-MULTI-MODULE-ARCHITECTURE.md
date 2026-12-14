# OpenProof 多模块平台架构（v1.0 设计稿）

- 文档类型：平台级架构设计；**未实现、不改任何代码**
- 建立日期：2026-12-13
- 前置文档（本文件**取代**其中与验证语义冲突的部分，冲突清单见 §10.4）：
  - `docs/architecture/CHANGE-LEVEL-VERIFICATION-DESIGN.md`（v2.1，第一个模块的契约）
  - `docs/architecture/UNIFIED_PLATFORM_ARCHITECTURE.md`（四层体系 v0）
  - `docs/architecture/TASK_CENTER_AND_DASHBOARD.md`（工作台 v0）
  - `docs/research/MODULAR-ARCHITECTURE-PROPOSAL.md`（方案 A/B 对比，已选 B）
- 证据等级：[A] 源码/实测；[B] 官方一手或已有研究结论；[D] 设计推断；[H] 未验证假设
- 定位一句话：**内核是产品，平台是容器；扩展点是文档契约，不是代码注入。**

---

## 0. 本文边界

### 0.1 三条不可让渡的红线

1. **现有 CLI 契约不破**：`scan` 子命令、退出码 0/1/2/4/5、报告 schema（1.0 语义）、Baseline、五态语义保持可用 [A]。
2. **核心零运行时依赖**：`openproof/` 纯标准库；任何需要第三方包的组件只能是**可选、独立、可缺席**的 Class B 模块。
3. **状态诚实**：SKIPPED/ERROR/SKIPPED 绝不渲染成 PASS；不产出无来源的进度百分比、节省量、健康分。

### 0.2 本文明确不做的事

不设计数据库、不设计消息队列、不设计插件沙箱、不设计统一评分、不设计"读心式"Agent 监控。理由分散在 §7、§8、§14。

### 0.3 交付项索引（对应任务书 14 项）

| # | 交付项 | 章节 |
|---|---|---|
| 1 | 整体模块架构 | §2、§3 |
| 2 | 模块注册与生命周期 | §3.1–3.5 |
| 3 | 平台级/模块级数据契约划分 | §4 |
| 4 | Agent Connector 与任务协作预留 | §5 |
| 5 | 开源项目集成机制 | §6 |
| 6 | 事件总线与任务体系 | §7 |
| 7 | 安全与权限体系 | §8 |
| 8 | 可视化统一工作台 | §9 |
| 9 | v2.1 兼容性分析 | §10 |
| 10 | C1–C9 在平台视角下的推荐 | §11 |
| 11 | V1 最小实现范围 | §12 |
| 12 | 后续模块接入路线图 | §13 |
| 13 | 目前不应提前实现的功能 | §12.3、§12.4 |
| 14 | 影响未来扩展的架构风险 | §14 |

---

## 1. 十条核心判断（先给结论）

| # | 判断 | 依据 |
|---|---|---|
| J1 | **不建"插件平台"，只建"两类模块"**：Class A 内核能力（同进程、随 wheel 发布、不改契约不扩展）+ Class B 外部适配器（独立进程、JSON 交换、清单声明）。平台公开扩展点**只有 Class B**。 | 同进程加载第三方代码＝把第三方 bug 和恶意行为变成核心故障；`MODULAR-ARCHITECTURE-PROPOSAL` 已论证选 B [B] |
| J2 | **接入一个新开源工具不需要改核心代码**，前提是它走 Class B + Manifest。核心代码只在不改契约就做不到时才动。 | §3.6 七步清单 |
| J3 | **`DimensionSpec` 不外溢**。平台不要求任何模块"有维度"；平台只要求模块产出 `Result` + `rows`。维度是验证模块的私有领域模型。 | 强制所有模块用维度＝把未来模块塞进验证模块的数据模型（用户明确反对） |
| J4 | **`object_status` 不外溢；`evidence_trust` 上升为平台 `admissibility`**。前者是"worktree 有没有被改"，后者是"这条证据能不能支撑结论"，只有后者是通用问题。 | §4.2 |
| J5 | **报告即 UI API**。平台唯一的跨模块读接口是 `report.json` + `events.jsonl`；UI 不 import 任何模块。 | 避免 UI 与模块内部耦合；同时给 schema 1.1 一个非证据学理由 |
| J6 | **schema 1.1 应把模块块放进 `modules` map，而不是加 `verification` 顶层键**。否则第 5 个模块就要发 1.5。 | §10.3、§11 C1 |
| J7 | **不建事件总线**。建"每任务一个 append-only `events.jsonl` + 单调 seq"。事件是事实不重试，命令才重试。 | §7.1 |
| J8 | **V1 的唯二强制边界是 OS 进程与只读 git**。进程内"权限检查"是表演；权限声明+宿主拒绝启动才是可执行的。 | §8.1 |
| J9 | **Agent 协作的正确形态是"交接包 + MCP"，不是"读 Agent 内部"**。内部状态不可观察是已研究结论 [B]。 | §5.1 |
| J10 | **跨模块不传内容，只传引用**（content-addressed evidence id / artifact path + hash）。 | §8.4 |

---

## 2. 平台分层

### 2.1 为什么不是"插件平台"

插件平台的隐含承诺是：**任意第三方代码可以安全地跑在宿主进程里，并且宿主为它的一切行为兜底**。这个承诺在当前形态下无法兑现：

- 核心零依赖、单进程、同步 CLI [A]，没有沙箱、没有 cgroup、没有 seccomp；
- 项目内测试代码已可执行任意操作（v2.1 §2.5 已列 12 条"不能保证"）；
- 一旦 in-process 加载第三方模块，第三方模块的异常会变成核心的 traceback，第三方模块的权限等于核心的权限。

所以平台不叫"插件平台"，叫**模块容器**。容器只承诺三件事：**能发现、能校验、能隔离失败**。不承诺"能安全执行任意代码"。

### 2.2 两类模块

| 维度 | Class A：内核能力 | Class B：外部适配器 |
|---|---|---|
| 形态 | `openproof/` 内的 Python 模块 | 独立可执行程序 / 独立包 |
| 发布 | 随核心 wheel | 独立分发（pip / 二进制 / MCP server） |
| 进程 | 同进程 | 子进程（stdio JSON）或 MCP |
| 谁能写 | 项目自己 | 任何人（含自己） |
| 契约稳定性 | 内部可重构，对外只保 CLI + schema | 只依赖 Manifest + Envelope 两个文档契约 |
| 失败影响 | 影响核心 → 必须有单元测试与守卫测试 | 只影响本模块 → 状态降级为 `ERROR`/`SKIPPED` |
| 权限 | 隐式（核心自己的权限） | 显式声明 + 宿主授予 |
| 扩展方式 | 改代码 | 加 manifest，不改核心 |
| 现有例子 | `scan` 的 16 个模块 [A]；`verify` 的 11 个组件（设计） | gitleaks / semgrep / osv-scanner / pytest 适配器；未来的 Agent Connector |

**关键规则**：Class A 不是扩展点。它是产品。任何"让第三方往 Class A 里塞模块"的设计都应被拒绝——那会同时破坏红线 1 与红线 2。

### 2.3 分层与依赖方向

```
┌───────────────────────────────────────────────────────────────┐
│ L4 呈现层   CLI（现有） / report.json / events.jsonl / [远期] 工作台 │
│             只读投影，不 import 模块，不执行业务                    │
├───────────────────────────────────────────────────────────────┤
│ L3 容器层   manifest 发现 · 校验 · 生命周期 · 调度 · 权限授予       │
│             [V1 只做"发现+校验+自描述"，不做运行时宿主]              │
├───────────────────────────────────────────────────────────────┤
│ L2 契约层   Result · Evidence · Event · Subject · Verdict        │
│             纯数据 + 语义，无 I/O，零依赖                          │
├───────────────────────────────────────────────────────────────┤
│ L1 内核层   scan（16 模块，冻结） · verify（变更级验证，设计）      │
│             Class A 模块住在这里                                  │
└───────────────────────────────────────────────────────────────┘
        ▲ Class B 模块通过 stdin/stdout JSON 挂在 L3 之外
```

依赖方向：**L4 → L3 → L2 → L1，永不反向**。L1 不得 import L3/L4；L2 不得 import L1 的具体实现（只 import 枚举与 dataclass）。

这条规矩的实际价值：**`openproof scan` 必须能在没有 manifest、没有 events、没有工作台的情况下独立运行并通过全部现有测试**。任何让 L1 依赖 L3 的改动都是架构违规。

---

## 3. 模块架构

### 3.1 `ModuleManifest`（唯一注册凭证）

一个模块 = 一个 manifest 文件（`module.json`）。**没有 manifest 的东西不是模块**，宿主不调度它、报告不引用它。

| 字段 | 必需 | 说明 |
|---|---|---|
| `manifest_version` | 是 | 本文档版本，`"1.0"` |
| `module_id` | 是 | 全局唯一，命名空间见 §3.2 |
| `name` / `description` | 是 | 人读；UI 显示 |
| `version` | 是 | 模块自身 SemVer |
| `kind` | 是 | `in_process`（Class A）/ `out_of_process`（Class B） |
| `requires_core` | 是 | SemVer range，如 `">=0.1.0,<0.2"`；不满足 → 模块 `unavailable`，**核心不报错** |
| `capabilities` | 是 | 能力列表，见 §3.3 |
| `checks_namespace` | 否 | 本模块允许产出的 check 键前缀（§3.2） |
| `permissions` | 是 | 见 §8.2；空数组表示"只读自己收到的输入" |
| `self_check` | 否 | 自检 argv；`openproof doctor` 调用 |
| `license` / `upstream` | 是 | SPDX + 上游 URL/commit；无上游写 `null`（§6.3） |
| `data_policy` | 是 | `local_only` / `network_opt_in`；见 §8.6 |

示例（验证模块自描述）：

```json
{
  "manifest_version": "1.0",
  "module_id": "core.change_verification",
  "name": "Change-Level Verification",
  "version": "0.1.0",
  "kind": "in_process",
  "requires_core": ">=0.1.0,<0.2",
  "checks_namespace": ["change_verification", "tests_integrity",
                       "tests_execution", "coverage_scope", "claim_consistency"],
  "capabilities": [
    { "id": "verify_change", "verb": "verify",
      "inputs":  ["base_ref", "head_ref", "execute", "timeout_seconds", "agent_claim"],
      "outputs": ["Result", "Evidence[]", "Event[]"],
      "permissions": ["fs.read", "proc.exec"],
      "gate": "hard",
      "determinism": "nondeterministic",
      "side_effects": ["writes output dir only"] }
  ],
  "permissions": ["fs.read", "proc.exec"],
  "self_check": { "argv": ["openproof", "--version"] },
  "license": "Apache-2.0",
  "upstream": null,
  "data_policy": "local_only"
}
```

> `determinism` 是必需的：`nondeterministic` 的能力其结果**不可缓存、不可跨任务复用**，报告必须记录"同一输入两次运行可能不同"。这条字段防的是"把测试结果当确定性事实存库"。`side_effects` 是人读声明，不参与机器判定（避免虚假保证）。

### 3.2 模块 ID 与命名空间

| 前缀 | 归属 | 例子 | 可否产出 gate 维度 |
|---|---|---|---|
| `core.*` | 项目自己，随 wheel | `core.change_verification` | 可以 |
| `ext.*` | 第三方工具适配器 | `ext.gitleaks` | 不可以 |
| `connector.*` | Agent / 外部系统连接器 | `connector.mcp.chatgpt` | 不可以（永不 gate） |
| `flow.*` | 工作流/编排 | `flow.verify_then_report` | 不可以 |

**check 键的命名规则（新增，平台级硬规则）**：

- `core.*` 模块产出**裸键**（`secrets`、`tests`、`tests_integrity`），保持 schema 1.0 兼容 [A]；
- 非 core 模块**必须**产出 `ext.<module>.<key>` 形式（`ext.gitleaks.secrets`）；
- 冲突判定从"键是否在核心表"改为**"键是否落在自己声明的 `checks_namespace` 内"**。

这条规则替代了 v2.1 §3.3-2 的 entry-point 探测方案，理由见 §10.3 与 REVIEW F1：entry-point 元数据可被任何 `pip install` 伪造，而"键是否在自己声明的命名空间里"是纯字符串判定，不需要读任何元数据、不 import 任何代码。

### 3.3 能力声明 `Capability`

```python
@dataclass(frozen=True)
class Capability:
    id: str                  # 能力唯一名（模块内唯一）
    verb: str                # 用户可见动词：scan / verify / index / review / chat
    inputs:  Tuple[str, ...] # 允许的输入名（白名单，未声明的输入被忽略并记录）
    outputs: Tuple[str, ...] # 产出对象类型
    permissions: Tuple[str, ...]
    gate: str                # "hard" | "soft" | "none"（见 §8.2 与 C8）
    determinism: str         # "deterministic" | "nondeterministic"
    side_effects: Tuple[str, ...]
```

**平台不强制模块"有维度"**。`DimensionSpec` 是 `core.change_verification` 的实现细节；核心的 `scan` 用 `dimensions.py` 管自己的 8 行，Class B 模块直接用 `rows`（§4.4）表达自己要显示的行。这是本文与 v2.1 最重要的一处分界：**维度 ≠ 平台的通用概念**。

### 3.4 生命周期

```
discover → validate → (enable) → invoke → collect → persist → deactivate
   │          │          │          │         │          │
   │          │          │          │         │          └ 停用：只影响后续调用，
   │          │          │          │         │             已落盘证据不改写
   │          │          │          │         └ 收结果：Envelope 校验 + admissibility 初判
   │          │          │          └ 调用：Class A 直接函数调用；Class B 子进程 + 超时
   │          │          └ 启用：仅改内存态 + 写一条 MODULE_ENABLED 事件；无副作用
   │          └ 校验：manifest schema + requires_core + 命名空间冲突 + 权限是否可授予
   └ 发现：V1 只扫两个位置（built-in 表 + 用户配置里的 manifest 路径），不扫全盘、不联网
```

**健康状态（4 值，不许再加）**：`ok` / `degraded`（自检非零但可降级运行）/ `unavailable`（`requires_core` 不满足或自检失败）/ `misconfigured`（manifest 不合法）。健康状态**不影响验证结论**，只影响 UI 与 doctor 输出——避免"模块不健康"被误读成"代码不安全"。

**明确不做**：不做常驻守护进程、不做热插拔、不做模块间生命周期联动（A 停用导致 B 停用）——后者会让"为什么这次没验证"变得不可解释。

### 3.5 模块间通信方式

| 场景 | 方式 | 硬约束 |
|---|---|---|
| Class A ↔ Class A | 直接函数调用，传 dataclass | 不得共享可变全局状态；不得互相 import 实现细节 |
| 容器 ↔ Class B | 子进程，stdin 传 `InvokeRequest` JSON，stdout 传 `Envelope` JSON，stderr 只放日志 | stdout 必须是**单文档**，混入调试打印即判 `ERROR`（可机检） |
| 模块 A → 模块 B（跨模块） | **禁止直接调用**；只能通过 task 目录下的 content-addressed 产物（evidence / artifact）+ `events.jsonl` 间接协作 | 见 J10：传引用不传内容 |
| 模块 → UI | 禁止；UI 只读 report/events | §9.2 |

### 3.6 接入一个全新开源工具：需要改核心代码吗？

**默认不需要。** 七步，全部在核心之外完成：

| 步 | 动作 | 产物 | 改核心？ |
|---|---|---|---|
| 1 | 发现与研究（是否有能力、活跃度、替代品） | 研究条目（§6.1） | 否 |
| 2 | 许可证审查（SPDX、传染性、NOTICE 义务） | 决策记录 | 否 |
| 3 | 能力评估（是否真的比自研强、维护成本） | 复用决策（M1–M3 口径） | 否 |
| 4 | 选复用方式（适配器 / fork / vendored / 只借鉴） | §6.2 四选一 | 否 |
| 5 | 写 adapter（`discover/run/normalize`）+ `module.json` | 独立包 | 否 |
| 6 | 版本跟踪（manifest 固定上游 tag/commit + 哈希） | 清单 | 否 |
| 7 | 上游更新（CI 比对 + 契约测试） | 测试报告 | 否 |

**唯一需要改核心的情形**（必须显式记录理由）：工具的输出需要**改变聚合语义**（比如引入"部分可信"的第三态），或需要新的门禁级别。这类变更属于 L2 契约变更，必须走 schema 版本流程（§10.3），不能由模块自行决定。

---

## 4. 数据契约三层

### 4.1 分层原则

判据只有一条：**这个对象是否被"至少两个互不相关的模块"以相同语义需要？**

- 是 → 平台级（L2）；
- 否 → 模块私有（L1 内部）；
- "形状不同但语义相同" → 适配对象（转换层，不两边都改）。

反面判据（防止过度设计）：**只被一个模块需要、且未来半年不可能有第二个消费者的对象，一律不进平台**。

### 4.2 平台级公共对象（5 个 + 1 个枚举）

#### （1）`Subject` —— 被作用的对象

```python
@dataclass(frozen=True)
class Subject:
    kind: str                  # "worktree" | "commit" | "file" | "artifact" | "external"
    locator: str               # 脱敏后的定位：repo 相对路径 / sha / artifact id
    snapshot_id: Optional[str] # 若该模块定义了自己的快照，填它的 id
    digest: Optional[str]      # 若可内容寻址，填 sha256（脱敏后）
```

这是 v2.1 `snapshot_id` 的**上位抽象**。验证模块的 `snapshot_id` 是 `Subject.snapshot_id` 的一个取值；未来对一个 PDF、一份对话导出、一个构建产物做验证，都能用同一个字段表达，不需要新对象。

#### （2）`Evidence` —— 证据

平台只需要 v2.1 `EvidenceObject` 的**六个字段**，其余是验证模块私有：

| 平台字段 | 说明 |
|---|---|
| `evidence_id` | 内容寻址（`ev1-` + sha256[:16]，字段集由模块声明） |
| `subject_ref` | 指向 `Subject.snapshot_id`，**跨快照引用即无效** |
| `content_sha256` | 存储内容（脱敏后）的哈希 |
| `admissibility` | `admissible` / `suspect` / `inadmissible`（**v2.1 的 `evidence_trust` 上升版**） |
| `produced_by` | `module_id` + `module_version` + `capability` |
| `kind` / `type` | 开放字符串，模块自定义 |

**为什么 `admissibility` 必须上升**：任何模块都会遇到"我的输入工具可能不可信"（外部 SAST 版本不对、JUnit 可能被伪造、Agent 自报可能撒谎）。这是通用问题，语义完全同构。而 `evidence_trust` 的取值 `trusted/suspect/void` 正好对应，只需把 `void` 改名为 `inadmissible`（`void` 对非法律语境太隐晦）。

**为什么 `object_status` 不上升**：`verified/mutated/unresolved` 描述的是"冻结快照 vs 当前工作区"这一特定验证装置的状态。对"验证一份 PDF 有没有被改"没有意义，对"验证一个 Agent 的对话记录"也没有意义。让它外溢会迫使所有模块假装自己有 worktree。

#### （3）`Result` —— 一个模块一次调用的结果

```python
@dataclass(frozen=True)
class Result:
    result_id: str
    task_id: str               # 平台级关联键（§7.2）
    module_id: str
    module_version: str
    capability: str
    subject: Subject
    verdict: str               # PASS|WARNING|FAIL|SKIPPED|ERROR（复用五态，不新增枚举）
    rows: Tuple["ResultRow", ...]
    findings: Tuple[dict, ...] # 保持 v2.1 的 Finding 形状
    evidence_refs: Tuple[str, ...]
    started_at: str
    ended_at: str
    interrupted: bool
    detail: dict               # 模块私有附加信息，平台不解释
```

`verdict` **复用现有 `CheckStatus` 五值** [A]，不引入新枚举——这是刻意的：两套状态枚举是多模块系统的经典腐化点（"这个 pass 和那个 PASS 是不是一回事"）。

#### （4）`ResultRow` —— 渲染行（视图对象，不是领域对象）

```python
@dataclass(frozen=True)
class ResultRow:
    key: str        # check 键（含命名空间）
    title: str
    order: int
    status: str     # 五态
    severity_hint: str  # info|low|medium|high|critical（仅供排序，不参与门禁）
    summary: str
    evidence_refs: Tuple[str, ...]
```

这是 v2.1 `DimensionSpec` 的**投影**，不是它的等价物：`ResultRow` 没有 `gate`、没有 `required`、没有 `aggregate`——**门禁是平台的事，不是行的事**。这样第三方模块永远无法通过 `rows` 影响退出码，堵死"插件偷偷 gate"的路径（v2.1 §3.3-5 想用散文约定这件事，这里用类型系统做）。

#### （5）`Event` —— 见 §7.2。

#### （6）`Verdict` 映射 —— 见 §8.3 / C8。

### 4.3 模块私有对象（明确不外溢）

| 对象 | 归属 | 外溢后果 |
|---|---|---|
| `DimensionSpec` | `core.change_verification` | 强制所有模块"有维度"，把对话/工作流模块塞进验证模型 |
| `Snapshot` / `SnapshotBinding` | 同上 | 无 worktree 的模块被迫伪造快照 |
| `object_status` | 同上 | 语义无意义 |
| `ChangeSet` / `FileClassifier` 输出 | 同上 | 变更检测是验证专属 |
| `IntegrityFinding` | 同上 | AST 对比专属 |
| `CommandSpec` / 信任链 T0–T4 | 同上（但**权限模型**上升，§8） | 信任链是"执行测试命令"专属；但"输入从哪来"是通用问题 → 只上升 `origin` 字段 |
| `ExecutionResult` | 同上 | — |

一句话：**v2.1 的 §1、§2、§3.2、§4.2（层 A 部分）留在模块内；§4.2 层 B、§5 的六个字段上升。**

### 4.4 适配对象（转换层）

| 适配对象 | 从 | 到 | 谁负责 |
|---|---|---|---|
| `Envelope` | Class B stdout | `Result` + `Evidence[]` | L3 容器 |
| `ResultRow` | `DimensionSpec` | 渲染行 | 模块自己（core 用注册表生成） |
| `HandoffPackage` | 任务 + 结果 + 证据 | 可粘贴文本 | §5.3 |
| `ModuleReportBlock` | `Result[]` | `report.json` 的 `modules.<id>` | L3 容器（§10.3） |

**适配对象的关键性质：它只在边界存在，不进入任何模块的内部状态。** 一旦某个模块开始直接消费 `ResultRow`，它就与渲染层耦合了。

### 4.5 任务书 12 个候选对象的裁决

| 对象 | 裁决 | 理由 |
|---|---|---|
| `Project` | **不要**（用 `Subject.locator` 表达） | "项目"= 一个目录路径；为它建对象会引出"项目注册表/项目元数据"，是纯需求膨胀 |
| `Workspace` | **不要对象，只要配置文件** | 工作区 = 一组本地根 + 设置；它是 config，不是事件源对象 |
| `Module` | **现在就实现**（`ModuleManifest`） | 唯一被"接入第三方"直接需要的对象 |
| `Agent` | **预留**（`AgentRef` 三字段：`id`/`kind`/`declared_by_user`） | 可观察性有限（§5.1），现在建完整对象必然虚构字段 |
| `Task` | **现在就实现**（`task_id` + 5 态 + 时间戳，4 字段） | 是所有跨模块关联的锚点；晚加会改 evidence_id 字段集（最贵的一处） |
| `TaskExecution` | **预留**（= `Result` 的多次实例，靠 `task_id` 聚合） | 独立建对象会与 `Result` 重复 |
| `Event` | **现在就实现**（最小 9 字段） | §7 |
| `Artifact` | **预留**（`path` + `sha256` + `media_type`，不用对象，用字段组） | 现在没有多产物场景；预留字段不花钱 |
| `Evidence` | **现在就实现**（6 字段） | 已经必须做（P0-5） |
| `VerificationResult` | **现在就实现**（= `Result`） | — |
| `Connector` | **预留**（= `ModuleManifest.kind=out_of_process` + `connector.*` 命名空间，不建新对象） | Connector 本质就是一个 Class B 模块；单独建类型是重复建模 |
| `DimensionSpec` | **私有** | §4.3 |

> 结论：12 个候选里**只新增 5 个真实对象**（`ModuleManifest`、`Task`、`Subject`、`Evidence`、`Event`）+ **2 个视图对象**（`Result`、`ResultRow`），其余要么是字段组、要么是配置、要么必须等真实需求。这与"不要把所有数据模型强行塞进一个公共模型"完全一致。

---

## 5. Agent 接入与协作预留

### 5.1 可观察性事实（不得违反）

已有研究结论 [B]：主流 Agent 工具的**工具调用、文件编辑、完成信号**可观察；**内部思考、内部任务队列、真实进度百分比**基本不可观察。v2.1 §2.5 同结论。

因此平台对 Agent 只建模三件事：

1. 用户输入/粘贴的**提示词原文**（来源=用户，可信度为"用户陈述"）；
2. 用户粘贴回来的**Agent 输出原文**（同上）；
3. 本地文件系统的**实际变化**（来源=文件系统，可信度最高）。

**禁止**：`agent_thought`、`progress_percent`、`agent_confidence`、自动推断"Agent 完成了 80%"。

### 5.2 三个角色的定位

| 角色 | 是什么 | 不是什么 | V1 |
|---|---|---|---|
| **Agent Connector** | 一个 Class B 模块：能把上下文**送出**（写文件/调 MCP tool/输出到剪贴板）并把结果**收回**（读文件/读粘贴） | 不是"接管 Agent"；不是"读 Agent 会话" | 只做协议与格式定义，不做实现 |
| **Conversation Bridge** | 一个**文档格式**（`HandoffPackage`），不是一个引擎 | 不是消息总线 | 定义格式（§5.3） |
| **Task Orchestrator** | 未来：把多个模块/Agent 的调用串成流程 | 不是现在的必需品 | **不做**。V1 的 `verify` 就是单任务编排器 |

### 5.3 `HandoffPackage`（V1 就能做，零依赖）

用户当前的真实痛点：在 ChatGPT 与 WorkBuddy 之间反复复制提示词、转发报告 [用户陈述]。这个痛点**不需要架构解决**，需要一个**结构良好的可粘贴文本**。

```json
{
  "handoff_version": "1.0",
  "task_id": "tsk-20261213-...",
  "for_agent": { "kind": "chatgpt|workbuddy|other", "declared_by_user": true },
  "goal": "用户原话，未改写",
  "acceptance": ["可勾选的验收条件（来源标注为推断）"],
  "current_state": {
    "verdict": "FAIL",
    "rows": [{ "key": "tests_integrity", "status": "FAIL", "summary": "..." }],
    "confirmed_defects": 1
  },
  "evidence_refs": ["ev1-..."],
  "open_questions": ["..."],
  "do_not": ["不要修改被标记为 confirmed 的断言", "..."],
  "redaction": { "applied": true, "removed_keys": ["project_path"] }
}
```

三条设计约束：

1. **`goal` 必须是原文**，不做"提示词增强"（已有负面证据 [B]）。
2. **`evidence_refs` 只是引用**，默认不内联证据正文——粘贴出去的内容越少，泄露面越小；需要时用户显式 `--include-evidence`。
3. **`do_not` 是产物**：把"哪些断言不能动"写进交接包，是验证模块对多 Agent 协作的唯一真实贡献（别的工具不做这个）。

### 5.4 MCP 作为首选协议（而非自研 Agent 协议）

理由（[B] + 设计判断）：

- MCP 已成事实标准，Cursor / Claude Code / Windsurf / WorkBuddy 类工具普遍支持 [B]；
- 一个 MCP server 就把 OpenProof 的能力暴露成 tools，不需要为每个 Agent 写适配器；
- 零运行时依赖的张力：MCP server 作为 **Class B 独立进程**（可选安装），核心不引入 SDK 依赖 → 不破坏红线 2。

**因此**：Agent 接入 = `connector.mcp.openproof`（一个 Class B 模块），暴露 `scan` / `verify` / `handoff` 三个 tool。**V1 不做**，但 §12 要求把 tool 的入参/出参在本文档定死，避免将来改形状。

### 5.5 明确不做

- 不做"多 AI 同屏对话"（那是聊天聚合器，与可信验证无共享语义，见 §14 R13）；
- 不做"自动把 A 的回复转发给 B"（无人确认的自动转发＝把幻觉传播自动化）；
- 不做 Agent 内部进度（§5.1）。

---

## 6. 优秀开源项目集成机制

### 6.1 七步流水线（每步都有产物，缺一步不许合并）

| 步 | 关键问题 | 产物 | 卡点 |
|---|---|---|---|
| 1 发现 | 这个能力我们真的需要吗？有没有更小的替代？ | `research` 条目（含 star/活跃度/最后提交/issue 响应） | 无明确用户价值 → 停 |
| 2 许可 | SPDX 是什么？传染性？NOTICE 义务？专利条款？ | 许可证结论 + 义务清单 | GPL/AGPL 进核心 → **硬停**（见 §6.3） |
| 3 评估 | 自研成本 vs 集成成本 vs 维护成本 | 复用决策（沿用 `MODULE_REUSE_DECISIONS` 口径） | 集成成本 > 自研 → 停 |
| 4 方式 | 适配器 / fork / vendored / 只借鉴 | 四选一（§6.2） | 无理由选 vendor → 停 |
| 5 封装 | 统一接口是否真的统一？状态映射是否无损？ | adapter + manifest + 契约测试 | 状态映射有损（把 ERROR 映射成 PASS）→ 停 |
| 6 跟踪 | 上游版本怎么固定？升级怎么验证？ | 清单条目（tag/commit/sha256） | 无版本固定 → 停 |
| 7 更新 | 上游 breaking change 谁负责？ | 升级 PR 模板 + 契约测试基线 | 无测试 → 停 |

### 6.2 四种复用方式与"污染边界"

| 方式 | 污染风险 | 允许条件 | 本项目政策 |
|---|---|---|---|
| **adapter**（外部进程调用） | **零**（不同进程、不同依赖树、不同语言） | 有可用 CLI/可执行文件 | **默认首选** |
| **fork**（改上游代码） | 中（需长期 rebase） | 上游停止维护且能力不可替代 | 需单独决策记录 |
| **vendored**（拷进 `openproof/`） | **高**（依赖、风格、许可证都进核心） | 纯函数、零依赖、<300 行、许可证兼容 | **原则上禁止**；例外需 3 条同时满足 |
| **只借鉴**（照思路自研） | 低（但可能"抄错"） | 算法/接口思想 | 允许；必须在文档标注来源（§6.3） |

**"不污染"的三条硬机制**：

1. **依赖隔离**：Class B 自建 venv 或用独立二进制；核心 `requirements` 永远为空。CI 断言 `openproof/` 下无 `import requests/httpx/pydantic/...`（可机检）。
2. **数据结构隔离**：Class B 只输出 `Envelope`（§4.4），其内部数据结构不得出现在 `report.json` 里。**任何上游的 DTO 都必须在 adapter 边界被翻译掉**。
3. **版本隔离**：每个 adapter 的 manifest 固定上游版本 + 二进制 sha256；升级是独立 PR，不随核心发版。

### 6.3 许可证与归属（红线）

- 每个 Class B 模块**必须**自带 `NOTICE`/`LICENSE`（上游原文），manifest 的 `license` 字段为 SPDX 标识；
- 核心 `docs/THIRD-PARTY.md` 已存在 [A]，需扩展为**按模块分节**，列：模块 ID / 上游 / 版本 / 许可证 / 修改说明（fork 时必需）；
- **不得去除版权头、不得改许可证、不得把上游作者写成自己**；
- "只借鉴思路"也需在代码注释与文档中标注"设计参考：<项目> (<license>)"——这不是法律要求，是可审计性要求。

### 6.4 组件替换契约

要让"一个开源组件可被独立替换"，需要三个东西同时存在：

1. **能力边界**：manifest 的 `capability.id` 是替换单位（不是模块）。两个模块可以声明同一个 `capability.id`，用户切换 → 报告里 `produced_by` 变化，语义不变。
2. **契约测试**：每个 capability 有一组 input→expected-status 的固定用例，替换者必须全过。
3. **降级路径**：被替换/缺失时状态是 `SKIPPED`，不是 `PASS`。

---

## 7. 事件与任务体系

### 7.1 事件 vs 命令（这一节决定是否要建总线）

| | 事件（Event） | 命令（Command） |
|---|---|---|
| 语义 | 已经发生的事实 | 请求做某事 |
| 可变性 | 不可变、只追加 | 可重试、可取消、可失败 |
| 重试 | **不重试**（重试会产生假事实） | 需要重试与幂等键 |
| 顺序 | 单调 seq | 与顺序无关 |
| 消费者 | 多个（UI、报告、审计） | 一个（执行者） |

**结论 [D]**：OpenProof 是单进程、同步、单用户的 CLI。**没有并发生产者，没有跨进程消费者**，消息队列/事件总线的全部价值（解耦、削峰、广播、重放）在这里都无法兑现，而成本（依赖、运维、时序调试）立刻兑现。**V1 不建总线**，建 `events.jsonl`。

### 7.2 最小事件模型

```python
@dataclass(frozen=True)
class Event:
    event_id: str      # sha256(task_id + ":" + seq)[:16]（确定性，非随机）
    seq: int           # 每任务单调递增，从 0 开始，无空洞
    task_id: str
    ts: str            # UTC ISO-8601
    type: str          # 见下表
    source: dict       # {"kind":"core|module|connector|user","id":"...","version":"..."}
    module_id: str | None
    agent_ref: dict | None   # {"kind":"chatgpt","declared_by_user":true}
    subject_ref: str | None  # snapshot_id / artifact id
    payload: dict      # 小、可序列化、不含证据正文（只放摘要与 ref）
    causation_id: str | None # 触发它的上一条 event_id
```

事件类型（10 类为下限，允许扩展，但**扩展必须先注册到 `docs/events.md`**）：

| 类型 | 何时 | 关键 payload |
|---|---|---|
| `TASK_CREATED` | 用户开始一个任务 | goal 摘要、subject.locator |
| `TASK_ASSIGNED` | 指派给 Agent（用户操作） | agent_ref |
| `MODULE_ENABLED` / `MODULE_UNAVAILABLE` | 生命周期 | module_id、原因 |
| `AGENT_PROMPT_SENT` | 交接包生成 | handoff sha256（不存正文） |
| `AGENT_RESULT_INGESTED` | 用户粘贴回来 | 来源、sha256 |
| `VERIFICATION_STARTED` | 调用 verify | base/head、execute 标志 |
| `VERIFICATION_PROGRESS` | 每维度完成 | **只有阶段名，没有百分比** |
| `VERIFICATION_COMPLETED` | 聚合完成 | verdict、rows 摘要、confirmed_defects |
| `ARTIFACT_CREATED` | 落盘产物 | path、sha256、media_type |
| `EVIDENCE_CREATED` | 证据落盘 | evidence_id、admissibility |
| `TASK_FAILED` / `TASK_INTERRUPTED` | 失败/中断 | reason |
| `TASK_COMPLETED` | 交付 | 最终 verdict + 完整性标志 |

> `VERIFICATION_PROGRESS` 的 payload **禁止** `percent`。允许的是 `{"stage":"tests_execution","done":3,"total":8}`——这是**可数的阶段数**，不是时间估算。UI 若显示进度条，分母必须是 `total`，且必须标注"按阶段计，非按时长"。

### 7.3 存储

```
<out>/tasks/<task_id>/
  task.json            # 4 字段：task_id / created_at / goal_digest / subject
  events.jsonl         # append-only，一行一事件
  report.json          # 最终报告（schema 1.1，§10.3）
  evidence/
    index.json         # 索引 + 自身 sha256
    ev1-xxxx.jsonl     # sidecar 片段
  .inflight            # 存在 = 有未完成调用（见 7.4）
```

**不需要数据库。** 一个任务目录可以整体复制、整体删除、整体归档——这是"证据可携带"的最小实现。

### 7.4 幂等、重试与恢复

- **幂等**：`event_id = sha256(task_id+seq)`，`seq` 单调 → 天然唯一。写入用"读末行 seq + 1 + `O_EXCL` 锁"，冲突则重读。
- **重复事实**：同类型同 subject 的事件（如两次 `ARTIFACT_CREATED` 同 sha256）在**读取侧**去重（`(type, subject_ref, content_sha256)`），不阻止写入——因为"真的创建了两次"也是事实。
- **不重试**：事件不重试。需要重试的是 `capability` 调用，由容器在**同一次调用内**做（最多 N 次），每次尝试产生独立 `Event`，`causation_id` 指向同一 `VERIFICATION_STARTED`。
- **恢复**：启动时若发现 `.inflight` 且无对应 `VERIFICATION_COMPLETED` → 追加 `TASK_INTERRUPTED`，该任务 `verdict=ERROR`（与 v2.1 §2.4 "用户中断 → ERROR" 一致）。**绝不"续跑"**——续跑会产生一个跨两次执行的虚假结果。

### 7.5 任务状态机（5 态，与 `CheckStatus` 同构）

```
                 ┌──────────► FAILED ──────┐
CREATED ──► RUNNING ──► COMPLETED ──► 终态   │
                 └──────────► INTERRUPTED ──┘
                 └──────────► BLOCKED（等待用户输入/授权）
```

`BLOCKED` 是必须有的第五态：多 Agent 协作里"等用户批准执行测试"是常态，没有它就只能假装 RUNNING。进度表达用**当前阶段名 + 已完成阶段数/总阶段数**，不用百分比。

---

## 8. 安全与权限体系

### 8.1 先说实话：V1 唯一的真边界是 OS 进程

| 边界 | 是否真实存在 | 说明 |
|---|---|---|
| 进程边界 | ✅ | Class B 子进程崩溃/挂死不影响核心；权限可按进程授予 |
| 只读 git | ✅ | `git` 只读命令不修改仓库 |
| 文件系统只读 | ⚠️ 部分 | 核心自己只读；**测试进程可任意写**（v2.1 §2.5 已列） |
| 网络隔离 | ❌ | 无沙箱，测试代码可联网 |
| 内存/CPU 限额 | ❌ | 只有超时 |
| 同进程权限检查 | ❌ | **in-process 的"权限校验"可被同进程代码绕过，属表演** |

**因此**：权限体系只在**进程边界**上可执行。这也是 J1（Class B 必须独立进程）的安全理由，不只是工程理由。

### 8.2 权限模型（4 类，不多不少）

| 权限 | 含义 | 可执行性 | 默认 |
|---|---|---|---|
| `fs.read` | 读 `subject.locator` 范围内文件 | ✅ 可信（模块自己遵守，但读多读少不构成安全风险） | 授予 |
| `fs.write.tmp` | 只能写输出目录 | ✅ 可信（输出目录是宿主给的，模块不知道其它路径？**不，它知道**——所以这是"约定"不是"强制"） | 授予 |
| `proc.exec` | 启动子进程 | ⚠️ 只能"声明 + 记录 + 用户确认"，无法强制 | **每次需用户确认**（CLI 交互或 `--allow-exec`） |
| `net` | 任何网络访问 | ❌ **无法强制**（无沙箱） | **默认拒绝，且拒绝时只是"不授予"，不是"阻断"** |

诚实结论（必须写进文档与 UI）：`proc.exec` 与 `net` 的"拒绝"是**契约层拒绝**（宿主不为之提供通道、报告标注为未授权），**不是内核层强制**。任何"我们禁止了联网"的表述都是虚构，除非未来引入容器/防火墙。

### 8.3 信任等级（4 级，按"谁写的代码"）

| 级别 | 对象 | 授予的权限上限 | 是否可 gate |
|---|---|---|---|
| T0 | 核心自己（Class A `core.*`） | 全部 | 可以（hard gate） |
| T1 | 项目维护的 Class B（`ext.*`，同作者） | `fs.read` + `fs.write.tmp` + 确认后 `proc.exec` | 可以（soft gate，且需显式声明） |
| T2 | 第三方 Class B（外部作者） | `fs.read` + `fs.write.tmp` | **不可 gate**（v2.1 §3.3-5 已定此规则） |
| T3 | Agent Connector（`connector.*`） | 只读写交接包 | **不可 gate，永不参与 verdict** |

T3 永不 gate 是硬规则：**Agent 的自述不能影响代码可信度判定**。否则"Agent 说自己通过了"就能把 FAIL 洗成 PASS。

### 8.4 数据传递最小化

- 模块之间**只传引用**：`evidence_id` / `artifact path + sha256` / `snapshot_id`。
- 要传内容，必须显式 `--inline-evidence` 且报告记录"本次内联了 N 条证据"。
- 跨任务复用证据：**禁止**（`snapshot_id` 不同则 `subject_ref` 不匹配 → 判定无效，v2.1 真值表 #17 已锁）。

### 8.5 证据访问

- 证据文件权限：`0600`（仅用户）。
- 报告默认脱敏（`project_path` 等），`--include-path` 才输出绝对路径 [A]。
- 证据 `index.json` 自带 sha256；消费方读取前校验（v2.1 §5.5 已设计）。
- **不做**：证据加密（无密钥管理，加密会制造"我们保护了证据"的错觉，而密钥就在同目录）。

### 8.6 不得宣称的安全属性（清单）

不得写"沙箱""隔离环境""安全执行""无法绕过""防止数据外泄"。可以写："测试命令不经项目配置""环境变量白名单""超时并终止进程组""执行前后指纹比对，不一致则拒绝结论""报告与证据可校验一致"。

---

## 9. 可视化统一工作台

### 9.1 定位（沿用已定结论，不重新论证）

`TASK_CENTER_AND_DASHBOARD.md` 已定：**不自研工作台底座**，优先"叠加到 agentplay 类观察器" [B]。本文只补三条架构约束，不重复信息架构。

### 9.2 唯一数据入口（这是本节的实质内容）

**UI 只允许读两个东西**：`report.json`（schema 1.1）+ `events.jsonl`。UI **不得** import 任何模块、不得直接读 evidence sidecar 之外的内部结构。

推论（很重要）：**`report.json` + `events.jsonl` 就是平台的公开 API**。因此：

- schema 1.1 的模块块设计（§10.3）不是"证据学的副产品"，是**UI 契约**；
- `ResultRow` 必须包含 `key/title/order/status/summary` —— 这正好是 UI 需要的全部，多一个字段都是泄漏；
- 未来任何模块想让 UI 显示得更好，只能改自己的 `rows`，不能要求 UI 加代码分支。

### 9.3 模块独立界面 vs 统一框架

| 谁拥有 | 什么 |
|---|---|
| **平台** | 导航、任务列表、时间线、状态徽标、证据抽屉、错误呈现规范 |
| **模块** | 一个"面板"：它自己的 `rows` + 它自己的详情渲染（可选，用受限的声明式描述，不用代码） |
| **禁止** | 模块注入 JS/HTML；模块自定义路由；模块自带导航 |

理由：允许模块注入 UI 代码 = 允许模块在用户浏览器里执行任意代码，等于把 §8 的信任模型全部作废。

### 9.4 跨模块工作流

V1 **不做**工作流编辑器。跨模块的唯一形态是：一个任务目录里累积多个 `Result`，UI 按 `order` 平铺 + 按 `module_id` 分组。等到有 3 个以上模块真实共存、且用户明确要求"先 A 后 B 视结果而定"时，再做 `flow.*`。

---

## 10. v2.1 兼容性分析

### 10.1 可直接上升为平台契约（不改 v2.1）

| v2.1 概念 | 上升为 | 说明 |
|---|---|---|
| 五态 `CheckStatus` [A] | `Verdict` | 已是最小公共枚举，直接用 |
| `evidence_trust` | `Evidence.admissibility` | 改名（`void`→`inadmissible`），语义不变 |
| `snapshot_id` 强绑定 | `Subject` + `subject_ref` | 上位抽象 |
| `evidence_id` 内容寻址（§5.1b 字段集） | 平台证据身份 | 字段集由模块声明，平台只要求"确定性" |
| 未知维度"读路径 fail-open"（§3.3-3） | 平台读取规则 | 所有消费者共用 |
| C8 独立门禁 | `capability.gate` | 从"模块级开关"变成"能力级声明" |

### 10.2 必须留在模块内

`DimensionSpec`、`Snapshot`、`SnapshotBinding`、`object_status`、`ChangeSet`、`CommandSpec`/信任链、`IntegrityFinding`、`sufficiency`、`confirmed_defects`、`binding_strength`、排除表。理由见 §4.3。

### 10.3 需要改造才能"平台友好"的 5 处

| # | 现状（v2.1） | 问题 | 建议 |
|---|---|---|---|
| A1 | `verification` 是报告顶层单块 | 第 2 个模块要加第 2 个顶层键 → 每模块一次 schema minor | 改为 `modules: { "<module_id>": {…} }`，`verification` 成为 `modules["core.change_verification"]`。**1.1 从未发布过，无需 alias** |
| A2 | 未知维度靠 `importlib.metadata` entry point 判定 | 元数据可被任意 `pip install` 伪造；且需读元数据才能做安全判定 | 改为**命名空间字符串规则**（§3.2）：键必须落在 `checks_namespace` 内 |
| A3 | `DimensionSpec` 含 `gate/required/aggregate` | 行（view）与门禁（policy）耦合；第三方若拿到 `DimensionSpec` 就能影响退出码 | 拆成 `ResultRow`（无 gate）+ 平台策略表（宿主持有） |
| A4 | `tests` 镜像 `tests_execution` | 兼容债；若成为范式，每个模块都会造镜像键 | 保留 V1 的 M1/M2/M3，但**声明为一次性兼容机制**，写明移除条件（§11 C4） |
| A5 | `VerdictGate` 与 `exit_codes.evaluate` 双裁决点 | 两个地方能改退出码 → 不可解释 | 收敛为：`Aggregator` 产 `verdict` → 平台单点 `verdict_to_exit()`；`evaluate` 降级为其中一条规则 |

### 10.4 与既有平台文档的冲突（本轮只登记，不修改旧文档）

| # | 冲突 | 旧文档位置 | 本文立场 |
|---|---|---|---|
| X1 | 聚合规则："任一检查 ERROR → 整体 ERROR" | `TASK_CENTER_AND_DASHBOARD.md` §9 | 作废。v2.1 双层模型（FAIL 可高于 ERROR，且按可信度过滤）为准 |
| X2 | "schema 1.0 不变，仅可选加字段" | `UNIFIED_PLATFORM_ARCHITECTURE.md` §6 | 作废。必须升 1.1（`Finding.from_dict=cls(**d)` 遇新键 TypeError [A]） |
| X3 | "四态语义" | 同上 §3.3 | 更正为**五态模型 / 四态门禁**（v2.1 §3.1 已修，旧文档未同步） |
| X4 | `EvidenceRecord.evidence_id` = 哈希(task_id+结果+时间戳) | 同上 §3.4 | 作废。带时间戳不是内容寻址（v2.1 §5.1b）；且会破坏去重 |
| X5 | "不采用动态加载任意第三方插件代码" | 同上 §4 | **部分保留**：V1 仍不加载；但平台不"永久禁止"，改为"需单独信任评审"（v2.1 §7） |
| X6 | 统一任务模型 `VerificationTask` 字段 | 同上 §3.1 | 收敛为 4 字段 `Task`（§4.5），其余进 `Subject` 或模块私有 |
| X7 | 工作台"5 检查卡片" | `TASK_CENTER_AND_DASHBOARD.md` §7 | 更正为"遍历 `ResultRow`"（默认 5 行，启用 verify 后 8 行） |

> 冲突不是"旧文档写错了"，而是**旧文档写在 v2.1 之前**。建议在获得授权后统一修订三份旧文档的对应章节，避免实现者面对两套语义。

### 10.5 结论

v2.1 **可以**成为平台的标准模块，但需 5 处改造（§10.3），其中 **A1（`modules` 容器）与 A2（命名空间）是不可延后的**——它们在 schema 首次发布后就变得昂贵（A1 要发 minor，A2 要改安全判定逻辑）。

---

## 11. C1–C9 在平台视角下的复核

| # | v2.1 结论 | 平台视角的影响 | 本文建议 | 是否改 v2.1 |
|---|---|---|---|---|
| **C1** | 升 schema 1.1，加 `verification` 顶层块 | 若每模块一个顶层键，第 N 个模块发 1.N；UI 要为每个键写分支 | **升 1.1，但用 `modules` map**（A1）。`verification` 作为 `modules["core.change_verification"]` | **改**（§5.4 的 JSON 形状） |
| **C2** | 双层：`object_status` + `evidence_trust` | `object_status` 是模块私有；`evidence_trust` 是平台公共 | 双层保留；**层 A 留模块内，层 B 上升为 `admissibility`** | 改（命名与归属，语义不变） |
| **C3** | 新子命令 `openproof verify` | 模块变多后子命令会爆炸；但 `scan`/`verify` 是产品核心动词，值得保留 | **`verify` 保留**；另设通用逃生口 `openproof run <module_id> <capability>` 给 Class B | 补一条 |
| **C4** | `tests` 镜像 `tests_execution`（M1/M2/M3） | 若成为范式，每模块造镜像键 | **保留 V1**，但加"移除条件"：当 `checks` 完全由注册表驱动 + 所有消费者遍历 `rows`，即删除镜像 | 补移除条件 |
| **C5** | 统一默认 True（推翻 CLI True/库 False） | **平台改变了权重**：库 API 会被其它模块/Agent 调用，"调用即执行代码"是提权 | **改为：CLI 默认 True（人授权）；库 API 无默认，`execute` 为必填关键字参数**。不对称仍在，但不再是"默认值不对称"，而是"授权主体不同" | **改（再次推翻）** |
| **C6** | 按来源分级 + 读路径 fail-open | entry-point 判定可伪造；且第三方 gate 必须为 False | 分级保留，**判定依据改为命名空间字符串**（A2）；T2 级永远不可 gate | 改（判定机制） |
| **C7** | `weak` 仅提示 | 平台无影响（`sufficiency` 是模块私有） | 维持 | 否 |
| **C8** | 模块 FAIL 独立门禁 | 若全局生效会改变现有 `scan` 行为（用户升级后 CI 变红） | **限定为 `capability.gate=="hard"` 时生效**；`scan` 的 legacy 路径保持 `--fail-on` 语义 | 补限定 |
| **C9** | 排除表可扩展但降 `binding_strength` | 平台需要泛化："任何能削弱结论的输入都必须落盘" | 泛化为 `attestation.weakening_inputs[]` + `binding_strength`；**排除表本身留模块内** | 补泛化字段 |

**C5 为什么要再推翻一次**（这是本轮唯一对 v2.1 的实质性反转）：

上一轮的理由是"同一函数两种语义不好"。平台视角下这个理由被更强的理由压过：库 API 的调用方从"用户"变成了"其它模块和 Agent"。`verify(execute=True)` 作为默认值意味着**任何模块调用它都会触发任意代码执行**——这与 §8.3 的 T2/T3 权限上限直接冲突（T2 不得 `proc.exec`）。两个选择：

- 保持默认 True，则必须在库层再加"调用方必须持 `proc.exec`"的检查 → 又回到"in-process 权限检查是表演"；
- 库层无默认，则调用方必须显式写 `execute=True`，这是**代码里的授权声明**，可审计、可 grep、可 review。

选后者。CLI 的 True 则由"用户敲了这个命令"承担授权语义，报告里记录 `execute=true` 来源为 `cli_user`。

---

## 12. V1 最小实现范围

### 12.1 现在必须实现（缺了 V1 不成立）

| 项 | 为什么必须现在 |
|---|---|
| v2.1 的四个 P0 契约（注册表、双层聚合、证据对象、快照） | 模块本身的地基 |
| `Task`（4 字段）+ `task_id` 贯穿 `Result`/`Evidence`/`Event` | **晚加会改 `evidence_id` 字段集**，届时所有历史证据 id 失效 |
| `Result` / `ResultRow` / `Evidence`（6 字段）/ `Subject` | 平台契约的最小集合 |
| schema 1.1 + `modules` 容器（A1） | 首次发布后改形状要发 minor |
| check 键命名空间规则（A2） | 安全判定机制，晚改等于换实现 |
| `events.jsonl` + 单调 seq + `.inflight` | 中断可检测；成本极低（一个 append 函数） |
| `ModuleManifest` **校验器**（只读，不加载） | 让"模块"从第一天就是可描述、可校验的 |
| `verdict_to_exit()` 单点映射 | 避免两个裁决源永久共存 |

### 12.2 现在必须预留接口（写进规范，不写代码）

| 项 | 预留形态 | 成本 |
|---|---|---|
| `Capability` 的 `gate/determinism/side_effects` 字段 | manifest schema 里定死（空实现） | 0 |
| `openproof run <module_id> <capability>` 的 argv 约定 | 文档定死，命令返回 `USAGE(2)` + "未实现" | 0 |
| MCP tool 的入参/出参形状（`scan`/`verify`/`handoff`） | 文档定死 | 0 |
| `HandoffPackage` 的 JSON 形状 | 文档定死（V1 可先只导出，不导入） | 低 |
| `Envelope` 的 JSON 形状 | 文档定死 | 0 |
| 权限枚举 `fs.read/fs.write.tmp/proc.exec/net` | 写进 manifest schema | 0 |
| 事件类型表（≥12 种） | `docs/events.md` | 低 |

### 12.3 后续模块开发时再实现

- Class B 运行时宿主（发现→子进程→Envelope 收集）；
- `connector.mcp.openproof`（MCP server）；
- `HandoffPackage` 导入（从 Agent 输出反解析）；
- 事件查询/聚合（`events.jsonl` 的 CLI 视图）；
- 模块健康自检（`doctor` 扩展）；
- 工作台（叠加到既有观察器）；
- 跨模块工作流 `flow.*`。

### 12.4 暂时不值得投入

| 项 | 为什么不做 |
|---|---|
| 事件总线 / 消息队列 / Kafka | 单进程同步 CLI，无并发生产者（§7.1） |
| 数据库（SQLite 也算） | 任务目录可复制、可删除、可归档；DB 会引入迁移与并发问题 |
| 插件沙箱 / 容器 / seccomp | 需用户授权与环境依赖；V1 用"进程边界 + 契约拒绝"足够 |
| 统一"健康分"/"安全分" | 跨模块数值不可比，制造虚假确定性（§14 R5） |
| 模块间热插拔与依赖联动 | 让"为什么这次没验证"不可解释 |
| 对话聚合器（多 AI 同屏） | 与可信验证无共享语义；是另一个产品（§14 R13） |
| 通用工作流 DSL | 没有 3 个真实模块前，DSL 必然是错的 |
| 证据加密 / 密钥管理 | 密钥与密文同目录，收益为负 |

---

## 13. 后续模块接入路线图（按触发条件，不按日期）

| 阶段 | 内容 | 触发条件（不是时间） | 前置 |
|---|---|---|---|
| P0 | 变更级验证 V1（模块 #1） | 已在进行 | 四个 P0 契约 |
| P1 | 证据浏览 CLI（`openproof evidence show <id>`） | 用户第一次问"这条证据是什么" | `evidence/index.json` |
| P2 | Class B 宿主 + 第一个外部适配器（gitleaks 或 semgrep） | 用户明确要求用外部工具，且 §6.1 七步过审 | manifest 校验器 |
| P3 | MCP server（`connector.mcp.openproof`） | 用户在 Agent 里手动调用 ≥3 次/周 | `run` 逃生口 |
| P4 | `HandoffPackage` 双向 | 用户仍在手工复制粘贴（当前痛点） | P3 |
| P5 | 第二个验证类模块（如 license 合规 / 供应链签名） | 出现"验证"之外的第二类需求 | P2 的 Envelope 稳定 |
| P6 | 工作台叠加层 | 任务 ≥20 个/周，且现有报告读不过来 | P1 |
| P7 | `flow.*` 编排 | ≥3 模块共存且用户明确要求"条件分支" | P2/P5 |

**顺序的硬理由**：P2 之前不做宿主，因为**没有第二个模块时，宿主的所有抽象都是猜的**。这是"不过度设计"的具体落地。

---

## 14. 架构风险（14 条）

| # | 风险 | 症状 | 触发条件 | 缓解 |
|---|---|---|---|---|
| R1 | 注册表变成上帝对象 | 每加一个模块都要改 `openproof/` | Class A 与 Class B 混在一个 registry | 两级：核心 frozen tuple + manifest 发现（§3.1） |
| R2 | 每模块一个 schema 顶层键 | 1.1/1.2/1.3… | 未采用 `modules` 容器 | A1 |
| R3 | 同进程加载第三方 | 核心 traceback 里出现第三方栈 | "为了性能"引入 in-process 插件 | J1 红线 |
| R4 | 提前建事件总线 | 出现 broker 依赖、时序调试成本 | "将来要多 Agent" | §7.1 |
| R5 | 裁决通胀（评分/健康分） | UI 出现"安全分 87" | 产品要求"一个数字" | 契约层禁止跨模块数值 |
| R6 | 证据库变成可变数据库 | 证据被 update/delete | 为了"节省空间"去重改写 | append-only + 内容寻址 |
| R7 | 伪造进度 | UI 出现 78% | 产品要求进度条 | 只允许"阶段数/总数"，且标注口径 |
| R8 | 跨模块共享临时目录 | A 模块读到 B 模块的半成品 | 图省事共用一个 tmp | 每模块独立输出子目录 |
| R9 | 版本偏斜 | 模块声称兼容但字段缺失 | manifest 不校验 `requires_core` | 校验 + `doctor` |
| R10 | check 键冲突 | 两个模块都叫 `lint` | 无命名空间 | A2 |
| R11 | Windows 长路径 / 无 fork 语义 | 进程组终止失效、路径 >260 | 只在 Linux 测过 | v2.1 §2.2-7 方案 + Windows CI |
| R12 | 许可证污染 | 核心 wheel 里出现 GPL 代码 | vendored 复用 | §6.2 政策 |
| R13 | 平台变成聊天聚合器 | 首页从"验证"变成"对话" | 产品定位漂移 | Agent 能力单独命名空间、永不 gate |
| R14 | UI 与模块内部耦合 | UI 里出现 `if module_id == ...` | 未用 `ResultRow` 投影 | §9.2 |

---

## 15. 待裁决（D1–D8）

| # | 问题 | 选项 | 本文倾向 |
|---|---|---|---|
| **D1** | schema 1.1 用 `modules` map 还是 `verification` 顶层键 | (a) `modules` map；(b) 保持 `verification` | **(a)**；1.1 未发布，此刻改成本最低 |
| **D2** | check 键命名空间规则（替代 entry-point 判定） | (a) 命名空间字符串；(b) entry point | **(a)** |
| **D3** | C5 库 API 的 `execute` 是否改为必填无默认 | (a) 必填；(b) 默认 True；(c) 默认 False | **(a)**（授权主体不同，见 §11 C5） |
| **D4** | C8 独立门禁是否只对 `gate=="hard"` 生效 | (a) 只 hard；(b) 全局 | **(a)**（否则改变现有 `scan` 行为） |
| **D5** | 是否接受"Class A 不是扩展点" | (a) 接受；(b) 允许第三方进 Class A | **(a)** |
| **D6** | 旧平台文档（3 份）是否统一修订 | (a) 授权后统一改；(b) 保留双语义 | **(a)**，但本轮不动 |
| **D7** | `net` 权限是否承认"无法强制" | (a) 承认真实边界；(b) 宣称已禁止 | **(a)** |
| **D8** | 是否现在就做 MCP server | (a) 等 P3 触发条件；(b) 现在做 | **(a)** |

---

## 附：本文与 v2.1 的关系（一句话）

v2.1 定义**一个模块内部怎么把事做对**；本文定义**模块之间怎么共存而不互相污染**。两者不冲突的地方以 v2.1 为准（验证语义）；冲突的地方以 §10.4、§11 为准（平台语义）。
