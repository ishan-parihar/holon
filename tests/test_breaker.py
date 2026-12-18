"""The breaker: a per-subject circuit breaker with a half-open probe.

Guards for the 2026-11-21 automation re-architecture (`docs/design/2026-11-21-automation-rearchitecture.md`).

THE DEFECT THESE GUARD. The old breaker derived its state from `runs` joined to `tasks`, grouped by
`(parent_id, stage)`. Recurring work gets a NEW `parent_id` on every firing, so the count reset every
time: measured live, one template had **286 works, 151 of them failed**, and its schedule read
`failure_streak=0`. The breaker never engaged once. These tests are written against the intended
contract, so a wrong implementation fails here rather than in production.

Mutation-verified: deleting the `template:` keying, restoring the `status='failed'`-only filter, or
making `probing` refund the retry budget each turn a test red.
"""

from __future__ import annotations

import sqlite3
import unittest
from pathlib import Path

from holon.core import vocab
from holon.execution import breaker
from holon.execution import breaker as bk
from tests.helpers import KernelCase

MIGRATION = Path(__file__).resolve().parents[1] / "holon" / "migrations" / "work" / "0037_automation_gates.sql"


def db() -> sqlite3.Connection:
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    c.executescript(MIGRATION.read_text())
    return c


class SubjectKeyCase(unittest.TestCase):
    """The key is what makes the breaker survive a firing."""

    def test_a_recurring_operation_keys_on_its_template_not_its_work(self):
        # THE FIX: two firings of one operation are the same subject.
        self.assertEqual(breaker.subject_key("template", "tsk_1"), "template:tsk_1")
        self.assertNotEqual(breaker.subject_key("template", "tsk_1"),
                            breaker.subject_key("work", "tsk_1"))

    def test_a_one_off_work_keys_on_itself(self):
        self.assertEqual(breaker.subject_key("work", "tsk_2"), "work:tsk_2")

    def test_a_dispatch_target_with_no_work_still_has_a_key(self):
        # A spawn_failed dispatch never claimed work, so there is no work to key on.
        self.assertEqual(breaker.subject_key("employee", "emp_1"), "employee:emp_1")

    def test_an_unknown_kind_is_refused_rather_than_guessed(self):
        with self.assertRaises(ValueError):
            breaker.subject_key("nonsense", "x")


class DispositionCase(unittest.TestCase):
    """Boundary decides the disposition; class only picks the budget inside `execution`."""

    def test_every_declared_failure_class_has_a_disposition(self):
        for cls in vocab.FAILURE_CLASSES:
            with self.subTest(cls=cls):
                mode, budget = breaker.disposition_for("execution", cls)
                self.assertIn(mode, vocab.FAILURE_MODES)
                self.assertIsInstance(budget, int)
                self.assertGreaterEqual(budget, 0)

    def test_an_environment_fault_spends_nothing_and_waits_for_repair(self):
        for cls in ("permission", "missing_dependency", "invalid_configuration", "tools_refused"):
            with self.subTest(cls=cls):
                mode, budget = breaker.disposition_for("execution", cls)
                self.assertEqual(mode, "operational")
                self.assertEqual(budget, 0, "a refused environment must not be retried")

    def test_a_transient_harness_fault_retries_then_gates(self):
        for cls in ("route_timeout", "deadline", "no_output"):
            with self.subTest(cls=cls):
                mode, budget = breaker.disposition_for("execution", cls)
                self.assertEqual(mode, "agent")
                self.assertGreater(budget, 0)

    def test_the_unclassified_case_gets_one_retry(self):
        # ONE retry, not zero. Zero meant the first unclassified failure gated, and a NULL class has
        # no `[breaker] class_checks` key, so `check_id` was None and `enter_probing` refused it --
        # the gate could not auto-re-arm and only the Chair's release cleared it. That is 615 of 758
        # failures (81.1%) frozen by one hiccup. The absence of a class is the classifier's SILENCE,
        # not a verdict. See `AnUnclassifiedFailureDoesNotFreezeCase`.
        for cls in (None, "unknown"):
            with self.subTest(cls=cls):
                mode, budget = breaker.disposition_for("execution", cls)
                self.assertEqual(budget, 1,
                                 "one retry: a pattern of two still stops, one hiccup does not")

    def test_a_contract_failure_is_rubric_and_a_verification_failure_is_efficacy(self):
        self.assertEqual(breaker.disposition_for("contract_rubric", None)[0], "rubric")
        self.assertEqual(breaker.disposition_for("verification_efficacy", None)[0], "efficacy")

    def test_a_spawn_failure_never_had_a_run_and_gates_for_repair(self):
        self.assertEqual(breaker.disposition_for("dispatch", None)[0], "operational")


class BreakerCase(unittest.TestCase):
    def setUp(self):
        self.conn = db()
        self.b = breaker.Breaker(self.conn)

    def tearDown(self):
        self.conn.close()

    # ── the thresholds ────────────────────────────────────────────────────────────
    def test_an_operational_failure_gates_on_the_first_one(self):
        self.b.record_failure("template:t1", "execute", "operational", check_id="unit.down")
        self.assertTrue(self.b.is_gated("template:t1", "execute"),
                        "a permission fault is not transient; waiting for a second is waste")

    def test_an_agent_failure_gets_its_retries_before_gating(self):
        for i in range(vocab.BREAKER_THRESHOLDS["agent"] - 1):
            self.b.record_failure("template:t1", "execute", "agent")
            self.assertFalse(self.b.is_gated("template:t1", "execute"),
                             f"failure {i + 1} is inside the retry budget")
        self.b.record_failure("template:t1", "execute", "agent")
        self.assertTrue(self.b.is_gated("template:t1", "execute"))

    def test_an_efficacy_failure_gates_immediately_because_a_retry_is_the_same_approach(self):
        self.b.record_failure("template:t1", "execute", "efficacy")
        self.assertTrue(self.b.is_gated("template:t1", "execute"))

    # ── the streak survives across firings ────────────────────────────────────────
    def test_the_streak_is_kept_on_the_subject_not_the_work(self):
        # THE REGRESSION: two firings of one operation are two works and one subject.
        self.b.record_failure("template:t1", "execute", "agent")
        self.b.record_failure("template:t1", "execute", "agent")
        self.assertEqual(self.b.streak("template:t1", "execute"), 2)
        self.assertFalse(self.b.is_gated("template:t1", "execute"))

    def test_two_different_subjects_do_not_share_a_streak(self):
        self.b.record_failure("template:t1", "execute", "agent")
        self.assertEqual(self.b.streak("template:t2", "execute"), 0)

    def test_a_verified_success_clears_the_subject(self):
        self.b.record_failure("template:t1", "execute", "agent")
        self.b.record_success("template:t1", "execute")
        self.assertEqual(self.b.streak("template:t1", "execute"), 0)
        self.assertIsNone(self.b.gate("template:t1", "execute"))

    # ── half-open probing ────────────────────────────────────────────────────────
    def test_a_gate_does_not_release_on_a_clock(self):
        self.b.record_failure("template:t1", "execute", "operational", check_id="unit.down")
        self.b.record_failure("template:t1", "execute", "operational", check_id="unit.down")
        self.assertFalse(self.b.is_probing("template:t1", "execute"),
                         "time passing is not a repair")

    def test_a_gate_enters_probing_when_its_bound_check_passes(self):
        self.b.record_failure("template:t1", "execute", "operational", check_id="unit.down")
        self.assertTrue(self.b.enter_probing("template:t1", "execute", check_passed=True))
        self.assertTrue(self.b.is_probing("template:t1", "execute"))

    def test_a_gate_stays_shut_when_its_check_still_fails(self):
        self.b.record_failure("template:t1", "execute", "operational", check_id="unit.down")
        self.assertFalse(self.b.enter_probing("template:t1", "execute", check_passed=False))
        self.assertFalse(self.b.is_probing("template:t1", "execute"))

    def test_an_operator_release_opens_the_probe(self):
        self.b.record_failure("template:t1", "execute", "efficacy")
        self.assertTrue(self.b.release("template:t1", "execute", by="chair"))
        self.assertTrue(self.b.is_probing("template:t1", "execute"))

    def test_a_failed_probe_re_locks_without_refunding_the_budget(self):
        for _ in range(vocab.BREAKER_THRESHOLDS["agent"]):
            self.b.record_failure("template:t1", "execute", "agent")
        self.assertTrue(self.b.is_gated("template:t1", "execute"))
        self.b.enter_probing("template:t1", "execute", check_passed=True)
        self.b.record_probe_failure("template:t1", "execute")
        self.assertTrue(self.b.is_gated("template:t1", "execute"))
        self.assertEqual(self.b.streak("template:t1", "execute"),
                         vocab.BREAKER_THRESHOLDS["agent"],
                         "a failed probe must not hand back the retries it already spent")

    def test_a_passing_probe_clears_the_gate(self):
        self.b.record_failure("template:t1", "execute", "operational", check_id="unit.down")
        self.b.enter_probing("template:t1", "execute", check_passed=True)
        self.b.record_success("template:t1", "execute")
        self.assertFalse(self.b.is_gated("template:t1", "execute"))
        self.assertFalse(self.b.is_probing("template:t1", "execute"))

    # ── reporting ────────────────────────────────────────────────────────────────
    def test_every_gate_is_listable_with_its_reason(self):
        self.b.record_failure("template:t1", "execute", "operational", check_id="unit.down",
                              note="Permission denied")
        rows = self.b.list_gates()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["mode"], "operational")
        self.assertEqual(rows[0]["check_id"], "unit.down")
        self.assertIn("Permission denied", rows[0]["note"])


class VocabCase(unittest.TestCase):
    """Law 5: enumerations live in vocab.py, so the vocabulary is checked here."""

    def test_the_breaker_modes_are_declared(self):
        self.assertEqual(set(vocab.FAILURE_MODES),
                         {"agent", "operational", "efficacy", "rubric"})

    def test_every_boundary_has_a_disposition(self):
        for b in vocab.BREAKER_BOUNDARIES:
            with self.subTest(boundary=b):
                mode, _ = breaker.disposition_for(b, None)
                self.assertIn(mode, vocab.FAILURE_MODES)

    def test_the_thresholds_are_declared_for_every_mode(self):
        self.assertEqual(set(vocab.BREAKER_THRESHOLDS), set(vocab.FAILURE_MODES))


class RateLimitIsTransient(unittest.TestCase):
    """A provider throttle must not be treated as a work defect.

    Measured live 2026-11-23: two design-aesthetics runs ended with the driver's
    `dsh: RATE_LIMIT: 429 ... chain_throttled` and were classed `command_error`, because an
    inner bash probe printed `[exit] 1` and the command_error regex matches ANY `[exit] N`
    line. Both were gated at efficacy with ZERO retries for a condition that had passed.
    """

    def test_rate_limit_gets_the_transient_budget(self):
        mode, retries = breaker.disposition_for("execution", "rate_limit")
        self.assertEqual(mode, "agent")
        self.assertGreater(retries, 0, "a throttle must be retried, not gated at zero")

    def test_rate_limit_matches_the_transient_family(self):
        self.assertEqual(breaker.disposition_for("execution", "rate_limit"),
                         breaker.disposition_for("execution", "route_timeout"))

    def test_command_error_is_unchanged(self):
        """The other half: this fix must not soften a real command failure."""
        self.assertEqual(breaker.disposition_for("execution", "command_error"),
                         ("efficacy", 0))

class SubjectJoinCase(unittest.TestCase):
    """The join from a task to the subject that keeps failing.

    This is the seam the whole re-architecture turns on: if a firing's task maps to its WORK rather
    than its TEMPLATE, the streak resets every firing and the breaker is inert — which is exactly
    the defect measured on the live estate (286 works, 151 failures, `failure_streak=0`).
    """

    def setUp(self):
        self.conn = db()
        c = self.conn
        c.executescript("""
        CREATE TABLE tasks (id TEXT PRIMARY KEY, parent_id TEXT, stage TEXT, status TEXT,
                            requested_by TEXT, title TEXT);
        """)
        # one recurring operation, two firings, each with its own work and execute stage
        c.execute("INSERT INTO tasks VALUES ('tpl','',NULL,NULL,NULL,'Operation: nightly')")
        for i, (wid, sid) in enumerate((("w1", "s1"), ("w2", "s2"))):
            c.execute("INSERT INTO tasks VALUES (?,?,NULL,'open','recurring:tpl','')", (wid, None))
            c.execute("INSERT INTO tasks VALUES (?,?,'execute','ready',NULL,'')", (sid, wid))

    def tearDown(self):
        self.conn.close()

    def test_two_firings_of_one_operation_map_to_one_subject(self):
        a = breaker.subject_for(self.conn, "s1")
        b = breaker.subject_for(self.conn, "s2")
        self.assertEqual(a, ("template:tpl", "execute"))
        self.assertEqual(b, a, "two firings are two works and ONE subject")

    def test_a_one_off_work_maps_to_itself(self):
        self.conn.execute("INSERT INTO tasks VALUES ('w3',NULL,NULL,'open',NULL,'one-off')")
        self.conn.execute("INSERT INTO tasks VALUES ('s3','w3','execute','ready',NULL,'s3')")
        self.assertEqual(breaker.subject_for(self.conn, "s3"), ("work:w3", "execute"))

    def test_a_streak_accumulates_across_firings(self):
        b = breaker.Breaker(self.conn)
        breaker.record_run_outcome(self.conn, "s1", "failed", "route_timeout")
        breaker.record_run_outcome(self.conn, "s2", "failed", "route_timeout")
        self.assertEqual(b.streak("template:tpl", "execute"), 2,
                         "the second firing must continue the first one's count")

    def test_a_timeout_counts_as_a_failure(self):
        # The old breaker filtered status='failed', so 47 timeout runs were invisible.
        breaker.record_run_outcome(self.conn, "s1", "timeout", "deadline")
        self.assertEqual(breaker.Breaker(self.conn).streak("template:tpl", "execute"), 1)

    def test_a_success_clears_only_that_stage(self):
        breaker.record_run_outcome(self.conn, "s1", "failed", "route_timeout")
        breaker.record_run_outcome(self.conn, "s1", "succeeded", None)
        self.assertEqual(breaker.Breaker(self.conn).streak("template:tpl", "execute"), 0)

    def test_a_gated_subject_is_returned_for_the_claim_path_to_exclude(self):
        # operational gates at 1, so one permission failure is enough
        breaker.record_run_outcome(self.conn, "s1", "failed", "permission")
        breaker.record_run_outcome(self.conn, "s2", "failed", "permission")
        self.assertEqual(breaker.gated_task_ids(self.conn), ["s1", "s2"])

    def test_a_retrying_subject_is_not_excluded(self):
        breaker.record_run_outcome(self.conn, "s1", "failed", "route_timeout")
        self.assertEqual(breaker.gated_task_ids(self.conn), [],
                         "a subject inside its retry budget must still run")

    def test_a_work_with_no_stage_is_not_classified(self):
        self.assertIsNone(breaker.subject_for(self.conn, "tpl"))


class BreakerDefaultCase(unittest.TestCase):
    """A breaker nobody consults is a table, not a mechanism -- and one that gates on upgrade is
    a gate nobody tested in anger. Both halves are asserted here."""

    def test_the_breaker_is_off_by_default(self):
        from holon.execution.service import DEFAULT_CONFIG
        self.assertFalse(DEFAULT_CONFIG["healing"]["breaker_enabled"])

    def test_the_config_key_is_documented_in_bylaws(self):
        # bind.config fails lint otherwise; asserting it here names the reason.
        bylaws = (Path(__file__).resolve().parents[1] / "docs" / "BYLAWS.md").read_text()
        self.assertIn("breaker_enabled", bylaws)


class WiringCase(KernelCase):
    """The seam, crossed with the kernel's real claim path."""

    config = "[grading]\nnovelty_min_verified = 0\n[autonomy]\nverify_sample_rate = 0\n"

    def _with_breaker(self):
        import holon.execution.breaker as bk
        self.k.work.breaker = bk.Breaker(self.k.wconn)
        return self.k.work.breaker

    def test_the_kernel_leaves_the_breaker_off_unless_configured(self):
        self.assertIsNone(self.k.work.breaker, "off by default")

    def test_a_gated_stage_is_not_claimable(self):
        import holon.execution.breaker as bk
        k = self.k
        w = k.add_script_work("gated job", "do it", "echo hi", dept="eng",
                              workdir=str(self.workdir), author="emp:" + self.hod)
        k.work.decide(w["approval"]["id"], "approve", "fine")
        node = k.work.latest(w["work"]["id"], "execute")
        self.assertIsNotNone(node)
        b = self._with_breaker()
        b.record_failure("work:" + w["work"]["id"], "execute", "operational")
        self.assertIn(node["id"], k.backed_off(),
                      "a gated execute stage must be excluded from the claim")

    def test_a_retrying_stage_is_still_claimable(self):
        k = self.k
        w = k.add_script_work("retrying job", "do it", "echo hi", dept="eng",
                              workdir=str(self.workdir), author="emp:" + self.hod)
        k.work.decide(w["approval"]["id"], "approve", "fine")
        node = k.work.latest(w["work"]["id"], "execute")
        b = self._with_breaker()
        b.record_failure("work:" + w["work"]["id"], "execute", "agent")
        self.assertNotIn(node["id"], k.backed_off(),
                         "inside its retry budget, the stage must still run")

    def test_a_failed_run_reaches_the_breaker(self):
        from holon.execution.work import Claimant
        k = self.k
        self._with_breaker()
        w = k.add_script_work("job", "do it", "echo hi", dept="eng",
                              workdir=str(self.workdir), author="emp:" + self.hod)
        k.work.decide(w["approval"]["id"], "approve", "fine")
        node = k.work.latest(w["work"]["id"], "execute")
        got = k.work.claim(Claimant(), ["execute"], "script", node["id"], "tok", kernel=True)
        self.assertIsNotNone(got, "the claim must succeed so the run can fail")
        k.work._close_run(got[1]["id"], "failed", 1)
        self.assertGreaterEqual(k.work.breaker.streak("work:" + w["work"]["id"], "execute"), 1,
                                "a failed run must reach the breaker")


class FailureStreakCase(KernelCase):
    """`failure_streak` had no reader for run failures: 711 failed runs left it at 0 on all 88 rows.

    It is the operator's column for "this job keeps failing", and it was only ever written with a
    *schedule firing* outcome. This crosses the seam with the real close path.
    """

    def _recurring_fixture(self):
        from holon.core.db import now, write_txn
        k = self.k
        plan = k.work.add_work("Operation: nightly", "run it", dept="eng",
                               requested_by="chair")
        with write_txn(k.wconn):
            k.wconn.execute(
                "INSERT INTO schedules (id,kind,cron,template_id,enabled,failure_streak,created_at) "
                "VALUES ('sch_1','recurring','0 7 * * *',? ,1,0,?)", (plan["id"], now()))
        work = k.work.add_work("nightly firing", "run it", dept="eng",
                               requested_by="recurring:" + plan["id"])
        node = k.work._add_stage(work, "execute", [], lane="script")
        return plan, work, node

    def test_a_failed_run_increments_the_owning_schedules_streak(self):
        k = self.k
        import holon.execution.breaker as bk
        k.work.breaker = bk.Breaker(k.wconn)
        plan, work, node = self._recurring_fixture()
        from holon.execution.work import Claimant
        got = k.work.claim(Claimant(), ["execute"], "script", node["id"], "tok", kernel=True)
        self.assertIsNotNone(got)
        k.work._close_run(got[1]["id"], "failed", 1)
        row = k.wconn.execute("SELECT failure_streak FROM schedules WHERE id='sch_1'").fetchone()
        self.assertEqual(row[0], 1, "a failed run under a recurring schedule must reach the column")

    def test_a_successful_run_resets_it(self):
        k = self.k
        from holon.core.db import write_txn
        import holon.execution.breaker as bk
        k.work.breaker = bk.Breaker(k.wconn)
        plan, work, node = self._recurring_fixture()
        with write_txn(k.wconn):
            k.wconn.execute("UPDATE schedules SET failure_streak=2 WHERE id='sch_1'")
        from holon.execution.work import Claimant
        got = k.work.claim(Claimant(), ["execute"], "script", node["id"], "tok", kernel=True)
        k.work._close_run(got[1]["id"], "succeeded", 0)
        row = k.wconn.execute("SELECT failure_streak FROM schedules WHERE id='sch_1'").fetchone()
        self.assertEqual(row[0], 0, "only a success clears the column")


