"""Phase F — the protocols, the skill package and the spec page.

The four protocols that describe how Trajectory rows are made are brought in
line with the five-coordinate model, in place: targeted string replacements,
the owner's prose untouched around them.

Then the Agent Spec, the data-model reference and the root skill are re-synced
to their pages, and the spec page gets the second-pass record — including the
correction of the claim it makes about the orphan Campaigns.
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.expanduser("~/.agents/skills/life-os-notion/scripts"))
from notion_client import get, query_data_source, plain_text  # noqa: E402
from lifeos_client import write_body  # noqa: E402

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
PKG = os.path.expanduser("~/.agents/skills/life-os-notion")
SKILLS_DS = "934915f2-3d88-4dce-b83c-9d3a57a7e62a"
AGENT_SPEC = "410c18ce-5aab-81fc-af85-ddc79be70419"
ARCH_REF = "411c18ce-5aab-8154-bcef-e9707f2773a5"
PROTO_REF = "411c18ce-5aab-81d1-9e63-f5c27e18305f"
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
    return None


EDITS = {
    "capture-intent": [
        ("- An agent that finds an Inbox row older than a day either shapes it or flags it — it never<br>"
         "silently re-ages it.",
         "- An agent that finds an Inbox row older than a day either shapes it or flags it — it never<br>"
         "silently re-ages it.\n"
         "- A captured row has no Type, no Area, no Parent and no Anchor. That is what Inbox means:<br>"
         "it has not been shaped yet."),
    ],
    "triage-inbox": [
        ("5. Set `Parent` when the row belongs inside something, and only where the matrix allows it:<br>"
         "a Project or a Campaign hangs under a Goal; a Task hangs under a Project or a Campaign,<br>"
         "or stands alone when it has an `Area`; a Content hangs under a Campaign, or a Project for a<br>"
         "one-off; a Goal hangs under a Goal, or stands alone as an anchor. A top-level Goal needs no<br>"
         "parent, but it needs a `Serves` link to the Profile Value it serves.",
         "5. Set `Parent` when the row belongs inside something, and only where the matrix allows it:<br>"
         "a Project or a Campaign hangs under a Goal; a Task hangs under a Project or a Campaign,<br>"
         "or stands alone when it has an `Area`; a Content hangs under a Campaign, or a Project for a<br>"
         "one-off; a Goal hangs under a Goal, or stands alone as an anchor. A top-level Goal needs no<br>"
         "parent, but it needs a `Serves` link to the Profile Value it serves.\n"
         "5b. Set `Anchor`: the topmost Goal in the row's tree, or — when the row stands alone — the<br>"
         "`Charter` of its `Area`. A row that leaves the Inbox has an Anchor; the `Needs wiring` view is<br>"
         "where the ones that do not are waiting. A root Goal is its own Anchor."),
    ],
    "weekly-review": [
        ("5. For each goal that moved, update its `Status`. For each goal that carries a `Metric`, refresh<br>"
         "   `Current` from the events of this week — the measured value in `Unit`, written by hand here,<br>"
         "   never guessed. If a goal finished, say so in its body.",
         "5. For each goal that moved, update its `Status` and stamp `Closed On` with today's date. For<br>"
         "   each goal that carries a `Metric`, refresh `Current` from the events of this week — the<br>"
         "   measured value in `Unit`, written by hand here, never guessed — and stamp `Measured On`<br>"
         "   beside it. If a goal finished, say so in its body."),
        ("- `Current` is the only number a goal carries, and the weekly review is the only thing that<br>"
         "  writes it.",
         "- `Current` is the only number a goal carries, and the weekly review is the only thing that<br>"
         "  writes it — with `Measured On` beside it, so the Measure queue can tell what is old.\n"
         "- `Closed On` is stamped the moment a row reaches Done or Dropped. A date written later is<br>"
         "  a guess."),
    ],
    "plan-quarter": [
        ("- A quarter plans Goals. The Projects and Campaigns that serve one hang under it, and the<br>"
         "  Tasks under them; a row with no place in the hierarchy is not planned yet — it is listed.",
         "- A quarter plans Goals. The Projects and Campaigns that serve one hang under it, and the<br>"
         "  Tasks under them; a row with no place in the hierarchy is not planned yet — it is listed.\n"
         "- Every planned row carries an `Anchor`. A goal in this quarter hangs under the outcome root<br>"
         "  it serves, and the quarter's own rows point at the same root, so one filter answers<br>"
         "  \"everything under this outcome\"."),
    ],
}


def main():
    log("=== PHASE F — protocols, package, spec page ===")
    log("\n-- the protocols --")
    for p in query_data_source(SKILLS_DS, page_size=100):
        key = val(p, "Key")
        if key == "life-os-notion":
            md = open(os.path.join(PKG, "SKILL.md"), encoding="utf-8").read()
            write_body(p["id"], md, replace=True)
            log(f"  [body] life-os-notion re-synced ({len(md)} chars)")
            continue
        if key not in EDITS:
            continue
        md = get(f"/v1/pages/{p['id']}/markdown").get("markdown", "")
        new = md
        for old, rep in EDITS[key]:
            if old not in new:
                log(f"  [SKIP] {key}: pattern not found -> {old[:50]!r}")
                continue
            new = new.replace(old, rep)
        if new != md:
            write_body(p["id"], new, replace=True)
            log(f"  [body] {key}: {len(md)} -> {len(new)} chars")
        else:
            log(f"  [----] {key}: nothing to change")

    log("\n-- the documents --")
    for page_id, path in ((AGENT_SPEC, os.path.join(ROOT, "_kernel", "agent_spec.md")),
                          (ARCH_REF, os.path.join(PKG, "references", "architecture.md")),
                          (PROTO_REF, os.path.join(PKG, "references", "protocols.md"))):
        md = open(path, encoding="utf-8").read()
        write_body(page_id, md, replace=True)
        log(f"  [body] {os.path.basename(path)}: {len(md)} chars -> {page_id}")

    log("\n-- the spec page: the second pass, and a correction --")
    spec_id = open(os.path.join(ROOT, "_kernel", "spec_page_id.txt"), encoding="utf-8").read().strip()
    md = get(f"/v1/pages/{spec_id}/markdown").get("markdown", "")
    # the first pass claimed the 30 orphan Campaigns had no Area; 28 of them do
    old = "**No anchor yet** — 30 Campaign rows, no Area — the Shape queue owns that first"
    new = ("**No anchor yet** — 2 Campaign rows with no Area. (Corrected 2026-11-07: the first "
           "version of this proposal said all 30 had no Area. Live data says 28 of the 30 do.)")
    if old in md:
        md = md.replace(old, new)
        log("  [fix] the Campaign-Area claim is corrected")
    record = """
