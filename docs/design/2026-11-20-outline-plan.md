---
status: proposed
date: 2026-11-20
description: "The execution plan for what remains: gaps by gate (DECIDE / WORK / CONSOLIDATE / AUTHOR), redundancy consolidation, and the element-architecture decision. Supersedes the fix-ordering in the finalization-gaps record. Four open measurements closed first, and two of them contradicted published figures."
tags: [plan, outline, lifeos, notion, elements, gaps, redundancy, consolidate, stage-diagnostics]
---

# Life-OS outline plan — gaps, consolidations, upgrades, and the element-architecture decision

**Status:** proposed · **Date:** 2026-11-20 · **Supersedes:** the fix-ordering in
`2026-11-18-finalization-gaps.md` §3.

**Rule this plan obeys:** every row below names its **evidence**, its **gate**, and its **class**.
Nothing here is a date. Where a row is gated on the operator, it says so instead of pretending to
be engineering.

**Classes.** `DECIDE` = yours, no code · `WORK` = mine, bounded · `AUTHOR` = uncompressible by
code · `CONSOLIDATE` = redundancy removal.

> ## EXECUTION RECORD — 2026-11-20
>
> **All ten rows are closed.** What actually happened, and the two rows whose premises were wrong:
>
> | row | outcome |
> |---|---|
> | **B1** | **Done.** The taint was one key on the `compounds` relation. It found **four** initiatives compounding a superseded axis (I had counted three — my grep missed IN-004). `genome lint` went from a false 0 to 4 true errors. |
> | **B2** | **Done.** Kind checks ran only under `if only is None`, so `--only core` — the natural pre-commit gate — skipped all five declared kinds and reported "0 errors". Mutation-tested 2/2. |
> | **B3** | **Done.** `CELL_CLASSES` + `cell_failure_class()` returns `(class, source)` so a line-level fallback is never mistaken for a cell measurement. 143 tests, mutation 3/3. |
> | **B4** | **Done and verified twice.** 997 money rows read, exactly 12 wrong-signed, net correction −51,118.00. `verify_trajectory.py`'s I7 guard went **FAIL → PASS**; its failures dropped 4 → 3. |
> | **B5** | **Done, but the premise was wrong.** "Atlas account register" was not missing data — it was **missing schema**: `Type=Account` did not exist, and the financial spec's own claim that "Account rows exist" was false. Added the option, created **SBI Savings** with the balance left unset. Four axis Goals derived from the telos × drives; Active Goals 24 → 28. |
> | **B6** | **Done.** 41 streams as code, 19 measured / 16 mixed / 6 narrated, plus a gate that re-derives the table from the spec. Mutation 2/2. |
> | **B7** | **Done.** The design record claimed `genome blueprint check` PASSes at v2 — **it had never been written**. Authored v2 and seeded DV-001…004. The check now PASSes at exactly the design's numbers: 6 kinds, 16 relations, 1 taint, 10 views. |
> | **B8** | **Done.** The pre-flight slot check ran before the post; the redirect happened after. Now checked again after posting. 3 tests. |
> | **C4** | **Done, and it changed shape.** The redundancy is **inert**: zero of 1,076 Trajectory rows set `Axis`. So Notion's five axes are a complete prototype, not a rival model. The tripwire is written down: one row with `Axis` set and it becomes a migration. |
> | **A-i…A-vi** | **Six rulings recorded in the canon, new §8.10** — with R1 explicitly superseding the Hydrogen round's A-4 fallback, which was blocked by a measurement taken after it replied. |
>
> **The two mis-filed rows are the lesson.** B5 and B7 were both written as small engineering. B5 was
> blocked on operator knowledge (which accounts exist); B7's artefact did not exist at all. In both
> cases the plan's `WORK` label was wrong, and checking the spec's *premise* before building is what
> surfaced it.
>
> **What remains is Gate D — authoring.** The plan's own conclusion stands: no engineering in Parts 2
> and 3 reduces it.
>
> **SUPERSEDED IN PART, 2026-11-20 later the same day.** This file owns the **Life-OS** question
> (Notion, the eight databases, the stage model). The **kernel** question is owned by
> `2026-11-19-outline-plan-remaining-gaps.md`, whose new §17 re-measures its own open rows against
> today's tree and corrects two of them. This file does not own G1–G6, X1–X4 or O1–O3 and must not
> be read as though it did. `genome lint --code W006` flags the three plan files as overlapping
> because they answer "what is left" — the subject split is the resolution, not another plan.

