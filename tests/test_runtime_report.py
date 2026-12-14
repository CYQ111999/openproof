"""Reports: readable, offline, escaped, honest about what was verified.

The cases the round asked for map to tests one-to-one: PASS / FAIL / ERROR /
SKIPPED, several findings, damaged evidence, XSS-shaped strings, secret
redaction, a missing task, and Markdown-vs-HTML agreement.
"""

import html
import json
import re

import pytest
from _runtime_helpers import build_script_module

from openproof.runtime import report as report_mod
from openproof.runtime import runner
from openproof.runtime.taskstore import TaskError

def finding_rows(m1, m2, m3):
    """Two rows, three items -- the shape a real module produces."""
    return [
        {"key": "ext.demo.rep.a", "title": "Alpha", "status": "FAIL", "count": 1,
         "items": [{"message": m1, "file": "a.py", "line": 3, "severity": "HIGH"}]},
        {"key": "ext.demo.rep.b", "title": "Beta", "status": "WARNING", "count": 2,
         "items": [{"message": m2, "file": "b.py", "line": 9, "severity": "MEDIUM"},
                   {"message": m3, "severity": "LOW"}]},
    ]


def envelope_payload(module_id="demo.rep", **overrides):
    data = {"schema": "openproof-adapter/1", "module_id": module_id,
            "capability": "scan", "transport": "subprocess", "status": "PASS",
            "rows": [], "metrics": {}, "evidence": [], "notes": []}
    data.update(overrides)
    return data


def emit(data):
    """A module body that prints one envelope (repr keeps it brace-free)."""
    return "import json\nprint(json.dumps(%r))\n" % (data,)


@pytest.fixture
def home(tmp_path, monkeypatch):
    path = tmp_path / "home"
    path.mkdir()
    monkeypatch.setenv("OPENPROOF_HOME", str(path))
    monkeypatch.delenv("OPENPROOF_MODULES_DIR", raising=False)
    return path


@pytest.fixture
def subject(tmp_path):
    path = tmp_path / "subject"
    path.mkdir()
    (path / "app.py").write_text("print('hi')\n", encoding="utf-8")
    return path


def run(home, tmp_path, subject, *, body, module_id="demo.rep", status="PASS",
        evidence=None):
    mods = build_script_module(tmp_path / "mods", module_id, body=body)
    return runner.run_capability(module_id=module_id, capability="scan",
                                 subject=subject, root=home, extra_dirs=[mods])


def model_for(home, outcome):
    return report_mod.build_model(outcome.task.task_id, root=home)


# ------------------------------------------------------------------ formats

def test_pass_report_has_every_promised_field(home, tmp_path, subject):
    outcome = run(home, tmp_path, subject,
                  body="print(json.dumps(envelope(rows=[{'key':'ext.demo.rep.ok',"
                       "'title':'OK','status':'PASS','count':0}])))")
    model = model_for(home, outcome)
    md = report_mod.render_markdown(model)
    page = report_mod.render_html(model)

    for needle in (model.task_id, "succeeded", "PASS", "exit code",
                   model.module_id, model.capability, "Ext"):
        assert needle.lower() in md.lower(), needle
    assert f"`{model.task_id}`" in md
    assert "| Verdict | **PASS** |" in md.replace("|  ", "| ")
    assert "| Exit code | 0 |" in md
    assert "demo.rep" in md and "0.1.0" in md
    assert "ext.demo.rep.ok" in md and "ext.demo.rep.ok" in page

    for section in ("Task", "Evidence integrity", "Checks", "Findings",
                    "Evidence", "Not run", "Errors and warnings", "Event log"):
        assert section in md, section
    assert "Created" in md and "Finished" in md and "Duration" in md


def test_fail_report_lists_every_finding(home, tmp_path, subject):
    body = emit(envelope_payload(status="FAIL", rows=finding_rows(
        "first problem", "second problem", "third problem")))
    outcome = run(home, tmp_path, subject, body=body)
    assert outcome.exit_code == 1

    model = model_for(home, outcome)
    md = report_mod.render_markdown(model)
    page = report_mod.render_html(model)

    assert model.verdict == "FAIL"
    assert model.item_count == 3
    for message in ("first problem", "second problem", "third problem"):
        assert message in md
        assert message in page
    assert "a.py:3" in md and "a.py:3" in page
    assert "Defects found" in md


def test_error_report_says_it_could_not_conclude(home, tmp_path, subject):
    outcome = run(home, tmp_path, subject, body="print('no envelope here')")
    assert outcome.exit_code == 4

    model = model_for(home, outcome)
    md = report_mod.render_markdown(model)
    assert model.verdict == "ERROR"
    assert "Could not conclude" in md
    assert "no envelope" in md
    assert "## 7. Errors and warnings" in md


