"""Idempotent plane-hook installer (`holon.planes.runtime_wiring`).

Layer: L3 (`holon.planes.runtime_wiring`).

Binds L1 (`holon.graph`) and L3 (`holon.planes.*`) implementations into the L0
`holon.core.runtime_hooks` inversion bus so L2 (`holon.execution`) never imports
upward into `holon.planes`. Call `install_plane_hooks()` once at CLI, Supervisor,
or KernelPool bootstrap — never at L2 module import time.
"""

from __future__ import annotations

import threading
from typing import Any

from holon.core import runtime_hooks

_INSTALL_LOCK = threading.RLock()


def install_plane_hooks(*, force: bool = False) -> dict[str, bool]:
    """Bind all canonical Phase 8B plane hooks idempotently.

    Returns `{hook_name: True}` for hooks registered by this call (and `False`
    for hooks left untouched because they were already bound and `force=False`).
    """
    from holon.graph.kpi_runner import run_kpi_probes
    from holon.graph.task_link import validate_task_binding
    from holon.planes.evolution.scheduler import (
        record_op,
        record_review_completed,
        record_sub_review,
    )
    from holon.planes.governance.authority import authorize_action
    from holon.planes.governance.gate_queue import enqueue_request
    from holon.planes.immune.incidents import (
        cause_hash_for,
        reconcile_resolved_incidents,
        record_failure,
        resolve_process_incidents,
    )
    from holon.planes.immune.lane_quota import allocate_slots
    from holon.planes.registry import services as _services

    bindings: dict[str, Any] = {
        "governance.authorize": authorize_action,
        "governance.enqueue_gate": enqueue_request,
        "graph.validate_task_binding": validate_task_binding,
        "immune.record_failure": record_failure,
        "immune.cause_hash": cause_hash_for,
        "immune.reconcile": reconcile_resolved_incidents,
        "immune.resolve_process": resolve_process_incidents,
        "immune.allocate_slots": allocate_slots,
        "evolution.record_op": record_op,
        "evolution.record_sub_review": record_sub_review,
        "evolution.record_review_completed": record_review_completed,
        "services.child_specs": _services.child_specs,
        "services.status_rows": _services.status_rows,
        "graph.run_kpi_probes": run_kpi_probes,
    }

    applied: dict[str, bool] = {}
    with _INSTALL_LOCK:
        for name, fn in bindings.items():
            if force or runtime_hooks.get(name) is None:
                runtime_hooks.register(name, fn)
                applied[name] = True
            else:
                applied[name] = False
    return applied


def uninstall_plane_hooks() -> None:
    """Remove all Phase 8B plane hook bindings (mainly for tests)."""
    with _INSTALL_LOCK:
        runtime_hooks.clear_plane_hooks()


__all__ = ["install_plane_hooks", "uninstall_plane_hooks"]
