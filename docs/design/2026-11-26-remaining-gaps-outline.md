---
status: executed
date: 2026-11-26
---

# Outline — where we are, my operating context, and the remaining gaps (2026-11-26)

---

## Part 1 — What I have done this session

Nine rounds, each one measured rather than assumed. Every commit carries a regression-ledger row,
and each defect was found by driving the real system, not by reading claims.

| # | What I found | What changed | Commit |
|---|---|---|---|
| 1 | A grant changed the authority table but left queued approvals frozen — 3 writers, 1 re-derived | all three call `reroute_approvals`; my first fix (a targeted query) returned 0 rows and the test caught it | `0f4ff42` |
| 2 | The conformance suite could not report: the deadline was read once, *between* clauses | `SIGALRM` inside the clause; a cutoff is a third answer | `f1f88f9` |
| 3 | The suite's budget collapsed to 3600 s for any driver under 1800 s/clause | `suite_budget()` derives it; the floor no longer caps (my first fix here was the same defect one line over) | `1fc3e3c` |
| 4 | A class row below the wildcard was invisible, so a healthy queue read as stuck | `doctor authority.shadowed` — 6 rows across 5 people named, as a **warning** | `6c1f17d` |
| 5 | 78 gated gates released; the ranking of "what do they cost" answered | 72 probing, **7 re-locked as real failures**, 9 retrying | `bf5bf65` |
| 6 | `--timeout` reached the harness suite only — the suite that *proves* timeouts couldn't be told one | threaded through `run_supervisor` | `8ce9941` |
| 7 | `[1-9]` matched the first digit of 143/137/139 — a signal death read as a command fault | range bounded to 1–127. **0 exist today, so preventive** | `6506793` |
| 8 | **My own premise falsified by measurement** — "415 bare `[exit] 1` = probe noise" | 413 of 415 sit in runs whose own exit was 1; the class was right. The falsified guard was **deleted, not inverted** | `14878e6` |
| 9 | The 5-hour jcode conformance run | **5/5 passed** — the README was right, the register row is stale | this doc |

**Current state of the tree:** guards green, `tests.test_failure` 29 OK, `tests.test_adapters` 48 OK,
lint 0 errors of mine (the 6 remaining are the peer's ledger rows naming modules as test names),
heartbeat live (`holon-tick.timer` + `holon-broker.service`, last tick 03:01).

---

## Part 2 — My operating and executionary context

So you can calibrate what to hand me, and what not to.

**What I can do without asking.** Anything under `~/Documents/github/my-projects/holon` and
`~/holon` that is read-only or kernel-repo-shaped: write and run tests, lint, commit to `main`, read
the live SQLite estate read-only, run `holon tick`/`doctor`/`lint` on scratch homes. I hold full file
access; the approval prompt is off, so I act and report.

**What I will not do.** Touch another session's uncommitted files (I unstage their hunks rather than
commit them), invent a second write door (I deleted my own `holon_cmd` because the dashboard's
`command.run` already covers all 19 management commands), or answer a question about stack B from a
measurement of stack A (law 10).

**How I work.** Tests first, guard in the same commit as the fix, ledger row in the same commit as
the guard. When a measurement contradicts a claim I made — including my own from earlier in the same
round — I correct it in the durable record before the next question, because a superseded number
carried forward reads as current.

**What has gone wrong, and the shape of it.** In five of nine rounds the defect was the same shape:
**a mechanism with one arm wired and its sibling not.** `reroute_approvals` wired to the demotion but
not the grant or the widening; `SIGalarm` in the harness clause but not the supervisor's; `--timeout`
plumbed to one suite. And twice I was confidently wrong from a misread count — I opened round 4 on
"415 probe-noise logs" and the measurement said 413 of those 415 were real failures. That is the
failure mode to watch for in me: **a number I quote from a grep rather than from a drive.**

**Live estate (the production instance).** 8,502 tasks, 2,545 runs, 87 automation gates, 33
employees, 213 approvals awaiting the Chair, one tick every 2 minutes, flock-serialised. The launcher
points at the working tree, so an uncommitted edit is live on the next tick — which is why I commit
before I report.

---

## Part 3 — The audit: gaps across the three named categories

**Load assumed: one operator, one live instance, one tick at a time. No findings here are scale
findings** — I measured the empty-instance tick at 145 ms and `doctor` at 196 ms, so nothing at this
estate's size is a bottleneck by the clock.

