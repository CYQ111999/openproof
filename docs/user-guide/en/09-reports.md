<!-- lang-nav -->
> **Language:** English | [简体中文](../zh/09-reports.md)

# 9. Reading the reports

Every run writes two files into the `--output` directory:

```text
openproof-report.md      human-readable, 13 numbered sections
openproof-report.json    same data, versioned schema for automation
```

Both are written **before** the exit code is decided, so a non-zero code never
costs you the evidence. If neither can be written, the process exits `5` and
says `reports NOT written`.

## 9.1 Markdown report

| Section | Contents |
|---|---|
| 1. Project Information | redacted path, tool version, schema version, branch |
| 2. Scan Time | UTC timestamp |
| 3. Git Change Overview | changed files, `+`/`-` lines, excluded binary/oversized, fallback note, file table |
| 4. Tools & Versions | each tool found, its version, the command used |
| 5. Secret Detection | status, summary, findings table with **redacted** evidence |
| 6. Static Analysis | per-tool summary and findings |
| 7. Dependency Vulnerabilities | auditor, manifest, advisories |
| 8. Automated Tests | command, exit code, passed/failed counts, failure lines |
| 9. Risk Assessment | overall level and the reason per dimension |
| 10. Check Coverage | executed / total, what did not run |
| 11. Issues & Locations | flat list of `severity [check] file:line — message` |
| 12. Fix Recommendations | concrete next actions, including "install X" |
| 13. Incomplete Checks & Reasons | every `SKIPPED`/`ERROR` with its exact cause |

Section 13 is the one to read when the verdict looks odd: it explains why a
check did not run, in the tool's own words.

## 9.2 JSON report

Top-level keys (stable):

```text
schema_version  "1.0"
tool            "openproof"
tool_version    "0.1.0rc1"
project_path    "<redacted-project-path>" by default
scan_time       ISO-8601 UTC
git             { is_repo, repo_root, branch, base, files[], excluded_*, note }
checks          { git_changes, secrets, static, dependencies, tests }
risk            { overall, dimensions[], coverage_percent, executed, total,
                  skipped_keys[], rationale }
recommendations string[]
```

Each entry of `checks`:

```json
{
  "key": "secrets",
  "title": "Secret Detection",
  "status": "FAIL",
  "tool": { "name": "openproof-builtin-regex", "version": "1.0",
            "available": true, "command": "built-in",
            "note": "gitleaks not installed; using conservative built-in patterns" },
  "summary": "1 potential secret(s) in 1 scanned file(s) (1 high/critical, 0 medium/low)",
  "detail": "",
  "findings": [
    { "tool": "openproof-builtin-regex", "category": "aws_access_key",
      "severity": "CRITICAL", "message": "AWS access key id (pattern: aws_access_key)",
      "file": "app.py", "line": 1, "evidence": "AKIA…UV (len=20)",
      "confidence": "high" }
  ],
  "duration_ms": 5,
  "metrics": { "files_scanned": 1, "findings": 1 }
}
```

`status` is one of `PASS`, `WARNING`, `FAIL`, `SKIPPED`, `ERROR`. `severity` is
one of `CRITICAL`, `HIGH`, `MEDIUM`, `LOW`, `INFO`. Field names and types are
part of the contract — see [`../../schema.md`](../../schema.md).

## 9.3 Querying the JSON

Without `jq` (uses only Python):

```bash
python -c "import json; d=json.load(open('reports/openproof-report.json', encoding='utf-8')); print(d['risk']['overall']); print(d['risk']['coverage_percent'])"
```

List findings:

```bash
python -c "import json; d=json.load(open('reports/openproof-report.json', encoding='utf-8')); [print(f['severity'], f['file'], f['line'], f['message']) for c in d['checks'].values() for f in c['findings']]"
```

With `jq`:

```bash
jq -r '.risk.overall' reports/openproof-report.json
jq -r '.checks | to_entries[] | "\(.key)=\(.value.status)"' reports/openproof-report.json
jq -r '[.checks[].findings[]] | length' reports/openproof-report.json
```

## 9.4 How the files are written

Both payloads are rendered in memory, staged to a temporary file **in the
target directory**, flushed and `fsync`-ed, then moved onto the real name with
`os.replace`:

- A reader never sees a half-written report: each file is either the complete
  previous version or the complete new one.
- If staging fails (read-only directory, full disk, permission denied),
  **neither** file is touched.
- If the second file cannot be replaced, the first is rolled back.
- Temporary files are named `.openproof-tmp-*.tmp` and are removed on every
  path, including failures.
- Only the two filenames above are ever written. Nothing else in the directory
  is read, moved or deleted.

**Not guaranteed: the two files are not one atomic operation.** A crash between
the two `os.replace` calls can leave one new report beside one old one. The
rollback is a compensating action, not a transaction. If your automation cannot
tolerate that:

- compare `scan_time` in the JSON with the timestamp in the Markdown header, or
- treat exit `5` as "the pair may be incomplete".

## 9.5 Failure behaviour

| Situation | Exit | Terminal |
|---|---|---|
| Both written | `0`/`1`/`4` | `Report generated:` with relative paths |
| Staging fails (read-only dir, disk full) | `5` | `error: reports NOT written: …` on stderr |
| Second file cannot be replaced | `5` | same, plus `already written before the failure:` |
| `--output` is a file | `2` | `error: output path is not a directory` |
| `--no-report` | `0`/`1`/`4` | no `Report generated:` line |

The error text contains the **errno and system message only** — no absolute
paths — so a pasted terminal transcript stays path-private.

## 9.6 Keeping old reports

OpenProof overwrites the two filenames in the output directory. To keep
history, use a dated directory per run:

```bash
openproof scan . --output "reports/$(date +%Y-%m-%dT%H-%M-%S)"
```

Next: [risk and rules](10-risk-and-rules.md).
