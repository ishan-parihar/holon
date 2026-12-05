---
verified: "70b95dfc45c4572cb8a66610a2905628fd334305"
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

**Measured 2026-11-25: 88 top-level scripts became 23.** 65 were named by nothing but this file
and a dated design record -- no test, no unit, no CI job, no adapter, no other tool. A script
nothing consumes is a script nobody can tell is broken, which is the failure this index exists
to clean up; they are deleted rather than listed. `.audit-tmp/` (17 scratch outputs) went with
them. The rule below is how the next one is decided.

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
| `tools/analyze.py` | Analyse the cached page dumps: distributions, emptiness, duplicates, trash state | `holon/capabilities/dream.py`, the operant installer |
| `tools/apply_notes_migration.py` | Apply the Notes Management -> Synthesis fix: content first, then the duplicates | **nothing left** (its two callers were deleted with it) |
| `tools/blocks.py` | Print the block tree of a page (toggles, headings, child databases) | `AGENTS.md`, the deepseek-harness installer |
| `tools/check_stream_map.py` | Re-derive the evidence-class table from the spec document and compare | `tools/evidence_classes.py` |
| `tools/content_to_body.py` | Move Logbook.Content and Trajectory.Description into the page bodies, then | `tools/verify_final.py` |
| `tools/derive_anchors.py` | Derive the Anchor of every live Trajectory row, and write the ones that moved | `tools/verify_trajectory.py` |
| `tools/evidence_classes.py` | The evidence-class taxonomy (2026-11-18), as data and a few functions | `tools/check_stream_map.py`, `tools/lifeos_rules.py` |
| `tools/investigate.py` | Focused investigation of open questions, with compact output | the kernel and the planner skill's brief |
| `tools/lifeos_rules.py` | The rules the Life-OS tools share, in one place | `tools/evidence_classes.py`, the money-sign test |
| `tools/migrate.py` | Life-OS Phase 3 migration engine | `TODO.md`, `eval/recall_eval.py` |
| `tools/migrate_logbook_schema.py` | Migrate the Life-OS Logbook to the integrated property schema | the logbook schema tool test |
| `tools/notion_client.py` | Minimal, paced, resumable Notion API client for the Life-OS re-architecture | the dual-pairs test |
| `tools/schema_ops.py` | Schema and structural operations for the Life-OS re-architecture | **nothing left** (its only caller was deleted with it) |
| `tools/stage_library_sync.py` | The canonical stage library: KosmOS corpus → the Life-OS (Notion) | **nothing left** (its only caller was deleted with it) |
| `tools/step2_additive.py` | Step 2 of the Trajectory re-architecture: additive only | the dual-pairs test |
| `tools/step2b_populate_writer.py` | Step 2b — carry `System` into `Writer`, and redefine `Owner`, on every row | `tools/step2_additive.py` |
| `tools/tests_first_gate.py` | The tests-first gate (AGENTS.md law 9): a code change must arrive with its tests | CI (`.github/workflows/ci.yml`), `AGENTS.md` law 9 |
| `tools/v2_phase_b.py` | v2 Phase B - the schema changes, then the value changes they enable | **nothing left** (its only caller was deleted with it) |
| `tools/verify.py` | Phase 3 verification: re-query the live workspace and check every expectation | `AGENTS.md`, `README.md` |
| `tools/verify_final.py` | Final verification of the Life-OS workspace - the v2 architecture | **nothing left** (its only caller was deleted with it) |
| `tools/verify_trajectory.py` | Verify the five-coordinate Trajectory against the live workspace | the dual-pairs and money-sign tests |
| `tools/weekly_dimension_rollup.py` | The weekly dimension rollup — the input to the weekly review, not the review | the weekly rollup test |

## Invariants (bound in `docs/decisions/checks.toml`)

| Script | What it falsifies | Bound in |
| `tools/credibility/__init__.py` | The credibility engine: measure what is already true, and earn the rest | — |
| `tools/credibility/collectors.py` | Collectors: the only path by which a number enters the goal ledger | — |
| `tools/credibility/ledger.py` | The goal ledger: a declared threshold, a measured value, and the honest gap | — |
| `tools/credibility/measure.py` | `measure.py` — the engine's heartbeat: read every criterion, write the ledger | — |
| `tools/credibility/readiness.py` | The readiness pass: the surface a stranger lands on, audited repository by repository | — |
| `tools/invariants/agent-reach.py` | The isolation boundary's reach still holds, verified AS THE AGENT USER | — |
| `tools/invariants/four-axes-current.py` | AD-006's falsifier: the axis model is four axes, and the old five stay retired | — |
