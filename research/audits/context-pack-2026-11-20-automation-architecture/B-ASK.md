# B-ASK — the questions this round must answer

The operator's words: **"jump start the system-wide automations."** Before anything is armed, an
exhaustive red team of the automation architecture — its **bottlenecks, redundancies,
fragmentations and integration gaps** — and then a green light or a fix list.

Answer in seven sections, one per question, in that order. Every finding names the pack section or
file it rests on.

## Q1 — Bottlenecks

A bottleneck is a place where work **queues** behind one thing. `# FILE: holon/execution/service.py`
at the `_tick_locked` slice carries the whole dispatch spine. For each of the following, say what
queues behind it, whether the queue is **load** or **design**, and name the measurement that would
tell the two apart:

1. the single heartbeat (`holon tick`, every 2 minutes by systemd timer) that fires every clock in
   both tiers;
2. the single ready-stage SQL sweep in the tick, restricted to `lane='script'`;
3. the SQLite single writer plus the hash-chained event log (`Work._set` appends an event per
   status change, each carrying the previous one's hash);
4. the scheduler's own cooldown: a recurring firing whose previous instance is still open is
   **skipped**, and `failure_streak` is not incremented on a skip.

Then name **one bottleneck the pack does not list**.

## Q2 — Redundancies and fragmentation

Name every place **two mechanisms enforce one property**, so a change must be made twice. The pack
carries at least three candidate shapes: a doctor function that is one 1,070-line function carrying
88 checks; an operation's `steps[]` DAG whose script steps are never resolution-checked while its
single `command` is; a working tree where the module map in the prose and the tree disagree.

For each, say whether the redundancy is **protective** (two independent readers of one invariant)
or **parasitic** (one rule, two homes). Do not propose a merge without saying what the second copy
protects against.

## Q3 — The autonomous-execution gap

This is the question the round is really for. A stage that is `ready` and `lane='agent'` is reachable
by a **running employee session that pulls** (`holon claim`) and, unattended, **only** when a
schedule row names that employee and that stage. The tick has no agent-lane sweep;
`holon doctor`'s own `schedule.nowake` text says so ("the kernel still claims ready stages by hand").
`docs/CONTRACT.md` §1 says the heartbeat "claims a stage for an employee", which reads as a sweep.

Answer precisely:

1. Is that a **defect**, a **design**, or a **documentation** defect? Name the code and the line.
2. What is the **smallest** change that makes an agent-lane ready stage reachable without a schedule
   row, and what does it cost?
3. Which existing guard breaks if it is added — `schedule.nowake`, `schedule.nowork`,
   `graph.unstaffed`, the concurrency cap, `budget.max_running_per_dept`?
4. Name a class of work that can **never** be automated under today's shape.

## Q4 — Integration gaps: where can two sides disagree and nothing fails?

The pack claims the vocabulary seam is the strongest because generated artefacts cannot disagree
with their source. Test that claim. Then, for each seam below, say whether the two sides can
disagree and what fails when they do:

- an operation's approved `steps[]` DAG ↔ the command-resolution pre-flight;
- an adopted systemd unit's `ExecStart` ↔ the tier boundary (`automation.mis-tiered`);
- `_tick_locked`'s report (`swept`, `triggered`, `fired`) ↔ what actually advanced;
- a run's exit code ↔ its grade floor (the lane breach), where a run that succeeded is marked
  failed;
- the post-pipeline audit (department retro, evolution intake) ↔ the healing loops that feed it.

Name a seam **not listed here**.

## Q5 — Telemetry: can the operator reconstruct what happened?

For each failure class the pack carries, say whether a reader can reconstruct the event from what
the kernel persists, **without the log file** (because `holon gc` collects run directories).

- a schedule that **skipped** every firing — an event IS written (`service.py:3496`) and nothing
  reads it, `failure_streak` stays 0, and `take_due` has already advanced `next_run_at`;
- a script step that begins with a shell builtin (`cd`);
- a recurring schedule whose command no longer resolves;
- an adopted systemd unit that is `on` in the registry and `inactive` on the host;
- a run marked failed by a lane breach after it succeeded.

Then say which of the five leaves **no durable trace at all**, and what the smallest durable
record would be.

## Q6 — Self-healing and self-evolution: is the loop closed?

`evolution_intake_every_min` is **0 (off)** and `evolution_retry_days` is **0 (off)**. The intake
therefore never runs, and `promote()`'s `promotion_successes` gate can never be reached for want of
independent successes.

1. Is the off-by-default correct for the stated load (one operator, one machine), or is it a
   ratchet with no pawl?
2. Name the **other** place the Agape → Eros edge is closed or opened (`_recurring_findings`,
   `incident_repeat_threshold`, playbook refinements).
3. What single measurement would tell the operator whether to arm it?

## Q7 — The green light

You are red-teaming. For the system-wide automation jump-start:

- name every condition that **must** be true before this is armed, ranked by cost-of-being-wrong ×
  difficulty-of-undo;
- name the **cheapest falsifier** for each;
- and end with the single finding that would change the system's behaviour most per hour spent.

Where the pack does not carry the evidence, say **not in evidence**. Do not fill a gap from
plausibility, and do not recommend disarming, deleting, deferring or shrinking a capability as the
answer to an integration gap — a gap closed by removing a capability is refused, not weighed.