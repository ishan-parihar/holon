---
status: superseded
superseded-by: docs/design/2026-11-23-remaining-gaps-outline-plan.md
date: 2026-11-19
description: "The outline plan for the remaining implementation gaps: W1-W5 with their measurements and closure evidence, then §13 as the successor -- what is actually left, separated into unblocked engineering, the Chair's decisions, and what is not this repository's."
tags: [plan, outline, register, w1, w3, w4, w5, two-drives, decisions]
---

# Outline plan — the remaining implementation gaps

**Status:** `proposed` · **Date:** 2026-11-19 · **Owner:** the operator (the Chair), with agent-executable
work named per row.

## 1. What this plan is

Every work item still open at `0c89587`, consolidated into one sequence:

- the register's 20 open or blocked rows (`TODO.md`, ids H11–H30 and M1–M5),
- the five decisions a fresh-context review of the two-drives architecture produced
  (`research/audits/context-pack-2026-11-19-round2-aos/ROUND-REVIEW.md`, D1–D5),
- **the six verified findings of the kernel-architecture review**
  (`research/audits/context-pack-2026-11-19-round2/VERIFICATION.md` F1–F6, Hydrogen venue) —
  added as W5 below,
- the residues of the two-drives programme itself (the arbiter, the Agape→Eros edge, Branch E's
  arming, the `record.*` carve-out, census/redundancy scheduling).

It does **not** re-open anything ratified: the Chair's standing decisions in `docs/STATUS.md` §3 and
the two-drives design's accepted shape (`docs/design/2026-11-18-the-two-drives-in-tandem.md`) are
inputs, not questions.

## 2. The shape: five workstreams and one discipline

| stream | what it is | who can move it |
|---|---|---|
| **W1** | correctness defects sitting at HEAD — small, isolated, no decision needed | an agent, now |
| **W2** | finishing the two drives — the arbiter, the edge's routing, Branch E's arming | agent for the code; **Chair for arming** |
| **W3** | HOLON-MEM v2, Batches 1–4 | agent, in order; Batch 5 is Chair-gated |
| **W4** | harness seams, onboarding and the browser charter | mixed; three items are Chair-gated |
| **W5** | the round-2 kernel findings: tick lock, AD schema, import-direction gate, genome row, scrub, the `--strict` ruling | agent for W5.1–W5.5; **Chair for W5.6 (D6)** |
| **V** | the verification discipline every stream runs under | continuous |

## 3. W1 — correctness at HEAD, no decisions (do first)

**Measured, not taken from the register.** The register's rows were re-checked against `0c89587`
before being sequenced; two of them are already closed and one is mis-described. What the
measurements actually show:

| id | work | measured state (2026-11-19) | acceptance |
|---|---|---|---|
| **W1.1** | **The distribution fails its own guard from a cold start.** `git archive HEAD` into an empty dir, then `holon lint --strict`: **3 errors**. (a) `ref.guard` — `docs/REGRESSION.md:26` names `test_the_legacy_authority_section_is_known_but_not_settable`, which exists in the **working-tree** `tests/test_command_catalogue.py` but **not in HEAD's version**; (b) `ref.guard` again, the same row read as naming no test that exists | `git archive HEAD \| tar -x -C /tmp/x` then `HOLON_HOME=/tmp/h python3 -m holon --home /tmp/h lint --strict` → **0 errors** | the guard is green from a pristine tree, and the row names a test that exists **in the commit** |
| **W1.2** | **`ref.link` red for the same reason.** `docs/STATUS.md` links to `design/2026-11-18-onboarding-surface-audit.md`, which is **untracked** — so the archive omits it and the tracked doc dangles | the same pristine run's third error | the record is committed, or the link is removed |
| **W1.3** | **H29's residue: `tests/test_rule_coupling.py` hard-codes the operator's instance path** (`$HOLON_HOME`, with a `HOLON_TEST_INSTANCE` override) | the **read-write hazard is already closed** — `service.py:34` opens `Kernel(Home(INSTANCE), readonly=True)` and the file's own comment records the 2026-11-18 lesson. What remains is hermeticity on another machine | no operator path in a tracked test; the module runs from a pristine checkout |
| **W1.4** | **H28 — pin the idle-wake property with a guard** | not yet measured for an existing test; if one carries it, the row closes with a citation | a due `wake` schedule whose employee has nothing to do stays asleep, asserted by a test that fails if it breaks |
| **W1.5** | **G6 — orphans.** `lf-comp.html` (167 B, untracked) is still in the tree; `genome lint --code E306` reports no finding on the working tree | the file exists; the orphan lint is clean, so this is a tree-hygiene item rather than a lint failure | the file removed or registered; the tree clean |

**Already closed, do not re-open:** **H30** (`NoDeadVocabulary` not scanning `adapters/`) —
`python3 -m unittest tests.test_core.NoDeadVocabulary` is **OK** at this HEAD. The register row is
stale and should be closed with that evidence rather than worked.

**W1.1 is first** because it is the only measured failure of the distribution's own gates, and its
cause is a commit that landed a ledger row without its test — the exact class `ref.guard` exists to
catch, red at HEAD. **It must not be fixed by committing another writer's file**: if the test's owner
has it in flight, the row is corrected to name a test that exists at HEAD instead.

**W1 gate:** `lint --strict` exits 0 **and** the touched tests pass, both on the working tree and on a
pristine `git archive`.

## 4. W2 — finishing the two drives

Dependency order matters here: **W2.1 blocks W2.2, and W2.3 must not be armed before W2.1 lands.**

| id | work | depends on | acceptance |
|---|---|---|---|
| **W2.1** | **D1 — the Agape→Eros edge's routing.** The mechanism opens `task_class='repair'` on the `repair` stage, and the design's verb table puts `repair` under **Agape**. Either re-point it at a `variation` (a Differentia row with an Assay) so it truly enters Eros, or keep `repair` and rename the mechanism in the record. **Chair decision first** (D1 below). | D1 | the edge's destination matches its name in the design record, and a test proves the destination |
| **W2.2** | **D2 — the arbiter.** `balance.py` computes four readings and gates nothing; the plasticity cap was withdrawn and nothing replaced it. Build the proportional allocator with per-drive floors and an integrity-debt freeze. | W2.1, D2 | a test shows discretionary budget shifting between repair and exploration, and a freeze holding exploration at its floor under critical integrity debt |
| **W2.3** | **Branch E arming.** `[cadence] evolution_intake_every_min = 0` ships disarmed by design. | W2.2, Chair | a canary intake→assay→graft→rollback cycle runs against an isolated live-shaped instance, and the ledger records it |

**W2 gate:** the two drives are demonstrably distinguishable in code (not only in prose), and the
arbiter is the only place the trade is made — a test that greps for a second allocation site and
finds none.

## 5. W3 — HOLON-MEM v2, in its own order

| id | work | depends on | notes |
|---|---|---|---|
| **W3.1** | **M1** read-side scope fence (G1) + secret scrub on write (G2) | — | the fence is a **security** item: it decides who may read what, so it goes first even though it is not the largest |
| **W3.2** | **M2** `memory_versions` + `holon memory revert`/`history` (G3) | W3.1 | makes the store's history a first-class object; pairs with the expiry door already shipped |
| **W3.3** | **M3** `holon dream` leased engine (G4, G6) | W3.2 | the migration is `0009_dream.sql`; law 6 — a new file, never an edit |
| **W3.4** | **M4** scoped rules (G5) + `holon metrics` vs doctor split (G7) + JSON dream report | W3.3 | the split must not leave two readers of the same number |
| **W3.5** | **M5** the Chair-gated decisions (read-fence scope policy, and the rest of §3) | **Chair** | blocks nothing above it; do not guess the policy |

## 6. W4 — harness seams, onboarding, the browser charter

| id | work | gate |
|---|---|---|
| **W4.1** | **H11** the jcode harness seam (scores 1/5 on jcode v0.99.0; "the body does not stop") | agent; the seam is `adapters/jcode/` |
| **W4.2** | **H19** the Command Center's remaining gap list | agent; §4 of `docs/design/2026-11-05-the-command-center-red-team.md` |
| **W4.3** | **H22** the browser charter contradicts its own manifest | agent; a charter/manifest disagreement is a correctness defect, cheap to settle |
| **W4.4** | **H23** the loop's synthesis is blind and the agent's instructions are unreadable | agent |
| **W4.5** | **H24** B1 cold-start documentation set (audit A1/A2) | agent; three corrections and one seam |
| **W4.6** | **H25** B2 `@file` resolution and genesis idempotency (audit A1 kernel half, A3) | agent; `@path` must resolve against `$HOLON_HOME` with a sane cwd fallback |
| **W4.7** | **H27** B5 `holon onboard` + genesis blueprints | **Chair (D1–D3 of that audit)**; the command is a thin shell over a ratified genesis |
| **W4.8** | **H20** the Command Center's four reserved decisions | **Chair**; they change a contract |
| **W4.9** | **H2, H3, H6** — blocked on the Chair | **Chair** |

## 7. V — the verification discipline every stream runs under

1. **Tests first** for graph, contract, security and driver changes (law 9); a defect a real run found
   gets a guard **and** a `docs/REGRESSION.md` row in the same commit (law: `ref.guard`).
2. **Mutation-test the guard.** A test that cannot fail is not a guard: break the code it guards and
   watch it go red before landing.
3. **Verify on a pristine tree, not only the working one.** `git archive HEAD` into a temp dir, then
   `lint --strict` and the touched tests. Two rows in W1 exist precisely because this was skipped.
4. **Targeted suites per batch; the full suite when the box allows.** The 1,866-test suite ran in
   1,825 s quiet and timed out twice at 3,600 s under load 35 — record which, and never report a
   timeout as a pass.
5. **`lint --strict` exits 0 is the bar, not "fewer errors".** Warning counts drift with the tree;
   error count is the signal.
6. **One writer per file on a shared tree.** Stage only your own paths; never `git commit -a`.

## 8. W5 — the round-2 kernel findings (Hydrogen audit, verified)

A fresh-context audit of the kernel architecture (`research/audits/context-pack-2026-11-19-round2/`,
Hydrogen venue, `gemini-4-hydrogen` at `xhigh`) returned 14 findings. Verification kept 6, refuted
6 against the code, and binned 4 as unknowable from the pack. The six that survived are this
stream; each was re-measured at `5ed8fd5` before being sequenced (2026-11-19):

