# One-line descriptions

Pick by context. All of them are accurate for `0.1.0rc1`.

## English

**Primary**

> OpenProof runs real local security checks on the code you changed and tells
> you what actually passed — and what never ran.

**Shortest (≤ 60 chars)**

> Local-first verification for AI-generated code.

**Emphasis on honesty**

> A local code scanner that refuses to call a skipped check a pass.

**Emphasis on CI**

> Local security checks for AI-generated code, with a CI gate that can't be
> fooled by a missing tool.

**Emphasis on privacy**

> Verify AI-written code without uploading it anywhere.

## 中文

**主推**

> OpenProof 在本地对你改动的代码跑真实检查，并如实告诉你哪些通过、哪些根本
> 没跑。

**最短**

> 本地优先的 AI 生成代码验证工具。

**强调诚实**

> 一个拒绝把「跳过」说成「通过」的本地代码扫描器。

**强调 CI**

> 给 AI 生成代码加一道本地检查，并给 CI 一个不会被「缺工具」骗过的退出码。

## Notes

- "Local-first" is the differentiator; keep it in the primary line.
- Do not say "AI-powered" — OpenProof deliberately uses no AI at runtime.
- Do not say "security scanner" alone; it also runs tests and dependency audits,
  and it is not a replacement for one.
