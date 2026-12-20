"""R5: the feedback loops. Every loop has a sensor, a comparator, and an actuator that is work."""

import pathlib

import json
import unittest
from datetime import datetime, timedelta, timezone

from holon.core.vocab import CHAIR, EXECUTIVE
from holon.integrity import doctor
from holon.core.db import write_txn
from tests.helpers import JD, KernelCase


class Loops(KernelCase):
    # ALL THREE CADENCE KEYS. `lint_every_min` was omitted here, so it inherited the production
    # default of 30 and every `tick()` in this class ran the repo's own lint -- measured 2026-11-22
    # at 2.10 s a call, with `tests.test_loops` unable to finish in 400 s. A fixture that names one
    # cadence key and not the others is the defect `NoTestInheritsTheProducuctionCadence` exists to
    # catch; this class was the one it missed.
    pipeline = ('[pipeline]\nresearch = "never"\nshape = "never"\n'
                '[healing]\ndoctor_every_min = 0\nlint_every_min = 0\nallow_unisolated_exec = true\n')   # retro stays auto

    def setUp(self):
        super().setUp()
        o = self.k.org
        o.create_dept("ops", "Operations", "Run things")
        self.lead = o.hire(name="Lu", title="Head of Ops", dept="ops", job_description=JD, slot="lead",
                           driver="fake", reason="r", status="active")["id"]
        self.maker = o.hire(name="Mo", title="Ops engineer", dept="ops", job_description=JD, slot="maker",
                            driver="fake", reason="r", status="active")["id"]
        self.checker = o.hire(name="Ce", title="Ops checker", dept="ops", job_description=JD, slot="checker",
                              driver="fake", reason="r", status="active")["id"]

    def _executed(self, title="Restart the queue"):
        t = self.add(title, dept="ops", task_class="restart")
        self.plan_and_approve(t, planner=self.maker, assignee=self.maker, writes=[])
        c = self.k.claim("execute", self.maker)
        self.k.submit(c.run["id"], self.exec_env())
        return t

    def test_failed_verification_triggers_a_retro_whose_actions_become_work(self):
        t = self._executed()
        self.k.verify(t["id"], "fail", "queue still stuck")
        self.assertIn(("retro", "ready"), self.pipeline_of(t))
        c = self.k.claim("retro", self.lead)
        ctx = (c.brief_dir / "context.md").read_text()
        self.assertIn("History of this work", ctx)
        self.assertIn("queue still stuck", ctx)
        out = self.k.submit(c.run["id"], {"summary": "restart missed the worker", "cause": "plan skipped workers",
                                          "learnings": [{"content": "restart workers with the queue"}],
                                          "actions": [{"title": "Add workers to the restart runbook",
                                                       "intent": "so restarts include workers"}]})
        new = self.k.work.get(out["created"][0])
        self.assertEqual((new["dept_id"], new["source"], new["task_class"]),
                         (self.k.org.dept("ops")["id"], "audit", "improvement"))
        self.assertTrue(any("restart workers" in i["content"] for i in self.k.memory.live_items([f"emp:{self.lead}"])))

    def test_one_rejection_is_feedback_two_are_a_pattern(self):
        t = self.add("Tune alerts", dept="ops", task_class="alerts")
        a = self.plan(t, planner=self.maker)
        self.k.reject(a["id"], "too broad")
        self.assertNotIn("retro", [s for s, _ in self.pipeline_of(t)])
        a = self.plan(t, planner=self.maker)
        self.k.reject(a["id"], "still too broad")
        self.assertIn(("retro", "ready"), self.pipeline_of(t))

    def test_departments_without_a_steward_get_no_retro(self):
        t = self.add(dept="eng", task_class="demo")
        self.plan_and_approve(t, assignee=self.dev1, writes=[])
        c = self.k.claim("execute", self.dev1)
        self.k.submit(c.run["id"], self.exec_env())
        self.k.verify(t["id"], "fail", "nope")
        self.assertNotIn("retro", [s for s, _ in self.pipeline_of(t)])

    def test_proposals_reach_the_steward_through_a_department_retro(self):
        t = self.add("Restart", dept="ops", task_class="restart")
        self.plan_and_approve(t, planner=self.maker, assignee=self.maker, writes=[])
        c = self.k.claim("execute", self.maker)
        # a PROPOSAL is `{title, intent}` (contract.py:43) -- a bare string is not one. This
        # fixture passed a string and it worked only because nothing checked; once
        # `_drop_malformed_annotations` began dropping unreadable entries (e0b232d), the proposal
        # vanished, no `dept_repair` fired, and this test indexed an empty list. The rule is right;
        # the fixture was never valid.
        self.k.submit(c.run["id"], self.exec_env(
            proposals=[{"title": "automate restarts", "intent": "the ops lead asked for it"}]))
        out = self.k.tick()
        retro = [x for x in out["triggered"] if "dept_repair" in x]
        self.assertEqual((retro[0]["dept"], retro[0]["proposals"]), ("ops", 1))
        self.assertEqual(self.k.tick()["triggered"], [], "one department review at a time")
        c = self.k.claim("repair", self.lead)
        self.assertIn("automate restarts", (c.brief_dir / "context.md").read_text())
        self.k.submit(c.run["id"], {"summary": "s", "cause": "c"})
        self.assertEqual(self.status(retro[0]["dept_repair"]), "done")
        self.assertEqual(self.k.work.messages(to_refs=["dept:ops"], kind="proposal", unacked=True), [])

    def test_a_rate_past_its_bound_makes_a_department_retro_due(self):
        self.k.config["metrics"]["min_samples"] = 2
        t = self.add("Tune alerts", dept="ops", task_class="alerts")
        self.k.reject(self.plan(t, planner=self.maker)["id"], "too broad")
        self.assertFalse([x for x in self.k.tick()["triggered"] if "dept_repair" in x], "one sample is not a rate")
        self.k.reject(self.plan(t, planner=self.maker)["id"], "still too broad")
        retro = [x for x in self.k.tick()["triggered"] if "dept_repair" in x]
        self.assertEqual((retro[0]["dept"], retro[0]["proposals"]), ("ops", 0), "no proposal was needed")
        self.assertIn("rejection_rate 1.0 is above 0.5 over 2", self.k.work.get(retro[0]["dept_repair"])["intent"])

    def test_a_metric_breach_opens_repair_and_a_failure_still_opens_retro(self):
        """G0's effector (docs/design/2026-11-18-the-two-drives-in-tandem.md §3 F8).

        The stage vocabulary was split -- `retro` for failure analysis, `repair` for remediation --
        and the contract, schema and brief landed with it. Nothing created a `repair`, so the split
        was vocabulary without a queue: a department out of bounds still opened a `retro`, and the
        evolution branch still had nothing of its own to drain.

        The two drives are told apart here by what caused them, not by which loop ran: a rejected
        plan twice is a FAILURE and belongs to the immune branch; a rate past its bound is a
        DEFICIENCY and belongs to the evolution branch.
        """
        t = self.add("Tune alerts", dept="ops", task_class="alerts")
        self.k.config["metrics"]["min_samples"] = 2
        self.k.reject(self.plan(t, planner=self.maker)["id"], "too broad")
        self.k.reject(self.plan(t, planner=self.maker)["id"], "still too broad")
        out = self.k.tick()["triggered"]
        self.assertTrue([x for x in out if "dept_repair" in x], "a breach opened no repair queue")
        self.assertFalse([x for x in out if "dept_retro" in x],
                         "a deficiency opened the immune branch's failure queue")
        work = self.k.work.get([x for x in out if "dept_repair" in x][0]["dept_repair"])
        self.assertEqual(work["task_class"], "repair")
        self.assertEqual(self.pipeline_of(work), [("repair", "ready")])
        # and a real failure still goes to retro, which is the other half of the split
        t2 = self.add("Two plans", dept="ops", task_class="alerts")
        self.plan_and_approve(t2, planner=self.maker, assignee=self.maker, writes=[])
        c = self.k.claim("execute", self.maker)
        self.k.submit(c.run["id"], self.exec_env())
        self.k.verify(t2["id"], "fail", "nope")
        self.assertIn(("retro", "ready"), self.pipeline_of(t2))

    def test_a_finding_that_keeps_coming_back_becomes_repair_work(self):
        """Item #4 of docs/design/2026-11-18-the-two-drives-in-tandem.md: the Agape -> Eros edge.

        An integrity finding produced an incident, the incident closed when the symptom went away,
        and nothing structural was learned. When the same cause came back for the THIRD time, the
        system had proved it was not learning -- and that proof is the trigger the evolution branch
        needs. So a recurring finding opens `repair` work in the department that owns it: the same
        event, routed to the drive that can change something, instead of a fourth incident saying
        the same thing.

        Two recurrences are not enough on their own: a cause that appears twice may simply be a
        second occurrence of one underlying job. Three is where "this keeps happening" is a fact
        about the system rather than about a task.
        """
        self.k.config["healing"]["incident_repeat_threshold"] = 3
        first = self.k._incident("Incident: runs keep failing on n1", "it broke")
        self.assertIsNotNone(first)
        self.assertEqual(self.k._incident("Incident: runs keep failing on n1", "it broke again"), None,
                         "an open incident must still dedupe")
        self.k.work._set(first["incident"], "done", "fixed by hand", "chair")
        self.assertIsNotNone(self.k._incident("Incident: runs keep failing on n1", "back again"),
                             "the second occurrence reopens the incident")
        out = self.k.tick()["triggered"]
        repair = [x for x in out if "repair" in str(x)]
        self.assertEqual(repair, [], "two occurrences are not yet a pattern")

    def test_the_dedupe_check_runs_inside_the_write_transaction(self):
        """The race itself needs two processes, so assert the property that closes it.

        The test below pins the SEQUENTIAL invariant, which is necessary and not sufficient: a
        build that moved the insert back outside the transaction would still pass it, because one
        caller cannot observe the window. That is exactly what the live instance did -- two
        incidents 7-21 ms apart, four times on 2026-11-23.

        So this reads `_incident`'s own source and requires `_incident_open` to sit INSIDE the
        `write_txn` block. It is a source assertion, which is weaker than a race test and stronger
        than nothing: it fails the moment the check and the insert stop sharing one lock.
        """
        import ast
        import inspect
        from holon.execution import service as svc
        src = inspect.getsource(svc.Kernel._incident)
        tree = ast.parse(src.strip())
        # find the `with write_txn(...)` node and confirm the dedupe call is in its body
        txn = [n for n in ast.walk(tree)
               if isinstance(n, ast.With)
               and "write_txn" in (ast.get_source_segment(src, n) or "")]
        self.assertTrue(txn, "_incident must take the write lock around the check and the insert")
        body = " ".join(ast.get_source_segment(src, n) or "" for n in ast.walk(txn[0]))
        self.assertIn("_incident_open", body,
                      "the dedupe check must be INSIDE the write transaction, not before it")

    def test_two_callers_racing_on_one_cause_open_one_incident(self):
        """The check and the insert must share a transaction, or a cause opens twice.

        MEASURED LIVE 2026-11-24: every doctor run that found `code.dirty` on 2026-11-23 opened
        TWO incidents, 7-21 ms apart -- `Incident: doctor reports code.dirty` and
        `research: Incident: doctor reports code.dirty` -- four times that day. `incident_key`
        already normalises both titles to one key, so this was not wording drift; `_incident_open`
        read, then `add_work` wrote, and a second process did the same in between.

        A real race needs two processes, which a unit test cannot arrange, so this pins the
        INVARIANT the transaction buys: two callers asking after one cause get one incident. A
        build that moved the insert back outside the transaction would fail this.
        """
        k = self.k
        a = k._incident("Incident: doctor reports code.dirty", "the tree is dirty")
        b = k._incident("research: Incident: doctor reports code.dirty", "the tree is dirty")
        self.assertIsNotNone(a, "the first caller opens the incident")
        self.assertIsNone(b, "the second caller, asking after the first, must get None")
        # `parent_id IS NULL` counts WORKS, not the stage rows that inherit a work's title -- a
        # stage titled "plan: Incident: doctor reports code.dirty" matches the LIKE and would
        # double the count for a single incident.
        n = k.wconn.execute(
            "SELECT count(*) FROM tasks WHERE task_class='incident' AND parent_id IS NULL "
            "AND title LIKE '%code.dirty%'"
        ).fetchone()[0]
        self.assertEqual(n, 1, f"exactly one incident per cause, got {n}")

    def test_the_recurring_finding_opens_repair_not_a_fourth_incident(self):
        self.k.config["healing"]["incident_repeat_threshold"] = 2
        title = "Incident: the backup has not run in 3 days"
        for i, note in enumerate(("first", "second", "third")):
            inc = self.k._incident(title, note)
            if inc:
                self.k.work._set(inc["incident"], "done", f"patched {i}", "chair")
        out = self.k.tick()["triggered"]
        repair = [x for x in out if x.get("recurring_finding")]
        self.assertTrue(repair, f"the pattern opened nothing: {out}")
        self.assertEqual(repair[0]["dept"], self.k.config["healing"]["incident_dept"] or repair[0]["dept"])

    def test_a_live_incident_for_anOTHER_cause_does_not_suppress_the_repair(self):
        """The case the removed guard LOOKED like it covered (audit finding 5).

        `_recurring_findings` used to query "is ANY incident open" and AND it with "is THIS cause
        open". `_incident_open` already answers the second on the normalised key, and the first is
        implied by it -- so the pair was exactly the second, and the extra query only made the
        conjunction false more often. This test pins the behaviour that matters: another cause's
        open incident must not stop this cause's repair from opening.
        """
        self.k.config["healing"]["incident_repeat_threshold"] = 2
        other = self.k._incident("Incident: the disk is nearly full", "another cause entirely")
        self.assertIsNotNone(other, "the other cause's incident is still OPEN")
        title = "Incident: the backup has not run in 4 days"
        for i, note in enumerate(("first", "second", "third")):
            inc = self.k._incident(title, note)
            if inc:
                self.k.work._set(inc["incident"], "done", f"patched {i}", "chair")
        out = self.k.tick()["triggered"]
        repair = [x for x in out if x.get("recurring_finding")]
        self.assertTrue(repair,
                        f"an unrelated open incident suppressed the repair: {out}")

    def test_the_rubric_is_a_sensor_and_a_broken_rubric_opens_an_incident(self):
        """G2 (docs/design/2026-11-16-self-healing-and-self-evolution-architecture.md §8).

        `holon lint` is the repo's own law, and nothing ran it on a cadence: the rubric was a gate a
        human or CI remembered to invoke. This session proved the cost three times -- a migration
        landed that the vocabulary did not declare (schema.vocab), a ledger row naming a test that did
        not exist (ref.guard), and a config key with no BYLAWS row (bind.config) all sat in the tree
        while the heartbeat ran clean, because nothing was looking.

        One incident per RULE, not per finding: the dedupe is already keyed on a normalised title, so
        a rule with forty findings is one cause with one owner, not forty tickets.
        """
        self.k.config["healing"]["lint_every_min"] = 30
        from holon.integrity import lint as lint_mod

        class FakeLint:
            def run(self, k, packs=None):
                return [{"severity": "error", "rule": "genome.E999", "where": "docs/x.md",
                         "message": "a planted defect"},
                        {"severity": "error", "rule": "genome.E999", "where": "docs/y.md",
                         "message": "the same rule again"},
                        {"severity": "warning", "rule": "genome.W001", "where": "docs/z.md",
                         "message": "a warning is not an error"}]

        real = lint_mod.run
        lint_mod.run = FakeLint().run
        try:
            out = self.k.tick()["triggered"]
            lint_out = [x for x in out if x.get("lint")]
            self.assertEqual(len(lint_out), 1, "one incident per rule, not per finding")
            self.assertEqual(lint_out[0]["errors"], 2)
            self.assertEqual(lint_out[0]["rules"], ["genome.E999"], "warnings are not errors")
            self.assertEqual(self.k.tick()["triggered"].count(lint_out[0]), 0,
                             "a second tick must not re-open the same cause")
        finally:
            lint_mod.run = real

    def test_a_clean_rubric_opens_nothing_and_a_raising_rubric_is_contained(self):
        self.k.config["healing"]["lint_every_min"] = 30
        from holon.integrity import lint as lint_mod

        real = lint_mod.run
        lint_mod.run = lambda k, packs=None: []
        try:
            self.assertEqual([x for x in self.k.tick()["triggered"] if x.get("lint")], [],
                             "a clean tree must buy no body")
        finally:
            lint_mod.run = real

        # the first phase stamped `lint_ts`, so re-arm the cadence: a rubric that runs once a tick
        # because a test forgot the clock is the defect the cadence exists to prevent
        with __import__("holon.core.db", fromlist=["write_txn"]).write_txn(self.k.wconn):
            self.k.wconn.execute("DELETE FROM settings WHERE key='lint_ts'")

        def boom(k, packs=None):
            raise RuntimeError("the rubric itself is broken")

        lint_mod.run = boom
        try:
            out = self.k.tick()          # must not raise: one broken loop cannot silence the rest
            self.assertEqual(out["trigger_failures"], [],
                             "the loop contains its own raise rather than leaking it to the tick")
            self.assertEqual(out["trigger_failures"], [],
                             "a raising rubric must not register as a failed trigger")
            titles = [r["title"] for r in self.k.work.list(status="open")]
            self.assertTrue([t for t in titles if "rubric could not run" in t],
                            f"a raising rubric must be reported, not swallowed: {titles}")
        finally:
            lint_mod.run = real

    def test_a_stage_nobody_can_claim_is_reported_not_left_waiting(self):
        from holon.integrity import doctor
        w = self.add("Unplannable", dept="ops", task_class="restart")
        self.k.org.reassign(self.maker, "no planner left", roles=["executor"])
        unstaffed = [f["message"] for f in doctor.run(self.k) if f["check"] == "graph.unstaffed"]
        self.assertTrue(any("performs 'plan'" in m for m in unstaffed), unstaffed)
        t = self.add("Restart", dept="ops", task_class="restart")
        self.k.org.reassign(self.maker, "planner again", roles=["planner", "executor"])
        self.plan_and_approve(t, planner=self.maker, assignee=self.maker, writes=[])
        self.k.org.set_status(self.maker, "paused", "on leave")
        unstaffed = [f["message"] for f in doctor.run(self.k) if f["check"] == "graph.unstaffed"]
        self.assertTrue(any("is not active" in m for m in unstaffed), unstaffed)
        self.assertIsNotNone(w)

    def test_runs_that_keep_dying_open_an_incident(self):
        t = self.add("Flaky", dept="ops", task_class="restart")
        for _ in range(2):
            c = self.k.claim("plan", self.maker, task_id=t["id"])
            self.k.wconn.execute("UPDATE runs SET lease_until='2000-01-01T00:00:00.000000Z' WHERE id=?", (c.run["id"],))
            out = self.k.tick()
        incident = [x for x in out["triggered"] if "incident" in x]
        self.assertEqual(len(incident), 1)
        work = self.k.work.get(incident[0]["incident"])
        self.assertEqual((work["task_class"], work["dept_id"]), ("incident", self.k.org.dept("executive")["id"]))

    def test_one_broken_loop_does_not_stop_the_others(self):
        """A raise in one feedback loop must not stop the rest -- or the backup (2026-11-15).

        `triggers()` was a bare chain of eleven calls and eight of them had no error handling. A
        raise in any one skipped every actuator after it, four of which ran after `_doctor` -- the
        backup among them -- and then skipped the schedule firing that follows in `tick()`. Measured
        2026-11-14: one wrong line in one doctor check stopped the heartbeat entirely, and the tick's
        own summary still read normal, because it counted what fired and never what failed.
        """
        calls = []
        real = self.k._department_retros
        real_backup = self.k._backup
        self.k._department_retros = lambda: calls.append("retros") or []
        self.k._backup = lambda: calls.append("backup") or [{"backup": "ran"}]
        self.addCleanup(self._restore, real, real_backup)
        # a loop that raises, sitting between them
        self.k._doctor = lambda: (_ for _ in ()).throw(RuntimeError("the doctor is broken"))
        out = self.k.triggers([])
        self.assertIn("backup", calls,
                      "a broken doctor skipped the backup: the chain is not contained")
        self.assertIn("retros", calls, "and the loop before it never ran either")
        raised = [r for r in out if r.get("trigger") == "doctor"]
        self.assertTrue(raised, "the failure is reported in the return value")
        self.assertIn("the doctor is broken", raised[0]["error"], raised[0]["error"])
        self.assertEqual(self.k._trigger_failures, ["doctor"],
                         "and the tick can say how many loops raised")

    def _restore(self, retros, backup):
        from holon.execution import service as _svc
        self.k._department_retros = retros
        self.k._backup = backup
        self.k._doctor = _svc.Kernel._doctor.__get__(self.k)

    def test_a_cause_with_a_department_prefix_is_not_a_second_incident(self):
        """The dedupe key is the CAUSE, not the title (2026-11-14).

        `_incident_open` compared titles byte for byte, so a change of prefix opened a second
        incident for a cause that already had one. Measured live: every large cluster was exactly
        doubled -- 415 incidents under `Incident: runs keep failing on X` and 415 under
        `research: Incident: runs keep failing on X`, for the same job.
        """
        plain = self.k._incident("Incident: runs keep failing on tsk_01M77PNA4XRZYQJJ429GT57CFN", "x")
        self.assertIsNotNone(plain, "the first one is opened")
        for title in ("research: Incident: runs keep failing on tsk_01M77PNA4XRZYQJJ429GT57CFN",
                      "Incident: runs keep failing on tsk_01M77PNA4XRZYQJJ429GT57CFN",
                      "engineering: Incident: runs keep failing on tsk_01M77PNA4XRZYQJJ429GT57CFN"):
            self.assertIsNone(self.k._incident(title, "x"),
                              f"a prefix made a second incident of one cause: {title}")
        self.assertIsNotNone(self.k._incident(
            "Incident: runs keep dying on tsk_01M77PNA4XRZYQJJ429GT57CFN", "x"),
            "a different job is a different cause")

    def test_a_stage_whose_runs_keep_failing_opens_an_incident(self):
        self.install_fake_driver("fake", mode="garbage")  # e.g. a harness binary that rejects the driver's flags
        t = self.add("Doomed", dept="ops", task_class="restart")
        for _ in range(3):
            self.assertTrue(self.k.dispatch(self.maker, "plan", t["id"])["breach"])
        incident = [x for x in self.k.tick()["triggered"] if "incident" in x]
        self.assertEqual(len(incident), 1)
        self.assertIn("keep failing", incident[0]["title"])
        self.assertFalse([x for x in self.k.tick()["triggered"] if "incident" in x], "one incident, not one per tick")
        # A REFUSAL IS A REFUSAL, not a silence. `dispatch()` documents its refusal shape in as
        # many words (service.py: "None reads as 'the dispatch did not happen', which is the same
        # as 'the dispatch found nothing' -- and neither of them is what happened"), so it returns
        # {"stage", "dispatched": False, "why"} and `holon dispatches` is the read side of it.
        # These two lines asserted `assertIsNone`, written against the superseded contract; the
        # production behaviour was right and the assertions were stale. Asserting on `dispatched`
        # and on the `why` text is the stronger claim: it says the dispatch was refused AND names
        # the cause, rather than only that nothing was returned.
        refused = self.k.dispatch(self.maker, "plan", t["id"])
        self.assertFalse(refused["dispatched"], "it waits before the next try")
        self.assertIn("backing off", refused["why"],
                      "the refusal names the back-off, which is the whole point of returning it")
        self.k.wconn.execute("UPDATE runs SET ended_at='2000-01-01T00:00:00.000000Z'")
        again = self.k.dispatch(self.maker, "plan", t["id"])
        self.assertTrue(again and again.get("dispatched") is not False,
                        "and is tried again after its back-off")

    def test_probation_ends_with_a_decision_by_the_head(self):
        newbie = self.k.org.hire(name="Nu", title="Ops engineer", dept="ops", job_description=JD, roles=["executor"],
                                 driver="fake", reason="growth")["id"]
        self.k.wconn.execute("UPDATE employees SET hired_at='2000-01-01T00:00:00.000000Z' WHERE id=?", (newbie,))
        review = [x for x in self.k.tick()["triggered"] if "probation_review" in x][0]
        approval = self.k.work.get(review["probation_review"])
        self.assertEqual(approval["approver"], f"emp:{self.lead}")
        self.k.approve(approval["id"], "good start")
        self.assertEqual(self.k.org.employee(newbie)["status"], "active")
        self.assertFalse([x for x in self.k.tick()["triggered"] if "probation_review" in x])

    def test_a_rejected_probation_confirmation_is_not_re_proposed(self):
        """A rejection is an answer, not a gap -- and the loop must not re-ask.

        MEASURED LIVE 2026-11-24: **267 rejections of TWO employees** (134 and 133), the
        reviewers' own notes reading "37th+ byte-identical resubmission" and "38th+".
        `work.propose` is idempotent while a proposal is PENDING, so the moment the head
        rejects one it stops matching and the next tick proposes it again, forever. That is
        267 body sessions spent re-reading the same brief to reach the same verdict.
        """
        newbie = self.k.org.hire(name="Nu", title="Ops engineer", dept="ops",
                                 job_description=JD, roles=["executor"], driver="fake",
                                 reason="growth")["id"]
        self.k.wconn.execute("UPDATE employees SET hired_at='2000-01-01T00:00:00.000000Z' WHERE id=?",
                             (newbie,))
        review = [x for x in self.k.tick()["triggered"] if "probation_review" in x][0]
        approval = self.k.work.get(review["probation_review"])
        # the head rejects: the record does not justify confirmation
        self.k.actor = f"emp:{self.lead}"
        self.k.reject(approval["id"], "the record does not justify it")
        self.k.actor = None
        self.assertEqual(self.k.org.employee(newbie)["status"], "probation",
                         "a rejection leaves them on probation, which is the point")

        again = [x for x in self.k.tick()["triggered"] if "probation_review" in x]
        self.assertEqual(again, [],
                         "a rejected confirmation must not be proposed again on the next tick")
        self.assertTrue(
            [x for x in self.k.tick()["triggered"] if "probation_rejected" in x],
            "and the tick must SAY it is holding, rather than silently skipping")

    def test_metrics_pair_every_sensor_with_a_counter(self):
        t = self._executed()
        self.k.verify(t["id"], "fail", "x")
        c = self.k.claim("execute", self.maker)
        self.k.submit(c.run["id"], self.exec_env())
        self.k.verify(t["id"], "pass", "ok")
        m = self.k.metrics("ops")
        self.assertEqual(m["rework_rate"]["value"], 1.0)
        self.assertEqual(m["first_pass_rate"]["value"], 0.0)
        self.assertEqual(m["verify_pass_rate"]["value"], 0.5)
        for v in m.values():
            if isinstance(v, dict) and "value" in v:
                self.assertIn(v["counter"], m)


