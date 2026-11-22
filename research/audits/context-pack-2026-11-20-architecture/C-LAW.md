# C — the law the proposal must survive

From `AGENTS.md`, verbatim, and from the standing rulings. A recommendation that breaks one of these is
not a finding.

1. **Stdlib only** under `holon/`.
2. **No harness named under `holon/`.** Harness specifics live in `adapters/`.
3. **One writer per database.** Other capabilities' databases are opened read-only.
4. **Status changes go through `Work._set`** (the one exception, `Work.replan`, is stated in the law).
5. **Enumerations come from `vocab.py`; result shapes from `contract.py`.**
6. **Schema changes are new migration files.** An edited applied migration fails lint.
7. **Every org term binds to a mechanism** in the INTENT and BYLAWS tables.
8. **Every command declares its actor class** in the registry.
9. **Tests first** for any change to the graph, the contract, security or drivers (enforced in CI).
10. **Two stacks, never one system.** This repo is **A**; the Chair's venture runtime is **B**. A finding
    about one is never evidence about the other.

**From the overlay contract (the same file):** nothing personal lands in the universal repo; design
records published there must be scrubbed; a design record is *never edited past its status line*;
instance specifics (hosts, paths, keys, chat ids) live in `$HOLON_HOME`, not in code, skills or docs.

**Standing ruling (the Chair):** "I want the system to operate and operationalise on its routines and
automations in an autonomous manner. Whereas when I am architecting the system like changing the
department and everything else, that is the only time I would be setting things up. Aside from that, when
I have set the system up, I want it to operate at its full efficacy while retaining its system integrity
and ensuring that it would not cause any regressions or system failures that might create setbacks for us
in any way possible."

**Standing constraint (the Chair):** "I do not want to put any kind of plasticity budget on the systems
transmutation and transformation aspects when the self evolution and healing is happening. The key is to
ensure that both the healer and the system integrity immune system and the evolution, expansion and
feature upgrade mechanisms should work in tandem with each other so that those two drives, Agape and
EROS, can effectively balance and internalize everything effectively."

**What that forbids in a recommendation:** putting a plasticity cap on evolution; disarming,
deferring or deleting a capability to close an integration gap; a second writer for any database; an
edited applied migration.
