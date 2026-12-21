"""Autonomy policy: how much the organization may decide without the Chair.

Safe by default, configurable up to fully autonomous, per department once trust is earned.

    [autonomy]                      # holon.toml: organization-wide
    mode = "supervised"             # supervised | delegated | autonomous (a preset; keys below override it)
    verify_sample_rate = 0.2

    [autonomy.dept.charter]         # one department, once it has earned it
    mode = "delegated"

Resolution: preset defaults < [autonomy] keys < [autonomy.dept.<slug>] mode < its keys.
Invariants no preset relaxes: authority never widens itself without an approver unless
`widen_approver = "auto"`; demotions always apply at once; nobody approves their own widening.
"""

from __future__ import annotations

import fnmatch
import hashlib
from dataclasses import dataclass

from holon.core import vocab

PRESETS: dict[str, dict] = {
    # every widening of authority is the Chair's call; earned authority stops at G2
    "supervised": {"widen_approver": "chair", "auto_promote_cap": 2, "ceo_initial_max": 1,
                   "promote_after": 10, "audit_sample_permille": 100,
                   "verify_sample_rate": 0.2, "trusted_after": 10},
    # the CEO approves widenings; earned authority may reach G3
    "delegated": {"widen_approver": "ceo", "auto_promote_cap": 3, "ceo_initial_max": 2,
                  "promote_after": 10, "audit_sample_permille": 100,
                  "verify_sample_rate": 0.2, "trusted_after": 10},
    # earned authority widens itself up to G4; the Chair keeps holdout audits and the charter
    "autonomous": {"widen_approver": "auto", "auto_promote_cap": 4, "ceo_initial_max": 2,
                   "promote_after": 10, "audit_sample_permille": 50,
                   "verify_sample_rate": 0.2, "trusted_after": 10},
    # Phase 4 opt-in: internal owned-process work is zero-friction; external actions require
    # a signed fail-closed `external_actions.contract.toml` clause (zero spend by default).
    "contract_scoped": {"widen_approver": "chair", "auto_promote_cap": 2, "ceo_initial_max": 2,
                        "promote_after": 10, "audit_sample_permille": 100,
                        "verify_sample_rate": 0.2, "trusted_after": 10},
}


def is_contract_scoped(config: dict, dept_slug: str | None = None) -> bool:
    """Return True when the resolved autonomy mode is `contract_scoped`."""
    return policy(config, dept_slug).get("mode") == "contract_scoped"
DEFAULT_MODE = "supervised"
WIDEN_APPROVERS = ("chair", "ceo", "auto")
INT_KEYS = ("auto_promote_cap", "ceo_initial_max", "promote_after", "audit_sample_permille", "trusted_after")


def _layer(base: dict, raw: dict) -> dict:
    out = dict(base)
    if raw.get("mode"):
        if raw["mode"] not in PRESETS:
            raise ValueError(f"autonomy mode must be one of {sorted(PRESETS)}, not {raw['mode']!r}")
        out.update(PRESETS[raw["mode"]], mode=raw["mode"])
    out.update({k: v for k, v in raw.items() if k in PRESETS[DEFAULT_MODE]})
    return out


def policy(config: dict, dept_slug: str | None = None) -> dict:
    raw = dict(config.get("autonomy", {}))
    legacy = config.get("authority", {})  # pre-autonomy instances kept their caps under [authority]
    base = {**PRESETS[DEFAULT_MODE], "mode": DEFAULT_MODE}
    p = _layer(base, {**{k: v for k, v in legacy.items() if k in base}, **raw})
    if dept_slug:
        p = _layer(p, raw.get("dept", {}).get(dept_slug, {}))
    for k in INT_KEYS:
        p[k] = int(p[k])
    p["verify_sample_rate"] = float(p["verify_sample_rate"])
    if not 0.0 <= p["verify_sample_rate"] <= 1.0:
        raise ValueError("verify_sample_rate must be between 0 and 1")
    if p["widen_approver"] not in WIDEN_APPROVERS:
        raise ValueError(f"widen_approver must be one of {WIDEN_APPROVERS}")
    if not 0 <= p["auto_promote_cap"] <= 4:
        raise ValueError("auto_promote_cap must be between 0 and 4")
    return p


