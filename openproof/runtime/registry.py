"""Module discovery: read manifests from disk, never execute module code.

The registry is deliberately dumb. It walks one or two directories, parses
``openproof.module.json`` files, validates them, and reports health. It does not
import entry points, does not resolve dependencies between modules, and does not
install anything.

A duplicate module id is never resolved by "first one wins": both copies are
marked unhealthy, because picking one silently is exactly how a stale module
keeps shadowing a fixed one.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple, Union

from .manifest import (
    MANIFEST_FILENAME,
    ManifestError,
    ModuleManifest,
    load_manifest,
    validate_manifest,
)

DEFAULT_MODULES_DIRNAME = "modules"
ENV_MODULES_DIR = "OPENPROOF_MODULES_DIR"


@dataclass(frozen=True)
class ModuleEntry:
    manifest: ModuleManifest
    problems: Tuple[str, ...] = ()

    @property
    def healthy(self) -> bool:
        return not self.problems

    @property
    def id(self) -> str:
        return self.manifest.id


def default_root() -> Path:
    """``$OPENPROOF_HOME`` or ``~/.openproof``."""
    override = os.environ.get("OPENPROOF_HOME")
    if override:
        return Path(override).expanduser()
    return Path.home() / ".openproof"


def default_module_dirs(root: Path = None) -> List[Path]:
    root = Path(root) if root is not None else default_root()
    dirs = [root / DEFAULT_MODULES_DIRNAME]
    extra = os.environ.get(ENV_MODULES_DIR)
    if extra:
        dirs.extend(Path(p) for p in extra.split(os.pathsep) if p.strip())
    return dirs


def _manifest_paths(directory: Path) -> List[Path]:
    """Two layouts are accepted: ``<dir>/<id>/openproof.module.json`` and a bare
    ``<dir>/openproof.module.json``."""
    out: List[Path] = []
    if not directory.is_dir():
        return out
    direct = directory / MANIFEST_FILENAME
    if direct.is_file():
        out.append(direct)
    for child in sorted(directory.iterdir()):
        if child.is_dir():
            candidate = child / MANIFEST_FILENAME
            if candidate.is_file():
                out.append(candidate)
    return out


def _load_entry(path: Path) -> Union[ModuleEntry, "_UnparseableEntry"]:
    try:
        manifest = load_manifest(path)
    except ManifestError as exc:
        return _UnparseableEntry(path, str(exc))
    return ModuleEntry(manifest=manifest, problems=tuple(validate_manifest(manifest)))


@dataclass(frozen=True)
class _UnparseableEntry:
    path: Path
    error: str

    @property
    def healthy(self) -> bool:
        return False

    @property
    def problems(self) -> Tuple[str, ...]:
        return (f"E-00 {self.error}",)

    @property
    def id(self) -> str:
        return f"<unparseable:{self.path.parent.name}>"


def _builtin_entries() -> List[ModuleEntry]:
    """Imported lazily: ``builtin`` imports ``ModuleEntry`` from here."""
    from .builtin import builtin_entries

    return builtin_entries()


def discover(extra_dirs: Sequence[Path] = (), root: Path = None,
             include_builtins: bool = True) -> List[ModuleEntry]:
    """Scan the module directories and return one entry per module.

    Built-in modules come first. A manifest on disk that claims a built-in id is
    reported as a collision and carries its problems, but it can never shadow
    the built-in: ``--module verify.builtin`` always runs *our* code.
    """
    dirs = list(extra_dirs) if extra_dirs else default_module_dirs(root)
    entries: List[ModuleEntry] = list(_builtin_entries()) if include_builtins else []
    reserved = {entry.id for entry in entries}
    reserved_collisions: Dict[int, None] = {}

    for directory in dirs:
        for path in _manifest_paths(Path(directory)):
            entry = _load_entry(path)
            if entry.id in reserved:
                wrapper = ModuleEntry(
                    manifest=entry.manifest,
                    problems=tuple(entry.problems)
                    + (f"E-20 module id {entry.id!r} is reserved by a builtin module; "
                       f"the copy at {path} is ignored",),
                )
                reserved_collisions[id(wrapper)] = None
                entries.append(wrapper)
            else:
                entries.append(entry)

    seen: Dict[str, List[int]] = {}
    for index, entry in enumerate(entries):
        if id(entry) in reserved_collisions:
            continue
        seen.setdefault(entry.id, []).append(index)

    duplicates = {mid: idx for mid, idx in seen.items() if len(idx) > 1}
    result: List[ModuleEntry] = []
    for entry in entries:
        if entry.id in duplicates and isinstance(entry, ModuleEntry):
            paths = ", ".join(
                str(entries[i].manifest.source_path)
                for i in duplicates[entry.id]
                if isinstance(entries[i], ModuleEntry)
            )
            result.append(
                ModuleEntry(
                    manifest=entry.manifest,
                    problems=tuple(entry.problems)
                    + (f"E-20 duplicate module id defined in: {paths}",),
                )
            )
        elif isinstance(entry, ModuleEntry):
            result.append(entry)
        else:
            # An unparseable manifest is reported as a problem, not skipped:
            # silently ignoring it is how a typo looks like "module missing".
            result.append(
                ModuleEntry(
                    manifest=ModuleManifest(
                        schema="", id=entry.id, name=entry.path.name, version="",
                        kind="", trust="", checks_namespace="", runtime={},
                        capabilities=(), permissions={}, license={},
                        source_path=entry.path,
                    ),
                    problems=entry.problems,
                )
            )
    return result


def by_id(entries: Sequence[ModuleEntry]) -> Dict[str, ModuleEntry]:
    """Map id -> the best entry for that id.

    "Best" means *healthy wins over unhealthy*, first one wins among equals. A
    plain ``{e.id: e}`` would let a broken copy listed later hide a working one --
    including letting a manifest on disk disable the built-in scanner by simply
    claiming its id.
    """
    out: Dict[str, ModuleEntry] = {}
    for entry in entries:
        existing = out.get(entry.id)
        if existing is None or (not existing.healthy and entry.healthy):
            out[entry.id] = entry
    return out


def get(module_id: str, *, extra_dirs: Sequence[Path] = (), root: Path = None) -> ModuleEntry:
    entries = by_id(discover(extra_dirs=extra_dirs, root=root))
    if module_id not in entries:
        raise KeyError(f"module {module_id!r} not found")
    return entries[module_id]


def load_config(root: Path = None) -> Dict[str, object]:
    root = Path(root) if root is not None else default_root()
    path = root / "config.json"
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def enabled_ids(root: Path = None) -> Tuple[str, ...]:
    """Modules with ``enabled`` not explicitly false. Missing config = all enabled."""
    config = load_config(root)
    modules = config.get("modules")
    if not isinstance(modules, dict):
        return ()
    disabled = {mid for mid, cfg in modules.items()
                if isinstance(cfg, dict) and cfg.get("enabled") is False}
    return tuple(mid for mid, cfg in modules.items() if mid not in disabled)
