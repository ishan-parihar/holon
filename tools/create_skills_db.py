"""Create the Life-OS Skills database and seed it with the workspace's protocols.

The architecture (the seven databases, the dialect, the rules) lives on the
Agent Spec page. The *procedures* — what an agent actually does, step by step,
and when — live here, one row per skill, with the steps in the page body.

The shape follows the rest of Life-OS: a title, a stable Key, a Summary that
fits on one line, a Status ladder, Access, an Owner, and prose in the page
body rather than in a column. Two things are specific to this database:

- **Type** names the class of the row: a Protocol is a repeatable procedure, a
  Playbook is a longer operating guide, a Reference holds facts. One skill per
  class of work — if two rows would answer the same question, they should be
  one row.
- **When to use** is a property, not body text, because an agent scans that
  column to decide whether to open the row at all. The body is loaded only
  when the row is the one it needs.
"""

from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from notion_client import (Checkpoint, patch, plain_text, post,  # noqa: E402
                           query_data_source)

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
CKPT = os.path.join(ROOT, "_kernel", "checkpoints", "v2_skills_db.json")
STATE = os.path.join(ROOT, "_kernel", "skills_db_state.json")
HOME = "40fc18ce-5aab-8160-b8b4-d4f56a2598d6"
AREAS_DS = "822de34f-9d0f-417d-a1f6-91970e27251c"
AREAS_DB = "7e744eab-3d08-4a4e-b0f6-f99de208103f"

