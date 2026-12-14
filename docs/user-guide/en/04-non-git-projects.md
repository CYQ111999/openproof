<!-- lang-nav -->
> **Language:** English | [简体中文](../zh/04-non-git-projects.md)

# 4. Scanning projects without git

OpenProof works on a plain directory: an exported zip, a downloaded template, a
scratch folder, or a repository with a clean working tree. It uses the same
fallback file discovery in all three cases.

## 4.1 What "fallback" means

When there is no diff to scan, OpenProof walks the project root and collects
**source-like files**, up to a fixed budget. The report records this explicitly:

```text
[1/5] Git Changes Analysis     SKIPPED  — Not a git repository; scanned all 6 source file(s) instead
```

and in section 3:

```text
- **Note:** No changed files; scanned all source files in project root (6 file(s)).
```

Each collected file is listed with `change_type: "project-source"` so you can
tell it apart from a real diff.

## 4.2 Which files are collected

| Included | Examples |
|---|---|
| Known source extensions | `.py`, `.go`, `.js`, `.jsx`, `.mjs`, `.ts`, `.tsx`, `.rs`, `.java`, `.kt`, `.rb`, `.php`, `.c`, `.h`, `.cpp`, `.cs`, `.swift`, `.sql`, `.html`, `.css` |
| Shell-ish names | `Dockerfile`, `Makefile`, `*.sh`, `*.bash`, `*.zsh` |
| Docs / config that often hide secrets | `.md`, `.json`, `.yaml`, `.yml`, `.toml` |
| Credential files (always) | `.env`, `.env.*`, `.npmrc`, `.pypirc`, `.netrc`, `.git-credentials`, `.dockercfg`, `credentials`, `id_rsa*`, `*.pem`, `*.key`, `*.pfx`, `*.p12`, `*.jks`, `*.keystore`, `*.ppk` |

| Excluded | Why |
|---|---|
| Unknown extensions (`.txt`, `.log`, `.bin`, extensionless files) | not source-like; avoids noise |
| Hidden files and directories (`.foo`) | except credential files |
| `.git`, `.hg`, `.svn` | version-control internals |
| `node_modules`, `.venv`, `venv`, `__pycache__`, `.deps` | dependencies, not your code |
| `dist`, `build`, `target`, `reports`, `openproof-report`, `op-reports` | generated output |
| `.tox`, `.mypy_cache`, `.pytest_cache`, `.idea`, `.vscode` | tool caches and editor state |
| Files > 2 MiB | size cap |
| `openproof-report.md` / `.json` anywhere | never re-scan its own output |

Credential files are included even though they are not source code: they are the
most common place a real secret lives. They are secret-scanned only — static
analysis and test execution ignore them.

## 4.3 The budget

| Limit | Value | What happens at the limit |
|---|---|---|
| Files collected | 300 | collection stops; the list is sorted and truncated |
| File size | 2 MiB | file skipped |
| Diff entries (git mode) | 500 | note added to the report |

A large monorepo scanned in fallback mode therefore covers the first 300
source-like files in walk order, not the whole tree. Use git mode (or scan a
subdirectory) for big repositories:

```bash
openproof scan services/api --output reports
```

## 4.4 Example

```bash
mkdir plain && cd plain
printf 'x = 1\n' > app.py
printf 'API_KEY=Zx9Qw8Er7Ty6Ui5Op4\n' > .env
openproof scan . --output reports
```

The `.env` file is included, and the dotenv rule flags `API_KEY` as
`MEDIUM` / `possible` — the name is a heuristic, the value is not verified.
`app.py` contributes nothing.

## 4.5 Non-git is not a degraded mode, but it is different

- It scans **everything source-like**, so a finding may be in code you did not
  touch today.
- It cannot show `+`/`-` line counts (there is no diff); the report shows the
  file's total lines instead.
- Coverage and risk rules are identical to git mode.

Next: language-specific setup — [Python](05-python-projects.md),
[Node.js](06-nodejs-projects.md), [Go](07-go-projects.md).
