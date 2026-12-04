---
status: executed
date: 2026-11-25
---

# Outline — the remaining gaps after round 6 (2026-11-25)

One real gap, no redundancy left in my area, and four items that are not mine to decide.
Written so the next session starts at item 1 instead of re-auditing.

---

## What this round checked

- **Census of every mechanism shipped this session** (`class_can_execute`,
  `_class_check_triggers`, `_reroute_ready`, `_write_reach_manifest`,
  `incident.structural`): all present and live.
- **Redundancy:** the one found was mine — `holon_cmd` in `holon-native`, removed the same day.
  The dashboard's `command.run` already runs any of the 205 manifest commands, with the
  manifest's own types and a server-side confirm gate. Verified all 19 management-core
  commands are offered by the console. **Nothing redundant remains.**
- **Authority writers:** five, all accounted for. No second writer bypassing the event log.
- **Blast radius before enabling anything:** measured on live rows, not assumed.

---

## Item 1 — a grant leaves queued approvals frozen (autonomous, do this first)

**The defect.** `approver` is a snapshot written at mint. Three paths change the authority
table; **one** re-derives the rows that snapshot froze:

| path | re-routes? |
|---|---|
| `_earned_authority` (demotion/promotion, `b5b2cdd`) | **yes** |
| `set_authority` (the Chair's direct grant) | **no** |
| `appliers["authority"]` (an approved widening proposal) | **no** |

So a grant changes what people may sign and leaves every queued approval pointing at the old
approver, **with no message and no reminder**. The operator has to know `holon hr reroute`
exists. Measured live 2026-11-24: that is how 392 of 392 rows stayed on the Chair after the
CEO reached G3.

**Why it is a defect and not a design choice.** The demotion side already re-routes
automatically. Two halves of one rule, one with a caller — the recurring shape in this file.

**Blast radius today: 0 rows.** No queued approval currently sits above its approver's ceiling,
so this is preventive. 18 authority events landed in the last 24h, so the path is live.

**Fix.** Call `_reroute_ready` from `set_authority` over the rows naming that approver, the
same call the demotion path makes. `holon hr reroute` stays for a deliberate full sweep.

**Acceptance.** A test that grants a head G3 with a G3 plan queued, and asserts the row moved
**without** anyone running `hr reroute`; a second that the full sweep still works; a third that
a claimed approval is left alone.

---

## Item 2 — release the 84 gates (needs your word, then I execute)

75 `gated`, 9 `retrying`, 2 already `probing`. The 2 prove the binding works; the 75 predate it
and carry a NULL `check_id`. `holon lifecycle release` admits one probe run and re-locks on
failure. **Blast radius: 75 probe runs**, self-correcting. Say go and I run it in one pass and
report which re-locked.

## Item 3 — the 109 G3 `improvement` approvals (your call)

Nobody holds G3 on that class — every head is at 2, the CEO's class row is 2. Those ceilings are
earned demotions. Ruling was *leave them*; the count is a workload signal. Re-open only if you
want throughput over the earned record.

## Item 4 — the Notion mirror (your UI action)

The four databases are **not shared** with the LifeOS integration (search sees 100 sources, none
Holon). Handoff with ids, commands and pass condition:
`docs/design/2026-11-25-notion-mirror-handoff.md`. Deferred by ruling; the dashboard is canonical.

## Item 5 — H11, the jcode harness seam (open, Tier 1)

`holon adapter test jcode` scores **1/5**. Needs a scope decision before anyone starts: which
five behaviours are the contract, and is jcode a supported driver or an experiment.

---

## Order and why

1. **Item 1** — autonomous, small, tests-first, closes a live asymmetry.
2. **Item 2** — one word from you, then mechanical.
3. **Items 3–5** — decisions, not work.

## Not doing

- No new write tool for `holon-native`. The dashboard is the management surface and already has
  the door.
- No change to the probe's declared-list fallback: it is reachable (a read-only invocation never
  writes the manifest), so it is a fallback and not dead code.
- Nothing that touches another session's in-flight files.
---

## Item 3 — resolved by measurement (2026-11-25): the queue is correct, not stuck

