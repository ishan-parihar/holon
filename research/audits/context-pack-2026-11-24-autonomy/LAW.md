# The laws a change here must keep

These are the repository's own. A change that violates one is not a fix.

1. **Stdlib only** under `holon/`.
2. **No harness named under `holon/`.** Harness specifics live in `adapters/`.
3. **One writer per database.** Other capabilities' databases are opened read-only.
4. **Status changes go through `Work._set`**, which logs a hash-chained event. The one exception is
   `Work.replan`, which reopens a terminal work and writes its row and event by hand.
5. **Enumerations come from `vocab.py`; result shapes from `contract.py`.** Copies fail lint.
6. **Schema changes are new migration files.** An edited applied migration fails lint.
7. **Every org term binds to a mechanism** in the INTENT and BYLAWS tables.
8. **Every command declares its actor class** in the registry.
9. **Tests first** for any change to the graph, the contract, security or drivers.
10. **Two stacks, never one system.** A finding about one is never evidence about the other.

## The five clauses under review

1. An automation lifecycle with four states (proposed/testing/production/retired), real-work
   testing, and a **Chair-only** testing→production flip.
2. A generated quality dossier per automation whose load-bearing parts are what it **actually
   wrote** (measured, not declared) and a **twice-run regression probe**.
3. All budget/run ceilings unlimited with the infrastructure retained, and a **class-aware**
   backoff/circuit-breaker replacing the class-blind time ladder.
4. The lifecycle applied to **all** operations, wake schedules and adopted units, with **testing as
   the migration default**.
5. **Every refusal explained** rather than silent.

## Defect shapes that recur here

- **A reader consults a different population than its writer records** (a row keyed by task class
  written by one function, read only at the `*` fallback by its sibling).
- **A loop that says the same thing every tick instead of once.**
- **A guard that passes because the thing it guards no longer exists** -- green, and enforcing nothing.
- **A refusal naming the wrong gate** -- the nearest mechanism, not the one that held the work.
- **A row read from the wrong level of a hierarchy** -- a work and its stage share a title, so
  counting both reports a duplicate that is not one.

## What a fix must include

- A guard test that fails without the fix, mutation-verified.
- A row in `docs/REGRESSION.md` naming that test.
- Zero lint errors and zero warnings under `holon lint --strict`.

## What is out of scope

- Hiring, firing, or changing an employee's authority grade. That is the Chair's.
- Any change to the four-tier authority table's *policy*. The tiers are set.
- Deleting or rewriting the Chair-attested audit-chain break at event 1815.
- Anything in the second stack (the Chair's production venture runtime).