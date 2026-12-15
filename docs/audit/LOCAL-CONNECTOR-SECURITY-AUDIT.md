# 本地连接器安全审计结论

日期：2026-12-15
范围：`openproof/runtime/connector.py`、`webapi.py` 的 `/api/mcp` 与连接器端点、
`openproof_task_get` 的路径参数、MCP 会话归属、`/api/connector/calls` 过滤。
方法：复用现有测试 + 本机只读 HTTP 探测；未改鉴权模型、未接云、未新增依赖。

## 结论

在本地默认配置下，连接器暴露面仅限回环地址；伪造会话头不能冒充已有会话，
路径穿越被拒绝，非法 session 返回 400，超大 limit 被夹到上限，恶意 Host 被拒绝。
本地无 token 是明确的本地优先设计取舍，适用于单用户本机；不适用于共享主机或局域网。

## 证据

| 检查项 | 真跑命令 / 测试 | 实测结果 |
| --- | --- | --- |
| 仅回环监听 | `netstat -ano \| grep ':8795'` | `TCP 127.0.0.1:8795 0.0.0.0:0 LISTENING`；无 `0.0.0.0:8795` 监听。 |
| 非回环绑定拒绝 | `python -c "from openproof.runtime import webapi; webapi.serve('0.0.0.0', 8796)"` | 输出 `refusing to bind '0.0.0.0' ... only listens on 127.0.0.1 / localhost / ::1`，退出码 1。 |
| 恶意 Host | `curl -X POST /api/connectors/invite -H "Host: evil.example"` | HTTP 403；`_guard_mutation` 同时校验 Host / Origin / Sec-Fetch-Site / Content-Type。 |
| 伪造 `Mcp-Session-Id` | `curl -H "Mcp-Session-Id: mcp-ffffffffffffffffffffffff" ... tools/call` + 回读调用表 | 调用可执行，但最新记录 `session_id=''`、`client=unattributed`；伪造头只影响归属声明，不会变成真实会话。 |
| 路径穿越 | `tools/call openproof_task_get {"task_id":"../../etc/passwd"}` | `isError=true`，`error: task_id is not a valid task identifier`；未读取任意文件。 |
| 非法 session_id | `GET /api/connector/calls?session_id=not-a-session` | HTTP 400；会话 ID 正则 `^mcp-[0-9a-f]{16,64}$` 同时用于查询校验。 |
| 超大 limit | `GET /api/connector/calls?limit=99999` | 返回 19 条（当前真实调用总数），代码 `max(1, min(limit, 200))`；单次读取有上限。 |
| 连接包来源约束 | `test_connector_invite_endpoint_uses_actual_request_port` | 客户端 host/port 与服务端地址不符返回 400 `host_mismatch` / `port_mismatch`。 |
| 模板不冒充连接 | `test_portable_placeholders_are_never_reported_as_connected` | verify 见 `${...}` 返回 `connected=false`，reason 指向占位符；Web verify 对模板 host 返回 400。 |
| 健康检查 | `curl http://127.0.0.1:8795/api/health` | HTTP 200。 |

`mcp.session.started` / `mcp.tool.called` 事件事实源仍为 `events/stream.jsonl`；
会话 ID 由服务端 `initialize` 分配，HTTP 下随 `Mcp-Session-Id` 响应头返回；
客户端自报 `clientInfo.name/version` 仅用于展示，不作为身份凭据。

## 设计取舍与边界

- **无本地鉴权**：回环单用户场景下，浏览器同源保护 + Host 校验 + JSON Content-Type 已覆盖跨站触发；
  任何能在本机执行代码的进程本来就能读写该工作目录，加 token 不改变威胁模型。
- **适用**：个人电脑、`start.bat` 启动、仅 `127.0.0.1` 访问的工作台/WorkBuddy 集成。
- **不适用**：共享主机、容器端口映射、局域网端口转发、公网暴露。需要远程访问时，
  在回环服务前放置带鉴权与 TLS 的反向代理，不要把服务改为 `0.0.0.0`。
- **隐私**：只记录握手元数据与工具调用证据；不存聊天正文。`clientInfo` 只取 name/version。
- **只读工具**：`openproof_task_list` / `openproof_task_get` / `openproof_governance_timeline`
  自身固定 `verdict=N/A`、`evidence_count=0`，不伪造裁决或任务链接。

## 回归证据

- `PYTHONPATH=".deps;." python -m pytest tests/test_connector.py -q`：**48 passed in 30.69s；`SPEC_EXIT=0`**（本轮真跑）。
- `PYTHONPATH=".deps;." python -m pytest tests -q`：**763 passed, 2 skipped, 78 subtests passed in 221.13s；`PYTEST_EXIT=0`**（本轮真跑）。
- `WorkbenchServer(("127.0.0.1", 0))` 动态端口本轮分配 `55301`；`node web/tests/e2e/connector.mjs http://127.0.0.1:55301`：**75/75 checks passed，`E2E_EXIT=0`**。
- 前端截图（真实渲染）：`D:/workbuddy工作文档/_shots/connector-portable-check/connector-page.png`。

## 变更边界

未新增依赖：`pyproject.toml dependencies=[]`、`web/package.json` 未改。
未改内核：contract / planner / goalrun / governance / verdict / evidence / taskstore /
workflow / registry / mcp / adapters / `events.query` 均无本轮变更。
未操作 GitHub：无 push、无 remote、无 tag、无建仓重试。
