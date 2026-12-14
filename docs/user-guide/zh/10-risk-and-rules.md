<!-- lang-nav -->
> **语言：** [English](../en/10-risk-and-rules.md) | 简体中文

# 10. 风险等级与规则

评级是确定性的。没有权重、没有分数，也没有隐藏模型。下面的每条规则都在
`openproof/risk_engine.py` 和 `openproof/exit_codes.py` 中实现。

## 10.1 检查状态

| 状态 | 含义 | 计入已执行 | 计为通过 |
|---|---|---|---|
| `PASS` | 工具运行了，什么都没发现 | 是 | 是 |
| `WARNING` | 工具运行了，发现低/中等问题 | 是 | 否 |
| `FAIL` | 工具运行了，发现高/严重问题 | 是 | 否 |
| `SKIPPED` | 工具不可用 / 不适用 | 否 | **否** |
| `ERROR` | 工具崩溃、超时、输出无法解析 | 否 | **否** |

## 10.2 五个维度

| 维度 | 来源检查 | 规则 |
|---|---|---|
| 安全风险（Security Risk） | `secrets` | `SKIPPED`/`ERROR` → `UNKNOWN`；`PASS` → `LOW`；否则取发现的最高严重度 |
| 代码质量（Code Quality） | `static` | 同上 |
| 依赖风险（Dependency Risk） | `dependencies` | 同上 |
| 测试结果（Test Results） | `tests` | 同上 |
| 检查覆盖率（Check Coverage） | 计算得出 | ≥75% → `LOW`；≥50% → `MEDIUM`；>0% → `HIGH`；0% → `UNKNOWN` |

严重度 → 等级：`CRITICAL`→`CRITICAL`，`HIGH`→`HIGH`，`MEDIUM`→`MEDIUM`，
`LOW`/`INFO`→`LOW`。没有发现的 `FAIL`/`WARNING` 默认取 `MEDIUM`。

## 10.3 整体等级

```text
overall = worst(dimension levels)      CRITICAL > HIGH > MEDIUM > LOW > UNKNOWN
```

然后有一条保护规则：

> 如果整体为 `HIGH` 或 `MEDIUM`，**且**覆盖率 < 50%，**且**没有任何具体发现，
> 则整体变为 `UNKNOWN`。

理由：当大多数检查没有执行时，工具既没有证据给出肯定结论，也没有证据给出
否定结论。它不得打印一个让人安心的 `LOW`。

值得知道的后果：

- `CRITICAL` 发现会强制整体至少为 `HIGH`；别处结果再好也不会抵消它。
- 在一台裸机上扫描的项目通常以 `UNKNOWN` 结束，而不是 `LOW`。
- `UNKNOWN` 既不是发现也不是通过。它表示"证据不足"。

## 10.4 覆盖率

```text
coverage = 已执行的门禁检查 / 4
门禁检查 = secrets, static, dependencies, tests
```

Git 改动分析是**上下文**，不是门禁，所以不计入其中。
处于 `ERROR` 的检查不算已执行——它无法给出答复。

## 10.5 内置密钥规则

未安装 `gitleaks` 时使用。它们都是对范围内文件的正则匹配。

| 规则 | 严重度 | 置信度 | 匹配内容 |
|---|---|---|---|
| `aws_access_key` | `CRITICAL` | high | `AKIA…` / `ASIA…` + 16 个字符 |
| `github_token` | `CRITICAL` | high | `ghp_`、`gho_`、`ghu_`、`ghs_`、`ghr_` + 36 个字符 |
| `private_key_block` | `CRITICAL` | high | `-----BEGIN … PRIVATE KEY-----` |
| `db_connection_uri` | `CRITICAL` | high | `postgres://user:pass@host`、mysql、mongodb、redis、amqp |
| `slack_token` | `HIGH` | high | `xoxb-`、`xoxa-`、`xoxp-`、`xoxr-`、`xoxs-` |
| `openai_api_key` | `HIGH` | high | `sk-` + 20 个字符 |
| `google_api_key` | `HIGH` | high | `AIza` + 35 个字符 |
| `jwt_token` | `MEDIUM` | possible | 三段 base64url（`eyJ…`） |
| `generic_secret_assignment` | `MEDIUM` | possible | `password = "…"`、`api_key: "…"` 等（带引号，≥8 字符） |
| `dotenv_credential` | `MEDIUM` | possible | 凭据文件中的 `KEY=value`，名称看起来像密钥，值 ≥12 字符 |

占位符处理：如果某行含有 `example`、`sample`、`placeholder`、`your_`、
`<…>`、`${`、`xxx`、`dummy` 或 `test_key`，启发式规则要么被丢弃
（`generic_secret_assignment`），要么降级为 `possible`（`CRITICAL` → `HIGH`）。
这避免了在文档示例上失败，代价是恰好挨着 "example" 一词的真实密钥可能被降级。

安装 `gitleaks` 后，它的规则 ID 被映射：已知凭据规则
（`aws-access-token`、`github-pat`、`private-key`、`openai-api-key`、
`anthropic-api-key`、`stripe-access-token`、`gcp-service-account`、
`database-connection-string`、`slack-webhook-url` 等）→ `CRITICAL`；`jwt` →
`MEDIUM`；其他未知规则 → `HIGH`。gitleaks 自身不报告严重度。

## 10.6 其他检查如何分配严重度

| 来源 | 严重度 |
|---|---|
| `ruff` / `bandit` / `go vet` / `eslint` 消息含 "error" | `HIGH` |
| ……含 "warning" | `MEDIUM` |
| ……其他 | `MEDIUM`（默认） |
| 测试失败行 | `HIGH` |
| `pip-audit` 公告 | `HIGH`（其 JSON 不含 CVSS） |
| `npm audit` 公告 | 其自身的 `critical`/`high`/`moderate`/`low` |
| `osv-scanner` 公告 | 其 `database_specific.severity`，默认 `MEDIUM` |

静态分析的严重度是一种**关键词启发式**，而不是逐规则映射。ruff 的样式警告和
bandit 的安全问题都可能落到 `MEDIUM`。请阅读发现本身，不要只看标签。

## 10.7 风险等级 vs. 退出码

二者刻意由不同输入计算：

| 退出码 | 输入 |
|---|---|
| `1` | 最差的**发现严重度** ≥ `--fail-on`（默认 `CRITICAL`） |
| `4` | 某项门禁检查为 `ERROR`、`FAIL` 但没有发现，或（`--fail-on-incomplete`）门禁检查被 `SKIPPED` |
| `0` | 其他一切情况 |

`risk.overall` **不**用于门禁：仅由低覆盖率导致的 `HIGH` 整体不应让构建失败。
反过来，`CRITICAL` 发现总意味着整体至少为 `HIGH`，所以两者在危险方向上
从不会不一致。

## 10.8 调整

使用 `--fail-on`（见 [11-cli-reference.md](11-cli-reference.md)）：

```bash
openproof scan . --fail-on high
openproof scan . --fail-on none
```

除非你正在修改 OpenProof 本身，否则**不要**通过编辑规则表来调整——
那样报告就不再与文档所述一致。

下一步：[CLI 参考](11-cli-reference.md)。
