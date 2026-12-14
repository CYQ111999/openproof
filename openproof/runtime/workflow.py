"""Workflow definitions and the local execution engine.

A workflow is a DAG of nodes; each node names exactly one capability that is
already registered in the module registry. Nothing else is allowed to be a node:
there is no "type a module name and hope" path, and no node may carry a shell
command. That constraint is what keeps ``openproof serve`` from turning into a
remote execution surface -- the worst a crafted workflow can do is invoke a
capability the operator already installed, on a subject the operator already had.

Reuse, not a second runtime
---------------------------
Every node runs through :func:`openproof.runtime.runner.run_capability`, so a
node gets the same treatment as something started from the CLI: its own task
directory, its own ``events.jsonl``, content-addressed evidence, an envelope, a
verdict and an exit code. The workflow layer adds only three things on top:

* a **workflow-level task** (``module_id = workflow.local``) that links the node
  tasks through ``parent_task_id``;
* **ordering** -- a node runs only when every predecessor succeeded;
* **aggregation** -- one workflow verdict derived from the node verdicts.

Data passing is deliberately dull: an edge gives an ordering guarantee, and a
node input may name one predecessor output as a file. The file is copied into
the consumer's ``input/`` directory by the runner, exactly like a CLI ``--input``.

Honest failure modes
--------------------
* A predecessor that failed does not delete the work already done: the node is
  marked ``skipped`` with a reason, the earlier nodes keep their results, and the
  workflow's own state says what happened.
* A node that never got an envelope (module unusable, adapter crash) makes the
  *workflow* ``failed`` with no verdict, because "we could not conclude" is not a
  conclusion. A node that ran and concluded ``FAIL`` does not: the workflow
  succeeded at reaching that finding, and its verdict is ``FAIL``.
"""

from __future__ import annotations

import json
import os
import re
import secrets
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..exit_codes import INCOMPLETE
from ..models import utc_now_iso
from ..report_io import ReportWriteError, write_text_files
from . import control as control_mod
from . import events as eventbus
from . import registry as registry_mod
from .manifest import Capability, ModuleManifest
from .taskstore import (
    Task,
    create_task,
    load_task,
    run_dir,
    save_task,
    task_dir,
    workspace_dir,
)
from .verdict import verdict_to_exit

WORKFLOW_SCHEMA = "openproof.workflow/1"
RUN_SCHEMA = "openproof.workflow-run/1"
WORKFLOWS_DIRNAME = "workflows"
RUN_RECORD_FILENAME = "workflow.json"
WORKFLOW_MODULE_ID = "workflow.local"
WORKFLOW_CAPABILITY = "run"

WORKFLOW_ID_RE = re.compile(r"^wf-[0-9a-f]{12}$")
NODE_ID_RE = re.compile(r"^[a-z][a-z0-9_-]{0,31}$")
EDGE_ID_RE = re.compile(r"^e[0-9a-z-]{1,23}$")

MAX_NODES = 24
MAX_EDGES = 96
MAX_NAME = 120
MAX_DESCRIPTION = 600
MAX_LITERALS_PER_NODE = 4
MAX_LITERAL_BYTES = 4096
MAX_WORKFLOW_SECONDS = 1800
MAX_CONCURRENT_RUNS = 2

#: Precedence used to fold node verdicts into one workflow verdict. Higher wins.
VERDICT_RANK = {"PASS": 0, "SKIPPED": 1, "WARNING": 2, "FAIL": 3, "ERROR": 4}

#: Node execution states. ``skipped`` is local to workflows: it means "the
#: ordering rule stopped this node", which is not a task state and never has a
#: task record of its own.
NODE_STATES = ("queued", "running", "succeeded", "failed", "skipped")


class WorkflowError(Exception):
    """The payload is not shaped like a workflow at all."""


@dataclass(frozen=True)
class Problem:
    """One reason a workflow was rejected, pointable at a node when possible."""

    code: str
    message: str
    node_id: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {"code": self.code, "message": self.message}
        if self.node_id:
            out["node_id"] = self.node_id
        return out


class WorkflowInvalid(Exception):
    """A workflow was well-formed JSON but cannot be stored or run."""

    def __init__(self, problems: Sequence[Problem]) -> None:
        self.problems = list(problems)
        summary = "; ".join(f"{p.code} {p.message}" for p in self.problems[:4])
        super().__init__(summary or "workflow is invalid")

    def to_dict(self) -> Dict[str, Any]:
        return {"problems": [p.to_dict() for p in self.problems]}


# ---------------------------------------------------------------------------
# the definition
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class NodeSpec:
    id: str
    module_id: str
    capability: str
    label: str = ""
    x: float = 0.0
    y: float = 0.0
    #: input name -> {"node": <upstream id>, "output": <file relative to its run dir>}
    #: or {"literal": <text>}. Nothing else is accepted.
    inputs: Dict[str, Dict[str, str]] = field(default_factory=dict)
    #: Execution configuration. Only declared arguments / env references /
    #: bounded timeout overrides. There is deliberately no command field.
    config: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "module_id": self.module_id,
            "capability": self.capability,
            "label": self.label,
            "x": self.x,
            "y": self.y,
            "inputs": {k: dict(v) for k, v in self.inputs.items()},
            "config": json.loads(json.dumps(self.config, ensure_ascii=False)),
        }


@dataclass(frozen=True)
class EdgeSpec:
    id: str
    source: str
    target: str

    def to_dict(self) -> Dict[str, Any]:
        return {"id": self.id, "source": self.source, "target": self.target}


