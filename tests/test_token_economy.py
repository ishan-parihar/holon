"""The token economy, bounded: a breach must make the department retro due.

Two defects, one mechanism:

- the breach was computed every tick and then **dropped**. It bypassed only the *proposals* gate,
  so after the department's first retro a 100% rejection rate produced no second one for up to
  `dept_retro_days`. The ledger's guard for this never had a prior retro in its fixture, so
  `last is None → due=True` masked it.

- the economy was **measured and never bounded**. `metrics()` computed `cost_per_verified_result`
  and `work_by_lane`, and `[metrics]` had no bound on either, so `_metric_breaches` could never
  fire on cost or on lane mix. The numbers reached the CLI text and the dashboard and nothing else.

BYLAWS §6: `agent_share_max`, `cost_per_verified_result_max`, `repeat_count_max`.
"""

from pathlib import Path

from tests.helpers import JD, KernelCase


class TokenEconomy(KernelCase):
    # `allow_unisolated_exec`: this fixture EXECUTES work, and `run_checks` refuses a `[checks]`
    # command when the isolation boundary is absent (correctly -- it would run as the Chair). A
    # scratch home has no boundary by construction, so the honest posture for a test is the one the
    # error message names: run unisolated DELIBERATELY. Measured 2026-11-23: 4 errors in this module
    # and 2 in test_autonomy_and_skills were all this one line, and the suite's red profile then read
    # as "environmental" for two rounds.
    pipeline = ('[pipeline]\nresearch = "never"\nshape = "never"\n'
                '[healing]\ndoctor_every_min = 0\nlint_every_min = 0\n'
                'allow_unisolated_exec = true\n')

    def setUp(self):
        super().setUp()
        o = self.k.org
        o.create_dept("ops", "Operations", "Run things")
        # G0 split one stage name into two queues: `retro` is failure analysis, `repair` is
        # remediation of a deficiency. A department that reviews its own numbers performs BOTH, and a
        # fixture whose head performs only one of them cannot claim the other.
        # the steward role performs BOTH follow-up queues after G0 (`retro` = failure analysis,
        # `repair` = remediation), so a steward is the one hire that can drain either
        self.lead = o.hire(name="Lu", title="Head of Ops", dept="ops", job_description=JD,
                           roles=["steward"],
                           driver="fake", reason="r", status="active")["id"]
        self.maker = o.hire(name="Mo", title="Ops engineer", dept="ops", job_description=JD, slot="maker",
                            driver="fake", reason="r", status="active")["id"]
        self.dept = "ops"

    def reject_twice(self):
        """Two rejections: the repo's own rule is that one is feedback and two are a pattern."""
        t = self.add("Tune alerts", dept="ops", task_class="alerts")
        self.k.reject(self.plan(t, planner=self.maker)["id"], "too broad")
        t2 = self.add("Tune alerts again", dept="ops", task_class="alerts")
        self.k.reject(self.plan(t2, planner=self.maker)["id"], "still too broad")

    def retros(self):
        """The department's review work. Named `retros` because that is what it was; since G0 it is
        a `repair` -- remediation of a deficiency -- and `retro` is the failure-analysis queue."""
        return [t for t in self.k.work.list(kind="work", limit=200)
                if t["task_class"] == "repair" and t["title"].startswith("Department repair")]


class ARetroGetsItsNumbers(TokenEconomy):
    """The review is TOLD to review the department's numbers, and it cannot fetch them.

    A retro stage is observe posture: its fence is 31 POSIX read tools with no `holon` in it, so
    the intent's "review the department's metrics (`holon metrics --dept <slug>`)" was a brief the
    body could not obey -- and a refusal on an otherwise successful run is turned into BLOCKERS,
    so the retro that followed its own protocol was sent back for rework for following it.

    The numbers travel with the brief now: the same fact the kernel computed to decide the review
    was due.
    """

    def _open_retro(self):
        for i in range(5):
            self.k.work._message(f"emp_body{i}", "turn the digest into a command",
                                 f"dept:{self.dept}", kind="proposal")
        out = self.k._department_retros()
        rows = self.retros()
        self.assertEqual(len(rows), 1, f"the retro was not opened: {out}")
        return rows[0]

    def test_the_retro_intent_names_no_command_the_body_cannot_run(self):
        w = self._open_retro()
        self.assertNotIn("holon metrics", w["intent"],
                         "the intent sends an observe-stage body to a command its fence does not allow")
        self.assertIn("your brief", w["intent"], w["intent"])

    def test_the_retro_brief_carries_the_departments_numbers(self):
        w = self._open_retro()
        stage = self.k.work.stages(w["id"], "repair")[0]
        steward = next(e["id"] for e in self.k.org.employees(self.k.org.dept(self.dept)["id"])
                       if "repair" in e["stages"])
        run = self.k.claim("repair", steward)
        self.assertIsNotNone(run, "the repair stage is claimable by the department's steward")
        md = (self.home.run_dir(run.run["id"]) / "context.md").read_text()
        for name in ("first_pass_rate", "agent_share", "repeat_count"):
            self.assertIn(name, md, f"the brief the review reads does not carry {name}")


