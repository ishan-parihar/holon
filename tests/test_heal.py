"""The heal layer and the host sweep: a finding becomes the smallest act that removes it.

Two modules, and the guards are behavioural rather than source-shaped: a relocation is proved by
moving a tree and asking for the replacement, a routing is proved by building an org where the
CONFIGURED department cannot repair, and the auto repair is proved by disagreeing with the
setting it rewrites.
"""

import tempfile
import types
import unittest
from pathlib import Path

from holon.integrity import heal, hostcheck
from tests.helpers import JD, KernelCase


def _kernel(root: Path):
    """The least a host check needs: a home with a root. No database, no org, no clock."""
    return types.SimpleNamespace(home=types.SimpleNamespace(root=root))


class Relocation(unittest.TestCase):
    """`heal.relocate`: a tail that resolves UNIQUELY is a fact; two answers is not a guess."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="holon-relocate-"))

    def _tree(self, root: str, tail: str) -> Path:
        p = self.tmp / root / tail
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("x")
        return p

    def test_a_moved_tree_is_found_by_its_tail(self):
        live = self._tree("workspace", "agentic-systems/holon/bin/holon")
        got, hits = heal.relocate(
            "/srv/old-workspace/my-projects/holon/bin/holon", [self.tmp / "workspace"])
        self.assertEqual(got, str(live))
        self.assertEqual(hits, [str(live)])

    def test_two_live_candidates_are_refused_with_both_names(self):
        self._tree("a", "holon/bin/holon")
        self._tree("b", "holon/bin/holon")
        got, hits = heal.relocate("/old/holon/bin/holon", [self.tmp / "a", self.tmp / "b"])
        self.assertIsNone(got, "an ambiguous relocation must not pick one")
        self.assertEqual(len(hits), 2)

    def test_a_target_that_is_gone_everywhere_names_no_replacement(self):
        got, hits = heal.relocate("/nowhere/at/all/x.py", [self.tmp])
        self.assertEqual((got, hits), (None, []))


class RewritingAReference(unittest.TestCase):
    """`heal.replace_reference`: the original survives, and a second pass changes nothing."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="holon-rewrite-"))

    def test_the_original_is_kept_beside_the_rewritten_file(self):
        unit = self.tmp / "x.service"
        unit.write_text("[Service]\nExecStart=/old/holon tick\n")
        got = heal.replace_reference(unit, "/old/holon", "/new/holon")
        self.assertTrue(got["changed"])
        self.assertEqual(unit.read_text(), "[Service]\nExecStart=/new/holon tick\n")
        self.assertTrue(Path(got["backup"]).exists())
        self.assertIn("/old/holon", Path(got["backup"]).read_text())

    def test_a_reference_that_is_already_gone_is_not_rewritten_again(self):
        unit = self.tmp / "y.service"
        unit.write_text("[Service]\nExecStart=/new/holon tick\n")
        self.assertFalse(heal.replace_reference(unit, "/old/holon", "/new/holon")["changed"])


