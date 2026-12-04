---
status: built
date: 2026-11-15
---

# Unified automations: one registry over every automation on the machine (design)

**2026-11-15** · design · status: proposed

## The question

Every automation today needs its own systemd unit and its own management. That is one
surface per job, three schedulers on one host, and nothing that sees all of them. The
question posed: is systemd per-automation superior, is crond the answer, or should one
Holon service own every automation on the machine?

**Answer: none of the three as posed. The answer is a federation with one registry and
one command surface — and the kernel already owns the half that matters.**

## What is measured

### Three schedulers, 117 automations, one of them dead

| Scheduler | Count | Enabled | Governed | Audited |
|---|---|---|---|---|
| Holon `schedules` (via `holon tick`) | 87 | 40 | yes — approval chain | yes — work ledger |
| systemd user timers | 27 | 27 | no | journald only |
| user crontab | 3 | — | no | log files |

**The crontab is dead letters.** `cronie` is installed on this host, its unit exists, and
it is `disabled` and `inactive`; no cron daemon process exists (`pgrep -x crond` → exit 1,
`pgrep -x cronie` → exit 1). The spool `/var/spool/cron/ishanp` was last written
2026-11-14 06:57 and holds three entries:

- `@reboot … pioneer-qf … Shared.resilience resume` — last log 2026-10-23 23:33
- `*/5 * * * * docker exec openbot … fire-routines.ts` — its log directory does not exist
- `17 * * * * docker exec openbot … cull-staged-attachments.ts`

Nothing has run them for three weeks, and nothing anywhere said so. That is not a cron
problem; it is the **ungoverned scheduler failure mode**: a scheduler nobody watches, with
jobs nobody listed, failing silently and permanently. It is the exact shape of the
fragmentation this design exists to end.

### The native side is healthy

The 40 enabled Holon schedules carry `failure_streak = 0` across the board and none has a
stalled clock (`next_run_at` is in the future for all 40). The heartbeat is live: the tick
stamp is fresh, and the 2-minute timer logs `fired N schedules` each pass.

### The kernel already has the unified surface — for work

`holon operation` is the automation primitive, and it is complete:

```
holon operation add  --title --intent --dept --cron|--on --lane --command|--steps
                     --rubric --why --deliver --workdir --task-class --risk --project
holon operation list   → lane, schedule, firings, done, failed     (61 rows today)
holon operation fire   → the event path (H7), one firing per cooldown
holon operation import → cron-jobs/*.md protocols (the legacy bridge)
```

One lane classifier, one approval chain, one isolation boundary, one ledger, one cost
account. Adding a native automation is **one command plus its approval**. That half of the
user's complaint — "creating automations is not tool-call efficient" — is already solved
for anything that is work.

### What is missing is the seam

Nothing registers a foreign unit. So:

- An agent asked "what automations run on this machine?" needs **four calls in three
  formats** (`systemctl --user list-timers`, `crontab -l`, `holon operation list`,
  `holon schedule list`), ~178 rows, and must join them by eye.
- Nothing detects a job that exists in **two** schedulers at once. The canonical case is
  this week's: `loo-events-notify` was a Holon schedule (failing ~100 times as the isolated
  agent could not open the keyring) *and* is now a systemd timer. Nothing compared them.
- Nothing detects a scheduler that is **dead** while holding jobs (cronie, above).
- Nothing detects an adopted unit whose timer has gone inactive, or a native schedule whose
  command no longer resolves — the kernel only learns that at fire time, from
  `run_script`'s `_command_resolves`.

## The decision: three tiers, by what the clock is for

The tier boundary is not "Holon vs systemd" as a preference. It is **what the clock is
for**, and each side has primitives the other does not.

### Tier 1 — the kernel's clock (native)

Anything that is **work**: community posts, HR sweeps, dispatches, reports, research,
anything with an outcome, an owner, a cost, or a rubric.

Stays on `holon tick`. Gains: the approval chain, the lane classifier, the isolation
runner, the work ledger, the dispatch ledger, `failure_streak`, backoff, the rubric judge,
delivery to the Chair, token accounting.

