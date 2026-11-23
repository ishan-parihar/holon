---
status: executing
date: 2026-11-23
description: One execution order over every open gap / redundancy / upgrade row, sequenced into waves. Indexes the owners that already hold each finding and flags the few Hydrogen surfaced with no owner.
tags: [outline, execution-order, gaps, redundancy, upgrades, hydrogen]
---

# Outline plan — the consolidated execution order

This is **not a re-derivation** of what is wrong. Three records already own the findings, and law 1
(one owner per question) forbids a fourth. This file is the **execution order over them**: it
sequences every still-open row into waves, names each row's owning record and section, marks the
locus (kernel / installer / verify / Chair), and gives the acceptance that closes it.

The owners, and what each holds:

| owner | holds |
|---|---|
| `docs/design/2026-11-23-live-instance-remediation-the-heartbeat-outage-the-isolation.md` | the live P0/P1/P2 rows (P0-1..P0-4, P1-1..P1-4, H-*) and the kernel lessons K-1..K-3 |
| `docs/design/2026-11-23-remaining-gaps-redundancy-consolidation-and-operational-upgr.md` | the gated rows (A-*, W-*, C-*, O-*, E-*); W-3 and W-5/M3 are already executed there |
| `research/audits/context-pack-2026-11-23-aos-agentic-experience/RESPONSE.md` | Hydrogen's 11 findings (B-*, R-*, FR-*, IG-*) + the ranked top-5 |

