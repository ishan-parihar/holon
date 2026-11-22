# EVIDENCE — what has been measured, by which script, and what each number bounds

Every figure below is produced by `measure.py`, committed beside this file. Re-run it from the
subject repo root; it reads `git ls-files` and the sources, so it cannot drift from the tree without
failing.

**Population.** The AUTHORED surface: files under `holon/`, `tests/`, `adapters/` and `docs/` that
git tracks. **Excluded:** `__pycache__`, `*.pyc`, `docs/RECORDS.md`, `docs/COMMANDS.md` (generated),
the instance home (`$HOLON_HOME` — databases, runs, backups), and session transcripts under `/tmp`.
A count that includes what the system produced by running measures residue, not design.

## The four mechanisms, sized [LIVE]

| module | lines | what it is |
|---|---|---|
| `holon/integrity/balance.py` | 581 | the reading: four measures, none of them a gate |
| `holon/execution/manifest.py` | 272 | the Record Manifest: the declaration side |
| `holon/execution/variation.py` | 880 | Branch E: the Differentia, the Assay, the three gates |
| `holon/integrity/census.py` | 217 | the census: the fact side, repo and instance |

## The system around them [LIVE]

| property | value | source |
|---|---|---|
| heartbeat loops registered in `triggers()` | 15 | derived from the registrations, not restated |
| lint packs | 22 | `PACKS` in `holon/integrity/lint.py` |
| migrations | 34, newest `0035_graft_bytes.sql` | `holon/migrations/work/` |
| kernel Python lines (61 files) | 39,687 | `git ls-files holon` |
| test Python lines (91 files) | 35,726 | `git ls-files tests` |
| adapter Python lines (11 files) | 4,218 | `git ls-files adapters` |

The fifteen loop names, verbatim: `incidents`, `failure incidents`, `recurring findings`, `rubric`,
`build regression`, `guards`, `invariants`, `probation reviews`, `department retros`,
`evolution intake`, `doctor`, `backup`, `expiry`, `playbook refinements`, `objective reviews`.

## The six reversibility properties, re-derived from source [LIVE]

Not asserted — computed by `measure.py` from the bytes of the modules. All six are true at the time
of packing.

| probe | true |
|---|---|
| the undo row is written before the files it describes | yes |
| a path held by a live graft raises rather than overwrites | yes |
| a graft's version follows the one it replaces | yes |
| the exploration rate has one part per source | yes |
| an expiry can be lifted from the command line | yes |
| `manifest.census()` has a caller | yes |

**What this bounds and what it does not.** These six are *structural* facts: they say the code has
the shape the audit asked for. They do NOT say the shapes compose correctly at runtime, and they do
not exercise a single one of them against live state. The only one of the ten findings proven by
execution rather than by structure is the graft crash window, and it was proven by fault injection
before the fix and by mutation after it.

## The audit's own scoreboard [LIVE]

- 10 findings, 9 closed, 1 open by decision (Branch E armed but never run in production).
- 3 further defects found while fixing those, none of them named by the audit.
- 2 of the new tests were vacuous on first writing; mutation testing caught both.

## What is explicitly UNMEASURED

- **Branch E has never run against live state.** `[cadence] evolution_intake_every_min` ships at 0.
  Every claim about the intake, the assay and the ladder rests on tests, not on a production run.
- **The arbiter is not built.** The design specifies one; what exists is the four readings it would
  consume. Nothing shifts between the two floors.
- **The two drives' coupling is not measured.** The design names the coupling as a thing that is "not
  built (2026-11-18 F1)".
- **The full test suite did not complete in this round.** 3,600 s timeout twice, under load average
  35 from concurrent peer lint processes. The targeted suites over every touched module passed.
