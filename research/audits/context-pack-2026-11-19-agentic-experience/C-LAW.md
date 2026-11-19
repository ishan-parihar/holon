# C-LAW — the kernel's eleven laws, verbatim from AGENTS.md

A proposal must survive these. They are enforced by `holon lint`, `holon doctor` and the
tests.

1. **Stdlib only** under `holon/`.
2. **No harness named under `holon/`.** Harness specifics live in `adapters/`.
3. **One writer per database.** Other capabilities' databases are opened read-only.
4. **Status changes go through `Work._set`**, which logs a hash-chained event. The one
   exception is `Work.replan`, which reopens a terminal work (`failed` → `open`): `_set`
   refuses every transition out of `done`/`failed`/`cancelled` and a Chair replan is
   exactly that transition, so it writes the row and its event directly. That is
   deliberate and load-bearing.
5. **Enumerations come from `vocab.py`; result shapes from `contract.py`.** Copies fail
   lint.
6. **Schema changes are new migration files.** An edited applied migration fails lint.
7. **Every org term binds to a mechanism** in the INTENT and BYLAWS tables.
8. **Every command declares its actor class** in the registry.
9. **Tests first** for any change to the graph, the contract, security or drivers.
10. **Two stacks, never one.** This repository is A; the operator's production venture
    runtime is B. A finding about one is never evidence about the other.
11. **Instance specifics stay out of the universal repo.** Hosts, paths, chat ids and
    keys live in `$HOLON_HOME`.

## The operating rules that are not laws but are enforced

- **A launcher that points at a checkout runs the working tree.** On an install whose
  `bin/holon` symlinks into a checkout, the heartbeat imports whatever is on disk, so an
  uncommitted edit is live in production on the next tick. `holon doctor` reports this as
  `code.dirty`, an error, so the loop opens an incident.
- **The heartbeat runs `holon doctor`** every `[healing] doctor_every_min`; a failing
  check opens an incident and reaches the Chair.
- **Audit a seam by tracing, not by reading claims.** A design record's statement about
  code is a hypothesis: open the cited line and check its control flow.
- **An interface package is done only when one test crosses the seam with the other
  side's real artifact.** Unit tests that stub the seam mark phases "landed" that have
  never run.
