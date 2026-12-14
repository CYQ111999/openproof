<!-- lang-nav -->
> **Language:** English | [简体中文](../zh/13-privacy.md)

# 13. Privacy and security boundaries

OpenProof is local-first by design. This page states exactly what is hidden,
what is not, and what the guarantees do **not** cover.

## 13.1 What OpenProof itself does

- **No network calls.** No telemetry, no update check, no upload, no paid API.
  The only network traffic comes from optional third-party tools you install
  (`npm audit`, `pip-audit`, `osv-scanner`).
- **No code modification.** Git is read-only; analyzers run without auto-fix.
- **No arbitrary execution.** Subprocesses are argv lists (never `shell=True`),
  chosen from a fixed tool allowlist; test commands must pass a safety filter.
- **Two output files only.** `openproof-report.md` and
  `openproof-report.json`, in the `--output` directory.

## 13.2 Path redaction (on by default)

| Field | Default | With `--include-path` |
|---|---|---|
| `project_path` | `<redacted-project-path>` | real absolute path |
| `git.repo_root` | `<redacted-project-path>` | real path |
| absolute paths in `detail`, `summary`, tool `command`/`note` | `<redacted-path>` | unchanged |
| finding `file` / `message` / `evidence` | `<redacted-path>` where absolute | unchanged |
| `metrics` values | `<redacted-path>` where absolute | unchanged |
| risk `reason` / `rationale`, recommendations | `<redacted-path>` | unchanged |
| home directory | `<redacted-home>` | unchanged |

What is **not** redacted, by design:

- relative paths (`src/app.py`), file names, line numbers;
- branch names, commit-ish passed to `--base`;
- tool names and versions;
- finding messages and categories;
- the scan timestamp.

A report is therefore still useful for review: it says *which file and line*,
not *which machine*.

## 13.3 How the replacement works

1. Every spelling of the project root (native, forward-slash, backslash) is
   replaced with `<redacted-project-path>`.
2. The home directory is replaced with `<redacted-home>`.
3. Remaining absolute paths are matched by pattern:
   - Windows drive paths (`C:\…`, `C:/…`) and UNC paths (`\\server\share\…`) —
     any path;
   - POSIX paths under `/Users`, `/home`, `/root`, `/tmp`, `/var`, `/opt`,
     `/mnt`, `/media`, `/private`, `/srv`, `/etc`.

**Known gap:** on POSIX, an absolute path outside those roots (for example
`/workspace/repo/...` on a CI runner) is only redacted if it starts with the
scanned project root. Windows has no such gap because every drive path matches.
This was not exercised on a real POSIX machine for this release candidate.

`--no-path` is accepted but is a no-op: redaction has been the default since
this release candidate, and the flag only prints a deprecation warning.

## 13.4 Secret redaction

Secret **values** never reach a report in full. They are rewritten where they
are created, and again over every free-text field before output:

```text
AKIA<16 more characters>UV   ->   AKIA…UV (len=20)
```

Covered shapes: AWS key ids, GitHub tokens, Slack tokens, OpenAI-style keys,
Google API keys, plus `Possible hardcoded password: '…'` messages emitted by
bandit. gitleaks runs with `--redact`, and its already-redacted values are shown
as `(redacted by gitleaks)`.

This is **defense in depth, not a vault**: a secret format outside those shapes
that a tool echoes verbatim could still appear in `detail`. Treat reports as
sensitive if you scanned sensitive code.

## 13.5 Report location and lifetime

- Written only to `--output` (default: the current directory), with fixed names.
- The directory is created if missing; nothing else in it is touched.
- Temporary staging files are created **in that directory** and removed on
  every path (`.openproof-tmp-*.tmp`).
- Reports are plain files with your user's default permissions — OpenProof does
  not change them. On a shared machine, treat the output directory as sensitive.
- Old reports are overwritten, not archived. Use a dated `--output` per run if
  you need history.

## 13.6 Threat model

| Threat | Covered? |
|---|---|
| Accidentally pasting a report with your home path into an issue | Yes — redacted by default |
| A report in CI logs leaking the runner's absolute paths | Mostly — project root and common roots; see the POSIX gap above |
| A secret value appearing verbatim in a report | For known shapes and gitleaks output; not a guarantee |
| A malicious analyzer on your `PATH` | **No** — OpenProof executes it and records what it returns |
| Malicious code in the scanned project | Not executed as code; tests only run an allowlisted command |
| Supply-chain attack on OpenProof's own dependencies | Core has none; optional tools are yours to pin |
| Proving the code is safe | **No** — see below |

## 13.7 What a report is not

A report is a record of what local tools returned at a point in time. It is
not a certification, not a compliance artifact, and not proof that the code is
safe. It cannot detect vulnerabilities that no installed tool knows about, and
it explicitly marks checks it could not run.

## 13.8 Reporting a vulnerability in OpenProof

See [`SECURITY.md`](../../../SECURITY.md) in the repository root. Please do not
open a public issue for a security problem.

Next: [troubleshooting](14-troubleshooting.md).
