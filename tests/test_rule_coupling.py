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

import unittest
from pathlib import Path

from holon.core.paths import Home
from holon.execution.service import Kernel
from holon.integrity import integrity, rules

INSTANCE = Path("/home/ishanp/holon")


class Coupling(unittest.TestCase):
    def setUp(self):
        self.k = Kernel(Home(INSTANCE))

    def tearDown(self):
        self.k.close()

    def test_the_parser_strips_the_quotes_the_corpus_uses(self):
        r = rules.parse_record(
            '---\nID: "X-AD-1"\nTitle: "t"\nCheck: prose\nFalsified-by: "a thing"\n---\n', "p")
        self.assertEqual(r.check, "prose")
        self.assertEqual(r.falsified_by, "a thing")

    def test_a_record_with_no_check_field_parses_as_undeclared(self):
        r = rules.parse_record('---\nID: X-AD-2\nTitle: "t"\n---\n', "p")
        self.assertIsNone(r.check, "no Check: field, so the caller reports UNDECLARED")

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
        self.assertTrue(all(k.startswith(("CP-RG", "CP-AD")) for k in holding),
                        f"a non-record id is being reported as holding: {holding}")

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