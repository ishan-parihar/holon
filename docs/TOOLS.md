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
| `tools/weekly_filing_pass.py` | the Life-OS weekly filing pass | a unit (declared with its operator) |
| `tools/capability_health.py` | asks whether every declared route resolves on this machine — the smoke-interval form of lint's `bylaws.command` | the `platform-ops` unit |

## Everything else (dev tooling)

| Script | What it does | Referenced elsewhere |
|---|---|---|
| `tools/analyze.py` | Analyse the cached page dumps: distributions, emptiness, duplicates, trash state. | yes (10) |
| `tools/analyze_settle.py` | Measurement pass 3: the facts the settle rule and the Metric assignment need. | **no** |
| `tools/analyze_trajectory.py` | Measure the Trajectory terrain from the cached snapshot (offline, no API calls). | **no** |
| `tools/append_v2_corrections.py` | Append the grounded corrections to the v2 page, at the true end of it. | **no** |
| `tools/apply_notes_migration.py` | Apply the Notes Management -> Synthesis fix: content first, then the duplicates. | yes (2) |
| `tools/audit_databases.py` | Ground-truth audit of every Life-OS database in the workspace. | **no** |
| `tools/audit_review.py` | Audit the reviewer's claims against the live workspace. | **no** |
| `tools/blocks.py` | Print the block tree of a page (toggles, headings, child databases). | yes (57) |
| `tools/check_lifeos_in_browser.py` | Check the Life-OS workspace in the signed-in browser: do the pages and | **no** |
| `tools/clean_created_rows.py` | Clean up the rows the buggy re-run created, and finish the migration. | **no** |
| `tools/connect_v2_page.py` | Connect the LifeOS integration to the v2 page so the API can edit it. | **no** |
| `tools/content_to_body.py` | Move Logbook.Content and Trajectory.Description into the page bodies, then | yes (3) |
| `tools/create_agent_spec.py` | Create the Life-OS Agent Spec page and fill it with the shared dialect. | **no** |
| `tools/create_profile.py` | Create the Profile rows that the Target Architecture requires. | **no** |
| `tools/create_skills_db.py` | Create the Life-OS Skills database and seed it with the workspace's protocols. | **no** |
| `tools/derive_anchors.py` | Derive the Anchor of every live Trajectory row, and write the ones that moved. | yes (2) |
| `tools/drop_property_guarded.py` | Guarded property deletion. | **no** |
| `tools/dump_rows.py` | Full paginated dump of a data source into a JSONL cache. | **no** |
| `tools/dump_schema.py` | Dump the live Life-OS schema as the ground-truth reference. | **no** |
| `tools/dump_schemas.py` | Dump the live schema of every Life-OS relevant data source and its parent database. | **no** |
| `tools/dump_v2_damage.py` | Dump the full text of every block the typing touched, so each can be restored. | **no** |
| `tools/evidence2.py` | Second-pass evidence: content emptiness, keyword signals, full Atlas candidate list. | **no** |
| `tools/evidence3.py` | Third-pass: verify Atlas/Trajectory counterpart mapping and scan every relation. | **no** |
| `tools/evidence4.py` | Fourth-pass: semantics needed to finalise the mapping tables. | yes (2) |
| `tools/find_v2_controls.py` | Find the controls on the v2 page: the page menu, and any Connections entry. | **no** |
| `tools/finish_notes_writes.py` | Finish the 21 body writes the interrupted run left open. | **no** |
| `tools/fix_views.py` | Audit and repair every Life-OS view filter that references a retired value. | **no** |
| `tools/inspect_v2_page.py` | Map the v2 page's DOM so a repair can target the exact blocks. | **no** |
| `tools/investigate.py` | Focused investigation of open questions, with compact output. | yes (2) |
| `tools/investigate_notes_migration.py` | Investigate the Notes Management -> Synthesis move that copied titles but not content. | **no** |
| `tools/lifeos_rules.py` | The rules the Life-OS tools share, in one place. | yes (3) |
| `tools/link_skill_bundle.py` | Represent the local `life-os-notion` bundle as rows in the Skills database. | **no** |
| `tools/measure_round1_gaps.py` | Measure the live Life-OS state for the gaps the context-pack round named. | yes (1) |
| `tools/measure_round1_gaps2.py` | The second measurement: the vocabularies, and the cross-tab that is not tautological. | **no** |
| `tools/migrate.py` | Life-OS Phase 3 migration engine. | yes (44) |
| `tools/migrate_logbook_schema.py` | Migrate the Life-OS Logbook to the integrated property schema. | yes (1) |
| `tools/notion_client.py` | Minimal, paced, resumable Notion API client for the Life-OS re-architecture. | yes (60) |
| `tools/phase4.py` | Phase 4 - retirements and cleanup. | **no** |
| `tools/phaseAB_describe_charter.py` | Phase A2 + Phase B — finish the additive schema, then map the 13 Areas. | **no** |
| `tools/phaseA_additive.py` | Phase A of the five-coordinate model: additive and reversible. | **no** |
| `tools/phaseC2_area_money.py` | Phase C2 — the Area inheritance that failed, and the Logbook money spine. | **no** |
| `tools/phaseC_migrate.py` | Phase C — the migration to the five-coordinate model. | **no** |
| `tools/phaseD_views.py` | Phase D — the views, so the human sees what the agents see. | **no** |
| `tools/phaseE_fix.py` | Phase E — the three things the verifier found, and the second Anchor pass. | **no** |
| `tools/phaseF_publish.py` | Phase F — the protocols, the skill package and the spec page. | **no** |
| `tools/plan_notes_migration.py` | Build the exact fix plan for the Notes Management -> Synthesis content gap. | **no** |
| `tools/probe_trajectory.py` | Probe the live Trajectory terrain (read-only). | **no** |
| `tools/publish_docs.py` | Publish the re-architecture: the Agent Spec, the five empty skill bodies, the | **no** |
| `tools/read_notion_page.py` | Read a Notion page through the user's signed-in BrowserOS neo browser. | **no** |
| `tools/refresh_proposal.py` | Regenerate the parent-proposal section of the spec page from live data. | **no** |
| `tools/rename_area_twins.py` | Retire the three ambiguous Profile property names that carry the Area dimension. | **no** |
| `tools/repair_v2_cells.py` | Repair the four table cells the typing touched. | **no** |
| `tools/repair_v2_page.py` | Repair the v2 page: undo the edits that landed in the wrong place. | **no** |
| `tools/restore_area.py` | Restore the Area relations that Phase 4's property drops removed. | yes (2) |
| `tools/restore_synth_status.py` | Restore the Synthesis Status values that the option rename reset. | **no** |
| `tools/restore_v2_cells.py` | Restore the three table cells to their original text. | **no** |
| `tools/restore_v2_version.py` | Restore the v2 page to its pre-edit version. | **no** |
| `tools/schema_ops.py` | Schema and structural operations for the Life-OS re-architecture. | yes (1) |
| `tools/stage_library_sync.py` | The canonical stage library: KosmOS corpus → the Life-OS (Notion). | yes (2) |
| `tools/step1_text.py` | Step 1 of the Trajectory re-architecture: text and defaults only. | **no** |
| `tools/step2_additive.py` | Step 2 of the Trajectory re-architecture: additive only. | yes (1) |
| `tools/step2_axis_spine.py` | Step 2 — the five axis Goals, and the additive Trajectory schema that holds them. | **no** |
| `tools/step2b_populate_writer.py` | Step 2b — carry `System` into `Writer`, and redefine `Owner`, on every row. | yes (1) |
| `tools/step3_data.py` | Step 3 of the Trajectory re-architecture: the data moves. | **no** |
| `tools/step4_removals.py` | Step 4 of the Trajectory re-architecture: the removals, one guarded call each. | **no** |
| `tools/step5a_gaps.py` | Step 5a — the three gaps the verification found, plus the two dead relation columns. | **no** |
| `tools/sweep_v2_cells.py` | Repair the four v2 table cells by sweeping the stray characters out. | **no** |
| `tools/update_protocols.py` | Bring the four Trajectory protocols in line with the re-architecture. | **no** |
| `tools/v2_archive_legacy.py` | Park the three legacy databases under the Archive page. | **no** |
| `tools/v2_areas.py` | Create the Areas database and move the Area dimension out of Profile. | yes (2) |
| `tools/v2_evidence.py` | Measure the live facts the v2 re-architecture decisions hinge on. | **no** |
| `tools/v2_finish_moves.py` | The remaining v2 moves that are small and approved. | **no** |
| `tools/v2_phase_b.py` | v2 Phase B - the schema changes, then the value changes they enable. | yes (1) |
| `tools/v2_views.py` | Repair the Life-OS views that the schema changes broke. | **no** |
| `tools/v2_views_finish.py` | Finish the view work: rename the views whose names point at retired options, | **no** |
| `tools/verify.py` | Phase 3 verification: re-query the live workspace and check every expectation. | yes (136) |
| `tools/verify_final.py` | Final verification of the Life-OS workspace - the v2 architecture. | yes (1) |
| `tools/verify_notes_migration.py` | Verify the Notes Management -> Synthesis fix: content moved, duplicates gone. | **no** |
| `tools/verify_stage_library.py` | Verify the Notion stage library against the KosmOS corpus. | yes (1) |
| `tools/verify_trajectory.py` | Verify the five-coordinate Trajectory against the live workspace. | yes (2) |
| `tools/weekly_dimension_rollup.py` | The weekly dimension rollup — the input to the weekly review, not the review. | yes (1) |

**Count:** 87 scripts; 30 referenced elsewhere; 57 referenced nowhere.

**The unreferenced ones are candidates for deletion** — not automatically dead, because a
one-shot script has one caller and that caller is a human. They are listed so the next
reader knows they exist and nobody re-writes them.

## How this file is kept honest

- `lint` rule `capability.undeclared` finds an executable in a declared capability root that
  no unit offers. A runtime capability that slips out of a manifest is caught.
- `tools/capability_health.py` asks the same question on the fleet's smoke interval, so a
  route that stopped resolving is named in the capability block before a body spends a
  session discovering it by failing.
- The reference counts in the table above are a **snapshot**, not a live check: they were
  measured on 2026-11-12 by grepping the tree for each script's stem. A script's row is
  updated when its status changes, and the counts are re-measured when this file is
  touched.
