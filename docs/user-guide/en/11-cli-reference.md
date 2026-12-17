<!-- lang-nav -->
> **Language:** English | [简体中文](../zh/11-cli-reference.md)

# 11. Command-line reference

This page mirrors `openproof scan --help` for `0.1.0rc1`. If a flag is not here,
it does not exist.

> **MCP clients:** the stdio tool server is a separate entry point,
> `python -m openproof.mcp_server` — not an `openproof` subcommand. See
> [22-mcp-server.md](22-mcp-server.md) for the wire protocol, tools and client
> configuration.

## 11.1 Synopsis

```text
openproof [--version] [--help] COMMAND ...
openproof scan [path] [options]
```

`openproof` with no command prints help and exits `0`.

## 11.2 Global options

| Option | Effect |
|---|---|
| `-h`, `--help` | show help and exit `0` |
| `--version` | print `openproof 0.1.0rc1` and exit `0` |

## 11.3 `scan` positional argument

| Argument | Default | Notes |
|---|---|---|
| `path` | `.` | Project directory. Must exist and be a directory, otherwise exit `2`. A git repository is not required. |

## 11.4 `scan` options

| Option | Values / default | Effect |
|---|---|---|
| `--base BASE` | none | Compare against a branch, tag or SHA (`git diff BASE...HEAD`). An unresolvable ref is recorded in the report and the working tree is used instead. A ref starting with `-` is rejected. Mutually exclusive with `--since`, `--baseline` and `--since-baseline`. |
| `--since SHA` | none | PR mode. Runs `git diff --name-only SHA` via stdlib `subprocess`, scans the git repository root, and keeps only findings whose real file path is changed, optionally narrowed to the positional sub-directory. No changed files → exit `0` with `no changed files since SHA` on stderr; invalid SHA / non-git directory → exit `2`. Mutually exclusive with `--base`, `--baseline` and `--since-baseline`. |
| `--format {text,json,pr-comment,explain}` | `text` | Terminal output only. `json` prints the report document on stdout and sends the gate line to stderr. `pr-comment` prints only a compact Markdown comment on stdout (or to `--comment-output`) and sends the gate line to stderr. `explain` prints a versioned JSON explanation document on stdout and the gate line on stderr. Report files are written in all modes unless `--no-report` is given. |
| `--output OUTPUT` | `.` | Directory for the two report files, resolved against the current working directory. Created if missing. If it exists and is a file → exit `2`. |
| `--comment-output PATH` | none | With `--format pr-comment`, write the Markdown comment to this local file (staged/atomic, same writer as reports) instead of stdout. No GitHub API call. An existing directory → exit `2`; a write failure → exit `5`. |
| `--no-report` | off | Do not write report files. `--output` is then ignored. |
| `--sarif PATH` | none | Also write the same findings as a SARIF 2.1.0 JSON file at `PATH` (local file only; nothing is uploaded). Parent directories are created. Written even with `--no-report`. Path privacy follows `--include-path`; a clean scan emits `results: []`. If `PATH` is an existing directory → exit `2`; a write failure exits `5`. |
| `--baseline PATH` | none | Write a local, checksum-sealed JSON snapshot of this scan's real findings. Each row has a stable SHA-256 `id` from canonical rule, safe relative path, line, severity and the digest of the exact source line. No secret literal or absolute path by default; `--include-path` writes the absolute file path but the `id` stays relative. A write failure exits `5` and leaves no partial file. Mutually exclusive with `--since-baseline` (both together → exit `2`), and `PATH` must not be an existing directory (exit `2`). |
| `--since-baseline PATH` | none | Load and verify a baseline before scanning. Findings whose ID is in it are moved to `checks.<name>.metrics.since_baseline_known_findings` with `status: known` and do not reach the gate; only new IDs do. Known rows stay visible in JSON/Markdown reports and the risk is recomputed from remaining findings. Clean/no-new scans exit `0`. Missing, malformed, unsupported-schema or checksum-mismatched files exit `5` with no reports written (fail closed). `PATH` must not be a directory (exit `2`). |
| `--fail-on {none,low,medium,high,critical}` | `critical` | Exit `1` when any finding is at or above this severity. `none` disables the findings gate only; `ERROR` still yields `4`. |
| `--fail-on-incomplete` | off | Also exit `4` when gate checks were `SKIPPED`. |
| `--include-path` | off | Keep absolute local paths in reports (default: redacted). |
| `--no-path` | off | Deprecated no-op, kept for compatibility. Mutually exclusive with `--include-path`; prints a warning to stderr. |

