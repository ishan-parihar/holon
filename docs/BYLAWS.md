# Bylaws: roles, stages, profiles, skills, autonomy

## Contents

- [1. Roles and stages](#1-roles-and-stages)
- [2. Profiles](#2-profiles)
- [3. Pipeline rules](#3-pipeline-rules)
- [4. Skills](#4-skills)
- [5. Autonomy](#5-autonomy)
- [6. holon.toml reference](#6-holontoml-reference)
- [7. Operations](#7-operations)
- [8. Scope: what a department may reach](#8-scope-what-a-department-may-reach)
- [9. Machine checks: acceptance a command can decide](#9-machine-checks-acceptance-a-command-can-decide)
- [10. Lanes, operations, rubrics and the decision model](#10-lanes-operations-rubrics-and-the-decision-model)
- [11. Isolation: the trust boundary](#11-isolation-the-trust-boundary)
- [12. Playbooks, refinement and objectives: the department's learning loop](#12-playbooks-refinement-and-objectives-the-departments-learning-loop)
- [13. Smoke checks: is the infrastructure there](#13-smoke-checks-is-the-infrastructure-there)
- [14. Units and the bylaws layer](#14-units-and-the-bylaws-layer)

The bylaws is what makes every department the same kind of holon while letting each one be
configured for its purpose. It has five parts, each defined once in code and checked by
`holon lint`: the roles and their stages, the department profiles, the pipeline rules, the skills
library, and the autonomy policy. This page is the reference for all five and for `holon.toml`.

## 1. Roles and stages

| Role | Stage(s) | Posture | Skill | Mechanism |
|---|---|---|---|---|
| head | shape, approve | observe | `holon-head` | `execution.work.Work.submit_shape`, `execution.work.Work.decide` |
| researcher | research | observe | `holon-researcher` | `execution.work.Work.submit_research` |
| planner | plan | observe | `holon-planner` | `execution.work.Work.submit_plan` |
| executor | execute | act | `holon-executor` | `execution.work.Work.submit_execute` |
| verifier | verify | observe | `holon-verifier` | `execution.work.Work.verify` |
| steward | retro | observe | `holon-steward` | `execution.work.Work.submit_retro` |

An employee may claim a stage only if one of its roles performs it. Approve stages are claimable
only by their approver, and verify stages never by the employee who executed the work.

**Task classes narrow the claim further.** `[classes]` names the classes a department's work may
carry (`org` plus the department's own; empty = any). An employee's record may name a subset of
them (`holon hr hire --task-classes`; a name the taxonomy does not carry is refused): such an
employee may *pick up* a stage whose work carries one of *their* classes, and not one that carries
another — work that names no class is anyone's. An employee whose record names no class is not
narrowed.

The gate narrows what an employee **chooses**, never what the Chair **directs**: work assigned to
an employee stays theirs whatever its class, or it would strand — nobody else may claim assigned
work. The gate is in the claim query, so it is atomic: two employees racing for the same stage
cannot both win it. `holon doctor` reports a stage whose class no employee in reach holds
(`classes.unstaffed`) rather than leaving it waiting forever.

## 2. Profiles

A profile names a department's slots; a slot is the set of roles one employee fills. Profiles
ship in `holon/bylaws/` and an instance adds or overrides them in `$HOLON_HOME/bylaws/`.

| Profile | Slots | For |
|---|---|---|
| `light` | lead (head, steward) · maker (planner, executor) · checker (researcher, verifier) | new or small systems: three employees |
| `standard` | one slot per role | sustained load or high-risk work |
| `executive` | ceo (head, planner) · strategy · audit · charter | the executive office, which delegates execution |

Each department keeps a snapshot of its profile and version; lint reports departments on an
older version. `holon dept create … --profile`, `holon dept profile`, `holon dept roles` and
`holon hr hire --slot` work with them. The `holon-system-design` skill is the protocol for
designing a department from its requirements.

## 3. Pipeline rules

Every work node runs `plan → approve → execute → verify`. Three stages are optional, and each
is `auto`, `always` or `never` in `holon.toml [pipeline]`, overridable per profile:

| Stage | `auto` runs it when | Mechanism |
|---|---|---|
| research | the task class has fewer than `novelty_min_verified` verified successes, or risk is high or irreversible, and the department has a researcher | `execution.service.KernelRules.first_stage` |
| shape | the Chair or another department asked for the work (not a decomposition), and the department has a head | `execution.service.KernelRules.first_stage` |
| retro | verification or execution failed, a plan was rejected twice, or the work failed, and the department has a steward | `execution.service.KernelRules.on_rework` |

## 4. Skills

The standard library (`holon/skills/`) holds the protocol every employee loads first
(`holon-employee`), one skill per role with that role's stage briefs (`briefs/<stage>.md`),
and the operation skills: `holon-collaboration` (colleagues and departments), `holon-memory`
(institutional memory), `holon-operator` (the organization itself: adding, removing, refactoring,
expanding, condensing, healing and evolving its systems), `holon-system-design` (designing and
staffing one department). Skills resolve per
file through three layers, first match wins: `$HOLON_HOME/skills/@<dept>/<skill>/`, then
`$HOLON_HOME/skills/<skill>/`, then the standard library, so tailoring one file for one department
leaves the rest untouched and reaches that department's next brief.

Skills evolve through work, on any harness (agents never write the skills directory; one that does
without isolation has the edit taken back when its result is handed in, and held as a proposed
`skill_changes` entry if its plan named the file, applied only when verified): a plan names
`skill:<skill>/<file>` in its writes (floor G2), the executor returns the new file in the execute
result's `skill_changes`, and when the work is verified the kernel writes it into the department's
layer, keeps it only if `skill check` stays clean, and re-exports every directory registered by
`holon skill export`. `holon doctor` warns (`skills.export_stale`) when an export drifts.

`holon skill list | show | path | invoke | fork | new | check | export` manage them; `invoke`
records each use for the steward's metrics. `SKILL.md` frontmatter: `name`, `description` (with a
"Use when" trigger), `kind` (protocol, role, operation), `roles`, `version`. Lint's DEPTH pack is
the rubric: required sections per kind, 120–700 words, a runnable command, stated limits for
roles that act.

## 5. Autonomy

Safe by default; more autonomous only where trust was earned and the Chair says so.

| Key | supervised (default) | delegated | autonomous | contract_scoped |
|---|---|---|---|---|
| `widen_approver`: who approves widening authority | chair | ceo | auto | chair |
| `auto_promote_cap`: highest grade authority can be earned to | G2 | G3 | G4 | G2 |
| `ceo_initial_max`: the CEO's authority at hire | G1 | G2 | G2 | G2 |
| `promote_after`: clean verified successes per promotion | 10 | 10 | 10 | 10 |
| `audit_sample_permille`: employee approvals re-judged by the Chair | 100 | 100 | 50 | 100 |
| `verify_sample_rate`: trusted G0 results still verified | 0.2 | 0.2 | 0.2 | 0.2 |
| `trusted_after`: consecutive verified passes before an executor is trusted | 10 | 10 | 10 | 10 |

`contract_scoped` is the opt-in Phase 4 mode: internal owned-process work proceeds with zero
friction, while external actions require a signed, fail-closed `external_actions.contract.toml`
clause (via the `holon permit status` / `holon permit sign` / `holon permit verify` commands).

Invariants no mode relaxes: narrowing authority applies at once; widening becomes a proposal
for `widen_approver` and nobody approves their own; work closed without verification never counts
toward trust; the grade floors always apply; the Chair can always decide, regrade, cancel and
change this policy. `holon charter autonomy` shows the effective policy per department.

## 6. `holon.toml` reference

| Section | Key | Default | Meaning |
|---|---|---|---|
| `[context]` | `budget_chars` | 24000 | size of a stage's context bundle |
| `[context]` | `recall_floor_chars` | 3600 | chars of the bundle budget reserved for cross-scope recall (KB-1): sections render in priority order and the recall family is not crowded out by large stage material |
| `[context]` | `unread_cap` | 3 | how many unread messages an employee's brief carries (M1, 2026-10-24): the section renders right after `Your role`, acks on render, and the rest is a count plus the `msg inbox` pointer; 0 turns the join off (and then it acks nothing) |
| `[planner]` | `enforce_read_only` | true | fail observe-stage runs that change the working directory |
| `[planner]` | `trust_harness_read_only` | false | skip that check for drivers declaring `read_only_enforced` |
| `[planner]` | `guard_ignore` | [] | paths (globs relative to the workdir, `dir/**` for a tree) that other processes write, which the read-only check skips; commits by another process never count |
| `[grading]` | `novelty_min_verified`, `default_proposed`, `sensitive_paths` | 3, 2, [] | grade floors (see the planner skill's grading reference) |
| `[autonomy]` | `mode` and the keys above; `[autonomy.dept.<slug>]` per department | supervised | §5 |
| `[dept.<slug>]` | `entrypoints`, `undeclared`, `objectives` | `{}` | what a department RUNS, the other half of its reach (`holon scope`). `entrypoints` maps a name to a script the department declares; `holon dept run <slug> <name>` executes it with the department's alignment context injected and refuses a path outside the department's `[scope.dept.<slug>]` roots -- a declaration is configuration, not a grant. `undeclared` marks an entry point the operator knows is still ad hoc. `objectives` is the department's declared list of what it is FOR -- the `[cadence] stagnation_every_h` sensor reads it to tell a department with a mandate from one the kernel cannot judge (§6 `[cadence]`, §12). A department whose scripts are all undeclared is invisible to `holon dept entrypoints`, which is the point: the section is how a department becomes addressable rather than merely described |
| `[pipeline]` | `research`, `shape`, `retro` | auto | §3 |
| `[memory]` | `promotion_threshold` | 2 | colleagues who must learn a lesson before it is promoted |
| `[memory]` | `review_days` | 0 (off) | days a `fact` or an `open_question` may live before it is due for review (M-7); written into `items.review_by` at write time, and `0` leaves the field empty. A lesson or a decision is ratified when it is written and never decays. **Off by default** — the window is a judgment about how fast this organization's world moves, so the machinery ships and the Chair names the number |
| `[memory]` | `steering_slots` | 25 | the reachability budget: how many constraint/decision/preference items one brief's "follow these" section may carry (M-5). Selection is the only thing that increments `uses`, so ordering that section by popularity alone locks it: measured 2026-11-16, the 25th executive item had 150 uses against 268 steering items, and every item written after it was mute. The slots are spent in order — ratified, then task-relevant, then never-surfaced, then the incumbents |
| `[memory]` | `expire_days` | 0 (keep) | days before the heartbeat quarantines aged decaying memory items (`fact`, `open_question`) that are unpinned and have never been recalled. 0 = keep everything. Quarantine, never deletion: the item is superseded and `Memory.restore` lifts it. Ratified kinds (lesson, decision, constraint, preference) are never expired |
| `[memory]` | `novelty_slots` | 2 | of `steering_slots`, how many are reserved for items selection has never surfaced (M-5). This is the exploration term: without it any ranking that reads `uses` converges to a monoculture, and an item that was never surfaced is not evidence either way. Set to 0 to restore the pure-popularity ordering |
| `[memory]` | `steering_chars` | 6000 | characters the whole "Constraints, decisions, preferences" section may render (R1). `steering_slots` alone is not a budget: a live item renders at ~445 chars with its `mem:` provenance, so 25 slots is ~11,100 chars — 46% of a 24,000-char bundle — and reserving that size starved the plan, the knowledge bases and the gold standard while memory was truncated anyway. Ratified (pinned) items are exempt from the cap; `0` restores the slots-only behaviour |
| `[memory]` | `rules_enabled` | false | whether stage/path/playbook-scoped rules are appended to a brief's constraints (G5); off by default because it changes what every brief says |
| `[memory]` | `secret_guard` | `scrub` | what a write carrying a credential shape does at the memory door: `scrub` redacts it to `[REDACTED:<kind>]` (the HOLON-MEM v2 G2 contract — redact, never drop, because "a secret was mishandled here" is itself worth keeping); `reject` refuses the write with a remediation naming the indirection to store instead (an environment variable's NAME, never its value, resolved by `[secrets.dept.<slug>]` or the run's environment — a value that is itself a reference, `$VAR` or `name://…`, is not a credential shape and passes either way). `reject` is the stricter door for an instance that would rather an agent learn the pointer than have the secret neutralised after the fact |
| `[memory]` | `log_retention_d` | 0 (keep) | ONE shared window for every memory log table (`episodes`, `recall_log`, `context_log`, `usage_log`) — the tables that grow on every run and had no collection policy until wave B. It fills only slots still at 0: a per-table `[retention] *_days` value always wins, so the shared window can lengthen precision but never shorten a window the Chair named. `0` keeps everything, the file's convention |
| `[dream]` | `enabled` | false | whether the heartbeat runs the offline hindsight pass at all (0/false = off, the convention every ceiling uses) |
| `[dream]` | `auto_commit` | false | whether an approved-pass may commit without a reader; separate from `enabled` because an unattended write to memory is the thing the pass exists to avoid |
| `[dream]` | `limit` | 200 | most runs one pass will read, newest watermark first |
| `[dream]` | `lease_s` | 900 | how long a pass holds its scope. A pass that dies is reclaimed after this, so a crash costs one interval instead of the mechanism; it is about CONCURRENCY, not approval -- holding the scope while proposals wait on a reader would make the dream hostage to approval latency |
| `[healing]` | `incident_dept` | *(none)* | department that receives incident work, and the one excluded from smoke-incident routing; a value that names no department is a lint error (`config.name`), never a silent substitution. Empty means no spare -- every department is eligible, which is what the old default `"it"` accidentally did, because no department is called `it` |
| `[healing]` | `lease_expiries_for_incident` | 2 | expired runs of one stage before an incident opens |
| `[healing]` | `schedule_failures_for_incident` | 3 | consecutive schedule failures before an incident opens |
| `[healing]` | `doctor_every_min` | 30 | how often the heartbeat runs `holon doctor`; each failing check opens an incident (0 = never) |
| `[healing]` | `backup_every_h` | 24 | how often the heartbeat takes `holon backup` (0 = never); a failure opens an incident |
| `[healing]` | `backup_to` | `$HOLON_HOME/backups` | where scheduled backups go; point it at another disk or a synced mount, or a dead disk takes the backups too |
| `[healing]` | `keys_gc_every_h` | 0 | how often the heartbeat runs `holon keys gc` (0 = never). `holon keys gc` existed with no automatic caller, so the live instance accumulated 127 orphan Chair key files — one per scratch instance ever stood up — and nothing swept them. The sweep QUARANTINES to `keys.quarantine/` (never unlinks: a recovery is a `mv`, and a deleted key a live instance still uses would lock the Chair out), and it keeps what it cannot prove is dead. Off by default: a fresh install has no orphans and needs no sweep; the interval is the Chair's call |
| `[census]` | `config_backups_keep` | 3 | how many `holon.toml.*` backups to keep beside the live config when `holon census --scope instance --prune` runs. The live `holon.toml` is never a candidate. The instance root carried 15 of them on 2026-11-18, in two naming families, and no gate counted either |
| `[healing]` | `lint_every_min` | 30 | how often the heartbeat runs the rubric (`holon lint`) and opens one incident per failing RULE; 0 = off. The rubric was a gate someone remembered to run, not a sensor -- three defects sat in the tree while the heartbeat ran clean. Same cadence shape as `doctor_every_min` |
| `[healing]` | `dossier_per_tick` | 2 | how many automations the heartbeat gives a quality dossier on each tick; 0 = off (dossiers are only built when the Chair runs `holon lifecycle dossier`). A dossier is BUILT from the database -- measured writes, run history, the twice-run regression probe -- so it means nothing unless something keeps it current: measured live 2026-11-23, `dossier.build` and `Lifecycle.set_dossier` both existed and **0 of 125** automations had one, because the only caller was the manual command. Bounded per tick so a whole estate is covered over minutes rather than in one long stall. The sweep visits dossier-less rows, and -- since round 90 -- also rows that are attached but UNPROVED (`probed=0`), because the only producer of `probed=1` was `holon lifecycle dossier --probe`, which nothing calls: measured 2026-11-23, 125 dossiers and **0 proved**, so no automation could ever be flipped to production. A proved row and a retired one are the Chair's to refresh and are left alone |
| `[healing]` | `autoheal` | `true` | whether the doctor sweep may apply the repairs whose fix is a FACT rather than a judgement, and open `repair` work for the classes only a body can fix. The auto set is one row long and deliberately so: a setting that records which checkout migrated the instance, which the process is now running against (`code.root`). It never edits a unit, restarts a service or widens an authority -- those arrive as work in a department whose FILLED slots reach `repair`, with the exact replacement precomputed when the moved target resolves uniquely, and the missing hire named when no department can do it. Measured 2026-12-01: 24 doctor errors and 10 failed units on an instance that reported every one of them and repaired none |
| `[healing]` | `host_units` | `false` | whether the host sweep widens from the units that name THIS instance's `HOLON_HOME` to every systemd user unit on the machine. A dead `ExecStart`, a dead `WorkingDirectory`, a dead `PYTHONPATH` entry and a failed unit are findings either way; the width is the Chair's call, because a kernel that adopted no foreign unit must not page about somebody else's broken job (`holon automation adopt` is the opt-in that makes a unit this estate's business). Off by default, and the default holds |
| `[healing]` | `incident_repeat_threshold` | 3 | how many times ONE cause may open an incident before the recurrence itself becomes work: the next occurrence opens a `repair` in the department it keeps happening in, instead of another incident saying the same thing. 0 = off. This is the edge that turns an integrity finding into evolution work |
| `[healing]` | `incident_mint_cooldown_h` | 0 | hours a cause must wait after its last incident mint before the generator may mint the same cause again; persists across closure, so a resolver closing on recovery no longer re-opens the window every sweep. 0 = off. Suppressions are counted in `settings` (`mint_suppressed:*`) |
| `[roster]` | `enabled_cap` | 20 | maximum enabled recurring schedules; `schedule enable` refuses to light past it (the Chair's `--force` is the recorded escape). Read live, so re-sizing needs no restart |
| `[healing]` | `incident_mints_per_cause_per_day` | 0 | maximum incident mints for ONE cause (normalised `incident_key`) in any trailing 24h, counted from the mint ledger in `settings`. 0 = off. Together with the cooldown this is the per-generator admission at `_incident` (package item 6) |
| `[healing]` | `promotion_successes` | 3 | how many **independent** successes a variation needs before it may be grafted **past the skill rung** of the promotion ladder (skill → playbook → bylaw → law). A success is a distinct experiment `work_id` with a complete, improving Assay, so three attempts of one work are one success and three works are three. The count is derived from the assays and never stored. Reaching it also needs `[cadence] evolution_retry_days`, which is off by default -- until an operator sets a retry window the gate refuses, honestly, for want of successes rather than for a structural reason |
| `[healing]` | `build_regression_samples`, `build_regression_drop` | 10, 0.25 | judgments a harness build needs (per department) before its pass rate counts, and the drop from the previous build that opens incident work; 0 turns the check off (H10) |
| `[healing]` | `oscillation_fires`, `oscillation_window_h` | 3, 24 | how many times ONE heal act (same check + finding key) may actually fire inside the window before the sweep stops re-firing it and escalates to the Chair instead. Two rules that disagree — one rewriting X→Y, another Y→X on a stale read — otherwise ping-pong every sweep, each "healed" and immediately re-broken, and the ledger records two incidents, not one loop. A fire is counted only when the act mutated state or opened repair work, so a repair still in flight does not count. 0 disables |
| `[healing]` | `restart_cooldown_s` | 300 | how long a daemon auto-restart (a stale `isolation.broker_stale` or `telegram.serve` unit) is rate-limited to, per check. A restart is a real act on the estate, gated on a clean tree (`not code.dirty`) and followed by a health probe; the cooldown keeps a finding that keeps returning from bouncing the service every sweep. 0 = no cooldown |
| `[healing]` | `tick_lock_ttl_s` | 900 | how long a held `.tick.lock` may belong to one live holder before the next tick that finds it busy treats the holder as HUNG and opens a `tick.lock_hung` incident instead of silently returning `{"busy": True}`. `flock` already releases on process death; this is the live-but-wedged case. 0 = never alarm |
| `[retention]` | `runs_days` | 0 (keep) | days after a work closes before `holon gc` collects its run directories; a gold standard's or a judged run's `result.json` and `trajectory.json` are kept (H-14) |
| `[retention]` | `messages_days` | 0 (keep) | days before `holon gc` prunes old messages |
| `[retention]` | `dispatches_days` | 0 (keep) | days before `holon gc` prunes the dispatch ledger — the rows that say what every wake did and why it refused. **Off by default** (0). The window is a whole number of days, so **one day is the smallest it can express** — and one day covers the doctor's 2-hour crash window, so the liveness check never loses the evidence it reads |
| `[retention]` | `episodes_days` | 0 (keep) | days before `holon gc` prunes `episodes` — the rows behind "earlier runs of this work" (M-4). Off by default, like every window here: memory's own logs grew on every run with no collection policy, and at the measured rate that is ~1,500 rows a month |
| `[retention]` | `recall_log_days` | 0 (keep) | days before `holon gc` prunes `recall_log` — the recall sensor (M-2). Keep this long enough to see a stretch of zero-hit recalls; that stretch is the ranking defect's only symptom |
| `[retention]` | `context_log_days` | 0 (keep) | days before `holon gc` prunes `context_log` — one row per compiled bundle, carrying the sections kept and what was degraded |
| `[retention]` | `usage_log_days` | 0 (keep) | days before `holon gc` prunes `usage_log` — the item→reader edge written by migration 0007 (M-5's evidence, and the only thing that makes a ranking change measurable). Keep it at least as long as `context_log_days`: a reader edge whose query is gone explains nothing |
| `[retention]` | `backup_max_age_days` | 7 | `holon gc --apply` refuses without a backup newer than this; `--force` overrides |
| `[retention]` | `backup_keep` | 3 | backups kept past `gc --apply`; the heartbeat prunes the rest, so the newest three survive a failure run |
| `[gc]` | `archive_run_detail_after_d` | 0 (keep) | days after a run closes before `holon gc --apply` moves its heavy JSON columns (`runs.telemetry`, `runs.failure_digest`) into `$HOLON_HOME/execution/archive/runs-detail.jsonl` and clears them. The thin summary — status, exit code, duration, tokens, cost, failure class, trace id — stays on the row, and `events` is never touched: the hash chain is append-only forever. `gc` (dry run) reports the count as `run_details.rows`; `--apply` reports `details_archived`. Off by default like every window here; 14 is the value the observability phase-2 audit recommends for a long-running instance |
| `[gc]` | `archive_dispatches_after_d` | 0 (keep) | days before `holon gc --apply` snapshots TERMINAL dispatch rows (`finished_at` set — an active wake is never collected) into `$HOLON_HOME/execution/archive/dispatches.jsonl`, one JSON object per row, then deletes them from `work.db`. The dispatch ledger is ~95% `refused` noise on a live estate and was the table growing without bound. The archive keeps every column an operator reads (ids, stage, outcome, why, run/trace ids, timestamps); `events` is untouched. Dry run reports `dispatch_archive.rows`; `--apply` reports `dispatches_archived` |
| `[gc]` | `archive_outputs_after_d` | 0 (keep) | days before `holon gc --apply` moves aged outputs' heavy columns (`body`, `documentation`) into `$HOLON_HOME/execution/archive/outputs.jsonl` and replaces `body` with a small stub naming the archive — `body` is `NOT NULL` by schema, so the column is never cleared, only swapped for a self-describing pointer. The row itself (summary, kind, task/run ids, verified flags) stays: the ledger keeps its shape and loses its weight. Dry run reports `output_archive.rows`; `--apply` reports `outputs_archived` |
| `[db]` | `wal_checkpoint_every_min` | 60 | how often the heartbeat checkpoints the WAL back into the main database (`PRAGMA wal_checkpoint(TRUNCATE)`), keeping the `-wal` file bounded; 0 = never |
| `[db]` | `lock_contention_ms` | 1000 | `holon doctor` warns (`db.lock_contention`) when a single write waited longer than this for the write lock since the last heartbeat flush — the signal a sweep is holding the lock across slow I/O |
| `[db]` | `lock_contention_busy` | 200 | `holon doctor` warns (`db.lock_contention`) when more than this many writes contended for the lock since the last heartbeat flush |
| `[supervisor]` | `max_workers` | 24 | the single-daemon supervisor's bounded dispatch pool size (production runs 20–50); each worker runs one prepared dispatch in its own process group, so a hung body is `killpg`ed on its own timeout and never takes the daemon down |
| `[supervisor]` | `per_dept_fairness` | 1 | how many concurrent workers ONE department may hold at once (0 = no per-department cap, only the global `max_workers`); a fairness semaphore so one busy department cannot starve the rest — 1 is the Phase 16A default so competing ventures share the pool instead of one dept filling all 24 slots |
| `[supervisor]` | `tick_every_s` | 120 | the in-daemon sweep cadence — how often the supervisor runs the kernel's own `tick` (recover dead runs, fire due schedules, feedback loops), the work the old `holon-tick.service` oneshot did every two minutes |
| `[supervisor]` | `drain_timeout_s` | 30 | how long a graceful shutdown (`SIGTERM`/`SIGINT`) waits for in-flight runs to drain before `killpg`ing stragglers and checkpointing the WAL |
| `[supervisor]` | `drift_check_s` | 10 | how often the supervisor re-reads the code digest; a change on a CLEAN tree (`not code.dirty`) drains active work and reloads the children, permanently clearing `isolation.broker_stale` and stale adapter drift. 0 = never watch |
| `[supervisor]` | `restart_backoff_s`, `restart_backoff_max_s` | 1, 60 | the base and ceiling of the exponential child-restart backoff (`base * 2**(n-1)`, capped); a crashed child is restarted after this delay |
| `[supervisor]` | `restart_breaker` | 5 | how many consecutive young crashes trip a child's restart circuit breaker (the child is left stopped, `broken`, rather than crash-looping forever); a child that stayed up past 30 s resets the count |
| `[supervisor]` | `shutdown_hard_s` | 75 | last-resort stop escape, armed when `SIGTERM`/`SIGINT` first arrives: if `run()` has not finished this many seconds later — e.g. a `tick_fn` sweep that cannot be interrupted mid-flight — the process exits rather than let systemd's `TimeoutStopSec` end the stop with `SIGKILL` (measured live 2026-12-07: a 90 s timeout kill). Keep it comfortably under the unit's `TimeoutStopSec`; `0` disables the escape |
| `[supervisor]` | `watchdog_every_s` | 0 | how often the supervisor pings `WATCHDOG=1` to systemd; 0 = off — except under an armed systemd watchdog (`WATCHDOG_USEC` exported, as the shipped `holon.service`'s `WatchdogSec` does), where the daemon pings at a quarter of the armed window instead, because 0 there is a guaranteed kill every window; the out-of-tick `holon-watchdog.{service,timer}` is the N-1 liveness backstop either way. Phase 16A: the ping is TICK-COUPLED — it is sent only while a tick has completed within `max_tick_stale_s`, so a wedged-but-alive supervisor stops answering and systemd's watchdog finally fires |
| `[supervisor]` | `max_tick_stale_s` | 300 | the tick-coupled watchdog bound: `WATCHDOG=1` is sent only when a tick completed within this many seconds (measured on the monotonic clock; a `tick_fn` that blocks longer goes stale and the pings stop — that is the point, systemd restarts a wedged daemon instead of being lied to). 0 disables the coupling (always ping, the pre-16A behaviour) |
| `[supervisor]` | `detached_spawn_cap` | 4 | the hard per-tick semaphore on DETACHED `python -m holon …` children — the fallback path a manual `holon tick` takes when no supervisor pool is wired. Past the cap a firing is reported `deferred: detached spawn cap` rather than forked; 0 = unbounded (pre-16A behaviour) |
| `[supervisor]` | `unhealthy_escalate_s` | 300 | how long a supervised child may stay unhealthy (readiness probe failing) before the daemon opens an incident for it — a wedged service is never a silent `Restart=always` mask |
| `[supervisor]` | `watch_probe_interval_s` | 300 | the inline integrity probe cadence (`planes/platform/watch_probe`): `.clock/last_tick` freshness, `PRAGMA quick_check` + `synchronous=FULL` on holding + every venture/service shard, external-unit health, and child-service state — alerts route through `[notify]` and `immune_incidents`. 0 = off |
| `[supervisor]` | `prestart_migrate` | `true` | the Phase 24A pre-start guard (`holon/execution/premigrate.py`): before `supervisor run` builds its Kernel it finds every `work`/`memory` shard with pending migrations, takes an online `.backup()` snapshot of each into `var/backups/pre-migrate/<ts>/` (mode `0700`, last 5 kept), applies `db.migrate`, and verifies `PRAGMA quick_check`. A failed snapshot or migration refuses the start — one `db_migrate_failed` record, exit 1 — instead of the `SchemaBehind` → `Restart=always` crash-loop measured live on 2026-12-22 (0050/0051). `false` disables the guard (the Kernel's R7 refusal then stands alone) |
| `[watch_probe]` | `external_units` | `["holon-runner.service"]` | host units the inline probe observes PASSIVELY via `systemctl --user is-active` — `BRIDGE_EXTERNAL_SYSTEM` units that genuinely cannot live inside `holon.service` (remote/privileged work). The probe reports `failed`/`inactive` as findings; it never starts, stops, or edits them |
| `[graph]` | `approval_stale_ttl_h` | 0 (off) | hours a DELEGATED approval (`emp:` approver, still `ready` — never `claimed`, never the Chair) may wait before the heartbeat's expiry sweep retires the row: the approve stage is cancelled with a recorded reason and its work moves to `needs_input` for a fresh plan. 0 = off, the file's convention for an unnamed window — expiry is a Chair act (`holon approval expire-stale`) until an operator names a number. Chair-routed approvals are never eligible: `awaiting_chair` ageing is reported by `graph.approval_stale`, not cleared |
| `[work]` | `approve_sla_hours` | 0 (off) | hours a plan may sit at `approve` before `holon doctor` warns (`approve.age`), naming the department and the oldest row's age. **Off by default**, for the same reason `[memory] review_days` is: the window is a judgment about how fast this organization's world moves, so the machinery ships and the Chair names the number. Measured 2026-11-26: 23 plans waiting in ONE department, oldest 2026-11-22, and nothing anywhere said so — the 2026-11-25 architecture round named approve-queue starvation the top bottleneck and listed its causes (no criticality key, no parent walk, no authority scope, no notification, no escalation SLA); this row is the last of the five. A check that fired on a window nobody set would fire on the backlog the day it landed, so the default is silence. 0 = off |
| `[pilot]` | `depts` | [] | pilot departments: anything the grade floor puts at G3 (outside reach) floors at G4 instead — the Chair approves each job, one by one; imported outside-reach operations also start disabled (I1) |
| `[secrets.dept.<slug>]` | `<ENV VAR>` = path | (none) | a department's secrets (G8): each key names an environment variable and points at a 0600 key file, resolved into the run's environment at claim — the value never lives in config; a key file that cannot be read refuses the run, never runs it with an empty string |
| `[automations]` | `untracked_timer_prefixes` | `["holon-"]` | the systemd-user timer name prefixes `holon doctor` treats as this estate's business (`automation.untracked_timer`): a live timer matching a prefix that is neither adopted nor one of the kernel's own units is a blind spot the registry exists to name. Instance-specific prefixes — a department's own timer family — belong in the instance's `holon.toml`, never in the kernel's defaults |
| `[admit]` | `enabled`, `enforce` | `true`, `true` | the universal admission gate (`holon/integrity/admit.py`, `holon admit`): every NEW or MODIFIED script/plugin/skill/automation must pass the battery — syntax, no host paths, no raw store writes, no plaintext secrets, `.venv`-resolvable imports, readable file mode, valid manifest, no duplicate cron clock, and a runnable smoke probe — before a creation seam (`task script`, `operation add`, `plugin add`, `skill new/fork/promote`, `automation adopt`, `schedules.insert`) lets it go active. `enabled=false` turns the feature off; `enforce=false` keeps `holon admit` usable as a checker but stops the seams from refusing. Files that predate the gate are grandfathered: their bytes are baselined on first sight and pass untouched until modified (a content-hash verdict cache in `settings` makes re-checks free). Refusals carry a structured repair envelope — `error_code`, `file:line`, the invariant, exact fix steps, a copy-paste command |
| `[admit]` | `enforce_after` | `""` (kernel constant) | ISO-8601 grandfather epoch: files whose mtime predates it are pre-gate legacy. Set it to the deploy timestamp at rollout so everything that exists then is baselined; anything newer must pass the battery |
| `[admit]` | `timeout_s` | 30 | seconds each smoke probe may run in the isolated sandbox (temp `HOLON_HOME`, scrubbed env) before `smoke_failed`/`smoke_timeout` refuses |
| `[admit]` | `skip_smoke_kinds` | `[]` | admission kinds exempt from the smoke-probe requirement (e.g. `["plugin", "unit"]` for manifest-only payloads) |
| `[anti_entropy]` | `max_module_loc` | 0 (off) | lines past which `holon doctor`'s `entropy.structural` check flags a `.py` module under `departments/` or `capabilities/` as an emerging monolith. `0` turns the size check off; known tracked exceptions (kernel files, audited giants) are named as path substrings in `allowlist`, never by editing the check |
| `[anti_entropy]` | `allowlist` | `[]` | path substrings exempt from EVERY anti-entropy finding — the register of known, reviewed exceptions. An entry is a claim "a human has looked at this file and accepts its size/imports/fork status"; keep it short and named for what it excuses |
| `[anti_entropy]` | `dup_similarity`, `dup_min_lines` | 0.70, 60 | the near-duplicate fork detector's two knobs: a cross-department pair of `.py` files is a finding when their comment-stripped line fingerprints reach `dup_similarity` (SequenceMatcher ratio) AND each carries at least `dup_min_lines` code lines — below that a file is too small to be a fork, only a coincidence |
| `[governance]` | `operation_auto_approve` | `false` | pre-authorize ONE narrow class of operations: `risk=low` AND the `script` lane AND a command the outside-reach witnesses cleared AND judged internal AND floor ≤ G2 — the class a delegated approval queue was measured to starve. When on, `operation add` approves such a row itself, recorded `decider="policy:operation_auto_approve"` so the ledger says the POLICY signed, never a person who did not; everything costlier still waits for its approver. Off by default: an instance that never names the key changes nothing |
| `[governance]` | `graduate_min_runs`, `graduate_min_score`, `graduate_min_reuse`, `graduate_recurring_runs` | 3, 8, 2, 50 | the `cap graduate` admission bar, applied twice: `scan` only queues a candidate that could survive it (enough runs, cross-department reuse OR proven recurring stability), and the merge-audit auditor (`graduation.audit`, on `[cadence] merge_audit_every_h`) re-applies it at decide time. A candidate queues and auto-approves only with `graduate_min_reuse` departments behind it or `graduate_recurring_runs` proven runs; anything less is rejected as noise |
| `[governance]` | `authority_demote_ttl_h` | 168 | hours an earned per-class `demoted:` authority row may shadow the approver's `*` ceiling before `Org.sweep_authority` deletes it and the wildcard applies again. A demotion is a bounded signal, not a life sentence: without the TTL a G1 row on `improvement` bounces every higher-grade plan in that class up to the CEO/Chair forever (measured live as `authority.shadowed`). The demotion still counts in `approver_track_record` — expiry restores the ceiling, it does not erase the record. Rows the Chair set by hand (`reason` not starting `demoted:`) never expire. 0 = off |
| `[governance]` | `internal_approve_max_grade`, `internal_approve_classes` | 0 (off), `["improvement","incident"]` | the policy-gated internal approval: a ready `approve` row at or under the grade ceiling inside the named classes is decided by the heartbeat itself, recorded `decider="policy:internal_approve"` — the same escape `operation_auto_approve` uses. Plans carrying an `apply` payload, a `command`/`cron`, or `kind=decompose` are NEVER auto-decided: those are kernel side effects (an operation arms a schedule, an authority apply widens a ceiling) and stay for a person. 0 = off |
| `[intake.dept.<slug>]` | `grade_floor`, `task_classes` | G1, any | G4, the Chair-key-free external intake: a department's intake key may file work into **that department only**, at or below `grade_floor` (G0–G4) and only in the named `task_classes`. The key is issued by `holon intake key <dept>` and lives with the scanner; only its hash is stored. It can file and nothing else: it never approves, never decides, and reaches no other command |
| `[breaker]` | `class_checks.<failure_class>` | *(unset)* | the `[checks.class]` entry whose passing re-arms a gate for that failure class. `enter_probing` refuses a row with a blank `check_id`, and a gate a RUN failure creates has none, so without this every operational gate could only be cleared by `holon lifecycle release` — which makes R3's "a gate opens when a repair is verified, never because time passed" unreachable for the classes that actually gate (`permission`, `missing_dependency`, `invalid_configuration`, `tools_refused`, `command_error`). The name must resolve to a `[checks.class]` entry that EXISTS: the heartbeat runs it, and a name nothing runs would leave the gate un-re-armable again. An unset class binds nothing and keeps the Chair's release as the path. The default stays unset ON PURPOSE (v2.1.2): binding a class to a repair check is the Chair's autonomy grant — it decides that a passing probe may re-arm a gated subject — so the kernel ships no default bindings and an instance that wants one writes both halves (`[checks.class.<name>]` + `class_checks.<class>`) itself. Until then the `unbound_probe_*` sweep below is the built-in recovery: an unbound gate spends a bounded probe budget re-testing the subject, and only a subject that fails every probe stays gated for the Chair |
| `[breaker]` | `unbound_probe_after_s` | `900` | cooldown before an UNBOUND gate (no `check_id` — the failure class was never bound) is granted one automatic probe. The probe IS the test for a transient fault: measured live 2026-12-08, 129 such gates held claimable work waiting on per-subject `holon lifecycle release`. `0` probes on the next sweep with no wait |
| `[breaker]` | `unbound_probe_max` | `3` | the BUDGET of automatic probes one unbound gate may spend (`automation_gates.auto_probes`, migration 0043). A probe that fails re-locks through `record_probe_failure` and refreshes the cooldown; one that never runs still spends its probe and reverts through `revert_stale_probes`. A gate that spends the whole budget stays `gated` — a subject that failed every probe is broken, and `doctor breaker.unreleasable` keeps naming it until a check is bound or the Chair releases it. `0` disables the sweep entirely (pre-2026-12-08 behaviour: Chair release is the only exit) |
| `[breaker]` | `unbound_probe_batch` | `10` | most unbound gates one heartbeat sweep may release at once, oldest `gated_at` first — the sweep is housekeeping, not a thundering herd |
| `[healing]` | `allow_unisolated_exec` | `false` | whether machine checks may run when the isolation boundary is **absent**. A `[checks]` command in an agent-authored workdir otherwise executes with the kernel's own privileges -- the escalation the trust boundary exists to prevent -- so the kernel refuses rather than degrading silently, and an operator who genuinely wants unisolated checks (a scratch home, a test fixture) says so here. The posture is also named by `doctor`, so a silent fallback cannot be what ships. Off by default, and the default holds |
| `[healing]` | `breaker_enabled` | `false` | whether the per-subject circuit breaker is live. It keys on the SUBJECT (`template:`/`work:`/`employee:`/`schedule:`) rather than on the work, because recurring work gets a new work id on every firing — measured live 2026-11-21, one template had 286 works and 151 failed runs while its schedule read `failure_streak=0`, so a breaker keyed on the work could never engage. Off by default because the heartbeat imports the working tree: a gate that starts refusing claims on upgrade is a gate nobody tested. Thresholds live in `vocab.BREAKER_THRESHOLDS` (law 5), not here |
| `[healing]` | `run_failures_for_incident` | 3 | runs of one stage that ended without a valid result before an incident opens; past it the stage waits 10 min before the next try, doubling per failure (at most a day) |
| `[healing]` | `max_repair_in_flight` | 2 | ceiling on concurrent `repair` runs across the estate. An AUTHORIZED repair (a `repair` work the heal pass opened, marked by its `heal key:` intent) bypasses the subject-level smoke and operational/efficacy breaker holds that would otherwise re-lock the very finding it clears, but only while fewer than this many repair runs are going; past the cap the stage waits. `0` disables repair claiming. Cordon, `max_1_in_flight` and the F11 oscillation guard still bind a repair |
| `[cadence]` | `dept_retro_days` | 7 | how often a department retro may run over pending proposals |
| `[cadence]` | `dept_retro_min_proposals` | 1 | proposals needed before a department retro is due |
| `[metrics]` | `min_samples` | 5 | samples a rate needs before its bound counts |
| `[metrics]` | `verify_pass_rate_min`, `rework_rate_max`, `rejection_rate_max` | 0.5 each | a rate past its bound makes the department retro due (every `dept_retro_days`) without proposals, and the retro is told which; `_min = 0` / `_max = 1` turns a bound off. A rate's own maximum is 1.0, so `_max = 1` is off for a rate; `_max = 0` is the REAL bound "none allowed", not an off switch |
| `[metrics]` | `agent_share_max` | 1.0 (off) | the share of a department's work **in a body-waking lane**. The kernel does not know what a department is FOR: a department whose work is judgement work legitimately runs near 1.0, and a work that was proposed but never ran still counts. So the bound is **off by default** (`_max = 1` — a rate cannot exceed 1) and is the operator's dial; the metric is measured and shown either way |
| `[metrics]` | `cost_per_verified_result_max` | 0 (no cap) | the cost of one verified result: every run's cost in the window over the verified results. **Off by default** — the kernel does not know the price of a body run on this instance's model, so it cannot pick a ceiling for the operator. `0` is the repo's "no cap" value for a maximum, as in `[budget]`; set it to the price this organization will not exceed. Note the population: the numerator is every run (a full-lane work is three: plan, execute, verify) and the denominator is one verified result |
| `[metrics]` | `repeat_count_max` | 30 | how many times the department did its **single most frequent body-waking kind of job**. That repetition is the signal that the job is a command, not a judgement — the retro it opens is told the task class, so the steward can draft it (`holon bylaws draft`). An operation's own firings do not count: they share the operation's task class by construction, and the answer to an operation that fires all day is to move ITS lane to script |
| `[cadence]` | `dept_retro_breach_days` | 1 | days that must pass after a department retro before a **metric breach** may open another one. A breach opens a retro without waiting for the weekly `dept_retro_days` — a department out of bounds is reviewed within the day — but it is rate-limited on its own clock: a breach that persists would otherwise open a retro on every heartbeat, and a retro is work with a body behind it |
| `[cadence]` | `evolution_retry_days` | 0 (off) | days after a failed experiment before the Branch E intake may open another against the **same stated shortfall**. 0 = one experiment per shortfall, which is the default because a retry opens a body and the operator has not said a shortfall is worth three; setting it is what makes `promotion_successes` reachable. The intake also refuses while the department has a live `repair`/`retro`/`incident` work, so exploration happens where repair load is low |
| `[cadence]` | `failure_sweep_every_min` | 30 | how often the heartbeat runs the failure-class sweep, which re-reads the logs of runs that ended before the rule existed. A cadence rather than a per-tick run: the sweep's cost is its CANDIDATE population, and that population is a function of classifier coverage rather than estate size — measured 2026-11-25, 24 candidates against 969 failures because 977 of 1,001 runs are already named. Should coverage regress the population grows with it, and a 600-candidate scratch instance measured 19.2 s of identical work with the write lock held, starving every CLI invocation on the same file. The `unknown`-with-evidence term keeps the fixed point from re-reading settled rows; the cadence is what bounds the unsettled ones. 0 = off |
| `[cadence]` | `evolution_intake_every_min` | 0 (off) | how often the Branch E intake reads its sources (a metric breach, a repeated manual workaround, a proposal a body routed to its steward, a stalled objective, a recurring incident cause), records them in the variation ledger, and opens an experiment where none is in flight. **0 = off, the only default in this table that is not on**: every other cadence here buys a reading, and this one buys bodies. The ledger, the Assay and the three retention gates work with it off -- set it once an operator has read a few assays and decided the spend is worth it how often the Branch E intake reads its sources (a metric breach, a repeated manual workaround, a proposal a body routed to its steward, a stalled objective, a recurring incident cause) and records them in the variation ledger. 0 = off. It is a cadence rather than a per-tick run because every source except the incident count costs a `metrics()` pass per department, and `_department_retros` already pays that every tick; the ledger stays readable at any time with `holon variation list`, so the cadence costs freshness and nothing else|
| `[cadence]` | `probation_days` | 14 | days before a new hire's confirmation goes to their head |
| `[cadence]` | `friction_window_days` | 7 | the lookback the `agent_friction` intake source reads: runs that needed retries, ended failed or timed out, collected policy refusals, or averaged ≥30 tool calls per run state ONE shortfall per (department, stage kind) — the trajectory-optimization signal that `runs`' own columns never derived. 0 = the source reports nothing |
| `[cadence]` | `efficiency_audit_every_h` | 6 | hours between proactive-efficiency sweeps (`holon.execution.efficiency.audit`): token-cost outliers on healthy recurring schedules open bounded `efficiency-optimize` tasks, `idle_runs` consecutive zero-delta firings raise `schedules.backoff`, and verified skill/playbook upgrades are judged against before/after telemetry with auto-revert + quarantine on regression. Every outcome is capped per cycle (`[efficiency] max_tasks_per_cycle`, `backoff_max`, `quarantine_h`), so the audit itself cannot spend runaway tokens. 0 = off |
| `[cadence]` | `graduate_sweep_every_h` | 168 | hours between `cap graduate` sweeps: the same scan the command runs, queueing clean candidates into `merge-audit list` — proposals only, the auditor still decides. Weekly because a capability earns its telemetry over days and a re-sweep never rewrites a decided audit row. 0 = off |
| `[cadence]` | `merge_audit_every_h` | 24 | hours between autonomous merge-audit auditor sweeps (`holon.execution.graduation.audit`): pending `kind: graduation` reviews are re-validated against the `[governance] graduate_*` bar and the CURRENT bytes of their source — verified cross-department skills are promoted into the org-wide `skills/<name>/` layer (instance-local, reversible; a pre-existing layer holds as a conflict), units/scripts get the verdict only (their promotion is a distribution release), low-signal noise is rejected, and kernel-core proposals stay pending for the Chair. Non-graduation (critical) merges are never touched. 0 = off |
| `[cadence]` | `stagnation_every_h` | 24 | hours between unreflective-loop sensor passes (`holon.execution.efficiency.stagnation_scan`): a department that DECLARES objectives (`[dept.<slug>] objectives`) and whose recurring work keeps firing (≥3 firings in 7d) with ZERO artifact-verified outputs (`outputs.verified=1`) for two consecutive scans is stagnant — a cross-department synthesis work opens and ONE Tier-1 briefing row queues (deduped by `[notify] briefing_t1_cooldown_h`). Progress resets the streak. Departments without declared objectives are never flagged: the kernel does not know what a department is FOR. 0 = off |
| `[cadence]` | `class_check_every_min` | 0 (every tick) | minutes between runs of the `[breaker] class_checks` probe sweep inside the guards loop. The bound checks are estate-wide health scripts — measured live, one ~23 s command ran inside EVERY 2-minute tick. The cadence throttles only the probe EXECUTION: binding validation still runs every tick, and a skipped probe can only delay a gate's re-arm — the fail-safe direction — never admit work a check would have refused. Guard rows and invariant bindings are unaffected: they are per-record enforcement, not the estate-wide re-arm sweep. 0 = every tick |
| `[cadence]` | `stagnation_fail_rate` | 0.6 | the sensor's second leg: a department is also stagnant (`failure-bound`) when at least this fraction of its runs in the 7-day window ended failed/timeout/abandoned — a mostly-dead loop reads healthy under verified-outputs alone whenever one run gets lucky |
| `[budget]` | `unlimited` | `false` | **disarm every ceiling at once** (R3, 2026-11-21). The Chair's ruling was that nothing may be capped: the infrastructure can remain, but everything must be limitless and autonomous. `0` already means no cap for each ceiling, so an instance that declares nothing is already unlimited — but a real instance declares NUMBERS, and disarming it meant editing the global block AND every `[budget.dept.<slug>]` override. This one flag reaches all of them: `over_budget()` returns nothing and `max_script_spawns_per_tick` reads as 0, while every declared value is left in place so re-arming a single ceiling is still a value edit rather than a code change. Off by default, because a kernel upgrade must not silently disarm a ceiling the Chair set |
| `[budget]` | `max_running_per_dept` | 0 (no cap) | runs a department may have in flight; `[budget.dept.<slug>]` overrides |
| `[notify]` | `command` | "" (off) | run on each heartbeat that finds something new for the Chair; `{message}` is the text and `{digest_json}` the structured rows (an adapter fills these in, e.g. a chat CLI). A payload too large for one exec argument travels out-of-band instead: the placeholder becomes an `@/path/to/file` the receiver reads, and `{stdin}` anywhere in the command pipes a `{"message", "digest"}` JSON envelope to the child's stdin. The digest itself is bounded (`digest._DIGEST_ROWS_MAX`/`_DIGEST_BYTES_MAX`) with an honest "N more" tail row |
| `[notify]` | `dropped_marker` | "" (off) | text the command prints when it had nowhere to deliver. Exit 0 is the contract's proof of delivery, but a command that treats "nothing is configured" as a successful no-op exits 0 having delivered nothing. Name that text here and the heartbeat records a failed send and retries the digest instead of advancing its cursor. |
| `[notify]` | `briefing_every_h` | 12 | hours between Tier-2 executive briefings (`holon.execution.briefing`): pending items batch into ONE synthesized report — health pulse, autonomous wins, ranked decisions with exact commands, bounded under 3,400 chars — instead of a per-heartbeat raw dump. Tier-1 interrupts (queued P0 rows, ready G4 approvals, incidents open past `briefing_incident_h`) still fire immediately. The `notify_seq` cursor advances only on a successful send, so enabling this over a frozen cursor yields one baseline briefing, never a backlog replay. 0 = send whenever anything is pending |
| `[notify]` | `briefing_t1_cooldown_h` | 6 | minimum hours between repeats of the SAME Tier-1 key — a detector that keeps firing must not page every heartbeat. 0 = no cooldown |
| `[notify]` | `briefing_incident_h` | 24 | an incident open longer than this many hours is a Tier-1 interrupt: unrecoverable until treated as one. 0 = incidents never escalate on age |
| `[notify]` | `max_silence_h` | 26 | `holon doctor` warns (`notify.lag`) when items wait for the Chair and the last successful send is older than this — or never happened — so a blacked-out channel cannot go unnoticed for weeks. Only meaningful with `command` set; 0 = off |
| `[notify]` | `seq_lag_events` | 20000 | `holon doctor` warns (`notify.lag`) when the `notify_seq` cursor trails `max(events.seq)` by more than this many events — sends held or failing behind a cursor that is not advancing. 0 = off |
| `[notify]` | `failing_streak` | 3 | `holon doctor` errors (`notify.failing`) when this many consecutive `notify` sends all failed — the Chair is not being reached at all. 0 = off |
| `[runtime_log]` | `max_mb` | 32 | rotation threshold for the runtime telemetry files — `execution/runtime/logs/runtime.jsonl`, `execution/runtime/dispatch.log`, and every sibling append; past it the file rotates to a timestamped sibling beside it. 0 = never rotate |
| `[runtime_log]` | `keep` | 8 | how many rotated `*.<stamp>.*` siblings are kept per telemetry file before the oldest is deleted |
| `[events]` | `cooldown_s` | 300 | an event operation (`operation add --on event:<pattern>`) fires at most once per this many seconds; the runtime that saw a matching event calls `holon operation fire` |
| `[conversational]` | `enabled` | `false` | whether the conversational service runs. Separate from `agents` because a surface with an empty allowlist and `enabled: true` is a service that starts, passes its health check and refuses everyone |
| `[conversational]` | `agents` | `[]` | **the allowlist**: employee ids that may hold a thread (the CEO and the HODs). A new employee is not reachable from the phone until someone adds them here -- the same shape as `[chair] channels` deciding who may run Chair commands |
| `[conversational]` | `socket` | `""` | the agent-runtime socket the client attaches to. Empty means no runtime, and every thread refuses rather than answering from nowhere |
| `[conversational]` | `max_sessions` | `8` | the ceiling on live sessions, so a burst of topics cannot exhaust the runtime. Idle sessions evict oldest-first; a live one never does |
| `[conversational]` | `bot` | `""` | the other surface's bot username, as the dashboard names it when it points a reader at the conversational surface (D-7). Empty means "the conversational bot": the adapter cannot learn another token's username without a network call, and a host-specific name belongs in the instance, not the code |
| `[ux]` | `doctor_cache_ttl_s` | 20 | seconds a `holon ux pulse` doctor summary may be reused from `$HOLON_HOME/runtime/ux/doctor.json` — the full pass measured ~30 s, so operator surfaces share one cached verdict instead of re-paying it per refresh. The cache is a file, not the database, so `--mode ro` reads and writes it alike. An expired cache is served stale by a read (never re-run inside one); the refresh belongs to a writer. 0 = never cache |
| `[web]` | `access_team_domain`, `access_aud`, `allowed_emails`, `access_jwks_url`, `lockscreen_mode`, `login_rate_limit`, `login_rate_window_s`, `api_rate_limit_per_min`, `jwt_ttl_s` | `""`, `""`, `[]`, `""`, `"tunnel"`, `5`, `300`, `180`, `28800` | the web console's identity gates. **Access (Wave 2):** a non-loopback `Host` is admitted only with a `Cf-Access-Jwt-Assertion` whose RS256 signature verifies against the team's JWKS (`https://<team>.cloudflareaccess.com/cdn-cgi/access/certs`, or `access_jwks_url` where set), whose `iss` names the team, whose `aud` matches `access_aud`, and — when `allowed_emails` is non-empty — whose `email` is on the list. Empty team/aud means no Access application is configured. **Lockscreen (Wave 3, P0):** `lockscreen_mode` is `tunnel` (gate non-loopback Hosts only — the default, so loopback dev/unit tests are unaffected), `always` (every Host, loopback included — the live tunnel deployment), or `off`. Every route (`GET /`, `/assets/*`, `/api/*`, `POST /api/*`) then requires a verified HS256 JWT session cookie (issued by `POST /api/auth/login` against the 0600 `$HOLON_HOME/web_auth.json` store — never in this file); mutations also carry the `X-Holon-Session` CSRF token. `login_rate_limit` failed logins per `login_rate_window_s` seconds per client IP lock the IP out with `429` + `Retry-After`; `api_rate_limit_per_min` caps general `/api/*` load (0 = off); `jwt_ttl_s` is the session-cookie lifetime. Forwarded client IPs (`CF-Connecting-IP` / `X-Forwarded-For`) are trusted only when the direct TCP peer is loopback. Env vars `HOLON_WEB_ACCESS_TEAM_DOMAIN`, `HOLON_WEB_ACCESS_AUD`, `HOLON_WEB_ALLOWED_EMAILS`, `HOLON_WEB_ACCESS_JWKS_URL`, `HOLON_WEB_LOCKSCREEN_MODE`, `HOLON_WEB_LOGIN_RATE_LIMIT`, `HOLON_WEB_LOGIN_RATE_WINDOW_S`, `HOLON_WEB_API_RATE_LIMIT_PER_MIN`, `HOLON_WEB_JWT_TTL_S` override the file. Set the password with `holon web set-password` (chair) |
| `[chair]` | `channels` | [] | `<platform>:<user id>` refs whose channel messages are the Chair's (H8); a runtime that fronts a channel may run Chair commands only for one of these — the broker still forbids agents every Chair command |
| `[pricing]` | `models` | `{}` | optional per-model fallback pricing table (`[pricing.models."<model>"]` with `input_per_1m` and `output_per_1m`) used when a driver reports token counts without an explicit cost; when neither exists, `runs.cost` stays `NULL` (never coerced to `0.0`) |
| `[budget]` | `max_runs_per_dept_per_day` | 0 (no cap) | runs a department may START in 24 hours; its stages wait on the board beyond it. This is the runaway bound: a department in a failure loop cannot spin for ever |
| `[budget]` | `max_results_per_dept_per_day` | 0 (falls back to `max_runs_per_dept_per_day`) | runs a department may DELIVER in 24 hours — only runs that produced a result count. This is the budget of work, and it is separate from the attempt ceiling above because the two answer different questions. Measured live 2026-11-12: `oss-growth` had 5 runs and 0 results in 24h (4 crashed, 1 timed out) while its seven scheduled operations could not start, because the failures had spent the allowance the operations needed. A body that ran and REPORTED a failure did its job; a body that died produced nothing and must not be charged for work nobody received |
| `[budget]` | `results_cap_blocks` | `true` | whether the **results** ceiling stops work. `true` is the behaviour every instance had before the key existed. `false` keeps the ceiling as a thing to REPORT and takes it out of `over_budget()`, so a department that has delivered its allowance keeps working; the concurrency and attempt ceilings are unaffected either way, because those are runaway bounds and the results ceiling is not. Measured live 2026-11-16: `executive` sat at 12 of 12 delivered with **109 ready stages waiting**, and `community-loo` at 40 of 12 with 52 — two departments shut out of their own work by their own success |
| `[budget]` | `tokens_per_run` | 0 (no cap) | per-run token cap compiled into `policy.json` (H5); `[budget.dept.<slug>]` then `[budget.employee.<id>]` override, last wins. **It binds only where the driver declares a `usage_line`** — that regex is the only thing that records `tokens_in`/`tokens_out` on a run, and `drivers.execute` expects a harness that ran out of budget to be killed with the reason on stderr. On a driver with no `usage_line` nothing measures the tokens, so the cap cannot stop anything and this dial is advisory. Measured live 2026-11-16: 781 runs across the four drivers in use, **not one carrying a cost**, while the one adapter that does declare it was not in use. `holon lint` reports `adapters.usage_line` for any adapter that neither declares it nor says why not |
| `[budget]` | `cost_per_run` | 0.0 (no cap) | per-run cost cap in the invoice currency. Same overrides, and **a stronger precondition than `tokens_per_run`**: reporting *tokens* is not enough -- the harness must also print a cost figure (`total_cost_usd` or `cost` in its JSON summary) for the kernel to record. `usage_from_lines`, the per-call path a driver's `usage_line` takes, always yields `cost = None`, so a driver that reports tokens through a usage line still records no cost. Measured live 2026-11-16: `execute` and `verify` runs carry 218K and 474K tokens between them and **not one row in the table has a cost** -- the harnesses in use write `learnings`/`summary`/`proposals` in `result.json` and no cost field at all. Until one does, this dial cannot bind and is advisory |
| `[budget]` | `max_tokens_per_dept_per_day`, `max_usd_per_dept_per_day` | 0, 0.0 (no cap) | cumulative 24-hour department token and USD ceilings enforced via `BudgetLedger` reserve/reconcile admission (`over_budget()`), where unknown/unsettled liability never counts as zero |
| `[budget]` | `reservation_tokens_per_run`, `reservation_usd_per_run` | 0, 0.0 (fallback to `tokens_per_run`/`cost_per_run`) | conservative per-run admission allowance reserved at `claim()` before actual run usage is reconciled |
| `[scope]` | `roots` | [] | paths every employee may work in beyond its work's workdir; `[scope.dept.<slug>]` adds a department's own (§8) |
| `[scope]` | `commands` | [] | extra shell commands every stage may use (a sandboxing harness grants them) |
| `[scope]` | `act_commands` | [] | extra commands for the execute stage only |
| `[scope]` | `readonly` | [] | instance-owned directories declared for placement only — `doctor scope.stray` counts them as named, and NOTHING else reads the key: no agent reach is granted (that is what `roots`/`[isolation] reads` are for). For `archive/`, `state/`, `supervisor/` and kin that must exist at the instance root without becoming writable surface |
| `[checks]` | `commands` | [] | commands the kernel runs in the workdir after every execute; `[checks.dept.<slug>]` and `[checks.class.<task_class>]` add their own (§9) |
| `[checks]` | `timeout_s` | 600 | per check command |
| `[checks]` | `cache_reusable` | false | warm-skip identical passing machine checks when git HEAD, scoped files, rules digest, and work instruction are unchanged |
| `[checks]` | `sandbox` | "none" | optional OCI runtime (`"docker"` or `"podman"`) to run machine checks isolated with `--network=none --read-only --cap-drop=ALL` |
| `[checks]` | `sandbox_image` | "python:3.12-slim" | OCI container image used when `[checks] sandbox` is `"docker"` or `"podman"` |
| `[lanes]` | `fast` | true | allow the fast lane (§10); off sends all work through the full pipeline |
| `[lanes]` | `script_timeout_s` | 600 | how long the kernel lets a script operation run |
| `[lanes]` | `max_body_firings_per_day` | 4 | how many times a day an operation may fire before a body-waking lane is refused. A body on every firing is the most expensive mistake the system can make: a `*/5` job is 288 sessions a day. The bound is the arithmetic, not the classifier's opinion, so it holds whether or not a decision model is configured; `--why` is the escape |
| `[lanes]` | `external_p_max` | 0.5 | the decision model's probability that a job reaches outside the organization above which intake runs it full and an operation is floored at G3 |
| `[classifier]` | `url`, `model`, `key_file` | "" (off) | the decision endpoint, the model for choice and yes/no questions, and the 0600 file its key is read from (§10) |
| `[classifier]` | `noul_model` | "" | an optional cheaper yes/no-only model, used when every question is yes/no (the rubric judge) |
| `[classifier]` | `key_var` | "" | the variable name to read from a key file that holds MANY pairs, so an unrelated provider's token is not sent: the one named pair wins, and a single-pair file is taken as itself |
| `[classifier]` | `timeout_s` | 15 | per decision call; a timeout is "no opinion" and takes the safe default |
| `[classifier]` | `min_confidence` | 0.8 | below it, a lane or routing choice falls back to the safe default (full, or the executive) |
| `[classifier]` | `pass_p` | 0.85 | the probability every rubric criterion must reach for a result to close without a verifier |
| `[classifier]` | `pass_p_by_model` | {} | per-model thresholds, consulted instead of `pass_p` when the model that ANSWERED is a key here (exact id, or the stem if the id carries a tag). Two models' probabilities are not on one scale (the live instance pins pplx-flash-v13-q4 at 0.62 and d3-nano at 0.5) — so reusing the primary's bar moves every boundary on the day the fallback starts serving. Unknown model takes `pass_p`; a judge that raises closes no work, so an unresolvable threshold must not become a second outage |
| `[metrics]` | `rubric_agreement_min` | 0.8 | the share of rubric-passed results a sampled verifier also passes; below it the department retro is due |
| `[isolation]` | `agent_user` | "" (off) | the Unix user agents run as (§11); off, they run as the kernel's user and `holon doctor` warns |
| `[isolation]` | `require_memory_isolation` | false | when true, refuses dispatch to any driver declaring `memory_isolated = false` (prevents silent cross-run memory bleed) |
| `[isolation]` | `broker`, `runner` | `@holon-broker-<instance>`, `@holon-runner-<instance>` | the abstract Unix socket names of the broker and the runner |
| `[isolation]` | `grants` | [] | trees the agent user may write beyond the departments' `[scope]` roots (workdirs, harness homes) |
| `[isolation]` | `reads` | [] | trees it may only read (beyond the kernel distribution and the drivers' binaries) |
| `[isolation]` | `worktrees` | `false` | run `execute` stages targeting a git repository in a per-run git worktree under `$HOLON_HOME/execution/runtime/worktrees/` with three-dot diff attribution |
| `[isolation]` | `path_claims` | `false` | enforce cooperative path-claim fencing across concurrent `execute` runs declaring `writes` |
| `[classifier]` | `fallback_url`, `fallback_model`, `fallback_key_file`, `fallback_timeout_s` | "", "", "", 330 | a second decision endpoint for decisions that can wait (the rubric judge, inside a dispatch), tried when the first fails; never on the Chair's terminal or the heartbeat |
| `[smoke]` | `checks` | [] | `[[smoke.checks]]` tables (`name`, `cmd`, `critical`, `timeout`, `reason`) for everyone; `[[smoke.dept.<slug>.checks]]`, or `[smoke.dept.<slug>] file` (a TOML file of `[[checks]]` kept with the department's code), per department (§13) |
| `[smoke]` | `every_min` | 30 | how long smoke results stay fresh; `holon doctor` re-runs them after that |
| `[smoke]` | `timeout_s` | 60 | per check, unless it sets `timeout` |
| `[playbooks]` | `refine_after` | 5 | runs on one playbook version before its refinement is due anyway (§12) |
| `[playbooks]` | `min_judged` | 2 | judged results a criterion needs before a low average makes refinement due |
| `[playbooks]` | `class_after` | 3 | verified results in a department's task class before its first playbook is written |
| `[efficiency]` | `token_recent_runs` | 3 | recent done instances of a recurring schedule averaged against its baseline for the outlier check |
| `[efficiency]` | `token_baseline_runs` | 12 | how many older done instances form the baseline an outlier is measured against |
| `[efficiency]` | `token_outlier_mult` | 2.0 | recent-average tokens must exceed baseline × this before an `efficiency-optimize` task opens |
| `[efficiency]` | `idle_runs` | 3 | consecutive zero-delta firings before a schedule's cadence backs off |
| `[efficiency]` | `backoff_step` | 1 | extra cron windows added to `schedules.backoff` per idle audit (0 freezes backoff) |
| `[efficiency]` | `backoff_max` | 12 | ceiling on `schedules.backoff`: a daily job can reach weekly, never slower |
| `[efficiency]` | `wake_backoff_step` | 1 | extra cron windows a `wake` schedule's `backoff` climbs per refused dispatch (0 freezes the wake lever) |
| `[efficiency]` | `wake_backoff_max` | 12 | ceiling on a wake's refusal backoff; the first dispatch that claims work restores the authored cron |
| `[efficiency]` | `max_tasks_per_cycle` | 2 | the optimizer's own bound: at most this many `efficiency-optimize` tasks per audit |
| `[efficiency]` | `upgrade_measure_h` | 24 | hours after a verified skill/playbook change before its before/after judge runs |
| `[efficiency]` | `upgrade_window_h` | 72 | the lookback each side of an upgrade is measured over |
| `[efficiency]` | `upgrade_min_runs` | 6 | runs an artifact needs on EACH side before its rates mean anything |
| `[efficiency]` | `fail_rate_slack` | 0.10 | absolute failure/rework-rate rise that counts as a regression |
| `[efficiency]` | `token_cost_mult` | 1.5 | tokens/run may rise by at most this factor without a verification gain before it is a regression |
| `[efficiency]` | `quarantine_h` | 72 | cooldown during which the refinement loops skip an artifact the guard reverted |
| `[efficiency]` | `upgrade_content_max` | 32768 | bytes of pre-change file content the guard stores for revert; larger changes are judged but unrevertible |
| `[efficiency]` | `telemetry_window_h` | 72 | lookback for the `runs.telemetry` refinement pass: chronic `Knowledge*` section truncation, `kb_search_hits == 0`, or guard friction inside the window opens one bounded `kernel:telemetry` proposal task per signal per department |
| `[efficiency]` | `telemetry_min_runs` | 3 | telemetered runs a department needs inside `telemetry_window_h` before a signal may open a refinement task — the evidence floor against one noisy run |
| `[efficiency]` | `probe_timeout_s` | 30 | wall-clock bound for one dossier regression probe (`holon lifecycle dossier --probe`): raise per instance here or per invocation with `--timeout` when a census-style probe is slower than 30s; non-positive or absurd (>600s) values are refused by name, never clamped |
| `[skills]` | `refine_after_failures` | 3 | runs that loaded a stage-brief skill before its refinement is due anyway (§12) |
| `[skills]` | `refine_after_rework` | 2 | loaded runs of one skill that were reworked before its refinement is due |
| `[objectives]` | `review_every_days` | 7 | an objective is reviewed when its pool finishes a cycle, and at least this often while anything moves |
| `[control_plane]` | `enabled` | false | opt-in Phase 7 supervisor hook running `run_control_plane_cycle` after each tick; `false` leaves legacy supervisor ticks unchanged |
| `[control_plane]` | `enqueue_evolution` | false | when `enabled = true`, materialize due `EvolutionTrigger` rows into deduplicated `evolution`-lane tasks carrying fresh-init briefs |
| `[graph]` | `validate_objective_links` | false | validate task `objective_id` / `process_ref` bindings in `Work._add_work` (automatically active when `layout_mode == "multi_repo"`) |
| `[graph]` | `strict_objective_binding` | false | raise an error instead of emitting an `objective_unlinked` warning event when a non-system task omits or breaks an objective binding |
| `[immune]` | `base_cooldown_h` | 6.0 | base quiet window (hours) after an immune incident is resolved/suppressed; doubles exponentially on reopen |
| `[immune]` | `max_cooldown_h` | 168.0 | maximum exponential backoff quiet window (hours) for recurring immune incidents |
| `[immune]` | `operational_min_pct` | 60 | minimum reserved share (%) of worker slots for operational work |
| `[immune]` | `immune_max_pct` | 25 | hard maximum cap (%) of worker slots for immune/healing work when other lanes have demand |
| `[immune]` | `evolution_min_pct` | 15 | guaranteed floor (%) of worker slots for self-evolution work (anti-starvation) |
| `[evolution]` | `emp_ops_n` | 5 | completed process operations before an `emp`-altitude fresh-init review is due |
| `[evolution]` | `emp_fail_streak` | 2 | consecutive failures before an `emp`-altitude review triggers early |
| `[evolution]` | `emp_cooldown_m` | 15 | minimum cooldown (minutes) between `emp` reviews |
| `[evolution]` | `hod_emp_evolutions_n` | 5 | `emp` evolutions before a `hod`-altitude review is due |
| `[evolution]` | `hod_ops_n` | 25 | department operations before a `hod`-altitude review is due |
| `[evolution]` | `hod_cooldown_h` | 6 | minimum cooldown (hours) between `hod` reviews |
| `[evolution]` | `ceo_hod_audits_n` | 6 | `hod` audits before a `ceo`-altitude review is due |
| `[evolution]` | `ceo_ops_n` | 100 | holding operations before a `ceo`-altitude review is due |
| `[evolution]` | `ceo_cooldown_h` | 24 | minimum cooldown (hours) between `ceo` reviews (bypassed only on critical safety alarms) |
| `[evolution]` | `staleness_days` | 7 | days since last review (with >=1 op) before a staleness review triggers |
| `[evolution]` | `emp_every_ops`, `hod_every_ops`, `ceo_every_ops` | 0 (inherit `*_ops_n`) | **Canonical** N-ops cadence per altitude, read by `evolution_policy_kwargs`. When >0 it overrides the legacy `*_ops_n` key; 0/absent falls back to `*_ops_n`. The legacy `emp_ops_n`/`hod_ops_n`/`ceo_ops_n` keys are **deprecated aliases**: `validate_control_config` warns (DeprecationWarning when the legacy key is the effective cadence, UserWarning when both are set and disagree — the canonical key always wins). One cadence per tier: delete the `*_ops_n` line once `*_every_ops` is set |
| `[evolution]` | `auto_dispatch_agentic_evo` | false | when false `planes/evolution/intake.py` NEVER spawns agentic evolution work — briefs and missing-process proposals accumulate at $0; agentic dispatch is opt-in |
| `[evolution]` | `max_agentic_evo_per_day_dept` | 2 | hard daily cap on agentic evolution dispatches per department bucket (emp/hod tiers) |
| `[evolution]` | `max_agentic_evo_per_day_ceo` | 1 | hard daily cap on agentic evolution dispatches at ceo altitude |
| `[janitor]` | `enabled` | true | enables manifest-enforced directory drift scanning (dry-run by default) |
| `[janitor]` | `max_git_blob_mb` | 5.0 | max single-file size (MB) allowed inside Git repos before flagging for media offload |
| `[janitor]` | `quarantine_retention_days` | 30 | retention target (days) for reversible janitor quarantine batches |
| `[janitor]` | `auto_apply` | false | keep false so janitor never mutates files without explicit `--apply` |
| `[janitor]` | `respect_layout_manifest` | true | honor per-repo `layout.toml` (and optional `[layout]` overrides) during janitor scans |
| `[janitor]` | `auto_categorize` | false | keep false so flat-dir categorization runs dry-run unless explicitly applied |
| `[janitor]` | `auto_archive` | false | keep false so terminal/expired ephemeral archiving runs dry-run unless explicitly applied |
| `[janitor]` | `default_max_flat_files` | 12 | default flat-file ceiling per directory before janitor flags categorization |
| `[board]` | `budget_chars` | 24000 | maximum character budget of generated `BOARD_PACK.md` |
| `[board]` | `freshness_days` | 7 | days before the latest Boardroom pack is flagged stale |
| `[board]` | `default_cadence` | weekly | default cadence label for generated `BP-YYYY-WNN` packs |
| `[classes]` | `org`, `<dept slug>` | (any) | the task classes work may carry, organization-wide and per department; agents proposing work with another class breach the contract, `holon doctor` warns about open work outside it. Track records (novelty floors, earned authority, sampling) accrue per class, so a small shared taxonomy is what lets trust grow |

### Ratified Governance Addendum (Agentic-OS Phase 4–7)

- **`contract_scoped` autonomy mode:** opt-in `[autonomy] mode = "contract_scoped"` allows zero-friction `emp` autonomy on owned internal processes while routing every external action strictly through signed `external_actions.contract.toml` clauses (`holon permit verify`).
- **`$0.00` default spend cap:** `max_spend_usd = 0.0` blocks every nonzero spend unless a Chair-signed override (`spend_override_approved = true`) is present.
- **N-ops self-evolution cadences:** `emp = 5` completed ops (`15m` cooldown), `hod = 5` `emp` evolutions / `25` ops (`6h` cooldown), `ceo = 6` `hod` audits / `100` ops (`24h` cooldown), with `60/25/15` anti-starvation lane quotas.
- **Constitutional Kernel Gate:** CEO autonomous `kernel.mutate` actions require isolated `git worktree` execution, protected-gate tamper check, Python 3.11 syntax + `F821` + acyclic DAG check, tests, SLO canary delta gate, `pre-evo-*` rollback tagging, and post-swap watchdog rollback.

**Reading and changing it.** `holon config show` publishes every key above with its effective
value and whether `holon.toml` sets it or the kernel's default applies, plus the keys the file
carries that the kernel does not read (a typo, or a setting from another version).
`holon config set SECTION KEY VALUE` changes one: the value is typed by the value already in
force (so `budget_chars` cannot become a string), the file's comments and every other key survive,
and a change that would not parse is refused rather than written. Nested tables
(`[scope.dept.<slug>]`, `[budget.employee.<id>]`) are read but not set here: they travel with a
department's archive (`holon dept export`/`import`).

## 7. Operations

`holon backup --to DIR` takes a consistent copy of an instance while it runs (SQLite's online
backup), with a checksum manifest; `holon restore PATH --force` puts it back after verifying the
checksums. Neither touches secrets: the Chair key lives outside the instance. Take a backup before
upgrading the kernel, since migrations are forward-only.

**A migration is a command, not a construction.** `holon migrate` applies pending schema
migrations and snapshots the instance first, unless `--yes` skips the snapshot. Merely OPENING a
database never migrates it: a new database is initialised on first construction (there is nothing
to lose, and a kernel that cannot create its own schema is not a kernel), but a database that
already holds data refuses to open while it is behind, naming the command that fixes it. That is
the 2026-11-18 outage's shape reversed -- migration 0032 rode in before its `vocab.py` update,
every writable process that opened the instance upgraded it, and there was no snapshot to go back
to. A read-only open of a stale schema refuses too, because reading tables the code does not
expect is the same failure quietly.

**What a backup carries.** The instance's own trees (`config`, `skills`, `bylaws`, `adapters`,
`kb`), plus every instance-relative path a work names as its `workdir`: a workdir the instance
owns is instance state, so what the operation writes there rides the backup. A workdir *outside*
the instance is another program's files and is deliberately not copied. The manifest records the
trees it carried, and `holon doctor` reports `backup.uncovered` when the last backup did not
carry a workdir a work names.

## 8. Scope: what a department may reach

An employee works in its work's `workdir` and its run directory. `[scope]` widens that for
everyone; `[scope.dept.<slug>]` widens it for one department (lists add, never replace):

```toml
[scope.dept.it]
roots = ["~/.hermes"]                 # IT inventories and cleans the whole tree
act_commands = ["systemctl"]          # pause and resume sync services while executing
[scope.dept.charter]
commands = ["arch"]                   # planners and verifiers run the validator
```

The kernel uses scope three ways, so it holds on any harness:
- **briefs**: a "Your reach" section lists the roots and commands (`brief.json` carries `scope`);
- **grading**: plan writes inside the reach count as in bounds; a department with roots whose plan
  writes beyond them is floored at G3 (the Chair decides, or widens the scope);
- **drivers**: `{scope}` is the department's slug if it has a section, else `org`. A harness that
  sandboxes builds one sandbox per scope (ZeroClaw: agents `holon-<scope>-observe|act`).

**Pooled units widen scope with reads only** (§14): a pooled unit's roots join `read_roots`, never
the writable `roots`. The brief lists them under "You may read (never write)", `policy.json`
carries them beside `roots` (a runtime that fences writes by `roots` refuses them), grading floors
a plan that writes into one at G3, and isolation grants the agent user read-only. ZeroClaw has no
read-only root, so its installer grants them nothing and says so. When a department lists `[scope]`
commands, the pooled services' entry-point binaries join that fence — only a fence that exists:
an empty `commands` list stays ungoverned, and `holon lint` warns about a department that pools
units with no commands. A pooled root owns no route (`holon route` names the writable reach only)
and hosts no smoke-check cwd (a department whose only reach is pooled runs its smoke checks in the
instance root).

An installer that builds sandboxes records `scope_fingerprint` (`holon scope` prints it) in the
driver. `holon doctor` errors with `scope.drift` when `[scope]` changed after the install: re-run
the installer, or new scopes have no sandbox and narrowed ones keep their old reach.

## 9. Machine checks: acceptance a command can decide

A verifier judges; a command decides. Whatever can be decided by a command (tests pass, the
validator is clean, a file exists) is configured once and run by the kernel, not by an agent:

```toml
[checks.dept.charter]
commands = ["arch validate"]
[checks.class.kernel-change]
commands = ["python3 -m unittest discover -s tests -t .", "python3 -m holon --home \"$(mktemp -d)\" lint --strict"]
```

After an execute stage succeeds (or is partial), the kernel (never the agent's own process:
`execution.service.Kernel.post_execute`) runs `[checks]`, then the
department's, then the task class's commands in the work's `workdir` (the Chair's and run
tokens are removed from their environment). A failing command is recorded as a failed
verification with its output: the work goes to rework (`execute#n`) and no verifier is spent.
When all pass, the results are posted on the work, and the verifier reads them in its context;
sampled G0 work is only closed unverified after its checks pass.

## 10. Lanes, operations, rubrics and the decision model

Every piece of work runs in a lane, and the organization uses the cheapest one that does the job
reliably. Four agent sessions for a two-line change is the waste this removes. **The kernel does not
pick that lane by guessing**: the decision model decides, and with no decision model configured
one-off work lands in `full` -- the most expensive lane -- until a person or a model says otherwise.

| Lane | Who does it | Sessions | When |
|---|---|---|---|
| `script` | the kernel runs an approved command in the workdir (`holon run-script`, spawned by the heartbeat) | 0 | an operation whose job is deterministic |
| `fast` | one executor session plans and acts; no plan or approve stage | 1 | operation work: the kernel's grade floor is G0 (low risk, a task class with a verified track record), or an operation approved as fast |
| `full` | research? → shape? → plan → approve → execute → verify | 2–6 | everything else, and whatever the others are unsure about |

**Who picks the lane.** One-off work: `holon task add --lane auto` (the default) asks the decision
model; a job it judges operation and internal is asked to run fast. A planner's decomposition may
mark a child `"lane": "fast"`. Either way the kernel decides: fast work whose grade floor is above
G0 runs full, and the event says why (`execution.service.KernelRules.fast_refusal`). The executor of
fast work can still escalate (`noop` with `blockers` sends it to plan).

**The one-off script lane (2026-11-12).** A lane that repeats is an **operation**
(`holon operation add --command`, the Chair's). A lane that happens once is **script work**
(`holon task script --command`, a department's own): the kernel runs the command in the workdir,
no body is woken, and nothing is spent. The two are the same mechanism at different cadences, and
the difference is only whether it repeats.

The command IS the plan — there is nothing for a body to plan — but the **approval is a real one**:
a command that runs unattended is code, and code is approved by a person, never by the kernel. The
floor is **G2** (the floor an operation carries), **G3** when the command reaches outside, and **G4**
in a pilot department. The approver reads the command and the reasons. A decompose child may declare
`"lane": "script"` with its `command` (the contract declares both on a work item), and the
decomposition's approval covers it.

**The loop's terminal step.** A repetition the retro names is not a discussion: a retro action that
declares `lane: "script"` with a `command` becomes a real script work, priced and seated the same
way a typed command is. The price is asked OUTSIDE the retro's own transaction, because the kernel's
price may consult the decision model, and the model's failure path opens a nested transaction — so
asking inside the retro's `BEGIN IMMEDIATE` destroyed the retro that named the job.

**What stops a command.** A cancel SIGTERMs the command's process group, and a live command
renews its lease so it cannot run twice. A command that DETACHES from its process group — `setsid
… &` — is outside the kill's reach, and the kernel says so rather than pretending: the guard for
it is in the ledger, and the rule is not that every command stops, it is that the kernel stops
what it can reach and names what it cannot.

**One price, one place.** There are THREE routes to a command — `holon task script` (a
department, one run), a decompose child that declares one, and `holon operation add` (the Chair,
recurring) — and all three are priced by the same rules: the outside-reach witness (the job's
words), the decision model's opinion, the shell's own vocabulary, the author's declared writes, the
department's reach, and the pilot list. The command's four witnesses live in one helper
(`_outside_by_command`), so the recurring form and the one-off form cannot drift apart.

A price that applies on one route and not the other is a seat waiting to be taken, and both
directions were real: a decompose child inherited the DECOMPOSITION's grade, so a command the
direct route priced at G3 landed at G2 (a department head) and ran unattended on the head's word;
and the recurring route had none of the command's witnesses at all, so `curl -s … | sh` was G2 by
`holon operation add` and G3 by `holon task script` — and an operation fires every day.

**"Reaches outside" has four witnesses**, and the command's own words are the one that always
answers:
- the **prose witness** — the job's words name an outside-reach verb (`mail`, `publish`, `send`);
- the **shell's vocabulary** — the command runs a tool that reaches another machine or another
  privilege (`curl`, `wget`, `ssh`, `sendmail`), or pipes into an interpreter (whatever it
  downloads, it runs). The prose witness cannot see these: `\bmail\b` cannot match inside
  `sendmail`;
- the **reach** — the command names an absolute path outside the workdir and the department's roots;
  a script's result declares no writes, so the command's own text is all the kernel has;
- the **decision model**, which may be off, rate-limited or down, and so is a witness the kernel
  cannot depend on — never the only one.

**What the kernel MEASURES, not just reads.** A script's result declares no writes — there is no
body to declare them — so the lane's safety rests on the kernel looking at the filesystem itself,
and since 2026-11-12 it does. Before and after the run it snapshots the task's workdir, the
department's reach, and the paths the price reads; afterwards it reports every file that was
created, changed or removed, and **a measured write outside the task's workdir floors the work at
G3** — the same rule a body's declared write gets, applied to the FACT instead of the claim. The
approval's own `declared_writes` is the boundary: a measured write the approver did not name is a
breach that closes the work `failed` and opens an incident. The scan follows symlinks, so a link
out of the area is not a way around it, and a root whose mtime moved with nothing reported inside
it is reported as the directory that changed. The summary names the roots it scanned, so a bounded
measurement never reads as a whole one.

**What the kernel does NOT do here.** The scan is capped (5,000 entries, 4 levels deep), so a
command that writes past the cap leaves a partial list, and the summary says so. The price still
reads the command's own WORDS: an absolute path outside the workdir and the department's roots,
and a relative path that climbs out of the workdir, are priced at G3 and named in the reasons
before the command ever runs. A write outside every scanned root — outside the task's workdir, the
department's reach and the paths the price reads — is not measured, and the honest statement of the
limit is that one.

Two rules make the token-less path a proposal rather than a privilege:
- **the author declares what the command touches** (`--write`), and the floor prices what they
  claimed, so the approver reads the reach the author asserted;
- **a command is filed into the department whose reach it has** — an employee may file one into
  their own department, and only the Chair may file one across departments.

And the cheapest lane is the one the kernel runs, so a body is woken only when a command cannot
do the job — and a body's repeated work becomes a command (`holon-steward`'s evolution
reference, and `holon-operator`'s `automate` move).

**Operations** are recurring jobs (the organization's cron jobs): `holon operation add` takes a title,
intent, department, cron and, for a script, its `--command`. The decision model classifies the job
and the kernel enforces the lane cheapest first:
- a job it judges deterministic must be a script: give `--command` (have the department write the
  script as work first), or say `--why` an agent must do it;
- a requested lane cheaper than the model's is raised to it; a costlier one needs `--why`, which
  is recorded in the grade reasons the approver reads;

**The cadence rule (2026-11-12).** A job that fires often buys a body on every firing — 288 of them
a day for a `*/5` cron, at a measured ~173K input tokens each. The kernel refuses that unattended
whenever nothing has said a body is needed:

- it applies to **every lane that wakes a body**, whether the lane was named or derived. Naming the
  lane used to skip the refusal — it sat in the `lane is None` branch only — so a `*/5` job asked
  for as `full` was accepted with no reason and no decision model. A named lane is an assertion,
  not a justification;
- `--why` is the escape, and it now works: the Chair saying why a body must do it is exactly the
  thing that was missing. A `command` is the other answer, and never refused.

**What the cadence rule governs, and what governs the rest (2026-11-16).** The dial is on
**operations**, because an operation with a cron and a body-waking lane buys a body on every firing:
its firing is unconditional, so the only question that decides the cost is whether a body is needed.
A **wake** is a different kind of thing. It wakes an employee who then *claims* — a wake that finds
no ready work reaches `claim`, which returns `None`, and buys nothing — so a wake's cost is bounded
at claim time by `[budget] max_runs_per_dept_per_day` (and `max_results_per_dept_per_day`), which is
the ceiling that actually counts the organisation's spend. An instance can therefore run wakes far
more often than the dial's bound without spending a body per firing, and extending the dial to wakes
would throttle a schedule that is not spending anything. Both readings were measured on a live
instance before this sentence was written: every enabled operation was at or under two firings a day
against a bound of four, so the dial was constraining nothing, while the enabled wakes ran far faster
than four a day and were bounded by the budget caps.

**An operation's steps (2026-11-05, G7).** A one-command operation is one decision; a revenue
operation is mostly cheap decisions with one expensive part. `--steps @FILE` (one JSON list, `-` for
stdin, `@file` for a file) declares that shape, and the operation runs it:

```json
[{"kind": "script",  "command": "check-the-feed"},
 {"kind": "branch_one", "depends_on": [0], "on": "failure"},
 {"kind": "agent",   "command": "write the outreach for the empty cases", "depends_on": [1]}]
```

The free script runs on every firing; the body is woken only on the days the script came back
empty. That is the token budget as a property of the work, not a discipline someone keeps by hand.

| Field | Applies to | Meaning |
|---|---|---|
| `kind` | every step | one of `vocab.STEP_KINDS`; refused at submit, never guessed |
| `command` | `script`, `shell`, `call`, `agent` | what the kernel runs, or what the body is asked to do. A kind that does work with no command cannot run and is refused |
| `depends_on` | every step | indices of EARLIER steps it waits for. The list is the order the DAG is built in, so a step waits on earlier steps only |
| `on` | `branch_one`, `branch_all` | `success` or `failure` (default `failure`): the outcome the branch is taken on |
| `retry` | every step | extra attempts for this step, over the kernel's default |
| `stop_if` | every step | `success`, `failure` or `always`: the outcome that stops the steps after it |
| `seconds` | `sleep` | how long the kernel waits (a `command` is also accepted) |
| `title`, `intent` | every step | what the step's own work node is called and asked |

**What the kernel does with it.** Each kind split decides who runs the step, and the DAG materializes
it: `script`, `shell`, `call` and `sleep` are the kernel's (the node's lane is `script`, its standing
plan carries the step's own command, and `holon run-script` runs it — no body, no tokens); `agent`
wakes a body; `branch_one`, `branch_all` are not nodes at all but conditional EDGES, released only
when their trigger(s) ended in the branch's `on` outcome and cancelled otherwise. One step is one
work node and one `task_needs` row per edge, which is the DAG the organization already polices: a
node is ready only when everything it needs is done. The grade follows the shape by the same rule a
body's plan is graded by: a step that wakes a body is G2, and an operation that can escalate from a
branch to a body is G3, because it must be checked rather than trusted.
- with the model off or unsure, the requested lane stands (default `full`).
A operation runs unattended, so it is a proposal graded at least G2 (G3 when the model judges it
reaches outside the organization) for the approver that grade names; on approval its schedule
starts (`holon operation list`). With `--deliver`, each finished firing's result goes to the Chair
through `[notify]` (a digest in the Chair's chat), retried by the heartbeat until it is sent.

**A operation is staffed before it is lit (2026-10-25).** A schedule whose lane needs a body —
`fast` needs an executor, `full` needs a planner, an executor and a verifier — will not be armed
in a department where no active employee performs those stages; the `script` lane needs nobody
(the kernel is its runner). The same staffing predicate (which mirrors the claim's reach exactly:
an employee picks up work in their own department, an executive additionally reaches no-dept work
and verify stages anywhere) is enforced at four seams, so a system cannot be built into a state
that cannot operate without a surface naming what is missing:
- **the proposal** (`operation add` / an import): the grade reasons carry an "unstaffed for its
  lane" note naming the hire that fixes it — the proposal still lands, so architecture can be
  staged ahead of staffing, but the approver decides knowing it cannot run yet;
- **the approval** of a starts-on-approval operation: refuses inside the approval transaction
  rather than arm a clock nothing can serve (an imported operation that parks OFF skips this —
  its gate is the enable);
- **`holon schedule enable`**: refuses an unstaffed lane, naming the hire; `--force` is the
  Chair's explicit word and is recorded in the event log;
- **doctor's backstop** (`schedule.unstaffed`, an error the heartbeat escalates): an enabled
  schedule that became unstaffed — a fired employee, a transferred head — reaches the Chair
  regardless of which door the state came through. `schedule.workdir` (warning) is the same
  class one layer down: an enabled script operation whose workdir is gone runs in its run
  directory instead, silently doing the wrong work in the right way.

`--deliver` with no `[notify]` command configured is named in the proposal's grade reasons too:
a delivery that cannot reach anyone is a promise the instance cannot keep, and the approver
reads that before deciding. `holon hr hire` refuses a driver nothing configures (`holon drivers`
lists them) — a hire that would strand on its first dispatch is not accepted; a department
restore is exempt, because the archive's driver names are fidelity to the machine that had them.

**A refusal that names the fix must name the fix that works (2026-10-26).** The staffing refusal
named one hire command (`--slot maker`) for every department, and `maker` is a slot of the
**light** profile only. The live Executive Office is on the **executive** profile
(`ceo`/`strategy`/`audit`/`charter`), so the gate was refusing a schedule and then naming a command
that refused too. The hire it names is derived from the department's own charter — the charter's
bylaws blob, never a constant — and the rule is one: prefer the department's own slot when **one**
slot covers **every** missing stage, otherwise name the roles that cover them (which `hr hire`
accepts, and which always cover everything the note complained about). The guard that holds it
does not check the wording; it runs the command the message names, per profile and per lane, and
asserts the hire succeeds and nothing the note complained about remains unstaffed.

**The command must run as printed, with no placeholder for the reader to fill (2026-10-27).**
The first guard for the law above filled the placeholders it found before running the command,
so it proved the command would work *if* the reader guessed the values. Running the printed
command instead found the last half of the class: the note named `--driver <driver>`, and
`--driver` is required — so the operator met a second refusal, a usage dump, and no way to
know what to put there. Every value the command carries is therefore **derived**: the slot
(or roles) from the department's charter, the driver from the drivers the instance configures
(`holon drivers`, whose builtin is always present, so the name is always valid). The rule
outlives this message: **a guard that substitutes the value it is testing for proves nothing
about the value** — measure what the reader would type.

**An escape is named by the surface that owns it, never by the string it shares (2026-10-27).**
The staffing note is one string printed by four consumers, and only the enable gate offers
`--force` — `plan approve` carries no such flag, so the approval's refusal told the Chair to
run a flag that does not exist, which is the remediation class one layer deeper (the gate
refuses, names the fix, and the fix's escape does not exist). The clause therefore belongs to
the surface: the shared note names none, the enable gate states its own `--force` (recorded
in the event log), and the approval names the escape that genuinely exists there — approve it
disabled, then light it with the enable gate when the Chair decides. A shared message may
carry the *condition* and the *fix*; a flag is a fact about one door.

**An employee nothing wakes is an employee who cannot work (2026-10-26).** A `wake` schedule is
the other schedule kind — the one that dispatches a body at all — and `schedule.unstaffed` above
reads recurring schedules only, so an instance whose employees have no wake schedules could run
nothing while every surface read quiet (measured: 7 active employees, 0 wake schedules).
doctor's `schedule.nowake` (an error the heartbeat escalates) reports the two states the
kernel can prove: an instance where **no active employee** has a live wake schedule (no clock
can wake anyone — one finding naming the instance), and an employee whose **every** wake
schedule is dead — disabled, or naming a stage `hr reassign` dropped out from under it, since
that operation changes roles without revalidating schedules (a finding naming that employee,
reached only while another employee IS woken). The predicate is deliberately narrower than
"no wake schedule": the kernel claims ready stages itself, so a clock-less body is not by
itself unfireable, and an instance where one body is woken and the rest are not is healthy,
not defective. Narrower again at the other edge: an instance with **no schedules at all** is
**pre-clock** — arming its first schedule is the Chair's act, so the systemic branch also
requires that the instance has a clock. With a live wake schedule the body is silent: a check
that cried wolf on a healthy instance would be ignored (the failure mode the ledger records
most often). Its message names the fix with the flag a gated command takes and when: `holon
schedule enable` carries `--force` only for an unstaffed lane, and doctor says so.

**Outside-reach has two witnesses.** The decision model judges it (the `external` question, held
at G3 when `external_p ≥ [lanes] external_p_max`), and the **job's own words** name it: a title or
intent that contains an outside-reach verb — *send, post, publish, apply, outreach, email, dm,
reply, invoice, order, submit, follow-up* — is held at G3 whatever the model says, and at G4 in a
`[pilot]` department. The words are a floor the model cannot lower: a model that is off,
rate-limited or down has no opinion, and "no opinion" must never read as "internal" for a job that
says *send*. It is not a ceiling — the model can still hold a job whose words name no verb.

**An import fails closed.** A operation that arrives through `holon operation import` lands as a
proposal, and it lands **disabled** when it is outside-reach *or when the kernel could not judge
it* (no model opinion and no outside-reach verb in its words). One bulk approval is not per-job
activation; the Chair enables each one with `holon schedule enable` after reading it. A operation the
Chair wrote by hand is not affected: it is the Chair's own act and starts on approval.

A operation may fire on **events** instead of a clock: `--on event:<pattern>` (no cron), e.g.
`event:webhook:invoice.*`. The runtime that sees the event — a gateway, a webhook receiver —
matches the published `api_triggers` patterns against it and calls
`holon operation fire <schedule> --payload …`, at most once per `[events] cooldown_s`; the payload
rides on the firing's work as a message, where the executor's brief shows it. Holon never
matches events itself, and an event trigger never fires by time (`take_due` ignores it).

`holon operation import <cron-jobs/*.md> --dept <slug>` reads legacy cron-job protocol files
(frontmatter `name`, `schedule`, `description`, `no_agent` + `script`, `deliver`, `status`) and shows the
operations they would become; `--apply` proposes each active one (paused ones are skipped). Each firing of a script or fast operation enters at execute with the
standing plan; a full operation plans every firing afresh.

**Rubric and gold standard.** A operation carries a rubric (`--rubric`, repeatable; else its
acceptance). After a script or fast result passes its machine checks, the kernel grades what it did
again (a result beyond its approved grade is a *lane breach*: the Chair is told and a verifier
looks), then asks the decision model, per criterion, the probability that the result meets it, and
whether it is as good as the **gold standard**: the last result a verifier or the Chair passed for
the same operation (else the same task class and department), which the executor also sees in its
context. Every criterion at or above `pass_p` closes the work without a verifier (the result stays
unverified, so it never earns trust or becomes a gold standard); anything lower, and a sample of fast
results (`verify_sample_rate`), keeps the verifier, who reads the judge's scores. `holon metrics`
reports `rubric_agreement` (how often a sampled verifier agrees with a rubric pass) and
`work_by_lane`; agreement below its bound makes the department retro due.

**The decision model** (`[classifier]`, `holon/capabilities/decisions.py`) answers typed questions
with calibrated probabilities in about a second, without spending an agent session. Its uses:

| Use | Question | Safe default when off or unsure |
|---|---|---|
| lane at intake and for operations | choice: script, fast or full | full |
| reach outside the organization | yes/no | the requested lane; no G3 floor |
| rubric judge | yes/no per criterion, and against the gold standard | a verifier |
| failure triage on incidents | choice: harness, model, brief, environment or work | the incident without a cause line |
| routing new work (`task add --dept auto`) | choice over departments by mission | the executive (the CEO shapes it) |

The invariant: the model can make the organization more careful on its own; it lets work skip a
step only where the kernel's deterministic floor allows it too. Its key lives in a 0600 file the
kernel reads and never reaches a run's environment.

## 11. Isolation: the trust boundary

The kernel checks run tokens, separation of duties and grades inside the `holon` process. If that
process runs as the agent's own Unix user, an agent with a shell can read the Chair key or write
`work.db` and walk around all of it. Isolation puts a Unix user between them:

| Part | Runs as | Does |
|---|---|---|
| runner (`python3 -m holon.execution.isolation runner`, a system service root installs once) | the agent user | starts harnesses, machine checks and script operations for the kernel, with only the run's environment; stops them when the kernel says the run is over |
| broker (`holon broker`, a user service) | the kernel's user | answers agents' `holon` calls (and `holon mcp`'s): authenticates each by run token or employee key, never the Chair key; agent commands only; ignores `--home`; reads no file the client did not send |
| run directories | the kernel's user, sticky, the agent granted by ACL | the agent reads its brief and writes `result.json`; it cannot replace what the kernel wrote |
| ACLs (`holon isolation apply`) | the kernel's user | the agent may traverse only the directories leading to its trees (`[scope]` roots, `[isolation] grants`, harness homes), the kernel distribution and harness binaries; every other entry on the way, and every future one, is denied to it |
| knowledge bases (`$HOLON_HOME/kb`) | the kernel's user, the agent granted **read** | the kernel is the KB's only writer (one verb, one commit, one seat), so the tree is a read and never a grant: an agent may read and diff the KB it is bound to, and may not write it |

Both services listen on abstract Unix sockets and check the caller's uid. Set up, once:

```sh
holon isolation plan          # writes the root script to $HOLON_HOME/isolation/setup.sh, durably
sudo sh $HOLON_HOME/isolation/setup.sh     # root: the agent user, its runner service, and the
#                                            record the kernel reads (no config to copy by hand)
holon isolation apply --force                          # you: the ACLs (--force: it rewrites every one)
python3 install.py --systemd                           # writes and starts holon-broker
holon isolation plan                                   # the read-back: doctor's isolation checks
holon doctor --cold-start                              # is the ORGANIZATION stood up, not just
#                                                        installed? (below)
holon backup --to <dir>                                # it exists nowhere else
```

**The two questions, and why they are two commands.** `holon doctor` asks "is this state
consistent"; `holon doctor --cold-start` asks "is there an organisation here that can work". A
fresh instance is consistent *and empty*: one department, no employee, no dispatch in the
ledger, the boundary off — and `holon doctor` reports clean. Measured 2026-11-14. So an
operator who stops at `doctor`'s exit code has been told the install is clean, which is true,
and that the organisation runs, which is not. The cold-start profile names each gap and the
command that closes it: the boundary, a department per pool, an employee per stage, and a
dispatch that actually landed.

The root script records the account it creates in `$HOLON_HOME/isolation/agent-user`, so the
kernel adopts it when `holon.toml` is silent — an `[isolation]` block you write always wins, and
a record naming no account on this host is refused rather than fenced to a user that does not
exist. Measured 2026-10-26 end to end on a fresh instance: the whole sequence above runs with no
manual config step, the runner serves as the agent user, and doctor's isolation checks pass.

`holon doctor` checks the boundary from the agent's side: it asks the runner, as the agent user, who
it is, whether it can read any secret (the Chair key and the files beside it, the databases,
`holon.toml`, the dashboard's credentials), whether it can write its trees and read its binaries,
and whether the broker answers. Each failure is an error, so the heartbeat opens an incident.

Limits: agents share one Unix user, so one agent could read another's run directory (and its run
token); per-department users would close that. The model key a harness needs is readable by the
agent user by design.

**The two planes, and the disposition that records which one owns a job.** §11 fences what the
agent user may reach; this estate also runs automations on a SECOND clock — the operator's own
systemd — and the two are not interchangeable. A native schedule fires as the agent user under
`kernel_env` (PATH, HOME, HOLON_HOME, and whatever `[secrets.dept.<slug>]` binds); an adopted
systemd unit fires as the operator, with the operator's keyring, channel credentials and git
identity. Some jobs NEED the second plane — a credential only the operator's session can read, a
channel ingress only the operator's bot token can open, the N-1 watchdog that must survive
`holon.service` itself. For those, internalizing is not a migration, it is a boundary violation:
the 2026-11-15 failure class was 157 native fires that all died `missing --account` because the
env file the unit had was one the agent user could never read.

So an adopted row carries a **disposition** (`holon automation classify <ref> --disposition …
--reason …`), and the three values are the whole vocabulary:

| disposition | meaning | what the kernel does with it |
|---|---|---|
| `internalize-candidate` | nothing classified it yet; presumed agent-safe | `internalize` still runs the credential preflight: the unit's `ExecStart`/`ExecStartPre`/`EnvironmentFile=` and the env-file literals its scripts declare are resolved against the agent user's actual read reach and the declared secrets — an input that exists but is unreadable, or that IS a declared kernel secret, refuses the plan with the remediation named |
| `permanent-systemd` | deliberately on the operator plane: master credentials, channel ingress, or operator git/keyring access | `internalize` refuses by name, quoting the recorded reason; `schedule enable`/`insert` refuse to light a native twin of the same script; doctor reports any surviving dual pair |
| `permanent-watchdog` | the N-1 survivor outside `holon.service` by design | same refusals as `permanent-systemd` — the watchdog that watches the kernel cannot live inside it |

The preflight is deliberately conservative in one direction only: it blocks what it can PROVE is
outside the agent's reach, and it never blocks on a file that is absent (that is the unit's own
defect, reported by the unit's own health, not ours). The graduation path off `permanent-systemd`
is an action-scoped broker capability — one capability, one narrow scope on `holon-broker` — never
the raw `gog.env` or a global `~/.composio` tree injected into `uid 956`; until a capability
exists for a job's need, the unit stays where the credential argument put it.

## 12. Playbooks, refinement and objectives: the department's learning loop

Automations that run the same way forever drift away from what they are for. In Holon every job
carries a **playbook** that improves from its own evidence, and every set of jobs serves an
**objective** that steers it.

**Playbooks.** A playbook is a department skill of kind `playbook` (`holon/capabilities/playbooks.py`):
`SKILL.md` holds the objective and protocol (with a `version`), `rubric.md` the criteria, one `- `
line each. A operation gets one when it is approved (`operation-<slug>`, version 1 from its intent and
rubric); a task class gets one when its department has `class_after` verified results
(`class-<task_class>`, written by refinement work from those results). Plan, execute and verify
stages of work that follows a playbook get it in their context, the execute stage records the
version it ran under (`tasks.playbook_version`), and the rubric judge scores each result against the
playbook's rubric and its gold standard, storing one `judgments` row per criterion.

**Refinement** (`execution.service.Kernel._playbook_refinements`, on the heartbeat). For each playbook
in use, the evidence since its last refinement: runs, verifier failures and their notes, results the
judge passed that a verifier failed (the rubric misses what matters), and each criterion's mean
probability. Refinement is due on a verifier failure, a disagreement, a criterion averaging below
`pass_p` over `min_judged` results, or `refine_after` runs. It opens `Refine playbook: <name>` work
carrying that evidence; its plan writes `skill:<name>/SKILL.md` and `rubric.md` (so it is at least G2
and goes to its approver), its executor returns the new files, and when a verifier passes them the
kernel writes them, bumps the version and re-exports skills. The next runs are judged against the new
version, so `holon playbook show` tells whether the refinement helped. Both the protocol and the
rubric evolve: what "good" means sharpens as the terrain is understood.

**Objectives** (`holon objective add --key-result …`). An objective's planner is told to decompose
it into one-off work and operations: a child with a `cron` is an operation (`lane`, `command` for a
script, `rubric`). On approval the kernel creates the operations (`Kernel._routines_from_items`): the
decomposition's decider also approves each one whose grade is theirs; a job the classifier judges
deterministic becomes work to write its script. Everything the objective spawns carries its
`objective_id`, and the objective stays open (`waiting`). When its pool finishes a cycle (nothing of
its own in flight and something finished), or every `review_every_days` while anything moves, the
heartbeat opens a review: a retro on the objective whose context is its dashboard (`holon objective
show`: key results, work, operations with their playbook versions and criterion means, latest
results). Its actions become new work under the objective, or operation proposals; `objective_met`
closes it. The pool therefore improves at two levels: each job's playbook, and the set of jobs.

## 13. Smoke checks: is the infrastructure there

A smoke check is a command that proves something a department depends on works: a script imports, a
database answers, a model endpoint responds. Checks are declared once:

```toml
[[smoke.checks]]                         # everyone depends on it
name = "model gateway"
cmd = "curl -sf http://127.0.0.1:8000/v1/models -o /dev/null"
critical = true
reason = "every agent's model goes through it"

[smoke.dept.tools]                       # or kept with the department's code
file = "~/code/tools/smoke.toml"     # a TOML file of [[checks]]
```

`holon doctor` runs them when the last results are older than `every_min` (so the heartbeat does
too, every `doctor_every_min`), as the agent user under isolation, in the department's first scope
root. A failed critical check is a doctor error (an incident) and **blocks that department's
agents** (`Kernel.smoke_blocked`: their stages wait on the board) until it passes; a failed check for
everyone blocks every department except the incident department, which must be able to fix it. A
non-critical failure is a warning. `holon smoke` runs them now.

`holon lint` checks what the instance will run (`ref.command`, `ref.path`): every executable named
in `[checks]`, smoke checks, script operations and installed drivers must exist on the machine, and
absolute paths they name should; a department with its own reach or scripts but no smoke checks is
reported (`ref.smoke`).


## 14. Units and the bylaws layer

A **unit** is a thing with an identity the organization works through — a service its
departments consume or pool (a "foundation"), or a department's own declared bylaws. Units
are **declared, never registered**: one manifest per unit, `$HOLON_HOME/bylaws/units/<slug>.toml`
(charter, category, tier, `roots`, `pool_of`, `consumed`, `[[services]]` with entry points),
synced by `holon bylaws sync` (the only writer), checked by `holon lint`
(`bind.service`: every consumed `unit:service` is offered; `bind.pool`: every pooled unit
names a real department), and derived into `bylaws/registry.md` by `holon bylaws emit`.

**A surface** (`category = "surface"`) is a harness-level capability — the browser, the
channels an MCP mount, a tunnel — rather than a foundation service. A surface declares
`owner` (the department that keeps it true — platform-ops, C4) and per-service
**the contract** — `effect` (`read` | `write`: which posture may take the route),
`note` (when to prefer this route), `args` (the call shape), `output` (`toon` | `json` |
`text`) and `health` (a command probing the route's liveness). Lint requires `effect` and
`note` on every surface service. `pool_of = ["*"]` pools a surface **org-wide**: every
entitled brief, including department-less work (C-G4). `holon bylaws sync` publishes all of
this as read API v5 (`api_units` gains `owner`, `function` and `utility`; `api_services` gains
`kind` and the contract columns; the new `api_pool` view lists the pool edges — `"*"` among them —
for a runtime to index, R-04).

**Completeness: a capability nobody declared.** Every rule above asks whether a
DECLARATION is correct — does its route resolve, does its pool name a real department,
does a consumer find the service it names. None asks whether a capability that EXISTS is
DECLARED, so a registry can be perfectly consistent and almost empty, and an agent that
needs a tool the organization already owns is told nothing and writes its own. Measured
2026-11-12 on the live instance: **one** unit and **two** services, against a machine
carrying fourteen working interaction surfaces and eighty-seven scripts in the
distribution's own `tools/` — installed, reachable, and invisible.

The completeness check closes it. `[capability] roots` names the operator's first-party
capability trees — the directories that hold the utilities this organization owns — and
lint reports every executable in them that no unit offers (`capability.undeclared`). Two
shapes count, and only two, because a check that cries wolf over a hundred virtualenv
helpers is a check nobody reads: an executable in a root's own `bin/`, and a PATH symlink
whose target lies under a root. The roots are the operator's choice and the key defaults
to empty — a kernel cannot know which trees are first-party on a machine it has never
seen. `holon lint` names the offending binary; `tools/capability_health.py` asks the
same question on the fleet's smoke interval.

**Pooling** (`pool_of = ["<dept>"]`) grants three things and nothing else: the unit's charter
and services render in that department's briefs (presence — at every stage that can use them:
plan, research, shape, execute, verify), its `roots` join the department's reach as **reads only**
(`read_roots` in `holon scope`, `brief.json` and `policy.json`; never the writable `roots`, so a
runtime that fences writes by `roots` refuses them, isolation grants read-only, and grading floors
a plan that writes into one at G3), and requests for it go through `msg request --service
<unit>:<service>` — validated against the registry (K-5), and never the pen: writing to a unit is
work for its own owner. When the department lists `[scope]` commands — or `act_commands`, whichever
fence exists — the pooled services' entry-point binaries join that fence; an empty list stays
ungoverned (never derived from pooling), and lint warns when a pooling department lists no
commands.

Nothing about a unit is implicit: no inherited scope, no hidden authority — the manifest is
the whole contract, the tables and registry are views of it.

**A sync never empties the layer.** The tables are a view of the manifests, and the manifests
are the source — so a manifest that is not in `$HOLON_HOME/bylaws/units/` is a capability the
kernel cannot see. `holon bylaws sync` therefore **refuses** (and changes nothing) when the
manifest directory yields no manifest while the tables hold units, or when a manifest exists at
the layer's former path (`genome/units/`). `holon lint` and `holon doctor` both report such a
manifest as `bylaws.orphan`, so the mistake is visible before any sync runs. Deleting a
capability is the Chair's explicit act, never a side effect of a path change.
