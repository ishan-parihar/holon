# Phase 8 — Red-Team Runtime Wiring Audit & Consolidation Census

Date: 2026-12-20  
Branch: `arch/phase8-redteam-hardening` (from `arch/phase7-surfaces-cutover` @ `7ea5203`)  
Scope: Strictly read-only forensic inspection of live runtime wiring across Phases 0–7 BEFORE applying Phase 8 fixes. Zero mutations made to `~/holon/`, live systemd units, `~/holon/backups/`, or `project-genome`.

---

## 1. Executive Summary — 7-Seam Wiring Verdicts

| # | Seam | Verdict | Bottom Line |
|---|---|---|---|
| 1 | Multi-shard `Kernel` / `supervisor` routing | **`[SIDECAR]`** | `Kernel` and `supervisor` open **only** legacy `execution/runtime/work.db`. `holon.core.shards` and `holon.core.topology.layout_mode` have **zero callers** anywhere in `holon/execution/`. |
| 2 | Objective compass & `objective_id` | **`[PARTIAL]`** | `holon/capabilities/brief.py:252` (`holon brief`) renders `render_objective_compass`, but `holon/capabilities/context.py` (`compile_context`, used by every real agent stage run) **never calls it**. `Work._add_work` (`holon/execution/work.py:377-416`) stores `objective_id` as an unchecked FK column and never invokes `holon/graph/task_link.py:66`. |
| 3 | `contract_scoped` enforcement | **`[SIDECAR]`** | `holon/execution/autonomy.py:42` defines `is_contract_scoped`, and `holon/planes/governance/` implements `authorize_action`, `verify_external_action`, and `board_gate_requests` — **zero callers** exist in `holon/execution/` (`claim`, `run_script`, `submit`, `approve`). Only `holon permit status` / `audit` CLI and `board.py` read them. |
| 4 | Immune & `60/25/15` lane quota enforcement | **`[SIDECAR]`** | `holon/planes/immune/incidents.py` (`record_failure`) and `lane_quota.py` (`allocate_slots`) are **never called** by `kernel_housekeeping.py:2217-2258` or `kernel_dispatch.py`. Failures still mint legacy `Incident:` tasks in `work.db` (deduped only by Phase 0 cooldown, not `immune_incidents`). |
| 5 | Closed-loop N-ops evolution & CEO Constitutional Gate | **`[PARTIAL]`** | `holon/cli/supervisor.py:177-190` wires opt-in `[control_plane] enabled = true` to `run_control_plane_cycle(..., readonly=True)` (`holon/planes/evolution/cycle.py:68`). It **only computes a snapshot event** in `self.events` (`holon/execution/supervisor.py:904-909`); it never enqueues evolution runs, never writes `evolution_ledger`, never triggers crystallization replays, and never invokes `constitutional_gate.prepare_worktree`. |
| 6 | Upward `HOLON_HOME` resolution from nested repos | **`[BROKEN]`** | `bin/holon:22-24` checks only `$HOLON_HOME` then `$HOME/holon/holon.toml`. `holon/core/paths.py:48-61` raises `HomeNotSet` when `HOLON_HOME` is unset. Running inside `~/holon-v2/ventures/<slug>/` without exporting `HOLON_HOME` either hits the **wrong** legacy `~/holon` instance or crashes. |
| 7 | Redundancy, fragmentation & consolidation census | **`[PARTIAL]`** | Legacy artifacts remain intentionally staged side-by-side (`goal-pipeline/`, `scripts/lifeos_*`, `tools/lifeos_*`, `010-goal-pipeline.toml`, `SEND*.log`, stray `~/holon/execution/work.db` 0 B & `runtime/memory.db` 4 KB, `adapters/web/` wrapper bug). |

