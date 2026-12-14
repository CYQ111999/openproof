<!-- lang-nav -->
> **Language:** English | [简体中文](../zh/07-go-projects.md)

# 7. Go projects

Go coverage in `0.1.0rc1`: `go vet` for static analysis, `go test ./...` for
tests, and `osv-scanner` for dependency advisories.

## 7.1 What runs

| Check | Tool | Condition |
|---|---|---|
| Static analysis | `go vet` | `go.mod` at the project root, `go` on `PATH`, changed `.go` files |
| Tests | `go test ./...` | `go.mod` at the project root, `go` on `PATH` |
| Dependencies | `osv-scanner` | `go.mod` present and `osv-scanner` installed |

`go vet` is run per directory that contains changed files, not on the whole
module:

```text
go vet ./internal/api ./cmd/server
```

Without `go.mod`, `go vet` is `SKIPPED` with `no go.mod (module mode required)`
— running it outside a module produces a "cannot find main module" error that
is not a code finding, so OpenProof refuses to guess.

## 7.2 Install

```bash
go version          # must be on PATH
osv-scanner --version
```

`osv-scanner` is a standalone binary from its official releases; put it on
`PATH`. It is the only dependency auditor for Go in this version.

## 7.3 Example

```bash
mkdir demo && cd demo
go mod init example.com/demo
cat > main.go <<'EOF'
package main

import "fmt"

func main() {
	fmt.Printf("%d\n", "hello")   // vet: wrong type for %d
}
EOF
```

```bash
openproof scan . --output reports
```

Real output on a machine with `go` but no `osv-scanner`:

```text
[3/5] Static Analysis          WARNING  — go reported 1 issue(s)
[4/5] Dependency Audit         SKIPPED  — 1 manifest(s) not audited: go.mod
[5/5] Automated Tests          FAIL  — go test ./... failed (exit 1), 2 failure(s)

Final Risk Level: HIGH
Check Coverage:   3/4 (75.0%)
Not executed:     dependencies
```

The static finding is `MEDIUM`:

```text
| MEDIUM | high | `.\main.go` | 6 | fmt.Printf format %d has arg "hello" of wrong type string |
```

The test check also fails, and that is not a second bug: `go test` runs a subset
of `go vet` automatically, so a vet-detectable mistake fails the test build
before any test runs. Fix the format string and both checks pass.

Note that file paths in findings are shown **as the tool printed them**
(`.\main.go` on Windows). Git paths and report paths use forward slashes; tool
output is not rewritten.

## 7.4 Test failures

`go test` exits non-zero on a failing test, a compile error, or a vet failure
during the test build. OpenProof marks the check `FAIL` and turns lines
containing `FAIL`, `panic:` or `Error:` into findings (at most 20), each
`HIGH`. The full output is in the report's detail field (truncated to the last
2500 characters).

A compile error is therefore reported as a test failure — which is accurate:
the suite could not run. The detail tells you which.

## 7.5 Dependency audit limits

`osv-scanner` runs with `--no-resolve`:

```text
osv-scanner scan source --format json --no-resolve --lockfile go.mod
```

`--no-resolve` avoids registry lookups for transitive dependencies (they fail
behind restricted proxies and would turn the whole check into `ERROR`). The
consequence is real and stated in every report: **only packages listed in
`go.mod` are checked**, not the full transitive graph.

If `osv-scanner` is not installed, the check is `SKIPPED` with
`N manifest(s) not audited: go.mod` — the dependencies are explicitly *not*
verified, rather than implicitly "clean".

## 7.6 CI settings

```bash
openproof scan . --fail-on high --output reports
```

For a Go service, `go vet` findings are usually `MEDIUM`, so the default
(`--fail-on critical`) will not block on them. Use `--fail-on medium` if you
want vet findings to fail the build.

Next: [external tools](08-external-tools.md).
