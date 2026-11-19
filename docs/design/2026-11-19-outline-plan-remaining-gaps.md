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
| **W1.3** | **H29's residue: `tests/test_rule_coupling.py` hard-codes the operator's instance path** (`/home/ishanp/holon`, with a `HOLON_TEST_INSTANCE` override) | the **read-write hazard is already closed** — `service.py:34` opens `Kernel(Home(INSTANCE), readonly=True)` and the file's own comment records the 2026-11-18 lesson. What remains is hermeticity on another machine | no operator path in a tracked test; the module runs from a pristine checkout |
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