def sampled(key: str, fraction: float) -> bool:
    """Deterministic per key, so a re-run of the same decision gives the same answer.

    `fraction` is a PERCENT-FRACTION (0.1 = ten per cent), not permille: the policy stores
    permille (`audit_sample_permille: 100`), so the caller divides by 1000 before it calls.
    Measured 2026-11-14: passing the policy value straight in (100) made the expression
    always true — 82 of 82 sampled. The unit lives at the call site; this signature says so."""
    return int(hashlib.sha256(key.encode()).hexdigest(), 16) % 1000 < round(fraction * 1000)


# ── the 4-tier approval router ────────────────────────────────────────────
#
# One deterministic function decides WHERE a plan's approve stage goes. The order is the
# constitution: Chair-held surfaces first (objectives, unsigned external actions, uncovered
# irreversible risk, protected kernel paths), then the altitude the work belongs to, then the
# zero-friction lane, and a fail-closed Chair fallback — never a silent default.

POLICY_AUTO_DECIDER = "policy:process_autonomy"

# Task classes only the Board/Chair may approve or touch. `objective` work IS the Board's
# surface; `board*` classes are Boardroom business by name.
CHAIR_TASK_CLASSES = frozenset({"objective", "board-objective", "board", "boardroom"})
# Work that creates/retires/re-scopes the organization itself: departments, ventures,
# services, kernel evolution. The CEO's altitude — never the Chair's queue.
CEO_TASK_CLASSES = frozenset({
    "venture", "department", "dept", "service", "holding", "kernel", "evolution",
    "graduation", "constitutional",
})
# Work inside one department's own governance surface: roster, ADRs, guards, processes,
# checks. The HOD's altitude.
HOD_TASK_CLASSES = frozenset({
    "role", "hr", "process", "adr", "guard", "improvement", "dept-lint", "playbook",
})
# Path globs (matched against the repo-relative write path) that only the Board may touch.
_OBJECTIVE_WRITE_GLOBS = ("**/objectives/**", "objectives/**")
# Department-governance writes a HOD may strengthen but an employee may not author.
_DEPT_GOVERNANCE_GLOBS = (
    "**/adrs/**", "adrs/**", "**/guards/**", "guards/**", "**/checks.toml", "checks.toml",
    "**/processes/**", "processes/**",
)
# Kernel-protected paths (constitutional_gate.PROTECTED_GATE_PATHS lives one layer up; the
# router names the same six so a plan touching them is Chair-routed before dispatch).
_PROTECTED_WRITE_GLOBS = (
    "holon/planes/evolution/constitutional_gate.py",
    "holon/planes/governance/authority.py",
    "holon/planes/governance/contracts.py",
    "holon/execution/isolation.py",
    "holon/integrity/imports.py",
    "holon/execution/policy.py",
)
# Modes in which routine in-scope work may route `policy_auto`.
_POLICY_AUTO_MODES = frozenset({"delegated", "autonomous", "contract_scoped"})
_ROUTINE_RISKS = frozenset({"low", "normal"})


@dataclass(frozen=True)
class ApprovalDecision:
    """Where one plan's approval routes, and why — the immutable record `submit_plan` writes."""

    route: str                 # one of vocab.APPROVAL_ROUTES
    reason: str
    decider_label: str         # "policy:process_autonomy" | "hod:<slug>" | "ceo" | "chair"
    required_grade: int | None
    policy_rule: str


def _norm(path: str) -> str:
    return str(path or "").replace("\\", "/").lstrip("/")


