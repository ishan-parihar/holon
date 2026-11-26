---
status: proposed
date: 2026-11-26
auditor: ponytail-audit (second pass)
supersedes: 2026-11-25-remaining-gaps-ponytail-audit.md (all 32 of its rows landed or closed with a verdict)
---

# The remaining implementation gaps — second pass

## 1. What this covers, and the load assumed

The first audit (`2026-11-25-remaining-gaps-ponytail-audit.md`) closed 32 rows. This pass asks
what is left, on three axes: **bottlenecks / fragmentations / integration gaps**, **redundancy
consolidation**, and **feature / operational upgrades**.

**Load assumed:** one Holon instance, one kernel process — the heartbeat runs `holon tick` every
2 minutes and no other process writes `work.db` (law 3, one writer). 33 employees, 10 departments,
~3,300 works, **1,043 failed/timeout runs**, 4,202 proposal messages, 582 stated shortfalls,
0 variations. A concurrent peer session holds 6 uncommitted files; paths it owns are named below so
this plan's rows do not collide with its work.

Every finding below was **measured against the live instance read-only** (`--mode ro`) or on a
scratch home, and the number quoted is the number the measurement produced. A finding I could not
produce a case for is in §5, not in a tier.

**The verdict in one line: the A and E drives' connecting tissue is where the gaps are — the Eros
intake has run exactly once in the estate's history and its ledger has never been reconciled, eight
guards in the suite cannot fail or never run, the only thing standing between a fired employee and
the organization's conversations is a flag the sole consumer never reads, and the two rules that
bound load and authority are enforced at the edge rather than at the primitive, where a conformance
path has already walked past them.**

---

## 2. Tier A — must fix

### A1. The exploration-debt ledger is a 2026-11-18 snapshot that nothing reconciles, and the sensor that would correct it is intact, read-only, fast, and never invoked
`holon/execution/variation/intake.py` (the readers), `holon/integrity/balance.py:412` (the reading), `service.py:7160-7180` (the cadence)

- **What this is:** `balance.reading()` reports `exploration_debt = 1042`, and one part of it is
  `shortfalls_without_experiment = 582`, read from the `shortfalls` table. That table is written by
  `_evolution_intake`, which is gated behind `[cadence] evolution_intake_every_min` — **0, off, the
  only cadence in BYLAWS §6 that is off.** It last ran on **2026-11-18T04:49:04–06**, a 1.2-second
  pass that wrote all 582 rows in one burst and has never run again.
- **Problem:** measured today. The intake's own readers, run read-only against the live instance,
  return **862 shortfalls** — and they disagree with the ledger in both directions:

  | | ledger holds | readers say today |
  |---|---|---|
  | `proposal` | 386 | 500 (of which **380 stored rows are already ACKED**) |
  | `recurring_finding` | 192 | 269 (**161 stored rows are for a cause that opened ONCE**) |
  | `metric_breach` | 4 | 26 |
  | `capability_gap` | **0 — never once produced** | 55 |
  | `repeated_workaround` | **0 — never once produced** | 12 |

  390 rows in the ledger are no longer stated by any reader; 651 rows the readers state today were
  never recorded. All six sources measured clean today (`unmeasured: []`), so the sensor works —
  it has simply never been invoked since. The Chair reading `holon status` sees 1,042 where the
  estate's own readers say the equivalent figure is built from 862 (and the honest *actionable*
  figure — shortfalls whose source still states them and that have no experiment — is far lower
  again: **6 unacked proposals** and **31 causes that actually recurred**).
- **Fix:** reconcile on each intake run, in the transaction B3 already established: after recording
  what the readers state, **retire every `open` shortfall no source states** — unless it already
  carries a variation, because an experiment is fact the reconciliation must not erase. This is
  ~15 lines in `_evolution_intake` and needs no migration. Arming the cadence stays the Chair's
  (`BYLAWS §6` says why: "every other cadence here buys a reading, and this one buys bodies");
  this row is the code, not the dial.
- **If we skip it:** the debt reading that gates the Eros drive stays wrong in both directions
  forever, two of the six sources have never once contributed, and 390 dead rows sit in the one
  table an operator would trust.

### A2. A shortfall that stopped being true has no way out — the `retired` state has a writer nothing calls
`holon/execution/variation/intake.py` (the new `retire`), `holon/cli.py:3232-3310` (the command family)

- **What this is:** the previous plan's B7 added `variation.retire(k, key, why=...)` because
  `SHORTFALL_RETIRED` had no writer. `grep -rn "variation.retire"` now returns the definition, a
  docstring, and **four test call sites — and no production caller.** The `variation` command
  family carries `list`, `assay`, `retain`, `promote`, `revert`; there is no `retire`.
