---
status: proposed
date: 2026-11-18
description: "The drive layer operationalized: how a drive is read from a log entry, how it is stored in the logbook, how it changes a stage reading, how to calibrate it, what to build in stage-diagnostics, and the verdict on falsifier F3. Written against the canonical model (2026-11-18) and measured on the KosmOS corpus (816 cells) and the operator's 81 real journal entries."
tags: [life-os, drives, stage-diagnostics, operationalization, falsifier]
supersedes: []
---

# The drive layer, operationalized

**2026-11-18.** The drive layer is ratified and uninstrumented. This record makes it
measurable, or shows honestly that it cannot be yet. It does both: the layer is now
**readable** (a function reads a drive from an entry, and it runs on the real journal), and
it is **not yet calibrated** (no paired reading exists, so F3 is `unanswerable`).

Everything below is written against the canonical model
(`2026-11-18-the-canonical-lifeos-model.md`, §2 and §8) and measured against two real
artefacts: the KosmOS corpus (`_kernel/stage_library_manifest.json`, 816 cells, 48 lines)
and the operator's journal (`LifeOS/Self/Logbook/journals/`, 81 entries parsed).

---

## 0 · The claim this has to earn

The canonical model's §2 says the drive is load-bearing because:

> *"I fix my sleep because my body is broken"* (agape-agency) and *"I fix my sleep because
> I want to train harder"* (eros-agency) are the same line at the same stage with opposite
> prescriptions — one needs rest, the other needs load.

Falsifier **F3**: if `A1 + agape-agency` and `A1 + eros-agency` prescribe the **same**
action, the drive layer is decoration and should be cut.

Two things must be true for F3 to be answerable at all, and they are different:

| | question | status after this work |
|---|---|---|
| **A** | can a drive be **read** from an entry? | **yes** — `lens_model.drive_of`, 34/81 entries legible |
| **B** | do the four drives prescribe **different** actions? | **unanswerable** — no paired reading exists |

(A) is a reading problem and it is now solved well enough to measure. (B) is a comparison
problem and no amount of reading solves it: it needs the same line at the same rung read
under two drives. This record does not pretend (B) is answered because (A) works.

---

## 1 · How a drive is READ from evidence

### 1.1 The corpus encodes the vocabulary, not the contrast

The starting point was the corpus's own pathology structure — the template labels it
**(Agape / Eros)**:

> `## Pathology markers (Agape / Eros)`
> Dark addiction (clinging) · dark allergy (skipped foundation) · golden addiction (grasping
> the next stage) · golden allergy (refusing the emergence)

Measured across all 816 cells: **3,135 markers, 59 distinct labels, 2% boilerplate.** So
the structure is real and populated. But the *bodies* never distinguish the two poles:

- **0 of 814** cells carry a dark-addiction text identical to their golden-addiction text —
  the two poles are always different sentences, so the corpus does not simply duplicate;
- yet **neither pole is a rest-vs-load statement.** The markers are uniformly
  **stage-relative**: dark = *clinging to this rung*, golden = *grasping the next one*.
  `physical-vitality@5` dark = "skill-bound identity … the person whose entire self-worth
  is invested in physical competence"; golden = "attempting Stage 6 without the skill
  foundation." Both are about the **stage**, neither about the **drive**.

The contrast the drive layer needs is `hold the substrate` vs `reach beyond it`, and the
corpus's dark/golden axis is `clung to this rung` vs `grasped the next`. Those are
**orthogonal**: a cell can say "clinging to this stage" without saying whether the
clinging is a failure to rest (agape) or a failure to push (eros). Language confirms it:
629 of 816 cells carry hold-language (*cling, fixated, rigid*) and 487 carry reach-language
(*reach, grasp, premature*) — but 380 carry **both**, because every cell describes both
poles of its own stage.

**So the corpus gives the drive layer a vocabulary and a four-cell frame; it does not give
the contrast.** That is the first honest finding, and it is why the reading has to come
from the log.

### 1.2 What indicates EROS vs AGAPE (direction)

The model's definitions, turned into text features:

| pole | model's words | what in a log entry indicates it |
|---|---|---|
| **eros** — transcend, reach beyond the current state | *beyond, higher, push, limit, ambition, build, create, scale, master, excel, breakthrough, future, potential, discipline, progress, evolve* | forward-looking verbs and objects; the entry names a state **not yet reached** as the point of the action |
| **agape** — integrate, make the substrate work, heal what is here | *heal, rest, recover, repair, integrate, balance, ground, soothe, sleep, exhausted, drained, burnout, grief, pain, peace, breathe, meditate, calm, restore* | present-state and repair language; the entry names **what is here** and its mending as the point |

**Direction is read as a comparison, never a single keyword.** One marker word proves
nothing: *"I need to rest so I can train harder"* carries `rest` (agape) in service of
`train` (eros). So a pole is claimed only when its markers **outnumber** the other pole's.
A tie is `mixed` (see §1.4), never the first pole in a list.

Measured on the 81 real entries: eros 0–23 hits per entry, agape 0–15. The two are
genuinely separable — 16 entries carry **both** poles' evidence in the same entry, which
is the F4 worry, and §1.4 handles it rather than hiding it.

### 1.3 What indicates AGENCY vs COMMUNION (scope)

This is the pair a naive reading gets wrong, and the one worth being precise about.

| pole | model's words | what in a log entry indicates it |
|---|---|---|
| **agency** — wholeness, become a whole | the **self** is the object of the action: *my body, my mind, my habits, my character, my identity, my attention, my discipline* | the thing acted on is **the self** |
| **communion** — partness, become part of a larger whole | **another** is the object: *my family, my friends, the group, the team, my partner, my community, the people I am with, my audience, my readers* | the thing acted on is **someone else** |

**Pronouns are not evidence.** The trap is that "I / my / me" appear in ~88% of English
prose, so a pronoun-matching reader puts every entry in `agency` and the scope axis never
discriminates at all. Measured with a pronoun lexicon: 71/81 entries read as agency — a
constant, which is the signature of a feature that is not measuring anything.

