---
status: executed
date: 2026-11-13
---

# How the brand systems integrate into the Holon ventures — 2026-11-13

**The question.** The two brand pools (`brand-integrating` — "Ishan Parihar", and
`brand-polarizing` — "The Undercurrent") are not schedules and not engines. Measured,
each holds an identity spec, a strategy document, a content corpus (drafts + essays), a
product funnel, and — in the polarizing pool — the outward-publishing approval gate
(`scripts/approval_gate.py` + `data/approval-ledger.json`). What is being migrated is
therefore **a surface with two kinds of work**: *targeted campaigns* (bounded, with an
audience, a measure and an end) and *long-term projects* (unbounded, compounding toward
a telos). Holon already has a vocabulary for exactly this pair, and the migration should
use it rather than inventing a third.

## The shape I would land

**One venture (department): `brand`, with two named surfaces.** The two surfaces have
different binding rules — the integrating surface *is* the operator's own name-brand
(PBI-AD-001), the polarizing surface is "The Undercurrent" and its amended identity
spec (PBP-AD-001 + the 2026-09-29 amendment) forbids the operator's `#` identity from
appearing in it — and different voices. Their *machinery* is identical: draft → approve
→ publish → measure. So: one charter, two surface playbooks, one publishing gate.

```
brand (department, light profile)
├── surface: ishan-parihar      → the integrating voice (playbook: identity + tone + the rules it may break)
├── surface: the-undercurrent   → the polarizing voice (playbook: identity + tone + the "never contains the operator" rule)
├── campaigns (records)         → every targeted campaign, one record each
└── projects (goal-pipeline)    → every long-term project, as an initiative chain
```

It consumes three capabilities rather than re-implementing them:

| Capability | What the brand venture uses it for |
|---|---|
| `campaigns` (from `content-campaigns`) | the campaign records: target audience, content plan, measure, end state; the `job-reddit-lead-engine` campaign already lives here |
| `publishing` (the kernel's existing unit, extended) | the **approval gate** and the routes: nothing goes out without an approval row, and a refusal writes an audit row (the rule RG-062 already taught the hard way) |
| `identity` (the capability migrated from `identity-core`) | who the operator is — so a draft can be checked against the operator's own record before it is approved |

It does **not** get its own engine. The brand pools' `community_ops.py`,
`product_ops.py`, `deal_ops.py` and `qa_scan.py` are thin operators over the content
records; they move into the `campaigns` capability as service commands rather than
becoming a brand-specific engine.

## How a targeted campaign becomes a Holon campaign

A targeted campaign is **bounded**: it has an audience, a message, a channel, a measure
and an end. In Holon that is a campaign record plus an operation:

1. **The record** (`campaigns` capability): slug, surface, target audience, the
   claim/pillar, the channel, the measure, the end state, and the approval state. It
   starts at `planning` and cannot reach `targeted` without the Chair's gate — the same
   gate the campaign FSM already enforces.
2. **The lanes** (one operation, classifier-chosen):
   - *draft* (script lane where deterministic, agent lane where judgment is needed):
     the surface's playbook + the campaign record produce the draft; the approval gate
     holds it until a human approves;
   - *publish* (script lane, via the `publishing` capability's route): only an approved
     piece leaves;
   - *measure* (script lane): the campaign's measure is read back and written to the
     campaign record and to the logbook.
3. **The guard**: a piece that is not approved is refused by the gate, and the refusal
   is recorded. A campaign that reaches its end state without its measure is archived
   with the number attached.

**The existing corpus lands as campaigns already in flight** — the two integrating
X-thread drafts, the two essays (each with its `essay.yaml` and `thread-x.md`), the
three Undercurrent polemic drafts, and the product funnel entries — each one a campaign
record in `planning`/`review`, with the polemic's `approval-ledger.json` entries
preserved as their approval history.

## How a long-term project becomes a Holon project

A long-term project is **unbounded**: it compounds toward an end, and its work is
spawned as the work becomes concrete. That is exactly the goal-pipeline's shape, and it
is why the brand *strategy* documents map onto it rather than onto a task list:

| Goal-pipeline kind | What a brand project contributes |
|---|---|
| **telos** | the end the project serves ("a public voice that is worth following") — ratified by the operator, never by a body |
| **eros** | the drives that keep it moving (the artist's need to teach; the operator's need to be legible to peers) |
| **axis** | the life trajectory it compounds (craft, reputation, audience) |
| **vector** | the means it moves (the publishing routes, the audience, the time, the revenue) |
| **initiative** | the concrete work: a campaign, a series, a collaboration, a product — each with a closing condition |

So a long-term brand project becomes a **telos + its eros + its initiatives**, seeded
into the Holon KB from the `goal-pipeline` blueprint. The initiatives are the targeted
campaigns of the previous section — the distinction is not "two kinds of work" but
"unbounded intent" vs "bounded work", and the pipeline is the link.

**The two compass strategy documents** (`strategy-20260809-010`, `-011`, 16 KB each)
are the source for that seeding: their statements become the telos/eros records and
their means become vectors. The **stale** `data/compass-alignment.json` (a derived
snapshot from 2026-10-01) is not migrated — it is exactly the artifact that the
goal-pipeline replaces.

**Human-only stays human-only.** The pipeline's `current` telos, `targeted` vector and
`committed` initiative states are operator-ratified. A brand body may propose a
campaign, draft content and measure results; it may not decide what the brand is for.

## The governance that makes this safe

1. **The gate is one gate.** The approval ledger and `approval_gate.py` become the
   `publishing` capability's service — not a second copy inside the brand venture. One
   reader, one writer, one audit trail.
2. **The surface rules are per-surface, the machinery is shared.** The identity specs
   become the surface playbooks; a draft is checked against its surface's rules before
   it is approved. A piece written for the integrating voice that lands on the
   polarizing surface is refused — the same class of refusal as a DM that skips the
   allowlist.
3. **Nothing publishes without a human.** The brand's whole output is outward-facing,
   so the approval row is the release condition, and the pilot-window posture (no
   outbound sends) applies to the brand surface too until the operator opens it.
4. **Every published piece carries its measure.** The measure is part of the campaign
   record; the retro reads it; the project advances or the initiative is closed.

## What is *not* migrated

`data/compass-alignment.json`, `core/feeds`, `core/worklogs`, `core/compass-bridge.yaml`,
the two cron briefs per pool, and the pool-level `STATUS.md`/`maintenance.md` — the same
stale alignment pattern as `saas-studio`. The pools themselves are then tombstoned into
the graveyard with rows naming where their content, their gate and their strategy went.

## The one open question for the Chair

**One `brand` department with two surfaces (my recommendation), or two separate brand
departments?** One is smaller: one charter, one set of lanes, one gate, two playbooks.
Two cost two charters and two sets of lanes but keep the surfaces' rules and measures
fully separate — worth it only if the two surfaces are to be run by different people or
on different cadences. Everything else above is the same either way.
