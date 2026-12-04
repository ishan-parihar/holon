---
status: executed
date: 2026-11-08
---

# The stage library: KosmOS → the Life-OS, and what it found

2026-11-08. The first deliverable of the approved plan. No kernel code changed, no guard
test is owed (no run, no defect in a mechanism — a projection was built and verified).

## 1 · What the corpus actually is

`<the KosmOS knowledge base>` — a git-tracked project-genome knowledge
base with its own `kosmos` CLI and its own CONSTITUTION (10 rules, amendable only by the
user). Measured, not assumed:

| Piece | Count | Source |
|---|---|---|
| the canonical stage ladder | **17 stages** | `_Ontology/stages.md` — MHC orders 0–16, IST, altitude colours, Kegan orders, identity bands |
| lines of development | **48** | `_Ontology/lines/*.md` (the taxonomy file's `registered_lines()` agrees) |
| stage × line cells | **816** | `_Ontology/stages/by-line/<line>/<NN>-<slug>/_index.md` |
| the master vertical | an **axis**, not a line | `axes/hierarchical-complexity.md` — demoted on 2026-09-28 because "a line of MHC order must climb a ladder defined by MHC order" |
| the twin dynamics | Agape / Eros | `dynamics.md` — descend-and-include, ascend-and-transcend, four pathologies |
| the Self doctrine | 5 organs | `self.md` — Profile · Logbook · Synthesis · **Path** · Context |

Each cell carries the structure the lens needs: a **named capacity**, a **failure mode**,
**integrity markers** (what a higher centre of gravity must keep — the include side), the
**four pathology markers** (dark-addiction, dark-allergy, golden-addiction, golden-allergy),
and **diagnostic cues**. Coverage measured across all 816 cells: 816 with integrity
markers, 815 with all four pathology markers, 135 with a named failure mode, 38 with a
named capacity — the corpus's real depth, not a claim.

## 2 · What was built

Four new Life-OS databases (`tools/stage_library_sync.py`), all dual-relation, all
keyed for idempotent upsert:

| DB | Rows | Holds |
|---|---|---|
| **Stage Ladder** | 17 | stage, slug, altitude, identity band, MHC order/name, Kegan |
| **Stage Lines** | 48 | kind, quadrant, what it measures, ratified flag, → its Axis |
| **Stage Cells** | 816 | → Line, → Stage, altitude, named capacity, failure mode, integrity markers, pathology markers, diagnostic cues, expression |
| **Axes** | 5 | the operator's five, each → its lines |

`tools/verify_stage_library.py` proves the projection against the corpus: **16 checks,
all green** — row counts per database, no key on one side only, **no rename in place**,
the markers and expressions reaching Notion, every line in exactly one axis, each axis's
line span, and the corpus commit the library was built from.

## 3 · Three findings that change the design

**(a) The operator's stage has never been attested — anywhere.**
`World/Entities/person-ishan-parihar` carries `altitude: un-attested` and
`stage_lines: {}`. The corpus calls `un-attested` "a first-class state" and its own
diagnose returns `lines_diagnosed: []  # ← agent fills; empty by contract`. So the first
reading is a *first-ever attestation*: there is no current stage to move from, and any
tool that reports one today is inventing it. The Axes database therefore seeds
`Reading State = un-attested`, not `confirmed`.

**(b) The corpus already names the operator's first-person home as the Life-OS.** Its
three-mirrors doctrine: "First-person operative → LifeOS vault + identity pool (daily
self-management, NOT here)"; the holon is the *third-person research mirror*. That is
the user's own instruction ("the diagnostic tooling would be offloaded onto the life-os")
already written down in the corpus — so the division is not a new decision, it is the
corpus's existing law being honoured.

**(c) `diagnose` is a context-pack generator, not a judge.** It surfaces the cell
material and the ground reality and then says, in effect, *you synthesize*: "Emit
findings as Synthesis entries / rung-status attestations — never silent stage_lines edits
(CONSTITUTION rule 7)." So the lens capability must wrap this, not reimplement it: read
the context pack, propose, hand the proposal to the operator for `--human` confirmation.
That is the same contract the genome's `human_only` gates already enforce.

## 4 · The two bugs the first run found, and the guards they earned

1. **A null property value is refused, and the error names the wrong property.** The
   first sync created 37 of 816 cells and failed 779 with
   `body.properties.Name.id should be defined` — the offending key was an empty
   `Named Capacity`, and Notion's aggregated error pointed at `Name`. Fixed by dropping
   absent fields at the source (an absent property *is* an unset field).
2. **A `/v1/search` result for a data source carries no `name`** — the title lives on the
   parent database. `find_db` matched on `x["name"]` and so never matched, which made
   every run re-create the four databases; the state file then held both shapes and a
   later run's `ids` was the whole document. Fixed by resolving the title through the
   parent database, and by a `_load_ids` that tolerates the older shape. The partial
   duplicate set (37 cells, 0 axes) was archived; one set remains, and the state file is
   flat again.

Both are the class the ledger in `AGENTS.md` exists for: a claim about an interface that
the interface did not support. They are recorded here because they were found by a real
run against the live API, and the next agent must not rediscover them.

## 5 · What is deliberately not done

- **No Trajectory change.** The axis Goals, the additive properties
  (`Axis` / `Stage Line` / `Current Stage` / `Next Rung` / `Reading State`) and the
  re-parenting of the four milestone roots are step 2, and are not begun.
- **No axis statement is final.** `_kernel/five_axes.md` is a proposal in a committed
  record: the operator's telos sentence decomposed, with the line→axis mapping and the
  quadrant coverage for each. The operator ratifies; nothing here infers it.
- **No model in the lens yet.** The decision-model scoring that turns surfaced cell
  material into a *proposed* rung is step 6. The corpus's own diagnose emits an empty
  `lines_diagnosed` by contract, so an unbuilt lens produces no reading — which is the
  correct behaviour, and better than a guessed one.
- **The `system` line's redundancy question is answered but not acted on.** The operator
  meant the Trajectory's old `System` column, which is already removed; the KosmOS
  `system` *line* is part of the authoritative model and stays inside the Systemic axis.

## 6 · Open for the Chair

| # | Question | Why it is the Chair's |
|---|---|---|
| 1 | Ratify the five axis statements and the line→axis mapping in `_kernel/five_axes.md` | it is the operator's own telos, decomposed; the mapping is a proposal |
| 2 | Name the Systemic axis's milestone root, so `Governance, Policy and Systems` can be re-chartered to it | the impact leg has no home today; naming it is a direction change |
| 3 | Approve the first-ever stage attestation pass | `un-attested` is a first-class state; a reading changes only with the operator's confirmation |
| 4 | Whether an axis's stage is one number or a reported spread (floor / median / ceiling per axis) | a single number can hide a spread; the honest default needs the operator's call |
