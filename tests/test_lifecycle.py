"""The automation lifecycle: who may grant autonomy, and what a state change leaves behind.

Guards for the 2026-11-21 automation re-architecture
(`docs/design/2026-11-21-automation-rearchitecture.md` §3.4).

THE RULE BEING GUARDED. R4: testing runs on the real cadence against real work, and ONLY the Chair
flips `testing -> production`. R7: every existing automation enters `testing`, because none has
been reviewed. So the two things that must never happen are a non-Chair granting production, and a
new row arriving in production by default.

Mutation-verified: letting a non-Chair flip, defaulting new rows to production, or allowing
`retired -> production` each turn a test red.
"""

from __future__ import annotations

import sqlite3
import unittest
from pathlib import Path

from holon.core import vocab
from holon.execution import lifecycle

_MIG_DIR = Path(__file__).resolve().parents[1] / "holon" / "migrations" / "work"


def _lifecycle_migrations(mig_dir=None):
    """Every migration file whose text touches `automation_lifecycle`, in name order.

    Derived from the files rather than listed. A hand-kept list is a place where a new migration is
    silently forgotten -- which is what happened when 0039 added `probed`: this suite failed with
    "no such column: probed" instead of testing the new rule, because the fixture built the table
    from one named file and the others were invisible.
    """
    d = Path(mig_dir) if mig_dir else _MIG_DIR
    return [f"{p.name}" for p in sorted(d.glob("*.sql"))
            if "automation_lifecycle" in p.read_text()] + [
            f"{p.name}" for p in sorted(d.glob("*.py"))
            if "automation_lifecycle" in p.read_text()]


def _apply_lifecycle_migrations(conn, mig_dir=None):
    for name in _lifecycle_migrations(mig_dir):
        conn.executescript((Path(mig_dir or _MIG_DIR) / name).read_text())



