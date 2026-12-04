#!/bin/sh
# AD-006: the project-memory store answers (single writer, one store, whole).
# The store's path derives from HOLON_HOME: a host path in this file is instance specifics in
# the distribution (AGENTS.md law 2, and `lint scrub.home` says so), which is the same
# reasoning `agent-reach.py` records at its top.
set -u
: "${HOLON_HOME:?memory-store: HOLON_HOME is not set, so the instance cannot be located}"
exec "${HOLON_PYTHON:-python3}" - <<'PY'
import os, sqlite3, sys
from urllib.parse import quote
DB = os.path.join(os.environ["HOLON_HOME"], "capabilities", "memory", "memory.db")
c = sqlite3.connect(f"file:{quote(DB)}?mode=ro", uri=True)
integ = c.execute("PRAGMA integrity_check").fetchone()[0]
n = c.execute("SELECT count(*) FROM items").fetchone()[0]
print(f"memory-store: ok ({n} entries, integrity {integ})")
sys.exit(0 if integ == "ok" else 1)
PY
