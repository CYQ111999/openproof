<!-- lang-nav -->
> **Language:** English | [简体中文](../zh/16-pr-mode.md)

# 16. PR mode: `--since` and PR comments

Use PR mode when a pull request should be judged only on what it changed, and
when a compact Markdown comment is more useful than the full 13-section report.

## 16.1 Commands

```bash
# gate only on findings in files changed since BASE_SHA
openproof scan . --since "$BASE_SHA" --fail-on high

# render the same real findings as a PR comment on stdout
openproof scan . --since "$BASE_SHA" --format pr-comment --no-report

# write the comment to a local file (still no GitHub API call)
openproof scan . --since "$BASE_SHA" --format pr-comment \
  --comment-output pr-comment.md --no-report
```

`--since` accepts any committish that resolves to a commit (SHA, tag,
`HEAD~3`). Changed files come from a read-only stdlib call:
`git diff --name-only <sha>`.

## 16.2 How scope is chosen (and why no sub-directory miss)

Git reports changed paths relative to the **repository root**. OpenProof does
not rebase those paths onto a sub-directory: it always scans from the detected
repo root and then filters findings by the repo-root-relative changed set. If
you pass a sub-directory as the positional path, it is used only as a filter on
that set, never as the scan root. This avoids the known defect where scanning a
git sub-directory reported zero findings because `src/` was joined onto
`src/src/...`.

The implementation scans full source and filters afterwards instead of
inventing a separate "scan only these files" route. Reason: the existing
discovery order, redaction, report writing and exit-code logic stay unchanged,
so a path-normalization mistake cannot silently drop a changed file.

Raw and effective counts are recorded in
`checks.<name>.metrics.since_scope` and
`checks.git_changes.metrics.since_scope` so a reviewer can audit what was
excluded.

## 16.3 Exit codes and edge cases

| Situation | Result |
|---|---|
| Changed files with an at-or-above-threshold finding | exit `1`; comment gate `BLOCK` |
| Changed files, no blocking finding | exit `0`; comment gate `ALLOW` |
| No changed files | exit `0`; stderr says `no changed files since <sha>`; comment says `✅ no new findings.` |
| Invalid SHA, tag that is not a commit, or non-git directory | exit `2`; stderr explains; no scan runs |
| `--comment-output` points at a directory / write fails | exit `2` / `5` respectively |

`--since` is mutually exclusive with `--base`, `--baseline` and
`--since-baseline`. These flags all answer "what do we compare against", so
combining them would make the gate ambiguous. Without `--since`, OpenProof's
behavior and output schema are unchanged.

## 16.4 PR comment format

The comment is compact and deterministic:

```markdown
## OpenProof PR review — BLOCK (exit 1)

Scope: `--since 9f3ac1d` · 1 changed file(s) · 1 finding(s) in scope.
Gate threshold: `critical`.

- 🔴 **CRITICAL** `aws_access_key` — `src/app.py:1` — AWS access key id (pattern: aws_access_key)

Gate: **BLOCK** (exit 1) — 1 finding(s) at or above CRITICAL.
```

Clean / no-new case:

```markdown
## OpenProof PR review — ALLOW (exit 0)

Scope: `--since 9f3ac1d` · 0 changed file(s) · 0 finding(s) in scope.
Gate threshold: `critical`.

✅ no new findings.

Gate: **ALLOW** (exit 0) — no finding reached the blocking threshold.
```

Every row comes from a real finding. Severity icons are `🔴 CRITICAL`,
`🟠 HIGH`, `🟡 MEDIUM`, `🔵 LOW`, `⚪ INFO`. Messages pass through the same
secret redaction as JSON/Markdown reports, and paths pass through the same
privacy layer: no credential literal, no absolute local path, even if you add
`--include-path`. `stdout` contains only the comment; the gate line goes to
stderr.

OpenProof never calls the GitHub API, writes a workflow, or posts a comment.
Your workflow decides whether to pass the text to `gh pr comment`, a bot, or a
status check. The diff → comment → fail-level structure was inspired by
reviewdog/reviewdog (MIT); no upstream source was copied. See
[adoption register](../research/OPEN-SOURCE-ADOPTION-REGISTER.md) §14.

## 16.5 Tests

`tests/test_pr_mode.py` builds real temporary git repositories: a clean commit,
then a commit with a real-looking AWS key, then (in one case) a commit with a
GitHub token in a different sub-directory. It asserts changed-file filtering,
no-change and invalid-SHA behavior, mutual exclusion, sub-directory safety,
comment content, redaction and clean-comment output.
