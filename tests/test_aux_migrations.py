"""C-10 — the six runtime aux stores carried no schema version at all.

`circuit`, `rate_limits`, `budgets`, `validation_cache`, `commands`, and
`claims` were each created lazily with a bare `CREATE TABLE IF NOT EXISTS`:
no `schema_migrations`, `PRAGMA user_version` stuck at 0. The day one of them
needs a shape change there is nowhere to record which shape a given file
already has. `db.ensure_schema_version` stamps both markers; these tests pin
the stamp, the seamless upgrade of a pre-versioned file, and the preservation
of every existing row.
"""

import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from holon.core import db  # noqa: E402
from holon.core.circuit import ProviderCircuit, RateLimitTracker  # noqa: E402
from holon.execution.budget import BudgetLedger  # noqa: E402
from holon.execution.command_ledger import CommandLedger  # noqa: E402
from holon.execution.staleness import ValidationCache  # noqa: E402
from holon.execution.workspace import PathClaimRegistry  # noqa: E402


def _markers(path: Path) -> tuple[int, list[str]]:
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        uv = conn.execute("PRAGMA user_version").fetchone()[0]
        names = [r[0] for r in conn.execute("SELECT name FROM schema_migrations")]
        return uv, names
    finally:
        conn.close()


class AuxStoreVersioning(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.dir = Path(self._td.name)

    def tearDown(self):
        self._td.cleanup()

    def _stores(self):
        return {
            "circuit": lambda p: ProviderCircuit(path=p),
            "rate_limits": lambda p: RateLimitTracker(path=p),
            "budgets": lambda p: BudgetLedger(p),
            "validation_cache": lambda p: ValidationCache(p),
            "commands": lambda p: CommandLedger(p),
            "claims": lambda p: PathClaimRegistry(p),
        }

    def test_every_aux_store_is_version_stamped(self):
        for name, make in self._stores().items():
            path = self.dir / f"{name}.sqlite3"
            make(path)
            uv, names = _markers(path)
            self.assertEqual(uv, 1, f"{name}: user_version")
            self.assertTrue(any(n.startswith("aux:") for n in names),
                            f"{name}: schema_migrations rows {names}")

    def test_pre_versioned_file_upgrades_without_losing_rows(self):
        """A file written by the OLD shape (tables, user_version=0, no
        schema_migrations) must open cleanly and keep every row."""
        path = self.dir / "budgets.sqlite3"
        conn = sqlite3.connect(path)
        conn.executescript("""
            CREATE TABLE budget_entries (
                run_id TEXT PRIMARY KEY, scope TEXT NOT NULL, state TEXT NOT NULL,
                allowance_tokens INTEGER, allowance_usd REAL,
                actual_tokens INTEGER, actual_usd REAL, cost_state TEXT NOT NULL,
                created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
            INSERT INTO budget_entries VALUES
                ('run_old','scope:x','reserved',NULL,NULL,NULL,NULL,'estimated','t','t');
        """)
        conn.close()
        BudgetLedger(path)          # the upgrade happens here
        uv, names = _markers(path)
        self.assertEqual(uv, 1)
        self.assertIn("aux:budgets.v1", names)
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        row = conn.execute("SELECT run_id, state FROM budget_entries").fetchone()
        conn.close()
        self.assertEqual(row, ("run_old", "reserved"), "pre-existing rows must survive")

    def test_stamp_is_idempotent(self):
        path = self.dir / "commands.sqlite3"
        CommandLedger(path)
        CommandLedger(path)
        uv, names = _markers(path)
        self.assertEqual(uv, 1)
        self.assertEqual(names.count("aux:commands.v1"), 1)

    def test_ensure_schema_version_directly(self):
        path = self.dir / "raw.sqlite3"
        conn = db.connect(path)
        db.ensure_schema_version(conn, "aux:raw", 1)
        db.ensure_schema_version(conn, "aux:raw", 1)
        db.close(conn)
        uv, names = _markers(path)
        self.assertEqual((uv, names), (1, ["aux:raw.v1"]))


if __name__ == "__main__":
    unittest.main()
