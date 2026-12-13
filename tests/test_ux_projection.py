"""`holon/ux/`: the shared projection & command façade (UX Wave 1, Task 1).

Zero-mock where the kernel can answer: `pulse` counts are read back out of
`work.db`, `inbox` tags `tsk_*` vs `msg_*` with the resolve verb each surface
must use, `dept_scorecard` computes a real failure rate, and `ux act` executes
+ audits each verb. The one patched seam is `doctor.run` — the 30 s pass the
TTL cache exists to avoid paying twice.
"""

import json
import unittest
from unittest import mock

from tests.helpers import KernelCase


class PulseProjection(KernelCase):
    def test_needs_you_breaks_down_and_matches_work_db(self):
        from holon.ux import views
        # one approval waiting, one question, one unacked chair dm
        w = self.add(title="Ship the report", dept="eng")
        approval = self.plan(w)
        q = self.add(title="Pick a colour", dept="eng")
        c = self.k.claim("plan", self.hod, task_id=q["id"])
        self.k.submit(c.run["id"], {"kind": "needs_input", "question": "which colour?"})
        self.k.work.post_message(f"emp:{self.dev1}", "chair", "heads up",
                                 kind="dm", ack_required=1)

        data = views.pulse(self.k)
        ny = data["needs_you"]
        self.assertEqual(1, ny["approvals_ready"])
        self.assertEqual(1, ny["questions_pending"])
        # the needs_input submit also drops a question message on the chair's
        # queue — the honest count is the table's own, not a hardcoded one
        expected_msgs = self.k.wconn.execute(
            "SELECT count(*) FROM messages WHERE to_ref=? AND acked_at IS NULL",
            ("chair",)).fetchone()[0]
        self.assertGreaterEqual(expected_msgs, 1)
        self.assertEqual(expected_msgs, ny["chair_messages_unacked"])
        self.assertEqual(ny["approvals_ready"] + ny["questions_pending"]
                         + ny["chair_messages_unacked"] + ny["critical_alerts"],
                         ny["total"],
                         "needs_you is the explicit sum of its four queues")
        # and the breakdown is the database's own count, not a restatement
        direct = self.k.wconn.execute(
            "SELECT count(*) FROM tasks WHERE stage='approve' AND status='ready'").fetchone()[0]
        self.assertEqual(direct, ny["approvals_ready"])

    def test_doctor_summary_is_ttl_cached(self):
        """The 30 s pass runs once per TTL window, not once per refresh."""
        from holon.ux import views
        calls = {"n": 0}

        def fake_run(k):
            calls["n"] += 1
            return [{"severity": "error", "check": "x.y", "message": "m"},
                    {"severity": "warning", "check": "a.b", "message": "m"}]

        with mock.patch("holon.integrity.doctor.run", fake_run):
            first = views.pulse(self.k)["doctor"]
            second = views.pulse(self.k)["doctor"]
        self.assertEqual(1, calls["n"], "the second pulse re-ran doctor inside the TTL")
        self.assertFalse(first["cached"])
        self.assertTrue(second["cached"])
        self.assertEqual(1, second["errors"])
        self.assertEqual(["x.y"], second["checks"])

    def test_doctor_cache_ttl_zero_disables(self):
        from holon.ux import views
        self.home.config_file.write_text(
            self.pipeline + "\n[ux]\ndoctor_cache_ttl_s = 0\n")
        self.k.close()
        from holon.execution.service import Kernel
        self.k = Kernel(self.home)
        calls = {"n": 0}

        def fake_run(k):
            calls["n"] += 1
            return []

        with mock.patch("holon.integrity.doctor.run", fake_run):
            views.pulse(self.k)
            views.pulse(self.k)
        self.assertEqual(2, calls["n"], "ttl 0 must not serve a cached summary")


    def test_an_expired_doctor_cache_is_served_stale_not_rerun(self):
        """UX Wave 2: the live web console's first pulse after the TTL expired
        re-ran the whole doctor pass inside a read (11 s measured). The
        contract now: an expired-but-present cache is served stale with
        `stale: True`; only a cold start (no file) runs the pass once."""
        from holon.ux import views
        calls = {"n": 0}

        def fake_run(k):
            calls["n"] += 1
            return [{"severity": "error", "check": "x.y", "message": "m"}]

        with mock.patch("holon.integrity.doctor.run", fake_run):
            views.pulse(self.k)
            self.assertEqual(calls["n"], 1, "cold start populates once")
            # expire the cache file in place
            path = views._doctor_cache_path(self.k)
            data = json.loads(path.read_text())
            data["at"] = 0
            path.write_text(json.dumps(data))
            doc = views.pulse(self.k)["doctor"]
        self.assertEqual(calls["n"], 1, "an expired cache re-ran doctor inside a read")
        self.assertTrue(doc["stale"])
        self.assertEqual(doc["errors"], 1)


