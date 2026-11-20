# CONTEXT PACK — context-pack-2026-11-20-drives

## READING CONTRACT

One message, one file: every input this round needs is below. Do not open repository files to re-read
what is already quoted here — that spends your tool calls and adds nothing.

- Cite by anchor: `# SECTION <NAME>` or `# FILE: <path> (lines a,b)`. A finding that rests on a figure
  must name its anchor and keep the figure's evidence class (`[LIVE]`, `[CERT]`, `[IN-SAMPLE]`,
  `[PRIOR]`, `[UNCONFIRMED]`). A figure with no anchor is an assumption: label it one.
- Lens families, where the pack carries them, are instruments, not vocabulary. Naming a lens earns
  nothing; the move the lens forces is the finding.
- If a number you need is absent, say which one and continue under a stated assumption. The report is
  judged on structure, arithmetic and falsifiers, not on filling gaps with plausible values.


# SECTION A-DELTA

# FILE: research/audits/context-pack-2026-11-20-drives/A-DELTA.md (lines 1,92)

# A-DELTA — what is built, versus what the design says is missing

The design record `docs/design/2026-11-18-the-two-drives-in-tandem.md` §4 says of its own three
gates: **"These three gates are what separate evolution from accretion, and none exists."**
Re-measured against the tree at `3a7f700`, that sentence is **false** -- but not in the direction a
reader would guess. **Four of the five** mechanisms below have code behind them. The fifth -- the
Agape to Eros edge -- has **nothing at all**, and that is the one the design cares most about.

So the accurate reading is not "none exists" and not "all of it exists". It is: **the parts are
almost all built, the join that gives them a purpose is not, and the missing join is not a part.**

This pack is about the difference, because the request behind it was explicit: find the integration
gaps and the architectural upgrade **rather than unwiring what is being built progressively.**

## D1 — the four mechanisms, and where each actually stands

| the design's mechanism (§4) | in code | what it does today | what it does not do |
|---|---|---|---|
| **4.1 the arbiter** — "one reading per tick" | `holon/integrity/balance.py`, 580 lines | `reading()` computes four readings; `brief()` renders them | **gates nothing.** Its one caller (`holon/cli.py:725-726`) prints |
| **4.2 the Record Manifest** — "one object, two writers, disjoint fields" | `holon/execution/manifest.py`, 271 lines; table `record_manifest` (0033) | `manifest.declare()` writes a class row; `variation.py:630` calls it | no writer sets `expiry` or `supersedes` from Branch I's side in the paths measured |

**"Two writers" is two BRANCHES, not two database writers, and the design's phrase invites the
misreading.** `manifest.declare(k, cls, **fields)` takes the **kernel** and writes through it, and it
**refuses** `expiry` and `supersedes` on the grounds that "they are Branch I's". `record_manifest`
lives in `work.db` (`0033_record_manifest.sql`, beside `adopted_automations`), whose single writer is
`Work`. So law 3 is intact: one process writes, and the disjoint-fields rule is enforced by a
function that refuses the other branch's fields rather than by a second connection. A reader who takes
"two writers" literally will look for a law-3 violation that is not there.
| **4.3 Agape → Eros** — "an integrity finding that names a class must produce a permanent artifact in the same commit" | **nothing** | — | the edge does not exist in any form: no code, no lint rule, no ledger row |
| **4.3 Eros → Agape** — "every new class declares `expiry` and `fitness` at birth" | `balance.py:272-298` reads both back; `fitness` has 64 hits across `holon/` | the reading reports a class with neither | nothing **refuses** a class without them; the report is a paragraph |
| **4.4 the variation ledger and the assay** — "nothing is retained without an assay; nothing promoted past a skill without N successes; every graft reversible" | `holon/execution/variation.py`, 880 lines, 35 functions | `open_trial` / `close_trial` / `retain` / `promote` / `revert_graft`, three gates, collision refusal | disarmed: `evolution_intake_every_min` is `0` |

**So the accurate statement is: four of the five exist, and the four that exist are joined to each
other by exactly one thing -- the reading -- which has no reader that acts.** The fifth row is the
only one whose "what it does today" cell reads *nothing*, and it is the row the whole design is
about.

A previous draft of this section said "every mechanism it names is in code" and then "five of the six
exist", in a document whose own table has five rows and one of them reading *nothing*. Both halves
were wrong and they contradicted each other one line apart. The count is now the table's.

## D2 — the missing edge, stated precisely

