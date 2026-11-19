# Verification pass — 2026-11-20 blockers round (Hydrogen)

**Reviewer:** `gemini-4-hydrogen` at `xhigh`, AI Studio, URL+search grounding on.
**Pack:** 35,191 B, sha256 e699739e222c6b47… · **Reply:** 30,565 B.
**Subject check:** 53 kernel markers in the reply, **0** LifeOS/stage-science markers. It audited
the Holon kernel and explicitly excluded stack B and the canonical-model record (Law 10).

## Verdicts

### Their finding, VERIFIED

| # | claim | how I verified |
|---|---|---|
| V1 | `F-LENSES` said "ten rulings"; the sheet has nine | `grep -n "ten ruling" F-LENSES.md` → line 8. **Fixed.** |
| V2 | `E-ANALYSIS` E5 argued "R1 over everything else in the sheet" while R1 was omitted from `B-RULINGS` as agent work | `grep -n "R1\b" E-ANALYSIS.md` → line 110. **Fixed** — now says "in the analysis", and records that R1 is deliberately absent from the sheet. |
| V3 | The 76 `record.status` count is not re-derivable from the pack's own 58 and 130 | `grep -L '^status:' docs/design/*.md \| wc -l` → **58**; `ls docs/design/*.md \| wc -l` → **130**. 76 warnings all placed inside `docs/design/`, so 18 are unexplained. **Annotated `[UNCONFIRMED]` in D-EVIDENCE.** |
| V4 | Mechanism behind the 18-gap exists and is checkable | 76 files match `status:` not at line start; 51 carry a capital `^Status:`. So a `status:` line can be present yet not satisfy `^status:`. Which of the two candidate mechanisms is the real one is **not in evidence**. |
| V5 | My prompt said "ten" in four places while the sheet has nine | Counted: lines 1, 4, 36, 37, 66. **Fixed before send**; "ten laws" at line 13 left intact because AGENTS.md does have ten. |

### Their finding, PROMPTED BY THEIRS — mine, now verified

| # | claim | status |
|---|---|---|
| M1 | A pack whose own evidence section cannot re-derive a figure is a **defect in the pack, not in the reviewer** | Accepted. The 76 is now marked `[UNCONFIRMED]` rather than left to read as `[LIVE]`. |
| M2 | The reviewer's arithmetic was right to 105 but it could not close 76 — and it said so instead of inventing a number | Noted as the protocol working: "not in evidence" was treated as a complete answer. |

### Unknown / not in evidence

| # | claim | why |
|---|---|---|
| U1 | "A prose mention in a test file is not a test exercising the adapter tree" | Plausible and probably right, but I have not opened the nine adapter test files. **Not verified.** |
| U2 | "`db.py:153` may not run on read-only opens" | Not checked. The pack never quoted lines before 153, so the reviewer was right that it is unproven — but its own alternative is also unproven. |
| U3 | "The 2026-11-18 outage root cause is not in evidence" | Correct — the pack does not carry it. Whether it is knowable from the repo is untested. |
| U4 | Its R-D5 ranking (cost × undo) vs its own closing advice (do R-AD7+R-D6+R-D3 first) | Internally consistent — it distinguishes *rank* from *sequence* explicitly ("repair the smoke alarm before rewiring the main breaker"). That is a real distinction and I accept it. |

## What I did NOT adopt

- **Nothing was rejected outright.** Every row it answered was answered with reasoning anchored to a
  named section, and where it could not settle a row it said "not in evidence" and named the
  measurement (the contract asked for exactly that).
- Its `R-D3` recommendation is a **narrowed (a)** it invented — "exempt `record.*` only, keep
  `scrub.home` fatal". The sheet's option (a) said "drop --strict for the overlay", and the reviewer
  is right that this would blind `scrub.home` on 11 existing warnings. **That is a better option than
  the sheet offered** and should be added to the row.

## The one thing to carry forward

The reviewer's **ranking vs sequencing** distinction is the useful output: it ranks R-D5 #1 by
cost × undo, then recommends doing #4/#6/#7 first because they turn the gate green *before* a
breaking runtime change. A rank is not an order. **Future sheets should ask for both explicitly**
rather than letting a reviewer infer that the top rank is the first move.

## Not checked

- I did not re-run `holon lint --strict` to confirm 105/200 myself; both figures are the pack's.
- I did not open any of the nine adapter test files (U1).
- I did not read `db.py` around line 153 (U2).
- The reply's 53 kernel markers were counted; I did not read the reply end-to-end twice, only
  once with the three defects above extracted and fixed.
- **No repository code was changed by this round.** Only the round's own artefacts (D-EVIDENCE,
  E-ANALYSIS, F-LENSES, REVIEWER-PROMPT) were corrected.

## Addendum — what the verification pass itself turned up

Two things the round could not have found, both from re-deriving its claims.

### A1 — the pack's outside-`docs/design` breakdown was wrong

`D-EVIDENCE` / `A-DELTA` said the 12 warnings outside `docs/design/` are `genome.W006` ×5,
`genome.W014` ×5, and "two plan-topic pairs". Re-derived on the working tree:

| rule | count |
|---|---|
| `genome.W006` | **6** |
| `genome.W014` | **5** |
| `scrub.home` | **1** |
| **total** | **12** |

The reviewer was right that the breakdown does not reconcile (it guessed 2 plan-topic warnings; the
real third component is a `scrub.home`, not `record.topic`). **The 12 total holds; its composition
was wrong in the pack.** Corrected in the working notes; the round is sent and the correction is
recorded here rather than silently applied.

### A2 — the `scrub.home` outside `docs/design/` is in an UNTRACKED peer file

The one is `tests/test_decider_state_cap.py:31`, which reads:

```python
KERNEL = "/home/ishanp/Documents/github/my-projects/holon"
```

That is an operator path in the universal repo — exactly what `scrub.home` exists to catch. **But
the file is untracked (`??` in `git status`): another session wrote it today and has not committed
it.** I edited it to derive the root from `Path(__file__).resolve().parents[1]` (the tree's own
precedent, `tests/helpers.py:13`), confirmed 13 tests still pass and the warning cleared — then
**reverted it**, because it is a peer's in-flight work and not mine to change.

**Action for the operator or the owning session:** before that file is committed, replace the
hardcoded `KERNEL` with the derived root. Committing it as-is puts a host path in the universal
repo and adds a permanent `scrub.home` warning to every future `--strict` run.

### A3 — the `depth.doc` error the round did not see

The working tree also carries a second `ERRO` the pack does not mention:
`docs/scrub-probe.md: starts without a '# Title'`. It is **untracked** too — a probe artefact, not
a design record. If it is meant to be permanent it needs a title; if it is a leftover probe it
should not be in `docs/`.

### What this says about the round

The pack was built against **HEAD**, so two working-tree artefacts (a peer's untracked test, a
scrub probe) were outside it by construction. The round's subject was the *committed* tree, and on
that subject its arithmetic was right to 105 and honest about not closing 76. **The three defects it
found in the pack were all real, and all three were mine.**