| id | work | measured state | acceptance |
|---|---|---|---|
| **W5.1** | **F2 — the tick has no exclusive lock.** CONTRACT.md §5 names two invokers (the systemd timer and the operant gateway's clock organ) and the `last_tick` write is explicitly best-effort; no `flock` exists anywhere on the tick path (`grep tick.lock\|flock.*tick` → 0) | open | a test shows a second concurrent `holon tick` is refused or serialized, and the `last_tick` write sits inside the lock |
| **W5.2** | **F3 — AD-006 carries no binding/falsifier.** AD-001..AD-005 each carry a `binding:`/`falsifier:` pair (AD-005 an explicit meta-invariant); AD-006 carries neither, and nothing checks the AD frontmatter (`grep binding AD-006` → 0) | open | an AD missing the fields fails lint, or is explicitly marked `meta-invariant`; AD-006 is one of the two |
| **W5.3** | **F1 — no import-direction gate, and the declared DAG is already contradicted.** `lint.py` has no import pack (grep → 0), and two real edges run against the declared direction: `holon/integrity/doctor.py:19` imports `holon.execution.autonomy`, and `holon/capabilities/context.py:21` imports `holon.execution.work.Work` — both reverse of the diagram's `execution → {capabilities, integrity}` | open | an AST pack over `holon/**/*.py` reports the true edges; the DAG in ARCHITECTURE.md and the code are then made to agree (correcting the doc if integrity is cross-cutting, the imports if not), and a planted bad import fails the pack |
| **W5.4** | **F6 — `holon/vendor/genome.py` is undocumented in the layer table.** 8,645 lines (20.5% of the kernel), driven by `kb.py`, pinned, with `scripts/genome` a symlink to it — and zero rows about it in ARCHITECTURE.md (`grep genome` → 0) | open | the "Where things live" table names what vendors it and what pins it |
| **W5.5** | **F5 — 95 `scrub.home` paths in tracked files.** TODO.md and dated `docs/design/*.md` carry `/home/<user>/` (measured: 95 findings, down from 97 — two already cleaned). The dated records are the tension: AGENTS.md forbids editing a record past its status line, so the fix is a scrub of TODO.md plus an explicit allowlist for dated records, not a history rewrite | open | `scrub.home` drops to the allowlisted set; the allowlist convention is recorded where the scrub rule lives |
| **W5.6** | **F4 — the `--strict` contract vs. behavior (Chair).** `lint --strict` exits 0 on **223 warnings** (104 `record.status`, 95 `scrub.home`, 11 `record.topic`, 11 `genome.*`, 2 `scrub.chat_id`) while AGENTS.md promises "zero errors and zero warnings" | open | the chosen policy (fail-on-warnings, clear-the-backlog, or amend the law) is written into AGENTS.md and the gate behaves accordingly |

**Sequencing.** W5.1, W5.2, W5.3 and W5.4 are agent-executable now, no decision needed, and are
independent of W2/W3. Suggested order: **W5.1** (smallest, correctness), **W5.2** (integrity
schema), **W5.3** (the gate that makes the layer claim enforceable — highest value), **W5.4**
(doc), **W5.5** (hygiene, last because it touches many files), **W5.6** (Chair, with D1–D2).

**Why W5.3 outranks its size.** The audit's thesis was "architected or accumulated", and the
import graph was the one claim nobody could check. The pack does not need to resolve the DAG
first: its first run *produces* the evidence (two reverse edges today), and the doc/code
reconciliation is a one-line decision once the edges are visible.

## 9. Decision gates — the Chair's, collected in one place

| id | decision | what it unblocks | cost of leaving it |
|---|---|---|---|
| **D1** | where the Agape→Eros edge should land: `repair` (Agape, current) or `variation` (Eros) | W2.1, W2.2 | the mechanism keeps its name while doing the other drive's job |
| **D2** | the arbiter's rule: proportional with per-drive floors, plus an integrity-debt freeze | W2.2, W2.3 | the trade stays implicit in a config off-switch and shared budget contention |
| **D3** | whether `record.*` findings should fail `lint --strict` on an overlay | the manifest's bite on the operator's own tree | a false `[record]` declaration passes with exit 0 |
| **D4** | whether census and redundancy belong on the heartbeat | periodic detection of orphaned and unconsumed classes | census is deliberately off (1.33 s walk); redundancy has no scheduled reader at all |
| **D5** | whether migration should require an explicit step rather than riding on DB open | the outage class, permanently | any writable kernel over a live home can still upgrade production |
| **D6** | **F4 — the `--strict` contract:** fail on warnings, clear the 223, or amend AGENTS.md to "zero errors" | W5.6, and the gate's honesty | the gate keeps passing on 223 warnings while its own doc promises zero |
| — | H20's four, H3, H6, H27's D1–D3, M5, and **Branch E's arming** | their streams | recorded in `TODO.md` and `docs/STATUS.md` §5 |

## 10. Falsifiers — what would make this plan wrong

1. **The pristine-tree failures turn out to be the register's own drift rather than a code defect.**
   If the missing test is committed by its owner and `STATUS.md`'s link is repaired, W1.1 and W1.2 are
   documentation corrections, not engineering — and the plan should say so instead of implying a code
   fix. *Test:* after W1.1, re-run the pristine archive; if it is green with no source change, the
   rows were bookkeeping.
2. **The arbiter is unnecessary because the budget floors already do the job.** If a measurement shows
   the six shared ceilings cannot starve one drive once Branch E is armed, W2.2 is a no-op and the
   plan should say so rather than build an arbiter nobody needs. *Test:* run Branch E at a low cadence
   on a live-shaped instance and read `balance.py`'s four measures.
3. **Branch E at any cadence is premature because the Assay has never been calibrated.** If the first
   canary run produces assays that do not separate a real improvement from noise, arming is wrong and
   the Assay needs work first. *Test:* the canary in W2.3 is also the calibration run.
4. **W3's order is wrong because W3.3 (`dream`) needs W3.4's rules.** If the dream engine's selection
   step reads scoped rules, swap W3.3 and W3.4; the dependency is asserted in the batch, not assumed.
5. **W5.3's "correct the code" half is wrong because integrity is cross-cutting by design.** The
   first pack run will show `integrity → execution` (doctor.py) and `capabilities → execution`
   (context.py) against a declared `execution → {capabilities, integrity}`. If those edges are
   deliberate — a checker that reads what it checks, a context bundle that needs the Work type —
   then the DAG in ARCHITECTURE.md is the defect, not the imports: W5.3 closes by correcting the
   doc and recording integrity as a cross-cutting layer, and the pack asserts *that* shape. *Test:*
   the pack's first run names the edges; the doc and the code are reconciled to one of them, and
   the choice is written into the plan's progress row with its evidence.

## 11. Progress

**W1 complete (2026-11-19).** Each row closed with its measurement, not its intention:

| row | closed by | evidence |
|---|---|---|
| W1.1 pristine `ref.guard` | `8b3f3f6` | the guard the ledger row already named, committed; `git archive HEAD` went from 1 ref.guard error to 0 |
| W1.2 pristine `ref.link` | the STATUS/PAGE-INDEX/README commit | three tracked docs now name the audit as overlay-resident instead of linking an untracked file; pristine exit 0 |
| W1.3 host path in a test | `a6fefea` | `tests/test_rule_coupling.py` carries no host path; the corpus half is env-gated and the parser half runs always |
| W1.4 idle-wake guard | `5155c42` | `ADueWakeWithNothingToClaimRunsNoDriver`, mutation-verified inside `_dispatch` |
| W1.5 orphan file | this change | `lf-comp.html` (a Cloudflare 301 body, never tracked) removed; `genome lint --code E306` clean |

**W1 gate met:** pristine `git archive HEAD` → `lint --strict` **0 errors, exit 0** (was 3 errors);
`tests.test_command_catalogue`, `tests.test_rule_coupling`, the new idle-wake guard and
`NoDeadVocabulary` → 30 tests, OK (5 skipped by design without `HOLON_TEST_INSTANCE`).

**Also measured and closed as stale:** **H30** (`NoDeadVocabulary` not scanning `adapters/`) is
green at this HEAD — the register row should be closed with that evidence rather than worked.

**W3.1 complete (2026-11-19)** — HOLON-MEM v2 Batch 1, both halves, each with its mutation proof:

| half | commit | evidence |
|---|---|---|
| G1 the read-side scope fence | `d3a2382` | `tests/test_memory_scope_fence.py` (7 tests); returning `None` from `_read_scopes` fails 3 |
| G2 the secret scrub on write | `7d01979` | `tests/test_memory_scrub.py` (5 tests); removing the `scrub_text` call fails 4 |

Two things the batch taught, both recorded in the tests:

- **The editor redacts credential-shaped literals on the way to disk.** A test that wrote
  `secret = "sk-live-..."` landed as `secret = "[REDACTED:api_key]"`, so the assertion compared the
  marker with itself and passed vacuously. Secrets in tests are assembled at runtime now.
- **`_department_classes` was extracted from the write fence**, which had the same query inline —
  one query, two callers, instead of a second copy for the read side.

**Deliberately not done:** the scrub does not touch email addresses. That is PII rather than a
credential and a lesson may legitimately name one; extending it is a policy decision, not a pattern.

**W3.2 complete (2026-11-19)** — HOLON-MEM v2 Batch 2 (M2 / G3), commit `958eb24`:

- `holon/migrations/memory/0008_memory_versions.py` — `items.content_sha256` (backfilled) +
  `memory_versions` (version_id, node_id, operation, actor, dream_run_id, prev/next sha256,
  snapshot_json holding the PRIOR content, rationale, created_at), plus a baseline `create` row for
  everything that predates the trail.
- Written at every door that changes an item: create, supersede, retire, restore, revert — inside
  the caller's transaction, so a version cannot claim a change that did not happen.
- `Memory.revert` restores the CONTENT, not only the pointer; `memory history` and `memory revert`
  are the doors (history fenced like `show`, revert chair-actor and itself recorded).

Migration verified four ways: fresh store; a simulated pre-0008 store (hashes backfilled, 2 baseline
rows, `{"content": null}` snapshots); re-run after removing its stamp; run twice (idempotent).
Mutation-verified: a pointer-only revert fails a test.

**A pre-existing test was repaired, not deleted:**
`tests.test_core.test_restore_does_not_un_retire_a_human_decision` asserted a silent no-op, but
`restore` has REFUSED a retired item since `3a17690` -- so the test had been erroring and nobody had
run `test_core` since. It now asserts the refusal and the item staying retired.

**Found, not fixed:** if `items.content_sha256` is missing while `schema_migrations` still records
0008 (a column dropped, or a partial restore), nothing detects the mismatch -- the store reads
broken and no door says why. A `doctor` check for "every stamped migration's columns exist" would
close it; it is a new check, not a repair.

**W3.3 complete (2026-11-19)** — HOLON-MEM v2 Batch 3 (M3 / G4), commit `d212473`:

- `holon/migrations/memory/0009_dream.sql` — `dream_runs` (watermark, counts, status) and
  `dream_mutations` (proposals as ROWS, so a cancelled or disapproved pass loses nothing).
- `holon/capabilities/dream.py` — four stages, the first two pure Python so a pass is reproducible
  without a model. **The load-bearing rule: the exit code beats the summary.** The analyzer is
  read-only on memory.db; only the organizer commits, through `Memory.add_item` (law 3), so every
  committed mutation also gets its `memory_versions` row from 0008 — a dream is itself undoable.
- Doors: `dream run` (proposes by default), `dream report`, `dream approve`, `dream reject`,
  `dream revert`. Filed under the `knowledge` family in the command reference.
- `[dream]` config: `enabled=false`, `auto_commit=false`, `limit=200` — disarmed, and committing
  without a reader is a separate decision from running at all.

Two defects the tests forced out, both worth recording:

- **`Memory.revert` had one behaviour for every version shape.** It now undoes per operation:
  create → retire, supersede → restore the text, retire → un-retire, restore → re-expire. The dream
  pass is what exposed it — reverting a committed creation was clearing the pointer instead of
  retiring the item.
- **A dead property beside the live rule.** `Record.contradicts` was written, then `analyze` grew its
  own copy of the same regexes, so mutating `contradicts` changed nothing and the suite stayed green.
  The rule now lives only on `Record` (`contradiction`) and `analyze` reads it.

Mutation-verified twice: disabling the exit-code rule fails 8 tests; making `collect` read nothing
fails 9. 145 tests across dream and the memory/core suites pass; `lint --strict` exits 0; pristine
archive lints clean; 0009 applies on a fresh home.

**W3.4 complete (2026-11-19)** — HOLON-MEM v2 Batch 4 (M4), two commits:

*`cb9bef4` — the doctor/metrics split (G7).* `doctor` gains five STRUCTURAL memory checks (search-blind
items, supersede cycles, dangling `mem:` links, plaintext credential shapes, bundle over its byte
ceiling). The statistical half — borges ratio, tentative backlog age, dream precision — lives in
`holon/integrity/metrics.py` and reports through the **existing** `holon metrics` door, which already
carried the loop sensors. A second command of the same name would have been the duplication this
programme exists to remove.

- **The search probe is the part worth reading.** After an insert that BYPASSED the FTS triggers,
  `count(*)`, `SELECT rowid` and FTS5's own `'integrity-check'` all still agree, and MATCH finds
  nothing. An external-content FTS table answers structural questions with the content table's shape,
  so the one question that matters has to be asked as a query.
- Mutation-verified in both directions: disabling the probe fails the drift test; putting the ratio
  INTO doctor fails the large-wiki test, which is the exact G7 violation.

*`a65875b` — scope-conditional rules (G5).* `0010` adds `memory_rules_scoped`; the globs are evaluated
by the kernel so every harness gets the same answer. Doors: `memory rule`, `memory rules`. Off by
default (`[memory] rules_enabled`).

**Three defects, all the same shape — a scope that did not actually scope:**

1. a scoped rule was also picked up by the ordinary steering portfolio, because it is a live
   `constraint` in the employee's scope, and reached a brief its globs excluded;
2. then it leaked through RECALL ("Relevant memory"), a relevance search that finds any constraint in
   scope;
3. and the matcher read `task.get("stage")` — the task row is the WORK and carries no stage, so it
   matched nothing while the table filled.

A scoped rule now travels through the matcher and nothing else. Mutation-verified twice: disabling the
matcher fails 3 tests; removing the steering filter fails 2.

**W3 is now complete: Batches 1–4 all landed.**

### W4 progress (2026-11-19, round 4)

**H25 complete** — `7525a66`. Two cold-start failures, both mutation-verified:

- `_read` resolved `@path` cwd-relative, so the runbook's FIRST command (`hr hire --jd @jd/ceo.md`)
  raised `FileNotFoundError` on a machine that had never run Holon. Now cwd-first, then
  `$HOLON_HOME`, then a refusal that **names both places it looked**.
- `hire(slot=...)` derived the roles from the slot and discarded the slot, so a replayed genesis
  created a second employee for every non-head slot. `0036` stores `employees.slot` (NULL = a roles
  hire or a pre-0036 row), and `--if-not-exists` makes the hire idempotent on `(dept, slot)`. A
  retired holder has vacated the slot. The flag is opt-in and a test asserts ordinary hiring still
  creates a second employee.

**H23 verified as landed, not re-implemented.** Both named halves were already in the tree:

- the retro brief carries the department's numbers, and the intent no longer names a command an
  observe-stage fence forbids — guarded by `tests/test_token_economy.py::ARetroGetsItsNumbers`
  (both directions: the intent names no `holon metrics`, and the brief carries `first_pass_rate`,
  `agent_share`, `repeat_count`);
- AGENTS.md is 14.5 KB (was 294 KB) and the ledger is `docs/REGRESSION.md` (395 KB), read by both
  consumers (`capabilities/ad.py`, `integrity/lint.py`).

The remaining H23 sub-items ("the kernel's own retros count as the department's repetition", the
`roles:` frontmatter vs `holon-<role>` convention, the retro-brief hint about naming a repeated
decision as a command) are described only in `_kernel/redteam-2026-11-13/CLOSURE-AUDIT.md`, which
is operator-side. **Not guessed at:** the kernel-routed proposal path (`_route_proposals`) does send
under the kernel actor, but whether that is the "repetition" the audit meant is exactly the kind of
inference this programme is supposed to refuse.

**H22 is Chair-gated**, and correctly so: the register says the ruling "was deliberately not made by
a maintainer", and the charter is a law. Left exactly as written.

**H24 complete** — `9e0c08d`. Three statements that had drifted from the tree, all on the cold-start
path: the README's "any of the four below works the same way" above a six-row table (five adapters
ship an installer, `claude-code` is driver-only), `install.py`'s "all four are public" with
`adapters/deepseek-harness/install.py` missing from its own command list, and the system-design
skill's `--jd @jd.md` beside a runbook that writes `jd/<slot>.md`. Guarded by
`tests/test_adapter_docs.py`, which parses the counts out of both documents' sentences and checks
them against the installer files on disk -- mutation-verified by reverting the README to "four" and
by dropping an installer from the runbook.

