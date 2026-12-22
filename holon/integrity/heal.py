"""The heal layer: turn a finding into the smallest act that removes it.

THE GAP THIS CLOSES. `doctor` detected and `_incident` reported, and nothing in the estate was
allowed to repair. That is correct for anything that needs a decision -- an authority grade, a
bot permission, a credential -- and wrong for the class the 2026-12-01 reorganisation produced:
a reference whose target simply MOVED, where the replacement is not a judgement but a fact on
disk. A body spent on "run `ls` and tell me the new path" is the most expensive possible way to
read a directory.

So every finding gets one of three verdicts, and the vocabulary is the whole design:

  auto   the kernel can rewrite its OWN record, deterministically, and undo it. No body, no
         Chair, no approval. Applied by `Service._heal`, never by an agent.
  agent  the repair is real work: a file the kernel does not own (a unit, a cron line, a script),
         a permission, a service that has to be restarted. Opened as `repair` work, ROUTED to a
         department that can actually perform one -- the 2026-11-23 defect was 23 repair stages
         parked in the one department whose profile has no steward, and nothing refused.
  chair  only the Chair may act: an approval past every ceiling, a credential, a bot that lost
         its send rights. Routing this to a body is how a repair queue becomes a queue nobody
         can drain.

`relocate` is the one genuinely new capability, and it is deliberately narrow: a candidate must be
a real path under the live workspace root, and it must be UNIQUE. Two candidates is not a guess
worth making, and the refusal is reported rather than swallowed.
"""

from __future__ import annotations

import re
import shutil
from datetime import datetime, timezone
from pathlib import Path

# A finding is the kernel's own record when the subject is in the instance or the tree it runs
# from. These are the checks whose fix is a rewrite of something the kernel owns.
# ── the decided `report` set (round-6 verified foundation) ─────────────────────
# Every doctor check the runtime keeps as report-with-incident must be listed HERE by
# decision, not by omission. `classify()` still defaults an unknown check to `report`
# (fail-closed, never flipped); `holon lint` (pack `heal`) fails when doctor emits a
# check that is in NO verdict set, so a new check gets its verdict in review instead
# of silently decaying into an incident-only reading. Each entry states its reason.
# Checks routing to `agent`/`auto` MUST stay out of this set — the lint pack counts a
# check in both as classified, so keep them disjoint by review.
_REPORT_OK = {
    # Routing facts: the health they would repair is the routing layer itself; a
    # dispatched repair cannot fix it (v15/v16 verified). Chair owns these.
    "approve.age", "approvals.unreadable", "approvals.unreachable", "authority.range",
    "authority.shadowed", "authority.unreadable", "budget.cap", "budget.results_advisory",
    "classes.unknown", "classes.unstaffed", "config.autonomy", "config.read_only",
    "graph.approver", "graph.claimed_run", "graph.stage_dead", "graph.stage_parent",
    "graph.stuck", "graph.unstaffed", "heartbeat.stale", "heartbeat.tick",
    "slots.unreadable", "slots.vacant",
    # Structural readings: the incident IS the deliverable; no unattended fix exists.
    "aos.up", "ad.unbound", "automation.duplicate", "automation.unseen",
    "automation.untracked_timer", "backup.incomplete", "backup.partial",
    "backup.same_device", "backup.stale", "backup.uncovered", "backup.unreadable",
    "bylaws.orphan", "card.unreadable", "coldstart.backup", "coldstart.departments",
    "coldstart.dispatches", "coldstart.employees", "coldstart.isolation",
    "coldstart.runtime", "dept.headless", "dept.lint", "dispatch.crashed", "dispatch.dead",
    "dream.stale", "entropy.structural", "extstore.version", "failure.evidence_lost",
    "failure.undiagnosable", "guards.empty", "incident.guard", "incident.structural",
    "isolation.half", "isolation.off", "isolation.reach_check", "memory.context_oversize",
    "memory.dangling_link", "memory.fts_parity", "memory.plaintext_secret",
    "memory.supersede_cycle", "metrics.unpriced", "notify.failing", "notify.lag",
    "notify.unreadable", "plugin.health", "redundancy.duplicate", "redundancy.unmeasured",
    "retention.overdue", "runs.expired", "schedule.missed", "runtime.log_errors", "schedule.failing",
    "schedule.nowork", "schedule.refused", "schedule.skipping", "schedule.workdir",
    "schema.migration", "scope.drift", "scope.stray", "security.chair_key",
    "security.key_dir", "separation.approve", "separation.verify", "skills.export_stale",
    "smoke.dead_subject", "smoke.elsewhere", "smoke.reach", "smoke.retired",
    "smoke.unreachable", "smoke.unreadable", "smoke.verdicts", "stray.db",
    "unit.adopted_inactive",
    "unit.scan", "workdir.missing", "code.dirty", "breaker.stage_scope",
    "breaker.stage_scope_unreadable", "breaker.unreadable", "db.foreign_keys",
    "db.integrity", "db.lock_contention", "db.schema_behind",
    # Deliberately report (round-6 finding 2): they must never become agent/auto acts.
    "heartbeat.tick", "approval.starvation",
}


