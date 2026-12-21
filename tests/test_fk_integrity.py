"""C-14 — the 712 foreign-key orphans the phase-2 shard split left behind.

Measured live 2026-12-21 on read-only `.backup` copies of all 8 work shards:
712 `PRAGMA foreign_key_check` violations in three classes, every one a
cross-shard reference the dept-filtered export
(`tools/phase2_migrate_topology.py`) could not keep inside one SQLite file:

* 672 × `tasks.assignee` -> the holding exec employee,
* 26 × `tasks.parent_id` -> a work that landed on a sibling shard or nowhere,
* 14 × `departments.parent_id` / `employees.reports_to` -> the holding org node.

The newest orphan child predates the cutover (2026-12-19) and no shard has
produced one since — the writers already fail closed (`_add_work` resolves
`parent_id` through `self.get`, `assignee` through the employees table). The
one hole left was `Org.hire(reports_to=...)`, which took an explicit id with
no existence check; it now refuses a manager this shard cannot see.

`tools/repair_task_fks.py` is the reversible repair: manifest first, NULL-only,
never a deleted row. These tests pin the guard, the repair, and the proof.
"""

import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from holon.execution.org import OrgError  # noqa: E402
from tests.helpers import JD, KernelCase  # noqa: E402


def _fk_violations(db: Path) -> list[tuple]:
    conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        return [tuple(r) for r in conn.execute("PRAGMA foreign_key_check")]
    finally:
        conn.close()


class HireReportsToGuard(KernelCase):
    def test_explicit_reports_to_must_resolve_in_this_shard(self):
        with self.assertRaises(OrgError):
            self.k.org.hire(name="Cross", title="Gone", dept="eng",
                            job_description=JD, driver="fake",
                            reason="t", reports_to="emp_01M5DYT6K005920WY8YWRPCK93")

    def test_same_shard_reports_to_still_works(self):
        e = self.k.org.hire(name="Ed", title="Engineer", dept="eng",
                            job_description=JD, roles=["executor"], driver="fake",
                            reason="t", reports_to=self.hod, status="active")
        self.assertEqual(e["reports_to"], self.hod)

    def test_derived_reports_to_is_untouched(self):
        # head=True derives reports_to from the parent dept's head_id — same
        # shard by construction, and the guard must not second-guess it.
        self.k.org.create_dept("ops", "Ops", "run the ops")
        e = self.k.org.hire(name="NewHead", title="Head", dept="ops",
                            job_description=JD, roles=["head"], driver="fake",
                            reason="t", head=True, status="active")
        self.assertTrue(e["is_head"])
        self.assertEqual(e["reports_to"], self.ceo)  # executive's head, same shard


class WorkParentGuard(KernelCase):
    def test_parent_must_exist_in_this_shard(self):
        with self.assertRaises(Exception):
            self.add(parent_id="tsk_01M5DYT6K005920WY8YWRPCK93")

    def test_same_shard_parent_still_nests(self):
        parent = self.add(title="parent work")
        child = self.add(title="child work", parent_id=parent["id"], expand=False)
        self.assertEqual(child["parent_id"], parent["id"])


class RepairTool(unittest.TestCase):
    """`tools/repair_task_fks.py` against a purpose-built violating shard —
    the same shape the live census had, at fixture scale."""

    def _violating_db(self, path: Path) -> None:
        conn = sqlite3.connect(path)
        conn.executescript("""
            CREATE TABLE tasks (
              id TEXT PRIMARY KEY, parent_id TEXT REFERENCES tasks(id),
              assignee TEXT REFERENCES employees(id));
            CREATE TABLE employees (id TEXT PRIMARY KEY);
            INSERT INTO employees VALUES ('emp_local');
            INSERT INTO tasks VALUES ('t_parent', NULL, 'emp_local');
            INSERT INTO tasks VALUES ('t_child', 'tsk_GHOST', 'emp_GHOST');
        """)
        conn.close()

    def test_dry_run_reports_and_writes_nothing(self):
        with tempfile.TemporaryDirectory() as td:
            db = Path(td) / "s.db"
            self._violating_db(db)
            sys.path.insert(0, str(REPO / "tools"))
            import repair_task_fks as rfk
            res = rfk.repair_db(db, apply=False,
                                manifest_dir=Path(td) / "manifests")
            self.assertEqual(res["violations"], 2)
            self.assertEqual(res["repairs"], 1)   # one ROW, two dangling columns
            self.assertEqual(len(_fk_violations(db)), 2, "dry-run must not write")

    def test_apply_nulls_only_the_dangling_columns_and_is_reversible(self):
        with tempfile.TemporaryDirectory() as td:
            db = Path(td) / "s.db"
            self._violating_db(db)
            sys.path.insert(0, str(REPO / "tools"))
            import repair_task_fks as rfk
            mdir = Path(td) / "manifests"
            res = rfk.repair_db(db, apply=True, manifest_dir=mdir)
            self.assertTrue(res["applied"])
            self.assertEqual(res["remaining_violations"], 0)
            self.assertEqual(_fk_violations(db), [])
            # the parent row is untouched; the child's two dangling cols are NULL
            conn = sqlite3.connect(db)
            rows = {r[0]: r[1:] for r in conn.execute("SELECT id,parent_id,assignee FROM tasks")}
            conn.close()
            self.assertEqual(rows["t_parent"], (None, "emp_local"))
            self.assertEqual(rows["t_child"], (None, None))
            # manifest preserved the old values before the write
            man = json.loads((mdir / "s.fk-manifest.json").read_text())
            old = {(r["table"], r["rowid"]): r["columns"] for r in man["rows"]}
            self.assertIn("emp_GHOST", str(old))
            self.assertIn("tsk_GHOST", str(old))
            # idempotent: a second apply finds nothing
            res2 = rfk.repair_db(db, apply=True, manifest_dir=mdir)
            self.assertEqual(res2["violations"], 0)
            self.assertEqual(res2["repairs"], 0)


if __name__ == "__main__":
    unittest.main()
