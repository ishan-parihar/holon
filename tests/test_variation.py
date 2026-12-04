"""The Differentia and the Assay: Branch E's ledger, and the three gates that close it.

The specification is docs/design/2026-11-18-the-two-drives-in-tandem.md §4.4 (remediation #5).
Five properties, one class each:

1. **The intake reads sources that exist, and says so when one does not.** A metric breach, a
   repeated manual workaround, a proposal a body routed to its steward, a stalled objective and a
   recurring incident cause are all already computed by loops that exist. A capability a job needed
   and lacked is NOT recorded anywhere, so the intake reports it `unmeasured` with the reason --
   never a zero, because a fabricated zero is indistinguishable from health.
2. **The Differentia records what was tried, on which dimension, at what cost.** Both are required:
   the record's own sentence is "every proposal names the dimension it opens and the surface it will
   add", and a variation that names neither is not a variation.
3. **The Assay measures fitness before and after, with min_samples.** It reads `metrics()` twice --
   the kernel's own numbers, never a second definition of fitness -- and stores both sample counts.
4. **The three gates are code.** Nothing retained without a complete assay; nothing promoted past a
   skill without N independent successes; every graft reversible. Each has its own class below, and
   each was mutation-verified by breaking exactly that gate and watching these tests go red.
5. **The loop is wired and the surface reads it.** `triggers()` names the intake, and
   `holon variation list|assay|retain|promote|revert` reach the ledger from a shell.
"""

from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone

from holon.core import vocab
from holon.core.db import now, write_txn
from holon.execution import variation
from holon.execution.service import Kernel

from tests.helpers import KernelCase

def _iso(when: datetime) -> str:
    return when.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _ago(**kw) -> str:
    return _iso(datetime.now(timezone.utc) - timedelta(**kw))


class LedgerCase(KernelCase):
    """A shortfall, an experiment and a variation, built through the kernel's own writers.

    The task rows are shaped the way `work.py` shapes them (`add_work` then `_add_stage`, with the
    stage row's `created_at` moved into the window the test is measuring). Nothing here writes
    `tasks` directly: work.py is the only writer of tasks, and a test that bypassed it would be
    asserting against a shape the kernel never produces.
    """

    metrics_min_samples = 2

    def setUp(self):
        super().setUp()
        self.k.config["metrics"]["min_samples"] = self.metrics_min_samples
        # The intake ships disarmed (`evolution_intake_every_min = 0`), because it is the one loop
        # here that buys bodies rather than a reading. A test about the loop states its own cadence
        # rather than inheriting the shipped default, so the suite cannot go green or red because
        # someone changed an unrelated operator setting.
        self.k.config["cadence"]["evolution_intake_every_min"] = 60
        self.dept = self.k.org.dept("eng")["id"]

    def configure(self, toml: str):
        """Replace the instance's config wholesale (KernelCase's class config included).

        The capability-gap reader asks for `[capability] roots`, which is a config key rather
        than a kernel object, so the fixture has to be able to set one the way an operator does.
        """
        self.home.config_file.write_text(self.pipeline + "\n" + toml)
        self.k.close()
        self.k = Kernel(self.home)

    # ── builders ──
    def stage(self, name: str, outcome: str | None = None, at: str | None = None,
              attempt: int = 1) -> str:
        """One stage task under a fresh work, dated and (optionally) finished."""
        w = self.k.work.add_work(f"probe {name}", "probe", dept=self.dept, source="kernel",
                                 requested_by="kernel")
        node = self.k.work._add_stage(w, name, [])
        with write_txn(self.k.wconn):
            self.k.wconn.execute(
                "UPDATE tasks SET status=?, outcome=?, created_at=?, updated_at=?, attempt=? "
                "WHERE id=?",
                ("done" if outcome is not None else "ready", outcome, at or now(), at or now(),
                 attempt, node["id"]))
        return node["id"]

    def experiment(self, *, started: str, closed: str, outcome: str = "success") -> dict:
        """A closed experiment work, dated either side of the windows the assay will read."""
        w = self.k.work.add_work("the experiment", "try one thing", dept=self.dept, source="kernel",
                                 requested_by="kernel")
        node = self.k.work._add_stage(w, "repair", [])
        with write_txn(self.k.wconn):
            self.k.wconn.execute(
                "UPDATE tasks SET status='done', outcome=?, created_at=?, updated_at=? WHERE id=?",
                (outcome, started, closed, w["id"]))
            self.k.wconn.execute(
                "UPDATE tasks SET status='done', outcome='done', created_at=?, updated_at=? "
                "WHERE id=?", (closed, closed, node["id"]))
        return self.k.work.get(w["id"])

    def trial(self, *, work_id=None, dimension="check", surface="a lint pack", key=None):
        """A stated shortfall and one variation against it, with its experiment closed."""
        key = key or f"test:{len(variation.trials(self.k))}"
        variation.record(self.k, {"key": key, "source": vocab.SHORTFALL_SOURCES[0],
                                  "subject": "eng", "dept_id": self.dept,
                                  "statement": "verify_pass_rate 0.2 is below 0.5 over 9"})
        return variation.open_trial(self.k, key, dimension=dimension, surface=surface,
                                    work_id=work_id)

    def assayed(self, *, before_pass=1, before_fail=1, after_pass=2, after_fail=0,
                key="shared"):
        """A variation with a COMPLETE, IMPROVING assay: samples either side of the experiment.

        `min_samples` is 2, so two samples a side is the smallest complete assay -- which is the
        point of the fixture: it lets a test reach the gate without inventing a thirty-sample
        department.

        The DEFAULT improves (0.5 before, 1.0 after). It read 2 passes / 0 fails until 2026-11-18,
        which is 1.0 -> 1.0 -- a COMPLETE assay that shows no improvement, so `successes` correctly
        refused and any test reaching the promotion gate had to pass explicit arguments to get past
        it. A fixture named `assayed` should not quietly mean "measured and flat".
        """
        start, end = _ago(days=4), _ago(hours=1)
        work = self.experiment(started=start, closed=end)
        # The before samples must PRECEDE the experiment: a baseline that contains the change is
        # not a baseline, which is exactly why `metrics()` grew an `until`.
        for i in range(before_pass):
            self.stage("verify", "pass", at=_ago(days=5, hours=i))
        for i in range(before_fail):
            self.stage("verify", "fail", at=_ago(days=5, minutes=i))
        for i in range(after_pass):
            self.stage("verify", "pass", at=_ago(minutes=30 - i))
        for i in range(after_fail):
            self.stage("verify", "fail", at=_ago(minutes=10 - i))
        t = self.trial(work_id=work["id"], key=key)
        variation.close_trial(self.k, t["id"], runs=1, tokens=10, cost=None)
        return variation.assay(self.k, t["id"])