class BreachMakesTheRetroDue(TokenEconomy):
    def test_a_breach_opens_a_retro_even_with_no_proposals(self):
        """The sensor has to reach the actuator, or it is decoration."""
        self.k.config["metrics"]["min_samples"] = 2
        self.reject_twice()
        self.assertTrue(self.k._metric_breaches(self.dept), "the breach is detected")
        retro = [x for x in self.k.tick()["triggered"] if "dept_repair" in x]
        self.assertEqual(len(retro), 1, "one department, one retro")
        self.assertEqual(retro[0]["proposals"], 0, "no proposal was needed")
        self.assertIn("rejection_rate 1.0 is above 0.5 over 2",
                      self.k.work.get(retro[0]["dept_repair"])["intent"])

    def test_a_breach_opens_a_SECOND_retro_once_its_cadence_passes(self):
        """The defect: the breach bypassed only the proposals gate, so the due condition never saw it.

        The first retro is created because `last is None` makes it due. It closes. The department
        is still out of bounds — and it got no second retro for up to `dept_retro_days`.

        The second retro waits for the BREACH cadence, not the weekly one: a department out of
        bounds is reviewed within the day. That is what makes the fix a fix and not a gap — and
        it is also why a breach that persists cannot open a retro on every tick.

        It also needs NEW evidence: a review is opened by what changed since the last one.
        Measured 2026-11-13: the breach was read over the whole thirty-day window, so a
        department that had been reviewed and had not moved was reviewed AGAIN, every day, for a
        month -- thirty retros saying the same thing. So this fixture rejects twice more after
        the first retro, and the guard beside it covers the case where nothing changed.
        """
        self.k.config["metrics"]["min_samples"] = 2
        self.reject_twice()
        first = [x for x in self.k.tick()["triggered"] if "dept_repair" in x]
        self.assertEqual(len(first), 1, first)
        self.k.work.cancel(self.retros()[0]["id"], "the retro is done")
        # the department's metrics are still past the bound
        self.assertTrue(self.k._metric_breaches(self.dept), "the breach survives the retro")
        # ... and something has happened since the review
        self.reject_twice()
        # ... but the breach's own cadence has not passed, so no second retro yet
        self.assertEqual([x for x in self.k.tick()["triggered"] if "dept_repair" in x], [],
                         "the breach cadence has not passed")
        # let it pass, and the second retro is due
        self.k.config["cadence"]["dept_retro_breach_days"] = 0
        second = [x for x in self.k.tick()["triggered"] if "dept_repair" in x]
        self.assertTrue(second, "a department still out of bounds gets another retro")
        self.assertIn("rejection_rate", self.k.work.get(second[0]["dept_repair"])["intent"])

    def test_a_department_that_was_reviewed_and_did_not_move_is_not_reviewed_again(self):
        """The loop's largest line item, measured.

        Measured 2026-11-13: a department with a 100% rejection rate opened a retro EVERY DAY
        for a month -- thirty retros, ~5.2M tokens at the measured price of a body run -- and
        every one of them said the same thing, because the breach was read over the whole
        thirty-day window and the department had not moved. A review asks "what changed?"; when
        nothing changed, the kernel says so on the review's own trail, which is free.

        The clock is not what stops it here: the breach cadence is 0, so only the evidence can.
        """
        self.k.config["metrics"]["min_samples"] = 2
        self.reject_twice()
        first = [x for x in self.k.tick()["triggered"] if "dept_repair" in x]
        self.assertEqual(len(first), 1, first)
        self.k.work.cancel(self.retros()[0]["id"], "the retro is done")
        self.k.config["cadence"]["dept_retro_breach_days"] = 0
        again = [x for x in self.k.tick()["triggered"] if "dept_repair" in x]
        self.assertEqual(again, [],
                         "a department that was reviewed and did not move is reviewed again, "
                         "and every review says the same thing")
        self.assertEqual(len(self.retros()), 1, "the department has had one review, not two")
        # and the fact that it is STILL out of bounds is on the record, for free
        self.assertTrue(self.k._metric_breaches(self.dept),
                        "the department must still read as out of bounds: the review did not "
                        "change the number, and the number must not pretend it did")

    def test_a_persistent_breach_does_not_open_a_retro_on_every_tick(self):
        """The loop this could have become.

        A breach makes the retro due. If it also bypassed the CLOCK, a department whose metric
        stays past its bound would get a retro on every heartbeat — and a retro is work with a
        body behind it, so the loop would spend the very tokens the discipline exists to save.
        """
        self.k.config["metrics"]["min_samples"] = 2
        self.reject_twice()
        self.assertTrue(self.k._metric_breaches(self.dept), "the breach is detected")
        opened = 0
        for _ in range(5):
            opened += len([x for x in self.k.tick()["triggered"] if "dept_repair" in x])
            for w in self.k.work.list(kind="work", limit=50):
                if w["task_class"] == "repair" and w["status"] == "open":
                    self.k.work.cancel(w["id"], "reviewed")
        self.assertEqual(opened, 1, "a persistent breach opens one retro, then waits for its cadence")
        self.assertEqual(len(self.retros()), 1)

    def test_the_breach_cadence_is_its_own_and_shorter(self):
        """A department out of bounds is reviewed within the day, not in seven — and the knob is
        named, because a loop that spends a body a tick is the cost this change exists to stop."""
        c = self.k.config["cadence"]
        self.assertIn("dept_retro_breach_days", c)
        self.assertLess(c["dept_retro_breach_days"], c["dept_retro_days"],
                        "the breach cadence must be shorter than the weekly one")

    def test_the_agent_share_bound_is_off_by_default(self):
        """The kernel has no opinion about what a department is FOR.

        A department whose work is judgement work legitimately runs near a 1.0 agent share, so a
        bound that fires there would be a false alarm on almost every real department — and an
        alarm that cries wolf is an alarm nobody reads. The metric is measured and shown; the
        bound is the operator's dial.
        """
        self.assertEqual(self.k.config["metrics"]["agent_share_max"], 1.0,
                         "1.0 is the off value for a _max rate bound (BYLAWS §6)")


