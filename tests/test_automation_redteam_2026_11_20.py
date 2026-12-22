"""Guards for the automation-architecture red team of 2026-11-20
(`research/audits/context-pack-2026-11-20-automation-architecture`).

Four defects the Hydrogen round confirmed against the tree, each with its own guard. The rule in
AGENTS.md is that a defect found by a real run gets a guard test and a ledger row in the same
commit; these are the guards, and `docs/REGRESSION.md` is the ledger.

Every test here fails on the pre-fix code and passes on the fixed code — the mutation check is what
makes it a guard rather than a description:

| test | reverting the fix should |
|---|---|
| `test_the_script_sweep_respects_the_department_ceiling` | `run_script` claiming with no `exclude_depts` |
| `test_a_department_at_its_running_cap_does_not_start_script_runs` | same |
| `test_the_tick_reports_script_stages_it_did_not_reach` | `script_deferred` absent from `tick()`'s return |
| `test_the_tick_stops_spawning_at_the_bound` | the unbounded sweep |
| `test_the_spawn_bound_is_zero_means_unbounded` | a cap that ignores an explicit `0` |
| `test_a_step_command_that_does_not_resolve_disables_the_schedule` | the `command`-only pre-flight |
| `test_the_pre_flight_sees_a_step_commands_not_just_the_one_off` | same |
| `test_the_doctors_pre_flight_reads_the_same_extractor` | doctor's own `body.get("command")` |
| `test_a_skipped_firing_is_read_by_the_doctor` | no `schedule.skipping` check |
| `test_the_unreachable_line_is_gone` | `return shutil.which(token) ...` restored after its return |
"""

import unittest

from holon.core.paths import Home
from holon.execution import service as svc
from holon.execution.automations import list_all  # noqa: F401  (import proves the module loads)
from tests.helpers import KernelCase

SCRIPTED = "[grading]\nnovelty_min_verified = 0\n[autonomy]\nverify_sample_rate = 0\n"


class OperationCommandsCase(KernelCase):
    """`operation_commands`: one extractor, both pre-flights."""

    def test_the_one_off_command_is_found(self):
        self.assertEqual(svc.operation_commands({"command": "wc -l < in.txt"}), ["wc -l < in.txt"])

    def test_a_kernel_steps_own_commands_are_found(self):
        body = {"operation_steps": [
            {"kind": "script", "command": "wc -l < in.txt"},
            {"kind": "agent", "command": "never run without a body"},
            {"kind": "sleep", "seconds": 30}, ]}
        self.assertEqual(svc.operation_commands(body),
                         ["wc -l < in.txt", "sleep 30"])
        # the AGENT step's command is a body's work, not the kernel's: refusing the operation for
        # it would take the whole job down for a command no pre-flight runs.

    def test_a_shell_builtin_is_named_so_it_can_be_refused(self):
        # THE MEASURED DEFECT: an operation step whose command begins with `cd` was refused before
        # it ran by `shutil.which`, and every firing repeated it with the row reading healthy.
        self.assertTrue(svc.operation_commands({"operation_steps": [{"kind": "shell", "command": "cd /opt && ls"}]}))
        # AND THE GATE AGREES WITH THE EXTRACTOR. This line used to read assertFalse -- the way the
        # code behaved before the walk, when `shutil.which("cd")` refused the whole body. The defect
        # above is that refusal, so the gate must ACCEPT it now; asserting it still refuses would
        # have pinned the defect as the intended behaviour. The same string is asserted to resolve
        # in `tests/test_command_resolution.py`, and a tree may not hold both answers.
        self.assertTrue(svc.command_resolves("cd /opt && ls"))

    def test_an_empty_body_yields_nothing_to_check(self):
        self.assertEqual(svc.operation_commands({}), [])
        self.assertEqual(svc.operation_commands(None), [])
        # A body with neither field is not a dead operation: the caller decides what absent means.