def _glob_match(path: str, pattern: str) -> bool:
    """fnmatch with `**` semantics: `a/**` covers `a/` itself and everything below it."""
    p = _norm(path)
    pat = _norm(pattern)
    if pat.endswith("/**"):
        base = pat[:-3]
        return p == base or p.startswith(base + "/") or fnmatch.fnmatch(p, pat)
    return fnmatch.fnmatch(p, pat) or fnmatch.fnmatch(p, "*/" + pat)


def touches_any(paths, globs) -> list[str]:
    """The subset of `paths` matching any glob, de-duplicated, order-stable."""
    hits = []
    for w in paths or []:
        p = _norm(w)
        if any(_glob_match(p, g) for g in globs) and p not in hits:
            hits.append(p)
    return hits


def _chair(decision_grade, rule: str, reason: str) -> ApprovalDecision:
    return ApprovalDecision("chair", reason, "chair", decision_grade, rule)


def resolve_plan_approval(ctx: dict) -> ApprovalDecision:
    """Route one plan to `policy_auto`, `hod`, `ceo` or `chair`. Pure and deterministic.

    `ctx` keys (all optional except where noted):
      mode            resolved [autonomy] mode for the dept (supervised|delegated|autonomous|contract_scoped)
      dept_slug       department slug
      task            {task_class, risk, dept_id, objective_id, external_action}
      plan            plan body {kind, writes, external_effects, apply, external_action}
      actor_altitude  emp|hod|ceo|chair|board (the plan author's seat)
      grade           the kernel-graded plan grade (None = ungraded)
      grade_cap       the author's authority ceiling for this task class (None = unknown)
      process_bound   work is bound to an active owned PR-* process
      ea              None, or {"allowed": bool, "code": str, "reason": str} — the
                      external-action contract verdict for this plan's external action
      spend_usd       declared spend on the external action (any > 0 is Chair business)
      denied_writes   [(path, rule, reason)] from policy.check_write_access — non-empty
                      disqualifies policy_auto (fail closed, never silently allowed)
      allow_self_amend  an approved ADR authorizing self-amendment of protected paths
      cross_dept      the plan's writes/assignee reach outside the author's department
      role_change     the plan hires/fires/pauses a role inside the department
      kernel_mutation the plan proposes a kernel mutation (constitutional gate pipeline)
      dept_domain     the work stays inside the department's own domain (default True)
    """
    task = dict(ctx.get("task") or {})
    plan = dict(ctx.get("plan") or {})
    grade = ctx.get("grade")
    grade = int(grade) if isinstance(grade, (int, float)) and not isinstance(grade, bool) else None
    task_class = str(task.get("task_class") or "").strip().lower()
    risk = str(task.get("risk") or plan.get("risk") or "normal").strip().lower()
    mode = str(ctx.get("mode") or "").strip().lower()
    writes = [str(w) for w in (plan.get("writes") or task.get("writes") or []) if w]

    # ── Chair-held surfaces, checked first and fail-closed ──────────────
    if task_class in CHAIR_TASK_CLASSES:
        return _chair(grade, "chair.objective_board_only",
                      f"task_class={task_class or 'none'} with objective binding is Board/Chair business")
    obj_hits = touches_any(writes, _OBJECTIVE_WRITE_GLOBS)
    if obj_hits:
        return _chair(grade, "chair.objective_path",
                      f"plan writes into objectives/: {', '.join(obj_hits[:3])}")

    external_action = bool(plan.get("external_action") or task.get("external_action")
                           or plan.get("external_effects"))
    spend = float(ctx.get("spend_usd") or 0.0)
    ea = ctx.get("ea")
    if spend > 0.0:
        return _chair(grade, "chair.FINANCIAL_SPEND_BLOCKED",
                      f"FINANCIAL_SPEND_BLOCKED: declared spend ${spend:.2f} exceeds the zero-spend "
                      "constitutional cap; only a Chair-signed spend override can route this")
    if external_action:
        if ea is None:
            return _chair(grade, "chair.external_action_unverified",
                          "external action declared with no contract verdict — fail closed")
        if not ea.get("allowed"):
            code = str(ea.get("code") or "CONTRACT_MISSING_OR_INACTIVE")
            return _chair(grade, f"chair.external_action_{code.lower()}",
                          f"external action has no valid active signed EA clause: {ea.get('reason') or code}")

    if risk == "irreversible" and not (ea and ea.get("allowed")):
        return _chair(grade, "chair.irreversible_uncovered",
                      "irreversible risk without an active signed contract clause covering it")

    protected_hits = touches_any(writes, _PROTECTED_WRITE_GLOBS)
    if protected_hits and not ctx.get("allow_self_amend"):
        return _chair(grade, "chair.protected_gate",
                      f"plan touches protected constitutional paths without allow_self_amend: "
                      f"{', '.join(protected_hits[:3])}")

    # ── CEO altitude: the organization itself ───────────────────────────
    if (task_class in CEO_TASK_CLASSES or ctx.get("kernel_mutation") or ctx.get("cross_dept")):
        return ApprovalDecision("ceo",
                                f"{task_class or 'cross-department'} work is CEO altitude",
                                "ceo", grade, "ceo.org_shape")

    # ── HOD altitude: the department's own governance ───────────────────
    hod_hits = touches_any(writes, _DEPT_GOVERNANCE_GLOBS)
    grade_cap = ctx.get("grade_cap")
    exceeds_cap = (grade is not None and grade_cap is not None
                   and grade > int(grade_cap))
    if (ctx.get("role_change") or task_class in HOD_TASK_CLASSES or hod_hits
            or exceeds_cap or ctx.get("crosses_process_boundary")):
        why = ("role change inside the department" if ctx.get("role_change")
               else f"task_class={task_class}" if task_class in HOD_TASK_CLASSES
               else f"department-governance writes: {', '.join(hod_hits[:3])}" if hod_hits
               else "plan grade exceeds the author's ceiling" if exceeds_cap
               else "plan crosses the author's owned-process boundary")
        return ApprovalDecision("hod", why, f"hod:{ctx.get('dept_slug') or 'dept'}",
                                grade, "hod.dept_governance")

    # ── policy_auto: routine work inside an owned process, zero wait ────
    denied = list(ctx.get("denied_writes") or [])
    eligible_actor = str(ctx.get("actor_altitude") or "").strip().lower() in ("emp", "employee")
    routine = risk in _ROUTINE_RISKS and bool(ctx.get("dept_domain", True))
    bound = bool(ctx.get("process_bound"))
    if (mode in _POLICY_AUTO_MODES and eligible_actor and not denied
            and (bound or routine)
            and (grade is None or grade_cap is None or grade <= int(grade_cap))):
        # C-02: `writes_fingerprint=None` is a fail-open hole. `Work._stale`
        # skips write-drift checking entirely when the plan carries no
        # fingerprint, so an execute stage minted from a plan that declared no
        # hashable write paths would run in the zero-friction lane with its
        # writes unguarded. The zero-friction lane requires the guard: a plan
        # that cannot be fingerprinted is HOD business, not policy business.
        # (`apply` plans never take this lane anyway — submit_plan checks — so
        # they are not penalised here.)
        if not plan.get("apply") and not plan.get("writes_fingerprint"):
            return ApprovalDecision(
                "hod",
                "policy_auto.missing_writes_fingerprint: the plan declares no "
                "hashable write paths, so execute would run with write-drift "
                "checking disabled — a HOD reads it instead of the zero-friction lane",
                f"hod:{ctx.get('dept_slug') or 'dept'}", grade,
                "policy_auto.missing_writes_fingerprint")
        return ApprovalDecision(
            "policy_auto",
            ("bound to an active owned process" if bound else "routine in-domain work")
            + f" under mode={mode}",
            POLICY_AUTO_DECIDER, grade, "policy_auto.owned_process")

    # ── fail closed: everything unexplained is the Chair's ──────────────
    return _chair(grade, "chair.fail_closed",
                  f"no autonomy route covers task_class={task_class or 'none'} "
                  f"risk={risk} mode={mode or 'unset'}")
