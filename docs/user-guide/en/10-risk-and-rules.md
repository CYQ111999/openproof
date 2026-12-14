<!-- lang-nav -->
> **Language:** English | [简体中文](../zh/10-risk-and-rules.md)

# 10. Risk levels and rules

The rating is deterministic. There are no weights, no scores and no hidden
model. Every rule below is implemented in `openproof/risk_engine.py` and
`openproof/exit_codes.py`.

## 10.1 Check statuses

| Status | Meaning | Counts as executed | Counts as pass |
|---|---|---|---|
| `PASS` | tool ran, found nothing | yes | yes |
| `WARNING` | tool ran, low/medium issues | yes | no |
| `FAIL` | tool ran, high/critical issues | yes | no |
| `SKIPPED` | tool unavailable / not applicable | no | **no** |
| `ERROR` | tool crashed, timed out, unparseable | no | **no** |

## 10.2 Five dimensions

| Dimension | Source check | Rule |
|---|---|---|
| Security Risk | `secrets` | `SKIPPED`/`ERROR` → `UNKNOWN`; `PASS` → `LOW`; else max severity of findings |
| Code Quality | `static` | same |
| Dependency Risk | `dependencies` | same |
| Test Results | `tests` | same |
| Check Coverage | computed | ≥75% → `LOW`; ≥50% → `MEDIUM`; >0% → `HIGH`; 0% → `UNKNOWN` |

Severity → level: `CRITICAL`→`CRITICAL`, `HIGH`→`HIGH`, `MEDIUM`→`MEDIUM`,
`LOW`/`INFO`→`LOW`. A `FAIL`/`WARNING` with no findings defaults to `MEDIUM`.

## 10.3 Overall level

```text
overall = worst(dimension levels)      CRITICAL > HIGH > MEDIUM > LOW > UNKNOWN
```

Then one guard:

> If overall is `HIGH` or `MEDIUM`, **and** coverage < 50%, **and** no concrete
> findings exist, overall becomes `UNKNOWN`.

Rationale: with most checks not executed, the tool has no evidence for either a
positive or a negative claim. It must not print a reassuring `LOW`.

Consequences worth knowing:

- A `CRITICAL` finding forces at least `HIGH`; good results elsewhere never
  cancel it.
- A project scanned on a bare machine usually ends at `UNKNOWN`, not `LOW`.
- `UNKNOWN` is not a finding and not a pass. It means "not enough evidence".

## 10.4 Coverage

```text
coverage = executed gate checks / 4
gate checks = secrets, static, dependencies, tests
```

Git change analysis is **context**, not a gate, so it is not counted. A check
in `ERROR` does not count as executed — it could not answer.

## 10.5 Built-in secret rules

Used when `gitleaks` is not installed. All of them are regexes over the files in
scope.

| Rule | Severity | Confidence | What it matches |
|---|---|---|---|
| `aws_access_key` | `CRITICAL` | high | `AKIA…` / `ASIA…` + 16 chars |
| `github_token` | `CRITICAL` | high | `ghp_`, `gho_`, `ghu_`, `ghs_`, `ghr_` + 36 chars |
| `private_key_block` | `CRITICAL` | high | `-----BEGIN … PRIVATE KEY-----` |
| `db_connection_uri` | `CRITICAL` | high | `postgres://user:pass@host`, mysql, mongodb, redis, amqp |
| `slack_token` | `HIGH` | high | `xoxb-`, `xoxa-`, `xoxp-`, `xoxr-`, `xoxs-` |
| `openai_api_key` | `HIGH` | high | `sk-` + 20 chars |
| `google_api_key` | `HIGH` | high | `AIza` + 35 chars |
| `jwt_token` | `MEDIUM` | possible | three base64url segments (`eyJ…`) |
| `generic_secret_assignment` | `MEDIUM` | possible | `password = "…"`, `api_key: "…"`, etc. (quoted, ≥8 chars) |
| `dotenv_credential` | `MEDIUM` | possible | `KEY=value` in a credential file, name looks secret-ish, value ≥12 chars |

Placeholder handling: if the line contains `example`, `sample`, `placeholder`,
`your_`, `<…>`, `${`, `xxx`, `dummy` or `test_key`, a heuristic rule is either
dropped (`generic_secret_assignment`) or downgraded to `possible`
(`CRITICAL` → `HIGH`). This avoids failing on documentation examples, at the
cost of possibly downgrading a real secret that happens to sit next to the word
"example".

With `gitleaks` installed, its rule ids are mapped: known credential rules
(`aws-access-token`, `github-pat`, `private-key`, `openai-api-key`,
`anthropic-api-key`, `stripe-access-token`, `gcp-service-account`,
`database-connection-string`, `slack-webhook-url`, …) → `CRITICAL`; `jwt` →
`MEDIUM`; anything unknown → `HIGH`. gitleaks reports no severity of its own.

## 10.6 How other checks assign severity

| Source | Severity |
|---|---|
| `ruff` / `bandit` / `go vet` / `eslint` message containing "error" | `HIGH` |
| … containing "warning" | `MEDIUM` |
| … anything else | `MEDIUM` (default) |
| Test failure lines | `HIGH` |
| `pip-audit` advisory | `HIGH` (its JSON has no CVSS) |
| `npm audit` advisory | its own `critical`/`high`/`moderate`/`low` |
| `osv-scanner` advisory | its `database_specific.severity`, default `MEDIUM` |

Static analysis severity is a **keyword heuristic**, not a per-rule mapping.
A ruff style warning and a bandit security issue can both land on `MEDIUM`.
Read the findings, do not rely on the label alone.

## 10.7 Risk level vs. exit code

They are computed from different inputs on purpose:

| Exit | Input |
|---|---|
| `1` | worst **finding severity** ≥ `--fail-on` (default `CRITICAL`) |
| `4` | a gate check in `ERROR`, a `FAIL` with no finding, or (`--fail-on-incomplete`) a `SKIPPED` gate check |
| `0` | everything else |

`risk.overall` is **not** used for the gate: a `HIGH` overall caused only by low
coverage must not fail a build. Conversely, a `CRITICAL` finding always implies
at least `HIGH` overall, so the two never disagree in the dangerous direction.

## 10.8 Tuning

Use `--fail-on` (see [11-cli-reference.md](11-cli-reference.md)):

```bash
openproof scan . --fail-on high
openproof scan . --fail-on none
```

Do **not** tune by editing the rule tables unless you are changing OpenProof
itself — the report would then no longer match what the documentation says.

Next: [CLI reference](11-cli-reference.md).
