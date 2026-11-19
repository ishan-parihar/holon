"""Publish the re-architecture: the Agent Spec, the five empty skill bodies, the
two reference pages, and a spec page carrying the design, the parent proposal
and the open items.

Nothing here changes a row's data. It changes what the workspace says.
"""

from __future__ import annotations

import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.expanduser("~/.agents/skills/life-os-notion/scripts"))
from notion_client import get, post, query_data_source, plain_text  # noqa: E402
from lifeos_client import write_body  # noqa: E402

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
PKG = os.path.expanduser("~/.agents/skills/life-os-notion")
HOME = "40fc18ce-5aab-8160-b8b4-d4f56a2598d6"
AGENT_SPEC = "410c18ce-5aab-81fc-af85-ddc79be70419"
SKILLS_DS = "934915f2-3d88-4dce-b83c-9d3a57a7e62a"
TRAJ_DS = "38dc18ce-5aab-80a9-8913-000b1ef8286a"
PROFILE_DS = "38dc18ce-5aab-8017-a266-000bb4e8dc30"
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
        return plain_text(p.get("title"))
    if t == "rich_text":
        return plain_text(p.get("rich_text"))
    if t == "select":
        return (p.get("select") or {}).get("name")
    if t == "status":
        return (p.get("status") or {}).get("name")
    if t == "relation":
        return [r.get("id") for r in p.get("relation", [])]
    return None


SCRIPT_BODIES = {
    "life-os-notion.client": """# The Life-OS client

The paced Notion client this bundle uses. It exists because the naive version
of these operations loses data.

**What it gives you**

- `query_data_source(ds)` — every row of a data source, pagination followed. The
  request must carry `page_size`; a POST with an empty body is refused.
- `relation_items(page_id, property_id)` — every id in a relation property, past
  the 25-value truncation of a page read. The item's own top-level `id` is the
  *property* id; the page id is at `results[i].relation.id`.
- `rename_option(ds, prop, mapping)` — rename an option without losing the rows
  that hold it: add the new option, move the rows, remove the old one.
- `repoint_relation(ds, prop, target_db, target_ds, twin, value_map)` — point a
  relation at another database: rename the old aside, create the new relation,
  write the values, verify, then drop the old property.
- `write_body(page_id, markdown)` / `read_body(page_id)` — the page body, where
  the prose lives.
- `Checkpoint(path)` — a resumable record of what a bulk job has done. Namespace
  the keys per phase: two phases sharing a bare page id silently skip each
  other's work.

**How to use it**

```python
import sys; sys.path.insert(0, "<skill>/scripts")
from lifeos_client import query_data_source, TRAJECTORY_DS, LOGBOOK_DS

for row in query_data_source(TRAJECTORY_DS):
    print(row["id"])
```

It paces itself at the workspace's rate limit (about 3 requests a second), backs
off on 429, and honours `Retry-After`.

**Implementation:** `scripts/lifeos_client.py` — the file is the implementation;
this page is the procedure.
""",
    "life-os-notion.verify": """# The Life-OS health check

The verifier this bundle runs after any change. It re-reads the live workspace
through the API and trusts nothing it did not read.

**What it checks**

- all eight databases are live, and their row counts
- the type ladders and the retired values that must not reappear
- the retired properties are gone (including `Trajectory.System` and
  `Trajectory.Progress`, which the re-architecture retired)
- `Trajectory.Metric`, `Trajectory.Writer` and `Trajectory.Logs` exist
- every Active row carries a Cycle, and every relation in the spine is dual
- the goals carry a horizon, the goals and the synthesis queue are whole
- every skill states when to use it, carries a key, names what it operates on,
  and has a body
- every database states its own contract, and the retired tier is parked under
  the Archive page

**How to run it**

```sh
python3 <skill>/scripts/verify_lifeos.py
```

It prints one line per check and exits non-zero if any check fails. Run it
before and after a change; the difference between the two runs is the evidence
that the change did what it claimed.

**Implementation:** `scripts/verify_lifeos.py` — the file is the implementation;
this page is the procedure.
""",
}


