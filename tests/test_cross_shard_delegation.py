"""Wave-3 C-04 — Holding → Venture cross-shard delegation.

`KernelPool.delegate_task` writes a tracking stub on the origin shard and an
executable child on the target shard; `sync_delegations` (run inside
`tick_all`) mirrors the child's terminal/escalation state back onto the stub,
idempotently, with hash-chained events on both shards and zero FK violations.
"""
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path

from holon.cli import main
from holon.core.paths import Home
from holon.core.topology import TopologyPaths
from holon.execution.pool import KernelPool
from holon.planes.platform.topology_scaffold import init_workspace, scaffold_venture


def _home(root: Path) -> Home:
    init_workspace(root, init_git=False)
    scaffold_venture(root, "alpha", init_git=False)
    (root / "holon.toml").write_text(
        '[healing]\ndoctor_every_min = 0\nallow_unisolated_exec = true\n')
    return Home(root)


def _fk_violations(db: Path) -> int:
    conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        return len(conn.execute("PRAGMA foreign_key_check").fetchall())
    finally:
        conn.close()


class CrossShardDelegationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="holon-delegate-"))
        self._old = os.environ.get("HOLON_CHAIR_KEY_FILE")
        os.environ["HOLON_CHAIR_KEY_FILE"] = str(self.tmp / "keys" / "chair.key")
        (self.tmp / "keys").mkdir()
        self.home = _home(self.tmp / "ws")
        self.tp = TopologyPaths(self.home.root)
        self.pool = KernelPool.for_home(self.home)
        self.addCleanup(self.pool.close)

    def tearDown(self):
        if self._old is None:
            os.environ.pop("HOLON_CHAIR_KEY_FILE", None)
        else:
            os.environ["HOLON_CHAIR_KEY_FILE"] = self._old

    def _delegate(self, **kw):
        kw.setdefault("title", "Grow the thing")
        kw.setdefault("intent", "do the delegated work")
        return self.pool.delegate_task("holding", "venture:alpha", **kw)

    # ── the two-row, two-event shape ─────────────────────────────────────
    def test_delegate_creates_stub_and_child(self):
        r = self._delegate(process_id="PR-009")
        stub, child = r["stub"], r["child"]
        self.assertEqual(stub["target_shard"], "venture:alpha")
        self.assertEqual(stub["delegation_status"], "delegated")
        self.assertEqual(stub["status"], "waiting")
        self.assertEqual(stub["external_assignee_ref"], child["id"])
        self.assertIsNone(stub["origin_shard"])
        self.assertEqual(child["origin_shard"], "holding")
        self.assertEqual(child["origin_task_id"], stub["id"])
        self.assertEqual(child["delegation_status"], "in_progress")
        self.assertEqual(child["status"], "open")
        # the child is executable: _expand queued its first stage ready
        stages = self.pool.get("venture:alpha").work.stages(child["id"])
        self.assertTrue(stages)
        self.assertEqual(stages[0]["status"], "ready")
        # the stub never expands: no stages of its own
        self.assertEqual(
            self.pool.get("holding").work.stages(stub["id"]), [])
        # hash-chained events on BOTH shards
        for scope, tid in (("holding", stub["id"]), ("venture:alpha", child["id"])):
            k = self.pool.get(scope)
            ev = k.work.conn.execute(
                "SELECT COUNT(*) FROM events WHERE entity_id=?", (tid,)).fetchone()[0]
            self.assertGreaterEqual(ev, 2, f"{scope} missing delegation events")

    # ── sync back ────────────────────────────────────────────────────────
    def test_terminal_child_settles_stub_once(self):
        r = self._delegate()
        stub_id, child_id = r["stub"]["id"], r["child"]["id"]
        child_k = self.pool.get("venture:alpha")
        child_k.work._set(child_id, "done", "finished the work", "test")
        out = self.pool.sync_delegations()
        self.assertEqual(len(out["synced"]), 1)
        stub = self.pool.get("holding").work.get(stub_id)
        self.assertEqual(stub["status"], "done")
        self.assertEqual(stub["delegation_status"], "completed")
        # idempotent: a second sweep changes nothing and reports nothing
        self.assertEqual(self.pool.sync_delegations()["synced"], [])
        stub2 = self.pool.get("holding").work.get(stub_id)
        self.assertEqual(stub2["status"], "done")

    def test_needs_input_propagates_back(self):
        r = self._delegate()
        stub_id, child_id = r["stub"]["id"], r["child"]["id"]
        child_k = self.pool.get("venture:alpha")
        child_k.work._set(child_id, "needs_input", "which market?", "test",
                          blocked_reason="which market?")
        self.pool.sync_delegations()
        stub = self.pool.get("holding").work.get(stub_id)
        self.assertEqual(stub["status"], "needs_input")
        self.assertEqual(stub["delegation_status"], "needs_input")
        self.assertEqual(stub["blocked_reason"], "which market?")

    def test_failed_and_cancelled_map_back(self):
        for i, (child_status, want) in enumerate(
                (("failed", ("failed", "failed")), ("cancelled", ("cancelled", "cancelled")))):
            with self.subTest(child_status=child_status):
                r = self.pool.delegate_task(
                    "holding", "venture:alpha", f"W{i}", "i", actor="ceo")
                ck = self.pool.get("venture:alpha")
                ck.work._set(r["child"]["id"], child_status, "x", "test")
                self.pool.sync_delegations()
                stub = self.pool.get("holding").work.get(r["stub"]["id"])
                self.assertEqual((stub["status"], stub["delegation_status"]), want)

    def test_in_flight_child_is_not_propagated(self):
        r = self._delegate()
        self.assertEqual(self.pool.sync_delegations()["synced"], [])
        stub = self.pool.get("holding").work.get(r["stub"]["id"])
        self.assertEqual(stub["delegation_status"], "delegated")
        self.assertEqual(stub["status"], "waiting")

    # ── rejections ───────────────────────────────────────────────────────
    def test_invalid_and_same_scope_rejected(self):
        with self.assertRaises(ValueError):
            self.pool.delegate_task("holding", "venture:nope", "t", "i")
        with self.assertRaises(ValueError):
            self.pool.delegate_task("holding", "holding", "t", "i")
        with self.assertRaises(ValueError):
            self.pool.delegate_task("bogus", "venture:alpha", "t", "i")

    # ── integrity ────────────────────────────────────────────────────────
    def test_foreign_key_check_clean_on_both_shards(self):
        self._delegate()
        child_k = self.pool.get("venture:alpha")
        child_k.work._set(
            self.pool.shards["venture:alpha"].work.conn.execute(
                "SELECT id FROM tasks WHERE origin_task_id IS NOT NULL AND stage IS NULL"
            ).fetchone()[0], "done", "x", "test")
        self.pool.sync_delegations()
        self.assertEqual(_fk_violations(self.tp.holding_db), 0)
        self.assertEqual(_fk_violations(self.tp.venture_db("alpha")), 0)

    def test_tick_all_runs_delegation_sync(self):
        r = self._delegate()
        ck = self.pool.get("venture:alpha")
        ck.work._set(r["child"]["id"], "done", "x", "test")
        out = self.pool.tick_all(foreground=True)
        self.assertNotIn("__delegations__", out["errors"])
        stub = self.pool.get("holding").work.get(r["stub"]["id"])
        self.assertEqual(stub["delegation_status"], "completed")

    # ── the CLI door ─────────────────────────────────────────────────────
    def test_cli_task_delegate_end_to_end(self):
        old = os.environ.get("HOLON_CHAIR_KEY_FILE")
        try:
            rc = main(["--home", str(self.home.root), "task", "delegate",
                       "--to", "venture:alpha", "Via CLI", "--intent", "cli work",
                       "--json"])
        finally:
            if old is None:
                os.environ.pop("HOLON_CHAIR_KEY_FILE", None)
            else:
                os.environ["HOLON_CHAIR_KEY_FILE"] = old
        self.assertEqual(rc, 0)
        stub = self.pool.get("holding").work.conn.execute(
            "SELECT id, target_shard, delegation_status FROM tasks "
            "WHERE target_shard IS NOT NULL AND stage IS NULL").fetchone()
        self.assertIsNotNone(stub)
        self.assertEqual(stub["target_shard"], "venture:alpha")
        self.assertEqual(stub["delegation_status"], "delegated")
        child = self.pool.get("venture:alpha").work.conn.execute(
            "SELECT origin_task_id FROM tasks WHERE origin_task_id IS NOT NULL AND stage IS NULL"
        ).fetchone()
        self.assertEqual(child["origin_task_id"], stub["id"])

    def test_cli_task_delegate_rejects_unknown_scope(self):
        rc = main(["--home", str(self.home.root), "task", "delegate",
                   "--to", "venture:nope", "t", "--intent", "i"])
        self.assertEqual(rc, 2)


if __name__ == "__main__":
    unittest.main()
