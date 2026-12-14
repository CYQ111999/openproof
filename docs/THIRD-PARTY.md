# Third-party tools

OpenProof's own package has **zero runtime dependencies** and bundles no
third-party code. The tools below are optional: OpenProof detects them on
`PATH` and invokes them as separate processes. They are **not** distributed
with OpenProof, so their licenses do not apply to OpenProof's source, and
Apache-2.0 imposes no condition on calling them.

License identifiers were read from each project's repository metadata on
2026-12-10 (GitHub API `license.spdx_id`).

| Tool | Used for | License | Bundled? |
|---|---|---|---|
| git | change detection (read-only) | GPL-2.0 | No — system tool |
| gitleaks | secret detection (preferred) | MIT | No — user installs the binary |
| osv-scanner | dependency audit fallback | Apache-2.0 | No — user installs the binary |
| ruff | Python linting | MIT | No |
| bandit | Python security linting | Apache-2.0 | No |
| pip-audit | Python dependency audit | Apache-2.0 | No |
| pytest | running the project's tests | MIT | No |
| npm / npm audit | Node dependency audit | Artistic-2.0 (GitHub metadata reports `NOASSERTION`) | No — ships with Node.js |
| node | running `npm test` | MIT | No — ships with Node.js |
| Go toolchain (`go vet`, `go test`) | Go analysis and tests | BSD-3-Clause | No — system tool |
| eslint | JS/TS linting (only if the project has a config) | MIT | No |

Notes:

- **git is GPL-2.0, and that is fine.** OpenProof runs `git` as a separate
  program over a pipe; it does not link against git or ship any git code. This
  is the same usage model as any editor or CI system that shells out to git.
- **npm's license metadata is ambiguous upstream.** npm's `LICENSE` file is the
  Artistic License 2.0, but GitHub's detector reports `NOASSERTION`. OpenProof
  only executes `npm audit` / `npm test`, so no npm code is redistributed.
- None of these tools' licenses are copied into OpenProof's wheel or sdist.
  Only OpenProof's own code and its Apache-2.0 `LICENSE` are shipped.
