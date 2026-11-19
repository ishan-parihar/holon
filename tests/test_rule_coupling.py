"""The AD/RG coupling: a record resolves to a check, or it is reported as unbound.

This file is separate from `test_integrity.py` (the kernel's own integrity suite) on purpose: the
coupling is a new layer over the corpus, and keeping it apart means the kernel's suite keeps its own
shape while this one grows with the number of bound records.

The four tests are the four ways the layer can lie:
  - a record with no `Check:` field must be UNDECLARED, never silently skipped
  - the parser must strip the quotes the corpus's frontmatter uses
  - a VIOLATED row must name its violations, or the report is a riddle
  - the summary must count enforcement, not files
"""

import os
import unittest
from pathlib import Path

from holon.core.paths import Home
from holon.execution.service import Kernel
from holon.integrity import integrity, rules

# Two of the four tests read the REAL corpus and need a live instance; two are pure parser tests and
# need nothing. The instance comes from the environment, never from a default: a tracked file that
# names this host's home directory is instance specifics in the distribution (AGENTS.md), and a
# default path also means the class silently "passes" by skipping on anyone else's machine.
#
# It must never WRITE to the instance it is pointed at. `Kernel(...)` defaults to read-write and
# `connect` runs `migrate`, which executes DDL and stamps the database. Twice in one session an agent
# ran the full suite and migrated production to a schema its checkout did not have; the heartbeat then
# refused to open its own database and exited 1 every two minutes (07:59-08:12 on 2026-11-18, and
# again earlier the same day). `readonly=True` opens `mode=ro` and skips migration, which is all a
# reader needs.
INSTANCE = Path(os.environ["HOLON_TEST_INSTANCE"]) if os.environ.get("HOLON_TEST_INSTANCE") else None


class Coupling(unittest.TestCase):
    """The parser half. Hermetic: no instance, no kernel, no skip."""

    def test_the_parser_strips_the_quotes_the_corpus_uses(self):
        r = rules.parse_record(
            '---\nID: "X-AD-1"\nTitle: "t"\nCheck: prose\nFalsified-by: "a thing"\n---\n', "p")
        self.assertEqual(r.check, "prose")
        self.assertEqual(r.falsified_by, "a thing")

    def test_a_record_with_no_check_field_parses_as_undeclared(self):
        r = rules.parse_record('---\nID: X-AD-2\nTitle: "t"\n---\n', "p")
        self.assertIsNone(r.check, "no Check: field, so the caller reports UNDECLARED")



@unittest.skipUnless(INSTANCE is not None and INSTANCE.exists(),
                     "set HOLON_TEST_INSTANCE to a Holon home to run the two corpus tests")
class CorpusCoupling(unittest.TestCase):
    """The half that reads the real corpus. It declares that dependency instead of hiding it."""

    def setUp(self):
        self.k = Kernel(Home(INSTANCE), readonly=True)

    def tearDown(self):
        self.k.close()

    def test_a_violated_row_names_its_violations(self):
        rows = [{"state": r.state, "violations": r.violations} for r in integrity.run(self.k)]
        bad = [r for r in rows if r["state"] == "VIOLATED" and not r["violations"]]
        self.assertEqual(bad, [], "a VIOLATED row with no named violation is a riddle")

    def test_the_summary_counts_enforcement_not_files(self):
        rows = [{"state": r.state} for r in integrity.run(self.k)]
        s = integrity.summarise(rows)
        self.assertEqual(s["enforced"],
                         s["states"].get("HOLDS", 0) + s["states"].get("VIOLATED", 0))
        self.assertEqual(s["total"], len(rows))

    def test_a_rule_that_reports_no_violations_holds(self):
        """The corpus's rules are not all the same shape, and each shape needs its own proof.

        Three of the four strategy rules HOLD, and a coupling that could only report violations would
        be useless: a rule that holds is the evidence the invariant is still true, which is the half of
        the report that tells an operator they can stop looking.
        """
        rows = {r["id"]: r["state"] for r in
                ({"id": r.record.id, "state": r.state} for r in integrity.run(self.k))}
        holding = [k for k, v in rows.items() if v == "HOLDS"]
        if not holding:
            self.skipTest("no rule holds in this instance")
        # The id must be a RECORD the corpus holds -- not one of a hardcoded prefix list. The first
        # version asserted `CP-RG`/`CP-AD`, which is true only while strategy is the sole owner; the
        # moment crm bound a rule, RI-RG-015 held and the guard failed on a correct system.
        known = {r.id for r in rules.records(self.k.home.root)}
        unknown = [h for h in holding if h not in known]
        self.assertEqual(unknown, [], f"an id with no record is reported as holding: {unknown}")

    def test_a_broken_rule_module_is_not_indistinguishable_from_no_rule(self):
        """A module that fails to import registers nothing, so its records would read UNBOUND.

        UNBOUND means "no module registers this id" -- a gap in the corpus. A module that raises on
        import is a bug in the layer, and the two are different instructions to a person. Measured
        before the fix: a checks.py importing a nonexistent name was swallowed, and every record in
        that capability read as unwritten.
        """
        k = self.k
        rec = rules.Record(id="X-AD-1", title="t", check="crm.some_rule", falsified_by="",
                           path="/repo/capabilities/crm/decisions/x.md", kind="AD")
        plain = integrity._run_one(rec, k)
        self.assertIn("no module registers", plain.detail)

        integrity.LOAD_ERRORS["crm"] = "checks.py: ModuleNotFoundError: No module named x"
        try:
            broken = integrity._run_one(rec, k)
        finally:
            integrity.LOAD_ERRORS.clear()
        self.assertIn("failed to import", broken.detail,
                      "a broken module must say so, not read as an unwritten rule")
        self.assertNotEqual(plain.detail, broken.detail)

    def test_a_bound_record_is_not_undeclared(self):
        """The first binding: CP-RG-008 must resolve to a rule, not fall back to UNDECLARED.

        If the registry ever stops loading `capabilities/strategy/brick/checks.py`, every bound record
        silently becomes UNBOUND and the corpus reads as empty again -- which is the state this layer
        exists to prevent, so it is asserted rather than assumed.
        """
        rows = {r["id"]: r for r in
                ({"id": r.record.id, "state": r.state, "check": r.record.check}
                 for r in integrity.run(self.k))}
        if "CP-RG-008" not in rows:
            self.skipTest("CP-RG-008 not present in this instance")
        self.assertNotEqual(rows["CP-RG-008"]["state"], "UNDECLARED",
                            "CP-RG-008 declares a check, so it is bound or unbound, never undeclared")


if __name__ == "__main__":
    unittest.main()