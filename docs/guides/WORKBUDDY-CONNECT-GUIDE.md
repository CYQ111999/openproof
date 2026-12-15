# WorkBuddy 接入 OpenProof 实机指南

适用：Windows + Python ≥ 3.9 + WorkBuddy（支持自定义 MCP server）。
本文命令与输出于 2026-12-15 在本机 Git Bash 真跑。生成机仓库路径为
`D:/workbuddy工作文档/openproof`，数据目录为 `D:/workbuddy工作文档/openproof-delivery-home`，
验证端口为 `8795`。换机时只改这些路径/端口，不改工具名与协议。

> 边界：本文不代用户执行 WorkBuddy 导入。是否导入成功由用户在 WorkBuddy 内确认；
> OpenProof 只报告真实握手与真实工具调用，不生成导入回执、假截图或预设 PASS。

## 1. 启动工作台

用户操作：双击仓库根目录 `start.bat`。脚本数据目录设为
`D:\workbuddy工作文档\openproof-data`，默认端口 8765；端口被占用时自动递增，
并把实际 URL 打印在窗口里。

本轮自动化环境禁止从 Shell 启动 `.bat`，因此使用 `start.bat` 中同一条启动命令真跑验证：

```bash
cd "D:/workbuddy工作文档/openproof"
OPENPROOF_HOME="D:/workbuddy工作文档/openproof-delivery-home" \
PYTHONPATH=".deps;." python -m openproof.cli serve --host 127.0.0.1 --port 8795
```

实测健康检查：

```bash
curl -s -o /dev/null -w "%{http_code}" --max-time 5 http://127.0.0.1:8795/api/health
# 200
```

记下窗口显示的 `http://127.0.0.1:<实际端口>/`，下文用 `<PORT>` 代替。

## 2. 生成连接包

### 2.1 本机精确版（换机不可直接用）

```bash
OPENPROOF_HOME="D:/workbuddy工作文档/openproof-delivery-home" \
PYTHONPATH=".deps;." python -m openproof.cli connector invite workbuddy \
  --transport streamable_http --port 8795 \
  --output "D:/workbuddy工作文档/openproof-connector-delivery/openproof-workbuddy-invite.md"
```

配置内 `command` 是当前 `sys.executable` 绝对路径，`OPENPROOF_HOME` 是当前绝对路径。
仅在本机复制即可用。

### 2.2 可移植模板版（推荐跨机使用）

```bash
OPENPROOF_HOME="D:/workbuddy工作文档/openproof-delivery-home" \
PYTHONPATH=".deps;." python -m openproof.cli connector invite workbuddy \
  --transport streamable_http --port 8795 --portable \
  --output "D:/workbuddy工作文档/openproof-connector-delivery/openproof-workbuddy-invite-portable.md"
```

实测输出：

```text
invite workbuddy  transport=streamable_http  variant=portable
  platform : http://127.0.0.1:8795/
  health   : http://127.0.0.1:8795/api/health
  written  : D:\workbuddy工作文档\openproof-connector-delivery\openproof-workbuddy-invite-portable.md
```

模板包含两路标准 MCP 配置（两路都可直接解析成 JSON）：

```json
{
  "mcpServers": {
    "openproof": {
      "command": "${OPENPROOF_PYTHON}",
      "args": ["-m", "openproof.runtime.mcpserver", "--transport", "stdio"],
      "env": { "OPENPROOF_HOME": "${OPENPROOF_HOME}" }
    }
  }
}
```

```json
{
  "mcpServers": {
    "openproof": {
      "url": "http://${OPENPROOF_HOST}:${OPENPROOF_PORT}/api/mcp",
      "transport": "streamable_http"
    }
  }
}
```

字段来源已在模板中标注：

- **生成机实测，仅供参照**：host `127.0.0.1`、port `8795`、协议 `2024-11-05`、
  生成机 Python `C:\Users\David\.workbuddy\binaries\python\versions\3.13.12\python.exe`、
  生成机 `OPENPROOF_HOME` `D:\workbuddy工作文档\openproof-delivery-home`。
- **需用户确认并替换**：`${OPENPROOF_PYTHON}`、`${OPENPROOF_HOME}`、
  `${OPENPROOF_HOST}`、`${OPENPROOF_PORT}`。

探测本机值：

```bash
python -c "import sys; print(sys.executable)"
```

`OPENPROOF_HOME` 取 `start.bat` 窗口显示的数据目录；stdio 模式必须能被目标 Python 导入
`openproof.runtime.mcpserver`（同一仓库或已安装包）。模板中的占位符不是真实路径，
不是连接状态；`verify` 对占位符返回 `connected=false`。

也可以在工作台“连接器”页点 **下载连接包**（精确版）或
**下载可移植模板**（模板版）。两者互不替换；实测截图：
`D:/workbuddy工作文档/_shots/connector-portable-check/connector-page.png`。

## 3. 在 WorkBuddy 导入

用户操作，勿由工程对话代填或代报成功：

