"""SQLite access + forward-only migrations.

Migrations live in holon/migrations/<db>/NNNN_name.sql and are applied in order,
each in its own transaction, recorded in `schema_migrations`.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from importlib import resources
from pathlib import Path
from typing import Iterator

BUSY_TIMEOUT_MS = 30000

# DB CONTENTION (0.5 / Wave 1). A write that waits for the lock is the early warning that the
# single-writer discipline is being pressed -- a sweep holding the write lock across slow file I/O,
# a long batch, a runaway reader. The kernel cannot see another process's wait, so the waits are
# accumulated HERE (per process) and flushed to the `settings` table by the heartbeat; the doctor's
# `db.lock_contention` check reads the last flush. A wait > BUSY_CONTENTION_MS counts as one busy
# event; the worst single wait and the running total are kept.
BUSY_CONTENTION_MS = 1.0
_CONTENTION = {"busy_events": 0, "max_wait_ms": 0.0, "total_wait_ms": 0.0}


def contention_snapshot() -> dict:
    return dict(_CONTENTION)


def reset_contention() -> None:
    _CONTENTION.update(busy_events=0, max_wait_ms=0.0, total_wait_ms=0.0)


def flush_contention(conn: sqlite3.Connection) -> None:
    """Persist this process's contention counters to `settings` and reset them.

    Best-effort: a database with no `settings` table (a capability db) simply keeps its counters.
    """
    snap = contention_snapshot()
    try:
        conn.execute("INSERT OR REPLACE INTO settings VALUES ('db_contention', ?)",
                     (json.dumps(snap),))
    except sqlite3.Error:
        return
    reset_contention()


def read_contention(conn: sqlite3.Connection) -> dict:
    """The last flushed contention counters, or {} when none has been written."""
    try:
        row = conn.execute("SELECT value FROM settings WHERE key='db_contention'").fetchone()
        got = json.loads(row[0]) if row and row[0] else {}
    except (sqlite3.Error, ValueError):
        return {}
    return got if isinstance(got, dict) else {}


def wal_checkpoint(conn: sqlite3.Connection) -> int | None:
    """Checkpoint the WAL back into the main database (TRUNCATE), returning the busy count.

    A periodic checkpoint keeps the `-wal` file bounded; without it a long-lived instance's WAL
    grows without limit and every reader pays to scan it. Best-effort: a read-only or WAL-less
    connection returns None rather than raising.
    """
    try:
        row = conn.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
    except sqlite3.Error:
        return None
    return row[0] if row else None

# The connections `connect` opened `mode=ro`, by id. A set of ids is not a leak of objects: a
class _ReadOnly(sqlite3.Connection):
    """A connection opened `mode=ro`, marked by its own class.

    The record used to be a set of ids, and that was measured wrong on 2026-11-04: CPython
    reuses the id of a collected object, so a read-only connection dropped without
    `db.close` leaves its id behind and the NEXT read-write connection inherits it and looks
    read-only to every write path. That is not theoretical — it is exactly how the suite's
    `Kernel(home, readonly=True)` cases (tests/test_isolation_redteam.py,
    tests/test_audit_attest.py, none of which close) made `tests/test_core.MemoryBehaviour`
    fail with `no such table: departments`: the poisoned write connection skipped
    `migrate`'s schema, and the direction of the failure is a *write silently skipped*, which
    is the one direction a stale flag must never point. Holding a reference in a set is the
    other wrong answer (the connection object never gets collected). A subclass is the
    identity that dies with its object and cannot be inherited by anything else.
    """
    _holon_read_only = True


class _ReadWrite(sqlite3.Connection):
    """The counterpart, so `is_read_only` is a positive check on this class and not the
    absence of a mark on some other class a future caller might pass in."""


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def ago(seconds: float) -> str:
    """`seconds` before now, in the STORAGE format -- the cutoff side of the trap `iso` closes.

    THIS IS WHY THE HELPER EXISTS. Stored timestamps are `YYYY-MM-DDTHH:MM:SS.ffffffZ`; SQLite's
    `datetime('now')` emits `YYYY-MM-DD HH:MM:SS`. The two differ at index 10 -- `'T'` (0x54) against
    `' '` (0x20) -- so `stored_column > datetime('now','-30 minutes')` asks `'T' < ' '`, which is
    ALWAYS false: the filter matches EVERY row, and a "recent" window silently means "all of them".

    `revert_stale_probes` documents this in its own comment ("THE CUTOFF IS COMPUTED IN PYTHON, NOT BY
    SQLITE... Round 9 fixed this exact class of bug in `window.py`; round 15 reintroduced it here") and
    so does `window.py`. Both answers compute the cutoff in Python -- and nothing provides that, so
    every new query re-inherits the trap. MEASURED 2026-11-27: four of my own ad-hoc queries this round
    shipped it ("194 runs in 5 minutes", "0 of 82 gated subjects have a run", "concurrency saturated",
    "2428 logs") and each was re-measured the honest way before being recorded. The lesson is not
    carelessness: a comparison defect with a documented fix and no enforced fix recurs by construction.

    USE THIS, NOT `datetime('now', ...)`, wherever a stored time column is compared to a window.
    """
    return iso(datetime.now(timezone.utc) - timedelta(seconds=seconds))


def iso(moment: datetime) -> str:
    """One datetime as the storage format. The single copy (plan §15 X1).

    This was four identical one-line functions -- `schedules._iso`, `variation._iso`,
    `balance._iso`, `gc._iso` -- and a fifth format statement in `now()` above. `gc.py` carried the
    comment that proves the duplication had already cost something: it was "the one copy of three
    that omitted" `astimezone`, so a local-aware datetime formatted without the conversion carried a
    `Z` naming the wrong instant and a retention cutoff landed hours from the one the caller
    computed. A fix had to be applied to one copy of three, which is how drift starts.

    `astimezone` is therefore not optional here, whatever a future caller passes: `datetime.fromtimestamp`
    returns LOCAL time, and that is exactly the input that produced the bug.
    """
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def apply_pragmas(conn: sqlite3.Connection, *, readonly: bool = False,
                  busy_timeout_ms: int = BUSY_TIMEOUT_MS) -> None:
    """Apply Holon's standard durability and concurrency pragmas to any SQLite connection.

    `PRAGMA synchronous=FULL` protects WAL commits from corruption on full/compressed
    filesystems (e.g., btrfs under space pressure); `busy_timeout=30000` reduces transient
    lock failures across concurrent CLI/tick/broker processes.

    `busy_timeout` is armed FIRST: `PRAGMA journal_mode=WAL` on a database another
    connection is still migrating can return `database is locked` without waiting
    (journal-mode switches don't always ride the busy handler), which is exactly
    the first-boot race the Phase-14 multi-shard stress surfaced — so the mode
    switch itself gets a bounded retry on top of the armed timeout.
    """
    conn.execute(f"PRAGMA busy_timeout={int(busy_timeout_ms)}")
    if not readonly:
        deadline = time.monotonic() + busy_timeout_ms / 1000.0
        while True:
            try:
                conn.execute("PRAGMA journal_mode=WAL")
                break
            except sqlite3.OperationalError as exc:
                if "locked" not in str(exc).lower() or time.monotonic() >= deadline:
                    raise
                time.sleep(0.05)
        conn.execute("PRAGMA synchronous=FULL")
        conn.execute("PRAGMA foreign_keys=ON")


def connect(path: Path, readonly: bool = False) -> sqlite3.Connection:
    if readonly:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=BUSY_TIMEOUT_MS / 1000,
                               isolation_level=None, factory=_ReadOnly)
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(path, timeout=BUSY_TIMEOUT_MS / 1000, isolation_level=None,
                               factory=_ReadWrite)
    conn.row_factory = sqlite3.Row
    apply_pragmas(conn, readonly=readonly)
    return conn


def close(conn: sqlite3.Connection) -> None:
    """Close a connection `connect` opened.

    There is no record to drop: the read-only identity is the object's class, so it dies with
    the object. That is the whole point of the change -- the id-set this replaced had to be
    pruned by hand here, and a caller who simply dropped the connection (every read-only
    `Kernel` in the suite does) left the id behind for the next write connection to inherit.
    """
    conn.close()


def is_read_only(conn: sqlite3.Connection) -> bool:
    """Whether this connection was opened `mode=ro`.

    Measured rather than assumed, three times. `PRAGMA query_only` answers 0 for a connection
    opened with `mode=ro` -- it tracks an explicit `PRAGMA query_only=ON`, not the URI's mode
    -- and a `sqlite3.Connection` refuses new attributes outright, so the caller's choice
    cannot be carried on the connection either. What is left is the choice itself, kept where
    the distribution can see it: `connect` opens every connection through a factory class that
    encodes it, and `is_read_only` asks the class. The first attempt was a set of ids and it
    was measured wrong -- an id is reused after its object is collected, so a read-only
    connection dropped without `db.close` bequeathed its id to the next read-write one, which
    then read as read-only and skipped its own writes. The class is the identity that dies
    with the object.

    A connection somebody else opened is not the distribution's to classify, and answers False,
    which is the safe direction for a write path: it attempts the write and sqlite refuses it as
    it always did.
    """
    return isinstance(conn, _ReadOnly)


@contextmanager
def write_txn(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """BEGIN IMMEDIATE: takes the write lock up front so claim-then-update is atomic.

    RE-ENTRANT, because the alternative is a lock that is narrower than the reader. A caller that
    wraps its own sweep in `write_txn` and then calls a helper that ALSO opens one -- `_incident`
    does -- used to raise "cannot start a transaction within a transaction", and where the caller
    caught that (the trigger sweep contains every loop) the whole loop silently did nothing.
    MEASURED 2026-11-24: widening `_doctor`'s transaction to cover its `_incident` calls, without
    this, made three sibling tests fail with zero incidents opened and no error surfaced.

    The inner call now joins the outer transaction and does NOT commit it: the outermost `write_txn`
    owns the boundary. Nesting depth is per-connection, so two independent connections never share
    a count.
    """
    depth = getattr(conn, "_holon_txn_depth", 0)
    if depth:
        conn._holon_txn_depth = depth + 1
        try:
            yield conn
        finally:
            conn._holon_txn_depth -= 1
        return
    # MEASURE THE WAIT FOR THE WRITE LOCK. `BEGIN IMMEDIATE` blocks (up to busy_timeout) while
    # another writer holds the lock; the wait is the contention signal the doctor reads. A wait past
    # BUSY_CONTENTION_MS counts as one busy event; the worst and the total are accumulated.
    _t0 = time.monotonic()
    conn.execute("BEGIN IMMEDIATE")
    _wait_ms = (time.monotonic() - _t0) * 1000.0
    if _wait_ms > BUSY_CONTENTION_MS:
        _CONTENTION["busy_events"] += 1
        _CONTENTION["total_wait_ms"] += _wait_ms
        if _wait_ms > _CONTENTION["max_wait_ms"]:
            _CONTENTION["max_wait_ms"] = _wait_ms
    conn._holon_txn_depth = 1
    try:
        yield conn
    except BaseException:
        conn._holon_txn_depth = 0
        conn.execute("ROLLBACK")
        raise
    else:
        conn._holon_txn_depth = 0
        conn.execute("COMMIT")


def has_fts5(conn: sqlite3.Connection) -> bool:
    try:
        conn.execute("CREATE VIRTUAL TABLE temp._fts5_probe USING fts5(x)")
        conn.execute("DROP TABLE temp._fts5_probe")
        return True
    except sqlite3.OperationalError:
        return False


def migration_files(db_name: str) -> list:
    pkg = resources.files("holon.migrations").joinpath(db_name)
    return sorted((p for p in pkg.iterdir() if p.name.endswith((".sql", ".py")) and p.name[0].isdigit()),
                  key=lambda p: p.name)


def checksum(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def file_checksum(path: Path) -> str:
    """A file's full sha256. The single copy (plan §15 X2).

    `portability._sha` and `backup._sha` were the same function -- `sha256(p.read_bytes()).hexdigest()`
    -- under a name that `capabilities/ad.py` also used for a DIFFERENT thing: a 16-character id
    derived from a string. Same name, different argument type and different truncation, which is the
    failure mode a reader cannot see: assuming either one's semantics at the other's call site type
    checks fine and returns the wrong answer.
    """
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def pending(conn: sqlite3.Connection, db_name: str) -> list[str]:
    """The migrations this database has not applied, WITHOUT applying them.

    The explicit-migration path needs to say what a migration would do before it does it, and
    `migrate()` returning `[]` conflates "nothing to do" with "read-only connection" and with
    "already current". A caller about to take a pre-migration snapshot has to know which.
    """
    # READ-ONLY IS NOT "NOTHING PENDING". `migrate()` returns [] for a read-only connection
    # because it must not write, and that is right; but a caller asking "would this migration
    # change anything" needs the true answer on either kind of connection, or the read-only door
    # silently reports a stale schema as current.
    try:
        done = {r[0] for r in conn.execute("SELECT name FROM schema_migrations")}
    except sqlite3.OperationalError:
        return [f.name for f in migration_files(db_name)]   # no ledger yet: everything is pending
    return [f.name for f in migration_files(db_name) if f.name not in done]


def edited_applied_migrations(conn: sqlite3.Connection, db_name: str) -> list[tuple[str, str]]:
    """Applied migrations whose shipped file no longer matches the checksum recorded at apply time.

    THE ONE RULE, called by both `holon lint` (offline, against a checkout) and `holon doctor`
    (live, against $HOLON_HOME) so the two cannot disagree — the 2026-11-23 live outage was an
    edited applied migration (`automation_gates` 0037 shipped a three-state CHECK but the live row
    carried a two-state one, applied checksum != shipped checksum) that crashed `holon tick` for two
    days while `doctor` reported the schema clean, because the checksum comparison lived only in
    lint and lint cannot see the live instance. Law 6 says an edited applied migration fails; this
    is where that law is checked against a real database.

    Returns `(name, recorded_checksum)` for each mismatch. A migration applied before checksums
    were recorded (checksum IS NULL) is NOT a mismatch — `migrate()` adopts the shipped file as the
    baseline once — so it is excluded here; the caller decides whether to warn on it.
    """
    try:
        rows = conn.execute(
            "SELECT name, checksum FROM schema_migrations WHERE checksum IS NOT NULL").fetchall()
    except sqlite3.OperationalError:
        return []                                   # no ledger yet: nothing has been applied
    recorded = {r[0]: r[1] for r in rows}
    out: list[tuple[str, str]] = []
    for mf in migration_files(db_name):
        if mf.name in recorded and recorded[mf.name] != checksum(mf.read_text()):
            out.append((mf.name, recorded[mf.name]))
    return out


class SchemaBehind(RuntimeError):
    """The database needs migrations, and only an explicit `holon migrate` may apply them.

    R7. `Kernel.__init__` used to call `migrate()` on every construction, so ANY writable
    process that opened an instance upgraded it -- measured 2026-11-18, when migration 0032 rode
    in before its `vocab.py` update and broke every kernel call for hours. Nothing had asked for
    the migration; opening the database was the request.

    A fresh database is still initialised on construction, because there is nothing to lose and a
    kernel that cannot create its own schema is not a kernel. The door is on the other case: a
    database that already holds data.
    """


def check_known(conn: sqlite3.Connection, db_name: str) -> None:
    """Fail fast when the database was migrated by a checkout NEWER than this one.

    Reading a schema the code does not know is how a migration gets misread, and it fails
    silently: the unknown rows simply are not in `done`, so every query is against tables this
    code's assumptions predate. Factored out of `migrate()` so the explicit-refusal path runs it
    too -- `init_or_check` never calls `migrate()` for an established database, so without this
    the newer-checkout case was only caught after the refusal.
    """
    try:
        done = {r[0] for r in conn.execute("SELECT name FROM schema_migrations")}
    except sqlite3.OperationalError:
        return
    unknown = sorted(done - {f.name for f in migration_files(db_name)})
    if unknown:
        raise RuntimeError(f"this instance was migrated by a newer Holon (unknown {db_name} migrations: "
                           f"{', '.join(unknown)}); run the checkout that owns it, or upgrade this one")


def init_or_check(conn: sqlite3.Connection, db_name: str) -> list[str]:
    """Migrate a brand-new database; refuse an established one that is behind.

    "Established" means it holds at least one table. A newly created file holds none, so the
    first construction initialises it exactly as before, and every test that builds a scratch
    home keeps working. An instance with data in it must be upgraded deliberately.
    """
    check_known(conn, db_name)
    if is_read_only(conn):
        # A read-only door must not write, and must not pretend either: reading a schema that is
        # behind returns wrong answers quietly, which is the failure this class exists to end.
        behind = pending(conn, db_name)
        if behind:
            raise SchemaBehind(
                f"the {db_name} database is behind this checkout ({len(behind)} migration(s) "
                f"pending: {', '.join(behind[:4])}{'...' if len(behind) > 4 else ''}) and was "
                f"opened read-only. Run `holon migrate` on a writable connection first: a "
                f"read-only open of a stale schema answers from tables the code no longer "
                f"expects")
        return []
    # The probe AND the migrate decision must sit inside the migration lock:
    # without it a second opener sees the peer's half-applied schema (tables
    # exist, migrations pending) and raises SchemaBehind on a database that is
    # merely being built by the first opener right now (Phase-14 S1 finding).
    with _migration_lock(conn):
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not tables:
            return _migrate_locked(conn, db_name)  # a new database: nothing to protect
        behind = pending(conn, db_name)
        if behind:
            raise SchemaBehind(
                f"the {db_name} database holds data and is behind this checkout "
                f"({len(behind)} migration(s) pending: {', '.join(behind[:4])}"
                f"{'...' if len(behind) > 4 else ''}). Run `holon migrate` -- it snapshots first. "
                f"A schema change applied by merely opening the database is how the 2026-11-18 "
                f"outage happened, and there was no snapshot to go back to")
        return []


_MIGRATE_LOCK_STALE_S = 300.0


@contextmanager
def _migration_lock(conn: sqlite3.Connection) -> Iterator[None]:
    """Cross-connection mutex for `migrate`.

    Two processes (or threads) opening the SAME fresh database concurrently both
    see zero tables, both enter `migrate`, and both replay the migration set:
    each file's `done` check is a snapshot taken before that file's own
    `BEGIN IMMEDIATE`, so a peer can apply a file between our check and our
    write lock and the second migrator dies on `table ... already exists`
    (measured by the Phase-14 multi-shard WAL stress test: 4 threads x 8 shards
    racing first-open of every shard db). A `<db>.migrate.lock` file beside the
    database serializes the whole call; locks older than `_MIGRATE_LOCK_STALE_S`
    are treated as crashed-migrator debris and broken. In-memory databases skip
    the lock (single process by definition).
    """
    try:
        row = conn.execute("PRAGMA database_list").fetchone()
        db_file = str(row[2]) if row and row[2] else ""
    except sqlite3.Error:
        db_file = ""
    if not db_file or db_file == ":memory:":
        yield
        return
    lock_path = Path(db_file + ".migrate.lock")
    deadline = time.monotonic() + BUSY_TIMEOUT_MS / 1000.0
    while True:
        try:
            fd = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
            try:
                os.write(fd, f"{os.getpid()} {now()}".encode())
            finally:
                os.close(fd)
            break
        except FileExistsError:
            try:
                stale = (time.time() - lock_path.stat().st_mtime) > _MIGRATE_LOCK_STALE_S
            except OSError:
                stale = False
            if stale:
                try:
                    lock_path.unlink()
                except OSError:
                    pass
                continue
            if time.monotonic() > deadline:
                raise sqlite3.OperationalError(
                    f"migration lock held too long, giving up: {lock_path}"
                )
            time.sleep(0.05)
    try:
        yield
    finally:
        try:
            lock_path.unlink()
        except OSError:
            pass


def migrate(conn: sqlite3.Connection, db_name: str) -> list[str]:
    """Apply pending migrations in order under the cross-connection migration lock."""
    if is_read_only(conn):
        return []
    with _migration_lock(conn):
        return _migrate_locked(conn, db_name)


def _migrate_locked(conn: sqlite3.Connection, db_name: str) -> list[str]:
    """Apply pending migrations in order, each in its own transaction. `.sql` files are scripts;
    `.py` files define `up(conn)` for conversions SQL cannot express. Checksums are recorded so
    `holon lint` can prove no applied migration was edited.

    A read-only connection applies nothing and returns empty. Measured 2026-11-03 while
    validating G9: `holon --home <live> --mode ro task list` died with
    `sqlite3.OperationalError: attempt to write a readonly database`, raised from inside
    `0006_checksum_repair.py`'s `up()` -- because `--mode ro` opens both databases `mode=ro`
    but `Kernel.__init__` calls `migrate` unconditionally, and migration is definitionally
    a write. The whole point of the read-only door (the 2026-10-24 audit row: a probe of live
    state must not leave the db it probed with a fresh `-wal` and its own migration stamps)
    was defeated by the one call every construction makes. `is_read_only` is the record
    `connect` keeps for exactly this, and `readonly=True` skips `migrate` at the Kernel too
    -- but a guard here is what makes the rule hold for EVERY caller rather than the one the
    CLI happens to have: a caller that forgets gets a no-op, not a crash on its first
    statement, and a schema that is behind is reported by the caller's own reading rather
    than silently migrated under it."""
    if is_read_only(conn):
        return []
    conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations (name TEXT PRIMARY KEY, applied_at TEXT)")
    if "checksum" not in {r[1] for r in conn.execute("PRAGMA table_info(schema_migrations)")}:
        conn.execute("ALTER TABLE schema_migrations ADD COLUMN checksum TEXT")
    check_known(conn, db_name)
    done = {r[0] for r in conn.execute("SELECT name FROM schema_migrations")}
    # migrations applied before checksums existed: adopt the shipped file as the baseline, once
    unsummed = {r[0] for r in conn.execute("SELECT name FROM schema_migrations WHERE checksum IS NULL")}
    for f in migration_files(db_name):
        if f.name in unsummed:
            conn.execute("UPDATE schema_migrations SET checksum=? WHERE name=?", (checksum(f.read_text()), f.name))
    applied = []
    fts = has_fts5(conn)
    for f in migration_files(db_name):
        if f.name in done:
            continue
        text = f.read_text()
        try:
            # Each migration runs in exactly one transaction, whether it is a .py or a .sql file,
            # and this loop owns it. A caller may arrive with a transaction already open (a
            # pre-graph instance's test setup inserts its rows and never commits), and BEGIN
            # IMMEDIATE inside a transaction is an error — so anything open is committed here.
            if conn.in_transaction:
                conn.commit()
            # Foreign keys are off for the duration, exactly as the .py branch does: a migration
            # that rebuilds a table drops the old one while another table still references it, and
            # SQLite checks that at the statement rather than at the commit (deferring them is not
            # enough — the check still fires mid-rebuild). Each migration ends with its own
            # integrity check where that matters; `PRAGMA foreign_key_check` runs in doctor.
            conn.execute("PRAGMA foreign_keys=OFF")
            if f.name.endswith(".py"):
                ns: dict = {}
                exec(compile(text, f.name, "exec"), ns)
                conn.execute("BEGIN IMMEDIATE")
                ns["up"](conn)
                conn.execute("INSERT INTO schema_migrations VALUES (?,?,?)", (f.name, now(), checksum(text)))
                conn.execute("COMMIT")
            else:
                sql = "" if ".fts." in f.name and not fts else text  # FTS is optional; search falls back to LIKE
                conn.executescript(f"BEGIN IMMEDIATE;\n{sql}\nINSERT INTO schema_migrations VALUES "
                                   f"('{f.name}', '{now()}', '{checksum(text)}');\nCOMMIT;")
            conn.execute("PRAGMA foreign_keys=ON")
        except BaseException:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            conn.execute("PRAGMA foreign_keys=ON")
            raise
        applied.append(f.name)
    return applied


def ensure_schema_version(conn: sqlite3.Connection, store: str, version: int = 1) -> None:
    """Version-stamp one of the small runtime aux stores (circuit, rate_limits,
    budgets, validation_cache, commands, claims).

    These stores are created lazily by their owners with `CREATE TABLE IF NOT
    EXISTS` and historically carried NO version marker at all — C-10: the day
    one of them needs a shape change there is nowhere to record which shape a
    given file already has. This stamps `PRAGMA user_version` and records the
    applied generation in a `schema_migrations` row, in the same table shape
    `migrate` uses for the work schema. Idempotent and non-destructive: an
    existing file keeps every row; only the markers are added.

    READS BEFORE WRITES: these stores are opened on read-only paths too (doctor,
    `--mode ro`), where the guarantee is "opens change nothing". An unconditional
    `PRAGMA user_version=` still dirties the file header, so the stamp is only
    written when it is actually missing or behind — a second open is pure SELECTs.
    """
    version = int(version)
    name = f"{store}.v{version}"
    try:
        current = int(conn.execute("PRAGMA user_version").fetchone()[0])
    except (sqlite3.Error, TypeError, ValueError):
        current = 0
    try:
        stamped = conn.execute(
            "SELECT 1 FROM schema_migrations WHERE name=?", (name,)).fetchone() is not None
    except sqlite3.Error:
        stamped = False  # the table itself does not exist yet
    if current >= version and stamped:
        return
    conn.execute(
        "CREATE TABLE IF NOT EXISTS schema_migrations (name TEXT PRIMARY KEY, applied_at TEXT)")
    conn.execute(
        "INSERT OR IGNORE INTO schema_migrations VALUES (?,?)",
        (name, now()))
    conn.execute(f"PRAGMA user_version={version}")


def log_event(conn: sqlite3.Connection, entity: str, entity_id: str, frm: str | None, to: str | None,
              actor: str | None, note: str | None = None, trace_id: str | None = None) -> None:
    """Append to the audit trail. Each event carries the hash of the previous one, so any edit or
    deletion breaks the chain (`holon doctor` verifies it). Call inside a write transaction.

    Measured 2026-10-28 on the live instance: B1's first two wake-dispatched bodies ended within
    the same second, and both ran this read-then-insert in autocommit — two statements, two
    transactions — so each read the same chain head and each built its own branch. The audit
    chain forked at event 1815 and `holon doctor` has flagged it since. A caller that has
    already opened a write transaction (`write_txn`) keeps its atomicity; a caller that has not
    — the dispatch path records a body that produced no envelope after its harness has already
    released the claim's transaction — takes the write lock here, so the head it reads is the
    head it extends. Two writers serialize; the chain has one head."""
    own = not conn.in_transaction
    if own:
        conn.execute("BEGIN IMMEDIATE")
    try:
        prev = conn.execute("SELECT hash FROM events WHERE hash IS NOT NULL ORDER BY seq DESC LIMIT 1").fetchone()
        prev_hash = prev[0] if prev else ""
        ts = now()
        h = event_hash(prev_hash, ts, entity, entity_id, frm, to, actor, note)
        conn.execute("INSERT INTO events (ts, entity, entity_id, from_status, to_status, actor, note,"
                     " prev_hash, hash, trace_id) VALUES (?,?,?,?,?,?,?,?,?,?)",
                     (ts, entity, entity_id, frm, to, actor, note, prev_hash, h, trace_id))
    except BaseException:
        if own:
            conn.execute("ROLLBACK")
        raise
    else:
        if own:
            conn.execute("COMMIT")


def event_hash(prev_hash: str, ts: str, entity: str, entity_id: str, frm: str | None, to: str | None,
               actor: str | None, note: str | None) -> str:
    fields = [prev_hash, ts, entity, entity_id, frm or "", to or "", actor or "", note or ""]
    return hashlib.sha256("\x1f".join(fields).encode()).hexdigest()


def _break_of(entity_id: str | None) -> int | None:
    """The break an attestation names, from its `chain:<seq>` entity_id, or None.

    `holon audit attest` records its accept as an event on entity `audit` keyed by the break's own
    seq, so the attestation is a trail row a walk can find rather than a side table that would be a
    second writer of the same fact. An `audit` row whose entity_id is not a chain reference (a
    refusal, a withdrawal, or an unrelated audit event) is not an attestation of a break and is
    skipped here, so the count an operator reads is only what was actually signed."""
    s = (entity_id or "").strip()
    if not s.startswith("chain:"):
        return None
    try:
        return int(s[6:])
    except ValueError:
        return None


def walk_chain(conn: sqlite3.Connection, stop_at_first: bool = True) -> dict:
    """Walk the audit trail's hash chain and report every break, not just the first.

    G2, 2026-10-30. `doctor` walked the chain, found the first break at seq N and **stopped** --
    so an operator holding "event 1815" had to re-derive by hand whether the break was one event
    or a thousand, whether anything after it could be trusted, and what the honest next act was.
    The ledger's own 2026-10-24 row had already proved a tampered chain cannot be healed row-by-row
    (healing one row's hash breaks the next row's `prev_hash` link), so the missing piece was never
    a repair -- it was a report. The two acts a report can name (an attestation sealing what is
    beyond repair, and a truncation withdrawing a rewritten tail) are the Chair's to authorize, and
    both are written now, in `holon/integrity/audit.py`. This docstring said "neither is written yet"
    when the walker shipped, and that sentence was false by 2026-10-31 — a reader trusting it would
    have concluded the report led nowhere and re-derived the acts by hand. Corrected in place, as
    the plan's own root-cause row was: a stale claim about one's own mechanism is the defect, not a
    detail.

    The distinction that makes the report useful, measured rather than assumed: a chain with ONE
    break whose remaining rows each verify is a single edited or removed event, while a run of
    `re-linked` rows is a tail that was rewritten. Those need different acts, so the walker
    separates them instead of returning a count.

    The two acts this walker's report leads to are **written**, in `holon/integrity/audit.py`:
    `attest` (the honest act for a chain that cannot be healed) and `truncate` (the destructive
    half, for a tail worth discarding). Both are the Chair's, and this docstring used to say they
    were still unwritten — a claim that was already false when it was made and that the next
    reader would have acted on, so it is corrected here rather than quietly left. Neither heals a
    chain, and neither claims to: healing one row's hash breaks the next row's `prev_hash`, which
    the 2026-10-24 row proved by measurement.

    And a break's `prev_hash` names the row it claims to follow, so the rows *between* that row
    and this one are the rows the chain stepped over. Measured 2026-10-31 against the live
    instance: the walk said "1 separate events were edited or removed" for a `re-linked` row whose
    predecessor was five rows back, which hid that **three events had been skipped and nothing
    extended them**. "One row moved" and "a fork abandoned three events" are different facts and
    the attestation the Chair signs names the second one, so the walker reports it as
    `skipped` rather than leaving an operator to count the gap by hand.

    `stop_at_first` exists because doctor keeps its one-error-per-check behaviour by calling with
    it, and the same walker serves `holon audit walk`, which does not. One implementation, two
    callers: two walkers would drift the moment one learned something the other did not.

    And a break's `prev_hash` names the row it claims to follow, so the rows *between* that row
    and this one are the rows the chain stepped over. Measured 2026-10-31 against the live
    instance: the walk said "1 separate events were edited or removed" for a `re-linked` row whose
    predecessor was five rows back, which hid that **three events had been skipped and nothing
    extended them**. "One row moved" and "a fork abandoned three events" are different facts and
    the attestation the Chair signs names the second one, so the walker reports it as
    `skipped` rather than leaving an operator to count the gap by hand.

    The walker also reports the **attestations** already in the trail, because an attestation does
    not heal a break and must not read as if it did: the Chair who has seen event N's break and
    accepted the rows after it is a fact the next reader needs, in the same walk that still
    reports the break. Reading one without the other is how an operator concludes either that
    nobody ever looked, or that looking was the fix.
    """
    rows = list(conn.execute("SELECT * FROM events WHERE hash IS NOT NULL ORDER BY seq"))
    breaks: list[dict] = []
    # What the Chair has already signed, so a reader of this walk sees the break AND its
    # attestation in one place. An attestation is an event on entity 'audit' whose entity_id names
    # the break it accepts (`chain:<seq>`), and it is read from the trail rather than from a
    # column, because a column would be a second writer.
    attestations: list[dict] = [
        {"seq": a["seq"], "break_seq": _break_of(a["entity_id"]), "ts": a["ts"],
         "actor": a["actor"], "note": (a["note"] or "")[:200]}
        for a in rows if a["entity"] == "audit" and _break_of(a["entity_id"]) is not None]
    checked = 0
    prev = ""
    last_ok_seq: int | None = None
    for e in rows:
        expected = event_hash(e["prev_hash"] or "", e["ts"], e["entity"], e["entity_id"],
                              e["from_status"], e["to_status"], e["actor"], e["note"])
        if e["hash"] != expected:
            # The row's own content does not produce the hash stored on it: an edited row.
            kind = "edited"
        elif e["prev_hash"] != prev:
            kind = "re-linked"      # the row is self-consistent but points at the wrong predecessor
        else:
            kind = None
        if kind:
            # The rows this one stepped over: the chain's own declared predecessor is `prev_hash`,
            # and everything between it and this row was not extended by anything that follows.
            skipped: list[dict] = []
            won = None
            if kind == "re-linked":
                won = next((r for r in rows if r["hash"] == e["prev_hash"]), None)
                if won and won["seq"] < e["seq"] - 1:
                    skipped = [dict(r, note=(r["note"] or "")[:200]) for r in rows
                               if won["seq"] < r["seq"] < e["seq"]]
            breaks.append({"seq": e["seq"], "reason": kind,
                           "entity": e["entity"], "entity_id": e["entity_id"],
                           "ts": e["ts"], "actor": e["actor"],
                           "note": (e["note"] or "")[:200],
                           # the row this one claims to follow, when the trail holds it
                           "prev_hash": e["prev_hash"], "skipped": skipped,
                           "from_seq": won["seq"] if kind == "re-linked" and won else None})
        else:
            last_ok_seq = e["seq"]
        # `prev` advances along what the ROWS say, not along what verifies: `prev_hash` is the
        # link the row itself declares, so following it is how the walk detects a later row that
        # silently re-linked. Not advancing is the failure mode this walker's first draft had --
        # one edited row then made every following row look broken too, which reports a
        # catastrophic rewrite where a single edit stands, and an operator who truncates on that
        # reading destroys a trail that only needed attesting.
        prev = e["hash"]
        checked += 1
        if breaks and stop_at_first:
            break
    # What follows the last break is what decides the honest act, and it is read from the rows
    # rather than inferred from the break count: when every row after the first break is itself
    # self-consistent, a single event was edited; when the rows after it are also broken, the
    # tail was rewritten. `re-linked` rows in a run are that rewrite.
    kinds = [b["reason"] for b in breaks]
    tail_rewritten = len(breaks) > 1 and all(k == "re-linked" for k in kinds)
    return {"checked": checked, "breaks": breaks, "last_ok_seq": last_ok_seq,
            "attestations": attestations, "attested_seqs": [a["break_seq"] for a in attestations],
            "tail_rewritten": tail_rewritten,
            "one_edited_row": len(breaks) == 1 and kinds[0] == "edited",
            "first_break_seq": breaks[0]["seq"] if breaks else None,
            "break_count": len(breaks)}
