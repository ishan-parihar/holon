"""Every field on `Claimant` is read by the claim, or it is a field that lies.

`Claimant` is the claim's whole input: the kernel builds one per dispatch and `Work.claim` reads
it. A field nothing reads is worse than dead code -- it is a fact the kernel computes (at the cost
of a query) and every reader assumes is honoured. `is_ceo` cost an `org.ceo()` lookup on EVERY
claim, and `is_head` was set from the employee row, while neither was consulted anywhere: the
executive reach that looks like it would need them is `in_executive`, a different field.

The guard is a source scan rather than a test per field, because the population is "every field",
and a per-field test cannot notice the next one added.
"""
import dataclasses
import pathlib
import re
import unittest

from holon.execution.work import Claimant

REPO = pathlib.Path(__file__).resolve().parent.parent


class EveryClaimantFieldIsReadCase(unittest.TestCase):

    def _fields(self):
        return [f.name for f in dataclasses.fields(Claimant)]

    def _reads(self, name):
        """`who.<name>` or `claimant.<name>` anywhere under holon/ -- the two names a Claimant is
        held by in the kernel."""
        pat = re.compile(rf"\b(?:who|claimant)\.{re.escape(name)}\b")
        hits = []
        for p in (REPO / "holon").rglob("*.py"):
            if pat.search(p.read_text()):
                hits.append(p)
        return hits

    def test_every_field_is_read_somewhere(self):
        dead = [f for f in self._fields() if not self._reads(f)]
        self.assertEqual(dead, [],
                         f"Claimant fields nothing reads (a fact the kernel computes and no "
                         f"reader honours): {dead}")

    def test_the_claim_still_has_the_fields_it_uses(self):
        """The guard on the guard: if the scan matched nothing at all, every field would read as
        dead and the test above would be vacuous in the other direction."""
        for name in ("id", "dept_id", "stages", "in_executive", "task_classes"):
            self.assertTrue(self._reads(name), f"{name} must be read by the claim")


if __name__ == "__main__":
    unittest.main()