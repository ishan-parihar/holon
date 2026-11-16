"""Create the Areas database and move the Area dimension out of Profile.

v2 finding 5: Area is overloaded - the 19 Profile rows mix 5 life domains, 8
ventures and 6 misfiled themes - and because a relation inside Profile cannot be
restricted by Type, the Area picker lists every identity row. No existing
database can host it (see _kernel/v2_reconciliation.md section 0), so the
dimension gets its own database.

The Chair confirmed (2026-11-06): seed 13 rows, fold the 6 misfiled themes into
their parents, and repoint all ~6,085 Area relations from Profile to Areas.

Order matters, and every step is reversible until the last one:
  1. create the Areas database (additive - nothing points at it yet)
  2. seed the 13 rows
  3. create the four Area relations against Areas, under temporary names
  4. write every value into the new relations
  5. drop the old Area properties (this removes the Profile twins)
  6. trash the 19 Profile Area rows
"""

from __future__ import annotations

import json
import os
import sys
import threading
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from notion_client import (Checkpoint, get, patch, plain_text, post,  # noqa: E402
                           query_data_source, title_of)

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
CKPT = os.path.join(ROOT, "_kernel", "checkpoints", "v2_areas.json")
LIFEOS_TOGGLE = "26dc18ce-5aab-80ff-89ef-f879085450e1"
LIFEOS_HOME = "40fc18ce-5aab-8160-b8b4-d4f56a2598d6"
ARCHIVE_PAGE = "410c18ce-5aab-8193-b58a-ee7d74409281"

DS = {
    "Profile": "38dc18ce-5aab-8017-a266-000bb4e8dc30",
    "Trajectory": "38dc18ce-5aab-80a9-8913-000b1ef8286a",
    "Logbook": "a1769af1-3ab6-4f77-bbd0-57f920c62311",
    "Synthesis": "2acc18ce-5aab-80e8-984d-000b92fd6b9c",
    "Atlas": "581a7a3f-9068-4c8d-bd80-fce24ca83e21",
    "Cadence": "3f5d06e3-5f2b-42df-91c5-7c77ccff3cb9",
}
DB = {
    "Profile": "38dc18ce-5aab-80ed-9946-ff7f7680a897",
    "Trajectory": "38dc18ce-5aab-8079-b805-ec3c476260b6",
    "Logbook": "0baacff9-75c7-43b0-9449-efd5011c0afc",
    "Synthesis": "2acc18ce-5aab-80f8-b13b-f5e18b1b5272",
    "Atlas": "a624f4d9-7071-4366-9021-6f3f0cd50e04",
    "Cadence": "4f66d24d-000b-4e36-9f31-f2afc3cbd6d4",
}

# The 13 rows, and where the 19 Profile rows go. A folded theme is named by its
# parent; the first entry of each tuple is the row that carries the summary.
SEEDS = [
    ("Health", "Domain", ["Health"]),
    ("Finance", "Domain", ["Finance", "Capital & Leverage"]),
    ("Mind", "Domain", ["Mind", "Self-Mastery"]),
    ("Spirit", "Domain", ["Spirit"]),
    ("Relationships", "Domain", ["Relationships", "Relational Ecosystem",
                                 "Collective Development"]),
    ("Job Engine", "Venture", ["Job Engine"]),
    ("Freelance Engine", "Venture", ["Freelance Engine"]),
    ("Quant Finance", "Venture", ["Quant Finance"]),
    ("Design & Aesthetics", "Venture", ["Design & Aesthetics"]),
    ("Research Engine", "Venture", ["Research Engine", "Strategic Intelligence"]),
    ("AI Consulting", "Venture", ["AI Consulting"]),
    ("Content", "Venture", ["Content"]),
    ("LifeOS", "Venture", ["LifeOS", "Infrastructure Sovereignty"]),
]
# the four Area relations, and the reverse lens each carries on the Areas side
AREA_RELATIONS = [
    ("Trajectory", "Work"),
    ("Logbook", "Events"),
    ("Synthesis", "Knowledge"),
    ("Atlas", "Entities"),
]


def slug(name):
    out = []
    for ch in name.lower():
        if ch.isalnum():
            out.append(ch)
        elif out and out[-1] != "-":
            out.append("-")
    return "".join(out).strip("-")


def profile_area_rows():
    """The 19 Profile rows that carry Type=Area, with their properties."""
    out = []
    for page in query_data_source(DS["Profile"], page_size=100):
        prop = page.get("properties", {}).get("Type") or {}
        names = [o["name"] for o in prop.get("multi_select", [])]
        if "Area" not in names:
            continue
        out.append({
            "id": page["id"],
            "title": title_of(page),
            "summary": plain_text((page.get("properties", {}).get("Summary") or {})
                                   .get("rich_text", [])),
            "access": ((page.get("properties", {}).get("Access") or {})
                       .get("select") or {}).get("name"),
            "status": ((page.get("properties", {}).get("Status") or {})
                       .get("status") or {}).get("name"),
        })
    return out


