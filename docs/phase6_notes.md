# Phase 6 Notes — Boardroom Pack, Directory Janitor, Cold-Start Briefs & Multi-Harness Shims

This document records the Phase 6 implementation of Holon's immutable Boardroom Pack engine,
manifest-enforced reversible Directory Janitor, unified cold-start context brief compiler,
dynamic multi-harness adapter probe and shim installer, control-plane config validators, and
cycle coordinator.

Branch: `arch/phase6-board-janitor-harnesses` (from `arch/phase5-evolution-engine` @ `d80d2c7`)

## Summary of Deliverables

1. **Boardroom Pack Engine (`holon/planes/governance/board.py`)**
   - Compiles immutable weekly snapshots under `$HOLON_HOME/holding/board/packs/<BP-YYYY-WNN>/`
     (auto-suffixing `-02`, `-03` when the same week already exists; never overwrites prior packs).
   - Writes `BOARD_PACK.md` (strictly `<= budget_chars`, default `24,000`), `board_pack.json`
     (structured Phase 7 dashboard payload), and 5 `evidence/*.json` files (`gap_report.json`,
     `gate_queue.json`, `immune_clusters.json`, `autonomy_leverage.json`, `kernel_mutations.json`).
   - Renders 6 executive sections: Delta & SLO Scorecard, Holding Objective Tree R/A/G Status,
     Alignment & Gap Matrix (including Phase 4 contract audit), Human-Gated Decision Queue
     (`D-01`, `D-02`, ...), Autonomous Changes FYI, and Cross-Venture Leverage / Shared-Service ROI.
   - `render_boardroom_prompt(pack_dir)` compiles the cold-start Boardroom session prompt combining
     `BOARD_PACK.md`, prior `BOARD_MINUTES.md` tail, and explicit decision commands.
   - `record_board_decision(...)` enforces `actor_altitude in ("chair", "board")`, accepts
     `approve | defer | reject | amend`, resolves linked `board_gate_requests` rows, transitions
     approved `draft`/`proposed` objective frontmatter `state` to `"approved"` (leaving deferred
     or rejected files untouched), appends hash-chained records to `decisions.jsonl`, and updates
     `BOARD_MINUTES.md`.
   - CLI: `holon board pack`, `holon board list`, `holon board show`, `holon board prompt`,
     `holon board decide`.

2. **Manifest-Enforced Directory Janitor (`holon/planes/platform/janitor.py`)**
   - Detects 6 deterministic drift classes across `holding/`, `ventures/*`, `services/*`, and
     `plugins/*`: `STRAY_TMP_OR_BAK`, `MISPLACED_DOC`, `OVERSIZED_TRACKED_MEDIA`,
     `STRAY_PROCESS_ARTIFACT`, `EMPTY_DIR` / `BROKEN_SYMLINK`, and `SECRET_IN_REPO` (alert-only).
   - Protects `.git/`, `external_actions.contract.toml`, `genome.toml`, `venture.toml`,
     `service.toml`, `holding.toml`, `holon.plugin.toml`, `AGENTS.md`, `CLAUDE.md`, `objectives/`,
     `adrs/`, `guards/`, canonical empty layout dirs, and secrets.
   - Runs a repo text reference-safety scan before marking files movable (`blocked_referenced=True`
     blocks moves so imports and process entries never break).
   - Strictly dry-run by default; `--apply` quarantines reversibly into `var/media/<slug>/` or
     `var/quarantine/janitor/<batch_id>/` and records SHA-256 checksums in `janitor_moves.jsonl`.
   - `rollback_janitor_batch(home, batch_id)` restores quarantined items and verifies SHA-256.
   - CLI: `holon janitor scan`, `holon janitor apply`, `holon janitor rollback`.

3. **Unified Cold-Start Context Compiler (`holon/capabilities/brief.py`)**
   - `detect_altitude_from_cwd(home, cwd)` resolves `board`, `ceo`, `hod`, and `emp` scopes
     deterministically from directory paths under `$HOLON_HOME`.
   - `compile_brief(...)` renders 5 priority-ordered sections strictly within `budget_chars`
     (default `16,000`): Role Charter & Authority, Objective Compass (`render_objective_compass`),
     Existing Infrastructure Inventory (anti-duplication shield), Canonical Write Paths, and Live
     Operational Delta. Verbose tails trim first so authority, objectives, inventory, and write
     paths survive tight budgets.
   - CLI: `holon brief`.

4. **Dynamic Multi-Harness Probe & Thin Instruction Shims (`holon/planes/platform/harnesses.py`)**
   - Discovers adapters dynamically from `adapters/*/driver.toml` so zero harness names are
     hardcoded inside `holon/` (preserving Law 2).
   - Added minimal adapter descriptors under `adapters/codex/`, `adapters/devin/`, and dormant
     drop-in `adapters/antigravity/` (`dormant = true`).
   - Updated `adapters/hermes/` (`boardroom_capable = true` + Boardroom integration docs loading
     `BOARD_PACK.md`).
   - `probe_harnesses()` performs read-only `shutil.which` + bounded `--version` probes without
     reading credentials, surfacing `memory_isolated=false` drivers honestly and handling dormant
     adapters gracefully.
   - `render_harness_shims(...)` idempotently writes marker-wrapped `AGENTS.md` and delegating
     `CLAUDE.md` blocks while preserving custom human edits outside generated markers.
   - CLI: `holon harness status`, `holon harness install-shims`.

5. **Control-Plane Config & Cycle Coordinator**
   - `holon/planes/platform/control_config.py` validates optional `[immune]`, `[evolution]`,
     `[janitor]`, and `[board]` TOML sections (backwards-compatible when omitted).
   - `holon/planes/evolution/cycle.py` provides `run_control_plane_cycle(...)` composing immune
     incidents, evolution triggers, anti-starvation lane quotas, kernel-gate status, and
     Board pack freshness without disturbing legacy tick dispatch.

## Default Control-Plane TOML Settings

```toml
[immune]
base_cooldown_h = 6.0
max_cooldown_h = 168.0
operational_min_pct = 60
immune_max_pct = 25
evolution_min_pct = 15

[evolution]
emp_ops_n = 5
emp_fail_streak = 2
emp_cooldown_m = 15
hod_emp_evolutions_n = 5
hod_ops_n = 25
hod_cooldown_h = 6
ceo_hod_audits_n = 6
ceo_ops_n = 100
ceo_cooldown_h = 24
staleness_days = 7

[janitor]
enabled = true
max_git_blob_mb = 5.0
quarantine_retention_days = 30
auto_apply = false

[board]
budget_chars = 24000
freshness_days = 7
default_cadence = "weekly"
```

## Phase 7 Handoff Notes

- Mount `board_pack.json` and `evidence/*.json` directly into `adapters/web/holon_web.py` for
  the Executive Dashboard, Autonomy Leverage meter, and Decision Queue UI.
- Wire `run_control_plane_cycle(...)` into the live heartbeat loop during supervised cutover.
- Wire `[immune]`, `[evolution]`, `[janitor]`, and `[board]` keys into `holon.toml` strict schema
  docs (`docs/BYLAWS.md` §6) once cutover is approved.
- Note: `docs/ARCHITECTURE.md` and `docs/TOOLS.md` still carry pre-existing `genome.W401`
  review-stamp warnings.
