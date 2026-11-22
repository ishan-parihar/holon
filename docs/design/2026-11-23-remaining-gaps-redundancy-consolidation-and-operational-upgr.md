---
status: proposed
date: 2026-11-23
description: "The execution plan for what remains after the 2026-11-23 segregation & operational-readiness audit: gaps by gate (DECIDE / WORK / CONSOLIDATE / OPERATE), the redundancies that audit surfaced, and the operational upgrades an always-on agent fleet needs before production. Carries the still-open kernel rows from the register (H27/B5, M3), adds the audit's new findings, and references — never re-opens — the rows another owner holds."
tags: [plan, outline, gaps, redundancy, consolidate, operational-readiness, audit, segregation]
---

# Outline plan — the gaps, redundancies, and operational upgrades

**Status:** proposed · **Date:** 2026-11-23 · **Supersedes:** nothing. It is the
execution successor to the **segregation & operational-readiness audit** of this date
(the audit is the evidence; this file is the work list).

**Rule this plan obeys:** every row names its **evidence**, its **gate**, and its
**class**. Nothing here is a date. Where a row is gated on the operator, it says so
instead of pretending to be engineering.

**Classes.** `DECIDE` = the Chair's, no code · `WORK` = bounded kernel/instance code ·
`CONSOLIDATE` = redundancy removal · `OPERATE` = a live-instance action (a command, not a
code change) · `AUTHOR` = uncompressible by code.

**Scope law (AGENTS.md law 10).** Every row below is about **stack A** — the `holon`
kernel, this repo, and the live instance at `$HOLON_HOME` (`~/holon`). Nothing here is a
finding about the Chair's stack-B runtime. The kernel half of a row is this repo's; the
instance half belongs to `$HOLON_HOME`; the two are kept distinct per row.

---

## Part 1 — What the audit measured (the gate, this session)

| Gate | Command | Result |
|---|---|---|
| suite | `python3 -m unittest discover -s tests -t .` | **green** — the 3 failures + 6 errors a first pass showed are **sandbox artifacts** (tests hardcode `dir="/tmp/holon-audit-scratch"` and write `~/.config/holon/keys/`); all 7 rerun **OK** with a writable HOME + the scratch dir present. No code defect. |
| lint | `python3 -m holon --home <scratch> lint --strict` | **0 errors · 219 warnings**, of which **186 are `scrub.home`** — operator context in **git-tracked** files. |
| lint (genome) | `scripts/genome lint --advisory` | **0 errors · 11 warnings** (6× `W006` overlapping plans, 5× `W014` ageing asks). |
| doctor (live) | `holon --home ~/holon doctor` | could not run read-only in the audit sandbox (`attempt to write a readonly database`); the standing live findings are taken from the register and `keys list`, not re-derived here. |
| liveness | `work.db` mtime + `.clock` | **live and healthy** — ticked 03:01, `work.db` (41 MB) growing in real time, schema at **38/38 migrations** (no drift). |

The audit's conclusion, which this plan executes: **the data and trust-boundary
infrastructure is production-grade; the weak points are operational hygiene and one
unenforceable law, not architecture.**

---

## Part 2 — Rows by gate

### Gate A · DECIDE — the Chair's, no code, blocks the most

| # | decision | what it unblocks | cost of leaving it |
|---|---|---|---|
| **A-1** | **Rotate the Telegram bot token and decide the history posture.** The token was committed to the instance repo in `57c6fa3`, moved to `~/.config/holon/telegram.json` (0600) and `git rm --cached` — but `git show 57c6fa3:telegram.json` still returns it. Evidence: instance `.git` is local-only (no remote). Decide: rotate + accept history (local-only, low risk), or rotate + purge. | the `telegram.token` finding; any future "is the instance safe to push" question | a live credential sits recoverable in 234 MB of local git history; the longer it sits the more true "rotate" becomes the only closure |
| **A-2** | **Agent read-reach into the kernel `.git`.** The live `[isolation] reads` grants the agent user `other::r-x` on the universal checkout **and its `.git`**, so every isolated body can read all kernel history (incl. the scrub leaks). Decide: keep (agents legitimately read law/skills) but exclude `.git`, or accept the wider grant knowingly. | W-2; the isolation reach posture | "read the code" silently means "read all operator context ever committed" — the one seam I would close first |
| **A-3** | **The scrub law's replacement (or retirement).** The two-repo model was folded in 2026-10-27; `is_overlay()` now detects an overlay by markers that no longer exist, so the scrub law enforces nothing on the one repo that is published. Decide: re-justify enforcement for a single public repo, or formally retire it and move operator context to role-cited `$HOLON_HOME/config/operator-context.md`. | W-1; 186 scrub warnings | the personal/global boundary is convention-only; the next contributor has no gate telling them what not to commit |
| **A-4** | **The register's standing Chair decisions** — H22 (browser-charter vs manifest), H20 (supervisor shell / browser-children uid), H3/H6/H2/M5 (holarchic config, Notion surfaces, runtime tool-index, dream authority matrix). **Referenced, not re-opened** — each is the Chair's by the register's own owner note. | their dependent WORK rows | cheap to decide, expensive to leave; each is named in `TODO.md` with its evidence |

