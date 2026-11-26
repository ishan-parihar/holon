"""The balance reading: four measures of the two drives, and a report that gates nothing.

The specification is docs/design/2026-11-18-the-two-drives-in-tandem.md §4.1 (remediation #2).
Three properties are load-bearing, and each has its own class below:

1. **It measures.** Every measure names the source it read, and a source that does not exist
   reports `state="unmeasured"` with a reason -- never a zero. A fabricated 0 is the one outcome
   that makes the whole reading worse than nothing, because it is indistinguishable from health.
2. **It does not gate.** No incident, no exit code, no lint. That is enforced structurally: the
   module writes nothing, `triggers()` names no balance loop, `holon status` still exits 0 under
   the heaviest repair load the test can build, and the same call changes neither database.
3. **It is contained.** One broken source degrades its own measure and leaves the other three
   readable, and a raise inside the whole reading never reaches the surface that prints it.
"""

from __future__ import annotations

import ast
import io
import json
import re
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path

from holon.core import vocab
from holon.execution import service
from holon.execution.service import now, write_txn
from holon.integrity import balance

from tests.helpers import KernelCase

REPO = Path(__file__).resolve().parents[1]
BALANCE_SRC = REPO / "holon" / "integrity" / "balance.py"


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _guard(k, work_id: str, name: str, check: str) -> None:
    """Put a registered guard in place the way `Kernel._register_guard` does.

    A test that needs a guard without a full incident → fix → verify run writes the row directly,
    through the kernel's own write transaction on its own connection.
    """
    with write_txn(k.wconn):
        k.wconn.execute("INSERT OR REPLACE INTO guards VALUES (?,?,?,?,?)",
                        (work_id, name, check, 60, now()))


class TheVocabularyOwnsTheNames(unittest.TestCase):
    """Law 5: the measure names and the two states are enumerations, so they live in vocab.py.

    A reading that restates "measured" in its own module is a second definition of a set that the
    surface, the tests and the docstring all have to agree about.
    """

    def test_the_four_measures_are_named_in_vocab(self):
        self.assertEqual(vocab.BALANCE_MEASURES,
                         ("repair_load", "integrity_debt", "exploration_rate", "exploration_debt"))

    def test_every_measure_belongs_to_one_of_the_two_drives(self):
        self.assertEqual(set(vocab.BALANCE_DRIVE_OF), set(vocab.BALANCE_MEASURES))
        self.assertEqual(set(vocab.BALANCE_DRIVE_OF.values()), set(vocab.BALANCE_DRIVES))
        self.assertEqual(vocab.BALANCE_DRIVES, ("integrity", "evolution"))

    def test_a_measure_is_either_measured_or_unmeasured(self):
        self.assertEqual(vocab.MEASURE_STATES, ("measured", "unmeasured"))

    def test_the_module_does_not_restate_a_measure_name_as_a_literal(self):
        tree = ast.parse(BALANCE_SRC.read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) \
                    and node.value in vocab.BALANCE_MEASURES:
                self.fail(f"balance.py restates the measure {node.value!r} at line {node.lineno}: "
                          "the name belongs to vocab.py")


class TheFourMeasuresAreReadable(KernelCase):
    def reading(self, **kw):
        return balance.reading(self.k, **kw)

    def test_the_reading_names_exactly_the_four_measures(self):
        out = self.reading()
        self.assertEqual(tuple(out["measures"]), vocab.BALANCE_MEASURES)
        for name, m in out["measures"].items():
            self.assertEqual(m["drive"], vocab.BALANCE_DRIVE_OF[name])
            self.assertIn(m["state"], vocab.MEASURE_STATES)
            self.assertTrue(m["basis"], f"{name} does not say what its value is")
            if m["state"] == "unmeasured":
                self.assertIsNone(m["value"], f"{name} is unmeasured but carries a value")
                self.assertTrue(m["reason"], f"{name} is unmeasured and says nothing about why")
            else:
                self.assertIn("value", m, f"{name} is measured but carries no value field")
                self.assertIsNotNone(m["value"], f"{name} is measured and carries no number")

    def test_the_reading_names_its_window(self):
        out = self.reading(days=7)
        self.assertEqual(out["days"], 7)
        self.assertTrue(out["since"])

    def test_the_window_is_a_parameter_not_a_new_config_key(self):
        """No new config key: the window is a parameter with metrics()'s own default."""
        self.assertNotIn("balance", service.DEFAULT_CONFIG)
        self.assertEqual(self.reading()["days"], 30)
        self.assertEqual(self.reading(days=1)["days"], 1)


