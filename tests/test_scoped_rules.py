"""Scope-conditional rules (HOLON-MEM v2 G5; `2026-11-18-holon-mem-v2-grounded-upgrade-plan.md`).

Today the brief is the same for every stage of a task class, so a rule like "never modify
`migrations/`" lives in a skill's prose and is weighed probabilistically by whichever harness reads
it. A rule scoped to `execute` should reach an executor and not a researcher; one scoped to
`holon/execution/**` should reach only a brief that names a file under that path.

The globs are evaluated by the KERNEL, so every harness gets the same scoping with zero
adapter-specific syntax.
"""

import unittest

from tests.helpers import KernelCase


class TheMatcher(unittest.TestCase):
    def test_an_empty_glob_list_means_always(self):
        from holon.capabilities.memory import _matches

        self.assertTrue(_matches("[]", ["anything"]), "no scope is a rule for every brief")
        self.assertTrue(_matches("[]", []), "and it still applies when nothing is named")

    def test_a_stage_glob_matches_only_that_stage(self):
        from holon.capabilities.memory import _matches

        self.assertTrue(_matches('["execute"]', ["execute"]))
        self.assertFalse(_matches('["execute"]', ["research"]))

    def test_a_path_glob_reaches_a_file_under_it(self):
        from holon.capabilities.memory import _matches

        self.assertTrue(_matches('["holon/execution/**"]', ["holon/execution/service.py"]))
        # and the natural spelling of a relative path, which a task's prose would use
        self.assertTrue(_matches('["*/migrations/*"]', ["holon/migrations/work/0001_init.sql"]))
        self.assertFalse(_matches('["holon/execution/**"]', ["holon/capabilities/memory.py"]))

    def test_a_playbook_glob_matches_the_playbook_name(self):
        from holon.capabilities.memory import _matches

        self.assertTrue(_matches('["deploy"]', ["deploy"]))
        self.assertFalse(_matches('["deploy"]', ["research"]))


class TheRuleInABrief(KernelCase):
    """The end-to-end guard: a scoped rule appears where it applies and nowhere else."""

    def setUp(self):
        super().setUp()
        from holon.execution.service import KernelRules  # noqa: F401

        self.k.memory.rules_enabled = True
        from tests.helpers import JD

        self.employee = dict(self.k.org.employee(self.k.org.hire(
            name="Ex", title="Executor", dept="eng", job_description=JD, roles=["steward"],
            driver="fake", reason="the scoped-rule test", status="active")["id"]))

    def _task(self, *, stage, title, intent, acceptance=None, **kw):
        """A work node, then a real stage under it.

        Stages go through `Work._add_stage` rather than an UPDATE: the table's CHECK constraint
        requires a staged row to carry a staged status, and writing the column by hand is how a test
        ends up asserting against a row the kernel would never produce.
        """
        work = self.add(title=title, intent=intent, acceptance=acceptance, **kw)
        stage_row = self.k.work._add_stage(work, stage, [])
        return dict(self.k.wconn.execute("SELECT * FROM tasks WHERE id=?",
                                         (stage_row["id"],)).fetchone())

    def _brief(self, task):
        """A brief for a real employee: the memory sections are the employee's, and with no employee
        the builder renders the task and stops -- which is what made the first run of these tests
        pass vacuously for the two negative cases."""
        from holon.capabilities.context import compile_context

        return compile_context(self.k.home, self.k.work, self.k.memory, task["id"],
                               employee=self.employee)[0]

    def _rule(self, content, **scope):
        item = self.k.memory.add_item("dept:eng", "constraint", content, "g5:rule")
        return self.k.memory.add_scoped_rule(item["id"], **scope)

    def test_a_stage_scoped_rule_reaches_the_executor_and_not_the_researcher(self):
        rule = self._rule("never modify migrations/ without a new migration file",
                          stage_globs=["execute"])
        self.assertEqual(rule["stage_globs"], ["execute"])

        ex = self._brief(self._task(stage="execute", title="Change the schema",
                                    intent="add a column to items"))
        re_ = self._brief(self._task(stage="research", title="Look into the schema",
                                     intent="find where items is defined"))
        self.assertIn("Scoped rules for this task", ex)
        self.assertIn("never modify migrations/", ex)
        self.assertNotIn("Scoped rules for this task", re_,
                         "a rule scoped to execute must not reach a researcher")

    def test_a_path_scoped_rule_reaches_only_a_brief_that_names_the_path(self):
        self._rule("the work graph has exactly one writer",
                   path_globs=["holon/execution/**"])
        hits = self._brief(self._task(stage="execute", title="Fix service.py",
                                      intent="edit holon/execution/service.py so the claim is atomic"))
        miss = self._brief(self._task(stage="execute", title="Fix the docs",
                                      intent="edit README.md so the table renders"))
        self.assertIn("the work graph has exactly one writer", hits)
        self.assertNotIn("the work graph has exactly one writer", miss)

    def test_a_playbook_scoped_rule_reaches_only_that_playbook(self):
        self._rule("deploy needs a signed re-link first", playbook_globs=["deploy"])
        dep = self._task(stage="execute", title="Ship it", intent="run the deploy playbook",
                         task_class="deploy")
        other = self._task(stage="execute", title="Research it", intent="read the docs")
        self.assertIn("deploy needs a signed re-link first", self._brief(dep))
        self.assertNotIn("deploy needs a signed re-link first", self._brief(other))

    def test_the_rule_is_off_unless_the_flag_is_set(self):
        self._rule("a rule nobody should see", stage_globs=["execute"])
        self.k.memory.rules_enabled = False
        brief = self._brief(self._task(stage="execute", title="Do the thing", intent="execute it"))
        self.assertNotIn("Scoped rules for this task", brief,
                         "an unarmed mechanism must change nothing")

    def test_a_retired_rule_stops_matching(self):
        item = self.k.memory.add_item("dept:eng", "constraint", "a rule that will be retired",
                                      "g5:retire")
        self.k.memory.add_scoped_rule(item["id"], stage_globs=["execute"])
        self.k.memory.retire(item["id"])
        self.assertEqual(self.k.memory.matching_rules(stage="execute"), [],
                         "a retired rule is gone from every brief")

    def test_two_matching_rules_come_back_highest_priority_first(self):
        low = self.k.memory.add_item("dept:eng", "constraint", "the low priority rule", "g5:low")
        high = self.k.memory.add_item("dept:eng", "constraint", "the high priority rule", "g5:high")
        self.k.memory.add_scoped_rule(low["id"], stage_globs=["execute"], priority=1)
        self.k.memory.add_scoped_rule(high["id"], stage_globs=["execute"], priority=9)
        out = [r["content"] for r in self.k.memory.matching_rules(stage="execute")]
        self.assertEqual(out, ["the high priority rule", "the low priority rule"], out)