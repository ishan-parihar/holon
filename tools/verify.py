"""Phase 3 verification: re-query the live workspace and check every expectation.

This is the gate for Phase 4. It does not trust the plan - it re-reads Notion
and compares against the expectations recorded in _kernel/plan.json.
"""

import json
import os
import re
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from notion_client import query_data_source, plain_text  # noqa: E402

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
PLAN_PATH = os.path.join(ROOT, "_kernel", "plan.json")
OUT_PATH = os.path.join(ROOT, "_kernel", "verify.txt")

DS = {
    "Profile": "38dc18ce-5aab-8017-a266-000bb4e8dc30",
    "Trajectory": "38dc18ce-5aab-80a9-8913-000b1ef8286a",
    "Logbook": "a1769af1-3ab6-4f77-bbd0-57f920c62311",
    "Synthesis": "2acc18ce-5aab-80e8-984d-000b92fd6b9c",
    "Atlas": "581a7a3f-9068-4c8d-bd80-fce24ca83e21",
    "Cadence": "3f5d06e3-5f2b-42df-91c5-7c77ccff3cb9",
}
OUT = []
FAIL = []


def say(line=""):
    OUT.append(line)
    print(line)


def check(name, ok, detail=""):
    mark = "PASS" if ok else "FAIL"
    if not ok:
        FAIL.append(f"{name}: {detail}")
    say(f"  [{mark}] {name}" + (f" - {detail}" if detail else ""))


def fetch(label):
    rows = []
    for p in query_data_source(DS[label], page_size=100):
        props = p.get("properties", {})
        title = ""
        for pr in props.values():
            if pr.get("type") == "title":
                title = plain_text(pr.get("title"))
                break
        rows.append({"id": p["id"], "title": title, "props": props,
                     "archived": p.get("archived", False)})
    return rows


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
        return plain_text(pr.get("rich_text"))
    if t == "title":
        return plain_text(pr.get("title"))
    if t == "relation":
        return [r.get("id") for r in pr.get("relation", [])]
    return None


def dist(rows, prop, label):
    c = Counter()
    for r in rows:
        v = sv(r["props"], prop)
        if isinstance(v, list):
            v = ",".join(v) if v else None
        c[v if v not in (None, "") else "<empty>"] += 1
    say(f"      {label}.{prop}: {dict(c.most_common())}")
    return c


