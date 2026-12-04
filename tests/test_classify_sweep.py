"""The failure sweep must be able to change its mind about `unknown`.

Guards for the 2026-11-21 automation re-architecture
(`docs/design/2026-11-21-automation-rearchitecture.md` §4g).

THE DEFECT. `classify_failures` selects `failure_class IS NULL`, so it fills in runs that ended
before the rule existed -- 362 of them, as its docstring says. But `_close_run` writes the STRING
`'unknown'` when the log does not match any pattern, and `'unknown' IS NOT NULL`. So every run that
the classifier looked at and could not explain is **permanently excluded from ever being looked at
again**.

Measured live 2026-11-21: 253 rows carry `'unknown'`, all recent, 604 of the unclassified failures
still have a non-empty log, and the dominant signature in them is `driver timed out after 3600s` --
which `_DEADLINE` matches. The evidence was there and the sweep could not reach it.

WHY IT MATTERS BEYOND TIDINESS. The breaker's disposition table keys on the class. A run stored as
`unknown` earns one probe; the same run correctly classed `deadline` earns an agent's retries. The
sweep is the only mechanism that can move a stored class, so a sweep that cannot revisit `unknown`
pins every undiagnosed failure to the wrong budget forever.

WHY NOT JUST WIDEN THE WHERE CLAUSE. Because `_close_run`'s class must win: a class written at
close time from a live log is better evidence than a re-read of a log that `gc` may since have
collected. So the sweep distinguishes "written as unknown" (revisit) from "written as something"
(keep), and a sweep that finds nothing leaves the row alone rather than downgrading it.
"""

from __future__ import annotations

import unittest
from pathlib import Path

from tests.helpers import KernelCase


class SweepRevisitsUnknownCase(KernelCase):
    def _log(self, name: str, text: str) -> str:
        d = self.workdir / "logs"
        d.mkdir(exist_ok=True)
        p = d / name
        p.write_text(text)
        return str(p)

    def _failed_run(self, cls, log_path):
        """A failed run row with `log_path` and `failure_class` set as the kernel would set them.

        Driven through the kernel's own closure so every foreign key holds, then adjusted: the
        point under test is the SWEEP's selection, not the closure.
        """
        from holon.execution.work import Claimant
        k = self.k
        w = k.add_script_work("w", "do it", "echo x", dept="eng",
                              workdir=str(self.workdir), author="emp:" + self.hod)
        k.work.decide(w["approval"]["id"], "approve", "fine")
        node = k.work.latest(w["work"]["id"], "execute")
        got = k.work.claim(Claimant(), ["execute"], "script", node["id"], "tok", kernel=True)
        k.work._close_run(got[1]["id"], "failed", 1)
        k.wconn.execute("UPDATE runs SET log_path=?, failure_class=? WHERE id=?",
                        (log_path, cls, got[1]["id"]))

    def test_a_null_class_is_classified(self):
        log = self._log("a.log", "hello\n--- stderr ---\ndriver timed out after 3600s\n")
        self._failed_run(None, log)
        self.k.work.classify_failures()
        row = self.k.wconn.execute("SELECT failure_class FROM runs WHERE id=(SELECT id FROM runs LIMIT 1)").fetchone()
        self.assertEqual(row["failure_class"], "deadline")

    def test_an_unknown_class_is_revisited(self):
        """The defect: `'unknown'` is not NULL, so the sweep stepped over it forever."""
        log = self._log("b.log", "hello\n--- stderr ---\ndriver timed out after 3600s\n")
        self._failed_run("unknown", log)
        self.k.work.classify_failures()
        row = self.k.wconn.execute("SELECT failure_class FROM runs WHERE id=(SELECT id FROM runs LIMIT 1)").fetchone()
        self.assertEqual(row["failure_class"], "deadline",
                         "a run stored as unknown must be re-read, not skipped")

    def test_a_real_class_is_never_overwritten(self):
        """`_close_run`'s answer is better evidence than a re-read.

        A class written at close time came from a log that existed then; `gc` may have collected it
        since. A sweep that overwrote `permission` because the log is now unreadable would be a
        downgrade dressed as a repair.
        """
        log = self._log("c.log", "hello\n--- stderr ---\nPermission denied\n")
        self._failed_run("permission", log)
        self.k.work.classify_failures()
        row = self.k.wconn.execute("SELECT failure_class FROM runs WHERE id=(SELECT id FROM runs LIMIT 1)").fetchone()
        self.assertEqual(row["failure_class"], "permission")

    def test_a_failure_with_no_log_keeps_its_unknown(self):
        # Nothing to read: the sweep must leave the row alone rather than invent a class.
        self._failed_run("unknown", str(self.workdir / "gone.log"))
        self.k.work.classify_failures()
        row = self.k.wconn.execute("SELECT failure_class FROM runs WHERE id=(SELECT id FROM runs LIMIT 1)").fetchone()
        self.assertEqual(row["failure_class"], "unknown",
                         "an unreadable log is not a licence to guess")

    def test_the_sweep_is_idempotent(self):
        log = self._log("d.log", "hello\n--- stderr ---\ndriver timed out after 3600s\n")
        self._failed_run(None, log)
        self.k.work.classify_failures()
        first = self.k.wconn.execute("SELECT failure_class FROM runs WHERE id=(SELECT id FROM runs LIMIT 1)").fetchone()[0]
        self.k.work.classify_failures()
        second = self.k.wconn.execute("SELECT failure_class FROM runs WHERE id=(SELECT id FROM runs LIMIT 1)").fetchone()[0]
        self.assertEqual(first, second)

    def test_the_sweep_reports_what_it_changed(self):
        """A sweep that changes rows must say how many and into what.

        It runs on the heartbeat, so a silent sweep is a sweep whose effect nobody can audit.
        """
        self._failed_run(
            None, self._log("e.log", "hi\n--- stderr ---\ndriver timed out after 3600s\n"))
        out = self.k.work.classify_failures()
        self.assertGreaterEqual(out["classified"], 1, "a sweep that changed a row says one")
        self.assertEqual(out["classes"].get("deadline"), 1, "and it says which class it found")

    def test_the_selection_includes_the_string_unknown(self):
        """A source-level guard: the WHERE clause must not exclude `'unknown'` by omission.

        The bug was one word -- `IS NULL` where `IS NULL OR = 'unknown'` was meant -- and no
        behavioural test can distinguish the two once every row happens to be classed.
        """
        import inspect
        from holon.execution import work as work_mod
        src = inspect.getsource(work_mod.Work.classify_failures)
        where = src[src.index("SELECT id, log_path"):src.index(").fetchall()")]
        self.assertIn("IS NULL", where)
        self.assertIn("unknown", where,
                      "the selection must name 'unknown', or those rows are never revisited")


