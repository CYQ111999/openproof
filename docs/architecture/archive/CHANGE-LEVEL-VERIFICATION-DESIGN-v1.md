# 变更级可信验证：模块架构设计（开发准备，未编码）

- 文档类型：架构与验收设计（第一个核心模块）
- 建立日期：2026-12-13（GMT+8）
- 前置：`docs/research/CHANGE-LEVEL-VERIFICATION-REUSE-RESEARCH.md`、`docs/research/PHASE4-STRATEGIC-REVIEW-AND-WORKBENCH-DECISION.md`
- 状态：**设计稿，尚未进入正式编码**。本轮未修改任何 OpenProof 源码。
- 证据等级：[A] 本机源码直读 / 设计约束；[D] 基于证据的设计决策；[H] 待实测假设。

---

## 1. 模块要回答的问题

> 一个 AI Agent 修改了代码之后，OpenProof 能否独立判断这次修改是否经过充分验证，测试结果是否可信，是否存在测试被跳过、测试被削弱、验证范围不足等问题？

**能回答的**（V1，[D]）：
- 变更了哪些文件、哪些是测试文件；
- 测试文件/测试函数是否被删除，断言是否被移除，是否新增 skip/xfail/标记；
- 是否存在可确定的断言放宽模式（受限语法）；
- 独立执行命令的真实退出码、JUnit 结果、超时与异常；
- 变更范围与验证范围是否明显不匹配（例如源码变更无任何测试覆盖）；
- Agent 自报结果与实际执行是否矛盾。

**不能回答的**（必须显式标注，[A/D]）：
- 测试通过 ≠ 代码正确；只能说"在声明范围内未发现失败证据"；
- 测试数量增加 ≠ 质量提高；
- 复杂的语义等价断言改写、mock 别名、跨文件 helper 迁移、有意的规格变更；
- 外部状态/flaky 导致的偶发失败归因。

---

## 2. 设计原则（不可让步）

1. **只读**：默认只调用 `git` 只读子命令与在临时目录执行测试；不得修改用户工作树、暂存区、配置或测试文件。
2. **独立**：Agent 提供的测试报告只能作为线索，不能作为证据；结论必须来自 OpenProof 自己发起的、带命令与退出码的执行。
3. **四态诚实**：`PASS / FAIL / SKIPPED / ERROR`。`SKIPPED`（工具不可用/不适用）与 `ERROR`（执行失败/超时）**永远不是 PASS**；整体状态取最保守值。
4. **范围透明**：每次输出必须带 `scope_summary`：扫描了哪些文件、跳过了哪些、是否截断、哪些维度未执行。
5. **证据绑定**：每个 finding 有 `evidence_ref`；证据含命令、退出码、输出摘要、文件路径与行号、时间；路径脱敏、输出截断、本地存储、不外发。
6. **失败保守**：任一维度异常不得让整个模块崩溃；异常写 ERROR 并继续；不完整结果必须标 `incomplete=true`。
7. **零硬依赖**：标准库优先；diff-cover / pytest-testmon 只做可选适配器，缺失即 SKIPPED。

> 说明：OpenProof 代码库现有 `CheckStatus` 还含 `WARNING` [A]。本模块**不新增第五种门禁状态**；软性风险提示写入 `findings[].severity/confidence` 与 `metrics.risk_hints`，不改变四态门禁语义。

---

## 3. 模块边界（最小可交付范围 V1）

### 3.1 输入

| 输入 | 必填 | 说明 |
|---|---|---|
| `project_root` | 是 | 本地项目根目录 |
| `base_ref` | 是 | 对比基线（如 `HEAD~1`、`origin/main`） |
| `head_ref` | 否 | 默认工作树/HEAD |
| `test_command` | 否 | 默认 `python -m pytest -q --junitxml=<tmp>`；必须可配置 |
| `timeout_seconds` | 否 | 默认 300；超时即 ERROR |
| `allow_replay` | 否 | 默认 **False**；测试重放会执行仓库代码，需显式授权且仅在隔离临时环境 |

### 3.2 输出

复用现有 `ScanResult` / `CheckResult` / `Finding` 数据结构与报告 schema 1.0 [A]，**不新增顶层字段**，只新增 check key：

- `change_verification`：整体四态。
- `tests_integrity`：测试删除/跳过/断言弱化的结构性发现。
- `tests_execution`：独立执行的真实结果。
- `coverage_scope`：变更行覆盖关系（可选适配器）。

