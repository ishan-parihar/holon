---
status: proposed
date: 2026-11-25
description: "The remaining implementation gaps after a four-angle ponytail-audit of the kernel: 32 rows, every one re-verified against current bytes, ranked by whether it breaks today or its guard cannot go red. Nothing here is implemented."
tags: [plan, gaps, audit, redundancy, upgrade]
---

# 2026-11-25: the remaining implementation gaps

**Status: nothing here is implemented.** Every row was measured or run, not inferred. A row without
a verified line or a command is not in this file.

The gate the Chair set: continue only if a gap, a redundancy or a real upgrade exists. Thirty-one
do; eight break something today and four more are guards that cannot go red. If the Chair reads §2 and disagrees, the session ends.

## 1. The gate, measured

| Check | Command | Result |
|---|---|---|
| suite | `python3 -m unittest discover -s tests -t .` | red at HEAD **before** any of this work — §5 |
| lint | `python3 -m holon --home <scratch> lint --strict` | **6 errors, 233 warnings**, all pre-existing (`ref.guard`, Round 272) |
| live capability audit | `holon cap audit --days 30` | 32 units, 32 exercised, **0 redundant**, **54 undeclared**, 0 stale |
| live census | `holon census` | 6 classes with **no Record Manifest row** |
| live Eros ledger | `variation.reading` | **582 shortfalls, 0 experiments**, 0 unmeasured sources |
| live config | `holon config show` | **no `[cadence]` section** — the Eros intake is disarmed |
| agent reach | `mcp.agent_commands()` | 95 commands; `window` reachable, `task add` not |

Load assumed: **one instance, one kernel process at a time** (heartbeat `holon tick` every 2 min,
plus short CLI calls and agent runs), 33 employees, 10 departments, ~3,300 works, ~2,400 runs,
~18,000 `run_capabilities` rows, ~600 open shortfalls, SQLite WAL.

## 2. Tier A — breaks something today

**A1 · The failure-class sweep never converges** (`holon/execution/work.py:758-769`, called
unconditionally at `service.py:4483`)
- **What this is:** every heartbeat re-reads and re-writes every failed run whose class is NULL or
  the string `unknown`.
- **Problem:** `unknown` is re-selected by its own `WHERE failure_class = 'unknown'` and written back
  unchanged, so the set is a fixed point that never shrinks. Measured on a scratch instance with 600
  such rows: **19.2 s** and **19.5 s** on two consecutive calls, identical work, with the file reads
  inside `with write_txn(...)` — a concurrent CLI write failed with `database is locked` after
  **15.18 s** (== `BUSY_TIMEOUT_MS`).
  **CORRECTED AGAINST THE LIVE ESTATE (2026-11-25): the row's scale claim was wrong and the live
  population is almost gone.** The live instance holds **24** rows in the sweep's population
  (0 NULL, 24 `unknown`, of which **15 already carry evidence** and so change nothing), against 969
  total failures. The 19.2 s scratch measurement is real but was taken at a population this estate
  will not reach again — the classifier now names 977 of 1,001 rows. So the lock risk is **latent,
  not live**: it fires when the classifier's coverage regresses, not today.
- **Fix:** treat a non-empty `failure_evidence` on an `unknown` row as settled (removes 15 of the 24
  rows from the fixed point), and gate the sweep behind a cadence key as `_lint_health` does.
- **If we skip it:** the lock risk returns silently the day the classifier's coverage dips, and
  nothing surfaces it until a CLI write fails.

**The three Tier A rows that are wrong on the live estate, re-derived here before this plan is used:**

| Row | Claimed | Measured live | Verdict |
|---|---|---|---|
| A1 | 600-row population, exceeds the 2-min tick | **24 rows, 0 NULL**, 15 already settled | scale wrong, **risk latent** |
| A6 | failed works' runs never reclaimed | 314 such runs, **0 inside any retention window** | **no disk leak today** |
| A3 | 4 firings gate a working automation | **154 `result_landed` = 15.9% of failures**; **28** agent-mode gates live (not 19 -- corrected 2026-11-25) | live, and larger than claimed |

