"""The lane ladder and the price of a body, pushed into every brief.

The audit finding this guards: the rule lived in BYLAWS §10 and in the kernel's grading, and
reached no agent. Zero of eleven skills and zero of seven briefs mentioned token cost, the lane
ladder, or the deterministic-first rule — and the 173K figure was in a kernel comment and one
grade-reason string that only a plan with DICT steps could reach, while the plan brief teaches
prose strings. The knowledge existed only for people who read the source.

So it is rendered into every stage's brief: one place, every stage, the place a body actually
reads. (BYLAWS §10; the same figure `complexity_floor` prices an `agent` step at.)
"""

from tests.helpers import KernelCase


class TheBriefCarriesTheCostRule(KernelCase):
    def test_every_stage_brief_carries_the_lane_ladder_and_the_price(self):
        """One copy, every stage. A body that reads its brief knows what it costs to be here."""
        plan_work = self.add("Plan the thing", dept="eng", task_class="ops", risk="low")
        c = self.k.claim("plan", self.hod, task_id=self.k.work.latest(plan_work["id"], "plan")["id"])
        plan_text = (c.brief_dir / "BRIEF.md").read_text()

        exec_work = self.add("Build the thing", dept="eng", task_class="ops", risk="low")
        self.plan_and_approve(exec_work, planner=self.hod, assignee=self.dev1, writes=[])
        c = self.k.claim("execute", self.dev1, task_id=self.k.work.latest(exec_work["id"], "execute")["id"])
        exec_text = (c.brief_dir / "BRIEF.md").read_text()

        for stage, text in (("plan", plan_text), ("execute", exec_text)):
            self.assertIn("What a body costs", text, f"the {stage} brief has no cost section")
            self.assertIn("173K", text, f"the {stage} brief does not name the measured cost")
            for lane in ("script", "fast", "full"):
                self.assertIn(f"**{lane}**", text, f"the {stage} brief does not name the {lane} lane")
            self.assertIn("holon task script", text,
                          f"the {stage} brief does not name the action a body can take")
        self.assertNotEqual(plan_text, exec_text, "each stage has its own brief")

    def test_the_rule_is_stated_once_not_copied_into_every_skill(self):
        """The kernel states it, once, where it is read. The distribution's lint says so."""
        from holon.execution import briefs
        self.assertIn("173K", briefs.LANES)
        # and it is not a per-brief copy: the string lives in briefs.py and is rendered at runtime
        self.assertEqual(briefs.LANES.count("173K"), 1)

    def test_the_brief_names_the_metric_the_department_can_check(self):
        """The rule is only actionable if the body can see the department's own numbers."""
        w = self.add("Build the thing", dept="eng", task_class="ops", risk="low")
        c = self.k.claim("plan", self.hod, task_id=self.k.work.latest(w["id"], "plan")["id"])
        text = (c.brief_dir / "BRIEF.md").read_text()
        self.assertIn("holon metrics --dept", text,
                      "the brief names where the department's own cost numbers live")
        self.assertIn("cost per verified result", text)