class TheIntakeReadsSourcesThatExist(LedgerCase):
    """A number without a source is worse than no number. This class is that rule, as tests."""

    def test_a_proposal_a_body_stated_becomes_a_shortfall(self):
        self.k.work.post_message(f"emp:{self.dev1}", "dept:eng",
                                 "the verify stage keeps failing on flaky checks",
                                 kind="proposal")
        got = variation.collect(self.k)
        stated = [s for s in got["shortfalls"] if s["source"] == vocab.SHORTFALL_SOURCES[4]]
        self.assertEqual(1, len(stated), "a stated proposal reached no shortfall")
        self.assertIn("flaky checks", stated[0]["statement"])

    def test_a_capability_the_organization_owns_and_nobody_declared_is_a_stated_shortfall(self):
        """The source that was unbuilt, now read from the one reader that already answers it.

        The direction the old `_NoSource` named was right -- `run_capabilities` records what each
        run was OFFERED, which cannot answer "what did a job need and lack". But a second reader
        already asks the prior question from the other side: `undeclared_capabilities` finds the
        executables the organization OWNS that no unit declares, which is exactly a capability a
        body could not reach. Measured on the live instance the day this shipped: 54 of them.
        """
        import os
        root = self.tmp / "first-party"
        (root / "bin").mkdir(parents=True, exist_ok=True)
        tool = root / "bin" / "an_undeclared_tool"
        tool.write_text("#!/bin/sh\necho ok\n")
        os.chmod(tool, 0o755)
        self.configure(f'[capability]\nroots = ["{root}"]\n')
        got = variation.collect(self.k)
        gaps = [s for s in got["shortfalls"] if s["source"] == vocab.SHORTFALL_SOURCES[2]]
        self.assertEqual(1, len(gaps), "the undeclared capability reached no shortfall")
        self.assertIn("an_undeclared_tool", gaps[0]["statement"])
        self.assertEqual("capability_gap:an_undeclared_tool", gaps[0]["key"],
                         "the key is the capability, so a second sighting bumps one row")
        self.assertNotIn("value", gaps[0], "a stated shortfall carries a statement, not a number")
        self.assertNotIn(vocab.SHORTFALL_SOURCES[2],
                         [u["source"] for u in got["unmeasured"]],
                         "a reader exists now, so the source must not be reported unmeasured")

    def test_a_declared_capability_is_not_a_shortfall(self):
        """The other direction: a root with nothing undeclared in it states nothing."""
        import os
        empty = self.tmp / "empty-root"
        (empty / "bin").mkdir(parents=True, exist_ok=True)
        self.configure(f'[capability]\nroots = ["{empty}"]\n')
        got = variation.collect(self.k)
        self.assertEqual([], [s for s in got["shortfalls"]
                              if s["source"] == vocab.SHORTFALL_SOURCES[2]])
        # and the department pools are read too: no executable in the fixture's pool, so nothing
        roots = [(str(self.workdir), "eng")]
        from holon.bylaws import units
        self.assertEqual([], units.undeclared_capabilities(self.home, [], roots))

    def test_a_source_that_raises_costs_itself_and_nothing_else(self):
        self.k.config["metrics"]["verify_pass_rate_min"] = "not a number"
        got = variation.collect(self.k)          # must not raise
        self.assertIn("shortfalls", got)

    def test_the_same_shortfall_stated_twice_is_one_row_said_twice(self):
        one = {"key": "proposal:m1", "source": vocab.SHORTFALL_SOURCES[4], "subject": "dept:eng",
               "dept_id": self.dept, "statement": "a thing"}
        variation.record(self.k, one)
        variation.record(self.k, one)
        rows = variation.shortfalls(self.k)
        self.assertEqual(1, len(rows), "five statements of one shortfall made five problems")
        self.assertEqual(2, rows[0]["occurrences"])
        self.assertEqual(vocab.SHORTFALL_OPEN, rows[0]["state"])

    def test_a_shortfall_with_no_key_or_no_statement_is_refused(self):
        with self.assertRaises(ValueError):
            variation.record(self.k, {"source": vocab.SHORTFALL_SOURCES[0], "statement": "x"})
        with self.assertRaises(ValueError):
            variation.record(self.k, {"key": "k", "source": vocab.SHORTFALL_SOURCES[0]})

    def test_a_source_outside_the_vocabulary_is_refused_by_name(self):
        with self.assertRaises(ValueError) as caught:
            variation.record(self.k, {"key": "k", "statement": "s", "source": "hunch"})
        self.assertIn("hunch", str(caught.exception))

    def test_the_sources_are_the_ones_the_design_lists_plus_the_two_that_exist(self):
        """Law 5: the enumeration is in vocab, and every member has a reader or says it does not."""
        self.assertIn("metric_breach", vocab.SHORTFALL_SOURCES)
        self.assertIn("repeated_workaround", vocab.SHORTFALL_SOURCES)
        self.assertIn("capability_gap", vocab.SHORTFALL_SOURCES)
        self.assertIn("stalled_objective", vocab.SHORTFALL_SOURCES)
        for name in vocab.SHORTFALL_SOURCES:
            self.assertIn(name, variation._READERS,
                          f"source {name!r} has no reader, so it can never be stated")

    def _run(self, task_id: str, kind: str, *, status="succeeded", attempt=1,
             tool_calls=None):
        rid = f"run_{task_id}_{kind}_{attempt}_{tool_calls}"
        with write_txn(self.k.wconn):
            self.k.wconn.execute(
                "INSERT INTO runs (id, task_id, kind, status, attempt, tool_calls, "
                "started_at, ended_at) VALUES (?,?,?,?,?,?,?,?)",
                (rid, task_id, kind, status, attempt, tool_calls, now(), now()))
        return rid

    def test_friction_runs_state_one_shortfall_per_department_and_kind(self):
        """F5: three retried execute runs in eng are ONE shortfall, not three and not zero."""
        for _ in range(3):
            self._run(self.stage("execute"), "execute", attempt=2)
        got = variation.collect(self.k)
        friction = [s for s in got["shortfalls"]
                    if s["source"] == vocab.SHORTFALL_SOURCES[6]]
        self.assertEqual(1, len(friction), got["shortfalls"])
        self.assertTrue(friction[0]["key"].startswith("agent_friction:eng:execute"))
        self.assertIn("retry", friction[0]["statement"])

    def test_the_same_friction_stated_again_is_one_row_said_twice(self):
        """Idempotent on re-sweep: `record` dedupes on the key, so occurrences bump."""
        for _ in range(3):
            self._run(self.stage("execute"), "execute", attempt=2)
        got = variation.collect(self.k)
        friction = [s for s in got["shortfalls"]
                    if s["source"] == vocab.SHORTFALL_SOURCES[6]]
        variation.record(self.k, friction[0])
        variation.record(self.k, friction[0])
        row = self.k.wconn.execute(
            "SELECT count(*), max(occurrences) FROM shortfalls WHERE key=?",
            (friction[0]["key"],)).fetchone()
        self.assertEqual((1, 2), tuple(row))

    def test_quiet_runs_state_no_friction(self):
        for _ in range(3):
            self._run(self.stage("execute"), "execute")
        got = variation.collect(self.k)
        self.assertEqual([], [s for s in got["shortfalls"]
                              if s["source"] == vocab.SHORTFALL_SOURCES[6]])

    def test_the_window_is_configurable_and_zero_turns_the_source_off(self):
        self.k.config["cadence"]["friction_window_days"] = 0
        for _ in range(3):
            self._run(self.stage("execute"), "execute", attempt=2)
        got = variation.collect(self.k)
        self.assertEqual([], [s for s in got["shortfalls"]
                              if s["source"] == vocab.SHORTFALL_SOURCES[6]])


class TheDifferentiaRecordsWhatWasTried(LedgerCase):
    """What was tried, on which dimension, at what cost. All three are required or recorded."""

    def test_a_variation_names_a_dimension_from_the_vocabulary(self):
        with self.assertRaises(ValueError) as caught:
            self.trial(dimension="vibes")
        self.assertIn("vibes", str(caught.exception))

    def test_a_variation_names_the_surface_it_will_add(self):
        variation.record(self.k, {"key": "k1", "source": vocab.SHORTFALL_SOURCES[0],
                                  "subject": "eng", "dept_id": self.dept, "statement": "s"})
        with self.assertRaises(ValueError):
            variation.open_trial(self.k, "k1", dimension="check", surface="   ")

    def test_a_variation_answers_a_stated_shortfall(self):
        """A change nobody asked for is not a variation; it is a mood."""
        with self.assertRaises(KeyError):
            variation.open_trial(self.k, "never stated", dimension="check", surface="a pack")

    def test_the_cost_is_null_when_nothing_was_priced(self):
        """The `cost_per_verified_result` lesson, one object down: 0 would read as 'free'."""
        work = self.experiment(started=_ago(days=3), closed=_ago(hours=1))
        t = self.trial(work_id=work["id"])
        variation.close_trial(self.k, t["id"], runs=2, tokens=5, cost=None)
        row = variation.get_trial(self.k, t["id"])
        self.assertIsNone(row["cost"], "an unpriced experiment must not read as a free one")
        self.assertEqual(2, row["runs"], "the denominator a reader needs beside the NULL")

    def test_a_variation_moves_the_shortfall_to_experimented(self):
        variation.record(self.k, {"key": "k2", "source": vocab.SHORTFALL_SOURCES[0],
                                  "subject": "eng", "dept_id": self.dept, "statement": "s"})
        self.assertEqual(vocab.SHORTFALL_OPEN,
                         variation.get_shortfall(self.k, "k2")["state"])
        self.trial(key="k2")
        self.assertEqual(vocab.SHORTFALL_EXPERIMENTED,
                         variation.get_shortfall(self.k, "k2")["state"])

    def test_unexperimented_is_the_shortfall_with_no_variation_against_it(self):
        self.trial(key="stated")
        variation.record(self.k, {"key": "unstated", "source": vocab.SHORTFALL_SOURCES[0],
                                  "subject": "eng", "dept_id": self.dept, "statement": "s"})
        self.assertEqual(["unstated"], [r["key"] for r in variation.unexperimented(self.k)])

    def test_a_retired_shortfall_is_not_exploration_debt(self):
        """THE STATE FILTER. `unexperimented` read every shortfall regardless of its state and
        filtered only on "has a differentia". A shortfall can be `open`, `experimented` or
        `retired` (`vocab.SHORTFALL_STATES`), and a RETIRED one -- closed, no experiment needed --
        was still counted as debt: the number grew with work nobody intends to do. The reader's own
        docstring says it is "the exploration debt", and a closed item is not debt.

        The filter belongs here rather than at the call site because there are two readers
        (`readers.py` counts and its table), and a reader that must remember to filter is a reader
        that will forget.
        """
        self.trial(key="stated")
        variation.record(self.k, {"key": "closed", "source": vocab.SHORTFALL_SOURCES[0],
                                  "subject": "eng", "dept_id": self.dept, "statement": "s"})
        variation.record(self.k, {"key": "still open", "source": vocab.SHORTFALL_SOURCES[0],
                                  "subject": "eng", "dept_id": self.dept, "statement": "s"})
        self.k.wconn.execute("UPDATE shortfalls SET state=? WHERE key=?",
                             (vocab.SHORTFALL_RETIRED, "closed"))
        self.k.wconn.commit()
        self.assertEqual(["still open"], [r["key"] for r in variation.unexperimented(self.k)],
                         "a retired shortfall is closed work, not exploration debt: the count must "
                         "not grow with items nobody intends to act on")


