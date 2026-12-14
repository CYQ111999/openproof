<!-- lang-nav -->
> **Language:** English | [简体中文](../zh/08-external-tools.md)

# 8. External tools

OpenProof ships **no analyzers**. It calls programs that are already on your
`PATH` and reports the ones it could not find as `SKIPPED`. This page lists
every tool it can use, how to install it, and what happens when it is missing.

## 8.1 Tool map

| Tool | Used by | Missing → | Install |
|---|---|---|---|
| `git` | Git Changes | `SKIPPED`, whole-project fallback | system package manager |
| `gitleaks` | Secret Detection | built-in regex fallback (`WARNING`-level confidence) | standalone binary |
| `ruff` | Static (Python) | `SKIPPED` if `bandit` is also missing | `pip install ruff` |
| `bandit` | Static (Python) | `SKIPPED` if `ruff` is also missing | `pip install bandit` |
| `go` | Static + Tests (Go) | `SKIPPED` | Go toolchain |
| `eslint` | Static (JS/TS) | `SKIPPED` | `npm install --save-dev eslint` |
| `npm` | Deps + Tests (Node) | `SKIPPED` | Node.js installer |
| `pip-audit` | Deps (Python) | `SKIPPED` | `pip install pip-audit` |
| `osv-scanner` | Deps (Go/Rust/Ruby, fallback) | `SKIPPED` with "manifest(s) not audited" | standalone binary |
| `pytest` | Tests (Python) | `SKIPPED` | `pip install pytest` |

"Missing" never means `PASS`. Each one produces a summary naming what to
install, and the report's section 13 lists the exact reason.

## 8.2 Python tools

```bash
python -m pip install pytest ruff bandit pip-audit
```

They land in the scripts directory of the **current** environment. If
`ruff --version` works but OpenProof still says "ruff: not installed", the
scripts directory is not on `PATH`:

```bash
python -c "import sysconfig; print(sysconfig.get_path('scripts'))"
```

The most common cause is installing into a virtual environment and then running
`openproof` from outside it (for example by its full path). Activate the
environment first, or run OpenProof from the same environment. OpenProof does
not import analyzers as Python modules — it executes them from `PATH`.

`pip-audit` and `osv-scanner` need network access to advisory databases. Behind
a proxy that blocks them, the dependency check is `ERROR` — never "clean".

## 8.3 gitleaks (recommended)

`gitleaks` is the preferred secret scanner. Without it, OpenProof uses a
built-in regex set covering AWS, GitHub, Slack, OpenAI, Google, private-key
blocks, JWTs, database URIs and generic credential assignments. The built-in
set is a fallback, not an equivalent.

Install from the official GitHub releases (choose the archive for your OS,
unpack, put the binary on `PATH`):

```bash
gitleaks version        # e.g. 8.18.4
```

> The binary download was **not** performed in this environment for this
> release candidate; the integration itself was verified earlier with
> `gitleaks v8.18.4` (real binary, real findings). See the README's
> verification matrix.

When gitleaks is present, its findings keep a real severity: known credential
rules (`aws-access-token`, `github-pat`, `private-key`, …) are `CRITICAL`,
`jwt` is `MEDIUM`, unknown rules stay `HIGH`.

## 8.4 osv-scanner

Needed for Go dependencies, and used as a fallback for manifests that
`npm audit` / `pip-audit` do not cover (`Cargo.toml`, `Gemfile.lock`,
`pom.xml`, `gradle.lockfile`).

```bash
osv-scanner --version   # e.g. 2.1.0
```

OpenProof invokes:

```text
osv-scanner scan source --format json --no-resolve --lockfile <manifest>...
```

`--no-resolve` means transitive dependencies are not resolved. Only packages
listed in the scanned manifest are checked. This is a documented coverage gap,
repeated in every report's dependency detail.

## 8.5 Node.js and Go

```bash
node --version && npm --version    # Node projects
go version                         # Go projects
```

ESLint must be installed **inside the project** (`npm install --save-dev
eslint`) so the project's own config and plugins resolve.

## 8.6 How OpenProof decides a tool is available

`shutil.which(name)` — a lookup on `PATH`. Consequences:

- A tool installed in another virtual environment is invisible.
- On Windows, `.exe`/`.cmd`/`.bat` shims are found the same way.
- Version detection runs `<tool> --version` with a 10-second timeout; a tool
  that hangs is treated as available but with `version = unknown`.
- Tools are executed with the **scanned project** as the working directory, so
  project-local configs (ESLint, pytest, npm) apply.

## 8.7 Timeouts

| Operation | Timeout |
|---|---|
| `git` commands | 60 s |
| Tool version probe | 10 s |
| Static analysis | 180 s |
| `npm audit` | 180 s |
| `pip-audit` / `osv-scanner` | 240 s |
| Test execution | 180 s |

A timeout produces `ERROR` with the partial output in the detail, never a
silent `PASS`.

## 8.8 Checking what actually ran

```bash
openproof scan . --format json --no-report | python -c "import json,sys; d=json.load(sys.stdin); [print(k, v['status'], '|', v.get('tool',{}).get('name'), '|', v['summary']) for k,v in d['checks'].items()]"
```

The report also has a **Tools & Versions** section listing each tool it found,
its version, and the command it ran.

Next: [reading reports](09-reports.md).
