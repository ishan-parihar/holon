"""Driver run, failure cause, department portability and intake surface mixin.

Extracted verbatim from `holon.execution.kernel_operations` (Phase 1 decomposition,
LOC ceiling).
"""

from __future__ import annotations

import json
import os
import pwd
import re
import shlex
import shutil
import sqlite3
import subprocess
import sys
import time
import tomllib
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from holon.bylaws import units
from holon.capabilities import decisions, kb as kb_mod, memory as mem, playbooks, skills as skills_mod
from holon.capabilities.context import DEFAULT_BUDGET_CHARS, compile_context, identity_card
from holon.capabilities.decisions import Decider, choice, noul, p_yes, picked
from holon.capabilities.memory import Memory
from holon.capabilities.skills import Library
from holon.core import contract, db, vocab
from holon.core.contract import EnvelopeError
from holon.core.db import close as db_close, connect, migrate, now, write_txn
from holon.core.ids import new_id
from holon.core.paths import DIST, Home
from holon.core.vocab import BREAKER_BOUNDARIES, CHAIR, EXECUTIVE, STAGES
from holon.execution import autonomy, breaker, briefs, bylaws, drivers, failure, grading, isolation, lifecycle, security, staleness
from holon.execution import policy as run_policy
from holon.execution.briefs import kernel_env
from holon.execution.cron import Cron
from holon.execution.kernel_lib import (
    CONFIG_KEYS,
    DEFAULT_CONFIG,
    FAILURE_CAUSES,
    LANE_OPTIONS,
    METRIC_ZERO_IS_OFF,
    OBJECTIVE_PLAN,
    OBJECTIVE_REVIEW,
    SCRIPT_ALIVE_EVERY_S,
    SCRIPT_IGNORED_PATHS,
    SCRIPT_OUTPUT_CHARS,
    SCRIPT_WRITE_SCAN_DEPTH,
    SCRIPT_WRITE_SCAN_MAX,
    Claimed,
    KernelRules,
    SkillExportError,
    _GATE_STAGES,
    _INTERPRETERS,
    _SCRIPT_SYSTEM_PREFIXES,
    _SEGMENT_SPLIT,
    _SHELL_KEYWORDS,
    _abs,
    _command_positions,
    _disk_refusals,
    _is_system_path,
    _keep_both_ends,
    _kernel_owns,
    _metric_brief,
    _resolves_in,
    _sha256_file,
    _since_days,
    _smoke_payload,
    _snapshot,
    _writes_between,
    command_resolves,
    config_owners,
    hashlib,
    known_sections,
    load_config,
    operation_commands,
    script_command_key,
    script_digests_fingerprint,
    script_file_digests,
    unresolved_command_token,
)
from holon.execution.org import Org, approver_ref, normalize_authority_subject
from holon.execution.schedules import Schedules, staffing_note, unstaffed_stages
from holon.execution.work import CHECKING, HELD, Claimant, Rules, TransitionError, Work




# Kernel/housekeeping-owned metadata inside a workdir: the genome tool's own
# state and caches (`.genome/app-health.json`, `.genome/index.db` and its
# `-wal`/`-shm` sidecars). A read-only body's breach check must never grade the
# kernel's own bookkeeping as the body's write — measured live 2026-12-21, an
# innocent `plan` run failed `modified the working directory` because
# housekeeping rewrote `.genome/app-health.json` inside its snapshot window.
HOUSEKEEPING_WRITE_PREFIXES = (".genome/app-health.json", ".genome/index.db")


def _is_housekeeping_path(rel: str) -> bool:
    return any(rel == p or rel.startswith(p) for p in HOUSEKEEPING_WRITE_PREFIXES)