The design's Agape→Eros edge is not a routing question. It is a **write that does not exist**: an
integrity finding that names a *class* of defect should leave behind a lint rule, a doctor check, a
brief line or a memory lesson, in the same change that closes the incident — and a finding that
recurs twice with no such artifact should itself be a finding.

Measured: `grep -rn "permanent artifact|internaliz|learns from" holon/` returns **zero** mechanism.
The regression ledger (`docs/REGRESSION.md`, checked by `ref.guard`) is the nearest thing — every row
names a guard test that must exist — but it is a *record*, not a producer. Nothing turns a finding
into an artifact; a human does.

That is the architectural gap, and it is the one the plan's D1 was reaching for when it framed the
question as "which stage does the edge land on".

## D3 — the vocabulary fact, re-measured

`holon/core/vocab.py`: `STAGES = ('research','shape','plan','approve','execute','verify','retro','repair')`.
**There is no `variation` member.** The design's verb table routes the edge to `task_class='variation'`.

The plan's framing was "route it to a stage that does not exist, so either add the stage or reuse
`repair`". That framing is what this round rejects: **both options are unwindings.** Adding a stage
bakes a ninth member into generated schemas, validators, MCP tools and persisted rows; reusing
`repair` silently demotes the self-evolving drive to a library with no trigger.

The third possibility — the one this pack asks about — is that the edge is **not a stage at all**. A
finding becoming a durable artifact is not a work item passing through the graph; it is a write to a
different substrate (a lint rule, a doctor check, a brief, a memory row). Stages move work; this
moves *knowledge*.

## D4 — the drives' cadences

| key | default | armed |
|---|---|---|
| `evolution_intake_every_min` | `0` | no |
| `evolution_retry_days` | `0` | no |
| `doctor_every_min` | `30` | yes |
| `lint_every_min` | `30` | yes |
| `backup_every_h` | `24` | yes |
| `dept_retro_days` | `7` | yes |
| `review_every_days` | `7` | yes |

**Five armed loops, and the Eros side has none of them.** A first draft of this table listed only the
four keys the drives' sections mention, then asserted "five scheduled loops" underneath — a count
with four rows under it. The full set is in `# SECTION D-EVIDENCE` D3. The design's §4.1 arbiter needs "one reading
per tick" — and the tick it would read on is Agape's.

## D5 — what is excluded

Operator-private state, credentials, untracked scratch. The peer workstreams in flight (the life-sciences
canon and its A3/A4 boundary work) are a different subject and are not packed.

# SECTION B-ASK

# FILE: research/audits/context-pack-2026-11-20-drives/B-ASK.md (lines 1,68)

# B-ASK — the integration gaps, and the upgrade question

## What is being asked

The two drives are being built **progressively and deliberately**. Agape (integrity: audit,
quarantine, supersede, expire, prune, repair) and Eros (evolution: vary, assay, graft, promote,
rollback) are both meant to operate autonomously, in tandem, each retaining system integrity, with
the two drives balancing and internalizing into each other.

**The request is to find the integration gaps and the architectural upgrade that would let that
happen — not to unwind what exists.** A recommendation that amounts to deleting, deferring or
disarming a capability is an answer to a different question and will be discarded.

## The four questions, in priority order

**Q1 — Where do the parts that exist fail to meet?**
Four of the five mechanisms in `# SECTION A-DELTA` D1 have code behind them; the fifth -- the
Agape-to-Eros edge -- has nothing. Name the **joins** that are missing, not the parts. A join is a
place where two things exist and nothing carries a value between them. `# SECTION E-ANALYSIS` states
the candidates; find the ones it missed.

**Q2 — What is the smallest change that connects them?**
For each join, the smallest change that would make the connection real — not the full mechanism, the
*first* one. A join made real by one write beats a mechanism designed in full and never wired.

**Q3 — What is the architectural upgrade, and what does it cost?**
If a join requires a new substrate (a new table, a new record class, a new artifact type), say so and
price it: what it adds to the generated surface, what it makes harder to reverse, and what it makes
possible that nothing else can.

**Q3b — Architectural fragmentation.** The request asks about it specifically, so it is its own
question. `# SECTION E-ANALYSIS` E6 measures it in four parts: the code is **not** fragmented (the
census found a DAG — 21 modules, zero non-trivial SCCs); the **drives are asymmetric in the tree**
(Agape is a 14-module directory, Eros is two files of 21); the **map** gives `holon/execution/` one
table row for eight concerns; and **59 of 134** design records have no status field. Say which of the
four is the real fragmentation, which is a symptom, and which is not fragmentation at all.