The 82 G2 `improvement` approvals at the Chair were investigated as a possible fresh defect. They
are **correct routing**, and the sweep that would have moved them correctly moved nothing.

**Why.** `resolve_approver` walks HOD → CEO → Chair and takes the first ceiling that covers the
grade. A class-specific row **shadows** the wildcard, so an employee can hold `*` G2 and still be
refused a G2 `improvement`:

| employee | class | class G | wildcard G |
|---|---|---|---|
| Ava | improvement | 1 | 3 |
| Ops Lead | improvement | 1 | 2 |
| Rook | improvement | 1 | 2 |
| Tess | improvement | 0 | 2 |
| Tess | repair | 1 | 2 |
| OPP-lead | repair | 1 | 2 |

A grade-2 `improvement` plan in a department whose head holds G1 on that class therefore goes to the
Chair, and `reroute_approvals` leaves it there. Measured: 371 ready approvals, **0 would move**.

**The consequence is the real item.** Those six rows are *earned demotions* on one class while the
wildcard stays high — so the operator reads "Tess holds G2" and the class silently refuses. That is
the same precedence trap found earlier, and it is not a bug: it is the rule. What is missing is that
nothing reports the shadowing, so the queue looks stuck when it is working.

**Fix (small, if wanted):** a `doctor` row listing class rows that shadow a higher wildcard, so the
operator sees why a queue is not moving. Not done here — it is a new check, and this round's scope
was the grant re-route.

**Verdict: no defect. The 113 G3 stay (nobody holds G3 on that class); the rest are at the Chair
because a class row says so.**

---

## Grilling round 2 (2026-11-25) — the rulings

| # | ruling | note |
|---|---|---|
| 1 | **Release the 79 `gated` gates** | one probe run each, re-locking on failure. The 2 `probing` prove the binding; the 79 predate it. |
| 2 | **Fix the conformance runner, then close H11** | H11 says 1/5, `adapters/jcode/README.md` says **5/5 since 2026-10-21**, and `holon adapter test jcode` **hangs past 400 s with no report** (exit 124). A runner that cannot finish cannot confirm either claim. |
| 3 | **Add the `doctor` row for shadowing class rows** | six employees hold a class row below their wildcard (Tess G0 on `improvement` vs `*` G2), so their queues go to the Chair and read as stuck while the rule is working. |
| 4 | Notion | **skipped** — stays deferred; the dashboard is canonical. |

**Correction carried into this round:** H11's "1/5" is stale. The register entry was written
2026-11-24 from a session note; the adapter's own README records 5/5 on 2026-10-21 with the four
clauses that closed it. Neither is verifiable until the runner reports.

## Step 1-2 done (2026-11-25): the runner reports, and H11 is answered

**The runner.** `conformance.run` read its deadline once and checked it only *between* clauses, so a
clause that never returned held the suite forever and `--timeout` could not help. Fixed two ways:

1. the remaining budget is enforced **inside** the clause with `SIGALRM`, so a cutoff is a third
   answer with its own row (`out of time: ...`) and the clauses that did run are still reported;
2. the default budget is **derived from the driver** (`suite_budget`), because a driver declaring
   `timeout_s = 3600` against a 3600 s budget had its first clause eat everything.

**H11 is a budget artifact, not a verdict.** With `--timeout 60` the real adapter answers
`1/5 passed`, exit 1, every clause named -- the same "1/5" the register recorded, produced by the
caller's patience rather than by the harness. The README's 5/5 was measured with a budget that
covered the driver. **Neither number is a property of the adapter; both are properties of the
budget.** A full-length run is ~5 h (3600 s x 5 clauses) and is the only thing that can confirm
5/5 -- it is not run here.

**Recommendation:** close H11 as *unverifiable-by-budget* and record the real rule (a conformance
score is only meaningful beside the budget it was measured with), rather than leaving a row that
sends the next session to re-measure a number that cannot be wrong or right on its own.

## Step 3-4 done (2026-11-25)

