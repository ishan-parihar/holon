# Phase 2 Notes — `project-genome` Federation & Multi-Repo Holding/Venture Topology

## 1. Upstream `project-genome` Additive Changes (`arch/phase2-federation`)

All changes preserve 100% backwards compatibility with existing `genome.toml` files, bare entity IDs, CLI flags, and `.genome/index.db` schemas:

- **SQLite durability (`src/18b_index.py`):** Added `PRAGMA synchronous=FULL` alongside `journal_mode=WAL` and `busy_timeout=30000`.
- **Declarative cross-field rules (`src/18a_kinds.py`):** Added optional `[[kinds.<k>.rules]]` (`code`, `message`, `severity`, `if_present`, `if_empty`, `if_state_in`, `if_eq`, `then_present`, `then_non_empty`, `then_enum`). `E512` (`next_rung` requires `axis`) is now expressed declaratively in `genome/blueprints/goal-pipeline.toml` and `genome/kinds/010-goal-pipeline.toml`.
- **Opt-in namespaced cross-repo entity refs (`src/01_constants.py`, `src/18a_kinds.py`):** Added `[relations] external_ns` / `external`, per-relation `external_ns` / `external`, and `[federation] allow_external_refs`. Bare IDs and non-opted-in repos retain strict `E505`/`E506` local validation.
- **Read-only federation API (`project_genome/federation.py`):** Added stdlib-only `open_index_ro(repo_root)` (URI `mode=ro`) and `federate_graph(repo_map)` returning qualified IDs, cross-repo edges, dangling refs, reverse dependencies, and orphans without writing to any repo.
- **Re-vendor into `holon`:** `holon/vendor/genome.py` updated byte-identically from upstream `scripts/genome` (`2026.12.19-1`, SHA-256 `c1022ec2d8ed64932ce3967036e36c9f5e68860928ffbef8abb95c78f34c2db6`). F1 rules (`W00A/W00B`, `W006` date strip) are upstream and `E512` is declarative in TOML — **zero local Python forks remain in `holon/vendor/genome.py`**.

## 2. Multi-Repo Workspace Layout & Core Modules

- `holon/core/topology.py` (L0): Canonical `TopologyPaths` resolver (`holding/`, `ventures/<slug>/`, `services/<slug>/`, `plugins/<slug>/`, `var/db/`, `var/media/`, `var/backups/`, `archive/`), `layout_mode(home)` (`"multi_repo"` vs `"legacy_single"`), and `resolve_goal_pipeline_dir()`.
- `holon/core/shards.py` (L0): `ShardRouter` opening `holding.db`, `venture_db(slug)`, `service_db(slug)`, `telemetry_db`, and `memory_db(scope)` with `WAL + synchronous=FULL + busy_timeout=30000` and `assert_isolated()` guard.
- `holon/planes/platform/git_sync.py` (L3): Per-repo Git sync with secret-scrub blocking and `max_git_blob_mb` (default `5 MB`) refusal, plus disk-gated online SQLite `.backup()` shard checkpointing with retention pruning.
- `holon/planes/platform/topology_scaffold.py` (L3): Canonical TOML/`.gitignore` templates, fail-closed `external_actions.contract.toml` (`signed = false`), shared-service `service.toml` feed validator, isolated per-venture consumer offsets, and unified `lifeos` `holon.plugin.toml` template.
- `holon/cli/workspace.py` (L4): `holon workspace init`, `holon workspace status`, `holon workspace new-venture`, `holon workspace new-service`, `holon workspace sync`, `holon workspace backup`.
- `holon/capabilities/kb.py`: Added stdlib-only `open_index_ro()` and `federate_workspace_graphs()`.

## 3. Cutover Runbook (Side-by-Side Recommended)

1. Free disk space on `$HOLON_HOME` so free disk is comfortably above `15%`.
2. Dry-run migration (read-only):
   ```sh
   python3 tools/phase2_migrate_topology.py --home ~/holon --kernel-repo .
   ```
3. Stage into a side-by-side root:
   ```sh
   python3 tools/phase2_migrate_topology.py --home ~/holon --kernel-repo . --target ~/holon-v2 --apply
   ```
4. Verify `~/holon-v2`:
   - `python3 -m holon --home ~/holon-v2 workspace status`
   - `python3 tools/invariants/four-axes-current.py --goal-pipeline ~/holon-v2/holding/goal-pipeline`
   - Inspect `~/holon-v2/holding/board/packs/phase2_migration_manifest.json` for quarantined media and skipped secrets.
5. Swap `$HOLON_HOME` only after Phase 2 verification and restart systemd units.

## 4. Post-Cutover Removal Targets (NOT deleted in Phase 2)

Remove from `holon` only after live cutover is verified and running from `holding/goal-pipeline/` and `plugins/lifeos/`:

- `goal-pipeline/` (staged copy lands at `$HOLON_HOME/holding/goal-pipeline/`)
- `scripts/lifeos_{act,capture,report,review}.py`
- `tools/{lifeos_rules,notion_client,weekly_dimension_rollup,weekly_filing_pass,migrate_logbook_schema}.py`
- Legacy absorbed DB departments (`ops`, `platform-ops`, `tools` -> `holon.planes.{immune,platform,registry}`)
