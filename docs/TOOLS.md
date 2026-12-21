---
verified: "c048419"
covers: "tools/**,bin/**"
---

# TOOLS — the distribution's own scripts, and where each one is declared

**What this repo does:** `holon` is the kernel of an agentic-OS: departments, employees,
stages, claims, grading, budgets, and a trust boundary that runs every body as a separate
user. `tools/` holds the scripts that sit *beside* the kernel — the ones an operator runs,
a schedule runs, or another tool calls.

**Why this file exists.** Measured 2026-11-12: this directory held **87** scripts and the
organization's capability registry knew about **none** of them. A capability nobody declared
is invisible to every body whose brief is assembled from the registry, so an agent that needs
a tool this repo already ships is told nothing — and writes its own. That is the exact failure
the completeness check (`[capability] roots`, lint rule `capability.undeclared`) now makes
visible, and this file is the other half of it: the human-readable index of what exists and
whether anything still consumes it.

**Re-measured 2026-12-20: 23 top-level scripts plus two packages** (`credibility/`,
`invariants/`). The 2026-11-25 cull (88 → 23) held; the phase scripts it added since are
one-shot migration/parity/cutover tools, each with a test that proves it ran.

**Two kinds of script, two different homes.**

| Kind | Declared where | Example |
|---|---|---|
| **A runtime capability** — a body or a schedule can invoke it | a **unit manifest** in `$HOLON_HOME/bylaws/units/`, as a service with `effect`, `note`, `args`, `output` and `health` | the credibility engine's four routines, declared by the `oss-growth` unit |
| **Dev tooling** — a human or a one-shot run invokes it | **this file**, one row each | a schema dumper, a migration probe |

A runtime capability that is not a unit is the failure this index exists to prevent. A dev
tool that nothing references is the failure this index exists to clean up.

**The rule for adding one.** If a body or a schedule can invoke it, it is a capability:
declare it as a unit service, and lint will check that its route resolves and that its
health probe passes. If only a human runs it, add a row here. **Do not add a script and
leave it in neither.**

## Capabilities (declared as unit services)

| Script | What it is | Declared in |
|---|---|---|
| `tools/credibility/collectors.py` | reads a criterion from its public surface, with a cache and a rate-limit fallback | the `oss-growth` unit |
| `tools/credibility/ledger.py` | the ledger's schema and its append/read shape | the `oss-growth` unit |
| `tools/credibility/measure.py` | the heartbeat: every criterion measured, the gap report and the reviewer packet written | the `oss-growth` unit |
| `tools/credibility/readiness.py` | audits each repository's contributor surface and writes the ordered fix list | the `oss-growth` unit |

## Everything else (dev tooling)

| Script | What it does | Consumed by |
|---|---|---|
| `tools/check_stream_map.py` | Re-derive the evidence-class table from the spec document and compare | `tools/evidence_classes.py` |
| `tools/derive_anchors.py` | Derive the Anchor of every live Trajectory row, and write the ones that moved | `tools/verify_trajectory.py` |
| `tools/dump_schema.py` | Import the live Life-OS schema from Notion as a scrub-safe structural reference (two artefacts, one read) | `tests/test_dump_schema.py`, `tests/test_integrity.py` |
| `tools/evidence_classes.py` | The evidence-class taxonomy (2026-11-18), as data and a few functions | `tools/check_stream_map.py` |
| `tools/lifeos_rules.py` | The rules the Life-OS tools share, in one place | the weekly rollup / money-sign / trajectory tests, `holon/planes/platform/topology_scaffold.py` |
| `tools/migrate_logbook_schema.py` | Migrate the Life-OS Logbook to the integrated property schema | `tests/test_logbook_schema_tool.py`, `tests/test_money_sign.py`, `tools/verify_trajectory.py` |
| `tools/notion_client.py` | Minimal, paced, resumable Notion API client for the Life-OS re-architecture | the Life-OS Notion tools and their tests |
| `tools/phase0_live_repair.py` | Phase-0 live repair pass over the instance (one-shot, idempotent) | `tests/test_phase0_stabilization.py` |
| `tools/phase12a_complete_v2_parity.py` | Phase-12a v2-parity completion driver (one-shot) | `tests/test_phase12a_parity_script.py` |
| `tools/phase2_migrate_topology.py` | Phase-2 topology migration driver (one-shot) | `tests/test_phase2_topology.py`, `tools/phase7_cutover_check.py`, `holon/ux/exec_views.py` |
| `tools/phase7_cutover_check.py` | Phase-7 surfaces cutover verification (one-shot) | `tests/test_phase7_surfaces_cutover.py` |
| `tools/repair_mirror_ledger.py` | Repair the Notion mirror's ledger by re-tracking from the live pages | `tests/test_repair_mirror_ledger.py` |
| `tools/step2_additive.py` | Step 2 of the Trajectory re-architecture: additive only | `tests/test_dual_pairs.py` |
| `tools/step2b_populate_writer.py` | Step 2b — carry `System` into `Writer`, and redefine `Owner`, on every row | `tools/step2_additive.py` |
| `tools/test-fast.sh` | The fast test lane (subset suite for iteration) | operator one-shot runs |
| `tools/tests_first_gate.py` | The tests-first gate (AGENTS.md law 9): a code change must arrive with its tests | CI (`.github/workflows/ci.yml`), `AGENTS.md` law 9 |
| `tools/tg_claims.py` | The claim manifest: what the Telegram surface says about itself, plus the probe that checks it | `tests/test_telegram_surface.py` |
| `tools/tg_drive.py` | The end-to-end Telegram surface driver — the oracle that drives `Bot._handle_text` like the operator does | `tests/test_telegram_surface.py`, `tools/tg_claims.py` |
| `tools/verify.py` | Phase 3 verification: re-query the live workspace and check every expectation | `AGENTS.md`, `README.md` |
| `tools/verify_trajectory.py` | Verify the five-coordinate Trajectory against the live workspace | `tests/test_dual_pairs.py`, `tests/test_money_sign.py` |
| `tools/web_console.py` | Compatibility wrapper — the console auth/session module now lives at `holon/ux/web_console.py` | the phase 7/8/12a/14 surface tests |
| `tools/weekly_dimension_rollup.py` | The weekly dimension rollup — the input to the weekly review, not the review | `tests/test_weekly_rollup.py`, `holon/planes/platform/topology_scaffold.py` |
| `tools/weekly_filing_pass.py` | The weekly filing pass over Life-OS pages | `tests/test_filing_pass.py`, `holon/planes/platform/topology_scaffold.py` |

## Invariants (bound in `docs/decisions/checks.toml`)

| Script | What it falsifies (`why` in `checks.toml`) | Bound in |
|---|---|---|
| `tools/invariants/gate-closed.sh` | nothing reaches a real person without the gate | `checks.class.gate-closed` |
| `tools/invariants/no-organism-path.sh` | no live surface names the retired organism tree | `checks.class.no-organism-path` |
| `tools/invariants/four-axes-current.py` | a superseded axis is not current again, and a ratified one is | `checks.class.four-axes-current` |
| `tools/invariants/units-answer.sh` | every capability answers its own contract | `checks.class.units-answer` |
| `tools/invariants/single-writer.sh` | one writer owns the work store, and the store is whole | `checks.class.single-writer` |
| `tools/invariants/memory-store.sh` | the memory store is whole and has one writer | `checks.class.memory-store` |
| `tools/invariants/forge-task-boundary.sh` | a forge task never crosses into the work graph | `checks.class.forge-task-boundary` |
| `tools/invariants/agent-reach.py` | every agent reach is declared and current | `checks.class.agent-reach` |
