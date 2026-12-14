<!-- lang-nav -->
> **语言：** [English](../en/13-privacy.md) | 简体中文

# 13. 隐私与安全边界

OpenProof 在设计上是本地优先的。本页准确说明哪些信息被隐藏、哪些没有，
以及这些保证**不**覆盖什么。

## 13.1 OpenProof 自身做什么

- **不发起网络调用。** 没有遥测、没有更新检查、没有上传、没有付费 API。
  唯一的网络流量来自你自己安装的可选第三方工具
  （`npm audit`、`pip-audit`、`osv-scanner`）。
- **不修改代码。** Git 是只读的；分析器运行时不带自动修复。
- **不任意执行。** 子进程是 argv 列表（绝不用 `shell=True`），从固定的工具
  允许清单中选取；测试命令必须通过安全过滤器。
- **只写两个输出文件。** `openproof-report.md` 和
  `openproof-report.json`，位于 `--output` 目录。

## 13.2 路径脱敏（默认开启）

| 字段 | 默认 | 使用 `--include-path` 时 |
|---|---|---|
| `project_path` | `<redacted-project-path>` | 真实绝对路径 |
| `git.repo_root` | `<redacted-project-path>` | 真实路径 |
| `detail`、`summary`、工具 `command`/`note` 中的绝对路径 | `<redacted-path>` | 原样 |
| 发现的 `file` / `message` / `evidence` | 绝对路径处为 `<redacted-path>` | 原样 |
| `metrics` 值 | 绝对路径处为 `<redacted-path>` | 原样 |
| 风险 `reason` / `rationale`、建议 | `<redacted-path>` | 原样 |
| 主目录 | `<redacted-home>` | 原样 |

按设计**不**脱敏的内容：

- 相对路径（`src/app.py`）、文件名、行号；
- 分支名、传给 `--base` 的 committish；
- 工具名称和版本；
- 发现消息和类别；
- 扫描时间戳。

因此报告仍可用于评审：它说明*哪个文件和哪一行*，而不是*哪台机器*。

## 13.3 替换如何工作

1. 项目根目录的每种写法（原生、正斜杠、反斜杠）都被替换为
   `<redacted-project-path>`。
2. 主目录被替换为 `<redacted-home>`。
3. 剩余的绝对路径按模式匹配：
   - Windows 盘符路径（`C:\…`、`C:/…`）和 UNC 路径（`\\server\share\…`）——
     任意路径；
   - `/Users`、`/home`、`/root`、`/tmp`、`/var`、`/opt`、`/mnt`、`/media`、
     `/private`、`/srv`、`/etc` 下的 POSIX 路径。

**已知缺口：** 在 POSIX 上，位于这些根目录之外的绝对路径（例如 CI runner 上的
`/workspace/repo/...`）只有在以被扫描项目根目录开头时才会被脱敏。Windows
没有这个缺口，因为每条盘符路径都能匹配。本发布候选版未在真实 POSIX 机器上
测试过这一点。

`--no-path` 仍被接受，但是空操作：从本发布候选版起脱敏已是默认行为，
该参数只会打印一条弃用警告。

## 13.4 密钥脱敏

密钥**值**不会完整地进入报告。它们在生成处被重写，并在输出前再次遍历每个
自由文本字段：

```text
AKIA<16 more characters>UV   ->   AKIA…UV (len=20)
```

覆盖的形状：AWS key id、GitHub token、Slack token、OpenAI 风格的 key、
Google API key，以及 bandit 发出的 `Possible hardcoded password: '…'` 消息。
gitleaks 以 `--redact` 运行，其已脱敏的值显示为 `(redacted by gitleaks)`。

这是**纵深防御，不是保险库**：某个不属于这些形状、又被工具逐字回显的密钥
仍可能出现在 `detail` 里。如果你扫描的是敏感代码，请把报告当作敏感文件对待。

## 13.5 报告位置与生命周期

- 只写到 `--output`（默认：当前目录），文件名固定。
- 目录不存在时创建；其中其他内容不被触碰。
- 临时暂存文件创建在**该目录内**，并在所有路径上被删除
  （`.openproof-tmp-*.tmp`）。
- 报告是普通文件，使用你用户的默认权限——OpenProof 不会改动权限。
  在共享机器上，请把输出目录视为敏感目录。
- 旧报告会被覆盖，而不是归档。如需历史，请为每次运行使用带日期的
  `--output`。

## 13.6 威胁模型

| 威胁 | 是否覆盖？ |
|---|---|
| 不小心把含主目录路径的报告粘贴到 issue | 是——默认已脱敏 |
| CI 日志中的报告泄露 runner 的绝对路径 | 大部分——项目根目录和常见根目录；见上面的 POSIX 缺口 |
| 密钥值逐字出现在报告中 | 对已知形状和 gitleaks 输出；不是保证 |
| `PATH` 上有恶意分析器 | **否**——OpenProof 会执行它并记录其返回内容 |
| 被扫描项目中的恶意代码 | 不会作为代码执行；测试只运行允许清单中的命令 |
| 对 OpenProof 自身依赖的供应链攻击 | 核心没有依赖；可选工具由你自己锁定版本 |
| 证明代码是安全的 | **否**——见下文 |

## 13.7 报告不是什么

报告是某个时间点上本地工具返回内容的记录。它不是认证、不是合规产物，
也不是代码安全的证明。它无法检测已安装工具都不知道的漏洞，并且会明确
标记它无法运行的检查。

## 13.8 报告 OpenProof 中的漏洞

见仓库根目录的 [`SECURITY.md`](../../../SECURITY.md)。请不要为安全问题
公开 issue。

下一步：[故障排查](14-troubleshooting.md)。
