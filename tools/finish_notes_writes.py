"""Finish the 21 body writes the interrupted run left open.

The full applier is re-runnable, but it re-derives the whole plan first and the
session interruption cost it its run. This takes the pending list as it stands
and writes only those, so the remainder finishes in one pass.
"""

from __future__ import annotations

import json
import os
import sys
import threading
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from notion_client import Checkpoint, patch  # noqa: E402
from apply_notes_migration import write_body  # noqa: E402

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
PENDING = os.path.join(ROOT, "_kernel", "notes_pending_writes.json")
CKPT = os.path.join(ROOT, "_kernel", "checkpoints", "notes_migration.json")


def main():
    with open(PENDING, encoding="utf-8") as fh:
        todo = json.load(fh)
    ckpt = Checkpoint(CKPT)
    ok = {"n": 0, "failed": []}
    lock = threading.Lock()

    def work(a):
        try:
            note = write_body(a["target"], a["notes_id"])
            ckpt.mark(f"w:{a['notes_id']}")
            with lock:
                ok["n"] += 1
                print(f"  {a['title'][:52]!r}: {note}", flush=True)
        except Exception as exc:  # noqa: BLE001
            ckpt.mark(f"w:{a['notes_id']}", str(exc)[:200])
            with lock:
                ok["failed"].append((a["notes_id"], str(exc)[:160]))

    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(work, todo))
    ckpt.flush()
    print(f"written={ok['n']} failed={len(ok['failed'])}")
    for f in ok["failed"]:
        print("   FAILED:", f)


if __name__ == "__main__":
    main()
