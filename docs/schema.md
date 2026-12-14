# JSON Schema (v1.0)

Top level `openproof-report.json`:

```jsonc
{
  "schema_version": "1.0",
  "tool": "OpenProof",
  "tool_version": "0.1.0rc1",
  "project_path": "<redacted-project-path>", // or the absolute path with --include-path
  "scan_time": "ISO-8601 UTC",
  "git": {
    "is_repo": true,
    "repo_root": "...",
    "branch": "main",
    "base": null,
    "files": [ { "path": "src/app.py", "change_type": "added",
                 "language": "python", "additions": 5, "deletions": 0,
                 "size_bytes": 180, "binary": false } ],
    "excluded_binary": 0,
    "excluded_oversized": 0,
    "note": ""
  },
  "checks": {
    "git_changes": { /* CheckResult */ },
    "secrets":     { /* CheckResult */ },
    "static":      { /* CheckResult */ },
    "dependencies":{ /* CheckResult */ },
    "tests":       { /* CheckResult */ }
  },
  "risk": {
    "overall": "HIGH",
    "dimensions": [ { "key": "security", "label": "Security Risk",
                      "level": "HIGH", "reason": "..." } ],
    "coverage_percent": 75.0,
    "executed": 3,
    "total": 4,
    "skipped_keys": ["dependencies"],
    "rationale": "..."
  },
  "recommendations": ["..."]
}
```

## CheckResult

```jsonc
{
  "key": "secrets",
  "title": "Secret Detection",
  "status": "PASS | WARNING | FAIL | SKIPPED | ERROR",
  "tool": { "name": "gitleaks", "version": "8.x", "available": true,
            "command": "gitleaks detect --no-git", "note": null },
  "summary": "human-readable one-liner",
  "detail": "bounded stdout/stderr excerpt (max 200k chars)",
  "findings": [ /* Finding */ ],
  "duration_ms": 123,
  "metrics": { "files_scanned": 5, "findings": 1 }
}
```

## Finding

```jsonc
{
  "tool": "gitleaks",
  "category": "aws-access-key",
  "severity": "INFO | LOW | MEDIUM | HIGH | CRITICAL",
  "message": "description",
  "file": "src/app.py",       // relative path or null
  "line": 5,                  // or null
  "evidence": "AKIA…LE (len=20)", // ALWAYS redacted, or null
  "confidence": "high | possible"
}
```

## Path privacy (v1.0 behaviour)

Since `0.1.0rc1`, every string value in the report is passed through the
privacy layer before it is written:

| Value | Default | With `--include-path` |
|---|---|---|
| `project_path` | `<redacted-project-path>` | absolute path |
| `git.repo_root`, git file paths | `<redacted-project-path>` / relative | absolute where applicable |
| absolute paths in `detail`, `summary`, findings, `metrics`, risk text | `<redacted-path>` | unchanged |
| home directory (e.g. `C:\Users\<name>`) | `<redacted-home>` | unchanged |

**No field is removed or renamed and no type changes.** Only string *values*
differ, so a consumer that reads `project_path` still gets a string; it just is
not a local path by default. If your automation needs the real path, pass
`--include-path` explicitly and treat the output as machine-local.

## Stability guarantees

- Enum values are uppercase strings; consumers should not assume order.
- `checks` is keyed by a fixed set: `git_changes`, `secrets`, `static`,
  `dependencies`, `tests`. New keys may be added in later schema versions.
- `findings` is empty for `SKIPPED`/`ERROR` checks by construction.
- `coverage_percent` is `executed / 4 * 100`, rounded to 1 decimal.
- Paths use forward slashes in JSON on all platforms.
- Path privacy is on by default; see the section above.

---

# 平台统一实体契约（批次 1，`openproof.contract/1`）

本节是平台级数据契约的**唯一来源**。实现位于 `openproof/runtime/contract.py`；
`Task` 扩展落在 `openproof/runtime/taskstore.py`，`Evidence.direction_check` 落在
`openproof/runtime/evidence.py`。全部为标准库实现，零新增依赖，不新增前端文件。

## Goal（用户批准的目标 / 主线基线）

