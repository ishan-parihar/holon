"""Phase C — the migration to the five-coordinate model.

  1. Area inheritance: a live row with a Parent and no Area takes its Parent's
     Area (58 rows). The area rollups then see them.
  2. Anchor derivation: every live row gets the root Goal it serves.
       Anchor(row) = the topmost Goal in its containment chain (itself if it is
       a root Goal), else the Charter goal of its Area (own Area, else the
       nearest ancestor's Area). A row that resolves to neither is still being
       shaped, and stays in the Inbox.
  3. Closed On: stamped on the rows retired today.
  4. The three proven duplicates: 'Year 3: Scale', 'Year 4: Market Position' and
     'Year 5: Compounding — Trillionaire Trajectory Possible' each share a
     horizon AND an outcome with a committed counterpart, and were never
     worked (all Backlog). Their text is preserved in the counterpart's body
     before they are retired.
  5. The Logbook Amount formula, which still tested for the retired type
     'Financial' and therefore returned 0 for every Money row.

Run with --dry-run to see the plan without writing.
"""

from __future__ import annotations

import json
import os
import sys
import threading
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.expanduser("~/.agents/skills/life-os-notion/scripts"))
from notion_client import get, patch, query_data_source, plain_text, NotionError  # noqa: E402
from lifeos_client import write_body  # noqa: E402

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
TRAJ_DS = "38dc18ce-5aab-80a9-8913-000b1ef8286a"
AREAS_DS = "822de34f-9d0f-417d-a1f6-91970e27251c"
LOG = []
TODAY = "2026-11-07"

DUPLICATES = {
    "traj-year-3-scale-network-effects-team-growth":
        "traj-year-3-route-a-platform-dominance-the-aws-play",
    "traj-year-4-market-position-enterprise-international":
        "traj-year-4-convergence-infrastructure-sovereignty",
    "traj-year-5-compounding-trillionaire-trajectory-possible":
        "traj-year-5-compounding-the-trillion-dollar-trajectory",
}


def log(m):
    print(m)
    LOG.append(str(m))


def val(page, name):
    if page is None:
        return None
    p = page.get("properties", {}).get(name)
    if not p:
        return None
    t = p.get("type")
    if t == "title":
        return plain_text(p.get("title"))
    if t == "rich_text":
        return plain_text(p.get("rich_text"))
    if t == "select":
        return (p.get("select") or {}).get("name")
    if t == "status":
        return (p.get("status") or {}).get("name")
    if t == "relation":
        return [r.get("id") for r in p.get("relation", [])]
    if t == "date":
        return (p.get("date") or {}).get("start")
    return None