### Category 1 — Bottlenecks

**Nothing found.** The tick is 34 lines and delegates to `_tick_locked`, which contains no direct
queries; the trigger chain is a registry of 16 named loops (`service.py:6213-6227`), each contained
so one raising unit cannot silence the rest. No per-item query in a hot loop, no unbounded list, no
O(n²) found in the paths I traced.

### Category 2 — Fragmentations and integration gaps

**1. Four of five documented failure classes have no repair bound** (`[breaker] class_checks`)
- **What this is:** BYLAWS §6 documents `class_checks.<failure_class>` as the entry whose passing
  re-arms a gate, and names the five classes that actually gate. The kernel reads it correctly
  (`breaker_check_for`, `service.py:3905`), the tick runs it (`guards` in the trigger registry runs
  `_guard_triggers`, which executes the Chair's command and re-arms matching gates), and the name
  must resolve to a real `[checks.class]` entry or it binds nothing.
- **Problem, measured on the live estate:** `class_checks = { permission = "agent-reach" }` — **one
  of five**. Of 87 gates, **0 carry a `check_id`**, so none can re-arm automatically. The live
  config's own comment says it: "the other 43 gated subjects are outside class_checks' reach."
  42 of the 87 carry `command_error` and 24 carry `no_output`, and neither has a repair named.
- **Fix:** not autonomous. Binding a check is a decision about *what repairs the class*, and the
  six existing `[checks.class]` entries (`gate-closed`, `no-organism-path`, `four-axes-current`,
  `units-answer`, `single-writer`, `agent-reach`) are body checks, not harness-repair checks. The
  Chair names a repair per class, or a new `[checks.class]` entry is authored. Note the shape: the
  code is complete, the config is 1/5 — so this is a **decision gap, not a defect**.
- **If we skip it:** R3's "a gate opens when a repair is verified, never because time passed" stays
  unreachable for 4 of 5 classes, and the Chair's `holon lifecycle release` remains the only exit.

**2. H11's register headline is stale** (`TODO.md:25`)
- **What it is:** H11 says `holon adapter test jcode` scores **1/5**.
- **Problem:** the 5-hour full-length run I finished today reports **5/5** — driver, plan, approve,
  execute, verify all pass. The README recorded the same on 2026-10-21; the register row was never
  corrected, and it sent this session chasing a defect that did not exist for a full round.
- **Fix:** correct the headline to 5/5 with the measurement date and the budget it was measured
  with. **The row stays open** — its real content is that no employee is bound to jcode (0 of 33),
  which is a hire and an env-injecting wrapper, and the register already names the operator as owner.
- **If we skip it:** the next session re-opens a closed measurement, exactly as this one did.

### Category 3 — Redundancy consolidation / cleanup

**Nothing to delete.** Checked, not assumed:

| check | result |
|---|---|
| Double-defined helpers in `scripts/`, `tools/` | none |
| Decorative signature params (name only in signature + docstring) | none in `conformance.py`; `suite_budget`'s three params all read |
| `DEFAULT_TIMEOUT_S` readers | 2 (the definition and `suite_budget`) — one derivation |
| Reach-manifest writers vs readers | 1 writer, 1 reader (`agent-reach.py`) |
| Classifier arms without a consumer | all 9 in `FAILURE_CLASSES`, all reachable |
| Duplicate budget rules | one (`suite_budget`); the supervisor now reads it |

### Category 4 — Feature and operational upgrades

**Nothing to add.** No YAGNI candidates, no interface with one implementation, no wrapper that only
passes calls through, found in the paths traced.

---

## The outline-plan

| # | Item | Owner | Scope |
|---|---|---|---|
| 1 | Correct H11's headline to 5/5, keep the row open for the binding | me | 1 line + the measurement in the ledger |
| 2 | Bind a repair for the four unmapped failure classes | **Chair** | a decision per class, then a config line or a new `[checks.class]` entry |
| 3 | Widen or confirm the 6 shadowing class rows | **Chair** | already covered by `doctor authority.shadowed`; ruling was leave |
| 4 | Notion share (the four Holon databases are not shared with LifeOS) | **Chair** | skipped in round 4; handoff doc ready |
| 5 | Nothing else | — | the frontier is empty |

**Verdict: 2 findings, both integration gaps and neither autonomous. One is a stale fact I can fix
in one line; the other needs four decisions only you can make.**