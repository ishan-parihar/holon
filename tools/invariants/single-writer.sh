#!/bin/sh
# AD: one writer owns the work store, and the store is whole.
set -u
exec /home/ishanp/organism/mcp-venv/bin/python - <<'PY'
import sqlite3, sys
c = sqlite3.connect("file:/home/ishanp/holon/execution/runtime/work.db?mode=ro", uri=True)
integ = c.execute("PRAGMA integrity_check").fetchone()[0]
mode = c.execute("PRAGMA journal_mode").fetchone()[0]
fks = c.execute("PRAGMA foreign_key_check").fetchall()
if integ != "ok":
    print(f"single-writer: integrity_check = {integ}"); sys.exit(1)
if fks:
    print(f"single-writer: {len(fks)} foreign-key violations"); sys.exit(1)
print(f"single-writer: ok (integrity ok, journal {mode})")
PY
