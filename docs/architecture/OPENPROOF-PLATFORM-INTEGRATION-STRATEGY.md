# OpenProof 平台集成策略：如何把开源能力装进平台而不被污染

- 文档类型：集成架构与契约（**设计，未编码**）
- 版本：v1.0（2026-12-14）
- 上游依据：`OPENPROOF-MULTI-MODULE-ARCHITECTURE.md`（平台契约）、`OPENPROOF-OPEN-SOURCE-ECOSYSTEM-MAP.md`（选型）
- 证据等级：**[A]** 事实/实测 · **[B]** 官方文档 · **[D]** 设计推断

---

## 0. 一句话策略

> **能力外置、契约内置、进程隔离、许可可审。**

平台只负责四件事：**调度、契约、权限、证据**；专业能力一律以"外部适配器"接入，用 JSON 说话。

---

## 1. 两类模块，只有一个扩展点

| | Class A：内核能力 | Class B：外部适配器 |
|---|---|---|
| 位置 | `openproof/modules/<id>/`，随 wheel 发布 | 独立目录/独立运行时/独立服务 |
| 语言 | Python（≥3.9，标准库优先） | 任意（Node/Go/Rust/Java/Shell…） |
| 进程 | 同进程 | **独立进程**（子进程 / MCP / HTTP） |
| 安装 | `pip install openproof` 即有 | 用户显式安装或系统已有 |
| 扩展点 | ❌ 不是扩展点（内部实现） | ✅ **平台唯一公开扩展点** |
| 例子 | `scan`、`verify` 内核、任务状态机、证据存储 | PR-Agent、Docling、Playwright、DuckDB、Temporal |

**为什么不加载第三方 Python 代码**：同进程加载 = 第三方 bug 变核心故障、第三方依赖污染内核、第三方许可证传染风险。进程边界是唯一同时解决这三件事的手段。 [D]

---

## 2. 适配器契约 `openproof-adapter/1`

### 2.1 调用形态（最小可行）

```
openproof run <module_id> --task task.json --out run_dir/
    ├── 环境：净化的 env（白名单，见 §5.3）
    ├── stdin ：无（或 task.json 路径作为 argv）
    ├── stdout：**只允许**一行 JSON（Envelope）；其余输出必须走 stderr
    ├── stderr：自由日志（落 run_dir/adapter.log）
    └── 退出码：0 成功 / 2 用法错误 / 3 执行失败 / 4 不可确认（缺依赖、被中断）
```

`run_dir/` 结构（平台创建，适配器只写自己那部分）：

```
run_dir/
  task.json            # 平台写入（只读）
  result.json          # 适配器写入（Envelope，见 2.2）
  artifacts/           # 适配器写入的产物（文件、截图、报告）
  evidence/            # 适配器写入的证据片段（可选；也可由 result 内联）
  adapter.log          # stderr 重定向
  events.jsonl         # 适配器可选追加事件（逐行 Event）
```

**为什么 result 走文件而不是 stdout**：大结果（几十 MB 的 JSON）走管道会死锁；stdout 只留一行摘要，便于诊断。 [D]

### 2.2 Envelope（唯一跨进程数据形状）

```json
{
  "adapter_protocol": "openproof-adapter/1",
  "module_id": "review.pr_agent",
  "module_version": "0.1.0",
  "status": "PASS|WARNING|FAIL|SKIPPED|ERROR",
  "summary": "一句话结论（给人看）",
  "metrics": { "任意键值，数值/字符串": "..." },
  "rows": [
    { "key": "review.findings", "status": "FAIL", "detail": "...", "count": 3 }
  ],
  "evidence": [
    { "type": "tool_output|file|screenshot|diff|log",
      "subject": "相对路径或标识",
      "content_sha256": "…",
      "path": "artifacts/xxx.json",
      "note": "可选" }
  ],
  "artifacts": [ { "path": "artifacts/report.md", "kind": "report", "bytes": 1234 } ],
  "error": null
}
```

