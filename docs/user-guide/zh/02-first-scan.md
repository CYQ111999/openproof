<!-- lang-nav -->
> **语言：** [English](../en/02-first-scan.md) | 简体中文

# 2. 第一次扫描

本页带你从空目录走到一份能读懂的报告，只使用 `0.1.0rc1` 中真实存在的命令。

## 2.1 建一个临时项目

macOS / Linux：

```bash
mkdir demo && cd demo
# 由两部分拼接而成，这样文档本身不含会触发密钥扫描器的密钥形状字面量。
printf 'AWS_KEY = "AKIA%s"\n' "ZZ7Q2XK9MN4PQTUV" > app.py
```

Windows PowerShell：

```powershell
mkdir demo; cd demo
'AWS_KEY = "AKIA{0}"' -f 'ZZ7Q2XK9MN4PQTUV' | Set-Content -Encoding utf8 app.py
```

这个 key 是一个**假的、结构合法的 AWS key id**。它存在只是为了让第一次扫描
有东西可发现。永远不要把真实 key 放进测试文件。

## 2.2 运行

```bash
openproof scan . --output reports
```

在没有安装可选分析器的机器上，你会看到大致如下的输出：

```text
OpenProof Security & Quality Scanner
============================================
[1/5] Git Changes Analysis     SKIPPED  — Not a git repository; scanned all 1 source file(s) instead
[2/5] Secret Detection         FAIL  — 1 potential secret(s) in 1 scanned file(s) (1 high/critical, 0 me…
[3/5] Static Analysis          SKIPPED  — No static analysis tool available for changed languages
[4/5] Dependency Audit         SKIPPED  — No recognized dependency manifest found
[5/5] Automated Tests          SKIPPED  — No recognized test framework configuration

Final Risk Level: CRITICAL
Check Coverage:   1/4 (25.0%)
Not executed:     static, dependencies, tests

Report generated:
  - reports/openproof-report.md
  - reports/openproof-report.json
Gate:               BLOCK (exit 1)
Gate reason:        1 finding(s) at or above CRITICAL (1 CRITICAL); worst severity CRITICAL.
```

进程退出码是 **1**。这是预期行为：`CRITICAL` 发现默认会阻断。

## 2.3 读懂那五行

| 行 | 这里的含义 |
|---|---|
| `[1/5] Git Changes Analysis` | 没有 `.git`，所以 OpenProof 改为扫描每个源文件。它会明说，不会假装存在 diff。 |
| `[2/5] Secret Detection` | 内置正则找到了 AWS key。这是一项门禁检查。 |
| `[3/5] Static Analysis` | `PATH` 上没有 `ruff`/`bandit`/`go vet`/`eslint`。`SKIPPED` **不是**通过。 |
| `[4/5] Dependency Audit` | 没有 `requirements.txt`、`pyproject.toml`、`package.json`、`go.mod`……所以无可审计内容。 |
| `[5/5] Automated Tests` | 没有 pytest 配置、`go.mod`，也没有安全的 `npm test` 脚本。 |

`Check Coverage: 1/4` 表示四项门禁检查（secrets、static、dependencies、tests）
中有一项真正执行了。Git 是上下文，不计入其中。

## 2.4 读取报告

```bash
# macOS / Linux
cat reports/openproof-report.md
# Windows cmd
type reports\openproof-report.md
```

Markdown 报告有 13 个编号章节。你首先要看的是**问题与位置（Issues & Locations）**；
密钥也会在**密钥检测（Secret Detection）**下以脱敏值列出：

```text
| Severity | Confidence | File | Line | Message |
|---|---|---|---:|---|
| CRITICAL | high | `app.py` | 1 | AWS access key id (pattern: aws_access_key) — evidence: `AKIA…UV (len=20)` |
```

JSON 里是同样的数据：

```bash
python -c "import json; d=json.load(open('reports/openproof-report.json', encoding='utf-8')); print(d['risk']['overall']); print(d['checks']['secrets']['findings'][0]['severity'])"
```

## 2.5 修复后重跑

删除那一行（或把 key 换成占位符），然后：

```bash
openproof scan . --output reports
echo $?        # macOS / Linux
echo %ERRORLEVEL%   # Windows cmd
```

现在没有发现了，但 static/dependencies/tests 仍然是 `SKIPPED`，
所以覆盖率是 `1/4`，整体等级是 `UNKNOWN`——而**不是** `LOW`。这是刻意的：
在 25% 覆盖率下，OpenProof 拒绝给出肯定结论。不过退出码是 `0`：
没有任何发现达到阻断阈值，单靠 `SKIPPED` 不会让运行失败。

安装可选工具（[08-external-tools.md](08-external-tools.md)）后覆盖率会提高；
当足够多的检查通过时，等级会变成 `LOW`。

## 2.6 文件写到哪里

`--output` 是相对**当前工作目录**解析的，而不是相对被扫描路径：

```bash
cd /tmp
openproof scan /path/to/project            # 报告落在 /tmp
openproof scan /path/to/project --output ./reports   # 落在 /tmp/reports
```

目录不存在时会被创建。只会写入两个文件名：`openproof-report.md` 和
`openproof-report.json`。该目录里没有其他内容会被读取、移动或删除。

## 2.7 有用的变体

```bash
# 完全不写文件，JSON 输出到 stdout
openproof scan . --no-report --format json

# 只报告，绝不因发现而让进程失败
openproof scan . --fail-on none

# 只有 HIGH 及以上才阻断
openproof scan . --fail-on high
```

下一步：[Git diff 扫描](03-git-diff.md) 或
[读懂报告](09-reports.md)。