@dataclass(frozen=True)
class WorkflowSpec:
    workflow_id: str
    name: str
    nodes: Tuple[NodeSpec, ...]
    edges: Tuple[EdgeSpec, ...]
    subject: str = ""
    description: str = ""
    revision: int = 1
    created_at: str = ""
    updated_at: str = ""
    #: Set when the record was read from disk after its schema was written.
    last_run_at: str = ""

    def node(self, node_id: str) -> NodeSpec:
        for node in self.nodes:
            if node.id == node_id:
                return node
        raise KeyError(node_id)

    def predecessors(self) -> Dict[str, List[str]]:
        preds: Dict[str, List[str]] = {node.id: [] for node in self.nodes}
        for edge in self.edges:
            preds[edge.target].append(edge.source)
        return preds

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": WORKFLOW_SCHEMA,
            "workflow_id": self.workflow_id,
            "name": self.name,
            "description": self.description,
            "subject": self.subject,
            "revision": self.revision,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "last_run_at": self.last_run_at,
            "nodes": [n.to_dict() for n in self.nodes],
            "edges": [e.to_dict() for e in self.edges],
        }


def new_workflow_id() -> str:
    return "wf-" + secrets.token_hex(6)


def _text(value: Any, limit: int) -> str:
    return str(value or "").strip()[:limit]


def _number(value: Any) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 0.0
    if number != number or number in (float("inf"), float("-inf")):  # NaN / inf
        return 0.0
    return max(-10_000.0, min(10_000.0, number))


_ARG_NAME_RE = re.compile(r"^[a-z][a-z0-9_]*$")
_KEY_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_-]*$")
_ENV_REF_RE = re.compile(r"^\$[A-Z][A-Z0-9_]*$")
MAX_ARG_VALUE = 4096
MAX_CONFIG_ENTRIES = 24


def _parse_config(raw: Any, node_label: str) -> Dict[str, Any]:
    """Shape-check execution config; capability-level checks live in validate().

    Secrets are never accepted as literals: an env reference (``$NAME``) is
    stored instead and resolved only in the isolated child environment.
    """
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise WorkflowError(f"{node_label}.config must be an object")
    unknown = set(raw) - {"arguments", "env", "headers", "timeout_s", "tool"}
    if unknown:
        raise WorkflowError(f"{node_label}.config has unknown keys: {sorted(unknown)}")
    config: Dict[str, Any] = {}
    for section in ("arguments", "env", "headers"):
        values = raw.get(section)
        if values is None:
            continue
        if not isinstance(values, dict) or len(values) > MAX_CONFIG_ENTRIES:
            raise WorkflowError(f"{node_label}.config.{section} must be a small object")
        clean: Dict[str, str] = {}
        for key, value in values.items():
            name = str(key)
            pattern = _ARG_NAME_RE if section == "arguments" else _KEY_RE
            if not pattern.match(name):
                raise WorkflowError(f"{node_label}.config.{section} key {name!r} is invalid")
            if section == "headers":
                name = name.lower()
            elif section == "env":
                name = name.upper()
            if not isinstance(value, (str, int, float, bool)):
                raise WorkflowError(f"{node_label}.config.{section}[{name!r}] must be a scalar")
            text = str(value)
            if len(text) > MAX_ARG_VALUE:
                raise WorkflowError(f"{node_label}.config.{section}[{name!r}] is too long")
            if section in ("env", "headers") and not _ENV_REF_RE.match(text):
                raise WorkflowError(
                    f"{node_label}.config.{section}[{name!r}] must be a $ENV_VAR reference")
            # Tool arguments keep their JSON type: an MCP integer schema must
            # actually receive an integer, not the string "2".
            clean[name] = text if section in ("env", "headers") else value
        config[section] = clean
    if "tool" in raw:
        tool = str(raw["tool"])
        if not _ARG_NAME_RE.match(tool) or len(tool) > 64:
            raise WorkflowError(f"{node_label}.config.tool is invalid")
        config["tool"] = tool
    if "timeout_s" in raw:
        value = raw["timeout_s"]
        if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 3600:
            raise WorkflowError(f"{node_label}.config.timeout_s must be 1..3600")
        config["timeout_s"] = value
    return config


def parse_spec(payload: Any, *, workflow_id: Optional[str] = None,
               revision: Optional[int] = None,
               created_at: str = "") -> WorkflowSpec:
    """Turn a JSON body into a :class:`WorkflowSpec`. Shape only, no semantics.

    Semantic checks (does the module exist, is the graph acyclic) belong to
    :func:`validate`, because they need the registry and produce per-node
    problems the editor can point at.
    """
    if not isinstance(payload, dict):
        raise WorkflowError("workflow must be a JSON object")
    for key in ("nodes", "edges"):
        if key in payload and not isinstance(payload[key], list):
            raise WorkflowError(f"{key!r} must be a list")
    if not isinstance(payload.get("nodes", []), list):
        raise WorkflowError("'nodes' must be a list")

    nodes: List[NodeSpec] = []
    for index, raw in enumerate(payload.get("nodes") or []):
        if not isinstance(raw, dict):
            raise WorkflowError(f"nodes[{index}] must be an object")
        inputs_raw = raw.get("inputs") or {}
        if not isinstance(inputs_raw, dict):
            raise WorkflowError(f"nodes[{index}].inputs must be an object")
        inputs: Dict[str, Dict[str, str]] = {}
        for name, ref in inputs_raw.items():
            if not isinstance(ref, dict):
                raise WorkflowError(
                    f"nodes[{index}].inputs[{name!r}] must be an object")
            clean: Dict[str, str] = {}
            if "node" in ref:
                clean = {"node": str(ref.get("node") or ""),
                         "output": str(ref.get("output") or "")}
            elif "literal" in ref:
                clean = {"literal": str(ref.get("literal") or "")}
            else:
                raise WorkflowError(
                    f"nodes[{index}].inputs[{name!r}] must be "
                    f"{{'node','output'}} or {{'literal'}}")
            inputs[str(name)] = clean
        nodes.append(NodeSpec(
            id=str(raw.get("id") or ""),
            module_id=str(raw.get("module_id") or ""),
            capability=str(raw.get("capability") or ""),
            label=_text(raw.get("label"), MAX_NAME),
            x=_number(raw.get("x")),
            y=_number(raw.get("y")),
            inputs=inputs,
            config=_parse_config(raw.get("config"), f"nodes[{index}]"),
        ))

    edges: List[EdgeSpec] = []
    for index, raw in enumerate(payload.get("edges") or []):
        if not isinstance(raw, dict):
            raise WorkflowError(f"edges[{index}] must be an object")
        edges.append(EdgeSpec(
            id=str(raw.get("id") or f"e{index + 1}"),
            source=str(raw.get("source") or raw.get("from") or ""),
            target=str(raw.get("target") or raw.get("to") or ""),
        ))

    return WorkflowSpec(
        workflow_id=workflow_id or str(payload.get("workflow_id") or "") or new_workflow_id(),
        name=_text(payload.get("name"), MAX_NAME),
        description=_text(payload.get("description"), MAX_DESCRIPTION),
        subject=str(payload.get("subject") or "").strip(),
        nodes=tuple(nodes),
        edges=tuple(edges),
        revision=int(revision if revision is not None else (payload.get("revision") or 1)),
        created_at=created_at or str(payload.get("created_at") or "") or utc_now_iso(),
        updated_at=str(payload.get("updated_at") or "") or utc_now_iso(),
    )


