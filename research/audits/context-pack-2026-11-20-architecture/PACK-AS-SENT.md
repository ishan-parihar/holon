# CONTEXT PACK — context-pack-2026-11-20-architecture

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

# FILE: A-DELTA.md (lines 1,30)

# A — what changed since the last round

The drives round (`d98f580`) asked where the built parts fail to meet. It found four defects in my own
pack and named five joins. Since then:

| change | commit | what it proved |
|---|---|---|
| Branch I's writers get a door | `a3e9a3d` | `manifest.set_expiry` / `set_supersedes` were complete and had **zero callers**; `manifest review` printed the queue they'd have cleared |
| The arbiter gets a decider | `ec56808` | `balance.reading()` had computed four measures since the two-drives work began and **its only caller printed them** |
| A reverted graft teaches | `a16eb84` | `variation.revert_graft` had one caller and fed nothing; now writes a `lesson` |
| `build_cmd` is an argv | `0be1120` | a `;` in a driver file was a second command nobody declared |
| One `_iso`, one file digest, three queries home | `b51fa41`, `dc37181`, `870cc97` | four byte-identical helpers; two meanings under one `_sha`; 4 cross-module SQL literals |
| `dry` stops the quadratic | `8789ab4` | every paragraph vs every other, over a corpus that grows with the docs |

**Four rows were WITHDRAWN on measurement, not deferred:** G3's second half (the join already existed),
G4 (a new top-level package is *unranked*, so it would leave the import-direction guard), O1's
diagnosis (a network timeout, not computation), and X4 (260 helpers, only 2 in 3+ modules — not a
problem).

**And the ownership measurement above is the change that matters most:** at `783a5b4` the lint
produces 229 findings and **zero errors are a kernel defect**.

## The three shapes this session kept finding

1. **Capability with no caller.** `isolation.run` dropped an argv and exited 0. `manifest.set_expiry`
   was complete and unreachable. `balance.reading()` had no reader that acted.
2. **A plan that was wrong about its own subject.** "Five of six exist" above a five-row table.
   "`Work._set` doesn't feed the assay" — it reads `k.metrics()` and always did.
3. **A measurement taken on the wrong surface.** `doctor` 21.3 s (live) vs 2.9 s (fresh); the same
   call measured three times gave 37 s, 10 s and 20.9 s, and the cause is one HTTPS round-trip.

# SECTION B-ASK

# FILE: B-ASK.md (lines 1,31)

# B — the ask

