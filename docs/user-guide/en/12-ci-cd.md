<!-- lang-nav -->
> **Language:** English | [简体中文](../zh/12-ci-cd.md)

# 12. Exit codes and CI/CD integration

> **Verification status:** the workflow below is a **static example**. It was
> YAML-parsed locally, but it has **not** been executed on GitHub Actions in
> this release candidate. Treat it as a starting point you test in your own
> repository, not as a proven pipeline.

## 12.1 What CI needs from a scanner

1. A non-zero exit when something must be fixed.
2. A *different* non-zero exit when the scanner itself did not work.
3. Artifacts that exist even when the gate fails.

OpenProof provides all three; the only thing a workflow must do is **not
collapse the codes into one**.

## 12.2 Exit codes in a pipeline

| Code | Job should | Retry helps? | Means |
|---|---|---|---|
| `0` | pass | — | nothing at or above the threshold |
| `1` | fail the job, show the report | no | a real finding blocks |
| `2` | fail the job | no | the command was wrong (bad path/flag) |
| `3` | fail the job | maybe | the scan crashed |
| `4` | fail the job | maybe | a check errored / audit incomplete |
| `5` | fail the job, **do not call it a vulnerability** | yes | the scan ran, reports could not be written |

`5` is the one people misread. It does **not** mean "security problem found".
It means the evidence file is missing — a read-only workspace, a full disk, or a
file held open by another process. The gate verdict is still printed to stderr,
so the finding is not lost; only the artifact is.

## 12.3 Choosing `--fail-on`

| Goal | Flag |
|---|---|
| block only on `CRITICAL` (default) | `--fail-on critical` |
| block on `HIGH` and above (recommended for most teams) | `--fail-on high` |
| block on `MEDIUM` too (strict; noisy) | `--fail-on medium` |
| report only, never fail on findings | `--fail-on none` |

`--fail-on` changes **only** the exit code. Findings, severities and
`risk.overall` in the report are identical.

## 12.4 What `--fail-on-incomplete` does

By default a missing analyzer is `SKIPPED` and does not fail the job — a laptop
without `bandit` would otherwise never be green. `--fail-on-incomplete` turns
any skipped **gate check** (secrets, static, dependencies, tests) into exit `4`.

Use it only when the CI image guarantees every tool is installed:

```bash
# in CI, after installing pytest ruff bandit pip-audit gitleaks osv-scanner
openproof scan . --fail-on high --fail-on-incomplete
```

If you add it without installing the tools, the job fails with `4` on every
run — and that is the correct answer: the audit really was incomplete.

## 12.5 A complete GitHub Actions workflow

Save as `.github/workflows/openproof.yml`. It handles all six exit codes,
uploads reports even on failure, and re-exits with the original code.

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
      - name: Check out
        uses: actions/checkout@v4
        with:
          fetch-depth: 0          # needed for the merge base with the PR target

      - name: Set up Python
        uses: actions/setup-python@v5
        with:
          python-version: "3.13"

      - name: Install OpenProof
        run: |
          python -m pip install --upgrade pip "setuptools>=77" wheel
          python -m pip install .
          # Optional analyzers. Remove any you do not want; each missing one
          # becomes SKIPPED, which does not fail the job without
          # --fail-on-incomplete.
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

          case "$rc" in
            0) echo "::notice::OpenProof passed: no finding at or above HIGH." ;;
            1) echo "::error::OpenProof blocked this change: a finding at or above HIGH. See the artifact." ;;
            2) echo "::error::OpenProof usage error: nothing was scanned (bad path or flag)." ;;
            3) echo "::error::OpenProof could not complete the scan (internal error)." ;;
            4) echo "::error::OpenProof could not confirm safety: a check errored or the audit is incomplete." ;;
            5) echo "::error::OpenProof scanned successfully but could NOT write its reports. This is an infrastructure problem, not a vulnerability." ;;
            *) echo "::error::OpenProof returned an unexpected exit code: $rc" ;;
          esac
          exit 0                   # keep the job alive so artifacts upload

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

Notes on the workflow:

- `fetch-depth: 0` is required for `--base`; a shallow clone without a merge
  base makes the three-dot diff fail (OpenProof then retries `base..HEAD` and
  records the failure if both fail).
- `exit 0` in the scan step is deliberate: without it GitHub stops the job
  before the upload step, and you lose the report that explains the failure.
- The final step re-exits with the original code, so branch protection sees a
  failure.
