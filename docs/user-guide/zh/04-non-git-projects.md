<!-- lang-nav -->
> **语言：** [English](../en/04-non-git-projects.md) | 简体中文

# 4. 扫描没有 git 的项目

OpenProof 可以处理普通目录：导出的 zip、下载的模板、临时文件夹，或者工作区
干净的仓库。这三种情况下它使用相同的回退文件发现机制。

## 4.1 "回退"是什么意思

当没有可扫描的 diff 时，OpenProof 会遍历项目根目录并收集**类源文件**，
数量受固定预算限制。报告会明确记录这一点：

```text
[1/5] Git Changes Analysis     SKIPPED  — Not a git repository; scanned all 6 source file(s) instead
```

在第 3 节中：

```text
- **Note:** No changed files; scanned all source files in project root (6 file(s)).
```

每个收集到的文件都带有 `change_type: "project-source"`，这样你就能把它和
真正的 diff 区分开。

## 4.2 收集哪些文件

| 包含 | 示例 |
|---|---|
| 已知的源码扩展名 | `.py`, `.go`, `.js`, `.jsx`, `.mjs`, `.ts`, `.tsx`, `.rs`, `.java`, `.kt`, `.rb`, `.php`, `.c`, `.h`, `.cpp`, `.cs`, `.swift`, `.sql`, `.html`, `.css` |
| 类 shell 文件名 | `Dockerfile`, `Makefile`, `*.sh`, `*.bash`, `*.zsh` |
| 常藏密钥的文档/配置 | `.md`, `.json`, `.yaml`, `.yml`, `.toml` |
| 凭据文件（始终包含） | `.env`, `.env.*`, `.npmrc`, `.pypirc`, `.netrc`, `.git-credentials`, `.dockercfg`, `credentials`, `id_rsa*`, `*.pem`, `*.key`, `*.pfx`, `*.p12`, `*.jks`, `*.keystore`, `*.ppk` |

| 排除 | 原因 |
|---|---|
| 未知扩展名（`.txt`, `.log`, `.bin`、无扩展名文件） | 不像源码；避免噪音 |
| 隐藏文件和目录（`.foo`） | 凭据文件除外 |
| `.git`, `.hg`, `.svn` | 版本控制内部文件 |
| `node_modules`, `.venv`, `venv`, `__pycache__`, `.deps` | 依赖，不是你的代码 |
| `dist`, `build`, `target`, `reports`, `openproof-report`, `op-reports` | 生成的输出 |
| `.tox`, `.mypy_cache`, `.pytest_cache`, `.idea`, `.vscode` | 工具缓存和编辑器状态 |
| 大于 2 MiB 的文件 | 大小上限 |
| 任意位置的 `openproof-report.md` / `.json` | 绝不重新扫描自己的输出 |

凭据文件虽然不是源码也会被包含：它们是真实密钥最常见的位置。它们只做
密钥扫描——静态分析和测试执行会忽略它们。

## 4.3 预算

| 限制 | 数值 | 达到上限时 |
|---|---|---|
| 收集的文件 | 300 | 停止收集；列表会排序后截断 |
| 文件大小 | 2 MiB | 跳过该文件 |
| diff 条目（git 模式） | 500 | 在报告中加注记 |

因此，在回退模式下扫描大型 monorepo，只会覆盖遍历顺序中前 300 个类源文件，
而不是整棵树。大型仓库请使用 git 模式（或扫描子目录）：

```bash
openproof scan services/api --output reports
```

## 4.4 例子

```bash
mkdir plain && cd plain
printf 'x = 1\n' > app.py
printf 'API_KEY=Zx9Qw8Er7Ty6Ui5Op4\n' > .env
openproof scan . --output reports
```

`.env` 文件会被包含，dotenv 规则会把 `API_KEY` 标为 `MEDIUM` / `possible`——
名称是启发式的，值并未经验证。`app.py` 没有贡献任何发现。

## 4.5 非 Git 不是降级模式，但确实不同

- 它扫描**所有类源文件**，所以发现可能位于你今天并没有改动的代码里。
- 它无法给出 `+`/`-` 行数（没有 diff）；报告改为显示文件总行数。
- 覆盖率和风险规则与 git 模式完全相同。

下一步：按语言配置——[Python](05-python-projects.md)、
[Node.js](06-nodejs-projects.md)、[Go](07-go-projects.md)。
