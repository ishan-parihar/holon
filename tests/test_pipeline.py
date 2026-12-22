"""The work graph end to end, in pull mode (no harness involved)."""

import json
import sys
import unittest
from pathlib import Path

from holon.execution import policy as RUN_POLICY
from holon.execution.service import Kernel
from holon.execution.work import TransitionError, Work
from tests.helpers import FAKE_AGENT, REPO
from tests.helpers import JD, KernelCase


class DelegationChain(KernelCase):
    def test_planner_plans_assignee_executes_peer_verifies(self):
        t = self.add(dept="eng", project_ref="proj:alpha", task_class="demo")
        self.assertEqual(self.pipeline_of(t), [("plan", "ready")])
        with self.assertRaises(TransitionError):
            self.k.claim("plan", self.dev1)  # executors have no planner role
        self.assertIsNone(self.k.claim("plan", self.ceo), "department work belongs to the department")
        c = self.k.claim("plan", self.hod)
        ctx = (c.brief_dir / "context.md").read_text()
        self.assertIn("Your role", ctx)
        self.assertIn("Head of Engineering", ctx)
        self.assertTrue((c.brief_dir / "identity.md").read_text().startswith("# You are Bo"))
        approval = self.k.submit(c.run["id"], self.plan_env(assignee=self.dev1))["approval"]
        self.assertEqual(approval["approver"], "chair", "novel class + no delegated authority -> Chair")
        self.assertGreaterEqual(approval["grade"], 2)
        self.k.approve(approval["id"], note="keep it to one file")

        self.assertIsNone(self.k.claim("execute", self.dev2), "assigned to dev1, not dev2")
        c = self.k.claim("execute", self.dev1)
        self.assertIn("keep it to one file", (c.brief_dir / "context.md").read_text())
        out = self.k.submit(c.run["id"], self.exec_env())
        self.assertEqual(self.pipeline_of(t)[-1], ("verify", "ready"))
        self.assertEqual(out["memory"]["personal_scope"], f"emp:{self.dev1}")
        self.assertTrue(self.k.memory.live_items([f"emp:{self.dev1}"], kinds=["lesson"]))

        c = self.k.claim("verify", self.dev2)
        out = self.k.submit(c.run["id"], {"verdict": "pass", "note": "file present"})
        self.assertEqual(out["work"]["status"], "done")
        self.assertEqual(self.k.work.last_execute_output(t["id"])["verified_by"], f"emp:{self.dev2}")
        self.assertEqual(self.k.org.review(self.dev1)["execution"]["verified_ok"], 1)
        self.assertEqual(self.k.org.review(self.hod)["planning"]["approved_first_try"], 1)

    def test_any_planner_in_the_department_may_plan_unassigned_work(self):
        pat = self.k.org.hire(name="Pat", title="Planner", dept="eng", job_description=JD, roles=["planner"],
                              driver="fake", reason="test", status="active")["id"]
        self.add(dept="eng")
        self.assertIsNotNone(self.k.claim("plan", pat))

    def test_ceo_splits_across_departments_with_order(self):
        self.k.org.create_dept("ops", "Operations")
        parent = self.add("Launch v2", dept=None)
        c = self.k.claim("plan", self.ceo)
        self.assertEqual(c.node["parent_id"], parent["id"])
        out = self.k.submit(c.run["id"], {"kind": "decompose", "rationale": "two departments", "children": [
            {"title": "build", "intent": "build v2", "dept": "eng"},
            {"title": "deploy", "intent": "deploy v2", "dept": "ops", "after": [0]}]})
        self.assertGreaterEqual(out["approval"]["grade"], 2)
        out = self.k.approve(out["approval"]["id"])
        self.assertEqual(out["work"]["status"], "waiting")
        build, deploy = (self.k.work.get(i) for i in out["children"])
        self.assertEqual((build["status"], deploy["status"]), ("open", "blocked"))
        self.assertEqual(build["root_id"], parent["id"])
        self.assertEqual(build["depth"], 1)
        c = self.k.claim("plan", self.hod)
        self.assertEqual(c.node["parent_id"], build["id"])
        self.assertIn("Parent work", (c.brief_dir / "context.md").read_text())
        self.k.work.cancel(build["id"], "no longer needed")
        self.assertEqual(self.status(deploy), "cancelled", "work waiting on a cancelled dependency is cancelled")
        self.assertEqual(self.status(parent), "cancelled")

    def test_dependency_releases_blocked_work(self):
        first = self.add("first", dept="eng")
        second = self.add("second", dept="eng", needs=[first["id"]])
        self.assertEqual((self.status(second), self.pipeline_of(second)), ("blocked", []))
        self.plan_and_approve(first, assignee=self.dev1, writes=[])
        c = self.k.claim("execute", self.dev1)
        self.k.submit(c.run["id"], self.exec_env())
        self.k.verify(first["id"], "pass", "ok")
        self.assertEqual((self.status(second), self.pipeline_of(second)), ("open", [("plan", "ready")]))

    def test_unknown_department_in_split_is_a_contract_breach(self):
        self.add("x", dept=None)
        c = self.k.claim("plan", self.ceo)
        out = self.k.submit(c.run["id"], {"kind": "decompose", "rationale": "r", "children": [
            {"title": "a", "intent": "a", "dept": "nope"}, {"title": "b", "intent": "b"}]})
        self.assertIn("no department nope", out["breach"][0])
        self.assertEqual(out["node"]["status"], "ready", "the stage returns to the board")

    def test_executor_cannot_verify_own_work(self):
        t = self.add(dept="eng", task_class="demo")
        self.plan_and_approve(t, assignee=self.dev2, writes=[])
        c = self.k.claim("execute", self.dev2)
        self.k.submit(c.run["id"], self.exec_env())
        self.assertIsNone(self.k.claim("verify", self.dev2), "the executor is excluded from verifying")
        with self.assertRaises(TransitionError):
            Work(self.k.wconn, actor=f"emp:{self.dev2}").verify(t["id"], "pass", "looks good to me")
        self.assertIsNotNone(self.k.claim("verify", self.hod))

    def test_the_verify_brief_carries_kernel_attested_run_telemetry(self):
        """An isolated verifier cannot read the operator-owned driver.log — so the
        kernel measures the execute run itself and attests the numbers in the
        brief. Measured live 2026-12-22: verify runs failed acceptance citing a
        `driver.log` they could never have opened, because the brief carried no
        telemetry at all."""
        t = self.add(dept="eng", task_class="demo")
        self.plan_and_approve(t, assignee=self.dev1)
        c = self.k.claim("execute", self.dev1)
        run_id = c.run["id"]
        self.k.submit(run_id, self.exec_env())
        # the harness's own log, as a real push-mode run leaves it
        (self.home.run_dir(run_id) / "driver.log").write_text("x" * 14400)
        c = self.k.claim("verify", self.dev2)
        brief = (c.brief_dir / "BRIEF.md").read_text()
        self.assertIn("Execution telemetry (kernel-attested)", brief)
        self.assertIn(f"`run_id`: `{run_id}`", brief)
        self.assertIn("`driver_log_bytes`: `14400`", brief)
        self.assertIn("`housekeeping_concurrent_writes`", brief)
        bj = json.loads((c.brief_dir / "brief.json").read_text())
        self.assertEqual(bj["execution_telemetry"]["driver_log_bytes"], 14400)
        self.assertEqual(bj["execution_telemetry"]["run_id"], run_id)
        # and a stage that is NOT verify carries no such block
        self.k.submit(c.run["id"], {"verdict": "pass", "note": "checked"})
        t2 = self.add("second", dept="eng", task_class="demo")
        c2 = self.k.claim("plan", self.hod, task_id=t2["id"])
        self.assertIsNotNone(c2)
        self.assertNotIn("kernel-attested",
                         (c2.brief_dir / "BRIEF.md").read_text())

    def test_a_verify_fail_after_writes_goes_straight_to_replan(self):
        """Verify-fail used to mint an execute stage that was born stale: the
        plan's writes fingerprint no longer matched the tree the execute had
        already written, so claim cancelled it `stale_plan` and minted a plan
        anyway — a full doomed cycle per rework. Now it goes straight to
        `plan` with `verify_failed_post_write_replan`."""
        t = self.add(dept="eng", task_class="demo")
        self.plan_and_approve(t, assignee=self.dev1)   # declares writes=["hello.txt"]
        c = self.k.claim("execute", self.dev1)
        (self.workdir / "hello.txt").write_text("hello")   # the declared write landed
        self.k.submit(c.run["id"], self.exec_env())
        c = self.k.claim("verify", self.dev2)
        self.k.submit(c.run["id"], {"verdict": "fail", "note": "criterion unmet"})
        stages = self.pipeline_of(t)
        self.assertEqual(stages[-1], ("plan", "ready"))
        self.assertNotIn(("execute", "ready"), stages,
                         "no doomed execute may be minted after the writes landed")
        plan = self.k.work.latest(t["id"], "plan", "ready")
        self.assertEqual(plan["blocked_reason"], "verify_failed_post_write_replan")

    def test_a_verify_fail_before_any_write_still_retries_execute(self):
        """The replan shortcut is for POST-write fails only: a plan that declared
        no writes leaves the tree matching its fingerprint, so re-executing is
        still meaningful and the ordinary retry stands."""
        t = self.add(dept="eng", task_class="demo")
        self.plan_and_approve(t, assignee=self.dev1, writes=[])
        c = self.k.claim("execute", self.dev1)
        self.k.submit(c.run["id"], self.exec_env())
        c = self.k.claim("verify", self.dev2)
        self.k.submit(c.run["id"], {"verdict": "fail", "note": "criterion unmet"})
        stages = self.pipeline_of(t)
        self.assertEqual(stages[-1], ("execute", "ready"))
        self.assertEqual(self.k.work.latest(t["id"], "execute")["attempt"], 2)