class TheEconomyIsBounded(TokenEconomy):
    def test_the_share_of_work_in_a_body_waking_lane_is_measured(self):
        self.add("a thing", dept="ops", lane="full")
        m = self.k.metrics(self.dept)
        self.assertEqual(m["work_by_lane"], {"full": 1})
        self.assertEqual(m["agent_share"]["value"], 1.0, "every work woke a body")
        self.assertEqual(m["agent_share"]["n"], 1)
        self.assertEqual(m["agent_share"]["counter"], "first_pass_rate",
                         "every metric is paired with its counter-metric")

    def test_a_script_lane_lowers_the_share(self):
        self.add("a thing", dept="ops", lane="full")
        r = self.k.add_script_work("a scripted thing", "count the lines", "wc -l < in.txt", dept="ops",
                                   workdir=str(self.tmp / "work"))
        self.assertEqual(self.k.work.get(r["work"]["id"])["lane"], "script")
        m = self.k.metrics(self.dept)
        self.assertEqual(m["agent_share"]["value"], 0.5, "half the work was token-less")

    def test_a_body_waking_department_is_out_of_bounds_on_its_agent_share(self):
        """The kernel does not know what a department is FOR, so the bound is the operator's dial —
        but when it is set, a department that wakes a body for everything is out of bounds, and
        the bound is what makes that visible."""
        self.add("a thing", dept="ops", lane="full")
        self.k.config["metrics"]["agent_share_max"] = 0.5
        self.k.config["metrics"]["min_samples"] = 1
        self.assertTrue(any("agent_share" in b for b in self.k._metric_breaches(self.dept)),
                        self.k._metric_breaches(self.dept))

    def test_the_cost_of_a_verified_result_is_bounded(self):
        """The metric existed; the bound did not, so `_metric_breaches` could never fire on it."""
        self.assertIn("cost_per_verified_result", self.k.metrics(self.dept))
        self.assertIn("n", self.k.metrics(self.dept)["cost_per_verified_result"],
                      "a bound needs a sample count")
        self.k.config["metrics"]["cost_per_verified_result_max"] = 0.0
        self.k.config["metrics"]["min_samples"] = 1
        self.assertEqual(self.k._metric_breaches(self.dept), [],
                         "an empty sample is not a breach")

    def test_repetition_is_measured_as_the_most_frequent_body_waking_kind_of_job(self):
        """A rate would be wrong: "results per body" reads a small team as repetitive. The question
        is whether the SAME KIND of job keeps coming back."""
        for i in range(3):
            self.add(f"digest {i}", dept="ops", lane="full", task_class="digest")
        self.add("a one-off", dept="ops", lane="full", task_class="research")
        m = self.k.metrics(self.dept)
        self.assertEqual(m["repeat_count"]["value"], 3)
        self.assertEqual(m["repeat_count"]["task_class"], "digest")
        self.assertEqual(m["repeat_count"]["counter"], "first_pass_rate")

    def test_the_cost_metric_counts_the_results_the_script_lane_produced(self):
        """The number the discipline exists to move must move when a job is automated.

        Measured 2026-11-13: the denominator was `verified=1` only, and a script's result is
        trusted by its CHECKS (the token-less lane never wakes a verifier, so `verified` stays
        NULL for it) -- so a department whose work had moved to the script lane read `None`, and
        adding script works to a department left the metric at exactly the same value.
        """
        (self.tmp / "work").mkdir(exist_ok=True)
        for i in range(3):
            r = self.k.add_script_work(f"digest {i}", "count the lines", "echo hi", dept="ops",
                                       workdir=str(self.tmp / "work"))
            self.k.work.decide(r["approval"]["id"], "approve", "fine")
            self.k.tick(foreground=True)
        # Price ONE of the three runs. A department where no run carries a cost has a blind
        # sensor, and the metric says so (value None) rather than reading 0.0 as "free" -- the
        # live instance read 0.0 with 0 of 530 runs priced. With one price, the arithmetic is the
        # test: the script lane's results are in the DENOMINATOR, so the number falls.
        from holon.core.db import write_txn
        with write_txn(self.k.wconn):
            self.k.wconn.execute("UPDATE runs SET cost=0.30 WHERE id=(SELECT id FROM runs LIMIT 1)")
        c = self.k.metrics(self.dept)["cost_per_verified_result"]
        self.assertIsNotNone(c["value"], "a priced department has a sample: the number is real")
        self.assertEqual(c["n"], 3, f"the script lane's results are not counted: {c}")
        self.assertEqual(c["value"], 0.1,
                         f"0.30 over three results is 0.10, and a token-less result is not free in "
                         f"the metric: {c}")
        self.assertEqual(c["unpriced_runs"], 2, f"the unpriced runs are counted apart: {c}")

    def test_a_script_is_not_a_repetition(self):
        """A scripted job repeated many times is the system working, not a body doing a script's job."""
        for i in range(3):
            self.k.add_script_work(f"digest {i}", "count the lines", "wc -l < in.txt", dept="ops",
                                   workdir=str(self.tmp / "work"))
        m = self.k.metrics(self.dept)
        self.assertEqual(m["repeat_count"]["value"], 0, "nothing woke a body")
        self.assertEqual(m["agent_share"]["value"], 0.0)

    def test_the_three_new_bounds_are_readable_from_the_config(self):
        c = self.k.config["metrics"]
        for key in ("agent_share_max", "cost_per_verified_result_max", "repeat_count_max"):
            self.assertIn(key, c, "a bound the kernel reads must exist")
            self.assertIsInstance(c[key], (int, float))


