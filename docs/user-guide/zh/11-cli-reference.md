<!-- lang-nav -->
> **语言：** [English](../en/11-cli-reference.md) | 简体中文

# 11. 命令行参考

本页对应 `0.1.0rc1` 的 `openproof scan --help`。如果某个参数不在这里，
那它就不存在。

> **MCP 客户端：** stdio 工具服务器是独立入口 `python -m openproof.mcp_server`，
> 并非 `openproof` 子命令。线路协议、工具与客户端配置见
> [22-mcp-server.md](22-mcp-server.md)。

## 11.1 命令概要

```text
openproof [--version] [--help] COMMAND ...
openproof scan [path] [options]
```

不带命令的 `openproof` 会打印帮助并退出 `0`。

## 11.2 全局选项

| 选项 | 作用 |
|---|---|
| `-h`, `--help` | 显示帮助并退出 `0` |
| `--version` | 打印 `openproof 0.1.0rc1` 并退出 `0` |

## 11.3 `scan` 位置参数

| 参数 | 默认值 | 说明 |
|---|---|---|
| `path` | `.` | 项目目录。必须存在且是目录，否则退出 `2`。不要求必须是 git 仓库。 |

## 11.4 `scan` 选项

| 选项 | 取值 / 默认值 | 作用 |
|---|---|---|
| `--base BASE` | 无 | 与分支、tag 或 SHA 比较（`git diff BASE...HEAD`）。无法解析的 ref 会记录进报告，改用工作区。以 `-` 开头的 ref 会被拒绝。与 `--since`、`--baseline`、`--since-baseline` 互斥。 |
| `--since SHA` | 无 | PR 模式。用标准库 `subprocess` 执行 `git diff --name-only SHA`，从 git 仓库根扫描，只保留真实文件路径在变更集合中的发现，并可按位置参数的子目录进一步收窄。无变更 → 退出 `0` 且 stderr 输出 `no changed files since SHA`；SHA 无效或不是 git 仓库 → 退出 `2`。与 `--base`、`--baseline`、`--since-baseline` 互斥。 |
| `--format {text,json,pr-comment,explain}` | `text` | 仅影响终端输出。`json` 把报告文档打印到 stdout，门禁信息送到 stderr。`pr-comment` 只把紧凑 Markdown 评论写到 stdout（或 `--comment-output`），门禁信息送到 stderr。`explain` 在 stdout 输出带版本的 JSON 解释文档，门禁信息仍在 stderr。除非给出 `--no-report`，四种模式都写报告文件。 |
| `--output OUTPUT` | `.` | 两个报告文件的目录，相对当前工作目录解析。不存在则创建。若已存在且是文件 → 退出 `2`。 |
| `--comment-output PATH` | 无 | 配合 `--format pr-comment`，把 Markdown 评论写到本地文件（与报告同一套分阶段原子写）而不是 stdout。不调用 GitHub API。若 `PATH` 是已存在目录 → 退出 `2`；写入失败 → 退出 `5`。 |
| `--no-report` | 关闭 | 不写报告文件。此时 `--output` 被忽略。 |
| `--sarif PATH` | 无 | 同时把同一批发现写成 `PATH` 处的 SARIF 2.1.0 JSON 文件（仅本地文件，不上传）。自动创建父目录。即使配合 `--no-report` 也会写入。路径隐私遵循 `--include-path`；干净扫描输出 `results: []`。若 `PATH` 是已存在目录 → 退出 `2`；写入失败退出 `5`。 |
| `--baseline PATH` | 无 | 将本次扫描的真实发现写入带校验和的本地 JSON 快照。每条记录含稳定的 SHA-256 `id`，由规范化规则、安全相对路径、行号、严重度、命中行内容摘要组成。默认不含密钥字面量或绝对路径；`--include-path` 写入绝对文件路径，但 `id` 仍用相对路径。写入失败退出 `5` 且不留半截文件。与 `--since-baseline` 互斥（同时给出 → 退出 `2`），`PATH` 不得是已存在目录（退出 `2`）。 |
| `--since-baseline PATH` | 无 | 扫描前加载并校验 baseline。ID 已在其中的发现会移到 `checks.<name>.metrics.since_baseline_known_findings` 并标为 `status: known`，不进入门禁；只有新增 ID 阻断。已知项仍在 JSON/Markdown 报告中可见，风险按剩余发现重算。干净或无新增扫描退出 `0`。文件缺失、JSON 非法、schema 不支持或校验和不匹配 → 退出 `5` 且不写报告（安全失败）。`PATH` 不得是目录（退出 `2`）。 |
| `--fail-on {none,low,medium,high,critical}` | `critical` | 当任一发现达到或超过该严重度时退出 `1`。`none` 只禁用发现门禁；`ERROR` 仍返回 `4`。 |
| `--fail-on-incomplete` | 关闭 | 当门禁检查为 `SKIPPED` 时也退出 `4`。 |
| `--include-path` | 关闭 | 在报告中保留本地绝对路径（默认脱敏）。 |
| `--no-path` | 关闭 | 已废弃的空操作，为兼容保留。与 `--include-path` 互斥；向 stderr 打印警告。 |

