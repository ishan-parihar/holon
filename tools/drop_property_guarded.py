"""Guarded property deletion.

The Phase 4 regression: `Profile.Logs`, `Profile.Work` and `Profile.Knowledge`
were the dual twins of `Logbook.Area`, `Trajectory.Area` and `Synthesis.Area` -
one relation under two names. Dropping the Profile side silently deleted the
Area property in the other three databases, and with it every populated value.

This guard refuses a drop whose twin holds data, unless the caller passes
--force and explicitly names what will be lost.
"""

from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from notion_client import get, patch, query_data_source  # noqa: E402

DS = {
    "Profile": "38dc18ce-5aab-8017-a266-000bb4e8dc30",
    "Trajectory": "38dc18ce-5aab-80a9-8913-000b1ef8286a",
    "Logbook": "a1769af1-3ab6-4f77-bbd0-57f920c62311",
    "Synthesis": "2acc18ce-5aab-80e8-984d-000b92fd6b9c",
    "Atlas": "581a7a3f-9068-4c8d-bd80-fce24ca83e21",
    "Cadence": "3f5d06e3-5f2b-42df-91c5-7c77ccff3cb9",
}


def populated_count(dsid, prop):
    n = 0
    for page in query_data_source(dsid, page_size=100):
        p = page.get("properties", {}).get(prop)
        if not p:
            continue
        t = p.get("type")
        if t == "relation" and p.get("relation"):
            n += 1
        elif t == "multi_select" and p.get("multi_select"):
            n += 1
        elif t in ("rich_text", "title") and p.get(t):
            n += 1
        elif t in ("select", "status") and p.get(t):
            n += 1
        elif t == "number" and p.get("number") is not None:
            n += 1
        elif t == "date" and p.get("date"):
            n += 1
        elif t == "checkbox" and p.get("checkbox") is not None:
            n += 1
    return n


def find_twin(prop_id):
    """Which (database, property) holds this property id?"""
    for label, dsid in DS.items():
        schema = get(f"/v1/data_sources/{dsid}")
        for name, p in schema.get("properties", {}).items():
            if p.get("id") == prop_id:
                return label, name
    return None, None


def guard(label, prop, force=False, dry_run=False):
    dsid = DS[label]
    schema = get(f"/v1/data_sources/{dsid}")
    p = schema.get("properties", {}).get(prop)
    if p is None:
        print(f"  [skip] {label}.{prop} already absent")
        return True
    own = populated_count(dsid, prop)
    twin_label = twin_prop = None
    twin_rows = 0
    rel = p.get("relation") or {}
    dual = rel.get("dual_property") or {}
    twin_id = dual.get("synced_property_id")
    if twin_id:
        twin_label, twin_prop = find_twin(twin_id)
        if twin_label:
            twin_rows = populated_count(DS[twin_label], twin_prop)
    if own:
        print(f"  [REFUSE] {label}.{prop} holds data on {own} rows")
        return False
    if twin_rows:
        msg = (f"{label}.{prop} is the dual twin of {twin_label}.{twin_prop}, "
               f"which holds data on {twin_rows} rows - dropping it would delete "
               f"the twin property AND those values")
        if not force:
            print(f"  [REFUSE] {msg}")
            return False
        print(f"  [FORCED] {msg}")
    if dry_run:
        print(f"  [dry-run] would drop {label}.{prop}")
        return True
    resp = patch(f"/v1/data_sources/{dsid}", {"properties": {prop: None}})
    absent = prop not in resp.get("properties", {})
    print(f"  [drop] {label}.{prop} absent_after={absent}")
    return absent


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", required=True)
    ap.add_argument("--prop", required=True)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    ok = guard(a.label, a.prop, a.force, a.dry_run)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
