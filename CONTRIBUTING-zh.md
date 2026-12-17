# 为 OpenProof 做贡献

感谢参与贡献。本文档涵盖开发环境、测试标准、PR 流程，以及 PR 必须遵守的评审边界。
安全问题的报告通道见 [`SECURITY-zh.md`](SECURITY-zh.md)；英文版见
[`CONTRIBUTING.md`](CONTRIBUTING.md)。

讨论保持技术性与相互尊重。无需签署 CLA。

## 1. 基本规则

违反以下任何一条的 PR 会被退回：

1. **零运行时依赖。** `openproof/` 必须能在裸 Python 解释器下导入并运行。
   测试工具放在 `dev` 附加依赖里。
2. **`SKIPPED` 和 `ERROR` 绝不是 `PASS`。** 检查必须区分"运行了但没发现"、
   "没有运行"、"运行了但失败"。
3. **退出码契约只增不改。** `0`–`5` 的含义保持不变；新增编号先做设计讨论。
4. **JSON schema 保持稳定。** 新增可选字段也算 schema 变更：提升
   `schema_version` 并更新文档。
5. **不修改源码。** OpenProof 绝不编辑、暂存、提交或推送被扫描的项目；
   分析器不得使用自动修复参数。
6. **不用 `shell=True`。** 子进程通过 `openproof.utils.run_command` 传 argv 列表。
7. **测试随改动提交。** bug 修复需要一份在修复前会失败的回归测试。

## 2. 开发环境

CI 使用 Python 3.10 与 3.13；包声明 `>=3.9`。请使用受支持的 3.x 解释器。

```bash
git clone <repository-url> openproof
cd openproof
python -m venv .venv
# Windows:  .venv\Scripts\activate
# POSIX:    source .venv/bin/activate
python -m pip install --upgrade pip "setuptools>=77" wheel
pip install -e .
```

`pip install -e .` 安装核心工具，**不装任何依赖**。要跑测试套件，改装 dev 附加依赖：

```bash
pip install -e ".[dev]"        # pytest、ruff、build
```

外部分析器（`gitleaks`、`osv-scanner`、`bandit`、`pip-audit`）是可选的，
运行时探测；缺二进制的测试会跳过。

## 3. 运行测试

标准命令：

```bash
python -m pytest tests -q
```

**务必带上 `tests` 路径。** 不要在仓库根目录直接跑裸 `pytest`：`fixtures/` 中
存放的是故意失败的样例项目，作为扫描输入使用，根目录全量收集会把它们当成测试
误报失败。那些 fixtures 是数据，不是测试套件。

等价的 unittest 运行器同样支持，且必须保持全绿：

```bash
python -m unittest discover -s tests
```

常用变体：

```bash
python -m pytest tests -q -k report_write        # 单个领域
python -m unittest tests.test_exit_codes -v      # 单个模块
```

不要为了让改动通过而删除、跳过或弱化已有测试。如果某条测试固化了你正在修的 bug，
修改断言**并**在 PR 里说明理由。

## 4. 评审边界（开 PR 前必读）

以下区域仅维护者可改，外部 PR 触及即被拒：

- 受保护 kernel：`openproof/runtime/` 下 [`CODEOWNERS`](CODEOWNERS) 列出的模块
  （当前 12 个，如 `contract.py`、`planner.py`、`goalrun.py`、`governance.py`、
  `verdict.py`、`evidence.py`、`taskstore.py`、`workflow.py`、`registry.py`、
  `mcp.py`、`adapters.py`、`events.py`）；
- `.github/workflows/`；
- `docs/PUBLIC-CONTRIBUTION-GOVERNANCE.md`；
- `pyproject.toml` 的运行时依赖（必须保持 `dependencies = []`）与 `web/package.json`。

其他硬规则：

- **不留凭证字面量。** 测试与示例中的凭证必须在运行时由前缀 + 正文拼接，或使用
  明显占位符；绝不提交完整可用的真实 key，否则会被 GitHub push protection 拦截。