**Never migrate to systemd.** A systemd unit can run a script, but it cannot tell the
organization that the run failed in a way the Chair will see, cannot be graded, cannot be
isolated, and cannot be refused for want of an approver.

### Tier 2 — the system's clock (adopted)

The machine's own body: backups, disk, btrfs, memory, OOM, the browser stack, AUR, aroute,
DSH, codex state, plugin updates. These are **not work** — they have no outcome the
organization judges and no owner who signs for them.

Stays on systemd, and keeps systemd's primitives that the kernel does not have and should
not grow:

- boot ordering and `After=`/`Requires=` dependencies
- cgroups and resource limits (`MemoryMax`, `CPUQuota`, `IOWeight`)
- `Persistent=true` (a missed run fires at boot) and `AccuracySec`/`RandomizedDelaySec`
- `OnFailure=`, `StartLimitBurst`, socket activation
- per-unit journald, `systemctl status`, `systemctl show`
- **second-level granularity** — `holon tick` is a 2-minute timer; a sub-minute loop cannot
  be a Holon schedule

What changes: each adopted unit is **registered** in Holon with an owner, a department, a
purpose, and a health probe. Holon does not run it; Holon *sees* it, *reports* on it, and
can disable it (Chair-gated).

### Tier 3 — not a tier: the retired scheduler

crond does not become the substrate. It is strictly worse than systemd on this host on
every axis that matters (no boot dependency, no `Persistent=`, no cgroup cleanup — the
reason `orphan-tool-reaper` exists — no per-job resource limit, no per-unit journal), and
it is the tier that just failed silently for three weeks.

The three crontab entries are resolved explicitly, one of three ways each: **adopt** (record
it and keep systemd as its clock), **migrate** (make it a systemd unit or a native
operation), or **retire** (it is dead and nobody wants it).

## The surface: `holon automation`

One command family. Every automation on the host, one table, one call.

```
holon automation list  [--tier native|adopted] [--dept D] [--state on|off] [--json]
holon automation show  <ref>
holon automation add   …            (native — delegates to `operation add`)
holon automation adopt <unit|cronline> --purpose --dept [--owner] [--health CMD]
holon automation enable|disable <ref>
holon automation logs  <ref>
holon automation doctor
```

### `list` — one row per automation across both tiers

```
ref              tier     backend        cadence         state  owner  last        next        health
op:disk-usage    native   kernel         0 7 * * *       off    ops    2d ago      —           ok
op:inbox-scan    native   kernel         0 9,18 * * *    on     career 6h ago      3h          FAIL×6
sys:loo-events   adopted  systemd-user   */10 * * * *    on     loo    4m ago      6m          ok
sys:docker-bk    adopted  systemd-user   0 3 * * *       on     ops    6h ago      18h         ok
cron:openbot-rt  adopted  crontab(dead)  */5 * * * *     DEAD   ops    never       —           no-daemon
```

The point is not the columns. It is that **one call answers the question**, the two tiers
sort together, and the rows that need a human (`DEAD`, `FAIL×6`) are visible without
knowing which scheduler they live in.

### `doctor` — the checks nothing performs today

1. **duplicate purpose** — two automations across the tiers whose registered purpose or
   target overlap (the `loo-events-notify` class).
2. **dead scheduler holding jobs** — a crontab entry with no cron daemon, an enabled
   systemd timer whose unit is masked, a native schedule whose tick is stale.
3. **adopted unit gone inactive** — registered as `on`, actually `inactive` or `failed`.
4. **native command that will not resolve** — `_command_resolves` **ahead of the fire**,
   not at it.
5. **work living in the wrong tier** — a systemd unit whose `ExecStart` writes into
   `~/holon/**` or calls `holon` is work; it belongs in Tier 1 with an approval and a
   ledger, and `doctor` says so.

## Storage

A table, not a file. The `list` view is a **join** between native schedules and adopted
units, and `doctor` queries overlaps across both; a TOML registry would be re-parsed on
every call and could not be joined. The kernel already uses SQLite for exactly this class
of state.

