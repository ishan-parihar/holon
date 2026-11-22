---
status: proposed
date: 2026-11-23
description: "The live-instance remediation plan: a full-access audit of ~/holon found the always-on heartbeat crashing on every tick (a stale automation_gates CHECK constraint), a live isolation breach (the agent user has rwx on ~/.config/holon and can read every credential), and a backlog of instance-hygiene debt. P0 is the outage; then the breach; then hygiene. Every row names its live-measured evidence, its fix, and its done-when."
tags: [plan, instance, operational-readiness, isolation, incident, heartbeat]
---

# Outline plan — the live-instance remediation

**Status:** proposed · **Date:** 2026-11-23 · **Scope:** the live instance at `$HOLON_HOME`
(`~/holon`), **not** the kernel repo. These are findings from a full-access audit of the running
instance (the first time `holon doctor` and `holon tick` could be run against it directly), not
from reading code. Stack A only (law 10).

**Rule:** every row names its **live-measured evidence**, its **fix**, and its **done-when**.
Severity is `P0` (the always-on engine is down / a secret is exposed) → `P2` (hygiene).

**Classes.** `FIX` = a command or repair on the instance · `KERNEL` = a kernel-code change (this
repo) · `DECIDE` = the Chair's.

> ## The one-line summary
>
> **`holon tick` — the heartbeat every always-on agent depends on — is crashing on every run.**
> The cause is a single stale SQL CHECK constraint on the live `automation_gates` table: the
> kernel's migration `0037` ships `CHECK (state IN ('retrying','gated','probing'))`, but the live
> instance's table still carries the pre-edit `CHECK (state IN ('gated','probing'))`, so the first
> non-gated failure (`state='retrying'`) raises `IntegrityError` and takes the whole tick down —
> dispatch, retros, incidents, schedules, lease renewal, backup. **One bad row, whole engine
> down**, exactly the failure AGENTS.md warns about.

---

## Part 1 — P0: the heartbeat is down (fix first)

| # | evidence (live, 2026-11-23) | fix | done-when |
|---|---|---|---|
| **P0-1** | `holon --home ~/holon tick` → `IntegrityError: CHECK constraint failed: state IN ('gated','probing')`. `systemctl --user status holon-tick.service` → **failed, status=1**, crash-looping. `.clock/last_tick` frozen 8 min. `doctor`: `heartbeat.stale` ERRO, `aos.up` ERRO, `runs.expired`. | The live `automation_gates` table has `CHECK (state IN ('gated','probing'))`; migration `0037` (applied 2026-11-21, checksum `32881d1…`) **ships** `('retrying','gated','probing')` but current kernel `0037` is `b32ee9b…` — **the migration was edited after it was applied** (law 6). Repair the live table to the three-state constraint. SQLite cannot ALTER a CHECK, so rebuild: `CREATE TABLE automation_gates_new (… CHECK state IN ('retrying','gated','probing') …); INSERT INTO … SELECT * FROM automation_gates; DROP old; RENAME`. **Take a `holon backup` first.** | `holon tick` exits 0; `doctor heartbeat.stale` / `aos.up` / `runs.expired` clear; a due schedule fires. |
| **P0-2** | `code.dirty` ERRO: the heartbeat runs the **working tree** (`~/.local/bin/holon` → `…/my-projects/holon/bin/holon`, `PYTHONPATH=$ROOT`), and it has uncommitted changes. HEAD moved 3× during the audit. | **O-2 from the prior plan, now P0** — point the launcher at a committed release, or make `tick` refuse a dirty tree. A crash-looping heartbeat on a moving tree is how a half-landed change becomes the next outage (it already did once this session). | `readlink -f $(command -v holon)` → a clean, stable tree; `code.dirty` silent. |

---

## Part 2 — P0: the isolation breach (the agent can read every secret)

| # | evidence (live) | fix | done-when |
|---|---|---|---|
| **P0-3** | `getfacl ~/.config/holon` → **`user:holon-agent:rwx`** (read+write+execute on the whole secrets dir). `doctor`: 8× `isolation.secrets` ERRO — the agent can read `model.key`, `notion.token`, `classifier.key`, `classifier-cline.key`, `classifier-clef.key`, `gog.env`, `loo_reader.session`, and `capabilities/memory/memory.db`. | The isolated agent user must have **no** grant on `~/.config/holon`. Remove the agent ACL on `~/.config/holon` and re-run `holon isolation apply --force` so the deny sweep fences it; confirm the agent reaches the org only through the broker. | `getfacl ~/.config/holon` shows **no** `holon-agent` entry; `doctor isolation.secrets` silent. |
| **P0-4** | `doctor isolation.reach` ERRO: the agent **cannot read** `~/.local/bin/operant` (ACL `#effective:---` under a mask), and **cannot write** `~/holon/departments/community-loo`. A hire into that state spends budget on an unreachable tool. | `holon isolation apply --force` (the documented repair) to recompute the reach — **after** P0-3, so the secrets fence and the reach repair land together and the deny sweep does not re-grant `.config`. | `doctor isolation.reach` silent; the agent can read `operant` and write `community-loo`. |