# The migration backfills from these two tables, so a test database needs the shapes they have in a
# real instance even when the test only cares about the lifecycle.
_PREREQ = """
CREATE TABLE schedules (id TEXT PRIMARY KEY, kind TEXT, cron TEXT, enabled INTEGER);
CREATE TABLE adopted_automations (id TEXT PRIMARY KEY, backend TEXT, unit TEXT, purpose TEXT,
                                  last_seen TEXT, last_seen_at TEXT, adopted_by TEXT, adopted_at TEXT);
-- The lifecycle writes a hash-chained event for every transition, so the fixture needs the real
-- events table (schema from migrations/work/0001_init.sql plus 0046's trace_id) or the writer
-- raises "no such table"/"no such column" and the audit-chain guards pass for the wrong reason.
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


def db() -> sqlite3.Connection:
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    c.executescript(_PREREQ)
    _apply_lifecycle_migrations(c)
    return c


class TransitionCase(unittest.TestCase):
    def setUp(self):
        self.conn = db()
        self.l = lifecycle.Lifecycle(self.conn)

    def tearDown(self):
        self.conn.close()

    def test_a_new_automation_is_proposed_and_never_production(self):
        self.l.declare("operation", "tsk_1", actor="chair")
        self.assertEqual(self.l.state_of("operation", "tsk_1"), "proposed")

    def test_the_happy_path_is_proposed_testing_production(self):
        self.l.declare("operation", "tsk_1", actor="chair")
        self.l.set_state("operation", "tsk_1", "testing", actor="chair")
        self.l.set_state("operation", "tsk_1", "production", actor="chair", dossier="d", probed=True)
        self.assertEqual(self.l.state_of("operation", "tsk_1"), "production")

    def test_only_the_chair_may_grant_production(self):
        # R4: the flip is the Chair's.
        self.l.declare("operation", "tsk_1", actor="chair")
        self.l.set_state("operation", "tsk_1", "testing", actor="chair")
        with self.assertRaises(lifecycle.LifecycleError):
            self.l.set_state("operation", "tsk_1", "production", actor="emp:emp_1", dossier="d")

    def test_the_kernel_may_not_grant_production_either(self):
        self.l.declare("operation", "tsk_1", actor="chair")
        self.l.set_state("operation", "tsk_1", "testing", actor="kernel")
        with self.assertRaises(lifecycle.LifecycleError):
            self.l.set_state("operation", "tsk_1", "production", actor="kernel", dossier="d")

    def test_a_proposed_row_may_not_skip_testing(self):
        with self.assertRaises(lifecycle.LifecycleError):
            self.l.set_state("operation", "tsk_1", "production", actor="chair", dossier="d", probed=True)

    def test_retired_is_terminal_for_autonomy(self):
        self.l.declare("operation", "tsk_1", actor="chair")
        self.l.set_state("operation", "tsk_1", "testing", actor="chair")
        self.l.set_state("operation", "tsk_1", "production", actor="chair", dossier="d", probed=True)
        self.l.set_state("operation", "tsk_1", "retired", actor="chair")
        with self.assertRaises(lifecycle.LifecycleError):
            self.l.set_state("operation", "tsk_1", "production", actor="chair", dossier="d", probed=True)

    def test_a_retired_row_may_be_revived_into_testing_not_production(self):
        self.l.declare("operation", "tsk_1", actor="chair")
        self.l.set_state("operation", "tsk_1", "testing", actor="chair")
        self.l.set_state("operation", "tsk_1", "retired", actor="chair")
        self.l.set_state("operation", "tsk_1", "testing", actor="chair")
        self.assertEqual(self.l.state_of("operation", "tsk_1"), "testing")

    def test_production_may_be_demoted_to_testing_on_a_regression(self):
        self.l.declare("operation", "tsk_1", actor="chair")
        self.l.set_state("operation", "tsk_1", "testing", actor="chair")
        self.l.set_state("operation", "tsk_1", "production", actor="chair", dossier="d", probed=True)
        self.l.set_state("operation", "tsk_1", "testing", actor="chair")
        self.assertEqual(self.l.state_of("operation", "tsk_1"), "testing")

    def test_the_three_kinds_are_independent(self):
        for kind in vocab.AUTOMATION_KINDS:
            self.l.declare(kind, "r1", actor="chair")
        self.l.set_state("operation", "r1", "testing", actor="chair")
        self.assertEqual(self.l.state_of("operation", "r1"), "testing")
        self.assertEqual(self.l.state_of("wake", "r1"), "proposed")
        self.assertEqual(self.l.state_of("adopted", "r1"), "proposed")

    def test_an_unknown_kind_or_state_is_refused(self):
        with self.assertRaises(ValueError):
            self.l.set_state("nonsense", "r1", "testing", actor="chair")
        self.l.declare("operation", "tsk_1", actor="chair")
        with self.assertRaises(ValueError):
            self.l.set_state("operation", "tsk_1", "sideways", actor="chair")

    def test_a_change_records_who_and_when(self):
        self.l.declare("operation", "tsk_1", actor="chair")
        self.l.set_state("operation", "tsk_1", "testing", actor="emp:emp_9",
                         note="first firing clean")
        row = self.l.row("operation", "tsk_1")
        self.assertEqual(row["changed_by"], "emp:emp_9")
        self.assertIn("first firing clean", row["note"])
        self.assertTrue(row["since"])


class BackfillCase(unittest.TestCase):
    """R7: every automation that already existed enters testing, not production."""

    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(_PREREQ)
        self.conn.executescript("""
        INSERT INTO schedules VALUES ('sch_a','recurring','0 7 * * *',1);
        INSERT INTO schedules VALUES ('sch_b','wake','*/15 * * * *',1);
        INSERT INTO adopted_automations VALUES ('u1','systemd-user','holon-tick.timer','heartbeat',
                                                'active','2026-11-21T00:00:00Z','chair','2026-11-15T00:00:00Z');
        """)
        _apply_lifecycle_migrations(self.conn)

    def tearDown(self):
        self.conn.close()

    def test_every_existing_automation_lands_in_testing(self):
        rows = {r["kind"]: r["state"] for r in self.conn.execute(
            "SELECT kind, state FROM automation_lifecycle")}
        self.assertEqual(rows["operation"], "testing")
        self.assertEqual(rows["wake"], "testing")
        self.assertEqual(rows["adopted"], "testing")

    def test_every_source_row_gets_a_lifecycle_row(self):
        """The COUNT, not one example of each kind.

        MEASURED LIVE 2026-11-24: the estate held 141 schedules (62 recurring, 79 wake) and 37
        adopted units, and `automation_lifecycle` held exactly 62 operation rows, 79 wake rows and
        37 adopted rows -- full coverage. But the case above asserts one row per kind, and a
        per-item check cannot detect a MISSING item: a backfill that skipped every schedule whose
        id began with `sch_01M5` would still pass it.

        Clause 4 is "the lifecycle applied to ALL operations, wake schedules and adopted units",
        so the claim needs a total. A schedule with no row is an automation outside the lifecycle
        entirely: no dossier, no probe, no state, and nothing that says so.
        """
        self.conn.executescript("""
        INSERT INTO schedules VALUES ('sch_c','recurring','0 9 * * *',1);
        INSERT INTO schedules VALUES ('sch_d','wake','*/5 * * * *',1);
        INSERT INTO adopted_automations VALUES ('u2','systemd-user','a.timer','x',
                                                'active','2026-11-21T00:00:00Z','chair',
                                                '2026-11-15T00:00:00Z');
        INSERT INTO adopted_automations VALUES ('u3','systemd-user','b.timer','y',
                                                'active','2026-11-21T00:00:00Z','chair',
                                                '2026-11-15T00:00:00Z');
        """)
        mig = _MIG_DIR / "0038_automation_lifecycle.sql"
        self.conn.executescript(mig.read_text())

        schedules = self.conn.execute("SELECT count(*) FROM schedules").fetchone()[0]
        adopted = self.conn.execute("SELECT count(*) FROM adopted_automations").fetchone()[0]
        rows = self.conn.execute("SELECT count(*) FROM automation_lifecycle").fetchone()[0]
        self.assertEqual(rows, schedules + adopted,
                         f"every schedule and adopted unit must have a lifecycle row: "
                         f"{schedules} schedules + {adopted} adopted, got {rows} rows")

    def test_nothing_lands_in_production(self):
        n = self.conn.execute(
            "SELECT count(*) FROM automation_lifecycle WHERE state='production'").fetchone()[0]
        self.assertEqual(n, 0, "no automation has been reviewed, so none is trusted")

    def test_the_backfill_is_idempotent(self):
        """Re-run the BACKFILL, which is what this case is about.

        Deliberately 0038 alone. Re-applying every lifecycle migration would re-run
        `0039_lifecycle_probed.sql`'s `ALTER TABLE ... ADD COLUMN`, and SQLite has no
        `ADD COLUMN IF NOT EXISTS` -- so the second application raises `duplicate column name`.
        That is a property of a one-shot DDL script, not of the backfill this asserts on, and
        folding the two together would make the case fail for a reason unrelated to its subject.
        """
        before = self.conn.execute("SELECT count(*) FROM automation_lifecycle").fetchone()[0]
        mig = _MIG_DIR / "0038_automation_lifecycle.sql"
        self.conn.executescript(mig.read_text())
        after = self.conn.execute("SELECT count(*) FROM automation_lifecycle").fetchone()[0]
        self.assertEqual(before, after, "a re-run must not duplicate or re-stamp the backfill")


class LifecycleVocabCase(unittest.TestCase):
    def test_the_states_and_kinds_are_declared_in_one_place(self):
        self.assertEqual(set(vocab.AUTOMATION_STATES),
                         {"proposed", "testing", "production", "retired",
                          "draining", "tombstoned", "purged", "quarantined"})
        self.assertEqual(set(vocab.AUTOMATION_KINDS), {"operation", "wake", "adopted"})
        self.assertEqual(vocab.LIFECYCLE_FLIP, ("testing", "production"))

class ActorDefaultCase(unittest.TestCase):
    """A default actor of CHAIR is a default GRANT of autonomy.

    Fourth-ranked finding of the implementation round (Hydrogen, 2026-11-21):
    `Lifecycle.set_state(..., actor: str = CHAIR)` meant any caller that omitted `actor` -- a
    future CLI command, a repair path, a test -- could move `testing -> production` with no Chair
    behind it. R4 says only the Chair grants autonomy, and a default is not an authorization: it is
    the absence of one, spelled so that it reads as one.
    """

    def setUp(self):
        self.conn = db()

    def tearDown(self):
        self.conn.close()

    def test_the_signature_does_not_default_to_the_chair(self):
        import inspect
        sig = inspect.signature(lifecycle.Lifecycle.set_state)
        self.assertIs(sig.parameters["actor"].default, inspect.Parameter.empty,
                      "a caller must say who is acting; defaulting to the Chair is a default grant")

    def test_a_caller_that_omits_the_actor_is_refused(self):
        l = lifecycle.Lifecycle(self.conn)
        l.declare("operation", "t1", actor="chair")
        l.set_state("operation", "t1", "testing", actor="chair")
        with self.assertRaises(TypeError):
            l.set_state("operation", "t1", "production")  # no actor at all

    def test_the_chair_still_flips_when_named(self):
        l = lifecycle.Lifecycle(self.conn)
        l.declare("operation", "t1", actor="chair")
        l.set_state("operation", "t1", "testing", actor="chair")
        # probed=True: this case is about WHO may flip, not what evidence the flip rests on. The
        # evidence rule is migration 0039's and has its own case; marking this row proved keeps the
        # case measuring the actor check it was written to measure.
        self.assertEqual(
            l.set_state("operation", "t1", "production", actor="chair", dossier="dossier:t1",
                        probed=True), "production")

    def test_declare_does_not_default_to_the_chair_either(self):
        import inspect
        sig = inspect.signature(lifecycle.Lifecycle.declare)
        self.assertIs(sig.parameters["actor"].default, inspect.Parameter.empty,
                      "declaring an automation is also an act with an actor")


class IdentitySeamCase(unittest.TestCase):
    """One automation, three identity spaces — now joined.

    Fifth-ranked finding of the implementation round (Hydrogen, 2026-11-21), not adopted at the
    time: `automation_lifecycle` keys an operation by its SCHEDULE id (`sch_…`), the breaker and the
    dossier key it by its TEMPLATE task id (`template:tsk_…`), and adopted units by neither. So
    `holon lifecycle dossier sch_…` fell through `_subject_parts` to the `else` branch and queried
    `t.parent_id = ''` — a dossier reporting zero runs for a live operation, which reads as "this
    automation has never done anything" rather than as "I asked with the wrong id".

    R7 requires the lifecycle across all three classes, so the three spaces have to be resolvable
    into one another rather than merely coexisting.
    """

    def setUp(self):
        self.conn = db()
        self.conn.executescript(
            "ALTER TABLE schedules ADD COLUMN template_id TEXT;"
            "ALTER TABLE schedules ADD COLUMN event TEXT;")
        self.conn.executescript(
            "INSERT INTO schedules (id,kind,cron,template_id,enabled) "
            "VALUES ('sch_1','recurring','0 7 * * *','tsk_tpl',1),"
            "       ('sch_2','wake','*/15 * * * *',NULL,1);"
            "INSERT INTO adopted_automations (id,backend,unit,purpose,last_seen,last_seen_at,adopted_by,adopted_at) "
            "VALUES ('auto_1','systemd-user','holon-tick.timer','heartbeat','active','2026-11-21T00:00:00Z','chair','2026-11-01T00:00:00Z');")

    def tearDown(self):
        self.conn.close()

    def test_an_operation_resolves_to_its_template_subject(self):
        from holon.execution import lifecycle as lc
        self.assertEqual(lc.subject_key_for(self.conn, "operation", "sch_1"), "template:tsk_tpl",
                         "the lifecycle's schedule id and the breaker's template id are one thing")

    def test_a_wake_schedule_resolves_to_its_schedule_subject(self):
        from holon.execution import lifecycle as lc
        self.assertEqual(lc.subject_key_for(self.conn, "wake", "sch_2"), "schedule:sch_2")

    def test_an_adopted_unit_resolves_to_its_unit_subject(self):
        from holon.execution import lifecycle as lc
        self.assertEqual(lc.subject_key_for(self.conn, "adopted", "auto_1"),
                         "adopted:holon-tick.timer",
                         "an adopted unit is the kernel watching someone else's timer")

    def test_an_unknown_kind_is_refused(self):
        from holon.execution import lifecycle as lc
        with self.assertRaises(ValueError):
            lc.subject_key_for(self.conn, "nonsense", "x")

    def test_every_lifecycle_kind_resolves(self):
        from holon.execution import lifecycle as lc
        from holon.core import vocab
        for kind in vocab.AUTOMATION_KINDS:
            with self.subTest(kind=kind):
                ref = {"operation": "sch_1", "wake": "sch_2", "adopted": "auto_1"}[kind]
                self.assertTrue(lc.subject_key_for(self.conn, kind, ref))

    def test_the_resolver_output_is_a_valid_breaker_subject(self):
        from holon.execution import lifecycle as lc, breaker
        for kind, ref in (("operation", "sch_1"), ("wake", "sch_2"), ("adopted", "auto_1")):
            key = lc.subject_key_for(self.conn, kind, ref)
            with self.subTest(kind=kind):
                # must be constructible through the breaker's own validator, not a lookalike string
                self.assertEqual(breaker.subject_key(*key.split(":", 1)), key)


class DossierBeforeAutonomyCase(unittest.TestCase):
    """The flip to production needs the evidence R5 exists to produce.

    `set_state` takes a `dossier` argument and `set_dossier` documents the rule in its own docstring
    -- "a Chair flipping to production with no dossier attached is a decision taken without the
    evidence R5 exists to produce" -- and nothing enforced it. R4 gives the Chair the flip; R5 gives
    the dossier. This is the join between them, and it was prose.

    The rule is narrow on purpose: it gates `testing -> production` only. A row may still be
    `retired`, returned to `testing`, or declared without a dossier, because none of those grant
    autonomy and a rule that blocked them would be an obstacle rather than a guard.
    """

    def setUp(self):
        self.conn = db()
        self.lc = lifecycle.Lifecycle(self.conn)

    def tearDown(self):
        self.conn.close()

    def _testing(self, ref="t1"):
        self.lc.declare("operation", ref, actor="chair")
        self.lc.set_state("operation", ref, "testing", actor="chair")

    def test_the_flip_is_refused_without_a_dossier(self):
        self._testing()
        with self.assertRaises(lifecycle.LifecycleError) as cm:
            self.lc.set_state("operation", "t1", "production", actor="chair")
        self.assertIn("dossier", str(cm.exception).lower(),
                      "the refusal must name what is missing, not just say no")

    def test_the_flip_succeeds_with_a_dossier(self):
        self._testing()
        state = self.lc.set_state("operation", "t1", "production", actor="chair",
                                  dossier="dossier:t1", probed=True)
        self.assertEqual(state, "production")

    def test_an_attached_dossier_counts(self):
        """The evidence may have arrived earlier via `set_dossier`; the flip must see it."""
        self._testing()
        self.lc.set_dossier("operation", "t1", "dossier:t1", probed=True)
        self.assertEqual(
            self.lc.set_state("operation", "t1", "production", actor="chair", dossier="dossier:t1",
                          probed=True), "production")

    def test_a_dossier_attached_in_the_same_call_counts(self):
        self._testing()
        self.assertEqual(
            self.lc.set_state("operation", "t1", "production", actor="chair", dossier="dossier:x",
                              probed=True),
            "production")

    def test_returning_to_testing_needs_no_dossier(self):
        """A demotion is not a grant, and requiring evidence for it would be an obstacle."""
        self._testing()
        self.lc.set_state("operation", "t1", "production", actor="chair", dossier="dossier:t1",
                          probed=True)
        self.assertEqual(self.lc.set_state("operation", "t1", "testing", actor="chair"), "testing")

    def test_retiring_needs_no_dossier(self):
        self._testing()
        self.assertEqual(
            self.lc.set_state("operation", "t1", "retired", actor="chair", note="done"),
            "retired")

    def test_a_non_chair_is_still_refused_even_with_a_dossier(self):
        """The two rules are independent: the evidence does not buy the authority."""
        self._testing()
        with self.assertRaises(lifecycle.LifecycleError):
            self.lc.set_state("operation", "t1", "production", actor="kernel",
                              dossier="dossier:t1")

    def test_a_blank_dossier_does_not_count(self):
        """An empty string is not evidence; treating it as such would be a rubber stamp."""
        self._testing()
        with self.assertRaises(lifecycle.LifecycleError):
            self.lc.set_state("operation", "t1", "production", actor="chair", dossier="")


class EveryLifecycleMigrationIsAppliedCase(unittest.TestCase):
    """A fixture that names migrations by hand is a fixture a new migration can miss.

    MEASURED: when 0039 added `probed`, this suite failed with `sqlite3.OperationalError: no such
    column: probed` -- not because the rule was wrong, but because the fixture built the table from
    two named files and the third was invisible. That is the round-50 rule in a new place: a check
    that validates each item it knows about cannot detect an item it does not.
    """

    def test_the_fixture_applies_every_lifecycle_migration(self):
        mig = Path(__file__).resolve().parents[1] / "holon" / "migrations" / "work"
        found = _lifecycle_migrations(mig)
        self.assertIn("0038_automation_lifecycle.sql", found)
        self.assertIn("0039_lifecycle_probed.sql", found,
                      "the fixture must apply 0039, or `probed` is missing and the gate cannot read it")


class ABlankDossierDoesNotEraseCase(unittest.TestCase):
    """`dossier=""` must not wipe the pointer that says where the evidence is.

    FOUND BY THE ROUND-26 EXTERNAL REVIEW, confirmed against the tree. Round 16 made the flip
    require a dossier and checked `attached = (dossier or "").strip() or (row["dossier"] or
    "").strip()` -- correct as a *test* for presence. But the UPDATE below it writes
    `dossier=COALESCE(?, dossier)`, and SQLite's COALESCE returns the empty string, not NULL, so
    promoting with `dossier=""` passes the guard using the STORED path and then blanks the column.

    The result is an automation in `production` with no dossier, which is exactly what the rule
    exists to prevent -- reached by the command whose whole purpose is to attach the evidence.
    """

    def setUp(self):
        import sqlite3
        from pathlib import Path
        # from the FILE, not the cwd: a relative read returns nothing when the suite is run from
        # anywhere but the repo root
        mig = Path(__file__).resolve().parents[1] / "holon" / "migrations" / "work"
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(
            "CREATE TABLE schedules (id TEXT PRIMARY KEY, kind TEXT, cron TEXT, template_id TEXT,"
            "enabled INTEGER);"
            # The lifecycle's transitions now write hash-chained events, so every fixture that
            # drives set_state needs the events table -- otherwise the writer raises "no such
            # table" and the FAILURE is a fixture gap rather than a defect.
            "CREATE TABLE events (seq INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, "
            "entity TEXT NOT NULL, entity_id TEXT NOT NULL, from_status TEXT, to_status TEXT, "
            "actor TEXT NOT NULL, note TEXT, prev_hash TEXT, hash TEXT, trace_id TEXT);"
            "CREATE TABLE adopted_automations (id TEXT PRIMARY KEY, backend TEXT, unit TEXT, purpose"
            " TEXT, last_seen TEXT, last_seen_at TEXT, adopted_by TEXT, adopted_at TEXT);")
        # APPLY EVERY MIGRATION THAT TOUCHES THIS TABLE, not a hand-kept list. A list is a place
        # where a new migration is silently forgotten -- which is exactly what happened when 0039
        # added `probed`: the suite failed with "no such column: probed" instead of testing the new
        # rule, because the fixture built the table from two named files and the third was invisible.
        # The guard below (test_every_lifecycle_migration_is_applied) keeps this honest.
        applied_here = _lifecycle_migrations(mig)
        for f in applied_here:
            self.conn.executescript((mig / f).read_text())
        self.lc = lifecycle.Lifecycle(self.conn)
        self.lc.declare("operation", "sch_1", actor="chair")
        self.lc.set_state("operation", "sch_1", "testing", actor="chair")
        # probed=True: this case tests DOSSIER MECHANICS -- which pointer survives a blank argument,
        # and whether a real one replaces it. It is not testing the evidence rule, and migration 0039
        # added one: a flip now needs a dossier whose twice-run regression probe RAN. Marking this
        # fixture's dossier proved keeps the case measuring what it was written to measure. The new
        # rule has its own case (test_a_flip_needs_a_proved_dossier_case), so nothing is lost.
        self.lc.set_dossier("operation", "sch_1", "/tmp/real-dossier.json", probed=True)

    def tearDown(self):
        self.conn.close()

    def test_promoting_with_a_blank_dossier_keeps_the_stored_one(self):
        self.lc.set_state("operation", "sch_1", "production", actor="chair", dossier="")
        self.assertEqual(self.lc.row("operation", "sch_1")["dossier"], "/tmp/real-dossier.json",
                         "a blank argument is not an instruction to erase the pointer")

    def test_a_real_dossier_replaces_the_old_one(self):
        self.lc.set_state("operation", "sch_1", "production", actor="chair", dossier="/tmp/new.json")
        self.assertEqual(self.lc.row("operation", "sch_1")["dossier"], "/tmp/new.json")

    def test_a_flip_needs_a_proved_dossier_case(self):
        """Migration 0039's rule, at this layer: a dossier that measured history but never PROVED
        the automation still works does not carry a grant of autonomy.

        Objective 2 names both load-bearing parts -- what it actually wrote, AND a twice-run
        regression probe. Before this, any attached dossier carried the flip, including every one the
        heartbeat's sweep builds, which cannot probe and says so.
        """
        lc = lifecycle.Lifecycle(self.conn)
        lc.declare("operation", "sch_3", actor="chair")
        lc.set_state("operation", "sch_3", "testing", actor="chair")
        lc.set_dossier("operation", "sch_3", "/tmp/measured-but-unproved.json", probed=False)
        with self.assertRaises(lifecycle.LifecycleError) as cm:
            lc.set_state("operation", "sch_3", "production", actor="chair")
        self.assertIn("probe", str(cm.exception).lower(),
                      "the refusal must name the missing proof, not just say no")
        # And the proved form carries it, so the rule is not an obstacle.
        lc.set_dossier("operation", "sch_3", "/tmp/proved.json", probed=True)
        self.assertEqual(lc.set_state("operation", "sch_3", "production", actor="chair"),
                         "production")

    def test_the_flip_still_refuses_with_no_dossier_at_all(self):
        """The round-16 rule is untouched: a row with none and none supplied is still refused."""
        lc = lifecycle.Lifecycle(self.conn)
        lc.declare("operation", "sch_2", actor="chair")
        lc.set_state("operation", "sch_2", "testing", actor="chair")
        with self.assertRaises(lifecycle.LifecycleError):
            lc.set_state("operation", "sch_2", "production", actor="chair", dossier="")


class AnUnknownAdoptedIdRaisesCase(unittest.TestCase):
    """An adopted id with no row must raise, exactly as a missing operation id does.

    FINDING (b) OF THE ROUND-26 EXTERNAL REVIEW, confirmed against the live estate. `subject_key_for`
    raises for an operation whose schedule has no template, and for a kind that is not an automation
    kind -- but for `adopted` it falls back to the id it was handed:

        return breaker.subject_key("adopted", (row["unit"] if row else ref))

    So `subject_key_for(conn, 'adopted', 'auto_nope')` returns `adopted:auto_nope`, a subject key
    naming an automation that does not exist. Every consumer -- the dossier's measured writes, the
    breaker's gate, the window reading -- then describes nothing and reports it as a live automation.

    The rule is the one the operation path already follows: an id that resolves to no row is an
    error, not a name. `adopted:<unit>` is still the identity for a REAL row; what changes is that a
    wrong id stops looking like a right one.
    """

    def _conn(self):
        import sqlite3
        from pathlib import Path
        c = sqlite3.connect(":memory:")
        c.row_factory = sqlite3.Row
        c.executescript(
            "CREATE TABLE schedules (id TEXT PRIMARY KEY, kind TEXT, cron TEXT, template_id TEXT,"
            "enabled INTEGER);"
            "CREATE TABLE adopted_automations (id TEXT PRIMARY KEY, backend TEXT, unit TEXT, "
            "purpose TEXT, last_seen TEXT, last_seen_at TEXT, adopted_by TEXT, adopted_at TEXT);")
        return c

    def test_a_missing_adopted_row_raises(self):
        from holon.execution import lifecycle
        with self.assertRaises(ValueError) as cm:
            lifecycle.subject_key_for(self._conn(), "adopted", "auto_nope")
        self.assertIn("auto_nope", str(cm.exception),
                      "the error names the id, so the caller can see what it got wrong")

    def test_a_real_adopted_row_still_keys_by_its_unit(self):
        """The identity is the unit, not the row id -- the thing that does not change when the
        kernel re-adopts the same unit."""
        from holon.core.db import now
        from holon.execution import lifecycle
        c = self._conn()
        c.execute("INSERT INTO adopted_automations (id,backend,unit,purpose,last_seen,last_seen_at,"
                  "adopted_by,adopted_at) VALUES ('auto_1','systemd-user','x.timer','p','active',?,"
                  "'chair',?)", (now(), now()))
        self.assertEqual(lifecycle.subject_key_for(c, "adopted", "auto_1"), "adopted:x.timer")

    def test_a_missing_operation_still_raises(self):
        """Unchanged: the operation path was already right, and the two must agree."""
        from holon.execution import lifecycle
        with self.assertRaises(ValueError):
            lifecycle.subject_key_for(self._conn(), "operation", "sch_nope")

    def test_an_unknown_kind_still_raises(self):
        from holon.execution import lifecycle
        with self.assertRaises(ValueError):
            lifecycle.subject_key_for(self._conn(), "nonsense", "x")


class AnUnknownWakeIdRaisesCase(unittest.TestCase):
    """`wake` fabricates `schedule:<ref>` for an id nothing holds. Round 30 fixed `adopted` and
    walked straight past this branch, one `if` above it.

    FOUND BY THE ROUND-32 REVIEW as Shape #7, confirmed. The wake branch reads:

        if kind == "wake":
            return breaker.subject_key("schedule", ref)

    with no lookup at all, so `subject_key_for(conn, "wake", "sch_nope")` returns `schedule:sch_nope`
    -- a subject key naming a schedule that does not exist. Same defect round 30 fixed for `adopted`,
    in the branch directly above the fix.

    The rule is now uniform across all three kinds: an id that resolves to no row is an error, not a
    name. A wake is a schedule, so the check is a schedules lookup.
    """

    def _conn(self):
        import sqlite3
        c = sqlite3.connect(":memory:")
        c.row_factory = sqlite3.Row
        c.executescript(
            "CREATE TABLE schedules (id TEXT PRIMARY KEY, kind TEXT, cron TEXT, template_id TEXT,"
            " enabled INTEGER);"
            "CREATE TABLE adopted_automations (id TEXT PRIMARY KEY, backend TEXT, unit TEXT,"
            " purpose TEXT, last_seen TEXT, last_seen_at TEXT, adopted_by TEXT, adopted_at TEXT);")
        return c

    def test_a_missing_wake_row_raises(self):
        from holon.execution import lifecycle
        with self.assertRaises(ValueError) as cm:
            lifecycle.subject_key_for(self._conn(), "wake", "sch_nope")
        self.assertIn("sch_nope", str(cm.exception))

    def test_a_real_wake_row_still_keys_by_its_schedule_id(self):
        from holon.execution import lifecycle
        c = self._conn()
        c.execute("INSERT INTO schedules (id,kind,cron,enabled) VALUES ('sch_1','wake','*/15 * * * *',1)")
        self.assertEqual(lifecycle.subject_key_for(c, "wake", "sch_1"), "schedule:sch_1")


class TheLifecycleSurfaceShowsWhatMayBeFlippedCase(unittest.TestCase):
    """A proved automation the Chair cannot see is a flip that does not happen.

    MEASURED LIVE 2026-11-23: `holon lifecycle list` printed state, kind, ref, since and by -- and
    nothing else. All 125 rows read `testing`, which is true and useless: the flip gate refuses a
    dossier whose twice-run probe never ran, and round 90 gave the sweep a producer, so 35 automations
    were proved and 90 were not, with no surface distinguishing them. The same shape as a gate whose
    producer nothing calls, one surface over.

    And the coverage gap: 79 wake schedules existed, 26 were declared, so objective 4's "the lifecycle
    applied to all wake schedules" was unmet for 53 of them -- all enabled, all already firing.
    """

    def test_the_list_marks_a_proved_testing_row(self):
        from holon import cli
        import inspect
        src = inspect.getsource(cli.cmd_lifecycle_list)
        self.assertIn("probed", src, "the list must read the column that decides a flip")
        self.assertIn("may be flipped", src,
                      "and say which rows the Chair can act on")

    def test_the_list_does_not_flip_anything(self):
        """The surface reports readiness; it must not perform the flip. The flip is `lifecycle set`
        and it stays the Chair's."""
        from holon import cli
        import inspect
        src = inspect.getsource(cli.cmd_lifecycle_list)
        self.assertNotIn("set_state", src)

    def test_the_doctor_reports_readiness_where_the_chair_looks(self):
        """The check that reaches the Chair without anyone running a command must carry the count.

        Read from the MODULE, not from `doctor.run`: the coverage line lives in its own helper, and
        asserting against `run`'s source failed while the feature was working -- a guard that tests
        the wrong scope is worse than none, because it reports a defect that is not there.
        """
        from holon.integrity import doctor
        import inspect
        src = inspect.getsource(doctor)
        self.assertIn("PROVED dossier", src)
        self.assertIn("may be flipped", src)


