<!-- lang-nav -->
> **语言：** [English](../en/14-troubleshooting.md) | 简体中文

# 14. 故障排查

找到你的症状，运行诊断，应用修复。如果某页说"检查 detail"，下面的命令会
打印每项检查的状态和原因：

```bash
openproof scan . --format json --no-report | python -c "import json,sys; d=json.load(sys.stdin); [print(f\"{k:13} {v['status']:8} {v['summary']}\") for k,v in d['checks'].items()]"
```

## 14.1 安装

| 症状 | 原因 | 修复 |
|---|---|---|
| `openproof: command not found` | 脚本目录不在 `PATH` 上 | `python -m openproof.cli scan .`，或把 `python -c "import sysconfig; print(sysconfig.get_path('scripts'))"` 的输出加入 `PATH` |
| `No module named openproof` | 装到了另一个解释器里 | 用同一个 `python` 执行 `python -m pip install <wheel>` |
| 构建失败并报 `License-Expression` / PEP 639 | setuptools < 77 | `python -m pip install --upgrade "setuptools>=77" wheel` |
| 离线构建失败 | 构建依赖不可用 | 改装预构建的 wheel，而不是 sdist |
| `error: invalid command 'bdist_wheel'` | 缺少 `wheel` | `python -m pip install wheel` |
| 权限被拒绝 | 系统 Python | 使用虚拟环境 |

## 14.2 全部都是 SKIPPED

这是没有安装任何分析器的机器上的正常状态。

```bash
openproof scan . --format json --no-report | python -c "import json,sys; d=json.load(sys.stdin); [print(k, '->', v['detail'][:160]) for k,v in d['checks'].items() if v['status']=='SKIPPED']"
```

典型原因与修复：

| detail 提示 | 修复 |
|---|---|
| `ruff: not installed; bandit: not installed` | `python -m pip install ruff bandit` |
| `pip-audit not installed` | `python -m pip install pip-audit` |
| `pytest not installed` | `python -m pip install pytest` |
| `No recognized dependency manifest found` | 添加 `requirements.txt` / `pyproject.toml` / `package.json` / `go.mod` |
| `No recognized test framework configuration` | 添加 `tests/`、`pytest.ini`，或 `test_*.py` 文件 |
| `go vet: no go.mod` | 在项目里运行 `go mod init` |
| `eslint: not installed or no project config` | `npm install --save-dev eslint` + 配置文件 |
| `npm not available` | 安装 Node.js |

能用 `python -m ruff` 但不能直接 `ruff` 的工具不在 `PATH` 上；
OpenProof 只看 `PATH`。

## 14.3 风险是 UNKNOWN

不是 bug，也不是通过。它表示门禁检查的执行比例低于 50%，且没有具体发现，
所以 OpenProof 拒绝说 `LOW`。请安装工具
（[08-external-tools.md](08-external-tools.md)）后重跑。除非你传了
`--fail-on-incomplete`，否则退出码保持 `0`。

## 14.4 意外的退出码

### 看起来干净的项目却退出 1

```bash
python -c "import json; d=json.load(open('openproof-report.json', encoding='utf-8')); [print(f['severity'], f['file'], f['line'], f['message']) for c in d['checks'].values() for f in c['findings']]"
```

常见原因：测试夹具里的假 key、含真实值的 `.env`、`password = "…"` 字符串、
示例里的 JWT。请修复代码，或用 `--fail-on critical` 提高阈值（已是默认值）——
不要删除发现。

### 退出 2

什么都没扫描。stderr 上的消息会说明原因：

| 消息 | 修复 |
|---|---|
| `path not found: …` | 检查路径；用 `.` 表示当前目录 |
| `not a directory: …` | 你传的是文件 |
| `output path is not a directory: …` | `--output` 指向了已存在的文件 |
| `unrecognized arguments` / `invalid choice` | 检查 `openproof scan --help` |

### 退出 3

扫描本身抛出了异常。消息包含异常类型。用同样的命令重跑以确认；如果重复
出现，请捕获 traceback：

```bash
python -c "from openproof.cli import main; raise SystemExit(main(['scan','.','--no-report']))"
```

### 没有发现却退出 4

某项门禁检查处于 `ERROR`，或者设置了 `--fail-on-incomplete` 且有内容被跳过。
找出那个 `ERROR`：

```bash
openproof scan . --format json --no-report | python -c "import json,sys; d=json.load(sys.stdin); [print(k, v['summary'], '|', v['detail'][:200]) for k,v in d['checks'].items() if v['status']=='ERROR']"
```

典型的 `ERROR` 原因：

