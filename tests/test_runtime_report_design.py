"""The design system and the redesigned report surface.

These tests exist because the visual language is now a *shared contract*: the
workbench, the task list and the evidence browser will all import
``openproof.runtime.design``, so the shell must be offline, script-free and
stable, and the report must keep three separate readings that a later page
cannot accidentally merge.
"""

import re

import pytest
from _runtime_helpers import build_script_module

from openproof.runtime import design
from openproof.runtime import report as report_mod
from openproof.runtime import runner

RICH_BODY = """\
(run_dir / 'artifact.json').write_text('{"checked": 3}')
print(json.dumps({
    "schema": "openproof-adapter/1",
    "module_id": "demo.ui",
    "capability": "scan",
    "transport": "subprocess",
    "status": "FAIL",
    "rows": [
        {"key": "ext.demo.ui.pass", "title": "Alpha", "status": "PASS", "count": 0},
        {"key": "ext.demo.ui.fail", "title": "Beta", "status": "FAIL", "count": 2,
         "items": [{"message": "boom", "file": "a.py", "line": 4, "severity": "HIGH"},
                   {"message": "bang", "file": "b.py", "line": 9, "severity": "LOW"}]},
        {"key": "ext.demo.ui.warn", "title": "Gamma", "status": "WARNING", "count": 1,
         "items": [{"message": "hmm", "severity": "MEDIUM"}]},
        {"key": "ext.demo.ui.skip", "title": "Delta", "status": "SKIPPED", "count": 0,
         "summary": "no toolchain"},
        {"key": "ext.demo.ui.err", "title": "Epsilon", "status": "ERROR", "count": 0},
    ],
    "evidence": [{"path": "artifact.json", "type": "json"}],
}))
"""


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


def run(home, tmp_path, subject, *, body, module_id="demo.ui"):
    mods = build_script_module(tmp_path / "mods", module_id, body=body)
    return runner.run_capability(module_id=module_id, capability="scan",
                                 subject=subject, root=home, extra_dirs=[mods])


def rich_report(home, tmp_path, subject):
    """A run that exercises every status, a finding and one evidence artifact."""
    outcome = run(home, tmp_path, subject, body=RICH_BODY)
    model = report_mod.build_model(outcome.task.task_id, root=home)
    return outcome, model, report_mod.render_html(model), report_mod.render_markdown(model)


# --------------------------------------------------------------- the shell

def test_shell_is_offline_and_script_free(home, tmp_path, subject):
    _, _, page, _ = rich_report(home, tmp_path, subject)
    assert "<script" not in page.lower()
    assert "<link" not in page.lower()
    assert "<iframe" not in page.lower()
    assert "http://" not in page and "https://" not in page
    assert "@import" not in page
    # Everything the page needs is inline.
    assert "<style>" in page and page.count("<style>") == 1
    assert "url(" not in page


def test_shell_declares_its_own_theme(home, tmp_path, subject):
    _, _, page, _ = rich_report(home, tmp_path, subject)
    assert '<meta name="color-scheme" content="dark">' in page
    assert 'name="viewport"' in page
    assert 'name="referrer" content="no-referrer"' in page
    assert 'class="rail"' in page
    # The brand mark and surface marker make the page identifiable in a folder
    # full of exports.
    assert 'data-op-surface="report"' in page


def test_tokens_cover_what_future_surfaces_need():
    for token in ("--bg", "--surface", "--line", "--ink", "--muted", "--faint",
                  "--accent", "--pass", "--fail", "--warn", "--error", "--skip",
                  "--sans", "--mono"):
        assert f"{token}:" in design.CSS, token


def test_stylesheet_is_responsive_and_printable():
    assert "@media (max-width:820px)" in design.CSS
    assert "@media print" in design.CSS
    assert "@media (prefers-reduced-motion:reduce)" in design.CSS


def test_unknown_icon_renders_nothing():
    assert design.icon("does-not-exist") == ""
    assert "<svg" in design.icon("brand")


def test_document_wraps_any_body_in_the_same_shell():
    page = design.document(title="t", body=["<p>hi</p>"], rail="<header></header>")
    assert page.startswith("<!DOCTYPE html>")
    assert '<main class="page">' in page
    assert "<p>hi</p>" in page


# ----------------------------------------------------- three separate readings

def test_report_separates_execution_verdict_and_integrity(home, tmp_path, subject):
    _, model, page, _ = rich_report(home, tmp_path, subject)
    assert page.count('<div class="axis">') == 3
    # execution, verdict and integrity are named differently on purpose
    assert "execution" in page and "verdict" in page and "evidence integrity" in page


def test_broken_evidence_does_not_rewrite_the_verdict(home, tmp_path, subject):
    outcome, model, _, _ = rich_report(home, tmp_path, subject)
    assert model.verdict == "FAIL"

    obj = next((outcome.task_directory / "evidence" / "objects").iterdir())
    obj.write_bytes(b"tampered")

    model = report_mod.build_model(outcome.task.task_id, root=home)
    page = report_mod.render_html(model)

    # The verdict is still FAIL: we do not silently promote or demote it.
    assert model.verdict == "FAIL"
    assert model.integrity_state == "broken"
    assert "BROKEN" in page
    assert "This run cannot be trusted" in page
    # And the warning is above the verdict, so it is read first.
    assert page.index("cannot be trusted") < page.index('class="hero')


