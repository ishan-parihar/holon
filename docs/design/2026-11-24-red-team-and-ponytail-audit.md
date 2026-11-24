---
status: executed
date: 2026-11-24
description: "Red team of the 2026-11-24 execution plus a ponytail-audit. Three of my own claims did not survive: pausing Remy stranded freelance-agency's plan capacity; doctor's PER_CHECK_CAP made every quoted count 4x too small; an untracked migration was already applied to the live schema. Plus 4 must-fix and 4 audit findings."
tags: [audit, red-team, ponytail, staffing, per-check-cap, law-11, scrub, regression]
---


**Target:** the kernel checkout (this repository) and the writable instance (`$HOLON_HOME`).
One-shot report. Changes no code.

**What this repo does:** it is the Holon kernel — the org runtime that holds departments,
employees, work, memory and scheduling for one operator — plus the instance that runs the
career pipeline: profile, 11 résumé variants, and the scored job queue.

**Load assumed:** one operator, one host, one process at a time; a heartbeat tick every 2
minutes; ~30 employees across 11 departments; a ranked queue of 96 postings. Not multi-user.

---

## Part 1 — the red team: what I claimed last turn that was wrong

### R1. "Remy paused; HELD dropped 2 → 1" — my action caused a staffing regression
`emp_01M6NGN9CBYE1742HW29F4WZMK`

- **What I claimed:** pausing Remy reduced the estate's blocked count from 2 to 1.
- **Problem:** I measured the tick's HELD counter and stopped. Remy was
  freelance-agency's **only** employee with a `planner` role. Re-measured after the pause:

  | department | planner-role staff | ready `plan` stages |
  |---|---|---|
  | freelance-agency | **0** (FRE-checker: researcher/verifier; FRE-lead: head/steward) | **12 stranded** |

  So HELD fell by 1 and the department's ability to plan went to zero. The tick's
  HELD counter measures probation stalls, not staffing capacity — it fell while the real
  position got worse.
- **Fix:** the Chair ruled "pause freelance-agency fully", so the pause is right; what is
  missing is the consequence. Either give FRE-lead (or FRE-checker) a `planner` role via
  `holon hr reassign`, or cancel the 12 stranded plan stages, or re-activate Remy when the
  freelance route gets its decision.
- **If we skip it:** 12 ready plan stages nobody can claim, in a department already paused.

### R2. "40 unstaffed stages" — every count I have quoted is 4× too small
`holon/integrity/doctor.py:2777, 2805-2808`

- **What this is:** `PER_CHECK_CAP = 10`. Doctor prints at most 10 findings per check, then
  one line: "(N more of this check are not shown)".
- **Problem:** the line is easy to miss and it changes the magnitude. I read
  `graph.unstaffed 10` this session. The real count, replicated independently with a
  read-only query, is **40**. Every number I reported from `holon doctor` output is
  understated by up to 4×.
- **Fix:** none to the code — the cap is deliberate for a human-readable terminal. The fix
  is procedural: quote `holon doctor --json` and count rows, or say "10 shown of 40".
- **If we skip it:** every audit this session inherits a 4× under-count on the estate's
  largest structural defect.

### R3. 27 repair stages stranded in the Executive Office — pre-existing, not mine
`dept_01M4R96CA77Q0570KDAX5PN99F`

- **What this is:** the department that roots everything.
- **Problem:** its three active staff are Ava `[head, planner]` →
  `[approve, plan, shape]`, Uma `[researcher]` → `[research]`, Vik `[verifier]` →
  `[verify]`. **No employee performs `repair`**, yet 27 ready `repair` stages sit there.
  This pre-dates my work (it is in the estate, not the diff).
- **Fix:** `holon hr reassign` one of them to add `repair`, or shape the repair work into
  `plan`/`execute` that an existing role performs.
- **If we skip it:** 27 stages that will never drain, and doctor reports them as an ERROR
  forever.

### R4. `code.dirty` is an ERROR, and an untracked migration is already applied to production
`holon/migrations/work/0041_topic_bindings.sql`

- **What this is:** AGENTS.md is explicit — a launcher pointing at a checkout runs the
  working tree, so an uncommitted edit is live in production on the next tick, untested and
  unlinted, and a raise in it takes dispatch, retros, incidents and backup down with it.
- **Problem:** doctor reports **15 uncommitted changes + 1 untracked under `holon/`**:
  `cli.py`, `core/vocab.py`, `execution/org.py`, `integrity/doctor.py`, `mcp.py` modified,
  and `migrations/work/0041_topic_bindings.sql` **untracked**. I queried the live instance
  DB: the `topic_bindings` table **exists** — so a schema change from an untracked,
  uncommitted file has already run against production.