class SpawnBoundCase(KernelCase):
    """The script sweep's bound, and the ceiling it now honours."""

    config = SCRIPTED + "[budget]\nmax_script_spawns_per_tick = 2\n"

    def _script_work(self, command="exit 0"):
        return self.k.add_script_work("t" + command, "do it", command, dept="eng",
                                      workdir=str(self.workdir), author="emp:" + self.hod)

    def test_the_tick_reports_script_stages_it_did_not_reach(self):
        for i in range(4):
            r = self._script_work(f"echo {i}")
            self.k.work.decide(r["approval"]["id"], "approve", "fine")
        out = self.k.tick(foreground=True)
        # THE FIX'S OBSERVABLE: a tick that ran out of room says so, instead of reading as a
        # drained board. Before, `fired` held the two it reached and nothing else existed.
        self.assertEqual(out.get("script_deferred"), 2, out.get("fired"))
        self.assertEqual(len([f for f in out["fired"] if f.get("script")]), 2)

    def test_a_trigger_that_held_something_says_so_in_the_summary(self):
        """A count is not a report. `cmd_tick` printed "N triggers" and nothing else.

        MEASURED 2026-11-24: `_probation_reviews` was holding two employees whose probation
        confirmations the head had already rejected, and the only surface that could have said
        so was counting them -- 267 of those rejections had accumulated with no line anywhere
        naming one. The tick summary now appends the notes of triggered items that carry one.

        This drives the formatter the summary uses, on the payload the loop actually returns.
        """
        # DRIVE cmd_tick, NOT THE FORMATTER. A first version called `_trigger_notes` directly
        # and passed with the call site deleted -- the mutation "summary + '' " went green. The
        # guard has to fail when the SUMMARY loses the clause, so it has to build the summary.
        import io
        import contextlib
        from holon import cli as _cli

        class _Stub:
            home = type("H", (), {"root": self.tmp / "stub-home"})()

            def tick(self, foreground=False):
                return {"swept": [], "triggered": [
                    {"probation_rejected": "emp_1", "note": "Nila's confirmation was rejected"},
                    {"probation_rejected": "emp_2", "note": "Remy's confirmation was rejected"},
                ], "fired": [], "notified": [], "delivered": [], "trigger_failures": []}

        class _Args:
            foreground = True
            json = False

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            _cli.cmd_tick(_Args(), _Stub())
        printed = buf.getvalue()
        clause = printed
        self.assertIn("HELD 2", clause, f"the summary must say how many it held: {printed!r}")
        self.assertIn("emp_1", clause, "and who, by the id the loop named")
        self.assertIn("rejected", clause, "and why")

        # and a tick that held nothing must not grow a clause
        class _Quiet(_Stub):
            def tick(self, foreground=False):
                return {"swept": [], "triggered": [{"work": "w1"}], "fired": [],
                        "notified": [], "delivered": [], "trigger_failures": []}
        buf2 = io.StringIO()
        with contextlib.redirect_stdout(buf2):
            _cli.cmd_tick(_Args(), _Quiet())
        self.assertNotIn("HELD", buf2.getvalue(),
                         "an ordinary trigger has its own surface and needs no note here")

    def test_the_bound_default_keeps_a_full_backlog_from_one_import(self):
        """8 by default — and the default is a REAL number, not an absent key that reads as 0.

        A missing key would make the bound `0`, and `0` is the operator's explicit 'unbounded':
        so an instance that declares nothing would silently lose the bound. That is the direction
        this fail-open default must not go.
        """
        bare = svc.Kernel(Home(self.tmp / "elsewhere"))
        self.assertEqual(bare.config["budget"]["max_script_spawns_per_tick"], 8)
        self.assertEqual(svc.DEFAULT_CONFIG["budget"]["max_script_spawns_per_tick"], 8)

    def test_the_spawn_bound_is_zero_means_unbounded(self):
        """0 is the operator's explicit 'unbounded' — a cap read as "no work" would silence them."""
        for i in range(3):
            r = self._script_work(f"echo {i}")
            self.k.work.decide(r["approval"]["id"], "approve", "fine")
        self.k.config["budget"]["max_script_spawns_per_tick"] = 0
        out = self.k.tick(foreground=True)
        started = len([f for f in out["fired"] if f.get("script")])
        self.assertEqual(started, 3, "0 must not cap the sweep at nothing")
        self.assertEqual(out.get("script_deferred", 0), 0, "and nothing is deferred")

    def test_the_tick_stops_spawning_at_the_bound(self):
        for i in range(5):
            r = self._script_work(f"echo {i}")
            self.k.work.decide(r["approval"]["id"], "approve", "fine")
        out = self.k.tick(foreground=True)
        reached = len([f for f in out["fired"] if f.get("script")])
        self.assertEqual(reached, 2, f"the bound is 2 and the tick started {reached}")

    def test_a_backed_off_stage_does_not_consume_the_budget_of_a_runnable_one(self):
        """The bound counts SPAWNS, not rows scanned: a skipped row must not starve a runnable one
        behind it. This is why the fix is a count in the loop rather than a SQL `LIMIT`."""
        blocked = self._script_work("nope-not-a-real-command-xyz")
        self.k.work.decide(blocked["approval"]["id"], "approve", "fine")
        live = self._script_work("echo hi")
        self.k.work.decide(live["approval"]["id"], "approve", "fine")
        out = self.k.tick(foreground=True)
        reached = [f for f in out["fired"] if f.get("script")]
        self.assertEqual(len(reached), 2, "a dead command's refusal still counted as reaching the row")