class SurfaceMixin:
    def route_dept(self, title: str, intent: str) -> dict:
        """Which department should own new work, from their missions. `dept` is None when the model is off or
        unsure: the work then goes to the executive, whose CEO shapes and routes it."""
        depts = [d for d in self.org.depts() if d["slug"] != EXECUTIVE]
        if len(depts) < 2:
            return {"dept": depts[0]["slug"] if depts else None, "source": "only one"}
        a = self._ask("routing", f"Work: {title}\n\n{intent}", {"dept": choice(
            "Which department should own this work?",
            {d["slug"]: f"{d['name']}: {d.get('mission') or ''}"[:300] for d in depts})})
        if a is None:
            return {"dept": None, "source": "off" if not self.decider.on else "failed", "error": self.decider.error}
        slug, conf = picked(a["dept"])
        return {"dept": slug if conf >= float(self.decider.cfg["min_confidence"]) else None, "model_dept": slug,
                "confidence": round(conf, 3), "source": "classifier"}

    def _failure_cause(self, task_id: str) -> str:
        """Failure triage for an incident: the MEASURED cause of the last failed run.

        The kernel classifies every failed run from its own log when the run ends
        (holon.execution.failure), so the incident names a measurement instead of a model's guess.
        Measured 2026-11-06: the incidents on the live instance carried "Likely cause (decision
        model, 89%): environment: a missing tool, file, permission, credential or network path" —
        a guess, and the corpus says 263 of the failures were one permission fault and 40 were one
        route timeout. The decision model is still asked when the log says nothing a rule can
        classify: a guess labelled as a guess beats silence.
        """
        r = self.wconn.execute("SELECT log_path, failure_class, driver FROM runs WHERE task_id=? AND status IN "
                               "('failed','timeout') AND log_path IS NOT NULL ORDER BY started_at DESC LIMIT 1",
                               (task_id,)).fetchone()
        recorded = (r["failure_class"] if r else None)
        if recorded and recorded != "unknown":
            _, evidence = failure.classify_log(r["log_path"], driver=r["driver"])
            return f"\nMeasured cause: {recorded}" + (f" — {evidence}" if evidence else "") + "."
        try:
            tail = Path(r[0]).read_text(errors="replace")[-6000:] if r else ""
        except OSError:
            tail = ""
        a = self._ask("triage", f"Log of a failed agent run:\n{tail}", {"cause": choice(
            "What most likely made this run fail?", FAILURE_CAUSES)}) if tail else None
        if a is None:
            return ""
        cause, conf = picked(a["cause"])
        return f"\nLikely cause (decision model, {conf:.0%}): {cause}: {FAILURE_CAUSES.get(cause, '')}."

    # ── push mode ─────────────────────────────────────────────────────────
    def run_driver(self, claimed: Claimed, driver_name: str) -> dict:
        drv = drivers.get(self.home, driver_name)
        if not drv.memory_isolated and (self.config.get("isolation") or {}).get("require_memory_isolation"):
            raise drivers.DriverError(
                f"driver {drv.name!r} declares memory_isolated = false (shared cross-run memory bank), "
                "refused because [isolation] require_memory_isolation = true"
            )
        brief = briefs.load(self.home, claimed.run["id"])
        workdir = claimed.node.get("workdir")
        trusted = drv.read_only_enforced and self.config["planner"].get("trust_harness_read_only")
        guard = (vocab.POSTURE[claimed.run["kind"]] == "observe" and workdir and Path(workdir).is_dir()
                 and self.config["planner"]["enforce_read_only"] and not trusted
                 and not claimed.brief_dir.resolve().is_relative_to(Path(workdir).resolve()))
        ignore = list(self.config["planner"].get("guard_ignore") or [])
        before = staleness.snapshot(Path(workdir), ignore) if guard else None

        def alive() -> bool:  # the harness is still working: keep its lease (a dead dispatcher stops renewing)
            try:
                # Same contract as the script lane: `heartbeat` no-ops on a terminal
                # run, so liveness is the returned row's status, not a raise.
                return self.work.heartbeat(claimed.run["id"])["status"] == "running"
            except TransitionError:  # the agent already submitted, or the run was swept: stop the harness
                return False
        # THE GUARDRAIL WALL (Sprint 4). For a non-chair altitude the run's
        # reachable surface is snapshotted and every file the altitude may not
        # write is stashed BEFORE the body runs; after it exits, any denied
        # create/modify/delete is reverted byte-for-byte, quarantined, and the
        # run is failed `guardrail_violation` — submit is never accepted.
        guard_alt, guard_roots, guard_pre, guard_pre_dir = None, [], None, None
        workdir_g = claimed.node.get("workdir")
        if workdir_g and Path(workdir_g).is_dir():
            try:
                from holon.execution import plane_bridge as _pb_guard
                guard_alt = _pb_guard.actor_altitude_for(
                    self, f"emp:{claimed.employee['id']}" if claimed.employee else self.actor,
                    claimed.node.get("dept_id"))
            except Exception:
                guard_alt = "emp"
            if run_policy.canon_altitude(guard_alt) != "chair":
                try:
                    _slug = self._dept_slug(claimed.node.get("dept_id"))
                    _scope = self.scope(_slug) or {}
                except Exception:
                    _scope = {}
                guard_roots = [Path(workdir_g)] + [
                    Path(r) for r in (_scope.get("roots") or [])
                    if r and Path(r).is_dir()]
                guard_roots = list(dict.fromkeys(guard_roots))
                run_dir_g = self.home.run_dir(claimed.run["id"])
                run_dir_g.mkdir(parents=True, exist_ok=True)
                guard_pre_dir = run_dir_g / "guardrail-preimage"
                try:
                    run_policy.guardrail_preimage(guard_roots, guard_alt, guard_pre_dir)
                except Exception:
                    pass
                # Guardrail mode: the snapshot records only the denied surface
                # (git ls-files fast path on a worktree) — the wall diffs what it
                # must see, not every byte of a 10k-file tree twice per run.
                guard_match = run_policy.surface_matcher(guard_alt)
                guard_pre, _ = _snapshot(guard_roots, interesting=guard_match,
                                         followlinks=False)

        out = drivers.run(self.home, drv, brief, claimed.token, alive=alive, isolation=self.isolation,
                          altitude=guard_alt)
        if out.get("usage"):
            u = dict(out["usage"])
            if u.get("cost") is None:
                est = self._estimate_usage_cost(u, claimed.run, {})
                if est is not None:
                    u["cost"] = est
            self.work.set_run_usage(claimed.run["id"], u.get("tokens_in"), u.get("tokens_out"),
                                    u.get("cost"), tool_calls=u.get("tool_calls"),
                                    duration_s=u.get("duration_s"),
                                    tokens_total=u.get("tokens_total"))
        # POST-RUN WALL: diff the surface, revert + quarantine every denied write,
        # then fail the run closed. Runs BEFORE the read-only/self-submit checks so
        # a body that submitted its own envelope cannot launder a breach through
        # the early return below.
        guard_breach = None
        if guard_pre is not None and guard_roots:
            try:
                guard_post, _ = _snapshot(guard_roots, interesting=guard_match,
                                          followlinks=False)
                qroot = Path(self.home.root) / "var" / "quarantine" / "guardrail-breaches"
                guard_breach = run_policy.enforce_guardrail_snapshot(
                    claimed.run["id"], guard_alt, guard_pre, guard_post,
                    workdir_g, qroot, roots=guard_roots,
                    preimage_dir=guard_pre_dir)
            except Exception as exc:  # the wall itself must fail closed, loudly
                guard_breach = {"run_id": claimed.run["id"], "altitude": guard_alt,
                                "violations": [{"path": "<enforcement-error>",
                                                "rel": "<enforcement-error>",
                                                "change": "unknown",
                                                "rule": "deny:enforcement",
                                                "reason": f"guardrail enforcement failed: {exc}"}],
                                "restored": [], "quarantined": []}
            if guard_breach:
                note = ("guardrail violation: " + "; ".join(
                    f"{v['change']} {v['rel']} ({v['rule']})"
                    for v in guard_breach["violations"][:5]))
                self._persist_run_telemetry(claimed.run["id"])
                run_row = self.work.get_run(claimed.run["id"])
                if run_row["status"] == "running":
                    self.work.block_for_gate(claimed.run["id"], note,
                                             blocked_reason="guardrail_violation")
                    with write_txn(self.work.conn):
                        self.work.conn.execute(
                            "UPDATE runs SET failure_class='guardrail_violation',"
                            " failure_evidence=? WHERE id=?",
                            (json.dumps(guard_breach["violations"])[:2000],
                             claimed.run["id"]))
                else:
                    with write_txn(self.work.conn):
                        self.work.conn.execute(
                            "UPDATE runs SET failure_class='guardrail_violation',"
                            " failure_evidence=? WHERE id=?",
                            (json.dumps(guard_breach["violations"])[:2000],
                             claimed.run["id"]))
                        self.work._event(
                            "run", claimed.run["id"], None, None,
                            f"guardrail violation on a closed run: {note}", actor="kernel")
                try:
                    self._incident(
                        f"Incident: guardrail violation run {claimed.run['id']}",
                        f"{note}\nEvidence: {self.home.root}/var/quarantine/"
                        f"guardrail-breaches/{claimed.run['id']}/breach.json")
                except Exception:
                    pass
                return {"stage": claimed.run["kind"], "breach": guard_breach["violations"],
                        "guardrail": guard_breach,
                        "work": self.work.work_of(claimed.node["id"])}
        changed = staleness.changes(before, staleness.snapshot(Path(workdir), ignore)) if guard else []
        if changed:
            changed, housekeeping = self._attribute_read_only_changes(Path(workdir), changed)
            if housekeeping:
                # Concurrent kernel housekeeping (genome caches, HOD evolution
                # intake writing `processes/PR-*.md`, janitor reports) runs under
                # the OPERATOR uid while an isolated body runs under agent_user.
                # Its writes are not the body's breach: record them where audits
                # see them and grade only what the body could have written.
                with write_txn(self.wconn):
                    self.work._event(
                        "task", claimed.node["id"], None, None,
                        "housekeeping_concurrent_write: " + ", ".join(housekeeping[:10])
                        + (f" and {len(housekeeping) - 10} more" if len(housekeeping) > 10 else ""),
                        actor="kernel")
        breach = (f"{claimed.run['kind']} run modified the working directory (must be read-only): "
                  + ", ".join(changed[:5]) + (f" and {len(changed) - 5} more" if len(changed) > 5 else ""))
        if self.work.get_run(claimed.run["id"])["status"] != "running":  # the agent submitted itself (pull-in-push)
            if changed:  # too late to discard the result: record it where audits and retros see it
                with write_txn(self.wconn):
                    self.work._event("task", claimed.node["id"], None, None, f"read-only breach: {breach}",
                                     actor=f"emp:{claimed.employee['id']}" if claimed.employee else None)
            post = self.post_execute(claimed.node["parent_id"]) if claimed.run["kind"] == "execute" else {}
            return {"stage": claimed.run["kind"], "submitted_by_agent": True, "breach": [breach] if changed else None,
                    **post, "work": self.work.work_of(claimed.node["id"])}
        if changed:
            return self._contract_breach(self.work.get_run(claimed.run["id"]), [breach], out, out["exit_code"])
        if out.get("envelope") is None:
            # The body produced no envelope. A harness that printed its answer but never wrote the
            # file — the observed failure is a body that reasons its way to `holon_submit` and then
            # keeps exploring until the timeout takes it — leaves the run with nothing at all, so
            # the stage is recycled with no record of what it tried. Record the stall: a kernel
            # event says so, surfaced to the Chair, and a guard test below keeps it from regressing.
            self.work._event("run", claimed.run["id"], None, None,
                            "no envelope: the body produced no result (kept exploring until its "
                            "budget ran out); its output is in driver.log",
                            actor=f"emp:{claimed.employee['id']}" if claimed.employee else None)
        return self.submit(claimed.run["id"], out["envelope"], out["exit_code"], driver_output=out)

    def _agent_body_uid(self) -> int | None:
        """The uid an isolated body writes as, or None when isolation is off.

        None means attribution is impossible — the body ran as the kernel's own
        user, so every change is the body's until proven otherwise (fail closed,
        the pre-attribution behavior exactly).
        """
        iso = self.isolation
        if not iso or not iso.get("agent_user"):
            return None
        try:
            return pwd.getpwnam(iso["agent_user"]).pw_uid
        except KeyError:
            return None

    def _attribute_read_only_changes(self, workdir: Path, changed: list[str]) -> tuple[list[str], list[str]]:
        """Split a read-only stage's changed paths into (body breach, housekeeping).

        Two layers, cheapest first:

        1. **Path exclusion.** `.genome/app-health.json` and `.genome/index.db*`
           are the genome tool's own state — the kernel's, never a body's declared
           write — so they are housekeeping on any uid.
        2. **UID attribution.** When isolation gives the body its own user, a
           changed path whose `st_uid` is NOT the agent uid was written by someone
           else (kernel housekeeping, evolution intake, the operator's own
           processes) and is recorded as `housekeeping_concurrent_write`, never a
           breach. A path owned by the agent uid — or one that cannot be stat'ed
           (a deletion leaves no owner to check) — fails closed as a breach.
        """
        agent_uid = self._agent_body_uid()
        breach: list[str] = []
        housekeeping: list[str] = []
        for rel in changed:
            if _is_housekeeping_path(rel):
                housekeeping.append(rel)
                continue
            if agent_uid is None:
                breach.append(rel)
                continue
            try:
                uid = os.lstat(workdir / rel).st_uid
            except OSError:
                breach.append(rel)  # deleted or vanished mid-check: cannot attribute, fail closed
                continue
            (breach if uid == agent_uid else housekeeping).append(rel)
        return breach, housekeeping

    def export_department(self, dept: str, dest: str) -> dict:
        """G12: write one department's archive (see execution/portability.py)."""
        from holon.execution import portability
        d = self.org.dept(dept)
        return portability.export_department(self, d["id"], dest)

    def import_department(self, archive: str) -> dict:
        """G12: create a department from an archive (see execution/portability.py)."""
        from holon.execution import portability
        return portability.import_department(self, archive)

    def intake_file(self, key: str, title: str, intent: str, *, dept: str | None = None,
                    task_class: str | None = None, risk: str = "normal",
                    acceptance: str | None = None, priority: int = 3) -> dict:
        """File work with an **intake key** — G4, the Chair-key-free external intake.

        A scanner in a venture pool has no Holon identity, so before this every lead it
        found stopped at the Chair. This is the credential that ends that stop, and it is
        scoped three ways so it is never a second Chair key:

        1. **One department.** The key names its own; filing anywhere else is refused,
           and the refusal names the department it tried.
        2. **A grade floor the Chair sets per department.** A key at G1 cannot file an
           irreversible job (G4) or anything the floor puts above it.
        3. **The task classes the key may file**, so a key for `lead` does not file
           `objective`.

        The filed work is a normal root node: it enters the work graph, is planned,
        approved, executed and verified like anything else. The key only *files*; it
        never approves and never decides.
        """
        p = self.auth.intake_principal(key)
        target = dept or p.dept_id
        if not target:
            raise PermissionError("an intake key must name the department it files into")
        if target != p.dept_id:
            raise PermissionError(f"an intake key for {p.dept_id} cannot file into {target}")
        if p.task_classes and task_class and task_class not in p.task_classes:
            raise PermissionError(f"an intake key for {p.dept_id} may not file task class "
                                   f"{task_class!r} (it may file: {', '.join(p.task_classes)})")
        # the floor: the Chair's per-department limit, and the risk's own floor
        risk_floor = grading.RISK_FLOOR.get(risk, 1)
        limit = grading.parse_grade(p.floor) if isinstance(p.floor, str) else 1
        if risk_floor > limit:
            raise PermissionError(f"an intake key for {p.dept_id} has floor {p.floor}; "
                                   f"this job is {risk} (floor G{risk_floor})")
        d = self.org.dept(target)
        work = self.work.add_work(title, intent, dept=d["id"], task_class=task_class, risk=risk,
                                   acceptance=acceptance, priority=priority, source="intake",
                                   requested_by=p.actor, expand=True)
        return work