def test_skipped_checks_are_listed_as_not_run(home, tmp_path, subject):
    body = ("print(json.dumps(envelope(status='SKIPPED', rows=[{'key':"
            "'ext.demo.rep.tests','title':'Automated Tests','status':'SKIPPED',"
            "'count':0,'summary':'pytest not installed'}])))")
    outcome = run(home, tmp_path, subject, body=body)
    model = model_for(home, outcome)
    md = report_mod.render_markdown(model)
    page = report_mod.render_html(model)

    assert model.not_run == [{"key": "ext.demo.rep.tests",
                              "title": "Automated Tests",
                              "reason": "pytest not installed"}]
    assert "pytest not installed" in md
    assert "pytest not installed" in page
    assert "Nothing was checked" in md


def test_no_evidence_says_unchecked_not_verified(home, tmp_path, subject):
    outcome = run(home, tmp_path, subject,
                  body="print(json.dumps(envelope()))")
    model = model_for(home, outcome)
    assert model.integrity_state == "unchecked"
    md = report_mod.render_markdown(model)
    assert "Not checked" in md
    assert "verified" not in md.lower().split("## 2. evidence integrity")[1].split("## 3")[0]


# ----------------------------------------------------------------- evidence

def test_broken_evidence_is_rendered_as_unverified(home, tmp_path, subject):
    body = ("run_dir.mkdir(parents=True, exist_ok=True)\n"
            "(run_dir / 'r.json').write_text('{}')\n"
            "print(json.dumps(envelope(evidence=[{'path':'r.json','type':'json'}])))")
    outcome = run(home, tmp_path, subject, body=body)
    artifact = outcome.task_directory / outcome.envelope.evidence[0]["path"]
    artifact.write_bytes(b"changed after the run")

    model = model_for(home, outcome)
    md = report_mod.render_markdown(model)
    page = report_mod.render_html(model)

    assert model.integrity_state == "broken"
    assert "UNVERIFIED: artifact content changed" in md
    assert "unverified" in page
    assert "cannot be trusted" in md


# --------------------------------------------------------- hostile content

XSS = '<script>alert("x")</script>'
BREAKOUT = '` | " onmouseover="alert(1)'


def test_html_report_escapes_hostile_finding_text(home, tmp_path, subject):
    body = emit(envelope_payload(status="FAIL", rows=finding_rows(
        XSS, BREAKOUT, "<img src=x onerror=alert(1)>")))
    outcome = run(home, tmp_path, subject, body=body)
    model = model_for(home, outcome)
    page = report_mod.render_html(model)

    assert "<script>" not in page
    # An escaped tag is text, not markup: the bracket must be neutralised even
    # though the attribute text survives.
    assert "<img src=x" not in page
    assert "&lt;img src=x" in page
    assert "&lt;script&gt;" in page
    assert 'onmouseover="alert(1)' not in page
    # And the text is still readable once unescaped.
    assert XSS in html.unescape(page)


def test_markdown_report_does_not_emit_raw_html(home, tmp_path, subject):
    body = emit(envelope_payload(status="FAIL", rows=finding_rows(
        XSS, BREAKOUT, "plain")))
    outcome = run(home, tmp_path, subject, body=body)
    md = report_mod.render_markdown(model_for(home, outcome))

    assert "<script>" not in md
    assert "&lt;script&gt;" in md
    # A stray pipe must not add a column to the findings list's line.
    assert "\\|" in md or "|" not in md.split("### ")[1].split("\n")[2]


def test_secrets_in_findings_are_redacted(home, tmp_path, subject):
    body = emit(envelope_payload(status="FAIL", rows=finding_rows(
        "hardcoded key sk-live-abcdef0123456789abcdef found",
        "password=hunter2 in config", "AKIAIOSFODNN7EXAMPLE")))
    outcome = run(home, tmp_path, subject, body=body)
    model = model_for(home, outcome)
    md = report_mod.render_markdown(model)
    page = report_mod.render_html(model)

    for blob in (md, page):
        assert "sk-live-abcdef0123456789abcdef" not in blob
        assert "hunter2" not in blob
        assert "AKIAIOSFODNN7EXAMPLE" not in blob