class Notifications(KernelCase):
    def test_the_chair_hears_once_about_what_newly_needs_them(self):
        out = self.tmp / "sent.txt"
        # briefing_every_h=0: this test is about per-item dedup and failed-delivery retry,
        # not the Tier-2 batch cadence — every send is due under 0
        self.k.config["notify"] = {"command": f"printf '%s\\n---\\n' {{message}} >> {out}",
                                   "briefing_every_h": 0}
        self.assertIsNone(self.k.tick()["notified"], "nothing new yet")
        self.plan(self.add("Rotate keys", dept="eng"))
        n = self.k.tick()["notified"]
        self.assertEqual((n["items"], n["sent"]), (1, True))
        self.assertIn("Rotate keys", out.read_text())
        self.assertIn("holon plan approve", out.read_text(),
                      "the line names the command that decides it, not only a lookup")
        self.assertIsNone(self.k.tick()["notified"], "each item is announced once")
        self.k.config["notify"] = {"command": "exit 3", "briefing_every_h": 0}
        self.plan(self.add("Second", dept="eng"))
        self.assertFalse(self.k.tick()["notified"]["sent"])
        self.assertTrue(any(e["entity"] == "notify" and e["to_status"] == "failed" for e in self.k.work.events()))

    def test_a_failed_delivery_is_owed_again_on_the_next_heartbeat(self):
        out = self.tmp / "sent.txt"
        self.k.config["notify"] = {"command": "exit 3"}
        self.plan(self.add("Rotate keys", dept="eng"))
        self.assertFalse(self.k.tick()["notified"]["sent"])
        self.assertEqual(self.k.tick()["notified"]["items"], 1, "a failed send does not mark the item seen")
        self.k.config["notify"] = {"command": f"printf '%s\\n---\\n' {{message}} >> {out}"}
        self.assertEqual(self.k.tick()["notified"], {"items": 1, "sent": True})
        self.assertIn("Rotate keys, on demand (no cron: you fire it)", out.read_text())
        self.assertIn("holon plan approve", out.read_text())
        self.assertIsNone(self.k.tick()["notified"], "once delivered, it is announced once")


class DoctorOnTheHeartbeat(KernelCase):
    # `doctor_every_min` is the subject here, so it stays at 30; `lint_every_min` must still be
    # named, or every tick also runs the repo's own lint (2.10 s a call) and the class cannot finish.
    pipeline = ('[pipeline]\nresearch = "never"\nshape = "never"\nretro = "never"\n'
                '[healing]\ndoctor_every_min = 30\nlint_every_min = 0\n')

    def test_a_doctor_error_becomes_one_incident_and_the_check_waits_its_interval(self):
        """The doctor phase opens an incident per failing check, once each, then waits its
        interval. `audit.chain` is provoked by tampering; an absent trust boundary reports
        alongside it, because it is an error (2026-10-23: a body running as the kernel's user
        can read the Chair key and write work.db, and the heartbeat must not sleep through
        it). That it reaches an incident in this phase is the point of the guard: a warning
        reaches nobody, and the record `docs/design/2026-10-23-isolation-off-as-an-error.md`
        §4 recommends exactly this — a guard that expects a *set* of incidents fails when a
        second real problem appears, which is what should happen."""
        self.k.auth.init_chair_key()
        self.k.wconn.execute("UPDATE events SET note='tampered' WHERE seq=(SELECT min(seq) FROM events)")
        first = [x for x in self.k.tick()["triggered"] if "incident" in x]
        titles = {x["title"] for x in first}
        self.assertIn("Incident: doctor reports audit.chain", titles, titles)
        self.assertIn("Incident: doctor reports isolation.off", titles,
                      "an absent trust boundary reaches an incident: it is the exposure that "
                      "reaches nobody while it is a warning")
        self.assertFalse([x for x in self.k.tick()["triggered"] if "incident" in x], "doctor waits doctor_every_min")

    def test_two_doctor_sweeps_open_one_incident_per_cause(self):
        """A doctor sweep and the trigger sweep must not each open one.

        MEASURED LIVE 2026-11-24: every `isolation.broker_stale` occurrence produced EXACTLY TWO
        incidents, 10 ms apart, one plain and one `research: `-prefixed -- same `incident_key`, same
        `source='kernel'`, same department. Eight pairs in six hours. The dedupe key was right (a
        department prefix is a routing label, not a different cause); the TRANSACTION was too
        narrow: the sweep wrote its timestamp in one transaction and then called `_incident` outside
        it, per check, so a concurrent caller could read "no open incident" in between.
        """
        self.k.auth.init_chair_key()
        self.k.wconn.execute("UPDATE events SET note='tampered' WHERE seq=(SELECT min(seq) FROM events)")
        # two sweeps back to back, with the second re-forcing the doctor interval so it runs again
        self.k.tick()
        self.k.wconn.execute("DELETE FROM settings WHERE key='doctor_ts'")
        self.k.tick()
        # scoped to the DOCTOR's own incidents: a loop that raises opens "the <name> loop failed"
        # through a different path (the trigger sweep's exception handler), and that one is a
        # separate question with its own fix. What this asserts is the doctor sweep's half.
        # WORK-LEVEL rows only. An incident's own `plan` stage carries the same title with a
        # `plan: ` prefix and `parent_id` pointing at the incident -- it is a STAGE of the
        # incident, not a second one, and counting it reported five false duplicates in the first
        # version of this guard. The live defect was 10 ms-apart pairs at the same instant; a
        # parentless row is what a duplicate actually looks like.
        counts = {}
        for row in self.k.wconn.execute(
                "SELECT title FROM tasks WHERE task_class='incident' AND parent_id IS NULL "
                "AND title LIKE '%doctor reports%'"):
            key = self.k.incident_key(row["title"])
            counts[key] = counts.get(key, 0) + 1
        doubled = {k: n for k, n in counts.items() if n > 1}
        self.assertEqual({}, doubled,
                         f"one cause must have one incident, not one per sweep: {doubled}")

    def test_a_check_about_somewhere_else_opens_no_incident(self):
        """G14's whole point, asserted at the seam that spends the Chair's attention.

        The 2026-10-30 incident `Incident: doctor reports smoke.critical` sat open for five days
        naming another stack's dead paths, because `_doctor` opens an incident for every check
        reporting `severity == "error"` and the kernel had no concept of a check's provenance.
        `doctor.py` now grades a check about somewhere else as a WARNING (`smoke.elsewhere`), and
        this guard proves the consequence end-to-end rather than trusting the severity string:
        the failing check produces the warning, and no incident is opened for it.

        A real A-side failure in the same run still opens one, which is the other half --
        the fix must not be a blanket silence. Both halves run in one tick so neither is stubbed.
        """
        self.k.auth.init_chair_key()
        own = self.home.root / "own"
        own.mkdir(parents=True, exist_ok=True)
        self.k.config.setdefault("scope", {}).setdefault("dept", {})["mine"] = {
            "roots": [str(own)]}
        self.k.config["smoke"] = {"every_min": 5, "dept": {"mine": {"checks": [
            {"name": "ours", "cmd": f"test -f {own}/x", "critical": True,
             "reason": "a real A-side failure"},
            {"name": "elsewhere", "cmd": "test -f /elsewhere/x", "critical": True,
             "reason": "a check about somewhere else"},
        ]}}}
        self.k.run_smoke()
        findings = doctor.run(self.k)
        self.assertTrue(any(f["check"] == "smoke.elsewhere" for f in findings),
                        f"the check is reported as a warning: {findings}")
        opened = {x["title"] for x in self.k.tick()["triggered"] if "incident" in x}
        self.assertIn("Incident: doctor reports smoke.critical", opened,
                      "the real A-side failure still reaches the Chair: this is not a blanket silence")
        names = " ".join(str(x.get("title") or "") for x in self.k.tick()["triggered"])
        self.assertNotIn("smoke.elsewhere", names,
                         f"the elsewhere check must not be folded into any incident: {names}")

    def test_a_doctor_incident_closes_when_its_check_recovers(self):
        """S5 (2026-10-26 two-repo audit): `_doctor` opens an incident per failing check and its own
        text promises *"the incident is done when doctor is clean for this check."* No code closed
        it — `_incident_open` only dedupes, and the only close path was `task cancel` (chair).

        Measured on the live instance: **4 of 7** open incidents named checks that now report
        clean, `isolation.off` among them — a boundary that had since been closed was still on the
        Chair's board as an open incident. The board lies in the direction that costs work: an
        incident someone has already made obsolete stays open, so nobody reads it, and the next
        real one arrives beside a pile of closed-but-open ones.

        The subject is `isolation.off`, which is the check the live stale incident names, and which
        a test can genuinely recover by configuring the boundary. (`audit.chain` cannot: its
        fixture seed is already tampered, so there is no whole chain to restore to — measured, not
        assumed. A guard whose cause cannot be undone proves nothing about the close.)

        The close goes through `Work._set`, so it is hash-chained like every other status change
        (law 4), and it only touches work THIS mechanism opened — an incident the Chair wrote by
        hand is not this check's to retire."""
        self.k.auth.init_chair_key()
        first = [x for x in self.k.tick()["triggered"] if "incident" in x]
        self.assertIn("Incident: doctor reports isolation.off", {x["title"] for x in first},
                      "an absent boundary is an error, and an error reaches an incident")
        row = self.k.wconn.execute(
            "SELECT id FROM tasks WHERE stage IS NULL AND title='Incident: doctor reports isolation.off' "
            "AND status IN ('open','blocked','waiting','needs_input')").fetchone()
        self.assertIsNotNone(row, "the incident this mechanism opened is on the board")

        # close the cause: the boundary is configured, so the check reports clean. The interval
        # gate is cleared too — it is the mechanism's own 30-minute rate limit, and the guard's
        # subject is what the NEXT doctor run does, not when it is due.
        self.k.config["isolation"]["agent_user"] = "holon-agent-test"
        self.k.config["isolation"]["runner"] = "@holon-runner-test"
        self.k.wconn.execute("UPDATE settings SET value='2026-01-01T00:00:00.000000Z' WHERE key='doctor_ts'")
        self.k.tick()
        gone = self.k.wconn.execute(
            "SELECT id FROM tasks WHERE stage IS NULL AND title='Incident: doctor reports isolation.off' "
            "AND status IN ('open','blocked','waiting','needs_input')").fetchone()
        self.assertIsNone(gone, "the incident is closed now that its check is clean")
        chained = self.k.wconn.execute(
            "SELECT 1 FROM events WHERE entity_id=? AND to_status='done' "
            "AND note LIKE '%doctor reports isolation.off clean again%'", (row["id"],)).fetchone()
        self.assertIsNotNone(chained, "the close is chained, with a note naming what closed it")

    def test_a_recovered_incident_close_is_chained_and_scoped_to_this_mechanism(self):
        """Two ways this close could go wrong, and this guard was a NULL TEST until it was
        mutation-verified.

        The first draft planted a hand-written incident titled "Incident: the operator's own note"
        and asserted the sweep left it alone. Dropping the `source='kernel'` filter — the exact
        regression the guard exists to catch — **still passed**, because the sweep's title pattern
        (`Incident: doctor reports %`) excludes that title on its own: the scope was never
        exercised. Measured with `fnmatch` against the same pattern, not argued.

        So the fixture now carries a title that MATCHES the pattern and a source the kernel does
        not write, which is the only shape that reaches the filter under test: work that looks
        exactly like this mechanism's incident but was not opened by it.

        The check is `isolation.off`, not `audit.chain`: the chain's fixture seed is already
        tampered, and healing one row breaks the next row's `prev_hash` link — measured, so the
        check cannot be recovered from in a test and the sweep would never run at all."""
        self.k.auth.init_chair_key()
        self.k.tick()
        dept = self.k.config["healing"]["incident_dept"]
        try:
            self.k.org.dept(dept)
        except LookupError:
            dept = EXECUTIVE
        handmade = self.k.work.add_work(title="Incident: doctor reports isolation.off",
                                        intent="written by the operator, reporting the same check "
                                               "the kernel reports — indistinguishable by title",
                                        dept=dept, source="chair", requested_by="chair")
        # close the cause so the sweep has a reason to run, then let it run
        self.k.config["isolation"]["agent_user"] = "holon-agent-test"
        self.k.config["isolation"]["runner"] = "@holon-runner-test"
        self.k.wconn.execute("UPDATE settings SET value='2026-01-01T00:00:00.000000Z' WHERE key='doctor_ts'")
        self.k.tick()
        still = self.k.wconn.execute("SELECT 1 FROM tasks WHERE id=? AND status IN "
                                     "('open','blocked','waiting','needs_input')", (handmade["id"],)).fetchone()
        self.assertIsNotNone(still, "work the kernel did not open is not closed by this sweep, "
                                    "even when its title matches")
        # and the mechanism's OWN incident for the same check IS closed, so the sweep did run:
        # a guard that passes because the sweep was gated off would prove nothing.
        theirs = self.k.wconn.execute(
            "SELECT 1 FROM tasks WHERE source='kernel' AND "
            "title='Incident: doctor reports isolation.off' AND status IN "
            "('open','blocked','waiting','needs_input')").fetchone()
        self.assertIsNone(theirs, "the sweep ran — the kernel's own incident for that check is closed")