def from_record(data: Dict[str, Any]) -> WorkflowSpec:
    """Read a stored workflow. A schema we do not know is refused, not guessed."""
    schema = str(data.get("schema") or "")
    if schema != WORKFLOW_SCHEMA:
        raise WorkflowError(
            f"unsupported workflow schema {schema!r}; this build reads {WORKFLOW_SCHEMA!r}")
    spec = parse_spec(data, workflow_id=str(data.get("workflow_id") or ""))
    last_run_at = str(data.get("last_run_at") or "")
    return WorkflowSpec(
        workflow_id=spec.workflow_id, name=spec.name, description=spec.description,
        subject=spec.subject, nodes=spec.nodes, edges=spec.edges,
        revision=spec.revision, created_at=spec.created_at,
        updated_at=spec.updated_at, last_run_at=last_run_at,
    )


# ---------------------------------------------------------------------------
# validation
# ---------------------------------------------------------------------------


def _module_table(root: Path, extra_dirs: Sequence[Path]) -> Dict[str, Any]:
    return {entry.id: entry
            for entry in registry_mod.discover(extra_dirs=extra_dirs, root=root)}


def _safe_relative(path: str) -> bool:
    if not path or path.startswith(("/", "\\")) or re.match(r"^[A-Za-z]:", path):
        return False
    parts = [p for p in re.split(r"[\\/]+", path) if p not in ("", ".")]
    return bool(parts) and ".." not in parts


