# The rules a change must keep

1. Stdlib only under `holon/`.
2. No harness named under `holon/`; harness specifics live in `adapters/`.
3. One writer per database; other capabilities open theirs read-only.
4. Status changes go through `Work._set`, which logs a hash-chained event.
5. Enumerations come from `vocab.py`; result shapes from `contract.py`.
6. Schema changes are new migration files; an edited applied migration fails lint.
7. Every org term binds to a mechanism.
8. Every command declares its actor class.
9. Tests first for any change to the graph, contract, security or drivers.
10. Two stacks, never one system: this repo is A, the production venture runtime is B. They share
    vocabulary and nothing else; a finding about one is never evidence about the other.

A recommendation that needs a schema change must say so and name the new migration. A recommendation
that removes a check must say what replaces it.
