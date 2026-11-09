# Task Ledger — the five-coordinate pass

Format: `N. [x] <unit> — done when: <observable check> — depends on: <#s> — premises: <intent rows>`

The first pass (the legal-parent matrix, Writer/Owner, Serves, Metric) is in the
ledger's earlier section and stays true. This ledger covers the second pass:
a reviewer audited the first pass's result, its claims were checked against the
live workspace, and the model it proposed was built.

| # | Unit | Done when | Dep | Premises |
|---|---|---|---|---|
| 1 | [x] | Every claim in the review checked against the live API; the verdicts written to `_kernel/review_audit.txt` | – | C8 |
| 2 | [x] | The published proposal's campaign-Area claim corrected on the spec page (28 of 30 do have an Area) | 1 | C8 |
| 3 | [x] | `Anchor` added: a self-relation to the root Goal, dual `Anchored` | 1 | C9 |
| 4 | [x] | `Areas.Charter` added (→ a Trajectory Goal, dual `Chartered`); the 13 Areas chartered onto the four outcome roots | 3 | C9 |
| 5 | [x] | `Closed On` and `Measured On` added; `Closed On` stamped on the 9 rows retired today, empty elsewhere | 3 | C9 |
| 6 | [x] | `Cycle Key` rollup and the `This Week` formula added; the formula marks exactly the 26 rows in the current week | 3 | C9 |
| 7 | [x] | The matrix rewritten in each `Type` option's description, with "Anchor resolvable" as the requirement before Active | 3 | C9 |
| 8 | [x] | `Audience` removed (empty on all 1,071 rows); `Channel` converted to a select | 1 | C8 |
| 9 | [x] | The views `Compass` and `Identity (see Profile)` deleted | 1 | C8 |
| 10 | [x] | Anchor derived for every live row; 399 resolve, 136 do not and wait in the Wire queue | 3,4 | C9 |
| 11 | [x] | Area inherited where the Parent has one (103 rows) | 3 | C9 |
| 12 | [x] | The Logbook money spine: 996 Money rows carry Subtype, Value and Unit; the `Amount` formula no longer tests for the retired type `Financial` | 1 | C10 |
| 13 | [x] | The queues became views: This Week, Overdue, This Quarter, Needs wiring, Plan, Measure | 3 | C9 |
| 14 | [x] | The three proven duplicate Goals retired with their text preserved in the committed counterpart's body | 1 | C11 |
| 15 | [x] | The Agent Spec, the data-model reference, the four protocols and the root skill re-synced; the hard-coded counts removed from the reference | 7 | C9 |
| 16 | [x] | The spec page carries the second-pass record: the claim-by-claim verdict, the three decisions answered, what was not done | 1 | C8 |
| 17 | [x] | `verify_trajectory.py` rewritten for the five coordinates: 57 checks, all green | 10,12,13 | C9 |
| 18 | [x] | The whole-workspace verifiers re-run green | 17 | C8 |

## Units deliberately not done

| Unit | Why not | Evidence |
|---|---|---|
| `Subtype` on the 399 Interaction and 122 System Logbook rows | Both populations are mis-typed — the Interaction rows read as research notes, the System rows as sleep markers. A typing decision, not a classification. | `_kernel/review_audit.txt` |
| Rebuild the Home dashboard's views | A linked-database block on a page cannot be bound to a named view through the API. The views exist; the drag is five seconds. | `_kernel/phaseD_report.txt` |
| Choose which Route scenario per year is the plan | The three Routes in Years 2 and 3 are mutually exclusive by construction, and all are Active. That is a strategy decision, not a schema one. | the spec page |
| Write `Link`, `Channel` and `Closed On` on the 53 legacy Done Content rows | Nothing to backfill — the bodies are empty and no URL was ever recorded. The engine must write them on publish. | `_kernel/review_audit.txt` |
| Nest the 12 Year-N Goals under the brand outcome | It would roll one filter over the whole branch, but it changes what the user's roadmap says about itself. 12 Parent edits, one click each. | the spec page |
| Set the status default option to Inbox | Read-only over the REST API: four spellings accepted, all ignored. One click in the Notion UI. | `_kernel/claims.md` |
| Retype the 399 Interaction rows into Synthesis | 399 rows re-homed is a judgement about the user's own filing, not a migration. | `_kernel/review_audit.txt` |

---

## The stage library (2026-11-08)

| # | Unit | Done when | Dep |
|---|---|---|---|
| L1 | [x] | The corpus extracted at a pinned commit: 17 stages, 48 lines, 816 cells, 5 axes, no line unmapped | – |
| L2 | [x] | Four Life-OS databases created with dual relations (`tools/stage_library_sync.py`) | L1 |
| L3 | [x] | Every cell's named capacity, failure mode, integrity markers, pathology markers and expression reached Notion (0 empty) | L2 |
| L4 | [x] | `tools/verify_stage_library.py`: 16 checks green — counts, no rename in place, complete axis coverage, the corpus commit matches | L3 |
| L5 | [x] | The sync is idempotent: a second pass writes nothing (`+0 ~0 =816`) | L2 |
| L6 | [x] | The partial duplicate database set archived; the state file flat again | L2 |

**Units deliberately not done (step 1):**

| Unit | Why not |
|---|---|
| The Trajectory's axis spine | step 2 — additive properties, the 5 axis Goals, the re-parenting, and the Anchor re-derivation |
| The lens capability | step 6 — `holon/capabilities/lens.py`, its command, its MCP tool, its tests |
| Any stage reading | the corpus's own `diagnose` emits `lines_diagnosed: []` **by contract**; a reading needs the operator's confirmation, and none has been given |
| The audience root's axis | `traj-create-an-actual-relationship-with-the-audience-based-on` serves *Service*, which sits between Social and Systemic. Guessing it would be exactly the "hardcoded short-sighted perspective" the operator asked to avoid — surfaced as an open question instead |
| Ratifying the five axis statements | `_kernel/five_axes.md` is a proposal in a committed record; the operator ratifies |

**Defects found by real runs, recorded so they are not rediscovered:**

| Defect | The guard |
|---|---|
| A null property value is refused and Notion's aggregated error names a *different* property (`Name.id`) than the offender | `upsert` drops absent fields at the source |
| `/v1/search` for a data source returns no `name` — the title is on the parent database — so `find_db` never matched and every run re-created the four databases | `find_db` resolves the title through the parent database; `_load_ids` tolerates the older state shape |
| A row-comparison that read one side in `plain_text` and the other in `text.content` never matched, so a "no-op" refresh rewrote all 886 rows | `_same` reads each side in its own dialect |
