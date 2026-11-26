# Outline-plan — the remaining implementation gaps (2026-11-27)

Categories the Chair named: **bottlenecks, fragmentations/integration gaps; redundancy
consolidation/cleanup; feature/operational upgrades.** Continue only where a gap exists.

**Load assumed:** one operator, one live instance, one tick at a time (flock-serialised), broker
serving MCP submissions. Nothing below is a scale finding — the empty-instance tick measures 145 ms.

---

## What this round found and did

Three rulings from grilling round 5, executed in the recommended order, each measured.

> **RE-MEASURED 2026-11-27 01:45, before the next grilling round.** The tree kept moving, and four
> of this document's own figures were wrong or measured on a different population. Corrected
> before they could be handed to the Chair as current:
>
> | Claim above | Re-measured now |
> |---|---|
> | estate errors **32 → 30** | **33 errors**, 74 warnings, 116 findings |
> | unstaffed ready tasks **61 → 0** | **845** ready tasks with no assignee; doctor reports **10** `graph.unstaffed` |
> | gates **80 and falling** | **82 total, 72 gated** — it grew, it is not falling |
> | `isolation.broker_stale` cleared | **back**, one error: the restart held ~18 h |
>
> And two findings the record did not carry at all: **`audit.chain`** — event 1815 breaks the hash
> chain, re-linked, and the Chair attested it — and **`dispatch.crashed`** — one dispatch crashed in
> the last two hours. A broken hash chain is the one finding that is not a backlog item.
>
> A1's reconciliation landed in this session and has **never run on the live estate**: the ledger
> still reads 582 shortfalls, all 582 open, because `[cadence] evolution_intake_every_min` is still 0.

### Executed

| # | Ruling | Outcome |
|---|---|---|
| 1 | **Restart the broker** (stale tree, ~18 h) | `isolation.broker_stale` cleared. Estate errors **32 → 30** |
| 2 | **Activate the probation rosters** in `ops` and `community-loo` | all 7 activated. Unstaffed ready tasks **61 → 0** |
| 3 | **Release the 87 gated gates** | 87 released, 0 refused. The estate is draining: total gates now **80 and falling**, 13 probes succeeded in the last 20 min |

Rule 4 (Notion) skipped for a third time by ruling; the mirror has been dead ~14 days.

### The category audit

**Bottlenecks — none.** The tick is 34 lines and delegates; the trigger chain is a registry of 16
contained loops. No per-item query in a hot loop, no unbounded growth, no O(n²) in the traced paths.

**Fragmentation / integration gaps — two, and one is mine.**

1. **A retired check reported as a critical error. FIXED.** `run_smoke` marks a retired check
   `ok=None, retired=True`; doctor's smoke arm tested `if not r["ok"]`, so `None` read as false and
   the arm emitted `smoke.critical` — an **error** that opens an incident and reaches the Chair on
   every tick for a check the operator marked gone. The printer was fixed in `4904c03` and doctor's
   arm was never touched. This is the **fifth** instance this session of one arm wired and its mirror
   not. (`873d5af`, `tests/test_doctor_smoke.py`.)

2. **My own remediation string named a refused command. FIXED.** The `authority.shadowed` message I
   shipped in `6c1f17d` said `holon hr authority <emp> <class> <grade> <reason>` — wrong argument
   order and without the `--force` a direct write requires. Both defects are the same lesson: a reader
   that treats absence as false, and a string that names a fix that does not work. Caught by the
   pre-existing guard `test_no_remediation_names_a_command_whose_gate_would_refuse_it`.

3. **The comparison defect had a documented fix and no enforced one. FIXED.** `db.ago(seconds)` now
   exists beside `iso()`, the single copy of the storage format, with the trap named in its
   docstring. (`141f963`.)

**Redundancy / cleanup — nothing to delete.** No double-defined helpers in `scripts/` or `tools/`,
no decorative signature params, one derivation of the storage format, one manifest writer and one
reader, all 9 classifier arms in the vocabulary and reachable.

**Feature / operational upgrades — none worth adding.** No YAGNI candidates, no interface with one
implementation, no wrapper that only passes calls through.

---

## What remains open, and none of it is mine to close

