# Audit: the unified automations infrastructure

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