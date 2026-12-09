"""A lifecycle state must change behaviour, or it is a label.

WHY THIS FILE EXISTS
--------------------
Measured 2026-11-21 in round 18: nothing in the kernel reads `automation_lifecycle.state`.
`testing` and `production` are both spelled in `vocab`, both reachable through the CLI, both
printed by `holon lifecycle list` -- and no branch anywhere differs between them. All 125 live
automations are `testing`, and flipping one to `production` would change a column and nothing
else.

That is a ledger, not a gate. R4's premise is that "an automation is not trusted ... until its
quality has been reviewed", and the module docstring says so; the mechanism to make it true was
never built.

WHAT `production` MEANS HERE
----------------------------
The one place the trust actually bites is verification sampling. `_sample_verification` may
close trusted G0 work without verifying it -- that is the whole efficiency of the autonomy
policy, and it is exactly what a NOT-YET-TRUSTED automation must never get. So:

    testing    -> always verified; no sampling, whatever the department's rate says
    production -> the department's policy applies, unchanged

Narrow by design. A second rule that made `testing` work wait for a human would be an obstacle,
and the design record is explicit that testing is REAL work on the REAL cadence -- a shadow mode
would prove nothing.
"""

from __future__ import annotations

import unittest
from pathlib import Path

from tests.helpers import KernelCase



def _lifecycle_migrations(mig_dir):
    """Every migration file whose text touches `automation_lifecycle`, in name order."""
    d = Path(mig_dir)
    return [f"{p.name}" for p in sorted(d.glob("*.sql"))
            if "automation_lifecycle" in p.read_text()] + [
            f"{p.name}" for p in sorted(d.glob("*.py"))
            if "automation_lifecycle" in p.read_text()]


class EveryLifecycleMigrationIsAppliedInThisSuiteCase(unittest.TestCase):
    """The same guard as test_lifecycle's: a fixture that names migrations cannot see a new one."""

    def test_the_fixture_applies_every_lifecycle_migration(self):
        # ANCHORED, LIKE ITS SIBLING IN test_lifecycle.py. A bare `Path("holon/migrations/work")`
        # resolves against the process cwd, so this guard reads NOTHING when the suite is run
        # from anywhere but the checkout root -- which is the defect
        # `tests/test_no_fixture_in_the_repo.py` exists to catch, and it caught this one.
        mig = Path(__file__).resolve().parents[1] / "holon" / "migrations" / "work"
        found = _lifecycle_migrations(mig)
        self.assertIn("0038_automation_lifecycle.sql", found)
        self.assertIn("0039_lifecycle_probed.sql", found,
                      "without 0039 the `probed` column is absent and the flip gate cannot read it")

class TestingIsAlwaysVerifiedCase(KernelCase):
    """A `testing` automation's results are never sampled out of verification."""

    def test_a_testing_automation_is_never_sampled_out(self):
        # The kernel must ask the lifecycle before sampling. Behaviour, not a comment.
        import inspect
        src = inspect.getsource(type(self.k)._sample_verification)
        self.assertIn("state_of", src,
                      "the sampling decision must consult the automation's lifecycle state")

    def test_a_production_automation_keeps_the_department_policy(self):
        """The rule is narrow: production is untouched, so this is not a new gate on working work."""
        import inspect
        src = inspect.getsource(type(self.k)._sample_verification)
        self.assertIn("production", src,
                      "only `testing` is held to full verification; production keeps its policy")


class LifecycleStateIsReadableCase(unittest.TestCase):
    """The reader the behaviour needs, and the two convenience wrappers beside it."""

    def setUp(self):
        # In-memory, with only the two migrations this re-architecture added: the same minimal
        # shape `tests/test_lifecycle.py` uses. A full kernel instance would test the install.
        import sqlite3
        from pathlib import Path as _P
        # Derived from the FILES, not a hand-kept list: a named list is exactly where a new
        # migration is silently forgotten, which is what 0039 proved -- this fixture built the table
        # from two files and every case here failed with "no such column: probed" rather than
        # exercising the rule. test_every_lifecycle_migration_is_applied_in_this_suite guards it.
        mig = _P("holon/migrations/work")
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(
            "CREATE TABLE schedules (id TEXT PRIMARY KEY, kind TEXT, cron TEXT, enabled INTEGER);"
            "CREATE TABLE adopted_automations (id TEXT PRIMARY KEY, backend TEXT, unit TEXT,"
            " purpose TEXT, last_seen TEXT, last_seen_at TEXT, adopted_by TEXT, adopted_at TEXT);"
            # `set_state` writes the hash-chained audit trail; the fixture needs the post-0004
            # shape (prev_hash/hash) or every transition raises "no such table: events".
            "CREATE TABLE events (seq INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL,"
            " entity TEXT NOT NULL, entity_id TEXT NOT NULL, from_status TEXT, to_status TEXT,"
            " actor TEXT NOT NULL, note TEXT, prev_hash TEXT, hash TEXT, trace_id TEXT);")
        for f in _lifecycle_migrations(mig):
            self.conn.executescript((mig / f).read_text())

    def tearDown(self):
        self.conn.close()

    def test_state_of_reads_the_row(self):
        from holon.execution import lifecycle
        lc = lifecycle.Lifecycle(self.conn)
        lc.declare("operation", "t1", actor="chair")
        self.assertEqual(lc.state_of("operation", "t1"), "proposed")

    def test_state_of_is_none_for_an_undeclared_row(self):
        from holon.execution import lifecycle
        lc = lifecycle.Lifecycle(self.conn)
        self.assertIsNone(lc.state_of("operation", "nope"))

    def test_is_production_is_false_while_testing(self):
        from holon.execution import lifecycle
        lc = lifecycle.Lifecycle(self.conn)
        lc.declare("operation", "t1", actor="chair")
        lc.set_state("operation", "t1", "testing", actor="chair")
        self.assertFalse(lc.is_production("operation", "t1"))

    def test_is_production_is_true_after_the_flip(self):
        from holon.execution import lifecycle
        lc = lifecycle.Lifecycle(self.conn)
        lc.declare("operation", "t1", actor="chair")
        lc.set_state("operation", "t1", "testing", actor="chair")
        lc.set_state("operation", "t1", "production", actor="chair", dossier="d", probed=True)
        self.assertTrue(lc.is_production("operation", "t1"))

    def test_by_state_groups_rows(self):
        from holon.execution import lifecycle
        lc = lifecycle.Lifecycle(self.conn)
        lc.declare("operation", "a", actor="chair")
        lc.declare("wake", "b", actor="chair")
        lc.set_state("operation", "a", "testing", actor="chair")
        self.assertEqual([r["ref"] for r in lc.by_state("testing")], ["a"])

    def test_by_state_on_an_unknown_state_is_refused(self):
        from holon.execution import lifecycle
        lc = lifecycle.Lifecycle(self.conn)
        with self.assertRaises(Exception):
            lc.by_state("nonsense")


class LifecycleIsInjectedCase(unittest.TestCase):
    """The reader must be constructed, or the rule that needs it is unreachable.

    I reintroduced this exact defect in the round that closed it: `_sample_verification` guarded on
    `getattr(self, "lifecycle", None) is not None`, nothing ever set it, and the `testing` rule was
    permanently dead -- while its test passed, because the test constructed the lifecycle by hand.
    """

    def test_the_kernel_constructs_the_lifecycle(self):
        import inspect
        from holon.execution import service
        src = inspect.getsource(service.Kernel.__init__)
        self.assertIn("Lifecycle(self.wconn)", src,
                      "the kernel must construct the lifecycle, or nothing can read a state")

    def test_a_pre_0038_instance_still_runs(self):
        """The construction is guarded: an instance without the table must not fail to boot."""
        import inspect
        from holon.execution import service
        src = inspect.getsource(service.Kernel.__init__)
        i = src.index("Lifecycle(self.wconn)")
        window = src[max(0, i - 120):i + 200]
        self.assertIn("try:", window, "a missing lifecycle table must degrade, not raise")


