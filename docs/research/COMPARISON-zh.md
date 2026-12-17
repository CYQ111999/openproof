# 与其他密钥扫描器的诚实对比

本页把 OpenProof 与三个知名、有公开文档的密钥扫描器做对比。目的是帮助读者决定是否采用
或贡献 OpenProof，而不是宣称优越性。

**写作规则。** 关于其他项目的每条陈述均来自其公开 README 或 LICENSE，时间为
**2026 年 12 月**；各项目官方文档为准。无法从这些来源核实的标记为 **未核实（Not verified）**。
本页不给出任何性能或检出率 benchmark 数字——此处没有做过测量，编造数字是不诚实的。
在未经核实的情况下，不声称竞品缓慢、不安全或有缺陷。英文版见
[`COMPARISON.md`](COMPARISON.md)。

> 截至 2026-12；以各项目官方文档为准。

## 对比对象

| 项目 | 许可证（From LICENSE 核实） | 分发形式 |
|---|---|---|
| OpenProof | Apache-2.0 | Python 包，`pip install`，核心纯标准库 |
| gitleaks | MIT | Go 二进制（另有 Homebrew / Docker / pre-commit / GitHub Action） |
| detect-secrets | Apache-2.0 | Python 包，`pip install detect-secrets` |
| TruffleHog | AGPL-3.0（v3+；更早历史 GPL-2.0） | Go 二进制 / GitHub Action；按服务商分 source 子命令 |

## 逐维度对比

### 零运行时依赖

| 项目 | 状态 |
|---|---|
| OpenProof | **是。** 核心 `dependencies = []`；分析器可选、运行时探测。 |
| gitleaks | 自包含 Go 二进制，安装无需运行时解释器依赖。 |
| detect-secrets | 作为 Python 包安装；依赖集合**未核实**（README 未列出）。 |
| TruffleHog | 自包含 Go 二进制，安装无需运行时解释器依赖。 |

### 纯本地、不上传

| 项目 | 状态 |
|---|---|
| OpenProof | **设计如此。** 读取本地项目、报告写本地；无遥测、无账号、无后端。 |
| gitleaks | 文档记录了本地 `git`/`dir`/`stdin` 扫描，不需要账号；除此之外网络行为此处**未核实**。 |
| detect-secrets | 文档记录本地 `scan` / `audit` 流程（baseline 文件）。默认网络行为：README 记录了 `--no-verify` 参数"关闭通过网络调用对密钥的额外验证"，意味着默认开启验证——见下一维度。 |
| TruffleHog | **默认不是。** 主动验证会调用服务商 API（如 AWS `GetCallerIdentity`）；`--no-verification` 可关闭。它还有 GitHub、S3、GCS、Docker 等 source 子命令，涉及网络访问。 |

### 误报控制

| 项目 | 文档记录的机制 |
|---|---|
| OpenProof | placeholder/示例降级、测试夹具降级、启发式规则的 Shannon 熵下限与序列检查；报告严重度 + 置信度；`SKIPPED`/`ERROR` 绝不是 `PASS`。 |
| gitleaks | `gitleaks:allow` 行内注释、`.gitleaksignore` 指纹、`--baseline-path`、可配置规则、`--max-decode-depth` / `--max-archive-depth`。 |
| detect-secrets | baseline 工作流（`audit` 标注发现）、熵阈值（`--base64-limit`、`--hex-limit`）、按插件过滤、`--exclude-lines`/`--exclude-files`/`--exclude-secrets`。 |
| TruffleHog | 主动验证的 `verified` / `unverified` / `unknown` 三态、`--filter-entropy`（建议从 3.0 起）、`trufflehog:ignore`、`--results` 筛选。 |

### 可解释性

| 项目 | 状态 |
|---|---|
| OpenProof | `--format explain` 为每条发现给出规则来源、严重度依据、脱敏证据与抑制路径，且只基于本次扫描。 |
| gitleaks | 报告含 rule id、熵、指纹、文件/行、作者；更细的逐规则依据**未核实**。 |
| detect-secrets | baseline 记录插件名与哈希后的密钥；`audit` 可标注发现；更细的逐条理由**未核实**。 |
| TruffleHog | 结果含 detector 名、解码器、verified 状态与脱敏值；更细的理由**未核实**。 |