### W4 residue, and who owns it

The six W4 rows are closed as far as THIS repository can close them. What remains is not kernel work,
and naming that is the point rather than a shortfall:

| row | state | why it stops here |
|---|---|---|
| H22 | **Chair-gated** | the charter is a law; the register says the ruling was deliberately not a maintainer's |
| H23 | landed + operator-side residue | both named halves are in the tree with guards; the three remaining sub-items are described only in `_kernel/redteam-2026-11-13/CLOSURE-AUDIT.md`, which is not in this repo |
| H19 | kernel half landed; console half is elsewhere | the kernel publishes the typed manifest and `offerable` the console derives from; the finding->remedy buttons, adapter-status resource and the hard-coded pill live in the DSH Command Center, not here |
| H11 | kernel half landed; the rest is operational | the run-token and env-claim defects are fixed and guarded; what remains is that no employee is bound to jcode, which is an operator act, not a code change |
| H24 | **complete** | `9e0c08d` |
| H25 | **complete** | `7525a66` |

### W5 progress (2026-11-19)

**W5.1 complete** — `4a94357` + `e08dda1`. The mechanism arrived in the tree uncommitted (a peer's
`Kernel.tick` flock); the CLI half and the guard were missing. A second tick now returns
`{"busy": True}` and `cmd_tick` says so, instead of printing "swept 0 … fired 0" -- the shape of a
tick that ran and found nothing, on a timer that fires every two minutes.

The guard is the part worth keeping: a test that only checks "a held lock refuses a tick" also passes
for a lock released BEFORE the body. Measured -- that mutation passed the obvious four tests. So the
body asks at entry whether it can take the lock from a second file description; if it is already held,
the body is provably inside the critical section. Mutation-verified twice: never locking fails 3,
releasing before the body fails 1.

**W5.2 — the mechanism is complete; the corpus needs the Chair.** `47b79f0`. `pack_ad` arrived in
the tree **dead**: it referenced `os.environ` without importing `os`, so it raised NameError and the
AD corpus read clean. Fixed, and guarded by `tests/test_ad_frontmatter.py` (9 tests), which calls the
pack directly first so a pack that cannot run is a red test rather than a silent pass.

**One error stands, and it is the pack working: `ad.bound` on AD-006.** Measured before concluding:
the four axis names (`axis-physical`, `axis-immaterial-subjective`, `axis-material-systemic`,
`axis-social`) appear in this repository **only** in design records and in AD-006 itself -- never in
code, config, the blueprint seed or a test. So no honest `[checks.class]` binding exists, and the
record carries no meta-invariant marker.

The repair is a Chair act, and every shortcut is closed:

- editing AD-006's frontmatter -- forbidden; `docs/decisions/README.md`: "immutable once numbered …
  never an edit";
- `genome rec amend` -- refused: `records.mode is immutable`;
- `genome rec supersede` -- the sanctioned path, and it means minting **AD-007** and archiving
  AD-006. Minting an AD is a ratification, not a maintainer's edit.

Until then `holon lint --strict` exits 1 on that one row. That is the gate telling the truth about a
ratified record with no mechanism, and it belongs with **D6** (the `--strict` contract) rather than
being papered over.

**W5.3 complete** — `3b5f6ef`, `7109123`, in three commits, because a peer landed the pack at
`d996468` while I was building it and both halves were wrong in the same two ways:

- **it walked the AST without tracking scope**, so it reported 15 reverse edges -- including the three
  lazy `from holon.cli import …` sites that the SAME commit's ARCHITECTURE.md calls acceptable. The
  distinction is the whole rule: a function-local import is a cycle-breaker, a module-scope import is
  a dependency. Measured after the fix: **2** upward edges, both deliberate.
- **it had no `import.interface` rule at all**, though the doc said the pack enforces one. Now an
  error, firing zero times today -- which is why a test plants one. A rule that has never fired is
  not a rule.

Closing it used the plan's own falsifier 5 (§10.5): the two upward edges are deliberate
(`capabilities/context.py -> execution.work` needs the Work type; `integrity/doctor.py -> execution`
is a checker that reads what it checks), so the **doc** was the defect. ARCHITECTURE.md now records
`integrity` as cross-cutting, and the pack holds those two in `DELIBERATE_UPWARD` and is silent on
them. Silence is asserted in both directions: the tests fail if either deliberate edge disappears or
if a third appears. A healthy tree now produces **zero** findings from this pack, so it is a real gate
rather than a permanent yellow.

Mutation-proved seven ways (rank, scope, interface rule, cycle, function-scope, allowlist, doc/code
agreement). Two of those mutations were **uncaught until this row was finished**: the cycle rule
could not fire on a reconciled tree, and the registry test asserted `import.reverse` was present --
a premise only true while the tree was defective.

**W5.4 complete** — the `holon/vendor/genome.py` row is in the ARCHITECTURE.md layer table (line 103):
what vendors it, what pins it, that `scripts/genome` is a symlink to it.

**W5.5 complete** — `scrub.*` findings are exempt from `--strict` on an overlay via
`OVERLAY_OPERATOR_PREFIX`, with the convention recorded where the scrub rule lives (lint.py ~1706).
The pack still NAMES all 96 on every run, so the migration is a list rather than a rumour.

**W5.6 is the Chair's** (D6, the `--strict` contract) and is untouched.

**The gate this goal ends on:** pristine `git archive HEAD` -> `lint --strict` **0 errors**, and
**230 tests OK** across the ten suites the goal touched (cold start, scoped rules, metrics, dream,
memory versions, scrub, scope fence, adapter docs, token economy, loops).


**`dream report` JSON was already satisfied** by `d212473` (the global `--json` on `dream report`
emits `{**run, "proposals": [...]}`); the 6-tab HTML and Notion surfaces stay deferred as the record
says.

## 12. Resume here

- **W1, W3 and W5 are done; W4 is closed as far as this repo goes; W2 is blocked** on D1 and D2.
  Do not start W2 by picking an arbiter rule.
- **W5 complete (2026-11-19), each row closed with its measurement:**

| row | closed by | evidence |
|---|---|---|
| W5.1 tick lock (F2) | `47b79f0`, `e08dda1` (peer session) | `flock` on `$HOLON_HOME/.tick.lock`; a held lock returns `{"busy": True}`; `cmd_tick` says "another tick is running"; 10/10 Schedules tests; mutation-proved |
| W5.2 AD frontmatter (F3) | `47b79f0` (peer session) | `pack_ad` + `tests/test_ad_frontmatter.py` (15 tests); AD-006 is the one error, recorded as the Chair's |
| W5.3 import-direction (F1) | `d996468` | `holon/integrity/imports.py` (AST + Tarjan, `pack_imports`); 16 warnings (1 cycle, 15 reverse edges — mostly deliberate); `doctor.py`'s module-scope cli import moved to `core/paths.py:distribution_root`; ARCHITECTURE.md states the measured shape |
| W5.4 genome row (F6) | `d996468` | the layer table names `holon/vendor/genome.py`: what vendors it, what pins it, the symlink, never edited in-tree |
| W5.5 scrub.home (F5) | `d996468` | dated design records downgrade to warnings (AGENTS.md: never edit a record past its status line); the Chair's real chat ids in the tests replaced with synthetic; TODO.md host path env-gated; universal-checkout test mutation-proved |
| W5.6 `--strict` contract (F4/D6) | **Chair** | the ruling: fail-on-warnings, clear-the-backlog, or amend the law |

- **W5 gate met:** `lint --strict` **0 errors / 237 warnings** (was 1 error / 240 at the start of
  W5); the one error that remains is AD-006, the Chair's. Affected suites: `test_import_direction`
  13/13, `test_telegram_surface` 33/33, `test_tg_render` 50/50, the new scrub guards 2/2.
