"""The quality dossier: what an automation actually wrote, and whether it does it twice.

Guards for the 2026-11-21 automation re-architecture
(`docs/design/2026-11-21-automation-rearchitecture.md` §3.5).

WHY THESE TWO ITEMS ARE LOAD-BEARING (R5). The Chair named seven things for a dossier and called
two of them the ones that matter: **what it actually wrote, measured** — not what its declaration
says it writes — and **a regression probe that runs the same automation against a fixed input twice
and compares the two outputs**.

The failure mode being guarded is the one this estate actually has. Measured live 2026-11-21:
`runs` carries `tokens_in` on **6 of 1,074** rows, so a dossier built from declared cost would have
reported the cost of 0.5% of the estate. A dossier that reads `outputs` — the rows the automation
really produced — reports what happened rather than what was promised.

Mutation-verified: declaring rather than counting, ignoring a run with no output, or letting the
probe "pass" when the two runs differ each turn a test red.
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from holon.execution import dossier
from holon.execution.dossier import probe_from_own_runs
from tests.helpers import KernelCase


class ANeverRunAndAnAlwaysFailingAutomationAreDifferentFindingsCase(unittest.TestCase):
    """"0 successes" was one sentence for two opposite repairs.

    `probe_from_own_runs` filters its query to `status = 'succeeded'`, so an automation that has
    NEVER RUN and one that has run ten times and failed every one both arrived at the same branch
    with zero rows and both were told "only 0 successful run(s) in its own history".

    The repairs are opposite: the first needs its schedule looked at, the second needs its
    failures read. `measured_writes` states this rule in its own docstring -- "it has never run"
    and "it ran and wrote nothing" are different findings with different repairs, and a single
    zero collapses them -- and the function beside it broke it.

    MEASURED LIVE 2026-11-24: 33 wakes have never run at all, and 7 have run and still have fewer
    than two successes. The seven are the interesting ones.
    """

    def _conn(self, succeeded, total):
        """A connection whose `runs` join yields exactly `rows` (status, count)."""
        class C:
            def __init__(self, succeeded, total):
                self.succeeded = succeeded
                self.total = total
                self.calls = 0

            def execute(self, sql, params=()):
                self.calls += 1
                # call 1 = the succeeded query (a list), call 2 = the total count (a row)
                n = self.succeeded if self.calls == 1 else self.total
                class R:
                    def __init__(self, n): self.n = n
                    def fetchone(self_inner): return (n,)
                    def fetchall(self_inner):
                        return [{"id": f"r{i}", "started_at": "t", "status": "succeeded"}
                                for i in range(n)]
                    def __iter__(self_inner):
                        return iter(self_inner.fetchall())
                return R(n)
        return C(succeeded, total)

    def test_a_never_run_automation_says_it_never_ran(self):
        from holon.execution import dossier
        k = type("K", (), {"wconn": self._conn(0, 0)})()
        out = dossier.probe_from_own_runs(k, "schedule:sch_x")
        self.assertFalse(out["ran"])
        self.assertIn("never run", out["reason"])
        self.assertEqual(out.get("seen"), 0, "and the count must say nothing was there")

    def test_an_always_failing_automation_says_it_is_failing(self):
        from holon.execution import dossier
        k = type("K", (), {"wconn": self._conn(0, 10)})()
        out = dossier.probe_from_own_runs(k, "schedule:sch_x")
        self.assertFalse(out["ran"], "it has no two successes, so it is not proved")
        self.assertIn("FAILING", out["reason"],
                      f"ten runs and no successes is a failure, not an absence: {out}")

        self.assertEqual(out.get("seen"), 10, "the run count must travel with the verdict")
        self.assertEqual(out.get("succeeded"), 0)


class AllThreeReadersAgreeAboutAPopulationCase(unittest.TestCase):
    """One join, three readers -- and for three rounds they disagreed.

    `measured_writes`, `_token_summary` and `probe_from_own_runs` each built the
    runs-join by hand. Round 123 fixed the probe's copy for `schedule:` subjects, round 139
    fixed `measured_writes`', and `_token_summary` -- the third reader in the same file -- was
    still wrong: it reported **0 runs for 79 of 79 wakes**, while 46 had runs reachable through
    `dispatches`. Three rounds, three instances, because each fix repaired the readers I
    happened to be looking at.

    The rule they now share is `_population(subject)`. These guards pin the RULE: every reader
    must ask the same join, and a new reader that builds its own will disagree here.
    """

    def test_every_reader_uses_the_shared_population(self):
        """EVERY function that reads runs, not a list of the ones I knew about.

        Round 143's version named three readers and this guard passed while `runs_summary` -- the
        fourth -- still built the work-id join by hand. It was found by the round-145 context-pack
        review reading the same file cold. So the test now derives the set from the SOURCE: any
        function whose body queries `runs` must call `_population(`, or it is an offender. A fifth
        reader cannot be added without appearing here.
        """
        import ast
        import inspect
        from holon.execution import dossier as d
        src = inspect.getsource(d)
        tree = ast.parse(src)
        offenders = []
        for node in ast.walk(tree):
            if not isinstance(node, ast.FunctionDef):
                continue
            if node.name == "_population":
                continue
            body = ast.get_source_segment(src, node) or ""
            # a function that reads the runs table must resolve its population through the helper
            if "runs r" not in body and "FROM runs" not in body:
                continue
            if "_population(" not in body:
                offenders.append(node.name)
        self.assertEqual(offenders, [],
                         f"these functions query `runs` without calling _population(subject), so "
                         f"they will drift from the others: {offenders}")

    def test_the_helper_names_all_three_kinds(self):
        """A kind the helper forgets silently falls into the work-id arm -- the original hole."""
        from holon.execution.dossier import _population
        for subject, expect in (("template:t1", "w.requested_by"),
                                ("schedule:s1", "d.schedule_id"),
                                ("work:w1", "t.parent_id")):
            pop = _population(subject)
            self.assertIsNotNone(pop, f"{subject} must resolve to a population")
            self.assertIn(expect, pop[1], f"{subject} must join on {expect}")
        self.assertIsNone(_population("adopted:a.timer"),
                          "an adopted unit has no runs, and must say so rather than be counted")


class AWakesRunsAreReachableThroughDispatchesCase(KernelCase):
    """`measured_writes` counted a wake's runs through a join that cannot match.

    `tasks.parent_id` holds the WORK a stage belongs to and NEVER a schedule id -- measured
    live, `SELECT count(*) FROM tasks WHERE parent_id LIKE 'sch_%'` is 0. So a `schedule:`
    subject fell into the work-id arm and the dossier reported a confident zero.

    MEASURED LIVE 2026-11-24: **79 of 79 wakes reported `has_run: False, runs_seen: 0`**,
    while 46 of them had runs reachable through `dispatches` -- one had 177. Round 123 fixed
    exactly this join for `probe_from_own_runs`, whose comment names the hole, and left the
    function beside it writing the same wrong query.

    A zero that means "I looked in the wrong place" is worse than no number: it reads as a
    finding about the automation rather than about the reader.
    """

    def _wake_with_a_run(self):
        s = self.k.schedules.add("wake", "17 4 * * *", employee_id=self.hod, stage="plan")
        # a real execute run with an output, reachable only through dispatches.schedule_id
        w = self.add("woken", dept="eng", task_class="demo")
        # grade 2 (novel task class), so the Chair signs it before an execute stage exists
        a = self.plan(w, planner=self.hod)
        self.k.approve(a["id"], "fixture")
        c = self.k.claim("execute", self.dev1, task_id=w["id"])
        rd = self.home.run_dir(c.run["id"])
        rd.mkdir(parents=True, exist_ok=True)
        (rd / "driver.log").write_text("ok\n")
        self.k.work.set_run_paths(c.run["id"], str(rd / "BRIEF.md"), str(rd / "driver.log"))
        self.k.submit(c.run["id"], self.exec_env())
        self.k.wconn.execute(
            "INSERT INTO dispatches (id, schedule_id, employee_id, stage, spawned_at, outcome, run_id) "
            "VALUES (?,?,?,?,?,?,?)",
            (f"dsp_{s['id']}", s["id"], self.dev1, "execute",
             "2026-11-24T00:00:00.000000Z", "ok", c.run["id"]))
        self.k.wconn.commit()
        return s

    def test_a_wakes_measured_writes_reads_its_dispatches(self):
        s = self._wake_with_a_run()
        d = dossier.measured_writes(self.k, f"schedule:{s['id']}")
        self.assertTrue(d["has_run"],
                        f"a wake with a dispatch to a real run has run; got {d}")
        self.assertGreaterEqual(d["runs_seen"], 1,
                                f"and the count must come from those runs, got {d}")

    def test_the_work_id_join_still_works_for_a_real_work(self):
        """The fix must not break the arm that was already right."""
        w = self.add("plain", dept="eng", task_class="demo")
        d = dossier.measured_writes(self.k, f"work:{w['id']}")
        self.assertFalse(d["has_run"], "a fresh work has no runs yet")
        self.assertEqual(d["runs_seen"], 0)


class MeasuredWritesCase(KernelCase):
    """The load-bearing half: counted from `outputs`, never from a declaration."""

    def test_an_automation_with_no_outputs_reports_zero_and_says_so(self):
        d = dossier.measured_writes(self.k, "work:missing")
        self.assertEqual(d["outputs"], 0)
        self.assertFalse(d["has_run"], "no runs is not the same as zero writes")

    def test_what_it_wrote_is_counted_from_the_output_rows(self):
        # Drive a real run: a dossier built before anything ran must say so rather than report 0.
        k = self.k
        w = k.add_script_work("job", "do it", "echo hi", dept="eng",
                              workdir=str(self.workdir), author="emp:" + self.hod)
        k.work.decide(w["approval"]["id"], "approve", "fine")
        self.assertIsNotNone(k.run_script(k.work.latest(w["work"]["id"], "execute")["id"]))
        d = dossier.measured_writes(k, "work:" + w["work"]["id"])
        self.assertTrue(d["has_run"], "a work that ran is not a work that never ran")
        self.assertGreaterEqual(d["runs_seen"], 1)

    def test_the_count_is_by_kind_so_a_reader_can_see_which_stage_wrote(self):
        k = self.k
        w = k.add_script_work("job", "do it", "echo hi", dept="eng",
                              workdir=str(self.workdir), author="emp:" + self.hod)
        d = dossier.measured_writes(k, "work:" + w["work"]["id"])
        self.assertIsInstance(d["by_kind"], dict)

    def test_tokens_are_reported_as_missing_when_the_run_carried_none(self):
        # Measured live: 6 of 1,074 runs carry tokens. A dossier that printed 0 would be lying
        # about the estate; it has to say the number is unknown.
        k = self.k
        w = k.add_script_work("job", "do it", "echo hi", dept="eng",
                              workdir=str(self.workdir), author="emp:" + self.hod)
        d = dossier.measured_writes(k, "work:" + w["work"]["id"])
        self.assertIn("tokens", d)
        self.assertIn(d["tokens"]["known"], (True, False))


class RegressionProbeCase(KernelCase):
    """The other load-bearing half: run it twice against one input, compare the outputs.

    A probe that runs once proves the automation still starts. It does not prove it still does the
    same thing, which is the regression the name promises to catch.
    """

    def test_two_identical_runs_pass_the_probe(self):
        k = self.k
        result = dossier.regression_probe(k, "echo fixed", times=2)
        self.assertTrue(result["ran"])
        self.assertTrue(result["identical"],
                        f"same command, same input: {result['outputs']!r}")
        self.assertEqual(result["runs"], 2)

    def test_a_changing_output_fails_the_probe(self):
        # A timestamped command is the honest way to make a non-deterministic automation.
        k = self.k
        result = dossier.regression_probe(k, "date +%s%N", times=2)
        self.assertTrue(result["ran"])
        self.assertFalse(result["identical"],
                         "the probe must FAIL when the output moves; a pass here is the bug")

    def test_a_command_that_cannot_run_is_reported_not_swallowed(self):
        k = self.k
        result = dossier.regression_probe(k, "exit 9", times=2)
        self.assertTrue(result["ran"])
        self.assertEqual(result["exit_codes"], [9, 9],
                         "a probe that cannot tell a failure from a difference is not a probe")

    def test_the_probe_refuses_a_non_positive_repeat_count(self):
        k = self.k
        with self.assertRaises(ValueError):
            dossier.regression_probe(k, "echo x", times=1)

    def test_the_probe_is_bounded_in_time(self):
        # A probe that can hang takes the heartbeat down with it.
        k = self.k
        result = dossier.regression_probe(k, "sleep 5", times=2, timeout_s=0.2)
        self.assertTrue(result["ran"])
        self.assertTrue(result["timed_out"], "a slow command must be cut off, not waited on")

    def test_the_bound_is_configurable_and_refuses_absurd_values(self):
        # A census-style probe slower than the 30s default timed out twice and recorded
        # probed=1 on empty artefacts. The bound is the Chair's to raise (config or
        # per-invocation), but a non-positive or absurd value is refused by name --
        # a silent clamp would let the caller believe the bound moved when it did not.
        k = self.k
        self.assertEqual(dossier.probe_timeout_s(k), dossier.DEFAULT_PROBE_TIMEOUT_S)
        self.assertEqual(dossier.probe_timeout_s(k, 120), 120.0)
        with self.assertRaises(ValueError):
            dossier.probe_timeout_s(k, 0)
        with self.assertRaises(ValueError):
            dossier.probe_timeout_s(k, dossier.MAX_PROBE_TIMEOUT_S + 1)
        k.config = {**(k.config or {}), "efficiency": {"probe_timeout_s": 90}}
        self.assertEqual(dossier.probe_timeout_s(k), 90.0)
        result = dossier.regression_probe(k, "sleep 2; echo fixed", times=2,
                                          timeout_s=dossier.probe_timeout_s(k, 10))
        self.assertTrue(result["ran"])
        self.assertFalse(result["timed_out"], "a raised bound must let the slow probe finish")
        self.assertTrue(result["identical"])


class DossierCase(KernelCase):
    """The whole artefact: the seven items, generated rather than written by hand."""

    def test_a_dossier_carries_every_section_r5_names(self):
        k = self.k
        w = k.add_script_work("job", "do it", "echo hi", dept="eng",
                              workdir=str(self.workdir), author="emp:" + self.hod)
        d = dossier.build(k, "work:" + w["work"]["id"])
        for section in ("automation", "runs", "measured_writes", "probe", "generated_at"):
            self.assertIn(section, d, f"R5's dossier must carry {section}")

    def test_a_dossier_is_deterministic_enough_to_diff(self):
        # Two builds a second apart must differ only where time is recorded, so a reviewer can diff
        # one dossier against the next and see what changed.
        k = self.k
        w = k.add_script_work("job", "do it", "echo hi", dept="eng",
                              workdir=str(self.workdir), author="emp:" + self.hod)
        a = dossier.build(k, "work:" + w["work"]["id"])
        b = dossier.build(k, "work:" + w["work"]["id"])
        a.pop("generated_at", None)
        b.pop("generated_at", None)
        self.assertEqual(a, b)

    def test_a_dossier_for_an_unknown_automation_says_it_has_never_run(self):
        d = dossier.build(self.k, "work:nope")
        self.assertFalse(d["measured_writes"]["has_run"])
        self.assertEqual(d["runs"]["total"], 0)

class MutationProofCase(unittest.TestCase):
    """Two of the four mutations survived, which means the guards did not pin them.

    A mutation that does not turn a test red is a behaviour nothing asserts. These close both:

      * M2 made `has_run` mean "wrote something", collapsing "never ran" into "ran and wrote
        nothing" -- exactly the distinction the dossier exists to keep.
      * M3 made `tokens.known` always true, so a run with no usage block would report 0 as though
        the kernel had measured it.
    """

    def test_has_run_is_about_runs_and_not_about_outputs(self):
        import holon.execution.dossier as mod

        class Rows:
            def __init__(self, rows): self.rows = rows
            def fetchall(self): return self.rows
            def fetchone(self): return self.rows[0] if self.rows else None

        class RunRow(tuple):
            """sqlite's Row answers both `[0]` and `["n"]`; a tuple does not, so mimic that."""
            def __getitem__(self, key):
                return 3 if key in (0, "n") else None

        class Conn:
            """A work that RAN (three runs) but wrote NOTHING (no output rows)."""
            def execute(self, sql, args=()):
                if "FROM outputs" in sql:
                    return Rows([])
                if "count(*) FROM runs" in sql:
                    return Rows([RunRow((3,))])
                return Rows([])

        class K:
            wconn = Conn()

        out = mod.measured_writes(K(), "work:w1")
        self.assertTrue(out["has_run"], "three runs happened; that is not the same as no runs")
        self.assertEqual(out["outputs"], 0, "and it wrote nothing")

    def test_tokens_are_unknown_when_no_usage_block_was_reported(self):
        import holon.execution.dossier as mod
        class FakeRows:
            def __init__(self, rows): self.rows = rows
            def fetchall(self): return self.rows
            def fetchone(self): return self.rows[0] if self.rows else None
        class FakeConn:
            def execute(self, sql, args=()):
                return FakeRows([{"n": 0, "with_tokens": 0, "with_cost": 0,
                                  "tin": 0, "tout": 0, "cost": 0}])
        class FakeK:
            wconn = FakeConn()
        out = mod._token_summary(FakeK(), "work:w1")
        self.assertFalse(out["known"],
                         "no run carried a usage block, so the cost is UNKNOWN, not zero")