| 字段 | 类型 | 必填 | 状态 / 取值 | 与现有实现的兼容关系 |
|---|---|---|---|---|
| `goal_id` | string | 是 | 稳定 ID | 新增；无现有模块，不与 `task_id` 混用 |
| `original_text` | string | 是 | 非空原文 | 新增；不改写用户原话 |
| `confirmed_constraints` | string[] | 是 | 每项非空；可为空数组 | 新增；审批确认后的约束，不从 AI 自评推导 |
| `approved_at` | ISO-8601 string | 是 | UTC 时间戳 | 新增；与 `models.utc_now_iso()` 同格式 |
| `mainline_version` | string | 是 | 非空 | 新增；当前主线版本 |
| `deprecated_versions` | string[] | 否 | 默认 `[]` | 新增；历史版本只追加不删除 |
| `state` | enum | 否（默认 `approved`） | `approved` / `superseded` / `deprecated` | 新增；不影响 `verdict.py` 三信号 |

流转规则：`approved --supersede(new_version)--> approved`，旧 `mainline_version` 追加进
`deprecated_versions`；`superseded` / `deprecated` 为终态。目标版本只能前进，旧记录不重写。

## DirectionChange（方向变更 / 支线治理）

| 字段 | 类型 | 必填 | 状态 / 取值 | 与现有实现的兼容关系 |
|---|---|---|---|---|
| `change_id` | string | 是 | 稳定 ID | 新增；不复用 `task_id` |
| `goal_id` | string | 是 | 指向 `Goal.goal_id` | 新增 |
| `from_version` / `to_version` | string | 是 | 非空版本名 | 新增；与 `Task.direction_version` 对应 |
| `reason` | string | 是 | 非空 | 新增 |
| `proposed_by` | enum | 是 | `user` / `ai` | 新增；AI 提出不能自批 |
| `state` | enum | 否（默认 `proposed`） | `proposed` / `approved` / `rejected` / `reverted` / `superseded` | 新增；与执行态 `Task.state` 分离 |
| `approvals` | Approval[] | 否 | `decision`: `pending`/`approved`/`rejected`/`reverted`；`actor` 不得为 AI/assistant/model/self/agent 才生效 | 新增；审批只认显式非 AI 记录 |
| `assessment` | enum? | 否 | `normal` / `suggested_branch` / `unauthorized_deviation` / `historical_rollback` / `unchecked` | 与 `Evidence.direction_check` 同枚举，不覆盖裁决 |
| `impact` | string[] | 否 | 影响范围 | 新增 |
| `evidence_ids` | string[] | 否 | 指向现有 `Evidence.evidence_id` | 复用现有内容寻址 ID，不重复实现 |
| `created_at` | ISO-8601 string | 否 | 默认当前 UTC | 新增 |

状态流转：`proposed → approved | rejected`；`approved → reverted | superseded`；其余终态。
`approved/rejected/reverted` 必须携带对应 decision 的非 AI 审批记录，否则拒绝流转。

四态判定（`contract.classify_direction`）输入至少包含：① `Task.plan_snapshot`；② 由
`eventlog.read_all()` 读取的执行事件；③ 工具调用记录；④ 文件变化；⑤ 用户审批记录。
判定顺序：有回滚信号且无未授权工具/路径 + 显式审批 → `historical_rollback`；出现计划外
工具或路径、或回滚无审批 → `unauthorized_deviation`；仅有提案事件且未越出计划 →
`suggested_branch`；其余 → `normal`。`ai_assessment` 一类自评字段不参与授权判断。

## Task（复用 `taskstore.py` / `task.json`）

| 字段 | 类型 | 必填 | 状态 / 取值 | 与现有实现的兼容关系 |
|---|---|---|---|---|
| `task_id`, `module_id`, `capability`, `subject`, `created_at` | 既有字段 | 是 | 同 `taskstore.py` | 完全不变 |
| `state` | enum | 是 | `queued`/`running`/`succeeded`/`failed`/`cancelled` | 仍由 `verdict.py` 独立校验 |
| `verdict`, `verdict_code` | enum? / int? | 条件必填 | 同 `verdict.py` | 三态分离不变，旧记录无新增字段仍可加载 |
| `goal_id` | string? | 否 | 指向 `Goal.goal_id` | **扩展字段**；旧 `task.json` 缺省为 `null` |
| `direction_version` | string? | 否 | 当前目标版本 | **扩展字段**；旧记录缺省为 `null` |
| `plan_snapshot` | object | 否 | `{steps, allowed_tools, allowed_paths, direction_version, deprecated_versions}` | **扩展字段**；旧记录缺省为 `{}`；只读快照，不参与调度 |

