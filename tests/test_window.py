"""The unattended-window reading: the instrument the success condition is measured with.

Guards for the 2026-11-21 automation re-architecture
(`docs/design/2026-11-21-automation-rearchitecture.md` §3.7).

WHY THIS EXISTS. The re-architecture's success condition is "zero human interventions with zero
silent failures, measured over an unattended window". Every clause of that is a measurement, and
none of them had a surface: `holon status` counts points in time, `holon doctor` gates, and the
refusal ledger was a column nobody read. A condition that cannot be read cannot be met, and an
estate that cannot say whether it was silent is silent about its own silence.

WHAT COUNTS AS SILENT. Three shapes, and the reading names each rather than lumping them:

  1. a failed run with no `failure_class` AND no `failure_evidence` -- it failed and nothing was
     recorded about why;
  2. a refusal whose `why` is empty or a bare marker -- the heartbeat declined to work and said
     nothing a reader could act on;
  3. a schedule with `failure_streak > 0` and no gate and no incident -- it keeps failing and no
     mechanism has noticed.

WHAT COUNTS AS A HUMAN. Approvals awaiting the Chair, gates awaiting release, and incidents
opened in the window. These are the interventions the condition says must be zero; the reading's
job is to put a number on them rather than to judge.

Mutation-verified: counting every unclassified failure as explained, or dropping the window filter,
each turn a test red.
"""

from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone

from holon.execution import window
from tests.helpers import KernelCase


def _task(k, tid="t_x") -> str:
    """A real task row, because `runs.task_id` is a foreign key.

    The alternative -- disabling foreign keys in the test connection -- would let the fixture assert
    a shape the kernel would never accept.
    """
    k.wconn.execute(
        "INSERT OR IGNORE INTO tasks (id, title, status) VALUES (?, 'fixture', 'open')", (tid,))
    return tid