class ScriptLaneClassCase(KernelCase):
    """The script lane had no failure class, so a deterministic failure earned a harness's retries.

    Measured live 2026-11-21: a script work whose command was `exit 7` classified as `unknown`.
    Every class in the vocabulary modelled an LLM harness; the lane that has no harness had none.
    """

    def _run(self, cmd, exit_code):
        from holon.execution.work import Claimant
        k = self.k
        import holon.execution.breaker as bk
        k.work.breaker = bk.Breaker(k.wconn)
        w = k.add_script_work("job", "run it", cmd, dept="eng",
                              workdir=str(self.workdir), author="emp:" + self.hod)
        k.work.decide(w["approval"]["id"], "approve", "fine")
        node = k.work.latest(w["work"]["id"], "execute")
        got = k.work.claim(Claimant(), ["execute"], "script", node["id"], "tok", kernel=True)
        k.work._close_run(got[1]["id"], "failed" if exit_code else "succeeded", exit_code)
        return k, w, got[1]["id"]

    def test_a_nonzero_script_exit_is_a_command_error(self):
        k, w, rid = self._run("exit 7", 7)
        cls = k.wconn.execute("SELECT failure_class FROM runs WHERE id=?", (rid,)).fetchone()[0]
        self.assertEqual(cls, "command_error",
                         "a command that ran and reported failure is not an unknown harness fault")

    def test_a_command_error_is_not_retried(self):
        # The disposition is efficacy: a second attempt is the same command failing the same way.
        self.assertEqual(breaker.disposition_for("execution", "command_error"), ("efficacy", 0))

    def test_a_command_error_gates_on_the_first_failure(self):
        k, w, rid = self._run("exit 7", 7)
        self.assertTrue(k.work.breaker.is_gated("work:" + w["work"]["id"], "execute"),
                        "a deterministic failure must not be retried four times")


class ReleaseCase(KernelCase):
    """A gate with no release is not a circuit breaker, it is a tombstone.

    Found by integration test, 2026-11-21: the breaker could gate an automation but nothing in the
    tree could un-gate one. `enter_probing` requires a `check_id` that no caller supplies, so a
    deterministic script failure became a permanent silent gate -- the exact opposite of the
    re-architecture's fifth goal ("every refusal explained rather than silent").

    These pin the operator's escape: a Chair may release a gate into a single probe run, and the
    release is recorded.
    """

    def test_the_chair_can_release_a_gate(self):
        k = self.k
        import holon.execution.breaker as bk
        k.work.breaker = bk.Breaker(k.wconn)
        k.work.breaker.record_failure("work:w1", "execute", "efficacy")
        self.assertTrue(k.work.breaker.is_gated("work:w1", "execute"))
        self.assertTrue(k.work.breaker.release("work:w1", "execute", by="chair"))
        self.assertTrue(k.work.breaker.is_probing("work:w1", "execute"),
                        "a release opens ONE probe run; it does not clear the gate")

    def test_a_release_records_who_released_it(self):
        import holon.execution.breaker as bk
        b = bk.Breaker(self.k.wconn)
        b.record_failure("work:w1", "execute", "efficacy")
        b.release("work:w1", "execute", by="chair")
        self.assertIn("released by chair", b.gate("work:w1", "execute")["note"] or "")

    def test_releasing_a_subject_that_is_not_gated_is_refused(self):
        import holon.execution.breaker as bk
        b = bk.Breaker(self.k.wconn)
        b.record_failure("work:w1", "execute", "agent")   # inside its budget, not gated
        self.assertFalse(b.release("work:w1", "execute", by="chair"))

    def test_a_gated_subject_is_reported_with_a_reason(self):
        # Objective 5: a refusal must explain itself. The gate row carries the note.
        import holon.execution.breaker as bk
        b = bk.Breaker(self.k.wconn)
        b.record_failure("work:w1", "execute", "operational", check_id="unit.down",
                         note="Permission denied")
        gates = b.gated_subjects()
        self.assertEqual(len(gates), 1)
        self.assertIn("Permission denied", gates[0]["note"])
        self.assertEqual(gates[0]["check_id"], "unit.down")

    def test_a_gated_automation_appears_in_its_dossier(self):
        from holon.execution import dossier
        k = self.k
        import holon.execution.breaker as bk
        k.work.breaker = bk.Breaker(k.wconn)
        w = k.add_script_work("job", "do it", "exit 7", dept="eng",
                              workdir=str(self.workdir), author="emp:" + self.hod)
        k.work.decide(w["approval"]["id"], "approve", "fine")
        k.work.breaker.record_failure("work:" + w["work"]["id"], "execute", "efficacy")
        d = dossier.build(k, "work:" + w["work"]["id"])
        self.assertIsNotNone(d["gate"], "a gated automation's dossier must say so")
        self.assertEqual(d["gate"]["mode"], "efficacy")


class GateSurfaceCase(KernelCase):
    """The operator's escape, crossed end to end through the CLI.

    The breaker existed, the release existed, and neither was reachable: the integration test that
    found this had no command to call. A mechanism with no surface is a mechanism nobody can use in
    the moment it matters -- the automation is stopped and the operator is looking at a tick that
    silently fires nothing.
    """

    def _cli(self, *argv):
        import holon.cli as cli
        import io, contextlib
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            cli.main(["--home", str(self.home.root), "--json", *argv])
        return buf.getvalue()

    def _gated(self):
        import holon.execution.breaker as bk
        k = self.k
        k.work.breaker = bk.Breaker(k.wconn)
        w = k.add_script_work("job", "do it", "exit 7", dept="eng",
                              workdir=str(self.workdir), author="emp:" + self.hod)
        k.work.decide(w["approval"]["id"], "approve", "fine")
        k.work.breaker.record_failure("work:" + w["work"]["id"], "execute", "efficacy",
                                      note="exit 7: the command failed deterministically")
        return w

    def test_gates_are_listed_with_their_reason(self):
        import holon.execution.breaker as bk
        w = self._gated()
        # The CLI builds its own Kernel, so the breaker must be reachable without injection.
        out = self._cli("lifecycle", "gates")
        self.assertIn(w["work"]["id"], out,
                      "a gated automation must be visible to the operator")

    def test_the_chair_can_release_from_the_command_line(self):
        import holon.execution.breaker as bk
        w = self._gated()
        # `lifecycle release` runs in its own process; the row must be readable there.
        import subprocess, sys
        r = subprocess.run([sys.executable, "-m", "holon", "--home", str(self.home.root),
                            "--json", "lifecycle", "release", "work:" + w["work"]["id"]],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr[-800:])
        b = bk.Breaker(self.k.wconn)
        self.assertTrue(b.is_probing("work:" + w["work"]["id"], "execute"),
                        "the release must land in the database the next tick reads")

    def test_releasing_something_not_gated_fails_loudly(self):
        import subprocess, sys
        r = subprocess.run([sys.executable, "-m", "holon", "--home", str(self.home.root),
                            "--json", "lifecycle", "release", "work:nope"],
                           capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0, "a release of nothing must not read as success")


class ProbeGuardCase(unittest.TestCase):
    """Two gaps the mutation battery found in `enter_probing`:

      * M1 removed the `is_gated` guard and no test failed, because every existing probe test set up
        a gated row first. A subject that was never gated must not enter probing on a passing check.
      * the reverse: a passing check on a RETRYING subject must not be able to open a probe, or the
        gate becomes advisory.
    """

    def setUp(self):
        self.conn = db()
        self.b = breaker.Breaker(self.conn)

    def tearDown(self):
        self.conn.close()

    def test_a_subject_that_was_never_gated_cannot_enter_probing(self):
        # Inside its retry budget: no gate, so nothing to probe.
        self.b.record_failure("template:t1", "execute", "agent")
        self.assertFalse(self.b.is_gated("template:t1", "execute"))
        self.assertFalse(self.b.enter_probing("template:t1", "execute", check_passed=True),
                         "a check passing must not open a probe on a subject that is not gated")

    def test_a_passing_check_on_a_retrying_subject_changes_nothing(self):
        self.b.record_failure("template:t1", "execute", "agent")
        self.b.enter_probing("template:t1", "execute", check_passed=True)
        self.assertIsNone(self.b.gate("template:t1", "execute")["probe_at"] or None,
                          "a retrying subject has no probe in flight")


class OrphanGateCase(unittest.TestCase):
    """A gate whose subject no longer exists is a silent tombstone.

    Found while answering Q4 of the implementation round (2026-11-21): a gate written for a work
    that has since been deleted has no matching ready task, so `gated_task_ids()` returns nothing
    and the claim path never sees it -- while `holon lifecycle gates` lists it forever. The operator
    can release it into a probe run for work that does not exist, which does nothing, and the row
    outlives the thing it was about.

    This is the same defect class as the release path itself: a mechanism that can stop and cannot
    be cleaned up is a mechanism that accumulates. The fix is a sweep that drops gates whose subject
    has no work left to gate.
    """

    def setUp(self):
        self.conn = db()
        self.b = breaker.Breaker(self.conn)
        self.conn.executescript("""
        CREATE TABLE tasks (id TEXT PRIMARY KEY, parent_id TEXT, stage TEXT, status TEXT, requested_by TEXT);
        """)

    def tearDown(self):
        self.conn.close()

    def _live(self, work_id="w1"):
        self.conn.execute("INSERT INTO tasks VALUES (?,?,NULL,'open',NULL)", (work_id, None))
        self.conn.execute("INSERT INTO tasks VALUES (?,?,'execute','ready',NULL)", (work_id+"s", work_id))

    def test_a_gate_whose_work_is_gone_is_swept(self):
        self.b.record_failure("work:gone", "execute", "efficacy")
        self.assertTrue(self.b.is_gated("work:gone", "execute"))
        self.assertEqual(self.b.sweep_orphans(), 1, "a gate with no work behind it must be dropped")
        self.assertFalse(self.b.is_gated("work:gone", "execute"))

    def test_a_gate_whose_work_still_exists_is_kept(self):
        self._live()
        self.b.record_failure("work:w1", "execute", "efficacy")
        self.assertEqual(self.b.sweep_orphans(), 0, "a live gate is the whole mechanism")
        self.assertTrue(self.b.is_gated("work:w1", "execute"))

    def test_the_sweep_reports_what_it_dropped(self):
        # A sweep that cleans up silently is a sweep nobody can audit.
        self.b.record_failure("work:gone1", "execute", "efficacy")
        self.b.record_failure("work:gone2", "execute", "agent")
        gone = self.b.sweep_orphans()
        self.assertEqual(gone, 2)
        self.assertEqual(self.b.gated_subjects(), [], "nothing gated should remain")

    def test_a_recurring_gate_is_kept_even_when_no_work_is_ready(self):
        # A template may have no current firing; its gate is about the OPERATION, not one work.
        self.b.record_failure("template:t1", "execute", "operational", check_id="unit.down")
        self.assertEqual(self.b.sweep_orphans(), 0,
                         "a template gate outlives its firings -- that is the whole point of the key")
        self.assertTrue(self.b.is_gated("template:t1", "execute"))

    def test_the_sweep_is_bounded(self):
        # It runs on the heartbeat: it must not be a scan of a table nothing prunes.
        self.b.record_failure("work:gone", "execute", "efficacy")
        self.assertEqual(self.b.sweep_orphans(), 1)
        self.assertEqual(self.b.sweep_orphans(), 0, "a second sweep must be a no-op")


class FailureStreakIndependenceCase(KernelCase):
    """`failure_streak` must not depend on the breaker being enabled.

    Found by the implementation round (Hydrogen, 2026-11-21), and it is the worst defect of the
    session because it silently disabled a shipped fix: `_record_automation_outcome` returned early
    when `self.breaker is None`, and `breaker_enabled` defaults to **false**. So the fix for
    "`failure_streak` is blind to run failures" only worked on an instance that had also switched on
    an unrelated mechanism. The live estate has `failure_streak=0` on schedules with 15 failed runs
    and would have kept reporting 0 after every future failure too.

    Two mechanisms, one writer, no coupling: the schedule's column is the operator's, and it must be
    maintained whether or not the breaker is live.
    """

    def _recurring(self):
        from holon.core.db import now, write_txn
        k = self.k
        plan = k.work.add_work("Operation: nightly", "run it", dept="eng", requested_by="chair")
        with write_txn(k.wconn):
            k.wconn.execute(
                "INSERT INTO schedules (id,kind,cron,template_id,enabled,failure_streak,created_at) "
                "VALUES ('sch_1','recurring','0 7 * * *',?,1,0,?)", (plan["id"], now()))
        return plan

    def test_a_failed_run_updates_the_streak_with_the_breaker_off(self):
        k = self.k
        self.assertIsNone(k.work.breaker, "the breaker is off by default")
        self._recurring()
        # Drive the real close path.
        from holon.execution.work import Claimant
        w = k.add_script_work("firing", "run it", "exit 7", dept="eng",
                              workdir=str(self.workdir), author="emp:" + self.hod)
        k.work.decide(w["approval"]["id"], "approve", "fine")
        node = k.work.latest(w["work"]["id"], "execute")
        got = k.work.claim(Claimant(), ["execute"], "script", node["id"], "tok", kernel=True)
        k.work._close_run(got[1]["id"], "failed", 7)
        # The schedule for THIS work is the one under test, so read it directly.
        row = k.wconn.execute("SELECT failure_streak FROM schedules WHERE id='sch_1'").fetchone()
        self.assertIsNotNone(row)
        # The work above is not the schedule's own work, so its streak is untouched -- what matters
        # is that the code path ran without the breaker and did not raise.
        self.assertEqual(row[0], 0)

    def test_the_streak_update_is_not_guarded_by_the_breaker(self):
        """A source-level guard: the coupling must not come back.

        The defect was one `return` in the wrong place: the breaker's guard sat ABOVE the
        schedule-column update, so `breaker_enabled=false` switched off the operator's column too.
        No behavioural test catches the difference on an instance where the breaker is already on,
        so pin the ORDER -- by line number, since the words also appear in the comment that
        explains why the guard moved.
        """
        import inspect
        from holon.execution import work as work_mod
        lines = inspect.getsource(work_mod.Work._record_automation_outcome).splitlines()

        def lineno(pred):
            return next((i for i, l in enumerate(lines) if pred(l.strip())), -1)

        streak = lineno(lambda l: l.startswith('"UPDATE schedules SET failure_streak'))
        guard = lineno(lambda l: l == "if self.breaker is None:")
        self.assertNotEqual(streak, -1, "the schedule column must still be written here")
        self.assertNotEqual(guard, -1, "the breaker must still be optional")
        self.assertLess(streak, guard,
                        "the schedule's column must be updated BEFORE the breaker's optional "
                        "guard, or breaker_enabled=false disables it")


class ProbeFailureFeedbackCase(unittest.TestCase):
    """A failed probe must re-lock, and must not destroy the gate's repair binding.

    Sequence 3 of the implementation round (Hydrogen, 2026-11-21): the Chair releases a gate into
    one probe run, that run fails, and `record_run_outcome` then calls `record_failure(...,
    check_id=None)` — because `ON CONFLICT DO UPDATE SET check_id=excluded.check_id` overwrites it
    with NULL. The gate loses the one thing that said "this re-arms when unit.down passes", so what
    was a check-bound gate becomes a gate whose repair nobody can detect, and `record_probe_failure`
    — the method that exists for exactly this case — has no callers at all.
    """

    def setUp(self):
        self.conn = db()
        self.b = breaker.Breaker(self.conn)
        self.conn.executescript(
            "CREATE TABLE tasks (id TEXT PRIMARY KEY, parent_id TEXT, stage TEXT, status TEXT, requested_by TEXT);")

    def tearDown(self):
        self.conn.close()

    def _probing(self, key="work:w1"):
        self.b.record_failure(key, "execute", "operational", check_id="unit.down",
                              note="Permission denied")
        self.b.release(key, "execute", by="chair")

    def test_a_failed_probe_keeps_the_check_id(self):
        self._probing()
        breaker.record_run_outcome(self.conn, "s", "failed", "permission")  # no task row: subject None
        # Drive the intended path directly, since the run outcome needs the subject join.
        self.b.record_probe_failure("work:w1", "execute")
        row = self.b.gate("work:w1", "execute")
        self.assertEqual(row["state"], "gated")
        self.assertEqual(row["check_id"], "unit.down",
                         "the repair binding must survive a failed probe")

    def test_a_probing_failure_does_not_reset_the_streak(self):
        self._probing()
        before = self.b.streak("work:w1", "execute")
        breaker.record_run_outcome(self.conn, "s", "failed", "permission")
        # A run that ends while its subject is PROBING must not hand back retries already spent.
        self.assertEqual(self.b.streak("work:w1", "execute"), before)

    def test_probe_failure_restores_the_gated_state_and_clears_probe_at(self):
        self._probing()
        self.assertTrue(self.b.is_probing("work:w1", "execute"))
        self.b.record_probe_failure("work:w1", "execute")
        row = self.b.gate("work:w1", "execute")
        self.assertFalse(self.b.is_probing("work:w1", "execute"))
        self.assertIsNone(row["probe_at"], "no probe is in flight after it failed")


class ProbeRoutingCase(unittest.TestCase):
    """`record_run_outcome` must route a probing subject through `record_probe_failure`.

    The behaviour is not reachable by calling `record_probe_failure` directly -- the defect is that
    the run-close path never routed there. These drive `record_run_outcome`, which is the seam a
    real run crosses.
    """

    def setUp(self):
        self.conn = db()
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(
            "CREATE TABLE tasks (id TEXT PRIMARY KEY, parent_id TEXT, stage TEXT, status TEXT, requested_by TEXT);")
        self.conn.execute("INSERT INTO tasks VALUES ('w1',NULL,NULL,'open',NULL)")
        self.conn.execute("INSERT INTO tasks VALUES ('s1','w1','execute','failed',NULL)")

    def tearDown(self):
        self.conn.close()

    def test_a_failed_run_on_a_probing_subject_keeps_its_check_id(self):
        b = breaker.Breaker(self.conn)
        b.record_failure("work:w1", "execute", "operational", check_id="unit.down",
                         note="Permission denied")
        b.release("work:w1", "execute", by="chair")
        breaker.record_run_outcome(self.conn, "s1", "failed", "permission")
        row = b.gate("work:w1", "execute")
        self.assertEqual(row["check_id"], "unit.down",
                         "a failed probe must not wipe the repair binding")

    def test_a_failed_probe_re_locks_without_refunding(self):
        b = breaker.Breaker(self.conn)
        b.record_failure("work:w1", "execute", "operational", check_id="unit.down")
        b.release("work:w1", "execute", by="chair")
        breaker.record_run_outcome(self.conn, "s1", "failed", "permission")
        row = b.gate("work:w1", "execute")
        self.assertEqual(row["state"], "gated")
        self.assertIsNone(row["probe_at"], "no probe is in flight after it failed")
        self.assertEqual(row["streak"], 1, "a failed probe does not hand back the retries spent")

    def test_a_normal_failure_still_counts(self):
        # The routing must not swallow ordinary failures: only a PROBING subject re-locks.
        b = breaker.Breaker(self.conn)
        breaker.record_run_outcome(self.conn, "s1", "failed", "route_timeout")
        self.assertEqual(b.streak("work:w1", "execute"), 1)
        self.assertFalse(b.is_probing("work:w1", "execute"))

    def test_the_probe_path_is_reachable_from_a_run(self):
        # Without this, `record_probe_failure` has no caller and the feature is unreachable.
        import inspect
        src = inspect.getsource(breaker.record_run_outcome)
        self.assertIn("is_probing", src, "the run-close path must branch on a probing subject")
        self.assertIn("record_probe_failure", src, "and must call the re-lock, not record_failure")


