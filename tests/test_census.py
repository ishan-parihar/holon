"""The census: the tree read as classes, and the instance read as classes (G1, G8).

G1: 141 docs, 96 tools/ files, 112 design records, none inventoried by owner or consumer. No
command read the tree as a SET OF CLASSES, so "how much of this do we have" had no answer except
`find | wc -l`.

G8: an 8 KB stray `work.db` at the instance root (F9) and the config backups beside the live
`holon.toml` (F10) were invisible to every gate -- 12 of one naming family and more of another, on
the one machine where the organization exists nowhere else.

Both are the same shape: a population nobody counts grows without anybody deciding it should. The
Record Manifest (fcdc158) is the DECLARATION side; the census is the FACT side, and the distance
between them is the finding.
"""

import unittest
from pathlib import Path

from tests.helpers import KernelCase


class TheRepoIsReadAsClasses(KernelCase):
    """G1. The manifest declares a class and its carrier; the census counts what is there."""

    def setUp(self):
        super().setUp()
        from holon.execution import manifest

        self.manifest = manifest
        self.repo = Path(__file__).resolve().parents[1]

    def test_every_manifest_class_reports_its_declared_carrier_and_its_count(self):
        from holon.integrity import census

        self.manifest.declare(self.k, "design-record", carrier="docs/design",
                              owner="steward", consumer="a reader deciding what is current",
                              surface="one markdown record", fitness="none")
        rows = census.repo(self.k)
        mine = [r for r in rows if r["class"] == "design-record"]
        self.assertEqual(len(mine), 1, f"the declared class is not censused: {rows}")
        self.assertGreater(mine[0]["found"], 0, "the design corpus is not empty")
        self.assertEqual(mine[0]["carrier"], "docs/design")

    def test_a_class_with_nothing_on_disk_is_a_problem_and_check_fails(self):
        from holon.integrity import census

        self.manifest.declare(self.k, "ghost", carrier="docs/no-such-dir",
                              owner="steward", consumer="nobody", surface="none", fitness="none")
        problems = census.check(self.k, "repo")
        self.assertTrue([p for p in problems if "ghost" in p],
                        f"a declared class with no rows must fail --check: {problems}")

    def test_a_class_declared_with_no_fitness_is_reported_as_undeclared(self):
        from holon.integrity import census

        self.manifest.declare(self.k, "no-fitness", carrier="docs/design",
                              owner="steward", consumer="x", surface="y")
        rows = census.repo(self.k)
        mine = [r for r in rows if r["class"] == "no-fitness"][0]
        self.assertIsNone(mine["fitness"], "NULL is not 'none' and must not read as declared")


class TheInstanceIsReadAsClasses(KernelCase):
    """G8. The instance root carries artifact classes no gate reads."""

    def setUp(self):
        super().setUp()
        self.root = self.k.home.root

    def test_a_stray_database_outside_runtime_is_named(self):
        from holon.integrity import census

        stray = self.root / "work.db"
        stray.write_bytes(b"not really a database, but it is a .db outside runtime")
        rows = census.instance(self.k)
        mine = [r for r in rows if r["class"] == "stray-db"]
        self.assertTrue(mine, f"the stray db is invisible: {rows}")
        self.assertEqual(mine[0]["found"], 1)
        self.assertTrue(any(str(stray) in p for p in census.check(self.k, "instance")),
                        "--check must fail on a stray db")

    def test_the_config_and_its_backups_are_counted_but_the_config_is_never_touched(self):
        from holon.integrity import census

        cfg = self.root / "holon.toml"
        cfg.write_text("[census]\nconfig_backups_keep = 2\n")
        # the kernel read its config at setUp; a test that changes a file must also change what the
        # kernel will read, or it measures the default and not the setting
        self.k.config.setdefault("census", {})["config_backups_keep"] = 2
        for name in ("holon.toml.pre-a.bak", "holon.toml.pre-b.bak", "holon.toml.pre-c",
                     "holon.toml.bak-d"):
            (self.root / name).write_text("old")
        before = cfg.read_text()

        rows = census.instance(self.k)
        backups = [r for r in rows if r["class"] == "config-backup"]
        self.assertTrue(backups, f"the backups are invisible: {rows}")
        self.assertEqual(backups[0]["found"], 4, "both naming families must be counted")

        census.prune(self.k)
        self.assertEqual(cfg.read_text(), before, "the prune touched the LIVE config")
        self.assertEqual(cfg.read_text(), before)
        left = sorted(p.name for p in self.root.glob("holon.toml.*"))
        self.assertEqual(len(left), 2, f"the keep rule kept {left}")

    def test_prune_is_reported_rather_than_silent(self):
        from holon.integrity import census

        for name in ("holon.toml.pre-a.bak", "holon.toml.pre-b.bak", "holon.toml.pre-c.bak",
                     "holon.toml.pre-d.bak"):
            (self.root / name).write_text("old")
        removed = census.prune(self.k)   # keep defaults to 3, so the fourth must go
        self.assertTrue(removed, "a prune that removed files and said nothing")
        self.assertTrue(all("bytes" in r for r in removed), removed)


