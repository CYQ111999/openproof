"""Command-line interface.

Uses argparse (stdlib) so OpenProof runs with ZERO required dependencies.
If ``rich`` is installed, terminal output is slightly prettier, but correctness
never depends on it.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import List

from . import __version__
from .exit_codes import (
    DEFAULT_FAIL_ON, FAIL_ON_LEVELS, INCOMPLETE, REPORT_FAILED, SCAN_FAILED, USAGE,
    evaluate,
)
from .explain import build_explain_document, render_explain_json
from .models import CheckStatus
from .privacy import redact_result
from .scanner import run_scan
from .pr_mode import (
    PRUsageError, apply_since_scope, changed_files_since, render_pr_comment,
    scope_prefix,
)
from .report_generator import redact_result_secrets, write_reports, write_sarif
from .report_io import write_text_files
from .signed_baseline import (
    SignedBaselineError, apply_since_baseline, build_baseline, load_baseline,
    write_baseline,
)


STATUS_LABEL = {
    CheckStatus.PASS: "PASS",
    CheckStatus.WARNING: "WARNING",
    CheckStatus.FAIL: "FAIL",
    CheckStatus.SKIPPED: "SKIPPED",
    CheckStatus.ERROR: "ERROR",
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="openproof",
        description="OpenProof - local-first verification for AI-generated code.",
    )
    parser.add_argument("--version", action="version", version=f"openproof {__version__}")
    sub = parser.add_subparsers(dest="command", metavar="COMMAND")

    scan = sub.add_parser("scan", help="Scan the current (or given) project")
    scan.add_argument("path", nargs="?", default=".", help="Project path (default: current dir)")
    history_group = scan.add_mutually_exclusive_group()
    history_group.add_argument("--base", default=None,
                               help="Base branch/committish to diff against (e.g. main)")
    history_group.add_argument("--since", metavar="SHA", default=None,
                               help="PR mode: only findings in files changed by "
                                    "`git diff --name-only SHA` reach the gate")
    history_group.add_argument("--baseline", metavar="PATH", default=None,
                               help="Write a checksum-sealed JSON baseline of "
                                    "this scan's real findings (local only)")
    history_group.add_argument("--since-baseline", metavar="PATH", default=None,
                               help="Only report findings not present in this "
                                    "baseline; known findings stay in report "
                                    "metrics and do not block the gate")
    scan.add_argument("--format", choices=["text", "json", "pr-comment", "explain"], default="text",
                      help="Terminal output format (reports are always written "
                           "unless --no-report is given; 'explain' emits a stable "
                           "JSON document describing why each finding fired)")
    scan.add_argument("--output", default=".", help="Directory for reports (default: current dir)")
    scan.add_argument("--no-report", action="store_true",
                      help="Do not write report files")
    scan.add_argument("--sarif", metavar="PATH", default=None,
                      help="Also write findings as a SARIF 2.1.0 JSON file at PATH "
                           "(local file only; written even with --no-report, "
                           "nothing is uploaded)")
    scan.add_argument("--comment-output", metavar="PATH", default=None,
                      help="With --format pr-comment, write the Markdown comment "
                           "to PATH instead of stdout (no GitHub API call)")
    scan.add_argument("--fail-on", choices=list(FAIL_ON_LEVELS), default=DEFAULT_FAIL_ON,
                      help="Exit 1 when a finding at or above this severity exists "
                           "(default: critical). 'none' disables the findings gate.")
    scan.add_argument("--fail-on-incomplete", action="store_true",
                      help="Also exit 4 when gate checks were skipped, i.e. the audit "
                           "cannot confirm safety (default: off)")
    scan.add_argument("--no-baseline", action="store_true",
                      help="Ignore any project-local .openproof-baseline.json; no "
                           "finding may be acknowledged (high-assurance scans)")
    path_group = scan.add_mutually_exclusive_group()
    path_group.add_argument("--include-path", action="store_true",
                            help="Include absolute local paths in reports "
                                 "(default: paths are redacted)")
    path_group.add_argument("--no-path", action="store_true",
                            help="Deprecated, now the default. Path redaction is "
                                 "always on unless --include-path is given.")

    # Explicit, reversible pre-commit hook. Nothing writes to .git during a
    # scan; the user must run install-hook themselves. The hook entry reuses
    # `scan --since HEAD` rather than any second path/changed-file logic.
    install_hook = sub.add_parser(
        "install-hook", help="Install or remove the managed pre-commit hook")
    install_hook.add_argument("--repo", default=".",
                              help="Repository to install into (default: current dir)")
    install_hook.add_argument("--uninstall", action="store_true",
                              help="Remove the managed pre-commit hook (reversible)")
    install_hook.add_argument("--fail-on", choices=list(FAIL_ON_LEVELS),
                              default=DEFAULT_FAIL_ON,
                              help="Finding threshold the installed hook enforces "
                                   f"(default: {DEFAULT_FAIL_ON})")

    hook = sub.add_parser(
        "hook", help="Git-called entry: scan files changed since HEAD")
    hook.add_argument("--repo", default=".",
                      help="Repository path hook runs in (default: current dir)")
    hook.add_argument("--fail-on", choices=list(FAIL_ON_LEVELS),
                      default=DEFAULT_FAIL_ON,
                      help="Finding threshold that blocks the commit "
                           f"(default: {DEFAULT_FAIL_ON})")

    # Additive multi-project entry. The single-project `scan` path above is
    # untouched: batch calls run_scan() in a worker and serializes its own
    # versioned summary. Nothing here changes existing formats or exit codes.
    from .batch import DEFAULT_TIMEOUT_S, DEFAULT_WORKERS
    batch = sub.add_parser(
        "batch", help="Scan multiple explicit local projects and summarize")
    batch.add_argument("paths", nargs="*", metavar="PATH",
                       help="Explicit project paths (repeatable)")
    batch.add_argument("--targets", metavar="FILE", default=None,
                       help="UTF-8 manifest: one path per line, '#' comments; "
                            "relative entries resolve against the manifest dir")
    batch.add_argument("--workers", type=int, default=DEFAULT_WORKERS,
                       help=f"Parallel targets, 1..8 (default: {DEFAULT_WORKERS})")
    batch.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT_S,
                       help=f"Per-target wait budget in seconds "
                            f"(default: {DEFAULT_TIMEOUT_S:g})")
    batch.add_argument("--format",
                       choices=["text", "json", "explain", "sarif"],
                       default="text",
                       help="Summary output on stdout (default: text)")
    batch.add_argument("--output", metavar="PATH", default=None,
                       help="Also write the rendered summary to this local "
                            "file (never uploads; no binary output)")
    batch.add_argument("--fail-on", choices=list(FAIL_ON_LEVELS),
                       default=DEFAULT_FAIL_ON,
                       help="Finding threshold that blocks a target "
                            f"(default: {DEFAULT_FAIL_ON})")
    batch.add_argument("--fail-on-incomplete", action="store_true",
                       help="Treat a target's skipped gate checks as incomplete")
    batch.add_argument("--no-baseline", action="store_true",
                       help="Ignore project-local baselines in every target")

    # Explicit local history. scan/batch never call this implicitly, so their
    # files, schemas and exit codes stay exactly as they were.
    history = sub.add_parser(
        "history", help="Record and aggregate local scan history (explicit only)")
    history_sub = history.add_subparsers(dest="history_cmd", metavar="ACTION")
    history_record = history_sub.add_parser(
        "record", help="Append redacted summaries from real scan/batch/explain JSON")
    history_record.add_argument("--from", dest="inputs", action="append",
                                required=True, metavar="FILE",
                                help="Existing OpenProof JSON document (repeatable)")
    history_record.add_argument("--dir", dest="history_dir", default=None,
                                help="Local history directory "
                                     "(default: .workbench/history)")
    history_record.add_argument("--fail-on", choices=list(FAIL_ON_LEVELS),
                                default=DEFAULT_FAIL_ON,
                                help="Threshold used to derive a gate from a single "
                                     f"scan report (default: {DEFAULT_FAIL_ON})")
    history_record.add_argument("--fail-on-incomplete", action="store_true",
                                help="Also treat skipped checks as incomplete when "
                                     "deriving a single scan's gate")
    history_aggregate = history_sub.add_parser(
        "aggregate", help="Build a deterministic JSON trend document")
    history_aggregate.add_argument("--dir", dest="history_dir", default=None,
                                   help="Local history directory "
                                        "(default: .workbench/history)")
    history_aggregate.add_argument("--top", type=int, default=10,
                                   help="Number of top rules to include (1..100)")
    history_aggregate.add_argument("--output", metavar="FILE", default=None,
                                   help="Also write the JSON document to this local file")
    history_clear = history_sub.add_parser(
        "clear", help="Delete all local history records")
    history_clear.add_argument("--dir", dest="history_dir", default=None,
                               help="Local history directory "
                                    "(default: .workbench/history)")
    history_clear.add_argument("--yes", action="store_true",
                               help="Confirm deletion (required; no interactive prompt)")

    # ------------------------------------------------------------------
    # Platform commands (modules / tasks / doctor). Additive: the ``scan``
    # path above is untouched, so existing output and exit codes stay fixed.
    # ------------------------------------------------------------------
    module = sub.add_parser("module", help="Inspect module manifests")
    module_sub = module.add_subparsers(dest="module_cmd", metavar="ACTION")
    module_list = module_sub.add_parser("list", help="List discovered modules")
    module_list.add_argument("--json", action="store_true")
    module_validate = module_sub.add_parser(
        "validate", help="Validate a manifest file or a module directory")
    module_validate.add_argument("path", help="Manifest file or module directory")

    run_parser = sub.add_parser("run", help="Run one module capability")
    run_parser.add_argument("--module", required=True, help="Module id, e.g. review.pr_agent")
    run_parser.add_argument("--capability", required=True, help="Capability name")
    run_parser.add_argument("--subject", default=".", help="Project path (default: cwd)")
    run_parser.add_argument("--input", action="append", default=[], metavar="NAME=PATH",
                            help="Declare an input file (repeatable)")
    run_parser.add_argument("--timeout", type=int, default=None,
                            help="Override the capability timeout in seconds")
    run_parser.add_argument("--fail-on-incomplete", action="store_true",
                            help="Exit 4 when the module was skipped")
    run_parser.add_argument("--no-report", action="store_true",
                            help="Do not write a Markdown/HTML report after the run")
    run_parser.add_argument("--json", action="store_true")

    task_parser = sub.add_parser("task", help="Inspect recorded tasks")
    task_sub = task_parser.add_subparsers(dest="task_cmd", metavar="ACTION")
    task_list = task_sub.add_parser("list", help="Recent tasks")
    task_list.add_argument("--limit", type=int, default=20)
    task_list.add_argument("--json", action="store_true")
    task_show = task_sub.add_parser("show", help="One task and its result")
    task_show.add_argument("task_id")
    task_show.add_argument("--verify-evidence", action="store_true",
                           help="Re-hash every evidence file and fail on mismatch")
    task_show.add_argument("--json", action="store_true")

    # Batch 2: describe a goal, inspect the generated plan, and (only after an
    # explicit --confirm) hand it to the real workflow engine.
    goal_parser = sub.add_parser("goal", help="Plan and run a natural-language goal")
    goal_sub = goal_parser.add_subparsers(dest="goal_cmd", metavar="ACTION")
    goal_run = goal_sub.add_parser("run", help="Generate a checkable plan from a goal")
    goal_run.add_argument("text", help="Natural-language goal")
    goal_run.add_argument("--subject", default=".",
                          help="Existing project directory the goal applies to")
    goal_run.add_argument("--constraint", action="append", default=[],
                          help="Confirmed constraint (repeatable)")
    mode = goal_run.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true",
                      help="Show the plan only; do not execute or persist a goal")
    mode.add_argument("--confirm", action="store_true",
                      help="Explicitly confirm high-risk steps and execute the plan")
    goal_run.add_argument("--actor", default="user",
                          help="Attribution for the confirmation (default: user)")
    goal_run.add_argument("--json", action="store_true")

    # Batch 4: read the real, on-disk mainline governance timeline.
    gov_parser = sub.add_parser("governance", help="Inspect mainline direction governance")
    gov_sub = gov_parser.add_subparsers(dest="governance_cmd", metavar="ACTION")
    gov_timeline = gov_sub.add_parser("timeline", help="Show the real direction timeline")
    gov_timeline.add_argument("--goal", default=None, help="Limit to one goal id")
    gov_timeline.add_argument("--json", action="store_true")

    # Collaboration: real serial-relay + independent-review sessions.
    collab_parser = sub.add_parser("collab", help="Real multi-agent collaboration")
    collab_sub = collab_parser.add_subparsers(dest="collab_cmd", metavar="ACTION")
    collab_run = collab_sub.add_parser("run", help="Run a serial relay with review")
    collab_run.add_argument("text", help="Natural-language goal")
    collab_run.add_argument("--roles", required=True,
                            help="Comma-separated role labels (at least two)")
    collab_run.add_argument("--reviewer", default="reviewer",
                            help="Independent reviewer role (default: reviewer)")
    collab_run.add_argument("--subject", default=".",
                            help="Existing project directory the goal applies to")
    collab_run.add_argument("--dry-run", action="store_true",
                            help="Resolve roles and show the plan; do not execute")
    collab_run.add_argument("--json", action="store_true")

    connector_parser = sub.add_parser("connector", help="Connector centre (MCP invite)")
    connector_sub = connector_parser.add_subparsers(dest="connector_cmd", metavar="ACTION")
    connector_sub.add_parser("list", help="List available connectors")
    connector_invite = connector_sub.add_parser("invite", help="Generate a connection package")
    connector_invite.add_argument("connector", help="Connector id, e.g. workbuddy")
    connector_invite.add_argument("--output", default=None,
                                  help="Write the package to this file/directory")
    connector_invite.add_argument("--transport", default="stdio",
                                  choices=["stdio", "streamable_http"])
    connector_invite.add_argument("--host", default="127.0.0.1")
    connector_invite.add_argument("--port", type=int, default=8765)
    connector_invite.add_argument("--portable", action="store_true",
                                  help="Emit a portable template with placeholders")
    connector_invite.add_argument("--json", action="store_true")
    connector_verify = connector_sub.add_parser("verify", help="Handshake with the MCP server")
    connector_verify.add_argument("--transport", default="stdio",
                                  choices=["stdio", "streamable_http"])
    connector_verify.add_argument("--host", default="127.0.0.1")
    connector_verify.add_argument("--port", type=int, default=8765)
    connector_verify.add_argument("--json", action="store_true")

    doctor_parser = sub.add_parser("doctor", help="Check runtimes, modules and licenses")
    doctor_parser.add_argument("--json", action="store_true")

    report_parser = sub.add_parser(
        "report", help="Render a readable report for a recorded task")
    report_parser.add_argument("--task", required=True, help="Task id")
    report_parser.add_argument("--format", choices=["md", "html", "both"], default="both",
                               help="Output format (default: both)")
    report_parser.add_argument("--output", default=None,
                               help="Directory for the report files "
                                    "(default: <task dir>/reports)")
    report_parser.add_argument("--no-verify", action="store_true",
                               help="Skip re-hashing evidence (faster, less trustworthy)")
    report_parser.add_argument("--json", action="store_true")

    serve_parser = sub.add_parser(
        "serve", help="Open the read-only workbench in a browser")
    serve_parser.add_argument("--host", default="127.0.0.1",
                              help="Bind address (default: 127.0.0.1, loopback only)")
    serve_parser.add_argument("--port", type=int, default=8765,
                              help="Port (default: 8765; 0 picks a free port)")
    serve_parser.add_argument("--quiet", action="store_true",
                              help="Do not log every HTTP request")

    return parser


def _redact_project_paths(result, root: Path) -> None:
    """Backward-compatible wrapper around :func:`openproof.privacy.redact_result`.

    Kept because earlier releases documented this helper; it now delegates to
    the full privacy layer, which sanitizes every string field (not only
    ``project_path``). The JSON schema and field names stay identical.
    """
    redact_result(result, root)


def _display_path(path: Path) -> str:
    """Show report paths relative to the CWD when possible.

    The reports redact absolute paths by default; printing the absolute path of
    the report itself in the same breath leaked the local layout into any
    terminal transcript a user copies into an issue.
    """
    try:
        return Path(path).resolve().relative_to(Path.cwd().resolve()).as_posix()
    except (ValueError, OSError):
        return str(path)


def _cmd_install_hook(args) -> int:
    """Explicitly install/remove the managed pre-commit hook."""
    from .agent_hook import HookError, install_hook

    try:
        outcome = install_hook(Path(args.repo), uninstall=args.uninstall,
                                fail_on=args.fail_on)
    except HookError as exc:
        # HookError text is built without local paths; sanitize anyway so a
        # future git detail cannot leak into a terminal transcript.
        print(f"error: {exc}", file=sys.stderr)
        print(f"  exit {USAGE} means: install-hook needs a git work tree and "
              "an untouched pre-commit hook.", file=sys.stderr)
        return USAGE
    print(outcome.message)
    return 0


def _cmd_hook(args) -> int:
    """Git-called entry. Delegate to the exact `scan --since` code path."""
    from .agent_hook import HookError, has_commit

    repo = Path(args.repo)
    try:
        rooted = repo.resolve()
        if not rooted.is_dir():
            print("error: hook repo path is not a directory", file=sys.stderr)
            return USAGE
        first_commit = not has_commit(rooted)
    except HookError as exc:
        print(f"error: {exc}", file=sys.stderr)
        print(f"  exit {USAGE} means: the hook needs a git repository.",
              file=sys.stderr)
        return USAGE

    # pr-comment format prints only a compact, already-redacted comment and
    # keeps gate reasoning on stderr. --no-report leaves no files behind in a
    # commit attempt. On an initial commit there is no HEAD to diff against;
    # every tracked file is new, so scan the tree without --since.
    scan_argv = ["scan", str(repo), "--format", "pr-comment",
                 "--no-report", "--fail-on", args.fail_on]
    if not first_commit:
        scan_argv += ["--since", "HEAD"]
    else:
        print("no HEAD yet (initial commit): scanning the full tree",
              file=sys.stderr)
    return main(scan_argv)


def _cmd_batch(args) -> int:
    """Multi-project summary. Usage errors are 2; per-target problems are outcomes."""
    from .batch import (
        BatchUsageError, build_batch_document, build_batch_sarif, load_targets,
        normalize_workers, render_batch_text, run_batch,
    )
    from .report_io import write_text_files

    try:
        refs = load_targets(args.paths, args.targets)
        workers = normalize_workers(args.workers)
    except BatchUsageError as exc:
        print(f"error: {exc}", file=sys.stderr)
        print(f"  exit {USAGE} means: batch arguments or the target manifest "
              "were invalid.", file=sys.stderr)
        return USAGE

    output_path = None
    if args.output is not None:
        output_path = Path(args.output).resolve()
        if output_path.exists() and output_path.is_dir():
            print("error: batch output path is a directory (path redacted)",
                  file=sys.stderr)
            return USAGE

    if args.timeout <= 0:
        print("error: --timeout must be greater than zero", file=sys.stderr)
        return USAGE

    outcomes = run_batch(
        refs, workers=workers, fail_on=args.fail_on,
        fail_on_incomplete=args.fail_on_incomplete,
        use_baseline=not args.no_baseline, timeout=args.timeout,
        with_explain=(args.format == "explain"),
    )
    if args.format == "sarif":
        payload = json.dumps(build_batch_sarif(outcomes), indent=2,
                             ensure_ascii=False) + "\n"
    elif args.format == "text":
        payload = render_batch_text(outcomes)
    else:
        document = build_batch_document(
            outcomes, fmt=args.format, workers=workers,
            fail_on=args.fail_on, use_baseline=not args.no_baseline,
        )
        payload = json.dumps(document, indent=2, ensure_ascii=False) + "\n"

    summary = build_batch_document(
        outcomes, fmt=args.format, workers=workers,
        fail_on=args.fail_on, use_baseline=not args.no_baseline,
    )["summary"]
    if args.format != "text":
        print(f"batch gate: {summary['overall_label']} "
              f"(exit {summary['overall_code']}) — {summary['reason']}",
              file=sys.stderr)

    if output_path is not None:
        try:
            write_text_files([(output_path, payload)])
        except OSError as exc:
            print(f"error: batch summary NOT written: {type(exc).__name__}",
                  file=sys.stderr)
            print(f"  exit {REPORT_FAILED} means: the scan finished but the "
                  "summary could not be saved.", file=sys.stderr)
            return REPORT_FAILED
        # A batch is a privacy-first aggregation: never echo the absolute
        # output path in the confirmation, even when it sits outside the CWD.
        from .privacy import sanitize_text
        shown = sanitize_text(str(output_path), output_path)
        shown = f"{shown}/{output_path.name}" if shown and shown != str(output_path) else output_path.name
        print(f"Batch summary written: {shown}")
    else:
        print(payload, end="")
    return summary["overall_code"]


def _cmd_history(args) -> int:
    """Explicit local history. Never invoked by scan/batch implicitly."""
    from .history import (
        HistoryError, HistoryInputError, aggregate_history, append_records,
        clear_history, default_history_dir, load_document, records_from_document,
    )

    action = getattr(args, "history_cmd", None)
    if not action:
        print("error: history requires record, aggregate or clear", file=sys.stderr)
        print(f"  exit {USAGE} means: no history action was given.", file=sys.stderr)
        return USAGE
    raw_dir = getattr(args, "history_dir", None)
    directory = Path(raw_dir).resolve() if raw_dir else default_history_dir()

    try:
        if action == "record":
            records = []
            for source in args.inputs:
                document = load_document(source)
                records.extend(records_from_document(
                    document, str(source), fail_on=args.fail_on,
                    fail_on_incomplete=args.fail_on_incomplete))
            append_records(records, history_dir=directory)
            for record in records:
                target = record["target"]
                print(f"recorded {record['record_id']} {target['id']} "
                      f"exit {record['gate']['code']}")
            print(f"{len(records)} local history record(s) appended")
            return 0

        if action == "aggregate":
            document = aggregate_history(directory, top_n=args.top)
            payload = json.dumps(document, indent=2, ensure_ascii=False) + "\n"
            if args.output is not None:
                output = Path(args.output).resolve()
                if output.exists() and output.is_dir():
                    print("error: history output path is a directory (path redacted)",
                          file=sys.stderr)
                    return USAGE
                try:
                    write_text_files([(output, payload)])
                except OSError:
                    print("error: history aggregate NOT written (path redacted)",
                          file=sys.stderr)
                    return REPORT_FAILED
                # Never echo an absolute path in a privacy-first tool.
                print(f"Trend document written: {output.name}")
            else:
                print(payload, end="")
            return 0

        if action == "clear":
            if not args.yes:
                print("error: history clear requires --yes (no interactive prompt)",
                      file=sys.stderr)
                return USAGE
            removed = clear_history(directory)
            print("local history cleared" if removed else "local history was already empty")
            return 0
    except HistoryInputError as exc:
        print(f"error: {exc}", file=sys.stderr)
        print(f"  exit {USAGE} means: the history input was invalid.", file=sys.stderr)
        return USAGE
    except HistoryError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return REPORT_FAILED

    return USAGE


def _print_progress(result) -> None:
    """Terminal summary rendered from REAL results, never hardcoded."""
    print()
    print("OpenProof Security & Quality Scanner")
    print("=" * 44)
    order = ["git_changes", "secrets", "static", "dependencies", "tests"]
    for i, key in enumerate(order, start=1):
        c = result.checks.get(key)
        if not c:
            print(f"[{i}/5] {c or key:<24} SKIPPED")
            continue
        # Git is context; show it as step 0-style label but keep 5 lines as spec.
        label = c.title
        summary = c.summary or ""
        if len(summary) > 66:
            summary = summary[:65].rstrip() + "…"
        print(f"[{i}/5] {label:<24} {STATUS_LABEL.get(c.status, c.status.value)}"
              f"  — {summary}")
    sec = result.checks.get("secrets")
    if sec and "baseline_status" in sec.metrics:
        m = sec.metrics
        print(f"Baseline:           {m['baseline_status']} "
              f"(raw {m.get('baseline_raw_findings', len(sec.findings))}, "
              f"acknowledged {len(m.get('acknowledged_findings') or [])}, "
              f"effective {m.get('findings_after_baseline', len(sec.findings))})")
        if m.get("baseline_conflict"):
            print(f"Baseline conflict:  {m['baseline_conflict']}  (no entries applied)")
        if m.get("baseline_warning"):
            print(f"Baseline warning:   {m['baseline_warning']}")
    risk = result.risk
    if risk:
        print()
        print(f"Final Risk Level: {risk.overall.value}")
        print(f"Check Coverage:   {risk.executed}/{risk.total} ({risk.coverage_percent}%)")
        if risk.skipped_keys:
            print(f"Not executed:     {', '.join(risk.skipped_keys)}")
    print()


def _print_gate(decision) -> None:
    """Show WHY the process exits with this code, next to the numbers.

    The wording is "ALLOW"/"BLOCK" on purpose: a skipped check must never be
    described as "PASS" (see the status table in the README).
    """
    print(f"Gate:               {decision.label()} (exit {decision.code})")
    print(f"Gate reason:        {decision.reason}")


def _print_report_failure(exc, decision) -> None:
    """Explain a failed report write without ever implying success.

    ``Report generated:`` must not appear anywhere above this line -- that
    message was the original bug: a new JSON next to a stale Markdown, reported
    as a success.
    """
    print(f"error: reports NOT written: {exc.reason}", file=sys.stderr)
    if exc.path is not None:
        print(f"  target: {_display_path(exc.path)}", file=sys.stderr)
    if exc.committed:
        print("  already written before the failure: "
              + ", ".join(_display_path(p) for p in exc.committed),
              file=sys.stderr)
    print(f"  the scan itself completed and the gate verdict is {decision.label()} "
          f"(exit {decision.code}), but no report file backs it.", file=sys.stderr)
    print(f"  exit {REPORT_FAILED} means: scan finished, evidence could not be saved.",
          file=sys.stderr)


def _ensure_utf8_output() -> None:
    """Keep CLI output printable on non-UTF-8 consoles (e.g. cp1252 on Windows).

    PR/hook comments contain severity emoji and ``ensure_ascii=False`` JSON.
    A Windows console defaulting to cp1252 otherwise raises UnicodeEncodeError
    at ``print`` time, which looks like a scan crash instead of a real gate
    verdict. Reconfiguring the standard streams is stdlib-only and preserves
    the bytes when the stream is already UTF-8. StringIO (used by tests) has no
    ``reconfigure`` and is left alone.
    """
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, OSError, ValueError):  # pragma: no cover - defensive
            pass


def main(argv: List[str] = None) -> int:
    _ensure_utf8_output()
    parser = build_parser()
    args = parser.parse_args(argv)

    if not args.command:
        parser.print_help()
        return 0

    if args.command == "install-hook":
        return _cmd_install_hook(args)
    if args.command == "hook":
        return _cmd_hook(args)
    if args.command == "batch":
        return _cmd_batch(args)

    if args.command == "module":
        return _cmd_module(args)
    if args.command == "run":
        return _cmd_run(args)
    if args.command == "task":
        return _cmd_task(args)
    if args.command == "goal":
        return _cmd_goal(args)
    if args.command == "governance":
        return _cmd_governance(args)
    if args.command == "collab":
        return _cmd_collab(args)
    if args.command == "connector":
        return _cmd_connector(args)
    if args.command == "doctor":
        return _cmd_doctor(args)
    if args.command == "report":
        return _cmd_report(args)
    if args.command == "serve":
        return _cmd_serve(args)
    if args.command == "history":
        return _cmd_history(args)

    if args.command == "scan":
        path = Path(args.path).resolve()
        if not path.exists():
            print(f"error: path not found: {path}", file=sys.stderr)
            return USAGE
        if not path.is_dir():
            print(f"error: not a directory: {path}", file=sys.stderr)
            return USAGE

        out_dir = Path(args.output).resolve()
        if not args.no_report and out_dir.exists() and not out_dir.is_dir():
            print(f"error: output path is not a directory: {out_dir}", file=sys.stderr)
            return USAGE
        sarif_path = Path(args.sarif).resolve() if args.sarif else None
        if sarif_path is not None and sarif_path.exists() and sarif_path.is_dir():
            print(f"error: SARIF output path is a directory: {sarif_path}",
                  file=sys.stderr)
            return USAGE
        comment_path = Path(args.comment_output).resolve() if args.comment_output else None
        if comment_path is not None and comment_path.exists() and comment_path.is_dir():
            print(f"error: PR comment output path is a directory: {comment_path}",
                  file=sys.stderr)
            return USAGE
        baseline_path = Path(args.baseline).resolve() if args.baseline else None
        if baseline_path is not None and baseline_path.exists() and baseline_path.is_dir():
            print(f"error: baseline output path is a directory: {baseline_path}",
                  file=sys.stderr)
            return USAGE
        since_path = Path(args.since_baseline).resolve() if args.since_baseline else None
        if since_path is not None and since_path.is_dir():
            print(f"error: baseline input path is a directory: {since_path}",
                  file=sys.stderr)
            return USAGE
        since_document = None
        if since_path is not None:
            try:
                since_document = load_baseline(since_path)
            except SignedBaselineError as exc:
                print(f"error: baseline verification failed: {exc}", file=sys.stderr)
                print(f"  exit {REPORT_FAILED} means: no trustworthy baseline "
                      "was available for the gate.", file=sys.stderr)
                return REPORT_FAILED

        since_repo_root = None
        since_changed: List[str] = []
        since_prefix = None
        if args.since is not None:
            try:
                since_repo_root, since_changed = changed_files_since(path, args.since)
            except PRUsageError as exc:
                print(f"error: {exc}", file=sys.stderr)
                print(f"  exit {USAGE} means: --since needs a git repository "
                      "and a valid commit.", file=sys.stderr)
                return USAGE
            since_prefix = scope_prefix(path, since_repo_root)
            if not since_changed:
                print(f"no changed files since {args.since}; no finding will be "
                      "reported or block the gate", file=sys.stderr)

        # --since always scans from the repo root. git changed paths are
        # repository-root-relative; joining them onto a sub-directory root is
        # the known silent-miss bug, so the sub-directory is only a filter.
        scan_root = since_repo_root or path
        try:
            result = run_scan(str(scan_root),
                              base=None if args.since is not None else args.base,
                              use_baseline=not args.no_baseline)
        except Exception as exc:  # noqa: BLE001 - a crash must never look like a clean scan
            # Exit 3 exists so an internal failure is distinguishable from
            # "usage error" (2) and from "we scanned and found nothing" (0).
            print(f"error: scan failed: {type(exc).__name__}: {exc}", file=sys.stderr)
            return SCAN_FAILED

        since_stats = None
        if args.since is not None:
            since_stats = apply_since_scope(
                result, changed=since_changed, repo_root=since_repo_root,
                sha=args.since, prefix=since_prefix,
            )

        write_error = None
        comment_error = None
        baseline_error = None
        baseline_written = None
        written: List[Path] = []
        since_baseline_stats = None
        # Snapshot/filter the REAL findings before any privacy rewrite. The
        # baseline itself stores only digests and a safe relative path.
        if baseline_path is not None:
            try:
                document = build_baseline(result, path,
                                          include_path=args.include_path)
                write_baseline(baseline_path, document)
                baseline_written = baseline_path
            except SignedBaselineError as exc:
                baseline_error = str(exc)
        if since_document is not None:
            since_baseline_stats = apply_since_baseline(result, since_document, path)

        # Redact secrets in tool output / messages before ANY output path
        # (terminal summary, JSON on stdout, report files).
        redact_result_secrets(result)
        if args.no_path:
            print("warning: --no-path is deprecated; path redaction is the default. "
                  "Use --include-path only if you really need absolute paths.",
                  file=sys.stderr)
        if not args.include_path:
            # Privacy is ON by default: every string field is sanitized before
            # the terminal summary, the Markdown report and the JSON output.
            redact_result(result, scan_root)

        if not args.no_report:
            try:
                if sarif_path is not None:
                    written = write_reports(result, args.output,
                                            include_path=args.include_path,
                                            sarif_path=sarif_path)
                else:
                    written = write_reports(result, args.output,
                                            include_path=args.include_path)
            except NotADirectoryError as exc:
                # Unchanged contract: the output path is the wrong *kind* of
                # thing, which is a usage error, not a disk failure.
                print(f"error: output path is not a directory: {exc}", file=sys.stderr)
                return USAGE
            except OSError as exc:
                # Includes ReportWriteError. The scan succeeded; the evidence
                # could not be saved. That is neither success nor a usage error.
                write_error = exc
        elif sarif_path is not None:
            # --no-report suppresses Markdown/JSON reports, not an explicit
            # --sarif request: write only the SARIF file with the same atomic
            # stages and error semantics.
            try:
                written = [write_sarif(result, sarif_path,
                                       include_path=args.include_path)]
            except NotADirectoryError as exc:
                print(f"error: output path is not a directory: {exc}", file=sys.stderr)
                return USAGE
            except OSError as exc:
                write_error = exc

        if args.format == "text":
            _print_progress(result)
            if written:
                print("Report generated:")
                for p in written:
                    print(f"  - {_display_path(p)}")
            if baseline_written is not None:
                print(f"Baseline written: {_display_path(baseline_written)}")
            if since_stats is not None:
                print(f"Since {args.since}: {since_stats['changed_files']} changed "
                      f"file(s), {since_stats['matched_findings']} finding(s) in "
                      f"scope, {since_stats['excluded_findings']} excluded")
            if since_baseline_stats is not None:
                print(f"Baseline (since): raw {since_baseline_stats['raw_findings']}, "
                      f"known {since_baseline_stats['known']}, "
                      f"new {since_baseline_stats['new']} "
                      "(known findings stay in the report; only new ones block)")

        # The decision is taken AFTER the reports are on disk: a non-zero exit
        # code must never cost the user their evidence.
        decision = evaluate(result, fail_on=args.fail_on,
                            fail_on_incomplete=args.fail_on_incomplete)

        if args.format == "json":
            # stdout stays machine-readable JSON; the gate goes to stderr.
            print(json.dumps(result.to_dict(), indent=2, ensure_ascii=False))
            print(f"gate: {decision.label()} (exit {decision.code}) — {decision.reason}",
                  file=sys.stderr)
        elif args.format == "explain":
            # Machine-readable explanation on stdout, gate reasoning on stderr.
            # Same contract as --format json: no progress table, no report paths
            # and no network call. The document is built from the already
            # redacted result, so no absolute path or full secret can leak.
            document = build_explain_document(
                result, decision, root=scan_root, since=args.since,
                since_baseline_active=since_document is not None,
            )
            print(render_explain_json(document), end="")
            print(f"gate: {decision.label()} (exit {decision.code}) — {decision.reason}",
                  file=sys.stderr)
        elif args.format == "pr-comment":
            # Only the Markdown comment goes to stdout. No progress table, no
            # report paths and definitely no GitHub API call.
            comment = render_pr_comment(
                result, decision, root=scan_root, sha=args.since,
                since_stats=since_stats,
            )
            if comment_path is not None:
                try:
                    write_text_files([(comment_path, comment)])
                except OSError as exc:
                    comment_error = exc
            else:
                print(comment, end="")
            print(f"gate: {decision.label()} (exit {decision.code}) — {decision.reason}",
                  file=sys.stderr)
        else:
            _print_gate(decision)

        if write_error is not None:
            # Report failure outranks the findings gate: without the report the
            # verdict has no evidence, and a CI job that cannot upload its
            # artifacts is broken regardless of what the findings said. The gate
            # verdict is still printed above, so the finding is not lost.
            _print_report_failure(write_error, decision)
            return REPORT_FAILED
        if baseline_error is not None:
            print(f"error: baseline NOT written: {baseline_error}", file=sys.stderr)
            print(f"  exit {REPORT_FAILED} means: the scan completed but the "
                  "baseline evidence could not be saved.", file=sys.stderr)
            return REPORT_FAILED
        if comment_error is not None:
            print(f"error: PR comment NOT written: {type(comment_error).__name__}",
                  file=sys.stderr)
            if comment_path is not None:
                print(f"  target: {_display_path(comment_path)}", file=sys.stderr)
            print(f"  exit {REPORT_FAILED} means: the scan finished but the "
                  "comment text could not be saved.", file=sys.stderr)
            return REPORT_FAILED
        return decision.code

    parser.print_help()
    return 0


# ---------------------------------------------------------------------------
# Platform commands
# ---------------------------------------------------------------------------

def _parse_inputs(pairs: List[str]) -> dict:
    inputs = {}
    for pair in pairs:
        name, _, value = pair.partition("=")
        if not name or not value:
            raise ValueError(f"--input expects NAME=PATH, got {pair!r}")
        inputs[name] = value
    return inputs


def _cmd_module(args) -> int:
    from .runtime import registry as registry_mod

    if args.module_cmd == "list":
        entries = registry_mod.discover()
        if args.json:
            print(json.dumps([{
                "id": e.id,
                "version": e.manifest.version,
                "kind": e.manifest.kind,
                "trust": e.manifest.trust,
                "healthy": e.healthy,
                "problems": list(e.problems),
            } for e in entries], indent=2, ensure_ascii=False))
            return 0
        if not entries:
            print(f"No modules found under {registry_mod.default_root() / 'modules'}")
            return 0
        print(f"{'ID':<28} {'VERSION':<10} {'KIND':<16} {'TRUST':<10} HEALTH")
        for entry in entries:
            health = "ok" if entry.healthy else "BAD"
            print(f"{entry.id:<28} {entry.manifest.version:<10} "
                  f"{entry.manifest.kind:<16} {entry.manifest.trust:<10} {health}")
            for problem in entry.problems:
                print(f"    - {problem}")
        return 0

    if args.module_cmd == "validate":
        from .runtime import manifest as manifest_mod

        target = Path(args.path)
        if target.is_file():
            _, problems = manifest_mod.validate_path(target)
            if problems:
                print(f"INVALID: {_display_path(target)}", file=sys.stderr)
                for problem in problems:
                    print(f"  {problem}", file=sys.stderr)
                return USAGE
            print(f"OK: {_display_path(target)}")
            return 0
        if not target.is_dir():
            print(f"error: path not found: {target}", file=sys.stderr)
            return USAGE
        entries = registry_mod.discover(extra_dirs=[target])
        if not entries:
            print(f"error: no {manifest_mod.MANIFEST_FILENAME} under {target}",
                  file=sys.stderr)
            return USAGE
        bad = 0
        for entry in entries:
            if entry.healthy:
                print(f"OK: {entry.id} ({entry.manifest.version})")
            else:
                bad += 1
                print(f"INVALID: {entry.id}", file=sys.stderr)
                for problem in entry.problems:
                    print(f"  {problem}", file=sys.stderr)
        return 0 if bad == 0 else USAGE

    print("usage: openproof module {list|validate}", file=sys.stderr)
    return USAGE


def _cmd_goal(args) -> int:
    from .runtime import goalrun as goalrun_mod
    from .runtime import planner

    if args.goal_cmd != "run":
        print("usage: openproof goal run \"<goal>\" [--dry-run|--confirm]",
              file=sys.stderr)
        return USAGE
    subject = Path(args.subject).expanduser()
    if not subject.is_dir():
        print(f"error: subject path not found: {subject}", file=sys.stderr)
        return USAGE
    try:
        plan = planner.build_plan(args.text, subject=subject,
                                  constraints=args.constraint)
    except planner.PlannerError as exc:
        print(f"error: could not plan: {exc}", file=sys.stderr)
        return USAGE

    if args.dry_run:
        # No goal record, no task, no execution -- a pure preview.
        payload = plan.to_dict()
        if args.json:
            print(json.dumps(payload, indent=2, ensure_ascii=False))
        else:
            print(f"Goal:     {plan.goal.original_text}")
            print(f"Goal ID:  {plan.goal_id}")
            print(f"Risk:     {plan.risk_level}"
                  + ("  (confirmation required)" if plan.needs_approval else ""))
            for step in plan.steps:
                flag = " [needs confirmation]" if step.needs_approval else ""
                print(f"  [{step.step_id}] {step.tool} — {step.expected}{flag}")
            print("Dry run: no goal record written, nothing executed.")
        return 0

    if not args.confirm:
        # Without confirmation, high-risk steps are skipped by design. Say so
        # before running rather than silently producing a partial result.
        payload = plan.to_dict()
        if args.json:
            print(json.dumps(payload, indent=2, ensure_ascii=False))
        else:
            print(f"Plan: {plan.plan_id} ({len(plan.steps)} step(s), "
                  f"risk {plan.risk_level})")
            print("High-risk steps will be SKIPPED without --confirm.")

    try:
        result = goalrun_mod.run_plan(plan, root=Path(os.environ.get(
            "OPENPROOF_HOME", str(Path.home() / ".openproof"))),
            confirmed=bool(args.confirm), confirm_actor=args.actor)
    except goalrun_mod.GoalRunError as exc:
        print(f"error: run failed: {exc}", file=sys.stderr)
        return INCOMPLETE

    if args.json:
        print(json.dumps(result.to_dict(), indent=2, ensure_ascii=False))
    else:
        print()
        print(f"Run:       {result.run_id}")
        print(f"Goal:      {result.plan.goal_id} / {plan.direction_version}")
        print(f"State:     {result.state}  Verdict: {result.verdict or '-'} "
              f"(exit {result.verdict_code})")
        print(f"Direction: {result.direction.get('state', 'unchecked')}")
        for item in result.executed:
            print(f"  [exec] {item['tool']} -> {item['verdict']} "
                  f"({item['evidence']} evidence)")
        for item in result.skipped:
            print(f"  [skip] {item['tool']}: {item['reason']}")
        print(f"Direction check on evidence: {len(result.evidence_checked)} file(s)")
    return result.verdict_code if result.verdict_code is not None else 0


def _cmd_governance(args) -> int:
    from .runtime import governance as gov_mod

    if args.governance_cmd != "timeline":
        print("usage: openproof governance timeline [--goal <id>] [--json]",
              file=sys.stderr)
        return USAGE
    root = Path(os.environ.get("OPENPROOF_HOME", str(Path.home() / ".openproof")))
    timeline = gov_mod.build_timeline(root, goal_id=args.goal or None)
    if args.json:
        print(json.dumps(timeline.to_dict(), indent=2, ensure_ascii=False))
        return 0

    if not timeline.nodes:
        print("Mainline timeline: no recorded goals or direction changes.")
        return 0
    print(f"Mainline timeline  goal={timeline.goal_id or 'all'}  "
          f"nodes={len(timeline.nodes)}")
    for node in timeline.nodes:
        # A compact character sketch: each version is a commit on the line;
        # branches and rollbacks are marked, never invented.
        mark = {"normal": "━", "suggested_branch": "┣",
                "unauthorized_deviation": "✗", "historical_rollback": "↶"}.get(
                    node.state, "·")
        print(f"  {mark} {node.version:<8} {node.state:<24} "
              f"by {node.proposer:<5} {node.timestamp}")
        print(f"      reason: {node.reason[:100]}")
        if node.event_ids:
            print(f"      events: {', '.join(node.event_ids[:4])}")
        if node.evidence_ids:
            print(f"      evidence: {', '.join(node.evidence_ids[:4])}"
                  f"  direction_check={node.direction_check}")
        if node.approval_ids:
            print(f"      approvals: {', '.join(node.approval_ids[:4])}")
    counts = timeline.to_dict()["counts"]
    print("  summary: " + "  ".join(
        f"{name}={value}" for name, value in counts.items()))
    return 0


def _cmd_collab(args) -> int:
    from .runtime import collaboration as collab_mod

    if args.collab_cmd != "run":
        print("usage: openproof collab run \"<goal>\" --roles a,b "
              "[--reviewer r] [--dry-run]", file=sys.stderr)
        return USAGE
    root = Path(os.environ.get("OPENPROOF_HOME", str(Path.home() / ".openproof")))
    roles = [r.strip() for r in (args.roles or "").split(",") if r.strip()]
    if len(roles) < 2:
        print("error: --roles needs at least two comma-separated roles",
              file=sys.stderr)
        return USAGE
    subject = Path(args.subject).expanduser()
    try:
        session = collab_mod.run_session(
            args.text, roles, root=root, reviewer=args.reviewer,
            subject=subject, dry_run=args.dry_run,
        )
    except collab_mod.CollabError as exc:
        print(f"error: collaboration failed: {exc}", file=sys.stderr)
        return USAGE
    except Exception as exc:  # noqa: BLE001 - never present a crash as success
        print(f"error: collaboration crashed: {type(exc).__name__}: {exc}",
              file=sys.stderr)
        return SCAN_FAILED

    if args.json:
        print(json.dumps(session.to_dict(), indent=2, ensure_ascii=False))
    else:
        print(f"collab {session.session_id}  state={session.state}  "
              f"direction={session.direction_check}  "
              f"review={session.review_verdict or 'none'}")
        for rnd in session.rounds:
            print(f"  {rnd.index}. {rnd.role:<12} {str(rnd.verdict or rnd.state):<8} "
                  f"{rnd.capability}")
            if rnd.evidence_ids:
                print(f"       evidence: {', '.join(rnd.evidence_ids)}")
        if session.conflicts:
            print(f"  conflicts: {len(session.conflicts)} (manual resolution required)")
    return 0 if session.state != "failed" else SCAN_FAILED


def _cmd_connector(args) -> int:
    from .runtime import connector as connector_mod

    root = Path(os.environ.get("OPENPROOF_HOME", str(Path.home() / ".openproof")))
    command = args.connector_cmd
    if command == "list":
        payload = connector_mod.list_connectors()
        if args_json := getattr(args, "json", False):
            print(json.dumps(payload, indent=2, ensure_ascii=False))
        else:
            print("connectors:")
            for item in payload["connectors"]:
                print(f"  {item['connector_id']:<12} {item['name']:<12} "
                      f"trust={item['trust']:<10} transports={','.join(item['transports'])}")
        return 0

    if command == "invite":
        try:
            payload = connector_mod.invite(
                args.connector, root=root, host=args.host, port=args.port,
                transport=args.transport, output=args.output,
                portable=getattr(args, "portable", False),
            )
        except connector_mod.ConnectorError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return USAGE
        if args.json:
            print(json.dumps(payload, indent=2, ensure_ascii=False))
        else:
            print(f"invite {payload['connector_id']}  transport={payload['transport']}  variant={payload['variant']}")
            print(f"  platform : {payload['platform_url']}")
            print(f"  health   : {payload['health_url']}")
            if payload.get("output_path"):
                print(f"  written  : {payload['output_path']}")
            else:
                print(payload["content"])
        return 0

    if command == "verify":
        result = connector_mod.verify(root, transport=args.transport,
                                      host=args.host, port=args.port)
        if getattr(args, "json", False):
            print(json.dumps(result, indent=2, ensure_ascii=False))
        else:
            state = "connected" if result["connected"] else "not connected"
            print(f"connector verify: {state}  transport={result['transport']}")
            print(f"  protocol={result['protocol_version'] or '—'}  tools={','.join(result['tools']) or '—'}")
            if result["reason"]:
                print(f"  reason: {result['reason']}")
        return 0 if result["connected"] else SCAN_FAILED

    print("usage: openproof connector {list|invite|verify}", file=sys.stderr)
    return USAGE


def _cmd_report(args) -> int:
    from .runtime import report as report_mod
    from .runtime.taskstore import TaskError

    formats = ("md", "html") if args.format == "both" else (args.format,)
    out_dir = Path(args.output).resolve() if args.output else None
    try:
        paths = report_mod.generate(args.task, out_dir=out_dir, formats=formats,
                                    verify_evidence=not args.no_verify)
    except TaskError as exc:
        # An unknown task id is a caller mistake, not a broken report.
        print(f"error: {exc}", file=sys.stderr)
        return USAGE
    except report_mod.ReportError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return REPORT_FAILED
    except Exception as exc:  # noqa: BLE001 - rendering must never crash silently
        print(f"error: report failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return REPORT_FAILED

    if args.json:
        print(json.dumps({"task_id": args.task,
                          "files": [str(p) for p in paths]},
                         indent=2, ensure_ascii=False))
        return 0
    for path in paths:
        print(f"report: {_display_path(path)}")
    return 0


def _cmd_serve(args) -> int:
    """Start the read-only workbench.

    Exit code 2 on a bad bind address, so a script that starts the server in the
    background can tell "port taken" from "served and stopped". Nothing here
    writes to the task store: the workbench is a viewer.
    """
    from .runtime import webapi

    port = 0 if args.port == 0 else args.port
    try:
        return webapi.serve(host=args.host, port=port, quiet=args.quiet,
                            fallback_port=(args.port == 0))
    except OSError as exc:
        print(f"error: cannot serve on {args.host}:{args.port}: {exc}", file=sys.stderr)
        return USAGE
    except KeyboardInterrupt:
        return 0


def _maybe_write_report(task_id: str, *, quiet: bool) -> List[str]:
    """Post-run report generation. Never changes the task's verdict.

    A report is a *view* of a finished task record. If rendering fails, the run
    already had a verdict and an exit code; overwriting either because a
    formatting step failed would be the report changing history.
    """
    from .runtime import report as report_mod

    try:
        paths = report_mod.generate(task_id, formats=("md", "html"))
    except Exception as exc:  # noqa: BLE001
        print(f"warning: report not written ({type(exc).__name__}: {exc}); "
              f"the task record is unaffected", file=sys.stderr)
        return []
    if not quiet:
        for path in paths:
            print(f"Report:     {_display_path(path)}")
    return [str(p) for p in paths]


def _cmd_run(args) -> int:
    from .runtime import runner as runner_mod

    try:
        inputs = _parse_inputs(args.input)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return USAGE

    subject = Path(args.subject).resolve()
    if not subject.exists():
        print(f"error: subject path not found: {subject}", file=sys.stderr)
        return USAGE

    try:
        outcome = runner_mod.run_capability(
            module_id=args.module, capability=args.capability, subject=subject,
            inputs={name: Path(value) for name, value in inputs.items()},
            timeout_override=args.timeout,
            fail_on_incomplete=args.fail_on_incomplete,
        )
    except Exception as exc:  # noqa: BLE001 - a crash must never look like a verdict
        print(f"error: run failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return SCAN_FAILED

    reports = [] if args.no_report else _maybe_write_report(outcome.task.task_id,
                                                            quiet=True)

    if args.json:
        payload = {"task": outcome.task.to_dict(),
                   "envelope": outcome.envelope.to_dict() if outcome.envelope else None,
                   "exit_code": outcome.exit_code,
                   "run_dir": str(outcome.task_directory),
                   "reports": reports}
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return outcome.exit_code

    task = outcome.task
    envelope = outcome.envelope
    print()
    print(f"Task:       {task.task_id}")
    print(f"Module:     {task.module_id} ({task.capability})")
    print(f"State:      {task.state}")
    if envelope is not None:
        # The task record is the single source of truth for the verdict. When it
        # has none (the run failed), say what the module had concluded anyway --
        # silently printing the envelope's status as "Verdict" made task.json and
        # the terminal disagree.
        recorded = task.verdict or "none"
        if task.verdict and envelope.status.value != task.verdict:
            recorded += f"  (module status: {envelope.status.value})"
        elif not task.verdict:
            recorded += f"  (module could not conclude: {envelope.status.value})"
        print(f"Verdict:    {recorded}  (exit {outcome.exit_code})")
        print(f"Rows:       {len(envelope.rows)} row(s) / {envelope.total_items()} item(s)")
        print(f"Evidence:   {len(envelope.evidence)} file(s)")
        if envelope.error:
            print(f"Reason:     {envelope.error}")
    print(f"Run dir:    {_display_path(outcome.task_directory)}")
    for path in reports:
        print(f"Report:     {_display_path(Path(path))}")
    print()
    return outcome.exit_code


def _cmd_task(args) -> int:
    from .runtime import runner as runner_mod

    if args.task_cmd == "list":
        tasks = runner_mod.recent_tasks(limit=args.limit)
        if args.json:
            print(json.dumps([t.to_dict() for t in tasks], indent=2, ensure_ascii=False))
            return 0
        if not tasks:
            print("No tasks recorded yet.")
            return 0
        print(f"{'TASK':<26} {'STATE':<10} {'VERDICT':<9} {'MODULE':<22} CREATED")
        for task in tasks:
            print(f"{task.task_id:<26} {task.state:<10} "
                  f"{str(task.verdict or '-'):<9} {task.module_id:<22} {task.created_at}")
        return 0

    if args.task_cmd == "show":
        try:
            data = runner_mod.show_task(args.task_id,
                                        verify_evidence=args.verify_evidence)
        except Exception as exc:  # noqa: BLE001
            print(f"error: {exc}", file=sys.stderr)
            return USAGE
        if args.json:
            print(json.dumps(data, indent=2, ensure_ascii=False))
        else:
            task = data["task"]
            print(f"Task:     {task['task_id']}")
            print(f"Module:   {task['module_id']} ({task['capability']})")
            print(f"State:    {task['state']}   "
                  f"Verdict: {task['verdict'] or '-'} "
                  f"(exit {task['verdict_code']})")
            print(f"Dir:      {data['directory']}")
            envelope = data.get("envelope")
            if envelope:
                for row in envelope.get("rows", []):
                    print(f"  [{row['status']:<7}] {row['title']} — {row['count']} item(s)")
                if envelope.get("error"):
                    print(f"  error: {envelope['error']}")
        if args.verify_evidence:
            results = data.get("evidence_ok") or {}
            bad = [eid for eid, ok in results.items() if not ok]
            if bad:
                problems = data.get("evidence_problems") or {}
                for eid in bad:
                    reasons = problems.get(eid) or ["verification failed"]
                    print(f"evidence mismatch: {eid} ({'; '.join(reasons)})",
                          file=sys.stderr)
                return INCOMPLETE
            print(f"evidence: {len(results)} file(s) verified")
        return 0

    print("usage: openproof task {list|show}", file=sys.stderr)
    return USAGE


def _cmd_doctor(args) -> int:
    from .runtime import doctor as doctor_mod

    probes = doctor_mod.run_doctor()
    if args.json:
        print(json.dumps([p.to_dict() for p in probes], indent=2, ensure_ascii=False))
        return doctor_mod.exit_code(probes)
    for probe in probes:
        # Mark by severity, not by ``ok``: an E-36 "no license snapshot" probe is
        # ok (it is not fatal) but printing it as "ok" next to an error code
        # reads like the error was accepted.
        level = probe.level
        if level == "warning":
            mark = "WARN"
        elif level == "error":
            mark = "FAIL"
        else:
            mark = "ok  "
        print(f"[{mark}] {probe.name:<22} {probe.detail}")
        if probe.hint and mark != "ok  ":
            print(f"       hint: {probe.hint}")
    return doctor_mod.exit_code(probes)


if __name__ == "__main__":
    raise SystemExit(main())
