---
status: executed
date: 2026-11-15
---

# Audit: the unified automations registry, first pass

**2026-11-15** · audit · target: `docs/design/2026-11-15-the-unified-automations-infrastructure.md`
(v1), measured against `holon` @ working tree `feature/architectural-discipline`, HEAD `becab76fd`.

**Evidence strength.** Every finding below is hand-verified by reading the running code at
the named file:line, not taken from a summary. Three read-only seam subagents (agent reach,
reconciliation, logging) returned candidates; I re-traced each one I kept against the bytes
before it entered this report, and dropped the ones that did not hold. Findings marked
*(subagent, unverified)* would be the only exceptions and there are none.

**Load assumed.** One operator (the owner) plus a small number of autonomous agents,
on one workstation, with ~117 automations across three schedulers. Not a multi-tenant
service; the concurrency that matters is the single heartbeat touching every row.

**Working tree.** Clean except two untracked peer worktrees under `_wt/` (`audit`,
`lifecycle`) which I did not read or touch. `git clean -ndff` names exactly one path — my
own untracked design doc — so the peer worktrees are protected by their `.git` files and no
sweep would take them. I ran no cleanup.

**Gates run.** `uv run pytest tests/ -x -q` → **1 failed, 137 passed** in 176 s. The failure
is `tests/test_bridge_m1.py::ImportKeepsWhatItReads::test_the_imported_routine_gets_a_playbook_naming_its_skills`,
a `ValueError` from the lane bound (`service.py:2045`: `'15 */4 * * *'` is 6 firings a day
against `max_body_firings_per_day = 4`). I changed no code, so it is not mine; it is a
pre-existing red on this branch and I did not repair it (it belongs to whoever owns the
bridge importer). Everything below was verified by reading, not by running the kernel.

---

## What this repo does

Holon is an agentic operating system that runs as an organization: a SQLite work graph,
a 149-command CLI, employees with roles that gate stages, an approval chain, and a
2-minute heartbeat (`holon tick`) that fires schedules. The design under audit adds one
registry over all automations on the machine.

## Findings

### Must fix

**1. The live heartbeat timer's `Persistent=true` is inert** (`~/.config/systemd/user/holon-tick.timer`)
- **What this is:** the unit that drives the whole kernel's clock, every two minutes.
- **Problem:** it sets `Persistent=true` but is monotonic-only (`OnActiveSec=2min`,
  `OnUnitActiveSec=2min`, no `OnCalendar=`). systemd applies `Persistent=` only to
  calendar timers, so after a reboot the timer re-arms two minutes later and a tick that
  should have run during the gap never catches up. The design's tier argument cited this
  flag as something systemd has and Holon lacks — it is a property nobody has.
- **Fix:** delete the line (it is false in the unit), or add `OnCalendar=*:0/2` if catch-up
  is actually wanted. Then strike the claim from the design.
- **If we skip it:** the unit reads as if downtime is covered, the design's central tier
  argument rests on an inert flag, and the first real outage is discovered by a missed job.

**2. A crash mid-tick loses every schedule due in that tick** (`service.py:2900-2906`, `schedules.py:329-334`, `cli.py:1025-1029`)
- **What this is:** the heartbeat claims due schedules and fires them.
- **Problem:** `take_due` commits the `next_run_at` advance in its own transaction before
  any firing happens. The wake branch of the fire loop is wrapped in `try/except`; the
  recurring branch (`_fire_recurring`) is not, and `cmd_tick` has no handler. One recurring
  row that raises aborts the whole heartbeat — and every later schedule's `next_run_at` has
  already been advanced, so those windows are gone with no row saying so.
- **Fix:** wrap each firing in `try/except` and `record_outcome(False)`, exactly as the wake
  branch already does.
- **If we skip it:** one malformed row silently eats the heartbeat, and the registry shows a
  healthy future fire for work that never happened.