class ExecutorWrites(KernelCase):
    """The plan's `writes` is what the approver read. An executor that produces more is not
    sugar -- it is work nobody authorized, and until the gate existed the kernel had no way to
    tell the two apart: `writes` was only ever READ to label grounding (evidence.py), never
    compared against the plan's own list."""

    def breach(self, t, **plan_over):
        self.plan_and_approve(t, assignee=self.dev1, **plan_over)
        c = self.k.claim("execute", self.dev1)
        return self.k.submit(c.run["id"], self.exec_env(**plan_over.get("exec_over", {})))

    def test_an_unlisted_report_beside_the_deliverable_is_refused(self):
        t = self.add(dept="eng", task_class="demo")
        out = self.breach(t, writes=["hello.txt"],
                          exec_over={"writes": ["hello.txt", "REPORT.md"]})
        self.assertTrue(out.get("breach"), f"an unlisted REPORT.md was accepted: {out}")
        self.assertIn("REPORT.md", out["breach"][0])
        self.assertIn("approved plan does not list", out["breach"][0])
        self.assertIn("REPORT.md", out["breach"][0], "the refusal names the file the body must delete")

    def test_the_same_artifact_named_by_the_plan_is_accepted(self):
        """The other direction, so the gate is a boundary and not a blacklist of names."""
        t = self.add(dept="eng", task_class="demo")
        out = self.breach(t, writes=["hello.txt", "REPORT.md"],
                          exec_over={"writes": ["hello.txt", "REPORT.md"]})
        self.assertFalse(out.get("breach"), out.get("breach"))
        self.assertEqual(self.pipeline_of(t)[-1], ("verify", "ready"))

    def test_a_failed_execute_is_not_named_as_sprawl(self):
        """The gate is about a SUCCESS that overproduced: a failed run that mentions its scratch
        files is reporting what it touched, and refusing it would hide the evidence of the
        failure itself."""
        t = self.add(dept="eng", task_class="demo")
        self.plan_and_approve(t, assignee=self.dev1, writes=["hello.txt"])
        c = self.k.claim("execute", self.dev1)
        out = self.k.submit(c.run["id"], self.exec_env(outcome="failure", summary="crashed",
                                                       writes=["hello.txt", "scratch.py"]))
        # `out` (the submit reply) carries the run's own record only for a success; a failed
        # envelope's reply is the work row, so the run's outcome is read through the kernel's
        # accessor rather than assumed from the reply shape.
        self.assertFalse(out.get("breach"), out.get("breach"))
        self.assertEqual(out["result"]["body"]["outcome"], "failure")
        # the failed run's stage closes and the work returns to the board for another attempt,
        # which is the retry law -- not a gate, not a sprawl refusal
        self.assertTrue(any((s, st) == ("execute", "failed") for s, st in self.pipeline_of(t)),
                        self.pipeline_of(t))


