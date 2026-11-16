#!/bin/sh
# AD-006: the project-memory store answers (single writer, one store, whole).
exec /home/ishanp/organism/mcp-venv/bin/python - <<'PY'
import sqlite3, sys
c = sqlite3.connect("file:/home/ishanp/holon/capabilities/memory/memory.db?mode=ro", uri=True)
integ = c.execute("PRAGMA integrity_check").fetchone()[0]
n = c.execute("SELECT count(*) FROM items").fetchone()[0]
print(f"memory-store: ok ({n} entries, integrity {integ})")
sys.exit(0 if integ == "ok" else 1)
PY
