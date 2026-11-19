"""The doctor/metrics split (HOLON-MEM v2 G7; `2026-11-18-holon-mem-v2-grounded-upgrade-plan.md`).

The rule under test: STRUCTURAL checks gate, STATISTICAL checks report. A doctor run on an instance
with a large wiki and nothing stale must be green -- if a ratio could fail the heartbeat, a healthy
system with a lot of memory would page someone at 3am for growing.
"""

import unittest

from tests.helpers import KernelCase


class TheStructuralHalfGates(KernelCase):
    def _checks(self, findings) -> set[str]:
        return {f["check"] for f in findings}

    def test_a_healthy_store_has_no_memory_findings(self):
        from holon.integrity import doctor

        self.k.memory.add_item("org", "fact", "a perfectly ordinary fact", "g7:1")
        self.k.memory.add_item("org", "fact", "another ordinary fact", "g7:2")
        bad = [f for f in doctor.run(self.k) if f["check"].startswith("memory.")]
        self.assertEqual(bad, [], bad)

    def test_fts_drift_is_an_error(self):
        from holon.integrity import doctor

        self.k.memory.add_item("org", "fact", "a fact that will lose its index row", "g7:3")
        # A row that bypassed the triggers, as a restore or a hand edit would write one. Measured:
        # this leaves `count(*)`, `SELECT rowid` and FTS5's own 'integrity-check' all agreeing while
        # MATCH cannot find the item -- so the check has to be a search probe to see it at all.
        self.k.mconn.execute("DROP TRIGGER items_fts_ai")
        self.k.mconn.execute(
            "INSERT INTO items (id, scope, kind, content, provenance, confidence, fingerprint, "
            "pinned, valid_from, review_by) VALUES "
            "('itm_bypassed','org','fact','inserted without the trigger','g7:3','medium','fp_g7',0,"
            "'2026-01-01T00:00:00Z',NULL)")
        checks = self._checks(doctor.run(self.k))
        self.assertIn("memory.fts_parity", checks,
                      "an index out of step with the table is a structural error")

    def test_a_self_superseding_item_is_an_error(self):
        from holon.integrity import doctor

        it = self.k.memory.add_item("org", "fact", "a fact that supersedes itself", "g7:4")
        self.k.mconn.execute("UPDATE items SET superseded_by=? WHERE id=?", (it["id"], it["id"]))
        self.assertIn("memory.supersede_cycle", self._checks(doctor.run(self.k)))

    def test_a_dangling_link_is_an_error(self):
        from holon.integrity import doctor

        it = self.k.memory.add_item("org", "fact", "a fact with a link to nowhere", "g7:5")
        self.k.memory.link(f"mem:{it['id']}", "mem:itm_does_not_exist", "derived_from")
        self.assertIn("memory.dangling_link", self._checks(doctor.run(self.k)))

    def test_a_plaintext_secret_is_an_error_even_though_the_scrub_runs(self):
        """The scrub cleans at the door. This check is for what got in before it, or around it."""
        from holon.integrity import doctor

        it = self.k.memory.add_item("org", "fact", "an ordinary fact", "g7:6")
        # put a credential shape in directly, the way a pre-scrub row would hold one
        secret = "AKIA" + "IOSFODNN7EXAMPLE"
        self.k.mconn.execute("UPDATE items SET content=? WHERE id=?", (f"key {secret}", it["id"]))
        self.assertIn("memory.plaintext_secret", self._checks(doctor.run(self.k)))


class TheStatisticalHalfReports(unittest.TestCase):
    """The other side: the same instance is fine for doctor and interesting for metrics."""

    def setUp(self):
        self.case = KernelCase()
        self.case.setUp()
        self.k = self.case.k

    def tearDown(self):
        self.case.tearDown()

    def test_a_large_wiki_does_not_make_doctor_red(self):
        from holon.integrity import doctor

        # a wiki large enough that any ratio would be interesting, and nothing wrong with it
        for i in range(120):
            self.k.memory.add_item("org", "fact", f"fact number {i} with some prose to give it bytes",
                                   f"g7:bulk:{i}")
        bad = [f for f in doctor.run(self.k) if f["check"].startswith("memory.")]
        self.assertEqual(bad, [], f"a large but healthy store must stay green: {bad}")

    def test_metrics_reports_the_ratio_without_a_verdict(self):
        from holon.integrity import metrics

        for i in range(20):
            self.k.memory.add_item("org", "fact", f"duplicated content {i % 5}", f"g7:dup:{i}")
        out = metrics.run(self.k.mconn)
        self.assertGreater(out["borges"]["ratio"], 1.0,
                           "a store with duplicate content has a map larger than its territory")
        self.assertIn("borges", out)
        self.assertIn("tentative", out)
        self.assertIn("dream", out)

    def test_dream_precision_reads_the_mutations(self):
        from holon.integrity import metrics

        d = metrics.run(self.k.mconn)["dream"]
        self.assertEqual(d["proposed"], 0)
        self.assertIsNone(d["precision"], "no proposals is undefined, not zero")

    def test_the_metrics_command_exits_zero_on_a_large_store(self):
        import io
        from contextlib import redirect_stdout

        from holon.cli import cmd_metrics

        for i in range(60):
            self.k.memory.add_item("org", "fact", f"bulk {i}", f"g7:cmd:{i}")
        import types

        # the real door's args: `metrics` carries --dept and --days for the loop sensors, and the
        # memory block rides on the same invocation
        args = types.SimpleNamespace(as_=None, json=False, home=None, token=None, mode="rw",
                                     help=False, dept=None, days=30,
                                     principal=types.SimpleNamespace(kind="chair", employee_id=None))
        buf = io.StringIO()
        with redirect_stdout(buf):
            cmd_metrics(args, self.k)   # must not raise: a metrics door has no verdict
        out = buf.getvalue()
        self.assertIn("borges ratio", out, "the memory block rides on the metrics door")
        self.assertIn("dream precision", out)