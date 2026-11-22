# D-EVIDENCE — every figure, with its owner, population and basis

Every number below is **re-derivable**: run the script named in its owner path, from the repository
root, and it prints the figure. Evidence classes: `[LIVE]` = run on this checkout's bytes this
session; `[CERT]` = the artefact is the value (a default in code); `[NOT-IN-EVIDENCE]` = the pack
cannot say.

## D1. The authored surface, by layer

| layer | files | lines | class | owner |
|---|---|---|---|---|
| `holon/core/` | 6 | 1,475 | [LIVE] | `census_automation.py` → `authored_python` |
| `holon/execution/` | 28 | 14,596 | [LIVE] | same — **includes** the untracked `variation/` package |
| `holon/capabilities/` | 9 | 3,367 | [LIVE] | same |
| `holon/integrity/` | 15 | 7,197 | [LIVE] | same |

Population: `*.py` under each layer, excluding `__pycache__`. Basis: `wc -l` over the collected
files. Excluded from every count and named: `__pycache__`, `holon/vendor/`, `tests/`, `adapters/`,
`docs/`, and all generated output.

## D2. The automation surface, counted

| figure | value | class | owner |
|---|---|---|---|
| commands in the registry | **183** | [LIVE] | `census_automation.py` → `cli.commands` |
| of those, automation-shaped verbs | 26 | [LIVE] | `census_automation.py` → `cli.automation_verbs` |
| doctor check ids | **88 distinct ids**, emitted at **90** (severity, id) sites — 52 `error` + 38 `warning`. Two ids are emitted at both severities (`schedule.nowake` has two `add("error", …)` sites), so the two columns do not sum to the id count | [LIVE] | `census_automation.py` → `doctor` |
| doctor `run()` length | **1,070 lines** (the longest function in the file; file = 1,899) | [LIVE] | ast walk, this session |
| failure signatures | 5: `route_timeout`, `permission`, `missing_dependency`, `invalid_configuration`, `tools_refused` | [LIVE] | `census_automation.py` → `failure.signatures` |
| test files | **103** | [LIVE] | `census_automation.py` → `tests.files` |
| variation package | 7 files / 1,036 lines, **untracked** | [LIVE] | `census_automation.py` → `evolution` |
| variation public functions | 24 (`promote`, `revert_graft`, `retain`, `assay`, `collect`, `reading`, …) | [LIVE] | same |

## D3. The heartbeat, measured from its own source

`_tick_locked` (`holon/execution/service.py:3307-3405`, 99 lines) performs, in order:

| step | code | class |
|---|---|---|
| salvage runs whose lease expired but whose result is on disk | `self._salvage()` | [LIVE] |
| reconcile the adopted estate, best-effort | `automations.reconcile_if_due(self)` inside `try/except Exception: pass` | [LIVE] |
| sweep expired leases | `self.work.sweep_leases()` | [LIVE] |
| sweep orphaned stages | `self.work.sweep_orphans()` | [LIVE] |
| triggers (15 loops, each contained) | `self.triggers(swept)` | [LIVE] |
| notify and deliver to the Chair | `self.notify()`, `self._deliver()` | [LIVE] |
| fire due schedules | `for s in self.schedules.take_due()` | [LIVE] |
| held post-executes | `self.held_checks()` | [LIVE] |
| **ready-stage SQL sweep, `lane='script'` only** | `SELECT id FROM tasks WHERE status='ready' AND stage='execute' AND lane='script'` | [LIVE] |
| write `.clock/last_tick` | best-effort, `try/except OSError` | [LIVE] |

**`ready_sweeps_by_lane` = `['script']`.** There is exactly one `status='ready'` sweep in the
heartbeat, and it does not include the agent lane. `dispatch` is called at exactly two sites
(`service.py:3346`, `3373`), both inside the schedule loop.

## D4. The lint and the doctor, on this tree

| run | errors | warnings | class | owner |
|---|---|---|---|---|
| `holon lint --strict` over `git archive HEAD` at `783a5b4` | **5** | **106** | [LIVE] | this session, run twice, identical both times |
| the same, on the working tree | 6 | 226 | [LIVE] | this session |

Top rules on the pristine archive, by count: `record.status` 77, `scrub.home` 11, `record.topic` 7,
`genome.W006` 6, `genome.W014` 5, `genome.E510` 4, `ad.bound` 1. Every error is in the records or the
genome registry; **none is in `holon/` code**. [LIVE]

`holon doctor` on a fresh `$HOLON_HOME` over this tree: `isolation.off` (error),
`telegram.buttons` (error, "messages still reach the Chair but NOTHING answers their taps"),
`guards.empty` (warning, "the heartbeat runs no Chair-authored check"), `backup.same_device`
(warning), `security.auth` (error, open mode). [LIVE]

`holon tick` on that fresh instance prints, verbatim:
`swept 0 expired leases; 9 triggers; fired 0 schedules` [LIVE] — and the summary carries no
statement that any ready stage advanced.

## D5. The self-evolution gates, from their source

- `promote()` requires a non-blank `revert` or raises `Irreversible`: "a change inserted into a
  skill, a playbook, a bylaw or a law with no recorded reversal is refused". [CERT]
- Any rung above `SKILL_RUNG` requires `successes(k, shortfall) >= promotion_successes`, counted as
  **distinct experiment works** with a complete, improving assay. [CERT]
- `_evolution_intake` reads `evolution_intake_every_min`; **the shipped default is 0**, so the
  intake returns `[]` on every tick. `evolution_retry_days` is likewise 0. [CERT, `service.py:333`,
  `5192`]
- `triggers()` runs **15 loops, each contained**; a raise is recorded in the tick's report and
  opens an incident, and every loop after it still runs. [LIVE, `service.py:4466-4503`]

## D6. What the pack cannot say

`[NOT-IN-EVIDENCE]`, and the pack does not guess:

- queue depth behind the heartbeat, the broker, or the SQLite writer — no measurement exists;
- how many adopted units exist on this host (the scratch instance has none);
- how often an incident has opened for a loop failure;
- the runtime of the test suite;
- whether any agent-lane ready stage exists on the live instance (the pack carries no live graph);
- what the concurrent session's `variation/` refactor changes functionally.