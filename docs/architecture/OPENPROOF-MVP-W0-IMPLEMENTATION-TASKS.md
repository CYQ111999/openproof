# OpenProof W0 实施清单：平台底座（文件级）

- 文档类型：**可执行任务清单**——每一项都指到文件、函数签名、输入输出、测试文件、验收条件
- 版本：v1.0（2026-12-14）· 对应决策 D-01/D-02/D-03/D-09 已定
- 前置：`OPENPROOF-MULTI-MODULE-ARCHITECTURE.md`、`OPENPROOF-INTEGRATION-DECISIONS.md`、`OPENPROOF-FIRST-WAVE-BLOCKER-VERIFICATION.md`
- 证据等级：**[A]** 现有源码事实 · **[B]** 官方文档 · **[D]** 设计决定
- **硬约束：W0 不给内核加任何第三方依赖**（`pyproject.toml` 的 `dependencies = []` 必须保持为 `[]`，用测试锁死）

---

## 0. 先看清现有资产：W0 不是从零开始

`openproof/` 现有 16 个模块、零运行时依赖、Python ≥3.9。**W0 的每一块都应该先问"现有代码能不能直接用"**，而不是新造一套平行系统。

| 现有资产 | 位置 | W0 如何复用 |
|---|---|---|
| 五态枚举 `CheckStatus` | `models.py:22-29` | **直接 import**，不新造状态枚举 |
| `Severity` / `Finding` / `ToolInfo` | `models.py:32-110` | 复用 `Severity`、`ToolInfo`；`Finding` 只用于"规则型发现"，AI 意见走 `rows` |
| `utc_now_iso()` | `models.py:304-306` | 所有时间戳统一走它 |
| 退出码常量与 `GateDecision` | `exit_codes.py:52-131` | 复用 `OK/FINDINGS/USAGE/SCAN_FAILED/INCOMPLETE/REPORT_FAILED` 与 `label()` |
| 原子写文件（stage→fsync→replace→rollback） | `report_io.py:213-259` | **`task.json` / `result.json` / `handoff.md` 全部走 `write_text_files`** |
| 路径脱敏 `sanitize_text` / `_clean` | `privacy.py:72-101` | 证据与 Envelope 落盘前统一过它 |
| 外部工具探测 `find_tool` / `tool_version` / `make_tool_info` | `utils.py:51-81` | `doctor` 直接复用，不重写 |
| 子进程执行 `run_command` | `utils.py:84-148` | 复用其"参数列表、不 shell、捕获输出、超时"的骨架，**但必须扩展进程组终止**（T08） |
| 工具缺失→`SKIPPED` 的既有模式 | `scanner.py` 各 check | 适配器"缺运行时即 SKIPPED"沿用同一套判断 |

**因此 W0 的新增代码量应显著小于"重新实现"**。任何一处出现"再写一个 `run_command`"或"再写一个 `write_text_files`"，都属架构违规。

---

## 1. W0 范围（写死，避免做厚）

### 1.1 做（12 项，T01–T12）

模块清单与校验 · 模块发现与注册 · 模块调用 · 统一 Envelope · Task 与 Result · 执行态与裁决态分离 · run_dir 布局 · events.jsonl · 证据与哈希复算 · 第三方许可登记 · `doctor` · CLI 接线。

### 1.2 明确不做（越做越像半成品框架）

| 不做 | 理由 | 什么时候做 |
|---|---|---|
| 任务队列 / 调度器 / 并发池 | W0 只需"同步跑一个适配器"；W2 的 `serve` 才需要线程池 | W2 |
| 数据库（SQLite 也不行） | 查询只有"列目录 / 按 id 取 / 读事件流" | 反转条件：跨任务聚合或 >10k 任务 |
| 插件安装 / 升级 / 卸载 | `doctor` 只报告缺什么 | V2 |
| 加载第三方 Python 代码（entry-point / import） | 进程边界是安全与许可的双重保障 | 不做 |
| SSE / HTTP 服务 | W0 是 CLI 层 | W2 |
| manifest 的依赖图、健康分、生命周期钩子 | 只有 1–2 个模块时全是空转 | 有 ≥3 个模块且出现真实依赖需求时 |
| 账号 / 权限 / 配额 | 本地单用户 | 不做 |
| 任务编辑 / 重跑策略 | 任务是事实记录 | 不做 |

---

## 2. 文件地图

### 2.1 新增（一个包，10 个模块）

