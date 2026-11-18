---
status: proposed
date: 2026-11-18
description: "The genre structure corrected to the operator's pairing, the missing lesson genre, and the operational spec for how A1-A5 are parsed and read in stage-diagnostics and the Life-OS logbook: genre is the parse plan, lines are what gets parsed, axes are how readings synthesise."
tags: [life-os, stage-diagnostics, logbook, genre, operational]
---

# Genre corrected, and how A1–A5 actually run

2026-11-18. Supersedes §1 of `2026-11-18-the-lines-red-teamed.md` (the 6→3 collapse). The
operator's correction:

> *"I was grouping [reflection / day-review] and [practice / meditation], not lump them all
> together."*
> *"The objective of the grouping is to ensure that the parsing by the lines can be done
> effectively, not a decorative stuff."*

**My error:** I read the six genres as six candidate kinds and asked *are they statistically
different as prose?* The operator was never proposing six kinds. He was proposing **two pairs** —
and the question is not whether the prose differs but **whether the pairing changes how a line is
parsed.** That is a different test, and it gives a different answer.

---

## 1 · The test, restated correctly

> **A genre distinction earns its place if knowing it changes the parse — that is, changes which
> lines the entry is read against, or the unit the reading is counted in.**

Prose statistics (word count, self-reference) are **not** the test. A distinction can be
invisible in the prose and still change the parse completely, because the parse depends on the
**unit of reading**, not the style of writing.

---

## 2 · The pairs, and why each holds

### 2.1 `[reflection / day-review]` — one genre, discriminated by **time-scope**

The difference that matters is not prose, it is **the unit the reading is counted in**:

| | what it describes | the reading it produces |
|---|---|---|
| `reflection` | **one episode** — an event, a conversation, a moment | one data point **per event** |
| `day-review` | **one day** — a summary of a period | one data point **per day** |

**Why this is load-bearing:** if both are parsed as one undifferentiated mass, **a day is counted
twice** — once by the review that summarises it and once by each reflection inside it. Stage
diagnostics would then see a day with three reflections and a review as *four* observations of
that day, and the week's reading would be weighted by how much the operator wrote rather than by
what happened.

**So the pairing is right, and it is one genre with a scope property:**

> **`review`** — scope: `episode` | `day`

### 2.2 `[practice / meditation]` — one genre, discriminated by **evidence-type**

Both are entries produced by a **declared ritual with a prompt**. What differs is what the entry
*reports*:

| | what it reports | the evidence it becomes |
|---|---|---|
| `meditation` (and other state reports) | **a state** — what happened inside | evidence of `attention`, `meaning`, `emotion` **at the level achieved** |
| `practice` (morning startup, etc.) | **an intention** — what I am setting up | evidence of `conation`, and of **A5 trajectory** (what I committed to) |

**Why this is load-bearing:** a state report is read for *level*; an intention is read for
*follow-through*. Parsing them alike means a morning plan gets scored as though it were an
attainment — which inflates every day the operator writes a plan and does not execute it.

**So again one genre with a discriminator:**

> **`practice`** — evidence: `state` | `intention`

---

## 3 · The missing genre: `lesson`

> *"What about lessons from other fields like MMA, and workout?"*

**This is the gap in the frame, and it is the most important one, because it is where
sophistication becomes visible.**

A `lesson` entry is **not** a `review`. It differs on three axes that all matter to parsing:

| | `review` | `lesson` |
|---|---|---|
| tied to | a period or an episode of **life** | a **domain of practice** (MMA, lifting, code, craft) |
| content | what happened and how it felt | a **transferable principle** |
| what it evidences | a state at a stage | **sophistication**: the previous subject has become an object |

**That third row is the whole reason it needs its own genre.** The operator's third process —
*the subject of the previous stage becomes the object of the next* — is not directly observable in
a mood entry. It **is** directly observable in a lesson: "in sparring I learned that my flinch is
fear, not technique" is a frame becoming an object of inspection. Without a `lesson` genre, that
sentence is parsed as a `review`, scored as an episode of the day, and its transferable content is
**lost to the reading**.

### 3.1 The evidence position, measured

| check | result |
|---|---|
| entries matching a **practice domain + transferable lesson** | **2 of 75** |
| of those, from a **physical** practice | **0** — both are meditation/spiritual |
| physical-practice mentions in the corpus | gym appears only as **skipped** ("I even skipped gym due to low energy levels") |

**So `lesson` is declared-but-uninstrumented.** The frame needs the slot — the operator intends
physical practice and reads across domains — but there is **no evidence to calibrate a stage
scale against**, and I will not invent one. This is the same status as `audience` and `rest`.

**The falsifier:** if after three months of logging, `lesson` entries do not carry transferable
content distinguishable from `review`, the genre is decorative and should be cut.

---

## 4 · The genre set — SUPERSEDED (now 4 + a property)

> **Amended 2026-11-18 by `2026-11-18-the-drive-layer.md`.** The operator noted `practice`
> "might collude with `lesson`" — correctly: a meditation entry can carry a transferable
> principle and is then both. **`lesson` is now a property (`Lesson Domain`, relation → line)
> settable on any entry, not a fifth genre.** The four genres below stand; the fifth does not.
> The parse it selected (read against the named domain line + meaning) is unchanged — it is now
> triggered by the property rather than by the genre.

### 4.1 The genre set — 5 values as originally proposed (lesson now a property)