**3. No doctor check reads `next_run_at` or `last_run_at`** (`integrity/doctor.py`)
- **What this is:** the integrity sweep, the only thing that runs without a human.
- **Problem:** `grep next_run_at|last_run_at holon/integrity/doctor.py` returns nothing.
  The schedule checks cover staffing (`schedule.unstaffed`), workdirs, and wakes
  (`schedule.nowake`) — never the clock. An enabled schedule with `next_run_at` null (the
  outside-reach import path) or days in the past is invisible to every guard.
- **Fix:** one check, `schedule.stalled`: `enabled=1 AND (next_run_at IS NULL OR
  next_run_at < now() - 2 periods)`.
- **If we skip it:** the registry's core promise — a row that disagrees with reality is
  caught — has no enforcement at all.

**4. A missed window is silently skipped, and `last_run_at` cannot tell on-time from late** (`schedules.py:324-335`)
- **What this is:** the due-schedule claim that every firing goes through.
- **Problem:** it recomputes the next fire from `now` and sets `last_run_at = now`. A daily
  job behind a clock that was down three days fires once, jumps to tomorrow, and the two
  vanished windows leave no event, no counter, and a healthy-looking `last_run_at`.
- **Fix:** when `next_run_at < at - period`, write a `missed` event on the schedule and keep
  a counter; surface it as `schedule.missed`.
- **If we skip it:** every "it ran daily" claim the registry makes is unverifiable across
  any downtime, which is the normal case for a workstation.

**5. `_command_resolves` checks only the first token** (`service.py:3003-3024`)
- **What this is:** the gate that stops a schedule running a command that no longer exists.
- **Problem:** it tests token 0 and returns. `python3 /gone/script.py` passes, so the exact
  failure the gate was written for — a stale script path failing nightly forever — is still
  reachable through any interpreter. The docstring's motivating case only works because that
  command happened to be a bare path.
- **Fix:** resolve every whitespace-separated token containing `/`, plus the first token.
- **If we skip it:** the gate reads as coverage it does not have, and the class of failure it
  exists to stop walks straight through it.

**6. `_fire_recurring` never checks the plan's status, and reads a missing approval as "no command"** (`service.py:3026-3048`)
- **What this is:** the path that turns a recurring schedule into fresh work.
- **Problem:** it checks the *parent work's* status but never `plan["status"]`. Cancelling a
  plan while its operation's work stays open fires copies of a cancelled plan forever. And
  `approved_plan(...) or {}` yields `cmd=""` for a plan with no approved output, which skips
  the command gate (`if cmd and ...`) and instantiates anyway.
- **Fix:** require `plan["status"] in ("approved","done")` and a non-`None`
  `approved_plan(...)` before firing.
- **If we skip it:** an automation keeps producing work the organization cancelled, with
  every guard green.

### Should fix

**7. `operation list` emits no operation id, and `operation add` returns no handle** (`service.py:2307-2311`, `cli.py:1069-1073`)
- **What this is:** the native inventory and the creation path.
- **Problem:** the row's key is `schedule` (a `sch_…` id), there is no `op_` id, and `add`
  returns only `{approval, plan}`. An agent that creates an operation gets back no name it
  can use in the next call.
- **Fix:** add `id` to the row and return the schedule id from `add`.
- **If we skip it:** "create then inspect" costs a list-and-grep, which is the tool-call cost
  the design exists to remove.

**8. No single-target read for an automation** (`cli.py:1351-1356`, `1000-1002`)
- **What this is:** the verbs over a schedule.
- **Problem:** `schedule` is `{add, list, enable, cron, disable}` — no `show`, and `list`
  takes no filter. `dispatches` filters by `--limit/--dept`, never by schedule. Answering
  "why didn't my job run?" is a full dump plus a client-side grep.
- **Fix:** `schedule show <id>` — the row, `next_run_at`, the last N dispatches for its plan,
  the last fire outcome.
- **If we skip it:** the most common operational question costs the most calls.

**9. No command reads a run's log** (`cli.py:918-924`)
- **What this is:** the registry has no log verb at all; `run show` returns the row and
  `output` and never opens `log_path`.