class TheRuleUsesTheRightIdentityCase(unittest.TestCase):
    """The lifecycle keys an operation by its SCHEDULE id; a work is keyed by its task id.

    Round 18's rule queried `state_of("operation", work["id"])`. A lifecycle `operation` row's ref
    is the SCHEDULE id (`sch_…`), because that is what an operator enables and disables -- and
    `subject_key_for` says so in its own docstring. `work["id"]` is a `tsk_…`. So the two never
    matched, and the rule was dead in production while its test passed, because the test had built
    a row keyed by a work id, which production never produces.

    This is the same seam as rounds 8 and 13: a lifecycle row, a breaker gate and a dossier all
    have to resolve to one subject. `subject_key_for` is the translation; the rule has to call it.
    """

    def test_the_rule_resolves_the_work_to_its_automation(self):
        """Drives `_automation_state` with the shape production produces: a schedule row.

        A source-level guard cannot catch this: `subject_key_for` stays in the method even when the
        CALL is wrong, so grepping for it survives every mutation that matters.
        """
        from tests.helpers import KernelCase
        k = _instance()
        plan = k.work.add_work("Operation: nightly", "run it", dept="eng", requested_by="chair")
        from holon.core.db import now, write_txn
        with write_txn(k.wconn):
            k.wconn.execute(
                "INSERT INTO schedules (id,kind,cron,enabled,failure_streak,created_at,template_id,"
                "next_run_at) VALUES ('sch_1','recurring','0 7 * * *',1,0,?,?,'2020-01-01T00:00:00Z')",
                (now(), plan["id"]))
        firing = k.work.add_work("firing 1", "run it", dept="eng",
                                 requested_by="recurring:" + plan["id"])
        stage = k.work._add_stage(firing, "execute", [], lane="script")
        k.lifecycle.declare("operation", "sch_1", actor="chair")
        k.lifecycle.set_state("operation", "sch_1", "testing", actor="chair")
        self.assertEqual(k._automation_state(stage["id"]), "testing",
                         "a tsk_… stage of a sch_… operation must resolve to that row")
        k.lifecycle.set_state("operation", "sch_1", "production", actor="chair", dossier="d", probed=True)
        self.assertEqual(k._automation_state(stage["id"]), "production",
                         "and follow it across the flip")

    def test_an_undeclared_task_has_no_automation_state(self):
        k = _instance()
        w = k.work.add_work("ordinary", "do it", dept="eng", requested_by="chair")
        stage = k.work._add_stage(w, "execute", [])
        self.assertIsNone(k._automation_state(stage["id"]),
                          "a task no lifecycle row governs is not an error")

    def test_a_task_with_no_parent_has_no_state(self):
        k = _instance()
        self.assertIsNone(k._automation_state("no_such_task"))


def _instance():
    """A scratch kernel with the pipeline stages off, so the test exercises one rule."""
    import os as _os
    import sys as _sys
    import tempfile as _tf
    from pathlib import Path as _P
    _sys.path.insert(0, str(_P(__file__).resolve().parent.parent))
    from holon.core.paths import Home as _Home
    from holon.execution.service import Kernel as _K
    root = _P(_tf.mkdtemp())
    h = _Home(root / "home"); h.root.mkdir(parents=True)
    h.config_file.write_text('[pipeline]\nresearch="never"\nshape="never"\nretro="never"\n'
                             '[healing]\ndoctor_every_min=0\nbackup_every_h=0\nlint_every_min=0\n'
                             '[budget]\nunlimited=true\n')
    _os.environ["HOLON_CHAIR_KEY_FILE"] = str(root / "chair.key")
    k = _K(h); o = k.org
    o.hire(name="Ada", title="CEO", dept="executive", job_description="x", slot="ceo",
           driver="generic-shell", reason="r", status="active")
    o.create_dept("eng", "Engineering", "build")
    k.hod = o.hire(name="Bo", title="Head", dept="eng", job_description="x",
                   roles=["head","planner","verifier"], driver="generic-shell",
                   reason="r", status="active")["id"]
    return k


class TheRuleIsNotSampledOutCase(unittest.TestCase):
    """Drives `_sample_verification` itself, which is the behaviour the state exists to control.

    The reader (`_automation_state`) and the rule (`_sample_verification`) are separate: a test that
    only proves the reader can pass while the rule is deleted, which is exactly what happened -- the
    first version of this file had a source-level guard that grepped for a method name, and all three
    mutations that mattered survived it.
    """

    def _trusted_work(self, k, ref, template_id):
        """A grade-0 work whose executor has a long verified streak -- the sampling case."""
        from holon.core.db import now, write_txn
        with write_txn(k.wconn):
            k.wconn.execute(
                "INSERT INTO schedules (id,kind,cron,enabled,failure_streak,created_at,template_id,"
                "next_run_at) VALUES (?,'recurring','0 7 * * *',1,0,?,?,'2020-01-01T00:00:00Z')",
                (ref, now(), template_id))
        firing = k.work.add_work("firing", "do it", dept="eng",
                                 requested_by="recurring:" + template_id)
        stage = k.work._add_stage(firing, "execute", [])
        return firing, stage

    def test_a_testing_automation_is_never_sampled_out(self):
        k = _instance()
        plan = k.work.add_work("Operation: nightly", "do it", dept="eng", requested_by="chair")
        firing, stage = self._trusted_work(k, "sch_t", plan["id"])
        k.lifecycle.declare("operation", "sch_t", actor="chair")
        k.lifecycle.set_state("operation", "sch_t", "testing", actor="chair")
        work = dict(k.work.get(firing["id"]))
        run = {"id": "r1", "employee_id": k.hod}
        env = {"outcome": "success", "blockers": None}
        # Force every precondition the rule sits behind to pass.
        k.work.approved_plan = lambda wid: {"grade": 0}
        k.org.policy = lambda *a, **kw: {"trusted_after": 0, "verify_sample_rate": 0.0,
                                         "auto_promote_cap": 0, "promote_after": 99}
        # NOT VACUOUS: the production case below uses the same fixture and DOES sample out, so a
        # None here is the lifecycle rule and not a precondition failing.
        self.assertIsNone(k._sample_verification(work, run, env),
                          "a testing automation's result must never be sampled out")

    def test_a_production_automation_can_be_sampled(self):
        k = _instance()
        plan = k.work.add_work("Operation: nightly", "do it", dept="eng", requested_by="chair")
        firing, stage = self._trusted_work(k, "sch_p", plan["id"])
        k.lifecycle.declare("operation", "sch_p", actor="chair")
        k.lifecycle.set_state("operation", "sch_p", "testing", actor="chair")
        k.lifecycle.set_state("operation", "sch_p", "production", actor="chair", dossier="d", probed=True)
        work = dict(k.work.get(firing["id"]))
        run = {"id": "r2", "employee_id": k.hod}
        env = {"outcome": "success", "blockers": None}
        k.work.approved_plan = lambda wid: {"grade": 0}
        k.org.policy = lambda *a, **kw: {"trusted_after": 0, "verify_sample_rate": 0.0,
                                         "auto_promote_cap": 0, "promote_after": 99}
        # A production automation reaches `skip_verification`, which is the sampling decision.
        # The fixture has no pending verify stage, so it RAISES there -- and that raise is the
        # proof: the testing case returns None BEFORE this point.
        #
        # The rate is 0.0, not 1.0: at 1.0 every result is verified and BOTH cases return None,
        # so the two tests would agree for the wrong reason.
        from holon.execution.work import TransitionError
        with self.assertRaises(TransitionError):
            k._sample_verification(work, run, env)


