"""0008: memory_versions + items.content_sha256 -- the undo `superseded_by` never had.

`superseded_by` is a one-way pointer: it says an item was replaced and by what, and nothing holds
what the item SAID. A bad consolidation was therefore unrecoverable except by hand, and the recovery
had no record to work from.

This adds the two pieces that make an undo possible: a hash of each item's content (so a version can
name what it replaced without storing the text twice) and the version trail itself, which holds the
prior content as JSON so the text is recoverable rather than merely named.

It is an audit trail, not a branch: one row per write that CHANGED an item, no temporal query engine.

`.py` rather than `.sql` because the `items` column needs backfilling for rows that already exist,
and SQL cannot hash a value. Law 6 is kept: a new migration file, never an edit to an applied one.
"""
import hashlib

from holon.core.ids import new_id
from holon.core.db import now


def up(conn) -> None:
    cols = {r[1] for r in conn.execute("PRAGMA table_info(items)")}
    if "content_sha256" not in cols:
        conn.execute("ALTER TABLE items ADD COLUMN content_sha256 TEXT")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS memory_versions (
            version_id   TEXT PRIMARY KEY,
            node_id      TEXT NOT NULL,
            operation    TEXT NOT NULL,
            actor        TEXT,
            dream_run_id TEXT,
            prev_sha256  TEXT,
            next_sha256  TEXT,
            snapshot_json TEXT NOT NULL,
            rationale    TEXT,
            created_at   TEXT NOT NULL
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS memory_versions_node ON memory_versions(node_id, created_at)")
    # Backfill: every pre-existing row gets the hash of the content it already holds. Rows whose
    # content is NULL cannot exist (the schema forbids it), but a corrupt one is skipped rather than
    # failing the whole migration.
    rows = conn.execute(
        "SELECT id, content, content_sha256 FROM items WHERE content_sha256 IS NULL").fetchall()
    for r in rows:
        if r["content"] is None:
            continue
        conn.execute("UPDATE items SET content_sha256=? WHERE id=?",
                     (hashlib.sha256(r["content"].encode()).hexdigest(), r["id"]))
    # The first version row for everything that predates the trail, so `history` is complete rather
    # than starting at the migration. operation='create' and prev NULL say "this is where it began".
    have = {r[0] for r in conn.execute("SELECT DISTINCT node_id FROM memory_versions")}
    for r in conn.execute(
            "SELECT id, content_sha256, provenance, valid_from FROM items "
            "WHERE content_sha256 IS NOT NULL").fetchall():
        if r["id"] in have:
            continue
        conn.execute(
            "INSERT OR IGNORE INTO memory_versions (version_id, node_id, operation, actor, prev_sha256,"
            " next_sha256, snapshot_json, rationale, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
            (new_id("ver"), r["id"], "create", None, None, r["content_sha256"],
             '{"content": null}', "pre-0008 baseline", r["valid_from"] or now()))
