<!-- lang-nav -->
> **语言：** [English](../en/15-baseline.md) | 简体中文

# 15. 项目本地 Baseline（已知的测试密钥）

## 问题

带有自己测试套件的仓库常常含有假凭据。扫描这样的仓库会报告它们。
三种"修复"方式都不安全：

- 全局忽略 `tests/` 或 `fixtures/`——提交在那里的真实 key 也会一起消失；
- 把假值硬编码进 OpenProof——每个用户都会继承这个例外；
- 删除发现——报告就不再能交代它们。

## OpenProof 的做法

项目可以选择在自己的**根目录**放置一个 baseline 文件：
`.openproof-baseline.json`。OpenProof 不自带 baseline；安装的 wheel 里没有。
你的项目必须显式创建它。

```json
{
  "version": 1,
  "entries": [
    {
      "path": "tests/test_secrets_scanner.py",
      "line_sha256": "sha256:<64 lowercase hex chars>",
      "reason": "AWS documentation example key used as a deliberate scanner test input",
      "rule": "aws_access_key"
    }
  ]
}
```

字段：

| 字段 | 必需 | 含义 |
|---|---|---|
| `version` | 是 | 必须是 `1` |
| `entries[].path` | 是 | 精确的仓库相对文件路径；Windows 上 `\` 和 `/` 会归一，POSIX 上 `\` 是文件名字面字符（绝不是分隔符） |
| `entries[].line_sha256` | 是 | `sha256:` + **整行源码**的 UTF-8 SHA-256（64 位十六进制） |
| `entries[].reason` | 是 | 为什么这不是真实密钥；会记录进报告 |
| `entries[].rule` | 否 | 规范规则族；设置后发现的规则必须匹配 |

规范规则族包括 `aws_access_key`、`github_token`、`private_key_block`、
`openai_api_key`、`generic_secret_assignment`、`dotenv_credential`、
`db_connection_uri`。gitleaks 规则 ID 会映射到相同的族，因此一条记录对两种
检测器都有效。

## 重复记录：警告 vs. 拒绝

一条记录的匹配条件是 `(path, line_sha256, canonical rule)`。

- **逐字节重复的副本**（匹配条件*和* `reason` 都相同）：带明确警告地忽略。
  它不会改变结果，所以没有歧义。警告会报告忽略了多少条完全相同的副本。
- **冲突的副本**——要么相同匹配条件但 `reason` **不同**，要么相同文件+行
  却用了**不同的 `rule` 值**（包括通配记录与指定规则的记录混用）：
  **整份 baseline 被拒绝**。`baseline_status` 变为 `conflict`，
  `baseline_conflict` 和 `baseline_warning` 指出那两条记录，
  `baseline_entries_loaded` 为 `0`，**没有任何发现被认可**。规则别名会先被
  规范化，因此 `aws-secret-access-key` 和 `aws_secret_access_key` 算同一规则。

冲突时刻意没有"第一条胜出"的裁决：矛盾的配置必须安全地失败（fail closed），
而不是悄悄选一个理由。认可统计计的是**发现数**，不是记录数：三条相同的
重复记录仍然只产生一条认可记录。

## 如何创建一条记录

在报告中找到确切的行（`file` 和 `line`），然后对那一行做哈希：

```bash
python -c "import hashlib,pathlib,sys; p=pathlib.Path(sys.argv[1]); print('sha256:'+hashlib.sha256(p.read_text(encoding='utf-8').splitlines()[int(sys.argv[2])-1].encode()).hexdigest())" tests/test_secrets_scanner.py 12
```

把结果粘贴到 `line_sha256`，并写一条具体的 `reason`。

## 它保证什么——以及不保证什么

**保证：**

- 只有精确的路径 + 精确的行内容（以及可选规则）会被认可。哪怕只改动该行
  一个字符，例外就不再生效。
- 相同的值出现在不同文件或不同行，仍然是发现。
- 格式错误的文件、错误的版本、绝对路径、`..` 片段（包括混合分隔符形式如
  `..\\..\\x`）、错误的摘要或缺失的理由，都**不会**抑制任何东西，只会记录
  警告。不可读的文件也会安全地失败。冲突的重复记录会以
  `baseline_status: conflict` 拒绝整份文件；完全相同的副本只警告。
- 只有 `secrets` 检查受影响。静态分析、依赖和测试发现无法通过 baseline
  消除。
- 被认可的发现保留其原始严重度，写入
  `checks.secrets.metrics.acknowledged_findings` 以及 Markdown 报告。
  它们被排除在阻断门禁之外，但不会从证据中消失。
- 报告记录 `baseline_file_sha256`，即实际读取到的 baseline 文件字节的
  SHA-256 **内容指纹**。把它与你独立复核过的值比较，可以发现漂移。
  它**不是数字签名**，本身**不能**证明是谁写了这个文件，也不能证明其中
  记录正确。`baseline_status` 是 `not-present`、`active`、`invalid`、
  `conflict`、`disabled` 之一。
- 在 Git Diff 扫描下，只有改动文件范围内的发现能被认可。重命名文件或改动
  其行会让记录失效；别处新引入的密钥绝不会被旧记录覆盖。

**不保证：**

- 它不会让真实密钥变得安全。如果有人在被认可的行上把假值换成真值，
  行哈希会改变，发现会重新出现。
- 它不防备一个自己写 baseline 的恶意项目。baseline 是可信的项目配置；
  请像审其他源文件一样在 PR 中审查 baseline 文件。记录的摘要能让漂移
  可见，但除非你亲自比较，工具无法知道你的"已批准"摘要。对于不信任任何
  本地配置的扫描，请使用 `openproof scan . --no-baseline`。它**完全不**
  加载 baseline（即使文件存在或有冲突），设置 `baseline_status: disabled`
  和 `baseline_disabled: true`，在终端打印
  `Baseline: disabled (raw N, acknowledged 0, effective N)`，并在 JSON/Markdown
  中给出同样的 `raw / acknowledged / effective` 计数。所有发现都保持有效，
  因此风险评级和退出码与未使用 baseline 的扫描完全一致。
- 它帮不到其他项目。安装的包里没有任何东西会抑制无 baseline 文件中的发现。

## 验证它是否生效

JSON 报告显示这套账：

```bash
jq '.checks.secrets.metrics | {status: .baseline_status,
      entries: .baseline_entries_loaded,
      digest: .baseline_file_sha256,
      raw: .baseline_raw_findings,
      after: .findings_after_baseline,
      acknowledged: (.acknowledged_findings|length)}' reports/openproof-report.json
