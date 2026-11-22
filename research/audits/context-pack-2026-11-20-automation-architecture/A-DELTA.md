# A-DELTA — what changed, and what this round is for

This round exists because the subject changed shape twice in the last two days and no pack has
carried either change.

## The subject

The **automation-specific architecture** of the Holon kernel: everything that makes the
organization operationalize itself without a person in the loop — the heartbeat that fires the
clocks, the two scheduling tiers, the isolation boundary an agent body runs behind, the telemetry
a run leaves (log, event, class, cost, dispatch ledger), the post-execution audit (verification,
rubric judge, lane breach), the post-pipeline audit (department retro, playbook refinement,
evolution intake), the self-healing loops (doctor, incidents, backups, lease sweep) and the
self-evolution branch (Differentia, Assay, promotion gates). `holon/` at commit `783a5b4`, working
tree with 51 dirty or untracked paths.

**What this round is NOT about:** the job-outreach / résumé department, the trading system, or any
venture runtime. Those are other subjects and other rounds.

## Two changes since the last round on this subject

**1. `holon/execution/variation.py` no longer exists.** At `783a5b4` the self-evolution branch is
one 918-line module. In the working tree it is an **untracked package** of seven files /
1,036 lines (`__init__.py`, `assay.py`, `common.py`, `differentia.py`, `gates.py`, `intake.py`,
`readers.py`), last written 20:04 IST on 2026-11-20 — i.e. **mid-round, by a concurrent session**.
The refactor is live: `python3 -c "from holon.execution import variation"` resolves to the package,
and `holon doctor` reports `code.dirty` as an **error** because the heartbeat timer imports the
working tree. Nothing about this is in any pack yet.

**2. The estate grew a second tier.** `holon/execution/automations.py` (399 lines) registers
foreign schedulers — systemd user timers and crontab entries — beside the kernel's own 87-schedule
registry, and `_tick_locked` now calls `automations.reconcile_if_due(self)` on every heartbeat
(`service.py:3315-3319`), best-effort inside `try/except Exception: pass`.

## The three figures that moved, each with its owner

| figure | earlier round recorded | re-measured this round | owner |
|---|---|---|---|
| `holon/execution/` authored Python | 21 files / 14,366 lines [PRISTINE, b6fa3f2] | **28 files / 14,596 lines** (adds the untracked `variation/` package) | `research/audits/context-pack-2026-11-20-automation-architecture/census_automation.py` |
| `holon lint --strict` on a pristine archive at `783a5b4` | 1 error / **132 warnings** | **5 errors / 106 warnings**, deterministic across two runs | same script, run over `git archive HEAD` |
| actor-class commands | 180 | **183** | `holon/cli.py` |

The lint figure is the one to hold: the earlier round recorded 132 where a deterministic re-run of
the same commit returns 106. One of the two is a measurement artefact, and the pack cannot tell
which — so **every lint count below is this round's own, and none is compared to an earlier one**.