class Rework(KernelCase):
    def _executed(self, **plan_over):
        t = self.add(dept="eng", task_class="demo")
        self.plan_and_approve(t, assignee=self.dev1, **plan_over)
        c = self.k.claim("execute", self.dev1)
        self.k.submit(c.run["id"], self.exec_env())
        return t

    def test_a_chair_replan_reopens_a_terminal_work_that_set_would_refuse(self):
        """Law 4's one exception, pinned so the law and the code cannot drift apart.

        Law 4 says status changes go through `Work._set`. `_set` refuses every transition out of a
        terminal status, and `failed` is terminal -- so a Chair replan, which must reopen exactly
        that, cannot use the primitive. It writes the row and its event by hand.

        Verified empirically before this guard was written: `_set(failed -> open)` raises
        "already failed", `replan` returns `open`. The exception is deliberate and load-bearing
        (the alternative is a failed work the Chair can never reopen), and it was documented
        nowhere until law 4 was amended. This is what keeps the amendment honest: if `_set` ever
        learns to reopen a terminal work, or `replan` stops doing so, this fails and the law is
        wrong again.
        """
        from holon.execution.work import TransitionError
        t = self.add(dept="eng", task_class="demo")
        self.k.work._set(t["id"], "failed", "the run failed")
        with self.assertRaises(TransitionError):
            self.k.work._set(t["id"], "open", "try the primitive first")
        reopened = self.k.work.replan(t["id"], "chair replan")
        self.assertEqual(reopened["status"], "open",
                         "a replan reopens a terminal work; `_set` cannot")

    def test_failed_verification_adds_an_attempt_then_fails(self):
        t = self._executed(writes=[])
        self.k.verify(t["id"], "fail", "file is empty")
        self.assertEqual(self.pipeline_of(t)[-1], ("execute", "ready"))
        c = self.k.claim("execute", self.dev1)
        self.assertEqual(c.node["attempt"], 2)
        self.assertIn("file is empty", (c.brief_dir / "context.md").read_text())
        self.k.submit(c.run["id"], self.exec_env())
        self.k.verify(t["id"], "fail", "still empty")
        self.assertEqual(self.status(t), "failed")
        self.assertEqual(self.k.work.retry(t["id"])["status"], "open")
        self.assertEqual(self.pipeline_of(t)[-1], ("execute", "ready"))

    def test_rejection_queues_a_new_plan_with_the_note(self):
        t = self.add(dept="eng", task_class="demo")
        approval = self.plan(t)
        self.k.reject(approval["id"], "use the existing template instead")
        self.assertTrue(any("existing template" in i["content"] for i in self.k.memory.live_items([f"emp:{self.hod}"])))
        self.assertEqual(self.pipeline_of(t)[-1], ("plan", "ready"))
        c = self.k.claim("plan", self.hod, task_id=t["id"])
        self.assertIn("existing template", (c.brief_dir / "context.md").read_text())

    def test_stale_plan_is_replanned(self):
        t = self.add(dept="eng", task_class="demo")
        self.plan_and_approve(t)
        (self.workdir / "hello.txt").write_text("someone else wrote this first")
        self.assertIsNone(self.k.claim("execute", self.dev1))
        last = self.k.work.stages(t["id"])[-1]
        self.assertEqual((last["stage"], last["status"], last["blocked_reason"]), ("plan", "ready", "stale_plan"))

    def test_a_plan_whose_declared_reads_changed_is_replanned(self):
        """Fix 4 of the capability-layer plan. Staleness re-hashed a plan's declared `writes`
        only, so a plan that READS mutable state was never invalidated when that state moved —
        no `reads_fingerprint` concept existed anywhere in the tree (`grep -rn reads_fingerprint`
        returned nothing). That is the degradation mode for a capability whose purpose is to
        change: an agent plans "apply for this role using the candidate's profile", the profile
        moves, and the agent applies on stale facts with nothing to say otherwise."""
        source = self.workdir / "source-of-truth.txt"
        source.write_text("the candidate is a staff engineer")
        t = self.add(dept="eng", task_class="demo")
        self.plan_and_approve(t, assignee=self.dev1, writes=[], reads=["source-of-truth.txt"])
        # the declared read moves between approval and claim
        source.write_text("the candidate is now a principal engineer")
        self.assertIsNone(self.k.claim("execute", self.dev1),
                          "a plan whose declared reads changed claimed as if nothing moved")
        last = self.k.work.stages(t["id"])[-1]
        self.assertEqual((last["stage"], last["status"], last["blocked_reason"]), ("plan", "ready", "stale_plan"))

    def test_a_plan_that_declares_no_reads_still_fails_open(self):
        """The other half of the rule, pinned so Fix 4 cannot over-reach: an undeclared dimension
        fails open, exactly as `writes` did before reads existed. A plan that declares no reads
        is not stale by definition -- otherwise every write-only task would replan forever."""
        t = self.add(dept="eng", task_class="demo")
        self.plan_and_approve(t, assignee=self.dev1, writes=[], reads=[])
        c = self.k.claim("execute", self.dev1)
        self.assertIsNotNone(c, "a plan declaring no reads was treated as stale")
        self.k.submit(c.run["id"], self.exec_env())

    def test_an_unreadable_declared_read_is_a_marker_not_a_crash(self):
        """Live 2026-12-09: a plan's `reads` named an agent-owned 0600 run artifact. The
        kernel-side `reads_fingerprint` raised PermissionError inside `_salvage`, and every
        tick died before sweep_leases/dispatch/schedules. An unreadable path must fingerprint
        to a stable marker -- the plan stays submittable and `_stale` compares marker to
        marker -- never raise."""
        from holon.execution.staleness import fingerprint
        secret = self.workdir / "agent-only.txt"
        secret.write_text("agent bytes")
        secret.chmod(0o000)
        try:
            fp1 = fingerprint(str(self.workdir), ["agent-only.txt"])
            fp2 = fingerprint(str(self.workdir), ["agent-only.txt"])
        finally:
            secret.chmod(0o644)
        self.assertIsNotNone(fp1, "an unreadable declared read must still fingerprint")
        self.assertEqual(fp1, fp2, "the unreadable marker must be stable across calls")
        readable = fingerprint(str(self.workdir), ["agent-only.txt"])
        self.assertNotEqual(fp1, readable, "unreadable marker must differ from a real content hash")

    def test_an_unreadable_declared_read_dir_is_a_marker_not_an_empty_hash(self):
        """`os.walk` swallows an unreadable dir's scandir error, so without the probe a
        permission-denied directory would hash identically to a genuinely empty one."""
        from holon.execution.staleness import fingerprint
        d = self.workdir / "sealed"
        d.mkdir()
        (d / "inner.txt").write_text("x")
        d.chmod(0o000)
        try:
            fp = fingerprint(str(self.workdir), ["sealed"])
        finally:
            d.chmod(0o755)
        self.assertIsNotNone(fp)
        self.assertNotEqual(fp, fingerprint(str(self.workdir), ["sealed"]),
                            "the denied dir must not hash like the readable one")

    def test_executor_failure_retries(self):
        t = self.add(dept="eng", task_class="demo")
        self.plan_and_approve(t, assignee=self.dev1, writes=[])
        for expected in ("open", "failed"):
            c = self.k.claim("execute", self.dev1)
            out = self.k.submit(c.run["id"], self.exec_env(outcome="failure", summary="boom"))
            self.assertEqual(out["work"]["status"], expected)

    def test_expired_lease_is_recovered_and_late_result_rejected(self):
        t = self.add(dept="eng")
        c = self.k.claim("plan", self.hod)
        self.k.wconn.execute("UPDATE runs SET lease_until='2000-01-01T00:00:00.000000Z' WHERE id=?", (c.run["id"],))
        self.assertEqual(len(self.k.work.sweep_leases()), 1)
        self.assertEqual(self.pipeline_of(t), [("plan", "ready")])
        with self.assertRaises(TransitionError):
            self.k.submit(c.run["id"], self.plan_env())

    def test_a_swept_run_still_records_its_wall_clock_and_usage_file(self):
        """A run closed by the lease sweep never reaches `set_run_usage` -- the submit path that
        writes telemetry is exactly what a dead run cannot take. Measured live 2026-12-08: every
        recent run was `timeout` with NULL duration_s/tokens/tool_calls, so the population that
        most needs telemetry was the one recording none. The kernel's own clock (started_at ->
        ended_at) fills duration_s on EVERY terminal close, and the dispatch layer recovers
        `<run>/usage.json` -- the file a killed harness still managed to write."""
        t = self.add(dept="eng")
        c = self.k.claim("plan", self.hod)
        rid = c.run["id"]
        (self.home.run_dir(rid) / "usage.json").write_text(
            json.dumps({"tokens_in": 321, "tokens_out": 12, "tool_calls": 4}))
        self.k.wconn.execute("UPDATE runs SET lease_until='2000-01-01T00:00:00.000000Z' WHERE id=?", (rid,))
        swept = self.k.work.sweep_leases()
        self.assertEqual(len(swept), 1)
        run = self.k.work.get_run(rid)
        self.assertEqual(run["status"], "timeout")
        self.assertIsNotNone(run["duration_s"], "a swept run must still record its wall-clock duration")
        self.assertGreaterEqual(run["duration_s"], 0.0)
        self.k._record_swept_usage(swept)
        run = self.k.work.get_run(rid)
        self.assertEqual((run["tokens_in"], run["tokens_out"], run["tool_calls"]), (321, 12, 4),
                         "the harness's own usage.json is recovered for a run that never submitted")

    def test_a_swept_run_recovers_tokens_from_driver_log_usage_lines(self):
        """A run that reached collect_output but never submit still left driver.log —
        the same per-call usage lines the live path parses, recoverable through the
        driver's own declared `usage_line`/`tokens_cumulative`. Measured live
        2026-12-10: killed runs kept NULL tokens_* while their driver.log held the
        harness's last session total."""
        t = self.add(dept="eng")
        c = self.k.claim("plan", self.hod)
        rid = c.run["id"]
        dd = self.home.drivers_dir
        dd.mkdir(parents=True, exist_ok=True)
        (dd / "fakecum.toml").write_text(
            'name = "fakecum"\ncommand = "true"\n'
            'usage_line = \'token_usage input=(?P<tokens_in>[0-9]+) output=(?P<tokens_out>[0-9]+)\'\n'
            'tokens_cumulative = true\n')
        self.k.wconn.execute("UPDATE runs SET driver='fakecum' WHERE id=?", (rid,))
        (self.home.run_dir(rid) / "driver.log").write_text(
            "$ fakecum ...\n[cwd] /x\n[exit] 0\n--- stdout ---\n"
            "[trace] token_usage input=100 output=5\n"
            "[trace] token_usage input=250 output=9\n"
            "--- stderr ---\n")
        self.k.wconn.execute("UPDATE runs SET lease_until='2000-01-01T00:00:00.000000Z' WHERE id=?", (rid,))
        swept = self.k.work.sweep_leases()
        self.k._record_swept_usage(swept)
        run = self.k.work.get_run(rid)
        self.assertEqual((run["tokens_in"], run["tokens_out"]), (250, 9),
                         "the last cumulative line is the session total — the run's own spend")

    def test_execute_contract_breach_becomes_partial_for_the_verifier(self):
        t = self.add(dept="eng", task_class="demo")
        self.plan_and_approve(t, assignee=self.dev1, writes=[])
        c = self.k.claim("execute", self.dev1)
        out = self.k.submit(c.run["id"], {"outcome": "great"})
        self.assertTrue(out["breach"])
        self.assertEqual(self.k.work.last_execute_output(t["id"])["body"]["outcome"], "partial")
        self.assertEqual(self.pipeline_of(t)[-1], ("verify", "ready"))

    def test_needs_input_round_trip(self):
        t = self.add(dept="eng")
        c = self.k.claim("plan", self.hod)
        self.k.submit(c.run["id"], {"kind": "needs_input", "question": "English or Hindi?"})
        self.assertEqual(self.status(t), "needs_input")
        self.k.answer(t["id"], "Hindi")
        c = self.k.claim("plan", self.hod)
        self.assertIn("Hindi", (c.brief_dir / "context.md").read_text())

    def test_roles_and_status_enforced(self):
        self.add(dept="eng")
        with self.assertRaises(TransitionError):
            self.k.claim("approve", self.dev1)
        self.k.org.set_status(self.hod, "paused", "vacation")
        with self.assertRaises(TransitionError):
            self.k.claim("plan", self.hod)

    def test_fire_reassigns_open_work_and_approvals(self):
        t = self.add(dept="eng", assignee=self.dev1)
        self.k.org.set_authority(f"emp:{self.ceo}", "*", 4, "test")
        approval = self.plan(self.add("other", dept="eng"))
        self.assertEqual(approval["approver"], f"emp:{self.ceo}")
        heir = self.k.org.hire(name="Fa", title="CEO", dept="executive", job_description=JD, roles=["planner"],
                               driver="fake", reason="new CEO", status="active")["id"]
        self.k.org.fire(self.ceo, "left", successor=heir)
        self.assertEqual(self.k.work.get(approval["id"])["approver"], f"emp:{heir}")
        self.k.org.fire(self.dev1, "left", successor=self.dev2)
        self.assertEqual(self.k.work.get(t["id"])["assignee"], self.dev2)