- `if: always()` on the upload means artifacts exist for `1`, `3`, `4` and `5`
  as well. For `5` there may be no files — `if-no-files-found: warn` makes that
  visible without failing the upload step.

## 12.6 Minimal version

If you only want the gate and no artifact handling:

```yaml
      - run: |
          python -m pip install .
          python -m pip install pytest ruff bandit pip-audit
          openproof scan . --fail-on high --output reports
```

The step fails on any non-zero code. You lose the distinction between `1` and
`5`, which is why the full example above exists.

## 12.7 Local equivalent

Run the same thing before pushing:

```bash
python -m pip install -e ".[dev]"
openproof scan . --fail-on high --output .openproof-reports
echo "exit=$?"
```

Add `.openproof-reports/` to `.gitignore`.

## 12.8 GitLab CI

```yaml
openproof:
  image: python:3.13-slim
  before_script:
    - apt-get update && apt-get install -y --no-install-recommends git
    - pip install "setuptools>=77" wheel .
    - pip install pytest ruff bandit pip-audit
  script:
    - openproof scan . --fail-on high --output reports
  artifacts:
    when: always
    paths: [reports/]
```

`script` fails on the first non-zero exit, which is what you want here; the
`artifacts: when: always` still uploads reports for exit `1`/`4`.

## 12.9 Gating on the JSON instead

If you need finer logic than the exit code (for example "fail on `HIGH` only in
`src/`"):

```bash
openproof scan . --no-report --format json > report.json || true
python - <<'PY'
import json, sys
d = json.load(open("report.json", encoding="utf-8"))
bad = [f for c in d["checks"].values() for f in c["findings"]
       if f["severity"] in ("HIGH", "CRITICAL") and f.get("file", "").startswith("src/")]
for f in bad:
    print(f'{f["severity"]} {f["file"]}:{f["line"]} {f["message"]}')
sys.exit(1 if bad else 0)
PY
```

This bypasses the exit code, so remember to check that `report.json` was
actually produced — an empty file means the scan failed, not that it was clean.

## 12.10 SARIF 2.1.0 for GitHub code scanning (local handoff)

`openproof scan --sarif PATH` writes the same findings as a SARIF 2.1.0 JSON
file and nothing else — it does not upload anything or call the GitHub API:

```bash
openproof scan . --fail-on high --output reports --sarif reports/openproof.sarif
```

- Rule ids are de-duplicated; severities map honestly (`CRITICAL`/`HIGH` →
  `error`, `MEDIUM` → `warning`, `LOW`/`INFO` → `note`).
- Findings without a real file/line omit `locations` instead of inventing one;
  a clean scan writes `results: []`.
- Default path privacy applies; only `--include-path` writes absolute paths.
- A SARIF write failure exits `5` and leaves no partial/truncated file.

To show the results in GitHub code scanning, upload the local file from **your
own** workflow with GitHub's `github/codeql-action/upload-sarif` step (or any
other SARIF 2.1.0 consumer). The action below only writes local files; it never
uploads.

## 12.11 Composite action (no install, no upload)

The repository ships `action.yml`, a composite action that runs this
repository's `run.py scan` with the runner's preinstalled Python 3.9+. It runs
`actions/checkout` first, installs nothing, downloads nothing, calls no GitHub
API and uploads nothing.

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
```

| Input | Default | Meaning |
|---|---|---|
| `path` | `.` | Directory to scan |
| `fail-on` | `critical` | CLI threshold: `critical`, `high`, `medium`, `low`, `info`, `none` |
| `output` | `openproof-reports` | Directory for `openproof-report.json` / `.md` |
| `sarif` | empty | SARIF path; empty means `<output>/openproof.sarif` |
| `include-path` | `false` | `true` opts into absolute paths in reports |

Outputs: `json-report`, `markdown-report`, `sarif-report`, `exit-code`. Exit
codes stay exactly the CLI's `0` (clean), `1` (findings gate), `2` (usage),
`3` (scan failed / no Python 3.9+ on PATH), `4` (incomplete), `5` (report write
failed); any non-zero code fails the action step unless you use
`continue-on-error: true` and re-check `exit-code`. Paths are passed through
environment variables, so spaces and quotes are safe.

The action is exercised on GitHub-hosted runners (Ubuntu and Windows) by
`.github/workflows/action-smoke.yml`, covering a clean scan (exit `0`, empty
SARIF), a real CRITICAL finding (exit `1`, matching SARIF result) and default
path privacy (no absolute workspace path or secret literal in SARIF).

Next: [privacy and security](13-privacy.md).