class InboxProjection(KernelCase):
    def _needs_input_work(self):
        w = self.add(title="Answer me", dept="eng")
        c = self.k.claim("plan", self.hod, task_id=w["id"])
        self.k.submit(c.run["id"], {"kind": "needs_input", "question": "which region?"})
        return w

    def test_question_carries_task_answer_and_task_id(self):
        from holon.ux import views
        w = self._needs_input_work()
        data = views.inbox(self.k)
        q = data["groups"]["questions"]
        self.assertEqual(1, len(q))
        self.assertEqual(w["id"], q[0]["resolve_id"])
        self.assertEqual("task answer", q[0]["resolve_verb"],
                         "a tsk_* id resolves through task answer, never msg reply")

    def test_unacked_dm_and_proposal_surface_with_msg_verbs(self):
        from holon.ux import views
        dm = self.k.work.post_message(f"emp:{self.dev1}", "chair", "a note",
                                      kind="dm", ack_required=1)
        prop = self.k.work.post_message(f"emp:{self.dev2}", "chair", "a proposal",
                                        kind="proposal", ack_required=1)
        ask = self.k.work.post_message(f"emp:{self.dev1}", "chair", "which key?",
                                       kind="question", ack_required=1)
        data = views.inbox(self.k)
        msgs = {m["id"]: m for m in data["groups"]["messages"]}
        self.assertEqual({dm, prop, ask}, set(msgs),
                         "unacked dm/proposal/question must all reach the chair inbox")
        self.assertEqual("msg ack", msgs[dm]["resolve_verb"])
        self.assertEqual("msg ack", msgs[prop]["resolve_verb"])
        self.assertEqual("msg reply", msgs[ask]["resolve_verb"])
        for m in msgs.values():
            self.assertTrue(m["id"].startswith("msg_"))

    def test_open_incidents_group_by_cause_not_raw_rows(self):
        from holon.ux import views
        for i in range(3):
            w = self.add(title=f"Incident: doctor reports code.dirty #{i}", dept="eng")
            with self.k.wconn:
                pass
            self.k.wconn.execute(
                "UPDATE tasks SET status='open', task_class='incident', stage=NULL "
                "WHERE id=?", (w["id"],))
        self.k.wconn.commit()
        data = views.inbox(self.k)
        inc = data["groups"]["incidents"]
        self.assertEqual(1, len(inc), "three rows of one cause are one group")
        self.assertEqual(3, inc[0]["count"])
        self.assertEqual(3, len(inc[0]["ids"]))

    def test_acked_messages_do_not_surface(self):
        from holon.ux import views
        mid = self.k.work.post_message(f"emp:{self.dev1}", "chair", "seen",
                                       kind="dm", ack_required=1)
        self.k.work.ack([mid])
        data = views.inbox(self.k)
        self.assertEqual([], data["groups"]["messages"])


class DeptScorecardProjection(KernelCase):
    def test_failure_rate_is_computed_from_real_rows(self):
        from holon.ux import views
        # two finished works in eng: one done, one failed
        ok = self.add(title="good work", dept="eng")
        self.k.work._set(ok["id"], "done", "verified", "kernel")
        bad = self.add(title="bad work", dept="eng")
        self.k.work._set(bad["id"], "failed", "crashed", "kernel")
        data = views.dept_scorecard(self.k, days=7, dept="eng")
        d = data["departments"][0]
        self.assertEqual("eng", d["dept"])
        self.assertEqual(0.5, d["failure_rate_7d"])
        self.assertEqual(2, d["works"]["total_7d"])
        self.assertIn("runs_7d", d)
        self.assertIn("schedules", d)
        self.assertIn("genome", d)

    def test_unknown_dept_is_not_found(self):
        from holon.ux import views
        from holon.execution.work import NotFound
        with self.assertRaises(NotFound):
            views.dept_scorecard(self.k, dept="nosuch")


