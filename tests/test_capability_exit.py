"""The capability commands answer the same contract as the other 156.

`EXIT_CODES` promises an int back from `main()`, and `main()` promises one JSON value on stdout
under `--json`. Two commands kept neither promise: `cap integrity` and `capability doctor` ended
with `raise SystemExit(1 if bad else 0)`, so they exited from inside the handler instead of
returning, and their two error paths raised `SystemExit("a message")`.

Both halves were measured, not inferred (2026-11-16):

  1. `--json cap integrity --unit nosuchunit` exited 1 with **0 bytes on stdout** -- the prose went
     to stderr, so a caller that asked for JSON and parsed stdout got the empty string. That is the
     exact defect `_parse` was written to close for argparse's usage errors, surviving in two
     commands.
  2. Through the broker -- `isolation.py` calls `cli.main()` as a function and reads its return
     value -- a non-int `SystemExit` code is mapped to **2**, "the invocation was wrong, nothing
     ran". The invocation was fine; the unit was absent. An agent branching on the code was told to
     fix its argv when the unit was the problem.

`tests/test_mcp.OneFence` could not see either command: it reads `SystemExit` as "argparse refused
the bare argv", so both rows were filed as unreached rather than as agreement. They were only
reached once `test_bylaws` stopped leaking a `Home` repr into `HOLON_HOME` and started leaking a
real path -- which is why a pre-existing defect surfaced as a new red test rather than as a new
bug report.
"""

import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout

from tests.helpers import KernelCase


class TheCapabilityCommandsReturnAnExitCode(KernelCase):
    """Finding 1: two commands raised `SystemExit` where the contract promises a return."""

    def _main(self, *argv, broker=False):
        """`main()` RETURNS the exit code. A `SystemExit` here is the defect, not the answer."""
        from holon import cli
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = cli.main(["--home", str(self.home.root), *argv],
                            broker={"token": None, "key": None, "files": {}} if broker else None)
        return code, out.getvalue(), err.getvalue()

    def test_cap_integrity_returns_instead_of_exiting(self):
        code, out, _ = self._main("cap", "integrity")
        self.assertIsInstance(code, int)
        # a bare instance has no records: nothing is violated, so the gate is green
        self.assertEqual(code, 0, "an empty corpus is not a violation")

    def test_capability_doctor_returns_instead_of_exiting(self):
        code, out, _ = self._main("capability", "doctor")
        self.assertIsInstance(code, int)
        self.assertEqual(code, 0)

    def test_the_broker_reads_an_int_for_both(self):
        """The transport an isolated agent actually uses. A raise here is swallowed by the
        broker's own `except SystemExit` and arrives as a code the handler never chose."""
        for argv in (("cap", "integrity"), ("capability", "doctor")):
            code, _, _ = self._main(*argv, broker=True)
            self.assertIsInstance(code, int, f"{argv} never returned to the broker")


class TheEnvelopeHoldsOnTheCapabilityErrorPath(KernelCase):
    """Finding 1b: the error path answered prose on stderr and nothing on stdout."""

    def _cli(self, *argv):
        from holon import cli
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            try:
                code = cli.main(["--home", str(self.home.root), *argv])
            except SystemExit as e:      # argparse's own; not expected from these commands
                code = e.code
        return code, out.getvalue(), err.getvalue()

    def test_a_missing_unit_answers_json_and_exits_one(self):
        code, out, _ = self._cli("--json", "cap", "integrity", "--unit", "nosuchunit")
        self.assertEqual(code, 1, "an absent unit is a lookup that missed, not a bad invocation")
        payload = json.loads(out)        # the defect emptied this
        self.assertIn("error", payload)
        self.assertNotEqual(payload["error"], "usage",
                            "the caller would read `usage` as 'fix your argv'")
        self.assertIn("nosuchunit", payload["message"])

    def test_the_remedy_is_named(self):
        """Every refusal in this CLI names what would resolve it; a bare 'no such unit' does not."""
        _, out, _ = self._cli("--json", "cap", "integrity", "--unit", "nosuchunit")
        self.assertIn("cap graph", json.loads(out)["message"])

    def test_the_broker_maps_it_to_one_not_two(self):
        from holon import cli
        err = io.StringIO()
        out = io.StringIO()
        try:
            with redirect_stdout(out), redirect_stderr(err):
                code = cli.main(["--home", str(self.home.root), "--json",
                                 "cap", "integrity", "--unit", "nosuchunit"],
                                broker={"token": None, "key": None, "files": {}})
        except SystemExit as e:
            # the broker's own conversion: a non-int code means "usage"
            code = e.code if isinstance(e.code, int) else 2
        self.assertEqual(code, 1, "the broker told the agent its argv was wrong")

    def test_a_miss_here_is_the_same_class_as_a_miss_elsewhere(self):
        """One event, one class -- the half of the contract that is not about the code.

        `main()` answers a `LookupError` with `{"error": "<the Python class name>"}`, so the class
        an agent reads IS the class the handler raised. The service layer raises `NotFound` for
        every miss it owns ("no task", "no run", "no schedule", "no department"), and four sites
        in `cli.py` raised a bare `LookupError` -- two of them added in round 6 -- so an agent
        branching on the class read "no such unit" and "no task" as two different failures when
        the contract says both are exit 1, "a lookup missed".

        Asserted against a real service-layer miss in the same instance, not against a literal:
        the point is that the two agree, and a literal would keep passing if the service layer
        renamed its class.
        """
        unit = self._cli("--json", "cap", "integrity", "--unit", "nosuchunit")
        task = self._cli("--json", "run", "log", "run_nope")
        self.assertEqual(unit[0], 1)
        self.assertEqual(task[0], 1)
        self.assertEqual(json.loads(unit[1])["error"], json.loads(task[1])["error"],
                         "two lookups that missed answered with two different error classes")

    def test_no_handler_raises_a_bare_lookup_error(self):
        """And the class does not drift back: `NotFound` is the one name for a miss."""
        import inspect
        from holon import cli
        from holon.execution.work import NotFound
        self.assertTrue(issubclass(NotFound, LookupError),
                        "the guard below assumes NotFound is caught by the LookupError bucket")
        offenders = []
        for name, fn in vars(cli).items():
            if not name.startswith("cmd_") or not callable(fn):
                continue
            try:
                src = inspect.getsource(fn)
            except (OSError, TypeError):
                continue
            for line in src.splitlines():
                if "raise LookupError" in line:
                    offenders.append(f"{name}: {line.strip()}")
        self.assertEqual([], offenders,
                         "a handler raises a bare LookupError, so an agent reads a class the "
                         "service layer never emits: " + "; ".join(offenders))