class RateLimitClassified(unittest.TestCase):
    """The classifier half of the 2026-11-23 throttle defect."""

    def _classify(self, log: str) -> str:
        import tempfile
        from holon.execution.failure import classify_log
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "run.log"
            f.write_text(log)
            return classify_log(f)[0]

    def test_the_driers_429_line_is_rate_limit(self):
        log = ('[exit] 1\n'
               'dsh: RATE_LIMIT: 429: {"type":"rate_limit_error",'
               '"reason":"chain_throttled","message":"every provider in the chain is throttled"}')
        self.assertEqual(self._classify(log), "rate_limit")

    def test_an_inner_exit_line_does_not_steal_it(self):
        """The exact mechanism: the agent's probe printed [exit] 1 and command_error matched it."""
        log = '[exit] 1\ndsh: RATE_LIMIT: 429: chain_throttled'
        self.assertEqual(self._classify(log), "rate_limit",
                         "the driver's terminal line outranks an inner probe's exit")

    def test_agent_prose_quoting_a_429_is_not_a_throttle(self):
        """The result_landed lesson: the agent writes prose, and prose quotes."""
        self.assertNotEqual(
            self._classify('I saw a 429 earlier and worked around it.\n[exit] 0'),
            "rate_limit")

    def test_a_plain_non_zero_exit_is_still_command_error(self):
        # the signature is the driver's own header pair -- `[cwd]` then `[exit]` -- so a bare
        # `[exit]` line (an inner probe's) is deliberately NOT enough (measured 2026-11-25)
        self.assertEqual(self._classify('boom\n[cwd] /tmp/work\n[exit] 3'), "command_error")

    def test_rate_limit_is_in_the_vocabulary(self):
        """A class outside vocab.FAILURE_CLASSES is rewritten to 'unknown' by _known()."""
        from holon.core import vocab
        self.assertIn("rate_limit", vocab.FAILURE_CLASSES)

