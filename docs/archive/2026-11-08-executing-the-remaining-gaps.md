# Executing the remaining gaps — the outline-plan

Ponytail. Six units, ordered so each is useful the moment it lands. Each names the file, the
command, the guard, and the one-line signal that it worked. Nothing here waits on a later unit.

**The trap this plan has to avoid:** `genome init --blueprint` is creation-only, so an installed
kind's file does **not** update from the blueprint. Edit one and not the other and the two drift
silently — which is exactly what happened to the views this session (seven views rendered
nothing for two hours). Every unit below edits both files, and unit 1's guard proves the check.

---

## Unit 1 · the lens's join key

**Files:** `genome/blueprints/stage-diagnostics.toml` **and** `genome/kinds/010-stage-diagnostics.toml`
(lens repo); both in one edit, always.

**Change:** add `lifeos_key = "text"` to `axis` and `reading`.

    fields = { …, lifeos_key = "text", note = "text" }

**Then:** seed the five axes with their keys — the Life-OS already carries them
(`axis-psychological` … `axis-systemic`), verified live.

    genome set AX-001 --set lifeos_key=axis-psychological      # × 5

**Guard:** the drift check the design record promised. Compare the dict in `src/lens.py:47`
against `docs/five_axes.md` and fail on any difference — R5, one owner for one question, proven
by a test rather than asserted in prose.

**Signal:** `genome lint` clean, and `find axis --json` shows all five keys.

---

## Unit 2 · a confirmed reading reaches the Life-OS

**File:** `src/lens.py` (`cmd_confirm`), ~10 lines at the end.

**Change:** after the entity moves, patch the axis Goal the `lifeos_key` resolves to —
`Reading State → confirmed`, `Current Stage → the confirmed rung`. The repo already carries the
Notion writer; no new module, no new dependency.

**Shape:** behind `--lifeos-key <key>`, so a run with no Life-OS still works, and
idempotent — re-confirming the same rung writes nothing.

**Guard:** the test confirms a reading and then **reads the Life-OS row back** and fails if the
state and the stage are not what was claimed. This is the same shape the confirm fix already
uses, and it is the guard R1 never had.

**Signal:** `lens confirm psychological 5 --human Ishan` → the axis Goal in Notion shows
`Reading State: confirmed`, `Current Stage: 5`.

**Not built:** the reverse read. Pulling `Current Stage` back as the default would make
confirmation a rubber stamp on the lens's last guess. The operator names the rung.

---

## Unit 3 · the goal-pipeline can hold a stage goal

**Files:** `genome/blueprints/goal-pipeline.toml` **and** the installed kinds file (holon
overlay).

**Change:** two fields on the existing `initiative` — no new kind.

    fields = { …, axis = "text", next_rung = "int", note = "text" }

plus one view, one line:

    [views.stage-goals]
    kind = "initiative"
    where = ["axis!=", "next_rung>0"]
    wake = true

**Guard:** a measure that no initiative carries a `next_rung` without an `axis` — an all-entry
field may be empty, so an incompatible pair must be *checked*, not declared.

**Signal:** `genome view stage-goals` lists the goals, and a new initiative can be filed with
`--set axis=axis-social --set next_rung=12`.

**Not built:** a `stage-line goal` kind. It would cost an id prefix, a path, states,
transitions, views and tests for what two fields and a `where` filter do. Per-line goals are
the lens's own `capacity-check`, which already exists.

---

## Unit 4 · retire the duplicated barrier

**Files:** both lens blueprint files.

**Change:** delete `barrier` from the lens. Nothing files it — `lens read` files only
`pathology-finding`s and `wake` reports `barriers-open: empty` on every run.

**Guard:** `find barrier` in the lens returns nothing, and `barriers-open` disappears from
`wake` rather than reporting an empty view forever.

**Signal:** `genome lint` clean with one fewer kind, and the blueprint's comment claiming the
pipeline feed is gone with it.

**Not built:** auto-filing a barrier into the pipeline from a flagged pathology. It would write
pipeline work from an unconfirmed machine guess — the thing this architecture prevents.

---

## Unit 5 · the three operator rulings

**Nothing to build.** They are already gated as named exceptions: the verifier asserts the
audience root is the *only* unparented root, and Systemic/Spiritual are their own endpoints
until a milestone root is named. The plan's job here is to keep them visible, not to close them.

**Signal:** the ruling land; the corresponding named exception disappears from the verifier's
detail line, which is the audit trail saying so.

---

## Unit 6 · the compass seat reads both queues

**File:** the strategy-review operation body.

**Change:** two commands, in order — `lens queue` (what waits on the operator) then
`genome view stage-goals` (what the pipeline is committed to move).

**Guard:** the operation cannot report green while either queue is unread.

**Signal:** the weekly review opens with both lists, and neither has to be fetched by hand.

---

## Order, and why

Units 1–3 in one sitting: **1** (identity) → **2** (the lens reaches the Life-OS) →
**3** (the pipeline can hold the goal). That is the moment the chain becomes live —
propose, confirm, the Life-OS shows the confirmed rung, the pipeline holds the goal that
raises it. **4** and **6** are then independent of each other. **5** is never built.

## What is skipped, and the risk to know

Skipped: the `stage-line goal` kind, the reverse read on confirm, auto-filed barriers, and
redesigning the reading's fields past R3's rename. Each is named in its unit.

Risk: **units 1 and 3 each edit a seeded kind, and the installed file does not follow the
blueprint.** The guard for unit 1 is the drift check that would have caught the views defect;
without it, a field added to the blueprint alone silently does nothing.
