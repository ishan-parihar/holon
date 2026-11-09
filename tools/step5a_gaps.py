"""Step 5a — the three gaps the verification found, plus the two dead relation columns.

1. 'Q3 2028: IPO Preparation + Strategic Partnerships' is a top-level Goal with
   no Serves. It is the Q3 2028 quarter goal of the same series as Q1 2026 ...
   Q4 2028, every one of which is a child of 'Launch my personal brand, services
   and platform'. Parented there, it inherits the Value from the root Goal
   instead of carrying a second one.

2. Logbook.Involves (0 values) and Atlas.Subject Of (0 values) are two halves of
   nothing. The empty Atlas half goes first, then Logbook.Involves becomes the
   dual relation whose far side is Atlas.Subject Of.

3. Atlas.'Referenced In' (0 values) points at Synthesis, which has no twin
   property at all. Making it dual creates the missing Synthesis side.

Both relation changes are on empty columns, so there is no value to lose; the
order is still the safe one: drop the empty far side, then make the near side
dual, then verify.
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from notion_client import get, patch, query_data_source, NotionError  # noqa: E402

DS = {
    "Trajectory": "38dc18ce-5aab-80a9-8913-000b1ef8286a",
    "Logbook": "a1769af1-3ab6-4f77-bbd0-57f920c62311",
    "Atlas": "581a7a3f-9068-4c8d-bd80-fce24ca83e21",
    "Synthesis": "2acc18ce-5aab-80e8-984d-000b92fd6b9c",
}
DB = {
    "Logbook": "0baacff9-75c7-43b0-9449-efd5011c0afc",
    "Atlas": "a624f4d9-7071-4366-9021-6f3f0cd50e04",
    "Synthesis": "2acc18ce-5aab-80f8-b13b-f5e18b1b5272",
}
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
        return "".join(x.get("plain_text", "") for x in p.get("title", []))
    if t == "rich_text":
        return "".join(x.get("plain_text", "") for x in p.get("rich_text", []))
    if t == "select":
        return (p.get("select") or {}).get("name")
    if t == "relation":
        return [r.get("id") for r in p.get("relation", [])]
    return None


def main():
    log("=== STEP 5a — the gaps verification found ===")

    # 1. the Q3 2028 quarter goal
    log("\n-- 1. parent the one goal with no Value behind it --")
    traj = list(query_data_source(DS["Trajectory"], page_size=100))
    anchor = [p for p in traj
              if (val(p, "Key") or "") == "traj-launch-my-personal-brand-services-and-platform"]
    ipo = [p for p in traj
           if (val(p, "Key") or "") == "traj-q3-2028-ipo-preparation-strategic-partnerships"]
    if anchor and ipo:
        siblings = [val(p, "Name") for p in traj
                    if val(p, "Type") == "Goal" and (val(p, "Name") or "").startswith("Q")
                    and (val(p, "Parent") or [])]
        log(f"  anchor: {val(anchor[0], 'Name')!r}")
        log(f"  the Q-series siblings under it: {len(siblings)}")
        try:
            patch(f"/v1/pages/{ipo[0]['id']}", {"properties": {
                "Parent": {"relation": [{"id": anchor[0]["id"]}]}}})
            log(f"  Parent set on {val(ipo[0], 'Name')!r}")
        except NotionError as exc:
            log(f"  [FAIL] {str(exc)[:200]}")

    # 2. Logbook.Involves <-> Atlas.Subject Of
    log("\n-- 2. Logbook.Involves becomes dual with Atlas.Subject Of --")
    lb = get(f"/v1/data_sources/{DS['Logbook']}")["properties"]
    atlas = get(f"/v1/data_sources/{DS['Atlas']}")["properties"]
    n_lb = sum(1 for p in query_data_source(DS["Logbook"], page_size=100) if val(p, "Involves"))
    n_at = sum(1 for p in query_data_source(DS["Atlas"], page_size=100) if val(p, "Subject Of"))
    log(f"  Logbook.Involves holds {n_lb}; Atlas.Subject Of holds {n_at}")
    if n_lb == 0 and n_at == 0:
        try:
            patch(f"/v1/data_sources/{DS['Atlas']}", {"properties": {"Subject Of": None}})
            log("  dropped the empty Atlas.Subject Of")
        except NotionError as exc:
            log(f"  [FAIL] dropping Atlas.Subject Of: {str(exc)[:200]}")
        try:
            resp = patch(f"/v1/data_sources/{DS['Logbook']}", {"properties": {"Involves": {
                "relation": {"database_id": DB["Atlas"],
                             "data_source_id": DS["Atlas"],
                             "type": "dual_property",
                             "dual_property": {"synced_property_name": "Subject Of"}}}}})
            rel = resp.get("properties", {}).get("Involves", {}).get("relation", {})
            log(f"  Logbook.Involves now: {rel.get('type')} -> "
                f"{rel.get('dual_property', {}).get('synced_property_name')}")
        except NotionError as exc:
            log(f"  [FAIL] making Logbook.Involves dual: {str(exc)[:250]}")
    atlas = get(f"/v1/data_sources/{DS['Atlas']}")["properties"]
    log(f"  Atlas has 'Subject Of': {'Subject Of' in atlas}")
    if "Subject Of" in atlas:
        log(f"    {atlas['Subject Of']['relation']}")

    # 3. Atlas.'Referenced In' <-> Synthesis.'Referenced In'
    log("\n-- 3. Atlas.'Referenced In' becomes dual with a Synthesis side --")
    n_ri = sum(1 for p in query_data_source(DS["Atlas"], page_size=100) if val(p, "Referenced In"))
    syn = get(f"/v1/data_sources/{DS['Synthesis']}")["properties"]
    log(f"  Atlas.'Referenced In' holds {n_ri}; Synthesis has a twin: {'Referenced In' in syn}")
    if n_ri == 0 and "Referenced In" not in syn:
        try:
            resp = patch(f"/v1/data_sources/{DS['Atlas']}", {"properties": {"Referenced In": {
                "relation": {"database_id": DB["Synthesis"],
                             "data_source_id": DS["Synthesis"],
                             "type": "dual_property",
                             "dual_property": {"synced_property_name": "Referenced In"}}}}})
            rel = resp.get("properties", {}).get("Referenced In", {}).get("relation", {})
            log(f"  Atlas.'Referenced In' now: {rel.get('type')} -> "
                f"{rel.get('dual_property', {}).get('synced_property_name')}")
        except NotionError as exc:
            log(f"  [FAIL] making Atlas.'Referenced In' dual: {str(exc)[:250]}")
    syn = get(f"/v1/data_sources/{DS['Synthesis']}")["properties"]
    log(f"  Synthesis properties now: {sorted(syn)}")

    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..",
                           "_kernel", "step5a_report.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(LOG) + "\n")
    log("\n=== STEP 5a DONE ===")


if __name__ == "__main__":
    main()
