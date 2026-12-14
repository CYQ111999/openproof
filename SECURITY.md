# Security Policy

[English](#english) | [简体中文](#简体中文)

<a id="english"></a>

## Supported versions

| Version | Supported |
|---|---|
| `0.1.0rc1` (current release candidate) | yes — fixes land on the default branch |
| anything older | no |

OpenProof is a pre-1.0 project. There are no long-term support branches and no
backports to older releases.

## Reporting a vulnerability

**Do not open a public issue for a security problem.**

Once this repository is published, use GitHub's **private vulnerability
reporting**:

> Security tab → Report a vulnerability

That channel is private to the maintainers until an advisory is published. If
the repository is not yet public, there is no reporting channel — please wait
until it is, rather than disclosing the issue in public.

Include, as far as you can:

- affected version (`openproof --version`) and Python version;
- operating system;
- a minimal reproduction: the command, a small project layout, and the observed
  behaviour;
- impact: what an attacker gains, and what preconditions are needed;
- whether the issue requires scanning an untrusted repository.

Please give a reasonable amount of time for a fix before any public write-up.
This is a small project without a paid security team, so no fixed response
time is promised; reports are read and triaged on a best-effort basis. There is
no bug bounty.

## Scope

In scope — defects in OpenProof's own code:

| Area | Example |
|---|---|
| Command execution | injecting extra arguments or shell syntax through a scanned path, file name, branch name, or `package.json` script |
| Test runner safety | a command that passes the allowlist but can mutate the scanned project or the host |
| Report writing | writing outside `--output`, following a symlink, overwriting an unrelated file, leaving a partially written pair |
| Privacy | a local absolute path, home directory or username that survives redaction in a default report |
| Secret handling | a secret value that reaches a report, terminal output, or an error message in clear text |
| Denial of service | a scanned repository that makes OpenProof hang or exhaust memory beyond the documented caps |

Out of scope:

- **A finding the analyzers missed.** OpenProof reports what local tools
  returned; it does not claim completeness. "It did not detect X" is a
  detection gap, not a vulnerability in OpenProof — unless a check reported
  `PASS` when the tool actually failed, which *is* in scope.
- Vulnerabilities in `gitleaks`, `ruff`, `bandit`, `pip-audit`, `osv-scanner`,
  `npm`, `go`, `pytest` or `eslint`. Report those upstream.
- The security of the code you scanned. OpenProof is not a certification.
- Missing hardening that requires an already-compromised machine (for example,
  a malicious binary earlier on `PATH`).

## Security design (what the code tries to guarantee)

- **Read-only git.** Only `git status`, `git diff`, `git rev-parse` are used.
  No `add`, `commit`, `push`, `checkout`, `stash`.
- **No shell.** Every subprocess is an argv list; `shell=True` is never used.
- **Fixed allowlist.** Only known tools are executed. A script discovered in the
  scanned project is not run unless it is a recognised test runner invocation.
- **Test safety filter.** `install`, `deploy`, `migrate`, `clean`, `curl`,
  shell chaining and similar are refused; npm `pre*`/`post*` hooks and a
  `script-shell` override in `.npmrc` cause the test check to be skipped.
- **Hard timeouts.** Every subprocess has one (10 s–240 s); a timeout is
  `ERROR`, never `PASS`.
- **Path privacy on by default.** Reports contain placeholders instead of local
  absolute paths; `--include-path` is an explicit opt-out.
- **Secret redaction.** Values are redacted at creation and again over all
  free-text fields before output.
- **Bounded report writing.** Two fixed filenames, staged with `fsync` +
  `os.replace`, rolled back on partial failure, temporary files always removed.

Known limits are listed in the README (`Known limitations`) and in
[`docs/user-guide/en/13-privacy.md`](docs/user-guide/en/13-privacy.md). The POSIX
path-redaction gap outside common roots is the most relevant one.

## If you find a leaked secret in a report

1. Rotate the credential first — assume it is compromised.
2. Reproduce with `--include-path` absent (the default) and note which field
   still contains it.
3. Report it through the private channel with the report snippet, after
   redacting the value yourself.

## No certification

OpenProof has **not** been audited by a third party. Nothing in this repository
should be read as a security certification, a compliance attestation, or a
guarantee that scanned code is safe.


---

<a id="简体中文"></a>

# 安全策略

[English](#english) | [简体中文](#简体中文)

## 支持的版本

| 版本 | 是否支持 |
|---|---|
| `0.1.0rc1`（当前发布候选版） | 是——修复落在默认分支上 |
| 更早版本 | 否 |

OpenProof 是 1.0 之前的项目。没有长期支持分支，也不向旧版本回填修复。

## 报告漏洞

**不要为安全问题开公开 issue。**

仓库发布后，请使用 GitHub 的**私密漏洞报告**：

> Security 选项卡 → Report a vulnerability

在公告发布之前，该通道仅维护者可见。如果仓库尚未公开，则没有报告通道——
请等它公开，而不要公开披露问题。

请尽可能提供：

- 受影响的版本（`openproof --version`）和 Python 版本；
- 操作系统；
- 最小复现：命令、小项目结构，以及观察到的行为；
- 影响：攻击者能获得什么，需要哪些前提条件；
- 该问题是否需要扫描不受信任的仓库。

请在公开披露前给出合理的修复时间。这是一个小项目，没有付费安全团队，
因此不承诺固定响应时间；报告会尽力阅读和分级。没有漏洞赏金。

## 范围

范围内——OpenProof 自身代码中的缺陷：

| 领域 | 示例 |
|---|---|
| 命令执行 | 通过被扫描路径、文件名、分支名或 `package.json` 脚本注入额外参数或 shell 语法 |
| 测试运行器安全 | 通过允许清单但能改动被扫描项目或宿主机的命令 |
| 报告写入 | 写到 `--output` 之外、跟随符号链接、覆盖无关文件、留下写了一半的一对文件 |
| 隐私 | 默认报告中仍有本机绝对路径、主目录或用户名未被脱敏 |
| 密钥处理 | 密钥值以明文进入报告、终端输出或错误消息 |
| 拒绝服务 | 被扫描仓库让 OpenProof 挂起或耗尽超出文档上限的内存 |

范围外：

- **分析器漏掉的发现。** OpenProof 报告本地工具返回的内容，不声称完整性。
  "它没检测到 X"是检测缺口，不是 OpenProof 的漏洞——除非某项检查在工具实际
  失败时报告了 `PASS`，那**属于**范围内。
- `gitleaks`、`ruff`、`bandit`、`pip-audit`、`osv-scanner`、`npm`、`go`、
  `pytest` 或 `eslint` 中的漏洞。请向它们的上游报告。
- 你扫描的代码自身的安全性。OpenProof 不是认证。
- 需要一台已被攻陷机器才能实现的加固缺失（例如 `PATH` 上更靠前的恶意二进制）。

## 安全设计（代码试图保证什么）

- **只读 git。** 只用 `git status`、`git diff`、`git rev-parse`。不用
  `add`、`commit`、`push`、`checkout`、`stash`。
- **不用 shell。** 每个子进程都是 argv 列表；绝不用 `shell=True`。
- **固定允许清单。** 只执行已知工具。被扫描项目里发现的脚本不会运行，除非
  它是受认可的运行器调用。
- **测试安全过滤。** `install`、`deploy`、`migrate`、`clean`、`curl`、shell
  链式操作等会被拒绝；npm `pre*`/`post*` 钩子以及 `.npmrc` 中的
  `script-shell` 覆盖会让测试检查跳过。
- **硬超时。** 每个子进程都有超时（10–240 秒）；超时是 `ERROR`，不是 PASS。
- **路径隐私默认开启。** 报告用占位符替代本机绝对路径；`--include-path`
  是显式退出该保护。
- **密钥脱敏。** 值在生成处脱敏，输出前再对所有自由文本字段脱敏一遍。
- **受控报告写入。** 两个固定文件名，用 `fsync` + `os.replace` 暂存，部分
  失败时回滚，临时文件总是删除。

已知限制列在 README（`Known limitations`）和
[`docs/user-guide/zh/13-privacy.md`](docs/user-guide/zh/13-privacy.md) 中。
最常见的是 POSIX 上常见根目录之外的路径脱敏缺口。

## 如果你在报告中发现泄露的密钥

1. 先轮换凭据——假定它已泄露。
2. 在不带 `--include-path`（默认）的情况下复现，并指出哪个字段仍含有它。
3. 自行脱敏该值后，通过私密通道连同报告片段一起报告。

## 不作认证

OpenProof **未**经过第三方审计。本仓库中的任何内容都不应被解读为安全认证、
合规证明，或对被扫描代码安全的保证。
