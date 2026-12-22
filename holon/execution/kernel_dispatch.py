"""Dispatch mixin: the claim/tick/dispatch/schedule-gate half of `Kernel`.

Split out of `service.py` (F6): chair channels, dispatch prepare/finish/list, the breaker check,
automation gates and dedup, the refusal sentences, `dispatch`/`_dispatch`/`tick`, routine firing,
dispatch records, worktree salvage and `_spawn`. Every method is a `Kernel` method moved verbatim
-- `self.*` resolves through inheritance, so callers see no change.
"""

from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from holon.core import vocab
from holon.core.db import now, write_txn
from holon.core.ids import new_id
from holon.execution import breaker, briefs, drivers, isolation, lifecycle, tick_state
from holon.execution.briefs import kernel_env
from holon.execution.kernel_lib import (_GATE_STAGES, command_resolves,
                                        operation_commands)
from holon.execution.work import TransitionError


class DispatchMixin:
    def chair_channels(self) -> set[str]:
        """The Chair's channel identities (H8): '<platform>:<user id>' refs, e.g. 'chat:123456'.
        A runtime that fronts a channel (a gateway) may run Chair commands only for a message from
        one of these identities; the broker allowlist still forbids every Chair command, so an agent
        cannot reach that path."""
        return set(self.config.get("chair", {}).get("channels") or [])

    def prepare_dispatch(self, employee_id: str, stage: str | None = None, task_id: str | None = None) -> dict | None:
        """H6: claim a stage and hand an external supervisor everything it needs to run the body
        itself — the driver's rendered command, the run's environment, the brief, policy.json and the
        run token — without spawning anything. The supervisor hands the finished body back with
        `finish_run` (CONTRACT §12). The claim, lease and concurrency rules are exactly dispatch's."""
        emp = self.org.employee(employee_id)
        claimed = self.claim(stage, employee_id, emp["driver"], task_id, max_running=emp["max_concurrency"])
        if claimed is None:
            return None
        drv = drivers.get(self.home, emp["driver"])
        brief = briefs.load(self.home, claimed.run["id"])
        cmd, cwd = drivers.render(drv, brief)
        # The pool path must hand the body the SAME environment `drivers.run` would have:
        # `driver_env` (the {run_memory}-style placeholders formatted per run — KB-8) plus
        # PYTHONUNBUFFERED, and the per-run directories that env names must exist BEFORE the
        # harness looks for them. Measured live 2026-12-09: the raw `drv.env` table reached the
        # body unformatted, so every pool run shared one memory bank — the exact fallback
        # `prepare_run_dir` exists to prevent.
        drivers.prepare_run_dir(Path(brief["brief_md"]).parent, drv)
        # Same sandbox decision `drivers.run` makes on the detached path: the pool's
        # `command` IS what `_spawn_body` execs, so the wrap has to happen here, once,
        # before the prepared dict leaves the kernel.
        try:
            from holon.execution import plane_bridge as _pb_sandbox
            _alt = _pb_sandbox.actor_altitude_for(
                self, f"emp:{emp['id']}", emp.get("dept_id"))
        except Exception:
            _alt = "emp"
        cmd, sandbox_status = drivers.sandbox_wrap(drv, cmd, cwd, brief, altitude=_alt)
        base_env = drivers.run_env(self.home, brief, claimed.token,
                                   self.isolation.get("broker") if self.isolation else None)
        ahome = drivers.agent_home(self.isolation)
        if ahome:
            base_env["HOME"] = ahome
        env = {**base_env, **drivers.driver_env(drv, brief), "PYTHONUNBUFFERED": "1"}
        return {"run": claimed.run["id"], "stage": brief["stage"], "task": brief["task_id"],
                "employee": employee_id, "driver": drv.name, "command": cmd, "cwd": cwd,
                "env": env, "timeout_s": drv.timeout_s, "brief_md": brief["brief_md"],
                "result_path": brief["result_path"], "policy_json": str(claimed.brief_dir / "policy.json"),
                "lease_until": claimed.run["lease_until"],
                "trace_id": claimed.run.get("trace_id"), "dept": (emp or {}).get("dept_slug"),
                "home": str(self.home.root), "sandbox": sandbox_status,
                **({"isolation": {"agent_user": self.isolation["agent_user"],
                                   "runner": self.isolation.get("runner")}} if self.isolation else {})}

    def finish_run(self, run_id: str, exit_code: int = 0,
                   driver_output: dict | None = None) -> dict:
        """H6: a supervisor hands a finished body in. This process is the kernel's short Python
        process: it salvages result.json (a missing or invalid result is a contract breach, exactly
        as in push mode), submits it, and runs what follows — machine checks, then the judge.

        `driver_output` is `drivers.collect_output`'s record from the pool path: its measured
        `usage` lands on the run row first (the detached `run_driver` does the same before
        submit), and a resolved `envelope` — including the stdout fallbacks — is handed to
        `submit` instead of being lost when the body never wrote result.json."""
        run = self.work.get_run(run_id)
        if run["status"] != "running":
            raise TransitionError(f"run {run_id} is '{run['status']}' (nothing to finish)")
        out = driver_output or {}
        usage = out.get("usage") or {}
        if usage:
            self.work.set_run_usage(run_id, usage.get("tokens_in"), usage.get("tokens_out"),
                                    usage.get("cost"), tool_calls=usage.get("tool_calls"),
                                    duration_s=usage.get("duration_s"),
                                    tokens_total=usage.get("tokens_total"))
        return self.submit(run_id, out.get("envelope") if out else None, exit_code,
                           driver_output={"stdout_tail": out.get("stdout_tail", ""),
                                          "stderr_tail": out.get("stderr_tail", ""),
                                          "envelope_source": out.get("envelope_source")}
                           if out else None)

    def dispatches(self, limit: int = 20, dept: str | None = None) -> list[dict]:
        """The dispatch ledger, read: what every dispatch did, and why it refused.

        The OUTCOME of a dispatch is a row, written by the heartbeat before it spawns the
        child -- because the child may die before it can write anything. This is the read
        side of that, and it is the answer to the question the instance could not answer
        before: *what are the agents doing, and why are they not doing more?*

        Measured live 2026-11-12, an hour after the ledger existed: 3 dispatches and 129
        refusals, every refusal saying the same thing -- "the work it could claim is
        backing off after repeated failures". Nothing on any surface had said that.
        """
        out: list[dict] = []
        # The department filter is applied BEFORE the limit, in SQL. Filtering after the fact
        # means the limit has to be guessed: `LIMIT limit*6` returns fewer than asked whenever
        # the last six rows are another department's, which is exactly what a reader asking
        # "what did OSS-GROWTH do?" gets on a busy instance.
        #
        # And the employee and department come from the JOIN, not from one `org.employee()`
        # call per row: the ledger's reader is the thing an operator asks when they want to
        # know what the organisation is doing, and a query that costs a lookup per row stops
        # being usable at the size the ledger actually reaches.
        cols = ("d.id, d.schedule_id, d.employee_id, d.stage, d.spawned_at, d.finished_at, "
                "d.outcome, d.why, d.run_id, e.name AS employee, p.slug AS dept")
        if dept:
            ids = [e["id"] for e in self.org.employees(dept)]
            if not ids:
                return []
            marks = ",".join("?" * len(ids))
            rows = self.wconn.execute(
                f"SELECT {cols} FROM dispatches d LEFT JOIN employees e ON e.id = d.employee_id "
                f"LEFT JOIN departments p ON p.id = e.dept_id "
                f"WHERE d.employee_id IN ({marks}) ORDER BY d.spawned_at DESC LIMIT ?",
                (*ids, int(limit))).fetchall()
        else:
            rows = self.wconn.execute(
                f"SELECT {cols} FROM dispatches d LEFT JOIN employees e ON e.id = d.employee_id "
                f"LEFT JOIN departments p ON p.id = e.dept_id "
                f"ORDER BY d.spawned_at DESC LIMIT ?", (int(limit),)).fetchall()
        return [dict(r) for r in rows]

    def refusal_summary(self, window_hours: float = 24.0) -> dict:
        """Why dispatches are being refused, aggregated — the answer to a refusal storm.

        A `26,290`-refusal day is only explainable if the reasons are counted, not read one row
        at a time: this groups `dispatches.why` over a rolling window, overall and per
        department, so `notify.failing`-class silence and breaker storms name their cause.
        Reasons are normalized (whitespace collapsed, truncated) so one cause does not split
        into twenty spellings.
        """
        since = (datetime.now(timezone.utc) - timedelta(hours=window_hours)).strftime(
            "%Y-%m-%dT%H:%M:%S.%fZ")
        rows = self.wconn.execute(
            "SELECT d.why, e.dept_id, p.slug AS dept, count(*) AS n FROM dispatches d "
            "LEFT JOIN employees e ON e.id = d.employee_id "
            "LEFT JOIN departments p ON p.id = e.dept_id "
            "WHERE d.outcome='refused' AND d.spawned_at >= ? GROUP BY d.why, p.slug",
            (since,)).fetchall()
        def _norm(why):
            w = " ".join(str(why or "(no reason recorded)").split())
            return w[:160]
        total: dict[str, int] = {}
        per_dept: dict[str, dict[str, int]] = {}
        for r in rows:
            reason = _norm(r["why"])
            n = int(r["n"])
            total[reason] = total.get(reason, 0) + n
            dept = r["dept"] or "(none)"
            bucket = per_dept.setdefault(dept, {})
            bucket[reason] = bucket.get(reason, 0) + n
        top = lambda d: sorted(d.items(), key=lambda kv: -kv[1])[:10]   # noqa: E731
        return {"window_hours": window_hours, "total_refusals": sum(total.values()),
                "top_reasons": [{"reason": r, "count": n} for r, n in top(total)],
                "by_dept": {d: [{"reason": r, "count": n} for r, n in top(rs)]
                            for d, rs in sorted(per_dept.items())}}

    def breaker_check_for(self, failure_class: str) -> str | None:
        """The `[checks.class]` entry whose passing re-arms a gate for this failure class.

        A gate is only useful if something can clear it, and the repair is a CHECK, not time: the
        class-blind ladder waited longer, which cannot fix a harness that fails the same way every
        run. Returns None unless the config names a class AND that name resolves to a real
        `[checks.class]` entry -- a gate naming a check that does not exist would re-arm on nothing.
        """
        if not failure_class:
            return None
        name = (self.config.get("breaker", {}).get("class_checks", {}) or {}).get(failure_class)
        if not name:
            return None
        if name not in (self.config.get("checks", {}).get("class", {}) or {}):
            return None
        return name

    def schedule_gated(self, schedule_id: str) -> bool:
        """Is this schedule stopped by the breaker? The tick's dispatch loop asks, through ONE reader.

        A recurring schedule's operation is keyed by `template:<template_id>`, while a wake advance
        is keyed by `schedule:<schedule_id>` -- so asking one let a schedule gated on the other keep
        firing. Both are asked here, and a missing breaker means nothing is gated.
        """
        if self.work.breaker is None:
            return False
        keys = self.gated_subject_keys("operation", schedule_id)
        row = self.wconn.execute("SELECT template_id FROM schedules WHERE id=?",
                                 (schedule_id,)).fetchone()
        if row and row["template_id"]:
            keys.append(breaker.subject_key("template", row["template_id"]))
        keys.append(breaker.subject_key("schedule", schedule_id))
        for key in dict.fromkeys(keys):
            if self.work.breaker.is_gated_at_any_stage(key):
                return True
        return False

    def duplicate_automations(self) -> list[dict]:
        """R1: which automations are the same job twice — the shared rule, with the keep/retire split.

        `automations.duplicate_groups` computes the grouping doctor reports; this resolves it into a
        keep/retire decision for the one case where the decision is a rule, and flags the case where
        it is not. `same_firing` (same job, same clock) is unambiguous: keep one, retire the rest.
        `same_purpose` (different jobs, one purpose) carries NO proposal -- doctor's own text says
        both may be wanted, so which one survives is a judgement.

        THE KEEPER IS CHOSEN BY MERIT, NOT BY POSITION. The first version kept the first ref in the
        group, and `list_all` sorts oldest-first -- which on the live estate meant keeping the STALE
        row and retiring the WORKING one: the `research` and `retro` wake pairs are each an old
        `enabled=0` row beside a newer `enabled=1` row, so "oldest wins" would have switched a live
        wake off and left the dead one. So the ranking is: (1) in service (`enabled=on`) over not,
        (2) furthest along the lifecycle, (3) most recent next-fire. A pair where one is disabled
        keeps the enabled one, which is what an operator means by "the live one".
        """
        from holon.execution import automations as _auto
        meta = {r["ref"]: r for r in _auto.list_all(self)}

        def _rank(ref: str):
            r = meta.get(ref) or {}
            adopted = r.get("tier") == "adopted"
            enabled = 0
            if adopted:
                enabled = 1 if r.get("state") not in ("off", "unknown") else 0
            else:
                enabled = 1 if r.get("state") == "on" else 0
            lc = None
            if self.lifecycle is not None:
                for kind in vocab.AUTOMATION_KINDS:
                    row = self.lifecycle.row(kind, ref)
                    if row is not None:
                        lc = row["state"]
                        break
            rank = {"production": 3, "testing": 2, "proposed": 1}.get(lc or "", 0)
            return (enabled, rank, r.get("next") or "", ref)

        groups = []
        for g in _auto.duplicate_groups(self):
            if g["kind"] != "same_firing":
                groups.append(dict(g, keep=[], retire=[]))
                continue
            refs = sorted(g["refs"], key=_rank, reverse=True)
            groups.append(dict(g, keep=[refs[0]], retire=refs[1:]))
        return groups

    def dedup_plan(self) -> dict:
        """What `lifecycle dedup` WOULD retire, with the reason per row. Nothing is written."""
        proposals = []
        for g in self.duplicate_automations():
            if g["kind"] != "same_firing":
                continue
            for ref in g["retire"]:
                proposals.append({
                    "ref": ref, "kind": "same_firing", "job": g["job"], "clock": g["clock"],
                    "keep": g["keep"][0], "reason": "same job at the same clock",
                })
        return {"proposals": proposals,
                "groups": [g for g in self.duplicate_automations() if g["kind"] == "same_firing"],
                "ambiguous": [g for g in self.duplicate_automations() if g["kind"] != "same_firing"]}

    def dedup_apply(self, *, actor: str) -> dict:
        """Retire the redundant extras. Chair only, idempotent, reversible (`retired -> testing`).

        Retiring an automation is a lifecycle transition, so the actor rule is the one
        `lifecycle retire` follows — the kernel may PROPOSE, only the Chair may APPLY. Rows already
        retired (or not declared at all) are skipped rather than failing, which is what makes a second
        apply a no-op: the deduplication is a convergence, not a one-way door.
        """
        if actor != vocab.CHAIR:
            raise PermissionError(
                f"only the Chair may retire a redundant automation (tried {actor!r}); "
                "`lifecycle dedup` reports what it would do for anyone")
        if self.lifecycle is None:
            return {"retired": [], "skipped": [], "reason": "no lifecycle table on this instance"}
        retired, skipped = [], []
        for p in self.dedup_plan()["proposals"]:
            ref = p["ref"]
            row = (self.lifecycle.row("operation", ref)
                   or self.lifecycle.row("wake", ref)
                   or self.lifecycle.row("adopted", ref))
            if row is None:
                # Nothing to retire: a schedule no lifecycle row governs is already inert for firing
                # purposes (`_retired_automations` reads the lifecycle table, not the schedules table).
                skipped.append({"ref": ref, "why": "no lifecycle row"})
                continue
            if row["state"] == "retired":
                skipped.append({"ref": ref, "why": "already retired"})
                continue
            self.lifecycle.set_state(row["kind"], ref, "retired", actor=actor,
                                     note=f"duplicate of {p['keep']}: {p['reason']}")
            self.work._event("automation", ref, None, None,
                             f"dedup: retired as a duplicate of {p['keep']} ({p['reason']})",
                             actor=actor)
            retired.append(ref)
        return {"retired": retired, "skipped": skipped}

    def _retired_automations(self) -> list[str]:
        """Which automation refs must not fire: `retired`, and `proposed` before it is live.

        A `proposed` automation is declared and NOT tested -- `declare()` starts there -- so one must
        wait for the Chair's testing → production flip, not fire. The first version selected
        `retired` only, so a declared-but-untested automation ran. The tick's report says which.
        """
        rows = self.lifecycle.by_state("retired") + self.lifecycle.by_state("proposed")
        return [r["ref"] for r in rows if r.get("kind")]

    def _rearm_gated(self, subject: str, check_name: str) -> None:
        """A named check passing is what clears a gate: one probe run, not a longer wait.

        The gate's OWN statement of what must be repaired is binding -- another check passing proves
        nothing about this one, and re-arming on it would let an unrelated green release a subject
        whose fault is still there.
        """
        if self.work.breaker is None:
            return
        # Read the gate's OWN statement of what must be repaired, off the row it wrote.
        # Try the name as given, then the two keys a subject may be filed under. The RESOLVED key
        # is what must be probed -- probing the raw name opens nothing, which is the bug this
        # assignment fixed: the lookup found the row and then released a different string.
        #
        # AND AT THE STAGE THE GATE NAMES, NOT ONLY `execute`. Found by the 2026-11-24 Hydrogen
        # review: this method looked its row up at a hardcoded `"execute"` in three places, so a
        # gate recorded on any other stage could never be FOUND -- let alone released. Measured on
        # the live estate the same day: 50 gates, **39 at a stage other than `execute`** (research
        # 12, retro 8, plan 8, approve 8, repair 2, verify 1). A third lock, independent of the two
        # the pack already named (a blank `check_id` and an empty `guards` table): clearing the
        # first two would still have left 39 of 50 releases unreachable.
        #
        # The stage comes off the row, so the reader consults the population its writer recorded --
        # which is the recurring shape in this file, and the one this round finally sees in the
        # code rather than only in the config.
        row = None
        key = None
        stage = None
        for cand in (subject, f"work:{subject}", breaker.subject_key("template", subject),
                     breaker.subject_key("schedule", subject)):
            if not cand:
                continue
            for st in _GATE_STAGES:
                found = self.work.breaker.gate(cand, st)
                if found is not None:
                    row, key, stage = found, cand, st
                    break
            if row is not None:
                break
        if row is None:
            return
        want = row["check_id"] if "check_id" in row.keys() else None
        if want and want != check_name:
            return
        self.work.breaker.enter_probing(key, stage, check_passed=True,
                                        check=check_name)

    def _record_swept_usage(self, swept: list[dict]) -> None:
        """Recover `<run>/usage.json` for runs the lease sweep just closed.

        A dead run cannot submit, so `set_run_usage` never ran for it -- but a harness that
        streams its own telemetry may have left `usage.json` behind anyway. Reading it here is
        the difference between a timeout row that says "unknown" and one that says what the
        body actually burned. One bad run dir must not stop the rest, so each read is contained.
        """
        for s in swept:
            rid = s.get("run") if isinstance(s, dict) else None
            if not rid:
                continue
            try:
                run = self.work.get_run(rid)
                u = self._run_usage(run, {})
                if u:
                    self.work.set_run_usage(rid, u.get("tokens_in"), u.get("tokens_out"),
                                            u.get("cost"), tool_calls=u.get("tool_calls"),
                                            duration_s=u.get("duration_s"), build=u.get("build"),
                                            tokens_total=u.get("tokens_total"))
                self._persist_run_telemetry(rid)
            except Exception:
                continue

    def is_gated(self, kind: str, ref: str) -> bool:
        """Is this automation stopped by the breaker? Lenient where a question is asked.

        NAMING a key is strict (`subject_key_for` raises for a row that is not there); ASKING about
        one is not -- "no such automation" and "not stopped" are the same answer to this question,
        and raising here made any status surface crash on a lifecycle row whose subject was deleted.
        """
        if self.work.breaker is None or self.lifecycle is None:
            return False
        for key in self.gated_subject_keys(kind, ref):
            if self.work.breaker.is_gated_at_any_stage(key):
                return True
        return False

    def _automation_state(self, task_id: str) -> str | None:
        """The lifecycle state governing a TASK: `production`, `testing`, ... or None.

        A task belongs to a work, and a work is either a stage of an OPERATION's template (whose
        lifecycle row is keyed by the schedule id) or an ordinary work. Both resolve through
        `lifecycle.subject_key_for`, which is the one place that knows the mapping. None means no
        lifecycle row governs this task -- the common case, and not an error: it is opt-in.
        """
        if self.lifecycle is None:
            return None
        # A schedule or adopted id is not a task at all, so the tasks lookup must not be the entry
        # point: the tick holds `sch_...` and the registry holds `auto_...`.
        for kind in vocab.AUTOMATION_KINDS:
            try:
                direct = self.lifecycle.state_of(kind, task_id)
            except Exception:
                direct = None
            if direct:
                return direct
        row = self.wconn.execute("SELECT id, parent_id FROM tasks WHERE id=?",
                                 (task_id,)).fetchone()
        if row is None:
            return None
        work_id = row["parent_id"] or row["id"]
        wr = self.wconn.execute("SELECT requested_by FROM tasks WHERE id=?",
                                (work_id,)).fetchone()
        if wr is None:
            return None
        req = wr["requested_by"] or ""
        if req.startswith("recurring:"):
            template = req[len("recurring:"):]
            sched = self.wconn.execute(
                "SELECT id FROM schedules WHERE template_id=?", (template,)).fetchone()
            if sched is None:
                return None
            try:
                return self.lifecycle.state_of("operation", sched["id"])
            except Exception:
                return None
        return None

    def gated_subject_keys(self, kind: str, ref: str) -> list[str]:
        """Every breaker subject key that names this automation -- ONE translator, not two.

        An operation is a TEMPLATE that fires, so it is keyed by the template and by the schedule
        that fires it; a wake advance is keyed by the schedule; an adopted unit by its unit. The
        SQL reader and the Python reader both ask here, because when they each built their own the
        two disagreed about which population "stopped" meant.
        """
        keys: list[str] = []
        # ASKING IS LENIENT. An operation whose schedule was deleted still has a template key,
        # and a caller asking "is this stopped?" must get an answer rather than an exception --
        # that is the whole of round 39's rule, and `subject_key_for` is deliberately strict
        # because NAMING a key for a row that does not exist is a different act.
        try:
            keys.append(lifecycle.subject_key_for(self.wconn, kind, ref))
        except Exception:
            pass
        if kind == "operation":
            # BOTH NAMES -- but only for a schedule that EXISTS. Adding `schedule:<ref>`
            # unconditionally meant a key for a schedule nothing holds, and asking about a deleted
            # schedule then matched nothing and read as "not gated" for the wrong reason.
            got = self.wconn.execute("SELECT id FROM schedules WHERE id=?", (ref,)).fetchone()
            if got is not None:
                keys.append(f"schedule:{ref}")
                for r in self.wconn.execute(
                        "SELECT id FROM schedules WHERE template_id=?", (ref,)):
                    keys.append(f"schedule:{r[0]}")
        if not keys:
            return []
        return list(dict.fromkeys(keys))

    def _gated_modes(self, backed: list[str]) -> set[str]:
        """Which failure MODES the breaker is holding, from a `backed_off()` result.

        `backed_off()` unions the class-blind ladder WITH the breaker's gated subjects, so a refusal
        built from it alone cannot tell "wait longer" from "stopped". Naming the wrong cause is
        worse than naming none: it sends an operator to wait for a stop that waiting cannot lift.
        """
        # The gated SUBJECTS are named in `backed` (task ids), and their modes live on the gate
        # rows -- so the mode is read from the table, not parsed out of an id. Parsing ids is what
        # made the first version return an empty set for a subject that was plainly gated.
        modes: set[str] = set()
        if self.work.breaker is None:
            return modes
        for t in backed or []:
            t = str(t)
            # An entry may be a TASK id or a subject key. `backed_off()` emits task ids, but a
            # caller that already holds `work:w1` must not have it looked up as a task and
            # silently dropped -- that is how the first version returned an empty set for a
            # subject that was plainly gated.
            if ":" in t:
                pairs = [(t, None)]
            else:
                # A BARE ID IS A WORK ID. `backed_off()` emits task ids, but a caller holding
                # `w1` means the work -- and trying only the task lookup made the mode invisible
                # for exactly the input the refusal path passes.
                pairs = breaker.subject_keys_for(self.wconn, t) or [(f"work:{t}", None)]
            for key, _stage in pairs:
                for stg in dict.fromkeys([_stage or "execute", "execute"]):
                    row = self.work.breaker.gate(key, stg)
                    if row is not None:
                        mode = row["mode"] if "mode" in row.keys() else None
                        if mode:
                            modes.add(mode)
        return {m for m in modes if m in vocab.FAILURE_MODES} or modes

    def _gate_holding_this_body(self, employee_id: str, stage: str | None,
                                backed: set | None = None) -> set[str]:
        """The failure MODES of the gate that actually refused THIS body's dispatch, or empty.

        ONE QUESTION, ONE ANSWER, TWO CALLERS. `backed_off()` is the ESTATE's gated set, so "a gate
        exists somewhere" is almost always true and is nobody's cause: MEASURED LIVE 2026-11-24, 37
        subjects holding 244 tasks made 336 refusals in 30 minutes all read "held by the circuit
        breaker" while 439 tasks were claimable once the gates were subtracted.

        The question is a COMPARISON, and it needs a stage: with the gates subtracted this body has
        claimable work, and without them it has none. Only then did the gate refuse THIS dispatch --
        and only then may a sentence name it, WITH its mode, because the mode is the repair.

        `stage=None` means the caller does not know which stage it dispatched for, and an
        undecidable question returns the empty set rather than an estate-wide guess. That is why
        `_refusal_reason` takes the stage: it used to answer this without one, and the answer was
        "no claimable work" for a body a gate was holding.
        """
        backed = set(self.backed_off()) if backed is None else set(backed)
        modes = self._gated_modes(backed)
        if not modes:
            return set()
        if self._claimable_for(employee_id, stage, backed):
            return set()          # the gate left this body free work: it is not the cause
        return modes if self._claimable_for(employee_id, stage, set()) else set()

    def _refusal_sentence(self, emp: dict, employee_id: str, stage: str | None,
                          why: str) -> str:
        """Finish a refusal sentence, naming the circuit breaker ONLY IF IT HELD THIS BODY.

        `backed_off()` is the ESTATE's gated set, not this employee's, so the arm that used to
        live here fired whenever ANY subject anywhere was gated: MEASURED LIVE 2026-11-24, 37
        subjects holding 244 tasks made 336 refusals in 30 minutes all read "the only work it
        could claim is held by the circuit breaker", naming nine probation and paused employees,
        while 439 tasks were claimable once the gates were subtracted. The sentence sent an
        operator to the breaker for a refusal the breaker had not caused.

        The narrow question is the one `_claimable_for` already answers for the wake arm: is
        there a ready task in this employee's stages that is NOT held? If there is, the gate did
        not refuse this dispatch and must not be named as though it had.
        """
        backed_now = set(self.backed_off())
        # THE NARROW QUESTION IS `_gate_holding_this_body`'s, NOT THIS FUNCTION'S. It compares the
        # with-gates answer against the without-gates one and returns the modes only when the gate
        # is what removed this body's work; `_refusal_reason` asks it the same question with the
        # same stage, so the two arms cannot disagree about whether a gate was the cause.
        gated_now = self._gate_holding_this_body(employee_id, stage, backed_now)
        narrowed = self._claimable_for(employee_id, stage, backed_now)
        if gated_now:
            if "circuit breaker" not in why:
                return ("the only work it could claim is held by the circuit breaker "
                        f"({', '.join(sorted(gated_now))})")
            return why
        if not narrowed:
            # SAY WHETHER THE BREAKER WAS EVEN IN THE ROOM. This branch is reached whenever the
            # employee's own queue held nothing claimable -- which is usually just an empty queue --
            # and it hardcoded "once the circuit breaker's holds are subtracted" whether or not any
            # subject was gated. With 57 gates on the live estate the phrase was usually true by
            # accident, and with none gated it asserted a hold nobody made. MEASURED 2026-11-24 by
            # the autonomy-pack reviewer, then reproduced synthetically: an employee with no claimable
            # work and an estate with ZERO gates was told no ready stage was free "once the circuit
            # breaker's holds are subtracted". An unactionable cause for an actionable emptiness sends
            # the operator to the breaker to fix something the breaker did not do.
            # AND DO NOT NAME THE BREAKER WHEN IT HOLDS NOTHING. A sentence that says
            # "nothing is breaker-held right now" still tells the reader to go look at the breaker.
            # The empty queue is the whole finding; say only that.
            return (f"{why}; no ready {stage or 'requested'} stage is free for this employee")
        return why

    def _refusal_reason(self, emp: dict, employee_id: str, stage: str | None = None) -> str:
        """WHY a dispatch found nothing -- in words, naming the cause.

        Four different refusals used to print one line, and the reader could not tell a
        department starved of BUDGET from one starved of WORK -- which need opposite
        responses. Measured 2026-11-12: `oss-growth` was over its daily cap and could claim
        nothing, and the instance said `nothing to do for emp_...`, the same line it prints
        when there is genuinely no work.

        The causes are already computed a few lines above every claim, so naming them costs
        one function and one line per cause.

        `stage` IS WHAT MAKES THE BREAKER QUESTION DECIDABLE. Without it this arm asked
        `_gated_modes` -- "does a gate exist anywhere" -- and inverted the answer: `if backed and
        not modes` appended the LADDER sentence only when NO gate existed, and appended NOTHING
        when one did, so a body a gate was holding was told "no claimable work". MEASURED
        2026-11-25: three guards that predate `c82f2c2` were red on the pristine tree for exactly
        this -- `test_a_breaker_gate_is_named_in_the_refusal`, `test_the_mode_is_named_not_just_the_word`,
        `test_unlimited_leaves_the_refusal_naming_the_mode` -- each got "no claimable work" where a
        gate with a mode was holding the work. `c82f2c2` moved the naming into `_refusal_sentence`
        and left the guards of the old contract red.
        """
        why = []
        if emp["dept_id"] in set(self.over_budget()):
            cap = self.budget(emp["dept"])
            use = self.budget_usage(emp["dept_id"])
            attempts = cap.get("max_runs_per_dept_per_day") or 0
            results = cap.get("max_results_per_dept_per_day") or attempts
            # NAME THE NUMBER THAT REFUSED. A refusal that says "over its daily run cap (3 of
            # 3)" when the 3 were three crashes and no work was delivered is a sentence that
            # points at the wrong lever: the operator would raise the cap, and the right move
            # was to fix the crash.
            if results and use["results_last_24h"] >= results:
                why.append(f"{emp['dept']} has delivered its allowance for the day "
                           f"({use['results_last_24h']} of {results} results)")
            if attempts and use["runs_last_24h"] >= attempts:
                why.append(f"{emp['dept']} has used its daily attempt ceiling "
                           f"({use['runs_last_24h']} of {attempts} runs started)")
        if emp["dept_id"] in set(self.smoke_blocked()):
            why.append(f"{emp['dept']}'s smoke checks are failing")
        backed = set(self.backed_off())
        # THE GATE IS NAMED HERE, WITH ITS MODE, AND ONLY WHEN IT HELD THIS BODY. The arm used to
        # read `if backed and not self._gated_modes(backed)`, which is the LADDER's condition: it
        # fired only when no gate existed at all, so the commonest refusal on a gated estate --
        # a body whose only work is gated -- got the fallback sentence and named no cause. The
        # decision is `_gate_holding_this_body`'s, the same one `_refusal_sentence` uses, so the
        # two arms cannot disagree; this one needs the stage to ask it, which is why the parameter
        # exists. MEASURED 2026-11-25: 'no claimable work' where the gate held `template:tpl_x` at
        # `execute` with mode `efficacy`.
        held = self._gate_holding_this_body(employee_id, stage, backed)
        if held:
            why.append("the only work it could claim is held by the circuit breaker "
                       f"({', '.join(sorted(held))})")
        elif backed and self.work.breaker is None:
            # AND ONLY WHEN THE LADDER IS THE SOURCE. With the breaker armed `backed_off()` returns
            # `gated_task_ids` and the ladder is never consulted, so a non-empty `backed` whose
            # gates are not this body's cause means "the gates hold work, none of it yours" --
            # calling that "backing off after repeated failures" names a mechanism that did not run.
            why.append("the work it could claim is backing off after repeated failures")
        if not why:
            running = self.wconn.execute(
                "SELECT count(*) FROM runs WHERE employee_id=? AND status='running'",
                (employee_id,)).fetchone()[0]
            if running >= (emp["max_concurrency"] or 1):
                why.append(f"it already has {running} run(s) in flight "
                           f"(max {emp['max_concurrency']})")
        return "; ".join(why) or "no claimable work"

    def allocate_dispatch_batch(self, items: list[dict], max_slots: int) -> list[dict]:
        """Select up to `max_slots` candidates respecting 60/25/15 anti-starvation lane quotas.

        Active only when `[control_plane] enabled = true` and `immune.allocate_slots` is bound;
        otherwise returns `items[:max_slots]` unchanged (legacy FIFO/priority order).
        """
        from holon.core import runtime_hooks
        from holon.execution import plane_bridge as _pb
        slots = max(0, int(max_slots))
        if slots == 0 or not items:
            return []
        alloc_fn = runtime_hooks.get("immune.allocate_slots")
        if not _pb.is_control_plane_enabled(self.config) or alloc_fn is None:
            return list(items[:slots])
        buckets: dict[str, list[dict]] = {"operational": [], "immune": [], "evolution": []}
        for item in items:
            lane = _pb.classify_dispatch_lane(item.get("task_class"), str(item.get("title") or ""))
            buckets[lane].append(item)
        demand = {lane: len(rows) for lane, rows in buckets.items()}
        imm_cfg = dict(self.config.get("immune") or {})
        quotas = alloc_fn(slots, demand, config=imm_cfg)
        selected: list[dict] = []
        for lane in ("operational", "evolution", "immune"):
            selected.extend(buckets[lane][: int(quotas.get(lane, 0))])
        return selected

    def dispatch(self, employee_id: str, stage: str | None = None, task_id: str | None = None,
                 dispatch_id: str | None = None) -> dict | None:
        emp = self.org.employee(employee_id)
        # The ledger's promise is "the outcome of every dispatch is a ROW". The background path
        # honours it -- `_spawn_dispatch` calls `begin_dispatch` and hands the id to the child
        # that fills in the outcome -- but the FOREGROUND path called `dispatch()` with no id,
        # and `record_dispatch(None, ...)` returns at its first line: **no row at all**, not even
        # a refusal. So `holon tick --foreground` -- the path a person runs by hand when the
        # instance is stuck, and the path every test takes -- left `holon dispatches` empty, the
        # doctor's `dispatch.dead` check with nothing to see, and the AOS liveness check with no
        # `last_run`, exactly when a person asked "what are the agents doing?" by hand. The row is
        # created here, so the ledger's completeness stops depending on which path the tick took.
        if not dispatch_id:
            dispatch_id = self.begin_dispatch(None, employee_id, stage)
        try:
            return self._dispatch(emp, employee_id, stage, task_id, dispatch_id)
        except TransitionError as e:
            # A REFUSAL IS NOT A CRASH. `claim` raises TransitionError for a role the employee
            # does not hold (and for gates it enforces) — the dispatch was refused before any
            # body ran, and recording it "crashed" makes `dispatch.crashed` count refusals as
            # deaths. Found by the Sprint-5 first-live-run: a role-mismatched dispatch read
            # `crashed` in the ledger.
            self.record_dispatch(dispatch_id, "refused", f"{type(e).__name__}: {e}")
            raise
        except Exception as e:
            # A dispatch that DIES is a row whose outcome says so, whatever path it took: the
            # heartbeat's own crash handler writes it for the background path, and this is the
            # same promise for the foreground one.
            self.record_dispatch(dispatch_id, "crashed", f"{type(e).__name__}: {e}")
            raise

    def _rearm_backed_off_wakes(self) -> None:
        """A backed-off wake re-arms the moment work it could claim exists.

        `wake_cadence` backs a refused wake off to save the polling, and `take_due` then
        skips its windows — but the skip is blind to the world changing: a dependency
        finishing, a stage receiving `ready` work, a gate lifting all make the wake useful
        again hours before `backoff_max` would have let it look. Each tick asks the cheap
        question — does this body have claimable work RIGHT NOW (gates and back-offs
        subtracted, exactly what a dispatch would see) — and the first yes restores the
        authored cron and makes the schedule due, so the wake fires on this tick instead of
        sleeping out its skip. Bounded: only schedules already carrying `backoff`, at most
        100 per tick, and every probe is the same `_claimable_for` the dispatch itself uses.
        """
        try:
            rows = self.schedules.backed_off_wakes()
        except Exception:
            return
        if not rows:
            return
        try:
            backed = set(self.backed_off())
        except Exception:
            backed = set()
        for s in rows[:100]:
            try:
                # A body that cannot claim at all (paused, retired, no stage) would fire into
                # the same refusal the backoff was earned on — re-arming it is churn, not help.
                try:
                    self.claimant(s["employee_id"])
                except TransitionError:
                    continue
                if self._claimable_for(s["employee_id"], s.get("stage"), backed):
                    self.schedules.rearm(s["id"])
            except Exception:
                continue                      # one bad row must not stall the re-arm scan

    def wake_cadence(self, schedule_id: str | None, dispatched: bool) -> None:
        """A wake that found nothing polls less often; one that claimed work earns its cadence back.

        `schedules.backoff` (migration 0045) already makes `take_due` skip windows, and the
        efficiency audit earns it for recurring zero-delta firings. A refused WAKE earns it the
        same way: measured live, 84 `*/15`-cron wakes produced ~8k refused dispatch rows a day
        polling seats that were empty, busy or breaker-held — every one a `skipped:` event and
        a ledger row for an answer that was already known. A refusal is not a failure (the wake
        ran and answered), so `failure_streak` is untouched; only the cadence relaxes, by
        `[efficiency] wake_backoff_step` windows per refusal up to `wake_backoff_max`, and the
        first dispatch that claims work restores the authored cron. `wake_backoff_step: 0`
        freezes the lever, the same contract `backoff_step` carries for the audit.
        """
        if not schedule_id:
            return
        try:
            cur = int(self.schedules.get(schedule_id).get("backoff") or 0)
        except Exception:
            return                      # a schedule row that vanished mid-tick is not this arm's problem
        if dispatched:
            new = 0
        else:
            cfg = self.config.get("efficiency") or {}
            step = max(0, int(cfg.get("wake_backoff_step", 1) or 0))
            cap = max(0, int(cfg.get("wake_backoff_max", 12) or 0))
            new = min(cap, cur + step) if step else cur
        if new == cur:
            return                      # at the cap (or already restored): set_backoff would write nothing
        self.schedules.set_backoff(
            schedule_id, new,
            reason=("a wake claimed work; cadence restored" if dispatched else
                    f"wake refused; cadence backed off to every {new + 1} window(s)"))

    def _dispatch(self, emp: dict, employee_id: str, stage: str | None, task_id: str | None,
                  dispatch_id: str) -> dict | None:
        # A WAKE honours the BACKOFF. Measured 2026-11-12: the backoff gated the script lane
        # (this file's tick) and a board view, but NOT the wake path — so a body woken every
        # fifteen minutes re-claimed the same failing task immediately, and one task carried
        # FIFTEEN runs while the schedule looked healthy. A stage whose runs keep failing waits
        # 10 minutes, then 20, then 40; a wake that ignores that wait is not a wake, it is a
        # retry loop with a clock on it.
        if task_id is None:
            backed = set(self.backed_off())
            if backed and not self._claimable_for(employee_id, stage, backed):
                # THE SAME TWO HELPERS THE CLAIM ARM USES, IN THE SAME ORDER. This arm built its own
                # sentence from `_gated_modes` alone, so it named the breaker whenever ANY subject
                # anywhere was gated -- MEASURED LIVE 2026-11-24, 5,335 refusals told a body woken
                # for a GATED subject to "wait longer", and the mirror error survived here after the
                # claim arm was fixed: a gate on another body's work was named as this body's cause.
                # `_refusal_reason` then `_refusal_sentence` is one decision with one narrow
                # question, and both arms now call it. Two paths, one sentence: the shape that has
                # produced most of this ledger's defects.
                why = self._refusal_reason(emp, employee_id, stage)
                why = self._refusal_sentence(emp, employee_id, stage, why)
                self.record_dispatch(dispatch_id, "refused", why)
                return {"stage": stage, "dispatched": False, "why": why}
        # checked inside the claim's transaction: two wakes due in one tick must not both start
        claimed = self.claim(stage, employee_id, emp["driver"], task_id, max_running=emp["max_concurrency"])
        if claimed is None:
            # A REFUSAL IS A REFUSAL, not a silence. `None` reads as "the dispatch did not
            # happen", which is the same as "the dispatch found nothing" -- and neither of
            # them is what happened.
            why = self._refusal_reason(emp, employee_id, stage)
            # NAME THE RIGHT CAUSE -- in one helper, so the rule is testable without arranging a
            # whole tick. See `_refusal_sentence`.
            why = self._refusal_sentence(emp, employee_id, stage, why)
            self.record_dispatch(dispatch_id, "refused", why)
            return {"stage": stage, "dispatched": False, "why": why}
        # The outcome is recorded BEFORE the body runs: a dispatch that dies inside the harness
        # still has a row saying it claimed work, so the doctor can tell "it never started" from
        # "it started and the body took it down".
        self.record_dispatch(dispatch_id, "dispatched", None, claimed.run["id"])
        return self.run_driver(claimed, emp["driver"])

    def tick(self, foreground: bool = False) -> dict:
        """Idempotent heartbeat; call it from any timer (systemd, cron, a harness scheduler).

        Serialized across processes. CONTRACT.md §5 names two invokers (the systemd timer and a
        gateway's clock organ) and the liveness stamp is explicitly best-effort, so
        two overlapping ticks could both sweep leases and fire schedules — duplicate side
        effects on a live instance, exactly what the single-writer rule exists to prevent. A
        tick that finds the lock held returns `{"busy": True}` without raising: the next timer
        fires in two minutes and a skipped tick is normal, not an error. A home that cannot
        create the lock file (read-only) still ticks — best-effort by contract, like the
        stamp itself.
        """
        import fcntl
        lock_path = self.home.root / ".tick.lock"
        try:
            lock_fd = os.open(lock_path, os.O_RDWR | os.O_CREAT, 0o600)
        except OSError:
            lock_fd = None
        if lock_fd is not None:
            try:
                fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                os.close(lock_fd)
                # THE LOCK IS BUSY. `flock` already releases on process death, so a busy lock is a
                # LIVE holder -- either a tick in flight (normal) or a HUNG one (the failure mode
                # nothing surfaced). Read the holder's pid + start time and, if it has held the lock
                # past `[healing] tick_lock_ttl_s`, open a `tick.lock_hung` incident instead of
                # silently returning `{"busy": True}` forever.
                self._tick_lock_busy(lock_path)
                return {"busy": True, "swept": [], "orphaned": 0, "triggered": 0, "fired": [],
                        "notified": 0, "delivered": 0, "salvaged": 0, "trigger_failures": []}
            # ACQUIRED: record who holds the lock and since when, so the next tick that finds it busy
            # can tell a wedged holder from one in flight. Best-effort: a lock that cannot be stamped
            # still serialises (the flock is the lock); the stamp is only for the hung-holder alarm.
            try:
                os.ftruncate(lock_fd, 0)
                os.write(lock_fd, json.dumps({"pid": os.getpid(), "since": now()}).encode("utf-8"))
                os.fsync(lock_fd)
            except OSError:
                pass
        try:
            # TRUTHFUL HEARTBEAT (observability phase 1): `started` is recorded before the sweep
            # and `completed_ok` only after it returns — a tick that raises leaves the completion
            # stamp frozen, which is exactly the half-dead shape `.clock/last_tick` alone could
            # not express (the supervisor used to stamp it BEFORE the sweep ran).
            tick_state.mark_started(self.home)
            _t0 = time.monotonic()
            # ARM THE PER-TICK EXEC MEMO for exactly the `_tick_locked` window: the guard,
            # invariant and class-check loops re-run the same [checks.class] probes, and one
            # memoised answer per probe per tick is what takes ~59 s off every heartbeat.
            # Disarmed in `finally` so nothing outside the tick ever reads a stale probe.
            self._exec_memo = {}
            self._exec_memo_active = True
            self._doctor_check_ms = None
            try:
                try:
                    out = self._tick_locked(foreground)
                except Exception as e:
                    tick_state.mark_failed(self.home, e)
                    raise
            finally:
                self._exec_memo_active = False
                self._exec_memo = None
            tick_state.mark_completed(self.home, getattr(self, "_tick_phases", None),
                                      (time.monotonic() - _t0) * 1000.0,
                                      loops=getattr(self, "_trigger_ms", None),
                                      doctor=getattr(self, "_doctor_check_ms", None))
            return out
        finally:
            if lock_fd is not None:
                try:
                    fcntl.flock(lock_fd, fcntl.LOCK_UN)
                except OSError:
                    pass
                os.close(lock_fd)

    def tick_report(self) -> dict:
        """The last tick's phase + per-loop timings for `runtime.jsonl`'s `tick` record.

        `loops_ms` used to collapse all ~25 `triggers()` loops into one number, so a
        500-900 s tick was unattributable after the fact. The supervisor merges this
        into its `tick` emit via `tick_extras`; `observe tick` reads the same numbers
        back out of `tick_state.json`'s `loops`.
        """
        phases = getattr(self, "_tick_phases", None) or {}
        loops = getattr(self, "_trigger_ms", None) or {}
        slow = sorted(loops.items(), key=lambda kv: -(kv[1] or 0.0))[:10]
        doc = getattr(self, "_doctor_check_ms", None) or {}
        doc_slow = sorted(doc.items(), key=lambda kv: -(kv[1] or 0.0))[:10]
        return {"phases": {k: round(float(v), 1) for k, v in phases.items()},
                "loops": {k: round(float(v), 1) for k, v in slow},
                "loops_total": len(loops),
                "doctor_checks": {k: round(float(v), 1) for k, v in doc_slow}}

    def _tick_lock_busy(self, lock_path: Path) -> None:
        """A tick found `.tick.lock` held: alarm if the live holder has held it past the TTL.

        `flock` auto-releases on process death, so the holder is alive; the real failure is a tick
        that is running but WEDGED. The holder writes `{"pid", "since"}` into the lock file while it
        holds it; if `now - since` exceeds `[healing] tick_lock_ttl_s` this opens a `tick.lock_hung`
        incident (deduped by `_incident`) rather than returning busy on every tick forever. A lock
        with no readable stamp (a holder that predates stamping, or a foreign writer) is left alone:
        an unstamped lock is not proof of a hang. 0 TTL disables the alarm.
        """
        ttl = int((self.config.get("healing") or {}).get("tick_lock_ttl_s", 900) or 0)
        if ttl <= 0:
            return
        try:
            raw = lock_path.read_text(encoding="utf-8", errors="replace")
            info = json.loads(raw)
            since = info["since"]
            pid = info.get("pid")
        except (OSError, ValueError, KeyError, TypeError):
            return
        try:
            held = datetime.now(timezone.utc) - datetime.fromisoformat(
                str(since).replace("Z", "+00:00"))
        except ValueError:
            return
        if held < timedelta(seconds=ttl):
            return
        self._incident(
            "Incident: the tick lock is hung",
            f"`holon tick` found `.tick.lock` held by pid {pid} for {int(held.total_seconds())}s "
            f"(ttl {ttl}s): the holder is alive but WEDGED, so no tick has completed and due work "
            f"never fires. This is the live-holder case `flock` cannot catch (it releases on death). "
            f"Inspect the holder (`ps -p {pid}`), stop it, and let the next tick take the lock; done "
            f"when `holon tick` runs and this incident's check is clean.")

    def _tick_locked(self, foreground: bool = False) -> dict:
        # The body, under the lock. `_tick_locked` exists so `tick` reads as one policy (lock,
        # run, release) and the heartbeat's work stays a plain method the tests call directly.
        # Per-phase milliseconds accumulate into `self._tick_phases` for `tick_state` (a fresh
        # dict per call, so a direct `_tick_locked` caller still gets honest numbers). `_mark`
        # closes the segment that just ran under its name — the phases are measured boundaries,
        # not nested scopes, so a fault-isolated block cannot silently borrow the next phase's
        # clock.
        phases: dict[str, float] = {}
        self._tick_phases = phases
        # The detached-spawn semaphore is per-tick: `_spawn` refuses past
        # `[supervisor] detached_spawn_cap` and the count resets with each locked tick.
        self._detached_spawned = 0
        _seg = [time.monotonic()]

        def _mark(name: str) -> None:
            t = time.monotonic()
            phases[name] = phases.get(name, 0.0) + (t - _seg[0]) * 1000.0
            _seg[0] = t
            # The external watcher's progress signal: each boundary restamps `phase_at`, so a
            # slow tick (boundaries advancing) separates from a dead one (frozen) without the
            # watcher needing to understand the phases. Best-effort inside tick_state too.
            tick_state.mark_phase(self.home, name)

        salvaged = self._salvage()
        # The adopted estate, observed on the same heartbeat that observes everything else. It had no
        # automatic caller at all — `reconcile` was a manual command — so every adopted row went stale
        # an hour after anyone last ran it and the doctor's `automation.unseen` fired on every tick.
        # Best-effort by contract: a probe that cannot run must not take the heartbeat with it.
        try:
            from holon.execution import automations
            automations.reconcile_if_due(self)
        except Exception:
            pass
        # THE QUALITY DOSSIER, ON THE SAME HEARTBEAT -- the third mechanism this session found with
        # no automatic caller. `dossier.build` is tested, `Lifecycle.set_dossier` is written, and the
        # only caller was `holon lifecycle dossier`, once per automation, by hand. Measured live
        # 2026-11-23: **0 of 125 automations had one.** Objective 2's whole point is that the
        # load-bearing parts of a dossier are what the automation actually WROTE, measured rather
        # than declared -- and a dossier nobody generates measures nothing.
        #
        # Bounded: a few per tick, so a 125-row estate is covered over minutes rather than in one
        # long stall, and `last_tick`'s liveness stamp is never the thing that pays for it.
        try:
            # `refresh_probed=True`: the sweep visits attached-but-UNPROVED rows as well, so a
            # dossier that could not be proved when it was attached is re-read once the automation's
            # own runs have supplied the evidence. Measured live 2026-11-23: 125 dossiers, 0 proved,
            # 0 in production -- the gate was right and the estate was stuck, because the only
            # producer of `probed=1` was a CLI command nothing calls. A flag written once and never
            # revisited is a fact that decays in place.
            self._sweep_dossiers(limit=int(self.config["healing"].get("dossier_per_tick") or 2),
                                 refresh_probed=True)
        except Exception:
            pass
        # THE FAILURE-CLASS SWEEP, ON THE SAME HEARTBEAT. `classify_failures` fills the class on
        # runs that ended before the rule existed, and it had NO CALLER ANYWHERE outside its tests
        # -- so 336 runs on the live estate stayed in the unexplained bucket, the window reported
        # them as silent failures, and the fix was already written and tested and never ran.
        # This is `reconcile_if_due`'s precedent exactly: a documented mechanism with no reader.
        #
        # Best-effort by contract: a sweep that cannot finish must not take the heartbeat with it.
        #
        # AND A CADENCE, NOT A PER-TICK RUN. The sweep reads every candidate run's log -- a file
        # read inside the write transaction -- so its cost is the candidate population, and that
        # population is a function of the classifier's COVERAGE rather than of the estate's size:
        # measured 2026-11-25, 24 candidates on an instance with 969 failures, because 977 of 1,001
        # runs are already named. Should coverage regress, the population grows with it, and a
        # 600-candidate scratch instance measured 19.2 s of identical work with the write lock held
        # -- which starves every CLI invocation that needs the same file. The `evidence` term keeps
        # the fixed point from re-reading settled rows, but nothing bounds the UNSETTLED ones, so
        # the cadence is what does. 30 minutes matches `doctor_every_min` and `lint_every_min`, and
        # 0 = off (the ledger stays readable with `holon run show`).
        every = int(self.config["cadence"].get("failure_sweep_every_min", 30) or 0)
        last = self._setting("failure_sweep_ts")
        if every and not (last and last > (datetime.now(timezone.utc)
                                           - timedelta(minutes=every)).strftime(
                                               "%Y-%m-%dT%H:%M:%S.%fZ")):
            with write_txn(self.wconn):
                self.wconn.execute("INSERT OR REPLACE INTO settings VALUES ('failure_sweep_ts', ?)",
                                   (now(),))
            # Best-effort by contract: a sweep that cannot finish must not take the heartbeat with it.
            try:
                self.work.classify_failures()
            except Exception:
                pass
        # THE DREAM PASS, ON THE SAME HEARTBEAT -- the fourth mechanism this session found with no
        # automatic caller. `[dream] enabled` was documented as "the only key that decides whether
        # the LOOP runs it at all", and no loop ran it: `Dream.run` was reachable only from
        # `holon dream run`, by hand. The leased engine, the lease-reclaim sweep and the mutation
        # gates were all built, tested and never fired on their own.
        #
        # Off by default, and the default holds: a pass that wrote to memory unattended is exactly
        # what `auto_commit` exists to gate, and the heartbeat imports the working tree. `reclaim_stale`
        # runs whenever the dream is enabled at all, because a lease nobody clears is a row stuck in
        # `running` forever whether or not the pass is on.
        dream_report = None
        try:
            dream_report = self._dream_if_due()
        except Exception:
            pass
        # N-1: THE PRE-CHAIN HOUSEKEEPING IS FAULT-ISOLATED, like the `triggers()` chain below.
        # `sweep_leases`, `breaker.revert_stale_probes` and `sweep_orphans` run BEFORE the chain,
        # and until 2026-11-23 they were unguarded: a single raising row -- measured live, a stale
        # `automation_gates` CHECK that made `revert_stale_probes` raise `IntegrityError` -- aborted
        # the WHOLE tick. Lease reclamation, dispatch, due-schedule firing, retros, the backup and
        # the liveness stamp all stopped for two days, and `holon-tick.service` crash-looped. The
        # steps the chain never reached took the engine down with them. Each housekeeping step now
        # gets the chain's own boundary: contained, recorded in `degraded` (never a silent `pass`,
        # which is the dead-letter self-heal Hydrogen's audit named), and opened as an incident --
        # but the tick still sweeps, dispatches, fires schedules, and stamps liveness.
        _mark("salvage_ms")
        degraded: list[dict] = []
        # Phase 21: housekeeping crashes are immune incidents under
        # `source="housekeeping"`, and the hash each failure WOULD carry joins
        # `_housekeep_seen` BEFORE `_incident` runs — the same seen-before-write
        # contract `_doctor` keeps, so the reconcile after the chain can tell a
        # step that failed this tick from one that ran clean (and closes the
        # clean one's prior crash row, e.g. `budget_reconcile`'s).
        from holon.execution import plane_bridge as _pb
        _cp_enabled = _pb.is_control_plane_enabled(self.config)
        _housekeep_seen: set[str] = set()

        def _housekeep(name: str, fn):
            title = f"Incident: the {name} housekeeping step failed"
            try:
                return fn()
            except Exception as e:  # one bad housekeeping step must not end the heartbeat
                degraded.append({"step": name, "error": f"{type(e).__name__}: {e}"})
                intent = (f"`{name}` raised {type(e).__name__}: {e}\n\nEvery later step in "
                          f"the tick still ran -- the heartbeat is fault-isolated -- but this "
                          f"one did nothing this tick. The traceback is in the journal for the "
                          f"heartbeat unit.")
                try:
                    if _cp_enabled:
                        h = _pb.kernel_incident_hash(
                            self._immune_repo(title, "housekeeping"), title, intent)
                        if h:
                            _housekeep_seen.add(h)
                    self._incident(title, intent, source="housekeeping")
                except Exception:               # an incident path that fails is not worth dying for
                    pass
                return None

        swept = _housekeep("sweep_leases", self.work.sweep_leases) or []
        # A swept run never reached the submit path, so the only telemetry it can still give is
        # the file its harness managed to write before dying: `<run>/usage.json`. Recover it here,
        # where `self.home` and `isolation.read_agent_file` exist -- coalesce means a value the
        # driver already recorded is never overwritten.
        if swept:
            _housekeep("swept_usage", lambda: self._record_swept_usage(swept))
        # The routine right after the one that ends runs: a reservation whose run is
        # gone is the same kind of orphan, and the same sweep window is the right one.
        _housekeep("budget_reconcile", self._reconcile_budget_orphans)
        _housekeep("worktree_cleanup", self._cleanup_stale_worktrees)
        # A PROBE THAT NEVER RAN MUST GO BACK TO `gated`, or a release silently becomes a free pass:
        # `release` moves a subject to `probing` so it gets ONE run, and if that run never happens
        # the subject would sit ungated forever. The heartbeat is the only thing that runs often
        # enough to notice.
        if self.work.breaker is not None:
            _housekeep("revert_stale_probes", self.work.breaker.revert_stale_probes)
            # An UNBOUND gate (check_id NULL -- the class was never bound in `[breaker]
            # class_checks`) can never re-arm on a check, so without this sweep it waited on a
            # per-subject Chair release forever. The sweep grants each one a bounded budget of
            # automatic probes; the probe is the test, and a subject that fails every probe stays
            # gated. Config: `[breaker] unbound_probe_{after_s,max,batch}`.
            _bcfg = self.config.get("breaker", {}) or {}
            _housekeep("auto_probe_unbound", lambda: self.work.breaker.auto_probe_unbound(
                after_s=int(_bcfg.get("unbound_probe_after_s", 900) or 0),
                max_probes=int(_bcfg.get("unbound_probe_max", 3) or 0),
                batch=int(_bcfg.get("unbound_probe_batch", 10) or 0)))
        # BEFORE anything claims: a stage whose work is already closed can never land, and a
        # board that offers it wastes a dispatch and a body's run. Measured live 2026-11-14:
        # 883 of 2,106 ready stages were orphaned this way.
        orphaned = _housekeep("sweep_orphans", self.work.sweep_orphans) or []
        # IG-3: CLOSE THE DISPATCHES THAT DIED BEFORE THEY CLAIMED. A child killed on the way to
        # `claim` (OOM, SIGKILL, a crash in the interpreter) leaves a `finished_at IS NULL` row
        # forever; the reaper closes each as `crashed` through the same path a death-report uses, so
        # the dead count stops growing and the breaker sees it. Fault-isolated like every housekeeping
        # step: a reap that raises is named in `degraded`, never takes the tick with it.
        _housekeep("reap_dead_dispatches", self._reap_dead_dispatches)
        # WAVE 1: DB MAINTENANCE ON THE HEARTBEAT. Flush this process's lock-contention counters to
        # `settings` (the doctor's `db.lock_contention` reads them) and, every
        # `[db] wal_checkpoint_every_min`, checkpoint the WAL back into the main database so the
        # `-wal` file stays bounded. Fault-isolated like every housekeeping step.
        _housekeep("db_maintenance", self._db_maintenance)
        # Every housekeeping step has now had its say: a step that ran clean
        # resolves its own prior crash incident (`check_passed`), a step that
        # failed keeps its row. Reached only after the whole chain ran, so
        # `sweep_complete` is honestly True.
        self._reconcile_immune("housekeeping", _housekeep_seen)
        _mark("housekeep_ms")
        triggered = self.triggers(swept)
        notified = self.notify()
        delivered = self._deliver()
        _mark("loops_ms")
        # The doctor loop's own slice of `loops_ms`, when `triggers()` measured it — the phase
        # split a `doctor_ms` reader wants without a second timing pass.
        _doc_ms = (getattr(self, "_trigger_ms", None) or {}).get("doctor")
        if _doc_ms is not None:
            phases["doctor_ms"] = phases.get("doctor_ms", 0.0) + _doc_ms
        fired = []
        # Read ONCE, here, so both the schedule loop and the script sweep below honour the same
        # number. Recomputing it per loop is how a bound came to apply to one lane and not the
        # other -- and a bound that binds one lane is a bound an operator cannot reason about.
        spawn_cap = self.script_spawn_cap()
        spawned = 0
        _mark("dispatch_ms")
        # SUB-PHASES OF dispatch_ms (hardening wave B): the section between the two
        # `dispatch_ms` marks is one number covering rearm + the schedule loop + the
        # post-execute sweep + the script sweep — ~53-58 s live with no attribution.
        # `_submark` keeps its OWN clock so the parent `dispatch_ms` total is untouched:
        # the subs partition the section for `observe tick`, they do not steal from it.
        _sub = [time.monotonic()]

        def _submark(name: str) -> None:
            t = time.monotonic()
            phases[name] = phases.get(name, 0.0) + (t - _sub[0]) * 1000.0
            _sub[0] = t

        self._rearm_backed_off_wakes()
        _submark("dispatch_rearm_ms")
        for s in self.schedules.take_due():
            # THE SPAWN CEILING IS READ ONCE, FROM THE SHARED READER. A bound the tick recomputes
            # is a bound that can disagree with what the reader reports -- and the first version of
            # this feature had exactly that: a tested `script_spawn_cap()` the tick ignored, so the
            # cap was 8 on paper and unbounded in fact.
            retired_refs = set(self._retired_automations())
            # A RETIRED OR PROPOSED AUTOMATION DOES NOT FIRE, and the tick SAYS so. `retired` is
            # the state whose only behaviour is not running; a `proposed` one is declared and
            # untested, waiting on the Chair's flip. Silently skipping either reads as "nothing was
            # due", which is the same silence the rest of this record exists to remove.
            if s["id"] in retired_refs:
                # NAME THE STATE rather than guessing. "Retired" and "proposed" are different
                # facts with different remedies -- one is withdrawn, the other is waiting on the
                # Chair's flip -- and a report that calls both "retired" sends an operator looking
                # for a withdrawal that never happened.
                st = "retired"
                for kind in vocab.AUTOMATION_KINDS:
                    try:
                        got = self.lifecycle.state_of(kind, s["id"])
                    except Exception:
                        got = None
                    if got:
                        st = got
                        break
                fired.append({"schedule": s["id"], st: True})
                self.schedules.record_outcome(s["id"], True)
                continue
            # A GATED SCHEDULE DOES NOT FIRE. The breaker stops a subject by subject; a schedule
            # whose operation is gated must not be dispatched again on the next tick.
            if self.schedule_gated(s["id"]):
                fired.append({"schedule": s["id"], "gated": True})
                self.schedules.record_outcome(s["id"], True)
                continue
            if s["kind"] == "recurring":
                # THE RECURRING BRANCH IS GUARDED LIKE THE WAKE BRANCH, and it was the only one
                # that was not. `_fire_recurring` resolves a plan and its parent work through
                # `work.get`, which raises `NotFound` on a missing row — so one malformed schedule
                # row aborted `tick()` for EVERY later schedule, and `take_due` had already
                # advanced their `next_run_at` in its own transaction, so those windows were gone
                # with no row saying so. Measured while red-teaming this design: the wake branch
                # has had this guard since the dispatch ledger, and the branch above it never did.
                if spawn_cap and spawned >= spawn_cap:
                    # The window stays DUE: `take_due` advanced it, and a cap that consumed the
                    # window would silently drop the firing rather than defer it.
                    fired.append({"schedule": s["id"], "deferred": "script spawn cap"})
                    continue
                try:
                    out = self._fire_recurring(s)
                    spawned += 1
                    # MISSED_POLICY (migration 0049): `take_due` counted the windows this
                    # firing slept through; 'coalesce_one' makes THIS firing the single
                    # catch-up for all of them, so the report says so rather than reading
                    # as an ordinary on-time fire.
                    if s.get("missed_windows"):
                        out["missed_windows"] = s["missed_windows"]
                        if (s.get("missed_policy") or "skip") == "coalesce_one" \
                                and out.get("recurring_work"):
                            out["coalesced_catch_up"] = s["missed_windows"]
                    fired.append(out)
                except Exception as e:  # one bad row must not end the organization's heartbeat
                    self.schedules.record_outcome(s["id"], False)
                    fired.append({"schedule": s["id"], "error": str(e)})
                continue
            if foreground:
                # A WAKE WHOSE EMPLOYEE CANNOT CLAIM IS SKIPPED, NOT CRASHED INTO. The wake path
                # called `dispatch` with no check at all, and `claim` raises `TransitionError` for
                # an employee who cannot claim -- so every wake for a paused or retired employee
                # ended as a CRASHED dispatch. MEASURED LIVE 2026-11-24: **27 enabled schedules**
                # pointed at employees who could not claim, two of them on a 15-minute cron, so the
                # estate was manufacturing a crash every fifteen minutes and `dispatch.crashed` was
                # an error on the doctor's board.
                #
                # AND THE CHECK ASKS THE CLAIM RATHER THAN RESTATING IT. The first version wrote
                # `status != 'active'` here, which is a SECOND list of who may claim: `claimant` --
                # the one gate that raises -- has accepted `('active','probation')` since P1.5, so
                # the arm skipped 25 probation employees whose wakes would have run. A probation head
                # is an ELIGIBLE APPROVER (`resolve_approver` admits probation) whose approvals could
                # therefore never be dispatched: the row was minted to a body the wake would not
                # wake, with no message and no reminder. Hydrogen's round-4 review named it the
                # probation split-brain. The 25 were also misdiagnosed: `Kernel.claim` raises "has
                # no role that performs the '<stage>' stage" for a role mismatch, which is a
                # different `TransitionError` than a status refusal.
                try:
                    self.claimant(s["employee_id"])
                    _cannot = None
                except TransitionError as e:
                    _cannot = str(e)
                if _cannot is not None:
                    _did = self.begin_dispatch(None, s["employee_id"], s["stage"])
                    self.record_dispatch(
                        _did, "refused",
                        f"{_cannot}; this employee cannot claim work, so the wake "
                        f"was skipped (set them active, or disable the schedule)")
                    # AND THE SKIP IS RECORDED WHERE `schedule.skipping` CAN SEE IT. A refusal row
                    # in `dispatches` is a fact about one firing; the doctor's rule counts `skipped:`
                    # EVENTS on the schedule. Without this line a wake refused every fifteen minutes
                    # for days is invisible to the one check that exists to notice -- measured
                    # 2026-11-24, 73 schedules refused 108 times each in 24 hours while the estate
                    # recorded 27 skipped events in total, and the doctor reported 5 rows.
                    self.work._event("schedule", s["id"], None, None,
                                     f"skipped: the wake for employee {s['employee_id']} was "
                                     f"refused ({_cannot})",
                                     actor="kernel")
                    self.schedules.record_outcome(s["id"], True)
                    self.wake_cadence(s["id"], False)
                    fired.append({"schedule": s["id"], "skipped": _cannot})
                    continue
                try:
                    res = self.dispatch(s["employee_id"], s["stage"])
                    # A REFUSAL IS NOT A DISPATCH, and the two are not the same kind of thing.
                    #
                    # The SCHEDULE'S outcome stays a success: the wake ran, and the dispatch
                    # answered. A refusal is a normal answer -- over its ceiling, backing off,
                    # smoke-blocked, at its concurrency cap -- and `failure_streak` is what
                    # opens an incident ("schedule X keeps failing"), so charging a budget
                    # pause to it would open an incident against a wake that did nothing
                    # wrong. A schedule that really failed is the CLI's except path, which
                    # records the failure.
                    self.schedules.record_outcome(s["id"], True)
                    # The TICK'S REPORT reads the field the dispatch set, not the shape of the
                    # return value: `bool(res)` read a refusal -- a dict, and a dict is
                    # truthy -- as "the dispatch happened", so the heartbeat's own record of
                    # what it did counted every refusal as work.
                    #
                    # The ABSENCE of the marker means a dispatch: a refusal says
                    # `dispatched: False` explicitly, and a dispatch returns the run's own
                    # dict, which has no such field. So the default is True.
                    out = {"schedule": s["id"], "dispatched": bool((res or {}).get("dispatched", True))}
                    if s.get("missed_windows"):
                        out["missed_windows"] = s["missed_windows"]
                    if not out["dispatched"]:
                        out["why"] = (res or {}).get("why")
                        # Same reason as the inactive-employee branch: a refusal the doctor cannot
                        # see is a stall the board reports as healthy. MEASURED 2026-11-24: the
                        # breaker alone accounted for 4811 of 6960 refusals in 24 hours, spread over
                        # 73 schedules at exactly 108 firings each -- every fifteen minutes, all day
                        # -- and not one of them reached `schedule.skipping`, because that rule
                        # counts `skipped:` events and only the clock-gap path wrote them.
                        self.work._event("schedule", s["id"], None, None,
                                         f"skipped: {(res or {}).get('why') or 'the dispatch was refused'}",
                                         actor="kernel")
                    # THE WAKE'S OWN ANSWER MOVES ITS CADENCE. A refusal means this seat was empty,
                    # busy or held -- polling it every window buys the same answer again -- so the
                    # schedule's `backoff` climbs (bounded by `[efficiency] wake_backoff_max`) and
                    # `take_due` skips windows until a dispatch claims work and restores it.
                    self.wake_cadence(s["id"], out["dispatched"])
                    fired.append(out)
                except Exception as e:  # one failing employee must not stop the organization's heartbeat
                    self.schedules.record_outcome(s["id"], False)
                    fired.append({"schedule": s["id"], "error": str(e)})
            else:
                if self._spawn_dispatch(s["employee_id"], s["stage"], s["id"]):
                    fired.append({"schedule": s["id"], "spawned": True})
                else:
                    fired.append({"schedule": s["id"], "deferred": "detached spawn cap"})
        _submark("dispatch_spawn_ms")
        for wid in self.held_checks():  # results an agent handed in itself, whose dispatcher did not finish them
            if foreground:
                fired.append({"post_execute": wid, **{k: v for k, v in self.post_execute(wid).items() if k != "work"}})
            else:
                if self._spawn([sys.executable, "-m", "holon", "--home", str(self.home.root), "post-execute", wid]):
                    fired.append({"post_execute": wid, "spawned": True})
                else:
                    fired.append({"post_execute": wid, "deferred": "detached spawn cap"})
        _submark("dispatch_classify_ms")
        # THE SCRIPT SWEEP HONOURS THE SPAWN BOUND, and the bound counts SCRIPT STAGES. This is
        # the sweep that spends them -- the recurring branch above can only reach a script stage
        # through a plan, and an instance that declares the bound must have it enforced where the
        # spawning actually happens.
        deferred_scripts = []
        script_rows = self.wconn.execute(
            "SELECT id, task_class, title FROM tasks WHERE status='ready' AND stage='execute' AND "
            "lane='script' ORDER BY priority, created_at"
        ).fetchall()
        backed = set(self.backed_off())
        ready_scripts = [
            {"id": r["id"], "task_class": r["task_class"], "title": r["title"]}
            for r in script_rows if r["id"] not in backed
        ]
        remaining_cap = max(0, spawn_cap - spawned) if spawn_cap else len(ready_scripts)
        chosen_scripts = self.allocate_dispatch_batch(ready_scripts, remaining_cap)
        chosen_ids = {item["id"] for item in chosen_scripts}
        deferred_scripts.extend(item["id"] for item in ready_scripts if item["id"] not in chosen_ids)
        for item in chosen_scripts:
            sid = item["id"]
            if spawn_cap and spawned >= spawn_cap:
                deferred_scripts.append(sid)
                continue
            if foreground:
                res = self.run_script(sid)
                # COUNT WHAT WAS CLAIMED, NOT WHAT WAS OFFERED. `run_script` returns None when the
                # department ceiling refuses the claim -- and incrementing on a refusal let the
                # bound run past its own number while reporting every refused stage as work.
                if res is None:
                    fired.append({"script": sid, "claimed": False})
                    continue
                spawned += 1
                fired.append({"script": sid, "work": (res or {}).get("work", {}).get("status")})
            else:
                if self._spawn([sys.executable, "-m", "holon", "--home", str(self.home.root), "run-script", sid]):
                    spawned += 1
                    fired.append({"script": sid, "spawned": True})
                else:
                    deferred_scripts.append(sid)
                    fired.append({"script": sid, "deferred": "detached spawn cap"})
        _submark("dispatch_spawn_ms")
        # The heartbeat's liveness stamp: the last successful tick's unix seconds, at
        # .clock/last_tick — the file the gateway's clock organ and the kernel's own
        # timer both write, and the doctor's heartbeat.stale check reads. Best-effort by
        # contract (organs.rs): a tick that cannot write it still did its work. Reached
        # ONLY on the success path: a raise above skips it, which is what makes the stamp
        # mean "completed ok" rather than "started".
        _mark("dispatch_ms")
        try:
            clock_dir = self.home.root / ".clock"
            clock_dir.mkdir(exist_ok=True)
            (clock_dir / "last_tick").write_text(str(int(datetime.now(timezone.utc).timestamp())))
        except OSError:
            pass
        return {"swept": swept, "orphaned": len(orphaned), "triggered": triggered, "fired": fired, "notified": notified, "delivered": delivered,
                # N-1: WHAT THE TICK COULD NOT DO THIS PASS. A housekeeping step that raised is
                # contained and named here (and opened as an incident), so a degraded heartbeat is
                # visible rather than silent -- the dead-letter self-heal the audit named.
                "degraded": degraded,
                # A TICK THAT RAN OUT OF ROOM SAYS SO. Before, `fired` held only the ones it
                # reached and nothing said there were more -- a drained board and a full one read
                # the same, which is the silence this whole record is about.
                "script_deferred": len(deferred_scripts),
                "salvaged": salvaged,
                # WHETHER THE DREAM RAN, AND WHAT IT FOUND. The pass had no automatic caller, so
                # the tick is now the caller -- and a caller whose work is invisible is the silence
                # the loop kept being measured by. None when it is off or found nothing to do.
                "dream": dream_report,
                # how many feedback loops RAISED. The summary line said how many fired and never
                # whether any had stopped: a tick with every loop broken read the same as a clean one.
                "trigger_failures": list(getattr(self, "_trigger_failures", []))}

    def _salvage(self) -> list[str]:
        """A run whose lease expired but whose agent wrote its result (its dispatcher died after the harness
        finished): the result is handed in instead of counting the run as failed and doing the work again."""
        out = []
        for (rid,) in self.wconn.execute("SELECT id FROM runs WHERE status='running' AND lease_until<?",
                                         (now(),)).fetchall():
            try:
                if isolation.read_agent_file(self.home.run_dir(rid) / "result.json") is None:
                    continue
                self.submit(rid, defer=True)
            except Exception:
                # One poison run must not take the salvage pass -- and the whole
                # tick behind it -- down. Measured live 2026-12-09: a salvaged
                # plan's declared `reads` named an agent-owned 0600 artifact the
                # kernel cannot open; `submit_plan`'s reads_fingerprint raised
                # PermissionError straight through this loop and every tick died
                # before sweep_leases/dispatch/schedules for hours.
                continue
            with write_txn(self.wconn):
                self.work._event("run", rid, None, None, "salvaged: its result was on disk when its lease expired",
                                 actor="kernel")
            out.append(rid)
        return out

    def fire_routine(self, schedule_id: str, payload: str | None = None) -> dict:
        """H7: fire an event operation once per cooldown. The runtime that saw a matching event calls
        this (a gateway, a webhook receiver — `holon operation fire`); Holon never matches events
        itself. The payload rides on the firing's work as a message, where the executor's brief shows
        it. Cooldown first, then the same skip-if-open guard a cron firing has.

        THE COOLDOWN IS ONE TRANSACTION, NOT A CHECK AND A WRITE. It read `next_run_at`, decided the
        cooldown had passed, and then called `arm_cooldown`, which opens its OWN transaction --
        neither the read nor the arming UPDATE was guarded, and this path is not under `.tick.lock`
        (only `tick()` takes it). Two overlapping `holon operation fire` calls -- a webhook receiver
        plus a CLI invocation -- both passed the check and both fired, so one event opened two works.
        `take_due` already does this correctly inside `write_txn`; this path now matches it, and the
        schedule is RE-READ inside the transaction so the value tested is the value written against.
        """
        with write_txn(self.wconn):
            s = self.schedules.get(schedule_id)
            if not s["event"]:
                raise TransitionError(
                    f"schedule {schedule_id} has no event; a cron schedule fires on its clock")
            if not s["enabled"]:
                return {"schedule": schedule_id, "skipped": "disabled"}
            if s["next_run_at"] and s["next_run_at"] > now():
                return {"schedule": schedule_id, "skipped": f"cooldown until {s['next_run_at']}"}
            # the arming UPDATE is guarded on the value just tested, so the loser of a race writes
            # nothing and the winner's cooldown stands
            armed = self.schedules.arm_cooldown(
                schedule_id, int(self.config.get("events", {}).get("cooldown_s", 300)),
                expected_next_run_at=s["next_run_at"])
            if not armed:
                return {"schedule": schedule_id,
                        "skipped": "another firing armed the cooldown first"}
        out = self._fire_recurring(s)
        wid = out.get("recurring_work")
        if wid and payload:
            self.work.post_message("event", f"work:{wid}", f"{s['event']}\n{payload}", task_id=wid)
        return out

    def _command_resolves(self, cmd: str) -> bool:
        """Does this command resolve on this machine? The module-level rule, kept as a method
        because `_fire_recurring` and `run_script` both call it on the kernel."""
        return command_resolves(cmd, self.home)

    def _fire_recurring(self, s: dict) -> dict:
        """A fresh instance of the recurring plan, unless its work was cancelled (the schedule is turned off),
        its command no longer exists (same, with the reason), or the previous instance is still open (this
        firing is skipped, so slow work never piles up)."""
        plan = self.work.get(s["template_id"])
        source = self.work.get(plan["parent_id"])
        if source["status"] == "cancelled":
            self.schedules.set_enabled(s["id"], False)
            return {"schedule": s["id"], "disabled": f"its work {source['id']} was cancelled"}
        # THE PLAN ITSELF, NOT ONLY ITS PARENT. This checked `source['status']` and never the
        # plan's, so `holon task cancel <plan_id>` — cancelling the template while the operation's
        # work stayed open — left the schedule firing copies of a cancelled plan forever, with
        # every guard green. A cancelled template is the same fact as a cancelled work, one level
        # down, and it stops the schedule for the same reason.
        if plan["status"] == "cancelled":
            self.schedules.set_enabled(s["id"], False)
            return {"schedule": s["id"], "disabled": f"its plan {plan['id']} was cancelled"}
        # THE COMMAND MUST STILL EXIST. A schedule firing a command that is not there fails
        # on every tick and reports it as a run failure — which reads as "the work is
        # failing" when the truth is "the work is gone".
        #
        # AND THE APPROVAL MUST BE THERE — AND IT WAS NEVER ACTUALLY READ. This called
        # `approved_plan(s['template_id'])`, but `template_id` IS the plan task, and `approved_plan`
        # takes a WORK id (`stages(work_id, 'approve', 'done')`, then `needs(approve_id)` to reach the
        # plan). So it returned None on every call, `or {}` made `cmd` the empty string, and
        # `if cmd and ...` skipped the command gate — the pre-flight below was UNREACHABLE. The one
        # guard written to stop a dead command firing forever had never run.
        approved = self.work.approved_plan(source["id"])
        if approved is None:
            self.schedules.set_enabled(s["id"], False)
            return {"schedule": s["id"], "disabled": f"its work {source['id']} has no approved plan"}
        # ONE EXTRACTOR FOR BOTH PRE-FLIGHTS. Reading only `body.command` missed an operation
        # whose steps carried the command, so a schedule whose step named a program that no longer
        # exists ran, failed, and repeated on a clock -- which is the exact shape the pre-flight
        # exists to catch. `operation_commands` reads both shapes.
        body = (approved.get("output") or {}).get("body") or {}
        for cmd in operation_commands(body):
            if cmd and not self._command_resolves(cmd):
                self.schedules.set_enabled(s["id"], False)
                with write_txn(self.wconn):
                    self.work._event("schedule", s["id"], None, None,
                                     f"disabled: its command does not resolve on this machine "
                                     f"({cmd.split(' ')[0]}); a schedule that cannot run is not a schedule",
                                     actor="kernel")
                return {"schedule": s["id"],
                        "disabled": f"its command does not resolve: {cmd.split(' ')[0]}"}
        # OVERLAP_POLICY (migration 0049): 'skip' is the guard that has always been here —
        # a slow run never stacks onto its next fire. 'allow' is the Chair's explicit
        # opt-out, recorded on the row by `set_policies`; it skips ONLY the open-instance
        # refusal, never the abandoned-instance cleanup (a jammed instance is still closed).
        overlap_skip = (s.get("overlap_policy") or "skip") != "allow"
        prev = self.wconn.execute(
            "SELECT id FROM tasks WHERE stage IS NULL AND requested_by=? AND status NOT IN "
            f"({','.join('?' * len(vocab.TERMINAL))})", (f"recurring:{plan['id']}", *vocab.TERMINAL)).fetchone() \
            if overlap_skip else None
        if prev:
            # AN OPEN INSTANCE THAT WILL NEVER FINISH IS NOT OVERLAP, IT IS A JAM. The guard below
            # exists so two firings do not run at once, and it had no escape: measured live
            # 2026-11-23, `recon-builtin` had skipped TWELVE windows because one instance from
            # 2026-11-16 was still `open` -- a week of a daily operation doing nothing, reported as
            # 14 `schedule.skipping` errors the doctor could name but nothing could clear.
            #
            # The bound scales with the schedule's own cadence, because that is the only clock that
            # knows what "still working" means: ten firing-intervals. A daily job gets ten days, an
            # hourly one ten hours. Past that the instance is abandoned, so it is closed with the
            # reason recorded (law 4: through `Work._set`, hash-chained) and the schedule fires.
            # Cancelling rather than deleting: the work and its evidence stay readable, and a
            # retro that later completes has a parent to attach to.
            cron = None
            try:
                cron = s["cron"]
            except (IndexError, KeyError):
                cron = None
            if self._recurring_instance_abandoned(prev[0], cron):
                try:
                    self.work._finish(self.work.get(prev[0]), "cancelled",
                                      "abandoned: open past ten of its schedule's own intervals, "
                                      "so the schedule could not fire again", actor="kernel")
                    self.work._event("schedule", s["id"], None, None,
                                     f"the previous instance {prev[0]} was open past ten of its own "
                                     "intervals and is cancelled; the schedule fires again",
                                     actor="kernel")
                    prev = None
                except Exception:
                    # A close that fails must not stop the firing it was meant to unblock; fall
                    # through to the ordinary skip and let the next tick try again.
                    prev = prev
            if prev:
                with write_txn(self.wconn):
                    self.work._event("schedule", s["id"], None, None, f"skipped: {prev[0]} from the last firing is open",
                                     actor="kernel")
                return {"schedule": s["id"], "skipped": prev[0]}
        return {"schedule": s["id"], "recurring_work": self.work.instantiate_recurring(s["template_id"])["id"]}

    # ── what happened to a dispatch ──────────────────────────────────────────────────────────
    #
    # A dispatch is the heartbeat's CHILD PROCESS. It is spawned, it does the claiming, it runs
    # the body, and it reports what happened. Until 2026-11-12 the report was a line in
    # `execution/runtime/dispatch.log` -- and that file had NO consumer. Measured that day: a
    # dispatch died 246 times in an hour with every guard green. The clock ticked, every schedule
    # still read live, the doctor was silent, the backup ran, and the only evidence was a
    # traceback in a log nothing read.
    #
    # So the outcome is a ROW. The tick writes the dispatch BEFORE it spawns the child, because
    # the child may die before it can write anything -- an OOM kill, a SIGKILL, a crash in the
    # interpreter itself. A dispatch that started and never reported is detectable: it has no
    # outcome, and its run is not alive.

    def begin_dispatch(self, schedule_id: str | None, employee_id: str | None,
                       stage: str | None) -> str:
        """Record a dispatch the moment it is decided, before anything is spawned.

        Best-effort by contract: a ledger that cannot be written must not stop the heartbeat
        from doing its work. A dispatch with no row is a dispatch the doctor cannot see, so the
        failure is worth a line in the dispatch log -- but the heartbeat goes on.
        """
        did = new_id("dispatch")
        try:
            with write_txn(self.wconn):
                self.wconn.execute(
                    "INSERT INTO dispatches (id, schedule_id, employee_id, stage, spawned_at) VALUES (?,?,?,?,?)",
                    (did, schedule_id, employee_id, stage, now()))
        except sqlite3.Error as e:
            # **NOT THE DISPATCH LOG.** The audit's finding 4 was "the one file where all of it
            # is written has no consumer", and the fix moved the ledger's successes into a
            # table. The FAILURE path was left writing to that same dead file -- so the one
            # case where the ledger lost a row was the one case nobody could see. A dispatch
            # with no row is a dispatch the doctor's `dispatch.dead` check cannot find, and a
            # check that cannot see it cannot report it.
            #
            # So the failure goes to the audit trail, which HAS a consumer (`holon events`,
            # `holon audit walk`, the chain verifier): the ledger is the hash-chained record
            # of what the organisation did, and a row it could not write belongs in it.
            self._dispatch_log(f"could not record the dispatch {did}: {e}")
            try:
                self.work._event("dispatch", did, None, "unrecorded",
                                 f"the dispatch ledger could not record this dispatch: {e}")
            except Exception:
                pass   # the trail is down too; the line in the dispatch log is all that is left
        return did

    def record_dispatch(self, dispatch_id: str | None, outcome: str, why: str | None = None,
                        run_id: str | None = None) -> dict | None:
        """Say how a dispatch ended. One writer per outcome, and the vocabulary is closed.

        `outcome` is checked against `vocab.DISPATCH_OUTCOMES` because a row that says something
        else is a row no reader can interpret: the doctor's checks group by outcome, and an
        unknown word would fall out of every group and read as "no outcome at all".

        RETURNS `{"recorded": True}` when this call closed the row, and
        `{"recorded": False, "existing": <outcome>, "at": <finished_at>}` when somebody else had
        already closed it. `None` means the call could not be made at all (no id, or a database
        error). A caller that cannot tell the first two apart cannot log the race, and a silent
        no-op is how the second writer's story stays invisible.

        THE UPDATE CARRIES `AND finished_at IS NULL` RATHER THAN THE CALLER FILTERING. The reaper
        selects open rows and then calls this on each; a child reporting between the two would have
        its own outcome replaced by `crashed`, and the breaker is then raised on the schedule
        subject, so a schedule that just succeeded is gated with only the Chair's `release()` as an
        exit. Putting the guard here means every caller inherits it — the loser of any race is the
        second writer, whatever it is — where a guard in the reaper alone would leave the child's
        own death-report and the command surface free to overwrite.
        """
        if outcome not in vocab.DISPATCH_OUTCOMES:
            raise ValueError(f"unknown dispatch outcome {outcome!r}; "
                             f"it must be one of {vocab.DISPATCH_OUTCOMES}")
        if not dispatch_id:
            return None
        try:
            with write_txn(self.wconn):
                # `outcome = 'dispatched'` IS A REFINEMENT, NOT A FINISHED ROW. `_dispatch`
                # records `dispatched` BEFORE it runs the body, so a harness that then dies must be
                # able to refine that row to `crashed` -- the crash handler is the second writer by
                # design. What must not happen is a second writer replacing a row that already
                # carries a CONCLUSION (`refused`, `spawn_failed`, or a reaper's `crashed`), which
                # is the race this guard exists for.
                cur = self.wconn.execute(
                    "UPDATE dispatches SET finished_at=?, outcome=?, why=?, "
                    "run_id=COALESCE(?, run_id), "
                    "trace_id=COALESCE(trace_id, (SELECT trace_id FROM runs WHERE id=?)) "
                    "WHERE id=? "
                    "AND (finished_at IS NULL OR outcome = 'dispatched')",
                    (now(), outcome, (why or None) and why[:500], run_id, run_id, dispatch_id))
                if not cur.rowcount:
                    # SOMEBODY ELSE ALREADY CLOSED THIS ROW. The reaper selects
                    # `finished_at IS NULL` and then calls this on each, and a child that reports
                    # its own outcome between the two has that outcome replaced by `crashed` -- and
                    # the breaker is raised on the schedule subject, so a schedule that just
                    # succeeded is gated with only the Chair's release() as an exit. The guard
                    # belongs in the WRITER because every caller then inherits it: the loser of any
                    # race is the second writer, whatever it is.
                    row = self.wconn.execute("SELECT outcome, finished_at FROM dispatches WHERE id=?",
                                              (dispatch_id,)).fetchone()
                    return {"recorded": False, "existing": row["outcome"] if row else None,
                            "at": row["finished_at"] if row else None}
        except sqlite3.Error:
            return None
        # TELL THE BREAKER HOW THE DISPATCH ENDED. A dispatch that crashed is a failure with a
        # SUBJECT -- the schedule that fired it -- and without this the class-aware breaker saw
        # only run-level failures, so a schedule whose every dispatch crashed was retried at
        # every wake while `failure_streak` recorded nothing anyone read.
        try:
            if outcome in ("crashed", "failed") and self.work.breaker is not None:
                from holon.execution import breaker as _bk
                why_text = why or ""
                task_id = self._dispatch_subject(dispatch_id)
                cls = self._classify_failure_text(why_text)
                # THE SCHEDULE THE ROW NAMES IS A SUBJECT IN ITS OWN RIGHT. A wake that dispatches
                # into a crash is that SCHEDULE's failure, and a schedule asks "am I gated?"
                # through `schedule:<id>` -- so keying only the task's subject left the schedule
                # healthy while its every dispatch crashed. The row carries `schedule_id`
                # precisely so this does not have to be reconstructed.
                drow = self.wconn.execute("SELECT schedule_id FROM dispatches WHERE id=?",
                                          (dispatch_id,)).fetchone()
                sid = drow["schedule_id"] if drow else None
                # THE SCHEDULE'S OWN STAGE, NOT A HARDCODED "execute". Measured live 2026-11-23: a
                # `research` wake whose dispatch reaped as a crash was gated at stage `execute`,
                # and every success the wake then had cleared its OWN stage (`research`) -- so the
                # write and the read never met, and the gate's only exit was the Chair's
                # `release()`. A schedule whose stage is NULL dispatches for a template, where
                # `task_id` carries the stage; keep the fallback.
                _stage = "execute"
                if sid:
                    _srow = self.wconn.execute("SELECT stage FROM schedules WHERE id=?",
                                               (sid,)).fetchone()
                    _stage = (_srow["stage"] or "execute") if _srow else "execute"
                # THE DISPATCH BOUNDARY IS NOT THE EXECUTION BOUNDARY. A dispatch that died is one
                # retry, not zero -- the distinction is what the failure IS, and the boundary is
                # the only thing that is always present. `disposition_for` was written for exactly
                # this arm and had no caller, so the arm was unreachable code that read as policy.
                mode, budget = _bk.disposition_for("dispatch", cls)
                key = f"schedule:{sid}" if sid else task_id
                if key:
                    b = _bk.Breaker(self.wconn)
                    # ONE RETRY, NOT ONE STRIKE. `disposition_for("dispatch", ...)` returns
                    # (operational, 1): a crash is an EVENT, and one crash is not a pattern. The
                    # retry_after is what makes the gate open at n >= retry_after + 1 rather than
                    # on the first failure -- budget 0 would have gated every schedule on its
                    # first crash, and nothing clears a gate on a clock.
                    if mode == "operational":
                        b.record_failure(key, _stage, mode, retry_after=budget,
                                         note=(why_text or "dispatch died")[:400],
                                         check_id=self.breaker_check_for(cls))
                    elif sid:
                        _bk.record_run_outcome(self.wconn, task_id or sid, "failed", cls,
                                               check=self.breaker_check_for(cls),
                                               _subject_override=f"schedule:{sid}",
                                               _stage_override=_stage)
                    elif task_id:
                        _bk.record_run_outcome(self.wconn, task_id, "failed", cls,
                                               check=self.breaker_check_for(cls))
        except sqlite3.Error as e:
            self._dispatch_log(f"could not record the outcome of {dispatch_id}: {e}")
        return {"recorded": True}

    def _reap_dead_dispatches(self) -> list[dict]:
        """Close out dispatches that started and never reported (IG-3's pre-claim reaper).

        The heartbeat writes the dispatch row BEFORE it spawns the child, so a child that dies on the
        way to `claim` -- an OOM kill, a SIGKILL, a crash in the interpreter itself -- leaves a row
        with `finished_at IS NULL` forever. `doctor dispatch.dead` COUNTS those, but until now nothing
        CLOSED them, so the count only grew (the live instance carried 28) and any schedule slot a
        dead dispatch wedged stayed wedged.

        The reaper runs in the tick's pre-chain (beside `sweep_leases` / `revert_stale_probes`) and
        closes each dead dispatch as `crashed` via the SAME `record_dispatch` path the child's own
        death-report would have used: the outcome vocabulary stays closed, the breaker sees the
        failure (schedule subject), and the dead count stops growing. A row younger than the
        threshold is NOT reaped -- it may be mid-claim; an already-finished row is left. Reaping is
        best-effort and contained by the housekeeping fault boundary, like every other pre-chain step.
        """
        cutoff = (datetime.now(timezone.utc) - timedelta(minutes=15)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        try:
            rows = self.wconn.execute(
                "SELECT id, spawned_at, schedule_id FROM dispatches WHERE finished_at IS NULL AND spawned_at<? "
                "ORDER BY spawned_at LIMIT 200", (cutoff,)).fetchall()
        except sqlite3.Error:
            return []
        # A DEAD DISPATCH OLDER THAN THE SCHEDULE'S OWN CADENCE IS NOT A CRASH, IT IS A STALE ROW.
        # Measured live 2026-11-23: five dispatches spawned 2026-11-21T14:01 sat `finished_at IS
        # NULL` for ~36 HOURS and were all reaped at 02:05 on 11-23 -- while every one of those
        # schedules had run SUCCEEDED many times since (02:01, 01:45, 01:15, ...). The reaper's
        # record_dispatch drives the breaker on the schedule subject, so reaping a 36-hour-old row
        # GATED five working schedules at 02:05 and only the Chair's release() can clear them.
        #
        # Two conditions, because the reaper's job is to close a child that died on the way to
        # claim -- not to judge a row that has been superseded:
        #   1. NOT REAPED IF THE SUBJECT SUCCEEDED AFTER IT. A later success is proof the schedule
        #      is alive; the dead row is history, not a live failure.
        #   2. NOT REAPED AT ALL PAST A CEILING. A row that old is a bookkeeping artefact: closing
        #      it as a crash would blame the schedule for something that stopped being true hours
        #      ago. Leaving it is what `doctor dispatch.dead` is for.
        stale_ceiling = (datetime.now(timezone.utc) - timedelta(hours=6)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        reaped = []
        for r in rows:
            if r["spawned_at"] < stale_ceiling:
                continue
            if r["schedule_id"] and self._subject_succeeded_since(r["schedule_id"], r["spawned_at"]):
                continue
            try:
                self.record_dispatch(r["id"], "crashed",
                                     "reaped: dispatched and never claimed a run (the child died before "
                                     "it could report its own death)")
                reaped.append(r["id"])
            except Exception:
                continue
        return [{"trigger": "dispatch_reaper", "reaped": len(reaped)}] if reaped else []

    def _db_maintenance(self) -> None:
        """Flush lock-contention counters and, on a cadence, checkpoint the WAL (Wave 1).

        The contention counters are per-process; the heartbeat is the only thing that runs
        often enough to persist them where the doctor (a separate process) can read them. The
        WAL checkpoint is cadence-gated by `[db] wal_checkpoint_every_min` (0 = never) so a
        long-lived instance's `-wal` file stays bounded. Best-effort by contract.
        """
        from holon.core import db as dbmod
        dbmod.flush_contention(self.wconn)
        every = int((self.config.get("db") or {}).get("wal_checkpoint_every_min", 60) or 0)
        if not every:
            return
        last = self._setting("db_checkpoint_ts")
        if last and last > (datetime.now(timezone.utc) - timedelta(minutes=every)).strftime(
                "%Y-%m-%dT%H:%M:%S.%fZ"):
            return
        dbmod.wal_checkpoint(self.wconn)
        with write_txn(self.wconn):
            self.wconn.execute("INSERT OR REPLACE INTO settings VALUES ('db_checkpoint_ts', ?)",
                               (now(),))

    def _subject_succeeded_since(self, schedule_id: str, since: str) -> bool:
        """Did this schedule produce a SUCCEEDED run at or after `since`?

        The one question that tells a dead dispatch from a superseded one. Answered through
        `dispatches.schedule_id` -> `runs`, the same join `subject_keys_for` uses, so the reaper
        reads the schedule's own history rather than re-deriving it.
        """
        try:
            row = self.wconn.execute(
                "SELECT 1 FROM runs r JOIN dispatches d ON d.run_id = r.id "
                "WHERE d.schedule_id = ? AND r.status = 'succeeded' AND r.started_at >= ? LIMIT 1",
                (schedule_id, since)).fetchone()
        except sqlite3.Error:
            return False   # a question that cannot be answered is not a success
        return row is not None

    def _dispatch_subject(self, dispatch_id: str) -> str | None:
        """The task this dispatch was for, resolved through the run, or None.

        `dispatches` has no `task_id`: a dispatch row names a SCHEDULE, an employee, a stage and
        (once one was claimed) a run. The task is on the run, so it is reached through `run_id` --
        and a dispatch that crashed before claiming has no task at all, which is why the schedule
        on the row is the subject that must carry the gate.
        """
        row = self.wconn.execute(
            "SELECT r.task_id FROM dispatches d JOIN runs r ON r.id=d.run_id WHERE d.id=?",
            (dispatch_id,)).fetchone()
        return row["task_id"] if row else None

    @staticmethod
    def _classify_failure_text(why: str) -> str | None:
        """A failure class from a reason string, or None.

        The classifier's own vocabulary is the authority; a string nothing matches is NULL, which the
        breaker treats as one retry and then a gate naming the unknown -- not as a class it guessed.
        """
        if not why:
            return None
        low = why.lower()
        for cls in vocab.FAILURE_CLASSES:
            if cls.replace("_", " ") in low:
                return cls
        return None

    def _dispatch_log(self, line: str) -> None:
        """One line in the dispatch log -- the file that had no consumer until the row existed."""
        from holon.execution import runtime_log
        runtime_log.append(self.home, "dispatch.log", f"{now()} {line}\n")

    def _spawn_dispatch(self, employee_id: str, stage: str | None, schedule_id: str) -> bool:
        did = self.begin_dispatch(schedule_id, employee_id, stage)
        # Phase 3: the supervisor sets `_spawn_override` to run the dispatch through its
        # bounded worker pool (prepare + submit + finish) instead of a cold detached
        # `python -m holon dispatch`. None (the default) is the unchanged oneshot path.
        override = getattr(self, "_spawn_override", None)
        if override is not None:
            override(employee_id, stage, schedule_id, did)
            return True
        return self._spawn([sys.executable, "-m", "holon", "--home", str(self.home.root), "dispatch", "--as", employee_id,
                            "--schedule", schedule_id, "--dispatch-id", did] + (["--stage", stage] if stage else []))

    def _detached_spawn_cap(self) -> int:
        """`[supervisor] detached_spawn_cap` (default 4, 0 = unbounded): the hard local
        semaphore on DETACHED children — the `python -m holon ...` spawns a tick forks when no
        supervisor pool is wired (`holon tick` on the command line, a tick before the daemon
        attaches). The bounded pool caps supervised ticks; this caps the fallback so a manual
        tick can never fork-bomb the host (P1-6)."""
        try:
            return max(0, int(((self.config.get("supervisor") or {}).get("detached_spawn_cap", 4)) or 0))
        except (TypeError, ValueError):
            return 4

    def _spawn(self, cmd: list[str]) -> bool:
        """Fork one detached child. Returns False when the per-tick detached cap is reached —
        the caller reports the deferral rather than silently dropping the firing."""
        cap = self._detached_spawn_cap()
        spawned = getattr(self, "_detached_spawned", 0)
        if cap and spawned >= cap:
            return False
        self._detached_spawned = spawned + 1
        # Detached children are still OUR children: an unreaped exit is a zombie, and
        # a dropped Popen is a "still running" ResourceWarning. Reap the dead on every
        # spawn — the list stays bounded by the cap.
        procs = getattr(self, "_detached_procs", None)
        if procs is None:
            procs = self._detached_procs = []
        procs[:] = [p for p in procs if p.poll() is None]
        from holon.execution import runtime_log
        log = self.home.runtime_dir / "dispatch.log"
        # The child's stdout/stderr land in dispatch.log too — rotate BEFORE the spawn
        # opens it, or a long-lived append target outgrows the cap between writes.
        runtime_log.rotate(log, self.home)
        self.home.runtime_dir.mkdir(parents=True, exist_ok=True)
        env = {**os.environ, **kernel_env(self.home)}
        # A SHARD KERNEL'S DETACHED CHILD INHERITS ITS SCOPE. Measured live 2026-12-22:
        # `KernelPool.tick_all` ticks every shard kernel, each `_spawn_dispatch` forked a
        # bare `holon dispatch` with NO scope — the child resolved holding.db while its
        # dispatch row lived on the venture shard. The employees exist on both sides
        # (synced), so the child did not fail fast: it claimed HOLDING work under a
        # venture schedule's dispatch-id, the shard row sat unfinished until the reaper
        # called it `crashed`, and the venture got nothing. `HOLON_SCOPE` is the same
        # selector `drivers.run_env` stamps for bodies and the CLI already honours
        # (`_dispatch.py`); holding/legacy/None stay unscoped exactly as before.
        sid = str(getattr(self, "shard_id", None) or "")
        if sid not in ("", "holding", "legacy") and ":" in sid:
            env["HOLON_SCOPE"] = sid
        with open(log, "a") as fh:
            procs.append(subprocess.Popen(
                cmd, stdout=fh, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                start_new_session=True,
                env=env))
        return True

