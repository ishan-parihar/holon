"""The Record Manifest: one object, two writers, disjoint fields, and a birth that surveils.

The specification is docs/design/2026-11-18-the-two-drives-in-tandem.md §4.2 (remediation #3),
and the sentence under test is the design's own: "adding a class is Branch E's move and it
*immediately* creates Branch I's census row, redundancy check and expiry condition."

Four properties, one class each:

1. **The fields are partitioned.** Branch E owns `carrier`, `owner`, `consumer`, `surface` and
   `fitness`; Branch I owns `expiry` and `supersedes`; `class` is the key. The partition is held
   as an assertion over `vocab`, so a field added to one side without the other noticing is red.
2. **Each path refuses the other's fields.** Not "ignores" -- refuses, by raising `CrossDrive`,
   and the refusal is asserted for every foreign field on both paths. A second test proves the
   structural half: the UPDATE's SET clause is built from the drive's own columns, so a foreign
   value cannot be written even if the guard were bypassed.
3. **The birth is transactional and it is the birth that surveils.** A declare that fails after
   the class row is inserted leaves no half-born class: the census row and the audit event are in
   the same `write_txn`. A test patches the event write to raise and asserts both rows are gone.
4. **Saying nothing fails lint; saying `none` does not.** The manifest pack fails a class with
   neither an expiry nor a fitness claim, exactly as `bind.config` fails a config key with no
   `docs/BYLAWS.md` row -- and `fitness: none` is a legal, explicit "no evidence yet".
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path
from unittest import mock

from holon.core import vocab
from holon.core.db import migration_files
from holon.execution import manifest
from holon.integrity import lint
from tests.helpers import KernelCase

REPO = Path(__file__).resolve().parents[1]


class TheFieldsArePartitionedBetweenTheTwoDrives(unittest.TestCase):
    """The coupling IS the partition. A field in two sets, or in none, is a hole in it."""

    def test_the_two_drives_partition_the_manifest_fields_exactly(self):
        birth = set(vocab.MANIFEST_BIRTH_FIELDS) - {"class"}
        integrity = set(vocab.MANIFEST_DRIVE_FIELDS[vocab.MANIFEST_INTEGRITY])
        evolution = set(vocab.MANIFEST_DRIVE_FIELDS[vocab.MANIFEST_EVOLUTION])
        every = birth | integrity | evolution | {"class"}
        self.assertEqual(set(vocab.MANIFEST_FIELDS), every,
                         "a manifest field no branch may write is a column nobody owns")
        self.assertEqual(set(), (birth & integrity) | (birth & evolution) | (integrity & evolution),
                         "a field two branches may write is the coupling the design forbids")

    def test_the_reverse_index_names_the_branch_that_owns_each_field(self):
        for drive, fields in vocab.MANIFEST_DRIVE_FIELDS.items():
            for name in fields:
                self.assertEqual(drive, vocab.MANIFEST_DRIVE_OF_FIELD[name],
                                 "the refusal's message must name the branch that owns the field")

    def test_the_census_states_are_the_ones_the_code_writes(self):
        self.assertEqual(vocab.MANIFEST_EXPIRY_OWED, vocab.MANIFEST_CENSUS[0])
        self.assertEqual(vocab.MANIFEST_SATISFIED, vocab.MANIFEST_CENSUS[1])


class TheTablesAreTheObject(KernelCase):
    """The store is the existing work database, and the schema is the eight fields."""

    def test_the_manifest_table_carries_exactly_the_manifest_fields(self):
        cols = {r[1] for r in self.k.wconn.execute("PRAGMA table_info(record_manifest)")}
        # `created_at`/`updated_at` are bookkeeping, not fields of the coupling: the vocabulary
        # names the eight a branch may write, and this asserts the table has exactly those and the
        # two stamps -- a column nobody owns, or a field with no column, is red.
        self.assertEqual(set(), set(vocab.MANIFEST_FIELDS) - cols,
                         "a manifest field with no column")
        self.assertEqual({"created_at", "updated_at"}, cols - set(vocab.MANIFEST_FIELDS),
                         "a column the vocabulary does not name")

    def test_the_surveillance_table_is_one_row_per_class(self):
        self.k.wconn.execute(
            "INSERT INTO record_manifest (class, carrier, owner, consumer, surface, created_at, "
            "updated_at) VALUES ('probe', 'a carrier', 'steward', 'a reader', 'a surface', 't', 't')")
        self.k.wconn.execute(
            "INSERT INTO manifest_surveillance (class, censused_at, census_state, redundancy_at) "
            "VALUES ('probe', 't', 'expiry_owed', 't')")
        n = self.k.wconn.execute("SELECT COUNT(*) FROM manifest_surveillance WHERE class='probe'").fetchone()[0]
        self.assertEqual(1, n)

    def test_the_census_check_lists_exactly_the_vocabulary(self):
        """The SQL CHECK and `vocab` are one enumeration. A migration is never edited (law 6), so
        a drift here is a NEW migration that changed the states and left the vocabulary behind."""
        sql = next(p.read_text() for p in migration_files("work") if p.name.endswith("record_manifest.sql"))
        found = re.search(r"census_state[^,]*?IN\s*\(([^)]*)\)", sql, flags=re.S)
        self.assertIsNotNone(found, "the census_state CHECK constraint is missing")
        self.assertEqual(set(vocab.MANIFEST_CENSUS), set(re.findall(r"'([^']*)'", found.group(1))))

    def test_the_manifest_tables_come_from_a_new_migration_file(self):
        names = [p.name for p in migration_files("work")]
        declared = [n for n in names if "record_manifest" in n]
        self.assertEqual(1, len(declared), f"one migration creates the manifest: {declared}")
        # 0032 was the last migration at HEAD, and a migration is added, never edited (law 6).
        self.assertGreater(int(declared[0][:4]), 32,
                           "the manifest migration must be the next free number, not a renumbering")

    def test_a_clean_manifest_reports_nothing(self):
        """The pack must not cry wolf on an instance that has declared no class yet."""
        found = lint.Findings()
        lint.pack_manifest(self.k, found)
        self.assertEqual([], list(found))


class ABirthIsBornSurveilled(KernelCase):
    """§4.2's sentence: the census row, the redundancy check and the expiry condition, at birth."""

    def _declare(self, cls="lint-pack", **kw):
        kw.setdefault("carrier", "holon/integrity/lint.py")
        kw.setdefault("owner", "steward")
        kw.setdefault("consumer", "holon lint")
        kw.setdefault("surface", "one pack")
        return manifest.declare(self.k, cls, **kw)

    def test_the_census_row_is_created_with_the_class(self):
        row = self._declare()
        surveillance = self.k.wconn.execute(
            "SELECT censused_at, census_state FROM manifest_surveillance WHERE class=?",
            (row["class"],)).fetchone()
        self.assertIsNotNone(surveillance, "a class with no census row is a class nobody watches")
        self.assertEqual(vocab.MANIFEST_EXPIRY_OWED, surveillance["census_state"],
                         "a newborn class is born OWED an expiry condition")
        self.assertEqual(row["created_at"], surveillance["censused_at"],
                         "the census and the class are one birth, not two events")

    def test_the_expiry_condition_is_opened_at_birth_and_not_written_by_evolution(self):
        row = self._declare()
        self.assertIsNone(row["expiry"], "Branch I sets expiry; the birth opens it")
        self.assertEqual(vocab.MANIFEST_EXPIRY_OWED, row["census_state"])
        self.assertIn(row, manifest.owed(self.k), "Branch I's queue is where a newborn class lands")

    def test_the_redundancy_check_runs_at_birth(self):
        first = self._declare("alpha")
        self.assertIsNone(first["redundancy_of"], "the first class collides with nothing")
        second = self._declare("beta", carrier=first["carrier"], consumer=first["consumer"])
        self.assertEqual("alpha", second["redundancy_of"],
                         "a second class on one carrier and one consumer records the candidate")
        self.assertEqual(1, len(manifest.redundancy(self.k)))
        self.assertEqual(["alpha", "beta"], manifest.redundancy(self.k)[0]["classes"])

    def test_a_birth_that_fails_after_the_class_row_leaves_no_half_born_class(self):
        """The transaction, measured rather than asserted: the event is the last statement of the
        birth, so a raise there must take the class row and the census row with it."""
        with mock.patch.object(manifest, "log_event", side_effect=RuntimeError("event write failed")):
            with self.assertRaises(RuntimeError):
                self._declare("doomed")
        self.assertIsNone(manifest.get(self.k, "doomed"),
                          "the class row survived a birth that failed")
        left = self.k.wconn.execute(
            "SELECT COUNT(*) FROM manifest_surveillance WHERE class='doomed'").fetchone()[0]
        self.assertEqual(0, left, "the census row survived a birth that failed: an unwatched class")

    def test_a_class_cannot_be_declared_twice(self):
        self._declare("alpha")
        with self.assertRaises(Exception):
            self._declare("alpha")

    def test_a_write_touches_only_the_manifests_own_tables(self):
        """Law 3: the manifest owns two tables in work.db and nothing else.

        tasks, outputs and runs belong to `work.py`; items belong to `memory.py`. A birth that
        wrote any of them would be a second writer, which is the law this asserts rather than a
        style preference -- so the test counts every table before and after a birth and an amend.
        """
        def counts(conn):
            names = [r[0] for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
            return {n: conn.execute(f"SELECT COUNT(*) FROM {n}").fetchone()[0] for n in names}

        before, mem_before = counts(self.k.wconn), counts(self.k.mconn)
        cls = self._declare("alpha")
        manifest.set_expiry(self.k, cls["class"], expiry="when its consumer is folded into another")
        after, mem_after = counts(self.k.wconn), counts(self.k.mconn)
        changed = {n for n in after if after[n] != before.get(n)}
        self.assertLessEqual(changed, {"record_manifest", "manifest_surveillance", "events"},
                             f"a birth wrote a table it does not own: {sorted(changed)}")
        self.assertEqual(mem_before, mem_after, "the manifest wrote the memory database")

    def test_the_event_is_audited(self):
        self._declare("alpha")
        row = self.k.wconn.execute(
            "SELECT entity, entity_id, note FROM events WHERE entity='manifest' AND entity_id='alpha' "
            "ORDER BY seq DESC LIMIT 1").fetchone()
        self.assertIsNotNone(row, "a class born with no audit event is a class nobody can trace")


class TheTwoPathsRefuseEachOthersFields(KernelCase):
    """The refusal IS the mechanism. Each test names a field and the branch that owns it."""

    def _class(self):
        manifest.declare(self.k, "alpha", carrier="a carrier", owner="steward", consumer="a reader",
                         surface="a surface", fitness="none")
        return "alpha"

    def test_evolution_cannot_write_expiry(self):
        self._class()
        with self.assertRaises(manifest.CrossDrive) as caught:
            manifest.set_fitness(self.k, "alpha", fitness="evidence", expiry="when it dies")
        self.assertIn("expiry", str(caught.exception))
        self.assertIn(vocab.MANIFEST_INTEGRITY, str(caught.exception))

    def test_evolution_cannot_write_supersedes(self):
        self._class()
        with self.assertRaises(manifest.CrossDrive):
            manifest.set_fitness(self.k, "alpha", fitness="evidence", supersedes="beta")

    def test_evolution_cannot_declare_a_class_with_an_expiry(self):
        with self.assertRaises(manifest.CrossDrive):
            manifest.declare(self.k, "alpha", carrier="c", owner="o", consumer="r", surface="s",
                             fitness="none", expiry="when it dies")

    def test_integrity_cannot_write_fitness(self):
        self._class()
        with self.assertRaises(manifest.CrossDrive) as caught:
            manifest.set_expiry(self.k, "alpha", expiry="when it dies", fitness="evidence")
        self.assertIn("fitness", str(caught.exception))
        self.assertIn(vocab.MANIFEST_EVOLUTION, str(caught.exception))

    def test_integrity_cannot_write_fitness_through_the_supersession_path(self):
        self._class()
        with self.assertRaises(manifest.CrossDrive) as caught:
            manifest.set_supersedes(self.k, "alpha", supersedes="beta", fitness="evidence")
        self.assertIn("fitness", str(caught.exception))

    def test_a_refused_write_changes_nothing(self):
        cls = self._class()
        before = manifest.get(self.k, cls)
        for call in (lambda: manifest.set_fitness(self.k, cls, fitness="e", expiry="x"),
                     lambda: manifest.set_expiry(self.k, cls, expiry="x", fitness="e"),
                     lambda: manifest.set_supersedes(self.k, cls, supersedes=None, fitness="e")):
            with self.assertRaises(manifest.CrossDrive):
                call()
        self.assertEqual(before, manifest.get(self.k, cls),
                         "a refused write left a mark on the row")

    def test_an_unknown_field_is_refused_by_name(self):
        self._class()
        with self.assertRaises(ValueError) as caught:
            manifest.set_expiry(self.k, "alpha", expiry="x", colour="blue")
        self.assertIn("colour", str(caught.exception))

    def test_the_set_clause_cannot_name_a_foreign_column(self):
        """The structural half: even a caller that gets past `_guard` cannot write a column the
        drive does not own, because `_amend` builds the SET list from the intersection."""
        cls = self._class()
        with self.assertRaises(ValueError):
            manifest._amend(self.k, vocab.MANIFEST_EVOLUTION, cls, {"expiry": "smuggled"})
        self.assertIsNone(manifest.get(self.k, cls)["expiry"],
                          "a foreign value reached the row through the UPDATE path")

    def test_integrity_cannot_write_a_birth_field(self):
        self._class()
        with self.assertRaises(manifest.CrossDrive):
            manifest.set_expiry(self.k, "alpha", expiry="x", carrier="another carrier")

    def test_the_birth_fields_are_written_once(self):
        """A birth field on a later path is not the OTHER branch's field -- it is this branch's own
        field after the one moment it may be written. The refusal is still a refusal, and the row
        is unchanged: a class's carrier changing is a new class with a `supersedes` link, because
        the census row belongs to the class that was surveilled."""
        cls = self._class()
        with self.assertRaises(ValueError):
            manifest.set_fitness(self.k, cls, fitness="e", carrier="another carrier")
        self.assertEqual("a carrier", manifest.get(self.k, cls)["carrier"])


class TheManifestSaysWhatItKeeps(KernelCase):
    """§4.2's lint rule, in `bind.config`'s shape."""

    def _declare(self, cls, **kw):
        kw.setdefault("carrier", "a carrier")
        kw.setdefault("owner", "steward")
        kw.setdefault("consumer", "a reader")
        kw.setdefault("surface", "a surface")
        return manifest.declare(self.k, cls, **kw)

    def _findings(self):
        found = lint.Findings()
        lint.pack_manifest(self.k, found)
        return list(found)

    def test_a_class_with_no_expiry_and_no_fitness_fails_lint(self):
        self._declare("blank")
        named = [x for x in self._findings() if x["where"] == "blank"]
        self.assertEqual(1, len(named), "a class with neither field must fail lint")
        self.assertEqual("error", named[0]["severity"], "the same severity as bind.config")
        self.assertEqual("manifest.undeclared", named[0]["rule"])

    def test_fitness_none_is_an_explicit_value_that_passes_lint(self):
        row = self._declare("honest", fitness=vocab.MANIFEST_FITNESS_NONE)
        self.assertEqual("none", row["fitness"], "`none` is a stored value, not an absence")
        self.assertEqual([], [x for x in self._findings() if x["where"] == "honest"],
                         "declared but unpopulated must be sayable, and saying it must pass")

    def test_an_expiry_alone_passes_lint(self):
        cls = self._declare("aged")["class"]
        manifest.set_expiry(self.k, cls, expiry="retire when its consumer is folded into another")
        self.assertEqual([], [x for x in self._findings() if x["where"] == "aged"])

    def test_a_blank_string_is_not_a_declaration(self):
        self._declare("whitespace", fitness="   ")
        self.assertEqual(1, len([x for x in self._findings() if x["where"] == "whitespace"]),
                         "a blank claim is an undeclared one")

    def test_the_pack_is_registered(self):
        self.assertIn("manifest", lint.PACKS, "the manifest pack is registered")

    def test_the_pack_runs_with_the_others(self):
        """`lint.run` walks PACKS by name, so a pack missing from the tuple is a rule that never
        runs. This asserts the wiring rather than the rule."""
        self._declare("blank")
        found = lint.run(self.k, ["manifest"])
        self.assertEqual(["manifest.undeclared"], [x["rule"] for x in found])

class TheManifestIsOperableFromTheCommandLine(unittest.TestCase):
    """A capability with no caller is the defect class this whole audit keeps finding.

    `declare` and `set_expiry` are Branch E's and Branch I's paths, and until this batch they were
    reachable only from a test. The manifest was therefore an object nothing could add a class to --
    the same shape as `review_by` (a field with a writer and no reader), one layer up.
    """

    def setUp(self):
        from tests.helpers import KernelCase

        self.case = KernelCase()
        self.case.setUp()
        self.k = self.case.k

    def tearDown(self):
        self.case.tearDown()

    def _run(self, *argv):
        # `main` resolves the instance from --home, and a test has no HOLON_HOME: pass the fixture's
        # own home rather than letting the process environment decide.
        from holon.cli import main

        return main(["--home", str(self.case.home.root), *argv])

    def test_a_class_declared_through_the_cli_is_born_surveilled(self):
        rc = self._run("manifest", "declare", "lint-pack", "--carrier", "holon/integrity/lint.py",
                       "--owner", "steward", "--consumer", "holon lint", "--surface",
                       "one pack in a twenty-pack rubric")
        self.assertEqual(rc, 0)
        rows = [r for r in self.k.wconn.execute("SELECT * FROM record_manifest")]
        self.assertEqual(len(rows), 1, "the command declared nothing")
        cls = rows[0][0]
        self.assertEqual(cls, "lint-pack")
        surv = self.k.wconn.execute(
            "SELECT census_state FROM manifest_surveillance WHERE class=?", (cls,)).fetchone()
        self.assertEqual(surv[0], "expiry_owed", "a class born without surveillance is accretion")

    def test_list_shows_what_is_kept_and_what_is_still_owed(self):
        from holon.execution import manifest

        from holon.core import vocab

        manifest.declare(self.k, "skill", carrier="holon/skills/", owner="steward",
                         consumer="the stage brief", surface="one skill file",
                         fitness=vocab.MANIFEST_FITNESS_NONE)
        rc = self._run("manifest", "list")
        self.assertEqual(rc, 0)

    def test_a_foreign_field_is_refused_rather_than_ignored(self):
        from holon.execution import manifest

        with self.assertRaises(manifest.CrossDrive):
            manifest.set_expiry(self.k, "nope", fitness="invented evidence")


class TheCensusIsReadableFromTheDoor(unittest.TestCase):
    """Audit finding 6: `manifest.census()` had no caller.

    A derived summary that nothing reads is a fixture, not a capability -- the same shape this
    programme kept finding. The census is the one number a reader wants first ("how many classes, in
    which state"), so it belongs in `manifest list` rather than in a module nobody calls.

    `census.brief()` in `holon/integrity/census.py` was the other one and is DELETED rather than
    surfaced: `holon census` already prints every row, and a second one-line rendering of the same
    query is two places to keep in step.
    """

    def setUp(self):
        from tests.helpers import KernelCase

        self.case = KernelCase()
        self.case.setUp()
        self.k = self.case.k
        self.k.auth.init_chair_key()

    def tearDown(self):
        self.case.tearDown()

    def _args(self, **kw):
        import types

        base = {"as_": None, "json": False, "home": None, "token": None, "mode": "rw",
                "help": False, "owed": False}
        base.update(kw)
        return types.SimpleNamespace(**base)

    def test_the_census_counts_every_class_in_its_state(self):
        from holon.execution import manifest

        manifest.declare(self.k, "design-record", carrier="docs/design", owner="steward",
                         consumer="a reader", surface="one record", fitness="none")
        c = manifest.census(self.k)
        self.assertEqual(c["classes"], 1)
        self.assertEqual(sum(v for k, v in c.items() if k != "classes"), 1,
                         "the per-state counts must add up to the class count")

    def test_manifest_list_prints_the_census(self):
        import io
        from contextlib import redirect_stdout

        from holon.cli import cmd_manifest_list
        from holon.execution import manifest

        manifest.declare(self.k, "design-record", carrier="docs/design", owner="steward",
                         consumer="a reader", surface="one record", fitness="none")
        buf = io.StringIO()
        with redirect_stdout(buf):
            cmd_manifest_list(self._args(), self.k)
        out = buf.getvalue()
        # the COUNT, not merely the word: a first cut asserted "census:" appears, which a mutation
        # printing `census: 0 classes` still satisfied
        self.assertIn("census: 1 class(es)", out, f"the count is wrong or absent: {out!r}")
        self.assertIn("expiry_owed=1", out, f"the per-state tally is wrong or absent: {out!r}")
        self.assertIn("design-record", out)


class BranchIHasADoor(KernelCase):
    """B8/drives-round: Branch I's writers had zero callers.

    THE DEFECT, MEASURED BEFORE FIXING. `manifest.set_expiry` and `manifest.set_supersedes` were
    complete -- they guarded their own fields, refused the other branch's, logged a hash-chained
    event, and moved `manifest_surveillance.census_state` between `expiry_owed` and `satisfied`.
    Neither had a caller: not the CLI, not the kernel. The manifest had three commands (`list`,
    `declare`, `review`) and `review` printed exactly the classes that were owed an expiry, so the
    queue had a reader and no writer.

    A reader with no writer is the defect class this audit keeps finding, and here it was the same
    shape one level down: the census state had a door (`manifest review`) and the state had no one
    who could change it.

    WHAT THESE PIN
      1. a class declared and then given an expiry LEAVES the owed queue -- the join, end to end;
      2. a blank condition is a withdrawal, so the class goes BACK into the queue, not out of it;
      3. `set_supersedes` reaches a class through the same door;
      4. both refuse the other branch's fields, which is the property that makes law 3 hold.
    """

    def _declare(self, cls="design-record"):
        return manifest.declare(self.k, cls, carrier="docs/design", owner="eng",
                                consumer="a reader", surface="docs")

    def test_a_class_given_an_expiry_leaves_the_owed_queue(self):
        self._declare()
        self.assertEqual([r["class"] for r in manifest.owed(self.k)], ["design-record"],
                         "a fresh class should be owed an expiry")
        manifest.set_expiry(self.k, "design-record", expiry="reviewed quarterly")
        self.assertEqual([r["class"] for r in manifest.owed(self.k)], [],
                         "the writer did not satisfy the reader: the class is still owed")

    def test_a_blank_condition_is_a_withdrawal_and_the_class_returns(self):
        self._declare()
        manifest.set_expiry(self.k, "design-record", expiry="reviewed quarterly")
        # a BLANK STRING withdraws; `expiry=None` means "no condition given" and is refused, so the
        # two are different acts and the API says so rather than treating both as withdrawal.
        manifest.set_expiry(self.k, "design-record", expiry="")
        self.assertEqual([r["class"] for r in manifest.owed(self.k)], ["design-record"],
                         "withdrawing an expiry must put the class back in Branch I's queue")

    def test_the_door_reaches_supersession_too(self):
        manifest.declare(self.k, "old-class", carrier="a", owner="eng", consumer="b", surface="c")
        self._declare("new-class")
        row = manifest.set_supersedes(self.k, "new-class", supersedes="old-class")
        self.assertEqual(row["supersedes"], "old-class", "the second writer is still unreachable")

    def test_the_door_refuses_the_other_drives_fields(self):
        self._declare()
        with self.assertRaises(ValueError):
            manifest.set_expiry(self.k, "design-record", expiry="x", fitness="y")
        with self.assertRaises(ValueError):
            manifest.set_supersedes(self.k, "design-record", supersedes="old-class", expiry="x")



if __name__ == "__main__":
    unittest.main()