```
openproof/runtime/__init__.py
openproof/runtime/manifest.py      T01  manifest 结构与校验
openproof/runtime/registry.py      T02  发现与注册（只读磁盘，不加载代码）
openproof/runtime/envelope.py      T04  统一结果对象 + 与 ScanResult 的桥
openproof/runtime/evidence.py      T09  证据存储与哈希复算
openproof/runtime/eventlog.py      T08  events.jsonl 追加与读取
openproof/runtime/taskstore.py     T05+06+07  Task 对象、run_dir 布局、状态机
openproof/runtime/adapter.py       T03  三种传输的调用实现
openproof/runtime/verdict.py       T06  裁决态 → 退出码（唯一出口）
openproof/runtime/doctor.py        T11  运行时探测
openproof/runtime/licensing.py     T10  third_party.json 登记与摘要校验
```

### 2.2 修改（2 处，均为追加）

| 文件 | 改动 | 风险 |
|---|---|---|
| `openproof/cli.py` | 新增 4 个子命令：`module`（list/validate）、`run`、`doctor`、`task`（list/show）。**`scan` 一行不改**，`_print_progress` 一行不改 | 低（纯追加；子命令互斥注册） |
| `pyproject.toml` | 若 `[project.scripts]` 未含 `openproof`，补一行；`dependencies` 保持 `[]` | 极低 |

### 2.3 **不修改**（W0 的纪律）

`models.py`、`exit_codes.py`、`report_io.py`、`privacy.py`、`scanner.py`、`report_generator.py`、`utils.py` —— 只 import，不改。**唯一例外是 T03 允许在 `utils.py` 增加一个 `run_command_tree()` 新函数**（追加，不改 `_run`），因为它属于"进程终止"这一底层能力，放别处会造成两份实现。

---

## 3. 数据形状（先定死，再写代码）

### 3.1 `openproof.module.json`（模块声明）

```jsonc
{
  "schema": "openproof.module/1",
  "id": "review.pr_agent",                    // ^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$
  "name": "PR-Agent Code Review",
  "version": "0.1.0",
  "kind": "out_of_process",                   // out_of_process | in_process_core
  "trust": "reviewed",                        // builtin | reviewed | community | untrusted
  "checks_namespace": "ext.review.pr_agent",  // 必须 === "ext." + id
  "runtime": { "kind": "python_venv", "executable": "/path/to/venv/bin/pr-agent",
               "min_version": "3.12" },
  "capabilities": [{
    "name": "review_diff",
    "transport": "subprocess",                // subprocess | mcp_stdio | http
    "command": ["{runtime.executable}", "--diff-file", "{input.patch}",
                "--output", "{out.review_md}", "--json-output", "{out.review_json}",
                "review"],
    "timeout_s": 600,
    "inputs":  ["patch"],
    "outputs": ["review_md", "review_json"],
    "network_hosts": ["api.openai.com"],
    "writes_workspace": false
  }],
  "permissions": { "fs_read": [">subject"], "fs_write": [">run_dir"],
                   "exec": ["{runtime.executable}"], "network": true },
  "license": { "spdx": "MIT",
               "upstream": "https://github.com/The-PR-Agent/pr-agent",
               "pinned": "0.51.0" }
}
```

**占位符白名单（只允许这些，其余一律校验失败）**：
`{runtime.executable}` · `{input.<name>}` · `{out.<name>}` · `{subject}` · `{run_dir}`

### 3.2 `openproof-adapter/1`（适配器输出 Envelope）

```jsonc
{
  "schema": "openproof-adapter/1",
  "module_id": "review.pr_agent",
  "capability": "review_diff",
  "transport": "subprocess",
  "status": "WARNING",                  // 五态，复用 CheckStatus
  "started_at": "...Z", "finished_at": "...Z", "duration_ms": 8123,
  "exit_code": 0, "timed_out": false,
  "rows": [{
    "key": "ext.review.pr_agent.issue",
    "title": "AI 审查意见",
    "status": "WARNING",
    "count": 3,
    "summary": "3 处潜在缺陷（模型意见，非事实判定）",
    "items": [{ "file": "src/a.py", "line": 12, "message": "...",
                "severity": "MEDIUM", "confidence": "high" }]
  }],
  "metrics": { "risk_level": "medium", "token_usage": { "total_tokens": 5120 } },
  "evidence": [{ "type": "ai_review_json", "path": "runs/r1/review.json",
                 "sha256": "…", "redacted": true }],
  "error": null,
  "notes": []
}
```

### 3.3 `task.json`

```jsonc
{
  "schema": "openproof.task/1",
  "task_id": "t-20261214-103012-4f2a",
  "created_at": "...Z",
  "module_id": "review.pr_agent",
  "capability": "review_diff",
  "state": "succeeded",            // queued|running|succeeded|failed|cancelled
  "verdict": "WARNING",            // 五态；state!=succeeded 时必须为 null
  "verdict_code": 0,
  "subject": { "kind": "repo", "locator": ".", "snapshot_id": null },
  "input": { "patch": "input/patch.diff" },   // 相对 run_dir
  "parent_task_id": null,
  "counts": { "rows": 1, "items": 3, "evidence": 2 }
}
```

