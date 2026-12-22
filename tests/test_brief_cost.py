"""The lane ladder and the price of a body, pushed into every brief.

The audit finding this guards: the rule lived in BYLAWS §10 and in the kernel's grading, and
reached no agent. Zero of eleven skills and zero of seven briefs mentioned token cost, the lane
ladder, or the deterministic-first rule — and the 173K figure was in a kernel comment and one
grade-reason string that only a plan with DICT steps could reach, while the plan brief teaches
prose strings. The knowledge existed only for people who read the source.

So it is rendered into every stage's brief: one place, every stage, the place a body actually
reads. (BYLAWS §10; the same figure `complexity_floor` prices an `agent` step at.)
"""

import re
from pathlib import Path

from tests.helpers import JD, KernelCase


class TheBriefCarriesTheCostRule(KernelCase):
    def test_every_stage_brief_carries_the_lane_ladder_and_the_price(self):
        """One copy, every stage. A body that reads its brief knows what it costs to be here."""
        plan_work = self.add("Plan the thing", dept="eng", task_class="ops", risk="low")
        c = self.k.claim("plan", self.hod, task_id=self.k.work.latest(plan_work["id"], "plan")["id"])
        plan_text = (c.brief_dir / "BRIEF.md").read_text()

        # the plan claim above is still an open run on self.workdir — a workdir
        # is single-flight, so the second work gets its own tree
        build_dir = self.tmp / "build-work"; build_dir.mkdir()
        exec_work = self.add("Build the thing", dept="eng", task_class="ops", risk="low",
                             workdir=str(build_dir))
        self.plan_and_approve(exec_work, planner=self.hod, assignee=self.dev1, writes=[])
        c = self.k.claim("execute", self.dev1, task_id=self.k.work.latest(exec_work["id"], "execute")["id"])
        exec_text = (c.brief_dir / "BRIEF.md").read_text()

        for stage, text in (("plan", plan_text), ("execute", exec_text)):
            self.assertIn("What a body costs", text, f"the {stage} brief has no cost section")
            self.assertIn("173K", text, f"the {stage} brief does not name the measured cost")
            for lane in ("script", "fast", "full"):
                self.assertIn(f"**{lane}**", text, f"the {stage} brief does not name the {lane} lane")
            self.assertIn("proposals", text,
                          f"the {stage} brief does not name the action a body can take")
        self.assertNotEqual(plan_text, exec_text, "each stage has its own brief")

    def test_the_cost_section_names_no_command_a_body_cannot_run(self):
        """Six of the seven stages are observe posture, and their fence is 31 POSIX read tools —
        no `holon` at all. A brief that says "run `holon task script`" is a brief the body cannot
        obey: it is refused by the very harness that enforces the brief. So the brief names the
        ACTION (say so in your result) and the operator's skill names the command."""
        from holon.execution import briefs
        self.assertNotRegex(briefs.LANES, r"`holon[^`]*`",
                            "the brief's cost section names a command; at an observe stage the body "
                            "cannot run one, and the brief is where a body reads")
        # A code span that starts with a bare command word and carries arguments is a command,
        # whatever it is called: the fence ALLOWS `cat` and `grep`, so a rule that rejects only
        # `holon` let every readable command through.
        commands = [s_ for s_ in re.findall(r"`([^`]+)`", briefs.LANES)
                    if re.match(r"^[a-z][a-z0-9_.-]+\s+\S", s_)]
        self.assertEqual(commands, [],
                         f"the cost section prints a command with its arguments: {commands}. A body "
                         f"at an observe stage is told the ACTION; the command lives in the skill")
        # And no dangling fragment where an edit half-replaced a sentence: the guard above proved
        # its worth by catching one on its first run.
        self.assertNotRegex(briefs.LANES, r"\)\.\n+\d{4}-\d{2}-\d{2}\)\.",
                            "a date fragment is left dangling in the cost section: an edit replaced "
                            "part of the sentence and left the rest behind")

    def test_the_cost_section_a_body_reads_names_no_unrunnable_command(self):
        """The same rule, against the run's own fence, on the section this change owns.

        The brief's own "Rules" section names `holon --home … task show …`, which is the
        organization's read surface and is allowed; the cost section is where a body was being
        told to file and run commands, and at an observe stage the fence is 31 POSIX read tools.
        """
        import json
        import re
        plan_work = self.add("Plan the thing", dept="eng", task_class="ops", risk="low")
        c = self.k.claim("plan", self.hod, task_id=self.k.work.latest(plan_work["id"], "plan")["id"])
        text = (c.brief_dir / "BRIEF.md").read_text()
        section = text.split("## What a body costs", 1)[1].split("##", 1)[0]
        policy = json.loads((c.brief_dir / "policy.json").read_text())
        allowed = set(policy.get("commands") or [])
        self.assertFalse(allowed & {"holon"}, "this run's fence allows `holon`: the posture changed")
        for m in re.finditer(r"`(?:\$holon|holon) ([a-z][a-z0-9-]*(?: [a-z0-9-]+)*)", section):
            self.fail(f"the cost section names `{m.group(0)}`, which this run cannot execute")

    def test_the_rule_is_stated_once_not_copied_into_every_skill(self):
        """The kernel states it, once, where it is read. The distribution's lint says so."""
        from holon.execution import briefs
        self.assertIn("173K", briefs.LANES)
        # and it is not a per-brief copy: the string lives in briefs.py and is rendered at runtime
        self.assertEqual(briefs.LANES.count("173K"), 1)

    def test_the_brief_names_the_metric_the_department_is_measured_by(self):
        """The rule is only actionable if the body knows the numbers exist and what happens when
        they are out of bounds. It does not need to READ them — at an observe stage it cannot."""
        w = self.add("Build the thing", dept="eng", task_class="ops", risk="low")
        c = self.k.claim("plan", self.hod, task_id=self.k.work.latest(w["id"], "plan")["id"])
        text = (c.brief_dir / "BRIEF.md").read_text()
        self.assertIn("cost of one verified result", text,
                      "the brief does not name the number the department is measured by")
        self.assertIn("department retro", text,
                      "the brief does not say what happens when the department is out of bounds")


