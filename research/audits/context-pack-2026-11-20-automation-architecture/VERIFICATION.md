# VERIFICATION — the automation-architecture round, verified (2026-11-20)

A context-pack round on the **Hydrogen venue** (`gemini-4-hydrogen` at `xhigh`, page 329, sent
21:04:46 IST, captured 21:19:56). Pack **51,777 B ≈ 17.2k tokens**, 12 sections, sliced by content
anchor. Reply captured **40,000 B** — and that is a **transport cap, not the end of the answer**:
`Browser.js` caps a page read at 40,000 chars, so the reply is cut mid-sentence inside Q4.

**Subject check: PASSED, decisively.** Distinctive terms, pack vs reply: `Holon` 51/34,
`_tick_locked` 6/20, `doctor` 24/75, `schedules` 15/17, `variation` 25/15. Foreign-domain terms
(`résumé`, `OpenTrain`, `outreach`, `trading`) all **0**. The reply opens with a finding, not with the
pack's title. It is about this system.

## What the reply covered, and what it did not

| question | state |
|---|---|
| Q1 bottlenecks | **answered in full** (4 numbered + 1 unstated) |
| Q2 redundancy / fragmentation | **answered in full** (3 + 1 additional) |
| Q3 the autonomous-execution gap | **answered in full** (4 parts) |
| Q4 integration gaps | **answered through 5 of 6 seams**; cut inside the 6th ("unstated seam") |
| Q5 telemetry reconstruction | **not answered** — cut before it |
| Q6 self-healing / self-evolution | **not answered** |
| Q7 the green light | **not answered** |

Per the protocol a truncated reply is still a reply: every finding before the cut is verified like
any other, and the unanswered questions are recorded here as **open**, not as answered. The Q5
material was measured directly against the tree in this session instead (see F5–F8 below).

## Confirmed — their finding, verified against the tree

**V1. The headline: agent-lane work is schedule-gated, and the doctor's guard rests on a false
premise.** (`service.py:3307-3405`, `doctor.py:1619-1626`) — **confirmed, with one qualification
they did not have.** `_tick_locked` has exactly one `status='ready'` sweep and it is
`lane='script'`; `dispatch` is called at exactly two sites, both inside the schedule loop. The
doctor comment at `doctor.py:1623` says *"the kernel claims ready stages itself"*, and the comment
11 lines earlier (`1612`) says *"the kernel still claims ready stages by hand"*. Both cannot be
true. **The qualification:** `Work.claim` (pull mode, `holon claim`) *can* claim an agent-lane ready
stage — the employee session pulls it. So the accurate statement is: **an agent-lane ready stage is
reachable by a running employee session that pulls, and by nothing unattended.** That makes the
defect narrower and more precise than "unreachable", and it is the difference between a design gap
and an outage.

**V2. The heartbeat is design-bound, not load-bound, and the audit loops run ahead of the clocks.**
(`service.py:3310-3332`) — **confirmed.** `_tick_locked` runs `_salvage`, `reconcile_if_due`,
` sweep_leases`, `sweep_orphans`, `triggers()` (15 loops), `notify`, `_deliver` **before**
`take_due()`. A slow doctor, lint or backup therefore delays every clock in both tiers. This is the
unstated bottleneck, and it is real.

**V3. The script-lane ready sweep is unbounded.** (`service.py:3381-3390`) — **confirmed.** The SQL
carries no `LIMIT`, the loop checks `backed_off()` but no concurrency cap, and `foreground=False`
spawns one child per ready script stage. N ready script stages in one tick is N processes. For a
"system-wide automation" jump-start this is the sharpest scaling risk in the pack.

**V4. The dispatch-ledger fallback degrades to a log with no consumer.** (`service.py:3536-3578`)
— **confirmed.** When the `dispatches` INSERT fails, `begin_dispatch` falls back to
`self.work._event(...)`, which writes to **the same `wconn` that just failed**, inside
`except Exception: pass`; if that also fails it degrades to `_dispatch_log`. And
`record_dispatch`'s own failure path writes **only** to `_dispatch_log`, never attempting the event.
The fallback chain's last link is the file the code itself calls "the file that had no consumer".

