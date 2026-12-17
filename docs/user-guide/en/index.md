<!-- lang-nav -->
> **Language:** English | [简体中文](../zh/index.md)

# OpenProof User Guide

This guide is for someone who has never seen OpenProof before. It assumes you
can run `python` and, for some pages, `git`, but nothing else.

Every command on these pages was checked against the actual CLI of
`0.1.0rc1` (`openproof scan --help`). If a flag is not listed in
[11-cli-reference.md](11-cli-reference.md), it does not exist.

## Reading order

| # | Page | Read it when |
|---|---|---|
| 1 | [Installation](01-installation.md) | you have not installed OpenProof yet |
| 2 | [Your first scan](02-first-scan.md) | first run, and how to read the five lines |
| 3 | [Git diff scanning](03-git-diff.md) | you want to check only what changed |
| 4 | [Non-git projects](04-non-git-projects.md) | plain folders, exported zips, no repository |
| 5 | [Python projects](05-python-projects.md) | ruff / bandit / pip-audit / pytest setup |
| 6 | [Node.js projects](06-nodejs-projects.md) | npm audit, eslint, `npm test` |
| 7 | [Go projects](07-go-projects.md) | `go vet`, `go test`, osv-scanner |
| 8 | [External tools](08-external-tools.md) | you want higher coverage |
| 9 | [Reading reports](09-reports.md) | Markdown/JSON fields, automation |
| 10 | [Risk and rules](10-risk-and-rules.md) | what the level actually means |
| 11 | [CLI reference](11-cli-reference.md) | every flag, default and exit code |
| 12 | [CI/CD integration](12-ci-cd.md) | GitHub Actions / any pipeline |
| 13 | [Privacy and security](13-privacy.md) | what is redacted, and what is not |
| 14 | [Troubleshooting](14-troubleshooting.md) | something skipped, errored or exited oddly |
| 15 | [Project-local baseline](15-baseline.md) | your repo has known fake secrets in its own tests |
| 16 | [PR mode](16-pr-mode.md) | you want `--since` and a compact PR comment |
| 17 | [Agent verification hook](17-agent-hook.md) | you want commits blocked when changed files contain findings |
| 18 | [Result explainability](18-explainability.md) | you need to know why a finding fired and how to verify or suppress it |
| 19 | [Batch scanning](19-batch-scanning.md) | you need to scan many local projects in one isolated, deterministic run |
| 20 | [Local history & trends](20-history-trends.md) | you need a local, upload-free trend view built from real scan output |
| 21 | [Multi-language & config rules](21-multi-language-rules.md) | you need credentials in .env, YAML/JSON/TOML, CI variables or hardcoded assignments detected without new false positives |
| 22 | [MCP server (stdio)](22-mcp-server.md) | an AI client (WorkBuddy, Claude, Cursor) must call scan/explain/batch/history/SARIF over standard MCP |

## The 30-second version

```bash
python -m pip install openproof-0.1.0rc1-py3-none-any.whl
cd your-project
openproof scan . --output reports
```

Open `reports/openproof-report.md`. The exit code tells a pipeline what
happened: `0` ok, `1` blocking finding, `2` usage error, `3` scan failed,
`4` cannot confirm safety, `5` reports could not be written.

## What OpenProof will not do

- It will not tell you the code is safe. It reports what ran and what it found.
- It will not install analyzers for you. Missing tools become `SKIPPED`.
- It will not modify, stage, commit or push your code.
- It will not upload anything. There is no telemetry and no paid API.

A complete Chinese translation of every page is available under
[简体中文](../zh/index.md). The two language versions cover the same topics and
are kept in sync; if they ever disagree, this English version is authoritative.
