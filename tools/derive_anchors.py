"""Derive the Anchor of every live Trajectory row, and write the ones that moved.

The rule, unchanged from the pass that established it:

  1. the topmost Goal in the row's containment tree that is not Done or Dropped
     (a root Goal anchors to itself);
  2. otherwise the Charter of the row's Area — the standing outcome that Area serves;
  3. otherwise nothing: the row is not shaped yet and waits in the Needs wiring view.

The rule is **idempotent**, which is the property the axis spine relies on: re-parenting a
milestone root under its axis Goal moves every row beneath it without a single hand-written
anchor. Four Parent edits moved the 379 rows that hang below those roots.

    python3 tools/derive_anchors.py --dry-run
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import threading

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from notion_client import get, patch, query_data_source, plain_text, NotionError  # noqa: E402

TRAJ_DS = "38dc18ce-5aab-80a9-8913-000b1ef8286a"
AREAS_DS = "822de34f-9d0f-417d-a1f6-91970e27251c"


def val(p, n):
    pr = (p or {}).get("properties", {}).get(n)
    if not pr:
        return None
    t = pr.get("type")
    if t == "title":
        return plain_text(pr.get("title"))
    if t == "rich_text":
        return plain_text(pr.get("rich_text"))
    if t == "select":
        return (pr.get("select") or {}).get("name")
    if t == "status":
        return (pr.get("status") or {}).get("name")
    if t == "relation":
        return [r.get("id") for r in pr.get("relation", [])]
    return None


def resolve(traj, areas):
    """The Anchor every live row should have, by id. A row with no anchor maps to None."""
    byid = {p["id"]: p for p in traj}
    area_by_id = {a["id"]: a for a in areas}
    out = {}
    for p in traj:
        if val(p, "Status") == "Dropped":
            continue
        chain, cur, seen = [p], p, set()
        while True:
            par = val(cur, "Parent") or []
            if not par or par[0] not in byid or par[0] in seen:
                break
            seen.add(par[0])
            cur = byid[par[0]]
            chain.append(cur)
        goal = None
        for r in reversed(chain):
            if val(r, "Type") == "Goal" and val(r, "Status") not in ("Done", "Dropped"):
                goal = r
                break
        if goal is None:
            for r in chain:
                a = val(r, "Area") or []
                if a and a[0] in area_by_id:
                    ch = val(area_by_id[a[0]], "Charter") or []
                    if ch and ch[0] in byid:
                        # The Area's charter is the standing outcome that Area serves — but a
                        # charter pointing at a MILESTONE would anchor its rows at the
                        # milestone, which is the short-sighted reading the axis spine exists
                        # to replace. So walk up the charter's own chain and take the topmost
                        # live Goal: the Charter keeps its granularity, the Anchor carries the
                        # big picture, and no Area has to be edited to get both.
                        cchain, cur, seen = [byid[ch[0]]], byid[ch[0]], set()
                        while True:
                            par = val(cur, "Parent") or []
                            if not par or par[0] not in byid or par[0] in seen:
                                break
                            seen.add(par[0])
                            cur = byid[par[0]]
                            cchain.append(cur)
                        for cr in reversed(cchain):
                            if val(cr, "Type") == "Goal" and val(cr, "Status") not in ("Done", "Dropped"):
                                goal = cr
                                break
                        if goal is None:
                            goal = byid[ch[0]]
                        break
        out[p["id"]] = goal["id"] if goal else None
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    traj = list(query_data_source(TRAJ_DS, page_size=100))
    areas = list(query_data_source(AREAS_DS, page_size=100))
    want = resolve(traj, areas)

    # Compare against what is stored, so a rerun writes only what actually moved. The earlier
    # version computed this with a nested `next(...)` inside a dict comprehension and then
    # wrote nothing: a "to write" count with a "written 0" result, because `done += 1` inside
    # a thread closure raised on the first item. Both are gone with this plain loop.
    todo = []
    for pid, g in want.items():
        if g is None:
            continue
        row = next((p for p in traj if p["id"] == pid), None)
        if row is None:
            continue
        if (val(row, "Anchor") or []) != [g]:
            todo.append((pid, g))

    from collections import Counter
    by_type = Counter(val(next(p for p in traj if p["id"] == pid), "Type") or "?"
                      for pid, _ in todo)
    print(f"  live rows: {len(want)} · to write: {len(todo)} · by type: {dict(by_type)}")

    if a.dry_run:
        return 0

    # Paced client, so four threads is about correctness of progress reporting, not speed:
    # the limiter serialises the calls anyway. One thread would do; four keeps a single
    # failed write from hiding behind a slow one.
    done, failed = 0, {}
    lock = threading.Lock()

    def worker(items):
        nonlocal done
        for pid, g in items:
            try:
                patch(f"/v1/pages/{pid}",
                      {"properties": {"Anchor": {"relation": [{"id": g}]}}})
                with lock:
                    done += 1
            except NotionError as e:
                with lock:
                    failed[pid] = str(e)[:160]

    todo_l = list(todo)
    threads = []
    for i in range(4):
        chunk = todo_l[i::4]
        if chunk:
            t = threading.Thread(target=worker, args=(chunk,))
            t.start()
            threads.append(t)
    for t in threads:
        t.join()

    print(f"  written {done} · failed {len(failed)}")
    for pid, e in list(failed.items())[:4]:
        print(f"    FAIL {pid}: {e}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