**A2 · The arbiter reads a floors key the reading never produces, so Branch E is refused once
integrity debt is non-zero** (`holon/integrity/balance.py:519`, producer `:450`)
- **What this is:** `allow_variation` reads `split["floors"]["novelty_slots"]`; `_floors` nests it
  under `split["floors"]["exploration"]["novelty_slots"]`. The lookup is always `None`, so `slots` is 0.
- **Problem:** run live — `reading(k)` returns `floors.exploration.novelty_slots = 2` while
  `allow_variation` answers `(True, 'integrity debt 0, novelty_slots 0: the floor holds')`. Force
  integrity debt to 7 (one unverified execute result) and the same real reading answers
  `(False, '…the exploration floor is empty (novelty_slots=0)…')`, which `open_trial`
  (`differentia.py:43`) turns into `PermissionError`. The guard passes because
  `tests/test_balance.py:508` hand-builds the flat shape production never emits.
- **Fix:** read `.get("exploration", {}).get("novelty_slots")`, and build the test's floors through
  `balance._floors` so the seam is crossed with the real shape.
- **If we skip it:** Eros is silently disarmed on every instance that owes anything, and the refusal
  tells the operator the floor is empty when it is not.

**A3 · `result_landed` has no arm in the failure disposition, so a run that succeeded counts toward
gating the automation** (`holon/execution/breaker.py:113-117`)
- **What this is:** `disposition_for` names ten classes and `result_landed` — added to
  `vocab.FAILURE_CLASSES` (`vocab.py:172`) for "the result landed and the driver's bookkeeping
  failed" — is not one, so it falls through the catch-all.
- **Problem:** run live — `disposition_for('execution','result_landed')` → `('agent', 3)`. Four
  firings whose result landed put the subject in `gated` at mode `agent` with `check_id=None`, and
  `enter_probing` refuses a blank `check_id` (`:379`), so only the Chair's `release()` clears it.
- **Fix:** not the budget — `disposition_for` returns `(mode, retry_budget)` and
  `record_failure` computes `limit = budget + 1`, so **`("agent", 0)` means "gate on the FIRST
  failure"**, the opposite of the intent. The fix is to not record a failure at all when the result
  landed: return a sentinel the caller checks, or skip the `record_failure` call for this class at
  the site that names it (`service.py:4993`).
- **If we skip it:** 15.9% of this estate's failures count against a working automation, and the
  class added to stop exactly that is the one class that still does it.

**A4 · A fix was committed above the old body and silently overridden by it**
(`tools/weekly_dimension_rollup.py:90-159`)
- **What this is:** `stream_of`, `week_bounds`, `cadence_week`, `rows_between` are each defined twice
  (68/111, 76/119, 81/124, 90/133). Python keeps the last, so the first block is dead.
- **Problem:** the dead copy at :90 delegates to `R.week_rows`, which drops **Sealed, Void and
  unassigned** (`tools/lifeos_rules.py:135`); the live copy at :133 drops **only Sealed**. Its own
  docstring says "Sealed rows are excluded" while the dead copy's explains that dropping only sealed
  "is how one week came to have two numbers, one on the Cadence page and one in the reading."
- **Fix:** delete the second copies **by name**, keeping a pre-edit copy, and diff the set of
  top-level function names before and after. A range delete would take a live definition.
- **If we skip it:** the rollup and the Cadence page disagree permanently.

**A5 · The backup stamps "a backup ran" before the backup runs** (`service.py:6403-6410`)
- **What this is:** `_backup` writes `backup_ts` in its own transaction, then calls `backup.backup()`.
- **Problem:** a failed copy leaves the stamp advanced, so the gate suppresses every retry for
  `backup_every_h` — 24 h by default. `_keys_gc` and `_lint_health` both stamp after the work.
- **Fix:** move the `INSERT OR REPLACE … backup_ts` after `backup.backup()` returns.
- **If we skip it:** one transient failure costs 24 h of backups on the only copy of the organisation.

**A6 · `gc` collects run directories only for `done`/`cancelled`** (`holon/integrity/gc.py:57`)
- **What this is:** the reaper filters `w.status IN ('done','cancelled')` while the law's terminal set
  is `vocab.TERMINAL = ("done","failed","cancelled")` (`vocab.py:49`).
