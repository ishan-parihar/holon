# CONTEXT PACK — context-pack-2026-11-21-gap-delta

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


# SECTION A-STATE

# FILE: _kernel/tmp/GAPS-2026-11-21.md (lines 1,70)

# Gaps, issues and bugs — 2026-11-21

Measured at `main` ec847ad. Both gates are clean: `holon lint --strict` **0 errors, 215 warnings**;
`genome lint` **0 errors, 11 warnings, 1 info**. The AD corpus is fully bound for the first time.

Every row names its owner and what closes it. Where a row has a branch or commit, the row says so.

## 1. Kernel bugs, open — an agent may close these

| id | defect | evidence | what closes it |
|---|---|---|---|
| K1 | **Nineteen tests never execute.** `tests/test_decider_state_cap.py` has 19 module-level `def test_*` and **zero classes**. unittest collects only `TestCase` subclasses. | `python3 -m unittest tests.test_decider_state_cap` → `Ran 0 tests. NO TESTS RAN` | wrap them in a `TestCase`; `lint` already reports it as `tests.unreachable` |
| K2 | **The judge calls a method that does not exist.** `service._judge` calls `self.decider.pass_bar(self.decider.answered_by)`; `Decider` has neither. Tests pass because no fixture configures a lane, so the line is never reached. | `grep -c "decider.pass_bar" service.py` → 1; `grep -c "def pass_bar" decisions.py` → 0 | port `pass_bar`+`answered_by` from `aos/gate-classification` (commits `179ddc4`, `b329591`) |
| K3 | **The full suite does not finish.** Stalls at ~3,762 dots on `verify_pass_rate` — an experiment waiting on 5 model samples. | 40-minute runs, no terminal line | bound the wait or skip-by-default; a suite that cannot finish cannot gate |
| K4 | **Six inherited test failures**, identical on main's own checkout | `test_notion.Schema`, `test_deepseek_harness` ×2, `test_integrity.Lint` (rubric), `test_integrity.Doctor` (staleness), `test_integrity.NoTwoLiveRecordsAnswerOneQuestion` | per-test; the last may be reporting something true about the AD/RG corpus |
| K5 | **`pass_bar` design reconciliation.** A peer began a version keyed on *model*; the landed one keys on *lane*. Neither is on main. | `git log -S pass_bar` | pick one; the model key is the more precise of the two |

## 2. Fixed and landed this arc

`main` advanced from `a787772` to `ec847ad`, 3 commits, 0 lint errors from 5, 118 tests OK.

| commit | defect | guard |
|---|---|---|
| `ca0612a` | **A crashed dream pass wedged the watermark permanently.** `watermark()` read `ORDER BY started_at DESC LIMIT 1` over every row with a non-NULL `watermark_to`, including a pass that started and never finished — so a crash advanced the watermark past unread runs and every later pass skipped them. Two `holon dream run` calls also both proceeded. | `test_a_pass_that_never_finished_does_not_move_the_watermark`, `test_a_second_pass_over_one_scope_is_refused`, +5 |
| `8d3a350` | **The command handed to a body could reach a different Holon.** `briefs.holon_command` returned `shutil.which("holon")` unconditionally; an installed launcher hard-codes its own checkout and prepends it to `PYTHONPATH`. Any worktree carrying a new memory migration failed supervisor conformance with `this instance was migrated by a newer Holon`. | `test_a_launcher_elsewhere_is_not_used`, +3 |
| `ec847ad` | **Four initiatives pointed at axes AD-006 retired** (`genome.E510`), and AD-006 had no binding | `test_no_initiative_compounds_a_superseded_axis`, `test_the_corpus_has_no_unbound_record` |

Also carried in from `aos/gate-classification` (16 commits) and `aos/dream-lease`: the 429-treated-as-dead
gate, the streak counting reads not runs, checks sharing names across scopes, incidents closed by failures
still failing, the local decision lane with no caller, partial answers returning a silent `None`, and six test
fixtures inheriting the production lint cadence — which is what made the suite unable to finish.

## 3. Governance — the operator's or the Chair's, not an agent's