> **Verdict on Phase 8B:** **YES — a focused Phase 8B runtime-wiring sprint IS required before merging `arch/phase0..8` to `main` as an active v2 OS.** While Phases 0–7 built clean, well-tested, acyclic libraries and CLI/Web/Telegram surfaces (and Phase 8 closes the 699-test regressions + Seams 2a and 6), Seams 1, 3, 4, and 5 are currently **read-only sidecars** rather than enforced runtime execution paths. Merging to `main` without Phase 8B would ship working commands and dashboards over a legacy single-DB kernel that does not yet enforce `contract_scoped`, `immune_incidents`, `60/25/15` lane quotas, or closed-loop evolution.

---

## 2. Detailed Seam Citations

### Seam 1 — Multi-Shard `Kernel` / `supervisor` Routing: `[SIDECAR]`
- `grep -rn "holding_db\|venture_db\|shards\|layout_mode\|multi_repo" holon/execution/ holon/core/paths.py` returns **0 matches**.
- `holon/core/paths.py:72-76`: `Home.work_db` always returns `self.runtime_dir / "work.db"` (`execution/runtime/work.db`).
- `holon/execution/supervisor.py:772-910`: ticks a single `tick_fn=k.tick` against one `Kernel` bound to one `Home.work_db`.
- `holon/core/shards.py` and `holon/core/topology.py` are used by Phase 2–7 tooling (`workspace`, `board`, `janitor`, `exec_views`, `cycle.py`, `phase2_migrate_topology.py`), not by `Kernel` or `Supervisor`.

### Seam 2 — Objective Compass & `objective_id`: `[PARTIAL]` (Compass fixed in Phase 8)
- `holon/capabilities/brief.py:252` invokes `context_inject.render_objective_compass(...)` for explicit `holon brief` runs.
- `holon/capabilities/context.py` (`compile_context`, line 364): **zero calls** to `render_objective_compass` before Phase 8. *(Phase 8 Part 3 wires this opt-in for `multi_repo` homes with a tight budget cap.)*
- `holon/execution/work.py:377-416` (`_add_work`): accepts `objective_id=None`, inherits from parent if absent, writes directly to `tasks.objective_id`. **Never calls** `holon/graph/task_link.py:66` (`validate_task_binding`).
- `holon/execution/kernel_operations.py:333,497,576,580`: threads `objective_id` as an opaque string with no graph check.

### Seam 3 — `contract_scoped` Enforcement: `[SIDECAR]`
- `holon/execution/autonomy.py:36-44`: defines `"contract_scoped"` preset and `is_contract_scoped(config, dept_slug)`.
- `grep -rn "contract_scoped\|authorize_action\|verify_external_action\|board_gate_requests" holon/execution/`: **zero matches** outside `autonomy.py`.
- Neither `holon/execution/kernel_lifecycle.py:91` (`claim`), `kernel_lifecycle.py:716` (`submit`), `kernel_authority.py:360` (`approve`), nor `kernel_operations.py:769` (`run_script`) calls `authorize_action`, `verify_external_action`, or `gate_queue.enqueue_request`.
- Note: `holon/planes/governance/` is **L3** and `holon/execution/` is **L2** — wiring L2 runtime enforcement MUST invert via `holon/core/runtime_hooks.py` (just like `registry.consolidate` and channel hooks) to preserve the acyclic DAG!

### Seam 4 — Immune & `60/25/15` Lane Quota Enforcement: `[SIDECAR]`
- `holon/execution/kernel_housekeeping.py:2217-2258`: queries `runs`/`tasks` in `work.db`, deduplicates via `self._incident_open(title)` (plus Phase 0 cause-key cooldown), and calls `self._incident(...)` to mint `tasks` rows inside `work.db`. **Never writes to** `holon.planes.immune.incidents` (`immune_incidents`).
- `holon/planes/immune/incidents.py:216` (`record_failure`): zero callers in `holon/execution/`. (Hits in `holon/capabilities/decisions.py:252,256` are `self.circuit.record_failure`, a completely different circuit-breaker table.)
- `holon/planes/immune/lane_quota.py:42` (`allocate_slots`): called **only** in `holon/planes/evolution/cycle.py:139` for reporting; `holon/execution/kernel_dispatch.py` never reads lane quotas.
- `holon/execution/supervisor.py:904-909`: calls `control_plane_fn()` only when `[control_plane] enabled = true`, stores the returned dict inside `self.events`, and discards it on exit.