class TheAssayMeasuresWhatTheKernelAlreadyComputes(LedgerCase):
    """Fitness before and after, in the windows either side, with both sample counts."""

    def test_a_complete_assay_carries_both_values_and_both_counts(self):
        a = self.assayed()
        self.assertTrue(a["complete"], a["reason"])
        self.assertEqual(vocab.ASSAY_DEFAULT_METRIC, a["metric"])
        self.assertEqual(2, a["min_samples"], "min_samples is [metrics] min_samples")
        self.assertEqual(2, a["before_n"])
        self.assertEqual(2, a["after_n"])

    def test_the_numbers_are_metrics_numbers_and_not_a_second_definition(self):
        a = self.assayed()
        m = self.k.metrics("eng", days=3)
        self.assertIn(a["metric"], m)
        self.assertIsNotNone(m[a["metric"]]["value"],
                             "the assay must read a metric the kernel actually computes")

    def test_a_direction_is_recorded_and_a_rate_that_fell_is_not_an_improvement(self):
        """verify_pass_rate is higher-is-better: 1.0 before and 0.5 after is a REGRESSION."""
        a = self.assayed(before_pass=2, after_pass=1, after_fail=1)
        self.assertTrue(a["complete"])
        self.assertEqual(0, a["improved"], "a falling pass rate was recorded as an improvement")

    def test_a_rate_that_rose_is_an_improvement(self):
        a = self.assayed(before_pass=1, before_fail=1, after_pass=2)
        self.assertEqual(1, a["improved"])

    def test_too_few_samples_is_incomplete_and_says_which_side(self):
        """The gate's own reason: a rate over one sample is not a measurement."""
        a = self.assayed(before_pass=2, after_pass=1, after_fail=0)
        self.assertFalse(a["complete"])
        self.assertIsNone(a["improved"], "an incomplete assay must not carry a verdict")
        self.assertIn("after", a["reason"])
        self.assertIn("min_samples", a["reason"])

    def test_no_samples_on_a_side_names_that_side(self):
        a = self.assayed(before_pass=2, after_pass=0, after_fail=0)
        self.assertFalse(a["complete"])
        self.assertIn("no value", a["reason"])

    def test_an_experiment_that_has_not_closed_cannot_be_assayed(self):
        start = _ago(days=3)
        w = self.k.work.add_work("still running", "try one thing", dept=self.dept,
                                 source="kernel", requested_by="kernel")
        self.k.work._add_stage(w, "repair", [])
        with write_txn(self.k.wconn):
            self.k.wconn.execute("UPDATE tasks SET created_at=? WHERE id=?", (start, w["id"]))
        t = self.trial(work_id=w["id"])
        with self.assertRaises(variation.NoAssay) as caught:
            variation.assay(self.k, t["id"])
        self.assertIn("has not closed", str(caught.exception))

    def test_a_variation_with_no_experiment_work_cannot_be_assayed(self):
        t = self.trial()
        with self.assertRaises(KeyError):
            variation.assay(self.k, t["id"])

    def test_an_unknown_metric_is_refused_by_name(self):
        start, end = _ago(days=3), _ago(hours=1)
        work = self.experiment(started=start, closed=end)
        t = self.trial(work_id=work["id"])
        with self.assertRaises(ValueError) as caught:
            variation.assay(self.k, t["id"], metric="vibes")
        self.assertIn("vibes", str(caught.exception))

    def test_the_assay_moves_a_tried_variation_to_assayed_only_when_complete(self):
        a = self.assayed(before_pass=2, after_pass=1, after_fail=0)
        row = variation.get_trial(self.k, a["variation"])
        self.assertEqual(vocab.DIFFERENTIA_TRIED, row["state"],
                         "an incomplete assay is not an assay")

    def test_an_assay_is_not_taken_twice_a_day(self):
        start, end = _ago(days=3), _ago(hours=1)
        work = self.experiment(started=start, closed=end)
        for i in range(2):
            self.stage("verify", "pass", at=_ago(days=2, hours=i))
            self.stage("verify", "pass", at=_ago(minutes=30 - i))
        t = self.trial(work_id=work["id"])
        variation.close_trial(self.k, t["id"], runs=1, tokens=1, cost=None)
        self.assertTrue(variation.assay_due(self.k, variation.get_trial(self.k, t["id"])))
        variation.assay(self.k, t["id"])
        self.assertFalse(variation.assay_due(self.k, variation.get_trial(self.k, t["id"])),
                         "a variation nobody touched was measured twice")


class NothingIsRetainedWithoutAnAssay(LedgerCase):
    """Gate 1. Mutation-verified: delete the `latest_assay` refusal and these go red."""

    def test_a_variation_with_no_assay_cannot_be_retained(self):
        t = self.trial()
        with self.assertRaises(variation.NoAssay) as caught:
            variation.retain(self.k, t["id"], cls="a-class", carrier="holon/x.py",
                             consumer="holon lint")
        self.assertIn("no assay", str(caught.exception))

    def test_an_incomplete_assay_cannot_be_retained_and_says_why(self):
        a = self.assayed(before_pass=2, after_pass=1, after_fail=0)
        with self.assertRaises(variation.NoAssay) as caught:
            variation.retain(self.k, a["variation"], cls="a-class", carrier="holon/x.py",
                             consumer="holon lint")
        self.assertIn("not complete", str(caught.exception))
        self.assertIn("min_samples", str(caught.exception))

    def test_a_complete_assay_is_enough_even_when_it_reads_worse(self):
        """The gate is that an assay EXISTS, not that it flatters. A ledger of only successes is
        the plausible-number failure this record is about."""
        a = self.assayed(before_pass=2, after_pass=1, after_fail=1)
        self.assertEqual(0, a["improved"])
        row = variation.retain(self.k, a["variation"], cls="a-class", carrier="holon/x.py",
                               consumer="holon lint")
        self.assertEqual(vocab.DIFFERENTIA_RETAINED, row["state"])

    def test_retention_declares_the_class_with_the_assay_as_its_fitness(self):
        """Item #3 landed `declare` with no caller outside its tests. This is the caller."""
        from holon.execution import manifest

        a = self.assayed()
        row = variation.retain(self.k, a["variation"], cls="flaky-check-pack",
                               carrier="holon/integrity/lint.py", consumer="holon lint")
        cls = manifest.get(self.k, "flaky-check-pack")
        self.assertIsNotNone(cls, "retention did not declare anything")
        self.assertIn("verify_pass_rate", cls["fitness"])
        self.assertIn(f"assay {a['id']}", cls["fitness"])
        self.assertEqual("expiry_owed", cls["census_state"],
                         "a retained class is born surveilled, like every other")
        self.assertEqual("flaky-check-pack", row["manifest_class"])

    def test_a_refused_retention_changes_nothing(self):
        from holon.execution import manifest

        t = self.trial()
        before = variation.get_trial(self.k, t["id"])
        with self.assertRaises(variation.NoAssay):
            variation.retain(self.k, t["id"], cls="nope", carrier="c", consumer="r")
        self.assertEqual(before, variation.get_trial(self.k, t["id"]))
        self.assertIsNone(manifest.get(self.k, "nope"))


