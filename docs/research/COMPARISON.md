# Honest comparison with other secret scanners

This page compares OpenProof with three well-known, publicly documented secret
scanners. It is written for people deciding whether to adopt or contribute to
OpenProof, not to claim superiority.

**Ground rules.** Every statement about another project is taken from that
project's public README or LICENSE as of **December 2026**; the official
documentation of each project is authoritative. Capabilities that could not be
verified from those sources are marked **Not verified**. No performance or
detection-rate benchmark numbers are given — none were measured here, and
inventing them would be dishonest. No claim is made that a competitor is slow,
insecure or defective where that was not verified. Chinese version:
[`COMPARISON-zh.md`](COMPARISON-zh.md).

> As of 2026-12; defer to each project's official documentation.

## Projects compared

| Project | License (verified from LICENSE) | Distribution |
|---|---|---|
| OpenProof | Apache-2.0 | Python package, `pip install`, pure stdlib core |
| gitleaks | MIT | Go binary (also Homebrew / Docker / pre-commit / GitHub Action) |
| detect-secrets | Apache-2.0 | Python package, `pip install detect-secrets` |
| TruffleHog | AGPL-3.0 (v3+; older history GPL-2.0) | Go binary / GitHub Action; source subcommands per provider |

## Dimension-by-dimension

### Zero runtime dependencies

| Project | Status |
|---|---|
| OpenProof | **Yes.** Core has `dependencies = []`; analyzers are optional and detected at runtime. |
| gitleaks | Self-contained Go binary; no runtime interpreter dependency to install. |
| detect-secrets | Installed as a Python package; dependency set **Not verified** from the README. |
| TruffleHog | Self-contained Go binary; no runtime interpreter dependency to install. |

### Local-only, no upload

| Project | Status |
|---|---|
| OpenProof | **Yes by design.** Reads local projects, writes reports locally; no telemetry, no account, no backend. |
| gitleaks | Local `git`/`dir`/`stdin` scanning is documented; it does not require an account. Network behaviour beyond that is **Not verified** here. |
| detect-secrets | Local `scan` / `audit` workflow is documented (baseline file). Default network behaviour: its README documents a `--no-verify` flag that "disables additional verification of secrets via network call", implying verification is on by default — see the next dimension. |
| TruffleHog | **No, not by default.** Active verification calls the provider API (e.g. AWS `GetCallerIdentity`); `--no-verification` turns this off. It also has source subcommands for GitHub, S3, GCS, Docker, etc., which involve network access. |

### False-positive control

| Project | Documented mechanism |
|---|---|
| OpenProof | Placeholder/example downgrade, test-fixture downgrade, Shannon-entropy floor and sequence checks for heuristic rules; severity + confidence reported; `SKIPPED`/`ERROR` never `PASS`. |
| gitleaks | `gitleaks:allow` inline comments, `.gitleaksignore` fingerprints, `--baseline-path`, configurable rules, `--max-decode-depth` / `--max-archive-depth`. |
| detect-secrets | Baseline workflow (`audit` to label findings), entropy thresholds (`--base64-limit`, `--hex-limit`), per-plugin filters, `--exclude-lines`/`--exclude-files`/`--exclude-secrets`. |
| TruffleHog | Active verification with `verified` / `unverified` / `unknown` states, `--filter-entropy` (start at 3.0), `trufflehog:ignore`, `--results` selection. |

### Explainability

| Project | Status |
|---|---|
| OpenProof | `--format explain` produces per-finding rule source, severity basis, redacted evidence and suppression path, built from the current scan only. |
| gitleaks | Report includes rule id, entropy, fingerprint, file/line, author; per-rule provenance beyond that **Not verified**. |
| detect-secrets | Baseline records plugin name and hashed secret; `audit` labels findings; deeper per-finding rationale **Not verified**. |
| TruffleHog | Result includes detector name, decoder, verified state and redacted value; rationale beyond that **Not verified**. |