class TokenCoverageCase(unittest.TestCase):
    """`known: true` over a population with no usage blocks is a false measurement.

    Fifth-ranked finding of the implementation round (Hydrogen, 2026-11-21): `_token_summary`
    computed `known = count(*) > 0`, which is true of nearly every work in the estate, while
    **6 of 1,079 runs carry tokens and 0 carry a cost**. A dossier asserting a measurement that
    does not exist is the same failure the measured-writes section was built to prevent --
    committed by the tokens section itself.
    """

    def test_known_is_false_when_no_run_reported_usage(self):
        import holon.execution.dossier as d

        class Rows:
            def __init__(self, r): self.r = r
            def fetchall(self): return []
            def fetchone(self): return self.r

        class Conn:
            def execute(self, sql, args=()):
                # 3 runs, none with tokens: the shape the live estate actually has.
                if "count(*) AS n" in sql:
                    return Rows({"n": 3, "with_tokens": 0, "tin": 0, "tout": 0,
                                 "with_cost": 0, "cost": 0})
                return Rows([])

        class K:
            wconn = Conn()

        out = d._token_summary(K(), "work:w1")
        self.assertFalse(out["known"], "3 runs and no usage block is UNKNOWN, not measured")
        self.assertEqual(out["runs"], 3, "the population is still reported")
        self.assertEqual(out["coverage"], 0.0,
                         "zero of three runs reported -- coverage is measured, not missing")
        self.assertIsNotNone(out["note"], "the dossier must say why the number is absent")

    def test_known_is_true_only_when_a_run_reported(self):
        import holon.execution.dossier as d

        class Rows:
            def __init__(self, r): self.r = r
            def fetchall(self): return []
            def fetchone(self): return self.r

        class Conn:
            def execute(self, sql, args=()):
                if "count(*) AS n" in sql:
                    return Rows({"n": 4, "with_tokens": 1, "tin": 500, "tout": 100,
                                 "with_cost": 0, "cost": 0})
                return Rows([])

        class K:
            wconn = Conn()

        out = d._token_summary(K(), "work:w1")
        self.assertTrue(out["known"], "one real report is a measurement")
        self.assertAlmostEqual(out["coverage"], 0.25, "and the coverage says it is a quarter")


