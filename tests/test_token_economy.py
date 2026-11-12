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

from tests.helpers import JD, KernelCase


class TokenEconomy(KernelCase):
    pipeline = '[pipeline]\nresearch = "never"\nshape = "never"\n[healing]\ndoctor_every_min = 0\n'

    def setUp(self):
        super().setUp()
        o = self.k.org
        o.create_dept("ops", "Operations", "Run things")
        self.lead = o.hire(name="Lu", title="Head of Ops", dept="ops", job_description=JD, slot="lead",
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
        return [t for t in self.k.work.list(kind="work", limit=200)
                if t["task_class"] == "retro" and t["title"].startswith("Department retro")]


class BreachMakesTheRetroDue(TokenEconomy):
    def test_a_breach_opens_a_retro_even_with_no_proposals(self):
        """The sensor has to reach the actuator, or it is decoration."""
        self.k.config["metrics"]["min_samples"] = 2
        self.reject_twice()
        self.assertTrue(self.k._metric_breaches(self.dept), "the breach is detected")
        retro = [x for x in self.k.tick()["triggered"] if "dept_retro" in x]
        self.assertEqual(len(retro), 1, "one department, one retro")
        self.assertEqual(retro[0]["proposals"], 0, "no proposal was needed")
        self.assertIn("rejection_rate 1.0 is above 0.5 over 2",
                      self.k.work.get(retro[0]["dept_retro"])["intent"])

    def test_a_breach_opens_a_SECOND_retro_once_its_cadence_passes(self):
        """The defect: the breach bypassed only the proposals gate, so the due condition never saw it.

        The first retro is created because `last is None` makes it due. It closes. The department
        is still out of bounds — and it got no second retro for up to `dept_retro_days`.

        The second retro waits for the BREACH cadence, not the weekly one: a department out of
        bounds is reviewed within the day. That is what makes the fix a fix and not a gap — and
        it is also why a breach that persists cannot open a retro on every tick.
        """
        self.k.config["metrics"]["min_samples"] = 2
        self.reject_twice()
        first = [x for x in self.k.tick()["triggered"] if "dept_retro" in x]
        self.assertEqual(len(first), 1, first)
        self.k.work.cancel(self.retros()[0]["id"], "the retro is done")
        # the department's metrics are still past the bound
        self.assertTrue(self.k._metric_breaches(self.dept), "the breach survives the retro")
        # ... but the breach's own cadence has not passed, so no second retro yet
        self.assertEqual([x for x in self.k.tick()["triggered"] if "dept_retro" in x], [],
                         "the breach cadence has not passed")
        # let it pass, and the second retro is due
        self.k.config["cadence"]["dept_retro_breach_days"] = 0
        second = [x for x in self.k.tick()["triggered"] if "dept_retro" in x]
        self.assertTrue(second, "a department still out of bounds gets another retro")
        self.assertIn("rejection_rate", self.k.work.get(second[0]["dept_retro"])["intent"])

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
            opened += len([x for x in self.k.tick()["triggered"] if "dept_retro" in x])
            for w in self.k.work.list(kind="work", limit=50):
                if w["task_class"] == "retro" and w["status"] == "open":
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
    def test_the_share_of_work_that_woke_a_body_is_measured(self):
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
        """The cheapest lane is the default, so a department that wakes a body for everything is
        out of bounds — and the bound is what makes that visible."""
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
