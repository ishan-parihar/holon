"""Measurement pass 3: the facts the settle rule and the Metric assignment need.

Reads bodies only where a column alone is ambiguous:
  * every Active task's commitment signals (Due, Area, live parent, recurring title)
  * every Active Goal / Project / Campaign (cycle, parent, serves, area)
  * the 15 goals that carry a Target (what the number means)
  * the 5 Task->Task children (what would move into the parent's checklist)
  * the 29 rows carrying a manual Progress
"""

from __future__ import annotations

import json
import os
import re
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from notion_client import get, plain_text  # noqa: E402

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
OUTDIR = os.path.join(ROOT, "_kernel")
TODAY = "2026-11-07"
WEEK = "2026-W45"  # Nov 2 - Nov 8, 2026


def val(p, n):
    pr = p.get("properties", {}).get(n)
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
    if t == "multi_select":
        return [o.get("name") for o in pr.get("multi_select", [])]
    if t == "relation":
        return [r.get("id") for r in pr.get("relation", [])]
    if t == "number":
        return pr.get("number")
    if t == "date":
        return (pr.get("date") or {}).get("start")
    return None


def body(pid):
    """Page body as plain text lines."""
    try:
        b = get(f"/v1/blocks/{pid}/children?page_size=100")
    except Exception as exc:  # noqa: BLE001
        return [f"ERR {exc}"]
    lines = []
    for blk in b.get("results", []):
        t = blk.get("type")
        bodyobj = blk.get(t, {})
        rt = bodyobj.get("rich_text", [])
        s = plain_text(rt)
        if not s:
            continue
        if t == "to_do":
            mark = "x" if bodyobj.get("checked") else " "
            lines.append(f"[{'x' if mark == 'x' else ' '}] {s}")
        elif t in ("bulleted_list_item", "numbered_list_item"):
            lines.append(f"- {s}")
        elif t.startswith("heading"):
            lines.append(f"# {s}")
        else:
            lines.append(s)
    return lines