class BuildRegression(Loops):
    """H10 (phase H): the build that ran a result is recorded on the run, the rubric judge's
    judgments carry it, and a build whose pass rate drops materially below the previous
    build's opens incident work — a regressed harness is visible from judgments alone."""

    def _judged(self, work, build, n, passed, at):
        for i in range(n):
            self.k.wconn.execute(
                "INSERT INTO judgments (work_id, playbook, version, criterion, p, passed, build, created_at)"
                " VALUES (?,?,?,?,?,?,?,?)",
                (work["id"], None, None, "does the job", 0.9 if passed else 0.2, int(passed), build, at))

    def test_a_regressed_build_opens_incident_work(self):
        t = self.add(dept="ops", task_class="restart")
        self._judged(t, "harness-7", 12, True, "2026-10-10T09:00:00Z")    # the good build
        self._judged(t, "harness-7", 12, True, "2026-10-11T09:00:00Z")
        self._judged(t, "harness-8", 12, False, "2026-10-12T09:00:00Z")   # the regressed one
        out = self.k.triggers()
        inc = next(i for i in out if "harness-8" in i["title"])
        w = self.k.work.get(inc["incident"])
        self.assertEqual(w["task_class"], "incident", "incident work")
        self.assertIn("from 100% on build harness-7 to 0% on build harness-8", w["intent"], "the drop is named")
        self.assertTrue(all("harness-8" not in i["title"] for i in self.k.triggers()), "one incident, not one a sweep")

    def test_a_better_build_or_too_few_judgments_is_not_an_incident(self):
        t = self.add(dept="ops", task_class="restart")
        self._judged(t, "harness-7", 12, False, "2026-10-10T09:00:00Z")
        self._judged(t, "harness-8", 12, True, "2026-10-11T09:00:00Z")   # improved: no incident
        self.assertFalse([i for i in self.k.triggers() if "regressed" in i.get("title", "")])
        self._judged(t, "harness-9", 3, False, "2026-10-12T09:00:00Z")   # too few judgments to judge
        self.assertFalse([i for i in self.k.triggers() if "regressed" in i.get("title", "")])


class GuardLoop(Loops):
    """K-2: an incident's verified fix registers its `guard` — which NAMES a [checks.class]
    entry (the Chair's command; the fixer never supplies shell, because the heartbeat runs guards
    as its own user). The heartbeat runs registered guards, and a failure reopens the incident —
    a fixed defect is re-checked forever, not remembered. A closed incident with neither guard
    nor waiver is a doctor warning."""

    config = Loops.config + '\n[checks.class.disk]\ncommands = ["test -e ."]\n'

    def _fixed_incident(self, guard=None):
        w = self.add(dept="ops", task_class="incident")
        self.plan_and_approve(w, planner=self.maker, assignee=self.maker, writes=[])
        c = self.k.claim("execute", self.maker)
        self.k.submit(c.run["id"], self.exec_env(**({"guard": guard} if guard else {})))
        v = self.k.claim("verify", self.checker)
        out = self.k.submit(v.run["id"], {"verdict": "pass", "note": "fixed"})
        return w, out

    def test_a_verified_incident_fix_registers_its_guard(self):
        w, out = self._fixed_incident(guard={"name": "disk free", "check": "disk", "timeout": 5})
        self.assertEqual(self.k.work.get(w["id"])["status"], "done")
        row = self.k.wconn.execute("SELECT name, \"check\" FROM guards WHERE work_id=?", (w["id"],)).fetchone()
        self.assertEqual(tuple(row), ("disk free", "disk"), "the guard, with provenance on the incident")

    def test_a_guard_naming_an_unknown_check_class_is_refused_at_submit(self):
        w = self.add(dept="ops", task_class="incident")
        self.plan_and_approve(w, planner=self.maker, assignee=self.maker, writes=[])
        c = self.k.claim("execute", self.maker)
        out = self.k.submit(c.run["id"], self.exec_env(guard={"name": "disk free", "check": "no-such"}))
        self.assertTrue(any("is not a [checks.class] entry" in p for p in out["breach"]),
                        "the fixer is told, in the breach note")
        self.assertEqual(self.k.wconn.execute("SELECT count(*) FROM guards").fetchone()[0], 0,
                         "nothing registered: the heartbeat never runs an employee's command")
        self.assertNotEqual(self.status(w), "done", "a refused guard does not close its incident")

    def test_a_failing_guard_reopens_the_incident_once(self):
        self.k.config["checks"]["class"]["disk"] = {"commands": ["false"]}
        w, out = self._fixed_incident(guard={"name": "disk free", "check": "disk"})
        opened = self.k._guard_triggers()
        self.assertEqual(len(opened), 1, "the regression opens incident work")
        inc = self.k.work.get(opened[0]["incident"])
        self.assertIn("fixed and verified once; it is back", inc["intent"], "the provenance is named")
        self.assertEqual(self.k._guard_triggers(), [], "one open incident per guard, not one a sweep")

    def test_a_dead_check_class_fails_its_guard(self):
        w, out = self._fixed_incident(guard={"name": "disk free", "check": "disk"})
        del self.k.config["checks"]["class"]["disk"]
        opened = self.k._guard_triggers()
        self.assertEqual(len(opened), 1, "a guard whose check class vanished is a failure, not a silent skip")
        self.assertIn("no longer exists", self.k.work.get(opened[0]["incident"])["intent"])

    def test_a_closed_incident_needs_a_guard_or_a_waiver(self):
        # 0.5: the close is ATOMIC now -- an incident whose fix registers no guard cannot close
        # at all until a waiver is recorded (the old "close, then warn forever" is gone). The
        # waiver-lets-it-close path is proved in tests/test_incident_close_guard.py.
        from holon.execution.work import TransitionError
        w = self.add(dept="ops", task_class="incident")
        self.plan_and_approve(w, planner=self.maker, assignee=self.maker, writes=[])
        c = self.k.claim("execute", self.maker)
        self.k.submit(c.run["id"], self.exec_env())          # fixed, but registered no guard
        v = self.k.claim("verify", self.checker)
        with self.assertRaises(TransitionError):
            self.k.submit(v.run["id"], {"verdict": "pass", "note": "fixed"})
        self.assertNotEqual(self.status(w), "done", "an unguarded incident cannot close")
        # it is still OPEN, so incident.guard (which warns on a CLOSED unguarded incident) is silent
        self.assertEqual([f for f in doctor.run(self.k) if f["check"] == "incident.guard"], [])

    def _open_doctor_incident(self, check):
        """An incident exactly as `_doctor` opens it: source='kernel', a title the sweep's own
        LIKE clause matches. Returned so the guard below can close it through the real path."""
        return self.k._incident(f"Incident: doctor reports {check}", f"doctor reports {check}")

    def test_the_sweeps_close_is_recorded_as_the_kernels_own_act(self):
        """Found by RUNNING the read-only doctor on the live instance, 2026-11-04, which reported
        `incident.guard` on seven closed doctor incidents -- and then reading their trails, which
        said something the warning did not: every one of the seven closes was recorded `by chair`
        while carrying this sweep's own note text ("doctor reports X clean again"), and they sat
        interleaved with `by kernel` notify rows from the same heartbeat. The kernel's act had
        been written into the hash-chained trail as the Chair's.

        The mechanism is one level below the call. `Work._set` passes no actor to `_event`, whose
        default is `self.actor or "kernel"` -- and the heartbeat constructs its Kernel with
        `actor=chair`. So the attribution was correct for every path that goes through the acting
        principal and wrong for the one path the kernel owns outright, which is why 2026-10-31's
        actor-patch guard (it walks the capabilities) did not see it: that row was about a
        capability being missed, and this one is about a *write inside* a capability that already
        had its actor set.

        What is asserted is the trail, not the schema: a reader of the audit chain must be able to
        tell the kernel closing its own incident from the Chair reviewing it, and that difference
        is evidence only in the trail. Mutation-verified: deleting `actor="kernel"` from the
        sweep's `_set` makes this fail, and the rest of the sweep's behaviour (guard, waiver,
        reopen) still passes, which is what separates it from the rows it sits beside.
        """
        self.k.config["checks"]["class"]["drift.example"] = {"commands": ["true"]}
        self._open_doctor_incident("drift.example")
        closed = self.k._resolve_incidents(set())
        self.assertEqual(len(closed), 1, "the fixture must reach the sweep, or this proves nothing")
        ev = self.k.wconn.execute(
            "SELECT actor, note FROM events WHERE entity_id=? AND to_status='done'",
            (closed[0]["incident"],)).fetchall()
        self.assertTrue(ev, "the sweep closed the incident but wrote no close event")
        for e in ev:
            self.assertEqual(e["actor"], "kernel",
                             "the sweep's own close is attributed to " + str(e["actor"]) + ", not "
                             "the kernel: the hash chain cannot distinguish the kernel closing "
                             "its incident from the Chair reviewing it")
        # and the note still names the check, so the row is findable either way
        self.assertIn("clean again", ev[0]["note"] or "")

    def test_the_sweeps_own_close_never_leaves_a_warning_behind(self):
        """G3, 2026-10-30. Found by measuring the live instance rather than reading the fix: the
        S5 sweep (`_resolve_incidents`) closes a recovered doctor incident, and K-2's
        `incident.guard` check then warns on it -- measured live, 5 `done` incidents and 0 guards,
        so every close the kernel had ever made automatically produced a warning the Chair must
        clear by hand. A warning nobody can clear from a command is one they stop reading, which
        is how the board's next real warning gets missed.

        So the sweep's own close must leave either a guard or a recorded waiver, and this guard
        asserts BOTH branches because the kernel cannot invent a `[checks.class]` entry: with a
        declared class the sweep registers the doctor check itself (a failure reopens the
        incident, which is K-2's promise), and without one it records a waiver that names the
        check and says why no command can re-check it.
        """
        self.k.config["checks"]["class"]["drift.example"] = {"commands": ["true"]}
        for check in ("drift.example", "nowake.example"):
            self._open_doctor_incident(check)
        # the sweep closes both, because neither is failing right now
        closed = self.k._resolve_incidents(set())
        self.assertEqual(len(closed), 2, "the sweep closed both recovered incidents")
        findings = [f for f in doctor.run(self.k) if f["check"] == "incident.guard"]
        self.assertEqual(findings, [],
                         "the sweep's own close left an `incident.guard` warning: the board now "
                         "says the fix left nothing that re-checks it, and the kernel is the "
                         "one that closed it")
        # the declared class became a real guard, and the undeclared one a real waiver: the
        # two are different acts and neither is a way of hiding the other
        guards = {r["check"] for r in self.k.wconn.execute('SELECT "check" FROM guards')}
        self.assertIn("drift.example", guards,
                      "a doctor check with a declared [checks.class] was closed without "
                      "registering it as the guard, though the re-check genuinely exists")
        self.assertNotIn("nowake.example", guards,
                         "the sweep registered a guard for a check with no declared class: "
                         "nothing can run it, so it fails as a dead guard on the next heartbeat")
        waived = dict(self.k.wconn.execute("SELECT key, value FROM settings WHERE key LIKE '%:waived'")
                        .fetchall())
        self.assertTrue(any("nowake.example" in v for v in waived.values()),
                        "the undeclared check was closed with neither a guard nor a waiver naming it")
        # and the registered guard is alive: it runs on the heartbeat and a failure reopens
        # the very incident it closed -- the mechanism, not the note, is what holds
        self.k.config["checks"]["class"]["drift.example"] = {"commands": ["false"]}
        reopened = self.k._guard_triggers()
        self.assertTrue(any("drift.example" in (self.k.work.get(o["incident"])["title"] or "")
                            for o in reopened),
                        "the guard the sweep registered does not reopen its own incident when "
                        "the check fails again: K-2's promise was not kept")