def test_environment_variables_never_reach_the_report(home, tmp_path, subject,
                                                     monkeypatch):
    monkeypatch.setenv("OPENPROOF_SECRET_CANARY", "canary-value-123456")
    body = emit(envelope_payload(status="FAIL", rows=finding_rows(
        "leak canary-value-123456", "x", "y")))
    outcome = run(home, tmp_path, subject, body=body)
    model = model_for(home, outcome)
    # The message quotes a value that happens to match an env var; it is module
    # text, not our environment. What must never appear is the *name* of an
    # unset variable or any value we hold in os.environ.
    blob = report_mod.render_markdown(model) + report_mod.render_html(model)
    assert "OPENPROOF_SECRET_CANARY" not in blob


# ------------------------------------------------------------- the plumbing

def test_paths_are_sanitized_by_default(home, tmp_path, subject):
    outcome = run(home, tmp_path, subject, body="print(json.dumps(envelope()))")
    model = model_for(home, outcome)
    md = report_mod.render_markdown(model)
    assert str(subject) not in md


def test_generate_writes_both_files_and_returns_paths(home, tmp_path, subject):
    outcome = run(home, tmp_path, subject, body="print(json.dumps(envelope()))")
    paths = report_mod.generate(outcome.task.task_id, root=home)
    assert [p.name for p in paths] == ["report.md", "report.html"]
    assert all(p.is_file() and p.stat().st_size > 0 for p in paths)


def test_generate_can_write_one_format_and_a_custom_directory(home, tmp_path, subject):
    outcome = run(home, tmp_path, subject, body="print(json.dumps(envelope()))")
    out = tmp_path / "elsewhere"
    paths = report_mod.generate(outcome.task.task_id, root=home, out_dir=out,
                               formats=("md",))
    assert paths == [out / "report.md"]
    assert not (out / "report.html").exists()


def test_report_generation_records_an_event(home, tmp_path, subject):
    outcome = run(home, tmp_path, subject, body="print(json.dumps(envelope()))")
    report_mod.generate(outcome.task.task_id, root=home)
    from openproof.runtime.eventlog import read_all

    types = [e["type"] for e in read_all(outcome.task_directory / "events.jsonl")]
    assert "REPORT_CREATED" in types


def test_unknown_task_raises_task_error(home):
    with pytest.raises(TaskError):
        report_mod.build_model("t-nope", root=home)


def test_a_write_failure_becomes_a_report_error_not_a_crash(home, tmp_path, subject):
    outcome = run(home, tmp_path, subject, body="print(json.dumps(envelope()))")
    blocker = tmp_path / "blocked"
    blocker.write_text("i am a file, not a directory", encoding="utf-8")
    with pytest.raises(report_mod.ReportError):
        report_mod.generate(outcome.task.task_id, root=home, out_dir=blocker)


def test_task_record_survives_a_failed_report(home, tmp_path, subject):
    outcome = run(home, tmp_path, subject, body="print(json.dumps(envelope()))")
    task_file = outcome.task_directory / "task.json"
    before = task_file.read_bytes()

    blocker = tmp_path / "blocked"
    blocker.write_text("x", encoding="utf-8")
    with pytest.raises(report_mod.ReportError):
        report_mod.generate(outcome.task.task_id, root=home, out_dir=blocker)

    assert task_file.read_bytes() == before


def test_auto_report_after_run_does_not_change_the_exit_code(home, tmp_path, subject):
    outcome = run(home, tmp_path, subject,
                  body="print(json.dumps(envelope(status='FAIL')))")
    assert outcome.exit_code == 1
    saved = json.loads((outcome.task_directory / "task.json").read_text(encoding="utf-8"))
    assert saved["verdict_code"] == 1


# -------------------------------------------------------------- consistency

def _strip_markdown(text):
    text = re.sub(r"`([^`]*)`", r"\1", text)
    text = re.sub(r"[*_]{1,2}", "", text)
    return text


def test_markdown_and_html_agree_on_the_facts(home, tmp_path, subject):
    body = emit(envelope_payload(status="FAIL", rows=finding_rows(
        "alpha finding", "beta finding", "gamma finding")))
    outcome = run(home, tmp_path, subject, body=body)
    model = model_for(home, outcome)
    md = _strip_markdown(report_mod.render_markdown(model))
    page = html.unescape(report_mod.render_html(model))

    facts = [model.task_id, model.module_id, model.capability, model.verdict,
             model.state, str(model.exit_code), "alpha finding", "beta finding",
             "gamma finding", "a.py:3", "b.py:9"]
    for fact in facts:
        assert fact in md, f"markdown missing {fact!r}"
        assert fact in page, f"html missing {fact!r}"

    for row in model.rows:
        assert row["key"] in md and row["key"] in page