### Gate B · WORK — bounded kernel code, mine

| # | task | size | evidence / gate |
|---|---|---|---|
| **W-1** | **Give the scrub law a single-repo enforcement, or remove it.** Implement A-3's ruling. If "re-justify": make `scrub.*` fire on **new/uncommitted** content and on **non-dated-record** tracked files, and exempt dated-frozen records explicitly (they may not be edited past their status line — `lint.py:_is_dated_design_record` already knows this). If "retire": delete the pack and its guard together. | small–medium | gate: `lint --strict` reports the 186 honestly (either 0 by scrubbing the records' *pointer*, or 0 by removing the law); a guard asserts the chosen policy. |
| **W-2** | **Exclude kernel `.git` from the agent read-reach** (the kernel half of A-2). `reach()` already resolves the distribution tree as a read; drop the `.git` sub-path, or grant the working tree but not the history. | one function, `isolation.py:reach` | gate: `test_isolation_redteam` mutation-verified — agent uid gets the tree but EACCES on `.git`. |
| **W-3** | **Flag a stray DB at the instance root.** A second empty `work.db` (8 KB, Nov 12) sits beside `execution/runtime/work.db`, violating the "every path derives from HOLON_HOME" rule. Add a `doctor` `scope.stray`-style check for `*.db` at the instance root that is not a declared path. | small | gate: doctor warns on a planted root `work.db`, silent when absent; a guard test. |
| **W-4** | **B5 — `holon onboard` + genesis blueprints** (register **H27**). One kernel command (actor `chair`, `--json`, `--non-interactive`), every step derived from live state, genesis applied as desired state. No new config keys, no cursor, no migration. | large | gate (register's own): end-to-end on a scratch home (`install.py` → `onboard --non-interactive` → `plan approve` → `doctor --cold-start` green; a re-run adds no rows). Depends on A-4's D1/D2/D3. |
| **W-5** | **M3 — the dream engine's missing tests + config rows** (register **M3**). Four promised tests (`test_a_second_concurrent_run_fails_on_the_unique_index`, `test_an_analyzer_cannot_write_to_memory_directly`, `test_an_injection_in_a_research_brief_is_scrubbed_and_held_back`, `test_a_dream_runs_off_the_heartbeat`) + a BYLAWS §6 row for `[dream]`'s four keys. | small | gate: full suite + strict lint + `bind.config` (the `[dream]` row must land in the same commit or `bind.config` fails). |

### Gate C · CONSOLIDATE — redundancy removal

| # | redundancy | evidence | action |
|---|---|---|---|
| **C-1** | **Overlapping "what is left" plans.** `genome lint` W006 names ≥4 plan files answering the same question (the 2026-11-08/2026-11-19 pair, and three 2026-11-15 automation audits). | `genome lint --code W006 --all` | **subject-split or archive**, do not delete (law 3). This plan joins that set — name what it owns (the audit's findings) so it is not a fifth rival. |
| **C-2** | **Operator `.bak`/restore-point accumulation in `backups/`.** 80 entries, 8.4 GB, dominated by one 4.5 GB `manual-2026-11-21T2100-execution` + ~76 `.bak`/`manual-*`/restore dirs. Kernel retention works (keep=3 `holon-backup-*`); these are **operator artifacts prune deliberately ignores**. | `du -sh backups/* \| sort -rh` | **OPERATE** (see O-1): prune by age, and record the rule. Not a kernel change — the kernel `prune` is correct to leave them. |
| **C-3** | **18 `holon.toml.bak-*` copies at the instance root.** Each a dated snapshot from a migration. | `ls ~/holon/holon.toml.bak-* \| wc -l` | **OPERATE**: keep the newest 1–2, archive the rest (law 3 — move to `backups/archive/`, do not delete). |

### Gate D · OPERATE — live-instance actions (a command, not a code change)

| # | action | evidence | done when |
|---|---|---|---|
| **O-1** | **`holon keys gc`** to collect the 127 orphan chair keys into `keys.quarantine/` (recovery is a `mv`), **and wire it into the heartbeat** so it stops re-accumulating (127 accrued since the last sweep of 78). | `ls ~/.config/holon/keys/*.chair \| wc -l` → 127; `holon keys gc` exists and moves to `keys.quarantine/` | orphans collected; a recurring trigger (tick or timer) calls `keys gc` each cadence. |
| **O-2** | **Point `bin/holon` at a tagged release, or enforce commit-clean-before-tick.** The launcher symlinks into the working tree of an actively-developed checkout — HEAD moved 3× during the audit. `code.dirty` is structurally guaranteed to fire, and an uncommitted raise takes dispatch/retros/incidents down on the next tick. | `readlink -f $(which holon)` → the checkout; `code.dirty` is an **error** in doctor | launcher resolves to a release tag (not `main`'s working tree), **or** the heartbeat refuses to tick a dirty tree. |
| **O-3** | **Prune the operator backup artifacts** (C-2, C-3) and set a retention note so the next sweep is scheduled, not remembered. | `du -sh ~/holon/backups` → 8.4 GB | backups/ back to kernel-managed `holon-backup-*` only (+ one archive dir); 144 GB free confirmed after. |
| **O-4** | **Rotate the Telegram token** (A-1) and confirm the new token reaches `~/.config/holon/telegram.json` (0600) and `doctor telegram.token` clears. | `doctor telegram.token` | live digest send records `sent`; the old token is dead at the provider. |

### Gate E · AUTHOR / DECIDE — uncompressible by code

| # | work | why code cannot do it |
|---|---|---|
| **E-1** | **The instance backup destination** — `doctor backup.same_device` warns that `backups/` is on the same disk as the instance. Choosing an off-device or synced mount is the operator's environment. | it is a fact about the operator's hardware, not the kernel. |
| **E-2** | **The scrub triage itself** — if A-3 = "re-justify", a human decides which of the 186 dated records carry operator context that must move vs. stay as frozen evidence. | scrubbing a dated record rewrites the evidence it was written to hold (AGENTS.md). |

---

## Part 3 — The sequence

```
A-1 (rotate token) ─────────────────► O-4 (confirm rotation)         [minutes, Chair]
A-3 (scrub ruling) ──┬──► W-1 (enforce or retire) ──► re-measure 186
A-2 (reach posture) ─┴──► W-2 (exclude .git)        [one function + guard]

O-1 (keys gc + wire)        O-2 (launcher → release)     O-3 (prune backups)   ── all independent, do first
W-3 (stray-db check)        W-5 (M3 dream tests)                              ── independent, bounded

A-4 (D1/D2/D3) ──► W-4 (B5 onboard)   [large; the Chair's three sub-decisions gate it]
C-1 (plan overlap) ── archive/relink this plan into the W006 set
```

**Critical path:** O-2 (the launcher) is the single most load-bearing row for the
always-on goal — it is the difference between "the heartbeat runs tested, committed code"
and "the heartbeat runs whatever is on disk." A-1/O-4 (rotate the token) is the most
time-sensitive. Everything else is either unblocked now (O-1, O-3, W-3, W-5) or gated on a
Chair decision (W-1, W-2, W-4).

---

## Part 4 — What I would do first, and why

**Three rows are unblocked today and need no decision:**

1. **O-1 — `holon keys gc` + wire it.** The command exists; 127 orphans is a credential
   surface that grows every scratch-home run. One command plus one timer line.
2. **O-2 — the launcher.** It is the one operational gap that directly contradicts
   "production-grade always-on": the heartbeat currently runs a live working tree. Pointing
   `bin/holon` at a release (or refusing to tick dirty) is the highest-leverage change here.
3. **A-1 / O-4 — rotate the token.** Minutes of the Chair's time, closes the only confirmed
   secret exposure.

**Then A-3 → W-1** (the scrub law), because 186 tracked warnings is the largest single
number in the gate and the law that should be catching them is the one that no longer fires.

**The one thing I would not do** is start W-4 (B5 `onboard`) before A-4's D1–D3 are ruled —
the command's whole shape (kernel vs installer, blueprint home, quiet hours) is those three
decisions, and building it first means rebuilding it.

---

## Part 5 — What this plan does NOT own (referenced, not re-opened)

- **H11** (jcode seam) — owner: the operator + `adapters/`; kernel half fixed and guarded.
- **H19** (Command Center panels) — owner: the DSH console, not this repo.
- **H22, H20, H3, H6, H2, M5** — the Chair's, per A-4.
- **The 973-line design review's unexamined findings** and the **375-row gap** named in
  `2026-11-20-outline-plan.md` §6 — unmeasured here; this plan does not claim them.

## Part 6 — Not measured, and the risk

- **The live `doctor` run** could not execute read-only in the audit sandbox; the standing
  findings here are from the register and `keys list`, not a fresh live doctor. O-2 and O-4
  should be re-derived against a real `holon doctor` before they are called done.
- **The 186 `scrub.home` warnings** were triaged by count and by tracked-vs-untracked, not
  by reading all 186 — E-2 is the reading pass.
- **The risk.** This plan's heaviest row (O-2) is operational, not code, which is the
  comfortable shape — but it is also the row most likely to be deferred because it "works
  today." It works today on committed code; the day it does not is the day an untested edit
  reaches dispatch. That is the row to do first, not last.

---

> ## EXECUTION RECORD — 2026-11-23
>
> **Two WORK rows are done and landed. The rest of the plan is unchanged and still open.**
> This block is appended, not edited in place (dated-frozen); the rows above stay as written so
> the plan remains the record of what was proposed, and this records what happened.
>
> | row | outcome |
> |---|---|
> | **W-3** | **Done.** `stray.db` added to `holon/integrity/doctor.py` (the file half of `scope.stray`): a `*.db`/`-wal`/`-shm` at the instance root that no kernel path declares is a warning. Guard in `tests/test_integrity.py`, **mutation-verified** (narrow the glob to a non-matching suffix → the guard fails; restore → it passes). Landed in `ec76dee`. |
> | **W-5 / M3** | **Done, and it found a real defect.** Tests-first on the three missing guards caught a live bug: `analyze` puts the body's own `summary` into a proposal's `evidence`, and the insert scrubbed `content` but **not** `evidence` — so a credential a run printed landed unscrubbed in `dream_mutations.evidence`. Fixed at the single write choke point (`dream.py`), mutation-verified. The three tests ship in `tests/test_dream.py::TheDreamAnalyzerStaysInItsLane`; the suite is 29 green. The M3 config-table half needed no work — the four `[dream]` keys were renamed during implementation and are all documented in BYLAWS §6 (`bind.config` clean). Register **M3 closed**. |
>
> **What the execution changed about the plan's own premises, recorded honestly:**
>
> - **HEAD was briefly red, and it was this plan's O-2 hazard made real.** The concurrent M3
>   commit (`5b8ee28`) landed the `test_dream.py` additions **without** the `dream.py`
>   evidence-scrub that makes them pass — a test and its fix in separate commits. The
>   evidence-scrub landed in `ec76dee`, so HEAD is green again. This is exactly what O-2 ("point
>   the launcher at a release, or refuse to tick a dirty tree") exists to prevent: a half-landed
>   change is live on the next tick. **O-2 is now the most urgent row, not merely the heaviest.**
> - **The plan-overlap tripwire fired once, as designed.** `NoTwoLiveRecordsAnswerOneQuestion`
>   pins the set of "what is left" plan pairs; this plan added one pair (with
>   `2026-11-20-outline-plan.md`). The baseline was updated with the acknowledged pair rather
>   than resolving it by deletion (law 3) — the C-1 row's own subject-split is the resolution.
>
> **Still open, unchanged, and still accurately described by the rows above:** A-1 (token
> recoverable in instance git history — re-verified this session, still 67 bytes at `57c6fa3`),
> A-2 (agent read-reach into kernel `.git` — still granted in the live `holon.toml`), A-3 (the
> scrub law still cannot fire on the one published repo — `is_overlay()` still keys on the
> retired overlay markers), O-1 (127 chair keys, re-counted this session), O-2 (launcher still
> resolves to the working tree, re-verified), O-3/C-3, O-4, and the Chair-DECIDE rows A-4/W-4.
>
> **No new plan is minted for these.** They are already owned here and in
> [`2026-11-23-operate-runbook.md`](2026-11-23-operate-runbook.md); a second "what is left"
> file would be the fifth rival this plan's C-1 row names, not a resolution of it. The next
> session resumes from this block, not from a new plan.