class TheBoundsAreSafe(TokenEconomy):
    """The red-team pass on the bounds themselves: each of these was a live defect."""

    def test_a_bound_naming_something_that_is_not_a_metric_never_kills_the_heartbeat(self):
        """`load_config` merges any key from holon.toml without validating it, and lint only
        warns. A plausible line — bounding a metric the kernel already displays — used to raise
        KeyError inside `_metric_breaches` and kill the tick: no dispatch, no retros, no
        incidents, no backup."""
        for key in ("gate_latency_h_max", "research_reuse_max", "work_by_lane_max", "backlog_max",
                    "cycle_time_h_by_stage_max", "totally_made_up_max"):
            self.k.config["metrics"][key] = 1.0
            self.assertEqual(self.k._metric_breaches(self.dept), [],
                             f"a bound naming {key} must be skipped, not raise")
            del self.k.config["metrics"][key]

    def test_the_heartbeat_survives_a_bound_the_kernel_cannot_read(self):
        """The same thing, through the tick: the heartbeat is the thing that must not die."""
        self.k.config["metrics"]["gate_latency_h_max"] = 24.0
        out = self.k.tick()
        self.assertIn("triggered", out, "the tick completed")

    def test_the_cost_bound_is_off_by_default(self):
        """The kernel does not know the price of a body run on this instance's model, so it cannot
        pick a ceiling. And a live $1.00 bound is below the cost of ONE ordinary full-lane
        pipeline (three body runs over one verified result), so every frontier-priced model
        breached on its first piece of work."""
        self.assertEqual(self.k.config["metrics"]["cost_per_verified_result_max"], 0,
                         "0 is the repo's no-cap value for a maximum")
        self.k.config["metrics"]["cost_per_verified_result_max"] = 0.0
        self.k.config["metrics"]["min_samples"] = 1
        self.assertEqual(self.k._metric_breaches(self.dept), [], "a bound of 0 is off, not live")

    def test_an_operations_own_firings_are_not_repetition(self):
        """An operation's firings share the operation's task class by construction, so an hourly
        operation looks like 24 repeats a day — and the answer to an operation that fires all day
        is to move ITS lane to script, not to open a retro about it every day."""
        for i in range(31):
            self.k.work._add_work(f"Tick {i}", "an operation firing", dept="ops",
                                   task_class="inbox-check", lane="fast", expand=False,
                                   source="schedule")
        m = self.k.metrics(self.dept)
        self.assertEqual(m["repeat_count"]["value"], 0,
                         "an operation's firings are the operation's, not the department's repetition")
        self.assertEqual(m["agent_share"]["value"], 1.0, "the firings still count towards the lane mix")

    def test_the_kernels_own_work_is_not_the_departments_repetition(self):
        """The loop that detects repetition must not be charged with its own.

        An incident work carries the task class of the job it is investigating, so every incident
        the kernel opened counted as another instance of that class. Measured live (2026-11-13):
        `repeat_count` read 845 and the class it named was `incident` -- the kernel's own
        machinery, and the one class a steward must never be told to turn into a command.
        """
        for i in range(31):
            self.k.work._add_work(f"Incident: runs keep failing on job {i}", "why it fails",
                                   dept="ops", task_class="incident", lane="full", expand=False,
                                   source="kernel")
        m = self.k.metrics(self.dept)
        self.assertEqual(m["repeat_count"]["value"], 0,
                         "the kernel's own incident work is not the department's repetition")
        self.assertEqual(m["agent_share"]["value"], 1.0,
                         "the incidents still count towards the lane mix: they ARE body work")

    def test_the_breach_names_the_task_class_a_steward_needs(self):
        """BYLAWS §6 says the retro is told the task class, so the steward can draft the command
        that replaces the repetition. The metric carried it; the message dropped it."""
        for i in range(31):
            self.add(f"digest {i}", dept="ops", lane="full", task_class="digest")
        self.k.config["metrics"]["min_samples"] = 1
        breaches = self.k._metric_breaches(self.dept)
        self.assertTrue(any("digest" in b for b in breaches), breaches)

    def test_the_agent_share_bound_is_not_a_live_alarm(self):
        """The kernel has no opinion about what a department is FOR. A judgement department
        legitimately runs near a 1.0 agent share, so a live bound there is a false alarm on
        almost every real department — and an alarm that cries wolf is an alarm nobody reads."""
        self.assertGreaterEqual(self.k.config["metrics"]["agent_share_max"], 1.0)

    def test_the_two_measurements_the_kernel_cannot_price_are_off_and_one_is_not(self):
        """What the kernel can bound without knowing the price: repetition. What it cannot: the
        share of work that wakes a body, and the money."""
        c = self.k.config["metrics"]
        self.assertEqual(c["agent_share_max"], 1.0)
        self.assertEqual(c["cost_per_verified_result_max"], 0)
        self.assertGreater(c["repeat_count_max"], 0, "repetition is the one the kernel can price")

    def test_the_breach_prints_its_counter_metric(self):
        """The pairing is a LABEL the breach prints beside the number, so the reader sees the
        value and the cost together. It is not a gate, and the docs no longer claim it is."""
        for i in range(31):
            self.add(f"digest {i}", dept="ops", lane="full", task_class="digest")
        self.k.config["metrics"]["min_samples"] = 1
        breaches = self.k._metric_breaches(self.dept)
        self.assertTrue(any("counter-metric first_pass_rate is" in b for b in breaches), breaches)

    def test_no_doc_claims_the_cheapest_lane_is_the_default(self):
        """The default lane is `full` — the MOST expensive — so the kernel does not default to the
        cheapest one. The claim appeared in BYLAWS, in every brief and in a config comment, and a
        whole cost argument rested on it."""
        repo = Path(__file__).resolve().parents[1]
        # the claim is banned in ANY phrasing, because the sentence can be rewritten
        banned = ("cheapest lane is the default", "cheapest lane that does the job is the default",
                  "the default lane is the cheapest", "defaults to the cheapest lane",
                  "default is the cheapest")
        for rel in ("docs/BYLAWS.md", "holon/execution/briefs.py", "holon/execution/service.py",
                    "holon/skills/holon-operator/SKILL.md", "docs/INTENT.md", "docs/COMMANDS.md",
                    "README.md"):
            text = (repo / rel).read_text().lower()
            for claim in banned:
                self.assertNotIn(claim, text, f"{rel} claims {claim!r}: the default lane is full")
        # W1-3: `holon/cli.py` became the `holon/cli/` package on 2026-12-04; the claim is
        # banned in each of its modules for the same reason.
        for py in sorted((repo / "holon" / "cli").glob("*.py")):
            text = py.read_text().lower()
            for claim in banned:
                self.assertNotIn(claim, text, f"{py} claims {claim!r}: the default lane is full")

    def test_no_doc_leaves_the_default_lane_implicit(self):
        """The opposite half of that guard: a doc that says "work runs cheapest-first" and stops
        tells a reader the kernel picks the cheapest lane, and it does not -- it defaults to `full`.
        Every doc that carries the ladder names the default beside it.
        """
        repo = Path(__file__).resolve().parents[1]
        for rel in ("README.md", "docs/BYLAWS.md", "docs/INTENT.md", "docs/COMMANDS.md"):
            text = (repo / rel).read_text()
            low = text.lower()
            at = min((low.find(m) for m in ("cheapest-first", "cheapest first", "cheapest one that does the job")
                      if low.find(m) >= 0), default=-1)
            if at < 0:
                continue
            window = low[at:at + 900]
            self.assertIn("no decision model", window,
                          f"{rel} carries the lane ladder without saying what happens with no decision "
                          f"model configured -- the kernel defaults to `full`, and a reader who is not told "
                          f"that reads the ladder as a promise the code does not keep")

    def test_the_lane_the_kernel_actually_defaults_to_is_full(self):
        """The claim above is only worth making if it is true that the default is not the
        cheapest — so this reads the default out of the code rather than asserting a memory."""
        import inspect
        from holon.execution.work import Work
        src = inspect.getsource(Work._add_work)
        self.assertIn('lane="full"', src, "ordinary work starts in the most expensive lane")

    def test_the_lane_mix_and_the_repetition_count_come_from_one_pass(self):
        """`_department_retros` calls `metrics(dept)` for EVERY department on EVERY tick. A second
        full scan of `tasks` cost +12.8% per department per heartbeat (measured on a 60k-work
        synthetic instance), and the two numbers are the same rows read two ways."""
        seen = []
        self.k.wconn.set_trace_callback(lambda s: seen.append(s))
        self.k.metrics(self.dept)
        groups = [s for s in seen if "FROM tasks" in s and "GROUP BY" in s]
        self.assertEqual(len(groups), 1, f"one pass over the work, not two: {groups}")