**Step 3 — the shadowing check.** `doctor` check `authority.shadowed` (`6c1f17d`, ledger 270) names
each person, class and both ceilings when a class row sits below their wildcard. A **warning**, never
an error: the precedence rule is correct and the finding is the explanation, so it must not open an
incident. Live: it names all six rows across five people.

**Step 4 — the 78 gated gates released.** All 78 (`13` at the default `execute` stage, then `65` more
at their own stages: `approve` 7, `plan` 13, `repair` 10, `research` 13, `retro` 12, `verify` 10).
Two lessons in the doing: the gate carries its own stage, so a single `lifecycle release` without
`--stage` refuses every row at another stage -- and the probe must run with `PYTHONPATH` pointing at
the checkout, or `python3 -m holon` cannot find the module and the release reads as a refusal.

Result after one tick: **72 probing, 7 re-locked with `failed: command_error`, 9 still retrying.**
The 7 are real failures and the mechanism behaved correctly -- one probe run, then re-lock. That is
the whole answer to "what do the gates cost": 78 subjects tested, 7 actually broken, 65 fine.

---

## Round 3 audit (2026-11-25, after step 4) — one gap, no redundancy

Re-ran the audit over MY OWN four commits rather than the inherited tree, per the rule that a
recurrence is evidence the class is invisible to the audit.

### Item 1 — the supervisor conformance path ignores `--timeout` (the one gap)

`holon adapter test` has two suites. `cmd_adapter_test` passes `args.timeout` only to the harness
branch (`cli.py:4777`); `run_supervisor(k, cmd, clauses)` has **no parameter for it**, and its
per-clause `supervise(..., timeout=120)` is a fixed literal. So the same flag means two different
things depending on which suite you invoked -- and a supervisor clause that overruns raises
`subprocess.TimeoutExpired`, which `clause()`'s `except Exception` records as a **contract
failure**, not a cutoff. That is the exact defect fixed for drivers in `f1f88f9`, one layer over.

The sharpest part: the supervisor suite's fifth clause is literally named `timeout`. The one suite
that exists to prove timeout handling is the one that cannot be told a timeout.

**Fix:** thread `timeout_s` through `run_supervisor` into `supervise`, and report a cutoff as
`out of time`. One parameter, no new mechanism.

### Item 2 — lean: nothing to delete

Counted, not assumed:

| mechanism | def | callers |
|---|---|---|
| `_write_reach_manifest` | 1 | 2 |
| `_class_check_triggers` | 1 | 2 |
| `class_can_execute` | 1 | 2 |
| `_reroute_ready` | 1 | 2 |

- The budget rule has **one** derivation (`suite_budget`); `DEFAULT_TIMEOUT_S` has one reader.
- The reach manifest has **one** reader (the probe). No second derivation survived.
- The probe's declared-list fallback is **reachable** (a read-only invocation never writes the
  manifest), so it is not dead code -- a previous round's deletion candidate, correctly kept.
- `_reroute_for`, my first attempt at a second reader, was deleted the same day it was written.

### Order

1. **Item 1** -- autonomous, small, tests first.
2. Nothing else executable: the 5-hour jcode run is the only thing that can close H11, and Notion
   stays skipped by your ruling.

---

## Grilling round 4 (2026-11-25) — the rulings

| # | ruling | note |
|---|---|---|
| 1 | **Fix the `command_error` classifier** | ruling given on the premise that the class was mostly probe noise (415 bare `[exit] 1` logs, 33 gated subjects). **THE PREMISE WAS FALSIFIED BY MEASUREMENT**: 413 of the 415 sit in runs whose own header exit was 1, so the class was right. What was real is narrower -- `[1-9]` matched the first digit of 143/137/139, so a signal death read as a command fault (0 today, preventive). Fixed and recorded; the falsified guard was deleted, not inverted. |
| 2 | **Start the ~5 h jcode conformance run in the background** | the only thing that can close H11. Retires a row that already misled one session. |
| 3 | **Leave the peer's 6 lint errors** | all the same shape (a ledger row naming a module as a test name); another session's in-flight work. |
| 4 | **Leave the 6 shadowing rows** | an earned demotion is deliberate, and `doctor authority.shadowed` now names them so the queue reads correctly. |