| genre | discriminator | the parse it selects |
|---|---|---|
| **`review`** | scope: `episode` \| `day` | read against A2 (emotion, cognition, meaning); unit = episode or day |
| **`practice`** | evidence: `state` \| `intention` | state → A2 level; intention → conation + A5 |
| **`dream`** | — | read against `meaning` and `attention` **only**; never for evaluation |
| **`relapse`** | — | read against `conation`; counted as **frequency + antecedent**, not narrated |
| ~~**`lesson`**~~ | *now a property* | ~~read against the named domain line + meaning~~ → **`Lesson Domain` on any entry** |

**This is the answer to the operator's question:** *do reflection and day-review fulfil the
objective of line-segregation for stage-diagnostics?* — **Yes, but only if the discriminator is
scope rather than prose.** As prose they are the same thing; as a **unit of reading** they are
not, and conflating them double-counts days.

---

## 5 · The operational model: genre → line → axis → reading → centre

The whole architecture in one line:

> **Genre is the parse plan. Lines are what gets parsed. Axes are how readings synthesise.
> Centres are where a synthesis is acted on.**

### 5.1 What the operator does at capture (the only new choice)

| field | who fills it | note |
|---|---|---|
| Title | operator | existing |
| Body | operator | existing |
| Date | automatic | existing |
| **Genre** | **operator — one single-select** | **the only new decision** |

**Everything else is parsed.** No line picker, no stage picker, no axis picker at capture. This
respects AD-003/AD-006: capture must cost one decision, because 2,738 of 7,984 rows already carry
no subcategory and any additional required choice is a tax on the habit.

### 5.2 What stage-diagnostics parses, per axis

| axis | lines | read from (genre) | the stage question | the reading stored |
|---|---|---|---|---|
| **A1** physical | `vitality` | sleep/load rows (stream data, no genre) | is the substrate recovering or degrading? | stage + 7-day slope |
| | `form` | workout sessions | is capacity rising or maintained? | stage + load trend |
| | `rest` | `review` (episode) + festival/walk rows | can I stop without guilt? | stage + frequency of guilt-free rest |
| **A2** imm/subj | `attention` | capture streams **minus** chosen-focus sessions | chosen focus vs capture | ratio + depth held |
| | `emotion` | `review` (episode) | is affect named and witnessed, or acted from? | stage + affect vocabulary |
| | `cognition` | `review` (episode) + `lesson` | how many frames held at once? | stage + frame count |
| | `conation` | `relapse` + `practice` (intention) vs completion | intention → action reliability | stage + follow-through rate |
| | `meaning` | `practice` (state) + `dream` + `review` (day) | is what I hold as worth it stable? | stage + stability |
| **A3** relational | `bond` | socialize/meeting streams | depth and repair of one-to-one ties | stage + time per person |
| | `community` | group events | do I belong and contribute? | stage + presence |
| | `audience` | published work + responses | is the reach real? | **uninstrumented** |
| **A4** material | `craft` | work sessions + shipped artefacts | is the making deliberate? | stage + deliberate-practice ratio |
| | `earning` | income events | is craft converting? | stage + rate trend |
| | `stewardship` | balances vs flows | solvent, liquid, de-risking? | stage + coverage |
| | `operations` | systems/projects | does the machinery run? | stage + completion |
| **A5** teleological | *(no line)* | **the slope of A1–A4** | compounding or decaying? | 4 slopes → one trajectory reading |

### 5.3 The three synthesis rules that keep it honest

1. **A5 is a slope, not a fifth measurement.** It reads whether A1–A4 are rising together. If one
   axis is rising and the rest flat, A5 says *local growth, not compounding* — which is a
   different reading from *decline* and must not be averaged into one number.
2. **Disjoint evidence per line.** `craft` reads sessions, `earning` reads income events,
   `stewardship` reads balances. No row feeds two. (Same discipline as the stock/flow split.)
3. **Uninstrumented is not zero.** A line with no evidence reports **"unreadable"**, never a low
   stage. `audience`, `rest`, `lesson`, `community` are currently in this state.

---

## 6 · What changes in the logbook

| change | type | why |
|---|---|---|
| multi-select `Axis` | property (approved) | a row can be read on several axes; L2 requires it |
| `Genre` (single-select, 5) | property | the parse plan selector |
| `Genre Scope` (select: episode/day) | property | only for `review` |
| `Practice Form` (select: state/intention) | property | only for `practice` |
| `Lesson Domain` (relation → line) | property | only for `lesson`; names which line it came from |

**Five properties, four of which are conditional.** A `dream` row carries genre and nothing else;
a `review` row carries genre + scope. Nothing is required that is not needed by the row's own
genre.

---

## 7 · Falsifiers

1. **`review` scope is unreliable** — if the operator cannot say whether an entry describes an
   episode or a day, the scope property is arbitrary and A2's unit is undefined.
2. **`lesson` never separates from `review`** — after three months, if lesson entries are not
   distinguishable in content, cut the genre.
3. **`practice` intention rows are never followed up** — if intention entries have no completion
   counterpart, conation reads a plan as an act and inflates.
4. **A5's slope is computable from one line** — if the trajectory reading tracks a single axis,
   A5 is that axis and should be demoted.

---

## 8 · Not checked

- **`lesson` has no evidence base** — 2 of 75 entries, both spiritual, none physical. The stage
  scale for it is **unwritten**, not low.
- **No Notion write** — the API was unreachable throughout; the five properties are proposed.
- **The scope property is untested** — no one has tried to classify a real entry as episode vs day
  at the moment of writing.
- **2,738 unclassified Logbook rows** may contain practice/lesson material that would change the
  `lesson` verdict.