### Seam 5 — Closed-Loop N-Ops Evolution & CEO Constitutional Gate: `[PARTIAL]`
- `holon/cli/supervisor.py:177-182`: passes `run_control_plane_cycle(k.home.root, config_raw=k.config, readonly=True)`.
- `holon/planes/evolution/cycle.py:68-181`: pure read-only evaluator returning `{demand, allocation, immune, evolution.due, kernel_gate, board_pack, ok}`.
- `holon/planes/evolution/scheduler.py:524` (`evaluate_due`): callers are `cycle.py`, `brief.py`, `cli/evolve.py`, and `ux/exec_views.py` — **no runtime caller** calls `record_op`, `record_sub_review`, or `record_review_completed` during live task completion!
- `holon/planes/evolution/constitutional_gate.py:192,253` (`prepare_worktree`, `run_constitutional_checks`): **zero callers** outside `planes/evolution/__init__.py` and tests.

### Seam 6 — Upward `HOLON_HOME` Resolution: `[BROKEN]` (Fixed in Phase 8)
- `bin/holon:22-24`: only falls back to `$HOME/holon/holon.toml`, ignoring any enclosing v2 root (`~/holon-v2/ventures/<slug>/`).
- `holon/core/paths.py:48-50`: `Home.resolve` raises `HomeNotSet` whenever `explicit` and `$HOLON_HOME` are both unset.
- *(Phase 8 Part 3 implements safe upward discovery of an enclosing root containing `holon.toml` + a v2 marker dir `holding/`, `ventures/`, `services/`, or `plugins/` in both `holon/core/paths.py` and `bin/holon` while keeping explicit `--home`, exported `$HOLON_HOME`, and `$HOME/holon` fallback precedence intact.)*

### Seam 7 — Redundancy, Fragmentation & Consolidation Census