Unknown options and invalid values are rejected by argparse with exit `2`.

## 11.5 Exit codes

| Code | Meaning |
|---|---|
| `0` | scan completed, nothing reached the blocking threshold |
| `1` | scan completed, at least one finding reached the threshold |
| `2` | usage error: bad argument, missing path, path is not a directory, `--output` is a file, `--sarif` / `--comment-output` is a directory, a baseline path is a directory, mutually exclusive history flags are combined, `--since` is not a git repository, or `--since SHA` is not a valid commit |
| `3` | the scan itself failed (internal error) |
| `4` | the audit could not confirm safety (a check `ERROR`, a `FAIL` with no finding, or skipped checks with `--fail-on-incomplete`) |
| `5` | the scan finished but the reports (SARIF, baseline file or PR comment file) could not be written, **or** `--since-baseline` could not be verified before the scan |

Precedence: `2` → `5` (baseline verification, before scanning) → `3` → `5` (file writing) → `1` → `4` → `0`.

## 11.6 stdout / stderr contract

| Mode | stdout | stderr |
|---|---|---|
| `text` | progress table, report paths, gate verdict | warnings, errors, report-write failure |
| `json` | **one** JSON document, nothing else | gate line, warnings, errors |
| `pr-comment` | **only** the Markdown PR comment (empty if `--comment-output` is used) | gate line, `no changed files` notice, warnings, errors |

This means `openproof scan . --format json --no-report | jq .` always parses,
including when the exit code is `1`, `4` or `5`.

## 11.7 Examples

```bash
openproof --version
openproof scan
openproof scan .
openproof scan /path/to/project --output ./reports
openproof scan . --base main --fail-on high
openproof scan . --fail-on high --fail-on-incomplete
openproof scan . --format json --no-report
openproof scan . --no-report
openproof scan . --include-path
openproof scan . --sarif reports/openproof.sarif
openproof scan . --no-report --sarif reports/openproof.sarif
openproof scan . --baseline openproof-baseline.json
openproof scan . --since-baseline openproof-baseline.json
openproof scan . --since HEAD~1 --fail-on high
openproof scan . --since HEAD~1 --format pr-comment --no-report
openproof scan . --since HEAD~1 --format pr-comment \
  --comment-output pr-comment.md --no-report
```

A typical two-run workflow is:

```bash
openproof scan . --baseline openproof-baseline.json       # accept current findings
openproof scan . --since-baseline openproof-baseline.json  # gate on new findings
```

`--since SHA`, `--base BASE`, `--baseline PATH` and `--since-baseline PATH` are
mutually exclusive: they are all "what do we compare against" decisions. For PR
comment rendering and the sub-directory safety rationale, see
[16-pr-mode.md](16-pr-mode.md).

## 11.8 Library use

The same pieces are importable if you want to embed OpenProof:

```python
from openproof.scanner import run_scan
from openproof.report_generator import write_reports, write_sarif
from openproof.exit_codes import evaluate

result = run_scan(".")                     # ScanResult, no I/O to stdout
write_reports(result, "reports")           # path privacy is ON by default
write_sarif(result, "reports/openproof.sarif")  # same privacy contract
decision = evaluate(result, fail_on="high")
print(decision.code, decision.reason)
```

`write_reports` redacts in place on the object you pass (historical behaviour).
`evaluate` never mutates the result and adds nothing to the JSON schema.

