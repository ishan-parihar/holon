"""The AOS's liveness: the clock has a check, the WORK did not.

Every test here answers a question the instance could not answer before 2026-11-12, and every
one of them was a real failure, measured live:

  * a dispatch died 246 times in an hour with every guard green (the clock ticked, the schedules
    read live, the doctor was silent, the backup ran, and the only evidence was a traceback in
    `execution/runtime/dispatch.log` -- a file with no consumer at all);
  * `oss-growth` had 5 runs and 0 results in 24 hours, and its seven scheduled operations could
    not start, because the failures had spent the allowance the operations needed;
  * the runner's unit was named after one instance id, so a retired instance's unit stayed
    enabled and running, serving an address nothing asked for.

The tests are written against the observable contract -- a row, a finding, a refusal that says
why -- and not against the implementation, so they keep their meaning if the mechanism changes.
"""

import contextlib
import io
import json
import os
import sqlite3
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from holon.core.db import now, write_txn
from holon.execution import isolation
from holon.execution.service import Kernel, load_config
from holon.integrity import doctor
from tests.helpers import JD, KernelCase


class ADispatchOutcomeIsARow(KernelCase):
    """The outcome of a dispatch is a row, and the doctor reads it.

    The failure this exists for: `execution/runtime/dispatch.log` was written by everything and
    read by nothing. A dispatch that died left no trace the doctor could see, so the AOS could
    stop dispatching entirely -- which it did, for an hour, with every other guard green.
    """

    def _dispatch(self, **kw):
        return self.k.wconn.execute(
            "SELECT * FROM dispatches ORDER BY spawned_at DESC LIMIT 1").fetchone()

    def test_a_refusal_is_recorded_with_its_reason(self):
        """A refusal is a refusal, and it says why.

        Four causes used to print one line, so a department starved of BUDGET looked exactly like
        a department starved of WORK. The row must carry the cause: a row that says only "refused"
        is the same silence as the old one line, in a place an operator will look.
        """
        emp = next(e for e in self.k.org.employees() if e["stages"])
        did = self.k.begin_dispatch("sch_x", emp["id"], sorted(emp["stages"])[0])
        out = self.k.dispatch(emp["id"], sorted(emp["stages"])[0], dispatch_id=did)
        self.assertIsNotNone(out, "a dispatch returns a refusal, not None")
        self.assertFalse(out.get("dispatched"), "with no claimable work it dispatches nothing")
        row = self._dispatch()
        self.assertEqual(row["outcome"], "refused")
        self.assertTrue(row["finished_at"], "a finished dispatch says when it finished")
        self.assertEqual(row["why"], out["why"],
                         "the row and the refusal must give the SAME reason: one reader, one answer")
        self.assertTrue(row["why"], "a refusal says why")

    def test_a_dispatch_that_claimed_work_is_recorded_before_the_body_runs(self):
        """The outcome is recorded when it CLAIMS, not when the body finishes.

        A body takes ~90 minutes. If the row were written at the end, a dispatch that died inside
        the harness would look like a dispatch still running -- and the one thing the check must
        catch is a dispatcher that died before it could do anything.
        """
        work = self.add(dept="eng")
        did = self.k.begin_dispatch(None, self.hod, "plan")
        claimed = self.k.claim("plan", self.hod, task_id=work["id"])
        self.assertIsNotNone(claimed, "the claim itself must work")
        self.k.record_dispatch(did, "dispatched", None, claimed.run["id"])
        row = self._dispatch()
        self.assertEqual(row["outcome"], "dispatched")
        self.assertEqual(row["run_id"], claimed.run["id"], "the row names the run it claimed")

    def test_a_dispatch_with_no_id_still_leaves_a_row(self):
        """The ledger's promise is "the outcome of every dispatch is a ROW".

        The background path honours it -- `_spawn_dispatch` calls `begin_dispatch` and hands the
        id to the child that fills in the outcome -- but the FOREGROUND path called `dispatch()`
        with no id, and `record_dispatch(None, ...)` returns at its first line: **no row at all**,
        not even a refusal. So `holon tick --foreground`, the path a person runs by hand when the
        instance is stuck and the path every test takes, left `holon dispatches` empty, the
        doctor's `dispatch.dead` check with nothing to see, and the AOS liveness check with no
        `last_run` -- exactly when a person asked "what are the agents doing?" by hand. The row is
        created in `dispatch()`, so the ledger's completeness stops depending on the path.
        """
        emp = next(e for e in self.k.org.employees() if e["stages"])
        before = self.k.wconn.execute("SELECT count(*) FROM dispatches").fetchone()[0]
        self.k.dispatch(emp["id"], sorted(emp["stages"])[0])        # no dispatch_id: the foreground path
        after = self.k.wconn.execute("SELECT count(*) FROM dispatches").fetchone()[0]
        self.assertEqual(after, before + 1,
                         "a dispatch is a dispatch: it leaves a row whatever path it took")
        row = self._dispatch()
        self.assertTrue(row["outcome"], "the row says how it ended")
        self.assertIsNone(row["schedule_id"], "a dispatch no schedule asked for names no schedule")

    def test_a_dispatch_that_dies_leaves_a_row_saying_so(self):
        """A crash is an outcome the doctor's `dispatch.crashed` check reads -- and a foreground
        crash used to leave nothing at all, because the crash handler sat in the CLI, which had
        no id to write."""
        work = self.add(dept="eng")
        with mock.patch.object(self.k, "run_driver", side_effect=RuntimeError("the harness died")):
            with self.assertRaises(RuntimeError):
                self.k.dispatch(self.hod, "plan", work["id"])
        row = self._dispatch()
        self.assertEqual(row["outcome"], "crashed", "a dispatch that died is a row that says so")
        self.assertIn("the harness died", row["why"] or "")

    def test_a_crash_is_recorded_and_the_doctor_reports_it(self):
        """A dispatch that dies is an ERROR, not a warning.

        An error is what the heartbeat turns into an incident (`_doctor` opens one only for
        `severity == "error"`), and an incident is what reaches the Chair. A warning would have
        left the 246 crashes as exactly what they were: nobody's problem.
        """
        did = self.k.begin_dispatch("sch_x", self.hod, "plan")
        self.k.record_dispatch(did, "crashed", "OperationalError: no such column: t.lane")
        found = [f for f in doctor.run(self.k) if f["check"] == "dispatch.crashed"]
        self.assertTrue(found, "a crashed dispatch must be reported")
        self.assertEqual(found[0]["severity"], "error",
                         "a crash must reach the Chair, not sit in a warning list")
        self.assertIn("t.lane", found[0]["message"], "the finding names the cause")

    def test_a_dispatch_that_started_and_never_reported_is_a_dead_dispatcher(self):
        """The case a crashed dispatch cannot cover: the child died before it could report.

        An OOM kill, a SIGKILL, a crash in the interpreter itself -- the child cannot report its
        own death. The heartbeat writes the dispatch BEFORE it spawns the child precisely so that
        "it started and never said anything" is a fact the ledger holds, rather than an absence
        nobody can see.
        """
        did = self.k.begin_dispatch("sch_x", self.hod, "plan")
        # a dispatch that started long enough ago that it cannot still be claiming
        old = "2026-01-01T00:00:00.000000Z"
        self.k.wconn.execute("UPDATE dispatches SET spawned_at=? WHERE id=?", (old, did))
        found = [f for f in doctor.run(self.k) if f["check"] == "dispatch.dead"]
        self.assertTrue(found, "a dispatch that never reported must be reported")
        self.assertEqual(found[0]["severity"], "error")
        self.assertIn(did, found[0]["message"], "the finding names the dispatch that died")

    def test_a_fresh_dispatch_that_has_not_reported_yet_is_not_a_dead_dispatcher(self):
        """The other half of the same truth: a dispatch that started a moment ago is ALIVE.

        A check that calls every unanswered dispatch dead would open an incident on every tick.
        """
        self.k.begin_dispatch("sch_x", self.hod, "plan")
        found = [f for f in doctor.run(self.k) if f["check"] == "dispatch.dead"]
        self.assertFalse(found, f"a dispatch that just started is not dead: {found}")

    def test_the_ledger_reader_survives_a_dispatch_that_has_not_finished(self):
        """`holon dispatches` must not die on the rows it exists for.

        `begin_dispatch` writes the row BEFORE the child is spawned, and the child fills in the
        outcome when it claims -- seconds later. So every dispatch IN FLIGHT, and every dispatch
        that died before it could write anything, has NO outcome. Those are the rows a person
        opens this command to see, and the format `f"{r['outcome']:<10}"` raised TypeError on
        exactly them (`unsupported format string passed to NoneType.__format__`), in both the
        text and the `--json` path.
        """
        from holon import cli
        did = self.k.begin_dispatch("sch_x", self.hod, "plan")
        self.assertIsNone(self.k.wconn.execute(
            "SELECT outcome FROM dispatches WHERE id=?", (did,)).fetchone()[0],
            "the row has no outcome yet -- that is the state the command has to survive")
        rc = cli.main(["--home", str(self.home.root), "dispatches"])
        self.assertEqual(rc, 0, "the reader must not raise on a dispatch with no outcome")

    def test_the_ledger_reader_says_a_dispatch_with_no_outcome_is_pending(self):
        """The row that has not reported yet says so, in words.

        A blank cell reads as "nothing happened"; "pending" says the dispatch started and has not
        said how it went. The distinction is the one the ledger exists to make.
        """
        from holon import cli
        self.k.begin_dispatch("sch_x", self.hod, "plan")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            cli.main(["--home", str(self.home.root), "dispatches"])
        self.assertIn("pending", buf.getvalue(),
                      "an unanswered dispatch reads as pending, not as a blank cell")

    def test_the_outcome_vocabulary_is_closed(self):
        """A row that says something no reader can interpret is a row nobody can read.

        The doctor's checks group by outcome; an unknown word falls out of every group and reads
        as "no outcome at all" -- the exact silence this table was made to end.
        """
        from holon.core import vocab
        did = self.k.begin_dispatch(None, self.hod, "plan")
        with self.assertRaises(ValueError):
            self.k.record_dispatch(did, "probably_fine")
        self.assertIn("dispatched", vocab.DISPATCH_OUTCOMES)
        self.assertIn("crashed", vocab.DISPATCH_OUTCOMES)


