"""doctor: read-only, honest about levels, and never fails on a warning.

The rule worth pinning: a *passing* probe must not carry an error-level severity
(that is how "ok" got printed next to an E-36 code), and a *warning* must not
change the exit code -- a missing LLM key degrades the install, it does not break
it.
"""

import pytest

from openproof.runtime.doctor import Probe, exit_code, probe_python, run_doctor


@pytest.fixture
def home(tmp_path, monkeypatch):
    path = tmp_path / "home"
    path.mkdir()
    monkeypatch.setenv("OPENPROOF_HOME", str(path))
    monkeypatch.delenv("OPENPROOF_MODULES_DIR", raising=False)
    return path


def test_passing_probe_is_info_not_error():
    assert probe_python().ok
    assert probe_python().level == "info"


def test_failing_probe_defaults_to_error():
    probe = Probe(name="x", ok=False, detail="broken")
    assert probe.level == "error"


def test_warning_is_kept_even_when_the_probe_passes():
    probe = Probe(name="x", ok=True, detail="degraded", severity="warning")
    assert probe.level == "warning"


def test_warnings_do_not_change_the_exit_code():
    probes = [Probe(name="a", ok=True, detail=""),
              Probe(name="b", ok=True, detail="no key", severity="warning")]
    assert exit_code(probes) == 0


def test_a_blocking_failure_is_exit_4():
    probes = [Probe(name="a", ok=False, detail="")]
    assert exit_code(probes) == 4


def test_doctor_always_answers(home):
    probes = run_doctor(root=home)
    assert probes
    assert all(p.name and p.detail for p in probes)
    assert {p.name for p in probes} >= {"python", "node", "storage"}


def test_doctor_reports_the_builtin_module(home):
    probes = run_doctor(root=home)
    names = [p.name for p in probes]
    assert any("verify.builtin" in n for n in names), names


def test_doctor_does_not_install_anything(home):
    # A probe may only report; the hint is what the user chooses to run.
    before = sorted(p.name for p in (home).iterdir())
    run_doctor(root=home)
    after = sorted(p.name for p in (home).iterdir())
    assert before == after


def test_doctor_json_shape(home):
    for probe in run_doctor(root=home):
        data = probe.to_dict()
        assert set(data) == {"name", "ok", "detail", "hint", "severity"}
        assert data["severity"] in {"info", "warning", "error"}
