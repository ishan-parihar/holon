"""Task-to-objective & process binding validator (L1, stdlib-only).

Validates qualified references such as `<venture>:OB-001`, `holding:IN-001`, and
`<venture>:P-001` against a loaded `WorkspaceGraph`. In strict mode, fabricated
or missing references raise `ValueError`; in non-strict mode, structured
remediation is returned so legacy callers remain backwards compatible.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable

from holon.core.topology import ABSORBED_DEPARTMENTS
from holon.graph.models import WorkspaceGraph

_KERNEL_MAINTENANCE_PREFIXES = (
    "Incident:",
    "Refine skill:",
    "Backup:",
    "Doctor:",
    "Migration:",
    "Platform:",
)


@dataclass(frozen=True)
class TaskBindingResult:
    ok: bool
    objective_ref: str
    process_ref: str
    errors: list[str] = field(default_factory=list)
    remediation: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "objective_ref": self.objective_ref,
            "process_ref": self.process_ref,
            "errors": list(self.errors),
            "remediation": list(self.remediation),
        }


def _resolve_ref(graph: WorkspaceGraph, ref: str, expected_kinds: tuple[str, ...]) -> tuple[bool, str]:
    raw = str(ref or "").strip()
    if not raw:
        return True, ""
    if raw in graph.entities:
        node = graph.entities[raw]
        if node.kind not in expected_kinds:
            return False, f"ref `{raw}` has kind `{node.kind}`, expected one of {expected_kinds}"
        return True, ""
    # Allow shorthand `<slug>:OB-001` matching `venture:<slug>:OB-001` or `service:<slug>:OB-001`.
    matches = [
        n for qid, n in graph.entities.items()
        if n.kind in expected_kinds and (qid == f"venture:{raw}" or qid == f"service:{raw}" or n.id == raw)
    ]
    if len(matches) == 1:
        return True, ""
    if len(matches) > 1:
        return False, f"ambiguous ref `{raw}` matches {[m.qid for m in matches]}; use full qualified id"
    return False, f"unknown ref `{raw}` (not found in workspace graph)"


def validate_task_binding(
    graph: WorkspaceGraph,
    objective_ref: str | None = None,
    process_ref: str | None = None,
    *,
    strict: bool = False,
) -> TaskBindingResult:
    """Validate task bindings against `graph`. Raises `ValueError` only when `strict=True`."""
    obj = str(objective_ref or "").strip()
    proc = str(process_ref or "").strip()
    errors: list[str] = []
    remediation: list[str] = []

    if strict and not obj and not proc:
        errors.append("strict task binding requires at least one objective_ref or process_ref")
        remediation.append("Bind the task to `<venture>:OB-xxx`, `holding:IN-xxx`, or `<venture>:P-xxx`.")

    if obj:
        ok, msg = _resolve_ref(graph, obj, ("objective", "initiative"))
        if not ok:
            errors.append(msg)
            remediation.append(f"Check available OB-*/IN-* ids via `holon graph tree` before binding `{obj}`.")

    if proc:
        ok, msg = _resolve_ref(graph, proc, ("process",))
        if not ok:
            errors.append(msg)
            remediation.append(f"Check available P-* ids via `holon graph qa` before binding `{proc}`.")

    if strict and errors:
        raise ValueError("; ".join(errors))

    return TaskBindingResult(
        ok=not errors,
        objective_ref=obj,
        process_ref=proc,
        errors=errors,
        remediation=remediation,
    )


def classify_unlinked_tasks(tasks: Iterable[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """Separate legitimate kernel-plane maintenance tasks from unaligned venture tasks."""
    absorbed = set(ABSORBED_DEPARTMENTS.keys()) | set(ABSORBED_DEPARTMENTS.values())
    plane_maintenance: list[dict[str, Any]] = []
    unaligned_venture: list[dict[str, Any]] = []
    linked: list[dict[str, Any]] = []

    for t in tasks:
        if t.get("objective_ref") or t.get("process_ref"):
            linked.append(t)
            continue
        dept = str(t.get("department") or t.get("dept") or t.get("scope") or "").strip().lower()
        title = str(t.get("title") or "").strip()
        kind = str(t.get("kind") or "").strip().lower()
        if dept in absorbed or kind in ("incident", "maintenance", "doctor", "backup") or any(
            title.startswith(p) for p in _KERNEL_MAINTENANCE_PREFIXES
        ):
            plane_maintenance.append(t)
        else:
            unaligned_venture.append(t)

    return {
        "linked": linked,
        "plane_maintenance": plane_maintenance,
        "unaligned_venture": unaligned_venture,
    }