**V5. A skipped recurring firing leaves `failure_streak` at 0 and escalates nothing.**
(`service.py:3490-3498`, `schedules.py:396-399`) — **confirmed, and the reviewer corrected my
prompt.** My B-ASK said a skipping schedule "records nothing"; the reviewer read `service.py:3496`
and found the `skipped: …` event. The event exists. The gap is that **nothing reads it**:
`take_due` advances `next_run_at` before the firing (`schedules.py:355-356`), so `schedule.stalled`
cannot fire; `record_outcome` is not called on the skip path, so `schedule.failing` cannot fire. A
schedule that skips forever is **durable-but-unread**.

**V6. The command pre-flight and the step DAG disagree, and neither sees the other's subject.**
(`service.py:102-116`, `3482`; `doctor.py:1373`) — **confirmed.** Both check only
`body.get("command")`. No code walks an operation's `steps[]` to resolve its commands
(`grep` over `lint.py` and the pre-flight paths returns nothing). And `command_resolves` splits on
whitespace and tests `parts[0]` with `shutil.which`, so a shell builtin misclassifies: measured
live, `command_resolves("cd /tmp && ls")` → **False**, `python3 -V` → **True**.

**V7. `doctor.run()` is 1,070 lines carrying 88 checks, and its containment is uneven.**
(`doctor.py:793-1899`) — **confirmed in the shape, corrected in the detail.** The AST walk finds
**20 `try` blocks** across the function, and the code comments show they are *deliberately narrow*
(a `sqlite3.OperationalError` guard for a pre-0031 table, a dead-runner guard for the smoke
runner). So "no try/except at all" is **refuted**; "no systematic per-check wrapper, unlike
`triggers()`" is **confirmed**. A raise in an unwrapped section still aborts every later check.

**V8. The vocabulary-seam claim is overclaimed.** (`D-EVIDENCE` D4, `service.py:3571`,
`gates.py:92`) — **confirmed.** Law 5 holds where a runtime check exists (`record_dispatch` against
`vocab.DISPATCH_OUTCOMES`, `promote` against `vocab.PROMOTION_RUNGS`). It does not hold for
persisted rows: the pristine archive carries **77 `record.status` + 7 `record.topic`** warnings —
84 vocabulary disagreements on `HEAD` that lint reports as warnings and nothing halts on.

**V9. The doctor's `schedule.dead` reads an unapproved plan where the kernel reads the approved
one.** (`doctor.py:1365-1376` vs `work.py:225-231`) — **confirmed.** The doctor joins `outputs` on
`p.id` for any `kind='recurring' AND enabled=1` row with no approval-state filter; `approved_plan()`
walks approve stages with `outcome='approve'`. Two readers of "what this schedule runs", two
answers.

**V10. The tick's report counts spawns as work.** (`service.py:3374, 3381, 3393`) — **confirmed.**
`{"spawned": True}` is appended before the child runs, so a dispatch that is refused, crashes or is
OOM-killed reads the same as one that ran. `holon tick`'s summary also omits `orphaned`, `held`
and `trigger_failures` counts from its printed line (`cli.py:1726-1730`).

**V11. A recurring template whose pipeline crosses an un-woken agent stage deadlocks after its
first firing.** — **confirmed by composition.** `doctor.py:1596-1603` (one wake = one employee =
one stage) + `service.py:3490` (any non-terminal prior firing skips the next) + V1. No new
mechanism is needed to produce it.

**V12. `promote()`'s irreversibility guard is a non-blank string check.** (`gates.py:92-94`) —
**confirmed.** Any non-empty `revert` passes; the docstring itself says the function does not run
it. "Every graft is reversible" is a promise about a text field, and the code says so out loud.

## Refuted — their finding, contradicted by the artefact

**R1. "Arming the heartbeat now guarantees rubric incident storms."** `_lint_health`
(`service.py:5361-5365`) opens **one incident per failing rule** and consults
`_incident_open(title)` first — a rule that keeps failing opens exactly one incident, not one per
pass. The dedupe is the mechanism, and the reviewer did not have the function. The dirty tree adds
findings; it does not add an unbounded incident stream. (It *can* add repair work through
`_recurring_findings` at threshold 3, which is the Agape → Eros edge working as designed.)

