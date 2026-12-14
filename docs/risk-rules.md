# Risk Rules

All rules are deterministic. There are no arbitrary point scores.

## Statuses

| Status | Meaning | Counts as executed? | Counts as pass? |
|---|---|---|---|
| PASS | Tool ran, no issue | yes | yes |
| WARNING | Tool ran, low/medium concern | yes | no |
| FAIL | Tool ran, concrete problem | yes | no |
| SKIPPED | Tool unavailable / not applicable | no | no |
| ERROR | Tool crashed / timed out / unparseable | no | no |

## Per-dimension rating

| Dimension | Sources | Rule |
|---|---|---|
| Security Risk | secrets | `SKIPPED`/`ERROR` → UNKNOWN; PASS → LOW; FAIL/WARNING → max severity of findings |
| Code Quality | static | same mapping |
| Dependency Risk | dependencies | same mapping |
| Test Results | tests | same mapping |
| Check Coverage | computed | ≥75% → LOW; ≥50% → MEDIUM; >0% → HIGH; 0% → UNKNOWN |

Severity → level: `CRITICAL → CRITICAL`, `HIGH → HIGH`,
`MEDIUM → MEDIUM`, `LOW/INFO → LOW`. If a check has no findings but is
`FAIL`/`WARNING`, level defaults to `MEDIUM`.

## Overall

`overall = worst(dimension levels)` using the order
`CRITICAL > HIGH > MEDIUM > LOW > UNKNOWN`.

Then one guard applies:

> If overall is HIGH or MEDIUM, coverage < 50%, **and** there are no concrete
> findings from executed checks, overall becomes `UNKNOWN`.

Rationale: with most checks not executed, the tool lacks evidence to make a
positive or negative claim; it must not silently produce a reassuring `LOW`.

## Invariants (tested)

- A `CRITICAL` finding cannot be cancelled by three PASS checks.
- `SKIPPED`/`ERROR` reduce coverage and yield `UNKNOWN` for that dimension.
- All four gates PASS with full coverage → `LOW`.
- A HIGH-severity test failure → at least `HIGH`.
- Low coverage + no concrete findings → `UNKNOWN`, never `LOW`.

See `tests/test_risk_engine.py`.

## Risk level vs. exit code

The risk level is what the *report* says; the exit code is what the *process*
says. They are deliberately computed from different inputs, because CI needs a
number it can branch on and a reader needs a judgement:

| Exit code | Input | Notes |
|---|---|---|
| `1` | worst **finding severity** ≥ `--fail-on` (default `CRITICAL`) | `risk.overall` is not used: a `CRITICAL` level always implies a `CRITICAL` finding, and a `HIGH` overall caused only by low coverage must not fail a build |
| `4` | a gate check in `ERROR`, a `FAIL` with no finding, or (with `--fail-on-incomplete`) a gate check `SKIPPED` | a crashed scanner is not "no risk" |
| `5` | the reports could not be written | set by the CLI, not by this table: a verdict with no evidence on disk is not a usable verdict |
| `0` | everything else | skipped checks are reported, not hidden |

`--fail-on` never changes the report: findings, severities and `risk.overall`
stay identical, only the process status changes. See
`docs/FINAL-EXIT-CODE-REVIEW.md` (source repository) and
`tests/test_exit_codes.py`.
