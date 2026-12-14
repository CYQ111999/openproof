# Launch FAQ (prepared, not published)

[English](#faq-english) | [简体中文](#faq-简体中文)

<a id="faq-english"></a>

Short answers for the first public release. All statements are about the
local `0.1.0rc1` candidate. Nothing here assumes the repository, release or
PyPI package already exists.

## What is OpenProof?

A local-first verification helper for AI-generated or AI-edited code. It runs
local tools against the files you changed and reports what actually ran.
It is not a security guarantee.

## How is it different from a vulnerability scanner?

Most scanners must be installed on every developer machine and can report a
green result when a tool is missing. OpenProof marks a missing tool
`SKIPPED`, never `PASS`, and lowers coverage. It orchestrates existing free
tools; it does not replace them or a human review.

## Does it upload code or call an AI model?

No. The core makes no network calls and has no runtime dependencies. Optional
analyzers you install yourself may query advisory databases (for example
`pip-audit`, `osv-scanner`, `npm audit`). Their network use is described in
the user guide and in the report.

## Which operating systems are supported?

Declared: Python 3.9+, Windows/macOS/Linux as a pure-Python package.
**Actually executed for this release candidate:** Windows 11 + CPython
3.13.14 only. Linux, macOS and Python 3.9–3.12 are not verified; do not claim
otherwise in launch copy.

## Why does my report say `UNKNOWN` and `SKIPPED`?

`SKIPPED` means a check did not run. `UNKNOWN` means fewer than half of the
gate checks executed and there was no concrete finding. Neither is a pass.
Install the missing analyzers or accept the lower coverage; do not present
`UNKNOWN` as clean.

## Why did the scan exit `1` on a test file with a fake key?

Because a structurally valid key shape is still a `CRITICAL` finding to the
detector. OpenProof never ignores `tests/` or `fixtures/` globally. If a
repository has known synthetic fixtures, use a precise project-local baseline
(path + SHA-256 of the source line + reason), not a directory-wide allowlist.

## What is the baseline, and why is the fingerprint not a signature?

The baseline is a local opt-in file listing exact known test fixtures.
`baseline_file_sha256` is the SHA-256 of the file bytes that were read, so a
reviewer can spot drift. It is **not** a digital signature: anyone can compute
a SHA-256 for a file they wrote. Review baseline changes in code review.

## Can I disable the baseline?

Yes: `openproof scan . --no-baseline`. It loads no baseline entries even if
the file exists, and reports `disabled` with `acknowledged 0`.

## How do I use this in CI?

Use the exit code: `0` continue, `1` blocking finding, `2` usage error,
`3` scan failed, `4` safety not confirmed, `5` reports not written. Add
`--fail-on` to set the severity threshold and `--fail-on-incomplete` if a
skipped check must fail the job. A complete workflow example is in
`docs/user-guide/en/12-ci-cd.md`; it has been YAML-parsed locally but **not**
run on GitHub Actions.

## Does a passing scan mean the code is safe?

No. It means the checks that actually ran did not produce a finding at or
above the configured threshold. Coverage may be low, tools may be missing,
and no static tool finds every vulnerability. Human code review is still
required.

## Where do I report problems?

After the repository is published: GitHub Issues, using the prepared bug
template. Security vulnerabilities must go through `SECURITY.md`, not a
public issue. Until publication, the project remains local-only.


---

<a id="faq-简体中文"></a>

# 发布常见问题（已准备，未发布）

[English](#faq-english) | [简体中文](#faq-简体中文)

首次公开发布的简短问答。所有说法都针对本地的 `0.1.0rc1` 候选版。
本文不假设仓库、发布版或 PyPI 包已经存在。

## OpenProof 是什么？

一个面向 AI 生成或 AI 编辑代码的本地优先验证助手。它对你改动过的文件运行
本地工具，并报告哪些检查真正运行过。它不是安全保证。

## 它和漏洞扫描器有什么不同？

多数扫描器必须装在每台开发者机器上，且工具缺失时仍可能报告绿灯。OpenProof
把缺失的工具标为 `SKIPPED`，绝不是 `PASS`，并降低覆盖率。它编排已有的免费
工具；既不替代它们，也不替代人工评审。

## 它会上传代码或调用 AI 模型吗？

不会。核心不发起网络调用，也没有运行时依赖。你自己安装的可选分析器可能会
查询公告数据库（如 `pip-audit`、`osv-scanner`、`npm audit`）。它们的网络行为
在用户指南和报告中有说明。

## 支持哪些操作系统？

声明支持：Python 3.9+，作为纯 Python 包支持 Windows/macOS/Linux。
**本发布候选版实际运行过：** 仅 Windows 11 + CPython 3.13.14。
Linux、macOS 和 Python 3.9–3.12 未验证；发布文案不得另作声称。

## 为什么报告显示 `UNKNOWN` 和 `SKIPPED`？

`SKIPPED` 表示某项检查没有运行。`UNKNOWN` 表示门禁检查执行比例不到一半，
且没有具体发现。两者都不是通过。请安装缺失的分析器，或接受较低的覆盖率；
不要把 `UNKNOWN` 说成"干净"。

## 为什么扫描在一个含假 key 的测试文件上退出 `1`？

因为对检测器来说，结构合法的 key 形状仍是 `CRITICAL` 发现。OpenProof 从不
全局忽略 `tests/` 或 `fixtures/`。如果仓库有已知的合成夹具，请使用精确的项目
本地 baseline（路径 + 源码行 SHA-256 + 理由），而不是目录级允许清单。

## baseline 是什么？为什么指纹不是签名？

baseline 是一个本地选择加入的文件，列出精确的已知测试夹具。
`baseline_file_sha256` 是实际读取到的文件字节的 SHA-256，便于复核者发现漂移。
它**不是**数字签名：任何人都能为自己写的文件计算 SHA-256。请在代码评审中
审查 baseline 的变更。

## 我能禁用 baseline 吗？

可以：`openproof scan . --no-baseline`。即使文件存在，它也不加载任何 baseline
记录，并报告 `disabled` 且 `acknowledged 0`。

## 我怎么在 CI 里用它？

使用退出码：`0` 继续、`1` 命中阻断项、`2` 用法错误、`3` 扫描失败、
`4` 未确认安全、`5` 报告未写入。用 `--fail-on` 设置严重度阈值；如果某项被
跳过的检查必须让作业失败，加 `--fail-on-incomplete`。完整工作流示例见
`docs/user-guide/zh/12-ci-cd.md`；它做过本地 YAML 解析，但**尚未**在
GitHub Actions 上运行。

## 扫描通过是否意味着代码安全？

不意味着。它只表示实际运行的检查没有产生达到或超过所配置阈值的发现。
覆盖率可能很低，工具可能缺失，且没有静态工具能发现所有漏洞。仍需人工
代码评审。

## 我去哪里报告问题？

仓库发布后：GitHub Issues，使用已准备的 bug 模板。安全漏洞必须走
`SECURITY.md`，而不是公开 issue。发布之前项目仅保存在本地。
