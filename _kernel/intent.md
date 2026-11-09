# Intent Table — Trajectory re-architecture (Life-OS / Notion)

Date: 2026-11-07. Source of the plan: a user-supplied agent report. Execution: this agent.

## Deliverable

Re-architect the Trajectory database inside the live Life-OS Notion workspace so that
agents can read and operate it correctly, in the order the plan prescribes:
measure → text/defaults → additive → data → removals → verify → document.

Concrete artefacts:
1. A rewritten Trajectory contract (database description, property descriptions, Type option
   descriptions) that states the legal-parent matrix, the status scale and the relation spine.
2. New columns `Metric` (text) and `Writer` (select), and a new dual relation `Logs`
   (Trajectory ↔ Logbook).
3. A rewired identity chain (23 goals), a settled Active set, an honest Owner column,
   flattened subtasks, real Involves links.
4. A spec page in Notion carrying the parent proposal for the orphan rows and the open items.
5. Updated Agent Spec, schema dump, verifier and skill package.

## Constraints (ranked)

| ID | Constraint | Source |
|---|---|---|
| C1 | Never lose a value. Count before every move; additive before removal. | workspace law + plan step 3 |
| C2 | Never rename a select/status option in place; never drop a relation before its values move. | API traps (measured) |
| C3 | Preserve page ids; never delete a row or a database. | workspace law |
| C4 | Never guess an Area or a horizon. | skill SKILL.md |
| C5 | Do not rename a Key. | skill SKILL.md |
| C6 | One database. No split. | plan |
| C7 | Report in terms of what changed, what was deliberately not done, what is still open. | skill SKILL.md |

## Scope fences

- S1 — IN: Trajectory schema + rows; the two relation renames; the new Logs relation and the
  retirement of Logbook.Project; the Skills-DB data-model reference; the Agent Spec, the schema
  dump, the verifier, the skill package.
- S2 — OUT: splitting Trajectory; creating a second Inbox; mass-populating Logbook.Subtype or
  Logbook.Value (7,984 rows of inference); inventing parents for rows whose parent is not
  derivable from data; changing any Key; moving any database (moving drops the integration share).
- S3 — OUT: other Life-OS databases, except the two relation-name fixes and the additive Logs
  relation.

## Assumptions (each falsifiable by the measurement pass)

| ID | Assumption | Status after measurement |
|---|---|---|
| A1 | The plan's counts are accurate | CONFIRMED — every cell of the plan's live-row table reproduced exactly (541 non-Dropped; Goal 44/Parent 42/Area 17/Cycle 33; Project 36/17/22/0/18; Campaign 30/0/28/0/0; Task 362/210/237/0/12; Content 69/8/10/0/0) |
| A2 | `Logbook.Project` holds values to copy into the new Logs relation | REFUTED — 0 of 7,984 Logbook rows carry Project. The relation is empty; nothing to migrate. |
| A3 | `Synthesis.Drives` is in use | REFUTED — 0 of 365 Synthesis rows and 0 Trajectory rows carry it. The rename has no data effect. |
| A4 | Venture-tag `System` values still need an Area backfill | REFUTED — all 47 venture-tagged rows already carry the matching Area. Nothing to backfill. |
| A5 | `Status` defaults to Active | CONFIRMED — the live field is `status.default_option = "Active"`, so a new row skips Inbox. |
| A6 | Logbook events can measure a Goal | REFUTED as stated — Logbook.Subtype is empty on all 7,984 rows, Logbook.Value is empty on all 997 Money rows, Logbook.Source is empty on all rows. Metric can name the contract; nothing can compute from it yet. |
| A7 | The 99 dropped rows without a Type are "identity and contact placeholders" | PARTLY — 22 are Profile mirrors (val-*, purpose-*, identity-*, vision-policy) and 77 are Atlas entity mirrors. Both kinds are the placeholder rule in the Trajectory description. |
| A8 | The "data model" Reference page is empty | CONFIRMED — `life-os-notion.architecture` and `life-os-notion.protocols` both have 0 blocks. |

## Literal-vs-actual divergences found

1. "The query allowance ran out partway" — that was the reporting agent's MCP allowance. This
   session uses the REST API with a paced client; the full 9,625-row workspace was read.
2. "Plan → cycle" rows: the plan calls 541 rows "live"; 141 of them are Done. "Live" here means
   non-Dropped. Every count in the plan used that definition.
3. The plan says `Status` "defaults to Active"; the API exposes it as `default_option`, not
   `default` — the same fact, found under a different field name.

## Out-of-band correction to the plan

The plan asks four questions of the user. Three are now answerable from data (Owner semantics,
forge, loose tasks); one (the Active set) is a commitment only the user can make, so it is
settled by an explicit, stated rule rather than by guesswork — see ledger unit 8.