| Path / Artifact | Status | Classification | Rationale / Notes |
|---|---|---|---|
| `goal-pipeline/` | Tracked in repo | **`PURGE_POST_CUTOVER`** | Keep until live `~/holon/holding/goal-pipeline/` parity is verified; `four-axes-current.py` already prefers `$HOLON_HOME/holding/goal-pipeline/`. |
| `genome/kinds/010-goal-pipeline.toml` | Byte-identical (18,533 B) to `genome/blueprints/goal-pipeline.toml` | **`CONSOLIDATE`** | Referenced by historical design records; replace with symlink or single source after cutover (keep during Phase 8 to preserve doc refs). |
| `scripts/lifeos_{act,capture,report,review}.py` | Tracked in repo | **`PURGE_POST_CUTOVER`** | Copied into `plugins/lifeos/` staging bundle by `phase2_migrate_topology.py`; remove from kernel repo only after live cutover. |
| `tools/{lifeos_rules,migrate_logbook_schema,notion_client,weekly_dimension_rollup,weekly_filing_pass}.py` | Tracked in repo | **`PURGE_POST_CUTOVER`** | Same as above — unified into `plugins/lifeos/` after cutover. |
| `tools/web_console.py` | Thin compat wrapper (27 LOC) | **`KEEP`** | Phase 8 fixes missing `_instance_web_config` re-export; still imported by `adapters/web/holon_web.py` and tests. |
| `adapters/deepseek-harness/` | Installed driver + installer (legacy `dashboard/` already removed in Phase 0) | **`KEEP`** (fix `README.md:117` stale prose) | Active driver; Phase 1 fixed session `EACCES` mkdir path. |
| `adapters/operant/` | Installed driver + installer (`memory_isolated = false`) | **`KEEP`** | Honest non-isolation flag set; Phase 8 fixes `OPERANT_SESSION_ID` test contract while keeping `memory_isolated = false`. |
| `adapters/zeroclaw/` | Installed driver + installer | **`KEEP`** | Validated adapter; dormant/optional depending on host. |
| `adapters/{antigravity,codex,devin}/` | Phase 6–7 driver specs | **`KEEP`** | Phase 8 updates `drivers.py` schema and `README.md`/tests from 6 → 9 adapters. |
| `research/audits/**/SEND*.log` (35 files) | Tracked audit logs | **`QUARANTINE`** | Historical audit transport logs; archive/stop tracking post-cutover to keep repo lean. |
| `~/holon/execution/work.db` (0 B) | Stray empty file on live host | **`QUARANTINE`** | Zero-byte shadow next to real `execution/runtime/work.db` (602 MB). Move via `phase0_live_repair.py --quarantine-stale`. |
| `~/holon/execution/runtime/memory.db` (4 KB) | Stray empty file on live host | **`QUARANTINE`** | Real memory DB lives at `capabilities/memory/memory.db`. |
| `~/holon/departments/noida-lane/` (12 KB) | Unregistered dept dir | **`QUARANTINE`** | Marked `archive/` in `phase2_migrate_topology.py`. |
| `~/holon/departments/ops/` (628 KB) | Legacy fake dept | **`CONSOLIDATE`** | Absorbed into `holon/planes/{immune,platform,registry}` after Phase 8B cutover. |
| `docs/ARCHITECTURE.md`, `docs/TOOLS.md` | Stale review stamps (`genome.W401`) | **`KEEP`** | Operator must re-stamp after reviewing — Phase 8 leaves stamps untouched. |
| `AGENTS.md` | Missing `holon/planes/`, `holon/graph/`, `holon/ux/exec_views.py`, new CLI groups | **`CONSOLIDATE`** | Updated in Phase 8 Part 3. |

---

## 3. Minimal Phase 8B Spec (Required Before Live `main` Cutover)

Keep Phase 8B strictly surgical (`~350–450 LOC`, acyclic via `holon/core/runtime_hooks.py` — **never** import L3 `holon/planes/` from L2 `holon/execution/`!):

1. **Hook registration (`holon/core/runtime_hooks.py` + `holon/planes/__init__.py`):**
   Register 4 optional runtime callbacks at bootstrap: `governance.authorize`, `governance.enqueue_gate`, `immune.record_failure`, `evolution.record_op`.
2. **Enforce `contract_scoped` in L2 (`kernel_lifecycle.py`, `kernel_operations.py`, `kernel_authority.py`):**
   When `autonomy.is_contract_scoped(self.config, dept_slug)` is True:
   - `run_script` / external stage dispatch calls `governance.authorize(actor_altitude, action_kind, ctx)`.
   - On `DENY`, refuses execution and calls `governance.enqueue_gate(...)` (deduplicated `board_gate_requests` row, zero zombie `needs_input` tasks!).
3. **Wire `immune_incidents` & `60/25/15` lane quotas:**
   - In `kernel_housekeeping.py:2217-2258`: when `[control_plane] enabled = true`, route failures to `immune.record_failure(...)` and skip legacy `work.db` incident task minting unless escalated (`ceo` cluster).
   - In `kernel_dispatch.py`: partition ready dispatches into `{operational, immune, evolution}` buckets and apply `lane_quota.allocate_slots(max_slots, demand)` before dispatching.
4. **Close N-ops evolution & Constitutional Gate loop:**
   - On run terminal completion in `kernel_lifecycle.py:submit`, call `evolution.record_op(altitude="emp", scope_id=..., status=...)`.
   - When `run_control_plane_cycle` runs with `readonly=False` (gated by `[control_plane] enqueue_evolution = true`), materialize due `EvolutionTrigger` rows into bounded `evolution` lane tasks with `compile_evolution_brief(...)` as their brief.
   - Expose a new `evolve kernel-mutate` CLI subcommand calling `prepare_worktree` → `run_constitutional_checks` → `promote`/`rollback` so CEO kernel changes flow through the gate instead of raw git edits.