---

## Part 3 — P1: the dispatch failures (a real kernel bug behind the symptom)

| # | evidence (live) | fix | done-when |
|---|---|---|---|
| **P1-1** | `doctor dispatch.crashed` ERRO: 2 dispatches crashed in 2h — `IntegrityError: CHECK constraint failed: state IN ('gated','probing')` (the **same** stale constraint as P0-1, in `dispatch.log` for `dsp_01M82PZNHSB2F5313DMD4M4T1Y`). | Same root cause as P0-1; P0-1's repair closes this too. **Verify** after the repair that `dispatch.crashed` clears — a *different* state value would be a second instance of the class and belongs here. | `doctor dispatch.crashed` silent over a full tick cycle. |
| **P1-2** | `doctor dispatch.dead` ERRO: **28** dispatches started and never reported (dispatcher died before claiming a run). Last `dsp_01M7Z6KTGPFARAJC294FTGZRE9`, 2026-11-21. | Likely a **consequence** of the crash-looping heartbeat (P0-1): dispatches spawned while the tick crashes cannot report. **Re-measure after P0-1**; if 28 persists on a healthy heartbeat, it is a separate dispatcher-lifetime bug (the child dies before `claim`) → KERNEL row. | `doctor dispatch.dead` does not grow on a healthy heartbeat; the 28 are explained or fixed. |

---

## Part 4 — P1: schedules wedged open (work the fleet cannot finish)

| # | evidence (live) | fix | done-when |
|---|---|---|---|
| **P1-3** | `doctor schedule.skipping` ERRO ×10: `recon-wellfound` 12 windows skipped, `recon-mercor`/`recon-linkedin`/`recon-builtin` 12 each, 6 others — all *"the previous instance is still open (schedule.nowake), so the operation is waiting on work it never finishes."* | The recon operations are wedged because the heartbeat that would advance them is down (P0-1). After P0-1 the open instances advance or are cancelled. For any that stay wedged, cancel the stale open instance (`holon task supersede`/`cancel`) so the next window can start. | `doctor schedule.skipping` silent; each recon schedule starts a window or is deliberately paused. |
| **P1-4** | `doctor graph.unstaffed` ERRO ×10: 9 `repair`-stage + 1 `plan`-stage task has **no active employee who performs that role**. | A hire or role assignment: an employee with the `repair` (and `plan`) role must exist, or the tasks are reassigned. A staffing decision — **DECIDE** (Chair) which department owns repair, then `hr hire`/`hr reassign`. | `doctor graph.unstaffed` silent. |

---

## Part 5 — P2: instance hygiene debt (the always-on smell)