class RepairLoadIsReal(KernelCase):
    def parts(self):
        return balance.reading(self.k)["measures"]["repair_load"]["parts"]

    def test_open_incidents_are_counted_once_per_incident(self):
        before = self.parts()["open_incidents"]["value"]
        self.k.work.add_work("Incident: the widget broke", "find out why", source="kernel",
                             task_class="incident", requested_by="kernel")
        m = balance.reading(self.k)["measures"]["repair_load"]
        self.assertEqual(m["parts"]["open_incidents"]["value"], before + 1)
        self.assertEqual(m["value"], m["parts"]["open_incidents"]["value"],
                         "the headline is the queue of repair the integrity drive owes")

    def test_a_closed_incident_stops_counting(self):
        w = self.k.work.add_work("Incident: the widget broke", "find out why", source="kernel",
                                 task_class="incident", requested_by="kernel")
        self.k.work._set(w["id"], "done", "fixed")
        self.assertEqual(self.parts()["open_incidents"]["value"], 0)

    def test_rework_and_backlog_age_are_the_numbers_metrics_already_reports(self):
        self.add(title="Write hello")
        m = self.k.metrics(days=30)
        parts = self.parts()
        self.assertEqual(parts["rework_rate"]["value"], m["rework_rate"]["value"])
        self.assertEqual(parts["rework_rate"]["n"], m["rework_rate"]["n"])
        self.assertEqual(parts["backlog_age_h"]["value"], m["backlog"]["oldest_age_h"])
        self.assertEqual(parts["backlog_age_h"]["n"], m["backlog"]["ready_stages"])

    def test_a_dead_guard_is_reported_and_a_live_one_is_not(self):
        """A guard whose [checks.class] is gone is the one failing state the data can prove.

        A guard's last RUN is stored nowhere (0012 has no status column), so a live failure count
        would be invented. What is knowable is `guards_dead`, and this says so by name.
        """
        w = self.k.work.add_work("Incident: guarded thing", "fix it", source="kernel",
                                 task_class="incident", requested_by="kernel")
        other = self.k.work.add_work("Incident: another guarded thing", "fix it too", source="kernel",
                                     task_class="incident", requested_by="kernel")
        self.k.config["checks"]["class"] = {"smoke.healthy": {"commands": ["true"]}}
        _guard(self.k, w["id"], "live-guard", "smoke.healthy")
        _guard(self.k, other["id"], "dead-guard", "checks.class.nope")
        parts = self.parts()
        self.assertEqual(parts["guards_registered"]["value"], 2)
        self.assertEqual(parts["guards_dead"]["value"], 1)

    def test_invariant_breaches_are_the_open_incidents_the_invariant_loop_mints(self):
        self.k.work.add_work("Incident: invariant 9f2a1c violated", "restore it", source="kernel",
                             task_class="incident", requested_by="kernel")
        self.k.work.add_work("Incident: something else", "unrelated", source="kernel",
                             task_class="incident", requested_by="kernel")
        self.assertEqual(self.parts()["invariant_breaches"]["value"], 1)