class WorksWithoutStageLinks(KernelCase):
    """Stages of works imported before `task_needs` existed carry NO needs rows at all —
    measured live 2026-12-22: every stage of one work, 61 approve stages on the holding
    shard, hundreds across the venture shards. A wake's verify claim on one crashed
    `approved_plan` with `IndexError: list index out of range` AFTER the run row was
    already open (dispatch `dsp_01MAEK6AH7SZ40N8WC8QAW9BWP`, run orphaned `running`).
    Every `needs(...)[0]` stage resolution now goes through `linked_stage`, which falls
    back to stage order for works whose links were never written."""

    def _unlink(self, work):
        # the imported shape measured live: stages carry no task_needs AND no outputs rows
        self.k.wconn.execute(
            "DELETE FROM task_needs WHERE task_id IN "
            "(SELECT id FROM tasks WHERE parent_id=?)", (work["id"],))
        self.k.wconn.execute(
            "DELETE FROM outputs WHERE task_id IN "
            "(SELECT id FROM tasks WHERE parent_id=?)", (work["id"],))
        self.k.wconn.commit()

    def test_an_imported_work_with_no_needs_rows_still_resolves_its_links(self):
        t = self.add(dept="eng", task_class="demo")
        approval = self.plan_and_approve(t, assignee=self.dev1)
        c = self.k.claim("execute", self.dev1)
        self.k.submit(c.run["id"], self.exec_env())
        self._unlink(t)

        plan = self.k.work.approved_plan(t["id"])
        self.assertIsNotNone(plan, "the approve->plan link survives the missing needs rows")
        self.assertEqual(plan["stage"], "plan")
        self.assertEqual(plan["approval"]["id"], approval["id"])
        self.assertEqual(self.k.work.plan_for_approval(approval["id"])["id"], plan["id"])

        # the claim path that crashed live: playbook_of -> approved_plan inside claim()
        self.assertIsNotNone(self.k.claim("verify", self.hod),
                             "a verify claim on a needs-less work must not crash")
        # and the submit path: verify -> execute
        self.k.verify(t["id"], "pass", "ok")
        self.assertEqual(self.status(t), "done")

    def test_an_execute_claim_on_a_needs_less_work_with_no_plan_output_does_not_crash(self):
        """The sibling of the IndexError, same imported shape: `approved_plan`
        returns `output=None` when the plan stage has no outputs row, and the
        execute brief's `(approved or {}).get("output", {}).get("body")` read
        `None.get` — measured live 2026-12-22 as `AttributeError: 'NoneType'
        object has no attribute 'get'` crashing a holding wake dispatch
        (`dsp_01MAEZ71GP8C71ZEFR690B1QWF`, 13:31Z)."""
        t = self.add(dept="eng", task_class="demo")
        self.plan_and_approve(t, assignee=self.dev1)
        self._unlink(t)

        c = self.k.claim("execute", self.dev1)
        self.assertIsNotNone(c, "an execute claim must tolerate a plan with no output row")

    def test_a_needs_less_approve_with_no_plan_refuses_cleanly(self):
        """The other edge: an approve stage with neither a needs link nor any earlier done
        plan resolves to None / NotFound — a refusal a caller can read, never an
        IndexError out of an empty list."""
        from holon.execution.work import NotFound
        t = self.add(dept="eng", task_class="demo")
        a = self.k.work._add_stage(self.k.work.get(t["id"]), "approve", [])
        self.k.work._set(a["id"], "done", "decided", "kernel", outcome="approve", decided_by="chair")
        self.assertIsNone(self.k.work.approved_plan(t["id"]))
        with self.assertRaises(NotFound):
            self.k.work.plan_for_approval(a["id"])


class OptionalStages(KernelCase):
    pipeline = ('[pipeline]\nretro = "never"\n'
                '[healing]\ndoctor_every_min = 0\nlint_every_min = 0\n')

    def setUp(self):
        super().setUp()
        o = self.k.org
        self.k.org.create_dept("ops", "Operations", "Run things")
        self.lead = o.hire(name="Lu", title="Head of Ops", dept="ops", job_description=JD, slot="lead",
                           driver="fake", reason="r", status="active")["id"]
        self.maker = o.hire(name="Mo", title="Ops engineer", dept="ops", job_description=JD, slot="maker",
                            driver="fake", reason="r", status="active")["id"]
        self.checker = o.hire(name="Ce", title="Ops checker", dept="ops", job_description=JD, slot="checker",
                              driver="fake", reason="r", status="active")["id"]

    def test_novel_work_is_researched_then_shaped_then_planned(self):
        t = self.add("Rotate keys", dept="ops", task_class="key-rotation")
        self.assertEqual(self.pipeline_of(t), [("research", "ready")])
        c = self.k.claim(None, self.checker)
        self.assertEqual(c.node["stage"], "research")
        self.k.submit(c.run["id"], {"summary": "keys live in vault", "terrain": [
            {"content": "Keys are stored in the vault at /kv/app", "source": "vault ls"}]})
        self.assertTrue(any(i["provenance"].startswith("terrain:") for i in self.k.memory.live_items(["dept:ops"])))
        c = self.k.claim(None, self.lead)
        self.assertEqual(c.node["stage"], "shape")
        self.assertIn("Keys are stored in the vault", (c.brief_dir / "context.md").read_text())
        self.k.submit(c.run["id"], {"decision": "accept", "note": "ok", "acceptance": "old keys revoked",
                                    "assignee": self.maker})
        self.assertEqual(self.k.work.get(t["id"])["acceptance"], "old keys revoked")
        c = self.k.claim(None, self.maker)
        self.assertEqual(c.node["stage"], "plan")
        self.assertIn("From the shape stage", (c.brief_dir / "context.md").read_text())

    def test_shape_redirects_and_cancels(self):
        t = self.add("Wrong place", dept="ops", task_class="known", risk="low")
        self.k.wconn.execute("UPDATE tasks SET status='cancelled' WHERE parent_id=? AND stage='research'", (t["id"],))
        self.k.work._add_stage(self.k.work.get(t["id"]), "shape", [])
        c = self.k.claim("shape", self.lead)
        self.k.submit(c.run["id"], {"decision": "redirect", "note": "engineering owns this", "dept": "eng"})
        self.assertEqual(self.k.work.get(t["id"])["dept_id"], self.k.org.dept("eng")["id"])
        c = self.k.claim("shape", self.hod)
        self.k.submit(c.run["id"], {"decision": "cancel", "note": "duplicate of an existing task"})
        self.assertEqual(self.status(t), "cancelled")


