# Phase 5 Notes — Anti-Starvation Immune Plane, N-Ops Evolution Engine, Crystallization & Constitutional Gate

This document records the Phase 5 implementation of Holon's anti-starvation immune ledger,
N-ops self-evolution scheduler, deterministic fresh-init brief compiler, subprocess
crystallization engine, CEO Constitutional Kernel Mutation Gate, and `evolve` CLI group.

Branch: `arch/phase5-evolution-engine` (from `arch/phase4-contracts-autonomy` @ `b070cc0`)

## Summary of Deliverables

1. **Anti-Starvation Fingerprinted Immune Plane (`holon/planes/immune/`)**
   - `incidents.py` — SQLite `immune_incidents` ledger (`WAL + synchronous=FULL + busy_timeout=30000`, default `telemetry.db`).
     - `normalize_error_signature(text)` strips volatile ISO/Unix timestamps, prefixed ULIDs, bare ULIDs, UUIDs, PIDs/TIDs, `line N`, `.ext:line:col`, hex addresses, and temp paths (`/tmp/...`, `/var/tmp/...`).
     - Bounded ring buffer: max `5` sanitized evidence samples (control chars stripped, secret patterns redacted via `SECRET_CONTENT_RE`, max `500` chars each).
     - `record_failure(...)`: deduplicates active rows (`hit_count += 1`), suppresses closed rows inside `quiet_until` (`suppressed_hits += 1`, no reopen), and reopens expired rows with `reopen_count += 1` escalating `owner_altitude` (`emp -> hod` at `>= 2`, `-> ceo` at `>= 4`, never downgrading).
     - `close_incident(...)`: exponential backoff `min(base_cooldown_h * 2**min(reopen_count, 5), 168.0)` hours.
     - `detect_cross_venture_clusters(min_ventures=2)`: groups `(failure_class, normalized_sig)` across distinct repos.
   - `lane_quota.py` — deterministic slot allocator across `operational`, `immune`, and `evolution`.
     - Defaults (`LaneConfig`): `operational_min_pct=60`, `immune_max_pct=25`, `evolution_min_pct=15`.
     - Guarantees `evolution >= 1` when `total_slots >= 3` and evolution has demand, caps `immune <= 25%` while other lanes have unsatisfied demand, and spills idle slots cleanly (`operational -> evolution -> immune`).

2. **N-Ops Fresh-Init Self-Evolution Engine (`holon/planes/evolution/`)**
   - `scheduler.py` — SQLite `evolution_ledger` (`WAL + synchronous=FULL + busy_timeout=30000`, default `holding.db`).
     - `emp`: `cold_start_setup` (0 ops, never reviewed), `emp_ops_n = 5`, `emp_fail_streak = 2`, `staleness_days = 7`, cooldown floor `15m`.
     - `hod`: `hod_emp_evolutions_n = 5`, `hod_ops_n = 25`, `staleness_days = 7`, interrupts (`unhealed_clusters >= 2`, `new_coverage_gaps >= 1`), cooldown floor `6h`.
     - `ceo`: `ceo_hod_audits_n = 6`, `ceo_ops_n = 100`, `staleness_days = 7`, interrupts (`cross_venture_clusters >= 1`, `slo_fail_streak >= 2`), cooldown floor `24h`.
     - Critical safety interrupts bypassing CEO cooldown: `disk_low_alarm`, `db_corrupt_alarm`, `kernel_rollback`.
   - `briefs.py` — deterministic (`$0`) fresh-init Markdown brief compiler (`compile_evolution_brief`) with line-boundary clipping to `max_chars=16000`.
     - `emp` cold-start: office setup (anti-duplication script catalog, process paths, linked `OB-*` + `inverse_failure`, signed `EA-*`, first-run checklist).
     - `emp` evolution: freezes one run slice so header count and rendered table rows can never contradict.
     - `hod`: alignment score, gaps, employee evolution digests, top immune clusters, process scoreboard, staffing notes, Board escalations.
     - `ceo`: cross-venture alignment/SLO/cost, Autonomy Leverage Ratio, cross-venture clusters, shared-service ROI, HOD audits, pending `board_gate_requests`, Constitutional Gate reminder.