# (Name, Type, Key, Summary, When to use, Area, Owner, body)
SKILLS = [
    ("Capture a life event", "Protocol", "log-event",
     "Put one thing that happened into Logbook as one row, with its type, area and key.",
     "Something happened in my life today: a meal, a workout, a spend, a meeting, a mood, "
     "a system run, a build session. One event, one row — never a batch.",
     "Health", "Me",
     """## Steps

1. In Logbook, add a row. Fill only these fields first: `Name` (what happened), `Type`, `Date`.
2. Pick `Type` from the ladder: Body, Diet, Mind, Activity, Work, Money, Interaction, System.
3. Set `Access`. `Sealed` means the row never enters an agent context payload: use it for
   symptom logs, mood snapshots and physiological logs. An empty `Access` is *not* sealed.
4. Write the detail in the **page body**, not in a column. Columns hold values an agent can
   group and filter; prose goes in the body.
5. Set `Area` to the life domain or venture this event belongs to, if it is obvious. Leave it
   empty when it is not — an empty Area is an enrichment candidate, not a defect.
6. Fill `Value` and `Unit` when the event carries a measurement (sleep hours, spend, score).
7. Write the `Summary` last: the first sentence of the body, under 200 characters.
8. Write the `Key` once, never change it: `log-YYYYMMDD-<slug>`, or `sleep:YYYY-MM-DD` for
   sleep rows, or `cal:<eventId>` for calendar rows.
9. If a person or entity was involved, set `Involves` to that Atlas row — do not name them in
   the title alone.
10. If the event belongs to a project, set `Project` to that Trajectory row.

## Rules

- One event per row. Two things that happened is two rows: it keeps `Involves`, `Area` and
  `Duration` meaningful.
- If the body would be more than a paragraph, it is probably more than one event.
- Never type a name that already exists in Atlas without linking it."""),

    ("Capture an intention", "Protocol", "capture-intent",
     "Record anything I want to do as a Trajectory row with a name and, when there is one, a due date.",
     "A task, project, goal, campaign or content idea enters my head. Capture it with two "
     "fields and move on — shaping comes later.",
     None, "Me",
     """## Steps

1. In Trajectory, add a row with `Name` only. Add `Due` if and only if it already has a date.
2. Leave `Status` as `Inbox`. This is the queue every other step reads from.
3. Do not pick a `Type` yet. Picking the type before the intention is shaped is the thing that
   creates rows filed under the wrong kind.
4. Do not set `Parent`, `Area` or `Priority` at capture time.
5. If the intention belongs to an entity or a project, note it in the body and link it when the
   row is shaped.

## Rules

- Capture must be cheap. Anything that costs a third field gets skipped, and a skipped capture
  is a lost intention.
- An agent that finds an Inbox row older than a day either shapes it or flags it — it never
  silently re-ages it."""),

    ("Triage the inbox", "Protocol", "triage-inbox",
     "Shape each captured intention into a typed, filed Trajectory row within a day of capture.",
     "There are rows in Trajectory with Status `Inbox`. Sit down and give each one a shape.",
     None, "Agent",
     """## Steps

1. Read the Trajectory "Inbox" view. Work the oldest rows first.
2. For each row decide the `Type` in this order: is this a goal with a horizon (`Goal`), a
   container of work (`Project`), a time-boxed push (`Campaign`), a single action (`Task`), or
   something published (`Content`)?
3. Set `Area` from the row's content. If the title carries no domain signal, leave it empty and
   say so in body — do not guess.
4. Set `Priority` (P1–P4) only when it can be argued from the words in the row.
5. Set `Parent` when the row belongs inside a project or campaign. `Parent` is required once
   the row leaves Inbox, unless it is a top-level goal.
6. If it is a `Goal`, give it a horizon: `Cycle` must point at the Cadence Quarter or Year
   row. Never invent a horizon that the row does not name.
7. Move `Status` out of Inbox: `Backlog` when it is shaped but unscheduled, `Active` when it
   is being worked now, `Dropped` when it is abandoned.
8. Set `Owner`: `Agent` when an agent system produced the row, `Me` otherwise.
9. Write the `Summary`: one sentence that would tell a reader what done looks like.

## Rules

- A row may leave Inbox with an empty `Area` and an empty `Summary`. It may not leave Inbox
  with an invented horizon or a guessed area.
- Never triage a row you do not have the context to shape: flag it and leave it in Inbox."""),

    ("Log a note", "Protocol", "log-note",
     "Put what I know into Synthesis as one row whose body carries the actual content.",
     "I read, hear or conclude something worth keeping. It is a note until it is distilled.",
     None, "Me",
     """## Steps

1. In Synthesis, add a row named after the thing, not after the event of finding it.
2. Set `Type`: `Note` for raw capture, `Insight` for a distilled takeaway, `Reference` for a
   kept source worth returning to.
3. Set `Status` to `Raw` — every newly captured note starts here. This is the queue agents poll.
4. Set `Source` (Me, Web Clip, Voice, Agent, Import) and `Captured` (today's date).
5. Put the content in the **page body**. If the note came from a link, keep the link in
   `Source URL` and quote the relevant part in the body.
6. Set `Area` when the note clearly belongs to a domain or venture.
7. Write `Key` once: `syn-<slug>`, or the URL hash when the row came from a link.
8. If the note changed a decision, set `Drives` to the Trajectory row it acted on.

## Rules

- The body is the note. A row with an empty body is not a note.
- A note is never deleted. It is distilled or archived."""),

    ("Distill a note", "Protocol", "distill-note",
     "Turn a raw note into a takeaway, move it up the queue, and record what it changed.",
     "A Synthesis row with Status `Raw` has been read, believed, or decided against. Work the "
     "queue.",
     None, "Agent",
     """## Steps

1. Read the Synthesis view filtered to Status `Raw`.
2. For each row, read the body. Decide: is this a takeaway or a source?
   - A takeaway: rewrite the body so the first sentence *is* the takeaway. The first sentence
     becomes the `Summary`.
   - A source: keep the body as the reference and set `Type` to `Reference`.
3. Move `Status` to `Distilled`.
4. If the note changed something, link `Drives` to that Trajectory row and set `Status` to
   `Applied`. `Applied` means it has changed the system, not that it was read.
5. If it is a takeaway about who I am, also set `Condenses Into` to the Profile row it serves.
6. If the note is no longer in play, set `Status` to `Archived` — never delete it.

## Rules

- Distilling is rewriting, not summarising a second time. The row's body is the truth; the
  `Summary` is derived from it, never the reverse.
- Never distil a row you have not read."""),

    ("Enrich an untriaged event", "Protocol", "enrich-event",
     "Give an already-logged event its type, area and summary, so it is findable.",
     "The Logbook 'Needs enrichment' view is not empty: these rows have no Area and no Summary.",
     None, "Agent",
     """## Steps

1. Open the Logbook **Needs enrichment** view (Area is empty, Access is not Sealed).
2. For each row, read the title and body and decide whether an `Area` is warranted.
3. Only set `Area` when the row's own words support it. When they do not, leave it empty and
   carry on — a wrong area is worse than a missing one, because it aggregates into the Area
   rollups the weekly review reads.
4. Set `Type` when it is missing, using the same ladder as capture.
5. Fill `Summary` from the body's first sentence. Where there is neither a title nor a body,
   flag the row to the Chair rather than inventing a summary.

## Rules

- Enrichment is filling in what is knowable, never guessing what is not.
- Never change a `Key`."""),

    ("Run the weekly review", "Protocol", "weekly-review",
     "Close the current Cadence week: what happened, what is due, what moves next.",
     "It is the end of a week, or the Cadence week row has empty `Review Done`.",
     None, "Me",
     """## Steps

1. Find the current Cadence row of `Type` `Week` (its `Key` is `YYYY-Www`).
2. Read the Logbook rows dated inside that week, excluding `Access = Sealed`. Their
   'Last 7 days' view already filters them.
3. Read the Trajectory rows that are `Active` or `Done` this week.
4. Write the review into the Cadence week's **page body**: what happened, what was learned,
   what is carried. The property `Summary` holds one sentence of it.
5. For each goal that moved, update its `Status` and, if it finished, its `Cycle` review note.
6. Set `Review Done` on the week row.
7. Reconcile the areas: which of the 13 areas did this week touch, and which is starving?
8. Write next week's first rows into Trajectory before closing the review.

## Rules

- The review is a judgment, not a rollup. The rollups are the input.
- Never mark a week reviewed when the review was not written."""),

    ("Plan a quarter", "Protocol", "plan-quarter",
     "Set the goals for the next Cadence quarter and link them to their quarter row.",
     "A Cadence quarter is approaching, or a goal has no horizon.",
     None, "Me",
     """## Steps

1. Find or create the Cadence row for the quarter (`Type` `Quarter`, `Key` `YYYY-Qn`).
2. Read the goals already linked to that quarter through `Cycle`.
3. For each goal that should exist, check it names its horizon. If a goal names no period,
   leave `Cycle` empty and list it — do not give it one.
4. Link each goal to the quarter: the Trajectory row's `Cycle` points at the Cadence row.
5. Make sure every goal has an `Area`, a `Priority` and a `Summary`.
6. Mark the rows that carry the quarter: `Status` `Active`, with `Due` inside the quarter.

## Rules

- A quarter is a horizon, not a promise. Planning it is a decision about attention.
- If a goal's horizon changes, the goal row is renamed, not re-created: relations attach to
  the page id."""),

    ("Maintain an entity", "Protocol", "maintain-entity",
     "Keep a person, organization, community or place in Atlas current, with its touch rhythm.",
     "I meet someone, learn something about someone, or a name keeps appearing in events.",
     None, "Me",
     """## Steps

1. Check Atlas for the entity before creating it — `Key` is `atlas-<slug>` for a person,
   `org-<slug>` for an organization. Duplicate entities are the failure mode here.
2. Create with `Name`, `Type` (Person, Organization, Community, Place), `Status` `Active`.
3. Set `Touch Every` — the standing rhythm: Weekly, Fortnightly, Monthly, Quarterly or Never.
4. Set `Reconnect By` — the date the next touch is due. The 'Reconnect By due' view filters
   on it.
5. Put the useful detail in the **page body**: how we met, what they are working on, what
   matters to them. The person-psychology lens fields are retired; this is where that
   knowledge lives now.
6. Set `Relationship Status` and `Professional Domain` for people; `Community Type` for
   communities; `City` and `Timezone` when they matter.
7. Link back: `Involved In` (Trajectory rows), `Subject Of` (Logbook rows) fill themselves
   when you set `Involves` from the other side.
8. A one-off request ("call X on Friday") is a Trajectory **Task** with `Involves` pointing
   at this entity. Atlas carries the rhythm, not the one-offs.

## Rules

- An empty `Touch Every` means the relationship has no rhythm yet — set it or say why not.
- Never store a secret in an entity row; `Access = Sealed` keeps it out of agent payloads."""),

    ("Maintain a life area", "Protocol", "maintain-area",
     "Keep the 13 life domains and ventures current so every Area relation points somewhere real.",
     "An area needs renaming, a new venture starts, or an area has stopped being true.",
     None, "Me",
     """## Steps

1. All 13 areas live in the **Areas** database, nowhere else. Profile holds identity only.
2. Renaming an area is safe: relations attach to the page id, not the title. Rename the row,
   and the Work / Events / Knowledge / Entities counts follow it.
3. When a venture ends, do not delete it while its relations are populated. Point the rows at
   a successor first, then set `Status = Dormant`.
4. When a new venture starts, add a row with `Type` `Venture`, a `Key` of `area-<slug>` and
   `Status` `Draft` until the Chair confirms it.
5. Folded themes (Capital & Leverage, Self-Mastery, Relational Ecosystem, Collective
   Development, Strategic Intelligence, Infrastructure Sovereignty) live inside their parents.
   Never re-create them as separate rows.
6. Move a row between areas by editing its `Area` relation, not by renaming the area.

## Rules

- An area with `Status = Draft` is a proposal, not a fact. Agents may use it but should treat
  its name as provisional.
- Never delete an area: the Area rollups are the shape of the week."""),

    ("Keep an identity row true", "Protocol", "maintain-profile",
     "Review a Profile value, principle or trait, and record that it was reviewed.",
     "A `Review Cadence` date has passed, or a belief has visibly changed.",
     None, "Me",
     """## Steps

1. Profile holds who I am: Purpose, Identity, Vision, Value, Principle, Trait, Pattern.
2. Read the row, then read the Logbook events of the period the `Review Cadence` names.
3. If the row is still true, set `Last Updated` to today and note in the body that it was
   confirmed and what evidence confirmed it.
4. If it changed, edit the row in place — never re-create it, because `Served By` (the
   Trajectory rows it serves) and the Synthesis `Condenses Into` links point at it.
5. Set `Status`: `Draft` while proposed, `Active` once canonical, `Evolving` while changing,
   `Archived` when it stops being true.
6. If a Trajectory goal exists to serve this value, `Served By` on the profile side should show
   it. An empty `Served By` on an `Active` value is a gap worth naming.

## Rules

- Identity is the slow layer. Change it deliberately, and write down what changed.
- Never seal an identity row: agents need Profile at cold start to know what matters."""),

    ("Archive a row or database", "Protocol", "archive",
     "Retire something without losing it: drop a row, park a database, keep every backlink.",
     "A database is superseded, a row is finished or wrong, and deleting is being considered.",
     None, "Agent",
     """## Steps

1. Never delete a row that anything points at. Set its `Status` and keep it:
   Trajectory `Dropped` · Synthesis / Atlas / Profile `Archived` · Areas `Dormant`.
2. Before trashing anything, check what points at it. A row that other rows reference through
   a relation must be dropped, not trashed, so the links survive — a trashed row breaks them.
3. To retire a database, move it under the **Archive** page:
   `PATCH /v1/databases/{id}` with a `page_id` parent. The API refuses a `block_id` parent on
   both create and move, so only the Notion UI can mount a database under a toggle.
4. Move, do not trash. Everything archived is still recoverable in place: Days, Weeks,
   Months, Quarters, Years, State, Activity Types, Community, Notes Management all sit there.
5. Record what was retired and why in the Agent Spec's retirement table.

## Rules

- "Deleted" is not a status in this workspace. Every row keeps its id.
- Before any bulk drop, check the relation target counts on both sides."""),

    ("Write or improve a skill", "Protocol", "skill-authoring",
     "Turn a procedure I have now done twice into a row in the Skills database.",
     "The same multi-step work has been done more than once, or a skill row is out of date.",
     None, "Me",
     """## Steps

1. Check whether a row for this already exists. One skill per class of work: if two rows would
   answer the same question, merge them into one rather than creating a second.
2. Name the skill at the class level — the category of task, not today's instance. "Enrich an
   untriaged event", not "fix the 2634 rows". A name with a date, a count or a specific row in
   it is too narrow.
3. Fill `Name`, `Type`, `Key` (`skill-<slug>`), `Summary` (one line), `When to use`, and
   `Owner`.
4. Put the procedure in the **page body**: steps in order, then the rules that explain *why*
   each step exists. A rule without a reason gets deleted by the next agent.
5. Set `Status = Draft`. A skill is `Active` only after it has been used and survived.
6. Use it. Then update the body from what actually happened, and add a line to `Changelog`.
7. Delete rows that stop being true rather than leaving them to mislead.

## Rules

- Write for the reader who has no context. State the outcome, the non-obvious constraint, and
  what to do when the happy path is not available.
- A skill that repeats what the Agent Spec already says is not a skill. Point at the Agent Spec
  and keep only what the procedure adds."""),

    ("Change a schema safely", "Playbook", "schema-change",
     "Change Life-OS schema or data without losing a value: add, migrate, then remove.",
     "A property, option or relation is being added, renamed, moved or retired.",
     None, "Agent",
     """## Steps

1. **Measure before you touch.** Count how many rows hold the value you are about to move,
   rename or drop. If you cannot count it, you cannot lose it safely.
2. **Add first.** Add the new property, option or relation alongside the old one. Nothing
   points at it yet, so nothing can break.
3. **Migrate the values**, in checkpointed batches, and verify the new side holds everything
   the old side held before the old side goes anywhere.
4. **Remove last.** Drop the old property only after the new side is proven. If the two are
   dual twins of one relation, remember dropping one side deletes the twin *and its values*.

## The traps this order avoids

- **Renaming a select or status option in place clears the values on every row that holds it.**
  The API accepts the request, keeps the old name, and resets the rows to the default option.
  Add the new option, move the rows, then remove the old option. (335 Synthesis rows were lost
  this way and restored from a dump.)
- **A relation's target cannot be changed.** Rename the property, create a new relation to the
  new database, write every value, then drop the old property — which is what removes the twin.
- **A database's parent must be a `page_id` or the workspace.** A toggle block is refused on
  create and on move.
- **`POST /v1/databases` ignores everything but the title** in `properties`: patch the rest onto
  the data source afterwards.
- **Option lists are rewritten whole.** Rewriting one clears the rows that held the old names
  unless the ids are carried; and Notion matches option names case-insensitively, so a rename
  needs a stop-over name.
- **Views are not checked for you.** A filter naming a retired option shows nothing forever and
  reports nothing.
- **A checkpoint key must be namespaced.** Two phases sharing one key silently skip each other.

## Rules

- Every schema change is reversible until the removal step. Keep the removal step separate
  from the creation step, so a failure never leaves the workspace without a value.
- Run `tools/verify_final.py` afterwards. It re-reads the live workspace and trusts nothing
  it did not read."""),
]