Migration `0029_adopted_automations.sql`:

```sql
CREATE TABLE adopted_automations (
  id            TEXT PRIMARY KEY,
  backend       TEXT NOT NULL CHECK (backend IN ('systemd-user','systemd-system','crontab')),
  unit          TEXT NOT NULL,              -- 'loo-events-notify.timer' | the cronline, verbatim
  purpose       TEXT NOT NULL,              -- one line: why this exists, in the org's vocabulary
  dept_id       TEXT REFERENCES departments(id),
  owner         TEXT,                       -- 'chair' | 'emp:<id>' | a host role
  cadence       TEXT,                       -- derived from the unit when readable; NULL if not
  health        TEXT,                       -- a command whose exit is the health (optional)
  adopted_at    TEXT NOT NULL,
  adopted_by    TEXT NOT NULL,
  last_seen     TEXT,                       -- 'active' | 'inactive' | 'failed' | 'unknown'
  notes         TEXT,
  UNIQUE(backend, unit)
);
```

Native rows are **not** copied into this table. They already live in `schedules` and the
`list` view unions them, so there is one writer per row and no chance of the two drifting
— the failure mode the whole migration is meant to end.

## Migration plan

| Step | Change | Risk |
|---|---|---|
| 1 | `0029_adopted_automations.sql` + the `automations` module (list/show/adopt/logs) | additive, no existing path touched |
| 2 | `holon automation doctor` — the five checks, read-only | read-only |
| 3 | Adopt the 27 user timers + 3 crontab entries (one `adopt` each, purpose from `Description`) | bookkeeping |
| 4 | Resolve the crontab: adopt, migrate, or retire each of the three | the only step with a decision in it |
| 5 | Retire the duplicate: `loo-events-notify` exists as a systemd timer; confirm no Holon schedule claims it | bookkeeping |
| 6 | `doctor` reports any systemd unit that writes into `~/holon/**` as mis-tiered work | read-only |

Steps 1–2 are pure addition. Step 3 is a bulk `adopt`. Step 4 is three decisions the owner
makes. Nothing in this plan moves a running job, and nothing rewrites a live unit.

## Token and tool-call math

| Question | Today | After |
|---|---|---|
| "What automations exist here?" | 4 calls, 3 formats, ~178 rows, manual join | **1 call**, 1 format, ~90 rows, tiers sorted together |
| "Why did X not run?" | 2–3 calls (journalctl, driver.log, schedule list), and you must know which scheduler owns it | **1 call** (`show`/`logs` resolves the tier) |
| "Add a recurring job" | native: 1 call + approval · foreign: 2 files + enable + verify | **1 call** either way, and the tier is chosen for you |
| "Is anything silently broken?" | no answer exists | **1 call** (`doctor`) |

## What this deliberately does not do

- It does not make Holon a process supervisor. Adopted units keep systemd's cgroups,
  ordering and limits.
- It does not move work into systemd to "unify" it. A ledger of outcomes is not something a
  timer has.
- It does not add a fourth scheduler, an agent-side cron, or a background daemon in the
  kernel. One heartbeat, one registry, one clock per tier.
- It does not rewrite any live unit in the first three steps.
---

# v2 — after the red team (2026-11-15)

The first version was red-teamed against the code by three read-only seam audits (agent
reach, reconciliation, logging). Eight of its claims did not survive. This section is the
corrected design; the original is kept above because two of its claims were load-bearing
and wrong.

## What v1 got wrong

| v1 claim | Measured | Consequence |
|---|---|---|
| systemd's `Persistent=true` is an advantage Holon lacks | the live `holon-tick.timer` sets `Persistent=true` on a **monotonic-only** timer (`OnActiveSec`/`OnUnitActiveSec`, no `OnCalendar=`) | systemd ignores `Persistent=` without `OnCalendar=`. The flag is inert. Holon has the same non-property. |
| an adopted unit carries "a health probe" | an isolated agent's only door is the broker, which runs `cli.main` (`isolation.py:122`) — it can never run `systemctl` | if nothing else runs the probe, `last_seen` is always null and `list` lies |
| `holon automation add` creates automations | `holon operation add` already does, with lane classification and an approval chain | a second creation path over the same rows is the fragmentation the design exists to end |
| `holon automation doctor` checks the estate | `holon doctor` already owns every integrity check | two doctors, two places to look |
| the tier-2 registry needs a new table | `backup()` copies the DBs wholesale (`backup.py:214-216`); the manifest never enumerates tables | the table is fine — but v1 implied restore work that does not exist |

