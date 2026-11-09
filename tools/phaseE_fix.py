"""Phase E — the three things the verifier found, and the second Anchor pass.

1. The Cycle property's own description states the rule: a Cycle is never
   cleared on Done.
2. The Status property's own description states the API's limit: an agent
   writes Status=Inbox explicitly, because the default option is still Active
   and cannot be changed over the REST API.
3. A second Anchor pass. The first pass ran before the Area inheritance was
   applied, so 58 rows whose parent's Area arrived later had no Anchor to
   resolve. The rule is idempotent, so it is simply run again.
"""

from __future__ import annotations

import os
import sys
import threading
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from notion_client import get, patch, query_data_source, plain_text, NotionError  # noqa: E402

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
TRAJ_DS = "38dc18ce-5aab-80a9-8913-000b1ef8286a"
AREAS_DS = "822de34f-9d0f-417d-a1f6-91970e27251c"
LOG = []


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
    return None


CYCLE_DESC = ("The period this row is committed in. Goal = Year or Quarter; Project and "
              "Campaign = Quarter; Task and Content = Week. An Active row always carries one, "
              "and a Cycle is never cleared on Done - the history stays with the row.")
STATUS_DESC = ("How committed the row is: Inbox (captured) | Backlog (shaped, unscheduled) | "
               "Active (committed, carries a Cycle) | Paused (held) | Done | Dropped. The "
               "default option is still Active and cannot be set over the API, so an agent "
               "writes Status=Inbox explicitly.")


def main():
    log("=== PHASE E ===")
    schema = get(f"/v1/data_sources/{TRAJ_DS}")["properties"]
    for name, desc in (("Cycle", CYCLE_DESC), ("Status", STATUS_DESC)):
        prop = schema[name]
        cfg = {prop["type"]: dict(prop[prop["type"]])}
        cfg["description"] = desc
        try:
            patch(f"/v1/data_sources/{TRAJ_DS}", {"properties": {name: cfg}})
            log(f"  [ok] {name} description")
        except NotionError as exc:
            log(f"  [FAIL] {name}: {str(exc)[:200]}")

    log("\n-- the second Anchor pass --")
    traj = list(query_data_source(TRAJ_DS, page_size=100))
    areas = list(query_data_source(AREAS_DS, page_size=100))
    byid = {p["id"]: p for p in traj}
    area_by_id = {a["id"]: a for a in areas}
    live = [p for p in traj if val(p, "Status") != "Dropped"]
    writes = {}
    for p in live:
        chain = [p]
        cur, seen = p, set()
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
                        goal = byid[ch[0]]
                        break
        if goal is None:
            continue
        if (val(p, "Anchor") or []) != [goal["id"]]:
            writes[p["id"]] = {"Anchor": {"relation": [{"id": goal["id"]}]}}
    log(f"  rows whose Anchor changed: {len(writes)}")
    done, failed = set(), {}
    lock = threading.Lock()

    def worker(items):
        for pid, props in items:
            try:
                patch(f"/v1/pages/{pid}", {"properties": props})
            except NotionError as exc:
                with lock:
                    failed[pid] = str(exc)[:160]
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
    log(f"  written: {len(done)}  failed: {len(failed)}")
    for pid, err in list(failed.items())[:5]:
        log(f"    FAIL {pid}: {err}")

    with open(os.path.join(ROOT, "_kernel", "phaseE_report.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(LOG) + "\n")
    log("\n=== PHASE E DONE ===")


if __name__ == "__main__":
    main()