class ACapIsOfWorkNotOfAttempts(KernelCase):
    """The daily budget is of WORK DELIVERED; a separate ceiling bounds ATTEMPTS.

    Measured live 2026-11-12, last 24 hours: `oss-growth` had 5 runs and 0 results (4 crashes,
    1 timeout), `tools` 8 and 1, `executive` 8 and 2 -- while `career-pipeline` had 5 and 5. The
    departments whose bodies CRASHED were the ones whose scheduled operations could not start,
    because the crashes had spent the allowance the operations needed.
    """
    config = ('[budget]\nmax_results_per_dept_per_day = 2\n'
              'max_runs_per_dept_per_day = 5\n')

    def _dept(self):
        return next(d for d in self.k.org.depts() if d["slug"] == "eng")

    def _run(self, with_result: bool):
        """One run in the eng department, optionally producing a result."""
        # a workdir is single-flight: each unclosed run holds its tree, so every
        # call gets its own directory
        self._run_n = getattr(self, "_run_n", 0) + 1
        wd = self.tmp / f"eng-run-{self._run_n}"
        wd.mkdir()
        work = self.add(dept="eng", workdir=str(wd))
        claimed = self.k.claim("plan", self.hod, task_id=work["id"])
        rid = claimed.run["id"]
        if with_result:
            self.k.wconn.execute(
                "INSERT INTO outputs (id, task_id, run_id, kind, body, summary, documentation, created_at) "
                "VALUES (?,?,?,?,?,?,?,?)",
                (f"out_{rid}", work["id"], rid, "plan", json.dumps({"kind": "plan"}), "s", "d", now()))
        return rid

    def test_a_crash_does_not_spend_the_allowance(self):
        """A body that died produced nothing, so it must not be charged for work nobody received."""
        for _ in range(3):
            self._run(with_result=False)
        use = self.k.budget_usage(self._dept()["id"])
        self.assertEqual(use["runs_last_24h"], 3, "three runs started")
        self.assertEqual(use["results_last_24h"], 0, "none of them produced a result")
        self.assertNotIn(self._dept()["id"], self.k.over_budget(),
                         "three crashes must not spend a department's allowance of two results")

    def test_delivered_work_does_spend_the_allowance(self):
        """The ceiling is real: a cap of n results permits n results, and not n+1."""
        for _ in range(2):
            self._run(with_result=True)
        use = self.k.budget_usage(self._dept()["id"])
        self.assertEqual(use["results_last_24h"], 2)
        self.assertIn(self._dept()["id"], self.k.over_budget(),
                      "a department that delivered its allowance is at its ceiling")

    def _set_budget(self, *, results_cap_blocks: bool):
        """Add `[budget.dept.eng] results_cap_blocks` to the instance and reload the kernel.

        The per-department override is a config table, not a row in the work store, so a guard
        reaches it the way an operator does -- through `holon.toml` -- rather than by writing the
        kernel's own state behind its back. `eng` is this class's department.
        """
        with open(self.home.config_file, "a") as fh:
            fh.write(f"\n[budget.dept.eng]\nresults_cap_blocks = {'true' if results_cap_blocks else 'false'}\n")
        self.k.config = load_config(self.home)

    def test_an_absent_key_blocks_exactly_as_it_always_did(self):
        """The default is not a new behaviour. An instance that declares nothing changes nothing.

        `results_cap_blocks` defaults to `true`, which is what `over_budget` did before the key
        existed -- so adding the key to the distribution cannot silently move an instance that
        never opted in. Measured on the live instance while writing this: two departments were
        being shut out by their own success, and the fix had to be reachable by an operator
        WITHOUT changing anything for an operator who never heard of it.
        """
        for _ in range(2):
            self._run(with_result=True)
        blocks = self.k.budget(self._dept()["slug"]).get("results_cap_blocks")
        self.assertTrue(blocks, "the default must be today's behaviour")
        self.assertIn(self._dept()["id"], self.k.over_budget())

    def test_an_operator_can_make_the_results_ceiling_advisory(self):
        """The whole point: a department that DELIVERED its allowance has succeeded, not misbehaved.

        Live, 2026-11-16: `executive` at 12 of 12 with 109 ready stages waiting, `community-loo`
        at 40 of 12 with 52. Two departments shut out of their own work by their own success, by
        one number whose purpose is health, not throughput. `results_cap_blocks = false` says the
        results ceiling is a thing to REPORT and not a thing to STOP with.
        """
        self._set_budget(results_cap_blocks=False)
        for _ in range(3):
            self._run(with_result=True)
        use = self.k.budget_usage(self._dept()["id"])
        self.assertEqual(use["results_last_24h"], 3, "three results delivered")
        self.assertNotIn(self._dept()["id"], self.k.over_budget(),
                         "a results ceiling can be reported rather than enforced")
        self.assertTrue(use["results_last_24h"] >= 2, "and the number is still there to report")

    def test_the_advisory_case_is_still_reported_to_the_operator(self):
        """Taking the results ceiling out of the blocking set must not take it out of view.

        `over_budget` leaving a department out is the point, but the number is exactly what the
        operator needs: it says the department is PRODUCING and the queue behind it is growing.
        A silent unblock would be a fix that removes the symptom and the evidence together.
        """
        from holon.integrity import doctor as doctor_mod
        self._set_budget(results_cap_blocks=False)
        for _ in range(3):
            self._run(with_result=True)
        self.add(dept="eng")   # leave a ready stage: the report is about a queue that is GROWING
        self.assertNotIn(self._dept()["id"], self.k.over_budget(), "advisory: not blocked")
        found = [f for f in doctor_mod.run(self.k) if f["check"] == "budget.results_advisory"]
        self.assertEqual(len(found), 1, "an advisory ceiling is still reported")
        self.assertEqual(found[0]["severity"], "warning",
                         "a report the operator reads, not an error that opens an incident")
        self.assertIn("3 of 2", found[0]["message"], found[0]["message"])

    def test_the_blocking_case_is_not_double_reported(self):
        """With the key at its default the existing `budget.cap` warning owns this, and must alone.

        Two findings for one fact is the noise the doctor's cap discipline exists to prevent, and
        the operator would read the same sentence twice in different words.
        """
        from holon.integrity import doctor as doctor_mod
        for _ in range(2):
            self._run(with_result=True)
        self.add(dept="eng")   # a queue behind the ceiling, or there is nothing to report
        self.assertIn(self._dept()["id"], self.k.over_budget(), "blocking: at the ceiling")
        advisory = [f for f in doctor_mod.run(self.k) if f["check"] == "budget.results_advisory"]
        self.assertEqual(advisory, [], "the blocking case is owned by budget.cap")
        caps = [f for f in doctor_mod.run(self.k) if f["check"] == "budget.cap"]
        self.assertTrue(any(d["slug"] in f["message"] for f in caps for d in [self._dept()]),
                        "and budget.cap still names it")

    def test_a_department_override_beats_the_global_setting(self):
        """The key composes with the config hierarchy, and the precedence has a guard.

        An operator's likely first move is to set the dial once, globally, and then exempt the
        one department that must keep its ceiling. If a per-department value did not beat the
        global one, that move would be impossible and the operator would have no way to say it.
        Measured on a real instance while red-teaming the change: global `false` with an
        `executive` override of `true` must leave executive blocking and the rest advisory.
        """
        # The class config already opens [budget], so the global key goes INSIDE that table --
        # a second [budget] header is a TOML error, not an override.
        text = self.home.config_file.read_text().replace(
            "[budget]\n", "[budget]\nresults_cap_blocks = false\n", 1)
        text += "\n[budget.dept.eng]\nresults_cap_blocks = true\n"
        self.home.config_file.write_text(text)
        self.k.config = load_config(self.home)
        self.assertIs(self.k.budget("eng")["results_cap_blocks"], 1,
                      "the per-department value must beat the global one")
        other = next(d["slug"] for d in self.k.org.depts() if d["slug"] != "eng")
        self.assertIs(self.k.budget(other)["results_cap_blocks"], 0,
                      "and every other department keeps the global value")

    def test_the_runaway_ceiling_is_not_affected_either_way(self):
        """The split is not a weakening: attempts and concurrency still block with the key off.

        A department past the ATTEMPT ceiling is spending without delivering -- four crashes
        eating the day is the case `oss-growth` showed on 2026-11-12. Setting the results ceiling
        advisory must not let that through, or the runback bound becomes decorative.
        """
        self._set_budget(results_cap_blocks=False)
        for _ in range(5):
            self._run(with_result=False)
        self.assertEqual(self.k.budget_usage(self._dept()["id"])["results_last_24h"], 0)
        self.assertIn(self._dept()["id"], self.k.over_budget(),
                      "five attempts against a ceiling of five must still stop the department")

    def test_the_attempt_ceiling_still_bounds_a_failure_loop(self):
        """Counting only results would leave a runaway unbounded, so attempts have their own cap.

        The backoff and the concurrency cap bound a single failing task; this bounds the
        department, which is the thing the operator actually configures.
        """
        for _ in range(5):
            self._run(with_result=False)
        use = self.k.budget_usage(self._dept()["id"])
        self.assertEqual(use["results_last_24h"], 0)
        self.assertIn(self._dept()["id"], self.k.over_budget(),
                      "five attempts against a ceiling of five must stop the department")

    def test_a_refusal_names_the_ceiling_that_refused(self):
        """A refusal that says "over its daily run cap (3 of 3)" when the 3 were three crashes
        points at the wrong lever: the operator would raise the cap, and the right move was to
        fix the crash. The refusal must name the number that actually refused."""
        for _ in range(2):
            self._run(with_result=True)
        out = self.k.dispatch(self.hod, "plan")
        self.assertFalse(out.get("dispatched"), "the department is at its ceiling")
        self.assertIn("result", out.get("why", "").lower(),
                      f"the refusal names the ceiling that refused: {out.get('why')!r}")
        self.assertNotIn("run cap", out.get("why", ""),
                         "the old wording pointed at the attempt ceiling, which was not the one")

    def test_a_cap_of_n_permits_exactly_n(self):
        """A cap of n permits n, and not n+1.

        Measured 2026-11-12 on the real kernel: with `>=`, a cap of 3 permitted EXACTLY 3
        results. The audit that prompted this work said `>=` made the cap "a cliff one unit
        wide" and that `>` was the fix -- and `>` would have permitted 4. The comparison was
        right; the claim about it was wrong, and the guard written to prove it had skipped
        itself. So the guard states the contract the operator cares about: n, not n+1.
        """
        dept = self._dept()
        self._run(with_result=True)
        use = self.k.budget_usage(dept["id"])
        self.assertEqual(use["results_last_24h"], 1, "one result delivered")
        self.assertNotIn(dept["id"], self.k.over_budget(),
                         "a department with allowance left is not over it")
        self._run(with_result=True)
        use = self.k.budget_usage(dept["id"])
        self.assertEqual(use["results_last_24h"], 2, "exactly its allowance of two")
        self.assertIn(dept["id"], self.k.over_budget(),
                      "the third result is the one that is NOT allowed: a cap of n permits n")