---

## Part 1 — What the measurement pass just changed

Four things were open after the elements-gap round. All four are now measured, and **two of them
contradict what I had published.**

| # | I had published | measured now | effect |
|---|---|---|---|
| **P1** | *"14 of 15 lines have zero corpus cells"* | **All 15 have zero.** The one line with a populated index (`audience`) is itself `UNINSTRUMENTED` in `lens_model`. | **Understated.** The tool is unexercised across the whole matrix, not almost. |
| **P2** | A-4's fallback: *"`Skills` with `Type=Capacity` gated on `Owner=Me`"* | `Owner` = **14 Agent / 9 Me** — and **all 9 `Owner=Me` rows are agent automation about your life** (`Run the weekly review`, `Capture a life event`, `Plan a quarter`), every one with a `Trigger` (Queue/Schedule/Event). | **The fallback collides.** `Owner=Me` means *the operator's life is the subject*, not *a human capacity*. 9 rows already hold that meaning. |
| **P3** | *"99 typeless Trajectory rows"* — marked unconfirmed mid-pass | **99, all `Status=Dropped`.** Re-derived by paginating all 1,076: 977 typed (Task 772, Content 72, Goal 49, Project 47, Campaign 37) + 99 untyped. | **Holds.** My own filter query was wrong, not the figure. |
| **P4** | *"415 Dropped tasks"* | correct, and the 99 untyped are a **subset** of them | no change |

**P2 is the one that matters most.** The Hydrogen round's A-4 recommendation was well-argued and
its fallback is now blocked by data it did not have. That is the system working — but it means
**A-4 cannot be settled by a ninth database *or* by overloading `Skills`.** Both routes are
closed, and a third is needed (§3, D4).

---

## Part 2 — Gaps by gate

### Gate A · DECIDE — yours, no code, blocks the most

| # | decision | what it unblocks | cost of leaving it |
|---|---|---|---|
| **A-i** | **Sign the telos** (`genome move TL-0001 current`) | Q5; every `served-by` link; the whole compounding architecture | the telos stays `[stated]`; nothing downstream can bind to it |
| **A-ii** | **Where do human capacities live?** (§3 D4) | all of Part 3 | `Skills` stays the only candidate and it is wrong-shaped |
| **A-iii** | **Per-line terminal rungs** — ragged (measured 13/14/15/16/17) or flat 17 | the matrix shape | 16 permanently-`partial` cells get authored |
| **A-iv** | **`rest`** — line, or case of `conation`? | 1 line, 17 cells, `UNINSTRUMENTED` status | the `UNINSTRUMENTED` set stays ambiguous |
| **A-v** | **`audience`** — capacity, relation, or re-found as *addressability*? | 17 cells, and whether `Atlas` needs a stage | A3's far end stays unread |
| **A-vi** | **Which store is authoritative** — vault or Notion? | the sync direction for everything | two diverging stores, no rule |

### Gate B · WORK — mine, bounded