- **不改写历史。** 不用 `reset`、`amend`、`force push`。若 push protection 拦截某次
  提交，**新建一个修正提交**，绝不 amend 已有提交。token 只放 shell 变量，不打印、
  不入库。
- **`docs/design/` 是未跟踪的草稿区**，不要 add、不要提交。
- **代码、测试、文档中不得出现本机绝对路径或个人数据**，一律用相对路径。

## 5. 用真实扫描验证改动

开 PR 前，扫描一个小项目并人工核对输出：

```bash
python run.py scan . --no-report
python run.py scan . --format json          # 检查 schema_version 与 checks.*
python run.py scan . --sarif /tmp/out.sarif # 可选：SARIF 健全性检查
```

核对退出码（`0` 干净、`1` 阻断发现、`4` 未执行完整、`5` 内部错误）。打开 JSON 确认
发现携带真实 rule id 与严重度，且输出中没有绝对路径或密钥字面量泄漏。任何改动输出的
变更都必须保持 schema 与退出码稳定。

## 6. Commit 规范

使用简短、祈使式、Conventional Commits 风格的主题：

```
feat: add SARIF output for batch scans
fix: correct path redaction outside common roots
docs: add MCP server guide
test: cover empty-history aggregate
chore: bump dev dependencies
```

一个 commit 一件事，一个 PR 一件事；不要把功能与格式重排混在一起。

## 7. 提交改动

1. 除拼写/单行修复外，先开 issue。
2. 从默认分支建分支，保持 diff 聚焦。
3. 包含测试；用户可见的改动还要更新 `docs/` 下文档。
4. 运行 `python -m pytest tests -q`，把摘要贴进 PR。
5. 说明**改了什么以及为什么**，以及刻意没有做什么。

PR 检查清单（模板里也有）：

- [ ] `python -m pytest tests -q` 全绿
- [ ] 新行为有测试
- [ ] 若 CLI 或输出变化，文档已更新
- [ ] 没有新增运行时依赖
- [ ] 未触及受保护 kernel / workflows / 治理文档
- [ ] diff 中无绝对路径、token 或个人数据
- [ ] 未使用 `reset` / `amend` / `force push`

## 8. 新增检查

**新密钥模式：** 在 `openproof/secrets_scanner.py` 的 `PATTERNS` 加元组
`(name, regex, Severity, confidence, description)`；按影响而非匹配难易定严重度；
证据走 `redact_secret`；加正向测试（运行时构造的合成值）与反向测试（不能匹配的占位符）；
源码不留完整可用密钥。

**新外部工具：** 用 `find_tool("name")` 探测（缺失 → `SKIPPED` + 安装提示）；
通过 `run_command([...], cwd, timeout=...)` 运行；输出映射为带真实严重度的 `Finding`；
把干净/发现/崩溃超时分别归为 `PASS`/`FAIL`/`ERROR`。只有在真实项目上跑过之后才加入
README 验证矩阵，夹具测试不算。

**新语言：** 在 `openproof/utils.py` 的 `language_of` 加扩展名，在对应分析器分派，
更新 README 覆盖表。没有真实工具的语言必须报 `SKIPPED`，不能静默省略。

## 9. 修改退出码或报告写入器

先读 `docs/` 下的评审文档。`tests/test_exit_codes.py` 固定编号，
`tests/test_report_write.py` 固定失败行为（回滚、清理、退出 `5`）。报告必须在退出码
判定**之前**写入。绝不为改变退出码而丢弃发现。

## 10. 文档

文档里每条命令都必须能在当前 CLI 上运行。无法验证的标为未验证，不要把计划中的
功能写成可用。中英文页面都欢迎，保持现有页面结构。

## 11. 发布流程（维护者）

1. 冻结代码；更新 `CHANGELOG.md`，以及 `pyproject.toml` 和
   `openproof/__init__.py` 中的版本（必须一致）。
2. 运行两个测试运行器。
3. 用 `python -m build` 构建；检查 wheel 与 sdist（无测试、夹具、本地路径、凭证）。
4. 在干净虚拟环境安装 wheel 并跑一次真实扫描。
5. 记录两个产物的 SHA-256；只有在发布就绪评审签字后才打 tag 并发布。
