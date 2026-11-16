"""Phase A2 + Phase B — finish the additive schema, then map the 13 Areas.

A2: descriptions for the five new columns, the native tree on the Goals and
    Hierarchy views, and a read-back that proves the This Week formula computes.

B:  the Charter map. Each Area names the standing outcome it serves, taken
    from the four outcome roots - the proposal published on the spec page:

      Finance, Job Engine, Quant Finance, Freelance Engine
          -> Get 10k Cashflow per month          (serves Survival)
      Content, AI Consulting, Research Engine, Design & Aesthetics
          -> Launch my personal brand, services and platform  (serves Sovereignty)
      LifeOS, Health, Mind, Spirit
          -> Reactivate my LifeOS                (serves LifeOS)
      Relationships
          -> Create an actual relationship with the audience  (serves Service)

    13 decisions instead of 110 guesses: a row with no Parent resolves its
    Anchor through its Area's Charter.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from notion_client import get, patch, query_data_source, plain_text, NotionError  # noqa: E402

TOKEN = os.environ["NOTION_API_TOKEN"]
ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
TRAJ_DS = "38dc18ce-5aab-80a9-8913-000b1ef8286a"
AREAS_DS = "822de34f-9d0f-417d-a1f6-91970e27251c"
LOG = []


def log(m):
    print(m)
    LOG.append(str(m))


def view_call(path, method="GET", body=None):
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
    if t == "rich_text":
        return plain_text(p.get("rich_text"))
    if t == "select":
        return (p.get("select") or {}).get("name")
    if t == "relation":
        return [r.get("id") for r in p.get("relation", [])]
    return None


DESCRIPTIONS = {
    TRAJ_DS: {
        "Anchor": ("The root Goal this row serves - why it exists. One read gives the Goal; "
                   "the Goal's Serves gives the Profile Value. Every live row resolves to an "
                   "Anchor. Set it when the row is shaped; re-anchor a subtree when its root "
                   "changes."),
        "Closed On": ("The date the row reached Done or Dropped. Set it at the moment of the "
                      "change, never afterwards. A row that predates this column keeps it empty."),
        "Measured On": ("The date the Goal's Current was last measured. It is what makes 'old' "
                        "in the Measure queue checkable."),
        "Cycle Key": ("The Key of the Cadence row this row is committed in, e.g. 2026-W45. A "
                      "rollup of Cycle - read it, never write it."),
        "This Week": ("True when the Cycle is the current ISO week. A formula, for the human's "
                      "views; agents read the stored Cycle."),
    },
    AREAS_DS: {
        "Charter": ("The standing outcome this Area serves: a Trajectory Goal. A row with no "
                    "Parent resolves its Anchor through here, so an Area with no Charter leaves "
                    "its standalone work unanchored."),
    },
}


def main():
    log("=== PHASE A2 — descriptions, views, formula read-back ===")

    log("\n-- descriptions for the new columns --")
    for ds, props in DESCRIPTIONS.items():
        schema = get(f"/v1/data_sources/{ds}")["properties"]
        for name, desc in props.items():
            prop = schema.get(name)
            if prop is None:
                log(f"  [MISS] {name}")
                continue
            kind = prop["type"]
            if kind == "date":
                cfg = {"date": {}}
            elif kind == "relation":
                cfg = {"relation": dict(prop["relation"])}
            elif kind == "rollup":
                cfg = {"rollup": dict(prop["rollup"])}
            elif kind == "formula":
                cfg = {"formula": dict(prop["formula"])}
            else:
                cfg = {kind: {}}
            cfg["description"] = desc
            try:
                patch(f"/v1/data_sources/{ds}", {"properties": {name: cfg}})
                log(f"  [ok] {name}")
            except NotionError as exc:
                log(f"  [FAIL] {name}: {str(exc)[:200]}")

    log("\n-- the native tree on the Goals and Hierarchy views --")
    views = view_call(f"/v1/views?data_source_id={TRAJ_DS}&page_size=100").get("results", [])
    for v in views:
        detail = view_call(f"/v1/views/{v['id']}")
        if detail.get("name") in ("Goals", "Hierarchy"):
            r = view_call(f"/v1/views/{v['id']}", "PATCH", {
                "configuration": {"type": "table", "subtasks": {"display_mode": "show"}}})
            log(f"  {detail['name']}: {json.dumps(r.get('configuration') or r)[:160]}")

    log("\n-- the formula, read back on real rows --")
    rows = list(query_data_source(TRAJ_DS, page_size=100))
    week = None
    other = None
    for p in rows:
        tw = p["properties"].get("This Week", {}).get("formula")
        if tw is None:
            continue
        val_now = tw.get("boolean") if isinstance(tw, dict) else tw
        cyc = val(p, "Cycle")
        if cyc and week is None:
            week = (val(p, "Name"), val_now, cyc)
        if not cyc and other is None:
            other = (val(p, "Name"), val_now)
        if week and other:
            break
    log(f"  a row with a Cycle:      {week}")
    log(f"  a row without a Cycle:   {other}")
    tw_vals = Counter()
    for p in rows:
        tw = p["properties"].get("This Week", {}).get("formula")
        if isinstance(tw, dict):
            tw_vals[str(tw.get("boolean"))] += 1
        elif tw is not None:
            tw_vals[str(tw)[:30]] += 1
    log(f"  This Week across the table: {dict(tw_vals)}")

    log("\n=== PHASE B — the Charter map (13 Areas) ===")
    areas = list(query_data_source(AREAS_DS, page_size=100))
    traj = list(query_data_source(TRAJ_DS, page_size=100))
    anchors = {}
    for p in traj:
        key = val(p, "Key") or ""
        if key in ("traj-get-10k-cashflow-per-month",
                   "traj-launch-my-personal-brand-services-and-platform",
                   "traj-reactivate-my-lifeos",
                   "traj-create-an-actual-relationship-with-the-audience-based-on"):
            anchors[key] = p
    CHARTER = {
        "area-finance": "traj-get-10k-cashflow-per-month",
        "area-job-engine": "traj-get-10k-cashflow-per-month",
        "area-quant-finance": "traj-get-10k-cashflow-per-month",
        "area-freelance-engine": "traj-get-10k-cashflow-per-month",
        "area-content": "traj-launch-my-personal-brand-services-and-platform",
        "area-ai-consulting": "traj-launch-my-personal-brand-services-and-platform",
        "area-research-engine": "traj-launch-my-personal-brand-services-and-platform",
        "area-design-aesthetics": "traj-launch-my-personal-brand-services-and-platform",
        "area-lifeos": "traj-reactivate-my-lifeos",
        "area-health": "traj-reactivate-my-lifeos",
        "area-mind": "traj-reactivate-my-lifeos",
        "area-spirit": "traj-reactivate-my-lifeos",
        "area-relationships": "traj-create-an-actual-relationship-with-the-audience-based-on",
    }
    written = 0
    for a in areas:
        key = val(a, "Key") or ""
        target = anchors.get(CHARTER.get(key, ""))
        if target is None:
            log(f"  [MISS] {key!r}: no anchor goal")
            continue
        try:
            patch(f"/v1/pages/{a['id']}", {"properties": {
                "Charter": {"relation": [{"id": target["id"]}]}}})
            written += 1
            log(f"  [ok] {val(a,'Name'):24} -> {val(target,'Name')}")
        except NotionError as exc:
            log(f"  [FAIL] {val(a,'Name')}: {str(exc)[:200]}")
    log(f"  areas chartered: {written}")

    with open(os.path.join(ROOT, "_kernel", "phaseAB_report.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(LOG) + "\n")
    log("\n=== PHASE A2 + B DONE ===")


if __name__ == "__main__":
    from collections import Counter
    main()