MISSING_EVIDENCE_BODY = """\
print(json.dumps({
    "schema": "openproof-adapter/1", "module_id": "demo.ui", "capability": "scan",
    "transport": "subprocess", "status": "PASS",
    "rows": [{"key": "ext.demo.ui.pass", "title": "Alpha", "status": "PASS", "count": 0}],
    "evidence": [{"path": "nope.json", "type": "json"}]}))
"""


def test_failed_task_shows_no_verdict_rather_than_a_soft_status(home, tmp_path, subject):
    # Promising an artifact that was never written is what makes a task *fail*
    # (as opposed to a module that runs but cannot conclude).
    outcome = run(home, tmp_path, subject, body=MISSING_EVIDENCE_BODY)
    assert outcome.exit_code == 4
    model = report_mod.build_model(outcome.task.task_id, root=home)
    page = report_mod.render_html(model)

    assert model.state == "failed"
    assert model.verdict == ""
    assert "NO VERDICT" in page
    # The missing artifact is *why* it failed, so integrity is the lead story
    # and the hero explains that no conclusion exists.
    assert "This run cannot be trusted" in page
    assert "The run ended before a conclusion could be recorded." in page
    # The hero word must not borrow a status colour it did not earn.
    assert '<p class="verdict-word">WARNING' not in page
    assert "Execution failed" in page


def test_unchecked_evidence_is_never_shown_as_verified(home, tmp_path, subject):
    outcome, _, _, _ = rich_report(home, tmp_path, subject)
    model = report_mod.build_model(outcome.task.task_id, root=home,
                                   verify_evidence=False)
    page = report_mod.render_html(model)
    assert model.integrity_state == "unchecked"
    assert "not checked" in page
    assert 'class="badge verified"' not in page
    assert "Nothing was verified for this run" in page


# --------------------------------------------------------------- components

def test_every_status_has_its_own_chip(home, tmp_path, subject):
    _, model, page, _ = rich_report(home, tmp_path, subject)
    statuses = {row["status"] for row in model.rows}
    assert statuses == {"PASS", "FAIL", "WARNING", "SKIPPED", "ERROR"}
    for css in ("pass", "fail", "warning", "error", "skipped"):
        assert f'class="badge {css}"' in page, css


def test_spectrum_and_legend_match_the_checks(home, tmp_path, subject):
    _, model, page, _ = rich_report(home, tmp_path, subject)
    assert '<div class="spec-bar" role="img"' in page
    assert page.count('class="seg ') == 2 * len(model.rows)  # bar + legend entry


def test_evidence_meter_has_one_square_per_record(home, tmp_path, subject):
    _, model, page, _ = rich_report(home, tmp_path, subject)
    squares = re.findall(r'<i class="(ok|bad|un)"', page)
    assert len(squares) == len(model.evidence) == 1
    assert squares == ["ok"]


def test_unverified_evidence_is_loud(home, tmp_path, subject):
    outcome, _, _, _ = rich_report(home, tmp_path, subject)
    obj = next((outcome.task_directory / "evidence" / "objects").iterdir())
    obj.write_bytes(b"tampered")
    model = report_mod.build_model(outcome.task.task_id, root=home)
    page = report_mod.render_html(model)

    assert 'class="badge unverified"' in page
    assert re.search(r'<i class="bad"', page)
    assert "stored object missing or tampered" in page


def test_timeline_has_one_node_per_event(home, tmp_path, subject):
    outcome, model, page, _ = rich_report(home, tmp_path, subject)
    assert page.count('<li class="tl-item') == len(model.events)
    assert page.count('class="tl-dot"') == len(model.events)
    # The human label and the raw code are both present exactly once per event.
    assert "TASK_CREATED" in page


def test_sections_are_linkable(home, tmp_path, subject):
    _, _, page, _ = rich_report(home, tmp_path, subject)
    for anchor in ("identity", "checks", "findings", "evidence", "not-run",
                   "signals", "timeline"):
        assert f'id="{anchor}"' in page, anchor


def test_report_never_leaks_the_task_directory(home, tmp_path, subject):
    outcome, _, page, markdown = rich_report(home, tmp_path, subject)
    needle = str(outcome.task_directory)
    assert needle not in page
    assert needle.replace("\\", "/") not in page
    assert needle not in markdown


def test_findings_carry_location_and_severity(home, tmp_path, subject):
    _, model, page, _ = rich_report(home, tmp_path, subject)
    assert "a.py:4" in page and "b.py:9" in page
    assert 'class="finding sev-high"' in page
    assert 'class="finding sev-low"' in page
    # Fail groups open by default: a defect you have to click to see is a defect
    # most readers will miss.
    assert 'class="finding-group" open' in page


def test_html_keeps_the_facts_of_the_markdown(home, tmp_path, subject):
    _, model, page, markdown = rich_report(home, tmp_path, subject)
    assert model.task_id in page and model.task_id in markdown
    assert str(model.exit_code) in page
    assert "ext.demo.ui.fail" in page and "ext.demo.ui.fail" in markdown