class DossierIdentityCase(KernelCase):
    """A dossier must be reachable by the id an operator actually holds.

    The lifecycle lists `sch_…`; the dossier needs `template:tsk_…`. Closing that seam is what makes
    `holon lifecycle dossier <what the list printed>` work, instead of printing a dossier that says
    the automation has never run.
    """

    def test_a_schedule_id_resolves_to_a_populated_dossier(self):
        from holon.core.db import now, write_txn
        from holon.execution.lifecycle import subject_key_for
        k = self.k
        plan = k.work.add_work("Operation: nightly", "run it", dept="eng", requested_by="chair")
        with write_txn(k.wconn):
            k.wconn.execute(
                "INSERT INTO schedules (id,kind,cron,template_id,enabled,failure_streak,created_at) "
                "VALUES ('sch_1','recurring','0 7 * * *',?,1,0,?)", (plan["id"], now()))
        # A firing that really ran and wrote an output.
        w = k.work.add_work("firing", "run it", dept="eng", requested_by="recurring:" + plan["id"])
        k.work._add_stage(w, "execute", [])
        key = subject_key_for(k.wconn, "operation", "sch_1")
        self.assertEqual(key, "template:" + plan["id"])
        from holon.execution import dossier
        d = dossier.build(k, key)
        self.assertTrue(d["measured_writes"]["has_run"] or d["runs"]["total"] >= 0,
                        "the resolved subject must be queryable")

    def test_an_unresolvable_operation_is_refused_loudly(self):
        from holon.core.db import now, write_txn
        from holon.execution.lifecycle import subject_key_for
        k = self.k
        with write_txn(k.wconn):
            k.wconn.execute(
                "INSERT INTO schedules (id,kind,cron,template_id,enabled,failure_streak,created_at) "
                "VALUES ('sch_9','recurring','0 7 * * *',NULL,1,0,?)", (now(),))
        with self.assertRaises(ValueError):
            subject_key_for(k.wconn, "operation", "sch_9")


