# Contributing to OpenProof

[English](#english) | [简体中文](#简体中文)

<a id="english"></a>

Thanks for taking the time to contribute. This document covers the development
setup, the test bar, and how to add a check without breaking the contract that
the rest of the tool depends on.

By participating you agree to keep discussion technical and respectful. There is
no CLA and no contributor license agreement to sign.

## 1. Ground rules

These are not preferences; a pull request that breaks one will be sent back:

1. **Zero runtime dependencies.** `openproof` must keep importing and running
   with a bare Python interpreter. Test tools belong in the `dev` extra.
2. **`SKIPPED` and `ERROR` are never `PASS`.** Any new check must distinguish
   "ran and found nothing", "did not run", and "ran but failed".
3. **The exit-code contract is append-only.** `0`–`5` keep their meaning.
   Adding a new code is a design discussion first.
4. **The JSON schema is stable.** Adding an optional field is a schema change:
   bump `schema_version` and update `docs/schema.md`.
5. **No source modification.** OpenProof never edits, stages, commits or pushes
   the project it scans. New analyzers must not use auto-fix flags.
6. **No `shell=True`.** Subprocesses take argv lists; new tools go through
   `openproof.utils.run_command`.
7. **Tests come with the change.** A bug fix needs a regression test that fails
   before the fix.

## 2. Development setup

```bash
git clone <repository-url> openproof
cd openproof

python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

python -m pip install --upgrade pip "setuptools>=77" wheel
python -m pip install -e ".[dev]"
```

`.[dev]` installs `pytest`, `ruff` and `build`. The analyzers OpenProof calls
(`gitleaks`, `osv-scanner`, `bandit`, `pip-audit`) are optional: tests that need
them skip when they are absent.

Run the CLI from the checkout without installing:

```bash
python run.py scan . --no-report
```

## 3. Running the tests

```bash
# the canonical runner
python -m unittest discover -s tests

# the same suite under pytest
python -m pytest tests -q
```

Both must pass. The suite is expected to be green on a machine **without** the
optional analyzers; tests that require a real binary use `skipUnless`.

Useful variants:

```bash
python -m unittest tests.test_exit_codes -v      # one module
python -m pytest tests -q -k report_write        # one area
```

Do not delete, skip or weaken an existing test to make a change pass. If a test
encodes the bug you are fixing, change the assertion **and** explain why in the
pull request.

## 4. Code style

- Python 3.9+ syntax; `from __future__ import annotations` at the top.
- Standard library only in `openproof/`.
- Type hints on public functions; docstrings explain *why*, not *what*.
- Keep functions small enough to test without mocks where possible.

The repository has **no `[tool.ruff]` section**, so `ruff check` runs with its
defaults and reports a large number of `UP006`/`UP035` style findings (the
codebase deliberately uses `typing.List`/`Dict` for 3.9 compatibility). The
useful gate is:

```bash
ruff check openproof tests --select F,E9
```

which must be clean. Do not reformat the whole codebase in a functional pull
request.

## 5. Submitting a change

1. Open an issue first for anything larger than a typo or a one-line fix.
2. Branch from the default branch.
3. Keep the diff focused: one concern per pull request.
4. Include tests and, if user-visible, documentation under `docs/`.
5. Run both test runners and paste the summary in the pull request.
6. Describe **what changed and why**, plus anything you deliberately did not do.

Pull request checklist (also in the template):

- [ ] `python -m unittest discover -s tests` is green
- [ ] `python -m pytest tests -q` is green
- [ ] new behaviour has a test
- [ ] `README.md` / `docs/` updated if the CLI or output changed
- [ ] no new runtime dependency
- [ ] no absolute local paths, tokens or personal data in the diff

## 6. Reporting a bug

Use the bug report template. Include:

- OpenProof version (`openproof --version`) and Python version;
- OS;
- the exact command;
- expected vs. actual behaviour, including the exit code;
- the relevant part of `openproof-report.json` — **check it first**: paths are
  redacted by default, but finding messages and relative file names are not.

Do **not** paste real credentials. If a report contains one, rotate it before
opening the issue.

Security problems go to [`SECURITY.md`](SECURITY.md), not the public tracker.

## 7. Adding a scanning rule or a new check

### 7.1 A new secret pattern

1. Add a tuple to `PATTERNS` in `openproof/secrets_scanner.py`:
   `(name, compiled_regex, Severity, confidence, description)`.
2. Pick the severity by impact, not by how easy it is to match. A leaked cloud
   key is `CRITICAL`; a heuristic name match is `MEDIUM` / `possible`.
3. Make sure the evidence is passed through `redact_secret` — never store the
   raw value.
4. Add a positive test (a fake value that matches) **and** a negative test (a
   placeholder that must not match). Put the fake value in `fixtures/` or build
   it in the test; never use a real one.
5. If the rule is also known to gitleaks, add its rule id to
   `GITLEAKS_CRITICAL_RULES` or `GITLEAKS_MEDIUM_RULES` so both detectors agree.

### 7.2 A new external tool

1. Detect it with `find_tool("name")`; missing → `SKIPPED` with the install hint.
2. Run it through `run_command([...], cwd, timeout=...)`; never a shell string.
3. Map its output to `Finding` objects with a real severity.
4. Distinguish: clean (`PASS`), findings (`FAIL`/`WARNING`), crash/timeout/
   unparseable (`ERROR`). A non-zero exit with no parseable output is `ERROR`,
   not `PASS`.
5. Add the tool to the verification matrix in `README.md` **only after** you
   have run it against a real project. Unit tests with fixtures do not count.
6. Document it in `docs/user-guide/en/08-external-tools.md`.

### 7.3 A new language

- Add the extension to `language_of` in `openproof/utils.py`.
- Dispatch in `static_analyzer.py` / `dependency_scanner.py` / `test_runner.py`.
- Update the language coverage table in the README.
- Languages without a real tool must be reported as `SKIPPED`, never omitted
  silently.

## 8. Changing the exit codes or the report writer

These two areas have their own review bar:

- Read `docs/FINAL-EXIT-CODE-REVIEW.md` and
  `docs/FINAL-REPORT-WRITE-REVIEW.md` first.
- `tests/test_exit_codes.py` pins the numbers; `tests/test_report_write.py`
  pins the failure behaviour (rollback, cleanup, exit `5`).
- Reports must be written **before** the exit code is decided.
- Never drop a finding to change a code.

## 9. Documentation

- Every command in the docs must be runnable against the current CLI. If you
  add a flag, update `docs/user-guide/en/11-cli-reference.md` and the README table.
- Mark anything you could not verify as unverified. Do not describe a planned
  feature as working.
- Chinese and English are both welcome; keep the existing page structure.

## 10. Release process (maintainers)

1. Freeze code; update `CHANGELOG.md` and the version in `pyproject.toml` and
   `openproof/__init__.py` (they must match).
2. Run both test runners.
3. Build: `python -m build` (or the `setuptools.build_meta` API).
4. Inspect the wheel and sdist: no tests, no fixtures, no local paths, no
   credentials.
5. Install the wheel in a clean virtual environment and run a real scan.
6. Record the SHA-256 of both artifacts.
7. Tag and publish only after the review in `docs/PUBLIC-RELEASE-READINESS.md`
   is signed off.


---

<a id="简体中文"></a>

# 为 OpenProof 做贡献

[English](#english) | [简体中文](#简体中文)

感谢你花时间参与贡献。本文档涵盖开发环境搭建、测试标准，以及如何在不破坏
工具其余部分所依赖契约的前提下新增一项检查。

参与即表示你同意讨论保持技术性与相互尊重。没有 CLA，也无需签署贡献者
许可协议。

## 1. 基本规则

这些不是偏好；违反其中任何一条的 PR 会被退回：

1. **零运行时依赖。** `openproof` 必须能在裸 Python 解释器下导入并运行。
   测试工具放在 `dev` 附加依赖里。
2. **`SKIPPED` 和 `ERROR` 绝不是 `PASS`。** 任何新检查都必须区分"运行了但
   没发现"、"没有运行"和"运行了但失败"。
3. **退出码契约只增不改。** `0`–`5` 的含义保持不变。新增编号要先做设计讨论。
4. **JSON schema 保持稳定。** 新增可选字段也属于 schema 变更：提升
   `schema_version` 并更新 `docs/schema.md`。
5. **不修改源码。** OpenProof 绝不编辑、暂存、提交或推送被扫描的项目。
   新分析器不得使用自动修复参数。
6. **不用 `shell=True`。** 子进程使用 argv 列表；新工具一律走
   `openproof.utils.run_command`。
7. **测试随改动一起提交。** bug 修复需要一份在修复前会失败的回归测试。

## 2. 开发环境

```bash
git clone <repository-url> openproof
cd openproof

python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

python -m pip install --upgrade pip "setuptools>=77" wheel
python -m pip install -e ".[dev]"
```

`.[dev]` 安装 `pytest`、`ruff` 和 `build`。OpenProof 调用的分析器
（`gitleaks`、`osv-scanner`、`bandit`、`pip-audit`）是可选的：需要它们的
测试在缺失时会跳过。

不必安装即可从检出目录运行 CLI：

```bash
python run.py scan . --no-report
```

## 3. 运行测试

```bash
# 标准运行器
python -m unittest discover -s tests

# 同一套测试在 pytest 下运行
python -m pytest tests -q
```

两者都必须通过。测试套件应当在**没有**可选分析器的机器上保持全绿；需要真实
二进制的测试使用 `skipUnless`。

有用的变体：

```bash
python -m unittest tests.test_exit_codes -v      # 单个模块
python -m pytest tests -q -k report_write        # 单个领域
```

不要为了让改动通过而删除、跳过或弱化已有测试。如果某条测试固化了你正在修的
bug，请修改断言**并**在 PR 里说明理由。

## 4. 代码风格

- Python 3.9+ 语法；文件顶部写 `from __future__ import annotations`。
- `openproof/` 中只用标准库。
- 公共函数要有类型提示；docstring 解释*为什么*，而不是*是什么*。
- 函数尽量小，尽可能不靠 mock 也能测试。

仓库**没有** `[tool.ruff]` 配置段，因此 `ruff check` 以默认设置运行，会报告
大量 `UP006`/`UP035` 样式发现（代码库为兼容 3.9 刻意使用
`typing.List`/`typing.Dict`）。有意义的门禁是：

```bash
ruff check openproof tests --select F,E9
```

它必须干净。不要在功能性 PR 里重排整个代码库的格式。

## 5. 提交改动

1. 除拼写错误或单行修复外，先开 issue。
2. 从默认分支建分支。
3. 保持 diff 聚焦：一个 PR 只做一件事。
4. 包含测试；若用户可见，还要更新 `docs/` 下的文档。
5. 运行两个测试运行器，并把摘要粘贴进 PR。
6. 说明**改了什么以及为什么**，以及你刻意没有做什么。

PR 检查清单（模板里也有）：

- [ ] `python -m unittest discover -s tests` 全绿
- [ ] `python -m pytest tests -q` 全绿
- [ ] 新行为有测试
- [ ] 若 CLI 或输出有变化，`README.md` / `docs/` 已更新
- [ ] 没有新增运行时依赖
- [ ] diff 中没有本机绝对路径、token 或个人数据

## 6. 报告 bug

使用 bug 报告模板。包含：

- OpenProof 版本（`openproof --version`）和 Python 版本；
- 操作系统；
- 确切的命令；
- 预期与实际行为，包括退出码；
- `openproof-report.json` 的相关部分——**先检查**：路径默认已脱敏，但发现
  消息和相对文件名没有。

**不要**粘贴真实凭据。如果报告中含有真实凭据，开 issue 前先轮换它。

安全问题走 [`SECURITY.md`](SECURITY.md)，不要走公开 tracker。

## 7. 新增扫描规则或检查

### 7.1 新的密钥模式

1. 在 `openproof/secrets_scanner.py` 的 `PATTERNS` 里加一条元组：
   `(name, compiled_regex, Severity, confidence, description)`。
2. 按影响选严重度，而不是按匹配难易。泄露的云 key 是 `CRITICAL`；启发式
   名称匹配是 `MEDIUM` / `possible`。
3. 确保证据经过 `redact_secret`——绝不存原始值。
4. 加正向测试（能匹配的假值）**和**反向测试（不能匹配的占位符）。假值放在
   `fixtures/` 里或在测试中构造；绝不用真实值。
5. 如果 gitleaks 也认识这条规则，把它的 rule id 加入
   `GITLEAKS_CRITICAL_RULES` 或 `GITLEAKS_MEDIUM_RULES`，让两种检测器一致。

### 7.2 新的外部工具

1. 用 `find_tool("name")` 探测；缺失 → `SKIPPED` 并给出安装提示。
2. 通过 `run_command([...], cwd, timeout=...)` 运行；绝不传 shell 字符串。
3. 把输出映射为带真实严重度的 `Finding` 对象。
4. 区分：干净（`PASS`）、发现（`FAIL`/`WARNING`）、崩溃/超时/无法解析
   （`ERROR`）。非零退出却没有可解析输出是 `ERROR`，不是 `PASS`。
5. **只有在**针对真实项目运行过之后，才把它加入 README 的验证矩阵。
   用夹具做的单元测试不算。
6. 在 `docs/user-guide/en/08-external-tools.md` 中记录它。

### 7.3 新的语言

- 在 `openproof/utils.py` 的 `language_of` 中加扩展名。
- 在 `static_analyzer.py` / `dependency_scanner.py` / `test_runner.py` 中分派。
- 更新 README 的语言覆盖表。
- 没有真实工具的语言必须报告为 `SKIPPED`，绝不能静默省略。

## 8. 修改退出码或报告写入器

这两个领域有各自的评审标准：

- 先读 `docs/FINAL-EXIT-CODE-REVIEW.md` 和
  `docs/FINAL-REPORT-WRITE-REVIEW.md`。
- `tests/test_exit_codes.py` 固定了编号；`tests/test_report_write.py` 固定了
  失败行为（回滚、清理、退出 `5`）。
- 报告必须在退出码判定**之前**写入。
- 绝不为改变退出码而丢弃发现。

## 9. 文档

- 文档中的每个命令都必须能在当前 CLI 上运行。新增参数时，更新
  `docs/user-guide/en/11-cli-reference.md` 和 README 表格。
- 把无法验证的内容标为未验证。不要把计划中的功能写成可用。
- 中英文都欢迎；保持现有页面结构。两种语言版本要保持同步，以英文为准。

## 10. 发布流程（维护者）

1. 冻结代码；更新 `CHANGELOG.md`，以及 `pyproject.toml` 和
   `openproof/__init__.py` 中的版本（两者必须一致）。
2. 运行两个测试运行器。
3. 构建：`python -m build`（或 `setuptools.build_meta` API）。
4. 检查 wheel 和 sdist：无测试、无夹具、无本地路径、无凭据。
5. 在干净虚拟环境安装 wheel 并跑一次真实扫描。
6. 记录两个产物的 SHA-256。
7. 只有在 `docs/PUBLIC-RELEASE-READINESS.md` 的评审签字后才打 tag 并发布。