class IntegrityDebtIsHonestAboutWhatIsMissing(KernelCase):
    def parts(self):
        return balance.reading(self.k)["measures"]["integrity_debt"]["parts"]

    def test_a_class_with_no_manifest_is_unmeasured_not_zero(self):
        for name in ("artifact_classes_without_expiry", "capabilities_without_fitness"):
            self.assertIsNone(self.parts()[name]["value"],
                              f"{name} reported a number for a source that does not exist")
            self.assertTrue(self.parts()[name]["reason"], f"{name} is null and does not say why")

    def test_an_off_switch_is_not_a_clean_corpse(self):
        """`[memory] review_days = 0` means nothing sets `review_by`.

        Reporting 0 there would say "the corpus is clean" when the truth is "the window is off" --
        exactly the substitution this whole mechanism exists to refuse.
        """
        self.assertEqual(int(self.k.config["memory"]["review_days"]), 0)
        part = self.parts()["items_past_review"]
        self.assertEqual(part["state"], "unmeasured")
        self.assertIsNone(part["value"])
        self.assertIn("review_days", part["reason"])

    def test_a_populated_window_is_measured_and_counts(self):
        self.k.memory.add_item("dept:eng", "fact", "the widget is single-threaded", "test",
                               review_by=_iso(datetime.now(timezone.utc) - timedelta(days=1)))
        self.k.memory.review_window_days = 30
        part = self.parts()["items_past_review"]
        self.assertEqual(part["state"], "measured")
        self.assertEqual(part["value"], 1)

    def test_a_populated_window_with_nothing_due_is_a_real_zero(self):
        self.k.memory.add_item("dept:eng", "fact", "the widget is single-threaded", "test",
                               review_by=_iso(datetime.now(timezone.utc) + timedelta(days=30)))
        self.k.memory.review_window_days = 30
        part = self.parts()["items_past_review"]
        self.assertEqual(part["state"], "measured")
        self.assertEqual(part["value"], 0)

    def test_unverified_results_are_measured_even_on_an_empty_instance(self):
        part = self.parts()["unverified_results"]
        self.assertEqual(part["state"], "measured")
        self.assertIsInstance(part["value"], int)

    def test_the_debt_value_is_a_lower_bound_and_names_what_it_could_not_count(self):
        m = balance.reading(self.k)["measures"]["integrity_debt"]
        self.assertEqual(m["unmeasured"],
                         sorted(k for k, p in m["parts"].items() if p["state"] == "unmeasured"))
        self.assertEqual(m["state"], "measured", "one readable part is enough for a lower bound")


class ExplorationRateIsReal(KernelCase):
    def parts(self):
        return balance.reading(self.k)["measures"]["exploration_rate"]["parts"]

    def test_a_variation_in_the_ledger_is_a_variation_opened(self):
        """2026-11-18 §4.4: the Differentia records variations AS variations.

        This used to count `task_class='playbook-refinement'` works, because that was the only loop
        that varied anything. The count is now of experiments, which is a different number -- and a
        reader who wants the old shape can still count the works.
        """
        from holon.execution import variation

        before = self.parts()["variations_opened"]["value"]
        variation.record(self.k, {"key": "balance:k1", "source": "proposal", "subject": "dept:eng",
                                  "dept_id": self.k.org.dept("eng")["id"], "statement": "a thing"})
        variation.open_trial(self.k, "balance:k1", dimension="check", surface="a lint pack")
        self.assertEqual(self.parts()["variations_opened"]["value"], before + 1)

    def test_an_items_first_surfacing_is_the_novelty_rate(self):
        item = self.k.memory.add_item("dept:eng", "fact", "a brand new fact nobody read", "test")
        before = self.parts()["novel_items_surfaced"]["value"]
        self.k.memory.mark_used([item["id"]], run_id="run_test")
        self.assertEqual(self.parts()["novel_items_surfaced"]["value"], before + 1)

    def test_an_experiment_is_countable_now_that_the_ledger_exists(self):
        """The reason this part used to carry said no variation ledger exists. 0034 is that ledger,
        so the part is measured -- and an empty ledger reads 0 because nothing was opened, not
        because nothing can be counted.

        The part is `variations_opened` now. It was `experiments_opened` until 2026-11-18, when a
        SECOND row was found over the same function and the measure was found to be adding both --
        so one variation read as two. The row this test names is the one that survived."""
        part = self.parts()["variations_opened"]
        self.assertEqual(part["state"], "measured")
        self.assertEqual(0, part["value"])

    def test_a_promotion_with_no_cohort_is_no_sample_not_a_zero(self):
        self.k.memory.add_item("org", "lesson", "check the lease before dispatch",
                               "promoted:mem:a,mem:b", confidence="high")
        part = self.parts()["promotions_survived_1m"]
        self.assertEqual(part["n"], 0, "nothing was promoted a month ago")
        self.assertIsNone(part["value"], "a survival rate with no cohort is no sample")


