---
status: executed
date: 2026-11-08
---

# The remaining gaps — sized for the smallest complete change

2026-11-08. An outline, not a plan to execute: each gap names what exists today, the least code
that closes it, and what is deliberately left out. Ordered so each unit is usable the moment
it lands — nothing here needs a later unit to be worth shipping.

The load-bearing observation: **the Life-OS already has every field the three systems need**.
The axis Goals carry `Axis`, `Stage Line`, `Current Stage`, `Next Rung` and `Reading State`
(verified this session). The goal-pipeline's `initiative` already has `lifeos_key`. So the
gaps are almost all *wiring*, and wiring is small code.

---

## Gap 1 · The lens has no join key — 2 fields

`axis` and `reading` gain `lifeos_key = "text"`. That is the whole gap.

Nothing federates, nothing imports, no cross-repo id. The key is already in use on the other
side: the goal-pipeline's playbook says *"`lifeos_key` is the join"*, and the axis Goals
already carry the values (`axis-psychological` … `axis-systemic`, verified live this session).
The lens is the only place it is missing.

**Unit:** add the field to both kinds, re-run `blueprint check`, seed the five axes with their
keys. **Guard:** a verifier that every lens axis resolves to a live Life-OS Goal — the R2
failure mode was an axis named three times with no bridge, so the check is "all five resolve".

---

## Gap 2 · A confirmed reading reaches the Life-OS — one patch

This closes R4 (the lens never touches the Life-OS). `lens confirm` already moves the entity
and re-reads the state, so the write is the last thing it does:

    the axis Goal's Reading State → confirmed, Current Stage → the confirmed rung

One `POST /v1/pages/…/…` against the ids the library sync already knows. The tool already
carries a Notion writer; no new dependency, no new module.

**Unit:** ~10 lines at the end of `cmd_confirm`, behind `--lifeos-key <key>` so a run without
a Life-OS still works. **Guard:** the test confirms a reading and then reads the Life-OS row
back — the same "re-read what you claim you wrote" shape the confirm fix already uses.

**Deliberately not built:** the reverse read (confirm pulling `Current Stage` as the default).
The operator names the rung; a default that reads it back would make confirmation a rubber
stamp on whatever the lens last guessed.

---

## Gap 3 · The goal-pipeline can hold a stage goal — 2 fields, no new kind

"Raise Social from 11 to 12" must be representable. The lazy version is not a new
`stage-line goal` kind (a kind costs id prefix, path, states, transitions, views, tests).

    initiative gains: axis = "text", next_rung = "int"

An initiative already serves the telos, is moved by a vector, and carries `lifeos_key`. A
stage goal is an initiative whose `axis` names the axis and whose `next_rung` names the
target. The view is one line:

    [views.stage-goals] kind = "initiative" where = ["axis!=", "next_rung>0"]

**Unit:** two fields on `initiative`, one view, one invariant (`next_rung` requires `axis`).
**Guard:** a measure that no initiative carries a `next_rung` without an `axis` — an
all-entry field is allowed to be empty, so the rule has to be checked rather than declared.
**Skipped:** per-line goals (48 lines × the initiative boilerplate). Five axes is the
committed record; lines are the lens's own `capacity-check` kind, which already exists.

---

## Gap 4 · The duplicated barrier — deletion

The lens's `barrier` and the goal-pipeline's `barrier` are one question with two owners
(R10). Nothing ever files the lens's: `lens read` files only `pathology-finding`s and
`wake` reports `barriers-open: empty` on every run.

**Unit:** delete `barrier` from the lens blueprint and retire the zero entities. **Guard:**
`find barrier` on the lens returns nothing.
**Skipped:** auto-filing a barrier into the pipeline's genome from a flagged pathology. That is
the natural next unit, and it is not needed until a reading is confirmed and the operator has
seen the pathology — writing pipeline work from a machine's unconfirmed guess is exactly the
"short-sighted hardcoded perspective" the architecture exists to prevent.

---

## Gap 5 · The three operator rulings — not implementation, and gated on them

These are the questions the axis spine cannot answer without guessing, and they are recorded
as named exceptions rather than as silent omissions:

1. **the audience root's axis** — it serves *Service*, between Social and Systemic. The
   verifier now asserts it is the *only* unparented root, so the gap is visible and bounded.
2. **the Systemic axis's milestone root** — Systemic and Spiritual have no milestone, so their
   axis Goals are their own endpoint today.
3. **one number or a spread** — the reading's floor/median/ceiling (R3).

**Unit:** the rulings. **Nothing to build** — the spine already works with them open.

---

## Gap 6 · The compass seat reads both queues

The seat exists (`executive / strategy / planner`, weekly `strategy-review`); the mechanism
does not. Once gaps 1–3 land, the read is two commands:

    lens queue          → the readings waiting on the operator
    genome view stage-goals → what the pipeline is committed to moving

**Unit:** wire the strategy-review operation body to both. **Guard:** the operation cannot
run green while either queue is unread.

---

## What the red-team left, ranked by "does it block using the tool"

| Gap | Blocking? | Size |
|---|---|---|
| 3 · initiative `axis` + `next_rung` | yes — without it a stage goal is unrepresentable | ~20 lines |
| 1 · lens `lifeos_key` | yes — without it two systems name one axis | ~10 lines |
| 2 · confirm → Life-OS | yes — a confirmed reading currently stops at the lens | ~10 lines |
| 4 · delete the lens's barrier | no | deletion |
| 6 · the compass seat reads both queues | no | one operation body |
| R5–R9 · axis-list drift check, provenance, dead states, prior art, rediscovery | no | each one file |

**The first three gaps are one afternoon and make the whole chain live end to end**: propose
→ confirm → the Life-OS shows the confirmed rung → the pipeline holds the goal that raises it.