def main():
    cache = json.load(open(os.path.join(OUTDIR, "rows_cache.json"), encoding="utf-8"))
    tr = cache["Trajectory"]
    IDX = {p["id"]: p for p in tr}
    for lab, rows in cache.items():
        for p in rows:
            IDX.setdefault(p["id"], p)
    T = lambda i: (val(IDX[i], "Name") if i in IDX else f"?{i[:8]}")
    K = lambda i: (val(IDX[i], "Key") if i in IDX else None)
    WN = lambda i: next((l for l, r in cache.items() for x in r if x["id"] == i), "?")
    live = lambda p: val(p, "Status") != "Dropped"
    out = []
    w = out.append

    # ---------- Active tasks: commitment signals ----------
    w("=== 175 Active tasks — settle signals ===")
    at = [p for p in tr if val(p, "Status") == "Active" and val(p, "Type") == "Task"]
    cats = Counter()
    detail = []
    for p in at:
        name = val(p, "Name") or ""
        due = val(p, "Due")
        area = val(p, "Area") or []
        par = val(p, "Parent") or []
        par_live = bool(par) and par[0] in IDX and val(IDX[par[0]], "Status") not in ("Dropped",)
        par_done = bool(par) and par[0] in IDX and val(IDX[par[0]], "Status") == "Done"
        pri = val(p, "Priority")
        recurring = bool(re.match(r"^daily\b", name.strip(), re.I)) or "per day" in name.lower() or "daily" in name.lower()
        due_now = bool(due) and "2026-11-02" <= due <= "2026-11-15"
        due_past = bool(due) and due < "2026-11-02"
        shaped = bool(area) or bool(par)
        if recurring:
            cat = "WEEK:recurring"
        elif due_now:
            cat = "WEEK:due-now"
        elif pri == "P1" and area and par_live:
            cat = "WEEK:p1-live-parent+area"
        elif not shaped:
            cat = "INBOX:unshaped"
        else:
            cat = "BACKLOG:shaped-unscheduled"
        cats[cat] += 1
        detail.append((cat, name, pri, due, [T(a) for a in area],
                       T(par[0]) if par else None, par_live, par_done, p["id"],
                       val(p, "System"), val(p, "Owner")))
    for k, n in cats.most_common():
        w(f"    {k}: {n}")
    w("\n  --- WEEK candidates ---")
    for d in detail:
        if d[0].startswith("WEEK"):
            w(f"    {d[0]:30} {d[1][:60]!r} pri={d[2]} due={d[3]} area={d[4]} parent={d[5]!r} liveparent={d[6]}")
    w("\n  --- Active tasks whose parent is terminal (Dropped/Done) ---")
    n = 0
    for d in detail:
        if d[6] is False and d[5]:
            n += 1
            if n <= 40:
                w(f"    {d[1][:62]!r} parent={d[5]!r} parent_status={val(IDX[[k for k in IDX if IDX[k]['id']==[x for x in tr if val(x,'Name')==d[5]][0]['id']][0]],'Status') if False else ''}")
    w(f"    count: {n}")
    w("\n  --- Active tasks with a Due date ---")
    for d in detail:
        if d[3]:
            w(f"    {d[1][:64]!r} due={d[3]} pri={d[2]} cat={d[0]}")
    w("\n  --- Active tasks with NO Area and NO Parent (unshaped) ---")
    n = 0
    for d in detail:
        if d[0] == "INBOX:unshaped":
            n += 1
            w(f"    {d[1][:70]!r} pri={d[2]} sys={d[9]} owner={d[10]}")
    w(f"    count: {n}")

    # ---------- Active Goals / Projects / Campaigns ----------
    w("\n=== Active Goals / Projects / Campaigns ===")
    for t in ("Goal", "Project", "Campaign"):
        for p in tr:
            if val(p, "Status") == "Active" and val(p, "Type") == t:
                par = val(p, "Parent") or []
                w(f"  {t:9} {val(p,'Name')[:46]!r:50} cyc={[T(x) for x in (val(p,'Cycle') or [])]} "
                  f"parent={T(par[0]) if par else None!r} serves={[T(x) for x in (val(p,'Serves') or [])]} "
                  f"area={[T(x) for x in (val(p,'Area') or [])]} pri={val(p,'Priority')} "
                  f"target={val(p,'Target')} owner={val(p,'Owner')} sys={val(p,'System')}")

    # ---------- Goals without Cycle ----------
    w("\n=== Goals without a Cycle (all statuses) ===")
    for p in tr:
        if val(p, "Type") == "Goal" and not (val(p, "Cycle") or []):
            w(f"  {val(p,'Status'):8} {val(p,'Name')[:52]!r} key={val(p,'Key')!r} area={[T(x) for x in (val(p,'Area') or [])]}")

    # ---------- rows with no System ----------
    w("\n=== rows with System=None ===")
    for p in tr:
        if val(p, "System") is None:
            w(f"  {val(p,'Status'):8} {val(p,'Type')!s:8} {val(p,'Name')[:50]!r} owner={val(p,'Owner')} key={val(p,'Key')!r}")

    # ---------- the 15 Target goals, with bodies ----------
    w("\n=== Goals carrying a Target — body tells us what the number is ===")
    tg = [p for p in tr if val(p, "Type") == "Goal" and val(p, "Target") is not None]
    for p in tg:
        lines = body(p["id"])
        w(f"\n  GOAL {val(p,'Name')!r} target={val(p,'Target')} unit={val(p,'Unit')!r} "
          f"status={val(p,'Status')} area={[T(x) for x in (val(p,'Area') or [])]} key={val(p,'Key')!r}")
        w(f"      summary={val(p,'Summary')!r}")
        for line in lines[:18]:
            w(f"      | {line[:170]}")

    # ---------- the 5 Task->Task children ----------
    w("\n=== Task->Task children (would become parent checklists) ===")
    for p in tr:
        if val(p, "Type") != "Task" or not live(p):
            continue
        par = val(p, "Parent") or []
        if par and par[0] in IDX and val(IDX[par[0]], "Type") == "Task":
            w(f"\n  CHILD {val(p,'Name')!r} key={val(p,'Key')!r} status={val(p,'Status')}")
            w(f"      summary={val(p,'Summary')!r}")
            for line in body(p["id"])[:12]:
                w(f"      | {line[:170]}")
            w(f"  PARENT {val(IDX[par[0]],'Name')!r} key={val(IDX[par[0]],'Key')!r} status={val(IDX[par[0]],'Status')}")
            for line in body(par[0])[:14]:
                w(f"      | {line[:170]}")

    # ---------- 29 manual Progress rows ----------
    w("\n=== rows carrying a manual Progress ===")
    for p in tr:
        if val(p, "Progress") is not None:
            w(f"  {val(p,'Status'):8} {val(p,'Type')!s:8} {val(p,'Name')[:46]!r} progress={val(p,'Progress')} "
              f"target={val(p,'Target')} unit={val(p,'Unit')!r} status={val(p,'Status')}")

    with open(os.path.join(OUTDIR, "trajectory_settle.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
