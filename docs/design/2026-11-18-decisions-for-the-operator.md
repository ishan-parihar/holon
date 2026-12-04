---
status: proposed
date: 2026-11-18
---

# Decisions for the operator

**2026-11-18. Every decision in front of you, with the context needed to make it.**

Nine items. Three are yours alone and block everything else. Six are yours because they set the
shape of the system. None are technical any more — the code is green and the science is written.

Each entry: **what it is** · **why it is yours** · **the options with their real cost** · **what
deferring costs** · **my recommendation**.

---

## D1 · Sign the telos

**What.** `TL-0001` is `stated` — it exists, it is well-formed, it names three processes in your
own words. Q1 asks you to move it to `current`. It is the only telos and the pipeline's root.

**Why yours.** It is your statement of purpose. No agent can ratify it for you.

**Options.**
- **Sign it.** The pipeline gains a ratified root. `genome move TL-0001 current --human <you>`.
- **Amend first.** The statement is already strong — healing/agape, evolution/eros,
  sophistication. If something is missing, change it before signing, because an AD referencing a
  changed telos is a second ratification.

**Deferring costs.** Every downstream link (`served-by`, `compounds`, initiative commitment) hangs
off an unratified root. Q5 (`commit IN-001..004`) is blocked on it.

**Recommendation.** **Sign it, or tell me what to change.** This is the cheapest high-leverage
decision available — one command, and it unblocks Q5.

---

## D2 · The drive attributions — five choices

**What.** The telos covers **eros** (transcendence). **Agape, agency and communion have no row.**
The telos agent's design adds a `drive` kind with four rows, where drives are a *coordinate on
work* (`axis.motivated-by`, `initiative.drives`) rather than a level below the telos.

**Why yours.** It asks *what you are actually moved by*, on five initiatives. No one else can
answer it.

**The five choices.** IN-001 (10k cashflow/month) · IN-002 (personal brand) · IN-003 (reactivate
LifeOS) · IN-004 (audience relationship) · IN-005 (systemic change). Each needs a drive named
before it can be `committed`.

**Options.**
- **Adopt `required_in: ["committed"]`** — each initiative must name a drive. Strongest: the field
  cannot rot. Cost: **five attributions before anything commits.**
- **Drop `required_in`** — nothing blocks, but the drive layer becomes decoration. That is exactly
  what falsifier F3 would prove.
- **Don't add the kind at all** — the telos stays half-covered (eros only), and agape has no
  representation anywhere in the pipeline.

**Deferring costs.** IN-001..005 stay `chartered`. The pipeline records no motivational structure,
so "the substrate is failing while ambition rises" remains unreportable — there is no agape row to
compare against.

**Recommendation.** **Adopt the kind with `required_in`.** The friction is the point: if you won't
make five attributions, the drive layer is decoration and F3 is already answered.

**Verified build state:** `genome blueprint check` PASSes at v2 — 6 kinds, 15 relations, 24 states,
1 taint probe, 10 views, 104 CLI calls. The design is buildable as written.

---

## D3 · The line collision — 51 inherited vs 15 canonical

**What.** Your Notion workspace has `Lines of Development` with **51 rows**. The canonical model
has **15 lines**. Both are "lines of development" and they do not agree.

**Why yours.** It depends on what you want the LifeOS to *be* — a capacity model or a skill
taxonomy. That is a product decision, not a technical one.

**What I verified live today — this changes the framing:**

| property | filled |
|---|---|
| `Description` | 50 / 51 |
| `Quadrants` (relation) | **51 / 51** — you already mapped them |
| `Active` (checkbox) | mixed |
| `Competency Arsenal` (relation) | **0 / 51** |
| `Practices` (relation) | **0 / 51** |
| `Roles and Designations` (relation) | **0 / 51** |

**They carry no stage readings, no competencies, no practices.** And the **Logbook has no relation
to them** — its relations are `Area`, `Involves`, `Stream`, `Distilled Into`.

**So it is not a live collision.** It is a standalone, described, quadrant-tagged catalogue that
nothing downstream depends on. The 51 are a *mixed bag*: some are capacities (Somatic, Cognitive,
Spiritual, Willpower, Morals, Emotional, Intrapersonal), some are skills (Leadership, Time
Management, Networking, Conflict Resolution), some are systemic (Economic Systems, Political
Systems, Legal Systems, Technological Systems).