约束（可机检）：

1. `status` 必须属于五态枚举，**不得**自定义；
2. 每个 `rows[].key` 必须在该模块 manifest 的 `outputs` 中声明；
3. `evidence[].path` 必须在 `run_dir/artifacts` 或 `run_dir/evidence` 之内（防路径穿越）；
4. `content_sha256` 必须与文件实际内容一致（平台复算，不一致 → `ERROR`）；
5. 缺失依赖/无法执行 → `SKIPPED` 或 `ERROR`，**绝不允许** `PASS`。

### 2.3 与平台契约的映射

| Envelope 字段 | 平台对象 | 说明 |
|---|---|---|
| `status` / `rows` | `Result` + `ResultRow` | 平台只渲染，不重新解释 |
| `evidence[]` | `Evidence`（6 字段） | `subject_ref` 绑 `Subject.snapshot_id` |
| `artifacts[]` | `Artifact`（字段组） | 落盘路径 + 哈希 |
| `events.jsonl` | `Event` | 见 §6 |
| `module_id`/`version` | `Result.produced_by` | 溯源 |

> **不新增平台对象**。适配器的一切私有结构（如 PR-Agent 的评论结构）只能出现在 `artifacts/` 里，不得进入 `Result`。

---

## 3. 模块清单（manifest）

`openproof.module.json`：

```json
{
  "manifest_version": "1",
  "id": "review.pr_agent",
  "name": "PR Agent Review",
  "version": "0.1.0",
  "kind": "out_of_process",
  "vendor": { "name": "Qodo community", "license": "MIT", "repo": "https://github.com/The-PR-Agent/pr-agent" },
  "runtime": { "type": "python", "requires": ">=3.10", "install": "pip", "package": "pr-agent==0.50.*" },
  "entry": { "command": ["pr-agent", "--pr_url", "{input.pr_url}", "review"], "cwd": "repo" },
  "capabilities": ["review.pr"],
  "inputs": { "pr_url": { "type": "string", "required": true }, "repo": { "type": "path", "required": true } },
  "outputs": ["review.findings", "review.summary"],
  "permissions": { "repo_read": true, "repo_write": false, "exec": ["pr-agent"], "network": ["api.openai.com"] },
  "trust": "untrusted",
  "limits": { "timeout_seconds": 300, "max_output_bytes": 10485760 },
  "env": { "allow": ["HOME", "PATH", "LANG"], "require": ["OPENAI_API_KEY"] },
  "evidence": { "declare": ["tool_output", "diff"] },
  "health": { "check": ["pr-agent", "--version"], "expect_exit": 0 }
}
```

校验规则（`openproof module validate`）：

- `id` 必须匹配 `^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$`，且**不得**与内核键重名；
- `kind` 只能是 `in_process`（仅内核自带）| `out_of_process`；
- `permissions.repo_write=true` 的模块，UI 必须显著提示，且默认禁用；
- `network` 非空 → 必须列出域名白名单（V1 只做声明与提示，不做强制隔离）；
- `trust` ∈ `builtin | verified | community | untrusted`；
- 未声明的 `outputs` 出现 → 该 row 丢弃并记 `ERROR`（fail-closed）。

---

## 4. 生命周期

```
discovered → validated → enabled → running → (completed | failed | timed_out) → disabled
                 │                        └→ interrupted（可恢复标记）
                 └→ rejected（manifest 非法）
```

| 阶段 | 触发 | 产物 |
|---|---|---|
| discovered | 扫描 `~/.openproof/modules/*/openproof.module.json` + 内置 | 列表 |
| validated | `module validate`：schema、id 冲突、权限、运行时可达 | 校验报告 |
| enabled | 用户显式启用（默认只启用 `builtin`） | 配置项 |
| running | `run` 创建 run_dir + task.json | `run_id` |
| completed/failed | Envelope 落盘 + 证据复算 | `result.json` |
| interrupted | 超时/信号 | `.inflight` 标记（下次启动可检测残留） |

