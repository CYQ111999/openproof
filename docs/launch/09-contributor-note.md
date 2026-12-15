# Contributor note

[English](#note-english) | [简体中文](#note-简体中文)

<a id="note-english"></a>

OpenProof is public at https://github.com/CYQ111999/openproof and accepts
contributions under the scope and merge rules linked below. This note describes
what a contributor will be asked to do.

## Where the rules live

See [`CONTRIBUTING.md`](../../CONTRIBUTING.md) for the full guide. The short
version:

1. Open an issue describing the change before a large PR.
2. Keep the core standard-library-only; new runtime dependencies need an
   explicit decision.
3. Add or update tests for any behaviour change. The suite must stay green.
4. Never weaken an existing test to make a run pass.
5. Do not add global ignores for `tests/` or `fixtures/`. If a synthetic
   secret needs an exception, use a precise project-local baseline entry
   (path + SHA-256 of the source line + reason).
6. Never add claims about security guarantees, universal platform support or
   community adoption that the repository cannot evidence.

## Useful commands

```bash
python -m pip install -e ".[dev]"
python -m unittest discover -s tests
python -m pytest tests -q
python run.py scan . --output .tmp-check
```

## Review focus

Reviewers should check: does the change preserve the honest status vocabulary
(`PASS` / `WARNING` / `FAIL` / `SKIPPED` / `ERROR`)? Does it keep reports
redacted by default? Does it leave exit codes and the JSON schema stable, or
document a deliberate breaking change? Changes that suppress a finding must
record the reason in the report.

Security reports: [`SECURITY.md`](../../SECURITY.md), not a public issue.


---

<a id="note-简体中文"></a>

# 贡献者说明

[English](#note-english) | [简体中文](#note-简体中文)

OpenProof 已在 https://github.com/CYQ111999/openproof 公开，并按下列规则接受贡献。
本文说明对贡献者的要求。

## 规则在哪里

完整指南见 [`CONTRIBUTING.md`](../../CONTRIBUTING.md)。简版：

1. 在发起大型 PR 前，先开 issue 描述改动。
2. 核心保持只用标准库；新增运行时依赖需要明确决策。
3. 任何行为改动都要新增或更新测试。测试套件必须保持全绿。
4. 绝不为让运行通过而弱化已有测试。
5. 不要为 `tests/` 或 `fixtures/` 添加全局忽略。如果合成密钥需要例外，
   请使用精确的项目本地 baseline 记录（路径 + 源码行 SHA-256 + 理由）。
6. 不要添加仓库无法证明的安全保证、全平台支持或社区采用的说法。

## 有用的命令

```bash
python -m pip install -e ".[dev]"
python -m unittest discover -s tests
python -m pytest tests -q
python run.py scan . --output .tmp-check
```

## 评审重点

评审者应检查：改动是否保持了诚实的用语体系
（`PASS` / `WARNING` / `FAIL` / `SKIPPED` / `ERROR`）？是否让报告默认保持
脱敏？是否让退出码和 JSON schema 保持稳定，或记录了一处刻意的破坏性变更？
抑制某项发现的改动必须在报告中记录理由。

安全报告走 [`SECURITY.md`](../../SECURITY.md)，不要走公开 issue。