Next: [CI/CD integration](12-ci-cd.md).

## 11.9 Agent verification hook (`install-hook`, `hook`)

```text
openproof install-hook [--repo DIR] [--uninstall] [--fail-on LEVEL]
openproof hook [--repo DIR] [--fail-on LEVEL]
```

| Option | Values / default | Effect |
|---|---|---|
| `--repo` | `.` | Directory containing the git work tree. Both commands are explicit; neither is triggered by a scan. |
| `--uninstall` | off (`install-hook` only) | Remove the hook only if it contains OpenProof's markers. Removing a foreign hook is refused with exit `2`. |
| `--fail-on` | `critical` | Severity at or above which the hook blocks a commit. `none` disables the findings gate; `low`/`medium`/`high`/`critical` set a stricter or looser threshold. |

`install-hook` writes `<git hooks dir>/pre-commit` only when no file exists
there. It is idempotent: a second install reports "already installed" and
writes nothing. It never stages, commits or pushes anything. `hook` is the
git-called entry point: it delegates to `scan . --since HEAD --format
pr-comment --no-report` (or a full-tree scan when the repo has no `HEAD` yet),
so findings, redaction and exit codes are identical to PR mode. Findings at or
above the threshold exit `1` and git rejects the commit; a clean change exits
`0`. A bad repository state exits `2`. No report files are written and nothing
is uploaded. See [17-agent-hook.md](17-agent-hook.md).

## 11.10 Result explainability (`--format explain`)

```text
openproof scan [PATH] --format explain --no-report [--fail-on LEVEL]
                 [--since SHA] [--since-baseline PATH]
```

`explain` is an additive output format. It does not change the `text`, `json`
or `pr-comment` outputs, the JSON report schema, or any exit code. stdout is a
versioned JSON document (`schema: openproof.explain/1.0`); stderr keeps the
single `gate: ALLOW|BLOCK ... (exit N)` line, as with `--format json`.

| Top-level key | Meaning |
|---|---|
| `schema`, `source_schema_version`, `tool`, `tool_version`, `scan_time` | Provenance of the underlying scan. |
| `gate` | Real exit code, label, threshold, reason, blocking-finding count and worst severity from `evaluate`. |
| `scope` | `since`, `since_baseline_active`, and a constant `include_path: false`. |
| `summary` | Finding counts by severity and check, real check statuses, and incomplete checks. |
| `findings[]` | One explanation per real finding, sorted by severity then check/rule. |
| `notes` | Baseline state/warnings, incomplete-check caveats and applied scope flags. |

Each `findings[]` entry carries `rule` (id, tool, category, source), `severity`
(level, rank, basis, confidence, `blocks_gate_at_current_threshold`), `message`,
redacted `evidence`, `location` (file / line / `has_position` / note),
`verification` (steps plus a rerun command) and `suppression` (`baseline` and
`--since` applicability, state and how-to).

The severity `basis` always names the real source: a built-in rule declaration,
the gitleaks parity table, the static analyzer's message classification,
advisory data from a dependency tool, or the test runner's recorded failure.
No severity, fix or file position is invented. `location.has_position` is
`false` whenever the tool did not record both a file and a line, or the path
was redacted. Baseline applies to `secrets` findings only; `--since` narrows
the gate to changed files and never suppresses an in-scope finding. Paths and
credential-shaped text are sanitized again here even if `--include-path` was
set. Nothing is uploaded. See [18-explainability.md](18-explainability.md).

### Built-in credential rule ids (no new flag)

