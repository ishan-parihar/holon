"""Read-only stage write attribution (Wave-3 B.1).

Live defect 2026-12-21: `codex plan` run_01MACT37SCT6HZ2FAQZXAF1R2N produced a
valid plan and was falsely failed `result contract breach: plan run modified
the working directory` because KERNEL HOUSEKEEPING — `.genome/app-health.json`
and `processes/PR-009/010-*.md` — was written under the operator uid inside the
run's snapshot window. The body ran as `holon-agent-*`, a different uid.

The fix is defense in depth: genome's own state paths are excluded outright,
and under isolation every other changed path is attributed by `st_uid` — a
write NOT owned by the agent uid is `housekeeping_concurrent_write` (warning,
never a breach), while a write owned by the agent uid, or one that cannot be
attributed (a deletion leaves no owner), still fails closed.
"""

import os
import unittest
from pathlib import Path

from tests.helpers import KernelCase


class AttributionUnit(KernelCase):
    """`_attribute_read_only_changes` in isolation, no dispatch needed."""

    def _files(self, *rels):
        for rel in rels:
            p = self.workdir / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("x")

    def test_genome_state_is_housekeeping_on_any_uid(self):
        self._files(".genome/app-health.json", ".genome/index.db-wal")
        # no isolation at all: attribution is impossible, yet the kernel's own
        # state paths are excluded before uid is ever consulted
        breach, housekeeping = self.k._attribute_read_only_changes(
            self.workdir, [".genome/app-health.json", ".genome/index.db-wal"])
        self.assertEqual(breach, [])
        self.assertEqual(sorted(housekeeping),
                         [".genome/app-health.json", ".genome/index.db-wal"])

    def test_a_write_not_owned_by_the_agent_uid_is_housekeeping(self):
        self._files("processes/PR-009-intake.md")
        # the body runs as some OTHER uid: our file (the operator's) is not its write
        self.k._agent_body_uid = lambda: os.geteuid() + 4096
        breach, housekeeping = self.k._attribute_read_only_changes(
            self.workdir, ["processes/PR-009-intake.md"])
        self.assertEqual(breach, [])
        self.assertEqual(housekeeping, ["processes/PR-009-intake.md"])

    def test_a_write_owned_by_the_agent_uid_still_breaches(self):
        self._files("scribble.txt")
        # the "agent" is us in this fixture: our uid IS the agent uid
        self.k._agent_body_uid = lambda: os.geteuid()
        breach, housekeeping = self.k._attribute_read_only_changes(
            self.workdir, ["scribble.txt"])
        self.assertEqual(breach, ["scribble.txt"])
        self.assertEqual(housekeeping, [])

    def test_an_unattributable_delete_fails_closed_under_isolation(self):
        # gone.txt is not on disk: a deletion leaves no st_uid to check
        self.k._agent_body_uid = lambda: os.geteuid() + 4096
        breach, housekeeping = self.k._attribute_read_only_changes(
            self.workdir, ["gone.txt"])
        self.assertEqual(breach, ["gone.txt"])
        self.assertEqual(housekeeping, [])

    def test_without_isolation_everything_fails_closed(self):
        # _agent_body_uid() is None on a non-isolated instance: pre-fix behavior
        self._files("scribble.txt", ".genome/app-health.json")
        breach, housekeeping = self.k._attribute_read_only_changes(
            self.workdir, ["scribble.txt", ".genome/app-health.json"])
        self.assertEqual(breach, ["scribble.txt"])
        self.assertEqual(housekeeping, [".genome/app-health.json"])


class AttributionDispatch(KernelCase):
    """The same attribution through a real `plan` dispatch."""

    def test_housekeeping_writes_do_not_fail_an_innocent_plan(self):
        self.install_fake_driver("fake", mode="dirty-planner")
        # the fake body writes scribble.txt as US; pretend the body is another uid
        self.k._agent_body_uid = lambda: os.geteuid() + 4096
        t = self.add(dept="eng")
        out = self.k.dispatch(self.hod, "plan")
        self.assertNotIn("breach", out, out)
        self.assertIn("approval", out)
        stage = self.k.work.stages(t["id"], "plan")[0]
        notes = [r[0] for r in self.k.wconn.execute(
            "SELECT note FROM events WHERE entity='task' AND entity_id=?", (stage["id"],))]
        self.assertTrue(any("housekeeping_concurrent_write" in n and "scribble.txt" in n
                            for n in notes), notes)

    def test_an_agent_owned_write_still_fails_the_plan_closed(self):
        self.install_fake_driver("fake", mode="dirty-planner")
        self.k._agent_body_uid = lambda: os.geteuid()  # the body's uid is ours here
        t = self.add(dept="eng")
        out = self.k.dispatch(self.hod, "plan")
        self.assertIn("breach", out)
        self.assertIn("read-only", out["breach"][0])
        self.assertIn("scribble.txt", out["breach"][0])
        self.assertEqual(self.pipeline_of(t), [("plan", "ready")])


if __name__ == "__main__":
    unittest.main()