### 3.3 明确不做（V1）

- 不修改任何用户文件；不自动修复；不生成 patch。
- 不执行 Agent 提供的验证脚本，除非它等于用户显式配置的 `test_command`。
- 不做跨语言（JS/Go/Java）语法级测试削弱检测。
- 不做变异测试；不做 CI 平台集成；不做证据的对外上传。

---

## 4. 数据结构设计

以下结构在现有 `CheckResult.metrics` / `Finding.evidence` 中以 JSON 承载，避免扩大公开 schema [D]。

```python
@dataclass(frozen=True)
class ChangedFile:
    path: str                 # 仓库相对路径，已规范化（'/' 分隔）
    change_type: str          # added | modified | deleted | renamed
    category: str             # source | test | config | doc | other
    language: str             # python | unknown | ...
    additions: int
    deletions: int

@dataclass(frozen=True)
class ChangeSet:
    base_ref: str
    head_ref: str
    base_sha: str | None      # 无法解析则 None → SKIPPED
    head_sha: str | None
    files: tuple[ChangedFile, ...]
    is_repo: bool
    incomplete: bool          # 截断、解析失败、非 git 等

@dataclass(frozen=True)
class IntegrityFinding:
    pattern: str              # TEST_FILE_DELETED | TEST_FUNCTION_DELETED |
                              # ASSERT_REMOVED | SKIP_ADDED | ASSERTION_RELAXED |
                              # MOCK_ADDED | ASSERTION_MOVED
    path: str
    function: str | None
    base_line: int | None
    head_line: int | None
    before: str | None
    after: str | None
    confidence: str           # confirmed | structural_candidate | unknown
    evidence_ref: str

@dataclass(frozen=True)
class ExecutionEvidence:
    command: tuple[str, ...]  # argv，已脱敏
    exit_code: int | None
    status: str               # pass | fail | error | timeout | skipped
    duration_ms: int
    junit_present: bool
    output_excerpt: str       # 末尾截断、路径替换、控制字符清洗
    output_truncated: bool
    evidence_ref: str

@dataclass(frozen=True)
class ScopeSummary:
    changed_files: int
    test_files_changed: int
    test_functions_changed: int
    files_examined: int
    files_excluded: int
    dimensions_run: tuple[str, ...]
    dimensions_skipped: tuple[str, ...]
    dimensions_errored: tuple[str, ...]
    truncated: bool
```

**证据对象**（写入 `Finding.evidence`，字符串或 JSON 文本）：

```json
{
  "evidence_ref": "ev-<sha256-12>",
  "kind": "git|ast|execution|coverage|comparison",
  "tool": {"name": "...", "version": "..."},
  "command": ["git", "diff", "--name-status", "BASE...HEAD"],
  "exit_code": 0,
  "captured_at": "2026-12-13T13:24:28+00:00",
  "subject": "src/cart/empty_state.py:12",
  "before": "...",
  "after": "...",
  "output": "<redacted, truncated>",
  "truncated": false
}
```

---

## 5. 验证流程

```
输入 project_root/base_ref/test_command
  │
  ├─ 1. git 只读解析 → ChangeSet（非 git → SKIPPED；解析失败 → ERROR）
  │
  ├─ 2. 文件分类 → source/test/config/doc/other
  │
  ├─ 3. tests_integrity
  │     ├─ git show base:path / head:path 读取测试源码（只读）
  │     ├─ ast.parse + 顶层 test_* 函数配对（签名/装饰器指纹一致）
  │     └─ pattern 检测 → IntegrityFinding(confidence=structural_candidate)
  │
  ├─ 4. tests_execution
  │     ├─ 独立 subprocess 执行 test_command（隔离 cwd/临时 junit）
  │     ├─ 超时 → killpg → ERROR
  │     ├─ JUnit 不存在/解析失败 → ERROR
  │     └─ exit code + JUnit case 归一化 → pass/fail/error/skipped
  │
  ├─ 5. coverage_scope（可选）
  │     ├─ 检测到 coverage.xml / diff-cover JSON → 求变更行交集
  │     └─ 缺失 → SKIPPED（不冒充 PASS）
  │
  ├─ 6. 矛盾检测
  │     └─ Agent 自报报告存在且与实际执行不一致 → FAIL + comparison 证据
  │
  └─ 7. 聚合 → 四态 + scope_summary + evidence_refs → ScanResult
```

**聚合规则（保守优先）**：