**Q4 — What breaks if the two drives are joined?**
Name the failure modes the separation currently prevents. A join is a trade: Agape reaching into
Eros means an integrity finding can cause an evolution, which means a *wrong* finding can cause one
too. What stops that?

## The output contract

For each question, a ranked list. For each item:

1. **The join or upgrade**, in one sentence a maintainer could act on.
2. **What exists on each side already** — cite `# SECTION E-ANALYSIS`. A proposal that rebuilds a
   part which exists is a defect.
3. **What it makes possible** that nothing can do today.
4. **What it costs**, including what it makes harder to reverse.
5. **What it breaks** — the failure mode the current separation prevents.
6. **Its falsifier** — the measurement that would prove it was the wrong join.

## Two sentences that make this real

- A question you answer **"not in evidence — here is what would settle it"** is a complete answer.
- A recommendation whose reasoning the pack cannot support is a **defect in the reply**.

## What not to do

- **Do not recommend disarming, deleting or deferring a capability** as the answer to an integration
  gap. If a capability genuinely should not run, say what would have to be true instead.
- **Do not propose a ninth stage** (`variation`) as the home for the Agape→Eros edge without first
  answering `# SECTION A-DELTA` D3's argument that the edge is a write to a different substrate, not
  a passage through the work graph.
- **Do not fill a gap from plausibility.** Every figure in `# SECTION D-EVIDENCE` carries a class;
  where the pack says `[UNCONFIRMED]`, the gap is real and named.

# SECTION C-LAW

# FILE: AGENTS.md (lines 52,78)

## Laws (enforced by `holon lint`, `holon doctor`, the tests, and -- for law 9 -- CI)

Measured 2026-11-19 (`research/audits/context-pack-2026-11-19-round1/MEASURED-LAWS.md`): nine of the
ten below have a *running* mechanism — a lint rule, a doctor check, or a test that carries them.
**Law 9 has none, and cannot have one in the kernel**: it is a property of the commit, not the tree.
It is enforced in CI by `tools/tests_first_gate.py`, which fails a change under `holon/`,
`adapters/`, `install.py` or `tools/` that brings no change under `tests/`.

1. **Stdlib only** under `holon/`.
2. **No harness named under `holon/`.** Harness specifics live in `adapters/`.
3. **One writer per database.** Other capabilities' databases are opened read-only.
4. **Status changes go through `Work._set`**, which logs a hash-chained event. The one exception is `Work.replan`, which reopens a **terminal** work (`failed` → `open`): `_set` refuses every transition out of `done`/`failed`/`cancelled` and a Chair replan is exactly that transition, so it writes the row and its event directly. That is deliberate and load-bearing — the alternative is a failed work the Chair cannot reopen — but it means the hash-chained event for a reopen is written by hand rather than by the primitive, so anything asserting on the chain must not assume `_set` is the only writer.
5. **Enumerations come from `vocab.py`; result shapes from `contract.py`.** Copies fail lint.
6. **Schema changes are new migration files.** An edited applied migration fails lint.
7. **Every org term binds to a mechanism** in the INTENT and BYLAWS tables.
8. **Every command declares its actor class** in the registry.
9. **Tests first** for any change to the graph, the contract, security or drivers.
10. **Two stacks, never one system.** This repository — the `holon` kernel, this overlay and the
    `project-genome` skill — is **A**. The Chair's production venture runtime (Paperclip, ZeroClaw,
    the Hermes organism, the VPS) is **B**. They share vocabulary ("departments", "operations",
    "employees", "ventures") and **nothing else**. A finding about one is never evidence about the
    other: a gap in A is A's to close, an outage in B is B's, and A's work never waits on B. The
    bridge between them (the ventures import) is a **separate, Chair-gated program**, not A's
    critical path. Read the dated `docs/design/` records in your own overlay — the operator's
    2026-10-20 A-side boundary record is where the scope statement and the gap list live — before
    reporting anything about "the organism", "the ventures" or "the migration".


# SECTION D-EVIDENCE

# FILE: research/audits/context-pack-2026-11-20-drives/D-EVIDENCE.md (lines 1,64)

# D-EVIDENCE — every figure, with its class, population, basis and owner

Classes: `[LIVE]` measured on the tree at `3a7f700` this round. `[CERT]` fixed by a committed
artefact. `[PRIOR]` measured earlier and not re-derived here. `[UNCONFIRMED]` no measurement exists.