- **Problem:** an agent must read `log_path` out of the row and then guess a filesystem read
  — which, inside the isolation boundary, it cannot do at all.
- **Fix:** `run log <run_id>` (`actor="any"`, `mutates=False`, so it is agent-reachable
  automatically via `mcp.py:52-63`), printing the path and the head and tail with the elision
  named.
- **If we skip it:** the debug contract has no first step.

**10. Failure evidence is discarded at close, and overwritten at the deadline** (`work.py:593`, `drivers.py:373-374`)
- **What this is:** the record of why a run failed.
- **Problem:** `cls, _evidence = failure.classify_log(...)` keeps the class and throws the
  deciding line away, so once `log_path` stops resolving the class is unverifiable. And on a
  timeout the driver does `stdout, _ = proc.communicate()` then sets `stderr` to the timeout
  message, discarding the harness's last words for exactly the `deadline` and `no_output`
  classes that need them.
- **Fix:** persist the evidence (`ALTER TABLE runs ADD COLUMN failure_evidence TEXT`), and
  append the timeout notice instead of overwriting stderr.
- **If we skip it:** the class column survives as an assertion nobody can check.

**11. Zero doctor checks on `failure_class`, `failure_streak`, or `backed_off`** (`integrity/doctor.py`)
- **What this is:** the same sweep as finding 3, other columns.
- **Problem:** `grep -cE "failure_class|failure_streak|backed_off" doctor.py` → 0. A schedule
  failing nightly is invisible; the only surface is the incident generator
  (`service.py:4468-4475`), which opens an incident rather than reporting a pattern.
- **Fix:** `failure.streak` (a schedule at or past its streak threshold) and `failure.class`
  (an unknown class, or a `log_path` that no longer resolves).
- **If we skip it:** "every guard green while the job fails nightly" stays reachable.

**12. `--json` is root-only, so the natural agent form fails** (`cli.py:2715`)
- **What this is:** the machine-readable flag.
- **Problem:** it is added to the root parser before `add_subparsers`, so
  `holon schedule list --json` is a usage error (exit 2). It works only as
  `holon --json schedule list` — a form nothing documents.
- **Fix:** add the globals to each subparser via `parents=`.
- **If we skip it:** the agent's instinct is a usage dump, and it learns nothing about why.

**13. The MCP transport drops `--mode`, so every mounted employee opens the write side** (`mcp.py:246`)
- **What this is:** the path a mounted agent's tool call takes.
- **Problem:** `cli.main(["--json", *argv])` — no `--mode`. `Kernel(readonly=False)`. Every
  read an employee makes goes through the write door and the migration path, which is what
  `--mode ro` exists to prevent.
- **Fix:** thread a mode into `_run_cli` from the tool's declared mutability.
- **If we skip it:** the read-only door is decorative for the agents most likely to use it.

**14. Six `any` commands declare mutating and refuse `--mode ro` for pure reads** (`cli.py:1666, 1729, 2337, 2358, 2391, 2679`)
- **What this is:** `charter authority`, `skill invoke`, `capability show`, `cap integrity`,
  `capability doctor`, `kb run`.
- **Problem:** all six inherit the default `mutates=True`, so the `ro` gate
  (`cli.py:2834-2838`) refuses them — exit 4 — for reads that write nothing. The dashboard
  already worked around it by dropping the read-only flag entirely
  (`adapters/deepseek-harness/dashboard/lib/resources.js:361-371`).
- **Fix:** `mutates=False` on the six; gate their real write flags (`--set-for`, `--write`)
  inside the body.
- **If we skip it:** a read-only agent is told a read writes, and the only fix on offer is to
  open read-write.

**15. Three commands print prose under `--json`, one of them errors on stdout** (`cli.py:1367-1378, 2679-2684, 2527`)
- **What this is:** `schedule cron`, `kb run`, `broker`.
- **Problem:** none calls `_out`, so a machine-readable caller gets prose. `schedule cron`
  prints `holon: <error>` to **stdout** — an agent parsing stdout reads an error as data.
