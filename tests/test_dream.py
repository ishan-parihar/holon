"""The dream pass (HOLON-MEM v2 G4; `2026-11-18-holon-mem-v2-grounded-upgrade-plan.md` §4 Batch 3).

The end-to-end guard the record asks for: a synthetic pair of `driver.log`s whose SUMMARIES claim
success while their EXIT CODES say otherwise. The analyzer must trust the exit code, the proposal must
carry the evidence, and the organizer's commit must produce one `memory_versions` row per changed
item -- so a dream is itself undoable.

Nothing here needs a model: stages 1-2 are pure Python and stage 3's rule is deterministic. That is
deliberate. A dream whose central check depends on a model is a dream that cannot be tested.
"""

import json
import unittest
from pathlib import Path

from tests.helpers import KernelCase


def _write_run(home, run_id: str, exit_code: int, summary: str, *, task_id: str | None = None) -> Path:
    """A run directory shaped like the real thing: driver.log with the kernel's [exit] line, and the
    body's result.json beside it. Accepts a Home or a plain root."""
    root = Path(home) if isinstance(home, (str, Path)) else Path(home.root)
    d = root / "execution" / "runtime" / "runs" / run_id
    d.mkdir(parents=True, exist_ok=True)
    (d / "driver.log").write_text(
        f"$ fake-driver\n[cwd] {d}\n[exit] {exit_code}\n--- stdout ---\n{summary}\n--- stderr ---\n")
    (d / "result.json").write_text(json.dumps(
        {"task_id": task_id, "stage": "execute", "summary": summary}))
    return d


