"""Step 3 of the Trajectory re-architecture: the data moves.

Every move is counted first, and every count is printed before anything is
written. Nothing is deleted: a row that leaves the working set becomes Dropped,
which is how this workspace retires a row.

The moves:

  A. 23 severed Goals       -> Serves points at the Profile Value matched by Key,
                               Parent cleared. Where the row already had a
                               Serves, that link is kept.
  B. 12 Inbox roadmap Goals -> Backlog (shaped, not scheduled)
  C. 175 Active Tasks       -> settled by the stated rule:
                                 * this week  = a recurring daily commitment, or
                                                P1 with a live parent and an Area
                                 * Backlog    = shaped but not committed
                                 * Inbox      = neither Area nor Parent yet
                               20 + 124 + 31 = 175
  D. Active rows get a Cycle: Tasks/Content -> the current Week (2026-W45),
     Projects/Campaigns -> the current Quarter (2026-Q4), Goals without one ->
     the current Year (2026).
  E. 5 Task->Task children  -> their content moves into the parent's body as a
                               checklist, then the child row is retired.
  F. 6 rows naming a person -> Involves points at the Atlas row.
  G. 1 test probe           -> Dropped.

Run with --dry-run to print the plan without writing.
"""

from __future__ import annotations

import json
import os
import re
import sys
import threading
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.expanduser("~/.agents/skills/life-os-notion/scripts"))
from notion_client import get, patch, query_data_source, NotionError  # noqa: E402
from lifeos_client import write_body  # noqa: E402

TRAJ_DS = "38dc18ce-5aab-80a9-8913-000b1ef8286a"
PROFILE_DS = "38dc18ce-5aab-8017-a266-000bb4e8dc30"
ATLAS_DS = "581a7a3f-9068-4c8d-bd80-fce24ca83e21"
ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
CKPT = os.path.join(ROOT, "_kernel", "checkpoints", "step3_data.json")

WEEK = "40fc18ce-5aab-818d-867c-c70c37bc81ad"     # 2026-W45 (Nov 2 - Nov 8)
QUARTER = "40fc18ce-5aab-813c-8187-ebd3cb0d2da4"  # 2026-Q4
YEAR = "40fc18ce-5aab-8195-9343-ec234654e820"     # 2026
LOG = []


def log(msg):
    print(msg)
    LOG.append(str(msg))


def val(page, name):
    p = page.get("properties", {}).get(name)
    if not p:
        return None
    t = p.get("type")
    if t == "title":
        return "".join(x.get("plain_text", "") for x in p.get("title", []))
    if t == "rich_text":
        return "".join(x.get("plain_text", "") for x in p.get("rich_text", []))
    if t == "select":
        return (p.get("select") or {}).get("name")
    if t == "status":
        return (p.get("status") or {}).get("name")
    if t == "relation":
        return [r.get("id") for r in p.get("relation", [])]
    if t == "number":
        return p.get("number")
    if t == "date":
        return (p.get("date") or {}).get("start")
    return None


def recurring(name):
    n = (name or "").strip()
    return bool(re.match(r"^daily\b", n, re.I)) or "per day" in n.lower() or "daily" in n.lower()


def load_ckpt():
    if os.path.exists(CKPT):
        try:
            d = json.load(open(CKPT, encoding="utf-8"))
            return set(d.get("done", [])), dict(d.get("failed", {}))
        except (OSError, ValueError):
            pass
    return set(), {}


def save_ckpt(done, failed):
    os.makedirs(os.path.dirname(CKPT), exist_ok=True)
    tmp = CKPT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump({"done": sorted(done), "failed": failed}, fh, indent=1)
    os.replace(tmp, CKPT)


def append_blocks(page_id, blocks):
    if not blocks:
        return True
    try:
        patch(f"/v1/blocks/{page_id}/children", {"children": blocks})
        return True
    except NotionError as exc:
        log(f"  [FAIL] append to {page_id}: {str(exc)[:200]}")
        return False


def read_blocks(page_id):
    try:
        b = get(f"/v1/blocks/{page_id}/children?page_size=100")
        return b.get("results", [])
    except NotionError:
        return []


def to_do(text):
    return {"object": "block", "type": "to_do",
            "to_do": {"rich_text": [{"type": "text", "text": {"content": text}}],
                      "checked": False}}


def reappendable(block):
    t = block.get("type")
    payload = block.get(t)
    if not isinstance(payload, dict):
        return None
    out = {"object": "block", "type": t, t: dict(payload)}
    return out