---

## The second pass — the five coordinates (2026-11-07)

A second review audited the result of the first pass and was right about most
of what it measured. Its claims were checked against the live workspace before
anything was changed; twelve of fourteen held, one was off by a count, and one
was a correction to my own work.

### What the review found, and what was true

| Claim | Verdict |
|---|---|
| 536 of 1,071 rows are Dropped; 394 are live, 141 Done | confirmed, exactly |
| A Campaign requires a Parent; 0 of 30 have one | confirmed |
| 60 of 68 Content and 19 of 36 Projects have no Parent | confirmed (my proposal's counts were one stale) |
| **28 of the 30 orphan Campaigns do have an Area** | confirmed — and my published proposal said they did not. Corrected above. |
| Area is copied, not inherited | confirmed, and worse than stated: 85 live rows had a Parent and no Area |
| `Due` is set on 12 of 357 Tasks and 0 Content rows | confirmed, exactly |
| Done rows lose their Cycle — 1 of 141 keeps one | confirmed, exactly |
| 53 Content rows are Done with no Link; 0 of 30 Campaigns have a Due | confirmed, exactly |
| 0 of 7,984 Logbook events link to Trajectory; no Goal has a `Current` | confirmed |
| Channel, Audience and Link are empty on every row | confirmed — all three on all 1,071 rows |
| 33 of 44 Goal names embed a horizon | confirmed (33, not 34) |
| "Years 2–5 each exist twice" | undercounted: Years 2 and 3 carry **five** goals each — three Route scenarios, one plan and one review checkpoint |
| "the Goals view with sub-items on is UI-only" | wrong: `configuration.subtasks.display_mode` is API-settable (`show`) |

### The model it proposed, and what was built

Five coordinates: **Type, Status, Cycle, Anchor, Area**. The key move is
separating **Anchor** (purpose — which outcome this serves) from **Parent**
(containment — what is inside what). Parent carried both, which is why the
matrix deadlocked.

| Change | What was done |
|---|---|
| `Anchor` — a self-relation to the root Goal | added; 399 live rows resolved, 136 do not yet and wait in the `Needs wiring` view |
| `Charter` — Areas → a standing outcome | added; the 13 Areas are chartered onto the four outcome roots, so standalone work resolves without 110 guessed parents |
| `Closed On`, `Measured On` | added; `Closed On` stamped on the 9 rows retired today, and empty everywhere else, because a date written afterwards is a guess |
| `Cycle Key` rollup + a `This Week` formula | added; the formula marks exactly the 26 rows in the current week |
| The matrix, rewritten | now lives in each `Type` option's description, with "Anchor resolvable" as the requirement before Active |
| `Audience` removed, `Channel` → a select | both were empty on every row |
| The views `Compass` and `Identity (see Profile)` | deleted |
| The Logbook money spine | 996 Money rows now carry `Subtype` (income / expense / transfer), `Value` and `Unit`; the `Amount` formula tested for the retired type `Financial` and returned 0 for every row, and now tests for `Money` |
| The queues became views | `This Week`, `Overdue`, `This Quarter`, `Needs wiring`, `Plan`, `Measure` — so the human sees what the agent works |

### Its three decisions, answered

**1. The Charter map.** Done, from the proposal already published here: Finance,
Job Engine, Quant Finance and Freelance Engine serve *Get 10k Cashflow per
month*; Content, AI Consulting, Research Engine and Design & Aesthetics serve
*Launch my personal brand, services and platform*; LifeOS, Health, Mind and
Spirit serve *Reactivate my LifeOS*; Relationships serves *Create an actual
relationship with the audience*. Thirteen decisions instead of 110 guesses.

**2. The duplicate Year 2–5 Goals.** The review counted two per year; the live
data shows Years 2 and 3 carry five each. Three are **Route scenarios** — A
(platform traction), B (vertical wedge), C (strategic capital) — mutually
exclusive by construction, and all of them Active, which means the workspace
currently claims to be doing all three. The fourth is a **plan** row, and the
fifth is a **review checkpoint**. The four plain plan rows that duplicated a
committed goal in the same horizon (`Year 3: Scale`, `Year 4: Market Position`,
`Year 5: Compounding — Trillionaire Trajectory Possible`, and `Year 2: Traction`,
which serves Survival and so is a different outcome and was kept) were retired
to Dropped, their text preserved in the committed counterpart's body. **Which
Route per year is the plan is the owner's call**, and it is the one thing the
schema cannot decide.

**3. Content Done without Link.** The contract stays: Content is Done when
`Link` is set, and `Channel` says where. The 53 legacy rows have empty bodies
and no URL, so there is nothing to backfill — the campaigns engine must write
`Link`, `Channel` and `Closed On` on publish. That is a change in another
system, and until it is made, "Done" for content is a claim rather than a
record.

### What was deliberately not done

- **The Interaction and System populations were not given a `Subtype`.** The
  review asked for 1,518 rows. 399 of them are filed as `Interaction` but read
  as research notes, and 122 as `System` but read as sleep markers; both need a
  typing decision, not a classification, and classifying them would fabricate
  meaning. The 996 Money rows are the ones whose data supported a rule.
- **The Home dashboard was not rebuilt.** Its "Due this week" view filters on
  `Due` and catches nothing — but a linked-database block on a page cannot be
  bound to a named view through the API, so the dashboard's views are a
  five-second drag in the Notion UI. The views themselves exist.
- **The 12 Goals with a bare-count `Target` still have no `Metric`.**
- **The status default option is still `Active`** — one click in the Notion UI.
"""
    if "The second pass — the five coordinates" not in md:
        md = md.rstrip() + "\n" + record
        write_body(spec_id, md, replace=True)
        log(f"  [body] the second-pass record appended ({len(record)} chars)")
    else:
        log("  [----] the record is already there")

    with open(os.path.join(ROOT, "_kernel", "phaseF_report.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(LOG) + "\n")
    log("\n=== PHASE F DONE ===")


if __name__ == "__main__":
    main()