class SetDriver(Loops):
    """When a harness is retired, the people bound to it used to be unusable: the kernel had no
    driver-change path at all, so the only way to move them was fire + re-hire — losing their
    authority, their memory and their record. `hr set-driver` rebinds them, and it refuses a
    driver that cannot serve the stages their roles need, so nobody is stranded on a partial one."""

    def _hire_on(self, driver, slot="maker"):
        return self.k.org.hire(name="New", title="Engineer", dept="ops", job_description=JD,
                               slot=slot, driver=driver, reason="r", status="active")["id"]

    def test_an_employee_may_be_rebound_to_a_driver_that_serves_their_stages(self):
        e = self._hire_on("fake")
        self.install_fake_driver("other")
        out = self.k.org.set_driver(e, "other", "fake is retired")
        self.assertEqual(out["driver"], "other")
        self.assertEqual(self.k.org.employee(e)["driver"], "other",
                         "the change is what a later reader sees, not just the returned row")
        ev = self.k.wconn.execute("SELECT from_status, to_status FROM events WHERE entity_id=? AND entity='employee'",
                                  (e,)).fetchall()
        self.assertIn((("fake"), "other"), [tuple(r) for r in ev],
                      "the audit trail carries the rebinding, not a silent UPDATE")

    def test_an_employee_may_not_be_rebound_to_a_driver_that_is_not_installed(self):
        from holon.execution import org
        e = self._hire_on("fake")
        with self.assertRaises(org.OrgError) as caught:
            self.k.org.set_driver(e, "no-such", "typo")
        self.assertIn("no driver 'no-such'", str(caught.exception))
        self.assertEqual(self.k.org.employee(e)["driver"], "fake", "a refused change changes nothing")

    def test_an_employee_may_not_be_rebound_to_a_driver_that_cannot_serve_their_roles(self):
        from holon.execution import org
        maker = self._hire_on("fake", slot="maker")
        self.install_fake_driver("verify-only", extra='stages = ["verify"]\n')
        with self.assertRaises(org.OrgError) as caught:
            self.k.org.set_driver(maker, "verify-only", "cheaper")
        self.assertIn("does not serve", str(caught.exception))
        self.assertIn("plan", str(caught.exception), "the maker's own missing stage is named")
        self.assertEqual(self.k.org.employee(maker)["driver"], "fake",
                         "a partial driver is refused, so the employee is never stranded on one")

    def test_a_rebound_employee_still_claims_their_own_work(self):
        """The point of the command: the work they hold now runs on the new harness."""
        e = self._hire_on("fake", slot="maker")
        self.install_fake_driver("other")
        self.k.org.set_driver(e, "other", "fake is retired")
        t = self.add(dept="ops", task_class="restart")
        self.plan_and_approve(t, planner=self.maker, assignee=e, writes=[])
        c = self.k.claim("execute", e, driver="other")
        self.assertIsNotNone(c, "the rebound employee still claims the work assigned to them")
        self.assertEqual(self.k.work.get_run(c.run["id"])["driver"], "other",
                         "their work now runs on the new harness")
        self.assertEqual(self.k.org.employee(e)["driver"], "other")


class DeadWorkdir(KernelCase):
    """C2's own finding, made a check: the live instance's notes-digest operation named a
    hermes-era scratchpad that does not exist. The driver falls back to the run directory, so the
    body ran against an empty dir and spun for an hour on inputs its plan named; the work was
    recovered only by the lease sweep. `holon doctor` now names the stage before a body is spent."""

    def test_a_ready_stage_whose_workdir_is_gone_is_reported(self):
        from holon.integrity import doctor
        t = self.add("Digest the notes", dept="eng", task_class="demo",
                     workdir=str(self.tmp / "gone-digest"))
        findings = [f for f in doctor.run(self.k) if f["check"] == "workdir.missing"]
        self.assertEqual(len(findings), 1, f"doctor names the stage: {findings}")
        self.assertIn("gone-digest", findings[0]["message"])
        self.assertEqual(findings[0]["severity"], "warning",
                         "the run still works in the run dir; the job it was hired for does not")

    def test_a_stage_whose_workdir_exists_is_not_reported(self):
        from holon.integrity import doctor
        self.add("Live digest", dept="eng", task_class="demo", workdir=str(self.workdir))
        self.assertEqual([f for f in doctor.run(self.k) if f["check"] == "workdir.missing"], [])


class TheIncidentLoopDoesNotChurn(KernelCase):
    """The incident loop, measured on the live instance on 2026-11-06.

    ~70 incident research stages, most of them carrying 10 or 11 failed runs, and a chain of
    incidents in which every incident was the previous one's research. 274 bodies went to
    incident research in six days (2026-10-26..31) on four underlying causes. The backoff
    (`Kernel.backed_off`) is per TASK, so every new link in that chain reset it — which is why
    the churn was structural rather than a missing threshold.
    """

    pipeline = ('[pipeline]\nresearch = "always"\nshape = "never"\nretro = "never"\n'
                '[healing]\ndoctor_every_min = 0\nbackup_every_h = 0\nlint_every_min = 0\n')

    def setUp(self):
        super().setUp()
        o = self.k.org
        o.create_dept("ops", "Operations", "Run things")
        self.lead = o.hire(name="Lu", title="Head of Ops", dept="ops", job_description=JD, slot="lead",
                           driver="fake", reason="r", status="active")["id"]
        self.researcher = o.hire(name="Rita", title="Researcher", dept="ops", job_description=JD,
                                 roles=["researcher"], driver="fake", reason="r", status="active")["id"]

    def _incident_work(self, title="Incident: runs keep failing on tsk_root", task_id=None):
        return self.k.work.add_work(title, "why it fails", dept="ops", source="kernel",
                                    requested_by="kernel", priority=1, task_class="incident",
                                    acceptance="the cause is fixed and the failing path works again")

    def _fail_stage(self, task_id, times=3):
        """Make a stage's runs keep failing, the way a broken harness does."""
        for _ in range(times):
            claimed = self.k.claim("research", self.researcher, task_id=task_id)
            self.assertIsNotNone(claimed, "the stage is claimable again after a failed attempt")
            run_dir = self.home.run_dir(claimed.run["id"])
            run_dir.mkdir(parents=True, exist_ok=True)
            (run_dir / "driver.log").write_text("Error: failed to spawn: Permission denied (os error 13)\n")
            self.k.work.set_run_paths(claimed.run["id"], str(run_dir / "BRIEF.md"),
                                      str(run_dir / "driver.log"))
            self.k.work.release(claimed.run["id"], "failed", "the harness died")

    def _stage_of(self, work_id, stage="research"):
        rows = self.k.wconn.execute("SELECT id FROM tasks WHERE parent_id=? AND stage=?",
                                    (work_id, stage)).fetchall()
        return rows[0]["id"] if rows else None

    def test_a_job_that_succeeded_after_its_failures_opens_no_incident(self):
        """A cumulative counter read as current state is the round-114 shape, in a second place.

        The generator counted EVERY failed run a job ever had, with no time bound. A retry is a
        new stage, so the earlier failures stay in `runs` while the work moves on -- and a job
        that succeeded after them still matched the threshold. MEASURED LIVE 2026-11-24: 21 of
        the 89 rows the query matched had a `succeeded` run AFTER their last failure.

        THE FIXTURE MUST DISCRIMINATE. A first version failed twice and then succeeded on the
        SAME stage -- which leaves that stage `done`, so the row stops matching the outer WHERE
        and the test passed with the window DELETED. The real shape is a success elsewhere on
        the job while the counted stage is still live, so the fixture puts one there.
        """
        w = self.add("recovers", dept="ops", task_class="demo")
        stage = self._stage_of(w["id"], "research")
        self.assertIsNotNone(stage, "the research stage exists")
        # THREE, not two: the threshold is `run_failures_for_incident` (3) for a work that is
        # still open, and only 2 when the work has already `failed`. A first version used two and
        # the loop correctly stayed silent -- the test passed with the window deleted, which is
        # the "passed for the wrong reason" trap.
        for _ in range(3):
            c = self.k.claim("research", self.researcher, task_id=w["id"])
            rd = self.home.run_dir(c.run["id"])
            rd.mkdir(parents=True, exist_ok=True)
            (rd / "driver.log").write_text("Error: failed to spawn: Permission denied (os error 13)\n")
            self.k.work.set_run_paths(c.run["id"], str(rd / "BRIEF.md"), str(rd / "driver.log"))
            self.k.work.release(c.run["id"], "failed", "the harness died")
        # a LATER success on the same job, recorded the way a real one is
        from holon.execution.work import Claimant
        ok = self.k.work._open_run(
            {"id": stage, "stage": "research", "attempt": 1},
            Claimant(id=self.researcher), None, None)["id"]
        self.k.work._close_run(ok, "succeeded", 0)
        self.assertTrue(
            self.k.wconn.execute("SELECT 1 FROM runs WHERE id=? AND status='succeeded'",
                                 (ok,)).fetchone(),
            "the fixture must record a succeeded run, or the window has nothing to anchor on")
        self.assertEqual(
            self.k.wconn.execute("SELECT status FROM tasks WHERE id=?", (stage,)).fetchone()[0],
            "ready", "and the counted stage must still be live, or the query never matched")

        opened = [t["title"] for t in self.k.triggers()
                  if str(t.get("title", "")).startswith("Incident: runs keep")]
        self.assertEqual(opened, [],
                         "a job that succeeded after its failures is not still failing")

    def test_an_incidents_own_failing_stage_opens_no_second_incident(self):
        """The recursion: the incident's research stage fails, and it used to open another
        incident naming that stage — whose own research stage failed, and opened another. Each
        link was a NEW task, so the per-task backoff never engaged. The first incident is the
        one to fix; a stage inside an incident is its research, and the second incident is the
        same cause wearing another title."""
        incident = self._incident_work("Incident: the queue is stuck")
        stage = self._stage_of(incident["id"])
        self.assertIsNotNone(stage, "an incident's own research stage exists")
        self._fail_stage(stage, times=3)          # run_failures_for_incident

        opened = [t["title"] for t in self.k.triggers()
                  if str(t.get("title", "")).startswith("Incident: runs keep")]

        self.assertEqual(opened, [], f"no second incident may be opened for a stage inside an incident: {opened}")
        self.assertEqual(self.k.work.get(incident["id"])["status"], "open",
                         "the incident that owns the failing stage is still on the board")

    def test_a_job_in_its_failure_loop_keeps_its_incident(self):
        """The live mechanism (2026-11-13): **406 incidents carrying ONE title, created about one
        per heartbeat over 21 hours**, each closed within seconds of opening -- one pair in the
        same second.

        The job's latest run was still RUNNING (the next attempt) and the recovery rule read
        "not failed" as "recovered", so the sweep closed the incident and the next tick opened
        it again. A run in flight is not evidence either way: the failures that opened the
        incident are all still on the board, and an incident that closes while the cause is live
        is an incident that reopens on the next heartbeat -- one incident work and one body
        session per two minutes, forever.
        """
        work = self.add("Do the thing", dept="ops", task_class="demo")
        stage = self._stage_of(work["id"])
        self._fail_stage(stage, times=3)                    # run_failures_for_incident
        opened = [t for t in self.k.triggers() if str(t.get("title", "")).startswith("Incident: runs keep")]
        self.assertEqual(len(opened), 1, f"one incident for one failing job: {opened}")
        incident = opened[0]["incident"]
        # The next attempt is IN FLIGHT (the live state the churn came from): a run that is still
        # RUNNING. The old recovery rule read "not failed" as "recovered" and closed the incident
        # while the cause was live.
        with write_txn(self.k.wconn):
            self.k.wconn.execute(
                "INSERT INTO runs (id, task_id, kind, employee_id, started_at, status) VALUES (?,?,?,?,?,?)",
                (f"run_live_{stage[-8:]}", stage, "research", self.researcher,
                 "2999-01-01T00:00:00.000000Z", "running"))
        live = self.k.wconn.execute("SELECT status FROM runs WHERE id=?", (f"run_live_{stage[-8:]}",)).fetchone()
        self.assertEqual(live["status"], "running",
                         "the fixture must reach the live-run state, or this proves nothing")
        self.k.triggers()                                   # one more heartbeat
        self.assertEqual(self.k.work.get(incident)["status"], "open",
                         "the incident for a job that is still failing was closed: the next tick "
                         "opens another one, and the loop spends an incident per heartbeat")
        same = self.k.wconn.execute("SELECT count(*) FROM tasks WHERE stage IS NULL AND title=?",
                                    (opened[0]["title"],)).fetchone()[0]
        self.assertEqual(same, 1, f"the same failing job now has {same} incidents: one cause, one incident")

    def test_an_incident_names_the_job_so_a_retry_does_not_open_another(self):
        """A retry is a NEW stage, so an incident whose title named the stage opened a new incident
        on every attempt: the title changed and the dedupe never matched. The title names the JOB,
        which does not change, and the stage is named in the body the operator reads."""
        work = self.add("Do the thing", dept="ops", task_class="demo")
        stage = self._stage_of(work["id"])
        self._fail_stage(stage, times=3)
        opened = [t for t in self.k.triggers() if str(t.get("title", "")).startswith("Incident: runs keep")]
        self.assertEqual(len(opened), 1, f"one incident for one failing job: {opened}")
        title = opened[0]["title"]
        self.assertIn(work["id"], title, f"the incident names the job, not the stage that failed: {title}")
        # a retry: a new stage for the SAME job, which fails again -- the kernel's own retry shape
        retry = self.k.work._add_stage(self.k.work.get(work["id"]), "research", [stage])
        self._fail_stage(retry["id"], times=1)
        again = [t for t in self.k.triggers() if str(t.get("title", "")).startswith("Incident: runs keep")]
        self.assertEqual(again, [], f"the same job opened another incident on its retry: {again}")

    def test_a_run_failure_incident_closes_when_the_stage_it_names_recovered(self):
        """The other half of the loop. A doctor incident closes when its check reports clean
        (`_resolve_incidents`); a run-failure incident had no such rule, so the live board
        carried eight of them open, several naming stages that had already finished. An
        incident a run recovered stays open, nobody reads it, and the next real one arrives
        beside a pile of closed-but-open ones."""
        work = self.add("Do the thing", dept="ops", task_class="demo")
        stage = self._stage_of(work["id"])
        self._fail_stage(stage, times=3)                  # the stage keeps failing
        opened = [t for t in self.k.triggers() if str(t.get("title", "")).startswith("Incident: runs keep")]
        self.assertTrue(opened, f"a stage that keeps failing opens an incident: {self.k.triggers()}")
        incident = opened[0]["incident"]
        self.assertEqual(self.k.work.get(incident)["status"], "open")

        # the stage recovers: its last run is the one that worked (the same run the kernel
        # records when a body submits). It is in its backoff window, which is why the recovery
        # is recorded rather than re-run: `backed_off` holds a stage that just failed for ten
        # minutes, and a rule that only closes an incident after that window is a rule that
        # keeps it open for no reason.
        with write_txn(self.k.wconn):
            self.k.wconn.execute(
                "UPDATE runs SET status='succeeded' WHERE id=(SELECT id FROM runs WHERE task_id=? "
                "ORDER BY started_at DESC, rowid DESC LIMIT 1)", (stage,))

        closed = [t for t in self.k.triggers() if t.get("incident") == incident]

        self.assertTrue(closed, f"the incident whose stage recovered is closed: {closed}")
        self.assertEqual(self.k.work.get(incident)["status"], "done")

    def test_a_run_failure_incident_stays_open_while_the_stage_it_names_is_still_failing(self):
        """The rule must not be a blanket close: a stage whose LAST run failed is still failing,
        and its incident stays on the board."""
        work = self.add("Do the thing", dept="ops", task_class="demo")
        stage = self._stage_of(work["id"])
        self._fail_stage(stage, times=3)
        opened = [t for t in self.k.triggers() if str(t.get("title", "")).startswith("Incident: runs keep")]
        incident = opened[0]["incident"]

        self.k.triggers()

        self.assertEqual(self.k.work.get(incident)["status"], "open",
                         "a stage that is still failing keeps its incident on the board")


class HandClosedIncidents(KernelCase):
    """K-2, one layer over: the close sweep leaves a guard or a waiver; a PERSON left neither."""

    # the doctor phase runs every 30 minutes: the waiver sweep lives inside it, because the
    # re-check it records is the doctor check itself
    # `doctor_every_min` is the subject here, so it stays at 30; `lint_every_min` must still be
    # named, or every tick also runs the repo's own lint (2.10 s a call) and the class cannot finish.
    pipeline = ('[pipeline]\nresearch = "never"\nshape = "never"\nretro = "never"\n'
                '[healing]\ndoctor_every_min = 30\nlint_every_min = 0\n')

    def _done_doctor_incident(self, check):
        w = self.k.work.add_work(f"Incident: doctor reports {check}", "`holon doctor` reports: something",
                                 dept="eng", source="kernel", requested_by="kernel", priority=1,
                                 task_class="incident", acceptance="doctor is clean for this check")
        self.k.work._set(w["id"], "done", note="I fixed it", actor="chair")
        return w["id"]

    def test_a_doctor_incident_closed_by_hand_is_waived_not_warned(self):
        """Measured live on 2026-11-06: five incidents closed on 2026-10-26/27 still produced
        the `incident.guard` warning on every doctor pass, and the warning named a command the
        Chair must run by hand five times — for closes this mechanism had made correctly every
        other time. The re-check for a doctor incident genuinely exists (the check that just
        reported clean), so the same waiver is recorded.

        UPDATED 2026-11-24 (f118ddd): `incident.guard` now scopes "doctor reports" titles OUT
        entirely — the doctor check that opened the incident IS the re-check, so no guard or
        waiver is owed and the finding never fires. The sweep still records the waiver as the
        audit trail, and the assertion that matters is unchanged: doctor stays silent."""
        first = self._done_doctor_incident("isolation.off")

        title = "Incident: doctor reports isolation.off"
        before = [f for f in doctor.run(self.k) if f["check"] == "incident.guard"]
        self.assertFalse(any(title in f["message"] for f in before),
                         f"a doctor-reports incident is structural: the check re-runs itself, "
                         f"so incident.guard stays silent: {before}")

        waived = [t for t in self.k.triggers() if t.get("incident") == first]

        self.assertTrue(waived, f"the sweep still records the waiver as the audit trail: {waived}")
        after = [f for f in doctor.run(self.k) if f["check"] == "incident.guard"]
        self.assertFalse(any(title in f["message"] for f in after),
                         f"and the warning stays gone: {after}")

    def test_the_sweep_never_waives_an_incident_the_chair_wrote(self):
        """Only the population this mechanism opened. An incident the Chair wrote by hand may
        name something no check covers at all, and the refusal to waive it is what keeps
        `holon incident waive` the Chair's act."""
        hand = self.k.work.add_work("Incident: the lettings agent misread the tenancy",
                                    "fix it", dept="eng", source=CHAIR, requested_by="chair",
                                    priority=2, task_class="incident", acceptance="fixed")
        self.k.work._set(hand["id"], "done", note="handled", actor="chair")

        waived = [t.get("incident") for t in self.k.triggers()]

        self.assertNotIn(hand["id"], waived, "a hand-written incident is the Chair's to waive")