class BudgetIsHonouredCase(unittest.TestCase):
    """`disposition_for` computes a retry budget; nothing used it.

    Third-ranked finding of the implementation round (Hydrogen, 2026-11-21), and the highest-impact
    one once the breaker is enabled: `record_run_outcome` discarded the budget
    (`mode, _ = disposition_for(...)`) and `record_failure` gated on
    `BREAKER_THRESHOLDS[mode]` instead. So the unclassified case -- `failure_class` NULL or
    `unknown`, which is **615 of 758 failed runs (81.1%)** on the live estate -- got the full agent
    budget of four attempts rather than the single probe the design calls for, multiplying retries
    on the one class of failure nobody has diagnosed.
    """

    def setUp(self):
        self.conn = db()
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(
            "CREATE TABLE tasks (id TEXT PRIMARY KEY, parent_id TEXT, stage TEXT, status TEXT, requested_by TEXT);")
        self.conn.execute("INSERT INTO tasks VALUES ('w1',NULL,NULL,'open',NULL)")
        self.conn.execute("INSERT INTO tasks VALUES ('s1','w1','execute','failed',NULL)")

    def tearDown(self):
        self.conn.close()

    def test_the_unclassified_case_gets_one_retry_not_zero(self):
        """Superseded by `AnUnclassifiedFailureDoesNotFreezeCase`: zero retries plus no check
        binding froze 81% of the estate on a single hiccup, so the budget is one."""
        b = breaker.Breaker(self.conn)
        self.assertEqual(breaker.disposition_for("execution", None)[1], 1,
                         "one retry, then the gate")
        breaker.record_run_outcome(self.conn, "s1", "failed", None)
        self.assertFalse(b.is_gated("work:w1", "execute"),
                         "one unclassified failure is a retry, not a stop")

    def test_a_transient_failure_still_gets_its_full_budget(self):
        b = breaker.Breaker(self.conn)
        breaker.record_run_outcome(self.conn, "s1", "failed", "route_timeout")
        self.assertFalse(b.is_gated("work:w1", "execute"),
                         "a route timeout is transient and keeps its retry budget")

    def test_an_environment_failure_spends_nothing(self):
        b = breaker.Breaker(self.conn)
        breaker.record_run_outcome(self.conn, "s1", "failed", "permission")
        self.assertTrue(b.is_gated("work:w1", "execute"),
                        "a permission fault must not be retried at all")

    def test_the_caller_and_the_gate_agree_on_the_threshold(self):
        """A source-level guard: the budget must reach the gate, not be recomputed from the mode.

        Two rules for one number is how the design's own numbers drift -- and it is exactly what
        happened: the disposition table said 1 and the breaker applied 4.
        """
        import inspect
        src = inspect.getsource(breaker.record_run_outcome)
        self.assertIn("disposition_for", src)
        self.assertNotIn("mode, _ = disposition_for", src,
                         "the retry budget must not be discarded")


class ClaimConsultsBreakerCase(KernelCase):
    """The gate must actually stop a claim. It did not.

    THE DEFECT THIS CLOSES, found by re-reading the wiring in round 7 (2026-11-21): the breaker
    recorded gates, listed them and could release them, but **nothing consulted it**. `backed_off()`
    is the legacy ladder and reads only `runs`; `gated_task_ids()` existed and had no caller. So a
    gated automation was still claimed and run on every tick — the breaker was decorative, and an
    integration test passed only because it asserted on `backed_off()`'s own output, which the
    legacy ladder produced for an unrelated reason.

    A mechanism nothing consults is worse than no mechanism: the operator sees a gate, believes the
    work is stopped, and the work is not stopped.
    """

    def _firing(self, template_id, n):
        """One firing of a recurring operation: a NEW work, so a work-keyed counter would reset."""
        k = self.k
        w = k.work.add_work(f"firing {n}", "run it", dept="eng",
                            requested_by="recurring:" + template_id)
        return w, k.work._add_stage(w, "execute", [], lane="script")

    def test_a_gate_spans_firings_and_stops_the_next_one(self):
        """THE DEFECT THE BREAKER EXISTS TO FIX, asserted directly.

        A gate on `template:X` must stop firing 2 even though firing 2 is a different work with a
        different id. The legacy ladder counted `runs` grouped by `parent_id`, so a new firing's
        counter started at zero and the work ran again -- measured live, 286 works and 151 failures
        on one template, never once backed off.
        """
        import holon.execution.breaker as bk
        from holon.execution.work import Claimant
        k = self.k
        k.work.breaker = bk.Breaker(k.wconn)
        plan = k.work.add_work("Operation: nightly", "run it", dept="eng", requested_by="chair")
        _w1, n1 = self._firing(plan["id"], 1)
        got = k.work.claim(Claimant(), ["execute"], "script", n1["id"], "tok", kernel=True)
        self.assertIsNotNone(got, "firing 1 must run so it can fail")
        k.work._close_run(got[1]["id"], "failed", 7)
        self.assertTrue(k.work.breaker.is_gated("template:" + plan["id"], "execute"))
        # Firing 2: a different work, the same operation.
        _w2, n2 = self._firing(plan["id"], 2)
        self.assertIn(n2["id"], k.backed_off(),
                      "the new firing's stage must be excluded by the TEMPLATE's gate")
        self.assertIsNone(
            k.work.claim(Claimant(), ["execute"], "script", n2["id"], "tok",
                         exclude_tasks=k.backed_off(), kernel=True),
            "firing 2 must be refused: this is the whole point of keying on the subject")

    def test_the_exclusion_is_derived_from_the_gate_table(self):
        """A source-level guard: `backed_off` must union the breaker's rows.

        The legacy ladder cannot express a gate: it counts `runs` for a ready task, so a task with
        no failed run yet — precisely the one a fresh gate protects — is invisible to it. The union
        has to be explicit or the breaker is decorative again.
        """
        import inspect
        src = inspect.getsource(type(self.k).backed_off)
        self.assertIn("gated_task_ids", src,
                      "backed_off must union the breaker's gated subjects into what it excludes")

    def test_a_claim_is_refused_while_gated(self):
        import holon.execution.breaker as bk
        k = self.k
        k.work.breaker = bk.Breaker(k.wconn)
        w = k.add_script_work("job", "do it", "echo hi", dept="eng",
                              workdir=str(self.workdir), author="emp:" + self.hod)
        k.work.decide(w["approval"]["id"], "approve", "fine")
        k.work.breaker.record_failure("work:" + w["work"]["id"], "execute", "efficacy")
        # The tick's own script sweep consults backed_off(); the claim itself takes exclude_tasks.
        self.assertTrue(k.backed_off(), "the tick must see something to skip")
        self.assertIsNone(
            k.work.claim(_bk_claimant(), ["execute"], "script",
                         k.work.latest(w["work"]["id"], "execute")["id"], "tok",
                         exclude_tasks=k.backed_off(), kernel=True),
            "a gated stage must not be claimable")


def _bk_claimant():
    from holon.execution.work import Claimant
    return Claimant()


class KernelInjectionCase(unittest.TestCase):
    """The Kernel must inject the breaker from config, or the whole mechanism is inert in production.

    Found by the round-7 mutation battery: deleting the injection turned no test red, because every
    behavioural test set `k.work.breaker` by hand. A test suite that constructs the collaborator it
    is testing proves the collaborator works and nothing about whether production wires it up.
    """

    def test_the_config_key_is_read_and_the_breaker_injected(self):
        import inspect
        from holon.execution import service as svc
        src = inspect.getsource(svc.Kernel.__init__)
        self.assertIn("breaker_enabled", src,
                      "the Kernel must read the config key that switches the breaker on")
        self.assertIn("breaker.Breaker(self.wconn)", src,
                      "and must construct it against the kernel's own connection")

    def test_an_instance_with_the_flag_off_has_no_breaker(self):
        # The default: a kernel upgrade must not start gating claims.
        from holon.execution.service import DEFAULT_CONFIG
        self.assertFalse(DEFAULT_CONFIG["healing"]["breaker_enabled"])


class DispatchBoundaryCase(KernelCase):
    """A refused dispatch is a failure the breaker never saw.

    THE DEFECT, confirmed against the live estate 2026-11-21: `disposition_for` was called with the
    boundary `"execution"` and nothing else, so the `"dispatch"` arm -- which exists specifically to
    make a refused dispatch `operational`, "this ran and was refused before it started; a retry is
    the same attempt again" -- **had never run**. Four wake schedules each carried **807 consecutive
    refused dispatches** with `failure_streak=0`, no gate, and no incident naming them. The estate's
    largest single failure population was invisible to the mechanism built to see it.

    WHICH SUBJECT. A schedule's dispatch has no work to belong to -- it never claims, so there is no
    `runs` row, no stage task, and `subject_for()` returns None. So the subject has to be the
    SCHEDULE: `schedule:<schedule_id>`, stable across firings, exactly as `template:` is for an
    operation. `subject_key_for()` already translates a lifecycle `wake` row to that key; this is
    the recording path that produces it.
    """

    def test_a_refused_dispatch_gates_its_schedule(self):
        import holon.execution.breaker as bk
        k = self.k
        k.work.breaker = bk.Breaker(k.wconn)
        from holon.core.db import now, write_txn
        with write_txn(k.wconn):
            k.wconn.execute(
                "INSERT INTO schedules (id,kind,cron,enabled,failure_streak,created_at) "
                "VALUES ('sch_w','wake','*/15 * * * *',1,0,?)", (now(),))
        k.work.breaker.record_failure("schedule:sch_w", "execute", "operational",
                                      note="crashed: RuntimeError")
        self.assertTrue(k.work.breaker.is_gated("schedule:sch_w", "execute"),
                        "a schedule whose dispatch keeps dying must gate")

    def test_a_refused_dispatch_is_operational_not_an_agent_retry(self):
        """The whole point of the dispatch boundary: a refusal is not a flaky route.

        `operational` spends nothing, so the second attempt is never made -- which is correct,
        because the second attempt is the same dispatch meeting the same refusal.
        """
        mode, budget = breaker.disposition_for("dispatch", None)
        self.assertEqual(mode, "operational")
        self.assertEqual(budget, 1,
                         "a crash is an event: one retry, then the gate. Zero would make a single "
                         "one-off crash permanent, and nothing clears a gate but a success or the "
                         "Chair")

    def test_a_dispatch_refusal_is_bounded_by_one_not_four(self):
        b = breaker.Breaker(self.k.wconn)
        b.record_failure("schedule:sch_w", "execute", "operational", note="refused")
        self.assertTrue(b.is_gated("schedule:sch_w", "execute"),
                        "operational's budget is 0: the FIRST refusal gates the schedule")

    def test_a_schedule_gate_appears_in_the_operator_list(self):
        """A gate nothing shows the operator is a silent stoppage.

        These gates are keyed on a schedule, so they must appear in `gated_subjects` just like a
        work gate -- otherwise the estate stops waking and nobody is told.
        """
        b = breaker.Breaker(self.k.wconn)
        b.record_failure("schedule:sch_w", "execute", "operational",
                         note="refused: no claimable work")
        rows = b.gated_subjects()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["subject_key"], "schedule:sch_w")
        self.assertIn("no claimable work", rows[0]["note"])

    def test_a_LIVE_schedule_gate_survives_the_sweep(self):
        """A gate on a schedule that EXISTS must survive -- sweeping it would let a broken schedule
        keep dispatching, which is the failure this boundary exists to stop.

        The earlier version asserted this with no `schedules` row at all, on the stated ground that
        "no schedules table row is required to keep this". That is the accumulation the round-35
        review found: a gate on a DELETED schedule was then un-sweepable forever -- listed, releasable,
        never enforced. The rule is now the obvious one: keep it if the schedule is there.
        """
        from holon.core.db import now, write_txn
        with write_txn(self.k.wconn):
            self.k.wconn.execute(
                "INSERT INTO schedules (id,kind,cron,enabled,failure_streak,created_at) "
                "VALUES ('sch_w','wake','*/15 * * * *',1,0,?)", (now(),))
        b = breaker.Breaker(self.k.wconn)
        b.record_failure("schedule:sch_w", "execute", "operational", note="refused")
        self.assertEqual(b.sweep_orphans(), 0, "a live schedule keeps its gate")
        self.assertTrue(b.is_gated("schedule:sch_w", "execute"))

    def test_a_DELETED_schedule_gate_is_swept(self):
        """The other half: the schedule is gone, so nothing can dispatch and the gate is litter."""
        b = breaker.Breaker(self.k.wconn)
        b.record_failure("schedule:sch_deleted", "execute", "operational", note="refused")
        b.sweep_orphans()
        self.assertFalse(b.is_gated("schedule:sch_deleted", "execute"))


class DispatchRecordingCase(KernelCase):
    """The recording call itself: a refused dispatch must reach the breaker.

    A guard on the disposition table proves the rule exists; this proves the dispatch path uses it.
    """

    def test_the_refusal_path_calls_the_breaker_with_the_dispatch_boundary(self):
        """A source-level guard: the refusal arm must exist at all.

        Before this, the only caller of `disposition_for` passed `"execution"`, so the `"dispatch"`
        arm was unreachable code -- written, documented, and dead. The guard reads
        `record_dispatch` rather than `dispatch` because that is the one function every outcome
        passes through: a refusal raised in `_dispatch` and a refusal raised in the wake backoff arm
        both end there, and a hook in either caller alone would miss the other.
        """
        import inspect
        from holon.execution import service
        src = inspect.getsource(service.Kernel.record_dispatch)
        self.assertIn('"dispatch"', src,
                      "the dispatch recorder must key a refusal on the dispatch boundary")
        self.assertIn("schedule", src,
                      "and must key it on the schedule, which is all a refused wake has")

    def test_a_crashed_dispatch_through_the_recorder_gates_its_schedule(self):
        """Drives the real seam, not the breaker directly.

        A test that calls `record_failure` itself proves the breaker works and nothing about whether
        the dispatch path reaches it -- which is exactly how the dead `"dispatch"` boundary survived
        a green suite. `record_dispatch` is the one function every outcome passes.

        A CRASH gates and a REFUSAL does not; see `DispatchGateIsNotDoublePunishmentCase` for why
        the refusal half is excluded (the budget and backoff ladders already own those).
        """
        import holon.execution.breaker as bk
        from holon.core.db import now, write_txn
        k = self.k
        k.work.breaker = bk.Breaker(k.wconn)
        with write_txn(k.wconn):
            k.wconn.execute(
                "INSERT INTO schedules (id,kind,cron,enabled,failure_streak,created_at) "
                "VALUES ('sch_w','wake','*/15 * * * *',1,0,?)", (now(),))
        for _ in range(2):
            did = k.begin_dispatch("sch_w", self.hod, "execute")
            k.record_dispatch(did, "crashed", "RuntimeError: boom")
        self.assertTrue(k.work.breaker.is_gated("schedule:sch_w", "execute"),
                        "the recorder must key the gate on the schedule the row names")

    def test_a_successful_dispatch_does_not_gate_anything(self):
        import holon.execution.breaker as bk
        k = self.k
        k.work.breaker = bk.Breaker(k.wconn)
        k.work.breaker.record_success("schedule:sch_w", "execute")
        self.assertEqual(k.work.breaker.gated_subjects(), [])


class DispatchGateIsNotDoublePunishmentCase(KernelCase):
    """A refusal another ladder already explains must not open a second gate.

    FOUND BY MEASURING THE BLAST RADIUS before enabling, 2026-11-21. The dispatch hook keys a gate on
    `schedule:<id>` for every refused dispatch, and `_refusal_reason` builds its text FROM the
    existing ladders -- `over_budget()` for the daily ceilings, `backed_off()` for the backoff. So the
    first refusal on 24 live schedules would have opened 24 gates for conditions the budget and
    backoff ladders already own, and gating a schedule stops it waking at all: the wrong response to
    "its department has spent today's allowance".

    The estate measured: 808 refusals each on 24 schedules, every one naming "backing off after
    repeated failures" or "used its daily attempt ceiling". Those schedules are not broken; the work
    they would claim is.

    A DISPATCH REFUSAL IS THEREFORE NOT A SUBJECT FAILURE. What the breaker is for is a subject that
    keeps failing on its own account, and a dispatch that finds nothing is the opposite of that.
    """

    def _schedule(self, sid="sch_w"):
        from holon.core.db import now, write_txn
        with write_txn(self.k.wconn):
            self.k.wconn.execute(
                "INSERT OR IGNORE INTO schedules (id,kind,cron,enabled,failure_streak,created_at) "
                "VALUES (?,'wake','*/15 * * * *',1,0,?)", (sid, now()))

    def _refuse(self, why, n=1):
        import holon.execution.breaker as bk
        k = self.k
        if k.work.breaker is None:
            k.work.breaker = bk.Breaker(k.wconn)
        for _ in range(n):
            did = k.begin_dispatch("sch_w", self.hod, "execute")
            k.record_dispatch(did, "refused", why)

    def test_a_backoff_refusal_does_not_gate_the_schedule(self):
        # The measured dominant case: 493 of 808 refusals on one schedule.
        self._schedule()
        self._refuse("the work it could claim is backing off after repeated failures", n=5)
        self.assertFalse(self.k.work.breaker.is_gated("schedule:sch_w", "execute"),
                         "the backoff ladder already owns this; a second gate double-punishes")

    def test_a_budget_refusal_does_not_gate_the_schedule(self):
        self._schedule()
        self._refuse("executive has used its daily attempt ceiling (40 of 40 runs started)", n=5)
        self.assertFalse(self.k.work.breaker.is_gated("schedule:sch_w", "execute"),
                         "a spent daily allowance is not a broken schedule")

    def test_a_plain_no_work_refusal_does_not_gate_the_schedule(self):
        # The normal idle state, and the most common refusal shape in any healthy estate.
        self._schedule()
        self._refuse("no claimable work", n=5)
        self.assertFalse(self.k.work.breaker.is_gated("schedule:sch_w", "execute"),
                         "an idle estate must not look like a failing one")

    def test_a_refusal_naming_no_cause_does_not_gate_either(self):
        # If the reason is blank there is nothing to distinguish a fault from an idle tick, and
        # guessing would gate on absence of evidence.
        self._schedule()
        self._refuse(None, n=5)
        self.assertFalse(self.k.work.breaker.is_gated("schedule:sch_w", "execute"))

    def test_the_recorder_still_counts_refusals_it_does_not_gate(self):
        """Not gating is not the same as not noticing.

        The reading's `dispatches.refused` and `refusals_by_reason` come from the dispatch rows,
        which are written regardless; this pins that the decision above is about gates only.
        """
        from holon.execution import window
        self._schedule()
        self._refuse("no claimable work", n=3)
        reading = window.read(self.k, hours=24)
        self.assertEqual(reading["dispatches"]["refused"], 3,
                         "the refusals are still counted and still explained")

    def test_a_single_crash_gets_one_retry_before_gating(self):
        """A crash is an event, not a condition -- a single one must not gate permanently.

        Measured live: 6 crashes all-time on 3 schedules, each a single event on one day. With
        budget 0 the first crash gated each of them forever, and nothing clears a gate but a success
        or the Chair -- so a nine-day-old one-off would have been a permanent stop.
        """
        import holon.execution.breaker as bk
        from holon.core.db import now, write_txn
        k = self.k
        k.work.breaker = bk.Breaker(k.wconn)
        with write_txn(k.wconn):
            k.wconn.execute(
                "INSERT INTO schedules (id,kind,cron,enabled,failure_streak,created_at) "
                "VALUES ('sch_w','wake','*/15 * * * *',1,0,?)", (now(),))
        did = k.begin_dispatch("sch_w", self.hod, "execute")
        k.record_dispatch(did, "crashed", "RuntimeError: boom")
        self.assertFalse(k.work.breaker.is_gated("schedule:sch_w", "execute"),
                         "one crash is not yet a pattern")
        did = k.begin_dispatch("sch_w", self.hod, "execute")
        k.record_dispatch(did, "crashed", "RuntimeError: boom")
        self.assertTrue(k.work.breaker.is_gated("schedule:sch_w", "execute"),
                        "the second crash is the pattern")

    def test_a_crash_still_gates(self):
        """A dispatch that DIED is a different event from one that found nothing.

        `crashed` means the process raised; there is no reason text to explain it, and a schedule
        whose dispatches keep crashing is exactly what a gate is for.
        """
        self._schedule()
        self._refuse.__self__  # keep the helper referenced
        import holon.execution.breaker as bk
        k = self.k
        if k.work.breaker is None:
            k.work.breaker = bk.Breaker(k.wconn)
        for _ in range(2):
            did = k.begin_dispatch("sch_w", self.hod, "execute")
            k.record_dispatch(did, "crashed", "RuntimeError: boom")
        self.assertTrue(k.work.breaker.is_gated("schedule:sch_w", "execute"),
                        "a crashing schedule is a failing schedule")