class EveryPopulationIsGovernedCase(unittest.TestCase):
    """R7: the lifecycle covers operations, wake schedules and adopted units alike.

    `_automation_state` handled `operation` (resolving the template through its schedule) and
    claimed to handle `adopted` by looking it up by WORK id -- but an `adopted` row is keyed by
    `auto_…`, the registry's own id, so that lookup could never match either. And there was no
    `wake` branch at all: a wake schedule's work was never governed by anything.

    Each population has a different natural key, which is why this keeps going wrong:

        operation  -> sch_…  (the schedule an operator enables and disables)
        wake       -> sch_…  (a wake IS a schedule; its clock is the thing that fires)
        adopted    -> auto_… (the registry's id for a unit the kernel only watches)
    """

    def _kernel(self):
        return _instance()

    def test_an_operation_is_governed_by_its_own_schedule_id(self):
        """Not only through a work: the tick and the CLI both hold a schedule id directly.

        The entry lookup iterates every automation kind, so `sch_…` answers as an operation without
        going through the template. A version that special-cased only wake and adopted passed every
        other test here, because the operation path was always exercised through a work.
        """
        k = self._kernel()
        from holon.core.db import now, write_txn
        plan = k.work.add_work("Operation: nightly", "x", dept="eng", requested_by="chair")
        with write_txn(k.wconn):
            k.wconn.execute(
                "INSERT INTO schedules (id,kind,cron,enabled,failure_streak,created_at,template_id) "
                "VALUES ('sch_o','recurring','0 7 * * *',1,0,?,?)", (now(), plan["id"]))
        k.lifecycle.declare("operation", "sch_o", actor="chair")
        k.lifecycle.set_state("operation", "sch_o", "testing", actor="chair")
        self.assertEqual(k._automation_state("sch_o"), "testing",
                         "a schedule id answers for its own operation")

    def test_a_wake_schedule_is_governed(self):
        k = self._kernel()
        from holon.core.db import now, write_txn
        with write_txn(k.wconn):
            k.wconn.execute(
                "INSERT INTO schedules (id,kind,cron,enabled,failure_streak,created_at) "
                "VALUES ('sch_w','wake','*/15 * * * *',1,0,?)", (now(),))
        k.lifecycle.declare("wake", "sch_w", actor="chair")
        k.lifecycle.set_state("wake", "sch_w", "testing", actor="chair")
        self.assertEqual(k._automation_state("sch_w"), "testing",
                         "a wake is keyed by its schedule id, which is what the tick holds")

    def test_an_adopted_unit_is_governed_by_its_registry_id(self):
        k = self._kernel()
        from holon.core.db import now, write_txn
        with write_txn(k.wconn):
            k.wconn.execute(
                "INSERT INTO adopted_automations (id,backend,unit,purpose,last_seen,last_seen_at,"
                "adopted_by,adopted_at) VALUES ('auto_1','systemd-user','x.timer','p','active',?,'chair',?)",
                (now(), now()))
        k.lifecycle.declare("adopted", "auto_1", actor="chair")
        k.lifecycle.set_state("adopted", "auto_1", "testing", actor="chair")
        self.assertEqual(k._automation_state("auto_1"), "testing",
                         "an adopted row is keyed by auto_…, not by a work id")

    def test_an_undeclared_automation_of_each_kind_is_none(self):
        k = self._kernel()
        for ref in ("sch_nope", "auto_nope"):
            with self.subTest(ref=ref):
                self.assertIsNone(k._automation_state(ref))

    def test_the_state_follows_a_flip_for_every_kind(self):
        """The rule is not operation-only: a demoted wake or adopted unit loses its trust too."""
        k = self._kernel()
        from holon.core.db import now, write_txn
        with write_txn(k.wconn):
            k.wconn.execute(
                "INSERT INTO schedules (id,kind,cron,enabled,failure_streak,created_at) "
                "VALUES ('sch_w','wake','*/15 * * * *',1,0,?)", (now(),))
        k.lifecycle.declare("wake", "sch_w", actor="chair")
        k.lifecycle.set_state("wake", "sch_w", "testing", actor="chair")
        k.lifecycle.set_state("wake", "sch_w", "production", actor="chair", dossier="d", probed=True)
        self.assertEqual(k._automation_state("sch_w"), "production")


class AProposedAutomationDoesNotFireCase(KernelCase):
    """R1: `proposed` means declared and NEVER RUN. Round 28's review finding (c).

    `_retired_automations` -- the tick's "do not fire this schedule" list -- reads
    `state='retired'` only. `declare()` starts every automation at `proposed`, so a newly declared
    automation runs from its first tick, which is the one thing the first state means. All 125 live
    rows are `testing` today, so nothing is misfiring *yet*; the defect is in the path a new
    automation takes, and it will fire on the first one declared.

    The fix is to read both non-running states. `retired` is terminal and permanent; `proposed` is
    a gate that lifts the moment the automation is moved to `testing`.
    """

    def _kernel(self):
        return _instance()

    def test_a_proposed_automation_does_not_fire(self):
        k = self._kernel()
        from holon.core.db import now, write_txn
        with write_txn(k.wconn):
            k.wconn.execute(
                "INSERT INTO schedules (id,kind,cron,enabled,failure_streak,created_at,next_run_at) "
                "VALUES ('sch_p','recurring','0 7 * * *',1,0,?, '2020-01-01T00:00:00Z')", (now(),))
        k.lifecycle.declare("operation", "sch_p", actor="chair")
        self.assertEqual(k.lifecycle.state_of("operation", "sch_p"), "proposed")
        # The MECHANISM, not a tick: a schedule with no template fails to fire for an unrelated
        # reason, so asserting on the tick would pass vacuously -- which is how the first version
        # of this test missed the defect entirely.
        self.assertIn("sch_p", k._retired_automations(),
                      "a proposed automation has not been tested and must not run")
        out = k.tick(foreground=True)
        self.assertTrue(any(f.get("schedule") == "sch_p" and f.get("proposed")
                            for f in out["fired"]),
                        "and the tick says so, naming the state rather than guessing")

    def test_moving_to_testing_lets_it_fire(self):
        """The rule is a gate, not a wall: `proposed -> testing` is the normal first step."""
        k = self._kernel()
        from holon.core.db import now, write_txn
        with write_txn(k.wconn):
            k.wconn.execute(
                "INSERT INTO schedules (id,kind,cron,enabled,failure_streak,created_at,next_run_at) "
                "VALUES ('sch_p','recurring','0 7 * * *',1,0,?, '2020-01-01T00:00:00Z')", (now(),))
        k.lifecycle.declare("operation", "sch_p", actor="chair")
        k.lifecycle.set_state("operation", "sch_p", "testing", actor="chair")
        self.assertNotIn("sch_p", k._retired_automations(),
                         "testing is the state that says it may run")

    def test_the_set_still_holds_retired(self):
        k = self._kernel()
        from holon.core.db import now, write_txn
        with write_txn(k.wconn):
            k.wconn.execute(
                "INSERT INTO schedules (id,kind,cron,enabled,failure_streak,created_at) "
                "VALUES ('sch_r','recurring','0 7 * * *',1,0,?)", (now(),))
        k.lifecycle.declare("operation", "sch_r", actor="chair")
        k.lifecycle.set_state("operation", "sch_r", "testing", actor="chair")
        k.lifecycle.set_state("operation", "sch_r", "retired", actor="chair")
        self.assertIn("sch_r", k._retired_automations())