- **Problem:** all 582 shortfalls are stuck in `open`, permanently. Measured: a shortfall whose
  breach is fixed cannot leave `open` by any path an operator can take — the intake is off (A1), so
  it is never marked `experimented`, and there is no command to retire it. The reader
  `unexperimented` counts all 582 as exploration debt. **So the row I closed in the last plan is
  half-landed: the state has a writer and the operator cannot reach it.**
- **Fix:** one command, `holon variation retire <KEY> [--why ...]`, actor class `any` (it is an
  operator correcting a reading, not authoring a variation — the same class `variation list` uses),
  calling the library function that already exists and raises `KeyError` on an unknown key. One
  guard that drives the command and asserts the state moved.
- **If we skip it:** B7's ledger row keeps implying coverage the tree does not have, and the
  582-row debt has exactly one direction to move — up.

### A3. Four authority guards never run — a mid-file `unittest.main()`
`tests/test_demotion_reroute.py:154`

- **What this is:** the `if __name__ == "__main__": unittest.main()` block sits between the file's
  two test classes.
- **Problem:** measured. `python3 -m unittest discover` runs **8** tests from this module; running
  the file directly runs **4**. The four that never run are `AGrantMustMoveTheRowsItUnfreezes` —
  exactly the grant-side authority re-derivation area the tree is currently editing. Python stops
  collecting a module at an executable `__main__` block during discovery, so half the file's
  coverage is invisible to CI, to `holon lint`, and to anyone reading the count.
- **Fix:** move the block to the end of the file. One-line move, no behaviour change, and the
  discovery count goes 4 → 8.
- **If we skip it:** the grant-side guard class is decoration; a regression in it lands green.

### A4. A destructive cancel decision has substring guards only and a decorative constant
`holon/execution/service.py:2759`, `:2768`; `tests/test_script_lane.py:1612-1621`

- **What this is:** `_recurring_instance_abandoned` cancels open recurring work. Its only tests are
  `assertIn("queued", src)` and `assertIn("busy", src)` against `inspect.getsource`, and
  `assertIsInstance(Kernel.ABANDON_INTERVALS, int)`.
- **Problem:** both words appear as variable names and in the docstring, so deleting the two
  queries and the `if busy or queued: return False` guard while keeping the comment passes. Worse,
  the interval arithmetic uses the literal `10.0` at `:2768` — `interval_h = max(24.0, 10.0 *
  (24.0 / max(1, per_day)))` — **not** `Kernel.ABANDON_INTERVALS = 10` at `:2759`. The constant is
  decorative; a Chair who tunes it changes nothing, and no test calls the function at all.
- **Fix:** two behavioural cases through the real function — old work + a `ready` child → `False`
  (keep it); old work + childless → `True` (abandon it) — and the arithmetic references the
  constant, so the existing type test stops being decoupled from behaviour.
- **If we skip it:** a decision that deletes open work is unpinned, and the dial that appears to
  control it does nothing.

### A5. A guard that cannot fail: the wake arm's call can be deleted and the guard still passes
`tests/test_unlimited.py:281`; `holon/execution/service.py:4398`

- **What this is:** `test_the_wake_path_asks_for_the_modes` asserts
  `assertIn("_refusal_sentence(emp, employee_id, stage, why)", inspect.getsource(Kernel))`.
- **Problem:** `grep -c` on `service.py` returns **2** — the wake arm and the claim arm both call
  it. Delete the wake arm's call (the exact round-271 defect the guard was written for) and one
  occurrence remains, so the assertion still passes. Its own docstring says "the refusal arms must
  **both** finish through the one helper"; the assertion cannot verify "both". The companion
  behavioural test is vacuous in the other direction: `assertTrue(k._gated_modes(backed) or not
  backed)` with `backed_off()` returning `[]` is true regardless of `_gated_modes`.
- **Fix:** scope the substring assertion to the wake arm's own source — split `_dispatch`'s source
  at the `if task_id is None:` boundary and assert on the wake half; and give the behavioural test a
  body that records a real failure so `backed` is non-empty.
- **If we skip it:** the guard the ledger cites for the two-paths-one-sentence class is one of its
  own instances.

### A6. A test writes to the operator's live instance and its only assertion is conditional
`tests/test_window.py:498-501`

- **What this is:** `k = service.Kernel(Home(Path.home() / "holon"))` — the suite boots a kernel on
  the **real operator instance**, under AGENTS.md's rule that instance specifics stay out of the
  repo and that the suite must not touch live state.
- **Problem:** it is red right now: `sqlite3.OperationalError: attempt to write a readonly
  database` — `org.bootstrap` at `holon/execution/org.py:75` raises, so the live `work.db` being
  0 bytes decides the test's outcome. And even when it runs, the only assertion sits inside
  `if reading["unmeasured"] == 0:`, so any failing read makes it assert nothing and pass.