未知选项和非法值会被 argparse 拒绝，退出 `2`。

## 11.5 退出码

| 退出码 | 含义 |
|---|---|
| `0` | 扫描完成，没有内容达到阻断阈值 |
| `1` | 扫描完成，至少一项发现达到阈值 |
| `2` | 用法错误：参数错误、路径缺失、路径不是目录、`--output` 是文件、`--sarif` / `--comment-output` 是目录、baseline 路径是目录、互斥的比较类参数被组合使用、`--since` 不在 git 仓库中，或 `--since SHA` 不是有效 commit |
| `3` | 扫描本身失败（内部错误） |
| `4` | 审计无法确认安全（某项检查 `ERROR`、`FAIL` 但无发现，或配合 `--fail-on-incomplete` 时出现跳过的检查） |
| `5` | 扫描完成但报告（或 SARIF/baseline/PR 评论文件）无法写入；或扫描前 `--since-baseline` 校验失败 |

优先级：`2` → `5`（baseline 校验，扫描前）→ `3` → `5`（写文件）→ `1` → `4` → `0`。

## 11.6 stdout / stderr 契约

| 模式 | stdout | stderr |
|---|---|---|
| `text` | 进度表、报告路径、门禁结论 | 警告、错误、报告写入失败 |
| `json` | **一个** JSON 文档，别无他物 | 门禁行、警告、错误 |
| `pr-comment` | 只有 Markdown 评论（默认 stdout；`--comment-output` 时为空） | `no changed files` 提示、门禁行、警告、错误 |

这意味着 `openproof scan . --format json --no-report | jq .` 始终能解析，
即使退出码是 `1`、`4` 或 `5`。

## 11.7 例子

```bash
openproof --version
openproof scan
openproof scan .
openproof scan /path/to/project --output ./reports
openproof scan . --base main --fail-on high
openproof scan . --fail-on high --fail-on-incomplete
openproof scan . --format json --no-report
openproof scan . --no-report
openproof scan . --include-path
openproof scan . --sarif reports/openproof.sarif
openproof scan . --no-report --sarif reports/openproof.sarif
openproof scan . --baseline openproof-baseline.json
openproof scan . --since-baseline openproof-baseline.json
openproof scan . --since "$BASE_SHA" --fail-on high
openproof scan . --since "$BASE_SHA" --format pr-comment --no-report
openproof scan . --since "$BASE_SHA" --format pr-comment \
  --comment-output pr-comment.md --no-report
```

典型两步用法：

```bash
openproof scan . --baseline openproof-baseline.json
openproof scan . --since-baseline openproof-baseline.json
```

`--since SHA`、`--base BASE`、`--baseline PATH` 与 `--since-baseline PATH` 互斥：它们
回答的都是"和什么比较"。PR 评论渲染与子目录安全性说明见
[16-pr-mode.md](16-pr-mode.md)。

## 11.8 作为库使用

如果你想嵌入 OpenProof，这些部件都可以导入：

```python
from openproof.scanner import run_scan
from openproof.report_generator import write_reports, write_sarif
from openproof.exit_codes import evaluate

result = run_scan(".")                     # ScanResult，不向 stdout 做 I/O
write_reports(result, "reports")           # 路径隐私默认开启
write_sarif(result, "reports/openproof.sarif")  # 同样的隐私契约
decision = evaluate(result, fail_on="high")
print(decision.code, decision.reason)
```

`write_reports` 会就地对你传入的对象做脱敏（历史行为）。
`evaluate` 从不修改结果，也不会向 JSON schema 添加任何内容。

