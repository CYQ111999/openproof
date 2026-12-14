# Developer-community post

Two versions. Post **one** channel at a time, and only after the repository and
release exist. Do not add metrics you cannot show.

---

## English (Show HN / r/programming style)

**Title:** Show HN: OpenProof – local checks for AI-generated code, with honest
"skipped" reporting

**Body:**

Most of the code I review now is partly AI-written, and the review step hasn't
kept up. Two failure modes keep repeating: nothing actually runs, or another
model tells me the diff "looks secure".

I built OpenProof to answer a narrower, checkable question: *what ran against
this change, and what did it find?*

It looks at your git diff (or all source files if there's no repo), runs the
analyzers you already have installed — gitleaks, ruff, bandit, go vet, eslint,
npm audit, pip-audit, osv-scanner, pytest, go test — and writes one Markdown
report plus a versioned JSON file.

The design decision I care about: every check is `PASS`, `WARNING`, `FAIL`,
`SKIPPED` or `ERROR`, and only the first three count as executed. A missing
tool is `SKIPPED`, which lowers coverage and is never reported as a pass. Below
50% coverage with no concrete finding, the overall verdict is `UNKNOWN` rather
than a reassuring `LOW`.

For CI there's a stable exit-code contract: `0` clean, `1` blocking finding,
`2` usage error, `3` scan failed, `4` can't confirm safety, `5` reports not
written. `--fail-on` sets the threshold (default: critical).

Local-first: no account, no telemetry, no upload, no paid API. Core has zero
runtime dependencies. Reports redact local paths by default and secret values
are redacted before they hit a report.

What it doesn't do: it won't find every vulnerability, it isn't a substitute
for a security audit, and it can't check languages it has no tool for. It's
been run on Windows 11 + CPython 3.13 only; Linux/macOS are untested so far.
ESLint integration is unit-tested but hasn't seen a real ESLint binary.

It's a 0.1.0 release candidate, Apache-2.0. I'd especially like feedback on the
exit-code semantics and on the `SKIPPED`-vs-`PASS` model — that's the part I'd
rather get right before adding features.

```bash
python -m pip install openproof-0.1.0rc1-py3-none-any.whl
openproof scan . --output reports
```

---

## 中文（掘金 / V2EX 风格）

**标题：** 做了个本地代码检查工具：AI 写的代码，到底有没有被真正检查过？

用 AI 写代码之后，代码审查反而更难了。要么什么都没跑就直接合并，要么再问一个
模型「这段安全吗」——那是观点，不是证据。

OpenProof 想回答一个更小、更可验证的问题：**这次改动，到底有哪些检查真的跑了，
结果是什么？**

它会看你的 git diff（没有仓库就扫全部源码），调用你本机已经装好的工具
（gitleaks、ruff、bandit、go vet、eslint、npm audit、pip-audit、osv-scanner、
pytest、go test），最后输出一份 Markdown 报告和一份带版本号的 JSON。

核心设计只有一条：每项检查的状态是 `PASS` / `WARNING` / `FAIL` / `SKIPPED` /
`ERROR`，只有前三种算「真的执行过」。工具没装就是 `SKIPPED`，它会拉低覆盖率，
**绝不会被写成通过**。覆盖率低于 50% 且没有具体发现时，总评是 `UNKNOWN`，而不是
一个让人安心的 `LOW`。

给 CI 的退出码是稳定的：`0` 干净、`1` 命中阻断阈值、`2` 用法错误、`3` 扫描失败、
`4` 无法确认安全、`5` 报告写不出来。阈值用 `--fail-on` 调，默认 `critical`。

本地优先：不需要账号、不上传代码、没有遥测、不调用付费 API，核心零运行时依赖。
报告默认脱敏本机路径，密钥在写入报告前就会被遮蔽。

它不做什么：不保证能发现所有漏洞，不能替代专业安全审计，没有对应工具的预言
（语言）就检查不了。目前只在 Windows 11 + CPython 3.13 上实测过，Linux/macOS
还没验证；ESLint 集成只有单测，没跑过真实 ESLint。

0.1.0 RC，Apache-2.0。特别想听两类反馈：退出码的语义是否够清楚，以及
「跳过 ≠ 通过」这个模型在实际项目里会不会太严。

```bash
python -m pip install openproof-0.1.0rc1-py3-none-any.whl
openproof scan . --output reports
```
