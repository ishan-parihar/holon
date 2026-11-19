# E-ANALYSIS — the seams, and what is known about each

## The five seams a change must cross

1. **Vocabulary seam.** `holon/core/vocab.py` defines every enumeration; `contract.py`
   owns result shapes; `schemas/` and the validators are GENERATED from the contract.
   Law 5 says copies fail lint. This is the strongest seam in the system: the generated
   artefact cannot disagree with its source.
2. **Write seam.** `holon/execution/work.py` is the only writer of tasks, task_needs,
   outputs and runs (law 4). The documented exception is `Work.replan`, which writes the
   row and its event by hand because `_set` refuses a terminal transition.
3. **Trust seam.** `holon/execution/isolation.py` — the runner puts agent processes
   behind a separate UID, and the broker is the organisation as those agents see it. Law
   10 says a finding about stack A is never evidence about stack B.
4. **Database seam.** Law 3: one writer per database, others open read-only. Memory has
   exactly one writer (`capabilities/memory.py`).
5. **Harness seam.** Law 2: no harness named under `holon/`; everything harness-specific
   lives in `adapters/`. `holon adapter test <name>` scores an adapter.

## Where the seams are known to be thin

- **The database seam is asserted, not measured.** Law 3 is a rule about writers; whether
  every capability actually opens its neighbours read-only has not been enumerated. One
  capability (career-pipeline's KB) was found this month to have five writers to one
  markdown store, protected only by a `flock` in systemd units — fixed by moving the lock
  into the write primitive. The same shape could exist elsewhere.
- **Law 7's binding is one-directional.** Every org term must bind to a mechanism, but
  nothing runs the reverse check: a mechanism with no term. `holon lint` checks
  `bind.config` and `ref.guard`; whether it checks both directions is unverified.
- **The generated artefacts are the model to copy.** `schemas/` cannot drift from
  `contract.py` because it is generated. Nothing else in the tree has that property:
  `docs/BYLAWS.md` §6 documents config keys by hand and `holon lint` fails a new key that
  is not documented, but the doc itself is prose.
- **The kernel's own health is one process.** The heartbeat runs `holon doctor` every
  `doctor_every_min` and a failing check opens an incident. That is a single loop; the
  fifteen registered loops in `schedules.py` are work, not self-checks.

## What is genuinely strong

- **Generation over duplication.** Where the kernel can generate an artefact from a
  source, it does, and lint fails the copy.
- **The law-to-lint binding is real.** Each law names the check that enforces it, and
  `holon lint --strict` is required to be at zero errors AND zero warnings before commit.
- **The two-stack rule (law 10)** is the reason this audit can be about the kernel at all:
  a gap in A is A's to close and never waits on B.

## What the pack cannot tell you

- Whether 32 units is the right number or twice the right number. No baseline exists.
- Whether the eleven modules of `execution/` are one module split eleven ways or eleven
  modules that should be four. Nobody has drawn the dependency graph.
- Which of the 15 loops overlap. `triggers()` registers them; nothing reports overlap.
- Whether the Chair key (one per instance) is a bottleneck or a deliberate single root of
  authority. The design says the latter; no measurement tests it.
