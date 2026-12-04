---
status: executed
date: 2026-11-15
---

# Audit: the adopted-automation registry as shipped, second pass

**2026-11-15** · audit · target: my own just-shipped change, commits `505b680`, `ca657aa`,
`366234f`, `c230b9d`, `f5f4027`.

**What this repo does.** Holon is an agentic OS that runs as an organization: a SQLite work
graph, a ~200-command CLI, employees whose roles gate stages, an approval chain, and a
two-minute heartbeat that fires schedules. This pass audited the change that added one registry
over every automation on the machine — native schedules plus adopted systemd timers and crontab
entries — and the guards added with it. **Load assumed:** one owner plus a few agents on one
workstation, ~117 automations, one heartbeat touching every row.

**Evidence strength.** Every finding below was verified by running the code and reading the
result, not inferred from the diff. Each cites the observed output. Findings are single-reader:
I attempted a three-seam fan-out and did the seams myself when the dispatch returned nothing, so
no finding here was cross-checked by a second reader.

**Revision.** My files are audited at `f5f4027`. The branch has since advanced to `3a84c15`
(two peer commits: `b2a44eb`, `3a84c15`). I diffed my files across that range: the peer touched
`holon/cli.py`, but only inside `cap integrity` and `capability doctor` — none of my hunks, and
none of the parser or command additions. The findings hold on both revisions.

**Working tree.** Clean. Two scratch worktrees from the previous pass (mine) removed; all peer
worktrees under `_wt/` verified present and untouched.

**Gates run.** `pytest tests/ -q` → **18 failed, 1405 passed** in 941 s. All 18 re-verified at
`d6a45f6`, the pre-work revision, in the previous pass; none is caused by this change.

---

## Findings

### Must fix

**1. `adopt --dept <slug>` crashes with a raw foreign-key error** (`holon/execution/automations.py:170-180`)
- **What this is:** the command that records a foreign automation, and the only one that takes a department.
- **Problem:** `dept_id` references `departments(id)`, but `--dept` takes the **slug** — the
  convention every other command uses. Verified live: `holon automation adopt --backend systemd-user
  --unit zz-fk-test.timer --purpose "FK probe" --dept community-loo` → `holon: IntegrityError:
  FOREIGN KEY constraint failed`. The operator gets a database error and no list of what would have
  worked.
- **Fix:** resolve the slug to its id in `adopt` (the pattern the other commands use) and raise
  `ValueError(f"no department {dept!r}; departments: …")` on a miss.
- **If we skip it:** the documented flag on the registry's own command fails for every caller who
  follows the convention of the other 200 commands.

**2. `automation.mis-tiered` reads the wrong unit file, so it cannot fire on a real timer**
(`holon/integrity/doctor.py:1060-1076`)
- **What this is:** the check that reports work parked in the wrong tier.
- **Problem:** it reads the **`.timer`** file and looks for `holon` in it. `ExecStart` lives in the
  **`.service`** unit. Verified on the one adopted row: `loo-events-notify.timer` contains 0
  occurrences of `holon`; `loo-events-notify.service` contains the command. My test passed only
  because it wrote the text into a `.timer` — a shape that never occurs. This is the guard
  calibrated on a proxy: it passes for the case that motivated it and misses the real one.
- **Fix:** resolve the timer's `Unit=` (defaulting to the same-named `.service`) and read the
  `ExecStart` out of that, falling back to the timer file for a timer that carries its own command.
- **If we skip it:** the check is decorative — it reports nothing on the estate it exists to guard.

**3. `run log` prints a short file twice** (`holon/cli.py:2540-2560`)
- **What this is:** the read that answers "what actually happened?" for a run.
- **Problem:** when the file is shorter than `--head` + `--tail`, the two slices overlap and both
  are emitted, with no elision marker. Measured on the live instance: **587 of 713 run logs (82%)**
  are under 240 lines — the median is 88 — so this is the common case, not an edge. Verified: a
  4-line log printed 8 lines.
- **Fix:** clamp the head to `max(0, len(lines) - len(tail))` so the two slices can never overlap.
- **If we skip it:** the reader sees every line twice and no marker says the output was shaped, so
  they cannot tell a duplicated read from a duplicated log.

**4. The miss counter floods the audit chain on a sub-cadence cron** (`holon/execution/schedules.py:333-355`)
- **What this is:** the record of a window the heartbeat slept through.
- **Problem:** `_missed` counts every window in `(armed, at]`, with no floor. A `* * * * *` schedule
  on the two-minute tick records **2 missed windows and writes an audit-chain event on every single
  tick** — 720 events a day, `missed` growing 2 880 a day. Verified against the real `_missed`:
  `* * * * *` at +2 min → 2; the same delay on a `*/5` → 0. The counter stops meaning downtime and
  starts meaning the tick's own granularity. Latent today (0 enabled schedules under 10 minutes),
  and one `operation add --cron "*/5 * * * *"` away.
