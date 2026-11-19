"""Bring the four Trajectory protocols in line with the re-architecture.

A protocol that contradicts the schema is worse than no protocol, so the
bodies are edited in place - targeted string replacements, the owner's prose
untouched around them.

  capture-intent  the default option is Active, so Status is written, not assumed
  triage-inbox    the legal-parent matrix; Active is the human's move; Writer vs Owner
  weekly-review   this week's rows are the rows whose Cycle is this week; refresh Current
  plan-quarter    a quarter plans Goals, and Projects and Campaigns hang under them
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.expanduser("~/.agents/skills/life-os-notion/scripts"))
from notion_client import get, query_data_source, plain_text  # noqa: E402
from lifeos_client import write_body  # noqa: E402

SKILLS_DS = "934915f2-3d88-4dce-b83c-9d3a57a7e62a"
PKG = os.path.expanduser("~/.agents/skills/life-os-notion")
LOG = []

EDITS = {
    "capture-intent": [
        ("2. Leave `Status` as `Inbox`. This is the queue every other step reads from.",
         "2. Set `Status` to `Inbox` explicitly. This is the queue every other step reads\n"
         "   from, and the workspace's default option is still `Active` — an agent that\n"
         "   leaves `Status` alone creates a row that skips the queue."),
    ],
    "triage-inbox": [
        ("5. Set `Parent` when the row belongs inside a project or campaign. `Parent` is required once<br>"
         "the row leaves Inbox, unless it is a top-level goal.",
         "5. Set `Parent` when the row belongs inside something, and only where the matrix allows it:<br>"
         "a Project or a Campaign hangs under a Goal; a Task hangs under a Project or a Campaign,<br>"
         "or stands alone when it has an `Area`; a Content hangs under a Campaign, or a Project for a<br>"
         "one-off; a Goal hangs under a Goal, or stands alone as an anchor. A top-level Goal needs no<br>"
         "parent, but it needs a `Serves` link to the Profile Value it serves."),
        ("7. Move `Status` out of Inbox: `Backlog` when it is shaped but unscheduled, `Active` when it<br>"
         "is being worked now, `Dropped` when it is abandoned.",
         "7. Move `Status` out of Inbox: `Backlog` when it is shaped but unscheduled, `Dropped` when it<br>"
         "is abandoned. Leave it in Inbox when it is still unshaped — no Area, no Parent, no Summary.<br>"
         "Do **not** move a row to `Active`: Active means committed to a `Cycle`, and the weekly plan is<br>"
         "the owner's, not the agent's."),
        ("8. Set `Owner`: `Agent` when an agent system produced the row, `Me` otherwise.",
         "8. Set `Writer` when an agent produced the row: `human`, `compass`, `forge`, `campaigns` or<br>"
         "`logbook`. Set `Owner` to who does the work — `Me` for the human, `Agent` only where an agent<br>"
         "does the work itself, such as the campaigns engine publishing. An agent that captured or<br>"
         "drafted the row leaves `Owner` as `Me`."),
        ("- Never triage a row you do not have the context to shape: flag it and leave it in Inbox.",
         "- Never triage a row you do not have the context to shape: flag it and leave it in Inbox.\n"
         "- An `Active` row always carries a `Cycle`. If a row is committed, it is committed to a week\n"
         "  (Task, Content), a quarter (Project, Campaign) or a year or quarter (Goal)."),
    ],
    "weekly-review": [
        ("3. Read the Trajectory rows that are `Active` or `Done` this week.",
         "3. Read the Trajectory rows whose `Cycle` is this week — that is what \"this week\" means now,\n"
         "   not the status. Pull the Backlog rows at P1–P2 that have no Cycle and decide which of them\n"
         "   enter the week; that decision is the review's one act of commitment."),
        ("5. For each goal that moved, update its `Status` and, if it finished, its `Cycle` review note.",
         "5. For each goal that moved, update its `Status`. For each goal that carries a `Metric`, refresh\n"
         "   `Current` from the events of this week — the measured value in `Unit`, written by hand here,\n"
         "   never guessed. If a goal finished, say so in its body."),
        ("- Never mark a week reviewed when the review was not written.",
         "- Never mark a week reviewed when the review was not written.\n"
         "- `Current` is the only number a goal carries, and the weekly review is the only thing that\n"
         "  writes it."),
    ],
    "plan-quarter": [
        ("6. Mark the rows that carry the quarter: `Status` `Active`, with `Due` inside the quarter.",
         "6. Mark the rows that carry the quarter: `Status` `Active`, with `Due` inside the quarter. Every\n"
         "   `Active` row carries a `Cycle`, and a Project or a Campaign in this quarter points at this\n"
         "   quarter as its `Cycle`."),
        ("- If a goal's horizon changes, the goal row is renamed, not re-created: relations attach to<br>"
         "the page id.",
         "- If a goal's horizon changes, the goal row is renamed, not re-created: relations attach to<br>"
         "the page id.\n"
         "- A quarter plans Goals. The Projects and Campaigns that serve one hang under it, and the\n"
         "  Tasks under them; a row with no place in the hierarchy is not planned yet — it is listed."),
    ],
}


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
    return None


def main():
    print("=== bring the protocols in line ===")
    for p in query_data_source(SKILLS_DS, page_size=100):
        key = val(p, "Key")
        if key == "life-os-notion":
            md = open(os.path.join(PKG, "SKILL.md"), encoding="utf-8").read()
            write_body(p["id"], md, replace=True)
            print(f"  [body] {key!r}: re-synced with SKILL.md ({len(md)} chars)")
            continue
        if key not in EDITS:
            continue
        md = get(f"/v1/pages/{p['id']}/markdown").get("markdown", "")
        new = md
        for old, replacement in EDITS[key]:
            if old not in new:
                print(f"  [SKIP] {key}: pattern not found -> {old[:60]!r}")
                continue
            new = new.replace(old, replacement)
        if new != md:
            write_body(p["id"], new, replace=True)
            print(f"  [body] {key!r}: {len(md)} -> {len(new)} chars")
        else:
            print(f"  [----] {key!r}: nothing to change")

    # the root skill's body is the file; the file changed, so the page follows
    print("\n=== the root skill, re-synced ===")
    for p in query_data_source(SKILLS_DS, page_size=100):
        if val(p, "Key") == "life-os-notion":
            md = open(os.path.join(PKG, "SKILL.md"), encoding="utf-8").read()
            write_body(p["id"], md, replace=True)
            print(f"  [body] life-os-notion: {len(md)} chars")


if __name__ == "__main__":
    main()