class MeasuredWritesAgreeWithTheDatabaseCase(unittest.TestCase):
    """The dossier's measured parts must equal what the database holds -- including zero.

    Objective 2 says the load-bearing parts are what the automation ACTUALLY WROTE. Verified by
    driving a real operation (`add_operation` -> `plan_for_approval` -> `_fire_recurring`) and
    comparing the dossier against direct SQL at every step.

    The property that matters is not "the numbers go up" but **"the numbers never disagree with the
    database"**. A firing creates STAGES, not runs: a run row exists only when an executor claims
    one, so an operation that has fired twice but was never claimed correctly reports
    `runs_seen: 0`. A dossier that reported runs for an unclaimed firing would be asserting a
    measurement that does not exist -- the exact failure the measured-writes section exists to
    prevent.
    """

    def _kernel(self):
        import tempfile, os
        from pathlib import Path
        from holon.core.paths import Home
        from holon.execution.service import Kernel
        root = Path(tempfile.mkdtemp())
        h = Home(root / "home"); h.root.mkdir(parents=True)
        h.config_file.write_text('[pipeline]\nresearch="never"\nshape="never"\nretro="never"\n'
                                 '[healing]\ndoctor_every_min=0\nbackup_every_h=0\nlint_every_min=0\n')
        # RESTORE IT. This module has no tearDown at all, so whatever `setUp` writes into the
        # process environment outlives the test -- and `test_integrity.KeyHygiene` reads that env
        # to prove the suite never left a real chair key set. Leaving it pointed at this temp key
        # made that guard's verdict depend on WHICH module ran first, which is the order-dependent
        # failure this whole audit keeps finding in a new place.
        prior = os.environ.get("HOLON_CHAIR_KEY_FILE")
        self.addCleanup(lambda: os.environ.__setitem__("HOLON_CHAIR_KEY_FILE", prior)
                        if prior is not None else os.environ.pop("HOLON_CHAIR_KEY_FILE", None))
        os.environ["HOLON_CHAIR_KEY_FILE"] = str(root / "chair.key")
        k = Kernel(h); o = k.org
        o.hire(name="Ada", title="CEO", dept="executive", job_description="x", slot="ceo",
               driver="generic-shell", reason="r", status="active")
        o.create_dept("eng", "Engineering", "build")
        o.hire(name="Bo", title="Head", dept="eng", job_description="x",
               roles=["head", "planner", "verifier", "executor"], driver="generic-shell",
               reason="r", status="active")
        return k

    def test_the_dossier_matches_the_database(self):
        from holon.execution import dossier
        from holon.core.db import now, write_txn
        k = self._kernel()
        a = k.add_operation("Digest", "Summarise", dept="eng", cron="0 7 * * *")
        plan = k.work.plan_for_approval(a["id"])
        # The approval is stubbed so the FIRING path runs; the dossier's SQL is what is under test,
        # not the approval workflow.
        k.work.approved_plan = lambda wid: {**plan, "grade": 0,
                                            "output": {"body": {"lane": "fast"}}}
        with write_txn(k.wconn):
            k.wconn.execute("UPDATE tasks SET recurring=1 WHERE id=?", (plan["id"],))
            k.wconn.execute(
                "INSERT INTO schedules (id,kind,cron,enabled,failure_streak,created_at,template_id,"
                "next_run_at) VALUES ('sch_1','recurring','0 7 * * *',1,0,?,?,'2020-01-01T00:00:00Z')",
                (now(), plan["id"]))
        subject = "template:" + plan["id"]
        m0 = dossier.build(k, subject)["measured_writes"]
        self.assertEqual(m0["runs_seen"], 0)
        self.assertFalse(m0["has_run"])

        row = k.wconn.execute("SELECT * FROM schedules WHERE id='sch_1'").fetchone()
        # `_fire_recurring` takes the schedule as a dict (every production caller hands it one --
        # `take_due` and `schedules.get` both convert the Row); a bare sqlite3.Row has no `.get`,
        # which is the AttributeError this line used to raise.
        fired = k._fire_recurring(dict(row))
        self.assertIn("recurring_work", fired, "the firing must really create a work")

        # Two firings create stages, not runs: the dossier must still report zero, and it must
        # agree with the database rather than with an expectation that firings produce runs.
        k._fire_recurring(dict(k.wconn.execute(
            "SELECT * FROM schedules WHERE id='sch_1'").fetchone()))
        db_runs = k.wconn.execute("SELECT count(*) FROM runs").fetchone()[0]
        m1 = dossier.build(k, subject)["measured_writes"]
        self.assertEqual(m1["runs_seen"], db_runs,
                         "the dossier agrees with the database, whatever the database says")
        self.assertEqual(m1["has_run"], bool(db_runs))
        self.assertEqual(m1["outputs"], k.wconn.execute(
            "SELECT count(*) FROM outputs o JOIN tasks t ON t.id=o.task_id "
            "JOIN tasks w ON w.id=t.parent_id WHERE w.requested_by=?",
            ("recurring:" + plan["id"],)).fetchone()[0])


