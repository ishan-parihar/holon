# Task Ledger — Life-OS Notion Re-architecture

Status: `[x]` done · `[~]` in progress · `[ ]` pending

```
0.  [x] Discover live state (schemas, row dumps, relation graph)        — done when _kernel/pages/*.jsonl exists for all 6 DBs
1.  [x] Resolve handoff/live divergences into an Intent Table            — done when _kernel/intent.md records A1-A6, D1-D5
2.  [x] Schema prerequisites (Logbook `Work` option, Synthesis P1-P4)   — done when both option sets exist live
3.  [x] Phase 3.8 create 22 Profile rows (19 Value + Purpose + Identity + Vision) — done when Profile holds 41 rows
4.  [x] Phase 3 data migration apply                                    — done when 9,935 rows patched, 0 failures
5.  [x] Phase 3 VERIFY                                                  — done when _kernel/verify.txt reads "VERIFICATION PASSED"
6.  [x] Phase 4.1 rewrite data-source descriptions (6 databases)         — done when each DB description names the standardised properties
7.  [x] Phase 4.2 archive State/Days/Weeks/Months/Quarters/Years         — done when all 6 live under the Archive container
8.  [x] Phase 4.3 prune dead relations (4)                              — done when each was verified 0-populated, then dropped
9.  [x] Phase 4.4 drop legacy Profile properties (7)                    — done when absent from the schema
10. [x] Phase 4.5 remove legacy Logbook Type + Synthesis Priority options — done when only the canonical scales remain
11. [x] Phase 4.6 approved removals (6 Atlas rows, 1 Context twin DB)    — done when in_trash=True on all 7
12. [x] Repair view filters naming retired values                        — done when 0 views reference a retired value
13. [x] Disable sub-item display on the flat Trajectory views            — done when 9 views report display_mode=disabled
14. [x] Create the Life-OS Agent Spec page                              — done when the page carries the shared dialect
15. [~] Final verification + report                                      — done when _kernel/verify_final.txt is green
```

## Deviations from the handoff, each evidence-backed
- **D1** The 90 untyped Trajectory rows are 77 contacts (Atlas counterparts already existed) + 13 intent rows. Copying all 90 into the Atlas would have created 77 duplicates.
- **D2** Profile held no Value rows, so the 19 Values + 3 statements were copied into Profile (originals kept, Dropped). Without this `Serves` cannot be populated at all.
- **D3** Logbook had 0 `Type = Body` rows and an empty `Subtype` column on all 7,984 rows, so sealing keyed on clinical markers (116 rows) instead.
- **D4** `Owner` was derived from the `System` property rather than the `Key` prefix: 180 rows whose `System` is forge/campaigns/compass have an empty `Key`, and the prefix-only rule would have labelled them `Me`.
- **D5** `PATCH /v1/databases` accepts only a `page_id` parent, so the six legacy databases are archived under an Archive **page**, not an Archive toggle block.
- **D6** The handoff listed the sub-item display toggle as a UI-only action; the views API (Notion-Version 2026-03-11) exposes `subtasks.display_mode`, so it was done in the API.
- **D7** Data-source descriptions are set on the database (`PATCH /v1/databases`), not the data source — the API rejects the latter.

---

# v2 re-architecture — execution ledger (2026-11-06 → 2026-11-07)

```
16. [x] Grounded inventory of every database in the workspace        — done when _kernel/db_inventory.json and §0 of v2_reconciliation.md agree
17. [x] Fix the Notes Management content gap                          — done when 248 content-bearing Synthesis rows carry their bodies, 0 short
18. [x] Create Areas (7th live database), seed 13, fold 6 themes      — done when Areas holds 13 rows (5 Domain, 8 Venture)
19. [x] Repoint all 6,085 Area relations Profile → Areas              — done when 0 Profile Area rows remain and the Profile twins are gone
20. [x] Collapse the goal types; backfill horizons from the titles    — done when 44 Goals, 33 with a Cycle, 9 Cadence Year rows added
21. [x] Drop the 17 lens fields and the 5 computed fields            — done when absent from all seven schemas
22. [x] Rename Context → Atlas; rename 6 properties; add 3            — done when Due/Link/Planned Work/Captured/Source/Reconnect By exist
23. [x] Retype Atlas.Type, Trajectory.Type/Priority, Logbook.Type     — done when only the canonical ladders remain
24. [x] Synthesis status queue: Raw/Distilled/Applied/Archived        — done when every row sits in the queue
25. [x] Remove Synthesis.Priority (45 values, approved)               — done when the property is absent
26. [x] Move Logbook.Content and Trajectory.Description to page bodies — done when 930 bodies written, 0 failures, both columns dropped
27. [x] Repair every view that named a retired value                   — done when 974 views scanned, 0 offenders, 2 new views added
28. [x] Rewrite all seven database descriptions and the Agent Spec    — done when each description states its own contract
29. [x] Update the v2 page with the grounded corrections               — done when the page ends with "Corrections, 2026-11-06"
30. [x] Final verification                                              — done when _kernel/verify_final.txt is green (79 checks)
```