| detail | 原因 | 修复 |
|---|---|---|
| `pip-audit output not parseable` | 代理/registry 返回了非 JSON | 检查网络；手动运行 `pip-audit -r requirements.txt -f json` |
| `npm audit failed to complete` | registry 不可达 | 检查 `npm config get registry` |
| `osv-scanner failed` | 代理屏蔽了 OSV API | 手动运行；或接受该缺口 |
| `go vet failed to complete` | 模块构建错误 | `go build ./...` |
| `timed out after 180s` | 项目巨大 / 磁盘慢 | 扫描子目录 |
| `bandit exited 1 with unparseable output` | bandit 打印了 traceback | 手动运行 bandit |
| `pytest could not complete (exit 2)` | 通常是收集错误：测试文件里的 import 无法解析 | 在项目根添加 `conftest.py`，或修复 import；手动运行 `pytest -q` 查看 traceback |

如果某个工具坏了，请修复或移除它。`ERROR` 绝不会被降级为通过。

### 退出 5

扫描完成了，报告没有。stderr 类似：

```text
error: reports NOT written: could not replace openproof-report.md (PermissionError (errno 13): Access is denied.); it may be open in another program, or the directory may have become read-only
  target: reports/openproof-report.md
  the scan itself completed and the gate verdict is BLOCK (exit 1), but no report file backs it.
  exit 5 means: scan finished, evidence could not be saved.
```

| 原因 | 修复 |
|---|---|
| 报告文件被其他程序打开（Windows） | 关闭查看器/编辑器 |
| 文件或目录只读 | 清除只读属性 / 修复权限 |
| 磁盘满 | 释放空间或改 `--output` |
| 杀毒软件占用文件 | 添加排除项或重试 |

修复后重跑。之前的一对报告会回滚，不会留下写了一半的状态。

## 14.5 报告内容

| 症状 | 解释 |
|---|---|
| `project_path` 是 `<redacted-project-path>` | 默认隐私行为。确实需要真实路径时用 `--include-path`。 |
| 缺少 `Report generated:` | 要么是 `--no-report`，要么是写入失败（退出 `5`） |
| Markdown 时间戳与 JSON `scan_time` 不同 | 这一对可能来自不同运行（无跨文件原子性）。重跑。 |
| 文件路径看起来像 `.\main.go` | 按工具打印的原样显示；git 和报告路径使用 `/` |

## 14.6 Git

| 症状 | 原因 | 修复 |
|---|---|---|
| `Not a git repository; scanned all N source file(s)` | 没有 `.git`，或缺少 `git` | 预期的回退行为；安装 git 或忽略 |
| `Working tree clean; scanned all N source file(s)` | 没有改动 | 提交/暂存改动，或传 `--base` |
| `Base 'x' not found; compared working tree only.` | 本地没有该 ref | 先 `git fetch origin x` |
| `diff vs base 'x' failed` | 浅克隆没有合并基点 | CI 中设置 `fetch-depth: 0` |
| `Only first 500 changed files analyzed` | 改动集太大 | 扫描子目录 |

## 14.7 Node.js

| 症状 | 原因 | 修复 |
|---|---|---|
| `npm audit` SKIPPED，提到 `package-lock.json` | 没有锁文件 | `npm install` 后重新扫描 |
| `npm audit` ERROR | registry/代理 | 检查 `npm config get registry` |
| `Test script skipped by safety policy` | 脚本不是规范运行器，或有 `pre*`/`post*` 钩子，或 `.npmrc` 设置了 `script-shell` | 把 `scripts.test` 改成如 `jest`；移除钩子 |
| ESLint 从不运行 | 没有配置，或未在项目本地安装 | 添加配置，`npm install --save-dev eslint` |

## 14.8 Go

| 症状 | 原因 | 修复 |
|---|---|---|
| `go vet` SKIPPED，`no go.mod` | 不是模块 | `go mod init <module>` |
| `go vet` WARNING 且测试在同一行 FAIL | `go test` 运行了 vet 子集 | 修复那条 vet 发现 |
| 依赖 SKIPPED `not audited: go.mod` | 没有 `osv-scanner` | 安装它，或接受该缺口 |

## 14.9 Windows 特有

| 症状 | 修复 |
|---|---|
| `python` 打开微软商店 | 使用 `py -3`，或从 python.org 安装 Python 并勾选"Add to PATH" |
| 中文/空格路径表现异常 | 已支持；若某工具失败，请给路径加引号。OpenProof 以 NUL 分隔解析 git 输出。 |
| 报告写入时文件被锁定 | 关闭查看器；退出 `5` 是正确的信号 |
| 杀毒软件拖慢扫描 | 把项目或输出目录加入排除项 |

## 14.10 仍然卡住

收集以下内容并附到 issue 上（默认不含密钥）：

```bash
openproof --version
python --version
openproof scan . --format json --no-report > openproof-debug.json
```

分享前请检查 `openproof-debug.json`：路径已脱敏，但发现消息和相对文件名
没有。

下一步：[项目本地 Baseline](15-baseline.md)。