class ExplorationDebtIsReal(KernelCase):
    def test_repeated_manual_work_is_the_repeat_count_metrics_already_reports(self):
        for _ in range(4):
            self.k.work.add_work("Refactor the widget", "again", dept="eng", task_class="widget")
        m = balance.reading(self.k)["measures"]["exploration_debt"]
        self.assertEqual(m["value"], self.k.metrics(days=30)["repeat_count"]["value"])
        self.assertEqual(m["parts"]["repeat_count"]["task_class"],
                         self.k.metrics(days=30)["repeat_count"]["task_class"])

    def test_a_stated_shortfall_with_no_experiment_against_it_is_counted(self):
        """2026-11-18 §4.4: the join the old reason said did not exist.

        `shortfalls` (stated, deduped) LEFT JOIN `differentia` (tried) is two tables the kernel now
        has, so this part is measured. The direction of the old error was toward MORE exploration
        debt, so a reader comparing the two readings knows which way the number moved.
        """
        from holon.execution import variation

        part = balance.reading(self.k)["measures"]["exploration_debt"]["parts"][
            "shortfalls_without_experiment"]
        self.assertEqual(part["state"], "measured")
        before = part["value"]
        variation.record(self.k, {"key": "balance:k2", "source": "proposal", "subject": "dept:eng",
                                  "dept_id": self.k.org.dept("eng")["id"], "statement": "a thing"})
        after = balance.reading(self.k)["measures"]["exploration_debt"]["parts"][
            "shortfalls_without_experiment"]
        self.assertEqual(after["value"], before + 1)
        variation.open_trial(self.k, "balance:k2", dimension="check", surface="a lint pack")
        settled = balance.reading(self.k)["measures"]["exploration_debt"]["parts"][
            "shortfalls_without_experiment"]
        self.assertEqual(settled["value"], before,
                         "a shortfall with a variation against it is no longer exploration debt")

    def test_proposals_surfaced_are_counted_because_they_are_the_shortfall_stream(self):
        part = balance.reading(self.k)["measures"]["exploration_debt"]["parts"]["proposals_surfaced"]
        self.assertEqual(part["state"], "measured")
        self.assertIsInstance(part["value"], int)


class TheSplitStatesItsRuleAndItsFloors(KernelCase):
    def test_the_split_names_both_floors_and_does_not_invent_them(self):
        split = balance.reading(self.k)["split"]
        # the repair floor is [context] recall_floor_chars against budget_chars -- the reservation
        # context.py computes as `other_allowance`
        self.assertEqual(split["floors"]["repair"]["recall_floor_chars"],
                         int(self.k.config["context"]["recall_floor_chars"]))
        self.assertEqual(split["floors"]["repair"]["budget_chars"],
                         int(self.k.config["context"]["budget_chars"]))
        # the exploration floor is [memory] novelty_slots, the group _steering_portfolio reserves
        self.assertEqual(split["floors"]["exploration"]["novelty_slots"],
                         int(self.k.config["memory"]["novelty_slots"]))
        self.assertGreater(split["floors"]["exploration"]["novelty_slots"], 0,
                           "the exploration floor stays non-zero: that is the ruling")

    def test_the_split_refuses_to_pretend_when_neither_debt_has_a_number(self):
        split = balance.reading(self.k)["split"]
        self.assertIsNone(split["repair_share"])
        self.assertIsNone(split["toward"])
        self.assertTrue(split["reason"])

    def test_the_split_points_at_the_bigger_debt(self):
        for _ in range(4):
            self.k.work.add_work("Refactor the widget", "again", dept="eng", task_class="widget")
        split = balance.reading(self.k)["split"]
        self.assertEqual(split["toward"], "exploration")
        self.assertLess(split["repair_share"], 0.5)

    def test_the_docstring_states_the_rule_the_four_measures_imply(self):
        doc = (balance.__doc__ or "").lower()
        self.assertIn("shift", doc)
        self.assertIn("floor", doc)
        self.assertIn("report", doc)
        self.assertIn("never as a zero", doc)


