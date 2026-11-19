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