**R2. `doctor.py` has no exception containment.** See V7: 20 `try` blocks, deliberately narrow.
The underlying concern survives in weaker form; the claim as written does not.

**R3. `self._command_resolves` contradicts the module-level rule.** (`service.py:3444-3447`) — the
method exists, is documented as a deliberate delegator, and calls the module function. No
contradiction.

## Their finding that prompted one of mine — a defect neither of us had

**M1. Unreachable code at `service.py:3448`.** `_command_resolves` is:

```python
def _command_resolves(self, cmd: str) -> bool:
    return command_resolves(cmd)
    return shutil.which(token) is not None   # <- unreachable, and `token` is not in scope
```

Verified: the file parses, so the line is dead; `token` is a dataclass field elsewhere
(`service.py:578`), not a global here. Harmless today, and a live `NameError` for whoever deletes
the `return` above it while "cleaning up". The reviewer was circling this (they flagged the
module-level-vs-method split) and stopped one line short.

## Corrected — two defects in my own pack, both caught by the reviewer

**P1. `D-EVIDENCE` D2 says "88 (52 error, 38 warning in source)".** 52 + 38 = **90**, not 88. The
census dedupes by **check id** (88 distinct ids) while the severity counts are per `add()` **site**;
two ids are emitted at both severities (`schedule.nowake` has two `add("error", …)` sites). The
sentence should read: *88 distinct check ids, emitted at 90 (severity, id) sites — 52 error, 38
warning.* A `[LIVE]` figure that does not add up is worse than an absent one, which is the same
lesson the previous round learned.

**P2. B-ASK Q5 said a skipping schedule "records nothing".** It records an event
(`service.py:3496`); nothing *reads* it. The prompt was wrong and the reviewer corrected it from the
code. The finding survives in a sharper form (V5).

**P3. `B-ASK` said the kernel "has no agent-lane sweep" without naming pull mode.** The sweep
indeed does not exist; the conclusion "reachable only via a schedule" needed the pull-mode
qualification in V1.

## Measured directly this session — the questions the truncation left open

These answer the *factual* core of Q5 from the tree rather than from the reviewer.

**F5. Skip telemetry.** A skipped recurring firing writes a `schedule` event with note
`skipped: <task> from the last firing is open` (`service.py:3496`) and returns without calling
`record_outcome`. `take_due` has already advanced `next_run_at` and set `last_run_at=now`. So the
durable trace exists and is complete; **no sensor reads it**. `schedule.stalled` needs a stale
`next_run_at`; `schedule.failing` needs a non-zero `failure_streak`. Neither can fire. The row reads
`enabled=1, failure_streak=0, missed=0` forever. This is the "healthy-looking over never-fired"
class, and it is the cheapest real fix in this round: **count recent `skipped` events in the
doctor.**

**F6. The `cd` case.** `command_resolves("cd …")` → False, measured. `run_script` writes
`REFUSED: its command does not resolve on this machine` to the run's `driver.log`, submits the run
as a failure with exit 2, then disables schedules whose `template_id` equals **the step's own work
id** — a step node has no schedule, so a *step* whose command cannot resolve disables nothing.
Durable trace: the driver.log line and the run's `failure_class`. Gap: the disable targets the wrong
row for a step.

**F7. Lane breach.** A script-lane result graded above its approved grade closes as a **failure**
with an incident (`service.py:2752-2770`), and the cause is written as a `task` event. So a
successful run marked failed *does* leave a durable trace — the reviewer's concern (b) that the
five failure signatures contain no `lane_breach` class is correct, but the trace exists outside the
classifier.

**F8. Adopted units.** `reconcile()` writes `last_seen`/`last_seen_at` per row and is the only
writer; `automation.unseen` warns past `UNSEEN_GRACE` (1 h). The reconciliation itself runs inside
`try/except Exception: pass` in the tick, so its failure is silent — but `automation.unseen`
catches the *consequence* within ~1 h. Protective redundancy with a bounded latency, not a hole.