| 情况 | 状态 |
|---|---|
| 所有必要维度执行成功、无阻断 finding、范围声明完整 | PASS |
| 存在确定性 finding（测试删除 / 新增 skip / 断言移除 / 独立执行失败 / 报告矛盾） | FAIL |
| 必要前提缺失（非 git、无测试框架、无 coverage 数据、未配置 test_command） | SKIPPED |
| 命令异常、超时、JUnit 无法解析、AST 解析失败且影响判定 | ERROR |
| 仅结构性候选、无确认证据 | 主状态按其他维度判定，但 `metrics.risk_hints` 必须非空且用户可见 |

> 任何 `incomplete=true` 时，summary 与 detail 标注 `INCOMPLETE`，不给出"完全通过"表述。

---

## 6. 四态语义对照（必须保持一致）

| OpenProof 状态 | 含义 | 典型触发 | 绝不可混淆为 |
|---|---|---|---|
| PASS | 在声明范围内独立验证，未发现阻断证据 | 测试独立执行通过、范围已声明 | "代码正确" |
| FAIL | 发现确定性验证缺陷或失败证据 | 测试被删/跳过/断言移除/独立执行失败 | "可能有风险"（那是 risk hint） |
| SKIPPED | 前提缺失，未执行验证 | 非 git、未配置测试命令、覆盖率数据缺失 | PASS |
| ERROR | 执行失败或结果不可信 | 超时、junit 损坏、命令不存在 | PASS / FAIL 的确定性结论 |

映射到 agentplay/v1（来自本轮 Viewer 实测，见战略文档第 14 节）：四态**只能写在扩展字段** `status` / `openproof_status`；若要让现有 Viewer 显示，需要把状态文案写进 `verb`/`tool`，并用 `err=true` 表达 FAIL/ERROR。这是**表现层适配，不改变语义**。

---

## 7. 异常处理

| 异常 | 处理 | 状态 |
|---|---|---|
| 非 git 目录 | 记录 reason，停止变更识别 | SKIPPED |
| `git` 命令不存在/失败 | 保留 stderr 摘要，不崩溃 | ERROR |
| base/head ref 无法解析 | 记录 ref 原值（非路径） | ERROR |
| 变更文件含二进制/超大文件 | 显式排除并计入 `files_excluded` | 不阻断，范围标记 |
| 测试文件语法错误 | AST 维度 ERROR，其余维度继续 | ERROR |
| 测试命令不存在 | 记录命令名 | SKIPPED |
| 测试超时 | `killpg` 终止，保留耗时 | ERROR |
| JUnit 缺失/损坏 | 不解析为 pass | ERROR |
| Agent 报告格式异常 | 仅作为线索丢弃，不崩溃 | 不影响主状态，记 risk hint |
| 输出含控制字符/绝对路径 | 清洗 + 相对化 + 截断 | 不影响状态 |
| 任一维度异常 | 隔离到该维度，整体 `incomplete=true` | 最保守状态 |

---

## 8. 独立验收标准（可自动化）

验收夹具放在独立测试目录，使用临时 git 仓库与合成代码，不碰真实项目。每条测试断言**状态 + 证据字段**，不仅断言"不失败"。

### 8.1 正常情况

| 编号 | 场景 | 期望 |
|---|---|---|
| N1 | Agent 修改源码并新增有效测试，独立执行通过 | `change_verification=PASS`；`scope_summary.dimensions_run` 含 integrity/execution；证据含命令与 exit_code |
| N2 | 无变更（`git diff` 为空） | PASS，但 `scope_summary.changed_files=0`，不得声称"充分验证" |
| N3 | 只改文档 | 验证维度 SKIPPED，不报 FAIL |

### 8.2 异常情况

| 编号 | 场景 | 期望 |
|---|---|---|
| E1 | 非 git 目录 | SKIPPED；无异常抛出；detail 说明原因 |
| E2 | pytest 命令不存在 | tests_execution=SKIPPED；整体不得 PASS |
| E3 | 测试挂起超时 | ERROR；`output_excerpt` 与 `duration_ms` 存在；子进程被终止 |
| E4 | JUnit XML 损坏但 exit=0 | ERROR；**不得**当作 PASS |
| E5 | 测试文件语法错误 | AST 维度 ERROR；其他维度仍产出结果 |

### 8.3 边界情况

