# Outline — the remaining gaps after round 6 (2026-11-25)

One real gap, no redundancy left in my area, and four items that are not mine to decide.
Written so the next session starts at item 1 instead of re-auditing.

---

## What this round checked

- **Census of every mechanism shipped this session** (`class_can_execute`,
  `_class_check_triggers`, `_reroute_ready`, `_write_reach_manifest`,
  `incident.structural`): all present and live.
- **Redundancy:** the one found was mine — `holon_cmd` in `holon-native`, removed the same day.
  The dashboard's `command.run` already runs any of the 205 manifest commands, with the
  manifest's own types and a server-side confirm gate. Verified all 19 management-core
  commands are offered by the console. **Nothing redundant remains.**
- **Authority writers:** five, all accounted for. No second writer bypassing the event log.
- **Blast radius before enabling anything:** measured on live rows, not assumed.

---

## Item 1 — a grant leaves queued approvals frozen (autonomous, do this first)

**The defect.** `approver` is a snapshot written at mint. Three paths change the authority
table; **one** re-derives the rows that snapshot froze:

| path | re-routes? |
|---|---|
| `_earned_authority` (demotion/promotion, `b5b2cdd`) | **yes** |
| `set_authority` (the Chair's direct grant) | **no** |
| `appliers["authority"]` (an approved widening proposal) | **no** |

So a grant changes what people may sign and leaves every queued approval pointing at the old
approver, **with no message and no reminder**. The operator has to know `holon hr reroute`
exists. Measured live 2026-11-24: that is how 392 of 392 rows stayed on the Chair after the
CEO reached G3.

**Why it is a defect and not a design choice.** The demotion side already re-routes
automatically. Two halves of one rule, one with a caller — the recurring shape in this file.

**Blast radius today: 0 rows.** No queued approval currently sits above its approver's ceiling,
so this is preventive. 18 authority events landed in the last 24h, so the path is live.

**Fix.** Call `_reroute_ready` from `set_authority` over the rows naming that approver, the
same call the demotion path makes. `holon hr reroute` stays for a deliberate full sweep.

**Acceptance.** A test that grants a head G3 with a G3 plan queued, and asserts the row moved
**without** anyone running `hr reroute`; a second that the full sweep still works; a third that
a claimed approval is left alone.

---

## Item 2 — release the 84 gates (needs your word, then I execute)

75 `gated`, 9 `retrying`, 2 already `probing`. The 2 prove the binding works; the 75 predate it
and carry a NULL `check_id`. `holon lifecycle release` admits one probe run and re-locks on
failure. **Blast radius: 75 probe runs**, self-correcting. Say go and I run it in one pass and
report which re-locked.

## Item 3 — the 109 G3 `improvement` approvals (your call)

Nobody holds G3 on that class — every head is at 2, the CEO's class row is 2. Those ceilings are
earned demotions. Ruling was *leave them*; the count is a workload signal. Re-open only if you
want throughput over the earned record.

## Item 4 — the Notion mirror (your UI action)

The four databases are **not shared** with the LifeOS integration (search sees 100 sources, none
Holon). Handoff with ids, commands and pass condition:
`docs/design/2026-11-25-notion-mirror-handoff.md`. Deferred by ruling; the dashboard is canonical.

## Item 5 — H11, the jcode harness seam (open, Tier 1)

`holon adapter test jcode` scores **1/5**. Needs a scope decision before anyone starts: which
five behaviours are the contract, and is jcode a supported driver or an experiment.

---

## Order and why

1. **Item 1** — autonomous, small, tests-first, closes a live asymmetry.
2. **Item 2** — one word from you, then mechanical.
3. **Items 3–5** — decisions, not work.

## Not doing

- No new write tool for `holon-native`. The dashboard is the management surface and already has
  the door.
- No change to the probe's declared-list fallback: it is reachable (a read-only invocation never
  writes the manifest), so it is a fallback and not dead code.
- Nothing that touches another session's in-flight files.