class TheAOSHasOneRunner(KernelCase):
    """The reboot story is keyed to the AOS, not to one instance id.

    Measured 2026-11-12: the unit's name AND its address both carried the instance id, so there
    was no unit that said "the holon AOS" -- only a unit that said "the runner for one home". A
    new instance got no runner until an operator re-applied, and the old unit stayed ENABLED and
    RUNNING, serving an address nothing asked for. The machine was carrying a second runner unit
    and its account (uid 955) for a retired test home.
    """

    def test_there_is_one_runner_unit_and_it_is_not_named_after_an_instance(self):
        plan = isolation.setup_plan(self.k)
        self.assertEqual(plan["runner_unit"], "holon-runner.service",
                         "one unit, named for the AOS rather than for one instance id")
        self.assertNotIn(self.k.auth.instance_id, plan["runner_unit"],
                         "the unit's name must not carry the instance id")

    def test_the_unit_reads_its_address_at_start(self):
        """The unit does not carry the address: it reads the home it is pointed at.

        Re-pointing the AOS at another home is then a re-apply and a restart, not a new unit
        that runs for ever beside the first.
        """
        plan = isolation.setup_plan(self.k)
        script = plan["root_script"]
        start = next(l for l in script.splitlines() if l.startswith("ExecStart="))
        self.assertNotIn(plan["runner_addr"], start,
                         "the start command must not carry the address: it reads it at start")
        self.assertIn("runner-address", start, "it reads the address the root script recorded")
        self.assertIn("Environment=HOLON_HOME=", script,
                      "the unit must name the home whose address it serves")

    def test_the_agent_can_read_the_address_its_own_unit_reads(self):
        """The runner runs AS THE AGENT, so the address file is a READ the agent must have.

        Measured live 2026-11-13: the root script installed a unit that could not start. The
        address file existed, it was 644, the directory was 755, and the agent still could not
        walk in — because `$HOLON_HOME` is a chain directory, a chain directory carries a
        DEFAULT deny for the agent, the new directory inherited a NAMED `u:<agent>:---`, and a
        named entry is checked before `other::`. Sixteen restarts, every guard green.

        Two halves, and both are required: the REACH names the file (so the plan grants it and
        the deny sweep does not fence it), and the ROOT SCRIPT clears the inherited entry (so
        the unit starts on its first attempt, before any apply has run).

        The reach keeps only paths that EXIST, so the file has to be there — which is why the
        root script writes it before the apply runs, and why the root script's own grant
        matters for the window in between.
        """
        (self.home.root / "isolation").mkdir(parents=True, exist_ok=True)
        (self.home.root / "isolation" / "runner-address").write_text("@holon-runner-test\n")
        plan = isolation.setup_plan(self.k)
        reads = {str(p) for p in plan["reads"]}
        self.assertIn(str(self.home.root / "isolation" / "runner-address"), reads,
                      "the agent's own unit reads this file, so the boundary must name it")
        self.assertIn(str(self.home.root / "isolation"), set(plan["chains"]),
                      "and it must be able to WALK to it: a file the agent cannot reach through "
                      "its directory is a file it cannot read")
        # and the root script clears the inherited named deny on BOTH, because the file is
        # written by root and the unit starts before any ACL apply has run
        script = plan["root_script"]
        agent = plan["agent_user"]
        home = self.home.root
        self.assertIn(f"setfacl -x u:{agent} {home}/isolation", script,
                      "the inherited named deny is removed from the directory")
        self.assertIn(f"setfacl -x u:{agent} {home}/isolation/runner-address", script,
                      "and from the file")
        self.assertIn(f"chmod 0755 {home}/isolation", script)
        self.assertIn(f"chmod 644 {home}/isolation/runner-address", script)

    def test_the_root_script_records_the_address_it_serves(self):
        """The address the kernel asks for and the address the runner serves are one fact.

        The kernel adopts the record when the config is silent (the config always wins), so the
        two cannot drift.
        """
        plan = isolation.setup_plan(self.k)
        script = plan["root_script"]
        self.assertIn("isolation/runner-address", script,
                      "the root script writes the address the unit will read")
        # and the kernel adopts it
        self.home.config_file.write_text(self.pipeline + "\n[isolation]\nagent_user = \"agent\"\n")
        self.k.close()
        self.k = Kernel(self.home)
        (self.home.root / "isolation").mkdir(parents=True, exist_ok=True)
        (self.home.root / "isolation" / "runner-address").write_text("@holon-runner-from-the-record\n")
        self.assertEqual(self.k.isolation["runner"], "@holon-runner-from-the-record",
                         "the kernel asks for the address the runner serves")

    def test_the_root_script_removes_a_retired_instances_unit(self):
        """A retired instance's unit must never stay enabled.

        With one unit, any other `holon-runner*.service` on the machine belongs to an instance
        that is no longer this machine's AOS -- and a leftover that keeps running is serving an
        address nothing asks for. That is the exact state the machine was found in.
        """
        script = isolation.setup_plan(self.k)["root_script"]
        self.assertIn("holon-runner*.service", script, "the script looks for other runner units")
        self.assertIn("systemctl disable --now", script, "and disables them, not merely deletes them")
        self.assertIn("rm -f", script, "and removes the unit file")

    def test_the_script_says_which_units_it_stopped(self):
        """Stopping a unit is an act an operator must see, not a silent side effect."""
        script = isolation.setup_plan(self.k)["root_script"]
        self.assertIn("removing the runner unit of a retired instance", script,
                      "the script names each unit it stops")