| # | Item | Why it is not autonomous |
|---|---|---|
| 1 | **Remy is paused** — `freelance-agency`'s only `planner` | a pause is a deliberate stop with a required `--reason`, not a probation to activate. This is the last of the 10 `graph.unstaffed` rows |
| 2 | **Notion** — dead ~14 days | skipped three times by ruling; the handoff doc is ready |
| 3 | **`isolation.reach`** — 4 rows, one naming a path in another repository | instance config; the scrub law keeps it in `holon.toml` |
| 4 | **The 38 `command_error` / 21 `no_output` gates** that re-locked | genuine `command_error` failures on probes that dispatched. Binding more `class_checks` would not touch them — doctor's own guidance is `lifecycle release` |
| 5 | **87 → 80 gates and falling** | the drain is running; nothing to do but let it finish |

---

## The one thing I would do next, and why

**Nothing executable remains in the three named categories.** The audit's own answer is that the
remaining open items are all operator decisions or waiting work.

If the Chair wants more, the highest-value next move is **not** more audit: it is the one measurement
that would close a long-open row — binding an employee to `jcode` (H11's real content, and the row
the register has carried since 2026-10-20 with a stale 1/5 score that a 5-hour full-length run
already disproved).
---

## Grilling round 6 (2026-11-27) — the rulings

| # | ruling | note |
|---|---|---|
| 1 | **Group the 63 re-locked gates by root cause** | the release's honest yield: 23 of 87 cleared, 26 are schedule/template gates waiting on their own cadence (not defects), 12 sit on terminal work, and the rest are still dispatching — re-locked mostly on `command_error` (41) and `no_output` (9). The question is whether they share one root. |
| 2 | **Leave Remy paused** | a pause is a deliberate stop with a required reason, not a probation to activate. The last 10 `graph.unstaffed` rows stay. |
| 3 | **Bind one employee to jcode** | H11's real content. The 5 h run proved 5/5, so the seam works; the register's 1/5 headline is already corrected (`2b44143`). |
| 4 | **Write an explicit caller-census guard** | the recurring class: a mechanism whose one arm is wired and its mirror not. Five instances this session. Each arm passes every test that exercises it alone, so the defect is invisible to a per-arm test — the census must enumerate the arms. |

---

## Grilling round 6 — ruling 1 executed: the 63 re-locks have ONE root cause

Grouping the 63 re-locked gates by their latest probe run's own failure class and log:

| root cause | gates | what it is |
|---|---|---|
| **`command_error` + `OperationalError: unable to open database file`** | **25** | the agent process cannot write the instance's databases |
| `schedule:`/`template:` with no run at all | 26 | no defect — their "probe" is their own firing cadence, which has not come round |
| `result_landed` / `flush on a closed handle` | 5 | a duplicate-claim race, a different and smaller defect |
| `no_output` / `[exit] 124` | 3 | timeouts |
| `permission` on a department script | 1 | a reach problem |
| `tools_refused` / `PI_AI_ERROR: malformed server-sent` | 1 | a driver fault |
| work on terminal state | 2 | cannot clear by design |

### The one root cause, and the fix

**THE AGENT USER CANNOT WRITE THE INSTANCE'S DATABASES.** The runner isolates agent processes *as the
agent user* (isolation.py), and those processes write the work graph and memory. Measured on the live
instance: `work.db` is mode **640** `owner:group`, and `memory.db` is **670** — but the agent user is in
**no shared group with either**, so `test -w` says *not writable* for both.

- **98 driver logs carry the error, 323 times total** — every agent-side `holon` write fails.
- It re-locks **25 of 87** released gates, and it is the dominant single cause in the estate.

**The fix is two commands and needs root** (so it is the operator's, not mine):

```sh
sudo usermod -aG <instance-group> <agent-user>          # the user the isolation setup created
sudo chmod 660 <instance>/execution/runtime/work.db     # memory.db is already 670
```

The account and instance names are instance specifics and stay out of this record; both are in the
instance's own setup (`holon isolation` reports them, and they are named in `$HOLON_HOME`).

**Not a code defect.** Neither `isolation.py` nor `install.py` sets the databases' mode — the 640 is
SQLite's default under the instance's umask, and `memory.db`'s 670 was set by hand. So the setup
documented no expectation and the estate drifted into one.