## 11.9 Agent 验证钩子命令（`install-hook` / `hook`）

```text
openproof install-hook [--repo DIR] [--uninstall] [--fail-on LEVEL]
openproof hook [--repo DIR] [--fail-on LEVEL]
```

| 选项 | 值 / 默认 | 含义 |
|---|---|---|
| `--repo` | `.` | git 工作树所在目录。两条命令都必须显式调用；扫描不会触发它们。 |
| `--uninstall` | 关闭（仅 `install-hook`） | 仅在钩子含 OpenProof 标记时删除。删除外来钩子会被拒绝，退出 `2`。 |
| `--fail-on` | `critical` | 钩子拦截提交的严重度阈值；`none` 关闭发现门禁。 |

`install-hook` 只在 `<git hooks dir>/pre-commit` 不存在时写入。幂等：重复安装只提示
"already installed"，不写文件。它从不执行 add/commit/push。`hook` 是供 git 调用的入口：
直接复用 `scan . --since HEAD --format pr-comment --no-report`（仓库尚无 `HEAD` 时扫描
整棵树），因此发现、脱敏和退出码与 PR 模式完全一致。命中阈值退出 `1`，git 拒绝提交；
干净改动退出 `0`；仓库状态错误退出 `2`。钩子不写报告文件、不上传。见
[17-agent-hook.md](17-agent-hook.md)。

## 11.10 结果可解释性（`--format explain`）

```text
openproof scan [PATH] --format explain --no-report [--fail-on LEVEL]
                 [--since SHA] [--since-baseline PATH]
```

`explain` 是新增的输出格式，不改变 `text`、`json`、`pr-comment` 输出、JSON 报告
schema 或任何退出码。stdout 是带版本的 JSON 文档（`schema: openproof.explain/1.0`），
stderr 与 `--format json` 一样只保留一行 `gate: ALLOW|BLOCK ... (exit N)`。

| 顶层字段 | 含义 |
|---|---|
| `schema`、`source_schema_version`、`tool`、`tool_version`、`scan_time` | 本次底层扫描的来源信息。 |
| `gate` | `evaluate` 给出的真实退出码、标签、阈值、原因、阻断发现数与最高严重度。 |
| `scope` | `since`、`since_baseline_active`，以及恒为 `false` 的 `include_path`。 |
| `summary` | 按严重度与检查项统计的发现数、真实检查状态、未完成的检查。 |
| `findings[]` | 每条真实发现一段解释，按严重度、检查项/规则排序。 |
| `notes` | baseline 状态与警告、未完成检查提示、已应用的范围参数。 |

`findings[]` 每条含 `rule`（id、工具、category、来源）、`severity`（level、rank、
basis、confidence、`blocks_gate_at_current_threshold`）、`message`、脱敏后的
`evidence`、`location`（file / line / `has_position` / 说明）、`verification`
（核验步骤与重跑命令）、`suppression`（`baseline` 与 `--since` 的适用性、状态与用法）。

`severity.basis` 始终指向真实来源：内置规则声明、gitleaks 对齐表、静态分析器对
工具消息的判定、依赖工具的公告数据，或测试运行器记录的失败。绝不编造严重度、
修复建议或文件位置。工具未同时记录文件与行号、或路径已脱敏时，
`location.has_position` 为 `false`。baseline 只适用于 `secrets` 发现；`--since`
只把门禁收窄到变更文件，不会抑制范围内的发现。解释层会再次脱敏路径与密钥形状
文本，即使设置了 `--include-path` 也一样。不上传任何内容。见
[18-explainability.md](18-explainability.md)。

### 内置凭证规则 id（无新增参数）

内置 `secrets` 检测器是增量式的：还能报告 `.env`、YAML/JSON/TOML/INI/properties 配置、
CI 变量文件以及常见语言硬编码赋值中的真实凭证。没有新增 CLI 参数——这些规则作为普通
`scan`、`batch` 或 `hook` 的一部分运行。可作为 `rule.category` / SARIF `ruleId` 出现的 token 规则：
`stripe_live_key`、`anthropic_api_key`、`npm_access_token`、`gitlab_pat`、
`sendgrid_api_key`、`google_oauth_token`。启发式赋值规则（一律 `MEDIUM/possible`）：
`config_credential_assignment`、`code_hardcoded_secret`。它们在 `explain` 中的严重度依据会标明
`built-in multi-language rule '<id>'`。placeholder / 示例值与测试夹具不会升级为高置信，
所有证据均经脱敏。退出码、schema 与既有规则结果不变。见
[21-multi-language-rules.md](21-multi-language-rules.md)。