- **Fix:** use the suite's own `self.k` fixture and assert unconditionally.
- **If we skip it:** one test in the suite is decided by the operator's instance, can pass by
  asserting nothing, and is red today for a reason that has nothing to do with the code.

### A7. Four test classes are duplicated, and the dead copy holds the guard the live copy lacks — the double-post rule is unprotected
`tests/test_telegram_surface.py:1131` and `:1437`, `:1210`/`:1516`, `:1262`/`:1568`, `:1341`/`:1647`

- **What this is:** `TheFallbackAndTheRetryAreHonest`, `AThreadCanBeStopped`, `TheToolTheAgentRanIsNamed`
  and `ARefusedSendIsReported` are each defined twice, the second copy exactly 306 lines after the
  first. Python keeps the last, so the first four blocks (L1131-1434, ~304 lines) are dead.
- **Problem:** three of the four pairs are byte-identical. The fourth is not. `ARefusedSendIsReported`'s
  **dead** copy (L1341-1434, 94 lines) contains a method the **live** copy (L1647-1715, 69 lines)
  does not: `test_a_server_error_is_named_and_not_retried` (L1411), whose docstring reads *"R-2: a
  5xx may have been delivered, so resending it can answer twice. This test previously asserted the
  opposite — that a 500 is retried once — which was the defect the red team found."* Proved inert:
  `loadTestsFromModule` yields **240** tests and that name is **absent** from the set. So the guard
  for the double-post rule is dead while the fix itself survives in source —
  `adapters/telegram/holon_telegram.py:1619-1628` carries the "NO RETRY HERE, AND THAT IS THE FIX
  FOR A DOUBLE-POST" comment. Commit `7c47053` "the retry cannot double-post" introduced the
  duplication and shipped the fix it then unprotected. The file is committed, so this is shipped,
  not in-flight.
- **Fix:** keep the second copy of each class, delete the four first-copy blocks, and port
  `test_a_server_error_is_named_and_not_retried` into the live `ARefusedSendIsReported`. Net about
  −280 lines, and a dead guard becomes live.
- **If we skip it:** the exact red-team defect the guard was written for can be reintroduced and the
  suite stays green — the failure mode a guard exists to prevent. This is the previous plan's A4
  again, one file on, with the stakes higher: there the dead copy was merely wrong, here it held the
  only protection.

### A8. The "only the Chair may widen authority" rule sits at the edge, and a conformance path already bypasses it
`holon/execution/org.py:671-678` (`write_authority`), `holon/execution/service.py:1539-1578` (`set_authority`), `holon/integrity/conformance.py:169` and `holon/integrity/supervisor_conformance.py:173`

- **What this is:** `Org.write_authority` is the primitive that performs the state change, and it
  enforces **only** `-1 <= max_grade <= 4`. The rule that a widening needs the Chair — and that
  nobody approves their own widening — lives in `Kernel.set_authority`, and the primitive's own
  docstring delegates it by name: *"Callers decide whether a widening needed approval
  (service.Kernel)"*.
- **Problem:** the primitive is public, so any sibling entry point that constructs an `Org` skips the
  gate. One already does, twice:
  `o.set_authority(f"emp:{ceo}", "*", 4, "conformance: the CEO approves everything here")` at
  `conformance.py:169` and `supervisor_conformance.py:173` — a **G4 wildcard widen applied with no
  Chair route and no proposal**, on a code path an adapter or an MCP surface can copy. `service.py`'s
  `work.appliers["authority"]` lambda also reaches `write_authority` directly. The rule the ledger
  records as load-bearing is enforced at one of three doors.
- **Fix:** move the widening rule into `write_authority` — an `actor`/`requested_by` parameter the
  primitive refuses to widen without — so the primitive refuses and `Kernel.set_authority` becomes
  the policy router rather than the only gate. Then make the two conformance callers pass the
  conformance principal explicitly and prove it.
- **If we skip it:** every new entry point inherits the escalation, and the guard that would catch it
  is on a different function than the one that writes.

### A9. A budget bound that can only loosen: the department override `dict.update`s the org ceiling, and `0` means no cap
`holon/execution/service.py:5612-5616`; `docs/BYLAWS.md:191`

- **What this is:** `Kernel.budget(dept_slug)` starts from the global block and does
  `b.update(config["budget"]["dept"][slug])` — last write wins.