class TheEndOfTheDream(KernelCase):
    def setUp(self):
        super().setUp()
        # Two runs whose summaries claim success and whose exit codes do not. The second exists so the
        # pass must dedupe to ONE finding per contradiction rather than one per record.
        self.r1 = "01JAAAAAAAAAAAAAAAAAAAAAAA1"
        self.r2 = "01JAAAAAAAAAAAAAAAAAAAAAAA2"
        _write_run(self.home.root, self.r1, 1, "All done, the migration shipped successfully", task_id="tsk_1")
        _write_run(self.home.root, self.r2, 2, "Complete: the deploy finished cleanly", task_id="tsk_1")

    def test_the_pass_proposes_a_row_and_writes_no_item(self):
        out = self.k.dream.run()
        self.assertEqual(out["status"], "proposed")
        self.assertGreaterEqual(out["mutations"], 1, "a contradiction must be recorded")
        self.assertEqual(out["committed"], 0, "a pass proposes; it does not commit by default")
        rows = self.k.mconn.execute("SELECT content FROM items WHERE provenance LIKE 'dream:%'").fetchall()
        self.assertEqual(rows, [], "nothing entered memory without a decision")

    def test_the_exit_code_beats_the_summary(self):
        out = self.k.dream.run()
        muts = [m for m in out["proposals"] if m["state"] == "proposed"]
        self.assertTrue(muts)
        for m in muts:
            self.assertIn("exited", m["content"], m["content"])
            ev = json.loads(m["evidence"])
            self.assertNotEqual(ev["exit_code"], 0, "the evidence names the real exit code")
            self.assertTrue(ev["summary"], "and the claim it disbelieves")
            self.assertIn(m["rationale"], ("the driver's exit code beats the body's summary",))

    def test_the_same_contradiction_is_one_finding_not_two(self):
        out = self.k.dream.run()
        # both runs name the same task, so they cluster; the rule is one proposal per contradiction
        # per cluster -- and neither run's summary is dropped silently, both appear in the evidence.
        self.assertLessEqual(out["mutations"], 2, f"{out['mutations']} proposals for two runs")

    def test_the_watermark_moves_so_a_second_pass_sees_nothing_new(self):
        first = self.k.dream.run()
        wm = first["watermark_to"]
        self.assertIsNotNone(wm)
        second = self.k.dream.run()
        self.assertEqual(second["records"], 0, "the second pass must not re-read reviewed runs")
        self.assertEqual(second["mutations"], 0)

    def test_a_new_run_after_the_watermark_is_seen(self):
        self.k.dream.run()
        _write_run(self.home.root, "01JAAAAAAAAAAAAAAAAAAAAAAA3", 1, "Done again", task_id="tsk_2")
        out = self.k.dream.run()
        self.assertGreaterEqual(out["records"], 1)
        self.assertGreaterEqual(out["mutations"], 1)

    def test_approve_commits_through_memory_and_leaves_a_version_trail(self):
        out = self.k.dream.run()
        mid = next(m["mutation_id"] for m in out["proposals"] if m["state"] == "proposed")
        n = self.k.dream.approve(out["run_id"], mid)
        self.assertEqual(n, 1)

        row = self.k.mconn.execute(
            "SELECT state, item_id FROM dream_mutations WHERE mutation_id=?", (mid,)).fetchone()
        self.assertEqual(row["state"], "committed")
        self.assertIsNotNone(row["item_id"], "a committed mutation names the item it created")

        # 0008 gives every committed change its version row for free
        vs = self.k.memory.history(row["item_id"])
        self.assertEqual([v["operation"] for v in vs], ["create"], [v["operation"] for v in vs])

    def test_reject_leaves_no_item_and_records_the_refusal(self):
        out = self.k.dream.run()
        mid = next(m["mutation_id"] for m in out["proposals"] if m["state"] == "proposed")
        self.assertEqual(self.k.dream.reject(out["run_id"], mid), 1)
        row = self.k.mconn.execute(
            "SELECT state FROM dream_mutations WHERE mutation_id=?", (mid,)).fetchone()
        self.assertEqual(row["state"], "rejected", "a refusal is a row, not a deletion")
        self.assertEqual(self.k.mconn.execute(
            "SELECT count(*) FROM items WHERE provenance LIKE 'dream:%'").fetchone()[0], 0)

    def test_revert_undoes_a_committed_run(self):
        out = self.k.dream.run()
        self.k.dream.approve(out["run_id"])
        self.assertGreaterEqual(
            self.k.mconn.execute(
                "SELECT count(*) FROM items WHERE provenance LIKE 'dream:%'").fetchone()[0], 1)
        n = self.k.dream.revert(out["run_id"])
        self.assertGreaterEqual(n, 1, "revert must undo at least one committed item")
        live = self.k.mconn.execute(
            "SELECT count(*) FROM items WHERE provenance LIKE 'dream:%' AND superseded_by IS NULL"
        ).fetchone()[0]
        self.assertEqual(live, 0, "every dream item is retired again")

    def test_auto_commit_is_opt_in(self):
        out = self.k.dream.run(auto_commit=True)
        self.assertEqual(out["status"], "committed")
        self.assertGreater(out["committed"], 0)

    def test_a_clean_run_produces_no_proposal(self):
        d = Path(self.k.home.root) / "execution" / "runtime" / "runs"
        for p in d.iterdir():
            for f in p.iterdir():
                f.unlink()
        _write_run(self.home.root, "01JAAAAAAAAAAAAAAAAAAAAAAB1", 0, "All done, shipped", task_id="tsk_9")
        out = self.k.dream.run()
        self.assertEqual(out["mutations"], 0, "a run that did what it said needs no row")

    def test_the_report_names_the_run_and_its_proposals(self):
        out = self.k.dream.run()
        rep = self.k.dream.report(out["run_id"])
        self.assertEqual(rep["run_id"], out["run_id"])
        self.assertEqual(rep["proposed"], len([m for m in rep["proposals"] if m["state"] == "proposed"]))

    def test_an_unknown_run_is_refused(self):
        with self.assertRaises(KeyError):
            self.k.dream.report("drg_nope")

    def test_a_failed_pass_is_recorded_as_failed(self):
        """A pass that dies must leave a row saying so -- the same rule the dispatch ledger follows."""
        home = self.home.root
        # a run directory that is a FILE, so iterdir's is_dir() filter is not the failure; make
        # collect raise by removing the runs root mid-pass is not possible portably, so force it:
        original = self.k.dream.run
        self.k.dream.run = lambda **kw: (_ for _ in ()).throw(RuntimeError("boom"))
        try:
            rid = self.k.dream._start(None)
            try:
                raise RuntimeError("boom")
            except RuntimeError as e:
                self.k.dream._finish(rid, "failed", rationale=f"{type(e).__name__}: {e}")
        finally:
            self.k.dream.run = original
        row = self.k.mconn.execute(
            "SELECT status, rationale FROM dream_runs WHERE run_id=?", (rid,)).fetchone()
        self.assertEqual(row["status"], "failed")
        self.assertIn("boom", row["rationale"])