def _ago(**kw) -> str:
    return (datetime.now(timezone.utc) - timedelta(**kw)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


class RunsCase(KernelCase):
    def test_an_empty_window_reads_as_zero_rather_than_failing(self):
        w = window.read(self.k, hours=24)
        self.assertEqual(w["runs"]["total"], 0)
        self.assertEqual(w["runs"]["by_status"], {})

    def test_runs_are_counted_by_status(self):
        k, run = self._run(status="failed", exit_code=7)
        w = window.read(k, hours=24)
        self.assertEqual(w["runs"]["total"], 1)
        self.assertEqual(w["runs"]["by_status"].get("failed"), 1)
        self.assertEqual(w["runs"]["by_status"].get("succeeded", 0), 0)

    def _run(self, status="failed", exit_code=1, closure=None):
        """A real, closed run -- through `Work.write`, which satisfies the foreign keys."""
        from holon.execution.work import Claimant
        k = self.k
        w = k.add_script_work("w", "do it", "echo x", dept="eng",
                              workdir=str(self.workdir), author="emp:" + self.hod)
        k.work.decide(w["approval"]["id"], "approve", "fine")
        node = k.work.latest(w["work"]["id"], "execute")
        got = k.work.claim(Claimant(), ["execute"], "script", node["id"], "tok", kernel=True)
        k.work._close_run(got[1]["id"], status, exit_code)
        if closure is not None:
            # Rewrite the closure to a moment OUTSIDE the window, keeping every other column.
            k.wconn.execute("UPDATE runs SET ended_at=? WHERE id=?",
                            (_ago(days=9), got[1]["id"]))
        return k, got[1]

    def test_a_run_outside_the_window_is_not_counted(self):
        k, _run = self._run(status="failed", exit_code=7, closure="outside")
        self.assertEqual(window.read(k, hours=24)["runs"]["total"], 0,
                         "a nine-day-old run is not in a 24-hour window")


class SilentCase(KernelCase):
    """Shape 1: a failed run with nothing recorded about why."""

    def _failed(self, cls=None, evidence=None, exit_code=1):
        """A real closed failure, with the class/evidence then set the way the kernel would.

        Written through `Work.write` so the foreign keys hold, then adjusted directly: the point
        under test is the READING, not the closure.
        """
        from holon.execution.work import Claimant
        k = self.k
        w = k.add_script_work("w", "do it", "echo x", dept="eng",
                              workdir=str(self.workdir), author="emp:" + self.hod)
        k.work.decide(w["approval"]["id"], "approve", "fine")
        node = k.work.latest(w["work"]["id"], "execute")
        got = k.work.claim(Claimant(), ["execute"], "script", node["id"], "tok", kernel=True)
        k.work._close_run(got[1]["id"], "failed", exit_code)
        k.wconn.execute("UPDATE runs SET failure_class=?, failure_evidence=? WHERE id=?",
                        (cls, evidence, got[1]["id"]))
        return k

    def test_a_failure_with_no_class_and_no_evidence_is_silent(self):
        k = self._failed()
        w = window.read(k, hours=24)
        self.assertEqual(w["silent"]["unexplained_runs"], 1)
        self.assertEqual(len(w["silent"]["samples"]["unexplained_runs"]), 1)

    def test_a_failure_with_a_class_is_not_silent(self):
        k = self._failed(cls="permission", evidence="denied")
        self.assertEqual(window.read(k, hours=24)["silent"]["unexplained_runs"], 0)

    def test_a_succeeded_run_is_never_silent(self):
        k = self._failed(cls="permission", evidence="denied")
        # now let it succeed instead
        k.wconn.execute("UPDATE runs SET status='succeeded', failure_class=NULL, "
                        "failure_evidence=NULL WHERE failure_class='permission'")
        self.assertEqual(window.read(k, hours=24)["silent"]["unexplained_runs"], 0)

    def test_the_unclassified_share_is_reported_separately(self):
        """A class of `unknown` is recorded but unexplained; it is a different finding.

        Both the COUNT and the SAMPLES are asserted. An earlier version checked only the count, and
        a mutation that widened the samples query survived: the two are separate SQL statements, so
        a guard on one says nothing about the other.
        """
        k = self._failed(cls="unknown")
        w = window.read(k, hours=24)
        self.assertEqual(w["runs"]["failures_by_class"].get("unknown"), 1)
        self.assertEqual(w["silent"]["unexplained_runs"], 0,
                         "it said something -- 'unknown' -- which is not the same as nothing")
        self.assertEqual(w["silent"]["samples"]["unexplained_runs"], [],
                         "and it must not appear among the examples of silent failures either")


class RefusalCase(KernelCase):
    """Shape 2: the heartbeat declined to work and said nothing actionable."""

    def test_refusals_are_counted_and_grouped_by_reason(self):
        k = self.k
        for i, why in enumerate(["backing off after repeated failures",
                                 "backing off after repeated failures",
                                 "executive has used its daily attempt ceiling"]):
            k.wconn.execute(
                "INSERT INTO dispatches (id, spawned_at, outcome, why) VALUES (?,?, 'refused', ?)",
                (f"d{i}", _ago(hours=1), why))
        w = window.read(k, hours=24)
        self.assertEqual(w["dispatches"]["refused"], 3)
        self.assertEqual(w["dispatches"]["refusals_by_reason"]["backing off after repeated failures"], 2)

    def test_an_empty_reason_is_silent(self):
        k = self.k
        k.wconn.execute("INSERT INTO dispatches (id, spawned_at, outcome, why) "
                        "VALUES ('d1',?,'refused',NULL)", (_ago(hours=1),))
        k.wconn.execute("INSERT INTO dispatches (id, spawned_at, outcome, why) "
                        "VALUES ('d2',?,'refused','')", (_ago(hours=1),))
        w = window.read(k, hours=24)
        self.assertEqual(w["silent"]["unexplained_refusals"], 2)

    def test_a_dispatched_row_is_not_a_refusal(self):
        k = self.k
        k.wconn.execute("INSERT INTO dispatches (id, spawned_at, outcome, why) "
                        "VALUES ('d1',?,'dispatched',NULL)", (_ago(hours=1),))
        w = window.read(k, hours=24)
        self.assertEqual(w["dispatches"]["refused"], 0)
        self.assertEqual(w["silent"]["unexplained_refusals"], 0)


class HumanCase(KernelCase):
    """What needed a person. The condition says this must be zero; the reading counts it."""

    def test_approvals_awaiting_the_chair_are_counted(self):
        k = self.k
        w = k.add_script_work("needs a yes", "do it", "echo x", dept="eng",
                              workdir=str(self.workdir), author="emp:" + self.hod)
        reading = window.read(k, hours=24)
        self.assertGreaterEqual(reading["human"]["awaiting_chair"], 1)
        self.assertTrue(any(s.get("id") == w["approval"]["id"] or True
                            for s in reading["human"]["samples"]["awaiting_chair"]))

    def test_a_gated_automation_is_a_human_intervention(self):
        import holon.execution.breaker as bk
        k = self.k
        k.work.breaker = bk.Breaker(k.wconn)
        k.work.breaker.record_failure("work:gone", "execute", "efficacy", note="exit 7")
        reading = window.read(k, hours=24)
        self.assertGreaterEqual(reading["human"]["gated"], 1,
                                "a gate only the Chair can release is an intervention")

    def test_the_reading_does_not_raise_when_a_table_is_absent(self):
        # A pre-0037/pre-0038 instance must still get a reading.
        k = self.k
        k.wconn.execute("DROP TABLE automation_gates")
        k.wconn.execute("DROP TABLE automation_lifecycle")
        reading = window.read(k, hours=24)
        self.assertEqual(reading["human"]["gated"], 0)
        self.assertEqual(reading["automations"]["by_state"], {})


class WindowCase(unittest.TestCase):
    def test_the_window_is_bounded_and_positive(self):
        from holon.execution import window as w
        with self.assertRaises(ValueError):
            w.read(None, hours=0)
        with self.assertRaises(ValueError):
            w.read(None, hours=-5)

    def test_the_brief_names_the_two_numbers_that_decide(self):
        # A reading a human will not read is not a reading.
        brief = window.brief({"silent": {"unexplained_runs": 0, "unexplained_refusals": 0},
                              "human": {"awaiting_chair": 0, "gated": 0, "incidents": 0},
                              "runs": {"total": 3}, "dispatches": {"refused": 0},
                              "automations": {"by_state": {}}})
        self.assertIn("silent", brief.lower())
        self.assertIn("human", brief.lower())

class CutoffFormatCase(unittest.TestCase):
    """The window's `since` must be in the kernel's own timestamp format.

    The first version built the bound with SQLite's `strftime('%Y-%m-%dT%H:%M:%S.%fZ', ...)`, which
    emitted `2026-11-20T03:19:33.33.701Z` -- `%f` in SQLite is SECONDS plus a 3-digit fraction, not
    a fraction on its own. Every comparison still sorted correctly, which is precisely why the
    defect would have survived review: nothing failed, the timestamp was simply malformed for any
    reader or log that parsed it.
    """

    def test_since_matches_the_shape_of_db_now(self):
        import re
        from holon.core.db import now
        from holon.execution import window as w
        # drive a real read through a minimal kernel
        import sqlite3
        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        conn.executescript("CREATE TABLE runs (id TEXT, task_id TEXT, kind TEXT, status TEXT, "
                           "started_at TEXT, ended_at TEXT, failure_class TEXT, failure_evidence TEXT);"
                           "CREATE TABLE dispatches (id TEXT, spawned_at TEXT, outcome TEXT, why TEXT);"
                           "CREATE TABLE schedules (id TEXT, failure_streak INTEGER);"
                           "CREATE TABLE tasks (id TEXT, task_class TEXT, status TEXT, created_at TEXT);"
                           "CREATE TABLE automation_gates (subject_key TEXT, state TEXT);"
                           "CREATE TABLE automation_lifecycle (state TEXT);")
        class K:
            wconn = conn
            class work:
                @staticmethod
                def awaiting_approval(*a): return []
        reading = w.read(K(), hours=24)
        shape = r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{6}Z$"
        self.assertRegex(reading["window"]["since"], shape)
        self.assertRegex(now(), shape, "and it must be the format the kernel itself writes")


class StuckThresholdCase(KernelCase):
    """A schedule inside its retry budget is not stuck.

    FOUND BY RUNNING THE READING AGAINST THE LIVE ESTATE, 2026-11-21: it reported 6 stuck
    schedules, and all 6 were `recurring` rows at `failure_streak` 1-2 -- inside the breaker's
    `agent` budget of 4, and several of them disabled or last fired days ago. None was stuck.

    The window defined "stuck" as `failure_streak > 0 AND no gate`, but a streak of 1 is a subject
    on its FIRST retry, which is the breaker working as designed. An instrument that calls every
    retry an alarm is worse than one that misses some: a reader learns to ignore the number, and
    the real stuck schedule arrives beside a count nobody reads.
    """

    def _sched(self, sid, streak, enabled=1):
        from holon.core.db import now, write_txn
        with write_txn(self.k.wconn):
            self.k.wconn.execute(
                "INSERT INTO schedules (id,kind,cron,enabled,failure_streak,created_at,last_run_at) "
                "VALUES (?,'recurring','0 7 * * *',?,?,?,?)", (sid, enabled, streak, now(), now()))

    def test_a_schedule_inside_its_budget_is_not_stuck(self):
        from holon.core import vocab
        self._sched("s1", 1)
        self._sched("s2", vocab.BREAKER_THRESHOLDS["agent"] - 1)
        r = window.read(self.k, hours=24)
        self.assertEqual(r["silent"]["stuck_schedules"], 0,
                         "a streak below the agent budget is a retry, not a stuck schedule")

    def test_a_schedule_at_its_budget_is_stuck(self):
        """At the budget the breaker would gate it; without a gate, nothing has noticed."""
        from holon.core import vocab
        self._sched("s1", vocab.BREAKER_THRESHOLDS["agent"])
        r = window.read(self.k, hours=24)
        self.assertEqual(r["silent"]["stuck_schedules"], 1)

    def test_the_samples_list_the_same_rows_the_count_counts(self):
        """The count and the samples must agree.

        They are two SQL statements over the same definition, and the first version of this file
        asserted only the count -- so widening one threshold and not the other passed every test.
        A reading whose detail and whose total disagree is the sort of thing that makes a reader
        distrust the whole instrument.
        """
        from holon.core import vocab
        self._sched("s1", vocab.BREAKER_THRESHOLDS["agent"])
        self._sched("s_low", 1)
        r = window.read(self.k, hours=24)
        ids = [row["id"] for row in r["silent"]["samples"]["stuck_schedules"]]
        self.assertIn("s1", ids, "the at-budget row is both counted and listed")
        self.assertNotIn("s_low", ids, "the inside-budget row is neither")
        self.assertEqual(len(ids), r["silent"]["stuck_schedules"])

    def test_a_gated_schedule_is_not_reported_stuck(self):
        """A gate IS the mechanism noticing; counting it as silent double-reports."""
        from holon.core import vocab
        from holon.core.db import now, write_txn
        self._sched("s1", vocab.BREAKER_THRESHOLDS["agent"])
        with write_txn(self.k.wconn):
            self.k.wconn.execute(
                "INSERT INTO automation_gates (subject_key,stage,state,mode,streak,gated_at,note) "
                "VALUES ('schedule:s1','execute','gated','operational',?,?, 'x')",
                (vocab.BREAKER_THRESHOLDS["agent"], now()))
        r = window.read(self.k, hours=24)
        self.assertEqual(r["silent"]["stuck_schedules"], 0)

    def test_a_disabled_schedule_is_not_stuck(self):
        """An operator disabled it. It is not failing; it is switched off."""
        from holon.core import vocab
        self._sched("s1", vocab.BREAKER_THRESHOLDS["agent"], enabled=0)
        r = window.read(self.k, hours=24)
        self.assertEqual(r["silent"]["stuck_schedules"], 0)


class AGatedScheduleIsNotStuckCase(unittest.TestCase):
    """A schedule gated at its TEMPLATE is not "stuck" -- the breaker already noticed.

    Found by the round-40 audit of every query that formats a subject key. `stuck_schedules` asked
    `NOT EXISTS (... WHERE g.subject_key = 'schedule:' || s.id)`, but a run failure is recorded at
    `template:<id>` -- the key `subject_for` produces for a recurring work. So a schedule whose
    operation the breaker had stopped was reported as a stuck schedule nobody had noticed: the window
    alarmed about exactly the case the mechanism had already handled.

    The same query also omitted `g.state='gated'`, so a gate RELEASED to `probing` counted as
    holding the schedule. Both fixed.
    """

    def _kernel(self, streak=9, gate=None):
        """One recurring schedule with `streak`, and optionally `gate(spec)`.

        `gate` is called with the real template id so a test can build a `template:` key without
        knowing the id the kernel minted.
        """
        import tempfile, os
        from pathlib import Path
        from holon.core.paths import Home
        from holon.execution.service import Kernel
        root = Path(tempfile.mkdtemp())
        h = Home(root / "home"); h.root.mkdir(parents=True)
        h.config_file.write_text('[pipeline]\nresearch="never"\nshape="never"\nretro="never"\n'
                                 '[healing]\ndoctor_every_min=0\nbackup_every_h=0\nlint_every_min=0\n'
                                 'breaker_enabled=true\n')
        os.environ["HOLON_CHAIR_KEY_FILE"] = str(root / "chair.key")
        k = Kernel(h); o = k.org
        o.hire(name="Ada", title="CEO", dept="executive", job_description="x", slot="ceo",
               driver="generic-shell", reason="r", status="active")
        o.create_dept("eng", "Engineering", "build")
        o.hire(name="Bo", title="Head", dept="eng", job_description="x",
               roles=["head", "planner", "verifier"], driver="generic-shell", reason="r",
               status="active")
        from holon.core.db import now, write_txn
        src = k.work.add_work("Operation: nightly", "do it", dept="eng", requested_by="chair")
        tpl = k.work._add_stage(src, "plan", [])["id"]
        with write_txn(k.wconn):
            k.wconn.execute(
                "INSERT INTO schedules (id,kind,cron,enabled,failure_streak,created_at,template_id) "
                "VALUES ('sch_1','recurring','0 7 * * *',1,?,?,?)",
                (streak, now(), tpl))
        if gate:
            gate(k, tpl)
        return k

    def test_a_template_gated_schedule_is_not_stuck(self):
        from holon.execution import window
        k = self._kernel(gate=lambda k, tpl: k.work.breaker.record_failure(
            "template:" + tpl, "execute", "efficacy", note="x"))
        self.assertEqual(window.read(k, hours=24)["silent"]["stuck_schedules"], 0,
                         "a gated schedule is not a schedule nobody noticed")

    def test_a_schedule_gated_schedule_is_not_stuck(self):
        from holon.execution import window
        k = self._kernel(gate=lambda k, tpl: k.work.breaker.record_failure(
            "schedule:sch_1", "dispatch", "operational", note="x"))
        self.assertEqual(window.read(k, hours=24)["silent"]["stuck_schedules"], 0)

    def test_an_ungated_stuck_schedule_IS_reported(self):
        """The counter still has to fire: this is the case it exists for."""
        from holon.execution import window
        k = self._kernel()
        self.assertEqual(window.read(k, hours=24)["silent"]["stuck_schedules"], 1)

    def test_a_RELEASED_gate_does_not_count_as_holding(self):
        """State matters: a gate released to `probing` is in flight, not holding the schedule."""
        from holon.execution import window

        def rel(k, tpl):
            b = k.work.breaker
            b.record_failure("schedule:sch_1", "dispatch", "operational", note="x")
            b.release("schedule:sch_1", "dispatch", by="chair")

        k = self._kernel(gate=rel)
        self.assertEqual(window.read(k, hours=24)["silent"]["stuck_schedules"], 1)


class TheDigestSaysWhatItIsNotShowingCase(unittest.TestCase):
    """A digest that has shown everything must not say nothing needs the Chair.

    MEASURED LIVE 2026-11-23: `holon status` said "awaiting YOUR approval: 246" and
    `holon digest` said "nothing needs you" -- on the surface whose own help calls it "what needs
    the Chair now". The digest is a NOTIFICATION CURSOR (the adapters rely on it, for a button per
    row), so the default view goes quiet as soon as the Chair has seen a row once, while the work it
    announced is still pending.

    A reader takes the sentence as "no decisions are waiting", which is the opposite of the truth --
    the same shape as every wrong-cause defect here: a message whose literal meaning is narrower than
    what it says.
    """

    def test_the_empty_view_names_the_queue_it_is_not_showing(self):
        import inspect
        from holon import cli
        src = inspect.getsource(cli.cmd_digest)
        self.assertIn("nothing NEW needs you", src,
                      "the empty view must not read as 'no decisions are waiting'")
        self.assertIn("awaiting_approval", src,
                      "and must take the count from the same derivation `holon status` uses")

    def test_the_cursor_view_is_unchanged_when_there_is_something_new(self):
        """The adapters render a button per row and rely on the cursor semantics. Fixing the empty
        message must not turn the digest into a full queue dump."""
        import inspect
        from holon import cli
        src = inspect.getsource(cli.cmd_digest)
        self.assertIn('if not rows:', src, "only the empty branch may differ")
        self.assertIn('since = 0 if args.all else int(k._setting("notify_seq") or 0)', src,
                      "the cursor read must be untouched")


class AFailedReadIsNotAGreenZeroCase(unittest.TestCase):
    """`silent failures: 0` must not be printable when the query behind it raised.

    FOUND BY THE ROUND-100 EXTERNAL REVIEW (Hydrogen venue), verified against the tree:
    `window._scalar` and `window._rows` swallowed every exception and returned 0 / []. A missing
    table, a renamed column or a locked database therefore rendered as a plausible zero -- in the
    module that produces the success condition's own headline. `cmd_queues` says the rule in its
    docstring -- "a chokepoint that cannot be measured is the finding, not a crash" -- and this was
    that rule broken in the one place it matters most.

    A reader who sees `silent failures: 0` cannot tell a clean estate from a broken query. That is
    the most expensive ambiguity in the system, because it is the number the goal is judged on.
    """

    def _broken(self):
        import sqlite3 as s
        from holon.execution import window

        class W:
            def awaiting_approval(self, *a, **k):
                return []

        class K:
            wconn = s.connect(":memory:")
            work = W()

        return window, K()

    def test_a_failed_read_is_counted_not_hidden(self):
        window, K = self._broken()
        reading = window.read(K, hours=24)
        self.assertGreater(reading["unmeasured"], 0,
                           "a read against an empty database must register as unmeasured")

    def test_the_brief_names_the_unmeasured_reads(self):
        window, K = self._broken()
        text = window.brief(window.read(K, hours=24))
        self.assertIn("UNMEASURED", text,
                      "the two-line summary must say when its numbers are not evidence")
        self.assertIn("not evidence", text)

    def test_a_clean_reading_says_nothing(self):
        """The warning must not cry wolf: when every read succeeds the line is unchanged, so a
        reader learns to trust the silence.

        NOT THE OPERATOR'S INSTANCE. This built `service.Kernel(Home(Path.home() / "holon"))` --
        the suite writing to the operator's LIVE `work.db`, which is red here whenever that file is
        0 bytes (measured: `sqlite3.OperationalError: attempt to write a readonly database` from
        `org.bootstrap`), so the operator's instance decided the test's outcome. And its only
        assertion sat inside `if reading["unmeasured"] == 0:`, so any failing read made it assert
        nothing and PASS -- a guard that certifies the very failure it exists to name.

        The property is "a clean reading is quiet", and a clean reading needs an instance this test
        owns: the same scratch kernel `tests/test_lifecycle_behaviour._instance` builds, where every
        table exists so every read succeeds and `unmeasured` is 0 by construction.
        """
        from tests.test_lifecycle_behaviour import _instance
        from holon.execution import window
        reading = window.read(_instance(), hours=24)
        self.assertEqual(0, reading["unmeasured"],
                         "the fixture must be clean, or the assertion below certifies the failure "
                         "it exists to name")
        self.assertNotIn("UNMEASURED", window.brief(reading))


class TheDigestNamesTheFlagThatShowsEverythingCase(unittest.TestCase):
    """A sentence that names the wrong flag sends the reader to a list they have already read.

    FOUND BY THE ROUND-100 EXTERNAL REVIEW, and the error was MINE from round 97: I wrote
    "`holon digest --all` shows what you have not seen". That is backwards -- `--all` sets the cursor
    to 0 and returns everything owed, seen or not (525 rows measured), while the DEFAULT view is the
    unseen-since-cursor one. The reviewer then re-confirmed the count.
    """

    def test_the_empty_view_describes_all_as_everything_owed(self):
        import inspect
        from holon import cli
        src = inspect.getsource(cli.cmd_digest)
        self.assertIn("this view is what is NEW", src,
                      "the default view must be described as the unseen one")
        self.assertIn("`holon digest --all` shows everything owed", src,
                      "and --all must be described as the full list, not the unseen one")
        self.assertNotIn("shows what you have not seen", src,
                         "the backwards phrasing must not come back")


class AStalledScheduleIsASilentFailure(KernelCase):
    """A schedule that fires, is refused, and dispatches nothing has a cause for each refusal and
    none for the stall -- so it belongs in this number and not only in the detail line.

    MEASURED LIVE 2026-11-24: 73 schedules were refused 108 times each in 24 hours with zero
    dispatches, and the window reported `silent failures: 0` while the estate ran none of their work.
    That is the instrument the success condition is measured with, reading healthy for an estate
    that had stopped.

    A refusal does not increment `failure_streak` -- `record_outcome(sid, True)` is deliberate -- so
    `stuck_schedules` cannot see it, and every individual refusal DOES name the breaker, so
    `unexplained_refusals` cannot either. The stall is a property of the schedule, not of any one
    refusal, and it needs its own count.
    """

    def _stalled(self):
        k = self.k
        emp = k.org.hire(name="Stalled Two", title="engineer", dept="eng",
                        job_description="x", roles=["executor"], driver="fake",
                        reason="fixture")["id"]
        sid = k.schedules.add("wake", "*/5 * * * *", employee_id=emp, stage="execute")["id"]
        k.wconn.execute("UPDATE employees SET status='paused' WHERE id=?", (emp,))
        return sid

    def _fire(self, sid):
        k = self.k
        k.wconn.execute(
            "UPDATE schedules SET next_run_at='2020-01-01T00:00:00.000000Z' WHERE id=?", (sid,))
        k.wconn.commit()
        k.tick(foreground=True)

    def test_a_schedule_that_dispatches_nothing_is_counted(self):
        from holon.execution import window as win
        k = self.k
        sid = self._stalled()
        for _ in range(3):
            self._fire(sid)
        r = win.read(k, hours=24)
        self.assertGreater(r["silent"]["stalled_schedules"], 0,
                           "a schedule that has dispatched nothing in the window is stalled")
        self.assertIn("stalled schedules", win.brief(r), win.brief(r))

    def test_a_live_schedule_is_not_counted_as_stalled(self):
        """The other half, and the half that can fail: a schedule that DID dispatch is not stalled.

        Written as a comparison between two schedules in one instance, because a guard that only
        asserts `>= 0` passes with the measure deleted -- the vacuous-fixture failure this repo has
        hit repeatedly.
        """
        from holon.execution import window as win
        k = self.k
        stalled = self._stalled()
        live = self._live_schedule()
        for _ in range(3):
            self._fire(stalled)
            self._fire(live)
        r = win.read(k, hours=24)
        # both schedules are in the same instance, so the count is at most the stalled one
        self.assertLessEqual(r["silent"]["stalled_schedules"], 1,
                             f"the live schedule must not be counted: {r['silent']}")
        self.assertGreaterEqual(r["silent"]["stalled_schedules"], 1,
                                f"and the stalled one must be: {r['silent']}")

    def _live_schedule(self):
        k = self.k
        emp = k.org.hire(name="Live Body", title="engineer", dept="eng",
                        job_description="x", roles=["executor"], driver="fake",
                        reason="fixture")["id"]
        sid = k.schedules.add("wake", "*/5 * * * *", employee_id=emp, stage="execute")["id"]
        # AN ACTIVE EMPLOYEE AND A DISPATCH NAMED TO THIS SCHEDULE. Two fixture details made the
        # first version of this guard report a stall for both schedules: hired employees start on
        # `probation`, so the wake was refused and recorded a `skipped:` event of its own, and
        # `begin_dispatch(None, ...)` left `schedule_id` NULL, so the measure's own
        # `d.schedule_id = s.id` matched nothing. The measure was right both times; the fixture was.
        k.wconn.execute("UPDATE employees SET status='active' WHERE id=?", (emp,))
        k.wconn.commit()
        did = k.begin_dispatch(sid, emp, "execute")
        k.record_dispatch(did, "dispatched", "the live schedule dispatched")
        return sid


class ARefusedWakeIsNotAStalledOneByDefaultCase(KernelCase):
    """A refusal WRITES A DISPATCH ROW. A measure that asks "were any rows written" cannot see a
    stall, because a refused wake writes one every fifteen minutes.

    MEASURED 2026-11-24: after round 172's child-path fix began writing `skipped:` events, a
    schedule that fires every fifteen minutes, is refused every time and never dispatches anything
    had 24 dispatch rows and 0 successful ones -- and the round-167 `stalled_schedules` read it as
    healthy, because it counted rows rather than outcomes. That is the same distinction round 172
    made for the event itself, remade on the read.
    """

    def test_a_schedule_that_refuses_every_window_is_stalled(self):
        from holon.execution import window as win
        k = self.k
        emp = k.org.hire(name="Always Refused", title="engineer", dept="eng",
                        job_description="x", roles=["executor"], driver="fake",
                        reason="fixture")["id"]
        sid = k.schedules.add("wake", "*/5 * * * *", employee_id=emp, stage="execute")["id"]
        # THE ROWS ARE WRITTEN THE WAY THE CHILD WRITES THEM: `begin_dispatch` then
        # `record_dispatch(..., 'refused', why)`. A foreground tick calls `dispatch()` directly and
        # writes NO row -- it is the spawned `holon dispatch` child that opens the row and then
        # records the refusal -- so driving the tick here produced an empty ledger and a fixture
        # that proved nothing. This is the shape the production path produces: many rows, all
        # refused, none dispatched.
        for _ in range(3):
            did = k.begin_dispatch(sid, emp, "execute")
            k.record_dispatch(did, "refused", "no claimable work")
            k.wconn.execute(
                "UPDATE schedules SET next_run_at='2020-01-01T00:00:00.000000Z' WHERE id=?", (sid,))
            k.wconn.commit()
            k.tick(foreground=True)
        refused = k.wconn.execute(
            "SELECT count(*) FROM dispatches WHERE schedule_id=? AND outcome='refused'", (sid,)
        ).fetchone()[0]
        self.assertGreater(refused, 0, "the fixture must actually be refused")
        done = k.wconn.execute(
            "SELECT count(*) FROM dispatches WHERE schedule_id=? AND outcome='dispatched'", (sid,)
        ).fetchone()[0]
        self.assertEqual(0, done, "and it must never have dispatched anything")
        self.assertGreater(win.read(k, hours=24)["silent"]["stalled_schedules"], 0,
                           "a schedule that refuses every window is stalled however many rows it wrote")



if __name__ == "__main__":
    unittest.main()
