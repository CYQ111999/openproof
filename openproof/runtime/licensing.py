"""Third-party license registry.

Every upstream project that OpenProof invokes is listed here with its SPDX
identifier, the exact version we pin, and a digest of the license file we read.
The digest is the part that matters: an upstream that silently switches licence
changes the digest, and the upgrade is blocked instead of shipped.

Attribution is not optional -- MIT and Apache-2.0 both require keeping the
copyright notice and the licence text. ``render_markdown`` produces the block
that ships with the product and appears in the settings page, so it cannot drift
from the registry.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

DATA_DIRNAME = "data"
REGISTRY_FILENAME = "third_party.json"
LICENSE_DIRNAME = "licenses"

INTEGRATIONS = ("subprocess", "mcp", "http", "vendored")


class LicenseError(Exception):
    """The registry is unreadable or structurally wrong."""


@dataclass(frozen=True)
class ThirdPartyEntry:
    id: str
    name: str
    upstream: str
    pinned: str
    license_spdx: str
    copyright: str = ""
    license_file: Optional[str] = None
    license_sha256: Optional[str] = None
    integration: str = "subprocess"
    note: str = ""

    def to_dict(self) -> Dict[str, object]:
        return {
            "id": self.id, "name": self.name, "upstream": self.upstream,
            "pinned": self.pinned, "license_spdx": self.license_spdx,
            "copyright": self.copyright, "license_file": self.license_file,
            "license_sha256": self.license_sha256,
            "integration": self.integration, "note": self.note,
        }


def default_registry_path() -> Path:
    return Path(__file__).resolve().parent.parent / DATA_DIRNAME / REGISTRY_FILENAME


def default_license_dir() -> Path:
    return Path(__file__).resolve().parent.parent / DATA_DIRNAME / LICENSE_DIRNAME


def load_registry(path: Path = None) -> Tuple[ThirdPartyEntry, ...]:
    path = Path(path) if path is not None else default_registry_path()
    if not path.is_file():
        raise LicenseError(f"license registry not found: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise LicenseError(f"license registry is unreadable: {exc}") from exc
    items = data.get("third_party") if isinstance(data, dict) else None
    if not isinstance(items, list):
        raise LicenseError("license registry must contain a 'third_party' list")
    entries: List[ThirdPartyEntry] = []
    for raw in items:
        if not isinstance(raw, dict):
            raise LicenseError("every third_party entry must be an object")
        entries.append(ThirdPartyEntry(
            id=str(raw.get("id", "")),
            name=str(raw.get("name", "")),
            upstream=str(raw.get("upstream", "")),
            pinned=str(raw.get("pinned", "")),
            license_spdx=str(raw.get("license_spdx", "")),
            copyright=str(raw.get("copyright", "")),
            license_file=raw.get("license_file"),
            license_sha256=raw.get("license_sha256"),
            integration=str(raw.get("integration", "subprocess")),
            note=str(raw.get("note", "")),
        ))
    return tuple(entries)


def verify(registry: Sequence[ThirdPartyEntry], *, license_dir: Path = None
           ) -> List[Tuple[str, str]]:
    """Return ``(severity, message)`` pairs. ``error`` blocks, ``warning`` informs."""
    license_dir = Path(license_dir) if license_dir is not None else default_license_dir()
    problems: List[Tuple[str, str]] = []
    seen = set()
    for entry in registry:
        if not entry.id:
            problems.append(("error", "E-30 third_party entry without an id"))
            continue
        if entry.id in seen:
            problems.append(("error", f"E-30 duplicate third_party id {entry.id!r}"))
        seen.add(entry.id)
        if not entry.license_spdx:
            problems.append(("error", f"E-31 {entry.id}: license_spdx is empty"))
        if entry.integration not in INTEGRATIONS:
            problems.append((
                "error",
                f"E-32 {entry.id}: integration {entry.integration!r} "
                f"is not one of {INTEGRATIONS}",
            ))
        if not entry.upstream.startswith("http"):
            problems.append(("warning", f"E-33 {entry.id}: upstream URL looks wrong"))
        if entry.license_file:
            path = license_dir / entry.license_file
            if not path.is_file():
                problems.append((
                    "warning",
                    f"E-34 {entry.id}: license file {entry.license_file!r} not shipped",
                ))
            else:
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
                if entry.license_sha256 and digest != entry.license_sha256:
                    problems.append((
                        "error",
                        f"E-35 {entry.id}: license text changed "
                        f"(registry {entry.license_sha256[:12]}…, file {digest[:12]}…)",
                    ))
        else:
            problems.append((
                "warning",
                f"E-36 {entry.id}: no license file snapshot recorded",
            ))
    return problems


def render_markdown(registry: Sequence[ThirdPartyEntry]) -> str:
    lines = [
        "## 第三方组件与许可",
        "",
        "| 组件 | 版本 | 许可 | 集成方式 | 上游 |",
        "|---|---|---|---|---|",
    ]
    for entry in sorted(registry, key=lambda e: e.id):
        lines.append(
            f"| {entry.name or entry.id} | `{entry.pinned}` | {entry.license_spdx} "
            f"| {entry.integration} | {entry.upstream} |"
        )
    lines.append("")
    lines.append("各组件版权归其作者所有；完整许可文本见 `licenses/` 目录。")
    return "\n".join(lines)