SETTING_CHECKS = {"code.root"}
CHAIR_CHECKS = {"audit.chain", "graph.approval_stale", "isolation.secrets", "security.home",
                "security.auth", "card.authority", "watchdog.present", "automation.dual_pair",
                "disk.low"}
AGENT_CHECKS = {"unit.dead_path", "unit.failed", "launcher.dead", "schedule.dead",
                "schedule.stalled", "schedule.unstaffed", "schedule.nowake", "smoke.critical",
                "isolation.reach", "isolation.broker", "isolation.broker_stale",
                "isolation.runner",
                "breaker.unreleasable",
                "lifecycle.coverage", "artifacts.dangling", "bylaws.stale", "bylaws.registry"}


# An auto rule whose correctness is a FACT rather than an inference. `code.root` records which
# checkout migrated this instance while the process RUNS from one; a disagreement is a stale
# record by definition, so shadowing it would only delay a repair whose answer is known. Every
# other auto rule has to earn the right to mutate live state: see `shadow_verdict`.
DETERMINISTIC_AUTO = {"code.root"}

# Agent-class checks whose fix is a FACT the kernel can apply deterministically WHEN THE RUNTIME
# CONDITIONS HOLD -- a dead-path tail that resolves uniquely under the live root and names a file
# inside `$HOLON_HOME` (relocate); a stale daemon that is safe to restart only on a clean tree and
# inside a cooldown (restart); a reach drift `isolation apply` can re-assert (isolation). The
# kernel attempts the deterministic `auto` act first and falls back to opening `repair` work when
# the conditions do not hold, so an ambiguous relocate or a dirty tree still reaches a body.
AUTO_RELOCATE_CHECKS = {"smoke.critical", "unit.dead_path", "artifacts.dangling"}
AUTO_RESTART_CHECKS = {"isolation.broker_stale"}
AUTO_ISOLATION_CHECKS = {"isolation.reach"}
AUTO_CAPABLE_CHECKS = AUTO_RELOCATE_CHECKS | AUTO_RESTART_CHECKS | AUTO_ISOLATION_CHECKS

# The shadow window. A rule is measured for five observations; four wins promotes it, one or
# fewer retires it. Anything between is still undecided -- and an undecided rule keeps running in
# shadow, which is the safe direction: a rule that never promotes costs a reading per sweep, while
# a rule promoted on one lucky observation rewrites the estate.
SHADOW_WINDOW = 5
SHADOW_PROMOTE_AT = 4
SHADOW_RETIRE_AT = 1


def is_deterministic_auto(check: str) -> bool:
    return check in DETERMINISTIC_AUTO


def all_agent_checks() -> set[str]:
    """Base AGENT_CHECKS plus any checks declared by registered channel plugins."""
    from holon.core import runtime_hooks
    out = set(AGENT_CHECKS)
    for ch in runtime_hooks.channels():
        out.update(ch.get("heal_agent_checks") or ())
    return out


def all_chair_checks() -> set[str]:
    """Base CHAIR_CHECKS plus any checks declared by registered channel plugins."""
    from holon.core import runtime_hooks
    out = set(CHAIR_CHECKS)
    for ch in runtime_hooks.channels():
        out.update(ch.get("heal_chair_checks") or ())
    return out


