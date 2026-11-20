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