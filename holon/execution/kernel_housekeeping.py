"""Housekeeping mixin: the self-healing, incident, sensor and retention tail of `Kernel`.

Split out of `service.py` (F6): memory expiry and key GC, playbook evidence and refinements,
objectives, backup, agent-state repair, doctor + heal + shadow, the incident ledger, evolution
intake, lint/regression builders, department retros and the metrics sensor. Every method is a
`Kernel` method moved verbatim -- `self.*` resolves through inheritance, so callers see no change.
"""

from __future__ import annotations

import json
import os
import re
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

from holon.capabilities import playbooks
from holon.core import vocab
from holon.core.db import now, write_txn
from holon.core.vocab import CHAIR, EXECUTIVE
from holon.execution.kernel_lib import METRIC_ZERO_IS_OFF, _since_days
from holon.execution.org import approver_ref
from holon.integrity.heal import (AUTO_ISOLATION_CHECKS, AUTO_RELOCATE_CHECKS,
                                  all_auto_restart_checks)


class HousekeepingMixin:
    def _memory_expiry(self) -> list[dict]:
        """Quarantine aged decaying memory items (F4 of the tandem audit).

        The immune system's reach over the substrate where outdated views live. It is a REPORT: the
        sweep returns what it quarantined and the tick shows it, and nothing opens because memory
        shrank -- shrinking is the point. A raise is contained by `triggers()` like every other loop,
        which is the only failure mode worth an incident.

        Quarantine, not deletion (the G9 ruling): `Memory.expire_stale` sets `superseded_by='expired'`
        and `Memory.restore` lifts it, so an unattended sweep is reversible by construction.
        """
        days = int(self.config["memory"].get("expire_days", 0) or 0)
        if not days:
            return []
        got = self.memory.expire_stale(days=days)
        if not got:
            return []
        return [{"trigger": "expiry", "quarantined": len(got),
                 "oldest": min(i["valid_from"] for i in got)[:10]}]

    def _approval_expiry(self) -> list[dict]:
        """`[graph] approval_stale_ttl_h`: retire delegated approvals older than the TTL.

        `aged_approvals` escalates the WORK; this retires the approval ROW — the rot
        `graph.approval_stale` keeps counting. 0 = off, the file's convention for an unnamed
        window: expiry is a Chair act (`holon approval expire-stale`) until an operator names
        a number, and Chair-routed approvals are never eligible either way.
        """
        hours = float((self.config.get("graph") or {}).get("approval_stale_ttl_h", 0) or 0)
        if hours <= 0:
            return []
        from holon.execution import digest
        out = digest.expire_stale_approvals(self, hours)
        expired = out.get("expired") or []
        if not expired:
            return []
        return [{"trigger": "approval expiry", "expired": len(expired),
                 "approvals": [e["approval"] for e in expired]}]

    def _keys_gc(self) -> list[dict]:
        """Every `[healing] keys_gc_every_h`, quarantine the orphan Chair key files (O-1's completion).

        `holon keys gc` existed with no automatic caller, so the live instance accumulated 127 orphan
        key files — one per scratch instance ever stood up — and nothing swept them. This is
        `_backup`'s precedent exactly: gate on an interval, stamp a `keys_gc_ts` setting, run when due.

        Quarantine, never unlink: `keys.apply(force=False)` moves the orphans to `keys.quarantine/`
        beside the live dir, so a recovery is a `mv`. An unattended sweep that deletes a key a live
        instance still uses would lock the Chair out, and the kernel's only liveness signal is the
        local instance — so the sweep keeps what it cannot prove is dead, and `force` (the Chair's call)
        stays out of the heartbeat.
        Off by default: a fresh install has no orphans and needs no sweep; the interval is the Chair's.
        """
        h = int(self.config["healing"].get("keys_gc_every_h", 0) or 0)
        if not h:
            return []
        last = self._setting("keys_gc_ts")
        if last and last > (datetime.now(timezone.utc) - timedelta(
                hours=h)).strftime("%Y-%m-%dT%H:%M:%S.%fZ"):
            return []
        from holon.integrity import keys
        try:
            p = keys.plan(self)
            orphans = p.get("orphans") or []
        except Exception:
            return []                       # a key dir we cannot read is not worth an incident
        if not orphans:
            with write_txn(self.wconn):
                self.wconn.execute("INSERT OR REPLACE INTO settings VALUES ('keys_gc_ts', ?)", (now(),))
            return []
        try:
            out = keys.apply(self, p)       # quarantine, never force
        except Exception:
            return []
        with write_txn(self.wconn):
            self.wconn.execute("INSERT OR REPLACE INTO settings VALUES ('keys_gc_ts', ?)", (now(),))
        return [{"trigger": "keys_gc", "quarantined": len(out.get("removed") or []),
                 "kept": len(out.get("kept") or [])}]

    # ── the playbook loop: protocols and rubrics improve from their own evidence ──
    def playbook_evidence(self, name: str, dept_id: str, version: int, since: str = "") -> dict:
        """What the runs under one version of a playbook show: runs, verifier failures, rubric passes a
        verifier then failed (disagreements), and each criterion's mean probability of being met."""
        runs = [dict(r) for r in self.wconn.execute(
            "SELECT * FROM tasks WHERE stage IS NULL AND playbook=? AND playbook_version=? AND dept_id=? AND "
            "created_at>? ORDER BY created_at", (name, version, dept_id, since))]
        ids = [r["id"] for r in runs]
        marks = ",".join("?" * len(ids)) or "''"
        fails = [dict(r) for r in self.wconn.execute(
            f"SELECT v.parent_id, o.body FROM tasks v JOIN outputs o ON o.task_id=v.id WHERE v.stage='verify' AND "
            f"v.outcome='fail' AND v.parent_id IN ({marks})", ids)]
        judged_pass = {r[0] for r in self.wconn.execute(
            f"SELECT entity_id FROM events WHERE entity='task' AND note LIKE 'rubric pass%' AND entity_id IN ({marks})",
            ids)}
        criteria = [dict(r) for r in self.wconn.execute(
            "SELECT criterion, avg(p) AS mean, count(*) AS n, sum(passed) AS passed FROM judgments WHERE playbook=? "
            "AND version=? AND created_at>? GROUP BY criterion ORDER BY mean", (name, version, since))]
        learned, notes = [], []
        for r in runs:  # what the runs themselves taught: executors' learnings and proposals, verifiers' notes
            ex = self.work.last_execute_output(r["id"])
            body = (ex or {}).get("body") or {}
            for x in (body.get("learnings") or []) + (body.get("proposals") or []):
                text = x if isinstance(x, str) else x.get("content") or f"{x.get('title', '')}: {x.get('intent', '')}"
                learned.append(f"{r['id']}: {text}")
            for s in self.work.stages(r["id"], "verify", "done"):
                o = self.work.output(s["id"])
                if o:
                    notes.append(f"{r['id']} ({s['outcome']}): {o['body'].get('note', '')}")
        gold = self.work.gold_standard(runs[-1]) if runs else None
        return {"runs": len(runs), "done": sum(r["status"] == "done" for r in runs), "learned": learned,
                "verifier_notes": notes, "gold": gold,
                "failed": sum(r["status"] == "failed" for r in runs),
                "verify_fails": [{"work": f["parent_id"], "note": json.loads(f["body"]).get("note", "")} for f in fails],
                "disagreements": sorted(judged_pass & {f["parent_id"] for f in fails}), "criteria": criteria,
                "last": runs[-1] if runs else None}

    def skill_evidence(self, name: str, dept_id: str | None, since: str = "") -> dict:
        """What the runs that LOADED one skill show (OPEN-3), the sibling of `playbook_evidence`.

        `playbook_evidence` keys on `tasks.playbook`; a stage brief has no such column, so this
        keys on `run_skills` -- the set `briefs.build` resolved at compile and `_record_skills`
        persisted. A run "loaded" a skill when the row exists; its verify failures, rework, and
        executor learnings are the evidence a refinement loop needs. A skill no run loaded returns
        zero runs -- the honest "no sensor fired", never a guess.
        """
        run_rows = [dict(r) for r in self.wconn.execute(
            "SELECT r.* FROM runs r JOIN run_skills s ON s.run_id=r.id "
            "WHERE s.skill=? AND (s.dept IS NULL OR s.dept=?) AND r.started_at>? ORDER BY r.started_at",
            (name, dept_id, since))]
        # verify/rework evidence hangs off the WORK. A run's task_id is the STAGE row it ran
        # (e.g. the execute task); the work is that stage's parent_id, which is what a verify
        # stage names as its own parent_id.
        stage_ids = sorted({r["task_id"] for r in run_rows})
        smarks = ",".join("?" * len(stage_ids)) or "''"
        work_ids = sorted({r[0] for r in self.wconn.execute(
            f"SELECT parent_id FROM tasks WHERE id IN ({smarks}) AND parent_id IS NOT NULL", stage_ids)})
        marks = ",".join("?" * len(work_ids)) or "''"
        fails = [dict(r) for r in self.wconn.execute(
            f"SELECT v.parent_id, o.body FROM tasks v JOIN outputs o ON o.task_id=v.id WHERE v.stage='verify' "
            f"AND v.outcome='fail' AND v.parent_id IN ({marks})", work_ids)]
        # rework: a work that was replanned or reopened after a run that loaded this skill
        reworked = {f["parent_id"] for f in fails} & {
            r[0] for r in self.wconn.execute(
                f"SELECT entity_id FROM events WHERE entity='task' AND note LIKE 'replan%' AND entity_id IN ({marks})",
                work_ids)}
        learned = []
        for r in run_rows:
            ex = self.work.last_execute_output(r["id"])
            body = (ex or {}).get("body") or {}
            for x in (body.get("learnings") or []) + (body.get("proposals") or []):
                text = x if isinstance(x, str) else x.get("content") or f"{x.get('title', '')}: {x.get('intent', '')}"
                learned.append(f"{r['id']}: {text}")
        return {"skill": name, "runs": len(run_rows),
                "done": sum(r["status"] == "succeeded" for r in run_rows),
                "failed": sum(r["status"] in ("failed", "timeout") for r in run_rows),
                "verify_fails": [{"work": f["parent_id"], "note": json.loads(f["body"]).get("note", "")}
                                 for f in fails],
                "reworked": sorted(reworked), "learned": learned,
                "last": run_rows[-1] if run_rows else None}

    def _playbook_refinements(self) -> list[dict]:
        """Each playbook in use gets refinement work when its evidence calls for it: a verifier failed a
        run, the judge and a verifier disagreed, a criterion keeps scoring below the bar, or enough runs
        have accumulated to consolidate. A task class with enough verified results and no playbook gets one
        written. The work goes through the full pipeline; the change lands only once verified."""
        # The playbook refinement bar is about the kernel's own accumulating evidence, not about
        # one lane's calibration, so it keeps the configured `pass_p` deliberately.
        c, bar = self.config["playbooks"], float(self.decider.cfg["pass_p"])
        out = []
        for name, dept_id in self.wconn.execute(
                "SELECT DISTINCT playbook, dept_id FROM tasks WHERE stage IS NULL AND playbook IS NOT NULL").fetchall():
            slug = self._dept_slug(dept_id)
            pb = playbooks.read(self.skills, slug, name) if slug else None
            if not pb:
                continue
            if self._efficiency_quarantined(slug, name):
                continue  # the upgrade guard reverted this artifact; refinement waits out the cooldown
            title = f"Refine playbook: {name}"
            last = self.wconn.execute("SELECT max(created_at) FROM tasks WHERE stage IS NULL AND title=?",
                                      (title,)).fetchone()[0] or ""
            if self._incident_open(title):
                continue
            ev = self.playbook_evidence(name, dept_id, pb["version"], last)
            why = []
            if ev["verify_fails"]:
                why.append(f"{len(ev['verify_fails'])} run(s) failed verification")
            if ev["disagreements"]:
                why.append(f"the rubric judge passed {len(ev['disagreements'])} run(s) a verifier failed: the rubric "
                           "misses what matters")
            weak = [x for x in ev["criteria"] if x["n"] >= int(c["min_judged"]) and x["mean"] < bar]
            if weak:
                why.append(f"{len(weak)} criterion(s) average below {bar}")
            if ev["runs"] >= int(c["refine_after"]):
                why.append(f"{ev['runs']} runs on v{pb['version']} to consolidate")
            if why:
                out.append(self._refinement(title, name, slug, pb, ev, why))
        for slug, task_class, n in self._unwritten_class_playbooks():
            out.append(self._refinement(f"Write playbook: {playbooks.for_class(task_class)}",
                                        playbooks.for_class(task_class), slug, None,
                                        {"task_class": task_class, "verified": n},
                                        [f"{n} verified results in class {task_class} and no playbook yet"]))
        return [o for o in out if o]

    def _unwritten_class_playbooks(self) -> list[tuple[str, str, int]]:
        out = []
        for dept_id, task_class, n in self.wconn.execute(
                "SELECT w.dept_id, w.task_class, count(DISTINCT w.id) FROM outputs o JOIN tasks s ON s.id=o.task_id "
                "JOIN tasks w ON w.id=s.parent_id WHERE o.kind='execute' AND o.verified=1 AND w.dept_id IS NOT NULL "
                "AND w.task_class IS NOT NULL AND w.task_class NOT IN ('objective','playbook-refinement','incident',"
                "'retro') AND w.playbook IS NULL GROUP BY w.dept_id, w.task_class HAVING count(DISTINCT w.id)>=?",
                (int(self.config["playbooks"]["class_after"]),)).fetchall():
            slug = self._dept_slug(dept_id)
            if not playbooks.read(self.skills, slug, playbooks.for_class(task_class)) and not self.wconn.execute(
                    "SELECT 1 FROM tasks WHERE stage IS NULL AND title=?",
                    (f"Write playbook: {playbooks.for_class(task_class)}",)).fetchone():
                out.append((slug, task_class, n))
        return out

    def _refinement(self, title: str, name: str, slug: str, pb: dict | None, ev: dict, why: list[str]) -> dict:
        if pb:
            crit = "\n".join(f"- {x['criterion']}: mean p={x['mean']:.2f} over {x['n']} ({x['passed']} passed)"
                             for x in ev["criteria"]) or "- (no judgments yet)"
            fails = "\n".join(f"- {f['work']}: {f['note'][:400]}" for f in ev["verify_fails"][:5]) or "- none"
            learned = "\n".join(f"- {x[:400]}" for x in ev["learned"][-12:]) or "- none recorded"
            vnotes = "\n".join(f"- {x[:600]}" for x in ev["verifier_notes"][-6:]) or "- none"
            gold = (f"{ev['gold']['work_id']}: {(ev['gold']['summary'] or '')[:600]}" if ev.get("gold") else "none yet")
            body = (f"The playbook `{name}` (v{pb['version']}) needs refining: {'; '.join(why)}.\n\n"
                    f"Runs on v{pb['version']}: {ev['runs']} ({ev['done']} done, {ev['failed']} failed).\n\n"
                    f"Rubric judgments per criterion:\n{crit}\n\nVerifier failures:\n{fails}\n\n"
                    f"What the runs learned and proposed (executors):\n{learned}\n\n"
                    f"What verifiers checked (their notes, passes included):\n{vnotes}\n\n"
                    f"Gold standard (the last verified result): {gold}\n\n"
                    f"Current protocol (`holon skill show {name} --dept {slug}`):\n\n{pb['protocol'][:3000]}\n\n"
                    f"Current rubric:\n" + "\n".join(f"- {c}" for c in pb["rubric"]))
        else:
            body = (f"Task class `{ev['task_class']}` has {ev['verified']} verified results in this department and no "
                    f"playbook. Distil one from them (their results and verifier notes: `holon task list --dept "
                    f"{slug}`): the objective, the protocol that worked, and a rubric of checkable criteria.")
        intent = (body + f"\n\nPlan the change as writes to `skill:{name}/SKILL.md` and `skill:{name}/rubric.md` "
                  "(a playbook skill: frontmatter `kind: playbook`, sections `## Objective`, `## Protocol`, "
                  "`## Lessons`; rubric lines start with `- `). Tie every change to the evidence. Sharpen criteria "
                  "that pass when they should not; retire ones that measure nothing; add what verifiers keep "
                  "catching. The kernel bumps the version when the change is verified, and later runs are judged "
                  "against it, so the next refinement can see whether this one helped.")
        w = self.work.add_work(title, intent[:20000], dept=slug, source="kernel", requested_by="kernel", priority=2,
                               task_class="playbook-refinement",
                               acceptance=f"skill:{name} is updated, `holon skill check --dept {slug}` is clean, and "
                                          "each change cites the evidence it answers")
        return {"refinement": w["id"], "playbook": name, "why": why}

    def _skill_refinements(self) -> list[dict]:
        """Each stage-brief skill in use gets refinement work when its evidence calls for it (OPEN-3).

        The sibling of `_playbook_refinements` for the skills every agent reads. A skill whose runs
        keep failing verification, or whose loaded runs were reworked past the configured bar, opens
        a `skill-refinement` task through the full pipeline; the change lands only once verified. A
        skill no run loaded has no evidence and is never guessed at.
        """
        c = self.config.get("skills", {})
        bar = int(c.get("refine_after_failures", 3))
        rework_bar = int(c.get("refine_after_rework", 2))
        out: list[dict] = []
        for name, dept in self.wconn.execute(
                "SELECT DISTINCT skill, dept FROM run_skills").fetchall():
            slug = self._dept_slug(dept) if dept else None
            if slug and self._efficiency_quarantined(slug, name):
                continue  # the upgrade guard reverted this artifact; refinement waits out the cooldown
            title = f"Refine skill: {name}"
            if self._incident_open(title):
                continue
            last = self.wconn.execute(
                "SELECT max(created_at) FROM tasks WHERE stage IS NULL AND title=?", (title,)).fetchone()[0] or ""
            ev = self.skill_evidence(name, dept, last)
            # Freeze one deduplicated list of evidence records so header counts and
            # rendered evidence rows can never contradict each other.
            fail_rows = []
            seen_fails = set()
            for f in ev["verify_fails"]:
                key = (f.get("work"), f.get("note", ""))
                if key not in seen_fails:
                    seen_fails.add(key)
                    fail_rows.append(f)
            rework_rows = list(dict.fromkeys(ev["reworked"]))
            why = []
            if len(fail_rows) >= bar:
                why.append(f"{len(fail_rows)} run(s) that loaded it failed verification")
            if len(rework_rows) >= rework_bar:
                why.append(f"{len(rework_rows)} loaded run(s) were reworked")
            if not why:
                continue
            fail_lines = [f"- {f['work']}: {f['note'][:400]}" for f in fail_rows]
            assert len(fail_lines) == len(fail_rows)
            intent = (f"The skill `{name}` needs refining: {'; '.join(why)}.\n\n"
                      f"Runs that loaded it: {ev['runs']} ({ev['done']} succeeded, {ev['failed']} failed).\n\n"
                      f"Verifier failures ({len(fail_rows)}):\n" + ("\n".join(fail_lines) or "- none") + "\n\n"
                      f"What those runs learned:\n" + ("\n".join(f"- {x[:400]}" for x in ev["learned"][-12:])
                                                       or "- none recorded") + "\n\n"
                      f"Current skill (`holon skill show {name}`):\n\n"
                      + (self.skills.read(name, dept=slug)[:3000] if slug else ""))
            w = self.work.add_work(
                title, intent[:20000],
                dept=slug, source="kernel", requested_by="kernel", priority=2,
                task_class="skill-refinement",
                acceptance=f"skill:{name} is updated, `holon skill check` is clean, and each change cites "
                           "the evidence it answers")
            out.append({"refinement": w["id"], "skill": name, "why": why})
        return out

    # ── the objective loop: a pool of work and operations steered toward key results ──
    def add_objective(self, title: str, intent: str, *, dept: str, key_results: list[str],
                      project_ref: str | None = None, workdir: str | None = None) -> dict:
        """An objective: its planner decomposes it into one-off work and operations; it stays open while its
        pool runs, and its review reshapes the pool until the key results are met."""
        if not key_results:
            raise ValueError("an objective needs at least one key result (--key-result)")
        return self.work.add_work(title, intent, dept=dept, task_class="objective", project_ref=project_ref,
                                  acceptance="\n".join(f"- {k}" for k in key_results), workdir=workdir,
                                  source=CHAIR if self.actor == CHAIR else "agent", requested_by=self.actor,
                                  priority=1)

    def objective_dashboard(self, oid: str) -> str:
        o = self.work.get(oid)
        kids = [dict(r) for r in self.wconn.execute(
            "SELECT * FROM tasks WHERE stage IS NULL AND objective_id=? AND requested_by NOT LIKE 'recurring:%' "
            "ORDER BY created_at", (oid,))]
        lines = [f"**{o['title']}** [{o['status']}]", "", "Key results:", o["acceptance"] or "(none)", "", "Work:"]
        lines += [f"- {k['title']} [{k['status']}, {k['lane']}]" for k in kids if k["task_class"] != "objective"] or ["- none"]
        lines += ["", "Operations:"]
        for r in self.operations():
            src = self.work.get(self.work.get(r["plan"])["parent_id"])
            if src["objective_id"] != oid:
                continue
            body = (self.work.output(r["plan"]) or {"body": {}})["body"]
            pb = playbooks.read(self.skills, self._dept_slug(src["dept_id"]), body.get("playbook") or "")
            crit = self.wconn.execute("SELECT criterion, avg(p), count(*) FROM judgments WHERE playbook=? AND version=? "
                                      "GROUP BY criterion", (pb["name"], pb["version"])).fetchall() if pb else []
            lines.append(f"- {r['title']} ({r['lane']}, `{r['cron']}`, {'on' if r['enabled'] else 'off'}): fired "
                         f"{r['fired']}, done {r['done']}, failed {r['failed']}"
                         + (f"; playbook v{pb['version']}" if pb else "")
                         + "".join(f"\n  - {c[0][:90]}: mean p={c[1]:.2f} over {c[2]}" for c in crit))
        done = [k for k in kids if k["status"] == "done"][-5:]
        if done:
            lines += ["", "Latest results:"]
            for k in done:
                ex = self.work.last_execute_output(k["id"])
                lines.append(f"- {k['title']}: {((ex or {}).get('summary') or '')[:200]}")
        return "\n".join(lines)

    def _objective_reviews(self) -> list[dict]:
        """An objective's review is due when its pool has finished a cycle (nothing of its own in flight and
        something finished since the last review) or every `review_every_days`."""
        out = []
        every = timedelta(days=float(self.config["objectives"]["review_every_days"]))
        for o in self.wconn.execute("SELECT * FROM tasks WHERE stage IS NULL AND task_class='objective' AND "
                                    "status='waiting'").fetchall():
            o = dict(o)
            if any(s["stage"] == "retro" and s["status"] in ("ready", "claimed") for s in self.work.stages(o["id"])):
                continue
            last = max([s["created_at"] for s in self.work.stages(o["id"], "retro")] or [o["updated_at"]])
            busy = self.wconn.execute(
                "SELECT 1 FROM tasks WHERE stage IS NULL AND objective_id=? AND requested_by NOT LIKE 'recurring:%' "
                "AND status NOT IN ('done','failed','cancelled')", (o["id"],)).fetchone()
            moved = self.wconn.execute(
                "SELECT 1 FROM tasks WHERE stage IS NULL AND objective_id=? AND status IN ('done','failed','cancelled') "
                "AND updated_at>?", (o["id"], last)).fetchone()
            stale = last < (datetime.now(timezone.utc) - every).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
            if (moved and not busy) or (stale and moved):
                with write_txn(self.wconn):
                    r = self.work.add_retro(o["id"], "objective review: " + (
                        "its pool finished a cycle" if not busy else f"{every.days} days since the last review"))
                if r:
                    out.append({"objective_review": r["id"], "objective": o["id"]})
        return out

    def _backup(self) -> list[dict]:
        """Every `backup_every_h`, a consistent copy of the instance (the organization exists nowhere else);
        a failure opens an incident. The older backups past `[retention] backup_keep` are then pruned and
        reported: a backup that fills the disk it protects is worthless."""
        h = self.config["healing"]
        last = self._setting("backup_ts")
        if not h["backup_every_h"] or (last and last > (datetime.now(timezone.utc) - timedelta(
                hours=float(h["backup_every_h"]))).strftime("%Y-%m-%dT%H:%M:%S.%fZ")):
            return []
        from holon.integrity import backup
        dest = h["backup_to"] or str(self.home.root / "backups")
        try:
            # THE REPAIR RUNS WHEN THE BACKUP NEEDS IT, not once at apply time.
            #
            # Measured 2026-11-12: the isolation apply repaired the harness's state store, and
            # the next backup read every file. The one after that denied a read again -- on a
            # file the agent had created SINCE the apply, whose mask was `---` again. The
            # harness creates its session files 0700, and a chmod 0700 on a file carrying a
            # POSIX ACL rewrites that ACL's MASK, so every named entry on it reads
            # `#effective:---` and the operator cannot read it. The default ACL cannot prevent
            # it: the default governs what the file INHERITS, and the chmod comes after.
            #
            # So the repair is repeated, as the agent, immediately before the copy. The
            # backup is the thing that needs the read, so the backup is the thing that asks.
            #
            # **AND IT IS ASKED ONCE.** `backup.backup()` is what asks -- it is the copy, and
            # the copy is what needs the read -- so this function does not ask again. It used
            # to, and the repair is not cheap: measured 2026-11-13, `setup_plan` alone is
            # 0.36 s for 696 ACL commands and 67 agent repairs, and every backup paid it
            # twice.
            took = [{"backup": backup.backup(self, dest)["path"]}]
            # THE STAMP GOES DOWN AFTER THE COPY, NOT BEFORE IT. It used to be written in its own
            # transaction above, so a copy that failed -- disk, permissions, `shutil.Error` --
            # left the stamp advanced and the gate at the top of this method suppressed every
            # retry for `backup_every_h` (24 h by default). The incident was opened, so the
            # operator heard, and the next attempt was a day away: on the one copy of the
            # organisation that exists nowhere else. `_keys_gc` and `_lint_health` both stamp
            # after the work; this was the odd one out.
            #
            # The doctor's `backup.stale` check reads the newest COMPLETE manifest rather than
            # this stamp, which is a real compensation -- but it is a reader working around a
            # writer that recorded the wrong fact, and the stamp is what gates the retry.
            with write_txn(self.wconn):
                self.wconn.execute("INSERT OR REPLACE INTO settings VALUES ('backup_ts', ?)",
                                   (now(),))
            took.extend({"backup_pruned": f"{r['bytes'] / 1048576:.0f} MB in {Path(r['path']).name}"}
                        for r in backup.prune(dest, int(self.config["retention"]["backup_keep"])))
            # **WHAT THE PRUNE CANNOT SEE IS PART OF THE PRUNE'S ANSWER.** The retention record
            # said what it removed and nothing about what it never looked at. Measured 2026-11-16:
            # 583 MB of the live instance's 1.3 GB `backups/` sat in five operator-named
            # directories the `holon-backup-*` glob does not match, so a clean prune line was
            # printed while nearly half the disk was unaccounted for. They are deliberate
            # snapshots and `unmanaged()` never removes them; the record now says they exist and
            # how large they are, so the operator can decide rather than discover it by disk.
            _unmanaged = backup.unmanaged(dest)
            if _unmanaged:
                took.append({"backup_unmanaged": (
                    f"{sum(r['bytes'] for r in _unmanaged) / 1048576:.0f} MB in "
                    f"{len(_unmanaged)} entr"
                    f"{'y' if len(_unmanaged) == 1 else 'ies'} carried by no retention rule: "
                    + ", ".join(Path(r["path"]).name for r in _unmanaged))})
            return took
        except Exception as e:
            # NOT JUST `OSError`. `shutil.copytree` raises `shutil.Error` when it cannot copy
            # some of a tree's files, and `shutil.Error` is not an `OSError` -- so a copy that
            # died on a dangling symlink escaped this handler entirely: no incident, and (before
            # the backup learned to record a partial copy) no manifest either. Measured live
            # 2026-11-12: the daily backup had been incomplete for THIRTEEN days and every guard
            # read green, because the only copy of the organization was failing silently.
            r = self._incident("Incident: the scheduled backup failed", f"`holon backup` failed: {e}\nFix the "
                               "cause (disk, permissions, `[healing] backup_to`); done when the next backup succeeds.")
            return [r] if r else []

    def _repair_agent_state(self) -> list[str]:
        """Re-state the agent's OWN ACLs, as the agent, so the operator can read its state.

        Only the owner of a file may set its ACL, so this has to run AS THE AGENT -- which is
        what the isolation runner is: it runs as the agent by construction, and the kernel
        (running as the operator) is one of its allowed callers.

        The repair is idempotent and it is cheap: one `setfacl -R -m u:<owner>:rX,m::rwx`
        per write target, through the runner's socket. It is needed before EVERY backup,
        because the harness creates files after the last one.
        """
        from holon.execution import isolation as iso
        try:
            plan = iso.setup_plan(self)
        except Exception:
            return []
        addr = plan.get("runner_addr")
        if not addr:
            return []
        done = []
        for cmd in plan.get("agent_repairs") or []:
            res = iso.runner_exec(" ".join(cmd), str(cmd[-1]), addr, timeout_s=900)
            if not res["exit_code"]:
                done.append(cmd[-1])
        return done

    _DOCTOR_COMMAND_PAREN = re.compile(r"\([^)]*`[^`]*?\s[^`]*?`[^)]*\)")
    _DOCTOR_GIT_COMMAND = re.compile(r"`git[^`]*`")

    def _doctor_incident_intent(self, check: str, msgs: list[str]) -> str:
        """The doctor incident, as the Chair reads it over a phone.

        `holon doctor`'s findings are written for an operator at a terminal: they name the working
        tree by host path and tell the reader to run a shell command. Neither is actionable from a
        phone, and the incident's stored text is what the digest and `task show` read — so the
        intent carries what the Chair needs: what is wrong (absolute host paths mapped onto the
        instance's own name), what it means (the fault is live and unattended), and what to run
        (`holon doctor`, the re-check that closes this incident). A backticked command that names a
        step — `git status --porcelain`, the one offender — is dropped, never shown mid-sentence; a
        bare `git` command outside backticks is left alone rather than guessed at. The raw finding
        text is reproducible with `holon doctor` and is deliberately not stored in the incident
        row. The incident's TITLE is unchanged on purpose: `_resolve_incidents` and `incident_key`
        are keyed on it, so changing the wording here would open a second incident per cause.
        """
        # lazy: cli loads the registry; the heartbeat does not want that on every tick
        from holon.core.paths import _instance_relative
        findings = " ".join(_instance_relative(str(m)) for m in msgs[:10])
        findings = self._DOCTOR_COMMAND_PAREN.sub("", findings)  # "(`git status --porcelain` names them)"
        findings = self._DOCTOR_GIT_COMMAND.sub("", findings)
        findings = re.sub(r"\(\s*\)", "", findings)
        findings = re.sub(r"\s{2,}", " ", findings)
        findings = findings.strip(" .—-")
        return (f"`holon doctor` reports a fault: {findings}\n\n"
                f"What this means: the fault is live and unattended — the next tick repeats it until it is fixed.\n"
                f"What to run: `holon doctor` — this incident is done when the `{check}` check reports clean.")

    def watchdog(self) -> dict:
        """N-1's watchdog half: an OUT-OF-TICK check that the clock is alive, opening an incident
        when it is not — callable by a timer that runs independently of `holon tick`.

        THE GAP THIS CLOSES (Hydrogen B-1). `heartbeat.stale` and `_doctor` both run INSIDE the
        tick; the one instrument that could name a dead clock was the clock, so a `holon tick` that
        is wedged or crash-looping (the 2026-11-23 live outage, and the 568-minute silence of
        2026-10-31) reaches nobody. A watchdog that runs on its OWN timer — a separate systemd unit
        that does not share the tick's fate — reads the same stamp and, if it is stale, opens the
        incident directly. Fail-safe by construction: when the tick is healthy the stamp is fresh
        and the watchdog is silent; when the tick is dead the watchdog is exactly what survives to
        say so. It reuses `doctor.heartbeat_age_minutes` so it can never disagree with the doctor
        about what "stale" means (one rule, not a copy).
        """
        from holon.integrity import doctor
        state, age = doctor.heartbeat_age_minutes(self)
        if state == "fresh":
            return {"heartbeat": "fresh", "age_min": int(age or 0)}
        if state == "absent":
            # A young instance that has never ticked is not a fault; the doctor treats it the same.
            return {"heartbeat": "absent"}
        # stale or unreadable: open the incident the dead clock could not open for itself. `_incident`
        # de-dupes by title, so a watchdog that fires every few minutes leaves ONE incident, not one
        # per tick -- the same promise `_doctor` makes.
        title = "Incident: the heartbeat has stopped"
        if state == "unreadable":
            intent = ("The out-of-tick watchdog read `.clock/last_tick` and could not parse it: the "
                      "heartbeat's liveness stamp should hold one integer, the unix seconds of the last "
                      "successful tick. The clock (`holon tick`) is not proving it is alive. Restart it "
                      "and read the tick's errors in the journal / the gateway's log.")
        else:
            intent = (f"The out-of-tick watchdog read `.clock/last_tick` and it is {int(age or 0)} minutes "
                      "old (the tick runs every 2 minutes): the heartbeat has stopped, so due operations "
                      "never fire and expired leases never renew. This incident was opened from OUTSIDE the "
                      "tick precisely because the tick is what died -- the in-tick `heartbeat.stale` check "
                      "could not run to raise it. Restart `holon tick` and read its errors in the journal / "
                      "the gateway's log.")
        r = self._incident(title, intent)
        return {"heartbeat": state, "age_min": int(age) if age is not None else None, "incident": r}

    def _doctor(self) -> list[dict]:
        """Integrity on the heartbeat: every `doctor_every_min`, run `holon doctor`; each failing check opens
        an incident (one per check until it is resolved), which the Chair is told about."""
        every = int(self.config["healing"]["doctor_every_min"])
        last = self._setting("doctor_ts")
        if not every or (last and last > (datetime.now(timezone.utc) - timedelta(minutes=every))
                         .strftime("%Y-%m-%dT%H:%M:%S.%fZ")):
            return []
        from holon.integrity import doctor, heal
        findings = doctor.run(self)
        # A QUEUE NOBODY CAN DRAIN IS A FINDING, NOT A BUSY BOARD. Repair stages routed
        # to a department with no `repair`-capable employee stayed `ready` forever and
        # nothing said why; this makes the starvation visible on the same sweep that
        # would otherwise report a clean board.
        findings.extend(self._queue_starvation_findings())
        # THE HEAL PASS RUNS BEFORE THE INCIDENTS ARE OPENED. An `auto` repair removes its cause in
        # the same sweep that found it, so the finding never becomes a page and the old incident
        # for it closes on this run (`_resolve_incidents`) instead of waiting for a Chair to read
        # a fault the kernel already fixed. The agent-class work is opened beside the incident on
        # purpose: the incident is the Chair's ledger of the cause, the repair is the body's act
        # on it, and `_resolve_incidents` closes the first when the check reads clean.
        healed = self._heal(findings)
        healed_keys = {h["key"] for h in healed if h.get("healed")}
        if healed_keys:
            findings = [f for f in findings if heal.key(f) not in healed_keys]
        errors: dict[str, list[str]] = {}
        for f in findings:
            if f["severity"] == "error":
                errors.setdefault(f["check"], []).append(f["message"])
        # ONE TRANSACTION FOR THE WHOLE SWEEP, not just the timestamp. `_incident` is
        # read-then-insert, and its atomicity comes from `write_txn`; this loop used to write the
        # timestamp in one transaction and then call `_incident` OUTSIDE it, per check. So the
        # doctor's path and the trigger sweep could both read "no open incident" for the same check
        # and both insert. MEASURED LIVE 2026-11-24: every `isolation.broker_stale` occurrence
        # produced EXACTLY TWO incidents, 10 ms apart, one plain and one `research: `-prefixed --
        # same `incident_key`, same `source='kernel'`, same department. Eight pairs in six hours,
        # twenty-four hours of pairs before that. The prefix is a routing label, so the dedupe key
        # was right and the TRANSACTION was too narrow.
        out = []
        # The immune-ledger half of this sweep: every error check's incident is
        # recorded under `source="doctor"`, and its cause_hash joins the seen set
        # BEFORE `_incident` runs — a check that still fails keeps its row, a
        # check that reads clean (or was auto-healed out of `findings`) loses it
        # to `reconcile_resolved_incidents` below. The hash comes from the SAME
        # kwargs builder the write uses (`plane_bridge.kernel_incident_*`), so
        # "seen" can never drift from "recorded".
        from holon.execution import plane_bridge as _pb
        cp_enabled = _pb.is_control_plane_enabled(self.config)
        seen_immune: set[str] = set()
        with write_txn(self.wconn):
            self.wconn.execute("INSERT OR REPLACE INTO settings VALUES ('doctor_ts', ?)", (now(),))
            for check, msgs in errors.items():
                title = f"Incident: doctor reports {check}"
                intent = self._doctor_incident_intent(check, msgs)
                if cp_enabled:
                    h = _pb.kernel_incident_hash(self._immune_repo(title, "doctor"), title, intent)
                    if h:
                        seen_immune.add(h)
                r = self._incident(title, intent, source="doctor")
                if r:
                    out.append(r)
        out.extend(self._resolve_incidents(set(errors)))
        out.extend(self._waive_unguarded_closes())
        out.extend(healed)
        # This point is only reached after `doctor.run` returned EVERY check —
        # a raised sweep never gets here, so `sweep_complete` is honestly True
        # and skipped/partial runs resolve nothing.
        rec = self._reconcile_immune("doctor", seen_immune)
        if rec:
            out.append({"immune_reconcile": rec})
        return out

    # Phase 21: INSTANCE-WIDE incident causes are recorded ONCE, on the holding
    # shard — the Phase-13A trigger gate (`service.triggers`) already keeps
    # repo-wide loops off venture shards, but doctor and housekeeping still ran
    # on every shard and minted one immune row per repo for the same host-level
    # fact (`unit.failed`, `isolation.reach`, `budget_reconcile`: 8 open rows
    # each, measured live 2026-12-21). Routing the RECORD to `repo="holding"`
    # makes every shard's write land on the same `cause_hash`, so the ledger
    # dedupes them into a single row — and each shard's own doctor reconcile
    # then closes its stale per-repo copies as `check_passed`.
    _INSTANCE_WIDE_DOCTOR_CHECKS = frozenset({"unit.failed", "isolation.reach"})
    _INSTANCE_WIDE_HOUSEKEEPING = frozenset({"budget_reconcile"})

    @classmethod
    def _housekeeping_step_name(cls, title: str) -> str | None:
        """`Incident: the <step> housekeeping step failed` → `<step>`; else None."""
        pre, suf = "Incident: the ", " housekeeping step failed"
        if title.startswith(pre) and title.endswith(suf):
            return title[len(pre):-len(suf)]
        return None

    def _immune_repo(self, title: str, source: str = "") -> str:
        """The `immune_incidents.repo` an incident is recorded under.

        Singleton shards (`None`/`"holding"`/`"legacy"`) keep their own id — in
        `legacy_single` there is exactly one writer, so nothing can fan out.
        On a venture/service shard, instance-wide causes reroute to `"holding"`
        (see the constants above); everything else stays scoped to the shard
        that observed it. MUST be used identically by the incident write and by
        the sweep's `seen_cause_hashes` — a drifted repo is a drifted hash, and
        a drifted hash reconciles a live incident closed.
        """
        sid = str(getattr(self, "shard_id", None) or "")
        if sid in ("", "holding", "legacy"):
            return sid
        if source == "doctor":
            pre = "Incident: doctor reports "
            if title.startswith(pre) and title[len(pre):] in self._INSTANCE_WIDE_DOCTOR_CHECKS:
                return "holding"
        step = self._housekeeping_step_name(title)
        if step is not None and step in self._INSTANCE_WIDE_HOUSEKEEPING:
            return "holding"
        return sid

    def _immune_repos(self) -> list[str]:
        """Every shard repo the immune ledger can hold rows for — the set a
        whole-instance sweep (rubric lint, which only the holding shard runs)
        reconciles against. `legacy_single` has exactly one."""
        from holon.core.topology import TopologyPaths, layout_mode
        sid = str(getattr(self, "shard_id", None) or "")
        if layout_mode(self.home.root) != "multi_repo":
            return [sid]
        # Same enumeration as `pool._discover_shards`, ids only — importing
        # `pool` here would close an execution-layer cycle (pool -> service ->
        # this mixin).
        tp = TopologyPaths(self.home.root)
        repos = ["holding"]
        for kind in ("ventures", "services"):
            d = getattr(tp, kind)
            if d.is_dir():
                repos += [f"{kind[:-1]}:{e.name}" for e in sorted(d.iterdir())
                          if e.is_dir() and not e.name.startswith(".")]
        seen = set(repos)
        vdbs = tp.db_dir / "ventures"
        if vdbs.is_dir():
            repos += [f"venture:{p.stem}" for p in sorted(vdbs.glob("*.db"))
                      if f"venture:{p.stem}" not in seen]
        return repos

    def _reconcile_immune(self, source: str, seen_hashes: set, *, repo: str | None = None) -> dict | None:
        """Close this sweep-source's `immune_incidents` rows it no longer sees.

        Guarded twice: the control-plane flag (no ledger, no reconcile — a
        disabled plane must not mass-resolve rows it never saw recorded) and
        the hook's own `sweep_complete` contract. Any failure is swallowed:
        incident hygiene must never take the tick down with it."""
        from holon.core import runtime_hooks
        from holon.execution import plane_bridge as _pb
        if not _pb.is_control_plane_enabled(self.config):
            return None
        rec = runtime_hooks.get("immune.reconcile")
        if rec is None:
            return None
        try:
            return rec(_pb.immune_db_path(self.home.root), source=source,
                       repo=str(repo if repo is not None
                                else getattr(self, "shard_id", None) or ""),
                       seen_cause_hashes=set(seen_hashes), sweep_complete=True)
        except Exception:
            return None

    def _heal(self, findings: list[dict]) -> list[dict]:
        """Turn findings into the smallest act that removes them (the plan is `integrity.heal`).

        THE THREE VERDICTS, and why the split is the design rather than a detail: an `auto` fix is
        a rewrite of something the kernel owns and can prove is stale (a recorded root that no
        longer names the tree it is running from); an `agent` fix is real work on a file the kernel
        does NOT own (a unit, a cron line, a script, a permission); a `chair` fix is a decision.

        AN AGENT FIX IS ROUTED TO A DEPARTMENT THAT CAN PERFORM ONE. Measured live 2026-11-23:
        23 `repair` stages sat `ready` and unclaimable in `executive`, the one department whose
        profile has no filled `steward` slot -- because the incidents they escalated from inherited
        `[healing] incident_dept`. Nothing refused, because a name that resolves is not a target
        that works. So the department is CHOSEN by reach, and when nothing in the estate can repair
        the work still opens with the missing hire named in its own intent.

        Dedupe is on the FINDING (`heal.key`), not on the title: one live repair per cause, however
        often the sweep runs, and the marker is matched with its wildcards escaped.
        """
        out: list[dict] = []
        from holon.integrity import cordon, heal
        dist = Path(__file__).resolve().parents[2]
        roots: list[Path] = []
        for r in (self.home.root, dist, dist.parent, dist.parents[1]):
            if r not in roots:
                roots.append(r)
        autoheal = bool((self.config.get("healing") or {}).get("autoheal", True))
        for act in heal.plan(findings, roots):
            try:
                if act["kind"] == "auto":
                    if not autoheal:
                        continue
                    check = act.get("check") or ""
                    # AN AUTO RULE THAT INFERS MUST EARN ITS WRITE. A deterministic rewrite (the
                    # recorded root disagreeing with the running tree) applies on the first sweep,
                    # because its answer is a fact. A rule that GUESSES -- this shape of finding
                    # usually means that change -- is measured in shadow first and may not mutate
                    # live state until it has won its window. The loss of a shadow play is itself
                    # the evidence: a rule whose own dry run cannot name a change is not a rule.
                    if not heal.is_deterministic_auto(check):
                        st = self._shadow_note(check, bool(self._heal_auto(act, apply=False)))
                        if st["state"] != "promoted":
                            out.append({"heal": check, "key": act["key"], "shadowed": True,
                                        "wins": st["wins"], "plays": st["plays"],
                                        "verdict": st["state"],
                                        "why": "an auto rule that infers a change must win its "
                                               "shadow window before it may mutate live state"})
                            continue
                    osc = self._osc_verdict(act)
                    if osc:
                        out.append(osc)
                        continue
                    got = self._heal_auto(act)
                    if got:
                        self._osc_note(act)
                        out.append({**got, "key": act["key"]})
                elif act["kind"] == "agent":
                    # A DETERMINISTIC AUTO ACT IS ATTEMPTED FIRST. Some agent-class findings have a
                    # fix that is a FACT when the runtime conditions hold -- a dead-path tail that
                    # resolves uniquely under the live root and names a file inside `$HOLON_HOME`, a
                    # stale daemon safe to restart on a clean tree inside a cooldown, a reach drift
                    # `isolation apply` re-asserts. `_heal_auto` returns None when the conditions do
                    # NOT hold (an ambiguous relocate, a dirty tree), and the act then falls through
                    # to the cordon + body path below, so an unprovable repair still reaches a body.
                    if autoheal and act.get("auto_capable"):
                        # THE SAME GUARD THE `auto` BRANCH CARRIES. An auto-capable act that keeps
                        # firing without clearing its finding is an oscillation, not a repair --
                        # measured live 2026-12-09: a stale channel serve "healed" 62 times in 7 days
                        # restarting a unit name that does not exist, and `isolation.reach`
                        # re-ran `isolation apply` every sweep while apply kept reporting failures.
                        # Without this check the deterministic attempt bypassed the guard entirely.
                        osc = self._osc_verdict(act)
                        if osc:
                            out.append(osc)
                            continue
                        got = self._heal_auto(act, roots=roots)
                        if got:
                            self._osc_note(act)
                            out.append({**got, "key": act["key"]})
                            continue
                    # THE CORDON RUNS BEFORE THE BODY IS BOUGHT. An unattended repair that names
                    # the kernel core, an integrity check, or a test suite is a self-modification:
                    # the estate would be rewriting its own rules with nobody reading. The finding
                    # is NOT healed and not turned into work -- the incident stays open for the
                    # Chair, which is the act a protected path needs (`heal.classify`'s `chair`).
                    guard = cordon.evaluate_act(act, dist)
                    if not guard["ok"]:
                        out.append({"heal": act.get("check"), "key": act["key"],
                                    "cordoned": guard["cordoned"], "escalated": "chair",
                                    "why": "an unattended repair may not edit the kernel core, an "
                                           "integrity check, or a test suite"})
                        continue
                    osc = self._osc_verdict(act)
                    if osc:
                        out.append(osc)
                        continue
                    got = self._heal_agent(act)
                    if got:
                        self._osc_note(act)
                        out.append(got)
            except Exception as e:      # one act that raises must not stop the others
                out.append({"heal": act.get("check"), "key": act["key"],
                            "error": f"{type(e).__name__}: {e}"})
        return out

    # A2: the record itself lives in `integrity.shadow` now -- one owner for the state machine
    # and its `settings` row. These two names remain because the kernel's sweep and the guard
    # class read them, and a delegation is cheaper than a second copy of the transition rules.
    def _shadow_read(self, check: str) -> dict:
        from holon.integrity import shadow
        return shadow.read(self.wconn, check)

    def _shadow_note(self, check: str, won: bool) -> dict:
        from holon.integrity import shadow
        return shadow.note(self.wconn, check, won)

    # F11 (2026-12-04 audit): THE OSCILLATION GUARD. Two heal rules that disagree — one
    # rewriting X→Y, another Y→X on a stale read — ping-pong every sweep, each "healed" and
    # immediately re-broken, and the ledger records two incidents, not one loop. The record is
    # `(check, key) -> [fire timestamps]` in `settings`; a act that has already fired
    # `[healing] oscillation_fires` times inside `oscillation_window_h` hours goes to the Chair
    # instead of firing again. A repair whose finding keeps returning is not a repair.
    _OSC_KEY = "heal_osc"

    def _osc_read(self) -> dict:
        row = self.wconn.execute("SELECT value FROM settings WHERE key=?",
                                 (self._OSC_KEY,)).fetchone()
        try:
            got = json.loads(row[0]) if row and row[0] else {}
        except (TypeError, ValueError):
            got = {}
        return got if isinstance(got, dict) else {}

    def _osc_fires(self, act: dict) -> list[str]:
        """The in-window fire timestamps for one act, pruned to the configured window."""
        limit = int((self.config.get("healing") or {}).get("oscillation_fires", 3) or 0)
        if limit <= 0:
            return []
        window_h = float((self.config.get("healing") or {}).get("oscillation_window_h", 24) or 24)
        cutoff = datetime.now(timezone.utc) - timedelta(hours=window_h)
        key = f"{act.get('check')}|{act.get('key')}"
        kept = []
        for ts in self._osc_read().get(key) or []:
            try:
                at = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
            except ValueError:
                continue
            if at.tzinfo is None:
                at = at.replace(tzinfo=timezone.utc)
            if at >= cutoff:
                kept.append(str(ts))
        return kept

    def _osc_verdict(self, act: dict) -> dict | None:
        """The escalation, or None while the act is still under its fire limit."""
        limit = int((self.config.get("healing") or {}).get("oscillation_fires", 3) or 0)
        if limit <= 0:
            return None
        fires = self._osc_fires(act)
        if len(fires) < limit:
            return None
        return {"heal": act.get("check"), "key": act["key"], "escalated": "chair",
                "why": f"this act has already fired {len(fires)} time(s) inside the "
                       f"oscillation window and the finding keeps returning — an "
                       "oscillation, not a repair; a body or the Chair decides what holds"}

    def _osc_note(self, act: dict) -> None:
        """Record one real fire: the act mutated state or opened repair work."""
        if int((self.config.get("healing") or {}).get("oscillation_fires", 3) or 0) <= 0:
            return
        fires = self._osc_fires(act)
        fires.append(datetime.now(timezone.utc).isoformat())
        data = self._osc_read()
        data[f"{act.get('check')}|{act.get('key')}"] = fires
        with write_txn(self.wconn):
            self.wconn.execute("INSERT OR REPLACE INTO settings VALUES (?, ?)",
                               (self._OSC_KEY, json.dumps(data, sort_keys=True)))

    def _heal_auto(self, act: dict, *, apply: bool = True, roots: list[Path] | None = None) -> dict | None:
        """The kernel's own record, rewritten only where the repair is a fact.

        `code.root` is the whole set today, and it is the right shape for the set: the setting
        records which checkout migrated this instance, the process is RUNNING from one, and a
        disagreement is by definition a stale record -- there is nothing to judge and no way for
        the rewrite to be wrong. Every other auto candidate (a schedule's command, a unit's path)
        needs a body, because the kernel does not own the file or the row's meaning.

        THREE DETERMINISTIC AUTO ACTS EXTEND THIS (0.3). Each is a FACT only when its runtime
        conditions hold, and each returns None when they do not, so the caller falls back to
        opening `repair` work rather than guessing:

          relocate  the dead-path tail resolves UNIQUELY under the live root AND the file to
                    rewrite lives inside `$HOLON_HOME` (never the kernel dist, honouring the
                    cordon). The original is kept as `.bak-heal-<utc>` and the rewrite is verified
                    before it is called healed; a failed verification restores the backup.
          restart   a stale daemon is restarted only on a CLEAN tree (`not code.dirty`) and inside
                    a per-check cooldown, then probed for health.
          isolation a reach drift is re-asserted by `isolation apply`, with an audit event.
        """
        check = act.get("check") or ""
        if check == "code.root":
            running = str(Path(__file__).resolve().parents[2])
            if not apply:
                # the dry run a shadow play is judged on: the same derivation, no write
                return {"heal": "code.root", "would_heal": True, "recorded_root": running}
            with write_txn(self.wconn):
                self.wconn.execute("INSERT OR REPLACE INTO settings VALUES ('code_root', ?)",
                                   (running,))
            return {"heal": "code.root", "healed": True, "recorded_root": running}
        if check in AUTO_RELOCATE_CHECKS:
            return self._heal_relocate(act, apply=apply, roots=roots or [])
        if check in all_auto_restart_checks():
            return self._heal_restart(act, apply=apply)
        if check in AUTO_ISOLATION_CHECKS:
            return self._heal_isolation(act, apply=apply)
        return None

    def _heal_relocate(self, act: dict, *, apply: bool, roots: list[Path]) -> dict | None:
        """Rewrite a dead reference to its unique live target, inside `$HOLON_HOME` only."""
        from holon.integrity import cordon, heal
        dead = act.get("path") or ""
        subject = act.get("subject") or ""
        if not dead.startswith("/") or not subject:
            return None
        replacement, candidates = heal.relocate(dead, roots)
        if not replacement or len(candidates) != 1:
            return None                       # ambiguous or unresolved: a body decides
        target = Path(subject)
        # THE CORDON IS THE `$HOLON_HOME` BOUNDARY. A file outside the instance is not the
        # kernel's to rewrite unattended, and the dist is never inside `$HOLON_HOME`, so this one
        # check keeps the kernel from editing its own core or a host unit.
        rel = cordon._dist_relative(subject, self.home.root)
        if rel is None:
            return None
        guarded = cordon.evaluate_heal_paths([rel])
        if not guarded["ok"]:
            return None
        if not apply:
            return {"heal": act.get("check"), "would_heal": True, "replacement": replacement}
        try:
            got = heal.replace_reference(target, dead, replacement)
        except OSError as e:
            return {"heal": act.get("check"), "error": f"{type(e).__name__}: {e}"}
        if not got.get("changed"):
            return None                       # the reference was already gone
        # ROLLBACK VERIFICATION: the rewrite is healed only if the new text is really there and
        # the old reference is gone. A write that did not take restores the `.bak-heal-*` copy, so
        # a half-applied rewrite is never reported as a repair.
        try:
            text = target.read_text(encoding="utf-8", errors="replace")
        except OSError as e:
            text = ""
        if dead in text or replacement not in text:
            backup = got.get("backup")
            if backup and Path(backup).exists():
                shutil.copy2(backup, target)
            return {"heal": act.get("check"), "error": "the rewrite did not verify; restored the backup"}
        return {"heal": act.get("check"), "healed": True, "replacement": replacement,
                "backup": got.get("backup")}

    def _code_is_dirty(self) -> bool:
        """Whether the running checkout has uncommitted edits (mirrors doctor's `code.dirty`).

        A restart on a dirty tree would make an untested edit live, which is the exact failure
        `code.dirty` exists to prevent -- so the auto-restart is gated on a clean tree.
        """
        import subprocess
        dist = Path(__file__).resolve().parents[2]
        if not (dist / ".git").exists():
            return False
        try:
            r = subprocess.run(["git", "status", "--porcelain", "--untracked-files=normal"],
                               cwd=str(dist), capture_output=True, text=True, timeout=20)
        except (OSError, subprocess.SubprocessError):
            return False
        if r.returncode:
            return False
        tracked = [ln for ln in r.stdout.splitlines() if ln and not ln.startswith("??")]
        untracked = [ln for ln in r.stdout.splitlines() if ln.startswith("??")]
        shadowing = [ln for ln in untracked if ln[3:].startswith("holon" + os.sep)]
        return bool(tracked or shadowing)

    def _restart_daemon(self, unit: str) -> dict:
        """Restart one of the kernel's own user units and probe that it is active.

        The subprocess boundary is the only thing a test replaces; the gating (clean tree,
        cooldown) lives in `_heal_restart` and is exercised for real.
        """
        import subprocess
        try:
            subprocess.run(["systemctl", "--user", "restart", unit], capture_output=True,
                           text=True, timeout=60)
            probe = subprocess.run(["systemctl", "--user", "is-active", unit], capture_output=True,
                                   text=True, timeout=20)
            return {"unit": unit, "active": (probe.stdout or "").strip() == "active"}
        except (OSError, subprocess.SubprocessError) as e:
            return {"unit": unit, "error": f"{type(e).__name__}: {e}"}

    _RESTART_UNITS = {"isolation.broker_stale": "holon-broker.service"}

    def _restart_units(self, check: str) -> list[str]:
        """Map a stale-daemon finding to systemd user units, including registered channel hooks."""
        from holon.core import runtime_hooks
        for ch in runtime_hooks.channels():
            mapping = ch.get("heal_restart_checks") or {}
            if check in mapping:
                spec = mapping[check]
                if callable(spec):
                    return list(spec(check, self))
                if isinstance(spec, (list, tuple)):
                    return list(spec)
                return [str(spec)]
        unit = self._RESTART_UNITS.get(check)
        return [unit] if unit else []

    def _heal_restart(self, act: dict, *, apply: bool) -> dict | None:
        """Rate-limited, cooldown-guarded daemon restart, gated on a clean tree, then probed."""
        check = act.get("check") or ""
        # Under `holon supervisor run` the broker is a supervised CHILD, not
        # holon-broker.service: the daemon installs `_broker_restarter` and the
        # repair restarts the child. Restarting the retired unit here would start
        # a SECOND broker outside the supervisor. Standalone `holon broker` keeps
        # the unit mapping.
        restarter = getattr(self, "_broker_restarter", None) \
            if check == "isolation.broker_stale" else None
        units = ["supervisor:broker"] if restarter else self._restart_units(check)
        if not units:
            return None
        if self._code_is_dirty():
            return None                       # an untested edit must not go live: a body decides
        cooldown = int((self.config.get("healing") or {}).get("restart_cooldown_s", 300) or 0)
        stamp_key = f"heal_restart_ts:{check}"
        last = self._setting(stamp_key)
        if cooldown and last:
            try:
                elapsed = datetime.now(timezone.utc) - datetime.fromisoformat(
                    str(last).replace("Z", "+00:00"))
            except ValueError:
                elapsed = None
            if elapsed is not None and elapsed < timedelta(seconds=cooldown):
                return {"heal": check, "cooldown": True, "units": units,
                        "retry_in_s": cooldown - int(elapsed.total_seconds())}
        if not apply:
            return {"heal": check, "would_heal": True, "units": units}
        gots = [restarter()] if restarter else [self._restart_daemon(u) for u in units]
        with write_txn(self.wconn):
            self.wconn.execute("INSERT OR REPLACE INTO settings VALUES (?, ?)",
                               (stamp_key, now()))
        # AUDIT: a daemon restart is a real act on the estate, recorded on the hash-chained trail.
        names = ", ".join(str(g.get("unit") or "?") for g in gots)
        try:
            self.work._event("heal", act.get("key") or check, None, None,
                             f"auto-restarted {names} ({gots})", actor="kernel")
        except Exception:
            pass
        # The probe IS the verdict: a restart whose `is-active` read failed (or whose
        # restarter reported inactive) did not heal anything. Measured live 2026-12-09:
        # the old mapping restarted a unit name that does not exist, `is-active` read
        # `inactive`, and the heal still claimed `healed` — 62 "repairs" in 7 days.
        healed = bool(gots) and all(bool(g.get("active")) for g in gots)
        return {"heal": check, "healed": healed, "units": gots}

    def _heal_isolation(self, act: dict, *, apply: bool) -> dict | None:
        """Re-assert the isolation boundary with `isolation apply`, verified by the same probe
        the finding came from — `apply`'s failed list counts commands that could not run
        (owner-mismatch is expected: the agent's own pass covers those files), so it is a
        report, not the verdict. The boundary is healed only when the agent's reach reads
        clean afterwards. Measured live 2026-12-09: the heal claimed `healed` on every sweep
        while apply kept reporting failures and the drift kept returning — 23 heals in 7 days
        for a repair that never verified."""
        if not self.isolation:
            return None                       # no boundary to repair: a body decides
        if not apply:
            return {"heal": act.get("check"), "would_heal": True}
        from holon.execution import isolation as iso
        try:
            plan = iso.setup_plan(self)
            failed = iso.apply(plan)
        except Exception as e:
            return {"heal": act.get("check"), "error": f"{type(e).__name__}: {e}"}
        try:
            p = iso.probe(self)
            remaining = list(p.get("unwritable") or []) + list(p.get("unreadable") or [])
        except Exception:
            remaining = None                  # unverifiable: report, do not claim
        healed = remaining == []
        try:
            self.work._event("heal", act.get("key") or "isolation.reach", None, None,
                             f"isolation apply re-asserted the boundary "
                             f"({len(failed)} command(s) reported"
                             + (", reach still drifted" if remaining else "") + ")",
                             actor="kernel")
        except Exception:
            pass
        return {"heal": act.get("check"), "healed": healed, "reported": len(failed),
                "remaining": len(remaining) if remaining is not None else None}

    def _heal_agent(self, act: dict) -> dict | None:
        """Open the repair work a body can do, once per cause, in a department that can do it."""
        dept, why = self._heal_dept()
        marker = f"heal key: {act['key']}"
        live = ("blocked", "open", "waiting", "needs_input", "ready")
        pending = self.wconn.execute(
            "SELECT 1 FROM tasks WHERE stage IS NULL AND task_class='repair' "
            "AND status IN (?, ?, ?, ?, ?) AND intent LIKE ? ESCAPE '\\'",
            [*live, f"%{self._like_literal(marker)}%"]).fetchone()
        if pending:
            return None
        subject = act.get("subject") or ""
        title = f"Heal: {act.get('check')} {Path(subject).name}".strip()[:120]
        with write_txn(self.wconn):
            w = self.work._add_work(
                title,
                f"A system-integrity finding that a body can repair -- the kernel found it and "
                f"cannot act on it, because the thing to rewrite is not the kernel's to own.\n"
                f"{marker}\n"
                f"FINDING: {subject} {act.get('path') or ''}\n"
                f"FIX: {act.get('fix') or 'find the live target, or retire the reference'}\n"
                f"{why}\n"
                "Done when the finding is gone AND whatever it broke works again; the next "
                "doctor sweep is the read-back, so do not close this on an intention.",
                dept=dept, source="kernel", requested_by="kernel", task_class="repair", expand=False)
            self.work._add_stage(w, "repair", [])
        return {"heal": act.get("check"), "repair": w["id"], "dept": dept,
                "replacement": act.get("replacement")}

    def _queue_starvation_findings(self) -> list[dict]:
        """Ready repair stages in departments where no person's roles reach `repair`.

        The mechanism is the one `_heal_dept` already uses to ROUTE such work: roles are
        read per person, not per unfilled slot. A department holding repair stages with
        an empty reach is the 2026-11-23 defect (23 unclaimable repairs in `executive`)
        recurring, and it must page rather than wait for an operator to notice.
        """
        out: list[dict] = []
        for d in self.org.depts():
            waiting = self.wconn.execute(
                "SELECT count(*) FROM tasks WHERE stage='repair' AND status IN ('ready','claimed') "
                "AND dept_id=?", (d["id"],)).fetchone()[0]
            if not waiting:
                continue
            reach: set[str] = set()
            try:
                people = self.org.employees(d["id"])
            except Exception:
                people = []
            for e in people:
                for role in e.get("roles") or []:
                    reach |= set(vocab.ROLE_STAGES.get(role, ()))
            if "repair" not in reach:
                out.append({
                    "check": "queue.repair_unclaimable", "severity": "error",
                    "subject": d["slug"],
                    "message": (f"{waiting} repair stage(s) wait in {d['slug']}, where no active "
                                f"employee's roles reach `repair`: the queue cannot be claimed. "
                                f"Hire or reassign a role that performs repair in that department.")})
        return out

    def _heal_dept(self) -> tuple[str, str]:
        """Where a repair can actually land: the first department whose FILLED slots reach
        `repair`, preferring the configured incident department, then the least loaded.

        Returns the department and the sentence the work carries when the preference had to be
        overridden -- the refusal is explained, which is the estate's own rule for every gate.
        """
        prefer = (self.config.get("healing") or {}).get("incident_dept") or ""
        capable: list[tuple[str, int]] = []
        for d in self.org.depts():
            # EACH PERSON'S OWN ROLES, not an unfilled slot's declaration. `staffing()` answers
            # "is this profile whole" -- a slot is `ok` only when ONE person holds all of its
            # roles -- and that is the wrong question here: a department with a steward and no
            # lead could still perform the repair, and a department whose slot is merely declared
            # could not. Reach is what the people can do today.
            try:
                people = self.org.employees(d["id"])
            except Exception:
                continue
            reach: set[str] = set()
            for e in people:
                for role in e.get("roles") or []:
                    reach |= set(vocab.ROLE_STAGES.get(role, ()))
            if "repair" not in reach:
                continue
            load = self.wconn.execute(
                "SELECT count(*) FROM tasks WHERE stage='repair' AND status IN ('ready','claimed') "
                "AND dept_id=?", (d["id"],)).fetchone()[0]
            capable.append((d["slug"], load))
        if prefer and any(s == prefer for s, _ in capable):
            return prefer, ""
        if capable:
            slug, _ = min(capable, key=lambda t: (t[1], t[0]))
            why = ""
            if prefer:
                why = (f"ROUTED TO {slug}: `[healing] incident_dept` names {prefer}, which has no "
                       f"filled `steward` slot, so a repair there would be unclaimable.")
            return slug, why
        return EXECUTIVE, (
            "NOBODY IN THE ESTATE CAN PERFORM 'repair': no active department has a filled "
            "`steward` slot. This stage will wait until one is hired (`holon hr hire` / "
            "`holon hr reassign --roles steward`).")

    def _resolve_incidents(self, failing: set[str]) -> list[dict]:
        """Close a doctor incident whose check is clean again — the promise `_doctor` makes in its
        own text ("the incident is done when doctor is clean for this check") that nothing kept.

        Measured 2026-10-30 on the live instance: **4 of 7** open incidents named checks that now
        report clean, `isolation.off` among them — a boundary that had been closed was still on
        the Chair's board as an open incident. The board lied in the direction that costs work: an
        incident someone has already made obsolete stays open, so nobody reads it, and the next
        real one arrives beside a pile of closed-but-open ones.

        Two rules, both measured rather than assumed. It closes only work THIS mechanism opened
        (title and `source='kernel'`), so an incident the Chair wrote by hand — which may name
        something no check covers at all — is not the kernel's to retire. And it goes through
        `Work._set`, so the close is hash-chained like every other status change (law 4): who
        closed it and when survives in the audit trail instead of only in the row."""
        out = []
        with write_txn(self.wconn):
            rows = self.wconn.execute(
                "SELECT id, title FROM tasks WHERE stage IS NULL AND source='kernel' AND "
                "title LIKE 'Incident: doctor reports %' AND status IN "
                "('open','blocked','waiting','needs_input')").fetchall()
            for row in rows:
                check = row["title"][len("Incident: doctor reports "):]
                if check in failing:
                    continue
                # `actor="kernel"` is load-bearing. Without it `Work._set` falls back to
                # `_event`'s default, which is `self.actor` -- and the heartbeat's Kernel is
                # constructed with `actor=chair`, so every close the sweep made was recorded in
                # the hash-chained trail as **the Chair's own act**. Measured live 2026-11-04:
                # 7 closed doctor incidents, every one of them `by chair`, carrying this
                # method's own note text ("doctor reports X clean again") and interleaved with
                # `by kernel` notify rows from the same heartbeat. An operator reading the
                # trail cannot tell the kernel closing its own incident from the Chair
                # reviewing it, and the audit trail is the one place that difference is
                # evidence rather than inference.
                self.work._finish(self.work.get(row["id"]), "done", f"doctor reports {check} clean again",
                                  actor="kernel")
                # K-2 (G3, 2026-10-30): this close is the kernel's own, so it must leave the
                # board something that re-checks it -- a registered guard, or a recorded
                # waiver that says why there is none. Without one, doctor's `incident.guard`
                # warns on every close the sweep performs (measured live: 5 `done` incidents,
                # 0 guards, so every automated close produced a warning the Chair must clear
                # by hand, and a warning nobody can clear from a command is one they stop
                # reading). A guard names a `[checks.class]` entry the Chair authored, and
                # the kernel must not invent one; but for a DOCTOR incident the re-check
                # genuinely exists -- the check that just reported clean. So the sweep
                # registers the doctor check itself, by name, and `_guard_triggers` runs it
                # on the heartbeat exactly as it runs a Chair's check: a failure reopens
                # the incident, which is the promise K-2 always made.
                guard = self._doctor_guard_exists(check)
                if guard is not None:
                    self.wconn.execute("INSERT OR REPLACE INTO guards VALUES (?,?,?,?,?)",
                                       (row["id"], f"doctor reports {check}", guard, 300, now()))
                    self.work._event("work", row["id"], None, None,
                                     f"guard registered: doctor reports {check} ({guard})")
                else:
                    # No check class is declared for this check. Record the waiver rather than
                    # leaving the warning: the sweep owns this close, so it must say why the
                    # close carries no guard, in the settings key doctor.read and the Chair's
                    # `incident waive` both read. `_put_raw` because the sweep is already inside
                    # `write_txn`, and `_put` opens its own -- "cannot start a transaction within
                    # a transaction" is how the first draft of this fix was caught.
                    self.auth._put_raw(f"incident:{row['id']}:waived",
                                       f"the doctor check `{check}` has no `[checks.class]` entry, "
                                       f"so no command-decidable guard can be registered for it; "
                                       f"`holon doctor` itself is the re-check, and this close was "
                                       f"made by the kernel's incident sweep on seeing it clean"[:400])
                out.append({"incident": row["id"], "title": row["title"], "closed": True})
        out.extend(self._resolve_run_failure_incidents())
        return out

    def _resolve_run_failure_incidents(self) -> list[dict]:
        """Close `Incident: runs keep failing on <task>` once that task is TERMINAL.

        MEASURED LIVE 2026-11-23: 163 open incidents on the Chair's board, and **91 of the 93**
        `runs keep failing` ones named a task that had since reached `failed`. The work is over --
        there is no run left to fail -- and the incident stayed open forever.

        `_resolve_incidents` above closes the doctor family, and its own docstring says why this
        matters: "an incident someone has already made obsolete stays open, so nobody reads it, and
        the next real one arrives beside a pile of closed-but-open ones." That reasoning covers this
        family exactly; the sweep simply never reached it. The incident generator keys a row per
        stuck task, so one bad afternoon leaves a hundred permanent entries.

        A guard is NOT registered here, and that is deliberate rather than an oversight: a doctor
        incident is re-checked by the doctor check that just went clean, but a run-failure incident
        is re-checked by the task itself -- when the task is terminal there is no live condition to
        guard, and registering a guard for one would fire forever on a closed work. So the waiver is
        recorded instead, which is the same escape `_resolve_incidents` uses for a check with no
        `[checks.class]` entry.
        """
        out: list[dict] = []
        with write_txn(self.wconn):
            rows = self.wconn.execute(
                "SELECT id, title FROM tasks WHERE stage IS NULL AND source='kernel' AND "
                "title LIKE 'Incident: runs keep failing on %' AND status IN "
                "('open','blocked','waiting','needs_input')").fetchall()
            for row in rows:
                ref = row["title"][len("Incident: runs keep failing on "):].strip()
                if not ref:
                    continue
                target = self.wconn.execute("SELECT status FROM tasks WHERE id=?",
                                            (ref,)).fetchone()
                if target is None:
                    # The work is gone -- completed and collected, or deleted. Either way there is
                    # nothing left to fail, which is the same close.
                    status = "gone"
                else:
                    status = target["status"]
                    # `failed` IS NOT A CLOSE, AND THAT IS THE WHOLE CORRECTION. This sweep first read
                    # `status in vocab.TERMINAL`, which includes `failed` -- and the generator above
                    # DELIBERATELY opens an incident for a work that ended `failed` with two or more
                    # failed runs ("a command that fails every night ended its work `failed` and told
                    # nobody"). So the sweep closed 91 incidents at 04:15 and the generator re-opened
                    # 84 of them at 04:42, because the work was still `failed` and still met its own
                    # condition. Closing an incident whose cause the generator keeps re-finding is not
                    # a repair, it is a loop -- and it made the board WORSE, not better.
                    #
                    # A work that ended `failed` is a record someone must read; a work that ended
                    # `done` or `cancelled`, or is gone, is a condition that no longer exists. Only
                    # the second kind is this sweep's to close.
                    if status == "failed" or status not in vocab.TERMINAL:
                        continue
                self.work._finish(self.work.get(row["id"]), "done",
                                  f"the work {ref} is {status}; no run is left to fail",
                                  actor="kernel")
                self.auth._put_raw(
                    f"incident:{row['id']}:waived",
                    f"the work {ref} this incident named is {status}, so no run is left to fail and "
                    f"there is no live condition to guard. This close was made by the kernel's "
                    f"incident sweep; the task itself is the re-check, and a guard would fire "
                    f"forever on a closed work"[:400])
                out.append({"incident": row["id"], "title": row["title"], "closed": True})
        return out

    def _doctor_guard_exists(self, check: str) -> str | None:
        """G3: the doctor check's own `[checks.class]` entry, if the Chair declared one. A guard's
        `cmd` is a check-class NAME, not a shell command -- `_guard_triggers` resolves it through
        `[checks.class]` -- so returning a doctor check's name is only honest when that name is
        a declared class. Otherwise None, and the sweep records a waiver instead of inventing a
        guard that would fail as "[checks.class.X] no longer exists"."""
        classes = (self.config.get("checks") or {}).get("class") or {}
        if check in classes:
            return check
        # A declared doctor-check guard: the Chair can author `[checks.class.doctor-<check>]`
        # for the checks that carry a command. We do not create it here -- this returns only
        # what exists.
        return None

    def _waive_unguarded_closes(self) -> list[dict]:
        """Record the waiver a doctor incident closed by hand never got.

        The close sweep leaves every close it makes either a registered guard or a recorded
        waiver. An incident a PERSON closed leaves neither, so doctor's `incident.guard` warns
        on it forever, and the warning names a command the Chair must run by hand — five times,
        for closes this mechanism had made correctly every other time. Measured live on
        2026-11-06: five such incidents (`isolation.off`, `isolation.runner`,
        `isolation.reach`, `isolation.broker`, `schedule.nowake`), all closed on 2026-10-26/27,
        all still warning.

        The re-check genuinely exists for a doctor incident — the check that just reported
        clean — which is the same reason the close sweep records a waiver when no
        `[checks.class]` names one. So the same waiver is recorded here, and only for the
        population this mechanism opened: an incident the Chair wrote by hand is the Chair's
        to waive (`holon incident waive`), not the kernel's to wave.
        """
        out = []
        with write_txn(self.wconn):
            for row in self.wconn.execute(
                    "SELECT id, title FROM tasks WHERE stage IS NULL AND source='kernel' AND status='done' AND "
                    "task_class='incident' AND title LIKE 'Incident: doctor reports %'").fetchall():
                if self.wconn.execute("SELECT 1 FROM guards WHERE work_id=?", (row["id"],)).fetchone():
                    continue
                if self.auth._get(f"incident:{row['id']}:waived"):
                    continue
                check = row["title"][len("Incident: doctor reports "):]
                self.auth._put_raw(f"incident:{row['id']}:waived",
                                   f"the doctor check `{check}` has no `[checks.class]` entry, so no "
                                   f"command-decidable guard can be registered for it; `holon doctor` itself is "
                                   f"the re-check, and this incident was closed without one (the waiver is "
                                   f"recorded by the kernel's own sweep)"[:400])
                out.append({"incident": row["id"], "title": row["title"], "waived": True})
        return out

    def waive_legacy_unguarded(self) -> list[dict]:
        """Record a waiver for EVERY closed incident that has neither a guard nor a waiver (0.5).

        The migration path for the legacy backlog: incidents closed before the atomic guard existed
        (or by a hand close) leave nothing that re-checks the fix, and doctor's `incident.guard`
        warns on each forever. A closed incident whose subject is the loop itself -- "runs keep
        failing on …", "doctor reports …" -- has no fix to guard, because the loop is the guard; the
        same reasoning `_waive_unguarded_closes` uses for the doctor family, widened to the whole
        closed population. Deterministic and idempotent: a second run finds nothing to waive.
        """
        out: list[dict] = []
        with write_txn(self.wconn):
            for row in self.wconn.execute(
                    "SELECT id, title FROM tasks WHERE status='done' AND task_class='incident' "
                    "AND stage IS NULL").fetchall():
                if self.wconn.execute("SELECT 1 FROM guards WHERE work_id=?", (row["id"],)).fetchone():
                    continue
                if self.auth._get(f"incident:{row['id']}:waived"):
                    continue
                self.auth._put_raw(
                    f"incident:{row['id']}:waived",
                    "legacy unguarded close: waived in bulk by `holon incident waive-legacy`; the "
                    "mechanism that opened the incident is its own re-check"[:400])
                out.append({"incident": row["id"], "title": row["title"]})
        return out

    def incident_key(self, title: str) -> str:
        """The identity of an incident's CAUSE, for the dedupe check (2026-11-14).

        `_incident_open` compared titles byte for byte, so anything that changed the wording opened
        a second incident for a cause that already had one. Measured on the live instance: every
        large cluster was exactly doubled -- 415 `Incident: runs keep failing on X` beside 415
        `research: Incident: runs keep failing on X` for the same job, 406 beside 406, 124 beside
        124. A department prefix is a routing label, not a different cause, and so is the kind
        label `Incident: `. Key on what is left.

        This is the dedupe key only. The stored title is unchanged: it is what the Chair reads, and
        the prefix is how the board groups an incident under its department.
        """
        k = (title or "").strip()
        # a leading single-token slug ("research: ", "isolation.secrets: ") is a routing label; a
        # head with a space in it is part of the sentence and stays. The slug comes first, because
        # the kind label can sit behind it ("research: Incident: runs keep failing on X").
        head, sep, rest = k.partition(": ")
        if sep and head and " " not in head:
            k = rest
        for label in ("Incident: ",):
            while k.startswith(label):
                k = k[len(label):]
        return " ".join(k.split()).lower()

    def _incident_open(self, title: str) -> bool:
        """One open incident per CAUSE. The key is normalised (`incident_key`): an exact title
        match let a prefix change double the stream, which the live instance still shows in its
        history -- 415 incidents under one title and 415 under the same title with `research: `
        in front."""
        key = self.incident_key(title)
        live = ("blocked", "open", "waiting", "needs_input")
        for row in self.wconn.execute("SELECT title FROM tasks WHERE "
                                      "task_class='incident' AND status IN (?, ?, ?, ?)", live):
            if self.incident_key(row["title"]) == key:
                return True
        return False

    def _incident_open_title(self, title: str) -> bool:
        return bool(self.wconn.execute("SELECT 1 FROM tasks WHERE stage IS NULL AND title=? AND status IN "
                                       "('blocked','open','waiting','needs_input')", (title,)).fetchone())

    def _resolve_failure_incidents(self) -> list[dict]:
        """Close a "runs keep failing on <task>" incident whose task stopped failing.

        The doctor incidents close when their check reports clean (`_resolve_incidents`); a
        run-failure incident is a different title population and had no such rule, so the live
        board on 2026-11-06 carried **eight** of them open, three of them naming tasks whose
        research stage had already finished. An incident a run recovered stays open, nobody
        reads it, and the next real one arrives beside a pile of closed-but-open ones — the
        same lie `_resolve_incidents` records, one layer over.

        The rule names its trigger: the incident closes when the stage it names has RECOVERED —
        its last run did not fail or expire, or the stage itself is finished. A stage that is
        still failing has a failed run as its latest one and keeps its incident. (The first
        draft asked instead whether any run had failed SINCE the incident opened, which closed
        every incident the moment it was opened — the failures that opened it all came before.
        A rule that closes an incident at birth is not a rule.) It goes through `Work._set`, so
        the close is hash-chained like every other status change (law 4).
        """
        out = []
        with write_txn(self.wconn):
            rows = self.wconn.execute(
                "SELECT id, title, created_at FROM tasks WHERE source='kernel' AND "
                "task_class='incident' AND title LIKE 'Incident: runs keep%' AND status IN "
                "('open','blocked','waiting','needs_input')").fetchall()
            for row in rows:
                ref = (re.findall(r"runs keep (?:failing|dying) on (\S+)", row["title"]) or [None])[0]
                if not ref:
                    continue
                # The title names the JOB that keeps failing (an older title named the stage;
                # the stage's parent is the job, so both are read the same way). The job
                # recovers when its latest live stage's last run is not a failure.
                job = self._incident_job(ref)
                recovered = True if job is None else not self._incident_still_failing(job)
                if not recovered:
                    continue
                self.work._finish(self.work.get(row["id"]), "done", "the stage that was failing recovered",
                                  actor="kernel")
                out.append({"incident": row["id"], "title": row["title"], "closed": True})
        return out

    def _mint_admission(self) -> tuple[int, int]:
        """(cooldown hours, mints per cause per 24h) from `[healing]`; 0 turns a bound off.

        Read live from the running kernel's config on every mint, never cached at boot: the
        supervisor holds its config for the daemon's life, so a config-only re-size that needs
        no restart must still take effect in the NEXT tick's sweep — the v11 lesson (`holon.toml`
        edited after boot changed nothing observable until a restart)."""
        h = (self.config.get("healing") or {})
        return (int(h.get("incident_mint_cooldown_h", 0) or 0),
                int(h.get("incident_mints_per_cause_per_day", 0) or 0))

    def _mint_suppressed(self, title: str) -> bool:
        """Per-generator admission at the mint (package item 6, 2026-12-16).

        MEASURED LIVE 2026-12-15/16: incident roots minted at 353/h peak, and one subject
        re-minted 29 times in 3h / 297 in 24h. `_incident_open` dedupes only against OPEN
        incidents, and the resolvers close an incident the moment its condition reads
        recovered — so a still-failing subject re-mints on the next sweep, forever. The
        admission therefore persists ACROSS closure, keyed on the cause (`incident_key`):

        - COOLDOWN: no new incident for a cause within `incident_mint_cooldown_h` of the
          last mint for that cause (live or closed — the ledger row is the memory).
        - DAILY CAP: no more than `incident_mints_per_cause_per_day` mints for one cause
          in the trailing 24h, counted from the same ledger.

        Every suppression is COUNTED in `settings` (`mint_suppressed:<key>`,
        `mint_suppressed_total`) so the bound stays visible instead of silent — a mint that
        never happened must still be readable, or nobody can tell a quiet estate from a
        blind one. `_incident` calls this inside its `write_txn`, so the check and the
        insert share one lock exactly as the dedupe does. 0 on either bound turns it off
        (the file's convention for an unnamed window); both off is the pre-2026-12-16 shape.
        """
        cooldown_h, per_day = self._mint_admission()
        if not cooldown_h and not per_day:
            return False
        key = self.incident_key(title)
        now_s = now()
        reason = None
        if cooldown_h:
            last = self._setting(f"mint_last:{key}")
            if last:
                age_h = (datetime.now(timezone.utc)
                         - datetime.fromisoformat(last.replace("Z", "+00:00"))).total_seconds() / 3600.0
                if age_h < cooldown_h:
                    reason = "cooldown"
            elif self._closed_incident_in_cooldown(key, cooldown_h):
                reason = "cooldown"
        if reason is None and per_day:
            raw = self._setting(f"mint_ledger:{key}") or "[]"
            try:
                stamps = [t for t in json.loads(raw)
                          if (datetime.now(timezone.utc)
                              - datetime.fromisoformat(str(t).replace("Z", "+00:00"))).total_seconds() < 86400]
            except (ValueError, TypeError):
                stamps = []
            if len(stamps) >= per_day:
                reason = "daily-cap"
        if reason is not None:
            self.wconn.execute(
                "INSERT INTO settings(key, value) VALUES (?, ?)"
                " ON CONFLICT(key) DO UPDATE SET value=CAST(value AS INTEGER)+1",
                (f"mint_suppressed:{key}", "1"))
            self.wconn.execute(
                "INSERT INTO settings(key, value) VALUES ('mint_suppressed_total', ?)"
                " ON CONFLICT(key) DO UPDATE SET value=CAST(value AS INTEGER)+1",
                ("1",))
            return True
        # Admitted: stamp the cause's mint memory before the caller's insert lands, so the
        # next sweep sees this mint even if the incident closes within the hour.
        self.wconn.execute("INSERT OR REPLACE INTO settings VALUES (?, ?)",
                           (f"mint_last:{key}", now_s))
        if per_day:
            try:
                stamps = [t for t in json.loads(self._setting(f"mint_ledger:{key}") or "[]")
                          if (datetime.now(timezone.utc)
                              - datetime.fromisoformat(str(t).replace("Z", "+00:00"))).total_seconds() < 86400]
            except (ValueError, TypeError):
                stamps = []
            stamps.append(now_s)
            self.wconn.execute("INSERT OR REPLACE INTO settings VALUES (?, ?)",
                               (f"mint_ledger:{key}", json.dumps(stamps)))
        return False

    def _closed_incident_in_cooldown(self, key: str, cooldown_h: int) -> bool:
        """True if any closed/cancelled incident with this cause key was updated within `cooldown_h`."""
        if not cooldown_h:
            return False
        cutoff = (datetime.now(timezone.utc) - timedelta(hours=cooldown_h)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        for row in self.wconn.execute(
                "SELECT title, updated_at, created_at FROM tasks WHERE stage IS NULL "
                "AND task_class='incident' AND status NOT IN ('blocked','open','waiting','needs_input') "
                "AND coalesce(updated_at, created_at) > ?", (cutoff,)):
            if self.incident_key(row["title"]) == key:
                return True
        return False

    def _incident(self, title: str, intent: str, source: str = "") -> dict | None:
        # Phase 8B: when control_plane is enabled, route failures into the fingerprinted
        # `immune_incidents` ledger and suppress raw work.db Incident: spam unless escalated to ceo.
        from holon.execution import plane_bridge as _pb
        if _pb.is_control_plane_enabled(self.config):
            _inc = _pb.record_kernel_incident(
                self._immune_repo(title, source), title, intent,
                _pb.immune_db_path(self.home.root), source=source)
            if _inc is not None:
                if _inc.get("owner_altitude") != "ceo":
                    return {
                        "immune_incident": _inc["id"],
                        "action": _inc.get("action"),
                        "hit_count": _inc.get("hit_count", 1),
                        "title": title,
                    }
                title = f"Incident: [CEO cluster {_inc['cause_hash'][:8]}] {title}"
        dept = self.config["healing"]["incident_dept"]
        try:
            self.org.dept(dept)
        except LookupError:
            dept = EXECUTIVE
        # THE DEDUPE CHECK AND THE INSERT MUST BE ONE TRANSACTION. `_incident_open` reads, then
        # `add_work` writes, and between them another process can do the same thing: two writers
        # both see no open incident for a cause and both open one. MEASURED LIVE 2026-11-24: every
        # doctor run that found `code.dirty` on 2026-11-23 opened TWO incidents, 7-21 ms apart --
        # `Incident: doctor reports code.dirty` and `research: Incident: doctor reports code.dirty`
        # -- four times that day. `incident_key` already normalises the two titles to one key, so
        # this was not a wording drift; it was a race.
        #
        # `write_txn` is BEGIN IMMEDIATE, so the second writer blocks until the first has
        # committed and then sees its row. That is the whole fix: the read and the write share one
        # lock, which is what `write_txn`'s own docstring says it is for.
        with write_txn(self.wconn):
            if self._incident_open(title):
                return None
            if self._mint_suppressed(title):
                return None
            # `_add_work`, not `add_work`: the public one opens its own transaction and nesting it
            # inside this one raises "cannot start a transaction within a transaction". The
            # private one is the same body without the wrapper, and the wrapper is what this
            # method is now supplying.
            w = self.work._add_work(title, intent, dept=dept, source="kernel", requested_by="kernel",
                                    priority=1, task_class="incident",
                                    acceptance="the cause is fixed and the failing path works again")
        return {"incident": w["id"], "title": title}

    @staticmethod
    def _like_literal(text: str) -> str:
        """`text` for a LIKE comparison, with its own wildcards escaped.

        The recurring-finding marker is matched inside free text written by the kernel, and a cause
        whose title contains `%` or `_` would otherwise match every repair ever opened.
        """
        return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")

    def _recurring_findings(self) -> list[dict]:
        """The Agape -> Eros edge (item #4 of docs/design/2026-11-18-the-two-drives-in-tandem.md).

        An integrity finding opened an incident; the incident closed when the symptom went away; and
        nothing structural was learned. So the same cause came back, opened another incident, and
        closed again -- each cycle buying a body to say the same thing, which is the exact waste the
        breach path was already fixed for, one level down.

        When one CAUSE has opened `incident_repeat_threshold` incidents, the recurrence is no longer
        news about a task: it is evidence that nothing in the system changes when this happens. So the
        third occurrence opens repair work instead of a fourth incident.

        **WHAT THIS IS NOT.** It was labelled "the Agape -> Eros edge" (item #4 of
        `docs/design/2026-11-18-the-two-drives-in-tandem.md`), and the label was wrong. That record's
        own verb table (line 62) puts `repair` under **Agape** -- audit, quarantine, supersede, expire,
        prune, repair -- while Eros owns vary, assay, graft, promote, rollback. This loop opens
        `task_class='repair'` on the `repair` stage, so it stays inside Agape: it is a recurrence
        breaker, and a good one, but no act of creation happens here and nothing is added to Eros's
        ledger. Measured by a fresh-context review, 2026-11-19, which read the table rather than the
        label; see `research/audits/context-pack-2026-11-19-round2-aos/ROUND-REVIEW.md` V4.

        Whether the edge should instead open a `variation` (a Differentia row with an Assay) is a
        design decision, not a comment fix, and it is filed for the operator rather than taken here:
        re-pointing the queue changes what the loop creates and what the ledger measures.

        Deduped on the cause itself: a repair whose intent carries this cause's marker is not opened
        twice, and the marker is matched with its wildcards escaped so a `%` in a title cannot match
        every repair in the department.
        """
        threshold = int(self.config["healing"].get("incident_repeat_threshold", 3) or 0)
        if threshold <= 0:
            return []
        live = ("blocked", "open", "waiting", "needs_input")
        by_cause: dict[str, list[dict]] = {}
        for row in self.wconn.execute(
                "SELECT id, title, dept_id, created_at, status FROM tasks WHERE stage IS NULL "
                "AND task_class='incident' ORDER BY created_at"):
            by_cause.setdefault(self.incident_key(row["title"]), []).append(dict(row))
        out = []
        for key, rows in by_cause.items():
            if len(rows) < threshold:
                continue
            # AN ESCALATION MUST NOT BE BLOCKED BY THE CONDITION IT EXISTS TO FOLLOW.
            # THE DEFECT, MEASURED LIVE 2026-11-23: this list holds every incident for the cause,
            # INCLUDING the live one that pushed it over the threshold -- so the guard below ("a
            # live incident exists, so the recurrence has been reported") refused the escalation for
            # exactly the causes that had earned one. 7 causes sat at 3+ closed incidents with a live
            # 8th, each silently refused, and the run-failure generator kept re-opening for jobs whose
            # last failure was ELEVEN DAYS ago: 60 of the instance's 84 open run-failure incidents
            # rested on a failure older than a week, while the mechanism meant to break the cycle
            # refused to fire because the cycle was still running.
            #
            # The threshold loop below (`each cycle buying a body to say the same thing`) is the whole
            # purpose of this method: the live incident is not a reason to stay quiet, it is the
            # evidence that nothing changed last time.
            #
            # What replaces it: a cause escalates when it has enough PRIOR incidents, so only the
            # already-closed ones are counted and a live one is neither counted nor blocking.
            closed = [r for r in rows if r["status"] not in live]
            if len(closed) < threshold:
                continue
            # AND THE LIVE INCIDENT IS SUPERSEDED, NOT A BAR. This is the second half of the same
            # fix: `_incident_open` answers "is this cause already reported", and for a cause past
            # its threshold the answer must not be a reason to keep reporting it as a fresh
            # incident. The escalation IS the report, one level up.
            if self._incident_open(rows[-1]["title"]) and len(closed) < threshold:
                continue
            marker = f"recurring cause: {key}"
            pending = self.wconn.execute(
                "SELECT 1 FROM tasks WHERE stage IS NULL AND task_class='repair' "
                "AND status IN (?, ?, ?, ?) AND intent LIKE ? ESCAPE '\\'",
                [*live, f"%{self._like_literal(marker)}%"]).fetchone()
            if pending:
                continue
            cooldown_h, _ = self._mint_admission()
            if cooldown_h:
                cutoff = (datetime.now(timezone.utc) - timedelta(hours=cooldown_h)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
                recent_repair = self.wconn.execute(
                    "SELECT 1 FROM tasks WHERE stage IS NULL AND task_class='repair' "
                    "AND status NOT IN (?, ?, ?, ?) AND coalesce(updated_at, created_at) > ? "
                    "AND intent LIKE ? ESCAPE '\\'",
                    [*live, cutoff, f"%{self._like_literal(marker)}%"]).fetchone()
                if recent_repair:
                    continue
            dept = rows[-1]["dept_id"] or EXECUTIVE
            # SUPERSEDE THE LIVE INCIDENT. Opening repair work beside an open incident for the same
            # cause would leave the operator two live items for one problem -- the recurrence is the
            # SAME cause reported twice, at two levels. Closing it says so, and says where it went.
            for _r in rows:
                if _r["status"] in live:
                    self.work._set(_r["id"], "cancelled",
                                   f"superseded: this cause has opened {len(closed)} incidents; the "
                                   f"recurrence is now repair work, not a fresh incident", "kernel")
            # A RECURRING FINDING MUST NOT OPEN A STAGE ITS OWN DEPARTMENT CANNOT PERFORM.
            # MEASURED LIVE 2026-11-23: the department is inherited from the incidents, and the
            # incidents inherit it from `healing.incident_dept` -- `"executive"`, whose bylaws
            # declare a `charter` slot holding `steward`, the only role that reaches `repair`. That
            # slot was EMPTY (Ava head+planner, Uma researcher, Vik verifier), so this generator
            # added a `repair` stage inside the only department that could not perform one: 23 of
            # them, all `task_class='repair'`, all `ready`, none claimable.
            #
            # Nothing refused, because both the config value and the department validated.
            # `lint`'s `pack_names` resolves the VALUE to a real department (that is how the old
            # `"it"` default was caught), but a name that resolves is not a target that works --
            # it cannot ask whether the department can staff the stage.
            #
            # So the work still opens -- silence would be worse, and the clause this serves is
            # "every refusal explained" -- but its intent NAMES THE MISSING SLOT, so the finding
            # carries its own remedy instead of waiting for someone to re-derive this.
            _st = None
            try:
                _st = self.org.staffing(dept)
            except Exception:
                pass                       # a department we cannot read is not one we second-guess
            # FILLED slots only. A slot DECLARES its roles whether or not anyone holds them, so
            # unioning every slot's roles answers "could this department do it if fully staffed" --
            # which is the question that let all 23 through. `staffing()` already computes `ok` per
            # slot; the reach is what the department can do TODAY.
            _reach: set[str] = set()
            for _slot in (_st or {}).get("slots", []):
                if not _slot.get("ok"):
                    continue
                for _role in _slot.get("roles", []):
                    _reach |= set(vocab.ROLE_STAGES.get(_role, ()))
            _note = "" if not _st or "repair" in _reach else (
                f" NOBODY IN {self.org.dept(dept)['slug'].upper()} CAN PERFORM 'repair': its profile "
                f"declares no filled `steward` slot, so this stage has no claimant and will wait. "
                f"Fill it (`holon hr hire` / `holon hr reassign --roles steward`), or re-point "
                f"[healing] incident_dept at a department that has one.")
            with write_txn(self.wconn):
                w = self.work._add_work(
                    f"Recurring finding: {rows[-1]['title'][:120]}",
                    f"This cause has opened {len(rows)} incidents. Each one closed when the symptom "
                    f"went away and nothing structural changed, so it came back.\n"
                    f"{marker}\n{_note}\n"
                    "Find what should change so it stops recurring: a rule, a check, a brief line, a "
                    "guard -- something that makes the next occurrence impossible rather than "
                    "explained again.",
                    dept=dept, source="kernel", requested_by="kernel", task_class="repair", expand=False)
                self.work._add_stage(w, "repair", [])
            out.append({"recurring_finding": w["id"], "cause": key, "occurrences": len(rows),
                        "dept": self.org.dept(dept)["slug"] if dept else None})
        return out

    # ── the Branch E intake: stated shortfalls, and the experiments opened against them ──
    def _evolution_intake(self) -> list[dict]:
        """Item #5 of docs/design/2026-11-18-the-two-drives-in-tandem.md: Eros's intake.

        `_recurring_findings` is the Agape -> Eros edge -- an integrity finding that keeps recurring
        becomes work. This is the other drive's front door. It reads the shortfalls the organization
        has ALREADY stated (a metric breach, a repeated manual workaround, a proposal a body routed
        to its steward, an objective that has stopped moving), records them in the variation ledger
        so that "stated, and nobody experimented against it" is a NUMBER rather than an impression,
        and opens an experiment against the ones that have none.

        THREE RULES, and each is a cost decision rather than a judgement call:

          It does not open a second remediation. A department with a live `repair`, `retro` or
          `incident` work already has somebody looking at its deficiencies; a second body is the
          duplicate `_department_retros` was fixed for. Exploration happens where repair load is LOW
          -- which is the arbiter's rule from §4.1 written as a predicate rather than as a budget.

          It does not re-open on unchanged evidence. A shortfall is experimented against once. A
          LATER experiment needs `[cadence] evolution_retry_days`, which is 0 (off) by default: the
          machinery ships and the Chair names the number, the same convention every retention window
          in this repo uses. Until it is set, a shortfall with one failed experiment stays
          experimented, and the promotion gate keeps refusing for the honest reason -- not enough
          independent successes -- rather than for a structural one.

          It adopts, it does not invent. The dimension and the surface come from the steward's own
          repair actions: `contract.py` gives a repair's action `dimension` and `surface` so that
          "every proposal names the dimension it opens and the surface it will add" is a FIELD rather
          than a hope. A repair that names neither produces no variation, which is a real outcome.

        Then the terminal step: every variation whose experiment has closed and that nobody has
        measured gets an Assay over `metrics()`' own numbers, in the windows either side of the
        experiment. A variation whose after window has too few samples is recorded INCOMPLETE and
        re-measured once its window fills; until then the first gate refuses to retain it and says
        which side was short.
        """
        from holon.execution import variation

        # A cadence, not a per-tick run, for the reason `_lint_health` gives: a loop whose whole
        # twenty-pack rubric ran on every heartbeat cost 34s -> over ten minutes, and the suite is
        # how that was found. The intake's sources cost a `metrics()` pass per department, which
        # `_department_retros` already pays on every tick.
        every = int(self.config["cadence"].get("evolution_intake_every_min", 60) or 0)
        last = self._setting("intake_ts")
        if not every or (last and last > (datetime.now(timezone.utc) - timedelta(minutes=every))
                         .strftime("%Y-%m-%dT%H:%M:%S.%fZ")):
            return []
        got = variation.collect(self)
        # THE STAMP GOES DOWN AFTER THE RECORDS, NOT BEFORE THEM. It was written here, between
        # `collect()` and `record()`, so a `record` that raised -- it refuses a shortfall with no
        # key or statement -- left the stamp already committed and the WHOLE intake was skipped for
        # `evolution_intake_every_min`: the stated shortfall was never recorded and the ledger read
        # as "nothing new was stated". `_backup` had the same shape (round 278); this is the other
        # one. And the records share ONE transaction rather than one each, which at the assumed
        # load was ~600 write transactions per run.
        rows = []
        with write_txn(self.wconn):
            for s in got["shortfalls"]:
                rows.append(variation.record(self, s))
            # AND TAKE AWAY WHAT NO SOURCE STATES. The intake only ever ADDED, so the table was a
            # snapshot of every shortfall ever seen: MEASURED LIVE 2026-11-26, the ledger held 582
            # rows written in a single 2026-11-18 burst (the cadence has been off since -- it is the
            # only one in BYLAWS §6 that is), while the intake's own readers, run against the same
            # live instance, said 862 -- and disagreed in BOTH directions. 390 rows no reader stated
            # any more (380 of the 386 proposal rows are ALREADY ACKED: the body answered and the
            # row still says the gap is open), and 651 rows the readers state that were never
            # recorded. Two of the six sources had never once produced a row. The Chair reading
            # `holon status` saw a number composed mostly of work that already happened.
            #
            # A RETIRED SHORTFALL IS NOT DELETED. It leaves `open` -- which is what
            # `unexperimented` counts -- and keeps its history. A shortfall that already carries an
            # EXPERIMENT is left alone entirely: an experiment is fact, and the reconciliation must
            # not erase it by retiring the row around it. The reconciliation runs in the same
            # transaction as the records, so a crash leaves the ledger exactly as it was.
            stated = {s["key"] for s in got["shortfalls"]}
            for old in variation.shortfalls(self, state=vocab.SHORTFALL_OPEN):
                if old["key"] in stated:
                    continue
                if self.wconn.execute("SELECT 1 FROM differentia WHERE shortfall=? LIMIT 1",
                                      (old["key"],)).fetchone():
                    continue
                self.wconn.execute("UPDATE shortfalls SET state=? WHERE key=?",
                                   (vocab.SHORTFALL_RETIRED, old["key"]))
            self.wconn.execute("INSERT OR REPLACE INTO settings VALUES ('intake_ts', ?)", (now(),))
        adopted = [self._adopt_variations(r) for r in rows]
        opened = [self._open_experiment(r) for r in rows if self._experiment_due(r)]
        assayed = [variation.assay(self, t["id"]) for t in variation.trials(self)
                   if variation.assay_due(self, t)]
        if not (opened or assayed or any(adopted)):
            return []
        return [{"evolution_intake": {
            "stated": len(rows), "opened": [w["id"] for w in opened if w],
            "variations": [v["id"] for vs in adopted for v in vs],
            "assayed": [a["id"] for a in assayed], "unmeasured": got["unmeasured"]}}]

    def _efficiency_audit(self) -> list[dict]:
        """The proactive half of self-upgrade: healthy automations that waste tokens or over-poll.

        The reactive loops (`_playbook_refinements`, `_skill_refinements`) only see FAILURE
        evidence. This one reads the healthy side on `[cadence] efficiency_audit_every_h`:
        token-cost outliers open bounded `efficiency-optimize` tasks, zero-delta recurring
        schedules back their cadence off (and restore it when work arrives), and every verified
        skill/playbook change is judged after `upgrade_measure_h` — a regression reverts the
        files, re-bumps the version, and quarantines the artifact. The `cap graduate` intake
        rides the same loop on its own `[cadence] graduate_sweep_every_h`, feeding
        `merge-audit list` and never merging. Both stamps live in settings like every other
        cadence here, and each part is capped per cycle so the audit cannot spend runaway tokens.
        """
        from holon.execution import efficiency

        out: list[dict] = []
        now = datetime.now(timezone.utc)
        every_h = float((self.config.get("cadence") or {}).get("efficiency_audit_every_h", 6) or 0)
        if every_h > 0:
            last = self._setting("efficiency_ts")
            if not last or last <= (now - timedelta(hours=every_h)).strftime(
                    "%Y-%m-%dT%H:%M:%S.%fZ"):
                rep = efficiency.audit(self, now=now)
                with write_txn(self.wconn):
                    self.wconn.execute("INSERT OR REPLACE INTO settings VALUES ('efficiency_ts', ?)",
                                       (now.strftime("%Y-%m-%dT%H:%M:%S.%fZ"),))
                if any(rep.values()):
                    out.append({"efficiency": rep})
        g_every_h = float((self.config.get("cadence") or {}).get(
            "graduate_sweep_every_h", 168) or 0)
        if g_every_h > 0:
            last = self._setting("graduate_ts")
            if not last or last <= (now - timedelta(hours=g_every_h)).strftime(
                    "%Y-%m-%dT%H:%M:%S.%fZ"):
                rep = efficiency.graduate_sweep(self)
                with write_txn(self.wconn):
                    self.wconn.execute("INSERT OR REPLACE INTO settings VALUES ('graduate_ts', ?)",
                                       (now.strftime("%Y-%m-%dT%H:%M:%S.%fZ"),))
                if rep.get("queued"):
                    out.append({"graduate": rep})
        # The merge-audit auditor rides its own cadence (`[cadence] merge_audit_every_h`,
        # daily by default): it decides pending `kind: graduation` reviews — approve with
        # instance-local skill promotion, reject noise, hold kernel-core — so the queue the
        # sweep feeds does not pile up ahead of a human. Critical merges (kind != graduation)
        # are untouched: those stay the Chair's.
        m_every_h = float((self.config.get("cadence") or {}).get(
            "merge_audit_every_h", 24) or 0)
        if m_every_h > 0:
            last = self._setting("merge_audit_ts")
            if not last or last <= (now - timedelta(hours=m_every_h)).strftime(
                    "%Y-%m-%dT%H:%M:%S.%fZ"):
                from holon.execution import graduation
                rep = graduation.audit(self)
                with write_txn(self.wconn):
                    self.wconn.execute("INSERT OR REPLACE INTO settings VALUES ('merge_audit_ts', ?)",
                                       (now.strftime("%Y-%m-%dT%H:%M:%S.%fZ"),))
                if any(rep.values()):
                    out.append({"merge_audit": {k2: len(v) for k2, v in rep.items()}})
        # Bounded earned demotions (`[governance] authority_demote_ttl_h`): an expired
        # per-class `demoted:` row stops shadowing the approver's `*` ceiling, and the ready
        # approvals it was holding re-derive to the authority that now applies.
        ttl_h = float((self.config.get("governance") or {}).get("authority_demote_ttl_h", 0) or 0)
        if ttl_h > 0:
            expired = self.org.sweep_authority(ttl_h)
            if expired:
                moved = self.reroute_approvals(actor="kernel")
                out.append({"authority_expired": expired, "rerouted": len(moved)})
        # Policy-gated internal approvals (`[governance] internal_approve_*`): routine plans at
        # or under the grade ceiling inside the named classes are decided by the policy, with
        # `policy:internal_approve` as the recorded decider — the same escape
        # `operation_auto_approve` uses. Anything that would arm an operation, split a
        # decomposition, or carry an `apply` payload is held for a person: auto-approving those
        # would bypass the gate the payload exists to pass through.
        gov = self.config.get("governance") or {}
        max_grade = int(gov.get("internal_approve_max_grade", 0) or 0)
        classes = list(gov.get("internal_approve_classes") or [])
        # Hourly, like every other sweep in this function: `_efficiency_audit` itself runs
        # every tick, and an ungated decide loop would spend the whole ready queue in minutes.
        ia_due = not self._setting("internal_approve_ts") or self._setting(
            "internal_approve_ts") <= (now - timedelta(hours=1)).strftime(
            "%Y-%m-%dT%H:%M:%S.%fZ")
        if max_grade > 0 and classes and ia_due:
            with write_txn(self.wconn):
                self.wconn.execute("INSERT OR REPLACE INTO settings VALUES ('internal_approve_ts', ?)",
                                   (now.strftime("%Y-%m-%dT%H:%M:%S.%fZ"),))
            marks = ",".join("?" * len(classes))
            rows = self.wconn.execute(
                "SELECT id, grade, coalesce(task_class,'*') AS tc FROM tasks "
                "WHERE stage='approve' AND status='ready' AND grade<=? "
                f"AND coalesce(task_class,'*') IN ({marks}) ORDER BY grade, created_at",
                [max_grade, *classes]).fetchall()
            decided = 0
            scanned = 0
            for r in rows:
                if decided >= 25:
                    break  # bounded decisions per cycle, not a bounded scan
                scanned += 1
                try:
                    plan = self.work.plan_for_approval(r["id"])
                    body = (plan.get("output") or {}).get("body") or {}
                    if body.get("apply") or body.get("command") or body.get("cron") \
                            or body.get("kind") == "decompose":
                        continue
                    self.decide(r["id"], "approve",
                                f"auto-approved by [governance] internal_approve: "
                                f"G{r['grade']} {r['tc']} inside the pre-authorized classes",
                                decider="policy:internal_approve")
                    decided += 1
                except Exception:
                    continue  # a row that cannot be decided stays for its approver
            if decided:
                out.append({"internal_approve": decided, "scanned": scanned,
                            "skipped_payload": max(0, scanned - decided)})
        # The unreflective-loop sensor (`[cadence] stagnation_every_h`): departments with
        # declared objectives whose recurring work keeps firing with zero verified progress
        # escalate — a synthesis task opens and a Tier-1 briefing row queues.
        s_every_h = float((self.config.get("cadence") or {}).get("stagnation_every_h", 24) or 0)
        if s_every_h > 0:
            last = self._setting("stagnation_ts")
            if not last or last <= (now - timedelta(hours=s_every_h)).strftime(
                    "%Y-%m-%dT%H:%M:%S.%fZ"):
                rep = efficiency.stagnation_scan(self, now=now)
                with write_txn(self.wconn):
                    self.wconn.execute("INSERT OR REPLACE INTO settings VALUES ('stagnation_ts', ?)",
                                       (now.strftime("%Y-%m-%dT%H:%M:%S.%fZ"),))
                if rep.get("stagnant") or rep.get("escalated"):
                    out.append({"stagnation": rep})
        return out

    def _efficiency_quarantined(self, slug: str, name: str) -> bool:
        """Whether the upgrade guard's cooldown still covers this artifact (refinement skips it)."""
        from holon.execution import efficiency
        return efficiency._quarantined(self, slug, name)

    def _repair_in_flight(self, row: dict) -> bool:
        """Whether this shortfall's department already has somebody remediating it.

        The predicate behind "exploration happens where repair load is low". One query, answered
        from the queue the other loops write to, so the intake cannot become a second source of
        duplicate repair work.
        """
        live = ("blocked", "open", "waiting", "needs_input")
        dept = row.get("dept_id")
        if not dept:
            return False
        marks = ",".join("?" * len(live))
        return self.wconn.execute(
            f"SELECT 1 FROM tasks WHERE dept_id=? AND status IN ({marks}) AND task_class IN "
            f"('repair','retro','incident') LIMIT 1", [dept, *live]).fetchone() is not None

    def _experiment_due(self, row: dict) -> bool:
        """Whether an experiment should be opened against this shortfall now.

        Four refusals, in order: it is retired; the department already has repair in flight; the
        experiment already opened against it has not reported yet; or it has been experimented
        against and `[cadence] evolution_retry_days` is 0 (the default), which is the honest answer
        -- one experiment per shortfall until the operator says a shortfall is worth retrying.
        """
        from holon.execution import variation

        if row["state"] == vocab.SHORTFALL_RETIRED or self._repair_in_flight(row):
            return False
        trials = variation.trials(self, row["key"])
        live = row.get("work_id") and (self.work.get(row["work_id"]) or {}).get("status") \
            not in vocab.TERMINAL
        if not trials:
            return not live
        if any(t["state"] in (vocab.DIFFERENTIA_RETAINED, vocab.DIFFERENTIA_GRAFTED) for t in trials):
            return False                           # it worked: nothing to retry
        retry = int(self.config["cadence"].get("evolution_retry_days", 0) or 0)
        if retry <= 0 or live:
            return False
        closed = [t["closed_at"] for t in trials if t["closed_at"]]
        if not closed:
            return False
        cutoff = _since_days(retry)
        return max(closed) < cutoff

    def _open_experiment(self, row: dict) -> dict | None:
        """Open the repair work that will try something against a stated shortfall.

        The work's intent carries the shortfall's marker, so the intake can recognise the experiment
        it opened when the body reports; the dimension and the surface are the body's to name, in
        the actions the contract gives it for exactly that.
        """
        from holon.execution import variation

        dept = row.get("dept_id")
        if not dept:
            return None                     # a shortfall with no department has no queue to open in
        marker = f"{variation.MARKER}{row['key']}"
        with write_txn(self.wconn):
            w = self.work._add_work(
                f"Experiment: {row['statement'][:120]}",
                f"A stated shortfall has no experiment against it.\n{marker}\n{row['statement']}\n"
                "Try ONE thing against it, and name in each action the dimension it opens and the "
                "surface it will add: the ledger records what was tried, and the assay measures this "
                "department's own numbers before and after.",
                dept=dept, source="kernel", requested_by="kernel", task_class="repair", expand=False)
            self.work._add_stage(w, "repair", [])
        variation.link_experiment(self, row["key"], w["id"])
        return self.work.get(w["id"])

    def _adopt_variations(self, row: dict) -> list[dict]:
        """Turn a closed experiment's actions into variations -- the Differentia's rows.

        Each action that names a `dimension` and a `surface` becomes one variation, with the
        experiment work it came from and what that work cost. An action that names neither is
        ordinary remediation and produces no variation, which is the honest answer rather than a
        guessed dimension.
        """
        from holon.execution import variation

        work = self.work.get(row["work_id"]) if row.get("work_id") else None
        if work is None or work["status"] not in vocab.TERMINAL:
            return []
        seen = {(t["work_id"], t["dimension"], t["surface"])
                for t in variation.trials(self, row["key"])}
        out = []
        for action in self._repair_actions(work["id"]):
            if not (action.get("dimension") and action.get("surface")):
                continue
            if (work["id"], action["dimension"], action["surface"]) in seen:
                continue
            seen.add((work["id"], action["dimension"], action["surface"]))
            t = variation.open_trial(self, row["key"], dimension=action["dimension"],
                                     surface=action["surface"], work_id=work["id"])
            cost = variation.trial_cost(self, work["id"])
            variation.close_trial(self, t["id"], runs=cost["runs"], tokens=cost["tokens"],
                                  cost=cost["cost"])
            out.append(variation.get_trial(self, t["id"]))
        return out

    def _repair_actions(self, work_id: str) -> list[dict]:
        """The actions on a repair's finished stage, as the body wrote them."""
        done = self.work.stages(work_id, "repair", "done")
        if not done:
            return []
        out = self.work.output(done[-1]["id"])
        body = (out or {}).get("body") or {}
        return [a for a in (body.get("actions") or []) if isinstance(a, dict)]

    def _lint_health(self) -> list[dict]:
        """G2: run the rubric on the heartbeat and open one incident per failing RULE.

        `holon lint` is this repo's own law and nothing ran it on a cadence -- it was a gate a human
        or CI remembered to invoke, which is not a sensor. The cost is measured, not hypothetical:
        this session shipped a migration the vocabulary did not declare, a ledger row naming a test
        that did not exist, and a config key with no BYLAWS row, and the heartbeat ran clean through
        all three because nothing was looking at the tree.

        One incident per rule rather than per finding, because the incident dedupe is keyed on a
        normalised title and a rule with forty findings is one cause with one owner. Warnings are
        not errors and open nothing.

        Contained by `triggers()` like every other loop: a rubric that raises -- a broken pack, an
        unreadable file -- costs its own line and never the tick.
        """
        from holon.integrity import lint as lint_mod

        # The SAME cadence shape as `_doctor`: a timestamp in settings, not a per-tick run. The first
        # cut of this loop computed `every` and then ignored it, so the whole twenty-pack rubric ran
        # on every heartbeat -- and on every test that ticks, which is how the suite found it (34s ->
        # over ten minutes). A cadence key that is not honoured as a cadence is worse than none.
        every = int(self.config["healing"].get("lint_every_min", 30) or 0)
        last = self._setting("lint_ts")
        if not every or (last and last > (datetime.now(timezone.utc) - timedelta(minutes=every))
                         .strftime("%Y-%m-%dT%H:%M:%S.%fZ")):
            return []
        from holon.integrity import lint as lint_mod
        try:
            found = [f for f in lint_mod.run(self) if f.get("severity") == "error"]
        except Exception as e:      # the rubric itself failed: say so once, and carry on
            if not self._incident_open(f"Incident: the rubric could not run ({type(e).__name__})"):
                self._incident(f"Incident: the rubric could not run ({type(e).__name__})",
                               f"`holon lint` raised, so the tree is unchecked rather than clean.\n{e}")
            return []
        with write_txn(self.wconn):
            self.wconn.execute("INSERT OR REPLACE INTO settings VALUES ('lint_ts', ?)", (now(),))
        by_rule: dict[str, list[dict]] = {}
        for f in found:
            by_rule.setdefault(f["rule"], []).append(f)
        out = []
        # Phase 21: rubric incidents are INSTANCE-WIDE — `lint.run` reads the
        # shared home, config and distribution, so every shard computes the
        # same findings (the ×8 `depth.section` rows, measured live). The
        # Phase-13A trigger gate already keeps `_lint_health` on the holding
        # shard alone; what was missing is the immune side: rows are recorded
        # under `source="rubric"` and a COMPLETE run reconciles that source on
        # EVERY shard repo, so a rule that goes clean closes its rows — and the
        # per-repo ghosts earlier shards minted resolve as `check_passed`.
        from holon.execution import plane_bridge as _pb
        cp_enabled = _pb.is_control_plane_enabled(self.config)
        seen_by_repo: dict[str, set[str]] = {}
        for rule, rows in sorted(by_rule.items()):
            title = f"Incident: the rubric fails {rule}"
            detail = "; ".join(f"{r['where']}: {r['message']}" for r in rows[:5])
            intent = (f"{len(rows)} finding(s) from `holon lint`, rule {rule}.\n{detail}")
            repo = self._immune_repo(title, "rubric")
            if cp_enabled:
                h = _pb.kernel_incident_hash(repo, title, intent)
                if h:
                    seen_by_repo.setdefault(repo, set()).add(h)
            if self._incident_open(title):
                continue
            self._incident(title, intent, source="rubric")
            out.append({"lint": rule, "errors": len(rows), "rules": [rule]})
        if cp_enabled:
            for repo in self._immune_repos():
                self._reconcile_immune("rubric", seen_by_repo.get(repo, set()), repo=repo)
        return out

    def _build_regression(self) -> list[dict]:
        """H10: the rubric judge's pass rate groups by harness build; when the latest build's is materially
        below the previous build's (both with enough judgments), incident work opens — a regressed build
        is visible from judgments alone, before anyone reads the runs."""
        h = self.config["healing"]
        samples, drop = int(h["build_regression_samples"]), float(h["build_regression_drop"])
        out = []
        if not samples or drop <= 0:
            return out
        by_dept: dict[str, list[dict]] = {}
        for r in self.wconn.execute(
                "SELECT t.dept_id AS dept, j.build, count(*) AS n, avg(j.passed) AS rate, max(j.created_at) AS last "
                "FROM judgments j JOIN tasks t ON t.id=j.work_id WHERE j.build IS NOT NULL "
                "GROUP BY t.dept_id, j.build ORDER BY last").fetchall():
            by_dept.setdefault(r["dept"], []).append(dict(r))
        for dept, builds in by_dept.items():
            if len(builds) < 2 or builds[-1]["build"] == builds[-2]["build"]:
                continue
            prev, new = builds[-2], builds[-1]
            if min(prev["n"], new["n"]) < samples or new["rate"] >= prev["rate"] - drop:
                continue
            where = self._dept_slug(dept) or "the organization"
            r = self._incident(f"Incident: harness build regressed ({new['build']})",
                               f"The rubric judge's pass rate on {where} dropped from {prev['rate']:.0%} on build "
                               f"{prev['build']} to {new['rate']:.0%} on build {new['build']} ({new['n']} judgments). "
                               "The build changed and the work got worse: find what the new build does "
                               "differently (result.usage.build names it on every run), fix or roll back the body, "
                               "and let the department verify a result before closing this.")
            if r:
                out.append(r)
        return out

    def _inside_an_incident(self, task_id: str) -> bool:
        """Is this stage part of an incident's own research?

        The recursion, measured on the live instance on 2026-11-06: **~70 incident research
        stages, most of them carrying 10 or 11 failed runs**, and a chain of incidents in which
        every incident was the previous one's research. A failing stage opens an incident; that
        incident's research stage fails; it opens another; and the backoff never engages, because
        the backoff is per TASK and every link in the chain is a NEW task with zero failures.
        The chain is why 274 bodies went to incident research in six days (2026-10-26..31) on
        four underlying causes.

        The first incident in the chain is the one to fix. A stage inside an incident is that
        incident's research, and the second incident is the same cause wearing another title —
        so it is not opened. The backoff then does its work on the one stage that is failing.
        """
        row = self.wconn.execute(
            "SELECT p.task_class FROM tasks t JOIN tasks p ON p.id=t.parent_id WHERE t.id=?",
            (task_id,)).fetchone()
        return bool(row and row["task_class"] == "incident")

    def _incident_job(self, ref: str) -> str | None:
        """The JOB a task id belongs to: a stage's parent, or the work itself.

        An incident is about a job -- the thing an operator goes and fixes. A retry is a NEW
        stage, so an incident whose title named a stage opened a NEW incident on every retry,
        because the title changed and the dedupe never matched: measured live (2026-11-13),
        **837 incident works from 86 distinct titles**, 222 of them naming the same task, and
        411 of the organisation's 530 body sessions were spent re-investigating one cause. The
        title names the job, which does not change.
        """
        row = self.wconn.execute("SELECT id, stage, parent_id FROM tasks WHERE id=?", (ref,)).fetchone()
        if row is None:
            return None
        return row["parent_id"] if row["stage"] else row["id"]

    def _incident_still_failing(self, job_id: str) -> bool:
        """Is the job still failing? Its latest live stage's last SETTLED run is what answers.

        A run that is still `running` is not evidence of anything: it is the next attempt, and the
        failures that opened the incident are all still on the board. Reading it as "not failing"
        closed an incident for a job in a failure loop -- measured live (2026-11-13): **406
        incidents with one title, created about one per heartbeat over 21 hours**, each closed
        within seconds of opening because the job's latest run was a live one. A rule that closes
        an incident for a job that is still failing is a rule that reopens it on the next tick.

        A stage that is `done` or `cancelled` cannot fail again and is skipped; a stage that is
        `failed` means the job gave up on it, so the path is still broken and the incident stays
        open. A job with no live stage left has recovered.
        """
        for s in self.wconn.execute(
                "SELECT id, status FROM tasks WHERE parent_id=? AND stage IS NOT NULL "
                "ORDER BY created_at DESC, rowid DESC", (job_id,)).fetchall():
            if s["status"] in ("done", "cancelled"):
                continue
            if s["status"] == "failed":
                return True
            last = self.wconn.execute(
                "SELECT status FROM runs WHERE task_id=? AND status<>'running' "
                "ORDER BY started_at DESC, rowid DESC LIMIT 1", (s["id"],)).fetchone()
            return bool(last and last["status"] in ("failed", "timeout"))
        return False

    def _incidents(self, swept: list[dict]) -> list[dict]:
        h = self.config["healing"]
        out = []
        for s in swept:
            n = self.wconn.execute("SELECT count(*) FROM runs WHERE task_id=? AND status='timeout'",
                                   (s["task"],)).fetchone()[0]
            if n >= int(h["lease_expiries_for_incident"]):
                if self._inside_an_incident(s["task"]):
                    continue
                job = self._incident_job(s["task"])
                if not job:
                    continue
                r = self._incident(f"Incident: runs keep dying on {job}",
                                   f"{n} runs of the {s['stage']} stage {s['task']} expired their lease (last employee "
                                   f"{s['employee']}). Find why the harness run dies and fix it.")
                if r:
                    out.append(r)
        # a run that ends without a valid result returns its stage to the board; a stage that keeps failing
        # means a broken harness, model or brief, which retrying alone never fixes
        # Grouped by the JOB and the stage, for the reason `backed_off` gives: a retry is a new
        # stage, so per-stage counts never reached the threshold and a broken command was silent.
        # The stage must still be OPEN, or the job must have given up on it: a stage that fails is
        # retried as a new stage, so by the time the job exhausts its attempts its stages are
        # `failed`, not `ready` — and a command that fails every night ended its work `failed` and
        # told nobody. A job that later SUCCEEDED is not counted: its failed stages are `failed`
        # but its work is `done`, so the second condition does not hold.
        #
        # AND THE COUNT IS WINDOWED AT THE LAST SUCCESS, because a cumulative counter read as
        # current state is the round-114 shape in a second place. Measured live 2026-11-24: this
        # query had NO time bound, so a work whose runs failed on 11-17 and every one since
        # SUCCEEDED still matched -- 21 of the 89 rows it would have opened or refreshed an
        # incident for are exactly that, because a `retry` leaves the earlier failures in `runs`
        # while the work moved on. An incident for a condition that ended six days ago is not
        # news; it is a report that costs a body a session to investigate and finds nothing.
        #
        # The anchor is the job's own last SUCCESS, not a wall clock: a job that has never
        # succeeded is counted in full (its first failures are its history), and one that has
        # succeeded is counted only from its last success forward.
        for r in self.wconn.execute(
                "SELECT w.id AS job_id, max(r.task_id) AS task_id, t.stage, count(*) AS n, max(r.employee_id) AS emp "
                "FROM runs r JOIN tasks t ON t.id=r.task_id JOIN tasks w ON w.id=t.parent_id "
                "WHERE r.status='failed' AND (t.status IN ('ready','claimed') OR w.status='failed') "
                # AND A JOB THAT HAS NOT RUN IN DAYS IS NOT FAILING NOW. The anchor above is the
                # job's own last success, and a job that has never succeeded anchors at '' -- which
                # the query reads as "count everything". MEASURED LIVE 2026-11-24: the five rows
                # this query returns are all works whose last run was on 11-15, nine days ago, and
                # one has NINE days of terminal history. Incidents kept opening for them on 11-23,
                # twelve of them, for a condition that ended when the work was closed.
                #
                # A bound on the anchor is not a substitute: the point of anchoring at the last
                # success is that a failure streak is measured from the last thing that WORKED, so
                # the also-necessary question is "is this job still running at all?" -- answered by
                # its newest run, whatever the status.
                "AND EXISTS (SELECT 1 FROM runs r3 JOIN tasks t3 ON t3.id=r3.task_id "
                "              WHERE t3.parent_id=t.parent_id AND r3.started_at > ?) "
                "AND r.started_at > (SELECT coalesce(max(r2.started_at), '') "
                "                    FROM runs r2 JOIN tasks t2 ON t2.id=r2.task_id "
                "                    WHERE t2.parent_id=t.parent_id AND r2.status='succeeded') "
                "GROUP BY t.parent_id, t.stage HAVING n >= CASE WHEN w.status='failed' THEN 2 ELSE ? END",
                # ORDER MATTERS AND I GOT IT WRONG FIRST. The SQL reads EXISTS(... r3.started_at
                # > ?) BEFORE the HAVING's `?`, so the params must be (floor, threshold) -- not
                # (threshold, floor). With them the other way round the integer 3 was compared
                # against a timestamp (always false) and the 3-day floor became the failure
                # threshold (never met), so this loop opened ZERO incidents for every input: the
                # silent version of the outage it exists to prevent. Caught because a guard
                # asserted the live path still fires, not merely that the stale one stopped.
                (_since_days(3),
                 int(h["run_failures_for_incident"]))).fetchall():
            # The title names the JOB, not the stage that failed: a retry is a new stage, so a
            # stage-named title opened a new incident on every attempt and the dedupe never
            # matched (measured live: 837 incident works from 86 titles, 411 of the instance's
            # 530 body sessions spent re-investigating one cause). The stage is still named in
            # the body of the incident, where the operator reads it.
            title = f"Incident: runs keep failing on {r['job_id']}"
            if self._incident_open(title):
                continue
            if self._inside_an_incident(r["task_id"]):
                continue
            i = self._incident(title, f"{r['n']} runs of the {r['stage']} stage {r['task_id']} ended without a valid "
                               f"result (last employee {r['emp']}). Read their driver.log files under "
                               f"{self.home.runtime_dir / 'runs'} and fix the harness, model or brief."
                               + self._failure_cause(r["task_id"]))
            if i:
                out.append(i)
        for sc in self.wconn.execute("SELECT * FROM schedules WHERE enabled=1 AND failure_streak>=?",
                                     (int(h["schedule_failures_for_incident"]),)).fetchall():
            r = self._incident(f"Incident: {self._schedule_name(sc['id'])} keeps failing",
                               f"{self._schedule_name(sc['id']).capitalize()} failed "
                               f"{sc['failure_streak']} times in a row. See "
                               f"{self.home.runtime_dir / 'dispatch.log'}.")
            if r:
                out.append(r)
        return out

    def _probation_reviews(self) -> list[dict]:
        days = int(self.config["cadence"]["probation_days"])
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        out = []
        for r in self.wconn.execute("SELECT id FROM employees WHERE status='probation' AND hired_at<?", (cutoff,)):
            e = self.org.employee(r["id"])
            # A REJECTED CONFIRMATION IS AN ANSWER, NOT A GAP. `work.propose` is idempotent while
            # a proposal is PENDING, so the moment the head rejects one it stops matching and the
            # next tick proposes it again -- byte-identical, forever. MEASURED LIVE 2026-11-24:
            # **267 rejections of TWO employees** (134 for one, 133 for the other), the reviewers'
            # own notes reading "37th+ byte-identical resubmission" and "38th+". That is 267 body
            # sessions spent re-reading the same brief to reach the same verdict, and it is the
            # single largest producer of employee-side work on the estate.
            #
            # The rule is one query: if the newest proposal for this employee was REJECTED, the
            # head has spoken and the loop waits for a human to change the employee's status. A
            # rejection is a decision about a person, not a retryable failure.
            _prev = self.wconn.execute(
                "SELECT t.outcome FROM tasks t JOIN tasks w ON w.id=t.parent_id "
                "WHERE w.title=? AND t.stage='approve' AND t.status='done' "
                "ORDER BY t.decided_at DESC LIMIT 1",
                (f"Confirm {e['name']} ({e['id']}) after probation",)).fetchone()
            if _prev is not None and _prev["outcome"] == "reject":
                out.append({"probation_rejected": e["id"],
                            "note": (f"{e['name']}'s probation confirmation was rejected; the "
                                     f"loop does not re-ask. Set their status, or re-open the "
                                     f"question, when the record justifies it")})
                continue
            head = self.org.head_of(e["dept_id"])
            approver = approver_ref(head["id"]) if head and head["id"] != e["id"] else None
            if approver is None:
                ceo = self.org.ceo()
                approver = approver_ref(ceo["id"]) if ceo and ceo["id"] != e["id"] else CHAIR
            rec = self.org.review(e["id"])
            # (a) ACCEPTANCE CRITERIA. propose() defaults to a placeholder, so until
            #     this block existed every probation review arrived with an empty
            #     accept block. Measured 2026-11-24: 144 of 267 rejections read
            #     "ACCEPTANCE CRITERIA - MISSED ... the accept block is empty". The
            #     reviewer then fell back to the task text and read a CIRCULAR reason
            #     string as the criterion. A binding criterion is stated here so the
            #     judgement is about the record, not about what the kernel omitted.
            _accept = (
                "Approve ONLY if the measured record already justifies activation, "
                "judged on the numbers in the intent and on nothing else:\n"
                "  execution.results >= 1 (at least one executed work node)\n"
                "  execution.verified_ok >= 1 (verified by someone other than the employee)\n"
                "  planning.approved_first_try >= 1 (a plan the head accepted first time)\n"
                "Elapsed probation days are not evidence. A zero on any line, or a "
                "record that is merely partial, means reject -- and then pause or fire.\n"
                "The reason recorded on approval states what the record showed, and "
                "never cites this approval as its own evidence.")
            # (b) THE REASON MUST NOT CIRCULATE. The old string was
            #     "probation passed (approved proposal)" -- approval cited as the
            #     evidence for approval, which wrote an unsupported 'probation passed'
            #     into the HR record that later stages read as fact.
            _why = (
                f"probation record at review: "
                f"{rec['execution']['results']} executed results, "
                f"{rec['execution']['verified_ok']} verified ok, "
                f"{rec['planning']['approved_first_try']} plans approved first try"
            )
            a = self.work.propose(
                title=f"Confirm {e['name']} ({e['id']}) after probation",
                intent=f"{e['name']}, {e['title']}, has been on probation for over {days} days. Record: "
                       f"{json.dumps({k: rec[k] for k in ('execution', 'planning')})}. Approve to make them active; "
                       "reject and then pause or fire them if the record does not justify it.",
                steps=f"On approval the kernel sets {e['id']} to active.",
                acceptance=_accept,
                apply={"kind": "employee_status", "employee_id": e["id"], "status": "active",
                       "reason": _why},
                approver=approver, grade=1, task_class="staffing", dept=e["dept"], author="kernel")
            out.append({"probation_review": a["id"], "employee": e["id"]})
        return out

    def _note_once(self, entity: str, entity_id: str, note: str) -> bool:
        """Record `note` on an entity's trail unless that trail already ends with it.

        WHY A HELPER AND NOT AN INLINE CONDITION. The rule is one line, but it decides whether a
        fact is recorded at all, and a loop that writes on every heartbeat is exactly the shape
        that filled 40.7% of the live audit trail with one sentence. Extracted so it can be
        driven directly: the loop that needs it only runs for a department already out of bounds,
        which a test cannot arrange without fabricating metric breaches.

        Returns True when it wrote.
        """
        last = self.wconn.execute(
            "SELECT note FROM events WHERE entity=? AND entity_id=? ORDER BY seq DESC LIMIT 1",
            (entity, entity_id)).fetchone()
        if last is not None and str(last["note"] or "") == note:
            return False
        with write_txn(self.wconn):
            self.work._event(entity, entity_id, None, None, note, actor="kernel")
        return True

    def _department_retros(self) -> list[dict]:
        c = self.config["cadence"]
        out = []
        for d in self.org.depts():
            # Either stage drains this queue: `repair` is what the loop now opens, `retro` is what
            # it opened before 0032, and a department whose steward performs only one of them still
            # has an actuator.
            stewards = [e for e in self.org.employees(d["id"])
                        if "repair" in e["stages"] or "retro" in e["stages"]]
            props = self.work.messages(to_refs=[f"dept:{d['slug']}"], kind="proposal", unacked=True, limit=500)
            props = [m for m in props if m["to_ref"] == f"dept:{d['slug']}"]
            breaches = self._metric_breaches(d["slug"])
            if not stewards:
                # The sensor has no actuator in this department. `_metric_breaches` has exactly one
                # consumer, and this loop skipped every department where no employee performs the
                # `retro` stage: so a department whose only employee is a maker, or whose steward is
                # paused, could sit out of bounds forever while every surface read quiet. A breach
                # with no steward is an INCIDENT -- the path doctor's own findings take -- and the
                # department's own trail says so, which costs nothing.
                if breaches:
                    last = self.wconn.execute(
                        "SELECT id FROM tasks WHERE dept_id=? AND stage IS NULL ORDER BY created_at DESC LIMIT 1",
                        (d["id"],)).fetchone()
                    if last:
                        with write_txn(self.wconn):
                            self.work._event("task", last["id"], None, None,
                                             "out of bounds with no steward to review it: "
                                             + "; ".join(breaches)[:600], actor="kernel")
                    self._incident(f"Department out of bounds and no steward: {d['slug']}",
                                   "No employee in this department performs the retro stage, so a metric "
                                   "breach had no actuator: the sensor ran, the review was skipped, and "
                                   "nothing was opened. " + "; ".join(breaches))
                    out.append({"dept_repair": None, "dept": d["slug"], "proposals": len(props),
                                "breaches": breaches, "stewardless": True})
                continue
            if len(props) < int(c["dept_retro_min_proposals"]) and not breaches:
                continue
            last_row = self.wconn.execute("SELECT id, max(created_at) FROM tasks WHERE stage IS NULL "
                                          "AND task_class='repair' AND dept_id=?", (d["id"],)).fetchone()
            last = last_row[1] if last_row else None
            open_ = self.wconn.execute("SELECT 1 FROM tasks WHERE stage IS NULL AND task_class='repair' AND dept_id=? "
                                       "AND status='open'", (d["id"],)).fetchone()
            due = last is None or last < (datetime.now(timezone.utc) - timedelta(days=int(c["dept_retro_days"]))
                                          ).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
            # A breach MAKES the retro due. It used to bypass only the proposals gate, so after the
            # first retro a 100% rejection rate produced no second one for up to `dept_retro_days`
            # — the sensor was computed every two minutes and acted on never. The guard that covers
            # this (`test_a_rate_past_its_bound_makes_a_department_retro_due`) never had a prior
            # retro in its fixture, so `last is None → due=True` masked it.
            #
            # It must not bypass the CLOCK either. A breach that persists would then open a retro
            # on every tick, and a retro is work with a body behind it — the loop would spend the
            # very tokens the discipline exists to save. So the breach path has its own, much
            # shorter cadence: a department out of bounds is reviewed within the day, not in seven,
            # and not on every heartbeat either.
            # A review is opened by NEW evidence: what has happened since the department's LAST
            # review. Measured 2026-11-13: the breach was read over the whole thirty-day window,
            # so a department that had been reviewed and had not moved was reviewed AGAIN, every
            # day, for a month -- thirty retros, ~5.2M tokens, and every one of them saying the
            # same thing. The review asks "what changed?"; nothing changed, so the kernel says
            # so (an event, which costs nothing) instead of buying a body to say it again.
            # The DISPLAY still shows the thirty-day breach -- the department IS out of bounds;
            # what has not happened is NEW evidence, and the two are different facts.
            new_evidence = self._metric_breaches(d["slug"], since=last) if last else breaches
            breach_due = bool(new_evidence) and (
                last is None or last < (datetime.now(timezone.utc) - timedelta(
                    days=int(c["dept_retro_breach_days"]))).strftime("%Y-%m-%dT%H:%M:%S.%fZ"))
            if breaches and not new_evidence and last_row and last_row[0]:
                # Still out of bounds, nothing new since the review: say so on the review's own
                # trail, which is free, and do not buy a body to say it again.
                #
                # ONCE PER REVIEW, NOT ONCE PER TICK. The comment above calls an event "free", and
                # one event is -- but this branch runs on EVERY heartbeat, so a department that
                # stays out of bounds with nothing new appends the same sentence every two minutes
                # forever. MEASURED LIVE 2026-11-24: **17,139 of the audit trail's 42,145 events
                # (40.7%) were this one line**, 4,765 of them on a single review. The hash chain
                # itself stays valid, so nothing breaks -- but an auditor reading a review's trail
                # reads four thousand copies of one sentence, and every `events(entity_id=...)`
                # query for that task pays for it. A statement repeated without change is not a
                # record, it is noise, and the trail's value is that a reader can trust what is in
                # it.
                #
                # The guard is the review's OWN last event: if it already carries this sentence,
                # the fact has been recorded and the next tick has nothing to add.
                self._note_once(
                    "task", last_row[0],
                    "still out of bounds, and nothing new since this review: "
                    + "; ".join(breaches)[:600])
            if open_ or not (due or len(props) >= 5 or breach_due):
                continue
            with write_txn(self.wconn):
                # G0's effector: a department out of bounds is a DEFICIENCY to remediate, so it
                # joins the evolution branch's `repair` queue, not the immune branch's `retro`.
                # The method and its config keys keep the `retro` spelling -- renaming a config key
                # breaks every live instance's holon.toml, which is a worse debt than a stale word.
                w = self.work._add_work(f"Department repair: {d['slug']} {now()[:10]}",
                                        f"Review {len(props)} pending proposals and the department's numbers, "
                                        "which are in your brief; turn what should change into actions."
                                        + "".join(f"\nOut of bounds: {b}." for b in breaches),
                                        dept=d["id"], source="kernel", requested_by="kernel", task_class="repair",
                                        expand=False)
                self.work._add_stage(w, "repair", [])
            out.append({"dept_repair": w["id"], "dept": d["slug"], "proposals": len(props), "breaches": breaches})
        return out

    def _metric_breaches(self, dept: str, since: str | None = None) -> list[str]:
        """The department's rates past their [metrics] bounds, over enough samples to mean something.

        `since` narrows the window -- the retro loop asks for what has happened since the
        department's LAST review, so a review is opened by NEW evidence and not by a breach that
        has already been reviewed and not acted on.

        A bound may only name a real metric. `load_config` merges any key from `holon.toml`
        without validating it, and `holon lint` only warns on an unknown one — so a name that is
        not a metric used to raise `KeyError` here and kill the heartbeat. A dead heartbeat means
        no dispatch, no retros, no incidents and no backup, over one plausible config line.
        """
        c, m = self.config["metrics"], self.metrics(dept, since=since)
        out = []
        for key, bound in c.items():
            name, _, side = key.rpartition("_")
            if side not in ("min", "max"):
                continue
            metric = m.get(name)
            if not isinstance(metric, dict) or "value" not in metric or "n" not in metric:
                continue
            if metric["value"] is None or metric["n"] < int(c["min_samples"]):
                continue
            # A rate's own maximum (1.0) is unreachable and so is off by itself — which is why
            # `agent_share_max` defaults to 1.0. For a bound that is NOT a rate, `0` is the
            # repo's "no cap" value (as in [budget]) — but ONLY for the key that documents it.
            # It used to be off for every `_max`, which silently redefined the four rate bounds
            # that came first: `rejection_rate_max = 0` is the real bound "no rejections
            # allowed", and it read as "no bound at all".
            if side == "max" and bound == 0 and key in METRIC_ZERO_IS_OFF:
                continue
            v = metric["value"]
            if v < bound if side == "min" else v > bound:
                counter = metric.get("counter")
                paired = f" (its counter-metric {counter} is {m[counter]['value']})" if counter in m else ""
                # The task class is what a steward needs to draft the command that replaces the
                # repetition, so the breach says which class it is.
                cls = f" in {metric['task_class']}" if metric.get("task_class") else ""
                out.append(f"{name}{cls} {v} is {'below' if side == 'min' else 'above'} {bound} over "
                           f"{metric['n']}{paired}")
        return out

    # ── sensors for the loops: what stewards, heads and the Chair steer by ──
    def metrics(self, dept: str | None = None, days: int = 30, since: str | None = None,
                until: str | None = None) -> dict:
        """Each metric names the counter-metric that would show the cost of improving it, and a
        breach prints both — so the reader sees the number and the cost together. The pairing is
        a label, not a gate: nothing here stops a department trading one metric for another.

        `since` is the window's start, when the caller has one that is not "days ago" -- the
        retro loop asks for the evidence since the department's LAST review, which is a different
        question from "the last thirty days".

        `until` is the window's END, and it exists for one caller: the Assay. Fitness BEFORE a
        variation and fitness AFTER it are two windows, and without an end every "before" reading
        silently included the experiment it was supposed to precede -- the change would have been
        measured as its own baseline. The Assay is the only caller that passes it, and it passes
        both ends, so nothing here decided a window on its behalf."""
        since = since or (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        dept_id = self.org.dept(dept)["id"] if dept else None
        where, args = "t.created_at>?", [since]
        if dept_id:
            where += " AND t.dept_id=?"
            args.append(dept_id)
        if until:
            where += " AND t.created_at<=?"
            args.append(until)
        q = lambda sql, extra=(): self.wconn.execute(sql.format(where=where), [*args, *extra]).fetchone()  # noqa: E731
        verifies = q("SELECT count(*), sum(t.outcome='pass') FROM tasks t WHERE t.stage='verify' AND t.status='done' "
                     "AND {where}")
        first = q("SELECT count(*), sum((SELECT max(e.attempt) FROM tasks e WHERE e.parent_id=t.parent_id "
                  "AND e.stage='execute')=1) FROM tasks t WHERE t.stage='verify' AND t.outcome='pass' AND {where}")
        execs = q("SELECT count(DISTINCT t.parent_id), sum(t.attempt>1) FROM tasks t WHERE t.stage='execute' AND {where}")
        gates = q("SELECT count(*), avg((julianday(t.decided_at)-julianday(t.created_at))*24), "
                  "sum(t.outcome='reject') FROM tasks t WHERE t.stage='approve' AND t.decided_at IS NOT NULL AND {where}")
        backlog = q("SELECT count(*), min(t.created_at) FROM tasks t WHERE t.stage IS NOT NULL AND t.status='ready' "
                    "AND {where}")
        cost = q("SELECT sum(r.cost), sum(coalesce(r.tokens_in,0)+coalesce(r.tokens_out,0)) FROM runs r JOIN tasks t "
                 "ON t.id=r.task_id WHERE {where}")
        # How many of those runs carry a price at all. A department where every run is unpriced has
        # a BLIND sensor, and the metric that scores the whole token-less discipline read 0.0 on
        # the live instance (2026-11-13: 0 of 530 runs priced) -- a number that reads as "free" and
        # means "unmeasured". So: no sample when nothing is priced, and the count of unpriced runs
        # beside it. `unpriced_runs` is the honest denominator's other half.
        priced = q("SELECT count(*), sum(r.cost IS NOT NULL) FROM runs r JOIN tasks t ON t.id=r.task_id "
                   "WHERE {where}")
        verified = q("SELECT count(*) FROM outputs o JOIN tasks t ON t.id=o.task_id WHERE o.verified=1 AND {where}")[0]
        # The denominator of the cost metric is the results the department produced that it can
        # stand behind: a BODY's result once a verifier verified it, and a SCRIPT's result once its
        # checks passed (the token-less lane never wakes a verifier, so `verified` stays NULL for
        # it -- and a script that breached closes failed, so it is not counted either).
        # Measured 2026-11-13: counting only `verified=1` made a department whose work had moved
        # to the script lane read `None` (0 results), and adding five script works to a department
        # left the metric at exactly $1.00 -- the number the whole discipline exists to move was
        # blind to the automation it exists to produce.
        script_results = q("SELECT count(*) FROM tasks t WHERE t.stage='execute' AND t.status='done' "
                           "AND t.outcome='success' AND t.lane='script' AND {where}")[0]
        results = verified + script_results
        judged = q("SELECT count(*), sum(v.outcome='pass') FROM events e JOIN tasks t ON t.id=e.entity_id JOIN tasks v "
                   "ON v.parent_id=t.id AND v.stage='verify' AND v.status='done' WHERE e.entity='task' AND "
                   "e.note LIKE 'rubric pass%' AND {where}")
        # ONE pass over the department's work, grouped by lane and by task class: the lane mix and
        # the most frequent body-waking kind of job are the same rows read two ways. Two scans
        # cost +12.8% per department per heartbeat, and `_department_retros` runs this for every
        # department on every tick.
        #
        # An operation's firings are EXCLUDED from the repetition count. They share the
        # operation's task class by construction, so an hourly operation looks like 24 repeats a
        # day — and the answer to an operation that fires all day is to move ITS lane to script,
        # which the lane rules already decide, not to open a retro about it every day.
        #
        # The KERNEL's own work is excluded for the same reason, and it is the larger leak: an
        # incident work carries the task class of the job it is investigating, so the loop that
        # exists to detect repetition was charged with its own repetition. Measured live
        # (2026-11-13): `repeat_count` read 845 and the class it named was `incident` — the
        # kernel's own machinery, and the one class a steward must never be told to automate.
        ad_hoc = ("CASE WHEN t.source IN ('schedule','kernel') THEN NULL ELSE t.task_class END")
        lanes, repeats = {}, {}
        for lane, cls, c in self.wconn.execute(
                f"SELECT t.lane, {ad_hoc}, count(*) FROM tasks t WHERE t.stage IS NULL AND {where} "
                f"GROUP BY t.lane, {ad_hoc}", args):
            lanes[lane] = lanes.get(lane, 0) + c
            if cls is not None and lane in ("fast", "full"):
                repeats[cls] = repeats.get(cls, 0) + c
        # The most frequent body-waking kind of job, and how many times it was done. A rate would
        # be wrong here: "results per body" reads a small team as repetitive and a big one as
        # varied, when the question is whether the SAME KIND of job keeps coming back. The tie is
        # broken by name, so the number does not wobble between two equally busy classes.
        top_class = max(repeats.items(), key=lambda kv: (kv[1], kv[0])) if repeats else None
        woken = lanes.get("fast", 0) + lanes.get("full", 0)
        cycle = {r[0]: round(r[1], 2) for r in self.wconn.execute(
            "SELECT t.stage, avg((julianday(r.ended_at)-julianday(r.started_at))*24) FROM runs r JOIN tasks t "
            f"ON t.id=r.task_id WHERE r.status='succeeded' AND {where} GROUP BY t.stage", args) if r[1] is not None}
        terrain = self.memory.conn.execute(
            "SELECT count(*), sum(uses>0) FROM items WHERE provenance LIKE 'terrain:%' AND superseded_by IS NULL"
            + (" AND scope=?" if dept else ""), ([f"dept:{dept}"] if dept else [])).fetchone()
        ratio = lambda a, b: round(a / b, 3) if b else None  # noqa: E731
        backlog_age_h = None
        if backlog[1]:
            backlog_age_h = round((datetime.now(timezone.utc) - datetime.strptime(
                backlog[1], "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc)).total_seconds() / 3600, 1)
        return {
            "dept": dept or "(organization)", "days": days,
            "budget": {**self.budget(dept), **self.budget_usage(dept_id)} if dept_id else None,
            "first_pass_rate": {"value": ratio(first[1] or 0, first[0]), "n": first[0], "counter": "verify_pass_rate"},
            "verify_pass_rate": {"value": ratio(verifies[1] or 0, verifies[0]), "n": verifies[0],
                                 "counter": "rework_rate"},
            "rework_rate": {"value": ratio(execs[1] or 0, execs[0]), "n": execs[0], "counter": "first_pass_rate"},
            "gate_latency_h": {"value": round(gates[1], 2) if gates[1] is not None else None,
                               "n": gates[0], "counter": "rejection_rate"},
            "rejection_rate": {"value": ratio(gates[2] or 0, gates[0]), "n": gates[0], "counter": "gate_latency_h"},
            "cycle_time_h_by_stage": cycle,
            "backlog": {"ready_stages": backlog[0], "oldest_age_h": backlog_age_h},
            "research_reuse": {"value": ratio(terrain[1] or 0, terrain[0]), "n": terrain[0],
                               "counter": "first_pass_rate"},
            "cost_per_verified_result": {"value": ratio(cost[0] or 0, results) if (priced[1] or 0) else None,
                                         "tokens": cost[1] or 0,
                                         "n": results if (priced[1] or 0) else 0,
                                         "unpriced_runs": (priced[0] or 0) - (priced[1] or 0),
                                         "counter": "verify_pass_rate"},
            # of results the rubric judge passed that a verifier also checked, the share the verifier passed
            "rubric_agreement": {"value": ratio(judged[1] or 0, judged[0]), "n": judged[0],
                                 "counter": "verify_pass_rate"},
            "work_by_lane": lanes,
            # The token economy, measured. `agent_share` is the share of the department's work in
            # a body-waking lane. The kernel does NOT default to the cheapest lane — ordinary work
            # starts in `full` (work.py: `_add_work(..., lane="full")`), because the kernel will not
            # guess that a piece of work is deterministic; the cheapest lane has to be asked for.
            # `repeat_count` is how many times the department did its single most frequent
            # body-waking kind of job — that repetition is the signal that the job is a command,
            # not a judgement. Both name `first_pass_rate` as the metric that would show the
            # quality cost; the pairing is a label the breach prints, not a gate.
            "agent_share": {"value": ratio(woken, sum(lanes.values())),
                            "n": sum(lanes.values()), "counter": "first_pass_rate"},
            "repeat_count": {"value": top_class[1] if top_class else 0, "n": woken,
                             "task_class": top_class[0] if top_class else None,
                             "counter": "first_pass_rate"},
        }