def all_report_checks() -> set[str]:
    """Base _REPORT_OK plus any checks declared by registered channel plugins."""
    from holon.core import runtime_hooks
    out = set(_REPORT_OK)
    for ch in runtime_hooks.channels():
        out.update(ch.get("heal_report_checks") or ())
    return out


def all_auto_restart_checks() -> set[str]:
    """Base AUTO_RESTART_CHECKS plus any checks declared by registered channel plugins."""
    from holon.core import runtime_hooks
    out = set(AUTO_RESTART_CHECKS)
    for ch in runtime_hooks.channels():
        out.update((ch.get("heal_restart_checks") or {}).keys())
    return out


def shadow_key(check: str) -> str:
    """The settings row a check's shadow record lives in (the kernel owns `settings`)."""
    return f"heal_shadow:{check}"


def shadow_verdict(wins: int, plays: int) -> str:
    """`promote` | `keep` | `retire` for a shadow rule's record.

    `keep` until the window is full, so a rule cannot be promoted on a single observation and
    cannot be retired before it has been measured. After `SHADOW_WINDOW` plays the two thresholds
    decide; a record that lands between them stays in shadow rather than being rounded.
    """
    if plays < SHADOW_WINDOW:
        return "keep"
    if wins >= SHADOW_PROMOTE_AT:
        return "promote"
    if wins <= SHADOW_RETIRE_AT:
        return "retire"
    return "keep"


def classify(finding: dict) -> str:
    """Which act a finding needs. An UNKNOWN check is `report` -- the incident the doctor sweep
    already opened -- and never `agent`.

    That default is the load-bearing half. Every future check a contributor adds must not buy a
    body by existing: opening work is a spend, and a check that names no repair is a reading. A
    check becomes work only by being listed here, which is a decision somebody has to make.
    """
    check = finding.get("check") or ""
    if check in all_chair_checks():
        return "chair"
    if check in SETTING_CHECKS:
        return "auto"
    if check in all_agent_checks():
        return "agent"
    return "report"


def key(finding: dict) -> str:
    """The dedupe key: one repair per CAUSE, not per occurrence.

    The same unit naming the same dead path is one row however many times the sweep runs, and a
    reorg that breaks twelve units is twelve rows rather than one per tick forever.
    """
    return "|".join(str(finding.get(f) or "") for f in ("check", "subject", "path"))


def _suffixes(dead: str, parts: tuple[int, ...] = (5, 4, 3, 2, 1)) -> list[str]:
    """Tails of the dead path, LONGEST FIRST: the most specific name the disk has wins.

    Ascending order is the defect this function was written to avoid and then made anyway: the
    one-component tail `holon` resolves to a DIRECTORY long before the three-component
    `holon/bin/holon` that the unit actually named, and a healer that rewrites an `ExecStart` to
    a directory is worse than one that does nothing.
    """
    bits = [b for b in dead.split("/") if b]
    return ["/".join(bits[-n:]) for n in parts if len(bits) > n]


def _children(root: Path, cap: int = 80) -> list[Path]:
    try:
        return [p for p in sorted(root.iterdir()) if p.is_dir() and not p.name.startswith(".")][:cap]
    except OSError:
        return []


def relocate(dead: str, roots: list[Path]) -> tuple[str | None, list[str]]:
    """The live path that replaced `dead`, and every candidate seen.

    Resolution is by TAIL, longest first, and by DEPTH: a reorganisation does not preserve the
    root, and it does not always leave the moved thing at the same depth either. A dead
    `.../my-projects/holon/bin/holon` is live at `<workspace>/agentic-systems/holon/bin/holon`, so
    a join at the root alone finds nothing and the answer is one topical directory down.

    Each level is probed and the FIRST level with an answer decides: one hit is a fact, two is
    ambiguous and refused with both names, and nothing descends further once a level has spoken.
    """
    for tail in _suffixes(dead):
        level: list[Path] = [Path(r) for r in roots]
        for depth in range(3):
            hits: list[str] = []
            for base in level:
                try:
                    cand = base / tail
                except (TypeError, ValueError):
                    continue
                if cand.exists() and str(cand) not in hits:
                    hits.append(str(cand))
            if len(hits) == 1:
                return hits[0], hits
            if len(hits) > 1:
                return None, hits
            if depth < 2:
                level = [g for b in level for g in _children(b)]
    return None, []


