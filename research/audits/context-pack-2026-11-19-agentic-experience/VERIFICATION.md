# VERIFICATION — the agentic-experience round, verified (2026-11-19)

A context-pack round on the **Hydrogen venue** (`gemini-4-hydrogen` at `xhigh`, page 213, sent
15:27:14 by a concurrent session, reply 33,182 chars). Subject check: the reply carries 37 `holon`
hits against the pack's 38 — it is about this system.

**The pack's figures were wrong and the review inherited them.** E3 said 11 execution modules
(tree: **21**), E5 said 11 laws (AGENTS.md: **10**), B-ASK said "five-laws" (10), and A-STATE's
map listed 13 execution modules (tree: 21). The reviewer's sharpest finding — that the hand-written
prose had drifted — is therefore **stronger than the review knew**: the drift is 13-vs-21, not
13-vs-11.

## Confirmed — their finding, verified against the tree

**V1. The hash-chain serialization bottleneck is real** (their §1, "omitted from L5").
`Work._set` (work.py:154-156) updates the task row and appends an event; `db.py:217-220` makes
each event carry the previous one's hash (`ORDER BY seq DESC LIMIT 1`), so every status change
across the whole organization serializes on SQLite's single writer **and** strictly on the chain.
My qualification, prompted by theirs: this is a deliberate tamper-evidence tradeoff, and it bites
only under write concurrency this system does not have (one operator, batch stages, a 2-minute
heartbeat). It is a *correctness feature that becomes a bottleneck at a scale the architecture is
not built for* — the review's framing as a bottleneck is right; its load is unmeasured (correctly
binned by the reviewer as not-in-evidence).

**V2. No merge/split/delete mechanism for units (their §3, L7).** Verified: `holon bylaws sync`
counts (32 units, 64 services [LIVE]), lint checks static bindings, doctor/smoke check health.
Nothing tracks per-unit invocation counts, coupling or outcome yield — the tree can only grow
monotonically. The reviewer's exact-measurement list (import DAG/SCCs, table-ownership matrix,
co-change frequency) is the right instrument set.

**V3. The hand-maintained prose drift is real and worse than reported.** The reviewer caught the
pack's own inconsistencies (A-STATE's 13-module map vs E3's 11; B-ASK's "five-laws" vs E5's 11).
Verified against the tree: the map in AGENTS.md/A-STATE lists 13 execution modules while the tree
carries **21** — `automations`, `config`, `failure`, `manifest`, `policy`, `portability`,
`variation` and `ventures` are all missing from the map. The finding stands; both of its numbers
are wrong; the drift it proves is 8 modules wide.

**V4. The reviewer's "not in evidence" on mcp.py resolves in Holon's favor.** `holon/mcp.py:106-114`
generates every tool's schema from `contract.json_schema(stage)` — hand-declaration is not the
mechanism. The pack simply did not carry the file.

**V5. Law 10's "zero evidenced checks" is refuted.** `holon/integrity/lint.py:1500` `pack_boundary`
exists precisely to enforce the two-stacks law. Deleting Law 10 would fail a check.

**V6. The `.env` question resolves in Holon's favor.** `adapters/deepseek-harness/home/.env` is
**gitignored** (`git check-ignore` confirms) — no credential is committed; Law 11's placement rule
is respected.

**V7. Law 8's invariant holds but is unguarded.** 180 commands in the registry, **0 missing an
actor class** [LIVE] — and nothing in lint checks it, so the next command can break it silently.
The reviewer's L6 point ("a law whose deletion breaks nothing is prose") is correct for laws 8
and 9 (no automated check), refuted for law 10 (pack_boundary), and untestable for the rest.

## Refuted — their finding, contradicted by the artefact

**R1. "Deleting Law 10 breaks no evidenced automated check."** `pack_boundary` (lint.py:1500) is
the check. Refuted.

**R2. The headline figures.** 11 execution modules (tree: 21), 11 laws (10), "five-laws" (10),
13-module map (21). The *drift* the review proves is real; every number in it is wrong. A review
calibrated to figures that do not exist produces findings that are right by accident — the drift
finding survives because it is structural, not numerical.

## Not in evidence — correctly binned

- Whether any CI test stubs the broker/UID boundary (the pack carried no test files; the L4
  discipline exists as a stated rule in AGENTS.md).
- Root cause of the 704 failed / 99 unconfirmed rows (E9 is one department's job-outreach ledger,
  not the kernel — the reviewer scoped it correctly).
- Chair-queue latency, broker concurrency, SQLite write contention — unmeasured, as stated.

## From the web — not adopted as Holon facts

The review cites Fowler's test pyramid, contract-testing practice, JSON Schema generation and MCP
schema-drift issues (URLs recorded, read 2026-11-19). These are generic software-engineering
context; none is adopted as a fact about this system.

## Adopted — filed for action

| id | finding | smallest fix | owner |
|---|---|---|---|
| A1 | the module map is stale prose (13 vs 21) | update the AGENTS.md/A-STATE map to the real 21; the drift class is what V3 proves | docs |
| A2 | no merge/split/delete signal for units (V2) | file as a plan row: the import-DAG/SCC + co-change census the reviewer specifies | kernel |
| A3 | Law 8's invariant is satisfied but unguarded (V7) | a lint pack: every `@command` carries a non-empty actor class | integrity |
| A4 | the hash-chain tradeoff is undocumented as a tradeoff (V1) | one paragraph in ARCHITECTURE.md: the chain serializes by design; the scale at which it bites | docs |

## What the round actually was

A fresh-context review of the kernel's *agentic experience* — bottlenecks, redundancies,
fragmentations, integration gaps — from Hydrogen. Its structural findings (hash-chain
serialization, the missing merge/split mechanism, hand-prose drift, the unguarded Law 8) are
sound and mostly new. Its figures were inherited wrong from the pack and are corrected here.
The verification pass matters more than the verdict: of the review's claims, 7 were confirmed,
2 refuted by the code, and the rest correctly unknowable — and the pack's own bad figures became
the round's strongest finding (V3).