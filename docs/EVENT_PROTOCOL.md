# OpenProof 统一事件协议（openproof.event/1）

本文件是 V4 事件系统的协议契约。实现位于 `openproof/runtime/events.py`，
底层追加写沿用 `openproof/runtime/eventlog.py` 的文件锁 + fsync；**不新建
与现有 EventLog 平行的事件体系**。

## 1. 研究结论与复用决策（2026-12-14）

| 项目 | 结论 | 本轮处理 |
| --- | --- | --- |
| `eventlog.py`（现有） | 已是 append-only、文件锁、fsync、单调 `seq`、可 `after=seq` 回放；注释里已预留 SSE | **直接作为物理层**，增加全局 `sequence` 与统一字段，不替换 |
| MCP 官方 Python SDK | v2 需要 Python ≥3.11，引入 pydantic/anyio/httpx；OpenProof 契约是 `requires-python>=3.9`、`dependencies=[]` | **不作为硬依赖**；扩展已有纯标准库 JSON-RPC stdio 客户端，按官方规范实现 `tools/list` / `tools/call` / `inputSchema` |
| MCP 规范（2025-06-18 / 2026-07-28） | `tools/list` 返回 `{tools:[{name,description,inputSchema,outputSchema?}],nextCursor?}`；`tools/call` 返回 `{content:[...],structuredContent?,isError?}`；客户端必须校验参数、设置超时、记录审计 | 按此实现（含分页、Schema 子集校验、结构化结果） |
| `sse-starlette` / Starlette `StreamingResponse` | 协议实现成熟（心跳/断连/任务组），但要求 ASGI + anyio | **只借鉴线协议**（`id:`/`event:`/`data:`/`: ping`），用现有 `ThreadingHTTPServer` 手写流，零新依赖 |
| Temporal / Prefect / Dagster | Temporal 的核心是 append-only history + 确定性重放；Prefect 用状态规则；Dagster 用事件日志驱动 UI | 借鉴“事件日志即事实来源、当前状态是事件折叠结果”；不引入调度集群 |
| SQLite + WAL 的 durable workflow 思路 | 适合单机持久化，但会给零依赖工具引入 sqlite 文件状态机 | 借鉴**幂等 step id / 去重键**，不引入第二套存储引擎 |

许可证：OpenProof 为 Apache-2.0；上表所有“借鉴”均为协议与设计模式，未复制第三方源码。

## 2. 事件对象

```json
{
  "schema_version": "openproof.event/1",
  "event_id": "evn-9f2c1a7b4d3e",
  "event_type": "workflow.node.started",
  "sequence": 421,
  "timestamp": "2026-12-14T10:07:46Z",
  "task_id": "t-20261214-100746-c636",
  "workflow_id": "wf-60d7d0358ba9",
  "run_id": "r-20261214T100746",
  "node_id": "n2",
  "agent_id": null,
  "level": "info",
  "payload": {}
}
```

- `sequence`：**home 级全局单调整数**，由 `<root>/events/sequence.lock` 保护；永远只增不减。
  它同时是 SSE 的 `Last-Event-ID`。
- `event_id`：随机唯一 id，是客户端去重键；同一事件在全局流和任务投影中 id 相同。
- `event_type`：小写点分名。旧大写 `type` 字段作为兼容镜像保留（现有 UI/报告/测试依赖它）。
- `task_id / workflow_id / agent_id / run_id / node_id`：可为 `null`，但**至少有一个关联字段**。
- `payload`：已脱敏的业务数据；旧 `data` 字段是同一对象的镜像，保证旧消费者不失效。
- 时间统一 UTC ISO-8601。

### 2.1 支持的事件类型