**两条恒等式（测试要断言）**：
- `state != "succeeded"` ⇒ `verdict is None and verdict_code is None`
- `verdict == "SKIPPED"` ⇒ `verdict_code in (0, 4)`，**永远不为 1**

### 3.4 `events.jsonl`（一行一事件，`seq` 单调）

```jsonc
{"seq":1,"ts":"...Z","type":"TASK_CREATED","task_id":"t-…","module_id":"review.pr_agent","capability":"review_diff","level":"info","data":{}}
```

**W0 必须支持的 12 种类型**（枚举写死在 `eventlog.py`，未知类型校验失败）：

```
TASK_CREATED · TASK_STARTED · ADAPTER_STARTED · ADAPTER_LOG · ADAPTER_FINISHED
EVIDENCE_CREATED · VERDICT_DECIDED · ARTIFACT_CREATED
TASK_SUCCEEDED · TASK_FAILED · TASK_CANCELLED · TASK_NOTE
```

### 3.5 run_dir 布局

```
~/.openproof/workspaces/<ws_hash>/          # ws_hash = sha256(realpath)[:12]
  tasks/<task_id>/
    task.json                               # T05（原子写）
    events.jsonl                            # T08（追加写，seq 单调）
    input/patch.diff                        # 输入快照
    runs/<run_id>/
      result.json                           # Envelope（T04）
      adapter.log                           # 子进程 stderr/stdout 摘要
      review.md / review.json / …           # 模块产物
    handoff.md                              # W2 生成，W0 只留空位
    evidence/index.json                     # evidence_id → {path, sha256, bytes}
```

> **为什么不落在项目内**：不在用户仓库留垃圾（这是产品承诺），且同一项目多次运行可对比。代价是用户可能找不到 → UI 给"在文件管理器中打开"。

---

## 4. 任务详表（T01–T12）

每项格式：**新建/修改 → 接口签名 → 输入/输出 → 与现有源码关系 → 测试 → 验收 → 复杂度[D]**

---

### T01 模块 Manifest 与校验

- **新建**：`openproof/runtime/manifest.py`
- **接口**：

```python
class ManifestError(Exception): ...
@dataclass(frozen=True)
class Capability:
    name: str; transport: str; command: tuple[str, ...]; timeout_s: int
    inputs: tuple[str, ...]; outputs: tuple[str, ...]
    network_hosts: tuple[str, ...]; writes_workspace: bool

@dataclass(frozen=True)
class ModuleManifest:
    schema: str; id: str; name: str; version: str; kind: str; trust: str
    checks_namespace: str; runtime: dict; capabilities: tuple[Capability, ...]
    permissions: dict; license: dict
    source_path: Path          # 从哪个文件读来的（审计需要）

def load_manifest(path: Path) -> ModuleManifest        # 解析失败 → ManifestError
def validate_manifest(m: ModuleManifest) -> list[str]  # 返回问题列表，空=合法
```

- **校验规则（每条都要有测试，顺序固定）**：
  1. `schema == "openproof.module/1"`
  2. `id` 匹配 `^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$`，且 `len(id) <= 64`
  3. `checks_namespace == "ext." + id`
  4. `kind in {"out_of_process","in_process_core"}`；`trust` 在四级枚举内
  5. `capability` 名字唯一，匹配 `^[a-z][a-z0-9_]*$`
  6. `transport in {"subprocess","mcp_stdio","http"}`
  7. `timeout_s` 为 `int` 且 `0 < timeout_s <= 3600`
  8. `command` 必须是 `list[str]`；**含 `"<_"`、`";"`、`"|"`、`">"` 的字符串不报错但记 note**（我们不 shell，所以这些字符无杀伤，但要提示）
  9. `command` 中每个 `{...}` 占位符必须在白名单内；`{input.X}` 的 X 必须在 `inputs` 内；`{out.Y}` 的 Y 必须在 `outputs` 内
  10. `permissions.fs_write` 只能取 `[">run_dir"]` 的子集（V1 不允许模块写工作区）
  11. `kind == "out_of_process"` 且 `capabilities` 为空 → 非法
  12. `license.spdx` 必填（`NOASSERTION` 也算合法值，但会进 `doctor` 警告）
- **与现有源码关系**：零依赖；`ToolInfo` 不复用（manifest 不是工具信息）
- **测试**：`tests/test_runtime_manifest.py`（≥ 14 个用例：1 个合法 + 每条规则 1 个非法 + 缺失键 + 非 JSON + 未知键透传）
- **验收**：`openproof module validate <dir>` 对合法夹具 exit 0，对每个非法夹具 exit 2 且 stderr 打印**具体规则编号**（如 `E-05 duplicate capability name`）
- **复杂度**：1.0 人日