What discriminates is the **object of the clause**. "I fixed my sleep" is agency (object =
my sleep, the self's substrate); "I fixed my sleep so I could be present for my daughter"
is communion (object = my daughter). The lexicon in
`lens_model.DRIVE_MARKERS["agency"]` / `["communion"]` is therefore built from
**object nouns, not pronouns**, and a test
(`test_a_single_marker_word_is_not_a_drive`, `test_most_entries_are_not_legible_for_drive`)
guards it: adding pronouns to the scope lexicon makes the reader claim a drive on most
entries and **fails the suite**. That is the mutation I ran, and it is the defect this
design exists to prevent.

### 1.4 The DEFAULT when neither is legible

**The default is `None` — an unreading, not a cell.**

```python
UNATTESTED_DRIVE = None
```

This is rule 3 (*uninstrumented is not zero*) applied to the drive layer, and it is the
honest default for the same reason rule 3 exists: a drive inferred from an entry that does
not carry one is a drive nobody wrote. Concretely:

- `drive_of({"text": ""})` → `drive = None`
- `drive_of({"text": "I had a day. It was fine."})` → `drive = None`
- `prescription_for(None)` → `"unreadable"` (the same sentinel `read_line` returns)

A defaulted cell would fill the distribution and look informative. The unread count is the
number that decides whether the instrument works, so it is printed beside the distribution
and never folded in. Measured: **40 of 81 entries unread (49%)**, 7 mixed, 34 legible.
The unread entries are not random noise — 16 are direction-legible but scope-unread (a
dream entry names a state but no object), 6 are the reverse, and 9 say nothing at all
(two of them are literal "Test" / "Final test" stubs). That breakdown is the actual
diagnostic of where the reader is thin.

### 1.5 What to do when BOTH are present (a mixed entry)

**Mixed is allowed and named, never forced into a cell.**

The model's own falsifier F4 is *"if eros and agape always co-occur in the same entries
they are one axis; 4 cells → 2."* That is a real possibility, and the reader has to be able
to **see** it rather than resolve it. So:

- `_pole(left, right, ...)` returns `"mixed"` when the two poles **tie with non-zero
  counts**, and `None` when both are zero. Those are two different states:
  - `None` = *nothing legible* → the crossed cell is `None`;
  - `"mixed"` = *both poles present and balanced* → the crossed cell is `None`, but the
    entry is counted as `mixed` in `drive_evidence`, **separately from `unread`**.

Measured: 16 entries carry both eros and agape evidence; 15 name both a self-object and an
other-object; **7 tie on at least one pair**. Those 7 are not errors and not dropped — they
are the entries where the model's own F4 is live, and a reader that forced them into
`eros-agency` would be manufacturing evidence for the layer it is supposed to test.

`drive_of` returns both the `direction` and `scope` verdicts *and* the `drive`, so a caller
can see `{"direction": "eros", "scope": "mixed", "drive": None}` — direction legible,
scope not, no crossed cell. That shape is deliberate: it is the difference between "this
entry is eros but its object is unclear" and "this entry says nothing."

---

## 2 · How a drive is STORED

### 2.1 The six logbook properties

The canonical model's §7.3 specifies six properties (one changed, five added). The drive
row:

| property | change | type | who sets it | note |
|---|---|---|---|---|
| `Drive` | added | **select: 4 drive-cells** | parsed | which drive the entry evidences |

### 2.2 Single-select, and why that is defensible here

The canonical model's multi-select rule (§1.1) is explicit:

> multi-select is granted **across** axes. It is **never** granted **within** one — an axis
> whose values may co-occur is a tag set, and its cells stop discriminating.

`Drive` is **one axis** — the scope/direction pair is a single diagnostic layer, not two
axes — so the rule says single-select. **I am not asking for an exception.** But the rule
also has a presupposition: that within-axis co-occurrence would be a *tag set*, and the
test for that is whether two values can be simultaneously true without collapsing the cell.
Here they can: an entry can carry both eros and agape evidence (16 of 81 do).

**So single-select is granted, and the mixed entry is handled by leaving `Drive` empty.**
That is not a fudge — it is exactly the pattern the model already uses for `Genre Scope`,
where F7 fired and an unassignable scope becomes an **unset field with a flag**, not a
guessed value. A mixed entry gets `Drive` unset and is counted as `mixed` in the reading;
it is never assigned the modal cell.

If a future multi-select is wanted, the argument would be: *the two pairs are orthogonal
axes (direction × scope) and multi-select is granted across axes — therefore a row may hold
one direction value AND one scope value.* That is coherent and I would support it **if** the
logbook stored the two poles as separate properties (`Drive Direction`, `Drive Scope`)
rather than as four crossed cells. It does not today, and this record does not change the
canonical schema. What is stored is the crossed cell or nothing.

**Storage spec:**

| field | value |
|---|---|
| Notion type | `select` |
| options | `eros-agency` · `eros-communion` · `agape-agency` · `agape-communion` |
| cardinality | single-select |
| unset means | *no drive legible* **or** *mixed* — distinguished by the reading, not by the property |
| who sets it | the parser (parsed, not an operator field) |
| proposal flag | `drive_inferred: true` while the layer is uncalibrated — same discipline as `genre_inferred` from F7 |

**No Notion write was applied.** The API was unreachable throughout
(`curl https://api.notion.com/v1/users` returns `000`); all of §2 is specification.

---

## 3 · How a drive is USED in a stage reading

### 3.1 The mechanism

The diagnostic unit is the cell — (quadrant × drive × line) at a stage. The mechanism by
which a drive changes a reading is deliberately **one table lookup**, because the claim
under test is whether the four cells *name* different actions, and a rule would be free to
invent a difference the cells do not carry.

```python
PRESCRIPTION = {
    "eros-agency":     "increase the load — the limit is the point",
    "eros-communion":  "increase the reach — the others are the point",
    "agape-agency":    "reduce the load — restore the substrate",
    "agape-communion": "reduce the demand — be with the people involved",
}
```

`prescription_for(drive)` returns the cell's action, or `"unreadable"` for `None` / an
unknown drive. That is the whole computation.

### 3.2 The actual computation in a reading

The reading does not change the **rung**. Stage science is unwritten for 14 of 15 lines
(the canonical model §5), and `lens_model.stage_of` refuses A5 and any line without a
rung — a drive must not become a back door to inventing one. What a drive changes is the
**action attached to the reading**:

```
reading = {line, rung, drive, prescription, ...}
```

`cmd_read` already computes `line → rung` (or `unread`). The drive layer adds one field:
the prescription the rung implies *given the drive that produced the evidence*. A reading
therefore carries:

1. the rung (unchanged — stage science owns it);
2. the drive that the evidence evidenced (from `drive_of`, or `None` / `mixed`);
3. the prescription (`prescription_for`, or `unreadable`).

The falsifier is then answerable **in shape**: a caller holding two readings that differ
only in drive can call `f3_evidence(before, after)` and get `comparable` / `distinct` /
`verdict`. The function is tested for all three branches: two readings differing only in
drive → `not-fired` (distinct actions); a collapsed table → `fired`; no comparable pairs →
`unanswerable`. It is a real branch, not a constant.

### 3.3 If the drive does not change the output

It does change the output — but only through `PRESCRIPTION`. If that table is cut to two
entries, `prescription_for` returns the same action for two cells, `selfcheck` reports *"the
layer is decoration and falsifier F3 has fired"*, and `lens doctor` fails. **That is the
cut mechanism.** The layer earns its place only as long as the table has four distinct,
pole-opposed entries, and the code is built so that removing one is a red gate rather than a
silent simplification.

**Recommendation: do not cut yet — but do not claim it works yet either.** The table is a
*proposal*, and §6 states what would confirm or kill it.

---

## 4 · How to CALIBRATE it

### 4.1 The honest answer

**Calibration cannot be done with current data.** This is the load-bearing sentence of the
record. The reason is not that calibration is hard; it is that the comparison F3 asks for
has never been taken.

To answer *"do the four drives prescribe different actions?"* you need, at minimum:

| requirement | what it means | do we have it? |
|---|---|---|
| **paired readings** | the same line at the same rung, read under two drives | **no** — `f3_evidence` returns `unanswerable` on the real journal: 0 comparable pairs |
| **a stage per line** | a rung to hold the reading at | **no** — 13 of 15 canonical lines have zero corpus cells (`lens.corpus_agreement()`); `rest`, `community`, `audience` are declared uninstrumented |
| **an action recorded as taken** | what the operator actually did, so "prescribed" can be checked against "did" | **no** — the journal records states and intentions, not prescriptions followed |
| **an outcome** | whether the action worked | **no** — no line has an outcome series |

A drive reading that is *legible* (A) is now real: 34 of 81 entries. But legibility is not
calibration. A distribution — "16 agape-agency, 12 eros-agency" — tells you the reader
runs; it does not tell you the reader is **right**, because nothing has been compared
against anything.

### 4.2 What a real calibration would be (specified, not performed)

If the data existed, the calibration would be this, and it is deliberately small:

1. **Take one line and one rung** where stage science exists or is authored — `vitality` at
   a stated rung is the model's own example, because sleep is the case it uses.
2. **Collect two sets of entries** that the reader assigns to `agape-agency` and
   `eros-agency` respectively, on that line at that rung. Measured: the journal already
   supplies both — 16 agape-agency and 12 eros-agency entries overall, and sleep appears
   in both ("sleep messed up", "exhausted from incomplete sleep" = agape; "fix my sleep so
   I can train harder" = eros).
3. **Have the operator state, blind to the drive label, what they did next** — rested, or
   loaded. That is the ground truth. Without it the calibration is circular: the reader
   assigns a drive and the same reader grades whether the drive was right.
4. **Compare.** If the agape-agency entries were followed by rest and the eros-agency
   entries by load, the drive *predicted* the action and F3 is **not-fired** (the drives
   differ). If both groups were followed by the same action, F3 is **fired** and the layer
   is cut.

**What would falsify it:** an operator who, reading their own agape-agency entry, would
prescribe *more* load — the same prescription as the eros-agency entry. If that happened
for even one line, the drive layer is decoration for that line and should not be used
there.

### 4.3 The data that does not exist, and how to get it

- **A stage per line per rung.** The canonical model already says this is unwritten and the
  corpus cannot bootstrap it (§9). Until a rung exists for `vitality`, there is nothing to
  hold a drive reading against. *How to get it:* author stage cells for the 13
  uninstrumented lines, or narrow the drive layer's claims to the lines that have cells.
- **A recorded action.** The journal has no "what I did" field distinct from "what I felt."
  *How to get it:* one optional operator field (`Action Taken`) on the logbook, or a
  weekly synthesis that records action per line. This is the single cheapest addition that
  would make F3 answerable, and it is a smaller lift than the stage science.
- **A blind label.** The operator must state the action *before* seeing the drive label, or
  the reading is graded by the thing it is testing. *How to get it:* file the reading,
  record the action, then attach the drive.

None of this exists today. §4.2 is a specification of what calibration would require, not a
claim that it was done.

---

## 5 · What to BUILD in stage-diagnostics

### 5.1 Code written (stdlib only, existing style)

All in `src/lens_model.py`, following its rule-as-pure-function style:

| function | signature | returns |
|---|---|---|
| `drive_of` | `(entry: dict) -> dict` | `{direction, scope, drive, mixed, hits}` — the two pole verdicts and the crossed cell or `None` |
| `_pole` | `(left, right, left_name, right_name)` | one pole name, `"mixed"`, or `None` |
| `prescription_for` | `(drive: str) -> str` | the cell's action, or `"unreadable"` |
| `drive_evidence` | `(entries) -> dict` | per-cell counts plus `mixed` and `unread` |
| `f3_evidence` | `(before, after) -> dict` | `{comparable, distinct, verdict, pairs}` — F3's answer shape |
| `DRIVE_MARKERS` | the four pole lexicons | — |
| `PRESCRIPTION` | the four candidate actions | — |
| `UNATTESTED_DRIVE` | `None` | — |
| `selfcheck` | extended | now fails on a collapsed/under-covered `PRESCRIPTION` |

`src/lens.py` gains:

| command | what it does |
|---|---|
| `lens drives --journal <files…> [--before J] [--after J]` | reads entries, prints the drive distribution with `mixed` and `unread` called out, then the F3 verdict |
| `lens model` | now prints `drive actions:` — one prescription per cell |

### 5.2 Tests added

`tests/test_drive_layer.py`, 30 tests in 6 classes:

| class | what it pins |
|---|---|
| `TheFourCellsNameFourActions` | four cells, four *pole-opposed* actions; the F3 pair differs; a collapsed table fails `selfcheck` |
| `AnUnreadDriveIsNotACell` | empty / markerless / single-word entries read as `None`; `prescription_for(None)` is `unreadable` |
| `MixedIsAllowedNotForced` | a tie reads `mixed`; `mixed` ≠ `unread`; every entry counted once |
| `F3NeedsPairedReadings` | `unanswerable` with no pairs; a pair differing in rung or line is not comparable; a collapsed table yields `fired`; a matched pair yields `not-fired` |
| `TheReaderCoversTheRealJournal` | runs the reader over the real 81 entries; <75% legible; all four cells reachable; `unread`/`mixed` reported |
| `TheDriveLayerIsInTheModel` | `selfcheck` clean; every drive is a crossing of the two pairs; markers non-empty |

Each was **mutation-tested**: adding pronouns to the scope lexicon fails 3 tests; defaulting
an unread pole to a cell fails 6; forcing a mixed tie into a cell fails 3. A guard that has
never been red is not a guard.

### 5.3 Suite counts

| | tests | result |
|---|---|---|
| **before** | **96** | `OK` |
| **after** | **126** | `OK` |

Command: `python3 -m unittest discover -s tests -t .`

---

## 6 · The verdict on F3

> **On the evidence available, F3 is UNANSWERABLE — not "not-fired", and not "fired".**

The precise statement, in three parts:

1. **The layer is now readable.** A drive can be read from an entry, mixed entries are
   allowed and counted, and the unread share is reported honestly. On the real journal:
   34 legible (42%), 7 mixed (9%), 40 unread (49%), across all four cells
   (agape-agency 16 · eros-agency 12 · eros-communion 4 · agape-communion 2). This was
   the thing that did not exist before, and it now does.

2. **The comparison F3 asks for has never been made.** `f3_evidence` returns
   `unanswerable` on the real data: **0 comparable pairs.** F3 is a claim about two
   readings that differ *only* in drive, on the *same line at the same rung*. The journal
   holds no rungs, no paired readings, and no record of the action actually taken. So the
   honest verdict is neither "the drives differ" nor "the drives are the same" — it is
   **"we do not know yet, and here is the specific evidence that would tell us."**

3. **The specific missing evidence**, in dependency order:
   - **a stage per line** (13 of 15 canonical lines have no corpus cells; 3 are declared
     uninstrumented) — without a rung there is nothing to hold a reading at;
   - **a recorded action per reading** (the journal records states and intentions, not what
     was done) — the cheapest addition, and the one that would make calibration possible;
   - **a blind label** (the operator states the action before seeing the drive) — otherwise
     the reading grades itself;
   - **paired readings** (same line, same rung, two drives) — the unit F3 is about.

**If the layer is not worth that, cut it now.** The table is four candidate actions and no
evidence that any of them is right. That is a legitimate reading of the situation, and it
is the one the canonical model's own §8 invites: *"it is derived, not calibrated, and no log
has ever been read for drive."* A log has now been read, and what it shows is that the
layer is *legible* and *unvalidated*. Whether legible-but-unvalidated earns a Notion
property is the operator's call; this record's job was to make the call answerable, and it
now is.

---

## 7 · Objections to the canonical model's treatment of drives

Written here because the canonical model is not to be modified. In order of importance:

1. **The §2 example is asserted, not shown.** *"I fix my sleep because my body is broken"
   vs "…because I want to train harder"* is offered as proof that the drives prescribe
   opposite actions. It is an illustration of the *claim*, not evidence for it — and the
   model itself concedes (§8) that no log has been read. The example smuggles in the
   conclusion: it assumes the two sentences *are* the two drives rather than demonstrating
   that a reader could tell them apart from the text. This record separates the two: the
   reader can now tell them apart (A), and the prescription difference is still unproven
   (B).

2. **The corpus's "(Agape / Eros)" label is doing less work than the model implies.** The
   template names the four pathology markers "(Agape / Eros)", and the drive layer's
   derivation doc (§3) treats the corpus as already encoding the drives. Measured: the
   markers are uniformly **stage-relative** (clinging to this rung / grasping the next) and
   380 of 816 cells carry *both* hold- and reach-language. The corpus encodes a
   **stage** contrast wearing a **drive** label. Reading drives off the corpus would have
   been reading stage, and calling it drive.

3. **The multi-select rule is stated as absolute but its presupposition is questionable.**
   §1.1 says multi-select is never granted within an axis because co-occurring values would
   make it "a tag set." But the drive pairs are *orthogonal by construction* (§2), and 16 of
   81 real entries carry both poles of a pair. The rule as written forces the log to choose
   between "this entry is mixed" and "this entry is agape" when the truth is the former. My
   resolution (leave `Drive` unset and count `mixed` separately) works within the rule, but
   the rule itself will keep generating this tension until it names what to do with a
   genuinely mixed entry. The model should either grant within-axis multi-select for
   orthogonal pairs or specify the mixed state as a first-class value; right now it does
   neither.

4. **The drive layer is stated as one of five layers, which overstates its maturity.** §6
   lists quadrant / axis / drive / line / stage as peers. Measured: the quadrant bijection
   is exact, the axes and lines are enumerated, the stage ladder is 17 rungs — and the
   drive has no reading rule in the canonical model at all (this record supplies the first
   one). Presenting it as a peer layer invites the reader to assume it is as instrumented as
   the others. It is the only layer whose core claim is still a falsifier.

5. **The falsifier F3 is under-specified as written.** "If `A1 + agape-agency` and
   `A1 + eros-agency` call for the same action" — but *which* action, judged by whom,
   against what? Two readings can "call for" different actions and still be wrong about the
   life, or call for the same action and be right. §8 names F3 as "the one to watch" but
   gives no observation procedure. §4.2 above is an attempt to supply one; the model should
   either adopt something like it or restate F3 as what it actually is — a question no
   current artefact can answer.

**What the model gets right, and this record depends on:** the falsifier is the correct
shape. A layer that could not be cut is not a layer, it is a decoration, and §8's
willingness to say *"cut it"* is the reason this record could be written at all. The drive
layer is now cuttable on evidence — which it was not before.

---

## 8 · Authority

This record is **proposed**. It does not amend the canonical model; where it disagrees, the
canonical model wins and the disagreement is stated in §7. Code in `stage-diagnostics`
(`src/lens_model.py`, `src/lens.py`, `tests/test_drive_layer.py`) is committed with it.

**What would change the verdict:** a stage per line, a recorded action per reading, and one
paired reading (same line, same rung, two drives). With those, `f3_evidence` returns
`not-fired` or `fired` on real data, and §6 stops being `unanswerable`.