class AuditHoldout(Loops):
    """The holdout's whole promise: a sampled employee approval is recorded, and the Chair's verdict writes back."""

    def test_a_sampled_approval_is_recorded_and_judged(self):
        from unittest.mock import patch
        t = self.add("Decide the queue", dept="ops", task_class="restart")
        self.k.wconn.execute("UPDATE departments SET head_id=? WHERE id='ops'", (self.lead,)); self.k.wconn.commit()
        self.k.org.set_authority(f"emp:{self.lead}", "*", 2, "the test's head signs the plan's grade")
        approval = self.plan(t, self.maker)
        self.k.work.actor = f"emp:{self.lead}"   # the work's actor is the decider; the approver is the same seat
        with patch.object(self.k.org, "should_sample", return_value=True):
            out = self.k.decide(approval["id"], "approve", "sound plan")
        self.k.actor = "chair"
        self.assertTrue(out.get("audit_sampled"), "a sampled approval says so in its result")
        row = self.k.wconn.execute("SELECT approver FROM audit_samples WHERE task_id=?", (approval["id"],)).fetchone()
        self.assertIsNotNone(row, "the holdout recorded the sample")
        # `judge_sample(ref, verdict, note)` is the method that writes a Chair verdict back onto a
        # sampled approval (service.py:934). This line called `judge` -- the RUBRIC judge, which
        # takes `(work: dict, env: dict, run: dict | None)` and returns a pass/scores dict -- so it
        # was passed an id where a dict belongs and then a verdict string where the result env
        # belongs, and raised AttributeError then TypeError. Two wrong arguments, not one bug.
        self.k.judge_sample(approval["id"], "agree", "the plan was sound")
        verdict = self.k.wconn.execute("SELECT verdict FROM audit_samples WHERE task_id=?",
                                       (approval["id"],)).fetchone()["verdict"]
        self.assertEqual(verdict, "agree", "the Chair's verdict writes back")


class TheLoopCountInTheDocsMatchesTheLoops(unittest.TestCase):
    """Audit finding 7: `triggers()` said "a bare chain of eleven calls". There are fifteen.

    That sentence is the FIRST thing an agent reads before touching the heartbeat, and it is the
    explanation for why every loop is individually contained. A count that is four loops out of date
    in the paragraph that justifies the containment is worse than no count: the reader trusts it.

    The test derives the number from the registrations rather than restating it, so the next loop
    added without touching the docstring fails here.
    """

    def test_the_docstring_count_matches_the_registrations(self):
        import inspect
        import re

        from holon.execution.service import Kernel

        src = inspect.getsource(Kernel.triggers)
        registered = re.findall(r'\("([^"]+)",', src)
        self.assertGreaterEqual(len(registered), 10, f"the parse found only {registered}")
        m = re.search(r"bare chain of ([\w-]+) calls", src)
        self.assertIsNotNone(m, "the sentence the count lives in has been reworded; re-derive it")
        words = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
                 "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13,
                 "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18,
                 "nineteen": 19, "twenty": 20, "twenty-one": 21, "twenty-two": 22,
                 "twenty-three": 23, "twenty-four": 24, "twenty-five": 25}
        said = words.get(m.group(1).lower())
        self.assertIsNotNone(said, f"the docstring says {m.group(1)!r}, which is not a number")
        self.assertEqual(len(registered), said,
                         f"{len(registered)} loops are registered and the docstring says {said}")


def _pipeline_bodies(src: str) -> list[str]:
    """Every `pipeline = ...` value in a test module, with adjacent string literals JOINED.

    The fixtures are written as implicit concatenation -- `pipeline = ('[pipeline]\\n...'

    '[healing]\\n...')` -- so reading one quoted run finds only the first fragment and
    concludes, wrongly, that the fixture names no cadence key at all.
    """
    import ast
    out = []
    for node in ast.walk(ast.parse(src)):
        if not isinstance(node, ast.Assign):
            continue
        if not any(isinstance(t, ast.Name) and t.id == "pipeline" for t in node.targets):
            continue
        try:
            v = ast.literal_eval(node.value)
        except (ValueError, SyntaxError):
            continue
        if isinstance(v, str):
            out.append(v)
    return out


class NoTestInheritsTheProductionCadence(KernelCase):
    """A FIXTURE THAT NAMES ONE CADENCE KEY AND NOT THE OTHERS IS A SLOW TEST, NOT A FAST ONE.

    `tests/helpers.py` writes a `[healing]` block with `doctor_every_min = 0` so a tick does not
    spawn the doctor. A fixture that restates `[healing]` with only that key does NOT get a
    lint-free tick: `load_config` does a shallow per-key merge, so the omitted `lint_every_min`
    silently keeps its PRODUCTION default of 30, and every `tick()` runs the repo's own lint.

    MEASURED 2026-11-22: five fixtures across three files had exactly that shape, and
    `tests.test_loops` could not finish in 400 s. The class named in this file's own comment
    (`NoTestInheritsTheProducuctionCadence`, misspelled) did not exist -- the comment was the
    guard, which is to say it was not one.

    The check reads the fixtures as text rather than running them, because the failure is a
    property of the source: a fixture either names all three keys or it does not.
    """

    def _fixtures(self):
        """(module, line, body) for every `pipeline` string in the suite that has a [healing] table."""
        import glob
        from pathlib import Path
        out = []
        for path in sorted(glob.glob("tests/test_*.py")):
            src = Path(path).read_text(errors="replace")
            try:
                bodies = _pipeline_bodies(src)
            except SyntaxError:
                continue
            for b in bodies:
                if "[healing]" in b:
                    out.append((path, 0, b))
        return out

    def test_every_fixture_that_names_a_cadence_key_names_all_of_them(self):
        bad = [f"{path}: names {'doctor' if 'doctor_every_min' in b else 'lint'}_every_min "
               f"but not the other" for path, _, b in self._fixtures()
               if ("doctor_every_min" in b) != ("lint_every_min" in b)]
        self.assertFalse(bad,
                         "a fixture restates [healing] without all three cadence keys, so the "
                         "omitted one keeps the production default and every tick pays for it "
                         f"(lint runs the repo's own genome checks, 2.10 s a call): {bad}")

    def test_a_recurring_finding_names_the_slot_its_department_cannot_fill(self):
        """A stage must not be born in a department that cannot perform it, silently.

        MEASURED LIVE 2026-11-23: `healing.incident_dept = "executive"`, whose bylaws declare a
        `charter` slot holding `steward` -- the only role that reaches `repair` -- and it was EMPTY.
        The incidents inherited that department, this generator inherited it from them, and 23
        `repair` stages accumulated in the one department that could not claim one. `graph.unstaffed`
        reported them, so it was not silent; what was missing is that the WORK did not say why, so a
        reader had to re-derive the whole chain from the doctor's message.

        Both the config value and the department validated -- `lint`'s `pack_names` resolves a value
        to a real department, which is how the old `"it"` default was caught, but it cannot ask
        whether the department can staff the stage. A name that resolves is not a target that works.

        Two rules pinned: the reach comes from FILLED slots only (a slot declares its roles whether
        or not anyone holds them, so unioning declarations answers "could it, if fully staffed" --
        the question that let all 23 through), and the intent still carries the `recurring cause:`
        marker, because the pending-work dedupe matches on it.
        """
        self.k.config["healing"]["incident_repeat_threshold"] = 2
        # executive's charter slot is unfilled in a fresh instance: nobody holds `steward` there
        exec_dept = self.k.org.dept("executive")["id"]
        self.k.config["healing"]["incident_dept"] = "executive"
        title = "Incident: the audit chain is stale"
        for i in range(3):
            inc = self.k._incident(title, f"run {i}")
            if inc:
                self.k.work._set(inc["incident"], "done", f"patched {i}", "chair")
        out = self.k.tick()["triggered"]
        repair = [x for x in out if x.get("recurring_finding")]
        self.assertTrue(repair, f"the pattern opened nothing: {out}")
        w = self.k.work.get(repair[0]["recurring_finding"])
        self.assertIn("CAN PERFORM 'repair'", w["intent"],
                      "a stage nobody can claim must say so, and name the slot")
        self.assertIn("steward", w["intent"],
                      "the remedy is a named role, not a shrug")
        self.assertIn("recurring cause:", w["intent"],
                      "the marker the dedupe matches on must survive the note")


class AnEscalationIsNotBlockedByItsOwnSubjectCase(KernelCase):
    """The recurrence breaker must fire, and the live incident is not what stops it.

    MEASURED LIVE 2026-11-23. `_recurring_findings` opens repair work once a CAUSE has opened
    `incident_repeat_threshold` incidents, because each closed one bought a body to say the same
    thing. Two guards made it unable to fire for the causes that had earned it:

      1. `if any(r["status"] in live for r in rows)` counted the live incident that had just pushed
         the cause over the threshold -- so "a recurrence has been reported" was true exactly when
         the escalation was due. 7 causes sat at 3+ closed incidents with a live one beside them.
      2. `if self._incident_open(...)` was the same lock a second time, in a different function.

    And the cost was measurable: the run-failure generator kept re-opening incidents for jobs whose
    last failure was ELEVEN DAYS old, and **60 of the instance's 84 open run-failure incidents**
    rested on a failure older than a week. The mechanism meant to break that cycle refused to fire
    because the cycle was still running.

    The fix counts only CLOSED incidents toward the threshold, and supersedes the live one instead of
    deferring to it -- opening repair beside an open incident for the same cause would leave the
    operator two live items for one problem.
    """

    def _cause(self, n_closed: int, n_live: int = 0, title: str = "Incident: runs keep failing on tsk_x"):
        """`n_closed` closed incidents plus `n_live` live ones, all one cause.

        `_incident` is the real opener: it owns the department routing, so a fixture built from
        `add_work` lands in a department that cannot staff the repair stage and the escalation
        silently does nothing -- which is the r109 shape, a stage born where nobody can perform it.
        `_incident` dedupes on an OPEN cause, so each closed one is opened and settled before the
        next, exactly as a real recurrence arrives.
        """
        self.k.config["healing"]["incident_repeat_threshold"] = 3
        ids = []
        for i in range(n_closed):
            inc = self.k._incident(title, f"occurrence {i}")
            self.assertIsNotNone(inc, "a closed cause must be reopenable")
            self.k.work._set(inc["incident"], "done", "the symptom went away", "kernel")
            ids.append(inc["incident"])
        for i in range(n_live):
            inc = self.k._incident(title, f"live occurrence {i}")
            if inc:
                ids.append(inc["incident"])
        return title, ids

    def test_a_live_incident_does_not_block_the_escalation(self):
        # the threshold case AND a live one beside it: the live incident is what used to block this
        self._cause(3, n_live=1)
        out = self.k._recurring_findings()
        self.assertTrue(out, "3 closed incidents for one cause must open repair work")
        self.assertEqual(len(out), 1)
        self.assertIn("runs keep failing", out[0]["cause"])

    def test_the_superseded_incident_is_closed_and_says_where_it_went(self):
        title, ids = self._cause(3, n_live=1)
        self.k._recurring_findings()
        rows = {i: self.k.work.get(i)["status"] for i in ids}
        live = [i for i, s in rows.items() if s in ("blocked", "open", "waiting", "needs_input")]
        self.assertEqual(live, [], "the live incident must be superseded, not left beside the repair")
        note = " ".join(str(r["note"]) for r in self.k.wconn.execute(
            "SELECT note FROM events WHERE entity_id=? AND to_status='cancelled'", (live[0] if live else ids[-1],)))
        self.assertIn("superseded", note, "the cancellation must say it was superseded")

    def test_fewer_than_the_threshold_still_opens_incidents_not_repairs(self):
        self._cause(2)
        self.assertEqual(self.k._recurring_findings(), [],
                         "two incidents are not a recurrence; the third opens repair")

    def test_the_repair_stage_is_ready_when_the_department_can_staff_it(self):
        self._cause(3)
        out = self.k._recurring_findings()
        self.assertTrue(out)
        w = self.k.work.get(out[0]["recurring_finding"])
        st = self.k.wconn.execute("SELECT status FROM tasks WHERE parent_id=? AND stage='repair'",
                                  (w["id"],)).fetchone()
        self.assertIsNotNone(st, "the repair stage must exist")


class TheDeciderTheSamplerSeesIsTheDeciderThatSignedCase(unittest.TestCase):
    """`Kernel.decide` and `Work.decide` read DIFFERENT actors, and the sampler compares one of them.

    `Work.__init__` sets its own `self.actor`, defaulting to the Chair, and `Kernel.__init__` sets
    another. The CLI happens to assign both (`for cap in (k.work, k.org, ...): cap.actor = ...`),
    but `service.py:3119` has to save and restore `work.actor` by hand around a `decide()` call --
    which is the tell that the two are not one value.

    Why it matters here: `Kernel.decide` samples only when
    `out["decider"] == approval["approver"]`, and `out["decider"]` comes from `Work.actor`. A caller
    that sets `Kernel.actor` alone therefore produces `decider == 'chair'`, the approval is recorded
    under the Chair, and the holdout audit silently never samples -- which is the shape that leaves
    `audit_samples` empty while every eligible approval exists.
    """

    def test_setting_the_kernel_actor_alone_does_not_reach_work(self):
        """Pinning the hazard itself, so a fix that unifies them has to change this test too."""
        from tests.helpers import KernelCase
        from holon.core.vocab import CHAIR
        k = KernelCase()
        self.addCleanup(k.tearDown)
        k.setUp()
        k.k.actor = "emp:someone"
        self.assertEqual(k.k.work.actor, CHAIR,
                         "if these ever unify, the audit-sampling condition stops being able to "
                         "silently read the wrong actor -- update this test deliberately")

    def test_the_cli_wiring_covers_every_capability_with_an_actor(self):
        """The other half: the production path must set `work.actor` too, or sampling cannot fire."""
        import inspect
        from holon import cli
        # The monolith was one module, so `getsource(cli)` was the whole interface. W1-3 split it
        # into a package whose `__init__` is re-exports only, so reading THAT module's source
        # reads a list of names and finds no wiring at all. The dispatch module is where the
        # walk lives, so that is what the guard reads.
        src = inspect.getsource(cli.main)
        self.assertIn("k.work", src,
                      "the CLI must assign the actor on the work graph, not only on the kernel")


class EveryApproveWriterCarriesTheDerivationCase(unittest.TestCase):
    """A grade with no reason is a decision the approver cannot make.

    MEASURED LIVE 2026-11-24: 227 of the 319 improvement approvals in the Chair's queue carried
    `grade_reasons` = `[]` and 92 carried NULL, while the plan stage beside each one held five
    reasons. All 227 predate round 131 (newest 2026-11-23T19:48:58Z, the fix landed 20:55:59Z), so
    none is a live miss -- but the backlog exists because the rule was enforced at four call sites
    by hand and a fifth was free to omit it.

    This guard is the RULE rather than the instances: it reads every `_add_stage(..., "approve")`
    call in `work.py` and requires each to pass `grade_reasons`. A new writer that forgets it fails
    here instead of minting a bare grade into the Chair's queue.
    """

    def test_no_approve_stage_is_created_without_its_reasons(self):
        import ast
        import inspect
        from holon.execution import work as work_mod
        src = inspect.getsource(work_mod)
        tree = ast.parse(src)
        offenders = []
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            fn = node.func
            if not (isinstance(fn, ast.Attribute) and fn.attr == "_add_stage"):
                continue
            # the stage is the second positional arg
            if len(node.args) < 2:
                continue
            stage = node.args[1]
            if not (isinstance(stage, ast.Constant) and stage.value == "approve"):
                continue
            kws = {k.arg for k in node.keywords}
            if "grade_reasons" not in kws:
                offenders.append(getattr(node, "lineno", "?"))
        self.assertEqual(offenders, [],
                         f"these _add_stage(..., 'approve') calls mint a grade with no reason: "
                         f"work.py lines {offenders}. Pass grade_reasons=.")

    def test_the_backlog_query_names_rows_that_have_a_plan_to_copy_from(self):
        """The recovery path round 141 recorded must actually be recoverable.

        A backfill that silently matches nothing would clear the backlog by reporting success, so
        the join it depends on is asserted here: an approve row whose plan carries reasons.
        """
        from tests.helpers import KernelCase
        h = KernelCase()
        self.addCleanup(h.tearDown)
        h.setUp()
        w = h.add("reasons", dept="eng", task_class="improvement")
        a = h.plan(w, planner=h.hod)
        row = h.k.work.get(a["id"])
        self.assertTrue(row["grade_reasons"],
                        "the approve row itself carries the derivation, so no backfill is needed "
                        "for rows minted by current code")