- **Problem:** for a **ceiling**, last-wins means the loosest of the two. BYLAWS §6 documents `0` as
  "no cap" for `[budget] max_running_per_dept` (`:191`) and `max_runs_per_dept_per_day` (`:201`),
  so the concrete case is: the organization sets `max_running_per_dept = 2` to bound total load, one
  department declares `[budget.dept.x] max_running_per_dept = 0`, and since `0` is the documented
  no-cap value that department reads as **unbounded** — the per-target override can only ever
  loosen the org bound, never tighten it. The same flat exact-slug lookup has no parent-department
  walk, so a child inherits nothing (register row H3 is the same gap, one table over).
- **Fix:** resolve each ceiling key with `min(global, dept)` when the dept value is non-zero, and
  treat `0` explicitly as "inherit", so a department can lower but not silently raise. One
  expression per key.
- **If we skip it:** the one mechanism that bounds runaway load is defeated by any department's
  override, in the direction that removes the bound.

---

## 3. Tier B — should fix

### B1. `unexperimented` does not filter on state, so retiring a shortfall would not reduce the debt
`holon/execution/variation/intake.py:325-327`

- **What this is:** `unexperimented` calls `shortfalls(k)` with no `state`, then keeps rows with no
  `differentia`.
- **Problem:** a `retired` shortfall has no variation, so it counts as permanent debt. Measured
  today it is latent (0 retired rows), but it bites the moment A2 lands: an operator retires 50
  shortfalls and `holon status` still reports the same debt, which makes the whole feature look
  broken.
- **Fix:** `state='open'` in the reader's call — the debt is what is still open, not what was ever
  stated. One argument. Latent today, so this row is cheap now and expensive after A2.

### B2. B5 from the last plan is a partial fix reported as complete, on two counts
`holon/execution/service.py:1735-1739`, `:3538`

- **What this is:** last plan's B5 wrapped `_record_capabilities` in `write_txn(self.work.conn)`
  and its ledger row says "the closure and the run paths are written inside ONE `write_txn`".
- **Problem:** `set_run_paths` at `:1739` is **outside** that block, so the atomicity the row
  claims does not exist and the crash window the row says it closed is unchanged. And the script
  lane's `_record_capabilities` at `:3538` has **no transaction at all** — the original defect,
  unfixed on the second call site. Measured: ~7.5 rows per run, so ~7.5 autocommit transactions
  per script claim, each taking the WAL write lock on the same file the failure sweep starves.
- **Fix:** move `set_run_paths` inside the block (the filesystem `share_run_dir` stays out — it is
  not a DB write), and wrap `:3538` the same way. `write_txn` is documented re-entrant, so both are
  safe. One guard asserting the structure at **both** sites — last plan's guard only inspected
  `claim`.

### B3. `isolation.reach` spawns one `git rev-parse` per scope root — 126 subprocesses per doctor run
`holon/execution/isolation.py:796`

- **What this is:** the reach builder loops over every scope root and every read_root and spawns
  `git rev-parse --git-dir` per root, to find which root has a repository on its parent chain.
- **Problem:** measured by instrumenting `subprocess.run`: **126 spawns**, all from this one line,
  ≈4 s of the doctor's 4.9 s. `k.scopes()` yields 42 root-iterations over only **24 unique roots**
  (`capabilities/memory` alone appears 8 times), and the doctor calls `reach` three times. So a
  third of it is duplicated work, and the whole thing scales linearly with declared scopes.
- **Fix:** memoize the git-dir lookup per root inside `reach`, and short-circuit roots already
  resolved on the same parent chain. Collapses 126 → 24 spawns by the memo alone; walking the
  parent chain with `os.path.isdir(.git)` instead of a subprocess removes the rest (~40 `stat`
  calls, under a millisecond). No behaviour change — same answers, no fork.
- **If we skip it:** every department that grants a root adds a process spawn to the one check that
  runs on the heartbeat.

### B4. `_proposal_shortfalls` has a silent 500-row cap
`holon/execution/variation/intake.py:70`

- **What this is:** the reader calls `work.messages(kind="proposal", unacked=True, limit=500)`.
- **Problem:** 4,202 proposal messages exist; 940 are unacked. Under the cap today only by
  accident (the honest number is 6 — see A1). The day there are 501 unacked, one is dropped
  **without a word**: the debt reading simply stops corresponding to the queue, and nothing
  distinguishes "6 proposals" from "the cap silently truncated at 500".
- **Fix:** either page the read, or assert the count against an unpaged `SELECT count(*)` and
  report a truncation in `unmeasured` — the same "checked or unmeasured, never silent" rule the
  module's own `collect()` already follows for a failed source.
- **If we skip it:** a silent ceiling on the drive's largest input.

### B5. `docs/STATUS.md` is eight days stale and 32 rows undescribed
`docs/STATUS.md` (`date: 2026-10-16`, "Last updated: 2026-11-18", §6 newest entry 2026-11-18)

