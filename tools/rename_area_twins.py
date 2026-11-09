"""Retire the three ambiguous Profile property names that carry the Area dimension.

Phase 4 tried to drop Profile.Work / Logs / Knowledge as dead relations. They were
not dead: each is the *dual-property twin* of a live Area relation
(Trajectory.Area, Logbook.Area, Synthesis.Area). Dropping the Profile side deleted
the Area property on the other side and 6,085 values with it.

A Notion dual-property relation cannot have one side removed in isolation, so the
Profile side has to stay. What can be retired is its NAME: "Logs", "Work" and
"Knowledge" say nothing about the fact that these columns are the Area dimension's
counterpart. This renames them in place (the property id is preserved, so every
view filter, sort and group-by that binds by id keeps working) and then proves
that the relation still holds the same rows on both sides.
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from notion_client import get, patch, query_data_source  # noqa: E402

PROFILE_DS = "38dc18ce-5aab-8017-a266-000bb4e8dc30"
LOGBOOK_DS = "a1769af1-3ab6-4f77-bbd0-57f920c62311"
TRAJECTORY_DS = "38dc18ce-5aab-80a9-8913-000b1ef8286a"
SYNTHESIS_DS = "2acc18ce-5aab-80e8-984d-000b92fd6b9c"

RENAMES = {
    "Logs": "Logbook Entries",
    "Work": "Trajectory Items",
    "Knowledge": "Synthesis Notes",
}


def rel_values(dsid, prop):
    """Set of page ids referenced by a relation property, and the count of rows
    that carry at least one value."""
    holders = set()
    targets = set()
    for page in query_data_source(dsid, page_size=100):
        p = page.get("properties", {}).get(prop)
        if not p:
            continue
        ids = [r.get("id") for r in (p.get("relation") or []) if r.get("id")]
        if ids:
            holders.add(page["id"])
            targets.update(ids)
    return holders, targets


def main():
    schema = get(f"/v1/data_sources/{PROFILE_DS}")
    props = schema.get("properties", {})

    for old, new in RENAMES.items():
        if old not in props:
            if new in props:
                print(f"  {old} -> {new}: already renamed")
                continue
            print(f"  {old} -> {new}: REFUSED - {old!r} is not a property")
            continue
        if new in props:
            print(f"  {old} -> {new}: REFUSED - {new!r} already exists")
            continue
        resp = patch(f"/v1/data_sources/{PROFILE_DS}",
                     {"properties": {old: {"name": new}}})
        live = resp.get("properties", {})
        ok = new in live and old not in live
        print(f"  {old} -> {new}: {'renamed' if ok else 'FAILED'}; "
              f"live now has {new!r}: {new in live}, still has {old!r}: {old in live}")

    # Prove the relation still holds the same rows on both sides of the twin.
    print("\n  relation integrity (Profile side vs source side):")
    for profile_prop, dsid, source_prop in (
        ("Logbook Entries", LOGBOOK_DS, "Area"),
        ("Trajectory Items", TRAJECTORY_DS, "Area"),
        ("Synthesis Notes", SYNTHESIS_DS, "Area"),
    ):
        p_holders, p_targets = rel_values(PROFILE_DS, profile_prop)
        s_holders, s_targets = rel_values(dsid, source_prop)
        # Profile.Logbook Entries holds the Logbook rows that carry this area;
        # Logbook.Area holds the Profile(area) rows that each logbook row is in.
        # The two sets must be the same set of logbook page ids.
        match = p_targets == s_holders and p_holders == s_targets
        print(f"    {profile_prop} <-> {source_prop}: "
              f"profile {len(p_holders)} holders/{len(p_targets)} targets, "
              f"source {len(s_holders)} holders/{len(s_targets)} targets -> "
              f"{'MATCH' if match else 'MISMATCH'}")
        if not match:
            only_p = p_targets - s_holders
            only_s = s_holders - p_targets
            print(f"      only on profile side: {len(only_p)}; only on source side: {len(only_s)}")


if __name__ == "__main__":
    main()
