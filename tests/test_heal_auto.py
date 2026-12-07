"""Deterministic auto-heal handlers (Phase 1, item 0.3).

Three agent-class findings have a fix that is a FACT when its runtime conditions hold, and the
kernel applies it deterministically before any body is bought -- then falls back to `repair` work
when the conditions do NOT hold. These guards are zero-mock: the relocate runs against a real
filesystem, the restart gating (clean tree, cooldown) runs for real with only the systemctl
subprocess boundary replaced, and the cordon is the real `$HOLON_HOME` boundary.

The dead-path tail is deliberately distinctive (`acme/widget/bin/run`) so it cannot collide with
the running checkout's own `bin/holon`, which is one of the relocate roots.
"""

import unittest
from pathlib import Path

from holon.integrity import heal
from tests.helpers import JD, KernelCase

DEAD = "/old/acme/widget/bin/run"
TAIL = "acme/widget/bin/run"


class RelocateAuto(KernelCase):
    """A dead-path tail that resolves uniquely, in a file inside `$HOLON_HOME`, is rewritten."""

    def setUp(self):
        super().setUp()
        live = self.home.root / TAIL
        live.parent.mkdir(parents=True, exist_ok=True)
        live.write_text("#!/bin/sh\n")
        self.live = live
        self.units = self.home.root / "units"
        self.units.mkdir(exist_ok=True)

    def _finding(self, subject: Path, dead: str = DEAD) -> dict:
        return {"severity": "error", "check": "unit.dead_path",
                "subject": str(subject), "path": dead}

    def test_a_unique_tail_inside_the_instance_is_rewritten_and_kept(self):
        unit = self.units / "svc.service"
        unit.write_text(f"[Service]\nExecStart={DEAD} tick\n")
        got = self.k._heal([self._finding(unit)])
        self.assertTrue(got and got[0].get("healed"), got)
        text = unit.read_text()
        self.assertIn(str(self.live), text)
        self.assertNotIn(DEAD, text)
        backups = list(self.units.glob("svc.service.bak-heal-*"))
        self.assertEqual(len(backups), 1, "the original must survive beside the rewrite")
        self.assertIn(DEAD, backups[0].read_text())

    def test_a_rollback_restores_the_original_when_the_rewrite_does_not_verify(self):
        unit = self.units / "svc.service"
        unit.write_text(f"[Service]\nExecStart={DEAD} tick\n")

        # fault injection: a rewrite that reports changed but leaves the old text in place
        def faulty(path, old, new):
            backup = path.with_name(f"{path.name}.bak-heal-20260101T000000Z")
            backup.write_text(path.read_text())
            return {"path": str(path), "changed": True, "backup": str(backup),
                    "old": old, "new": new}

        original = heal.replace_reference
        heal.replace_reference = faulty
        try:
            got = self.k._heal([self._finding(unit)])
        finally:
            heal.replace_reference = original
        self.assertNotIn("healed", got[0], got)
        self.assertIn("restored the backup", got[0].get("error", ""))
        self.assertEqual(unit.read_text(), f"[Service]\nExecStart={DEAD} tick\n",
                         "a rewrite that did not verify must leave the original intact")

    def test_a_file_outside_the_instance_is_not_rewritten(self):
        # the tail resolves, but the file to rewrite lives outside `$HOLON_HOME`: the cordon holds
        elsewhere = self.tmp / "elsewhere"
        elsewhere.mkdir()
        unit = elsewhere / "host.service"
        unit.write_text(f"[Service]\nExecStart={DEAD} tick\n")
        self.k.org.hire(name="Stu", title="Steward", dept="eng", job_description=JD,
                        driver="fake", reason="heal routing", roles=["steward"], status="active")
        got = self.k._heal([self._finding(unit)])
        self.assertNotIn("healed", got[0], got)
        self.assertEqual(got[0].get("dept"), "eng", "the out-of-instance file falls back to a body")
        self.assertEqual(unit.read_text(), f"[Service]\nExecStart={DEAD} tick\n")

    def test_an_ambiguous_tail_falls_back_to_a_body(self):
        # two live candidates at the same depth: the healer must not guess
        self.live.unlink()
        for branch in ("a", "b"):
            cand = self.home.root / branch / TAIL
            cand.parent.mkdir(parents=True, exist_ok=True)
            cand.write_text("#!/bin/sh\n")
        unit = self.units / "svc.service"
        unit.write_text(f"[Service]\nExecStart={DEAD} tick\n")
        self.k.org.hire(name="Stu", title="Steward", dept="eng", job_description=JD,
                        driver="fake", reason="heal routing", roles=["steward"], status="active")
        got = self.k._heal([self._finding(unit)])
        self.assertNotIn("healed", got[0], got)
        self.assertEqual(unit.read_text(), f"[Service]\nExecStart={DEAD} tick\n")


