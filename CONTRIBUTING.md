# Contributing to OpenProof

Thanks for contributing. This file covers setup, the test bar, the pull-request
process, and the review boundaries that a PR must respect. For the security
reporting channel see [`SECURITY.md`](SECURITY.md); for the Chinese version of
this page see [`CONTRIBUTING-zh.md`](CONTRIBUTING-zh.md).

Discussion stays technical and respectful. There is no CLA to sign.

## 1. Ground rules

A PR that breaks any of these will be sent back:

1. **Zero runtime dependencies.** `openproof/` imports and runs on a bare
   Python interpreter. Test tooling belongs in the `dev` extra.
2. **`SKIPPED` and `ERROR` are never `PASS`.** A check must distinguish "ran
   and found nothing", "did not run", and "ran but failed".
3. **The exit-code contract is append-only.** Codes `0`–`5` keep their meaning.
   A new code needs a design discussion first.
4. **The JSON schema is stable.** Adding an optional field is a schema change:
   bump `schema_version` and update the docs.
5. **No source modification.** OpenProof never edits, stages, commits or pushes
   the project it scans. Analyzers must not use auto-fix flags.
6. **No `shell=True`.** Subprocesses take argv lists via
   `openproof.utils.run_command`.
7. **Tests ship with the change.** A bug fix needs a regression test that fails
   before the fix.

## 2. Development setup

CI runs Python 3.10 and 3.13; the package declares `>=3.9`. Use a supported
3.x interpreter.

```bash
git clone <repository-url> openproof
cd openproof
python -m venv .venv
# Windows:  .venv\Scripts\activate
# POSIX:    source .venv/bin/activate
python -m pip install --upgrade pip "setuptools>=77" wheel
pip install -e .
```

`pip install -e .` installs the core tool with **no dependencies**. To run the
test suite, install the dev extra instead:

```bash
pip install -e ".[dev]"        # pytest, ruff, build
```

External analyzers (`gitleaks`, `osv-scanner`, `bandit`, `pip-audit`) are
optional and detected at runtime. Tests that need a real binary skip when it is
absent.

## 3. Running the tests

The canonical command is:

```bash
python -m pytest tests -q
```

Always pass the `tests` path. Do **not** run bare `pytest` from the repository
root: `fixtures/` contains deliberately failing sample projects used as scan
input, and a root-level collection will pick them up as if they were tests and
report false failures. Those fixtures are data, not a test suite.

The equivalent unittest runner is also supported and must stay green:

```bash
python -m unittest discover -s tests
```

Useful variants:

```bash
python -m pytest tests -q -k report_write        # one area
python -m unittest tests.test_exit_codes -v      # one module
```

Never delete, skip or weaken an existing test to make a change pass. If a test
encodes the bug you are fixing, change the assertion **and** explain why in the
PR.

## 4. Review boundaries (read before opening a PR)

These areas are maintainer-only. External PRs touching them are rejected:

- the protected kernel under `openproof/runtime/` — the modules listed in
  [`CODEOWNERS`](CODEOWNERS) (currently 12, e.g. `contract.py`, `planner.py`,
  `goalrun.py`, `governance.py`, `verdict.py`, `evidence.py`, `taskstore.py`,
  `workflow.py`, `registry.py`, `mcp.py`, `adapters.py`, `events.py`);
- `.github/workflows/`;
- `docs/PUBLIC-CONTRIBUTION-GOVERNANCE.md`;
- `pyproject.toml` runtime dependencies (must stay `dependencies = []`) and
  `web/package.json`.

Further hard rules:

- **No credential literals.** Test and example credentials must be built at
  runtime from a prefix plus a body, or be obvious placeholders. Never commit a
  complete-looking real key. GitHub push protection will block such content.
- **No history rewriting.** Do not `reset`, `amend` or `force push`. If push
  protection rejects a commit, create a **new corrective commit** — never amend
  an existing one. Tokens stay in shell variables; never print or commit them.
- **`docs/design/` is untracked scratch space.** Do not add or commit it.
- **No absolute local paths or personal data** in code, tests or docs. Use
  relative paths.

## 5. Verify your change with a real scan

Before opening a PR, scan a small local project and check the output by hand:

```bash
python run.py scan . --no-report
python run.py scan . --format json          # inspect schema_version and checks.*
python run.py scan . --sarif /tmp/out.sarif # optional SARIF sanity check
```

Inspect the exit code (`0` clean, `1` blocking finding, `4` incomplete, `5`
internal error). Open the JSON and confirm that findings carry real rule ids and
severities, and that no absolute path or secret literal leaked into the output.
A change that alters output must keep the schema and exit codes stable.

## 6. Commit convention

Use short, imperative, Conventional-Commits-style subjects:

```
feat: add SARIF output for batch scans
fix: correct path redaction outside common roots
docs: add MCP server guide
test: cover empty-history aggregate
chore: bump dev dependencies
```

One concern per commit, one concern per PR. Do not mix a feature with
formatting churn.

## 7. Submitting a change

1. Open an issue first for anything larger than a typo or one-line fix.
2. Branch from the default branch; keep the diff focused.
3. Include tests and, for user-visible changes, docs under `docs/`.
4. Run `python -m pytest tests -q` and paste the summary into the PR.
5. Describe **what changed and why**, plus anything you deliberately did not do.

PR checklist (also in the template):

- [ ] `python -m pytest tests -q` is green
- [ ] new behaviour has a test
- [ ] docs updated if the CLI or output changed
- [ ] no new runtime dependency
- [ ] no protected-kernel / workflow / governance file touched
- [ ] no absolute paths, tokens or personal data in the diff
- [ ] no `reset` / `amend` / `force push` used

## 8. Adding a check

**A new secret pattern:** add a tuple to `PATTERNS` in
`openproof/secrets_scanner.py` `(name, regex, Severity, confidence, description)`;
choose severity by impact, not match ease; route evidence through
`redact_secret`; add a positive test (synthetic value built at runtime) and a
negative test (placeholder that must not match); keep complete-looking secrets
out of source.

**A new external tool:** detect with `find_tool("name")` (missing → `SKIPPED`
with an install hint); run through `run_command([...], cwd, timeout=...)`;
map output to `Finding` objects with real severity; classify clean / findings /
crash-timeout as `PASS` / `FAIL` / `ERROR`. Add it to the README verification
matrix only after running it against a real project — fixture tests do not
count.

**A new language:** add the extension to `language_of` in `openproof/utils.py`,
dispatch in the relevant analyzer, and update the README coverage table.
Languages without a real tool must report `SKIPPED`, never be silently omitted.

## 9. Changing exit codes or the report writer

Read the review docs under `docs/` first. `tests/test_exit_codes.py` pins the
numbers and `tests/test_report_write.py` pins failure behaviour (rollback,
cleanup, exit `5`). Reports are written **before** the exit code is decided.
Never drop a finding to change a code.

## 10. Documentation

Every command in the docs must run against the current CLI. Mark anything you
could not verify as unverified; never describe a planned feature as working.
English and Chinese pages are both welcome — keep the existing page structure.

## 11. Release process (maintainers)

1. Freeze code; update `CHANGELOG.md` and the version in `pyproject.toml` and
   `openproof/__init__.py` (they must match).
2. Run both test runners.
3. Build with `python -m build`; inspect wheel and sdist (no tests, fixtures,
   local paths or credentials).
4. Install the wheel in a clean venv and run a real scan.
5. Record SHA-256 of both artifacts; tag and publish only after the release
   readiness review is signed off.
