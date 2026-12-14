# OpenProof: verification for code you did not write line by line

*Long-form introduction. Suitable for a blog post, a "Why" page, or the top of
a launch thread. Every claim below is implemented in `0.1.0rc1`.*

---

## The problem with "it looks fine"

AI assistants now write a large share of the code in a typical change. The
review step has not kept up. Two things usually happen:

1. **Nothing runs.** The change is read, nodded at, and merged. No secret
   scanner, no linter, no tests — because setting those up is a separate task.
2. **Another model gives an opinion.** "This looks secure" is a sentence, not
   evidence. It cannot tell you that `bandit` was not installed, or that the
   dependency audit silently skipped your `go.mod`.

The dangerous failure is not a tool that reports a problem. It is a tool that
reports **green** because it never ran.

## What OpenProof does

One command, five checks, one honest verdict:

```text
$ openproof scan . --output reports

[1/5] Git Changes Analysis     SKIPPED  — Not a git repository; scanned all 1 source file(s) instead
[2/5] Secret Detection         FAIL  — 1 potential secret(s) in 1 scanned file(s) (1 high/critical, 0 me…
[3/5] Static Analysis          SKIPPED  — No static analysis tool available for changed languages
[4/5] Dependency Audit         SKIPPED  — No recognized dependency manifest found
[5/5] Automated Tests          SKIPPED  — No recognized test framework configuration

Final Risk Level: CRITICAL
Check Coverage:   1/4 (25.0%)
Not executed:     static, dependencies, tests
Gate:               BLOCK (exit 1)
```

The checks are ordinary, well-understood tools:

| Check | Tools |
|---|---|
| Git changes | `git status`, `git diff` (read-only) |
| Secrets | `gitleaks`, plus a built-in regex fallback |
| Static analysis | `ruff`, `bandit`, `go vet`, `eslint` |
| Dependencies | `npm audit`, `pip-audit`, `osv-scanner` |
| Tests | `pytest`, `go test`, `npm test` (allowlisted) |

OpenProof does not replace them. It decides **what to run, on which files**,
normalizes their output into one report, and — this is the part that matters —
records what did **not** run.

## The one design decision that changes everything

Every check gets exactly one status: `PASS`, `WARNING`, `FAIL`, `SKIPPED` or
`ERROR`. Only the first three count as "executed".

- `SKIPPED` means the tool was missing or not applicable. It is **not** a pass,
  and it lowers coverage.
- `ERROR` means the tool ran but could not produce a trustworthy answer — a
  crash, a timeout, unparseable output, a blocked registry. It is **not** a
  pass either.
- Coverage is `executed / 4`. Below 50%, with no concrete finding, the overall
  level is `UNKNOWN`, not `LOW`.

This is why a scan on a bare laptop usually ends at `UNKNOWN`. That is the tool
refusing to invent a verdict, and it is the whole point.

## Local-first, by construction

- No account, no API key, no telemetry, no code upload.
- The core is pure Python with **zero runtime dependencies**.
- Reports redact local absolute paths by default (`<redacted-project-path>`,
  `<redacted-path>`), and secret values are redacted at creation.
- Git is read-only. Analyzers run without auto-fix. Test commands come from a
  safety allowlist; `install`, `deploy`, `migrate`, shell chaining and npm
  `pre*`/`post*` hooks are refused.

The only network traffic comes from the optional analyzers you install, when
they query their own advisory databases. Offline, those checks become `ERROR` —
never "clean".

## Built for a pipeline, not just a terminal

The exit code is a contract:

| Code | Meaning |
|---|---|
| `0` | nothing reached the blocking threshold |
| `1` | a finding reached the threshold |
| `2` | usage error — nothing was scanned |
| `3` | the scan itself failed |
| `4` | the audit could not confirm safety (an `ERROR`, or incomplete with `--fail-on-incomplete`) |
| `5` | the scan finished, the reports could not be written |

`--fail-on` sets the threshold (`critical` by default, `high` for most teams,
`none` for report-only). Reports are written **before** the code is decided, so
a failing build still has its evidence.

## Try it

```bash
python -m pip install openproof-0.1.0rc1-py3-none-any.whl
cd your-project
openproof scan . --output reports
```

Read `reports/openproof-report.md`. Then install `ruff`, `pytest`,
`pip-audit` (and `gitleaks`, `osv-scanner` as binaries) and run it again —
coverage goes up, and the report says exactly what changed.

## What it does not do

- It does not find every vulnerability, and it does not guarantee code is safe.
- It does not replace a professional security audit.
- It does not install tools for you.
- It does not work on every language: static analysis covers Python, Go and
  JS/TS; tests cover pytest, `go test` and an allowlisted `npm test`.
- It has been verified on **Windows 11 + CPython 3.13 only**. Linux and macOS
  are expected to work but were not executed for this release candidate.
- ESLint integration is implemented and unit-tested, but has not been run
  against a real ESLint binary.
- No third-party security audit of OpenProof itself exists.

## Status

`0.1.0rc1` — a release candidate for a 0.1.x tool. Apache-2.0. The roadmap
(GitHub Actions wrapper, SARIF, baselines, PR comments) is in `ROADMAP.md`.