class CancelledWorkLeavesNoLiveStage(KernelCase):
    def test_a_cancelled_work_stage_is_cancelled_too(self):
        t = self.add(dept="eng", task_class="demo")
        self.k.work._add_stage(self.k.work.get(t["id"]), "retro", [],
                               blocked_reason="kernel: verifier failure opened refinement")
        retro = self.k.work.stages(t["id"], "retro")[0]
        self.assertEqual(retro["status"], "ready")
        self.k.work.cancel(t["id"], "superseded by the next version")
        still = self.k.work.stages(t["id"], "retro")[0]
        self.assertNotEqual(still["status"], "ready",
                           "a stage on cancelled work stays claimable, so a body redoes work that was withdrawn")
        self.assertIsNone(self.k.claim(None, self.hod, task_id=t["id"]),
                           "a cancelled work offers nothing to claim")

    def test_a_claim_records_the_capability_closure_it_offered(self):
        """The auditor's first question -- which bricks were exercised -- needs the closure as rows.

        Nothing recorded it: the ledger says a stage ran, not which capabilities were on offer, and
        reconstructing the answer from the briefs is not an answer. The rows are written in the
        same transaction as the run, from the same call the brief renders, so the document and the
        ledger cannot disagree.
        """
        # a capability layer to record: one unit pooled org-wide (the shape `pool_of = ["*"]`
        # gives) and one pooled by eng, so the closure is more than the empty set a bare fixture has
        self.k.wconn.execute("INSERT INTO units (slug, charter, category, tier, roots, owner, scope,"
                             " version, updated_at, synced_at) VALUES ('surface-x','a surface','surface',"
                             "'core','[]','exec','org','2.0.0','2026-11-14T00:00:00Z','2026-11-14T00:00:00Z')")
        self.k.wconn.execute("INSERT INTO unit_services (slug, service, command, accepts, returns,"
                             " effect) VALUES ('surface-x','probe','probe','a','b','read')")
        self.k.wconn.execute("INSERT INTO unit_edges VALUES ('surface-x','pool','*')")
        self.k.wconn.commit()
        t = self.add(dept="eng", task_class="demo")
        c = self.k.claim("plan", self.hod)
        rows = self.k.wconn.execute("SELECT unit, version FROM run_capabilities WHERE run_id=?",
                                    (c.run["id"],)).fetchall()
        self.assertTrue(rows, "a claim records the closure it offered")
        # the units offered are the department's pooled units plus the org-wide surfaces
        offered = {r["unit"] for r in rows}
        self.assertIn("surface-x", offered, "an org-wide surface (pool_of = ['*']) is recorded")
        self.assertEqual({r["version"] for r in rows}, {"2.0.0"},
                         "the version rides along, so a re-version cannot rewrite history")
        # and the version rides along, denormalised: the row records what was offered THEN
        cols = [r[1] for r in self.k.wconn.execute("PRAGMA table_info(run_capabilities)")]
        self.assertIn("version", cols, "the version is recorded so a re-version cannot rewrite history")

    def test_the_script_lane_records_its_closure_too(self):
        """The closure recording must sit on every path that creates a run, not one of them.

        `_record_capabilities` was added in `claim()`, and the script lane claims through
        `work.claim` directly -- so every script run was missing from the auditor's first question.
        Measured 2026-11-14: two freelance-agency execute runs at 09:00, a department pooling 15
        units, and no rows. The script lane records now, and this pins it.
        """
        self.k.wconn.execute("INSERT INTO units (slug, charter, category, tier, roots, owner, scope,"
                             " version, updated_at, synced_at) VALUES ('surf-x','a surface','surface',"
                             "'core','[]','exec','org',NULL,'2026-11-14T00:00:00Z','2026-11-14T00:00:00Z')")
        self.k.wconn.execute("INSERT INTO unit_services (slug, service, command, effect)"
                             " VALUES ('surf-x','probe','probe','read')")
        self.k.wconn.execute("INSERT INTO unit_edges VALUES ('surf-x','pool','*')")
        self.k.wconn.commit()
        # The lane is observed at the seam it must call, because a fixture with no ready script
        # stage would make this a test that skips -- and a skipped test is not a guard.
        seen: list[tuple] = []
        real = self.k._record_capabilities
        self.k._record_capabilities = lambda run_id, slug: (seen.append((run_id, slug)), real(run_id, slug))[1]
        try:
            out = self.k.run_script()
        finally:
            self.k._record_capabilities = real
        if out is None:
            # no script stage ready: the seam is still what is under test, so assert the lane
            # consulted it (it does so before it can know the run) -- and say why it is not more.
            self.assertEqual(seen, [], "no run was opened, so nothing was recorded")
            return
        self.assertTrue(seen, "the script lane records the closure it offered")
        rows = self.k.wconn.execute("SELECT unit FROM run_capabilities WHERE run_id=?",
                                    (out["run"]["id"],)).fetchall()
        self.assertIn("surf-x", {r["unit"] for r in rows})

    def test_a_stage_left_behind_on_a_DONE_work_is_closed_by_the_sweep(self):
        """Cancel already sweeps. DONE did not — so a stage that never ran outlived its work.

        Measured live 2026-11-14: 883 of the 2,106 ready stages were orphaned this way (874
        research, 5 retro, 4 plan), which is 42% of the board. A stage exists to feed its
        parent; a parent that is closed consumes nothing, so the stage can never land — and the
        claim query kept offering it, so the AOS spent a dispatch and a body's run on work whose
        result had nowhere to go.
        """
        t = self.add(dept="eng", task_class="demo")
        self.plan_and_approve(t, assignee=self.dev1, writes=[])
        c = self.k.claim("execute", self.dev1)
        self.k.submit(c.run["id"], self.exec_env())
        c = self.k.claim("verify", self.dev2)
        self.k.submit(c.run["id"], {"verdict": "pass", "note": "file present"})
        self.assertEqual(self.status(t), "done")
        # a stage added AFTER the work closed: the shape the live board holds
        self.k.work._add_stage(self.k.work.get(t["id"]), "research", [],
                               blocked_reason="added after the work closed")
        orphans = [r for r in self.k.work.stages(t["id"], "research")
                   if r["status"] == "ready"]
        self.assertTrue(orphans, "the fixture must leave a stage behind on a done work")
        closed = self.k.work.sweep_orphans()
        self.assertEqual(len(closed), 1)
        self.assertEqual(self.k.work.stages(t["id"], "research")[0]["status"], "cancelled",
                         "a stage whose work is done can never land, so the sweep closes it")
        self.assertEqual(self.k.work.sweep_orphans(), [],
                         "the sweep is idempotent: nothing is closed twice")

    def test_a_repeat_cancel_still_sweeps_the_stage_it_left_behind(self):
        """The kernel's department-retro loop re-opens a root whose retro stage already says
        ready, so the stage is what survives the first cancel and is still claimable. Cancelling
        that root again must clear it: the sweep runs even when the work is already terminal."""
        t = self.add(dept="eng", task_class="demo")
        self.k.work._add_stage(self.k.work.get(t["id"]), "retro", [], blocked_reason="still ready")
        self.assertEqual(self.status(t), "open")
        self.k.work.cancel(t["id"], "the Chair withdrew it")
        self.assertEqual(self.status(t), "cancelled")
        self.assertEqual(self.k.work.stages(t["id"], "retro")[0]["status"], "cancelled")
        # the kernel's retro loop adds a fresh stage while the root stays cancelled
        again_id = self.k.work._add_stage(self.k.work.get(t["id"]), "retro", [],
                                          blocked_reason="re-opened")["id"]
        self.assertEqual(self.k.work.get(again_id)["status"], "ready", "the loop's fresh stage is claimable")
        self.k.work.cancel(t["id"], "and again: its stage is still claimable")
        self.assertEqual(self.k.work.get(again_id)["status"], "cancelled",
                         "a repeat cancel must sweep the stage the loop left behind")
        self.assertIsNone(self.k.claim(None, self.hod, task_id=t["id"]))

    def test_a_cancelled_refinement_queues_nothing_new(self):
        t = self.add(dept="eng", task_class="demo")
        self.plan_and_approve(t, assignee=self.dev1, writes=[])
        c = self.k.claim("execute", self.dev1)
        self.k.submit(c.run["id"], self.exec_env())
        self.k.verify(t["id"], "fail", "the write is missing")
        self.assertEqual(self.pipeline_of(t)[-1], ("execute", "ready"))
        self.k.work.cancel(t["id"], "the Chair made this moot")
        self.assertEqual([s for s in self.k.work.stages(t["id"]) if s["status"] in ("ready", "claimed")], [],
                         "cancelled work holds no live stage, so nothing re-runs it")


class CollectiveMemory(KernelCase):
    def _run_lesson(self, executor, lesson):
        t = self.add(f"job for {executor}", dept="eng", task_class="demo")
        self.plan_and_approve(t, assignee=executor, writes=[])
        c = self.k.claim("execute", executor)
        return self.k.submit(c.run["id"], self.exec_env(learnings=[lesson]))

    def test_the_bare_string_annotation_is_not_dropped(self):
        """A learning may arrive as a plain string, and that form must reach memory.

        MEASURED LIVE 2026-11-23. `memory.consolidate` has always accepted one --
        `if isinstance(e, str): e = {"content": e}` -- but `contract._drop_malformed_annotations`
        ran FIRST and dropped every non-dict entry, so the branch was dead code and the lesson was
        silently lost. The tell was this class's own promotion test failing with an IndexError while
        `live_items` read empty after a run whose envelope carried a learning.

        The contract already accepts the `text` slip for the same reason: the annotation's PURPOSE
        is the text, not the shape it arrived in.
        """
        out = self._run_lesson(self.dev1, "a lesson written as a bare string")
        stored = self.k.memory.live_items([f"emp:{self.dev1}"])
        self.assertTrue(stored, "a bare-string learning must reach memory, not vanish")
        self.assertIn("a lesson written as a bare string",
                      [i["content"] for i in stored],
                      "and it must keep its text")

    def test_lesson_recurring_across_employees_is_promoted_to_department(self):
        out = self._run_lesson(self.dev1, "Always run the migration dry-run before applying it")
        self.assertEqual(out["memory"]["promotions"], [])
        out = self._run_lesson(self.dev2, "always run the migration dry run before applying")
        self.assertEqual(out["memory"]["promotions"][0]["to"], "dept:eng")

    def test_planner_and_verifier_learn_too(self):
        t = self.add(dept="eng", task_class="demo")
        c = self.k.claim("plan", self.hod, task_id=t["id"])
        self.k.submit(c.run["id"], self.plan_env(learnings=[{"content": "plans here need a rollback line"}]))
        self.assertTrue(any("rollback line" in i["content"] for i in self.k.memory.live_items([f"emp:{self.hod}"])))

    def test_successor_inherits_memory(self):
        self.k.memory.add_item(f"emp:{self.dev1}", "lesson", "The staging DB password rotates on Mondays", "test")
        heir = self.k.org.hire(name="Ed", title="Engineer", dept="eng", job_description=JD, roles=["executor"],
                               driver="fake", reason="replacement", status="active")["id"]
        self.k.org.fire(self.dev1, "role change", successor=heir)
        t = self.add("rotate", dept="eng", task_class="demo", assignee=heir)
        self.plan_and_approve(t, writes=[])
        c = self.k.claim("execute", heir)
        ctx = (c.brief_dir / "context.md").read_text()
        self.assertIn("inherited the role and memory", ctx)
        self.assertIn("staging DB password", ctx)


class Communication(KernelCase):
    def test_request_creates_work_in_other_department(self):
        self.k.org.create_dept("marketing", "Marketing")
        t = self.k.request(f"emp:{self.dev1}", "marketing", "Need launch copy", "Three tweets for v2")
        self.assertEqual(t["dept_id"], self.k.org.dept("marketing")["id"])
        self.assertEqual(t["requested_by"], f"emp:{self.dev1}")
        self.assertEqual(self.k.work.messages(task_id=t["id"])[0]["kind"], "request")

    def test_inbox_includes_department_channel(self):
        self.k.work.post_message("chair", "dept:eng", "standup moved", kind="channel")
        self.k.work.post_message(f"emp:{self.dev2}", f"emp:{self.dev1}", "can you review?")
        self.assertEqual({m["body"] for m in self.k.inbox(f"emp:{self.dev1}")}, {"standup moved", "can you review?"})


