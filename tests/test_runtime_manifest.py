"""E-01..E-11: the module manifest is the first gate.

A manifest that cannot be trusted must fail loudly at validation time, not at
run time -- a wrong ``checks_namespace`` would let a module write rows that
belong to somebody else, and a typo'd placeholder would silently expand to the
literal ``{input.missing}`` string.
"""

import pytest
from _runtime_helpers import capability, manifest_dict

from openproof.runtime.manifest import (
    ManifestError,
    load_manifest,
    manifest_from_dict,
    validate_manifest,
    validate_path,
)


def problems_for(**overrides):
    return validate_manifest(manifest_from_dict(manifest_dict(**overrides)))


def codes(problems):
    return [p.split()[0] for p in problems]


def test_valid_manifest_has_no_problems():
    assert problems_for() == []


@pytest.mark.parametrize(
    "overrides, code",
    [
        ({"schema": "openproof.module/2"}, "E-01"),
        ({"schema": ""}, "E-01"),
        ({"id": "Demo.Check"}, "E-02"),
        ({"id": "nodot"}, "E-02"),
        ({"id": ""}, "E-02"),
        ({"id": "a." + "x" * 70}, "E-02"),
        ({"name": "   "}, "E-03"),
        ({"version": ""}, "E-03"),
        ({"checks_namespace": "ext.something.else"}, "E-04"),
        ({"checks_namespace": "demo.check"}, "E-04"),
        ({"kind": "in_process"}, "E-05"),
        ({"trust": "root"}, "E-05"),
        ({"capabilities": []}, "E-06"),
        ({"license": {}}, "E-11"),
        ({"license": {"spdx": "   "}}, "E-11"),
    ],
)
def test_single_field_violation(overrides, code):
    found = problems_for(**overrides)
    assert code in codes(found), found


def test_in_process_core_cannot_be_declared_from_disk():
    # E-06 does not apply (an in-process module brings its own registration),
    # but E-12 does: "run inside our process" is not something a JSON file gets
    # to ask for. See test_runtime_builtin.py for the allowed path.
    found = problems_for(kind="in_process_core", capabilities=[])
    assert "E-06" not in codes(found)
    assert "E-12" in codes(found)


def test_capability_name_must_be_lower_snake():
    found = problems_for(capabilities=[capability(name="Scan")])
    assert "E-07" in codes(found)


def test_duplicate_capability_names_rejected():
    found = problems_for(capabilities=[capability(name="scan"), capability(name="scan")])
    assert "E-07" in codes(found)


@pytest.mark.parametrize(
    "cap, code",
    [
        (capability(transport="socket"), "E-08"),
        (capability(timeout_s=0), "E-08"),
        (capability(timeout_s=3601), "E-08"),
        (capability(timeout_s=-5), "E-08"),
        (capability(command=[]), "E-08"),
        (capability(transport="mcp_stdio"), "E-08"),          # no tool
        (capability(transport="mcp_stdio", tool="t", command=[]), "E-08"),
        (capability(transport="http", url="", command=[]), "E-08"),
    ],
)
def test_capability_shape(cap, code):
    found = problems_for(capabilities=[cap])
    assert code in codes(found), found


@pytest.mark.parametrize(
    "command",
    [
        ["{bogus}"],
        ["{input.missing}"],
        ["{out.missing}"],
        ["{runtime.executable}", "{module.dir}/a.py", "{subject}"],  # subject is fine
    ],
)
def test_placeholder_rules(command):
    cap = capability(command=command)
    found = problems_for(capabilities=[cap])
    if command[-1] == "{subject}":
        assert "E-09" not in codes(found), found
    else:
        assert "E-09" in codes(found), found


def test_fixed_placeholders_need_no_declaration():
    cap = capability(
        command=["{runtime.executable}", "{module.dir}", "{run_dir}", "{subject}"]
    )
    assert "E-09" not in codes(problems_for(capabilities=[cap]))


def test_declared_input_placeholder_is_accepted():
    cap = capability(
        command=["{runtime.executable}", "{input.source}", "{out.report}"],
        inputs=["source"],
        outputs=["report"],
    )
    assert problems_for(capabilities=[cap]) == []


def test_fs_write_must_stay_inside_run_dir():
    found = problems_for(permissions={"fs_write": ["/etc"]})
    assert "E-10" in codes(found)


def test_fs_write_run_dir_allowed():
    found = problems_for(permissions={"fs_write": [">run_dir"]})
    assert "E-10" not in codes(found)


def test_writes_workspace_is_not_allowed_in_v1():
    cap = capability(writes_workspace=True)
    found = problems_for(capabilities=[cap], permissions={"fs_write": [">run_dir"]})
    assert "E-10" in codes(found)


def test_validation_collects_every_problem_not_just_the_first():
    found = problems_for(id="Bad", checks_namespace="x", license={})
    assert {"E-02", "E-04", "E-11"} <= set(codes(found))


# --------------------------------------------------------------- file paths

def test_load_manifest_rejects_bad_json(tmp_path):
    path = tmp_path / "openproof.module.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(ManifestError):
        load_manifest(path)


def test_load_manifest_rejects_missing_file(tmp_path):
    with pytest.raises(ManifestError):
        load_manifest(tmp_path / "nope.json")


def test_manifest_root_must_be_an_object():
    with pytest.raises(ManifestError):
        manifest_from_dict(["schema"])


def test_validate_path_reports_e00_without_raising(tmp_path):
    path = tmp_path / "openproof.module.json"
    path.write_text("[1, 2, 3]", encoding="utf-8")
    manifest, problems = validate_path(path)
    assert manifest is None
    assert codes(problems) == ["E-00"]