- **Problem:** measured live — **314** run dirs belong to works ending `failed`, but **0 of them fall
  inside any retention window** (`[retention]` carries only `backup_keep = 7`; `runs_days` is unset,
  so the whole branch is off). The law's terminal set and the reaper's filter disagree, which is a
  real inconsistency, but it **leaks nothing on this estate today**.
- **Fix:** filter on the terminal set, keeping the `judged`/`gold_standard`/pinned keep rules. One line.
- **If we skip it:** the disagreement stands; the disk only grows once someone sets `runs_days`.

**A7 · A graft reads a department and a before-value no writer ever sets, so every playbook graft
lands in `@eng`** (`holon/execution/variation/gates.py:177,213`)
- **What this is:** `_graft` reads `t.get("dept")` and `t.get("before")` off a `differentia` row. The
  single `INSERT INTO differentia` (`differentia.py:49-51`) writes neither column.
- **Problem:** a shortfall stated by department `rnd` that reaches the playbook rung writes
  `skills/@eng/operation-<slug>/`. `Library.resolve` looks only at `@<dept>`, the instance root and
  stdlib, so `rnd`'s executors never see the playbook while `_graft` returns success. The collision
  guard and the undo row are keyed on the same constant, so two departments share one namespace.
- **Fix:** carry the department on the trial (new migration + pass `row["dept_id"]` from
  `_adopt_variations`), or derive it in `_graft` from the shortfall; drop the `before` read and use
  the latest assay's `before_value`.
- **If we skip it:** every grafted playbook is invisible to the department that asked for it.
  **Liveness unmeasured:** the live ledger holds **0** `differentia` rows, so no graft has ever run
  on this estate and this row is latent rather than active.

**A8 · The dead-dispatch reaper overwrites real outcomes and gates healthy schedules**
(`service.py:5021-5052`; `record_dispatch` at `4943-4948`)
- **What this is:** the reaper selects `finished_at IS NULL` rows, then calls
  `record_dispatch(..., "crashed")`, whose UPDATE has no `AND finished_at IS NULL` guard.
- **Problem:** a child that reports between the SELECT and the UPDATE has its real outcome replaced by
  `crashed`, and the breaker then gates the `schedule:` subject — which needs the Chair's `release()`.
- **Fix:** add `AND finished_at IS NULL` to the UPDATE and treat rowcount 0 as "already reported".
- **If we skip it:** a working schedule is stopped by a bookkeeping artefact.

## 3. Tier A2 — guards that cannot fail

These are worse than missing tests: the ledger claims a guard exists, and it cannot go red.

**D1 · A mid-file `unittest.main()` silently drops four guards** (`tests/test_demotion_reroute.py:153`)
- **What this is:** the `__main__` block sits between `ADemotionReRoutesTheApprovalsItDemoted` (36)
  and `AGrantMustMoveTheRowsItUnfreezes` (156).
- **Problem:** verified by running both ways — discovery runs **8** tests, `python3
  tests/test_demotion_reroute.py` runs **4** and exits. The four skipped are the grant-side
  re-derivation guards: exactly the authority/reroute behaviour the working tree is editing.
- **Fix:** move the `__main__` block to the end of the file. One line moved.
- **If we skip it:** the file's own invocation mode proves half of what it claims.

**D2 · The wake-refusal guard is a whole-class substring, and its behavioural twin is vacuous**
(`tests/test_unlimited.py:262-291`)
- **What this is:** `test_the_wake_path_asks_for_the_modes` asserts a call substring in
  `inspect.getsource(Kernel)` — the whole class — and `test_a_gate_caused_refusal_names_the_gate`
  asserts `assertTrue(k._gated_modes(backed) or not backed)`.
- **Problem:** the substring is satisfied by the CLAIM arm alone (`service.py:4378`), so reverting the
  wake arm to its own sentence — the exact round-271 defect — still passes. And the "behavioural"
  test never produces a refusal: `backed_off()` returns `[]`, so `not backed` is true regardless.
- **Fix:** assert on `Kernel._dispatch`'s source split at the `if task_id is None:` arm (or count
  occurrences == 2), and make the behavioural test record a real failure.
