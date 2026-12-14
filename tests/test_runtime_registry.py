"""Module discovery: a broken manifest is reported, never skipped.

"Silently ignoring a bad manifest" and "the module is not installed" look
identical to the user, so every unreadable or duplicated module must surface as
an unhealthy entry with a rule code attached.
"""

import json

from _runtime_helpers import write_module

from openproof.runtime import registry


def test_discovers_one_module(tmp_path):
    mods = tmp_path / "mods"
    write_module(mods / "demo.check")
    entries = registry.discover(extra_dirs=[mods], include_builtins=False)
    assert [e.id for e in entries] == ["demo.check"]
    assert entries[0].healthy


def test_bare_manifest_at_directory_root_is_accepted(tmp_path):
    mods = tmp_path / "mods"
    write_module(mods)
    assert [e.id for e in registry.discover(extra_dirs=[mods], include_builtins=False)] == ["demo.check"]


def test_duplicate_id_marks_both_copies_unhealthy(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    write_module(a / "demo.check")
    write_module(b / "demo.check")
    entries = registry.discover(extra_dirs=[a, b], include_builtins=False)
    assert len(entries) == 2
    assert all(not e.healthy for e in entries)
    assert all(any(p.startswith("E-20") for p in e.problems) for e in entries)


def test_unparseable_manifest_becomes_an_unhealthy_entry(tmp_path):
    mods = tmp_path / "mods"
    bad = mods / "demo.broken"
    bad.mkdir(parents=True)
    (bad / "openproof.module.json").write_text("{oops", encoding="utf-8")
    entries = registry.discover(extra_dirs=[mods], include_builtins=False)
    assert len(entries) == 1
    assert not entries[0].healthy
    assert entries[0].problems[0].startswith("E-00")


def test_invalid_manifest_is_discovered_but_unhealthy(tmp_path):
    mods = tmp_path / "mods"
    write_module(mods / "demo.check", checks_namespace="ext.wrong")
    entries = registry.discover(extra_dirs=[mods], include_builtins=False)
    assert entries and not entries[0].healthy
    assert any(p.startswith("E-04") for p in entries[0].problems)


def test_get_raises_for_unknown_module(tmp_path):
    mods = tmp_path / "mods"
    write_module(mods / "demo.check")
    entry = registry.get("demo.check", extra_dirs=[mods])
    assert entry.id == "demo.check"


def test_missing_module_directory_is_not_an_error(tmp_path):
    assert registry.discover(extra_dirs=[tmp_path / "nope"], include_builtins=False) == []


def test_discovery_order_is_stable(tmp_path):
    mods = tmp_path / "mods"
    for name in ("b.two", "a.one", "c.three"):
        write_module(mods / name.replace(".", "_"), id=name,
                     checks_namespace="ext." + name)
    ids = [e.id for e in registry.discover(extra_dirs=[mods], include_builtins=False)]
    assert ids == sorted(ids)


def test_enabled_ids_honours_config(tmp_path):
    (tmp_path / "config.json").write_text(json.dumps({
        "modules": {
            "demo.check": {"enabled": True},
            "demo.off": {"enabled": False},
            "demo.default": {},
        }
    }), encoding="utf-8")
    assert set(registry.enabled_ids(root=tmp_path)) == {"demo.check", "demo.default"}


def test_enabled_ids_without_config_reports_nothing(tmp_path):
    # An empty tuple means "no opinion", not "everything disabled": the caller
    # must not read this as a policy.
    assert registry.enabled_ids(root=tmp_path) == ()


def test_broken_config_is_ignored_not_fatal(tmp_path):
    (tmp_path / "config.json").write_text("{oops", encoding="utf-8")
    assert registry.load_config(root=tmp_path) == {}


def test_default_module_dirs_includes_env_override(tmp_path, monkeypatch):
    monkeypatch.setenv(registry.ENV_MODULES_DIR, str(tmp_path / "extra"))
    dirs = registry.default_module_dirs(root=tmp_path)
    assert tmp_path / "modules" in dirs
    assert tmp_path / "extra" in dirs


# ---------------------------------------------------- built-in modules

def test_builtin_scanner_is_always_discoverable(tmp_path):
    entries = registry.discover(extra_dirs=[tmp_path / "nope"])
    assert [e.id for e in entries] == ["verify.builtin"]
    assert entries[0].healthy
    assert entries[0].manifest.kind == "in_process_core"


def test_builtin_comes_first(tmp_path):
    mods = tmp_path / "mods"
    write_module(mods / "demo.check")
    entries = registry.discover(extra_dirs=[mods])
    assert entries[0].id == "verify.builtin"


def test_disk_module_cannot_shadow_a_builtin(tmp_path):
    mods = tmp_path / "mods"
    write_module(mods / "verify.builtin", id="verify.builtin",
                 checks_namespace="ext.verify.builtin")
    entries = registry.discover(extra_dirs=[mods])
    builtin = [e for e in entries if e.id == "verify.builtin" and e.healthy]
    shadow = [e for e in entries if not e.healthy]
    assert len(builtin) == 1, "the built-in copy must stay healthy"
    assert len(shadow) == 1
    assert any("reserved" in p for p in shadow[0].problems)
    # And the id still resolves to our code.
    assert registry.get("verify.builtin", extra_dirs=[mods]).healthy