---

### T02 模块发现与注册

- **新建**：`openproof/runtime/registry.py`
- **接口**：

```python
@dataclass(frozen=True)
class ModuleEntry:
    manifest: ModuleManifest
    healthy: bool
    problems: tuple[str, ...]

MODULE_DIRS = ("~/.openproof/modules",)          # 可被 OPENPROOF_MODULES_DIR 覆盖

def discover(extra_dirs: Sequence[Path] = ()) -> list[ModuleEntry]
def get(module_id: str) -> ModuleEntry            # 未找到 → KeyError
def enabled_ids() -> tuple[str, ...]              # 读 ~/.openproof/config.json
```

- **行为**：扫 `*/openproof.module.json`；**只解析 JSON，绝不 import / exec 模块目录里的任何代码**（这条写进 docstring 并有测试）
- **冲突**：同一 `id` 出现在两个目录 → 两者都标 `healthy=False`，`problems=("DUPLICATE_ID", ...)`，不随机取胜者
- **与现有源码关系**：`find_tool()` 用于 `runtime.executable` 是否存在的初步探测（T11 详细做）
- **测试**：`tests/test_runtime_registry.py`（空目录 / 一个合法 / 两个重复 id / 目录名与 id 不一致（警告） / 坏 JSON 不影响其他模块）
- **验收**：`openproof module list` 输出表格（id / version / kind / trust / healthy），`--json` 输出可被 `json.loads`
- **复杂度**：0.5 人日

---

### T03 模块调用（三种传输）

- **新建**：`openproof/runtime/adapter.py`；**修改**：`openproof/utils.py` 追加 `run_command_tree()`
- **接口**：

```python
@dataclass(frozen=True)
class Invocation:
    argv: tuple[str, ...]
    cwd: Path
    env: dict[str, str]
    timeout_s: int

@dataclass(frozen=True)
class InvocationResult:
    exit_code: int
    timed_out: bool
    killed_tree: bool
    stdout: str
    stderr: str
    duration_ms: int

def build_invocation(cap: Capability, manifest: ModuleManifest, *,
                    inputs: dict[str, Path], outputs: dict[str, Path],
                    run_dir: Path) -> Invocation
def invoke_subprocess(inv: Invocation) -> InvocationResult
def invoke_mcp_stdio(...) -> InvocationResult      # 复用上轮实测的 60 行 stdio 客户端
def invoke_http(...) -> InvocationResult           # 标准库 urllib，POST JSON
def invoke(cap, manifest, **kw) -> InvocationResult  # 按 transport 分派
```

- **`utils.run_command_tree()`（追加，不改 `_run`）**：

```python
def run_command_tree(args, cwd, timeout=120, env=None, *, kill_grace_s=3.0):
    """与 run_command 同签名语义，但超时时终止整棵进程树。
    POSIX: start_new_session=True → SIGTERM → 3s → SIGKILL
    Windows: CREATE_NEW_PROCESS_GROUP → taskkill /T /F /PID
    返回 (returncode, output, timed_out, killed_tree)
    """
```

- **环境变量策略（安全默认）**：不继承 `os.environ`，只保留白名单 `PATH, SYSTEMROOT, TEMP, TMP, TMPDIR, HOME, USERPROFILE, LANG, LC_ALL, PYTHONIOENCODING, NO_COLOR` + manifest 显式声明的键（如 `OPENAI__KEY`）。**这是与 `utils._run`（整体继承）的刻意差异**，必须在 docstring 里写明理由。
- **与现有源码关系**：argv 构造、`encoding="utf-8", errors="replace"`、`MAX_OUTPUT_CHARS` 截断全部沿用 `utils` 的做法
- **测试**：`tests/test_runtime_adapter.py`
  - 回显夹具（`python -c "print(...)"`）→ 退出码/输出正确
  - **超时 ← 每 0.1s 写文件的子进程 + 孙进程** → 断言 `timed_out=True`、`killed_tree=True`、**孙进程 pid 在 3s 后不存在**（这正是 V-5，W0 必须关掉）
  - 环境变量：夹具打印 `os.environ`，断言不含 `AWS_SECRET_ACCESS_KEY` 之类的宿主变量
  - 占位符替换：`{input.patch}` 落到正确路径
- **验收**：一个手写 `fake-echo` 模块（`command: ["{runtime.executable}", "-c", "print('ok')"]`）能跑通并把 stdout 落进 `runs/<id>/adapter.log`
- **复杂度**：2.0 人日（含进程树）

---

### T04 统一 Envelope