| 统一名 | 旧大写名 | 触发点 |
| --- | --- | --- |
| `task.created` | `TASK_CREATED` | 任务记录落盘后 |
| `task.queued` | 新增 | 排队（工作流 prepare） |
| `task.started` | `TASK_STARTED` | state=running 落盘后 |
| `task.progress` | `ADAPTER_LOG` / `TASK_NOTE` | 日志与进度 |
| `task.completed` | `TASK_SUCCEEDED` | 终态 succeeded |
| `task.failed` | `TASK_FAILED` | 终态 failed |
| `task.cancel_requested` | 新增 | 取消请求被接受（不是已取消） |
| `task.cancelled` | `TASK_CANCELLED` | 进程树已终止、终态已落盘 |
| `agent.registered` | 新增 | 模块/代理注册入目录 |
| `agent.status_changed` | 新增 | 代理开始/结束工作 |
| `workflow.started` | `WORKFLOW_STARTED` | run 创建 |
| `workflow.node.started` | `WORKFLOW_NODE_STARTED` | 节点调用前 |
| `workflow.node.completed` | `WORKFLOW_NODE_FINISHED` | 节点成功 |
| `workflow.node.failed` | 新增 | 节点失败/异常 |
| `workflow.node.skipped` | 新增 | 依赖不满足/超时预算 |
| `workflow.completed` | `WORKFLOW_FINISHED` | 整流成功 |
| `workflow.failed` | `WORKFLOW_FAILED` | 整流失败 |
| `evidence.created` | `EVIDENCE_CREATED` | 证据写入并验证 |
| `evidence.verified` | 新增 | 重新校验通过 |
| `evidence.integrity_broken` | `EVIDENCE_FAILED` | 摘要不匹配/产物缺失 |
| `verification.completed` | `VERDICT_DECIDED` | 裁决产生 |

三个信号永不合并：`state`（queued/running/succeeded/failed/cancelled）、
`verdict`（PASS/WARNING/FAIL/SKIPPED/ERROR）、
`evidence_integrity`（ok/broken/none/unchecked）。事件只记录事实，不替前端做裁决。

## 3. 物理布局与不丢失保证

```
<root>/
  events/
    stream.jsonl          # 全局唯一有序流；SSE 与回放的事实来源
    sequence.lock         # 分配全局 sequence 的锁
  workspaces/<ws>/tasks/<task_id>/events.jsonl   # 任务投影（旧消费者与报告继续读取）
```

发布顺序：**先写全局流并 fsync，再写任务投影**。若第二步失败，事件仍在全局流中，
可按 `task_id` 查询；任务投影可从全局流重建（`events.rebuild_task_projection`）。
任何一步都不重写既有行。事件记录不会被执行结果静默覆盖：任务终态、产物、证据分别落盘。

## 4. 查询、回放、去重

- `query(root, task_id=..., workflow_id=..., agent_id=..., after=<sequence>, limit=...)`
  读取全局流并按条件过滤；`after` 用 **严格大于**，因此断线重放不会丢事件。
- `replay(root, after, ...)` 与查询同一路径；历史事件永久保留。
- 去重：发布时可带 `dedupe_key`（如 `task.started:<task_id>`）。同键第二次发布返回既有事件，
  不产生第二行；`event_id` 为客户端级去重键。状态转换只允许由后端发布，前端不能提交事件。
- 脱敏：发布前递归处理 `payload`，使用 `privacy.sanitize_text` 去绝对路径，并用密钥正则
  将 `Authorization`/`api_key`/`token`/`password`/`secret`/`Bearer …`/`sk-…` 的值替换为
  `<redacted-secret>`。全局流与任务投影写入的是**同一份脱敏后**的对象。

## 5. SSE 线格式（详见接口实现）

```
id: 421
event: workflow.node.started
data: {"schema_version":"openproof.event/1", ...}

: heartbeat
```

`Last-Event-ID` 请求头优先于查询参数 `after`；心跳 15s；客户端按 `event_id` 去重；
连接异常退回 JSON 回放轮询。服务端支持任务级过滤，但浏览器端只维持**一条**事件连接。

## 6. 批次 1 语义对齐（OTel GenAI / AG-UI）