class TheCostSensorSaysWhenItIsBlind(TokenEconomy):
    """A bound on a number nothing measures is a bound that cannot fire.

    Measured live (2026-11-13): **0 of 530 runs carried a cost** and 2 of 530 carried tokens, so
    `cost_per_verified_result` read 0.0 -- a number that reads as "free" and means "unmeasured".
    The metric now has no sample when nothing is priced, says how many runs were unpriced, and the
    doctor names a department whose runs are all unpriced.
    """

    def setUp(self):
        super().setUp()
        self.verifier = self.k.org.hire(name="Vi", title="Verifier", dept="ops", job_description=JD,
                                        roles=["verifier"], driver="fake", reason="r", status="active")["id"]

    def _executed(self, usage=None):
        """A whole pipeline: plan, execute, verify -- so the department HAS a result to divide by."""
        t = self.add("Do the thing", dept="ops", task_class="demo")
        self.plan_and_approve(t, planner=self.maker)
        c = self.k.claim("execute", self.maker)
        self.k.submit(c.run["id"], self.exec_env(usage=usage) if usage else self.exec_env())
        v = self.k.claim("verify", self.verifier, task_id=t["id"])
        self.assertIsNotNone(v, "the verify stage is claimable by the department's verifier")
        self.k.submit(v.run["id"], {"verdict": "pass", "note": "criteria met"})
        return t

    def test_a_department_with_no_priced_run_has_no_cost_sample(self):
        self._executed()
        m = self.k.metrics(self.dept)["cost_per_verified_result"]
        self.assertIsNone(m["value"],
                          "an unpriced department reads 0.0, which means 'free' and not 'unmeasured'")
        self.assertGreater(m["unpriced_runs"], 0, "the metric says how many runs carried no cost")

    def test_a_measured_run_the_harness_did_not_price_is_recorded_at_zero(self):
        """0.5: a run with a USAGE record but no `cost` is recorded at an explicit 0.0 -- the
        harness measured a body run and reported it free, so the bound has a sample. A run with no
        usage record at all (the no-usage case above) stays genuinely unpriced."""
        self._executed(usage={"tokens_in": 100, "tokens_out": 50})   # measured, no cost
        priced = self.k.wconn.execute(
            "SELECT count(*) FROM runs WHERE cost IS NOT NULL").fetchone()[0]
        self.assertGreater(priced, 0, "the measured-but-unpriced run carries an explicit 0.0")

    def test_a_priced_run_gives_the_metric_a_sample(self):
        self._executed(usage={"tokens_in": 100, "tokens_out": 50, "cost": 0.25})
        m = self.k.metrics(self.dept)["cost_per_verified_result"]
        self.assertIsNotNone(m["value"], "a priced run is a sample: the number is real")
        self.assertEqual(m["value"], 0.25, "the number is the price of the one verified result")
        total = self.k.wconn.execute("SELECT count(*) FROM runs").fetchone()[0]
        self.assertLess(m["unpriced_runs"], total,
                        "and the runs that carry no cost are counted apart from the ones that do")

    def test_the_doctor_names_a_department_whose_runs_are_all_unpriced(self):
        from holon.integrity import doctor
        self._executed()
        found = [f for f in doctor.run(self.k) if f["check"] == "metrics.unpriced"]
        self.assertTrue(found, "a department with no priced run is a blind sensor, and nobody is told")
        self.assertIn("dept:ops", found[0]["message"])


