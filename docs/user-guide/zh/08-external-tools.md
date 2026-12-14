<!-- lang-nav -->
> **语言：** [English](../en/08-external-tools.md) | 简体中文

# 8. 外部工具

OpenProof **不自带任何分析器**。它调用已经在你 `PATH` 上的程序，并把找不到
的程序报告为 `SKIPPED`。本页列出它能使用的每个工具、如何安装，以及缺失时会
发生什么。

## 8.1 工具映射

| 工具 | 用于 | 缺失时 → | 安装 |
|---|---|---|---|
| `git` | Git 改动 | `SKIPPED`，全项目回退 | 系统包管理器 |
| `gitleaks` | 密钥检测 | 内置正则回退（`WARNING` 级置信度） | 独立二进制 |
| `ruff` | 静态分析（Python） | 若 `bandit` 也缺失则 `SKIPPED` | `pip install ruff` |
| `bandit` | 静态分析（Python） | 若 `ruff` 也缺失则 `SKIPPED` | `pip install bandit` |
| `go` | 静态分析 + 测试（Go） | `SKIPPED` | Go 工具链 |
| `eslint` | 静态分析（JS/TS） | `SKIPPED` | `npm install --save-dev eslint` |
| `npm` | 依赖 + 测试（Node） | `SKIPPED` | Node.js 安装器 |
| `pip-audit` | 依赖（Python） | `SKIPPED` | `pip install pip-audit` |
| `osv-scanner` | 依赖（Go/Rust/Ruby，回退） | `SKIPPED`，附"manifest(s) not audited" | 独立二进制 |
| `pytest` | 测试（Python） | `SKIPPED` | `pip install pytest` |

"缺失"绝不意味着 `PASS`。每一项都会产生一个说明该装什么的摘要，报告的
第 13 节会列出确切原因。

## 8.2 Python 工具

```bash
python -m pip install pytest ruff bandit pip-audit
```

它们会装进**当前**环境的脚本目录。如果 `ruff --version` 可用但 OpenProof
仍说"ruff: not installed"，说明脚本目录不在 `PATH` 上：

```bash
python -c "import sysconfig; print(sysconfig.get_path('scripts'))"
```

最常见的原因是把工具装进了虚拟环境，却在环境外（例如通过完整路径）
运行 `openproof`。请先激活环境，或从同一环境中运行 OpenProof。OpenProof
不会把分析器当 Python 模块导入——它从 `PATH` 执行它们。

`pip-audit` 和 `osv-scanner` 需要访问公告数据库的网络。在屏蔽它们的代理后，
依赖检查是 `ERROR`——绝不会是"干净"。

## 8.3 gitleaks（推荐）

`gitleaks` 是首选的密钥扫描器。没有它时，OpenProof 使用内置正则集合，覆盖
AWS、GitHub、Slack、OpenAI、Google、私钥块、JWT、数据库 URI 和通用凭据赋值。
内置集合是回退方案，并不等价。

从官方 GitHub releases 安装（选择适合你操作系统的压缩包，解压，把二进制
放到 `PATH`）：

```bash
gitleaks version        # 例如 8.18.4
```

> 本发布候选版**未**在该环境中下载该二进制；集成本身此前已用
> `gitleaks v8.18.4`（真实二进制、真实发现）验证过。见 README 的验证矩阵。

当 gitleaks 存在时，它的发现保留真实严重度：已知凭据规则
（`aws-access-token`、`github-pat`、`private-key` 等）为 `CRITICAL`，
`jwt` 为 `MEDIUM`，未知规则保持 `HIGH`。

## 8.4 osv-scanner

Go 依赖需要它，也用作 `npm audit` / `pip-audit` 不覆盖的清单的回退
（`Cargo.toml`、`Gemfile.lock`、`pom.xml`、`gradle.lockfile`）。

```bash
osv-scanner --version   # 例如 2.1.0
```

OpenProof 调用：

```text
osv-scanner scan source --format json --no-resolve --lockfile <manifest>...
```

`--no-resolve` 意味着不解析传递依赖。只检查被扫描清单中列出的包。
这是一个有文档的覆盖缺口，在每份报告的依赖详情中都会重复说明。

## 8.5 Node.js 与 Go

```bash
node --version && npm --version    # Node 项目
go version                         # Go 项目
```

ESLint 必须安装在**项目内部**（`npm install --save-dev eslint`），这样项目
自己的配置和插件才能解析。

## 8.6 OpenProof 如何判断工具可用

`shutil.which(name)`——在 `PATH` 上查找。后果：

- 装在另一个虚拟环境里的工具不可见。
- 在 Windows 上，`.exe`/`.cmd`/`.bat` shim 以相同方式被找到。
- 版本探测运行 `<tool> --version`，超时 10 秒；挂起的工具被视为可用，
  但 `version = unknown`。
- 工具以**被扫描项目**为工作目录执行，因此项目本地配置（ESLint、pytest、npm）
  会生效。

## 8.7 超时

| 操作 | 超时 |
|---|---|
| `git` 命令 | 60 秒 |
| 工具版本探测 | 10 秒 |
| 静态分析 | 180 秒 |
| `npm audit` | 180 秒 |
| `pip-audit` / `osv-scanner` | 240 秒 |
| 测试执行 | 180 秒 |

超时会产生带部分输出的 `ERROR`，绝不可能是静默的 `PASS`。

## 8.8 查看实际运行了什么

```bash
openproof scan . --format json --no-report | python -c "import json,sys; d=json.load(sys.stdin); [print(k, v['status'], '|', v.get('tool',{}).get('name'), '|', v['summary']) for k,v in d['checks'].items()]"
```

报告的**工具与版本**一节也会列出它找到的每个工具、其版本，以及运行的命令。

下一步：[读懂报告](09-reports.md)。
