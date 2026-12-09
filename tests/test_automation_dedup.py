"""R1: duplicate automations are PROPOSED for retirement, never silently left or silently removed.

THE DEFECT THIS GUARDS (measured live 2026-11-23). `doctor automation.duplicate` detects
automations that are the same job at the same clock time — and nothing acted on it. The live
instance carried 10 such groups covering 29 automations, of which 19 were redundant: duplicate
wakes, duplicate ledger rows, duplicate alarms. A detector with no resolver is the same
"built, tested, never fired" class this codebase keeps finding: the check names the waste and the
waste stays.

Two cases, and they are NOT the same decision:
  (a) SAME job + SAME clock  — a literal repeat. Unambiguously redundant; safe to propose retiring
      the extras (keep one).
  (b) SAME purpose, DIFFERENT jobs — ambiguous. `doctor` itself says "If both are wanted, rename
      one's purpose so the difference is visible." Retiring a different job because it shares a
      purpose would destroy real work. So the deduplicator PROPOSES only case (a) and merely
      REPORTS case (b).

Retirement is a lifecycle transition, so the deduplicator goes through `Lifecycle.set_state`
(actor `chair` required for an apply) and is reversible by construction: `retired -> testing` is a
legal transition. The apply is idempotent — a second apply over the same estate retires nothing.
"""
from __future__ import annotations

import os
import unittest
from pathlib import Path

from tests.helpers import KernelCase


def _employee(k, eid):
    """A real active employee (the schedules table has an FK to employees)."""
    emp = k.org.hire(name=eid, title="Tester", dept="eng", job_description="test", driver="fake",
                     reason="dedup guard", employee_id=eid, roles=["executor"], status="active")
    return emp["id"]


def _schedule(k, sid, cron, template_id, *, enabled=1):
    from holon.core.db import now, write_txn
    with write_txn(k.wconn):
        k.wconn.execute(
            "INSERT INTO schedules (id,kind,cron,enabled,failure_streak,created_at,template_id,"
            "next_run_at) VALUES (?, 'recurring', ?, ?, 0, ?, ?, '2020-01-01T00:00:00Z')",
            (sid, cron, enabled, now(), template_id))


def _adopt(k, ref_suffix, purpose, cadence="*-*-* 03:00:00"):
    """Two FOREIGN units declaring one purpose (the ambiguous case — purpose is only carried
    by an adopted unit; a native schedule's purpose is `None`, so it keys on its title)."""
    from holon.core.db import now
    unit = f"zz-dedup-{ref_suffix}.timer"
    with k.wconn:
        k.wconn.execute(
            "INSERT INTO adopted_automations (id, backend, unit, purpose, cadence, adopted_at, adopted_by)"
            " VALUES (?,?,?,?,?,?, ?)", ("adopt_" + ref_suffix, "systemd-user", unit,
                                         purpose, cadence, now(), "chair"))
    return "sys:" + unit