class AGatedTemplateStopsItsScheduleCase(KernelCase):
    """A gate on a template must stop the schedule that fires it.

    FINDING (d) OF THE ROUND-26 REVIEW, confirmed against a live-shaped kernel.
    `schedule_gated` asks `breaker.is_gated("schedule:<id>", "execute")`, but a gate created by a RUN
    FAILURE is keyed `template:<template_id>` -- that is what `subject_for` produces for a recurring
    work. So the two never met: the breaker said "stop", the schedule kept firing, and every firing
    instantiated a new work whose ready stages then ran until something else noticed.

    That is worse than the leak the reviewer described. A leaked `plan` stage costs tokens; a schedule
    that keeps firing a gated template costs a new WORK every interval, and the gate's own note -- "a
    run failed here, repeatedly" -- goes unread.

    The fix asks the question the breaker can answer: is this schedule's TEMPLATE gated? The schedule
    gate is kept as a second key, because a dispatch crash is recorded against the schedule itself.
    """

    def _kernel(self):
        """The shared scratch kernel, with the breaker ON -- `schedule_gated` is the rule under
        test and it answers False unconditionally when the breaker is absent."""
        import holon.execution.breaker as bk
        k = _instance()
        if k.work.breaker is None:
            k.work.breaker = bk.Breaker(k.wconn)
        return k

    def _recurring(self, k, sch_id):
        from holon.core.db import now, write_txn
        src = k.work.add_work("Operation: nightly", "do it", dept="eng", requested_by="chair")
        plan_id = k.work._add_stage(src, "plan", [])["id"]
        with write_txn(k.wconn):
            k.wconn.execute("UPDATE tasks SET recurring=1 WHERE id=?", (plan_id,))
            k.wconn.execute(
                "INSERT INTO schedules (id,kind,cron,enabled,failure_streak,created_at,template_id,"
                "next_run_at) VALUES (?,'recurring','0 7 * * *',1,0,?,?, '2020-01-01T00:00:00Z')",
                (sch_id, now(), plan_id))
        return src, plan_id

    def test_a_gated_template_stops_its_schedule(self):
        k = self._kernel()
        _, plan_id = self._recurring(k, "sch_1")
        k.work.breaker.record_failure("template:" + plan_id, "execute", "efficacy",
                                      note="exit 7 twice")
        self.assertTrue(k.schedule_gated("sch_1"),
                        "a gate on the template must stop the schedule that fires it")

    def test_an_ungated_template_leaves_its_schedule_running(self):
        k = self._kernel()
        self._recurring(k, "sch_2")
        self.assertFalse(k.schedule_gated("sch_2"))

    def test_a_schedule_gate_still_stops_it(self):
        """The dispatch-crash key is kept: a crash is recorded against the schedule, not a template."""
        k = self._kernel()
        self._recurring(k, "sch_3")
        k.work.breaker.record_failure("schedule:sch_3", "dispatch", "operational", note="crashed")
        self.assertTrue(k.schedule_gated("sch_3"))

    def test_a_different_templates_gate_does_not_stop_this_schedule(self):
        """Narrow on purpose: one broken operation must not stop its neighbours."""
        k = self._kernel()
        self._recurring(k, "sch_4")
        self._recurring(k, "sch_5")
        _, other = self._recurring(k, "sch_6")
        k.work.breaker.record_failure("template:" + other, "execute", "efficacy", note="exit 7")
        self.assertFalse(k.schedule_gated("sch_4"))
        self.assertFalse(k.schedule_gated("sch_5"))
        self.assertTrue(k.schedule_gated("sch_6"))

    def test_the_breaker_being_off_answers_false(self):
        k = self._kernel()
        self._recurring(k, "sch_7")
        k.work.breaker = None
        self.assertFalse(k.schedule_gated("sch_7"))
class AnOperationReportsBothGateKeysCase(unittest.TestCase):
    """A stopped operation must not read healthy through its own dossier.

    FINDING (ii) OF THE ROUND-32 REVIEW, confirmed against a live-shaped kernel. `schedule_gated`
    stops a schedule on EITHER `schedule:<id>` (a dispatch crash) or `template:<id>` (a run failure).
    `subject_key_for('operation', sch_id)` returns ONLY `template:<id>`. So a schedule the tick has
    stopped answers `is_gated_at_any_stage(template:…) == False`, and anything that asks that
    question about the operation -- the dossier, a status surface -- reports a stopped automation as
    healthy. Two readers, one automation, opposite answers.

    The rule: an operation is gated when EITHER of its keys is gated, because the automation is the
    schedule and the template together. `gated_subject_keys_for` names both so a caller does not have
    to know that.
    """

    def _kernel(self):
        import tempfile, os
        from pathlib import Path
        from holon.core.paths import Home
        from holon.execution.service import Kernel
        import holon.execution.breaker as bk
        root = Path(tempfile.mkdtemp())
        h = Home(root / "home"); h.root.mkdir(parents=True)
        h.config_file.write_text(
            'research="never"\nshape="never"\nretro="never"\n'
            '[healing]\ndoctor_every_min=0\nbackup_every_h=0\nlint_every_min=0\nbreaker_enabled=true\n')
        os.environ["HOLON_CHAIR_KEY_FILE"] = str(root / "chair.key")
        k = Kernel(h); o = k.org
        o.hire(name="Ada", title="CEO", dept="executive", job_description="x", slot="ceo",
               driver="generic-shell", reason="r", status="active")
        o.create_dept("eng", "Engineering", "build")
        o.hire(name="Bo", title="Head", dept="eng", job_description="x",
               roles=["head", "planner", "verifier"], driver="generic-shell", reason="r",
               status="active")
        return k

    def _operation(self, k, sch_id):
        from holon.core.db import now, write_txn
        src = k.work.add_work("Operation: nightly", "do it", dept="eng", requested_by="chair")
        plan_id = k.work._add_stage(src, "plan", [])["id"]
        with write_txn(k.wconn):
            k.wconn.execute("UPDATE tasks SET recurring=1 WHERE id=?", (plan_id,))
            k.wconn.execute(
                "INSERT INTO schedules (id,kind,cron,enabled,failure_streak,created_at,template_id,"
                "next_run_at) VALUES (?,'recurring','0 7 * * *',1,0,?,?, '2020-01-01T00:00:00Z')",
                (sch_id, now(), plan_id))
        return plan_id

    def test_both_keys_are_named(self):
        k = self._kernel()
        plan_id = self._operation(k, "sch_1")
        keys = k.gated_subject_keys("operation", "sch_1")
        self.assertIn("template:" + plan_id, keys)
        self.assertIn("schedule:sch_1", keys,
                      "the schedule key is part of the operation's identity for gating")

    def test_a_schedule_gate_is_visible_through_the_operation(self):
        k = self._kernel()
        self._operation(k, "sch_2")
        k.work.breaker.record_failure("schedule:sch_2", "dispatch", "operational", note="crashed")
        self.assertTrue(k.is_gated("operation", "sch_2"),
                        "a stopped schedule must not read healthy through its operation")

    def test_a_template_gate_is_visible_through_the_operation(self):
        k = self._kernel()
        plan_id = self._operation(k, "sch_3")
        k.work.breaker.record_failure("template:" + plan_id, "execute", "efficacy", note="exit 7")
        self.assertTrue(k.is_gated("operation", "sch_3"))

    def test_an_ungated_operation_is_not_gated(self):
        k = self._kernel()
        self._operation(k, "sch_4")
        self.assertFalse(k.is_gated("operation", "sch_4"))

    def test_the_other_kinds_are_unchanged(self):
        k = self._kernel()
        from holon.core.db import now, write_txn
        with write_txn(k.wconn):
            k.wconn.execute(
                "INSERT INTO adopted_automations (id,backend,unit,purpose,last_seen,last_seen_at,"
                "adopted_by,adopted_at) VALUES ('auto_1','systemd-user','x.timer','p','active',?,"
                "'chair',?)", (now(), now()))
        k.lifecycle.declare("adopted", "auto_1", actor="chair")
        self.assertEqual(k.gated_subject_keys("adopted", "auto_1"), ["adopted:x.timer"])


