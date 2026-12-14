# Architecture

## Module map

```text
openproof/
  __init__.py           version + package docstring
  models.py             stable data structures (dataclasses, to_dict/from_dict)
  utils.py              safe subprocess, tool detection, redaction, file helpers
  git_analyzer.py       read-only git diff / status analysis
  secrets_scanner.py    gitleaks + built-in regex detector, redacted evidence
  static_analyzer.py    per-language static tools (ruff/bandit/go vet/eslint)
  dependency_scanner.py npm audit / pip-audit / osv-scanner
  test_runner.py        pytest / go test / safe npm test
  risk_engine.py        explicit, deterministic risk rules
  privacy.py            path redaction applied to every report string
  report_generator.py   Markdown + JSON rendering
  scanner.py            orchestration + fallback file discovery
  exit_codes.py         stable 0/1/2/3/4/5 contract + blocking-gate decision
  report_io.py          staged writes: temp file + fsync + os.replace, rollback
  cli.py                argparse CLI (zero required dependencies)
run.py                  direct launcher (no install needed)
tests/                  unittest suite (stdlib only)
fixtures/sample-project real git repo used for end-to-end tests
```

## Data flow

```text
cli.main → scanner.run_scan
             ├─ git_analyzer.analyze          → GitChanges + CheckResult(git_changes)
             ├─ (fallback discover_source_files if no changes)
             ├─ secrets_scanner.scan(files)   → CheckResult(secrets)
             ├─ static_analyzer.scan(files)   → CheckResult(static)
             ├─ dependency_scanner.scan(root) → CheckResult(dependencies)
             ├─ test_runner.scan(root)        → CheckResult(tests)
             └─ risk_engine.assess(checks)    → RiskAssessment
           → privacy.redact_result (default ON) → placeholders for local paths
           → report_generator.write_reports  → report_io.write_text_files
                                              → openproof-report.md / .json
           → exit_codes.evaluate(...)        → process exit status (0/1/4)
```

Reports are written **before** `exit_codes.evaluate` runs: a non-zero status must
never destroy the evidence that explains it. If writing fails, the process exits
`5` -- the scan succeeded, so `3` would be wrong, and the arguments were valid,
so `2` would be wrong too.

The privacy step runs for the terminal summary and for `--format json` as well,
so every output path (stdout, Markdown, JSON) goes through the same filter.

## Design decisions

1. **Stdlib-only core.** `pytest`, `typer`, `rich`, `pydantic` were unavailable
   in the target environment. Using argparse + dataclasses means OpenProof runs
   anywhere Python 3.9+ exists, with zero install friction. Optional tools are
   detected at runtime.
2. **No shell=True.** Every command is an argv list; user paths cannot inject
   shell commands.
3. **Status vocabulary is a contract.** `CheckStatus.SKIPPED` and `ERROR` are
   distinct from `PASS`. The risk engine treats them as missing evidence.
4. **Evidence is redacted at the source.** `redact_secret()` is applied before a
   `Finding` is constructed, so no report path can leak a raw secret.
5. **Privacy is a value-level filter, not a field rename.** `privacy.py`
   rewrites strings in place (project path, tool output, findings, metrics,
   risk text). The schema stays identical, which is why existing JSON consumers
   keep working after the default flipped to redaction.
6. **Schema versioning.** `ScanResult.schema_version` is emitted in JSON so
   future GitHub Actions integration can handle evolution.
7. **The exit code is derived, not stored.** `exit_codes.py` reads a finished
   `ScanResult` and returns a status plus a reason; nothing is added to the JSON
   schema and nothing in the result is mutated, so the report and the process
   status stay independently verifiable.

## Adding an analyzer

- Create a module exposing `scan(project_path, ...) -> CheckResult`.
- Set `tool` (name/version/available) truthfully.
- Use `SKIPPED` when the tool is absent, `ERROR` on crash/timeout.
- Add findings with real file/line/severity; never synthesize.
- Wire it into `scanner.run_scan` and `risk_engine` dimensions if needed.
- Add unit tests under `tests/`.
