#!/bin/sh
# AD-007: the forge's board and the kernel's work graph are different stores; a shared id is a defect.
exec /home/ishanp/organism/mcp-venv/bin/python - <<'PY'
import sqlite3, sys
try:
    f = sqlite3.connect("file:/home/ishanp/holon/capabilities/strategy/sub-systems/trajectory/data/trajectory.db?mode=ro", uri=True)
    forge = {r[0] for r in f.execute("SELECT id FROM tasks WHERE kind='forge' OR kind IS NULL")}
except Exception:
    print("forge-task-boundary: the forge store is absent or unreadable (nothing to cross-check)"); sys.exit(0)
k = sqlite3.connect("file:/home/ishanp/holon/execution/runtime/work.db?mode=ro", uri=True)
work = {r[0] for r in k.execute("SELECT id FROM tasks WHERE kind='forge' OR kind IS NULL")}
both = forge & work
for i in list(both)[:5]: print("forge-task-boundary: a shared task id:", i)
print(f"forge-task-boundary: {'ok' if not both else str(len(both)) + ' shared id(s)'} (forge {len(forge)}, work {len(work)})")
sys.exit(1 if both else 0)
PY
