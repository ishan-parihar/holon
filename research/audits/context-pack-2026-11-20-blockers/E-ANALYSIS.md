# E-ANALYSIS — the four defect classes, measured

The request asked for the bottlenecks, redundancies, fragmentations and integration gaps that an upgrade
should close. Each is stated with its measurement and, where the measurement does not exist, with that
fact named instead of filled in.

## E1 — bottlenecks

**E1.1 Five single points of serialisation** (`# SECTION D-EVIDENCE` D6). Each is deliberate design,
not an accident — the pack's job is to say what each one costs.

| chokepoint | why it exists | what it costs |
|---|---|---|
| one Chair key | a single root of authority; no ambiguity about who may approve | every terminal replan and every incident queues behind one credential |
| one agent UID | the trust boundary needs one identity to fence | all agent processes are indistinguishable to the ACLs; a compromised agent is indistinguishable from any other |
| one broker | the only path by which an agent reaches organisational state | every read, transition and capability call serialises through one loop |
| one heartbeat | one periodic health check instead of many | detection latency is one `doctor_every_min`, whatever the failure |
| single-writer SQLite + hash chain | the chain's integrity depends on a total order | a status write cannot be reordered or parallelised without breaking the property the chain exists to provide |

**The last row is the one with the widest blast radius** and the least headroom: the chain is a
*sequence*, so the property that makes the audit trail trustworthy is the same property that forbids
concurrency. Any "scale it out" proposal has to answer for the chain first.

**No queue depth is measured for any of the five** (`# SECTION D-EVIDENCE` D8). That is the single
largest gap in this analysis: a bottleneck with no queue measurement is a design preference, not a
finding.

## E2 — redundancies

**E2.1 The vocabulary seam is generated, and therefore not a redundancy.** `holon/core/contract.py`
generates `schemas/` and the validators; `holon/core/vocab.py` is the single source of enumerations.
A copy fails `surface.vocab`. This is the one place the codebase has actually eliminated a duplicate.

**E2.2 The tool schemas are partly derived and partly declared.** `holon/mcp.py:114` calls
`contract.json_schema(stage)` and `:248` emits it, and the tool list is derived from the CLI registry
— so the *stage* schemas are generated. Two entries (`holon_whoami`, `holon_submit`) are hand-written
literals, because they are not stage tools. Measured: this is **not** the "hand-declared schemas" the
prior review round claimed.

**E2.3 The two drives' status reporting is duplicated in shape, not in substance.**
`balance.py` reads and `brief()`s; nothing acts. `variation.py` computes and gates. Both are
"measure then decide" pipelines, and only one of them has a decider.

**E2.4 What would be a redundancy if it grew:** the 58 design records with no frontmatter are 58
places where a status is stated in prose rather than in a field. That is not duplication yet; it is
the *absence* of a single source.

## E3 — fragmentation

**E3.1 The execution layer is not fragmented, and this is now measured twice.**
`research/audits/context-pack-2026-11-19-agentic-experience/census_execution.py` found **21 modules,
13 module-scope edges, zero non-trivial strongly-connected components** — a sparse acyclic hub around
`service` (fan-out 5), with co-change pairs that are already distinct concerns.

The first review's fragmentation finding rested on "11 files against 13 names". The real count is 21
and the gap was in the **prose** (`AGENTS.md`'s map), which is now fixed. **Fragmentation, as a
property of the code, is not present.** It was a property of the documentation.

**E3.2 Where fragmentation does live:** between the *layers* in the map and the *tree*. `AGENTS.md`
lists 21 execution modules in one table row, grouped by "the adopted-registry over every automation;
why a run failed; the Record Manifest; the department archive; Branch E's Differentia + Assay + gates;
the venture department builder; the instance config model; the run-policy helpers" — eight concerns in
one row, which is the prose form of the fragmentation the census disproved in code.

**E3.3 The import-direction shape is reconciled.** Module-scope upward edges: **2**, both deliberate
and both asserted (`capabilities/context.py → execution/work` for the `Work` type; `integrity/doctor.py
→ execution` because a checker must read what it checks). Everything else upward is function-local.
`docs/ARCHITECTURE.md:54-75` states this, and `tests/test_import_direction.py` (22) asserts the
reconciled shape rather than the defect.

## E4 — integration gaps

**E4.1 The seams, and which are proven** (`# SECTION D-EVIDENCE` D5).

| seam | proven? | what would prove it |
|---|---|---|
| agent → broker → runner | **yes** | a real driver through the real runner and back through the real broker |
| kernel → runner | **yes, this round** | `exec_argv` with isolation on runs the script on the far side and returns its own exit code |
| kernel → broker, as its own process | **no** | a test that starts the broker loop as a process and drives it |
| adapter → kernel | partial | conformance for a second adapter, and a test naming `adapters/<name>` for the five that have none |
| contract → MCP tool schema | derived for stage tools, literal for two | a test asserting the two literals match `contract.json_schema` |

**E4.2 The gap that mattered, closed.** `Kernel.exec_argv` passed an argv **list** to a runner that
typed its command as a **string** and handed it to `Popen(shell=True)`. On POSIX a list with a shell
**disables** the shell, so `argv[0]` ran and the rest was dropped:

    isolation.run(addr, [python, "/tmp/body.py"])   # body.py does sys.exit(7)
    -> (0, "", "")                                  # before
    -> (7, "", "")                                  # after c74941e

Not a crash. An invocation indistinguishable from a command that ran and did nothing — on the isolated
path, where a department's entry point would exit 0 and no work would happen. The seam had **no test
in that direction at all**; the other direction had 56.

**E4.3 The remaining integration gaps, ranked by what they hide:**

1. **the broker as a process** — every agent read crosses it, and no test starts it as one;
2. **the five adapters with no test naming their directory** — `claude-code`, `hermes`, `jcode`,
   `systemd`, `zeroclaw` (each has tests that name it in prose, none that name the tree);
3. **the two literal MCP schemas** — they can drift from `contract.json_schema` with nothing failing;
4. **`holon/mcp.py`'s tool list vs the CLI registry** — derived, but no test asserts the derivation is
   total (every registry command appears exactly once).

## E5 — what the four classes have in common

Every gap in E4 is a place where **two sides can disagree and nothing fails**. That is the same shape
as E4.2, and the same shape as the prior rounds' findings. The programme's recurring lesson is not
"bigger" or "smaller" — it is that **a seam nobody crosses is a seam nobody has**.

That is the argument for R1 over everything else **in the analysis** — noting that R1 is deliberately absent from `# SECTION B-RULINGS` as agent work, so this is context for the reader rather than a ruling the reviewer is asked to make: it is the only row whose cost is
measured in *unknown unknowns* rather than in work.