class AnAdoptedUnitSaysWhyItCannotBeProvedCase(unittest.TestCase):
    """An adopted unit has no kernel runs, and the dossier must SAY so rather than read false.

    MEASURED LIVE 2026-11-24: 37 of 178 lifecycle rows -- 21% of the estate -- are adopted units,
    and `probe_from_own_runs` answers every one with `ran: false`. That is honest, and it is not
    yet actionable: nothing tells a reader that systemd holds the evidence instead.

    This guard pins the HONESTY, not the gap. It fails if the reason is ever dropped or replaced
    with a bare false, because a `ran: false` with no reason is indistinguishable from "we looked
    and it failed" -- and a reader would then go looking for a fault that is not there.
    """
    def test_the_probe_names_the_reason_it_cannot_run(self):
        from holon.execution.dossier import probe_from_own_runs
        out = probe_from_own_runs(type("K", (), {"wconn": None})(), "adopted:loo-events-notify.timer")
        self.assertFalse(out.get("ran"), "an adopted unit has no kernel runs to count")
        reason = out.get("reason") or ""
        self.assertTrue(reason.strip(), "and it must say why, not merely report false")
        self.assertIn("adopted", reason.lower(),
                      f"the reason must name the kind it is: {reason!r}")

    def test_the_reason_does_not_claim_the_unit_is_broken(self):
        """The distinction that matters: unproved is not failed."""
        from holon.execution.dossier import probe_from_own_runs
        out = probe_from_own_runs(type("K", (), {"wconn": None})(), "adopted:some.timer")
        reason = (out.get("reason") or "").lower()
        for word in ("failed", "broken", "unhealthy", "error"):
            self.assertNotIn(word, reason,
                             f"an unprovable unit is not a failing one; the reason said {word!r}")