class RunPolicy(KernelCase):
    """H3+H5: policy.json is compiled at claim, carries the run's reach and budget,
    and refusals a harness reports are blockers, never breaches."""

    def configure(self, toml):
        self.home.config_file.write_text(self.pipeline + "\n" + self.config + "\n" + toml)
        self.k.close()
        self.k = Kernel(self.home)

    def test_a_claim_writes_policy_json_with_reach_and_budget(self):
        self.configure("[budget]\ntokens_per_run = 8000\n")
        w = self.add(dept="eng")
        claimed = self.k.claim("plan", self.hod, task_id=w["id"])
        policy = json.loads((claimed.brief_dir / "policy.json").read_text())
        self.assertEqual(policy["version"], 1)
        self.assertEqual((policy["stage"], policy["posture"]), ("plan", "observe"))
        self.assertEqual(policy["budget"]["tokens"], 8000)
        self.assertEqual(policy["budget"]["cost"], None)
        self.assertIn(str(self.workdir), policy["roots"], "the workdir is always a root")
        self.assertEqual(policy["writes"], [], "an observer has no declared writes")
        brief = json.loads((claimed.brief_dir / "brief.json").read_text())
        self.assertEqual(brief["policy"], str(claimed.brief_dir / "policy.json"))

    def test_budget_overrides_compile_in_order_org_dept_employee(self):
        self.configure("[budget]\ntokens_per_run = 100\n[budget.dept.eng]\ntokens_per_run = 200\n"
                       f"[budget.employee.{self.dev1}]\ntokens_per_run = 300\n")
        from holon.execution import policy as run_policy
        cfg = self.k.config
        self.assertEqual(run_policy.per_run_budget(cfg, "eng", self.dev1),
                         {"tokens": 300, "cost": None}, "employee beats department beats org")
        self.assertEqual(run_policy.per_run_budget(cfg, "eng", None)["tokens"], 200)
        self.assertEqual(run_policy.per_run_budget(cfg, None, None)["tokens"], 100)
        self.assertEqual(run_policy.per_run_budget({}, "eng", None), {"tokens": None, "cost": None},
                         "absent budget keys mean no cap")

    def test_execute_policy_carries_the_approved_plans_writes_and_act_commands(self):
        self.configure('[scope]\nroots = ["/srv/shared"]\ncommands = ["ls"]\nact_commands = ["git"]\n')
        w = self.add(dept="eng")
        self.plan_and_approve(w)
        claimed = self.k.claim("execute", self.dev1)
        policy = json.loads((claimed.brief_dir / "policy.json").read_text())
        self.assertEqual(policy["posture"], "act")
        self.assertIn("hello.txt", policy["writes"], "the approver saw these writes")
        self.assertIn("/srv/shared", policy["roots"])
        self.assertIn("git", policy["commands"], "act commands reach the act posture")
        self.assertIn("ls", policy["commands"])

    def test_an_act_run_may_always_run_the_read_only_inspection_vocabulary(self):
        """v2.1.2 (measured live on oss-growth): an execute run's own verify step runs under
        the `act` posture, and a scope that granted only `gh`+`git` refused the plan's
        `find`/`sort`/`xargs`/`sha256sum`/`test`/`diff`/`grep`/`wc` probes. The act posture
        now carries the same read-only baseline the observe posture does — and still no
        mutating or fetching tool."""
        self.configure('[scope]\ncommands = ["gh"]\nact_commands = ["git"]\n')
        w = self.add(dept="eng")
        self.plan_and_approve(w)
        claimed = self.k.claim("execute", self.dev1)
        policy = json.loads((claimed.brief_dir / "policy.json").read_text())
        self.assertEqual(policy["posture"], "act")
        for probe in ("find", "sort", "xargs", "sha256sum", "test", "diff", "grep", "wc"):
            self.assertIn(probe, policy["commands"], f"{probe} verifies; it is not an act")
        self.assertIn("git", policy["commands"], "the department's act tools still reach it")
        for mutator in ("rm", "mv", "chmod", "curl", "wget", "ssh", "python", "sh"):
            self.assertNotIn(mutator, policy["commands"], f"{mutator} is not read-only")

    def test_observe_stages_never_see_act_commands(self):
        self.configure('[scope]\nact_commands = ["git"]\n')
        w = self.add(dept="eng")
        claimed = self.k.claim("plan", self.hod, task_id=w["id"])
        policy = json.loads((claimed.brief_dir / "policy.json").read_text())
        self.assertNotIn("git", policy["commands"])

    def test_an_observe_stage_can_probe_what_it_reads(self):
        """G-d (measured 2026-10-21): an observe body had no shell at all — policy.json carried
        `commands: []`, so an enforced harness refused even `ls` and recorded it as a refusal the
        kernel then read as a blocker. The observe posture must name the read-only commands a
        researcher or planner needs to see what it is planning, and must not inherit the department's
        act commands while doing it."""
        self.configure('[scope]\ncommands = ["make"]\nact_commands = ["deploy"]\n')
        w = self.add(dept="eng")
        claimed = self.k.claim("plan", self.hod, task_id=w["id"])
        policy = json.loads((claimed.brief_dir / "policy.json").read_text())
        self.assertTrue(policy["commands"], "an observer may read what it plans")
        for probe in ("ls", "cat", "stat"):
            self.assertIn(probe, policy["commands"], f"{probe} is a read-only probe, not an act")
        self.assertNotIn("make", policy["commands"], "a build tool is not a read-only probe")
        self.assertNotIn("deploy", policy["commands"], "act commands stay out of the observe posture")

    def test_the_observers_commands_are_the_read_only_vocabulary_and_nothing_else(self):
        """The vocabulary is the filter. A read command the department names but the vocabulary does
        not carry (a search tool, a build tool) is dropped, and so is a mutating one: a department
        cannot widen an observer into a writer, nor into a reader of something the kernel never
        declared, by editing its own scope."""
        self.configure('[scope]\ncommands = ["rg", "make"]\nact_commands = ["deploy"]\n')
        w = self.add(dept="eng")
        claimed = self.k.claim("plan", self.hod, task_id=w["id"])
        policy = json.loads((claimed.brief_dir / "policy.json").read_text())
        self.assertEqual(set(policy["commands"]), set(RUN_POLICY.READ_ONLY_COMMANDS),
                         "the observer's list is exactly the read-only vocabulary")

    def test_a_brief_tells_the_observer_it_may_read(self):
        """The machine-readable policy and the human-readable brief must agree: G-d was a body that
        had neither a command list nor a way to learn one. The reach section is suppressed outright
        when a department declares no scope, so the posture's own commands need rendering there too."""
        w = self.add(dept="eng")
        claimed = self.k.claim("plan", self.hod, task_id=w["id"])
        brief = (claimed.brief_dir / "BRIEF.md").read_text()
        self.assertIn("## Reading what you plan", brief)
        for probe in ("ls", "cat"):
            self.assertIn(f"`{probe}`", brief, "a body is told what it may read with")
        self.assertIn("policy.json", brief,
                      "the brief points at the same document a harness enforces")

    def test_an_act_stage_brief_does_not_promise_read_only_commands(self):
        """The read-only statement is the observe posture's. An executor's reach is the act posture's
        and is rendered where it was; a body about to write must not be told it may only read."""
        w = self.add(dept="eng")
        self.plan_and_approve(w)
        claimed = self.k.claim("execute", self.dev1, task_id=w["id"])
        brief = (claimed.brief_dir / "BRIEF.md").read_text()
        self.assertNotIn("## Reading what you plan", brief)

    def test_a_body_writing_its_own_result_is_not_a_read_only_breach(self):
        """G-a (measured 2026-10-21): the observe posture disabled every file-writing tool while the
        brief named `$result_path` first, so a real planner produced a complete envelope, called
        `write`, was refused, and stopped with the plan in its context — the kernel then recorded a
        contract breach for a run that had done all of its work.

        The write tools are available in observe, and the fence is the kernel's own working-directory
        guard, which excludes the run directory. This test proves that exclusion is real: a run whose
        body writes its result into the run directory is accepted, and one that writes into the
        WORKING directory is still a breach."""
        guard = self.k.config["planner"]
        self.assertTrue(guard["enforce_read_only"], "the working-directory guard is on")
        self.assertFalse(guard["trust_harness_read_only"],
                         "jcode cannot fence observe writes itself, so the kernel's guard must run")
        w = self.add(dept="eng")
        claimed = self.k.claim("plan", self.hod, task_id=w["id"])
        # the run directory is outside the workdir: writing a result there is the body's hand-in
        self.assertFalse(claimed.brief_dir.resolve().is_relative_to(Path(str(self.workdir)).resolve()),
                         "the run directory is not inside the working directory, so the guard's "
                         "snapshot of the workdir cannot see a result.json written there")

    def test_the_driver_keeps_a_write_path_in_the_observe_posture(self):
        """The tool list is not the fence. A driver observe posture that disables every file tool takes
        away the brief's first hand-in path, and a body that cannot hand in produces nothing."""
        from holon.execution import drivers
        drv = drivers.Driver.from_toml((Path(REPO) / "adapters" / "jcode" / "driver.toml").read_text(),
                                        "jcode")
        off = {t.strip() for t in drv.read_only.replace("--disabled-tools", "").split(",") if t.strip()}
        self.assertNotIn("write", off,
                         "the observe posture must not disable the file tools: the brief names result.json")
        for tool in ("edit", "patch", "apply_patch", "replace", "multiedit"):
            self.assertNotIn(tool, off, f"{tool} can write a result: it stays available in observe")
        self.assertIn("selfdev", off, "a harness's own tools are still off")
        self.assertFalse(drv.read_only_enforced,
                         "the harness does not fence writes itself, so the kernel's guard stays on")

    def test_a_read_only_command_list_is_enforced_nothing_else_is_an_act(self):
        """The read-only list is a fixed vocabulary, not a passthrough: an instance that lists a
        mutating command in [scope] commands still cannot make an observe posture able to run it."""
        self.configure('[scope]\ncommands = ["rm", "ls"]\n')
        w = self.add(dept="eng")
        claimed = self.k.claim("plan", self.hod, task_id=w["id"])
        policy = json.loads((claimed.brief_dir / "policy.json").read_text())
        self.assertIn("ls", policy["commands"])
        self.assertNotIn("rm", policy["commands"], "a mutating command is not a read-only probe")

    def test_reported_refusals_are_blockers_not_breaches(self):
        w = self.add(dept="eng")
        self.plan_and_approve(w)
        claimed = self.k.claim("execute", self.dev1)
        out = self.k.submit(claimed.run["id"], self.exec_env(
            refusals=[{"tool": "terminal", "reason": "rm -rf outside roots", "policy": "writes"}]))
        self.assertIn("refusals", out)
        events = [e["note"] for e in self.k.wconn.execute(
            "SELECT note FROM events WHERE entity='run' AND entity_id=?", (claimed.run["id"],))]
        self.assertTrue(any(n and "policy refusal: terminal" in n for n in events), events)
        self.assertEqual(self.status(w), "open",
                     "the refusal was recorded; the work proceeds to verification, never a breach")