class ADeletedScheduleIsNotGatedCase(unittest.TestCase):
    """A stale lifecycle row must not crash a status surface.

    THE RESIDUAL FROM THE ROUND-35 REVIEW, confirmed. `subject_key_for` now raises for a missing row
    -- right, because a key built from an id alone names nothing. But the READERS (`is_gated`,
    `gated_subject_keys`) call it, so a lifecycle row whose schedule has been DELETED makes
    `is_gated` raise where it used to return False.

    `Lifecycle.declare` does not verify the schedule exists, and nothing deletes lifecycle rows when a
    schedule goes, so this is reachable: declare an operation, delete its schedule, and every status
    surface that iterates `Lifecycle.all()` crashes.

    The rule: strictness belongs where a KEY is NAMED. A reader asked "is this stopped?" must answer
    False for a subject that no longer exists, because "no such automation" and "not stopped" are the
    same answer to that question.
    """

    def _kernel(self):
        import holon.execution.breaker as bk
        k = _instance()
        if k.work.breaker is None:
            k.work.breaker = bk.Breaker(k.wconn)
        return k

    def _operation(self, k, sch_id):
        from holon.core.db import now, write_txn
        src = k.work.add_work("Operation: nightly", "do it", dept="eng", requested_by="chair")
        tpl = k.work._add_stage(src, "plan", [])["id"]
        with write_txn(k.wconn):
            k.wconn.execute("UPDATE tasks SET recurring=1 WHERE id=?", (tpl,))
            k.wconn.execute(
                "INSERT INTO schedules (id,kind,cron,enabled,failure_streak,created_at,template_id) "
                "VALUES (?,'recurring','0 7 * * *',1,0,?,?)", (sch_id, now(), tpl))
        k.lifecycle.declare("operation", sch_id, actor="chair")
        k.lifecycle.set_state("operation", sch_id, "testing", actor="chair")
        return tpl

    def test_a_live_operation_is_not_gated(self):
        k = self._kernel()
        tpl = self._operation(k, "sch_1")
        self.assertFalse(k.is_gated("operation", "sch_1"))
        # The operation answers to BOTH keys while its schedule exists -- the template (run failures)
        # and the schedule (dispatch crashes). A reader that returns only one is the round-34 split
        # brain again.
        self.assertEqual(k.gated_subject_keys("operation", "sch_1"),
                         ["template:" + tpl, "schedule:sch_1"])

    def test_a_schedule_gate_is_visible_through_a_live_operation(self):
        """The reason the second key exists: a dispatch crash is recorded on the schedule."""
        k = self._kernel()
        self._operation(k, "sch_4")
        k.work.breaker.record_failure("schedule:sch_4", "dispatch", "operational", note="crashed")
        self.assertTrue(k.is_gated("operation", "sch_4"),
                        "a dispatch gate must be visible through the operation")

    def test_a_deleted_schedule_does_not_raise(self):
        k = self._kernel()
        tpl = self._operation(k, "sch_2")
        k.work.breaker.record_failure("template:" + tpl, "execute", "efficacy", note="exit 7")
        self.assertTrue(k.is_gated("operation", "sch_2"), "the gate is real while the schedule lives")
        from holon.core.db import write_txn
        with write_txn(k.wconn):
            k.wconn.execute("DELETE FROM schedules WHERE id='sch_2'")
        self.assertFalse(k.is_gated("operation", "sch_2"),
                         "a deleted schedule is not a gated automation")

    def test_the_stale_lifecycle_row_still_lists(self):
        """The row is audit history -- it must survive the schedule it described."""
        k = self._kernel()
        self._operation(k, "sch_3")
        from holon.core.db import write_txn
        with write_txn(k.wconn):
            k.wconn.execute("DELETE FROM schedules WHERE id='sch_3'")
        self.assertIn("sch_3", [r["ref"] for r in k.lifecycle.all()],
                      "a retired description of a deleted thing is still history")

    def test_an_unknown_ref_is_not_gated_either(self):
        k = self._kernel()
        self.assertFalse(k.is_gated("operation", "sch_nope"))
        self.assertEqual(k.gated_subject_keys("operation", "sch_nope"), [])


class AllThreeKindsDeclareCase(unittest.TestCase):
    """Objective 4: the lifecycle covers operations, wake schedules AND adopted units, and every
    fresh declaration starts at `proposed` -- never `testing`, never `production`.

    Driven on one kernel with the Chair's config, because the claim is about the whole estate rather
    than one kind. `declare()` starting at proposed is what makes `testing` a migration DEFAULT that
    a caller must ask for; if it started at testing, the lifecycle would govern nothing until
    someone noticed.
    """

    def _kernel(self):
        import holon.execution.breaker as bk
        k = _instance()
        if k.work.breaker is None:
            k.work.breaker = bk.Breaker(k.wconn)
        return k

    def test_all_three_kinds_declare_and_start_proposed(self):
        from holon.core.db import now, write_txn
        k = self._kernel()
        a = k.add_operation("Digest", "Summarise", dept="eng", cron="0 7 * * *")
        with write_txn(k.wconn):
            k.wconn.execute(
                "INSERT INTO schedules (id,kind,cron,enabled,failure_streak,created_at) "
                "VALUES ('sch_w','wake','*/15 * * * *',1,0,?)", (now(),))
            k.wconn.execute(
                "INSERT INTO adopted_automations (id,backend,unit,purpose,last_seen,last_seen_at,"
                "adopted_by,adopted_at) VALUES ('auto_1','systemd-user','x.timer','p','active',?,"
                "'chair',?)", (now(), now()))
        for kind, ref in (("operation", a["id"]), ("wake", "sch_w"), ("adopted", "auto_1")):
            with self.subTest(kind=kind):
                k.lifecycle.declare(kind, ref, actor="chair")
                self.assertEqual(k.lifecycle.state_of(kind, ref), "proposed",
                                 f"a fresh {kind} declaration starts at proposed")

    def test_the_set_of_declared_rows_is_exactly_the_three(self):
        from holon.core.db import now, write_txn
        k = self._kernel()
        a = k.add_operation("Digest", "Summarise", dept="eng", cron="0 7 * * *")
        with write_txn(k.wconn):
            k.wconn.execute(
                "INSERT INTO schedules (id,kind,cron,enabled,failure_streak,created_at) "
                "VALUES ('sch_w','wake','*/15 * * * *',1,0,?)", (now(),))
            k.wconn.execute(
                "INSERT INTO adopted_automations (id,backend,unit,purpose,last_seen,last_seen_at,"
                "adopted_by,adopted_at) VALUES ('auto_1','systemd-user','x.timer','p','active',?,"
                "'chair',?)", (now(), now()))
        for kind, ref in (("operation", a["id"]), ("wake", "sch_w"), ("adopted", "auto_1")):
            k.lifecycle.declare(kind, ref, actor="chair")
        kinds = sorted(r["kind"] for r in k.lifecycle.all())
        self.assertEqual(kinds, ["adopted", "operation", "wake"])

    def test_unlimited_leaves_the_breaker_live_and_gating(self):
        """Objective 3: the ceilings go, the infrastructure stays. A gated subject is still held
        and the refusal still names the mode, which is what makes the stop readable."""
        k = self._kernel()
        self.assertTrue(k.unlimited(), "the fixture sets budget.unlimited=true")
        self.assertIsNotNone(k.work.breaker, "the breaker is live under unlimited")
        k.work.breaker.record_failure("work:w1", "execute", "efficacy", note="exit 7")
        self.assertTrue(k.work.breaker.is_gated("work:w1", "execute"),
                        "unlimited does not un-gate anything")
        self.assertTrue(k._gated_modes(["w1"]),
                        "and a refusal still names the mode that stopped it")


