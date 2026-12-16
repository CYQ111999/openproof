<!-- lang-nav -->
> **Language:** English | [简体中文](../zh/17-agent-hook.md)

# 17. Agent verification hook (pre-commit)

Use this when an AI agent (or a human) edits code and you want the commit
itself to be the enforcement point: no accepted commit without a local scan of
the files changed in that round.

## 17.1 Install explicitly

```bash
cd your-project
openproof install-hook                 # opt in, once
openproof install-hook --fail-on high  # optional: stricter threshold
openproof install-hook --uninstall     # reversible
openproof install-hook --repo /path/to/other/worktree
```

Nothing is installed during a scan. OpenProof never rewrites your `.git/hooks`
unless you run `install-hook` yourself. The command writes only
`<git hooks dir>/pre-commit`, and only when no such file exists. If a hook
already exists, install exits `2` and leaves it untouched — chain OpenProof
from your own hook instead of overwriting it. Uninstall removes only a file
containing OpenProof's markers; a foreign hook is never deleted.

The installed script is short and auditable:

```sh
#!/bin/sh
# >>> OpenProof agent verification hook (managed) >>>
# Managed by openproof install-hook; do not edit this block.
# Reversible with: openproof install-hook --uninstall
exec openproof hook --fail-on critical "$@"
# <<< OpenProof agent verification hook (managed) <<<
```

Requires the `openproof` console script on `PATH` in the environment where git
runs hooks (your normal shell CI job is enough).

## 17.2 What runs at commit time

`openproof hook` does not reimplement scanning. It calls the existing PR-mode
path with `HEAD` as the base:

```
openproof scan . --since HEAD --format pr-comment --no-report
```

Consequences:

- Changed files come from `git diff --name-only HEAD` via stdlib `subprocess`;
  files outside that set cannot block or be reported.
- The scan always starts at the **repository root**. Git paths are
  repo-root-relative; the known sub-directory silent-miss bug is therefore
  avoided by the same code that fixes `--since`.
- Findings are redacted by the same privacy and secret-redaction layer as every
  other report. stdout/stderr carry no absolute local path and no credential
  literal.
- No report files are written, no GitHub API call is made, nothing is uploaded.
- On an initial commit there is no `HEAD`; the whole tracked tree is scanned,
  because every file in it is new.

## 17.3 Gate behaviour

| Situation | Exit | `git commit` |
|---|---|---|
| Finding at or above `--fail-on` | `1` | rejected |
| Clean / all findings out of scope | `0` | proceeds |
| Not a git work tree, bad hook state | `2` | rejected |
| Scan crash | `3` | rejected |
| Audit cannot confirm safety | `4` | rejected |

The threshold is embedded in the installed script at install time. Change it
by uninstalling and reinstalling with a different `--fail-on`. `--fail-on none`
disables only the findings gate; an errored check still produces a non-zero
exit, so a broken scanner can never look like a clean commit.

## 17.4 Scope and limits

- A pre-commit hook is local. Teammates must install it themselves; CI remains
  the authoritative gate. Add the composite action (§14.1 of the README) to the
  workflow if you need a server-side guarantee.
- `--since HEAD` follows git's diff semantics: staged and unstaged tracked
  changes are both included; untracked files are included once staged.
- The hook reads git only through `rev-parse` / `diff`; it does not add, commit,
  stash or push.
- Skipping with `git commit --no-verify` is git's own escape hatch, not an
  OpenProof bypass to pretend otherwise.

The hook idea is borrowed from pre-commit/pre-commit (MIT). No upstream source
was copied; see the [adoption register](../../research/OPEN-SOURCE-ADOPTION-REGISTER.md)
§15.