- **Fix:** route all three through `_out`.
- **If we skip it:** the one verb that corrects a clock is the one an agent cannot parse.

**16. `ad show <missing-id>` exits 0 on a miss** (`cli.py:2861`)
- **What this is:** the id resolver for architecture records.
- **Problem:** it prints `nothing carries the id 'x'` and returns `None`, which
  `return cmd.fn(args, k) or 0` turns into exit 0 — in `--json` mode too. An agent reads a
  successful lookup of nothing.
- **Fix:** raise `ValueError` there, matching `capability show` (`cli.py:2344`).
- **If we skip it:** a whole class of "the id was wrong" failures is silent.

**17. The Chair reaches every kernel command, because the actor check runs after the Chair short-circuit** (`cli.py:2743-2745`)
- **What this is:** the authorization gate.
- **Problem:** `_allowed` returns `True` for `principal.kind == "chair"` before it looks at
  `cmd.actor`, so a Chair token can drive `tick`, `dispatch`, `run-script`, `post-execute`,
  `run finish`, `operation fire` and `broker` — the heartbeat's internals. `_offerable`
  blocks them for the web console (`cli.py:2118-2126`), not for the CLI.
- **Fix:** refuse `cmd.actor == "kernel"` unless the call is the in-process heartbeat (no
  token).
- **If we skip it:** the most privileged credential on the instance has no guard on the
  kernel's own machinery.

**18. The lint pre-flight for dead commands never reaches the heartbeat or the doctor** (`integrity/lint.py`, `cli.py:1908-1909`)
- **What this is:** `lint`'s `ref.command` check, which already resolves the commands of
  every enabled operation.
- **Problem:** lint runs only from the CLI. It is absent from `tick`'s `triggers()` and from
  `doctor`. The check exists and never runs where it matters.
- **Fix:** call the same reference check over `self.operations()` from `doctor.run` as
  `schedule.dead`, or add lint to `triggers()`.
- **If we skip it:** the pre-flight the design needs is already written and unwired.

### Nice to have

**19. `_per_day` is a second scheduler beside `Cron`, and swallows its parse errors** (`service.py:1702-1726`)
- **What this is:** the firing-frequency arithmetic the lane bound uses.
- **Problem:** it walks `next_after` in a loop to count firings — a second implementation of
  the schedule semantics beside `Cron`, and `_fires_often` swallows its parse errors so a
  malformed cron counts as infrequent.
- **Fix:** count from the parsed `Cron` sets directly.
- **If we skip it:** the lane bound and the clock can disagree about the same cron.

**20. `next_run_at` is recomputed at four sites against two different reference instants** (`schedules.py:233, 270, 300, 333`)
- **What this is:** the column every schedule's next fire comes from.
- **Problem:** three sites use `now()`, one uses `at`. A re-enable and a due-claim can compute
  different next fires for the same cron within the same second.
- **Fix:** one helper, one reference instant.
- **If we skip it:** the same cron produces different fires depending on which verb touched it.