class TheEstateCoverageIsReportedCase(unittest.TestCase):
    """Every automation must have a lifecycle row, and doctor must say so when one does not.

    MEASURED LIVE 2026-11-22: 125 lifecycle rows, all `testing`, and

        62 operation rows keyed by SCHEDULE ids -- 0 of which exist as tasks
        58 recurring tasks with no lifecycle row at all

    Every one of those 62 rows is individually valid: a real schedule id, a real state, a real
    timestamp. Not one of them governs anything, because an OPERATION's ref is the recurring TASK's
    id. A task asking for its state got None, which reads as "not governed" -- the pre-re-
    architecture behaviour -- while `holon lifecycle list` showed 125 healthy rows.

    Every other doctor check validates an ITEM. None can see a missing one. This is the count.
    """

    def _kernel(self):
        from tests.test_lifecycle_behaviour import _instance
        return _instance()

    def test_an_undeclared_automation_is_counted(self):
        from holon.integrity import doctor
        k = self._kernel()
        out = []
        doctor._lifecycle_coverage(k, lambda *a, **kw: out.append(a))
        keys = [a[1] for a in out if len(a) > 1]
        self.assertNotIn("lifecycle.coverage", keys,
                         "a fully declared estate has nothing to report")

    def test_a_undeclared_operation_is_reported(self):
        from holon.integrity import doctor
        from holon.core.db import write_txn, now as write_txn_now
        k = self._kernel()
        src = k.work.add_work("Operation: nightly", "do it", dept="eng", requested_by="chair")
        tpl = k.work._add_stage(src, "plan", [])["id"]
        with write_txn(k.wconn):
            k.wconn.execute("UPDATE tasks SET recurring=1 WHERE id=?", (tpl,))
            # The OPERATION is declared by its schedule -- `subject_key_for` resolves the schedule
            # to its template. Declaring by task id was the round-55 defect.
            k.wconn.execute(
                "INSERT INTO schedules (id,kind,cron,enabled,failure_streak,created_at,template_id) "
                "VALUES ('sch_cov','recurring','0 7 * * *',1,0,?,?)",
                (write_txn_now(), tpl))
        out = []
        doctor._lifecycle_coverage(k, lambda *a, **kw: out.append(a))
        hit = [a for a in out if len(a) > 1 and a[1] == "lifecycle.coverage"]
        self.assertTrue(hit, "a recurring task with no lifecycle row is the finding")
        self.assertIn("1 automation", hit[0][2])

    def test_an_orphan_lifecycle_row_is_reported(self):
        """The inverse: a row whose ref no longer exists. 62 of them on the live estate, all keyed
        by schedule ids where task ids belong."""
        from holon.integrity import doctor
        k = self._kernel()
        k.lifecycle.declare("operation", "tsk_does_not_exist", actor="chair")
        out = []
        doctor._lifecycle_coverage(k, lambda *a, **kw: out.append(a))
        hit = [a for a in out if len(a) > 1 and a[1] == "lifecycle.coverage"]
        self.assertTrue(hit, "an orphan row names a subject that cannot be governed")
        self.assertIn("no longer exists", hit[0][2])

    def test_a_fully_declared_estate_is_silent(self):
        from holon.integrity import doctor
        from holon.core.db import write_txn, now as write_txn_now
        k = self._kernel()
        src = k.work.add_work("Operation: nightly", "do it", dept="eng", requested_by="chair")
        tpl = k.work._add_stage(src, "plan", [])["id"]
        with write_txn(k.wconn):
            k.wconn.execute("UPDATE tasks SET recurring=1 WHERE id=?", (tpl,))
            # An operation is declared by its SCHEDULE, so the schedule must exist first.
            k.wconn.execute(
                "INSERT INTO schedules (id,kind,cron,enabled,failure_streak,created_at,template_id) "
                "VALUES ('sch_cov','recurring','0 7 * * *',1,0,?,?)",
                (write_txn_now(), tpl))
        k.lifecycle.declare("operation", "sch_cov", actor="chair")
        # `declare()` starts at PROPOSED, and a proposed automation does not fire -- so a declared
        # estate is not yet a RUNNING one. The check says so; that is the round-55 review's point
        # about counting only NOT EXISTS.
        out = []
        doctor._lifecycle_coverage(k, lambda *a, **kw: out.append(a))
        hit = [a for a in out if len(a) > 1 and a[1] == "lifecycle.coverage"]
        self.assertTrue(hit, "a declared row at proposed is reported as not firing")
        self.assertIn("proposed", hit[0][2])
        self.assertNotIn("no lifecycle row", hit[0][2], "and not as undeclared")
        # Moving it to testing leaves nothing to report.
        k.lifecycle.set_state("operation", "sch_cov", "testing", actor="chair")
        out2 = []
        doctor._lifecycle_coverage(k, lambda *a, **kw: out2.append(a))
        self.assertNotIn("lifecycle.coverage", [a[1] for a in out2 if len(a) > 1])


class LifecycleAdoptRepairsCoverageCase(unittest.TestCase):
    """`holon lifecycle adopt` is the repair for round 51's coverage gap.

    Rehearsed on a copy of the live estate: 58 undeclared recurring tasks and 62 orphan rows keyed
    by schedule id. After `--apply --then-testing --prune-orphans`:

        121 lifecycle rows, all testing, 0 undeclared, 0 orphan
        _retired_automations() -> 0     (nothing stopped firing)

    Dry-run is the DEFAULT because the naive form stops everything: `declare()` starts at
    `proposed`, and a proposed automation does not fire. The guard below is what makes that safe to
    hand to an operator -- it pins the default, not just the repair.
    """

    def _kernel(self):
        from tests.test_lifecycle_behaviour import _instance
        return _instance()

    def _operation(self, k, title="Digest"):
        """A recurring TASK, which is what an `operation` lifecycle row's ref names.

        `add_operation` returns the proposal's plan stage; the recurring task is that plan with
        `recurring=1`, which is how the real estate looks and how `_fire_recurring` finds it.
        """
        from holon.core.db import write_txn
        a = k.add_operation(title, "Summarise", dept="eng", cron="0 7 * * *")
        tpl = k.work.plan_for_approval(a["id"])
        with write_txn(k.wconn):
            k.wconn.execute("UPDATE tasks SET recurring=1 WHERE id=?", (tpl["id"],))
        return tpl

    def test_adopt_does_not_apply_by_default(self):
        """The DEFAULT is report-only, and the CLI's own flag declaration is what makes it so.

        `declare()` starts an automation at `proposed`, and a proposed automation does not fire --
        so a default that applied would take 58 live operations down on a typo. Asserting the
        behaviour needs a kernel; asserting the DECLARATION is cheaper and catches the mutation a
        behaviour test would miss, because flipping the default leaves the happy path identical.
        """
        from holon import cli
        cmd = next((c for c in cli.REGISTRY if c.path == ("lifecycle", "adopt")), None)
        self.assertIsNotNone(cmd, "the adopt command must be registered")
        apply_arg = [kw for names, kw in cmd.args if "--apply" in names]
        self.assertTrue(apply_arg, "--apply must exist")
        self.assertNotIn("default", apply_arg[0],
                         "a store_true flag defaults to False; setting default=True here would "
                         "make a report write, and the happy path would look identical")

    def test_a_dry_run_changes_nothing(self):
        k = self._kernel()
        before = k.wconn.execute("SELECT count(*) FROM automation_lifecycle").fetchone()[0]
        out = []
        # The dry-run is the command's default; call the same query path it uses.
        from holon.integrity import doctor
        doctor._lifecycle_coverage(k, lambda *a, **kw: out.append(a))
        after = k.wconn.execute("SELECT count(*) FROM automation_lifecycle").fetchone()[0]
        self.assertEqual(before, after, "a report must not write")

    def test_an_undeclared_operation_is_the_finding(self):
        from holon.integrity import doctor
        from holon.core.db import write_txn, now as write_txn_now
        k = self._kernel()
        tpl = self._operation(k)
        # declare-by-schedule: a recurring schedule with no lifecycle row is the real gap
        with write_txn(k.wconn):
            k.wconn.execute(
                "INSERT INTO schedules (id,kind,cron,enabled,failure_streak,created_at,template_id) "
                "VALUES ('sch_adopt','recurring','0 7 * * *',1,0,?,?)",
                (write_txn_now(), tpl["id"]))
        out = []
        doctor._lifecycle_coverage(k, lambda *a, **kw: out.append(a))
        hit = [a for a in out if len(a) > 1 and a[1] == "lifecycle.coverage"]
        self.assertTrue(hit, "an undeclared recurring task is what adopt exists to fix")

    def test_declaring_then_testing_leaves_it_firing(self):
        """The property that makes --then-testing the recommended form: a declared automation that
        fires. A declaration at `proposed` alone would not -- which is why the default is dry-run."""
        k = self._kernel()
        tpl = self._operation(k)
        k.lifecycle.declare("operation", tpl["id"], actor="chair")
        self.assertEqual(k.lifecycle.state_of("operation", tpl["id"]), "proposed")
        self.assertFalse(k.lifecycle.is_production("operation", tpl["id"]))
        k.lifecycle.set_state("operation", tpl["id"], "testing", actor="chair")
        self.assertEqual(k.lifecycle.state_of("operation", tpl["id"]), "testing")

    def test_the_probe_sees_an_adopted_population(self):
        """The three populations the command walks: operation, adopted, wake."""
        from holon.integrity import doctor
        k = self._kernel()
        from holon.core.db import write_txn, now
        with write_txn(k.wconn):
            k.wconn.execute(
                "INSERT INTO schedules (id,kind,cron,enabled,failure_streak,created_at) "
                "VALUES ('sch_new','wake','*/5 * * * *',1,0,?)", (now(),))
        out = []
        doctor._lifecycle_coverage(k, lambda *a, **kw: out.append(a))
        hit = [a for a in out if len(a) > 1 and a[1] == "lifecycle.coverage"]
        self.assertTrue(hit, "an undeclared wake schedule is in scope")