class TheAOSAwnsItsLiveness(KernelCase):
    """One question, asked in one place: is the AOS WHOLE?

    The reboot inventory was sound and the AOS did survive a reboot. But nothing ASKED. The
    doctor covers the runner's answer, the broker's reach and the clock's freshness, each on its
    own -- and a reboot that comes back half-up is indistinguishable from one that came back
    whole until a person notices the work stopped.
    """

    def test_the_doctor_asks_whether_the_aos_is_up(self):
        """The question is asked, and the answer names the part that is down.

        A stale clock stamp is the simplest way to make the AOS half-up: the tick stopped
        and everything else is still there. The finding must say so.
        """
        clock = self.home.root / ".clock"
        clock.mkdir(parents=True, exist_ok=True)
        (clock / "last_tick").write_text("1")   # 1970: the clock has been stopped for ever
        found = [f for f in doctor.run(self.k) if f["check"] == "aos.up"]
        self.assertTrue(found, "the doctor must ask the whole question")
        self.assertEqual(found[0]["severity"], "error",
                         "a half-up AOS must reach the Chair, not sit in a warning list")
        self.assertIn("clock", found[0]["message"].lower(),
                      f"the finding names the part that is down: {found[0]['message']}")

    def test_a_fresh_instance_is_not_a_broken_aos(self):
        """An instance that has never ticked has no clock stamp -- and that is not a fault.

        This check failed its own guard on the first run: it called a fresh test instance's
        missing stamp a dead clock, and the healthy-instance test caught it. The same rule
        `heartbeat.stale` follows: only a stamp that EXISTS and is old says the clock stopped.
        """
        found = [f for f in doctor.run(self.k) if f["check"] == "aos.up"]
        self.assertFalse(found, f"an instance that has never run is not a broken AOS: {found}")

    def test_an_empty_board_is_not_a_fault(self):
        """An empty board is not a broken AOS, and a check that called it one would be the next
        instrument that lies. The work part of the question is conditional on there being work."""
        self.k.wconn.execute("UPDATE tasks SET status='done' WHERE stage IS NOT NULL")
        found = [f for f in doctor.run(self.k) if f["check"] == "aos.up"]
        for f in found:
            self.assertNotIn("work is waiting", f["message"],
                             f"an empty board is not a fault: {f['message']}")


    def test_work_nothing_can_dispatch_is_not_an_outage(self):
        """"Work is waiting" is not the same claim as "the estate is failing to dispatch".

        MEASURED LIVE 2026-11-24: 795 ready stages -- 244 held by the circuit breaker and 551 with
        no schedule behind them at all -- and `Incident: doctor reports aos.up` opened **27 times**
        while every mechanism was working. A dispatch is built FROM a schedule, so work with no
        schedule is waiting for an EMPLOYEE to claim it, which is a different mechanism.

        `_dispatchable_backlog` is the rule, extracted so it can be driven; the fixture version of
        this test had to build a schedule, a run, a dispatch and a stage, and spent its budget
        fighting schema constraints instead.
        """
        from holon.integrity.doctor import _dispatchable_backlog
        free, reachable = _dispatchable_backlog(self.k, set())
        self.assertEqual(free, [], "a fresh board has no ready stages at all")
        self.assertEqual(reachable, 0)

        w = self.add("quiet", dept="eng", task_class="demo")
        free, reachable = _dispatchable_backlog(self.k, set())
        # `free` holds TASK ids, and a work's ready stages are task rows of their own
        stages = {r[0] for r in self.k.wconn.execute(
            "SELECT id FROM tasks WHERE coalesce(parent_id, id)=?", (w["id"],))}
        self.assertTrue(stages & set(free), f"the work's ready stage is in the free set: {free}")
        self.assertEqual(reachable, 0, "and nothing dispatches it, so it is not a stall")

        # holding it changes nothing about dispatchability
        free, reachable = _dispatchable_backlog(self.k, {w["id"]})
        self.assertEqual(reachable, 0)

    def test_work_a_reachable_schedule_should_claim_is_counted(self):
        """The other half: the rule must still find work that IS dispatchable.

        A guard that only suppressed everything would pass the test above and be worse than the
        false alarm.
        """
        from holon.integrity.doctor import _dispatchable_backlog
        w = self.add("stalled", dept="eng", task_class="demo")
        self.k.wconn.execute(
            "INSERT INTO schedules (id, kind, cron, enabled, created_at) "
            "VALUES ('sch_q','wake','*/5 * * * *',1,'2026-11-23T00:00:00.000000Z')")
        # a run the schedule claimed, on this work -- which makes THIS work reachable
        self.k.wconn.execute(
            "INSERT INTO runs (id, task_id, kind, status, started_at, ended_at) "
            "VALUES ('run_q1', ?, 'execute', 'succeeded', '2020-01-01T00:00:00.000000Z', "
            "'2020-01-01T00:01:00.000000Z')", (w["id"],))
        self.k.wconn.execute(
            "INSERT INTO schedules (id, kind, cron, enabled, created_at) "
            "VALUES ('sch_q2','wake','*/5 * * * *',1,'2026-11-23T00:00:00.000000Z')")
        self.k.wconn.execute(
            "INSERT INTO dispatches (id, schedule_id, employee_id, stage, spawned_at, finished_at, "
            "outcome, run_id) VALUES ('dsp_q2','sch_q2',?, 'execute', "
            "'2020-01-01T00:00:00.000000Z', '2020-01-01T00:01:00.000000Z','dispatched','run_q1')",
            (self.k.org.head_of(self.k.wconn.execute(
                "SELECT dept_id FROM tasks WHERE id=?", (w["id"],)).fetchone()[0])["id"],))
        free, reachable = _dispatchable_backlog(self.k, set())
        self.assertGreaterEqual(reachable, 1,
                                "work a live schedule has already claimed is dispatchable")

    def test_reachable_unheld_work_reaches_the_chair_as_an_aos_up_error(self):
        """The end-to-end case round 146 tested only at the helper.

        MEASURED 2026-11-24: with a pending peer migration, every tick failed SchemaBehind and the
        newest dispatch sat 3.7 hours old while 795 stages waited. `aos.up` was the check that
        should have named it -- and it had been crying wolf over breaker-held work for days, so the
        real signal read the same as the noise.

        This drives `doctor.run` itself: a stale clock AND ready work reachable from an enabled
        schedule must produce an error naming "work is waiting". If the round-146 fix over-suppresses
        -- going quiet on any board it cannot fully explain -- this fails.
        """
        clock = self.home.root / ".clock"
        clock.mkdir(parents=True, exist_ok=True)
        (clock / "last_tick").write_text("1")   # 1970: the clock has been stopped for ever

        w = self.add("stalled", dept="eng", task_class="demo")
        self.k.wconn.execute(
            "INSERT INTO schedules (id, kind, cron, enabled, created_at) "
            "VALUES ('sch_e2e','wake','*/5 * * * *',1,'2026-11-23T00:00:00.000000Z')")
        self.k.wconn.execute(
            "INSERT INTO runs (id, task_id, kind, status, started_at, ended_at) "
            "VALUES ('run_e2e', ?, 'execute', 'succeeded', '2020-01-01T00:00:00.000000Z', "
            "'2020-01-01T00:01:00.000000Z')", (w["id"],))
        self.k.wconn.execute(
            "INSERT INTO dispatches (id, schedule_id, employee_id, stage, spawned_at, finished_at, "
            "outcome, run_id) VALUES ('dsp_e2e','sch_e2e',?, 'execute', "
            "'2020-01-01T00:00:00.000000Z', '2020-01-01T00:01:00.000000Z','dispatched','run_e2e')",
            (self.k.org.head_of(self.k.wconn.execute(
                "SELECT dept_id FROM tasks WHERE id=?", (w["id"],)).fetchone()[0])["id"],))
        # a fresh ready stage on that work: reachable, unheld, unclaimed
        self.k.work._add_stage(w, "execute", [])

        found = [f for f in doctor.run(self.k) if f["check"] == "aos.up"]
        self.assertTrue(found, "a stall this complete must reach the Chair")
        self.assertTrue(any("work is waiting" in f["message"] for f in found),
                        f"the error must name the work: {[f['message'] for f in found]}")
        self.assertEqual(found[0]["severity"], "error")

    def test_a_breaker_held_stage_is_excluded_from_the_dispatchable_count(self):
        """The held ids come from the breaker, and a held stage must not read as a stall."""
        from holon.integrity.doctor import _dispatchable_backlog
        w = self.add("held", dept="eng", task_class="demo")
        self.k.wconn.execute(
            "INSERT INTO runs (id, task_id, kind, status, started_at, ended_at) "
            "VALUES ('run_h1', ?, 'execute', 'succeeded', '2020-01-01T00:00:00.000000Z', "
            "'2020-01-01T00:01:00.000000Z')", (w["id"],))
        self.k.wconn.execute(
            "INSERT INTO schedules (id, kind, cron, enabled, created_at) "
            "VALUES ('sch_h1','wake','*/5 * * * *',1,'2026-11-23T00:00:00.000000Z')")
        self.k.wconn.execute(
            "INSERT INTO dispatches (id, schedule_id, employee_id, stage, spawned_at, finished_at, "
            "outcome, run_id) VALUES ('dsp_h1','sch_h1',?, 'execute', "
            "'2020-01-01T00:00:00.000000Z', '2020-01-01T00:01:00.000000Z','dispatched','run_h1')",
            (self.k.org.head_of(self.k.wconn.execute(
                "SELECT dept_id FROM tasks WHERE id=?", (w["id"],)).fetchone()[0])["id"],))
        free_live, reachable_live = _dispatchable_backlog(self.k, set())
        # hold the STAGE ids the helper actually returns -- the gate table keys work by task id
        free_held, reachable_held = _dispatchable_backlog(self.k, set(free_live))
        self.assertLess(reachable_held, reachable_live,
                        f"holding the work must remove it from the dispatchable set: "
                        f"{reachable_live} -> {reachable_held}")

    def test_the_tick_does_not_count_a_refusal_as_a_dispatch(self):
        """The heartbeat's own record of what it did counted every refusal as work.

        `dispatch` returns a REFUSAL -- a dict with `dispatched: False` -- and the tick read
        `bool(res)` to decide whether a dispatch had happened. A dict is truthy, so a
        department that was refused (over its ceiling, backing off, smoke-blocked, at its
        concurrency cap) was recorded as a successful dispatch, and the schedule's own
        outcome was recorded as a firing too.

        The schedule's outcome is what the retry logic reads, so this is not a reporting
        nicety: a refused wake counted as a real one.
        """
        s = self.k.schedules.add("wake", "*/15 * * * *", employee_id=self.hod, stage="plan")
        sid = s["id"] if isinstance(s, dict) else s
        self.k.wconn.execute("UPDATE schedules SET next_run_at='2000-01-01T00:00:00.000000Z' WHERE id=?", (sid,))
        out = self.k.tick(foreground=True)
        mine = [f for f in out["fired"] if f.get("schedule") == sid]
        self.assertTrue(mine, "the schedule fired")
        self.assertFalse(mine[0].get("dispatched"),
                         f"a refusal is not a dispatch: {mine[0]}")
        self.assertTrue(mine[0].get("why"), "and it says why")
        row = dict(self.k.wconn.execute("SELECT failure_streak FROM schedules WHERE id=?", (sid,)).fetchone())
        self.assertEqual(row["failure_streak"], 0,
                         "and a refusal is NOT a schedule failure: the wake ran and the dispatch "
                         "answered. Charging a budget pause to the streak would open an incident "
                         "against a wake that did nothing wrong.")


