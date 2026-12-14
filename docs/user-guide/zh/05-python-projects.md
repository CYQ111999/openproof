<!-- lang-nav -->
> **语言：** [English](../en/05-python-projects.md) | 简体中文

# 5. Python 项目

Python 的覆盖率最高：两个静态分析器、用于依赖的 `pip-audit`，以及用于测试的
`pytest`。全部都是可选的；每缺失一个都会变成带原因的 `SKIPPED`。

## 5.1 运行什么

| 检查 | 工具 | OpenProof 运行的命令 |
|---|---|---|
| 静态分析 | `ruff` | `ruff check --output-format concise <changed .py files>` |
| 静态分析 | `bandit` | `bandit -q -f custom --msg-template "{abspath}:{line}: {msg}" <files>` |
| 依赖 | `pip-audit` | `pip-audit -r requirements.txt -f json`（优先）或 `pip-audit . -f json` |
| 测试 | `pytest` | `pytest -q` |

只要同时安装了 `ruff` 和 `bandit`，两者都会运行；发现会合并到一个
`Static Analysis` 检查里。如果其中任何一个崩溃，整个检查变成 `ERROR`——
分析器崩溃不等于"没有问题"。

首次使用者常感到意外、且都来自工具本身而非 OpenProof 的两种发现：

- **`bandit` 会标记测试文件里的 `assert`**（B101，"Use of assert detected"）。
  即使 assert 在测试中很正常，它仍是 `MEDIUM` 发现。可以改代码，也可以接受
  这个 `MEDIUM`——默认的 `--fail-on critical` 下它不会阻断。
- **`ruff` 的样式发现**（导入顺序、格式）被报告为 `MEDIUM`。它们是真实的
  lint 发现，不是安全问题。

## 5.2 安装工具

```bash
python -m pip install pytest ruff bandit pip-audit
```

确认每个工具对 OpenProof 可见（它用的是 `PATH`，不是当前解释器的包）：

```bash
ruff --version
bandit --version
pytest --version
pip-audit --version
```

如果某个工具通过 `python -m` 可用但作为命令不可用，说明它的脚本目录不在
`PATH` 上——OpenProof 会把它报告为缺失。

## 5.3 一次真实的运行

项目：`pyproject.toml`、`app.py`，还没有测试。四个工具都装好了：

```text
[2/5] Secret Detection         PASS  — No secrets detected in 2 scanned file(s)
[3/5] Static Analysis          PASS  — ruff reported no issues; bandit reported no issues
[4/5] Dependency Audit         PASS  — 1 auditor(s): PASS; 0 finding(s)
[5/5] Automated Tests          SKIPPED  — pytest collected no tests

Final Risk Level: LOW
Check Coverage:   3/4 (75.0%)
Not executed:     tests
```

`pytest collected no tests` 是 `SKIPPED` 而不是 `FAIL`：pytest 找不到可运行
内容时会退出 `5`，含义是"什么都没检查"，而不是"测试失败"。

## 5.4 测试检测

只要项目根目录存在以下任一项，就会执行 `pytest -q`：

- `pytest.ini`、`pyproject.toml`、`setup.cfg`、`tox.ini`
- `tests/` 目录
- 代码旁边的 `test_*.py` 或 `*_test.py`

如果都不存在，检查为 `SKIPPED`，原因是 `No recognized test framework
configuration`。如果未安装 pytest，则是 `SKIPPED`，原因为 `Python project
but pytest unavailable`。

pytest 退出码被如实映射：

| pytest 退出码 | OpenProof 状态 | 含义 |
|---|---|---|
| `0` | `PASS` | 收集到的测试全部通过 |
| `1` | `FAIL` | 至少一个测试失败（失败行变成发现） |
| `2`, `3`, `4` | `ERROR` | 中断 / 收集错误 / 内部错误 / 用法错误 |
| `5` | `SKIPPED` | 没有收集到测试——什么都没验证 |

## 5.5 依赖审计

- 优先使用 `requirements.txt`；也识别 `requirements-dev.txt`。
- 否则用 `pip-audit .` 审计 `pyproject.toml`。
- 查询需要访问公告数据库的网络。离线时检查为 `ERROR`，绝不会是"无漏洞"。
- 发现默认为 `HIGH`（pip-audit 的 JSON 输出不含 CVSS）。

除非指向一个锁定全部依赖的 requirements 文件，否则 `pip-audit` 审计的是
声明的依赖，而不是你虚拟环境里实际安装的集合。

## 5.6 Monorepo 与多个清单

只检测**项目根目录**的清单。对于 monorepo，请直接扫描子项目：

```bash
openproof scan services/billing --output reports/billing
```

每次运行都会写出自己的一对报告；给每个服务用不同的 `--output`，
以免互相覆盖。

## 5.7 Python 推荐的 CI 设置

```bash
python -m pip install pytest ruff bandit pip-audit
openproof scan . --fail-on high --output reports
```

`--fail-on high` 会在 HIGH 和 CRITICAL 时阻断。除非你能保证 CI 中每个工具
都已安装，否则不要添加 `--fail-on-incomplete`——否则缺失 `bandit` 会让
作业以退出码 `4` 失败。

下一步：[Node.js 项目](06-nodejs-projects.md)。
