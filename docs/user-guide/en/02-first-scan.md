<!-- lang-nav -->
> **Language:** English | [简体中文](../zh/02-first-scan.md)

# 2. Your first scan

This page takes you from an empty directory to a report you can read, using
only commands that exist in `0.1.0rc1`.

## 2.1 Create a throwaway project

macOS / Linux:

```bash
mkdir demo && cd demo
# Assembled from two parts so the documentation itself contains no
# credential-shaped literal that would trip a secret scanner.
printf 'AWS_KEY = "AKIA%s"\n' "ZZ7Q2XK9MN4PQTUV" > app.py
```

Windows PowerShell:

```powershell
mkdir demo; cd demo
'AWS_KEY = "AKIA{0}"' -f 'ZZ7Q2XK9MN4PQTUV' | Set-Content -Encoding utf8 app.py
```

That key is a **fake, structurally valid AWS key id**. It exists so the first
scan has something to find. Never put a real key in a test file.

## 2.2 Run it

```bash
openproof scan . --output reports
```

On a machine without the optional analyzers you will see exactly this shape:

```text
OpenProof Security & Quality Scanner
============================================
[1/5] Git Changes Analysis     SKIPPED  — Not a git repository; scanned all 1 source file(s) instead
[2/5] Secret Detection         FAIL  — 1 potential secret(s) in 1 scanned file(s) (1 high/critical, 0 me…
[3/5] Static Analysis          SKIPPED  — No static analysis tool available for changed languages
[4/5] Dependency Audit         SKIPPED  — No recognized dependency manifest found
[5/5] Automated Tests          SKIPPED  — No recognized test framework configuration

Final Risk Level: CRITICAL
Check Coverage:   1/4 (25.0%)
Not executed:     static, dependencies, tests

Report generated:
  - reports/openproof-report.md
  - reports/openproof-report.json
Gate:               BLOCK (exit 1)
Gate reason:        1 finding(s) at or above CRITICAL (1 CRITICAL); worst severity CRITICAL.
```

The process exits **1**. That is the intended behaviour: a `CRITICAL` finding
blocks by default.

## 2.3 Read the five lines

| Line | What it means here |
|---|---|
| `[1/5] Git Changes Analysis` | No `.git`, so OpenProof scanned every source file instead. It says so; it does not pretend a diff existed. |
| `[2/5] Secret Detection` | The built-in regex found the AWS key. This is a gate check. |
| `[3/5] Static Analysis` | No `ruff`/`bandit`/`go vet`/`eslint` on `PATH`. `SKIPPED` is **not** a pass. |
| `[4/5] Dependency Audit` | No `requirements.txt`, `pyproject.toml`, `package.json`, `go.mod`… so nothing to audit. |
| `[5/5] Automated Tests` | No pytest config, `go.mod`, or safe `npm test` script. |

`Check Coverage: 1/4` means one of the four gate checks (secrets, static,
dependencies, tests) actually executed. Git is context and is not counted.

## 2.4 Read the reports

```bash
# macOS / Linux
cat reports/openproof-report.md
# Windows cmd
type reports\openproof-report.md
```

The Markdown report has 13 numbered sections. The one you want first is
**Issues & Locations**; the secret is also listed under **Secret Detection**
with a redacted value:

```text
| Severity | Confidence | File | Line | Message |
|---|---|---|---:|---|
| CRITICAL | high | `app.py` | 1 | AWS access key id (pattern: aws_access_key) — evidence: `AKIA…UV (len=20)` |
```

The JSON has the same data:

```bash
python -c "import json; d=json.load(open('reports/openproof-report.json', encoding='utf-8')); print(d['risk']['overall']); print(d['checks']['secrets']['findings'][0]['severity'])"
```

## 2.5 Fix it and re-run

Delete the line (or replace the key with a placeholder), then:

```bash
openproof scan . --output reports
echo $?        # macOS / Linux
echo %ERRORLEVEL%   # Windows cmd
```

Now there are no findings, but static/dependencies/tests are still `SKIPPED`,
so coverage is `1/4` and the overall level is `UNKNOWN` — *not* `LOW`. That is
deliberate: with 25% coverage OpenProof refuses to issue a positive verdict.
The exit code, however, is `0`: nothing reached the blocking threshold, and
`SKIPPED` alone does not fail a run.

Install the optional tools ([08-external-tools.md](08-external-tools.md)) and
coverage rises; with enough checks passing the level becomes `LOW`.

## 2.6 Where the files go

`--output` is resolved against the **current working directory**, not against
the scanned path:

```bash
cd /tmp
openproof scan /path/to/project            # reports land in /tmp
openproof scan /path/to/project --output ./reports   # in /tmp/reports
```

The directory is created if it does not exist. Only two filenames are ever
written: `openproof-report.md` and `openproof-report.json`. Nothing else in
that directory is read, moved or deleted.

## 2.7 Useful variations

```bash
# no files at all, JSON on stdout
openproof scan . --no-report --format json

# report only, never fail the process on findings
openproof scan . --fail-on none

# only HIGH and above should block
openproof scan . --fail-on high
```

Next: [Git diff scanning](03-git-diff.md) or
[reading reports](09-reports.md).