class TheLaneMixIsReported(TokenEconomy):
    """The lane mix is the one number that says how much of a department's work is token-less,
    and nothing printed it: `holon metrics` skipped every entry without a `value` key, so the
    number BYLAWS §10 promises was computed on every tick and read by nobody.

    And two averages carried no sample size, so an operator's bound on either was read, matched,
    and silently skipped -- `_metric_breaches` needs both `value` and `n`.
    """

    def _run(self, *args):
        from holon import cli
        import io
        from contextlib import redirect_stdout
        buf = io.StringIO()
        with redirect_stdout(buf):
            cli.main(["--home", str(self.home.root), *args])
        return buf.getvalue()

    def test_the_metrics_output_names_the_lane_mix(self):
        self.add("a body's work", dept="ops", lane="full", task_class="digest")
        out = self._run("metrics", "--dept", self.dept)
        self.assertIn("work by lane", out, f"the lane mix is not printed: {out}")
        self.assertIn("full=1", out, f"the mix does not name the lane and its count: {out}")

    def test_every_boundable_metric_carries_a_sample_size(self):
        m = self.k.metrics(self.dept)
        for name in ("gate_latency_h", "research_reuse"):
            self.assertIn("n", m[name], f"{name} has no sample size, so a bound on it is silently skipped")