```

这里 `raw` 是抑制前检测器的计数，`acknowledged` 是移入证据列表的数量，
`after`（等于 `checks.secrets.findings` 的长度）是唯一能阻断门禁的计数。
终端摘要打印同样的三个数字。

一份没有 `reason` 就抑制一切、或悄悄丢掉发现却不留下
`acknowledged_findings` 记录的 baseline，不符合这个特性的工作方式。
如果你看到发现无缘无故消失且没有这样的记录，请把它当作 bug。

## 只报告新增发现（与认可清单不同的机制）

上面的项目本地认可清单用于在一个项目中认可指定发现。若要得到可移植的
"这次 AI 新增了什么？"门禁，请使用签名快照：

```bash
openproof scan . --baseline openproof-baseline.json
openproof scan . --since-baseline openproof-baseline.json --output reports
```

快照为每条真实发现保存稳定的 SHA-256 `id`（由规范化规则、安全相对路径、
行号、严重度、命中行内容摘要组成），以及规则/严重度/位置和规范化校验和。
默认不含本机绝对路径和密钥字面量；`--include-path` 会加入绝对文件路径，
但 ID 仍用相对路径。第二次扫描把已知 ID 从阻断发现中移除，以 `status: known`
记录在 `checks.<name>.metrics.since_baseline_known_findings`，并按剩余发现
重算风险。校验和不符、JSON 非法或 schema 不支持会在扫描前退出 `5` 且不写报告。
该校验和是完整性校验，不是身份认证签名：请像保护其他可信项目配置一样保护
baseline 文件。两个参数互斥。退出码见 [CLI 参考](11-cli-reference.md) §11.4。

下一步：[故障排查](14-troubleshooting.md)。