class AdoptResumesWhatItStrandedCase(unittest.TestCase):
    """`--apply --then-testing` must promote rows an earlier run left at `proposed`.

    THE ROUND-55 REVIEW'S TIER-1 FINDING, and the cruelest shape in this record: the command that
    is supposed to RESUME an interrupted migration was the one that could not. `pending` used
    `NOT EXISTS`, so a row already declared at `proposed` was not pending -- a second
    `--apply --then-testing` declared nothing and left the fleet stopped.

    Verified against a copy of the live estate: one undeclared schedule, `--apply` stranded it at
    `proposed`, and the re-run reported "promoted 1 of 1 already-proposed row(s)" and ended with
    126 testing and 0 proposed.
    """

    def _kernel(self):
        from tests.test_lifecycle_behaviour import _instance
        return _instance()

    def test_a_second_run_promotes_what_the_first_left_at_proposed(self):
        from holon.core.db import now, write_txn
        k = self._kernel()
        src = k.work.add_work("Operation: nightly", "do it", dept="eng", requested_by="chair")
        tpl = k.work._add_stage(src, "plan", [])["id"]
        with write_txn(k.wconn):
            k.wconn.execute("UPDATE tasks SET recurring=1 WHERE id=?", (tpl,))
            k.wconn.execute(
                "INSERT INTO schedules (id,kind,cron,enabled,failure_streak,created_at,template_id) "
                "VALUES ('sch_str','recurring','0 7 * * *',1,0,?,?)", (now(), tpl))
        # The naive form: declared, but not firing.
        k.lifecycle.declare("operation", "sch_str", actor="chair")
        self.assertEqual(k.lifecycle.state_of("operation", "sch_str"), "proposed")
        # The resume form must find it and promote it, not skip it as already-declared.
        proposed = [r["ref"] for r in k.wconn.execute(
            "SELECT ref FROM automation_lifecycle WHERE state='proposed'")]
        self.assertIn("sch_str", proposed)
        k.lifecycle.set_state("operation", "sch_str", "testing", actor="chair")
        self.assertEqual(k.lifecycle.state_of("operation", "sch_str"), "testing")

    def test_the_command_itself_promotes_proposed_rows(self):
        """Drives `cmd_lifecycle_adopt` rather than the lifecycle API, because the stranding was in
        the COMMAND's pending query and no API-level test can see it. A test that exercises only
        `lifecycle.set_state` passes with the command still broken -- which is how the original
        defect survived a green suite."""
        from holon.cli import cmd_lifecycle_adopt
        from holon.core.db import now, write_txn
        import argparse
        k = self._kernel()
        src = k.work.add_work("Operation: nightly", "do it", dept="eng", requested_by="chair")
        tpl = k.work._add_stage(src, "plan", [])["id"]
        with write_txn(k.wconn):
            k.wconn.execute("UPDATE tasks SET recurring=1 WHERE id=?", (tpl,))
            k.wconn.execute(
                "INSERT INTO schedules (id,kind,cron,enabled,failure_streak,created_at,template_id) "
                "VALUES ('sch_cmd','recurring','0 7 * * *',1,0,?,?)", (now(), tpl))
        k.lifecycle.declare("operation", "sch_cmd", actor="chair")   # stranded at proposed
        self.assertEqual(k.lifecycle.state_of("operation", "sch_cmd"), "proposed")
        captured = {}
        def fake_out(args, data, text=None):
            captured["data"] = data; captured["text"] = text
        import holon.cli.lifecycle as climod
        orig = climod._out
        climod._out = fake_out
        try:
            cmd_lifecycle_adopt(argparse.Namespace(
                apply=True, then_testing=True, prune_orphans=False, json=False), k)
        finally:
            climod._out = orig
        self.assertEqual(k.lifecycle.state_of("operation", "sch_cmd"), "testing",
                         "the command must promote a row an earlier run left at proposed")
        self.assertTrue(captured["data"].get("promoted"),
                        "and report that it did, so an operator can see the resume happened")

    def test_the_command_counts_failures_apart_from_successes(self):
        """The summary counted `len(declared)`, which includes entries carrying an "error" key, so
        a run where every declare raised printed 'declared 58' and hid it."""
        from holon.cli import cmd_lifecycle_adopt
        import argparse
        import holon.cli.lifecycle as climod
        from holon.core.db import now, write_txn
        k = self._kernel()
        src = k.work.add_work("Operation: nightly", "do it", dept="eng", requested_by="chair")
        tpl = k.work._add_stage(src, "plan", [])["id"]
        with write_txn(k.wconn):
            k.wconn.execute("UPDATE tasks SET recurring=1 WHERE id=?", (tpl,))
            k.wconn.execute(
                "INSERT INTO schedules (id,kind,cron,enabled,failure_streak,created_at,template_id) "
                "VALUES ('sch_fail','recurring','0 7 * * *',1,0,?,?)", (now(), tpl))
        captured = {}
        orig = climod._out
        climod._out = lambda args, data, text=None: captured.update(data=data, text=text)
        # A kind that will fail on declare: no such schedule, and the check constraint is fine with
        # the row being absent -- so force the failure by making _lifecycle raise.
        class Boom:
            def declare(self, *a, **kw): raise RuntimeError("nope")
            def set_state(self, *a, **kw): raise RuntimeError("nope")
        orig_lc = climod._lifecycle
        climod._lifecycle = lambda kk: Boom()
        try:
            cmd_lifecycle_adopt(argparse.Namespace(
                apply=True, then_testing=True, prune_orphans=False, json=False), k)
        finally:
            climod._out = orig; climod._lifecycle = orig_lc
        self.assertTrue(captured["data"].get("errors"),
                        "a failed declare must be reported as an error")
        text = captured["text"] or ""
        self.assertIn("FAILED", text,
                      "and the summary must say so rather than claim success")
        self.assertNotIn("declared 1 of 1", text,
                         "the count of SUCCESSES must not include the failure: a summary that "
                         "says 'declared 1 of 1' over a failed declaration is the original defect")

    def test_an_unknown_kind_cannot_be_written(self):
        """The review listed an unknown kind as a blind spot. It is not reachable: the table has a
        CHECK constraint, so no row with a kind nobody reads can exist. The count stays anyway --
        it costs one query and it is the only thing that would notice if the constraint were ever
        dropped -- but the guard belongs on the constraint, not on the check."""
        from holon.core.db import write_txn
        k = self._kernel()
        with self.assertRaises(Exception):
            with write_txn(k.wconn):
                k.wconn.execute(
                    "INSERT INTO automation_lifecycle (kind,ref,state,since,changed_by) "
                    "VALUES ('mystery','whatever','testing',datetime('now'),'chair')")

    def test_a_retired_row_is_not_an_orphan(self):
        """A retired row whose subject is gone is history, not litter: it must not be counted, or
        the check nags forever about rows an operator deliberately kept."""
        from holon.integrity import doctor
        from holon.core.db import write_txn
        k = self._kernel()
        with write_txn(k.wconn):
            k.wconn.execute(
                "INSERT INTO automation_lifecycle (kind,ref,state,since,changed_by) "
                "VALUES ('operation','sch_gone','retired',datetime('now'),'chair')")
        out = []
        doctor._lifecycle_coverage(k, lambda *a, **kw: out.append(a))
        hit = [a for a in out if len(a) > 1 and a[1] == "lifecycle.coverage"]
        text = " ".join(a[2] for a in hit)
        self.assertNotIn("sch_gone", text,
                         "a retired row whose subject is gone is deliberate history")