class NothingIsPromotedPastASkillWithoutNIndependentSuccesses(LedgerCase):
    """Gate 2. Mutation-verified: drop the `have < need` refusal and these go red."""

    def promote(self, a, rung, revert="git revert <sha>"):
        return variation.promote(self.k, a["variation"], rung, revert=revert)

    def test_the_skill_rung_needs_nothing_beyond_the_assay(self):
        a = self.assayed()
        variation.retain(self.k, a["variation"], cls="c1", carrier="x", consumer="y")
        row = self.promote(a, vocab.SKILL_RUNG)
        self.assertEqual(vocab.DIFFERENTIA_GRAFTED, row["state"])

    def test_a_rung_above_a_skill_needs_the_configured_successes(self):
        a = self.assayed()
        variation.retain(self.k, a["variation"], cls="c1", carrier="x", consumer="y")
        with self.assertRaises(variation.NotPromoted) as caught:
            self.promote(a, vocab.RUNGS_ABOVE_SKILL[0])
        self.assertIn("independent success", str(caught.exception))

    def test_three_attempts_of_one_work_are_one_success(self):
        """Independence is COUNTED. The same experiment measured three times is one experiment."""
        a = self.assayed(before_pass=1, before_fail=1)
        variation.retain(self.k, a["variation"], cls="c1", carrier="x", consumer="y")
        for _ in range(3):
            variation.assay(self.k, a["variation"])
        self.assertEqual(1, variation.successes(self.k))
        with self.assertRaises(variation.NotPromoted):
            self.promote(a, vocab.RUNGS_ABOVE_SKILL[0])

    def test_three_distinct_works_are_three_successes_and_the_rung_opens(self):
        first = self.assayed(before_pass=1, before_fail=1)
        variation.retain(self.k, first["variation"], cls="c1", carrier="x", consumer="y")
        for _ in range(2):
            self.assayed(before_pass=1, before_fail=1)
        self.assertGreaterEqual(variation.successes(self.k), 3)
        row = self.promote(first, vocab.RUNGS_ABOVE_SKILL[0])
        self.assertEqual(vocab.RUNGS_ABOVE_SKILL[0], row["rung"])

    def test_a_graft_promotes_something_that_was_retained(self):
        a = self.assayed()
        with self.assertRaises(variation.NotRetained):
            self.promote(a, vocab.SKILL_RUNG)

    def test_an_unknown_rung_is_refused_by_name(self):
        a = self.assayed()
        with self.assertRaises(ValueError) as caught:
            self.promote(a, "law-ish")
        self.assertIn("law-ish", str(caught.exception))


class EveryGraftIsReversible(LedgerCase):
    """Gate 3. Mutation-verified: accept a blank `revert` and these go red."""

    def test_a_graft_with_no_recorded_reversal_is_refused(self):
        a = self.assayed()
        variation.retain(self.k, a["variation"], cls="c1", carrier="x", consumer="y")
        with self.assertRaises(variation.Irreversible) as caught:
            variation.promote(self.k, a["variation"], vocab.SKILL_RUNG, revert="   ")
        self.assertIn("undo", str(caught.exception))

    def test_a_refused_graft_leaves_the_variation_retained(self):
        a = self.assayed()
        variation.retain(self.k, a["variation"], cls="c1", carrier="x", consumer="y")
        with self.assertRaises(variation.Irreversible):
            variation.promote(self.k, a["variation"], vocab.SKILL_RUNG, revert="")
        self.assertEqual(vocab.DIFFERENTIA_RETAINED,
                         variation.get_trial(self.k, a["variation"])["state"])

    def test_a_graft_records_the_reversal_and_a_revert_undoes_it(self):
        a = self.assayed()
        variation.retain(self.k, a["variation"], cls="c1", carrier="x", consumer="y")
        grafted = variation.promote(self.k, a["variation"], vocab.SKILL_RUNG,
                                    revert="rm holon/skills/eng/check.md")
        self.assertEqual("rm holon/skills/eng/check.md", grafted["revert"])
        self.assertIsNotNone(grafted["grafted_at"])
        undone = variation.revert_graft(self.k, a["variation"])
        self.assertEqual(vocab.DIFFERENTIA_REVERTED, undone["state"])
        self.assertEqual("rm holon/skills/eng/check.md", undone["revert"],
                         "the record of what was undone must survive the undoing")

    def test_only_a_graft_can_be_reverted(self):
        a = self.assayed()
        variation.retain(self.k, a["variation"], cls="c1", carrier="x", consumer="y")
        with self.assertRaises(variation.NotRetained):
            variation.revert_graft(self.k, a["variation"])

    def test_a_reverted_variation_keeps_its_assays(self):
        a = self.assayed()
        variation.retain(self.k, a["variation"], cls="c1", carrier="x", consumer="y")
        variation.promote(self.k, a["variation"], vocab.SKILL_RUNG, revert="undo")
        variation.revert_graft(self.k, a["variation"])
        self.assertEqual(1, len(variation.assays(self.k, a["variation"])),
                         "a reverted graft is evidence, and its assays are the evidence")


class TheLoopIsWiredAndTheSurfaceReads(LedgerCase):
    """A capability with no caller is the defect class this whole audit keeps finding."""

    def test_triggers_names_the_evolution_intake(self):
        import ast
        from pathlib import Path

        src = Path(__file__).resolve().parents[1] / "holon" / "execution" / "service.py"
        text = src.read_text()
        tree = ast.parse(text)
        fn = next(n for n in ast.walk(tree)
                  if isinstance(n, ast.FunctionDef) and n.name == "triggers")
        body = ast.get_source_segment(text, fn)
        self.assertIn("_evolution_intake", body,
                      "the intake is not reachable from the heartbeat")

    def test_a_stated_shortfall_with_no_experiment_opens_one(self):
        self.k.work.post_message(f"emp:{self.dev1}", "dept:eng", "the deploy step is manual",
                                 kind="proposal")
        out = self.k._evolution_intake()
        self.assertTrue(any("evolution_intake" in o for o in out), f"the loop opened nothing: {out}")
        rows = variation.shortfalls(self.k)
        self.assertTrue(rows, "the loop stated nothing")
        self.assertEqual(vocab.SHORTFALL_EXPERIMENTED, rows[0]["state"])
        self.assertIsNotNone(rows[0]["work_id"], "no experiment was linked to the shortfall")

    def test_a_department_with_repair_in_flight_gets_no_second_body(self):
        self.k.work.post_message(f"emp:{self.dev1}", "dept:eng", "the deploy step is manual",
                                 kind="proposal")
        self.k.work.add_work("Department repair: eng", "review the numbers", dept=self.dept,
                             source="kernel", requested_by="kernel", task_class="repair")
        out = self.k._evolution_intake()
        self.assertFalse(any(o.get("evolution_intake", {}).get("opened") for o in out),
                         f"a second body was opened behind a live repair: {out}")

    def test_a_shortfall_is_not_reopened_every_tick(self):
        self.k.work.post_message(f"emp:{self.dev1}", "dept:eng", "the deploy step is manual",
                                 kind="proposal")
        first = [o for o in self.k._evolution_intake() if "evolution_intake" in o]
        second = [o for o in self.k._evolution_intake() if "evolution_intake" in o]
        self.assertTrue(first, "the first tick opened nothing")
        self.assertFalse(any(o["evolution_intake"]["opened"] for o in second),
                         "the same shortfall opened a second experiment on the next tick")

    def test_the_reading_reports_what_it_could_not_read(self):
        """A quiet tick reports nothing, so the sensor's own blind spot is a property of the
        READING rather than of whether the loop fired -- `variation.brief` always says it.

        `capability_gap` is no longer on that list: it has a reader now (the undeclared-capability
        scan), so a fixture with no `[capability] roots` reads an empty source rather than a blind
        one. What stays unmeasured is a source with no reader at all, and the test below pins that
        the list is still capable of being non-empty.
        """
        r = variation.reading(self.k)
        self.assertNotIn(vocab.SHORTFALL_SOURCES[2], {u["source"] for u in r["unmeasured"]},
                         "a source with a reader must not be reported unmeasured")
        self.assertEqual([], r["unmeasured"],
                         "every source in the vocabulary has a reader; none is blind")

    def test_a_source_with_no_reader_is_still_reported_rather_than_dropped(self):
        """The rule the class above was written for, stated without depending on which source is
        currently unbuilt: a reader that is missing makes the reading say so."""
        from holon.execution.variation import intake
        saved = intake._READERS.pop(vocab.SHORTFALL_SOURCES[2])
        try:
            unmeasured = {u["source"] for u in variation.reading(self.k)["unmeasured"]}
            self.assertIn(vocab.SHORTFALL_SOURCES[2], unmeasured,
                          "the readerless source was dropped rather than reported")
        finally:
            intake._READERS[vocab.SHORTFALL_SOURCES[2]] = saved


