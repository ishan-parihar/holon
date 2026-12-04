"""Wave 1: real 20-worker SQLite WAL concurrency stress.

Twenty OS processes hit one `work.db` at once -- concurrent `claim`-shaped writes and reads --
and none may leak an unhandled `database is locked`. WAL + the configured busy_timeout must
serialize the writers. This is a real multi-process test (spawn), not a thread mock.
"""

import multiprocessing as mp
import os
import sqlite3
import unittest

from tests.helpers import KernelCase

_BUSY = "database is locked"


def _worker(db_path: str, n: int, q) -> None:
    errs: list[str] = []
    conn = None
    try:
        conn = sqlite3.connect(db_path, timeout=10.0)
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=10000")
        conn.execute("CREATE TABLE IF NOT EXISTS wal_stress (k INTEGER PRIMARY KEY, v TEXT)")
        for i in range(n):
            # a write and a read per iteration: the shape a claim + classify sweep produces
            conn.execute("INSERT OR REPLACE INTO wal_stress VALUES (?, ?)",
                         (i, f"{os.getpid()}:{i}"))
            conn.execute("SELECT count(*) FROM wal_stress").fetchone()
            conn.commit()
    except Exception as e:      # noqa: BLE001 - the assertion is on the collected errors
        errs.append(f"{type(e).__name__}: {e}")
    finally:
        if conn is not None:
            conn.close()
    q.put(errs)


def _run(mp_ctx, db_path, workers=20, per=20):
    q = mp_ctx.Queue()
    procs = [mp_ctx.Process(target=_worker, args=(db_path, per, q)) for _ in range(workers)]
    for p in procs:
        p.start()
    for p in procs:
        p.join(90)
    errs: list[str] = []
    for _ in procs:
        errs.extend(q.get())
    return errs, [p.exitcode for p in procs]


class WalConcurrency(unittest.TestCase):
    def setUp(self):
        self.case = KernelCase()
        self.case.setUp()
        self.addCleanup(self.case.tearDown)
        self.db = str(self.case.home.work_db)

    def test_20_workers_no_database_locked(self):
        ctx = mp.get_context("spawn")
        errs, codes = _run(ctx, self.db)
        self.assertEqual([c for c in codes if c not in (0, None)], [],
                         f"a worker crashed: exit codes {codes}")
        locked = [e for e in errs if _BUSY in e]
        self.assertEqual(locked, [], f"unhandled lock errors under 20 workers: {locked}")


if __name__ == "__main__":
    unittest.main()