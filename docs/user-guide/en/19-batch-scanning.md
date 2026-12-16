# 19. Batch scanning

OpenProof `batch` scans several explicit local projects in one invocation and
produces one deterministic, privacy-preserving summary. It is built for CI
matrices and local multi-repo sweeps. The single-project `scan` command is
unchanged: the batch layer only calls the same real scan engine once per
target and aggregates the results.

## When to use it

| Need | Command |
|---|---|
| One repository, one scan | `openproof scan .` (unchanged) |
| Several repositories in CI | `openproof batch --targets targets.txt --format json` |
| A compact terminal overview | `openproof batch ./a ./b ./c --workers 4` |
| A SARIF artifact per target in one document | `openproof batch --targets targets.txt --format sarif` |
| Explainability for each finding, per target | `openproof batch --targets targets.txt --format explain` |

## Inputs

```bash
# positional paths
openproof batch ./service-a ./service-b ./libs/shared

# manifest: one path per line, '#' comments, relative to the manifest directory
cat > targets.txt <<'EOF'
./service-a
./service-b
# disabled for now
# ./legacy
../libs/shared
EOF
openproof batch --targets targets.txt
```

Targets must be explicit local paths. There is no directory discovery, no
globbing, no cloning and no network access. Positionals and manifest entries
are combined and de-duplicated. Relative manifest paths resolve against the
manifest's directory, not the process CWD.

## Concurrency, isolation and determinism

- `--workers N` (default `4`, range `1..8`) uses a bounded `ThreadPoolExecutor`.
  `N > 8` is a usage error (`exit 2`), not silently clamped.
- Each target runs independently. An invalid path, permission error or a
  per-target `--timeout` (default `300s`) becomes a recorded `error` outcome
  with an `error_type`; other targets continue and are never downgraded to a
  fake PASS.
- Workers touch no shared mutable state. Sequential (`--workers 1`) and
  parallel runs produce byte-equivalent result ordering and the same summary.
- The engine's existing file lock experience is reused conceptually; no new
  global state is introduced.

## Output formats

| `--format` | stdout |
|---|---|
| `text` (default) | Compact table of real target statuses and the batch gate line. |
| `json` | `openproof.batch/1.0` document: `config`, `summary`, `targets[]`, `notes`. |
| `explain` | Same batch document; each scanned target additionally carries its `openproof.explain/1.0` view. |
| `sarif` | SARIF 2.1.0 with one run per successfully scanned target; each result and run is tagged with its `openproofTarget`; the batch summary lives in `properties.openproofBatch`. |

`--output PATH` additionally writes the rendered payload to a local text file.
The confirmation message is redacted; the absolute output path is never echoed.
Nothing is uploaded and no binary file is written.

## Privacy

Every target is represented by:

- `id` — stable index-based id;
- `label` — redacted human hint;
- `fingerprint` — one-way hash for correlation.

Every finding is tagged with that target reference. Paths and credential-shaped
text pass through OpenProof's existing redaction chain; `path_disclosure` is
`false` in both JSON and SARIF summaries. Use the same care as with a single
project: do not paste raw secrets into a target path.

## Exit codes

| Code | Batch meaning |
|---|---|
| `0` | All targets scanned clean. |
| `1` | At least one target has a blocking finding (`--fail-on`). |
| `4` | At least one target errored or was incomplete, with no blocking finding. |
| `3` | A target's scan failed at the engine level. |
| `2` | Batch usage error: invalid workers, manifest, output path or timeout. |

A blocking finding takes precedence over an incomplete target, so CI cannot
hide a real secret behind a timeout. Per-target gate codes remain in the
document for auditing.

## Reproducibility checklist

1. Pin `--workers`, `--fail-on` and baseline use (`--no-baseline` if needed).
2. Prefer a checked-in `targets.txt` over ad-hoc shell arguments.
3. Compare `summary` and target ids/fingerprints between runs; they are stable
   for the same targets and config.

See [the CLI reference](11-cli-reference.md#1111-batch-scanning-batch) for every
option and [the adoption register](../../research/OPEN-SOURCE-ADOPTION-REGISTER.md)
§17 for reuse provenance.
