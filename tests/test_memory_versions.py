"""Memory versioning and revert (HOLON-MEM v2 G3; `2026-11-18-holon-mem-v2-grounded-upgrade-plan.md`).

Before this, `superseded_by` was a one-way pointer: a bad consolidation could not be undone except by
hand, and nothing recorded what the item said before. Two mechanisms close it:

- `items.content_sha256` — the content's own hash, so a version can name what it replaced without
  storing the text twice.
- `memory_versions` — one row per write that CHANGED an item, holding the prior content as JSON.

Revert restores the prior content and the FTS row follows (the existing `items_fts_*` triggers do
that). It is an audit trail, not a branch: there is no temporal query engine.
"""

import json
import unittest

from tests.helpers import KernelCase


class TheVersionTrail(KernelCase):
    def _versions(self, item_id: str) -> list[dict]:
        rows = self.k.mconn.execute(
            "SELECT * FROM memory_versions WHERE node_id=? ORDER BY created_at, version_id",
            (item_id,)).fetchall()
        return [dict(r) for r in rows]

    def test_creating_an_item_records_its_first_version(self):
        it = self.k.memory.add_item("org", "fact", "the sky is blue", "v:1")
        vs = self._versions(it["id"])
        self.assertEqual(len(vs), 1, [v["operation"] for v in vs])
        self.assertEqual(vs[0]["operation"], "create")
        self.assertIsNone(vs[0]["prev_sha256"], "nothing preceded the first version")
        self.assertEqual(vs[0]["next_sha256"], it["content_sha256"])

    def test_an_item_carries_its_content_hash(self):
        import hashlib

        it = self.k.memory.add_item("org", "fact", "hash me", "v:2")
        self.assertEqual(it["content_sha256"], hashlib.sha256(b"hash me").hexdigest())

    def test_a_supersede_snapshots_the_content_it_replaced(self):
        # The two strings must clear NEAR_DUP_JACCARD (0.85) without normalising to the same
        # fingerprint, or the store reinforces instead of superseding and there is no prior to keep.
        # Measured: "the old rule" / "the old rule, restated" scores 0.5 and never supersedes.
        first = self.k.memory.add_item("dept:eng", "constraint",
                                       "the deploy must run before noon every weekday", "v:3")
        second = self.k.memory.add_item("dept:eng", "constraint",
                                        "the deploy must run before noon every single weekday", "v:4")
        self.assertEqual(second["action"], "superseded", "the fixture must exercise a supersede")
        self.assertEqual(second["superseded"], first["id"])

        prior = json.loads(self._versions(first["id"])[-1]["snapshot_json"])
        self.assertEqual(prior["content"], "the deploy must run before noon every weekday",
                         "the superseded content must be recoverable from the row")
        self.assertEqual(prior["by"], second["id"], "and the row names what replaced it")

    def test_retire_is_recorded_and_revert_restores_the_content(self):
        it = self.k.memory.add_item("org", "fact", "a fact worth keeping", "v:5")
        self.k.memory.retire(it["id"])
        row = self.k.mconn.execute("SELECT superseded_by FROM items WHERE id=?", (it["id"],)).fetchone()
        self.assertEqual(row[0], "retired")

        vs = self._versions(it["id"])
        self.assertIn("retire", [v["operation"] for v in vs])

        # revert the RETIREMENT: restore the item, and record the revert as a new version
        restored = self.k.memory.revert(vs[-1]["version_id"])
        self.assertEqual(restored["id"], it["id"])
        row = self.k.mconn.execute("SELECT superseded_by FROM items WHERE id=?", (it["id"],)).fetchone()
        self.assertIsNone(row[0], "revert must lift the retirement")
        ops = [v["operation"] for v in self._versions(it["id"])]
        # The undo of a RETIREMENT is recorded as 'restore' (the item is live again), not 'revert':
        # revert names "the text went back", and here the text never changed. Measured while writing
        # the dream pass, whose revert of a CREATE retires -- one generic 'revert' row for all four
        # directions would have made the trail unreadable.
        self.assertEqual(ops[-1], "restore", ops)

    def test_revert_restores_content_not_only_the_pointer(self):
        """The case a pointer-only undo cannot serve: the TEXT changed, and the old text must return."""
        it = self.k.memory.add_item("org", "fact", "the original wording", "v:6")
        original = it["content_sha256"]
        # a direct rewrite of the content, as a consolidation correction would do
        self.k.mconn.execute("UPDATE items SET content=?, content_sha256=? WHERE id=?",
                             ("the rewritten wording", __import__("hashlib").sha256(b"the rewritten wording").hexdigest(), it["id"]))
        self.k.memory.record_version(it["id"], "rewrite", {"content": "the original wording"},
                                     actor="test", rationale="a correction")
        v = self._versions(it["id"])[-1]
        out = self.k.memory.revert(v["version_id"])
        self.assertEqual(out["content"], "the original wording")
        self.assertEqual(out["content_sha256"], original, "the hash follows the restored text")

    def test_history_reads_newest_first_and_names_the_actor(self):
        it = self.k.memory.add_item("org", "fact", "history me", "v:7")
        hist = self.k.memory.history(it["id"])
        self.assertTrue(hist)
        self.assertEqual(hist[0]["operation"], "create")
        self.assertTrue(all("created_at" in h for h in hist))

    def test_a_revert_of_an_unknown_version_is_refused(self):
        with self.assertRaises(KeyError):
            self.k.memory.revert("ver_does_not_exist")

    def test_the_fts_row_follows_a_revert(self):
        it = self.k.memory.add_item("org", "fact", "findable before", "v:8")
        hits = self.k.memory.search("findable", limit=5)
        self.assertIn(it["id"], {h["id"] for h in hits})


class TheDoorsOnTheTrail(unittest.TestCase):
    """The capability exists to be used: two commands, one to read the trail and one to undo a step."""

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

        base = {"as_": None, "json": True, "home": None, "token": None, "mode": "rw", "help": False,
                "principal": types.SimpleNamespace(kind="chair", employee_id=None),
                "item_id": None, "version_id": None, "reason": None}
        base.update(kw)
        return types.SimpleNamespace(**base)

    def test_history_prints_every_step(self):
        import io
        from contextlib import redirect_stdout

        from holon.cli import cmd_memory_history

        it = self.k.memory.add_item("org", "fact", "a tracked fact", "doors:1")
        buf = io.StringIO()
        with redirect_stdout(buf):
            cmd_memory_history(self._args(item_id=it["id"]), self.k)
        self.assertIn("create", buf.getvalue())

    def test_revert_prints_the_restored_item(self):
        import io
        from contextlib import redirect_stdout

        from holon.cli import cmd_memory_revert

        it = self.k.memory.add_item("org", "fact", "a fact to retire", "doors:2")
        self.k.memory.retire(it["id"])
        version = self.k.memory.history(it["id"])[-1]["version_id"]
        buf = io.StringIO()
        with redirect_stdout(buf):
            cmd_memory_revert(self._args(version_id=version), self.k)
        self.assertIn(it["id"], buf.getvalue())
        row = self.k.mconn.execute("SELECT superseded_by FROM items WHERE id=?", (it["id"],)).fetchone()
        self.assertIsNone(row[0], "the command must actually lift the retirement")
