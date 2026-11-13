# FINAL AUDIT — the closure round (2026-11-13)

**What this repo does:** `holon` is a self-hosting organization kernel. A work graph holds the
organization's work; a seat chain (department head → CEO → Chair) decides who may approve it; three
loops run on a heartbeat (dispatch, retro, incident). Work moves in three lanes: `script` (the
kernel runs the command itself — no body, no tokens), `fast` (one body), `full` (two to six
bodies). The default lane is `full`: the kernel will not guess that a piece of work is
deterministic. The loop's purpose is to turn repeated judgement work into scripts, so the
organization spends tokens only where a human judgement is the product.

**Assumed load:** one instance, one heartbeat every two minutes, a few dozen departments, a few
hundred works a month, and body runs at the measured ~173K input tokens each. The lane ladder and
the cost rule are rendered into every stage brief, so every body reads the price of what it is
about to do.

**This round:** thirteen defects from the 2026-11-12 red-team and the 2026-11-13 fresh audit
were closed, one commit each, every commit carrying a guard test and a ledger row, every guard
mutation-verified (the fix reverted, the guard watched to fail). The findings below are what is
still open after those closures.

---

## Must fix

### 1. The retro body is asked to read numbers it cannot read

**What this is:** the kernel opens a department retro with the intent *"Review N pending proposals
and the department's metrics (`holon metrics --dept <slug>`); turn what should change into
actions."*

**Problem:** the retro stage is observe posture. Its fence is 31 POSIX read tools and **no
`holon` command at all** — so the command the intent names is refused by the very harness that
enforces the brief. The body is asked to review a number and cannot obtain it; the synthesis the
loop exists for is therefore made from the title and the proposal count alone. This round made
that worse in one narrow way and better in another: the review now opens on *new* evidence, and
the evidence is named in the intent — but the body still cannot see the metric it is about.

**Fix:** the kernel reads the metrics (token-less, it already computes them) and renders them into
the retro's brief, the way it already renders the lane ladder and the price into every stage
brief. The body never runs `holon`; it reads. The intent should name the numbers, not the command
that prints them.

**If we skip it:** the loop's synthesis step is blind, and the token cost of the review is spent on
a guess. Every retro would be a body reasoning from a title.

### 2. AGENTS.md is 294 KB, and 96% of it is the regression ledger

**What this is:** the file every agent is handed as the repo's instructions.

**Problem:** the laws and the map are 11 KB and sit at the top; the ledger is 283 KB and sits at
the bottom. The harness truncates a workspace instruction file at 65,536 bytes — so the ledger is
**invisible to the agent that is meant to maintain it**, while the lint reads it from disk and
enforces it correctly. The file a human and an agent are told to read is three quarters too long
to read.

**Fix:** move the ledger to its own file (`docs/REGRESSION-LEDGER.md`), leave a pointer in
AGENTS.md, and point the two readers that parse it (`holon/integrity/lint.py`, `holon/capabilities/ad.py`)
at the new path. One file, one job.

**If we skip it:** the ledger keeps growing and no agent reads it; the laws that do get read are
the only half of the file that is alive.

### 3. The dispatch ledger does not record two of the three ways work is dispatched

**What this is:** `holon dispatches` is the record of what the agents are doing.

**Problem:** the heartbeat's foreground path and a manual `holon dispatch` write no row, so the
ledger shows only the dispatches that went through the spawned path. A reader asking "what are
the agents doing?" gets an answer that is missing two of the three ways it can happen — and a
dispatch that was started by hand leaves no trace to ask about.

**Fix:** one writer for the dispatch ledger row, called by every path that starts a dispatch.

**If we skip it:** the command answers "what are the agents doing?" with a partial answer, and the
gap is invisible — an absent row looks like a dispatch that never happened.

## Should fix

### 4. The kernel's own work counts as the department's repetition

**What this is:** the `repeat_count` sensor, which tells a steward that a kind of job keeps coming
back and should become a command.

**Problem:** the kernel's own retros, incidents and reviews are counted as the department's
repeated work — measured, a department's ratio moved from 0.545 to 0.583 because of work the loop
itself created. The loop is charged to the metric it exists to move.

**Fix:** exclude the kernel's own task classes from the repetition count, the way scheduled work
is already excluded.

**If we skip it:** the metric is biased toward "automate this" for work that is already automated
by the kernel.

### 5. Two surfaces answer "what does this role have?" differently

**What this is:** `skills.catalog(role=…)` filters by a skill's frontmatter `roles:`; the run
export builds its set by the skill's **name** (`holon-<role>`).

**Problem:** a role that has skills by one rule and none by the other reads differently depending
on which surface is asked. One of the two rules is the convention; the other is the metadata.

**Fix:** one rule, read by both surfaces.

**If we skip it:** "the skills this role has" has two answers, and an agent that asks the wrong
surface concludes the role has none.

## Nice to have

### 6. The retro's brief teaches the shape that costs the most, still

**What this is:** the brief the retro body reads.

**Problem:** the brief now teaches the two command shapes ✓ (closed earlier in this series), but
the body is still not told that a *decision* about what should change is its job and a *command*
is what the change becomes — so the cheapest shape it can pick is prose.

**Fix:** one sentence in the retro brief: name the action, and when the action is repeated, name
it as a command.

**If we skip it:** a retro that reviews a department's work tends to produce proposals, not
automation, and the loop's main output stays a proposal.

---

## Verdict

**The script lane is now the lane it claims to be.** A command that runs unattended is priced
(G2, G3 when its words reach outside), seated (the seat its own price names — including on the
decompose route, where it was dropped for a whole session), approved by someone who can read the
command, measured (the writes it actually made, through symlinks, outside the scanned roots, and
including a file it wrote and deleted), compared against the list the approver read, and — if it
wrote more than it was approved for — closed as a **failure** with an **incident**, not as a
successful job with an event nobody reads.

**The loop now spends tokens where a judgement is the product.** The cost metric counts the
results the script lane produced, so moving a job to a script moves the number that exists to
move it. A department that was reviewed and did not move is not reviewed again; the kernel says
so on the review's own trail, which is free. That single change removed the loop's largest line
item: thirty retros a month for one stuck department (~5.2M tokens), every one of them saying the
same thing.

**The architecture is honest about what it cannot see.** The write scan now names the roots it
covered, so a bounded measurement never reads as a whole one; a partial scan says it is partial;
the restore says PARTIAL and names the tree; the doctor asks about the last *complete* copy.

**What is left is the loop's synthesis, not its mechanics** (finding 1): the retro body is still
asked for a number it cannot fetch, and the fix is the one the repo already applies everywhere
else — the kernel reads it and renders it into the brief.

**Lean:** -0 lines, -0 dependencies. Thirteen commits added guards, comments and the ledger rows
that the repo's law requires for every defect; the code paths themselves got shorter in two places
(the decompose route's bespoke per-child price loop and the duplicate "needs a command" raise are
gone), and one loop's cost dropped by a factor of seven to thirty.

**Not checked:** the live instance (this audit ran against the distribution and its test suite);
the Notion mirror, the Command Center console and the harness adapters (other stacks' surfaces);
the other session's in-flight changes to `holon/execution/{service,doctor,cli,drivers,isolation,schedules}.py`
and `tools/credibility/*`, which were left untouched; and the 29 isolation-test failures, which
are an artifact of running with `TMPDIR` inside the repository (the isolation root script bakes in
the checkout path and the guard asserts it must not contain it) rather than a defect.