class TheCoverageLineGivesAdviceForTheProblemItHasCase(unittest.TestCase):
    """A remedy belongs to the clause that raised it, not to every clause in the line.

    MEASURED LIVE 2026-11-23: all 178 automations were declared and 0 were undeclared, yet the
    readiness clause still ended with "declare them (`holon lifecycle adopt` reports, then
    --apply --then-testing writes) before enabling the flags" -- advice for a problem that no longer
    existed, bolted onto a sentence about how many dossiers are proved. A reader would conclude 178
    rows need declaring.

    The same shape as every wrong-cause defect in this ledger: a message that names a remedy for a
    condition the line does not describe.
    """

    def test_the_declare_advice_is_conditional_on_something_being_undeclared(self):
        from holon.integrity import doctor
        import inspect
        src = inspect.getsource(doctor)
        self.assertIn("if any(undeclared.values()) else", src,
                      "the declare advice must ride the undeclared clause only")
        self.assertNotIn('+ ". The lifecycle governs code, not this instance -- declare them "',
                         src, "and must not be appended unconditionally")

    def test_the_readiness_clause_never_tells_the_chair_to_declare(self):
        """The readiness line is about proved dossiers. It must not carry a remedy for a coverage
        gap, because on a fully-declared estate that remedy is noise on a correct sentence."""
        from holon.integrity import doctor
        import inspect
        src = inspect.getsource(doctor)
        i = src.index("PROVED dossier")
        clause = src[i:i + 400]
        self.assertNotIn("declare them", clause,
                         "the readiness clause must not carry the undeclared remedy")


