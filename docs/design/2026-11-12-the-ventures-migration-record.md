---
status: executed
date: 2026-11-12
---

# 2026-11-12: the ventures migration — the record

Status: **executed** (the Chair granted full permissions; the migration ran, then the
purge followed on the same day). Companion audit: `holon-migration/AUDIT-2026-11-12.md`
(in the organism workspace).

## What moved, and where it now lives

| Organism pool | Holon destination | Size |
|---|---|---|
| `ventures/career-pipeline` (JE-AD) | department `career-pipeline` — `~/holon/departments/career-pipeline/` | 45 M (463 M archived) |
| `ventures/freelance-agency` (FE-AD, path-003, "freelance-engine") | department `freelance-agency` — `~/holon/departments/freelance-agency/` | 33 M (39 M archived) |
| `foundations/opportunity-recon` (OR-AD) | department `opportunity-recon` — `~/holon/departments/opportunity-recon/` | 16 M (19 M archived) |

The organism pools are mounted read-only in `graveyard/{career-pipeline,freelance-agency,
opportunity-recon}` with rows in `graveyard/TOMBSTONES.md`, one migration AD per pool
(`arch new --override-overlap`, minted before the move), and the consumer edges fixed
(credibility-funnel's two route services, identity-core's `market-archetypes` — the
archetypes were copied into identity-core's own data so that pool keeps working — the
strategy-incubator graduates symlinks, and the root `_org.yaml` team list).
`arch validate` before and after the purge: the same three stale failures, and the
cli-registry defect the purge exposed (`opprecon`'s declared target) was removed
because that CLI is now a Holon capability.

## The capability layer (the shared things, as native systems)

Ten units promoted through `holon bylaws draft → promote → sync → emit` (16 units, 38
services): `lead-scan`, `lead-score`, `lead-kb`, `company-kb`, `decision-log`,
`outreach-mail`, `inbox`, `lead-pipeline`, `identity`, `opprecon`. Each manifest
carries charter, services (command/accepts/returns/effect/args/health) and its
`pool_of` consumers. Two shared files got one home (the byte-identical
`score_lead.py`/`match_channel.py`); the promoted sender is the copy with the AD-012
refusal guards; `kb_base.py` has one owner (`capabilities/lead-kb`).

## What is deliberately still on the organism side

`platform-infra`, `swarm/task-grid`, `~/organism/research` (the `kb_base` source),
`content-campaigns` (the campaign and its DM templates) and `identity-core` (the pool
stays — it was not in the migration list — but its resumes and candidate profile were
copied into the `identity` capability, and the market archetypes it reads were copied
into its own data so that it keeps working without the recon pool). The Paperclip
scheduler is legacy and everything it carried for these four systems is paused.

## What the operator must now do by hand

1. Approve or enable the seven credibility-funnel operation proposals still in the
   Chair's queue (a different pool).
2. Re-mint the agent lanes (the `fast`/`full` routines) from the new playbooks — their
   plans are still the legacy briefs. Until then they stay disabled, which is the
   pilot-window posture, not a fault.
3. `systemctl enable --now crond` (needs root) so `orgsync`/`repo-sync` actually run.
4. Fix `data/fleet.json` so it matches `platforms.yaml` (the recon fleet's own check).
5. Decide whether the VPS checkout is retired too (it still holds a copy of the pools).

## Rollback

The two stacks hold their own rollback, and they are separate: `graveyard/<pool>`
is the **organism** tree's complete copy, reached from the organism side; the
**holon** side rolls a route back by re-running `holon schedule disable` for its
lanes. To invoke a retired pool's CLIs, do it from the graveyard path on the
organism side — never execute from the graveyard in the normal course, since it is
a provenance archive. Holon's homes are additive; nothing in them deletes organism
data.