class TheStandingPopulationsAreCensusedWhetherDeclaredOrNot(unittest.TestCase):
    """G1's literal ask: 141 docs, 96 tools/ files, 112 design records, none inventoried.

    The Manifest is new, so a census that read only declared classes reported "nothing is declared
    and nothing is found" on a tree holding thousands of files. True, and useless. These rows exist
    from the start; a declaration refines them.
    """

    def setUp(self):
        self.case = KernelCase()
        self.case.setUp()
        self.k = self.case.k

    def tearDown(self):
        self.case.tearDown()

    def test_the_tree_is_counted_with_no_declarations_at_all(self):
        from holon.integrity import census

        rows = census.repo(self.k)
        classes = {r["class"] for r in rows}
        for name in ("docs", "tools", "design-record", "skill", "adapter", "test"):
            self.assertIn(name, classes, f"{name} is not censused")
        for r in rows:
            self.assertGreater(r["found"], 0, f"{r['class']} counted nothing on a populated tree")
            self.assertFalse(r["declared"], "nothing is declared in a fresh instance")

    def test_check_names_the_classes_nobody_declared(self):
        from holon.integrity import census

        problems = census.check(self.k, "repo")
        self.assertTrue([p for p in problems if "declares it" in p],
                        "a censused class with no declaration must be named")

    def test_a_declared_class_stops_being_reported_as_undeclared(self):
        from holon.execution import manifest
        from holon.integrity import census

        manifest.declare(self.k, "docs", carrier="docs", owner="steward", consumer="a reader",
                         surface="one markdown page", fitness="none")
        row = [r for r in census.repo(self.k) if r["class"] == "docs"][0]
        self.assertTrue(row["declared"])
        self.assertEqual(row["owner"], "steward")
        self.assertFalse([p for p in census.check(self.k, "repo") if "'docs'" in p],
                         "a declared class must not be reported as undeclared")


class TheCensusStaysOffTheHeartbeat(unittest.TestCase):
    """Audit finding 10, recorded rather than "fixed".

    `holon census --scope instance` walks every file under the instance root: measured on the live
    instance, 1.33 s against the repo scope's 0.18 s, because it walks `departments/` and
    `capabilities/`. That is fine on demand and fine on no loop at all -- so the guard is that it
    STAYS off the heartbeat, not that it gets faster.

    A future change that adds the census to `Kernel.triggers()` would put a 1.3 s filesystem walk on a
    2-minute timer. This test fails if that happens, so the decision has to be made deliberately.
    """

    def test_the_census_is_not_a_heartbeat_loop(self):
        import inspect
        import re

        from holon.execution.service import Kernel

        src = inspect.getsource(Kernel.triggers)
        registered = " ".join(re.findall(r'\("([^"]+)",', src))
        for name in ("census", "Census"):
            self.assertNotIn(name, registered,
                             "the census is on the heartbeat: a 1.3s walk every two minutes")
        # and nothing in the tick path calls it
        tick = inspect.getsource(Kernel.tick)
        self.assertNotIn("census", tick, "the tick calls the census")



if __name__ == "__main__":
    unittest.main()