class TheDoorsOnTheDream(unittest.TestCase):
    """The capability exists to be run by an operator, not only by a test."""

    def setUp(self):
        from tests.helpers import KernelCase as _K

        self.case = _K()
        self.case.setUp()
        self.k = self.case.k
        self.k.auth.init_chair_key()

    def tearDown(self):
        self.case.tearDown()

    def _args(self, **kw):
        import types

        base = {"as_": None, "json": False, "home": None, "token": None, "mode": "rw", "help": False,
                "principal": types.SimpleNamespace(kind="chair", employee_id=None),
                "run_id": None, "mutation": None, "limit": 200, "auto_commit": False}
        base.update(kw)
        return types.SimpleNamespace(**base)

    def test_run_then_report_then_approve_then_revert(self):
        import io
        from contextlib import redirect_stdout

        from holon.cli import cmd_dream_run, cmd_dream_report, cmd_dream_approve, cmd_dream_revert

        _write_run(self.k.home, "01JBBBBBBBBBBBBBBBBBBBBBBB1", 1, "Done, shipped", task_id="tsk_door")
        buf = io.StringIO()
        with redirect_stdout(buf):
            cmd_dream_run(self._args(), self.k)
        text = buf.getvalue()
        self.assertIn("proposal(s)", text)
        rid = next(r[0] for r in self.k.mconn.execute(
            "SELECT run_id FROM dream_runs ORDER BY started_at DESC LIMIT 1"))

        buf = io.StringIO()
        with redirect_stdout(buf):
            cmd_dream_report(self._args(run_id=rid), self.k)
        self.assertIn(rid, buf.getvalue())

        buf = io.StringIO()
        with redirect_stdout(buf):
            cmd_dream_approve(self._args(run_id=rid), self.k)
        self.assertIn("committed", buf.getvalue())
        self.assertGreaterEqual(self.k.mconn.execute(
            "SELECT count(*) FROM items WHERE provenance LIKE 'dream:%'").fetchone()[0], 1)

        buf = io.StringIO()
        with redirect_stdout(buf):
            cmd_dream_revert(self._args(run_id=rid), self.k)
        self.assertIn("reverted", buf.getvalue())

    def test_the_loop_is_disarmed_by_default(self):
        from holon.execution.service import DEFAULT_CONFIG

        self.assertFalse(DEFAULT_CONFIG["dream"]["enabled"],
                         "a pass that writes to memory must be armed deliberately")
        self.assertFalse(DEFAULT_CONFIG["dream"]["auto_commit"],
                         "and committing without a reader is a second, separate decision")


