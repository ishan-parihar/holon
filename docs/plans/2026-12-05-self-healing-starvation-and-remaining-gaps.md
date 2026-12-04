---
status: plan
date: 2026-12-05
---

# Outline plan — self-healing starvation + remaining implementation gaps

Trigger: `~/failed-user-units-report-2026-12-05.md` (8 failed user units, 5 holon-owned)
plus the 2026-12-04 full audit (`2026-12-04-aos-full-audit.md`). Investigation below is
measured against the live instance (`~/holon/execution/runtime/work.db`, read-only) on
2026-12-05 ~02:50 IST.

## Part 1 — Why self-healing did not auto-fix the failed units

The loop is **not broken at detection — it is starved at execution**. Verified chain:

1. **Detect: works.** `hostcheck.scan` → `doctor._host` → `unit.failed` findings →
   `_incident` → work nodes. Live DB shows `Heal: unit.failed <unit>` work nodes for
   loo-events-notify, loo-quote@day-start/day-end, resume-figures, traj-sync,
   opencode-plugin-update, inbox-scanner-adjacent work — all filed correctly.
2 **File: works.** Each Heal node expanded into a `repair` stage, `status=ready`,
   dept=ops, unassigned, ungraded — claimable on paper.
3. **Execute: starved.** `dispatches` last 24h: 9,020 spawned, outcome `refused`=14,351
   vs `dispatched`=141 (3-day window). The refusal sentences name the blockers:
   - `smoke_blocked()`: career-pipeline, oss-growth, platform-ops have failing CRITICAL
     smoke checks → every employee in those depts is refused at claim time
     (`kernel_dispatch.py:527`). The failing units belong to career-pipeline and
     community-loo — the dept that must repair them is gated by checks measuring the
     same broken surface. **Self-sealing loop.**
   - Circuit breaker: 86 subjects in `automation_gates` state gated/probing/retrying
     (modes agent/efficacy/operational; causes `command_error`, `permission`,
     `no_output`). Refusals: "the only work it could claim is held by the circuit
     breaker".
   - **Repair-stage bottleneck**: `STAGE_ROLE["repair"]="steward"`
     (`vocab.py:34`). In ops, only **Ops Lead** holds the steward role, with
     `max_concurrency=1`. All 27 ready repair stages + retro queue serialize through
     one seat. Maker/Checker refusals ("no ready repair stage is free for this
     employee") are structural — they can never claim repair.
4. **Probe deadlock risk**: gated subjects show `probe_at` NULL / "probe inconclusive:
   no result within the lane window" — probes compete for the same starved dispatch
   lane, so gates may never rearm.

Secondary finding: the smoke failures themselves are largely **stale checks**, not
department failures — `career-pipeline:drift-clean` and `apply-job-import-scripts`
report "subject gone / retired" (`ok=None`, correctly non-blocking), but
`resume-figure-truth`, `oss-growth` health-probe and goal-criterion checks are
`ok=False` critical pointing at moved/missing paths in *other* repos
(`~/Documents/github/my-projects/oss-growth/...`). Checks that measure a moved
subject keep departments gated indefinitely.

Backlog context: 562 open stage-less work nodes globally, 173 in ops alone; events
max ts 2026-12-04T21:20Z — the estate is filing faster than it drains.

## Part 2 — Outline plan (execute only if gaps confirmed — they are)

Ordered by leverage. Each item names its verification.

### S1 — Unseal the repair lane (kernel, small)
- Exempt `repair`/`retro` stages (or `task_class='repair'` work) from
  `smoke_blocked()` dept exclusion in `kernel_dispatch.py:527` and the two
  `exclude_depts` call sites (`service.py:893,3189`) — the incident dept already is;
  extend the exemption to remediation work in ANY dept, since a smoke gate measuring
  the broken surface must not block the repair of that surface.
- Guard test: a dept with a failing critical smoke check can still claim its own
  repair stage; non-repair stages stay gated.
- Ledger row + REGRESSION entry per AGENTS.md law.

### S2 — Steward bottleneck (kernel/bylaws decision)
- Options: (a) grant `steward` to Ops Maker as second repair seat; (b) split repair
  queue by failure class so `unit.failed`/host repairs route to a dedicated seat;
  (c) raise Ops Lead `max_concurrency`. Recommend (a)+(c) — cheapest, no new role.
- This is a bylaws/profile change → likely Chair-visible; implement behind config,
  flag in plan for ratification.

### S3 — Smoke-check hygiene (instance + kernel)
- Retire or repoint the `ok=False` critical checks whose subjects moved
  (oss-growth health.py, goal.toml; career-pipeline resume-figure-truth). Kernel side:
  a check whose subject path is gone should report `ok=None, retired=True`
  (the pattern `ok=None` checks already use) rather than `ok=False` — candidate lint
  rule or doctor finding `smoke.dead_subject`.
- Verify: `smoke_blocked()` returns only genuinely-failing departments.

### S4 — Breaker probe liveness
- Verify gated subjects' probes actually get dispatched (probe_at advancing). If the
  probe lane is starved by the same refusals, give probes a reserved dispatch path or
  exempt them from smoke/breaker gates (they ARE the recovery mechanism).
- Measure: count of `automation_gates` rows with `probe_at IS NULL` and `gated_at`
  older than 24h before/after.

### S5 — The actual unit fixes (instance work, handoff doc exists)
- inbox-scanner: Gmail token missing → re-auth or repoint.
- loo-events-notify: argparse exit 2 → run by hand, fix invocation.
- loo-quote@: late exit 1 after ~1.7 GB → find script log, fix post-generation step.
- resume-figures: `sync_engine_figures.py --write` fails → capture real error.
- traj-sync / opencode-plugin-update / dotfiles-backup / android-webcam: host-plane
  decisions (repoint, restore, or disable) — NOT holon kernel work.
- Each fix lands as instance change + `systemctl --user start` verification; the
  kernel's own `Heal:` work nodes should close themselves once units go green
  (`_resolve_incidents` already does this).

### S6 — F13 residual: kernel-split source-grep fallout
- Re-run the failing test files on the stable tree; update guards that read
  `service.py` for methods now in `kernel_housekeeping.py`/`kernel_dispatch.py`
  (breaker, loops remainder, variation, unlimited, operations, script_lane,
  lifecycle_behaviour, dossier, aos_resilience, aos_workspace, class_check_trigger,
  dispatch_reaper_race, capability_exit, census, lanes, probation_wake, core).
- Mechanical: repoint SRC paths; verify each is a move, not a semantic change.

### S7 — F6 remainder: finish the split
- ~740 lines of checks/smoke cluster still in `service.py` (now ~4,339). Extract to
  `kernel_checks.py` mixin; keep `test_kernel_split.py` green.

### S8 — Audit backlog (unchanged from 2026-12-04 plan)
- F5 friction telemetry → variation.intake; F4 scheduled redundancy sweep;
- F3 plugin hook wiring into five loaders; F7 skill/stage-brief evidence read path;
- F8 context 2-tier catalog; F9 policy remediation shape; F10 cap graduate pipeline;
- F11 OscillationGuard; F12 REGRESSION.md rotation (~1 MB).

**Status 2026-12-05 (execution session):**
- DONE: S1 (`09ee1ca`), S3 (`ac9bd48`), S4 (`1808cb4`), S5 (all five units green), S6+S7 (`feac70a` —
  `kernel_checks.py`, service.py 4,340→3,601), F12 (`a80926b`), F4 (`53121c4`),
  F9 (`894fcca`), F11 (`e21d6b2`), F5 (`d356022`).
- OPEN: S2 (second steward seat — bylaws/Chair decision, not a code change),
  F3 (plugin hook wiring — five loaders), F7 (needs skill-usage instrumentation first:
  no column records which skill a run loaded, so `skill evidence` has no join today),
  F8 (context 2-tier catalog), F10 (`cap graduate` pipeline).

## Verification ladder for the whole plan
1. `python3 -m unittest discover -s tests -t .` green.
2. `python3 -m holon --home "$(mktemp -d)" lint --strict` → 0/0.
3. Live: `systemctl --user list-units --failed` shrinks; `holon doctor` clean;
   `automation_gates` gated-count trends down; dispatch refusal rate drops.
