"""Data models for Holon's federated SMART objective & architecture graph.

Layer: L1 (`holon.graph.models`, stdlib-only).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class GraphNode:
    """One entity in a workspace's federated objective/architecture graph."""

    id: str
    qid: str
    ns: str
    kind: str
    state: str
    title: str
    path: str
    fields: dict[str, Any] = field(default_factory=dict)
    relations: dict[str, list[str]] = field(default_factory=dict)


@dataclass(frozen=True)
class GraphEdge:
    """One directed relation between two entities (local or cross-repo)."""

    src: str
    rel: str
    dst: str
    ns: str
    path: str = ""
    cross_repo: bool = False


@dataclass(frozen=True)
class DiskArtifact:
    """An unindexed script or process descriptor discovered on disk."""

    ns: str
    rel_path: str
    abs_path: Path
    artifact_kind: str  # "script" | "process" | "schedule"
    shared_util: bool = False
    deprecated: bool = False


@dataclass(frozen=True)
class ProcessTelemetry:
    """Optional runtime telemetry stats for one process (keyed by qid or bare id)."""

    process_qid: str
    runs: int = 0
    pass_rate: float = 0.0
    avg_tokens_in: float = 0.0
    avg_cost: float = 0.0
    output_variance: float | None = None


@dataclass(frozen=True)
class GapFinding:
    """One deterministic gap or QA finding produced by the 5-check validator."""

    code: str            # GAP_COVERAGE | GAP_AMBIGUITY | GAP_ORPHAN | GAP_GUARD | GAP_CRYSTALLIZE
    severity: str        # error | warning | info
    category: str        # specific sub-rule
    repo: str            # namespace (e.g. "venture:career-pipeline" | "holding")
    entity_id: str       # qualified or bare id / script path
    message: str
    why_it_matters: str
    remediation: str
    owner_altitude: str  # emp | hod | ceo | board

    def to_dict(self) -> dict[str, str]:
        return asdict(self)


@dataclass(frozen=True)
class AlignmentScore:
    """Deterministic 0-100 alignment scorecard for one scope (repo or whole workspace).

    When a scope has zero objectives (`objective_count == 0` / `initialized == False`),
    `total` is `None` so dashboards and briefs report `"N/A (0 OB-*)"` instead of a
    vacuous `100.0/100`.
    """

    scope: str
    total: float | None
    coverage: float
    smart_clarity: float
    guard_coverage: float
    zero_orphan: float
    freshness: float
    objective_count: int = 0
    initialized: bool = True

    def display(self) -> str:
        if not self.initialized or self.total is None:
            return "N/A (0 OB-*)"
        return f"{self.total:.1f}/100"

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["display"] = self.display()
        return d


@dataclass
class WorkspaceGraph:
    """Read-only federated graph loaded across holding, ventures, and shared services."""

    home: Path
    repos: dict[str, Path] = field(default_factory=dict)
    entities: dict[str, GraphNode] = field(default_factory=dict)
    edges: list[GraphEdge] = field(default_factory=list)
    disk_artifacts: list[DiskArtifact] = field(default_factory=list)
    missing_indexes: list[str] = field(default_factory=list)
    loader_notes: list[str] = field(default_factory=list)

    def nodes_for_ns(self, ns: str, *, kind: str | None = None) -> list[GraphNode]:
        return [
            n for n in sorted(self.entities.values(), key=lambda x: x.qid)
            if n.ns == ns and (kind is None or n.kind == kind)
        ]

    def outgoing(self, qid: str, rel: str | None = None) -> list[GraphEdge]:
        return [e for e in self.edges if e.src == qid and (rel is None or e.rel == rel)]

    def incoming(self, qid: str, rel: str | None = None) -> list[GraphEdge]:
        return [e for e in self.edges if e.dst == qid and (rel is None or e.rel == rel)]


@dataclass
class ObjectiveTreeNode:
    """Hierarchical rendering node for `holon graph tree`."""

    qid: str
    kind: str
    state: str
    title: str
    gap_count: int = 0
    children: list[ObjectiveTreeNode] = field(default_factory=list)
    attachments: list[tuple[str, str, str, str]] = field(default_factory=list)  # (rel, qid, state, title)

    def to_dict(self) -> dict[str, Any]:
        return {
            "qid": self.qid,
            "kind": self.kind,
            "state": self.state,
            "title": self.title,
            "gap_count": self.gap_count,
            "attachments": [
                {"rel": r, "qid": q, "state": s, "title": t} for r, q, s, t in self.attachments
            ],
            "children": [c.to_dict() for c in self.children],
        }


@dataclass
class GapReport:
    """Complete deterministic output of `validator.validate_workspace`."""

    home: str
    repos: list[str]
    findings: list[GapFinding]
    scores: dict[str, AlignmentScore]
    overall_score: AlignmentScore
    telemetry: dict[str, ProcessTelemetry] = field(default_factory=dict)

    @property
    def error_count(self) -> int:
        return sum(1 for f in self.findings if f.severity == "error")

    @property
    def warning_count(self) -> int:
        return sum(1 for f in self.findings if f.severity == "warning")

    @property
    def info_count(self) -> int:
        return sum(1 for f in self.findings if f.severity == "info")

    def findings_by_code(self) -> dict[str, list[GapFinding]]:
        out: dict[str, list[GapFinding]] = {}
        for f in self.findings:
            out.setdefault(f.code, []).append(f)
        return out

    def to_dict(self) -> dict[str, Any]:
        return {
            "home": self.home,
            "repos": self.repos,
            "summary": {
                "errors": self.error_count,
                "warnings": self.warning_count,
                "info": self.info_count,
                "total": len(self.findings),
            },
            "overall_score": self.overall_score.to_dict(),
            "scores": {k: v.to_dict() for k, v in sorted(self.scores.items())},
            "findings": [f.to_dict() for f in self.findings],
        }
