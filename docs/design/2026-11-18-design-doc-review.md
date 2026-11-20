---
status: proposed
date: 2026-11-18
description: "A hostile design review of 2026-11-18-lifeos-schematics.md and 2026-11-18-the-lifeos-stack.md against the canonical model, with every quantitative claim re-derived from the committed snapshots in holon/_kernel and stage-diagnostics/_kernel."
tags: [life-os, review, red-team, schematics, stack, stage-diagnostics]
supersedes: []
---

# Hostile design review — the Life-OS schematics and the Life-OS stack

**2026-11-18.** Two documents under review, neither previously read critically:

- **S** — [`2026-11-18-lifeos-schematics.md`](2026-11-18-lifeos-schematics.md) (57 KB, 850 lines), the Notion side.
- **T** — [`2026-11-18-the-lifeos-stack.md`](2026-11-18-the-lifeos-stack.md) (84 KB, 1396 lines), the pipeline.

Ground truth: [`2026-11-18-the-canonical-lifeos-model.md`](2026-11-18-the-canonical-lifeos-model.md) (**C**), which wins wherever
they disagree. Neither document under review was modified.

---

## Verdict

| document | buildable as written? | one line |
|---|---|---|
| **S** — the schematics | **with corrections** | The property set, the line registry and the refusal list are sound and unusually honest, but two of its ten views are provably empty-or-wrong, its headline property count contradicts the canon, and its AM-1 arithmetic rests on a type the cited snapshot contradicts. |
| **T** — the stack | **no** | The contracts and the failure taxonomy are the best writing in either document, but the core algorithm emits a fabricated `stage: 0` in the one branch the whole design exists to forbid, its pathology detector can never fire, and its capture contract breaks the canon's single-required-choice rule for 95.3% of the log. |

Neither document is *close* to unbuildable in the sense of being confused. Both are precise. The
defects are local and specific, which is why they are worth fixing rather than rewriting.

---

## How I checked

Every count either document states was re-derived from committed snapshots. Nothing live: `curl
https://api.notion.com/v1/users` → **`000`, exit 7**, confirmed again this session, so every
workspace claim below is a snapshot claim and is labelled with the file it was checked against.

| check | how |
|---|---|
| Logbook row count and `Type` distribution | `_kernel/streams/logbook_rows.json` (7,984 row objects) |
| Stream row counts, `Dimension`, declared `Type` | `stage-diagnostics/_kernel/streams_snapshot.json` (41 streams) |
| View counts and the named views | `_kernel/views_detail.txt` |
| Database property lists and row counts | `_kernel/db_inventory.json`, `_kernel/lifeos_schema.md`, `_kernel/schemas_live.json`, `_kernel/rows_cache.json`, `stage-diagnostics/_kernel/schema_articulation.json` |
| Corpus line/cell coverage | `stage-diagnostics/_kernel/stage_library_manifest.json` (48 lines, 816 cells, 17 stages, 5 axes) |
| Genre counts and the scope split | ran `python3 scripts/check_genre_coverage.py` |
| Cited source lines | opened `tools/verify_trajectory.py:347`, `tools/fix_views.py:1-14,66-77`, `tools/notion_client.py:28`, `stage-diagnostics/src/lens.py:73,207,238-241`, `src/lens_decide.py:1-14` |
| The worked example | read the corpus entry `2025-12-24-subjective-001` at `knowledge-base/LifeOS/Self/Logbook/journals/2025-12.md:38` and counted it |
| The commit the stack says landed | `git log --oneline -1 767c1e8` → `767c1e8 the genre guard was vacuous: rewrite to the canonical four, and F7 has fired` |

Findings are ranked by cost: **[blocks]**, **[wrong number]**, **[silent]**, **[misleads]**,
**[nit]**. Each names the quote, the canonical rule it breaks, and the smallest fix.

---

## Findings

### 1 · The stack requires a genre on every row — the capture-budget violation, in the load-bearing contract · **[blocks]**

> **T** §2.1 rule 1 (lines 248-249): "`operator.genre` is **required and single-select** — the only
> required operator decision (canonical §7.1). A row with no genre fails validation; it is not
> defaulted."
>
> The contract itself (line 226) has no `?`: `"genre": "enum<review|practice|dream|relapse>"`.
> And C1's inputs (line 145) include "vault `journals/*.md`; vault `activities|sleep|…` monthly
> files" — so a sleep row, a transaction row and an activity row all enter the same contract.

**Canonical rule broken.** C §7.1 (line 286) grants **one** required choice — *"**operator — one
single-select** | **the only required new decision**"* — and lines 289-291: *"**Everything else is
parsed.** … any additional required choice is a tax on the habit."* C §7.3 (line 328): *"**The
operator makes one required choice** (Genre); `Lesson Domain` is optional"* — in a section whose own
table makes `Genre Scope` and `Practice Form` **parsed** (lines 322-323).

**Why it is expensive.** 7,607 of 7,984 rows (95.3%) are not `Mind` — verified: `Type` in
`logbook_rows.json` is Activity 5,796 · Money 997 · Interaction 399 · Mind 377 · Diet 290 ·
System 122 · Work 2 · Body 1. **S** §1.2 C1 (line 82) says the opposite and says why: *"`Genre`
**must be empty**"* when `Type` ≠ `Mind`, because *"the operator's one required choice would become
a required choice on 95% of rows that have no genre."* The two documents give **opposite answers to
"which rows need a genre"**, and T's header cross-check table (lines 31-37) claims they agree on
every load-bearing point without listing this one. T's rule would fail validation on 7,607 rows at
B6.1 and cannot be satisfied at capture for a Money row at all.

**Smallest fix.** In T §2.1 rule 1, replace with: *"`operator.genre` is required **iff the row is a
subjective row** (`source_props.notion_type == Mind`, or a vault journal entry); it is `null` on
every other row and `null` is valid."* Mirror S §1.2 C1. Then fix B0.2's rejection case ("missing
genre") to read "missing genre **on a Mind row**".

---

### 2 · `stage: {"floor":0,"median":0,"ceiling":0}` when nothing held — a fabricated number in the one place the design forbids one · **[wrong number]**

> **T** §3.4 (lines 662-667):
> ```
> if not held:
>     return reading(line, period, state="measured",
>                    stage={"floor":0,"median":0,"ceiling":0},
>                    integrity="gapped",
>                    first_break={"rung": min(broken) if broken else None, …},
>                    provisional=True)          # nothing held at or below the anchor
> ```

**Canonical rule broken.** C §3.1 rule 2 (lines 120-123): *"**Uninstrumented is not zero.** …
They report **"unreadable"**, never a low stage."* And the stack's own contract:

> **T** §2.3 rule 1 (lines 385-387): "**`stage` exists iff `state == "measured"`.** … There is no
> encoding in which a non-measurement produces a number. `doctor` fails on any other combination."

and **T** §6.2 (lines 1096-1098): *"No arithmetic anywhere coerces them to `0`."*

This branch sets `state="measured"` **and** a stage of 0/0/0. That is a measurement with a
fabricated number in it — the exact thing §2.3 rule 1 and §6.2 exist to prevent, and the thing the
design's whole "four states kept apart" section is built on.

**It is also a regression against the code it cites.** `stage-diagnostics/src/lens.py:247-249`
carries the comment: *"Rule 3: an axis where no line has an articulated rung is UN-ATTENDED, not
stage 0. The old `else 0` filed 0/0/0 — a rung below the ladder's first…"*. The stack reintroduces
the bug that comment records as fixed.