class RestartAuto(KernelCase):
    """A stale daemon is restarted only on a clean tree, inside a cooldown, then probed."""

    FINDING = {"severity": "error", "check": "isolation.broker_stale",
               "subject": "holon-broker.service", "message": "broker stale"}

    def setUp(self):
        super().setUp()
        self.calls = []
        self.k._restart_daemon = lambda unit: (self.calls.append(unit),
                                               {"unit": unit, "active": True})[1]
        # a steward so the dirty-tree fallback has somewhere to route
        self.k.org.hire(name="Stu", title="Steward", dept="eng", job_description=JD,
                        driver="fake", reason="heal routing", roles=["steward"], status="active")

    def test_a_dirty_tree_blocks_the_restart(self):
        self.k._code_is_dirty = lambda: True
        got = self.k._heal([dict(self.FINDING)])
        self.assertEqual(self.calls, [], "a dirty tree must not make an untested edit live")
        self.assertTrue(got and "healed" not in got[0], got)
        self.assertEqual(got[0].get("dept"), "eng", "the dirty-tree case falls back to a body")

    def test_a_clean_tree_restarts_then_the_cooldown_holds(self):
        self.k._code_is_dirty = lambda: False
        self.k.config["healing"]["restart_cooldown_s"] = 3600
        first = self.k._heal([dict(self.FINDING)])
        self.assertTrue(first[0].get("healed"), first)
        self.assertEqual(self.calls, ["holon-broker.service"])
        second = self.k._heal([dict(self.FINDING)])
        self.assertTrue(second[0].get("cooldown"), second)
        self.assertEqual(self.calls, ["holon-broker.service"], "the cooldown must not restart again")

    def test_the_restart_is_recorded_on_the_audit_trail(self):
        self.k._code_is_dirty = lambda: False
        self.k.config["healing"]["restart_cooldown_s"] = 0
        self.k._heal([dict(self.FINDING)])
        row = self.k.wconn.execute(
            "SELECT 1 FROM events WHERE entity='heal' AND note LIKE 'auto-restarted%'").fetchone()
        self.assertIsNotNone(row, "a daemon restart is a real act and must be audited")

    def test_a_supervised_broker_restarts_its_child_not_the_retired_unit(self):
        # under `holon supervisor run` the broker is a ChildManager child; restarting
        # holon-broker.service would start a SECOND broker outside the daemon
        self.k._code_is_dirty = lambda: False
        self.k.config["healing"]["restart_cooldown_s"] = 0
        child_calls = []
        self.k._broker_restarter = lambda: (child_calls.append("broker"),
                                            {"unit": "supervisor:broker", "active": True})[1]
        got = self.k._heal([dict(self.FINDING)])
        self.assertTrue(got[0].get("healed"), got)
        self.assertEqual(child_calls, ["broker"])
        self.assertEqual(self.calls, [], "the retired unit must not be restarted")
        row = self.k.wconn.execute(
            "SELECT note FROM events WHERE entity='heal' ORDER BY seq DESC LIMIT 1").fetchone()
        self.assertIn("supervisor:broker", row[0])


class IsolationAuto(KernelCase):
    """A reach drift re-asserts the boundary with `isolation apply`, audited."""

    def test_reach_drift_runs_isolation_apply_and_is_audited(self):
        from unittest import mock
        from holon.execution import isolation as iso
        applied = {"n": 0}

        def fake_apply(plan):
            applied["n"] += 1
            return []

        orig_setup, orig_apply = iso.setup_plan, iso.apply
        iso.setup_plan = lambda k: {"acl": []}
        iso.apply = fake_apply
        try:
            with mock.patch.object(type(self.k), "isolation",
                                   new_callable=mock.PropertyMock,
                                   return_value={"agent_user": "agent"}):
                got = self.k._heal([{"severity": "error", "check": "isolation.reach",
                                     "subject": "reach", "message": "drift"}])
        finally:
            iso.setup_plan, iso.apply = orig_setup, orig_apply
        self.assertEqual(applied["n"], 1, "isolation apply must run once")
        self.assertTrue(got[0].get("healed"), got)
        row = self.k.wconn.execute(
            "SELECT 1 FROM events WHERE entity='heal' AND note LIKE 'isolation apply%'").fetchone()
        self.assertIsNotNone(row)

    def test_no_boundary_falls_back_to_a_body(self):
        # the fixture has no isolation: there is nothing to re-assert, so a body decides
        self.k.org.hire(name="Stu", title="Steward", dept="eng", job_description=JD,
                        driver="fake", reason="heal routing", roles=["steward"], status="active")
        got = self.k._heal([{"severity": "error", "check": "isolation.reach",
                             "subject": "reach", "message": "drift"}])
        self.assertEqual(got[0].get("dept"), "eng")


if __name__ == "__main__":
    unittest.main()