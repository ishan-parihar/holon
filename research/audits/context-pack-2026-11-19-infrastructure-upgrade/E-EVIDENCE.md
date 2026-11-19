# E-EVIDENCE — measured for this round, each with its class and owner

Classes: `[LIVE]` measured on the tree at `b6fa3f2`, this round. `[CERT]` fixed by a committed
artefact. `[PRIOR]` measured in an earlier round and not re-derived here. `[UNCONFIRMED]` no
measurement exists.

## E1 — the authored surface

| measure | value | class | population | basis | owner |
|---|---|---|---|---|---|
| modules in `holon/core/` | 5 | `[LIVE]` | authored `.py`, `__init__` excluded | `ls` | `holon/core/` |
| lines in `holon/core/` | 1,447 | `[LIVE]` | same | `cat` | `holon/core/` |
| modules in `holon/execution/` | 21 | `[LIVE]` | same | `ls` | `holon/execution/` |
| lines in `holon/execution/` | 14,366 | `[LIVE]` | same | `cat` | `holon/execution/` |
| modules in `holon/capabilities/` | 8 | `[LIVE]` | same | `ls` | `holon/capabilities/` |
| lines in `holon/capabilities/` | 3,193 | `[LIVE]` | same | `cat` | `holon/capabilities/` |
| modules in `holon/integrity/` | 14 | `[LIVE]` | same | `ls` | `holon/integrity/` |
| lines in `holon/integrity/` | 7,064 | `[LIVE]` | same | `cat` | `holon/integrity/` |
| lines in `holon/vendor/genome.py` | 8,645 | `[CERT]` | one pinned file | `wc -l`; sha256 in `holon/capabilities/kb.py` | `holon/vendor/` |
| test files | 103 | `[LIVE]` | `tests/*.py` | `ls` | `tests/` |
| test lines | 37,912 | `[LIVE]` | same | `cat` | `tests/` |

Exclusion named beside the number: generated residue (`__pycache__`, build output) is not counted, and
neither are the nine untracked operator-owned records under `docs/design/`.

## E2 — the laws

`10` numbered laws, class `[CERT]`, population "the numbered items in `AGENTS.md` §Laws", basis
`grep -cE '^[0-9]+\. \*\*' AGENTS.md`. The prior pack said both "five" and "eleven"; both were wrong.

How many have a *running* mechanism rather than a prose statement: **not measured**. `[UNCONFIRMED]`.

## E3 — the gate

| measure | value | class | owner |
|---|---|---|---|
| `holon lint --strict` on a pristine archive | 1 error, 132 warnings | `[LIVE]` | this round, `git archive HEAD` |
| the one error | `ad.bound` on `docs/decisions/AD-006` | `[LIVE]` | `holon/integrity/lint.py::pack_ad` |
| warnings by rule | `record.status` 77, `scrub.home` 10, `genome.*` 11, `record.topic` 7 | `[LIVE]` | pristine archive |

On the working tree the same command reports 199 warnings, the difference being the untracked
operator records named in `# SECTION A-DELTA` D6.

## E4 — the two drives

| measure | value | class | owner |
|---|---|---|---|
| `evolution_intake_every_min` default | `0` (disarmed) | `[CERT]` | `holon/execution/service.py:333` |
| the intake's behaviour when 0 | returns `[]` before collecting | `[LIVE]` | `holon/execution/service.py:5149` |
| `balance.py` readings | `reading()`, `brief()` — report only | `[LIVE]` | `holon/integrity/balance.py:509,539` |
| `balance.py` callers | one: `cli.py:725-726`, which prints | `[LIVE]` | `holon/cli.py` |
| functions in `variation.py` | 35 | `[LIVE]` | `holon/execution/variation.py` |

No measurement exists of the two drives' relative throughput, queue depth, or starvation. `[UNCONFIRMED]`.

## E5 — the seams

| seam | crossed by a test with the far side's real artifact? | class | owner |
|---|---|---|---|
| prepared run → the runtime | yes, end-to-end through a driver | `[LIVE]` | `tests/test_push_and_schedules.py::PushMode::test_dispatch_through_driver_end_to_end` |
| the kernel → the isolation runner | **no** | `[LIVE]` | no test names `isolation` in that file |
| the kernel → the broker | **no** | `[LIVE]` | same |
| a harness adapter → the kernel | partial: 16 conformance tests for one adapter | `[LIVE]` | `tests/test_deepseek_harness.py` |
| `capabilities/memory` → `memory.db` | yes, through the real store | `[PRIOR]` | W3 batches |
| the import-direction rule | yes, planted fixtures | `[CERT]` | `tests/test_import_direction.py` |

## E6 — the register

| measure | value | class | owner |
|---|---|---|---|
| register rows | 30 | `[LIVE]` | `TODO.md` |
| marked open before this round | 12 | `[LIVE]` | `TODO.md` |
| of those, closed by measurement | 8 | `[LIVE]` | `# SECTION A-DELTA` D4 |
| genuinely open and agent-executable after reconciliation | 4 | `[LIVE]` | `# SECTION B-STATE` §13 |
| Chair-gated | 12 | `[LIVE]` | `# SECTION B-STATE` §13 |

## E7 — what has never been measured

- queue depth for Chair approvals, and for incidents opened by `holon doctor` `[UNCONFIRMED]`
- whether all ten laws have a running mechanism, as opposed to a prose statement `[UNCONFIRMED]`
- the two drives' relative throughput `[UNCONFIRMED]`
- per-unit invocation and outcome counts for 31 of the 32 units `[UNCONFIRMED]`