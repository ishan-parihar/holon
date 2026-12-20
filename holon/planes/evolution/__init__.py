"""Evolution Plane (`holon.planes.evolution`) — N-ops self-evolution, crystallization & kernel gate.

Layer: L3 (acyclic; imports only L0 `holon.core.*` and stdlib).

Contains:
  - `scheduler.py`           — `evolution_ledger` N-ops/staleness/interrupt trigger engine
  - `briefs.py`              — pure deterministic ($0) fresh-init review brief compiler
  - `crystallize.py`         — subprocess replay, shadow mode, graduation & autonomy leverage
  - `constitutional_gate.py` — isolated git-worktree CEO kernel mutation & rollback gate
"""

from __future__ import annotations

from holon.planes.evolution.briefs import compile_evolution_brief, dag_context
from holon.planes.evolution.cycle import run_control_plane_cycle
from holon.planes.evolution.constitutional_gate import (
    DEFAULT_SLO_TOLERANCES,
    MUTATION_STATUSES,
    PROTECTED_GATE_PATHS,
    default_kernel_gate_db_path,
    evaluate_post_swap_watchdog,
    list_mutations,
    prepare_worktree,
    promote_mutation,
    run_constitutional_checks,
)
from holon.planes.evolution.crystallize import (
    LIFECYCLE_STAGES,
    CrystallizationPolicy,
    EquivalenceReport,
    TRIAL_STATUSES,
    autonomy_leverage_report,
    create_trial,
    default_crystallize_db_path,
    emit_permit_resign_request,
    graduate_trial,
    lifecycle_stage,
    list_trials,
    promote_to_shadow,
    rank_candidates,
    record_replay,
    record_shadow_observation,
    rollback_trial,
    verify_equivalence,
)
from holon.planes.evolution.scheduler import (
    ALTITUDES,
    CRITICAL_CEO_INTERRUPTS,
    EvolutionPolicy,
    EvolutionTrigger,
    default_evolution_db_path,
    evaluate_due,
    list_scopes,
    record_op,
    record_review_completed,
    record_sub_review,
    register_scope,
)

PLANE = {
    "id": "evolution",
    "layer": 3,
    "capabilities": (
        "evolution_scheduler",
        "fresh_init_briefs",
        "crystallization",
        "constitutional_gate",
    ),
}

__all__ = [
    "ALTITUDES",
    "CRITICAL_CEO_INTERRUPTS",
    "CrystallizationPolicy",
    "DEFAULT_SLO_TOLERANCES",
    "EquivalenceReport",
    "EvolutionPolicy",
    "EvolutionTrigger",
    "LIFECYCLE_STAGES",
    "MUTATION_STATUSES",
    "PLANE",
    "PROTECTED_GATE_PATHS",
    "TRIAL_STATUSES",
    "autonomy_leverage_report",
    "compile_evolution_brief",
    "dag_context",
    "create_trial",
    "default_crystallize_db_path",
    "default_evolution_db_path",
    "default_kernel_gate_db_path",
    "emit_permit_resign_request",
    "evaluate_due",
    "evaluate_post_swap_watchdog",
    "graduate_trial",
    "list_mutations",
    "list_scopes",
    "list_trials",
    "lifecycle_stage",
    "prepare_worktree",
    "promote_mutation",
    "promote_to_shadow",
    "rank_candidates",
    "record_op",
    "record_replay",
    "record_review_completed",
    "record_shadow_observation",
    "record_sub_review",
    "register_scope",
    "rollback_trial",
    "run_constitutional_checks",
    "run_control_plane_cycle",
    "verify_equivalence",
]
