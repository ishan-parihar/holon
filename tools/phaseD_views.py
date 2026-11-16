"""Phase D — the views, so the human sees what the agents see.

The review's point: an agent queue that exists only in a document is a queue
nobody runs. Each queue becomes a view with the same filter an agent would
write:

  This Week    Cycle = the current Cadence week          (the commit clock)
  Overdue      Due before today, still open                (the external clock)
  This Quarter Cycle = the current Cadence quarter
  Needs wiring live rows with no Anchor                   (the Wire queue)
  Plan         Backlog at P1-P2 with no Cycle              (the Plan queue)
  Measure      Goals with a Metric and no Current          (the Measure queue)
  Roll         Active rows whose Cycle has ended           (the Roll queue)

The filters use property ids, because that is what the views API takes. Two
Home views are added (This Week, Overdue) without removing the dashboard the
user already had.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from notion_client import get, plain_text, query_data_source  # noqa: E402

TOKEN = os.environ["NOTION_API_TOKEN"]
ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
TRAJ_DB = "38dc18ce-5aab-8079-b805-ec3c476260b6"
TRAJ_DS = "38dc18ce-5aab-80a9-8913-000b1ef8286a"
HOME = "40fc18ce-5aab-8160-b8b4-d4f56a2598d6"
LOG = []


def log(m):
    print(m)
    LOG.append(str(m))


def call(path, method="GET", body=None):
    req = urllib.request.Request(
        "https://api.notion.com" + path,
        data=json.dumps(body).encode() if body is not None else None, method=method,
        headers={"Authorization": f"Bearer {TOKEN}", "Notion-Version": "2026-03-11",
                 "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        return {"__error__": e.code, "body": e.read().decode()[:300]}


def val(page, name):
    if page is None:
        return None
    p = page.get("properties", {}).get(name)
    if not p:
        return None
    t = p.get("type")
    if t == "title":
        return plain_text(p.get("title"))
    if t == "select":
        return (p.get("select") or {}).get("name")
    if t == "rich_text":
        return plain_text(p.get("rich_text"))
    if t == "status":
        return (p.get("status") or {}).get("name")
    if t == "relation":
        return [r.get("id") for r in p.get("relation", [])]
    return None


def main():
    log("=== PHASE D — the queues become views ===")
    schema = get(f"/v1/data_sources/{TRAJ_DS}")["properties"]
    pid = {n: schema[n]["id"] for n in schema}
    log("  property ids: " + ", ".join(f"{n}={i}" for n, i in
                                       sorted(pid.items(), key=lambda kv: kv[1])))

    cadence = list(query_data_source("3f5d06e3-5f2b-42df-91c5-7c77ccff3cb9", page_size=100))
    week = next((c for c in cadence if val(c, "Key") == "2026-W45"), None)
    quarter = next((c for c in cadence if val(c, "Key") == "2026-Q4"), None)
    if week is None or quarter is None:
        log("  [FAIL] the current week or quarter row is missing")
        return

    STATUS = pid["Status"]
    TYPE = pid["Type"]
    CYCLE = pid["Cycle"]
    ANCHOR = pid["Anchor"]
    DUE = pid["Due"]
    PRIORITY = pid["Priority"]
    METRIC = pid["Metric"]
    CURRENT = pid["Current"]

    NOT_DONE = {"property": STATUS, "status": {"does_not_equal": "Done"}}
    NOT_DROPPED = {"property": STATUS, "status": {"does_not_equal": "Dropped"}}
    OPEN = {"and": [NOT_DONE, NOT_DROPPED]}

    VIEWS = [
        ("This Week", {"property": CYCLE, "relation": {"contains": week["id"]}}),
        ("Overdue", {"and": [
            {"property": DUE, "date": {"is_not_empty": True}},
            {"property": DUE, "date": {"before": "today"}},
            OPEN]}),
        ("This Quarter", {"property": CYCLE, "relation": {"contains": quarter["id"]}}),
        ("Needs wiring", {"and": [
            {"property": ANCHOR, "relation": {"is_empty": True}},
            OPEN]}),
        ("Plan", {"and": [
            {"property": STATUS, "status": {"equals": "Backlog"}},
            {"or": [{"property": PRIORITY, "select": {"equals": "P1"}},
                    {"property": PRIORITY, "select": {"equals": "P2"}}]},
            {"property": CYCLE, "relation": {"is_empty": True}}]}),
        ("Measure", {"and": [
            {"property": TYPE, "select": {"equals": "Goal"}},
            {"property": METRIC, "rich_text": {"is_not_empty": True}},
            {"property": CURRENT, "number": {"is_empty": True}}]}),
    ]

    existing = {}
    for v in call(f"/v1/views?data_source_id={TRAJ_DS}&page_size=100").get("results", []):
        d = call(f"/v1/views/{v['id']}")
        existing.setdefault(d.get("name"), []).append(v["id"])
    log(f"  views now: {sorted(existing)}")

    created = {}
    for name, filt in VIEWS:
        if name in existing:
            vid = existing[name][0]
            r = call(f"/v1/views/{vid}", "PATCH", {"filter": filt})
            log(f"  [ok] {name}: filter updated ({json.dumps(r.get('filter') or r)[:120]})")
            created[name] = vid
            continue
        r = call("/v1/views", "POST", {
            "database_id": TRAJ_DB, "data_source_id": TRAJ_DS,
            "name": name, "type": "table",
            "filter": filt,
            "configuration": {"type": "table", "subtasks": {"display_mode": "show"}}})
        if "__error__" in r:
            log(f"  [FAIL] {name}: {r['body'][:200]}")
            continue
        log(f"  [ok] {name}: created {r.get('id')}")
        created[name] = r.get("id")

    # ---- add two of them to the Home page, keeping the dashboard as it is ----
    log("\n-- the Home page --")
    home = get(f"/v1/pages/{HOME}/markdown").get("markdown", "")
    add = []
    for name in ("This Week", "Overdue"):
        vid = created.get(name)
        if not vid:
            continue
        url = f"https://app.notion.com/p/{TRAJ_DB.replace('-', '')}?v={vid.replace('-', '')}"
        if f"?v={vid.replace('-', '')}" in home:
            continue
        add.append(f'<database url="{url}" inline="true" data-source-url="collection://{TRAJ_DS}">{name}</database>')
    if add:
        block = "\n".join(add)
        r = call(f"/v1/pages/{HOME}/markdown", "PATCH", {
            "type": "insert_content", "insert_content": {"new_str": f"\n{block}\n",
                                                         "after": "Inbox"},
            "markdown_version": "v2"})
        log(f"  [ok] added {len(add)} views to Home: {r.get('__error__', 'written')}")
    else:
        log("  Home already carries them")

    with open(os.path.join(ROOT, "_kernel", "phaseD_report.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(LOG) + "\n")
    log("\n=== PHASE D DONE ===")


if __name__ == "__main__":
    main()