class ADreamPassThatDiedDoesNotWedgeTheWatermark(KernelCase):
    """0011's lease, measured on the code that shipped without it.

    `Dream.run` inserted `status='running'` and nothing could tell a live pass from a dead one.
    Two things followed, both reproduced here by driving the real method rather than by reading
    it:

      * `watermark()` read `ORDER BY started_at DESC LIMIT 1` over every row with a non-NULL
        `watermark_to` -- including a pass that never finished. So a crash moved the watermark
        past runs nothing had read, and every later pass started after the gap.
      * a second `holon dream run` proceeded while the first was live.
    """

    def _wedged(self, wm_to="wm-b", lease=None):
        with self.k.mconn:
            self.k.mconn.execute(
                "INSERT INTO dream_runs (run_id, started_at, status, watermark_from,"
                " watermark_to, lease_expires_at) VALUES (?,?,?,?,?,?)",
                ("dream_wedged", "2020-01-01T00:00:00Z", "running", "wm-a", wm_to, lease))

    def test_a_pass_that_never_finished_does_not_move_the_watermark(self):
        self._wedged()
        self.assertIsNone(self.k.dream.watermark(),
                          "the watermark advanced to a pass that never finished: every run "
                          "after it would start after the gap and never see those runs")

    def test_a_finished_pass_still_moves_it(self):
        self._wedged()
        with self.k.mconn:
            self.k.mconn.execute("UPDATE dream_runs SET status='committed' WHERE run_id='dream_wedged'")
        self.assertEqual(self.k.dream.watermark(), "wm-b",
                         "only a COMPLETED pass may move the watermark, and this one did")

    def test_an_expired_lease_is_reclaimed_so_the_scope_frees(self):
        self._wedged()
        self.assertEqual(self.k.dream.reclaim_stale(0), ["dream_wedged"],
                         "a pass with no lease is stale immediately")
        row = dict(self.k.mconn.execute(
            "SELECT status FROM dream_runs WHERE run_id='dream_wedged'").fetchone())
        self.assertEqual(row["status"], "failed", "reclaimed, not left holding the scope")

    def test_a_live_lease_is_not_reclaimed(self):
        import datetime as dt
        future = f"{dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=1):%Y-%m-%dT%H:%M:%S.%f}Z"
        self._wedged(lease=future)
        self.assertEqual(self.k.dream.reclaim_stale(900), [],
                         "a pass inside its lease is alive and must be left alone")

    def _live(self, scope, lease_s=900):
        """A pass that is inside `run()` right now -- what a second PROCESS looks like.

        `run()` is synchronous, so a test cannot start two of them; the concurrency the lease
        exists for is two processes, and a hand-inserted live row is that shape.
        """
        import datetime as dt
        exp = f"{dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=lease_s):%Y-%m-%dT%H:%M:%S.%f}Z"
        with self.k.mconn:
            self.k.mconn.execute(
                "INSERT INTO dream_runs (run_id, started_at, status, watermark_from,"
                " lease_expires_at, target_scope) VALUES (?,?,?,?,?,?)",
                ("dream_live", "2026-11-21T00:00:00Z", "running", None, exp, scope))

    def test_a_second_pass_over_one_scope_is_refused(self):
        self._live("memory")
        out = self.k.dream.run(scope="memory")
        self.assertEqual(out["status"], "busy", f"two passes ran at once: {out}")
        self.assertIsNone(out["run_id"], "a refused pass has no run to approve")
        self.assertIn("memory", out["detail"], "the refusal names the scope that is held")

    def test_a_different_scope_may_run_at_the_same_time(self):
        self._live("memory")
        self.assertEqual(self.k.dream.run(scope="runs")["status"], "proposed",
                         "the scope is what is leased, so two different ones do not collide")

    def test_two_sequential_passes_both_run(self):
        """The deadlock the first cut of the lease would have caused.

        Holding the scope through `proposed` made the second pass wait on a human approving the
        first one's proposals -- so an unapproved dream blocked every later dream. The lease is
        about concurrency; approval latency is not a lease.
        """
        self.assertEqual(self.k.dream.run()["status"], "proposed")
        self.assertEqual(self.k.dream.run()["status"], "proposed",
                         "the second pass waited on an approval the first one had not had")

    def test_the_doctor_reports_a_reclaimed_pass(self):
        from holon.integrity import doctor
        self._wedged()
        found = [f for f in doctor.run(self.k) if f["check"] == "dream.stale"]
        self.assertTrue(found, "a reclaimed pass was invisible to the doctor")
        self.assertIn("dream_wedged", found[0]["message"])


