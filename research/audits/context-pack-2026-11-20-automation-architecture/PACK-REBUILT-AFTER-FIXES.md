# CONTEXT PACK — context-pack-2026-11-20-automation-architecture

## READING CONTRACT

One message, one file: every input this round needs is below. Do not open repository files to re-read
what is already quoted here — that spends your tool calls and adds nothing.

- Cite by anchor: `# SECTION <NAME>` or `# FILE: <path> (lines a,b)`. A finding that rests on a figure
  must name its anchor and keep the figure's evidence class (`[LIVE]`, `[CERT]`, `[IN-SAMPLE]`,
  `[PRIOR]`, `[UNCONFIRMED]`). A figure with no anchor is an assumption: label it one.
- Lens families, where the pack carries them, are instruments, not vocabulary. Naming a lens earns
  nothing; the move the lens forces is the finding.
- If a number you need is absent, say which one and continue under a stated assumption. The report is
  judged on structure, arithmetic and falsifiers, not on filling gaps with plausible values.


# SECTION A-DELTA

# FILE: research/audits/context-pack-2026-11-20-automation-architecture/A-DELTA.md (lines 1,45)

# A-DELTA — what changed, and what this round is for

This round exists because the subject changed shape twice in the last two days and no pack has
carried either change.

## The subject

The **automation-specific architecture** of the Holon kernel: everything that makes the
organization operationalize itself without a person in the loop — the heartbeat that fires the
clocks, the two scheduling tiers, the isolation boundary an agent body runs behind, the telemetry
a run leaves (log, event, class, cost, dispatch ledger), the post-execution audit (verification,
rubric judge, lane breach), the post-pipeline audit (department retro, playbook refinement,
evolution intake), the self-healing loops (doctor, incidents, backups, lease sweep) and the
self-evolution branch (Differentia, Assay, promotion gates). `holon/` at commit `783a5b4`, working
tree with 51 dirty or untracked paths.

**What this round is NOT about:** the job-outreach / résumé department, the trading system, or any
venture runtime. Those are other subjects and other rounds.

## Two changes since the last round on this subject

**1. `holon/execution/variation.py` no longer exists.** At `783a5b4` the self-evolution branch is
one 918-line module. In the working tree it is an **untracked package** of seven files /
1,036 lines (`__init__.py`, `assay.py`, `common.py`, `differentia.py`, `gates.py`, `intake.py`,
`readers.py`), last written 20:04 IST on 2026-11-20 — i.e. **mid-round, by a concurrent session**.
The refactor is live: `python3 -c "from holon.execution import variation"` resolves to the package,
and `holon doctor` reports `code.dirty` as an **error** because the heartbeat timer imports the
working tree. Nothing about this is in any pack yet.

**2. The estate grew a second tier.** `holon/execution/automations.py` (399 lines) registers
foreign schedulers — systemd user timers and crontab entries — beside the kernel's own 87-schedule
registry, and `_tick_locked` now calls `automations.reconcile_if_due(self)` on every heartbeat
(`service.py:3315-3319`), best-effort inside `try/except Exception: pass`.

## The three figures that moved, each with its owner

| figure | earlier round recorded | re-measured this round | owner |
|---|---|---|---|
| `holon/execution/` authored Python | 21 files / 14,366 lines [PRISTINE, b6fa3f2] | **28 files / 14,596 lines** (adds the untracked `variation/` package) | `research/audits/context-pack-2026-11-20-automation-architecture/census_automation.py` |
| `holon lint --strict` on a pristine archive at `783a5b4` | 1 error / **132 warnings** | **5 errors / 106 warnings**, deterministic across two runs | same script, run over `git archive HEAD` |
| actor-class commands | 180 | **183** | `holon/cli.py` |

The lint figure is the one to hold: the earlier round recorded 132 where a deterministic re-run of
the same commit returns 106. One of the two is a measurement artefact, and the pack cannot tell
which — so **every lint count below is this round's own, and none is compared to an earlier one**.

# SECTION B-ASK

# FILE: research/audits/context-pack-2026-11-20-automation-architecture/B-ASK.md (lines 1,106)

# B-ASK — the questions this round must answer

The operator's words: **"jump start the system-wide automations."** Before anything is armed, an
exhaustive red team of the automation architecture — its **bottlenecks, redundancies,
fragmentations and integration gaps** — and then a green light or a fix list.

Answer in seven sections, one per question, in that order. Every finding names the pack section or
file it rests on.

## Q1 — Bottlenecks

A bottleneck is a place where work **queues** behind one thing. `# FILE: holon/execution/service.py`
at the `_tick_locked` slice carries the whole dispatch spine. For each of the following, say what
queues behind it, whether the queue is **load** or **design**, and name the measurement that would
tell the two apart:

1. the single heartbeat (`holon tick`, every 2 minutes by systemd timer) that fires every clock in
   both tiers;