class ABreachWithNoStewardStillSpeaks(TokenEconomy):
    """The sensor had exactly one actuator, and a department without a steward has none.

    `_metric_breaches` has one consumer, `_department_retros`, and that loop skipped every
    department where no employee performs the `retro` stage. So a department whose only employee is
    a maker, or whose steward is paused, could sit out of bounds forever while every surface read
    quiet. A breach with no steward is an incident -- the path doctor's own findings take -- and the
    department's trail says so for free.
    """

    def setUp(self):
        super().setUp()
        # a department whose only employee cannot perform the retro stage: the sensor runs, the
        # actuator does not exist
        self.k.org.create_dept("solo", "Solo", "One maker, no steward")
        self.k.org.hire(name="So", title="Maker", dept="solo", job_description=JD, slot="maker",
                        driver="fake", reason="r", status="active")
        self.solo = "solo"

    def test_a_breach_in_a_stewardless_department_opens_an_incident(self):
        for i in range(31):
            self.add(f"digest {i}", dept=self.solo, lane="full", task_class="digest")
        self.k.config["metrics"]["min_samples"] = 1
        out = self.k._department_retros()
        mine = [o for o in out if o["dept"] == self.solo]
        self.assertTrue(mine, f"the stewardless department was skipped entirely: {out}")
        self.assertTrue(mine[0].get("stewardless"), mine)
        incidents = [w for w in self.k.work.list(kind="work", limit=200)
                     if w["task_class"] == "incident" and "no steward" in w["title"]]
        self.assertTrue(incidents, "the breach with no actuator opened nothing at all")
        self.assertEqual(self.k.work.get(incidents[0]["id"])["status"], "open")

    def test_the_departments_own_trail_says_so(self):
        self.add("the last thing", dept=self.solo, lane="full", task_class="digest")
        for i in range(31):
            self.add(f"digest {i}", dept=self.solo, lane="full", task_class="digest")
        self.k.config["metrics"]["min_samples"] = 1
        self.k._department_retros()
        notes = [r["note"] for r in self.k.wconn.execute(
            "SELECT note FROM events WHERE entity='task' AND note LIKE '%no steward%'")]
        self.assertTrue(notes, "the department's trail does not say why nothing was reviewed")
        self.assertIn("repeat_count", notes[0], f"the note does not name the breach: {notes[0]}")


