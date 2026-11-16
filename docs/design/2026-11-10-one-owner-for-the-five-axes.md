---
status: proposed
date: 2026-11-10
description: "AX-001 through AX-005 are owned twice, in two repositories, with different state vocabularies and different fields. Holon should own the axis identity; the sidecar's lens/axes becomes a derived view. The consolidation plan and its field migration are spelled out."
tags: [goal-pipeline, axes, ownership, consolidation, stage-diagnostics]
pair: 2026-11-10-the-logbook-architecture
---

# One owner for the five axes

2026-11-10. **The five axes are currently owned twice.** `AX-001`–`AX-005` exist in this
repository and in the `stage-diagnostics` sidecar, with the same identifiers and the same
titles, but different state vocabularies and different fields. Two owners of one identity is a
drift generator, and the drift has already started: the sidecar's copies were created on
2026-11-08 and holon's on 2026-11-10, and they have never agreed on anything.

This record proposes which repository owns the axes, and how the sidecar's copies become
derived rather than co-owned. It proposes; it moves nothing.

## 1. The duplication, measured

Both sets were read directly.

| |holon `goal-pipeline/axes/`|sidecar `lens/axes/`|
|---|---|---|
|Files|`AX-001-psychological.md` … `AX-005-systemic.md`|`AX-001-psychological.md` … `AX-005-systemic.md`|
|`id`|`AX-001` … `AX-005`|`AX-001` … `AX-005` — **identical**|
|`title` / `name`|Psychological, Spiritual, Social, Resourcefulness, Systemic|**identical**|
|`lifeos_key`|`axis-psychological` … `axis-systemic`|**identical**|
|`state`|**all 5 `proposed`**|**all 5 `named`**|
|State vocabulary|`proposed, stated, current, superseded`|`named, stated, attested, retired`|
|Fields not in the other|`capacity`, `rate_metric`, `rate_target`, `review`, `serves`, `compounded-by`|`stage_lines`, `reading_state`, `note`|
|Statement|each axis has its own substantive statement (e.g. AX-001: *"Know myself as a developing system…"*)|`statement: "see docs/five_axes.md"` (that document lives in the sidecar's repository, not in this one)|
|Created|2026-11-10T02:15|2026-11-08T09:08–09:09|
|Governed by|`genome/blueprints/goal-pipeline.toml` → `[kinds.axis]`|`genome/kinds/010-stage-diagnostics.toml` → `[kinds.axis]`|

The identifiers are the same strings. A `lifeos_key` of `axis-psychological` therefore resolves
to two different entities in two different stores, and a join across them is ambiguous by
construction.

### 1.1 A collision waiting to happen

The sidecar's vendored `scripts/genome` embeds the upstream `ontology` blueprint, whose axiom
kind also uses the id pattern `AX-{n:03}` — the same pattern the sidecar's `axis` kind uses.
The sidecar does not instantiate the `ontology` kind today (its kinds file declares only
`axis`, `reading`, `capacity-check` and `pathology-finding`), so there is no collision in
practice. But the two id schemes are the same three-letter prefix in the same namespace, and
one blueprint extension away from being a live defect.

That is a second, independent reason to consolidate: **one id prefix, one owner.**

### 1.2 Why the sidecar's fields are load-bearing there

The sidecar's `stage_lines` and `reading_state` are not decoration. Its
`[views.axes-unattested]` selects on `reading_state != confirmed` and renders `name`,
`stage_lines` and `reading_state`; its `axis` kind declares both fields as **required**
(`text!` and an enum). The `stage_lines` values are the stage-library lines each axis
aggregates — for AX-001, `cognitive, intrapersonal, emotional-interpersonal, somatic, needs,
values, willpower, moral, developmental, health, physical-vitality`.

Holon's `axis` kind has **no** `stage_lines` and **no** `reading_state`. A consolidation that
simply deleted the sidecar's copies would break the view that tells the operator which axis
has never been read.

**So the consolidation is not a deletion. It is a move of identity with a field migration.**

## 2. Which repository should own the axes

### The case for holon

- **The axes are already connected to holon's goal-pipeline.** `AX-001` serves `TL-0001`
  ("Systemic impact"), and six initiatives compound from the axes. The relation graph is
  live: `genome show AX-001` prints `serves → TL-0001` and `compounded-by ← IN-003`.
- **Holon's state vocabulary is the goal-pipeline's own.** `proposed → stated → current →
  superseded`, with `current` and `superseded` human-only. The sidecar's `named → stated →
  attested → retired` is a *reading-attestation* ladder, a different concept wearing the same
  word `stated`. Two ladders that both contain `stated` and mean different things is the
  definition of drift.
- **Holon's blueprint already declares the kind.** `genome/blueprints/goal-pipeline.toml`
  carries `[kinds.axis]` with `path = "goal-pipeline/axes"`, the `AX-{n:03}` id, the four
  states and the `serves` / `compounded-by` relations. The sidecar's kind declares the same
  path shape for a different store.
- **Holon's card does not leak them.** The published card at
  `$HOME/.cache/genome/cards/holon.json` (9,210 bytes, `privacy: internal`) carries the axis
  kind's **counts** (`"axis": {"proposed": 5}`) and **no row titles** — measured: the strings
  `AX-001`, `Psychological`, `Systemic impact`, `Wealth` and `Power` are all absent from it.
  The card's `records` list is empty. The axes are therefore publishable as *shape* without
  publishing the operator's content.
- **Holon's privacy mode is satisfiable on a public remote.** `genome.toml` has
  `[card] privacy = "internal"`, and `PRIVACY = ("local", "private", "internal")`. The
  genome's own guard refuses `privacy = "local"` **with** a git remote
  (`holon/vendor/genome.py`: *"privacy = \"local\" and this repo has a git remote: subjective
  data never leaves the machine"*). The sidecar satisfies `privacy = "local"` **only because
  it has no remote** — measured: `git config --get remote.origin.url` exits 1. That is a
  fragile posture: the moment the sidecar gets a remote, the sidecar's own genome refuses to
  operate until a human changes the mode.

### The case for the sidecar

Stated fairly, because the sidecar's claim is real:

- The sidecar's axes carry `stage_lines`, which is the *only* place in either corpus where the
  stage-library lines are aggregated per axis. Holon has no such field.
- The sidecar's `reading_state` carries the operator's attestation state per axis, which is
  the sidecar's actual subject.
- The sidecar's `statement` field points at `stage-diagnostics/docs/five_axes.md`, a document
  holon does not carry.

**The reconciliation.** The axes are *identity* (what the five axes are, what they mean, what
they serve) and they are *instrumentation* (which stage lines each covers, whether the
operator has read it). Identity belongs to holon, where the axes already carry relations to
the telos and the initiatives. Instrumentation belongs to the sidecar, which is the only corpus
that has it. The two are separable, and the duplication arose because each corpus needed a
little of the other's half and each minted its own copy of the whole.

## 3. The consolidation plan

Four steps, in order. Each is small and reversible until the last.

### Step 1 — holon's `axis` kind gains the two missing fields

Add to `[kinds.axis]` in `genome/blueprints/goal-pipeline.toml` **and** to the installed kind
file `genome/kinds/010-goal-pipeline.toml`:

- `stage_lines = "text"` — the aggregated stage-library lines for the axis.
- `reading_state = "enum:un-attested|proposed|confirmed"` — the sidecar's attestation state,
  named the same so the migration is a copy rather than a translation.

Both are **optional** (`text`, not `text!`): an axis in holon does not have to carry them, and
making them required would fail every existing axis on the next lint. The blueprint and the
installed kind must both be edited — the trap the 2026-11-08 plan already documented is that
`genome init --blueprint` is creation-only, so an installed kind's file does **not** update
from the blueprint.

The sidecar's values are already in the sidecar's files, so the copy is mechanical:
`stage_lines` is a comma-separated string, `reading_state` is currently `un-attested` on all
five.

### Step 2 — migrate the two field values

For each of the five axes, copy `stage_lines` and `reading_state` from the sidecar's file into
holon's, using the genome's own commands so the write is logged and the values are typed:

```
genome set AX-001 --set stage_lines="cognitive,intrapersonal,…" --set reading_state=un-attested
```

(through `AX-005`). `genome set` is the sanctioned writer; a hand-edited frontmatter would
leave the entity's history without the record of who changed it.

**A check first.** holon's `axis` kind has `capacity`, `rate_metric`, `rate_target` and
`review`; the sidecar's has `note`. Neither side's fields are lost by the consolidation:
holon's four stay, the sidecar's `note` is empty on all five (measured), and the sidecar's
`statement` is the pointer `see docs/five_axes.md` while holon's is a substantive statement per
axis. **Holon's `statement` wins** — it is the real one — and the sidecar's pointer is dropped
rather than migrated.

### Step 3 — the sidecar's `lens/axes/` becomes derived

The sidecar stops owning the axes. Two workable shapes:

**(a) A local projection.** The sidecar reads holon's axes and writes `lens/axes/` as a
generated view, regenerated by `genome emit` and excluded from `never_commit` discipline in
the same way the sidecar's other views are. The sidecar's `axis` kind is retired; its
`reading`, `capacity-check` and `pathology-finding` kinds keep their `axis` relation pointing
at the projected ids.

**(b) A join at read time.** The sidecar's CLI resolves an axis id against holon's store
rather than holding a local copy. This is cleaner but needs a cross-repository read path, and
it makes the sidecar depend on holon's checkout being present — a coupling the sidecar
currently does not have.

**(a) is the recommendation**: it keeps the sidecar's independence, it keeps its views
working unchanged, and the ids stay stable so the `reading` records do not need rewriting.

### Step 4 — the sidecar's `AX-` id scheme stops competing

Whether or not the `ontology` blueprint is ever instantiated in the sidecar, the `AX-` prefix
is taken. The sidecar's vendored `scripts/genome` carries the `ontology` blueprint with
`[kinds.axiom] id = "AX-{n:03}"`. Two options:

- Rename the sidecar's axis ids (breaking every `reading` relation), or
- Leave the ids and record that the `ontology` kind must not be instantiated in the sidecar
  while the axis kind exists.

The second is cheaper and honest. If the `ontology` blueprint is ever wanted in the sidecar,
the axis ids move then — and by then holon owns them, so the move is holon's decision, not the
sidecar's unilateral one.

### What is deliberately not proposed

- **No state migration.** The sidecar's five `named` axes do not become holon's `proposed`
  axes through a state move. They already *are* holon's `proposed` axes: holon's copies were
  created 2026-11-10 and are in `proposed` state, which is correct for axes that have been
  named but not yet stated. The sidecar's copies are the redundant ones.
- **No change to the sidecar's readings.** Its three `reading` records and 23 capacity cells
  keep their axis relations; only the *source of truth* for the axis entity moves.
- **No change to holon's goal-pipeline.** `AX-001` still serves `TL-0001`; the six initiatives
  still compound from the axes.

## 4. Decisions requested

1. **Holon owns `AX-001`–`AX-005`** — identity, state ladder, relations. Ratify, or state the
   case for the sidecar owning them and the reasoning to follow.
2. **The two extra fields land on holon's `axis` kind** as optional, edited in both the
   blueprint and the installed kind file.
3. **The sidecar's `lens/axes/` becomes a generated projection** (option (a)), not a
   cross-repository join.
4. **`reading_state` keeps its name** on both sides, so the migration is a copy rather than a
   translation, and the two `stated` states stop meaning different things.

## 5. Method

Both sets of axis files were read in full and compared field by field. The state vocabularies
and field sets were taken from the two governing kind definitions
(`genome/blueprints/goal-pipeline.toml` and the sidecar's
`genome/kinds/010-stage-diagnostics.toml`), not from the records themselves, so the comparison
is between the schemas. The relation graph was read through the genome's own `show` command
rather than by parsing the files. The card's contents were inspected as JSON to establish what
it does and does not carry. The sidecar's privacy posture was established by executing
`git config --get remote.origin.url` (exit 1, no remote) and by reading the genome's own
refusal at `holon/vendor/genome.py`. The `AX-` collision was found by searching the sidecar's
vendored `scripts/genome` for the `AX-{n:03}` pattern, which surfaced the embedded
`ontology` blueprint's axiom kind.