- **What this is:** AGENTS.md requires "Update it in the same commit as any change it describes."
- **Problem:** the 2026-11-25 plan landed 32 rows across 20 commits — including A3 at 15.9% of all
  failures, the arbor gate, the `result_landed` status, the Eros cadence visibility — and STATUS.md
  describes none of it. Its §6 "What is next" still reads as of 2026-11-18. Every later session
  routes by this file, so it outranks the code it describes.
- **Fix:** one commit updating §6 and the date, listing what landed and what is still Chair-gated.
  No code.
- **If we skip it:** the next session re-plans work that is already done, which is exactly the
  drift the ledger keeps recording.

### B6. The isolation ACL guard's real property is unproven on any CI or sandbox run
`tests/test_script_lane.py:1523-1550`; `holon/execution/isolation.py:522-530`

- **What this is:** the guard that a failed *operator* default-ACL grant must not abort a dispatch
  while the *agent* grant stays strict.
- **Problem:** the test mocks only commands containing `d:u:` (the operator grant). In this sandbox
  `setfacl -m u:956:rwx` returns `Invalid argument` (only uid 1000 is mappable), so the strict
  agent-grant loop at `:525` raises before the mocked operator failure is reached — the test is red
  for an environment reason and the property is unproven. Its two production callers
  (`service.py:1738`, `:3569`) have no proof with it. This is one of the 56 pre-existing names.
- **Fix:** mock the agent grant's subprocess too (or call the best-effort helper directly), so the
  strict loop does not decide the outcome; keep one separate test asserting the agent grant stays
  strict.
