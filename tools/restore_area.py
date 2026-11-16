"""Restore the Area relations that Phase 4's property drops removed.

Regression background
---------------------
In this workspace the `Area` relation on Trajectory/Logbook/Synthesis was the
DUAL TWIN of Profile's legacy `Work`/`Logs`/`Knowledge` properties (one
relation, two names; the Profile side had been renamed, the other side had not).
Deleting those Profile properties therefore deleted the Area property in the
other three databases - and with it ~6,085 populated values.

This recreates each Area property with its original dual pairing (which also
recreates the Profile twin) and re-applies the exact values recorded in
_kernel/plan.json, so the system returns to its verified Phase 3 state.
"""

from __future__ import annotations

import json
import os
import sys
import threading
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from notion_client import Checkpoint, LIMITER, patch, get  # noqa: E402

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
PLAN = os.path.join(ROOT, "_kernel", "plan.json")
CKPT = os.path.join(ROOT, "_kernel", "checkpoints", "restore_area.json")
PROFILE_DB = "38dc18ce-5aab-80ed-9946-ff7f7680a897"
PROFILE_DS = "38dc18ce-5aab-8017-a266-000bb4e8dc30"
# data source id -> the Profile-side twin it was originally dual-paired with
AREA_PROPERTY = {
    "38dc18ce-5aab-80a9-8913-000b1ef8286a": ("Trajectory", "Work"),
    "a1769af1-3ab6-4f77-bbd0-57f920c62311": ("Logbook", "Logs"),
    "2acc18ce-5aab-80e8-984d-000b92fd6b9c": ("Synthesis", "Knowledge"),
}


def ensure_property(dsid, label, twin):
    schema = get(f"/v1/data_sources/{dsid}")
    if "Area" in schema.get("properties", {}):
        print(f"  {label}.Area already present")
        return
    resp = patch(f"/v1/data_sources/{dsid}", {"properties": {"Area": {
        "relation": {"database_id": PROFILE_DB, "data_source_id": PROFILE_DS,
                     "type": "dual_property",
                     "dual_property": {"synced_property_name": twin}}}}})
    got = resp.get("properties", {}).get("Area", {})
    print(f"  {label}.Area recreated -> {json.dumps(got.get('relation', {}))[:150]}")


def main():
    with open(PLAN, encoding="utf-8") as fh:
        plan = json.load(fh)
    pages = [p for p in plan["pages"] if "Area" in p.get("props", {})]
    by_ds = {}
    for p in pages:
        by_ds.setdefault(p["db"], []).append(p)
    print(f"plan carries Area values for: "
          f"{ {k: len(v) for k, v in by_ds.items()} }")

    print("\n1. Recreate the Area properties")
    ds_for_db = {
        "Trajectory": "38dc18ce-5aab-80a9-8913-000b1ef8286a",
        "Logbook": "a1769af1-3ab6-4f77-bbd0-57f920c62311",
        "Synthesis": "2acc18ce-5aab-80e8-984d-000b92fd6b9c",
    }
    for db, (label, twin) in AREA_PROPERTY.items():
        ensure_property(db, label, twin)

    print("\n2. Re-apply the Area values")
    ckpt = Checkpoint(CKPT)
    todo = [p for p in pages if not ckpt.skip(p["id"])]
    print(f"  to patch: {len(todo)} (skipped {len(pages)-len(todo)})")
    state = {"n": 0, "failed": []}
    lock = threading.Lock()

    def work(p):
        try:
            patch(f"/v1/pages/{p['id']}", {"properties": {"Area": p["props"]["Area"]}})
            ckpt.mark(p["id"])
            with lock:
                state["n"] += 1
                if state["n"] % 500 == 0:
                    print(f"    ... {state['n']}/{len(todo)}", flush=True)
        except Exception as exc:  # noqa: BLE001
            ckpt.mark(p["id"], str(exc)[:200])
            with lock:
                state["failed"].append(p["id"])

    with ThreadPoolExecutor(max_workers=5) as pool:
        list(pool.map(work, todo))
    ckpt.flush()
    print(f"  patched={state['n']} failed={len(state['failed'])}")
    if state["failed"]:
        print("  failed:", state["failed"][:10])


if __name__ == "__main__":
    main()
