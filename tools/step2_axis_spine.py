"""Step 2 — the five axis Goals, and the additive Trajectory schema that holds them.

Nothing is removed and nothing is renamed in place. The Trajectory gains four properties
it did not have, the five axis Goals are created with the operator's telos sentence bound
to them, and the four milestone roots are re-parented under the axes they serve. The
Anchor derivation then re-points every row below them on its own: the rule ("topmost live
Goal in the containment tree") is unchanged, so four Parent writes move 379 anchors and
no anchor is written by hand.

    python3 tools/step2_axis_spine.py --dry-run
    python3 tools/step2_axis_spine.py
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import threading

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from notion_client import get, patch, post, query_data_source, plain_text, NotionError  # noqa: E402
sys.path.insert(0, os.path.expanduser("~/.agents/skills/life-os-notion/scripts"))

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
TRAJ_DS = "38dc18ce-5aab-80a9-8913-000b1ef8286a"
PROFILE_DS = "38dc18ce-5aab-8017-a266-000bb4e8dc30"
AXES_DS = "614af29d-49cd-4d87-9961-726491a15626"
STATE = os.path.join(ROOT, "_kernel", "stage_library_dbs.json")
REPORT = os.path.join(ROOT, "_kernel", "step2_report.txt")
LOG = []

# The five axes, and the milestone root each one serves. The statements are the operator's
# telos sentence decomposed; the mapping of lines to axes is the committed record in
# _kernel/five_axes.md, which the operator ratifies.
AXES = [
    ("axis-psychological", "Psychological",
     "Know myself as a developing system: what I feel, want, value and avoid, and how each "
     "of those changes shape. The highest stage is not a fixed self but a self that can "
     "revise its own centre of gravity on purpose.",
     "traj-reactivate-my-lifeos"),
    ("axis-spiritual", "Spiritual",
     "Contact with what the self is embedded in — meaning, states of consciousness, and the "
     "ground the other axes stand on. The highest stage is not an experience but a stable "
     "vantage.",
     None),
    ("axis-social", "Social",
     "Stand in real relationship with other people and with the collective — not as a "
     "position to hold but as a capacity to meet. The highest stage is participation in a "
     "whole one helps make legitimate.",
     "traj-launch-my-personal-brand-services-and-platform"),
    ("axis-resourcefulness", "Resourcefulness",
     "The capacity to acquire and use the means — money, tools, skills, systems — so that "
     "the mundane progressively stops being the constraint. The function is progressive "
     "freedom from the mundane: the means keep accumulating themselves, leaving more of my "
     "time and energy for what actually matters.",
     "traj-get-10k-cashflow-per-month"),
    ("axis-systemic", "Systemic",
     "Understand and act on the systems that govern how people live — economy, governance, "
     "justice, civilisation. This is the axis the telos's impact leg lands on, and it is "
     "the one with no milestone root in the Life-OS today.",
     None),
]


def log(m):
    print(m)
    LOG.append(str(m))


def val(p, n):
    pr = (p or {}).get("properties", {}).get(n)
    if not pr:
        return None
    t = pr.get("type")
    if t == "title":
        return plain_text(pr.get("title"))
    if t == "rich_text":
        return plain_text(pr.get("rich_text"))
    if t == "select":
        return (pr.get("select") or {}).get("name")
    if t == "status":
        return (pr.get("status") or {}).get("name")
    if t == "relation":
        return [r.get("id") for r in pr.get("relation", [])]
    if t == "number":
        return pr.get("number")
    return None


ADD = {
    # A relation target names BOTH its database and its data source: the same lesson the
    # views endpoint taught (`POST /v1/views` needs both), and omitting one fails with a
    # message that names neither.
    "Axis": {"relation": {"database_id": AXES_DS, "data_source_id": AXES_DS,
                          "type": "dual_property",
                          "dual_property": {"synced_property_name": "Strategic Rows"}}},
    "Stage Line": {"rich_text": {}},
    "Current Stage": {"number": {}},
    "Next Rung": {"number": {}},
    "Reading State": {"select": {"options": [
        {"name": "un-attested", "color": "default"},
        {"name": "proposed", "color": "yellow"},
        {"name": "confirmed", "color": "green"},
        {"name": "stale", "color": "red"}]}},
}


def add_properties(dry: bool) -> dict:
    log("\n-- the additive schema (nothing removed, nothing renamed in place) --")
    schema = get(f"/v1/data_sources/{TRAJ_DS}")["properties"]
    for name, cfg in ADD.items():
        if name in schema:
            log(f"  = {name}: already present ({schema[name]['type']})")
            continue
        if dry:
            log(f"  + {name}: would add ({list(cfg)[0]})")
            continue
        cfg = {**cfg, "description": {
            "Axis": "One of the five developmental axes this row serves. The axis is why; "
                    "the Area is where. Read the spine at the top of this database.",
            "Stage Line": "The KosmOS line(s) this row measures, e.g. cognitive, "
                          "emotional-interpersonal. The library's Stage Lines database holds "
                          "them; the corpus owns the definitions.",
            "Current Stage": "The rung this row has been confirmed at, 1-17. Confirmed by a "
                             "person; proposed by the lens.",
            "Next Rung": "The rung this row is reaching for. Transcend (Eros) and include "
                         "(Agape) are both required before a stage-line goal is delivered.",
            "Reading State": "How the stage reading stands: un-attested (never read), "
                             "proposed (the lens has offered one), confirmed (a person "
                             "signed it), stale (the evidence has moved).",
        }[name]}
        try:
            patch(f"/v1/data_sources/{TRAJ_DS}", {"properties": {name: cfg}})
            log(f"  + {name}: added")
        except NotionError as e:
            log(f"  [FAIL] {name}: {str(e)[:200]}")
    return get(f"/v1/data_sources/{TRAJ_DS}")["properties"] if not dry else schema


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    ids = json.load(open(STATE, encoding="utf-8"))["ids"]
    axis_ids = ids["axis"]

    log("=== STEP 2 — the axis spine ===")
    add_properties(a.dry_run)

    log("\n-- the axis Goals --")
    traj = list(query_data_source(TRAJ_DS, page_size=100))
    by_key = {}
    for p in traj:
        k = val(p, "Key")
        if k:
            by_key[k] = p
    purpose = next((p for p in query_data_source(PROFILE_DS, page_size=100)
                    if val(p, "Key") == "purpose-purpose"), None)

    made = 0
    for key, name, statement, milestone in AXES:
        row = by_key.get(key)
        props = {
            "Key": {"rich_text": [{"type": "text", "text": {"content": key}}]},
            "Summary": {"rich_text": [{"type": "text", "text": {"content": statement[:1950]}}]},
            "Type": {"select": {"name": "Goal"}},
            "Status": {"status": {"name": "Backlog"}},
            "Reading State": {"select": {"name": "un-attested"}},
        }
        if purpose:
            props["Serves"] = {"relation": [{"id": purpose["id"]}]}
        if a.dry_run:
            log(f"  + {name}: would create (serves {val(purpose,'Key') if purpose else None}, "
                f"milestone below: {milestone})")
            continue
        if row is None:
            r = post("/v1/pages", {"parent": {"type": "data_source_id", "data_source_id": TRAJ_DS},
                                   "properties": {
                                       "Name": {"title": [{"type": "text",
                                                           "text": {"content": name}}]},
                                       **props}})
            row = r
            made += 1
            log(f"  + {name}: created (un-anchored; the Anchor is set on the next pass)")
        else:
            patch(f"/v1/pages/{row['id']}", {"properties": props})
            log(f"  ~ {name}: updated")
        # a root Goal anchors to itself
        try:
            patch(f"/v1/pages/{row['id']}", {"properties": {"Anchor": {"relation": [
                {"id": row["id"]}]}}})
        except NotionError as e:
            log(f"    [FAIL] self-anchor: {str(e)[:140]}")
    log(f"  created {made} axis Goals")

    log("\n-- the milestone roots, re-parented under their axes --")
    traj = list(query_data_source(TRAJ_DS, page_size=100))
    by_key = {}
    for p in traj:
        k = val(p, "Key")
        if k:
            by_key[k] = p
    moved = 0
    for key, name, _statement, milestone in AXES:
        if not milestone:
            continue
        axis = by_key.get(key)
        root = by_key.get(milestone)
        if axis is None or root is None:
            log(f"  [?] {name}: axis or milestone missing — run the create pass first")
            continue
        if (val(root, "Parent") or [None])[0] == axis["id"]:
            log(f"  = {milestone}: already under {name}")
            continue
        if a.dry_run:
            log(f"  ~ {milestone}: parent → {name}")
            continue
        patch(f"/v1/pages/{root['id']}",
              {"properties": {"Parent": {"relation": [{"id": axis["id"]}]}}})
        moved += 1
        log(f"  ~ {milestone}: parent → {name}")
    log(f"  re-parented {moved} milestone roots")
    aud = by_key.get("traj-create-an-actual-relationship-with-the-audience-based-on")
    if aud is not None and not (val(aud, "Parent") or []):
        log("  [OPEN] the audience root is NOT parented: it serves Service, which sits "
            "between Social and Systemic. Guessing it is the short-sighted default the "
            "operator asked to avoid, so it waits for a ruling")

    log("\n-- the three empty bodies, written as milestones --")
    BODIES = {
        "traj-launch-my-personal-brand-services-and-platform":
            "A milestone on the Social axis, not an end. It serves the axis's next rung: "
            "standing in real relationship with an audience one has actually built, and "
            "holding that as a capacity rather than a position.\n\n"
            "Test: at least one real collaboration exists (not an audience), and the "
            "`social`/`culture`/`narrative` lines have a reading behind it.\n\n"
            "Written 2026-11-08, when this row was moved from outcome-root to milestone.",
        "traj-reactivate-my-lifeos":
            "A milestone on the Psychological axis, not an end. It serves the axis's next "
            "rung: the operating system that makes the self's own development legible to "
            "itself.\n\n"
            "Test: the weekly review runs (a body exists on the Cadence week), and a "
            "reading exists for at least three of the axis's lines.\n\n"
            "Written 2026-11-08, when this row was moved from outcome-root to milestone.",
        "traj-get-10k-cashflow-per-month":
            "A milestone on the Resourcefulness axis, not an end. It serves the axis's next "
            "rung: progressive freedom from the mundane — the means accumulating themselves "
            "so more time and energy reach what matters.\n\n"
            "Test: hours per week on systemic work rise, not merely the stock or the flow. "
            "A stock that grows while the hours fall is the means becoming the end.\n\n"
            "Title says 10k (10,000) while Target holds 10; Unit is INR. Read Target as "
            "10,000 INR per month — the operator must confirm which number is right.\n\n"
            "Written 2026-11-08, when this row was moved from outcome-root to milestone.",
    }
    if not a.dry_run:
        from lifeos_client import write_body
        for k, body in BODIES.items():
            row = by_key.get(k)
            if row is None:
                continue
            existing = ""
            try:
                existing = get(f"/v1/pages/{row['id']}/markdown").get("markdown", "")
            except Exception:
                pass
            write_body(row["id"], (existing.rstrip() + "\n\n" + body) if existing else body,
                       replace=True)
            log(f"  ~ {k}: body written ({len(body)} chars)")

    log("\n-- the Anchor derivation, re-run so the anchors follow --")
    if not a.dry_run:
        import subprocess
        r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "derive_anchors.py")],
                           capture_output=True, text=True)
        for line in (r.stdout.splitlines() or [])[-8:]:
            log(f"  {line}")
        if r.returncode != 0:
            log(f"  [FAIL] derive_anchors exit {r.returncode}: {r.stderr[-200:]}")

    with open(REPORT, "w", encoding="utf-8") as fh:
        fh.write("\n".join(LOG) + "\n")
    log("\n=== STEP 2 DONE ===")
    return 0


if __name__ == "__main__":
    sys.exit(main())
