<!-- lang-nav -->
> **Language:** [English](../en/21-multi-language-rules.md) | 简体中文

# 21. 多语言与配置凭证规则

OpenProof 的内置检测器现在能在更多语言与配置生态中识别真实凭证。该能力是**增量式（additive）**的：
原有规则、每一种输出 schema（`text` / `json` / `pr-comment` / `explain` / SARIF / batch / history）
以及每一个退出码（`0`–`5`）都保持不变。新规则全部用 Python 标准库独立编写，未复制任何规则库，
也未新增依赖。

## 21.1 扫描范围

语言 / 文件类型依据扩展名或内容特征判定，复用既有 `run_scan` 路径与子目录 rebase——不另造文件遍历。

| 生态 | 可识别输入 |
|---|---|
| Dotenv | `.env`、`.env.*` |
| 结构化配置 | `.yaml`、`.yml`、`.json`、`.toml`、`.ini`、`.cfg`、`.properties`、`.tf`、`.tfvars`、`.conf` |
| CI 变量 | `.github/workflows/*.yml`、`.gitlab-ci.yml`、`azure-pipelines.yml`、`jenkinsfile` |
| 源代码 | `.py`、`.go`、`.js`、`.ts`、`.java`、`.kt`、`.rs`、`.rb`、`.php`、`.cs`、`.swift`、shell |

凭证形态的键名支持 snake_case、camelCase、SCREAMING_SNAKE 与 kebab-case（例如
`api_key`、`apiKey`、`API_KEY`、`api-key`、`clientSecret`、`db_password`）。

## 21.2 新增规则

**高置信 token 前缀**（声明的严重度 / 置信度）：

| ruleId | 检测对象 | 严重度 |
|---|---|---|
| `stripe_live_key` | Stripe live 密钥（`sk_live_…` / `rk_live_…`） | CRITICAL |
| `anthropic_api_key` | Anthropic API key（`sk-ant-…`） | CRITICAL |
| `npm_access_token` | npm access token（`npm_…`） | CRITICAL |
| `gitlab_pat` | GitLab 个人访问令牌（`glpat-…`） | CRITICAL |
| `sendgrid_api_key` | SendGrid API key（`SG.….…`） | HIGH |
| `google_oauth_token` | Google OAuth 访问令牌（`ya29.…`） | HIGH |

**启发式赋值规则**（一律 `MEDIUM / possible`）：

| ruleId | 检测对象 |
|---|---|
| `config_credential_assignment` | 配置 / CI / dotenv 文件中，凭证形态键名被赋高熵值 |
| `code_hardcoded_secret` | 源代码中，凭证形态键名被赋高熵字符串字面量 |

两类规则都使用 `tool = openproof-builtin-regex`，因此 SARIF 会输出稳定的 rule id，例如
`openproof-builtin-regex/stripe_live_key` 与 `openproof-builtin-regex/config_credential_assignment`；
`--format explain` 会报告真实的声明严重度、置信度、描述与来源标签。

## 21.3 误报控制（设计重点）

1. **placeholder / 示例 / 模板值**：赋值规则直接丢弃，token 规则**降级为 `possible`**（严重度降一级）。
   词表覆盖 `example`、`sample`、`placeholder`、`your_…`、`changeme`、`replace_me`、`<…>`、
   `${…}`、`{{…}}`、环境变量间接引用（`os.getenv`、`process.env`、`System.getenv`）与 `test_key`。
   原检测器的占位符语义被完整保留并扩展。
2. **测试与夹具路径**（`tests/`、`specs/`、`fixtures/`、`mocks/`、`examples/`、`samples/`、
   `testdata/`）：命中降一级严重度并标记 `possible`。不会静默丢弃，因此测试文件里真正的泄露仍会被报告。
3. **Shannon 熵下限**（`>= 3.0` bits/char）剔除人类可读单词与填充值。依据：随机 base64 串平均每字符高于
   5 bit、hex 约 3.7，而自然语言低于 3——因此该下限是真实信号，而非臆造的常数。
4. **序列与结构检查**剔除 `abcdefghijklmnop`、`12345678901234`、重复字符，以及长度小于 12 或大于 200 的值。
5. **URI 值**（`https://…`、`postgres://user:pass@…`）在此跳过，因为专门的 `db_connection_uri` 规则已覆盖。
6. **代码引用被丢弃**：纯小写标识符（`get_password`）与点号连接的小写方法/属性链
   （`result.checks.get`）均视为代码而非字面量。名为 `secrets` 的键通常只是局部变量，
   其点号链式赋值永不触发。
7. **非凭证键名**永不触发启发式发现。用这些规则自扫描 OpenProof 全部源码结果为零命中。

由于所有启发式赋值发现都是 `MEDIUM / possible`，它们永远不会抬高默认的 `--fail-on critical` 门禁。
被降级到 `HIGH` 的 placeholder token 会带 `possible` 置信度报告供人工判断，但默认仍不阻断。

## 21.4 隐私与输出一致性

写入 `evidence` 的每一个值都经过既有 `redact_secret` 链——不含完整密钥字面量、不含绝对路径。
新 category 与所有既有发现走同一条脱敏、SARIF、explain、baseline、PR 模式、hook、batch 与 history 代码路径——
JSON `Finding` 形状与所有 schema 均不变。

## 21.5 规则来源（R4）

这些规则用标准库独立实现。未从 `detect-secrets`、`gitleaks` 或任何其他仓库复制源码、正则文本或规则包，
因此不产生第三方许可证义务。逐案 R4 登记见采用登记册 §19。OpenProof 继续保持 Apache-2.0。
