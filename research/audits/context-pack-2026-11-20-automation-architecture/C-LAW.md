# C-LAW — the law a proposal must survive, verbatim

From `AGENTS.md` at `783a5b4`. The laws are the constraint; a recommendation that breaks one is
refused rather than weighed.

1. **Stdlib only** under `holon/`.
2. **No harness named under `holon/`.** Harness specifics live in `adapters/`.
3. **One writer per database.** Other capabilities' databases are opened read-only.
4. **Status changes go through `Work._set`**, which logs a hash-chained event. The one exception is
   `Work.replan`, which reopens a **terminal** work (`failed` → `open`).
5. **Enumerations come from `vocab.py`; result shapes from `contract.py`.** Copies fail lint.
6. **Schema changes are new migration files.** An edited applied migration fails lint.
7. **Every org term binds to a mechanism** in the INTENT and BYLAWS tables.
8. **Every command declares its actor class** in the registry.
9. **Tests first** for any change to the graph, the contract, security or drivers.
10. **Two stacks, never one system.** This repository is **A**. The Chair's production venture
    runtime is **B**. They share vocabulary and **nothing else**: a finding about one is never
    evidence about the other.

## Standing constraints that bind this round specifically

From `docs/BYLAWS.md` §5 (`[healing]`) and §6 (`[cadence]`), verbatim as measured:

| key | default | what it means here |
|---|---|---|
| `[healing] doctor_every_min` | 30 | how often the heartbeat runs `holon doctor`; **each failing check opens an incident** |
| `[healing] lint_every_min` | 30 | how often the heartbeat runs the rubric and opens one incident per failing rule |
| `[healing] lease_expiries_for_incident` | 2 | expired runs of one stage before an incident opens |
| `[healing] schedule_failures_for_incident` | 3 | consecutive schedule failures before an incident opens |
| `[healing] run_failures_for_incident` | 3 | consecutive run failures before an incident opens |
| `[healing] incident_repeat_threshold` | 3 | how many times ONE cause may open an incident before the recurrence itself becomes work (the Agape → Eros edge) |
| `[healing] promotion_successes` | 3 | independent successes a variation needs before it may be grafted **past the skill rung** |
| `[healing] build_regression_samples`, `build_regression_drop` | 10, 0.25 | judgments a harness build needs before its pass rate counts |
| `[cadence] evolution_intake_every_min` | **0 (off)** | "every other cadence here buys a reading, and this one buys bodies" |
| `[cadence] evolution_retry_days` | **0 (off)** | "0 = one experiment per shortfall ... setting it is what makes `promotion_successes` reachable" |
| `[cadence] dept_retro_days` | 7 | how often a department retro may run over pending proposals |
| `[metrics] verify_pass_rate_min`, `rework_rate_max`, `rejection_rate_max` | 0.5 each | a rate past its bound makes the department retro due without proposals |

Two rulings the operator has already made, restated so they are not re-opened:

- **The plasticity budget is withdrawn.** No recommendation may close an integration gap by
  removing a capability, and no plasticity budget may be reintroduced.
- **The promotion ladder is skill → playbook → bylaw → law**, and a graft must record how to undo
  itself or it is refused as it is written (`gates.py`, `Irreversible`).

## The operational rule this round is judged against

From `AGENTS.md`, "Verify a change":

> **A launcher that points at a checkout runs the working tree.** On an install whose `bin/holon`
> symlinks into a checkout, the heartbeat timer imports whatever is on disk — so an edit that has
> not been committed is live in production on the next tick, untested and unlinted, and a raise in
> it takes dispatch, retros, incidents and the backup down with it.

At the moment of this pack the working tree carries 51 dirty or untracked paths, and `holon doctor`
reports `code.dirty` as an **error** for exactly this reason.