def replace_reference(path: Path, old: str, new: str) -> dict:
    """Rewrite one reference in a file the kernel may touch, keeping the original.

    A `.bak-heal-<utc>` copy is written FIRST, because this edits a declaration whose next reader
    may be systemd rather than a person: an undo must be a `mv`, not a re-derivation from memory.
    """
    text = path.read_text(encoding="utf-8", errors="replace")
    if old not in text:
        return {"path": str(path), "changed": False, "why": "the reference is already gone"}
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup = path.with_name(f"{path.name}.bak-heal-{stamp}")
    shutil.copy2(path, backup)
    tmp = path.with_name(f".{path.name}.heal")
    tmp.write_text(text.replace(old, new), encoding="utf-8")
    shutil.copymode(path, tmp)
    tmp.replace(path)
    return {"path": str(path), "changed": True, "backup": str(backup), "old": old, "new": new}


_DEAD_REF = re.compile(r"([\w./@+-]*/[\w./@+-]+)")


def _agent_action(finding: dict, roots: list[Path]) -> dict:
    """The `agent` act for a finding: the patch when one can be named, otherwise the question."""
    dead = finding.get("path") or ""
    subject = finding.get("subject") or "the broken reference"
    replacement, candidates = relocate(dead, roots) if dead.startswith("/") else (None, [])
    if len(candidates) > 1 and not replacement:
        fix = (f"Two live paths match {dead}: {', '.join(candidates)}. Decide which is the one "
               f"the reference meant and rewrite it; the sweep will not guess.")
    elif replacement:
        fix = (f"Rewrite {dead} -> {replacement} in {subject}; the tail resolves uniquely under "
               f"the live root, so the replacement is a fact rather than a judgement.")
    else:
        fix = (f"{finding.get('message') or finding.get('check')} -- find the live target, or "
               f"retire the reference if the thing it named no longer exists.")
    return {"kind": "agent", "key": key(finding), "check": finding.get("check"),
            "subject": finding.get("subject") or "", "path": dead,
            "replacement": replacement, "fix": fix,
            # A channel plugin's `heal_restart_checks` entry (a chat channel's serve check) is a
            # deterministic restart act exactly like a base AUTO_RESTART_CHECKS member --
            # without the second clause a plugin-declared restart could never be auto_capable
            # and always fell through to opening repair work instead of restarting the unit.
            "auto_capable": (finding.get("check") in AUTO_CAPABLE_CHECKS
                             or finding.get("check") in all_auto_restart_checks())}


def plan(findings: list[dict], roots: list[Path]) -> list[dict]:
    """Every finding, with the act it implies. Deterministic: same findings, same plan."""
    acts: list[dict] = []
    seen: set[str] = set()
    for f in findings:
        # A deterministic `auto` rule (e.g. `code.root`) is a FACT repair, not a spend: a stale
        # record is wrong whether the doctor filed it as an error or a warning, so it fires on any
        # severity. Every other act still requires `error` -- a warning that buys a body is the
        # spend-gate this loop is built on (see `classify`).
        if f.get("severity") != "error" and not is_deterministic_auto(f.get("check") or ""):
            continue
        k = key(f)
        if k in seen:
            continue
        seen.add(k)
        verdict = classify(f)
        if verdict == "auto":
            acts.append({"kind": "auto", "key": k, "check": f.get("check"),
                         "subject": f.get("subject") or "", "message": f.get("message") or ""})
        elif verdict == "chair":
            acts.append({"kind": "chair", "key": k, "check": f.get("check"),
                         "subject": f.get("subject") or "", "message": f.get("message") or ""})
        elif verdict == "agent":
            acts.append(_agent_action(f, roots))
        # `report`: the incident is the act. Nothing is appended, on purpose.
    return acts