1. 把替换后的 `mcpServers` 段落加入 WorkBuddy 的 MCP 配置
   （经典位置 `~/.workbuddy/mcp.json`，已有配置则合并，勿覆盖其它 server）。
2. 在 WorkBuddy 连接器管理页找到 `openproof`，点击信任/启用。
3. 新配置不会自动生效，按 WorkBuddy 提示确认启用。
4. 导入结果以 WorkBuddy 自身状态为准；本节不提供任何“导入成功”回执。

## 4. 用真实 MCP 帧验证

以下用 HTTP 传输真跑；stdio 模板由 WorkBuddy 启动子进程，验证逻辑相同。

### initialize

```bash
curl -s -i -X POST http://127.0.0.1:8795/api/mcp \
  -H "Content-Type: application/json" -H "Host: 127.0.0.1:8795" \
  --data '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05","capabilities":{},"clientInfo":{"name":"WorkBuddy","version":"guide-1.0"}}}'
```

实测响应头含 `Mcp-Session-Id: mcp-846ef3b42a1e9adf1e99adb2`；
响应 `result.protocolVersion = 2024-11-05`，`serverInfo.name = openproof-mcp`。

### tools/list

```bash
curl -s -X POST http://127.0.0.1:8795/api/mcp \
  -H "Content-Type: application/json" -H "Host: 127.0.0.1:8795" \
  -H "Mcp-Session-Id: <上一步返回的会话 ID>" \
  --data '{"jsonrpc":"2.0","id":2,"method":"tools/list","params":{}}'
```

实测四个工具：

```text
openproof_scan
openproof_task_list
openproof_task_get
openproof_governance_timeline
```

### tools/call

```bash
curl -s -X POST http://127.0.0.1:8795/api/mcp \
  -H "Content-Type: application/json" -H "Host: 127.0.0.1:8795" \
  -H "Mcp-Session-Id: <会话 ID>" \
  --data '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"openproof_scan","arguments":{"subject":"D:/workbuddy工作文档/openproof-connector-delivery/sample-2"}}}'
```

实测该样本返回 `task_id=t-20261215-112605-e0de`、`verdict=SKIPPED`、
`evidence_ids=["ev1-03544128efd17553"]`。`SKIPPED` 是真实裁决，不冒充 PASS。

只读工具调用示例：

```bash
curl -s -X POST http://127.0.0.1:8795/api/mcp \
  -H "Content-Type: application/json" -H "Host: 127.0.0.1:8795" \
  -H "Mcp-Session-Id: <会话 ID>" \
  --data '{"jsonrpc":"2.0","id":4,"method":"tools/call","params":{"name":"openproof_task_get","arguments":{"task_id":"t-20261215-112605-e0de"}}}'
```

实测只读调用自身 `verdict=N/A`，被读取任务 `task_verdict=SKIPPED`，返回真实证据元数据。

### CLI 握手交叉验证

```bash
OPENPROOF_HOME="D:/workbuddy工作文档/openproof-delivery-home" \
PYTHONPATH=".deps;." python -m openproof.cli connector verify \
  --transport streamable_http --port 8795 --json
```

实测：`connected=true`、`protocol_version=2024-11-05`、`health_ok=true`、
四个工具齐全、`demo=false`。

## 5. 在连接器中心查看会话与调用

打开 `http://127.0.0.1:<PORT>/` → 连接器：

- “MCP 会话”表展示会话 ID、客户端名/版本、传输、时间、调用数；本轮截图中可见
  `WorkBuddy guide-1.0` 与另一个测试客户端会话。
- 点“查看调用”按会话过滤；调用表展示工具、裁决、任务、证据数、会话、来源、传输。
- 点真实 `task_id` 打开任务详情，显示 state、verdict、证据 ID/类型/sha256/integrity。
- “下载可移植模板”只生成模板，不改变“验证连接”的状态；模板页有
  “未连接、未验证”提示。

隐私边界：只展示 MCP 握手元数据（客户端名/版本、会话 ID、时间）与工具调用证据，
**不存聊天正文**；`clientInfo` 只取 name/version，不采集对话内容。

## 6. 常见问题

| 现象 | 处理 |
| --- | --- |
| `port_mismatch` / `host_mismatch` | 连接包必须从当前工作台页面生成，POST 的 host/port 必须与实际访问地址一致。 |
| 模板导入后无工具 | 占位符未全部替换，或目标 Python 无法导入 `openproof.runtime.mcpserver`。 |
| verify `connected=false` | 服务未启动、端口错误，或使用了含占位符的模板值；查 `reason`。 |
| 调用表会话为“未标注来源” | 客户端未回传 `Mcp-Session-Id`；不影响调用，只是不归属会话。 |
| 只读工具没有任务链接 | 设计如此：只读调用固定 `verdict=N/A`、`evidence_count=0`，不伪造链接。 |
| 端口不是 8765 | `start.bat` 自动递增；以窗口实际 URL 为准。 |
| 想让局域网访问 | 不支持：服务只绑回环。需要远程时自行加带鉴权的反向代理。 |

本指南不包含 GitHub 建仓、push、tag 或云端上传步骤。