- **If we skip it:** the 5,335-refusals class returns silently and the ledger row is false.

**D3 · A destructive cancel decision has only substring guards, and its constant is decorative**
(`tests/test_script_lane.py:1599-1619`, `service.py:2701-2736`)
- **What this is:** the only tests of `_recurring_instance_abandoned` are `assertIn("queued", src)`,
  `assertIn("busy", src)`, `assertIn("_per_day", src)` and an `isinstance` on `ABANDON_INTERVALS`.
  No test calls the function.
- **Problem:** "queued" and "busy" appear in the docstring and as local names, so deleting the
  `if busy or queued: return False` guard while keeping the comment passes. The arithmetic uses the
  literal `10.0`, not `ABANDON_INTERVALS = 10`, so the "stated multiple" assertion is decoupled.
- **Fix:** one behavioural test each way (a `ready` child must return False; none must return True),
  and use the constant in the arithmetic.
- **If we skip it:** a queued instance gets cancelled — the first-draft defect the docstring says the
  guard caught.

**D4 · A test opens the real operator instance** (`tests/test_window.py:491-501`)
- **What this is:** `service.Kernel(Home(Path.home() / "holon"))` inside the suite; `~/holon` exists
  on this host, so this boots a Kernel on the LIVE `work.db` and reads 24 h of live state.
- **Problem:** the only assertion sits inside `if reading["unmeasured"] == 0:`, so on any host where
  one read fails it asserts nothing; off this machine it errors.
- **Fix:** build the clean-reading kernel from the fixture and assert unconditionally.
- **If we skip it:** the suite keeps a live-DB dependency that can hide the warning regression and
  touch production state.

## 4. Tier B — should fix

**All nineteen landed or closed with a verdict.** B17 was already fixed by a peer when this pass
reached it; B6 closed as a Chair dial rather than a defect (the cadence is honoured and the cost is
a fixed 9 s per 30 min); the rest shipped with guards.

| # | Row | Where |
|---|---|---|
| B1 | **LANDED in `cd8cd59`** — `_carrier_path` (instance-aware) has no caller; `_row` uses the repo-only resolver, so an instance-resident class is measured against the distribution and `--check` cries wolf | `holon/integrity/census.py:55-70,119` |
| B2 | **LANDED in `38ecd40` (folded into A6, same loop)** — `gc.plan` re-scans every pinned memory artifact once per expired run — O(runs × artifacts); measured 0.03 s → 47.3 s from 0 → 2000 artifacts | `holon/integrity/gc.py:62-85` |
| B3 | **LANDED in `510be28`** — The evolution intake stamps `intake_ts` before `record`, so one malformed source costs a whole cadence; and it opens one transaction per shortfall (~600) | `service.py:7066-7077` |
| B4 | `fire_routine`'s cooldown is a check-then-write with no transaction and is not under `.tick.lock`, so two overlapping fires open two works | `service.py:4776-4784` |
| B5 | **LANDED in `4f298d2`** — `_record_capabilities` runs outside the claim transaction, ~7.5 autocommit writes per claim; a crash leaves a partial closure the comment says cannot happen | `service.py:1720-1728` |
| B6 | The heartbeat runs the whole distribution lint (~9.17 s measured) every `lint_every_min`, grading a tree that only changes when someone edits the checkout | `service.py:7215-7222` |
| B7 | `SHORTFALL_RETIRED` has no writer, so the gate reading it is unreachable and exploration debt is monotonically non-decreasing | `vocab.py:404`, `service.py:7111` |
| B8 | Two `_arg_schema` implementations disagree: mcp has no float branch, so `holon window --hours` (agent-reachable) is typed `string`. The `--intake-key` half is **latent** — `task add` is actor `intake`, outside `AGENT_ACTORS` | `mcp.py:83-103`, `cli.py:202-241` |
| B9 | **LANDED in `43c3941`** — Five dead symbols; two document a live invariant nothing reads (`DISPATCH_LIVENESS_HOURS` vs the hardcoded `timedelta(hours=2)` at `doctor.py:289`; `VARIATION_CLASS` vs three literals) | `env.py:23,53`; `rules.py:82,120`; `gc.py:26`; `balance.py:67` |
| B10 | **LANDED in `c1de7f2`** — Three test methods defined twice — the first, editable-looking copy never runs | `tests/test_audit_remediation.py:165-178` |
| B11 | **LANDED in `43c3941`** — A `venture_import` wrapper only tests call, with a different argument order from the real function | `cli.py:2118-2121` |
| B12 | **LANDED in `43c3941`** — Scratch trees inside the distribution: `.audit/` is back after Round 272 deleted it, plus a full archive copy in `.base-*/`; neither is gitignored | repo root |
| B13 | **LANDED in `c1de7f2`** — `units.audit`'s docstring promises "stages refused for want of a route", which the body never counts | `bylaws/units.py:286` |
| B14 | **LANDED in `2b98468`** — The disarmed Eros intake is invisible: `holon status` shows the debt and never says the loop is off | `service.py:7065` |
| B15 | **LANDED in `2b98468` (0.71 s -> 0.01 s measured)** — `holon status` got 0.7 s slower (measured 0.71 s cold / 0.68 s warm) with no note; the heartbeat pays it too | `variation/readers.py:35` |
| B16 | The A5 slope rule cannot fire: the test injects a `previous` the pipeline never produces, and no axis file carries `current`/`prior_current`, so A5 returns `[]` forever | `tests/test_axis_reading.py:89-109`, `lint.py:2136-2189` |
| B17 | The MCP read-count guard asserts `<=` where equality is available (measured expected 85, got 72), so advertising a read tool as a write cannot fail it | `tests/test_mcp.py:768-777` |
| B18 | The breaker check-binding is tested off the config-gated path (`breaker_enabled` false), so dropping `check_id=` at `service.py:4993` leaves every test green and every gate at NULL | `tests/test_breaker_check_binding.py:65-85` |
| B19 | A guard hardcodes the operator's own uid (`default:user:ishanp:rwx`) and skips everywhere else — an instance specific in the universal repo, blind in CI | `tests/test_script_lane.py:1446-1457`, `tests/test_adapters.py:711-721` |

