# Outline plan — the remaining implementation gaps

**Status:** `proposed` · **Date:** 2026-11-19 · **Owner:** the operator (the Chair), with agent-executable
work named per row.

## 1. What this plan is

Every work item still open at `0c89587`, consolidated into one sequence:

- the register's 20 open or blocked rows (`TODO.md`, ids H11–H30 and M1–M5),
- the five decisions a fresh-context review of the two-drives architecture produced
  (`research/audits/context-pack-2026-11-19-round2-aos/ROUND-REVIEW.md`, D1–D5),
- the residues of the two-drives programme itself (the arbiter, the Agape→Eros edge, Branch E's
  arming, the `record.*` carve-out, census/redundancy scheduling).

It does **not** re-open anything ratified: the Chair's standing decisions in `docs/STATUS.md` §3 and
the two-drives design's accepted shape (`docs/design/2026-11-18-the-two-drives-in-tandem.md`) are
inputs, not questions.

## 2. The shape: four workstreams and one discipline

| stream | what it is | who can move it |
|---|---|---|
| **W1** | correctness defects sitting at HEAD — small, isolated, no decision needed | an agent, now |
| **W2** | finishing the two drives — the arbiter, the edge's routing, Branch E's arming | agent for the code; **Chair for arming** |
| **W3** | HOLON-MEM v2, Batches 1–4 | agent, in order; Batch 5 is Chair-gated |
| **W4** | harness seams, onboarding and the browser charter | mixed; three items are Chair-gated |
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

## 8. Decision gates — the Chair's, collected in one place

| id | decision | what it unblocks | cost of leaving it |
|---|---|---|---|
| **D1** | where the Agape→Eros edge should land: `repair` (Agape, current) or `variation` (Eros) | W2.1, W2.2 | the mechanism keeps its name while doing the other drive's job |
| **D2** | the arbiter's rule: proportional with per-drive floors, plus an integrity-debt freeze | W2.2, W2.3 | the trade stays implicit in a config off-switch and shared budget contention |
| **D3** | whether `record.*` findings should fail `lint --strict` on an overlay | the manifest's bite on the operator's own tree | a false `[record]` declaration passes with exit 0 |
| **D4** | whether census and redundancy belong on the heartbeat | periodic detection of orphaned and unconsumed classes | census is deliberately off (1.33 s walk); redundancy has no scheduled reader at all |
| **D5** | whether migration should require an explicit step rather than riding on DB open | the outage class, permanently | any writable kernel over a live home can still upgrade production |
| — | H20's four, H3, H6, H27's D1–D3, M5, and **Branch E's arming** | their streams | recorded in `TODO.md` and `docs/STATUS.md` §5 |

## 9. Falsifiers — what would make this plan wrong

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

## 10. Progress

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

## 11. Resume here

- **W1 is done; W2 is blocked** on D1 and D2. Do not start W2 by picking an arbiter rule.
- **Next executable work: W3.1** (M1 — the read-side scope fence and the secret scrub), which needs
  no decision and is a security item.
- **First move:** W1.1 — the pristine-tree `ref.guard` / `ref.link` failures. Highest measured
  severity, no decision needed, and it is the distribution failing its own gate from a cold start.
  The read-write hazard behind the 2026-11-18 outages is already closed (`readonly=True`); what
  remains there is W1.3's hard-coded path.
- **Before any W2 work:** put D1–D5 to the operator in one message; W2 is blocked on D1 and D2.
- **Evidence to cite when a row closes:** the guard's test name, the `lint --strict` line, and the
  commit — appended to `TODO.md`, never overwriting the row's history.
