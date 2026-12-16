<!-- lang-nav -->
> **Language:** [English](../en/16-pr-mode.md) | 简体中文

# 16. PR 模式：`--since` 与 PR 评论

当一次 PR 只应按其改动来评判，且紧凑 Markdown 评论比完整的 13 节报告更实用时，
使用 PR 模式。

## 16.1 命令

```bash
# 只让指定提交之后变更文件中的发现进入门禁
openproof scan . --since "$BASE_SHA" --fail-on high

# 把同一批真实发现渲染成 PR 评论，输出到 stdout
openproof scan . --since "$BASE_SHA" --format pr-comment --no-report

# 把评论写到本地文件（仍然不调用 GitHub API）
openproof scan . --since "$BASE_SHA" --format pr-comment \
  --comment-output pr-comment.md --no-report
```

`--since` 接受任何能解析成 commit 的表达式（SHA、tag、`HEAD~3`）。变更文件来自
只读的标准库子进程调用：`git diff --name-only <sha>`。

## 16.2 范围如何确定（以及为什么不会踩子目录漏报）

git 返回的变更路径相对**仓库根**。OpenProof 不会把这些路径重新拼到子目录上：
它始终从检测到的仓库根扫描，再按"相对仓库根的变更集合"过滤发现。位置参数即使
传入子目录，也只用于收窄变更集合，绝不作为扫描根。这规避了已知缺陷：在 git
子目录扫描时，`src/` 被再次拼成 `src/src/...`，导致明明有发现却报 0 条。

实现选择"全量扫描后过滤"，而不是另造一套"只扫描这些文件"的路径。理由：既有
发现顺序、脱敏、报告写入和退出码逻辑都保持不变，路径重定位失误也不会静默漏掉
变更文件。

原始与有效计数记录在 `checks.<name>.metrics.since_scope` 和
`checks.git_changes.metrics.since_scope`，便于复核谁被排除。

## 16.3 退出码与边界情况

| 情况 | 结果 |
|---|---|
| 变更文件中有达到/超过阈值的发现 | 退出 `1`；评论门禁 `BLOCK` |
| 有变更文件，但无阻断发现 | 退出 `0`；评论门禁 `ALLOW` |
| 无变更文件 | 退出 `0`；stderr 输出 `no changed files since <sha>`；评论输出 `✅ no new findings.` |
| SHA 无效、tag 不是 commit，或当前不是 git 仓库 | 退出 `2`；stderr 说明原因；不执行扫描 |
| `--comment-output` 指向目录 / 写入失败 | 分别退出 `2` / `5` |

`--since` 与 `--base`、`--baseline`、`--since-baseline` 互斥：四个参数回答的都是
"和什么比较"，组合使用会让门禁语义含糊。不传 `--since` 时，行为与输出 schema
完全不变。

## 16.4 PR 评论格式

评论紧凑且确定：

```markdown
## OpenProof PR review — BLOCK (exit 1)

Scope: `--since 9f3ac1d` · 1 changed file(s) · 1 finding(s) in scope.
Gate threshold: `critical`.

- 🔴 **CRITICAL** `aws_access_key` — `src/app.py:1` — AWS access key id (pattern: aws_access_key)

Gate: **BLOCK** (exit 1) — 1 finding(s) at or above CRITICAL.
```

干净/无新增时：

```markdown
## OpenProof PR review — ALLOW (exit 0)

Scope: `--since 9f3ac1d` · 0 changed file(s) · 0 finding(s) in scope.
Gate threshold: `critical`.

✅ no new findings.

Gate: **ALLOW** (exit 0) — no finding reached the blocking threshold.
```

每一行都来自真实发现。严重度图标为 `🔴 CRITICAL`、`🟠 HIGH`、`🟡 MEDIUM`、
`🔵 LOW`、`⚪ INFO`。消息复用 JSON/Markdown 报告的密钥脱敏，路径复用隐私层：
即使加 `--include-path`，也不会输出密钥字面量或本机绝对路径。`stdout` 只有评论
本身，门禁行送到 stderr。

OpenProof 绝不调用 GitHub API、不写 workflow、不自动发评论。是否把文本交给
`gh pr comment`、机器人或状态检查，由你的 workflow 决定。diff → comment →
fail-level 的结构借鉴 reviewdog/reviewdog（MIT）；未复制上游源码。见
[采用登记册](../research/OPEN-SOURCE-ADOPTION-REGISTER.md) §14。

## 16.5 测试

`tests/test_pr_mode.py` 建立真实临时 git 仓库：先提交干净文件，再提交含真实形态
AWS key 的文件，其中一个用例再提交另一子目录中的 GitHub token。测试覆盖变更文件
过滤、无变更与无效 SHA、互斥、子目录安全性、评论内容、脱敏与干净评论输出。
