"""B5 guard tests: the tombstone-aware automation lifecycle (tests 1-6).

THE PLAN BEING GUARDED. Approved plan tsk_01M9WYFRZNGC5JX9QMX0VTPF1W step 1, tests first:

  1. a tombstoned capability parent is not recreated by Home.ensure fallback paths;
  2. a mid-delete crash replays its recorded intent and converges -- replaying the same
     intent_id is a no-op, a stale-generation transition is refused;
  3. draining-before-archive -- a tombstone transition is refused unless the row is
     draining, and draining rows are excluded from the testing/production sweeps;
  4. a simulated store/FS fault quarantines the subject and deletes nothing (row,
     schedules row and FS path all intact, no cascade to children);
  5. purge and promotion (testing -> production) without the Chair are refused, and no
     code path purges unattended;
  6. manifest rendering carries no secrets (a seeded fake secret in note/dossier is
     absent from the output).

Plus the migration map: 0047 is a NEW migration over the existing
`automation_lifecycle` table (no parallel registry table, no edited applied migration)
that preserves every adopted/wake/operation row's state exactly.
"""

from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from holon.core import vocab
from holon.core.paths import Home
from holon.execution import lifecycle

_MIG_DIR = Path(__file__).resolve().parents[1] / "holon" / "migrations" / "work"

_PREREQ = """
CREATE TABLE schedules (id TEXT PRIMARY KEY, kind TEXT, cron TEXT, enabled INTEGER);
CREATE TABLE adopted_automations (id TEXT PRIMARY KEY, backend TEXT, unit TEXT, purpose TEXT,
                                  last_seen TEXT, last_seen_at TEXT, adopted_by TEXT, adopted_at TEXT);
CREATE TABLE events (
  seq         INTEGER PRIMARY KEY AUTOINCREMENT,
  ts          TEXT NOT NULL,
  entity      TEXT NOT NULL,
  entity_id   TEXT NOT NULL,
  from_status TEXT,
  to_status   TEXT,
  actor       TEXT NOT NULL,
  note        TEXT,
  prev_hash   TEXT,
  hash        TEXT,
  trace_id    TEXT
);
CREATE INDEX idx_events_entity ON events(entity, entity_id);
"""


def _lifecycle_migrations():
    return [f"{p.name}" for p in sorted(_MIG_DIR.glob("*.sql"))
            if "automation_lifecycle" in p.read_text()]


def _apply(conn, names=None):
    for name in (names or _lifecycle_migrations()):
        conn.executescript((_MIG_DIR / name).read_text())


def db() -> sqlite3.Connection:
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    c.executescript(_PREREQ)
    _apply(c)
    return c


