"""Shared helpers for the runtime (W0 platform) tests.

Named with a leading underscore and a specific name on purpose: ``conftest`` is
not unique across this repository (``fixtures/sample-project/conftest.py``
exists too), so importing helpers *from conftest* breaks as soon as collection
order changes.

Kept deliberately small: a manifest builder that produces something that
validates cleanly, plus a writer that puts it on disk. Each test overrides
exactly the one field it is about, so a failure names its own rule.
"""

import json
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def manifest_dict(**overrides):
    """A manifest that passes every rule; override one key per test."""
    data = {
        "schema": "openproof.module/1",
        "id": "demo.check",
        "name": "Demo check",
        "version": "0.1.0",
        "kind": "out_of_process",
        "trust": "builtin",
        "checks_namespace": "ext.demo.check",
        "runtime": {"executable": sys.executable},
        "capabilities": [
            {
                "name": "scan",
                "transport": "subprocess",
                "command": ["{runtime.executable}", "{module.dir}/adapter.py"],
                "timeout_s": 30,
            }
        ],
        "permissions": {},
        "license": {"spdx": "Apache-2.0"},
    }
    data.update(overrides)
    return data


def capability(**overrides):
    data = {
        "name": "scan",
        "transport": "subprocess",
        "command": ["{runtime.executable}", "{module.dir}/adapter.py"],
        "timeout_s": 30,
    }
    data.update(overrides)
    return data


def write_module(directory, *, payload=None, **overrides):
    """Write ``<directory>/openproof.module.json`` and return the directory."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    data = payload if payload is not None else manifest_dict(**overrides)
    (directory / "openproof.module.json").write_text(
        json.dumps(data, indent=2), encoding="utf-8"
    )
    return directory


def process_alive(pid):
    """True if ``pid`` is still running. Uses a portable, read-only check."""
    if pid <= 0:
        return False
    if os.name == "nt":
        import subprocess

        result = subprocess.run(
            ["tasklist", "/FI", "PID eq %d" % pid, "/NH", "/FO", "CSV"],
            capture_output=True, text=True, timeout=60,
        )
        return '"%d"' % pid in result.stdout
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


ADAPTER_TEMPLATE = """
import json, sys
from pathlib import Path

run_dir = Path(sys.argv[1])

def envelope(**overrides):
    data = {{
        "schema": "{schema}",
        "module_id": "{module_id}",
        "capability": "scan",
        "transport": "subprocess",
        "status": "PASS",
        "rows": [],
        "metrics": {{}},
        "evidence": [],
        "notes": [],
    }}
    data.update(overrides)
    return data

{body}
"""


def build_script_module(root, module_id, *, body="print(json.dumps(envelope()))",
                        timeout_s=30, schema="openproof-adapter/1"):
    """A subprocess module whose adapter body is inlined. Returns the module root."""
    directory = Path(root) / module_id
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "adapter.py").write_text(
        ADAPTER_TEMPLATE.format(schema=schema, module_id=module_id, body=body),
        encoding="utf-8",
    )
    write_module(directory, payload=manifest_dict(
        id=module_id,
        checks_namespace="ext." + module_id,
        capabilities=[{
            "name": "scan",
            "transport": "subprocess",
            "command": ["{runtime.executable}", "{module.dir}/adapter.py", "{run_dir}"],
            "timeout_s": timeout_s,
        }],
    ))
    return Path(root)