3. **True Agentic → Deterministic Crystallization (`holon/planes/evolution/crystallize.py`)**
   - SQLite `crystallization_trials` (`WAL + synchronous=FULL + busy_timeout=30000`, default `holding.db`).
   - States: `detected -> drafted -> replayed -> shadow -> graduated | rejected | rolled_back`.
   - `verify_equivalence(...)` executes candidate Python scripts in real isolated subprocesses against golden fixtures (`exact_json`, `subset_json`, `canonical_text`), rejecting path traversal outside `repo_root` and insufficient fixture counts (`min_fixtures=5`).
   - `graduate_trial(...)` requires `hod`/`ceo`/`chair`/`board`, passed shadow gate (`shadow_min_runs=5`, `shadow_min_agreement=1.0`), updates process spec to `lane = "script"` + `fallback_lane = "agent"`, and sets `requires_permit_resign=True` with `holon permit sign` remediation when an `EA-*` clause exists.
   - `rollback_trial(...)` reverts `lane = "agent"`.
   - `autonomy_leverage_report(...)` computes deterministic vs agentic run ratio and estimated token/`$` savings.

4. **CEO Constitutional Kernel Mutation Gate (`holon/planes/evolution/constitutional_gate.py`)**
   - SQLite `kernel_mutations` (`WAL + synchronous=FULL + busy_timeout=30000`, default `holding.db`).
   - Isolated `git worktree` on branch `evo/kernel/<mutation_id>`.
   - 6 fail-closed gates:
     1. `protected_gate_tamper` (blocks edits to `constitutional_gate.py`, `authority.py`, `contracts.py` unless `allow_self_amend=True`)
     2. `py311_syntax` (`ast.parse` + PEP 701 nested identical f-string quote check on Python 3.12+)
     3. `ruff_e9_f821` (`ruff --target-version py311 --select E9,F821`, or `skipped_tool_missing`)
     4. `dag_zero_cycles` (asserts `runtime_sccs() == []` and `findings() == []` inside worktree)
     5. test-suite gate (subprocess with timeout)
     6. `slo_canary` (blocks `doctor_err` rise, `error_rate` delta > `0.01`, `dispatch_refusal_rate` delta > `0.02`, `tick_s` > `1.25x`)
   - `promote_mutation(...)` tags `pre-evo-<mutation_id>`, supports `tag_only` or `ff_merge`, cleans up worktree.
   - `evaluate_post_swap_watchdog(...)` marks `rolled_back`, optionally creates a clean forward rollback commit matching `pre-evo-<mutation_id>` (including deleting post-tag added files; never force-pushes), and emits a critical alert payload for `chair_notify` and `board_pack`.

5. **CLI Group (`holon/cli/evolve.py`)**
   - `holon evolve status` — read-only summary across immune, evolution, crystallization & kernel gate.
   - `holon evolve due` — read-only due reviews across `emp|hod|ceo|all`.
   - `holon evolve brief` — deterministic fresh-init brief (`--altitude`, `--scope`, `--cold-start`).
   - `holon evolve incidents` — fingerprinted incidents & cross-venture clusters.
   - `holon evolve crystallize` — trial status or candidate ranking.
   - `holon evolve kernel-gate` — Constitutional Gate mutation history.
   - All 6 commands are DB-free read-only fast-path registered in `holon/cli/_dispatch.py`.

## Proposed Config Defaults (Phase 6 Wiring)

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
```

*(Defaults live in `LaneConfig` and `EvolutionPolicy`; wire `[immune]`/`[evolution]` into `holon.toml` validation & `docs/BYLAWS.md` §6 during Phase 6 daemon integration.)*

## Phase 6 Handoff Notes

- Wire `holon.planes.immune.incidents` and `lane_quota` into the live tick/heartbeat loop.
- Wire `holon.planes.evolution.briefs.compile_evolution_brief` and `holon.planes.evolution.crystallize.autonomy_leverage_report` into `BOARD_PACK.md` alongside `board_gate_requests` (`holon.planes.governance.gate_queue.list_requests`).
- Wire `holon.planes.evolution.constitutional_gate` as the enforcement backend for Phase 4's `ceo` `kernel.mutate` (`requires_constitutional_gate=True`).
- Note: `docs/ARCHITECTURE.md` and `docs/TOOLS.md` still carry pre-existing `genome.W401` review-stamp warnings.