def main():
    dry = "--dry-run" in sys.argv
    traj = list(query_data_source(TRAJ_DS, page_size=100))
    profile = list(query_data_source(PROFILE_DS, page_size=100))
    atlas = list(query_data_source(ATLAS_DS, page_size=100))
    byid = {p["id"]: p for p in traj}
    allidx = dict(byid)
    for p in profile:
        allidx.setdefault(p["id"], p)
    prof_by_key = {val(p, "Key"): p for p in profile if val(p, "Key")}
    atlas_by_name = {val(p, "Name"): p for p in atlas}
    log(f"Trajectory rows: {len(traj)}  Profile: {len(profile)}  Atlas: {len(atlas)}")

    writes = {}          # page id -> properties
    notes = []

    def add(pid, props, why):
        cur = writes.setdefault(pid, {})
        cur.update(props)
        notes.append((pid, why))

    live = lambda p: val(p, "Status") != "Dropped"

    # ---- A. the severed goals -------------------------------------------------
    log("\n-- A. severed goals: Serves -> Profile, Parent cleared --")
    severed = []
    for p in traj:
        if val(p, "Type") != "Goal" or not live(p):
            continue
        par = val(p, "Parent") or []
        if not par:
            continue
        parent = byid.get(par[0])
        if parent is None or val(parent, "Status") != "Dropped":
            continue
        pkey = val(parent, "Key") or ""
        target = prof_by_key.get(pkey)
        if target is None:
            log(f"  [SKIP] {val(p, 'Name')!r}: parent key {pkey!r} has no Profile row")
            continue
        props = {"Parent": {"relation": []}}
        if not (val(p, "Serves") or []):
            props["Serves"] = {"relation": [{"id": target["id"]}]}
            action = f"Serves<-{val(target,'Name')} (from {pkey}), Parent cleared"
        else:
            action = (f"Serves kept ({[val(allidx.get(x), 'Name') or x for x in (val(p,'Serves') or [])]}), "
                      f"Parent cleared (parent key was {pkey})")
        add(p["id"], props, action)
        severed.append((val(p, "Name"), action))
    for name, action in severed:
        log(f"  {name[:48]!r:52} {action}")
    log(f"  severed goals rewired: {len(severed)}")

    # ---- B. the Inbox roadmap goals ------------------------------------------
    log("\n-- B. Inbox roadmap goals -> Backlog --")
    inbox_goals = [p for p in traj if val(p, "Type") == "Goal" and val(p, "Status") == "Inbox"]
    for p in inbox_goals:
        add(p["id"], {"Status": {"status": {"name": "Backlog"}}},
            "Inbox roadmap goal -> Backlog")
    log(f"  moved: {len(inbox_goals)} -> {[val(p, 'Name')[:40] for p in inbox_goals]}")

    # ---- C. the Active tasks --------------------------------------------------
    log("\n-- C. 175 Active tasks settled --")
    cats = Counter()
    for p in traj:
        if val(p, "Status") != "Active" or val(p, "Type") != "Task":
            continue
        name = val(p, "Name") or ""
        area = val(p, "Area") or []
        par = val(p, "Parent") or []
        par_live = bool(par) and par[0] in byid and val(byid[par[0]], "Status") != "Dropped"
        pri = val(p, "Priority")
        if recurring(name):
            add(p["id"], {"Status": {"status": {"name": "Active"}},
                          "Cycle": {"relation": [{"id": WEEK}]}}, "Active + this week (recurring)")
            cats["week:recurring"] += 1
        elif pri == "P1" and area and par_live:
            add(p["id"], {"Status": {"status": {"name": "Active"}},
                          "Cycle": {"relation": [{"id": WEEK}]}}, "Active + this week (P1, live parent, area)")
            cats["week:p1-live-parent+area"] += 1
        elif area or par:
            add(p["id"], {"Status": {"status": {"name": "Backlog"}}}, "Active -> Backlog (shaped, unscheduled)")
            cats["backlog:shaped"] += 1
        else:
            add(p["id"], {"Status": {"status": {"name": "Inbox"}}}, "Active -> Inbox (no Area, no Parent)")
            cats["inbox:unshaped"] += 1
    for k, n in sorted(cats.items()):
        log(f"  {k}: {n}")
    log(f"  total: {sum(cats.values())}")

    # ---- D. a Cycle for every Active row -------------------------------------
    log("\n-- D. every Active row gets a Cycle --")
    d = Counter()
    for p in traj:
        if val(p, "Status") != "Active":
            continue
        typ = val(p, "Type")
        if typ in ("Task",):
            continue  # settled above
        if typ == "Content":
            name = val(p, "Name") or ""
            if "TEST promote probe" in name:
                add(p["id"], {"Status": {"status": {"name": "Dropped"}}},
                    "test probe -> Dropped")
                d["content:test-probe-dropped"] += 1
                continue
            add(p["id"], {"Cycle": {"relation": [{"id": WEEK}]}},
                "Active content -> this week (in production)")
            d["content:week"] += 1
        elif typ in ("Project", "Campaign"):
            add(p["id"], {"Cycle": {"relation": [{"id": QUARTER}]}},
                f"Active {typ.lower()} -> current quarter")
            d[f"{typ.lower()}:quarter"] += 1
        elif typ == "Goal":
            if val(p, "Cycle"):
                d["goal:already-has-a-cycle"] += 1
            else:
                add(p["id"], {"Cycle": {"relation": [{"id": YEAR}]}},
                    "Active goal without a cycle -> current year")
                d["goal:year"] += 1
    for k, n in sorted(d.items()):
        log(f"  {k}: {n}")

    # ---- F. Involves ----------------------------------------------------------
    log("\n-- F. rows that name an Atlas person -> Involves --")
    f = 0
    for p in traj:
        if not live(p):
            continue
        name = val(p, "Name") or ""
        hits = [a for n, a in atlas_by_name.items()
                if n and len(n) > 3 and n.lower() in name.lower()
                and val(a, "Type") == "Person"]
        if hits:
            add(p["id"], {"Involves": {"relation": [{"id": h["id"]} for h in hits]}},
                "Involves -> " + ", ".join(val(h, "Name") for h in hits))
            f += 1
            log(f"  {name[:52]!r} -> {[val(h, 'Name') for h in hits]}")
    log(f"  rows wired: {f}")

    log("\n-- plan --")
    log(f"  rows to write: {len(writes)}")
    for pid, why in notes[:0]:
        pass

    if dry:
        by_reason = Counter(w for _, w in notes)
        for k, n in by_reason.most_common():
            log(f"    {n:4} x {k}")
        log("(dry run - nothing written)")
        return

    # ---- write ----------------------------------------------------------------
    done, failed = load_ckpt()
    todo = [(pid, props) for pid, props in writes.items() if pid not in done]
    errors = dict(failed)
    lock = threading.Lock()

    def worker(items):
        for pid, props in items:
            try:
                patch(f"/v1/pages/{pid}", {"properties": props})
            except NotionError as exc:
                with lock:
                    errors[pid] = str(exc)[:200]
                continue
            with lock:
                done.add(pid)

    chunks = [todo[i::4] for i in range(4)]
    threads = [threading.Thread(target=worker, args=(c,)) for c in chunks if c]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    save_ckpt(done, errors)
    log(f"\n  written: {len(done)}  failed: {len(errors)}")
    for pid, err in list(errors.items())[:10]:
        log(f"    FAIL {pid}: {err}")

    # ---- E. flatten the subtasks (after the moves, so the bodies are current) -
    log("\n-- E. Task->Task children flattened into the parent's body --")
    live_by_id = {p["id"]: p for p in query_data_source(TRAJ_DS, page_size=100)}
    pairs = []
    for p in live_by_id.values():
        if val(p, "Type") != "Task" or val(p, "Status") == "Dropped":
            continue
        par = val(p, "Parent") or []
        if par and par[0] in live_by_id and val(live_by_id[par[0]], "Type") == "Task":
            pairs.append((p, live_by_id[par[0]]))
    # deepest first: a child that itself has children is flattened after them
    pairs.sort(key=lambda pair: len(val(pair[0], "Parent") or []) and 0 or 0)
    def depth(p):
        d = 0
        cur = p
        while True:
            par = val(cur, "Parent") or []
            if not par or par[0] not in live_by_id:
                return d
            cur = live_by_id[par[0]]
            d += 1
    pairs.sort(key=lambda pair: depth(pair[0]), reverse=True)
    for child, parent in pairs:
        blocks = [to_do(val(child, "Name") or val(child, "Key") or "subtask")]
        for blk in read_blocks(child["id"]):
            rb = reappendable(blk)
            if rb:
                blocks.append(rb)
        ok = append_blocks(parent["id"], blocks)
        try:
            patch(f"/v1/pages/{child['id']}", {"properties": {
                "Status": {"status": {"name": "Dropped"}}}})
        except NotionError as exc:
            log(f"  [FAIL] retire {val(child, 'Name')!r}: {str(exc)[:200]}")
            continue
        log(f"  {val(child, 'Name')[:46]!r} -> checklist in {val(parent, 'Name')[:34]!r} (append={ok})")

    with open(os.path.join(ROOT, "_kernel", "step3_report.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(LOG) + "\n")
    log("\n=== STEP 3 DONE ===")


if __name__ == "__main__":
    main()
