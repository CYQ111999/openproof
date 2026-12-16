"""Local history / trend tests against real scans of real fixtures.

Credential-looking literals are assembled at runtime so this file itself does
not trip OpenProof's own detector. Cases: real record/aggregate, privacy with
--include-path input, atomic write, corrupt-record degradation, explicit-only
opt-in, empty history, determinism, clear, and zero side effects on
scan/batch/explain/SARIF.
"""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from openproof import exit_codes as ec
from openproof import history as history_mod
from openproof.cli import main
from openproof.sarif import SARIF_SCHEMA


AWS = "AKIA" + "ABCDEFGHIJKLMNOP"


def run_cli(argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        try:
            rc = main(argv)
        except SystemExit as exc:  # argparse-level errors
            rc = int(exc.code or 0)
    return rc, out.getvalue(), err.getvalue()


class HistoryFixtureTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="op-history-test-")
        self.root = Path(self.tmp.name)
        self.clean = self._project("clean")
        (self.clean / "app.py").write_text("value = 1 + 1\n", encoding="utf-8")
        self.leak = self._project("leak")
        (self.leak / "leak.py").write_text(
            f'AWS_KEY = "{AWS}"\n', encoding="utf-8")
        self.history_dir = self.root / "hist"

    def tearDown(self):
        self.tmp.cleanup()

    def _project(self, name):
        path = self.root / name
        path.mkdir(parents=True, exist_ok=True)
        return path

    def _scan_json(self, project, name, *extra):
        target = self.root / name
        rc, out, _ = run_cli([
            "scan", str(project), "--format", "json", "--no-report",
            "--fail-on", "none", *[str(a) for a in extra],
        ])
        self.assertEqual(rc, ec.OK)
        target.write_text(out, encoding="utf-8")
        return target

    def _batch_json(self):
        target = self.root / "batch.json"
        rc, out, _ = run_cli([
            "batch", str(self.clean), str(self.leak), str(self.root / "missing"),
            "--format", "json", "--workers", "2", "--fail-on", "none",
        ])
        self.assertEqual(rc, ec.INCOMPLETE)
        target.write_text(out, encoding="utf-8")
        return target

    def _record(self, *inputs, extra=()):
        argv = ["history", "record"]
        for item in inputs:
            argv.extend(["--from", str(item)])
        argv.extend(["--dir", str(self.history_dir), *[str(a) for a in extra]])
        return run_cli(argv)

    def _aggregate(self, *extra):
        return run_cli(["history", "aggregate", "--dir", str(self.history_dir),
                        *[str(a) for a in extra]])

    # ------------------------------------------------------------------
    # Real records and aggregation
    # ------------------------------------------------------------------
    def test_record_and_aggregate_real_scan_and_batch(self):
        scan = self._scan_json(self.leak, "leak-report.json")
        batch = self._batch_json()
        rc, out, err = self._record(scan, batch)
        self.assertEqual(rc, ec.OK, err)
        self.assertIn("local history record(s) appended", out)
        records, skipped = history_mod.load_records(self.history_dir)
        self.assertEqual(len(records), 4)  # 1 scan + 3 batch targets
        self.assertEqual(skipped, 0)
        self.assertTrue(all(r["schema"] == history_mod.HISTORY_SCHEMA for r in records))
        self.assertTrue(all(r["gate"]["code"] is not None for r in records))
        self.assertTrue(all(r["target"]["fingerprint"] for r in records))

        rc, out, err = self._aggregate()
        self.assertEqual(rc, ec.OK, err)
        doc = json.loads(out)
        self.assertEqual(doc["schema"], history_mod.TRENDS_SCHEMA)
        self.assertEqual(doc["source_count"], 4)
        self.assertEqual(doc["skipped_records"], 0)
        self.assertEqual(len(doc["timeline"]), 4)
        self.assertEqual(len(doc["targets"]), 4)
        # Two real CRITICAL findings: one from the single scan, one from batch.
        self.assertEqual(doc["severity_distribution"]["CRITICAL"], 2)
        self.assertTrue(any(r["rule_id"].endswith("/aws_access_key")
                            for r in doc["rules_top"]))
        self.assertTrue(any(t["error_type"] == "invalid-path"
                            for t in doc["timeline"]))

    def test_aggregate_is_deterministic(self):
        scan = self._scan_json(self.leak, "leak-report.json")
        self._record(scan)
        _, first, _ = self._aggregate()
        _, second, _ = self._aggregate()
        self.assertEqual(first, second)

    def test_explain_document_records_without_side_effects(self):
        rc, out, _ = run_cli([
            "scan", str(self.leak), "--format", "explain", "--no-report",
            "--fail-on", "none",
        ])
        self.assertEqual(rc, ec.OK)
        explain = self.root / "explain.json"
        explain.write_text(out, encoding="utf-8")
        sarif = self.root / "scan.sarif"
        rc, _, _ = run_cli([
            "scan", str(self.leak), "--format", "text", "--no-report",
            "--fail-on", "none", "--sarif", str(sarif),
        ])
        self.assertEqual(rc, ec.OK)
        sarif_doc = json.loads(sarif.read_text(encoding="utf-8"))
        self.assertEqual(sarif_doc["$schema"], SARIF_SCHEMA)

        before = sarif.read_bytes()
        self._record(explain)
        self.assertEqual(sarif.read_bytes(), before)  # no history side effect
        _, raw, _ = self._aggregate()
        doc = json.loads(raw)
        self.assertEqual(doc["source_count"], 1)
        self.assertEqual(doc["severity_distribution"]["CRITICAL"], 1)
        self.assertTrue(any(t["source"]["kind"] == "explain"
                            for t in doc["timeline"]))

    # ------------------------------------------------------------------
    # Privacy
    # ------------------------------------------------------------------
    def test_history_has_no_absolute_paths_or_secret_literals(self):
        # --include-path puts absolute paths in the input on purpose; history
        # must sanitize them again before persisting anything.
        scan = self._scan_json(self.leak, "leak-report.json", "--include-path")
        batch = self._batch_json()
        rc, out, err = self._record(scan, batch)
        self.assertEqual(rc, ec.OK, err)
        for text in (out, err, (self.history_dir / "records.jsonl").read_text(encoding="utf-8")):
            self.assertNotIn(str(self.root).replace("/", "\\"), text)
            self.assertNotIn(str(self.root), text)
            self.assertNotIn(AWS, text)
        rc, raw, err = self._aggregate()
        self.assertEqual(rc, ec.OK, err)
        self.assertNotIn(str(self.root), raw)
        self.assertNotIn(AWS, raw)
        self.assertTrue(all("<redacted" in t["target"]["label"]
                            for t in json.loads(raw)["timeline"]))

    # ------------------------------------------------------------------
    # Atomic writes and degraded input
    # ------------------------------------------------------------------
    def test_atomic_write_failure_leaves_history_untouched(self):
        scan = self._scan_json(self.leak, "leak-report.json")
        self._record(scan)
        target = self.history_dir / "records.jsonl"
        before = target.read_bytes()
        with mock.patch.object(history_mod, "_atomic_write",
                               side_effect=OSError("staged write failed")):
            rc, _, err = self._record(scan)
        self.assertEqual(rc, ec.REPORT_FAILED)
        self.assertIn("could not write history", err)
        self.assertEqual(target.read_bytes(), before)
        self.assertEqual(len(history_mod.load_records(self.history_dir)[0]), 1)

    def test_corrupt_records_are_counted_not_fatal(self):
        scan = self._scan_json(self.leak, "leak-report.json")
        self._record(scan)
        target = self.history_dir / "records.jsonl"
        with target.open("a", encoding="utf-8") as handle:
            handle.write("{this is not json}\n")
            handle.write('{"schema":"foreign/1.0"}\n')
        rc, raw, err = self._aggregate()
        self.assertEqual(rc, ec.OK, err)
        doc = json.loads(raw)
        self.assertEqual(doc["skipped_records"], 2)
        self.assertEqual(doc["source_count"], 1)

    def test_empty_history_is_honest(self):
        rc, raw, err = self._aggregate()
        self.assertEqual(rc, ec.OK, err)
        doc = json.loads(raw)
        self.assertEqual(doc["source_count"], 0)
        self.assertEqual(doc["timeline"], [])
        self.assertEqual(doc["rules_top"], [])
        self.assertEqual(doc["targets"], [])
        self.assertEqual(sum(doc["severity_distribution"].values()), 0)

    # ------------------------------------------------------------------
    # Explicit opt-in, clear and usage
    # ------------------------------------------------------------------
    def test_scan_and_batch_do_not_create_history_by_default(self):
        cwd_before = list(Path.cwd().glob(".workbench/history/*"))
        run_cli(["scan", str(self.leak), "--format", "json", "--no-report",
                 "--fail-on", "none"])
        run_cli(["batch", str(self.clean), "--format", "json", "--fail-on", "none"])
        self.assertFalse((self.root / ".workbench").exists())
        self.assertFalse((self.leak / ".workbench").exists())
        self.assertEqual(list(Path.cwd().glob(".workbench/history/*")), cwd_before)

    def test_clear_requires_yes_and_is_reversible_only_by_new_records(self):
        scan = self._scan_json(self.leak, "leak-report.json")
        self._record(scan)
        target = self.history_dir / "records.jsonl"
        self.assertTrue(target.is_file())
        rc, _, err = run_cli(["history", "clear", "--dir", str(self.history_dir)])
        self.assertEqual(rc, ec.USAGE)
        self.assertIn("--yes", err)
        self.assertTrue(target.is_file())
        rc, out, _ = run_cli(["history", "clear", "--dir", str(self.history_dir),
                              "--yes"])
        self.assertEqual(rc, ec.OK)
        self.assertIn("cleared", out)
        self.assertFalse(target.exists())
        rc, raw, _ = self._aggregate()
        self.assertEqual(json.loads(raw)["source_count"], 0)

    def test_invalid_input_is_usage_error(self):
        bad = self.root / "not-openproof.json"
        bad.write_text('{"hello":"world"}\n', encoding="utf-8")
        rc, _, err = self._record(bad)
        self.assertEqual(rc, ec.USAGE)
        self.assertIn("unrecognized document", err)
        rc, _, err = run_cli(["history", "record", "--from", str(bad),
                              "--dir", str(self.history_dir), "--fail-on", "bogus"])
        self.assertEqual(rc, ec.USAGE)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
