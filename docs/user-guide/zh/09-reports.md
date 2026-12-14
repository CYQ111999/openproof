<!-- lang-nav -->
> **语言：** [English](../en/09-reports.md) | 简体中文

# 9. 读懂报告

每次运行都会向 `--output` 目录写入两个文件：

```text
openproof-report.md      人类可读，13 个编号章节
openproof-report.json    同样的数据，带版本化 schema，供自动化使用
```

两者都在退出码判定**之前**写入，因此非零退出码绝不会让你丢失证据。
如果两者都无法写入，进程退出 `5` 并提示 `reports NOT written`。

## 9.1 Markdown 报告

| 章节 | 内容 |
|---|---|
| 1. 项目信息 | 脱敏后的路径、工具版本、schema 版本、分支 |
| 2. 扫描时间 | UTC 时间戳 |
| 3. Git 改动概览 | 改动文件、`+`/`-` 行数、排除的二进制/超大文件、回退注记、文件表格 |
| 4. 工具与版本 | 找到的每个工具、其版本、使用的命令 |
| 5. 密钥检测 | 状态、摘要、含**脱敏**证据的发现表 |
| 6. 静态分析 | 每个工具的摘要和发现 |
| 7. 依赖漏洞 | 审计器、清单、公告 |
| 8. 自动化测试 | 命令、退出码、通过/失败计数、失败行 |
| 9. 风险评估 | 整体等级，以及每个维度的理由 |
| 10. 检查覆盖率 | 已执行 / 总数，哪些没有运行 |
| 11. 问题与位置 | 扁平列表 `severity [check] file:line — message` |
| 12. 修复建议 | 具体的下一步动作，包括"安装 X" |
| 13. 未完成的检查及原因 | 每个 `SKIPPED`/`ERROR` 及其确切原因 |

当结论看起来奇怪时，该读的是第 13 节：它用工具自己的话解释某项检查为什么
没有运行。

## 9.2 JSON 报告

顶层键（稳定）：

```text
schema_version  "1.0"
tool            "openproof"
tool_version    "0.1.0rc1"
project_path    默认为 "<redacted-project-path>"
scan_time       ISO-8601 UTC
git             { is_repo, repo_root, branch, base, files[], excluded_*, note }
checks          { git_changes, secrets, static, dependencies, tests }
risk            { overall, dimensions[], coverage_percent, executed, total,
                  skipped_keys[], rationale }
recommendations string[]
```

`checks` 的每一项：

```json
{
  "key": "secrets",
  "title": "Secret Detection",
  "status": "FAIL",
  "tool": { "name": "openproof-builtin-regex", "version": "1.0",
            "available": true, "command": "built-in",
            "note": "gitleaks not installed; using conservative built-in patterns" },
  "summary": "1 potential secret(s) in 1 scanned file(s) (1 high/critical, 0 medium/low)",
  "detail": "",
  "findings": [
    { "tool": "openproof-builtin-regex", "category": "aws_access_key",
      "severity": "CRITICAL", "message": "AWS access key id (pattern: aws_access_key)",
      "file": "app.py", "line": 1, "evidence": "AKIA…UV (len=20)",
      "confidence": "high" }
  ],
  "duration_ms": 5,
  "metrics": { "files_scanned": 1, "findings": 1 }
}
```

`status` 取值为 `PASS`、`WARNING`、`FAIL`、`SKIPPED`、`ERROR` 之一。
`severity` 取值为 `CRITICAL`、`HIGH`、`MEDIUM`、`LOW`、`INFO` 之一。
字段名和类型是契约的一部分——见 [`../../schema.md`](../../schema.md)。

## 9.3 查询 JSON

不依赖 `jq`（只用 Python）：

```bash
python -c "import json; d=json.load(open('reports/openproof-report.json', encoding='utf-8')); print(d['risk']['overall']); print(d['risk']['coverage_percent'])"
```

列出发现：

```bash
python -c "import json; d=json.load(open('reports/openproof-report.json', encoding='utf-8')); [print(f['severity'], f['file'], f['line'], f['message']) for c in d['checks'].values() for f in c['findings']]"
```

使用 `jq`：

```bash
jq -r '.risk.overall' reports/openproof-report.json
jq -r '.checks | to_entries[] | "\(.key)=\(.value.status)"' reports/openproof-report.json
jq -r '[.checks[].findings[]] | length' reports/openproof-report.json
```

## 9.4 文件如何写入

两份内容都在内存中渲染，暂存到**目标目录**里的临时文件，flush 并 `fsync`
后，用 `os.replace` 移到正式文件名上：

- 读者永远不会看到写了一半的报告：每个文件要么是完整的旧版本，要么是完整的新版本。
- 如果暂存失败（只读目录、磁盘满、权限被拒绝），**两个**文件都不动。
- 如果第二个文件无法替换，第一个会回滚。
- 临时文件名为 `.openproof-tmp-*.tmp`，在所有路径上（包括失败时）都会被删除。
- 只会写入上面两个文件名。目录里没有其他内容被读取、移动或删除。

**不保证：两个文件不是一个原子操作。** 两次 `os.replace` 之间发生崩溃，
可能留下一个新报告和一份旧报告。回滚是补偿动作，不是事务。如果你的自动化
无法容忍这一点：

- 比较 JSON 里的 `scan_time` 与 Markdown 头部的时间戳；或
- 把退出 `5` 视为"这一对可能不完整"。

## 9.5 失败行为

| 情形 | 退出码 | 终端 |
|---|---|---|
| 两个都写入 | `0`/`1`/`4` | `Report generated:` 带相对路径 |
| 暂存失败（只读目录、磁盘满） | `5` | stderr 上 `error: reports NOT written: …` |
| 第二个文件无法替换 | `5` | 同上，外加 `already written before the failure:` |
| `--output` 是文件 | `2` | `error: output path is not a directory` |
| `--no-report` | `0`/`1`/`4` | 没有 `Report generated:` 行 |

错误文本只包含 **errno 和系统消息**——不含绝对路径——因此粘贴的终端记录
仍能保持路径隐私。

## 9.6 保留旧报告

OpenProof 会覆盖输出目录里的两个文件名。要保留历史，请为每次运行使用
带日期的目录：

```bash
openproof scan . --output "reports/$(date +%Y-%m-%dT%H-%M-%S)"
```

下一步：[风险与规则](10-risk-and-rules.md)。
