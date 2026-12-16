<!-- lang-nav -->
> **Language:** English | [简体中文](../zh/15-baseline.md)

# 15. Project-local baseline (known test secrets)

## The problem

A repository with its own test suite often contains fake credentials. Scanning
that repository reports them. Three "fixes" are unsafe:

- ignoring `tests/` or `fixtures/` globally — a real key committed there would
  also disappear;
- hard-coding the fake values in OpenProof — every user would inherit the
  exception;
- deleting the findings — the report could no longer account for them.

## What OpenProof does instead

A project may opt in to a baseline file **at its own root**:
`.openproof-baseline.json`. OpenProof ships no baseline; an installed wheel
contains none. Your project must create it explicitly.

```json
{
  "version": 1,
  "entries": [
    {
      "path": "tests/test_secrets_scanner.py",
      "line_sha256": "sha256:<64 lowercase hex chars>",
      "reason": "AWS documentation example key used as a deliberate scanner test input",
      "rule": "aws_access_key"
    }
  ]
}
```

Fields:

| Field | Required | Meaning |
|---|---|---|
| `version` | yes | must be `1` |
| `entries[].path` | yes | exact repo-relative file path; on Windows `\` and `/` are folded, on POSIX `\` is a literal filename character (never a separator) |
| `entries[].line_sha256` | yes | `sha256:` + the 64-hex SHA-256 of the **entire source line**, UTF-8 |
| `entries[].reason` | yes | why this is not a real secret; recorded in the report |
| `entries[].rule` | no | canonical rule family; when set, the finding's rule must match |

Canonical rule families include `aws_access_key`, `github_token`,
`private_key_block`, `openai_api_key`, `generic_secret_assignment`,
`dotenv_credential`, `db_connection_uri`. gitleaks rule IDs are mapped to the
same families, so one entry works with either detector.

## Duplicate entries: warn vs reject

The match condition of an entry is `(path, line_sha256, canonical rule)`.

- **Byte-identical duplicate** (same match condition *and* the same `reason`):
  ignored with an explicit warning. It cannot change the outcome, so nothing
  is ambiguous. The warning reports how many identical duplicates were
  ignored.
- **Conflicting duplicate** — either the same match condition with a **different
  `reason`**, or the same file+line under **different `rule` values** (including
  a wildcard entry mixed with a rule-specific one): the **whole baseline is
  rejected**. `baseline_status` becomes `conflict`, `baseline_conflict` and
  `baseline_warning` name the two entries, `baseline_entries_loaded` is `0`,
  and **no finding is acknowledged**. Rule aliases are canonicalized first, so
  `aws-secret-access-key` and `aws_secret_access_key` count as the same rule.

There is deliberately no "first entry wins" tie-break for conflicts: a
contradictory configuration must fail closed rather than silently pick one
reason. Acknowledgement statistics count **findings**, not entries: three
identical duplicate entries still produce exactly one acknowledged record.

## How to create an entry

Find the exact line in the report (`file` and `line`), then hash that line:

```bash
python -c "import hashlib,pathlib,sys; p=pathlib.Path(sys.argv[1]); print('sha256:'+hashlib.sha256(p.read_text(encoding='utf-8').splitlines()[int(sys.argv[2])-1].encode()).hexdigest())" tests/test_secrets_scanner.py 12
```

Paste the result into `line_sha256` and write a specific `reason`.

## What it guarantees — and what it does not

**Guarantees:**

- Only the exact path + exact line content (and optional rule) is acknowledged.
  Change the line by even one character and the exception stops applying.
- The same value in a different file or on a different line is still a finding.
- A malformed file, wrong version, absolute path, `..` segment (including
  mixed-separator forms such as `..\\..\\x`), bad digest or missing reason
  suppresses **nothing** and records a warning. Unreadable files also fail
  closed. Conflicting duplicate entries reject the whole file with
  `baseline_status: conflict`; identical duplicates only warn.
- Only the `secrets` check is affected. Static analysis, dependency and test
  findings cannot be baselined away.
- Acknowledged findings keep their original severity and are written to
  `checks.secrets.metrics.acknowledged_findings` and to the Markdown report.
  They are excluded from the blocking gate, but not from the evidence.
- The report records `baseline_file_sha256`, the SHA-256 **content fingerprint**
  of the exact baseline file bytes that were read. Compare it with a value you
  reviewed independently to spot drift. It is **not a digital signature** and
  does **not**, by itself, prove who authored the file or that its entries are
  correct. `baseline_status` is one of `not-present`, `active`, `invalid`,
  `conflict`, `disabled`.
- Under Git Diff scanning, only findings in the changed-file scope can be
  acknowledged. Renaming a file or changing its line invalidates the entry;
  a newly introduced secret elsewhere is never covered by an old entry.

**Does not guarantee:**

- It does not make a real secret safe. If someone replaces a fake value with a
  real one on an acknowledged line, the line hash changes and the finding
  returns.
- It does not protect against a malicious project that writes its own baseline.
  A baseline is trusted project configuration; review baseline files in pull
  requests like any other source file. The recorded digest makes drift
  visible, but the tool cannot know your "approved" digest unless you compare
  it. For a scan that trusts no local configuration, use
  `openproof scan . --no-baseline`. It loads **no** baseline at all (even if the
  file exists or is conflicting), sets `baseline_status: disabled` and
  `baseline_disabled: true`, prints `Baseline: disabled (raw N, acknowledged 0,
  effective N)` in the terminal and the same `raw / acknowledged / effective`
  counts in JSON/Markdown. All findings stay effective, so risk rating and
  exit codes are exactly those of an unbaselined scan.
- It does not help other projects. Nothing in the installed package suppresses
  a finding in a directory that has no baseline file.

## Verify it is working

The JSON report shows the accounting:

```bash
jq '.checks.secrets.metrics | {status: .baseline_status,
      entries: .baseline_entries_loaded,
      digest: .baseline_file_sha256,
      raw: .baseline_raw_findings,
      after: .findings_after_baseline,
      acknowledged: (.acknowledged_findings|length)}' reports/openproof-report.json
```

Here `raw` is the detector's count before any suppression, `acknowledged` is
the number moved into the evidence list, and `after` (which equals the length
of `checks.secrets.findings`) is the only count that can block the gate. The
terminal summary prints the same three numbers.

A baseline that suppresses everything with no `reason`, or that silently drops
findings without an `acknowledged_findings` record, is not how this feature
works. If you see findings vanish without such a record, treat it as a bug.

## New-findings-only mode (separate from the allowlist)

The project-local allowlist above acknowledges chosen findings in one project.
For a portable "what did the AI add this time?" gate, use the signed snapshot
instead:

```bash
openproof scan . --baseline openproof-baseline.json
openproof scan . --since-baseline openproof-baseline.json --output reports
```

The snapshot stores a stable SHA-256 `id` per real finding (canonical rule,
safe relative path, line, severity and a digest of the exact source line), its
rule/severity/location and a canonical checksum. By default it contains no
absolute local path and no secret literal; `--include-path` adds the absolute
file path but IDs stay relative. A second scan removes known IDs from the
blocking findings, records them under
`checks.<name>.metrics.since_baseline_known_findings` with `status: known`, and
recomputes risk from what remains. A mismatch, malformed JSON or unsupported
schema exits `5` before scanning and writes no reports. This checksum is an
integrity check, not an authentication signature: protect the baseline file
like any other trusted project configuration. The two flags are mutually
exclusive. See [CLI reference](11-cli-reference.md) §11.4 for exit codes.

Next: [troubleshooting](14-troubleshooting.md).