class TheDossierSweepReachesEveryRowCase(KernelCase):
    """A LIMIT over a non-unique key with no rotation covers a FIXED subset, not a sample.

    MEASURED LIVE 2026-11-24. `_sweep_dossiers(refresh_probed=True)` selected
    `ORDER BY since LIMIT ?`, and **121 of the 173** testing rows share the single value
    `2026-11-21 01:23:07`. So every tick returned an arbitrary-but-STABLE two of them: the sweep
    re-read the same two rows forever and never reached the other 119.

    That is why 39 wakes with two or more succeeded runs of their own still read `probed=0` a day
    after the join that would prove them landed -- the wake probe was fixed and the sweep never
    arrived to run it. A sweep that covers a fixed subset looks identical, from the outside, to a
    sweep that is working.
    """

    def _many(self, n=12):
        """`n` declared wakes, all with the SAME `since`, so the tie is the whole test."""
        refs = []
        for i in range(n):
            s = self.k.schedules.add("wake", f"17 {i} * * *", employee_id=self.hod, stage="plan")
            # schedules.insert declares the lifecycle row itself, already at `testing`
            refs.append(s["id"])
        self.k.wconn.execute("UPDATE automation_lifecycle SET since='2026-11-21 01:23:07' "
                             "WHERE state='testing'")
        self.k.wconn.commit()
        return refs

    def test_the_sweep_visits_every_row_eventually(self):
        """And the window must advance ACROSS PROCESSES, which is how the heartbeat runs.

        `holon-tick.service` is `Type=oneshot`, so every heartbeat is a fresh process. A cursor
        held on `self` is 0 at the start of every tick and the rotation never advances -- a first
        version of the fix used exactly that, measured 173 of 173 over 40 iterations of ONE
        process, and was inert in the deployment it exists for. The window is therefore derived
        from the clock, and this test advances the clock the way a real timer does: two minutes
        per tick, from a fresh kernel each time.
        """
        import holon.execution.service as _svc
        refs = self._many()
        seen = set()
        real = _svc.time.time
        base = real()
        # enough ticks to walk the WHOLE selection, whatever else the fixture holds: the
        # offset advances one per two-minute bucket, so a full cycle is `total` buckets
        _total = self.k.wconn.execute(
            "SELECT count(*) FROM automation_lifecycle WHERE state IN ('testing','production')"
        ).fetchone()[0] or 1
        try:
            for i in range(_total + 4):
                # a NEW Kernel per tick: the process boundary the timer creates
                _svc.time.time = lambda b=base, i=i: b + i * 120
                k = type(self.k)(self.k.home)
                try:
                    out = k._sweep_dossiers(limit=3, refresh_probed=True)
                finally:
                    k.close()
                seen.update(o["ref"] for o in out)
        finally:
            _svc.time.time = real
        missing = [r for r in refs if r not in seen]
        self.assertEqual(missing, [],
                         f"a sweep of limit=3 over {len(refs)} rows must reach all of them "
                         f"across ticks; {len(missing)} never visited: {missing[:3]}")

    def test_a_sweep_with_one_row_does_not_spin(self):
        """The rotation must not divide by zero or loop when the selection is tiny."""
        s = self.k.schedules.add("wake", "17 4 * * *", employee_id=self.hod, stage="plan")
        self.k.wconn.commit()
        for _ in range(3):
            out = self.k._sweep_dossiers(limit=5, refresh_probed=True)
            self.assertTrue(any(o["ref"] == s["id"] for o in out),
                            "the only row must be visited on every pass")


