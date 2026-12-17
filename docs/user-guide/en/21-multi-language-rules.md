<!-- lang-nav -->
> **Language:** English | [简体中文](../zh/21-multi-language-rules.md)

# 21. Multi-language & configuration credential rules

OpenProof's built-in detector recognises real credentials in more languages and
configuration ecosystems. This capability is **additive**: the original rules,
every output schema (`text` / `json` / `pr-comment` / `explain` / SARIF / batch /
history) and every exit code (`0`–`5`) are unchanged. New rules were written
from scratch with the Python standard library; no rule pack was copied and no
dependency was added.

## 21.1 Where it scans

Language / file kind is decided by extension or by content features, using the
existing `run_scan` path and subdirectory rebase — no second file walker.

| Ecosystem | Recognised inputs |
|---|---|
| Dotenv | `.env`, `.env.*` |
| Structured config | `.yaml`, `.yml`, `.json`, `.toml`, `.ini`, `.cfg`, `.properties`, `.tf`, `.tfvars`, `.conf` |
| CI variables | `.github/workflows/*.yml`, `.gitlab-ci.yml`, `azure-pipelines.yml`, `jenkinsfile` |
| Source code | `.py`, `.go`, `.js`, `.ts`, `.java`, `.kt`, `.rs`, `.rb`, `.php`, `.cs`, `.swift`, shell |

Credential-shaped keys are matched in snake_case, camelCase, SCREAMING_SNAKE
and kebab-case (e.g. `api_key`, `apiKey`, `API_KEY`, `api-key`, `clientSecret`,
`db_password`).

## 21.2 Added rules

**High-confidence token prefixes** (declared severity / confidence):

| ruleId | Detects | Severity |
|---|---|---|
| `stripe_live_key` | Stripe live secret key (`sk_live_…` / `rk_live_…`) | CRITICAL |
| `anthropic_api_key` | Anthropic API key (`sk-ant-…`) | CRITICAL |
| `npm_access_token` | npm access token (`npm_…`) | CRITICAL |
| `gitlab_pat` | GitLab personal access token (`glpat-…`) | CRITICAL |
| `sendgrid_api_key` | SendGrid API key (`SG.….…`) | HIGH |
| `google_oauth_token` | Google OAuth access token (`ya29.…`) | HIGH |

**Heuristic assignment rules** (always `MEDIUM / possible`):

| ruleId | Detects |
|---|---|
| `config_credential_assignment` | credential-shaped key with a high-entropy value in a config / CI / dotenv file |
| `code_hardcoded_secret` | credential-shaped key with a high-entropy string literal in source code |

Both rule families use `tool = openproof-builtin-regex`, so SARIF emits stable
rule ids such as `openproof-builtin-regex/stripe_live_key` and
`openproof-builtin-regex/config_credential_assignment`, and `--format explain`
reports the real declared severity, confidence, description and source label.

## 21.3 False-positive control (the design focus)

1. **Placeholder / example / template values are dropped** for assignment
   rules and **downgraded to `possible`** (one severity grade lower) for token
   rules. The vocabulary covers `example`, `sample`, `placeholder`,
   `your_…`, `changeme`, `replace_me`, `<…>`, `${…}`, `{{…}}`, env
   indirection (`os.getenv`, `process.env`, `System.getenv`) and `test_key`.
   The original detector's placeholder semantics are preserved and extended.
2. **Test & fixture paths** (`tests/`, `specs/`, `fixtures/`, `mocks/`,
   `examples/`, `samples/`, `testdata/`) downgrade a hit one severity grade and
   mark it `possible`. Nothing is silently dropped, so a genuine leak in a test
   file is still reported.
3. **Shannon-entropy floor** (`>= 3.0` bits/char) rejects human words and
   filler. Basis: random base64 strings average above 5 bits/char and hex
   around 3.7, while prose scores below 3 — so the floor is a real signal, not
   an invented constant.
4. **Sequence & structure checks** reject `abcdefghijklmnop`, `12345678901234`,
   repeated characters and values shorter than 12 or longer than 200 chars.
5. **URI values** (`https://…`, `postgres://user:pass@…`) are skipped here
   because the dedicated `db_connection_uri` rule already covers them.
6. **Code references are dropped**: bare lower-case identifiers
   (`get_password`) and dotted lower-case method/attribute chains
   (`result.checks.get`) are treated as code, not literals. A key named
   `secrets` is often just a local variable, so its dotted value never fires.
7. **Non-credential keys** never trigger a heuristic finding. A self-scan of
   all OpenProof source files with these rules yields zero hits.

Because all heuristic assignment findings are `MEDIUM / possible`, they never
raise the default `--fail-on critical` gate. A placeholder token downgraded to
`HIGH` is reported with `possible` confidence so reviewers can judge it, but
still does not block by default.

## 21.4 Privacy and output parity

Every value written to `evidence` passes through the existing
`redact_secret` chain: no full secret literal, no absolute path. The new
categories flow through the same redaction, SARIF, explain, baseline, PR-mode,
hook, batch and history code as every existing finding — the JSON `Finding`
shape and all schemas are unchanged.

## 21.5 Rule provenance (R4)

These rules are independently implemented with the standard library. No source
code, regex text or rule pack was copied from `detect-secrets`, `gitleaks` or
any other repository, so no third-party licence obligation arises. See the
adoption register §19 for the per-case R4 entry. OpenProof remains Apache-2.0.
