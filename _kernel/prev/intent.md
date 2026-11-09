# Intent Table — Life-OS Notion Re-architecture

## Deliverable
A fully operational six-database Life-OS: Profile, Trajectory, Logbook, Synthesis, Atlas (titled
"Context"), Cadence. Schema self-describing, core dialect properties populated, data migrated
from legacy values, legacy surface retired — without breaking any existing backlink.

## Constraints (ranked)
- **C1 (hard)** Additive first. No destructive action (delete property / drop DB / retire relation)
  until Phase 3 data migrations are 100% verified.
- **C2 (hard)** Never migrate thousands of rows as one API call per harness tool-call. Use a
  scripted, paced, resumable client (one tool call drives many API requests).
- **C3 (hard)** Notion rate limit ~3 req/s; honour 429 Retry-After; implement pagination
  (`start_cursor`) for every bulk read.
- **C4** Never rename a select/multi-select option in place via API (it clears row values).
  Add new options, map values, then remove legacy options.
- **C5** Preserve Page IDs of every existing row. Copy, never move, when migrating between DBs.
- **C6** Every inference-driven write must be deterministic, auditable and reported.
- **C7** Use the remote MCP URL + token supplied by the user for all Notion access.

## Scope fences
- **In**: the 6 target DBs and their rows; the legacy DBs named for archival (State, Days,
  Weeks, Months, Quarters, Years); data-source descriptions; the legacy properties/relations
  named in the plan.
- **Out**: Notes Management, People DB, the other ~80 unrelated databases in the workspace; the
  "show sub-items" UI toggle (API cannot set it); deletion of the Context twin or any archived
  row (needs user confirmation).

## Assumptions resolved from live evidence (not from the handoff text)
- **A1** The handoff's row counts are stale. Live: Logbook 7984, Trajectory 1071, Synthesis 797,
  Profile 19, Atlas 83, Cadence 70. Counts below are live-verified.
- **A2** Profile contains ONLY the 19 seeded Area rows. The 19 Values + Purpose + Identity +
  Vision rows live in **Trajectory**. Target Architecture puts them in Profile, and `Serves`
  cannot be populated otherwise → they are copied into Profile (originals kept, marked Dropped).
- **A3** The Atlas already holds counterparts for **77 of the 90** untyped Trajectory rows
  (63 Person + 14 Community, exact title match). Phase 3.3 must NOT create duplicates; it
  re-links the hierarchy and drops the Trajectory originals.
- **A4** The other **13** untyped Trajectory rows are strategy/intent items, not contacts
  (e.g. "The Platform Exists", "HoloOS: Establish Holonic Sciences as a Field"). They are not
  Atlas material; they get a Trajectory `Type`.
- **A5** Logbook has **0** `Type = Body` rows and `Subtype` is empty on all 7984 rows, so the
  sealing rule is applied by content marker (symptom / medical / therapy / physiological),
  which is the only signal present.
- **A6** Logbook `Type` has no `Work` option (only lowercase `work`, 0 rows) → `Work` is added,
  then the legacy options are removed once empty.

## Literal-vs-actual divergences
- **D1** Handoff §5.3 assumes all 90 untyped Trajectory rows are contacts → actual 77 contacts +
  13 intent rows (A3/A4).
- **D2** Handoff §5.5 "Profile Values" do not exist in Profile → A2.
- **D3** Handoff §5.1 row counts (~1850) → live 7984, of which 5794 are already-canonical
  `Activity`; the five remapped legacy types are the same live counts as the handoff.
- **D4** Handoff §6 "32 archived Metric rows in Profile" → no such rows exist (Profile has 19
  unarchived Area rows). Already resolved by a prior pass.
- **D5** Handoff §5.5 Owner rule keys off the legacy `Source Ref` prefix; 180 rows whose
  `System` is forge/campaigns/compass have an EMPTY `Key`, so a prefix-only rule would label
  them `Me`. The `System` property is used as the carrier instead (documented in the report).