## The verdict this round actually supports

Not a green light. **One blocking condition and four that are cheap to clear**, ranked by
cost-of-being-wrong × difficulty-of-undo:

| # | condition | cheapest falsifier | owner |
|---|---|---|---|
| B1 | **The tree the heartbeat imports must be committed and green.** 51 dirty paths, the untracked `variation/` package, `code.dirty` as an error, 6 lint errors on the working tree | `git status --porcelain` empty inside `holon/`; `holon lint --strict` clean on `HEAD` | kernel |
| B2 | **The script-lane ready sweep needs a bound.** No `LIMIT`, no cap, one process per ready stage | a tick with N ready script stages spawns ≤ cap children | kernel |
| B3 | **Skips need a reader.** A schedule can skip forever at `failure_streak=0` | a doctor check fires on N consecutive skips | kernel |
| B4 | **The autonomous-execution gap must be decided, not assumed.** Add the agent-lane sweep and `schedule.nowake` fires falsely on every clock-less org; do not add it and half the graph is schedule-gated | a ready agent stage with no schedule row either advances or is named by a doctor check | Chair |
| B5 | **`steps[]` needs the same pre-flight as `command`.** | a step whose command does not resolve is refused before the firing | kernel |

The single finding that would change behaviour most per hour: **B4**, because every other row is a
hardening of a path that already runs, while B4 decides whether the unattended half of the graph
runs at all.

## What is kept

`pack.spec` + `PACK-AS-SENT.md` (build input and the bytes the reviewer saw), `REVIEWER-PROMPT.md`,
`census_automation.py` (every packed figure re-derivable), `DISPATCH.json`, `SEND.log`,
`RESPONSE.md` + `RAW-PAGE.md` (verbatim, cap noted), and this file.
---

# ADDENDUM — what the round's findings were used for (2026-11-20, same session)

The verification pass above is the round's verdict. This records what was done with it, so the
round's outputs are traceable to code.

## Fixed, with a guard and a ledger row each

| round finding | change | guard |
|---|---|---|
| **V3** the script sweep is unbounded (no `LIMIT`, no cap, one child per stage) | `[budget] max_script_spawns_per_tick` (default 8), enforced as a **count of spawns** rather than a SQL `LIMIT` — a `LIMIT` would let a backed-off row consume a slot and starve a runnable one behind it. A tick that reaches the bound reports `N SCRIPT STAGE(S) DEFERRED` | `test_the_tick_reports_script_stages_it_did_not_reach`, `test_the_tick_stops_spawning_at_the_bound`, `test_the_spawn_bound_is_zero_means_unbounded`, `test_a_backed_off_stage_does_not_consume_the_budget_of_a_runnable_one` |
| **V3, second half** `run_script` claimed with **no `exclude_depts`**, so `[budget]` and the smoke gate bound bodies and not scripts | the script claim passes `over_budget() + smoke_blocked()` — the same set the body lane uses, not a second rule | `test_the_attempt_ceiling_stops_the_script_lane_too`, `test_the_ceiling_is_the_same_set_the_body_lane_uses` |
| **V10** the tick's report appended a row for a claim that had **refused** | a refused foreground claim is recorded `{"script": sid, "claimed": False}` and counted as deferred, so a report cannot read as work for a run that never began | covered by `test_the_attempt_ceiling_stops_the_script_lane_too` (it asserts both halves) |
| **V6** the pre-flight checked `body["command"]` and never an operation's `steps[]` | one extractor, `service.operation_commands`, used by **both** pre-flights (the kernel's `_fire_recurring` and the doctor's `schedule.dead`), so they cannot disagree about what an operation runs. This also closes the divergence the reviewer found: the doctor joined `outputs` with no approval filter where the kernel read the approved plan | `test_a_step_command_that_does_not_resolve_disables_the_schedule`, `test_a_step_command_that_resolves_still_fires`, `test_the_shell_builtin_is_the_measured_case`, `test_the_doctors_pre_flight_reads_the_same_extractor` |
| **F5** a schedule that skips every firing is durable-but-unread | `schedule.skipping` in the doctor: three skipped windows on an **enabled** row, naming `schedule.nowake` as the cause. A disabled row is not reported (its own `disabled` reason already says so), and a single skip is not a failure | `test_a_skipped_firing_is_read_by_the_doctor`, `test_a_single_skip_is_not_a_failure`, `test_a_disabled_row_is_not_reported_as_skipping` |
| **M1** (mine) unreachable `return shutil.which(token)` under a real return, naming an out-of-scope `token` | deleted | `test_the_unreachable_line_is_gone` |
| the round's own stale map | `AGENTS.md`'s map carried `variation` inside a `{...}` list of `.py` files after it became a package; split into its own row | — |
| the round's own stale contract | `CONTRACT.md` §1 read as "the heartbeat claims a stage for an employee", which is only true for schedules and the script lane; it now says exactly what the heartbeat sweeps and names the two checks that report the two gaps | — |