只对齐**字段名与语义**，不引入 OTel / AG-UI SDK，不把外部 schema 直接复制进事件总线。
实现入口：`openproof/runtime/contract.py::semantic_payload()`。

| 外部语义 | 统一 `event_type`（保留位） | payload 对齐字段 | AG-UI 分类 |
|---|---|---|---|
| OTel GenAI `invoke_agent` | `agent.invoked` | `gen_ai.operation.name="invoke_agent"`, `gen_ai.agent.name` | `RUN_STARTED` |
| OTel GenAI `execute_tool` | `tool.executed` | `gen_ai.operation.name="execute_tool"`, `gen_ai.tool.name`, `gen_ai.tool.call.id`, `gen_ai.tool.arguments`, `gen_ai.tool.result` | `TOOL_CALL_START` / `TOOL_CALL_END` |
| AG-UI `RUN_FINISHED` / `RUN_ERROR` | `workflow.completed` / `workflow.failed` | 既有 `payload` | 运行终态 |
| AG-UI `STATE_DELTA` | `task.progress` | `payload.state_delta` | 状态增量 |

约定：`gen_ai.tool.call.id` 用作幂等关联键，可与事件总线的 `dedupe_key` 组合；
`gen_ai.tool.result` 在发布前同样经过 `events.redact()`。这两个事件名是批次 1 保留值，
后续规划器实现时再接入 `eventlog.EVENT_TYPES`，本批次不发布、不伪造事件。

参考来源与许可证：OpenTelemetry Semantic Conventions（Apache-2.0）、AG-UI（MIT）。
复制程度：**仅思想 / 字段名对齐**；未复制源码，未引入依赖。

## 7. 批次 2 语义接入（规划器）

§6 的保留事件在本批次正式接入，仍为独立实现、零新增依赖：

| 操作 | 统一 `event_type` | 触发时机 | payload |
|---|---|---|---|
| OTel GenAI `invoke_agent` | `agent.invoked` | Plan 交给引擎执行前，每个 run 仅一次 | `semantic_payload("invoke_agent", ...)` + `dedupe_key` |
| OTel GenAI `execute_tool` | `tool.executed` | 每个成功执行的 Plan step 完成后 | `semantic_payload("execute_tool", ...)` + 本地 `tool` 字段供四态判定 |
| AG-UI 运行终态 | 既有 `workflow.*` | workflow 引擎终态 | 不新增 |

`eventlog.EVENT_TYPES` 与 `events.py` 映射只做兼容扩展；旧事件名与顺序不变。
`agent.invoked` / `tool.executed` 均经统一 `publish()` 写出：先写全局流并
fsync，再投影到任务日志，payload 同样经过脱敏。

## 8. 批次 4 治理事件接入

方向变更操作经统一 `publish()` 写出（先全局流 fsync，再任务投影），
仍为零新增依赖、独立实现：

| 操作 | 统一 `event_type` | 触发时机 | payload 关键字段 |
|---|---|---|---|
| propose | `direction.proposal` | 变更创建时 | `change_id`、`goal_id`、`from_version`、`target_version`、`proposed_by`、`actor`、`tools` |
| approve | `direction.approved` | 非 AI 审批通过 | 同上 + `state=approved` |
| reject | `direction.rejected` | 非 AI 拒绝 | 同上 + `state=rejected` |
| revert | `direction.rollback` | 非 AI 撤销 | 同上 + `state=reverted` |

`direction.proposal` 命中 `contract._PROPOSAL_EVENTS`，`direction.rollback` 命中
`contract._ROLLBACK_EVENTS`；因此四态判定读取的是真实事件事实，而非 AI 自报。
`approve` / `reject` / `revert` 的审批记录来自 `contract.Approval`，
非 AI 操作者才可授权。`dedupe_key = governance:<op>:<change_id>` 使重放不会重复落事实。

参考来源与许可证：LangGraph（MIT）的 state/checkpoint/interrupt 思想；Git 分支模型仅作
命名类比。复制程度：**仅思想 / 命名类比**；未复制源码，未引入依赖。
