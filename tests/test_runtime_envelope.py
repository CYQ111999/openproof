"""The adapter envelope: what a module is allowed to say, and what it is not.

The three rejections that matter are impersonation (module_id mismatch),
namespace escape (a row key outside ``ext.<id>``) and evidence pointing outside
the run directory. All three must raise, never "drop the row and carry on".
"""

import pytest

from openproof.models import CheckResult, CheckStatus, ScanResult, ToolInfo
from openproof.runtime.envelope import (
    ENVELOPE_SCHEMA,
    EnvelopeError,
    from_scan_result,
    parse,
    synthesize_error,
)

MODULE, CAP, NS = "demo.check", "scan", "ext.demo.check"


def payload(**overrides):
    data = {
        "schema": ENVELOPE_SCHEMA,
        "module_id": MODULE,
        "capability": CAP,
        "transport": "subprocess",
        "status": "WARNING",
        "started_at": "2026-01-01T00:00:00Z",
        "finished_at": "2026-01-01T00:00:01Z",
        "duration_ms": 1000,
        "exit_code": 0,
        "timed_out": False,
        "rows": [
            {
                "key": NS + ".todos",
                "title": "TODO markers",
                "status": "WARNING",
                "count": 1,
                "items": [{"message": "TODO", "file": "a.py", "line": 3,
                           "severity": "LOW"}],
            }
        ],
        "metrics": {"files": 1},
        "evidence": [{"path": "todo.json", "type": "json"}],
        "error": None,
        "notes": ["scanned 1 file"],
    }
    data.update(overrides)
    return data


def parse_ok(**overrides):
    return parse(payload(**overrides), module_id=MODULE, capability=CAP, namespace=NS)


def test_valid_envelope_round_trips():
    env = parse_ok()
    assert env.status is CheckStatus.WARNING
    assert env.rows[0].key == NS + ".todos"
    assert env.total_items() == 1
    again = type(env).from_dict(env.to_dict())
    assert again.to_dict() == env.to_dict()


def test_row_key_may_equal_the_namespace():
    raw = payload(rows=[{"key": NS, "title": "t", "status": "PASS"}])
    env = parse(raw, module_id=MODULE, capability=CAP, namespace=NS)
    assert env.rows[0].key == NS


@pytest.mark.parametrize("bad_key", ["secrets", "ext.other.mod.x", "ext.demo", NS + "x"])
def test_row_key_outside_namespace_is_rejected(bad_key):
    raw = payload(rows=[{"key": bad_key, "title": "t", "status": "PASS"}])
    with pytest.raises(EnvelopeError):
        parse(raw, module_id=MODULE, capability=CAP, namespace=NS)


def test_module_cannot_answer_a_different_question():
    raw = payload(module_id="other.module")
    with pytest.raises(EnvelopeError):
        parse(raw, module_id=MODULE, capability=CAP, namespace=NS)


def test_capability_must_match_the_one_invoked():
    raw = payload(capability="other_cap")
    with pytest.raises(EnvelopeError):
        parse(raw, module_id=MODULE, capability=CAP, namespace=NS)


def test_schema_is_checked():
    with pytest.raises(EnvelopeError):
        parse_ok(schema="openproof-adapter/2")


@pytest.mark.parametrize("status", ["", "OK", "SUCCESS", "pass_"])
def test_unknown_status_is_rejected(status):
    with pytest.raises(EnvelopeError):
        parse_ok(status=status)


def test_unknown_row_status_is_rejected():
    raw = payload(rows=[{"key": NS + ".x", "title": "t", "status": "OK"}])
    with pytest.raises(EnvelopeError):
        parse(raw, module_id=MODULE, capability=CAP, namespace=NS)


def test_negative_count_is_rejected():
    raw = payload(rows=[{"key": NS + ".x", "title": "t", "status": "PASS", "count": -1}])
    with pytest.raises(EnvelopeError):
        parse(raw, module_id=MODULE, capability=CAP, namespace=NS)


def test_count_defaults_to_the_number_of_items():
    raw = payload(rows=[{"key": NS + ".x", "title": "t", "status": "WARNING",
                         "items": [{"message": "a"}, {"message": "b"}]}])
    env = parse(raw, module_id=MODULE, capability=CAP, namespace=NS)
    assert env.rows[0].count == 2


def test_item_without_message_is_rejected():
    raw = payload(rows=[{"key": NS + ".x", "title": "t", "status": "WARNING",
                         "items": [{"message": "   "}]}])
    with pytest.raises(EnvelopeError):
        parse(raw, module_id=MODULE, capability=CAP, namespace=NS)


def test_item_severity_must_be_known():
    raw = payload(rows=[{"key": NS + ".x", "title": "t", "status": "WARNING",
                         "items": [{"message": "a", "severity": "APOCALYPTIC"}]}])
    with pytest.raises(EnvelopeError):
        parse(raw, module_id=MODULE, capability=CAP, namespace=NS)


@pytest.mark.parametrize("path", ["/etc/passwd", "..\\evil", "a/../../b", ""])
def test_evidence_path_must_stay_inside_run_dir(path):
    with pytest.raises(EnvelopeError):
        parse_ok(evidence=[{"path": path}])


def test_synthesized_error_has_no_rows_and_says_error():
    env = synthesize_error(module_id=MODULE, capability=CAP, transport="subprocess",
                          error="timeout after 30s", exit_code=-1, timed_out=True)
    assert env.status is CheckStatus.ERROR
    assert env.rows == ()
    assert env.timed_out is True
    assert "timeout" in env.error


def test_extra_item_fields_are_preserved_under_extra():
    raw = payload(rows=[{"key": NS + ".x", "title": "t", "status": "WARNING",
                         "items": [{"message": "a", "evidence": "abc"}]}])
    env = parse(raw, module_id=MODULE, capability=CAP, namespace=NS)
    assert env.rows[0].items[0].extra == {"evidence": "abc"}


def test_from_scan_result_prefixes_rows_with_the_module_namespace():
    checks = {
        "secrets": CheckResult(key="secrets", title="Secrets",
                               status=CheckStatus.WARNING,
                               tool=ToolInfo(name="gitleaks", available=True)),
    }
    result = ScanResult(project_path="/tmp/x", checks=checks)
    env = from_scan_result(result, module_id="verify.builtin")
    assert env.rows[0].key == "ext.verify.builtin.secrets"
    assert env.transport == "in_process"
    # The declared namespace must accept its own rows.
    reparsed = parse(env.to_dict(), module_id="verify.builtin", capability="scan",
                     namespace="ext.verify.builtin")
    assert reparsed.rows[0].key == "ext.verify.builtin.secrets"
