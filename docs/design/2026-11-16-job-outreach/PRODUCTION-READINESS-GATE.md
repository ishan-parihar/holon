# The production-readiness gate, and what autonomy waits on

The Chair's position (2026-11-19): *the outreach system runs fully autonomously **after**
the Chair verifies and validates its production-grade readiness. Approval gating stays in
place until the entire chain of command has been validated, so nothing goes out of line.*

That is the right order and this document prices it. It says what has to be true before
the `--approval` requirement can come off, and how each condition is *proved* rather than
asserted.

## The principle

Autonomy is not a switch to flip once; it is a claim ("this system will not send anything
I would not have sent") that has to be earned per-link. So the gate is built from the
links, and each link has to demonstrate refusal before it is trusted with permission.

**The rule this document adds to the charter:** *a link earns autonomy by demonstrating a
refusal, not a success.* Any send path that has never been observed to STOP is unproven,
however many times it has gone through.

## The chain, link by link

Six links stand between a posting and a sent application. Each is listed with what would
prove it, and its current status.

### L1 — Collection and scoring (`kb.py`)
**Claim:** every item in the store was scored by a rule that is written down.
**Proof:** a sampled audit of 20 items — does each carry the score, the rule version, and
the reason? Status: **partly proven.** `kb.py` writes the item; whether every item carries
a reproducible score has not been sampled.

### L2 — Queue (`mass_apply.build_queue`)
**Claim:** the queue contains only postings that are open, addressable and score-eligible.
**Proof:** `build_queue(limit=0)` over the live store, then a manual sample of 10 rows
against the live postings. Status: **proven for counting, not for correctness.** 97 matched,
13 ready, 83 blocked by `addressability_unverified` — the blocks are real and enforced.

### L3 — Decide (`outreach_gate.py`, `grounding.py`, `lint_proposal.py`)
**Claim:** nothing is sent without an approval, a grounded dossier and a lint-clean message.
**Proof:** three refusal tests, run live:
- no approval → refuse (now covered by `tests/test_outbound_gate.py`, 6 tests, mutation-proved)
- a skeleton dossier → refuse (now covered by `tests/test_grounding_check.py`, 6 tests, mutation-proved)
- a message failing `lint_proposal.py` → refuse (**still untested**)
Status: **L3 is the strongest link now** — two of three refusals are mutation-proved guards.

### L4 — Execute (`bos_apply.py` → shim → neo → browser)
**Claim:** the driver either submits and confirms, or reports exactly what happened.
**Proof:** the confirmation classifier has to be observed on a live submit. Status:
**UNPROVEN — the single largest gap.** No live submit has ever run. 99 historical rows say
"submitted, could not confirm" and are classified `failed`; the executor now writes
`submitted-unverified` for that case, but that path has never executed against a real site.

### L5 — Record (`application_log.py`)
**Claim:** every attempt leaves exactly one row, and the report reconciles.
**Proof:** `report` prints `reconciled N/N`; 15 tests. Status: **proven.** One attempt, one
row, and the tally now sums to the row count.

### L6 — Notify (`daily_apply_digest.py`)
**Claim:** the digest never states a number it cannot substantiate.
**Proof:** the sent-marker is written before the send (at-most-once); stale reply data is
labelled "unavailable"; unconfirmed submissions appear under CHECK THESE. Status:
**proven, with one caveat** — the reply counts stay "unavailable" until the inbox scanner
has a token.

## What has to be true before autonomy

Ordered. Each is a *demonstrated refusal* or a *sampled audit*, not a green suite.

| # | condition | link | status |
|---|---|---|---|
| G1 | A live submit runs once, supervised, and the confirmation probe reads the site's real response | L4 | **not started — needs the Chair in the room** |
| G2 | `lint_proposal.py` refuses an ungrounded message, as a mutation-proved test | L3 | not started |
| G3 | A sample of 20 KB items each carries a reproducible score and rule version | L1 | not started |
| G4 | A sample of 10 queue rows checked against the live postings | L2 | not started |
| G5 | 30 consecutive dry-run days with no unexplained state transition | L1–L6 | not started (the timer has run, but nobody has read the run ledger) |
| G6 | A rollback drill: kill the browser mid-submit and confirm the ledger says "sending…" rather than lying | L4–L5 | not started |
| G7 | The Chair signs the chain-of-command record | all | the Chair's |

**G1 and G6 are the ones that matter.** Every other condition can be satisfied by reading
and testing. Those two can only be satisfied by making the system do the irreversible thing
while a human watches — which is exactly why the approval gate stays until they are done.

## How autonomy is actually granted

Not by deleting the check. Three stages, each reversible:

1. **Stage A — supervised (now).** Every submit carries `--approval` + `--reason`. G1 and G6
   are executed here.
2. **Stage B — sampled autonomy.** The approval requirement stays, but a *sampled* audit
   replaces the per-action gate: N consecutive sends auto-approved by a rule the Chair
   wrote, each verified after the fact, any failure returning to Stage A. This is where the
   refusal rate gets measured rather than assumed.
3. **Stage C — full autonomy.** The rule from Stage B holds for a stated period with a stated
   refusal rate, and the Chair signs G7. Rollback is one config line.

Stage B is the one that produces the evidence Stage C needs, and it is the one nobody has
proposed yet. Autonomy granted without a Stage B is a guess with a green suite behind it.

## What I recommend

Run **G1 and G6 first** — together, in one supervised session. They are the only conditions
that cannot be satisfied by an agent, and everything else can be prepared while they wait.

Then G2, G3 and G4 are a day of work. G5 runs itself once the run ledger is readable.

The approval gate stays until G1–G6 are done. That is not caution for its own sake: L4 is
unproven, and L4 is the link that sends.
