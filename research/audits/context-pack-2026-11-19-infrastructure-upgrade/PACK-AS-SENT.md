# CONTEXT PACK — context-pack-2026-11-19-infrastructure-upgrade

## READING CONTRACT

One message, one file: every input this round needs is below. Do not open repository files to re-read
what is already quoted here — that spends your tool calls and adds nothing.

- Cite by anchor: `# SECTION <NAME>` or `# FILE: <path> (lines a,b)`. A finding that rests on a figure
  must name its anchor and keep the figure's evidence class (`[LIVE]`, `[CERT]`, `[IN-SAMPLE]`,
  `[PRIOR]`, `[UNCONFIRMED]`). A figure with no anchor is an assumption: label it one.
- Lens families, where the pack carries them, are instruments, not vocabulary. Naming a lens earns
  nothing; the move the lens forces is the finding.
- If a number you need is absent, say which one and continue under a stated assumption. The report is
  judged on structure, arithmetic and falsifiers, not on filling gaps with plausible values.


# SECTION A-DELTA

# FILE: research/audits/context-pack-2026-11-19-infrastructure-upgrade/A-DELTA.md (lines 1,85)

# A-DELTA — what is new since the round of 2026-11-19T15:24

This round exists because the previous one left two of its own inputs falsified. Every line below is
a measurement with its owner, not a conclusion.

## D1. The previous reply's structural findings, and what verification did to them

The round `context-pack-2026-11-19-agentic-experience` replied at 15:37 (33,292 bytes, Hydrogen at
xhigh). Its subject check passed: the token `Holon` appears 45× in that pack and 61× in the reply,
`kernel` 19×/21×, `32 units` 6×/13×. Its six sections were bottlenecks, redundancies, fragmentation,
integration gaps, the upgrade question, and what is structurally invisible.

Each finding was then re-derived against the tree. The verdicts:

| the reply's claim | re-derived | verdict |
|---|---|---|
| the pack's "13 module names vs 11 files" in `holon/execution/` is a fragmentation signal | `ls holon/execution/*.py \| grep -v __init__ \| wc -l` on a pristine `git archive HEAD` = **21** | the discrepancy is real; **both numbers in the pack were wrong** |
| B-ASK says "five-laws core", AGENTS.md says eleven | `grep -cE '^[0-9]+\. \*\*' AGENTS.md` = **10** | the inconsistency is real; **both numbers were wrong** |
| Law 7 binds one-directionally (org term → mechanism, never the reverse) | `bind.config` and `ref.guard` are both one-way | **verified** |
| five single points of serialisation: one Chair key, one agent UID, one broker, one heartbeat, single-writer SQLite with a sequential hash chain | each named in `A-STATE`/`E-ANALYSIS` of the prior pack as deliberate | **verified as design** |
| queue depth for Chair approvals and incidents is unmeasured | zero figures in that pack's EVIDENCE | **verified** |
| no merge/split/delete mechanism for units (L7 has no baseline) | `bylaws sync` counts declared units only | **verified** |
| **no test crosses a seam with the far side's real artifact (L4)** | `tests/test_push_and_schedules.py` dispatches through a driver end-to-end and never enters the isolation runner or broker; no test greps for one | **verified, and load-bearing for this round** |

The reply's own answer to "the single change" was to make L4 real. This round does not assume that is
right; it asks.

## D2. Two figures in the prior pack were falsified by re-derivation

- `E3` claimed `11 modules in holon/execution/`, class `[LIVE]`, population "the directory", basis
  "`ls holon/execution/*.py` minus `__init__`". Re-run on a pristine archive at `b6fa3f2`: **21**.
- The law count was given as both "five" (B-ASK) and "eleven" (A-STATE, E5). Counted: **10**.

Both were carried by a pack whose reading contract asks the reviewer to keep each figure's evidence
class. A `[LIVE]` figure that is wrong on re-derivation is worse than an absent one, because it is
the class the reviewer is told to trust most.

## D3. W5 closed, with commits

| row | commit | guard |
|---|---|---|
| W5.1 tick's exclusive lock | `4a94357`, `e08dda1` | `tests/test_tick_lock.py` (6) |
| W5.2 AD contract pack | `47b79f0` | `tests/test_ad_frontmatter.py` (9) |
| W5.3 import-direction gate | `3b5f6ef`, `7109123` | `tests/test_import_direction.py` (22) |
| W5.4 genome layer row | in `d996468` | verified at `docs/ARCHITECTURE.md:103` |
| W5.5 scrub exemption | in `d996468` | convention at `holon/integrity/lint.py` ~1706 |

One error stands at HEAD: `ad.bound` on `docs/decisions/AD-006`. `genome rec amend` is refused
(`records.mode is immutable`), `rec supersede --by AD-007` is refused (no such record), and
`genome ad` mints with `Status: Active` — so clearing it is a ratification, not an edit.

## D4. The register was reconciled against the tree

Eight of the register's twelve "open" rows were already closed, and two were mis-scoped:

- closed with a named mechanism: H23, H24, H25, H26, H28, H29
- closed by a **different** mechanism than the row asked for: H30 — `NoDeadVocabulary` still scans
  only `holon/` and `tests/` and passes, because `DIGEST_DECISION` now has in-kernel readers; the
  non-kernel surface is `pack_surface`'s job
- kernel half done, rest belongs to the DSH Command Center: H19
- **H11 re-scoped**: the kernel half is guarded; "no employee is bound to jcode" is a runtime
  observation, and law 10 forbids attributing it to the distribution
- **H22 re-scoped**: the charter is `$HOLON_HOME/bylaws/units/browser.toml` — instance law

## D5. The two drives have never been audited

The prior pack and reply contain **zero** occurrences of `Agape` and zero of `Eros`. Measured state:

- `evolution_intake_every_min` defaults to `0` (`holon/execution/service.py:333`), so the intake is
  disarmed; `service.py:5149` returns `[]` when it is 0
- `holon/integrity/balance.py` exposes `reading()` and `brief()` and **gates nothing**; its only
  caller is `holon/cli.py:725-726`, which prints
- `holon/execution/variation.py` holds 35 functions — the Differentia, the Assay and the gates
- `holon/execution/{automations,failure,manifest,portability,ventures,config,policy}.py` were added
  to the map since the prior round

So the self-healing drive has a running mechanism and the self-evolving drive has an unarmed one,
and nothing has ever weighed the two against each other from outside the system.

## D6. What is excluded from this pack

Operator-private state, credentials, and untracked scratch are not packed. The nine untracked records
under `docs/design/` (operator-owned, dated 2026-11-16 and 2026-11-18) are excluded by name: they are
the operator's own overlay content, and their 105 `record.status` / 69 `scrub.home` warnings are a
property of that overlay rather than of this distribution.

# SECTION B-STATE

# FILE: docs/design/2026-11-19-outline-plan-remaining-gaps.md (lines 467,742)

## 13. After W5 — the remaining gaps, measured

**Status:** `proposed` · **Date:** 2026-11-19 · **Owner:** the operator (the Chair), with
agent-executable work named per row.

This plan supersedes nothing. `2026-11-19-outline-plan-remaining-gaps.md` keeps its record: its W1
(five measured defects), W3 (HOLON-MEM v2, four batches), W4 (four rows, two Chair-gated) and W5
(five rows, one Chair-gated) are closed there with their evidence. What follows is what remains
**after** those, measured at `628d5db`.

---

## 1. What this plan is

Three lists, in decreasing order of how much agency anyone but the Chair has over them:

| class | who acts | how many rows |
|---|---|---|
| **A** — unblocked engineering | an agent, now | 4 |
| **B** — the Chair's decisions | the Chair | 12 |
| **C** — not this repository's | nobody here | 3 |

The reason for the split is the finding in §2: **most of the register's open rows are already done**,
and planning new engineering on top of a stale register is how a programme ends up rebuilding what it
already has.

---

## 2. Measured position — the register is stale

`TODO.md` shows **12 open** and **3 blocked** rows out of 30. Measured against the tree at `628d5db`,
**eight of the twelve "open" rows are closed**, each by a named mechanism with a passing test:

| row | register says | measured | evidence |
|---|---|---|---|
| **H23** | open — the loop's synthesis is blind; AGENTS.md unreadable | **done** | the retro brief carries the department's numbers and the intent names no command an observe fence forbids (`tests/test_token_economy.py::ARetroGetsItsNumbers`, both directions); AGENTS.md is 14.5 KB and the ledger is its own 395 KB file read by both consumers |
| **H24** | open — the adapter offer | **done** | `9e0c08d` + `tests/test_adapter_docs.py`; the prose, the table and the installer files are compared by a test that parses each document's stated count |
| **H25** | open — `@file` and genesis idempotency | **done** | `7525a66` + `tests/test_cold_start.py`; `@path` resolves cwd-then-`$HOLON_HOME` and refuses naming both, and `hire` is idempotent on `(dept, slot)` via `0036` |
| **H26** | open — the baseline `ref.guard` error | **done** | `holon lint --strict` reports **zero** `ref.guard` findings on a pristine archive |
| **H28** | open — pin the idle-wake property | **done** | `tests/test_aos_resilience.py::ADueWakeWithNothingToClaimRunsNoDriver` |
| **H29** | open — `test_rule_coupling.py` not hermetic | **done** | `a6fefea`; `INSTANCE` reads `HOLON_TEST_INSTANCE` and the corpus tests are env-gated, so no live instance is opened read-write |
| **H30** | open — the vocabulary guard misses `adapters/` | **done by another mechanism** | `NoDeadVocabulary` still scans `holon/`+`tests/` only, and passes, because `DIGEST_DECISION` now has in-kernel readers (`vocab.py:219`, `lint.py:2177`); the non-kernel surface is covered by `pack_surface`, which is the right mechanism for it |
| **H19** | open — the Command Center's gap list | **kernel half done** | the manifest carries typed `args` and `offerable`, and the console derives its catalogue from it; the finding→remedy buttons and the adapter-status resource are the DSH Command Center's (§6) |

Two more rows turn out to be **mis-scoped rather than open**, and the plan says so instead of
sending an agent to edit the kernel for them:

- **H11** (the jcode seam). The kernel half is fixed and guarded — the run-token claim was re-proved
  false, the README's env claim was corrected, and `test_the_run_token_reaches_a_stdio_mcp_server`
  plus `test_an_unknown_run_token_is_refused_rather_than_falling_back` carry it. What the row calls
  "remaining" is that **no employee is bound to jcode**, which is an operator act, not a code change.
  Law 10 forbids attributing a runtime observation to the distribution, so the row is re-scoped, not
  closed by an agent.
- **H22** (the browser charter). The charter lives in **`$HOLON_HOME/bylaws/units/browser.toml`** — an
  instance file, and a law (`category = "surface"`, `tier = "core"`). The register itself says the
  ruling "was deliberately not made by a maintainer". This is not kernel work at all, and a plan that
  put it in a kernel stream would be inventing work.

**The residue that is genuinely open:** H20 (two of the Command Center's four decisions), H27
(`holon onboard`, Chair's D1–D3), H2/H3/H6 (blocked on runtime halves), and the Class A rows below.

---

## 3. Class A — unblocked engineering

Four rows, no decision required. Ordered by value per hour.

### A1 — reconcile the register with the tree

Close H23, H24, H25, H26, H28, H29, H30 and H19's kernel half, each with the evidence in §2 cited in
the row. Re-scope H11 and H22 to name their real owner.

*Why first.* Every plan that reads the register inherits eight phantom rows. This is the cheapest
thing in the document and it makes every later row trustworthy.

*Acceptance.* `TODO.md`'s open count drops from 12 to 4, each closure naming a commit and a test, and
H11/H22 each naming the stack or the instance they belong to.

*Coordination.* `TODO.md` is a shared file and was dirty from concurrent writers in every round of
the previous plan. `scripts/genome status` is the supervised transition and rewrites the file; do
this in one pass on a quiet tree, not piecemeal.

### A2 — `NoDeadVocabulary` does not scan `adapters/`

The row is functionally closed (§2), but by lint rather than by a test, and law 9 says tests first for
a change to the contract. `tests/test_core.py::NoDeadVocabulary` reads `holon/` and `tests/`; the
adapter tree is read by `pack_surface` and by no test.

*Acceptance.* the guard scans `adapters/` and `install.py`, and fails if a `vocab` member loses its
last reader there; `pack_surface` stays the lint-side backstop rather than becoming the only check.

*Falsifier.* if widening the guard produces findings that are not real (constants whose only reader is
a doc), the guard is the wrong mechanism and `pack_surface` should stay the sole one — record that
and close the row instead of forcing the test.

### A3 — the dream engine's report has no reader

`holon dream report <id>` emits JSON and the six-tab HTML / Notion surface is deferred by design.
W3.3 left the engine proposing rows nobody has looked at. That is fine for one instance and wrong as
a permanent state: a pass that runs and is never read is the unattended write the module exists to
avoid.

*Acceptance.* a first real `dream run` on an instance, its proposals reviewed by a human, and the
outcome recorded — accepted, rejected, or "the pass is not worth running", each with the reason.

*This row needs an instance, not a code change.* It is the one Class A row that is really a request
for a decision about cadence.

### A4 — a stale register is itself a defect class

The eight phantom rows are not a one-off. Nothing in the system notices that a row's acceptance has
been met: `ref.guard` checks that a ledger row names a test that exists, not that the test still
asserts what the row claims.

*Acceptance.* either a check that a `done` row's guard still exists and passes, or an explicit
statement in `AGENTS.md` that the register is hand-maintained and a stale row is expected. Do not
build the first without measuring how many rows it would fire on.

---

## 4. Class B — the Chair's

Twelve decisions. Each is stated as the question, what it unblocks, and what leaving it costs. None
is agent work, and the previous plan's discipline holds: **a row here is not a row an agent may
implement to make a gate go green.**

### B1–B6 — the carried-over gates

| id | decision | unblocks | cost of leaving it |
|---|---|---|---|
| **D1** | where the Agape→Eros edge lands: `repair` (Agape, current) or `variation` (Eros) | W2.1, W2.2 | the mechanism keeps its name and its verb disagree; the self-healing drive cannot hand work to the self-evolving one at all |
| **D2** | the arbiter's rule: proportional with per-drive floors, plus an integrity-debt freeze | W2.2, W2.3 | `balance.py` computes four readings and gates nothing, so the plasticity cap stays withdrawn and unreplaced |
| **D3** | whether `record.*` findings fail `--strict` on an overlay | the manifest's bite on the operator's own tree | a false red on the operator's content, which is the gate nobody reads |
| **D4** | whether census and redundancy belong on the heartbeat | periodic detection of orphaned and unconsumed classes | census stays deliberate and manual |
| **D5** | whether a migration should require an explicit step rather than riding on DB open | the outage class, permanently | any writable key can run a schema change as a side effect of starting |
| **D6** | **the `--strict` contract:** fail on warnings, clear the 223, or amend AGENTS.md to "zero errors" | W5.6, and the gate's honesty | the gate's meaning stays ambiguous, and AD-006 has no ruling to sit under |

### B7 — ratify AD-007, superseding AD-006

The concrete blocker on the gate. `holon lint --strict` exits 1 on `ad.bound` for AD-006, and every
repair path is closed (§5 of the previous plan's W5.2 row; re-verified this round: `genome rec amend`
is refused because `records.mode is immutable`, `rec supersede --by AD-007` is refused because AD-007
does not exist, and `genome ad` mints with `Status: Active`, so minting is ratification).

*To unblock:* mint **AD-007** superseding AD-006, with the falsifier *"a fifth axis appears in the
ratified model, or the core stops being three processes"* and a note that the four axes live
operator-side rather than in the kernel. Then `genome rec supersede AD-006 --by AD-007` and archive
AD-006 with a tombstone.

### B8–B9 — H20's remaining two

The Command Center red-team reserved four; two are already made by the code. The two open:

- **B8** whether the kernel's `--supervisor` keeps a shell. It does today (`shell=True` in the
  supervisor conformance) — the trap the dashboard-side fix closed but the kernel-side root left open.
  A remote-command path is a contract the Chair owns.
- **B9** whether `holon.toml` governance is the instance's or the kernel's.

### B10–B12 — `holon onboard` (H27's D1–D3)

One kernel command whose every step derives from live state. The row's three decisions are the
Chair's; the engineering is specified and waiting on them.

### Also Chair-side, recorded not planned

H2, H3 and H6 stay `blocked`: each waits on a client or runtime half outside this repository (the
deferred-tool index, holarchic config inheritance, the Notion surfaces). The previous plan's
measurement stands — the kernel halves have shipped and been consumed.

---

## 5. Class C — not this repository's

| row | why it stops here |
|---|---|
| **H19's console half** — finding→remedy buttons, the adapter-status resource, the hard-coded `seeded` pill, driver detail | the console is the DSH Command Center. This repo publishes the typed manifest and `offerable` it derives from; the panels are not here |
| **H11's operational half** | "no employee is bound to jcode" is a statement about a runtime. Law 10: a finding about one stack is never evidence about the other |
| **H22's charter text** | `$HOLON_HOME/bylaws/units/browser.toml` is instance law, and the register says the ruling was deliberately not a maintainer's |

---

## 6. Sequencing, and why

```
A1 (reconcile)  ──┬──> A2 (widen the vocab guard)
                  ├──> A4 (a stale row is a defect class)
                  └──> then: the register's 4 real open rows are all Chair-gated
B7 (AD-007)     ──> the gate reaches 0 errors
B1/B2 (D1/D2)   ──> W2.1 ──> W2.2 ──> W2.3 (Branch E arming)
B6 (D6)         ──> W5.6, and what `--strict` means while a true finding stands
```

**A1 before everything**, because eight phantom rows distort every later estimate.

**B7 before B6**: D6 is the general question, AD-006 is its first instance. Deciding the general rule
with a concrete case in front of you is a better decision than deciding it in the abstract.

**D1 before D2 before Branch E, in that order and no other.** The edge's routing decides which drive
receives the recurring finding; the arbiter decides how the two drives share the ceilings; arming the
intake before both exist would produce a stream of grafts with no arbiter to weigh them.

---

## 7. Falsifiers — what would make this plan wrong

1. **The register is not stale; it is a work queue that was never meant to be closed.** If the
   convention is that rows stay open until the operator signs them off, then A1 is wrong and the
   register is behaving as designed. *Test:* ask whether any row has ever been closed by an agent
   without the operator's sign-off. If none has, A1 becomes a request to change the convention.

2. **H30's "done by another mechanism" is wrong because `pack_surface` does not cover the same
   ground.** If a `vocab` member can lose its last adapter reader with no finding from any pack,
   A2 is not optional. *Test:* delete an adapter's use of a vocab member and run the gate.

3. **A4 would fire on most rows.** If a "the named guard still passes" check fires on rows whose
   acceptance is prose rather than a test, it is noise and should not be built. *Test:* measure
   before building, as the row says.

4. **A3 is not needed because the dream engine is not meant to run unattended at all.** If the
   operator's intent is that a dream is always a deliberate act, then the row is already satisfied by
   the default (`enabled = false`, `auto_commit = false`) and should be closed, not worked.

---

## 8. What this plan deliberately does not do

- **It does not implement D1, D2 or D6.** The previous plan's rule holds: a Chair-gated row is not a
  row an agent may implement to make a gate go green.
- **It does not re-open any of the Chair's four standing decisions** (`docs/STATUS.md` §3).
- **It does not touch the operator's other system.** Law 10 again: no finding here is evidence about
  the venture runtime, and no row in this plan asks for one.
- **It does not rebuild what §2 shows is already built.**

---

## 9. Progress

Nothing executed yet — this record is `proposed`. Each row, when executed, is appended here with its
commit, its guard's test name, and the `lint --strict` line.

**W5.5 residue executed (2026-11-19, `78f8d18`), re-measured at `628d5db`+1.** The scrub backlog the
round-2 audit opened had 97 findings; 29 were agent-fixable and are now closed:

| class | findings | fix |
|---|---|---|
| `tools/` (16 files) | 21 | every hardcoded `~/.agents/skills/life-os-notion` path now `expanduser("~")`; all 16 compile |
| `tests/` (3 files) | 5 | synthetic/env-gated paths; the two chat ids were the Chair's real channel, now synthetic |
| my own W5.5 guard | 1 | planted a literal `/home/someone/` in its own text — an error on a universal checkout; assembled at runtime now (the W3.1 lesson) |
| dated records | 69 | **not fixed, by design** — AGENTS.md: never edit a record past its status line. Downgraded to warnings; the overlay decision is the Chair's (B6-adjacent, and the record count is now the largest warning class) |

Gate: `scrub.home` 0 errors / 69 warnings (was 97); the remaining 69 are the dated-record class the
plan's §4 (B-series) already names as the Chair's to move. `tests.test_isolation` 56/56, the scrub
guards 2/2, `tools/*.py` all compile.

**Agentic-experience round (2026-11-19, Hydrogen `gemini-4-hydrogen` xhigh) — verified and adopted
(`611c552`).** A fresh-context review of the kernel's agentic experience (bottlenecks,
redundancies, fragmentations, integration gaps) returned 33,182 chars; the reply was subject-checked
(37 `holon` hits vs the pack's 38). The pack's own figures were wrong (11 execution modules vs the
tree's **21**; 11 laws vs **10**), which the review inherited — and its sharpest finding is
stronger for it: the hand-maintained module map had drifted 13-vs-21. Four adoptions:

| id | adoption | commit |
|---|---|---|
| A1 | AGENTS.md's map: the 8 missing execution modules now have a row | `611c552` |
| A2 | ARCHITECTURE.md: the hash chain serializes by design — the tamper-evidence tradeoff and the scale at which it becomes a ceiling, stated | `611c552` |
| A3 | lint `bind.actor` (law 8): every command declares its actor class; 180/180, now guarded (`TestLaw8ActorGuard`, mutation-proved) | `611c552` |
| A4 | the round record: `VERIFICATION.md` (7 confirmed, 2 refuted, rest unknowable) | `611c552` |

Filed, not fixed: the **no-merge/split/delete signal for units** (the review's exact instrument
list — import DAG/SCCs, co-change census — is the right next measurement; it is the largest
remaining agent-executable item and belongs beside A2 in this plan); the census backlogs
(`record.status` 105, `scrub.home` 69 dated records) stay the census crew's / the Chair's.

**This section is the successor to §1–§12.** Those rows are closed with their evidence above;
§13 is what remains after them, and it is the one owner of the question -- a second file with
the same title would trip `record.topic`, which is right: one plan per question.

# SECTION C-ASK

# FILE: research/audits/context-pack-2026-11-19-infrastructure-upgrade/C-ASK.md (lines 1,44)

# C-ASK — the question this round asks

**Is the sequencing in the subject's own plan the right one, and if not, what is the smallest ordered
set of changes that most improves the agentic experience?**

The plan under review is `docs/design/2026-11-19-outline-plan-remaining-gaps.md` §13, carried in
full at `# SECTION B-STATE`. It sorts the remaining work into three classes and argues an order.

The reviewer is asked to attack the order, not to restate it. Concretely:

1. **Which row is mis-ranked?** The plan puts "reconcile the register" first on the grounds that eight
   phantom rows distort every later estimate. Is that the highest-value first move, or is it
   bookkeeping that delays the thing that matters?
2. **Is "make L4 real" the right first engineering change?** The previous reviewer said it was the
   single change that most improves the agentic experience. This round asks whether that is correct
   *given* the rest of the plan, or whether something else dominates it.
3. **Where is the upgrade's actual critical path?** Not the dependency order the plan asserts, but
   the order in which a change makes later changes cheaper or more expensive.
4. **What is the plan structurally unable to see?** The previous round listed five classes of problem
   a staged batch graph cannot observe. Which of those does the *upgrade plan itself* also fail to
   see?

## What the reviewer must not do

- **Do not assume the two drives should be armed.** `[cadence] evolution_intake_every_min` is `0` by
  design and the Chair has not ruled on the edge's routing. A recommendation to "turn it on" is an
  answer to a question this round did not ask.
- **Do not treat a figure without an evidence class as ground truth.** Every figure in
  `# SECTION E-EVIDENCE` carries a class and an owner path. A figure whose class is `[PRIOR]` was
  measured before this round and may have moved.
- **Do not fill a gap from plausibility.** If the pack does not contain what a claim needs, say "not
  in evidence".

## The output wanted

A ranked list, longest lever first, where each item names:

- **the change**, in one sentence a maintainer could act on;
- **what it unblocks** — which other rows become cheaper, or which stop being guesswork;
- **its cost**, including what it makes slower;
- **what it does not fix** — the previous round was explicit about this and it was the useful part;
- **what would falsify it** — the measurement that would prove the item was the wrong priority.

An item with no falsifier is an opinion, and the reviewer should say so.

# SECTION D-LAW

# FILE: AGENTS.md (lines 52,72)

## Laws (enforced by `holon lint`, `holon doctor` and the tests)

1. **Stdlib only** under `holon/`.
2. **No harness named under `holon/`.** Harness specifics live in `adapters/`.
3. **One writer per database.** Other capabilities' databases are opened read-only.
4. **Status changes go through `Work._set`**, which logs a hash-chained event. The one exception is `Work.replan`, which reopens a **terminal** work (`failed` → `open`): `_set` refuses every transition out of `done`/`failed`/`cancelled` and a Chair replan is exactly that transition, so it writes the row and its event directly. That is deliberate and load-bearing — the alternative is a failed work the Chair cannot reopen — but it means the hash-chained event for a reopen is written by hand rather than by the primitive, so anything asserting on the chain must not assume `_set` is the only writer.
5. **Enumerations come from `vocab.py`; result shapes from `contract.py`.** Copies fail lint.
6. **Schema changes are new migration files.** An edited applied migration fails lint.
7. **Every org term binds to a mechanism** in the INTENT and BYLAWS tables.
8. **Every command declares its actor class** in the registry.
9. **Tests first** for any change to the graph, the contract, security or drivers.
10. **Two stacks, never one system.** This repository — the `holon` kernel, this overlay and the
    `project-genome` skill — is **A**. The Chair's production venture runtime (Paperclip, ZeroClaw,
    the Hermes organism, the VPS) is **B**. They share vocabulary ("departments", "operations",
    "employees", "ventures") and **nothing else**. A finding about one is never evidence about the
    other: a gap in A is A's to close, an outage in B is B's, and A's work never waits on B. The
    bridge between them (the ventures import) is a **separate, Chair-gated program**, not A's
    critical path. Read the dated `docs/design/` records in your own overlay — the operator's
    2026-10-20 A-side boundary record is where the scope statement and the gap list live — before
    reporting anything about "the organism", "the ventures" or "the migration".


# SECTION E-EVIDENCE

# FILE: research/audits/context-pack-2026-11-19-infrastructure-upgrade/E-EVIDENCE.md (lines 1,82)

# E-EVIDENCE — measured for this round, each with its class and owner

Classes: `[LIVE]` measured on the tree at `b6fa3f2`, this round. `[CERT]` fixed by a committed
artefact. `[PRIOR]` measured in an earlier round and not re-derived here. `[UNCONFIRMED]` no
measurement exists.

## E1 — the authored surface

| measure | value | class | population | basis | owner |
|---|---|---|---|---|---|
| modules in `holon/core/` | 5 | `[LIVE]` | authored `.py`, `__init__` excluded | `ls` | `holon/core/` |
| lines in `holon/core/` | 1,447 | `[LIVE]` | same | `cat` | `holon/core/` |
| modules in `holon/execution/` | 21 | `[LIVE]` | same | `ls` | `holon/execution/` |
| lines in `holon/execution/` | 14,366 | `[LIVE]` | same | `cat` | `holon/execution/` |
| modules in `holon/capabilities/` | 8 | `[LIVE]` | same | `ls` | `holon/capabilities/` |
| lines in `holon/capabilities/` | 3,193 | `[LIVE]` | same | `cat` | `holon/capabilities/` |
| modules in `holon/integrity/` | 14 | `[LIVE]` | same | `ls` | `holon/integrity/` |
| lines in `holon/integrity/` | 7,064 | `[LIVE]` | same | `cat` | `holon/integrity/` |
| lines in `holon/vendor/genome.py` | 8,645 | `[CERT]` | one pinned file | `wc -l`; sha256 in `holon/capabilities/kb.py` | `holon/vendor/` |
| test files | 103 | `[LIVE]` | `tests/*.py` | `ls` | `tests/` |
| test lines | 37,912 | `[LIVE]` | same | `cat` | `tests/` |

Exclusion named beside the number: generated residue (`__pycache__`, build output) is not counted, and
neither are the nine untracked operator-owned records under `docs/design/`.

## E2 — the laws

`10` numbered laws, class `[CERT]`, population "the numbered items in `AGENTS.md` §Laws", basis
`grep -cE '^[0-9]+\. \*\*' AGENTS.md`. The prior pack said both "five" and "eleven"; both were wrong.

How many have a *running* mechanism rather than a prose statement: **not measured**. `[UNCONFIRMED]`.

## E3 — the gate

| measure | value | class | owner |
|---|---|---|---|
| `holon lint --strict` on a pristine archive | 1 error, 132 warnings | `[LIVE]` | this round, `git archive HEAD` |
| the one error | `ad.bound` on `docs/decisions/AD-006` | `[LIVE]` | `holon/integrity/lint.py::pack_ad` |
| warnings by rule | `record.status` 77, `scrub.home` 10, `genome.*` 11, `record.topic` 7 | `[LIVE]` | pristine archive |

On the working tree the same command reports 199 warnings, the difference being the untracked
operator records named in `# SECTION A-DELTA` D6.

## E4 — the two drives

| measure | value | class | owner |
|---|---|---|---|
| `evolution_intake_every_min` default | `0` (disarmed) | `[CERT]` | `holon/execution/service.py:333` |
| the intake's behaviour when 0 | returns `[]` before collecting | `[LIVE]` | `holon/execution/service.py:5149` |
| `balance.py` readings | `reading()`, `brief()` — report only | `[LIVE]` | `holon/integrity/balance.py:509,539` |
| `balance.py` callers | one: `cli.py:725-726`, which prints | `[LIVE]` | `holon/cli.py` |
| functions in `variation.py` | 35 | `[LIVE]` | `holon/execution/variation.py` |

No measurement exists of the two drives' relative throughput, queue depth, or starvation. `[UNCONFIRMED]`.

## E5 — the seams

| seam | crossed by a test with the far side's real artifact? | class | owner |
|---|---|---|---|
| prepared run → the runtime | yes, end-to-end through a driver | `[LIVE]` | `tests/test_push_and_schedules.py::PushMode::test_dispatch_through_driver_end_to_end` |
| the kernel → the isolation runner | **no** | `[LIVE]` | no test names `isolation` in that file |
| the kernel → the broker | **no** | `[LIVE]` | same |
| a harness adapter → the kernel | partial: 16 conformance tests for one adapter | `[LIVE]` | `tests/test_deepseek_harness.py` |
| `capabilities/memory` → `memory.db` | yes, through the real store | `[PRIOR]` | W3 batches |
| the import-direction rule | yes, planted fixtures | `[CERT]` | `tests/test_import_direction.py` |

## E6 — the register

| measure | value | class | owner |
|---|---|---|---|
| register rows | 30 | `[LIVE]` | `TODO.md` |
| marked open before this round | 12 | `[LIVE]` | `TODO.md` |
| of those, closed by measurement | 8 | `[LIVE]` | `# SECTION A-DELTA` D4 |
| genuinely open and agent-executable after reconciliation | 4 | `[LIVE]` | `# SECTION B-STATE` §13 |
| Chair-gated | 12 | `[LIVE]` | `# SECTION B-STATE` §13 |

## E7 — what has never been measured

- queue depth for Chair approvals, and for incidents opened by `holon doctor` `[UNCONFIRMED]`
- whether all ten laws have a running mechanism, as opposed to a prose statement `[UNCONFIRMED]`
- the two drives' relative throughput `[UNCONFIRMED]`
- per-unit invocation and outcome counts for 31 of the 32 units `[UNCONFIRMED]`

# SECTION F-ANALYSIS

# FILE: research/audits/context-pack-2026-11-19-infrastructure-upgrade/F-ANALYSIS.md (lines 1,101)

# F-ANALYSIS — the artefact under review: the kernel's shape, and the seams in it

This is description, not argument. Where a claim about the shape exists only as prose, it says so.

## F0 — what the subject is, in its own words

The Holon kernel is an **agentic-organisation runtime**: a Chair directs an organisation of eleven
departments and employees, each employee is a claim on a work item, and the work graph stages every
item from `research` through `retro`. It is not a single application and it is not a pipeline for one
job — it is the runtime that runs an organisation of agents, and the thing being upgraded is the
runtime itself, not any one use of it.

That matters for this round's scope: a finding about one department's pipeline is a finding about a
tenant of the runtime, not about the runtime.

## F1 — the layers, and their declared direction

`docs/ARCHITECTURE.md` draws `cli → execution → {core, capabilities, integrity}`. Measured rank
(`holon/integrity/imports.py`): `bylaws` and `core` at 0; `capabilities` and `integrity` at 1;
`execution` at 2; `cli` and `mcp` at 3.

Module-scope upward edges, measured: **2**, both deliberate and both asserted by a test —
`capabilities/context.py → holon.execution.work` (the `Work` type) and `integrity/doctor.py →
holon.execution` (a checker that reads what it checks). Everything else upward is function-local,
which is the codebase's deliberate cycle-breaking idiom.

The prior round was told "13 module names vs 11 files" and built a fragmentation finding on it. The
real figure is 21 files, and the prior pack's own `[LIVE]` class was wrong.

## F2 — the single points of serialisation

Named in `# SECTION A-DELTA` D1 as verified design. What each one has behind it:

| chokepoint | what queues behind it | queue depth measured? |
|---|---|---|
| one Chair key per instance | terminal-work replans; failing-check incidents | no |
| one agent UID | every agent-executed process crosses the trust boundary as one identity | no |
| one broker | every organisational read, state transition, capability call from an agent | no |
| one heartbeat (`doctor_every_min`) | every live-state check and its incidents | no |
| single-writer SQLite + sequential hash chain (`Work._set`) | every status change across 32 units, 64 services, 15 loops | no |

The last row is the one the prior round added on its own initiative, and it is the one with the
widest blast radius: the chain is a *sequence*, so a status write cannot be reordered or parallelised
without breaking the property the chain exists to provide.

## F3 — the two drives, as code

**Agape (integrity).** `holon/integrity/` is 14 modules and 7,064 lines. It has a rubric
(`lint.py`), live-state checks (`doctor.py`), conformance (`conformance.py`), backup/restore, and the
balance reader. It runs: the heartbeat calls `doctor` every `doctor_every_min`, and `lint --strict` is
the gate.

**Eros (evolution).** `holon/execution/variation.py` holds 35 functions — a Differentia, an Assay,
and gates. `evolution_intake_every_min` is `0`, so the intake never runs. `balance.py` reads four
measures and gates nothing; its only caller prints them.

So the two drives are not symmetric: one is armed and the other is not, and the only place that could
weigh them against each other produces a paragraph for a human to read.

## F4 — the seam inventory

A **cross-seam test** is one whose far side is the real thing: the isolation runner running as a real
process, the broker being the real broker, the runtime's own files arriving in the kernel's `submit`.
A fixture that imitates the far side is not a cross-seam test, however large it is. The distinction is
what `# SECTION E-EVIDENCE` E5 counts, and it is the distinction the plan's second row rests on.

**False-green confidence** is the failure this whole section is about: a suite that is green because
the far side was stubbed, over a seam that has never run. It is not a hypothetical — the prior
round's strongest finding was that this kernel's confidence is of exactly that kind, and `# SECTION
E-EVIDENCE` E5 says which seams have earned their green and which have not.

Each row is a place where two sides can disagree without anything failing.

| seam | the two sides | what catches disagreement today |
|---|---|---|
| prepared run → runtime | `service.py` writes; the driver reads | an end-to-end test through a real driver |
| kernel → isolation runner | `isolation.py` builds the plan; the runner executes | **nothing that runs** |
| kernel → broker | `isolation.py` exposes; agents call | **nothing that runs** |
| adapter ↔ kernel | `adapters/<name>/` and `drivers.py` | 16 conformance tests for one adapter; other adapters unverified |
| contract ↔ schema | `core/contract.py` generates both | generation, so they cannot disagree — but `holon/mcp.py`'s tool schemas are hand-declared and are not generated from it |
| config key ↔ its documentation | `code/config` and `docs/BYLAWS.md` §6 | `bind.config` fails an undocumented key name; it does not fail a *changed meaning* |
| status ↔ chain event | `Work._set`, with `Work.replan` as the deliberate exception | the chain itself; anything asserting on it must not assume `_set` is the only writer |
| org term ↔ mechanism | `docs/INTENT.md`, `docs/BYLAWS.md`, the registry | `bind.*` and `ref.guard`, both one-directional |

## F5 — what the plan schedules work for, and what it does not

Scheduled: register reconciliation, the vocabulary guard's reach, the dream engine's first real
reader, a stale-row defect class, AD-007, D1–D6, `holon onboard`, and the two drives' routing and
arbiter.

Not scheduled and not measured: a merge/split/delete mechanism for units; queue depth for approvals
or incidents; whether each of the ten laws has a running mechanism; per-unit invocation and outcome
counts for 31 of 32 units; any statement about the two drives' relative throughput.

## F6 — the constraint the upgrade has to survive

`AGENTS.md` law 10: this repository is stack **A**; the operator's venture runtime is stack **B**; they
share vocabulary and nothing else. A finding about one is never evidence about the other. Any upgrade
step whose evidence comes from a runtime is inadmissible here — which is why `# SECTION E-EVIDENCE`
carries no runtime measurement at all, and why several rows read `[UNCONFIRMED]` rather than borrowing
a number from the other side.

# SECTION G-LENSES

# FILE: research/audits/context-pack-2026-11-19-infrastructure-upgrade/G-LENSES.md (lines 1,33)

# G-LENSES — instruments, each required to name one finding

A lens earns nothing by being named. Each one below forces a move, and the move is the finding.

**L1 — Delete test.** Take each law in `# SECTION D-LAW` and delete it. What breaks that nothing else
catches? A law whose deletion changes no behaviour is prose. The prior round ran this and reported
that Law 9's deletion changed nothing observable — test that claim against this pack, do not inherit
it.

**L2 — Single source.** For every property enforced in two places (a schema and a doc, a key and its
description, a status and its chain event), name the place that would drift silently. A property with
two enforcers has one that is decoration.

**L3 — Queue depth.** For each single point of serialisation in `# SECTION F-ANALYSIS`, name what
queues behind it and what the queue's depth would be at ten times the current load. A bottleneck with
no queue behind it is a design choice; one with an unbounded queue is an outage.

**L4 — Real artifact.** For each seam in `# SECTION F-ANALYSIS`, name the test that crosses it with
the other side's actual bytes — not a stub, not a fixture that imitates the far side. If no such test
exists, the seam is unproven and every claim resting on it is `[UNCONFIRMED]`.

**L5 — Smallest reversible step.** For each proposed change, name the smallest version of it that
would still teach you something if it failed. A change that cannot be done small is a change whose
cost is being understated.

**L6 — Population check.** Every count in `# SECTION E-EVIDENCE` names its population. Ask whether
the population is the one the argument needs: "21 modules" is a file count, not a coupling count;
"10 laws" is a list length, not an enforcement count. Where a count is being asked to carry an
argument it cannot carry, say which argument.

**L7 — The absent mechanism.** Name one thing the plan schedules no work for and no measurement of,
which would still be true in a year. The prior round's answer was the merge/split/delete mechanism for
units. Find a different one, or verify that one against `# SECTION B-STATE`.