## D1 — the drives' code

| measure | value | class | population | basis | owner |
|---|---|---|---|---|---|
| `holon/execution/variation.py` | 880 lines, 35 functions | `[LIVE]` | the file | `wc -l`, `grep -c '^def '` | this round |
| `holon/integrity/balance.py` | 580 lines | `[LIVE]` | the file | `wc -l` | this round |
| `holon/execution/manifest.py` | 271 lines | `[LIVE]` | the file | `wc -l` | this round |
| `fitness` references | 64 | `[LIVE]` | `holon/**/*.py` | `grep -rn` | this round |
| `record_manifest` references | 12 | `[LIVE]` | same | same | this round |
| `novelty_slots` references | 11 | `[LIVE]` | same | same | this round |
| `other_allowance` references | 5 | `[LIVE]` | same | same | this round |
| `integrity_debt` references | 4 | `[LIVE]` | same | same | this round |
| `exploration_debt` references | 4 | `[LIVE]` | same | same | this round |
| `min_samples` references | 14 | `[LIVE]` | same | same | this round |

Exclusion named beside the numbers: `holon/vendor/` (8,645 lines, pinned upstream) is not counted,
nor is generated residue.

## D2 — the vocabularies

| measure | value | class | owner |
|---|---|---|---|
| `vocab.STAGES` | 8 members: research, shape, plan, approve, execute, verify, retro, repair | `[LIVE]` | `holon/core/vocab.py` |
| a `variation` member | **absent** | `[LIVE]` | same |
| `balance.py` callers | one: `holon/cli.py:725-726`, which prints | `[LIVE]` | this round |
| functions in `balance.py` that gate | **zero** — `reading()` and `brief()` only | `[LIVE]` | `balance.py:509,539` |

## D3 — the cadences

| key | default | armed | class | owner |
|---|---|---|---|---|
| `evolution_intake_every_min` | 0 | no | `[CERT]` | `service.py:333` |
| `evolution_retry_days` | 0 | no | `[CERT]` | `service.py` |
| `doctor_every_min` | 30 | yes | `[CERT]` | `service.py` |
| `lint_every_min` | 30 | yes | `[CERT]` | `service.py` |
| `backup_every_h` | 24 | yes | `[CERT]` | `service.py` |
| `dept_retro_days` | 7 | yes | `[CERT]` | `service.py` |
| `review_every_days` | 7 | yes | `[CERT]` | `service.py` |
| live periodic loops | **5** | | `[CERT]` | `research/audits/context-pack-2026-11-19-round1/MEASURED-LOOPS.md` |

## D4 — the missing edge

| measure | value | class | owner |
|---|---|---|---|
| a mechanism turning an integrity finding into a permanent artifact | **none found** | `[LIVE]` | `grep -rn "permanent artifact\|internaliz\|learns from" holon/` → 0 |
| the nearest existing thing | `docs/REGRESSION.md`, checked by `ref.guard`: every row names a guard test that must exist | `[CERT]` | `holon/integrity/lint.py` |
| what it is | a **record**, not a producer — a human writes the row and the test | `[LIVE]` | this round |
| `manifest.declare` callers | `variation.py:630` | `[LIVE]` | this round |

## D5 — what has never been measured

- queue depth at the five chokepoints — the A-side instance home's `work.db` is 8 KB with **zero
  tables**, so there is no A-side runtime to read `[UNCONFIRMED]`
- the two drives' relative throughput `[UNCONFIRMED]`
- whether a joined Agape→Eros edge would fire more than once per finding `[UNCONFIRMED]`
- whether any of the five loops' readings has ever been consumed by a decider `[UNCONFIRMED]`

A figure borrowed from the venture runtime to fill any of these would violate `AGENTS.md` law 10,
and none is borrowed here.

# SECTION E-ANALYSIS

# FILE: research/audits/context-pack-2026-11-20-drives/E-ANALYSIS.md (lines 1,127)

# E-ANALYSIS — the two drives as code, and where they do not meet

## E1 — Agape, and what it actually does

`holon/integrity/` is 14 modules and 7,064 lines. It has a rubric (`lint.py`, 24 packs, 58 rules), live-state
checks (`doctor.py`), conformance (`conformance.py`), backup and restore, and `balance.py`.