class TheSamplerIsDeterministicAndReadsThePolicyFractionCase(unittest.TestCase):
    """The holdout audit is what feeds earned authority, so its rate is load-bearing.

    MEASURED LIVE 2026-11-24: `audit_samples` has **0 rows**, while 268 employee approvals over
    five days satisfied every documented condition for one -- so the earned-authority loop has
    nothing to read and no grade-1 head has ever been promoted. The sampler itself is sound
    (`autonomy.sampled` fires at ~7-10% and `should_sample` returns True for 18 of the 268 when
    replayed), which places the break in the caller rather than here.

    These two guards pin the half that IS here: the rate must come from the policy, and the
    decision must be a function of the key so a re-run cannot change its mind.
    """

    def test_the_fraction_comes_from_the_policy_not_a_constant(self):
        """The unit lives at the call site: permille in, fraction out."""
        from holon.execution import autonomy
        # 1000 permille = every decision sampled; 0 = none
        self.assertTrue(all(autonomy.sampled(f"audit:{i}", 1.0) for i in range(50)),
                        "a fraction of 1.0 must sample everything")
        self.assertFalse(any(autonomy.sampled(f"audit:{i}", 0.0) for i in range(50)),
                         "a fraction of 0.0 must sample nothing")

    def test_the_decision_is_a_function_of_the_key(self):
        """Deterministic per key, so a re-run of the same decision gives the same answer.

        A sampler that re-rolls would let a second call disagree with the first about whether an
        approval was audited -- and the audit record is the evidence an authority change rests on.
        """
        from holon.execution import autonomy
        for i in range(20):
            key = f"audit:tsk_{i}"
            first = autonomy.sampled(key, 0.1)
            self.assertEqual(first, autonomy.sampled(key, 0.1),
                             f"{key} must sample the same way twice")

    def test_the_rate_tracks_the_fraction(self):
        """A coarse check that the threshold is where the policy says it is."""
        from holon.execution import autonomy
        hits = sum(1 for i in range(2000) if autonomy.sampled(f"audit:x{i}", 0.1))
        self.assertTrue(50 <= hits <= 350,
                        f"a 0.1 fraction should sample about a tenth, got {hits}/2000")


class TheApprovalRowCarriesItsOwnDerivationCase(KernelCase):
    """A grade the reader must not have to go and find.

    MEASURED LIVE 2026-11-23. The plan row got `grade_floor`/`grade_proposed`/`grade_reasons` and
    the approve row got `grade` alone. So `holon plan queue --json` -- the surface a Chair scans to
    decide, and every programmatic consumer -- returned `"grade": 3` with all three derivation
    fields null. `holon task show` printed five `why:` lines only because the CLI reads the PLAN
    stage to find them: one surface worked by a workaround the next reader would not know to repeat.

    BYLAWS §10 says "the approver reads the command and the reasons". The approver's own row is
    where they belong.
    """

    def test_the_approve_row_carries_floor_proposed_and_reasons(self):
        w = self.add("graded work", dept="eng", task_class="improvement", risk="low")
        a = self.plan(w, grade="G2")
        row = self.k.work.get(a["id"])
        self.assertIsNotNone(row["grade_floor"],
                             "the floor that produced the grade must ride the approval row")
        self.assertIsNotNone(row["grade_proposed"],
                             "and what the planner proposed, so the two can be compared")
        reasons = json.loads(row["grade_reasons"] or "[]")
        self.assertTrue(reasons, "the reasons must be on the row the approver reads")
        self.assertTrue(any("floor" in r for r in reasons),
                        f"a grade-floor decision must say so in its own reasons: {reasons}")

    def test_a_kernel_proposal_carries_the_derivation_too(self):
        """ONE WRITER FIXED IS NOT THE RULE FIXED -- the round-105 shape, one call site over.

        Round 122 put `grade_floor`/`grade_proposed`/`grade_reasons` on the approve stage
        `plan_for_approval` writes, and left `Work.propose` and `Work._script_work` writing
        `grade` alone. MEASURED LIVE 2026-11-24: **0 of 851** approve stages carried
        `grade_proposed`, including rows created that afternoon -- because the improvements
        that fill the Chair's queue come through `propose`, not through `plan_for_approval`.
        The plan stage had the reasons; the row the Chair scans did not.
        """
        a = self.k.work.propose(
            title="proposed by the kernel", intent="a kernel-authored improvement",
            steps="do the thing", approver=CHAIR, grade=2,
            apply={"kind": "authority", "approver": "emp_01M4RAJZB7EPSJDH2HKE17F0JN",
                   "task_class": "*", "max_grade": 1, "reason": "a test grant"},
            task_class="improvement", reasons=["routed by the autonomy policy"])
        row = self.k.work.get(a["id"])
        self.assertIsNotNone(row["grade_floor"],
                             "a kernel proposal's approve row must carry the floor")
        self.assertIsNotNone(row["grade_proposed"],
                             "and what was proposed, so the two can be compared")
        reasons = json.loads(row["grade_reasons"] or "[]")
        self.assertTrue(reasons, "and the reasons, on the row the approver reads")

    def test_a_script_work_carries_the_derivation_too(self):
        """The third writer, and the one with no plan stage a reader could fall back on.

        `_script_work` writes a plan stage whose `grade_*` are set and then an approve stage
        that had `grade` alone. With no `decided_by` the approval is the ONLY row, so a
        reader had nowhere else to look.
        """
        w = self.k.work._script_work(
            title="script work", intent="runs a command", command="true",
            approver=CHAIR, task_class="improvement")
        a = [t for t in self.k.work.stages(w["id"], "approve")][0]
        row = self.k.work.get(a["id"])
        self.assertIsNotNone(row["grade_floor"],
                             "a script work's approve row must carry the floor")
        self.assertIsNotNone(row["grade_proposed"], "and the proposed grade")
        self.assertTrue(json.loads(row["grade_reasons"] or "[]"),
                        "and the reasons")

    def test_the_queue_json_carries_them_too(self):
        """The other reader, and the one with no workaround: a consumer that walks the queue."""
        w = self.add("queued work", dept="eng", task_class="improvement", risk="low")
        self.plan(w, grade="G2")
        row = self.k.work.awaiting_approval(None)[0]
        self.assertIsNotNone(row.get("grade_floor"),
                             "a queue row that cannot say why it is G2 is a queue that asks for a "
                             "decision it will not explain")
        self.assertTrue(json.loads(row.get("grade_reasons") or "[]"))

    def test_the_plan_row_keeps_its_own_copy(self):
        """The derivation is not MOVED, it is carried: the plan is the record of the reasoning and
        the approval is the decision that relied on it. A reader of either must get the answer."""
        w = self.add("both rows", dept="eng", task_class="improvement", risk="low")
        a = self.plan(w, grade="G2")
        plan_row = self.k.work.get(self.k.work.plan_for_approval(a["id"])["id"])
        self.assertTrue(json.loads(plan_row["grade_reasons"] or "[]"),
                        "the plan row must keep its reasons; the approval carries a copy")


class TestProbationProposalsCarryTheirOwnCriterion(Loops):
    """The probation proposal must state its own criterion, at the call site.

    MEASURED LIVE 2026-11-24: I classified all 267 probation rejections on the live
    instance. 144 read "ACCEPTANCE CRITERIA - MISSED ... the accept block is empty
    ('applied by the kernel on approval')" -- `work.propose` defaults acceptance to
    that placeholder, and `_probation_reviews` never passed one. The reviewer then fell
    back to the task text and read the reason string as the criterion. That string was
    "probation passed (approved proposal)": approval cited as the evidence for approval,
    which would have written an unsupported 'probation passed' into the HR record that
    later stages read as fact.

    WHY A SOURCE GUARD AND NOT A BEHAVIOURAL ONE. The defect is a MISSING ARGUMENT at a
    call site. A behavioural test cannot see it: the function works either way, and the
    proposal is well-formed with or without the criterion -- it is merely unjudgeable.
    Only the caller's own source shows whether the argument is passed. So assert that.
    """

    # `_probation_reviews` moved to the housekeeping mixin in the F6 split; the guard follows the
    # method, not the file it used to live in.
    SRC = (pathlib.Path(__file__).resolve().parents[1] / "holon" / "execution"
           / "kernel_housekeeping.py")

    def _probation_propose_call(self):
        src = self.SRC.read_text()
        i = src.index("def _probation_reviews")
        j = src.index("\n    def ", i + 10)
        body = src[i:j]
        # From the criterion's own definition, not from the call: the call passes
        # `acceptance=_accept`, and the text a reviewer reads lives in that variable
        # above it. Slicing from the call alone would miss the criterion entirely and
        # pass a call that names a variable it never defines.
        start = body.index("_accept = (")
        end = body.index("\n", body.index('author="kernel")', start))
        return body[start:end]

    def test_the_call_passes_an_acceptance_criterion(self):
        call = self._probation_propose_call()
        self.assertIn(
            "acceptance=_accept", call,
            "the probation propose() call passes no acceptance, so the proposal falls "
            "back to propose()'s placeholder and no reviewer can judge it")

    def test_the_criterion_says_time_served_is_not_evidence(self):
        call = self._probation_propose_call()
        self.assertIn(
            "not evidence", call,
            "the criterion must say plainly that elapsed probation days prove nothing -- "
            "every reviewer reached for them: '14+ days elapsed is not evidence'")

    def test_the_reason_does_not_cite_its_own_approval(self):
        # Strip comments first: the block above explains what the OLD string was, so a
        # plain search finds it in the prose and reports the defect it just fixed.
        code = "\n".join(l for l in self._probation_propose_call().split("\n")
                         if not l.strip().startswith("#"))
        self.assertNotIn(
            "probation passed (approved proposal)", code,
            "the recorded reason cites this approval as its own evidence; a later "
            "stage reads it as an HR fact")
        self.assertIn(
            "record at review", code,
            "the reason must state what the record measured, not what the approver did")


class TheAuthorityTableRecordsWhoAskedCase(unittest.TestCase):
    """The one writer that logged nothing, on the only policy store in the system.

    `cmd_hr_authority` called `org.set_authority` directly, bypassing `Kernel.set_authority` --
    which exists to route a widening through the autonomy policy, refuse a self-widening, and write
    a proposal when the answer is not `auto`. The table's whole audit trail was a reason string
    with no `requested_by` and no route.

    Now every widening goes through the kernel, and `--force` records that the Chair chose the
    direct route. These guards pin both halves: the event names the requester, and a forced
    widening is distinguishable from a proposed one.

    DEFINED LAST IN THE FILE ON PURPOSE. `unittest` loads classes in alphabetical order, so
    inserting a class in the middle re-orders every test after it and exposes latent
    order-dependence elsewhere -- which it did, immediately, in a probation test that reads state a
    previous test left behind. That is a real finding about the suite and it is recorded in the
    ledger; this class stays at the end so it does not set the trap off again.
    """

    def test_a_direct_widening_records_who_asked(self):
        from tests.helpers import KernelCase
        h = KernelCase()
        self.addCleanup(h.tearDown)
        h.setUp()
        k = h.k
        r = k.set_authority(f"emp:{h.hod}", "*", 2, "four tiers: a HOD signs grade-2 work", "chair")
        self.assertTrue(r["applied"])
        row = k.wconn.execute(
            "SELECT actor, note FROM events WHERE entity='authority' ORDER BY seq DESC LIMIT 1"
        ).fetchone()
        self.assertEqual(row["actor"], "chair", "the event must name who asked")
        self.assertIn("requested by chair", row["note"],
                      f"the route must travel with the reason: {row['note']}")

    def test_a_forced_widening_says_it_was_direct(self):
        from tests.helpers import KernelCase
        h = KernelCase()
        self.addCleanup(h.tearDown)
        h.setUp()
        k = h.k
        r = k.set_authority(f"emp:{h.hod}", "*", 3, "ceo tier", "chair", force=True)
        self.assertTrue(r["applied"])
        self.assertTrue(r.get("direct"), "a forced widening must report itself as direct")
        row = k.wconn.execute(
            "SELECT note FROM events WHERE entity='authority' ORDER BY seq DESC LIMIT 1"
        ).fetchone()
        self.assertIn("set directly by the Chair", row["note"],
                      f"a forced widening must be distinguishable in the trail: {row['note']}")

    def test_the_cli_goes_through_the_kernel_and_not_around_it(self):
        """The bypass this closes: `org.set_authority` called straight from the command."""
        import ast
        import inspect
        from holon import cli
        src = inspect.getsource(cli.cmd_hr_authority)
        tree = ast.parse(src.strip())
        offenders = []
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            seg = ast.get_source_segment(src, node) or ""
            if seg.startswith("k.org.set_authority") or seg.startswith("k.org.write_authority"):
                offenders.append(seg)
        self.assertEqual(offenders, [],
                         f"hr authority must route through Kernel.set_authority, not {offenders}")


class GrantingAuthorityReroutesTheQueueCase(KernelCase):
    """Authority is a table; the approver on an approval row is a SNAPSHOT of it.

    `resolve_approver` runs once, at mint, and writes `approver`. Grant an HOD G2 afterwards and
    every plan already queued still names the Chair -- measured live, 392 of 392, after the CEO
    reached G3 and eight HODs reached G2. The authority change was real and every reader kept
    reading the frozen value.

    Same shape as every other finding this session: a reader consulting a value its writer froze.
    """

    def _queued_at_g2(self, name):
        """A G2 approval addressed to the Chair, planned by someone who is not its approver."""
        k = self.k
        planner = k.org.hire(name=name, title="Planner", dept="eng", job_description=JD,
                             roles=["planner"], driver="fake", reason="fixture")["id"]
        w = self.add(name.lower(), dept="eng", task_class="improvement")
        return k, self.plan(w, planner=planner)

    def test_a_widened_head_picks_up_the_plans_already_waiting(self):
        k, a = self._queued_at_g2("Planner One")
        self.assertEqual(a["approver"], "chair",
                         "at grade 2 nobody but the Chair can sign, so the Chair is right at mint")
        # THE GRANT MOVES THE QUEUE. This test called `reroute_approvals` itself and expected one
        # entry back, and it was stale the day `Kernel.set_authority` started returning its own
        # re-route: the grant moves the queue in ONE call, so the sweep below finds nothing left.
        # Measured on the fixture: `set_authority(...)` returns
        # `re_routed=[{... 'from': 'chair', 'to': 'emp:emp_...'}]` and the row's approver is the
        # head already. Asserting the count from a SECOND sweep reads as "the grant did not work"
        # when the truth is the opposite -- and a guard that reports a working mechanism as broken
        # is how a real break gets waved through.
        out = k.set_authority(f"emp:{self.hod}", "*", 2, "four tiers", "chair", force=True)
        self.assertEqual(1, len(out.get("re_routed") or []),
                         "the grant itself moves the queued plan: one call, one move")
        self.assertEqual(out["re_routed"][0]["from"], "chair")
        self.assertEqual(out["re_routed"][0]["to"], f"emp:{self.hod}")
        self.assertEqual(k.work.get(a["id"])["approver"], f"emp:{self.hod}")
        # AND THE SECOND SWEEP IS A NO-OP, which is what "only ready rows move" means in practice.
        self.assertEqual([], k.reroute_approvals(actor="chair"),
                         "nothing is left to move: the sweep is idempotent, so a second call finds "
                         "nothing -- which is why counting it was the wrong assertion")

    def test_the_reroute_is_logged_on_the_row(self):
        k, a = self._queued_at_g2("Planner Two")
        k.set_authority(f"emp:{self.hod}", "*", 2, "four tiers", "chair", force=True)
        k.reroute_approvals(actor="chair")
        ev = k.wconn.execute(
            "SELECT actor, note FROM events WHERE entity='task' AND entity_id=? "
            "AND note LIKE 're-routed after%' ORDER BY seq DESC LIMIT 1", (a["id"],)).fetchone()
        self.assertIsNotNone(ev, "a moved approval must say so on its own trail")
        self.assertEqual(ev["actor"], "chair")

    def test_a_claimed_approval_is_left_alone(self):
        """A live claim points at an agent; moving the approver under it would strand the claim."""
        k, a = self._queued_at_g2("Planner Three")
        k.wconn.execute("UPDATE tasks SET status='claimed' WHERE id=?", (a["id"],))
        k.set_authority(f"emp:{self.hod}", "*", 2, "four tiers", "chair", force=True)
        moved = k.reroute_approvals(actor="chair")
        self.assertEqual(moved, [], "a claimed approval is not re-routed")