| # | task | size | notes |
|---|---|---|---|
| **B1** | `taint` on `initiative.compounds` | **one line** | IN-001 compounds AX-004 (superseded); `genome lint` reports 0 errors because there is no taint |
| **B2** | `genome lint --only core` runs kind checks | small | currently does **not**, so a gate that appears to cover kinds covers nothing |
| **B3** | `depth_status` reason codes | one property × 255 cells | 5 failure modes share one token (F22) |
| **B4** | the sign defect on 12 wrong-signed money rows | small, verified | nets money-in/out; understates all-time drain by 25,559.00 |
| **B5** | Atlas account register; Trajectory axis Goals | small | |
| **B6** | the evidence-class taxonomy → Notion | medium | replaces 4 genres covering 2 rows in 4,871 |
| **B7** | `genome` gains a `drive` kind | medium | `genome find drive` → *no such kind*; the drive layer has no representation |
| **B8** | preflight: detect a send that landed on the wrong account slot | small | **measured this session** — doctor verified slot 0, the tab ended on `/u/2/`, and the redirect loop was only found by hand |

### Gate C · CONSOLIDATE — redundancy removal

| # | redundancy | evidence | action |
|---|---|---|---|
| **C1** | **six stage databases in Notion** (Stage Cells ×2, Stage Lines ×2, Stage Ladder ×2) | counts 100+/37, 48/48, 17/17 — **two pairs identical**, so neither is authoritative | leave them; **document that Notion holds no stage authority**. Do not delete (standing rule: supersede, never delete). |
| **C2** | **`Axes` ×2** — 5 rows and 0 rows | the empty one is pure dead weight | leave; it is not a relation target. Record it as a decoy (already done in the boundary file). |
| **C3** | **`State` (8) / `States` (5)** | a name collision, not a system | already recorded as a decoy. No action. |
| **C4** | **`genome` axes (8) vs Notion `Axes` (5)** | genome has 4 current + 4 superseded; Notion has 5 rows in a prototype | **the real redundancy**: two representations of one thing, disagreeing. Pick one after A-i. |
| **C5** | **the 51-row `Lines of Development`** | deferred by your decision | stays. Not a consolidation target. |

**C4 is the only one that needs work**, and it is gated on A-i.

### Gate D · AUTHOR — uncompressible by code

| # | work | why code cannot do it |
|---|---|---|
| **D1** | **corpus cells** — 15 lines × 17 rungs, all currently zero | authoring. The stage science has 255 *cells*; the corpus needs *readings*. No script writes a reading. |
| **D2** | the **49% of journal entries unread** (40 of 81 legible) | a reading pass, or an accepted permanent blind spot |
| **D3** | **F3** — paired readings (same line, same rung, two drives, recorded *actions*) | the journal records states and intentions, not what was done. This is an instrumentation change **and** a reading pass. |
| **D4** | **the twelve gap candidates** (M1–M12) | your adjudication: line, case of a line, or not a gap |
| **D5** | **which single line has corpus cells** — now known to be none | so D1 is the whole matrix, not part of it |

---

## Part 3 — The element-architecture decision, and why it is three decisions not one

The elements-gap round produced six rulings. Three are now settled by measurement; three are not.

### Settled

| ruling | answer | evidence |
|---|---|---|
| **A-1** what an element is | **a typed record** — a persistent, stage-bearing instance tagged with an element-kind | two agents would extract the same list; a bare type cannot move through rungs (L3) |
| **A-3** which property carries stage | **`stage-diagnostics` as sole writer**, Notion fields as read-only projection | Trajectory is the only DB with stage fields and all 1,076 are null; `Done`/`Dropped` cannot hold a capacity |
| **A-5** what "systems" and "lanes" are | **not in evidence** — do not place them | no property in any of the eight expresses them (confirmed by inspecting every property) |

### Not settled, and why

**A-2 (which DB holds each element-kind) is settled for four kinds and open for the rest.**

| element-kind | destination | status |
|---|---|---|
| external ties, orgs, communities, places | **Atlas** | settled — `Type` matches exactly |
| ventures and domains | **Areas** | settled |
| commitments and deliverables | **Trajectory** | settled |
| identity statements, values, principles | **Profile** | settled — but *not* stage-bearing |
| **human capacities** | **nowhere** | **open** — see below |
| **systems / lanes** | **nowhere** | open (A-5) |
| events | **Logbook** | settled — but the round is right that events are *telemetry*, not elements |