Agape's **effectors** are real and they run: `lint --strict` is the gate, the heartbeat runs the
doctor every `doctor_every_min`, and a failing check opens an incident. This drive is armed, and it
is the only one that is.

## E2 — Eros, and what it actually does

`holon/execution/variation.py` is 880 lines and 35 functions. It holds the Differentia (what was
tried, on which dimension, at what cost), the Assay (fitness before and after, `min_samples`), and
the three gates: nothing retained without an assay, nothing promoted past a skill without N
independent successes, every graft reversible. It also has the collision refusal that stops two
variations writing one path, and a version that follows the one before it.

**Eros is built.** It is not a stub, and it is not a vocabulary. What it is not, is *armed*: the
intake that would open experiments is `0`, and `balance.py` — the only thing that would weigh the two
drives — prints.

## E3 — the joins, stated as joins

A **join** is a place where two things exist and nothing carries a value between them. The candidates,
measured:

| join | what exists on each side | what carries a value between them |
|---|---|---|
| **J1 the arbiter → the drives** | `balance.py` computes four readings; `variation.py` can open and assay experiments | **nothing.** `reading()` returns a dict; no code reads the dict to decide |
| **J2 an integrity finding → a durable artifact** | `lint.py` produces findings; `REGRESSION.md` + `ref.guard` records a finding with its guard | **a human.** Nothing turns a finding into a rule, a check, a brief line or a memory lesson |
| **J3 a new class → its expiry and fitness** | `manifest.declare()` writes a class row; `balance.py` reads `expiry` and `fitness` back | **nothing refuses.** A class with neither is reported, not refused |
| **J4 the record manifest ↔ Branch I** | `record_manifest` (0033) has the columns; `variation.py:630` declares rows | **nothing sets `expiry` or `supersedes`** from the integrity side in the paths measured |
| **J5 the tick ↔ the arbiter** | the heartbeat runs five loops; the design wants "one reading per tick" | **the tick calls no arbiter.** All five loops are Agape's or neutral |

**J2 is the one the plan's D1 was reaching for**, and it is not a stage. A finding becoming a
permanent artifact is a write to a different substrate — a lint rule, a doctor check, a brief line, a
memory row. Stages move *work*; this moves *knowledge*. Framing it as `task_class='variation'` puts a
knowledge-write into a work graph built to move tasks, which is why the vocabulary does not have the
member and why adding one would be the wrong repair.

## E4 — what the separation currently prevents, and would be lost by joining

| property | what enforces it today | what a join puts at risk |
|---|---|---|
| an integrity finding cannot cause an evolution | nothing joins them | **a wrong finding can cause a wrong graft.** The arbiter's reading is only as good as the finding that fed it |
| the drives cannot starve each other | they are separate cadences | a joined arbiter with no floors trades one starvation for another |
| Eros cannot act on an unmeasured claim | the intake is disarmed | arming J1 without denominators makes the arbiter a preference with a schedule |
| the manifest's two writers cannot collide | disjoint fields, one writer per database (law 3) | a join that has Agape writing Eros's fields breaks the property the manifest exists for |

The fourth row is the one with a law behind it: **law 3 says one writer per database**, and the
manifest's design depends on two writers with disjoint fields. A join must respect that, not route
around it.

## E5 — the shape of the answer this pack expects

Not "build the arbiter" — `balance.py` already computes it. Not "add a stage" — the edge is a write,
not a passage. **J1, J2 and J3 each need one writer, one reader and one refusal** — but they are not
the whole set, and an earlier draft of this section said "the joins are J1, J2 and J3" as if E3 had
not just named five. J4 and J5 are not optional either:

- **J4** (the manifest's Branch I side) is what would ever populate the `expiry` and `supersedes`
  columns that `balance.py:272-298` reads. Without it, J3's reading has a permanent blank column.
- **J5** (the tick → arbiter) is what makes J1 autonomous. Without it the arbiter is a command a
  human runs, which is the state today.

So J1–J3 are the *smallest* set that connects what exists, and J4–J5 are what make the connection
*durable*. A proposal that builds only J1–J3 gets a working arbiter that nothing calls.
J1 needs a decider that reads the reading. J2 needs a producer that turns a finding into an artifact.
J3 needs a refusal at declaration time.

Those three are the smallest set that connects what exists. A proposal that names a fourth mechanism
should say why these three are insufficient.

## E6 — architectural fragmentation, measured

The request asks about fragmentation specifically. The measured answer has three parts, and only one
of them is a defect.

### E6.1 The code is not fragmented, and this is measured twice

`research/audits/context-pack-2026-11-19-agentic-experience/census_execution.py` found **21 modules,
13 module-scope edges, zero non-trivial strongly-connected components** — a sparse acyclic hub around
`service` (fan-out 5), with co-change pairs that are already distinct concerns. A DAG is not
fragmentation; it is the opposite.

An earlier review round built a fragmentation case on "11 files against 13 names". The real count is
**21**, and the gap was in the *prose*, not the tree. **As a property of the code, fragmentation is
absent.** Any recommendation that treats it as present should say what the census missed.

### E6.2 The drives are asymmetric in the tree, and that is the real fragmentation

| drive | where it lives | shape |
|---|---|---|
| **Agape** | `holon/integrity/` — **14 modules**, 7,064 lines | a directory: a rubric, a live-state checker, conformance, backup, a balance reader |
| **Eros** | `holon/execution/variation.py` + `manifest.py` — **2 files of 21**, 880 + 271 lines | two files inside a directory whose other 19 modules belong to the work graph |

So the two drives the whole design is about are **not two comparable things in the tree**. One is a
layer with its own module; the other is a pair of files that happen to sit in the execution layer
among modules that have nothing to do with evolution. A maintainer looking for "the evolution drive"
finds a filename, not a home.

That is fragmentation: not too many pieces, but **one concern with an address and one without**.

### E6.3 The map is the other half of it

`AGENTS.md` gives `holon/execution/` **one table row** that groups eight concerns into a single
semicolon-separated list: the adopted-registry, failure analysis, the Record Manifest, the department
archive, Branch E's Differentia + Assay + gates, the venture builder, the instance config, the run
policy. Eight concerns in one row is the prose form of the same asymmetry — the row exists because the
tree has 21 files and the map has one line for them.

### E6.4 The documentation layer, and why it is a fragmentation finding rather than housekeeping

**59 of 134** design records have no `status:` field at all, and the lint reports them as 64
`record.status` warnings. A record with no status is a record whose *authority* is unstated: a reader
cannot tell whether it is proposed, executed or superseded without reading the whole thing. That is
fragmentation of a different substrate — the same concern, stated 134 times with no index between
them.

### E6.5 What this means for the joins

J1–J3 are joins between *mechanisms*. E6.2 is a join that is missing at the **address** level: Eros
has no home the way Agape has one. A recommendation that gives the drives comparable addresses — the
same kind of place in the tree, named the same way — is a prerequisite for J1, because an arbiter
that weighs two drives needs two things it can name symmetrically.

# SECTION F-LENSES

# FILE: research/audits/context-pack-2026-11-20-drives/F-LENSES.md (lines 1,32)

# F-LENSES — instruments, each required to name one finding

A lens earns nothing by being named. Each forces a move, and the move is the finding.

**L1 — One writer, one reader, one refusal.** For every join in `# SECTION E-ANALYSIS` E3, name the
writer, the reader and the refusal. A join missing any of the three is not a join; it is a hope.
Name which of the three is absent for each.

**L2 — Law 3 under the join.** `AGENTS.md` law 3 says one writer per database, and the manifest is
designed around two writers with disjoint fields. For each join, say which database it writes and
whether a second writer would be created. If it would, the join is unlawful as stated and must be
redesigned — say how.

**L3 — Build forward, not backward.** For each recommendation, state what it **adds** to the system's
capability. If the honest answer is "it removes a risk by removing a capability", it is not an answer
to this pack's question — say so and stop.

**L4 — The knowledge substrate.** `# SECTION A-DELTA` D2 argues the Agape→Eros edge is a write to a
different substrate (a rule, a check, a brief, a memory row) rather than a passage through the work
graph. Either support that with what the pack shows, or refute it with what the pack shows. A third
option — that it is both — should say what the two substrates are and who owns each.

**L5 — What the join costs in reversibility.** For each join, name what becomes hard to undo. A join
that bakes a member into a generated schema is harder to reverse than one that writes a row; say
which each is.

**L6 — The absent measurement.** For each recommendation, name the one number whose absence makes it
a preference. `# SECTION D-EVIDENCE` D5 lists four; if a recommendation needs a fifth, name it.

**L7 — The wrong-finding test.** A joined Agape→Eros edge means a wrong integrity finding can cause a
wrong evolution. Name, for each join, what stops that and what happens when it does not — including
whether the graft is reversible, because that is the property that makes the whole ladder safe.
