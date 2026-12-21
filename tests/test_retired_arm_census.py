"""The sibling-arm census: one mechanism, several readers, and a class of defect between them.

A mechanism that marks a state in its output — `ok=None, retired=True` — must have EVERY consumer
test the mark, not the value's truthiness. `None` is falsy, so `if not r["ok"]` silently reads a
retired check as a failing one. Each consumer passes every test that exercises it alone, so the
defect is invisible to a per-consumer test; only a census over the consumers sees it.

Measured 2026-11-27 on this tree, after `cli.py` was fixed in `4904c03` and `doctor.py` in
`873d5af`: **three** consumers of `run_smoke`'s shape tested truthiness on `ok` — the printer (fixed),
`doctor.py`'s smoke arm (fixed), `service.py`'s claim gate (fixed here, and it is the one that
stops an agent claiming work), and `context.py`'s capability posture (fixed here). Five instances
of one class in a single tree in one day.

THE GUARD IS A SOURCE ORACLE, and that is deliberate. A behavioural test cannot ask "does every
consumer of this shape test the mark" — the consumers are call sites, and a missing guard is a
source-level property. So this walks the tree for the producers of the shape and asserts each
reader carries the guard. When a new reader is added and forgets, this fails.
"""

import re
from pathlib import Path

from tests.helpers import KernelCase

ROOT = Path(__file__).resolve().parent.parent

# The producer that defines the shape: it writes `ok` and, when the item is retired, `ok=None`.
# A reader that tests `not r["ok"]` therefore reads "retired" as "failing".
# F6 split moved the smoke sweep out of service.py: the mark is now written in kernel_checks.py
# (`{"ok": None, "retired": True, ...}`), which is the file this census must keep watching.
PRODUCERS = ("holon/execution/kernel_checks.py",)

# Every file that reads a `run_smoke`-shaped result. Adding a reader without adding it here fails
# nothing, so the test also re-derives the list from the source below -- this list is the review
# surface, and the derivation is the gate.
READERS = (
    "holon/cli/work.py",         # the printer -- fixed in 4904c03, moved in W1-3
    "holon/integrity/doctor.py",    # the smoke arm -- fixed in 873d5af
    "holon/execution/service.py",   # the claim gate -- fixed here
    "holon/capabilities/context.py",  # the capability posture -- fixed here
)


class EveryReaderOfTheRetiredMarkTestsTheMark(KernelCase):
    def test_every_reader_carries_the_guard(self):
        """A reader of the shape must name `retired`; one that does not reads None as failure."""
        missing = []
        for rel in READERS:
            src = (ROOT / rel).read_text()
            # Do the file's smoke-reading lines test the mark, or only the value?
            guarded = re.search(r'\bretired\b', src) is not None
            if not guarded:
                missing.append(rel)
        self.assertEqual(missing, [],
                         f"these readers of the retired shape never name `retired`, so "
                         f"`ok=None` reads as a failure: {missing}")

    def test_the_producer_still_marks_retired(self):
        """If the producer stops marking it, every guard above becomes dead and this says so."""
        for rel in PRODUCERS:
            src = (ROOT / rel).read_text()
            self.assertIn('"retired"', src,
                          f"{rel} no longer writes the retired mark, so the readers' "
                          f"guards are unreachable")

    def test_the_census_finds_a_reader_that_is_not_hand_written(self):
        """The gate must not depend on the list above being complete, and it must not cry wolf.

        THE RULE, and it took four attempts to find it: flag a line only when the line's OWN
        comprehension iterates a smoke read. `for r in k.smoke_results() if not r["ok"]` is the
        defect; `for c in checks if not c["ok"]` (machine checks) and `for s in _st.get("slots", [])`
        (a slot) are not — `ok` is also a slot's and a guard's field, and every heuristic wider than
        this flagged working code. Greping the whole file did not work either: a comment naming the
        shape satisfied it, so the mutation this test was built to catch slipped past. Both failures
        were found by rehearsing the mutation against the guard, which is the only way to know.

        This is what catches a reader added next week by someone who never saw the list.
        """
        offenders = []
        # THE LIVE PACKAGE, NOT EVERY NESTED COPY. `rglob` from the root also walks `_kernel/`,
        # `_wt/`, `build/` and `.pristine/` -- vendored checkouts of this same tree, whose files
        # are archives, not code. Scoping to `holon/` is what makes this a census of the running
        # system; a census over every copy on disk would fail on history and fix nothing.
        # A comprehension over a smoke read, whose body tests `ok` truthiness. SEARCHED ACROSS
        # LINES, because this tree wraps its comprehensions — `for r in k.smoke_results()` on one
        # line and `if not r["ok"]}` two below — and a per-line search reports clean over exactly
        # the shape that carries the defect. The mutation this test was built to catch slipped
        # past a line-scoped version for that reason.
        defect = re.compile(
            r'for\s+\w+\s+in\s+[^\n]*?\b(smoke_results|run_smoke|_smoke_payload)\b'
            r'.*?if\s+not\s+\w+(?:\.get\(["\']ok["\']\)|\[["\']ok["\']\])', re.S)
        for path in sorted((ROOT / "holon").rglob("*.py")):
            rel = path.relative_to(ROOT).as_posix()
            text = path.read_text()
            # A comment between the two halves is a real possibility here (the tree explains the
            # guard in place), so strip comments and blank lines before matching — otherwise the
            # census reads its own explanation as an absence of the guard.
            clean = re.sub(r'#[^\n]*', '', text)
            for m in defect.finditer(clean):
                where = clean[:m.start()].count("\n") + 1
                if "retired" in clean[m.start():m.end()]:
                    continue
                # The snippet comes from the CLEANED text, because the match positions are
                # indices into it: reporting from `text` pointed at a line ~40 lines below the
                # defect and sent me to look at a Notion path that had nothing to do with it.
                snippet = " ".join(clean[m.start():m.end()].split())[:80]
                offenders.append(f"{rel}:{where}  {snippet}")
        self.assertEqual(offenders, [],
                         f"these smoke readers test truthiness on an `ok` that can be None "
                         f"(a retired check) with no `retired` test on the line: {offenders}")
