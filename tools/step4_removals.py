"""Step 4 of the Trajectory re-architecture: the removals, one guarded call each.

Three columns go. Nothing goes before its values are accounted for:

  System           -> 1,069 rows carried a writer; `Writer` now carries the same
                      463 human / 398 forge / 114 campaigns / 94 compass, and the
                      47 venture tags are already in `Area`. Checked row by row
                      before the drop.
  Progress         -> 29 manual values, dumped to _kernel/progress_retired.json
                      before the drop: 28 zeros and one 100 on a `SYNC-PROOF-TEST`
                      row. A computed percentage replaces the manual number.
  Logbook.Project  -> one-way and empty (0 of 7,984), superseded by the dual
                      `Logs` relation. Its twin is Trajectory.Logs.

The drop is `{"properties": {name: null}}`. It is a separate API call per
column, and each one is verified afterwards.
"""

from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from notion_client import get, patch, query_data_source, NotionError  # noqa: E402

DS = {
    "Trajectory": "38dc18ce-5aab-80a9-8913-000b1ef8286a",
    "Logbook": "a1769af1-3ab6-4f77-bbd0-57f920c62311",
}
ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
LOG = []


def log(msg):
    print(msg)
    LOG.append(str(msg))


def val(page, name):
    p = page.get("properties", {}).get(name)
    if not p:
        return None
    t = p.get("type")
    if t == "select":
        return (p.get("select") or {}).get("name")
    if t == "number":
        return p.get("number")
    if t == "title":
        return "".join(x.get("plain_text", "") for x in p.get("title", []))
    if t == "relation":
        return [r.get("id") for r in p.get("relation", [])]
    return None


def populated(ds, prop):
    n = 0
    for page in query_data_source(ds, page_size=100):
        v = val(page, prop)
        if v not in (None, "", [], {}):
            n += 1
    return n


def drop(ds, name):
    try:
        resp = patch(f"/v1/data_sources/{ds}", {"properties": {name: None}})
    except NotionError as exc:
        log(f"  [FAIL] drop {name}: {str(exc)[:250]}")
        return False
    absent = name not in resp.get("properties", {})
    log(f"  [drop] {name}: absent_after={absent}")
    return absent


def main():
    log("=== STEP 4 — removals, one guarded call each ===")
    traj = list(query_data_source(DS["Trajectory"], page_size=100))

    # ---- System -> Writer -----------------------------------------------------
    log("\n-- 1. System (its values now live in Writer, and the venture tags in Area) --")
    mismatches = []
    venture_no_area = []
    for p in traj:
        system = val(p, "System")
        writer = val(p, "Writer")
        if system in ("job-engine", "freelance-engine", "quant-finance",
                      "design-aesthetics", "relationship-intel", "research-engine"):
            if not (val(p, "Area") or []):
                venture_no_area.append((p["id"], system))
            continue
        expected = system if system is not None else None
        if writer != expected:
            mismatches.append((p["id"], system, writer))
    log(f"  rows whose Writer does not match System: {len(mismatches)}")
    for m in mismatches[:5]:
        log(f"    {m}")
    log(f"  venture-tagged rows with no Area: {len(venture_no_area)}")
    if mismatches or venture_no_area:
        log("  [REFUSE] the values are not all carried over; System stays")
    else:
        log(f"  System holds {populated(DS['Trajectory'], 'System')} values; all accounted for")
        drop(DS["Trajectory"], "System")

    # ---- Progress -------------------------------------------------------------
    log("\n-- 2. Progress (manual number, replaced by a computed percentage) --")
    prog = [{"id": p["id"], "title": val(p, "Name"), "type": val(p, "Type"),
             "status": val(p, "Status"), "progress": val(p, "Progress")}
            for p in traj if val(p, "Progress") is not None]
    with open(os.path.join(ROOT, "_kernel", "progress_retired.json"), "w", encoding="utf-8") as fh:
        json.dump(prog, fh, indent=1)
    values = sorted({x["progress"] for x in prog})
    log(f"  {len(prog)} rows carried a manual Progress; values: {values}")
    log(f"  dumped to _kernel/progress_retired.json")
    drop(DS["Trajectory"], "Progress")

    # ---- Logbook.Project ------------------------------------------------------
    log("\n-- 3. Logbook.Project (one-way, empty, superseded by the dual Logs) --")
    n = populated(DS["Logbook"], "Project")
    log(f"  rows holding Project: {n}")
    lb = get(f"/v1/data_sources/{DS['Logbook']}")["properties"]
    logs_prop = lb.get("Logs")
    log(f"  Logbook.Logs exists: {logs_prop is not None}")
    if logs_prop:
        rel = logs_prop["relation"]
        log(f"    target: {rel.get('data_source_id')} dual: {rel.get('dual_property', {}).get('synced_property_name')}")
    if n == 0 and logs_prop is not None:
        drop(DS["Logbook"], "Project")
    else:
        log("  [REFUSE] Project holds values, or Logs is missing")

    log("\n-- after --")
    for lab in ("Trajectory", "Logbook"):
        props = get(f"/v1/data_sources/{DS[lab]}")["properties"]
        log(f"  {lab}: {len(props)} properties -> {sorted(props)}")

    with open(os.path.join(ROOT, "_kernel", "step4_report.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(LOG) + "\n")
    log("\n=== STEP 4 DONE ===")


if __name__ == "__main__":
    main()
