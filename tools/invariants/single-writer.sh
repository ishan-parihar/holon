#!/bin/sh
# AD: one writer owns the work store, and the store is whole.
# The store's path derives from HOLON_HOME: a host path in this file is instance specifics in
# the distribution (AGENTS.md law 2, and `lint scrub.home` says so), which is the same
# reasoning `agent-reach.py` records at its top.
set -u
: "${HOLON_HOME:?single-writer: HOLON_HOME is not set, so the instance cannot be located}"
exec "${HOLON_PYTHON:-python3}" - <<'PY'
import os, sqlite3, sys
from urllib.parse import quote
DB = os.path.join(os.environ["HOLON_HOME"], "execution", "runtime", "work.db")
c = sqlite3.connect(f"file:{quote(DB)}?mode=ro", uri=True)
integ = c.execute("PRAGMA integrity_check").fetchone()[0]
mode = c.execute("PRAGMA journal_mode").fetchone()[0]
fks = c.execute("PRAGMA foreign_key_check").fetchall()
if integ != "ok":
    print(f"single-writer: integrity_check = {integ}"); sys.exit(1)
if fks:
    print(f"single-writer: {len(fks)} foreign-key violations"); sys.exit(1)
print(f"single-writer: ok (integrity ok, journal {mode})")
PY