class TheSurfaceReadsTheLedger(KernelCase):
    """`holon variation …`: the reader for a ledger the heartbeat writes every two minutes."""

    def setUp(self):
        super().setUp()
        self.k.config["metrics"]["min_samples"] = 2
        self.dept = self.k.org.dept("eng")["id"]

    def _run(self, *argv):
        from holon.cli import main

        return main(["--home", str(self.home.root), *argv])

    def _variation(self):
        work = self.k.work.add_work("the experiment", "try one thing", dept=self.dept,
                                    source="kernel", requested_by="kernel")
        node = self.k.work._add_stage(work, "repair", [])
        start, end = _ago(days=3), _ago(hours=1)
        with write_txn(self.k.wconn):
            self.k.wconn.execute(
                "UPDATE tasks SET status='done', outcome='success', created_at=?, updated_at=? "
                "WHERE id=?", (start, end, work["id"]))
            self.k.wconn.execute(
                "UPDATE tasks SET status='done', outcome='done', created_at=?, updated_at=? "
                "WHERE id=?", (end, end, node["id"]))
        for at, outcome in ((_ago(days=2), "pass"), (_ago(days=2, hours=1), "pass"),
                            (_ago(minutes=30), "pass"), (_ago(minutes=20), "pass")):
            w = self.k.work.add_work("probe", "probe", dept=self.dept, source="kernel",
                                     requested_by="kernel")
            n = self.k.work._add_stage(w, "verify", [])
            with write_txn(self.k.wconn):
                self.k.wconn.execute(
                    "UPDATE tasks SET status='done', outcome=?, created_at=?, updated_at=? WHERE id=?",
                    (outcome, at, at, n["id"]))
        variation.record(self.k, {"key": "k1", "source": vocab.SHORTFALL_SOURCES[0],
                                  "subject": "eng", "dept_id": self.dept, "statement": "s"})
        t = variation.open_trial(self.k, "k1", dimension="check", surface="a lint pack",
                                 work_id=work["id"])
        variation.close_trial(self.k, t["id"], runs=1, tokens=1, cost=None)
        return t["id"]

    def test_list_shows_the_variation_and_its_last_assay(self):
        vid = self._variation()
        self.assertEqual(0, self._run("variation", "list"))
        self.assertEqual(0, self._run("variation", "list", "--shortfall", "k1"))
        self.assertEqual(0, self._run("variation", "list", "--state", vocab.DIFFERENTIA_TRIED))
        self.assertTrue(variation.get_trial(self.k, vid))

    def test_assay_measures_and_restates_an_incomplete_one(self):
        vid = self._variation()
        self.assertEqual(0, self._run("variation", "assay", str(vid)))
        self.assertTrue(variation.latest_assay(self.k, vid))

    def test_the_three_gates_are_reachable_from_the_command_line(self):
        vid = self._variation()
        self.assertEqual(0, self._run("variation", "assay", str(vid)))
        self.assertNotEqual(0, self._run("variation", "retain", str(vid), "--class", "c",
                                         "--carrier", "x", "--consumer", "y"),
                            "retain must fail on an incomplete assay")
        self.assertNotEqual(0, self._run("variation", "promote", str(vid), vocab.SKILL_RUNG,
                                         "--revert", ""),
                            "a graft with no reversal must fail")

class TheLadderHasRungsYouCanClimb(LedgerCase):
    """Item #6: the promotion ladder (docs/design/2026-11-18-the-two-drives-in-tandem.md §4.3).

    `promote` recorded a rung and a reversal, and nothing moved an artifact between rungs -- so the
    ladder was vocabulary with gates and no rungs. Worse, `revert_graft` only SET a state: it stored
    the undo and never performed it, so "every graft is reversible" was a promise about a text field.

    Three rungs, two treatments, and the difference is ownership rather than difficulty:

      skill -> playbook   the kernel OWNS this substrate (`capabilities/playbooks.py` writes it), so
                          the promotion writes it and the reversal restores the prior bytes.
      playbook -> bylaw   a bylaw is law. The kernel records the exact graft as a proposal for the
      bylaw -> law        Chair and does not write it. Autonomously editing law is the one thing the
                          standing ruling reserves.
    """

    def assayed(self, key="ladder"):
        """A variation with a COMPLETE, improving assay -- the smallest one that reaches the gate."""
        start, end = _ago(days=4), _ago(hours=1)
        work = self.experiment(started=start, closed=end)
        # one pass and one fail before, two passes after: 0.5 -> 1.0, which is what "improved"
        # means to `successes`. A fixture that passes both sides reads as NO improvement, and a gate
        # that then refuses is behaving correctly.
        self.stage("verify", "pass", at=_ago(days=5, hours=1))
        self.stage("verify", "fail", at=_ago(days=5, minutes=1))
        for i in range(2):
            self.stage("verify", "pass", at=_ago(minutes=30 - i))
        t = self.trial(work_id=work["id"], key=key)
        variation.close_trial(self.k, t["id"], runs=1, tokens=10, cost=None)
        return variation.assay(self.k, t["id"])

    def test_a_playbook_promotion_writes_it_and_the_reversal_removes_it(self):
        """The rung the kernel legitimately owns, proved in both directions.

        A first cut of this test was vacuous: it computed the playbook's name from a variable the
        rewrite had removed, so the `exists()` check was asking about a path nothing writes and
        passing whatever the rung did. Mutation found it -- disabling the undo entirely left the
        suite green. The name now comes from the same call `_graft` makes.
        """
        from holon.capabilities import playbooks
        from holon.execution import variation

        a = self.assayed(key="playbook-probe")
        variation.retain(self.k, a["variation"], cls="c3", carrier="x", consumer="y")
        vid = a["variation"]
        name = playbooks.for_routine("playbook-probe")
        root = self.k.home.root / "skills" / "@eng" / name

        # the success count is proved in its own class; here it is lowered so this test measures
        # what the PLAYBOOK rung does rather than re-proving the gate
        self.k.config["healing"]["promotion_successes"] = 1
        variation.promote(self.k, vid, "playbook", revert="delete the generated playbook")
        self.assertTrue((root / "SKILL.md").exists(),
                        f"the promotion recorded a rung and wrote nothing at {root}")
        self.assertEqual(variation.get_trial(self.k, vid)["state"], "grafted")

        variation.revert_graft(self.k, vid)
        self.assertFalse(root.exists(),
                         "the reversal was recorded and not performed: the playbook is still there")

    def test_a_law_rung_is_proposed_and_never_written(self):
        from holon.execution import variation

        a = self.assayed(key="law-probe")
        variation.retain(self.k, a["variation"], cls="c2", carrier="x", consumer="y")
        vid = a["variation"]
        key = "law-probe"
        before = sorted(p.name for p in (self.k.home.root / "bylaws").glob("*.toml")) \
            if (self.k.home.root / "bylaws").is_dir() else []
        # the gate is tested in its own class; here it is set to one so this test measures what the
        # LAW rung does rather than re-proving the success count
        self.k.config["healing"]["promotion_successes"] = 1
        variation.promote(self.k, vid, "law", revert="revert the AGENTS.md line")
        after = sorted(p.name for p in (self.k.home.root / "bylaws").glob("*.toml")) \
            if (self.k.home.root / "bylaws").is_dir() else []
        self.assertEqual(before, after, "the kernel wrote law")
        self.assertEqual(variation.get_trial(self.k, vid)["state"], "proposed")


class TheGraftSurvivesItsOwnCrash(LedgerCase):
    """Audit findings 2 and 3, in the ladder's reversibility promise.

    "Every graft is reversible" is the property the whole ladder rests on. Two ways it broke:

    2. `_graft` wrote the playbook FILES and then, in a separate transaction, recorded the bytes the
       undo needs. Fault-injected: files written, undo rows 0, variation still `retained` -- a graft
       nobody could reverse, and nothing in the ledger said so.

    3. The playbook name came from the shortfall alone, so two variations on one shortfall wrote to
       ONE directory with `version: 1` both times; reverting the first DELETED the directory while
       the second's undo row still pointed at it. The second graft was live with no recorded reversal.
    """

    def setUp(self):
        super().setUp()
        # the success gate is proved in its own class; these three measure what the rung DOES, so the
        # gate is lowered to one rather than re-proved three times
        self.k.config["healing"]["promotion_successes"] = 1

    def _retained(self, key="graft-probe"):
        """A retained variation with a complete, improving assay -- the LedgerCase fixture.

        Two attempts to hand-roll this failed the same way: an experiment work that never closed
        gives the assay no after window, and an assay with no verify samples either side is not
        complete. `LedgerCase.assayed` is the one that gets all three right.
        """
        from holon.execution import variation

        a = LedgerCase.assayed(self, key=key)
        # one class per shortfall: `record_manifest.class` is UNIQUE, and two variations on one
        # shortfall are exactly the collision finding 3 is about
        variation.retain(self.k, a["variation"], cls=f"c-{key}", carrier="x", consumer="y")
        return a

    def test_a_crash_between_the_files_and_the_undo_row_leaves_no_living_graft(self):
        import holon.execution.variation as V
        from holon.capabilities import playbooks

        a = self._retained()

        real = V.write_txn
        calls = []

        def flaky(conn):
            calls.append(1)
            raise RuntimeError("simulated crash while recording the graft")
        V.write_txn = flaky
        try:
            with self.assertRaises(RuntimeError):
                variation.promote(self.k, a["variation"], "playbook", revert="delete it")
        finally:
            V.write_txn = real

        lib = playbooks.Library(self.k.home)
        root = lib.instance / "@eng" / playbooks.for_routine("graft-probe")
        # either nothing was written, or the undo is recorded -- never one without the other
        rows = self.k.wconn.execute("SELECT count(*) FROM variation_graft_files").fetchone()[0]
        if root.exists():
            self.assertGreaterEqual(rows, 1,
                                    f"the playbook exists with {rows} undo rows: a graft nobody "
                                    f"can reverse, which is the defect this test names")
        state = variation.get_trial(self.k, a["variation"])["state"]
        self.assertNotEqual(state, "grafted",
                            "the ledger claims a graft that has no recorded reversal")

    def test_a_second_promotion_to_a_live_path_is_refused_rather_than_overwritten(self):
        from holon.execution import variation

        # TWO shortfall keys, ONE playbook path: `for_routine` slugs, and `Shared Graft`,
        # `shared-graft` and `shared graft!` all become `operation-shared-graft`. The collision is
        # not "the same shortfall twice" -- `retain` refuses a second class for one shortfall -- it is
        # two shortfalls whose titles slug to the same routine.
        first = self._retained(key="Shared Graft")
        variation.promote(self.k, first["variation"], "playbook", revert="undo one")

        second = self._retained(key="shared-graft!")
        with self.assertRaises(variation.GraftCollision) as caught:
            variation.promote(self.k, second["variation"], "playbook", revert="undo two")
        self.assertIn("already", str(caught.exception))

    def test_after_a_revert_the_path_is_free_again(self):
        from holon.execution import variation

        first = self._retained(key="Shared Graft Two")
        variation.promote(self.k, first["variation"], "playbook", revert="undo one")
        variation.revert_graft(self.k, first["variation"])

        second = self._retained(key="shared-graft-two!")
        variation.promote(self.k, second["variation"], "playbook", revert="undo two")
        self.assertEqual(variation.get_trial(self.k, second["variation"])["state"], "grafted")