**A-4 (human capacities) is now blocked on both routes.**

```
route 1 · a ninth database     → you ruled eight (2026-11-20)
route 2 · overload Skills      → Skills is an agent-automation registry:
                                   Type = Collection/Skill/Reference/Script/Template/Eval
                                   Trigger = Queue/Schedule/Event/Request
                                   Path, Operates On
                                   and 9 rows already use Owner=Me for something else
route 3 · ???                  → the third route is not in evidence
```

**What the third route could be, stated as options rather than a recommendation:**

- **(a)** A human capacity is a **`Profile` row with a new `Type`** (`Capacity`) plus stage
  projected from `lens`. Profile already holds `Trait/Value/Principle/Purpose/Identity/Vision/
  Pattern` — a capacity is arguably the same *kind* of thing (a statement about the operator),
  and Profile has `Review Cadence`, which nothing else in the eight has.
- **(b)** A human capacity is a **`Trajectory` row** with `Type: Goal` and its own `Stage Line` —
  which is what A-6 already proposes for the 24 Active Goals, so it is the *least new* mechanism.
- **(c)** A human capacity is a **`Skills` row** with a **new `Type: Capacity`** and a **new
  `Owner` value** (`Capacity`), leaving `Me`/`Agent` untouched. This is route 2 done without the
  collision P2 found.

**(b) is the cheapest** because it needs zero schema change and A-6 already exercises it. **(a) is
the most honest** because Profile is where statements about you live. **(c) is the smallest.**

---

## Part 4 — The sequence

```
Gate A (DECIDE) ──┬── A-i  sign the telos ──────────────► C4 (axes redundancy)
                  ├── A-ii where capacities live ───────► B3, D1, Part 3
                  ├── A-iii terminal rungs ─────────────► D1 (cell shape)
                  ├── A-iv rest ────────────────────────► B3
                  ├── A-v  audience ────────────────────► B3
                  └── A-vi store authority ─────────────► everything in Notion

Gate B (WORK) ─────── B1, B2, B8 can go now (no gate)
                     B3..B7 wait on Gate A

Gate C (CONSOLIDATE) ─ C4 waits on A-i; C1-C3 are documentation only

Gate D (AUTHOR) ───── D1 can start as soon as A-iii lands (cell shape known)
                     D2, D3, D4, D5 are continuous
```

**The critical path is A-i → C4 and A-iii → D1.** Everything else is either already unblocked
(B1, B2, B8) or waits on one of those two.

---

## Part 5 — What I would do first, and why

**Three things are unblocked today and none needs a decision:**

1. **B8** — the wrong-slot preflight gap. It cost two sends and an hour this session, and it is
   the only defect in this plan that I have personally watched fail.
2. **B1** — the `taint` on `initiative.compounds`. One line, and it is the difference between
   `genome lint` reporting 0 errors and reporting a true 0.
3. **P2 into the record** — the A-4 fallback is blocked, and until that is written down the next
   agent will re-propose it.

**Then A-i and A-iii**, because they are minutes of your time and they gate the two largest blocks
(C4 and D1).

**The one thing I would not do** is start D1 before A-iii. Authoring 255 cells against the wrong
terminal rung means authoring 16 cells that should not exist.

---

## Part 6 — Not measured, and the risk

- **The 973-line design review's other 30 findings** — unexamined.
- **The 375-row gap** (7,984 − 2,738 ≠ 4,871) — unexplained.
- **Whether the 51 `Lines of Development` rows map to quadrants** — I checked 3, not 51.
- **The holon kernel suite (858 s)** — not run since four commits landed from another session.
- **I have read none of the fifteen line registries in full** — only frontmatter and targeted sections.

**The risk.** This plan has three gates and one of them is mine, which is the comfortable shape.
The uncomfortable part is Gate D: **the authoring is the bulk of the work and no plan structure
reduces it.** If the corpus cells are written by hand, the schedule is however long that takes.
Everything in Parts 2 and 3 exists to make sure that when they are written, they are written once.