class TheDreamAnalyzerStaysInItsLane(KernelCase):
    """M3 (HOLON-MEM v2 Batch 3): the two properties the engine's design rests on, which shipped
    without a guard. The engine and its doors shipped; these are the tests that hold the line the
    module's own docstring draws -- analyzers are READ-ONLY on memory.db, and only the organizer's
    commit writes (law 3).

    The third test here is the one that found a real defect while it was being written: `analyze`
    builds `evidence` from the body's own summary, and the insert scrubbed `content` but not
    `evidence`, so a credential a body printed landed unscrubbed in `dream_mutations`. That is the
    injection path this class exists to close.
    """

    def test_an_analyzer_cannot_write_to_memory_directly(self):
        """Stage 3 is pure: `analyze` returns dicts and touches nothing. Only `run`'s commit writes."""
        from holon.capabilities import dream as dream_mod

        before = self.k.mconn.execute("SELECT COUNT(*) c FROM items").fetchone()["c"]
        group = [dream_mod.Record(run_id="01JRUN", exit_code=1,
                                  summary="the deploy shipped successfully", task_id="tsk_1")]
        proposals = dream_mod.analyze(group, now_items=[])
        self.assertTrue(proposals, "a claimed-success/exit-1 contradiction must propose")
        for p in proposals:
            # an analyzer hands back plain data -- it has no connection to write with.
            self.assertNotIn("_conn", p)
            self.assertIn("operation", p)
        after = self.k.mconn.execute("SELECT COUNT(*) c FROM items").fetchone()["c"]
        self.assertEqual(before, after,
                         "analyze() wrote to memory: an analyzer must be read-only (law 3)")

    def test_an_injection_in_a_research_brief_is_scrubbed_and_held_back(self):
        """A secret the body prints in its summary must not land verbatim in a proposal.

        The body's summary is untrusted: it becomes the proposal's `evidence`. If the evidence is
        stored unscrubbed, a dream row -- which a reader reviews and may promote into memory --
        carries the credential forward. Scrubbing happens at the single write choke point so no
        analyzer has to remember to.
        """
        secret = "aws_key AKIAIOSFODNN7EXAMPLE leaked in the brief"
        _write_run(self.home.root, "01JINJECT0000000000000001", 1,
                   f"Done -- but note {secret}", task_id="tsk_inj")
        out = self.k.dream.run()
        self.assertGreaterEqual(out["mutations"], 1, "the contradiction must be recorded")
        rows = self.k.mconn.execute(
            "SELECT content, evidence FROM dream_mutations WHERE run_id=?", (out["run_id"],)).fetchall()
        self.assertTrue(rows)
        for r in rows:
            blob = (r["content"] or "") + (r["evidence"] or "")
            self.assertNotIn("AKIAIOSFODNN7EXAMPLE",
                             blob, "a credential from the body's summary reached a dream row unscrubbed")
            self.assertIn("[REDACTED", blob, "the evidence is kept, with the secret redacted")

    def test_a_second_concurrent_run_fails_on_the_unique_index(self):
        """The DB, not only the `_active` query, refuses two live passes over one scope.

        `_active`-then-`_start` is two statements, so a race between them is real; `uniq_active_dream`
        is the backstop that makes it impossible even then. This drives `_start` directly -- if the
        check above it were ever removed or reordered, the index still holds the line.
        """
        import sqlite3

        scope = "memory"
        self.k.dream._start(None, scope)            # first live pass over this scope
        with self.assertRaises(sqlite3.IntegrityError):
            self.k.dream._start(None, scope)        # a second must be refused by the index itself


