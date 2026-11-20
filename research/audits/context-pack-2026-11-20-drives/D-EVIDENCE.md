# D-EVIDENCE — every figure, with its class, population, basis and owner

Classes: `[LIVE]` measured on the tree at `3a7f700` this round. `[CERT]` fixed by a committed
artefact. `[PRIOR]` measured earlier and not re-derived here. `[UNCONFIRMED]` no measurement exists.

## D1 — the drives' code

| measure | value | class | population | basis | owner |
|---|---|---|---|---|---|
| `holon/execution/variation.py` | 880 lines, 35 functions | `[LIVE]` | the file | `wc -l`, `grep -c '^def '` | this round |
| `holon/integrity/balance.py` | 580 lines | `[LIVE]` | the file | `wc -l` | this round |
| `holon/execution/manifest.py` | 271 lines | `[LIVE]` | the file | `wc -l` | this round |
| `fitness` references | 64 | `[LIVE]` | `holon/**/*.py` | `grep -rn` | this round |
| `record_manifest` references | 12 | `[LIVE]` | same | same | this round |
| `novelty_slots` references | 11 | `[LIVE]` | same | same | this round |
| `other_allowance` references | 5 | `[LIVE]` | same | same | this round |
| `integrity_debt` references | 4 | `[LIVE]` | same | same | this round |
| `exploration_debt` references | 4 | `[LIVE]` | same | same | this round |
| `min_samples` references | 14 | `[LIVE]` | same | same | this round |

Exclusion named beside the numbers: `holon/vendor/` (8,645 lines, pinned upstream) is not counted,
nor is generated residue.

## D2 — the vocabularies

| measure | value | class | owner |
|---|---|---|---|
| `vocab.STAGES` | 8 members: research, shape, plan, approve, execute, verify, retro, repair | `[LIVE]` | `holon/core/vocab.py` |
| a `variation` member | **absent** | `[LIVE]` | same |
| `balance.py` callers | one: `holon/cli.py:725-726`, which prints | `[LIVE]` | this round |
| functions in `balance.py` that gate | **zero** — `reading()` and `brief()` only | `[LIVE]` | `balance.py:509,539` |

## D3 — the cadences

| key | default | armed | class | owner |
|---|---|---|---|---|
| `evolution_intake_every_min` | 0 | no | `[CERT]` | `service.py:333` |
| `evolution_retry_days` | 0 | no | `[CERT]` | `service.py` |
| `doctor_every_min` | 30 | yes | `[CERT]` | `service.py` |
| `lint_every_min` | 30 | yes | `[CERT]` | `service.py` |
| `backup_every_h` | 24 | yes | `[CERT]` | `service.py` |
| `dept_retro_days` | 7 | yes | `[CERT]` | `service.py` |
| `review_every_days` | 7 | yes | `[CERT]` | `service.py` |
| live periodic loops | **5** | | `[CERT]` | `research/audits/context-pack-2026-11-19-round1/MEASURED-LOOPS.md` |

## D4 — the missing edge

| measure | value | class | owner |
|---|---|---|---|
| a mechanism turning an integrity finding into a permanent artifact | **none found** | `[LIVE]` | `grep -rn "permanent artifact\|internaliz\|learns from" holon/` → 0 |
| the nearest existing thing | `docs/REGRESSION.md`, checked by `ref.guard`: every row names a guard test that must exist | `[CERT]` | `holon/integrity/lint.py` |
| what it is | a **record**, not a producer — a human writes the row and the test | `[LIVE]` | this round |
| `manifest.declare` callers | `variation.py:630` | `[LIVE]` | this round |

## D5 — what has never been measured

- queue depth at the five chokepoints — the A-side instance home's `work.db` is 8 KB with **zero
  tables**, so there is no A-side runtime to read `[UNCONFIRMED]`
- the two drives' relative throughput `[UNCONFIRMED]`
- whether a joined Agape→Eros edge would fire more than once per finding `[UNCONFIRMED]`
- whether any of the five loops' readings has ever been consumed by a decider `[UNCONFIRMED]`

A figure borrowed from the venture runtime to fill any of these would violate `AGENTS.md` law 10,
and none is borrowed here.