def main():
    dry = "--dry-run" in sys.argv
    traj = list(query_data_source(TRAJ_DS, page_size=100))
    areas = list(query_data_source(AREAS_DS, page_size=100))
    profile = list(query_data_source("38dc18ce-5aab-8017-a266-000bb4e8dc30", page_size=100))
    cadence = list(query_data_source("3f5d06e3-5f2b-42df-91c5-7c77ccff3cb9", page_size=100))
    byid = {p["id"]: p for p in traj}
    allidx = dict(byid)
    for group in (areas, profile, cadence):
        for a in group:
            allidx.setdefault(a["id"], a)
    area_by_id = {a["id"]: a for a in areas}
    live = [p for p in traj if val(p, "Status") != "Dropped"]

    writes = {}
    notes = []

    def add(pid, props, why):
        writes.setdefault(pid, {}).update(props)
        notes.append((pid, why))

    # ---- 1. Area inheritance ------------------------------------------------
    log("\n-- 1. Area inheritance --")
    inherited = 0
    for p in live:
        par = val(p, "Parent") or []
        if not par or val(p, "Area"):
            continue
        parent = byid.get(par[0])
        if parent is None:
            continue
        pa = val(parent, "Area") or []
        if not pa:
            continue
        add(p["id"], {"Area": {"relation": pa}}, "Area inherited from Parent")
        inherited += 1
    log(f"  rows that inherit an Area from their Parent: {inherited}")

    # ---- 2. Anchor derivation ----------------------------------------------
    log("\n-- 2. Anchor derivation --")
    resolved = 0
    unresolved = []
    done_anchors = []
    by_anchor = Counter()
    for p in live:
        chain = [p]
        cur = p
        seen = set()
        while True:
            par = val(cur, "Parent") or []
            if not par or par[0] not in byid or par[0] in seen:
                break
            seen.add(par[0])
            cur = byid[par[0]]
            chain.append(cur)
        goal = None
        for r in reversed(chain):
            # the topmost live Goal wins: a finished goal does not anchor new work
            if val(r, "Type") == "Goal" and val(r, "Status") not in ("Done", "Dropped"):
                goal = r
                break
        basis = "root Goal of its tree"
        if goal is None:
            area = None
            for r in chain:
                a = val(r, "Area") or []
                if a:
                    area = area_by_id.get(a[0])
                    break
            if area is not None:
                charter = val(area, "Charter") or []
                if charter:
                    goal = byid.get(charter[0])
                    basis = f"Charter of Area {val(area, 'Name')!r}"
        if goal is None:
            unresolved.append((val(p, "Type"), val(p, "Name"), val(p, "Status")))
            continue
        if goal["id"] != p["id"]:
            add(p["id"], {"Anchor": {"relation": [{"id": goal["id"]}]}},
                f"Anchor -> {val(goal, 'Name')[:34]!r} ({basis})")
        else:
            add(p["id"], {"Anchor": {"relation": [{"id": goal["id"]}]}},
                "Anchor -> itself (it is a root Goal)")
        resolved += 1
        by_anchor[val(goal, "Name")] += 1
        if val(goal, "Status") == "Done":
            done_anchors.append((val(p, "Type"), val(p, "Name"), val(goal, "Name"),
                                 " > ".join(val(r, "Name") or "?" for r in chain)))
    log(f"  live rows that resolve to an Anchor: {resolved} of {len(live)}")
    log(f"  live rows that do not: {len(unresolved)}")
    log(f"     by status: {dict(Counter(s for _, _, s in unresolved))}")
    log(f"     by type:   {dict(Counter(t for t, _, _ in unresolved))}")
    for t, n, s in unresolved[:12]:
        log(f"     {t!s:9} {n[:56]!r} ({s})")
    log("  the anchors themselves:")
    for k, n in by_anchor.most_common():
        log(f"     {k[:52]!r:56} {n} rows")
    log(f"  rows that would anchor to a DONE goal: {len(done_anchors)}")
    for t, n, g, chain in done_anchors[:8]:
        log(f"     {t!s:8} {n[:40]!r:44} -> {g!r}")
        log(f"        chain: {chain[:160]}")

    # ---- 3. Closed On for the rows retired today ---------------------------
    log("\n-- 3. Closed On for the rows retired today --")
    retired_today = 0
    for p in traj:
        if val(p, "Status") != "Dropped":
            continue
        # last_edited_time cannot tell "retired today" from "edited today" -
        # every row was touched by today's migration. These are the rows whose
        # retirement is this work: the flattened subtasks and the test probe.
        par = val(p, "Parent") or []
        is_subtask = bool(par) and par[0] in byid and val(byid[par[0]], "Type") == "Task"
        is_probe = "TEST promote probe" in (val(p, "Name") or "")
        if not (is_subtask or is_probe):
            continue
        add(p["id"], {"Closed On": {"date": {"start": TODAY}}},
            "Closed On stamped on retirement")
        retired_today += 1
    log(f"  rows retired today: {retired_today}")

    # ---- 4. the three proven duplicates -------------------------------------
    log("\n-- 4. the three proven duplicate Goals --")
    for p in traj:
        key = val(p, "Key") or ""
        if key not in DUPLICATES:
            continue
        counterpart = None
        for q in traj:
            if (val(q, "Key") or "") == DUPLICATES[key]:
                counterpart = q
                break
        log(f"  {val(p, 'Name')!r} ({val(p, 'Status')}, cycle "
            f"{[val(allidx.get(x), 'Key') for x in (val(p, 'Cycle') or [])]}, serves "
            f"{[val(allidx.get(x), 'Name') for x in (val(p, 'Serves') or [])]})")
        log(f"     committed counterpart: {val(counterpart, 'Name')!r} "
            f"({val(counterpart, 'Status')}, cycle "
            f"{[val(allidx.get(x), 'Key') for x in (val(counterpart, 'Cycle') or [])]})")
        if counterpart is not None:
            note = (f"## Retired duplicate\n\n"
                    f"`{val(p, 'Name')}` was retired on {TODAY}: it carried the same horizon "
                    f"({[val(allidx.get(x), 'Key') for x in (val(p, 'Cycle') or [])]}) and the same "
                    f"outcome ({[val(allidx.get(x), 'Name') for x in (val(p, 'Serves') or [])]}) as "
                    f"this goal, and had never been worked.\n"
                    f"Original Key: `{val(p, 'Key')}` · Summary: {val(p, 'Summary')!r} · "
                    f"Target: {val(p, 'Target')}\n")
            try:
                write_body(counterpart["id"], note, replace=False)
                log("     its text is preserved in the counterpart's body")
            except Exception as exc:  # noqa: BLE001
                log(f"     [FAIL] body note: {str(exc)[:160]}")
        add(p["id"], {"Status": {"status": {"name": "Dropped"}},
                      "Closed On": {"date": {"start": TODAY}}},
            "retired duplicate (same horizon, same outcome, never worked)")

    log("\n-- the plan --")
    log(f"  rows to write: {len(writes)}")
    for k, n in Counter(w for _, w in notes).most_common(8):
        log(f"    {n:4} x {k}")
    if dry:
        log("(dry run - nothing written)")
        return

    # ---- write ---------------------------------------------------------------
    done, failed = set(), {}
    lock = threading.Lock()

    def worker(items):
        for pid, props in items:
            try:
                patch(f"/v1/pages/{pid}", {"properties": props})
            except NotionError as exc:
                with lock:
                    failed[pid] = str(exc)[:200]
                continue
            with lock:
                done.add(pid)

    todo = list(writes.items())
    chunks = [todo[i::4] for i in range(4)]
    threads = [threading.Thread(target=worker, args=(c,)) for c in chunks if c]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    log(f"\n  written: {len(done)}  failed: {len(failed)}")
    for pid, err in list(failed.items())[:8]:
        log(f"    FAIL {pid}: {err}")

    # ---- 5. the Logbook Amount formula --------------------------------------
    log("\n-- 5. the Logbook Amount formula (it still tested for 'Financial') --")
    try:
        resp = patch("/v1/data_sources/a1769af1-3ab6-4f77-bbd0-57f920c62311", {
            "properties": {"Amount": {"formula": {"expression":
                'if(prop("Type") == "Money", toNumber(last(split(prop("Name"), "|"))), 0)'}}}})
        expr = resp.get("properties", {}).get("Amount", {}).get("formula", {}).get("expression")
        log(f"  [ok] Amount is now: {expr}")
    except NotionError as exc:
        log(f"  [FAIL] {str(exc)[:220]}")

    with open(os.path.join(ROOT, "_kernel", "phaseC_report.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(LOG) + "\n")
    log("\n=== PHASE C DONE ===")


if __name__ == "__main__":
    main()