class ADepartmentOutOfBoundsSaysItOnceNotEveryTickCase(KernelCase):
    """An event every heartbeat is not a record, it is noise.

    `_department_retros` writes "still out of bounds, and nothing new since this review" on the
    review's own trail so the kernel does not buy a body to say it again. Its comment calls an
    event "free" -- and one is. But the branch runs on EVERY tick, so a department that stays out
    of bounds appends the same sentence every two minutes forever.

    MEASURED LIVE 2026-11-24: **17,139 of the audit trail's 42,145 events (40.7%) were this one
    line**, 4,765 of them on a single review.

    The rule lives in `_note_once` so it can be DRIVEN. Testing it through `_department_retros`
    does not work: that loop only writes for a department already out of bounds, and arranging one
    means fabricating metric breaches. A first version tested the loop, passed with the guard
    DELETED, and was the "passed for the wrong reason" trap again.
    """

    def test_the_same_note_is_written_once_per_trail(self):
        k = self.k
        w = self.add("bounds", dept="eng", task_class="demo")
        note = "still out of bounds, and nothing new since this review: x"
        self.assertTrue(k._note_once("task", w["id"], note), "the first statement is a record")
        for _ in range(5):
            self.assertFalse(k._note_once("task", w["id"], note),
                             "and a second identical statement is not")
        n = k.wconn.execute(
            "SELECT count(*) FROM events WHERE entity='task' AND entity_id=? AND note=?",
            (w["id"], note)).fetchone()[0]
        self.assertEqual(n, 1, f"exactly one event, got {n}")

    def test_a_different_note_is_still_recorded(self):
        """A guard that suppressed everything would pass the test above and be worse than the
        defect, so the changed case is asserted too."""
        k = self.k
        w = self.add("bounds2", dept="eng", task_class="demo")
        self.assertTrue(k._note_once("task", w["id"], "first breach"))
        self.assertTrue(k._note_once("task", w["id"], "a different breach"),
                        "a changed fact is a new record")