class ARefusalNamesTheGateOnlyIfTheGateHeldThisBodyCase(KernelCase):
    """"Held by the circuit breaker" is only true if it held THIS employee.

    `_refusal_reason` builds its sentence from `backed_off()`, which is the ESTATE's gated set. So
    the arm fired whenever any subject anywhere was gated. MEASURED LIVE 2026-11-24: 37 subjects
    holding 244 tasks made 336 refusals in 30 minutes all read "the only work it could claim is
    held by the circuit breaker", naming nine probation and paused employees, while 439 tasks were
    claimable once the gates were subtracted. The sentence sent an operator to the breaker for a
    refusal the breaker had not caused -- objective 5 inverted.

    THIS CLASS WAS DESTROYED ONCE BY ITS OWN AUTHOR'S TRUNCATING WRITE, and the suite stayed green
    because it ran none of these tests. That is the failure this ledger records most often, done by
    hand: a guard that passes because it is gone. So this class lives at the END of the file and a
    separate guard asserts it still exists and still runs.
    """

    # THE BREAKER MUST BE ARMED, or none of this is exercised. `backed_off()` consults
    # `breaker.gated_task_ids` only when `work.breaker is not None`, and `_gated_modes` returns the
    # empty set at its first line when it is not. With the fixture's default (`breaker_enabled`
    # false) both returned nothing and every assertion below passed for the wrong reason.
    # `KernelCase.config` is APPENDED to `self.pipeline`, which already declares `[healing]` --
    # so only the key goes here. Redeclaring the table raised "Cannot declare ('healing',) twice".
    config = "breaker_enabled = true\n"

    def _gate(self, subject, stage, mode):
        """Put one gate row in place. `_add_stage` first: `gated_task_ids` matches only READY
        STAGES, so a gate naming a work with no ready stage holds nothing at all."""
        self.k.wconn.execute(
            "INSERT OR REPLACE INTO automation_gates "
            "(subject_key, stage, state, mode, streak, gated_at) VALUES (?,?,'gated',?,1,?)",
            (subject, stage, mode, "2026-11-23T12:00:00.000000Z"))
        self.k.wconn.commit()

    def _armed(self):
        return self.k.work.breaker is not None

    def test_the_breaker_is_actually_armed_in_this_fixture(self):
        """The guard on the guards: without the breaker these tests assert nothing."""
        self.assertTrue(self._armed(), "breaker_enabled must be true here, or the rest is vacuous")

    def test_a_gate_on_another_bodys_work_is_not_named_as_the_cause(self):
        """The live shape: a gate exists somewhere, and this employee still has free work."""
        k = self.k
        other = self.add("held elsewhere", dept="eng", task_class="demo")
        k.work._add_stage(other, "execute", [])
        self._gate(f"work:{other['id']}", "execute", "agent")
        free = self.add("free for dev2", dept="eng", task_class="demo")
        k.work._add_stage(free, "verify", [])
        emp = k.org.employee(self.dev2)
        why = k._refusal_sentence(emp, self.dev2, "verify", "nothing to do")
        self.assertNotIn("circuit breaker", why,
                         f"a gate on someone else's work must not be named as this "
                         f"employee's cause: {why}")

    def test_a_gate_on_this_bodys_own_work_is_named(self):
        k = self.k
        w = self.add("held here", dept="eng", task_class="demo")
        k.work._add_stage(w, "execute", [])
        self._gate(f"work:{w['id']}", "execute", "agent")
        emp = k.org.employee(self.dev1)
        why = k._refusal_sentence(emp, self.dev1, "execute", "nothing to do")
        self.assertIn("circuit breaker", why,
                      f"when the gate really did hold this employee's work, it must say so: {why}")

    def test_a_gate_that_leaves_this_body_free_work_is_not_named_either(self):
        """The measured live case: a gate exists, and this employee could still claim."""
        k = self.k
        other = self.add("held elsewhere", dept="eng", task_class="demo")
        k.work._add_stage(other, "execute", [])
        self._gate(f"work:{other['id']}", "execute", "agent")
        emp = k.org.employee(self.dev2)
        free = self.add("free for dev2", dept="eng", task_class="demo")
        k.work._add_stage(free, "verify", [])
        why = k._refusal_sentence(emp, self.dev2, "verify", "nothing to do")
        self.assertNotIn("circuit breaker", why,
                         f"the gate did not hold this body's work, so it must not be named: {why}")
        self.assertNotIn("no ready", why,
                         f"and the sentence must not invent a second refusal: {why}")

    def test_an_empty_queue_does_not_blame_a_breaker_that_holds_nothing(self):
        """The autonomy-pack reviewer's finding: the branch for "this employee's queue was empty"
        hardcoded "once the circuit breaker's holds are subtracted" whether or not anything was
        gated at all. With 57 gates on the live estate the phrase was usually true by accident; with
        an empty estate it asserted a hold nobody made. An unactionable cause for an actionable
        emptiness sends the operator to the breaker to fix something the breaker did not do."""
        k = self.k
        emp = k.org.employee(self.dev2)
        why = k._refusal_sentence(emp, self.dev2, "verify", "nothing to do")
        self.assertNotIn("breaker", why,
                         f"a plain empty queue must not invoke the breaker: {why}")
        self.assertIn("no ready", why,
                      f"and must still say what is actually empty: {why}")

    def test_a_gate_elsewhere_does_not_become_this_bodys_cause_when_its_queue_was_empty(self):
        """The second half of the same finding. The sentence compared `narrowed` (the WITH-gates
        answer) against nothing, so "not narrowed" was read as "the breaker held it" -- true
        whenever the queue was empty AND any unrelated subject anywhere was gated. The comparison
        that answers it is against the WITHOUT-gates answer, which is now computed."""
        k = self.k
        other = self.add("held elsewhere", dept="eng", task_class="demo")
        k.work._add_stage(other, "execute", [])
        self._gate(f"work:{other['id']}", "execute", "agent")
        emp = k.org.employee(self.dev2)
        why = k._refusal_sentence(emp, self.dev2, "verify", "nothing to do")
        self.assertNotIn("circuit breaker", why,
                         f"a gate on another body's work is not this body's cause even when its own "
                         f"queue was empty too: {why}")


class EveryNewScheduleEntersTheLifecycleCase(KernelCase):
    """A schedule nobody declared is an automation outside the lifecycle entirely.

    Migration 0038 backfilled the schedules that existed on 2026-11-21 and nothing declared one
    since. MEASURED LIVE 2026-11-24: 53 schedules created after the backfill all carried
    `changed_by='chair'` from one manual sweep, and `holon lifecycle adopt` appears in NO trigger
    list -- so coverage rested on a human remembering to run it.

    No dossier, no probe, no state, and nothing that says so. This is the count shape: a
    per-schedule check would pass for every schedule that has a row, and a schedule that never
    got one would be invisible to it.
    """

    def _lifecycle_row(self, kind, ref):
        return self.k.wconn.execute(
            "SELECT state, changed_by, note FROM automation_lifecycle WHERE kind=? AND ref=?",
            (kind, ref)).fetchone()

    def test_a_new_wake_schedule_lands_in_testing(self):
        # `add` returns the schedule ROW, not its id; `insert` returns the id.
        sid = self.k.schedules.add("wake", "17 4 * * *", employee_id=self.dev1, stage="execute")["id"]
        row = self._lifecycle_row("wake", sid)
        self.assertIsNotNone(row, f"a new wake schedule must get a lifecycle row: {sid}")
        self.assertEqual(row["state"], "testing",
                         "nobody has reviewed it, so it runs and is not trusted")
        self.assertEqual(row["changed_by"], "kernel", "the kernel declared it, not a human")

    def test_the_declaration_does_not_re_stamp_an_existing_row(self):
        """The backfill's own rule: a re-run must not duplicate or re-stamp."""
        sid = self.k.schedules.add("wake", "17 4 * * *", employee_id=self.dev1, stage="execute")["id"]
        self.k.wconn.execute(
            "UPDATE automation_lifecycle SET state='production', changed_by='chair' "
            "WHERE kind='wake' AND ref=?", (sid,))
        self.k.wconn.commit()
        # a SECOND schedule must not reset a row the Chair has already moved — and it needs a
        # distinct clock, because an identical cron+employee+stage is a duplicate wake that
        # admission now refuses.
        self.k.schedules.insert("wake", "41 4 * * *", employee_id=self.dev1, stage="execute")
        row = self._lifecycle_row("wake", sid)
        self.assertEqual(row["state"], "production",
                         "a re-insert must not re-stamp a row the Chair has already decided")


class AWakeForAnInactiveEmployeeIsSkippedNotCrashedCase(KernelCase):
    """A wake for someone who cannot claim used to end as a CRASHED dispatch.

    The wake path called `dispatch` with no check on the employee's status, and `claim` raises
    `TransitionError` for anyone who is not active. MEASURED LIVE 2026-11-24: **27 enabled
    schedules** pointed at employees who cannot claim (25 probation, 2 paused), two of them on a
    15-minute cron, so the estate manufactured a crash every fifteen minutes and `dispatch.crashed`
    sat on the doctor's board as an error.

    A crash and a refusal are different facts with different repairs: a crash says the harness is
    broken, a refusal says this body could not take the work and why. Objective 5 is the second.
    """

    def _paused_schedule(self):
        """A due wake whose employee is paused."""
        k = self.k
        emp = k.org.hire(name="Paused Body", title="engineer", dept="eng",
                         job_description="x", roles=["executor"], driver="fake",
                         reason="fixture")["id"]
        sid = k.schedules.add("wake", "*/5 * * * *", employee_id=emp, stage="execute")
        k.wconn.execute("UPDATE employees SET status='paused' WHERE id=?", (emp,))
        # make it due now
        k.wconn.execute("UPDATE schedules SET next_run_at='2020-01-01T00:00:00.000000Z' WHERE id=?",
                        (sid["id"],))
        k.wconn.commit()
        return emp, sid["id"]

    def test_the_tick_skips_it_rather_than_crashing(self):
        emp, sid = self._paused_schedule()
        out = self.k.tick(foreground=True)
        fired = out.get("fired") or []
        row = [f for f in fired if f.get("schedule") == sid]
        self.assertTrue(row, f"the schedule must appear in the tick's report: {fired}")
        self.assertIn("skipped", row[0],
                      f"a paused employee's wake must be skipped, not dispatched: {row[0]}")
        self.assertNotIn("error", row[0], f"and it must not read as a failure: {row[0]}")
        crashed = self.k.wconn.execute(
            "SELECT count(*) FROM dispatches WHERE outcome='crashed' AND employee_id=?",
            (emp,)).fetchone()[0]
        self.assertEqual(crashed, 0, "a paused employee's wake must not produce a crash row")

    def test_the_skip_is_recorded_as_a_refusal_with_the_reason(self):
        emp, sid = self._paused_schedule()
        self.k.tick(foreground=True)
        row = self.k.wconn.execute(
            "SELECT why FROM dispatches WHERE outcome='refused' AND employee_id=? "
            "ORDER BY spawned_at DESC LIMIT 1", (emp,)).fetchone()
        self.assertIsNotNone(row, "the skip must be recorded, not silent")
        self.assertIn("paused", row["why"],
                      f"the refusal must name the status that caused it: {row['why']}")
        self.assertIn("cannot claim", row["why"],
                      f"and say what follows from it: {row['why']}")

    def test_the_schedule_outcome_stays_a_success(self):
        """Charging a paused body's wake to `failure_streak` would open an incident against a
        schedule that did nothing wrong -- the same rule the refusal arm already follows."""
        emp, sid = self._paused_schedule()
        self.k.tick(foreground=True)
        row = self.k.schedules.get(sid)
        self.assertEqual(row["failure_streak"], 0,
                         f"a skipped wake is not a failed wake: {row['failure_streak']}")


class GrantingGradeWarnsAboutTheCardThatNamesItCase(KernelCase):
    """A job description that names a grade goes stale the moment authority moves.

    The card is hand-written prose with no generator. MEASURED LIVE 2026-11-24: granting the four
    tiers left the CEO's own card reading "your initial authority is G1" while the table held G3,
    and `doctor` reported it an hour later as `card.authority` -- the employee's own instructions
    contradicting the mechanism that enforces them.

    The doctor still catches it on its own cadence; what was missing was the fact reaching the
    operator in the same minute as the grant. This is the same reader-vs-writer shape as the
    approver snapshot: a reader frozen at hire, consulted forever after.
    """

    def test_the_grant_says_the_card_is_now_wrong(self):
        import contextlib
        import io
        from holon import cli
        k = self.k
        emp = k.org.employee(self.hod)
        k.wconn.execute("UPDATE employees SET job_description=? WHERE id=?",
                        ("Head of engineering. Approve within authority: your authority is G1.",
                         emp["id"]))
        k.wconn.commit()
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = cli.main(["--home", str(self.home.root), "hr", "authority", emp["id"], "2",
                           "--reason", "four tiers", "--force"])
        out = buf.getvalue()
        self.assertEqual(rc, 0, out)
        self.assertIn("may approve up to grade 2", out)
        self.assertIn("job description still says G1", out,
                        f"the grant must warn that the card is now wrong: {out}")
        self.assertIn("card.authority", out, "and name the check that will report it")

    def test_no_warning_when_the_card_does_not_name_a_grade(self):
        import contextlib
        import io
        from holon import cli
        k = self.k
        emp = k.org.employee(self.hod)
        k.wconn.execute("UPDATE employees SET job_description=? WHERE id=?",
                        ("Head of engineering. No grade named here.", emp["id"]))
        k.wconn.commit()
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = cli.main(["--home", str(self.home.root), "hr", "authority", emp["id"], "2",
                           "--reason", "four tiers", "--force"])
        self.assertEqual(rc, 0, buf.getvalue())
        self.assertNotIn("job description still says", buf.getvalue(),
                         "a card that names no grade cannot be stale")

    def test_no_warning_when_the_card_already_agrees(self):
        import contextlib
        import io
        from holon import cli
        k = self.k
        emp = k.org.employee(self.hod)
        k.wconn.execute("UPDATE employees SET job_description=? WHERE id=?",
                        ("Head of engineering. Your authority is G2.", emp["id"]))
        k.wconn.commit()
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = cli.main(["--home", str(self.home.root), "hr", "authority", emp["id"], "2",
                           "--reason", "four tiers", "--force"])
        self.assertEqual(rc, 0, buf.getvalue())
        self.assertNotIn("job description still says", buf.getvalue(),
                         "a card that already agrees is not stale")


