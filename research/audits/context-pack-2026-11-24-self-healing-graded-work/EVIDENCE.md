# EVIDENCE — measured on the live instance, 2026-11-24 ~03:00 IST

Every figure below is re-derivable: `sh measure.sh` in this round directory prints all of them.
Population is the live instance `HOLON_HOME=<instance root>`; basis is direct SQL against
`execution/runtime/work.db` unless marked `[LIVE]` (a running `holon doctor`).

## The four findings

| figure | value | source |
|---|---|---|
| approvals at grades nobody can sign | **390** (G2 283, G3 107) | `measure.sh` |
| — distinct parent works (double-count check) | **390** — not a double-count | `measure.sh` |
| — task class `improvement` | **319** of 390 | `measure.sh` |
| highest authority any employee holds | **G1** | `authority` table, max = 1 |
| employees holding `steward` | **8** — every department head except executive | `measure.sh` |
| executive's roster and roles | Ava `[head, planner]`, Uma `[researcher]`, Vik `[verifier]` | `measure.sh` |
| repair stages ready and unassigned | **28** (27 executive, 1 design-aesthetics) | `measure.sh` |
| `improvement` tasks done | **537** | `measure.sh` |
| `improvement` verified execute outputs | **0** | `measure.sh` |
| `improvement` execute outputs of any kind | **0** | `measure.sh` |
| `improvement` output kinds | `plan` 331, `research` 206 | `measure.sh` |
| gates with no `check_id` | **50** | `automation_gates` |
| run failure classes | `permission` 367, `command_error` 173, `no_output` 83, `missing_dependency` 23, `tools_refused` 11 | `runs` |

## Corrections already made during this audit

These were wrong when first written and are corrected here so the reviewer does not audit them.

| claim | was | is | cause |
|---|---|---|---|
| open incidents | 304 | **152** | counted work nodes *and* their child stages; both carry `task_class='incident'` |
| unstaffed stages | 10 | **28** | read `doctor --json`, which returns a 96-finding **sample**, not the total |
| `incident.guard` | ×10 | **×1,304** | same `--json` truncation |
| `graph.approval_stale` | ×10 | **×63** | same |
| `schedule.missed` | ×10 | **×75** | same |
| repair owner | "assign to eng" | **no `eng` department exists** | conflated the test fixture with the live instance |

## Other live state `[LIVE]`

- `incident.guard` **1,304** findings (incidents closed with no guard or waiver), against 3,328
  incidents ever closed.
- `graph.approval_stale` **63**; `schedule.missed` **75**; `graph.unstaffed` **28**.
- `holon-notion.service`: `failed (start-limit-hit)`, restart counter **10,340**; root cause
  `NotionError 404` on a data source not shared with the "LifeOS" integration. The dashboard has
  synced nothing for ~12 days.
- `code.dirty` (6 uncommitted changes live on next tick) and `isolation.broker_stale` (broker
  running a different tree) are both errors right now.
- Incident arrival vs closure, last 4 days: opened 32 / 50 / 34 / 84 / **248**; the loop closed 268
  on 2026-11-23, so it is keeping up on volume.

## Load assumption

One operator, one instance, a 2-minute heartbeat, ~30 employees across 11 departments, ~2,000 runs.
Not multi-tenant. Scale findings are judged against that.