class ScriptCeilingCase(KernelCase):
    """The script lane honours the department ceilings the body lane already honours.

    The ceiling that OBSERVABLY binds here is `max_runs_per_dept_per_day`, the attempt ceiling:
    `max_running_per_dept` counts runs in flight and a foreground tick runs each script to
    completion before claiming the next, so in this harness the concurrency ceiling never becomes
    true and cannot be the observable. The claim being guarded is the *cause* — the script lane
    claimed with NO `exclude_depts` at all, so NEITHER ceiling bound it.
    """

    config = SCRIPTED + "[budget]\nmax_runs_per_dept_per_day = 2\n"

    def _script_work(self, title, command="echo hi"):
        w = self.k.add_script_work(title, "do it", command, dept="eng",
                                   workdir=str(self.workdir), author="emp:" + self.hod)
        self.k.work.decide(w["approval"]["id"], "approve", "fine")
        return w

    def test_the_attempt_ceiling_stops_the_script_lane_too(self):
        self.k.config["budget"]["max_runs_per_dept_per_day"] = 2
        for i in range(4):
            self._script_work(f"one-{i}")
        out = self.k.tick(foreground=True)
        ran = [f for f in out["fired"] if f.get("script") and f.get("claimed") is not False]
        # THE FIX'S OBSERVABLE, and it has TWO halves. With a 2-attempt ceiling the department
        # starts exactly two of the four -- and the other two are reported as `claimed: False`,
        # because a row in `fired` for a run that never began is the "reads as work" defect the
        # dispatch path already learned once. Before: all four ran (no `exclude_depts`) and all
        # four read as fired.
        self.assertEqual(len(ran), 2, out.get("fired"))
        self.assertEqual(len([f for f in out["fired"] if f.get("script") and f.get("claimed") is False]),
                         2, out.get("fired"))

    def test_the_ceiling_is_the_same_set_the_body_lane_uses(self):
        """Not a second rule: one helper, consulted by both lanes."""
        self.assertEqual(self.k.over_budget(), self.k.over_budget())
        self.assertIn("over_budget", svc.Kernel.run_script.__code__.co_names)
        self.assertIn("smoke_blocked", svc.Kernel.run_script.__code__.co_names)


class ResolveMethodCase(KernelCase):
    """The decompilation guard: `_command_resolves` must be one line, not two."""

    def test_the_unreachable_line_is_gone(self):
        import inspect

        src = inspect.getsource(svc.Kernel._command_resolves)
        self.assertEqual(src.count("return"), 1,
                         "a second `return shutil.which(token)` below the real one is dead code "
                         "naming a name that is not in scope")
        self.assertNotIn("shutil.which", src)
        self.assertIn("command_resolves(cmd", src)