class TheZeroSentinelIsScopedToTheKeyThatDocumentsIt(KernelCase):
    """`0` is the repo's "no cap" value for a maximum — but only for a bound that is not a RATE.
    The sentinel was applied to every `_max`, which silently redefined the four rate bounds that
    came first: `rejection_rate_max = 0` is the real bound "no rejections allowed", and it read
    as "no bound at all".
    """

    def test_a_zero_cost_bound_is_off(self):
        """The dollar bound: `0` means no cap, as BYLAWS §6 documents."""
        self.k.config["metrics"]["cost_per_verified_result_max"] = 0
        self.assertEqual(self.k._metric_breaches("eng"), [],
                         "a cost bound of 0 is off: the kernel does not know the price of a body "
                         "run, so it cannot pick a ceiling")

    def test_a_zero_rate_bound_is_a_real_bound(self):
        """The rate bounds: `0` is the floor of the rate, so it is a bound, not an off switch."""
        self.k.config["metrics"]["rejection_rate_max"] = 0
        self.k.config["metrics"]["min_samples"] = 0
        # one rejected run out of one: the rate is 1.0, which is over a bound of 0
        self.k.metrics = lambda dept, days=30, since=None: {"rejection_rate": {"value": 1.0, "n": 1}}
        breaches = self.k._metric_breaches("eng")
        self.assertTrue(any("rejection" in b for b in breaches),
                        f"a rejection-rate bound of 0 read as OFF: {breaches}")
