# The law→mechanism map, measured (R4)

`research/audits/context-pack-2026-11-19-round1/measure_law_mechanisms.py` — run at `9cf0cd2`.
Method and its deliberate harshness are in the module docstring: a law counts as enforced only if a
lint rule, a doctor check, or a test's own name carries it. A prose mention is not enforcement, and
neither is a pack that *would* catch it if someone ran `--strict`.

| law | mechanism | verdict |
|---|---|---|
| 1 stdlib only | `agnostic.import` (lint) | enforced |
| 2 no harness named | `agnostic.harness` (lint) | enforced |
| 3 one writer per database | `db.connect(path, readonly=True)` + the `_ReadOnly` connection factory — **4 of 4 database opens can refuse a write, 0 blind opens** | enforced |
| 4 status via `Work._set` | three named tests (`replan`, `_set`, the hash chain) | enforced by tests, not lint |
| 5 vocabulary and shapes from one source | `surface.vocab` / `dry.vocab` (lint) | enforced |
| 6 migrations are new files | `schema.migration` (lint) | enforced |
| 7 org term binds to mechanism | `bind.term` (lint) | enforced |
| 8 every command declares its actor | `bind.actor` (lint) | enforced |
| 9 **tests first** | **none** — no lint rule, no doctor check, no test name | **NOT ENFORCED** |
| 10 two stacks | `boundary.conflated` (lint) and `imports.reverse` | enforced |

## The one gap, and what it is worth

Law 9 is the only law with no mechanism. That is not an oversight in the wording — it is a law about
*process*, and a process cannot be linted: a commit either has its tests or it does not, and the
tree cannot tell from the bytes alone.

So the honest options are:

1. **accept it as a process law** and say so in `AGENTS.md`, rather than in the section header that
   claims all ten are enforced by tooling;
2. **enforce it in CI** — a commit whose diff touches `holon/**` without touching `tests/**` fails
   the build. That is checkable, and it is false only for docs-only and chore commits, which a
   path filter already separates;
3. **enforce it in the ledger** — a `REGRESSION.md` row for a defect with no test already fails
   `ref.guard`, so law 9 is half-enforced for the defect path and not at all for the capability path.

Option 2 is the only one that is a mechanism. It is also a CI change, and CI is
`.github/workflows/ci.yml` — outside the kernel, which makes it agent-executable.

**One thing this instrument does NOT yet measure, and should:** whether the tests that do exist
cross a seam with the far side's real artifact (R1). That is a different instrument and a different
question; `tests/test_runner_seam_contract.py` is the first seam it can be pointed at.