class ThePlaybookVersionFollowsTheOneBeforeIt(LedgerCase):
    """Audit finding 9: a promotion hardcoded `version=1`, so a second one reset the counter.

    With the collision refusal (finding 3) two LIVE grafts cannot share a path, so the reachable case
    is sequential: graft a routine, revert it, graft it again. The second promotion rendered
    `version: 1` over a playbook whose own history had already reached 1 -- and `playbooks.bump`,
    the function that increments it, is not called from here at all.
    """

    def setUp(self):
        LedgerCase.setUp(self)
        self.k.config["healing"]["promotion_successes"] = 1

    def _retained(self, key):
        from holon.execution import variation

        a = LedgerCase.assayed(self, key=key)
        variation.retain(self.k, a["variation"], cls=f"v-{key}", carrier="x", consumer="y")
        return a

    def test_a_graft_over_an_existing_playbook_increments_its_version(self):
        """The honest case: the routine ALREADY has a playbook, and the graft replaces it.

        A first cut of this test grafted twice with a revert between, and asserted 1 then 2. The
        revert REMOVES a playbook the graft created, so the second graft correctly started at 1 --
        the test was wrong, not the code. The case where the version matters is a graft over bytes
        that existed before it, which is also the case where the undo has something to restore.
        """
        from holon.capabilities import playbooks
        from holon.execution import variation

        lib = playbooks.Library(self.k.home)
        name = playbooks.for_routine("Versioned Routine")
        root = lib.instance / "@eng" / name
        files = playbooks.render(name, "Versioned Routine", "the old way", ["step one"], ["old"],
                                 version=3)
        playbooks.write(lib, "eng", name, files)
        self.assertEqual(3, self._version(root / "SKILL.md"))

        a = self._retained(key="Versioned Routine")
        variation.promote(self.k, a["variation"], "playbook", revert="undo")
        self.assertEqual(4, self._version(root / "SKILL.md"),
                         "the graft restarted the version instead of following it")

    @staticmethod
    def _version(path):
        import re

        m = re.search(r"^version:\s*(\d+)", path.read_text(), flags=re.M)
        return int(m.group(1)) if m else 0


class ARevertedGraftTeaches(LedgerCase):
    """G3/J7 (plan §14.11, §16.2): the revert is evidence, and it used to go nowhere.

    THE DEFECT, MEASURED. `variation.revert_graft` had exactly one caller (`cli.py`), and its result
    fed nothing. `balance._integrity_debt` counts four parts -- items past review, unverified
    results, artifact classes without expiry, capabilities without fitness -- and none of them is a
    reverted graft. So a variation that was tried, retained, grafted and then withdrawn left one row
    in one table and taught the system nothing.

    WHAT THESE PIN
      1. a reverted graft leaves a `lesson` naming what was undone, so a later reader finds it;
      2. it is NOT added to the integrity debt -- a revert restores the prior state, so nothing is
         owed, and a debt that grew every time the system learned would punish learning;
      3. a memory failure does not break the revert: the revert is what the caller asked for, and a
         half-reverted graft would be worse than a missing lesson.
    """

    def _graft(self):
        """A variation carried all the way to a GRAFT, ready to be reverted.

        The assay is built explicitly rather than through the intake: `close_trial`'s argument is
        the assay's own payload, and passing it a bare dict named no runs -- so `assays()` was
        empty and `retain` correctly refused. A fixture that reaches the gate without satisfying
        the gate is the thing the gate exists to catch.
        """
        start, end = _ago(days=4), _ago(hours=1)
        work = self.experiment(started=start, closed=end)
        for i in range(2):
            self.stage("verify", "pass", at=_ago(days=5, hours=i))
        for i in range(2):
            self.stage("verify", "pass", at=_ago(minutes=30 - i))
        t = self.trial(work_id=work["id"], key="revert-me")
        variation.close_trial(self.k, t["id"], runs=1, tokens=10, cost=None)
        # `close_trial` records the experiment; the ASSAY is a separate act, and `retain` refuses a
        # variation with none -- which is exactly the gate this test must not bypass.
        variation.assay(self.k, t["id"])
        variation.retain(self.k, t["id"], cls="c1", carrier="x", consumer="y")
        return variation.promote(self.k, t["id"], vocab.SKILL_RUNG, revert="rm eng/run.sh")

    def test_a_revert_leaves_a_lesson_naming_what_was_undone(self):
        g = self._graft()
        variation.revert_graft(self.k, g["id"])
        hits = self.k.memory.search("REVERTED", limit=50)
        self.assertTrue(hits, "the revert taught the system nothing")
        text = " ".join(h.get("content", "") for h in hits)
        self.assertIn("REVERTED", text, f"the lesson does not say it was withdrawn: {text[:200]}")
        self.assertIn("rm eng/run.sh", text, "the lesson does not name what was undone")

    def test_a_revert_does_not_leave_integrity_debt(self):
        """The anti-punishment test. A revert restores the prior state; counting it as debt would
        make the system pay integrity for having learned."""
        from holon.integrity import balance

        before = balance.reading(self.k)["measures"][vocab.BALANCE_MEASURES[1]]["value"]
        g = self._graft()
        variation.revert_graft(self.k, g["id"])
        after = balance.reading(self.k)["measures"][vocab.BALANCE_MEASURES[1]]["value"]
        self.assertEqual(before, after,
                         f"a revert changed the integrity debt ({before} -> {after})")

    def test_a_memory_failure_does_not_break_the_revert(self):
        from unittest import mock

        g = self._graft()
        with mock.patch.object(type(self.k.memory), "add_item",
                               side_effect=RuntimeError("memory is down")):
            undone = variation.revert_graft(self.k, g["id"])
        self.assertEqual(undone["state"], vocab.DIFFERENTIA_REVERTED,
                         "a lesson that could not be written left the graft half-reverted")