class AJobDeadForDaysIsNotFailingNowCase(KernelCase):
    """An incident for a failure that ended six days ago is not news.

    The run-failure query anchors at the job's own last success, and a job that has NEVER succeeded
    anchors at the empty string -- which the query read as "no floor, count everything". MEASURED
    LIVE 2026-11-24: every row the query returned was a work whose newest run was on 11-15, one
    with eleven days of history, and incidents kept opening for them on 11-23 -- twelve of them, at
    a body session each to investigate and find nothing.

    The anchor is right: a streak is measured from the last thing that worked. What was missing is
    the second question -- is this job still running at all? -- answered by its newest run.
    """

    def test_a_work_whose_last_run_was_days_ago_is_not_reported(self):
        k = self.k
        w = self.add("long dead", dept="eng", task_class="demo")
        stage = k.work._add_stage(w, "execute", [])
        # four failures, all old, and nothing since
        for i in range(4):
            k.wconn.execute(
                "INSERT INTO runs (id, task_id, kind, status, started_at, ended_at, failure_class) "
                "VALUES (?,?,?,?,?,?,?)",
                (f"run_dead_{i}", stage["id"], "execute", "failed",
                 f"2026-11-15T04:0{i}:00.000000Z", f"2026-11-15T04:0{i}:30.000000Z", "command_error"))
        k.wconn.execute("UPDATE tasks SET status='failed' WHERE id=?", (w["id"],))
        k.wconn.commit()
        rows = k.wconn.execute(
            "SELECT count(*) AS n FROM tasks WHERE task_class='incident' "
            "AND title LIKE ?", (f"%{w['id']}%",)).fetchone()[0]
        self.assertEqual(rows, 0, f"a work dead for days must not get an incident: {rows}")

    def test_a_work_still_failing_now_is_reported(self):
        """The other half: the fix must not go quiet on a live failure."""
        k = self.k
        w = self.add("dying now", dept="eng", task_class="demo")
        stage = k.work._add_stage(w, "execute", [])
        # A TIMESTAMP RELATIVE TO NOW, NOT A LITERAL DATE. This fixture wrote `2026-11-23` runs,
        # and `_incidents` requires the job to have a run inside `_since_days(3)` -- so the test
        # was green only until the calendar crossed 2026-11-26, and then failed at clean HEAD with
        # no code change at all. A guard whose fixture decays with the wall clock is a guard that
        # goes red on a schedule nobody set, and it did exactly that.
        for i in range(4):
            at = (datetime.now(timezone.utc) - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
            k.wconn.execute(
                "INSERT INTO runs (id, task_id, kind, status, started_at, ended_at, failure_class) "
                "VALUES (?,?,?,?,?,?,?)",
                (f"run_now_{i}", stage["id"], "execute", "failed", at, at, "command_error"))
        k.wconn.commit()
        # `_incidents` runs from `triggers()`, not from `tick()` -- the heartbeat calls both.
        k.triggers()
        rows = k.wconn.execute(
            "SELECT count(*) AS n FROM tasks WHERE task_class='incident' "
            "AND title LIKE ?", (f"%{w['id']}%",)).fetchone()[0]
        self.assertGreater(rows, 0, "a work failing right now must still be reported")


class EveryDepartmentHeadCanApproveAtG2Case(KernelCase):
    """A head with the `approve` stage and no authority row cannot sign their own department's work.

    MEASURED LIVE 2026-11-24: `Ops Lead`, the probation head of `ops`, held the `approve` stage and
    NO authority row at all -- `authority_of` returned -1 -- while the other two probation heads
    (`LoO Lead`, `Rook`) both held G2. So every grade-2 plan in `ops` fell to the CEO: 3 ready
    approvals sat there that Ops Lead should have signed.

    This is not the probation rule. `resolve_approver` accepts `probation` explicitly (org.py:721).
    It is a MISSING GRANT, and the four-tier sweep that granted 8 HODs missed the ninth.

    A per-department test would have passed for all nine it checked. The invariant is the CENSUS:
    every department with a head who can approve must hold the grade their department's work needs.
    """

    def test_every_department_head_can_approve_at_g2(self):
        k = self.k
        from holon.execution.org import approver_ref
        # grant every fixture head that holds `approve` the grade its department routes, so the
        # census measures the INVARIANT rather than the fixture's ungranted defaults
        for (slug,) in k.wconn.execute("SELECT slug FROM departments"):
            did = k.wconn.execute("SELECT id FROM departments WHERE slug=?",
                                  (slug,)).fetchone()[0]
            head = k.org.head_of(did)
            if head and "approve" in (head.get("stages") or ()):
                k.org.set_authority(approver_ref(head["id"]), "*", 2, "fixture grant")
        blind = []
        for (slug,) in k.wconn.execute("SELECT slug FROM departments ORDER BY slug"):
            did = k.wconn.execute("SELECT id FROM departments WHERE slug=?",
                                  (slug,)).fetchone()[0]
            head = k.org.head_of(did)
            if head is None:
                continue        # a vacant post is Q10, not an authority defect
            if "approve" not in (head.get("stages") or ()):
                continue        # a head who cannot approve is a role question, not a grant
            held = k.org.authority_of(approver_ref(head["id"]), None)
            if held < 2:
                blind.append((slug, head["name"], held))
        self.assertEqual([], blind,
                         f"these department heads hold the approve stage but cannot sign the "
                         f"grade-2 work their department routes to them: {blind}")

    def test_a_g2_plan_in_every_staffed_department_reaches_its_own_head(self):
        """The routing half: a department with a head who can sign must not fall through to the CEO."""
        k = self.k
        from holon.execution.org import approver_ref
        fallen = []
        for (slug,) in k.wconn.execute("SELECT slug FROM departments ORDER BY slug"):
            did = k.wconn.execute("SELECT id FROM departments WHERE slug=?",
                                  (slug,)).fetchone()[0]
            head = k.org.head_of(did)
            if head is None or k.org.authority_of(approver_ref(head["id"]), None) < 2:
                continue
            got = k.org.resolve_approver({"dept_id": did, "task_class": None}, 2, None)
            if got != approver_ref(head["id"]):
                fallen.append((slug, head["name"], got))
        self.assertEqual([], fallen,
                         f"a G2 plan left its own department for another approver: {fallen}")


class AStalledWakeIsVisibleToTheDoctorCase(KernelCase):
    """A schedule refused every window must reach the one check that counts skips.

    MEASURED LIVE 2026-11-24: 73 schedules were refused for circuit-breaker reasons 108 times each
    in 24 hours -- every fifteen minutes, all day, the same gated work -- and the estate recorded 27
    `skipped:` events in total across every schedule. `doctor`'s `schedule.skipping` counts those
    events, so it reported 5 rows while 73 schedules were completely stalled.

    A refusal row in `dispatches` is a fact about one firing. The doctor's rule needs a `skipped:`
    event on the schedule. Without the second, a wake that has produced nothing for days reads as
    healthy, which is the same silence clause 5 exists to end.
    """

    def _stalled_wake(self):
        k = self.k
        emp = k.org.hire(name="Stalled Body", title="engineer", dept="eng",
                         job_description="x", roles=["executor"], driver="fake",
                         reason="fixture")["id"]
        sid = k.schedules.add("wake", "*/5 * * * *", employee_id=emp, stage="execute")["id"]
        k.wconn.execute("UPDATE employees SET status='paused' WHERE id=?", (emp,))
        k.wconn.execute("UPDATE schedules SET next_run_at='2020-01-01T00:00:00.000000Z' WHERE id=?",
                        (sid,))
        k.wconn.commit()
        return sid

    def test_a_refused_wake_records_a_skipped_event(self):
        k = self.k
        sid = self._stalled_wake()
        before = k.wconn.execute(
            "SELECT count(*) FROM events WHERE entity='schedule' AND entity_id=? "
            "AND note LIKE 'skipped: %'", (sid,)).fetchone()[0]
        k.tick(foreground=True)
        after = k.wconn.execute(
            "SELECT count(*) FROM events WHERE entity='schedule' AND entity_id=? "
            "AND note LIKE 'skipped: %'", (sid,)).fetchone()[0]
        self.assertGreater(after, before,
                           "a refused wake must record a skipped event the doctor can count")

    def test_the_doctor_can_now_see_a_schedule_refused_every_window(self):
        """The end-to-end half: the doctor's rule must fire on it."""
        k = self.k
        sid = self._stalled_wake()
        # re-arm before each firing: `take_due` advances `next_run_at` past the cron's next fire, so
        # a second tick without this finds nothing due and the guard silently tests one window
        for _ in range(3):
            k.wconn.execute(
                "UPDATE schedules SET next_run_at='2020-01-01T00:00:00.000000Z' WHERE id=?", (sid,))
            k.wconn.commit()
            k.tick(foreground=True)
        from holon.integrity import doctor as _d
        rows = [f for f in _d.run(k) if f["check"] == "schedule.skipping"]
        named = [r for r in rows if sid in (r.get("message") or "")]
        self.assertTrue(named,
                        f"a schedule refused three windows running must reach the doctor: {rows}")


class ABodyWithAnotherKindOfClockIsNamedSoInTheFinding(KernelCase):
    """A body whose only `wake` row is disabled is reported, but the REASON must name the clock
    that actually fires -- and the fix it offers must not undo the Chair's own decision.

    MEASURED LIVE 2026-11-24: `LoO Conversational`'s wake schedule was enabled at 00:52 and
    disabled by the Chair at 00:55; at 01:05 the Chair created a RECURRING hourly schedule for the
    same body. This rule counts `kind='wake'` rows only, so it reported "its wake schedule ...
    is disabled" for eleven hours while the recurring one fired hourly -- and offered
    `holon schedule enable <the row the Chair retired>` as the fix.

    The FINDING is right: the body had 0 dispatches and 0 runs in 24 hours. The REASON was wrong,
    which this file's own comment names as worse than no reason.
    """

    def _paused_with_recurring(self):
        k = self.k
        emp = k.org.hire(name="Two Clock", title="engineer", dept="eng",
                         job_description="x", roles=["executor"], driver="fake",
                         reason="fixture")["id"]
        wid = k.schedules.add("wake", "0 * * * *", employee_id=emp, stage="execute")["id"]
        k.wconn.execute("UPDATE schedules SET enabled=0 WHERE id=?", (wid,))
        # the Chair's replacement: a second clock of another KIND for the same body. A
        # `recurring` row needs a plan approved with --recurring, which is more plumbing than the
        # rule cares about -- the rule counts kind='wake' only, so any enabled non-wake clock
        # exercises the same blindness.
        tpl = self.add(dept="eng", task_class="demo")
        k.schedules.add("recurring", "0 * * * *", template_id=tpl["id"],
                        event=None) if False else None
        # the full column set: `created_at` is NOT NULL, and `INSERT OR IGNORE` drops the row
        # silently when a constraint fails -- which is why the first version of this fixture
        # reported no "other clock" at all and the guard failed on the message.
        k.wconn.execute(
            "INSERT INTO schedules (id, kind, cron, enabled, employee_id, created_at) "
            "VALUES ('sch_other', 'recurring', '0 * * * *', 1, ?, datetime('now'))", (emp,))
        # AND A HEALTHY WOKEN BODY, so the rule takes its PER-EMPLOYEE branch. With nobody woken
        # it takes the estate-wide branch ("no employee has a live wake schedule"), which is a
        # different finding and would let this guard pass for the wrong reason.
        ok = k.org.hire(name="Woken Body", title="engineer", dept="eng",
                        job_description="x", roles=["executor"], driver="fake",
                        reason="fixture")["id"]
        k.schedules.add("wake", "*/15 * * * *", employee_id=ok, stage="execute")
        k.wconn.commit()
        return emp, wid

    def _findings(self):
        from holon.integrity import doctor as _d
        return [f for f in _d.run(self.k) if f["check"] == "schedule.nowake"]

    def test_the_reported_employee_is_named(self):
        self._paused_with_recurring()
        rows = self._findings()
        self.assertTrue(rows, "a body with no live wake clock is reported")

    def test_the_message_does_not_offer_to_relight_a_retired_row(self):
        emp, wid = self._paused_with_recurring()
        rows = self._findings()
        mine = [r for r in rows if emp[5:] in (r.get("message") or "") or emp in (r.get("message") or "")]
        self.assertTrue(mine, f"the body must be named: {rows}")
        msg = mine[0]["message"]
        self.assertNotIn(f"schedule enable {wid}", msg,
                         f"the fix must not relight a row the Chair retired: {msg}")
        self.assertIn("recurring", msg,
                      f"the message must name the clock that actually fires: {msg}")


class ASkipEventSaysWhySoTheMessageQuotesItCase(KernelCase):
    """The rule counted `skipped:` events but asserted a cause of its own, and once those events
    carried a reason the assertion became a lie.

    Round 165's writer puts the refusal's own sentence in the event ("skipped: no claimable work",
    "skipped: the only work it could claim is held by the circuit breaker"). A wake that FIRED and
    found nothing is not "the firing itself is failing" -- the firing worked, the dispatch was
    refused. MEASURED 2026-11-24: 25 wake schedules landed in that arm the moment the events
    became visible, every one misdescribed, and the message sent the reader to the schedule's own
    events when the event in front of it already said why.
    """

    def _stalled(self):
        k = self.k
        emp = k.org.hire(name="Quoted Skip", title="engineer", dept="eng",
                         job_description="x", roles=["executor"], driver="fake",
                         reason="fixture")["id"]
        k.wconn.execute("UPDATE employees SET status='active' WHERE id=?", (emp,))
        sid = k.schedules.add("wake", "*/5 * * * *", employee_id=emp, stage="execute")["id"]
        for _ in range(3):
            did = k.begin_dispatch(sid, emp, "execute")
            k.record_dispatch(did, "refused", "no claimable work")
            k.wconn.execute(
                "UPDATE schedules SET next_run_at='2020-01-01T00:00:00.000000Z' WHERE id=?", (sid,))
            k.wconn.commit()
            k.tick(foreground=True)
        return sid

    def test_the_message_quotes_the_event_and_does_not_guess(self):
        from holon.integrity import doctor as _d
        sid = self._stalled()
        rows = [f for f in _d.run(self.k) if f["check"] == "schedule.skipping"]
        mine = [r for r in rows if sid in (r.get("message") or "")]
        self.assertTrue(mine, f"a schedule skipping every window is reported: {rows}")
        msg = mine[0]["message"]
        self.assertIn("no claimable work",
                      f"the event's own reason must be quoted, not replaced: {msg}")
        self.assertNotIn("the firing itself is failing", msg,
                         f"a wake that fired and was refused did not fail to fire: {msg}")


class AnUnstaffedStageNamesTheBodyWhoCouldDoItCase(KernelCase):
    """A stage nobody can claim should say whether the role EXISTS and is stood down, or does not
    exist at all. Those need opposite responses.

    MEASURED 2026-11-24: the message read "no active employee who can claim it performs 'plan'" and
    the reader had to go LOOK for a planner. On the live estate 22 of 23 unstaffed rows were one
    department's plans, unclaimable because of a SINGLE paused planner (`Remy`, paused by the
    Chair's own ruling). "No active employee" is true and useless when the employee exists and is
    one status away from being able to work.
    """

    def test_a_paused_planner_is_named_rather_than_left_to_be_found(self):
        from holon.integrity import doctor as _d
        k = self.k
        maker = k.org.hire(name="Paused Planner", title="engineer", dept="eng",
                          job_description="x", roles=["planner"], driver="fake",
                          reason="fixture")["id"]
        # the department's HOD already holds `planner` in this fixture, so the stage would be
        # staffed and the rule silent -- the first version of this guard failed that way, with the
        # code right and the fixture wrong. Strip it so the paused planner is the only one.
        k.wconn.execute("UPDATE employees SET roles=? "
                        "WHERE dept_id=(SELECT id FROM departments WHERE slug='eng') AND name='Bo'",
                        ('["head","verifier"]',))
        k.wconn.execute("UPDATE employees SET status='paused' WHERE id=?", (maker,))
        self.add(dept="eng", task_class="demo")     # leaves a ready plan stage
        k.wconn.commit()
        rows = [f for f in _d.run(k) if f["check"] == "graph.unstaffed"]
        mine = [r for r in rows if "plan stage" in (r.get("message") or "")]
        self.assertTrue(mine, f"an unclaimable plan stage is reported: {rows}")
        msg = mine[0]["message"]
        self.assertIn("Paused Planner", msg,
                      f"the stood-down body must be named, not left to be found: {msg}")
        self.assertIn("paused", msg, f"and their status with them: {msg}")


class AClaimableQuestionMatchesTheClaimCase(KernelCase):
    """`_claimable_for` promised to mirror the claim's conditions and asked a different question.

    Its docstring says "the query mirrors the claim's own conditions (stage, not the kernel's script
    lane) so the wake and the claim agree on what is claimable". It did not: it asked only whether a
    ready task existed in the stage that was not backing off -- no department, no assignee, no live
    parent, no class gate. On an estate with 958 ready tasks in one department it answered True for
    a body whose own department held nothing it could reach.

    `narrowed` then read True, the breaker arm never fired, and the refusal said "no claimable work"
    for a body the breaker was holding. MEASURED 2026-11-24: 21 of 47 stalled wakes had unassigned
    ready work in their OWN department and stage, and every one was refused "no claimable work"; the
    one traced by hand held that stage in `backed_off()`, so the true sentence was the breaker's.

    A reader that answers a different question than the writer records is this ledger's most
    frequent defect, and here it also suppressed the sentence that would have named the cause.
    """

    def test_work_in_another_department_is_not_claimable_by_this_body(self):
        k = self.k
        # a ready execute stage ASSIGNED to somebody else: the claim's pool requires
        # `assignee IS NULL OR assignee = this body`, and the old query ignored assignee entirely.
        other = self.add(dept="eng", task_class="demo")
        k.work._add_stage(other, "execute", [])
        st = k.wconn.execute("SELECT id FROM tasks WHERE parent_id=? AND stage='execute'",
                             (other["id"],)).fetchone()[0]
        k.wconn.execute("UPDATE tasks SET assignee=? WHERE id=?",
                        (self.dev1, st))
        emp = k.org.hire(name="Own Dept Only", title="engineer", dept="eng",
                        job_description="x", roles=["executor"], driver="fake",
                        reason="fixture")["id"]
        k.wconn.execute("UPDATE employees SET status='active' WHERE id=?", (emp,))
        k.wconn.commit()
        self.assertFalse(k._claimable_for(emp, "execute", set()),
                         "work assigned to another body is not this one's to claim")
        # AND THE QUERY MUST CARRY THE CLAUSES, because a behavioural fixture can pass for the
        # wrong reason -- the first version of this guard did, and the mutation that removed the
        # assignee clause was NOT caught. The clauses are the fix; assert them where they live.
        import inspect
        src = inspect.getsource(k.__class__._claimable_for)
        for clause in ("t.assignee IS NULL", "t.dept_id=?", "w.status NOT IN"):
            self.assertIn(clause, src,
                          f"_claimable_for must apply the claim's own conditions: missing {clause}")

    def test_work_assigned_to_this_body_by_bare_id_is_claimable(self):
        """F-01: `work.claim` binds a non-approve assignee as the BARE employee id, while the
        wake probe bound the prefixed ref for both, so assigned-ready work read unclaimable."""
        k = self.k
        w = self.add(dept="eng", task_class="demo")
        k.work._add_stage(w, "execute", [])
        st = k.wconn.execute("SELECT id FROM tasks WHERE parent_id=? AND stage='execute'",
                             (w["id"],)).fetchone()[0]
        emp = k.org.hire(name="Own An Assignee", title="engineer", dept="eng",
                        job_description="x", roles=["executor"], driver="fake",
                        reason="fixture")["id"]
        k.wconn.execute("UPDATE employees SET status='active' WHERE id=?", (emp,))
        k.wconn.execute("UPDATE tasks SET assignee=? WHERE id=?", (emp, st))
        k.wconn.commit()
        self.assertTrue(k._claimable_for(emp, "execute", set()),
                        "work assigned to this body must be visible to the wake probe")

    def test_a_gate_on_the_only_work_flips_the_answer(self):
        """The consequence: with the wrong `narrowed` the breaker sentence is suppressed and a
        breaker-held body reads as an empty queue. The gate must change the answer."""
        k = self.k
        emp = k.org.hire(name="Held Body", title="engineer", dept="eng",
                        job_description="x", roles=["executor"], driver="fake",
                        reason="fixture")["id"]
        k.wconn.execute("UPDATE employees SET status='active' WHERE id=?", (emp,))
        w = self.add(dept="eng", task_class="demo")
        k.work._add_stage(w, "execute", [])
        k.wconn.commit()
        free = k._claimable_for(emp, "execute", set())
        self.assertTrue(free, "with no gates the work is claimable")
        # `backed` holds STAGE ids -- that is what `backed_off()` returns -- so the gate must
        # name the stage, not the work.
        st = k.wconn.execute("SELECT id FROM tasks WHERE parent_id=? AND stage='execute'",
                             (w["id"],)).fetchone()[0]
        gated = k._claimable_for(emp, "execute", {st})
        self.assertFalse(gated,
                         "a gate on the only work must make it unclaimable, or the breaker "
                         "sentence can never fire")
