# Security boundaries — plain-language guide

This page describes what OpenProof 0.1.0rc1 actually does. It is written for a
developer who has never seen the project before.

## What OpenProof can check

- **Changed files:** when the project is a git repository, OpenProof reads the
  working-tree diff, the staged diff or a `<base>...HEAD` diff. Git is used
  read-only. Without a repository it falls back to scanning source files in
  the project root and says so in the report.
- **Secret-shaped strings:** a built-in regex detector runs everywhere;
  `gitleaks` is used instead when it is installed. Findings are reported with
  severity, file, line and a redacted snippet.
- **Static analysis:** it can call `ruff`/`bandit` for Python, `go vet` for Go
  and `eslint` for JavaScript/TypeScript, when those tools are installed on
  `PATH`.
- **Dependency advisories:** it can call `pip-audit` for Python, `npm audit`
  for Node.js and `osv-scanner` for Go and other lockfiles.
- **Tests:** it can run a small allowlist of safe test commands (`pytest`,
  `go test`, `npm test`) and reports their exit status.
- **Evidence:** it writes a Markdown and a JSON report, redacts local paths and
  secret values by default, and exposes stable exit codes for CI.

## What OpenProof cannot check

- It cannot prove code is safe, and it does not detect all vulnerabilities.
- It does not replace a professional security audit, code review, or testing
  you perform yourself.
- It has no model or AI at runtime; it does not reason about business logic.
- It does not analyze every language: static analysis and test execution are
  limited to the tools listed above.
- It does not recurse into subdirectories for dependency manifests in 0.1.0rc1.
- It does not resolve transitive dependencies for `osv-scanner`
  (`--no-resolve`).
- It does not fix anything: tools run without auto-fix, and only the two report
  files are written.
- It does not guarantee that a report is a complete picture of the project:
  with few tools installed, most checks are skipped.

## Checks that depend on external tools

| Check | Built in? | External program | Needs network? |
|---|---|---|---|
| Git changes | git binary required for diff; fallback is built in | `git` | no |
| Secret detection | **yes**, regex fallback | `gitleaks` (optional, recommended) | no |
| Python static | no | `ruff`, `bandit` | no |
| Go static | no | `go vet` | module download may need network |
| JS/TS static | no | `eslint` + existing project config | no |
| Python dependencies | manifest detection only | `pip-audit` | **yes**, advisory database |
| Go/other dependencies | manifest detection only | `osv-scanner` | **yes**, advisory database |
| Node dependencies | manifest detection only | `npm audit` | **yes**, npm registry |
| Tests | framework detection and safe allowlist | `pytest`, `go`, `npm` | no, unless the project's tests do |

OpenProof itself makes no network calls. If an optional tool is offline it
reports `ERROR` or `SKIPPED` — never "clean".

## How to read the report

- `PASS`: the tool ran and found nothing at the level it checks.
- `WARNING`: low/medium findings; not blocking by default.
- `FAIL`: high/critical findings.
- `SKIPPED`: **the tool did not run**. This is not a pass. It lowers coverage
  and is recorded with a reason.
- `ERROR`: the tool ran but could not produce a trustworthy answer (crash,
  timeout, offline advisory lookup). This also lowers coverage.
- `UNKNOWN` risk: fewer than half of the gate checks executed and there was no
  concrete finding. It means "not enough evidence", not "safe".
- `Coverage` is the fraction of gate checks that actually ran. 25% means only
  one of four checks executed.

## Why a passing scan is not a safety certificate

A scan only reflects the tools that ran, on the files in scope, with the
installed versions and configurations. A missing tool, an unrecognized
manifest, a custom test script, an unusual secret format or an unscanned
subdirectory can all leave real problems invisible. `PASS` means "what ran
did not find a finding at this level", not "the code is secure".

## Why baselines must not be added casually

A baseline acknowledges a known synthetic secret by exact file path plus the
SHA-256 of the entire source line, an optional rule and a mandatory reason.
Adding one hides a real finding if the wrong line is recorded, and a baseline
is **trusted project configuration**: anyone who can edit the file can declare
a finding "known".

For that reason:

- there is no global ignore for `tests/` or `fixtures/`;
- byte-identical duplicates only produce a warning;
- conflicting duplicates (different reason, or different rule for the same
  file+line) reject the whole baseline — no silent "first wins";
- acknowledged findings keep their original severity in the report;
- `openproof scan . --no-baseline` acknowledges nothing for audits that trust
  no local file.

## Why the SHA-256 fingerprint is not a signature

`baseline_file_sha256` (and the archive hashes in the release notes) identify
the **bytes** that were read. Anyone can compute a SHA-256 for a file they
created, so a matching hash does not prove authorship, approval or correctness.
It is useful only when compared with a value you reviewed independently. A
real digital signature would require a private key and a verification chain;
OpenProof does not implement one.

## Why human review is still required

Automated checks are narrow. A human must still read the change for logic
errors, unsafe trust boundaries, credential handling, authorization mistakes
and design problems. Use OpenProof as evidence of what ran, not as a verdict.