class TheBackupIsACopyAndNotAnIntention(KernelCase):
    """The organisation exists nowhere else, so the backup is the last line of defence.

    Measured live 2026-11-12: `shutil.copytree` FOLLOWS symlinks, and career-pipeline
    carries 12 pooled links of which 11 are DANGLING here — they point into the organism tree
    (`../../../foundations/...`) and the live instance's layout is not that tree. The copy
    raised `shutil.Error`, which is NOT an `OSError`, so the kernel's `except OSError` did
    not catch it: no incident opened, the copy died mid-way, and NO MANIFEST was written. And
    `backups()` filters on a manifest — so the doctor saw ZERO backups, said nothing, and the
    only copy of the organisation had been INCOMPLETE FOR THIRTEEN DAYS with every guard
    reading green.

    This is the audit's own pattern, found in the one place it hurts most.
    """

    def _backup(self):
        from holon.integrity import backup as B
        dest = self.home.root / "backups"
        return B.backup(self.k, str(dest))

    def test_the_dashboard_token_rides_the_backup_and_comes_back(self):
        """A backup that cannot restore the surface is not a backup of the instance.

        The dashboard bot's token is `$HOLON_HOME/telegram.json` -- a top-level FILE, outside
        git by design (AGENTS.md: keys live in the instance). `instance_trees` only carries
        DIRECTORIES, so the token was silently outside every backup: a restore on a new machine
        produced an instance whose digest had nowhere to go, every send failed, and the Chair
        received nothing. Proven by round-trip on the live host 2026-11-18: the token was absent
        from the backup and from the restored instance until this test's change.
        """
        from holon.integrity import backup as B
        import json as _json
        token = self.home.root / "telegram.json"
        token.write_text(_json.dumps({"bot_token": "123:abc"}))
        token.chmod(0o600)

        self._backup()      # once; the copy is found on disk rather than read from a return shape
        copies = sorted((self.home.root / "backups").glob("holon-backup-*"))
        self.assertTrue(copies, "the backup wrote no copy")
        newest = copies[-1]
        carried = newest / "telegram.json"
        self.assertTrue(carried.exists(),
                        "the dashboard token was not carried -- a restored instance cannot reach "
                        "the Chair and nothing in the copy says so")
        self.assertEqual(_json.loads(carried.read_text())["bot_token"], "123:abc")

        # and restore puts it back, at a credential's mode
        from holon.core.paths import Home
        from holon.execution.service import Kernel
        fresh = self.home.root / "restored"
        fresh.mkdir()
        k2 = Kernel(Home(fresh))
        B.restore(k2, newest)
        back = fresh / "telegram.json"
        self.assertTrue(back.exists(), "restore did not put the dashboard token back")
        self.assertEqual(oct(back.stat().st_mode & 0o777), oct(0o600),
                         "a restored credential must be 0600")

    def test_a_dangling_link_does_not_lose_the_backup(self):
        """A link that does not resolve here is a LINK, not a failure.

        It resolves wherever the pool is actually pooled. A backup that cannot resolve it has
        nothing to say about it: it is a fact about the source tree, not a failure of the copy.
        """
        skills = self.home.root / "skills"
        skills.mkdir(parents=True, exist_ok=True)
        (skills / "pooled").symlink_to("../../../somewhere/else")
        out = self._backup()
        self.assertTrue(out["complete"], f"the backup is complete: {out.get('failures')}")
        self.assertEqual(out["failures"], [], "nothing failed")
        manifest = json.loads((Path(out["path"]) / "manifest.json").read_text())
        self.assertTrue(manifest["complete"], "the manifest says so")
        self.assertIn("skills/pooled", manifest["links"],
                      "and the link is carried as a link, listed rather than silently dropped")
        self.assertTrue((Path(out["path"]) / "skills" / "pooled").is_symlink(),
                        "the copy carries the link itself")

    def test_a_manifest_is_always_written(self):
        """A copy that stops half-way is still a copy, and it must SAY so.

        `backups()` counts a directory with a manifest, and the doctor reads the newest one.
        A backup with no manifest is invisible to both -- which is exactly how thirteen days
        of an incomplete copy stayed invisible.
        """
        out = self._backup()
        self.assertTrue((Path(out["path"]) / "manifest.json").exists(),
                        "a backup with no manifest is invisible to the doctor")

    def test_the_doctor_says_when_no_backup_carries_a_manifest(self):
        """Backup directories exist but none of them is a copy: that is worse than no backup.

        It looks like one. The old check read `backups()` -- which filters on a manifest --
        so an instance whose every copy had stopped half-way reported nothing at all.
        """
        dest = self.home.root / "backups" / "holon-backup-20260101T000000"
        dest.mkdir(parents=True)
        (dest / "work.db").write_bytes(b"not a whole backup")
        self.k.config["healing"]["backup_to"] = str(self.home.root / "backups")
        found = [f for f in doctor.run(self.k) if f["check"] == "backup.incomplete"]
        self.assertTrue(found, "a directory with no manifest is not a backup")
        self.assertEqual(found[0]["severity"], "error",
                         "the organisation's only copy being broken must reach the Chair")

    def test_the_doctor_says_when_the_last_backup_was_partial(self):
        """A manifest that records a failure is a finding, not a footnote."""
        dest = self.home.root / "backups"
        d = dest / "holon-backup-20260101T000000"
        d.mkdir(parents=True)
        (d / "manifest.json").write_text(json.dumps({
            "instance_id": "x", "created_at": "2026-01-01T00:00:00.000000Z", "trees": [],
            "files": {}, "complete": False,
            "failures": [{"tree": "departments/career-pipeline", "error": "dangling symlink"}]}))
        self.k.config["healing"]["backup_to"] = str(dest)
        found = [f for f in doctor.run(self.k) if f["check"] == "backup.partial"]
        self.assertTrue(found, "a partial backup is a finding")
        self.assertEqual(found[0]["severity"], "error")
        self.assertIn("career-pipeline", found[0]["message"], "and it names what was left behind")


    def test_the_doctor_says_when_the_last_copy_is_stale(self):
        """`settings.backup_ts` records the last ATTEMPT, not the last COPY.

        It is written BEFORE the copy, so a backup that failed still looked fresh for a day --
        and for thirteen days the doctor had no question to ask about it at all. The age of
        the manifest is the age of the organisation's last real copy, and that is the fact
        that matters: the organisation exists nowhere else.
        """
        dest = self.home.root / "backups"
        d = dest / "holon-backup-20260101T000000"
        d.mkdir(parents=True)
        (d / "manifest.json").write_text(json.dumps({
            "instance_id": "x", "created_at": "2026-01-01T00:00:00.000000Z", "trees": [],
            "files": {}, "complete": True, "failures": []}))
        self.k.config["healing"]["backup_to"] = str(dest)
        self.k.config["healing"]["backup_every_h"] = 24
        found = [f for f in doctor.run(self.k) if f["check"] == "backup.stale"]
        self.assertTrue(found, "a copy that is thirteen days old is a finding")
        self.assertEqual(found[0]["severity"], "error",
                         "the organisation's only copy being stale must reach the Chair")
        self.assertIn("20260101", found[0]["message"], "and it names the copy it is reading")

    def test_the_doctor_asks_about_the_last_complete_copy_not_the_last_manifest(self):
        """The age is the age of the newest COMPLETE copy, not of the newest manifest.

        Measured 2026-11-13: the check read `latest[-1]` -- the newest directory that carries
        a manifest, complete or not. Under the new backup code a failed tree still writes a
        manifest, so an instance whose daily backup partially fails for thirteen days has a
        fresh `latest[-1]` every single day -- and the thirteen-day detector never fires: the
        exact failure mode this check exists for, running under the code that was supposed to
        end it.
        """
        dest = self.home.root / "backups"
        old = dest / "holon-backup-20260101T000000"
        old.mkdir(parents=True)
        (old / "manifest.json").write_text(json.dumps({
            "instance_id": "x", "created_at": "2026-01-01T00:00:00.000000Z", "trees": [],
            "files": {}, "complete": True, "failures": []}))
        new = dest / "holon-backup-20260113T000000"
        new.mkdir(parents=True)
        (new / "manifest.json").write_text(json.dumps({
            "instance_id": "x", "created_at": now(), "trees": [],
            "files": {}, "complete": False,
            "failures": [{"tree": "departments/career-pipeline", "error": "dangling symlink"}]}))
        self.k.config["healing"]["backup_to"] = str(dest)
        self.k.config["healing"]["backup_every_h"] = 24
        found = [f for f in doctor.run(self.k) if f["check"] == "backup.stale"]
        self.assertTrue(found, "the last COMPLETE copy is old -- that is the fact that matters")
        self.assertIn("20260101", found[0]["message"], "and it names the copy it is reading")

    def test_a_fresh_complete_copy_is_not_stale(self):
        """The other half: a copy taken this minute is not a finding."""
        dest = self.home.root / "backups"
        out = self._backup()
        self.k.config["healing"]["backup_to"] = str(dest)
        self.k.config["healing"]["backup_every_h"] = 24
        found = [f for f in doctor.run(self.k) if f["check"] == "backup.stale"]
        self.assertFalse(found, f"a copy taken now is not stale: {found}")

    def test_a_restore_carries_a_dangling_link_as_a_link(self):
        """The restore half of the link rule, and it is the half that destroys data.

        The backup was taught to carry a link AS a link (the copy died on eleven dangling
        pooled links for thirteen days). The restore was not: `shutil.copytree` FOLLOWS links
        by default, so a link that does not resolve here raised `shutil.Error` inside the
        restore -- and the restore had already replaced work.db by then.
        """
        from holon.integrity import backup as B
        skills = self.home.root / "skills"
        skills.mkdir(parents=True, exist_ok=True)
        (skills / "pooled").symlink_to("../../../somewhere/else")
        out = self._backup()
        # the instance's own tree still has the link; remove the target so the link dangles
        (skills / "pooled").unlink()
        (skills / "pooled").symlink_to("../../../somewhere/else")
        B.restore(self.k, out["path"])
        self.assertTrue((skills / "pooled").is_symlink(),
                        "a pooled link is carried as a link -- it resolves wherever the pool is")

    def test_a_restore_of_a_partial_backup_says_which_tree_is_not_from_the_backup(self):
        """The manifest says the copy was incomplete, and the restore said nothing.

        Measured 2026-11-13: a backup whose `skills` tree could not be copied recorded
        `complete: false` with the failure named, and `restore` returned
        `{'restored_from': ..., 'instance_id': ...}` -- success, for a copy that was missing a
        tree. The tree that failed keeps its LIVE copy (it was never carried, so it was never
        replaced), so the instance is a mix of two timelines and the operator believes it is
        whole. It is a REPORT, not a refusal: refusing would leave the operator with no restore
        at all, and the backup is the last line of defence.
        """
        from holon.integrity import backup as B
        kb = self.home.root / "kb"
        kb.mkdir(parents=True, exist_ok=True)
        (kb / "x.md").write_text("x")
        os.chmod(kb, 0o000)          # a tree the copy cannot read
        try:
            out = self._backup()
        finally:
            os.chmod(kb, 0o700)
        self.assertFalse(out["complete"], f"the backup is partial: {out.get('failures')}")
        r = B.restore(self.k, out["path"])
        self.assertTrue(r.get("partial"), f"the restore says the backup was partial: {r}")
        self.assertTrue(any(f.get("tree") == "kb" for f in r.get("failures") or []),
                        f"and it names the tree: {r.get('failures')}")

    def test_the_restore_command_says_the_backup_was_partial(self):
        """The operator reads the COMMAND, not the return value.

        `holon restore` printed "restored from ...; run `holon doctor`" for a backup that was
        missing a tree -- the one sentence that would have told the operator the instance is a
        mix of two timelines.
        """
        import contextlib
        import io
        from holon import cli
        from holon.integrity import backup as B
        kb = self.home.root / "kb"
        kb.mkdir(parents=True, exist_ok=True)
        (kb / "x.md").write_text("x")
        os.chmod(kb, 0o000)
        try:
            out = self._backup()
        finally:
            os.chmod(kb, 0o700)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            cli.main(["--home", str(self.home.root), "restore", out["path"], "--force"])
        text = buf.getvalue()
        self.assertIn("PARTIAL", text, f"the command says the copy was partial: {text[:200]}")
        self.assertIn("kb", text, "and names the tree that is not from the backup")

    def test_a_restore_that_cannot_carry_a_tree_leaves_the_databases_alone(self):
        """The order is the fix: the TREES come first, the DATABASES last.

        Measured 2026-11-13: the restore copied the databases first, then the trees -- and a
        tree that could not be copied raised `shutil.Error` AFTER work.db had been replaced.
        The instance ended a mix of the backup's databases and the live trees, the work made
        since that backup was gone, and the raise said nothing about the databases at all.
        """
        import shutil
        from holon.integrity import backup as B
        out = self._backup()
        # work created AFTER the backup: a replaced work.db loses it
        w = self.k.work.add_work("made after the backup", "and after")
        # the tree cannot be copied: the destination is not a directory. `config` is a tree
        # the backup really carries (the manifest names it), so the restore really reaches it.
        config = self.home.root / "config"
        if config.is_dir():
            shutil.rmtree(config)
        config.write_text("not a tree")
        with self.assertRaises(Exception, msg="a tree that cannot be copied must say so"):
            B.restore(self.k, out["path"])
        rows = self.k.wconn.execute("SELECT count(*) FROM tasks WHERE id=?", (w["id"],)).fetchone()[0]
        self.assertEqual(rows, 1,
                         "the databases were not replaced, so the work made since the backup is intact")


