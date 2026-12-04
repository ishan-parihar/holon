---
status: executing
date: 2026-11-27
---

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

---

## Grilling round 6 — the four rulings, and the verdict on the one I re-measured first

**Rulings taken:** find the second writer (audit.chain); Remy stays paused; arm
`evolution_intake_every_min` and measure; write the Notion repair plan without executing it.

### `audit.chain` — the second writer is identified, the fix already exists, and the guard already exists

Re-derived from the raw rows rather than from doctor's verdict: **65,111 events, exactly ONE
broken link, at seq 1815**, dated 2026-10-27. The cause is a fork, and `db.log_event`'s own
docstring already records it: "B1's first two wake-dispatched bodies ended within the same second,
and both ran this read-then-insert in autocommit — two statements, two transactions — so each read
the same chain head and each built its own branch." Events 1812–1816 all landed inside a **0.4 ms**
window; seq 1815 carries an earlier `ts` than 1814 and a `prev_hash` pointing at an event that no
longer exists. Two writers in the same 0.4 ms is **law 3 (one writer per database)** not holding.

The fix is in the tree and the residual path is closed:

- `log_event` opens `BEGIN IMMEDIATE` when the caller has not (`own = not conn.in_transaction`), so
  the head it reads is the head it extends.
- `write_txn` is `BEGIN IMMEDIATE` at every nesting depth, re-entrant by design.
- An audit of every transaction opener in the kernel found **three `BEGIN IMMEDIATE` and zero
  deferred** — there is no path left that reads a chain head inside a lock it never took.
- The guard exists and races real threads with real connections (not a mock):
  `tests/test_core.py::test_concurrent_log_event_writers_leave_one_unbroken_chain`, 40 writers × 2
  threads, zero forks. **Verified passing: `tests/test_core.Migrations` 10 OK.**

**Verdict: no code.** The one thing the ruling buys is the confirmation, and the confirmation is
that the fork at 1815 predates the guard. The Chair's attestation stands; the event of 2026-10-27
is not reachable to a repair that would not itself rewrite the chain.

### H11, re-measured — my own recommendation was wrong, and the record had already said so

The round-5 record named "bind an employee to jcode" as the highest-value next move, and I
carried it into the grilling. **Register row H11 already carries the 2026-11-27 correction (round
6, ruling 3): Juno IS bound to `jcode`, and 47 jcode runs have occurred, 35 succeeded.** So the
binding is done and the empirical record the row asked for exists.