class TheRetroBriefTeachesTheCommandShapes(KernelCase):
    """The retro brief taught one action shape — title, intent, acceptance, task_class — and that
    shape lands at lane `full`: two to six bodies for work that should cost nothing. The kernel
    reads `cron`, `lane` and `command` off an action, and only two shapes produce a command:
    `"lane": "script"` with a `command`, or `cron` with a `command`. Neither was taught anywhere,
    so the one shape a steward could copy was the one that costs the most.

    The guard reads the brief and then the kernel: a brief that taught a shape the kernel ignores
    would pass the first half and fail the second.
    """

    BRIEF = Path(__file__).resolve().parents[1] / "holon" / "skills" / "holon-steward" / "briefs" / "retro.md"

    def test_the_retro_brief_teaches_the_command_shapes(self):
        text = self.BRIEF.read_text()
        for field in ('"lane": "script"', '"command"', '"cron"', '"title"', '"intent"'):
            self.assertIn(field, text, f"the retro brief does not show {field}")
        self.assertIn("`full`", text,
                      "the retro brief does not say where an action with no lane lands")

    def test_the_shape_the_retro_brief_teaches_is_the_shape_the_kernel_reads(self):
        steward = self.k.org.hire(name="Ed", title="Steward", dept="eng", job_description=JD,
                                  roles=["steward"], driver="fake", reason="capacity",
                                  status="active")["id"]
        eng = self.k.org.dept("eng")["id"]
        w = self.k.work.add_work("Department retro: the week", "retro the week", dept=eng,
                                 source="chair", requested_by="chair", task_class="retro")
        self.k.work.add_retro(w["id"], "a proposal arrived")
        c = self.k.claim("retro", steward)
        self.assertIsNotNone(c, "the retro stage should be claimable by the steward")
        out = self.k.submit(c.run["id"], {
            "summary": "the same job, by hand, every week",
            "cause": "the scan is deterministic and nobody said so",
            "actions": [
                {"title": "Count the inbox lines", "intent": "…", "lane": "script",
                 "command": "wc -l < inbox.txt"},
                {"title": "Tally the inbox kinds", "intent": "…", "cron": "0 9 * * 1",
                 "command": "sort inbox.txt | uniq -c"},
                {"title": "Write the weekly note", "intent": "…", "acceptance": "…",
                 "task_class": "improvement"}]})
        lanes = [self.k.work.get(i)["lane"] for i in out["created"]]
        self.assertEqual(lanes[0], "script",
                         f"the action the brief teaches did not land in the script lane: {lanes}")
        self.assertEqual(lanes[1], "full",
                         "the action with no lane is the one that costs bodies — the brief says so")
        self.assertEqual(len(out["operations"]), 1,
                         "the recurring action did not become an operation")
