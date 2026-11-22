# VERIFICATION — the automation re-architecture round (2026-11-21)

A context-pack round on the **Hydrogen venue** (`gemini-4-hydrogen` at `xhigh`, page 371, sent
06:04:59 IST). Pack **34,660 B ≈ 11.5k tokens**, 12 sections, every slice an anchor. Reply
**25,378 B**, captured at the 1000 s poller timeout with `progress 0` — the capture succeeded anyway,
so the reply is real; what is missing is the poller's own completion marker, not content.

**Subject check: PASSED.** Distinctive terms, pack vs reply: `Holon` 23/33, `backed_off` 7/8,
`failure_class` 8/29, `_fire_recurring` 1/7. Foreign terms (`resume`, `OpenTrain`, `trading`,
`paperclip`) all **0**. The reply opens with `1. Q1 — The Failure Taxonomy`, a finding, not the pack's
title. It is about this system.

## Verdict summary

| reviewer claim | verdict |
|---|---|
| `backed_off()` filters `status='failed'`, so the 47 timeout runs are invisible | **confirmed** |
| recurring failures reset the breaker on every firing, because each firing is a new `parent_id` | **confirmed, quantified** |
| my B3 comparison (`missed≠0` vs `failure_streak=0`) was invalid | **confirmed — my error** |
| `failure_streak` is blind to run failures by construction | **confirmed** |
| my Q4 efficacy loophole destroys the gate | **confirmed — my design error** |
| 5 of 8 `FAILURE_CLASSES` have zero rows live | **confirmed** |
| `FAILURE_CLASSES` models only LLM harnesses; the script lane has no class | **confirmed** |
| the 37 adopted units + host jobs sit outside the runs/dispatches breaker | **confirmed** |
| disarming ceilings while migrating 87 live automations to testing invites unbounded waste | **confirmed as a risk** |
| drop `unknown` as a fifth mode; key on phase boundary, use class as mechanism metadata | **adopted** |
| half-open circuit breaker (gated → probing → clear/gated) instead of a clock | **adopted** |

No claim in the reply failed verification. Three of my own claims did.

## Confirmed against the tree

**V1 — the breaker is blind to timeouts.** `backed_off()` selects
`WHERE r.status='failed' AND t.status='ready'` (`holon/execution/service.py`). Live:
**711 failed, 316 succeeded, 47 timeout**. A timeout is a run that exhausted its deadline — the
harness's own class vocabulary calls it `deadline` — and it never reaches the breaker.

**V2 — the breaker cannot engage on recurring work. This is the root cause of the refusal flood.**
`_fire_recurring` skips a firing only while a **non-terminal** work with
`requested_by='recurring:<template_id>'` exists; once that work goes terminal, the next tick calls
`instantiate_recurring` and creates a **new work with a new `parent_id`**. `backed_off()` groups by
`t.parent_id, t.stage` and counts only `t.status='ready'`. So the counter is per-firing, not per-job,
and resets to zero forever.

Measured live: template `recurring:tsk_01M7BV8CYTVX08XF2CRWKMDG6G` has **286 distinct works, 151 of
them `failed`**. Its schedule reads `failure_streak=0`. The estate's worst offender has never once
been backed off, and never once opened an incident.

**V3 — my B3 claim was wrong, and I withdraw it.** I wrote that `failure_streak` zero across 88
schedules while 22 carry `missed` proves the health columns disagree. The reviewer checked `_missed`
and `_MISS_FLOOR`: `missed` counts **heartbeat downtime** (windows the tick could not have served,
floored at ten minutes), not failed runs. `missed≠0` with `failure_streak=0` is a category error, not
evidence of a broken escalation channel.

The finding survives in a different and stronger form, which the reviewer supplied: **`failure_streak`
never sees a run failure at all.** `record_outcome(sid, ok)` is called only with a *schedule firing*
outcome. 711 failed runs and 47 timeouts produced `failure_streak=0` on all 88 rows. Measured: schedule
`sch_01M76WZDP…` has 39 firings and 3 failed works under it, `failure_streak=0`.

**V4 — my Q4 efficacy loophole destroyed the gate.** I proposed that an efficacy-gated stage resume "on
the next firing producing fresh work". Under `_fire_recurring`, every cron tick instantiates fresh
work once the prior is terminal — so a broken recurring job would clear its own efficacy gate on every
cadence and run unbounded under R3. That is the exact opposite of the intent.

**V5 — five of eight classes have no rows.** `route_timeout`, `missing_dependency`,
`invalid_configuration`, `tools_refused`, `deadline`: **0 rows each**. Only `no_output` (74),
`permission` (69), `unknown` (217) and NULL (351) occur.