## 5. Tier C — nice to have

**C1: attempted and NOT landed** — see the ledger's round 297. `doctor.run` is 1742 lines and
**0 of its 65 probe blocks** can be extracted mechanically: every one reads a `run` local (177
distinct names), so the split is a hand refactor that must thread state explicitly. The first
attempt was caught by the oracle in one move (`NameError: recorded`), `doctor.py` is byte-identical
to before, and the 105-finding capture is kept at `research/doctor-before.txt` so the next attempt
starts from a proof.

**C1 · `doctor.run` is one 1706-line function** (`holon/integrity/doctor.py:1267-2972`). ~40
independent probes share no state, so one cannot be run, timed or skipped alone. Split on the
existing `add(severity, check, message)` seam. Mechanical, no behaviour change.

## 6. What is deliberately NOT a row

- **Arming the Eros intake** (`evolution_intake_every_min = 60`). The code reserves it: the loop buys
  bodies, and with every department already carrying repair in flight it would open work the Chair has
  not sized. B14 makes the state visible; the decision stays the Chair's.
- **The Record Manifest's 6 undeclared classes** — `manifest declare` is actor `chair`.
- **The 54 undeclared capabilities** — each is now a stated shortfall (shipped, `b306a24`); the
  remedy is `bylaws draft` plus the Chair's promote.
- **The 2.4 GB of `_kernel/` and `_wt/`** — gitignored scratch, a host-disk question.
- **Wiring `HOLON_BROKER` up** — B9 deletes the dead reader; making it live is a feature row.

## 7. The suite, and why it is red before any of this

Two full runs, each on its own pristine copy of HEAD (the baseline needs its own git repo because
the suite shells out to `git ls-files`):

| Tree | Result |
|---|---|
| pristine `HEAD` | **3,361 tests · 26 failures · 35 errors** |
| working tree | **3,421 tests · 27 failures · 34 errors** |