def validate(spec: WorkflowSpec, *, root: Path = None,
             extra_dirs: Sequence[Path] = ()) -> List[Problem]:
    """Everything that must be true before a workflow is stored or run."""
    root = Path(root) if root is not None else registry_mod.default_root()
    problems: List[Problem] = []

    if not spec.name:
        problems.append(Problem("W-02", "workflow needs a name"))
    if not spec.nodes:
        problems.append(Problem("W-03", "workflow needs at least one node"))
    if len(spec.nodes) > MAX_NODES:
        problems.append(Problem("W-03", f"at most {MAX_NODES} nodes are allowed, "
                                        f"got {len(spec.nodes)}"))
    if len(spec.edges) > MAX_EDGES:
        problems.append(Problem("W-10", f"at most {MAX_EDGES} edges are allowed"))

    if not spec.subject:
        problems.append(Problem("W-16", "workflow needs a subject directory"))
    elif not Path(spec.subject).expanduser().is_dir():
        problems.append(Problem("W-16", "subject is not an existing directory"))

    modules = _module_table(root, extra_dirs)
    seen: Dict[str, int] = {}
    caps: Dict[str, Optional[Capability]] = {}

    for node in spec.nodes:
        if not NODE_ID_RE.match(node.id or ""):
            problems.append(Problem(
                "W-04", f"node id {node.id!r} must match {NODE_ID_RE.pattern}", node.id))
            continue
        if node.id in seen:
            problems.append(Problem("W-05", f"duplicate node id {node.id!r}", node.id))
            continue
        seen[node.id] = 1

        entry = modules.get(node.module_id)
        if entry is None:
            problems.append(Problem(
                "W-06", f"module {node.module_id!r} is not installed", node.id))
            caps[node.id] = None
            continue
        if not entry.healthy:
            problems.append(Problem(
                "W-08", f"module {node.module_id!r} is unusable: "
                        f"{'; '.join(entry.problems[:2])}", node.id))
        try:
            cap = entry.manifest.capability(node.capability)
        except KeyError:
            available = ", ".join(c.name for c in entry.manifest.capabilities) or "none"
            problems.append(Problem(
                "W-07", f"module {node.module_id!r} has no capability "
                        f"{node.capability!r} (has: {available})", node.id))
            caps[node.id] = None
            continue
        caps[node.id] = cap
        cfg = node.config
        for name in cfg.get("arguments", {}):
            if name not in cap.argument_names:
                problems.append(Problem(
                    "W-17", f"argument {name!r} is not declared by capability "
                            f"{node.capability!r}", node.id))
        for name in cfg.get("env", {}):
            if name not in (entry.manifest.permissions.get("env") or []):
                problems.append(Problem(
                    "W-18", f"environment key {name!r} is not permitted by module "
                            f"{node.module_id!r}", node.id))
        for name in cfg.get("headers", {}):
            if name not in cap.http_headers:
                problems.append(Problem(
                    "W-19", f"header {name!r} is not declared by capability "
                            f"{node.capability!r}", node.id))
        if "tool" in cfg and cfg["tool"] not in (set(cap.mcp_tools) |
                                                  ({cap.tool} if cap.tool else set())):
            problems.append(Problem(
                "W-21", f"tool {cfg['tool']!r} is not declared by capability "
                        f"{node.capability!r}", node.id))
        if "timeout_s" in cfg and cfg["timeout_s"] > cap.timeout_s:
            problems.append(Problem(
                "W-20", f"timeout_s cannot exceed the capability limit "
                        f"({cap.timeout_s}s)", node.id))

    preds: Dict[str, List[str]] = {n.id: [] for n in spec.nodes}
    seen_edges: Dict[Tuple[str, str], str] = {}
    for edge in spec.edges:
        if edge.source not in preds or edge.target not in preds:
            problems.append(Problem(
                "W-09", f"edge {edge.id!r} references an unknown node", None))
            continue
        if edge.source == edge.target:
            problems.append(Problem(
                "W-09", f"node {edge.source!r} cannot depend on itself", edge.source))
            continue
        key = (edge.source, edge.target)
        if key in seen_edges:
            problems.append(Problem(
                "W-09", f"duplicate edge {edge.source!r} -> {edge.target!r}", edge.target))
            continue
        seen_edges[key] = edge.id
        preds[edge.target].append(edge.source)

    # Input wiring. A node may only consume a *direct* predecessor's output:
    # anything else would be a hidden dependency the graph does not show, and
    # the execution order would not guarantee the file exists yet.
    for node in spec.nodes:
        cap = caps.get(node.id)
        if cap is None:
            continue
        if len(node.inputs) > len(cap.inputs) + MAX_LITERALS_PER_NODE:
            problems.append(Problem(
                "W-15", f"too many inputs ({len(node.inputs)})", node.id))
        for name, ref in node.inputs.items():
            if name not in cap.inputs:
                declared = ", ".join(cap.inputs) or "none"
                problems.append(Problem(
                    "W-13", f"capability {node.capability!r} does not declare input "
                            f"{name!r} (declares: {declared})", node.id))
                continue
            if "literal" in ref:
                raw = ref.get("literal") or ""
                if len(raw.encode("utf-8")) > MAX_LITERAL_BYTES:
                    problems.append(Problem(
                        "W-15", f"literal input {name!r} exceeds "
                                f"{MAX_LITERAL_BYTES} bytes", node.id))
                continue
            source = ref.get("node") or ""
            output = ref.get("output") or ""
            if source not in preds:
                problems.append(Problem(
                    "W-12", f"input {name!r} reads from unknown node {source!r}", node.id))
                continue
            if source not in preds[node.id]:
                problems.append(Problem(
                    "W-12", f"input {name!r} reads from {source!r}, which is not a "
                            f"direct predecessor", node.id))
                continue
            if output != "result.json" and not _safe_relative(output):
                problems.append(Problem(
                    "W-14", f"input {name!r} output {output!r} must be a relative "
                            f"path inside the upstream run", node.id))
                continue
            upstream = caps.get(source)
            if upstream is not None and output != "result.json" \
                    and output not in upstream.outputs:
                declared = ", ".join(upstream.outputs) or "none"
                problems.append(Problem(
                    "W-14", f"input {name!r} reads {output!r}, which upstream "
                            f"{source!r} does not declare (declares: {declared})", node.id))

    try:
        order(spec)
    except WorkflowCycle as exc:
        problems.append(Problem(
            "W-11", f"workflow has a cycle through {', '.join(exc.nodes)}",
            exc.nodes[0] if exc.nodes else None))

    return problems


class WorkflowCycle(Exception):
    def __init__(self, nodes: Sequence[str]) -> None:
        self.nodes = list(nodes)
        super().__init__(f"cycle through {', '.join(self.nodes)}")


def order(spec: WorkflowSpec) -> List[str]:
    """Topological order, stable with respect to the stored node order.

    Kahn's algorithm with a queue sorted by original index: the same graph always
    executes in the same order, which is what makes the run record comparable
    between two attempts.
    """
    preds = spec.predecessors()
    index = {node.id: i for i, node in enumerate(spec.nodes)}
    remaining = {node_id: len(parents) for node_id, parents in preds.items()}
    successors: Dict[str, List[str]] = {node.id: [] for node in spec.nodes}
    for edge in spec.edges:
        if edge.source in successors and edge.target in preds:
            successors[edge.source].append(edge.target)

    ready = sorted([n for n, count in remaining.items() if count == 0], key=index.get)
    out: List[str] = []
    while ready:
        current = ready.pop(0)
        out.append(current)
        for child in successors.get(current, []):
            remaining[child] -= 1
            if remaining[child] == 0:
                ready.append(child)
        ready.sort(key=index.get)

    if len(out) != len(spec.nodes):
        stuck = [n for n in index if n not in set(out)]
        raise WorkflowCycle(stuck)
    return out


# ---------------------------------------------------------------------------
# storage
# ---------------------------------------------------------------------------


def workflows_dir(root: Path) -> Path:
    return Path(root) / WORKFLOWS_DIRNAME


def _record_path(root: Path, workflow_id: str) -> Path:
    """Resolve one workflow file, refusing anything that could escape the dir."""
    if not WORKFLOW_ID_RE.match(workflow_id or ""):
        raise WorkflowError(f"invalid workflow id {workflow_id!r}")
    base = workflows_dir(root).resolve()
    candidate = (base / f"{workflow_id}.json").resolve()
    try:
        candidate.relative_to(base)
    except ValueError:
        raise WorkflowError("workflow path escapes the workflows directory") from None
    return candidate