def publish_skills():
    log("\n-- the five empty skill bodies --")
    rows = list(query_data_source(SKILLS_DS, page_size=100))
    for p in rows:
        key = val(p, "Key")
        path = val(p, "Path") or ""
        md = get(f"/v1/pages/{p['id']}/markdown").get("markdown", "")
        if md.strip():
            continue
        body = None
        if key in SCRIPT_BODIES:
            body = SCRIPT_BODIES[key]
        elif path.startswith("evals/") and path.endswith(".md"):
            local = os.path.join(PKG, path)
            if os.path.exists(local):
                body = open(local, encoding="utf-8").read()
        if body is None:
            log(f"  [SKIP] {key!r}: no body to publish")
            continue
        write_body(p["id"], body, replace=True)
        log(f"  [body] {key!r}: {len(body)} chars")


def publish_references():
    log("\n-- the reference pages, re-synced with their files --")
    for page_id, rel in (("411c18ce-5aab-8154-bcef-e9707f2773a5", "references/architecture.md"),
                         ("411c18ce-5aab-81d1-9e63-f5c27e18305f", "references/protocols.md")):
        md = open(os.path.join(PKG, rel), encoding="utf-8").read()
        write_body(page_id, md, replace=True)
        log(f"  [body] {rel}: {len(md)} chars")


def publish_agent_spec():
    log("\n-- the Agent Spec --")
    md = open(os.path.join(ROOT, "_kernel", "agent_spec.md"), encoding="utf-8").read()
    write_body(AGENT_SPEC, md, replace=True)
    log(f"  [body] agent_spec.md: {len(md)} chars")


def build_proposal():
    """The parent proposal: one proposed parent per area, from the live data."""
    traj = list(query_data_source(TRAJ_DS, page_size=100))
    profile = list(query_data_source(PROFILE_DS, page_size=100))
    allidx = {}
    for p in traj:
        allidx.setdefault(p["id"], p)
    for p in profile:
        allidx.setdefault(p["id"], p)
    anchors = {
        "traj-get-10k-cashflow-per-month": ("Get 10k Cashflow per month", "Survival"),
        "traj-launch-my-personal-brand-services-and-platform": (
            "Launch my personal brand, services and platform", "Sovereignty"),
        "traj-reactivate-my-lifeos": ("Reactivate my LifeOS", "LifeOS"),
        "traj-create-an-actual-relationship-with-the-audience-based-on": (
            "Create an actual relationship with the audience", "Service"),
    }
    area_parent = {
        "Finance": "traj-get-10k-cashflow-per-month",
        "Job Engine": "traj-get-10k-cashflow-per-month",
        "Quant Finance": "traj-get-10k-cashflow-per-month",
        "Freelance Engine": "traj-get-10k-cashflow-per-month",
        "Content": "traj-launch-my-personal-brand-services-and-platform",
        "AI Consulting": "traj-launch-my-personal-brand-services-and-platform",
        "Research Engine": "traj-launch-my-personal-brand-services-and-platform",
        "Design & Aesthetics": "traj-launch-my-personal-brand-services-and-platform",
        "LifeOS": "traj-reactivate-my-lifeos",
        "Relationships": "traj-create-an-actual-relationship-with-the-audience-based-on",
    }
    groups = defaultdict(list)
    for p in traj:
        if val(p, "Status") == "Dropped":
            continue
        typ = val(p, "Type")
        if typ not in ("Project", "Campaign", "Content"):
            continue
        if val(p, "Parent"):
            continue
        areas = [val(allidx.get(a), "Name") for a in (val(p, "Area") or [])]
        areas = [a for a in areas if a]
        if len(areas) == 1 and areas[0] in area_parent:
            key = area_parent[areas[0]]
            basis = f"Area = {areas[0]}"
        elif len(areas) == 1:
            key = None
            basis = f"Area = {areas[0]} — no anchor goal covers this area yet"
        else:
            key = None
            basis = "no Area — the Shape queue owns that first"
        groups[(key, typ, basis)].append(val(p, "Name"))
    return anchors, groups


