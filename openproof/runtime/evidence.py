"""Content-addressed evidence.

``evidence_id`` is ``ev1-`` + the first 16 hex characters of the SHA-256 of the
stored bytes. That makes two things true by construction:

* the same content always has the same id (dedupe is free), and
* swapping the file changes the id, so a stale reference cannot silently point
  at different evidence.

``recompute`` re-hashes the file on disk and compares. A mismatch is reported as
False; the caller turns that into ERROR (exit 4), never into a warning.

Redaction happens *before* hashing: ``put_file`` is given already-sanitized
artifacts by the runner, and stores exactly those bytes. Hashing raw bytes and
redacting later would make the digest describe something the report never shows.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional

from ..models import utc_now_iso
from ..report_io import ReportWriteError, write_text_files
from .contract import ContractError, validate_direction_check

EVIDENCE_SCHEMA = "openproof.evidence/1"
EVIDENCE_PREFIX = "ev1-"
INDEX_RELPATH = Path("evidence") / "index.json"
OBJECTS_RELPATH = Path("evidence") / "objects"


class EvidenceError(Exception):
    """Evidence could not be recorded or read back."""


@dataclass(frozen=True)
class Evidence:
    evidence_id: str
    type: str
    path: str           # relative to the task directory
    sha256: str
    size_bytes: int
    redacted: bool
    created_at: str
    # Mainline consistency result from the batch-1 contract. It is metadata,
    # never part of the content hash, and defaults to unchecked for old records.
    direction_check: str = "unchecked"

    def to_dict(self) -> Dict[str, object]:
        return {
            "evidence_id": self.evidence_id,
            "type": self.type,
            "path": self.path,
            "sha256": self.sha256,
            "size_bytes": self.size_bytes,
            "redacted": self.redacted,
            "created_at": self.created_at,
            "direction_check": self.direction_check,
        }

    @classmethod
    def from_dict(cls, d: Dict[str, object]) -> "Evidence":
        try:
            direction_check = validate_direction_check(
                d.get("direction_check", "unchecked"))
        except ContractError as exc:
            raise EvidenceError(str(exc)) from exc
        return cls(
            evidence_id=str(d["evidence_id"]),
            type=str(d.get("type", "unknown")),
            path=str(d["path"]),
            sha256=str(d["sha256"]),
            size_bytes=int(d.get("size_bytes", 0)),
            redacted=bool(d.get("redacted", True)),
            created_at=str(d.get("created_at", "")),
            direction_check=direction_check,
        )


def evidence_id_for(data: bytes) -> str:
    return EVIDENCE_PREFIX + hashlib.sha256(data).hexdigest()[:16]


class EvidenceStore:
    """One store per task directory."""

    def __init__(self, task_dir: Path):
        self.task_dir = Path(task_dir)
        self.index_path = self.task_dir / INDEX_RELPATH
        self.objects_dir = self.task_dir / OBJECTS_RELPATH

    # ---------------------------------------------------------------- index
    def _load(self) -> Dict[str, Dict[str, object]]:
        if not self.index_path.is_file():
            return {}
        try:
            data = json.loads(self.index_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise EvidenceError(f"evidence index is unreadable: {exc}") from exc
        items = data.get("items") if isinstance(data, dict) else None
        return items if isinstance(items, dict) else {}

    def _save(self, items: Dict[str, Dict[str, object]]) -> None:
        payload = json.dumps(
            {"schema": EVIDENCE_SCHEMA, "items": items},
            indent=2, ensure_ascii=False, sort_keys=True,
        )
        try:
            write_text_files([(self.index_path, payload + "\n")])
        except ReportWriteError as exc:
            raise EvidenceError(f"could not write evidence index: {exc}") from exc

    # ------------------------------------------------------------------ api
    def put_file(self, rel_path: str, *, type_: str, redacted: bool = True) -> Evidence:
        """Record an artifact that a module already wrote inside the task dir."""
        target = self.task_dir / rel_path
        if not target.is_file():
            raise EvidenceError(f"artifact {rel_path!r} does not exist under {self.task_dir}")
        data = target.read_bytes()
        return self.put_bytes(data, type_=type_, rel_path=rel_path, redacted=redacted)

    def put_bytes(self, data: bytes, *, type_: str, rel_path: str,
                  redacted: bool = True) -> Evidence:
        sha = hashlib.sha256(data).hexdigest()
        evidence_id = EVIDENCE_PREFIX + sha[:16]
        items = self._load()
        existing = items.get(evidence_id)
        if existing is not None:
            # Same content: keep the first reference. The object may have been
            # lost (cleanup, partial copy) -- restore it rather than return a
            # reference to a hole.
            self._ensure_object(evidence_id, sha, data)
            return Evidence.from_dict(existing)

        self._ensure_object(evidence_id, sha, data)

        record = Evidence(
            evidence_id=evidence_id,
            type=type_,
            path=Path(rel_path).as_posix(),
            sha256=sha,
            size_bytes=len(data),
            redacted=redacted,
            created_at=utc_now_iso(),
        )
        items[evidence_id] = record.to_dict()
        self._save(items)
        return record

    def _ensure_object(self, evidence_id: str, sha: str, data: bytes) -> None:
        """Write the content-addressed copy, refusing to paper over corruption.

        The file name *is* the digest, so an object whose bytes no longer hash to
        its own name means something outside this process wrote to the store.
        Overwriting it would destroy the only signal that this happened.
        """
        self.objects_dir.mkdir(parents=True, exist_ok=True)
        obj_path = self.objects_dir / f"{evidence_id}.bin"
        if obj_path.exists():
            actual = hashlib.sha256(obj_path.read_bytes()).hexdigest()
            if actual != sha:
                raise EvidenceError(
                    f"evidence object {evidence_id} is corrupt "
                    f"(stored bytes hash to {actual[:16]}, name claims {evidence_id[4:]})"
                )
            return
        obj_path.write_bytes(data)

    def get(self, evidence_id: str) -> Optional[Evidence]:
        raw = self._load().get(evidence_id)
        return Evidence.from_dict(raw) if raw else None

    def set_direction_check(self, evidence_id: str, value: str) -> Evidence:
        """Attach a mainline-consistency result without touching content or digest."""
        try:
            checked = validate_direction_check(value)
        except ContractError as exc:
            raise EvidenceError(str(exc)) from exc
        items = self._load()
        raw = items.get(evidence_id)
        if raw is None:
            raise EvidenceError(f"evidence {evidence_id!r} is not recorded")
        updated = dict(raw)
        updated["direction_check"] = checked
        items[evidence_id] = updated
        self._save(items)
        record = self.get(evidence_id)
        assert record is not None  # just written under the same index
        return record

    def all(self) -> List[Evidence]:
        return [Evidence.from_dict(v) for _, v in sorted(self._load().items())]

    def artifact_path(self, evidence_id: str) -> Optional[Path]:
        record = self.get(evidence_id)
        return None if record is None else self.task_dir / record.path

    def object_path(self, evidence_id: str) -> Path:
        return self.objects_dir / f"{evidence_id}.bin"

    def verify_object(self, evidence_id: str) -> bool:
        """The stored copy still hashes to its own id."""
        record = self.get(evidence_id)
        if record is None:
            return False
        obj = self.object_path(evidence_id)
        if not obj.is_file():
            return False
        return hashlib.sha256(obj.read_bytes()).hexdigest() == record.sha256

    def recompute(self, evidence_id: str) -> bool:
        """Both halves must hold: the store is intact *and* the artifact matches.

        Checking only the artifact would miss an edited object; checking only the
        object would miss an artifact that was rewritten after the fact. Either
        failure means the evidence no longer describes what the task produced.
        """
        record = self.get(evidence_id)
        if record is None:
            return False
        if not self.verify_object(evidence_id):
            return False
        target = self.task_dir / record.path
        if not target.is_file():
            return False
        return hashlib.sha256(target.read_bytes()).hexdigest() == record.sha256

    def verify_all(self) -> Dict[str, bool]:
        return {e.evidence_id: self.recompute(e.evidence_id) for e in self.all()}

    def verify_report(self) -> Dict[str, List[str]]:
        """Per-evidence failure reasons, for the human reading the error."""
        problems: Dict[str, List[str]] = {}
        for e in self.all():
            reasons: List[str] = []
            if not self.verify_object(e.evidence_id):
                reasons.append("stored object missing or tampered")
            target = self.task_dir / e.path
            if not target.is_file():
                reasons.append("artifact missing")
            elif hashlib.sha256(target.read_bytes()).hexdigest() != e.sha256:
                reasons.append("artifact content changed")
            if reasons:
                problems[e.evidence_id] = reasons
        return problems