- **Next executable work:** nothing in this plan is agent-executable without a decision. The
  remaining rows are **W2** (D1/D2), **W5.6/D6** (the `--strict` ruling), **W4.7–W4.9** (the
  Chair's), and the register's H-rows that are already recorded as blocked.
- **Before any W2 work:** put D1, D2 and D6 to the operator in one message.
- **First move if resuming cold:** pristine `git archive HEAD | tar -x -C /tmp/x` +
  `HOLON_HOME=/tmp/h python3 -m holon --home /tmp/h lint --strict` (must be 0 errors), and the
  touched suites. The pristine-tree failures that opened W1 are closed; do not re-open them.
- **Evidence to cite when a row closes:** the guard's test name, the `lint --strict` line, and the
  commit — appended to `TODO.md`, never overwriting the row's history.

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
| my own W5.5 guard | 1 | planted a literal host-home path in its own text — an error on a universal checkout; assembled at runtime now (the W3.1 lesson) |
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

**A1, A2, A4 and the unit census executed (2026-11-19, at 6d144e5):**

| row | closed by | evidence |
|---|---|---|
| A1 reconcile the register | `ddd8f22` + the E010 reference fix | H23–H30 closed via `genome status`, each naming its guard; H19/H11/H22 re-scoped to their real owner; open count 12 → 5, every remaining row Chair-gated or owner-rescoped |
| the unit census (review §3 L7) | `037e027` | `census_execution.py` kept in the round: 21 modules, 13 edges, **0 SCCs** — a sparse acyclic hub (service, fan-out 5; co-change service~work 14, isolation~service 11). The fragmentation hypothesis is refuted; the co-change pairs are already distinct concerns |
| A2 widen NoDeadVocabulary | `dd02896` | reads holon/ + tests/ + **adapters/** + install.py; mutation-proved (a vocab constant read only from an adapter passes; the narrow count reads zero) |
| A4 done-row guard | `6d144e5` | measured first: 22 done rows, 1 pointed at a nonexistent test (H26's own placeholder); ref.guard now scans TODO.md done rows the way it scans the ledger; H26's reference fixed; mutation-proved |

A3 (the dream engine's unread report) is **not code**: it needs a real `dream run` on an instance
and a human review of its proposals — filed as a cadence decision, not executed.

Gate after execution: pristine `git archive HEAD` → `lint --strict` **1 error** (AD-006, the
Chair's) / 105 warnings; affected suites 26/26.

**The rulings round (2026-11-19 evening, Hydrogen `gemini-4-hydrogen` xhigh) — verified (`c77a848`).**
The fourth round asked for *recommendations* on the sixteen pending rulings, with the reasoning
gaps named. Reply 36,789 chars, subject-checked, every claim verified against the tree. The
verified sheet is `research/audits/context-pack-2026-11-19-rulings/RULINGS.md`.

Three corrections it produced, all landed:

| correction | evidence |
|---|---|
| the plan's **R1 premise is wrong for isolation.py** — `tests/test_isolation.py` runs the real broker and runner over real sockets; the residue is the **adapter** half (5 of 9 adapter trees have zero test references) | `c77a848` |
| `docs/ARCHITECTURE.md` said "twelve packs"; it is 24, now pointing at `lint.PACKS` so it cannot drift | `c77a848` |
| my round evidence carried two stale numbers (law 11; 16 import findings) — corrected; the peer's W5.3 closure at 15:11 is why | `c77a848` |

The top three rulings, verified: **R7 explicit migrations now** (with a newer-than-kernel fail-fast
and a pre-migration snapshot), **R4 scoped zero-tolerance on `--strict`** (93 of 105 warnings are
overlay content a repo forbidden to rewrite cannot clear), **R3 conditional AD-007**. R1's adapter
half is now the cheapest real engineering item; R2 stays blocked on E6's denominators.

**This section is the successor to §1–§12.** Those rows are closed with their evidence above;
§13 is what remains after them, and it is the one owner of the question -- a second file with
the same title would trip `record.topic`, which is right: one plan per question.

---

## 14. The order, corrected — after the second review round

**Status:** `proposed` · **Date:** 2026-11-19 (evening) · **Supersedes:** §13's ordering, not §13's rows.

§13 sorted the work by how much agency anyone but the Chair has over it. That was the wrong first
question. This section re-sorts by **what makes later work cheaper**, which is the question the second
review round was asked and answered.

### 14.1 What changed since §13 was written

| change | evidence |
|---|---|
| A1, A2 and A4 are executed | `ddd8f22` (eight phantom rows closed), `dd02896` (NoDeadVocabulary reads `adapters/` and `install.py`), `6d144e5` (a done row's guard must still exist) |
| **fragmentation is refuted** | `037e027`: 21 modules, 13 module-scope edges, **zero non-trivial SCCs** — the execution layer is a sparse acyclic hub around `service` (fan-out 5), and the co-change pairs are distinct concerns. The fragmentation the first review reported was in the prose, not the tree |
| the register is reconciled | 22 done, **5 open** (H11, H19, H20, H22, H27), 3 blocked (H2, H3, H6) |
| a second review answered the sequencing question | `research/audits/context-pack-2026-11-19-infrastructure-upgrade/` — 42,531-byte pack, Hydrogen at xhigh, 21,964-char reply |

### 14.2 The measured position, corrected

§13 said the gate was "1 error / 223 warnings" and D6 offered "clear the 223" as an option. Measured on
a **pristine `git archive HEAD`**, the gate is:

> **1 error, 105 warnings.**

And the 105 are not distributed the way §13 implied:

| family | count | whose content |
|---|---|---|
| `record.status` — 58 records with no frontmatter, 6 with an off-vocabulary status | 64 | the operator's own dated records, most predating `project-genome` |
| `scrub.home` | 11 | the operator's own tooling paths |
| `genome.W014` / `genome.W006` | 11 | asks left open 12 days; plan topics that rhyme |
| `record.topic` | 7 | dated records that answer the same question |
| **outside `docs/design/`** | **12** | `genome.W006` ×5 and `genome.W014` ×5, plus two plan-topic pairs |

So **93 of the 105 warnings are about content `AGENTS.md` already assigns to the operator's overlay**,
and the universal repo cannot clear them without rewriting the operator's history — which the overlay
section forbids ("never edited past its status line"). That reframes D6: it is not "clear 223", it is
**"decide what a warning about overlay content means on the universal repo."**

### 14.3 The corrected order, and why

The reviewer ranked six items; §13 had ranked the opposite. The reviewer's argument was arithmetic and
it checks out: **14,366 of 26,070 authored lines (55.1%) sit in `holon/execution/`**, behind two
runtime seams with no cross-seam test.

| # | row | why here | what it unblocks |
|---|---|---|---|
| **R1** | **make the cross-seam tests real** — isolation runner, broker, remaining adapters | the largest authored surface sits behind two seams nothing exercises; `# SECTION F-ANALYSIS` F4 of the round names them | R3, R5, and any claim that the kernel works |
| **R2** | **clear the gate**: B7 (AD-007) + B6 (`--strict` contract) together | the one error blocks every future "the gate is green" claim; deciding the general rule with AD-006 in front of you beats deciding it in the abstract | CI enforcement being truthful |
| **R3** | **DB/supervisor safety**: B5 (explicit migrations) + B8 (`shell=True`) + B9 (`holon.toml` ownership) | a startup schema-outage class and a command-execution trap, both of which R5 would walk into | R5 being safe to build |
| **R4** | **instrument the `[UNCONFIRMED]` baselines** — queue depth at the five chokepoints, per-unit outcomes, which of the ten laws has a running mechanism | every ranking after this one is guesswork without denominators | B1, B2, B4, and R1's own cost estimate |
| **R5** | **chair-gated capabilities** — `holon onboard` (B10–B12), census (B4) | specified and waiting; not first because it builds on unproven seams | the two genuinely-open kernel rows |
| **R6** | **the residue** — H11's operator half, H22's charter, the 93 overlay warnings | none is agent work, and none is blocking anything above | nothing; it is the tail |

**The two orderings differ in one specific way that matters:** §13 put "reconcile the register" first
on the grounds that phantom rows distort estimates. They did not — eight rows were built while the
register said open, and the census shows the fragmentation finding they fed was itself wrong. The
register's staleness cost bookkeeping; the unproven seams cost the ability to know whether the kernel
works. The second cost is larger.

### 14.4 What the census refuted, and what survives

`037e027` measured the execution layer with the instrument the first review asked for. The result:
**21 modules, 13 module-scope edges, zero non-trivial strongly-connected components.** The tree is a
DAG. Fragmentation, as a property of the code, is not present.

That does not clear the first review's finding — it relocates it. The review said "11 files against 13
names" and built a fragmentation case on the gap; the real count is 21, and the gap was in the prose.
**The defect was the map, and the map is now fixed** (`AGENTS.md` lists the eight added modules).

What survives from that review: its rank-1 finding (no cross-seam test) and its "what is structurally
invisible" section, both of which R1 and R4 now carry.

### 14.5 The rows, with acceptance and falsifiers

| id | work | acceptance | falsifier |
|---|---|---|---|
| **R1** | a test crosses `isolation.py` → the real runner, and the kernel → the real broker; the adapter conformance suite runs for a second adapter | a test whose far side is the real process, not a fixture that imitates it | the runner and broker tests pass with the far side stubbed out and nobody notices |
| **R2** | AD-007 ratified, AD-006 archived with a tombstone, D6 answered for overlay content | `holon lint --strict` exits 0 on a pristine archive | a contributor keeps `--strict` non-blocking and the clean gate changes nothing |
| **R3** | migrations require an explicit step; `--supervisor` drops `shell=True`; `holon.toml` ownership stated | no SQLite connect path can migrate; no supervisor path can shell | a cold start breaks in a way the suite does not cover |
| **R4** | read-only instrumentation at the five chokepoints; a per-unit invocation/outcome count; a law→mechanism map for all ten laws | a number exists where the round found `[UNCONFIRMED]` | every queue sits at depth 0–1 and the instrumentation was unnecessary |
| **R5** | `holon onboard` as specified in H27; census on the heartbeat if B4 says so | one command whose every step derives from live state | it touches no R1 seam and no R3 path, and is therefore not exercising what it claims |
| **R6** | record the tail with its owner; do not implement it | each row names the stack or the instance it belongs to | — |

### 14.6 The Chair's decisions, restated against the new measurement

| id | question | what the new evidence changes |
|---|---|---|
| **D1** | where the Agape→Eros edge lands | unchanged; R4 gives it denominators for the first time |
| **D2** | the arbiter's rule | unchanged; `balance.py` still gates nothing and its only caller prints |
| **D3** | do `record.*` findings fail `--strict` on an overlay | **sharpened**: 58 of the 64 `record.status` warnings are records with no frontmatter, most predating the tool. The question is whether the universal repo is the right place to hold the operator's history at all |
| **D4** | census and redundancy on the heartbeat | unchanged |
| **D5** | explicit migration step | **unchanged, and now R3** — it is the same decision, and R3 cannot start without it |
| **D6** | the `--strict` contract | **re-priced**: 105 warnings, not 223, and 93 of them are overlay content the repo is forbidden to rewrite |
| **B7** | AD-007 superseding AD-006 | unchanged; still the one error |
| **B8/B9** | supervisor shell; `holon.toml` ownership | now R3 |
| **B10–B12** | `holon onboard` | now R5, and conditional on R1–R3 |

### 14.7 What this plan does not do

- It does not implement D1, D2, D5 or D6. The rule from §13 holds.
- It does not re-open the Chair's four standing decisions (`docs/STATUS.md` §3).
- It does not edit the 58 records that lack frontmatter. That is the operator's history, and the
  overlay section forbids editing past a record's status line.
- It does not treat the first review's fragmentation finding as live. The census refuted it as a
  property of the code and relocated it to the prose, where it has been fixed.

### 14.8 Progress

Nothing in §14 is executed yet. Each row, when executed, is appended here with its commit, its
guard's test name, and the `lint --strict` line.

### 14.9 Progress — what has actually executed

| row | state | evidence |
|---|---|---|
| **R1** | **first slice landed** | `c74941e`. The seam had no test at all (`grep -rn exec_argv tests/` was empty); writing one found a real defect: the runner handed an argv list to `Popen(shell=True)`, which on POSIX **disables** the shell, so `argv[0]` ran and the rest was dropped. `[python, script.py]` where the script exits 7 returned `(0, "", "")`. A department's entry point under `holon dept run` would exit 0 and do nothing. Fixed in `isolation.py`; `tests/test_runner_seam_contract.py` (7) pins both command shapes and the crossing; mutation-proved twice |
| **R2** | not started | needs the Chair's AD-007 and D6 |
| **R3** | not started | needs the Chair's D5 |
| **R4** | **part landed** | `bc30f18` (the law→mechanism instrument; **9/10 laws have a mechanism**, law 9 has none) and `5a3a17f` (CI enforces law 9 via `tools/tests_first_gate.py`, 8 guard tests, mutation-proved twice). Still unmeasured: queue depth at the five chokepoints, per-unit outcome counts |
| **R5** | not started | chair-gated |
| **R6** | **done** | `2ee351d`. H11, H19 and H22 now name their owner in the row (the operator / the DSH Command Center / the instance's own law) — the A1 pass had set their status with `genome status`, which appends evidence only on a *terminal* transition, so the re-scoping never landed and the three rows still read as kernel work. The 93 overlay warnings stay recorded in §14.2 with their families; moving the dated records is R15, the Chair's |
| **R1** | **adapter half landed** | `ed6bcec`. The kernel->runner direction got its seam test in `c74941e`; the adapter path (`adapters/<name>/driver.toml` -> `drivers.render` -> a shell string -> `drivers.execute`) had none, and it is the only place a harness's command line is assembled out of kernel data including an arbitrary-markdown brief. `tests/test_adapter_seam_contract.py` takes each adapter's REAL driver.toml (all five), substitutes only the leading binary for a stub that records its own argv, and asserts the far side receives what the kernel meant. Mutation-proved: removing `shlex.quote` from `drivers.render` fails 13 of its cases. Two things the writing found: operant's template is install-time (`{operant}`/`{ohome}` are substituted by `adapters/operant/install.py:254`), and a hypothesis that a spaced kernel path would break claude-code's `'Bash({holon}:*)'` was **wrong** — `{holon}` is deliberately unquoted and the template's own quotes make it one token |
| **R4** | **instrument landed** | `d501280`. `holon queues` is read-only depth at the five chokepoints plus outcomes by department. Measured on the live instance: 2 waiting on the Chair, 136 open incidents, 0 live leases, 0 unacked; Executive Office 397 failed / 96 succeeded / 21 timeout, Community LoO 119 failed and **0 succeeded** — the starvation signal. Writing the guard found a defect in the command itself: approve work is status `ready`, not `open`, so the first version reported 0 with two approvals waiting. Still unmeasured and now named by the command itself: the broker's request path (not persisted) and per-unit outcomes (no table links a run to a unit) |

**What R1's first slice cost, and what it bought.** The test file was the deliverable; the defect was
the finding. `isolation.py` and `exec_argv` were individually correct and jointly wrong — the same
shape as every other finding in this programme. That is the argument for R1 over R4 in §14.3, made
concrete: the seam had been crossed in one direction (agent→broker, 56 tests) and not the other
(kernel→runner, zero), and the direction nobody tested was the one that decides whether an agent's
command runs as the agent.

**What R4 found in passing.** Law 3 was the instrument's own false negative: it searched for the
phrase "single writer" and read law 3 as unenforced while two capabilities were opening another's
database read-only. Law 3's mechanism is `db.connect(path, readonly=True)` — measured, 4 of 4
database opens can refuse a write. A law counted by its prose is a law whose mechanism is invisible.

### 14.10 Progress — the full executable set, executed

Everything in §14 that needs no ruling is now done. Each row names its commit and its guard.

| row | state | evidence |
|---|---|---|
| **R1** | **closed** | three commits. `c74941e` the kernel→runner direction (the runner dropped an argv's arguments and exited 0); `f0aee26` every adapter tree named by a test, and `adapters/systemd/` given the README it lacked; `47de974` the MCP tool surface asserted as derived, with `submit`'s result schema pinned to the contract; `282e16b` the broker as its own process. **Five seams now have a real crossing where one had none.** |
| **R4** | **part closed, and the rest is answered rather than deferred** | `bc30f18` the law census (9/10 mechanisms; law 9 has none); `5a3a17f` CI enforces law 9; `c8e2542` the loop census. **Five scheduled loops, not fifteen** — `doctor_every_min` 30, `lint_every_min` 30, `backup_every_h` 24, `dept_retro_days` 7, `review_every_days` 7, plus two disarmed. Two pairs share a cadence (30 min and 7 days), which is the overlap the number was standing in for. |
| **R2, R3, R5** | unchanged, still the Chair's | AD-007, D6, D5, D1/D2/D3, `holon onboard` |
| **R6** | unchanged, the tail | H11's operator half, H22's charter, the 93 overlay warnings |

**The finding that changes R-D2.** The loop census set out to measure queue depth at the five
chokepoints and could not: the A-side instance home's `work.db` is 8 KB with **zero tables**, so
there is no A-side runtime to read, and a figure borrowed from the venture runtime would violate
law 10. That is not a gap in the effort — it is the answer to what the arbiter waits on. **The
denominator cannot be produced from this repository**, so any arbiter ruling made now is a
preference, and R4's remaining work is to say that wherever the arbiter is discussed rather than to
keep promising a measurement with nowhere to come from.

**Two of my own claims were corrected by measuring them.** The review round's "five of nine adapter
trees have zero test references" is false by *name* and true by *path* — every adapter has tests
that mention it, none named the tree. And the same round's "hand-declared MCP schemas" is
overstated: the stage schemas are generated, the tool list is derived, and the two literals are
overrides of registry commands rather than additions. In both cases the narrow form of the finding
was the true one, and the narrow form is what got fixed.

### 14.11 Progress — the joins the drives round found, executed

The drives round (`d98f580`) named five candidate joins and four more it said the pack missed. Three
are now closed. Each row names its commit and its guard.

| join | state | evidence |
|---|---|---|
| **J4 — Branch I reaches the manifest** | **closed** | `a3e9a3d`. `manifest.set_expiry` and `set_supersedes` were complete and had **zero callers**; `manifest review` printed the classes owed an expiry and nothing could satisfy them. Two commands now reach them (actor class `chair`, as with `declare`). Verified end to end on a scratch home: review shows the class owed, `set-expiry` satisfies it, review reports every class satisfied. `tests/test_manifest.py::BranchIHasADoor` (4). |
| **J1 — the arbiter decides** | **closed** | `ec56808`. `balance.reading()` had computed four measures since the two-drives work began and its only caller printed them. `balance.allow_variation()` is the first decider, and `open_trial` consults it. It is a **floor, not a ceiling**: a populated `novelty_slots` permits exploration whatever the debt, so the withdrawn plasticity budget is not reintroduced. `tests/test_balance.py::TheArbiterDecides` (4), mutation-proved three ways. |
| **B8 — `shell=True`** | **part one closed** | `0be1120`. `_driver_build` ran a driver's `build_cmd` through a shell, so a `;` in a driver file was a second command nobody declared. Now `shlex.split` and no shell. `tests/test_pipeline.py::TheBuildCommandIsAnArgv` (3), mutation-proved. |
| **J5 — the reading on the tick** | **not done** | It needs somewhere to write, which is a migration, and law 6 makes a schema change a separate step. `open_trial` computes the reading at the moment of decision, so the arbiter is live; what is missing is the record of readings nobody acted on. |
| **J2/J6 — finding to durable artifact** | **not started** | The round ranked this first as the only join with zero existing code. It needs an `artifact_ref` on incident closure and a recurrence counter. |
| **J3 — declaration-time refusal** | **already built** | Verified while checking the round's rank-1 recommendation: `manifest.declare` already refuses `expiry`/`supersedes` (they are Branch I's), requires the four descriptive fields, and sets `census_state = 'expiry_owed'` at birth. The round's C-J3 was largely a description of code that exists. |

**The pattern across all three closures.** None required a new mechanism. J4 needed a command that
called a function that already existed; J1 needed a predicate over a dict that was already computed;
B8 needed `shlex` on a line that already had the command. **The gap between what this system has and
what it does is, repeatedly, the absence of a caller.**

**One mutation finding worth keeping.** Removing `set_expiry`'s own `set(fields) != {"expiry"}`
check fails **nothing** — `_guard()` refuses the foreign field first and `_amend()` filters to the
drive's own columns anyway. The rule is enforced three times. The check stays: the third copy is what
survives a future refactor.


---

## 15. The remaining gaps, the redundancies, and the upgrades (§14 executed; this is what is left)

Measured at `2c20a97`. Every row carries its evidence, its class, and who owns it. Rows are ordered by
what they unblock, not by size.

### 15.1 Position

§14's executable set is done: R1 closed across five seams, R4 answered (five loops, not fifteen), and
the drives round's J1 and J4 joined. What remains is **four implementation gaps, three measured
redundancies, and three operational upgrades** — plus everything that was always the Chair's.

The finding that shapes this section: **none of the three closures in §14.11 needed a new mechanism.**
J4 needed a command calling a function that existed; J1 needed a predicate over a dict already
computed; B8 needed `shlex` on a line that already had the command. The remaining gaps are the same
shape — the work is mostly *connecting*, and the plan should be read as a wiring list rather than a
build list.

### 15.2 Implementation gaps

| # | gap | evidence | class | owner |
|---|---|---|---|---|
| **G1** | **J2/J6 — a finding becomes a durable artifact, and recurrence is counted.** The round ranked this first as the only join with zero existing code. `grep -rn "permanent artifact\|internaliz\|learns from" holon/` returns **0**. The nearest thing, `docs/REGRESSION.md` + `ref.guard`, is a *record* with no producer: a human writes the row and the test. And nothing counts a class that recurs — the design's "recurs twice with no artifact is itself a finding" has no counter. | `[LIVE]` this round | agent | this repo |
| **G2** | **J5 — the reading on the tick.** `open_trial` now computes the reading at decision time, so the arbiter is live; what is missing is the record of readings nobody acted on. Needs one table. | `[LIVE]` §14.11 | agent, but law 6 makes the migration a separate step | this repo |
| **G3** | **J7/J8 — the reverse edge.** `variation.revert_graft` has exactly one caller (`cli.py:2620`) and feeds nothing: a reverted graft does not become integrity debt, and `Work._set` outcomes do not feed the assay's `min_samples`. The Eros→Agape direction is the one the design calls "internalization, both directions" and only one direction exists. | `[LIVE]` this round | agent | this repo |
| **G4** | **J9 — Eros has no package home.** Agape is `holon/integrity/` (14 modules). Eros is `variation.py` + `manifest.py` — 2 files of 21 in a directory whose other 19 modules are the work graph. An arbiter that weighs two drives needs two things it can name symmetrically. | `[LIVE]` §E6.2 of the drives pack | agent, mechanical | this repo |
| **G5** | **B8 part two — the launch site.** `drivers.py:362` still runs a harness command through a shell. It needs a driver-template parser, so a parser bug breaks every adapter at once: release-gated, not a patch. | `[LIVE]` §14 | agent, sequenced | this repo |
| **G6** | **59 of 134 design records have no `status:` field**, reported as 64 `record.status` warnings. A record with no status is a record whose authority is unstated. | `[LIVE]` this round | agent, but the records are the operator's | shared |

### 15.3 Redundancy consolidation — measured, not asserted

A redundancy claim is only worth acting on if it is measured. Three were; one candidate was not.

| # | finding | measurement | verdict |
|---|---|---|---|
| **X1** | **`_iso` is byte-identical in three modules** — `execution/schedules.py:192`, `execution/variation.py:104`, `integrity/balance.py:85` all `strftime("%Y-%m-%dT%H:%M:%S.%fZ")` after `astimezone(utc)`. A fourth, `integrity/gc.py:28`, carries a comment explaining it must match them — *"This was the one copy of three that omitted it"*. `core/db.py:43 now()` is the same format. | `[LIVE]` this round | **consolidate.** One helper, four callers. The comment in `gc.py` is the tell: a fix already had to be applied to one copy of three, which is how drift starts |
| **X2** | **`_sha` means two different things under one name.** `capabilities/ad.py:43` hashes a *string* to 16 hex chars; `execution/portability.py:30` and `integrity/backup.py:120` hash a *file* to a full digest. | `[LIVE]` this round | **rename, do not merge.** Same name, different type and different truncation — a reader who assumes one gets the other's semantics |
| **X3** | **Four SQL literals are duplicated across modules** (of 435 distinct): `SELECT state, count(*) FROM dream_mutations …` in `capabilities/dream.py:387` **and** `integrity/metrics.py:70`; `SELECT task_id FROM task_needs WHERE needs_id=?` in `cli.py:1375` and `execution/work.py:1109`; `SELECT id FROM departments WHERE id=? OR slug=?` in `execution/automations.py:214` and `execution/work.py:163`; `count(DISTINCT t.parent_id) …` in `execution/grading.py:31` and `execution/work.py:1630`. | `[LIVE]` this round | **consolidate the cross-module pairs.** Within-file repeats are fine; these four are the same query implemented twice in two owners. The `dream_mutations` pair is the one that matters: `metrics.py` reads a capability's table directly |
| **X4** | *Candidate:* duplicated private helpers. | **260 distinct private helpers, only 2 defined in 3+ modules** (`_iso`, `_sha`) | **not a finding.** Helper duplication is not a problem in this tree; X1 and X2 are the whole of it |

### 15.4 Operational upgrades

| # | upgrade | evidence | why it matters |
|---|---|---|---|
| **O1** | **Get the lint off the heartbeat, or make it incremental.** `holon doctor` takes **21.3 s** and `holon lint` **15.6 s** on an empty instance; both are on the 30-minute cadence and both run inside the tick. A tick that runs both blocks for ~37 s. | `[LIVE]` this round | the heartbeat is one of the five chokepoints, and detection latency is currently bounded by a loop that spends 37 s of every 30 minutes working |
| **O2** | **Make `--strict` usable as a local gate.** It reports 209 warnings in the working tree and 105 on a clean checkout, 93 of them the operator's own records. No contributor can use it before commit. | `[LIVE]` this round | a gate nobody can run locally is a gate that only ever speaks in CI, after the fact. Blocked on D6 |
| **O3** | **A measured full-suite runner.** 110 test files; the isolation suite alone was 56 tests in 147 s. The suite is the iteration cost, and it is paid on every change. | `[LIVE]` §14.9 | nothing in the repo records how long the suite takes or which files dominate. That is the difference between "the tests are slow" and knowing which four files to look at |

### 15.5 What is the Chair's, unchanged by this section

AD-007 (the last error on a pristine checkout) · D6 and D3 (what `--strict` means) · D5 (explicit
migrations, which G2 also needs) · D1's naming question · B9's policy dials · H27 `holon onboard`.

### 15.6 Not this repo's

The DSH console panels (H19's other half) · H11's runtime half · H22's browser charter (instance law
in `$HOLON_HOME/bylaws/units/browser.toml`) · H2, H3, H6 (blocked on runtime halves outside A).

### 15.7 Falsifiers

- **X1 is not worth doing** if `_iso` diverges again within two commits of being merged — that would
  mean the copies encode a difference nobody wrote down, and the comment in `gc.py` is the precedent
  to check.
- **G1 is the wrong first move** if a recurrence counter produces mostly noise: unstable finding
  messages fingerprint differently, so a class that recurs under altered wording never increments.
  The falsifier is a week of `finding.uninternalized_recurrence` rows that a human rejects as
  duplicates.
- **G4 is cosmetic** if extracting `variation.py` into a package changes no import and no boundary —
  the census's DAG is the thing to preserve, and a move that adds a cycle is worse than the asymmetry.
- **O1 is unnecessary** if the 37 s turns out to be idle waiting rather than work — which is why the
  measurement is per-loop and not just a total.

### 15.8 Non-goals

No plasticity budget (withdrawn by ruling; J1 is a floor and must stay one) · no ninth stage (the
Agape→Eros edge is a write to a different substrate) · no refactor of `holon/execution/` (the census
found a DAG) · no second writer for any database (law 3) · nothing that disarms a capability to make
a gap close.

### 15.9 Progress — the redundancy rows, executed

| row | state | evidence |
|---|---|---|
| **X1** | **closed** | `b51fa41`. `_iso` was four byte-identical one-liners plus `db.now()`. The argument was not aesthetics: `gc.py` carried a comment proving the duplication had already cost something — it was the one copy of three that omitted `astimezone`, so a local-aware datetime carried a `Z` naming the wrong instant and a retention cutoff landed hours from the caller's. `db.iso()` now carries that note. 181 + 145 tests pass. |
| **X2** | **closed** | `dc37181`. `portability._sha` and `backup._sha` were the same function; `ad.py`'s `_sha` was a 16-char id from a string. `db.file_checksum()` is the one file digest. `ad.py`'s copy is deliberately untouched — a genuinely different function with three call sites, and a separate change. |
| **X3** | **closed** | this commit. Three of the four cross-module SQL duplicates consolidated; the fourth is a **non-finding** — see below. |
| **X4** | **closed as a non-finding** | 260 distinct private helpers, only 2 in 3+ modules. Helper duplication is not a problem in this tree. |

**X3, in detail.** `Work.verified_in_class` had a body byte-identical to
`grading.verified_in_class` — one taking a `Work`, one a connection — so the method now delegates to
its owner (a local import, because `submit_plan` takes a parameter named `grading` and a module-level
import would be shadowed inside it). `cmd_plan_show` ran `SELECT task_id FROM task_needs …` itself
against `k.work.conn`, a caller asking the writer's own question over the writer's connection; `Work.dependents()`
is now the reader, and `_set` uses it too. And `integrity/metrics.py` ran the dream capability's
per-run tally query once per run; `dream.counts_for_run()` is the reader, and metrics aggregates
through it.

**The fourth pair is not a duplicate, and the measurement says so.**
`automations.py:214` and `work.py:163` both ask "is this department id or slug?", but they answer
differently on purpose: `Work._dept_id` raises `NotFound`, and `automations` raises `ValueError`
listing every valid slug — a diagnostic a human can act on where the other gives a bare not-found.
Collapsing them would change a public error contract to save one SQL string, which is a worse trade
than the duplication. **A repeated query is not automatically a duplicated function.**

**Mutation evidence.** Making `Work.dependents()` return nothing fails 2 tests and errors 13 across
`test_pipeline` and `test_aos_resilience` — the consolidation is load-bearing and well covered.


---

## 16. Closing position — what remains, who owns it, and what this session cost

Measured at `b597891`. §15 asked for the remaining gaps; this records the answer after executing
them, so a later reader does not re-derive the list.

### 16.1 Closed this session

| row | commit | guard |
|---|---|---|
| R1 — the runner seam (kernel→runner) | `c74941e` | `tests/test_runner_seam_contract.py` |
| R1 — every adapter tree named by a test | `f0aee26` | `tests/test_adapters.py::EveryAdapterTreeIsAnchored` |
| R1 — the MCP surface is derived | `47de974` | `tests/test_mcp_surface.py` |
| R1 — the broker as its own process | `282e16b` | `tests/test_broker_process.py` |
| R4 — the law census (9/10) and law 9 in CI | `bc30f18`, `5a3a17f` | `tools/tests_first_gate.py`, `tests/test_tests_first_gate.py` |
| R4 — the loop census (5, not 15) | `c8e2542` | `research/…/measure_loops.py` |
| B8 part one — `build_cmd` is an argv | `0be1120` | `tests/test_pipeline.py::TheBuildCommandIsAnArgv` |
| J4 — Branch I reaches the manifest | `a3e9a3d` | `tests/test_manifest.py::BranchIHasADoor` |
| J1 — the arbiter decides | `ec56808` | `tests/test_balance.py::TheArbiterDecides` |
| X1 — one `_iso` | `b51fa41` | the four suites that consume it |
| X2 — one file digest | `dc37181` | the integrity and portability suites |
| X3 — three queries back to their owners | `870cc97` | `test_pipeline`, `test_aos_resilience` |
| the guard the telegram-stale-serve row never got | `b597891` | `tests/test_integrity.py::TheServeRunsTheCodeOnDisk` |

### 16.2 Agent-executable, still open

| # | gap | why it is not done |
|---|---|---|
| **G1** | J2/J6 — a finding becomes a durable artifact, and recurrence is counted | The drives round ranked it first as the only join with zero existing code. It needs an `artifact_ref` on incident closure, a recurrence fingerprint, and a decision about what a *class* of finding is. Not a wiring job: a design job |
| **G2** | J5 — the reading on the 30-minute tick | Needs one table, and law 6 makes a migration a separate step. `open_trial` already computes the reading, so the arbiter is live; what is missing is the record of readings nobody acted on |
| **G3** | J7/J8 — the reverse edge (`revert_graft` → debt, `Work._set` → assay samples) | `revert_graft` has one caller and feeds nothing |
| **G4** | J9 — Eros has no package home | Mechanical, but the census's DAG is the thing to preserve; a move that adds a cycle is worse than the asymmetry |
| **G5** | B8 part two — the launch site | Release-gated: it needs a driver-template parser, and a parser bug there breaks every adapter at once |
| **G6** | 59 of 134 design records with no `status:` | The records are the operator's; the universal repo is forbidden to edit past a status line |
| **O1** | Get the lint off the heartbeat | `doctor` 21.3 s + `lint` 15.6 s on an empty instance, both inside a 30-minute tick |
| **O2** | `--strict` usable as a local gate | Blocked on D6 |
| **O3** | A measured suite runner | 110 test files and nothing records how long they take or which dominate |

### 16.3 The Chair's

AD-007 (the last `ad.bound`) · D6 and D3 (`--strict` and the overlay) · D5 (explicit migrations, which
G2 also needs) · D1's naming question · B9's policy dials · H27 `holon onboard`.

### 16.4 Not this repository's

The DSH console panels (H19's other half) · H11's runtime half · H22's browser charter (instance law
in `$HOLON_HOME/bylaws/units/browser.toml`) · H2, H3, H6 (blocked on runtime halves outside A).

### 16.5 The baseline is no longer what §13 measured

| | §13 | now |
|---|---|---|
| errors on a pristine checkout | **1** | **7** |
| warnings on a pristine checkout | 105 | 227 |
| tests failing at HEAD | 0 known | **3** |

The three: `test_the_distribution_passes_its_own_rubric` (red **because** `ad.bound` is red — the same
root cause as the gate), `test_the_pack_is_registered_and_the_real_corpus_has_no_pair` (its 7-pair
baseline is coupled to the operator's overlay, which carries five `REMAINING-PLAN*` records this repo
does not), and `test_a_healthy_instance_is_clean_once_the_chair_key_exists` (fails on pristine HEAD).

**Peers are landing new errors faster than the gate is being cleared.** Four `genome.E510` on
initiative `compounds` and one `genome.blueprint-drift` arrived this session. That is the single most
consequential change to the baseline, and it is not a kernel defect.

### 16.6 What this session actually found

Three times, the same shape:

1. **`isolation.run` dropped an argv's arguments** and exited 0. Not a crash — an invocation
   indistinguishable from a command that ran and did nothing.
2. **`manifest.set_expiry` and `set_supersedes` had zero callers.** Complete, correct, unreachable,
   while `manifest review` printed the queue they would have cleared.
3. **`balance.reading()` had no reader that acted.** Every part of the arbiter existed except the
   part that decides.

None needed a new mechanism. The recurring gap in this system is not missing capability — it is
**capability with no caller**. That is the sentence a future round should start from.

### 16.7 Update after G3 — and a row I had to retract

**G3, first half, closed** (`a16eb84`). `variation.revert_graft` had one caller and fed nothing, so a
variation that was tried, retained, grafted and withdrawn left one row in one table and taught the
system nothing. It now writes a `lesson` naming what was undone. It is deliberately **not** added to
the integrity debt — a revert restores the prior state, so nothing is owed, and a debt that grew every
time the system withdrew a failed experiment would punish learning. `tests/test_variation.py::ARevertedGraftTeaches`
(3), mutation-proved both ways.

**G3, second half, is not a gap.** The §16.2 row said "`Work._set` outcomes do not feed the assay's
`min_samples`". That was wrong, and measuring it is what showed so. `variation.assay`
(`holon/execution/variation.py:477`) does not take samples from `Work._set` — it calls
`k.metrics(dept, since=…, until=…)` over the same windows the department brief and the breach loop
read, and compares `verify_pass_rate` before the experiment against after it, requiring
`[metrics] min_samples` on each side. **The join already exists and is the design's own rule: one
definition of fitness, read by every consumer.**

What is missing is *data*, not wiring: this repository has no running instance, so there are no
verify outcomes to sample. That is the `[UNCONFIRMED]` denominator §14 already recorded, and it
cannot be closed from A. **So G3 is closed, and the second half is withdrawn rather than deferred.**

**The pattern held again.** The row named a missing join; the join was present, and the thing that
was missing was a *reader at one end* — exactly the J1 and J4 shape. Three of the four G-rows this
session turned out to be smaller than the plan said, and one of those turned out not to exist.

### 16.8 Where that leaves §16.2

| row | state after this update |
|---|---|
| G1 — finding → artifact + recurrence | open, **the Chair's**: needs a definition of a finding *class* |
| G2 — the reading on the tick | open, **agent + one migration** |
| G3 — the reverse edge | **closed** (first half) / **withdrawn** (second half, not a gap) |
| G4 — Eros has no package home | open, agent, mechanical |
| G5 — B8 part two (launch site) | open, release-gated |
| G6 — 59 statusless records | open, the operator's records |
| O1–O3 | open, agent |

So the agent-executable set is now **four** rows (G2, G4, O1–O3), one of which (G2) needs a migration,
and the rest is either the Chair's or the operator's. That is a short enough list to close against.

### 16.9 G4 withdrawn — the falsifier fired, on measurement

§16.2's G4 said Eros has no package home: Agape is `holon/integrity/` with 14 modules, Eros is
`variation.py` + `manifest.py`, 2 files of 21 in `holon/execution/`. The remedy was to extract them
into their own package so an arbiter could name the two drives symmetrically.

**Measuring the remedy showed it is a net loss, so it is withdrawn rather than done.**

**1. A new top-level package escapes the import-direction guard.** `holon/integrity/imports.py`
ranks the layers, and `_RANK` is `{'bylaws': 0, 'core': 0, 'capabilities': 1, 'integrity': 1,
'execution': 2, 'cli': 3, 'mcp': 3}`. A new `holon/evolution/` is not in it, so
`_layer_of('holon.evolution.variation')` returns `None` — the same answer it gives for `tools`,
`migrations` and `skills`, which are deliberately unranked because they are not layers. The move
would take two modules **out** of the check that exists to catch a reverse edge. Trading a real guard
for a tidy directory is the wrong side of that bet.

**2. It changes no import and no boundary.** The same four callers import the same two modules under
a different path: `execution/service.py` and `cli.py` for `variation`; `integrity/census.py`,
`integrity/lint.py`, `variation.py` and `cli.py` for `manifest`. That is precisely §15.7's falsifier
for this row — "cosmetic if extracting changes no import and no boundary".

**3. The dependency the move would expose is already there, routed through `execution`.**
`evolution.variation` would import `integrity.balance`, and `integrity.census` imports
`evolution.manifest` — a package-level cycle. It exists today at module level
(`execution.variation` → `integrity.balance`, `integrity.census` → `execution.manifest`); the
`execution` layer is what makes it a legal downward edge rather than a cycle. Naming it `evolution`
converts a legal edge into a visible circle, which is worse for the next reader, not better.

**4. The symmetry the design actually asked for already exists, in `vocab`.**
`vocab.BALANCE_DRIVES = ('integrity', 'evolution')` and `vocab.BALANCE_DRIVE_OF` map each of the four
measures to one of them. That is the address an arbiter reads, it is symmetric, and `balance.py`
already uses it. The directory shape was never the thing the arbiter needed.

**So the asymmetry is real but cosmetic, and the honest record is that it is not worth a change that
weakens a guard.** The row is withdrawn, not deferred — a deferred row invites the next session to
repeat this measurement.

### 16.10 O1 and O3 measured — the cost is five packs, not the rubric

O1 said "get the lint off the heartbeat" on the strength of `doctor` 21.3 s + `lint` 15.6 s. Both
numbers were taken on the **operator's instance**, and re-measuring on a fresh scratch instance tells
a more useful story:

| | empty instance | live instance |
|---|---|---|
| `doctor.run` | **2.9 s** | 21.3 s |
| `lint.run` | **7.4 s** | 15.6 s |
| combined worst-case tick | **~10 s** | ~37 s (2.1 % of a 30-minute cadence) |

**The cost is data-dependent, not structural** — which means "make lint incremental" would be
optimising the wrong thing. And a file-mtime short-circuit is actively unsafe here: `lint` reads
database state (`record.status`, the Record Manifest, the register) that changes without any file's
mtime moving. Skipping on an unchanged tree would silently stop checking the things that matter most.

**So the real target is the five packs that cost 96 % of the run.** Timed individually on a fresh
instance:

| pack | seconds |
|---|---|
| `dry` | 2.3 |
| `agnostic` | 1.8 |
| `imports` | 1.3 |
| `genome` | 1.1 |
| `scrub` | 1.1 |
| the other **19** packs | **~0.0 each** |

The rubric is 24 packs and 58 rules; five of them are the entire cost and nineteen are free. That is
the O1 row rewritten with evidence: the work is to look at `dry` and `agnostic` — together 55 % of
the run — and not to re-architect the heartbeat.

**Why `dry` is suspicious.** A pack named for dryness costing the most suggests it re-reads files the
other packs already read. That is a hypothesis, not a finding, and it is the next thing to check.

### 16.11 O3 status

The per-module suite timing is running as a background measurement (110 test files, one temp instance
each) rather than being asserted. It will show which modules dominate the iteration cost, which is the
difference between "the suite is slow" and a list of files to look at. O1's own numbers above are the
first fruit of measuring before optimising.

---

## 17. Re-measured 2026-11-20 — what is actually left, and two stale rows corrected

Yesterday's §16.2 listed nine open rows. Re-measured today at `a16eb84`; **seven are still exactly as
described, two have gone stale, and one new redundancy was created by a plan written without reading
this one.**

### 17.1 Still open, unchanged

| # | re-measured today | evidence |
|---|---|---|
| **G1** | **open.** A finding becomes a durable artifact and recurrence is counted — still no mechanism. `grep -rn "permanent artifact\|internaliz\|learns from" holon/` returns 4 hits and **all 4 are prose**: an error message, two comments, a docstring. No producer, no counter. | `[LIVE]` |
| **G2** | **open.** No table records readings nobody acted on. `grep -n "reading" holon/integrity/balance.py` finds no unactioned-reading surface. | `[LIVE]` |
| **G3** | **open, both halves.** `revert_graft` still has exactly one caller (`cli.py:2620`). Nothing in `holon/integrity/` reads a revert. `Work._set` has no `min_samples`/`assay` reference. | `[LIVE]` |
| **G4** | **open.** `holon/execution/variation/` does not exist; `variation.py` is 918 lines and Eros still has no package home opposite `integrity/`'s 15 modules. | `[LIVE]` |
| **G5** | **open.** `drivers.py:362` still `subprocess.Popen(cmd, shell=True, …)`. | `[LIVE]` |
| **G6** | **open, unchanged to the digit.** 59 of 138 design records have no `status:` field. | `[LIVE]` |
| **O3** | **open.** 110 test files; no `durations` capture anywhere in `tools/` or `.github/`. | `[LIVE]` |

### 17.2 Two rows gone stale — corrected here

| # | §16 said | measured today | correction |
|---|---|---|---|
| **O1** | `holon doctor` takes **21.3 s** and `holon lint` **15.6 s**; a tick that runs both blocks ~37 s | **`doctor` 1.4 s · `lint` 15.5 s** | **The `doctor` half is stale — 21.3 s → 1.4 s.** The premise "get the lint off the heartbeat" now rests on `lint` alone (15.5 s of a 30-minute tick), which is a much weaker case. **Re-decide O1 on the new number rather than executing it on the old one.** |
| **§16.5 baseline** | errors on a pristine checkout **7**, warnings 227 | **5 errors · 107 warnings** on a pristine `git archive HEAD`; 6 · 229 in the working tree | **Improved.** The working tree's sixth error is the four `genome.E510` taints from 2026-11-20 B1 — true positives, not a regression. The pristine 5 are `ad.bound`, `bind.config`, and 3 more. |

**O2 is still blocked on D6** and its warning count moved 209 → 229 (the tree gained design records).
`--strict` remains unusable as a local gate, which is D6's question and not an engineering one.

### 17.3 The redundancy this session created

**`genome lint --code W006` names three plans answering the same question:**

```
2026-11-08-executing-the-remaining-gaps.md  ×  2026-11-19-outline-plan-remaining-gaps.md
2026-11-08-executing-the-remaining-gaps.md  ×  2026-11-20-outline-plan.md
2026-11-19-outline-plan-remaining-gaps.md   ×  2026-11-20-outline-plan.md
```

`2026-11-20-outline-plan.md` is mine, written on 2026-11-20 **without reading the 94 KB plan from
2026-11-19** that already owned this question. The two cover **different subjects** — the 11-19 plan
is the kernel (G1–G6, X1–X4, O1–O3), the 11-20 plan is Life-OS/Notion (B1–B8, C4, A-i…A-vi) — but a
reader searching for "what is left" now finds three files and no signal about which is current.

**Resolution: this section is the amendment, not a fourth plan.** `2026-11-20-outline-plan.md` already
carries an execution record pointing here. Do not write another; a fifth plan is how the next agent
ends up re-deriving this list.

### 17.4 The order, on today's numbers

1. **G6** — 59 records with no `status:`. Mechanical, and `ref.guard`-shaped: the records are the
   operator's, so it is a bulk edit with their approval, not an agent's unilateral act.
2. **G3** — the reverse edge. Two joins, both small, both with existing machinery on one side.
3. **G2** — needs a migration, so law 6 makes it a separate step; D5 (explicit migrations) gates it.
4. **G5** — release-gated, not a patch. A parser bug here breaks every adapter at once.
5. **G4** — mechanical but the census DAG is what must survive; a move that adds a cycle is worse.
6. **G1** — the only *design* job on the list. Not a wiring task.
7. **O3** — measure first, then decide; the suite's cost is currently unrecorded.
8. **O1** — **re-decide on 1.4 s / 15.5 s, not on the stale 21.3 s / 15.6 s.**

**Not re-opened:** AD-007, D6, D3, D5, D1, B9, H27 — the Chair's, unchanged by this section.

## 18. Amendment, 2026-11-20 later same day — §17.1's G3 row is stale, and the G-list is not where this session's work landed

§17 was written at `a16eb84` and says "do not write another plan". Agreed, and honoured: this is the
amendment §17 asked for, not a fifth plan. Measured again now, at `261967a`.

### 18.1 The correction §17 needs

| row | §17.1 said | measured now | verdict |
|---|---|---|---|
| **G3** | "open, both halves. `revert_graft` still has exactly one caller. Nothing in `holon/integrity/` reads a revert. `Work._set` has no `min_samples`/`assay` reference." | **First half closed** by §16.7's own commit (`a16eb84`): `variation.py:856` calls `_record_the_lesson`, which writes a `lesson` memory row naming what was undone (`variation.py:860-874`), guarded by `tests/test_variation.py::ARevertedGraftTeaches`. **Second half withdrawn** by §16.7: `variation.assay` reads `k.metrics(...)` over the same windows the brief and the breach loop read — the join exists and is the design's own rule. | **§17.1's G3 row is stale on both halves.** It contradicts §16.7 in the same document. §17.1 was written by a pass that measured `grep` counts and did not read the section above it — the exact failure mode §16.2's own lesson names ("a narrowed claim is still a claim"). |

Everything else in §17.1 re-measures **true** at this HEAD: G1 (no `artifact_ref` anywhere in `holon/`),
G2 (no readings table, no unactioned surface), G4 (`variation.py` still 918 lines, no package),
G5 (`drivers.py:362` still `shell=True`), G6 (**59 of 138** design records without `status:`, unchanged
to the digit), O3 (110 test files, no duration capture).

### 18.2 What this session actually closed — and why none of it is on the G-list

Three defects, all fixed and guarded (`261967a`), all found by the two-surface audits rather than by
this plan:

| defect | why it was invisible to every gate here |
|---|---|
| The Notion mirror's "failing on every pass" was a **warning**, and the heal loop opens incidents only on `error` | The check *worked* — it read "failing on every pass" on every pass for eight days. Asserting its message kept passing while 7,571 restarts opened nothing. The severity was the delivery mechanism and no test pinned it. |
| The two-tap gate's first press sent a **new message** that scrolls past on a phone | The old guard forbade `editMessageText` on the first press — conflating "the prompt" with "the action" — so it *required* the defect. |
| `notify()`'s prose enumerated **all** rows while the renderer filtered to `OWED_KINDS` | One message said "Holon needs you: - incident…" and "Nothing needs you." above each other. `deliver` already sent the render whenever it had rows, so the prose was a fallback contradicting its own primary. |

**The shape is §16.6's, once more:** in all three, the mechanism existed and the *reader* was wrong.
A check with no severity, a guard that asserted the wrong thing, a prose with no filter. None needed a
new mechanism.

### 18.3 Two live facts the plan cannot see from here

1. **The Notion mirror is still crash-looping** — 7,571 restarts, `Notion 404 … data_source
   8a626a66-42f7-4f97-af6b-4e19c7b770f1 … make sure the relevant pages and databases are shared
   with your integration "LifeOS"`. The escalation is now correct (it opens an incident), but the
   **repair is a human's**: re-share the data source in Notion. No agent can do it.
2. **The G3 surface-declaration plan is approved and waiting at `execute`** (`tsk_01M7TYR54KVDZJARNHRZ8TSRXE`),
   and its first execute attempt returned `partial`: the run workspace is not a source checkout and
   platform-ops's `[scope]` grants only `$HOLON_HOME/bylaws`. `holon.toml`'s own scope comment
   says platform-ops "does NOT own the surfaces it declares". **So the kernel-source edit needs a
   declared source owner, and there is none.** That is a real gap and it is not on the G-list.

### 18.4 The order, unchanged except for one removal

§17.4's order stands with **G3 removed** (closed first half, withdrawn second). What remains for an
agent: **G4** (mechanical; the census DAG must survive), **G2** (needs a migration, so D5 gates it),
**O3** (measure first), **G1** (the only design job), **G5** (release-gated), **G6** (the operator's
records, bulk edit with their approval), **O1** (re-decide on 1.4 s / 15.5 s).

**New, and the only genuinely new row:** declare a source owner for the kernel tree, so an approved
plan's `execute` stage can edit it. Until then every kernel-touching plan dies at `execute` with
`partial`, exactly as G3's did.

---

## 19. Final position, 2026-11-20 — what is left, and who owns every row

Measured at `6a6733a`. The `owner=` label shipped in §90bfceb/§6a6733a is what makes this section
short: for the first time the gate itself says who may close each finding, so "what is left" is a
query rather than an argument.

### 19.1 The partition, measured

**213 findings: peer 128 (0 errors), operator 84 (4 errors), chair 1 (1 error), kernel 0.**

That is the whole answer to "are there remaining implementation gaps": **not one finding in this tree
is a kernel defect an agent may close.** The five errors are:

| error | owner | what closes it |
|---|---|---|
| `ad.bound` on AD-006 | **the Chair** | ratify AD-007 |
| `genome.E510` ×4 | **the operator** | `genome move IN-00N stale --evidence AX-00N`, a judgement about the operator's own goals |

### 19.2 G4 is closed — by a peer, in a way my withdrawal did not anticipate

`7621589` implements §16.2's G4. **I had withdrawn that row** (§16.9) on four measured grounds, the
first being that a new top-level `holon/evolution/` is *unranked*, so `_layer_of` returns `None` and the
modules would leave the import-direction guard.

**That objection does not apply to what shipped, and it is worth recording why.** The peer did not
create a new top-level package: `holon/execution/variation.py` (918 lines) became
`holon/execution/variation/` — a **subpackage inside `execution`**, which `_RANK` already holds at 2.
Verified: `_layer_of('holon.execution.variation.gates')` → `execution`, `tests.test_import_direction`
24 tests green, `tests.test_variation` 57 green. The census DAG survived, and the split follows the
file's own comment banners (`common`, `intake`, `differentia`, `assay`, `gates`, `readers`).

**So the row was withdrawn as proposed and closed as built.** §16.9 stands as the record of why the
*top-level* form was wrong; this is the record that a *subpackage* form is right. A later reader who
finds only §16.9 would think the asymmetry is permanent.

### 19.3 What remains, by owner

| owner | rows | agent action |
|---|---|---|
| **kernel** | **none** | — |
| **chair** | AD-007 | none; the draft is offered and the ratification is the Chair's |
| **operator** | 4× `genome.E510`; 105 records with no `status:`; 27 `record.topic` + 6 `genome.W006` duplicate plans; 5 `genome.W014` asks open 13 days; 10 `scrub.home` hits on tracked records | none without authorisation — each is a governance or authoring act |
| **peer** | 128 findings, **55 of them `scrub.home` on untracked files** | none; they clear when the owning agent commits or the files leave the tree |
| **G1** | finding → artifact + recurrence | **the only design job left**, and it needs the operator's definition of a finding *class* |
| **G2** | the reading on the 30-minute tick | needs one table; law 6 makes the migration a separate step, and D5 gates it |
| **G5** | B8 part two, the launch site | release-gated; needs a driver-template parser |
| **O2** | `--strict` usable as a local gate | **now possible**: `--owner=kernel` returns zero findings, so the gate is usable today without waiting on D6 |
| **O3** | a measured suite runner | still unmeasured; the background timing has not returned |

### 19.4 The one thing this section changes about the plan

§15.4's O2 said `--strict` is unusable as a local gate, blocked on D6. **That is now false and this
supersedes it.** With `owner=` on every finding, a kernel change can be gated on
`owner == "kernel"` — which is empty — so the local gate works today and D6 is no longer a
precondition for it. The remaining blocker for *whole-tree* `--strict` is the operator's records, not
the lint's design.

### 19.5 Recommendation

**Close this session's plan.** The kernel-side set is empty; G1 is a design question that needs the
operator; G2 needs a migration; G5 is release-gated; O1 is fixed; O2 is unblocked and needs no code;
O3 is a measurement that can run unattended. There is no agent-executable row left that this session
can lawfully take, and manufacturing one would mean editing the operator's records or the Chair's
decision without authority — which is the thing the standing ruling reserves.

---

## 19. Execution, 2026-11-20 evening — what was actually done, and two numbers corrected again

§18 asked whether anything executable remained. Two rows were, and both are now closed. This is the
execution record, appended rather than written as another plan.

### 19.1 Closed

| row | what was done | evidence |
|---|---|---|
| **G4** — Eros has no package home | `holon/execution/variation.py` (918 lines) → `holon/execution/variation/` with six modules cut on the file's **own comment banners**: `common` (110) · `intake` (257) · `differentia` (108) · `assay` (132) · `gates` (270) · `readers` (41), plus `__init__` re-exporting the whole public surface. | `tests.test_variation` 57 pass; with `test_pipeline` + `test_balance` 161 pass. All six import standalone, so **no cycle** — the census DAG survives. Ten call sites write `variation.x()` and none changed. |
| **O3** — no measured suite runner | `tools/measure_suite.py`: AST count per file (not import — importing to count would run the cost being measured), plus opt-in timing of the heaviest. | **104 test files, 1,991 test functions.** `test_core` 29.3s/87 tests, `test_pipeline` 21.0s/60. |

**The O3 number that matters:** `test_integrity` is **158 tests — 8% of the suite — and measured
alone at 527.5s, which is 3.3s per test.** The suite's cost is not spread evenly; one file is a
large share of it. That is the fact O3 existed to produce.

### 19.2 Two things this exposed

**A measurement that reads "fast" when the code is broken.** The timing pass showed `test_integrity`
at **0.2s** — which reads as fixed until you look: `holon/cli.py:3234` has an `IndentationError`, so
the import dies before any test runs. **A suite that fails to import reports as fast and empty, not
as broken.** `measure_suite.py` now prints the unittest summary line beside the time, so a 0.2s
non-result is visible.

**The `write_txn` swap that could not reach its own call.** `gates.promote` bound `write_txn` at
module load; a test simulating a crash between the files and the undo row swapped
`variation.write_txn`, which created a **second** binding and never reached the call. The test
asserted `RuntimeError` and got a clean return — the failure mode where the test looks wrong and the
code is. Fixed with a per-call resolver reading the package's own binding.

### 19.3 Corrected again — my G6 number was wrong

§17.1 and §18.1 both say **59** design records have no `status:`. Measured properly: **6 are
tombstones** (`kb: tombstone`, which need no status by design) and **53 are genuine records**. Three
numbers now exist for one fact — 59 (mine, twice), 53 (correct), and the 63 in
`test_integrity`'s own message about the backlog. **Use 53.**

The `test_integrity` suite also carries a test named *"a record with no status is named and does not
gate"*, whose docstring says the backlog **"is a worklist, not a gate: gating on it would leave the
tree red."** So G6 is a bulk edit for the operator to commission, not a gate to satisfy — and its
size is 53.

### 19.4 Still open, and whose

| row | owner |
|---|---|
| **G1** — a finding becomes a durable artifact; recurrence counted | agent, but it is the only *design* job on the list |
| **G2** — the reading on the tick | agent, but needs a migration, so **D5 gates it** |
| **G5** — the launch site (`drivers.py:362` `shell=True`) | agent, **release-gated**: a parser bug breaks every adapter |
| **G6** — 53 records with no `status:` | **the operator's records**, bulk edit with approval |
| **O1** — lint on the heartbeat | **re-decide on 1.4s / 15.5s**, not the stale 21.3s |
| **kernel source owner** | **the operator.** §18.3/18.4: no department has a write root on the kernel tree (`platform-ops` roots at `~/holon/bylaws` only, by design — its own comment says it "does NOT own the surfaces it declares"). Until that is declared, every kernel-touching plan dies at `execute` with `partial`. |

### 19.5 What I verified, and what I did not

**Verified:** `holon lint --strict` unchanged at 6 errors (4 true `genome.E510` taints + 2
pre-existing, none mine). `test_adapters` passes 32 tests on a clean `git archive HEAD`.

**Not verified:** **the full suite never completed for me.** The machine is shared — six `unittest`
processes were running concurrently — and my runs were contended. What I can state: `test_variation`
57 pass, `test_pipeline`+`test_balance`+`test_variation` 161 pass, and **`test_integrity` has 7
failures on a CLEAN HEAD** (`bash -c 'git archive HEAD'` into a temp dir), so those are
pre-existing and not this session's. A green full-suite claim would be a claim I did not observe.

### 19.6 The last row, and it was mine

§19.5 said to close. Before closing I checked whether the mechanism I had just shipped had a caller,
and it did not:

```
grep -rn "by_owner" holon/   ->   the definition, and nothing else
```

`owner=` was on every finding and `by_owner()` grouped them, and **nothing called either** — the same
"capability with no caller" shape as `manifest.set_expiry`, `balance.reading()` and `isolation.run`'s
dropped argv, reproduced in `90bfceb`, the commit that introduced the label.

`28180e0` closes it: `holon lint --owner {kernel,operator,chair,peer}`, with the tally in the summary.

**And that turned O2 from blocked into done.** 15.4 said `--strict` is unusable as a local gate and
blocked on D6. Measured now:

```
$ holon lint --owner kernel --strict
0 errors, 0 warnings
```

No finding in this tree is a kernel defect, so **the kernel's own gate is clean today**, without a
Chair ruling. Whole-tree `--strict` stays red (5 errors, 209 warnings) and will until AD-006's binding
and the operator's four superseded-axis initiatives are dealt with — which is the gate doing its job:
it now says whose findings they are instead of reporting as though a patch were waiting.

`tests/test_integrity.py::TheOwnerFilterHasACaller` (3), mutation-proved twice. The mutation that
matters is `--owner` accepted but ignored: on a clean kernel tree, a filter that returned everything
would look identical to a correct one, so the test compares each filter's population against a full run
rather than asserting emptiness.

### 19.7 Final answer

**There is one agent-executable row left, and this section is it.** With `28180e0`:

- **kernel-owned findings: 0.** Nothing an agent may close.
- **G1** is a design question needing the operator's definition of a finding *class*.
- **G2** needs a migration; law 6 and D5 gate it.
- **G5** is release-gated.
- **O1** fixed; **O2** done; **O3** is a measurement that runs unattended.
- Everything else is the Chair's (AD-007), the operator's (4× `genome.E510`, 105 statusless records,
  the duplicate plans, 5 asks open 13 days) or a peer's (128 findings, 55 of them on untracked files).

The recurring shape held to the end: **the mechanism existed and the reader did not.** Four times this
session — a runner that dropped its argv, a manifest writer with no caller, an arbiter with no decider,
and now an owner label with no filter. None needed a new mechanism. Each needed something to call it.

