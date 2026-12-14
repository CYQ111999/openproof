"""Stable data structures shared by all OpenProof modules.

Design rules:
- No third-party dependency is required. ``pydantic`` is used only if present,
  but the runtime contract is plain dataclasses with ``to_dict``/``from_dict``.
- Every check result records the tool, its version, and an explicit status.
  ``SKIPPED`` and ``ERROR`` are never reported as a pass.
- The JSON schema is versioned so GitHub Actions / other tools can rely on it.
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional


SCHEMA_VERSION = "1.0"


class CheckStatus(str, Enum):
    """Outcome of a single check. Kept as str subclass for clean JSON output."""

    PASS = "PASS"        # tool ran, found no problem
    WARNING = "WARNING"  # tool ran, found low/medium concerns
    FAIL = "FAIL"        # tool ran, found a concrete problem
    SKIPPED = "SKIPPED"  # tool unavailable / not applicable -- NOT a pass
    ERROR = "ERROR"      # tool ran but crashed / timed out -- NOT a pass


class Severity(str, Enum):
    INFO = "INFO"
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class RiskLevel(str, Enum):
    CRITICAL = "CRITICAL"
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"
    UNKNOWN = "UNKNOWN"


@dataclass
class Finding:
    """A single concrete issue reported by a tool.

    ``evidence`` must already be redacted before it reaches this object.
    """

    tool: str
    category: str
    severity: Severity
    message: str
    file: Optional[str] = None
    line: Optional[int] = None
    evidence: Optional[str] = None
    confidence: str = "high"  # high / possible -- supports false-positive labeling

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["severity"] = self.severity.value
        return d

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "Finding":
        d = dict(d)
        d["severity"] = Severity(d.get("severity", "INFO"))
        return cls(**d)


@dataclass
class ToolInfo:
    """Which tool produced a check result and whether it was actually run."""

    name: str
    version: Optional[str] = None
    available: bool = False
    command: Optional[str] = None
    note: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "ToolInfo":
        return cls(**d)


@dataclass
class CheckResult:
    """Result of one of the five checks (git / secrets / static / deps / tests).

    Invariants enforced by the modules that build this:
    - status == SKIPPED/ERROR  =>  findings is empty and ``detail`` explains why
    - a tool that was not available never yields PASS
    """

    key: str                       # git_changes | secrets | static | dependencies | tests
    title: str                     # human label, e.g. "Secret Detection"
    status: CheckStatus
    tool: ToolInfo
    summary: str = ""
    detail: str = ""               # stdout/stderr excerpt or reason for skip
    findings: List[Finding] = field(default_factory=list)
    duration_ms: int = 0
    metrics: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "key": self.key,
            "title": self.title,
            "status": self.status.value,
            "tool": self.tool.to_dict(),
            "summary": self.summary,
            "detail": self.detail,
            "findings": [f.to_dict() for f in self.findings],
            "duration_ms": self.duration_ms,
            "metrics": self.metrics,
        }

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "CheckResult":
        return cls(
            key=d["key"],
            title=d["title"],
            status=CheckStatus(d["status"]),
            tool=ToolInfo.from_dict(d["tool"]),
            summary=d.get("summary", ""),
            detail=d.get("detail", ""),
            findings=[Finding.from_dict(f) for f in d.get("findings", [])],
            duration_ms=d.get("duration_ms", 0),
            metrics=d.get("metrics", {}),
        )


@dataclass
class FileChange:
    """One changed file from git diff analysis."""

    path: str
    change_type: str    # added | modified | deleted | renamed | other
    language: str = "unknown"
    additions: int = 0
    deletions: int = 0
    size_bytes: int = 0
    binary: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "FileChange":
        return cls(**d)


@dataclass
class GitChanges:
    """Summary of what changed in the working tree."""

    is_repo: bool = False
    repo_root: Optional[str] = None
    branch: Optional[str] = None
    base: Optional[str] = None
    files: List[FileChange] = field(default_factory=list)
    excluded_binary: int = 0
    excluded_oversized: int = 0
    note: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "is_repo": self.is_repo,
            "repo_root": self.repo_root,
            "branch": self.branch,
            "base": self.base,
            "files": [f.to_dict() for f in self.files],
            "excluded_binary": self.excluded_binary,
            "excluded_oversized": self.excluded_oversized,
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "GitChanges":
        return cls(
            is_repo=d.get("is_repo", False),
            repo_root=d.get("repo_root"),
            branch=d.get("branch"),
            base=d.get("base"),
            files=[FileChange.from_dict(f) for f in d.get("files", [])],
            excluded_binary=d.get("excluded_binary", 0),
            excluded_oversized=d.get("excluded_oversized", 0),
            note=d.get("note", ""),
        )


@dataclass
class RiskDimension:
    """Risk rating for one of the five dimensions."""

    key: str
    label: str
    level: RiskLevel
    reason: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "key": self.key,
            "label": self.label,
            "level": self.level.value,
            "reason": self.reason,
        }

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "RiskDimension":
        return cls(
            key=d["key"], label=d["label"],
            level=RiskLevel(d["level"]), reason=d.get("reason", ""),
        )


@dataclass
class RiskAssessment:
    """Full risk assessment with per-dimension ratings and coverage."""

    overall: RiskLevel
    dimensions: List[RiskDimension] = field(default_factory=list)
    coverage_percent: float = 0.0
    executed: int = 0
    total: int = 0
    skipped_keys: List[str] = field(default_factory=list)
    rationale: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "overall": self.overall.value,
            "dimensions": [d.to_dict() for d in self.dimensions],
            "coverage_percent": self.coverage_percent,
            "executed": self.executed,
            "total": self.total,
            "skipped_keys": self.skipped_keys,
            "rationale": self.rationale,
        }

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "RiskAssessment":
        return cls(
            overall=RiskLevel(d["overall"]),
            dimensions=[RiskDimension.from_dict(x) for x in d.get("dimensions", [])],
            coverage_percent=d.get("coverage_percent", 0.0),
            executed=d.get("executed", 0),
            total=d.get("total", 0),
            skipped_keys=d.get("skipped_keys", []),
            rationale=d.get("rationale", ""),
        )


@dataclass
class ScanResult:
    """Top-level result of an ``openproof scan`` run."""

    schema_version: str = SCHEMA_VERSION
    tool: str = "OpenProof"
    tool_version: str = "0.1.0rc1"
    project_path: str = ""
    scan_time: str = ""
    git: GitChanges = field(default_factory=GitChanges)
    checks: Dict[str, CheckResult] = field(default_factory=dict)
    risk: Optional[RiskAssessment] = None
    recommendations: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "tool": self.tool,
            "tool_version": self.tool_version,
            "project_path": self.project_path,
            "scan_time": self.scan_time,
            "git": self.git.to_dict(),
            "checks": {k: v.to_dict() for k, v in self.checks.items()},
            "risk": self.risk.to_dict() if self.risk else None,
            "recommendations": self.recommendations,
        }

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "ScanResult":
        risk = d.get("risk")
        return cls(
            schema_version=d.get("schema_version", SCHEMA_VERSION),
            tool=d.get("tool", "OpenProof"),
            tool_version=d.get("tool_version", "0.1.0"),
            project_path=d.get("project_path", ""),
            scan_time=d.get("scan_time", ""),
            git=GitChanges.from_dict(d.get("git", {})),
            checks={k: CheckResult.from_dict(v) for k, v in d.get("checks", {}).items()},
            risk=RiskAssessment.from_dict(risk) if risk else None,
            recommendations=d.get("recommendations", []),
        )


def utc_now_iso() -> str:
    """Timezone-aware ISO-8601 timestamp in UTC."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
