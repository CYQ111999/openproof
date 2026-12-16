"""Batch-scan tests against real scans of real temporary fixtures.

Credential-looking literals are assembled at runtime so this file itself does
not trip OpenProof's own secret detector. Cases: multi-target aggregation,
per-target failure isolation, sequential == concurrent, worker cap, privacy
(no absolute path / no secret literal), deterministic exit codes, and zero
regression of single-project formats and hook/SARIF/baseline/PR/explain paths.
"""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from openproof import batch as batch_mod
from openproof import exit_codes as ec
from openproof.cli import main
from openproof.models import Finding, ScanResult


def _secret_literal() -> str:
    return "AKIA" + "ABCDEFGHIJKLMNOP"


def _finding_payload() -> str:
    return f'AWS_KEY = "{_secret_literal()}"\n'


class BatchFixtureTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="op-batch-test-")
        self.root = Path(self.tmp.name)
        self.clean = self._project("clean")
        (self.clean / "app.py").write_text("value = 1 + 1\n", encoding="utf-8")
        self.leak = self._project("leak")
        (self.leak / "leak.py").write_text(
            f'AWS_KEY = "{_secret_literal()}"\n', encoding="utf-8")
        self.leak2 = self.leak.parent / "leak2"
        self.leak2.mkdir()
        (self.leak2 / "config.py").write_text(
            f'api_key = "{_secret_literal()}"\n', encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def _project(self, name):
        path = self.root / name
        path.mkdir(parents=True, exist_ok=True)
        return path

    def _run(self, *argv):
        out, err = __import__("io").StringIO(), __import__("io").StringIO()
        with __import__("contextlib").redirect_stdout(out), \
             __import__("contextlib").redirect_stderr(err):
            rc = main(["batch", *[str(a) for a in argv]])
        return rc, out.getvalue(), err.getvalue()

    def _refs(self, *paths):
        return batch_mod.load_targets([str(p) for p in paths], None)

    # ------------------------------------------------------------------
    # Aggregation
    # ------------------------------------------------------------------
    def test_multi_target_summary_is_real(self):
        rc, raw, _ = self._run(self.leak, self.leak2, self.clean,
                               "--format", "json", "--workers", 2)
        self.assertEqual(rc, ec.FINDINGS)
        doc = __import__("json").loads(raw)
        self.assertEqual(doc["schema"], batch_mod.BATCH_SCHEMA)
        self.assertEqual(doc["summary"]["targets"], 3)
        self.assertEqual(doc["summary"]["scanned"], 3)
        self.assertEqual(doc["summary"]["errors"], 0)
        self.assertEqual(doc["summary"]["blocked"], 2)
        # leak2 has a real AWS key AND a generic secret-assignment rule.
        self.assertEqual(doc["summary"]["findings"], 3)
        self.assertEqual([t["target"]["id"] for t in doc["targets"]],
                         ["t01", "t02", "t03"])
        self.assertEqual([t["finding_count"] for t in doc["targets"]], [1, 2, 0])
        for target in doc["targets"]:
            for check in (target["result"]["checks"] or {}).values():
                for finding in check["findings"]:
                    self.assertIn("target", finding)
                    self.assertTrue(finding["target"]["fingerprint"])

    def test_all_clean_exits_zero(self):
        rc, raw, _ = self._run(self.clean, "--format", "json", "--workers", 1)
        doc = __import__("json").loads(raw)
        self.assertEqual(rc, ec.OK)
        self.assertEqual(doc["summary"]["overall_code"], ec.OK)
        self.assertEqual(doc["summary"]["clean"], 1)
        self.assertEqual(doc["summary"]["findings"], 0)

    def test_manifest_and_relative_entries_with_comments(self):
        manifest = self.root / "targets.txt"
        manifest.write_text(
            f"# one comment\n{self.leak}\n\n{self.clean}\n", encoding="utf-8")
        rc, raw, err = self._run("--targets", manifest, "--format", "json")
        doc = __import__("json").loads(raw)
        self.assertEqual(rc, ec.FINDINGS, err)
        self.assertEqual(doc["summary"]["targets"], 2)
        self.assertEqual(doc["targets"][0]["target"]["id"], "t01")

        relative = self.root / "rel"
        relative.mkdir()
        (relative / "src.py").write_text(_finding_payload(), encoding="utf-8")
        manifest2 = self.root / "rel-manifest.txt"
        manifest2.write_text("rel\n", encoding="utf-8")
        rc2, raw2, _ = self._run("--targets", manifest2, "--format", "json",
                                 "--fail-on", "none")
        doc2 = __import__("json").loads(raw2)
        self.assertEqual(rc2, ec.OK)
        self.assertEqual(doc2["targets"][0]["target"]["label"], "rel")
        self.assertEqual(doc2["targets"][0]["finding_count"], 1)

    # ------------------------------------------------------------------
    # Failure isolation
    # ------------------------------------------------------------------
    def test_invalid_and_non_directory_targets_do_not_stop_others(self):
        missing = self.root / "does-not-exist"
        as_file = self.root / "plain-file.txt"
        as_file.write_text("not a project\n", encoding="utf-8")
        rc, raw, _ = self._run(missing, as_file, self.leak, self.clean,
                               "--format", "json", "--workers", 4)
        doc = __import__("json").loads(raw)
        self.assertEqual(rc, ec.FINDINGS)
        self.assertEqual([t["status"] for t in doc["targets"]],
                         ["error", "error", "scanned", "scanned"])
        self.assertEqual([t["error_type"] for t in doc["targets"][:2]],
                         ["invalid-path", "not-a-directory"])
        self.assertEqual(doc["summary"]["errors"], 2)
        self.assertEqual(doc["targets"][2]["finding_count"], 1)

    def test_errors_only_exit_incomplete(self):
        rc, raw, _ = self._run(self.root / "missing-a", self.root / "missing-b",
                               "--format", "json")
        doc = __import__("json").loads(raw)
        self.assertEqual(rc, ec.INCOMPLETE)
        self.assertEqual(doc["summary"]["overall_code"], ec.INCOMPLETE)
        self.assertEqual(doc["summary"]["blocked"], 0)

    def test_scan_exception_becomes_recorded_error(self):
        real = batch_mod.run_scan
        def boom(path, **kwargs):
            if Path(path).name == "leak":
                raise RuntimeError("simulated crash")
            return real(path, **kwargs)
        with mock.patch.object(batch_mod, "run_scan", side_effect=boom):
            rc, raw, _ = self._run(self.leak, self.clean, "--format", "json",
                                   "--workers", 2)
        doc = __import__("json").loads(raw)
        self.assertEqual(rc, ec.INCOMPLETE)
        self.assertEqual(doc["targets"][0]["error_type"], "scan-failed")
        self.assertIn("simulated crash", doc["targets"][0]["error"])
        self.assertEqual(doc["targets"][1]["status"], "scanned")

    def test_timeout_becomes_recorded_error(self):
        real = batch_mod.run_scan
        def slow(path, **kwargs):
            if Path(path).name == "leak":
                import time
                time.sleep(3.0)
            return real(path, **kwargs)
        # 2s is above a real clean scan (~0.2s here) but below the injected
        # slow target, so only the slow target is marked as a timeout.
        with mock.patch.object(batch_mod, "run_scan", side_effect=slow):
            rc, raw, _ = self._run(self.leak, self.clean, "--format", "json",
                                   "--workers", 2, "--timeout", "2")
        doc = __import__("json").loads(raw)
        self.assertEqual(rc, ec.INCOMPLETE)
        self.assertEqual(doc["targets"][0]["error_type"], "timeout")
        self.assertIn("2", doc["targets"][0]["error"])
        self.assertEqual(doc["targets"][1]["status"], "scanned")

    # ------------------------------------------------------------------
    # Determinism and concurrency limits
    # ------------------------------------------------------------------
    def test_sequential_equals_concurrent(self):
        def outcome_view(raw):
            doc = __import__("json").loads(raw)
            return [{
                "id": t["target"]["id"],
                "fingerprint": t["target"]["fingerprint"],
                "status": t["status"],
                "error_type": t["error_type"],
                "gate": None if not t["gate"] else t["gate"]["code"],
                "count": t["finding_count"],
                "severity": t["by_severity"],
            } for t in doc["targets"]]
        _, seq, _ = self._run(self.leak, self.clean, self.leak2,
                              "--format", "json", "--workers", 1)
        _, con, _ = self._run(self.leak, self.clean, self.leak2,
                              "--format", "json", "--workers", 8)
        self.assertEqual(outcome_view(seq), outcome_view(con))

    def test_worker_cap(self):
        for invalid in (0, -1, 9, 100):
            rc, _, err = self._run(self.clean, "--workers", str(invalid))
            self.assertEqual(rc, ec.USAGE)
            self.assertIn("--workers", err)
        rc, _, err = self._run(self.clean, "--workers", "8", "--format", "json")
        self.assertEqual(rc, ec.OK, err)

    def test_usage_errors_have_distinct_code(self):
        rc, _, err = self._run("--format", "json")
        self.assertEqual(rc, ec.USAGE)
        self.assertIn("no targets", err)
        rc2, _, err2 = self._run(self.clean, "--timeout", "0")
        self.assertEqual(rc2, ec.USAGE)
        self.assertIn("--timeout", err2)

    # ------------------------------------------------------------------
    # Privacy
    # ------------------------------------------------------------------
    def test_no_absolute_paths_or_secret_literals_in_any_format(self):
        for fmt in ("text", "json", "explain", "sarif"):
            with self.subTest(format=fmt):
                rc, raw, err = self._run(self.leak, self.leak2,
                                         "--format", fmt, "--workers", 2)
                self.assertEqual(rc, ec.FINDINGS)
                self.assertNotIn(str(self.root), raw + err)
                self.assertNotIn(_secret_literal(), raw + err)
                self.assertNotIn(str(self.root), raw.replace("\\\\", "/") + err)

    def test_explain_and_sarif_keep_target_identity(self):
        _, raw, _ = self._run(self.leak, "--format", "explain", "--workers", 1)
        doc = __import__("json").loads(raw)
        exp = doc["targets"][0]["explain"]
        self.assertEqual(exp["schema"], "openproof.explain/1.0")
        self.assertEqual(exp["findings"][0]["target"]["id"], "t01")
        self.assertNotIn(str(self.root), raw)

        _, sarif_raw, _ = self._run(self.leak, self.clean,
                                    "--format", "sarif", "--workers", 2)
        sarif = __import__("json").loads(sarif_raw)
        self.assertEqual(sarif["version"], "2.1.0")
        self.assertEqual(len(sarif["runs"]), 2)
        self.assertEqual(sarif["runs"][0]["results"][0]["properties"]["openproofTarget"]["id"], "t01")
        self.assertEqual(sarif["properties"]["openproofBatch"]["summary"]["overall_code"], ec.FINDINGS)
        self.assertNotIn(str(self.root), sarif_raw)

    def test_output_file_has_no_absolute_path_in_confirmation(self):
        target = self.root / "summary.json"
        rc, raw, err = self._run(self.clean, "--format", "json",
                                 "--output", target)
        self.assertEqual(rc, ec.OK)
        self.assertNotIn(str(target), raw + err)
        self.assertNotIn(str(self.root), raw + err)
        self.assertTrue(target.is_file())
        self.assertEqual(__import__("json").loads(target.read_text(encoding="utf-8"))["schema"],
                         batch_mod.BATCH_SCHEMA)

    # ------------------------------------------------------------------
    # Zero regression of existing surfaces
    # ------------------------------------------------------------------
    def test_single_scan_formats_and_exit_codes_unchanged(self):
        cases = [
            (["scan", str(self.clean), "--format", "json", "--no-report",
              "--fail-on", "none"], ec.OK),
            (["scan", str(self.leak), "--format", "json", "--no-report",
              "--fail-on", "critical"], ec.FINDINGS),
            (["scan", str(self.leak), "--format", "explain", "--no-report",
              "--fail-on", "none"], ec.OK),
            (["scan", str(self.leak), "--format", "pr-comment", "--no-report",
              "--fail-on", "none"], ec.OK),
            (["scan", str(self.clean), "--sarif", str(self.root / "single.sarif"),
              "--no-report", "--fail-on", "none"], ec.OK),
            (["hook", "--repo", str(self.clean), "--fail-on", "none"], ec.OK),
        ]
        for argv, expected in cases:
            with self.subTest(argv=argv):
                out, err = __import__("io").StringIO(), __import__("io").StringIO()
                with __import__("contextlib").redirect_stdout(out), \
                     __import__("contextlib").redirect_stderr(err):
                    rc = main(argv)
                self.assertEqual(rc, expected, err.getvalue())

    def test_no_argument_regression(self):
        out, err = __import__("io").StringIO(), __import__("io").StringIO()
        with __import__("contextlib").redirect_stdout(out), \
             __import__("contextlib").redirect_stderr(err):
            rc = main([])
        self.assertEqual(rc, 0)
        self.assertIn("usage:", out.getvalue())

    def test_batch_does_not_mutate_result_models(self):
        # The injected `target` tag is a serialization-only key; core models
        # keep their stable field set for single-project consumers.
        self.assertNotIn("target", Finding.__dataclass_fields__)
        self.assertNotIn("target", ScanResult.__dataclass_fields__)
        refs = self._refs(self.leak)
        outcomes = batch_mod.run_batch(refs, workers=1, fail_on="critical")
        for field in ("tool", "category", "severity", "message"):
            self.assertIn(field, Finding.__dataclass_fields__)
        self.assertEqual(outcomes[0]["status"], "scanned")


if __name__ == "__main__":
    unittest.main()