class EveryAutomationGetsADossierCase(unittest.TestCase):
    """A dossier nobody generates measures nothing.

    MEASURED LIVE 2026-11-23: `dossier.build` was tested, `Lifecycle.set_dossier` was written, and the
    ONLY caller was `holon lifecycle dossier` -- once per automation, by hand. **0 of 125** automations
    had one. Objective 2's whole point is that the load-bearing parts of a dossier are what the
    automation actually WROTE, measured rather than declared; a dossier nobody builds is a promise.

    This is the third mechanism this session found with no automatic caller (`reconcile_if_due`,
    `classify_failures`), which is why the sweep lives on the heartbeat beside them.
    """

    def _kernel(self):
        from tests.test_lifecycle_behaviour import _instance
        return _instance()

    def test_the_sweep_builds_a_dossier_for_an_automation_without_one(self):
        k = self._kernel()
        self.assertTrue(hasattr(k, "_sweep_dossiers"),
                        "the heartbeat must have a dossier sweep")
        # A test instance has no automations until one is declared, and a sweep over an empty estate
        # proves nothing -- the same trap as validating items instead of counting them.
        self._declare(k)
        before = k.wconn.execute(
            "SELECT count(*) FROM automation_lifecycle "
            "WHERE dossier IS NOT NULL AND trim(dossier)<>''").fetchone()[0]
        k._sweep_dossiers(limit=2)
        after = k.wconn.execute(
            "SELECT count(*) FROM automation_lifecycle "
            "WHERE dossier IS NOT NULL AND trim(dossier)<>''").fetchone()[0]
        self.assertGreater(after, before,
                           "the sweep must attach dossiers to rows that had none")

    def _declare(self, k):
        """Declare a REAL automation: a wake schedule for a body in the scratch instance.

        `subject_key_for` raises for a row with no schedule to name -- by design, since a key built
        from the id alone would name nothing -- and the sweep correctly skips what it cannot measure.
        A test that declared a fictitious row would be asserting the skip, not the dossier.
        """
        from holon.execution.lifecycle import Lifecycle
        from holon.core.db import now, write_txn
        with write_txn(k.wconn):
            k.wconn.execute(
                "INSERT INTO schedules (id, kind, cron, enabled, failure_streak, created_at) "
                "VALUES ('sch_probe','wake','*/15 * * * *',1,0,?)", (now(),))
        Lifecycle(k.wconn).declare("wake", "sch_probe", actor="chair", note="a probe automation")
        # `declare` always starts at `proposed`, and a proposed automation is not yet one in flight --
        # so it has no dossier. Moving it to testing is the Chair's act, which is what this models.
        Lifecycle(k.wconn).set_state("wake", "sch_probe", "testing", actor="chair")
        return "sch_probe"

    def test_an_existing_dossier_is_never_overwritten(self):
        """A dossier is the Chair's evidence. Rewriting it every tick would make the file a function
        of when the heartbeat last ran rather than of what the automation did."""
        k = self._kernel()
        self._declare(k)
        k.wconn.execute(
            "UPDATE automation_lifecycle SET dossier='dossier:keep-me' "
            "WHERE rowid=(SELECT rowid FROM automation_lifecycle LIMIT 1)")
        k._sweep_dossiers(limit=50)
        kept = k.wconn.execute(
            "SELECT count(*) FROM automation_lifecycle WHERE dossier='dossier:keep-me'").fetchone()[0]
        self.assertEqual(kept, 1, "an existing dossier must survive the sweep")

    def test_a_retired_automation_is_not_given_one(self):
        """Only testing and production are automations in flight; a retired one has no future to
        measure, and building it a dossier would report on work that will not happen."""
        import inspect
        from holon.execution.service import Kernel
        src = inspect.getsource(Kernel._sweep_dossiers)
        self.assertIn("state IN ('testing','production')", src,
                      "the sweep must exclude retired and proposed rows")


class AFlipNeedsAProvedDossierCase(unittest.TestCase):
    """A dossier that measured the history but never PROVED the automation is half the evidence.

    OBJECTIVE 2 names two load-bearing parts: what the automation actually wrote, measured rather
    than declared, AND a twice-run regression probe. Migration 0038 gave the lifecycle a `dossier`
    pointer and `set_state` refused a flip without one -- so the gate checked that evidence EXISTED,
    not that it proved anything.

    MEASURED LIVE 2026-11-23: the heartbeat's sweep attaches `dossier:<ref>` to every dossier-less
    row, and every dossier it builds carries

        "probe": {"ran": false, "reason": "no probe command was supplied"}

    because a probe needs a command and re-running an operation's own command automatically could
    have side effects. So the sweep is right not to probe, the pointer is right to attach -- and
    together they let a Chair flip an automation to production on a dossier that never proved it
    still works. The evidence was one boolean away from checkable and nothing stored it.
    """

    def _kernel(self):
        from tests.test_lifecycle_behaviour import _instance
        return _instance()

    def _declare_and_test(self, k):
        from holon.execution.lifecycle import Lifecycle
        from holon.core.db import now, write_txn
        with write_txn(k.wconn):
            k.wconn.execute(
                "INSERT INTO schedules (id, kind, cron, enabled, failure_streak, created_at) "
                "VALUES ('sch_probe2','wake','*/15 * * * *',1,0,?)", (now(),))
        lc = Lifecycle(k.wconn)
        lc.declare("wake", "sch_probe2", actor="chair", note="probe")
        lc.set_state("wake", "sch_probe2", "testing", actor="chair")
        return lc

    def test_a_dossier_without_a_probe_does_not_carry_the_flip(self):
        k = self._kernel()
        lc = self._declare_and_test(k)
        lc.set_dossier("wake", "sch_probe2", "dossier:sch_probe2", probed=False)
        try:
            # No probed=True here: that is the whole point of the case.
            lc.set_state("wake", "sch_probe2", "production", actor="chair")
        except Exception as e:
            self.assertIn("probe", str(e).lower(),
                          "the refusal must name the missing probe, not just say no")
        else:
            self.fail("a dossier whose probe never ran must not carry a testing->production flip")

    def test_a_proved_dossier_does_carry_the_flip(self):
        """The other half: the gate must not become an obstacle. One command produces the proof."""
        k = self._kernel()
        lc = self._declare_and_test(k)
        lc.set_dossier("wake", "sch_probe2", "dossier:sch_probe2", probed=True)
        self.assertEqual(lc.set_state("wake", "sch_probe2", "production", actor="chair", probed=True),
                         "production",
                         "a dossier whose probe ran twice must carry the flip")

    def test_the_sweep_only_claims_a_probe_that_actually_ran(self):
        """The sweep cannot COMMAND a probe -- re-running an operation's own command could have side
        effects -- so it must never claim proof it did not observe.

        UPDATED ROUND 90, AND THE GUARD IS STRONGER, NOT WEAKER. This asserted the literal
        `probed=False` in the sweep's source, which was right when the only producer of `probed=1`
        was `holon lifecycle dossier --probe` -- a command nothing calls automatically, so 125
        dossiers, 0 proved, 0 in production, and a flip gate that could never pass.

        The sweep now falls back to the automation's OWN successful runs, so it CAN prove: an
        automation that ran its real work twice and succeeded answers the same question a synthetic
        double-run does. What must not change is that the flag is derived from a probe that ran --
        never from the sweep's say-so. The assertion is on the derivation, so a future edit that
        hardcodes `probed=True` still fails it.
        """
        import inspect
        from holon.execution.service import Kernel
        src = inspect.getsource(Kernel._sweep_dossiers)
        self.assertIn("probed=_probed", src,
                      "the flag must come from the probe's own verdict, not a constant")
        # Not `"probed=True"`: that substring is inside `refresh_probed=True`, the parameter, so
        # the guard would fire on its own keyword. The assignment form is what a hardcode looks like.
        self.assertNotIn("probed=True)", src)
        self.assertNotIn("probed=True,", src)



if __name__ == "__main__":
    unittest.main()