def main():
    with open(PLAN_PATH, encoding="utf-8") as fh:
        plan = json.load(fh)
    counts = {j: sum(v.values()) for j, v in plan["counts"].items()}

    data = {lab: fetch(lab) for lab in DS}
    say("=" * 78)
    say("PHASE 3 VERIFICATION - live re-query")
    say("=" * 78)
    for lab, rows in data.items():
        say(f"\n## {lab}: {len(rows)} rows")

    # ---------------- Logbook
    say("\n## Logbook checks")
    log = data["Logbook"]
    tc = dist(log, "Type", "Logbook")
    legacy = ["Financial", "Relational", "Subjective", "Systemic", "Strategic"]
    for v in legacy:
        check(f"Logbook.Type has 0 '{v}'", tc.get(v, 0) == 0, f"got {tc.get(v, 0)}")
    check("Logbook.Type has 0 empty", tc.get("<empty>", 0) == 0, f"got {tc.get('<empty>', 0)}")
    check("Logbook.Type 'Work' present", tc.get("Work", 0) >= 1, f"got {tc.get('Work', 0)}")
    ac = dist(log, "Access", "Logbook")
    check("Logbook.Access Sealed == planned",
          ac.get("Sealed", 0) == counts.get("logbook_seal", 0),
          f"live {ac.get('Sealed', 0)} vs plan {counts.get('logbook_seal', 0)}")
    kc = dist(log, "Key", "Logbook")
    check("Logbook.Key empty == 0", kc.get("<empty>", 0) == 0, f"got {kc.get('<empty>', 0)}")
    sc = dist(log, "Summary", "Logbook")
    empty_summary = sc.get("<empty>", 0)
    check("Logbook.Summary empty <= 40 (rows with no title and no content)",
          empty_summary <= 40, f"got {empty_summary}")
    dist(log, "Area", "Logbook")
    check("Logbook.Area populated", sum(1 for r in log if sv(r["props"], "Area")) >= 5300,
          f"{sum(1 for r in log if sv(r['props'], 'Area'))} rows")

    # ---------------- Trajectory
    say("\n## Trajectory checks")
    traj = data["Trajectory"]
    st = dist(traj, "Status", "Trajectory")
    for v in ["Cancelled", "Future", "Ideation"]:
        check(f"Trajectory.Status has 0 '{v}'", st.get(v, 0) == 0, f"got {st.get(v, 0)}")
    check("Trajectory.Status Dropped == 431 Cancelled + 77 contacts + 22 identity originals",
          st.get("Dropped", 0) == 530, f"got {st.get('Dropped', 0)}")
    pr = dist(traj, "Priority", "Trajectory")
    for v in ["Critical", "High", "Medium", "Low"]:
        check(f"Trajectory.Priority has 0 '{v}'", pr.get(v, 0) == 0, f"got {pr.get(v, 0)}")
    ty = dist(traj, "Type", "Trajectory")
    check("Trajectory.Type empty == 77 (the dropped Atlas entities carry no Trajectory type)",
          ty.get("<empty>", 0) == 77, f"got {ty.get('<empty>', 0)}")
    untyped_live = [r for r in traj if not sv(r["props"], "Type")
                    and sv(r["props"], "Status") != "Dropped"]
    check("every untyped Trajectory row is Dropped", not untyped_live,
          f"{len(untyped_live)} live untyped rows")
    untyped_nolink = [r for r in traj if not sv(r["props"], "Type")
                      and not sv(r["props"], "Involves")]
    check("every untyped Trajectory row links to its Atlas counterpart",
          not untyped_nolink, f"{len(untyped_nolink)} without an Involves link")
    ow = dist(traj, "Owner", "Trajectory")
    check("Trajectory.Owner populated (Me|Agent)",
          ow.get("<empty>", 0) == 0, f"empty {ow.get('<empty>', 0)}")
    check("Trajectory.Owner Agent count == 606 (forge+campaigns+compass)",
          ow.get("Agent", 0) == 606, f"got {ow.get('Agent', 0)}")
    tk = dist(traj, "Key", "Trajectory")
    check("Trajectory.Key empty == 0", tk.get("<empty>", 0) == 0, f"got {tk.get('<empty>', 0)}")
    ts = dist(traj, "Summary", "Trajectory")
    check("Trajectory.Summary empty == 0", ts.get("<empty>", 0) == 0, f"got {ts.get('<empty>', 0)}")
    svv = dist(traj, "Serves", "Trajectory")
    check("Trajectory.Serves populated == 17", svv.get("<empty>", 0) == len(traj) - 17,
          f"linked {len(traj) - svv.get('<empty>', 0)}")
    dist(traj, "Area", "Trajectory")
    inv = [r for r in traj if sv(r["props"], "Involves")]
    check("Trajectory.Involves populated on 77 dropped contact rows",
          len(inv) == 77, f"got {len(inv)}")

    # ---------------- Atlas
    say("\n## Atlas checks")
    atlas = data["Atlas"]
    at = dist(atlas, "Type", "Atlas")
    MISFILED = {"396c18ce-5aab-8135-883e-f62835d0b680", "396c18ce-5aab-81d1-a92b-f52d8dcd6447",
                "396c18ce-5aab-81ac-bf95-fc85fd9aedbe", "396c18ce-5aab-8131-a3ed-e1a37f2e7d8f",
                "396c18ce-5aab-81d1-8985-f410860ad432", "396c18ce-5aab-8191-8c13-ca81dbd46a49"}
    untyped_atlas = {r["id"] for r in atlas if not sv(r["props"], "Type")}
    check("Atlas untyped rows are only the 6 archived misfiled themes (pending approved removal)",
          untyped_atlas == MISFILED, f"{len(untyped_atlas)} untyped")
    check("Atlas.Person == 63", at.get("Person", 0) == 63, f"got {at.get('Person', 0)}")
    check("Atlas.Community == 14", at.get("Community", 0) == 14, f"got {at.get('Community', 0)}")
    ak = dist(atlas, "Key", "Atlas")
    check("Atlas.Key empty == 0", ak.get("<empty>", 0) == 0, f"got {ak.get('<empty>', 0)}")
    asm = dist(atlas, "Summary", "Atlas")
    check("Atlas.Summary empty == 0", asm.get("<empty>", 0) == 0, f"got {asm.get('<empty>', 0)}")
    nparents = sum(1 for r in atlas if sv(r["props"], "Parent"))
    nchild = sum(1 for r in atlas if sv(r["props"], "Children"))
    check("Atlas.Parent populated (hierarchy rebuilt)", nparents >= 20, f"got {nparents}")
    check("Atlas.Children populated (hierarchy rebuilt)", nchild >= 1, f"got {nchild}")
    invd = sum(1 for r in atlas if sv(r["props"], "Involved In"))
    check("Atlas.Involved In back-filled by the dual relation", invd >= 77, f"got {invd}")

    # ---------------- Profile
    say("\n## Profile checks")
    prof = data["Profile"]
    pt = Counter()
    for r in prof:
        for t in (sv(r["props"], "Type") or []):
            pt[t] += 1
    say(f"      Profile.Type: {dict(pt.most_common())}")
    check("Profile holds 41 rows (19 Area + 22 identity)", len(prof) == 41, f"got {len(prof)}")
    check("Profile has 19 Area rows", pt.get("Area", 0) == 19, f"got {pt.get('Area', 0)}")
    check("Profile has 19 Value rows", pt.get("Value", 0) == 19, f"got {pt.get('Value', 0)}")
    pk = dist(prof, "Key", "Profile")
    check("Profile.Key empty == 0", pk.get("<empty>", 0) == 0, f"got {pk.get('<empty>', 0)}")
    pst = dist(prof, "Status", "Profile")
    check("Profile.Status Draft == 19 (Areas await confirmation)", pst.get("Draft", 0) == 19,
          f"got {pst.get('Draft', 0)}")
    pkeys = {sv(r["props"], "Key") for r in prof}
    check("Profile keys unique", len(pkeys) == len(prof), f"{len(pkeys)} unique of {len(prof)}")

    # ---------------- Synthesis
    say("\n## Synthesis checks")
    syn = data["Synthesis"]
    stt = dist(syn, "Type", "Synthesis")
    check("Synthesis.Type empty == 0", stt.get("<empty>", 0) == 0, f"got {stt.get('<empty>', 0)}")
    check("Synthesis.Type Insight == 3", stt.get("Insight", 0) == 3, f"got {stt.get('Insight', 0)}")
    check("Synthesis.Type Reference == 261", stt.get("Reference", 0) == 261,
          f"got {stt.get('Reference', 0)}")
    spr = dist(syn, "Priority", "Synthesis")
    for v in ["Critical", "High", "Medium", "Low"]:
        check(f"Synthesis.Priority has 0 '{v}'", spr.get(v, 0) == 0, f"got {spr.get(v, 0)}")
    sk = dist(syn, "Key", "Synthesis")
    check("Synthesis.Key empty == 0", sk.get("<empty>", 0) == 0, f"got {sk.get('<empty>', 0)}")
    ssm = dist(syn, "Summary", "Synthesis")
    check("Synthesis.Summary empty == 0", ssm.get("<empty>", 0) == 0, f"got {ssm.get('<empty>', 0)}")

    # ---------------- Cadence untouched
    say("\n## Cadence checks")
    cad = data["Cadence"]
    ck = dist(cad, "Key", "Cadence")
    check("Cadence.Key empty == 0 (untouched)", ck.get("<empty>", 0) == 0,
          f"got {ck.get('<empty>', 0)}")
    check("Cadence row count == 70", len(cad) == 70, f"got {len(cad)}")

    # ---------------- relation integrity
    say("\n## Relation integrity")
    traj_by_id = {r["id"]: r for r in traj}
    atlas_ids = {r["id"] for r in atlas}
    broken_parent = 0
    broken_child = 0
    cross_ok = 0
    for r in traj:
        for pid in (sv(r["props"], "Parent") or []):
            if pid not in traj_by_id:
                broken_parent += 1
        for cid in (sv(r["props"], "Children") or []):
            if cid not in traj_by_id:
                broken_child += 1
    check("Trajectory.Parent all resolve to a live Trajectory page", broken_parent == 0,
          f"{broken_parent} dangling")
    check("Trajectory.Children all resolve to a live Trajectory page", broken_child == 0,
          f"{broken_child} dangling")
    for r in traj:
        for iid in (sv(r["props"], "Involves") or []):
            if iid in atlas_ids:
                cross_ok += 1
    check("Trajectory.Involves -> Atlas resolves", cross_ok == 77, f"got {cross_ok}")
    ap_ok = 0
    for r in atlas:
        for pid in (sv(r["props"], "Parent") or []):
            if pid in atlas_ids:
                ap_ok += 1
    check("Atlas.Parent -> Atlas resolves", ap_ok >= 20, f"got {ap_ok}")

    say("")
    say("=" * 78)
    if FAIL:
        say(f"VERIFICATION FAILED: {len(FAIL)} check(s)")
        for f in FAIL:
            say(f"  - {f}")
    else:
        say("VERIFICATION PASSED: every check green")
    say("=" * 78)

    with open(OUT_PATH, "w", encoding="utf-8") as fh:
        fh.write("\n".join(OUT) + "\n")
    print(f"\nreport -> {OUT_PATH}")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