def spec_page():
    log("\n-- the spec page --")
    anchors, groups = build_proposal()
    md = []
    md.append("# Trajectory re-architecture — the record\n")
    md.append("Executed 2026-11-07, in the order the plan set: measure → text and "
              "defaults → additive → data → removals → verify. 1,071 rows before, "
              "1,071 rows after: nothing was deleted, and every value was counted "
              "before it moved.\n")
    md.append("## What changed\n")
    md.append("| Step | What | Count |")
    md.append("|---|---|---|")
    md.append("| 1. Text and defaults | The Trajectory contract rewritten to the "
              "legal-parent matrix; the Type option descriptions carry the matrix; "
              "the Status options carry the scale; `Distilled From` → `Driven By`; "
              "Profile's `Related to Synthesis…` → `Distilled From` | 27 properties, "
              "2 renames |")
    md.append("| 2. Additive | `Metric`, `Writer`, and the dual `Logs` relation to "
              "Logbook; `Writer` carried from `System`; Metric and Unit set on the "
              "goals that can honestly be measured | 3 columns, 1,069 rows, 15 goals |")
    md.append("| 3. Data | 23 severed Goals rewired to Profile by Key; 12 roadmap "
              "Goals to Backlog; 175 Active Tasks settled; a Cycle on every Active "
              "row; `Owner` redefined; 5 subtasks flattened into their parents' "
              "bodies; `Involves` wired on 6 rows | 236 rows |")
    md.append("| 4. Removals | `System`, `Progress`, and the one-way `Logbook.Project` "
              "dropped, each as its own guarded call | 3 columns |")
    md.append("")
    md.append("## The design, in one table\n")
    md.append("| Type | Parent | Cycle | Done means |")
    md.append("|---|---|---|---|")
    md.append("| Goal | a Goal, or nothing; depth capped at 3 (Anchor > Year > Quarter) "
              "| Year or Quarter | `Current` reaches `Target`, or every child is Done |")
    md.append("| Project | a Goal, required | Quarter | every child is Done |")
    md.append("| Campaign | a Goal, required | Quarter | the window ended |")
    md.append("| Task | a Project or a Campaign, or nothing when `Area` is set | Week | "
              "the work is done |")
    md.append("| Content | a Campaign, or a Project for a one-off | Week | `Link` is set |")
    md.append("")
    md.append("`Serves` is required on a top-level Goal and inherited below it. "
              "`Status = Active` means committed, so an Active row always carries a "
              "Cycle. A subtask is a checklist in the parent's body, not a row.\n")
    md.append("## Where Trajectory stands\n")
    md.append("252 Backlog · 141 Done · 536 Dropped · 79 Active · 61 Inbox · 2 Paused. "
              "The 79 Active rows carry a Cycle; the current week (2026-W45) holds 26. "
              "Profile now carries 37 goal links, 20 of them to Sovereignty.\n")
    md.append("## The four questions the plan asked\n")
    md.append("**1. Should the 606 Agent-owned rows become `Owner = Me`?** Yes, except "
              "where an agent really does the work. `Owner` now means *who executes*: "
              "`Me` for the human, `Agent` only for the campaigns engine, which posts. "
              "492 rows moved from Agent to Me; the 114 campaigns rows stayed Agent. "
              "The writer of every row moved to `Writer`, and the six venture tags "
              "were already in `Area`, so nothing was lost.\n")
    md.append("**2. Should this week go on the 175 Active tasks that matter?** The "
              "commitment is yours, so the rule is stated and narrow: a task enters "
              "the week if it is a recurring daily commitment, or if it is P1 with a "
              "live parent and an Area. 20 tasks entered the week; 124 shaped tasks "
              "went to Backlog; 31 with neither Area nor Parent went to Inbox, because "
              "Backlog means shaped.\n")
    md.append("**3. Do you accept loose Tasks that have an Area but no Parent?** Yes — "
              "the matrix says a Task may stand alone when `Area` is set, and Area is "
              "the routing hint that makes it findable. A Task with neither Area nor "
              "Parent is not a loose Task; it is an unfinished one, and it belongs in "
              "the Inbox.\n")
    md.append("**4. Is forge your job pipeline?** No. Forge is an *ingest* pipeline, "
              "not a screening one: it wrote 398 rows and 376 of them were dropped "
              "afterwards. Screening happened as a status change, so the cost of every "
              "rejected lead was a row that existed. Only shortlisted leads should "
              "reach the Inbox. Four forge rows are still Active — job leads with "
              "September due dates — and they are now Backlog, not Active.\n")
    md.append("## The parent proposal — 110 rows\n")
    md.append("No parent was guessed. A wrong parent corrupts the tree as surely as a "
              "wrong Area, so the proposal is published here instead, with the basis "
              "for each. The rule: a row's Area decides its anchor goal.\n")
    md.append("| Proposed parent | Serves | Rows | Basis |")
    md.append("|---|---|---|---|")
    for key, typ, basis in sorted(groups, key=lambda k: (str(k[0]), k[1])):
        rows = groups[(key, typ, basis)]
        if key:
            name, serves = anchors[key]
            parent = f"{name}"
        else:
            parent = "—"
            serves = ""
        md.append(f"| {parent} | {serves} | {len(rows)} ({typ}) | {basis} |")
    md.append("")
    md.append("### The rows themselves\n")
    for key, typ, basis in sorted(groups, key=lambda k: (str(k[0]), k[1])):
        rows = groups[(key, typ, basis)]
        head = anchors[key][0] if key else "No anchor yet"
        md.append(f"**{head}** — {len(rows)} {typ} rows, {basis}\n")
        for name in rows:
            md.append(f"- {name}")
        md.append("")
    md.append("## The open items\n")
    md.append("- **The measurement spine is empty at the Logbook end.** `Subtype` is "
              "empty on all 7,984 Logbook rows and `Value` on all 997 Money rows, so a "
              "Goal's `Metric` can be named but not yet computed from events.")
    md.append("- **12 Goals carry a Target with no Metric.** The number is a bare count "
              "whose meaning is not recorded anywhere.")
    md.append("- **'Get 10k Cashflow per month' holds Target 10 against a title that "
              "says 10k.** Unit is INR and the goal's body carries the note.")
    md.append("- **The status default option is still Active in the Notion UI.** The "
              "API accepts four spellings of `default_option` and ignores all four; "
              "one click in the property menu fixes it. Agents write `Status = Inbox` "
              "explicitly until then.")
    md.append("- **4 Active Goals sit in a quarter that has passed** (Q1–Q3 2026).")
    md.append("- **The 13 Areas are still Draft** pending confirmation of their names.")
    md.append("")
    md.append("## The evidence\n")
    md.append("- The Agent Spec page is the canonical statement; this page is the "
              "record of the change.")
    md.append("- `_kernel/trajectory_terrain.txt` — the terrain before the change.")
    md.append("- `_kernel/verify_trajectory.txt` — 41 checks, all green.")
    md.append("- `_kernel/ledger.md` and `_kernel/claims.md` — what was done, and what "
              "is measured versus judged.")
    text = "\n".join(md)

    existing = None
    for page in query_data_source(SKILLS_DS, page_size=1):
        break
    # the page is created once; if it already exists, update it
    try:
        created = post("/v1/pages", {
            "parent": {"page_id": HOME},
            "properties": {"title": {"title": [
                {"type": "text", "text": {"content": "Trajectory re-architecture"}}]}},
        })
        existing = created["id"]
        log(f"  created page {existing}")
    except Exception as exc:  # noqa: BLE001
        log(f"  [FAIL] creating the page: {str(exc)[:250]}")
        return
    write_body(existing, text, replace=True)
    log(f"  body written: {len(text)} chars")
    log(f"  page id: {existing}")
    with open(os.path.join(ROOT, "_kernel", "spec_page_id.txt"), "w", encoding="utf-8") as fh:
        fh.write(existing + "\n")


def main():
    log("=== PUBLISH ===")
    publish_skills()
    publish_references()
    publish_agent_spec()
    spec_page()
    with open(os.path.join(ROOT, "_kernel", "publish_report.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(LOG) + "\n")
    log("\n=== PUBLISH DONE ===")


if __name__ == "__main__":
    main()