class UxAct(KernelCase):
    def test_task_answer_flips_needs_input_and_audits(self):
        from holon.ux import act
        w = self.add(title="Answer me", dept="eng")
        c = self.k.claim("plan", self.hod, task_id=w["id"])
        self.k.submit(c.run["id"], {"kind": "needs_input", "question": "which region?"})
        out = act.run(self.k, "task-answer", w["id"], "eu-west")
        self.assertTrue(out["applied"])
        self.assertEqual("open", self.k.work.get(w["id"])["status"])
        ev = self.k.wconn.execute(
            "SELECT * FROM events WHERE entity='ux' AND entity_id='act' "
            "AND to_status='task-answer' ORDER BY seq DESC LIMIT 1").fetchone()
        self.assertIsNotNone(ev, "the router's own audit row was not written")

    def test_msg_ack_and_msg_reply_hit_the_message_surface(self):
        from holon.ux import act
        mid = self.k.work.post_message(f"emp:{self.dev1}", "chair", "ping",
                                       kind="dm", ack_required=1)
        act.run(self.k, "msg-ack", mid)
        row = self.k.wconn.execute("SELECT acked_at FROM messages WHERE id=?",
                                   (mid,)).fetchone()
        self.assertIsNotNone(row["acked_at"])
        ask = self.k.work.post_message(f"emp:{self.dev1}", "chair", "which key?",
                                       kind="question", ack_required=1)
        out = act.run(self.k, "msg-reply", ask, "the staging key")
        self.assertTrue(out["applied"])
        thread = self.k.work.thread(ask)
        self.assertTrue(any(m["kind"] == "answer" for m in thread),
                        "msg-reply did not land in the answered thread")

    def test_plan_approve_and_reject_route_to_decide(self):
        from holon.ux import act
        w = self.add(title="Approve me", dept="eng")
        approval = self.plan(w)
        out = act.run(self.k, "plan-approve", approval["id"])
        self.assertTrue(out["applied"])
        decided = self.k.work.get(approval["id"])
        self.assertEqual("done", decided["status"])
        self.assertEqual("approve", decided["outcome"],
                         "the approval row records WHAT was decided, not just that it closed")

        w2 = self.add(title="Reject me", dept="eng")
        a2 = self.plan(w2)
        with self.assertRaises(act.ActRefused):
            act.run(self.k, "plan-reject", a2["id"])      # no confirm
        with self.assertRaises(act.ActRefused):
            act.run(self.k, "plan-reject", a2["id"], confirm=True)  # no note
        out = act.run(self.k, "plan-reject", a2["id"], note="wrong scope", confirm=True)
        self.assertTrue(out["applied"])
        self.assertEqual("reject", self.k.work.get(a2["id"])["outcome"])

    def test_destructive_verbs_need_confirm(self):
        from holon.ux import act
        w = self.add(title="Doomed", dept="eng")
        with self.assertRaises(act.ActRefused):
            act.run(self.k, "task-cancel", w["id"])
        out = act.run(self.k, "task-cancel", w["id"], confirm=True)
        self.assertTrue(out["applied"])
        self.assertEqual("cancelled", self.k.work.get(w["id"])["status"])

    def test_unknown_verb_and_missing_text_refuse(self):
        from holon.ux import act
        with self.assertRaises(act.ActRefused):
            act.run(self.k, "nonsense", "x")
        w = self.add(title="Answer me", dept="eng")
        c = self.k.claim("plan", self.hod, task_id=w["id"])
        self.k.submit(c.run["id"], {"kind": "needs_input", "question": "q?"})
        with self.assertRaises(act.ActRefused):
            act.run(self.k, "task-answer", w["id"], "")

    def test_triage_dry_run_then_apply(self):
        from holon.ux import act
        from datetime import datetime, timedelta, timezone
        old = (datetime.now(timezone.utc) - timedelta(hours=48)).strftime(
            "%Y-%m-%dT%H:%M:%S.%fZ")
        wid = self.add(title="Incident: doctor reports code.dirty", dept="eng")
        self.k.wconn.execute(
            "UPDATE tasks SET status='open', task_class='incident', stage=NULL, "
            "created_at=? WHERE id=?", (old, wid["id"]))
        self.k.wconn.commit()
        dry = act.run(self.k, "triage", "doctor reports",
                      older_than_hours=24)
        self.assertTrue(dry["result"]["dry_run"])
        self.assertEqual([wid["id"]], [c["id"] for c in dry["result"]["candidates"]])
        self.assertEqual("open", self.k.work.get(wid["id"])["status"],
                         "a dry run must not cancel anything")
        with self.assertRaises(act.ActRefused):
            act.run(self.k, "triage", "doctor reports", older_than_hours=24, apply=True)
        out = act.run(self.k, "triage", "doctor reports", older_than_hours=24,
                      apply=True, confirm=True)
        self.assertEqual([wid["id"]], out["result"]["cancelled"])
        self.assertEqual("cancelled", self.k.work.get(wid["id"])["status"])


class UxCli(KernelCase):
    """The commands dispatch through the registry like every other verb."""

    def _main(self, *argv):
        import io
        import contextlib
        from holon.cli import main
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = main(["--home", str(self.home.root), *argv])
        return rc, buf.getvalue()

    def test_ux_pulse_inbox_scorecard_evolution_answer_json(self):
        rc, out = self._main("ux", "pulse", "--json")
        self.assertEqual(0, rc)
        data = json.loads(out)
        self.assertIn("needs_you", data)
        self.assertIn("doctor", data)
        for view in ("inbox", "dept-scorecard", "evolution"):
            rc, out = self._main("ux", view, "--json")
            self.assertEqual(0, rc, view)
            json.loads(out)

    def test_ux_act_runs_through_the_registry(self):
        w = self.add(title="CLI answer me", dept="eng")
        c = self.k.claim("plan", self.hod, task_id=w["id"])
        self.k.submit(c.run["id"], {"kind": "needs_input", "question": "q?"})
        self.k.close()
        rc, out = self._main("ux", "act", "task-answer", w["id"], "yes")
        self.assertEqual(0, rc, out)
        from holon.execution.service import Kernel
        k2 = Kernel(self.home)
        try:
            self.assertEqual("open", k2.work.get(w["id"])["status"])
        finally:
            k2.close()


if __name__ == "__main__":
    unittest.main()