def create_areas_database():
    """Create the database under the Life-OS Home page.

    A database can only be CREATED under a page or the workspace, and a block
    parent (the Life-OS toggle, where the other six live) is refused on create
    AND on move - only the Notion UI can mount a database under a toggle. The
    Home page is the dashboard, so Areas lands there.
    """
    body = {
        "parent": {"type": "page_id", "page_id": LIFEOS_HOME},
        "title": [{"type": "text", "text": {"content": "Areas"}}],
        "properties": {
            "Name": {"title": {}},
        },
    }
    resp = post("/v1/databases", body)
    db_id = resp["id"]
    ds_id = (resp.get("data_sources") or [{}])[0].get("id")
    print(f"  created database {db_id} data source {ds_id}")
    print(f"  parent: {json.dumps(resp.get('parent'))}")
    # the remaining properties live on the data source
    patch(f"/v1/data_sources/{ds_id}", {"properties": {
        "Type": {"select": {"options": [{"name": "Domain", "color": "blue"},
                                        {"name": "Venture", "color": "green"}]}},
        "Key": {"rich_text": {}},
        "Summary": {"rich_text": {}},
        "Status": {"status": {"options": [{"name": "Draft", "color": "gray"},
                                          {"name": "Active", "color": "green"},
                                          {"name": "Dormant", "color": "yellow"}]}},
        "Access": {"select": {"options": [{"name": "Shared", "color": "blue"},
                                          {"name": "Private", "color": "gray"},
                                          {"name": "Sealed", "color": "red"}]}},
    }})
    return db_id, ds_id


def seed_areas(ds_id, profile_rows, map_path):
    """Create the 13 rows and return {profile_area_id: new_area_id}.

    A row that already exists in Areas is reused rather than duplicated, so a
    killed run can be re-run.
    """
    by_title = {r["title"]: r for r in profile_rows}
    existing = {}
    for page in query_data_source(ds_id, page_size=100):
        existing[title_of(page)] = page["id"]
    mapping = {}
    created = {}
    for name, kind, sources in SEEDS:
        if name in existing:
            pid = existing[name]
            print(f"  {kind:8} {name:22} -> {pid}  (already present)")
        else:
            primary = by_title.get(sources[0], {})
            resp = post("/v1/pages", {
                "parent": {"type": "data_source_id", "data_source_id": ds_id},
                "properties": {
                    "Name": {"title": [{"type": "text", "text": {"content": name}}]},
                    "Type": {"select": {"name": kind}},
                    "Key": {"rich_text": [{"type": "text",
                                           "text": {"content": f"area-{slug(name)}"}}]},
                    "Summary": {"rich_text": [{"type": "text", "text": {
                        "content": (primary.get("summary") or
                                    f"{kind}: {name}.")[:200]}}]},
                    "Status": {"status": {"name": primary.get("status") or "Draft"}},
                    "Access": {"select": {"name": primary.get("access") or "Shared"}},
                }})
            pid = resp["id"]
            print(f"  {kind:8} {name:22} -> {pid}  (folds {len(sources)-1})")
        created[name] = pid
        for src in sources:
            row = by_title.get(src)
            if row:
                mapping[row["id"]] = pid
    with open(map_path, "w", encoding="utf-8") as fh:
        json.dump(mapping, fh, indent=1)
    return mapping, created


def current_area_values():
    """Every row that carries an Area value today, per database."""
    out = {}
    for label in ("Trajectory", "Logbook", "Synthesis"):
        pairs = []
        for page in query_data_source(DS[label], page_size=100):
            rel = (page.get("properties", {}).get("Area") or {}).get("relation") or []
            for r in rel:
                pairs.append((page["id"], r["id"]))
        out[label] = pairs
        print(f"  {label}: {len(pairs)} Area values")
    return out