class ASettledUnknownIsNotRevisited(KernelCase):
    """A row the classifier already looked at and already wrote its findings for is DONE.

    THE FIXED POINT. The sweep selects `failure_class IS NULL OR failure_class = 'unknown'`, and an
    `unknown` row is re-selected by its own WHERE clause: the answer is written back unchanged, so
    the row is re-read and re-written on every sweep forever. Measured on a scratch instance with
    600 such rows: 19.2 s and 19.5 s on two consecutive calls, identical work -- and the file reads
    sit inside `with write_txn(...)`, so a concurrent CLI write failed with `database is locked`
    after 15.18 s (== `BUSY_TIMEOUT_MS`).

    The population is not large today -- MEASURED LIVE 2026-11-25: 24 rows in the sweep's set, of
    which 15 already carry evidence -- but the class coverage is what keeps it small (977 of 1,001
    runs named). The day coverage dips, the cost returns, and nothing surfaces it until a CLI write
    fails. And the sweep now runs on every heartbeat (`service.py:4484`), so it is not a command
    someone runs at their own pace.
    """

    def _log(self, name: str, text: str) -> str:
        d = self.workdir / "logs"
        d.mkdir(exist_ok=True)
        p = d / name
        p.write_text(text)
        return str(p)

    def _failed_run(self, cls, log_path, evidence=None):
        from holon.execution.work import Claimant
        k = self.k
        w = k.add_script_work("w", "do it", "echo x", dept="eng",
                              workdir=str(self.workdir), author="emp:" + self.hod)
        k.work.decide(w["approval"]["id"], "approve", "fine")
        node = k.work.latest(w["work"]["id"], "execute")
        got = k.work.claim(Claimant(), ["execute"], "script", node["id"], "tok", kernel=True)
        k.work._close_run(got[1]["id"], "failed", 1)
        k.wconn.execute("UPDATE runs SET log_path=?, failure_class=?, failure_evidence=? WHERE id=?",
                        (log_path, cls, evidence, got[1]["id"]))

    def _one_class(self):
        return self.k.wconn.execute(
            "SELECT failure_class, failure_evidence FROM runs ORDER BY id DESC LIMIT 1").fetchone()

    def test_an_unknown_row_that_already_carries_evidence_is_left_alone(self):
        """The row is settled: a class was written, the evidence was written beside it.

        `classify_log` returning `unknown` with evidence means the classifier LOOKED and could not
        explain. Re-reading the same log produces the same answer -- which is the definition of a
        fixed point. The row is done, and a sweep that keeps re-reading it is spending the write
        lock on work already done.
        """
        log = self._log("s.log", "hello\n--- stderr ---\nnothing anyone recognises\n")
        self._failed_run("unknown", log, evidence="no signature matched")
        self.k.work.classify_failures()
        row = self._one_class()
        self.assertEqual(row["failure_class"], "unknown")
        self.assertEqual(row["failure_evidence"], "no signature matched",
                         "a settled row is not written again")
        self.assertEqual(0, self.k.work.classify_failures()["classified"],
                         "and the second sweep selects nothing")

    def test_an_unknown_row_with_no_evidence_is_still_revisited(self):
        """The other half: `unknown` with nothing recorded has NOT been looked at properly.

        This is the guard that stops the fix from becoming "never revisit unknown again" -- which
        was the original defect the module was written for. The discriminator is the evidence the
        classifier left, not the class string.
        """
        log = self._log("u.log", "hello\n--- stderr ---\ndriver timed out after 3600s\n")
        self._failed_run("unknown", log, evidence=None)
        self.k.work.classify_failures()
        self.assertEqual(self._one_class()["failure_class"], "deadline",
                         "an unknown with no evidence has not been looked at")

    def test_a_null_row_is_still_classified(self):
        """The original population: a run that ended before the rule existed."""
        log = self._log("n.log", "hello\n--- stderr ---\ndriver timed out after 3600s\n")
        self._failed_run(None, log, evidence=None)
        self.k.work.classify_failures()
        self.assertEqual(self._one_class()["failure_class"], "deadline")

    def test_a_real_class_is_still_never_overwritten(self):
        """`_close_run`'s answer wins, with or without evidence beside it."""
        log = self._log("p.log", "hello\n--- stderr ---\nPermission denied\n")
        self._failed_run("permission", log, evidence="permission denied")
        self.k.work.classify_failures()
        self.assertEqual(self._one_class()["failure_class"], "permission")

    def test_the_selection_settles_on_evidence(self):
        """A source-level guard: the WHERE clause must name the discriminator.

        The defect was one word in a WHERE clause and no behavioural test can tell the two apart
        once every row happens to be classed -- the same lesson the existing
        `test_the_selection_includes_the_string_unknown` carries, applied to the new term.
        """
        import inspect
        from holon.execution import work as work_mod
        src = inspect.getsource(work_mod.Work.classify_failures)
        where = src[src.index("SELECT id, log_path"):src.index(").fetchall()")]
        self.assertIn("unknown", where)
        self.assertIn("evidence", where,
                      "the selection must discriminate a SETTLED unknown from an unlooked one")



if __name__ == "__main__":
    unittest.main()
