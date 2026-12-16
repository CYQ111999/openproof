# A 类外部工具接入指南（独立 venv + 子进程隔离）

本指南说明本仓库隔离接入的外部工具（§1–§5：Docling / MarkItDown / DuckDB；§6：Playwright / Semgrep / 两个 MCP）的安装、启用、卸载与离线回退。
所有工具均为**独立 venv + 子进程 CLI**调用：工具本体只在 venv 内或子进程中运行，绝不进入内核依赖。
`pyproject.toml` 的 `dependencies=[]`、`web/package.json` 均不因此改变。

> 路径为生成机（Windows + Git Bash）实测参照；**换机时替换** `OPENPROOF_EXTERNAL_TOOLS_ROOT` 指向本机 venv 根目录。
> 任一工具缺失或不可 import 时，`health()` 返回 `healthy=false`，相关真实测试记为 `SKIPPED` 并附真实原因——**不冒充能力可用、不造假 PASS**。

## 1. 路径约定（全部落 D 盘）

| 项 | 生成机实测路径 | 说明 |
|---|---|---|
| venv 根目录 | `D:/workbuddy工作文档/openproof-venvs` | 三工具各一子目录 |
| Docling venv | `D:/workbuddy工作文档/openproof-venvs/docling` | 文档解析 |
| MarkItDown venv | `D:/workbuddy工作文档/openproof-venvs/markitdown` | 多格式→Markdown |
| DuckDB venv | `D:/workbuddy工作文档/openproof-venvs/duckdb` | CSV/Parquet/SQL 查询 |
| pip 缓存 | `D:/workbuddy工作文档/_pip_cache` | `PIP_CACHE_DIR` 指向此处 |
| 覆盖变量 | `OPENPROOF_EXTERNAL_TOOLS_ROOT` | 改指向别的 venv 根目录即可换机 |

## 2. 安装

每个工具独立 venv，pip 缓存全部落 D 盘。安装前先打印路径确认：

```bash
BASE="D:/workbuddy工作文档/openproof-venvs"
CACHE="D:/workbuddy工作文档/_pip_cache"
mkdir -p "$BASE" "$CACHE"
python -m venv "$BASE/<tool>"            # <tool> = docling | markitdown | duckdb
"$BASE/<tool>/Scripts/python.exe" -m pip install --cache-dir "$CACHE" <package>
```

`<package>` 对应：`docling==2.68.0`、`markitdown==0.1.10`、`duckdb==1.5.4`。

- Docling 依赖树较大（含 torch 等）；本机网络受限时可用 `--no-deps` 装本体后按 `health()` 提示逐个补轻量依赖。
- 换机若网络通畅，直接 `pip install <package>` 一次装齐即可。
- 所有下载/缓存经 `PIP_CACHE_DIR` 落 D 盘；如安装器试图写入 C 盘，立即停止并报告。

## 3. 启用

适配器在 `openproof/runtime/external_tools.py`，复用现有 `CapabilityAdapter` 契约与 `adapter.invoke` 子进程 transport，
无需改内核。`materialize()` 会写出 `openproof.module.json` + `wrapper.py`，registry 通过既有 `discover()` 自动发现。

```python
from openproof.runtime.external_tools import external_adapters, health_external

health_external()          # [{"adapter_id": ..., "healthy": True/False, "detail": ...}, ...]
```

子进程调用链（由 manifest 声明）：

```
{runtime.executable}  {module.dir}/wrapper.py  {subject}  {run_dir}
```

`runtime.executable` 指向 venv 内 python；wrapper 用该解释器 import 工具本体，产出
`openproof-adapter/1` envelope（PASS 带真实产物，失败带真实 ERROR，绝不假 PASS）。

## 4. 卸载

直接删除对应 venv 子目录即可，内核与前端不受影响：

```bash
rm -rf "D:/workbuddy工作文档/openproof-venvs/<tool>"
```

卸载后 `health()` 对该工具返回 `healthy=false`，真实测试自动 `SKIPPED`。可选清理 pip 缓存：
`rm -rf "D:/workbuddy工作文档/_pip_cache"`（仅当确认不需要离线复用时）。

## 5. 离线回退与失败语义

- **离线回退**：pip 缓存保留在 D 盘，断网时 `pip install --cache-dir "$CACHE" <package>` 可命中缓存离线重装。
- **失败不冒充**：工具未安装 / import 失败 → `health().healthy=false` → 真实测试 `SKIPPED`（附真实 `detail`）；
  工具存在但执行失败 → wrapper 返回 status=ERROR + 真实错误串，子进程 exit≠0，测试断言 ERROR，不判 PASS。
- **零内核依赖**：三工具不写入 `pyproject.toml` / `web/package.json`，不 import 进内核；仅子进程隔离调用。