**V6 — the class vocabulary has no script lane.** Every `FAILURE_CLASSES` comment models an LLM
harness ("the harness could not open its own state", "the model route did not answer"). The kernel
also runs a script lane (`run_script`, `operation_commands`) where a non-zero exit or a traceback has
no class but `unknown`.

**V7 — two populations are outside the breaker.** R7 puts the lifecycle on operations, wake schedules
**and adopted units**. The breaker operates on `runs` + `dispatches`. The 37 adopted rows (34
systemd-user, 3 crontab, `health` NULL on all 37), the 5 unregistered user timers and the 3 crontab
jobs with a dead daemon are not in `runs` at all.

**V8 — the sequencing risk is real.** R3 disarms ceilings; R7 migrates every existing row to testing;
R4 makes testing run on the real cadence against real work. With 70.6% of runs failing
(711+47 of 1,074), and with no verified `FAILURE_CLASSES → doctor check id` mapping (the reviewer
checked the pack and found none in evidence — correctly), disarming first and verifying later would
invite unbounded real-world side effects before any dossier is reviewed.

## Adopted from the reply

**A1 — Key on phase boundary, not on the class column.** Four boundaries that are 100% populated
because they are decided by *which step the kernel just ran*: `dispatch` (spawn_failed / pre-claim
crashed), `execution` (runs failed/timeout), `contract_rubric` (schema/judge), `verification_efficacy`
(verification / grade / twice-run probe). `FAILURE_CLASSES` demotes to **mechanism metadata** that
selects a retry budget inside `execution` and feeds the dossier's by-class breakdown.

This is strictly better than my Q1 proposal, which keyed the commonest case (80% of failures) on a
column that is blank for it.

**A2 — Four dispositions, not five.** `retry_then_gate`, `gate_for_repair`, `gate_for_rework`, plus
the bounded agent retry. The Chair's four R6 labels (agent, operational, efficacy, rubric) survive as
the **reporting** vocabulary for incidents and the dossier; `unknown` stops being a mode and becomes
"the unclassified case inside `execution`", with a strict probe cap of 1.

**A3 — The breaker key is `(subject_key, stage)`, not `(work, stage, mode)`.** `subject_key` is
`("template", template_id)` for recurring work — which fixes V2 directly — `("work", work_id)` only
for one-off work, and `("dispatch_target", employee_id|schedule_id)` for pre-claim failures that have
no work to key on. Per-mode counters would let alternating failures (`no_output → unknown → NULL`) sit
at 1 forever and never trip the threshold.

**A4 — Half-open circuit breaker, not a clock.** `gated → probing → clear | gated`. An operational
gate records `(failure_class, check_id, gated_at)` and enters `probing` only when its bound check
passes *after* `gated_at`, or on operator release. `probing` allows **exactly one** run; success
clears, failure re-locks without refunding the retry budget. An exhausted agent or `blocked_unknown`
gate releases only by operator action or a registered route-health recovery.

**A5 — `failure_streak` gains its real meaning.** It must increment on every run/dispatch failure
owned by the schedule and reset only on verified success — the finding V3's corrected form demands.

**A6 — The script lane gets a class.** A deterministic non-zero exit needs a class distinct from a
harness failure, so a syntax error is not retried three times as an agent failure.

## What I did not adopt

- **`K_agent = 3`, `K_unknown = 1`, `K_rubric = 2`, the 100-run window, the 15%/10%/20% falsifier
  thresholds.** The reply marks each `[ASSUMPTION]`. They are proposals with no measurement behind
  them, and I will not implement a constant I cannot defend. They become config keys with the
  reviewer's values as *defaults*, documented as unmeasured.
- **The claim that `missed` vs `failure_streak` was my error** — adopted (V3), but note the direction:
  the reviewer corrected me and simultaneously handed me a better finding.

## Corrections to my own artefacts

1. `B-EVIDENCE` B3 carried the invalid comparison. It is corrected in this file and must be corrected
   in the evidence section before any later round reuses it.
2. `D-ASK` Q1's table omitted the 47 timeout runs and the 351 NULL rows. Both are now first-class
   cases (A1).
3. `D-ASK` Q4's "next firing producing fresh work" is withdrawn (V4).

## What this round changed about the plan

The taxonomy is settled, but the round's sixth section names three things that sit **beneath** it and
matter more: the recurring-reset bug (V2), timeout blindness (V1), and ready-task refusal spin. Those
are not taxonomy work — they are the plumbing that makes 17,205 refusals out of 17,600 dispatches.
The re-architecture must fix them first, and the lifecycle, dossier and disarmed ceilings are of little
value while a job that fails 151 times reads healthy.