## 11.11 批量扫描（`batch`）

```text
openproof batch [PATH ...] [--targets 清单] [--workers N] [--timeout 秒]
                [--format {text,json,explain,sarif}] [--output 路径]
                [--fail-on 等级] [--fail-on-incomplete] [--no-baseline]
```

`batch` 是独立入口，单仓 `scan` 路径完全不变。目标只来自显式位置参数或 UTF-8
`--targets` 清单（每行一个路径，`#` 为注释，相对路径相对清单位置解析）。
不自动发现、不做 glob、不访问网络。

| 选项 | 默认值 | 含义 |
|---|---|---|
| `PATH ...` | — | 显式的本地项目路径（可重复）。 |
| `--targets 清单` | — | 本地路径清单；与位置参数合并后去重。 |
| `--workers N` | `4` | 并发目标数，限制在 `1..8`；`>8` 为用法错误（`2`）。 |
| `--timeout 秒` | `300` | 单目标等待预算；超时记为 `error`，绝不静默 PASS。 |
| `--format` | `text` | `text`、`json`（`openproof.batch/1.0`）、`explain`（每目标解释视图）、`sarif`（每个成功目标一个 run，另附批次汇总属性）。 |
| `--output 路径` | — | 另写一份汇总到本地文本文件；不上传、不写二进制。 |
| `--fail-on 等级` | `critical` | 与 `scan` 相同阈值，逐目标应用。 |
| `--fail-on-incomplete` | 关闭 | 将目标内被跳过的检查视为不完整。 |
| `--no-baseline` | 关闭 | 所有目标忽略项目本地 baseline。 |

每个目标隔离运行真实的 `scan` 引擎。无效路径、权限错误或超时会记录为带
`error_type`（`invalid-path`、`scan-failed`、`timeout`）与脱敏消息的结果，
其他目标照常完成。结果确定：`--workers 1` 与 `--workers N` 产生相同顺序和文档。
每条发现都带目标 `id`、脱敏 `label` 与单向 `fingerprint`；stdout/stderr 与汇总文件
都不会出现绝对路径或密钥字面量。

批次级退出码：`0` 全部干净、`1` 至少一个命中、`4` 目标不完整/出错、`3` 扫描失败、
`2` 用法错误（workers、清单或 timeout 非法）。命中优先于不完整。见
[19-batch-scanning.md](19-batch-scanning.md)。

## 11.12 本地历史（`history`）

`history` 是显式启用的。`scan` 与 `batch` 从不调用它，它们的文件、schema 与退出码
完全不变。输入必须是真实的 OpenProof JSON 文档（单仓报告、`openproof.batch/1.0`
或 `openproof.explain/1.0`）。

```text
openproof history record --from 文件 [--from 文件 ...] [--dir 目录]
                         [--fail-on 等级] [--fail-on-incomplete]
openproof history aggregate [--dir 目录] [--top N] [--output 文件]
openproof history clear --dir 目录 --yes
```

| 命令 | 行为 |
|---|---|
| `record` | 每个扫描目标追加一条脱敏记录；`--from` 可重复。单仓报告用 `--fail-on` 推导门禁（batch/explain 自带门禁）。记录先暂存再原子替换，以 JSONL 落盘。 |
| `aggregate` | 对记录文件的纯函数。输出 `openproof.trends/1.0`：`timeline`、`severity_distribution`、`rules_top`、`targets`、`source_count`、`skipped_records`、`notes`。不含生成时间戳：相同历史产生相同字节。损坏或外来记录跳过并计数。 |
| `clear` | 删除本地记录文件，必须给 `--yes`；没有交互式提问。 |

默认历史目录是当前目录下的 `.workbench/history`。不落盘绝对路径、密钥字面量或
原始发现文本；不上传、不调用网络。单仓报告的门禁由 `--fail-on`（默认 `critical`）
与真实检查状态推导，报告本身不变。批量错误目标记录门禁 `4 / INCOMPLETE`。见
[20-history-trends.md](20-history-trends.md)。

下一步：[CI/CD 集成](12-ci-cd.md)。