**Options.**
- **Map.** The 15 become the reading surface; the 51 are mapped onto them (or onto quadrants) and
  retained as a vocabulary. Cost: a crosswalk to write. Nothing breaks — nothing depends on them.
- **Replace.** Archive the 51 per the nothing-is-deleted law, introduce the 15. Cost: you lose the
  quadrant mapping you already did. Gain: one line set.
- **Layer.** The 15 are *capacities*, the 51 are *skills/competencies* — a different ontological
  kind. Keep both, at two layers, with `Competency Arsenal` finally populated to link them. Cost:
  two taxonomies to maintain; gain: skills and capacities stop competing.

**Deferring costs.** Phase 6 cannot write the schema. Any of the three is a different schema.

**Recommendation.** **Layer**, if the 51 are genuinely skills — the empty `Competency Arsenal`
field suggests you intended that and never finished it. **Map** if you want one surface. **Do not
replace** — you'd destroy the quadrant work for no gain, since nothing depends on the 51.

---

## D4 · Per-axis terminal rungs — flat 17 or ragged?

**What.** The stage science is 255 cells (15 lines × 17 rungs). Measurement says the top of the
ladder is not equally reachable:

| class | lines | rungs 14–17 |
|---|---|---|
| **dyadic** (measure needs an *other*) | `bond`, `community`, `audience` | **12 `partial`** — the other drops out |
| **relation between frame-dependent terms** | `stewardship` | **4 `partial`** — the terms go perspectival; a ratio without a common denominator is not a ratio |
| **activity / flow** | `craft`, `earning`, `operations` | **12 `complete`** |

**Why yours.** It changes the *shape* of the matrix from a rectangle to a ragged edge, and that
propagates into every view, every rollup and the A5 slope.

**Options.**
- **Ragged (per-line terminal rung).** Honest to the evidence. Cost: the matrix is no longer 15×17;
  code and views must handle variable depth.
- **Flat 17 with `partial` markers.** Simpler. Cost: twelve A3 cells and four `stewardship` cells
  carry `partial` forever, and a reader cannot tell "not yet authored" from "cannot be authored" —
  which is F22.

**Deferring costs.** The 255 cells are already written. If they become Notion rows under a flat
model, retrofitting raggedness is a migration rather than a schema choice.

**Recommendation.** **Ragged.** It is what the evidence says, and it is cheaper now than after the
cells are rows. Pair it with D5's reason codes so `partial` carries its cause.

---

## D5 · `depth_status` needs a reason code

**What.** Four distinct failure modes currently share one token `partial`:
`referent-lost` (A3) · `denominator-lost` (`stewardship` 14–15) · `unit-lost` (`stewardship` 16) ·
`unfalsifiable` (`stewardship` 17, and A3 17 for a different reason) · plus `evidence-thin`.

**Why yours.** It's a schema field on 255 authored cells; changing the vocabulary later is a
migration.

**Options.**
- **Add the field.** `partial` + a companion naming the class. A reader can tell a build task from
  a cut from a limit-concept. Cost: one property.
- **Leave it.** Cost: F22 stands — a reader cannot tell why a cell is partial, and the
  `UNINSTRUMENTED`/`instrumented` split stays half-done.

**Recommendation.** **Add it.** It is the same fix as the `instrumented`/`depth_status` split that
already resolved one conflation, and it is one property.

---

## D6 · `rest` — a line, or a case of `conation`?

**What.** `rest` ("the capacity to stop without guilt") is one of the 15 lines. The A2 author, from
eight cells across `conation` and `meaning`, argues it is not an independent capacity but **a case
that `conation` and `meaning` both read**: the guilt is a rung-6 structure, the decay is rung-5,
the un-completable intention is rung-9, the un-discriminable pull is rung-10, the condition that
makes discontinuation feel undeserved is rung-14.

**Why yours.** It changes the line count from 15 to 14 and collapses `UNINSTRUMENTED`.

**Options.**
- **Demote to a case.** 15 → 14 lines. `UNINSTRUMENTED` becomes `{audience, community}`. The A1
  author independently defended the *definition* of `rest` as the thing that saved it (object, not
  faculty) — but that defends its articulation, not its independence.
- **Keep as a line.** Cost: a line whose instrument cannot exist. Recreation/Travel rows record
  *that you recreated*, not whether striving ceased — and the proxy is systematically biased toward
  the person who cannot stop.