class DuplicateAutomationsAreProposedNotAssumed(KernelCase):
    def setUp(self):
        super().setUp()
        # one plan that three schedules fire at the same clock — the literal-repeat case
        self.plan = self.k.work.add_work("Operation: nightly backup", "run it", dept="eng",
                                         requested_by="chair")
        for sid in ("sch_dup1", "sch_dup2", "sch_dup3"):
            _schedule(self.k, sid, "0 3 * * *", self.plan["id"])
            # declared, as a live automation always is: a row no lifecycle row governs is already
            # inert, so dedup's job is over the ones a lifecycle row actually keeps in service.
            self.k.lifecycle.declare("operation", sid, actor="chair")

    def test_the_groups_name_the_repeat_and_keep_one(self):
        groups = self.k.duplicate_automations()
        repeat = [g for g in groups if g["kind"] == "same_firing" and len(g["refs"]) > 1]
        self.assertEqual(len(repeat), 1, "three schedules on one job at one clock is ONE group")
        g = repeat[0]
        self.assertEqual(len(g["refs"]), 3)
        self.assertEqual(len(g["retire"]), 2, "two of the three are redundant")
        self.assertEqual(len(g["keep"]), 1, "exactly one is kept")
        # the keeper is a member of the group, not a fourth id
        self.assertIn(g["keep"][0], g["refs"])

    def test_the_plan_proposes_retiring_the_extras(self):
        plan = self.k.dedup_plan()
        self.assertEqual(len(plan["proposals"]), 2,
                         "two retirements are proposed for the literal-repeat group")
        for p in plan["proposals"]:
            self.assertEqual(p["reason"], "same job at the same clock")
            self.assertIn(p["ref"], {"sch_dup1", "sch_dup2", "sch_dup3"})

    def test_an_apply_retires_the_extras_and_keeps_one(self):
        out = self.k.dedup_apply(actor="chair")
        self.assertEqual(len(out["retired"]), 2, "two automations were retired")
        states = {}
        for ref in ("sch_dup1", "sch_dup2", "sch_dup3"):
            row = self.k.wconn.execute(
                "SELECT state FROM automation_lifecycle WHERE kind='operation' AND ref=?",
                (ref,)).fetchone()
            states[ref] = row["state"] if row else None
        retired = [r for r, s in states.items() if s == "retired"]
        self.assertEqual(len(retired), 2, "exactly two rows are retired")
        kept = [r for r, s in states.items() if s != "retired"]
        self.assertEqual(len(kept), 1, "exactly one row is left in service")

    def test_one_wake_per_stage_is_the_design_not_a_duplicate(self):
        # THE RULE'S OWN FALSE-POSITIVE HISTORY, MEASURED LIVE 2026-11-23. The first version keyed a
        # wake on its NAME; on the live estate 9 of the 10 duplicate findings were that key grouping
        # the design's own pattern (one wake per stage per employee) and exactly one was real. A
        # wake's identity is (employee, STAGE): one wake per stage is BY DESIGN.
        k = self.k
        p = k.work.add_work("Operation: clock", "wake me", dept="eng", requested_by="chair")
        _employee(k, "emp_a")
        for i, stage in enumerate(("research", "plan", "execute", "verify")):
            from holon.core.db import now, write_txn
            with write_txn(k.wconn):
                k.wconn.execute(
                    "INSERT INTO schedules (id,kind,employee_id,stage,cron,enabled,failure_streak,"
                    "created_at,template_id,next_run_at) VALUES (?, 'wake', ?, ?, '*/15 * * * *', "
                    "1,0,?,?,'2020-01-01T00:00:00Z')",
                    (f"sch_w{i}", "emp_a", stage, now(), p["id"]))
        groups = [g for g in k.duplicate_automations()
                  if g["kind"] == "same_firing"
                  and any(r.startswith("sch_w") for r in g["refs"])]
        self.assertEqual(groups, [],
                         "one wake per stage per employee is BY DESIGN, not a duplicate")

    def test_the_same_employee_and_stage_at_the_same_clock_is_a_duplicate(self):
        # the other half: two wakes for the SAME (employee, stage) at the same clock IS a duplicate.
        k = self.k
        p = k.work.add_work("Operation: clock", "wake me", dept="eng", requested_by="chair")
        _employee(k, "emp_b")
        from holon.core.db import now, write_txn
        for sid in ("sch_w_a", "sch_w_b"):
            with write_txn(k.wconn):
                k.wconn.execute(
                    "INSERT INTO schedules (id,kind,employee_id,stage,cron,enabled,failure_streak,"
                    "created_at,template_id,next_run_at) VALUES (?, 'wake', ?, 'repair', "
                    "'*/15 * * * *', 1,0,?,?,'2020-01-01T00:00:00Z')",
                    (sid, "emp_b", now(), p["id"]))
        groups = [g for g in k.duplicate_automations()
                  if g["kind"] == "same_firing"
                  and set(g["refs"]) == {"sch_w_a", "sch_w_b"}]
        self.assertEqual(len(groups), 1,
                         "the same (employee, stage) at the same clock IS a duplicate")
        self.assertEqual(len(groups[0]["retire"]), 1, "one of the two is redundant")

    def test_the_keeper_is_the_live_row_not_the_oldest(self):
        # THE CASE THAT WOULD HAVE BROKEN THE LIVE INSTANCE. The `research` and `retro` wake pairs
        # are each an old `enabled=0` row beside a newer `enabled=1` row. Keeping "the first in the
        # group" (list_all sorts oldest-first) kept the DEAD one and retired the WORKING one --
        # switching a live wake off. The keeper must be the row in service.
        k = self.k
        p = k.work.add_work("Operation: clock", "wake me", dept="eng", requested_by="chair")
        _employee(k, "emp_c")
        from holon.core.db import now, write_txn
        with write_txn(k.wconn):
            k.wconn.execute(
                "INSERT INTO schedules (id,kind,employee_id,stage,cron,enabled,failure_streak,"
                "created_at,template_id,next_run_at) VALUES ('sch_old','wake','emp_c','research',"
                "'*/15 * * * *',0,0,?,?,'2020-01-01T00:00:00Z')",
                ("2020-01-01T00:00:00Z", p["id"]))
        with write_txn(k.wconn):
            k.wconn.execute(
                "INSERT INTO schedules (id,kind,employee_id,stage,cron,enabled,failure_streak,"
                "created_at,template_id,next_run_at) VALUES ('sch_new','wake','emp_c','research',"
                "'*/15 * * * *',1,0,?,?,'2030-01-01T00:00:00Z')",
                (now(), p["id"]))
        groups = [g for g in k.duplicate_automations()
                  if g["kind"] == "same_firing" and set(g["refs"]) == {"sch_old", "sch_new"}]
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0]["keep"], ["sch_new"],
                         "the row in service is kept; the disabled one is retired")
        self.assertEqual(groups[0]["retire"], ["sch_old"])

    def test_a_retired_duplicate_stops_being_reported(self):
        # THE ACCEPTANCE THIS ROW PROMISED: after the apply, `doctor` stops complaining. A retired
        # row cannot fire (`_retired_automations` excludes it), so a group whose extras are retired
        # is the FIX, not the finding — and if the check counted it anyway, the warning would stay
        # red forever after the waste was gone.
        from holon.integrity import doctor as doc
        k = self.k
        before = [f for f in doc.run(k) if f["check"] == "automation.duplicate"
                  and "sch_dup1" in f["message"]]
        self.assertTrue(before, "the three duplicates are reported before the fix")
        k.dedup_apply(actor="chair")
        after = [f for f in doc.run(k) if f["check"] == "automation.duplicate"
                 and "sch_dup1" in f["message"]]
        self.assertEqual(after, [],
                         "after retiring two of the three, no duplicate is reported for them")

    def test_a_second_apply_is_a_noop(self):
        self.k.dedup_apply(actor="chair")
        again = self.k.dedup_apply(actor="chair")
        self.assertEqual(again["retired"], [],
                         "the deduplication is idempotent: the second apply retires nothing")

    def test_one_job_at_two_clocks_is_not_a_duplicate(self):
        # the design's own pattern (doctor's lesson): the same plan fired at two times is ONE job
        # at two clocks, not a duplicate. A deduplicator that flagged it would destroy the design.
        k = self.k
        p2 = k.work.add_work("Operation: daily quotes", "run it", dept="eng", requested_by="chair")
        _schedule(k, "sch_q_am", "30 0 * * *", p2["id"])
        _schedule(k, "sch_q_pm", "30 15 * * *", p2["id"])
        groups = [g for g in k.duplicate_automations()
                  if g["kind"] == "same_firing" and set(g["refs"]) & {"sch_q_am", "sch_q_pm"}]
        self.assertEqual(groups, [],
                         "one job at two clock times is the design, not a duplicate")

    def test_same_purpose_different_jobs_is_reported_not_retired(self):
        # case (b): ambiguous. A native schedule's purpose is `None`, so it keys on its title — the
        # shared-purpose case is carried by two FOREIGN units declaring one purpose, which is what
        # the live instance's reddit case is. The deduplicator must NOT propose retiring either.
        k = self.k
        a = _adopt(k, "alpha", "weekly job-lead scan", "*-*-* 01:00:00")
        b = _adopt(k, "beta", "weekly job-lead scan", "*-*-* 02:00:00")
        groups = [g for g in k.duplicate_automations()
                  if g["kind"] == "same_purpose" and a in g["refs"] and b in g["refs"]]
        self.assertTrue(groups, "the shared purpose IS reported")
        # ... but nothing is proposed for retirement from it
        refs = {p["ref"] for p in k.dedup_plan()["proposals"]}
        self.assertFalse(refs & {a, b},
                         "an ambiguous same-purpose pair is never auto-retired")
        # and no proposal is attributed to the shared-purpose group
        self.assertFalse([p for p in k.dedup_plan()["proposals"] if p["kind"] == "same_purpose"],
                         "the same-purpose case yields no proposals at all")

    def test_a_disabled_schedule_cannot_fire_so_it_is_not_a_duplicate(self):
        # measured live 2026-12-09: a disabled legacy twin (enabled=0) still grouped with the
        # enabled canonical job as a same_purpose duplicate. A row that cannot fire is not a
        # live duplicate — the same false-positive family the wake-keying fix removed.
        k = self.k
        made = []
        for cron, enabled in (("17 5 * * *", 1), ("23 6 * * *", 0)):
            w = self.add("Operation: job-lead scan", dept="eng", task_class="digest")
            approval = KernelCase.plan(self, w, writes=[], assignee=self.dev1, lane="script",
                                       command="python3 /opt/jobs/scan.py")
            plan_id = k.work.needs(approval["id"])[0]
            k.approve(approval["id"], note="ok", recurring=True)
            s = k.schedules.add("recurring", cron, template_id=plan_id)
            if not enabled:
                k.schedules.set_enabled(s["id"], False)
            made.append(s["id"])
        groups = [g for g in k.duplicate_automations()
                  if g["kind"] == "same_purpose" and made[0] in g["refs"]]
        self.assertEqual(groups, [],
                         "an off row cannot fire, so it cannot be a live duplicate")

    def test_an_apply_requires_the_chair_actor(self):
        # retiring an automation is a lifecycle transition; the kernel may propose, only the Chair
        # may apply (the same rule `lifecycle retire` follows).
        with self.assertRaises(Exception):
            self.k.dedup_apply(actor="kernel")


if __name__ == "__main__":
    unittest.main()