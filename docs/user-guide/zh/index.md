<!-- lang-nav -->
> **语言：** [English](../en/index.md) | 简体中文

# OpenProof 用户指南

本指南面向从未见过 OpenProof 的读者。它只假设你能运行 `python`，部分页面
还会用到 `git`，此外不需要其他知识。

本页所有命令都对照过 `0.1.0rc1` 的真实 CLI（`openproof scan --help`）
逐一核对。如果某个参数没有出现在[11-cli-reference.md](11-cli-reference.md)
中，那它就不存在。

> 本页内容由英文版完整翻译而来；如两份文字出现分歧，以英文版为准。

## 阅读顺序

| # | 页面 | 何时阅读 |
|---|---|---|
| 1 | [安装](01-installation.md) | 你还没有安装 OpenProof |
| 2 | [第一次扫描](02-first-scan.md) | 首次运行，以及如何读懂那五行输出 |
| 3 | [Git diff 扫描](03-git-diff.md) | 你只想检查改动过的部分 |
| 4 | [非 Git 项目](04-non-git-projects.md) | 普通文件夹、导出的压缩包、没有仓库的场景 |
| 5 | [Python 项目](05-python-projects.md) | ruff / bandit / pip-audit / pytest 配置 |
| 6 | [Node.js 项目](06-nodejs-projects.md) | npm audit、eslint、`npm test` |
| 7 | [Go 项目](07-go-projects.md) | `go vet`、`go test`、osv-scanner |
| 8 | [外部工具](08-external-tools.md) | 你想提高检查覆盖率 |
| 9 | [读懂报告](09-reports.md) | Markdown/JSON 字段、自动化 |
| 10 | [风险与规则](10-risk-and-rules.md) | 风险等级究竟意味着什么 |
| 11 | [CLI 参考](11-cli-reference.md) | 每个参数、默认值和退出码 |
| 12 | [CI/CD 集成](12-ci-cd.md) | GitHub Actions / 任意流水线 |
| 13 | [隐私与安全](13-privacy.md) | 哪些信息被脱敏，哪些没有 |
| 14 | [故障排查](14-troubleshooting.md) | 出现 SKIPPED、ERROR 或异常退出时 |
| 15 | [项目本地 Baseline](15-baseline.md) | 你的仓库测试里含有已知的假密钥 |
| 16 | [PR 模式](16-pr-mode.md) | 需要使用 `--since` 与紧凑 PR 评论 |
| 17 | [Agent 验证钩子](17-agent-hook.md) | 希望变更文件命中风险时拒绝提交 |
| 18 | [结果可解释性](18-explainability.md) | 需要知道 finding 为何命中、如何核验与抑制 |
| 19 | [批量扫描](19-batch-scanning.md) | 需要一次隔离、确定性地扫描多个本地项目 |
| 20 | [本地历史与趋势](20-history-trends.md) | 需要由真实扫描输出构建、且不上传的本地趋势视图 |
| 21 | [多语言与配置规则](21-multi-language-rules.md) | 需要在 .env、YAML/JSON/TOML、CI 变量或硬编码赋值中检出凭证，且不引入新误报 |
| 22 | [MCP 服务器（stdio）](22-mcp-server.md) | AI 客户端（WorkBuddy、Claude、Cursor）需通过标准 MCP 调用 scan/explain/batch/history/SARIF |

## 30 秒上手

```bash
python -m pip install openproof-0.1.0rc1-py3-none-any.whl
cd your-project
openproof scan . --output reports
```

打开 `reports/openproof-report.md`。退出码告诉流水线发生了什么：
`0` 通过、`1` 命中阻断项、`2` 用法错误、`3` 扫描失败、
`4` 无法确认安全、`5` 报告写入失败。

## OpenProof 不会做的事

- 它不会告诉你代码是安全的。它只报告运行了什么、发现了什么。
- 它不会替你安装分析器。缺失的工具会变成 `SKIPPED`。
- 它不会修改、暂存、提交或推送你的代码。
- 它不会上传任何东西。没有遥测，也没有付费 API。

## 一句话核心

`SKIPPED` 和 `ERROR` 都不算通过，也不会被其他正常项抵消。