class TombstoneLifecycleCase(unittest.TestCase):
    def setUp(self):
        self.conn = db()
        self.l = lifecycle.Lifecycle(self.conn)

    def tearDown(self):
        self.conn.close()

    def _testing(self, kind, ref):
        self.l.declare(kind, ref, actor="chair")
        self.l.set_state(kind, ref, "testing", actor="chair")

    # Test 1: tombstoned parent not recreated (also via Home.ensure on a real home).
    def test_1_tombstoned_parent_not_recreated_by_home_ensure(self):
        with tempfile.TemporaryDirectory() as td:
            home = Home(Path(td))
            home.work_db.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(home.work_db)
            conn.row_factory = sqlite3.Row
            conn.executescript(_PREREQ)
            _apply(conn)
            parent = home.root / "capabilities" / "logbook"
            lc = lifecycle.Lifecycle(conn)
            lc.declare("adopted", "logbook-unit", actor="chair")
            lc.set_state("adopted", "logbook-unit", "testing", actor="chair")
            lc.transition_to_tombstone("adopted", "logbook-unit", parent,
                                       actor="chair", intent_id="intent-tomb-1")
            self.assertEqual(lc.state_of("adopted", "logbook-unit"), "tombstoned")
            conn.commit()  # the mode=ro lookup in ensure() must see the committed tombstone
            conn.close()
            home.ensure()
            self.assertFalse(parent.exists(),
                             "Home.ensure recreated a tombstoned capabilities/logbook parent")
            home.ensure()
            self.assertFalse(parent.exists())
            # Non-tombstoned trees are still created.
            self.assertTrue(home.memory_db.parent.exists())
            self.assertTrue(home.runs_dir.exists())

    def test_1b_cold_home_without_registry_still_creates_parents(self):
        with tempfile.TemporaryDirectory() as td:
            home = Home(Path(td))
            home.ensure()
            self.assertTrue(home.logbook_db.parent.exists())

    # Test 2: CAS intent replay no-op + stale-generation refusal.
    def test_2_intent_replay_is_noop_and_stale_generation_refused(self):
        self._testing("operation", "t1")
        gen0 = self.l.generation_of("operation", "t1")
        self.assertEqual(gen0, 1)  # declare=0, testing=1
        self.l.set_state("operation", "t1", "draining", actor="kernel",
                         expected_generation=gen0, intent_id="intent-1")
        self.assertEqual(self.l.generation_of("operation", "t1"), 2)
        # Replay after a crash: same intent, stale expected generation -> no-op, no bump.
        out = self.l.set_state("operation", "t1", "draining", actor="kernel",
                               expected_generation=gen0, intent_id="intent-1")
        self.assertEqual(out, "draining")
        self.assertEqual(self.l.generation_of("operation", "t1"), 2)
        # Stale generation under a different intent -> refused, row untouched.
        with self.assertRaises(lifecycle.LifecycleError):
            self.l.set_state("operation", "t1", "tombstoned", actor="kernel",
                             expected_generation=gen0, intent_id="intent-2")
        self.assertEqual(self.l.state_of("operation", "t1"), "draining")
        # Same-state without an intent is still the legacy refusal.
        with self.assertRaises(lifecycle.LifecycleError):
            self.l.set_state("operation", "t1", "draining", actor="kernel")

    # Test 3: draining before tombstone; sweep exclusion; children before parents.
    def test_3_draining_before_tombstone_and_child_before_parent(self):
        self._testing("adopted", "subj")
        with self.assertRaises(lifecycle.LifecycleError):
            # testing -> tombstoned skips draining: refused by the FSM itself.
            self.l.set_state("adopted", "subj", "tombstoned", actor="chair")
        self.l.set_state("adopted", "subj", "draining", actor="kernel", intent_id="i1")
        sweep = [r[0] for r in self.conn.execute(
            "SELECT ref FROM automation_lifecycle WHERE state IN ('testing','production')")]
        self.assertNotIn("subj", sweep)
        self.l.set_state("adopted", "subj", "tombstoned", actor="chair", intent_id="i2")
        # Replaying the whole tombstone operation with its intent converges.
        self.assertEqual(
            self.l.transition_to_tombstone("adopted", "subj", "/x/subj",
                                           actor="chair", intent_id="i2"),
            "tombstoned")

        # Children before parents.
        parent = "/srv/caps/logbook"
        self._testing("adopted", "child")
        self.l.set_state("adopted", "child", "draining", actor="kernel",
                         subject_path=f"{parent}/child")
        self._testing("adopted", "parent")
        self.l.set_state("adopted", "parent", "draining", actor="kernel",
                         subject_path=parent)
        with self.assertRaises(lifecycle.LifecycleError):
            self.l.transition_to_tombstone("adopted", "parent", parent, actor="chair")
        self.assertEqual(self.l.state_of("adopted", "parent"), "draining")
        self.l.transition_to_tombstone("adopted", "child", f"{parent}/child", actor="chair")
        self.l.transition_to_tombstone("adopted", "parent", parent, actor="chair")
        self.assertEqual(self.l.state_of("adopted", "parent"), "tombstoned")

    # Test 4: fault quarantine deletes nothing, cascades nowhere.
    def test_4_fault_quarantine_deletes_nothing_and_does_not_cascade(self):
        with tempfile.TemporaryDirectory() as td:
            subj = Path(td) / "thing"
            subj.mkdir()
            (subj / "keep.txt").write_text("evidence", encoding="utf-8")
            self.conn.execute(
                "INSERT INTO schedules VALUES ('sch_q','recurring','0 7 * * *',1)")
            self._testing("adopted", "q1")
            self.l.set_state("adopted", "q1", "draining", actor="kernel",
                             subject_path=str(subj))
            self._testing("adopted", "q1-child")
            self.l.set_state("adopted", "q1-child", "draining", actor="kernel",
                             subject_path=str(subj / "child"))
            self.l.set_state("adopted", "q1-child", "tombstoned", actor="kernel")
            before = self.conn.execute(
                "SELECT count(*) FROM automation_lifecycle").fetchone()[0]
            try:
                raise OSError("simulated store fault")
            except OSError as fault:
                self.l.quarantine("adopted", "q1", fault, actor="kernel")
            self.assertEqual(self.l.state_of("adopted", "q1"), "quarantined")
            self.assertTrue((subj / "keep.txt").exists())
            self.assertEqual(self.conn.execute(
                "SELECT count(*) FROM schedules WHERE id='sch_q'").fetchone()[0], 1)
            self.assertEqual(self.conn.execute(
                "SELECT count(*) FROM automation_lifecycle").fetchone()[0], before)
            # No cascade: the child row is untouched, and quarantine is revocable.
            self.assertEqual(self.l.state_of("adopted", "q1-child"), "tombstoned")
            self.l.set_state("adopted", "q1", "draining", actor="kernel")

    # Test 5: purge/promotion refused without the Chair; purge never deletes the row.
    def test_5_purge_and_promotion_refused_without_chair(self):
        self._testing("operation", "t5")
        with self.assertRaises(lifecycle.LifecycleError):
            self.l.set_state("operation", "t5", "production", actor="kernel",
                             dossier="d", probed=True)
        with self.assertRaises(lifecycle.LifecycleError):
            self.l.set_state("operation", "t5", "production", actor="emp:emp_1",
                             dossier="d", probed=True)
        self.l.transition_to_tombstone("operation", "t5", "/srv/t5", actor="kernel")
        with self.assertRaises(lifecycle.LifecycleError):
            self.l.set_state("operation", "t5", "purged", actor="kernel")
        with self.assertRaises(lifecycle.LifecycleError):
            self.l.set_state("operation", "t5", "purged", actor="emp:emp_1")
        self.l.set_state("operation", "t5", "purged", actor="chair")
        self.assertEqual(self.l.state_of("operation", "t5"), "purged")  # row retained
        with self.assertRaises(lifecycle.LifecycleError):
            self.l.set_state("operation", "t5", "retired", actor="chair")  # terminal

    # Test 6: redacted manifest.
    def test_6_manifest_carries_no_secrets(self):
        self.l.declare("adopted", "m1", actor="chair", note="SECRET-NOTE-XYZ")
        self.l.set_state("adopted", "m1", "testing", actor="chair",
                         note="SECRET-NOTE-XYZ",
                         dossier="/secret/dossier-SECRET-DOSSIER-XYZ")
        self.l.set_state("adopted", "m1", "draining", actor="kernel",
                         subject_path="/xome_placeholder/capabilities/logbook")
        blob = json.dumps(self.l.manifest())
        self.assertNotIn("SECRET-NOTE-XYZ", blob)
        self.assertNotIn("SECRET-DOSSIER-XYZ", blob)
        self.assertNotIn("/xome_placeholder", blob)
        man = self.l.manifest()
        row = [r for r in man["rows"] if r["ref"] == "m1"][0]
        self.assertEqual(row["subject"], "logbook")  # basename only
        self.assertTrue(row["dossier_present"])
        self.assertTrue(row["note_present"])
        self.assertEqual(man["counts"].get("adopted/draining"), 1)