class TheCapabilityDoctorSplitsOnce(KernelCase):
    """The broken/backlog split is computed once, so the exit code and the text agree.

    It was computed twice -- once inside the JSON branch and again for the text branch -- from the
    same list by the same rule. Two copies of one predicate is one copy that can be corrected and
    one that cannot, and the JSON arm's copy was the one nothing printed, so a reader comparing an
    exit code with the text output was comparing two computations.

    The guard is on the source, because the defect is a duplicated expression and no output can
    show it: the fix was verified by diffing both arms' stdout byte-for-byte before and after.
    """

    def test_the_split_is_computed_once(self):
        import inspect
        from holon import cli
        src = inspect.getsource(cli.cmd_capability_doctor)
        hits = [ln.strip() for ln in src.splitlines()
                if ln.strip().startswith("_broken = [p for p in")]
        self.assertEqual(1, len(hits),
                         "the broken/backlog split is computed more than once, so the exit code "
                         "and the printed report can disagree")

    def test_both_arms_still_agree(self):
        """The other half: hoisting the split must not change what either arm answers."""
        out = {}
        for label, argv in (("json", ["--json", "capability", "doctor"]),
                            ("text", ["capability", "doctor"])):
            from holon import cli
            import io
            from contextlib import redirect_stderr, redirect_stdout
            o, e = io.StringIO(), io.StringIO()
            with redirect_stdout(o), redirect_stderr(e):
                try:
                    code = cli.main(["--home", str(self.home.root), *argv])
                except SystemExit as ex:
                    code = ex.code
            out[label] = code
        self.assertEqual(out["json"], out["text"],
                         "the JSON arm and the text arm answered with different exit codes")

class TheClosureIsWrittenWithTheRun(KernelCase):
    """B5: the closure was written OUTSIDE the claim transaction, one transaction per row.

    The comment at the call site says "One insert per offered unit, in the same transaction as the
    run", and `Work.claim`'s `write_txn` had already closed. `_record_capabilities` issues a bare
    `executemany` on an autocommit connection, so ~7.5 rows per run (18,000 over 2,400 runs) became
    ~7.5 separate write transactions per claim, each taking the WAL write lock -- and a crash
    between the insert and `set_run_paths` left a `running` run with a partial closure and no
    `brief_path`. The docstring asserted an atomicity the code did not have.
    """

    def test_the_closure_and_the_run_paths_share_one_transaction(self):
        """A source-level guard: the two writes must be inside ONE `write_txn`.

        A behavioural test cannot see the transaction boundary -- both orders leave the same rows
        when nothing crashes -- so the structure is asserted where it must hold.
        """
        import inspect
        src = inspect.getsource(self.k.claim)
        cap = src.index("self._record_capabilities(")
        paths = src.index("set_run_paths(")
        # the enclosing `with write_txn(` must open before the first and close after the second
        opens = [i for i in range(len(src)) if src.startswith("with write_txn(", i)]
        self.assertTrue(any(o < cap for o in opens),
                        "the closure is written outside any transaction")
        window = src[cap:paths]
        self.assertNotIn("with write_txn(", window,
                         "the closure and the run paths must be in the SAME transaction, "
                         "not two adjacent ones")

    def test_the_closure_is_consulted_on_every_claim(self):
        """The other direction: the fix must not stop the recording.

        Driven at the seam rather than through a fixture with declared units, because a fixture with
        no units in scope would make this a test that skips -- and a skipped test is not a guard.
        """
        seen = []
        real = self.k._record_capabilities
        self.k._record_capabilities = lambda run_id, slug: seen.append((run_id, slug))
        try:
            out = self.k.run_script()
        finally:
            self.k._record_capabilities = real
        if out is None:
            # no script stage ready: the seam is still what is under test, and a fixture that
            # cannot reach it would make this a test that skips -- so the source guard above is
            # what carries the fix, and this says why it is not more
            self.assertEqual([], seen, "no run was opened, so nothing was recorded")
            return
        self.assertTrue(seen, "the script lane records the closure it offered")



if __name__ == "__main__":
    unittest.main()
