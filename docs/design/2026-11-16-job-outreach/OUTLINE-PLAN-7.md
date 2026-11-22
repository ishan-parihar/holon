# OUTLINE-PLAN-7 — career-pipeline + oss-growth

**Status:** plan only. Nothing executed by this document.
**Date:** 2026-11-20
**Scope:** the two departments the Chair asked about, plus the cross-cutting defects found while
measuring them.
**Supersedes for these subjects:** `OUTREACH-AUTONOMY-PLAN-1.md` (its P2–P5 remain valid) and
`REMAINING-GAPS-PLAN-6.md` §P5 (the résumé premise changed — see §5).

---

## What changed since the last plan

Three measurements invalidate earlier assumptions.

**1. The résumé has no traction to cite because the traction does not exist.**
oss-growth measures it: **1** external PR (threshold 100), **0** contributors (20), **17** npm
downloads (200,000), **0** dependents (500). The employer-POV screen's 0-YES verdict is not a
bullet-writing failure. There is nothing to write.

**2. oss-growth's automation runs, does the work, then is discarded.**
Verified verbatim in the event log: `lane breach: a script result graded G3 above its approved G2
... writes a pooled unit (.../data/cache/….json): floor G3`. Execute returns `outcome: success`,
exit 0, exports written — then the task is marked **failed**. `measure`/`readiness`/`gate` all
fired=1, done=0, failed=1. Exports last written 2026-11-17.

**3. Six of eleven departments have no directory on disk.**

| department | tasks | dir |
|---|---|---|
| Executive Office | **3,281** | absent |
| Community LoO | 351 | present, no genome.toml |
| Tools | 172 | absent |
| Platform Ops | 60 | absent |
| Oss Growth | 52 | absent |
| Pioneer | 6 | absent |

A department with no directory has no bylaws unit, no `smoke.yaml`, no genome, and no status file.
It exists only as a DB row. **3,922 tasks live in departments the integrity system cannot see.**

---

## P0 — The lane-breach bug (oss-growth)

**The highest-value fix in this plan, and it is not a career-pipeline item.**

A script-lane operation (`no_agent: true`, approved at G2) writes into a pooled unit. The risk model
grades that write G3. The kernel then rejects the whole task *after* the work succeeded.

**Blast radius measured:** 9 lane-breach events, all in `dept_01M76BWJ4YJ54YX2HVNT6QEGWE` (Oss
Growth). Zero `grade_floor` failures elsewhere. So the *mechanism* is generic but only oss-growth
currently trips it — because it is the only department whose scheduled ops write to a pooled path.

**Why it is P0:** the failure mode is silent work loss. The dashboard shows a firing; nothing lands.
That is worse than an unrun schedule, because it looks healthy.

**Work:**
1. Decide the correct grade. Either the op is approved at G3 (and the schedules carry that), or the
   write goes somewhere the op owns at G2. Do not lower the floor to make the symptom disappear —
   that is the 2026-11-20 `self_improve_guard` regression repeated.
2. Fix it in the grading path, not per-department.
3. Guard test: a script-lane op that writes to a pooled unit either succeeds at the approved grade or
   fails *before* doing the work — never after.

---

## P1 — career-pipeline: the gates

### Needs the Chair

- **G1 — one supervised live submit.** Now defined: **a throwaway**, the lowest-value posting we can
  find. 1,103 attempts, 141 "submitted", **0 confirmed**.
- **G6 — kill-browser drill.** The Chair asked what it means. It is a latent bug hunt: a crashed
  driver can record `submitted` instead of `sending…`. Fix after the drill finds it, in the status
  write, plus a test that kills the driver and asserts uncertainty.

### Agent-closeable

- **Status vocabulary.** 9 rows across 7 ad-hoc statuses. `submitted-unconfirmed` (×2) is a near-miss
  of canonical `submitted-unverified`, so canonical-matching silently misses them. The log is
  append-only → a **view** fix plus a guard that no new row can be written outside `STATUSES`.
- **G2** — mutation-proved refusal test for `lint_proposal.py`.
- **G3** — 20 KB items with reproducible score + rule version.
- **G4** — 10 queue rows checked against live postings.
- **G5** — a streak *counter*. The record says "not started — the timer has run, but nobody has read
  the run ledger." The running isn't the gap; the counting is.

---

## P2 — oss-growth: the rest

- **Agent-lane ops never pass plan.** `funnel-triage`, `distribution`, `upstream-hunt` all sit at
  `plan=ready, research=done`, fired=1 done=0. The daily funnel-triage produced no task for
  2026-11-19. Diagnose the plan gate before touching anything else here.
- **No growth mechanism exists.** Nothing increments a metric. No collector for users, signups or
  referrals — only npm/pypi/crates downloads. Distribution only *drafts*; the skill says outright
  "never manufactures engagement … no code path that increments a metric". **This is a design
  question, not a bug**: whether the Chair wants a growth mechanism built at all.