**Deferring costs.** `read_line('rest', …)` returns `unreadable` forever, and the reader cannot
tell whether that is "no evidence yet" or "not a line".

**Recommendation.** **Demote.** Eight cells of support, and it makes `UNINSTRUMENTED` mean one
thing instead of two.

---

## D7 · F10 — do rows split at ingest?

**What.** Two ratified rules contradict:
- **R2** — multi-select axes: a row may carry several axes, each synthesised separately.
- **§3.1 rule 2** — no row feeds two lines.

A row with two axes will in general feed a line on each. Both cannot hold unless rows **split at
ingest**.

**Why yours.** It is an architectural commitment about how the Logbook is read.

**Options.**
- **Split at ingest** — one row becomes several readings. Preserves both rules. Cost: the ingest
  layer must be built and every count changes meaning.
- **Drop R2's row-level scope** — multi-select becomes a *view* concern, not a storage one.
- **Weaken §3.1** — allow a row to feed two lines and accept double-counting. Contradicts the
  stock/flow discipline that caught the money-sign defect.

**Deferring costs.** Phase 6 writes one of these implicitly. The genre/evidence-class taxonomy
already assumes splitting.

**Recommendation.** **Split at ingest.** It is the only option that keeps both ratified rules, and
it matches what the evidence-class work already assumes.

---

## D8 · Adopt the evidence-class taxonomy?

**What.** The four journal genres cover **2 rows in 4,871 (0.04%)**. They were generalised from an
86-entry markdown journal that isn't in the streams they describe. The replacement splits the parse
into **evidence class** (measured / mixed / narrated), **reading plan**, and **narrative kind**, with
the **stream** owning the two derivable ones.

**Why yours.** It changes your capture workflow — and it *deletes* your one required choice rather
than adding one.

**What it deletes:** "genre is the parse plan" as the general discriminator · `review` as a genre
(it is the residual bin) · the precedence order · `Genre Scope` → `Unit Of Reading` · `Practice
Form` (Practice has 0 rows) · "genre is the only required decision".

**What survives:** the four *names* (demoted to a sub-vocabulary for rows with prose) · the
parse-plan test · `Lesson Domain` · falsifier F7 · the drive layer.

**Recommendation.** **Adopt.** The measurement is decisive and the capture budget improves. Caveat
the author stated itself: the `mixed` class is **inferred from snapshot counts, not row content** —
if `Sleep` rows carry prose, it is wrong by 610 rows. Structure survives; numbers may move.

---

## D9 · Ratify the canonical model as an AD

**What.** The model that 255 cells, three design documents and a code module depend on has **no
decision record**. AD-006 covers the four axes and the three-process thesis; it does not cover the
**fifteen lines, four drives, four genres, or the A5 vertical**.

**Why yours.** An AD is the Chair's instrument. The model is currently *canonical by assertion*.

**Options.**
- **Mint AD-007** ratifying the model and listing what it supersedes. One document. Every
  downstream artefact gains a traceable root.
- **Leave it.** Cost: any future correction has no anchor, and the canon's authority clause
  ("where another document disagrees, this wins") has no decision behind it.

**Recommendation.** **Mint AD-007.** It is the cheapest item here and it is upstream of all the
others.

---

## Not decisions — things I should just fix

These are technical and mine, not yours. Listed so you know they are not waiting on you:

| item | state |
|---|---|
| **The dead proxy in `notion_client.py`** | **unfixed.** `urllib.request.urlopen` honours `HTTPS_PROXY` (127.0.0.1:43117, CLOSED). Every Notion call from the client fails. I should fix this now. |
| The `taint` on `initiative.compounds` | one line; makes four dead links visible |
| `genome lint --only core` not running kind checks | a gate that passes vacuously |
| The 942 views | enumerable now the API is live |
| The 375-row gap (7,984 − 2,738 ≠ 4,871) | unattributed; I should trace it |

---

## If you do only three

1. **D9 — mint AD-007.** Cheapest, unblocks the canon's authority.
2. **D1 — sign the telos.** One command, unblocks Q5 and the whole downstream chain.
3. **D3 — the line collision.** It gates Phase 6 entirely, and now I know nothing depends on the
   51 rows, so the choice is free.

D4 (ragged) and D6 (`rest`) are close behind, and both are cheaper now than after the cells become
Notion rows.