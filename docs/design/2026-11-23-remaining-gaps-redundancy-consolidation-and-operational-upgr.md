---
status: proposed
date: 2026-11-23
description: "The execution plan for what remains after the 2026-11-23 segregation & operational-readiness audit: gaps by gate (DECIDE / WORK / CONSOLIDATE / OPERATE), the redundancies that audit surfaced, and the operational upgrades an always-on agent fleet needs before production. Carries the still-open kernel rows from the register (H27/B5, M3), adds the audit's new findings, and references — never re-opens — the rows another owner holds."
tags: [plan, outline, gaps, redundancy, consolidate, operational-readiness, audit, segregation]
---

# Estate outline plan — the gaps, redundancies, and operational upgrades

**Status:** proposed · **Date:** 2026-11-23 · **Supersedes:** nothing. It is the
execution successor to the **segregation & operational-readiness audit** of this date
(the audit is the evidence; this file is the work list).

**Relationship to `2026-11-20-outline-plan.md`** (declared because `genome lint` reads the two as
answering one question — `record.topic`): that record owns the **segregation** work list (what
moves between the kernel and the instance, and in what order). This one owns the **gaps,
redundancy and operational upgrades** found afterwards, and it *carries forward* the rows of
`2026-11-20-outline-plan.md` that were still open on this date (H27/B5 and M3) rather than
re-deciding them. Where the two name the same mechanism, `2026-11-20-outline-plan.md` is the
owner of the decision and this file is the owner of the work.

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

---

> ## ADDENDUM — 2026-11-23: the Telegram interaction layer
>
> **Why this is an addendum and not a fifth plan.** C-1 names the rival-plan problem and
> `NoTwoLiveRecordsAnswerOneQuestion` pins the set; a second "what is left" record would fail
> that gate rather than resolve it. The Telegram work therefore joins this plan, in this plan's
> own classes, with this plan's own rule per row: **evidence, gate, class**.
>
> **Evidence base.** `research/audits/context-pack-2026-11-23-telegram-surface/` — a
> fresh-context review of the two bot surfaces, verified finding by finding at `3dac5dc`:
> **13 of 16 findings confirmed, 1 refuted, 1 law citation refuted**, and three claims in the
> pack itself corrected (`CORRECTION.md`). The measurements are re-derivable
> (`measure_surface.py`, `E-MEASURED.txt`); the per-finding verdicts are in `VERIFICATION.md`.
>
> **Every row here is stack A** (law 10): the adapter in this repo and the instance's units. The
> gateway's own Telegram adapter is stack B and is touched only as a boundary contract (D-T1).
>
> **Every code row is tests-first** (law 9): a change under `adapters/` or `holon/` that brings
> no change under `tests/` fails CI (`tools/tests_first_gate.py`), and each row names its guard.

### Gate B (continued) · WORK — the Telegram rows, in the order they unblock each other

