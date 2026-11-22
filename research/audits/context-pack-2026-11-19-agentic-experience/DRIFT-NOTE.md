# DRIFT NOTE — the pack's tree counts were stale when it was sent

Discovered 2026-11-19 15:50, while the round was in flight. `AGENTS.md` gained nine
`holon/execution/` modules after the pack was built.

| figure | pack said (E3/E4) | re-derived 15:50 | source |
|---|---|---|---|
| `holon/execution/*.py` | 11 | **21** | `ls holon/execution/*.py \| grep -v __init__ \| wc -l` |
| `holon/capabilities/*.py` | 5 | **8** | same |
| `holon/integrity/*.py` | 4 | **14** | same |
| `holon/core/*.py` | (not stated) | 5 | same |

The 21 execution modules: automations, autonomy, briefs, bylaws, config, cron, drivers,
failure, grading, isolation, manifest, org, policy, portability, schedules, security,
service, staleness, variation, ventures, work.

## What this invalidates

- **B-ASK §3 and the prompt's question 3** ask whether "the eleven modules of
  `holon/execution/` are one module split eleven ways or eleven that should be four". The
  premise is wrong: there are twenty-one.
- **A-STATE's scale paragraph** understates the surface by roughly half.
- **E-ANALYSIS's "eleven modules" framing** understates the fragmentation the round was
  opened to judge.

## What it does not invalidate

- The five seams and the five-laws analysis do not depend on the count.
- L1–L7 are instruments; they still apply, over a larger surface.
- The reviewer's structural findings about seams, generated artefacts and single-writer
  enforcement remain checkable against the tree.

## What to do with the reply

Verify it as normal, but treat any finding that depends on the *size* of the tree as
resting on a stale premise, and re-derive before adopting. If the reply's central claim
is about fragmentation, re-run the round with corrected counts — that is a delta round,
and this one becomes the baseline.

## Why the pack was not rebuilt and re-sent mid-flight

The round had been in flight ~23 minutes; a rebuild would have cost another full settle.
Recording the drift and re-deriving at verification is the cheaper honest path, and the
skill's own drift gate (`pack_drift_gate.py`) exists for exactly this: a pack is a record
of what the reviewer saw, not a living document.