- **新建**：`openproof/runtime/envelope.py`
- **接口**：

```python
@dataclass(frozen=True)
class ResultItem:
    file: str | None; line: int | None; message: str
    severity: str; confidence: str = "high"; extra: dict = field(default_factory=dict)

@dataclass(frozen=True)
class ResultRow:
    key: str; title: str; status: CheckStatus      # 复用 models.CheckStatus
    count: int; summary: str; items: tuple[ResultItem, ...]
    # 注意：没有 gate / required / aggregate 字段（见架构审查 F2）

@dataclass(frozen=True)
class Envelope:
    schema: str; module_id: str; capability: str; transport: str
    status: CheckStatus
    started_at: str; finished_at: str; duration_ms: int
    exit_code: int; timed_out: bool
    rows: tuple[ResultRow, ...]
    metrics: dict; evidence: tuple[dict, ...]
    error: str | None; notes: tuple[str, ...]

def parse(raw: str, manifest: ModuleManifest) -> Envelope   # 严格校验，失败 → EnvelopeError
def from_scan_result(r: ScanResult) -> Envelope             # 桥：verify 模块把自己包成 Envelope
def to_dict(e: Envelope) -> dict
```

- **校验规则**：
  1. `schema == "openproof-adapter/1"`
  2. `module_id` / `capability` 必须与调用时一致（**防止模块冒名**）
  3. 每个 `rows[].key` 必须以 `manifest.checks_namespace` 开头；否则整包 `ERROR`（fail-closed，不是丢行）
  4. `status` 五态之一；`items[].severity` 在 `Severity` 枚举内
  5. `status == SKIPPED/ERROR` 且 `error is None` 且 `rows` 非空 → 记 note（不拒绝，但 `doctor` 会报"语义可疑"）
- **`from_scan_result` 是 W1 的关键**：`verify` 不需要"另一种结果格式"，它把 `ScanResult.checks` 一一映射成 `ResultRow`（`key` 加 `ext.verify.` 前缀），**现有 `scan` 的输出形状保持不变**
- **测试**：`tests/test_runtime_envelope.py`（合法包 / 冒名 module_id / 越界 key / 未知 status / 从 ScanResult 桥接往返）
- **验收**：`openproof run` 落盘的 `result.json` 能被 `parse()` 原样读回（round-trip 相等）
- **复杂度**：1.0 人日

---

### T05 Task 对象与 run_dir 布局

- **新建**：`openproof/runtime/taskstore.py`
- **接口**：

```python
@dataclass(frozen=True)
class Task:
    schema: str; task_id: str; created_at: str
    module_id: str; capability: str
    state: str; verdict: str | None; verdict_code: int | None
    subject: dict; input: dict; parent_task_id: str | None; counts: dict

def workspace_dir(subject_locator: str) -> Path        # sha256(realpath)[:12]
def new_task_id() -> str                               # t-YYYYMMDD-HHMMSS-<4hex>
def create_task(*, module_id, capability, subject, inputs) -> Task
def run_dir(task: Task, run_id: str) -> Path
def save_task(task: Task) -> Path                      # 走 report_io.write_text_files
def load_task(task_id: str, ws: Path) -> Task
def list_tasks(ws: Path, limit: int = 100) -> list[Task]
```

- **与现有源码关系**：`save_task` **必须**用 `report_io.write_text_files([(path, payload)])` 而不是 `Path.write_text`（原子性、失败可见）
- **测试**：`tests/test_runtime_taskstore.py`（id 格式与唯一性 / 原子写：写入过程中制造 `OSError` 不产生半截文件 / 列表按时间倒序 / 读不存在 → 明确异常）
- **验收**：`openproof task list` 能在空目录下输出 `No tasks`，不崩
- **复杂度**：0.5 人日

---

### T06 执行态与裁决态分离

- **新建**：`openproof/runtime/verdict.py`；`Task.state` 的状态机也在此处定义
- **接口**：

```python
EXEC_STATES  = ("queued","running","succeeded","failed","cancelled")
VERDICTS     = ("PASS","WARNING","FAIL","SKIPPED","ERROR")

def can_transition(old: str, new: str) -> bool
def verdict_to_exit(verdict: str, *, timed_out: bool = False,
                    failed: bool = False, fail_on_incomplete: bool = False) -> int
```

**`verdict_to_exit` 真值表（唯一出口，纯函数，必须有表驱动测试）**：

| verdict | 条件 | exit |
|---|---|---|
| `PASS` | — | 0 |
| `WARNING` | — | 0 |
| `FAIL` | — | 1 |
| `SKIPPED` | 默认 | 0 |
| `SKIPPED` | `fail_on_incomplete=True` | 4 |
| `ERROR` | — | 4 |
| 任意 | `timed_out=True` | 4 |
| 任意 | `failed=True`（内部异常） | 3 |