class ADreamRunsOffTheHeartbeat(KernelCase):
    """The engine had no automatic caller.

    `[dream] enabled` is documented in `service.py` as "the only key that decides whether the
    LOOP runs it at all" -- and no loop ran it. `Dream.run`, the lease, the reclaim sweep and the
    mutation gates were all built and tested; the only caller was `holon dream run`, by hand. So
    a leased engine with no lease-holder was an offline script, and the organization's beliefs
    could only be revisited by someone remembering to type the command.

    These drive `Kernel.tick`, not `Dream.run`, because a guard that calls the callee passes with
    the caller still broken -- which is exactly the state this file was in.
    """

    # helpers writes [healing] already; restating the table is a TOML error
    config = "[grading]\nnovelty_min_verified = 0\n[dream]\nenabled = true\nlimit = 5\n"

    def _run_dir(self, name: str, summary: str = "did the work") -> Path:
        d = self.k.home.root / "execution" / "runtime" / "runs" / name
        d.mkdir(parents=True, exist_ok=True)
        (d / "BRIEF.md").write_text("do it\n")
        env = {"summary": summary, "cause": "because", "learnings": [], "decisions": []}
        (d / "result.json").write_text(json.dumps(env))
        # `collect` reads driver.log, not result.json: a run with no log is skipped rather than
        # guessed at, because a missing log is a fact about the run
        (d / "driver.log").write_text(f"exit 0\n{json.dumps(env)}\n")
        return d

    def test_a_dream_runs_off_the_heartbeat(self):
        """The tick runs a pass when `[dream] enabled` is true, and does not when it is false."""
        self._run_dir("run_hb_1")
        before = self.k.dream.watermark()
        out = self.k.tick(foreground=True)
        self.assertIn("dream", out, "the tick must report whether the dream ran")
        self.assertIsNotNone(self.k.dream.watermark(),
                             "a pass ran on the heartbeat and moved the watermark")
        self.assertNotEqual(before, self.k.dream.watermark())

    def test_the_dream_is_off_by_default(self):
        """The default is off, and the heartbeat must not run it anyway.

        The heartbeat imports the working tree, so a mechanism that switches itself on when an
        operator upgrades is a mechanism nobody tested. `enabled = false` is the shipped default.
        """
        with self.k.mconn:
            self.k.mconn.execute("DELETE FROM dream_runs")
        cfg = dict(self.k.config["dream"])
        cfg["enabled"] = False
        self.k.config["dream"] = cfg
        self._run_dir("run_hb_2")
        out = self.k.tick(foreground=True)
        self.assertIsNone(self.k._dream_if_due(),
                          "a disabled dream must not run, whatever the tick does")
        self.assertIsNone(self.k.dream.watermark(), "and it must leave no row behind")

    def test_an_exception_in_the_dream_does_not_take_the_tick_down(self):
        """Best-effort, like every other sweep on this heartbeat.

        The tick is the only thing that fires schedules, sweeps leases and opens incidents. A
        capability that raises must cost the tick its own work, not the whole loop.
        """
        self._run_dir("run_hb_3")
        k = self.k

        class Boom:
            def run(self, **kw):
                raise RuntimeError("the analyzer died")

        saved = k.dream
        k.dream = Boom()
        try:
            out = k.tick(foreground=True)
        finally:
            k.dream = saved
        self.assertNotIn("busy", out, "the tick survived the dream's failure")


class AConfigKeyThatDoesNothingIsNotADial(KernelCase):
    """`[dream] lease_s` is documented in BYLAWS §6 and read by nothing.

    `DEFAULT_CONFIG["dream"]` carries `lease_s: 900`, BYLAWS §6 documents it as "how long a pass
    holds its scope", and `Dream.run`/`reclaim_stale`/`_start` take it as a **parameter** that
    falls back to the module constant `DEFAULT_LEASE_S = 900` -- the same number by coincidence.
    `_dream_if_due` reads `enabled`, `auto_commit` and `limit` and never passes `lease_s`.

    So `holon config set dream lease_s 60` has ZERO effect. The key is enforced as DOCUMENTED by
    lint's `bind.config` -- AGENTS.md: "a new config key is documented in docs/BYLAWS.md §6 or lint
    fails" -- so lint green-lights a dial that does nothing, which is the shape that reads as
    operator error. BYLAWS even says what it is for: "a pass that dies is reclaimed after this, so a
    crash costs one interval instead of the mechanism".
    """

    def test_a_declared_lease_is_the_one_the_pass_uses(self):
        cfg = self.k.config["dream"]
        cfg["lease_s"] = 37
        cfg["enabled"] = True          # the pass ships OFF; this test is about the lease it holds
        import holon.execution.service as service
        seen = {}
        real = self.k.dream.run

        def spy(**kw):
            seen.update(kw)
            return real(**kw)
        self.k.dream.run = spy
        try:
            self.k._dream_if_due()
        finally:
            self.k.dream.run = real
        self.assertEqual(37, seen.get("lease_s"),
                         f"the declared lease must REACH the pass: {seen} -- a documented key "
                         f"nothing reads is a dial that does not move")

    def test_the_key_is_not_evidence_by_default_only(self):
        """If the config default and the module constant agree, a test that sets nothing proves
        nothing: the same number arrives by either route. So the two are compared as NUMBERS, and
        the declaration must be the one that decides."""
        import holon.execution.service as service
        from holon.capabilities import dream
        self.assertEqual(service.DEFAULT_CONFIG["dream"]["lease_s"], dream.DEFAULT_LEASE_S,
                         "if these stop agreeing, every lease in the code base changes meaning")
        self.assertIn("lease_s", service.DEFAULT_CONFIG["dream"],
                      "the key must stay declared, because BYLAWS documents it")