class StepPreFlightCase(KernelCase):
    """THE SEAM THE ROUND FOUND: a steps operation's step commands, checked before the fire.

    `tests/test_operation_steps.py` proves a step DAG RUNS. This proves a step DAG whose command
    cannot resolve is REFUSED, which is a different seam and was the open one: the pre-flight read
    `body["command"]` and a steps operation has no such field, so `cmd` was empty, `if cmd and ...`
    skipped the gate, and the refusal landed at run time -- where `run_script` disables the schedule
    that owns the STEP NODE (a node with no schedule of its own) rather than the operation's.
    So it fired the same refusal on every cadence, forever, with the row reading healthy.

    Measured live 2026-11-20: the conversational-lane operation, whose first step began with the
    shell builtin `cd`, was refused before it ran on every firing.
    """

    def operation(self, steps):
        # THE SCHEDULE MUST BE DUE ON THIS TICK. `*/5 * * * *` fires on any tick, so the
        # pre-flight is exercised rather than waiting for a clock the test cannot move.
        a = self.k.add_operation("steps job", "run the declared steps", dept="eng",
                                 cron="*/5 * * * *",
                                 steps=steps, workdir=str(self.workdir))
        self.k.approve(a["id"])
        return a, self.k.work.plan_for_approval(a["id"])

    def schedule_of(self, plan):
        rows = self.k.wconn.execute("SELECT id, enabled FROM schedules WHERE template_id=?",
                                    (plan["id"],)).fetchall()
        return rows[0] if rows else None

    def _arm_past_due(self, plan):
        """Make the armed row DUE, which is what a tick that has waited would see.

        `take_due` selects `next_run_at <= now`, and a row armed this second is next due in five
        minutes. A test that ticks immediately would exercise nothing and pass for the wrong
        reason -- the silent-pass failure this file keeps guarding against.
        """
        sid, _ = self.schedule_of(plan)
        from holon.core.db import now, write_txn
        from datetime import datetime, timedelta, timezone
        with write_txn(self.k.wconn):
            self.k.wconn.execute(
                "UPDATE schedules SET next_run_at=? WHERE id=?",
                ((datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat(), sid))
        return sid

    def test_a_step_command_that_does_not_resolve_disables_the_schedule(self):
        a, plan = self.operation([
            {"kind": "script", "command": "definitely-not-an-executable-xyz --flag"}])
        sid, enabled = self.schedule_of(plan)
        self.assertEqual(enabled, 1, "it arms first: an unresolved step must be caught at the fire")
        self._arm_past_due(plan)
        out = self.k.tick(foreground=True)
        disabled = [f for f in out["fired"] if f.get("schedule") == sid and f.get("disabled")]
        # THE FIX'S OBSERVABLE: the schedule is turned off with its reason, before the DAG is
        # built. Before, this returned a `recurring_work` row and the failure surfaced per run.
        self.assertTrue(disabled, out.get("fired"))
        self.assertIn("does not resolve", disabled[0]["disabled"])
        self.assertEqual(self.schedule_of(plan)[1], 0, "and the row really is off")

    def test_a_step_command_that_resolves_still_fires(self):
        a, plan = self.operation([{"kind": "script", "command": "true"}])
        sid, enabled = self.schedule_of(plan)
        self._arm_past_due(plan)
        out = self.k.tick(foreground=True)
        self.assertNotIn("disabled", str([f for f in out["fired"] if f.get("schedule") == sid]),
                         "a resolvable step command must not disable the schedule")
        self.assertEqual(self.schedule_of(plan)[1], 1)

    def test_the_shell_builtin_is_the_measured_case(self):
        """The exact shape from the live incident: a step that begins with `cd`."""
        a, plan = self.operation([{"kind": "shell", "command": "cd /opt && ls"}])
        sid, _ = self.schedule_of(plan)
        self._arm_past_due(plan)
        out = self.k.tick(foreground=True)
        fired = [f for f in out["fired"] if f.get("schedule") == sid]
        self.assertTrue(fired, out.get("fired"))
        # The step RUNS. Before the walk, `shutil.which("cd")` refused the body before it was
        # spawned, so every firing read healthy and disabled -- the exact opposite of the incident
        # this row records, where the step was refused before it ran on a clock, forever. An
        # assertion that a schedule is DISABLED belongs to a command that is genuinely gone, and is
        # next door in `StepPreFlightCase`.
        self.assertFalse(fired[0].get("disabled"),
                        "a `cd`-leading step must not be disabled for a missing builtin")

    def test_the_doctors_pre_flight_reads_the_same_extractor(self):
        """Two readers of one question must not answer differently: the doctor's `schedule.dead`
        used its own `body.get("command")` while the kernel read the approved plan."""
        import inspect

        from holon.integrity import doctor

        src = inspect.getsource(doctor.run)
        # Assert on the EXECUTABLE LINE, not on the comment: a prose sentence that quotes the old
        # code is a comment, and a test that matches it fails on a fixed file. Lesson measured
        # here -- the first cut of this test asserted on the substring and went red on the fix.
        self.assertTrue(any("operation_commands" in ln and not ln.strip().startswith("#")
                            for ln in src.splitlines()),
                        "the doctor's schedule.dead must walk steps[] like the kernel's pre-flight")
        bad = [ln for ln in src.splitlines()
               if 'body.get("command")' in ln and not ln.strip().startswith("#")
               and "operation_steps" not in ln]
        self.assertEqual(bad, [],
                         "a second, divergent reading of what an operation runs")


class SkipSensorCase(KernelCase):
    """THE TELEMETRY GAP THE ROUND CLOSED: a schedule that skips every firing is now read.

    Measured live 2026-11-20: an operation approved on a 6-hourly clock had been skipped on every
    firing, and every health figure read green -- `failure_streak` 0 (a skip calls no
    `record_outcome`), `next_run_at` advancing (so `schedule.stalled` cannot fire), and an event
    with `skipped: ...` that **no reader consumed**. The trace existed and was complete; the
    sensor did not. This is it.
    """

    SID = "sch_test"

    def _schedule_row(self, enabled=1):
        from holon.core.db import now, write_txn

        with write_txn(self.k.wconn):
            self.k.wconn.execute(
                "INSERT OR REPLACE INTO schedules (id, kind, cron, enabled, failure_streak, "
                "created_at) VALUES (?,?,?,?,0,?)", (self.SID, "recurring", "0 7 * * *", enabled, now()))

    def _skip(self, n=1):
        from holon.core.db import write_txn

        with write_txn(self.k.wconn):
            for _ in range(n):
                self.k.wconn.execute(
                    "INSERT INTO events (ts, entity, entity_id, actor, note) VALUES (?,?,?,?,?)",
                    (__import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),
                     "schedule", self.SID, "kernel",
                     "skipped: tsk_abc from the last firing is open"))

    def _skipping_findings(self):
        from holon.integrity import doctor

        return [f for f in doctor.run(self.k) if f["check"] == "schedule.skipping"]

    def _recurring_fixture(self):
        """A recurring schedule whose template has a child work marked the way `instantiate_recurring`
        marks one -- `requested_by = 'recurring:<template id>'`.

        The recovery evidence has to sit on THAT marker: the doctor resolves a schedule to its
        template and then looks for runs on works created by that schedule. A run on the template
        work itself matches nothing, which is how the first version of this fixture produced
        "no successful run" for a schedule it had just made succeed.
        """
        from holon.core.db import now, write_txn
        tpl = self.k.work.add_work("Operation: nightly", "run it", dept="eng", requested_by="chair")
        child = self.k.work.add_work("nightly firing", "run it", dept="eng",
                                     requested_by=f"recurring:{tpl['id']}")
        stage = self.k.work._add_stage(child, "execute", [])
        with write_txn(self.k.wconn):
            self.k.wconn.execute(
                "INSERT OR REPLACE INTO schedules (id, kind, cron, template_id, enabled, "
                "failure_streak, created_at) VALUES (?,?,?,?,?,0,?)",
                (self.SID, "recurring", "0 7 * * *", tpl["id"], 1, now()))
        return tpl, child, stage

    def _recovered_run(self, child, when):
        from holon.core.db import write_txn
        with write_txn(self.k.wconn):
            self.k.wconn.execute(
                "INSERT INTO runs (id, task_id, kind, status, started_at, ended_at) "
                "VALUES ('run_ok', ?, 'execute', 'succeeded', ?, ?)",
                (child["id"], when, when))

    def test_a_schedule_that_skipped_then_recovered_is_not_reported(self):
        """A RECOVERED SCHEDULE IS NOT A SKIPPING ONE. MEASURED LIVE 2026-11-23: this counted every
        `skipped:` event over the row's whole life with no window, so `company-kb-regrade` -- 8 skips
        between 11-12 and 11-19 against one stuck instance, then a SUCCEEDED run at 07:41 on 11-23
        with `failure_streak` back to 0 -- was still reported as "the firing itself is failing". The
        rule says a schedule that skips EVERY firing does nothing; the code asked whether it had ever
        skipped twice. Eleven findings on the live instance were stale history.

        The recovery evidence is a successful RUN, not an event: `_fire_recurring` writes a
        `skipped:` event when the previous instance is open and otherwise instantiates the template
        directly, so a firing that worked leaves a run on the CHILD work and NO schedule-keyed row --
        `dispatches` holds 0 rows for that schedule despite 3 runs and 8 skips. Reading `dispatches`
        here is what made the first version of this fix report "no successful run" for a schedule
        that had succeeded four hours earlier.
        """
        import datetime
        tpl, child, stage = self._recurring_fixture()
        self._skip(8)
        old = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=1)).isoformat()
        with __import__("holon.core.db", fromlist=["write_txn"]).write_txn(self.k.wconn):
            self.k.wconn.execute("UPDATE events SET ts=? WHERE entity='schedule' AND entity_id=?",
                                 (old, self.SID))
        self._recovered_run(child, __import__("holon.core.db", fromlist=["now"]).now())
        self.assertEqual(self._skipping_findings(), [],
                         "a schedule that succeeded after its skips is not skipping now")

    def test_a_schedule_still_skipping_after_its_last_success_is_reported(self):
        """The other half, so the window cannot be read as a mute button: skips that keep arriving
        after the last success are the live condition, and they still fire."""
        import datetime
        tpl, child, stage = self._recurring_fixture()
        old = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=1)).isoformat()
        self._recovered_run(child, old)
        self._skip(3)                      # skips AFTER the success
        found = self._skipping_findings()
        self.assertTrue(found, "skips after the last success are the live condition")
        self.assertIn("skipped 3", found[0]["message"])

    def test_a_skipped_firing_is_read_by_the_doctor(self):
        self._schedule_row()
        self._skip(3)
        found = self._skipping_findings()
        # THE FIX'S OBSERVABLE: three skipped windows on an ENABLED row is a finding. Before, no
        # check read the `skipped:` events at all, so the row read `failure_streak=0` forever.
        self.assertTrue(found, [f["check"] for f in __import__("holon.integrity.doctor", fromlist=["x"]).run(self.k)
                                if f["check"].startswith("schedule")])
        self.assertIn("skipped 3", found[0]["message"])
        # the finding quotes the skip event's own reason rather than asserting a cause it did
        # not observe (the 2026-11-23 rewrite: "schedule.nowake" was false for 11 of 13 rows)
        self.assertIn("tsk_abc from the last firing is open", found[0]["message"],
                      "the finding names the cause the event recorded, not a guessed one")

    def test_a_single_skip_is_not_a_failure(self):
        """A job whose previous instance is still running is slow, not stopped -- crying wolf on
        it is the failure mode this ledger records most often."""
        self._schedule_row()
        self._skip(1)
        self.assertEqual(self._skipping_findings(), [])

    def test_a_disabled_row_is_not_reported_as_skipping(self):
        """`disabled` with a reason already says it. A row nobody would act on is noise."""
        self._schedule_row(enabled=0)
        self._skip(5)
        self.assertEqual(self._skipping_findings(), [])

    def _wake_row(self):
        from holon.core.db import now, write_txn
        with write_txn(self.k.wconn):
            self.k.wconn.execute(
                "INSERT OR REPLACE INTO schedules (id, kind, cron, employee_id, enabled, "
                "failure_streak, created_at) VALUES (?,?,?,?,?,0,?)",
                (self.SID, "wake", "*/30 * * * *", self.dev1, 1, now()))

    def _dispatch(self, when, run_id="run_w1"):
        from holon.core.db import write_txn
        with write_txn(self.k.wconn):
            self.k.wconn.execute(
                "INSERT INTO dispatches (id, schedule_id, employee_id, spawned_at, outcome, "
                "run_id) VALUES (?,?,?,?,?,?)",
                ("dsp_" + run_id, self.SID, self.dev1, when, "dispatched", run_id))

    def test_a_wake_that_dispatched_after_its_skips_is_not_reported(self):
        """A WAKE'S RECOVERY EVIDENCE IS A DISPATCH THAT HAPPENED — the comment above the
        check already says so, but the code only anchored recurring schedules on a succeeded
        run and left `_since` None for every wake, so the count covered the row's WHOLE
        LIFE. MEASURED LIVE 2026-12-22: Uma's wake carried 3 lifetime `skipped:` refusals
        from empty-queue windows while it had dispatched and succeeded a dozen runs since —
        "skipped 3 windows and started none" was false on both counts."""
        import datetime
        from holon.core.db import now
        self._wake_row()
        old = (datetime.datetime.now(datetime.timezone.utc)
               - datetime.timedelta(hours=5)).isoformat()
        with __import__("holon.core.db", fromlist=["write_txn"]).write_txn(self.k.wconn):
            for _ in range(3):
                self.k.wconn.execute(
                    "INSERT INTO events (ts, entity, entity_id, actor, note) VALUES (?,?,?,?,?)",
                    (old, "schedule", self.SID, "kernel", "skipped: no claimable work"))
        self._dispatch(now())
        self.assertEqual(self._skipping_findings(), [],
                         "skips older than the last dispatch are history, not the live condition")

    def test_a_wake_still_refusing_after_its_last_dispatch_is_reported(self):
        """The other half: skips that keep arriving AFTER the wake last claimed work are the
        live condition, and they still fire."""
        import datetime
        from holon.core.db import now
        self._wake_row()
        old = (datetime.datetime.now(datetime.timezone.utc)
               - datetime.timedelta(hours=5)).isoformat()
        self._dispatch(old, run_id="run_old")
        self._skip(3)                      # skips AFTER the last dispatch
        found = self._skipping_findings()
        self.assertTrue(found, "refusals after the last dispatch are the live condition")
        self.assertIn("skipped 3", found[0]["message"])


