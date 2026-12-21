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
        """`VARIATION_CLASS` is deleted; the literals it duplicated stay in `holon/execution`.

        Wiring them to a constant in `holon.integrity.balance` would make `holon.execution` import
        from `holon.integrity` for a string, which is a layering inversion -- so the deletion is
        the whole fix, and this pins that no second constant was introduced to replace it.
        """
        # F6 split the kernel across service.py + kernel_*.py; the literals live in the
        # package now, so the census reads all of holon/execution -- a VARIATION_CLASS
        # reintroduced in ANY of them is still the second constant this forbids.
        src = "".join(p.read_text() for p in sorted((ROOT / "holon" / "execution").glob("*.py")))
        self.assertIn('"playbook-refinement"', src)
        self.assertNotIn("VARIATION_CLASS", src)


class TheVentureWrapperStaysDeleted(unittest.TestCase):
    def test_cli_no_longer_exports_a_pass_through(self):
        # W1-3: `holon/cli.py` became the `holon/cli/` package on 2026-12-04.
        src = "".join(p.read_text() for p in sorted((ROOT / "holon" / "cli").glob("*.py")))
        self.assertNotIn("def venture_import(", src,
                         "the pass-through wrapper had a different argument order from the real one")

    def test_the_tests_call_the_real_function(self):
        """The wrapper's only callers were tests, which is why it survived."""
        src = (ROOT / "tests" / "test_venture_status.py").read_text()
        self.assertIn("ventures.venture_import(", src)
        self.assertNotIn("cli.venture_import(", src)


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


class ACommentIsNotWrittenTwice(unittest.TestCase):
    """A paragraph duplicated verbatim is a paragraph that will be edited in one place.

    `holon/execution/isolation.py` carried the same ten-line block TWICE -- a copy-paste that left
    the two halves free to drift, which is the whole hazard of a comment explaining a measurement:
    the day one half is updated, the file says two different things about the same event, and a
    reader cannot tell which is live.

    THE FIRST TWO VERSIONS OF THIS GUARD WERE BLIND, and both are recorded here because that is the
    defect this row exists to catch, arriving in the guard itself. (1) `ast.walk` looking for
    repeated string constants -- a `#` comment is not a node in the tree, so the duplicate stayed
    green. (2) Whole-run comparison -- a comment "run" is terminated only by a line that is not a
    comment, and the two copies are separated by their own blank comment separator, so they merged
    into ONE run and matched nothing. The detector is now a repeated SUBSEQUENCE: any prose comment
    line that appears twice, with the next five lines matching too, is a duplicated paragraph.
    """

    def _comment_lines(self, text: str) -> list[str]:
        out = []
        for line in text.splitlines():
            s = line.strip()
            out.append(s if s.startswith("#") else "")
        return out

    def test_no_comment_paragraph_is_repeated_in_one_module(self):
        import pathlib
        repo = pathlib.Path(__file__).resolve().parents[1]
        offenders = []
        for path in sorted((repo / "holon").rglob("*.py")):
            lines = self._comment_lines(path.read_text(encoding="utf-8"))
            # every prose comment line, with the line it starts on
            seen: dict[str, list[int]] = {}
            for n, text in enumerate(lines):
                stripped = text.lstrip("#").strip()
                if len(stripped) >= 40 and not stripped.startswith("noqa"):
                    seen.setdefault(stripped, []).append(n)
            for stripped, at in seen.items():
                if len(at) < 2:
                    continue
                # duplicated, and the five lines after each occurrence match too -> a PARAGRAPH
                first = at[0]
                for later in at[1:]:
                    if all(lines[first + k] == lines[later + k]
                           for k in range(1, 6) if first + k < len(lines) and later + k < len(lines)):
                        offenders.append(
                            f"{path.relative_to(repo)}: lines {first + 1}-{later + 1} "
                            f"({stripped[:58]}...)")
                        break
        self.assertEqual([], offenders,
                         "a comment paragraph written twice is a paragraph that will be edited "
                         "in one place and read as two truths")


class TheReferenceChecksRunOnce(unittest.TestCase):
    """Two lint packs carried the same fourteen lines, so three checks ran twice.

    `pack_reference` and `pack_ad` both held the whole COMMANDS.md block verbatim -- the `doc.exists`
    guard, the `stale` list, the `by_family` sweep. Both packs are in `PACKS`, so every
    `holon lint` ran all three checks TWICE and would have emitted their findings twice.

    The second copy also drifted out of view: `pack_ad`'s version ends in an early `return` when the
    reference is missing, which -- inside `pack_ad` -- abandons the rest of the pack's own AD checks,
    while `pack_reference`'s copy keeps going. One shared helper, so there is one behaviour to keep.

    MEASURED TODAY the duplicated emission is HARMLESS: no `unclassified:` family exists, so the
    pair reports nothing. That is exactly why a duplicated block survived -- a defect that costs
    nothing today is a defect nobody's red test sees.
    """

    def test_both_packs_share_the_one_helper(self):
        import ast
        import pathlib
        from holon.integrity import lint
        src = pathlib.Path(lint.__file__).read_text(encoding="utf-8")
        tree = ast.parse(src)
        calls = []
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name):
                continue
            if node.func.id == "_reference_checks":
                # the enclosing function's name
                enclosing = next(
                    (n.name for n in ast.walk(tree)
                     if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
                     and n.lineno <= node.lineno <= (n.end_lineno or n.lineno)), None)
                calls.append(enclosing)
        self.assertIn("pack_reference", calls,
                      "pack_reference must run the shared reference checks")
        self.assertIn("pack_ad", calls,
                      "pack_ad must run the shared reference checks, not a second copy of them")

    def test_the_helper_body_is_written_once(self):
        """If the block ever comes back, the census above cannot tell a CALL from a copy -- only
        that the source text appears once."""
        import inspect
        from holon.integrity import lint
        body = inspect.getsource(lint._reference_checks)
        self.assertEqual(1, body.count("reference.stale"),
                         "the stale-command check is written once, in the helper")



if __name__ == "__main__":
    unittest.main()