### SARIF 2.1.0 output

| Project | Status |
|---|---|
| OpenProof | **Yes.** `--sarif PATH` writes SARIF 2.1.0 locally from the same real findings. |
| gitleaks | **Yes.** `--report-format sarif` is documented. |
| detect-secrets | **Not verified** from the README. |
| TruffleHog | **Yes.** `--sarif` is documented for GitHub code-scanning upload. |

### Batch / multi-project

| Project | Status |
|---|---|
| OpenProof | **Yes.** `openproof batch` scans multiple explicit local paths with bounded concurrency (`--workers` 1–8) and a deterministic, deduplicated summary. |
| gitleaks | A single invocation targets one repo/dir/stdin; batching is via external orchestration (e.g. Action matrix) — no first-class multi-target CLI flag verified. |
| detect-secrets | Scans given paths; multi-project orchestration **Not verified** as a distinct feature. |
| TruffleHog | Multiple source subcommands and `multi-scan` exist; designed for scanning many sources, but this is not the same as OpenProof's bounded local multi-project summary. |

### History and trends

| Project | Status |
|---|---|
| OpenProof | **Yes.** Local `history record` / `history aggregate` with a `openproof.trends/1.0` document and a Trends dashboard; timestamped local JSONL only, no upload. |
| gitleaks | Baseline comparison reports only new findings; time-series trend dashboard **Not verified**. |
| detect-secrets | Baseline tracks known findings over time; chronological trend visualisation **Not verified**. |
| TruffleHog | No time-series dashboard **verified** from the README. |

### MCP / AI tooling layer

| Project | Status |
|---|---|
| OpenProof | **Yes.** Independent stdlib MCP server (`python -m openproof.mcp_server`) over newline-delimited JSON-RPC 2.0, six capability tools, stdout carries only protocol frames. |
| gitleaks | No MCP server **verified** from the README. |
| detect-secrets | No MCP server **verified** from the README. |
| TruffleHog | No MCP server **verified** from the README. |

### License

| Project | License | Note |
|---|---|---|
| OpenProof | Apache-2.0 | Permissive, patent grant; contributions under same license. |
| gitleaks | MIT | Permissive; attribution notice required. |
| detect-secrets | Apache-2.0 | Permissive, patent grant. |
| TruffleHog | AGPL-3.0 (v3+) | Strong copyleft; network-use clause. Older v2 history GPL-2.0. A completed CLA is required for contributions. Teams must evaluate AGPL obligations before redistribution or network-facing use. |

## Where OpenProof is genuinely different

- **Zero dependencies + local privacy together.** The core installs on a bare
  Python interpreter, scans locally, and redacts paths/secrets by default — with
  no account, telemetry, or backend. This combination is the product thesis,
  not a claim that no other tool has any one of these properties.
- **An AI/MCP tool layer.** The six stdlib MCP tools let an AI client call the
  same redacted capabilities the CLI uses, without a subprocess or SDK.
- **Honest status semantics.** `SKIPPED`/`ERROR` are never presented as `PASS`;
  `--format explain` states why each finding was reported; unverified items are
  labelled, not guessed.

## Where OpenProof lags

- **Rule coverage.** gitleaks, detect-secrets and TruffleHog ship far more
  detectors (TruffleHog's README states 700+ credential detectors with active
  verification). OpenProof's built-in built rules plus optional analyzers cover
  fewer patterns; expansion is ongoing.
- **No active verification.** OpenProof deliberately does not call provider APIs
  to confirm a secret is live. That keeps scans local and offline, but means it
  cannot distinguish an active key from a dead one the way TruffleHog can.
- **Maturity and ecosystem.** These projects have longer histories, larger
  contributor bases, and integrations (pre-commit, GitHub Actions, CI systems)
  that OpenProof has not matched.
- **No third-party audit.** OpenProof is pre-1.0 and has not been independently
  audited.