| row | owner | what closes it |
|---|---|---|
| 5 × `genome.W014` — asks open 14 days | **operator** | re-ask or withdraw (Q1–Q5, all dated 2026-11-07) |
| 60 of 139 design records with no `status:` | **operator** | an authoring act |
| 69 × `scrub.home` | mixed | mostly untracked files |
| 6 × `genome.W006` duplicate plans | **operator** | pick one owner per question |
| `H20` — the `--supervisor` shell, and what a browser's children may run as | **Chair** | register says owner-elsewhere |
| `H22` — the browser charter contradicts its own manifest | **Chair** | instance law, not repo |
| `H27` — `holon onboard`, decisions D1–D3 | **Chair** | register |
| `M5` — HOLON-MEM read-fence scope policy | **Chair** | register, §3 |

## 4. The register is stale

`M1`–`M4` are marked **open** and are fully built. Verified by reading the code, not the prose:

- `M1` — `tests/test_memory_scope_fence.py`, `tests/test_memory_scrub.py` exist
- `M2` — `0008_memory_versions.py`, `holon memory revert`, `holon memory history`
- `M3` — `0009_dream.sql`, `holon/capabilities/dream.py`, `holon dream run/report/approve/revert`; **the lease half was missing and is now added** (`0011`, above)
- `M4` — `0010_memory_rules_scoped.sql`, `holon metrics --dept`

A register that says "open" about shipped work is the failure mode the register itself warns about.

## 5. Untracked work in the tree

53 untracked files, including the whole `docs/design/2026-11-16-job-outreach/` directory and
`tests/test_decider_state_cap.py` (K1). These clear when their owner commits them or they leave.

## 6. Incident, unresolved

During this landing I ran `git checkout -- .` in the main checkout to restore three new files that
`git update-ref` had left absent. It also reverted **30 modified files to HEAD**, discarding peers'
uncommitted edits — including `docs/BYLAWS.md`, `docs/REGRESSION.md`, `holon/execution/service.py`,
`holon/integrity/doctor.py`, `holon/capabilities/decisions.py`, `docs/COMMANDS.md`. The 53 untracked
files were untouched. Uncommitted working-tree changes have no git object behind them, so `git fsck`
will not find them; the dangling commits it reports have not been examined and are not assumed to be
theirs. Tracked separately — it does not change any row above.

# SECTION B-ASK

# FILE: research/audits/context-pack-2026-11-19-rulings/RULINGS.md (lines 1,62)

# RULINGS — the verified recommendation sheet (2026-11-19)

One row per pending ruling. Each carries the **verified recommendation**, the reasoning that holds
after checking it against the artefacts, and the one thing that would change it. Everything here was
verified against the tree this session — where a recommendation rests on an unverified row, it says
so and prices the alternative.

The full review is `RESPONSE.md` (36,789 chars, Hydrogen at xhigh); the verification of every claim
is `VERIFICATION.md`.

## The order that matters

The reviewer's closing section and my verification agree on the top three — with one correction: the
plan's R1 premise is **partly false** (the isolation seam is tested), so R1's cost is lower than the
plan said and its adapter half is the real residue.

| # | ruling | verified recommendation | one-line reason |
|---|---|---|---|
| 1 | **R7** (explicit migrations) | **Yes, now** — and fail fast on a DB whose schema version is NEWER than the kernel's, plus a pre-migration snapshot | the 2026-11-18 outage class is live; any writable kernel migrates on DB open; it is the only ruling that removes a one-way-door risk before other work builds on it |
| 2 | **R4** (`--strict` meaning) | **Scoped zero-tolerance**: keep the strict gate on authored surfaces, classify the 93 overlay warnings separately (promotable to a hard failure if declared), commit the CI job that runs it | global zero needs either rewriting history (forbidden) or permanent suppression (breaks the gate); scoped zero is the only version that can go green and stay honest |
| 3 | **R3** (AD-007) | **Conditional yes** — the condition is not extra ceremony: the minted text must not re-litigate AD-006, must state the operative new ruling, and must carry a `binding` and a `falsifier` | ADs are immutable once minted; a ruling baked into the wrong record needs another irreversible record to correct. Note: manufacturing the "official text" is not an agent's act — see below |

