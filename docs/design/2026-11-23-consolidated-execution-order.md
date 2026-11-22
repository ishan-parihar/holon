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
| P1-2 `dispatch.dead` ×28 | integ-gap · P1 | live-remediation P1-2 (=IG-3 pre-claim) | verify→kernel | not growing on a healthy heartbeat; the 28 explained or reaped |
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
- **R-1** idempotent `operation add` + one canonical tick timer with `flock` (kills the duplicate-wake class).
- **R-2** single secret/token resolver (no ambient env override) + remove the doctor early-return.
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