**硬规则**：`discovered ≠ enabled`；`enabled ≠ 有权执行`（权限在运行时再判一次）。

---

## 5. 依赖隔离与执行边界

### 5.1 三层隔离

| 层 | 做法 | 解决 |
|---|---|---|
| 进程 | 独立子进程 + 独立 cwd + 进程组终止 | 崩溃/死循环/信号污染 |
| 依赖 | 每适配器独立运行时（venv / npx / 二进制），**绝不装进内核环境** | 依赖冲突、版本地狱 |
| 数据 | 只通过 `run_dir` 交换，路径白名单校验 | 数据结构污染、路径穿越 |

### 5.2 运行时安装策略

- 默认**不自动安装**任何东西（`doctor` 只报告"缺失"）；
- 用户显式执行 `openproof adapter install <id>` 才安装，且装到 `~/.openproof/runtimes/<id>/`（用户目录，不在仓库内）；
- 安装前打印将要执行的命令、来源、版本、许可证，需确认。

理由：自动 `pip install` 一个第三方包 = 在用户机器上执行任意安装脚本，属未授权行为。 [D]

### 5.3 环境变量（与 v2.1 §2.3b 一致，扩展到适配器）

- 允许：`PATH`、`HOME`/`USERPROFILE`、`TMPDIR`/`TEMP`、`SYSTEMROOT`、`LANG`/`LC_ALL`、`VIRTUAL_ENV`、`CONDA_PREFIX`
- 移除：`PYTEST_ADDOPTS`、`PYTEST_PLUGINS`、`PYTHONSTARTUP`、`PYTHONWARNINGS`、`PYTHONOPTIMIZE`、`PYTHONHOME`、`GIT_*`（git 调用另见 v2.1）
- 记录但不清理：`PYTHONPATH`（记录摘要 + 风险提示）
- 适配器声明 `env.require` 的键若缺失 → `SKIPPED` 并说明缺哪个

### 5.4 执行边界（必须写进产品文案）

| 能保证 | 不能保证 |
|---|---|
| 适配器不继承有害环境变量 | 不是沙箱：适配器可读写用户有权限的任何文件 |
| 超时可终止进程组（POSIX/Windows 分别实现） | 无法阻止适配器主动外联（V1 只声明白名单） |
| 输出路径受 `run_dir` 约束 | 无法防"改后还原"式篡改 |
| 产物哈希可复算 | 无法保证适配器自身未被篡改（无签名） |

---

## 6. 任务、事件、证据（平台最小集）

### 6.1 Task（4 字段 + 状态）

```json
{ "task_id": "tsk_...", "capability": "review.pr", "subject": { "locator": "D:/repo", "snapshot_id": null },
  "input": { "pr_url": "..." }, "state": "queued|running|succeeded|failed|cancelled",
  "created_at": "...", "module_id": "review.pr_agent" }
```

### 6.2 Event（逐行 JSONL，追加写）

```json
{ "event_id": "evt_...", "ts": "2026-12-14T02:11:03Z", "task_id": "tsk_...",
  "module_id": "review.pr_agent", "type": "MODULE_STARTED|MODULE_PROGRESS|MODULE_COMPLETED|MODULE_FAILED|ARTIFACT_CREATED|EVIDENCE_CREATED|INTERRUPTED",
  "payload": { "progress": 0.4, "message": "..." } }
```

- **不用消息队列、不用数据库**：每任务一个 `events.jsonl`，平台只做追加与读取（本地优先）。 [D]
- 事件类型与 AG-UI/OTel 语义对齐（run/turn/tool/state），但字段自持。
- 幂等：`event_id` 由 `(task_id, seq)` 决定，重放不重复。

### 6.3 证据落盘