class EveryTransitionIsInTheAuditChainCase(unittest.TestCase):
    """The grant of autonomy must leave a trace that a later transition cannot overwrite.

    MEASURED LIVE 2026-11-24: this module wrote no event at all. `SELECT count(*) FROM events
    WHERE entity='lifecycle'` returned 0 while `automation_lifecycle` held 187 rows, 61 of them
    carrying `changed_by='chair'`. The row is MUTABLE -- a later `set_state` overwrites `state`,
    `since` and `changed_by` in place -- so the only record that an automation was granted
    autonomy, by whom and when, was the one the next transition destroyed.

    Every other consequential transition in this system goes through `log_event`: work statuses,
    authority, employees, schedules. The one that grants autonomy was the exception, and it is the
    first thing an auditor would ask about.
    """

    def setUp(self):
        self.conn = db()
        self.l = lifecycle.Lifecycle(self.conn)

    def tearDown(self):
        self.conn.close()

    def _events(self, ref):
        return list(self.conn.execute(
            "SELECT from_status, to_status, actor, note FROM events "
            "WHERE entity='lifecycle' AND entity_id=? ORDER BY seq", (f"operation:{ref}",)))

    def test_a_transition_is_recorded_with_its_actor(self):
        self.l.declare("operation", "tsk_a", actor="chair")
        self.l.set_state("operation", "tsk_a", "testing", actor="chair")
        ev = self._events("tsk_a")
        self.assertTrue(ev, "a transition must reach the audit chain")
        self.assertEqual(("proposed", "testing"), (ev[-1][0], ev[-1][1]))
        self.assertEqual("chair", ev[-1][2], "the event must name who moved it")

    def test_the_flip_is_recorded_and_survives_a_later_transition(self):
        """The whole point: the grant outlives the row it was written to."""
        self.l.declare("operation", "tsk_b", actor="chair")
        self.l.set_state("operation", "tsk_b", "testing", actor="chair")
        self.l.set_state("operation", "tsk_b", "production", actor="chair", dossier="d", probed=True)
        # a later transition overwrites the row in place
        self.l.set_state("operation", "tsk_b", "retired", actor="chair")
        self.assertEqual("retired", self.l.state_of("operation", "tsk_b"))
        flips = [e for e in self._events("tsk_b")
                 if (e[0], e[1]) == ("testing", "production")]
        self.assertEqual(1, len(flips),
                         f"the grant must still be readable after the row moved on: {self._events('tsk_b')}")
        self.assertEqual("chair", flips[0][2])

    def test_a_refused_transition_records_nothing(self):
        """A refusal is not a transition, and must not appear as one."""
        self.l.declare("operation", "tsk_c", actor="chair")
        self.l.set_state("operation", "tsk_c", "testing", actor="chair")
        with self.assertRaises(lifecycle.LifecycleError):
            self.l.set_state("operation", "tsk_c", "production", actor="emp:emp_1", dossier="d")
        self.assertEqual([], [e for e in self._events("tsk_c")
                              if e[1] == "production"],
                         "a refused flip must not leave a production event behind")