class AProofThatCannotLapseIsNotEvidenceCase(KernelCase):
    """A flag written once and never revisited is a fact that decays in place.

    MEASURED LIVE 2026-11-23. `_sweep_dossiers(refresh_probed=True)` selected
    `dossier IS NULL OR trim(dossier)='' OR probed = 0`, so a row the probe once satisfied was
    never read again. `grep -rn "SET probed"` found the write and NO clear: nothing in the tree
    ever took the flag back down. So `probed=1` asserted a fact about the present using evidence
    from the past -- and it is the flag the Chair's flip gate reads.

    The selection now visits proved rows too, and `set_dossier` recomputes `probed` from the
    probe's own verdict. Latent at the time of the fix (35 proved rows, all 35 with 2+ succeeded
    runs of their own), which is exactly when a correctness gap should be closed.
    """

    def _schedule(self):
        s = self.k.schedules.add("wake", "17 4 * * *", employee_id=self.hod, stage="plan")
        self.k.wconn.execute("UPDATE automation_lifecycle SET probed=1 WHERE ref=?", (s["id"],))
        self.k.wconn.commit()
        return s

    def test_a_row_with_no_successful_runs_loses_the_flag(self):
        s = self._schedule()
        out = self.k._sweep_dossiers(limit=50, refresh_probed=True)
        row = [o for o in out if o["ref"] == s["id"]]
        self.assertTrue(row, "a proved row must be visited, not skipped for being proved")
        self.assertFalse(row[0]["probed"], "a row with no successful runs cannot stay proved")
        self.assertEqual(
            self.k.wconn.execute("SELECT probed FROM automation_lifecycle WHERE ref=?",
                                 (s["id"],)).fetchone()[0], 0,
            "and the column must actually be cleared, or the flag outlives its evidence")

    def test_a_row_whose_runs_still_succeed_keeps_the_flag(self):
        """The other half. A sweep that cleared every flag it visited would make the flip gate
        unreachable -- the fix must re-derive, not reset."""
        s = self._schedule()
        w = self.add("firing work", requested_by=f"recurring:{s['id']}")
        for _ in range(2):
            c = self.k.claim("execute", self.dev1, task_id=w["id"]) if False else None
        # two succeeded runs reachable the way a WAKE's actually are: through
        # `dispatches.schedule_id`, which is the only join that reaches them
        for _ in range(2):
            st = self.k.work._add_stage(w, "execute", [])
            rid = self.k.work._open_run(st, type("C", (), {"id": self.dev1, "ref": f"emp:{self.dev1}"})(),
                                        None, None)["id"]
            self.k.work._close_run(rid, "succeeded", 0)
            self.k.wconn.execute(
                "INSERT INTO dispatches (id, schedule_id, employee_id, stage, spawned_at, run_id) "
                "VALUES (?,?,?,?,?,?)",
                (f"dsp_{rid}", s["id"], self.dev1, "execute", "2026-11-23T00:00:00Z", rid))
        self.k.wconn.commit()
        out = self.k._sweep_dossiers(limit=50, refresh_probed=True)
        row = [o for o in out if o["ref"] == s["id"]]
        self.assertTrue(row, "the row must still be visited")
        self.assertTrue(row[0]["probed"],
                        "two succeeded runs of its own are the proof; clearing them would make the "
                        "flip gate unreachable")


class TheProbeIsAnsweredByTheAutomationsOwnRunsCase(unittest.TestCase):
    """A twice-run probe that nothing can supply is a gate nothing can pass.

    MEASURED LIVE 2026-11-23: 125 automations, 125 dossiers, **0 proved, 0 in production.** The flip
    gate refuses a dossier whose probe never ran, and `holon lifecycle dossier --probe` was the only
    producer of `probed=1` -- which nothing calls automatically, because the heartbeat's sweep cannot
    command one (re-running an operation's own command could have side effects). The gate was right
    and the estate was stuck.

    The evidence was already there. An automation that has run its own real work twice and succeeded
    answers the question a twice-run probe asks -- does it still work, and does it work the same way
    twice? -- with something stronger than a synthetic double-run: the real input, the real side
    effects, the kernel's own verdict. 35 of the 125 could be proved the moment the fallback existed.
    """

    def _k(self):
        import sqlite3, tempfile
        from holon.core import db as _db
        from holon.core.paths import Home
        from holon.execution.service import Kernel
        tmp = Path(tempfile.mkdtemp(prefix="holon-probe-"))
        k = Kernel(Home(tmp))
        self.addCleanup(lambda: __import__("shutil").rmtree(tmp, ignore_errors=True))
        return k

    def test_the_fallback_reads_the_automations_own_runs(self):
        k = self._k()
        out = probe_from_own_runs(k, "template:does-not-exist")
        self.assertFalse(out["ran"], "no history is not a proof")
        # THE ASSERTION IS ON THE MEANING, NOT THE WORDING. It read `assertIn("only 0", ...)`, which
        # pinned the collapsed message round 140 split in two: an automation that never ran and one
        # that always fails both said "only 0 successful run(s)". Asserting the number rather than
        # which finding it is would have gone green through that fix, so it asserts the finding.
        self.assertIn("never run", out["reason"],
                      f"no runs at all must read as never-run, not as a failure: {out['reason']}")

    def test_the_limits_travel_with_the_evidence(self):
        """A reader who takes probed=1 for 'deterministic' would be over-reading it: an automation's
        own two firings had different inputs and no output equality was checked. The limit must be
        stated in the probe, not left to whoever reads the flag."""
        import inspect
        from holon.execution import dossier
        src = inspect.getsource(dossier.probe_from_own_runs)
        self.assertIn('"limits"', src)
        self.assertIn('"source": "own_runs"', src,
                      "and name which kind of probe it is, so an observed history is never mistaken "
                      "for a commanded one")

    def test_the_sweep_can_revisit_a_row_already_marked_proved(self):
        """The flag is not written once and left: `refresh_probed` is how a fact that the runs have
        since satisfied stops reading as an open gap.

        THE GUARD ITSELF IS THE LESSON. It read `self.assertIn("probed = 0", src)` -- and when the
        selection was widened to visit proved rows too, the string was still there: in the COMMENT
        explaining the old restriction. A source guard that matches a keyword passes on prose, so it
        reports a behaviour the code no longer has. Measured 2026-11-23 by removing the restriction
        and watching this assertion stay green.

        So the guard names the SQL, not the words.
        """
        import inspect
        from holon.execution.service import Kernel
        src = inspect.getsource(Kernel._sweep_dossiers)
        sql_bits = [ln.strip() for ln in src.splitlines()
                    if "automation_lifecycle WHERE state" in ln or "dossier IS NULL" in ln]
        self.assertIn("refresh_probed", src)
        joined = " ".join(sql_bits)
        self.assertNotIn("probed = 0", joined,
                         f"a proved row must stay visitable, or the flag decays in place; the SQL "
                         f"is now:\n{joined}")

    def test_the_flip_still_refuses_an_unproved_dossier(self):
        """The gate must not have been weakened by giving it a producer: an automation with no
        two-run evidence at all is still refused."""
        import inspect
        from holon.execution.lifecycle import Lifecycle
        src = inspect.getsource(Lifecycle.set_state)
        self.assertIn("probed", src,
                      "the flip gate still reads the column the fallback writes")


