<!-- lang-nav -->
> **语言：** 简体中文 | [English](../en/22-mcp-server.md)

# 22. MCP 服务器（stdio）

OpenProof 可通过基于 stdio 的标准 **Model Context Protocol** 服务器被 AI 客户端
（WorkBuddy、Claude Desktop、Cursor 或任意兼容 MCP 的宿主）驱动。它完全基于 Python
标准库——不使用 MCP SDK，也不新增依赖（`pyproject.toml` 的 `dependencies = []` 保持不变）。
服务器复用与 CLI 完全相同的模块级函数，因此工具结果与 CLI 生成的脱敏文档逐字节一致。

## 22.1 启动

```bash
python -m openproof.mcp_server
```

该进程使用**换行分隔的 JSON-RPC 2.0**：stdin 每行一个 JSON 对象，stdout 每行一个 JSON 对象。
stdout 只承载协议帧，所有诊断信息走 stderr。帧以 `ensure_ascii=True` 序列化，因此 stdout 是
纯 ASCII，在 cp1252 控制台上也不会失败——MCP 入口**不会**调用 CLI 的 `_ensure_utf8_output()`
（后者会重配 stdout，是两条路径之间必须隔离的边界）。

没有网络监听、没有上传、没有遥测。唯一的磁盘写入是显式调用的
`openproof_history_record` 工具，它只向你指定的目录追加本地 JSONL 历史文件。

## 22.2 线路方法

| 方法 | 方向 | 响应 |
|---|---|---|
| `initialize` | request | `protocolVersion`、`capabilities`、`serverInfo`、`instructions` |
| `notifications/initialized` | notification | 无（遵循 JSON-RPC 规则） |
| `ping` | request | `{}` |
| `tools/list` | request | 下述六个工具描述 |
| `tools/call` | request | MCP 工具结果（`content`、`structuredContent`、`isError`） |

`protocolVersion` 是单一常量（`mcp_protocol.MCP_PROTOCOL_VERSION`，当前为
`2024-11-05`），升级只需改一行。capabilities 与 serverInfo 如实声明：
`{"tools": {"listChanged": false}}` 与真实的 OpenProof 版本。不声明 sampling、prompt
或 resource 能力。

接受 JSON-RPC 批量（帧数组）；批量中的 notification 不出现在回复数组中。畸形行返回
`id: null` 的错误帧，**不会终止会话**。请求可以流水线发送——先写入多帧再读取响应——
每条回复都会回显其请求 id。

最小握手：

```jsonc
// stdin
{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}
{"jsonrpc":"2.0","method":"notifications/initialized"}
{"jsonrpc":"2.0","id":2,"method":"tools/list"}
{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{
  "name":"openproof_scan","arguments":{"path":"项目绝对路径或相对路径"}}}
```

## 22.3 工具清单

每个工具都有稳定的 `name`、`description` 与 JSON Schema `inputSchema`
（`additionalProperties: false`——未知参数会被拒绝）。每个 `tools/call` 结果都有稳定结构：

```jsonc
{
  "schema": "openproof.mcp.tool-result/1",
  "tool": "openproof_scan",
  "content": [{"type": "text", "text": "<文档的格式化 JSON>"}],
  "structuredContent": { /* 解析后的文档 */ },
  "isError": false
}
```

失败时 `isError` 为 `true`，`structuredContent.error_type` 是稳定的字符串之一，
绝不产生假的 PASS：

| `error_type` | 含义 |
|---|---|
| `invalid-arguments` | 参数未通过 inputSchema（含未知键） |
| `invalid-path` | 路径不存在或不是目录 |
| `unknown-tool` | 不存在该名称的工具 |
| `scan-failed` | 内部扫描错误（只报类型名，不含 traceback） |
| `batch-failed` | 批量参数或清单错误 |
| `history-failed` | 历史读写错误 |

### 工具与 inputSchema

| 工具 | 必填参数 | 可选参数（`additionalProperties: false`） |
|---|---|---|
| `openproof_scan` | `path: string` | `base: string`、`fail_on: enum(none/low/medium/high/critical)`、`use_baseline: boolean` |
| `openproof_explain` | `path: string` | `fail_on`、`use_baseline` |
| `openproof_sarif` | `path: string` | `fail_on`、`use_baseline` |
| `openproof_batch` | `paths: string[]`（≥1） | `workers: integer(1–8)`、`fail_on`、`use_baseline` |
| `openproof_history_record` | `inputs: string[]`（≥1，本地 JSON 文档路径） | `history_dir: string`、`fail_on` |
| `openproof_history_aggregate` | `history_dir: string` | `top_n: integer(1–100)` |

工具语义：

- **`openproof_scan`**：扫描单个本地目录，返回脱敏后的扫描文档（`schema_version: 1.0`）
  以及 `gate`（代码、标签、阈值、脱敏原因）。
- **`openproof_explain`**：扫描并解释每条发现的规则来源、严重度依据、脱敏证据与抑制路径
  （`openproof.explain/1.0`）。
- **`openproof_sarif`**：扫描并返回 SARIF 2.1.0 文档，结构与 CLI 的 SARIF 输出一致；
  不写报告文件、不注入额外字段。
- **`openproof_batch`**：并发扫描多个本地目录，返回确定性汇总（`openproof.batch/1.0`）；
  失败的目标记为结果，绝不伪造 PASS。
- **`openproof_history_record`**：从既有 OpenProof 扫描/批量/解释 JSON 文档读取记录，
  追加到本地 JSONL。**这是唯一会写盘的工具**，不上传、不调用网络。
- **`openproof_history_aggregate`**：只读地聚合本地历史目录，返回确定性的趋势文档
  （`openproof.trends/1.0`）。

所有工具的输出都复用 CLI 的脱敏链：无绝对路径、无完整密钥字面量、不上传。
`include-path` 选项故意**不暴露**给任何工具，路径脱敏始终开启。

## 22.4 接入配置片段

以下 `mcpServers` 配置可自行加入对应客户端配置文件（本指南不会替你写入用户目录）。
若 `python` 不在客户端 PATH 中，请使用解释器的绝对路径。

**WorkBuddy / Claude Desktop / Cursor**（三段结构相同）：

```json
{
  "mcpServers": {
    "openproof": {
      "command": "python",
      "args": ["-m", "openproof.mcp_server"]
    }
  }
}
```

服务器继承客户端的工作目录作为相对 `path` 参数的基准；传入绝对 `path` 也接受，
且在所有输出中都会被脱敏。

## 22.5 与 connector centre 的关系

OpenProof 已有 `openproof connector invite`，其 stdio 命令指向
`python -m openproof.runtime.mcpserver`。那是**另一个**服务器：它驱动受保护的
workflow/planner 路径并暴露任务类工具。本指南的 `python -m openproof.mcp_server`
是**直接能力层**——直接调用 scan/explain/batch/history/SARIF 函数。两者都是标准 MCP
服务器、共享相同线路版本；按需选择其一配置即可。本能力层不触碰任何受保护 kernel 文件。
