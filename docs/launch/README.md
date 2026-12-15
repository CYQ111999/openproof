# Launch materials / 发布准备材料

[English](#english) | [简体中文](#简体中文)

<a id="english"></a>

The repository at https://github.com/CYQ111999/openproof is **public**; these
materials are ready to use. No `git tag` or formal release exists yet — see
[`PUBLIC-CONTRIBUTION-GOVERNANCE.md` §7](../PUBLIC-CONTRIBUTION-GOVERNANCE.md)
before creating one.

| File | Use |
|---|---|
| `01-one-liner.md` | short descriptions for a bio, index or directory listing |
| `02-repo-description.md` | the GitHub "About" field (≤350 characters) |
| `03-topics.md` | recommended repository topics |
| `04-project-intro.md` | long-form English introduction (blog / README "why") |
| `10-project-intro-zh.md` | Chinese project introduction, prepared locally |
| `05-first-release-notes.md` | release notes for `v0.1.0rc1` |
| `06-community-post.md` | developer-community post (forum / HN / 掘金) |
| `07-demo-script.md` + `demo.sh` | a runnable five-minute demo |
| `08-faq.md` | accurate answers for common first-release questions |
| `09-contributor-note.md` | short contributor summary; full rules in `CONTRIBUTING.md` |

## Claims policy

Every claim in these files must be traceable to implemented, verified behaviour.
The following sentences are **banned** because they are false:

- "finds all vulnerabilities" / "catches every secret"
- "guarantees your code is safe"
- "replaces a professional security audit"
- "works on Windows, macOS and Linux" (only Windows 11 + CPython 3.13 was run)
- "battle-tested" / "used by N developers" / "production-ready"
- "SOC 2" / "certified" / "audited" (no third-party audit exists)

Allowed framing: *runs real local tools, records what actually ran, refuses to
call a skipped check a pass, gives CI a stable exit code.*

---

<a id="简体中文"></a>

# 发布准备材料

[English](#english) | [简体中文](#简体中文)

仓库 https://github.com/CYQ111999/openproof 已**公开**，本目录材料可直接使用。
目前尚无 `git tag` 或正式 release；创建前请先按
[`PUBLIC-CONTRIBUTION-GOVERNANCE.md` §7](../PUBLIC-CONTRIBUTION-GOVERNANCE.md) 签字。

| 文件 | 用途 |
|---|---|
| `01-one-liner.md` | 用于简介、索引或目录列表的短描述 |
| `02-repo-description.md` | GitHub "About" 字段（≤350 字符） |
| `03-topics.md` | 推荐的仓库 topics |
| `04-project-intro.md` | 英文长篇介绍（博客 / README "why"） |
| `10-project-intro-zh.md` | 中文项目介绍，本地准备稿 |
| `05-first-release-notes.md` | `v0.1.0rc1` 发布说明 |
| `06-community-post.md` | 开发者社区帖（论坛 / HN / 掘金） |
| `07-demo-script.md` + `demo.sh` | 可运行的五分钟演示 |
| `08-faq.md` | 首发常见问题的准确回答（中英双语） |
| `09-contributor-note.md` | 贡献者简短说明（中英双语）；完整规则见 `CONTRIBUTING.md` |

## 用词政策

这些文件中的每条说法都必须能追溯到已实现、已验证的行为。以下句子被**禁止**，
因为它们不实：

- "finds all vulnerabilities" / "catches every secret"（发现所有漏洞 / 抓到每个密钥）
- "guarantees your code is safe"（保证你的代码安全）
- "replaces a professional security audit"（替代专业安全审计）
- "works on Windows, macOS and Linux"（只运行过 Windows 11 + CPython 3.13）
- "battle-tested" / "used by N developers" / "production-ready"（久经考验 / N 个开发者使用 / 生产就绪）
- "SOC 2" / "certified" / "audited"（认证 / 已审计——没有第三方审计）

允许的措辞：*运行真实的本地工具，记录哪些检查真正运行过，拒绝把跳过的检查
称为通过，给 CI 一个稳定的退出码。*
