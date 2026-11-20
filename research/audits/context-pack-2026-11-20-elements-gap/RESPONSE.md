Subject confirmed: **Life-OS** (`notion-lifeos` eight databases, `goal-pipeline` genome store, and `stage-diagnostics` 15-line × 17-rung model).

---

## 1. The Six Rulings (A-1 … A-6)

### A-1 — What *is* an element? A type, an instance, or a typed record?

* **Recommendation:** **A typed record** — specifically, a *persistent, stage-bearing instance* tagged with an `element-kind` and anchored to a developmental line (or lines).
* **Reasoning:**
  * `# SECTION C-LAW` L3 separates two layers: the *general* structural/epistemological lens (the 15 lines × 17 rungs in `stage-diagnostics`, `[CERT]` in `# SECTION D-EVIDENCE` E3) and the *specific* elements *"within those dimensions that have to go through their stages of complexity, order, coherence, and harmonization."* A pure **type** (e.g., "System" or "Capacity") belongs to the general ontology and does not itself move through rungs.
  * Conversely, a bare **instance** without an explicit `element-kind` cannot satisfy `# SECTION B-ASK`'s test (*"with enough precision that two agents would extract the same list"*), because the operator's instances span distinct ontological kinds (*ties*, *ventures*, *skills/capacities*, *systems*, *lanes*, `# SECTION A-DELTA` D5, `# SECTION E-ANALYSIS`).
  * `# SECTION C-LAW` L4 frames elements as compounding assets/entities across dimensions, which requires record-level identity, line binding, and stage state.
* **Reasoning gap & settling measurement:**
  * The pack does **not** contain the per-line extraction taxonomy from `LifeOS/stage-science/` or `docs/design/2026-11-18-the-canonical-lifeos-model.md` (`# SECTION C-LAW` L1, `# SECTION D-EVIDENCE` E3), nor does it establish whether an element maps **1:1** or **M:N** to the 15 lines (14 of 15 lines have zero corpus cells, `[LIVE]` `# SECTION A-DELTA` D8). The specific list of element-kinds in `# SECTION E-ANALYSIS` rests on `[UNCONFIRMED]` assumptions.
  * **One measurement that would settle it:** Have two agents independently extract elements from the canonical 255-cell registry for three contrasting lines (e.g., `earning`, `rest`, `bond`) and measure inter-extractor agreement on (a) `element-kind` labels and (b) the fraction of elements belonging to >1 line.
* **Confidence:** **Medium** — high that "typed record" beats pure "type" or untyped "instance"; medium overall until the taxonomy and line cardinality are empirically tested against the 14 unexercised lines.

---

### A-2 — Which database holds an element, by element-kind?

