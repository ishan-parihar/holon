# LENSES — the instruments, each required to name one finding

These are instruments, not vocabulary. Each lens must either produce a finding the subject's own
prose cannot express, or say "nothing here" out loud.

**L1 — Dependency direction.** Walk the import graph top-down from `holon/cli.py` and `holon/
mcp.py`. Does every arrow point the way the layers say (`cli` → `execution` → `core`; `execution`
→ `capabilities`; `execution` → `integrity`; `capabilities` never import `execution`, `integrity`
never import `capabilities` — or the reverse, depending on which direction this architecture
declares)? Name any arrow that contradicts it.

**L2 — The writers.** The design's single-writer rule is stated for three stores (`work.db`,
`memory.db`, `kb/`). Does it hold for every store in the checkout — `kb/`, `exec/`, session
files, `telegram-offset`, the schema ledger? Where a second writer exists, does the code say so
deliberately (like `Work.replan`) or silently?

**L3 — The trust boundary.** Off by default is a *decision*; is the tooling honest about where
it stands? Read what `isolation.py`'s fail modes do when the runner is unreachable, and what the
broker/runner path permits an agent user. What can a compromised agent reach, concretely?

**L4 — The vendored 8,645 lines.** `holon/vendor/genome.py` ships inside the kernel. What is its
update path? What happens to the kernel on `genome` upstream drift? Does the one-writer rule or
the actor-class rule apply to it (it is not `holon.core` or `holon.execution` — is it counted as
a surface by the gates?). What would removing it or splitting it cost?

**L5 — Gates that clean up after themselves.** The architecture's claim is that lint/doctor
*cannot* be silenced. Demonstrate one gate that can, by accident or by convention — an empty
input that passes, a check whose failure means success, a default that papers over an outage.
Name the input and the silence it produces.

**L6 — The evaluator problem.** The kernel's loop judges agent work (spot checks, rubrics,
playbooks). Where does the evaluation come from when the evaluator is wrong? Does any gate test
*itself* the way `ref.guard` tests the ledger? If the whole system is its own grader, what is
its blind spot?

**L7 — Evolution without rupture.** The vocabulary (`STAGES`, roles, statuses) is now enforced by
`surface.vocab` as an *error*. Walk one rename end-to-end: what breaks, in what order, and how
many of those failures are silent? Is the `repair`-stage landing the evidence (a migration that
widened a CHECK before `vocab.py` knew the word — every call failed for hours [PRIOR])?

**L8 — The one-machine assumption.** The architecture is not a cluster. Verify that no mechanism
assumes one: the two-minute heartbeat, the advisory locks, the SQLite single-writer. Where would
a second machine break the invariants silently?