## What the API taught this pass — each one cost something
- **L1** A `status` option cannot be renamed in place. The request is accepted
  and the option keeps its old name — and the rows holding it are reset to the
  default option. 335 Synthesis rows lost Distilled/Applied/Archived this way
  and were restored from the pre-change row dump. The safe order is: **add the
  new option, move the rows, remove the old option.** (`tools/restore_synth_status.py`)
- **L2** Removing an option from a status property also fills the rows that had
  no status with the default option — an unset value is not a stable value.
- **L3** Checkpoint keys must be namespaced per phase. Two phases that used the
  bare page id as the key silently skipped each other's work: 11 roadmap goals
  were typed and linked but never given their Cycle.
- **L4** A relation's target cannot be changed in place either. The property is
  renamed, a new one is created against the new database, the values are
  written, and only then is the old property dropped — dropping it is what
  removes the twin on the other side.
- **L5** A database can only be created and moved under a `page_id` or the
  workspace. A toggle block is refused on create *and* on move, so the API
  cannot mount a database under the Life-OS toggle.
- **L6** `POST /v1/databases` ignores everything but the title in `properties`;
  the rest must be patched onto the data source afterwards.
- **L7** A view's filter cannot be set through a JS selection — Notion's editor
  ignores it. A real mouse drag (or a sweep of Backspace/Delete key events) is
  what the editor acts on.
- **L8** Notion virtualises long pages: only the blocks near the viewport are in
  the DOM, and the scroll lives on `.notion-scroller.vertical`. An append that
  does not scroll to the true end lands inside whatever table happens to be
  rendered — which is how four table cells of the v2 page were damaged, and
  how they were repaired (the cells are now byte-identical to their originals).
- **L9** A view can be renamed and re-filtered through the API, but it cannot
  be moved to another database. A view whose filter names an option that no
  longer exists shows nothing forever.

---

# v2 documentation + Skills database (2026-11-07)

```
31. [x] Agent Spec rewritten for agents (architecture, dialect, relations, three speeds, protocols, API mechanics, retirement map) — done when the page carries all eleven sections (19,099 chars)
32. [x] Skills database created and seeded with 14 protocols            — done when the database holds 14 rows with bodies
33. [x] Skills.Domain -> Areas (twin Areas.Protocols)                  — done when the reverse relation exists
34. [x] Live schema dumped as ground truth                             — done when _kernel/lifeos_schema.md is regenerated from the API
35. [x] life-os-notion skill packaged                                  — done when SKILL.md + 3 references + 2 scripts are in ~/.agents/skills/
36. [x] Evaluation: 3 prompts, with-skill vs baseline, graded          — done when the benchmark shows the delta
37. [x] Final verification with the eighth database                    — done when _kernel/verify_final.txt is green (89 checks)
```

## What the Skills database is
The Agent Spec says *what the system is*; the Skills database says *what to do*.
Fourteen protocols: capture a life event · capture an intention · triage the inbox ·
log a note · distill a note · enrich an untriaged event · run the weekly review ·
plan a quarter · maintain an entity · maintain a life area · keep an identity row true ·
archive a row or database · write or improve a skill · change a schema safely (a playbook).

Each row carries its trigger in a property (`When to use`) so an agent can decide whether
to open it without loading every body; the procedure itself lives in the page body, which
is the same rule the rest of Life-OS follows - prose in the body, values in the columns.

## What the evaluation showed
Three realistic prompts, each run with the skill and without it, graded mechanically
against 19 assertions: **with the skill 19/19 (100%), without it 11/19 (58%)**.

The baseline knew the general shape of an option rename (add, move, remove) but did not
know this workspace's measured behaviour: that the API accepts an in-place rename, keeps
the old name and resets the rows; that option names match case-insensitively; that a view
filter naming a retired option shows nothing forever. On the everyday prompts the gap was
wider - the baseline had no idea which database a workout belongs in, that prose lives in
the page body, that Access/Sealed is a field to set, or that a key convention exists.

## L10 — moving a page drops the integration's share
Moving a page or database in Notion re-parents it, and the integration's grant does not
follow: the API then answers `404 object_not_found` for objects that plainly exist, while
`/v1/users/me` still returns the bot. The fix is on the UI side (share the page that now
holds them). The symptom is indistinguishable from "the objects are gone", so check
`/v1/users/me` before believing a 404.