* **Recommendation:** **Route only schema-matched kinds to their natural databases inside the eight, and rule all unmatched kinds (`human capacities`, `systems`, `lanes`, internal-line elements) as NOT IN EVIDENCE / UNRESOLVED pending A-4 and A-5:**
  * External ties, orgs, communities, places → **`Atlas`** (`Type: Person | Organization | Community | Place`, 78 rows `[LIVE]`, `# SECTION D-EVIDENCE` E1).
  * Ventures and domains → **`Areas`** (`Type: Domain | Venture`, 13 rows `[LIVE]`, `# SECTION D-EVIDENCE` E1).
  * Commitments and deliverables → **`Trajectory`** (`Type: Goal | Project | Campaign | Task | Content`, 1,076 rows `[LIVE]`, `# SECTION D-EVIDENCE` E1).
  * Identity statements, values, principles → **`Profile`** (`Type: Trait | Value | Principle | Purpose | Identity | Vision | Pattern`, 22 rows `[LIVE]`, `# SECTION D-EVIDENCE` E1 — **not** stage-bearing; see reasoning).
  * **Do not** classify `Logbook` (`7,984` rows `[LIVE]`) events as staged "elements" (contrary to `# SECTION E-ANALYSIS` Candidate 2's inclusion of `event → Logbook`).
* **Reasoning:**
  * `# SECTION C-LAW` L1 and L6 close the database set at eight (`Lines of Development` is deferred per L2).
  * `# SECTION D-EVIDENCE` E1 shows strict existing property boundaries: `Atlas` holds external entities, `Areas` holds domains/ventures, and `Trajectory` holds operational work.
  * Putting `Logbook` events into the element class confuses *evidence/telemetry* (`Date`, `Value`, `Unit`) with persistent *compounding elements* (`# SECTION C-LAW` L3, L4). Similarly, `# SECTION D-EVIDENCE` E1 explicitly notes `Profile` has *"no number, no stage, no rung, no measure. A Profile row is a statement about the operator, not a thing with a level."*
  * Meanwhile, the pack provides **no database slot** in any of the eight for human capacities (`# SECTION B-ASK` G1), systems or lanes (`# SECTION B-ASK` G3), or persistent internal-line elements for `vitality`, `form`, `rest`, `emotion`, `cognition`, or `attention` (`# SECTION D-EVIDENCE` E3). Assigning them by guess violates `# SECTION C-LAW` L8.
* **Reasoning gap & settling measurement:**
  * `[UNCONFIRMED]` gaps: (1) what the **99 typeless `Trajectory` rows** (`Status=Dropped`, `[LIVE]` `# SECTION A-DELTA` D4) represent; (2) whether `genome.initiative.lifeos_key` (`IN-001..004`) resolves to existing `Trajectory` rows (`[UNCONFIRMED]`, `# SECTION D-EVIDENCE` E2); and (3) what fraction of real elements across all 15 lines actually fit `Atlas / Areas / Trajectory / Profile` vs fall outside all eight schemas.
  * **One measurement that would settle it:** Extract a full candidate element inventory for 3 diverse lines (`earning`, `vitality`, `cognition`), plus classify a sample of the 99 typeless `Trajectory` rows, and measure the **% of elements with zero valid `Type` match across the eight DBs**.
* **Confidence:** **Low** overall across the 15 lines (Medium-High for external ties/ventures/commitments; Low for internal/capacity/system kinds because no schema slot is in evidence).

---

### A-3 — Which property carries an element's stage — `Trajectory.Current Stage`, or something else?

* **Recommendation:** **Something else — `stage-diagnostics` (`lens`) as the authoritative stage store, with `Trajectory`'s four stage fields (`Stage Line`, `Current Stage`, `Next Rung`, `Reading State`) reserved *only* for `Trajectory` commitments/charters unless either (a) the same four read-only projection fields are added to the other element-bearing DBs (Candidate 2 under C-LAW L6) or (b) C-LAW L6 is amended for a ninth `Elements` DB (Candidate 3).**
  * *Answering `# SECTION B-ASK` item 5:* `Trajectory`'s stage fields exist as the landing slot for `stage-diagnostics` (`lens`) to attest the developmental rung of chartered operational work (`Reading State: un-attested | proposed | confirmed | stale`, `# SECTION D-EVIDENCE` E1, E2).
* **Reasoning:**
  * `[LIVE]` `# SECTION A-DELTA` D3 proves `Trajectory` is the **only** database among the eight with stage properties, and all four are `null` on **1,076 of 1,076 rows**.
  * `# SECTION E-ANALYSIS` establishes why `Trajectory.Current Stage` cannot carry stage for *all* elements (Candidate 1): `Trajectory` has goal-lifecycle statuses (`Inbox..Dropped`, with 415 `Dropped` tasks already, `[LIVE]` `# SECTION A-DELTA` D4). A human capacity, a tie in `Atlas`, or a venture in `Areas` does not become `Done` or `Dropped`; forcing them into `Trajectory` causes severe fragmentation and write contention.
  * `# SECTION D-EVIDENCE` E3 (`[CERT]`) and `# SECTION C-LAW` L1 establish that stage authority already lives in `stage-diagnostics` (`lens_model.py`) + markdown, not Notion. If `stage-diagnostics` is the **single writer**, projecting the 4 stage fields into natural DBs (Candidate 2) prevents multi-writer drift, **whereas** keeping one Notion stage column requires an `Elements` DB (Candidate 3), which requires overriding `# SECTION C-LAW` L6.
* **Reasoning gap & settling measurement:**
  * The pack does not state whether cross-line standing queries must execute **natively inside Notion views** (which Candidate 2 cannot do in one table, `# SECTION E-ANALYSIS`) or inside **`stage-diagnostics` / `genome`** (which makes Notion fields read-only projections). Nor does it verify how many element-bearing DBs would remain once A-2/A-4/A-5 are settled.
  * **One measurement that would settle it:** Check the `lens` codebase's Notion sync specification (read vs write contract) and have the operator rule on one binary constraint: *must the 15-line standing rollup live in a single Notion database view, or in `stage-diagnostics` CLI/reports?*
* **Confidence:** **Medium** — high that `Trajectory.Current Stage` alone cannot hold non-Trajectory elements; medium on Candidate 2 (multi-DB projection) vs Candidate 3 (single `Elements` DB) because it depends on an unstated UI/boundary preference.

---

### A-4 — Do human capacities belong in `Skills` (overloaded), in `Atlas` (wrong shape), or in a ninth database?

* **Recommendation:** **Structurally, a ninth database (`Elements` or `Capacities`), subject to an explicit operator waiver of `# SECTION C-LAW` L6** — because none of the eight existing databases can hold human capacities without breaking their schema or ontology. **If `# SECTION C-LAW` L6 is treated as an absolute veto against even model-native databases**, the least-breaking fallback is **partitioning `Skills` with a new `Type = Capacity` gated on `Owner = Me` plus added stage fields** (never `Atlas`).
* **Reasoning:**
  * **Why `Atlas` is ruled out:** `# SECTION D-EVIDENCE` E1 (`[LIVE]`) proves `Atlas.Type` is `[Person, Organization, Community, Place]` with `City`, `Timezone`, `Touch Every`, `Reconnect By` — structurally incompatible with capabilities.
  * **Why the other six cannot hold capacities (`# SECTION D-EVIDENCE` E1):** `Profile` holds un-leveled identity statements (`Trait, Principle, Purpose...`); `Areas` holds coarse `Domain/Venture` containers (13 rows); `Trajectory` holds finite-lifecycle `Goal/Project/Campaign/Task/Content` items; `Synthesis` holds notes/insights; `Logbook` holds timestamped events; `Cadence` holds time periods.
  * **Why overloading `Skills` breaks (`# SECTION B-ASK` G1 & item 4; `# SECTION A-DELTA` D5 `[LIVE]`):** Every row in `Skills` names **agent automation** (`Run the weekly review`, `Notion API traps`, `The Life-OS health check`). Its schema reflects an automation registry: `Type` = `[Collection, Skill, Reference, Script, Template, Eval]`, `Trigger` = `[Queue, Schedule, Event, Request]`, `Path`, and `Operates On` (Notion database names). Overloading `Skills` with human capacities (1) pollutes agent skill discovery/eval tooling unless every consumer filters on `Type`/`Owner`, (2) leaves `Trigger`, `Path`, and `Operates On` nonsensical on capacity rows, and (3) still fails to record standing because `Skills` has **no stage properties** (`# SECTION A-DELTA` D3).
  * As `# SECTION E-ANALYSIS` notes, the 2026-11-20 boundary ruling (`# SECTION C-LAW` L1/L6) was drawn to quarantine 147 pre-existing content/prototype databases; creating one model-native database is a distinct architectural choice that only the operator can authorize.
* **Reasoning gap & settling measurement:**
  * The pack reports `Skills.Type` (`# SECTION A-DELTA` D5) but **never reports `Skills.Owner` (`[Me, Agent]`) across the existing rows**, nor whether existing agent workflows filter `Skills` by `Type`. It also has an internal count discrepancy (`23` rows in D1 vs `22` summed in D5 vs `15` Skill names listed in E1 — see L5 audit below).
  * **One measurement that would settle it:** Query `Skills.Owner` and `Skills.Status` across all rows in `932367b0` and audit the agent loader scripts (`The Life-OS client` / skill triggers) to test whether unfiltered `Skills` queries exist, plus count how many human capacities the operator expects for 2 lines.
* **Confidence:** **Medium** — high that `Atlas` fails and unpartitioned `Skills` breaks automation; medium between 9th DB vs `Skills(Type=Capacity)` pending operator ruling on C-LAW L6.

---

### A-5 — What are "systems" and "lanes", and where do they live?

* **Recommendation:** **Not in evidence (`[UNCONFIRMED]`) — do not place them in any database until defined and measured.**
  * **Lens L3 finding (what the eight cannot express at all):** Based on the operator's description (`# SECTION B-ASK`, `# SECTION C-LAW` L4), **no property in any of the eight databases can express a persistent compounding operational "system" or a revenue/execution "lane."**
* **Reasoning:**
  * `# SECTION E-ANALYSIS` explicitly marks *"whether the operator's 'systems' and 'lanes' are Trajectory Projects under another name, or something the model has no slot for"* as **`[UNCONFIRMED]` — not asked**. Assigning them to `Trajectory.Project` or `Areas.Venture` without evidence would violate `# SECTION C-LAW` L8.
  * `[L3]` Inspecting every property across all eight databases (`# SECTION D-EVIDENCE` E1 `[LIVE]`):
    * `Trajectory.Type` is restricted to `[Goal, Project, Campaign, Task, Content]` and `Trajectory.Status` to `[Inbox, Backlog, Active, Paused, Done, Dropped]` — finite deliverables, not compounding engines (`# SECTION C-LAW` L4).
    * `Areas.Type` is restricted to `[Domain, Venture]` (13 rows total, e.g., `AI Consulting`).
    * `Logbook.Type` contains `System`, **but** `# SECTION D-EVIDENCE` E1 explicitly distinguishes it as an event log type, not a persistent system entity.
    * `Streams` (`8c87cf6a`, 41 rows `[LIVE]`) is load-bearing for `Areas.Streams`, `Logbook.Stream`, and `Trajectory.Measures` (`# SECTION A-DELTA` D2, `# SECTION D-EVIDENCE` E1), yet sits outside the eight and its schema/rows are absent from the pack.
* **Reasoning gap & settling measurement:**
  * Everything about their definition and cardinality is `[UNCONFIRMED]`: whether "lanes" correspond to existing `Streams` (41 rows) or `Areas` (`Venture` sub-lines), and whether "systems" correspond to Active `Trajectory` `Project`/`Campaign` rows (29 Active rows `[LIVE]`, `# SECTION A-DELTA` D4) or wholly unrepresented compounding assets.
  * **One measurement that would settle it:** Have the operator name 5 concrete `earning` "systems" and 5 "lanes", and match those 10 names against `Areas` (13 rows), `Streams` (`8c87cf6a`, 41 rows), and Active `Trajectory` `Project`/`Campaign` rows (29 rows) to measure `% already represented vs % net-new`.
* **Confidence:** **Low** on where they should live (`[UNCONFIRMED]`); **High** on the negative L3 finding that no current property in the eight expresses them.

---

### A-6 — What is the minimum change that makes standing readable, given `Current Stage` is null on 1,076 of 1,076?

* **Recommendation `[L4]`:** **Zero schema changes and zero new databases: populate `Stage Line`, `Current Stage`, `Next Rung`, and `Reading State` on the `24` Active `Goal` rows in `Trajectory` (starting with the `4` `chartered` genome initiatives `IN-001..004` and `Areas.Charter` targets), leaving the other `997` non-Active rows and `55` Active `Project/Campaign/Task/Content` rows untouched.**
* **Reasoning:**
  * `[LIVE]` `# SECTION A-DELTA` D3 confirms the four stage fields **already exist** on `Trajectory` — no schema migration or new database is needed.
  * `[LIVE]` `# SECTION A-DELTA` D4 proves only **79 of 1,076 rows are `Active`**, and only **24 are `Active` `Goal`s** (`997` rows are `Dropped`, `Backlog`, `Done`, `Inbox`, or `Paused`). Reading standing does not require backfilling 415 `Dropped` tasks.
  * `# SECTION D-EVIDENCE` E2 shows `genome.initiative.lifeos_key` (`IN-001..004` `chartered`, `# SECTION A-DELTA` D7) is the only pre-existing key-join intended to link strategy to `Trajectory`, and `Areas.Charter` points to `Trajectory` (`# SECTION D-EVIDENCE` E1).
  * **Price of this smallest change (`[L4]`):** Cost is minimal and purely data-level (≤24 row updates, zero structural undo cost). **What it buys vs what it misses:** it makes **goal/venture-charter standing** readable immediately, but because **14 of 15 lines have zero corpus cells** (`[LIVE]` `# SECTION A-DELTA` D8) and **no `Stream` is mapped to a line** (`# SECTION D-EVIDENCE` E2), initial `Reading State` will be human-`proposed` rather than evidence-`confirmed`, and lines without an Active Goal in `Trajectory` will remain dark.
* **Reasoning gap & settling measurement:**
  * `[UNCONFIRMED]` whether `IN-001..004` `lifeos_key` values resolve to real `Trajectory` rows (`# SECTION D-EVIDENCE` E2), how many of the 15 lines are covered by the 24 Active `Goal` rows + 13 `Areas.Charter` links, and **which 1 line** of the 15 currently has non-zero corpus cells (`# SECTION A-DELTA` D8).
  * **One measurement that would settle it:** Verify `Trajectory.Key` lookup for `IN-001..004`, inspect the `Area`/`Axis` distribution of the 24 Active `Goal` rows, and identify the 1 populated line in `stage-diagnostics` — giving exact line-coverage `X / 15` achievable with zero schema changes.
* **Confidence:** **High** that populating Active `Goal` rows on existing `Trajectory` fields is the *minimum* change; **Medium** on how many of the 15 lines that subset covers.

---

### Request's Own Test (Lens L2): Candidate Architecture Defect Trades

| Candidate (`# SECTION E-ANALYSIS`) | Defect Class **Reduced** | Defect Class **Added** |
|---|---|---|
| **1 · Elements are `Trajectory` rows** | **Integration gap & Redundancy:** one stage schema (`Trajectory`), one target DB for `lens`, zero cross-DB stage sync. | **Bottleneck & Fragmentation:** every element write contends on the 1,076-row work DB; capacities, ties, and systems are forced into `Goal..Content` + `Inbox..Dropped` semantics. |
| **2 · Typed rows in natural DBs** | **Fragmentation & Bottleneck:** ties stay in `Atlas`, ventures in `Areas`, commitments in `Trajectory`; writes spread naturally. | **Redundancy & Integration gap:** duplicates the 4 stage fields across ≤5 DBs; `lens` and dashboards must aggregate 5+ schemas; `Skills`/`systems`/`lanes` remain homeless. |
| **3 · Ninth DB (`Elements`)** | **Bottleneck, Redundancy & Fragmentation (for elements):** isolates work queue from element standing; one stage schema across all 15 lines; gives capacities/systems a home. | **Integration gap (& violates C-LAW L6):** `Elements.Lives In` creates a synchronization seam with `Atlas`/`Areas`/`Trajectory`/`Profile`; requires waiving the 8-DB boundary rule. |

**Which trade is cheapest, and why?**
* **Architecturally, Candidate 3's integration-gap trade is cheapest overall — *if* the operator grants an explicit C-LAW L6 waiver** for a model-native DB. Syncing foreign keys between one `Elements` registry and `Atlas/Areas/Trajectory` in `stage-diagnostics` is a standard single-seam engineering problem, and it cleanly resolves G1 (`Skills`), G2 (stage anywhere), and G3 (`systems`/`lanes`) without distorting `Trajectory` or duplicating schemas across 5 tables.
* **Inside a strict, non-waivable 8-DB boundary (C-LAW L6), Candidate 2 *with `stage-diagnostics` as sole stage writer* is cheaper than Candidate 1:** single-writer projection neutralizes Candidate 2's multi-writer redundancy risk, whereas Candidate 1's ontological corruption of `Trajectory` (`Done/Dropped` status on non-goals) permanently degrades the operational work DB.

---

## 2. Ranking by Cost-of-Being-Wrong × Difficulty-of-Undo (Lens L1)

| Rank | Ruling | Cost of Being Wrong | Difficulty of Undo (Structural vs Conventional) |
|---|---|---|---|
| **1** | **A-2** (Which DB holds each element-kind) | **High** — corrupts relation graphs, `lifeos_key` joins, and DB semantics across the core. | **High — Structural:** persisted rows across multiple DBs + `# SECTION C-LAW` L7 ("nothing is deleted, only superseded/archived") leaves permanent migration residue. |
| **2** | **A-4** (Where human capacities live) | **High** — either breaks `Skills` agent automation or breaches C-LAW L6 with a 9th DB. | **High — Structural:** creating/archiving a 9th DB under L7 or altering `Skills` schema and disentangling mixed human/agent rows. |
| **3** | **A-3** (Which property carries stage) | **High** — decides single-table vs 5-table stage schema and `lens` write targets. | **High — Structural:** adding/deprecating 4 stage fields across up to 5 Notion DB schemas and migrating persisted stage readings. |
| **4** | **A-1** (What an element is) | **High** — wrong extraction granularity invalidates downstream lists. | **Medium — Conventional now, Structural later:** model/prompt rules in `docs/design/` and `stage-diagnostics` are easily edited *until* rows are persisted to Notion. |
| **5** | **A-5** (What systems/lanes are & where they live) | **Medium-High** — misclassifies compounding engines as tasks/containers. | **Medium — Conventional now:** currently `[UNCONFIRMED]` with zero rows written; becomes structural only if properties/rows are created prematurely. |
| **6** | **A-6** (Minimum change to make standing readable) | **Low** — at worst leaves non-goal lines unpopulated. | **Low — Conventional / Data-only:** zero schema changes; clearing or updating ≤24 `Active Goal` rows is trivially reversible. |

**The Top Three That Matter Most:** **A-2, A-4, and A-3.** All three lock in **structural** Notion state (database boundaries, cross-DB schemas, and persisted rows governed by C-LAW L7's no-delete rule). Getting A-1 or A-5 wrong before writing to Notion is a cheap document fix; getting A-2, A-4, or A-3 wrong creates multi-database schema/row debt.

---

## 3. Lens L7 (Absent-Reader Test) & Audit Findings (L5 · L6 · Missing 7th Ruling)

* **Lens L7 — Written / populated, never read by any of the three systems:**
  * From `# SECTION F-LENSES`'s candidate list, **`Atlas.Strategic Value`** (`[Core, Supporting, Peripheral]`, `# SECTION D-EVIDENCE` E1) and **`Synthesis.Direction`** (`[invest, maintain, drain, unclear]`, E1) have **no reader** across `notion-lifeos` formulas/rollups, `goal-pipeline` (`# SECTION A-DELTA` D7), or `stage-diagnostics` (`# SECTION D-EVIDENCE` E2 reads/writes only `Trajectory` and `Logbook`). *(Honest L8 caveat: E1 confirms these properties exist in Notion schemas, but the pack does not report their row fill rates; by contrast, `Trajectory.Reading State` is proven **unwritten** (`D3`).)*
  * What the pack **does** prove is populated yet unread/unmapped: **`Streams` (`8c87cf6a`, 41 rows `[LIVE]`)** via `Logbook.Stream` / `Areas.Streams` (`# SECTION A-DELTA` D2, `# SECTION D-EVIDENCE` E2: *"no stream is mapped to a line"*), and **`Axes` (`487313f6`, 5 rows `[LIVE]`)** via `Trajectory.Axis` (`E2`: disconnected from `genome`'s 8 axes in `D7`).
* **Lens L5 — Pack Audit (figures re-derived from the pack alone):**
  * **Verified:** `Trajectory` `(Type, Status)` table in `# SECTION A-DELTA` D4 sums exactly to **1,076** (`79 Active`, `415 Dropped` = `38.6%`). Profile (`13`), Synthesis (`16`), Trajectory (`38`), Logbook (`18`), Cadence (`10`), and Areas (`13`) property counts match between D3 and E1.
  * **Discrepancy 1 (`Skills` row count):** `# SECTION A-DELTA` D1 and D5 state **`23` rows** (*"all 23 rows, with their Type"*), but D5's table sums to `11 + 3 + 2 + 6 =` **`22`** (1 row missing — likely `Collection` or `Template`). Moreover, `# SECTION D-EVIDENCE` E1 labels `11 Skill` and then lists **15** example titles (`15 + 3 + 2 + 6 = 26`).
  * **Discrepancy 2 (`Atlas` & `Skills` property counts):** D3 claims `Atlas 22`, E1 heading claims `23 props`, and E1 lists **22** properties (`ID` omitted). D3 and E1 heading claim `Skills 18`, while E1 lists **17** properties (`Access` omitted).
  * **Discrepancy 3 (`Stage Cells` lower bound & D2 count):** `Stage Cells (3db0a707)` is reported as **`100+`** (`# SECTION A-DELTA` D2) — a single-page (`page_size: 100`) lower bound, not an exhausted count. Also, D2's header claims *"Twenty-eight near-miss databases, named"*, while the table names **20** (counting the 4 quadrant DBs) plus `130+ content DBs` (`8 + 20 + 130+ = 158+ > 155` in D1).
* **Lens L6 — What the model structurally does not see:**
  * Even with elements mapped to 15 independent lines, the model has **no representation of cross-line dependencies, bottlenecks, or resource contention** (e.g., an `earning` system stalling because `rest` or `attention` is depleted, or one capacity serving three lines). `stage-diagnostics` models 15 isolated ladders (`# SECTION D-EVIDENCE` E3), and `genome` vectors are all `standing=unknown` (`# SECTION A-DELTA` D7).
* **Missing 7th Ruling (`A-7`) — Source-of-Truth & Join-Key Authority:**
  * The sheet asks *where* elements and stages live (`A-2..A-4`), but never rules on **who owns writes (`stage-diagnostics` vs Notion human edits under `Trajectory.Writer`)** or **how the out-of-scope load-bearing joins (`Axes` 5 rows vs `genome`'s 8 axes; `Streams` 41 rows unmapped to 15 lines, `# SECTION D-EVIDENCE` E2) are bridged**. Without A-7, any chosen Notion stage layout will immediately suffer dual-writer conflicts and dead `Logbook` telemetry joins.

---

## 4. What I Would Do First If This Were My System

**I would execute A-6's measurement and pilot — *not* A-2 (ranked #1).** Specifically, before changing any Notion schema or committing to an element-routing rule: (1) verify whether `IN-001..004` `lifeos_key`s resolve in `Trajectory` and populate `Stage Line` / `Current Stage` on the **24 Active `Goal` rows** (`[LIVE]` `# SECTION A-DELTA` D4), and (2) sit down with the `earning` line alone to extract concrete examples of its **systems, lanes, and capacities** (`A-5` + `A-4`) and check them against `Areas` (13 rows), `Streams` (41 rows), and Active `Trajectory` Projects (20 rows).

**Why this over A-2 (ranked #1):** A-2 has the highest structural undo cost in the system (`# SECTION C-LAW` L7), yet right now its key inputs are `[UNCONFIRMED]` (`"systems and lanes"` undefined, 14 of 15 lines at zero corpus cells, `lifeos_key` joins unverified, `Skills.Owner` unchecked). Doing A-6 + a single-line `earning` empirical pass first costs zero structural debt and produces the exact data needed so that when you finally rule on A-2, A-4, and A-3, you are locking in verified structure rather than guessing.