The built-in `secrets` detector is additive: it also reports real credentials
in `.env`, YAML/JSON/TOML/INI/properties config, CI variable files and
hardcoded assignments in common languages. No CLI flag was added — these rules
run as part of a normal `scan`, `batch` or `hook`. Token rules that can appear
as `rule.category` / SARIF `ruleId`: `stripe_live_key`, `anthropic_api_key`,
`npm_access_token`, `gitlab_pat`, `sendgrid_api_key`, `google_oauth_token`.
Heuristic assignment rules (always `MEDIUM/possible`):
`config_credential_assignment`, `code_hardcoded_secret`. Their severity basis
in `explain` names `built-in multi-language rule '<id>'`. Placeholder / example
values and test fixtures never upgrade to high confidence; all evidence is
redacted. Exit codes, schemas and existing rule results are unchanged. See
[21-multi-language-rules.md](21-multi-language-rules.md).

## 11.11 Batch scanning (`batch`)

```text
openproof batch [PATH ...] [--targets FILE] [--workers N] [--timeout SECONDS]
                [--format {text,json,explain,sarif}] [--output PATH]
                [--fail-on LEVEL] [--fail-on-incomplete] [--no-baseline]
```

`batch` is an independent entry point. The single-repo `scan` path is untouched.
Targets come only from explicit positional paths or a UTF-8 `--targets`
manifest (one path per line; `#` comments; relative entries resolve against
the manifest directory). No discovery, no globbing, no network.

| Option | Default | Meaning |
|---|---|---|
| `PATH ...` | — | Explicit local project paths (repeatable). |
| `--targets FILE` | — | Manifest of local paths; combined with positionals, de-duplicated. |
| `--workers N` | `4` | Parallel target scans, clamped to `1..8`; `>8` is a usage error (`2`). |
| `--timeout SECONDS` | `300` | Per-target wait budget; a timeout is an `error` outcome, not a PASS. |
| `--format` | `text` | `text`, `json` (`openproof.batch/1.0`), `explain` (per-target explain views) or `sarif` (one SARIF run per scanned target plus a batch summary property). |
| `--output PATH` | — | Also write the rendered summary to a local text file; never uploads, never binary. |
| `--fail-on LEVEL` | `critical` | Same threshold as `scan`, applied per target. |
| `--fail-on-incomplete` | off | Treat a target's skipped checks as incomplete. |
| `--no-baseline` | off | Ignore project-local baselines in every target. |

Each target runs the real `scan` engine in isolation. An invalid path,
permission error or timeout produces a recorded outcome with an `error_type`
(`invalid-path`, `scan-failed`, `timeout`) and a redacted message; other
targets continue. Results are deterministic: `--workers 1` and `--workers N`
produce the same order and document content. Every finding carries a target
`id`, a redacted `label` and a one-way `fingerprint`; no absolute path or
secret literal reaches stdout/stderr or the summary file.

Batch-level exit codes: `0` all targets clean, `1` at least one blocking
finding, `4` an incomplete/error target, `3` scan failure, `2` usage error
(invalid workers, manifest or timeout). A blocking finding takes precedence
over an incomplete target. See [19-batch-scanning.md](19-batch-scanning.md).

## 11.12 Local history (`history`)

`history` is opt-in. `scan` and `batch` never invoke it; they keep their exact
files, schemas and exit codes. Inputs must be real OpenProof JSON documents
(single-repo report, `openproof.batch/1.0`, or `openproof.explain/1.0`).

```text
openproof history record --from FILE [--from FILE ...] [--dir DIR]
                         [--fail-on LEVEL] [--fail-on-incomplete]
openproof history aggregate [--dir DIR] [--top N] [--output FILE]
openproof history clear --dir DIR --yes
```

| Command | Behaviour |
|---|---|
| `record` | Appends one redacted record per scan target. `--from` is repeatable. `--fail-on` derives the gate for a single-repo report (batch/explain carry their own gate). Records are staged and atomically replaced as JSONL. |
| `aggregate` | Pure function of the record file. Emits `openproof.trends/1.0` with `timeline`, `severity_distribution`, `rules_top`, `targets`, `source_count`, `skipped_records` and `notes`. No generated-at field: the same history yields the same bytes. Corrupt or foreign records are skipped and counted. |
| `clear` | Deletes the local records file. `--yes` is required; there is no interactive prompt. |