| # | task | size | evidence / gate |
|---|---|---|---|
| **T-0** | **Stop `_telegram_surface` returning before it checks anything.** It resolves the token from the instance only, then returns when it finds none — so on this instance `telegram.buttons`, `telegram.serve` and `telegram.contract` never execute. | **3 lines + 1 test** | evidence: `doctor.py:534-537` appends `~/.config/holon` only when it *is* the instance home; `:547-551` raises `telegram.token` and returns; `$HOLON_HOME/telegram.json` is absent. The live instance has already opened `Incident: doctor reports telegram.token` (a `research` node, ready). gate: a home with no `telegram.json` but a populated `~/.config/holon/telegram.json` must reach the `telegram.buttons` probe; mutation-verified by restoring the scoping. |
| **T-1** | **Keep the keyboard on the first tap.** The confirm edit omits `reply_markup`, which removes the inline keyboard from the message it just told the reader to press again. Every mutating path (approve, reject, answer) dead-ends here. | **1 line + 1 test** | evidence: `holon_telegram.py:659-660`. gate: a fake-API test asserts the confirm edit carries `reply_markup` and the second tap executes; then one real two-tap on the restarted unit (O-T1). |
| **T-2** | **One token resolver; the environment stops deciding the bot.** Resolution becomes `--token-file`/`HOLON_TELEGRAM_TOKEN_FILE` → `$HOLON_HOME/telegram.json` → `~/.config/holon/telegram.json` → fail closed; `getMe` asserts the expected username; `deliver` refuses on mismatch. | **small** | evidence: `:949-953` assigns `TELEGRAM_BOT_TOKEN` last, so it wins; the only live clock is the gateway's and it exports the other bot's token, so the digest leaves on `@ip_holon_bot` while `telegram.token` verifies `@ip_holonc_bot`. gate: a test injecting a bogus `TELEGRAM_BOT_TOKEN` proves it is ignored; a test proves `deliver` refuses a mismatched username. **Depends on D-T1 for which bot wins** — the code shape is the same either way. |
| **T-3** | **Give the long-poll a socket timeout longer than its own wait.** The requested 25 s is overwritten with the socket's 30 s, so a quiet cycle always ends in `read operation timed out` — the exact 31-second cadence in the unit's journal. | **1 line + 1 test** | evidence: `:490` asks 25 s; `:181-184` overwrites it with `self.timeout`; `:159-165` passes the same value to `urlopen`. gate: a test asserting the socket timeout exceeds the poll timeout by a margin. |
| **T-4** | **Make "the surface is up" mean something, and end the waivers.** A `[checks.class.telegram-surface]` entry backed by an adapter-owned `probe --json`: identity (`getMe` username + no webhook), a heartbeat file written each poll (age, pid, consecutive errors, `conflict`), code freshness across **both** `holon_telegram.py` and `render.py`, and the renderer contract. A stale poller also puts one warning line on the digest. | **medium** | evidence: `telegram.buttons` reads only `systemctl is-active`; `telegram.serve` compares only the adapter's mtime; **no check asserts that a consumer exists** — both pollers were dead ~43 h while 2,116 `notify` rows recorded `sent`; the two `telegram.serve` incidents were waived because no `[checks.class]` entry existed. The mechanism already exists in the live config (`[checks.class.<name>]` with `commands`/`timeout`/`why`). gate: a planted stale heartbeat and a planted fresh one; `code_fresh` fires on a `render.py` mtime newer than the serve; a unit with no consumer raises an error, not a warning. |
| **T-5** | **Make the taps land where they say.** Route `nav:<screen>:page:<n>` and `nav:people:dept:<slug>` to the screen they name; carry `emp:<id>`/`dept:<slug>` in the people rows so a person can be addressed. | **small** | evidence: `render.py:181-188` and `:669` emit those callbacks; `holon_telegram.py:590-595` calls `self._screen(action, chat_key=chat)`, discarding both `page` and the id; `:739-756` builds people rows without ids. gate: `nav:approvals:page:1` renders page 1; a department tap renders that department; every screen past 12 rows is reachable. |
| **T-6** | **Render a heartbeat that ages.** `_iso_or_text` passes the timestamp's own epoch as `now`, so every stamp reads "just now"; and Home never passes one, so it reads "never". | **2 lines + 1 test** | evidence: `render.py:201-219`; `holon_telegram.py:803-805` passes no `heartbeat=`. gate: a two-hour-old stamp renders "2 hours ago". |
| **T-7** | **Say the kernel is down instead of "Nothing needs you."** | **small** | evidence: `absence("kernel_down")` exists at `render.py:433` and has **zero callers**; `Holon.json` returns `{}` on any failure, and every screen's `{} or []` renders an empty organisation. This is the 2026-11-20 audit's A1, still open. gate: a stubbed kernel that raises renders `kernel_down` on every screen. |
| **T-8** | **Budget buttons by button, and bound `callback_data`.** `_fit` counts button *rows* against a 90-button cap, then appends the 6-button nav outside the budget; `open:incidents:<class>` and the department slugs are unbounded against Telegram's 64-byte `callback_data`. | **small** | evidence: `:369` `row_buttons = len(row_keys)`; `:374` the comparison; `:358` `cur_keys + nav`; no clipping in `render.py`. gate: a 3-button-per-row screen budgets 3; a long failure class and a long slug produce a callback under 64 bytes (hash or clip). |
| **T-9** | **Let the phone originate a staff message or a work request.** Preview card → confirm tap → `holon msg send emp:<id>\|dept:<slug>` / `holon msg request <dept> <title> --intent …`. | **medium** | evidence: the kernel already has all five `msg` verbs under the `employee` actor class, which includes the Chair (`cli.py:2608-2670`); the phone exposes one of them. gate: nothing writes before the confirm tap; a non-Chair sender is refused; an ambiguous name renders disambiguation, not a guess. **Gated on D-T2.** |
| **T-10** | **Answer plain text with a routing card instead of a dead end.** | **small** | evidence: `:534-538` answers "Send /help to see what I can do." gate: plain text performs zero kernel writes until a target and a confirm; the card offers message / request / search / discard. **Follows T-9.** |
| **T-11** | **Show the backlog honestly and make it navigable.** Board grouped by stage with working paging; approvals defaulting to Chair-owed with an "all" toggle; `/window`; messages grouped by target with threads. | **medium** | evidence: `:812-820` caps the board at 15 ready rows; there is no `window` and no `messages` screen; the instance holds 339 ready, 279 failed, 1,367 proposals, 489 unacknowledged in `dept:executive` alone. gate: stage grouping renders 133 plan / 88 retro / 54 research / 31 approve; the approvals toggle changes the set; `window` and `thread` render. No bulk mutation. |

