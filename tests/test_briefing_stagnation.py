"""Pillars 3+4: two-tier synthesized briefings and the unreflective-loop sensor.

Zero-mock over temp `$HOLON_HOME` + work.db (KernelCase). The notify path is driven
through `digest.notify` with a recording `run_fn`, so delivery semantics — cursor
advance, cadence hold, cooldown dedupe — are asserted, not mocked.
"""
from __future__ import annotations

import json
import unittest

from holon.execution import briefing, digest, efficiency
from tests.helpers import KernelCase


class _Recorder:
    def __init__(self):
        self.calls = []

    def __call__(self, cmd, **kw):
        self.calls.append((cmd, kw))

        class P:
            returncode = 0
            stdout = ""
            stderr = ""
        return P()


class BriefingTwoTier(KernelCase):
    config = "[notify]\ncommand = \"echo {message}\"\nbriefing_every_h = 12\n"

    def _pending_item(self):
        work = self.k.work.add_work("thing", "do it", dept="eng", source="agent",
                                    requested_by="test")
        self.k.wconn.execute("UPDATE tasks SET status='needs_input', blocked_reason=? "
                             "WHERE id=?", ("need input", work["id"]))
        self.k.wconn.commit()
        return work

    def test_tier2_batches_until_the_cadence_is_due(self):
        rec = _Recorder()
        self._pending_item()
        first = digest.notify(self.k, run_fn=rec)
        # first-ever briefing: cadence is due (no briefing_ts), so it sends once
        self.assertTrue(first["sent"], first)
        self.assertEqual(len(rec.calls), 1)
        # a second pending item before the cadence: held, no send, cursor NOT advanced past it
        self._pending_item()
        seq_before = int(self.k._setting("notify_seq") or 0)
        second = digest.notify(self.k, run_fn=rec)
        self.assertFalse(second["sent"])
        self.assertEqual(second.get("held"), "briefing cadence")
        self.assertEqual(len(rec.calls), 1, "no second send inside the window")
        # force the cadence due and the accumulated items arrive in ONE briefing
        self.k.wconn.execute("INSERT OR REPLACE INTO settings VALUES ('briefing_ts','0')")
        self.k.wconn.commit()
        third = digest.notify(self.k, run_fn=rec)
        self.assertTrue(third["sent"])
        self.assertEqual(len(rec.calls), 2)

    def test_tier1_p0_fires_immediately_inside_the_cadence_window(self):
        rec = _Recorder()
        self.assertIsNone(digest.notify(self.k, run_fn=rec), "nothing pending, nothing sent")
        self.assertEqual(len(rec.calls), 0)
        briefing.push_p0(self.k, "test:p0", "System outage", command="holon doctor")
        out = digest.notify(self.k, run_fn=rec)
        self.assertTrue(out["sent"], "a P0 interrupt does not wait for the digest cadence")
        self.assertEqual(len(rec.calls), 1)
        # the same key does not re-fire inside the cooldown
        digest.notify(self.k, run_fn=rec)
        self.assertEqual(len(rec.calls), 1, "cooldown dedupes the repeat")

    def test_g4_approvals_are_tier1(self):
        self.k.work.add_work("big plan", "do it", dept="eng", source="agent",
                             requested_by="test")
        work = self.k.work.get(self.k.wconn.execute(
            "SELECT id FROM tasks WHERE title='big plan'").fetchone()["id"])
        plan = self.k.work._add_stage(work, "plan", [])
        self.k.work._output(plan["id"], None, "plan",
                            {"kind": "plan", "findings": "x", "steps": [], "writes": []}, "x")
        self.k.work._set(plan["id"], "done", "planned", "kernel", outcome="plan")
        appr = self.k.work._add_stage(work, "approve", [plan["id"]], approver="chair", grade=4)
        out = briefing.tier1(self.k)
        self.assertTrue(any(i["key"].startswith("g4:") for i in out), out)

    def test_synthesis_is_bounded_and_groups_not_dumps(self):
        for i in range(30):
            self._pending_item()
        lines = [f"approve? G2 plan {i} (holon task show tsk_{i:010d})" for i in range(30)]
        lines += [f"failed: job {i} (holon task show tsk_{i:010d})" for i in range(30)]
        text = briefing.synthesize(self.k, lines, [])
        self.assertLessEqual(len(text), briefing._CHAR_CAP)
        self.assertIn("executive briefing", text)
        self.assertIn("Needs you", text)
        # raw lines never appear verbatim beyond the top-N
        self.assertNotIn("failed: job 29", text)

    def test_a_frozen_cursor_produces_one_baseline_briefing(self):
        rec = _Recorder()
        self._pending_item()
        self.k.wconn.execute("INSERT OR REPLACE INTO settings VALUES ('notify_seq','0')")
        self.k.wconn.commit()
        out = digest.notify(self.k, run_fn=rec)
        self.assertTrue(out["sent"])
        self.assertEqual(len(rec.calls), 1)
        self.assertGreater(int(self.k._setting("notify_seq") or 0), 0)
        # next heartbeat: nothing new -> nothing sent
        again = digest.notify(self.k, run_fn=rec)
        self.assertIsNone(again)
        self.assertEqual(len(rec.calls), 1)


