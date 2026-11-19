"""Step 2 of the Trajectory re-architecture: additive only.

Nothing is removed and no existing value changes. It adds:

  * `Metric`   (rich_text)  - the Logbook Type:Subtype that measures a Goal
  * `Writer`   (select)     - who produced the row, carried over from System
  * `Logs`     (dual relation, Trajectory <-> Logbook) - the evidence a row carries

and writes the Metric + Unit on the goals that can honestly be measured.

`Writer` is populated by `tools/step2b_populate_writer.py`, which writes 1,069
rows and therefore runs on its own.
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.expanduser("~/.agents/skills/life-os-notion/scripts"))
from notion_client import get, patch, query_data_source, NotionError  # noqa: E402
from lifeos_client import write_body  # noqa: E402

DB = {
    "Logbook": "0baacff9-75c7-43b0-9449-efd5011c0afc",
    "Profile": "38dc18ce-5aab-80ed-9946-ff7f7680a897",
}
DS = {
    "Trajectory": "38dc18ce-5aab-80a9-8913-000b1ef8286a",
    "Logbook": "a1769af1-3ab6-4f77-bbd0-57f920c62311",
}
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
    if t == "number":
        return p.get("number")
    return None


def set_desc(ds, name, description):
    schema = get(f"/v1/data_sources/{ds}")["properties"]
    prop = schema.get(name)
    if prop is None:
        log(f"  [MISS] {name}")
        return False
    kind = prop["type"]
    if kind == "rich_text":
        cfg = {"rich_text": {}}
    elif kind == "select":
        cfg = {"type": "select", "select": {"options": [
            {"name": o["name"], "id": o["id"], "color": o["color"]}
            for o in prop["select"]["options"]]}}
    elif kind == "relation":
        cfg = {"relation": dict(prop["relation"])}
    else:
        cfg = {kind: {}}
    cfg["description"] = description
    try:
        patch(f"/v1/data_sources/{ds}", {"properties": {name: cfg}})
        return True
    except NotionError as exc:
        log(f"  [FAIL] {name}: {str(exc)[:220]}")
        return False


def main():
    log("=== STEP 2a — additive schema ===")

    log("\n-- add Metric, Writer, Logs --")
    try:
        resp = patch(f"/v1/data_sources/{DS['Trajectory']}", {"properties": {
            "Metric": {"rich_text": {}},
            "Writer": {"select": {"options": [
                {"name": "human", "color": "default"},
                {"name": "compass", "color": "blue"},
                {"name": "forge", "color": "orange"},
                {"name": "campaigns", "color": "pink"},
                {"name": "logbook", "color": "green"},
            ]}},
            "Logs": {"relation": {
                "database_id": DB["Logbook"],
                "data_source_id": DS["Logbook"],
                "type": "dual_property",
                "dual_property": {"synced_property_name": "Logs"}}},
        }})
        props = resp.get("properties", {})
        log(f"  added: {[n for n in ('Metric', 'Writer', 'Logs') if n in props]}")
        log(f"  Trajectory property count now: {len(props)}")
    except NotionError as exc:
        log(f"  [FAIL] adding properties: {str(exc)[:300]}")
        return

    log("\n-- the twin on the Logbook side --")
    lb = get(f"/v1/data_sources/{DS['Logbook']}")["properties"]
    log(f"  Logbook has 'Logs': {'Logs' in lb}")
    if "Logs" in lb:
        log(f"    twin: {json.dumps(lb['Logs'].get('relation')) if False else lb['Logs']['relation']}")
    log(f"  Logbook still has one-way 'Project': {'Project' in lb}")

    log("\n-- descriptions for the three new columns --")
    for name, desc in (
        ("Metric", "Goal only. The Logbook Type:Subtype that measures this goal, e.g. money:income, "
                   "interaction:connection, system:milestone. With the Cycle's dates it tells the weekly "
                   "review which events to aggregate into Current."),
        ("Writer", "Who produced the row: human, compass, forge, campaigns, logbook. Provenance only - it "
                   "is not an owner, and it does not name a venture (Area names the venture). Empty means "
                   "the writer is unknown."),
        ("Logs", "The Logbook events that evidence this row. One relation under two names: Logbook.Logs is "
                 "the same relation, seen from the event side."),
    ):
        log(f"  [{'ok' if set_desc(DS['Trajectory'], name, desc) else 'FAIL'}] {name}")

    log("\n-- Metric + Unit on the goals that can honestly be measured --")
    # key -> (metric, unit). A goal whose Target is a bare number with no
    # measurable meaning gets Unit=count and no Metric: it stays visible in the
    # queue that says "this goal needs a metric".
    MEASURED = {
        "traj-get-10k-cashflow-per-month": ("money:income", "INR"),
        "traj-create-an-actual-relationship-with-the-audience-based-on": ("interaction:connection", "count"),
        "traj-reactivate-my-lifeos": ("system:milestone", "count"),
    }
    COUNT_ONLY = {
        "traj-year-2-route-a-platform-traction-the-supercharger-networ",
        "traj-year-2-route-b-vertical-wedge-scale-the-model-s",
        "traj-year-2-route-c-strategic-capital-the-nasa-play",
        "traj-year-3-route-a-platform-dominance-the-aws-play",
        "traj-year-3-route-b-vertical-platform-the-salesforce-play",
        "traj-year-3-route-c-enterprise-expansion-the-palantir-play",
        "traj-year-4-convergence-infrastructure-sovereignty",
        "traj-year-5-compounding-the-trillion-dollar-trajectory",
        "traj-year-2-traction-survival-platform-adoption",
        "traj-year-3-scale-network-effects-team-growth",
        "traj-year-4-market-position-enterprise-international",
        "traj-year-5-compounding-trillionaire-trajectory-possible",
    }
    goals = [p for p in query_data_source(DS["Trajectory"], page_size=100)
             if val(p, "Type") == "Goal" and val(p, "Target") is not None]
    log(f"  goals carrying a Target: {len(goals)}")
    done = 0
    for g in goals:
        key = val(g, "Key") or ""
        if key in MEASURED:
            metric, unit = MEASURED[key]
        elif key in COUNT_ONLY:
            metric, unit = None, "count"
        else:
            log(f"  [SKIP] {key!r} target={val(g, 'Target')} - no measured meaning found")
            continue
        body = {"Unit": {"rich_text": [{"type": "text", "text": {"content": unit}}]}}
        if metric:
            body["Metric"] = {"rich_text": [{"type": "text", "text": {"content": metric}}]}
        try:
            patch(f"/v1/pages/{g['id']}", {"properties": body})
            done += 1
        except NotionError as exc:
            log(f"  [FAIL] {key}: {str(exc)[:200]}")
    log(f"  goals written: {done}")

    log("\n-- the one target whose unit is ambiguous --")
    cash = [g for g in goals if (val(g, "Key") or "") == "traj-get-10k-cashflow-per-month"]
    if cash:
        note = ("Target note: the title says 10k (10,000) but Target holds 10. "
                "Unit is set to INR, so read Target as 10,000 INR per month - confirm before trusting it.\n")
        try:
            write_body(cash[0]["id"], note, replace=False)
            log("  body note appended to 'Get 10k Cashflow per month'")
        except Exception as exc:  # noqa: BLE001
            log(f"  [FAIL] body note: {str(exc)[:200]}")

    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..",
                           "_kernel", "step2_report.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(LOG) + "\n")
    log("\n=== STEP 2a DONE ===")


if __name__ == "__main__":
    import json  # noqa: E402
    main()
