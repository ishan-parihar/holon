# D-LAW — the rules a proposal must survive, verbatim

From `AGENTS.md` "Laws (enforced by `holon lint`, `holon doctor`, the tests, and -- for law 9 --
CI)". A proposal on this surface must survive all ten; **`holon lint --strict` must finish at 0
errors, 0 warnings**, and the tests-first gate must pass.

| # | law | what it forbids *here* |
|---|---|---|
| **1** | **Stdlib only** under `holon/`. | No vendored dependency inside the kernel. Anything foreign lives in `adapters/` or a venv it owns. |
| **2** | **No harness named under `holon/`.** Harness specifics live in `adapters/`. | This is the law that settles ASK-3 (b): a model, a Telegram call, or a hermes import inside `holon/` fails lint. A concurrency harness for the Chair's chat belongs in `adapters/`. |
| **3** | **One writer per database.** Other capabilities' databases are opened read-only. | The adapter must not open `work.db` directly. Every fact comes through a command. |
| **4** | **Status changes go through `Work._set`** (the sole exception is `Work.replan`). | A button that changes work status must call a kernel command, never write. |
| **5** | **Enumerations come from `vocab.py`; result shapes from `contract.py`.** Copies fail lint. | `render.py` may not restate a kernel actor name, status or kind. The rule `surface.vocab` rejects it — measured this session, when the approvals screen compared `approver` against `"chair"`. |
| **6** | **Schema changes are new migration files.** | A new `messages` column for threads is a migration, never an edit. |
| **7** | **Every org term binds to a mechanism** in the INTENT and BYLAWS tables. | "Conversation", "thread", "agent" must be bound to a mechanism if they enter the vocabulary. |
| **8** | **Every command declares its actor class** in the registry. | Every verb this surface gains still declares one; `msg ack` declares `employee` for exactly this reason. |
| **9** | **Tests first** for any change to the graph, the contract, security or drivers. | `adapters/` is in scope. A change under `adapters/` with no change under `tests/` fails CI (`tools/tests_first_gate.py`). |
| **10** | **Two stacks, never one system.** This repository is **A**; the Chair's production venture runtime is **B**. They share vocabulary and nothing else. A finding about one is never evidence about the other. | `hermes-agent` sits under `agentic-harness` — **B-side**. Law 10 says a gap in A is A's to close, and A's work never waits on B. **This is the law the hermes port (ASK-1) collides with**, and the pack does not resolve it. |

## The one rule AGENTS.md adds about this surface specifically

> "**A launcher that points at a checkout runs the working tree.** On an install whose `bin/holon`
> symlinks into a checkout, the heartbeat timer imports whatever is on disk — so an edit that has
> not been committed is live in production on the next tick, untested and unlinted, and a raise in
> it takes dispatch, retros, incidents and the backup down with it. `holon doctor` reports this as
> `code.dirty`."

The adversarial consequence for everything in this pack: **the surface that serves the phone is a
long-running `serve`**, so every change shipped here is invisible to it until it restarts. That is
the defect that made the operator's tap history incoherent on 2026-11-23 (three rounds of button
fixes shipped under a serve running Nov-19 code; `systemctl` read "active" and no check existed).

## The measured failure mode this round is at risk of repeating

`holon doctor` **contradicts itself today**, and the contradiction ships with this pack:

- `holon doctor` reports `telegram.buttons` as an **error**: *"NOTHING answers their taps:
  holon-telegram-dashboard.service is 'not running'"*. Its check runs `systemctl --user is-active`
  and reads nothing else.
- The heartbeat file, written by the adapter **every poll**, is 15 seconds old with 0 errors and a
  live pid (`measure_pack.py` §8). A poller is answering.

Both verdicts cannot be true. The one that is wrong is the one an agent can see from a phone. A
surface whose own health check disagrees with its own heartbeat is the reason the operator wrote
"sending messages does nothing for it": **the message says dead while the buttons are alive, or the
message says alive while the buttons are dead, and no signal distinguishes them.**