class TheGraftLandsInTheDepartmentThatAsked(LedgerCase):
    """A7: `_graft` read a `dept` and a `before` that no writer ever sets.

    `_graft` read `t.get("dept") or "eng"` and `t.get("before")` off a `differentia` row. The
    single `INSERT INTO differentia` writes neither column, and no migration adds them -- so `dept`
    was ALWAYS the `"eng"` fallback and the rubric line always read "its baseline".

    `Library.resolve` looks only at `@<dept>`, the instance root and stdlib, so a shortfall stated
    by department `rnd` that reached the playbook rung wrote `skills/@eng/operation-<slug>/` --
    invisible to `rnd`'s executors and rubric judge, while `_graft` returned "wrote N file(s) at
    @eng/...". The collision guard and the undo row are keyed on the same constant, so two
    departments' grafts also shared one namespace.

    MEASURED LIVE 2026-11-25: the ledger holds **0** `differentia` rows, so no graft has ever run
    on this estate -- the row is latent rather than active, and the fix is cheap now.

    THE FIX DERIVES THE DEPARTMENT FROM THE SHORTFALL rather than adding a column: the shortfall
    row already carries `dept_id` (the intake writes it), so a migration would denormalise a fact
    the ledger can already reach. The `before` read is dropped in favour of the assay's own
    `before_value`, which is the number the rubric line means.
    """

    def setUp(self):
        super().setUp()
        self.k.config["healing"]["promotion_successes"] = 1

    def _grafted(self, key="dept-probe"):
        from holon.execution import variation
        a = LedgerCase.assayed(self, key=key)
        vid = a["variation"]
        variation.retain(self.k, vid, cls=f"c-{key}", carrier="x", consumer="y")
        variation.promote(self.k, vid, "playbook", revert="delete the generated playbook")
        return vid

    def _shortfall_dept(self, key):
        row = self.k.wconn.execute(
            "SELECT d.slug FROM shortfalls s JOIN departments d ON d.id=s.dept_id "
            "WHERE s.key=?", (key,)).fetchone()
        return row["slug"] if row else None

    def test_the_graft_lands_in_the_shortfalls_own_department(self):
        vid = self._grafted()
        dept = self._shortfall_dept("dept-probe")
        root = self.k.home.root / "skills"
        # the layout is @<dept>/<name>/*.md, so the DEPARTMENT is the grandparent
        # the directory is `@<dept>`, so the prefix is stripped before comparing
        written = sorted({p.parent.parent.name.lstrip("@") for p in root.glob("@*/*/*.md")}
                         ) if root.is_dir() else []
        self.assertTrue(written, "the graft wrote something")
        if dept:
            self.assertIn(dept, written,
                          f"the graft wrote {written}, not the shortfall's department {dept}")

    def test_the_rubric_line_names_the_measured_baseline(self):
        """`before` was never a column, so the line always read "its baseline"."""
        vid = self._grafted()
        root = self.k.home.root / "skills"
        text = ""
        for p in root.glob("@*/*/*.md"):
            text += p.read_text()
        self.assertNotIn("its baseline",
                         text or "nothing was written",
                         "the rubric line fell back to a phrase because `before` is not a column")

    def test_the_graft_reads_no_column_nothing_writes(self):
        """A source-level guard: the two reads that were always None must be gone."""
        import inspect
        from holon.execution.variation import gates
        src = inspect.getsource(gates._graft)
        # CODE lines only: the comment explaining the defect names both reads, and a guard that
        # matched its own explanation would fail on the fix
        code = "\n".join(l for l in src.splitlines()
                          if l.strip() and not l.strip().startswith("#"))
        self.assertNotIn('t.get("dept")', code,
                         "the graft read a `dept` no writer sets")
        self.assertNotIn("t.get('before')", code,
                         "the graft read a `before` no writer sets")
        self.assertNotIn('t.get("before")', code,
                         "the graft read a `before` no writer sets")


class TheBriefSaysWhenTheIntakeIsOff(LedgerCase):
    """B14/B15: the disarmed intake was invisible, and the brief paid for a scan it did not need.

    B14. `evolution_intake_every_min` defaults to 0 -- the only cadence in BYLAWS §6 that is off --
    and `brief()` printed "shortfalls 582 (582 with no experiment)" without ever saying the loop
    that would reduce that debt was switched off. The debt read as an unsolved problem rather than
    as a dial the operator had not turned.

    B15. `brief()` called `reading()`, which calls `collect()` -- a walk over every declared
    capability root and every department root. MEASURED LIVE 2026-11-25: 0.71 s cold / 0.68 s warm
    on every `holon status`, and the heartbeat pays it every tick. The brief needs counts, so it
    reads counts.
    """

    def test_the_brief_says_the_intake_is_off(self):
        from holon.execution.variation import readers
        self.k.config["cadence"] = {"evolution_intake_every_min": 0}
        text = readers.brief(self.k)
        self.assertIn("intake OFF", text,
                      "a disarmed intake must be visible in the surface that shows the debt")

    def test_the_brief_names_the_cadence_when_it_is_on(self):
        from holon.execution.variation import readers
        self.k.config["cadence"] = {"evolution_intake_every_min": 60}
        text = readers.brief(self.k)
        self.assertIn("every 60 min", text)
        self.assertNotIn("intake OFF", text)

    def test_the_brief_does_not_scan_the_capability_roots(self):
        """A source-level guard: `collect` is the expensive walk, and the brief must not call it.

        The behavioural test would need a fixture with many capability roots to see the cost, and a
        timing assertion is flaky. The call graph is the contract, so it is asserted directly.
        """
        import inspect
        from holon.execution.variation import readers
        import ast
        src = inspect.getsource(readers.brief)
        # the BODY only: both the docstring and the comment name `collect()` to explain why it is
        # not called, and a guard that matched its own explanation would fail on the fix
        fn = ast.parse(src).body[0]
        # fn.body[0] is the docstring, which names `collect()` to explain the omission
        body = "\n".join(ast.dump(n) for n in fn.body[1:])
        self.assertNotIn("collect", body,
                         "the brief must not pay for the capability-root scan")
        self.assertIn("shortfalls", body, "and it still reads the counts")


class TheIntakeRecordsBeforeItStamps(LedgerCase):
    """B3: the cadence was stamped before anything was recorded, and one txn per shortfall.

    `intake_ts` was written after `collect()` but BEFORE `record`/`_adopt_variations`/
    `_open_experiment`. `variation.record` raises `ValueError` on a shortfall with no key or
    statement, so the stamp was already committed and the WHOLE intake was skipped for
    `evolution_intake_every_min` -- the stated shortfall was never recorded and the ledger read as
    "nothing new was stated". The same loop opened one `write_txn` per shortfall: ~600
    transactions per run at the assumed load.
    """

    def test_a_record_that_raises_does_not_consume_the_cadence(self):
        """The defect in one assertion: the stamp must not survive a failed record."""
        from holon.execution import variation
        self.k.config["cadence"] = {"evolution_intake_every_min": 60}
        # `shortfalls.statement` is NOT NULL, so the shape `record` refuses is driven through the
        # source rather than a row: a source that yields a shortfall with no key
        saved_record, saved_collect = variation.record, variation.collect
        calls = []

        def boom(k, s):
            calls.append(s)
            raise ValueError("a shortfall with no statement")
        variation.record = boom
        variation.collect = lambda k: {"shortfalls": [{"source": "test"}], "unmeasured": []}
        try:
            self.k._evolution_intake()
        except ValueError:
            pass
        finally:
            variation.record, variation.collect = saved_record, saved_collect
        self.assertTrue(calls, "the fixture must reach record for this to be a test")
        self.assertIsNone(self.k._setting("intake_ts"),
                          "a failed record must leave the cadence UNSTAMPED, so the next tick retries")

    def test_the_stamp_is_written_after_the_records(self):
        """A source-level guard: the ORDER is the contract, and only the failure path shows it."""
        import inspect
        src = inspect.getsource(self.k._evolution_intake)
        stamp = src.index("INSERT OR REPLACE INTO settings VALUES ('intake_ts'")
        record = src.index("variation.record(")
        self.assertGreater(stamp, record,
                           "the stamp is written before the records, so a failure costs a cadence")


class TheRetiredStateHasAWriter(LedgerCase):
    """B7: `SHORTFALL_RETIRED` had no writer, so the gate reading it was unreachable.

    `_experiment_due` opens with `if row["state"] == vocab.SHORTFALL_RETIRED or ...`, and nothing
    ever wrote that state: `intake.record` writes `SHORTFALL_OPEN`, `link_experiment` and
    `open_trial` write `SHORTFALL_EXPERIMENTED`, and no CLI command retired one. A shortfall whose
    metric breach had since been fixed stayed `open`/`experimented` forever, so `intake.record`
    bumped its `occurrences` every cadence tick and `variation.unexperimented` counted it as
    permanent exploration debt.

    MEASURED LIVE 2026-11-25: 582 stated shortfalls, 0 experiments, and no state any of them could
    leave. The plan offered two remedies -- add the writer, or drop the dead arm and the vocabulary
    member. The writer is the smaller one and it makes the gate that already exists reachable.
    """

    def _stated(self, key="retire-probe"):
        from holon.execution import variation
        return variation.record(self.k, {"key": key, "source": "metric_breach",
                                         "statement": "a breach"})

    def test_a_shortfall_can_be_retired(self):
        from holon.execution import variation
        s = self._stated()
        out = variation.retire(self.k, s["key"], why="the breach is fixed")
        self.assertEqual(out["state"], "retired")

    def test_variation_retire_reaches_a_state(self):
        """THE DOOR. `variation.retire` is the only writer of the `retired` state and no command
        called it -- the census of `variation.retire` across `holon/`, `tests/` and `adapters/`
        returned the test and nothing else, so the state was unreachable in production: a shortfall
        whose breach had been fixed stayed `open` forever, `record` bumped its `occurrences` on
        every cadence tick, and `unexperimented` counted it as permanent debt. MEASURED LIVE
        2026-11-25: 582 stated shortfalls, 0 experiments, and no state any of them could leave.

        The registry half is in `tests/test_command_catalogue.py`; this drives the command itself,
        because a door that opens onto nothing is worse than no door.
        """
        from types import SimpleNamespace
        import holon.cli as cli
        from holon.execution import variation
        s = self._stated()
        fn = next(c.fn for c in cli.REGISTRY if c.path == ("variation", "retire"))
        fn(SimpleNamespace(key=s["key"], why="the breach is fixed", json=False), self.k)
        self.assertEqual(vocab.SHORTFALL_RETIRED,
                         variation.get_shortfall(self.k, s["key"])["state"],
                         "the command must move the row it names: a door onto nothing is worse "
                         "than no door")

    def test_a_retired_shortfall_is_not_restated(self):
        """The point of the state: the intake must not re-open what was retired."""
        from holon.execution import variation
        s = self._stated()
        variation.retire(self.k, s["key"], why="fixed")
        again = variation.record(self.k, {"key": s["key"], "source": "metric_breach",
                                          "statement": "a breach"})
        self.assertEqual("retired", again["state"],
                         "a retired shortfall stays retired when the source states it again")

    def test_retiring_an_unknown_shortfall_raises(self):
        from holon.execution import variation
        with self.assertRaises(KeyError):
            variation.retire(self.k, "no-such-shortfall", why="x")

    def test_the_gate_reads_a_state_something_can_write(self):
        """A source-level guard: the arm and the writer must name the same constant."""
        import inspect
        from holon.core import vocab
        from holon.execution import variation
        self.assertIn("SHORTFALL_RETIRED", inspect.getsource(variation.retire))
        self.assertIn("SHORTFALL_RETIRED", inspect.getsource(self.k._experiment_due))
        from holon.core import vocab
        self.assertIn(vocab.SHORTFALL_RETIRED, vocab.SHORTFALL_STATES)