- **The tests do pass** (`tests/test_topics.py` + 3 telegram suites: 157 passed), so this is
  not obviously broken — it is *unverifiable as deployed*: nobody can say which commit
  produced the live schema.
- **Fix:** commit the six files. One commit; no code change.
- **If we skip it:** every future incident has two candidate causes — the committed tree and
  a dirty shadow of it — and the migration's checksum record cannot be reconstructed.

---

## Part 2 — ponytail-audit: gaps and redundancy

### 5. The `lint --strict` gate is not met by AGENTS.md's own standard
`AGENTS.md` "Verify a change"

- **What this is:** the documented pre-commit gate says *zero errors and zero warnings*.
- **Problem:** the real gate is **0 errors, 230 warnings** — and 190 of them are
  operator-owned, including this repo's own docs. A gate that never binds is not a gate.
- **Fix:** either triage the 230 to zero, or stop calling `--strict` a gate and say what it
  really is: an informational lint.
- **If we skip it:** agents burn time chasing a standard no change has met, which is its own
  kind of treadmill.

### 6. Law 11 violations in the universal repo
`tests/test_integrity.py`

- **What this is:** Law 11 and AGENTS.md: nothing personal lands in this repo — no hosts,
  paths, chat ids or deployment notes.
- **Problem:** `tests/test_integrity.py` carries two host-home paths, flagged `scrub.home`. Both are inside docstrings quoting a measurement taken on the operator's host -- prose recording what was seen, not an operative path any code reads. The rule matches by line and cannot tell a quoted path from a live one.
  The universal repo is supposed to be publishable by anyone.
- **Fix:** reword the two lines so the path shape is not reproduced. Do not add a carve-out to the lint rule: it is line-based by design (a cached pure function, `lint.py:2415`), and a prose exception is how the next real leak gets waved through.
- **If we skip it:** the sync-public gate blocks the publish it exists to protect.

### 7. `schedule.skipping` reports correct behaviour as an ERROR — 5 × on the recon lanes
`holon doctor`

- **What this is:** 13 recon schedules are enabled; 5 are reported `schedule.skipping`.
- **Problem:** I read this as "the recon jobs are skipping windows". Measured, the actual
  state is: **16 schedules each carry exactly 1 open `approve` stage** waiting on the Chair,
  and the kernel *correctly* refuses to start a second instance while the first is open.
  The behaviour is right; the severity is wrong. doctor.py's own comment at 1610-1623
  documents the cause — 158→368 approve stages routed to the Chair because every employee
  holds G1 while the structural floors sit at G2/G3.
- **Fix:** not a code fix — it is the documented structural authority gap. Report it as a
  Chair-gated decision (widen an employee's grade, or lower a floor), not an ERROR that
  reads as a scheduler fault.
- **If we skip it:** every audit keeps rediscovering "recon is skipping" and diagnosing a
  scheduler that is working exactly as specified.

### 8. Redundancy: three `unstaffed` codes where two would do
`doctor.py:1572, 1583, 1594`

- **What this is:** `graph.unstaffed` covers two conditions — an assignee who is not active,
  and no employee performing the stage. `classes.unstaffed` covers a third — a task class no
  employee holds.
- **Problem:** all three surfaces render as "nobody can claim this stage" in the operator's
  eye, with two names and two severities (ERROR / ERROR). Three arm names for one question.
  Verified these are genuinely different queries, so this is **not** a duplicate-read defect
  — it is a naming redundancy that costs every reader a lookup.
- **Fix:** one code, three reasons. Or leave it and document the split.
- **If we skip it:** nothing breaks. Low value; listed so the count is honest.

---

**Verdict:** the code is healthy — 126 instance tests, 157 peer tests, 0 lint errors — but
**the operator's picture of it is not**, in three specific ways: my own pause caused a
staffing regression I did not measure (R1), doctor's display cap made the estate's largest
structural defect look a quarter of its size (R2), and an untracked migration is already
live in production (R4).

**Fix R4 first** — one commit, and it restores the ability to name which code is running.

**Lean:** −6 files could leave the dirty tree; ~0 lines removable without a Chair decision.

**Not checked:** the 65 `lifecycle.coverage` automations with proved dossiers; the 8
`smoke.check` failures; `extstore.version` and `telegram.poller` warnings; the 2
`extstore`/`scope` warnings; the 252 `research` and 65 `retro` ready stages; kernel code
outside `doctor.py`, `org.py`, `work.py` and the probation block. The peer's telegram
surface work (2,193 lines in `stash@{0}` plus 5 modified files) is unread — it is theirs to
audit.