**Propagation.** A 0 flows into §3.7's axis stage as `min(floor)` / `median(medians)` /
`max(ceiling)`, and into §3.8's `ols_slope` as a real data point, so one line with rows but no held
capacity can report an axis as `decaying` and A5 as `decaying` with it. §2.3 rule 1's `doctor` check
does not catch it, because this reading *is* `state == "measured"`.

**Why the verification misses it.** B3.1 (line 1018) tests three cases: full ladder + rows →
`measured`; ladder + no rows → `unread`; no ladder → `uninstrumented`. The case "ladder + rows, but
nothing holds" is not in the fixture set, so the "none of them 0" assertion never runs against the
branch that produces a 0.

**Smallest fix.** Replace the branch with a fourth line-level state the contract already has room
for — `state: "measured"`, `stage: null`, `state_reason: "no_rung_held"`, `integrity: "gapped"`,
`provisional: true` — and add to B3.1: *"a line with a ladder and rows but no held rung → `stage:
null`, `state_reason: no_rung_held`, and `doctor` fails if any reading pairs `stage: 0` with
anything."*

---

### 3 · `gaps` is empty by construction — the pathology detector can never fire · **[silent]**

> **T** §3.4 (line 673): `gaps    = [r for r in broken if r < ceiling]    # dark-allergy: skipped foundation`
>
> **T** §2.3 rule 3 (lines 393-395): "**`gaps` is the pathology signal.** A rung below the ceiling
> judged `failing` means a foundation was skipped (the corpus's `dark-allergy`). … it sets
> `integrity: "gapped"` and blocks confirmation without `--force`."
>
> **T** §3.4 (lines 706-708): "**`require_held_below`** is retained from `lens.py:73` and given
> teeth: a `gaps` entry means a rung below the ceiling is failing … and `lifeos confirm` refuses it
> without `--force`."

Trace the two search paths in §3.4:

- **Gallop up** (anchor holds): probe `anchor+1`, `+2`, `+4` … The loop `break`s on the first
  `strained`/`failing`, and only continues while the verdict is `holds`. So **every probed rung
  below the ceiling is, by construction, `holds`.**
- **Walk down** (anchor does not hold): probe `anchor-1`, `anchor-2` … and `break` at the first
  `holds`. So the highest held rung is the last one probed, and every broken rung is **above** it.

In both paths `broken ∩ [1, ceiling) = ∅`. Therefore `gaps ≡ []`, `integrity` is always
`"integrated"`, `dark-allergy` is undetectable, and the confirmation-refusal path in §2.3 rule 3
and §3.4 is **unreachable code**. B3.1 never tests it; B5.1 plants violations for `a5.stage`, an
unconfirmed reading, `kosmos-import` and a missing tombstone — never a gapped reading.

**Smallest fix.** Either (a) probe one rung below the floor before deriving — `probe(floor - 1)`
when `floor > 1` and budget remains — so a skipped foundation is observable; or (b) delete `gaps`
and `integrity` from the contract and stop claiming the pathology is detected. (a) is better and
costs one judge call.

---

### 4 · Phase 6 writes the relation before creating its target, and calls the target "48 → 14" · **[blocks]**

> **T** B6.2 (line 1044): "Write the five Logbook properties: `Genre` (single-select, 4), `Genre
> Scope`, `Practice Form`, `Lesson Domain` (relation), `Drive`."
>
> **T** B6.4 (line 1046): "Rebuild the `Lines` database 48 → 14 so `Lesson Domain` can resolve."
>
> **T** §7.0 (lines 1201-1203): "This record uses **fifteen** throughout, because the enumeration
> is the construct and the count is its shadow."

Three separate defects in two rows:

1. **Ordering.** `Lesson Domain` is created at B6.2 and points at a database that B6.4 creates
   four rows later. **S** §4.1 A3 names this exact rule — *"a relation needs its target to exist
   first — `stage_library_sync.py:ensure_dbs` makes the same two-pass point for the same reason"* —
   and T's own §7.11 says the property "has nothing valid to point at". B6.4 must precede B6.2.
2. **The count.** "48 → 14" contradicts T's own §7.0 ("fifteen throughout"), and its own §4.7
   table (15 lines), and its own `Lesson Domain` enum (line 227, 15 values). One of the three is
   wrong; the build cannot start until it is one number.
3. **The verb.** "Rebuild" a 48-row database that `stage-diagnostics/scripts/verify_stage_library.py:102`
   locks with *"every corpus key is present and nothing extra"* means deleting 34 rows owned by
   another writer. **S** §2.2(b) rejects that option for exactly this reason and §5 R9 refuses to
   map the two taxonomies; **T** proposes to do it in a build step. It also violates **C** R7
   (line 27): *"**Nothing is deleted** — supersede and archive."*

**Smallest fix.** Reorder to B6.4 → B6.2; change B6.4 to *"Create a **new** `Lines` database (15
rows, key prefix `lifeos-line-`) and leave `Stage Lines` untouched"* — i.e. adopt S §2.1 tier (d)
verbatim, which T's header table already claims it agrees with (line 35) but its build step does
not.

---

### 5 · Two incompatible definitions of "the operator's surface", each disowning the other · **[blocks]**

> **S** §3.2 (lines 479-483): "That is 6 views removed for 10 added … **The 942 Logbook views are
> not touched here.** Their enumeration is build task **B0** … this document adds ten views to a
> database that already has 942 and therefore *depends* on B0 landing first."
>
> **T** §1.2 C7 (line 151): "Six centres replace 942 views."
>
> **T** §8 (line 1342): "**Any UI beyond text + JSON** | Six centres render to stdout and to
> `views/*.json`. A Notion or web surface is a projection of those view models and is not
> specified here."

**S** builds 10 Notion views onto the six **loop stages** (capture / parse / store / synthesise /
read / act — §3.0 line 287). **T** builds six JSON **decision centres** (week / axes / drive /
constraint / instrument / ladder — §4) and explicitly declines to specify a Notion surface. Both
use the word "centre" for different things, and each one's "done" is the other's "not specified":
S's ten views have no home in T's six centres, and T's six centres have no Notion rendering in S's
ten views. A reader who builds S believes the surface is done; a reader who builds T believes the
surface is a projection of JSON that does not exist.

This is not a style difference. S's rule is *"a view is built iff naming it changes what the
operator does next"* (§3.0); T's rule is *"a surface is admitted only if it names (a) one recurring
decision, and (b) an exclusion list"* (§4.0). They are different rules, and each would reject some
of the other's surfaces: S's V2 `Parse queue` has no exclusion list; T's C3 Drive Ledger has no
Notion view at all.

**Smallest fix.** One paragraph in each, pointing at the other as the authority for the operator's
surface. Given T §8's own admission, the honest split is: **T owns the surface semantics (six
centres, exclusions), S owns the Notion rendering of them** — which means S §3 must be re-cut from
the six loop stages onto T's six centres, or S must say plainly that its ten views are the
*transitional* Notion surface and T's centres are the target. Do not leave both claiming the word
"centre".

---

### 6 · AM-1's "250 of 377 Mind rows" rests on a `Type` the cited snapshot contradicts · **[wrong number]**

> **S** §1.5 (lines 148-154):
>
> | stream | `Type` | rows [snapshot] | the genre it implies |
> |---|---|---|---|
> | `Meditation` | Mind | **248** | `practice` |
> | `Dream` | Mind | **2** | `dream` |
> | `Reflection` | Mind | **0** | `review` |
> | `Mood` | Mind | 0 (Draft) | — |
> | **total Mind rows in a Mind stream** | | **250 of 377** | |

The snapshot it cites, `stage-diagnostics/_kernel/streams_snapshot.json`, says:

```
"Meditation": {"dimension": "spirit", "type": "Spirit", "rows": 248, "measured_by": false}
"Dream":      {"dimension": "mind",   "type": "Mind",   "rows": 2,   "measured_by": false}
```

Meditation is a **`Spirit`** stream, not `Mind`. The 41 streams in that snapshot carry `type` values
`Activity, System, Mind, Interaction, Money, Spirit, Work, Body, Resource, Diet` — a wider
vocabulary than `Logbook.Type`, whose options in `_kernel/lifeos_schema.md:156` are `Activity | Diet
| Body | Mind | Money | Interaction | System | Work` — **no `Spirit`**. `2026-11-17-command-centres.md:157`
says so in as many words: *"`Type` offers only 8 options (no `Resource`, no `Spirit`)"*. So the
workspace itself is inconsistent here, and S has picked one side without saying so.

**Why it is expensive.** Three load-bearing numbers inherit it:

- §1.4's verdict: *"required only on `Type` = `Mind` rows with no stream: **~127 rows in the whole
  7,984-row log**"* (line 127) — 377 − 250.
- §1.5's claim that *"for **66% of the subjective log**, the genre is already determined"* (line 156).
- D2's framing (line 526) and V3's starting size (lines 348-350).

If those 248 rows are `Spirit`, then **S §1.2 C1 forces `Genre` to be empty on all 248 of them**
(`Type` ≠ `Mind`), **V3 cannot see them** (its filter is `Type = Mind AND Genre is empty`), and the
largest practice corpus in the log becomes invisible to A2 while reporting no defect. That is the
silent-empty shape applied to the design's own enforcement view. The required-choice worklist is
then 377 − 2 = **375**, not 127, and §1.4's "1.6% of the log" becomes 4.7%.

**Smallest fix.** One line in §1.5 stating the reconciliation and its consequence: either
`Meditation` rows are `Type = Spirit` (in which case C1/C2/C3 and V3 must key on **dimension** —
`spirit` and `mind` both → A2 under AD-006 — not on `Type = Mind`), or they are `Type = Mind` and
the Streams table's `Type` is wrong and must be corrected before AM-1 is costed. Restate "~127"
against whichever is true.

---

### 7 · `L11` (≤ 12 views per database) is violated by the document's own step one · **[silent]**

> **S** Appendix B (line 819): "**L11** | each database carries **≤ 12 views** | 942 again | the
> ratchet against the failure this document exists to prevent."
>
> **S** line 821: "**L11 is the one I would guard first.**"
>
> **S** §3.1 adds **V1–V6 to Logbook** — six views, onto the 942 that §3.2 says are untouched.

Logbook therefore ends at 948 views. `942 > 12` today; `948 > 12` after the build. L11 as written
fails on the first commit of the first build step, and it is the invariant the author says he would
guard first. It also contradicts §3.2's framing ("6 views removed for 10 added"), which is a
*different* arithmetic over a different set.

**Smallest fix.** State L11 as the ratchet it is: *"no database's view count increases except
Logbook, whose count may not increase by more than the ten views in §3.1 and must decrease by six
(§3.2); the ≤ 12 target applies to every other database, and Logbook's target is set by B0."* A
guard that fails on day one is not a guard.

---

### 8 · V7 — "the single highest-value view in the set" — filters on two properties that exist in no snapshot · **[silent]**

> **S** V7 (lines 408-421): filter `{"and":[{"property":"Type","select":{"equals":"Weekly
> reading"}},{"property":"Direction","select":{"is_empty":true}}]}` …
> "**Measured: 0 of 11 readings carry a `Direction`**, and `2026-11-17-command-centres.md` §4 ranks
> this **G1, "highest"** … This is the single highest-value view in the set and it costs one `POST
> /v1/views`."

Checked against all three local schema vintages:

| source | `Synthesis.Type` options | `Synthesis.Direction` |
|---|---|---|
| `_kernel/lifeos_schema.md:192` | `Note \| Insight \| Reference` | absent |
| `_kernel/schemas_live.json` | (13 props) `Note\|Insight\|Reference` in `rows_cache.json` | absent |
| `_kernel/rows_cache.json` (365 Synthesis rows) | Note 272 · Reference 90 · Insight 3 | absent |

`Weekly reading` appears in **no** snapshot and `Direction` in **no** snapshot. S half-knows this —
A7 (line 519): *"both per the 2026-11-16 brief, neither in any snapshot"* — and
`2026-11-17-command-centres.md:157-158` tabulates the vintages and says so explicitly. But S then
ranks the view highest-value anyway, with no fallback and no non-empty assertion.

**Why it is the silent-empty shape.** `_kernel/skills_notion_api_traps.md` (Views): *"**Views are
not checked for you.** A filter naming a retired option shows nothing forever and reports nothing."*
If the 2026-11-16 brief is wrong about either property, V7 renders an empty table whose reading is
**"no un-attested readings"** — success reported on an empty set. S quotes this exact failure mode
in §1.1 for option renames (via `fix_views.py`) and does not apply it to its own view.

**Smallest fix.** Add to A7: *"V7 is not built until `Synthesis.Type` offering `Weekly reading` and
`Synthesis.Direction` are read back from a live data source. If either is absent, V7 is replaced by
a `Synthesis` view filtered on the property that does exist, and the '0 of 11' claim is restated
against a row-level count."* Add a B-step whose verification is `the view returns ≥ 1 row`.

---

### 9 · `review_scope` / `practice_form` "required iff" — the second capture-budget charge · **[blocks]**

> **T** §2.1 rule 2 (lines 250-252): "`operator.review_scope` is required **iff** `genre ==
> "review"`; `practice_form` is required **iff** `genre == "practice"`. Conditional-required is
> checked by `lifeos validate`, not by JSON Schema."
>
> Both sit in the `operator{}` block (lines 228-229), i.e. the human fills them.

**Canonical rule broken.** C §4.5 (lines 197-200): *"`Genre Scope` is an **operator field with a
parser-proposed default**, and any row whose scope was defaulted is labelled `genre_inferred: true`
so the reading can be marked provisional."* C §7.3 (lines 322-323) lists both as **parsed**. And
**S** §1.2 C5/C7 (lines 86, 88): *"`Genre Scope` ∈ {`episode`, `day`} before `Filed`; **empty is
legal** and means **unreadable for A2**, never guessed"*, with the explicit argument at lines 92-97
that defaulting would reproduce §4.2's failure silently.

Under T's rule a `review` row costs **two** required operator choices at capture (Genre + Genre
Scope), and a `practice` row two. That is the tax C §7.1 exists to prevent, and it contradicts
T's own §7.7 (line 1300), which says the opposite: *"`Genre Scope` is an **operator field with a
parser-proposed default**"*.

**Smallest fix.** Delete rule 2 and replace with: *"`review_scope` and `practice_form` are
**parsed**; `null` is valid and means the unit is unreadable for that row. `lifeos validate` rejects
a non-null value on the wrong genre and a **missing** value only when the row is already labelled
`genre_inferred: true` and has been read into a period."* (i.e. enforce the invariant, not the
presence). Then add the conditional-required case to B0.2's reject list in place of the current one.

---

### 10 · `f8_single_axis_determines` is inverted, and has no consumer · **[wrong number]**

> **T** §2.4 (lines 464-466): "**`f8_single_axis_determines`** is the routine form of canonical
> falsifier F8: recompute the classification with each axis dropped in turn; **if the class never
> changes, one axis is carrying A5** and the finding is emitted to the Constraint centre rather than
> fixed silently."
>
> **T** §3.8 (lines 830-833):
> ```
> loo = { k: classify_without(measured, k, cfg) for k in measured }
> return { class: cls, slopes, rising, falling, flat,
>          flat_band: cfg.flat_band, window_periods: cfg.a5_periods,
>          f8_single_axis_determines: len(set(loo.values())) == 1 }
> ```

`len(set(loo.values())) == 1` means **dropping any single axis leaves the class unchanged** — that
is, *no* axis is determinative. The doc's own gloss says the opposite ("one axis is carrying A5").
So the flag is `true` exactly when F8 has **not** fired, and a consumer that reads it as written
would demote A5 in the case where A5 is robust to every single-axis deletion. §3.8's guarantee 2
(*"a `a5.class` is never derived from a single axis when ≥2 are measurable (the `loo` check runs
every period)"*) is therefore unenforced by the field that claims to enforce it.

Second, smaller defect: §2.4 says the finding "is emitted to the Constraint centre", but **C4's
block list** (§4.4 line 932) is *"the named constraint with its reading; the A5 class + slopes; the
gap to that line's `first_break`; its `direction`"* — no F8 slot. The flag is computed and dropped.

**Smallest fix.** `f8_single_axis_determines: any(loo[k] != cls for k in loo)` — i.e. true when
some single axis's removal changes the class. Add `f8` to C4's blocks, or delete the flag and the
guarantee.

---

### 11 · `mixed` is reachable with zero falling axes; `compounding` is unreachable at two axes · **[wrong number]**

> **T** §3.8 (lines 823-827):
> ```
> if len(rising) >= 3:                        cls = "compounding"
> elif len(falling) >= 3:                     cls = "decaying"
> elif len(rising) == 1 and not falling:      cls = "local-growth"
> elif not rising and not falling:            cls = "stalled"
> else:                                       cls = "mixed"
> ```
>
> **T** §3.8 table (line 844): "`mixed` | some rising, some falling, no majority |
> contradictory; the Constraint centre names the falling axis."

With two measurable axes both rising: `len(rising) == 2` (not ≥3, not ==1), `falling` empty →
falls to `else` → **`mixed`**, whose stated reading is *"contradictory; the Constraint centre names
the falling axis"* — and there is no falling axis. `compounding` is likewise unreachable whenever
fewer than three axes are measurable, which is the *normal* early state (14 of 15 lines
uninstrumented). So a life in which every measurable axis is rising reports "contradictory", and
the class the canon singles out as the good case can never be reached.

**Smallest fix.** Make the thresholds relative to the number of measurable axes and make the
classes exhaustive:
`rising == len(measured)` → `compounding`; `falling == len(measured)` → `decaying`;
`rising and not falling` → `local-growth`; `falling and not rising` → `mixed-declining`;
`rising and falling` → `mixed`; neither → `stalled`. Add the two-axes-both-rising case to B3.3.

---

### 12 · The craft/earning `also` row is both the justification for `also_evidences` and a hard `doctor` error · **[misleads]**

> **T** §2.2 (lines 326-331): "**Why `lines` is one primary plus `also`.** The canonical law is
> *"no row feeds two lines"* (§3.1 rule 1). Real prose violates it constantly — **"I shipped the
> feature and got paid" is craft *and* earning.** Rather than force a false choice or break the
> law, the parser names one primary … and any number of `also`."
>
> **T** §6.3 rule 4 (lines 1117-1119): "The **craft / earning / stewardship triple is checked
> every period** as a hard gate: a row whose primary is one of the three and which **also** feeds
> another is a `contract.disjoint_lines` failure, not a warning."

The design's own worked example for why `also` exists is the exact row §6.3 makes a **doctor
error**. So an honest parser that emits `also` for "I shipped it and got paid" fails
`contract.disjoint_lines`, and B2.1's verification (*"0 unplaced of 75"*, line 1011) fails with it.
The parser cannot both follow §2.2 and pass §6.3. §9.2 calls the line assignment "the weakest
contract" but does not notice that the two halves contradict.

**Smallest fix.** Say which is true: either the parser must **never** emit `also` for a row whose
primary is craft/earning/stewardship (in which case §2.2's example is illegal and should be
replaced), or §6.3 rule 4's hard gate must fire only when the *same* row is primary for two of the
three (which is what "disjoint" actually means and is already covered by
`no row has two primary lines`). The second is the coherent reading; adopt it and drop "and which
also feeds another".

---

### 13 · V2 `Parse queue` is `Logbook: all rows`, the view §3.3 rejects · **[misleads]**

> **S** V2 (line 327): filter `{"property":"Status","status":{"equals":"Captured"}}` …
> "**Measured: 7,898 of 7,984 rows are `Captured`**."
>
> **S** §3.3 (line 497): "| `Logbook: all rows` | the default table already is this view. The
> workspace has 942 views partly because someone built it |"

In the only row-level snapshot, **all 7,984 rows are `Captured`** (`Status` counter:
`[('Captured', 7984)]`, zero `Filed`, zero `Void`). So V2's filter matches every row, and V2 *is*
`Logbook: all rows` — the view the same document rejects one section later. The 7,898 figure is
sourced to `2026-11-17-command-centres.md` §1, not to a row-level snapshot, and the snapshot
contradicts it.

V2's decision is also unservable as stated: *"which row does the parser take next, and **is the
backlog growing or shrinking**?"* A filter on a status that every row holds cannot show a trend.

**Smallest fix.** Either give V2 a real discriminator (the oldest `Captured` row by `Date`, plus a
count — which is what the decision actually needs), or admit it is the default table and drop it,
which removes one view from a database with 942.

---

### 14 · V9's premise is false: `Due` is set on 395 of 1,071 rows, and the doc's own rule voids the retirement · **[misleads]**

> **S** V9 (lines 449-452): "**Replaces `Today` and `Due this week`**, which filter on `Due` — a
> property the command-centres record measured as **set on 0 of 1,071 rows** [snapshot]. Caveat
> carried forward from that record: **verify `Due`'s population before retiring either; if `Due` is
> populated, the item is void and the views stay.**"
>
> **S** §3.2 (line 475): "| `Trajectory: Today`, `Due this week` | **V9** | filter on a property set
> on 0 rows (verify first) |"

Measured on `_kernel/rows_cache.json` (`Trajectory`, 1,071 rows): **`Due` is set on 395 rows** (36.9%).
The falsifier the doc hands the reader has already fired, and §3.2 records the retirement as decided
anyway. Same snapshot: `Active` = 235, `Active` with a `Cycle` = 20, so **215** Active rows with no
period — not the 223 the doc carries forward from command-centres.

**Smallest fix.** Move `Trajectory: Today` / `Due this week` out of §3.2's "retire" table into
§3.3's rejected list, with the measured 395/1,071 as the reason; restate the 223 as 215 or label it
with its vintage.

---

### 15 · The line `median` is a median over *probed* rungs, so it depends on the search path · **[wrong number]**

> **T** §2.3 rule 2 (lines 388-392): "**`floor`/`median`/`ceiling` are a distribution over *held
> rungs of one line*, not over different lines.**"
>
> **T** §3.4 (lines 659-672): `held = sorted(r for r, v in probes.items() if v == "holds")` …
> `median = median(held)` … `ceiling = held[-1]`.

`probes` contains at most `max_probes_per_line` (default 5) rungs, chosen by the gallop
(anchor, +1, +2, +4 …). So `median` is the median of **the rungs the search happened to visit**,
not of the line's held rungs. With anchor 3, the gallop visits 4, 6, 10; if all three hold,
`held = [3,4,6,10]`, median 5, ceiling 10. With anchor 4 the same evidence yields `held = [4,5,7,11]`,
median 6. The reading is reproducible **for a fixed anchor** — which the doc does claim for the
evidence string (§3.3: *"the same store always produces the same evidence string"*) — but the
median's dependence on the anchor is never stated, and the anchor is `last_confirmed_stage(line) or
ladder.entry_rung`, i.e. a human judgement.

**Smallest fix.** One sentence in §3.5: *"`median` is the median of the rungs the bounded search
probed, not of all held rungs; it is reproducible for a given anchor and shifts when the anchor
shifts. A `ceiling` reached in ≤ 2 probes is marked `search_shallow: true`."* And add
`budget.used` to the reading so a reader can see how thin the distribution is.

---

### 16 · The stack says 0 of 15 lines have a cell; the canon says `meaning` has 2 of 17 · **[misleads]**

> **T** §7.1 (lines 1221-1223):
>
> | check | result |
> |---|---|
> | canonical lines present in the corpus line set | **1 of 15** (`meaning`) |
> | …and that one is the same construct | **no** — corpus `meaning` is `culture · LL` … A false friend. |
> | canonical lines with ≥1 cell at ≥1 rung | **0 of 15** |

Measured on `stage_library_manifest.json`: `meaning` is present (`kind: culture`, `quadrant: LL` ✓)
and has **17 cells, 2 with a non-empty `named_capacity`**. So the third row is wrong, and it
contradicts both the row above it and **C** §9 (line 380): *"the fifteenth (`meaning`) exists only
as a false friend … and holds **2 non-empty cells of 17**."*

**Smallest fix.** Change the row to *"canonical lines whose cells belong to the same construct:
**0 of 15** (`meaning` has 17 cells / 2 named, all for the corpus's `culture · LL` construct)"*.
The point survives; the number as printed does not.

---

### 17 · The Drive Ledger cannot make its decision, and `forks` has no derivation · **[misleads]**

> **T** §4.3 C3 (line 919): "**Decision** | *Am I acting from the drive I chose — and is this a
> recovery period or an overload one?*"
>
> **T** §6.4 rule 1 (line 1132): "**`drive.cell: null` is the default**, meaning `undetermined`."
> Rule 2 (line 1134): "A cell with fewer than 3 rows in a period renders `thin` and produces **no
> prescription**."
>
> **T** §4.3 (line 923): "**Why it exists even though uninstrumented** | It is the **only** surface
> that can falsify the drive layer. Cutting it would make canonical falsifier F3 unmeasurable."

No drive vocabulary exists in any row (**S** §4.3 P4, line 537; **C** §2 line 99). So every
`drive.cell` is `null`, every cell is `undetermined`, and C3 renders a `0/0/0/0` grid with
`undetermined = all` every period, forever, until a drive parser exists that neither document
specifies. The justification is also wrong: F3 is *"did different drives produce different
actions"*, and with zero determined cells it is exactly as unmeasurable as it would be with C3
deleted. §4.0's own admission rule — *"a surface is admitted only if it names (a) one recurring
decision"* — is not met by a decision whose every input is `null`.

Second defect: the synthesis contract carries
`"forks": [{"line":"vitality","if_agape_agency":"rest","if_eros_agency":"load"}]` (line 449) and
§6.4 rule 3 says C3 prints *"if agape: rest · if eros: load"*, but **nowhere in either document is
there a rule, table or file that maps (line, drive) → action**. `forks` is a contract field with a
promised renderer and no producer.

**Smallest fix.** Either (a) define C3 as the drive **instrument** with an explicit "no prescription
while `undetermined` > 0" face — which is honest and costs nothing — and delete "falsify F3" as its
justification; or (b) specify the (line × drive) → action table as a `ladder`-adjacent authored
file, since inventing it is stage science under L2. Also delete `forks` until (b) exists, or name
the file that produces it.

---

### 18 · `A5` is allowed in the parsed row's `axes[]`, where nothing reads it — and the schematics forbids it · **[misleads]**

> **T** §2.2 field rules (line 320): "`axes` | array<enum<A1..A5>>, **min 1** | multi-select
> **across** axes; … `A5` **may appear here** but is never read as a level (§3.8)"
>
> **S** §1.1 (lines 68-71): "**A5 is deliberately absent from `Axis`.** … A row that could carry
> `A5` would be a row claiming a level on the vertical … **A5 has no per-row representation at
> all** — see §5, refusal R1."

Consumers of `axes[]`: §3.7 loops `for axis in ("A1","A2","A3","A4")`; §3.8 reads axis medians;
lines are A1–A4 only. So an `A5` value in `axes[]` reaches **no consumer at all** — a written field
with no reader, which is the two-sources-of-truth shape in reverse. And it directly contradicts S,
which T's header table (lines 33-34) claims agrees with it.

**Smallest fix.** Narrow the enum to `enum<A1..A4>` in T §2.2 and add the sentence S already has:
*"A5 has no per-row representation; a parser that emits A5 is a contract violation, checked by
`doctor`."* The guarantee then matches S §5 R1 and C §1.

---

### 19 · Four tokens for "no evidence", no mapping table · **[misleads]**

| token | where | meaning |
|---|---|---|
| `unreadable` | **C** §3.1 rule 2; **S** C5; **T** §2.4 axis state; **T** §2.5 headline | axis/row cannot be read |
| `unread` | **T** §2.3 line state; §3.1; §6.2 | line has a ladder, no rows |
| `un-attested` | `Trajectory.Reading State`, `Lines.Reading State` (**S** §2.3) | stage proposed, no human |
| `low` | **T** §3.1 line 534 | "a fourth state" that the contract enum does not contain |

**T** §3.1 is titled *"The four states, kept apart"* and its whole argument is that collapsing two
absences is *"the single most damaging thing this system could do"* (§6.2). It then ships a contract
with three values (`measured|unread|uninstrumented`), a fourth row in the table (`low`, glossed as
*"i.e. `measured` with a low median"*), a different word at the axis level (`unreadable`), a fourth
word in Notion (`un-attested`), and a fifth in the centre envelope (`ok|attention|unreadable`).
`low` vs `measured-with-a-low-median` is precisely the collapse §3.1 warns about, and B3.1 asserts
"three distinct states" against a four-row table.

**Smallest fix.** One table in T §3.1 mapping every token to the contract value that carries it,
and deleting `low` as a state (it is a rendering of `measured` + median). Use `unreadable`
everywhere for "cannot be read" and `un-attested` only for the Notion property.

---

### 20 · Three different property counts, no two alike · **[nit]**

| source | count | what it counts |
|---|---|---|
| **C** §7.3 (line 316) | "**One changed, five added.** Counting them as six additions overstates the migration by one." | `Axis` changed; `Genre`, `Genre Scope`, `Practice Form`, `Lesson Domain`, `Drive` added |
| **S** §1.1 (line 53) | "**Six new properties.** Not one more is required by the canonical model." — and `Axis` is row #1 | treats the changed property as new; then §1.3 adds a seventh (`This Week`) |
| **T** B6.2 (line 1044) | "Write the **five** Logbook properties" | omits `Axis` entirely |

So the migration is variously five, six and seven properties, and only the canon's count is right.
S's §1.3 does argue a formula is not a choice — true for the capture budget, but §1.1's claim is
about *properties*, and `This Week` is one. T's omission of `Axis` means its B6.2 verification
(*"schema read-back shows all five with the canonical option sets"*) would pass while the
multi-select the canon calls ratified R2 does not exist.

**Smallest fix.** S §1.1 → *"One changed (`Axis`), five added, one formula (`This Week`)"*. T B6.2
→ *"six Logbook properties: `Axis` (multi-select, 4), `Genre`, `Genre Scope`, `Practice Form`,
`Lesson Domain`, `Drive"*, with the read-back asserting six.

---

### 21 · S quotes a script output the tree cannot produce, and both docs repeat a scope split the fixed script does not print · **[misleads]**

> **S** §6.2 (lines 607-614): "**What that script actually outputs** (run this session, Appendix
> A.2): `dream 16 · meditation 2 · practice 3 · relapse-log 14 · day-review 10 · reflection 30` …
> **The script must be re-run and §4.4 restated before V1 is built.**"
>
> **T** §7.7 (lines 1294-1295): "the rule assigns `scope=day` to **10** and `scope=episode` to
> **30** — the default absorbs 75%."
>
> **C** §4.5 (line 188): "the opening-phrase rule assigns `day` to 10 of 40 reviews and `episode`
> to 30 — **the default absorbs 75%.**"

Run today: the script prints `review 40 / dream 16 / relapse 14 / practice 5` and
`review scope: {'episode': 34, 'day': 6} — default(episode) absorbs 85% of 40 reviews`. The six-genre
output S quotes is the **pre-`767c1e8`** output; T §5 B0.1 (line 995) records that commit as landed
(*"DONE in `767c1e8`"*), and `git log` confirms it. So S's open blocker is already closed, its
quoted output is stale, and an agent following S §6.2 would "fix" a guard that is already fixed —
possibly back to six genres.

Separately: the guard's baseline (A6) was corrected for the genre counts, but the **scope split**
was not re-derived. C §4.5, T §7.7 and S all repeat 10/30 (75%); the script prints 6/34 (85%). The
canon is ground truth, but on a *measurement* the script is the measurement, and the canon's §4.5
numbers are the stale ones here.

**Smallest fix.** S §6.2 → mark closed, cite `767c1e8`, and replace the quoted output with the
current one. C §4.5's 10/30 → 6/34 (85%), or state that the split is from the pre-fix script and
tag it. (C is not mine to edit; record it as an amendment request.)

---

### 22 · Appendix A.3's "21% resolve" is not reproducible by the method it states · **[misleads]**

> **S** Appendix A.3 (lines 788-793): "Over the 377 `Mind` rows in
> `_kernel/streams/logbook_rows.json`, **matching the script's own markers** against `Key + Name`:
> `dream 46 · meditation 21 · relapse 12 · practice 2 · UNRESOLVED 296 → 21% resolved`"

Applying `scripts/check_genre_coverage.py`'s own `GENRES` regexes to `Key + Name` over the 377 Mind
rows: **`{relapse: 10, UNRESOLVED: 367}` → 3% resolved.** The script's markers are anchored
(`^\s*(dream|dream jounal|dream journal)\s*:`), and the keys look like
`log-20261024-dream-saw-a-dream-of-…`, which cannot match. A *loose substring* match on `Key`
gives `dream 46 · meditation 15 · practice 14 · relapse 8 · UNRESOLVED 294` — dream matches exactly,
the rest do not, and the total is 83/377 (22%), not 81 (21%).

So the numbers come from an unstated looser matcher, and even then not exactly. **The conclusion is
correct and in fact understated** — name-only parsing resolves 3% by the script's own rules, not
21% — but a reader who reproduces the appendix as written will get 3% and conclude the document is
wrong.

**Smallest fix.** Restate as: *"Applying the script's own markers to `Key + Name` resolves **10 of
377 (3%)**; a looser substring match on `Key` resolves 83 (22%), and neither is a parse plan."*
Then P1's case is stronger and reproducible.

---

### 23 · V4's "twelve rows" is 745 rows in the only row-level snapshot · **[misleads]**

> **S** V4 (lines 363-369): "**Twelve rows, one number.** Measured [snapshot:
> `2026-11-17-the-financial-subsystem.md` §2.2]: 11 expense rows carry **+27,259.00** and 1 income
> row carries **−1,700.00** … the all-time net understates the drain by exactly **25,559.00**."

The financial record is internally consistent (its §2.2 line 190: *"understates the drain by
25,559.00"*, and 27,259 − 1,700 = 25,559 ✓), and its income side reproduces **exactly** against
`logbook_rows.json`: 70 income rows positive = 256,005.37, one at −1,700, 71 total. The **expense**
side does not: the row-level snapshot has **all 744 expense rows positive, summing +437,129.53**
(733 negatives and 11 positives is the *later* vintage). So V4 as filtered would return **745 rows**
on the snapshot and 12 on the newer one, and the operator cannot tell from the view which state
they are in.

**Smallest fix.** Label V4 with its vintage the way §1.1 labels the property renames: *"12 rows per
the 2026-11-17 financial record; the 2026-11-12 row snapshot shows 744 positive expense rows, so
**the view's row count is itself the check that the repair landed**."* That also makes V4's decision
real.

---

### 24 · `body_words: 141` for a 209-word entry · **[nit]**

> **T** §2.1 (lines 264-266): "**Worked example (real, from the corpus).**
> `vault:2025-12-24-subjective-001` … **141 words**, `period: "2025-W52"`."

The entry exists at `knowledge-base/LifeOS/Self/Logbook/journals/2025-12.md:38`, id and date match,
the `lesson.quote` (line 305) is verbatim, and `2025-12-24` is ISO `2025-W52` ✓. Its body is
**209 words** (whitespace tokens). §2.1 rule 4 makes the field load-bearing: *"`body_words` is
stored so the parser's evidence budget (§3.4) is reproducible without re-tokenising."*

**Smallest fix.** 141 → 209, or state the tokenizer if it is not whitespace.

---

### 25 · "the 4,871-row Logbook" · **[nit]**

> **T** §1.2 C1 (line 145): "Only hand-copied rows exist; the **4,871-row Logbook** and the 86
> journal entries stay in two unreachable stores."

4,871 is the **sum of the 41 streams' row counts** in `streams_snapshot.json` (verified:
`sum(rows) = 4871`), not the Logbook. The Logbook is **7,984** rows — in `db_inventory.json`, in
`logbook_rows.json`, and in T's own B6.1 (line 1043: *"Logbook `a1769af1-…`, 7,984 rows"*). T
contains two different totals for the same database.

It also does not reconcile with S's 2,738: 7,984 − 2,738 = **5,246** classified rows, against 4,871
streamed rows in the only stream-level snapshot — a 375-row gap neither document mentions.

**Smallest fix.** *"the 7,984-row Logbook (4,871 rows across 41 streams)"*, and one line in S's
baseline table noting that 5,246 (from 2,738) and 4,871 (streamed) disagree by 375.

---

### 26 · The `Status` gate gates a transition with no actor · **[misleads]**

> **S** §1.2 (line 78): "The gate is `Status`, not Notion." C2 (line 83): "`Genre` **must be set**
> before `Status` may reach `Filed`."
>
> **S** V2 (line 330): the `Parse queue`'s decision is *"which row does the parser take next"*.

In `logbook_rows.json`, `Status` is `Captured` on **7,984 of 7,984** rows — no row has ever reached
`Filed`. `2026-11-17-command-centres.md:767` says the operator's action on an un-filed row is
*nothing*: *"filing is the pass's job"*. So the gate S builds (C2), the worklist S builds (V2) and
the invariant S writes (L2) all hang off a transition that **no component in either document
performs**. C1 ingests, C2 parses, and nothing writes `Status = Filed`. The stack's contract has
`"status": "enum<Captured|Filed|Void>?"` in `source_props` (line 237) marked advisory — so it does
not own the transition either.

**Smallest fix.** Name the actor. Either (a) `lifeos parse` writes `Status = Filed` when the parse
succeeds, and C2's row is not valid until then; or (b) the gate is dropped and C2 is enforced by
V3 + L2b alone. (a) is better and makes V2's queue drainable; add it to B2.1's verification
(*"every parsed row is `Filed`; the `Captured` count falls by the number parsed"*).

---

### 27 · `probe_order` is declared in the ladder and never read · **[nit]**

> **T** §3.2 (line 562): `"probe_order": [6, 7, 5, 8, 4],`

§3.4's algorithm never consults it: it probes `anchor`, then gallops by doubling or walks down by
one. `probe_order` duplicates `entry_rung` (line 561) and has no consumer — the two-sources-of-truth
shape at field level.

**Smallest fix.** Delete `probe_order`, or implement it as the probe order and delete `entry_rung`.

---

### 28 · "the five JSON contracts" is six · **[nit]**

**T** frontmatter (line 4), §1.2 C4 (line 148: *"the five schemas in §2"*) and B0.2 (line 996:
*"Write the five schemas"*) all say five. §1.3's `contract/` listing (lines 164-166) has six files,
and §2 defines 2.1–2.6 — six. **S**'s L-numbered checks are unaffected. Fix the three "five"s to
six; a build checklist with a count that does not match its own file list is how a schema gets
forgotten.

---

### 29 · "Two supersessions are recorded here" — three rows · **[nit]**

> **S** §1.6 (line 184): "Nothing is deleted (canonical R7). **Two supersessions** are recorded
> here; neither is executed."

The table (lines 186-190) has three rows: `Axis`→`Dimension` (a non-supersession, explicitly *"not
the same fact"*), `Lesson Domain`→the withdrawn `lesson` genre, and `Lines`→`Trajectory.Stage Line`.
S's own rule 3 (line 30) also says "Two supersessions are proposed in §1.6". Say three, or mark the
first row as a clarification rather than a supersession.

---

### 30 · The two relation filters use different grammar; at most one is right · **[flagged — not verifiable offline]**

> **S** V4 (line 358): `{"property":"Stream","relation":{"equals":"<Income page id>"}}`
> **S** V9 (line 444): `{"property":"Cycle","relation":{"is_empty":false}}`

Two different filter objects for the same property type. Notion's documented relation filter is the
empty/not-empty pair; a filter by *target page* is not expressible that way. If that is right,
V4's own maintenance seam (*"a view cannot filter on a relation's property, so this view names the
two streams instead"*) does not rescue it — naming the streams requires exactly the capability it
says a view lacks — and V4 is unbuildable as written, leaving `Money Class` rollups or a tool as
the only route. I could not test either form against the live API (`000`), so this is flagged, not
asserted.

**Smallest fix.** Verify both against `GET /v1/data_sources/<Logbook ds>` + a `POST /v1/views`
probe before Phase 6, and record the answer in S §3.1. If relation-by-target is not expressible,
replace V4 with `tools/verify_trajectory.py`'s existing output (which already computes the
wrong-signed set) and say so.

---

### 31 · "the 13-of-14 gap" and "never diagnose 13 lines" · **[nit]**

> **T** §4.6 (line 954): "**Why** | It is the mechanism that closes the **13-of-14** gap. … Without
> it the system can never diagnose **13 lines**, no matter how much is captured."

Everywhere else T uses **14 of 15** (§3.1 line 537, §4.5 line 944, §7.1 line 1210). 13-of-14 is the
pre-15 count. Fix to 14 of 15.

---

### 32 · `"ladder": {"rungs": 17}` in the reading example · **[nit]**

> **T** §2.3 (line 342): `"ladder": { "authored": true, "rungs": 17, "revision": "conation@2026-11-15" }`

§3.2 rule 1 says *"A rung with an empty `capacity` does not exist"* and B1.2 authors **one** rung,
so `rungs: 17` cannot describe any ladder that exists on day one. `ladder.coverage` (line 872)
reports "M with ≥1 authored rung", so the field should be the authored count. Rename to
`authored_rungs` and set the example to 1.

---

## Claims I could not verify

Listed separately. **I assert none of these either way.**

1. **The Notion API is unreachable** — I confirmed `000` / exit 7 twice, so every live-state claim
   in both documents is unverifiable *by construction*. Both say so; S Appendix C is explicit.
2. **The 2,738 unclassified rows.** Attributed by S (line 38) to *"the brief's live measurement,
   2026-11-16"*. No snapshot supports it. `logbook_rows.json` has `Subtype` empty on **6,988** of
   7,984 and `Stream` empty on **7,984** of 7,984 (the pre-backfill state S names). And
   7,984 − 2,738 = 5,246 does not equal the 4,871 streamed rows in `streams_snapshot.json`.
   The figure is plausible; it is not reproducible, and the two "unclassified" stories disagree.
3. **The 2026-11-16 brief's property list** — `Logbook.Axis`, `Synthesis.Direction`,
   `Synthesis.Type = "Weekly reading"`, `Streams.Money Class` / `Default Genre`. `2026-11-17-command-centres.md:158`
   describes it as *"newest (2026-11-16, measured live by another session)"*. It is not in the repo
   as a snapshot. Two of S's ten views (V7, and V4's `Money Class` seam) depend on it.
4. **"0 of 11 readings carry a `Direction`"**, **"11 filed readings, 0 judgements"**, **"5 axis
   Goals at `un-attested`"**, **"0 confirmations ever executed live"**. All sourced to
   `2026-11-17-command-centres.md`, which sources them to snapshots I do not have in row-level form
   (`rows_cache.json` has 365 Synthesis rows typed Note/Reference/Insight and no `Direction`).
5. **"`Due` set on 0 of 1,071"** and **"223 Active rows with no period"** — the row-level snapshot
   gives **395** and **215**. Which vintage is live is unknown; the direction of the error is not.
6. **"0 of 70 Cadence rows have `Review Done` ticked"** — substance holds (0 of 79 ticked in
   `rows_cache.json`), the denominator does not (79, not 70).
7. **The KosmOS import behaviour (B1.1)** — "reports 0 of 15 canonical lines with a ladder" is a
   prediction about code that does not exist yet. Unrunnable.
8. **"jev 429s after ~5 calls"** — `stage-diagnostics/src/lens_decide.py:5` says it; not measurable
   offline. The citation is `lens_decide.py:8`, which is about the questions object; the sentence
   is at line 5.
9. **The 2026-11-12 snapshot's `Trajectory.Next Rung` / `Reading State` / `Current Stage` /
   `Axis`** — present in `_kernel/lifeos_schema.md`, absent from `schemas_live.json`,
   `db_inventory.json` and `rows_cache.json`. S's "`Lines.Reading State` … same 4 values as
   `Trajectory.Reading State`, deliberately" is verified against the *oldest* vintage only.
10. **Whether `Meditation` rows are `Type = Mind` or `Type = Spirit`** — the workspace contradicts
    itself (see finding 6). S Appendix C admits the adjacent question (*"whether `Meditation` rows
    are `practice` states or intentions … has never been measured from Notion"*).
11. **The Notion filter grammar question** (finding 30) — needs a live `POST /v1/views`.
12. **Whether the vault monthly files** (`activities/`, `sleep/`, `transactions/`, …) yield rows in
    the captured-row shape — the directories exist; their contents were not parsed. B0.3's
    verification (86 rows) is consistent with journals only.

---

## What the docs get right

A review that only lists faults is not a review, and these two documents are better than their
defects suggest. Specifically:

**The measured baseline in S §1.1 is accurate, which is rare.** Every count I could check is
correct: Logbook **7,984** rows ✓; the full `Type` distribution **Activity 5,796 · Money 997 ·
Interaction 399 · Mind 377 · Diet 290 · System 122 · Work 2 · Body 1** ✓ (sums to 7,984);
**942** Logbook views and **10 / 6 / 5 / 5 / 3** for Trajectory / Atlas / Synthesis / Profile /
Cadence ✓; **41** streams with `Meditation` 248 · `Sleep` 610 · `Reels` 611 · `Expense` 744 ·
`Transfer` 181 · `Income` 71 · `Runway snapshot` 1 ✓; money rows **997** = the `Money` type count
exactly ✓; the `Quick capture` form id `40fc18ce-…-81f9-8c2d` ✓; `Last 7 days` ×2, `Today`,
`Due this week`, `Review due` ×2 ✓. S labels each one `[snapshot]` or `[derived]` and names the
file. That discipline is what makes this review possible.

**The corpus claims are right, including the awkward one.** 48 lines / 816 cells / 17 stages / 5
axes ✓; **1 of 15** canonical lines present by slug (`meaning`), and it *is* a false friend
(`kind: culture`, `quadrant: LL`) ✓; **2 non-empty cells of 17** for that line ✓; **14 of 15** with
no cells ✓. T §7.1's decision to keep the corpus's rung ladder and refuse its line boundaries is
the correct reading of C §5, and its §9.1 argument for keeping C9 publish — *"the 'act' in capture
→ parse → store → synthesise → read → act has no path back into the work graph"* — is the best
paragraph in either document.

**The genre guard is genuinely fixed and I ran it.** `python3 scripts/check_genre_coverage.py`
prints `review 40 · dream 16 · relapse 14 · practice 5` and `PASS A6 counts match the canonical
baseline`, with the F7 note attached. T §7.6's post-mortem of the *vacuous pass* — *"a check that
passes while measuring the wrong thing is worse than no check"* — is exactly the right lesson, and
S's independent derivation of the same collapse (§6.2, "44 + 16 + 15 = 75 with no `practice` at
all") is a clean piece of reasoning.

**The refusals are real refusals.** S §5 R1–R14 each names what would be built instead and why the
canon does not need it: R2 (no `Stage` on a row), R3 (no `Quadrant`), R4 (no per-row line picker),
R7 (do not re-add the cut lines), R9 (no mapping table to the corpus's 48), R12 (no 16-cell drive
object). T §4.8's five cut centres and §8's ten exclusions are the same discipline. Most design
documents of this size add things; these subtract, and say why.

**The failure taxonomy is the strongest writing here.** T §6's five failure modes each have a
*defined behaviour* rather than an exception, and three of them are correct and well-argued:
§6.2's three cases with three actions (`uninstrumented` / `unread` / `measured-low`); §6.5's
refusal to interpolate across a silent week (*"reading the silence as *low* fabricates a decline.
Interpolating across the gap fabricates a trend"*); §6.1's "`genre_inferred` share > 0.5 ⇒
`provisional`, confirmable only with `--force`". §6.5 rule 3's `capture_gap` — *"three weeks of
silence is a *capture* problem, not a diagnostic finding, and treating it as a finding would be
diagnosing an absence of data as a fact about a life"* — is the sharpest sentence in either
document.

**The stage-diagnostics diagnosis is correct and verified.** `lens.py:73`
`REQUIRE_HELD_BELOW = True`, the `:207` candidate-rung comment, and the 0.66/0.34 thresholds all
check out; T §3.4's reason for a bounded search (255 judge calls per period against a ~5-call rate
limit) is sound; and T §2.3 rule 2's correction of `lens.py:238-241` — that the existing code takes
min/median/max over *different lines'* candidate rungs, so all three collapse — is a real bug, well
found.

**The A5-as-class discipline is right, and enforced structurally.** T §2.4's *"The `a5` object has
no `stage`, `floor`, `median`, `ceiling` or `rung` key, and `doctor` fails if one appears"* is the
correct mechanism for C §1's *"A5 is read as a slope, never as a level"*, and
`slopes: null ≠ 0.0` (line 460) is exactly the right distinction. S §1.1's refusal to put A5 in
`Axis` and §5 R1's refusal to give it a view are the same discipline from the Notion side.

**S §1.6's warning about `Dimension` is correct and worth keeping.** *"`Dimension` answers *where a
row was filed*, `Axis` answers *which reading it enters*. Retiring either breaks the other's
derivation. Do not 'fix' this."* And §7's identification of the riskiest assumption is honest and
correctly self-critical: it names its own preferred alternative (formula + `Axis Also`) and asks for
ratification rather than applying it.

**T §9.2 is the most honest paragraph in either document.** *"A misassignment moves a stage, which
moves an axis, which moves A5 — and nothing in the record shows where it entered."* That is the
right thing to be afraid of, correctly identified as the weakest contract, with the remedy (a few
hundred hand-labelled rows) named and deliberately not faked.

**And the citations mostly hold.** `tools/verify_trajectory.py:347` really does call
`lifeos_rules.sign_ok` per money class — S is right and `2026-11-17-the-financial-subsystem.md`'s
"I7 is NEW" is the stale claim, not S's. `tools/fix_views.py:1-14` is verbatim.
`tools/notion_client.py:28` is `API_VERSION = "2025-09-03"`. `fix_views.py:66-77` `prop_ids` does
index both id forms. `stage_library_dbs.json` gives `08a4c77d-…` for `line`. `Profile.Type` does
include `Trait` and does say *"Trait absorbs Capacity and Asset"*. The Yin/Yang quote is verbatim,
the id and date are right, `2025-W52` is right. `767c1e8` exists with the message T claims.

---

## If I could change one thing first

**Finding 1** — the stack's universal required genre. It is one sentence in §2.1, it invalidates
95.3% of the log against the canon's own budget rule, it is a flat doc-vs-doc contradiction on the
one rule both documents call load-bearing, and it is discovered last (B6.1, Phase 6) if it is
discovered at all.

Then **finding 2** (`stage: 0`), because it is the only defect that produces a *confidently wrong
number about a person* — which is the exact harm both documents were written to prevent, and which
the existing `lens.py` comment records as already fixed once.