Default history directory is `.workbench/history` under the current directory.
No absolute path, secret literal or raw finding text is persisted. Nothing is
uploaded and no network call is made. For a single-repo report, the recorded
gate uses `--fail-on` (default `critical`) plus the real check statuses — the
report itself is unchanged. A batch error target records gate `4 / INCOMPLETE`.
See [20-history-trends.md](20-history-trends.md).

## 11.13 Runtime commands (`module`, `run`, `task`, `report`, `doctor`)

These commands run *modules* and keep an auditable task record. They are the
platform layer; `scan` remains the one-shot, in-process path.

```text
openproof module list [--json]
openproof module validate <manifest-or-directory>
openproof run --module <id> --capability <name> [--subject PATH] [--input NAME=PATH]
              [--timeout SECONDS] [--fail-on-incomplete] [--no-report] [--json]
openproof task list [--limit N] [--json]
openproof task show <task-id> [--verify-evidence] [--json]
openproof report --task <task-id> [--format md|html|both] [--output DIR]
                 [--no-verify] [--json]
openproof doctor [--json]
```

| Command | What it does | Non-zero exits |
|---|---|---|
| `module list` | Lists discovered modules, including the built-in `verify.builtin`, with health and rule codes | `0` |
| `module validate` | Validates a manifest against rules `E-01`…`E-12` | `2` when any rule fails |
| `run` | Creates a task directory, invokes one capability, records evidence, decides a verdict | task verdict (`0/1/4`), `2` module not found, `3` internal failure |
| `task show --verify-evidence` | Re-hashes every recorded artifact and its stored copy | `4` on any mismatch |
| `report` | Renders `<task-dir>/reports/report.md` and `.html` | `2` unknown task, `5` could not write |
| `doctor` | Probes runtimes, modules, LLM key, license registry | `4` when a blocking probe fails |

### Task states vs verdicts

`queued → running → succeeded | failed | cancelled` describes *execution*.
`PASS / WARNING / FAIL / SKIPPED / ERROR` describes *the conclusion*. They are
independent on purpose:

* `succeeded` + `ERROR` — the module ran, we could not conclude (e.g. timeout).
* `failed` + no verdict — OpenProof could not finish the run, so no conclusion
  is recorded. `task.json` carries `verdict: null` and a `verdict_code`.

This second case is what an **evidence integrity failure** produces: if a module
points at an artifact it never wrote, or a stored copy no longer hashes to its
id, the task ends `failed` with exit `4`, logs `EVIDENCE_FAILED`, and keeps every
artifact it *could* record. It never degrades to a warning.

### Reports

`run` writes a Markdown and an HTML report after the task record is final;
`--no-report` skips it. The HTML file is self-contained (inline CSS, no scripts,
no network) and marks each evidence record `verified` / `unverified`. A report
always reflects the recorded verdict — a rendering failure is reported on stderr
and never rewrites the task.

The HTML surface is dark by design and prints three independent readings:
**execution** (`succeeded` / `failed`), **verdict** (`PASS`…`ERROR`) and
**evidence integrity** (`verified` / `BROKEN` / `not checked`). They are never
merged, because "the module ran", "we concluded something" and "we can prove it"
are three different questions. When integrity is broken a band above the verdict
states that the run cannot be trusted; the verdict itself is not rewritten.

Styling lives in `openproof/runtime/design.py` (`TOKENS`, `BASE_CSS`,
`document()`, `badge()`, `section()`), not in the renderer. New surfaces —
workbench, task list, evidence browser — import the same module so they differ in
layout but not in language. `python -m pytest tests/test_runtime_report_design.py`
pins the properties that matter: no scripts, no network references, one square
per evidence record, one timeline node per event, and no absolute task path.

### Timeouts

`timeout_s` in a capability is enforced by running the module in its own process
group and terminating the whole tree on expiry (`verify.builtin` included). A
timeout produces `ERROR` and exit `4`, never `0`.

Next: [CI/CD integration](12-ci-cd.md).