2. the single ready-stage SQL sweep in the tick, restricted to `lane='script'`;
3. the SQLite single writer plus the hash-chained event log (`Work._set` appends an event per
   status change, each carrying the previous one's hash);
4. the scheduler's own cooldown: a recurring firing whose previous instance is still open is
   **skipped**, and `failure_streak` is not incremented on a skip.

Then name **one bottleneck the pack does not list**.

## Q2 — Redundancies and fragmentation

Name every place **two mechanisms enforce one property**, so a change must be made twice. The pack
carries at least three candidate shapes: a doctor function that is one 1,070-line function carrying
88 checks; an operation's `steps[]` DAG whose script steps are never resolution-checked while its
single `command` is; a working tree where the module map in the prose and the tree disagree.

For each, say whether the redundancy is **protective** (two independent readers of one invariant)
or **parasitic** (one rule, two homes). Do not propose a merge without saying what the second copy
protects against.

## Q3 — The autonomous-execution gap

This is the question the round is really for. A stage that is `ready` and `lane='agent'` is reachable
**only** when a schedule row names that employee and that stage. The tick has no agent-lane sweep;
`holon doctor`'s own `schedule.nowake` text says so ("the kernel still claims ready stages by hand").
`docs/CONTRACT.md` §1 says the heartbeat "claims a stage for an employee", which reads as a sweep.

Answer precisely:

1. Is that a **defect**, a **design**, or a **documentation** defect? Name the code and the line.
2. What is the **smallest** change that makes an agent-lane ready stage reachable without a schedule
   row, and what does it cost?
3. Which existing guard breaks if it is added — `schedule.nowake`, `schedule.nowork`,
   `graph.unstaffed`, the concurrency cap, `budget.max_running_per_dept`?
4. Name a class of work that can **never** be automated under today's shape.

## Q4 — Integration gaps: where can two sides disagree and nothing fails?

The pack claims the vocabulary seam is the strongest because generated artefacts cannot disagree
with their source. Test that claim. Then, for each seam below, say whether the two sides can
disagree and what fails when they do:

- an operation's approved `steps[]` DAG ↔ the command-resolution pre-flight;
- an adopted systemd unit's `ExecStart` ↔ the tier boundary (`automation.mis-tiered`);
- `_tick_locked`'s report (`swept`, `triggered`, `fired`) ↔ what actually advanced;
- a run's exit code ↔ its grade floor (the lane breach), where a run that succeeded is marked
  failed;
- the post-pipeline audit (department retro, evolution intake) ↔ the healing loops that feed it.

Name a seam **not listed here**.

## Q5 — Telemetry: can the operator reconstruct what happened?

For each failure class the pack carries, say whether a reader can reconstruct the event from what
the kernel persists, **without the log file** (because `holon gc` collects run directories).

- a schedule that **skipped** every firing (no event, `failure_streak` stays 0);
- a script step that begins with a shell builtin (`cd`);
- a recurring schedule whose command no longer resolves;
- an adopted systemd unit that is `on` in the registry and `inactive` on the host;
- a run marked failed by a lane breach after it succeeded.

Then say which of the five leaves **no durable trace at all**, and what the smallest durable
record would be.

## Q6 — Self-healing and self-evolution: is the loop closed?

`evolution_intake_every_min` is **0 (off)** and `evolution_retry_days` is **0 (off)**. The intake
therefore never runs, and `promote()`'s `promotion_successes` gate can never be reached for want of
independent successes.

1. Is the off-by-default correct for the stated load (one operator, one machine), or is it a
   ratchet with no pawl?
2. Name the **other** place the Agape → Eros edge is closed or opened (`_recurring_findings`,
   `incident_repeat_threshold`, playbook refinements).
3. What single measurement would tell the operator whether to arm it?

## Q7 — The green light

You are red-teaming. For the system-wide automation jump-start:

- name every condition that **must** be true before this is armed, ranked by cost-of-being-wrong ×
  difficulty-of-undo;
- name the **cheapest falsifier** for each;
- and end with the single finding that would change the system's behaviour most per hour spent.

Where the pack does not carry the evidence, say **not in evidence**. Do not fill a gap from
plausibility, and do not recommend disarming, deleting, deferring or shrinking a capability as the
answer to an integration gap — a gap closed by removing a capability is refused, not weighed.

# SECTION C-LAW

# FILE: research/audits/context-pack-2026-11-20-automation-architecture/C-LAW.md (lines 1,56)

# C-LAW — the law a proposal must survive, verbatim

From `AGENTS.md` at `783a5b4`. The laws are the constraint; a recommendation that breaks one is
refused rather than weighed.

1. **Stdlib only** under `holon/`.
2. **No harness named under `holon/`.** Harness specifics live in `adapters/`.
3. **One writer per database.** Other capabilities' databases are opened read-only.
4. **Status changes go through `Work._set`**, which logs a hash-chained event. The one exception is
   `Work.replan`, which reopens a **terminal** work (`failed` → `open`).
5. **Enumerations come from `vocab.py`; result shapes from `contract.py`.** Copies fail lint.
6. **Schema changes are new migration files.** An edited applied migration fails lint.
7. **Every org term binds to a mechanism** in the INTENT and BYLAWS tables.
8. **Every command declares its actor class** in the registry.
9. **Tests first** for any change to the graph, the contract, security or drivers.
10. **Two stacks, never one system.** This repository is **A**. The Chair's production venture
    runtime is **B**. They share vocabulary and **nothing else**: a finding about one is never
    evidence about the other.

## Standing constraints that bind this round specifically

From `docs/BYLAWS.md` §5 (`[healing]`) and §6 (`[cadence]`), verbatim as measured:

| key | default | what it means here |
|---|---|---|
| `[healing] doctor_every_min` | 30 | how often the heartbeat runs `holon doctor`; **each failing check opens an incident** |
| `[healing] lint_every_min` | 30 | how often the heartbeat runs the rubric and opens one incident per failing rule |
| `[healing] lease_expiries_for_incident` | 2 | expired runs of one stage before an incident opens |
| `[healing] schedule_failures_for_incident` | 3 | consecutive schedule failures before an incident opens |
| `[healing] run_failures_for_incident` | 3 | consecutive run failures before an incident opens |
| `[healing] incident_repeat_threshold` | 3 | how many times ONE cause may open an incident before the recurrence itself becomes work (the Agape → Eros edge) |
| `[healing] promotion_successes` | 3 | independent successes a variation needs before it may be grafted **past the skill rung** |
| `[healing] build_regression_samples`, `build_regression_drop` | 10, 0.25 | judgments a harness build needs before its pass rate counts |
| `[cadence] evolution_intake_every_min` | **0 (off)** | "every other cadence here buys a reading, and this one buys bodies" |
| `[cadence] evolution_retry_days` | **0 (off)** | "0 = one experiment per shortfall ... setting it is what makes `promotion_successes` reachable" |
| `[cadence] dept_retro_days` | 7 | how often a department retro may run over pending proposals |
| `[metrics] verify_pass_rate_min`, `rework_rate_max`, `rejection_rate_max` | 0.5 each | a rate past its bound makes the department retro due without proposals |

Two rulings the operator has already made, restated so they are not re-opened:

- **The plasticity budget is withdrawn.** No recommendation may close an integration gap by
  removing a capability, and no plasticity budget may be reintroduced.
- **The promotion ladder is skill → playbook → bylaw → law**, and a graft must record how to undo
  itself or it is refused as it is written (`gates.py`, `Irreversible`).

## The operational rule this round is judged against

From `AGENTS.md`, "Verify a change":

> **A launcher that points at a checkout runs the working tree.** On an install whose `bin/holon`
> symlinks into a checkout, the heartbeat timer imports whatever is on disk — so an edit that has
> not been committed is live in production on the next tick, untested and unlinted, and a raise in
> it takes dispatch, retros, incidents and the backup down with it.

At the moment of this pack the working tree carries 51 dirty or untracked paths, and `holon doctor`
reports `code.dirty` as an **error** for exactly this reason.

# SECTION D-EVIDENCE

# FILE: research/audits/context-pack-2026-11-20-automation-architecture/D-EVIDENCE.md (lines 1,96)

# D-EVIDENCE — every figure, with its owner, population and basis

Every number below is **re-derivable**: run the script named in its owner path, from the repository
root, and it prints the figure. Evidence classes: `[LIVE]` = run on this checkout's bytes this
session; `[CERT]` = the artefact is the value (a default in code); `[NOT-IN-EVIDENCE]` = the pack
cannot say.

## D1. The authored surface, by layer

| layer | files | lines | class | owner |
|---|---|---|---|---|
| `holon/core/` | 6 | 1,475 | [LIVE] | `census_automation.py` → `authored_python` |
| `holon/execution/` | 28 | 14,596 | [LIVE] | same — **includes** the untracked `variation/` package |
| `holon/capabilities/` | 9 | 3,367 | [LIVE] | same |
| `holon/integrity/` | 15 | 7,197 | [LIVE] | same |

Population: `*.py` under each layer, excluding `__pycache__`. Basis: `wc -l` over the collected
files. Excluded from every count and named: `__pycache__`, `holon/vendor/`, `tests/`, `adapters/`,
`docs/`, and all generated output.

## D2. The automation surface, counted

| figure | value | class | owner |
|---|---|---|---|
| commands in the registry | **183** | [LIVE] | `census_automation.py` → `cli.commands` |
| of those, automation-shaped verbs | 26 | [LIVE] | `census_automation.py` → `cli.automation_verbs` |
| doctor check ids | **88** (52 `error`, 38 `warning` in source) | [LIVE] | `census_automation.py` → `doctor` |
| doctor `run()` length | **1,070 lines** (the longest function in the file; file = 1,899) | [LIVE] | ast walk, this session |
| failure signatures | 5: `route_timeout`, `permission`, `missing_dependency`, `invalid_configuration`, `tools_refused` | [LIVE] | `census_automation.py` → `failure.signatures` |
| test files | **103** | [LIVE] | `census_automation.py` → `tests.files` |
| variation package | 7 files / 1,036 lines, **untracked** | [LIVE] | `census_automation.py` → `evolution` |
| variation public functions | 24 (`promote`, `revert_graft`, `retain`, `assay`, `collect`, `reading`, …) | [LIVE] | same |

## D3. The heartbeat, measured from its own source

`_tick_locked` (`holon/execution/service.py:3307-3405`, 99 lines) performs, in order:

| step | code | class |
|---|---|---|
| salvage runs whose lease expired but whose result is on disk | `self._salvage()` | [LIVE] |
| reconcile the adopted estate, best-effort | `automations.reconcile_if_due(self)` inside `try/except Exception: pass` | [LIVE] |
| sweep expired leases | `self.work.sweep_leases()` | [LIVE] |
| sweep orphaned stages | `self.work.sweep_orphans()` | [LIVE] |
| triggers (15 loops, each contained) | `self.triggers(swept)` | [LIVE] |
| notify and deliver to the Chair | `self.notify()`, `self._deliver()` | [LIVE] |
| fire due schedules | `for s in self.schedules.take_due()` | [LIVE] |
| held post-executes | `self.held_checks()` | [LIVE] |
| **ready-stage SQL sweep, `lane='script'` only** | `SELECT id FROM tasks WHERE status='ready' AND stage='execute' AND lane='script'` | [LIVE] |
| write `.clock/last_tick` | best-effort, `try/except OSError` | [LIVE] |

**`ready_sweeps_by_lane` = `['script']`.** There is exactly one `status='ready'` sweep in the
heartbeat, and it does not include the agent lane. `dispatch` is called at exactly two sites
(`service.py:3346`, `3373`), both inside the schedule loop.

## D4. The lint and the doctor, on this tree

| run | errors | warnings | class | owner |
|---|---|---|---|---|
| `holon lint --strict` over `git archive HEAD` at `783a5b4` | **5** | **106** | [LIVE] | this session, run twice, identical both times |
| the same, on the working tree | 6 | 226 | [LIVE] | this session |

Top rules on the pristine archive, by count: `record.status` 77, `scrub.home` 11, `record.topic` 7,
`genome.W006` 6, `genome.W014` 5, `genome.E510` 4, `ad.bound` 1. Every error is in the records or the
genome registry; **none is in `holon/` code**. [LIVE]

`holon doctor` on a fresh `$HOLON_HOME` over this tree: `isolation.off` (error),
`telegram.buttons` (error, "messages still reach the Chair but NOTHING answers their taps"),
`guards.empty` (warning, "the heartbeat runs no Chair-authored check"), `backup.same_device`
(warning), `security.auth` (error, open mode). [LIVE]

`holon tick` on that fresh instance prints, verbatim:
`swept 0 expired leases; 9 triggers; fired 0 schedules` [LIVE] — and the summary carries no
statement that any ready stage advanced.

## D5. The self-evolution gates, from their source

- `promote()` requires a non-blank `revert` or raises `Irreversible`: "a change inserted into a
  skill, a playbook, a bylaw or a law with no recorded reversal is refused". [CERT]
- Any rung above `SKILL_RUNG` requires `successes(k, shortfall) >= promotion_successes`, counted as
  **distinct experiment works** with a complete, improving assay. [CERT]
- `_evolution_intake` reads `evolution_intake_every_min`; **the shipped default is 0**, so the
  intake returns `[]` on every tick. `evolution_retry_days` is likewise 0. [CERT, `service.py:333`,
  `5192`]
- `triggers()` runs **15 loops, each contained**; a raise is recorded in the tick's report and
  opens an incident, and every loop after it still runs. [LIVE, `service.py:4466-4503`]

## D6. What the pack cannot say

`[NOT-IN-EVIDENCE]`, and the pack does not guess:

- queue depth behind the heartbeat, the broker, or the SQLite writer — no measurement exists;
- how many adopted units exist on this host (the scratch instance has none);
- how often an incident has opened for a loop failure;
- the runtime of the test suite;
- whether any agent-lane ready stage exists on the live instance (the pack carries no live graph);
- what the concurrent session's `variation/` refactor changes functionally.

# SECTION E-HEARTBEAT

# FILE: holon/execution/service.py (lines 3368,3497)

    def _tick_locked(self, foreground: bool = False) -> dict:
        # The body, under the lock. `_tick_locked` exists so `tick` reads as one policy (lock,
        # run, release) and the heartbeat's work stays a plain method the tests call directly.
        salvaged = self._salvage()
        # The adopted estate, observed on the same heartbeat that observes everything else. It had no
        # automatic caller at all — `reconcile` was a manual command — so every adopted row went stale
        # an hour after anyone last ran it and the doctor's `automation.unseen` fired on every tick.
        # Best-effort by contract: a probe that cannot run must not take the heartbeat with it.
        try:
            from holon.execution import automations
            automations.reconcile_if_due(self)
        except Exception:
            pass
        swept = self.work.sweep_leases()
        # BEFORE anything claims: a stage whose work is already closed can never land, and a
        # board that offers it wastes a dispatch and a body's run. Measured live 2026-11-14:
        # 883 of 2,106 ready stages were orphaned this way.
        orphaned = self.work.sweep_orphans()
        triggered = self.triggers(swept)
        notified = self.notify()
        delivered = self._deliver()
        fired = []
        for s in self.schedules.take_due():
            if s["kind"] == "recurring":
                # THE RECURRING BRANCH IS GUARDED LIKE THE WAKE BRANCH, and it was the only one
                # that was not. `_fire_recurring` resolves a plan and its parent work through
                # `work.get`, which raises `NotFound` on a missing row — so one malformed schedule
                # row aborted `tick()` for EVERY later schedule, and `take_due` had already
                # advanced their `next_run_at` in its own transaction, so those windows were gone
                # with no row saying so. Measured while red-teaming this design: the wake branch
                # has had this guard since the dispatch ledger, and the branch above it never did.
                try:
                    fired.append(self._fire_recurring(s))
                except Exception as e:  # one bad row must not end the organization's heartbeat
                    self.schedules.record_outcome(s["id"], False)
                    fired.append({"schedule": s["id"], "error": str(e)})
                continue
            if foreground:
                try:
                    res = self.dispatch(s["employee_id"], s["stage"])
                    # A REFUSAL IS NOT A DISPATCH, and the two are not the same kind of thing.
                    #
                    # The SCHEDULE'S outcome stays a success: the wake ran, and the dispatch
                    # answered. A refusal is a normal answer -- over its ceiling, backing off,
                    # smoke-blocked, at its concurrency cap -- and `failure_streak` is what
                    # opens an incident ("schedule X keeps failing"), so charging a budget
                    # pause to it would open an incident against a wake that did nothing
                    # wrong. A schedule that really failed is the CLI's except path, which
                    # records the failure.
                    self.schedules.record_outcome(s["id"], True)
                    # The TICK'S REPORT reads the field the dispatch set, not the shape of the
                    # return value: `bool(res)` read a refusal -- a dict, and a dict is
                    # truthy -- as "the dispatch happened", so the heartbeat's own record of
                    # what it did counted every refusal as work.
                    #
                    # The ABSENCE of the marker means a dispatch: a refusal says
                    # `dispatched: False` explicitly, and a dispatch returns the run's own
                    # dict, which has no such field. So the default is True.
                    out = {"schedule": s["id"], "dispatched": bool((res or {}).get("dispatched", True))}
                    if not out["dispatched"]:
                        out["why"] = (res or {}).get("why")
                    fired.append(out)
                except Exception as e:  # one failing employee must not stop the organization's heartbeat
                    self.schedules.record_outcome(s["id"], False)
                    fired.append({"schedule": s["id"], "error": str(e)})
            else:
                self._spawn_dispatch(s["employee_id"], s["stage"], s["id"])
                fired.append({"schedule": s["id"], "spawned": True})
        for wid in self.held_checks():  # results an agent handed in itself, whose dispatcher did not finish them
            if foreground:
                fired.append({"post_execute": wid, **{k: v for k, v in self.post_execute(wid).items() if k != "work"}})
            else:
                self._spawn([sys.executable, "-m", "holon", "--home", str(self.home.root), "post-execute", wid])
                fired.append({"post_execute": wid, "spawned": True})
        # THE SCRIPT SWEEP IS BOUNDED. It was one query with no LIMIT and no cap, spawning one
        # child per ready stage: N ready script stages in one tick was N processes on the SQLite
        # single writer at once, while every other lane is bounded (an employee's
        # `max_concurrency`, the department ceilings). The bound is a COUNT OF SPAWNS, not a
        # LIMIT on the query, because `run_script` re-claims inside its own transaction and a
        # LIMIT here would let a skipped row (backed off, or a department at its ceiling) consume
        # a slot and starve a runnable one behind it. What the tick does NOT reach is recorded
        # beside what it fired, so a saturated tick is visible rather than merely quiet.
        cap = int((self.config.get("budget") or {}).get("max_script_spawns_per_tick", 8) or 0)
        spawned = 0
        deferred = 0
        for (sid,) in self.wconn.execute("SELECT id FROM tasks WHERE status='ready' AND stage='execute' AND "
                                         "lane='script' ORDER BY priority, created_at").fetchall():
            if sid in self.backed_off():
                continue
            if cap and spawned >= cap:
                deferred += 1
                continue
            if foreground:
                res = self.run_script(sid)
                # A REFUSAL IS NOT A RUN, and the report must not read as one. `run_script`
                # returns None when the claim refused -- a department at its ceiling, a smoke
                # block, the concurrency cap -- and appending `{"script": sid}` for that put a
                # row in `fired` for work that never started. The dispatch path learned this
                # once already ("the heartbeat's own record of what it did counted every refusal
                # as work"); the script lane had the same defect and no marker for it.
                if res is None:
                    fired.append({"script": sid, "claimed": False})
                    deferred += 1
                    continue
                fired.append({"script": sid, "work": (res.get("work") or {}).get("status")})
            else:
                self._spawn([sys.executable, "-m", "holon", "--home", str(self.home.root), "run-script", sid])
                fired.append({"script": sid, "spawned": True})
            spawned += 1
        # The heartbeat's liveness stamp: the last successful tick's unix seconds, at
        # .clock/last_tick — the file the gateway's clock organ and the kernel's own
        # timer both write, and the doctor's heartbeat.stale check reads. Best-effort by
        # contract (organs.rs): a tick that cannot write it still did its work.
        try:
            clock_dir = self.home.root / ".clock"
            clock_dir.mkdir(exist_ok=True)
            (clock_dir / "last_tick").write_text(str(int(datetime.now(timezone.utc).timestamp())))
        except OSError:
            pass
        return {"swept": swept, "orphaned": len(orphaned), "triggered": triggered, "fired": fired, "notified": notified, "delivered": delivered,
                "salvaged": salvaged,
                # script stages the sweep REACHED past this tick, because of the spawn bound. A
                # tick that ran out of room is not a tick that finished: without this the summary
                # line reads identically for a drained board and a saturated one, which is the
                # same "healthy-looking over work that did not happen" shape this file keeps fixing.
                "script_deferred": deferred,
                # how many feedback loops RAISED. The summary line said how many fired and never
                # whether any had stopped: a tick with every loop broken read the same as a clean one.
                "trigger_failures": list(getattr(self, "_trigger_failures", []))}


# SECTION E-HEARTBEAT

# FILE: holon/execution/service.py (lines 3557,3675)

        # THE COMMAND MUST STILL EXIST. A schedule firing a command that is not there fails
        # on every tick and reports it as a run failure — which reads as "the work is
        # failing" when the truth is "the work is gone".
        #
        # AND THE APPROVAL MUST BE THERE — AND IT WAS NEVER ACTUALLY READ. This called
        # `approved_plan(s['template_id'])`, but `template_id` IS the plan task, and `approved_plan`
        # takes a WORK id (`stages(work_id, 'approve', 'done')`, then `needs(approve_id)` to reach the
        # plan). So it returned None on every call, `or {}` made `cmd` the empty string, and
        # `if cmd and ...` skipped the command gate — the pre-flight below was UNREACHABLE. The one
        # guard written to stop a dead command firing forever had never run.
        approved = self.work.approved_plan(source["id"])
        if approved is None:
            self.schedules.set_enabled(s["id"], False)
            return {"schedule": s["id"], "disabled": f"its work {source['id']} has no approved plan"}
        # EVERY command the operation runs, not just the one-off `command` field. A step DAG's
        # kernel steps each carry their own command, and a step whose command does not resolve
        # passed this gate entirely — the fire succeeded, the DAG materialised, and the failure
        # landed at run time, where `run_script` disables the schedule that owns the STEP NODE
        # (a node that has no schedule of its own) rather than this one. So it fired the same
        # refusal on every cadence, forever, with the row reading healthy.
        body = (approved.get("output") or {}).get("body") or {}
        for cmd in operation_commands(body):
            if not self._command_resolves(cmd):
                missing = cmd.split(" ")[0]
                self.schedules.set_enabled(s["id"], False)
                with write_txn(self.wconn):
                    self.work._event("schedule", s["id"], None, None,
                                     f"disabled: a command it runs does not resolve on this machine "
                                     f"({missing}); a schedule that cannot run is not a schedule",
                                     actor="kernel")
                return {"schedule": s["id"], "disabled": f"its command does not resolve: {missing}"}
        prev = self.wconn.execute(
            "SELECT id FROM tasks WHERE stage IS NULL AND requested_by=? AND status NOT IN "
            f"({','.join('?' * len(vocab.TERMINAL))})", (f"recurring:{plan['id']}", *vocab.TERMINAL)).fetchone()
        if prev:
            with write_txn(self.wconn):
                self.work._event("schedule", s["id"], None, None, f"skipped: {prev[0]} from the last firing is open",
                                 actor="kernel")
            return {"schedule": s["id"], "skipped": prev[0]}
        return {"schedule": s["id"], "recurring_work": self.work.instantiate_recurring(s["template_id"])["id"]}

    # ── what happened to a dispatch ──────────────────────────────────────────────────────────
    #
    # A dispatch is the heartbeat's CHILD PROCESS. It is spawned, it does the claiming, it runs
    # the body, and it reports what happened. Until 2026-11-12 the report was a line in
    # `execution/runtime/dispatch.log` -- and that file had NO consumer. Measured that day: a
    # dispatch died 246 times in an hour with every guard green. The clock ticked, every schedule
    # still read live, the doctor was silent, the backup ran, and the only evidence was a
    # traceback in a log nothing read.
    #
    # So the outcome is a ROW. The tick writes the dispatch BEFORE it spawns the child, because
    # the child may die before it can write anything -- an OOM kill, a SIGKILL, a crash in the
    # interpreter itself. A dispatch that started and never reported is detectable: it has no
    # outcome, and its run is not alive.

    def begin_dispatch(self, schedule_id: str | None, employee_id: str | None,
                       stage: str | None) -> str:
        """Record a dispatch the moment it is decided, before anything is spawned.

        Best-effort by contract: a ledger that cannot be written must not stop the heartbeat
        from doing its work. A dispatch with no row is a dispatch the doctor cannot see, so the
        failure is worth a line in the dispatch log -- but the heartbeat goes on.
        """
        did = new_id("dispatch")
        try:
            with write_txn(self.wconn):
                self.wconn.execute(
                    "INSERT INTO dispatches (id, schedule_id, employee_id, stage, spawned_at) VALUES (?,?,?,?,?)",
                    (did, schedule_id, employee_id, stage, now()))
        except sqlite3.Error as e:
            # **NOT THE DISPATCH LOG.** The audit's finding 4 was "the one file where all of it
            # is written has no consumer", and the fix moved the ledger's successes into a
            # table. The FAILURE path was left writing to that same dead file -- so the one
            # case where the ledger lost a row was the one case nobody could see. A dispatch
            # with no row is a dispatch the doctor's `dispatch.dead` check cannot find, and a
            # check that cannot see it cannot report it.
            #
            # So the failure goes to the audit trail, which HAS a consumer (`holon events`,
            # `holon audit walk`, the chain verifier): the ledger is the hash-chained record
            # of what the organisation did, and a row it could not write belongs in it.
            self._dispatch_log(f"could not record the dispatch {did}: {e}")
            try:
                self.work._event("dispatch", did, None, "unrecorded",
                                 f"the dispatch ledger could not record this dispatch: {e}")
            except Exception:
                pass   # the trail is down too; the line in the dispatch log is all that is left
        return did

    def record_dispatch(self, dispatch_id: str | None, outcome: str, why: str | None = None,
                        run_id: str | None = None) -> None:
        """Say how a dispatch ended. One writer per outcome, and the vocabulary is closed.

        `outcome` is checked against `vocab.DISPATCH_OUTCOMES` because a row that says something
        else is a row no reader can interpret: the doctor's checks group by outcome, and an
        unknown word would fall out of every group and read as "no outcome at all".
        """
        if outcome not in vocab.DISPATCH_OUTCOMES:
            raise ValueError(f"unknown dispatch outcome {outcome!r}; "
                             f"it must be one of {vocab.DISPATCH_OUTCOMES}")
        if not dispatch_id:
            return
        try:
            with write_txn(self.wconn):
                self.wconn.execute(
                    "UPDATE dispatches SET finished_at=?, outcome=?, why=?, "
                    "run_id=COALESCE(?, run_id) WHERE id=?",
                    (now(), outcome, (why or None) and why[:500], run_id, dispatch_id))
        except sqlite3.Error as e:
            self._dispatch_log(f"could not record the outcome of {dispatch_id}: {e}")

    def _dispatch_log(self, line: str) -> None:
        """One line in the dispatch log -- the file that had no consumer until the row existed."""
        try:
            self.home.runtime_dir.mkdir(parents=True, exist_ok=True)
            with open(self.home.runtime_dir / "dispatch.log", "a") as fh:
                fh.write(f"{now()} {line}\n")
        except OSError:
            pass


# SECTION E-CONTROL

# FILE: holon/execution/service.py (lines 102,160)

    A module-level function, not a method, because the doctor runs it over every enabled
    schedule as a pre-flight and has no Kernel method to borrow — and a check that skips
    the gate it is meant to mirror is the defect this one was added to close.
    """
    parts = (cmd or "").split()
    if not parts:
        return False
    if "/" in parts[0]:
        if not Path(parts[0]).expanduser().exists():
            return False
    elif shutil.which(parts[0]) is None:
        return False
    if len(parts) > 1 and Path(parts[0]).name in _INTERPRETERS and "/" in parts[1]:
        return Path(parts[1]).expanduser().exists()
    return True
def operation_commands(body: dict) -> list[str]:
    """Every command an approved operation body runs.

    THE PRE-FLIGHTS CHECKED `body["command"]` AND NOTHING ELSE, while an operation's declared
    work can be a `steps[]` DAG whose kernel-runnable steps each carry their own command
    (`materialize_steps` builds one standing plan per step, `command` set from `_step_command`).
    So a step whose command does not resolve passed every pre-flight: the fire succeeded, the DAG
    materialised, and the failure surfaced at run time as a refused script stage -- and because a
    STEP node has no schedule of its own, `run_script`'s "disable the schedule that owns this"
    loop disabled nothing. Measured 2026-11-20 on the conversational lane: an operation whose first
    step began with the shell builtin `cd` was refused before it ran, and every later firing
    repeated it, with the schedule reading `enabled=1, failure_streak=0`.

    One list for both pre-flights (the doctor's and `_fire_recurring`'s) so the two cannot
    disagree about what an operation runs -- which is the divergence this replaces: the doctor
    joined `outputs` on the plan id with no approval filter while the kernel read the approved
    plan, and each now asks this.
    """
    if not isinstance(body, dict):
        return []
    out: list[str] = []
    cmd = body.get("command")
    if isinstance(cmd, str) and cmd.strip():
        out.append(cmd.strip())
    steps = body.get("operation_steps")
    if isinstance(steps, list):
        for i, step in enumerate(steps):
            if not isinstance(step, dict):
                continue
            if step.get("kind") not in vocab.STEP_KINDS_KERNEL:
                continue
            got = step.get("command")
            if isinstance(got, str) and got.strip():
                out.append(got.strip())
            elif step.get("kind") == "sleep" and isinstance(step.get("seconds"), int):
                out.append(f"sleep {int(step['seconds'])}")
            else:
                # A kernel-runnable step with no command is `contract.step_problems`' finding at
                # materialisation, not this one's. Naming it here would double-report a refusal
                # that already has an owner, so it is skipped rather than guessed at.
                continue
    return out



# SECTION E-DOCTOR

# FILE: holon/integrity/doctor.py (lines 1406,1437)

    # THE PRE-FLIGHT THE HEARTBEAT ONLY DOES AT FIRE TIME. `_fire_recurring` refuses a command that
    # does not resolve — but only once the schedule is DUE, so a dead command costs a firing before
    # anyone is told. `lint` already resolves every enabled operation's command (`ref.command`), and
    # it is not in `tick`'s triggers and not here, so the check existed and never ran where it
    # matters. This is that check, over the same rows, ahead of the fire.
    # EVERY COMMAND THE OPERATION RUNS, through the SAME extractor the kernel's own pre-flight
    # uses (`operation_commands`), so the two cannot disagree about what an operation runs. This
    # read `body.get("command")` alone and joined `outputs` on the plan id with no approval
    # filter, while `_fire_recurring` read the approved plan -- two readers of one question, and
    # they answered differently for every operation whose plan was never approved.
    from holon.execution.service import command_resolves, operation_commands
    for r in q("SELECT s.id, s.cron, w.title, o.body FROM schedules s "
               "LEFT JOIN tasks p ON p.id = s.template_id LEFT JOIN tasks w ON w.id = p.parent_id "
               "LEFT JOIN outputs o ON o.task_id = p.id WHERE s.kind='recurring' AND s.enabled=1"):
        sid, cron, title, body_raw = r[0], r[1], r[2] or r[0], r[3]
        if not body_raw:
            add("error", "schedule.dead",
                f"enabled schedule {sid} ({title.removeprefix('Operation: ')}) has no approved output: "
                "there is nothing for it to run (the firing now refuses, but the row stays armed)")
            continue
        try:
            body = json.loads(body_raw) or {}
        except (json.JSONDecodeError, TypeError):
            continue
        for cmd in operation_commands(body):
            if not command_resolves(cmd):
                add("error", "schedule.dead",
                    f"enabled schedule {sid} ({title.removeprefix('Operation: ')}) runs `{cmd}`, which does "
                    "not resolve on this machine: its next firing is refused and the schedule is turned "
                    "off by the kernel — fix the command or disable the row")
                break


# SECTION E-MISSED

# FILE: holon/integrity/doctor.py (lines 1631,1704)

    # THE OTHER HALF, and it was missing: a body with a live clock and no claimable work.
    # The `schedule.nowake` check asks "can a clock wake this body", and a guard that passes
    # is a guard the reader trusts. Measured 2026-11-12 on the live instance: 19 wake schedules
    # enabled, `schedule.nowake` silent, and **39 research nodes and 22 plan nodes sitting
    # `ready`** while bodies were woken into stages with nothing to claim — one task re-claimed
    # 15 times. The fire rate was the measurement, not the outcome.
    #
    # So: an employee whose wake is live AND who has no claimable task in the stages the wake
    # names is a clock that wakes a body to do nothing. It is a WARNING, not an error — a body
    # with no work today is not broken, and crying wolf on it is the failure mode the ledger
    # records most often. It is reported so the Chair can see the distinction between "the
    # instance runs" and "the instance wakes".
    _claimable = q("SELECT id, stage FROM tasks WHERE status='ready'")
    for emp in _employees:
        try:
            roles = json.loads(emp[2] or "[]")
        except (json.JSONDecodeError, TypeError):
            roles = []
        stages = {s for r in roles for s in vocab.ROLE_STAGES.get(r, ())}
        live = [w for w in q("SELECT id, stage, cron, enabled FROM schedules WHERE kind='wake' "
                             "AND employee_id=?", emp[0]) if w[3] and (not w[1] or w[1] in stages)]
        if not live:
            continue
        # The STAGE THIS WAKE NAMES, not "any stage the body performs": the wake dispatches
        # that body into that stage, and a body with plenty of research work and no plan work
        # is still woken into an empty plan stage. Measuring "any work at all" was the coarse
        # version that missed the failure entirely.
        idle = live[0][1] or (sorted(stages)[0] if stages else None)
        if idle and not any(s == idle for _i, s in _claimable):
            note = (f"employee {emp[0]} ({emp[1]}) has a live wake schedule ({live[0][0]}, "
                    f"{live[0][2]}) and no ready task in the stages it performs "
                    f"({', '.join(sorted(stages)) or 'none'})"
                    + (f"; the wake names '{idle}'" if live[0][1] else "")
                    + ": the clock wakes a body to do nothing. Either it has work that is stuck in a "
                      "non-ready stage, or the department has none — check before arming more "
                      "schedules")
            add("warning", "schedule.nowork", note)
    if _any_clock and _employees and len(_unwoken) == len(_employees):
        add("error", "schedule.nowake",
            f"{len(_unwoken)} active employee(s) and no employee has a live wake schedule: no "
            f"clock can wake any of them, so nothing schedules work into this organization "
            f"(the kernel still claims ready stages by hand: `holon dispatch --as <id> "
            f"--stage <stage>`). Fix with `holon schedule add --as <id> --kind wake --cron "
            f"\"*/15 * * * *\" --stage <stage>` per employee, where <stage> is one each "
            f"performs")
    else:
        for emp, roles, stages, wakes in _unwoken:
            # reaches here only because SOME employee is woken, so the instance has a live
            # path: this body's finding is local and must name a schedule. A body with no
            # schedule at all in this branch is NOT reported -- the kernel claims ready
            # stages itself, so a clock-less body is not by itself unfireable, and crying
            # wolf on it is exactly the failure mode the ledger records most often.
            if not wakes:
                continue
            dead = wakes[0]
            # DISABLED FIRST. Measured 2026-11-12 on the live instance: three employees' wake
            # schedules were disabled and named a stage their roles still perform, and the
            # finding told the reader the stage was wrong — so the fix it named (change the
            # stage) was beside the point, and the one command that worked (`schedule enable`)
            # was not the one it offered. A wrong reason is worse than no reason: it sends the
            # reader to the wrong half of the code. The stage-mismatch arm is reached only when
            # the schedule is ENABLED and its stage has drifted from the employee's roles.
            why = (f"its wake schedule {dead[0]} is disabled" if not dead[3] else
                   f"its wake schedule {dead[0]} names the {dead[1]} stage, which its current "
                   f"roles ({', '.join(roles) or 'none'}) no longer perform" if dead[1] else
                   f"its wake schedule {dead[0]} is disabled")
            add("error", "schedule.nowake",
                f"employee {emp[0]} ({emp[1]}, {', '.join(roles) or 'no roles'}) cannot be "
                f"dispatched by its clock: {why}: the schedule cannot wake it (fix: "
                f"`holon schedule enable {dead[0]}` -- named with `--force`, which it takes only "
                f"if the lane is unstaffed -- or `holon schedule add --as {emp[0]} "
                f"--kind wake --cron \"*/15 * * * *\" --stage <stage>`, where <stage> is "
                f"one it performs: {', '.join(sorted(stages)) or 'none'})")


# SECTION E-INCIDENT

# FILE: holon/execution/service.py (lines 4559,4601)

        Each loop is contained now. A failure is recorded in the return value -- so the tick's report
        says how many loops failed, not merely how many fired -- and an incident is opened for it,
        because a loop that stops running is the one failure no other sensor can see.
        """
        out: list[dict] = []
        failed: list[str] = []

        def run(name: str, fn) -> None:
            try:
                got = fn()
                if got:
                    out.extend(got)
            except Exception as e:                      # one loop must not stop the others
                failed.append(name)
                out.append({"trigger": name, "error": f"{type(e).__name__}: {e}"})
                try:
                    self._incident(f"Incident: the {name} loop failed",
                                   f"`{name}` raised {type(e).__name__}: {e}\n\nEvery loop after it in "
                                   f"`triggers()` still ran -- the chain is contained -- but this one did "
                                   f"nothing this tick. The traceback is in the journal for the "
                                   f"heartbeat unit.")
                except Exception as e2:                 # an incident path that fails is not worth dying for
                    out.append({"trigger": f"{name} (incident)", "error": f"{type(e2).__name__}: {e2}"})

        for name, fn in (("incidents", lambda: self._incidents(swept or [])),
                         ("failure incidents", self._resolve_failure_incidents),
                         ("recurring findings", self._recurring_findings),
                         ("rubric", self._lint_health),
                         ("build regression", self._build_regression),
                         ("guards", self._guard_triggers),
                         ("invariants", self._invariant_triggers),
                         ("probation reviews", self._probation_reviews),
                         ("department retros", self._department_retros),
                         ("evolution intake", self._evolution_intake),
                         ("doctor", self._doctor),
                         ("backup", self._backup),
                         ("expiry", self._memory_expiry),
                         ("playbook refinements", self._playbook_refinements),
                         ("objective reviews", self._objective_reviews)):
            run(name, fn)
        self._trigger_failures = failed
        return out


# SECTION E-EVOLUTION

# FILE: holon/execution/service.py (lines 5248,5308)

    def _evolution_intake(self) -> list[dict]:
        """Item #5 of docs/design/2026-11-18-the-two-drives-in-tandem.md: Eros's intake.

        `_recurring_findings` is the Agape -> Eros edge -- an integrity finding that keeps recurring
        becomes work. This is the other drive's front door. It reads the shortfalls the organization
        has ALREADY stated (a metric breach, a repeated manual workaround, a proposal a body routed
        to its steward, an objective that has stopped moving), records them in the variation ledger
        so that "stated, and nobody experimented against it" is a NUMBER rather than an impression,
        and opens an experiment against the ones that have none.

        THREE RULES, and each is a cost decision rather than a judgement call:

          It does not open a second remediation. A department with a live `repair`, `retro` or
          `incident` work already has somebody looking at its deficiencies; a second body is the
          duplicate `_department_retros` was fixed for. Exploration happens where repair load is LOW
          -- which is the arbiter's rule from §4.1 written as a predicate rather than as a budget.

          It does not re-open on unchanged evidence. A shortfall is experimented against once. A
          LATER experiment needs `[cadence] evolution_retry_days`, which is 0 (off) by default: the
          machinery ships and the Chair names the number, the same convention every retention window
          in this repo uses. Until it is set, a shortfall with one failed experiment stays
          experimented, and the promotion gate keeps refusing for the honest reason -- not enough
          independent successes -- rather than for a structural one.

          It adopts, it does not invent. The dimension and the surface come from the steward's own
          repair actions: `contract.py` gives a repair's action `dimension` and `surface` so that
          "every proposal names the dimension it opens and the surface it will add" is a FIELD rather
          than a hope. A repair that names neither produces no variation, which is a real outcome.

        Then the terminal step: every variation whose experiment has closed and that nobody has
        measured gets an Assay over `metrics()`' own numbers, in the windows either side of the
        experiment. A variation whose after window has too few samples is recorded INCOMPLETE and
        re-measured once its window fills; until then the first gate refuses to retain it and says
        which side was short.
        """
        from holon.execution import variation

        # A cadence, not a per-tick run, for the reason `_lint_health` gives: a loop whose whole
        # twenty-pack rubric ran on every heartbeat cost 34s -> over ten minutes, and the suite is
        # how that was found. The intake's sources cost a `metrics()` pass per department, which
        # `_department_retros` already pays on every tick.
        every = int(self.config["cadence"].get("evolution_intake_every_min", 60) or 0)
        last = self._setting("intake_ts")
        if not every or (last and last > (datetime.now(timezone.utc) - timedelta(minutes=every))
                         .strftime("%Y-%m-%dT%H:%M:%S.%fZ")):
            return []
        got = variation.collect(self)
        with write_txn(self.wconn):
            self.wconn.execute("INSERT OR REPLACE INTO settings VALUES ('intake_ts', ?)", (now(),))
        rows = [variation.record(self, s) for s in got["shortfalls"]]
        adopted = [self._adopt_variations(r) for r in rows]
        opened = [self._open_experiment(r) for r in rows if self._experiment_due(r)]
        assayed = [variation.assay(self, t["id"]) for t in variation.trials(self)
                   if variation.assay_due(self, t)]
        if not (opened or assayed or any(adopted)):
            return []
        return [{"evolution_intake": {
            "stated": len(rows), "opened": [w["id"] for w in opened if w],
            "variations": [v["id"] for vs in adopted for v in vs],
            "assayed": [a["id"] for a in assayed], "unmeasured": got["unmeasured"]}}]


# SECTION E-GATES

# FILE: holon/execution/variation/gates.py (lines 75,109)

    """Gates 2 and 3 -- N independent successes past a skill, and a graft that can be undone.

    `rung` must be one of `vocab.PROMOTION_RUNGS`. The first rung (a skill) needs nothing beyond the
    assay, because a skill is where a variation lives while it is still being tried. Anything above
    it is a claim about the ORGANIZATION rather than about one department, and that claim costs N
    independent successes -- distinct experiment works whose assay improved, counted by `successes`.

    `revert` is required and non-blank: "every graft is reversible" is a property of the graft, so a
    graft that cannot name its own undo is refused as it is written rather than audited afterwards.
    The text is what a reader (or a later loop) would run to put the previous state back; this
    function does not run it, because the undo of a graft into `holon/skills/` or `holon/bylaws/` is
    a change to a tree the kernel does not own.
    """
    if rung not in vocab.PROMOTION_RUNGS:
        raise ValueError(f"{rung!r} is not a promotion rung; vocab.PROMOTION_RUNGS says "
                         f"{vocab.PROMOTION_RUNGS}")
    revert = _text(revert)
    if not revert:
        raise Irreversible("a graft records how to undo itself: a change inserted into a skill, a "
                           "playbook, a bylaw or a law with no recorded reversal is refused")
    t = get_trial(k, vid)
    if t is None:
        raise KeyError(f"no variation {vid}")
    if t["state"] != vocab.DIFFERENTIA_RETAINED:
        raise NotRetained(f"variation {vid} is {t['state']!r}: a graft promotes something that was "
                          f"retained, and retention needs a complete assay")
    if rung != vocab.SKILL_RUNG:
        have = successes(k, t["shortfall"])
        need = int(k.config["healing"].get("promotion_successes", 3) or 0)
        if have < need:
            raise NotPromoted(
                f"variation {vid} has {have} independent success(es) and {rung!r} needs {need}: "
                f"N is counted as distinct experiment works with a complete, improving assay, so "
                f"three attempts of one work are one success")
    ts = now()

# SECTION E-AUTOMATION

# FILE: holon/execution/automations.py (lines 288,308)

def reconcile_if_due(k) -> dict | None:
    """Reconcile when the newest observation is older than `UNSEEN_GRACE`, else do nothing.

    The registry had no automatic caller: `reconcile` was a manual command, so every adopted row
    went stale an hour after anyone last ran it and `automation.unseen` fired on every heartbeat —
    a check that cries wolf is a check that gets muted. The threshold and the work now share one
    constant, so the two cannot disagree.
    """
    row = k.wconn.execute("SELECT MAX(last_seen_at) FROM adopted_automations").fetchone()
    newest = row[0] if row else None
    if newest:
        try:
            if datetime.now(timezone.utc) - _parse_iso(newest) <= UNSEEN_GRACE:
                return None
        except (TypeError, ValueError):
            pass  # an unreadable stamp is stale by definition: look
    if not k.wconn.execute("SELECT 1 FROM adopted_automations LIMIT 1").fetchone():
        return None  # nothing adopted: the probes would be work for no reader
    return reconcile(k)