兼容结论：三个扩展字段都有默认值，CLI / webapi / 报告读取旧 `task.json` 时不报错；
`Task.replaced()` 支持新字段；`save_task()` 仍执行原有三态一致性校验。

## Memory（项目上下文）

| 字段 | 类型 | 必填 | 状态 / 取值 | 与现有实现的兼容关系 |
|---|---|---|---|---|
| `memory_id` | string | 是 | 稳定 ID | 新增；本地文件实现，不引入向量库 |
| `category` | enum | 是 | `chat` / `skill` / `wiki` / `code_graph` | 分类思想借鉴 mem0 与 TencentDB-Agent-Memory，字段自研 |
| `source` | string | 是 | 文件 / 会话 / 页面标识 | 新增；不写入被测项目 |
| `project_space` | string | 是 | 项目空间 ID | 新增；与任务 workspace 隔离 |
| `version` | string | 是 | 非空版本 | 新增 |
| `retrieval_keys` | string[] | 是 | 非空数组 | 新增；仅作检索键，不做语义检索 |
| `expiry_policy` | enum | 否（默认 `never`） | `never` / `session` / `ttl` | 新增 |
| `expires_at` | ISO-8601 string? | 条件必填 | `ttl` 必填；其它策略必须为 `null` | 新增 |

流转规则：同一 `(memory_id, version)` 只追加不覆盖；`ttl` 到期后只从检索结果排除，不删除原始记录。

## Evidence（复用 `evidence.py` / `verdict.py`）

| 字段 | 类型 | 必填 | 状态 / 取值 | 与现有实现的兼容关系 |
|---|---|---|---|---|
| `evidence_id`, `type`, `path`, `sha256`, `size_bytes`, `redacted`, `created_at` | 既有字段 | 是 | 同 `evidence.py` | 完全不变；内容寻址与脱敏哈希不变 |
| `direction_check` | enum | 否（默认 `unchecked`） | 与 `DirectionChange.assessment` 同枚举 | **新增字段**；只存判定结果，不参与哈希、不覆盖 verdict |
| 执行态 / 裁决 / 证据完整性 | 分离字段 | — | `state` / `verdict` 在 `Task`；`ok`/`broken`/`none`/`unchecked` 由 `recompute()` 推导 | 三态保持独立；`direction_check` 是第四类元数据，不参与三态合并 |

`EvidenceStore.set_direction_check()` 只更新索引元数据，不触碰对象字节或产物，因此
`verify_object()` / `recompute()` 的既有语义不变。旧证据记录缺省为 `unchecked`。

## 事件语义对齐

详见 `docs/EVENT_PROTOCOL.md` §6。契约层提供 `semantic_payload()`，把 OTel GenAI 的
`invoke_agent` / `execute_tool` 与 AG-UI 的 `RUN_*` / `TOOL_CALL_*` 对齐到统一事件字段；
仅字段名与语义对齐，独立实现，不引入任何 SDK。

# 平台统一实体契约（批次 2，`openproof.plan/1`）

批次 2 不新增平行数据结构：`Plan` 只描述"要做什么"，`Goal` 复用批次 1 的
`contract.Goal`，执行仍写入 `taskstore` / `workflow` / `evidence`。实现入口：
`openproof/runtime/planner.py`、`openproof/runtime/goalrun.py`。

## Plan（本地规则生成，可检查）

| 字段 | 类型 | 必填 | 状态 / 取值 | 与现有实现的兼容关系 |
|---|---|---|---|---|
| `plan_id` | `plan-<hex12>` | 是 | 规则生成 | 新增；与 `workflow_id` 无绑定，执行时才生成工作流 |
| `goal_id` | string | 是 | 指向 `contract.Goal` | 复用批次 1 `Goal`，目标变更走 `Goal.supersede()` |
| `direction_version` / `deprecated_versions` | string / list | 是 | `v1`、`v2`… | 与 `DirectionChange` 同字段语义 |
| `steps[].tool` / `path` / `expected` | string | 是 | 来自真实 capability | 直接可被 `classify_direction(plan_snapshot=...)` 消费 |
| `steps[].risk_level` | enum | 是 | `low` / `medium` / `high` | 新增；`high` 需显式确认 |
| `steps[].needs_approval` | bool | 是 | 由风险与能力可得性决定 | 新增；无确认时该步 `SKIPPED`，绝不静默执行 |
| `allowed_tools` / `allowed_paths` | list | 是 | 由可执行步骤推导 | 供四态判定比对，非 AI 自评 |
| `snapshot` | object | 是 | `Plan.to_snapshot()` | 写入 `Task.plan_snapshot`，格式与判定入参一致 |