- **硬规则**：
  - `state != "succeeded"` ⇒ `verdict` 必须为 `None`（写入前断言）
  - 状态机只允许：`queued→running`、`running→succeeded|failed|cancelled`。**不允许 `queued→succeeded`**（否则等于没跑就出结论）
- **与现有源码关系**：**不替换** `exit_codes.evaluate`（`scan` 继续用它）。两者分工写进模块 docstring：`evaluate` 处理"多维度 + findings + 阈值"；`verdict_to_exit` 处理"单模块单结论"。**这是两个不同问题，不是两套哲学**。
- **测试**：`tests/test_runtime_verdict.py`（8 行真值表逐行 + 非法状态跃迁 + `verdict_to_exit("PASS")==0` 且 `verdict_to_exit("SKIPPED", fail_on_incomplete=True)==4`）
- **验收**：`openproof run` 的退出码只来自这个函数（grep 断言 `cli.py` 中没有第二个 `return 4`）
- **复杂度**：0.5 人日

---

### T07 运行器（把 T01–T06 串起来）

- **新建**：`openproof/runtime/runner.py`
- **接口**：

```python
@dataclass(frozen=True)
class RunOutcome:
    task: Task; envelope: Envelope | None; exit_code: int; run_id: str

def run_capability(*, module_id: str, capability: str, subject: Path,
                   inputs: dict[str, Path], timeout_s: int | None = None,
                   fail_on_incomplete: bool = False,
                   on_event: Callable[[dict], None] | None = None) -> RunOutcome
```

- **流程（顺序固定，每步发一个事件）**：
  1. `TASK_CREATED` → 建 task（`state=queued`）
  2. `ADAPTER_STARTED` → `state=running`，落盘
  3. 调 `adapter.invoke()` → 写 `adapter.log`
  4. 解析 Envelope（失败 → 合成 `status=ERROR` 的 Envelope，`error="adapter output unparseable"`）
  5. 证据入库（T09）→ `EVIDENCE_CREATED` × N
  6. `ADAPTER_FINISHED` + `VERDICT_DECIDED` → 写 `result.json`（原子）→ `state=succeeded`
  7. `TASK_SUCCEEDED` / `TASK_FAILED`
- **异常路径（必须逐条测）**：模块不存在 / manifest 不合法 / 运行时缺失 / 超时 / 输出不是 JSON / 输出 JSON 但 key 越界 / 证据哈希不符 / 磁盘写失败（→ exit 5，沿用 `REPORT_FAILED` 语义）
- **与现有源码关系**：产物落盘统一 `report_io.write_text_files`
- **测试**：`tests/test_runtime_runner.py`（正常路径 + 上列 7 条异常路径，断言 `task.state`、`envelope.status`、`exit_code` 三者一致）
- **验收**：一次 `openproof run` 之后，`task.json` / `events.jsonl` / `result.json` / `evidence/index.json` 全部存在且自洽（用一个小校验函数交叉核对 `counts`）
- **复杂度**：1.5 人日

---

### T08 events.jsonl

- **新建**：`openproof/runtime/eventlog.py`
- **接口**：

```python
EVENT_TYPES = frozenset({...12 种...})

def append(path: Path, type_: str, *, task_id: str, data: dict = None,
           module_id: str = None, capability: str = None,
           level: str = "info") -> dict        # 返回写入的完整事件（含 seq）
def read(path: Path, after: int = 0) -> Iterator[dict]
def next_seq(path: Path) -> int                # 读最后一行，失败则从头数
```

- **三条硬约束**：
  1. 追加写（`open(path,"a")`），**永不重写整个文件**——W2 的 SSE 靠它续传
  2. `seq` 单调递增；并发写用文件锁（`msvcrt.locking` / `fcntl.flock`），拿不到锁 → 重试 3 次 → 抛错
  3. 单行必须能 `json.loads`；**写入前先序列化成功再落盘**（避免半行 JSON 污染日志）
- **与现有源码关系**：时间戳用 `models.utc_now_iso()`
- **测试**：`tests/test_runtime_eventlog.py`（seq 从 1 连续 / 追加不改旧行 / 未知 type 拒绝 / 读取 `after=3` 只返回 4 起 / 并发 20 线程写 200 条，seq 无重复无空洞）
- **验收**：`openproof task show <id>` 能按时间顺序打印事件表
- **复杂度**：1.0 人日

---

### T09 证据与 SHA-256 复算

- **新建**：`openproof/runtime/evidence.py`
- **接口**：

