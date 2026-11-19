# EVIDENCE — what has been measured, by whom, and what each number bounds

Every figure names its owner command. Evidence classes: `[LIVE]` = measured now; `[PRIOR]` =
recorded at a dated commit, unchanged since; `[UNCONFIRMED]` = not yet re-derivable this round.

## The structural census [LIVE 2026-11-19]
Produced by `measure_architecture.py` (committed beside this file), population = files tracked by
git under `holon/`, `tests/`, `adapters/`, `docs/`, `schemas/`, `scripts/`. Excluded:
`__pycache__`, `*.pyc`, `docs/RECORDS.md` and `docs/COMMANDS.md` (generated), the instance
home at all.

| top-level | files | lines |
|---|---|---|
| `holon/` (the kernel) | 138 | 42,253 |
| `tests/` | 91 | 35,832 |
| `docs/` | 174 | 38,555 |
| `adapters/` | 74 | 14,312 |
| `scripts/` | 7 | 9,457 |
| `schemas/` | 8 | 2,590 |

Kernel modules ≥400 lines (authored, not `__init__.py`):

| lines | module |
|---|---|
| 8,645 | `holon/vendor/genome.py` — **a vendored copy of the project-genome CLI** |
| 5,708 | `holon/execution/service.py` — the kernel: rules engine, claims, triggers |
| 4,205 | `holon/cli.py` — the command registry |
| 2,076 | `holon/integrity/lint.py` |
| 1,799 | `holon/execution/work.py` — the work graph (one writer of `work.db`) |
| 1,754 | `holon/integrity/doctor.py` |
| 1,426 | `holon/execution/isolation.py` — the trust boundary |
| 880 | `holon/execution/variation.py` — Branch E |
| 718 | `holon/capabilities/memory.py` — the only writer of memory.db |
| 581 | `holon/integrity/balance.py` — the four readings |

## The test specification [PRIOR 2026-11-18, full run]
`python3 -m unittest discover -s tests -t .` → **1,847 tests, 9 failures**, all attributed to
concurrent sessions (`test_token_economy`, `test_playbooks`, `test_isolation_redteam`,
`test_integrity.Lint` — none in this kernel's graph/contract/security paths). Modules touched by
this round's fixes: 33/33 `test_telegram_surface`, 50/50 `test_tg_render`.

The full suite is being re-measured now; this row says PRIOR until it lands.

## The integrity gates [LIVE 2026-11-19]
- `holon lint --strict` on a scratch home: **0 errors** (215 warnings as of 2026-11-18 post-
  promotion; re-check after the promotion: 217 warnings). A planted restatement of a
  kernel enumeration reports severity **error** (verified by executing the pack on a fixture).
- `holon doctor` on the live instance: the three dashboard checks pass silently when healthy.
  Stopping the unit raises `telegram.buttons` as an **error** — proving the silent-buttons
  failure class is now detected (the digest keeps arriving while no button is answered).

## The one-writer claim [PRIOR]
Enforced by `holon lint` (law 3): one capability opens `work.db` writeable; `Memory` writes
`memory.db`; `kb/` has its own writer; every status change goes through `Work._set` which appends
the hash-chained event. The re-open exception (`Work.replan`) is documented as load-bearing
(`work.py`, law 4 in AGENTS.md).

## What this evidence does NOT bound
- **The runtime's lived behaviour** — the numbers above are repository-state, not the behaviour
  of a 2-minute heartbeat under failure. An audit of `doctor`'s isolation probe would be needed
  for that.
- **The organisation's contents** — departments, employees, incidents, work items are instance
  state at `$HOLON_HOME`, deliberately never in this evidence.
- **The second stack (B)** entirely.