class NothingActsOnTheReading(KernelCase):
    """The no-gate property, structurally and behaviourally."""

    def test_the_reading_changes_neither_database(self):
        w, m = self.k.wconn.total_changes, self.k.mconn.total_changes
        balance.reading(self.k)
        self.assertEqual((w, m), (self.k.wconn.total_changes, self.k.mconn.total_changes),
                         "the reading wrote to a database it does not own (law 3)")

    def test_the_reading_opens_no_incident_and_files_no_work(self):
        before = self.k.work.counts()["work"]
        balance.reading(self.k)
        self.assertEqual(before, self.k.work.counts()["work"])

    def test_triggers_names_no_balance_loop(self):
        src = (REPO / "holon" / "execution" / "service.py").read_text()
        tree = ast.parse(src)
        fn = next(n for n in ast.walk(tree)
                  if isinstance(n, ast.FunctionDef) and n.name == "triggers")
        body = ast.get_source_segment(src, fn)
        self.assertNotIn("balance", body,
                         "triggers() acts on the reading -- the report became a gate")

    def test_the_module_writes_no_sql_and_calls_no_mutator(self):
        tree = ast.parse(BALANCE_SRC.read_text())
        writes = re.compile(r"\b(INSERT\s+INTO|UPDATE\s+\w+\s+SET|DELETE\s+FROM|DROP\s+TABLE"
                            r"|ALTER\s+TABLE|CREATE\s+TABLE|CREATE\s+INDEX)\b", re.I)
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                self.assertIsNone(writes.search(node.value),
                                  f"balance.py carries a write statement at line {node.lineno}")
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                self.assertNotIn(node.func.attr,
                                 ("add_work", "_incident", "_set", "_event", "add_item", "retire",
                                  "add_items", "mark_used", "link"),
                                 f"balance.py calls the mutator {node.func.attr} at line {node.lineno}")

    def test_status_still_exits_zero_under_a_heavy_repair_load(self):
        from holon import cli
        for i in range(9):
            self.k.work.add_work(f"Incident: breakage {i}", "look", source="kernel",
                                 task_class="incident", requested_by="kernel")
        out = io.StringIO()
        with redirect_stdout(out):
            code = cli.main(["--home", str(self.k.home.root), "status"])
        self.assertEqual(code, 0, "the reading must not be able to change an exit code")
        text = out.getvalue()
        self.assertIn("drives:", text)
        self.assertIn("repair load", text)
        self.assertIn("exploration debt", text)

    def test_status_prints_a_measure_that_could_not_be_read_as_unmeasured(self):
        from holon import cli
        out = io.StringIO()
        with redirect_stdout(out):
            cli.main(["--home", str(self.k.home.root), "status"])
        text = out.getvalue()
        self.assertIn("integrity debt", text)
        self.assertIn("unmeasured", text)

    def test_status_survives_a_reading_that_raises(self):
        from holon import cli
        original = balance.reading
        balance.reading = lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("a source went away"))
        try:
            out = io.StringIO()
            with redirect_stdout(out):
                code = cli.main(["--home", str(self.k.home.root), "status"])
        finally:
            balance.reading = original
        self.assertEqual(code, 0, "a broken reading must not fail the surface that prints it")
        self.assertIn("unreadable", out.getvalue())

    def test_one_broken_source_degrades_its_own_measure_only(self):
        original = self.k.metrics
        self.k.metrics = lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("metrics is down"))
        try:
            out = balance.reading(self.k)
        finally:
            self.k.metrics = original
        self.assertEqual(out["measures"]["repair_load"]["parts"]["rework_rate"]["state"], "unmeasured")
        self.assertEqual(out["measures"]["exploration_debt"]["parts"]["repeat_count"]["state"], "unmeasured")
        self.assertEqual(out["measures"]["repair_load"]["parts"]["open_incidents"]["state"], "measured")

    def test_a_json_caller_gets_the_same_four_measures(self):
        from holon import cli
        out = io.StringIO()
        with redirect_stdout(out):
            cli.main(["--home", str(self.k.home.root), "--json", "status"])
        payload = json.loads(out.getvalue())
        self.assertEqual(tuple(payload["balance"]["measures"]), vocab.BALANCE_MEASURES)

