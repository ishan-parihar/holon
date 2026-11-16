"""`the money rule moves to the Streams table, and the sign moves with it` (holon, 2026-11-12)
plus `the sign is the stream's declared meaning, not the title's` (2026-11-17).

The defect this guards, found by a real audit of the live workspace and confirmed in code:
the migration read a row's `Value` from the **title tail** (`migrate_logbook_schema.money_value`
splits on the last `|` and parses the rest), so an expense logged as `Expense | 450` kept
`+450`. The verifier's guard was `signed > 0` — "at least one row is negative" — which a
single correct row satisfies no matter how many others are wrong. Reported money-in and
money-out were therefore **nets**: measured on the live log, 11 expense rows carrying
`+27,259.00` and one income row carrying `-1,700.00`, understating the all-time drain by
exactly `25,559.00`.

So two assertions, and both must hold: the rule is correct, and the guard would fail if it
were not.
"""

from __future__ import annotations

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "tools"))

import lifeos_rules as R  # noqa: E402


class TestTheSignFollowsTheClass(unittest.TestCase):
    """AD-004: the unit is the type of the number, and the type decides the sign."""

    def test_income_reads_positive_and_expense_negative(self):
        for value, want in ((1, True), (0.01, True), (-1, False), (0, False)):
            with self.subTest(cls="income", value=value):
                self.assertEqual(R.sign_ok(R.INCOME, value), want)
        for value, want in ((-1, True), (-0.01, True), (1, False), (0, False)):
            with self.subTest(cls="expense", value=value):
                self.assertEqual(R.sign_ok(R.EXPENSE, value), want)

    def test_a_transfer_may_carry_either_sign_as_written(self):
        """The stream's own Value Means: 'INR, sign as written'."""
        for value in (-12000, 0, 5000):
            with self.subTest(value=value):
                self.assertTrue(R.sign_ok(R.TRANSFER, value))

    def test_a_balance_is_a_stock_and_is_not_signed_by_this_rule(self):
        """A balance is measured at a time; its sign is not a rule about direction."""
        for value in (-500, 0, 10074):
            with self.subTest(value=value):
                self.assertTrue(R.sign_ok(R.BALANCE, value))

    def test_a_row_with_no_value_is_not_wrong(self):
        """It is a row with nothing to read — not a row with the wrong sign."""
        for cls in (R.INCOME, R.EXPENSE, R.TRANSFER, R.BALANCE, R.NON_MONEY):
            with self.subTest(cls=cls):
                self.assertTrue(R.sign_ok(cls, None))

    def test_the_guard_fails_on_the_defect_this_audit_found(self):
        """The regression, as it was measured: an expense carrying a positive Value.

        If `sign_ok` ever returns True for this, the nets are back and nothing above it
        can tell — which is exactly how the defect survived a green verifier.
        """
        self.assertFalse(R.sign_ok(R.EXPENSE, 450.0),
                         "an expense with a positive Value passed the sign rule")
        self.assertFalse(R.sign_ok(R.INCOME, -1700.0),
                         "an income with a negative Value passed the sign rule")

    def test_the_rule_is_not_restated_by_its_callers(self):
        """One rule, one home. A caller that re-derives the sign is a second rule."""
        src = (pathlib.Path(__file__).resolve().parent.parent
               / "tools" / "verify_trajectory.py").read_text()
        self.assertIn("R.sign_ok(", src, "the verifier does not call the shared rule")
        self.assertNotIn("cls == R.INCOME and v < 0", src,
                         "the verifier restates the sign rule instead of calling it")


if __name__ == "__main__":
    unittest.main(verbosity=2)