```python
@dataclass(frozen=True)
class Evidence:
    evidence_id: str      # "ev1-" + sha256(canonical_bytes)[:16]
    type: str             # ai_review_json | test_junit | coverage_xml | patch | log
    path: str             # 相对 run_dir
    sha256: str           # 对落盘内容（已脱敏）计算
    size_bytes: int
    redacted: bool
    created_at: str

def put(store_dir: Path, *, type_: str, data: bytes, redacted: bool) -> Evidence
def get(store_dir: Path, evidence_id: str) -> Evidence
def recompute(store_dir: Path, evidence_id: str) -> bool     # 复算并比对
def index_path(store_dir: Path) -> Path
```

- **两条硬约束**：
  1. **先脱敏，再哈希**：`put()` 的 `data` 必须是已过 `privacy.sanitize_text` 的字节；`raw_sha256` 不落盘（V1 不做双哈希，理由：没有第二个消费者，先不加字段）
  2. **证据不可原地修改**：写入用 `O_EXCL`；若目标已存在且哈希不同 → `EvidenceConflict`（不是覆盖）
- **与现有源码关系**：脱敏直接调 `privacy.sanitize_text(text, root)`；落盘用 `report_io.write_text_files`
- **测试**：`tests/test_runtime_evidence.py`（id 稳定性：同内容两次 put 得同 id / 内容变则 id 变 / 篡改文件后 `recompute` 返回 False / 已存在但冲突 → 抛错 / 脱敏后路径不出现绝对路径）
- **验收**：`openproof task show <id> --verify-evidence` 对未篡改证据输出 `OK`，手动改一个字节后输出 `MISMATCH` 且 exit 4
- **复杂度**：1.0 人日

---

### T10 第三方许可登记

- **新建**：`openproof/runtime/licensing.py`，数据文件 `openproof/data/third_party.json`
- **接口**：

```python
@dataclass(frozen=True)
class ThirdPartyEntry:
    id: str; name: str; upstream: str; pinned: str
    license_spdx: str; copyright: str
    license_file: str; license_sha256: str
    integration: str      # subprocess | mcp | http | vendored

def load_registry(path: Path) -> tuple[ThirdPartyEntry, ...]
def verify(registry, *, license_dir: Path) -> list[str]   # 问题列表
def render_markdown(registry) -> str                      # 用于 NOTICE / 设置的"开源许可"页
```

- **`verify()` 检查**：`license_file` 存在、其 `sha256` 与登记值一致、`license_spdx` 非空、`integration` 在枚举内
- **`third_party.json` 初始内容（5 条，全部已本轮核实）**：

| id | spdx | pinned | integration |
|---|---|---|---|
| `pr-agent` | MIT | 0.51.0 | subprocess |
| `markitdown` | MIT | 0.1.10 | subprocess |
| `docling` | MIT（代码） | 2.158.0 | subprocess/http |
| `playwright-mcp` | Apache-2.0 | 0.0.87 | mcp |
| `diff-cover` | Apache-2.0 | 12.0.0 | subprocess |

- **与现有源码关系**：`report_generator.render_markdown` 的模式可借鉴（表格渲染），但**不复用其 `ScanResult` 耦合**
- **测试**：`tests/test_runtime_licensing.py`（缺文件 / 哈希不符 → 报错 / 渲染出的表格含每个上游 URL）
- **验收**：`openproof doctor` 输出一段"第三方许可"摘要；哈希不符时 `doctor` exit 4（不是 0）
- **复杂度**：0.5 人日

---

### T11 `doctor` 运行时探测

- **新建**：`openproof/runtime/doctor.py`
- **接口**：

```python
@dataclass(frozen=True)
class Probe:
    name: str; ok: bool; detail: str; hint: str = ""   # hint 是给用户的命令，但不执行

def probe_python() -> Probe            # sys.version_info
def probe_node() -> Probe              # shutil.which("node") + --version
def probe_module(entry: ModuleEntry) -> Probe       # runtime.executable 存在且能 --version
def probe_llm_key() -> Probe           # 只检查环境变量是否非空，绝不发请求
def probe_disk(root: Path) -> Probe    # run_dir 可写（写一个临时文件再删）
def run_doctor() -> list[Probe]
```

- **硬规则**：`doctor` **只报告，不安装、不修改任何东西**；每条 `Probe.hint` 是可复制给用户的命令（如 `pip install "pr-agent==0.51.0"`），但**绝不执行**
- **与现有源码关系**：`find_tool()` / `tool_version()` 直接复用
- **测试**：`tests/test_runtime_doctor.py`（用 monkeypatch 让 `which` 返回 None → `ok=False` 且 `hint` 非空；`probe_llm_key` 在无 key 时不抛异常）
- **验收**：在干净机器上 `openproof doctor` 能明确说出"缺 node / 缺 pr-agent / 缺 LLM key / 目录不可写"四类问题中的每一类
- **复杂度**：1.0 人日