def create_db():
    body = {
        "parent": {"type": "page_id", "page_id": HOME},
        "title": [{"type": "text", "text": {"content": "Skills"}}],
        "properties": {"Name": {"title": {}}},
    }
    resp = post("/v1/databases", body)
    db_id = resp["id"]
    ds_id = (resp.get("data_sources") or [{}])[0].get("id")
    print(f"  created Skills database {db_id} data source {ds_id}")
    patch(f"/v1/data_sources/{ds_id}", {"properties": {
        "Type": {"select": {"options": [
            {"name": "Protocol", "color": "blue"},
            {"name": "Playbook", "color": "purple"},
            {"name": "Reference", "color": "gray"}]}},
        "Key": {"rich_text": {}},
        "Summary": {"rich_text": {}},
        "When to use": {"rich_text": {}},
        "Status": {"status": {"options": [
            {"name": "Draft", "color": "gray"},
            {"name": "Testing", "color": "yellow"},
            {"name": "Active", "color": "green"},
            {"name": "Archived", "color": "gray"}]}},
        "Access": {"select": {"options": [
            {"name": "Shared", "color": "blue"},
            {"name": "Private", "color": "gray"},
            {"name": "Sealed", "color": "red"}]}},
        "Owner": {"select": {"options": [
            {"name": "Me", "color": "blue"},
            {"name": "Agent", "color": "green"}]}},
        "Domain": {"relation": {"database_id": AREAS_DB,
                                "data_source_id": AREAS_DS,
                                "type": "dual_property",
                                "dual_property": {"synced_property_name": "Protocols"}}},
    }})
    return db_id, ds_id