## Mutation-verified

Each fix was reverted in place and the suite re-run. Every guard fires:

| mutation | tests that went red |
|---|---|
| `run_script` claiming with no `exclude_depts` | 2 |
| the spawn bound hard-wired to 0 (unbounded) | 2 |
| the unreachable line restored | 1 (plus the two above, which share the file) |
| `_fire_recurring` reverted to `body["command"]` only | 2 |
| the doctor's pre-flight reverted to `body["command"]` only | 1 |

A guard that cannot catch the defect is a description, not a guard — which is why the two
`steps[]` pre-flights were mutation-tested rather than assumed: the first cut of those tests passed
on the *broken* code, and the seam test had to be rewritten to bite.

## Two pre-existing failures, not caused by this round

`tests.test_automations.TheDoctorsEstateChecks` (2 tests) fail identically on a pristine
`git archive HEAD`: they write to `~/.config/systemd/user/`, which this session's file sandbox
holds read-only (`OSError: [Errno 30] Read-only file system`). Verified against the pristine
archive, not assumed.

## The lint state after the change

`holon lint --strict` on the working tree: **5 errors / 209 warnings**, down from 6 / 226, and
**no error is in `holon/`** — every remaining error is in the genome registry or an AD record. The
new `[budget]` key is bound (no `bind.config` finding), which is the lint rule that a new config
key must be documented in `docs/BYLAWS.md` §6.

---

# ADDENDUM 2 — record integrity: I damaged the pack record, and how

**The round's `PACK-AS-SENT.md` no longer holds the bytes that were posted.** At 23:43 I ran
`build` against the round to check that its sources still reproduced the sent pack, and `build`
overwrote that path. It could not have matched: eight of the pack's sections are code slices of
`holon/execution/service.py` and `holon/integrity/doctor.py`, and both files changed when this
round's findings were fixed. The rebuild is 57,396 B where the sent pack was **51,777 B**
(`DISPATCH.json.pack_bytes`, sha256 `4f048dbbbe37d0b2…` in `SEND.log`).

The exact sent bytes are not recoverable from this checkout — no copy exists on disk, and the
conversation was not retained at a URL this directory records. What remains is honest:

- `SEND-RECORD.md` — the facts of the send and an inventory of what each file is;
- `PACK-REBUILT-AFTER-FIXES.md` — the rebuild, renamed so its name stops claiming to be the post;
- `RESPONSE.md` / `RAW-PAGE.md` — the reviewer's reply and the scrape it came from, which are the
  authoritative record of what was reviewed.

**Nothing about the round's findings depends on the lost bytes.** Every finding in this file was
verified against the tree, not against the pack, and the pack's figures are re-derivable by
`census_automation.py`. What is lost is the audit-trail convenience of being able to re-read the
exact message, not the evidence.

**The rule this produced, for the next round:** a sent pack is a record and its filename is a
promise. Build to a scratch path and compare, never let `build` write over `PACK-AS-SENT.md`. The
drift gate could not catch this — it excludes a round that has a `SEND.log`, because a sent round's
sources are expected to move — so the guard has to be the operator's habit.
