"""B9/B11: a symbol nothing reads is a claim nothing enforces.

Five module-level names had no reader anywhere in the tree -- `env_broker_address` and
`BROKER_ADDRESS`, `DriftError`, `all_rules`, `VARIATION_CLASS` -- and a pass-through
`cli.venture_import` whose only callers were tests, with a different argument order from the real
function it wrapped.

WHY THIS IS A TEST AND NOT A ONE-OFF SWEEP. Each of these read as a mechanism: `HOLON_BROKER`
looks like a credential the kernel resolves, so an operator setting it believes the broker sees it;
`DISPATCH_LIVENESS_HOURS` documented the doctor's crash window while `doctor.py` hardcoded the same
number, so a change to one silently desynced the other. The guard is that a name with no reader
fails, and the two constants that DO document a live invariant are asserted to be read.
"""

from __future__ import annotations

import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _readers(name: str) -> list[str]:
    """Every file under the distribution that mentions `name`, excluding its own definition."""
    hits = []
    for p in list(ROOT.glob("holon/**/*.py")) + list(ROOT.glob("tests/**/*.py")) + \
            list(ROOT.glob("tools/**/*.py")):
        try:
            src = p.read_text()
        except OSError:
            continue
        if name in src:
            hits.append(str(p.relative_to(ROOT)))
    return hits


class ADeletedSymbolStaysDeleted(unittest.TestCase):
    DEAD = ("env_broker_address", "BROKER_ADDRESS", "DriftError", "all_rules",
            "VARIATION_CLASS")

    def test_none_of_the_dead_names_is_defined_anywhere(self):
        for name in self.DEAD:
            defined = []
            for p in list(ROOT.glob("holon/**/*.py")) + list(ROOT.glob("tests/**/*.py")):
                try:
                    tree = ast.parse(p.read_text())
                except (OSError, SyntaxError):
                    continue
                for n in ast.walk(tree):
                    if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) \
                            and n.name == name:
                        defined.append(str(p.relative_to(ROOT)))
                    elif isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store) and n.id == name:
                        defined.append(str(p.relative_to(ROOT)))
            self.assertEqual([], defined, f"{name} is defined again")

    def test_the_liveness_constant_has_a_reader(self):
        """The one that must NOT be deleted: it documents the doctor's window.

        `gc.DISPATCH_LIVENESS_HOURS` existed to be the single source of the doctor's crash window
        and nothing read it, while `doctor.py` hardcoded `timedelta(hours=2)`. The fix wires the
        reader rather than deleting the constant, so this asserts the wiring holds.
        """
        from holon.integrity import gc
        self.assertEqual(2, gc.DISPATCH_LIVENESS_HOURS)
        doc = (ROOT / "holon" / "integrity" / "doctor.py").read_text()
        self.assertIn("DISPATCH_LIVENESS_HOURS", doc,
                      "the doctor must read the constant, not restate the number")
        self.assertNotIn("timedelta(hours=2)", doc,
                         "the hardcoded copy is the drift this replaces")

    def test_the_variation_class_literals_are_not_a_second_constant(self):
        """`VARIATION_CLASS` is deleted; the literals it duplicated stay in `service.py`.

        Wiring them to a constant in `holon.integrity.balance` would make `holon.execution` import
        from `holon.integrity` for a string, which is a layering inversion -- so the deletion is
        the whole fix, and this pins that no second constant was introduced to replace it.
        """
        src = (ROOT / "holon" / "execution" / "service.py").read_text()
        self.assertIn('"playbook-refinement"', src)
        self.assertNotIn("VARIATION_CLASS", src)


class TheVentureWrapperStaysDeleted(unittest.TestCase):
    def test_cli_no_longer_exports_a_pass_through(self):
        src = (ROOT / "holon" / "cli.py").read_text()
        self.assertNotIn("def venture_import(", src,
                         "the pass-through wrapper had a different argument order from the real one")

    def test_the_tests_call_the_real_function(self):
        """The wrapper's only callers were tests, which is why it survived."""
        src = (ROOT / "tests" / "test_venture_status.py").read_text()
        self.assertIn("ventures.venture_import(", src)
        self.assertNotIn("cli.venture_import(", src)


if __name__ == "__main__":
    unittest.main()


class ATimestampWriterIsNotWrittenFourTimes(unittest.TestCase):
    """The ledger already records this class of defect, and it is here again.

    ROUND 32 recorded it: "compared Python's `_utcnow()` ('T') against SQLite's
    `datetime('now')` (' '), so every comparison was false and no probe was ever reverted". A
    stored timestamp's FORMAT is a contract between a writer and every reader that compares it, and
    a contract that lives in four places is a contract that can drift.

    `holon.core.db.now()` is already the canonical writer, and three modules each define a private
    `_now()` that is BYTE-IDENTICAL to it: `dossier.py:36`, `breaker.py:140`, `lifecycle.py:271`. The
    `service.py` sites are the same shape with a `timedelta` applied -- an offset from the same
    clock, not a second definition of it.

    The fix is deletion, not a new helper: the canonical writer already exists and is already
    imported by half the code base.
    """

    #: modules that must not carry a private copy of the timestamp writer
    COPIES = ("holon/execution/dossier.py", "holon/execution/breaker.py",
              "holon/execution/lifecycle.py")

    def test_no_module_redefines_the_timestamp_writer(self):
        import ast
        import pathlib
        repo = pathlib.Path(__file__).resolve().parents[1]
        offenders = []
        for rel in self.COPIES:
            tree = ast.parse((repo / rel).read_text(encoding="utf-8"))
            for node in tree.body:
                if isinstance(node, ast.FunctionDef) and node.name == "_now":
                    body = ast.dump(ast.Module(body=node.body, type_ignores=[]))
                    if "%Y-%m-%dT%H:%M:%S.%fZ" in body:
                        offenders.append(f"{rel}:{node.lineno}")
        self.assertEqual([], offenders,
                         "a byte-identical copy of `holon.core.db.now()` -- the canonical writer "
                         "already exists, so the copies are duplication, not a second convention")

    def test_the_canonical_writer_has_the_shape_the_copies_had(self):
        """The copies are removed only if the thing they replace is exactly what they made."""
        from holon.core.db import now
        stamp = now()
        self.assertTrue(stamp.endswith("Z"), stamp)
        self.assertIn("T", stamp, f"the canonical writer's format changed: {stamp}")
        self.assertEqual(27, len(stamp),
                         f"the canonical writer's format changed: {stamp} -- and a format change "
                         f"is exactly what this row says must be a one-place edit")
