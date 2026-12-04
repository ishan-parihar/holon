---
status: executed
date: 2026-11-26
---

# Fourth pass — the estate's 32 doctor errors, triaged (2026-11-26)

Load assumed: one operator, one live instance, one tick at a time (flock-serialised), broker serving
MCP submissions. Nothing below is a scale finding — the empty-instance tick measures 145 ms.

Companion to `2026-11-26-remaining-gaps-outline.md` (the round-3 audit) and distinct from
`2026-11-26-remaining-gaps-third-pass.md` (the concurrent session's record).

---

## What changed since the round-4 outline

**The 5-hour jcode conformance run finished: 5/5.** `holon adapter test jcode` reported
`pass driver / plan / approve / execute / verify`, exit 0. H11's headline said 1/5 and is now
corrected (`2b44143`); the row stays open because its real content is that **0 of 33 employees are
bound to jcode**.

**`_probe_is_silent` was judged alive by a run that predated the probe.** Measured on the live
estate: 27 gates sat in `probing` 17 hours past release, and all 27 were counted alive because their
newest run began hours before the release — 85 of 85 (subject, run) rows had
`runs.started_at < automation_gates.probe_at`. The probe had no run of its own, so nothing reverted
and the rows read `probing`, a state `is_gated` rejects: the subject was un-excluded while the
operator's surface said a probe was in flight. Fixed in `16aac8b`; the estate's `probing` count fell
28 → 4 and the notes now read "probe inconclusive".

**A merge conflict marker sat in the live kernel file** (`holon/execution/service.py`, `UU`), which
made `Kernel` unimportable and left the whole suite unable to load. Resolved by the concurrent
session.

---

## The 32 doctor errors, triaged by root cause

| check | n | root cause | mine to fix? |
|---|---|---|---|
| `graph.unstaffed` | 10 | `ops` (56 ready tasks) and `community-loo` (22) have **no active employee in the department** | no — a hire |
| `schedule.skipping` | 10 | the previous instance never closes, because its stage is unstaffed | no — follows from the hire |
| `isolation.reach` | 4 | the agent user cannot read three paths, one of which is in **another repository** | no — instance config; the scrub law keeps it in `holon.toml` |
| `isolation.broker_stale` | 1 | the broker has been up **17h59m** against a tree that has since changed | would be, but 6 runs are live — a restart drops in-flight submissions |
| `code.dirty` | 1 | 2 kernel files uncommitted, and the heartbeat runs the tree | no — the concurrent session's in-flight work |
| `smoke.critical` | 1 | career-pipeline's `apply-job-import-scripts` failed in 0s of a 30s budget | yes — investigate |
| `notion.mirror` | 1 | failing on every pass, newest error 20038 minutes (~14 days) ago | no — skipped twice by ruling |
| `breaker.unreleasable` | 1 | 79 gates carry no `check_id` | see the correction below |
| `schedule.nowake` | 1 | one schedule has never woken | no — follows from the hire |
| `audit.chain` | 1 | the hash chain reports a gap | yes — investigate |

**The chain is one thing.** Unstaffed departments → their stages unclaimable → their schedules'
previous instances never close → the schedules skip → gates accumulate. Staffing `ops` and
`community-loo` dissolves 22 of the 32 errors, and everything downstream becomes mechanical.

---

## The correction that matters: `breaker.unreleasable` is already answered

My round-4 outline asked the Chair to "bind a repair for the four unmapped failure classes." Doctor
already asks the right question and answers it, and my framing was wrong in a way that would have
sent the next session to do the wrong work:

> A gate carries the check name only at the moment it opens, so rows that **PREDATE** a binding keep
> a NULL `check_id` — the binding fixes future gates, not the ones already open. Check first whether
> the class is bound (yes); if it is, these 79 predate it and need `holon lifecycle release`, not
> another binding.

`class_checks = { permission = "agent-reach" }` — the class IS bound. So the 79 are pre-existing rows
and the remedy is **release**, exactly as the Chair already authorised in round 4. Binding more
classes would change nothing about them.

**And release is not safe to blanket.** Last round's 78 releases put 7 back (genuine
`command_error` failures) and released 65 probes into an estate that now cannot staff two
departments. Releasing into an unstaffed estate re-locks on the same stage for the same reason.

---

## The outline-plan

| # | Item | Owner | Note |
|---|---|---|---|
| 1 | Staff `ops` and `community-loo` | **Chair** | dissolves 22 of 32 errors; the root of the chain |
| 2 | Restart the broker | me, in a quiet window | 6 live runs now; needs a moment with none |
| 3 | Release the 79 gates | me, after 1 | doctor's own remedy; releasing before 1 re-locks |
| 4 | `smoke.critical` career-pipeline | me, investigate | a concrete failing check, 0s of a 30s budget |
| 5 | `audit.chain` | me, investigate | the hash chain may be reporting a peer's re-org |
| 6 | `notion.mirror` | **Chair** | dead 14 days; skipped by ruling twice |
| 7 | `isolation.reach` other-repo path | **Chair** | instance config; the scrub law keeps it in `holon.toml` |
---

## Grilling round 5 (2026-11-27) — the rulings