def save(spec: WorkflowSpec, root: Path = None,
         extra_dirs: Sequence[Path] = ()) -> WorkflowSpec:
    """Validate then write. Returns what was written (with a fresh ``revision``)."""
    root = Path(root) if root is not None else registry_mod.default_root()
    problems = validate(spec, root=root, extra_dirs=tuple(extra_dirs))
    if problems:
        raise WorkflowInvalid(problems)

    existing: Optional[WorkflowSpec] = None
    path = _record_path(root, spec.workflow_id)
    if path.is_file():
        try:
            existing = from_record(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError, WorkflowError):
            existing = None

    stamped = WorkflowSpec(
        workflow_id=spec.workflow_id,
        name=spec.name,
        description=spec.description,
        subject=str(Path(spec.subject).expanduser()),
        nodes=spec.nodes,
        edges=spec.edges,
        revision=(existing.revision + 1) if existing else 1,
        created_at=(existing.created_at if existing else spec.created_at),
        updated_at=utc_now_iso(),
        last_run_at=(existing.last_run_at if existing else spec.last_run_at),
    )
    payload = json.dumps(stamped.to_dict(), indent=2, ensure_ascii=False) + "\n"
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        write_text_files([(path, payload)])
    except (OSError, ReportWriteError) as exc:
        raise WorkflowError(f"could not write {path.name}: {exc}") from exc
    return stamped


def load(workflow_id: str, root: Path = None) -> WorkflowSpec:
    root = Path(root) if root is not None else registry_mod.default_root()
    path = _record_path(root, workflow_id)
    if not path.is_file():
        raise KeyError(workflow_id)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise WorkflowError(f"workflow record is unreadable: {exc}") from exc
    return from_record(data)


def list_all(root: Path = None) -> List[WorkflowSpec]:
    """Every stored workflow, newest first. A corrupt file is skipped."""
    root = Path(root) if root is not None else registry_mod.default_root()
    base = workflows_dir(root)
    if not base.is_dir():
        return []
    found: List[WorkflowSpec] = []
    for child in sorted(base.glob("*.json")):
        try:
            found.append(from_record(json.loads(child.read_text(encoding="utf-8"))))
        except (OSError, ValueError, WorkflowError):
            continue
    found.sort(key=lambda s: (s.updated_at, s.workflow_id), reverse=True)
    return found


def remove(workflow_id: str, root: Path = None) -> None:
    root = Path(root) if root is not None else registry_mod.default_root()
    path = _record_path(root, workflow_id)
    if not path.is_file():
        raise KeyError(workflow_id)
    path.unlink()