- **Fix:** a floor — count a miss only when `at - armed` exceeds ten minutes, so a schedule claimed
  within a few ticks of its window is not a miss.
- **If we skip it:** the first sub-cadence operation turns the audit chain into a per-tick log and
  the `missed` column into noise.

### Should fix

**5. `automation.unseen` ignores the row's own cadence** (`holon/integrity/doctor.py:1032-1047`)
- **What this is:** the check that stops the registry reporting an assumption as a fact.
- **Problem:** it compares `last_seen_at` against a flat `24 h + 5 min`, not against the row's
  cadence as the design states. A one-minute timer reconciled six hours ago reads as healthy.
- **Fix:** compare against the cadence when it parses, else the 24-hour floor.
- **If we skip it:** the check's name promises a cadence-relative answer and gives a constant.

**6. `automation.duplicate` compares adopted rows to adopted rows only** (`doctor.py:1049-1058`)
- **What this is:** the check for one job in two schedulers.
- **Problem:** the design says "two automations **across the tiers**". A native schedule whose title
  matches an adopted purpose is invisible, because only `_adopted` is compared.
- **Fix:** include native titles in the same map.
- **If we skip it:** the exact cross-tier case the registry exists to catch — a Holon schedule
  beside the unit that replaced it — is the one it does not report.

**7. The doctor's adopted-estate block swallows every exception** (`doctor.py:1014-1019`)
- **What this is:** the guard that keeps a pre-0031 instance from crashing on a missing table.
- **Problem:** `except Exception: _adopted = []` also swallows a schema typo or a bad join in
  `list_all`, silently disabling all three checks. The narrow case it needs is a missing table.
- **Fix:** catch `sqlite3.OperationalError` and check the message names the table; re-raise the rest.
- **If we skip it:** the next bug in `list_all` reads as "nothing to report".

**8. `adopt` has no inverse** (`holon/execution/automations.py`, `holon/cli.py`)
- **What this is:** the registry's lifecycle.
- **Problem:** there is no `automation rm`/`retire`. A mistaken adoption is permanent, and the only
  way to undo it is to edit the store by hand — which is the thing this design exists to end. I hit
  this myself: a probe row could only be removed with direct SQL.
- **Fix:** `automation retire <ref>` (Chair), writing an event and deleting the row.
- **If we skip it:** the registry accumulates rows nobody can remove, and the first wrong adoption is
  permanent.

**9. A "miss" is defined as a count, not a gap** (`schedules.py:349-355`)
- **What this is:** the semantic under finding 4.
- **Problem:** the honest statement is "the clock was down across N windows", which is a property of
  the delay, not of how many windows the cron nominally has. A one-minute cron on a two-minute tick
  is not an outage.
- **Fix:** state the rule in the docstring alongside the floor.
- **If we skip it:** finding 4's floor is a magic number without a stated rule.

### Nice to have

**10.** `_auto._UNSEEN_GRACE` is a private name read across two modules (`doctor.py:1044`); make it
public or move it beside the other thresholds.

**11.** `count_after`'s 100 000 cap is a literal in the function with no operator control
(`cron.py:96`) — a safety valve rather than a policy, so this is a note, not a defect.

**12.** `scan()` reports a crontab job as its own row keyed by its text, so an edited cronline
appears as a second unit with no "this looks like an edit of that" signal.

**Smaller items left out (4):** `_native`'s broad `except Exception` around the plan lookup (it sets
a visible marker, so it fails loud enough); `list_all` issues ~260 queries for 87 schedules
(0.37 s measured, fine at this load); `automation show` on a native ref re-derives the row through
`list_all` rather than reading it directly; the `add("warning", …)` for `schedule.missed` has no
test.

---

## Verdict

**The change holds at the level it was designed for and is wrong at the edges where it touches the
estate it does not control.** The native half is sound: `take_due` is transactionally correct, the
miss record is right in the case it was written for, and the doctor's clock checks earn their keep
immediately (three dead legacy schedules surfaced on the first run). The adopted half is where the
defects are: one flag that cannot work (`--dept`), one check that reads the wrong file
(`mis-tiered`), one that will flood (`miss`), one that ignores its own rule (`unseen`), and one verb
missing entirely (retire).

Fix in this order: **1** (the flag is documented and crashes), **2** (the check is decorative),
**3** (82% of reads are wrong), **4** (the flood is one operation away).

## Lean

**-0 lines.** No dead code, no duplicate helpers, no unused surface found in the added 1 261 lines.
The one candidate — `automation add`, which v2 of the design cut as a duplicate of `operation add` —
was never built.

## Not checked

The systemd units themselves beyond the two read for finding 2; the gateway's clock organ (another
repository); journald contents (the kernel names the command, by design); the peer's two newest
commits beyond confirming they do not touch my hunks; the web dashboard and adapters; `_wt/audit`,
`_wt/base-lint`, `_wt/lifecycle`, `_wt/skills` (peer worktrees, deliberately unread); the 18
pre-existing test reds beyond the attribution already recorded in the previous pass.