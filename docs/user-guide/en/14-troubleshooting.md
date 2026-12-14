<!-- lang-nav -->
> **Language:** English | [简体中文](../zh/14-troubleshooting.md)

# 14. Troubleshooting

Find your symptom, run the diagnostic, apply the fix. If a page says "check the
detail", this command prints every check's status and reason:

```bash
openproof scan . --format json --no-report | python -c "import json,sys; d=json.load(sys.stdin); [print(f\"{k:13} {v['status']:8} {v['summary']}\") for k,v in d['checks'].items()]"
```

## 14.1 Installation

| Symptom | Cause | Fix |
|---|---|---|
| `openproof: command not found` | scripts dir not on `PATH` | `python -m openproof.cli scan .`, or add `python -c "import sysconfig; print(sysconfig.get_path('scripts'))"` to `PATH` |
| `No module named openproof` | installed into another interpreter | `python -m pip install <wheel>` with the same `python` |
| Build fails with `License-Expression` / PEP 639 | setuptools < 77 | `python -m pip install --upgrade "setuptools>=77" wheel` |
| Build fails offline | build requirements unavailable | install the prebuilt wheel instead of the sdist |
| `error: invalid command 'bdist_wheel'` | `wheel` missing | `python -m pip install wheel` |
| Permission denied | system Python | use a virtual environment |

## 14.2 Everything is SKIPPED

This is the normal state on a machine with no analyzers.

```bash
openproof scan . --format json --no-report | python -c "import json,sys; d=json.load(sys.stdin); [print(k, '->', v['detail'][:160]) for k,v in d['checks'].items() if v['status']=='SKIPPED']"
```

Typical reasons and fixes:

| Detail says | Fix |
|---|---|
| `ruff: not installed; bandit: not installed` | `python -m pip install ruff bandit` |
| `pip-audit not installed` | `python -m pip install pip-audit` |
| `pytest not installed` | `python -m pip install pytest` |
| `No recognized dependency manifest found` | add `requirements.txt` / `pyproject.toml` / `package.json` / `go.mod` |
| `No recognized test framework configuration` | add `tests/`, `pytest.ini`, or a `test_*.py` file |
| `go vet: no go.mod` | run `go mod init` in the project |
| `eslint: not installed or no project config` | `npm install --save-dev eslint` + a config file |
| `npm not available` | install Node.js |

A tool that works as `python -m ruff` but not as `ruff` is not on `PATH`;
OpenProof only sees `PATH`.

## 14.3 Risk is UNKNOWN

Not a bug, not a pass. It means fewer than 50% of gate checks executed and no
concrete finding exists, so OpenProof refuses to say `LOW`. Install tools
([08-external-tools.md](08-external-tools.md)) and re-run. Exit code stays `0`
unless you passed `--fail-on-incomplete`.

## 14.4 Unexpected exit codes

### Exit 1 on a project that looks clean

```bash
python -c "import json; d=json.load(open('openproof-report.json', encoding='utf-8')); [print(f['severity'], f['file'], f['line'], f['message']) for c in d['checks'].values() for f in c['findings']]"
```

Common causes: a fake key in a test fixture, a `.env` with a real value, a
`password = "…"` string, a JWT in a sample. Fix the code or raise the threshold
with `--fail-on critical` (already the default) — do not delete findings.

### Exit 2

Nothing was scanned. The message on stderr says which:

| Message | Fix |
|---|---|
| `path not found: …` | check the path; use `.` for the current directory |
| `not a directory: …` | you passed a file |
| `output path is not a directory: …` | `--output` points at an existing file |
| `unrecognized arguments` / `invalid choice` | check `openproof scan --help` |

### Exit 3

The scan itself raised. The message includes the exception type. Re-run with
the same command to confirm; if it repeats, capture the traceback:

```bash
python -c "from openproof.cli import main; raise SystemExit(main(['scan','.','--no-report']))"
```

### Exit 4 with no findings

A gate check is in `ERROR`, or `--fail-on-incomplete` is set and something was
skipped. Find the `ERROR`:

```bash
openproof scan . --format json --no-report | python -c "import json,sys; d=json.load(sys.stdin); [print(k, v['summary'], '|', v['detail'][:200]) for k,v in d['checks'].items() if v['status']=='ERROR']"
```

Typical `ERROR` causes:

| Detail | Cause | Fix |
|---|---|---|
| `pip-audit output not parseable` | proxy/registry returned non-JSON | check network; run `pip-audit -r requirements.txt -f json` manually |
| `npm audit failed to complete` | registry unreachable | check `npm config get registry` |
| `osv-scanner failed` | proxy blocks OSV API | run it manually; or accept the gap |
| `go vet failed to complete` | build error in the module | `go build ./...` |
| `timed out after 180s` | huge project / slow disk | scan a subdirectory |
| `bandit exited 1 with unparseable output` | bandit printed a traceback | run bandit manually |
| `pytest could not complete (exit 2)` | usually a collection error: an import in a test file cannot be resolved | add a `conftest.py` at the project root, or fix the import; run `pytest -q` manually to see the traceback |

If a tool is broken, fix or remove it. `ERROR` is never downgraded to a pass.

### Exit 5

The scan finished, the reports did not. stderr looks like:

```text
error: reports NOT written: could not replace openproof-report.md (PermissionError (errno 13): Access is denied.); it may be open in another program, or the directory may have become read-only
  target: reports/openproof-report.md
  the scan itself completed and the gate verdict is BLOCK (exit 1), but no report file backs it.
  exit 5 means: scan finished, evidence could not be saved.
```

| Cause | Fix |
|---|---|
| Report file open in another program (Windows) | close the viewer/editor |
| Read-only file or directory | clear the read-only attribute / fix permissions |
| Disk full | free space or change `--output` |
| Antivirus holding the file | add an exclusion or retry |

After fixing, re-run. The previous report pair is rolled back, not left
half-written.

## 14.5 Report content

| Symptom | Explanation |
|---|---|
| `project_path` is `<redacted-project-path>` | default privacy. Use `--include-path` if you really need the real path. |
| `Report generated:` missing | either `--no-report` or the write failed (exit `5`) |
| Markdown timestamp differs from JSON `scan_time` | the pair may be from different runs (no cross-file atomicity). Re-run. |
| File path looks like `.\main.go` | shown exactly as the tool printed it; git and report paths use `/` |

## 14.6 Git

| Symptom | Cause | Fix |
|---|---|---|
| `Not a git repository; scanned all N source file(s)` | no `.git`, or `git` missing | expected fallback; install git or ignore |
| `Working tree clean; scanned all N source file(s)` | nothing changed | commit/stage changes, or pass `--base` |
| `Base 'x' not found; compared working tree only.` | ref does not exist locally | `git fetch origin x` first |
| `diff vs base 'x' failed` | shallow clone without merge base | `fetch-depth: 0` in CI |
| `Only first 500 changed files analyzed` | change set too large | scan subdirectories |

## 14.7 Node.js

| Symptom | Cause | Fix |
|---|---|---|
| `npm audit` SKIPPED, mentions `package-lock.json` | no lockfile | `npm install` then re-scan |
| `npm audit` ERROR | registry/proxy | check `npm config get registry` |
| `Test script skipped by safety policy` | script is not a canonical runner, or has a `pre*`/`post*` hook, or `.npmrc` sets `script-shell` | change `scripts.test` to e.g. `jest`; remove hooks |
| ESLint never runs | no config, or eslint not installed locally | add a config, `npm install --save-dev eslint` |

## 14.8 Go

| Symptom | Cause | Fix |
|---|---|---|
| `go vet` SKIPPED, `no go.mod` | not a module | `go mod init <module>` |
| `go vet` WARNING and tests FAIL for the same line | `go test` runs a vet subset | fix the vet finding |
| Dependencies SKIPPED `not audited: go.mod` | no `osv-scanner` | install it, or accept the gap |

## 14.9 Windows-specific

| Symptom | Fix |
|---|---|
| `python` opens the Microsoft Store | use `py -3` or install Python from python.org with "Add to PATH" |
| Chinese/space paths behave oddly | supported; if a tool fails, quote the path. OpenProof parses git output NUL-delimited. |
| File locked during report write | close the viewer; exit `5` is the correct signal |
| Antivirus slows the scan | exclude the project or the output dir |

## 14.10 Still stuck

Collect this and attach it to an issue (it contains no secrets by default):

```bash
openproof --version
python --version
openproof scan . --format json --no-report > openproof-debug.json
```

Review `openproof-debug.json` before sharing: paths are redacted, but finding
messages and relative file names are not.
