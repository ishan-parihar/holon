"""Distillation: the path a department's own capability takes to the whole organization.

The skills library has three layers -- `@<dept>`, the instance, and the standard library -- and
`Library.fork` only ever copies DOWN. A department that tailors a skill, or writes a playbook the
evidence has improved, had no way to hand it up: the layer that would make it reusable by every
department existed and nothing wrote to it. The capability registry already had the upward path
(`bylaws draft` -> the Chair promotes a unit), so this is the same edge for the other two kinds of
capability a department accumulates.

Four properties, one class each:

1. **A department's skill can be promoted, and the organization layer is what answers afterwards.**
2. **A promotion refuses to overwrite what the organization already carries**, unless forced --
   the layer is shared, so a silent replace is a change nobody decided.
3. **A promotion records where it came from**, so a reader can tell an org skill from a distilled
   one without asking a person.
4. **The survey names the duplication**, because a promotion nobody was prompted for never happens:
   the same skill tailored in two departments is the distillation queue, and it is a report rather
   than a verdict.
"""

from __future__ import annotations

import unittest

from holon.capabilities.skills import Library, SkillError
from holon.core.paths import Home

from tests.helpers import KernelCase


class ADepartmentSkillCanBePromoted(KernelCase):
    def setUp(self):
        super().setUp()
        self.lib: Library = self.k.skills
        self.lib.new("release-checklist", "protocol", "How this department ships", dept="eng")

    def test_the_department_layer_is_where_it_starts(self):
        layer, path = self.lib.resolve("release-checklist", "SKILL.md", "eng")
        self.assertEqual("dept:eng", layer)
        self.assertTrue(str(path).endswith("@eng/release-checklist/SKILL.md"))

    def test_a_promotion_puts_it_where_every_department_resolves_it(self):
        written = self.lib.promote("release-checklist", "eng")
        self.assertEqual(1, len(written), written)
        layer, _ = self.lib.resolve("release-checklist", "SKILL.md", "ops")
        self.assertEqual("instance", layer,
                         "a department that never tailored it must still resolve the org copy")
        # and with no department at all, which is how an org-wide reader asks
        self.assertEqual("instance", self.lib.resolve("release-checklist", "SKILL.md")[0])

    def test_a_promotion_refuses_to_replace_the_organization_layer(self):
        self.lib.promote("release-checklist", "eng")
        with self.assertRaises(SkillError) as caught:
            self.lib.promote("release-checklist", "eng")
        self.assertIn("already carries", str(caught.exception))

    def test_a_forced_promotion_replaces_it(self):
        self.lib.promote("release-checklist", "eng")
        (self.lib.instance / "release-checklist" / "SKILL.md").write_text("---\nname: x\n---\n\nold\n")
        written = self.lib.promote("release-checklist", "eng", force=True)
        self.assertEqual(1, len(written))
        self.assertIn("Protocol", self.lib.read("release-checklist", "SKILL.md"))

    def test_a_promotion_records_which_department_it_came_from(self):
        self.lib.promote("release-checklist", "eng")
        meta = self.lib.meta("release-checklist")
        self.assertEqual("eng", meta.get("promoted_from"),
                         "a distilled skill must say where it was distilled from")

    def test_a_skill_the_department_never_tailored_is_refused(self):
        with self.assertRaises(SkillError) as caught:
            self.lib.promote("holon-employee", "eng")   # stdlib only: nothing to promote
        self.assertIn("eng", str(caught.exception))

    def test_a_promotion_carries_the_files_the_department_added(self):
        root = self.lib.instance / "@eng" / "release-checklist" / "references"
        root.mkdir(parents=True, exist_ok=True)
        (root / "steps.md").write_text("# Steps\n\n1. do it\n")
        self.lib.promote("release-checklist", "eng")
        self.assertEqual("instance", self.lib.resolve("release-checklist", "references/steps.md")[0])


class TheSurveyNamesTheDistillationQueue(KernelCase):
    """A report, not a verdict: the same skill in two departments is a candidate, not a defect."""

    def setUp(self):
        super().setUp()
        self.lib: Library = self.k.skills
        self.k.org.create_dept("ops", "Operations", "Run the thing")
        self.lib.new("release-checklist", "protocol", "How we ship", dept="eng")
        self.lib.new("release-checklist", "protocol", "How we ship", dept="ops")

    def test_a_skill_tailored_in_two_departments_is_named(self):
        rows = self.lib.duplicates()
        self.assertEqual(1, len(rows), rows)
        self.assertEqual("release-checklist", rows[0]["name"])
        self.assertEqual(["eng", "ops"], rows[0]["depts"])
        self.assertFalse(rows[0]["org"], "the organization layer does not carry it yet")

    def test_a_promotion_closes_the_row(self):
        self.lib.promote("release-checklist", "eng")
        rows = self.lib.duplicates()
        self.assertEqual(1, len(rows), "the duplication is still there; only its remedy changed")
        self.assertTrue(rows[0]["org"], "the org layer carries it, so the queue's answer is 'done'")

    def test_a_skill_only_one_department_tailored_is_not_a_duplicate(self):
        self.lib.new("only-eng", "protocol", "One department's own", dept="eng")
        self.assertEqual([], [r for r in self.lib.duplicates() if r["name"] == "only-eng"])

    def test_the_survey_is_empty_on_an_instance_with_no_departmental_layer(self):
        """An instance that has not tailored anything is not a queue: a report that listed the
        standard library as "distilled from nobody" would be noise a reader learns to skip."""
        self.assertEqual([], Library(None).duplicates())
        empty = Library(Home(self.tmp / "elsewhere"))
        self.assertEqual([], empty.duplicates())

    def test_the_surface_reaches_both(self):
        """The writer and the reader are commands, not just methods (the fixture pattern)."""
        from holon.cli import main

        home = str(self.home.root)
        self.assertEqual(0, main(["--home", home, "skill", "promote", "release-checklist",
                                  "--dept", "eng"]))
        out = main(["--home", home, "skill", "audit"])
        self.assertEqual(0, out)


if __name__ == "__main__":
    unittest.main()