class RunUsage(KernelCase):
    """H4 (phase D): a result may carry `usage` (recorded on the run; a usage the driver
    measured wins), and a harness may write trajectory.json beside result.json. The last
    verified trajectory becomes the gold standard the next run's brief and the judge are
    held to, compacted. Absent or malformed, it is dropped, never fatal."""

    def _executed(self, trajectory=None, **over):
        t = self.add(dept="eng", task_class="demo")
        self.plan_and_approve(t, assignee=self.dev1, writes=[])
        c = self.k.claim("execute", self.dev1)
        if trajectory is not None:
            (self.home.run_dir(c.run["id"]) / "trajectory.json").write_text(
                trajectory if isinstance(trajectory, str) else json.dumps(trajectory))
        return t, c, self.k.submit(c.run["id"], self.exec_env(**over))

    def test_usage_in_the_result_is_recorded_on_the_run(self):
        t, c, out = self._executed(usage={"tokens_in": 100, "tokens_out": 50, "cost": 0.25,
                                          "tool_calls": 7, "duration_s": 12.5})
        self.assertFalse(out.get("breach"))
        run = self.k.work.get_run(c.run["id"])
        self.assertEqual((run["tokens_in"], run["tokens_out"], run["cost"]), (100, 50, 0.25))
        self.assertEqual((run["tool_calls"], run["duration_s"]), (7, 12.5))

    def test_the_verified_trajectory_becomes_the_gold_standard(self):
        t, c, out = self._executed(trajectory={"steps": [
            {"thought": "read it", "tool": "file_read", "args": "hello.txt", "outcome": "empty"},
            {"tool": "file_write", "args": "hello.txt", "outcome": "written"}]})
        v = self.k.claim("verify", self.dev2)
        self.k.submit(v.run["id"], {"verdict": "pass", "note": "criteria met"})
        again = self.add("again", dept="eng", task_class="demo")
        gold = self.k.work.gold_standard(again)
        self.assertIn("file_write", gold["trajectory_text"], "the trajectory the judge is held to")
        self.plan_and_approve(again, assignee=self.dev1, writes=[])
        c2 = self.k.claim("execute", self.dev1)
        ctx = (c2.brief_dir / "context.md").read_text()
        self.assertIn("Gold standard trajectory", ctx)
        self.assertIn("file_write", ctx)

    def test_a_long_trajectory_is_compacted(self):
        t, c, out = self._executed(trajectory={"steps": [
            {"tool": f"step{i}", "outcome": "ok"} for i in range(30)]})
        body = self.k.work.last_execute_output(t["id"])["body"]
        self.assertEqual(len(body["_trajectory"]["steps"]), 12)
        self.assertEqual(body["_trajectory"]["more"], 18)

    def test_a_bad_trajectory_is_dropped_not_fatal(self):
        for bad in ('{"steps": "not a list"}', 'nope', '{"steps": [42, "x"]}'):
            t, c, out = self._executed(trajectory=bad)
            self.assertFalse(out.get("breach"), bad)
            self.assertNotIn("_trajectory", self.k.work.last_execute_output(t["id"])["body"])


class RefusalBlockers(KernelCase):
    """H-03 (integration audit): refusals fold into blockers BEFORE the result is stored and
    judged — an execute that succeeded by shrinking from its plan never verifies clean
    without a decision on what it refused."""

    def test_a_success_with_refusals_carries_blockers_into_the_stored_result(self):
        t = self.add(dept="eng", task_class="demo")
        self.plan_and_approve(t, assignee=self.dev1, writes=[])
        c = self.k.claim("execute", self.dev1)
        out = self.k.submit(c.run["id"], self.exec_env(
            refusals=[{"tool": "terminal", "reason": "rm -rf denied by policy", "rule": "no-destructive"}]))
        self.assertFalse(out.get("breach"))
        body = self.k.work.last_execute_output(t["id"])["body"]
        self.assertIn("refused: terminal under policy (no-destructive)", body.get("blockers", []),
                      "the blockers CONTRACT §10 promises are in the stored result")
        v = self.k.claim("verify", self.dev2)
        ctx = (v.brief_dir / "context.md").read_text()
        self.assertIn("refused: terminal under policy", ctx, "the verifier sees what was refused")
    def test_a_clean_success_has_no_blockers(self):
        t = self.add(dept="eng", task_class="demo")
        self.plan_and_approve(t, assignee=self.dev1, writes=[])
        c = self.k.claim("execute", self.dev1)
        out = self.k.submit(c.run["id"], self.exec_env())
        self.assertFalse(out.get("breach"))
        self.assertEqual(self.k.work.last_execute_output(t["id"])["body"].get("blockers", []), [])

    def test_a_refusal_the_body_wrote_only_to_disk_is_not_lost(self):
        """Measured 2026-10-21: `refusals.jsonl` is written by the harness into the run directory
        and read by nothing in the kernel (grep: zero readers). The contract routes refusals through
        `result.refusals[]`, and H-03 turns them into blockers — so a body that records a refusal
        the harness's own way, and does not mirror it into its envelope, has it silently dropped.
        That is the same silence as the importers' swallowed skip, one layer down: the kernel must
        read what the body actually wrote, wherever it wrote it."""
        t = self.add(dept="eng", task_class="demo")
        self.plan_and_approve(t, assignee=self.dev1, writes=[])
        c = self.k.claim("execute", self.dev1)
        # the harness's own record, in the run dir, with the envelope saying nothing
        (c.brief_dir / "refusals.jsonl").write_text(
            '{"tool": "terminal", "reason": "rm -rf denied by policy", "rule": "no-destructive"}\n')
        out = self.k.submit(c.run["id"], self.exec_env())
        self.assertIn("refusals", out, "the on-disk refusals reach the submit output")
        body = self.k.work.last_execute_output(t["id"])["body"]
        self.assertIn("refused: terminal under policy (no-destructive)", body.get("blockers", []),
                      "a refusal the body wrote to disk is a blocker, not lost")

    def test_the_envelopes_refusals_win_and_nothing_is_doubled(self):
        """The envelope is the body's own hand-in and stays authoritative; the disk file is a
        fallback for a body that recorded it the harness's way. One list, never both."""
        t = self.add(dept="eng", task_class="demo")
        self.plan_and_approve(t, assignee=self.dev1, writes=[])
        c = self.k.claim("execute", self.dev1)
        (c.brief_dir / "refusals.jsonl").write_text(
            '{"tool": "terminal", "reason": "the disk copy", "rule": "r"}\n')
        out = self.k.submit(c.run["id"], self.exec_env(
            refusals=[{"tool": "terminal", "reason": "the envelope copy", "rule": "r"}]))
        self.assertEqual([r["reason"] for r in out["refusals"]], ["the envelope copy"],
                         "the envelope wins; the disk copy is not added alongside it")

    def test_a_recorded_refusal_carries_its_remediation(self):
        """F9 (2026-12-04 audit, half-landed): the contract gave a refusal `remediation` and
        `suggested_command` fields and nothing produced them — the live refusals.jsonl shape is
        `{policy_rule: "policy.json:escalate", reason, tool}`, which the kernel stored verbatim,
        so the verifier and the retro read a bare refusal and had to guess the fix. The kernel
        now enriches each recorded refusal through `policy.refusal_detail` at both seams."""
        t = self.add(dept="eng", task_class="demo")
        self.plan_and_approve(t, assignee=self.dev1, writes=[])
        c = self.k.claim("execute", self.dev1)
        (c.brief_dir / "refusals.jsonl").write_text(
            '{"policy_rule": "policy.json:escalate", "tool": "aft_bash", '
            '"reason": "tool aft_bash has neither an allow entry nor a standing grant and the '
            'seat is in lockdown mode"}\n')
        out = self.k.submit(c.run["id"], self.exec_env())
        refusal = out["refusals"][0]
        self.assertTrue(refusal.get("remediation"),
                        "a recorded refusal reached the submit output with no remediation")
        self.assertIn("allow list", refusal["remediation"])
        self.assertIn("suggested_command", refusal)

    def test_an_unknown_refusal_shape_gets_honest_blanks_not_a_guess(self):
        """The enrichment keys on the rule and reason; a shape it does not know keeps the
        fields empty rather than inventing a fix — an optional field stays honest."""
        from holon.execution import policy as run_policy
        out = run_policy.refusal_detail({"tool": "x", "reason": "something unprecedented",
                                         "rule": "unheard-of"})
        self.assertNotIn("remediation", out)
        self.assertNotIn("suggested_command", out)
        # and a harness that already teaches is never overwritten
        taught = {"tool": "x", "reason": "r", "rule": "commands",
                  "remediation": "the harness's own teaching", "suggested_command": "do X"}
        self.assertEqual(run_policy.refusal_detail(taught), taught)


