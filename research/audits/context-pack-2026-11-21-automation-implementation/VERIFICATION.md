# VERIFICATION — the implementation round (2026-11-21)

Hydrogen venue (`gemini-4-hydrogen` at `xhigh`, page 406). Pack **44,852 B ≈ 14.9k tokens**,
13 sections, every slice an anchor. Reply **31,670 B**, captured at the 1000 s poller timeout.
Build warned that the prompt named two terms the pack never stated (`failure-handling`,
`per-tick`) — an ADVISORY, not a stop, and both were incidental phrasing rather than load-bearing.

**Subject check: PASSED.** Every finding cites this repo's own files and line numbers, and every
one was checked against the tree before adoption.

## Verdict summary

| reviewer claim | verdict |
|---|---|
| `failure_streak` updates sit behind `if self.breaker is None: return`, so `breaker_enabled=false` disables them | **CONFIRMED — the worst defect of the session** |
| stage tasks do NOT inherit `requested_by`, so the streak lookup never matches | **REFUTED** — `_add_stage` copies it |
| `record_run_outcome` discards `disposition_for`'s retry budget, so NULL/unknown gets 4 attempts not 1 | **CONFIRMED** |
| a gate moved to `probing` becomes permanently invisible and unreleasable | **CONFIRMED** (found independently as orphan gates) |
| a failed probe wipes `check_id` to NULL and never calls `record_probe_failure` | **CONFIRMED** |
| `Lifecycle.set_state(..., actor=CHAIR)` defaults to granting autonomy | **CONFIRMED** |
| `_token_summary` reports `known: true` via `count(*)` even when tokens are NULL | **CONFIRMED** |
| wake/adopted automations are keyed per-firing rather than per-operation | **CONFIRMED** |
| `regression_probe` marks runs identical on stdout alone, ignoring exit codes | **REFUTED** — digests are compared and codes reported |

## What I got wrong, and what the reviewer got wrong

**Mine, and serious.** The `failure_streak` fix was dead on arrival: it sat behind the breaker's
on/off switch, and the breaker defaults off. The fix for "the operator's column is blind to runs"
only worked on an instance that had also enabled an unrelated mechanism. The live estate would have
reported `failure_streak=0` through every future failure. Now decoupled, with a source-level guard
asserting the column is written **before** the breaker's optional guard.

**Also mine.** The retry budget was computed by `disposition_for` and thrown away by
`record_run_outcome` (`mode, _ = ...`), while `record_failure` recomputed it from the mode alone.
The two rules disagreed: the table said an unclassified failure gets one probe; the breaker gave it
four attempts. 615 of 758 failed runs are unclassified.

**Theirs, wrong.** They inferred stage tasks lack `requested_by`. `_add_stage` copies
`work["requested_by"]` onto the child (work.py:446-452), and the live database confirms stage rows
carry `recurring:tsk_...`. Their conclusion about the streak lookup is therefore wrong, though the
premise was reasonable and worth checking.

**Also wrong.** `regression_probe` already compares digests and reports exit codes; it does not
ignore them.

## Adopted

1. `failure_streak` decoupled from the breaker, with an order-based guard.
2. `retry_after` threaded from `disposition_for` through `record_run_outcome` into `record_failure`;
   the budget decides the gate, not the mode.
3. `record_run_outcome` routes a probing subject through `record_probe_failure`, preserving
   `check_id`, clearing `probe_at`, and not refunding the streak.
4. `Breaker.sweep_orphans()` drops `work:` gates whose work is gone, keeps `template:` gates, and
   runs from the heartbeat beside `sweep_leases`.
5. `Lifecycle.declare` and `set_state` no longer default `actor` to the Chair.
6. `_token_summary` reports `known`, `coverage`, `runs_with_tokens` and `runs_with_cost`, so an
   unmeasured cost reads as UNKNOWN with the reason attached.

## Not adopted, and why

- **"Enable unlimited and breaker_enabled for one heartbeat and tally dispatches"** — correct in
  substance, but it is the Chair's act on the live instance, not mine. Recorded as the standing
  decision it is.
- **The claim that the legacy `backed_off()` will keep starving work after the breaker is on** —
  plausible and important, but `backed_off()` still runs alongside the breaker by design (the
  breaker is injected only when enabled, and the old ladder is the default). Worth a round of its
  own once the flags are on.