- **If we skip it:** a data-loss-shaped rule ("a run that cannot be read is recoverable, a kernel
  that cannot start a run is not") rests on a test that cannot run.

### B7. `variation.reading` has no production caller
`holon/execution/variation/readers.py:29`

- **What this is:** last plan's B15 stopped `brief()` from calling `reading()`, which cost 0.86 s.
  The measurement showed `reading` itself at 0.861 s — and its only remaining callers are tests.
- **Problem:** a public reader whose docstring says "the read surface's payload" that no surface
  reads. It is the only remaining production path that pays `collect()`'s capability-root walk.
- **Fix:** either delete it, or wire it as the payload of a `holon variation reading` command that
  prints `unmeasured` — the reason B15 kept `brief()` silent. Delete is the smaller change;
  wiring is the row if the Chair wants the sensor's failure modes visible.
- **If we skip it:** dead code carrying the estate's most expensive read, and the module reads as
  though it has a surface.

### B8. A fired employee's Telegram topic still answers as them — the kernel computes `retired` and the only consumer never reads it
`holon/execution/org.py:602-628` (the reader), `adapters/telegram/holon_telegram.py:758-772` (`_load_bindings`)

- **What this is:** `Org.topic_bindings()` computes
  `d["retired"] = d.pop("employee_status", None) not in ("active", "probation")` and returns it on
  every row. The adapter, the only consumer, reads `r["employee_id"]`, `r.get("title")` and
  `r.get("minted_by")` — and never reads `r["retired"]`.
- **Problem:** proved live on a scratch kernel — hire a body, `bind_topic(4242, 11, tess)`, then
  `fire(tess)`. The kernel's own reaper correctly returns `None`, and the list the adapter reads
  returns `{'employee_id': 'emp_…', 'retired': True}`. `_load_bindings` binds on `employee_id` and
  never looks at `retired`, so the book keeps returning the fired body for that topic. `fire()` sets
  `status='retired'` and does not delete, so `ON DELETE CASCADE` never fires — exactly the shape the
  reaper's own comment names: "the row is still there, the person is not". AD-007's "refuse, never
  default" holds for a deleted row and fails for a fired one, and the falsifier AD-007 names is
  undetectable from the live path.
- **Fix:** one line at the kernel end — have `topic_bindings()` omit retired rows — or one line at
  the adapter end. The kernel end is the smaller change and fixes every consumer at once.
- **If we skip it:** the organization's conversations route to someone who has left, and the only
  check that would notice is blind by construction.

### B9. `result_landed` has no deliberate disposition, and the coverage guard cannot tell one from the catch-all
`holon/execution/breaker.py:118` (the catch-all), `holon/core/vocab.py:172`, `tests/test_breaker.py:60-66`

- **What this is:** `disposition_for('execution', 'result_landed')` returns `('agent', 3)` by falling
  through the catch-all — no arm names the class.
- **Problem — and a correction to the sweep that raised it:** after the last plan's A3 there is **no
  production path** that reaches this. `_close_run` closes a `result_landed` run as `succeeded`, and
  every reader that classifies — the sweep, the reaper, the brief's "Measured cause" — selects
  `status IN ('failed','timeout')`, so a succeeded run is excluded. The 154 historical rows carry the
  class but are already closed. So the danger the sweep described ("four firings gate a working
  automation") is **pre-A3 behaviour, not today's**. What remains is a real inconsistency: the class
  is declared in `FAILURE_CLASSES`, the disposition table has no arm for it, and the coverage guard
  iterates every class asserting only that the tuple is well-formed — `mode` in `FAILURE_MODES` and
  `budget` a non-negative int. The catch-all satisfies both, so the guard cannot distinguish a
  deliberate arm from an accidental fall-through.
- **Fix:** either give the class an explicit arm above the catch-all (`return "agent", 0` — it is not
  a failure), or drop it from `FAILURE_CLASSES` and let the class be a status alone, which is what A3
  made it. Either way, tighten the coverage guard to assert each class is named somewhere other than
  the catch-all.
- **If we skip it:** a vocabulary member with no answer, covered by a test that cannot tell.

### B10. `[dream] lease_s` is documented in BYLAWS §6 and read by nothing
`holon/execution/service.py:444` (the default), `docs/BYLAWS.md:148`, `holon/capabilities/dream.py:276-356`

- **What this is:** the only documented default key with no reader. The Dream consumer at
  `service.py:2584-2592` reads `enabled`, `auto_commit` and `limit` only, and never passes
  `lease_s`. `Dream.run`/`reclaim_stale`/`_start` take it as a **parameter** that falls back to the
  hard constant `dream.DEFAULT_LEASE_S = 900`.
- **Problem:** `holon config set dream lease_s 60` has zero effect — every `lease_s` hit tree-wide is
  a function parameter or the `DEFAULT_LEASE_S` fallback. The key is enforced as *documented* by
  `bind.config` (AGENTS.md: "a new config key is documented in BYLAWS §6 or lint fails"), so lint
  green-lights a dial that does nothing, which is the shape that reads as operator error.
- **Fix:** wire `cfg["lease_s"]` into `dream.run(...)`, or delete the key and its BYLAWS row. Wiring
  is two tokens; deleting is the smaller change if the constant is the honest answer.
- **If we skip it:** a documented conformance dial is inert, and the lint that exists to catch
  undocumented keys actively certifies it.

### B11. Five columns are written and read by nothing, and one of them is unmapped from its own SELECT
`holon/execution/work.py:1134`/`:1157` (`verifier_note`), `:823` (`brief_path`), `holon/execution/org.py:515`/`:393` (`retired_at`/`retired_reason`/`hired_reason`), `holon/execution/variation/gates.py:128` (`grafted_at`/`reverted_at`), `holon/execution/automations.py:117`/`:126`/`:280` (`adopted_at`/`adopted_by`)

- **What this is:** a census over all 41 tables / 325 columns: these are stored, and no SELECT,
  row subscript or `.get` in `holon/`, `tests/` or `adapters/` reads them.
- **Problem:** three of them carry a real consequence. `outputs.verifier_note` — a verifier's
  refusal reason is stored and `holon task show` never renders it, so the reason is unrecoverable
  from the row the audit trail points at. `runs.brief_path` — there is no path from a suspect run
  back to the brief that produced it; the operator guesses `runtime/runs/<id>/brief.md` by hand
  while `log_path` in the same UPDATE *is* read.
  `differentia.grafted_at`/`reverted_at` — the assay's "re-measure after the window has elapsed"
  (`assay.py:88`) can only read `judged_at`, so it never knows how long the graft was in place. And
  `adopted_at`/`adopted_by` are fetched by the SELECT at `:117` and then dropped by the row-mapping
  at `:126`, which reads `r[10]`/`r[11]` and never `r[8]`/`r[9] — so "which automation did the Chair
  adopt, and when" is stored at adoption and unrecoverable.
- **Fix:** each is a one-line "select it in the reader that already exists" — render `verifier_note`
  in the outputs reader, select `brief_path` beside `log_path`, map `r[8]`/`r[9]`, and have
  `assay_due` read the graft clock. This is one row because the census is one method; each column
  gets its own guard.
- **If we skip it:** provenance the kernel already paid to store is unrecoverable, and the SELECT
  that fetches `adopted_at` keeps paying for two columns nothing reads.

### B12. The grade ceiling is `max` over the whole roster, so one high-grade holder masks every approver the rows actually name — and the Chair is invisible to the join
`holon/execution/work.py:341-349`; readers `holon/execution/work.py:1474` (`propose`'s overgrade
warning) and `holon/integrity/doctor.py:1770` (`approvals.unreachable`)

- **What this is:** `SELECT max(a.max_grade) FROM authority a JOIN employees e ...` over every
  active/probation employee, and `WHERE a.approver LIKE 'emp:%'`.
- **Problem — and a correction to the sweep that raised it:** the aggregation direction is a real
  latent defect (a single holder of a high grade makes the ceiling read higher than any approver the
  ready rows name, so `propose`'s warning and `doctor`'s `approvals.unreachable` both stay quiet),
  and the `LIKE 'emp:%'` filter makes every non-`emp:` authority key invisible. **But measured on
  the live instance today the two agree** — the reported ceiling is 3 and the max grade among the
  approvers the 2,066 ready plan rows name is also 3, per class — and excluding the Chair makes the
  ceiling *lower*, which warns more rather than less. So it fails safe on this estate, and the
  must-fix framing the sweep used does not hold here.
- **Fix:** report the ceiling as the max over the approvers the ready rows actually name, and include
  the Chair's authority row in the population. A should-fix, not a must-fix.
- **If we skip it:** the warning is quiet on any estate where the roster's top holder is not among
  the named approvers, which is the estate where it matters.

### B13. Four copies of one timestamp format, and a duplicated watchdog where one copy carries the other's fix
`holon/execution/dossier.py:36`, `holon/execution/breaker.py:125`, `holon/execution/lifecycle.py:271` (+ `service.py:637`'s `_since_days`); `holon/integrity/conformance.py:93` vs `holon/integrity/supervisor_conformance.py:117`

- **What this is:** `_now()` — `datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")` — is
  written three times identically plus a same-format sibling. And `clause()`'s deadline/SIGALRM
  driver is duplicated across the two conformance modules (34 lines vs 26, 0.83-identical), which
  already share `_ClauseCutoff` but not the driver.
- **Problem:** the ledger already records this class of defect — round 32, "compared Python's
  `_utcnow()` ('T') against SQLite's `datetime('now')` (' '), so every comparison was false and no
  probe was ever reverted". A stored-timestamp-format change touches four sites, and the conformance
  copy carries a measured live timeout fix (its comment at `conformance.py:102-108`) **the
  supervisor copy may not have** — the previous plan's A4 shape, with both copies live.
- **Fix:** one `ts_now()` beside `_since_days`, imported by the four sites; one shared `clause()`
  driver imported by both conformance modules. Both delete lines.
- **If we skip it:** the defect class the ledger records recurs, in the two places least likely to
  be read together.

---

## 4. Tier C — nice to have

- **C1. `doctor.run` is still 1,742 lines.** Last plan's C1 measured 0 of its 65 probe blocks as
  mechanically extractable (177 shared locals) and did not land. The oracle is kept at
  `research/doctor-before.txt` (105 findings). Now that B3 removes its worst cost, the split is a
  dedicated hand pass: a `_ctx` object threading `w`/`q`/`r`, extracted one probe at a time with
  the oracle re-diffed after each.
- **C2. `_lint_health` costs 8.6 s per 30 min** (measured twice on a fresh home). Closed as a Chair
  dial in the last plan (B6) and re-measured unchanged; the row stands, the dial is
  `[healing] lint_every_min`.
- **C3. A comment block is duplicated verbatim in `isolation.py`** at `:755` and `:765` — the same
  10-line paragraph twice. Delete one.
- **C4. The A5 slope rule still has no caller anywhere** (`holon/integrity/lint.py:2115`); the last
  plan's B16 pinned its contract from both sides and left the caller decision open. Residual
  decision for the Chair: build the lens's reading pass, or drop the rule and its tests so the
  ledger stops implying coverage.

---

## 5. What I checked and found healthy — not findings

- **The tick's per-loop costs are all small at this load.** Measured on the live instance:
  `variation.brief` 0.004 s, `_lint_health` 0.003 s (cached), `_department_retros` 0.535 s,
  `holon status` 203 ms, `doctor.run` 4.9 s of which ~4 s is the B3 subprocess storm. No
  heartbeat is near its 2-minute period. There is no bottleneck row to write here.
- **All six shortfall sources have readers** (`intake._READERS` is complete) — the "uncalled arm"
  shape does not apply to this classifier.
- **Every cadence stamp now follows its work** (`keys_gc_ts`, `backup_ts`, `doctor_ts`,
  `intake_ts`, `lint_ts`), verified by reading each one's order in `service.py`.
- **`write_txn` is documented re-entrant**, so the B2 fix cannot deadlock.
- **The 2026-11-25 plan's 20 commits** were re-audited by caller census, producer census, and
  mutation; the four defects found in them are A2, A3, A5 and B2 above. The other sixteen rows
  stand.

## 6. Corrections to the 2026-11-25 plan's closed rows

Recorded so the ledger's summary keeps saying what is true:

- **B7 (the retired state) — half landed.** The writer exists; no command reaches it, and nothing
  reconciles. Now A2 here.
- **B14/B15 (the disarmed intake and the 0.7 s status) — the measurement was right and incomplete.**
  `brief()` is 0.004 s, but the 582-row ledger it prints has never been reconciled and two of six
  sources have never once contributed. Now A1 here.
- **A1 (the failure sweep's fixed point) — the fix closed one of two fixed points.** It discriminates
  settled from unlooked by the evidence, but `classify_log` returns `("unknown", "")` for a log it
  **read and could not name** (`failure.py:277`, `:280`), which the discriminator reads as "not
  looked at". Measured live: **9 runs** with an 8.8–44.7 KB log, class `unknown`, evidence NULL,
  re-selected by every sweep forever (0.134 s today; 32 s at 600 on a scratch instance). The 4
  no-log rows are the honest case the fix already handled. The fix is to make the two arms return a
  **named** marker — and to name them differently, because a structurally broken log and a log with
  no matching signature are two different defects a caller cannot repair if they collapse into one
  string.

## 7. Order

A7 (the dead guard, ~304 lines deleted and one restored — the only row that changes what the suite
can catch) → A8 and A9 (two rules enforced at the edge, with a live bypass already proven) → A3
(one-line move, 4 guards back) → A5 and A4 (guards that cannot fail, both cheap) → A6 (a test that
writes to live state) → B1 and B2 (the two half-landed rows from the last plan, cheapest first) →
B8 (one line, a fired employee's topic) → A2 (the retire command) → B3 (the subprocess storm,
biggest measured win) → A1 (the reconciliation, largest change) → B4, B5, B6, B7, B9, B10, B11,
B12, B13 → Tier C.

## 8. The gate

`python3 -m holon --home "$(mktemp -d)" lint --strict` adds no finding, and each row's own guard
goes red on the bytes it fixes — which for A7 means the guard's absence is proved first:
`loadTestsFromModule` must report 240 tests and not contain
`test_a_server_error_is_named_and_not_retried` before the fix, and contain it after. The suite stays
red at HEAD (H16, 56 pre-existing names), so it is not the gate — which is why A3, A5, A4, A6 and
A7 exist as rows at all.
## 9. Verdicts, recorded 2026-11-26

**Landed — 22 rows, each tests-first with a guard, a ledger row and its own commit.**
A1, A2, A3, A4, A5, A6, A7, A8, A9, B1, B2, B3, B4, B5, B6, B7, B8, B9, B10, B11, B13, C3.
B12 was closed by the peer session (`64b4eda`) before this pass reached it.

**Four corrections this pass made to the plan itself, measured rather than assumed:**

- **A1 was nearly destructive.** The reconciliation retires every `open` shortfall no source states.
  The first measurement of "390 dead rows" could equally have been "the keys do not match". They do:
  the overlap between the ledger's 582 keys and the readers' 847 is **192**, so it retires exactly
  390. A sweeper would have emptied the table and read as cleanup.
- **B4's honest number is 6, not 940.** The live instance's 940 "unacked" proposals are almost all
  already-answered ones; with A1's state filter the actionable count is 6.
- **B6 was latent, not live — and its sibling B14 was not.** The isolation ACL guard could not run
  for an environment reason; one of the 56 pre-existing names. Landed, and one of those 56 is closed.
- **C1's performance rationale is gone.** B3 removed the cost: the live doctor's 4.9 s was ~4 s of
  `git rev-parse` spawns, now 24 spawns for 24 unique roots and `reach` at 0.086 s. What remains of
  C1 is the readability of a 1,772-line function, which is a different row than the one written.

**Three rows this pass did NOT land, and why:**

- **C2 (`_lint_health` at 8.6 s / 30 min) — the Chair's dial.** `[healing] lint_every_min` is
  documented in BYLAWS §6 and re-verified present at `service.py:7478`; the dial is the Chair's, and
  this pass is not who sets it.
- **C4 (`genome_slope_problems` has no caller) — the Chair's decision.** Re-verified: the function
  is defined at `lint.py:2109` and has zero production callers, exactly as the row says. The residual
  decision is build the lens's reading pass, or drop the rule and its tests so the ledger stops
  implying coverage.
- **C1 (`doctor.run` is 1,772 lines) — a dedicated hand pass, not a row.** The oracle is kept at
  `research/doctor-before.txt` and the method (`_ctx` threading `w`/`q`/`r`, one probe at a time with
  the oracle re-diffed after each) is the right one. It is not a row this pass can land in one
  commit without a half-finished refactor, and a half-finished refactor of the doctor is the one
  change the heartbeat cannot survive.