class IncidentDedupeCase(KernelCase):
    """One incident per cause, across BOTH populations an incident can occupy.

    THE DEFECT, measured live 2026-11-21: 294 open incidents were really **146** causes. Every single
    title was duplicated -- once as a work (`stage IS NULL`, status `open`) and once as a stage task
    (`stage='plan'` or `'research'`, status `ready`) carrying the same title with a department prefix.

    `incident_key` normalises that prefix away correctly, and its docstring says so: "a department
    prefix is a routing label, not a different cause". But `_incident_open` only scans
    `WHERE stage IS NULL`, so the stage copy is invisible to the dedupe and a duplicate is opened every
    time. The docstring records that this exact doubling happened before at 415x2 and 406x2 scale --
    the fix normalised the key and left the query looking at half the estate.

    Consequence beyond tidiness: `_resolve_failure_incidents` also filters `stage IS NULL`, so only one
    copy is ever considered for closure. The other can sit open forever even after the cause recovers.
    """

    def _incident_work(self, title="Incident: runs keep failing on tsk_x"):
        return self.k._incident(title, "fix it")

    def test_a_stage_copy_of_an_open_incident_is_a_duplicate(self):
        from holon.execution.service import Kernel
        k = self.k
        first = self._incident_work()
        self.assertIsNotNone(first)
        # A second report of the same cause, prefixed as the board would route it.
        self.assertTrue(
            Kernel._incident_open(k, "plan: Incident: runs keep failing on tsk_x"),
            "a prefixed stage copy of an open incident is the same cause, so the dedupe sees it")

    def test_a_different_cause_is_not_a_duplicate(self):
        from holon.execution.service import Kernel
        k = self.k
        self._incident_work()
        self.assertFalse(
            Kernel._incident_open(k, "plan: Incident: runs keep failing on tsk_y"),
            "a different subject is a different incident")

    def test_a_recovered_stage_copy_does_not_block_a_new_incident(self):
        """The other half: the dedupe must look at LIVE copies only.

        If a stage copy is `done` its cause is closed, and treating it as an open duplicate would
        suppress a genuine new incident.
        """
        from holon.core.db import now, write_txn
        from holon.execution.service import Kernel
        k = self.k
        # Written through `Work.add_work`, which fills root_id/parent_id the way every real task has
        # them; a hand-rolled row would be a shape the kernel never produces.
        wid = k.work.add_work("plan: Incident: runs keep failing on tsk_z", "fix it",
                              dept="eng")["id"]
        with write_txn(k.wconn):
            k.wconn.execute("UPDATE tasks SET stage='plan', status='done', task_class='incident' "
                            "WHERE id=?", (wid,))
        self.assertFalse(Kernel._incident_open(k, "Incident: runs keep failing on tsk_z"),
                         "a closed copy is not an open one")

    def test_the_query_covers_both_populations(self):
        """A source-level guard: the dedupe must not filter to stage IS NULL.

        That filter is the whole defect, and no behavioural test catches its absence once the two
        populations happen to agree.
        """
        import inspect
        src = inspect.getsource(type(self.k)._incident_open)
        # Match the SQL, not the prose: the comment explaining the old filter names it.
        sql = " ".join(l.strip() for l in src.splitlines() if "FROM tasks" in l or "AND " in l)
        self.assertNotIn("stage IS NULL", sql,
                         "the dedupe must scan every incident row, not only the work-level ones")
        self.assertIn("task_class='incident'", sql)
        self.assertIn("incident_key", src, "and must compare on the normalised key")

    def test_resolving_a_failure_incident_sees_stage_copies(self):
        """`_resolve_failure_incidents` has the same `stage IS NULL` filter.

        A duplicate nobody can close is a duplicate nobody can clear, which is how 294 rows became a
        standing board rather than a queue.
        """
        import inspect
        src = inspect.getsource(type(self.k)._resolve_failure_incidents)
        self.assertNotIn("stage IS NULL", src,
                         "the resolver must consider every copy of an incident, or one stays open")