def swap_area_relation(label, areas_db, areas_ds, twin, mapping, values):
    """Point this database's Area relation at the new Areas database.

    The relation's target cannot be changed in place, so the old property is
    renamed, a new one is created against Areas, every value is written into
    it, and only then is the old property dropped (which is what removes the
    Profile twin).
    """
    schema = get(f"/v1/data_sources/{DS[label]}").get("properties", {})
    if "Area" not in schema:
        print(f"  {label}: no Area property")
        return
    if schema["Area"].get("relation", {}).get("data_source_id") == areas_ds:
        print(f"  {label}: already points at Areas")
        return
    # 1. the old property steps aside
    patch(f"/v1/data_sources/{DS[label]}", {"properties": {"Area": {"name": "Area (legacy)"}}})
    # 2. the new one
    patch(f"/v1/data_sources/{DS[label]}", {"properties": {"Area": {
        "relation": {"database_id": areas_db, "data_source_id": areas_ds,
                     "type": "dual_property",
                     "dual_property": {"synced_property_name": twin}}}}})
    # 3. the values
    ckpt = Checkpoint(CKPT)
    done = {"n": 0, "failed": []}
    lock = threading.Lock()

    def work(pair):
        row_id, old_area = pair
        new_area = mapping.get(old_area)
        if not new_area:
            return
        if ckpt.skip(f"v:{label}:{row_id}"):
            return
        try:
            patch(f"/v1/pages/{row_id}", {"properties": {
                "Area": {"relation": [{"id": new_area}]}}})
            ckpt.mark(f"v:{label}:{row_id}")
            with lock:
                done["n"] += 1
                if done["n"] % 500 == 0:
                    print(f"    ... {label} {done['n']}/{len(values)}", flush=True)
        except Exception as exc:  # noqa: BLE001
            ckpt.mark(f"v:{label}:{row_id}", str(exc)[:200])
            with lock:
                done["failed"].append((row_id, str(exc)[:120]))

    with ThreadPoolExecutor(max_workers=5) as pool:
        list(pool.map(work, values))
    ckpt.flush()
    print(f"  {label}: {done['n']} values written, {len(done['failed'])} failed")
    for f in done["failed"][:5]:
        print("     FAILED:", f)
    if done["failed"]:
        raise RuntimeError(f"{label} still has {len(done['failed'])} unwritten values")
    # 4. the old property (and with it the Profile twin) goes
    patch(f"/v1/data_sources/{DS[label]}", {"properties": {"Area (legacy)": None}})
    print(f"  {label}: legacy Area property dropped")


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "plan"
    profile_rows = profile_area_rows()
    print(f"Profile Area rows: {len(profile_rows)}")
    mapping_path = os.path.join(ROOT, "_kernel", "areas_mapping.json")

    if mode == "plan":
        values = current_area_values()
        print("\ntotal Area values to move:",
              sum(len(v) for v in values.values()))
        print("\nseeds:")
        for name, kind, sources in SEEDS:
            print(f"  {kind:8} {name:22} <- {', '.join(sources)}")
        return

    # 1 + 2 - resumable: a re-run must not create a second Areas database
    state_path = os.path.join(ROOT, "_kernel", "areas_state.json")
    mapping_path = os.path.join(ROOT, "_kernel", "areas_mapping.json")
    if os.path.exists(state_path):
        state = json.load(open(state_path, encoding="utf-8"))
        areas_db, areas_ds = state["db_id"], state["ds_id"]
        print(f"  reusing Areas database {areas_db}")
        mapping, created = seed_areas(areas_ds, profile_rows, mapping_path)
    else:
        areas_db, areas_ds = create_areas_database()
        with open(state_path, "w", encoding="utf-8") as fh:
            json.dump({"db_id": areas_db, "ds_id": areas_ds}, fh, indent=1)
        mapping, created = seed_areas(areas_ds, profile_rows, mapping_path)
    print(f"  mapping written to {mapping_path}")

    # 3 + 4: the four relations and their values
    values = current_area_values()
    for label, twin in AREA_RELATIONS:
        if label == "Atlas":
            schema = get(f"/v1/data_sources/{DS[label]}").get("properties", {})
            if "Area" not in schema:
                patch(f"/v1/data_sources/{DS[label]}", {"properties": {"Area": {
                    "relation": {"database_id": areas_db, "data_source_id": areas_ds,
                                 "type": "dual_property",
                                 "dual_property": {"synced_property_name": twin}}}}})
                print(f"  Atlas: Area relation created (no values to move)")
            continue
        swap_area_relation(label, areas_db, areas_ds, twin, mapping, values.get(label, []))

    # 5: the Profile Area rows leave Profile
    print("\nretiring the 19 Profile Area rows")
    ckpt = Checkpoint(CKPT)
    for row in profile_rows:
        if ckpt.skip(f"t:{row['id']}"):
            continue
        patch(f"/v1/pages/{row['id']}", {"in_trash": True})
        ckpt.mark(f"t:{row['id']}")
    ckpt.flush()
    # the Area option itself goes from Profile's type scale
    profile_schema = get(f"/v1/data_sources/{DS['Profile']}")["properties"]["Type"]
    opts = [o for o in profile_schema["multi_select"]["options"]
            if o["name"] != "Area"]
    patch(f"/v1/data_sources/{DS['Profile']}", {
        "properties": {"Type": {"type": "multi_select",
                                "multi_select": {"options": opts}}}})
    live = get(f"/v1/data_sources/{DS['Profile']}")["properties"]["Type"]
    print(f"  Profile.Type options now: {[o['name'] for o in live['multi_select']['options']]}")


if __name__ == "__main__":
    main()
