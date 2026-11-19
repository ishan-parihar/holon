# DELTA — what landed since this architecture was specified, and what it cost

The two-drives architecture (`docs/design/2026-11-18-the-two-drives-in-tandem.md`) was specified and
then implemented in full. This section carries what the implementation and a subsequent audit found,
verbatim from the commits and the ledger. Owners are the commit that closed each row.

## The specification's seven items, all landed

| # | item | commit |
|---|---|---|
| 1 | G0 `retro`/`repair` stage split, with its effector | `ae5db9c` |
| 2 | the balance reading — four measures, none of them a gate | `f948ea7` |
| 3 | the Record Manifest, disjoint verbs, transactional birth | `fcdc158`, `3c3a8b2` |
| 4 | the Agape→Eros edge: a recurring finding becomes repair work | `42fa1c4` |
| 5 | Branch E intake + Assay + Differentia, three retention gates | `3f768bc` |
| 6 | the promotion ladder, with a reversal that actually restores | `fd78639` |
| 7 | memory expiry for items | `7cb1f30` |

Carried-over gaps closed alongside: `04009a7` (G2 + the root cause of two production outages),
`6a84694` (G5), `0629c5d` (G7), `4c46a36` (G1 + G8), `1e6da92` (the memory-wire U5 re-measure).

## Then a red-team and an audit found ten defects in the result

Ordered as the audit ranked them. Nine are closed; one is open by decision.

| # | finding | state | closed by |
|---|---|---|---|
| 1 | the exploration rate counted every variation twice | closed | `3c5318e` |
| 2 | a crash mid-promotion left a graft no undo could reverse | closed | `7deb5c6` |
| 3 | two shortfalls slug to one playbook; one revert deleted the other's | closed | `7deb5c6` |
| 4 | an expiry was reversible only from a Python prompt | closed | `3a17690` |
| 5 | a query in the recurring-finding loop could never change the answer | closed | `a58b7cb` |
| 6 | `manifest.census()` had no caller; `census.brief()` duplicated it | closed | `9244391` |
| 7 | `triggers()` said "eleven calls"; fifteen are registered | closed | `b749ff7` |
| 8 | Branch E is armed but has never run in production | **open** | — |
| 9 | a graft reset a playbook's version to 1 | closed | `9dea90e` |
| 10 | the instance census costs 1.33 s against the repo's 0.18 s | closed by guard | `6dcf1ce` |

## Three defects found while fixing those, not named by the audit

- `Memory.restore` reported success for acts it did not perform: its `WHERE superseded_by='expired'`
  made restoring a *retired* item a silent no-op while the new CLI printed "restored". `3a17690`.
- `LedgerCase.assayed` defaulted to a complete but *flat* assay (2 passes before, 2 after), so the
  fixture named `assayed` meant "measured and not improved". Every test reaching the promotion gate
  had to pass explicit arguments to get past it. `7deb5c6`.
- Two of the new tests were vacuous on first writing and mutation testing caught both: the census
  assertion checked that the word "census:" appeared, which a mutant printing `census: 0 classes`
  satisfied; the graft-crash assertion was a tautology. Both rewritten. `9244391`, `7deb5c6`.

## Two production outages this programme caused, both from the same root

A subagent ran `unittest discover`, and `tests/test_rule_coupling.py` built a *writable* kernel over
the live instance; `migrate` runs on open, so production moved to a schema `main` did not have and
the heartbeat refused to open its own database — 07:59–08:12 and 08:39–08:52 on 2026-11-18. The root
cause is now guarded by `tests/test_no_write_probe.py`, which fails on the *shape* (a writable kernel
over an absolute path) rather than on a list of known offenders. `04009a7`.

## Verification state at the time of packing

- `lint --strict` exits 0; 215 warnings, all inside the two documented overlay carve-outs
  (`scrub.*`, `record.*` on an overlay, and `genome.W006`/`W014` operator content).
- The consolidated suite over every module this programme touched: 170 tests, OK.
- The full 1,866-test suite did **not** complete: it hit a 3,600 s timeout twice, on a machine at
  load average 35 with concurrent `scripts/genome lint --code E311 --all` processes each burning
  84% CPU. The same suite ran in 1,825 s earlier the same day when the box was quiet.