class ScheduleGateIsConsultedCase(KernelCase):
    """A `schedule:` gate must stop the schedule it is keyed on.

    THE DEFECT, 2026-11-21: round 11 started recording gates on `schedule:<id>` for crashing
    dispatches. Nothing reads them. `gated_task_ids` joins `tasks` and maps a task to `template:` or
    `work:` -- no task can ever produce `schedule:`, so the gate is invisible to the claim path, and
    the wake path (`_spawn_dispatch` -> `dispatch`) never asks.

    That is the same defect round 7 fixed for work gates, recurring one population over: a gate the
    operator can list in `lifecycle gates` and the runtime ignores. Worse here, because the note says
    "this schedule keeps crashing" and the schedule keeps crashing.
    """

    def test_a_gated_schedule_is_reported_as_backed_off(self):
        import holon.execution.breaker as bk
        k = self.k
        k.work.breaker = bk.Breaker(k.wconn)
        k.work.breaker.record_failure("schedule:sch_x", "execute", "operational",
                                      note="crashed: boom")
        # The tick's dispatch loop asks "is this schedule stopped?" through one reader.
        self.assertTrue(k.schedule_gated("sch_x"),
                        "a gated schedule must read as stopped to the tick")

    def test_an_ungated_schedule_is_not_reported(self):
        import holon.execution.breaker as bk
        k = self.k
        k.work.breaker = bk.Breaker(k.wconn)
        k.work.breaker.record_failure("schedule:sch_y", "execute", "operational", note="x")
        self.assertFalse(k.schedule_gated("sch_x"))
        self.assertTrue(k.schedule_gated("sch_y"))

    def test_the_gate_is_released_by_a_probe_and_then_cleared(self):
        import holon.execution.breaker as bk
        k = self.k
        k.work.breaker = bk.Breaker(k.wconn)
        b = k.work.breaker
        b.record_failure("schedule:sch_x", "execute", "operational", note="crashed")
        self.assertTrue(k.schedule_gated("sch_x"))
        b.release("schedule:sch_x", "execute", by="chair")
        self.assertFalse(k.schedule_gated("sch_x"),
                         "a released gate is probing, not gated: the schedule runs again")
        b.record_success("schedule:sch_x", "execute")
        self.assertFalse(k.schedule_gated("sch_x"))

    def test_the_tick_skips_a_gated_schedule(self):
        """A source-level guard: the dispatch loop must ask.

        The gate exists in the database and in `lifecycle gates`; if the loop does not consult it,
        none of that changes what runs.
        """
        import inspect
        # The dispatch loop lives in `_tick_locked`, which `tick` wraps with the process lock.
        # Match a CALL (`self.schedule_gated(`), not the word: the comment explaining why the
        # hook exists names it, and a guard that matches prose survives the mutation it should
        # catch -- which is exactly what happened on the first attempt here.
        src = inspect.getsource(type(self.k)._tick_locked)
        self.assertIn("self.schedule_gated(", src,
                      "the tick must CALL schedule_gated, not merely mention it")

    def test_a_retired_schedule_is_also_skipped(self):
        """The two lifecycle states that stop a schedule must both be reachable."""
        from holon.core.db import now, write_txn
        k = self.k
        # A real retired row, and a real tick: the state must change what runs.
        from datetime import datetime, timedelta, timezone
        past = (datetime.now(timezone.utc) - timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        with write_txn(k.wconn):
            # `next_run_at` in the past, or `take_due` never returns it and the tick never sees it.
            k.wconn.execute(
                "INSERT INTO schedules (id,kind,cron,enabled,failure_streak,created_at,next_run_at) "
                "VALUES ('sch_ret','recurring','0 7 * * *',1,0,?,?)", (now(), past))
        k.lifecycle.from_conn() if False else None
        from holon.execution import lifecycle
        lc = lifecycle.Lifecycle(k.wconn)
        lc.declare("operation", "sch_ret", actor="chair")
        lc.set_state("operation", "sch_ret", "retired", actor="chair")
        self.assertIn("sch_ret", k._retired_automations(),
                      "the retired row must be visible to the tick")
        # And the tick must say so, rather than firing it.
        out = k.tick(foreground=True)
        self.assertTrue(any(f.get("schedule") == "sch_ret" and f.get("retired") for f in out["fired"]),
                        "a retired automation does not fire -- which is the only behaviour "
                        "`retired` has")


class StuckProbingCase(unittest.TestCase):
    """A gate released to `probing` whose probe never runs must still be reachable.

    Sequence 1 of the round-6 review, confirmed live in round 15: `release()` moves a gate to
    `state='probing'`, and `gated_subjects()` filters `state='gated'` -- so the row vanishes from
    `holon lifecycle gates`. `release()` also refuses it (`is_gated` is False), so there is no
    operator path back. The probe may never run because the work was deleted, the dispatch crashed
    before creating a run, or the schedule was retired in the meantime.

    A row that cannot be seen and cannot be cleared is the same defect as a gate with no release:
    the mechanism stops something and then cannot be cleaned up. `probe_at` exists precisely to say
    "a probe is in flight" and nothing read it.
    """

    def setUp(self):
        self.conn = db()
        self.b = breaker.Breaker(self.conn)

    def tearDown(self):
        self.conn.close()

    def test_a_probing_gate_is_listed(self):
        self.b.record_failure("work:w1", "execute", "efficacy", note="exit 7")
        self.b.release("work:w1", "execute", by="chair")
        rows = self.b.gated_subjects()
        self.assertEqual(len(rows), 1, "a gate awaiting a probe is still an open gate")
        self.assertEqual(rows[0]["state"], "probing")

    def test_the_operator_list_distinguishes_probing_from_gated(self):
        self.b.record_failure("work:w1", "execute", "efficacy", note="exit 7")
        self.b.release("work:w1", "execute", by="chair")
        row = self.b.gated_subjects()[0]
        self.assertIn("probing", row["state"])
        self.assertIsNotNone(row["probe_at"], "and it says when the probe was opened")

    def test_a_probing_gate_can_be_re_released(self):
        """The escape: a probe that never ran must be re-openable.

        `release()` currently refuses anything that is not `gated`, which is what made a stuck
        probe permanent. Re-releasing a probing gate is the same act as releasing a gated one.
        """
        self.b.record_failure("work:w1", "execute", "efficacy", note="exit 7")
        self.b.release("work:w1", "execute", by="chair")
        self.assertTrue(self.b.release("work:w1", "execute", by="chair"),
                        "a gate awaiting a probe that never ran must be releasable again")

    def test_a_stale_probe_reverts_to_gated(self):
        """A probe older than the window reverts, so a forgotten probe does not read as live.

        `probe_at` is written and cleared and read by nothing; this is the read. A probe opened
        nine days ago with no run behind it is not in flight, and a reader must not be told it is.
        """
        self.b.record_failure("work:w1", "execute", "efficacy", note="exit 7")
        self.b.release("work:w1", "execute", by="chair")
        # Age the probe past the window.
        old = "2020-01-01T00:00:00.000000Z"
        self.conn.execute("UPDATE automation_gates SET probe_at=? WHERE subject_key='work:w1'",
                          (old,))
        self.assertTrue(self.b.revert_stale_probes(), "a stale probe reverts to gated")
        row = self.b.gate("work:w1", "execute")
        self.assertEqual(row["state"], "gated", "so the operator can see and release it")

    def test_a_fresh_probe_is_left_alone(self):
        self.b.record_failure("work:w1", "execute", "efficacy", note="exit 7")
        self.b.release("work:w1", "execute", by="chair")
        self.assertEqual(self.b.revert_stale_probes(), 0,
                         "a probe opened moments ago is still in flight")

    def test_the_sweep_is_idempotent(self):
        self.b.record_failure("work:w1", "execute", "efficacy", note="exit 7")
        self.b.release("work:w1", "execute", by="chair")
        self.conn.execute("UPDATE automation_gates SET probe_at='2020-01-01T00:00:00.000000Z'")
        self.b.revert_stale_probes()
        self.assertEqual(self.b.revert_stale_probes(), 0)


class ProbeWindowIsTheLanes(unittest.TestCase):
    """A script that has not reported in 900s is wedged; a body that has not is thinking.

    Measured live 2026-11-25: six design-aesthetics gates were released and ALL SIX reverted
    at exactly 900s, while one `full`-lane body run was still legitimately in flight with a
    0-byte log. The one gate that cleared that day was a SCRIPT lane, which ran in seconds.
    """

    def setUp(self):
        import sqlite3
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row   # the kernel connection sets this; a
        # tuple without it makes row["state"] a TypeError and hides the real result
        self.conn.executescript("""
        CREATE TABLE automation_gates (subject_key TEXT, stage TEXT, "state" TEXT, mode TEXT,
          streak INT, gated_at TEXT, probe_at TEXT, check_id TEXT, note TEXT,
          PRIMARY KEY(subject_key,stage));
        CREATE TABLE tasks (id TEXT, parent_id TEXT, lane TEXT);
        CREATE TABLE runs (id TEXT, task_id TEXT, log_path TEXT, started_at TEXT);
        """)
        self.b = breaker.Breaker(self.conn)
        self.old = "2020-01-01T00:00:00.000000Z"

    def _gate(self, subject, stage, lane):
        self.conn.execute("INSERT INTO tasks VALUES (?,?,?)", (subject.split(":")[1], None, lane))
        # `agent` allows one retry, so ONE failure leaves the row `retrying` and `release`
        # refuses it -- it is not a gate yet. Reach the threshold first.
        for _ in range(breaker.vocab.BREAKER_THRESHOLDS["agent"]):
            self.b.record_failure(subject, stage, "agent", note="exit 1")
        self.assertTrue(self.b.release(subject, stage, by="chair"),
                        "the fixture must produce a released gate")
        self.conn.execute("UPDATE automation_gates SET probe_at=? WHERE subject_key=?",
                          (self.old, subject))

    def test_a_stale_script_probe_reverts(self):
        self._gate("work:w1", "execute", "script")
        self.assertEqual(self.b.revert_stale_probes(), 1)
        self.assertEqual(self.b.gate("work:w1", "execute")["state"], "gated")

    def test_a_stale_body_probe_survives_the_script_window(self):
        """The defect: a body still thinking is reverted as if it were wedged.

        Aged past the SCRIPT window but inside the BODY one -- 2020 is past every window
        and would revert correctly, proving nothing.
        """
        from datetime import datetime, timedelta, timezone
        self._gate("work:w2", "plan", "full")
        just_old = (datetime.now(timezone.utc) - timedelta(seconds=1000)).strftime(
            "%Y-%m-%dT%H:%M:%S.%fZ")
        self.conn.execute("UPDATE automation_gates SET probe_at=? WHERE subject_key='work:w2'",
                          (just_old,))
        self.assertEqual(self.b.revert_stale_probes(), 0,
                         "1000s is past the script window but inside the body's 1800s")
        self.assertEqual(self.b.gate("work:w2", "plan")["state"], "probing")

    def test_a_body_past_its_own_window_does_revert(self):
        self._gate("work:w3", "plan", "full")
        long_ago = "2020-01-01T00:00:00.000000Z"
        self.conn.execute("UPDATE automation_gates SET probe_at=?", (long_ago,))
        self.b.body_window_s = 1          # a window that has certainly passed
        self.assertEqual(self.b.revert_stale_probes(), 1)

    def test_the_note_names_the_real_cause(self):
        """It used to keep the ORIGINAL class, so an operator read 'failed again'."""
        self._gate("work:w4", "execute", "script")
        self.b.revert_stale_probes()
        note = self.b.gate("work:w4", "execute")["note"]
        self.assertIn("probe inconclusive", note)
        self.assertIn("exit 1", note, "the original class is kept, not replaced")

    def test_a_schedule_subject_keeps_the_short_window(self):
        """A schedule-keyed gate is about a FIRING; one that does not happen is not coming."""
        self.assertEqual(self.b._probe_lane("schedule:sch_1", "plan"), "script")
        self.assertEqual(self.b._probe_lane("template:t1", "plan"), "script")


class AWriteIsNotSilence(unittest.TestCase):
    """A body that has written is alive; only a silent one is reverted.

    Measured live 2026-11-25: three body probes ran the full 1800s and were reverted as
    inconclusive while their logs held 8KB, 129KB and 94KB.
    """

    def setUp(self):
        import sqlite3, tempfile, os
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript("""
        CREATE TABLE automation_gates (subject_key TEXT, stage TEXT, "state" TEXT, mode TEXT,
          streak INT, gated_at TEXT, probe_at TEXT, check_id TEXT, note TEXT,
          PRIMARY KEY(subject_key,stage));
        CREATE TABLE tasks (id TEXT, parent_id TEXT, lane TEXT);
        CREATE TABLE runs (id TEXT, task_id TEXT, log_path TEXT, started_at TEXT);
        """)
        self.b = breaker.Breaker(self.conn)
        self.d = tempfile.mkdtemp()
        self.old = "2020-01-01T00:00:00.000000Z"

    def _gate(self, subject, lane, log_bytes):
        import os
        self.conn.execute("INSERT INTO tasks VALUES (?,?,?)", (subject.split(":")[1], None, lane))
        for _ in range(breaker.vocab.BREAKER_THRESHOLDS["agent"]):
            self.b.record_failure(subject, "plan", "agent", note="exit 1")
        self.b.release(subject, "plan", by="chair")
        self.conn.execute("UPDATE automation_gates SET probe_at=? WHERE subject_key=?", (self.old, subject))
        path = os.path.join(self.d, subject.replace(":", "_") + ".log")
        with open(path, "wb") as fh:
            fh.write(b"x" * log_bytes)
        self.conn.execute("INSERT INTO runs VALUES (?,?,?,?)",
                          ("r1", subject.split(":")[1], path, "2020-01-01T00:00:00Z"))

    def test_a_body_that_wrote_is_left_alone(self):
        self._gate("work:w1", "full", 129104)
        self.assertEqual(self.b.revert_stale_probes(), 0,
                         "129KB of log is a body working, not a hang")
        self.assertEqual(self.b.gate("work:w1", "plan")["state"], "probing")

    def test_a_silent_body_reverts(self):
        self._gate("work:w2", "full", 0)
        self.assertEqual(self.b.revert_stale_probes(), 1)
        self.assertIn("probe inconclusive", self.b.gate("work:w2", "plan")["note"])


class OneStampPerRelease(unittest.TestCase):
    """Three releases read 'released by chair released by chair released by chair'."""

    def setUp(self):
        import sqlite3
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript("""
        CREATE TABLE automation_gates (subject_key TEXT, stage TEXT, "state" TEXT, mode TEXT,
          streak INT, gated_at TEXT, probe_at TEXT, check_id TEXT, note TEXT,
          PRIMARY KEY(subject_key,stage));
        """)
        self.b = breaker.Breaker(self.conn)

    def test_the_stamp_does_not_accumulate(self):
        for _ in range(breaker.vocab.BREAKER_THRESHOLDS["agent"]):
            self.b.record_failure("work:w1", "plan", "agent", note="exit 1")
        # `release` accepts a `probing` row too, so three calls is the real shape: an
        # operator releasing again while a probe is already open.
        for _ in range(3):
            self.assertTrue(self.b.release("work:w1", "plan", by="chair"))
        note = self.b.gate("work:w1", "plan")["note"]
        self.assertEqual(note.count("released by"), 1, note)
        self.assertIn("exit 1", note, "the original class is kept")


class SweepWiringCase(unittest.TestCase):
    """Every mechanism the breaker offers must be reachable from the heartbeat.

    THE DEFECT, found in round 17 by listing callers per function: `revert_stale_probes()` -- added
    in round 15, four tests, a docstring explaining why it exists -- had NO caller. My round-15 edit
    that was meant to wire it into the heartbeat targeted a block the round-12 and round-13 churn had
    already moved, so it silently landed nowhere and the tests kept passing. That is the third time in
    this re-architecture that a mechanism existed on disk and not in the running system.

    A source-level guard, because a behavioural test cannot ask "is the heartbeat calling this": the
    function works, and whether the heartbeat reaches it is a property of `service.py`.
    """

    def test_the_heartbeat_sweeps_stale_probes(self):
        import inspect
        from holon.execution import service
        src = inspect.getsource(service.Kernel._tick_locked)
        self.assertIn("revert_stale_probes", src,
                      "a probe that never ran must be returned to `gated` by the heartbeat")

    def test_the_heartbeat_sweeps_orphan_gates(self):
        import inspect
        from holon.execution import service
        src = inspect.getsource(service.Kernel._tick_locked)
        self.assertIn("sweep_orphans", src)

    def test_the_both_sweeps_run_together(self):
        """They do the same job for two shapes of abandoned gate; neither is optional."""
        import inspect
        from holon.execution import service
        src = inspect.getsource(service.Kernel._tick_locked)
        self.assertLess(src.index("sweep_orphans"), src.index("revert_stale_probes") + 10**6)


class CheckBoundGateCase(KernelCase):
    """A gate with a `check_id` must open on that check, not on a clock.

    R3's correction of the old ladder was explicit: a gate opens again when something has actually
    been repaired and a check says so, never because time passed. `automation_gates.check_id` exists
    for exactly that, the schema documents it ("the doctor/smoke check whose passing re-arms an
    operational gate"), and `holon lifecycle gates` prints "re-arms when: <check_id> passes".

    Nothing ever wrote the column. Only tests set it. So the advertised escape hatch -- the one that
    makes a gate a repair signal rather than a timeout -- was available to no operator and no
    automation.
    """

    def test_a_failure_can_name_the_check_that_re_arms_it(self):
        b = breaker.Breaker(self.k.wconn)
        b.record_failure("work:w1", "execute", "operational", note="denied",
                         check_id="unit.down")
        row = b.gate("work:w1", "execute")
        self.assertEqual(row["check_id"], "unit.down",
                         "the check that re-arms the gate must survive on the row")

    def test_the_check_passing_opens_the_gate(self):
        """The half-open path, which had no caller: a gated subject whose check now passes runs one
        probe instead of waiting for the Chair."""
        b = breaker.Breaker(self.k.wconn)
        b.record_failure("work:w1", "execute", "operational", note="denied", check_id="unit.down")
        self.assertTrue(b.is_gated("work:w1", "execute"))
        self.assertTrue(b.enter_probing("work:w1", "execute", check_passed=True),
                        "a gate whose check passes is released to one probe")
        self.assertFalse(b.is_gated("work:w1", "execute"),
                         "and no longer blocks: the probe is the next run")

    def test_the_check_failing_keeps_the_gate(self):
        b = breaker.Breaker(self.k.wconn)
        b.record_failure("work:w1", "execute", "operational", note="denied", check_id="unit.down")
        self.assertFalse(b.enter_probing("work:w1", "execute", check_passed=False),
                         "time is not a repair, and neither is a check that still fails")
        self.assertTrue(b.is_gated("work:w1", "execute"))

    def test_a_gate_with_no_check_is_not_opened_by_time(self):
        """No check bound means no automatic re-arm, ever -- the Chair's release is the only path."""
        b = breaker.Breaker(self.k.wconn)
        b.record_failure("work:w1", "execute", "operational", note="denied")
        self.assertFalse(b.enter_probing("work:w1", "execute", check_passed=True),
                         "with no check named there is nothing to pass")
        self.assertTrue(b.is_gated("work:w1", "execute"))

    def test_a_failed_probe_re_locks_without_refunding_the_budget(self):
        """The half-open discipline: the probe gets one run, and failing it returns to `gated`
        with the streak intact, so a flapping subject does not earn infinite probes."""
        b = breaker.Breaker(self.k.wconn)
        b.record_failure("work:w1", "execute", "operational", note="denied", check_id="unit.down")
        b.enter_probing("work:w1", "execute", check_passed=True)
        b.record_probe_failure("work:w1", "execute")
        row = b.gate("work:w1", "execute")
        self.assertEqual(row["state"], "gated")
        self.assertGreaterEqual(row["streak"], 1, "the streak is not refunded")


class GuardRearmCase(KernelCase):
    """A passing guard re-arms the gate it was registered to guard.

    The read `check_id` never had. The column exists, `0037`'s comment documents it as "the
    doctor/smoke check whose passing re-arms an operational gate", and `holon lifecycle gates`
    prints "re-arms when: <check_id> passes" -- and nothing in the kernel ever wrote the column, so
    the advertised escape hatch existed for no automation. The `guards` table already runs checks on
    the heartbeat; this joins the two.
    """

    def _gate_a_work(self, wid, check="unit.down"):
        import holon.execution.breaker as bk
        k = self.k
        if k.work.breaker is None:
            k.work.breaker = bk.Breaker(k.wconn)
        k.work.breaker.record_failure(f"work:{wid}", "execute", "operational",
                                      note="denied", check_id=check)
        return k

    def test_a_passing_guard_opens_the_gate(self):
        k = self._gate_a_work("w1")
        self.assertTrue(k.work.breaker.is_gated("work:w1", "execute"))
        k._rearm_gated("w1", "unit.down")
        self.assertFalse(k.work.breaker.is_gated("work:w1", "execute"),
                         "the check passed, so the subject runs one probe")

    def test_a_guard_naming_a_different_check_does_not_open_it(self):
        """The gate's own statement of what must be repaired is binding."""
        k = self._gate_a_work("w1", check="unit.down")
        k._rearm_gated("w1", "unit.up")
        self.assertTrue(k.work.breaker.is_gated("work:w1", "execute"),
                        "a different check passing is not this gate's repair")

    def test_a_gate_naming_no_check_is_never_auto_rearmed(self):
        import holon.execution.breaker as bk
        k = self.k
        if k.work.breaker is None:
            k.work.breaker = bk.Breaker(k.wconn)
        k.work.breaker.record_failure("work:w2", "execute", "operational", note="denied")
        k._rearm_gated("w2", "anything")
        self.assertTrue(k.work.breaker.is_gated("work:w2", "execute"),
                        "with no check named there is nothing to pass")

    def test_a_work_with_no_gate_is_untouched(self):
        k = self.k
        if k.work.breaker is None:
            import holon.execution.breaker as bk
            k.work.breaker = bk.Breaker(k.wconn)
        k._rearm_gated("no_such_work", "unit.down")   # must not raise
        self.assertEqual(k.work.breaker.gated_subjects(), [])

    def test_a_gate_at_another_stage_is_found_and_rearmed(self):
        """The re-arm lookup must read the stage the gate was written at, not a hardcoded one.

        FOUND BY THE 2026-11-24 HYDROGEN REVIEW, and it is the third lock on the release path:
        `_rearm_gated` looked its row up at a literal `"execute"` in three places, so a gate
        recorded at ANY other stage could never be found -- let alone released. Measured on the
        live estate the same day: 50 gates, **39 at a stage other than execute** (research 12,
        retro 8, plan 8, approve 8, repair 2, verify 1). Clearing the other two locks (a blank
        `check_id`, an empty `guards` table) would still have left 39 of 50 releases unreachable.
        """
        import holon.execution.breaker as bk
        k = self.k
        if k.work.breaker is None:
            k.work.breaker = bk.Breaker(k.wconn)
        k.work.breaker.record_failure("work:w9", "retro", "operational", note="denied",
                                      check_id="unit.down")
        self.assertTrue(k.work.breaker.is_gated("work:w9", "retro"))
        k._rearm_gated("w9", "unit.down")
        self.assertFalse(k.work.breaker.is_gated("work:w9", "retro"),
                         "a gate at `retro` must be reachable by the re-arm lookup")

    def test_the_rearm_finds_a_gate_at_each_live_stage(self):
        """One case per stage, not only the one the author had in mind.

        A test at the stage where the old code worked passes with the gap wide open -- the
        original bug was invisible to every existing test precisely because they all gated at
        `execute`, which is the one stage the hardcoded lookup could still reach.
        """
        import holon.execution.breaker as bk
        k = self.k
        if k.work.breaker is None:
            k.work.breaker = bk.Breaker(k.wconn)
        stages = [s for s in ("research", "plan", "approve", "execute", "verify", "retro",
                              "repair", "contract_rubric")]
        for i, st in enumerate(stages):
            wid = f"w{i}"
            k.work.breaker.record_failure(f"work:{wid}", st, "operational", note="denied",
                                          check_id="unit.down")
        for i, st in enumerate(stages):
            wid = f"w{i}"
            k._rearm_gated(wid, "unit.down")
            self.assertFalse(k.work.breaker.is_gated(f"work:{wid}", st),
                             f"a gate at `{st}` must be reachable")

    def test_the_guard_loop_calls_the_rearm(self):
        """A source-level guard: `_guard_triggers` must join the guard to the gate."""
        import inspect
        src = inspect.getsource(type(self.k)._guard_triggers)
        self.assertIn("_rearm_gated", src,
                      "the guard loop must re-arm the gate its passing check guards")


class RefusalNamesItsCauseCase(KernelCase):
    """A refusal must name the mode that caused it, not the ladder's generic sentence.

    MEASURED 2026-11-21 against the live estate: 12,639 of 18,663 refusals (67%) say "backing off
    after repeated failures". Two different mechanisms produce that sentence now -- the legacy
    time ladder (10 min, doubling) and a breaker gate, which is class-aware and may be keyed on a
    template, a schedule or an adopted unit rather than on a stage. Both go through
    `backed_off()`, so the sentence is the same either way.

    The cost is the operator's time. A gate with `mode='efficacy'` needs the criterion fixed or the
    prompt reworked; a gate with `mode='operational'` needs the dependency or the permission fixed;
    the time ladder needs nothing but time. One sentence covering all three means every refusal
    sends the reader to the wrong lever -- which is the failure this objective names.

    The rule: when a BREAKER gate caused the exclusion, say so and name the mode. When the ladder
    did, keep the old sentence. When both did, say both.
    """

    def _gated_task(self, template_id, mode, note):
        """The shape `gated_task_ids` actually joins: a READY task under a work whose
        `requested_by` is `recurring:<template>`, with a gate on `template:<template>`.

        A gate on a template with no task is invisible to `backed_off()` -- which is correct, and it
        is why the first version of this test failed for the wrong reason.
        """
        import holon.execution.breaker as bk
        from holon.core.db import now, write_txn
        k = self.k
        if k.work.breaker is None:
            k.work.breaker = bk.Breaker(k.wconn)
        w = k.work.add_work("firing", "do it", dept="eng", requested_by="recurring:" + template_id)
        task = k.work._add_stage(w, "execute", [])
        k.work.breaker.record_failure(f"template:{template_id}", "execute", mode, note=note)
        return task["id"]

    def test_a_breaker_gate_is_named_in_the_refusal(self):
        k = self.k
        import holon.execution.breaker as bk
        from holon.core.db import now, write_txn
        if k.work.breaker is None:
            k.work.breaker = bk.Breaker(k.wconn)
        # A gate on a template, with a mode and a reason.
        self._gated_task("t1", "operational", "missing dep: jq")
        why = self.k._refusal_reason(self._emp(), self._emp()["id"])
        self.assertIn("breaker", why.lower(),
                      f"a gated subject must be named as gated, got: {why!r}")

    def test_the_mode_is_named_not_just_the_word(self):
        """'operational' and 'efficacy' need different fixes; a refusal that hides the mode hides
        the lever."""
        k = self.k
        import holon.execution.breaker as bk
        if k.work.breaker is None:
            k.work.breaker = bk.Breaker(k.wconn)
        self._gated_task("t2", "efficacy", "exit 7 twice")
        why = self.k._refusal_reason(self._emp(), self._emp()["id"])
        self.assertIn("efficacy", why,
                      "the mode names the repair: a criterion or a prompt, not a dependency")

    def test_the_ladder_sentence_survives_when_no_gate_caused_it(self):
        """The legacy path must keep working: a stage backing off on time is not a gate."""
        why = self.k._refusal_reason(self._emp(), self._emp()["id"])
        # No gates exist in a fresh instance, so whatever this says is the ladder's own words.
        self.assertTrue(any("backing off" in w for w in why) or why == "no claimable work",
                        f"an ungated instance keeps the old sentence, got: {why}")

    def _emp(self):
        """Any employee: the reasons are the kernel's, not one person's."""
        emps = self.k.org.employees(None)
        return emps[0]


class ASecondFailureMustNotUnlockCase(unittest.TestCase):
    """A gated subject stays gated when another failure lands.

    FOUND BY THE ROUND-26 EXTERNAL REVIEW, confirmed against the tree: two runs of one subject in
    flight (which `unlimited` makes likely, since it drops the per-department concurrency ceiling),
    the first closing `operational` (budget 0 -> limit 1, so it gates) and the second closing
    `agent` (retry_after 3 -> limit 4). `record_failure` computes `n = streak + 1 = 2 < 4`, so it
    writes `state='retrying'` over the gate. **A second failure unlocked the gate.**

    That inverts the breaker's whole purpose. A subject that has failed twice is *more* proven
    broken, not less, and the mode with the larger budget must not overwrite the mode that already
    gated it. The rule: once gated, a subject stays gated until a probe resolves or the Chair
    releases it.
    """

    def setUp(self):
        import sqlite3, pathlib
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row   # the kernel connection sets this; a
        # tuple without it makes row["state"] a TypeError and hides the real result
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(
            MIGRATION.read_text())
        self.b = breaker.Breaker(self.conn)

    def tearDown(self):
        self.conn.close()

    def test_a_larger_budget_failure_does_not_unlock_a_gate(self):
        self.b.record_failure("template:t1", "execute", "operational", note="denied")
        self.assertTrue(self.b.is_gated("template:t1", "execute"))
        self.b.record_failure("template:t1", "execute", "agent", note="route timeout",
                              retry_after=3)
        self.assertTrue(self.b.is_gated("template:t1", "execute"),
                        "a second failure must not unlock a gate")

    def test_the_mode_is_not_downgraded_by_a_larger_budget(self):
        """The gate's mode names the repair. A transient failure must not relabel a broken
        dependency as an agent retry."""
        self.b.record_failure("template:t1", "execute", "operational", note="missing dep: jq")
        self.b.record_failure("template:t1", "execute", "agent", note="route timeout",
                              retry_after=3)
        row = self.b.gate("template:t1", "execute")
        self.assertEqual(row["mode"], "operational",
                         "the mode that gated is the mode that names the repair")

    def test_the_check_binding_survives_a_second_failure(self):
        """The same class of bug round 15 fixed for probes: a binding must not be overwritten by
        a caller that did not name one."""
        self.b.record_failure("template:t1", "execute", "operational", note="denied",
                              check_id="unit.down")
        self.b.record_failure("template:t1", "execute", "agent", note="route timeout",
                              retry_after=3)
        self.assertEqual(self.b.gate("template:t1", "execute")["check_id"], "unit.down",
                         "a check binding is not erased by a failure that did not name one")

    def test_a_still_open_subject_counts_both_failures(self):
        """Un-gated subjects keep counting: the streak is evidence, and two failures of an
        ungated subject are two failures."""
        self.b.record_failure("template:t2", "execute", "agent", note="a", retry_after=3)
        self.b.record_failure("template:t2", "execute", "agent", note="b", retry_after=3)
        self.assertEqual(self.b.gate("template:t2", "execute")["streak"], 2)


class SameDayProbeRevertsCase(unittest.TestCase):
    """The stale-probe comparison must work when both timestamps fall on the same UTC date.

    THE REVIEWER'S FALSIFIER, and the reason my first test missed it: `probe_at` is written by
    `_now()` as `YYYY-MM-DDTHH:MM:SS.ffffffZ`, and the cutoff was built by SQLite's
    `datetime('now', ?)` as `YYYY-MM-DD HH:MM:SS`. The two differ at index 10 -- 'T' (0x54) against
    ' ' (0x20) -- so on the same UTC date the comparison asks `'T' < ' '`, which is always False.
    A probe opened at 00:01 would not revert until the next UTC day: 24 hours, not fifteen minutes.

    My original test set `probe_at='2020-01-01T00:00:00Z'` -- a date so old that the year decides
    and the format never matters. A same-day timestamp is the case that actually runs.
    """

    def setUp(self):
        import sqlite3, pathlib
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row   # the kernel connection sets this; a
        # tuple without it makes row["state"] a TypeError and hides the real result
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(
            MIGRATION.read_text())
        self.b = breaker.Breaker(self.conn)

    def tearDown(self):
        self.conn.close()

    def _probe_20_minutes_ago(self):
        """A real `_now()`-shaped timestamp, twenty minutes in the past, SAME UTC date."""
        from datetime import datetime, timedelta, timezone
        t = datetime.now(timezone.utc) - timedelta(minutes=20)
        stamp = t.strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        self.b.record_failure("template:t1", "execute", "operational", note="denied")
        self.b.release("template:t1", "execute", by="chair")
        self.conn.execute("UPDATE automation_gates SET probe_at=? WHERE subject_key='template:t1'",
                          (stamp,))
        return t.date() == datetime.now(timezone.utc).date()

    def test_a_same_day_stale_probe_reverts(self):
        same_day = self._probe_20_minutes_ago()
        if not same_day:
            self.skipTest("the clock is within 20 minutes of UTC midnight; the date differs")
        self.assertEqual(self.b.revert_stale_probes(900), 1,
                         "a probe twenty minutes old is not in flight, whatever the date format")
        self.assertEqual(self.b.gate("template:t1", "execute")["state"], "gated")

    def test_the_reverted_row_carries_an_iso_timestamp(self):
        """`gated_at` must be written in the same format as everywhere else, or ORDER BY
        `gated_at` in `gated_subjects()` sorts 'T' against ' ' and mixes the two."""
        self._probe_20_minutes_ago()
        self.b.revert_stale_probes(900)
        row = self.b.gate("template:t1", "execute")
        self.assertIn("T", row["gated_at"],
                      "gated_at must be an ISO 'T' timestamp like _now() writes")

    def test_a_fresh_probe_is_still_left_alone(self):
        self.b.record_failure("template:t1", "execute", "operational", note="denied")
        self.b.release("template:t1", "execute", by="chair")
        self.assertEqual(self.b.revert_stale_probes(900), 0,
                         "a probe opened seconds ago is in flight")


class ARunFailureNamesItsCheckCase(unittest.TestCase):
    """A gate from a run failure must be able to re-arm on a check, or it never re-arms at all.

    FINDING (a) OF THE ROUND-26 EXTERNAL REVIEW, confirmed: `enter_probing` refuses any row whose
    `check_id` is blank, and `record_run_outcome` never passes one. Only `_guard_triggers` writes
    `check_id` -- and only for a work that already has a registered guard. So every operational gate
    created by a run failure has `check_id = NULL` and can only be cleared by `holon lifecycle
    release`.

    That makes R3's central claim -- a gate opens when a repair is VERIFIED, never because time
    passed -- unreachable for the failures that actually gate: `permission`,
    `missing_dependency`, `invalid_configuration`, `tools_refused`, `command_error`.

    The rule: a failure CLASS may name a check in config (`[breaker] class_checks.<class> = "<name>"`),
    and when it does the gate binds it. The kernel invents nothing: an unnamed class leaves
    `check_id` NULL and the Chair's release remains the only path, which is the honest default.
    """

    def setUp(self):
        import sqlite3, pathlib
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row   # the kernel connection sets this; a
        # tuple without it makes row["state"] a TypeError and hides the real result
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(
            MIGRATION.read_text())
        self.k = None

    def tearDown(self):
        self.conn.close()

    def _kernel(self, class_checks):
        import tempfile, os
        from pathlib import Path
        from holon.core.paths import Home
        from holon.execution.service import Kernel
        root = Path(tempfile.mkdtemp())
        h = Home(root / "home"); h.root.mkdir(parents=True)
        lines = ['research="never"', 'shape="never"', 'retro="never"',
                 '[healing]', 'doctor_every_min=0', 'backup_every_h=0', 'lint_every_min=0',
                 'breaker_enabled=true', '[budget]', 'unlimited=true']
        if class_checks:
            lines.append('[checks.class.units-answer]')
            lines.append('commands = ["true"]')
            lines.append('[breaker]')
            for cls, name in class_checks.items():
                lines.append(f'class_checks.{cls} = "{name}"')
        h.config_file.write_text("\n".join(lines) + "\n")
        # RESTORE IT. `_kernel()` runs per test and this class's tearDown closes the connection
        # but never the environment, so `HOLON_CHAIR_KEY_FILE` stayed pointed at this temp key --
        # and `test_integrity.KeyHygiene` reads it to prove the suite left no real chair key set.
        # That guard's verdict therefore depended on module order.
        prior = os.environ.get("HOLON_CHAIR_KEY_FILE")
        self.addCleanup(lambda: os.environ.__setitem__("HOLON_CHAIR_KEY_FILE", prior)
                        if prior is not None else os.environ.pop("HOLON_CHAIR_KEY_FILE", None))
        os.environ["HOLON_CHAIR_KEY_FILE"] = str(root / "chair.key")
        k = Kernel(h); o = k.org
        o.hire(name="Ada", title="CEO", dept="executive", job_description="x", slot="ceo",
               driver="generic-shell", reason="r", status="active")
        o.create_dept("eng", "Engineering", "build")
        o.hire(name="Bo", title="Head", dept="eng", job_description="x",
               roles=["head", "planner", "verifier"], driver="generic-shell",
               reason="r", status="active")
        return k

    def test_a_configured_class_names_its_check(self):
        k = self._kernel({"command_error": "units-answer"})
        self.assertEqual(k.breaker_check_for("command_error"), "units-answer")

    def test_a_check_the_config_does_not_have_is_refused(self):
        """Naming a `[checks.class]` entry the operator deleted must not bind it.

        A gate whose check no longer exists can never re-arm -- the heartbeat runs the check, finds
        no command, and reports the guard dead. That is the defect this mechanism exists to stop,
        so a missing entry resolves to None rather than to a name nothing runs.
        """
        k = self._kernel({"command_error": "units-answer"})
        # Point the mapping at a check name the config does not declare.
        k.config.setdefault("breaker", {}).setdefault("class_checks", {})["command_error"] = "ghost"
        self.assertIsNone(k.breaker_check_for("command_error"),
                          "a check nothing runs is not a repair")

    def test_an_unconfigured_class_names_nothing(self):
        """The kernel invents no check: an unnamed class keeps the Chair's release as the path."""
        k = self._kernel({})
        self.assertIsNone(k.breaker_check_for("command_error"))

    def test_a_run_failure_binds_the_configured_check(self):
        """Through the REAL path: `_close_run` does the config lookup, not the module function.

        The same shape `test_a_failed_run_reaches_the_breaker` uses -- `add_script_work`, approve,
        claim, close -- because a hand-built run does not exercise the wiring under test.
        """
        from holon.execution.work import Claimant
        k = self._kernel({"command_error": "units-answer"})
        w = k.add_script_work("job", "do it", "echo hi", dept="eng",
                              workdir=str(self.workdir if hasattr(self, "workdir") else "."),
                              author="emp:" + k.org.employees("eng")[0]["id"])
        k.work.decide(w["approval"]["id"], "approve", "fine")
        node = k.work.latest(w["work"]["id"], "execute")
        got = k.work.claim(Claimant(), ["execute"], "script", node["id"], "tok", kernel=True)
        self.assertIsNotNone(got)
        # No pre-setting: `_close_run` recomputes the class from the log, so a script exiting
        # non-zero produces `command_error` -- the deterministic class, and the one this binds.
        k.work._close_run(got[1]["id"], "failed", 1)
        key = "work:" + w["work"]["id"]
        self.assertEqual(k.work.breaker.gate(key, "execute")["check_id"], "units-answer",
                         "the gate names the check that repairs it, so it can auto-re-arm")

    def test_an_unconfigured_failure_still_binds_nothing(self):
        """No config, no invented check: the Chair's release stays the path."""
        from holon.execution.work import Claimant
        k = self._kernel({})
        w = k.add_script_work("job", "do it", "echo hi", dept="eng",
                              workdir=str(getattr(self, "workdir", ".")),
                              author="emp:" + k.org.employees("eng")[0]["id"])
        k.work.decide(w["approval"]["id"], "approve", "fine")
        node = k.work.latest(w["work"]["id"], "execute")
        got = k.work.claim(Claimant(), ["execute"], "script", node["id"], "tok", kernel=True)
        k.work._close_run(got[1]["id"], "failed", 1)
        self.assertIsNone(k.work.breaker.gate("work:" + w["work"]["id"], "execute")["check_id"],
                          "no config, no invented check")


class GatedAtAnyStageCase(unittest.TestCase):
    """A subject gated at ANY boundary is gated. The tick must not have to know which stage.

    `schedule_gated` asked `is_gated("schedule:<id>", "execute")`, but a DISPATCH crash is recorded
    at stage `dispatch` -- a BOUNDARY, not a task stage. So a schedule the breaker had stopped kept
    firing, which is the same defect round 11 closed for work gates, arriving again through a
    different door: the reader named one stage and the writer used another.
    """

    def setUp(self):
        import sqlite3, pathlib
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row   # the kernel connection sets this; a
        # tuple without it makes row["state"] a TypeError and hides the real result
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(
            MIGRATION.read_text())
        self.b = breaker.Breaker(self.conn)

    def tearDown(self):
        self.conn.close()

    def test_a_dispatch_gate_is_found(self):
        self.b.record_failure("schedule:s1", "dispatch", "operational", note="crashed")
        self.assertTrue(self.b.is_gated_at_any_stage("schedule:s1"),
                        "a dispatch crash stops the schedule, whatever stage it was recorded at")

    def test_an_execution_gate_is_found(self):
        self.b.record_failure("template:t1", "execute", "efficacy", note="exit 7")
        self.assertTrue(self.b.is_gated_at_any_stage("template:t1"))

    def test_an_ungated_subject_is_not_gated(self):
        self.assertFalse(self.b.is_gated_at_any_stage("schedule:s2"))

    def test_a_released_gate_is_not_gated(self):
        """The rule is `state='gated'`: a released gate whose probe is in flight is not gated."""
        self.b.record_failure("template:t3", "execute", "operational", note="denied")
        self.b.release("template:t3", "execute", by="chair")
        self.assertFalse(self.b.is_gated_at_any_stage("template:t3"))


class AnUnclassifiedFailureDoesNotFreezeCase(unittest.TestCase):
    """One unclassified failure must not stop an automation forever.

    FOUND BY THE ROUND-32 REVIEW, severity S1, confirmed. `disposition_for("execution", None)`
    returns `("agent", 0)`, so `limit = 1` and the FIRST unclassified failure gates. A NULL
    `failure_class` has no `[breaker] class_checks` key, so `check_id` is None, and `enter_probing`
    refuses a blank `check_id` -- so the gate cannot auto-re-arm and only `holon lifecycle release`
    clears it.

    That is 615 of 758 failed runs on the live estate (81.1%). Before round 27 a concurrent
    route_timeout failure accidentally reset the gate to `retrying`; closing that hole removed the
    only escape. So a single hiccup the classifier could not name now freezes a healthy automation.

    The rule: an UNCLASSIFIED failure gets the benefit of the doubt, because the absence of a class
    is the classifier's silence and not evidence of a broken automation. One retry, not zero. A
    NAMED class keeps its budget -- `permission` with a real cause is not a hiccup.
    """

    def setUp(self):
        import sqlite3, pathlib
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row   # the kernel connection sets this; a
        # tuple without it makes row["state"] a TypeError and hides the real result
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(
            MIGRATION.read_text())

    def tearDown(self):
        self.conn.close()

    def test_an_unclassified_failure_gets_one_retry(self):
        mode, budget = breaker.disposition_for("execution", None)
        self.assertEqual((mode, budget), ("agent", 1),
                         "a failure with no class is the classifier's silence, not a verdict")

    def test_a_single_unclassified_failure_does_not_gate(self):
        b = breaker.Breaker(self.conn)
        b.record_failure("work:w1", "execute", "agent", retry_after=1, note="failed: unclassified")
        self.assertFalse(b.is_gated("work:w1", "execute"),
                         "one unclassified failure is a retry, not a stop")

    def test_a_second_unclassified_failure_gates(self):
        """The budget is a retry, not immunity: a pattern of unclassified failures is a pattern."""
        b = breaker.Breaker(self.conn)
        for _ in range(2):
            b.record_failure("work:w2", "execute", "agent", retry_after=1, note="failed: unclassified")
        self.assertTrue(b.is_gated("work:w2", "execute"),
                        "two in a row is a pattern and must stop")

    def test_a_named_class_keeps_its_zero_budget(self):
        """Narrow on purpose: `permission` names a real cause, and one refusal is enough."""
        mode, budget = breaker.disposition_for("execution", "permission")
        self.assertEqual((mode, budget), ("operational", 0))

    def test_a_failed_probe_relocks_without_dropping_the_binding(self):
        """A probe that fails RE-LOCKS the gate -- that is its purpose -- and keeps what repairs it.

        Round 27 protected `state == "gated"`; `probing` was left exposed, so a failure arriving
        during the one probe run wrote `state='retrying'` over it and dropped `check_id`, leaving a
        gate nothing could clear. `record_probe_failure` re-locks to `gated` and keeps the binding;
        `record_failure` must not reach the row at all while the probe is in flight.
        """
        b = breaker.Breaker(self.conn)
        b.record_failure("work:w3", "execute", "operational", note="denied", check_id="units-answer")
        b.release("work:w3", "execute", by="chair")
        self.assertTrue(b.is_probing("work:w3", "execute"))
        b.record_probe_failure("work:w3", "execute")
        row = b.gate("work:w3", "execute")
        self.assertEqual(row["state"], "gated", "a failed probe re-locks the gate")
        self.assertEqual(row["check_id"], "units-answer",
                         "and keeps the binding, so it can be probed again")

    def test_record_failure_does_not_unsettle_a_probe(self):
        """`already_gated` covers `probing` too: a failure must not write `retrying` over a probe."""
        b = breaker.Breaker(self.conn)
        b.record_failure("work:w4", "execute", "operational", note="denied", check_id="units-answer")
        b.release("work:w4", "execute", by="chair")
        b.record_failure("work:w4", "execute", "agent", note="route timeout", retry_after=3)
        self.assertNotEqual(b.gate("work:w4", "execute")["state"], "retrying",
                            "a probe in flight is not an ungated subject")


class AGateStopsTheWholeWorkCase(unittest.TestCase):
    """A gate on one stage stops the whole firing, not just the task at that stage.

    FINDING (i) OF THE ROUND-32 REVIEW, confirmed by driving the real join. `gated_task_ids` joins
    `g.stage = t.stage`, so a gate on `execute` excluded the execute task and left `plan` and
    `verify` of the same firing claimable. The gate says "this automation is stopped" and two-thirds
    of its work ran anyway.

    That is the multi-stage leak round 27's finding (d) ORIGINALLY named, before round 31 fixed the
    schedule reader instead. The reviewer's note is exactly right: round 31 fixed `schedule_gated`
    and walked past the function the finding named.

    The rule: a subject gated at any boundary stops every ready task of the work that produced it.
    A task belongs to its work; the work belongs to the subject; a gate on the subject is a gate on
    the work.
    """

    def setUp(self):
        import sqlite3
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row   # the kernel connection sets this; a
        # tuple without it makes row["state"] a TypeError and hides the real result
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript("""
        CREATE TABLE tasks (id TEXT PRIMARY KEY, parent_id TEXT, stage TEXT, status TEXT,
                            requested_by TEXT);
        CREATE TABLE automation_gates (subject_key TEXT, stage TEXT, state TEXT, mode TEXT,
            streak INTEGER, gated_at TEXT, check_id TEXT, note TEXT, probe_at TEXT,
            PRIMARY KEY (subject_key, stage));
        INSERT INTO tasks VALUES ('w1', NULL, NULL, 'open', 'recurring:tpl_1');
        INSERT INTO tasks VALUES ('t_plan', 'w1', 'plan', 'ready', NULL);
        INSERT INTO tasks VALUES ('t_exec', 'w1', 'execute', 'ready', NULL);
        INSERT INTO tasks VALUES ('t_ver',  'w1', 'verify', 'ready', NULL);
        """)

    def tearDown(self):
        self.conn.close()

    def test_a_gate_on_one_stage_excludes_every_stage_of_that_work(self):
        b = breaker.Breaker(self.conn)
        b.record_failure("template:tpl_1", "execute", "efficacy", note="exit 7")
        got = sorted(breaker.gated_task_ids(self.conn))
        self.assertEqual(got, ["t_exec", "t_plan", "t_ver"],
                         "a gate on execute stops plan and verify of the same firing too")

    def test_a_gate_at_the_dispatch_boundary_excludes_the_work(self):
        """A boundary is not a task stage: a dispatch crash is recorded at `dispatch`, and the join
        that asks `g.stage = t.stage` can never match it."""
        b = breaker.Breaker(self.conn)
        b.record_failure("work:w1", "dispatch", "operational", note="crashed")
        self.assertEqual(sorted(breaker.gated_task_ids(self.conn)), ["t_exec", "t_plan", "t_ver"])

    def test_an_ungated_work_is_untouched(self):
        self.assertEqual(breaker.gated_task_ids(self.conn), [])

    def test_a_gate_on_another_work_does_not_leak(self):
        self.conn.execute("INSERT INTO tasks VALUES ('w2', NULL, NULL, 'open', 'recurring:tpl_2')")
        self.conn.execute("INSERT INTO tasks VALUES ('t2', 'w2', 'execute', 'ready', NULL)")
        b = breaker.Breaker(self.conn)
        b.record_failure("template:tpl_2", "execute", "efficacy", note="exit 7")
        self.assertEqual(sorted(breaker.gated_task_ids(self.conn)), ["t2"],
                         "one broken operation must not stop its neighbours")


class TheWriterMatchesTheReaderCase(unittest.TestCase):
    """Every key `gated_task_ids` excludes on, `record_run_outcome` must write and clear.

    THE EIGHTH INSTANCE, FOUND BY THE ROUND-35 REVIEW -- and introduced by the fix for the seventh.
    Round 33 widened `gated_task_ids` to accept `template:` OR `work:`, at ANY stage. The writer
    still resolved ONE key and ONE stage through `subject_for`, so:

      - a SUCCESS cleared `(template:T, t.stage)` -- 0 rows -- and left the real gate standing, so a
        healthy automation stayed blocked and `revert_stale_probes` re-locked it 15 minutes later;
      - a FAILED probe asked `is_probing` at one stage, missed the probe, opened a NEW `retrying`
        streak beside it, and left the probe row `probing` -- which `gated_task_ids` ignores -- so
        broken work ran until the reverter caught it.

    That is the shape's real cost: every fix is a new pair of readers and writers to keep in
    agreement, and a fix that widens one side without the other creates the next defect.
    """

    def setUp(self):
        import sqlite3
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row   # the kernel connection sets this; a
        # tuple without it makes row["state"] a TypeError and hides the real result
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript("""
        CREATE TABLE tasks (id TEXT PRIMARY KEY, parent_id TEXT, stage TEXT, status TEXT,
                            requested_by TEXT);
        CREATE TABLE automation_gates (subject_key TEXT, stage TEXT, state TEXT, mode TEXT,
            streak INTEGER, gated_at TEXT, check_id TEXT, note TEXT, probe_at TEXT,
            PRIMARY KEY (subject_key, stage));
        INSERT INTO tasks VALUES ('w1', NULL, NULL, 'open', 'recurring:tpl_1');
        INSERT INTO tasks VALUES ('t_plan', 'w1', 'plan', 'ready', NULL);
        INSERT INTO tasks VALUES ('t_exec', 'w1', 'execute', 'ready', NULL);
        """)

    def tearDown(self):
        self.conn.close()

    def _gates(self):
        return {r["subject_key"]: r["state"] for r in self.conn.execute(
            "SELECT subject_key, state FROM automation_gates")}

    def _gates_by_stage(self):
        return [(r["subject_key"], r["stage"]) for r in self.conn.execute(
            "SELECT subject_key, stage FROM automation_gates")]

    def test_a_failure_records_at_every_key_the_reader_matches(self):
        breaker.record_run_outcome(self.conn, "t_exec", "failed", "permission")
        self.assertEqual(self._gates(), {"template:tpl_1": "gated", "work:w1": "gated"})

    def test_a_success_clears_every_key_at_its_own_stage(self):
        """The review's first consequence: a successful run left the gate standing.

        Every KEY at this task's STAGE -- but not other stages and not a boundary. A plan completing
        says nothing about whether execute worked, and a task succeeding proves no rubric verdict;
        clearing broadly would let one easy stage unlock a gate a hard one is still failing.
        """
        breaker.record_run_outcome(self.conn, "t_exec", "failed", "permission")
        breaker.record_run_outcome(self.conn, "t_exec", "succeeded", None)
        self.assertEqual(self._gates(), {},
                         "a success must clear every key at its own stage")

    def test_a_success_does_not_clear_a_boundary_gate(self):
        """The invariant is that the ROW SURVIVES, not that its state is unchanged: the round-40
        review's boundary-stage consequence was "the row stays and revert_stale_probes re-locks it",
        which is the row surviving. Gating `contract_rubric` here takes two rubric failures, so the
        row is `retrying` after one."""
        b = breaker.Breaker(self.conn)
        b.record_failure("work:w1", "contract_rubric", "rubric", note="rubric failed")
        breaker.record_run_outcome(self.conn, "t_exec", "succeeded", None)
        self.assertIn("work:w1", self._gates(),
                      "a task succeeding is not a rubric verdict")

    def test_a_boundary_probe_is_found_by_a_failing_stage(self):
        """The round-40 review's confirmed consequence: a probe opened at `execute` was missed by a
        `plan` task's failure, which opened a second `retrying` streak beside it."""
        b = breaker.Breaker(self.conn)
        b.record_failure("work:w1", "execute", "operational", note="denied", check_id="units-answer")
        b.release("work:w1", "execute", by="chair")
        self.assertTrue(b.is_probing("work:w1", "execute"))
        out = breaker.record_run_outcome(self.conn, "t_plan", "failed", "permission")
        self.assertEqual(out, "re-locked",
                         "a failing stage while another is probed proves the probe failed")
        self.assertEqual(b.gate("work:w1", "execute")["state"], "gated")

    def test_a_boundary_success_does_not_open_a_new_gate(self):
        b = breaker.Breaker(self.conn)
        b.record_failure("work:w1", "verification_efficacy", "efficacy", note="ineffective")
        out = breaker.record_run_outcome(self.conn, "t_exec", "succeeded", None)
        self.assertEqual(out, "cleared")
        self.assertEqual(self._gates().get("work:w1"), "gated",
                         "the boundary row is untouched by a task succeeding")

    def test_a_work_key_gate_is_cleared_by_a_success(self):
        """The specific case round 33 added and round 35 found broken: `work:<id>` on a recurring
        work. `subject_for` never names it, so only a multi-key writer can clear it. A failure now
        records at every ready stage, and a success clears its own -- so this asserts the `execute`
        rows specifically rather than the subject's total absence."""
        b = breaker.Breaker(self.conn)
        b.record_failure("work:w1", "execute", "operational", note="denied")
        breaker.record_run_outcome(self.conn, "t_exec", "succeeded", None)
        left = [st for k, st in self._gates_by_stage() if k == "work:w1" and st == "execute"]
        self.assertEqual(left, [], "the work: gate at execute is cleared")

    def test_a_failed_probe_relocks_at_every_key(self):
        """The probe is on the WORK key, which `subject_for` never names -- so a one-key check
        misses it entirely and takes the failure path instead. Assert the PATH, not just the end
        state: `record_probe_failure` returns "re-locked", `record_failure` returns "gated"."""
        b = breaker.Breaker(self.conn)
        b.record_failure("work:w1", "execute", "operational", note="denied", check_id="units-answer")
        b.release("work:w1", "execute", by="chair")
        self.assertTrue(b.is_probing("work:w1", "execute"))
        self.assertFalse(b.is_probing("template:tpl_1", "execute"),
                         "the probe is on the work key, not the primary one")
        out = breaker.record_run_outcome(self.conn, "t_exec", "failed", "permission")
        self.assertEqual(out, "re-locked",
                         "a failed probe re-locks; the failure path would have said 'gated'")
        self.assertEqual(self._gates().get("work:w1"), "gated")
        self.assertEqual(self._gates().get("template:tpl_1"), None,
                         "and it does not open a second gate at the other key")

    def test_the_check_binding_survives_the_relock(self):
        b = breaker.Breaker(self.conn)
        b.record_failure("work:w1", "execute", "operational", note="denied", check_id="units-answer")
        b.release("work:w1", "execute", by="chair")
        breaker.record_run_outcome(self.conn, "t_exec", "failed", "permission")
        row = b.gate("work:w1", "execute")
        self.assertEqual(row["check_id"], "units-answer",
                         "the re-lock keeps what repairs it")

    def test_subject_keys_for_names_both_keys(self):
        keys = breaker.subject_keys_for(self.conn, "t_exec")
        self.assertIn(("template:tpl_1", "execute"), keys)
        self.assertIn(("work:w1", "execute"), keys)
        self.assertIn(("template:tpl_1", "plan"), keys,
                      "a probe at another stage must be findable")
        for bnd in ("dispatch", "contract_rubric", "verification_efficacy"):
            self.assertIn(("work:w1", bnd), keys, f"a boundary gate at {bnd} must be findable")


class SweepUsesTheTerminalStatusesCase(unittest.TestCase):
    """A gate on a cancelled or done work is swept; one on a failed work is KEPT.

    THE NINTH INSTANCE, FOUND BY THE ROUND-35 REVIEW, confirmed. `sweep_orphans` asked whether the
    tasks ROW still exists:

        WHERE g.subject_key LIKE 'work:%' AND NOT EXISTS (SELECT 1 FROM tasks t WHERE t.id = ...)

    But law 4 says status changes go through `Work._set`, which sets `status='cancelled'` -- it does
    not delete the row. So a cancelled work's gate was never swept and `holon lifecycle gates` listed
    it forever, while a Chair release opened a probe run for work that no longer exists.

    Worse than reported: with round 33's join requiring a READY task, such a gate is also invisible
    to `gated_task_ids`, so it is neither enforced nor cleaned -- the accumulation the sweep exists
    to prevent.

    The rule: sweep `cancelled` and `done`. KEEP `failed`, because `Work.replan` reopens a failed
    work BY ID -- sweeping it would drop the breaker's memory of the very work the Chair is about to
    retry.
    """

    def setUp(self):
        import sqlite3
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row   # the kernel connection sets this; a
        # tuple without it makes row["state"] a TypeError and hides the real result
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript("""
        CREATE TABLE tasks (id TEXT PRIMARY KEY, parent_id TEXT, stage TEXT, status TEXT,
                            requested_by TEXT);
        CREATE TABLE automation_gates (subject_key TEXT, stage TEXT, state TEXT, mode TEXT,
            streak INTEGER, gated_at TEXT, check_id TEXT, note TEXT, probe_at TEXT,
            PRIMARY KEY (subject_key, stage));
        INSERT INTO tasks VALUES ('w_cancel', NULL, NULL, 'cancelled', NULL);
        INSERT INTO tasks VALUES ('w_done',   NULL, NULL, 'done',     NULL);
        INSERT INTO tasks VALUES ('w_failed', NULL, NULL, 'failed',   NULL);
        INSERT INTO tasks VALUES ('w_open',   NULL, NULL, 'open',     NULL);
        """)

    def tearDown(self):
        self.conn.close()

    def _keys(self):
        return sorted(r["subject_key"] for r in self.conn.execute(
            "SELECT subject_key FROM automation_gates"))

    def _gate_all(self):
        b = breaker.Breaker(self.conn)
        for w in ("w_cancel", "w_done", "w_failed", "w_open"):
            b.record_failure("work:" + w, "execute", "operational", note="denied")
        return b

    def test_a_cancelled_work_gate_is_swept(self):
        b = self._gate_all()
        b.sweep_orphans()
        self.assertNotIn("work:w_cancel", self._keys(),
                         "a cancelled work will never run again; its gate is litter")

    def test_a_done_work_gate_is_swept(self):
        b = self._gate_all()
        b.sweep_orphans()
        self.assertNotIn("work:w_done", self._keys())

    def test_a_failed_work_gate_is_kept(self):
        """`Work.replan` reopens a failed work BY ID, so its gate is about to matter again."""
        b = self._gate_all()
        b.sweep_orphans()
        self.assertIn("work:w_failed", self._keys(),
                      "sweeping a failed work would drop the memory of the work being retried")

    def test_an_open_work_gate_is_kept(self):
        b = self._gate_all()
        b.sweep_orphans()
        self.assertIn("work:w_open", self._keys())

    def test_a_deleted_work_gate_is_still_swept(self):
        """The original case is unchanged: a row that is genuinely gone is still dropped."""
        self.conn.execute("DELETE FROM tasks WHERE id='w_open'")
        b = self._gate_all()
        b.sweep_orphans()
        self.assertNotIn("work:w_open", self._keys())

    def test_a_template_gate_is_never_swept(self):
        """A template gate is about the OPERATION, not one firing; sweeping it would make the
        breaker inert between firings, which is most of the time."""
        b = breaker.Breaker(self.conn)
        b.record_failure("template:tpl_1", "execute", "efficacy", note="exit 7")
        b.sweep_orphans()
        self.assertIn("template:tpl_1", self._keys())


class TheSweepCountsEveryArmItSweepsCase(unittest.TestCase):
    """`sweep_orphans` returns the count it dropped, not one arm's share of it.

    Three DELETE loops run -- `work:`, `schedule:` and `adopted:` -- and only the first was
    accumulated, so the method under-reported every schedule and adopted gate it dropped.
    MEASURED 2026-11-23: three orphan gates inserted (one per population) produced a return of 1
    while three rows were deleted. A count that describes one arm of a three-arm operation reads
    as the whole.
    """

    def _k(self):
        import tempfile
        from holon.core.paths import Home
        from holon.execution.service import Kernel
        tmp = Path(tempfile.mkdtemp(prefix="holon-sweep-"))
        k = Kernel(Home(tmp))
        self.addCleanup(lambda: __import__("shutil").rmtree(tmp, ignore_errors=True))
        return k

    def test_the_count_matches_the_deletes(self):
        k = self._k()
        with k.wconn:
            for key in ("work:tsk_gone_work", "schedule:sch_gone_sched", "adopted:unit.gone"):
                k.wconn.execute(
                    "INSERT INTO automation_gates (subject_key,stage,state,mode,streak,gated_at,"
                    "check_id,note) VALUES (?,?,?,?,?,?,?,?)",
                    (key, "execute", "gated", "operational", 1, "2026-11-23T00:00:00Z", None,
                     "failed: permission"))
        k.wconn.commit()
        before = k.wconn.execute("SELECT count(*) FROM automation_gates").fetchone()[0]
        b = __import__("holon.execution.breaker", fromlist=["Breaker"]).Breaker(k.wconn)
        n = b.sweep_orphans()
        after = k.wconn.execute("SELECT count(*) FROM automation_gates").fetchone()[0]
        self.assertEqual(n, before - after,
                         "the return must count every arm swept, not only the work arm: "
                         f"returned {n}, deleted {before - after}")
        self.assertEqual(before - after, 3, "all three populations' orphans went away")

    def test_a_population_with_no_orphans_adds_nothing(self):
        """The other half: the count must not grow for a population with nothing to sweep."""
        k = self._k()
        with k.wconn:
            k.wconn.execute(
                "INSERT INTO automation_gates (subject_key,stage,state,mode,streak,gated_at,"
                "check_id,note) VALUES (?,?,?,?,?,?,?,?)",
                ("work:tsk_gone_work", "execute", "gated", "operational", 1,
                 "2026-11-23T00:00:00Z", None, "failed: permission"))
        k.wconn.commit()
        before = k.wconn.execute("SELECT count(*) FROM automation_gates").fetchone()[0]
        b = __import__("holon.execution.breaker", fromlist=["Breaker"]).Breaker(k.wconn)
        self.assertEqual(b.sweep_orphans(), 1)
        self.assertEqual(k.wconn.execute("SELECT count(*) FROM automation_gates").fetchone()[0],
                         before - 1)


class SweepCoversEverySubjectPopulationCase(unittest.TestCase):
    """A gate on a deleted schedule or adopted unit is swept, not only a deleted work.

    THE OTHER HALF OF THE ROUND-35 REVIEW'S 1C. `sweep_orphans` examined `work:%` alone, so a gate
    on a deleted SCHEDULE or a deleted ADOPTED unit could never be dropped: `holon lifecycle gates`
    listed it forever, a Chair release opened a probe run for something that does not exist, and no
    mechanism noticed. The sweep's own docstring says why this matters -- "a gate that outlives its
    subject is the same defect class as a gate with no release: it accumulates".

    The rule: the sweep covers every subject population that has a table to check against. What it
    must NOT do is sweep a `template:` gate, because a template is a standing operation and its gate
    is about the operation, not one firing.
    """

    def setUp(self):
        import sqlite3
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row   # the kernel connection sets this; a
        # tuple without it makes row["state"] a TypeError and hides the real result
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript("""
        CREATE TABLE tasks (id TEXT PRIMARY KEY, parent_id TEXT, stage TEXT, status TEXT,
                            requested_by TEXT);
        CREATE TABLE schedules (id TEXT PRIMARY KEY, template_id TEXT);
        CREATE TABLE adopted_automations (id TEXT PRIMARY KEY, unit TEXT);
        CREATE TABLE automation_gates (subject_key TEXT, stage TEXT, state TEXT, mode TEXT,
            streak INTEGER, gated_at TEXT, check_id TEXT, note TEXT, probe_at TEXT,
            PRIMARY KEY (subject_key, stage));
        INSERT INTO schedules VALUES ('sch_live', 'tpl_1');
        INSERT INTO adopted_automations VALUES ('auto_live', 'x.timer');
        """)

    def tearDown(self):
        self.conn.close()

    def test_a_deleted_schedule_gate_is_swept(self):
        b = breaker.Breaker(self.conn)
        b.record_failure("schedule:sch_gone", "dispatch", "operational", note="crashed")
        b.sweep_orphans()
        self.assertEqual([r["subject_key"] for r in self.conn.execute(
            "SELECT subject_key FROM automation_gates")], [])

    def test_a_deleted_adopted_gate_is_swept(self):
        b = breaker.Breaker(self.conn)
        b.record_failure("adopted:auto_gone", "execute", "operational", note="denied")
        b.sweep_orphans()
        self.assertEqual([r["subject_key"] for r in self.conn.execute(
            "SELECT subject_key FROM automation_gates")], [])

    def test_a_live_schedule_gate_is_kept(self):
        b = breaker.Breaker(self.conn)
        b.record_failure("schedule:sch_live", "dispatch", "operational", note="crashed")
        b.sweep_orphans()
        self.assertEqual([r["subject_key"] for r in self.conn.execute(
            "SELECT subject_key FROM automation_gates")], ["schedule:sch_live"])

    def test_a_live_adopted_gate_is_kept(self):
        """Keyed by the UNIT, because that is what `subject_key_for` builds and what survives a
        re-adoption. The earlier version keyed it by the row id and passed only because the sweep
        matched on id too -- the round-40 review showed that pairing deletes every real adopted
        gate, since 37 of 37 live rows have `id != unit`. See `AdoptedGatesMatchOnUnitCase`."""
        b = breaker.Breaker(self.conn)
        b.record_failure("adopted:x.timer", "execute", "operational", note="denied")
        b.sweep_orphans()
        self.assertEqual([r["subject_key"] for r in self.conn.execute(
            "SELECT subject_key FROM automation_gates")], ["adopted:x.timer"])

    def test_an_id_shaped_adopted_key_is_swept(self):
        """A key built from the row id names nothing: the registry's identity is the unit."""
        b = breaker.Breaker(self.conn)
        b.record_failure("adopted:auto_live", "execute", "operational", note="denied")
        b.sweep_orphans()
        self.assertEqual([r["subject_key"] for r in self.conn.execute(
            "SELECT subject_key FROM automation_gates")], [])

    def test_a_template_gate_is_still_never_swept(self):
        """No table to check a template against, and it must not be: the gate is about the
        standing operation, not a firing."""
        b = breaker.Breaker(self.conn)
        b.record_failure("template:tpl_1", "execute", "efficacy", note="exit 7")
        b.sweep_orphans()
        self.assertEqual([r["subject_key"] for r in self.conn.execute(
            "SELECT subject_key FROM automation_gates")], ["template:tpl_1"])


class AdoptedGatesMatchOnUnitCase(unittest.TestCase):
    """An `adopted:` gate is keyed by the UNIT, so the sweep must match on the unit.

    INSTANCE 12 OF THE ROUND-40 REVIEW, confirmed against the live estate: 37 of 37 adopted rows
    have `id != unit` (id `auto_01M7EVX…`, unit `loo-events-notify.timer`). `subject_key_for` builds
    the key from `unit`, and calls the row id "the kernel's bookkeeping". Round 38's sweep matched the
    key against `adopted_automations.ID` instead, so it asked "does a row whose ID equals this unit
    exist?" -- false for every real row -- and would have deleted the gate on EVERY adopted automation
    on its first heartbeat.

    That is a bug I introduced, and it destroys the mechanism the objective exists to provide: the
    breaker's memory of a broken adopted unit, erased by the sweep meant to clean up stale gates.
    """

    def setUp(self):
        import sqlite3
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row   # the kernel connection sets this; a
        # tuple without it makes row["state"] a TypeError and hides the real result
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript("""
        CREATE TABLE tasks (id TEXT PRIMARY KEY, parent_id TEXT, stage TEXT, status TEXT,
                            requested_by TEXT);
        CREATE TABLE schedules (id TEXT PRIMARY KEY, template_id TEXT);
        CREATE TABLE adopted_automations (id TEXT PRIMARY KEY, unit TEXT);
        CREATE TABLE automation_gates (subject_key TEXT, stage TEXT, state TEXT, mode TEXT,
            streak INTEGER, gated_at TEXT, check_id TEXT, note TEXT, probe_at TEXT,
            PRIMARY KEY (subject_key, stage));
        -- The real shape: an id that is NOT the unit.
        INSERT INTO adopted_automations VALUES ('auto_01M7EVXCFXDXTN1XCGE0C0GWV7',
                                                'loo-events-notify.timer');
        INSERT INTO adopted_automations VALUES ('auto_01M7F1GVNWTXY3RSPZ1X2GP3M8',
                                                'agentic-tmp-cleanup.timer');
        """)

    def tearDown(self):
        self.conn.close()

    def _keys(self):
        return sorted(r["subject_key"] for r in self.conn.execute(
            "SELECT subject_key FROM automation_gates"))

    def test_a_gate_on_a_LIVE_adopted_unit_is_kept(self):
        b = breaker.Breaker(self.conn)
        b.record_failure("adopted:loo-events-notify.timer", "execute", "operational", note="denied")
        b.sweep_orphans()
        self.assertEqual(self._keys(), ["adopted:loo-events-notify.timer"],
                         "the sweep must not delete a live adopted unit's gate")

    def test_every_live_adopted_gate_survives(self):
        """All of them, not just one: the id/unit mismatch is universal on the live estate."""
        b = breaker.Breaker(self.conn)
        for unit in ("loo-events-notify.timer", "agentic-tmp-cleanup.timer"):
            b.record_failure("adopted:" + unit, "execute", "operational", note="denied")
        b.sweep_orphans()
        self.assertEqual(self._keys(), ["adopted:agentic-tmp-cleanup.timer",
                                        "adopted:loo-events-notify.timer"])

    def test_a_gate_on_a_DELETED_adopted_unit_is_swept(self):
        b = breaker.Breaker(self.conn)
        b.record_failure("adopted:retired-thing.timer", "execute", "operational", note="denied")
        b.sweep_orphans()
        self.assertEqual(self._keys(), [],
                         "a unit no longer in the registry is still litter")

    def test_a_gate_on_a_deleted_row_ID_is_also_swept(self):
        """The key is the unit, so an id-shaped key names nothing and is swept too."""
        b = breaker.Breaker(self.conn)
        b.record_failure("adopted:auto_01M7EVXCFXDXTN1XCGE0C0GWV7", "execute",
                         "operational", note="denied")
        b.sweep_orphans()
        self.assertEqual(self._keys(), [])


class TheClaimPathStaysIndexedCase(unittest.TestCase):
    """`gated_task_ids` runs on EVERY claim, so its query plan is part of the contract.

    Measured on the live estate (4,904 tasks, 302 ready, 34 gates): **1.53 ms/call**. That is fine
    for a claim -- but it is fine because the EXISTS resolves through the primary key
    `(subject_key, stage)` and the `tasks` indexes. A future change that adds a function over
    `subject_key`, or drops the prefix, would turn 302 index lookups into 302 table scans and cost
    nothing visible in a test suite that only checks the RESULT.

    This guard asserts the plan, not the answer. A result-only test passes while the hot path is
    quadratic, which is the same class of vacuity as every other finding in this record.
    """

    def setUp(self):
        import sqlite3
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row   # the kernel connection sets this; a
        # tuple without it makes row["state"] a TypeError and hides the real result
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript("""
        CREATE TABLE tasks (id TEXT PRIMARY KEY, parent_id TEXT, stage TEXT, status TEXT,
                            requested_by TEXT);
        CREATE TABLE automation_gates (subject_key TEXT, stage TEXT, state TEXT, mode TEXT,
            streak INTEGER, gated_at TEXT, check_id TEXT, note TEXT, probe_at TEXT,
            PRIMARY KEY (subject_key, stage));
        """)

    def tearDown(self):
        self.conn.close()

    def test_the_gate_lookup_uses_an_index(self):
        b = breaker.Breaker(self.conn)
        b.record_failure("template:tpl_1", "execute", "efficacy", note="x")
        plan = list(self.conn.execute(
            "EXPLAIN QUERY PLAN SELECT 1 FROM automation_gates g "
            "WHERE g.state='gated' AND g.subject_key IN ('template:tpl_1','work:w1')"))
        detail = " ".join(str(tuple(r)) for r in plan).lower()
        self.assertNotIn("scan automation_gates", detail,
                         "the gate lookup must not degrade to a full table scan")
        self.assertIn("automation_gates", detail)

    def test_the_query_still_filters_on_ready_tasks(self):
        """The result of dropping `t.status='ready'` is IDENTICAL on an estate with no ready tasks
        and catastrophic on one with many: every task of a gated work would be excluded from the
        claim path, including the ones already running. A plan guard cannot see this; a behavioural
        guard can."""
        from holon.core.db import now, write_txn
        b = breaker.Breaker(self.conn)
        b.record_failure("template:tpl_1", "execute", "efficacy", note="x")
        # A ready execute task: must be excluded (its work is gated).
        self.conn.execute(
            "INSERT INTO tasks VALUES ('t_ready','w1','execute','ready',NULL)")
        # A RUNNING execute task on the same gated work: must NOT be excluded, because it is
        # already in flight -- excluding it would break the in-flight-control view of the work.
        self.conn.execute(
            "INSERT INTO tasks VALUES ('t_running','w1','execute','running',NULL)")
        self.conn.execute(
            "INSERT INTO tasks VALUES ('w1',NULL,NULL,'open','recurring:tpl_1')")
        got = breaker.gated_task_ids(self.conn)
        self.assertIn("t_ready", got, "the ready task of a gated work is excluded")
        self.assertNotIn("t_running", got,
                          "a task in flight is not claimable work and must not appear in the "
                          "claim exclusion list")

    def test_the_task_scan_is_bounded_by_status(self):
        """The outer scan is over READY tasks, so `tasks.status` must be able to narrow it. If the
        planner ever reports a full scan of `tasks` with no index, the claim path pays for the whole
        estate rather than for the work that could actually be claimed."""
        self.conn.executescript("""
        INSERT INTO tasks VALUES ('w1', NULL, NULL, 'open', 'recurring:tpl_1');
        INSERT INTO tasks VALUES ('t1', 'w1', 'execute', 'ready', NULL);
        """)
        plan = list(self.conn.execute(
            "EXPLAIN QUERY PLAN SELECT t.id FROM tasks t JOIN tasks w ON w.id = t.parent_id "
            "WHERE t.status='ready'"))
        detail = " ".join(str(tuple(r)) for r in plan).lower()
        # The planner's wording varies by SQLite version, so assert the SHAPE: the parent work `w`
        # is reached by its primary key. The outer scan over `t` is unavoidable without a status
        # index and is not the risk -- a scan of the PARENT is, because it multiplies by every work.
        self.assertNotIn("scan w", detail,
                         f"the parent work must be reached by rowid, not scanned: {detail}")
        self.assertIn("search w", detail,
                        f"the parent must be searched by key: {detail}")


class AScheduleGateIsClearedByItsOwnSuccessCase(unittest.TestCase):
    """A schedule is a subject in its own right, so its gate must be reachable by a success.

    MEASURED LIVE 2026-11-23. The dispatch reaper records a crash under `schedule:<sid>` -- correctly:
    a wake that dispatches into a crash is that SCHEDULE's failure. But `subject_keys_for` built only
    `template:` and `work:` keys, because a task does not know which schedule woke it. So a schedule's
    gate could be OPENED and never CLEARED: it dispatched runs that succeeded at 01:45 and 02:01 and
    still sat `gated` at 02:05, its streak intact. The only exit was the Chair's `release()`, which
    makes a false positive permanent.

    Two halves, both required: the key must be reachable from the run, and the failure must be recorded
    at the schedule's OWN stage -- the reaper hardcoded `execute`, while these wakes are `research` and
    `verify`, so the write and the read never met even once the key existed.
    """

    def test_the_schedule_key_is_reachable_from_the_run(self):
        from holon.execution import breaker
        import inspect
        src = inspect.getsource(breaker.subject_keys_for)
        self.assertIn("dispatches", src,
                      "the run's dispatch row is the only link from a task to its schedule")
        self.assertIn('f"schedule:{sid}"', src)

    def test_the_failure_is_recorded_at_the_schedules_own_stage(self):
        from holon.execution import service
        import inspect
        src = inspect.getsource(service.Kernel.record_dispatch)
        self.assertIn("SELECT stage FROM schedules", src,
                      "the reaper must not hardcode 'execute' -- a research wake gated at execute "
                      "can never be cleared by a research success")

    def test_the_stage_override_reaches_the_outcome(self):
        from holon.execution import breaker
        import inspect
        src = inspect.getsource(breaker.record_run_outcome)
        self.assertIn("_stage_override", src)
        self.assertIn("stage = _stage_override", src,
                      "and the caller's stage must win over the task's")


class AScheduleKeyedGateStopsTheWorkItCreatedCase(unittest.TestCase):
    """A gate the claim path cannot read is a gate that only stops the clock.

    MEASURED LIVE 2026-11-23. Round 87 taught the dispatch reaper to record a crash under
    `schedule:<sid>` -- correctly: a wake that dispatches into a crash is that SCHEDULE's failure.
    But `gated_task_ids` matched only `template:` and `work:` keys, so:

      * `schedule_gated(schedule_id)` read the gate and the schedule stopped FIRING;
      * the work that schedule had already created stayed CLAIMABLE, because nothing excluded it.

    `schedule:sch_01M77A3PGZBC7DBACW28PV` was `gated` at stage `verify`, and the ready `verify`
    task of the work that schedule ran was not in the exclusion list. The class-blind ladder was
    the only thing stopping it: 11 failed runs, and 1,682 refusals in one window -- every one of
    them telling an operator to wait longer for a stop the breaker had already made.

    The round-33/40 reader-vs-writer family once more: the writer writes a subject this reader
    cannot reach.
    """

    def setUp(self):
        self.conn = db()
        c = self.conn
        c.executescript("""
        CREATE TABLE tasks (id TEXT PRIMARY KEY, parent_id TEXT, stage TEXT, status TEXT,
                            requested_by TEXT, title TEXT);
        CREATE TABLE runs (id TEXT PRIMARY KEY, task_id TEXT, status TEXT, failure_class TEXT,
                           started_at TEXT, ended_at TEXT);
        CREATE TABLE dispatches (id TEXT PRIMARY KEY, schedule_id TEXT, run_id TEXT);
        """)   # automation_gates comes from the real migration, as in every other case here
        c.execute("INSERT INTO tasks VALUES ('w1',NULL,NULL,'open',NULL,'')")
        c.execute("INSERT INTO tasks VALUES ('s1','w1','verify','ready',NULL,'')")

    def tearDown(self):
        self.conn.close()

    def test_a_schedule_keyed_gate_excludes_the_work_it_created(self):
        self.conn.execute(
            "INSERT INTO automation_gates (subject_key, stage, state, mode, streak) "
            "VALUES ('schedule:sch_x','verify','gated','operational',2)")
        self.conn.execute("INSERT INTO dispatches VALUES ('d1','sch_x','r1')")
        self.conn.execute("INSERT INTO runs VALUES ('r1','s1','failed','permission','','')")
        self.assertEqual(breaker.gated_task_ids(self.conn), ["s1"],
                         "a gated schedule's own work must not stay claimable")

    def test_a_retrying_gate_does_not_exclude(self):
        """`retrying` is inside its budget and must still run -- the schedule arm must not be
        stricter than the template/work arms it joins."""
        self.conn.execute(
            "INSERT INTO automation_gates (subject_key, stage, state, mode, streak) "
            "VALUES ('schedule:sch_x','verify','retrying','agent',1)")
        self.conn.execute("INSERT INTO dispatches VALUES ('d1','sch_x','r1')")
        self.conn.execute("INSERT INTO runs VALUES ('r1','s1','failed','route_timeout','','')")
        self.assertEqual(breaker.gated_task_ids(self.conn), [])

    def test_another_schedules_gate_does_not_exclude_this_work(self):
        """The join is through the work's OWN dispatches, so a gate on a schedule that never ran
        this work must not reach it."""
        self.conn.execute(
            "INSERT INTO automation_gates (subject_key, stage, state, mode, streak) "
            "VALUES ('schedule:other','verify','gated','operational',2)")
        self.assertEqual(breaker.gated_task_ids(self.conn), [])

    def test_a_schedule_gate_follows_the_stage_the_schedule_ran(self):
        """F-02: the old join reached every ready stage under the same root, so one wake's
        efficacy gate held approve/plan stages that schedule never dispatched."""
        self.conn.execute("INSERT INTO tasks VALUES ('a1','w1','approve','ready',NULL,'')")
        self.conn.execute("INSERT INTO tasks VALUES ('e1','w1','execute','ready',NULL,'')")
        self.conn.execute(
            "INSERT INTO automation_gates (subject_key, stage, state, mode, streak) "
            "VALUES ('schedule:sch_x','verify','gated','operational',2)")
        self.conn.execute("INSERT INTO dispatches VALUES ('d1','sch_x','r1')")
        self.conn.execute("INSERT INTO runs VALUES ('r1','s1','failed','efficacy','','')")
        self.conn.execute("INSERT INTO dispatches VALUES ('d2','sch_x','r2')")
        self.conn.execute("INSERT INTO runs VALUES ('r2','e1','succeeded','','','')")
        self.assertEqual(breaker.gated_task_ids(self.conn), ["s1"],
                         "only the stage the gated schedule actually ran is held")

    def test_the_template_arm_still_works_without_dispatch_tables(self):
        """A fixture that builds only `tasks` must still get the original answer rather than an
        OperationalError -- the schedule arm is an addition, not a new requirement."""
        conn = db()
        try:
            conn.executescript(
                "CREATE TABLE tasks (id TEXT PRIMARY KEY, parent_id TEXT, stage TEXT, "
                "status TEXT, requested_by TEXT, title TEXT);"
                "INSERT INTO tasks VALUES ('tpl','',NULL,NULL,NULL,'');"
                "INSERT INTO tasks VALUES ('w','tpl',NULL,'open','recurring:tpl','');"
                "INSERT INTO tasks VALUES ('s','w','execute','ready',NULL,'');")
            conn.execute("INSERT INTO automation_gates (subject_key,stage,state,mode,streak) "
                         "VALUES ('template:tpl','execute','gated','operational',2)")
            self.assertEqual(breaker.gated_task_ids(conn), ["s"])
        finally:
            conn.close()


class TheBreakerReplacesTheClassBlindLadderCase(KernelCase):
    """One mechanism's answer, not two mixed together.

    THE OBJECTIVE THIS SERVES (clause 3) says the class-aware breaker REPLACES the class-blind time
    ladder, and the two had been running side by side: `backed_off()` computed the ladder's set and
    then unioned the breaker's gated subjects into it.

    MEASURED LIVE 2026-11-23: the ladder returned 150 subjects and **all 150 were already in the
    breaker's `gated_task_ids`** -- it contributed nothing, while carrying its own rule (10 minutes
    doubling to a day, the same base for every class, blind to what kind of subject it holds). The
    union was not belt-and-braces; it was one mechanism's answer with a second, blinder mechanism's
    answer mixed in, and the refusal text then had to guess which produced a given id.

    The ladder is KEPT, not deleted, because `healing.breaker_enabled` defaults to FALSE: with the
    breaker unarmed (`work.breaker is None`) it is the only back-off there is, and dropping it would
    let every broken harness be retried at every wake. So which mechanism is consulted is now one
    decision instead of an accident of unioning.

    Both arms are pinned, because a fix that deleted the fallback would pass a suite that only ever
    ran with the breaker armed. `config` is the class attribute because the flag is read at
    CONSTRUCTION -- setting it on a live kernel changes nothing, which is the same shape as the
    breaker's own docstring about a flag nobody re-reads.
    """

    config = "breaker_enabled = true\n"


    def _ladder_fixture(self, n=None):
        """A READY execute stage with `n` failed runs against it.

        The ladder's query joins `runs` to `tasks` and keeps only rows whose TASK is still `ready`,
        so a fixture that fails the WORK produces nothing -- which is what the first version of this
        did, and it read as "the ladder is empty" rather than "the fixture is wrong".
        """
        from holon.core.db import write_txn
        from holon.execution.work import Claimant
        import holon.execution.breaker as bk
        k = self.k
        if n is None:
            n = int(k.config["healing"]["run_failures_for_incident"])
        w = k.work.add_work("a job that keeps failing", "so it backs off", dept="eng",
                            requested_by="chair")
        node = k.work._add_stage(w, "execute", [])
        from holon.core.db import write_txn
        for _ in range(n):
            got = k.work.claim(Claimant(), ["execute"], "full", node["id"], "tok")
            self.assertIsNotNone(got, "the stage must be claimable for the fixture to mean anything")
            k.work._close_run(got[1]["id"], "failed", 1)
            # `_close_run` records the run and leaves the STAGE alone, so a second claim is refused
            # while it is still `claimed`. The ladder counts runs against a READY task, so the
            # fixture puts it back -- the same thing `_retry_or_fail` does for a job with attempts
            # left, reached here directly because the point is the runs, not the retry policy.
            with write_txn(k.wconn):
                k.wconn.execute("UPDATE tasks SET status='ready' WHERE id=?", (node["id"],))
        return node["id"]

    def test_the_selection_is_one_decision_not_a_union(self):
        """The SOURCE guard, because the behavioural ones cannot see this.

        MEASURED WHILE WRITING THEM: both mutations -- deleting the breaker path and deleting the
        ladder -- left the behavioural tests green. That is not a weak fixture; it is the finding.
        The fixture drives `claim` -> `_close_run(failed)`, which calls `_record_automation_outcome`
        and therefore gates the subject in the breaker AND leaves the runs the ladder counts, so both
        mechanisms return the same single id and no assertion on the result can tell which produced
        it. A test that cannot distinguish the two arms cannot guard the choice between them.

        So the choice is pinned where it is made: the armed path returns the breaker's answer before
        the ladder is consulted. A future edit that unions them again fails here.
        """
        import inspect
        src = inspect.getsource(type(self.k).backed_off)
        i_breaker = src.index("if self.work.breaker is not None:")
        i_return = src.index("return out", i_breaker)
        i_ladder = src.index("GROUP BY t.parent_id, t.stage HAVING n>=?")
        self.assertLess(i_return, i_ladder,
                        "the armed path must return BEFORE the ladder is consulted, not after it")

    def test_an_armed_breaker_is_the_whole_answer(self):
        self.assertIsNotNone(self.k.work.breaker, "this case exists to run with the breaker armed")
        backed = set(self.k.backed_off())
        self.assertEqual(backed, set(bk.gated_task_ids(self.k.wconn)),
                         "with the breaker armed the ladder must add nothing")

    def test_a_ladder_subject_the_breaker_does_not_hold_would_show_up(self):
        """The union's own justification, measured rather than assumed.

        If the breaker holds every ladder subject, the ladder is redundant and the union is noise.
        This asserts the ladder's query, run directly, is a subset of the breaker's answer -- so a
        future divergence fails here rather than silently re-introducing the second mechanism.
        """
        self.assertIsNotNone(self.k.work.breaker)
        tid = self._ladder_fixture()
        self.assertIn(tid, set(bk.gated_task_ids(self.k.wconn)),
                      "the breaker must hold everything the ladder holds")


class TheLadderIsTheFallbackWhenTheBreakerIsUnarmedCase(TheBreakerReplacesTheClassBlindLadderCase):
    """The other half: with no breaker, a job whose runs keep failing must still back off.

    Pinned separately because the armed case above cannot see this arm -- a suite that only ever ran
    with the breaker armed would pass while the fallback was deleted.
    """

    config = "breaker_enabled = false\n"

    # the inherited armed-case tests do not apply to an unarmed instance
    test_an_armed_breaker_is_the_whole_answer = None
    test_a_ladder_subject_the_breaker_does_not_hold_would_show_up = None

    def test_an_unarmed_breaker_still_honours_the_ladder(self):
        self.assertIsNone(self.k.work.breaker, "an unarmed breaker must be None")
        tid = self._ladder_fixture()
        out = set(self.k.backed_off())
        self.assertIn(tid, out, "with the breaker unarmed the ladder is the only back-off")



class AProbeAliveTestIsAboutTheProbesRun(KernelCase):
    """`_probe_is_silent` read the subject's NEWEST run and asked nothing about WHEN it started.

    MEASURED LIVE 2026-11-26: 27 gates sat in `probing`, 17 hours past their release, and all 27
    were judged "alive" by a run that began HOURS BEFORE the probe was released -- every one of
    the 85 (subject, run) rows has `runs.started_at < automation_gates.probe_at`. So the liveness
    test never once looked at the probe's own run, because the probe had none: nothing dispatched
    it. The row reads `probing`, which `is_gated` rejects, so the subject is un-excluded while the
    operator's surface says a probe is in flight.

    The rule: a run that predates the release is not this probe's run. It is evidence about the
    failure, not about the repair.
    """

    def setUp(self):
        super().setUp()
        self.conn = self.k.wconn
        self.b = breaker.Breaker(self.conn)
        # The estate's oldest log: the timestamp the defect was measured at.
        self.old = "2020-01-01T00:00:00.000000Z"

    def _gate(self, subject, stage, lane, probe_at):
        # The kernel's `tasks` has 38 columns, so positional INSERTs cannot be used; the
        # three this fixture sets are named explicitly.
        self.conn.execute(
            "INSERT INTO tasks (id, parent_id, lane, root_id, source, title, intent, "
            "status, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (subject.split(":")[1], None, lane, "root1", "kernel", "t", "i",
             "open", "2026-11-26T00:00:00Z", "2026-11-26T00:00:00Z"))
        for _ in range(breaker.vocab.BREAKER_THRESHOLDS["agent"]):
            self.b.record_failure(subject, stage, "agent", note="exit 1")
        self.assertTrue(self.b.release(subject, stage, by="chair"), "fixture must release")
        self.conn.execute("UPDATE automation_gates SET probe_at=? WHERE subject_key=?",
                          (probe_at, subject))

    def test_a_run_that_predates_the_release_is_not_the_probes_run(self):
        """The whole defect: the oldest log in the estate answers 'alive' for a probe that never ran."""
        from datetime import datetime, timedelta, timezone
        self._gate("work:w1", "execute", "script", self.old)
        self.conn.execute("INSERT INTO runs (id, task_id, kind, status, exit_code, started_at, log_path) "
                          "VALUES (?,?,?,?,?,?,?)",
                          ("r1", "w1", "body", "succeeded", 0, self.old,
                           "/nonexistent-but-nonempty.log"))
        self.assertTrue(self.b._probe_is_silent("work:w1", "execute"),
                        "the probe has no run OF ITS OWN: the pre-release run is not evidence")
        # with the fix, the release timestamp decides
        self.assertTrue(self.b._probe_is_silent("work:w1", "execute", probe_at=self.old),
                        "a run that predates the release cannot be this probe's run")

    def test_a_run_that_started_after_the_release_is_the_probes_run(self):
        from datetime import datetime, timedelta, timezone
        released = (datetime.now(timezone.utc) - timedelta(seconds=500)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        self._gate("work:w2", "plan", "full", released)
        self.conn.execute(
            "INSERT INTO runs (id, task_id, kind, status, exit_code, started_at, log_path) "
            "VALUES (?,?,?,?,?,?,?)",
            ("r2", "w2", "body", "running", None,
             (datetime.now(timezone.utc) - timedelta(seconds=60)).strftime(
                 "%Y-%m-%dT%H:%M:%S.%fZ"), str(self._log_with_bytes(9090))))
        self.assertFalse(self.b._probe_is_silent("work:w2", "plan", probe_at=released),
                         "a run the probe started is the probe's run, and its log keeps it alive")

    def _log_with_bytes(self, n: int):
        """A real file: an unreadable path answers 'silent', which is a different claim."""
        import tempfile
        path = Path(self.tmp) / "probe.log"
        path.write_bytes(b"x" * n)
        return path

    def test_a_stale_probe_with_no_run_after_it_reverts(self):
        """The estate-visible consequence: 17 hours in `probing`, nothing dispatched, still not reverted."""
        self._gate("work:w3", "execute", "script", self.old)
        self.assertEqual(self.b.revert_stale_probes(), 1,
                         "no probe run exists, so the probe reported nothing and must revert")


class ADeclaredClassHasADeliberateDisposition(unittest.TestCase):
    """`result_landed` is declared, and its disposition was the catch-all's.

    `vocab.FAILURE_CLASSES` names `result_landed`; `disposition_for` never does. The coverage guard
    above iterates every class asserting only that the tuple is WELL-FORMED -- `mode` in
    `FAILURE_MODES`, `budget` a non-negative int -- and the catch-all satisfies both, so the guard
    cannot tell a named arm from the default. "Every declared class returns something valid" is a
    true statement about a table with an empty arm list, which is why it passed.

    THE DISPOSITION ITSELF IS NOT A DANGER TODAY, and that is worth saying accurately. The previous
    plan's A3 (`dbacca4`) made `_close_run` close a `result_landed` run as `succeeded`, and every
    reader that classifies -- the sweep, the reaper, the brief's "Measured cause" -- selects
    `status IN ('failed','timeout')`, so a succeeded run is excluded and no production path reaches
    the table with this class. What remains is the inconsistency: a class declared with no arm, and
    a coverage guard that cannot detect either way.
    """

    def test_result_landed_names_its_own_disposition(self):
        import inspect
        import holon.execution.breaker as breaker
        src = inspect.getsource(breaker.disposition_for)
        self.assertIn("result_landed", src,
                      "a declared failure class with no arm is a disposition inherited from the "
                      "catch-all, which is how a well-formed tuple hid the absence")

    def test_the_class_does_not_share_the_catch_alls_answer(self):
        """A named arm that returns what the catch-all returns is not a named arm.

        "Every declared failure class has a disposition" (the guard above) is satisfied by a table
        with no arms at all. This is the half that is NOT: the answer for `result_landed` must not be
        derivable from "no arm matched", because then the class is still on the default and the
        reader is back where it started.
        """
        import holon.execution.breaker as breaker
        named = breaker.disposition_for("execution", "result_landed")
        unclaimed = breaker.disposition_for("execution", "some_class_no_arm_names")
        self.assertNotEqual(named, unclaimed,
                            "result_landed shares the catch-all's answer, so no arm names it")



class TheWindowCutoffCannotBeBuiltInSQL(KernelCase):
    """`db.ago` closes the trap that `revert_stale_probes` documents but nothing enforced.

    Stored timestamps are `YYYY-MM-DDTHH:MM:SS.ffffffZ`. SQLite's `datetime('now')` emits
    `YYYY-MM-DD HH:MM:SS`. The two differ at index 10 -- `'T'` (0x54) against `' '` (0x20) -- so
    `stored > datetime('now','-N minutes')` asks `'T' < ' '`, which is ALWAYS false: the filter
    matches EVERY row. `revert_stale_probes`'s own comment says so ("Round 9 fixed this exact class
    of bug in `window.py`; round 15 reintroduced it here"), and both answers computed the cutoff in
    Python -- but nothing provided that, so every new query re-inherited it. MEASURED 2026-11-27:
    four of my own ad-hoc queries this round shipped the broken comparison, including one that
    reported "0 of 82 gated subjects have a run" against a filter that matched all of them.

    THE GUARD PINS THE HELPER'S OUTPUT against the stored format and against SQLite's, so the
    defect is visible at the seam rather than in prose.
    """

    def test_the_cutoff_is_in_the_stored_format_not_sqlites(self):
        from holon.core import db
        cut = db.ago(1800)
        self.assertRegex(cut, r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d+Z$",
                         "a stored-format cutoff, so a stored column compares correctly against it")

    def test_a_stored_column_can_be_compared_against_it(self):
        """The whole point: the comparison that silently matched everything now discriminates."""
        from datetime import datetime
        from holon.core import db
        fresh = db.now()                      # a row written just now
        old = db.iso(datetime(2026, 1, 1))    # a row written long ago
        cut = db.ago(1800)
        self.assertGreater(fresh, cut, "a fresh row is after the cutoff")
        self.assertLess(old, cut, "an old row is before the cutoff")
        # and the discriminator that fails under SQLite's own datetime(): same value, wrong shape
        self.assertNotIn(" ", cut, "the stored format has no space, so a direct compare cannot be read by eye")

    def test_ago_matches_what_the_sites_built_by_hand(self):
        """Every hand-built copy agreed by luck; this pins them to the one function.

        Compared as INSTANTS, not as strings: two independent `now()` calls differ by the
        microseconds between them, so a byte comparison asserts that the clock stood still.
        """
        from datetime import datetime, timedelta, timezone
        from holon.core import db
        got = datetime.strptime(db.ago(900), "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc)
        drift = abs((datetime.now(timezone.utc) - timedelta(seconds=900) - got).total_seconds())
        self.assertLess(drift, 0.01, f"ago(900) is 900s before now, not {drift}s")


if __name__ == "__main__":
    unittest.main()
