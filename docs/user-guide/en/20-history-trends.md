# 20. Local history and trends

OpenProof can keep a local history of **real** scan results and render trends in
the bundled web workbench. The feature is additive and opt-in: `scan` and
`batch` never write history unless you explicitly run `history record`.

## 1. Record

```bash
# single-project report -> one record
openproof scan . --format json --no-report > openproof-report.json
openproof history record --from openproof-report.json --dir .workbench/history

# batch document -> one record per target (including failures)
openproof batch ./a ./b --format json --fail-on none > batch.json
openproof history record --from batch.json --dir .workbench/history

# explain document -> one record using its real gate
openproof scan . --format explain --no-report > explain.json
openproof history record --from explain.json --dir .workbench/history
```

`--from` is repeatable. The input must be an OpenProof document; unknown JSON
is rejected with exit `2`. A single-project report has no stored exit code, so
`--fail-on` (default `critical`) and the report's real check statuses are used
to derive the gate via the same `evaluate()` policy as `scan`. The report file
is never modified.

## 2. What is stored

One JSONL line per target, schema `openproof.history/1.0`:

- `recorded_at`, `scan_time`
- `source` (kind, file basename, source schema)
- `target` (`id`, redacted `label`, one-way `fingerprint`)
- `status`, `error_type`
- `gate` (code, label, threshold, reason, blocking count, worst severity)
- `summary` (`finding_count`, fixed-severity counts, per-rule counts)

No raw finding message, evidence, absolute path or secret literal is stored.
Text passes through `redact_result_secrets`, `redact_result` and `sanitize_text`
again before being written. A hash is one-way; it is not a path disclosure.
Writes are staged and atomically replaced. A failed write leaves the previous
file intact. Corrupt lines are skipped during reads and counted in the
aggregate; they never become fake records.

## 3. Aggregate

```bash
openproof history aggregate --dir .workbench/history \
  --top 10 --output openproof/webui/static/trends.json
```

The document `openproof.trends/1.0` contains only these fields:

| Field | Meaning |
|---|---|
| `schema` | `openproof.trends/1.0`. |
| `source_count`, `skipped_records` | Valid record count and skipped corrupt/foreign lines. |
| `severity_distribution` | Counts for `INFO`, `LOW`, `MEDIUM`, `HIGH`, `CRITICAL` (zeros included). |
| `rules_top` | Top N rules by real hit count: `rule_id`, `tool`, `category`, `count`. |
| `targets` | Per target: scans, total findings, first/last counts, `delta`, last gate. |
| `timeline` | One row per record, sorted by `recorded_at` then `record_id`. |
| `notes` | Local-only provenance and degradation notes. |

There is deliberately no `generated_at`: the same history and `--top` always
produce byte-identical JSON. An empty or missing history yields zero counts and
empty arrays — never sample data.

## 4. Local page

```bash
cd web && npm run build          # existing React/Vite stack, no new packages
cd .. && openproof serve
# open http://127.0.0.1:8765/trends
# or /trends?data=/trends.json to auto-load the exported document
```

The Trends page is in the shared `nav.ts` table, so sidebar, breadcrumbs,
command palette and 404 links stay in sync. It shows:

- time series of finding counts with gate-coloured points;
- severity distribution via existing Spectrum/Legend primitives;
- rule frequency via the existing Meter component;
- target comparison with first/last counts, delta and last gate.

The page uses only fields present in `openproof.trends/1.0`; no UI-only metric
is invented. Data is loaded either from an explicit local file picker or from
a same-origin relative `?data=` path. Scheme URLs, protocol-relative URLs and
parent traversal are rejected. No external request is made and no data is
uploaded.

## 5. Clear and safety

```bash
openproof history clear --dir .workbench/history --yes
```

`--yes` is mandatory. Only the local records file is removed; reports, SARIF,
baselines, git hooks and task data are untouched. History never calls the
GitHub API, never clones, never writes binaries and never changes `scan` or
`batch` behaviour.