### Gate C (continued) · CONSOLIDATE — the redundancies this round surfaced

| # | redundancy | evidence | action |
|---|---|---|---|
| **K-1** | **Two token resolvers that disagree.** The adapter resolves env → instance → shared config; `doctor` resolves instance-only and then stops. This is T-0 and T-2 seen from one angle. | `holon_telegram.py:904-954` vs `doctor.py:513-551` | **one resolver**, called by both; the adapter owns it (law 2's direction), the kernel calls it. |
| **K-2** | **One send path, six dialects.** 23 `api.send` sites; `parse_mode` on two; six ad-hoc `[:3900]` cuts; escaped text on one path and raw kernel stdout on five. | `:479`, `:576` carry the mode; `_act`, `_second_tap`, `/msg`, the nav edit and the answer prompt do not | **one `_send()`/`_edit()` helper** — escape, mode, budget, buttons. Folds into T-1 and T-5 rather than a separate row. |
| **K-3** | **A dead chunker beside the live one.** `render.chunk` is 64 lines with no caller in the adapter, and five tests exercise it instead of the live `_fit`. | `render.py:346-409`; `tests/test_tg_render.py` calls `R.chunk` in five places | **port its two guards into `_fit`, migrate those tests, then delete it.** T-8 is the same change from the other side. |
| **K-4** | **A non-redundancy, recorded so nobody re-opens it.** The duplicate `--json` on four `digest` fetches is harmless: `GLOBAL_ARGS` are applied to every subparser. | `cli.py:4633`; measured `digest --all --json` → exit 0 | **no action.** Listed because the review raised it and a later reader will too. |

### Gate A (continued) · DECIDE — two Telegram rows, both the Chair's

| # | decision | what it unblocks | cost of leaving it |
|---|---|---|---|
| **D-T1** | **The bot split (R1).** Which bot carries stack A's outbound digest: the conversational bot in the instance's own config, or the agenticos bot the gateway currently exports? The recommendation is a strict split — one bot per stack, permanently — with the display title renamed so the phone shows one identity per stack. | T-2's direction; the liveness contract's `expected_username`; the operator's "two surfaces, never whole" complaint | the digest's destination is decided by whichever process happens to tick, which is not a decision at all |
| **D-T2** | **Phone-originated writes (R4).** May a tap on the phone write into an employee's inbox or open work in a department? The recommendation is yes, behind preview + confirm, using the authority the kernel already grants the Chair. | T-9, T-10 | the phone stays a read-only surface while the kernel supports delegation, and "operationalize the agent-level interaction" stays unanswerable |

### Gate D (continued) · OPERATE — two Telegram rows, added to the runbook

| # | action | evidence | done when |
|---|---|---|---|
| **O-T1** | **Restart the inbound unit and prove a poller exists.** Both bots currently have no consumer; the dashboard unit's journal ends 2026-11-21 09:43 with no restart since, despite `Restart=always`. | `measure_surface.py`: no `409 Conflict` on either token; `telegram-offset` mtime 2026-11-21 08:56 | a `getUpdates` probe answers `409 Conflict` (a consumer is polling), and the offset advances within a minute of a message |
| **O-T2** | **Confirm which bot receives the digest** before D-T1 is ruled, so the change is a decision rather than a surprise. | `~/.operant/.env` holds the other bot's token and the gateway runs the only clock organ | the operator names the bot they see the digest in, and it matches `expected_username` once T-2 lands |

### The sequence

```
T-0 (doctor stops returning early)  ──► T-4's liveness contract can execute at all
T-1 (confirm keyboard)              ──► T-5, T-9 are testable on a real phone
D-T1 (bot split) ──► T-2 (one resolver) ──► O-T2 (confirm) ──► O-T1 (restart, poller alive)
T-3 (poll timeout) ──► a quiet cycle stops looking like a failure
T-6, T-7, T-8 ──► the screens stop lying (heartbeat, kernel-down, budgets)
D-T2 ──► T-9 ──► T-10
T-11 (honest backlog) ── independent of D-T2, blocked only by T-5's paging
K-1/K-2/K-3 land inside T-0/T-1/T-5/T-8, not beside them
```

**Critical path:** `T-0 → T-1 → T-2 → O-T1`. The first two are small enough to land in one
sitting and are the difference between "a surface that answers" and "a surface that exists".
`T-0` is first because while it returns early, every other Telegram check — including the ones
this plan adds — is dead code on the live instance.

### What this addendum does not own

- **The gateway's Telegram adapter** (stack B, law 10). D-T1 is a boundary contract with it, not
  a change to it. `telegram_dm_topics_enabled` (the old B12) and the gateway's own poll loop stay
  stack B's.
- **O-1..O-4, A-1..A-4, W-1/W-2/W-4** — unchanged and owned above. A-1 (token rotation) touches
  the same file as T-2 and should be done **before** it, so the resolver is written against the
  token that will survive.
- **The three refuted or downgraded review claims** — the duplicate `--json` (K-4), and the
  "Law 2 breach" reading of `doctor.py` (the tree's own precedent is `_notion_mirror`; the real
  defect is K-1's duplication).
- **Delivery receipts.** No Bot API surface proves a phone read anything; R3 accepts that silence
  explicitly and this plan does not invent a mechanism for it.

> ## EXECUTION — 2026-11-23: what landed, and what is still open
>
> Appended, not edited (the dated-record rule). Every row below names the file and the test
> that holds it. Nothing here is committed: the working tree is the change.

### Landed

| row | what changed | where | held by |
|---|---|---|---|
| **T-0** | `_telegram_surface` no longer returns early. A missing or rejected token reports and **continues**; the unit, the poller and the renderer checks all run. The token is one fact about the surface, not a gate on the rest. | `holon/integrity/doctor.py` | `Doctor.test_a_rejected_token_does_not_silence_the_button_checks`, `test_a_missing_token_is_an_error_and_says_where_it_looked` |
| **T-1** | The confirm prompt keeps its keyboard: `[✅ Confirm] [✖ Cancel]` plus the nav, on the message the reader was just told to press again. `editMessageText` with no `reply_markup` **removes** the keyboard — that is why every mutating path dead-ended. | `holon_telegram.py` `_confirm_rows`, `_callback` | `TheTelegramSurface.test_the_confirm_prompt_keeps_the_button_the_reader_must_press` |
| **T-2 (partial)** | Resolution now reports its provenance: `_config` records every path consulted and which one actually supplied the token, and `probe --json` prints it. **The precedence itself is unchanged** — demoting `TELEGRAM_BOT_TOKEN` would change which bot delivers, and that is D-T1's decision, not this row's. | `holon_telegram.py` `_config`, `probe` | `TheAdapterAnswersForItself.test_the_token_value_is_never_in_the_report` |
| **T-3** | `LONGPOLL_TIMEOUT_S = 25`, `SOCKET_MARGIN_S = 10`; the socket is always 35 s and a payload asking more is clamped to the poll. A quiet cycle no longer ends in `read operation timed out` every 31 seconds. | `holon_telegram.py` `Telegram.__init__`, `call` | `TestWhatTheWireActuallyCarries` (socket outlives the poll) |
| **T-4** | The adapter owns `probe --json`: token + **source**, `getMe` identity, poller state, heartbeat age. Doctor **delegates** to it instead of re-deriving the token from its own path list — the duplication that let it verify one bot while the digest left on another. Plus: the serve writes a pulse every poll (including a failed one) and a stale pulse is an **error on an active unit**; code freshness now covers `render.py` as well as the adapter. | `holon_telegram.py` `probe`, `heartbeat`, `_beat`; `doctor.py` | `TheAdapterAnswersForItself` (5), `Doctor.test_a_wedged_poller_is_caught_by_its_own_pulse`, `test_a_fresh_pulse_on_an_active_unit_raises_nothing`, `test_a_poller_that_never_beat_is_not_the_same_as_one_that_stopped`, `test_consecutive_send_failures_are_a_warning_with_the_reason` |
| **T-5** | `nav:<screen>:page:<n>` and `nav:people:dept:<slug>` reach the screen they name; a department tap filters to that department and says so when it is empty. | `holon_telegram.py` `_callback`, `_screen_inner` | `TestEveryButtonReachesItsHandler` (paging, department, refresh, back) |
| **T-6** | `_iso_or_text` passes the stamp's **own** epoch as `now`, so every heartbeat rendered "just now". Now it ages: a three-day-old stamp reads "3 days ago". | `render.py` `_iso_or_text` | `tests/test_tg_render.py` |
| **T-7** | `_KernelDown` + `Bot._k`: a kernel that did not answer renders `absence("kernel_down")` on every screen instead of "Nothing needs you." `_screen` wraps `_screen_inner` and catches it. | `holon_telegram.py` | `TestEveryButtonReachesItsHandler`, `TestWhatTheWireActuallyCarries` (kernel-down) |
| **T-8** | The nav is counted against the button bill **before** the split (90 content buttons + 6 nav buttons used to ship and be refused). `callback_data` is bounded to 64 **bytes** at `_button`, and a clipped value is hashed so two classes sharing a prefix stay distinct; the adapter resolves the hash back over the candidates the kernel just gave it. | `render.py` `_button`, `callback_hash`, `fit`; `holon_telegram.py` `_unclip` | `ChunkBudgetsAreHeld.test_the_nav_rows_are_counted_against_the_button_bill`, `CallbackDataFitsWhatTelegramAccepts` (4) |
| **T-11 (partial)** | `act:show` renders the renderer's **item screen** — title, status, risk, source, intent, id once at the end — instead of a `[:3900]` slice of the kernel's JSON. A write's confirmation lands on the same screen, so the item a reader opens and the item they just approved are one surface. | `holon_telegram.py` `_item_screen`, `_act` | `test_opening_an_item_shows_the_item_and_not_the_kernels_json` |
| **K-1** | One resolver. `doctor` no longer has a second token path; it asks the adapter, which is the only process that knows which token it will use. | `doctor.py`, `holon_telegram.py` | `Doctor.test_the_dashboard_surface_is_checked_as_a_hard_blocker` |
| **K-2** | One send path. `_send()`/`_edit()` own escape, `parse_mode`, the budget and the buttons; `keys=None` leaves a keyboard alone and `[]` clears it. Renderer output is marked pre-formatted (`escape=False`) so screens keep their MarkdownV2 instead of showing backslashes. | `holon_telegram.py` | `TheTelegramSurface` wire-format tests |
| **K-3** | The dead twin is gone. `_fit` moved into `render.py` as `fit()` (the renderer owns `MAX_MESSAGE_CHARS`/`MAX_BUTTONS`), the 64-line `render.chunk` with no caller was deleted, and its five tests were migrated. | `render.py`, `tests/test_tg_render.py` | `tests/test_tg_render.py::ChunkBudgetsAreHeld` |
| **K-4** | No action, as recorded. | — | — |

### Three defects the execution itself found

Recorded because each was a *new* defect introduced by the fix above it, and the guard that
caught each is named — the pattern the regression ledger exists for.

1. **Delegating the token resolution re-introduced a fixed defect.** `doctor` used to scope the
   shared `~/.config/holon/telegram.json` fallback to the instance under check, so a fixture
   never borrowed the operator's live bot token. K-1's delegation moved resolution into the
   adapter, which read the shared config unconditionally — so every test instance made a real
   `api.telegram.org` call with the operator's credential. Caught by
   `Doctor.test_a_healthy_instance_is_clean_once_the_chair_key_exists`; fixed by scoping the
   fallback to instances **under the operator's home**, and held by
   `AdapterFallbackCase`.
2. **A refused write rendered as the item, which reads as "done".** Re-rendering the item after
   `plan approve` was right for a success and wrong for a refusal: the reader saw the unchanged
   item and no error. Held by
   `TestEveryButtonReachesItsHandler.test_a_write_the_kernel_refused_says_it_was_refused`.
3. **The probe inherited the serve's 35-second socket.** Two such calls put 70 seconds inside the
   heartbeat's doctor budget, and a health check slow enough to be skipped is not one. The probe
   builds its own client with `PROBE_SOCKET_S = 8`; held by
   `TheAdapterAnswersForItself.test_the_probe_does_not_inherit_the_serve_s_socket_timeout`.

Also fixed while executing: the serve's pulse was a module constant, so a test run that polled
once would have reset the **live** poller's age to zero and silenced the only check that catches a
43-hour outage. It now follows the offset file the caller already chooses
(`ThePollerLeavesAPulse`).

### Still open, and why

- **T-2's precedence.** Which bot wins is D-T1, which is the Chair's. The code shape is in
  (`_token_from`, `probe`), and the live answer is one `probe` away once D-T1 is ruled.
- **T-11's backlog screens.** Stage-grouped board, the approvals toggle, `window` and `thread`
  are unbuilt. Paging — their prerequisite — is done.
- **T-9 / T-10.** Gated on D-T2. Not started, deliberately.
- **O-T1 / O-T2.** Operator-run: restart the unit, prove a poller holds the token (`probe`
  reports `poller: held`), and name the bot that carries the digest.

### Verification (2026-11-23, 07:1x IST)

| gate | result |
|---|---|
| `tests.test_telegram_surface` + `test_tg_render` + `test_digest_readability` + `test_telegram_token_location` + `test_adapters` + `test_integrity.Doctor` + `TheServeRunsTheCodeOnDisk` | **191 tests, all green apart from 3 `test_adapters.Conformance` clauses** (see below) |
| `holon lint --strict` | **0 errors**, 226 warnings (none on the files this plan touched, except a pre-existing `import.reverse` and the `record.topic` overlap declared above) |
| `tools/tests_first_gate.py` | ok (5 files checked) |
| the live surface, through the new check | `telegram.poller` **error** (nothing consumes the inbox, `@ip_holonc_bot`) and `telegram.buttons` **error** (unit not running) — both previously invisible |
| `holon_telegram.py probe` | `token: yes (from ~/.config/holon/telegram.json)`, `bot: ip_holonc_bot`, `poller: free`, `heartbeat: never` |

**The 3 conformance failures are not this plan's.** `test_adapters.Conformance` fails at its
`execute` clause with "machine checks would run as the Chair user: the isolation boundary is
absent". That is a **peer's in-flight isolation work**, and it is the same feature as the
undocumented `[healing] allow_unisolated_exec` key that `bind.config` reports: a new config key
and a new refusal landed without their doc row and fixture updates. Recorded here so the next
reader does not attribute them to the Telegram surface, and left to their owner.

### The one-line version

The surface can now be **asked** whether it is alive (`probe`), it **says** when it is not
(`telegram.poller`, from the wire and from its own pulse, not from systemd), and every tap lands
on a screen that was rendered rather than dumped.