**Q1 — Ownership.** `E-OWNERSHIP` measures 229 findings of which **zero errors are a kernel defect**. Is
that a *defect in the lint* (it does not know or record its subjects' owners), a *defect in the tree*
(the content should never have reached this repo), or simply *correct* (a gate that reports what the
tree contains)? If it is the lint, name the smallest change that would make `--strict` usable locally —
and say whether it belongs in the rubric or in the operator's workflow.

**Q2 — The three plans.** `genome.W006` flags **three** records answering the same question
(`2026-11-08-executing-the-remaining-gaps.md`, `2026-11-19-outline-plan-remaining-gaps.md`,
`2026-11-20-outline-plan.md`) plus four more near-duplicate pairs from 2026-11-14/15. What is the
mechanical rule that decides which one a reader should open, and where should it live so a future agent
does not write a fourth?

**Q3 — The bottleneck.** `D-EVIDENCE` measures the heartbeat at 2.9 s + 7.4 s on a fresh instance and
20.9 s + 14.0 s live, and isolates the live cost to **one 20.6 s HTTPS call** to
`api.telegram.org/bot…/getMe`. Is the bottleneck the loop, the call, or the fact that a *credential
check* runs on the same cadence as a *state check*? Name the smallest change that lowers detection
latency without lowering what is detected.

**Q4 — Fragmentation.** `E-OWNERSHIP` says the operator's records carry **no status line** (105 of 138),
name `/home/ishanp/` (21 files), and duplicate each other (27 pairs). Are these three the *same* defect
— no authority recorded per record — or three different ones? If the same, what one mechanism prevents
all three from recurring rather than patching them?

**Q5 — The integration gap that matters most.** Every join this session closed (J1, J4, G3, X1–X3) was
**capability with no caller**. What join is left has that shape? Name it, and say which side writes and
which side would read.

**Not in evidence — say so rather than guessing:** which of the 229 findings the operator would ratify;
whether the 5 open asks should be withdrawn; the arbiter's denominator (queue depth at the chokepoints).

# SECTION C-LAW

# FILE: C-LAW.md (lines 1,37)

# C — the law the proposal must survive

From `AGENTS.md`, verbatim, and from the standing rulings. A recommendation that breaks one of these is
not a finding.

1. **Stdlib only** under `holon/`.
2. **No harness named under `holon/`.** Harness specifics live in `adapters/`.
3. **One writer per database.** Other capabilities' databases are opened read-only.
4. **Status changes go through `Work._set`** (the one exception, `Work.replan`, is stated in the law).
5. **Enumerations come from `vocab.py`; result shapes from `contract.py`.**
6. **Schema changes are new migration files.** An edited applied migration fails lint.
7. **Every org term binds to a mechanism** in the INTENT and BYLAWS tables.
8. **Every command declares its actor class** in the registry.
9. **Tests first** for any change to the graph, the contract, security or drivers (enforced in CI).
10. **Two stacks, never one system.** This repo is **A**; the Chair's venture runtime is **B**. A finding
    about one is never evidence about the other.

**From the overlay contract (the same file):** nothing personal lands in the universal repo; design
records published there must be scrubbed; a design record is *never edited past its status line*;
instance specifics (hosts, paths, keys, chat ids) live in `$HOLON_HOME`, not in code, skills or docs.

**Standing ruling (the Chair):** "I want the system to operate and operationalise on its routines and
automations in an autonomous manner. Whereas when I am architecting the system like changing the
department and everything else, that is the only time I would be setting things up. Aside from that, when
I have set the system up, I want it to operate at its full efficacy while retaining its system integrity
and ensuring that it would not cause any regressions or system failures that might create setbacks for us
in any way possible."

**Standing constraint (the Chair):** "I do not want to put any kind of plasticity budget on the systems
transmutation and transformation aspects when the self evolution and healing is happening. The key is to
ensure that both the healer and the system integrity immune system and the evolution, expansion and
feature upgrade mechanisms should work in tandem with each other so that those two drives, Agape and
EROS, can effectively balance and internalize everything effectively."

**What that forbids in a recommendation:** putting a plasticity cap on evolution; disarming,
deferring or deleting a capability to close an integration gap; a second writer for any database; an
edited applied migration.

# SECTION D-EVIDENCE

# FILE: D-EVIDENCE.md (lines 1,24)

# D — evidence, with class, population and basis

| figure | class | population | basis | owner |
|---|---|---|---|---|
| **229** lint findings (6 errors, 223 warnings) | `[LIVE]` | `holon lint --strict` on a scratch `$HOLON_HOME` at `783a5b4` | whole distribution, strict | this round's `lint.txt` |
| **113** `record.status`, **75** `scrub.home`, **27** `record.topic`, **11** `genome.*` | `[LIVE]` | same run, grouped by rule | same | same |
| **21** files carry `/home/ishanp/` under `docs/design/` | `[LIVE]` | `grep -rl` over the tree | authored surface | this round |
| **5** errors at pristine HEAD (1 `ad.bound`, 4 `genome.E510`) | `[LIVE]` | `git archive HEAD` in a temp dir | HEAD, not the working tree | this round |
| **+1** `bind.config` in the working tree, absent at HEAD | `[LIVE]` | same comparison | diff of the two error sets | this round |
| **113** records with no `status:` of **138** total | `[LIVE]` | `docs/design/*.md` | whole corpus | this round |
| **8** records with a wrong status value (4 `active`, 1 each `review`/`ratified`/`proposal`/`canonical`) | `[LIVE]` | the `record.status` findings | whole corpus | this round |
| **59** of 134 → **105** of 138 records with no status | `[LIVE]` | earlier §15 measure vs today | whole corpus, different HEAD | this round |
| `doctor.run` **2.9 s** fresh / **20.9 s** live | `[LIVE]` | one call each | wall clock | this round |
| `lint.run` **7.4 s** fresh / **14.0 s** live | `[LIVE]` | one call each | wall clock | this round |
| `api.telegram.org` `getMe` **20.6 s** → `HTTPError` | `[LIVE]` | one call from this host | wall clock | this round |
| `dry` **2.3 s** of an **8.2 s** lint; five packs = **96 %** | `[LIVE]` | 24 packs timed individually, fresh instance | per-pack wall clock | this round |
| **0** errors that are a kernel defect | `[LIVE]` | the 6 errors, each attributed | git authorship + pristine-HEAD diff | this round |
| queue depth at the five chokepoints | `[UNCONFIRMED]` | — | the arbiter's denominator **cannot be produced from this repository**: `work.db` here is 8 KB with zero tables, and borrowing from the venture runtime would violate law 10 | §14 |
| the suite's total runtime | `[UNCONFIRMED]` | 110 test files | a per-module timing was started and has not returned | this round |

**Corrections to earlier rounds, kept because a deleted wrong number gets re-derived.** §15.4 said
`doctor` 21.3 s + `lint` 15.6 s was the heartbeat cost; §16.10 replaced it with 2.9 s + 7.4 s on a fresh
instance; this round finds the live figure is 20.9 s + 14.0 s and the **cause is one 20.6 s HTTPS call**,
not computation. All three were measured; only the last names a mechanism.

# SECTION E-OWNERSHIP

# FILE: E-OWNERSHIP.md (lines 1,38)

# E — ownership of every finding, measured

The 229 findings at `783a5b4` are NOT 229 agent tasks. Classified by owner.

| rule | count | who authored the flagged content | verdict |
|---|---|---|---|
| `record.status` | 113 | operator (`lens` / `ishan-parihar`) | **the operator's records.** 8 name a wrong status value (4× `active`, 1× `review`, `ratified`, `proposal`, `canonical`); **105 have no status line at all** |
| `scrub.home` | 75 | operator, **21 distinct files** | **a universal/overlay leak.** AGENTS.md: design records published in the public repo must be scrubbed; these name `/home/ishanp/` |
| `record.topic` | 27 | operator | near-duplicate plans, incl. **3 records answering "what is left"** (`2026-11-08`, `2026-11-19`, `2026-11-20` plans) |
| `genome.W006` | 7 | operator | plan duplication (same class, one instance per pair) |
| `genome.W014` | 5 | operator | **5 asks open 13 days** — the lint's own remediation is "re-ask the operator or withdraw it" |
| `genome.E510` | **4 errors** | operator (`lens`) | 4 initiatives compound onto a `superseded` axis. The remedy lint names is `genome move IN-00N stale --evidence AX-00N` — a **judgement about the operator's own goals** |
| `ad.bound` | **1 error** | the Chair | AD-006 has no binding. AD-007 is the Chair's to ratify |
| `bind.config` | **1 error** | **a peer's uncommitted file** | `[classifier] key_var` is set in the operator's `holon.toml` and read by `capabilities/decisions.py:32`, but is documented in **neither** `docs/BYLAWS.md §6` nor `config.py`. **Absent from pristine HEAD** — the peer introduced it and has not committed |

## What this means

**Every error at HEAD is either the Chair's (AD-006 → AD-007), a peer's uncommitted edit
(`bind.config`), or an operator governance decision (4× `genome.E510`).** Not one is a kernel defect.

## So the architecture question is not "which warning to fix"

It is: **why does a lint that produces 229 findings produce almost none an agent can lawfully close?**

Three structural answers, each a real finding:

1. **The lint knows the content's owner and does not use it.** A warning whose subject line
   could carry `owner=operator|chair|kernel|peer` would let `--strict` stop reporting, as its
   own advisory already suggests, "warnings nobody will read". Today the owner is computable
   from `git log` and is not recorded anywhere, so every consumer re-derives it or ignores it.

2. **Two error classes need a document entry, not a code change.** `bind.config`'s fix is one
   line in `docs/BYLAWS.md §6` — a file no peer has edited. `ad.bound`'s fix is a decision the
   Chair has not made. The lint reports both as though a patch were waiting.

3. **The operator's design records carry no status, and the lint's remedy is 138 one-line
   edits the operator has not authorised.** That is a bulk-edit question, not a code question,
   and it has been outstanding since at least §13.

# SECTION F-LENSES

# FILE: F-LENSES.md (lines 1,28)

# F — lenses, each required to name one finding

Apply these in any order. Each must produce **at least one named finding**; a lens that produces none
must say why.

**L1 — Trace one value end to end.** Pick any figure in `D-EVIDENCE`. Follow it from the line that
produces it to the line that acts on it. Name every point where the value is *available* and nothing
consumes it.

**L2 — Ask what an empty default does when it becomes non-empty.** The lint's own advisory says
"warnings nobody will read"; `key_var`'s default is `""`. Where else does an empty mean "ungoverned"
today and "governed" after a single operator edit?

**L3 — Separate the three verdicts.** For each of `E-OWNERSHIP`'s rows, say whether the finding is
*the content's owner's to fix*, *the kernel's*, or *not a finding at all*. Do not merge the first two.

**L4 — Read the gate against the tree, not the run.** `bind.config` is absent from pristine HEAD and
present in the working tree. Which other findings would disappear if the working tree were clean, and
what does that imply about using `--strict` on a tree with uncommitted peer work?

**L5 — Find the join with no caller.** Follow the drives' both directions. For each place a value is
written, name the reader. A write with no reader is a finding; a read with no writer is a stronger one.

**L6 — Measure the thing before recommending its replacement.** `doctor` was measured three times with
three answers. Which number in `D-EVIDENCE` would change a recommendation, and what is the cheapest
measurement that settles it?

**L7 — Name the falsifier.** For each recommendation, state what observation would show it wrong.
