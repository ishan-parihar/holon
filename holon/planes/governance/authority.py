"""Altitude-scoped authority matrix evaluator.

Layer: L3 (`holon.planes.governance.authority`).

Pure deterministic policy check across `board`/`chair`, `ceo`, `hod`, and `emp`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from holon.planes.governance.contracts import PermitDecision, verify_external_action

ALTITUDES: tuple[str, ...] = ("board", "chair", "ceo", "hod", "emp")

BOARD_ACTIONS: frozenset[str] = frozenset({
    "objective.approve",
    "objective.amend_active",
    "objective.retire",
    "objective.create_approved",
    "permit.sign",
    "permit.revoke",
    "spend.approve",
    "adr.waive",
})

CEO_ACTIONS: frozenset[str] = frozenset({
    "venture.create",
    "venture.retire",
    "service.create",
    "service.retire",
    "holding.manage",
    "graduation.promote_org",
    "permit.revoke",
})

HOD_ACTIONS: frozenset[str] = frozenset({
    "role.hire",
    "role.fire",
    "role.reassign",
    "adr.create",
    "adr.amend",
    "guard.create",
    "guard.amend",
    "process.create",
    "process.retire",
    "process.promote_crystallization",
    "objective.draft",
    "objective.propose",
    "permit.draft",
})

EMP_OWNED_ACTIONS: frozenset[str] = frozenset({
    "process.execute_internal",
    "process.refactor_owned",
    "process.write_owned_script",
    "process.write_owned_prompt",
    "process.draft_crystallization",
})


@dataclass(frozen=True)
class AuthDecision:
    """Decision returned by `authorize_action`."""

    allowed: bool
    code: str
    actor_altitude: str
    action_kind: str
    reason: str
    requires_constitutional_gate: bool = False
    requires_board_queue: bool = False
    permit_decision: PermitDecision | None = None


def normalize_altitude(altitude: str) -> str:
    """Normalize altitude string (`chair` aliases to `board`)."""
    a = str(altitude or "").strip().lower()
    if a in ("chair", "board"):
        return "board"
    if a == "employee":
        return "emp"
    return a


def authorize_action(
    actor_altitude: str,
    action_kind: str,
    context: dict[str, Any] | None = None,
) -> AuthDecision:
    """Deterministically evaluate whether `actor_altitude` may perform `action_kind`."""
    ctx = context or {}
    alt = normalize_altitude(actor_altitude)
    act = str(action_kind or "").strip().lower()

    if alt not in ("board", "ceo", "hod", "emp"):
        return AuthDecision(
            allowed=False,
            code="UNKNOWN_ALTITUDE",
            actor_altitude=alt,
            action_kind=act,
            reason=f"unknown actor altitude: {actor_altitude!r}",
        )

    # Board / Chair
    if alt == "board":
        if act in BOARD_ACTIONS:
            return AuthDecision(
                allowed=True,
                code="ALLOW",
                actor_altitude="board",
                action_kind=act,
                reason=f"board/chair holds constitutional authority for {act}",
            )
        return AuthDecision(
            allowed=False,
            code="OUT_OF_ALTITUDE",
            actor_altitude="board",
            action_kind=act,
            reason=f"action {act!r} is not in board authority matrix",
        )

    # CEO
    if alt == "ceo":
        if act == "kernel.mutate":
            return AuthDecision(
                allowed=True,
                code="ALLOW_WITH_GATE",
                actor_altitude="ceo",
                action_kind=act,
                reason="ceo may mutate kernel only through the constitutional worktree/canary/rollback gate",
                requires_constitutional_gate=True,
            )
        if act in CEO_ACTIONS:
            return AuthDecision(
                allowed=True,
                code="ALLOW",
                actor_altitude="ceo",
                action_kind=act,
                reason=f"ceo holds holding-level authority for {act}",
            )
        return AuthDecision(
            allowed=False,
            code="DENY_ALTITUDE",
            actor_altitude="ceo",
            action_kind=act,
            reason=f"ceo is denied {act!r}; escalate to board/chair if required",
            requires_board_queue=act in BOARD_ACTIONS,
        )

    # HOD
    if alt == "hod":
        if act in HOD_ACTIONS:
            return AuthDecision(
                allowed=True,
                code="ALLOW",
                actor_altitude="hod",
                action_kind=act,
                reason=f"hod holds venture-architecture authority for {act}",
            )
        return AuthDecision(
            allowed=False,
            code="DENY_ALTITUDE",
            actor_altitude="hod",
            action_kind=act,
            reason=f"hod is denied {act!r}; escalate to board/chair or ceo",
            requires_board_queue=act in BOARD_ACTIONS,
        )

    # EMP (zero-friction inside owned process; fail-closed on external actions & foreign scopes)
    owned = {str(p).strip() for p in (ctx.get("owned_processes") or ()) if str(p).strip()}
    actor_venture = str(ctx.get("actor_venture", "")).strip()
    target_venture = str(ctx.get("target_venture", "")).strip()
    target_process = str(ctx.get("target_process", "")).strip()

    if act in EMP_OWNED_ACTIONS:
        if not target_venture or not actor_venture or target_venture != actor_venture:
            return AuthDecision(
                allowed=False,
                code="DENY_FOREIGN_VENTURE",
                actor_altitude="emp",
                action_kind=act,
                reason=f"emp in venture {actor_venture!r} cannot mutate foreign venture {target_venture!r}",
            )
        if not target_process or target_process not in owned:
            return AuthDecision(
                allowed=False,
                code="DENY_FOREIGN_PROCESS",
                actor_altitude="emp",
                action_kind=act,
                reason=f"emp does not own process {target_process!r} (owned={sorted(owned)})",
            )
        return AuthDecision(
            allowed=True,
            code="ALLOW",
            actor_altitude="emp",
            action_kind=act,
            reason=f"zero-friction autonomy inside owned process {target_process} ({target_venture})",
        )

    if act == "process.execute_external":
        if not target_venture or not actor_venture or target_venture != actor_venture:
            return AuthDecision(
                allowed=False,
                code="DENY_FOREIGN_VENTURE",
                actor_altitude="emp",
                action_kind=act,
                reason=f"emp in venture {actor_venture!r} cannot execute external action in {target_venture!r}",
            )
        if not target_process or target_process not in owned:
            return AuthDecision(
                allowed=False,
                code="DENY_FOREIGN_PROCESS",
                actor_altitude="emp",
                action_kind=act,
                reason=f"emp does not own process {target_process!r} (owned={sorted(owned)})",
            )
        decision = ctx.get("permit_decision")
        if decision is None:
            repo_root = ctx.get("repo_root")
            channel = str(ctx.get("channel", "")).strip()
            if repo_root is None or not channel:
                return AuthDecision(
                    allowed=False,
                    code="CONTRACT_MISSING_OR_INACTIVE",
                    actor_altitude="emp",
                    action_kind=act,
                    reason="missing repo_root or channel to verify external-action contract (fail closed)",
                    requires_board_queue=True,
                )
            decision = verify_external_action(
                repo_root,
                process_id=target_process,
                channel=channel,
                entry_rel_path=ctx.get("entry_rel_path"),
                clause_id=ctx.get("clause_id"),
                spend_usd=float(ctx.get("spend_usd", 0.0)),
                guard_results=ctx.get("guard_results"),
                key_bytes=ctx.get("key_bytes"),
                key_file=ctx.get("key_file"),
                rate_db_path=ctx.get("rate_db_path"),
                consume=bool(ctx.get("consume", True)),
                now_dt=ctx.get("now_dt"),
            )
        if decision.allowed:
            return AuthDecision(
                allowed=True,
                code="ALLOW",
                actor_altitude="emp",
                action_kind=act,
                reason=decision.reason,
                permit_decision=decision,
            )
        return AuthDecision(
            allowed=False,
            code=decision.code,
            actor_altitude="emp",
            action_kind=act,
            reason=decision.reason,
            requires_board_queue=True,
            permit_decision=decision,
        )

    return AuthDecision(
        allowed=False,
        code="DENY_ALTITUDE",
        actor_altitude="emp",
        action_kind=act,
        reason=f"emp is denied {act!r}",
        requires_board_queue=act in BOARD_ACTIONS,
    )
