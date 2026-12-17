# Security Policy

OpenProof is a **local command-line tool with no server, no account, and no
backend**. It reads a project on your machine and writes reports locally. There
is no OpenProof-hosted service, so "server-side" vulnerabilities do not apply.
For the Chinese version see [`SECURITY-zh.md`](SECURITY-zh.md).

## Supported versions

| Version | Supported |
|---|---|
| `0.1.0rc1` (current release candidate) | yes — fixes land on the default branch |
| anything older | no |

OpenProof is pre-1.0: no long-term support branches, no backports.

## Reporting a vulnerability

**Do not open a public issue for a security problem, and do not paste a real
secret into any issue.**

Use GitHub's **private vulnerability reporting** (Security tab → Report a
vulnerability). That channel is private to maintainers until an advisory is
published. If your organisation or channel cannot use it, contact the
maintainers through the repository's listed contact route instead — but keep
the report out of public issues and pull requests.

Include, as far as you can:

- affected version (`openproof --version`) and Python version;
- OS;
- a minimal reproduction: command, a small project layout, and observed
  behaviour;
- impact: what an attacker gains and the preconditions needed;
- whether the issue requires scanning an untrusted repository.

**Never include a real credential.** If your repro uses a key, rotate it first
and replace it with an obvious synthetic placeholder.

### Response time — honest expectation

This is a small volunteer project without a paid security team. **No fixed SLA
is promised.** Reports are read and triaged on a best-effort basis; a confirmed
issue is fixed on the default branch as soon as a maintainer is available. There
is no bug bounty. Please allow a reasonable window before any public write-up.

## Scope

In scope — defects in OpenProof's own code:

| Area | Example |
|---|---|
| Scan logic | a path or branch name that injects arguments or shell syntax into a subprocess |
| Redaction / privacy | a local absolute path, home directory or username that survives redaction in a **default** report |
| Secret handling | a secret value reaching a report, terminal output or error message in clear text |
| Path traversal / report writing | writing outside `--output`, following a symlink, overwriting an unrelated file, leaving a half-written pair |
| MCP protocol handling | a malformed frame that crashes the stdio server, corrupts the protocol channel, or leaks data across requests |

Out of scope:

- **A finding the analyzers missed.** OpenProof reports what local tools returned;
  it does not claim completeness. "It did not detect X" is a detection gap, not
  a vulnerability — unless a check reported `PASS` when the tool actually
  failed, which *is* in scope.
- Vulnerabilities in `gitleaks`, `ruff`, `bandit`, `pip-audit`, `osv-scanner`,
  `npm`, `go`, `pytest` or `eslint`. Report those upstream.
- The security of the code you scanned. OpenProof is not a certification.
- Missing hardening that requires an already-compromised machine (for example a
  malicious binary earlier on `PATH`).

## Security design (what the code tries to guarantee)

- **Read-only git** — only `git status`, `git diff`, `git rev-parse`; never
  `add`, `commit`, `push`, `checkout`, `stash`.
- **No shell** — every subprocess is an argv list; `shell=True` is never used.
- **Fixed allowlist** — only known tools run; discovered project scripts are not
  executed unless they are a recognised test-runner invocation.
- **Test safety filter** — `install`, `deploy`, `migrate`, `clean`, `curl`,
  shell chaining and similar are refused; npm `pre*`/`post*` hooks and an
  `.npmrc` `script-shell` override skip the test check.
- **Hard timeouts** — every subprocess has one (10 s–240 s); a timeout is
  `ERROR`, never `PASS`.
- **Path privacy by default** — reports carry placeholders instead of local
  absolute paths; `--include-path` is an explicit opt-out.
- **Secret redaction** — values are redacted at creation and again across all
  free-text fields before output.
- **Bounded report writing** — two fixed filenames, staged with `fsync` +
  `os.replace`, rolled back on partial failure, temp files always removed.
- **Clean MCP channel** — the stdio server writes only ASCII-safe JSON-RPC
  frames to stdout; diagnostics go to stderr; capability functions are called
  directly with no CLI subprocess and no upload.

Known limits are listed in the README (`Known limitations`) and in
[`docs/user-guide/en/13-privacy.md`](docs/user-guide/en/13-privacy.md). The POSIX
path-redaction gap outside common roots is the most relevant one.

## If you find a leaked secret in a report

1. Rotate the credential first — assume it is compromised.
2. Reproduce **without** `--include-path` (the default) and note which field
   still contains it.
3. Report through the private channel with the snippet, after redacting the
   value yourself. Do not post the secret publicly.

## No certification

OpenProof has **not** been audited by a third party. Nothing here is a security
certification, compliance attestation, or guarantee that scanned code is safe.