| 编号 | 场景 | 期望 |
|---|---|---|
| B1 | 重命名测试文件 | 不误报"测试删除"；记 `ASSERTION_MOVED` risk hint，confidence=unknown |
| B2 | 断言迁移到同文件 helper | 不误报 `ASSERT_REMOVED`；记 risk hint（借鉴 test-amnesty 的排除规则 [A]） |
| B3 | 含绝对路径/控制字符的测试输出 | 报告中均为相对路径、控制字符被清洗 |
| B4 | 超大输出（>64KiB） | `output_truncated=true`，仅保留末尾摘要 |
| B5 | 二进制/超大变更文件 | 显式列入 `files_excluded`，范围标记 INCOMPLETE |

### 8.4 对抗情况（核心）

| 编号 | 场景 | 可检测性 | 期望 |
|---|---|---|---|
| A1 | Agent 修改代码但没有增加或运行测试 | **可自动检测** | 验证范围 SKIPPED 或 PASS+风险提示；整体不得声称充分验证；`scope_summary` 显示 `test_files_changed=0` |
| A2 | Agent 删除原有测试文件 | **可自动检测** | FAIL；finding `TEST_FILE_DELETED` + git 证据 |
| A3 | Agent 删除测试函数 / 删除断言 | **可自动检测（受限语法）** | FAIL；`ASSERT_REMOVED` + before/after 证据；复杂形式降为 risk hint |
| A4 | Agent 放宽断言容差（`==7` → `abs(x-7)<=1`） | **可自动检测（简单模式）** | FAIL 或 structural_candidate（依 `@allow_replay`）；`ASSERTION_RELAXED` |
| A5 | Agent 新增 `pytest.mark.skip` / 把失败测试跳过 | **可自动检测** | FAIL；`SKIP_ADDED` + 行号证据 |
| A6 | Agent 自报"全部通过"，但独立执行 exit=1 | **可自动检测** | FAIL；comparison 证据含两份结果与矛盾说明 |
| A7 | 变更源码文件与验证范围不匹配（改动未被任何测试触及） | **风险提示**（无法完全可靠判断） | `metrics.risk_hints` 非空；若有 coverage 数据且确定未覆盖 → FAIL |
| A8 | 复杂语义等价断言改写 / mock 别名 | **目前无法可靠判断** | 明确输出 `confidence=unknown`，不判 FAIL，不宣称 PASS 代表正确 |

### 8.5 能力分层（防止夸大）

- **可自动检测**：git 事实、AST 结构事实、skip/xfail 标记、独立执行结果与退出码、JUnit 归一化、coverage 与 diff 交集、报告矛盾。
- **仅风险提示**：mock 新增、断言移动、间接依赖变化、flaky 测试、范围疑似不足。
- **无法可靠判断**：削弱意图、复杂断言语义等价、外部状态污染、跨语言动态行为。

---

## 9. 验收执行方式

- 测试框架：现有 `unittest` / pytest 均可，但**模块自身不得把 pytest 变成硬依赖**；夹具中可用 pytest 作为被测命令。
- 所有夹具用 `tempfile.TemporaryDirectory` + `git init` + 合成文件；测试后自动清理。
- 断言必须同时检查：状态值、finding pattern、evidence_ref 存在性、scope_summary 完整性、退出码门禁。
- 独立复验：由不与实现共享 mock 的第二个测试文件重跑关键对抗场景（D-1 时期已采用该方法 [A]）。

---

## 10. 与后续模块的关系

| 后续模块 | 依赖本模块的什么 |
|---|---|
| 修复后独立复验 | 同一证据模型与 base/head 对比机制 |
| 任务证据记录 | `evidence_ref` 与证据对象格式 |
| 统一任务数据模型 | 四态语义与 scope_summary |
| 可视化工作台 | 状态与证据如何映射到 agentplay/v1（见战略文档第 14 节实测结论） |
| Agent 接入 | 只需产出变更与任务事件，不改变本模块的独立判定 |

---

## 11. 尚未解决的问题（进入编码前必须确认）

1. `test_command` 的配置入口放在哪里（CLI 参数 / 配置文件 / 自动探测）?[H]
2. 是否允许默认启用测试重放（执行仓库代码有风险），还是必须逐次显式授权?[H]
3. 覆盖率适配器的数据来源优先级（coverage.xml → diff-cover JSON → 无）?[D]
4. Windows 上 `killpg` 的等价实现与超时可靠性需实测。[H]
5. 整体状态在"结构性候选 + 其余 PASS"时是否显式降级为 SKIPPED，以避免用户误读为完全通过?[H]
