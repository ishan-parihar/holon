# VERIFICATION — context-pack-2026-12-14-autonomy-delta2 (Hydrogen xhigh, round 2)

Reviewer reply: RESPONSE.md (final text lines 169–215; lines 1–168 are the reviewer's own drafting scratch, preserved verbatim in RAW-PAGE.md). 4 findings. Every checkable claim recomputed against work.db + holon.toml this session; web citations (none load-bearing) not relied on.

## Per-finding verdicts

| # | Reviewer claim | Verification | Verdict |
|---|---|---|---|
| 1 | Empty-log triple timeout = spawn-saturation × load; smallest guard = bound concurrent spawns (config), then B1 solo; retry-once harmful; shed needs kernel | Tick phases confirm spawn dominance (dispatch_spawn 422.4s of 467.6s, loops 44.3s [LIVE]). `max_workers` IS config-exposed (`cli/supervisor.py:155` `cfg.get("max_workers", 24)`) but NOT set in holon.toml — default 24 live. Falsifier (solo carrier at concurrency=1, load<2) not yet run — carried as the next measurement order. Retry-agreement: DB already shows ready-fallback retrying the three carriers (all three stages read ready again). | **Verified (mechanism + config path); falsifier pending — run it as the Phase 0 experiment** |
| 2 | 900-cap binding arithmetically inconsistent (300+ < 900; 6×900 > succeeded); likely unreloaded config or hidden metric | **Reviewer right, and stronger than stated.** Allowance refusals 1h = 353 across ALL depts at caps 900/3000 — the 900-results ceiling cannot bind at ≤333 runs/dept/24h. Root cause found: `holon.toml` mtime 2026-12-13T23:47Z vs supervisor start 00:09 IST (=18:39Z) with *NRestarts=0* — supervision read the OLD 12/40 caps at boot (self-reload arms only on clean drift; the edit landed after boot? edit 23:47Z > start 18:39Z — so the running process holds pre-edit values). The refusal text names results_last_24h (`kernel_dispatch.py:609`) — the counter is real; the config in memory is stale. Oss-growth override (12/40/3) confirmed shadow — but irrelevant until reload; at reload it binds at 12 while others get 900. | **Verified — and the mechanism named: stale in-memory config, reload requires supervisor restart (graceful). This also explains schedule.skipping and the allowance storm** |
| 3 | Ponytail order: NULL gates > oss override > stale exports > duplicate skills > wake clones > module > LifeOS | Live/dead split measured (reviewer's "not in evidence"): 157 NULL gates → 120 dead-subject (done/cancelled/failed/disabled/missing) vs 37 live-subject. Dead rows are deletable now (doctor's own text: pre-binding rows need release-or-probe, but dead subjects have nothing to re-arm). Flow costs otherwise as round 1. | **Verified; dead/live split now measured — delete-dead first, bind-live second** |
| 4 | Phase 1 monolith is NOT the irreducible core; stage it: Phase 0 config (throttle spawns, budget shape, reload, purge dead gates, Notion token, split duplicate carriers) → Phase 1 B1+sweep → Phase 2 lean kernel (mint guard, floors+dept scope, async prepare_dispatch, F-02/F-01) → Phase 3 drain | Consistent with all measured facts incl. #2's reload discovery (a supervisor restart the monolith ordering never named). Carrier duplication real: package shape overlaps F-01 shape and sweep plan contents. Dispatch_spawn dominance (422s) is the tick<240 blocker the monolith omits — confirmed in tick_state phases. | **Adopted — supersedes v9/v10 ordering** |

## Corrections to my own packs (again)

- B-DELTA claim "departments deliver 300+ results/day so 900 binds" — WRONG as stated (reviewer caught it). Realized maxima: Operations 333 runs/24h, Platform Ops 277, Community LoO 227 (runs, not results). The 900 ceiling binds nobody; the LIVE caps are the pre-edit 12/40 in supervisor memory. My pack's error, recorded here.
- A-STATE "runs_1h low-variance (19–21)" — that sample was taken inside a 467s tick; the hour-window reading is tick-phase-dependent, not estate throughput. Corrected understanding: runs are tick-gated, so a long tick starves the verifier's 1h window.

## Adopted (outline v11)

1. **Phase 0 (config/ops, immediate)**: graceful supervisor restart ONCE to reload holon.toml (this alone retires the allowance storm + re-arms the sized caps); set `[supervisor] max_workers` consciously (measure: try 12, watch spawn phase + empty-log rate; falsifier = solo-carrier test); delete the oss-growth override OR raise it to the global shape (one line); purge the 120 dead-subject NULL gates (rows via kernel route after census), bind/release the 37 live ones ONCE class binding is confirmed (it is: all 8 classes bound); Notion token (owner act); split the Phase 1 package — F-01 and sweep stay their own carriers, package keeps floors/scope/mint-guard only.
2. **Phase 1**: B1 execute (lane fix) + sweep ordering (67% payload-free approvals drain without the owner).
3. **Phase 2 (lean kernel)**: mint guard (terminal-failed block — replaces the landed A1 guard's closed-cause gap; tsk_01M9P8T6… ×20/3h is the residual), G2 floor + restore + dept scope + CEO fallback, bounded/async prepare_dispatch, F-02 stage-scope, F-01 ref format.
4. **Phase 3**: drain 169 unowned + 824 starved to ready<100; cosmetic tail after.

## Rejected / qualified

- "max_workers ≤ 4" — too aggressive blind; the pool is also the throughput path (tick spawn 422s at 24 workers is prepare-bound, not worker-bound). Size from the spawn-phase measurement, start at 12, falsifier-gated.
- "Delete max_results_per_dept_per_day" — results ceiling is a legitimate runaway bound once config actually reloads; the defect was stale memory + the oss shadow, not the ceiling's existence. Keep, sized at 900, revisit after one clean week.
- Web-search flavour in the reply (none load-bearing) ignored per protocol.

## Open falsifiers carried

- Solo carrier still empties at concurrency=1 → harness/payload deterministic; B1-first ordering wins.
- Post-restart allowance refusals persist below 450 runs/dept/day → counter counts something else (budget_usage definition audit).
- Tick ≥240s after Phase 2 with ready<100 held → prepare_dispatch pooling wrong; spawn overhead is fixed-cost.