class TheExplorationRateCountsEachVariationOnce(unittest.TestCase):
    """Audit finding 1: the reading's exploration rate counted every variation twice.

    `variations_opened` and `experiments_opened` were two part names over ONE function,
    `_variations_opened`, and the measure added both. Built a ledger with exactly one variation and
    read the measure: **value 2**. Every other number in the reading was a count of one thing under
    two names, which is the worst kind of wrong -- it looks like a healthy rate and is double it.

    The two names existed because the part used to count a different thing (playbook-refinement
    works) and was re-pointed at the ledger when 0034 landed. The old name stayed as a second row.
    """

    def setUp(self):
        from tests.helpers import KernelCase

        self.case = KernelCase()
        self.case.setUp()
        self.k = self.case.k

    def tearDown(self):
        self.case.tearDown()

    def _one_variation(self):
        """A variation the ledger records, via the real writers."""
        from holon.execution import variation

        work = self.k.work.add_work("an experiment", "try one thing", dept=None,
                                    source="kernel", requested_by="kernel",
                                    task_class="experiment", expand=False)
        self.k.work._add_stage(work, "execute", [])
        variation.record(self.k, {"key": "a stated shortfall", "source": "metric_breach",
                                  "statement": "the deploy step is manual"})
        t = variation.open_trial(self.k, "a stated shortfall", dimension="automation",
                                 surface="one command", work_id=work["id"])
        return t["id"]

    def test_one_variation_in_the_ledger_reads_as_one(self):
        from holon.integrity import balance

        self._one_variation()
        reading = balance.reading(self.k)
        parts = reading["measures"]["exploration_rate"]["parts"]
        self.assertEqual(1, parts["variations_opened"]["value"])
        self.assertEqual(reading["measures"]["exploration_rate"]["value"], 1,
                         "one variation in the ledger must read as one, not two")

    def test_the_exploration_rate_has_no_second_row_over_the_same_source(self):
        from holon.integrity import balance

        reading = balance.reading(self.k)
        parts = reading["measures"]["exploration_rate"]["parts"]
        self.assertNotIn("experiments_opened", parts,
                         "two part names over one function is the double count")


class TheArbiterDecides(KernelCase):
    """J1: the reading has a reader that acts.

    THE DEFECT, MEASURED. `balance.reading()` computed four measures and a direction since the
    two-drives work began, and its only caller printed them (`holon/cli.py:725-726`). Every part of
    the arbiter existed except the part that decides. `variation.open_trial()` had no idea the
    integrity side existed.

    WHAT THESE PIN
      1. `allow_variation` answers both ways and always gives a reason;
      2. a floor that permits exploration is never refused -- this is a floor, not a budget, and the
         standing ruling forbids putting a plasticity cap back;
      3. the case it does refuse is integrity debt owed with an empty exploration floor;
      4. a reading it cannot read does NOT refuse: an arbiter that cannot answer must not stop work;
      5. `open_trial` actually calls it -- the join, not just the predicate.
    """

    def _reading(self, *, debt_value, slots):
        """A reading in the shape the PRODUCER emits.

        This used to hand-build `"floors": {"novelty_slots": slots}` -- the flat shape -- and
        `_floors` nests the number under `floors["exploration"]`. Both sides of the seam were
        stubbed to agree, so these tests proved the predicate and never crossed the join: the
        arbiter read a key production never writes, `slots` was always 0, and the only thing
        standing between this estate and a permanent refusal was the debt happening to be 0.
        `TheArbiterReadsTheFloorsTheReadingProduces` now drives the real `reading()` as well.
        """
        from holon.core import vocab

        return {
            "measures": {vocab.BALANCE_MEASURES[1]: {"value": debt_value}},
            "split": {"floors": {"exploration": {"novelty_slots": slots}}},
        }

    def test_it_answers_both_ways_and_always_gives_a_reason(self):
        from holon.integrity import balance

        yes, why_yes = balance.allow_variation(self._reading(debt_value=0, slots=2))
        no, why_no = balance.allow_variation(self._reading(debt_value=5, slots=0))
        self.assertTrue(yes, why_yes)
        self.assertFalse(no, "debt owed with no floor should refuse")
        self.assertTrue(why_yes and why_no, "every answer must carry its reason")

    def test_a_populated_floor_is_never_refused(self):
        """The anti-budget test. Whatever the debt, a non-zero novelty floor permits exploration --
        the standing ruling withdrew every plasticity cap and this must not smuggle one back."""
        from holon.integrity import balance

        allowed, why = balance.allow_variation(self._reading(debt_value=99, slots=1))
        self.assertTrue(allowed, f"a populated floor was refused: {why}")

    def test_a_reading_it_cannot_read_does_not_refuse(self):
        from holon.integrity import balance

        allowed, why = balance.allow_variation({"measures": {}, "split": {}})
        self.assertTrue(allowed, "an arbiter that cannot answer must not stop the work")
        self.assertIn("could not be read", why,
                      "the reason must say the arbiter could not answer, not dress it as a judgement")

    def test_open_trial_calls_the_arbiter(self):
        """The join. If `open_trial` loses the call, the predicate above keeps passing and the
        system is back to a reading nobody reads."""
        import inspect

        from holon.execution import variation

        src = inspect.getsource(variation.open_trial)
        self.assertIn("allow_variation", src,
                      "open_trial no longer consults the arbiter: the join is gone")
        self.assertIn("PermissionError", src, "a refusal must be a refusal the caller can catch")