## The corrected surface — three verbs and a view

```
holon automation list   [--tier native|adopted] [--dept D] [--state on|off] [--json]
holon automation show   <ref>          one automation: row, next fire, last fire, last N outcomes
holon automation adopt  <unit> | --scan [--apply]   register foreign units (dry run by default)
holon automation reconcile             probe every adopted unit and write last_seen
```

**No `automation add`.** Creation is `holon operation add` (native) or `systemctl`
(foreign, then `adopt`). One creation path per tier, none duplicated.

**No `automation doctor`.** The checks are `holon doctor` ids:

| id | severity | what it catches |
|---|---|---|
| `schedule.stalled` | error | enabled, but `next_run_at` is null or more than two periods past |
| `schedule.missed` | warning | the clock was down across one or more windows (`take_due` records it) |
| `schedule.dead` | error | its command will not resolve — **pre-flight**, not at fire time |
| `schedule.plan` | error | its plan is cancelled, or has no approved output |
| `automation.duplicate` | warning | two automations across the tiers with an overlapping purpose or target |
| `automation.unseen` | warning | an adopted row whose `last_seen` is older than its own cadence |
| `automation.mis-tiered` | warning | a systemd unit whose `ExecStart` writes into `~/holon/**` or calls `holon` |

## Who writes the registry — the constraint v1 missed

An isolated agent cannot observe the host. The broker's entire capability is
`cli.main([...])`. So the registry has exactly one writer and one reader:

- **Writer: the kernel.** `holon automation reconcile` runs inside `tick()` (or an
  owner-side timer). It shells out to `systemctl show` / `is-active` **as the kernel's
  user**, which can read the owner's user units, and writes `last_seen` into each row.
- **Reader: everyone.** An agent reads the cached row through `automation list`, which is
  `actor="any"` + `mutates=False` and is therefore agent-reachable automatically
  (`mcp.py:52-63` derives reach from the actor class — no extra wiring).

A row whose `last_seen` is older than its cadence is `automation.unseen`. That is the
honest signal: the registry does not claim to know what it has not observed.

## The recon contract

`take_due` advances `next_run_at` **before** any firing, inside the claiming transaction
(`schedules.py:329-334`). Three consequences the design must own:

1. **A missed window is lost.** A clock down for three days fires a daily job once, from
   `now`, and jumps to the next window. Nothing records the two that vanished, and
   `last_run_at` is set to `now` — so the registry cannot tell an on-time fire from a late
   one. Fix: `take_due` counts the windows it skipped and writes a `missed` event.
2. **A crash mid-tick loses the tick's due set.** The advance is committed; the firing is
   not. The wake branch is guarded; the recurring branch (`_fire_recurring`, unguarded,
   `service.py:2904-2906`) is not, and `cmd_tick` has no `except`. One bad recurring row
   aborts the heartbeat for every later schedule.
3. **The heartbeat stamp is not a per-unit fact.** `.clock/last_tick` has two writers (the
   kernel's tick and the gateway's clock organ). It proves *some* clock ticked. Each row
   therefore records `last_fired_by`, so "the tick is alive" is never read as "this unit
   ran".

## The debug contract — one read order

```
holon automation show <ref>     → the row, next fire, last fire, last 5 outcomes
holon run log <run_id>          → the run's log, head and tail, elision named
holon events --id <ref>         → the per-automation audit trail (already exists)
```

`run log` is the missing verb. `run show` returns the row and never opens `log_path`
(`cli.py:918-924`); no command in the registry reads a run's output. An agent debugging a
failure today has to read `log_path` out of `run show` and then guess a filesystem read —
which, inside the isolation boundary, it cannot do.