def mark_last_run(workflow_id: str, when: str, root: Path = None) -> None:
    """Record when the workflow last ran, without bumping the revision.

    The revision is an edit counter; a run is not an edit, and rewriting a
    workflow's revision on every execution would make optimistic concurrency
    meaningless for a user who left the editor open.
    """
    root = Path(root) if root is not None else registry_mod.default_root()
    path = _record_path(root, workflow_id)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    data["last_run_at"] = when
    try:
        write_text_files([(path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")])
    except ReportWriteError:
        pass


# ---------------------------------------------------------------------------
# execution
# ---------------------------------------------------------------------------


@dataclass
class NodeResult:
    node_id: str
    label: str
    module_id: str
    capability: str
    state: str = "queued"
    verdict: Optional[str] = None
    verdict_code: Optional[int] = None
    task_id: Optional[str] = None
    duration_ms: int = 0
    rows: int = 0
    items: int = 0
    evidence: int = 0
    error: Optional[str] = None
    reason: str = ""
    started_at: str = ""
    finished_at: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "node_id": self.node_id,
            "label": self.label,
            "module_id": self.module_id,
            "capability": self.capability,
            "state": self.state,
            "verdict": self.verdict,
            "verdict_code": self.verdict_code,
            "task_id": self.task_id,
            "duration_ms": self.duration_ms,
            "rows": self.rows,
            "items": self.items,
            "evidence": self.evidence,
            "error": self.error,
            "reason": self.reason,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
        }


@dataclass
class WorkflowRun:
    run_id: str
    workflow_id: str
    workflow_name: str
    revision: int
    state: str
    verdict: Optional[str]
    verdict_code: Optional[int]
    started_at: str
    finished_at: str
    nodes: List[NodeResult]
    order: List[str]
    task_directory: Path

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": RUN_SCHEMA,
            "run_id": self.run_id,
            "workflow_id": self.workflow_id,
            "workflow_name": self.workflow_name,
            "workflow_revision": self.revision,
            "state": self.state,
            "verdict": self.verdict,
            "verdict_code": self.verdict_code,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "order": list(self.order),
            "nodes": [n.to_dict() for n in self.nodes],
        }


def _write_run(run: WorkflowRun) -> None:
    """Rewrite the run record in place. Atomic, so a poll never sees half of it."""
    target = run.task_directory / RUN_RECORD_FILENAME
    try:
        write_text_files([(target, json.dumps(run.to_dict(), indent=2,
                                              ensure_ascii=False) + "\n")])
    except ReportWriteError:
        # The run must not fail because its own progress file could not be
        # written; the task record and the event log still tell the story.
        pass


def load_run(directory: Path) -> Optional[Dict[str, Any]]:
    path = Path(directory) / RUN_RECORD_FILENAME
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _resolve_input(ref: Dict[str, str], *, results: Dict[str, NodeResult],
                   run_dirs: Dict[str, Path], directory: Path, node_id: str,
                   name: str) -> Tuple[Optional[Path], str]:
    """Turn one input reference into a real file path, or explain why not."""
    if "literal" in ref:
        target = directory / "wf-input" / f"{node_id}-{name}.txt"
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            target.write_text(ref.get("literal") or "", encoding="utf-8")
        except OSError as exc:
            return None, f"could not materialise literal input {name!r}: {exc}"
        return target, ""

    source = ref.get("node") or ""
    output = ref.get("output") or "result.json"
    if source not in results or results[source].state != "succeeded":
        return None, f"upstream {source!r} did not succeed"
    upstream_dir = run_dirs.get(source)
    if upstream_dir is None:
        return None, f"upstream {source!r} produced no run directory"
    candidate = (upstream_dir / output).resolve()
    try:
        candidate.relative_to(upstream_dir.resolve())
    except ValueError:
        return None, f"output {output!r} escapes the upstream run directory"
    if not candidate.is_file():
        return None, (f"upstream {source!r} did not produce {output!r} "
                      f"(it declares: {output or 'nothing'})")
    return candidate, ""


def _aggregate(nodes: Sequence[NodeResult]) -> Tuple[str, Optional[str], int]:
    """Fold node results into ``(state, verdict, exit_code)``.

    One node that could not run at all makes the workflow *failed with no
    verdict*: its exit code must not be 0, and the report must not be able to
    render a conclusion that was never reached. Everything else is a real
    conclusion, even when that conclusion is FAIL.
    """
    broken = [n for n in nodes if n.state == "failed"]
    if broken:
        verdicts = [n.verdict for n in broken if n.verdict]
        if len(verdicts) == len(broken) and verdicts:
            verdict = max(verdicts, key=lambda v: VERDICT_RANK.get(v, 0))
            return "succeeded", verdict, verdict_to_exit(verdict)
        return "failed", None, 4

    ran = [n for n in nodes if n.state == "succeeded" and n.verdict]
    if not ran:
        return "failed", None, 4
    verdict = max((n.verdict for n in ran), key=lambda v: VERDICT_RANK.get(v, 0))
    return "succeeded", verdict, verdict_to_exit(verdict)


def prepare(spec: WorkflowSpec, *, root: Path = None) -> WorkflowRun:
    """Create the workflow-level task and the empty run record.

    Separated from :func:`execute` so the HTTP layer can answer with a real run
    id *before* any module starts. Returning an id that only exists once a
    background thread gets around to it would make the first poll a race.
    """
    root = Path(root) if root is not None else registry_mod.default_root()
    subject = Path(spec.subject).expanduser()

    task: Task = create_task(
        module_id=WORKFLOW_MODULE_ID, capability=WORKFLOW_CAPABILITY,
        subject={
            "kind": "workflow",
            "locator": str(subject),
            "workflow_id": spec.workflow_id,
            "workflow_name": spec.name,
            "workflow_revision": spec.revision,
        },
        inputs={},
    )
    directory = task_dir(workspace_dir(str(subject), root), task.task_id)
    directory.mkdir(parents=True, exist_ok=True)
    save_task(task, directory)
    eventbus.publish(root, "TASK_CREATED", task_id=task.task_id,
                     workflow_id=spec.workflow_id, module_id=WORKFLOW_MODULE_ID,
                     capability=WORKFLOW_CAPABILITY,
                     payload={"nodes": len(spec.nodes), "revision": spec.revision})

    nodes = [NodeResult(node_id=n.id, label=n.label or n.id,
                        module_id=n.module_id, capability=n.capability)
             for n in spec.nodes]
    run = WorkflowRun(run_id=task.task_id, workflow_id=spec.workflow_id,
                      workflow_name=spec.name, revision=spec.revision,
                      state="queued", verdict=None, verdict_code=None,
                      started_at=utc_now_iso(), finished_at="", nodes=nodes,
                      order=order(spec), task_directory=directory)
    _write_run(run)
    return run


def execute(run: WorkflowRun, spec: WorkflowSpec, *, root: Path = None,
            extra_dirs: Sequence[Path] = (),
            deadline_s: int = MAX_WORKFLOW_SECONDS) -> WorkflowRun:
    """Run every node in order, then fold the results into one verdict."""
    root = Path(root) if root is not None else registry_mod.default_root()
    extra_dirs = tuple(extra_dirs)

    # Imported here so a pure-data read path never pulls the scanner in.
    from .runner import run_capability

    directory = run.task_directory
    subject = Path(spec.subject).expanduser()

    def parent_cancel() -> bool:
        # Cancelling the workflow-level task stops the current node and skips
        # every node after it. Node-level markers still work independently.
        return control_mod.is_requested(directory)

    def emit(type_: str, **kwargs: Any) -> None:
        payload = dict(kwargs.pop("data", None) or {})
        level = kwargs.pop("level", "info")
        node_id = payload.get("node_id")
        eventbus.publish(root, type_, task_id=run.run_id,
                         workflow_id=spec.workflow_id, run_id=run.run_id,
                         node_id=node_id, module_id=WORKFLOW_MODULE_ID,
                         capability=WORKFLOW_CAPABILITY,
                         payload=payload, level=level, **kwargs)

    task = load_task(directory)
    run.state = "running"
    task = task.replaced(state="running")
    save_task(task, directory)
    emit("TASK_STARTED")
    emit("WORKFLOW_STARTED", data={"workflow_id": spec.workflow_id,
                                   "order": list(run.order)})
    _write_run(run)

    preds = spec.predecessors()
    nodes = run.nodes
    by_id = {n.node_id: n for n in nodes}
    results: Dict[str, NodeResult] = {}
    run_dirs: Dict[str, Path] = {}
    began = time.time()

    for node_id in run.order:
        node = spec.node(node_id)
        result = by_id[node_id]

        if parent_cancel():
            result.state = "skipped"
            result.reason = "workflow cancellation requested"
            result.finished_at = utc_now_iso()
            results[node_id] = result
            emit("WORKFLOW_NODE_SKIPPED", level="warning",
                 data={"node_id": node_id, "reason": result.reason})
            _write_run(run)
            continue

        if time.time() - began > deadline_s:
            result.state = "skipped"
            result.reason = f"workflow time budget ({deadline_s}s) exhausted"
            result.finished_at = utc_now_iso()
            results[node_id] = result
            emit("WORKFLOW_NODE_FINISHED", level="warning",
                 data={"node_id": node_id, "state": "skipped",
                       "reason": result.reason})
            emit("WORKFLOW_NODE_SKIPPED", level="warning",
                 data={"node_id": node_id, "reason": result.reason})
            _write_run(run)
            continue

        blocked = [p for p in preds.get(node_id, [])
                   if p not in results or results[p].state != "succeeded"]
        if blocked:
            result.state = "skipped"
            result.reason = "upstream did not succeed: " + ", ".join(sorted(blocked))
            result.finished_at = utc_now_iso()
            results[node_id] = result
            emit("WORKFLOW_NODE_FINISHED", level="warning",
                 data={"node_id": node_id, "state": "skipped",
                       "reason": result.reason})
            emit("WORKFLOW_NODE_SKIPPED", level="warning",
                 data={"node_id": node_id, "reason": result.reason})
            _write_run(run)
            continue

        inputs: Dict[str, Path] = {}
        input_error = ""
        for name, ref in node.inputs.items():
            path, problem = _resolve_input(ref, results=results, run_dirs=run_dirs,
                                           directory=directory, node_id=node_id,
                                           name=name)
            if path is None:
                input_error = problem
                break
            inputs[name] = path
        if input_error:
            result.state = "failed"
            result.error = input_error
            result.reason = "input could not be resolved"
            result.finished_at = utc_now_iso()
            results[node_id] = result
            emit("WORKFLOW_NODE_FINISHED", level="error",
                 data={"node_id": node_id, "state": "failed",
                       "reason": result.reason, "detail": input_error})
            emit("WORKFLOW_NODE_FAILED", level="error",
                 data={"node_id": node_id, "reason": result.reason,
                       "detail": input_error})
            _write_run(run)
            continue

        result.state = "running"
        result.started_at = utc_now_iso()
        _write_run(run)
        emit("WORKFLOW_NODE_STARTED", data={"node_id": node_id,
                                            "module_id": node.module_id,
                                            "capability": node.capability})

        def resolve_refs(mapping: Dict[str, str]) -> Dict[str, str]:
            resolved = {}
            for key, value in mapping.items():
                if value.startswith("$"):
                    actual = os.environ.get(value[1:], "")
                    if actual:
                        resolved[key] = actual
                else:
                    resolved[key] = value
            return resolved

        cfg = node.config
        try:
            outcome = run_capability(
                module_id=node.module_id, capability=node.capability,
                subject=subject, inputs=inputs, root=root,
                extra_dirs=extra_dirs, parent_task_id=run.run_id,
                workflow_id=spec.workflow_id, node_id=node_id,
                arguments=dict(cfg.get("arguments") or {}),
                tool_override=cfg.get("tool"),
                env_overrides=resolve_refs(cfg.get("env") or {}),
                http_headers=resolve_refs(cfg.get("headers") or {}),
                http_payload=({"__body_file__": str(inputs["body"])}
                              if "body" in inputs else None),
                timeout_override=cfg.get("timeout_s"),
                cancel_check=parent_cancel,
            )
        except Exception as exc:  # noqa: BLE001 - the engine must keep going
            result.state = "failed"
            result.error = f"{type(exc).__name__}: {exc}"
            result.reason = "engine error while invoking the module"
            result.finished_at = utc_now_iso()
            results[node_id] = result
            emit("WORKFLOW_NODE_FINISHED", level="error",
                 data={"node_id": node_id, "state": "failed",
                       "reason": result.reason, "detail": result.error})
            emit("WORKFLOW_NODE_FAILED", level="error",
                 data={"node_id": node_id, "reason": result.reason,
                       "detail": result.error})
            _write_run(run)
            continue

        envelope = outcome.envelope
        result.state = outcome.task.state
        result.verdict = outcome.task.verdict
        result.verdict_code = outcome.task.verdict_code
        result.task_id = outcome.task.task_id
        result.duration_ms = int(envelope.duration_ms) if envelope else 0
        result.rows = len(envelope.rows) if envelope else 0
        result.items = envelope.total_items() if envelope else 0
        result.evidence = len(envelope.evidence) if envelope else 0
        result.error = envelope.error if envelope else None
        result.finished_at = utc_now_iso()
        if outcome.task.state == "failed" and not result.reason:
            result.reason = "module produced no conclusion"
        results[node_id] = result
        run_dirs[node_id] = run_dir(workspace_dir(str(subject), root),
                                    outcome.task.task_id, outcome.run_id)
        emit("WORKFLOW_NODE_FINISHED",
             level="error" if result.state == "failed" else "info",
             data={"node_id": node_id, "state": result.state,
                   "verdict": result.verdict, "task_id": result.task_id,
                   "duration_ms": result.duration_ms})
        if result.state == "failed":
            emit("WORKFLOW_NODE_FAILED", level="error",
                 data={"node_id": node_id, "task_id": result.task_id,
                       "reason": result.reason or "module produced no conclusion",
                       "detail": result.error})
        _write_run(run)

    cancelled = parent_cancel()
    state, verdict, code = _aggregate(nodes)
    if cancelled:
        # A cancellation is not a verdict. Keep the results already produced,
        # but the workflow itself has a terminal cancelled state and no verdict.
        state, verdict, code = "cancelled", None, INCOMPLETE
    counts = {
        "nodes": len(nodes),
        "succeeded": sum(1 for n in nodes if n.state == "succeeded"),
        "failed": sum(1 for n in nodes if n.state == "failed"),
        "skipped": sum(1 for n in nodes if n.state == "skipped"),
        "evidence": sum(n.evidence for n in nodes),
    }
    # A skipped node is "not checked", which is a warning at workflow level even
    # when everything that did run passed -- a half-executed workflow must not
    # read like a clean bill of health.
    if state == "succeeded" and verdict == "PASS" and counts["skipped"]:
        verdict, code = "WARNING", verdict_to_exit("WARNING")

    run.state = state
    run.verdict = verdict
    run.verdict_code = code
    run.finished_at = utc_now_iso()
    _write_run(run)

    if cancelled:
        control_mod.confirm_cancel(root, run.run_id, killed=False,
                                   transport=WORKFLOW_MODULE_ID,
                                   detail="workflow cancellation requested")
        emit("WORKFLOW_FAILED", level="warning",
             data={"workflow_id": spec.workflow_id, "counts": counts,
                   "detail": "workflow cancelled; no verdict was produced"})
    elif state == "failed":
        emit("WORKFLOW_FAILED", level="error",
             data={"workflow_id": spec.workflow_id, "counts": counts,
                   "detail": "one or more nodes produced no conclusion"})
        emit("TASK_FAILED", level="error",
             data={"reason": "WORKFLOW_NODE_FAILED", "counts": counts})
    else:
        emit("WORKFLOW_FINISHED",
             level="warning" if verdict in ("WARNING", "FAIL") else "info",
             data={"workflow_id": spec.workflow_id, "verdict": verdict,
                   "verdict_code": code, "counts": counts})
        emit("VERDICT_DECIDED", data={"verdict": verdict})
        emit("TASK_SUCCEEDED", data={"verdict": verdict, "exit_code": code,
                                     "counts": counts})

    if not cancelled:
        save_task(task.replaced(state=state, verdict=verdict, verdict_code=code,
                                counts=counts), directory)
    return run


def run_workflow(spec: WorkflowSpec, *, root: Path = None,
                 extra_dirs: Sequence[Path] = (),
                 deadline_s: int = MAX_WORKFLOW_SECONDS) -> WorkflowRun:
    """Validate, prepare and execute in one call. The synchronous entry point."""
    root = Path(root) if root is not None else registry_mod.default_root()
    problems = validate(spec, root=root, extra_dirs=tuple(extra_dirs))
    if problems:
        raise WorkflowInvalid(problems)
    run = prepare(spec, root=root)
    return execute(run, spec, root=root, extra_dirs=extra_dirs,
                   deadline_s=deadline_s)


# ---------------------------------------------------------------------------
# process-wide run registry
# ---------------------------------------------------------------------------

#: ``workflow_id -> run task id``. Used to refuse a second concurrent run of the
#: same workflow: two runs would write into two separate task directories, which
#: is safe on disk, but it makes "the current result" ambiguous in the UI and it
#: doubles the load a single click can create.
_ACTIVE_LOCK = threading.Lock()
_ACTIVE: Dict[str, str] = {}


def active_runs() -> Dict[str, str]:
    with _ACTIVE_LOCK:
        return dict(_ACTIVE)


def is_active(workflow_id: str) -> bool:
    with _ACTIVE_LOCK:
        return workflow_id in _ACTIVE


class AlreadyRunning(Exception):
    """This workflow is already executing in this server process."""


class TooManyRuns(Exception):
    """The process-wide concurrency cap was reached."""


def start(spec: WorkflowSpec, *, root: Path = None,
          extra_dirs: Sequence[Path] = ()) -> str:
    """Reserve a slot, create the run record, execute in a background thread.

    Returns the run id (the workflow-level task id) immediately. Validation and
    task creation both happen on the request thread: an invalid workflow is a
    4xx the user can act on, not a background thread that fails invisibly.
    """
    root = Path(root) if root is not None else registry_mod.default_root()
    extra_dirs = tuple(extra_dirs)
    problems = validate(spec, root=root, extra_dirs=extra_dirs)
    if problems:
        raise WorkflowInvalid(problems)

    with _ACTIVE_LOCK:
        if spec.workflow_id in _ACTIVE:
            raise AlreadyRunning(spec.workflow_id)
        if len(_ACTIVE) >= MAX_CONCURRENT_RUNS:
            raise TooManyRuns(f"at most {MAX_CONCURRENT_RUNS} workflows may run at once")
        _ACTIVE[spec.workflow_id] = "pending"

    try:
        run = prepare(spec, root=root)
    except Exception:
        with _ACTIVE_LOCK:
            _ACTIVE.pop(spec.workflow_id, None)
        raise

    with _ACTIVE_LOCK:
        _ACTIVE[spec.workflow_id] = run.run_id

    def worker() -> None:
        try:
            execute(run, spec, root=root, extra_dirs=extra_dirs)
            mark_last_run(spec.workflow_id, run.finished_at, root=root)
        except Exception as exc:  # noqa: BLE001 - never kill the server thread
            if _LOG is not None:
                _LOG(f"workflow {spec.workflow_id} crashed: "
                     f"{type(exc).__name__}: {exc}")
        finally:
            with _ACTIVE_LOCK:
                _ACTIVE.pop(spec.workflow_id, None)

    threading.Thread(target=worker, name=f"wf-{spec.workflow_id}",
                     daemon=True).start()
    return run.run_id


_LOG: Optional[Any] = None


def set_logger(fn) -> None:
    """Let the server route background-run failures to its own log."""
    global _LOG
    _LOG = fn