## PlanRun（执行记录，非平行任务结构）

| 字段 | 类型 | 必填 | 与现有实现的兼容关系 |
|---|---|---|---|
| `run_id` | `t-<...>` | 是 | 就是真实 workflow task id；复用 `taskstore` |
| `state` / `verdict` / `verdict_code` | enum / enum / int | 是 | 由 workflow 引擎真实结果写入，三态不合并 |
| `direction` | object | 是 | `classify_direction()` 的四态结论与 basis |
| `executed` / `skipped` | list | 是 | 只列真正执行的工具；跳过步骤标 `SKIPPED` |
| `evidence_checked` | list | 是 | 每条 Evidence 的 `direction_check` 回读 |

目标 → 计划 → 确认 → 执行 → 独立裁决 → 报告：每一步都落盘；`--dry-run`
不写任何文件。证据的 `direction_check` 只能由事实推导，AI 自评不能改变。

# 主线治理实体契约（批次 4，`openproof.governance/1`）

批次 4 不新增平行事实源：`DirectionTimeline` 是**读取视图**，节点只从已落盘的
`Goal` / `PlanRun` / `Evidence.direction_check` / `eventlog` / `Approval` 折叠；
`DirectionChange` 复用批次 1 的同名契约与状态机。实现入口：
`openproof/runtime/governance.py`。

## DirectionTimeline / TimelineNode（读取视图）

| 字段 | 类型 | 必填 | 状态 / 取值 | 与现有实现的兼容关系 |
|---|---|---|---|---|
| `goal_id` | string | 是 | 空串表示全部 | 对应 `contract.Goal.goal_id` |
| `nodes[].version` | string | 是 | `v1`、`v2`… | 对应 `Goal.mainline_version` / `PlanRun.direction_version` |
| `nodes[].state` | enum | 是 | `normal` / `suggested_branch` / `unauthorized_deviation` / `historical_rollback` | **由 `classify_direction` 计算**，调用方不能指定 |
| `nodes[].proposer` | enum | 是 | `user` / `ai` | 来自 `Goal`/`DirectionChange.proposed_by` |
| `nodes[].event_ids` / `evidence_ids` / `approval_ids` | list | 是 | 全局事件 ID / 证据 ID / 审批标识 | 分别回溯 `events/stream.jsonl`、`EvidenceStore`、`Approval` |
| `nodes[].direction_check` | enum | 是 | 四态 + `unchecked` | 复用 `Evidence.direction_check`，不覆盖裁决 |
| `nodes[].verdict` | enum/null | 是 | `PASS`/`WARNING`/`FAIL`/`ERROR`/`SKIPPED` | 三态分离：裁决与方向态、核对值互不合并 |
| `nodes[].basis` | object | 是 | `plan_steps/events/tool_calls/file_changes/approvals` | 来自 `DirectionAssessment.basis` |

## DirectionChange 落盘（追加写，不覆盖历史）

| 字段 | 类型 | 必填 | 与现有实现的兼容关系 |
|---|---|---|---|
| `op` | enum | 是 | `propose`/`approve`/`reject`/`revert`；写 `<root>/governance/direction-changes.jsonl` |
| `change` | object | 是 | 完整的 `contract.DirectionChange.to_dict()` 快照；回放取最新 |
| `actor` / `reason` / `at` | string | 是 | 每次操作都可归因；事件同步发布到统一事件总线 |

四态判定依据至少包含：`plan_snapshot.steps` / `allowed_tools` / `allowed_paths`、
eventlog 事件、工具调用记录、用户审批记录、目标版本与废弃版本。AI 自评只能作为
输入信号，永远不能生成授权审批或改变最终状态。

历史回退判定：某版本出现在后续 `Goal.deprecated_versions` 且被更晚的运行重新采用，
或存在针对该版本的 `reverted` 变更；判定仍由 `classify_direction` 的 rollback 分支给出。

## 概念映射（仅命名类比，不实现 Git）

Repository=项目空间、Main Branch=批准主线、Branch=建议支线、Commit=目标/计划/决策
变更、PR=方向变更申请、Merge=批准、Revert=撤销、Tag=里程碑、Diff=变更对比。
时间线与分支图用现有 CSS/SVG 自绘，不引入 Git 或图库依赖。
