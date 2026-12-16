# 18. Result explainability (`--format explain`)

OpenProof normally answers "what did the scan find?". `--format explain` adds a
second, **additive** view: "why did this finding fire, how do I verify it, and
which suppression path is real?". It is designed for both developers reading a
CI log and MCP/AI clients that need a stable, parseable structure.

```bash
openproof scan . --format explain --no-report
```

Behavior:

- stdout: one JSON document, `openproof.explain/1.0`, newline-terminated.
- stderr: the same single gate line as `--format json`
  (`gate: BLOCK (exit 1) — ...`).
- exit codes: unchanged (`0/1/2/3/4/5`). The document *reports* the gate; it
  does not change it.
- report files: written as usual unless `--no-report` is given.
- network: none. No GitHub API call, no telemetry, no upload.

## What is guaranteed

1. **No invented data.** Every entry comes from a real finding in this scan.
   No finding is added, dropped or re-scored. No fix advice is guessed.
2. **Honest severity provenance.** `severity.basis` names the actual source:
   - built-in regex / dotenv rule declaration in `secrets_scanner.PATTERNS`;
   - the gitleaks rule parity table (including the default HIGH mapping);
   - static analyzer classification of a real tool diagnostic;
   - advisory data from npm audit / pip-audit / osv-scanner;
   - a real failed test recorded by the test runner.
   If a rule has no metadata, the document says so instead of inventing one.
3. **Honest locations.** `location.has_position` is true only when a real file
   **and** line were recorded and the path was not redacted. Otherwise `file`
   and/or `line` are `null` and `note` explains why. No path is reconstructed.
4. **Re-sanitized privacy.** Text passes through the same path and secret
   redaction again, even when `--include-path` is set for other output.
5. **Real suppression semantics.** `.openproof-baseline.json` acknowledges
   secret findings only, using exact relative path + SHA-256 of the full source
   line; `--no-baseline` disables it. `--since SHA` narrows the gate to changed
   files and never suppresses an in-scope finding.

## Document shape (abridged)

```json
{
  "schema": "openproof.explain/1.0",
  "source_schema_version": "1.0",
  "tool": "OpenProof",
  "tool_version": "0.2.0",
  "scan_time": "2026-12-16T...",
  "gate": {
    "exit_code": 1,
    "label": "BLOCK",
    "threshold": "critical",
    "reason": "1 finding(s) at or above CRITICAL ...",
    "blocking_findings": 1,
    "max_severity": "CRITICAL"
  },
  "scope": { "since": null, "since_baseline_active": false, "include_path": false },
  "summary": {
    "findings": 1,
    "by_severity": { "CRITICAL": 1 },
    "by_check": { "secrets": 1 },
    "checks": [ { "key": "secrets", "status": "FAIL", "tool": "openproof-builtin-regex", "summary": "..." } ],
    "incomplete_checks": ["static: SKIPPED", "dependencies: SKIPPED", "tests: SKIPPED"]
  },
  "findings": [
    {
      "id": "exp-0001",
      "check": "secrets",
      "rule": {
        "id": "openproof-builtin-regex/aws_access_key",
        "tool": "openproof-builtin-regex",
        "category": "aws_access_key",
        "source": "builtin-regex",
        "description": "AWS access key id"
      },
      "severity": {
        "level": "CRITICAL",
        "rank": 4,
        "basis": "Declared CRITICAL by built-in regex rule 'aws_access_key'.",
        "confidence": "high",
        "blocks_gate_at_current_threshold": true
      },
      "message": "AWS access key id (pattern: aws_access_key)",
      "evidence": "AKIA…OP (len=20)",
      "location": {
        "file": "src/keys.py",
        "line": 1,
        "has_position": true,
        "note": null
      },
      "verification": {
        "steps": [
          "Inspect src/keys.py:1 in the local working tree.",
          "Re-run openproof-builtin-regex on the recorded scope and compare its diagnostic with the message in this document.",
          "Check whether the matched value is a live credential or an intentional placeholder; the scanner already downgrades placeholder-looking lines to 'possible' confidence."
        ],
        "rerun": "openproof scan <project> --format explain --no-report"
      },
      "suppression": {
        "baseline": {
          "mechanism": "baseline",
          "applicable": true,
          "state": "not-present",
          "file": ".openproof-baseline.json",
          "how": "Add an entry ... with the exact relative path, the sha256 of the full source line, and a reason; editing that line voids the entry. --no-baseline disables all entries."
        },
        "since": {
          "mechanism": "--since SHA",
          "applicable": true,
          "current": null,
          "how": "Narrow the gate to findings in files changed since a commit; findings outside that diff do not block. A finding inside a changed file still blocks."
        }
      }
    }
  ],
  "notes": [
    "Explanations are derived from this scan's real findings; this layer adds no detection, no severity and no location.",
    "Incomplete checks: static: SKIPPED, dependencies: SKIPPED, tests: SKIPPED. Absence of findings there is not a clean verdict."
  ]
}
```

## Consuming from MCP / AI tools

- Parse stdout as JSON; ignore stderr for data, but surface the `gate` object.
- Use `findings[].severity.blocks_gate_at_current_threshold` to explain why the
  process returned `1` while other findings did not block.
- Use `summary.incomplete_checks` and `notes` to avoid claiming "safe" when
  checks were `SKIPPED` or `ERROR`.
- Treat `location.has_position: false` as "no verifiable position"; do not
  fabricate a line number for the model.
- The document is a view of the scan result. It does not re-run tools and does
  not carry fix patches.

## Limits

- Explanations describe what the detectors actually recorded. A tool that
  reports no file/line cannot be explained more precisely after the fact.
- `--format explain` does not change the JSON report schema or SARIF; use
  `--sarif` when a code-scanning platform needs SARIF.
- As with every output format, a human must decide whether a finding is real
  before applying a baseline entry.

Next: [CI/CD integration](12-ci-cd.md).
