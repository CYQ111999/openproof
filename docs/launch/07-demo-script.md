# Five-minute demo

A scripted walkthrough: install, scan, read the report, trip the gate, and see
that the evidence survives a failing exit code.

- Script: [`demo.sh`](demo.sh) (bash; works in Git Bash on Windows)
- Time: ~2 minutes of terminal output, ~5 minutes with commentary
- Requirements: Python 3.9+, the wheel. No analyzers needed for the basic demo.

## Run it

```bash
# with openproof already installed
bash docs/launch/demo.sh

# or install a wheel first
bash docs/launch/demo.sh ./dist/openproof-0.1.0rc1-py3-none-any.whl
```

The script creates a fresh temporary directory, writes a three-line Python
file, and never touches anything else. It prints the directory at the end; the
reports are in `<dir>/project/reports`.

## What to say while it runs

### 1. A project with no findings

```text
[2/5] Secret Detection         PASS  — No secrets detected in 1 scanned file(s)
[3/5] Static Analysis          SKIPPED  — No static analysis tool available for changed languages
[4/5] Dependency Audit         SKIPPED  — No recognized dependency manifest found
[5/5] Automated Tests          SKIPPED  — No recognized test framework configuration

Final Risk Level: UNKNOWN
Check Coverage:   1/4 (25.0%)
Gate:               ALLOW (exit 0)
```

Point at the two lines that matter:

- `SKIPPED`, not `PASS` — nothing was installed, so nothing was checked.
- `UNKNOWN`, not `LOW` — 25% coverage is not enough evidence for a positive
  verdict. The exit code is still `0`, because `SKIPPED` alone does not block.

### 2. Plant a fake AWS key

```text
[2/5] Secret Detection         FAIL  — 1 potential secret(s) in 1 scanned file(s) (1 high/critical, 0 me…
Final Risk Level: CRITICAL
Gate:               BLOCK (exit 1)
Gate reason:        1 finding(s) at or above CRITICAL (1 CRITICAL); worst severity CRITICAL.
```

`exit=1`. This is the behaviour change that makes CI usable: the default
threshold is `CRITICAL`, and a critical finding can no longer exit `0`.

### 3. The report survived the failure

```text
== 3. the report still exists even though the gate failed
openproof-report.json
openproof-report.md
overall: CRITICAL
CRITICAL app.py:4 AWS access key id (pattern: aws_access_key)
```

Reports are written **before** the exit code is decided. The evidence explains
the failure; the failure does not destroy the evidence. Note the key itself is
not printed — only the redacted evidence is in the report.

### 4. JSON mode

```text
gate: BLOCK (exit 1) — 1 finding(s) at or above CRITICAL (1 CRITICAL); worst severity CRITICAL.
exit=1
```

stdout is one JSON document (redirected to `/dev/null` here); the gate line goes
to **stderr**. That is why `openproof scan . --format json --no-report | jq .`
works even when the scan fails.

### 5. Report-only mode

```text
exit=0
```

`--fail-on none` disables the findings gate. It does **not** disable the
integrity gate: a crashed analyzer still returns `4`.

## Talking points

| Question | Answer |
|---|---|
| "Does it call an AI?" | No. It orchestrates local tools; no model, no API key. |
| "Does it upload my code?" | No. No telemetry, no network from OpenProof itself. |
| "What if a tool is missing?" | `SKIPPED`, which lowers coverage; never `PASS`. |
| "Why is the level UNKNOWN?" | Coverage below 50% with no concrete finding. Install tools to raise it. |
| "Can I gate CI on it?" | Yes — exit `0`/`1`/`2`/`3`/`4`/`5`, `--fail-on` picks the threshold. |
| "Is it production-ready?" | No. It is a 0.1.0 release candidate; see `README.md` scope. |

## Cleanup

```bash
rm -rf <the directory printed at the end>
```
