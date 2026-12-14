# Known limitations — OpenProof 0.1.0rc1

This is the complete list of unresolved or unverified items for this release
candidate. It is intentionally not shortened for marketing.

## Verification scope

- **Self-scan coverage was 25%** (1 of 4 gate checks executed in the clean
  environment). Only the secrets check ran; an `UNKNOWN` risk level is not a
  security certificate.
- **Windows 11 + CPython 3.13.14 only.** Linux and macOS were not executed.
  Pure-stdlib code is expected to work, but POSIX path redaction covers known
  roots plus the scanned root; a path such as `/workspace/...` may remain.
- **CPython 3.9–3.12 and PyPy were not executed.** `requires-python = ">=3.9"`
  is a declaration; PyPy is unsupported.
- **GitHub Actions was never run online.** The workflow was parsed locally
  (`yaml.safe_load`) and reviewed against the exit-code contract, but the
  first real push is unproven.
- **ESLint was not verified on a real binary/config.** It is implemented and
  unit-tested; treat it as unsupported in this candidate.
- **gitleaks exact version cannot be read from the binary.** It prints
  "version is set by build process". Local provenance records a build from
  `github.com/zricethezav/gitleaks/v8@v8.18.4`, but no independent check
  confirmed the binary against that tag.
- **A real git process crash was not reproduced.** Failure handling is tested
  by injecting errors, not by an actually crashing git binary.
- **osv-scanner needs network access.** In the network-restricted environment
  it produced a real `ERROR`, not a pass. `--no-resolve` also skips transitive
  dependencies.
- **pytest/ruff/bandit/pip-audit in the final clean-environment self-scan were
  unavailable** (`SKIPPED`). Earlier integration runs with local `.deps` on
  `PATH` did pass, and both facts are recorded; neither is presented as the
  other.
- `npm audit` and `go vet`/`go test` were verified in earlier fixture runs,
  not in the final clean environment.

## Data and reporting

- **The two report files are not one atomic transaction.** Each file is staged
  and `os.replace`d, with rollback if the second write fails, but a crash
  between the two replacements can leave a mixed pair.
- Only root manifests are audited; monorepos need per-package scans.
- Whole-project fallback is capped at 300 source files and 2 MiB per file.
- Test execution uses a fixed allowlist; custom test scripts are `SKIPPED`.
- Static severity is a keyword heuristic ("error" → HIGH, otherwise MEDIUM),
  not a per-rule mapping.
- The built-in secret regex covers nine rule families and can miss unusual
  formats; gitleaks is recommended for broader coverage.
- Credential files are scanned for secrets but are not source code, so static
  analysis and tests ignore them.

## Baseline trust

- A baseline is project-local trusted configuration. Conflicting entries now
  fail closed and the file hash makes edits visible, but a reviewer must still
  compare that hash with an independently approved value.
- The repository's own tests and fixtures contain deliberate fake credentials.
  They are excluded from packages but will be flagged when scanning the source
  tree; OpenProof's own baseline acknowledges them precisely. Do not add a
  global ignore for a normal project.

## Packaging and release

- **Builds are not byte-reproducible:** wheel (zip) and sdist (gzip) embed
  timestamps. Archive hashes are specific to the build recorded in
  `PACKAGE-INTEGRITY.md`.
- The sdist install in this offline environment required
  `--no-build-isolation` with local setuptools/wheel; a normal online
  `pip install` from sdist was not exercised.
- PyPI name availability, trusted publishing and a real package index were
  not checked; no account or upload action was performed.
- No third-party security audit of OpenProof exists, and none is claimed.

## Product scope

- This is a 0.1 release candidate: suitable for local pre-commit checks,
  CI gates on a known toolchain and learning what actually ran. It is **not**
  suitable for compliance certification, penetration testing or as the only
  gate before production.
- No user counts, download counts, stars, community reviews, enterprise
  adoption or certifications are claimed: the project has not been published.