def main():
    ckpt = Checkpoint(CKPT)
    if os.path.exists(STATE):
        state = json.load(open(STATE, encoding="utf-8"))
        db_id, ds_id = state["db_id"], state["ds_id"]
        print(f"  reusing Skills database {db_id}")
    else:
        db_id, ds_id = create_db()
        json.dump({"db_id": db_id, "ds_id": ds_id}, open(STATE, "w"), indent=1)

    areas = {}
    for page in query_data_source(AREAS_DS):
        areas[plain_text((page.get("properties", {}).get("Name") or {}).get("title", []))] = page["id"]

    existing = {}
    for page in query_data_source(ds_id):
        existing[plain_text((page.get("properties", {}).get("Name") or {}).get("title", []))] = page["id"]

    made = 0
    for (name, kind, key, summary, when, area, owner, body) in SKILLS:
        if name in existing:
            print(f"  {name!r}: already present")
            continue
        if ckpt.skip(name):
            continue
        props = {
            "Name": {"title": [{"type": "text", "text": {"content": name}}]},
            "Type": {"select": {"name": kind}},
            "Key": {"rich_text": [{"type": "text", "text": {"content": key}}]},
            "Summary": {"rich_text": [{"type": "text", "text": {"content": summary[:200]}}]},
            "When to use": {"rich_text": [{"type": "text", "text": {"content": when[:2000]}}]},
            "Status": {"status": {"name": "Active"}},
            "Access": {"select": {"name": "Shared"}},
            "Owner": {"select": {"name": owner}},
        }
        if area and area in areas:
            props["Domain"] = {"relation": [{"id": areas[area]}]}
        resp = post("/v1/pages", {
            "parent": {"type": "data_source_id", "data_source_id": ds_id},
            "properties": props})
        ckpt.mark(name)
        made += 1
        patch(f"/v1/pages/{resp['id']}/markdown",
              {"type": "replace_content", "replace_content": {"new_str": body},
               "markdown_version": "v2"})
        print(f"  {'<' if made else '='} {name}  ({kind}, body {len(body)} chars)")
    ckpt.flush()
    print(f"\nskills created: {made}; rows now: "
          f"{sum(1 for _ in query_data_source(ds_id))}")


if __name__ == "__main__":
    main()