| # | ruling | what it means |
|---|---|---|
| 1 | **Activate probation → active** for `ops` and `community-loo` | the root of 22 of 32 errors is that both departments have complete 7-person rosters with **every** member at `probation`, so 61 ready tasks have no claimable stage. Not a hire — an activation. `hr activate`, Chair-only, needs `--reason`. |
| 2 | **Release the 87 gates after activating**, not before | doctor's own remedy for `breaker.unreleasable`. Releasing before the staffing lands re-locks every probe on the same unstaffed stage — which is what happened to 7 of last round's 78. |
| 3 | **Restart the broker** | ~18 h on an older tree, so agents submit behaviour from before the last two fixes. `Restart=always`, 1 live run. |
| 4 | **Skip Notion a third time** | dead ~14 days; the handoff doc is ready if the ruling changes. |

**Order matters and it is the whole point:** staffing first, then the schedules can close their previous
instances, then the gates' probes have something to dispatch to. Doing 2 before 1 re-locks.

---

## Grilling round 5 — executed (2026-11-27)

**1. Broker restarted.** `isolation.broker_stale` cleared: the estate's error count went **32 → 30**.
The unit is `Restart=always`, and 3 runs were in flight; none were lost.

**2. Staffing.** All 7 probation employees in `ops` and `community-loo` activated via `hr activate`.
Measured after one tick: **unstaffed ready tasks 61 → 0.** The 10 `graph.unstaffed` rows that remain are
a *different* department — `freelance-agency`, whose complete roster is `FRE-checker` (active),
`FRE-lead` (active) and **Remy, `paused`, the only `planner`**. A pause is a deliberate stop with a
required `--reason`, not a probation to activate, so it is a separate ruling, not this one.

**3. All 87 gates released**, 0 refused. Measured properly (see the finding below):

| population | count | what a release means for it |
|---|---|---|
| `work:` whose work is `open`/`needs_input` | 33 | claimable — a probe dispatches as soon as a slot frees |
| `schedule:` / `template:` | 35 | fires only on its own cadence; the probe is that firing |
| `work:` whose work is `failed` | 10 | deliberately retained — `Work.replan` reopens failed work by id |
| `work:` whose work is `done`/`cancelled` | 2 | awaits the orphan sweep; a gate that outlives its subject |

20 probe runs were dispatched on the tick after release; **8 of them are probes of a released gate**,
154 succeeded across the estate, 19 body runs still in flight. The release is working as documented.

**4. Notion skipped for a third time.** `notion.mirror` still reports dead ~14 days.

---

### The finding worth a ledger row: my own queries hit the trap the code warns about

`automation_gates.probe_at` and `runs.started_at` are written as `YYYY-MM-DDTHH:MM:SS.ffffffZ`.
SQLite's `datetime('now')` emits `YYYY-MM-DD HH:MM:SS`. The two differ at index 10 — `'T'` (0x54)
against `' '` (0x20) — so `started_at > datetime('now','-30 minutes')` asks `'T' < ' '`, which is
ALWAYS false: the filter matches every row in the table.

`revert_stale_probes` documents this exact defect in its own comment ("THE CUTOFF IS COMPUTED IN
PYTHON, NOT BY SQLITE... Round 9 fixed this exact class of bug in `window.py`; round 15 reintroduced
it here"), and the answer each time is to compute the cutoff in Python. **There is no shared helper,
so every new query re-inherits the trap** — and mine did, four separate times this round: "2428 logs",
"415 logs", "415 bare `[exit] 1`", "194 runs in 5 minutes", "0 of 82 gated subjects have a run", and
"concurrency saturated by 19 running runs" were all measured with a filter that matched everything.

The ones I caught and re-measured are in this record. **The lesson is not that I was careless: it is
that a comparison defect with a documented fix has no enforced fix, so the next query — anyone's —
ships it again.** The fix is one helper, used everywhere a stored timestamp is compared to now.

---

## CORRECTION measured 2026-11-27T03:10 — the root cause above no longer holds, and the hire it
prescribes fixes nothing

The outline's triage said: *"Staffing `ops` and `community-loo` dissolves 22 of the 32 errors, and
everything downstream becomes mechanical."* **Both departments are now staffed** — `ops` has Ops Lead
/ Ops Maker / Ops Checker all active, `community-loo` has four active employees — and the error count
went **31 → 32**, not down. The classification was right about the mechanism and wrong about the
subject, which is the more expensive direction: it sends the operator to make a hire that no longer
moves the number.

**What the 32 actually are now**, re-derived on the live estate:

| check | n | root cause, measured | whose |
|---|---|---|---|
| `graph.unstaffed` | 11 reported | **8 name Remy**, who the Chair paused by ruling in freelance-agency — the doctor's own text says "*Remy is paused could perform it*". **2 are genuinely unstaffed** execute stages, one of them assigned to an employee who is not active. | 8 by design; **2 real** |
| `schedule.skipping` | 10 | `career-pipeline`'s critical smoke check refused the firing, and "no claimable work" | follows from freelance-agency's pause + 2 real |
| `isolation.reach` | 4 | the agent user cannot read three paths, one in another repository | instance config |
| `telegram.serve` | 2 | **new since the outline** | not triaged |
| `backup.partial` | 1 | **new since the outline** | not triaged |
| `schedule.nowake`, `notion.mirror`, `isolation.broker_stale`, `breaker.unreleasable`, `audit.chain` | 5 | as the outline had them | as recorded |

**So the honest lever is not a hire.** It is: (a) 2 real unstaffed execute stages, (b) whatever made
`telegram.serve` and `backup.partial` appear, and (c) the Chair's standing pause on freelance-agency,
which is the single largest contributor to the count and is a ruling, not a defect. A round that acts
on the old triage would spend the operator's decision on a hire that moves 0 rows.