## 6. 第二批：Playwright / Semgrep / 两个 MCP（同一 seam）

四工具共用首批的 `_VenvToolAdapter` + wrapper 字符串 + manifest + `adapter_mod.invoke` subprocess transport，无第二套机制。

| 工具 | venv / 运行时（生成机实测，换机替换） | 安装命令 | 子进程调用 |
|---|---|---|---|
| Playwright | venv `D:/workbuddy工作文档/openproof-venvs/playwright`；node 包 `D:/workbuddy工作文档/_node_modules/node_modules/playwright`；Chrome `D:/workbuddy工作文档/_browsers/chromium-1255/chrome-win64/chrome.exe` | 复用已装 node playwright（本机已验证真实渲染）；须设 `PLAYWRIGHT_BROWSERS_PATH=D:/workbuddy工作文档/_playwright_browsers` 时才下载浏览器，本方案用 `OPENPROOF_CHROMIUM` 指向现成 Chrome，**不下载 ~150MB 浏览器** | wrapper 写 `run_dir/render.js`，`node render.js <NODE_PLAYWRIGHT> <chrome> <subject>` → 真实 title/文本 → `page.json` |
| Semgrep | venv `D:/workbuddy工作文档/openproof-venvs/semgrep`（已装 1.189.0） | `pip install --cache-dir D:/workbuddy工作文档/_pip_cache --retries 5 --timeout 120 semgrep`，设 `TMPDIR/TEMP/TMP=D:/workbuddy工作文档/_tmp` 与 `PIP_CACHE_DIR` 落 D 盘（wheel ~62MB；2026-12-16 重试 8m18s 装成） | `<venv>/Scripts/python.exe wrapper.py <subject> <run_dir>`：wrapper 写 `run_dir/rule.yml`（rule id `openproof.demo-eval`，`pattern: eval(...)`）→ `<venv>/Scripts/semgrep.exe scan --config <run_dir>/rule.yml --json --quiet --metrics=off <subject>` → `findings.json`（`python -m semgrep` 自 1.38.0 弃用并向 stdout 打提示污染 JSON，故用 `semgrep.exe`） |
| Playwright MCP | venv `D:/workbuddy工作文档/openproof-venvs/playwright-mcp`；CLI `D:/workbuddy工作文档/openproof-venvs/playwright-mcp/node_modules/@playwright/mcp/cli.js` | `npm install --prefix <venv> --cache D:/workbuddy工作文档/_npm_cache @playwright/mcp`（npm cache 落 D 盘） | wrapper 内 `node <CLI> --headless` 子进程 → JSON-RPC `initialize` + `tools/list` 只读握手 → `mcp_session.json` |
| Chrome DevTools MCP | venv `D:/workbuddy工作文档/openproof-venvs/chrome-devtools-mcp`；CLI `D:/workbuddy工作文档/openproof-venvs/chrome-devtools-mcp/node_modules/chrome-devtools-mcp/out/Default/gen/src/bin/chrome-devtools-mcp.js` | `npm install --prefix <venv> --cache D:/workbuddy工作文档/_npm_cache chrome-devtools-mcp`；需本机 Chrome（`OPENPROOF_CHROMIUM`） | wrapper 内 `node <CLI> --headless` 子进程（设 `CHROME_PATH`）→ 同上握手 → `mcp_session.json` |

> Chrome DevTools MCP 的 CLI 入口路径**随版本变化**（1.16.0 实测为 `out/Default/gen/src/bin/chrome-devtools-mcp.js`，与 `CHROME_DEVTOOLS_MCP_CLI` 常量一致）；
> 换版本时查 `node_modules/chrome-devtools-mcp/package.json` 的 `bin` 字段，或 `node <pkg>/dist/...`，并同步 `CHROME_DEVTOOLS_MCP_CLI` 常量 / `OPENPROOF_MCP_CLI` 覆盖变量。

**换机替换**：`OPENPROOF_EXTERNAL_TOOLS_ROOT`（venv 根）、`OPENPROOF_NODE_MODULES`（node playwright）、
`OPENPROOF_CHROMIUM`（浏览器）、`OPENPROOF_MCP_CLI`（MCP cli.js）均可覆盖生成机路径。
`PLAYWRIGHT_BROWSERS_PATH` 固定落 D 盘，禁止浏览器默认装到 C 盘 `AppData`。

**失败语义**：工具未装 / CLI 缺失 / Chrome 缺失 → `health().healthy=false` → 真实测试 `SKIPPED` + 真实 detail；
握手超时 / 扫描失败 / 渲染失败 → wrapper 返回 status=ERROR + 真实错误，exit≠0，绝不假 PASS / 假 MCP 会话。