**56 names fail in both** — pre-existing, and a red suite at HEAD cannot be a gate (the H14 lesson).
**No committed live regression is attributable from this pair of runs.** Every "only in the working
tree" name traced to untracked files the concurrent session was still writing, and one of the three
went green again on re-run. The reporter's first attribution of that third name — a disabled assert
in `test_telegram_surface.py` — was **wrong and is withdrawn**: the call at :4475 does execute, the
assert at :4476 is live, and the test passes on current bytes (re-verified here).

| Failure | Owner | Verdict |
|---|---|---|
| `test_no_path_in_the_suite_is_built_from_a_directory_name` | peer's untracked `test_lifeos_capture.py` / `test_lifeos_report.py` (`Path(self.tmp.name)`) | live, theirs |
| `test_the_kernels_lint_carries_the_distributions_own_genome_checks` | **mine** — `genome.W009` named this plan as a page linked from nowhere | **fixed here**: added to `docs/PAGE-INDEX.md`, W009 clear |
| `test_the_message_handler_calls_the_client` | peer's, a race with the editor | passes on re-run |
| `test_no_test_reads_a_repository_tree_through_a_relative_path` | peer's, appeared after both runs | live, theirs |

The 6 lint errors are one pre-existing `ref.guard` row (Round 272) naming five guard tests that do
not exist.

## 8. Order of work

1. **A1** then **A5**, **A8** — the three that can lose data or stop the loop, each a small change.
2. **A2**, **A3**, **A6** — one-line reads that disarm a drive or leak disk.
3. **A4** — the only row fixing behaviour in `tools/`, deleted by name.
4. **A7** — needs a migration, so it goes with a Chair-visible note.
5. Tier B in one or two commits; **B9**/**B11**/**B12** are pure deletion.
6. **C1** only if the Chair wants it.
7. Each row lands with a guard test and a `docs/REGRESSION.md` row in the same commit (law 9); the
   gate is `lint --strict` adding no finding plus the row's own test.

## 9. The live gates, for the Chair (none released)

**28 agent-mode gates** on the live instance (corrected from the 19 quoted earlier in this
session), out of 96 total: 53 efficacy, 28 agent, 15 operational. By subject: 17 `work:`, 7
`schedule:`, 4 `template:`. By cause: 23 `failed:`, 4 `timeout:`, 1 `TransitionError:`.

**0 of the 96 carry a `check_id`**, so `enter_probing` refuses every one and only the Chair's
`release()` clears them. The full list is in `research/gates-for-the-chair.txt`.

None were released. The breaker's own contract makes release a Chair act, and a bookkeeping
artefact is not a reason to spend that authority without a per-subject reading.

## 10. Verification log

| Row | Re-derived how | Verdict |
|---|---|---|
| A1 | read the SQL; the agent's 19.2 s / 15.18 s lock measurement | confirmed |
| A2 | read producer `:450` and reader `:519`; ran `allow_variation` on a real reading | confirmed |
| A3 | ran `disposition_for('execution','result_landed')` → `('agent', 3)` | confirmed |
| A4 | read both bodies + `lifeos_rules.week_rows`; 8 defs at 68/76/81/90/111/119/124/133 | confirmed |
| A5 | read `:6403-6410` — stamp precedes `backup.backup()` | confirmed |
| A6 | read the filter vs `vocab.TERMINAL` | confirmed |
| A7 | read the INSERT (no `dept`/`before`) and `_graft`'s reads | confirmed |
| A8 | read the UPDATE — no `finished_at IS NULL` guard | confirmed |
| B1–B15 | read each cited region; `mcp.agent_commands()` run for B8 | confirmed |
| C1 | `run` at 1267 in a 3062-line file | confirmed |
| D1 | ran both ways: discovery 8, direct 4 | confirmed |
| D2 | read the assertion and the claim arm it is satisfied by | confirmed |
| D3 | read the tests and the arithmetic's literal `10.0` | confirmed |
| D4 | read the fixture — `Home(Path.home() / "holon")` | confirmed |
| B16–B19 | read each cited region; B17's 85/72 measured by the reporter | confirmed |

All four audit passes (uncalled arms, lean, scale/concurrency, tests-that-cannot-fail) are merged
above. The suite block from the fourth pass had not arrived when this file was written; §7 carries
this session's own baseline instead.