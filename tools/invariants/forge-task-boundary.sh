#!/bin/sh
# AD-007: the forge's board and the kernel's work graph are different stores; a shared id is a defect.
# Both stores' paths derive from HOLON_HOME: a host path in this file is instance specifics in
# the distribution (AGENTS.md law 2, and `lint scrub.home` says so), which is the same
# reasoning `agent-reach.py` records at its top.
set -u
: "${HOLON_HOME:?forge-task-boundary: HOLON_HOME is not set, so the instance cannot be located}"
exec "${HOLON_PYTHON:-python3}" - <<'PY'
import os, sqlite3, sys
from urllib.parse import quote
H = os.environ["HOLON_HOME"]
FORGE = os.path.join(H, "capabilities", "strategy", "sub-systems", "trajectory", "data", "trajectory.db")
WORK = os.path.join(H, "execution", "runtime", "work.db")
try:
    f = sqlite3.connect(f"file:{quote(FORGE)}?mode=ro", uri=True)
    forge = {r[0] for r in f.execute("SELECT id FROM tasks WHERE kind='forge' OR kind IS NULL")}
except Exception:
    print("forge-task-boundary: the forge store is absent or unreadable (nothing to cross-check)"); sys.exit(0)
k = sqlite3.connect(f"file:{quote(WORK)}?mode=ro", uri=True)
work = {r[0] for r in k.execute("SELECT id FROM tasks WHERE kind='forge' OR kind IS NULL")}
both = forge & work
for i in list(both)[:5]: print("forge-task-boundary: a shared task id:", i)
print(f"forge-task-boundary: {'ok' if not both else str(len(both)) + ' shared id(s)'} (forge {len(forge)}, work {len(work)})")
sys.exit(1 if both else 0)
PY