5. **Shard Pool Router (Multi-Repo `Work` / `Kernel`):**
   - Add `KernelPool.for_home(home)` returning `{holding: Kernel(holding.db), ventures: {slug: Kernel(ventures/<slug>.db)}}` when `layout_mode(home) == "multi_repo"`, and a single-item `{legacy: Kernel(work.db)}` in `legacy_single` mode.
   - Have `Supervisor` tick every kernel in the pool under the global `60/25/15` lane quota budget.

---

## 4. Strictly Read-Only Host Disk Map

*(Populated directly from read-only `du` / `df` / `btrfs` commands — zero deletions performed.)*

### `btrfs filesystem usage /home`
- Device size: `909.51 GiB` (`Data,single`: `863.95 GiB`, used `822.06 GiB` / `95.15%`; `Metadata,DUP`: `21.07 GiB`, used `14.23 GiB` / `67.52%`)
- Allocated: `906.15 GiB`; Unallocated: `3.36 GiB`
- Used: `850.51 GiB`; **Free (statfs, df): `45.25 GiB` (~`4.98%`)**
- To reach `15%` free (`136.4 GiB`): **reclaim `>= 91.2 GiB`** (use `>= 95 GiB` buffer)

### Top-Level `/home/ishanp` (`du -h -d 1 ~`)
| Size | Path |
|---|---|
| `196G` | `~/Documents` |
| `116G` | `~/.local` |
| `89G` | `~/.jcode` *(top safe investigation target!)* |
| `59G` | `~/Music` |
| `51G` | `~/.cache` *(caches — high-yield safe prune!)* |
| `49G` | `~/pinokio` |
| `49G` | `~/Downloads` |
| `47G` | `~/holon` (`~25.2 GiB` older backups + `4.6G` runs + `2.5G` `adapters/jcode/home`) |
| `44G` | `~/.agents` |
| `23G` | `~/.hermes` |
| `14G` | `~/.config` |
| `8.3G` | `~/.omp` |
| `6.1G` | `~/.rustup` |
| `5.8G` | `~/.orgsync` |
| `5.2G` | `~/Videos` |
| `4.5G` | `~/.wine` |
| `4.2G` | `~/.operant` |
| `3.9G` | `~/orca`, `~/build` |

### `~/holon` Subdirs (`du -h -d 2 ~/holon/adapters ~/holon/execution ~/holon/capabilities`)
| Size | Path |
|---|---|
| `5.2G` | `~/holon/execution/runtime` (`4.6G` in `runs/`, `11M` in `logs/`) |
| `2.9G` | `~/holon/adapters` (`2.7G` in `jcode/`, incl. `2.5G` `jcode/home/` & `183M` `jcode/bin/`; `235M` in `operant/home/`) |
| `776M` | `~/holon/capabilities` (`719M` in `memory/`, `23M` `identity/`, `16M` `crm/`, `11M` `strategy/`) |

### Recommended Safe Operator Cleanup Order (No Deletes Performed!)
1. **Prune 10 older `~/holon/backups/*` snapshots (keep 2 newest):** frees **`~25.2 GiB`**.
2. **Inspect & clear disposable caches in `~/.cache` (`51G`):** e.g., `du -h -d 1 ~/.cache | sort -hr | head -n 20` (typical safe savings: **`20–40 GiB`**).
3. **Inspect `~/.jcode` (`89G`) & `~/holon/adapters/jcode/home` (`2.5G`):** check old session traces/snapshots (`du -h -d 2 ~/.jcode | sort -hr | head -n 20`).
4. **Inspect `~/Downloads` (`49G`), `~/pinokio` (`49G`), and `~/.agents` (`44G`)** for stale installers/archives/logs.
