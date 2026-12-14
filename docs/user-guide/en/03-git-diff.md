<!-- lang-nav -->
> **Language:** English | [简体中文](../zh/03-git-diff.md)

# 3. Git diff scanning

By default OpenProof scans **what changed**, not the whole repository. This page
explains exactly which changes count, and how to widen the window.

## 3.1 What is collected

OpenProof runs three read-only git commands (`git status`, `git diff`) and
merges the results:

| Source | Command | Includes |
|---|---|---|
| Working tree + index | `git status --porcelain=v1 -z --untracked-files=all` | modified, staged, added, renamed, deleted, **untracked** files |
| Base comparison | `git diff --name-status -z <base>...HEAD` | committed changes since the merge base with `<base>` |

Nothing is staged, committed or written. `git add`, `git commit` and
`git push` are never invoked.

Paths are parsed NUL-delimited, so spaces, Chinese characters and other
non-ASCII bytes are handled correctly. Duplicate paths (staged *and* modified)
collapse into one entry.

## 3.2 Typical workflows

```bash
# 1. check uncommitted work
openproof scan .

# 2. check a feature branch against main (committed + uncommitted)
openproof scan . --base main

# 3. check a single commit range: diff against a tag
openproof scan . --base v1.4.0
```

`--base` accepts any committish that `git rev-parse --verify` accepts: branch,
tag, or SHA. If it cannot be resolved, OpenProof does **not** fail the scan; it
records `Base '<name>' not found; compared working tree only.` in the report and
continues with the working tree. A base starting with `-` is rejected outright,
because it would be parsed as a git option.

## 3.3 When there is nothing to diff

| Situation | Behaviour |
|---|---|
| Clean tree, no `--base` | Falls back to **all source files** in the project root. Summary: `Working tree clean; scanned all N source file(s) as fallback`. |
| Not a git repository | Same fallback. Summary: `Not a git repository; scanned all N source file(s) instead`. |
| `git` not installed | Same fallback, with a note that git was unavailable. |
| No scannable files either | `No changed files and no scannable source files found`; coverage is 0. |

The fallback is always recorded in section 3 and section 13 of the report, so a
reader can tell a diff scan from a whole-project scan.

## 3.4 Excluded from the diff

| Excluded | Why | Recorded as |
|---|---|---|
| Binary files | not text, cannot be secret-scanned meaningfully | `excluded_binary` count |
| Files > 2 MiB | avoids loading huge blobs | `excluded_oversized` count |
| More than 500 changed files | avoids pathological repositories | note: `Only first 500 changed files analyzed` |
| OpenProof's own reports | avoids scanning its own output | silently skipped |

Deleted files appear in the change list but have no content to read, so they
produce no findings.

## 3.5 Practical example

```bash
git init
printf 'def add(a, b):\n    return a + b\n' > calc.py
git add calc.py && git commit -m "initial"

# now introduce a leaked key
printf 'TOKEN = "ghp_%s"\n' "$(python -c "print('a'*36)")" >> calc.py

openproof scan . --base HEAD --output reports
```

Section 3 of the report lists `calc.py` once (modified), and the secret check
scans that file only. Remove the line and re-run: the tree is clean, so the
scan falls back to all source files — and says so.

## 3.6 Scanning another repository

```bash
openproof scan /path/to/repo --output ./reports
```

The diff is computed in `/path/to/repo`; the reports go to `./reports` relative
to **your current directory**. `project_path` in the report is redacted by
default.

## 3.7 CI usage

In CI the checkout is usually clean and you want the PR's changes:

```bash
git fetch origin main --depth=1
openproof scan . --base origin/main --fail-on high
```

Shallow clones without a merge base make the three-dot diff fail; OpenProof then
retries with `base..HEAD`. If both fail, the failure is recorded in the report
rather than silently reported as "no changes".

Next: [non-git projects](04-non-git-projects.md).