---

### T12 CLI 接线

- **修改**：`openproof/cli.py`（纯追加）
- **新增子命令**：

```bash
openproof module list [--json]
openproof module validate <dir>
openproof run --module <id> --capability <name> [--subject .] [--input k=v]... \
              [--fail-on-incomplete] [--json]
openproof task list [--limit N] [--json]
openproof task show <task_id> [--verify-evidence] [--json]
openproof doctor [--json]
```

- **硬约束**：
  - `scan` 子命令与其输出**一行不改**（回归测试 `test_scan_scope*.py` 必须仍全绿）
  - 退出码全部来自 `verdict_to_exit` 或 `exit_codes` 常量，不出现字面量 `4`/`5`
  - `--json` 输出必须 `json.loads` 可解析，且人类提示走 stderr（沿用 `cli.py` 现状）
- **测试**：`tests/test_runtime_cli.py`（每个子命令的 exit code + `--json` 可解析 + `module validate` 对坏夹具 exit 2）
- **验收**：`openproof run` 用假模块跑通一条完整链路，终端打印"任务 id / 状态 / 结论 / 证据数 / run_dir"
- **复杂度**：1.0 人日

---

## 5. 测试策略：红 → 绿顺序

底座的价值在于"失败必须可见"，所以 W0 **先写失败测试再写实现**，顺序固定：

| 阶段 | 先写这条测试 | 它保护什么 |
|---|---|---|
| 1 | 非法 manifest → exit 2 | 模块声明是第一道门 |
| 2 | 证据哈希不符 → ERROR + exit 4 | 证据不能说谎 |
| 3 | 超时后孙进程必须已死 | 残留进程会污染下一次快照 |
| 4 | `state=running` 时 `verdict` 必须为 None | 执行态/裁决态分离 |
| 5 | `SKIPPED` 永不 exit 1 | "没验证"不得冒充当失败或当通过 |
| 6 | 未知 `rows[].key` → 整包 ERROR | fail-closed |
| 7 | `dependencies == []` | 零依赖可机检 |
| 8 | 工作区未写入（跑完对比 `git status` 前后一致） | "不污染用户仓库"的承诺 |

**第 8 条要单列**：W0 的假模块故意写文件到 cwd，断言 runner **没有**把模块 cwd 设成用户仓库（而是 `run_dir`），且 `writes_workspace=false` 的模块若真的改了工作区，runner 记 `notes` 并让 `doctor` 报警。

---

## 6. W0 出口标准（缺一条不进 W1）

1. `openproof module validate` 对 3 个坏夹具全部非 0 退出，错误信息含规则编号
2. 手写 `fake-echo` 与 `fake-json` 两个模块能跑通，`result.json` 可 round-trip
3. 篡改任一证据字节 → `task show --verify-evidence` exit 4
4. 超时夹具的孙进程在 3 秒后确认不存在（`psutil` 不可用，用 `tasklist` / `ps` 断言）
5. `pyproject.toml` 的 `dependencies` 仍为 `[]`，且有测试断言
6. `pytest` **全绿**，其中 W0 新增测试 ≥ 55 个用例
7. 一次完整运行的产物满足：`task.json` 的 `counts` 与 `result.json` / `evidence/index.json` 交叉一致

---

## 7. 人日汇总与顺序

| 任务 | 复杂度[D] | 依赖 |
|---|---|---|
| T01 manifest | 1.0 | — |
| T02 registry | 0.5 | T01 |
| T03 adapter（含进程树） | 2.0 | T01 |
| T04 envelope | 1.0 | T01 |
| T05 taskstore | 0.5 | — |
| T06 verdict | 0.5 | T04 |
| T07 runner | 1.5 | T02/T03/T04/T05/T06/T08/T09 |
| T08 eventlog | 1.0 | T05 |
| T09 evidence | 1.0 | T05 |
| T10 licensing | 0.5 | T01 |
| T11 doctor | 1.0 | T02/T10 |
| T12 CLI | 1.0 | 全部 |
| **合计** | **11.5** | |

> 与上一轮"5–8 人日"的差异要说明：上一轮没把**进程树终止**（T03 的 1 人日）与**并发安全的 eventlog**（T08 的 0.5 人日）算进去，而这两项都是"不做就会在 W1 立刻绊倒"的。11.5 人日是**含测试**的估计，仍是 [D]，不是实测。

**建议顺序**：T01 → T05 → T08 → T09 → T04 → T06 → T02 → T03 → T07 → T10 → T11 → T12。
理由：先做"不会返工的数据与落盘"，再做"会返工的调用与探测"。T03 放后面是因为它是唯一需要动 `utils.py` 的，放在数据形状稳定之后。