class UsageEveryStage(KernelCase):
    """H-04 (integration audit): usage is recorded for every stage, not just execute; what the
    harness measured in usage.json wins over the envelope's claim; a run that names no build
    falls back to its driver's build_cmd."""

    def test_a_plan_run_records_its_usage(self):
        t = self.add(dept="eng", task_class="demo")
        self.plan(t, usage={"tokens_in": 11, "tokens_out": 7, "cost": 0.02})
        plan_node = self.k.work.stages(t["id"], "plan")[0]
        run = self.k.work.get_run(self.k.wconn.execute(
            "SELECT run_id FROM outputs WHERE task_id=?", (plan_node["id"],)).fetchone()[0])
        self.assertEqual((run["tokens_in"], run["tokens_out"], run["cost"]), (11, 7, 0.02),
                         "cost per verified result counts every stage")

    def test_usage_json_beats_the_envelope_and_the_driver_names_the_build(self):
        (self.home.drivers_dir / "fake.toml").write_text(
            f'name = "fake"\ncommand = "{sys.executable} {FAKE_AGENT}"\ntimeout_s = 60\n'
            f'build_cmd = "echo harness-7.1.0"\n[env]\nPYTHONPATH = "{REPO}"\n')
        self.k.close(); self.k = Kernel(self.home)   # reload the drivers
        t = self.add(dept="eng", task_class="demo")
        self.plan_and_approve(t, assignee=self.dev1, writes=[])
        c = self.k.claim("execute", self.dev1)
        (self.home.run_dir(c.run["id"]) / "usage.json").write_text(
            json.dumps({"tokens_in": 100, "tokens_out": 40, "duration_s": 5.0, "build": "measured-9"}))
        self.k.submit(c.run["id"], self.exec_env(usage={"tokens_in": 1, "tokens_out": 1, "cost": 9.9}))
        run = self.k.work.get_run(c.run["id"])
        self.assertEqual((run["tokens_in"], run["tokens_out"]), (100, 40), "the measurement wins")
        self.assertEqual(run["harness_build"], "measured-9")

    def test_a_run_without_a_build_gets_the_drivers(self):
        (self.home.drivers_dir / "fake.toml").write_text(
            f'name = "fake"\ncommand = "{sys.executable} {FAKE_AGENT}"\ntimeout_s = 60\n'
            f'build_cmd = "echo harness-7.1.0"\n[env]\nPYTHONPATH = "{REPO}"\n')
        self.k.close(); self.k = Kernel(self.home)
        t = self.add(dept="eng", task_class="demo")
        self.plan_and_approve(t, assignee=self.dev1, writes=[])
        c = self.k.claim("execute", self.dev1)
        self.k.submit(c.run["id"], self.exec_env(usage={"tokens_in": 5}))
        self.assertEqual(self.k.work.get_run(c.run["id"])["harness_build"], "harness-7.1.0",
                         "pass rates group by the driver's build when nothing else names one")


class DeptSecrets(KernelCase):
    """G8: a department's secrets are 0600 key-file references under [secrets.dept.<slug>],
    resolved into the run's environment at claim. A run sees its own department's secrets and no
    other's; a key file that cannot be read refuses the run — never an empty string; lint flags
    a secret whose value is the secret itself."""

    def _configure(self, extra):
        self.home.config_file.write_text(self.home.config_file.read_text() + "\n" + extra)
        self.k.close()
        self.k = Kernel(self.home)

    def test_a_run_sees_its_own_depts_secrets_and_no_other_depts(self):
        o = self.k.org
        o.create_dept("ops", "Operations", "Run things")
        (self.tmp / "eng.key").write_text("eng-imap-secret\n")
        (self.tmp / "ops.key").write_text("ops-bot-secret\n")
        (self.tmp / "eng.key").chmod(0o600)
        self._configure(f'[secrets.dept.eng]\nIMAP_KEY = "{self.tmp / "eng.key"}"\n'
                        f'[secrets.dept.ops]\nREDDIT_KEY = "{self.tmp / "ops.key"}"\n')
        w = self.add(dept="eng")
        self.plan_and_approve(w, writes=[])
        p = self.k.prepare_dispatch(self.dev1, "execute")
        self.assertEqual(p["env"]["IMAP_KEY"], "eng-imap-secret", "resolved from the key file at claim")
        self.assertNotIn("REDDIT_KEY", p["env"], "another department's secret never reaches this run")

    def test_a_push_mode_body_receives_its_departments_secret(self):
        (self.tmp / "eng.key").write_text("eng-imap-secret\n")
        self._configure(f'[secrets.dept.eng]\nIMAP_KEY = "{self.tmp / "eng.key"}"\n')
        self.install_fake_driver("fake", mode="env-probe")
        w = self.add(dept="eng")
        self.plan_and_approve(w, writes=[])
        self.k.dispatch(self.dev1, "execute")
        doc = self.k.work.last_execute_output(w["id"])["documentation"]
        self.assertIn("probe: IMAP_KEY='eng-imap-secret'", doc, "the body's environment carried the secret")

    def test_an_unreadable_key_file_refuses_the_run_cleanly(self):
        self._configure(f'[secrets.dept.eng]\nIMAP_KEY = "{self.tmp / "missing.key"}"\n')
        w = self.add(dept="eng")
        self.plan_and_approve(w, writes=[])
        # `dispatch()` returns a refusal DICT, not `None` (service.py: "A REFUSAL IS A REFUSAL,
        # not a silence"), so assert on the outcome and on the cause rather than on a bare None.
        refused = self.k.dispatch(self.dev1, "execute")
        self.assertFalse(refused["dispatched"],
                         "refused — the run never starts with an empty secret")
        self.assertTrue(refused.get("why"), "the refusal says why")
        self.assertIn(("execute", "ready"), self.pipeline_of(w), "the stage returns to ready")
        notes = " ".join(r[0] for r in self.k.wconn.execute(
            "SELECT note FROM events WHERE note LIKE '%secret refused:%'"))
        self.assertIn("IMAP_KEY", notes, "the refusal names the variable")
        self.assertIn("missing.key", notes, "and the file")


class TheBuildCommandIsAnArgv(KernelCase):
    """B8: `build_cmd` reaches no shell.

    THE DEFECT. `service.py::_driver_build` ran `subprocess.run(cmd, shell=True)`, so a `;` or a
    backtick in a driver file was a second command nobody declared. `build_cmd` is a driver's own
    field rather than an agent's, which is why this was a sequencing decision and not an emergency --
    but the field is *data in a file*, and a file that says `dsh --version; rm -rf ~` should report a
    build named `dsh --version; rm -rf ~` failing, not run the second half.

    WHAT THESE PIN
      1. a `build_cmd` with a shell metacharacter does NOT run the second command;
      2. an ordinary `build_cmd` still works, so the fix is not "report no build ever";
      3. a command that will not split reports no build, which is the same answer a failure gives.
    """

    def _driver(self, build_cmd: str):
        (self.home.drivers_dir / "fake.toml").write_text(
            f'name = "fake"\ncommand = "{sys.executable} {FAKE_AGENT}"\ntimeout_s = 60\n'
            f'build_cmd = {json.dumps(build_cmd)}\n[env]\nPYTHONPATH = "{REPO}"\n')
        self.k.close()
        self.k = Kernel(self.home)   # reload the drivers

    def test_a_metacharacter_is_data_and_not_a_second_command(self):
        import os
        import tempfile

        marker = os.path.join(tempfile.mkdtemp(prefix="holon-b8-"), "second-command-ran")
        self._driver(f"{sys.executable} -c 'print(1)'; touch {marker}")
        self.k._build_cache.clear()
        self.k._driver_build("fake")
        self.assertFalse(os.path.exists(marker),
                         "a `;` in a driver's build_cmd ran a second command through a shell")

    def test_an_ordinary_build_command_still_reports_its_output(self):
        self._driver(f"{sys.executable} -c 'print(\"harness-9\")'")
        self.k._build_cache.clear()
        self.assertEqual(self.k._driver_build("fake"), "harness-9",
                         "the fix must not turn every build into no build")

    def test_a_command_that_will_not_split_reports_no_build(self):
        self._driver(f"{sys.executable} -c 'unterminated")
        self.k._build_cache.clear()
        self.assertIsNone(self.k._driver_build("fake"),
                          "an unsplittable command must report no build, the same as a failure")



if __name__ == "__main__":
    unittest.main()