**What this plan adds that the owners do not already hold.** Hydrogen's round confirms and
*elevates* most rows (it re-derives P0-1 as FR-1, P0-3/P0-4 as IG-1, K-1 as its #1 upgrade). Four
of its findings have **no owner yet** and are minted here as **N-1..N-4** (Part 2). Everything else
is a cross-reference.

---

## Part 1 — The disposition of every open row

### Already owned — sequence, do not re-open

| row | class · sev | owner § | locus | closes when |
|---|---|---|---|---|
| P0-1 rebuild `automation_gates` 3-state CHECK | bottleneck · P0 | live-remediation P0-1 | operate + kernel K-1 | `holon tick` exits 0; `heartbeat.stale`/`aos.up`/`runs.expired` clear; a due schedule fires |
| P0-3 fence `~/.config/holon` agent ACL | integ-gap · P0 | live-remediation P0-3 (=IG-1) | operate | `getfacl ~/.config/holon` shows no `holon-agent`; `isolation.secrets` silent |
| P0-4 `isolation apply --force` (reach) | integ-gap · P0 | live-remediation P0-4 (=IG-1) | operate | `isolation.reach` silent; agent reads `operant`, writes `community-loo` |
| P0-2 launcher → release / refuse dirty tree | integ-gap · P0 | live-remediation P0-2 (=O-2, =IG-2, =B-1 part) | operate + kernel | `readlink -f $(command -v holon)` → a clean stable tree; `code.dirty` silent |
| P1-1 verify `dispatch.crashed` clears | bottleneck · P1 | live-remediation P1-1 | verify | silent over a full tick cycle after P0-1 |
| P1-2 `dispatch.dead` ×28 | integ-gap · P1 | live-remediation P1-2 (=IG-3 pre-claim) | verify→kernel | **reaped** — IG-3's `_reap_dead_dispatches` closed all 28 live dead dispatches as `crashed`; `doctor dispatch.dead` now 0 (see the IG-3 row) |
| P1-3 `schedule.skipping` ×10 | bottleneck · P1 | live-remediation P1-3 | operate | silent; each recon window starts or is paused |
| P1-4 `graph.unstaffed` ×10 (repair/plan) | bottleneck · P1 | live-remediation P1-4 (=B-5) | **Chair DECIDE** then operate | `graph.unstaffed` silent |
| K-1 doctor verifies applied-migration SHA-256 + DDL parity | integ-gap · P0 | live-remediation K-1 (=FR-1, =Hydrogen #1) | kernel + self-verify | doctor & tick startup fail loud on a mismatched migration/CHECK |
| K-2 error names the repair not the symptom | upgrade · P1 | live-remediation K-2 (=B-1 watchdog part) | kernel | the next `dispatch.crashed` names the table and the fix |
| K-3 refuse `HOLON_HOME` inside a kernel checkout | integ-gap · P1 | live-remediation K-3 (=IG-2 part, =R-4) | kernel | tick/broker startup fails on a repo-shaped home |
| A-1/O-4 rotate Telegram token | redundancy · P0 | remaining-gaps A-1, O-4 (=R-2 part) | **Chair DECIDE** + operate | `telegram.token` silent; old token dead at provider |
| A-2/W-2 exclude kernel `.git` from agent reach | integ-gap · P1 | remaining-gaps A-2, W-2 (=IG-1 part) | **Chair DECIDE** + kernel | agent uid gets the tree, EACCES on `.git` |
| A-3/W-1 scrub law single-repo enforcement or retirement | fragmentation · P1 | remaining-gaps A-3, W-1 (=FR-1 part) | **Chair DECIDE** + kernel | `lint --strict` reports the 186 honestly (0 by scrub or 0 by repeal) + a guard |
| A-4 the standing Chair decisions (H22/H20/H3/H6/H2/M5) | decide · — | remaining-gaps A-4; register | **Chair** | each decided in its own register row |
| O-1 `keys gc` + wire into heartbeat | redundancy · P1 | remaining-gaps O-1 (=R-4 part) | operate + kernel | 127 orphans collected; a recurring trigger calls `keys gc` |
| O-3 prune operator backup artifacts (8.4 GB) | redundancy · P2 | remaining-gaps O-3, C-2 | operate | `backups/` back to kernel-managed + one archive; free confirmed |
| W-4 / B5 `holon onboard` + genesis blueprints | fragmentation · P1 | remaining-gaps W-4 (=FR-2) | kernel | scratch-home end-to-end green; re-run adds no rows (gated on A-4) |
| E-2 scrub triage (if A-3 = re-justify) | author · P1 | remaining-gaps E-2 | **Chair author** | the 186 triaged move-vs-freeze |

### Already done this session — not re-opened

- **W-3** stray-DB doctor check — `ec76dee`, mutation-verified.
- **W-5 / M3** dream evidence-scrub + the three guards — `ec76dee`, register M3 closed.

---

## Part 2 — The four new rows Hydrogen surfaced with no owner (minted here)

These are genuinely new structural findings. Each is a kernel/installer change that the live rows
address only as a symptom; they are the "so it cannot recur for anyone" layer the user asked for.

| id | class · sev | finding (Hydrogen) | the upgrade | locus | closes when (falsifier) |
|---|---|---|---|---|---|
| **N-1** | bottleneck · P0 | **B-1 — the tick loop has no per-phase fault boundary, and doctor's self-heal is a dead letter when the failure kills tick itself.** One bad row aborts lease renewal, dispatch, retros, backup. | Wrap each tick phase and each task/schedule item in its own savepoint/catch: log row+traceback, emit degraded state, continue. Add a tiny **independent watchdog unit** on `.clock/last_tick` age + tick exit code so a dead tick pages the Chair from outside tick. | kernel + installer | Injecting an `IntegrityError` into one `automation_gates` row still lets lease renewal, dispatch, backups, and `.clock/last_tick` update; the watchdog fires on a frozen clock |
| **N-2** | bottleneck · P0 | **B-2 — every role runs under one Unix user, so separation of duties is not real.** A compromised executor reads a concurrent verifier's `HOLON_RUN_TOKEN` from `runs/<id>/brief.json` (and `/proc/<pid>/environ` for dept secrets) and self-verifies. | Partition the runner into ≥2 OS accounts (observe/verify vs act), or per-run transient UID; deliver `HOLON_RUN_TOKEN` over an inherited FD, not a disk `brief.json`. | installer + kernel | A process under the act account cannot read a verifier's run token or another dept's `[secrets.dept.<slug>]` env |
| **N-3** | bottleneck · P0 | **B-3 — a fresh install defaults to unisolated and `holon doctor` exits 0 anyway; doctor also opens the DB read-write and dies on a locked/forensic instance.** | Doctor opens SQLite strictly `?mode=ro` (no Kernel write side-effects); default `holon doctor` returns non-zero (UNISOLATED / UNSTAFFED) unless isolation is active and ≥1 runnable dept/employee exists (`--allow-empty`/`--allow-unisolated` for scratch tests only). | kernel + self-verify | On a fresh unisolated instance `holon doctor` exits non-zero; doctor succeeds against a `?mode=ro`-only DB |
| **N-4** | integ-gap · P0 | **IG-2 — `[checks]`, guard regressions, and script ops run in the kernel/Chair process on agent-edited workdir when isolation is off (the fresh-install default), so an AI executor gets code execution as the Chair user.** | Require `post_execute [checks]`, script ops, and agent guard commands to run **exclusively via runner (agent_user)**, failing closed when isolation is off unless `--allow-unisolated-exec`; observe posture enforced by an OS-level read-only mount in runner, not post-run hashing (also closes FR-3). | kernel | A `[checks]`/guard/observe process cannot read `~/.config/holon/keys/*.chair` or mutate a `[scope]` root outside `runs/<id>/result.json` |

---

## Part 3 — The waves (dependency-ordered)

A row is in a wave only when everything it depends on is in an earlier wave. `[Chair]` marks a
decision no agent may make; `[op]` an operate command; `[kernel]` a code change (tests-first, law 9).

### Wave 0 — Chair decisions that gate the most (minutes each, do first)
- **A-1 / O-4** rotate the Telegram token `[Chair decided the posture; op confirms]`.
- **A-3** the scrub-law ruling (re-justify vs retire) — gates W-1 and E-2.
- **A-2** the `.git` reach posture — gates W-2.
- **P1-4** which department owns `repair` — gates the staffing fix.
- **A-4** the standing decisions (H22/H20/H3/H6/H2/M5) — gate W-4 and the register.

### Wave 1 — Stabilise the live instance (the critical path; mostly `[op]`)
1. **P0-1** rebuild `automation_gates` (take a `holon backup` first) → tick green.
2. **P0-3** then **P0-4** — fence `.config`, then `isolation apply --force` (together, in that order).
3. **P0-2 / O-2** point the launcher at a release (or refuse a dirty tree).
4. **O-1** `keys gc` + wire it; **O-3** prune backups — independent, do alongside.
5. Verify **P1-1 / P1-2 / P1-3** clear on the now-healthy heartbeat; supersede any recon window that stays wedged.

### Wave 2 — The structural kernel upgrades (the "cannot recur for anyone" layer)
- **K-1 / N-3** doctor true-green + applied-migration SHA-256/DDL parity + `?mode=ro` (Hydrogen's #1 and #4).
- **N-1** per-phase tick fault boundary + external `.clock` watchdog.
- **N-4** `[checks]`/guard/script-ops forced through runner + OS-level observe read-only.
- **K-3** refuse a repo-shaped `HOLON_HOME`; **IG-3** broker/runner code-SHA handshake + pre-claim dispatch reaper.
- **N-2** split the runner UIDs (observe vs act) + token-over-FD — the largest single change; schedule deliberately.

### Wave 3 — Consolidation & hygiene (independent, bounded)
- **W-1** scrub-law implementation (per A-3); **E-2** scrub triage if re-justify.
- **R-1** idempotent `operation add` + one canonical tick timer with `flock` — **done, verified** (both halves already implemented; idempotency now pinned by a direct guard; see EXECUTION RECORD).
- **R-2** single secret/token resolver — **consolidation half done** (`core/env.py`, see EXECUTION RECORD); the ambient-override *removal* remains a Chair DECIDE (Part 5).
- **W-4 / B5** `holon onboard` (only after A-4) — the fresh-install one-command sequencer that makes Waves 1–2 repeatable.

---

## Part 4 — Critical path and what to do first

1. **P0-1** is the load-bearing row — until the `automation_gates` constraint is repaired, every
   always-on duty is down. One `holon backup`, one table rebuild, tick green.
2. **P0-3 → P0-4** closes the live secret exposure; order matters (fence then re-reach).
3. **A-1 / O-4** is the most time-sensitive (a live credential in local git history).
4. Then Wave 2's **K-1 + N-3 + N-1**, because together they are the "a fresh install can never
   silently crash-loop or false-green again" guarantee the user asked for — and Hydrogen ranked
   K-1 its #1 upgrade for exactly this reason (blast 5 × likelihood 4.5 ÷ effort 1).

**What this plan does NOT own (referenced, not re-opened):** the H22/H20/H3/H6/H2/M5 Chair decisions
(their own register rows); the scrub triage's content (E-2); and every row already executed this
session (W-3, W-5/M3). Law 10: a statement about stack B is never evidence about stack A — none of
these rows crosses that boundary.

## Resume here
Wave 0 decisions, then **P0-1**. The sequence and acceptance per row are in Part 1; the four new
structural rows are in Part 2; the dependency order is Part 3.

---

## Part 5 — The Chair-decision queue (surfaced; no agent may decide these)

Each row is a genuine decision reserved to the Chair (the operator). An agent can prepare, verify,
and recommend — never rule. Recorded here as the actionable queue; evidence re-verified 2026-11-23.

| id | decision | why it is yours, not mine | evidence (current) | my recommendation |
|---|---|---|---|---|
| **A-1 / O-4** | **Rotate the Telegram bot token**, and decide the history posture (rotate + accept local-only history, or rotate + purge) | It is a live credential; only you can rotate it at the provider and decide whether local history must be purged | `git show 57c6fa3:telegram.json` still returns the token; the instance `.git` is **local-only (no remote)**, so exposure is bounded to this machine | **Do this soon.** Rotate at BotFather, move the new token to `~/.config/holon/telegram.json` (0600, already the pattern), accept the local-only history (low risk) unless this repo is ever pushed |
| **A-3** | **The scrub law's replacement or retirement** — re-justify enforcement for a single public repo, or formally retire it and move operator context to `$HOLON_HOME/config/operator-context.md` | It is a law change (who may not commit what); the two-repo model was folded in 2026-10-27 and `is_overlay()` now detects by markers that no longer exist | 65 `scrub.*` warnings on the tree, none enforceable; the personal/global boundary is convention-only | Decide the policy; I will then either make `scrub.*` fire on new/uncommitted + non-dated files, or delete the pack and its guard together |
| **A-2** | **The agent's read-reach into the kernel `.git`** — keep (agents read law/skills) but exclude `.git`, or accept the wider grant knowingly | It sets what an isolated agent body can read; a security posture call | `[isolation] reads` names the universal checkout; the kernel `.git` rides with it, so every body can read all kernel history | Exclude `.git` from the read-reach (one function, `isolation.reach`); keep the working tree |
| **P1-4** | **Which department owns `repair`** — hire/assign an employee with the `repair` (and `plan`) role, or reassign the tasks | A staffing/org-structure decision | `doctor graph.unstaffed`: **24** open `repair`-stage tasks have no active employee who performs that role | Name the owning department; I will `hr hire`/`hr reassign` to clear `graph.unstaffed` |
| **A-4** | **The standing register decisions** — H22 (browser-charter vs manifest), H20 (supervisor shell / browser-children uid), H3/H6/H2/M5 (holarchic config, Notion surfaces, runtime tool-index, dream authority matrix) | Each is the Chair's by the register's own owner note (see `TODO.md`); referenced here, not re-opened | `TODO.md` register, 9 open rows | Decide each in its own register row; several gate kernel work (H3 holarchic config, H6 Notion surfaces) |
| ~~R-1 key~~ | **RESOLVED — no ruling needed.** R-1's idempotency lives at `work.propose` (idempotent by title while pending), not in a `schedules` unique key; two `add_operation` calls with the same title already return one task (proven live + guarded). The duplicate-wake class is killed by the tick `flock`. See the R-1 EXECUTION RECORD row. | — | — | — |
| **R-2** | **The `HOLON_CHAIR_KEY` ambient-env override** — remove it (defence in depth: no env override of the key file), or keep it (documented, tested, guarded facility) | It is a security-posture trade-off; the override is load-bearing for some operator workflows | Not exploitable on the live instance (units set only `HOLON_HOME`/`PATH`); `test_security.py:51` pins a wrong env value failing auth | Keep it (it is guarded and useful for scratch/automation), OR I remove it and update the test — your call |
| **IG-1** | **Relocate the loo lane's `loo.env` out of the secrets directory** (`~/.config/holon`), then drop `.config/holon` from that department's write roots | It changes where a department's credential lives; an org-layout decision | `community-loo` lists `~/.config/holon` as a write root so its lane can write `loo.env`; that dir is the secrets store. Live exposure already closed (`isolation.secrets = 0`) | Move `loo.env` to the department tree, then I drop the root — makes the P0-3 fence durable across `isolation apply` |
| **O-3** | **Prune the 6.1 GB of deliberate operator backup snapshots** under `~/holon/backups` (85 unmanaged entries) | They are **your** snapshots (`manual-2026-11-21T2100-execution` = 4.5 GB, `manual-2026-11-16*`, `post-tombstone`, …), not kernel junk; deleting them is irreversible | `backup.unmanaged()` reports 6.1 GB / 85 entries; the kernel auto-prunes only its own managed backups | Name which snapshots to drop; I will not delete your recovery points on my own judgment |

**What is NOT in this queue** (so it is clear what an agent *did* close): P0-1, P0-3, P0-4, O-1,
N-1, K-1, K-3, N-3, N-4, IG-3, P1-2 — all landed and verified (see the EXECUTION RECORD below).
N-2 (split the agent's Unix uid into observe/act) is the one large **autonomous** item left; it is
not a Chair decision, but it is a deliberate multi-step change I will scope rather than rush.
---

## EXECUTION RECORD — 2026-11-23 (Wave 1 stabilisation + four Wave-2 kernel guards)

Executed against the live instance (`~/holon`) and the kernel working tree. Each row verified
against its acceptance; the kernel rows are tests-first (law 9) and mutation-verified.

### Wave 1 — the live instance, stabilised

| row | status | evidence |
|---|---|---|
| **P0-1** `automation_gates` rebuild | **done** | `holon backup --to ~/holon-backups/pre-p0-1-…` (27,895 files) → stopped the crash-looping timer → rebuilt the table to the three-state CHECK (`retrying/gated/probing`) in one transaction → `holon tick` **exits 0** (swept 1 expired lease, 9 triggers, fired 75 schedules) → `.clock/last_tick` fresh (05:28) → timer re-enabled and active. The `heartbeat.stale`/`aos.up`/`runs.expired` doctor errors cleared. |
| **P0-3** fence `~/.config/holon` | **done** | stripped the `holon-agent` ACL (access + default) on `~/.config/holon` and on `capabilities/memory/memory.db`; the agent user gets `Permission denied` on `model.key`. `isolation.secrets` went from 137 findings to **0**. |
| **P0-4** `isolation apply --force` | **done** | recompute reach after the fence (442/455 applied, 13 refused on other-owned paths — expected). `isolation.reach` for `operant` and `community-loo` cleared. Residual: `.config/holon` is still listed in the kernel's write-reach derivation, so fencing it trips one `isolation.reach` — this is the **IG-1 kernel reach-derivation bug** (remove `.config` from the reach set), a Wave-2 code fix, not an operate gap. |
| **O-1** `keys gc` | **done** | 127 orphan chair keys → `holon keys gc --apply` collected 126, kept 1 live. The "wire into the heartbeat" half is landed (2026-11-23): `_keys_gc` mirrors `_backup` — gates on `[healing] keys_gc_every_h` (default 0/off), stamps `keys_gc_ts`, and when due runs `keys.plan` + `keys.apply(force=False)` (quarantine, never unlink), so the live instance can no longer accumulate orphans. Guard: `tests/test_keys_gc_sweep.py` (3 tests: sweep-when-due / no-op-before-interval / off-when-0), mutation-verified; the `triggers()` docstring count updated to sixteen (the loop-count test passes on the real derivation). |
| **P0-1 reconcile** | **done** | K-1 (below) surfaced that the recorded checksum of `work/0037` and `memory/0007` still drifted from the shipped files even though both live tables already matched the shipped shape. Re-stamped both recorded checksums to the shipped file; K-1 is now silent on the live instance. |

Not done this round (operate / Chair): **P0-2** launcher→release (the durable fix is the K-3
kernel guard), **O-3** prune the 8.4 GB backup artifacts, and the **Chair DECIDE rows**
(A-1/A-3/A-2/P1-4/A-4). `dispatch.crashed ×2` are the historical pre-repair crashes and age out
of the 2-hour window; the post-repair tick produced none.

### Wave 2 — kernel upgrades landed (tests-first, mutation-verified)

| row | status | evidence |
|---|---|---|
| **N-1** tick housekeeping fault boundary | **done** | `_tick_locked` ran `sweep_leases` / `breaker.revert_stale_probes` / `sweep_orphans` BEFORE the fault-isolated `triggers()` chain, unguarded — the exact path that took the fleet down for two days. Wrapped all three in a `_housekeep()` boundary that contains the raise, records it in a new `degraded` list on the tick report, and opens an incident (never a silent `pass`). Guard: `tests/test_tick_fault_isolation.py` (4 tests) — red before, green after; mutation-verified (re-raising turns it red). Breaker + tick_lock suites still green (190 tests). |
| **N-1** out-of-tick watchdog (watchdog half) | **done** | The fault boundary above contains a raise WITHIN a tick, but the one instrument that could name a DEAD clock (`heartbeat.stale` / `_doctor`) ran INSIDE the tick, so a wedged or crash-looping `holon tick` reached nobody — the 568-minute silence of 2026-10-31 and the 2026-11-23 outage. Factored the staleness rule into one shared `doctor.heartbeat_age_minutes()` (used by both the doctor check and the watchdog, so they cannot disagree), added `Kernel.watchdog()` (opens the incident directly when the clock is stale/unreadable, de-duped by `_incident`), a `holon watchdog` CLI command, and `adapters/systemd/holon-watchdog.{service,timer}` (a 5-min timer independent of the tick). install.py writes+starts them with `--heartbeat`; COMMANDS.md regenerated, FAMILY_ORDER extended. Guard: `tests/test_watchdog.py` (5 tests: fresh-silent / stale-opens / dedupe / absent-silent / unreadable-opens), mutation-verified. Verified live: silent on the healthy clock. |
| **K-1** doctor migration-checksum parity | **done** | The checksum comparison lived only in `holon lint`, which cannot see `$HOLON_HOME`, so an edited applied migration crash-looped the live tick while doctor reported the schema clean. Factored the rule into one shared `db.edited_applied_migrations()` and wired it into `doctor` against both live databases (`schema.migration` error). Guard: `tests/test_doctor_migration_checksum.py` (6 tests), mutation-verified. **Proved itself on the live instance immediately** — it caught a second edited migration (`memory/0007`) I had not found, which I then reconciled. |
| **K-3** refuse a repo-shaped `HOLON_HOME` | **done** | A dev checkout run with `HOLON_HOME=~/holon` wrote venv/tests/docs/scripts/research + a stray work.db at the instance root (nine stray dirs, live). Added `paths.looks_like_kernel_checkout()` (package + migrations + a packaging file — precise enough not to fire on an instance that is merely its own git repo) and a `doctor security.home` error. Guard: `tests/test_home_not_checkout.py` (5 tests, both directions). Verified live: silent on `~/holon` (an instance), fires on the kernel checkout. |
| **N-3** doctor opens read-only | **done** | `holon doctor` opened the Kernel read-write: on construction it ran `migrate` (wrote stamps into the probed instance, left a `-wal`), and it died on a locked/forensic DB with "attempt to write a readonly database" after the answer was computed. Added a `readonly=True` field to the `Command` registry, marked `doctor` with it, and made the dispatch builder force the read-only door (`ro = --mode ro or cmd.readonly`). Guard: `tests/test_doctor_read_only.py` (3 tests), mutation-verified. True-green was already satisfied — doctor already rates absent isolation and an unstaffed graph an error and exits 1. |
| **N-4** checks never run as the Chair unisolated | **done** | `run_checks` executes `[checks]` commands in an agent-authored workdir; `_exec` already routed them through the runner WHEN isolation exists, but its fallback ran them as a plain subprocess of the kernel (the Chair user). On the fresh-install default (no boundary) that is AI-influenced code running with Chair privileges — IG-2. Added a refusal at the top of `run_checks`: with no isolation and no `[healing] allow_unisolated_exec`, it raises by name. The two scratch-home fixtures (`MINIMAL` in helpers, `Loops` in test_loops) declare the override so legitimate unisolated tests keep working; production defaults to refuse. Guard: `tests/test_unisolated_exec_refusal.py` (2 tests), mutation-verified; the full checks-touching regression is green (227 tests: checks/lanes/loops/balance/bridge). |
| **IG-3** pre-claim dispatch reaper | **done** | The heartbeat writes a dispatch row before it spawns the child, so a child that dies on the way to `claim` (OOM, SIGKILL, an interpreter crash) left a `finished_at IS NULL` row forever — `doctor dispatch.dead` COUNTED them but nothing CLOSED them, so the count only grew (the live instance carried 28) and any schedule slot a dead dispatch wedged stayed wedged. Added `_reap_dead_dispatches` to the tick's fault-isolated pre-chain: it closes each dead dispatch as `crashed` through the SAME `record_dispatch` path a death-report uses (closed vocabulary, breaker fed, schedule subject). Guard: `tests/test_dispatch_reaper.py` (3 tests: reap-and-close / leave-recent / leave-finished), mutation-verified. **Proved live:** reaped all 28 live dead dispatches → `dispatch.dead` now 0. |
| **IG-3** code-SHA handshake (broker/runner) | **already satisfied — verified live** | The handshake already exists and is well-built: `isolation.code_fingerprint()` is frozen at IMPORT (so a post-start edit cannot fool it — the docstring records that exact trap), `broker_code_version()` asks the running broker its digest, and `doctor` compares the two and raises `isolation.broker_stale` on a mismatch. The live instance proved it: the running broker's digest (`5a032e3c…`, 75 files) differed from the edited tree (`e3f4108d…`) because this session changed the kernel across rounds — doctor caught it. Acted on it: `systemctl --user restart holon-broker`, after which `isolation.broker_stale` cleared (the broker reloaded the current tree, so all the session's kernel guards are now live through it). No code change needed; the mechanism works. |
| **R-2** single secret resolver | **done (consolidation half)** | `HOLON_RUN_TOKEN` was read independently in three modules (security.`principal`, isolation.`forward`, mcp.`_run_stage`) and `HOLON_KEY` in two — the "two readers of one value" fragmentation, where a rule change is a five-site hunt and the forgotten site breaks silently at the wrong layer. Added `holon/core/env.py` with one resolver per credential (`env_run_token`/`env_employee_key`/`env_broker_address`; explicit arg wins over ambient, value trimmed, empty=absent) and pointed every site at it. The `drivers.py` deny-list (which must name the literal to strip it) stays. Guard: `tests/test_single_secret_resolver.py` (6 tests incl. source-level delegation checks), mutation-verified; security+isolation regression green (74 tests). **Not** the `HOLON_CHAIR_KEY` ambient-override removal — that remains a Chair DECIDE (documented/tested/guarded, not exploitable live). |
| **R-1** idempotent `operation add` + single tick timer | **done, verified** | Both halves already exist; on fresh audit (tracing, not reading claims) I confirmed them rather than re-implementing. (1) The single-timer/flock half: `tick()` takes `flock(LOCK_EX\|LOCK_NB)` on `.tick.lock` and returns `{"busy": True}` on contention (service.py:3885-3902), and `test_the_tick_is_idempotent` proves two ticks fire once. (2) The idempotent-add half: `add_operation` routes through `work.propose`, which is *"idempotent by title while one is pending"* — proven live: two `add_operation` calls with the same title return the SAME task (`tsk_…688H0J6K`), one approve row. The `schedules` table has no natural unique key, so idempotency correctly lives at the propose layer, not a DB constraint — which is why no Chair dedup-key ruling is actually needed. The gap was only that the add-side idempotency had no DIRECT guard (only the tick side did); added `tests/test_operation_add_idempotent.py` (2 tests), mutation-verified (disabling propose's dedup reddens it), 129-test regression green. |

Both kernel changes are uncommitted in the working tree (the concurrent session owns commits; the
house rule leaves commit to the operator / a clean-tree moment — and committing into a tree another
session is editing is the O-2 hazard). The guards are the durable record.

**R-1 / R-2 scope findings (checked, not yet changed):**

- **R-1 flock/single-timer is already satisfied.** `tick()` opens `.tick.lock` and takes
  `flock(LOCK_EX | LOCK_NB)`, returning `{"busy": True}` on contention without raising
  (`service.py:3823-3847`); `adapters/systemd/` ships exactly one `holon-tick.timer`. The
  remaining R-1 half — an idempotent `operation add` — is a real change, but `schedules` has no
  natural unique key beyond `id`, so "idempotent" needs a Chair ruling on the key (dept + title +
  cron? that would reject two genuinely-different wakes that share a title). Deferred to DECIDE.
- **R-2 (single secret resolver / remove the ambient-env override) is not a safe autonomous change.**
  `security.py:_chair_key()` prefers `HOLON_CHAIR_KEY` over the 0600 key file, and that override is
  load-bearing: `tests/test_security.py:51` asserts a *wrong* env value fails auth, `drivers.py` and
  `briefs.py` strip it before every harness, and it is documented in CONTRACT.md. **It is not
  exploited on the live instance** — the units set only `HOLON_HOME`/`PATH` and the ambient env has
  no `HOLON_CHAIR_KEY` (measured). Removing the override would redden a legitimate test and break
  operator workflows, so it is a Chair DECIDE item (weigh "defence in depth: no override" against
  "documented, tested, guarded facility"), not an autonomous patch.

**IG-1 reach-derivation, root-caused (the live `isolation.reach` residual):** a single department
(`community-loo`) declares the secrets directory (`~/.config/holon`) as a **write root** in `holon.toml`
(line ~909), because its lane writes `loo.env` there — but that directory is the **secrets store**
(model.key, notion.token, the classifier keys, the Chair keys). That one config line is why
`isolation apply --force` re-granted the agent `rwx` on `.config/holon` and undid the P0-3 fence,
and why fencing it leaves a reach error (the reach set still names it). The correct fix is a Chair
DECIDE, not a kernel patch: **move the loo lane's `loo.env` out of the secrets directory** (to a
dedicated `~/holon/departments/community-loo/loo.env` or similar), then drop `.config/holon` from
that department's `roots`. A kernel defence-in-depth guard ("reach() never grants the secrets dir
as a write root") is worth adding *after* that move, so a future misconfigured department cannot
re-open the breach — but landing the guard first would break the live loo lane's env write. The
live secret exposure is already closed (isolation.secrets = 0, measured); this row is about making
the fix durable across `isolation apply`, which needs the loo.env relocation first.

### What remains (next rounds)

**Wave 2 — all landed** (K-1, K-3, N-1 fault-boundary + out-of-tick watchdog, N-3, N-4, the
O-1 keys-gc sweep, IG-3 pre-claim reaper; IG-3 code-SHA handshake verified already-present). What
is left is either **large/deferred** or **Chair-gated**:

- **Large, deferred (scope deliberately, not a tail-of-round patch):** N-2 (split the agent into
  observe/act UIDs so an executor cannot read a verifier's token — the single biggest change).
  (R-1 is now DONE — both halves verified, idempotency guarded; see the EXECUTION RECORD.)
- **IG-1 reach-derivation** — root-caused to the `community-loo` department listing the secrets dir
  as a write root (so its lane can write `loo.env`); the fix is the Chair DECIDE to relocate
  `loo.env` out of the secrets directory, then drop the root. Live exposure already closed.
- **R-2** — the `HOLON_CHAIR_KEY` ambient-env override is not exploitable on the live instance
  (units set only `HOLON_HOME`/`PATH`); removing it is a Chair DECIDE (documented/tested facility).
- **Chair DECIDE (cannot self-decide):** A-1/O-4 (rotate Telegram token — **time-sensitive**), A-3
  (scrub-law ruling), A-2 (`.git` reach posture), P1-4 (which dept owns `repair`), A-4 (the standing
  decisions), plus the R-1/R-2/IG-1 rulings above.

**Full-suite verification (2026-11-23, re-run after R-2 + R-1):** the complete suite (2702 tests)
was run twice across the session; the final run is 18 failures / 8 errors — the SAME pre-existing /
test-ordering profile (round 5 measured 28/8), none a regression from this session's work. Confirmed
by running each suspect in isolation: `test_import_direction` fails identically without the session's
changes (a `doctor → execution` module-scope edge committed in `0af4904`, predating this work), and
`test_integrity.Doctor`'s one failure is `telegram.serve`/`security.chair_key` (committed in `4d32dfc`,
the concurrent session's own check) — NOT the `heartbeat.stale` path this session refactored. The
session's own 39-test guard suite (10 files) + touched-area regression (security/isolation 74,
push/schedules/lifecycle 129) is green, and strict lint is 0 errors.

**Operational note — the broker-staleness treadmill:** `isolation.broker_stale` (IG-3's check)
correctly fires whenever the running broker's code digest differs from the tree. On a shared tree
with a concurrent session committing, it re-fires after each commit; the broker was restarted to
pick up this session's kernel guards (now live through it). This is the check working as designed,
not a defect — the remedy after a quiet tree is one `systemctl --user restart holon-broker`.