## The sixteen, in brief

| id | ruling | verified recommendation | what would change it |
|---|---|---|---|
| **R1** | where the Agape→Eros edge lands | **Defer the routing; fix the naming now.** The design's F1–F3/F8 show zero coupling objects and no edges; my own ruling sheet could not name the misnamed mechanism either — that is the finding: read `vocab.py` (does it know `variation`?) and `service.py::triggers` first | `vocab.STAGES` has `repair` but **no** `VARIATION` member (verified); the edge cannot be routed to a stage that does not exist |
| **R2** | the arbiter's rule | **Do not rule yet** — `balance.py` gates nothing and the loop-redundancy row (15 loops in `service.py::triggers`) is unmeasured; an arbiter needs denominators | a read-only trigger-overlap sample that shows the drives actually contend |
| **R3** | AD-007 superseding AD-006 | **Conditional yes** (above) | an AD-007 draft that re-litigates AD-006 instead of superseding it |
| **R4** | the `--strict` contract | **Scoped zero-tolerance** (above) | the 12 non-overlay warnings growing instead of shrinking |
| **R5** | do `record.*` findings fail `--strict` on an overlay | **No** — drop `--strict` for the overlay's lint; raise overlay violations as explicit `[WARN]`s | a measured overlay gate that people actually read |
| **R6** | census + redundancy on the heartbeat | **No** (with CI/daily-report gates if they are ever scheduled), plus a delete budget per lint rule family | census cost moving off 1.33 s, or a class actually orphaning |
| **R7** | explicit migration step | **Yes, now** (above) | a shipped migration that cannot fail because its DB-open caller is dead — the safety property is the point |
| **R8** | drop `shell=True` | **Yes — at two sites, not one:** `drivers.py:362` (the harness launch) and `service.py:1384` (the driver build command). Sequence: arg-listify the **build** command first (a pure precursor), then the launch — which needs a driver-template parser, so it is a release-gated change, not a patch | the template parser breaking a driver's quoting; that is why the build site goes first |
| **R9** | `holon.toml` ownership | **Layered**: instance owns values; kernel owns key names, types, defaults, unknown-key policy; instance owns policy dials, kernel owns their shape; kernel never writes the instance file | a config key that genuinely cannot be typed without instance context |
| **R10–R12** | `holon onboard`'s genesis | **Not in evidence** — the pack named H27 but did not slice its record. Open a delta round with `docs/design/2026-11-18-onboarding-surface-audit.md` sliced in | that record existing and being sliceable |
| **R13** | bind an employee to jcode | **Defer, bounded** — close it explicitly ("not in this plan's scope; to be scheduled") rather than holding a register row indefinitely; H6's row says the seam's conformance is 1/5 | a scheduled follow-up row that names jcode |
| **R14** | the browser charter | **Not in evidence, and correctly deferred** — it is instance law in `$HOLON_HOME/bylaws/units/browser.toml`, not this repo's to rule | — |
| **R15** | the 93 overlay warnings | **Move the dated records to the overlay physically**, with a per-file inventory first (owner + path + why it is there). Do **not** exclude `docs/design/` from `--strict` — that blinds `scrub.home` on the very records that carry operator paths | the inventory showing a record cannot move (a path must stay stable) |
| **R16** | does the dream engine run | **No — keep it off, with a larger bar than the plan's**: require a demonstrable reader AND a measured lift in recall/use. The store is **2,374 items, 1,795 (76 %) never recalled, 43 (1.8 %) retired** (the two-drives design's live measurement, `D-ANALYSIS` lines 139–141) | a reader landing AND a measured lift — a dream that only writes unread rows is the unattended write the module exists to avoid |

## What the round corrected in the plan itself

1. **The plan's R1 premise is wrong for isolation.py.** `tests/test_isolation.py` runs the real
   broker and runner over real sockets, including a test named
   `test_a_harness_runs_through_the_runner_and_hands_its_result_in_through_the_broker`. What
   remains is the **adapter** half: five of nine adapter trees have zero test references
   (`claude-code`, `hermes`, `jcode`, `systemd`, `zeroclaw`). R1 should be re-scoped to that, and
   its cost estimate falls.
