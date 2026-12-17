# OpenProof

[![CI](https://github.com/CYQ111999/openproof/actions/workflows/ci.yml/badge.svg)](https://github.com/CYQ111999/openproof/actions/workflows/ci.yml) [![License: Apache-2.0](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](LICENSE) [![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue.svg)](pyproject.toml) [![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](CONTRIBUTING.md) [![Zero Dependencies](https://img.shields.io/badge/runtime%20deps-0-green.svg)](pyproject.toml)

**A local-first verification layer for AI-generated code.** / **面向 AI 生成代码的本地优先验证层。**

[English](#english) | [简体中文](#简体中文) · [Docs Index](docs/README.md) · [Contributing](CONTRIBUTING.md) · [Roadmap](ROADMAP.md) · [Security](SECURITY.md)

> **OpenProof 已公开并欢迎贡献。** 范围白名单、红线与合并要求见
> [`docs/PUBLIC-CONTRIBUTION-GOVERNANCE.md`](docs/PUBLIC-CONTRIBUTION-GOVERNANCE.md)。
> **Now public and accepting contributions.** Scope, red lines and merge gate:
> [`docs/PUBLIC-CONTRIBUTION-GOVERNANCE.md`](docs/PUBLIC-CONTRIBUTION-GOVERNANCE.md).

---

<a id="english"></a>

## English

AI can write code. It cannot prove the code is safe. OpenProof runs *real* local
tools against the code you changed, records the evidence, and tells you what
actually passed — and what did not even run.

No account, no API key, no telemetry, no code upload. Core is pure Python with
**zero required dependencies**.

```text
$ openproof scan . --output reports

OpenProof Security & Quality Scanner
============================================
[1/5] Git Changes Analysis     PASS  — Working tree clean; scanned all 6 source file(s) as fallback
[2/5] Secret Detection         FAIL  — 3 potential secret(s) in 6 scanned file(s) (2 high/critical, 1 me…
[3/5] Static Analysis          SKIPPED  — No static analysis tool available for changed languages
[4/5] Dependency Audit         SKIPPED  — pip-audit not available; Python deps not audited -- 1 manifest(s)…
[5/5] Automated Tests          SKIPPED  — Python project but pytest unavailable

Final Risk Level: CRITICAL
Check Coverage:   1/4 (25.0%)
Not executed:     static, dependencies, tests

Report generated:
  - reports/openproof-report.md
  - reports/openproof-report.json
Gate:               BLOCK (exit 1)
Gate reason:        1 finding(s) at or above CRITICAL (1 CRITICAL); worst severity CRITICAL.
```

> This block is **real output** from the bundled fixture on a machine without
> the optional analyzers. The process exited `1` because the fixture contains a
> deliberately fake AWS key. Install the optional tools and coverage goes up.

### Contents

1. [Project Overview](#1-project-overview)
2. [Why OpenProof](#2-why-openproof)
3. [Who Is It For?](#3-who-is-it-for)
4. [Key Features](#4-key-features)
5. [How It Works](#5-how-it-works)
6. [Installation](#6-installation)
7. [Quick Start](#7-quick-start)
8. [Usage Examples](#8-usage-examples)
9. [Scan Results](#9-scan-results)
10. [Risk Levels](#10-risk-levels)
11. [Exit Codes](#11-exit-codes)
12. [Git Diff](#12-git-diff)
13. [Baseline](#13-baseline)
    - [13.1 PR mode (`--since` / `--format pr-comment`)](#131-pr-mode---since----format-pr-comment)
    - [13.2 Agent verification hook (`install-hook` / `hook`)](#132-agent-verification-hook-install-hook--hook)
    - [13.3 Result explainability (`--format explain`)](#133-result-explainability---format-explain)
    - [13.4 Batch scanning (`batch`)](#134-batch-scanning-batch)
    - [13.5 Local history & trends](#135-local-history--trends)
    - [13.6 Multi-language & config credential rules](#136-multi-language--config-credential-rules)
    - [13.7 MCP server (stdio)](#137-mcp-server-stdio)
14. [CI/CD Integration](#14-cicd-integration)
15. [Privacy](#15-privacy)
16. [Security Boundaries](#16-security-boundaries)
17. [Known Limitations](#17-known-limitations)
18. [Roadmap](#18-roadmap)
19. [Contributing](#19-contributing)
20. [License](#20-license)

---

### 1. Project Overview

When an AI assistant edits your code, "it looks fine" is not evidence. You want
to know: *did anything check this change, and what did it actually find?*

OpenProof answers that in one command. It looks at what changed (git diff, or
all source files if there is no repo), runs the local analyzers you already
have, and writes a report where every check has an explicit status:

| Status | Meaning |
|---|---|
| `PASS` | the tool ran and found nothing at the level it checks |
| `WARNING` | the tool ran and found low/medium issues |
| `FAIL` | the tool ran and found high/critical issues |
| `SKIPPED` | the tool did **not** run — this is not a pass |
| `ERROR` | the tool ran but could not produce a trustworthy answer |

That last distinction is the point. Most scanners print a green check when
their tool is missing. OpenProof refuses to: `SKIPPED` and `ERROR` never count
as coverage, and a critical finding is never cancelled by good results
elsewhere.

It is a **verification aid**, not a security guarantee. See
[§17](#17-known-limitations) and [§16](#16-security-boundaries).

Version: `0.1.0rc1` — a release candidate for a 0.1.x tool, not a finished
security product.

### 2. Why OpenProof

- **Evidence over opinion.** Each finding records tool, file, line, severity
  and a redacted snippet — not a vague "looks risky".
- **Honest vocabulary.** A check that did not run is reported as `SKIPPED`,
  never as `PASS`. A crashed analyzer is `ERROR`, never "no issues".
- **Local-first.** Your code never leaves the machine. No upload, no telemetry,
  no cloud account, no paid API.
- **CI-native.** A stable exit-code contract (`0`–`5`) lets a pipeline tell a
  real finding apart from a broken scan or a missing tool.
- **Zero dependencies.** The core is pure Python. Analyzers are optional and
  detected at runtime; missing ones lower coverage, never fake a pass.

OpenProof does **not** claim to detect all vulnerabilities, guarantee code
safety, replace manual security review, or certify compliance.

### 3. Who Is It For?

**For:** a developer who wants evidence that local checks actually ran —
before a commit, in CI, or when reviewing AI-generated changes. Teams with a
known toolchain who want a reproducible gate on secrets, dependency advisories
and tests.

**Not for:** compliance teams needing a certified audit, penetration testing,
or anyone looking for the only gate before shipping to production. It does not
run arbitrary scripts and will not modify your code.

### 4. Key Features

| # | Feature | What you get |
|---|---|---|
| 1 | **Git diff analysis** | Worktree, staged and `<base>...HEAD` changes; Chinese/spaced paths; binary and oversized files excluded; clean-tree and non-git fallback that says so. |
| 2 | **Secret detection** | gitleaks when installed; built-in regex fallback (AWS, GitHub, Slack, OpenAI, Google, private keys, JWTs, DB URIs, generic assignments, dotenv `KEY=value` in credential files). Values are redacted in every report. |
| 3 | **Static analysis** | `ruff` + `bandit` for Python, `go vet` for Go, `eslint` for JS/TS (only when the project already has a config). |
| 4 | **Dependency audit** | `npm audit`, `pip-audit`, `osv-scanner`; every manifest family present is audited; a manifest nobody can query is reported as unaudited, never as clean. |
| 5 | **Test execution** | `pytest -q`, `go test ./...`, or a safety-checked `npm test`; 180 s timeout; install/build/deploy/clean scripts are refused. |
| 6 | **Risk rating** | Five dimensions, explicit rules, worst-dimension-wins, coverage-aware. A `CRITICAL` finding cannot be averaged away. |
| 7 | **Audit reports** | `openproof-report.md` (13 sections, human) and `openproof-report.json` (`schema_version: "1.0"`, machine). |
| 8 | **CI/CD gate** | `--fail-on` threshold, `--fail-on-incomplete`, exit codes `0/1/2/3/4/5`, JSON on stdout for custom gates. |

### 5. How It Works

OpenProof ships **no analyzers**. It orchestrates programs already on your
`PATH`.

| Capability | Built into OpenProof | Needs an external tool |
|---|---|---|
| Git change detection | — | `git` |
| Secret detection | Regex fallback (9 rule families) | `gitleaks` (recommended) |
| Python static analysis | — | `ruff`, `bandit` |
| Go static analysis | — | `go vet` (needs a module) |
| JS/TS static analysis | — | `eslint` + an existing project config |
| Dependency audit | Manifest detection | `npm audit`, `pip-audit`, `osv-scanner` |
| Test execution | Framework detection, safe command allowlist | `pytest`, `go`, `npm` |
| Risk rating, coverage, reports, exit codes | **Yes — all built in** | — |

Nothing is downloaded automatically. A missing tool produces `SKIPPED` with the
reason and the name of what to install; it never produces `PASS`. Subprocesses
are argv lists (never `shell=True`), bounded by hard timeouts.

### 6. Installation

Full steps, including Python setup and virtual environments:
[`docs/user-guide/en/01-installation.md`](docs/user-guide/en/01-installation.md).

System requirements: Python 3.9+ (only CPython 3.13 was actually executed for
this release candidate), pip, optional `git`. Windows 11 + CPython 3.13.14 is
the **verified** platform; Linux/macOS and Python 3.9–3.12 are expected to work
but are **not verified**.

From the wheel (recommended) — it pulls in nothing:

```bash
python -m pip install openproof-0.1.0rc1-py3-none-any.whl
```

From the source archive (build needs `setuptools>=77`):

```bash
python -m pip install "setuptools>=77" wheel
python -m pip install openproof-0.1.0rc1.tar.gz
```

Verify:

```bash
openproof --version      # openproof 0.1.0rc1
openproof scan --help
python -m openproof.cli --version   # if `openproof` is not on PATH
```

Optional analyzers (raise coverage):

```bash
python -m pip install pytest ruff bandit pip-audit
```

`gitleaks` and `osv-scanner` are standalone binaries — install from their
official releases and put them on `PATH`. Details:
[`docs/user-guide/en/08-external-tools.md`](docs/user-guide/en/08-external-tools.md).

Uninstall:

```bash
python -m pip uninstall openproof
```

Reports from earlier scans are ordinary files and are not removed; delete the
output directory yourself if you no longer need the evidence.

### 7. Quick Start

Five commands from zero to a report:

```bash
# 1. install (wheel you downloaded)
python -m pip install openproof-0.1.0rc1-py3-none-any.whl
```

Create a tiny project (step 2). macOS / Linux:

```bash
mkdir demo && cd demo
# Assembled from two parts so this README contains no credential-shaped literal.
printf 'AWS_KEY = "AKIA%s"\n' "ZZ7Q2XK9MN4PQTUV" > app.py
```

Windows PowerShell:

```powershell
mkdir demo; cd demo
'AWS_KEY = "AKIA{0}"' -f 'ZZ7Q2XK9MN4PQTUV' | Set-Content -Encoding utf8 app.py
```

Then scan, read the report, and get the machine-readable result:

```bash
# 3. scan it (writes both reports into ./reports)
openproof scan . --output reports

# 4. read the human report
cat reports/openproof-report.md        # macOS / Linux
type reports\openproof-report.md       # Windows cmd

# 5. machine-readable result on stdout, no files written
openproof scan . --format json --no-report
```

Step 3 exits **1**, because the fake key is a `CRITICAL` finding. Delete the
line and re-run: with no other findings the exit code becomes `0` (the overall
level may still be `UNKNOWN` if coverage is low — that is not the same as a
finding).

### The workbench

`openproof serve` opens a read-only visual workbench over the same task store the
CLI writes:

```bash
openproof serve          # http://127.0.0.1:8765 (loopback only)
```

Every recorded run appears with its three independent signals -- execution state,
verdict and evidence integrity -- plus browsable evidence, the rendered HTML
report, and a graph of agents and tasks. Nothing in the workbench writes: the CLI
remains the only way a run is created. The interface is bilingual (简体中文 /
English), and the choice is remembered.

The built bundle ships inside the wheel. To rebuild it from source:

```bash
cd web && npm install && npm run build
```

### 8. Usage Examples

```bash
# scan another directory
openproof scan /path/to/project

# write reports elsewhere (created if missing)
openproof scan . --output ./reports

# only care about HIGH and above
openproof scan . --fail-on high

# require a complete audit: exit 4 if a scanner is not installed
openproof scan . --fail-on high --fail-on-incomplete

# compare against a base branch (uses <base>...HEAD)
openproof scan . --base main

# report only, never fail the process on findings
openproof scan . --fail-on none

# keep absolute paths in reports (off by default)
openproof scan . --include-path

# high-assurance: ignore any project-local baseline (acknowledge nothing)
openproof scan . --no-baseline

# snapshot this scan's real findings into a sealed local baseline
openproof scan . --baseline openproof-baseline.json

# later scans: only NEW finding ids block; known ones stay in the report
openproof scan . --since-baseline openproof-baseline.json

# also write the same findings as a SARIF 2.1.0 file (local only, no upload)
openproof scan . --sarif reports/openproof.sarif

# PR mode: gate only on findings in files changed since a commit
openproof scan . --since "$BASE_SHA" --fail-on high

# render the same scan as a compact Markdown PR comment (stdout only)
openproof scan . --since "$BASE_SHA" --format pr-comment --no-report

# write that comment to a local file instead; no GitHub API is called
openproof scan . --since "$BASE_SHA" --format pr-comment \
  --comment-output pr-comment.md --no-report

# explain every real finding as stable JSON (for developers or MCP clients)
openproof scan . --format explain --no-report
```

Every flag above is verified against `openproof scan --help`. See the
[CLI reference](docs/user-guide/en/11-cli-reference.md) for defaults and the
[first-scan guide](docs/user-guide/en/02-first-scan.md) for what each command
does and what can go wrong.

`--sarif PATH` writes a valid SARIF 2.1.0 JSON document from the same real
findings as the JSON report. Default path privacy applies exactly as for the
other reports; use `--include-path` if you want absolute paths in the SARIF
locations. A clean scan produces `results: []`, findings with no real location
omit `locations`, and a SARIF write failure exits `5` without leaving a partial
file. OpenProof never uploads anything. To display results in GitHub code
scanning, upload the generated SARIF file from your own workflow with GitHub's
`upload-sarif` step (or any SARIF 2.1.0 consumer); the upload workflow/GitHub
Action is not shipped yet.

`--baseline PATH` and `--since-baseline PATH` are mutually exclusive local-file
options. The first writes a sealed JSON snapshot of the findings from that scan;
each row carries a stable SHA-256 `id` (canonical rule, safe relative path,
line, severity and a digest of the exact source line), the rule, severity,
relative path, line and content digest. The document has a canonical SHA-256
`checksum`: a tampered or truncated baseline fails verification with exit `5`
before the scan runs. A later `--since-baseline` scan removes baseline IDs from
the blocking findings and records them under
`checks.<name>.metrics.since_baseline_known_findings` with `status: known`;
only genuinely new IDs reach the gate. Clean and no-new scans exit `0`. By
default the baseline contains neither absolute local paths nor secret literals;
`--include-path` is the only switch that writes the absolute file path, and the
finding `id` stays relative and comparable across machines. The checksum is an
integrity check, not an authentication signature.

### 9. Scan Results

The terminal shows five lines — one per check — then the verdict:

- `[1/5] Git Changes Analysis` — context, not a quality gate. `SKIPPED` here
  just means "no git repo / no diff", and the fallback scanned all source files.
- `[2/5] Secret Detection` … `[5/5] Automated Tests` — the four **gate checks**
  used for coverage.
- `Final Risk Level` — the worst dimension (see [§10](#10-risk-levels)).
- `Check Coverage` — executed gate checks / 4.
- `Gate:` — the exit decision and why.

Two report files are written to `--output` (default: current directory):

- `openproof-report.md` — 13 sections: project info, scan time, git changes,
  tools and versions, secrets, static analysis, dependencies, tests, risk,
  coverage, issues and locations, fix recommendations, incomplete checks.
  Example: [`docs/sample-report.md`](docs/sample-report.md).
- `openproof-report.json` — same data, `schema_version: "1.0"`. Top-level keys:
  `schema_version`, `tool_version`, `project_path`, `scan_time`, `git`, `checks`,
  `risk`, `recommendations`. Contract: [`docs/schema.md`](docs/schema.md).

```bash
# needs jq; otherwise open the file in an editor
jq -r '.risk.overall' reports/openproof-report.json
jq -r '.checks.secrets.findings[] | "\(.severity) \(.file):\(.line) \(.category)"' \
  reports/openproof-report.json
```

Both reports are rendered in memory, staged to a temporary file **in the target
directory**, flushed and `fsync`-ed, then moved with `os.replace`. If staging
fails neither file is touched; if the second commit fails the first is rolled
back. **The two files are not one atomic operation** — a crash between the two
`os.replace` calls can leave one new report beside one old one. Compare
`scan_time` with the Markdown header, or treat exit `5` as "the pair may be
incomplete".

### 10. Risk Levels

| Level | You should |
|---|---|
| `CRITICAL` | stop and fix before shipping |
| `HIGH` | fix before merging unless you can justify it |
| `MEDIUM` | review; often acceptable with context |
| `LOW` | nothing urgent |
| `UNKNOWN` | not enough checks ran — install tools and re-run, do not read this as safe |

Overall = worst of Security, Code Quality, Dependency Risk, Test Results,
Check Coverage. A `CRITICAL` finding forces at least `HIGH`. If coverage is
below 50% and nothing concrete was found, the overall is `UNKNOWN` rather than
a reassuring `LOW`. Full rules: [`docs/risk-rules.md`](docs/risk-rules.md).

### 11. Exit Codes

The exit status is a stable contract: an existing number never changes meaning.
New numbers may be added; none is reused.

| Code | Meaning | Typical cause |
|---|---|---|
| `0` | Scan completed; nothing reached the blocking threshold. | clean project, or findings below `--fail-on` |
| `1` | Scan completed; at least one finding reached the threshold. | a `CRITICAL` secret with the default policy |
| `2` | Usage error — nothing was scanned. | path missing / not a directory, `--output` is a file, invalid flag |
| `3` | The scan itself failed (internal error). | a scanner module raised unexpectedly |
| `4` | The audit could not confirm safety. | a check ended in `ERROR`, a `FAIL` with no finding, or (with `--fail-on-incomplete`) skipped checks |
| `5` | The scan finished but the reports could not be written. | read-only or full disk, a report file open in another program, permission denied |

Precedence when several apply: **`2` → `3` → `5` → `1` → `4` → `0`**.

Reports are written **before** the code is decided, so `1`, `4` and `5` never
cost you evidence that already exists. No finding is dropped to change a code.

| `--fail-on` | Blocks on |
|---|---|
| `critical` *(default)* | `CRITICAL` |
| `high` | `CRITICAL`, `HIGH` |
| `medium` | `CRITICAL`, `HIGH`, `MEDIUM` |
| `low` | `CRITICAL`, `HIGH`, `MEDIUM`, `LOW` |
| `none` | no finding blocks (`ERROR` still returns `4`) |

`INFO` never blocks. `SKIPPED` alone does not fail the run; `ERROR` always does.
`--fail-on-incomplete` additionally turns skipped gate checks into `4`.

> **Behaviour change in 0.1.0rc1.** Earlier builds of this RC always exited
> `0`, even for `CRITICAL`. If a script depended on that, pass `--fail-on none`.
> Evidence: `docs/FINAL-EXIT-CODE-REVIEW.md` (source repository only, not in the
> published package).

### 12. Git Diff

By default OpenProof scans what changed. It runs read-only `git status` and
`git diff --name-status`, merging worktree, staged, untracked and
`<base>...HEAD` changes. Nothing is staged, committed or pushed. Paths are
parsed NUL-delimited, so spaces and Chinese characters work.

```bash
openproof scan .                 # uncommitted work
openproof scan . --base main     # feature branch against main
openproof scan . --base v1.4.0   # against a tag
```

If there is no diff (clean tree, no repo, or git missing), OpenProof falls back
to all source files in the project root and says so in sections 3 and 13 of the
report. Binary files, files > 2 MiB, and changes beyond 500 files are excluded;
deleted files have no content to scan. Full guide:
[`docs/user-guide/en/03-git-diff.md`](docs/user-guide/en/03-git-diff.md).

### 13. Baseline

A repository with its own tests often contains fake keys. OpenProof does not
ignore `tests/` globally and ships no allowlist. Instead a project may opt in
to a baseline file at its own root, `.openproof-baseline.json`:

```json
{
  "version": 1,
  "entries": [
    {
      "path": "tests/test_secrets_scanner.py",
      "line_sha256": "sha256:<64 hex chars>",
      "reason": "Synthetic AWS docs example key used as scanner test input",
      "rule": "aws_access_key"
    }
  ]
}
```

Each entry is an **exact relative path** plus the SHA-256 of the **full source
line**. Editing that line voids the exception, so replacing a fake value with a
real one makes it a finding again. `rule` is optional; when present it must be
the canonical rule family. Absolute paths, `..`, missing reasons and malformed
files are rejected and suppress nothing. Byte-identical duplicate entries are
ignored with a warning; **conflicting** duplicates reject the whole baseline
with `baseline_status: conflict` and suppress nothing.

Acknowledged findings are **not deleted**: they move to
`checks.secrets.metrics.acknowledged_findings` with their original severity,
location and reason, and appear in the Markdown report. Both reports show
**raw / acknowledged / effective** findings — only effective findings can block
the gate. `baseline_status` is one of `not-present`, `active`, `invalid`,
`conflict`, `disabled`. Only the `secrets` check is affected; static, dependency
and test findings can never be baselined away. An installed wheel contains
**no** baseline.

`baseline_file_sha256` is the SHA-256 **content fingerprint** of the exact
baseline bytes that were read — **not a digital signature**. Compare it with a
value you reviewed independently. A baseline is trusted project configuration.

For audits that must not trust any project-local configuration, run
`openproof scan . --no-baseline`: it ignores every entry, records
`baseline_status: disabled` plus `baseline_disabled: true`, shows
`acknowledged 0` / `effective == raw`, and leaves risk and exit codes unchanged
from an unbaselined scan. Full guide:
[`docs/user-guide/en/15-baseline.md`](docs/user-guide/en/15-baseline.md).

#### New-findings-only mode (`--baseline` / `--since-baseline`)

This is a **different** mechanism from the project-local allowlist above: it
snapshots real findings into a portable local file and lets a later scan report
only new ones. It never suppresses a finding outright — known rows move to
report metrics and remain visible.

```bash
openproof scan . --baseline openproof-baseline.json
openproof scan . --since-baseline openproof-baseline.json --output reports
```

```json
{
  "schema": "openproof-signed-baseline/1",
  "version": 1,
  "findings": [{
    "id": "sha256:157fd32964ffa4b2ae77500d8c5161c2",
    "rule": "aws_access_key",
    "severity": "CRITICAL",
    "file": "src/app.py",
    "line": 1,
    "content_sha256": "sha256:e58a26ff..."
  }],
  "checksum_algorithm": "sha256",
  "checksum": "sha256:46fbb0f9..."
}
```

The two flags are mutually exclusive (exit `2` if both are used). A missing,
malformed, schema-incompatible or checksum-mismatched baseline exits `5` and
writes no reports — there is no silent "treat everything as new" fallback.
Baseline writes use the same staged/atomic report writer as the other outputs.
The design borrows the hash-based finding identity idea from Yelp/detect-secrets
(Apache-2.0); no upstream source was copied. See the
[adoption register](docs/research/OPEN-SOURCE-ADOPTION-REGISTER.md) §13.

#### 13.1 PR mode (`--since` / `--format pr-comment`)

`openproof scan . --since <sha>` is a **PR-scoped** scan. It obtains changed
files with stdlib `subprocess` running `git diff --name-only <sha>`, scans the
**git repository root**, and lets only findings from those files reach the
gate. Scanning the repo root is deliberate: git paths are repo-root-relative,
so joining them onto a sub-directory scan root is the known silent-miss bug.
Passing a sub-directory positional path only narrows the changed set; it never
becomes the scan root. Scanning full source and filtering afterwards was chosen
over a hand-built "scan only these files" path so the existing discovery,
redaction and report pipeline stay unchanged and cannot miss a real changed
file because of path rebasing.

- No changed files → exit `0`, `no changed files since <sha>` on stderr.
- Invalid/non-commit `<sha>` or a non-git directory → exit `2` with the reason
  on stderr; nothing is scanned.
- `--since` is mutually exclusive with `--base`, `--baseline` and
  `--since-baseline` (both flags together → exit `2`).
- Without `--since`, behavior and exit codes are unchanged.

`--format pr-comment` renders the **same real findings** as compact Markdown:
a title line, one row per finding with severity icon / rule / `file:line` /
redacted message, then the gate conclusion. It reuses OpenProof's secret and
path redaction, so it never prints a credential literal or an absolute local
path, even with `--include-path`. A clean or out-of-scope scan prints a
non-empty `✅ no new findings.` comment with `Gate: **ALLOW**`. The comment goes
to stdout by default; `--comment-output PATH` writes it to a local file.
OpenProof does **not** call the GitHub API, write a workflow, or post a comment;
posting remains the caller's choice.

```markdown
## OpenProof PR review — BLOCK (exit 1)

Scope: `--since 9f3ac1d` · 1 changed file(s) · 1 finding(s) in scope.
Gate threshold: `critical`.

- 🔴 **CRITICAL** `aws_access_key` — `src/app.py:1` — AWS access key id (pattern: aws_access_key)

Gate: **BLOCK** (exit 1) — 1 finding(s) at or above CRITICAL.
```

The structure borrows the diff → comment → fail-level idea from
reviewdog/reviewdog (MIT); no upstream source was copied. See the
[adoption register](docs/research/OPEN-SOURCE-ADOPTION-REGISTER.md) §14 and the
[PR mode guide](docs/user-guide/en/16-pr-mode.md).

#### 13.2 Agent verification hook (`install-hook` / `hook`)

`openproof install-hook` is an **explicit, one-time opt-in**. It writes a small
managed `pre-commit` script into the repository's git hooks directory; a scan
never touches `.git`. It never overwrites an existing hook, and
`openproof install-hook --uninstall` removes only the file carrying OpenProof's
markers. Repeating install is a no-op.

At commit time the script calls `openproof hook`, which delegates to the exact
`openproof scan . --since HEAD --format pr-comment --no-report` path used by PR
mode. Changed-file discovery, the sub-directory rebase fix, redaction and exit
codes are therefore the same code, not a second implementation. A finding at or
above `--fail-on` (`critical` by default) exits non-zero and git rejects the
commit; a clean change exits `0`. On an initial commit (no `HEAD`) the whole
tree is scanned, since every tracked file is new.

```bash
cd your-project
openproof install-hook                 # opt in; refuses to clobber your hook
openproof install-hook --fail-on high  # optional stricter threshold
openproof install-hook --uninstall     # reversible, removes only our marker
```

The hook writes no report files, sends nothing anywhere, and prints only the
same redacted PR-style comment as §13.1. Design idea borrowed from
pre-commit/pre-commit (MIT); no upstream source was copied — see the
[adoption register](docs/research/OPEN-SOURCE-ADOPTION-REGISTER.md) §15 and the
[hook guide](docs/user-guide/en/17-agent-hook.md).

#### 13.3 Result explainability (`--format explain`)

`openproof scan . --format explain --no-report` prints a versioned JSON document
(`openproof.explain/1.0`) on stdout; the gate line stays on stderr, exactly as
with `--format json`. It does not add, drop or re-score findings: each entry is
built from the real rule id/category, severity, redacted evidence and recorded
location of a finding the scan actually produced. When a tool recorded no
file+line, `location.has_position` is `false` and no position is invented.

Each finding explains its rule source (`builtin-regex` / `external-tool` /
`test-runner`), where the severity came from (the built-in rule table, the
gitleaks parity table, or the producing tool's classification), how to verify it
against the local tree, and which suppression paths really apply: the
project-local `.openproof-baseline.json` acknowledges **secret findings only**,
while `--since SHA` narrows the gate to changed files. The document also carries
the gate verdict, threshold and incomplete-check notes, so an MCP client can
explain `exit 1` / `exit 4` without re-deriving the policy.

Paths and credentials are sanitized again in the explain layer, even with
`--include-path` set for other output. Nothing is uploaded. Existing `text`,
`json` and `pr-comment` outputs and all exit codes are unchanged. See the
[explainability guide](docs/user-guide/en/18-explainability.md).

#### 13.4 Batch scanning (`batch`)

Scan several explicit local projects in one call and get one deterministic,
privacy-preserving summary — for CI matrices and local multi-repo sweeps:

```bash
# explicit paths, up to 8 concurrent targets (default 4)
openproof batch ./service-a ./service-b ./libs/shared --workers 4

# UTF-8 manifest: one path per line, '#' comments, relative to the manifest dir
openproof batch --targets ./targets.txt --format json --output batch.json

# machine-readable views reused from the single-repo path
openproof batch --targets ./targets.txt --format explain --no-baseline
openproof batch --targets ./targets.txt --format sarif
```

Each target is scanned independently with the unchanged `scan` engine. An
invalid path, permission error or timeout becomes a recorded `error` outcome —
it never silently becomes a PASS and never blocks the other targets. Results
are order-stable: sequential (`--workers 1`) and parallel runs produce the same
document. Every finding is tagged with a target id, a redacted label and a
one-way fingerprint; no absolute path or secret literal is emitted. Exit codes:
`0` all clean, `1` any blocking finding, `4` an incomplete/error target,
`3` scan failure, `2` batch usage error. See the
[batch scanning guide](docs/user-guide/en/19-batch-scanning.md).

#### 13.5 Local history & trends

Persist real scan summaries locally and view them in a same-origin web page.
Recording is **explicit**: `scan` and `batch` never write history by default.

```bash
# record redacted summaries from existing real JSON output
openproof scan . --format json --no-report > openproof-report.json
openproof history record --from openproof-report.json \
  --dir .workbench/history

# deterministic aggregate for the local UI (no generated-at timestamp)
openproof history aggregate --dir .workbench/history \
  --output openproof/webui/static/trends.json
openproof serve            # open /trends, or /trends?data=/trends.json

# optional: remove local records (explicit confirmation required)
openproof history clear --dir .workbench/history --yes
```

Records contain timestamps, redacted target ids/fingerprints, rule/severity
counts and gate conclusions only — no absolute paths, secret literals or raw
finding text. Corrupt lines are skipped and counted; empty history produces an
honest empty document. Nothing is uploaded and no network service is called.
See the [history & trends guide](docs/user-guide/en/20-history-trends.md).

#### 13.6 Multi-language & config credential rules

The built-in detector also recognises real credentials in `.env`, YAML / JSON
/ TOML / INI / properties config, CI variable files (`.github/workflows/*.yml`,
`.gitlab-ci.yml`) and hardcoded assignments in common languages. These rules
are **additive**: every existing rule, output schema and exit code stays the
same. New token rules cover Stripe live keys, Anthropic, npm, GitLab PAT,
SendGrid and Google OAuth; heuristic assignment rules cover credential-shaped
keys in snake_case, camelCase, SCREAMING_SNAKE and kebab-case.

False positives are controlled deliberately: placeholder / example / template
values are dropped (or downgraded to `possible`), test & fixture paths are
downgraded one severity grade, and a Shannon-entropy floor plus sequence checks
reject filler such as `passwordpassword` or `abcdefghijklmnop`. Assignment
findings are always `MEDIUM/possible`, so the default `critical` gate is never
raised by a heuristic. Evidence is redacted through the same chain as every
other finding — no full secret, no absolute path, no upload. New rule ids are
resolved by `--format explain` and appear as SARIF `ruleId`s.
See the [multi-language rules guide](docs/user-guide/en/21-multi-language-rules.md).

#### 13.7 MCP server (stdio)

OpenProof can act as a **Model Context Protocol** tool server over stdio:

```bash
python -m openproof.mcp_server
```

It speaks newline-delimited JSON-RPC 2.0 (`initialize`,
`notifications/initialized`, `tools/list`, `tools/call`) and exposes six
tools: `openproof_scan`, `openproof_explain`, `openproof_sarif`,
`openproof_batch`, `openproof_history_record` and
`openproof_history_aggregate`. This is a **separate entry point**: it imports
the same module-level functions as the CLI but never runs the CLI itself, so
stdout carries only protocol frames (diagnostics go to stderr). It is pure
standard library — no MCP SDK, `dependencies = []` unchanged. Every result
reuses the CLI's redaction chain: no absolute paths, no secret literals, no
upload. The only write is the explicit history-record tool, to a local JSONL
file. Add it to WorkBuddy, Claude or Cursor with a `mcpServers` block (see the
[MCP server guide](docs/user-guide/en/22-mcp-server.md)).

### 14. CI/CD Integration

> **Verification status:** the long workflow below is a **static example**,
> YAML-parsed locally but not executed in this repository. The composite
> action in §14.1 is smoke-tested on GitHub-hosted runners by
> `.github/workflows/action-smoke.yml`.

A workflow must not collapse the exit codes into one. This complete example
handles `0`–`5`, uploads reports even on failure, and re-exits with the original
code:

```yaml
name: OpenProof
on:
  pull_request:
  push:
    branches: [main]
permissions:
  contents: read
jobs:
  openproof:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0          # needed for --base merge base
      - uses: actions/setup-python@v5
        with:
          python-version: "3.13"
      - name: Install OpenProof
        run: |
          python -m pip install --upgrade pip "setuptools>=77" wheel
          python -m pip install .
          python -m pip install pytest ruff bandit pip-audit
          openproof --version
      - name: Scan
        id: scan
        run: |
          set +e
          args=(scan . --fail-on high --output openproof-reports)
          if [ -n "${{ github.base_ref }}" ]; then
            args+=(--base "origin/${{ github.base_ref }}")
          fi
          openproof "${args[@]}"
          rc=$?
          echo "exit_code=$rc" >> "$GITHUB_OUTPUT"
          exit 0                   # keep job alive so artifacts upload
      - name: Upload reports
        if: always()
        uses: actions/upload-artifact@v4
        with:
          name: openproof-reports
          path: openproof-reports/
          if-no-files-found: warn
      - name: Enforce the gate
        if: always()
        run: |
          rc="${{ steps.scan.outputs.exit_code }}"
          echo "OpenProof exit code: $rc"
          exit "${rc:-3}"
```

Codes `1`, `2`, `3`, `4` fail the job; `5` fails it but is an infrastructure
problem, **not** a vulnerability. `--fail-on-incomplete` turns skipped gate
checks into `4` — use it only when the CI image guarantees every tool is
installed. See [`docs/user-guide/en/12-ci-cd.md`](docs/user-guide/en/12-ci-cd.md).

For a GitHub code-scanning handoff, add `--sarif openproof-reports/openproof.sarif`
to the scan command and upload that local file yourself with GitHub's
`github/codeql-action/upload-sarif` step (or another SARIF 2.1.0 consumer).
OpenProof only generates SARIF locally: no upload, no API calls. The composite
action below writes the same local files; uploading them remains your choice.

### 14.1 Composite action (no install, no upload)

Use the action from the repository root. It runs this repository's `run.py scan`
with the runner's preinstalled Python 3.9+; it never installs dependencies,
downloads anything, calls GitHub APIs or uploads files.

```yaml
- uses: actions/checkout@v4
- id: openproof
  uses: CYQ111999/openproof@main
  with:
    path: .                     # default
    fail-on: critical           # default; same values as the CLI
    output: openproof-reports   # default; JSON/Markdown reports
    # sarif: custom/openproof.sarif  # optional; default <output>/openproof.sarif
    # include-path: "true"           # default "false" (paths redacted)
- name: Optional code-scanning handoff (your workflow, not the action)
  uses: github/codeql-action/upload-sarif@v3
  with:
    sarif_file: ${{ steps.openproof.outputs.sarif-report }}
```

| Input | Default | Meaning |
|---|---|---|
| `path` | `.` | Project directory to scan |
| `fail-on` | `critical` | CLI threshold: `critical`, `high`, `medium`, `low`, `info`, `none` |
| `output` | `openproof-reports` | Directory for `openproof-report.json` / `.md` |
| `sarif` | empty | SARIF path; empty means `<output>/openproof.sarif` |
| `include-path` | `false` | `true` opts into absolute paths in reports |

Outputs: `json-report`, `markdown-report`, `sarif-report`, and `exit-code`
(the CLI's original code, readable from a later step even when the action
step fails). Exit codes stay exactly `0` (clean), `1` (findings gate),
`2` (usage), `3` (scan failed / no Python), `4` (incomplete), `5` (report
write failed). A missing Python maps to `3`; any non-zero CLI code fails the
action step unless you set `continue-on-error: true` and re-check `exit-code`.

### 15. Privacy

**Path privacy is on by default.** Reports contain no local absolute path, home
directory or username:

| Mode | Command | `project_path` | Tool output paths |
|---|---|---|---|
| Default | `openproof scan .` | `<redacted-project-path>` | `<redacted-path>` |
| Opt-out | `openproof scan . --include-path` | real absolute path | real paths |

Redaction applies to every string field: `project_path`, `git.repo_root`, git
file paths, check summaries, raw tool stdout/stderr, finding
file/message/evidence, metrics, risk reasons and recommendations. Field names,
types and `schema_version` are unchanged. Secret **values** are redacted before
entering any report, including secrets a tool echoed on stdout/stderr, as
`AKIA…LE (len=20)`.

No telemetry, upload, paid API or auto-fix. Detailed boundary and known gap:
[`docs/user-guide/en/13-privacy.md`](docs/user-guide/en/13-privacy.md).

### 16. Security Boundaries

- **Read-only git.** Only `git status`, `git diff`, `git rev-parse`. No
  `add`/`commit`/`push`/`checkout`/`stash`.
- **No shell.** Every subprocess is an argv list; `shell=True` is never used.
- **Fixed allowlist.** Only known tools run; scripts found in the scanned
  project are not executed unless they are a recognised test-runner invocation.
- **Test safety filter.** `install`, `deploy`, `migrate`, `clean`, `curl`, shell
  chaining and similar are refused; npm `pre*`/`post*` hooks and a `script-shell`
  override skip the test check.
- **Hard timeouts.** 10 s–240 s per subprocess; a timeout is `ERROR`, not PASS.
- **Bounded report writing.** Two fixed filenames, staged with `fsync` +
  `os.replace`, rolled back on partial failure, temp files always removed.

OpenProof cannot protect you from a compromised analyzer on your `PATH`, and a
report is evidence of what those tools returned — not a certification. See
[`SECURITY.md`](SECURITY.md).

### 17. Known Limitations

**Verification status (honest, per tool).** Only the tools below were run
against real projects on a real machine. The rest are implemented and unit
tested with fixtures, but **not** validated in a real environment:

| Tool | Real-environment verification |
|---|---|
| `git` | Yes — Windows, real repositories, Unicode/spaced paths |
| `gitleaks` v8.18.4 | Yes — real binary, real reports |
| `osv-scanner` v2.1.0 | Yes — real binary, Go lockfile |
| `pytest` 9.2.0 | Yes — passing suite, failing test, collection error |
| `ruff` 0.17.6 | Yes — real findings on the fixture |
| `bandit` 1.9.4 | Yes — real findings on the fixture |
| `pip-audit` 2.10.1 | Yes — real advisory lookup (`requests==2.31.0` → 6 CVEs) |
| `npm audit` | Yes — real registry query (`lodash@4.17.20` reported) |
| `go vet`, `go test` | Yes — real Go module with a vet error and a failing test |
| `eslint` | **Not tested** — no eslint binary/config was available |

Other limits:

- The built-in regex detector is a fallback, **not** a replacement for
  gitleaks; it can miss unusual secret formats. Dotenv-style assignments in
  credential files are `MEDIUM` / `possible` because the name alone is a
  heuristic.
- **`osv-scanner` runs with `--no-resolve`** — transitive dependencies are not
  resolved; only packages listed in the scanned lockfile are checked.
- Dependency auditing needs network access. Offline the check is `ERROR`, never
  "no vulnerabilities".
- Static analysis covers Python, Go and JS/TS. Other languages are skipped.
- Test execution runs only a fixed allowlist of safe commands; custom scripts
  are `SKIPPED` by design.
- Whole-project fallback scanning is capped at 300 source files / 2 MiB per file.
- Credential files (`.env`, `.npmrc`, `.pypirc`, `.netrc`, `.git-credentials`,
  `id_rsa*`, `*.pem/.key/.pfx/.p12/.jks/.keystore/.ppk`) are secret-scanned but
  are not source code, so static analysis and tests ignore them.
- **Verified runtime: Windows 11 + CPython 3.13.14 only.** Linux/macOS and
  Python 3.9–3.12 are unverified.
- OpenProof does not detect all vulnerabilities, does not guarantee that code is
  safe, and is not a substitute for a professional security audit.
- **No third-party security audit** of OpenProof itself has been performed.

### 18. Roadmap

Planned work, highest value first (full list in [`ROADMAP.md`](ROADMAP.md)):

1. GitHub Actions wrapper that uploads JSON/SARIF artifacts.
2. SARIF 2.1.0 output for GitHub code scanning.
3. Scan history so a second run shows *new* findings (the project-local
   baseline for known test secrets already exists — see [§13](#13-baseline)).
4. PR-comment mode and `--since <sha>`.
5. Agent verification hook: block a commit when changed files contain findings.
6. Result explainability: `--format explain` emits a stable JSON document that
   explains rule source, severity basis, evidence, location and suppression.
7. Multi-project batch scanning: `openproof batch` summarizes explicit local
   targets with bounded concurrency and per-target failure isolation.
8. Local history and trends: explicit `history record|aggregate` feeds a
   local-only web page with deterministic findings trends.

Later: plugin mechanism for custom analyzers, more languages (Rust, Java, Ruby).

### 19. Contributing

Contributions are welcome. Start here:

```bash
python -m pip install -e ".[dev]"
python -m unittest discover -s tests     # must stay green
python run.py scan . --output .tmp-check
```

Read [`CONTRIBUTING.md`](CONTRIBUTING.md) before opening a PR — it covers the
dev setup, the test bar, and how to add a scanning rule. Ground rules include
zero runtime dependencies, `SKIPPED`/`ERROR` never being `PASS`, an append-only
exit-code contract, no source modification and no `shell=True`. Do not delete,
skip or weaken existing tests.

Module map: [`docs/architecture.md`](docs/architecture.md). Optional analyzer
licenses: [`docs/THIRD-PARTY.md`](docs/THIRD-PARTY.md).

**Feedback:** report bugs and feature requests through
[GitHub Issues](https://github.com/CYQ111999/openproof/issues) (templates in
`.github/ISSUE_TEMPLATE/`). External contributions: fork + PR under the
[public contribution rules](docs/PUBLIC-CONTRIBUTION-GOVERNANCE.md). Security
issues: [`SECURITY.md`](SECURITY.md); please do not open a public issue.

Documentation: [bilingual user guide](docs/user-guide/README.md),
[risk rules](docs/risk-rules.md), [JSON schema](docs/schema.md),
[sample report](docs/sample-report.md).

### 20. License

OpenProof is released under the **Apache License 2.0**. See [`LICENSE`](LICENSE)
and [`LICENSE-DECISION.md`](LICENSE-DECISION.md). You may use, modify and
redistribute it, including commercially, provided you keep the license and
attribution notices. The license includes an express patent grant. Optional
third-party analyzers are **not** bundled — see
[`docs/THIRD-PARTY.md`](docs/THIRD-PARTY.md).

---

<a id="简体中文"></a>

## 简体中文

AI 能写代码，但无法证明代码是安全的。OpenProof 对你改动过的代码运行**真实的**
本地工具，记录证据，并如实告诉你哪些检查真正通过、哪些根本没有运行。

无需账号、无需 API key、无遥测、不上传代码。核心是纯 Python，**零必需依赖**。

### 目录

1. [项目概览](#1-项目概览)
2. [为什么选择 OpenProof](#2-为什么选择-openproof)
3. [适合谁使用](#3-适合谁使用)
4. [核心功能](#4-核心功能)
5. [工作原理](#5-工作原理)
6. [安装](#6-安装)
7. [快速开始](#7-快速开始)
8. [用法示例](#8-用法示例)
9. [扫描结果](#9-扫描结果)
10. [风险等级](#10-风险等级)
11. [退出码](#11-退出码)
12. [Git Diff](#12-git-diff)
13. [Baseline](#13-baseline)
    - [13.1 PR 模式（`--since` / `--format pr-comment`）](#131-pr-模式since--format-pr-comment)
    - [13.2 Agent 验证钩子（`install-hook` / `hook`）](#132-agent-验证钩子install-hook--hook)
    - [13.3 结果可解释性（`--format explain`）](#133-结果可解释性format-explain)
    - [13.4 批量扫描（`batch`）](#134-批量扫描batch)
    - [13.5 本地历史与趋势](#135-本地历史与趋势)
    - [13.6 多语言与配置凭证规则](#136-多语言与配置凭证规则)
    - [13.7 MCP 服务器（stdio）](#137-mcp-服务器stdio)
14. [CI/CD 集成](#14-cicd-集成)
15. [隐私](#15-隐私)
16. [安全边界](#16-安全边界)
17. [已知限制](#17-已知限制)
18. [路线图](#18-路线图)
19. [贡献](#19-贡献)
20. [许可证](#20-许可证)

### 1. 项目概览

当 AI 助手改了你的代码，"看起来没问题"并不是证据。你真正想知道的是：
*有没有检查过这次改动，究竟发现了什么？*

OpenProof 用一条命令回答。它查看改动内容（git diff；没有仓库时则是所有源文件），
运行你已有的本地分析器，并写出报告——每项检查都有明确状态：

| 状态 | 含义 |
|---|---|
| `PASS` | 工具运行了，在其检查范围内没有发现问题 |
| `WARNING` | 工具运行了，发现低/中等问题 |
| `FAIL` | 工具运行了，发现高/严重问题 |
| `SKIPPED` | 工具**没有**运行——这不是通过 |
| `ERROR` | 工具运行了，但无法给出可信结果 |

最后这个区别正是重点。多数扫描器在工具缺失时仍打绿色对勾；OpenProof 拒绝
这样做：`SKIPPED` 和 `ERROR` 都不计入覆盖率，严重发现也不会被别处的好结果抵消。

它是**验证辅助工具**，不是安全保证。见 [§17](#17-已知限制) 和
[§16](#16-安全边界)。

版本：`0.1.0rc1`——0.1.x 工具的发布候选版，不是成熟的安全产品。

### 2. 为什么选择 OpenProof

- **证据胜过判断。** 每条发现都记录工具、文件、行号、严重度和脱敏片段，
  而不是笼统的"看起来有风险"。
- **诚实的用语。** 没运行的检查报告为 `SKIPPED`，绝不写成 `PASS`；分析器
  崩溃是 `ERROR`，绝不是"没有问题"。
- **本地优先。** 代码从不离开本机。无上传、无遥测、无云端账号、无付费 API。
- **原生支持 CI。** 稳定的退出码契约（`0`–`5`）让流水线能区分真实发现、
  扫描失败和工具缺失。
- **零依赖。** 核心是纯 Python。分析器可选并在运行时探测；缺失只会降低
  覆盖率，绝不会伪造通过。

OpenProof **不**声称能发现所有漏洞、保证代码安全、替代人工安全审查或提供
合规认证。

### 3. 适合谁使用

**适合：** 希望获得"本地检查确实运行过"证据的开发者——提交前、CI 中，或
审查 AI 生成的改动时。也适合有固定工具链、想在密钥、依赖公告和测试上建立
可复现门禁的团队。

**不适合：** 需要认证审计的合规团队、渗透测试，或想把它当作上线前唯一
门禁的场景。它不运行任意脚本，也不会修改你的代码。

### 4. 核心功能

| # | 功能 | 效果 |
|---|---|---|
| 1 | **Git diff 分析** | 工作区、已暂存和 `<base>...HEAD` 改动；支持中文/空格路径；排除二进制与超大文件；干净工作区和非 git 时会明确说明回退。 |
| 2 | **密钥检测** | 安装 gitleaks 时优先使用；否则用内置正则回退（AWS、GitHub、Slack、OpenAI、Google、私钥、JWT、数据库 URI、通用赋值、凭据文件中的 dotenv `KEY=value`）。所有报告中的值均脱敏。 |
| 3 | **静态分析** | Python 用 `ruff` + `bandit`，Go 用 `go vet`，JS/TS 用 `eslint`（仅当项目已有配置）。 |
| 4 | **依赖审计** | `npm audit`、`pip-audit`、`osv-scanner`；审计所有存在的清单类型；无法查询的清单报告为未审计，绝不写成干净。 |
| 5 | **测试执行** | `pytest -q`、`go test ./...` 或经过安全检查的 `npm test`；180 秒超时；install/build/deploy/clean 脚本会被拒绝。 |
| 6 | **风险评级** | 五个维度、明确规则、最差维度优先、考虑覆盖率。`CRITICAL` 发现不会被平均掉。 |
| 7 | **审计报告** | `openproof-report.md`（13 节，给人看）和 `openproof-report.json`（`schema_version: "1.0"`，给机器用）。 |
| 8 | **CI/CD 门禁** | `--fail-on` 阈值、`--fail-on-incomplete`、退出码 `0/1/2/3/4/5`、stdout 输出 JSON 供自定义门禁使用。 |

### 5. 工作原理

OpenProof **不自带任何分析器**。它编排你 `PATH` 上已有的程序。

| 能力 | OpenProof 内置 | 需要外部工具 |
|---|---|---|
| Git 改动检测 | — | `git` |
| 密钥检测 | 正则回退（9 类规则） | `gitleaks`（推荐） |
| Python 静态分析 | — | `ruff`、`bandit` |
| Go 静态分析 | — | `go vet`（需要模块） |
| JS/TS 静态分析 | — | `eslint` + 项目已有配置 |
| 依赖审计 | 清单探测 | `npm audit`、`pip-audit`、`osv-scanner` |
| 测试执行 | 框架探测、安全命令允许清单 | `pytest`、`go`、`npm` |
| 风险评级、覆盖率、报告、退出码 | **是——全部内置** | — |

不会自动下载任何东西。工具缺失会产生带原因和安装名称的 `SKIPPED`，绝不产生
`PASS`。子进程使用 argv 列表（绝不用 `shell=True`），并受硬超时限制。

### 6. 安装

完整步骤（含 Python 准备和虚拟环境）：
[`docs/user-guide/zh/01-installation.md`](docs/user-guide/zh/01-installation.md)。

系统要求：Python 3.9+（本发布候选版只在 CPython 3.13 上实际运行过）、pip、
可选的 `git`。Windows 11 + CPython 3.13.14 是**已验证**平台；Linux/macOS 和
Python 3.9–3.12 预计可用，但**未验证**。

从 wheel 安装（推荐）——不会拉取任何依赖：

```bash
python -m pip install openproof-0.1.0rc1-py3-none-any.whl
```

从源码包安装（构建需要 `setuptools>=77`）：

```bash
python -m pip install "setuptools>=77" wheel
python -m pip install openproof-0.1.0rc1.tar.gz
```

验证：

```bash
openproof --version      # openproof 0.1.0rc1
openproof scan --help
python -m openproof.cli --version   # 当 `openproof` 不在 PATH 上时
```

可选分析器（提高覆盖率）：

```bash
python -m pip install pytest ruff bandit pip-audit
```

`gitleaks` 和 `osv-scanner` 是独立二进制——从官方发布版安装并放到 `PATH`。
详见 [`docs/user-guide/zh/08-external-tools.md`](docs/user-guide/zh/08-external-tools.md)。

卸载：

```bash
python -m pip uninstall openproof
```

此前扫描生成的报告是普通文件，不会被移除；如不再需要证据，请自行删除
输出目录。

### 7. 快速开始

五条命令，从零到报告：

```bash
# 1. 安装（你下载的 wheel）
python -m pip install openproof-0.1.0rc1-py3-none-any.whl
```

创建一个小项目（第 2 步）。macOS / Linux：

```bash
mkdir demo && cd demo
# 由两部分拼接，避免本 README 出现密钥形状的字面量。
printf 'AWS_KEY = "AKIA%s"\n' "ZZ7Q2XK9MN4PQTUV" > app.py
```

Windows PowerShell：

```powershell
mkdir demo; cd demo
'AWS_KEY = "AKIA{0}"' -f 'ZZ7Q2XK9MN4PQTUV' | Set-Content -Encoding utf8 app.py
```

然后扫描、读取报告、获取机器可读结果：

```bash
# 3. 扫描（把两份报告写入 ./reports）
openproof scan . --output reports

# 4. 读取人类可读报告
cat reports/openproof-report.md        # macOS / Linux
type reports\openproof-report.md       # Windows cmd

# 5. stdout 上输出机器可读结果，不写文件
openproof scan . --format json --no-report
```

第 3 步退出码是 **1**，因为假 key 是 `CRITICAL` 发现。删掉那一行再跑：
没有其他发现时退出码变成 `0`（若覆盖率低，整体等级可能仍是 `UNKNOWN`——
这与"发现"不是一回事）。

### 可视化工作台

`openproof serve` 会在 CLI 写入的同一份任务存储之上，启动一个只读的可视化工作台：

```bash
openproof serve          # http://127.0.0.1:8765（仅监听本机）
```

每一次运行都会以三个独立信号呈现——执行状态、裁决、证据完整性——并且可以浏览证据、
查看渲染后的 HTML 报告、查看 Agent 与任务的关系图。工作台不写任何数据：创建运行仍然
只能通过 CLI。界面支持简体中文与 English 双语切换，并会记住你的选择。

构建产物随 wheel 一起发布。需要从源码重建时：

```bash
cd web && npm install && npm run build
```

### 8. 用法示例

```bash
# 扫描另一个目录
openproof scan /path/to/project

# 把报告写到别处（不存在则创建）
openproof scan . --output ./reports

# 只关心 HIGH 及以上
openproof scan . --fail-on high

# 要求完整审计：若某个扫描器未安装则退出 4
openproof scan . --fail-on high --fail-on-incomplete

# 与基准分支比较（使用 <base>...HEAD）
openproof scan . --base main

# 只报告，绝不因发现让进程失败
openproof scan . --fail-on none

# 在报告中保留绝对路径（默认关闭）
openproof scan . --include-path

# 高保障场景：忽略任何项目本地 baseline（不认可任何内容）
openproof scan . --no-baseline

# 把本次扫描的真实发现快照写入本地签名 baseline
openproof scan . --baseline openproof-baseline.json

# 后续扫描：只有新增发现阻断；已知发现仍保留在报告中
openproof scan . --since-baseline openproof-baseline.json

# 同时把同一批发现写成 SARIF 2.1.0 文件（仅本地，不上传）
openproof scan . --sarif reports/openproof.sarif

# PR 模式：只让指定提交之后变更文件中的发现进入门禁
openproof scan . --since "$BASE_SHA" --fail-on high

# 把同一次扫描渲染成紧凑 Markdown PR 评论（仅 stdout）
openproof scan . --since "$BASE_SHA" --format pr-comment --no-report

# 把评论写到本地文件；不会调用 GitHub API
openproof scan . --since "$BASE_SHA" --format pr-comment \
  --comment-output pr-comment.md --no-report

# 把每条真实发现解释成稳定的 JSON（给开发者或 MCP 客户端）
openproof scan . --format explain --no-report
```

上面每个参数都对照过 `openproof scan --help`。默认值见
[CLI 参考](docs/user-guide/zh/11-cli-reference.md)；每条命令的作用和可能出错
的地方见[第一次扫描指南](docs/user-guide/zh/02-first-scan.md)。

`--sarif PATH` 会从与 JSON 报告相同的真实发现生成合法的 SARIF 2.1.0 JSON
文档。默认路径隐私与其他报告完全一致；只有加 `--include-path` 才会在 SARIF
位置中写入绝对路径。干净扫描输出 `results: []`；没有真实位置的发现省略
`locations`；SARIF 写入失败会退出 `5`，且不会留下半截文件。OpenProof 绝不
上传任何数据。若要在 GitHub code scanning 中显示结果，请在你自己的 workflow
里用 GitHub 的 `upload-sarif` 步骤（或任意 SARIF 2.1.0 消费方）上传生成的
文件；本仓库尚未提供上传 workflow 或 GitHub Action。

`--baseline PATH` 与 `--since-baseline PATH` 是互斥的本地文件选项。前者把当次
扫描的真实发现写入带校验和的 JSON 快照；每条记录含稳定的 SHA-256 `id`（由规范
化规则、安全相对路径、行号、严重度、命中行内容摘要组成）、规则、严重度、相对
路径、行号和内容摘要。文档顶层有规范化 SHA-256 `checksum`：baseline 被篡改或
截断时，扫描开始前即以退出 `5` 拒绝。后续 `--since-baseline` 扫描会把 baseline
中已有的 ID 从阻断发现中移除，并以 `status: known` 记录在
`checks.<name>.metrics.since_baseline_known_findings`；只有新的 ID 进入门禁。
干净或无新增扫描退出 `0`。默认 baseline 不含本机绝对路径和密钥字面量；只有
`--include-path` 会写入绝对文件路径，而 finding `id` 始终使用相对路径，跨机器
可比。该 checksum 是完整性校验，不是身份认证签名。

### 9. 扫描结果

终端显示五行——每项检查一行——然后是结论：

- `[1/5] Git Changes Analysis` — 上下文，不是质量门禁。这里的 `SKIPPED`
  只表示"没有 git 仓库 / 没有 diff"，回退机制已扫描所有源文件。
- `[2/5] Secret Detection` 至 `[5/5] Automated Tests` — 用于覆盖率的四项
  **门禁检查**。
- `Final Risk Level` — 最差的维度（见 [§10](#10-风险等级)）。
- `Check Coverage` — 已执行的门禁检查 / 4。
- `Gate:` — 退出决策及其原因。

两个报告文件写入 `--output`（默认：当前目录）：

- `openproof-report.md` — 13 节：项目信息、扫描时间、git 改动、工具与版本、
  密钥、静态分析、依赖、测试、风险、覆盖率、问题与位置、修复建议、未完成检查。
  示例：[`docs/sample-report.md`](docs/sample-report.md)。
- `openproof-report.json` — 同样的数据，`schema_version: "1.0"`。顶层键：
  `schema_version`、`tool_version`、`project_path`、`scan_time`、`git`、
  `checks`、`risk`、`recommendations`。契约：[`docs/schema.md`](docs/schema.md)。

```bash
# 需要 jq；否则在编辑器里打开文件
jq -r '.risk.overall' reports/openproof-report.json
jq -r '.checks.secrets.findings[] | "\(.severity) \(.file):\(.line) \(.category)"' \
  reports/openproof-report.json
```

两份报告都在内存中渲染，暂存到**目标目录**的临时文件，flush 并 `fsync`
后用 `os.replace` 移到位。暂存失败时两个文件都不动；第二个提交失败时第一个
回滚。**两个文件不是一个原子操作**——两次 `os.replace` 之间崩溃可能留下
一份新报告和一份旧报告。请比较 `scan_time` 与 Markdown 头部，或把退出 `5`
视为"这一对可能不完整"。

### 10. 风险等级

| 等级 | 你应该 |
|---|---|
| `CRITICAL` | 停止并在上线前修复 |
| `HIGH` | 合并前修复，除非你能说明理由 |
| `MEDIUM` | 复核；结合上下文通常可接受 |
| `LOW` | 无紧急事项 |
| `UNKNOWN` | 运行的检查不足——安装工具后重跑，不要把它当成安全 |

整体等级 = 安全风险、代码质量、依赖风险、测试结果、检查覆盖率中最差者。
`CRITICAL` 发现强制整体至少为 `HIGH`。若覆盖率低于 50% 且没有具体发现，
整体是 `UNKNOWN`，而不是让人安心的 `LOW`。完整规则：
[`docs/risk-rules.md`](docs/risk-rules.md)。

### 11. 退出码

退出状态是稳定契约：已有编号的含义永不改变。可以新增编号，但不会复用。

| 退出码 | 含义 | 典型原因 |
|---|---|---|
| `0` | 扫描完成；没有内容达到阻断阈值。 | 项目干净，或发现低于 `--fail-on` |
| `1` | 扫描完成；至少一项发现达到阈值。 | 默认策略下的 `CRITICAL` 密钥 |
| `2` | 用法错误——什么都没扫描。 | 路径缺失/不是目录、`--output` 是文件、参数非法 |
| `3` | 扫描本身失败（内部错误）。 | 某个扫描模块意外抛异常 |
| `4` | 审计无法确认安全。 | 某项检查为 `ERROR`、`FAIL` 但无发现，或使用 `--fail-on-incomplete` 时有检查被跳过 |
| `5` | 扫描完成，但报告无法写入。 | 只读或磁盘已满、报告文件被其他程序打开、权限被拒绝 |

多个条件同时满足时的优先级：**`2` → `3` → `5` → `1` → `4` → `0`**。

报告在退出码判定**之前**写入，因此 `1`、`4`、`5` 不会让你丢失本已存在的
证据。不会为了改变退出码而丢弃任何发现。

| `--fail-on` | 阻断条件 |
|---|---|
| `critical` *(默认)* | `CRITICAL` |
| `high` | `CRITICAL`、`HIGH` |
| `medium` | `CRITICAL`、`HIGH`、`MEDIUM` |
| `low` | `CRITICAL`、`HIGH`、`MEDIUM`、`LOW` |
| `none` | 没有发现会阻断（`ERROR` 仍返回 `4`） |

`INFO` 从不阻断。单靠 `SKIPPED` 不会让运行失败；`ERROR` 则总会。
`--fail-on-incomplete` 会额外把被跳过的门禁检查变成 `4`。

> **0.1.0rc1 中的行为变更。** 该 RC 的早期版本总是退出 `0`，即使是
> `CRITICAL`。如果某脚本依赖这一点，请传 `--fail-on none`。证据：
> `docs/FINAL-EXIT-CODE-REVIEW.md`（仅存在于源码仓库，不在发布包中）。

### 12. Git Diff

默认扫描改动内容。它运行只读的 `git status` 和 `git diff --name-status`，
合并工作区、已暂存、未跟踪以及 `<base>...HEAD` 的改动。不会暂存、提交或
推送。路径以 NUL 分隔解析，因此空格和中文字符都能正常工作。

```bash
openproof scan .                 # 未提交的改动
openproof scan . --base main     # 功能分支对比 main
openproof scan . --base v1.4.0   # 对比某个 tag
```

如果没有 diff（工作区干净、没有仓库或缺少 git），OpenProof 会回退到扫描项目
根目录下所有源文件，并在报告第 3 节和第 13 节说明。二进制文件、大于 2 MiB
的文件以及超过 500 个的改动会被排除；删除的文件没有内容可扫描。完整指南：
[`docs/user-guide/zh/03-git-diff.md`](docs/user-guide/zh/03-git-diff.md)。

### 13. Baseline

带自身测试的仓库常含假 key。OpenProof 不会全局忽略 `tests/`，也不内置任何
允许清单。项目可选择在自己的根目录放置 baseline 文件
`.openproof-baseline.json`：

```json
{
  "version": 1,
  "entries": [
    {
      "path": "tests/test_secrets_scanner.py",
      "line_sha256": "sha256:<64 hex chars>",
      "reason": "Synthetic AWS docs example key used as scanner test input",
      "rule": "aws_access_key"
    }
  ]
}
```

每条记录是**精确的相对路径**加上**整行源码**的 SHA-256。改动该行会让例外
失效，因此把假值换成真值会重新变成发现。`rule` 可选；填写时必须是规范规则族。
绝对路径、`..`、缺少理由和格式错误的文件都会被拒绝且不抑制任何内容。
逐字节相同的重复记录会被警告并忽略；**冲突的**重复记录会以
`baseline_status: conflict` 拒绝整份 baseline 且不抑制任何内容。

被认可的发现**不会被删除**：它们带着原始严重度、位置和理由移到
`checks.secrets.metrics.acknowledged_findings`，并出现在 Markdown 报告中。
两份报告都显示 **raw / acknowledged / effective** 计数——只有 effective
发现能阻断门禁。`baseline_status` 是 `not-present`、`active`、`invalid`、
`conflict`、`disabled` 之一。只有 `secrets` 检查受影响；静态分析、依赖和
测试发现绝无法通过 baseline 消除。安装的 wheel 中**没有**任何 baseline。

`baseline_file_sha256` 是实际读取到的 baseline 字节的 SHA-256 **内容指纹**——
**不是数字签名**。请与独立复核过的值比较。baseline 是可信的项目配置。

对于不得信任任何项目本地配置的审计，运行
`openproof scan . --no-baseline`：它忽略每条记录，记录
`baseline_status: disabled` 和 `baseline_disabled: true`，显示
`acknowledged 0` / `effective == raw`，风险与退出码与未使用 baseline 的扫描
完全一致。完整指南：
[`docs/user-guide/zh/15-baseline.md`](docs/user-guide/zh/15-baseline.md)。

#### 只报告新增发现（`--baseline` / `--since-baseline`）

这与上面的项目本地认可清单是**两套不同机制**：本机制把真实发现快照成本地
文件，后续扫描只报告新增项。它不会直接删除发现——已知项移入报告 metrics，
仍然可见。

```bash
openproof scan . --baseline openproof-baseline.json
openproof scan . --since-baseline openproof-baseline.json --output reports
```

```json
{
  "schema": "openproof-signed-baseline/1",
  "version": 1,
  "findings": [{
    "id": "sha256:157fd32964ffa4b2ae77500d8c5161c2",
    "rule": "aws_access_key",
    "severity": "CRITICAL",
    "file": "src/app.py",
    "line": 1,
    "content_sha256": "sha256:e58a26ff..."
  }],
  "checksum_algorithm": "sha256",
  "checksum": "sha256:46fbb0f9..."
}
```

两个参数互斥（同时使用退出 `2`）。baseline 缺失、非法 JSON、schema 不兼容或
校验和不匹配都会在扫描前退出 `5` 且不写报告——没有"静默当作全是新增"的
回退。baseline 写入沿用其他报告的分阶段原子写。该设计借鉴
Yelp/detect-secrets（Apache-2.0）的哈希身份思想，未复制上游源码；见
[采用登记册](docs/research/OPEN-SOURCE-ADOPTION-REGISTER.md) §13。

#### 13.1 PR 模式（`--since` / `--format pr-comment`）

`openproof scan . --since <sha>` 是 **PR 范围**扫描：用标准库 `subprocess`
执行 `git diff --name-only <sha>` 获取变更文件，从 **git 仓库根**扫描，并只让
这些文件中的发现进入门禁。选择仓库根是刻意的：git 返回的变更路径相对仓库根；
若再拼到子目录扫描根上，就是已知的静默漏报缺陷。位置参数若是子目录，只用于
缩小变更集合，绝不作为扫描根。这里选择"全量扫描后按真实文件路径过滤"，而非
另造一套"只扫描指定文件"的走法，是为了不改动既有发现/脱敏/报告管线，也避免
路径重定位带来的漏报。

- 无变更文件 → 退出 `0`，stderr 明确输出 `no changed files since <sha>`。
- `<sha>` 无效、不是 commit，或当前目录不是 git 仓库 → 退出 `2` 并在 stderr
  说明原因，不执行扫描。
- `--since` 与 `--base`、`--baseline`、`--since-baseline` 互斥（同时传入退出 `2`）。
- 不传 `--since` 时行为、退出码与报告结构完全不变。

`--format pr-comment` 把**同一批真实发现**渲染成紧凑 Markdown：标题行 + 每条
发现的严重度图标 / 规则 / `file:line` / 脱敏消息 + 门禁结论。它复用已有密钥与
路径脱敏，即使使用 `--include-path` 也不会输出密钥字面量或本机绝对路径。
干净或无范围内发现时输出非空的 `✅ no new findings.` 评论，并写明
`Gate: **ALLOW**`。评论默认写到 stdout；`--comment-output PATH` 写到本地文件。
OpenProof **不调用** GitHub API、不写 workflow、不自动发评论；是否外发由调用方
决定。

```markdown
## OpenProof PR review — BLOCK (exit 1)

Scope: `--since 9f3ac1d` · 1 changed file(s) · 1 finding(s) in scope.
Gate threshold: `critical`.

- 🔴 **CRITICAL** `aws_access_key` — `src/app.py:1` — AWS access key id (pattern: aws_access_key)

Gate: **BLOCK** (exit 1) — 1 finding(s) at or above CRITICAL.
```

该结构借鉴 reviewdog/reviewdog（MIT）的 diff → comment → fail-level 思想；未复制
上游源码。见[采用登记册](docs/research/OPEN-SOURCE-ADOPTION-REGISTER.md) §14
和[PR 模式指南](docs/user-guide/zh/16-pr-mode.md)。

#### 13.2 Agent 验证钩子（`install-hook` / `hook`）

`openproof install-hook` 是**显式的一次性启用**。它只在仓库的 git hooks 目录写入
一个受管理的 `pre-commit` 小脚本；扫描本身从不触碰 `.git`。已有钩子绝不会被覆盖，
`openproof install-hook --uninstall` 只删除带 OpenProof 标记的文件。重复安装是空操作。

提交时脚本调用 `openproof hook`，后者直接复用 PR 模式的
`openproof scan . --since HEAD --format pr-comment --no-report` 路径。变更文件发现、
子目录 rebase 修复、脱敏和退出码都是同一份代码，不是第二套实现。命中达到
`--fail-on`（默认 `critical`）的发现时非零退出，git 拒绝提交；干净改动退出 `0`。
首次提交没有 `HEAD` 时扫描整棵工作树——所有受版本控制的文件都是新文件。

```bash
cd your-project
openproof install-hook                 # 显式启用；不覆盖已有钩子
openproof install-hook --fail-on high  # 可选：更严格阈值
openproof install-hook --uninstall     # 可逆：只删除带我们标记的文件
```

钩子不写报告文件、不上传任何内容，只输出与 §13.1 相同的脱敏 PR 风格评论。
设计思想借鉴 pre-commit/pre-commit（MIT），未复制上游源码——见
[采用登记册](docs/research/OPEN-SOURCE-ADOPTION-REGISTER.md) §15 与
[钩子指南](docs/user-guide/zh/17-agent-hook.md)。

#### 13.3 结果可解释性（`--format explain`）

`openproof scan . --format explain --no-report` 在 stdout 输出带版本的 JSON 文档
（`openproof.explain/1.0`），门禁说明仍在 stderr——与 `--format json` 完全一致。
它不新增、不删除、不重新评分任何发现：每条解释都来自本次扫描真实产生的规则
id/category、严重度、脱敏证据与记录位置。工具没有记录 file+line 时，
`location.has_position` 为 `false`，绝不编造位置。

每条发现会说明规则来源（`builtin-regex` / `external-tool` / `test-runner`）、
严重度的出处（内置规则表、gitleaks 对齐表或产生该发现的工具判定）、如何在本地
核验，以及哪些抑制路径**真正适用**：项目本地 `.openproof-baseline.json` 只能
确认**密钥类**发现，`--since SHA` 只把门禁收窄到变更文件。文档还带上门禁结论、
阈值和未执行检查的提示，MCP 客户端无需自行推导策略即可解释 `exit 1` / `exit 4`。

解释层会再次脱敏路径与密钥字面量，即使其他输出格式用了 `--include-path` 也一样。
不上传任何内容。现有 `text`、`json`、`pr-comment` 输出与全部退出码均不变。见
[可解释性指南](docs/user-guide/zh/18-explainability.md)。

#### 13.4 批量扫描（`batch`）

一次调用扫描多个显式本地项目，得到确定性、脱敏的汇总——用于 CI 矩阵与本地
多仓库巡检：

```bash
# 显式路径，最多 8 个并发目标（默认 4）
openproof batch ./service-a ./service-b ./libs/shared --workers 4

# UTF-8 清单：每行一个路径，'#' 为注释，相对路径相对清单位置解析
openproof batch --targets ./targets.txt --format json --output batch.json

# 复用单仓的可读/机器视图
openproof batch --targets ./targets.txt --format explain --no-baseline
openproof batch --targets ./targets.txt --format sarif
```

每个目标由**未改动的** `scan` 引擎独立扫描。无效路径、权限错误或超时会如实记录为
`error` 结果——绝不静默当作 PASS，也不影响其他目标。结果顺序稳定：串行
（`--workers 1`）与并发运行产生相同文档。每条发现都带目标 id、脱敏标签和单向
指纹；不输出绝对路径或密钥字面量。退出码：`0` 全部干净、`1` 任一命中、
`4` 目标不完整/出错、`3` 扫描失败、`2` 批量用法错误。见
[批量扫描指南](docs/user-guide/zh/19-batch-scanning.md)。

#### 13.5 本地历史与趋势

把真实扫描结果沉淀为本地历史，并在同源本地网页中查看。记录是**显式启用**的：
`scan` 与 `batch` 默认绝不写历史。

```bash
# 从已有的真实 JSON 输出记录脱敏摘要
openproof scan . --format json --no-report > openproof-report.json
openproof history record --from openproof-report.json \
  --dir .workbench/history

# 生成确定性聚合文档给本地 UI（不含生成时间戳）
openproof history aggregate --dir .workbench/history \
  --output openproof/webui/static/trends.json
openproof serve            # 打开 /trends，或 /trends?data=/trends.json

# 可选：删除本地记录（需显式确认）
openproof history clear --dir .workbench/history --yes
```

记录只含时间戳、脱敏的目标 id/指纹、规则/严重度计数与门禁结论——没有绝对路径、
密钥字面量或原始发现文本。损坏行会被跳过并计数；空历史输出诚实的空文档。
不上传任何内容，不调用任何网络服务。见
[历史与趋势指南](docs/user-guide/zh/20-history-trends.md)。

#### 13.6 多语言与配置凭证规则

内置检测器还能识别 `.env`、YAML / JSON / TOML / INI / properties 配置、CI 变量文件
（`.github/workflows/*.yml`、`.gitlab-ci.yml`）中的真实凭证，以及常见语言里的硬编码赋值。
这些规则是**增量式（additive）**的：每条既有规则、输出 schema 与退出码都保持不变。新增 token
规则覆盖 Stripe live key、Anthropic、npm、GitLab PAT、SendGrid 与 Google OAuth；启发式赋值规则
覆盖 snake_case、camelCase、SCREAMING_SNAKE 与 kebab-case 形态的凭证键名。

误报被有意识地控制：placeholder / 示例 / 模板值会被丢弃（或降级为 `possible`），测试与夹具路径
降低一个严重度等级，Shannon 熵下限与序列检测会剔除 `passwordpassword`、`abcdefghijklmnop`
一类的填充值。赋值类发现一律为 `MEDIUM/possible`，因此启发式规则永远不会抬高默认的
`critical` 门禁。证据与所有其他发现走同一条脱敏链——不含完整密钥、不含绝对路径、不上传。
新规则 id 可被 `--format explain` 解释，并作为 SARIF `ruleId` 出现。
见[多语言规则指南](docs/user-guide/zh/21-multi-language-rules.md)。

#### 13.7 MCP 服务器（stdio）

OpenProof 可作为 **Model Context Protocol** 工具服务器通过 stdio 运行：

```bash
python -m openproof.mcp_server
```

它使用换行分隔的 JSON-RPC 2.0（`initialize`、`notifications/initialized`、
`tools/list`、`tools/call`），暴露六个工具：`openproof_scan`、
`openproof_explain`、`openproof_sarif`、`openproof_batch`、
`openproof_history_record` 与 `openproof_history_aggregate`。这是一个**独立入口**：
它 import 与 CLI 相同的模块级函数，但绝不运行 CLI 本身，因此 stdout 只承载协议帧
（诊断信息走 stderr）。它完全基于标准库——不使用 MCP SDK，`dependencies = []` 保持不变。
每个结果都复用 CLI 的脱敏链：无绝对路径、无密钥字面量、不上传。唯一的写入是显式调用的
历史记录工具，只写本地 JSONL。用 `mcpServers` 配置块即可接入 WorkBuddy、Claude 或 Cursor
（见 [MCP 服务器指南](docs/user-guide/zh/22-mcp-server.md)）。

### 14. CI/CD 集成

> **验证状态：** 下面的长工作流是**静态示例**，只在本地做过 YAML 解析，
> 没有在本仓库执行。仓库根目录的 composite action 则由
> `.github/workflows/action-smoke.yml` 在 GitHub 官方 runner 上做真跑 smoke；
> 见 §14.1。

工作流不得把退出码合并成一个。下面这个完整示例处理 `0`–`5`，即使失败也上传
报告，并以原始退出码重新退出：

```yaml
name: OpenProof
on:
  pull_request:
  push:
    branches: [main]
permissions:
  contents: read
jobs:
  openproof:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0          # --base 合并基点所需
      - uses: actions/setup-python@v5
        with:
          python-version: "3.13"
      - name: Install OpenProof
        run: |
          python -m pip install --upgrade pip "setuptools>=77" wheel
          python -m pip install .
          python -m pip install pytest ruff bandit pip-audit
          openproof --version
      - name: Scan
        id: scan
        run: |
          set +e
          args=(scan . --fail-on high --output openproof-reports)
          if [ -n "${{ github.base_ref }}" ]; then
            args+=(--base "origin/${{ github.base_ref }}")
          fi
          openproof "${args[@]}"
          rc=$?
          echo "exit_code=$rc" >> "$GITHUB_OUTPUT"
          exit 0                   # 保持作业存活，以便上传产物
      - name: Upload reports
        if: always()
        uses: actions/upload-artifact@v4
        with:
          name: openproof-reports
          path: openproof-reports/
          if-no-files-found: warn
      - name: Enforce the gate
        if: always()
        run: |
          rc="${{ steps.scan.outputs.exit_code }}"
          echo "OpenProof exit code: $rc"
          exit "${rc:-3}"
```

退出码 `1`、`2`、`3`、`4` 会让作业失败；`5` 也会失败，但那是基础设施问题，
**不是**漏洞。`--fail-on-incomplete` 会把被跳过的门禁检查变成 `4`——仅在 CI
镜像保证每个工具都已安装时使用。见
[`docs/user-guide/zh/12-ci-cd.md`](docs/user-guide/zh/12-ci-cd.md)。

若要把结果交给 GitHub code scanning，可在扫描命令中加
`--sarif openproof-reports/openproof.sarif`，再在你自己的 workflow 里用 GitHub
的 `github/codeql-action/upload-sarif` 步骤（或其他 SARIF 2.1.0 消费方）上传
这个本地文件。OpenProof 只在本地生成 SARIF，不上传、不调用 GitHub API；
下面的 composite action 同样只写本地文件，上传与否由你自己的 workflow 决定。

### 14.1 Composite action（不安装、不上传）

在仓库根目录提供 `action.yml`。它用 runner 预装的 Python 3.9+ 直接执行本仓库的
`run.py scan`；不安装依赖、不下载任何东西、不调用 GitHub API、不上传文件。

```yaml
- uses: actions/checkout@v4
- id: openproof
  uses: CYQ111999/openproof@main
  with:
    path: .                     # 默认
    fail-on: critical           # 默认；取值与 CLI 一致
    output: openproof-reports   # 默认；JSON/Markdown 报告目录
    # sarif: custom/openproof.sarif  # 可选；默认 <output>/openproof.sarif
    # include-path: "true"           # 默认 "false"（路径脱敏）
- name: 可选的 code scanning 交接（由你的 workflow 负责，不属于 action）
  uses: github/codeql-action/upload-sarif@v3
  with:
    sarif_file: ${{ steps.openproof.outputs.sarif-report }}
```

| 输入 | 默认值 | 含义 |
|---|---|---|
| `path` | `.` | 待扫描的项目目录 |
| `fail-on` | `critical` | CLI 阈值：`critical`、`high`、`medium`、`low`、`info`、`none` |
| `output` | `openproof-reports` | `openproof-report.json` / `.md` 的目录 |
| `sarif` | 空 | SARIF 路径；空则写 `<output>/openproof.sarif` |
| `include-path` | `false` | 设为 `true` 才在报告中写绝对路径 |

输出：`json-report`、`markdown-report`、`sarif-report`、`exit-code`（CLI 原始
退出码；即使 action 步骤失败，后续步骤也能读取）。退出码严格保持 `0`（干净）、
`1`（发现门禁）、`2`（用法错误）、`3`（扫描失败 / 无 Python）、`4`（不完整）、
`5`（报告写入失败）。缺少 Python 记为 `3`；任何非零 CLI 退出码都会让 action
步骤失败，除非你设置 `continue-on-error: true` 并自行检查 `exit-code`。

### 15. 隐私

**路径隐私默认开启。** 报告不含本机绝对路径、主目录或用户名：

| 模式 | 命令 | `project_path` | 工具输出路径 |
|---|---|---|---|
| 默认 | `openproof scan .` | `<redacted-project-path>` | `<redacted-path>` |
| 关闭 | `openproof scan . --include-path` | 真实绝对路径 | 真实路径 |

脱敏作用于每个字符串字段：`project_path`、`git.repo_root`、git 文件路径、
检查摘要、工具原始 stdout/stderr、发现的文件/消息/证据、metrics、风险理由和
建议。字段名、类型和 `schema_version` 不变。密钥**值**在进入任何报告前脱敏，
包括工具在 stdout/stderr 回显的密钥，形如 `AKIA…LE (len=20)`。

无遥测、无上传、无付费 API、无自动修复。详细边界和已知缺口见
[`docs/user-guide/zh/13-privacy.md`](docs/user-guide/zh/13-privacy.md)。

### 16. 安全边界

- **只读 git。** 只用 `git status`、`git diff`、`git rev-parse`；不用
  `add`/`commit`/`push`/`checkout`/`stash`。
- **不用 shell。** 每个子进程都是 argv 列表；绝不用 `shell=True`。
- **固定允许清单。** 只运行已知工具；被扫描项目里的脚本不会被执行，除非是
  受认可的运行器调用。
- **测试安全过滤。** `install`、`deploy`、`migrate`、`clean`、`curl`、shell
  链式操作等会被拒绝；npm `pre*`/`post*` 钩子和 `script-shell` 覆盖会跳过测试检查。
- **硬超时。** 每个子进程 10–240 秒；超时是 `ERROR`，不是 PASS。
- **受控报告写入。** 两个固定文件名，用 `fsync` + `os.replace` 暂存，部分失败
  时回滚，临时文件总是删除。

OpenProof 无法保护你免受 `PATH` 上被篡改的分析器影响，报告只是那些工具返回
内容的证据——不是认证。见 [`SECURITY.md`](SECURITY.md)。

### 17. 已知限制

**验证状态（逐工具如实说明）。** 只有下列工具在真实机器上针对真实项目运行过。
其余工具已实现并用夹具做了单元测试，但**未**在真实环境中验证：

| 工具 | 真实环境验证 |
|---|---|
| `git` | 是——Windows、真实仓库、Unicode/空格路径 |
| `gitleaks` v8.18.4 | 是——真实二进制、真实报告 |
| `osv-scanner` v2.1.0 | 是——真实二进制、Go 锁文件 |
| `pytest` 9.2.0 | 是——通过的测试套件、失败测试、收集错误 |
| `ruff` 0.17.6 | 是——在夹具上产生真实发现 |
| `bandit` 1.9.4 | 是——在夹具上产生真实发现 |
| `pip-audit` 2.10.1 | 是——真实公告查询（`requests==2.31.0` → 6 个 CVE） |
| `npm audit` | 是——真实 registry 查询（报告 `lodash@4.17.20`） |
| `go vet`、`go test` | 是——真实 Go 模块，含 vet 错误和失败测试 |
| `eslint` | **未测试**——没有可用的 eslint 二进制/配置 |

其他限制：

- 内置正则检测器是回退方案，**不是** gitleaks 的替代品；可能漏掉不常见的
  密钥格式。凭据文件中的 dotenv 式赋值是 `MEDIUM` / `possible`，因为仅凭
  名称只是启发式判断。
- **`osv-scanner` 使用 `--no-resolve`**——不解析传递依赖；只检查被扫描锁文件中
  列出的包。
- 依赖审计需要网络访问。离线时检查为 `ERROR`，绝不会是"无漏洞"。
- 静态分析覆盖 Python、Go 和 JS/TS。其他语言会被跳过。
- 测试执行只运行固定的安全命令允许清单；自定义脚本按设计是 `SKIPPED`。
- 全项目回退扫描上限为 300 个源文件、每个 2 MiB。
- 凭据文件（`.env`、`.npmrc`、`.pypirc`、`.netrc`、`.git-credentials`、
  `id_rsa*`、`*.pem/.key/.pfx/.p12/.jks/.keystore/.ppk`）会做密钥扫描，但它们
  不是源码，因此静态分析和测试会忽略它们。
- **已验证运行环境仅限 Windows 11 + CPython 3.13.14。** Linux/macOS 和
  Python 3.9–3.12 未验证。
- OpenProof 不检测所有漏洞，不保证代码安全，也不能替代专业安全审计。
- **从未对 OpenProof 自身做过第三方安全审计。**

### 18. 路线图

计划中的工作，价值从高到低（完整清单见 [`ROADMAP.md`](ROADMAP.md)）：

1. GitHub Actions 封装，上传 JSON/SARIF 产物。
2. SARIF 2.1.0 输出，用于 GitHub code scanning。
3. 扫描历史，让第二次运行显示*新增*发现（针对已知测试密钥的项目本地 baseline
   已经存在——见 [§13](#13-baseline)）。
4. PR 评论模式和 `--since <sha>`。
5. Agent 验证钩子：变更文件命中发现时拒绝提交。
6. 结果可解释性：`--format explain` 输出稳定 JSON，说明规则来源、严重度依据、
   证据、位置与抑制路径。
7. 多项目批量扫描：`openproof batch` 以有上限的并发汇总显式本地目标，并逐目标隔离失败。
8. 本地历史与趋势：显式 `history record|aggregate` 为本地网页提供确定性的发现趋势。

后续：自定义分析器插件机制、更多语言（Rust、Java、Ruby）。

### 19. 贡献

欢迎贡献。从这里开始：

```bash
python -m pip install -e ".[dev]"
python -m unittest discover -s tests     # 必须保持全绿
python run.py scan . --output .tmp-check
```

开 PR 前请读 [`CONTRIBUTING.md`](CONTRIBUTING.md)——它涵盖开发环境、测试标准
和如何新增扫描规则。基本规则包括：零运行时依赖、`SKIPPED`/`ERROR` 绝不是
`PASS`、退出码契约只增不改、不修改源码、不用 `shell=True`。不要删除、跳过或
弱化已有测试。

模块地图：[`docs/architecture.md`](docs/architecture.md)。可选分析器许可证：
[`docs/THIRD-PARTY.md`](docs/THIRD-PARTY.md)。

**反馈：** 通过 [GitHub Issues](https://github.com/CYQ111999/openproof/issues)
报告 bug 和功能请求（模板在 `.github/ISSUE_TEMPLATE/`）。外部贡献请 fork + PR，
遵守[公开贡献规则](docs/PUBLIC-CONTRIBUTION-GOVERNANCE.md)。安全问题见
[`SECURITY.md`](SECURITY.md)；请勿公开 issue。

文档：[双语用户指南](docs/user-guide/README.md)、
[风险规则](docs/risk-rules.md)、[JSON schema](docs/schema.md)、
[报告示例](docs/sample-report.md)。

### 20. 许可证

OpenProof 以 **Apache License 2.0** 发布。见 [`LICENSE`](LICENSE) 和
[`LICENSE-DECISION.md`](LICENSE-DECISION.md)。你可以商业使用、修改和再分发，
前提是保留许可证和归属声明。该许可证包含明确的专利授权。可选第三方分析器
**不**打包在内——见 [`docs/THIRD-PARTY.md`](docs/THIRD-PARTY.md)。