| # | evidence (live) | fix | class |
|---|---|---|---|
| **H-1** | **127** orphan Chair keys in `~/.config/holon/keys/` (re-counted). Each a valid credential; accumulates per scratch-home run. | `holon --home ~/holon keys gc --apply` (moves to `keys.quarantine/`), then wire the sweep into the tick. | FIX |
| **H-2** | **8.4 GB** in `~/holon/backups` (80 entries; one 4.5 GB `manual-2026-11-21T2100-execution` + ~76 operator `.bak`/restore dirs; kernel keep=3 retention works). **6** `holon.toml.bak-*` at the instance root. | Archive the operator artifacts (`mv` into `backups/archive/`, law 3); prune the 4.5 GB manual snapshot once confirmed unneeded. | FIX |
| **H-3** | `doctor scope.stray` ×9: `.audit-tmp/ .pytest_cache/ data/ docs/ research/ scripts/ state/ tests/ venv/` at the instance root, named by nothing. `doctor stray.db`: the empty 8 KB `work.db` (the audit's W-3 check firing live). | Remove the inert stray `work.db`; declare or remove the stray dirs. `venv/ .pytest_cache/ tests/ docs/ scripts/ research/` at the instance root mean **the dev checkout was run with `HOLON_HOME=~/holon`** at some point — the deeper defect (K-3). | FIX + DECIDE |
| **H-4** | `doctor skills.export_stale`: **2394** exported skill files differ from the library. | `holon skill export` again, or let the next skill change re-export. | FIX |
| **H-5** | `doctor telegram.token` ERRO: no bot token at `$HOLON_HOME/telegram.json` → every digest send fails. | **O-4 / A-1 from the prior plan** — and the token is **also still recoverable in the instance git history** (commit `57c6fa3`, 67 bytes). Rotate at the provider, write the new token to `~/.config/holon/telegram.json` (0600), verify `doctor telegram.token` clears. History exposure is a **DECIDE** (rotate+accept vs purge). | FIX + DECIDE |
| **H-6** | `doctor notion.mirror` ERRO: failing every pass — `404 object_not_found: Could not find data_source with ID d588b86f-…`. | Re-point the Notion mirror at a live data source (the ID was deleted/renamed in Notion), or disable the mirror. | FIX |
| **H-7** | `doctor automation.duplicate` ×11 groups (29 automations): duplicate `wake <name>` at the same `*/15` clock (e.g. 6 "wake Tess", 4 each "ARC-lead"/"CAR-lead"). | Retire the redundant schedule per group (keep one) — `holon schedule` retire on the duplicates. | FIX |
| **H-8** | `doctor schedule.nowork` ×11 (live wake, no ready work); `doctor automation.mis-tiered` ×5 (`daily-apply-digest`, `feed-bridge`, `liveness`, `inbox-scanner`, `loo-events-notify` timers running `holon` commands instead of approved operations). | nowork: disarm the idle wakes or give the department work. mis-tiered: `holon operation add --cron … --lane script` per the doctor's own suggested command, approve, retire the unit. | FIX |
| **H-9** | `doctor audit.chain` ERRO: event 1815 breaks the hash chain (the known concurrency fork; the Chair attested it on event 3584, "accepted"). | Standing — the attestation is the disposition. No action unless a **new** break appears. | DECIDE (closed) |

---

## Part 6 — The sequence

```
P0-1 (fix the CHECK constraint)  ──► tick green ──► P1-2 / P1-3 clear on their own
P0-3 (fence ~/.config/holon) ──► P0-4 (isolation apply --force)      [together]
P0-2 (launcher → release)      ──► code.dirty silent; the outage cannot recur from a dirty tree

P1-1 verified ; P1-4 staffing (DECIDE) ; H-5 token (DECIDE rotate + FIX write)

H-1 keys gc + wire ; H-2 prune ; H-3 stray ; H-4 export ; H-6 notion ; H-7 dup ; H-8 nowork/mis-tiered
```

**Critical path: P0-1.** Until the `automation_gates` constraint is repaired, every always-on
agent is down — no dispatch, no schedule, no lease renewal, no backup. It is one table rebuild,
behind a `holon backup`. Everything in Parts 3–4 is downstream and may clear on its own.

---

## Part 7 — What the kernel repo should learn (so this cannot recur)

The instance is the symptom; the distribution is the cause. These are KERNEL rows:

- **K-1 — an edited applied migration must be impossible, or loud.** The live instance ran an
  edited `0037` for two days while the kernel shipped a different `0037` checksum, and **nothing
  reported it**. `doctor`'s schema check compares applied-vs-shipped *names*, not the *checksum*
  of an already-applied migration. A `doctor schema.checksum` that re-hashes every applied
  migration against the kernel's copy would have caught this the moment `0037` was edited. (Law 6
  stops an edited *tracked* migration; it does not stop one already applied to a live instance
  whose checksum was recorded before the edit.)
- **K-2 — the check must name the repair, not only the symptom.** `dispatch.crashed` said
  `CHECK constraint failed: state IN ('gated','probing')` and never named `automation_gates` or
  said the constraint was stale. The error should name the table and compare the live CHECK to
  migration `0037`.
- **K-3 — the dev checkout leaked into `~/holon`.** `venv/ tests/ docs/ scripts/ research/
  .pytest_cache/` at the instance root mean `HOLON_HOME=~/holon` was set while running the suite
  or a dev command from the checkout. The test harness already uses `tempfile`; something ran
  without it. A guard belongs where that can happen. (The W-3 `stray.db` check surfaced the tip.)

---

## Part 8 — What this plan does NOT own

- The **prior plan** (`2026-11-23-remaining-gaps-redundancy-consolidation-and-operational-upgr.md`)
  owns the **kernel + structure** gaps; this file owns the **live instance's operational state**.
  They cross-reference (O-2→P0-2, O-4→H-5) and neither re-opens the other.
- The **Chair DECIDE rows** (P1-4 staffing owner, H-5 rotate-vs-purge, H-9 audit break) — recorded
  here, not made unilaterally.
- **Anything needing a provider login** (token rotation at BotFather, the Notion data-source choice)
  — a human at the provider.

**Resume here:** P0-1. Take a backup, rebuild `automation_gates` with the three-state CHECK, run
`holon tick`, confirm the heartbeat is green. The always-on fleet is down until that one table is
fixed.