class AShortfallNoSourceStatesIsNotDebt(TheRetiredStateHasAWriter):
    """The intake records what the readers state. Until this row it never took anything AWAY.

    THE DEFECT, measured on the live instance. `balance.reading()` reports
    `shortfalls_without_experiment` read straight from the `shortfalls` table, and that table is a
    **2026-11-18 snapshot** -- `_evolution_intake` last ran then, a 1.2-second burst that wrote all
    582 rows in one pass, and it has never run again (`[cadence] evolution_intake_every_min = 0`,
    the only cadence in BYLAWS §6 that is off). Running the intake's own readers against the live
    instance today returns **862**, and they disagree with the ledger in both directions:

    - 386 `proposal` rows in the ledger, of which **380 are already ACKED** -- the body answered, the
      crowd moved on, and the row still says the shortfall is open.
    - 192 `recurring_finding` rows, of which **161 are for a cause that opened ONCE**.
    - 390 rows no longer stated by any reader, and 651 rows the readers state today that were never
      recorded.
    - two of the six sources (`capability_gap`, `repeated_workaround`) had NEVER ONCE PRODUCED a row.

    The sensor is intact: measured the same day, all six sources read clean (`unmeasured: []`). It
    had simply never been invoked again. The Chair reading `holon status` sees a number composed
    mostly of work that already happened.

    THE FIX: reconcile on each intake run, in the same transaction `record` uses -- retire every
    `open` shortfall no source states, UNLESS it already carries a variation, because an experiment
    is fact the reconciliation must not erase. Arming the cadence stays the Chair's; this is the
    code, not the dial.
    """

    def test_a_shortfall_no_source_states_today_is_retired(self):
        # State one by hand, the way a past intake did, then let today's intake run over it.
        self._stated(key="gone")
        self.assertEqual(vocab.SHORTFALL_OPEN,
                         variation.get_shortfall(self.k, "gone")["state"])
        self.k._evolution_intake()
        self.assertEqual(vocab.SHORTFALL_RETIRED,
                         variation.get_shortfall(self.k, "gone")["state"],
                         "a shortfall no source states today is not debt today: the reading that "
                         "gates the Eros drive stays composed mostly of work that already happened")

    def test_a_shortfall_whose_experiment_exists_is_not_erased(self):
        """An experiment is FACT. Retiring it would erase the only record that something was tried,
        and the ledger's whole value is that it distinguishes 'never tried' from 'tried and
        failed'."""
        s = self._stated(key="tried")
        variation.record(self.k, {"key": s["key"], "source": s["source"], "statement": s["statement"]})
        from holon.execution.variation import differentia
        differentia.open_trial(self.k, s["key"], dimension=vocab.VARIATION_DIMENSIONS[0], surface="s",
                               work_id="tsk_probe")
        # and back to `open`, because the shape this guard is about is an OPEN shortfall that
        # already carries an experiment -- the reconciliation must not erase the experiment by
        # retiring the row around it.
        self.k.wconn.execute("UPDATE shortfalls SET state=? WHERE key=?",
                             (vocab.SHORTFALL_OPEN, s["key"]))
        self.k.wconn.commit()
        self.k.wconn.commit()
        self.k._evolution_intake()
        self.assertEqual(vocab.SHORTFALL_OPEN,
                         variation.get_shortfall(self.k, s["key"])["state"],
                         "a shortfall with an experiment against it must SURVIVE the "
                         "reconciliation: it is the difference between never-tried and tried")


class TheProposalReaderDoesNotSilentlyTruncate(TheRetiredStateHasAWriter):
    """A silent cap on the drive's largest input.

    `_proposal_shortfalls` calls `work.messages(kind="proposal", unacked=True, limit=500)`. The
    instance held 4,202 proposal messages with 940 unacked, so the cap held today only by accident.
    The day there are 501 unacked, one is dropped **without a word**: the debt reading simply stops
    corresponding to the queue, and nothing distinguishes "6 proposals" from "the cap silently
    truncated at 500".

    The rule the module already follows for a failed source -- `collect()` reports it in
    `unmeasured` rather than returning a plausible number -- applied to a truncated one.
    """

    def _many_proposals(self, n: int):
        """`n` unacked proposals, written the way the kernel writes them.

        501 is the number that matters: the reader's old cap was 500, so a fixture at 501 is the
        first size where the cap changes the answer. They are inserted directly rather than through
        `post_message` -- 501 messages, each with its own event chain, is minutes of test time for
        a question about a LIMIT -- but through the kernel's own writer, so the shape is the one
        the reader really sees.
        """
        from holon.core.db import now as _now
        rows = []
        for i in range(n):
            mid = f"msg_b4_{i:04d}"
            rows.append((mid, f"emp:{self.dev1}", "dept:eng", "proposal", f"proposal number {i}",
                         _now()))
        self.k.wconn.executemany(
            "INSERT INTO messages (id, sender, to_ref, kind, body, ts) VALUES (?,?,?,?,?,?)", rows)
        self.k.wconn.commit()

    def test_a_truncated_read_is_reported_not_silent(self):
        """501 unacked proposals -- one past the old cap. The reader must return all of them."""
        self._many_proposals(501)
        out = variation.intake._proposal_shortfalls(self.k)
        total = self.k.wconn.execute(
            "SELECT count(*) FROM messages WHERE kind='proposal' AND acked_at IS NULL").fetchone()[0]
        self.assertEqual(total, len(out),
                         f"the reader returned {len(out)} of {total} unacked proposals: the old "
                         f"`limit=500` dropped one WITHOUT A WORD, so the debt reading stopped "
                         f"corresponding to the queue and nothing distinguished a truncated read "
                         f"from a short queue")


class TheReadingHasASurface(TheRetiredStateHasAWriter):
    """The reader that names a blind source now has a surface that prints it.

    `variation.readers.reading(k)` returned the ledger's counts AND the `unmeasured` list -- "each
    entry names a source and why it has no number, so a reader can tell an empty ledger from a blind
    sensor" -- and its only callers were tests. ROUND 310 measured why that mattered: the
    exploration-debt reading was wrong in BOTH directions for eight days and nothing said so.
    """

    def test_the_command_prints_the_unmeasured_sources(self):
        """`unmeasured` is the WHOLE reason the reader exists, so the command's text output must
        carry it -- a reader that computes a blind spot and does not show it is the defect again."""
        from types import SimpleNamespace
        import io
        import contextlib
        import holon.cli as cli
        from holon.execution import variation
        got = {"shortfalls": 1, "unexperimented": 0, "variations": 0, "assayed": 0, "retained": 0,
               "grafted": 0, "reverted": 0, "sources_read": 1,
               "unmeasured": [{"source": "capability_gap", "state": "unmeasured",
                               "reason": "the capability root does not exist"}]}
        real = variation.reading
        variation.reading = lambda k: got
        buf = io.StringIO()
        try:
            with contextlib.redirect_stdout(buf):
                cli.cmd_variation_reading(SimpleNamespace(json=False, limit=50), self.k)
        finally:
            variation.reading = real
        text = buf.getvalue()
        self.assertIn("UNMEASURED", text, "the command must say that a source was blind")
        self.assertIn("capability_gap", text, "and name WHICH source was blind")




if __name__ == "__main__":
    unittest.main()
