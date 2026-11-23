# D-LAW — the rules a proposal must survive, verbatim

These are the repository's own laws (`AGENTS.md`, "Laws"), quoted as they stand. A proposal that
breaks one is not a proposal; it is a defect with a good argument.

## The ten laws

1. **Stdlib only** under `holon/`.
2. **No harness named under `holon/`.** Harness specifics live in `adapters/`.
3. **One writer per database.** Other capabilities' databases are opened read-only.
4. **Status changes go through `Work._set`**, which logs a hash-chained event. The one exception is
   `Work.replan`, which reopens a **terminal** work (`failed` → `open`): `_set` refuses every
   transition out of `done`/`failed`/`cancelled` and a Chair replan is exactly that transition, so
   it writes the row and its event directly. That is deliberate and load-bearing — the alternative
   is a failed work the Chair cannot reopen — but it means the hash-chained event for a reopen is
   written by hand rather than by the primitive, so anything asserting on the chain must not assume
   `_set` is the only writer.
5. **Enumerations come from `vocab.py`; result shapes from `contract.py`.** Copies fail lint.
6. **Schema changes are new migration files.** An edited applied migration fails lint.
7. **Every org term binds to a mechanism** in the INTENT and BYLAWS tables.
8. **Every command declares its actor class** in the registry.
9. **Tests first** for any change to the graph, the contract, security or drivers.
10. **Two stacks, never one system.** This repository — the `holon` kernel, this overlay and the
    `project-genome` skill — is **A**. The Chair's production venture runtime (Paperclip, ZeroClaw,
    the Hermes organism, the VPS) is **B**. They share vocabulary ("departments", "operations",
    "employees", "ventures") and **nothing else**. A finding about one is never evidence about the
    other: a gap in A is A's to close, an outage in B is B's, and A's work never waits on B. The
    bridge between them (the ventures import) is a **separate, Chair-gated program**, not A's
    critical path.

## The law that decides most of this round: law 2 and its consequence for the adapter

`adapters/telegram/` may name Telegram; `holon/` may not. The adapter therefore **cannot import
the kernel** — it runs `holon` as a subprocess and reads its CLI. Two consequences a proposal must
hold:

- **No kernel vocabulary may be restated in the adapter.** `holon lint`'s `surface.vocab` rule
  fails a string literal that duplicates a `holon.core.vocab` enumeration. Measured during this
  round: writing `s.get("status") == "ready"` in the adapter produced
  `ERRO surface.vocab ... duplicates holon.core.vocab.STAGE_STATUSES`. The fix was to stop
  re-deriving the kind from stage statuses and read the kind the **digest** gave the row
  (`Bot._row_kind`), which is the kernel's own classification rather than a copy of its words.
- **The renderer restates kernel tokens as DATA, not code.** `render.py` holds `_STATUS_WORDS`
  and `_SEVERITY_GLYPHS` as tables, parsed at import, and `tests/test_tg_render.py` crosses the
  seam by comparing them against the live `vocab`. That is the sanctioned exception, and it is
  why a new table belongs beside them rather than in the adapter.

## The verification law, as the repository states it

> ```sh
> python3 -m unittest discover -s tests -t .
> python3 -m holon --home "$(mktemp -d)" lint --strict   # zero errors and zero warnings before you commit
> ```

And, load-bearing for this round:

> **A launcher that points at a checkout runs the working tree.** On an install whose `bin/holon`
> symlinks into a checkout, the heartbeat timer imports whatever is on disk — so an edit that has
> not been committed is live in production on the next tick, untested and unlinted, and a raise in
> it takes dispatch, retros, incidents and the backup down with it.

The instance under review runs exactly that way. A stale serve is therefore not a hypothetical:
it is the default state after any edit to the adapter.

## What the laws forbid in this specific design space

- **A second writer of `tasks`/`task_needs`/`outputs`/`runs`** — only `holon/execution/work.py`.
  A phone-originated work request goes through the CLI, never through SQL from the adapter.
- **A kernel import in the adapter** — so no `from holon...` and no restated enum.
- **An adapter-owned notion of "who is the Chair"** — the kernel answers `holon chair-check`, and
  the adapter has no channel list of its own. Two stores of "who is the Chair" is the R5 defect.
- **A token in the repository.** `adapters/telegram/telegram.json` is a tracked placeholder;
  instance specifics live in `$HOLON_HOME` or the operator's config dir at 0600. `lint`'s
  `SCRUB_PATHS` does **not** cover `adapters/` (measured: `lint.py:2251`), so the adapter's own
  hygiene is a test's job, not a linter's.