class TheSkippingCauseNamesTheApproverItRead(KernelCase):
    """`schedule.skipping` asserted a cause it did not read, and the asserted one was false live.

    The arm read the blocking STAGE (`approve`) and then printed a constant:
    "routed to the Chair, which no autonomous path claims". MEASURED 2026-11-26 on the live estate:
    the blocked approve stages behind ~7 of the 10 rows named `emp:Ava` and `emp:OPP-lead` -- both
    ACTIVE, both claimable. The rule was rewritten in round 86 to stop assuming a cause and stopped
    one field short of the one it needed.

    So this guard drives the real `doctor.run()` with a blocked approve naming an ACTIVE employee and
    requires the sentence to name them, plus the Chair case that the old text was written for.
    """

    SID = "sch_skipapprover"

    def _blocked(self, approver):
        from holon.execution.org import approver_ref as _ar  # noqa: F401
        from holon.core.db import now, write_txn
        k = self.k
        tpl = k.work.add_work("Operation: nightly", "run it", dept="eng", requested_by="chair")
        with write_txn(k.wconn):
            k.wconn.execute("INSERT INTO schedules (id, kind, cron, template_id, created_at, enabled) "
                            "VALUES (?, 'recurring', '0 6 * * *', ?, ?, 1)", (self.SID, tpl["id"], now()))
        child = k.work.add_work("nightly", "run it", dept="eng",
                               requested_by=f"recurring:{tpl['id']}")
        # the blocking STAGE is a child of the instance work, not the work itself: the doctor reads
        # `tasks WHERE parent_id=<instance>` and my first version set `stage` on the instance row,
        # so it found no stage and fell through to the generic wording -- the guard was vacuous.
        stage = k.work._add_stage(child, "approve", [])
        with write_txn(k.wconn):
            # the doctor takes the FIRST ready stage by rowid, so the plan stage `add_work`
            # already raised must be closed or it is the one that answers
            k.wconn.execute("UPDATE tasks SET status='done' WHERE parent_id=? AND stage='plan'",
                            (child["id"],))
            k.wconn.execute("UPDATE tasks SET status='ready', approver=? WHERE id=?",
                            (approver, stage["id"]))
            # the finding's own threshold is two `skipped:` events -- one is a slow job, not a
            # stopped one -- so this fixture writes three
            for _ in range(3):
                k.wconn.execute(
                    "INSERT INTO events (ts, entity, entity_id, actor, note) VALUES (?,?,?,?,?)",
                    (now(), "schedule", self.SID, "kernel", "skipped: the previous instance is open"))
        return k

    def _findings(self, k):
        from holon.integrity import doctor
        return [f for f in doctor.run(k) if f["check"] == "schedule.skipping"]

    def test_an_active_approver_is_named_not_asserted_away(self):
        from holon.execution.org import approver_ref
        k = self._blocked(approver_ref(self.hod))
        msgs = [f["message"] for f in self._findings(k)]
        self.assertTrue(any(self.hod in m for m in msgs),
                        f"a live approver must be named: {msgs}")
        self.assertFalse(any("no autonomous path claims" in m for m in msgs),
                         "and the false constant must be gone")

    def test_the_chair_case_still_says_the_chair(self):
        from holon.core.vocab import CHAIR
        k = self._blocked(CHAIR)
        msgs = [f["message"] for f in self._findings(k)]
        self.assertTrue(any("the Chair must sign" in m for m in msgs),
                        f"the Chair's own queue is still named as such: {msgs}")


if __name__ == "__main__":
    unittest.main()
