"""Final verification of the Life-OS workspace - the v2 architecture.

Re-reads the live workspace through the API and trusts nothing but what it
reads: the seven databases, their schemas, the Area dimension, the goal
horizons, the synthesis queue, the retired tier, the view health, and the
Notes Management content that was migrated.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from notion_client import get, plain_text, query_data_source  # noqa: E402

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
OUT_PATH = os.path.join(ROOT, "_kernel", "verify_final.txt")
TOKEN = os.environ.get("NOTION_API_TOKEN", "")
VIEWS_VERSION = "2026-03-11"

DS = {
    "Areas": "822de34f-9d0f-417d-a1f6-91970e27251c",
    "Profile": "38dc18ce-5aab-8017-a266-000bb4e8dc30",
    "Trajectory": "38dc18ce-5aab-80a9-8913-000b1ef8286a",
    "Logbook": "a1769af1-3ab6-4f77-bbd0-57f920c62311",
    "Synthesis": "2acc18ce-5aab-80e8-984d-000b92fd6b9c",
    "Atlas": "581a7a3f-9068-4c8d-bd80-fce24ca83e21",
    "Cadence": "3f5d06e3-5f2b-42df-91c5-7c77ccff3cb9",
    "Skills": "934915f2-3d88-4dce-b83c-9d3a57a7e62a",
}
DB = {
    "Areas": "7e744eab-3d08-4a4e-b0f6-f99de208103f",
    "Profile": "38dc18ce-5aab-80ed-9946-ff7f7680a897",
    "Trajectory": "38dc18ce-5aab-8079-b805-ec3c476260b6",
    "Logbook": "0baacff9-75c7-43b0-9449-efd5011c0afc",
    "Synthesis": "2acc18ce-5aab-80f8-b13b-f5e18b1b5272",
    "Atlas": "a624f4d9-7071-4366-9021-6f3f0cd50e04",
    "Cadence": "4f66d24d-000b-4e36-9f31-f2afc3cbd6d4",
    "Skills": "932367b0-bb6c-464e-9362-2e51644c908f",
}
ARCHIVE_PAGE = "410c18ce-5aab-8193-b58a-ee7d74409281"
AGENT_SPEC = "410c18ce-5aab-81fc-af85-ddc79be70419"
LIFEOS_HOME = "40fc18ce-5aab-8160-b8b4-d4f56a2598d6"

# the retired tier, all of it parked under the Archive page
ARCHIVED = {
    "State": "37ec18ce-5aab-81b4-a206-fc058e2504fa",
    "Days": "211c18ce-5aab-803b-b457-c84c338af597",
    "Weeks": "26cc18ce-5aab-80d9-b2c9-cb31aab19901",
    "Months": "265c18ce-5aab-8056-addc-e628611c30ba",
    "Quarters": "211c18ce-5aab-807f-9787-ede392ba27a6",
    "Years": "211c18ce-5aab-8025-85e2-d9a15ed7c137",
    "Activity Types": "211c18ce-5aab-8065-a9f3-db3e828e89e7",
    "Community": "211c18ce-5aab-80d0-97f6-cb948228d95e",
    "Notes Management": "36aec638-0cc9-4db8-b494-15b35b9dc45b",
}
RETIRED_PROPS = {
    "Profile": ["Category", "Target Value", "Current Value", "Informs Goal",
                "Closes Gap For", "Work", "Logs", "Knowledge", "Context YAML",
                "Archetype Role", "Complex", "Drive Activation", "Shadow Pattern"],
    # Trajectory.System was retired into Trajectory.Writer (1,069 rows), and
    # Trajectory.Progress into a computed percentage; Logbook.Project into the
    # dual Logs relation. The venture tags that shared System with the writers
    # were already in Area.
    "Trajectory": ["Generates Logs", "Context YAML", "End Date", "Output URL",
                   "Description", "System", "Progress", "Audience"],
    "Logbook": ["Source Project", "Content", "Context YAML", "Project"],
    "Synthesis": ["Spawns", "Revises", "Context YAML", "Priority", "Date",
                  "Capture Method"],
    "Atlas": ["Context YAML", "Agent Card", "Next Touch", "Account Type",
              "Balance", "Institution", "Last Interaction Sentiment",
              "Aspirational Drive", "Core Shadow", "Developmental Altitude",
              "Influence Toolkit", "Value Exchange Balance",
              "Engagement Blueprint", "Covenant", "Key Personal Intel"],
    "Cadence": ["Focus"],
}
# the retired values are retired in ONE database: Profile still has "Value",
# Atlas still has "Community", and so on. A view filter is only wrong when it
# names a value that its own database has retired.
RETIRED_VALUES = {
    ("Logbook", "Type"): {"Financial", "Relational", "Subjective", "Systemic",
                          "Strategic", "work"},
    ("Trajectory", "Status"): {"Ideation", "Future", "Cancelled"},
    ("Trajectory", "Type"): {"Annual-Goal", "Quarterly-Goal", "Milestone",
                             "Value", "Purpose", "Identity-Statement",
                             "Vision-Statement"},
    ("Trajectory", "Priority"): {"Critical", "High", "Medium", "Low", "None"},
    ("Atlas", "Type"): {"Account", "Financial-Account"},
    ("Synthesis", "Status"): {"💡 Identified", "✅ Activated", "🏆 Capitalized",
                              "🧊 Archived"},
}
LINES = []
FAIL = []


def say(line=""):
    LINES.append(line)
    print(line)


def check(name, ok, detail=""):
    if not ok:
        FAIL.append(f"{name}: {detail}")
    say(f"  [{'PASS' if ok else 'FAIL'}] {name}" + (f" - {detail}" if detail else ""))
    return ok


def sv(props, name):
    pr = props.get(name)
    if not pr:
        return None
    t = pr.get("type")
    if t == "select":
        s = pr.get("select")
        return s.get("name") if s else None
    if t == "status":
        s = pr.get("status")
        return s.get("name") if s else None
    if t == "multi_select":
        return [o.get("name") for o in pr.get("multi_select", [])]
    if t == "rich_text":
        return plain_text(pr.get("rich_text", []))
    if t == "relation":
        return [r.get("id") for r in pr.get("relation", [])]
    if t == "title":
        return plain_text(pr.get("title", []))
    return None


def views_call(path, method="GET", body=None):
    headers = {"Authorization": f"Bearer {TOKEN}", "Notion-Version": VIEWS_VERSION,
               "Content-Type": "application/json"}
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request("https://api.notion.com" + path, data=data,
                                 headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        return {"__err": json.loads(exc.read())}


def main():
    say("=" * 78)
    say("FINAL VERIFICATION - Life-OS v2 architecture")
    say("=" * 78)

    rows = {}
    schemas = {}
    for lab in DS:
        schemas[lab] = get(f"/v1/data_sources/{DS[lab]}").get("properties", {})
        got = []
        for p in query_data_source(DS[lab], page_size=100):
            got.append({"id": p["id"], "props": p.get("properties", {})})
        rows[lab] = got

    # ---------------- 1. the seven databases
    say("\n## 1. The eight databases")
    for lab in DS:
        check(f"{lab} is live", len(rows[lab]) > 0, f"{len(rows[lab])} rows")

    # ---------------- 2. the Area dimension
    say("\n## 2. The Area dimension")
    area_rows = rows["Areas"]
    kinds = Counter(sv(r["props"], "Type") for r in area_rows)
    check("Areas holds 13 rows", len(area_rows) == 13, str(len(area_rows)))
    check("Areas.Type == Domain x5 + Venture x8",
          kinds.get("Domain") == 5 and kinds.get("Venture") == 8, str(dict(kinds)))
    check("Areas carries the four reverse relations",
          all(p in schemas["Areas"] for p in ("Work", "Events", "Knowledge", "Entities")),
          str([p for p in ("Work", "Events", "Knowledge", "Entities")
               if p not in schemas["Areas"]]))
    check("Areas.Status options == Draft/Active/Dormant",
          [o["name"] for o in schemas["Areas"]["Status"]["status"]["options"]]
          == ["Draft", "Active", "Dormant"])
    for lab, expect in (("Trajectory", 838), ("Logbook", 5350), ("Synthesis", 0),
                        ("Atlas", 0)):
        rel = schemas[lab].get("Area", {}).get("relation", {})
        check(f"{lab}.Area points at Areas",
              rel.get("data_source_id") == DS["Areas"],
              rel.get("data_source_id", "missing"))
        n = sum(1 for r in rows[lab] if sv(r["props"], "Area"))
        check(f"{lab}.Area values == {expect}", n == expect, f"got {n}")
    prof_types = Counter()
    for r in rows["Profile"]:
        for t in (sv(r["props"], "Type") or []):
            prof_types[t] += 1
    check("Profile holds identity only (no Area rows)",
          prof_types.get("Area", 0) == 0 and len(rows["Profile"]) == 22,
          f"{len(rows['Profile'])} rows {dict(prof_types)}")

    # ---------------- 3. type ladders and retired values
    say("\n## 3. Type ladders")
    ladders = {
        ("Trajectory", "Type"): {"Goal", "Project", "Campaign", "Task", "Content"},
        ("Logbook", "Type"): {"Body", "Diet", "Mind", "Activity", "Work", "Money",
                              "Interaction", "System"},
        ("Synthesis", "Type"): {"Note", "Insight", "Reference"},
        ("Atlas", "Type"): {"Person", "Organization", "Community", "Place"},
        ("Cadence", "Type"): {"Week", "Month", "Quarter", "Year"},
        ("Skills", "Type"): {"Collection", "Skill", "Reference", "Script",
                             "Template", "Eval"},
    }
    for (lab, prop), want in ladders.items():
        schema = schemas[lab][prop]
        kind = schema.get("type")
        opts = {o["name"] for o in schema.get(kind, {}).get("options", [])}
        check(f"{lab}.Type == {sorted(want)}", opts == want, str(sorted(opts)))
    for (lab, prop), bad in RETIRED_VALUES.items():
        if prop not in schemas[lab]:
            continue
        c = Counter(sv(r["props"], prop) for r in rows[lab])
        offenders = {k: v for k, v in c.items() if k in bad}
        check(f"{lab}.{prop} has 0 retired values", not offenders, str(offenders))

    # ---------------- 3b. the skills database
    say("\n## 3b. The skills database")
    skill_rows = rows["Skills"]
    skill_kinds = Counter(sv(r["props"], "Type") for r in skill_rows)
    check("Skills holds a bundle of rows", len(skill_rows) >= 15, str(len(skill_rows)))
    check("Skills.Type == Collection/Skill/Reference/Script/Template/Eval",
          set(skill_kinds) <= {"Collection", "Skill", "Reference", "Script",
                               "Template", "Eval"}, str(dict(skill_kinds)))
    check("Skills.Status options == Draft/Testing/Active/Archived",
          [o["name"] for o in schemas["Skills"]["Status"]["status"]["options"]]
          == ["Draft", "Testing", "Active", "Archived"])
    check("Skills.Area -> Areas (dual: Areas.Skills)",
          schemas["Skills"].get("Area", {}).get("relation", {}).get(
              "data_source_id") == DS["Areas"]
          and "Skills" in schemas["Areas"])
    with_when = sum(1 for r in skill_rows if sv(r["props"], "When to use"))
    check("every skill states when to use it", with_when == len(skill_rows),
          f"{with_when}/{len(skill_rows)}")
    with_key = sum(1 for r in skill_rows if sv(r["props"], "Key"))
    check("every skill carries a key", with_key == len(skill_rows),
          f"{with_key}/{len(skill_rows)}")
    with_ops = sum(1 for r in skill_rows if sv(r["props"], "Operates On"))
    check("every skill names what it operates on", with_ops == len(skill_rows),
          f"{with_ops}/{len(skill_rows)}")
    # every bundle row but the root has a parent: a Reference, Script, Template
    # or Eval with no Parent is misfiled
    orphan = []
    for r in skill_rows:
        kind = sv(r["props"], "Type")
        if kind in ("Reference", "Script", "Template", "Eval") \
                and not sv(r["props"], "Parent"):
            orphan.append(sv(r["props"], "Key") or sv(r["props"], "Name"))
    check("no bundle row is an orphan", not orphan, str(orphan[:5]))
    # a Skill row carries the procedure in its body; a Reference, Script or
    # Eval points at a file through its Path
    skill_only = [r for r in skill_rows if sv(r["props"], "Type") == "Skill"]
    bodies = sum(1 for r in skill_only
                 if get(f"/v1/pages/{r['id']}/markdown").get("markdown", "").strip())
    check("every skill body carries the procedure", bodies == len(skill_only),
          f"{bodies}/{len(skill_only)}")
    pointed = [r for r in skill_rows if sv(r["props"], "Type") in
               ("Reference", "Script", "Eval") and not sv(r["props"], "Path")]
    check("every reference, script and eval names its path", not pointed,
          str([sv(r["props"], "Key") for r in pointed][:5]))

    # ---------------- 4. the synthesis queue
    say("\n## 4. The synthesis queue")
    opts = [o["name"] for o in schemas["Synthesis"]["Status"]["status"]["options"]]
    check("Synthesis.Status == Raw/Distilled/Applied/Archived",
          set(opts) == {"Raw", "Distilled", "Applied", "Archived"}, str(opts))
    c = Counter(sv(r["props"], "Status") for r in rows["Synthesis"])
    check("Synthesis rows are all in the queue", None not in c, str(dict(c)))
    check("Synthesis.Drives -> Trajectory exists",
          schemas["Synthesis"].get("Drives", {}).get("relation", {}).get(
              "data_source_id") == DS["Trajectory"])
    check("Synthesis has 365 rows", len(rows["Synthesis"]) == 365, str(len(rows["Synthesis"])))

    # ---------------- 5. goals and horizons
    say("\n## 5. Goals and horizons")
    goals = [r for r in rows["Trajectory"] if sv(r["props"], "Type") == "Goal"]
    with_cycle = [r for r in goals if sv(r["props"], "Cycle")]
    check("Trajectory has 44 Goals", len(goals) == 44, str(len(goals)))
    check("37 Goals carry a horizon", len(with_cycle) == 37, str(len(with_cycle)))
    horizon_types = Counter()
    cad = {p["id"]: p for p in rows["Cadence"]}
    for r in with_cycle:
        for cid in sv(r["props"], "Cycle"):
            if cid in cad:
                horizon_types[sv(cad[cid]["props"], "Type")] += 1
    check("every horizon is a Quarter or a Year",
          set(horizon_types) <= {"Quarter", "Year"}, str(dict(horizon_types)))
    years = [p for p in rows["Cadence"] if sv(p["props"], "Type") == "Year"]
    check("Cadence carries Year rows through 2037", len(years) == 12, f"{len(years)} year rows")

    # ---------------- 6. retired schema
    say("\n## 6. Retired schema")
    for lab, props in RETIRED_PROPS.items():
        present = [p for p in props if p in schemas[lab]]
        check(f"{lab} retired properties removed ({len(props)})", not present,
              str(present))
    check("Profile.Type options carry no Area",
          "Area" not in {o["name"] for o in
                         schemas["Profile"]["Type"]["multi_select"]["options"]})
    check("Profile.Type options == the 7 identity types",
          {o["name"] for o in schemas["Profile"]["Type"]["multi_select"]["options"]}
          == {"Purpose", "Identity", "Vision", "Value", "Principle", "Trait",
              "Pattern"})
    check("Atlas.Touch Every exists", "Touch Every" in schemas["Atlas"])
    check("Atlas.Reconnect By exists", "Reconnect By" in schemas["Atlas"])
    check("Trajectory.Due exists", "Due" in schemas["Trajectory"])
    check("Trajectory.Link exists", "Link" in schemas["Trajectory"])
    check("Cadence.Planned Work exists", "Planned Work" in schemas["Cadence"])
    check("Synthesis.Captured exists", "Captured" in schemas["Synthesis"])
    check("Synthesis.Source exists", "Source" in schemas["Synthesis"])
    check("Logbook.Project is gone (the dual Logs relation replaced it)",
          "Project" not in schemas["Logbook"])
    check("Trajectory.System is gone (Writer carries the writer)",
          "System" not in schemas["Trajectory"])
    check("Trajectory.Writer exists", "Writer" in schemas["Trajectory"])
    check("Trajectory.Metric exists", "Metric" in schemas["Trajectory"])
    check("Trajectory.Logs exists", "Logs" in schemas["Trajectory"])
    check("Trajectory.Anchor exists", "Anchor" in schemas["Trajectory"])
    check("Trajectory.Closed On exists", "Closed On" in schemas["Trajectory"])
    check("Trajectory.Measured On exists", "Measured On" in schemas["Trajectory"])
    check("Areas.Charter exists", "Charter" in schemas["Areas"])
    check("Trajectory.Audience is gone (it was empty on every row)",
          "Audience" not in schemas["Trajectory"])
    check("Trajectory.Progress is gone (a computed percentage replaced it)",
          "Progress" not in schemas["Trajectory"])

    # the text that used to sit in Logbook.Content and Trajectory.Description
    # is now in the page bodies
    ck = os.path.join(ROOT, "_kernel", "checkpoints", "content_to_body.json")
    if os.path.exists(ck):
        done = json.load(open(ck, encoding="utf-8")).get("done", [])
        sample = done[:12]
        bodies = [get(f"/v1/pages/{pid}/markdown").get("markdown", "") for pid in sample]
        check(f"the moved text is in the page bodies ({len(done)} rows moved)",
              all(b.strip() for b in bodies),
              f"{sum(1 for b in bodies if b.strip())}/{len(bodies)} non-empty")

    # ---------------- 7. the retired tier is parked
    say("\n## 7. The retired tier is parked")
    for name, db_id in ARCHIVED.items():
        db = get(f"/v1/databases/{db_id}")
        parent = db.get("parent", {})
        check(f"{name} is parked under the Archive page",
              parent.get("page_id") == ARCHIVE_PAGE, json.dumps(parent))

    # ---------------- 8. descriptions
    say("\n## 8. Every database states its own contract")
    for lab in DS:
        db = get(f"/v1/databases/{DB[lab]}")
        desc = plain_text(db.get("description"))
        check(f"{lab} description written", len(desc) > 400, f"{len(desc)} chars")

    # ---------------- 9. views
    say("\n## 9. View health")
    retired_by_db = {}
    for (lab, prop), vals in RETIRED_VALUES.items():
        retired_by_db.setdefault(lab, set()).update(vals)
    scanned = 0
    offenders = []
    new_views = {"Needs enrichment": 0, "Reconnect By due": 0}
    for lab in DS:
        bad_names = retired_by_db.get(lab, set())
        cursor = None
        view_ids = []
        while True:
            path = f"/v1/views?data_source_id={DS[lab]}&page_size=100"
            if cursor:
                path += f"&start_cursor={cursor}"
            resp = views_call(path)
            view_ids += [v["id"] for v in resp.get("results", [])]
            if not resp.get("has_more"):
                break
            cursor = resp.get("next_cursor")
        for vid in view_ids:
            v = views_call(f"/v1/views/{vid}")
            if "__err" in v:
                continue
            scanned += 1
            name = v.get("name")
            if name in new_views:
                new_views[name] += 1
            blob = json.dumps(v.get("filter")) + json.dumps(v.get("quick_filters"))
            for bad in bad_names:
                if bad in blob:
                    offenders.append((lab, name, bad))
    check("no view filter names a value its own database retired", not offenders,
          str(offenders[:6]))
    check("views scanned", scanned > 900, str(scanned))
    check("Logbook has a 'Needs enrichment' view", new_views["Needs enrichment"] >= 1)
    check("Atlas has a 'Reconnect By due' view", new_views["Reconnect By due"] >= 1)

    # ---------------- 10. the pages
    say("\n## 10. Pages")
    spec = get(f"/v1/pages/{AGENT_SPEC}/markdown")
    check("Agent Spec carries the v2 contract",
          "Areas" in spec.get("markdown", "") and "Three speeds" in spec.get("markdown", ""),
          f"{len(spec.get('markdown', ''))} chars")
    home = get(f"/v1/pages/{LIFEOS_HOME}")
    check("Life-OS Home is live", home.get("id") == LIFEOS_HOME)

    # ---------------- report
    say("\n" + "=" * 78)
    if FAIL:
        say(f"FINAL VERIFICATION FAILED: {len(FAIL)} check(s)")
        for f in FAIL:
            say(f"  - {f}")
    else:
        say("FINAL VERIFICATION PASSED: every check green")
    say("=" * 78)
    with open(OUT_PATH, "w", encoding="utf-8") as fh:
        fh.write("\n".join(LINES) + "\n")
    print(f"\nreport -> {OUT_PATH}")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
