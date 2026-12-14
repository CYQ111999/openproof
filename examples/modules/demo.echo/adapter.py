#!/usr/bin/env python3
"""A minimal but real OpenProof module adapter.

It exists so the platform can be exercised end to end without installing
anything: it reads a text input, does one concrete check (TODO/FIXME markers),
writes an evidence artifact, and prints an ``openproof-adapter/1`` envelope on
stdout.

Everything it does is bounded: it reads only the inputs it was given, writes
only inside the run directory it was given, and never touches the subject.
"""

from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

MARKERS = ("TODO", "FIXME", "XXX")
NAMESPACE = "ext.demo.echo"


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def main(argv):
    if len(argv) < 3:
        print("usage: adapter.py <input-file> <run-dir>", file=sys.stderr)
        return 2
    source = Path(argv[1])
    run_dir = Path(argv[2])
    started = now()

    if not source.is_file():
        print(f"input not found: {source}", file=sys.stderr)
        return 2

    text = source.read_text(encoding="utf-8", errors="replace")
    hits = []
    for number, line in enumerate(text.splitlines(), start=1):
        for marker in MARKERS:
            if marker in line:
                hits.append({"file": source.name, "line": number,
                             "message": f"{marker} marker: {line.strip()[:80]}",
                             "severity": "LOW", "confidence": "high"})
                break

    artifact = run_dir / "markers.json"
    artifact.write_text(json.dumps(hits, indent=2), encoding="utf-8")
    digest = hashlib.sha256(artifact.read_bytes()).hexdigest()

    status = "WARNING" if hits else "PASS"
    envelope = {
        "schema": "openproof-adapter/1",
        "module_id": "demo.echo",
        "capability": "scan_markers",
        "transport": "subprocess",
        "status": status,
        "started_at": started,
        "finished_at": now(),
        "duration_ms": 0,
        "exit_code": 0,
        "timed_out": False,
        "rows": [{
            "key": f"{NAMESPACE}.markers",
            "title": "TODO / FIXME markers",
            "status": status,
            "count": len(hits),
            "summary": f"{len(hits)} marker(s) in {source.name}",
            "items": hits,
        }],
        "metrics": {"lines": len(text.splitlines()), "artifact_sha256": digest},
        "evidence": [{"type": "markers_json", "path": "markers.json", "redacted": True}],
        "error": None,
        "notes": ["演示模块：只读输入，只在 run_dir 内写文件"],
    }
    print(json.dumps(envelope, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
