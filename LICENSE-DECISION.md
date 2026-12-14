# License decision — DECIDED: Apache License 2.0

**Status:** decided and applied on 2026-12-10 (release candidate `0.1.0-rc1`).

- `LICENSE` contains the complete, unmodified Apache License 2.0 text
  (11,358 bytes, SHA-256
  `cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30`, identical
  to <https://www.apache.org/licenses/LICENSE-2.0.txt>).
- `pyproject.toml` declares `license = "Apache-2.0"` and ships `LICENSE` in the
  wheel (`License-Expression: Apache-2.0`, `License-File: LICENSE`).
- `README.md` states the license and links to `LICENSE`.

## Why Apache-2.0

- **Express patent grant (§3).** A security tool may end up in CI pipelines at
  companies; an explicit patent license removes a common legal objection.
- **Enterprise-friendly.** Permits internal and commercial use without copyleft
  obligations, while still requiring attribution and preservation of notices.
- **Recognized by tooling.** GitHub, PyPI and SPDX all detect it; contributors
  and adopters do not need to read a custom license.
- **Trademark and warranty posture.** §6 keeps the project name out of
  derivative branding; §7–8 disclaim warranty and limit liability, which matters
  for a tool that reports security findings.

Alternatives considered:

| License | Why not chosen |
|---|---|
| MIT | Simplest, but no express patent grant. |
| GPL-3.0 | Strong copyleft would deter corporate/CI adoption. |
| MPL-2.0 | File-level copyleft; more complex for contributors, no clear benefit here. |

## Conflict check performed

| Check | Result |
|---|---|
| Third-party source vendored into `openproof/` | **None.** The package imports only the Python standard library and its own modules. |
| Foreign copyright headers in source | **None found** (`grep` for `Copyright`, `SPDX`, `Licensed under`). |
| Bundled third-party binaries or data files | **None.** `gitleaks`, `osv-scanner`, `ruff`, `bandit`, `pip-audit`, `npm`, `go` are invoked as separate executables and are never copied into the package or the distribution. |
| Runtime dependencies that could impose a license | **None** (`dependencies = []`). |
| Compatibility of optional tools with Apache-2.0 | Compatible: MIT, Apache-2.0, BSD-3-Clause and Artistic-2.0 are all permissive and impose no condition on a program that merely calls them. See `docs/THIRD-PARTY.md`. |
| Existing license files or dual-license claims | **None** before this change. |

## NOTICE file

**Not required, and deliberately not added.**

Apache-2.0 §4(d) only requires propagating a `NOTICE` file that the work already
contains. OpenProof bundles no third-party code, so there is nothing to
attribute in a NOTICE. Creating one would add obligations for downstream
redistributors without adding information. Third-party attribution for the
*optional, non-bundled* tools lives in `docs/THIRD-PARTY.md` instead.

## Copyright holder

The `LICENSE` file is the unmodified Apache text and contains no copyright
line; the appendix keeps the `[yyyy] [name of copyright owner]` placeholder on
purpose. No individual's name was invented for this release. Before a public
announcement, the owner may add a `Copyright 2026 <name>` line to `README.md`
or a `NOTICE` file if they want an explicit attribution — that is a decision for
the project owner, not something this audit can supply.