class AnOrphanIsRetiredNotErasedCase(unittest.TestCase):
    """`lifecycle adopt --prune-orphans` erased the row, and erasing it erased the audit.

    MEASURED 2026-12-02: `holon/cli.py` ran `DELETE FROM automation_lifecycle WHERE ref NOT IN
    (...)` -- the last command in the kernel writing a store by hand. The row is AUDIT HISTORY:
    `set_state` hash-chains an event for every transition, so retiring keeps the actor, the time
    and the reason, while a DELETE destroys all three (law 7). The write now lives in
    `Lifecycle.purge_orphan`, which retires through `set_state` and reports what `set_state`
    refuses, and this is the test that says why.

    The row count does not fall: that is the measurement, not a style preference. A lifecycle row
    with no subject is a record of a decision somebody took; the right response is to mark it
    retired so the audit chain explains it.
    """

    def setUp(self):
        self.conn = db()
        self.l = lifecycle.Lifecycle(self.conn)

    def tearDown(self):
        self.conn.close()

    def _rows(self):
        return list(self.conn.execute(
            "SELECT kind, ref, state FROM automation_lifecycle ORDER BY kind, ref"))

    def _events(self, ref):
        return list(self.conn.execute(
            "SELECT from_status, to_status, actor FROM events "
            "WHERE entity='lifecycle' AND entity_id=? ORDER BY seq", (f"operation:{ref}",)))

    def test_an_orphan_row_is_retired_not_erased(self):
        self.l.declare("operation", "tsk_orphan", actor="chair")
        self.l.set_state("operation", "tsk_orphan", "testing", actor="chair")
        # the subject is gone; the command has nothing to attach the row to
        pruned, refused = self.l.purge_orphan([("operation", "tsk_orphan")], actor="chair")
        self.assertEqual(1, pruned, "the orphan must be retired")
        self.assertEqual([], refused, "a proposed row can be retired, so nothing is refused")
        self.assertEqual("retired", self.l.state_of("operation", "tsk_orphan"),
                         "the row must survive as retired, not vanish")
        self.assertEqual(1, len(self._rows()), "the row count must not fall: this is audit history")

    def test_a_production_orphan_is_retired_rather_than_left_autonomous(self):
        """A production row with no subject is an autonomy nobody is running: retire it, keep it."""
        self.l.declare("operation", "tsk_prod", actor="chair")
        self.l.set_state("operation", "tsk_prod", "testing", actor="chair")
        self.l.set_state("operation", "tsk_prod", "production", actor="chair", dossier="d", probed=True)
        pruned, refused = self.l.purge_orphan([("operation", "tsk_prod")], actor="chair")
        self.assertEqual(1, pruned)
        self.assertEqual([], refused, "production -> retired is a legal transition, so it is not refused")
        self.assertEqual("retired", self.l.state_of("operation", "tsk_prod"))
        self.assertEqual("chair", self._events("tsk_prod")[-1][2],
                         "the final event names the actor who took the autonomy down")

    def test_a_row_that_cannot_be_retired_is_reported_not_erased(self):
        """`set_state` refuses a retired row; a command that cannot touch it must SAY so."""
        self.l.declare("operation", "tsk_term", actor="chair")
        self.l.set_state("operation", "tsk_term", "retired", actor="chair")
        pruned, refused = self.l.purge_orphan([("operation", "tsk_term")], actor="chair")
        self.assertEqual(0, pruned, "an already-retired row is not counted as pruned")
        self.assertEqual(1, len(refused), "and it is not silently dropped either")
        self.assertEqual("operation", refused[0]["kind"])
        self.assertEqual("tsk_term", refused[0]["ref"])
        self.assertIn("cannot retire:", refused[0]["error"],
                      "the refusal must name the rule it could not satisfy")
        self.assertEqual("retired", self.l.state_of("operation", "tsk_term"),
                         "the row is still there; the audit chain is intact")

    def test_an_unknown_kind_is_reported_rather_than_deleted(self):
        pruned, refused = self.l.purge_orphan([("not_a_kind", "tsk_x")], actor="chair")
        self.assertEqual(0, pruned)
        self.assertEqual(1, len(refused))
        self.assertIn("cannot retire:", refused[0]["error"])
        self.assertEqual([], self._rows(), "nothing was written, and nothing was erased")


if __name__ == "__main__":
    unittest.main()