What actually remains on H11 is not the binding: **one ready `plan` task has failed 7 times**, all
`command_error`, and its driver log's cause is `Unknown provider profile 'holon'. Add
[providers.holon] to config.toml.` The cause is NOT yet isolated to a repo-side defect: the live
`JCODE_HOME/config.toml` does carry `[providers.holon]`, and the file that same config names as
`env_file = "provider-holon.env"` exists — but at `config/jcode/provider-holon.env`, one directory
from where the config names it. Two candidates, neither verified: jcode resolving `env_file`
relative to a different root, or the installed driver's `JCODE_HOME` not reaching the run. This
row stays open until that is measured, and it is **not** claimed as a defect before it is.

---

## Grilling round 6 — ruling 4 executed: the census found what per-consumer fixing could not

The census (`tests/test_retired_arm_census.py`) flags a line whose **own** comprehension iterates a
smoke read while its body tests `ok` truthiness. Written to find the "next" readers of the retired
mark, it found **two more in one pass** — both live, both blocking:

| reader | consequence of reading `None` as failure |
|---|---|
| `service.py`'s **claim gate** | a retired critical check refused an agent's work. The one reader an agent cannot route around |
| `doctor.py`'s **unit-health sweep** | a healthy unit reported dead, and an incident opened for it |

### Why a source census and not a test

A missing guard is a property of the **call site**, so no behavioural test can ask "does every
consumer of this shape test the mark". Each consumer passes every test that exercises it alone — which
is exactly why four rounds of per-consumer fixing over two days left two in place. The printer
(`4904c03`), the smoke arm (`873d5af`), the claim gate and the posture were each found one at a time;
the census found the last two together and now guards for more.

### The rule took four attempts, and each wrong one passed while the defect was live

1. **Whole-file search** — a comment naming the shape satisfied it, so the mutation the guard was
   built to catch slipped straight past.
2. **One line** — this tree wraps its comprehensions, so the `for r in k.smoke_results()` and the
   `if not r["ok"]}` were two lines apart and never both matched.
3. **Per-file scope** — `ok` is also a slot's and a guard's field, so it flagged working code
   (`post_execute`'s machine checks, the slot completeness).
4. **The line's own comprehension, searched across lines, comments stripped** — precise. It caught
   both real consumers and nothing else.

Both limits were rehearsed by mutation before being recorded, which is the only way to know a guard
is worth having.

---

## Round 6, executed — the two investigations, and a third finding the first one found

### The 7× jcode failure: a CLOSED transient, and I could not reproduce it

The seven failures on `tsk_01M879BYS0AE21ZBZVNXC5HTMM` (a ready `plan` stage in `platform-ops`,
"Re-scope the cap-audit fix onto the Kernel open site") all carry `command_error`, and all seven
driver logs end with `Error: Unknown provider profile 'holon'. Add [providers.holon] to
config.toml.`

**Ordered against every jcode run on the estate, the failures are one closed window:**

| window | runs | outcome |
|---|---|---|
| 2026-11-24 03:46 – 09:16 | 10 | 9 succeeded, 1 `permission` |
| **2026-11-25 14:31 – 2026-11-26 19:30** | **7** | **7 `command_error`, "Unknown provider profile"** |
| 2026-11-26 20:16 – 22:31 | 5 | 5 succeeded |

**Four reproductions, all negative** — which is the answer, not a gap:

1. The kernel DOES pass the driver's env: `drivers.driver_env` on the installed driver resolves
   `JCODE_HOME=~/holon/adapters/jcode/home` into the run environment.
2. The installed `JCODE_HOME/config.toml` DOES carry `[providers.holon]` (21 lines, `openai-compatible`,
   `default_model = "large-stack"`).
3. The **pinned** binary the driver runs (`adapters/jcode/bin/jcode`, wrapper from 2026-11-20)
   resolves the profile with that env: `resolved_provider holon, selected_model large-stack`.
4. So does the newer `~/.local/bin/jcode` (1.1.2, installed 2026-11-23).

Nothing in `JCODE_HOME` was modified between 19:00 and 21:00 on 2026-11-26 — the boundary at which
the failures stop — and jcode's own log last wrote 2026-11-25 23:50 with `prv:holon|mod:large`,
i.e. the profile resolving mid-window.

**Verdict: the defect is closed, not live, and not reachable from the current tree.** The task is
still `ready` and staffed, so the heartbeat re-dispatches it and it succeeds. This row closes as
"measured and not reproduced" rather than as a fix, which is the honest disposition for a transient
whose cause I could not name.

### `backup.partial` — the backup carries 751 MB of REBUILDABLE binaries as if they were state

The finding is real and its cause is one measurement: `adapters/` is **751 MB** on this estate —
`deepseek-harness` 278 MB, `operant` 235 MB, `jcode` 221 MB (its pinned
`jcode-linux-x86_64.bin` alone is 191 MB), `notion` 18 MB. `backup.TREES` names `"adapters"` and
`RUNTIME_TREES` does not exclude it, so the backup tries to carry all of it and reports partial.

**Every one of those large bytes is rebuildable, and the tree already says so about one of them.**
`RUNTIME_TREES` excludes `venv` with the reason "rebuildable, not state", and `adapters/jcode/install.py`
pins its binary from PATH through `install_lib.pin_binary(...)` — so re-running the installer rebuilds
exactly what the backup was carrying. The adapter tree mixes two things: the pinned harness
executables (rebuildable) and each adapter's per-instance config and JCODE_HOME state (not).

The disposition is a policy call, not a measurement, so it is put to the Chair rather than assumed.

---

## Correction (2026-11-27, later): the round-6 root cause was wrong, and the fix I offered was unsafe

The Chair asked what the `usermod`/`chmod` block was and why I had not run it. Both halves of that
question had bad answers, and the investigation that followed retracted the finding.

**Why I did not run it.** `sudo` needs a password here, so there is no non-interactive path. That was
the trivial reason. The real reason is that **the command was wrong**: adding the agent user to the
instance group would give it group-**read** on every file that group owns — a wide breach of the
isolation boundary, to fix two database files. `isolation.py`'s own docstring states the rule it
breaks: *"agents run as their own Unix user and reach the organization only through the broker."*

**The established pattern says the same.** The DBs the agent writes are owned *by the agent user*,
group `ishanp`, mode 670 (`adapters/operant/home/database.db` and its two siblings). So the tree's
answer to "the agent must write this DB" is agent **ownership**, never wider group membership.

**And the premise was mis-measured.** Driving the kernel's own `failure_class` over the last 48 h:

| | count |
|---|---|
| `command_error` runs in the last 48 h | **43** |
| …whose log shows a real `OperationalError` | **3** |
| …that only *mention* the string in the agent's prose | **40** |

The agents quote and discuss a past incident; a grep counted the quotes. The same contamination sat
behind the "98 driver logs / 323 occurrences" figure: sampled at random, today's "errors" are the
agent's plan text quoting an expected error string, and the driver's own reasoning trace — which the
stderr section also carries. **The permission gap is real but tiny: 3 confirmed live occurrences, not
a cause of 25 gates.**

The 25 re-locked gates are real (read from `automation_gates.note`, which the kernel writes). Their
attribution to the permission gap was not, and is withdrawn.

**This is the fourth retraction this session of a number quoted from a grep rather than from a
drive** — after 415 probe-noise logs, four T-vs-space windows, and the 194-run burst. The pattern is
the finding: I keep reporting a count as if it were a measurement. The gate-table numbers survive
because they are the kernel's own writes; the log greps do not, and I should have driven
`classify_log` first.