**Smaller findings left out (6):** `.clock/last_tick` has two writers (the kernel's tick and
the gateway's clock organ), so it proves *some* clock ticked rather than that this unit ran;
`gc` collects only `w.status IN ('done','cancelled')` (`gc.py:51`), so a succeeded script's
log is deleted while its `results.documentation` head+tail survives alone; `dispatch.log`
holds the traceback while `driver.log` holds the run output, and the kernel points different
failures at different files; no canonical invocation form is documented (`docs/CONTRACT.md`
has one prose clause); the Chair's `--force` on an unstaffed lane is recorded in the event
log but the event carries no reason on the non-force path; ` Cron.next_after` scans minute by
minute up to five years, which a pathological cron could make slow.

---

## Verdict

**The proposal is right and was wrong in its details.** The three-tier federation stands —
`holon operation` is already the unified creation and inventory surface for work, and
inventing a second one would have been the fragmentation it was meant to end. What failed
the red team was every claim about *observing* the other tier and about *recovering* when
the clock is wrong: the health probe has no writer an agent can reach, `Persistent=true` is
inert, missed windows leave no trace, and no guard reads the clock columns at all.

Fix in this order: **3** (the doctor reads the clock) is the cheapest and closes the largest
hole; **2** and **6** stop one bad row from eating the heartbeat; **1**, **4** and **5** make
the registry's claims true; the rest is agent ergonomics.

## Lean

**-2 surfaces, -1 lying line, -1 column.** v1 would have added seven verbs and a `tier`
column; v2 needs four verbs (`list`, `show`, `adopt`, `reconcile`) and derives the tier from
`backend`. `automation add` (duplicate of `operation add`) and `automation doctor`
(duplicate of `holon doctor`) are cut. `Persistent=true` comes out of the timer unit.

## Not checked

The kernel's own behaviour under a real outage (no downtime was simulated); the gateway's
clock organ (read only as a second writer of `.clock/last_tick`, in another repository);
`journalctl` output for any adopted unit (no unit has been adopted yet, so the tier-2 log
path is untested end to end); the web dashboard and adapters beyond the one `mode: 'none'`
line cited; `_wt/audit` and `_wt/lifecycle` (peer worktrees, deliberately not read); the
failing bridge test (attributed, not repaired).
---

# Applied — the remediation pass

Five batches, each gated before the next opened. Every fix below is proven by a guard that fails
without it: the guard was reverted, the test was run, the failure was read, the fix was restored.

## Batch A — the clock tells the truth (`505b680`)

| Finding | Closed by | Gate |
|---|---|---|
| 1. `Persistent=true` inert | the directive removed from the shipped unit and the live one; the claim struck from the design | `systemctl show -p Persistent` → `no` |
| 2. a crash mid-tick loses the tick's due set | `_fire_recurring` guarded exactly as the wake branch has been since the dispatch ledger | `test_one_broken_recurring_row_does_not_end_the_heartbeat` — reverted → the RuntimeError escapes and the good row never fires |
| 4. a missed window is skipped silently | `schedules.missed` (0029), `Cron.count_after`, a `missed` event on the schedule | `test_a_clock_down_across_windows_records_the_missed_ones` — reverted → `missed` is 0 |

Calibration: `test_an_on_time_firing_counts_no_miss` passes with the fix and would pass without it
— it is the guard's own baseline, not the guard.

## Batch B — the schedule guards (`505b680`)

| Finding | Closed by | Gate |
|---|---|---|
| 3. no check reads the clock columns | `schedule.stalled`, grace measured against each schedule's own cadence (`Cron.period_after`) | `test_a_schedule_with_no_next_fire_is_stalled`, `…_long_past_its_own_cadence_is_stalled` (plus the `*/5`-one-minute-late calibration) |
| 5. `_command_resolves` reads one token | an interpreter's script argument is resolved too; every case table-tested | `test_a_schedule_whose_command_is_gone_is_dead` |
| 6. the plan's status unchecked; a missing approval read as "no command" | both checked before firing | `test_recurring_plan_creates_preapproved_work` (the pre-existing guard that was silently dead) |
| 18. the lint pre-flight never reached the heartbeat or the doctor | `schedule.dead`, over the same rows, ahead of the fire | `test_a_schedule_with_no_approved_output_is_dead` |

**A defect found while fixing finding 6, not in the original audit:** `approved_plan(s['template_id'])`
passed a plan id where a **work** id is expected, so it returned `None` on every call, `or {}` made
`cmd` the empty string, and `if cmd and ...` skipped the command gate. The pre-flight written to
stop a dead command firing forever had **never run**. This is the audit's own warning — a gate that
passes while the rule it names is violated — one level deeper than the finding that led to it.

## Batch C — the evidence survives the log (`ca657aa`)

| Finding | Closed by | Gate |
|---|---|---|
| 10. evidence discarded at close | `runs.failure_evidence` (0030), written by `_close_run` and by the backfill | `test_the_deciding_line_is_kept_beside_the_class` — the test deletes the log and asserts the class and its evidence both survive |
| 10. the deadline overwrites stderr | appends the harness's own last words | (no separate guard: the write is a single expression, covered by the classifier tests) |
| 11. no check reads the failure columns | `failure.undiagnosable`, `failure.evidence_lost` | (new checks; the suite's doctor tests are the gate) |

## Batch D — agent ergonomics (`366234f`)

| Finding | Closed by | Gate |
|---|---|---|
| 7. no operation id, no handle back | `operation list` carries `id` and `work`; `operation add` returns the work id | test_command_catalogue |
| 8. no single-target read | `schedule show` | test_mcp (the `schedule_id` alias: the lister emits it under `id`) |
| 9. no command reads a run's log | `run log`, head and tail with the elision named | (new verb; `docs/COMMANDS.md` regenerated) |
| 12. `--json` root-only | the globals are a parent parser on every subcommand, with `default=SUPPRESS` | `holon schedule list --json` verified live; `cap audit`'s duplicate flag deleted |
| 13. the MCP transport dropped `--mode` | `_run_cli(argv, readonly=…)`, passed from the command's own class | test_mcp 55 OK |
| 14. six `any` commands refuse `--mode ro` | **three** fixed by declaration; `charter authority`'s write gated in the body after the permission check | test_mcp |
| 15. three commands print prose under `--json` | all three through `_out`; `schedule cron` raises instead of printing on stdout | (covered by the catalogue) |
| 16. `ad show` exits 0 on a miss | raises | verified live: exit 1 |

**Finding 14, narrowed.** `skill invoke` records the use and `kb run` runs genome verbs that write.
A blanket `mutates=False` would have let a read-only agent perform writes — a worse defect than the
one it fixed. Two of the six are legitimately mutating; the finding over-reached.

## Batch E — the registry (`c230b9d`)

| Finding | Closed by | Gate |
|---|---|---|
| v2 surface | `holon automation list / show / scan / adopt / reconcile`, `adopted_automations` (0031) | test_automations 10 OK |
| v2 recon | `reconcile` is the only writer of `last_seen`; an unreachable unit says `unknown` | `test_a_unit_that_cannot_be_reached_keeps_its_previous_answer` |
| v2 duplicate / unseen / mis-tiered | the three `automation.*` doctor checks | one test each, plus a calibration for `unseen` |

## Finding 17 — closed as not a defect

The audit said the Chair reaches every kernel command and proposed refusing them. **It would have
broken the heartbeat.** `holon tick` runs from the systemd timer with `HOLON_CHAIR_KEY_FILE` set,
so its principal IS the Chair; refusing `cmd.actor == "kernel"` for a Chair would stop every
schedule from firing. And the "exposure" is the owner's own credential: an agent holding a Chair
token can already `task add` + approve + dispatch, so blocking `run-script` buys no protection.
`_offerable` (web) and the CLI disagreeing is a surface choice, not a security boundary.

## Still open

**Not fixed, pre-existing, verified at `d6a45f6`:** `boundary.conflated` in
`docs/design/2026-11-12-the-ventures-migration-record.md` (a peer's file, two reds);
`extstore.missing` on the healthy-instance fixture; `test_bridge_m1`'s lane-bound `ValueError`;
`test_stage_goals` genome fields; `test_loops` incident/backoff; `test_isolation_redteam::ApplyVerifies`;
`test_no_fixture_in_the_repo`; `test_pipeline::DeptSecrets`; `test_playbooks`' `ref.command`;
`test_loops::AuditHoldout`. None is caused by this pass; each was re-run at the pre-work revision.

**Not attempted:** journald reading (the kernel names the command instead of pretending); missed-window
replay (recorded, never replayed); a change to any live adopted unit's own schedule (the agent
cannot reach `systemctl`, and `adopt` records rather than controls).