2. **Two stale numbers in my own evidence, both fixed in the round:** the law count (ten, not
   eleven) and the import-pack finding count (0 at HEAD, not 16 — the peer's W5.3 closure landed at
   15:11, after my measurement).
3. **One stale doc, fixed:** `docs/ARCHITECTURE.md` said the rubric was "twelve packs"; it is 24,
   and the row now points at `lint.PACKS` as the count so it cannot drift again.

## What is still unknowable from this repo

- **Queue depth at the five chokepoints**, per-unit outcome counts, and loop redundancy — the
  `[UNCONFIRMED]` rows. R2 and any future ranking stay guesswork until R4-class instrumentation
  lands.
- **Whether any of this is enough** — the plan's own R1/R4 pairing says it: the cross-seam tests and
  the denominators are what turn every later ruling from preference into evidence.

# SECTION C-LAW

# FILE: docs/decisions/AD-006-four-ratified-axes-and-a-three-process-core-thesis-replace-t.md (lines 32,50)

## Decision

**Four axes replace the five.**

| axis | `lifeos_key` | origin |
|---|---|---|
| **Physical** | `axis-physical` | new — the body as substrate; the capture surface already covers it |
| **Immaterial / subjective** | `axis-immaterial-subjective` | merges `axis-psychological` + `axis-spiritual`; **subcategorized into lines later, not now** |
| **Material / systemic** | `axis-material-systemic` | merges `axis-resourcefulness` + `axis-systemic`; assets, liabilities, projects, operational domains, institutions |
| **Relational / social** | `axis-social` | survives, renamed |

**The telos now states the three processes**, in the operator's order, and the blueprint
seed declares the ratified model so a fresh init carries it. `AX-001`, `AX-002`, `AX-004`
and `AX-005` are superseded; `AX-003` is renamed. None of the five was ever ratified (all
`proposed`), so nothing in force is withdrawn.

**The lines are deferred.** They will be built from first principles against the four
ratified axes, not inherited from the corpus's 48 — the operator's explicit instruction.


# SECTION D-EVIDENCE

# FILE: tools/invariants/four-axes-current.py (lines 1,77)