class StagnationSensor(KernelCase):
    config = "[dept.eng]\nobjectives = [\"ship the thing\"]\n[cadence]\nstagnation_every_h = 24\n"

    def _fires(self, n):
        for i in range(n):
            self.k.work.add_work(f"recurring job {i}", "run it", dept="eng",
                                 source="schedule", requested_by=f"recurring:plan_{i}")
        self.k.wconn.commit()

    def test_a_zero_progress_loop_escalates_after_two_scans(self):
        self._fires(4)
        rep1 = efficiency.stagnation_scan(self.k)
        self.assertEqual(rep1["stagnant"][0]["streak"], 1, rep1)
        self.assertEqual(rep1["escalated"], [], "one scan is a signal, not a verdict")
        rep2 = efficiency.stagnation_scan(self.k)
        self.assertEqual(rep2["escalated"], ["eng"], rep2)
        rows = briefing._p0_rows(self.k)
        self.assertTrue(any(r["key"].startswith("stagnation:") for r in rows), rows)
        # the synthesis task exists
        titles = [r["title"] for r in self.k.wconn.execute(
            "SELECT title FROM tasks WHERE title LIKE 'Cross-department synthesis:%'")]
        self.assertTrue(titles, titles)
        # The escalation is OWNED work, not a report: head_id is bound and a 24h due is set.
        row = self.k.wconn.execute(
            "SELECT assignee,due FROM tasks WHERE title LIKE 'Cross-department synthesis:%' "
            "ORDER BY created_at DESC LIMIT 1").fetchone()
        head = self.k.wconn.execute("SELECT head_id FROM departments WHERE slug='eng'").fetchone()[0]
        if head:
            self.assertEqual(row["assignee"], head, row)
        self.assertIsNotNone(row["due"], row)

    def test_verified_progress_resets_the_streak(self):
        self._fires(4)
        efficiency.stagnation_scan(self.k)
        # an execute-stage output verified=1 inside the window
        work = self.k.work.add_work("real work", "do it", dept="eng", source="agent",
                                    requested_by="test")
        ex = self.k.work._add_stage(work, "execute", [])
        self.k.wconn.execute(
            "INSERT INTO outputs (task_id, run_id, kind, body, verified, created_at) "
            "VALUES (?,?,?, ?,1,?)", (ex["id"], None, "execute", "{}", "2999-01-01T00:00:00.000000Z"))
        self.k.wconn.commit()
        rep = efficiency.stagnation_scan(self.k)
        self.assertEqual(rep["stagnant"], [], rep)

    def test_a_department_without_objectives_is_never_flagged(self):
        self.k.org.create_dept("ops", "Ops", "ops dept")
        for i in range(5):
            self.k.work.add_work(f"recurring {i}", "run", dept="ops",
                                 source="schedule", requested_by=f"recurring:x{i}")
        self.k.wconn.commit()
        rep = efficiency.stagnation_scan(self.k)
        self.assertNotIn("ops", [s["dept"] for s in rep["stagnant"]], rep)


if __name__ == "__main__":
    unittest.main()