Two evidence defects block the debug contract:

- `_close_run` throws the evidence away: `cls, _evidence = failure.classify_log(...)`
  (`work.py:593`). Only the class persists, so once `log_path` stops resolving the class is
  unverifiable. Fix: persist `failure_evidence`.
- The deadline kill overwrites stderr with the timeout message
  (`drivers.py:373-374`), discarding the harness's own last words for exactly the
  `deadline` and `no_output` classes that need them.

And the log destination depends on the tier, so the row carries it:

| tier | log | reader |
|---|---|---|
| native, body | `runtime/runs/<id>/driver.log` (full) | `run log` |
| native, script | same path, full; `results.documentation` is head+tail | `run log` |
| native, spawn | `runtime/dispatch.log` (one line per dispatch + the child's stdout) | `run log` |
| adopted, systemd | journald | `journalctl --user -u <unit>` |

The kernel never reads journald today (zero call sites). `automation show` therefore
**names** the journald command rather than pretending to read it — a registry that claimed
a health it cannot observe is the v1 mistake repeated.

## The adoption contract — one call, not thirty

`automation adopt --scan` enumerates every user timer and crontab entry in one call and
proposes a row per unit (dry run). `--apply` writes them. Thirty units cost two calls, not
thirty.

A row's identity is `(backend, unit)`. For a crontab entry the unit is not a name, so the
key is the parsed `(schedule, command)` pair — a cronline edit is a new automation, not a
silent overwrite of the old one's history.

## What v2 still does not do

- It does not make the kernel read journald. Tier-2 logs stay one hop outside.
- It does not back-fill missed fires. A missed window is recorded, not replayed.
- It does not give the agent a way to change a foreign unit's schedule. `adopt` records;
  `enable`/`disable` on an adopted row is a Chair action, because the agent cannot reach
  `systemctl`.

---

# As built — what the surface actually became

The v2 section names `holon automation list|show|adopt|reconcile`. Five more verbs exist, each
because the four could not do the job alone.

| Verb | Why it exists beyond v2 |
|---|---|
| `automation scan` | `adopt` needs a unit name, and nothing enumerated what to adopt. A dry run, because a purpose is a human's sentence (the unit's own `Description=` is the cheapest honest one). |
| `automation retire` | `adopt` had no inverse, so a mistaken row was permanent and only a hand edit of the store could undo it — the thing the registry exists to end. |
| `schedule command` | `schedule.dead` says "fix the command or disable the row", and the CLI could only do the second: the command lives in the approved plan's OUTPUT body and nothing rewrote an output. Three enabled schedules kept firing at scripts that had already moved into `~/holon/departments/`. |
| `schedule show` (extended) | It returned `command: None` and `workdir: None` on a schedule whose whole problem was a command — a read that omits the thing the question is about answers a different question. |
| `events --id` | Already existed; the debug contract needed no new verb. |

## Tier 3, retired

`cronie` is installed on this host and **disabled** — no cron daemon runs, so the three crontab
entries were dead letters (the openbot routine log empty since 2026-11-12, the pioneer-qf resume
last logged 2026-10-23). They are now adopted rows whose `last_seen` is `DEAD (no cron daemon)`,
which is the honest answer: the registry does not run them, and it says why they do not run.

## What the checks found once they could read

- `automation.mis-tiered` read the `.timer` file, where `ExecStart` never appears. Fixed to read the
  service unit. It now reports one real case: `loo-events-notify.timer` is a department job running
  outside the kernel's ledger. Left for the operator — moving it changes a live community system.
- The heartbeat is exempt. `holon-tick.timer` runs `holon tick`, which is what fires every other
  schedule; putting the clock inside the thing it drives is not a tier error, it is the design.
- `automation.duplicate` spans the tiers now, and reports 5 real duplicates: 4 copies of
  `company-kb-regrade` (one enabled, three disabled), 2 `reddit job-lead scan`, 2 `daily quotes`,
  2 `wake uma`, 2 `wake tess`.