```
.openproof/tasks/<task_id>/
  task.json
  events.jsonl
  runs/<run_id>/...
  evidence/index.json      # 内容寻址 id → 路径 + 双哈希
```

`Evidence` 只存 6 字段（id / type / subject_ref / content_sha256 / path / note），其余在 sidecar。

---

## 7. 许可证与归属（硬约束）

1. **允许集合**：MIT、Apache-2.0、BSD-2/3、ISC、MPL-2.0（文件级）、PostgreSQL、Unlicense/CC0。
2. **条件允许**（只能独立进程 + 用户自装，不随发行版分发）：LGPL-2.1（semgrep）、GPL-2.0/3.0、AGPL-3.0。
3. **禁止**：Sustainable Use、Elastic License 2.0、BUSL、SSPL、专有、无许可证。
4. **每次引入必须留证**：
   ```
   LICENSES/<module_id>/LICENSE        # 上游 LICENSE 原文快照
   LICENSES/<module_id>/NOTICE         # 版权声明 + 来源 URL + 版本/commit
   third_party.json                    # 结构化登记（见下）
   ```
5. `third_party.json` 字段：`module_id, upstream, version, commit, license_spdx, license_file_sha256, fetched_at, usage_mode(bundled|external), obligations[]`。
6. UI"关于/开源许可"页自动读取 `third_party.json` 生成列表——**不得手工维护两处**。
7. AGPL/GPL 模块在 UI 里标"外部组件（非内置）"，并说明用户需自行安装。

> 说明：把 AGPL 程序作为独立进程调用通常不构成衍生作品，但**这是法律判断不是技术判断**，标 [D]，正式商用前需法务确认。

---

## 8. 版本跟踪与升级

`openproof.lock.json`：

```json
{ "lock_version": "1",
  "adapters": { "docs.docling": { "version": "2.x", "commit": "…", "license_digest": "sha256:…",
                                  "runtime": "python==3.11", "protocol": "openproof-adapter/1",
                                  "checked_at": "2026-12-14", "health": "ok" } } }
```

- `doctor` 输出：已装/缺失/版本不符/许可证摘要变化；
- **许可证摘要变化 = 升级阻断**（上游换协议是最容易被忽略的供应链风险）；
- 适配器协议大版本变更 → `openproof-adapter/2`，旧适配器仍可用（平台同时支持 N 与 N-1）。

---

## 9. 为什么这套设计不会被上游"污染"

| 污染类型 | 防线 |
|---|---|
| 依赖污染 | 独立运行时；内核 `dependencies = []` 不变（可机检：`pyproject.toml` 断言） |
| 数据结构污染 | 跨进程只有 Envelope；私有结构只能留在 `artifacts/` |
| 许可证污染 | `third_party.json` + LICENSE 快照 + 禁止集合 |
| 版本锁定 | `openproof.lock.json` + 许可证摘要阻断 |
| 架构锁定 | 适配器协议与语言无关；Class A/B 分离，未来换实现不影响契约 |
| 技术栈锁定 | UI 只依赖 JSON API + SSE，换前端不改内核 |

**唯一的"污染"是反向的**：平台越薄，越依赖外部组件的稳定性。缓解手段是 `doctor` + 明确降级状态（缺依赖 → SKIPPED，不假 PASS），而不是把组件塞进内核。

---

## 10. 落地顺序（与路线图配合）

1. `module validate` + `run` + Envelope + run_dir（约 400 行，无 UI）
2. `evidence` 内容寻址 + `third_party.json` 生成
3. `doctor`（运行时/许可证/健康）
4. 三个适配器：`review.pr_agent`、`docs.docling`、`analysis.duckdb`
5. `events.jsonl` + SSE 推送（UI 只读）
6. 之后才考虑 MCP 输出侧与 Temporal

> 前 3 项是"底座"，必须先完成；否则每接一个模块都要重复造一遍进程/证据/许可逻辑。