### SARIF 2.1.0 输出

| 项目 | 状态 |
|---|---|
| OpenProof | **是。** `--sarif PATH` 从同一批真实发现写 SARIF 2.1.0 到本地。 |
| gitleaks | **是。** 文档记录 `--report-format sarif`。 |
| detect-secrets | README **未核实**。 |
| TruffleHog | **是。** 文档记录 `--sarif` 用于上传 GitHub code scanning。 |

### 批量 / 多项目

| 项目 | 状态 |
|---|---|
| OpenProof | **是。** `openproof batch` 扫描多个显式本地路径，并发有界（`--workers` 1–8），输出确定性、去重汇总。 |
| gitleaks | 单次调用面向一个 repo/dir/stdin；批量靠外部编排（如 Action matrix）——未核实有原生多目标 CLI 参数。 |
| detect-secrets | 可扫描给定路径；作为独立特性的多项目编排**未核实**。 |
| TruffleHog | 有多个 source 子命令与 `multi-scan`；为扫描多来源设计，但与 OpenProof 的有界本地多项目汇总并非同一概念。 |

### 历史与趋势

| 项目 | 状态 |
|---|---|
| OpenProof | **是。** 本地 `history record` / `history aggregate`，产出 `openproof.trends/1.0` 文档与趋势仪表盘；仅本地带时间戳 JSONL，不上传。 |
| gitleaks | baseline 对比只报告新发现；时序趋势仪表盘**未核实**。 |
| detect-secrets | baseline 跨时间跟踪已知发现；时序趋势可视化**未核实**。 |
| TruffleHog | README **未核实**有时序仪表盘。 |

### MCP / AI 工具层

| 项目 | 状态 |
|---|---|
| OpenProof | **是。** 独立标准库 MCP 服务器（`python -m openproof.mcp_server`），换行分隔 JSON-RPC 2.0，六个能力工具，stdout 只承载协议帧。 |
| gitleaks | README **未核实**有 MCP 服务器。 |
| detect-secrets | README **未核实**有 MCP 服务器。 |
| TruffleHog | README **未核实**有 MCP 服务器。 |

### 许可证

| 项目 | 许可证 | 说明 |
|---|---|---|
| OpenProof | Apache-2.0 | 宽松许可、专利授权；贡献沿用同一许可证。 |
| gitleaks | MIT | 宽松许可；需保留归属声明。 |
| detect-secrets | Apache-2.0 | 宽松许可、专利授权。 |
| TruffleHog | AGPL-3.0（v3+） | 强 copyleft，含网络使用条款；v2 历史为 GPL-2.0。贡献需签署 CLA。团队在再分发或面向网络使用前须评估 AGPL 义务。 |

## OpenProof 真正不同的地方

- **零依赖 + 本地隐私兼有。** 核心在裸 Python 解释器上即可安装，本地扫描，默认脱敏
  路径与密钥——无账号、无遥测、无后端。这是产品定位，而非声称其他工具不具备其中任何
  单项特性。
- **AI/MCP 工具层。** 六个标准库 MCP 工具让 AI 客户端调用与 CLI 相同的脱敏能力，无需
  子进程或 SDK。
- **诚实的状态语义。** `SKIPPED`/`ERROR` 绝不显示为 `PASS`；`--format explain` 说明每条
  发现为何被报告；未核实项被明确标注，而非猜测。

## OpenProof 的差距

- **规则覆盖。** gitleaks、detect-secrets 与 TruffleHog 自带远更多的检测器（TruffleHog
  README 称有 700+ 凭证检测器并支持主动验证）。OpenProof 的内置规则加可选分析器覆盖的模式
  更少；扩展仍在进行。
- **无主动验证。** OpenProof 刻意不调用服务商 API 确认密钥是否仍有效。这让扫描保持本地与
  离线，但也意味着它无法像 TruffleHog 那样区分活密钥与失效密钥。
- **成熟度与生态。** 这些项目历史更长、贡献者更多，且有 OpenProof 尚未匹配的集成
  （pre-commit、GitHub Actions、CI 系统）。
- **无第三方审计。** OpenProof 处于 1.0 之前，未经独立审计。