class TheArbiterReadsTheFloorsTheReadingProduces(KernelCase):
    """A2: the arbiter must read the shape `_floors` actually emits.

    THE DEFECT. `allow_variation` reads `split["floors"]["novelty_slots"]`, and `_floors` nests
    that number under `split["floors"]["exploration"]["novelty_slots"]`. The lookup is always
    `None`, so `slots` is always 0.

    MEASURED on a scratch kernel: `balance.reading(k)` returns
    `floors.exploration.novelty_slots = 2` (the config default) while `allow_variation` answers
    `(True, 'integrity debt 0, novelty_slots 0: the floor holds')` -- right answer, wrong reason,
    and the reason is what a reader acts on. Force integrity debt to 7 (one unverified execute
    result does it on any live instance) and the same real reading answers
    `(False, '...the exploration floor is empty (novelty_slots=0)...')`, which
    `variation.open_trial` turns into `PermissionError` -- so `_adopt_variations` can never open a
    trial on an instance that owes anything.

    WHY THE EXISTING GUARD PASSED. `TheArbiterSaysYesAndNo`'s `_reading` helper hand-builds
    `"split": {"floors": {"novelty_slots": slots}}` -- the FLAT shape, which production never
    emits. The seam was stubbed on both sides, so the test proved the predicate and never crossed
    the join. This class drives the real `reading()` and the real `_floors`.
    """

    def test_the_arbiter_reads_the_slots_the_reading_reports(self):
        from holon.integrity import balance
        r = balance.reading(self.k)
        reported = r["split"]["floors"]["exploration"]["novelty_slots"]
        self.assertGreater(reported, 0, "the fixture must have a non-zero floor to be a test")
        allowed, why = balance.allow_variation(r)
        self.assertIn(str(reported), why,
                      "the arbiter must name the slots the reading actually reports")

    def test_the_arbiter_does_not_refuse_a_populated_floor_for_want_of_debt(self):
        """The refusal must be driven by the debt, not by a key that is never there.

        With the flat lookup, `slots` is 0 for every reading, so the ONLY thing standing between
        this estate and a permanent refusal is the debt happening to be 0. That is not a floor.
        """
        from holon.integrity import balance
        r = balance.reading(self.k)
        allowed, why = balance.allow_variation(r)
        self.assertTrue(allowed, why)
        self.assertNotIn("floor is empty", why,
                         "a populated floor must never read as empty")

    def test_the_floor_key_is_read_where_the_producer_puts_it(self):
        """A source-level guard: the reader must name the producer's nesting.

        The behavioural tests above pass with a flat fixture and fail with the real one, which is
        the join; this pins the path itself so a rename on either side is caught by name rather
        than by a fixture that happens to agree.
        """
        import inspect
        from holon.integrity import balance
        src = inspect.getsource(balance.allow_variation)
        # the CODE lines only: the comment explaining the defect names the flat lookup, and a guard
        # that matched its own explanation would fail on the fix
        code = "\n".join(l for l in src.splitlines()
                          if l.strip() and not l.strip().startswith("#"))
        self.assertIn('.get("exploration")', code,
                      "the reader must descend into the exploration floor the producer nests")
        self.assertIn('floors.get("novelty_slots")', code,
                      "and the slots come from that floor, not from the top level")
        self.assertNotIn('floors = (r.get("split") or {}).get("floors") or {}\n        slots',
                         code, "the flat two-line lookup is the defect")



if __name__ == "__main__":
    unittest.main()