class TheLedgerIsKeptOnPurpose(KernelCase):
    """The dispatch ledger grows without bound, and the thing that bounds it must not be
    able to delete the evidence the liveness check reads.

    Measured live 2026-11-12: 440 rows in two and a half hours, so ~1.5M a year on the one
    machine whose job is to hold the organisation's history. `holon gc` pruned run
    directories and old messages and never mentioned this table -- the one that answers
    "what are the agents doing".
    """

    def _dispatch(self, age_days: float = 0.0) -> str:
        from holon.core.vocab import DISPATCH_OUTCOMES
        import holon.execution.service as svc
        did = svc.new_id("dispatch")
        stamp = (datetime.now(timezone.utc) - timedelta(days=age_days)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        with write_txn(self.k.wconn):
            self.k.wconn.execute(
                "INSERT INTO dispatches (id, schedule_id, employee_id, stage, spawned_at, outcome, finished_at) "
                "VALUES (?,?,?,?,?,?,?)", (did, None, None, "research", stamp, DISPATCH_OUTCOMES[0], stamp))
        return did

    def test_the_ledger_is_kept_until_a_window_is_named(self):
        """Off by default: a window nobody has sized must not delete what the ledger is."""
        from holon.integrity import gc
        old = self._dispatch(age_days=40)
        self.k.config["retention"]["dispatches_days"] = 0
        p = gc.plan(self.k)
        self.assertEqual(p["dispatches_days"], 0)
        self.assertEqual(p["dispatches"], 0, "with no window, nothing is collected")
        self.assertTrue(self.k.wconn.execute(
            "SELECT 1 FROM dispatches WHERE id=?", (old,)).fetchone(),
            "and the row is still there")

    def test_a_named_window_collects_only_what_is_older_than_it(self):
        from holon.integrity import gc
        old = self._dispatch(age_days=40)
        new = self._dispatch(age_days=0)
        self.k.config["retention"]["dispatches_days"] = 7
        p = gc.plan(self.k)
        self.assertEqual(p["dispatches"], 1, "only the old row is in the window")
        # and the collection keeps the recent one, which the liveness check reads
        gc.apply(self.k, p, force=True)
        self.assertFalse(self.k.wconn.execute(
            "SELECT 1 FROM dispatches WHERE id=?", (old,)).fetchone(),
            "the old row is gone")
        self.assertTrue(self.k.wconn.execute(
            "SELECT 1 FROM dispatches WHERE id=?", (new,)).fetchone(),
            "and the recent row is still there: it is what the crash check reads")


class AStageOfAClosedWorkIsNotClaimable(KernelCase):
    """A stage whose work is closed is not work.

    Measured on the live instance (2026-11-13): **746 claimable stages belonged to works that
    were `done`, `failed` or `cancelled`**, and the FIRST row the claim query returned -- priority
    1, oldest first, and there was no priority-0 stage at all -- was a `research` stage on an
    incident closed eight days earlier. An agent that woke spent a whole body session (~173K input
    tokens) on work that was already over, and the real work behind 746 dead entries waited behind
    them.

    Two causes, both fixed here: the kernel's two incident-closure paths closed the work with
    `Work._set`, which writes the work's status and touches no stage -- the repo's own `Work._finish`
    is the path that sweeps a closing work's live stages, and its comment says a stage left ready
    on a terminal work "is still claimable, and this loop is the only thing that stops it"; and the
    claim query never asked whether the parent was live.
    """

    def _first_stage(self, work_id):
        stages = self.k.work.stages(work_id)
        self.assertTrue(stages, "the fixture must have a stage, or this proves nothing")
        return stages[0]

    def test_a_closed_incident_leaves_no_claimable_stage(self):
        """The kernel's own incident sweep must close the work AND the stage it was waiting on."""
        inc = self.k._incident("Incident: doctor reports drift.example", "doctor reports drift.example")["incident"]
        stage = self._first_stage(inc)
        self.assertEqual(stage["status"], "ready", "the incident's own stage is ready before the sweep")
        closed = self.k._resolve_incidents(set())
        self.assertEqual(len(closed), 1, "the fixture must reach the sweep, or this proves nothing")
        self.assertEqual(self.k.work.get(stage["id"])["status"], "cancelled",
                         "the sweep closed the work but left its stage ready: a body may claim it, "
                         "and everything it produces lands on a closed work")
        self.assertIsNone(self.k.claim(stage["stage"], self.hod),
                          "no stage of a closed work is claimable")

    def test_a_stage_whose_work_is_closed_is_never_claimed(self):
        """The claim itself must ask whether the WORK is live, whatever route leaves the stage behind.

        The sweep is not the only way a stage can outlive its work: a crash between the close and
        the sweep, a route that writes the status directly, a restore from a backup taken mid-close.
        So the claim query carries the condition too, and this guard leaves the stage ready on
        purpose to prove the query -- not the sweep -- is what refuses it.
        """
        work = self.add(dept="eng")
        stage = self._first_stage(work["id"])
        self.assertIsNotNone(self.k.claim(stage["stage"], self.hod, task_id=work["id"]),
                             "the stage is claimable while the work is open")
        self.k.wconn.execute("UPDATE tasks SET status='done' WHERE id=?", (work["id"],))
        self.k.wconn.execute("UPDATE tasks SET status='ready' WHERE id=?", (stage["id"],))
        self.assertIsNone(self.k.claim(stage["stage"], self.hod),
                          "a stage whose work is closed is claimable: a body would be woken for "
                          "work that produces nothing")

    def test_a_claimed_stage_the_reaper_closes_has_its_run_closed_too(self):
        """A reaped stage with a body in it must not leave the run dangling (2026-11-14).

        `sweep_orphans` selected `ready` and `claimed` alike and cancelled both with `_set`, which
        writes the stage's status and touches no run. A body mid-flight then meets
        `_begin_submit`'s "not claimed" refusal and loses its session, and `sweep_leases` -- which
        resets nodes still `claimed` -- no longer sees it, so the run is recorded as a timeout: the
        loss is charged to the harness rather than to the reaper that caused it.
        """
        work = self.add(dept="eng")
        stage = self._first_stage(work["id"])
        run = self.k.claim(stage["stage"], self.hod)
        self.assertEqual(run.run["status"], "running", "the fixture must have a body in flight")
        # the work closes under the body: the shape a `_set`-only closure leaves behind
        self.k.wconn.execute("UPDATE tasks SET status='done' WHERE id=?", (work["id"],))
        swept = self.k.work.sweep_orphans()
        self.assertIn(stage["id"], {r["task"] for r in swept},
                      "the reaper must still reap a claimed stage on a closed work")
        self.assertEqual(self.k.work.get(stage["id"])["status"], "cancelled")
        closed = self.k.wconn.execute("SELECT status FROM runs WHERE id=?",
                                      (run.run["id"],)).fetchone()[0]
        self.assertEqual(closed, "abandoned",
                         "the run was left running: its body loses the session and the loss is "
                         "recorded as a timeout")

    def test_a_retro_on_a_failed_work_is_still_claimable(self):
        """The one stage that CANNOT land is the one that exists to say why (2026-11-14).

        `_finish` preserves a retro on a `done` or `failed` work on purpose: the review of a
        failure has to survive the failure. Then `cd8092e` taught the claim query that a closed
        parent is dead, and `sweep_orphans` cancelled every stage of a closed parent alike -- so
        the review of a failure was cancelled by the machinery that was supposed to survive it.

        Measured live: 8 failed works carried a retro child, all 8 cancelled, and zero retro runs
        existed on any failed parent. The loop that turns a failure into a lesson had never once
        run on a failure.

        `cancelled` stays dead: the Chair stopped the work, and there is no result to review.
        """
        work = self.add(dept="eng")
        self.k.wconn.execute("UPDATE tasks SET status='failed' WHERE id=?", (work["id"],))
        retro = self.k.work.add_retro(work["id"], "why it failed")
        self.k.wconn.execute("UPDATE tasks SET status='ready' WHERE id=?", (retro["id"],))
        steward = self.k.org.hire(name="Re", title="Reviewer", dept="eng", job_description=JD,
                                  roles=["steward"], driver="fake", reason="the review",
                                  status="active")["id"]
        self.assertIsNotNone(self.k.claim("retro", steward),
                             "a failed work's retro is claimable: it is the review of that failure")
        self.k.wconn.execute("UPDATE tasks SET status='ready' WHERE id=?", (retro["id"],))
        swept = {r["task"] for r in self.k.work.sweep_orphans()}
        self.assertNotIn(retro["id"], swept,
                         "the reaper cancelled the review of a failure: the one stage whose whole "
                         "purpose is a closed parent")
        self.assertEqual(self.k.work.get(retro["id"])["status"], "ready",
                         "and the retro is still there to be claimed")

    def test_a_retro_on_a_cancelled_work_is_still_dead(self):
        """The other half: a work the Chair stopped has nothing to review."""
        work = self.add(dept="eng")
        self.k.wconn.execute("UPDATE tasks SET status='cancelled' WHERE id=?", (work["id"],))
        retro = self.k.work.add_retro(work["id"], "why it was stopped")
        self.k.wconn.execute("UPDATE tasks SET status='ready' WHERE id=?", (retro["id"],))
        steward = self.k.org.hire(name="Re", title="Reviewer", dept="eng", job_description=JD,
                                  roles=["steward"], driver="fake", reason="the review",
                                  status="active")["id"]
        self.k.wconn.execute("UPDATE tasks SET status='ready' WHERE id=?", (retro["id"],))
        self.assertIsNone(self.k.claim("retro", steward),
                          "a cancelled work's retro is not work: nothing was allowed to finish")
        swept = {r["task"] for r in self.k.work.sweep_orphans()}
        self.assertIn(retro["id"], swept,
                      "the reaper closes a retro whose work was cancelled")

    def test_the_doctor_names_a_stage_whose_work_is_closed(self):
        """The backstop: a route that leaves the residue is a finding, not a silence."""
        work = self.add(dept="eng")
        stage = self._first_stage(work["id"])
        self.k.wconn.execute("UPDATE tasks SET status='done' WHERE id=?", (work["id"],))
        self.k.wconn.execute("UPDATE tasks SET status='ready' WHERE id=?", (stage["id"],))
        found = [f for f in doctor.run(self.k) if f["check"] == "graph.stage_dead"]
        self.assertTrue(found, "doctor is silent about a claimable stage on a closed work")


class ADepartmentIsRemovedThroughItsOnlyDoor(KernelCase):
    """A department is a head, a staff, a scope and its work -- not a row.

    `dept remove` is the only door, it is Chair-only, and it refuses a department that still holds
    any of those things unless the Chair says the leftovers are intended. The three tests are the
    three ways it can lie: reach it from the wrong principal, delete a live department, and leave the
    scope behind.
    """

    def test_an_employee_cannot_remove_a_department(self):
        """The autonomous-workflow gate: an agent cannot do this on its own judgement."""
        from types import SimpleNamespace as N
        from holon.cli import _allowed, manifest
        cmd = [c for c in manifest() if c["command"] == "dept remove"][0]
        c = N(actor=cmd["actor"], path=tuple(cmd["command"].split()))
        self.assertTrue(_allowed(c, N(kind="chair")))
        self.assertFalse(_allowed(c, N(kind="employee")),
                         "an employee principal must not reach dept remove")
        self.assertFalse(_allowed(c, N(kind="intake")))

    def test_a_department_that_still_holds_people_refuses(self):
        with self.assertRaises(Exception) as e:
            self.k.org.remove_dept("eng", "a probe")
        self.assertIn("not empty", str(e.exception))
        self.assertIn("live_employees", str(e.exception),
                      "the refusal must name what would be orphaned")

    def test_removal_is_a_close_with_the_reason_recorded(self):
        out = self.k.org.remove_dept("eng", "the probe is over", force=True)
        self.assertTrue(out["removed"])
        d = self.k.org.dept("eng")
        self.assertEqual(d["status"], "closed",
                         "the column's CHECK allows active|closed only; removal is a close")
        ev = self.k.wconn.execute(
            "SELECT count(*) FROM events WHERE entity='dept' AND to_status='removed'"
        ).fetchone()[0]
        self.assertEqual(ev, 1, "the removal is recorded on the event, not only in the row")


class TheDoctorGatesOnWhatIsBrokenNotOnTheBacklog(KernelCase):
    """A gate that fails for a backlog is a gate nobody reads.

    Measured 2026-11-14: the doctor exited 1 with 27 problems, of which 1 was broken now (a declared
    route whose binary is missing) and 26 were work to do (18 undeclared executables, 8 open fences).
    It is the DAILY gate, and the healing config opens an incident at 3 consecutive schedule failures
    -- so it would have paged the operator every three days for a to-do list, which is how an operator
    learns to ignore pages. The backlog is still printed; it just does not wake anyone.
    """

    def test_the_backlog_is_not_a_gate(self):
        from holon.cli import _DOCTOR_BACKLOG
        self.assertIn("capability.undeclared", _DOCTOR_BACKLOG)
        self.assertIn("bylaws.fence", _DOCTOR_BACKLOG)
        # a dead route is broken NOW: a department is offered a route it cannot run
        self.assertNotIn("bylaws.command", _DOCTOR_BACKLOG)

    def test_a_broken_route_still_fails_the_gate(self):
        """The split must not weaken the gate: a declared route that cannot run is a real failure."""
        from holon.cli import _DOCTOR_BACKLOG
        self.assertNotIn("bylaws.command", _DOCTOR_BACKLOG,
                         "a route whose command does not resolve must still fail the doctor")
        self.assertNotIn("coupling.unavailable", _DOCTOR_BACKLOG)

    def test_the_two_health_surfaces_speak_one_id_set(self):
        """`lint` and `capability doctor` must name the same finding the same way.

        Both ask the same three questions of `units.py`'s three functions -- a route that cannot
        run, a tool that exists and nothing declares, a department with no command fence -- and
        they emitted two different id sets for them: `bylaws.command` / `capability.undeclared` /
        `bylaws.fence` here, `route.dead` / `cap.undeclared` / `fence.open` there. Measured on the
        live instance: 18 undeclared capabilities, identical file sets under both spellings, so an
        agent that grepped one surface for the other's id found nothing on the one finding that
        tells it a tool it needs is undeclared.

        Asserted against lint's own ids, because those are what a FAILED gate prints and what a
        reader of one searches for.
        """
        from holon.cli import _DOCTOR_BACKLOG
        lint_ids = {"bylaws.command", "capability.undeclared", "bylaws.fence"}
        self.assertTrue(_DOCTOR_BACKLOG <= lint_ids,
                        f"a doctor backlog id is not a lint id: {_DOCTOR_BACKLOG - lint_ids}")
        # and the doctor must not claim a backlog id for a finding lint treats as broken now
        self.assertFalse(_DOCTOR_BACKLOG & {"bylaws.command", "coupling.unavailable"})


class ADueWakeWithNothingToClaimRunsNoDriver(KernelCase):
    """B4 (H28): the claim-first order, pinned. Audit V3, 2026-11-18.

    The property: a wake that fires with nothing to claim records a REFUSED dispatch and runs **no**
    driver. `_dispatch` claims first and returns on `claimed is None`; the row is the evidence, the
    skipped body is the saving. The sibling test in `ADispatchOutcomeIsARow` pins the row; this one
    pins the *other* half, because a refactor that moved `run_driver` above the claim would still
    produce a row and would still look healthy -- while paying for a body on every empty tick.

    Mutation-verified: moving the `run_driver` call above the claim fails this test.
    """

    def test_an_empty_queue_costs_a_row_and_not_a_body(self):
        emp = next(e for e in self.k.org.employees() if e["stages"])
        stage = sorted(emp["stages"])[0]

        calls: list[tuple] = []
        real = self.k.run_driver
        self.k.run_driver = lambda *a, **kw: calls.append(a)      # spy: any body is a failure
        try:
            out = self.k.dispatch(emp["id"], stage)
        finally:
            self.k.run_driver = real

        self.assertIsNotNone(out, "a dispatch returns a refusal, not None")
        self.assertFalse(out.get("dispatched"))
        self.assertEqual(calls, [], "a body ran with nothing to claim")

        row = self.k.wconn.execute(
            "SELECT * FROM dispatches ORDER BY spawned_at DESC LIMIT 1").fetchone()
        self.assertEqual(row["outcome"], "refused", "the empty tick must leave a row saying so")
        self.assertTrue(row["why"], "and the row says why")


class AnIncidentAboutRunsThatCannotFailAgainIsClosedCase(KernelCase):
    """An incident nothing can resolve is an incident nobody reads -- but a FAILED work is a record.

    CORRECTED IN ROUND 95, AND THE FIRST VERSION WAS WRONG IN A WAY WORTH RECORDING. This sweep was
    written reading `status in vocab.TERMINAL`, which includes `failed`. The generator deliberately
    opens an incident for a work that ended `failed` with two or more failed runs ("a command that
    fails every night ended its work `failed` and told nobody"), so the sweep closed 91 incidents on
    the live instance at 04:15 and the generator re-opened 84 of them at 04:42 -- because the work was
    still `failed` and still met its own condition. Closing an incident whose cause the generator
    keeps re-finding is not a repair, it is a loop, and it made the board worse.

    A work that ended `failed` is a record someone must read. A work that ended `done` or
    `cancelled`, or is gone, is a condition that no longer exists. Only the second kind is this
    sweep's to close.
    """

    def _fixture(self, work_status):
        """A work in `work_status` (None = still open) and an incident naming it."""
        wid = self.k.work.add_work("fixture: a stuck work", "fixture", dept="eng",
                                   source="kernel", requested_by="kernel")["id"]
        if work_status:
            self.k.work._set(wid, work_status, "fixture")
        inc = self.k._incident(f"Incident: runs keep failing on {wid}", "runs keep failing")
        self.assertIsNotNone(inc, "the fixture must create the incident, or this proves nothing")
        return wid, inc["incident"]

    def test_a_done_work_closes_its_run_failure_incident(self):
        wid, inc = self._fixture("done")
        closed = self.k._resolve_run_failure_incidents()
        self.assertEqual(len(closed), 1, "the fixture must reach the sweep, or this proves nothing")
        self.assertEqual(self.k.work.get(inc)["status"], "done")

    def test_a_cancelled_work_closes_its_run_failure_incident(self):
        wid, inc = self._fixture("cancelled")
        self.assertEqual(len(self.k._resolve_run_failure_incidents()), 1)
        self.assertEqual(self.k.work.get(inc)["status"], "done")

    def test_a_failed_work_keeps_its_incident(self):
        """The correction. `failed` is a record, not an obsolete condition: the generator opens an
        incident for it on purpose, and a sweep that closed it would be re-opened on the next pass."""
        wid, inc = self._fixture("failed")
        self.assertEqual(self.k._resolve_run_failure_incidents(), [],
                         "a failed work's incident is the record of that failure")
        self.assertNotEqual(self.k.work.get(inc)["status"], "done")

    def test_a_live_work_keeps_its_incident(self):
        wid, inc = self._fixture(None)
        self.assertEqual(self.k._resolve_run_failure_incidents(), [])
        self.assertNotEqual(self.k.work.get(inc)["status"], "done")

    def test_the_close_is_hash_chained_and_names_its_reason(self):
        wid, inc = self._fixture("done")
        self.k._resolve_run_failure_incidents()
        ev = self.k.wconn.execute(
            "SELECT actor, to_status, note FROM events WHERE entity_id=? AND to_status='done'",
            (inc,)).fetchall()
        self.assertEqual(len(ev), 1, "the close must be an event, not only a row")
        self.assertEqual(ev[0]["actor"], "kernel",
                         "a kernel close recorded as the Chair's is the 2026-11-04 defect")
        self.assertIn("no run is left to fail", ev[0]["note"])


class ARefusalInTheChildWritesTheSkipCase(KernelCase):
    """The broker does not dispatch: it SPAWNS. A `skipped:` event written only in the tick's
    foreground branch is never written in production, because `foreground=False` means the tick
    hands the dispatch to `holon dispatch`, and THIS child decides and records the refusal.

    MEASURED 2026-11-24: 118 refused wakes after the broker restarted with the foreground branch
    in place, and 0 `skipped:` events. The doctor's `schedule.skipping` counts those events, so
    the stall it exists to report stayed invisible on the one path that runs unattended -- the
    round-165 defect, fixed in the wrong half.

    The guard runs the real `main()`, because calling the handler directly is what let the first
    fix pass its own tests while the estate stayed blind.
    """

    def _cli(self, *argv):
        import io, json
        from contextlib import redirect_stderr, redirect_stdout
        from holon import cli
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            cli.main(["--home", str(self.home.root), "dispatch", *argv])
        try:
            return json.loads(out.getvalue())
        except json.JSONDecodeError:
            return {}

    def _stalled_wake(self):
        """An ACTIVE employee with nothing to claim, because that is the only refusal the child can
        reach. A `paused` employee is caught by the TICK's own status check before it ever spawns
        this child, and raises TransactionError inside it -- so the first fixture tested a path the
        broker does not take, and the guard failed as `TransitionError: employee ... is paused`."""
        k = self.k
        emp = k.org.hire(name="Child Body", title="engineer", dept="eng",
                        job_description="x", roles=["executor"], driver="fake",
                        reason="fixture")["id"]
        k.wconn.execute("UPDATE employees SET status='active' WHERE id=?", (emp,))
        sid = k.schedules.add("wake", "*/5 * * * *", employee_id=emp, stage="execute")["id"]
        k.wconn.commit()
        return emp, sid

    def test_the_child_refusal_records_a_skipped_event(self):
        emp, sid = self._stalled_wake()
        before = self.k.wconn.execute(
            "SELECT count(*) FROM events WHERE entity='schedule' AND entity_id=? "
            "AND note LIKE 'skipped: %'", (sid,)).fetchone()[0]
        self._cli("--as", emp, "--stage", "execute", "--schedule", sid,
                  "--dispatch-id", "dsp_child")
        after = self.k.wconn.execute(
            "SELECT count(*) FROM events WHERE entity='schedule' AND entity_id=? "
            "AND note LIKE 'skipped: %'", (sid,)).fetchone()[0]
        self.assertGreater(after, before,
                           "a refusal taken by the dispatch child must record the skip")

    def test_a_successful_child_records_no_skip(self):
        """The other half: a dispatch that runs is not a stall, and must not write one.

        A `execute`-stage wake with no execute work on the board is REFUSED ("no claimable work"),
        which is a stall and not a dispatch -- so proving the negative needs an employee woken for
        a stage that HAS claimable work. `add()` leaves a ready `plan` stage, so the body woken for
        `plan` is the one that actually claims.
        """
        emp = self.k.org.hire(name="Live Child", title="engineer", dept="eng",
                              job_description="x", roles=["planner"], driver="fake",
                              reason="fixture")["id"]
        self.k.wconn.execute("UPDATE employees SET status='active' WHERE id=?", (emp,))
        self.add(dept="eng", task_class="demo")   # a ready plan stage
        sid = self.k.schedules.add("wake", "*/5 * * * *", employee_id=emp, stage="plan")["id"]
        self.k.wconn.commit()
        before = self.k.wconn.execute(
            "SELECT count(*) FROM events WHERE entity='schedule' AND entity_id=? "
            "AND note LIKE 'skipped: %'", (sid,)).fetchone()[0]
        self._cli("--as", emp, "--stage", "plan", "--schedule", sid,
                  "--dispatch-id", "dsp_live")
        after = self.k.wconn.execute(
            "SELECT count(*) FROM events WHERE entity='schedule' AND entity_id=? "
            "AND note LIKE 'skipped: %'", (sid,)).fetchone()[0]
        self.assertEqual(before, after, "a dispatch that happened is not a stall")


class TheBackupStampsAfterItCopies(KernelCase):
    """A5: `backup_ts` must record a COPY, not an attempt.

    THE DEFECT. `_backup` writes `backup_ts` in its own transaction and only then calls
    `backup.backup()`. A copy that fails -- disk, permissions, `shutil.Error` -- leaves the stamp
    advanced, and the gate at the top of the method then suppresses every retry for
    `backup_every_h`, which is 24 hours by default. The incident is opened, so the operator hears
    about it, and the next attempt is a day away.

    WHY THE EXISTING GUARD DID NOT CATCH IT. `test_the_doctor_says_when_the_last_copy_is_stale`
    already documents that the stamp "records the last ATTEMPT, not the last COPY" -- and then
    compensates for it downstream, by having the doctor read the newest COMPLETE manifest instead.
    That is a reader working around a writer that records the wrong fact, which is the shape this
    repository keeps finding: the compensation is real, and the writer is still wrong. Two
    mechanisms now answer "when did we last copy", and the one that gates the retry is the wrong
    one.

    `_keys_gc` and `_lint_health` both stamp AFTER the work. This is the odd one out.
    """

    def _stamp(self):
        row = self.k.wconn.execute(
            "SELECT value FROM settings WHERE key='backup_ts'").fetchone()
        return row["value"] if row else None

    def test_a_failed_copy_does_not_advance_the_stamp(self):
        """The whole defect in one assertion: the retry must not be suppressed."""
        import holon.integrity.backup as backup_mod
        self.k.config["healing"]["backup_every_h"] = 24
        self.k.config["healing"]["backup_to"] = str(self.home.root / "backups")
        before = self._stamp()
        saved = backup_mod.backup
        backup_mod.backup = lambda *a, **kw: (_ for _ in ()).throw(OSError("disk full"))
        try:
            out = self.k._backup()
        finally:
            backup_mod.backup = saved
        self.assertEqual(before, self._stamp(),
                         "a copy that failed must leave the stamp where it was")
        # the incident is opened, and the return value is its work row -- a dict with an id
        self.assertTrue(any(r.get("incident") for r in out if isinstance(r, dict)),
                        f"and it must still open the incident (got {out!r})")

    def test_a_successful_copy_advances_the_stamp(self):
        """The other direction: the gate must still see a real copy."""
        self.k.config["healing"]["backup_every_h"] = 24
        self.k.config["healing"]["backup_to"] = str(self.home.root / "backups")
        self.k._backup()
        self.assertIsNotNone(self._stamp(), "a copy that worked records that it did")

    def test_the_stamp_is_written_after_the_copy(self):
        """A source-level guard, because both orders pass when the copy succeeds.

        The defect is only observable on the failure path, and a behavioural test that makes the
        copy fail is at the mercy of the filesystem. The ORDER is the contract, so it is asserted
        on the source: the stamp's INSERT must come after the call that copies.
        """
        import inspect
        src = inspect.getsource(self.k._backup)
        # the WRITE, not the gate's read at the top of the method -- the first `backup_ts` in the
        # source is `_setting("backup_ts")`, which is the read that decides whether to run at all
        stamp = src.index("INSERT OR REPLACE INTO settings VALUES ('backup_ts'")
        copy = src.index("backup.backup(")
        self.assertGreater(stamp, copy,
                           "the stamp is written before the copy, so a failed copy looks fresh")



class AFileTheBackupCannotReadDoesNotFailTheTree(unittest.TestCase):
    """MEASURED LIVE 2026-11-26: the last backup (`holon-backup-20261126T195231`) carried
    **34,610 files** and reported `backup.partial` — "could not carry everything: adapters" —
    because `shutil.copytree` raised `[Errno 13] Permission denied` on ONE file:
    `adapters/deepseek-harness/home/storages/session_projcache/sessions/session-7eb6beef-….json`,
    owned `nobody:nobody` mode `rw-rwx---+`, written by a run under a different uid while the
    backup runs as the operator.

    A harness's own session cache is the least load-bearing file on the estate, and one of them
    that the operator cannot open made an otherwise-complete backup read as broken — which is
    the same report-size problem `doctor.cap_repeats` was written for, in the one place nobody
    capped. And because `copytree` raised mid-walk, the tree was recorded as NOT carried while
    most of it was already on disk, so the manifest understated what the copy actually holds.

    THE COPY NOW RECORDS PER-FILE FAILURES AND CONTINUES. The tree's completeness reflects the
    state it carries, not a file it could not open — and the file is still named, so nothing is
    silent.
    """

    def _tree_with_one_unreadable_file(self, root):
        root.mkdir(parents=True)
        (root / "config").mkdir()
        (root / "config" / "holon.toml").write_text("x = 1\n")
        (root / "storages").mkdir()
        (root / "storages" / "keep.json").write_text('{"kept": true}\n')
        secret = root / "storages" / "session-7eb6beef.json"
        secret.write_text('{"unreadable": true}\n')
        import os
        os.chmod(secret, 0o000)          # nobody:nobody rw-rwx---+ equivalent for this test

    def test_one_unreadable_file_does_not_fail_the_tree(self):
        import tempfile
        from holon.integrity import backup as B
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / "adapters"
            self._tree_with_one_unreadable_file(src)
            out = Path(d) / "out"
            out.mkdir()
            # the tolerant copy, directly: it must carry the readable files and record the rest
            from holon.integrity.backup import _copy_tree_tolerant as ct
            carried, denied = ct(src, out / "adapters")
            self.assertIn("config", carried, f"the readable sub-tree was dropped: {carried}")
            self.assertIn("storages", carried, f"the readable sub-tree was dropped: {carried}")
            self.assertTrue((out / "adapters" / "config" / "holon.toml").exists(),
                            "the readable file did not survive the copy")
            self.assertEqual(1, len(denied), f"the unreadable file must be named, not swallowed: {denied}")


if __name__ == "__main__":
    unittest.main()