class TheHostSweep(unittest.TestCase):
    """`hostcheck.scan` reads the UNIT FILES, so the guard needs no privilege and no systemctl."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="holon-host-"))
        self.home = self.tmp / "home"
        self.home.mkdir()
        self.units = self.tmp / "units"
        self.units.mkdir()

    def _unit(self, name: str, body: str) -> Path:
        p = self.units / name
        p.write_text(body)
        return p

    def test_a_dead_execstart_and_a_dead_pythonpath_are_each_a_finding(self):
        self._unit("bad.service", f"[Service]\nEnvironment=HOLON_HOME={self.home}\n"
                                  "Environment=PYTHONPATH=/gone/lib\nExecStart=/gone/bin/holon tick\n")
        got = hostcheck.scan(_kernel(self.home), units=self.units)
        paths = {f["path"] for f in got if f["check"] == "unit.dead_path"}
        self.assertEqual(paths, {"/gone/lib", "/gone/bin/holon"})
        self.assertTrue(all(f["subject"].endswith("bad.service") for f in got))

    def test_a_unit_whose_paths_all_resolve_is_silent(self):
        self._unit("good.service", f"[Service]\nEnvironment=HOLON_HOME={self.home}\n"
                                   f"Environment=PYTHONPATH={self.home}\nExecStart=/bin/sh -c true\n")
        self.assertEqual(hostcheck.scan(_kernel(self.home), units=self.units), [])

    def test_a_unit_that_names_another_instance_is_not_this_instances_business(self):
        self._unit("theirs.service", "[Service]\nEnvironment=HOLON_HOME=/somebody/else\n"
                                     "ExecStart=/gone/bin/x\n")
        self.assertEqual(hostcheck.scan(_kernel(self.home), units=self.units), [])
        widened = hostcheck.scan(_kernel(self.home), units=self.units, all_units=True)
        self.assertTrue(widened, "a widened sweep must see the unit it ignores by default")
        self.assertEqual({f["check"] for f in widened}, {"unit.dead_path"})
        self.assertIn("/gone/bin/x", {f["path"] for f in widened})

    def test_the_dead_path_is_reported_as_a_field_a_healer_can_use(self):
        self._unit("bad.service", f"[Service]\nEnvironment=HOLON_HOME={self.home}\n"
                                  "WorkingDirectory=/gone/work\n")
        got = hostcheck.scan(_kernel(self.home), units=self.units)
        self.assertEqual(got[0]["path"], "/gone/work")

    def test_an_unknown_check_is_only_reported_never_turned_into_work(self):
        got = heal.plan([{"severity": "error", "check": "some.future.check", "message": "x"}], [])
        self.assertEqual(got, [], "a new check must not buy a body by existing")


class TheLivenessStamp(unittest.TestCase):
    """A corrupted stamp must not read as a fresh clock (measured live 2026-12-01)."""

    def setUp(self):
        from holon.integrity import doctor
        self.doctor = doctor
        self.tmp = Path(tempfile.mkdtemp(prefix="holon-stamp-"))
        self.home = self.tmp / "home"
        (self.home / ".clock").mkdir(parents=True)
        self.stamp = self.home / ".clock" / "last_tick"

    def _state(self, text: str) -> str:
        self.stamp.write_text(text)
        return self.doctor.heartbeat_age_minutes(_kernel(self.home))[0]

    def test_two_concatenated_epochs_are_unreadable_not_fresh(self):
        import time
        now = int(time.time())
        self.assertEqual(self._state(f"{now - 20}{now}"), "unreadable")

    def test_a_stamp_an_hour_in_the_future_cannot_prove_the_clock_is_alive(self):
        import time
        self.assertEqual(self._state(str(int(time.time()) + 3600)), "unreadable")

    def test_a_genuinely_old_stamp_is_still_stale(self):
        import time
        self.assertEqual(self._state(str(int(time.time()) - 3600)), "stale")


class ShadowAdmission(unittest.TestCase):
    """An auto rule that INFERS a change must win its window before it may mutate live state."""

    def test_a_deterministic_rewrite_is_exempt_and_an_inference_is_not(self):
        self.assertTrue(heal.is_deterministic_auto("code.root"))
        self.assertFalse(heal.is_deterministic_auto("some.future.rule"))

    def test_the_window_promotes_at_four_of_five_and_retires_at_one(self):
        self.assertEqual(heal.shadow_verdict(3, 3), "keep", "too few observations to decide")
        self.assertEqual(heal.shadow_verdict(1, 4), "keep")
        self.assertEqual(heal.shadow_verdict(4, 5), "promote")
        self.assertEqual(heal.shadow_verdict(1, 5), "retire")
        self.assertEqual(heal.shadow_verdict(0, 5), "retire")
        self.assertEqual(heal.shadow_verdict(3, 6), "keep", "3/6 is neither, and is not rounded")


class ShadowStateOnTheKernel(KernelCase):
    """The record persists in `settings` and a shadowed act never reaches the write path."""

    def test_the_counter_is_persisted_and_a_settled_verdict_is_not_revived(self):
        first = self.k._shadow_note("future.rule", True)
        self.assertEqual((first["wins"], first["plays"], first["state"]), (1, 1, "keep"))
        second = self.k._shadow_note("future.rule", False)
        self.assertEqual((second["wins"], second["plays"]), (1, 2))
        for won in (True, True, True):
            last = self.k._shadow_note("future.rule", won)
        self.assertEqual((last["wins"], last["plays"], last["state"]), (4, 5, "promote"))
        # a promotion is a one-way door: a later loss cannot un-admit the rule
        self.assertEqual(self.k._shadow_note("future.rule", False)["state"], "promote")

    def test_a_shadowed_act_is_reported_and_never_healed(self):
        from unittest import mock
        act = {"kind": "auto", "key": "k1", "check": "future.rule",
               "subject": "", "message": "x"}
        with mock.patch.object(heal, "plan", return_value=[act]):
            got = self.k._heal([{"severity": "error", "check": "future.rule", "message": "x"}])
        self.assertTrue(got and got[0].get("shadowed"), got)
        self.assertNotIn("healed", got[0], "a rule under measurement must not report a repair")
        self.assertIn(got[0]["verdict"], ("keep", "retired"))
        self.assertIn("future.rule", heal.shadow_key("future.rule"))


class TheHealLoop(KernelCase):
    """Wired into a real kernel: auto repairs land, agent work routes by REACH, dedupe holds."""

    def test_a_stale_recorded_root_is_rewritten(self):
        with self.k.wconn:
            self.k.wconn.execute("INSERT OR REPLACE INTO settings VALUES ('code_root', ?)",
                                 ("/old/checkout/holon",))
        got = self.k._heal([{"severity": "error", "check": "code.root", "message": "stale"}])
        self.assertTrue(got[0]["healed"])
        row = self.k.wconn.execute(
            "SELECT value FROM settings WHERE key='code_root'").fetchone()
        self.assertNotEqual(row[0], "/old/checkout/holon")

    def test_a_repair_lands_where_one_can_actually_be_performed(self):
        # the fixture's eng has no steward: hire one, and the finding must route there
        self.k.org.hire(name="Stu", title="Steward", dept="eng", job_description=JD,
                        driver="fake", reason="heal routing", roles=["steward"], status="active")
        finding = {"severity": "error", "check": "unit.dead_path",
                   "subject": "/tmp/x.service", "path": "/gone/bin/holon"}
        got = self.k._heal([finding])
        self.assertEqual(len(got), 1, got)
        self.assertEqual(got[0]["dept"], "eng")
        self.assertEqual(self.k._heal([finding]), [], "one cause must not open a second repair")

    def test_the_configured_department_that_cannot_repair_is_named_not_used(self):
        self.k.config["healing"]["incident_dept"] = "executive"   # Ada holds no steward
        self.k.org.hire(name="Stu", title="Steward", dept="eng", job_description=JD,
                        driver="fake", reason="heal routing", roles=["steward"], status="active")
        got = self.k._heal([{"severity": "error", "check": "schedule.dead",
                             "subject": "sch_1", "path": "/gone/x.py"}])
        self.assertEqual(got[0]["dept"], "eng")
        intent = self.k.wconn.execute(
            "SELECT intent FROM tasks WHERE stage IS NULL AND task_class='repair' "
            "AND status NOT IN ('done','failed','cancelled')").fetchone()[0]
        self.assertIn("has no filled `steward` slot", intent)

    def test_an_unattended_repair_may_not_edit_a_test_suite(self):
        # the cordon is judged on the TREE-relative path, so a finding naming a protected file
        # inside the running checkout is escalated instead of buying a body.
        dist = Path(heal.__file__).resolve().parents[2]
        finding = {"severity": "error", "check": "unit.dead_path",
                   "subject": str(dist / "tests" / "test_core.py"), "path": "/gone/bin/holon"}
        got = self.k._heal([finding])
        self.assertEqual(got[0]["cordoned"], ["tests/test_core.py"])
        self.assertEqual(got[0]["escalated"], "chair")
        self.assertIsNone(
            self.k.wconn.execute("SELECT 1 FROM tasks WHERE task_class='repair'").fetchone(),
            "a cordoned finding must not open repair work")

    def test_a_path_outside_the_tree_is_not_a_cordon_refusal(self):
        # a unit outside the checkout is exactly what a body is for: the guard must not swallow it.
        self.k.org.hire(name="Stu", title="Steward", dept="eng", job_description=JD,
                        driver="fake", reason="heal routing", roles=["steward"], status="active")
        dist = Path(heal.__file__).resolve().parents[2]
        finding = {"severity": "error", "check": "unit.dead_path",
                   "subject": str(dist / "docs" / "notes.md"), "path": "/gone/bin/holon"}
        got = self.k._heal([finding])
        self.assertEqual(got[0]["dept"], "eng", got)

    def test_a_chair_class_finding_opens_no_repair(self):
        got = self.k._heal([{"severity": "error", "check": "isolation.secrets",
                             "message": "a key is readable"}])
        self.assertEqual(got, [])


class TheOscillationGuard(KernelCase):
    """F11 (2026-12-04 audit): a heal act whose finding keeps returning is an oscillation,
    not a repair — after `[healing] oscillation_fires` real fires inside the window the sweep
    escalates to the Chair instead of re-firing forever."""

    FINDING = {"severity": "error", "check": "unit.dead_path",
               "subject": "/tmp/x.service", "path": "/gone/bin/holon"}

    def setUp(self):
        super().setUp()
        self.k.org.hire(name="Stu", title="Steward", dept="eng", job_description=JD,
                        driver="fake", reason="heal routing", roles=["steward"], status="active")

    def test_the_third_fire_escalates_instead_of_opening_more_work(self):
        # Three real fires: each sweep finds the finding again after the last repair closed,
        # which is exactly the A->B->A ping-pong the guard exists for.
        for _ in range(3):
            got = self.k._heal([dict(self.FINDING)])
            self.assertNotIn("escalated", got[0], got)
            self.k.wconn.execute(
                "UPDATE tasks SET status='done' WHERE task_class='repair'")
        repairs = self.k.wconn.execute(
            "SELECT count(*) FROM tasks WHERE task_class='repair' AND stage IS NULL").fetchone()[0]
        self.assertEqual(repairs, 3, "each fire opened one repair")
        got = self.k._heal([dict(self.FINDING)])
        self.assertEqual(got[0].get("escalated"), "chair", got)
        self.assertIn("oscillation", got[0]["why"])
        repairs = self.k.wconn.execute(
            "SELECT count(*) FROM tasks WHERE task_class='repair' AND stage IS NULL").fetchone()[0]
        self.assertEqual(repairs, 3, "the escalated act opened no fourth repair")

    def test_the_guard_is_off_when_the_window_is_zero(self):
        self.k.config["healing"]["oscillation_fires"] = 0
        for _ in range(5):
            got = self.k._heal([dict(self.FINDING)])
            self.k.wconn.execute(
                "UPDATE tasks SET status='done' WHERE task_class='repair'")
        self.assertTrue(all("escalated" not in g for g in got), got)


if __name__ == "__main__":
    unittest.main()
