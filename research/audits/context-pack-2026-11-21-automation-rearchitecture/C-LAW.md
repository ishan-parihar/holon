# C-LAW — the rules a proposal must survive

Verbatim or closely paraphrased from `AGENTS.md` (the kernel's own law, enforced by `holon lint`,
`holon doctor` and the suite) and `docs/INTENT.md` (the design laws). Several bear directly on this
re-architecture, so they are constraints on the answer, not background.

**Kernel laws** (`AGENTS.md`, "Laws"):

1. **Stdlib only** under `holon/`.
2. **No harness named under `holon/`.** Harness specifics live in `adapters/`. A class that named a
   product would be a class the next harness could not use.
3. **One writer per database.** Other capabilities' databases are opened read-only.
4. **Status changes go through `Work._set`**, which logs a hash-chained event.
5. **Enumerations come from `vocab.py`; result shapes from `contract.py`.** Copies fail lint.
6. **Schema changes are new migration files.** An edited applied migration fails lint.
7. **Every org term binds to a mechanism** in the INTENT and BYLAWS tables.
8. **Every command declares its actor class** in the registry.
9. **Tests first** for any change to the graph, the contract, security or drivers.
10. **Two stacks, never one system.**

**Design laws** (`docs/INTENT.md`, "Design laws"):

- **Every word is a mechanism.** A term with no mechanism is deleted or marked planned.
- **Authority is explicit and authenticated.**
- **Learning is measured, not narrated.**
- **The organization changes itself only through its own pipeline**, under the same approvals as any
  other work.

**Standing constraints from the Chair for this work** (A-STATE R1–R7), which operate as law here:

- Ceilings stay **disarmed**, not deleted (R3).
- Testing is the **migration default** for every existing row (R7).
- Only the Chair flips `testing → production` (R4).
- The dossier's measured-writes item and twice-run probe are **mandatory**, not optional (R5).

**The verification bar this repo holds itself to** (`AGENTS.md`, "Verify a change"):

- `python3 -m unittest discover -s tests -t .`
- `python3 -m holon --home "$(mktemp -d)" lint --strict` — zero errors and zero warnings before commit.
- A defect found by a real run gets a **guard test and a ledger row in the same commit**.
- A new config key is documented in `docs/BYLAWS.md` §6 or lint fails.
- An interface package is done only when **one test crosses the seam with the other side's real
  artifact**.