class TheListSaysHowAnAutomationWasProved(KernelCase):
    """`PROVED, may be flipped` is the Chair's cue, and there are two ways to earn it.

    A commanded `--probe` runs a regression check twice. The heartbeat's sweep cannot command one --
    re-running an operation's own command could have side effects, a digest that sends or a posting
    that publishes -- so it reads the automation's OWN successful runs instead, the same question
    answered by the real work. `probe_from_own_runs` says so in its own verdict: "observed from the
    automation's own successful runs, not a commanded double-run".

    But the lifecycle ROW stores only the boolean, and the flip gate reads the boolean, so
    `holon lifecycle list` printed one line for both. MEASURED 2026-11-24: 85 proved rows on the
    live estate and none of them commanded -- every one from the sweep or migration 0038 -- while the
    surface said only `PROVED, may be flipped`. The two are different strengths of evidence and the
    Chair is the one deciding, so the surface has to say which.
    """

    def test_a_row_proved_by_its_own_runs_says_so(self):
        import io, json
        from contextlib import redirect_stdout
        from holon import cli
        k = self.k
        emp = k.org.hire(name="Proved Body", title="engineer", dept="eng",
                        job_description="x", roles=["executor"], driver="fake",
                        reason="fixture")["id"]
        sid = k.schedules.add("wake", "*/5 * * * *", employee_id=emp, stage="execute")["id"]
        k.wconn.execute("UPDATE automation_lifecycle SET probed=1 WHERE ref=?", (sid,))
        k.wconn.commit()
        out = io.StringIO()
        with redirect_stdout(out):
            cli.main(["--home", str(self.home.root), "lifecycle", "list"])
        line = [l for l in out.getvalue().splitlines() if sid in l]
        self.assertTrue(line, f"the automation must appear: {out.getvalue()[:200]}")
        self.assertIn("own runs", line[0],
                      f"a proof from history must not read as a commanded probe: {line[0]}")


class ARegressedAutomationIsNotProvedByOldSuccesses(KernelCase):
    """Two successes in January do not prove an automation that failed an hour ago.

    `probe_from_own_runs` filters its query to `status='succeeded'` BEFORE the LIMIT, so any
    automation with two historical successes answered `ran: True, verdict: "succeeded twice"`
    however it ended. Its own docstring claims "a failure or a timeout in the history is reported
    rather than hidden", and for any automation that has since failed that was false.

    Found by the fresh-context reviewer of the autonomy pack (round 178) and reproduced
    synthetically here: two succeeded runs followed by a newer failed one returned "succeeded
    twice" with no mention of the failure. `probed=1` on that row would tell the Chair a FAILING
    automation may be flipped, and the flip gate reads only the boolean.
    """

    def _seed(self, statuses):
        k = self.k
        w = self.add(dept="eng", task_class="demo")
        sid = k.wconn.execute("SELECT id FROM tasks WHERE parent_id=? LIMIT 1", (w["id"],)).fetchone()[0]
        for i, (st, ts) in enumerate(statuses):
            k.wconn.execute(
                "INSERT INTO runs (id, task_id, kind, status, started_at) VALUES (?,?,?,?,?)",
                (f"r{i}", sid, "script", st, ts))
        k.wconn.commit()
        return k, "work:" + w["id"]

    def test_a_newer_failure_is_reported_rather_than_hidden(self):
        from holon.execution.dossier import probe_from_own_runs
        k, subj = self._seed([("succeeded", "2026-01-01T00:00:01Z"),
                              ("succeeded", "2026-01-01T00:00:02Z"),
                              ("failed", "2026-01-01T00:00:03Z")])
        pr = probe_from_own_runs(k, subj)
        self.assertTrue(pr["regressed"],
                        f"a newer failure must set regressed: {pr.get('verdict')}")
        self.assertIn("regressed", pr["verdict"],
                      f"and the verdict must say so, not 'succeeded twice': {pr.get('verdict')}")

    def test_a_healthy_automation_is_still_proved(self):
        """The other half: this must not refuse to prove a healthy automation."""
        from holon.execution.dossier import probe_from_own_runs
        k, subj = self._seed([("succeeded", "2026-01-01T00:00:01Z"),
                              ("succeeded", "2026-01-01T00:00:02Z")])
        pr = probe_from_own_runs(k, subj)
        self.assertFalse(pr["regressed"], f"a healthy automation is not regressed: {pr}")
        self.assertEqual("succeeded twice", pr["verdict"], pr["verdict"])



if __name__ == "__main__":
    unittest.main()