class MigrationMapCase(unittest.TestCase):
    """0047 preserves every row's state (the committed adopted/wake/operation map)."""

    def test_0047_preserves_states_and_extends_check(self):
        self.assertIn("draining", vocab.AUTOMATION_STATES)
        self.assertIn("tombstoned", vocab.AUTOMATION_STATES)
        self.assertIn("purged", vocab.AUTOMATION_STATES)
        self.assertIn("quarantined", vocab.AUTOMATION_STATES)
        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        conn.executescript(_PREREQ)
        _apply(conn, ["0038_automation_lifecycle.sql", "0039_lifecycle_probed.sql"])
        seed = [("operation", "sch_1", "production"), ("operation", "sch_2", "testing"),
                ("wake", "sch_3", "retired"), ("adopted", "u1", "proposed"),
                ("adopted", "u2", "testing")]
        for kind, ref, state in seed:
            conn.execute(
                "INSERT INTO automation_lifecycle (kind, ref, state, since, changed_by) "
                "VALUES (?,?,?,?, 'chair')", (kind, ref, state, "2026-01-01T00:00:00Z"))
        conn.commit()
        mig47 = [n for n in _lifecycle_migrations() if n.startswith("0047")]
        self.assertEqual(len(mig47), 1, "exactly one new lifecycle migration (0047)")
        conn.executescript((_MIG_DIR / mig47[0]).read_text())
        got = {(r["kind"], r["ref"]): (r["state"], r["generation"]) for r in conn.execute(
            "SELECT kind, ref, state, generation FROM automation_lifecycle")}
        for kind, ref, state in seed:
            self.assertEqual(got[(kind, ref)], (state, 0))
        # The extended CHECK admits the new states; the old ones still validate.
        conn.execute(
            "INSERT INTO automation_lifecycle (kind, ref, state, since) "
            "VALUES ('adopted','u3','tombstoned','2026-01-01T00:00:00Z')")
        conn.close()