#!/usr/bin/env python3
"""AD-006's falsifier: the axis model is four axes, and the old five stay retired.

AD-006 replaced the five-axis model with four. That is a claim about the genome, so it
can be checked rather than asserted -- which is the whole point of binding an AD to
something that runs (holon lint `ad.bound`).

Two ways it breaks, both measured on the corpus rather than assumed:

- a SUPERSEDED axis is `current` again -- the five-axis model creeping back one file at a
  time, which is how a ratified replacement actually gets undone in practice;
- a RATIFIED axis is missing or not `current` -- four axes is the decision, so three is a
         regression and five is the old model.

Read-only, no arguments, exits non-zero on the first violation class it finds so a caller
can gate on it. The axis ids are read from the corpus's own `id:`/`state:` fields, never
hard-coded, so adding a ninth axis file is reported rather than silently ignored.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

# AD-006's four ratified axes, by title. The ids are not pinned because a renumbering is
# legal and a title is what the decision actually names.
RATIFIED = {"physical", "immaterial / subjective", "material / systemic", "social"}
# The five the decision retired, by title.
RETIRED = {"psychological", "spiritual", "resourcefulness", "systemic"}


def axes(root: Path) -> list[tuple[str, str, str]]:
    out = []
    for f in sorted((root / "goal-pipeline" / "axes").glob("AX-*.md")):
        head = f.read_text(errors="replace")[:2000]
        def field(name: str) -> str:
            m = re.search(rf'(?im)^{name}\s*:\s*"?([^"\n]+)"?', head)
            return m.group(1).strip() if m else ""
        out.append((field("id") or f.stem[:5], field("state"), field("title")))
    return out


def main() -> int:
    # The axes live in the REPO (goal-pipeline/axes), not in $HOLON_HOME, so this walks up
    # from the script rather than assuming a layout -- the sibling invariants can hard-code
    # the instance root because their subject is instance state, and this one's is not.
    root = next((p for p in Path(__file__).resolve().parents
                 if (p / "goal-pipeline" / "axes").is_dir()), None)
    if root is None:
        print("four-axes-current: no goal-pipeline/axes above the script", file=sys.stderr)
        return 1
    rows = axes(root)
    if not rows:
        print("four-axes-current: no axes found -- the corpus moved", file=sys.stderr)
        return 1
    bad = 0
    current = {t.lower() for _, s, t in rows if s == "current"}
    for aid, state, title in rows:
        low = title.lower()
        if low in RETIRED and state == "current":
            print(f"{aid} '{title}' is current: AD-006 retired it", file=sys.stderr)
            bad += 1
        elif low in RATIFIED and state != "current":
            print(f"{aid} '{title}' is {state or 'unmarked'}: AD-006 ratified it", file=sys.stderr)
            bad += 1
    missing = RATIFIED - current
    for t in sorted(missing):
        print(f"no axis titled '{t}' is current: AD-006 ratified four", file=sys.stderr)
        bad += 1
    if bad:
        return 1
    print(f"four axes current, {len(rows)} total; AD-006 holds")
    return 0


if __name__ == "__main__":
    sys.exit(main())

# FILE: holon/migrations/memory/0011_dream_lease.sql (lines 1,46)

-- 0011: dream lease -- a pass that died must not wedge the mechanism or the watermark.
--
-- Measured 2026-11-21, before this migration: `Dream.run` inserted `status='running'` and had no
-- lease, no `target_scope`, and no guard against a second concurrent run. Three things followed,
-- and the first two were verified by driving the real code rather than by reading it:
--
--   * a `running` row whose process died stayed `running` forever. Nothing reclaims it.
--   * `Dream.watermark()` reads `ORDER BY started_at DESC LIMIT 1` over rows with a non-NULL
--     `watermark_to` -- so the watermark advances to a pass that NEVER FINISHED, and every run
--     after it is silently skipped. That is quiet, permanent data loss in the one mechanism
--     meant to consolidate what nobody re-reads.
--   * two `holon dream run` calls both proceeded.
--
-- This adds the three pieces the design record named (G6) and the code did not carry:
--
--   * `lease_expires_at` -- a pass claims a lease and a stale one is reclaimable, so a crash
--     costs one interval rather than the mechanism.
--   * `target_scope`    -- what the pass was over, so two scopes may run at once and one may not
--     run twice.
--   * `uniq_active_dream` -- a PARTIAL unique index over active statuses only. A plain unique
--     index would forbid the second dream ever, which is the opposite of what is wanted:
--     sequential passes are the normal case.
--
-- Law 6: a new file, never an edit to an applied one.

ALTER TABLE dream_runs ADD COLUMN lease_expires_at TEXT;
ALTER TABLE dream_runs ADD COLUMN target_scope TEXT;

-- PARTIAL: only a pass INSIDE `run()` holds the scope. `proposed` is deliberately NOT here:
-- a pass that has finished analysing and written its proposals is waiting on a human, and
-- holding the scope until that approval lands would make the mechanism hostage to approval
-- latency -- the dream could never run again on its own. A failed pass is out for the same
-- reason a finished one is: it has released its work.
CREATE UNIQUE INDEX uniq_active_dream
    ON dream_runs(target_scope) WHERE status = 'running';

-- Rows that predate the lease: a `running` one is stale by construction (this migration is the
-- first thing that could have set a lease), so retire it rather than leaving a phantom holder of
-- the scope forever. Its watermark is already recorded; marking it failed loses nothing, and the
-- rationale says it was retired rather than run, so a reader cannot mistake it for a real pass.
UPDATE dream_runs
   SET status = 'failed',
       finished_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now'),
       rationale = COALESCE(rationale, '') ||
                   ' [retired by 0011: predates the lease, so it could not be reclaimed]'
 WHERE status = 'running' AND lease_expires_at IS NULL;