- **`bylaws/units/oss-growth.toml:1`** still reads "DRAFT — not yet a unit" though it is synced and
  listed in `registry.md:205`. One line.
- **Stray zero-byte file** `oss-growth/=` from a bad redirect. Verify the resolved path, delete.
- **Exports stale** (2026-11-17); `logs/` empty. Both are symptoms of P0.

---

## P3 — The résumé, reframed

The extraction premise is dead. Options, for the Chair:

| | option | cost | effect |
|---|---|---|---|
| **A** | Write bullets from the **artifact** — scope, engineering, what each project does; no traction claims. Target roles that value that. | now | removes the 0-YES cause without inventing anything |
| B | Build a growth mechanism first | months | not a résumé task; thresholds are 200k downloads |
| C | Both — A now, B as a background track | now + ongoing | A unblocks outreach; B is a separate program |

**Recommendation: A.** Infra and platform teams routinely hire on what someone built. The corpus's
real defects are fixable without traction: 116/116 bullets are LOC + test counts, `AI_TRAINING:24`
has a truncated sentence, `MCP_PROTOCOL:43` an unterminated parenthesis, `RAG_BACKEND` claims
Kubernetes/Azure/AWS with zero evidence, and three figures contradict the profile of record.

---

## P4 — Cross-cutting: the phantom departments

Six departments exist as DB rows with no filesystem presence, so they have no bylaws, smoke, genome
or status. Options:

- **(a)** Give each a directory and the standard skeleton (bylaws unit, `_org.yaml`, `smoke.yaml`,
  `genome.toml`) — proportional to its task volume, so Executive Office (3,281) first.
- **(b)** Decommission the ones that are genuinely dormant (Pioneer, 6 tasks) and keep directories
  only for live departments.
- **(c)** Leave it and accept that some departments are invisible to `holon smoke` and `genome doctor`.

**Recommendation: (b), with (a) for Executive Office.** A dormant department with a skeleton is
maintenance with no benefit; a 3,281-task department with no integrity coverage is a blind spot.

---

## P5 — The STATUS.md writer

Genome declares `state = "STATUS.md"` for 3 departments; **nothing writes it.** The intended writer
is `capabilities/strategy/skills/status-creator/SKILL.md`, and it is unscheduled. Result: 3 of 4
genome-declaring departments are stale (31.4d, 30.1d, 27.3d), and `genome doctor` will keep
reporting it forever.

**Options:** (a) schedule `status-creator` on a timer; (b) have the verify stage append on work
close; (c) drop the staleness check as unmeetable.

**Recommendation: (a) + (b).** (a) restores the intended mechanism; (b) makes the file track real
events. (c) is only honest if nothing reads the file — but `pull_graduated_state.py` parses it and
the G10 auditor checks it, so it is not decorative.

**Unresolved layering question:** `status-creator` lives in `capabilities/strategy/`, not in the
departments it would write for. Decide whether a capability may write into a department before
wiring anything.

---

## P6 — Consolidation and cleanup

| item | action |
|---|---|
| Second `professional/` tree | **Archive.** Holds pre-correction figures (operant `503,009` vs `593,080`) and a render deadlock. Leave a tombstone. Do not merge. |
| `freelance-agency/kb/tmp_trash_ish1061/` | 12 scratch scripts, nothing imports them. Confirm, then delete. |
| `ventures/` sweep | 88 files. `bylaws/units` (8) first — the only area with a security dimension. Then `opportunity-recon`, which also closes the 29 red tests. |
| `holon genome emit` dead pointer | `genome/registry.md` names a command that does not exist. Fix the label. |
| 48 uncommitted kernel files | Commit. The launcher runs the working tree; a peer session already broke the kernel once mid-edit. |

---

## Suggested order

1. **P0** — the lane-breach bug. Silent work loss in an automation the Chair believes is running.
2. **P4** — decide phantom departments. It changes what "all departments healthy" can even mean.
3. **P1 agent items** — G2/G3/G4/G5 and the status vocabulary. Independent, no dependencies.
4. **P3** — Option A, if the Chair agrees. Unblocks outreach.
5. **P5** — the STATUS.md writer, once the layering question is settled.
6. **P6** — consolidation, opportunistically.
7. **P2** — oss-growth's plan gate and the growth-mechanism decision.
8. **P1 Chair items** — G1 + G6, when the Chair has 40 minutes.

---

## What I need from the Chair

1. **P3** — A, B, or C. This replaces the 45-minute extraction ask.
2. **P4** — (a), (b), or (c) for the phantom departments.
3. **P5** — (a), (b), or (c) for the STATUS.md writer.
4. **P1** — 40 minutes for G1 (throwaway) + G6.
5. **P0** — confirm the lane-breach fix direction: re-approve the op at G3, or move its write.

Everything else I can proceed on.