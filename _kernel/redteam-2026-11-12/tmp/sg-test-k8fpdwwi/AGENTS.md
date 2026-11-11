# AGENTS.md — the entry contract

Orientation, the gate, and **which document owns which question**.
Start every session with `genome wake`; find an answer with `genome ask "<question>"`;
end every iteration with `genome close`.

## What this project is

one telos the operator owns, the eros that propose it, the vectors that make it operable, and the initiatives that serve it.

## Architecture

(how the pieces fit together: the parts, what each is for, and how they connect.
The card's `architecture` class points here until a repo names a different owner.)

## Gate

```
(declare the build/test gate in genome.toml [core] gate)
```

## Routing table — which document answers what

| question | answer lives in |
|---|---|
| what is this / how to build / the rules (for agents) | this file |
| what is this, how do I install and run it (for readers) | `README.md` |
| how does it work, in depth (for readers) | `docs/` |
| how the pieces fit together (the architecture) | this file § Architecture |
| where does the project stand right now | `docs/handoff/STATE.md` |
| what does a fresh agent read, in order | `docs/handoff/README.md` |
| what is left to do, and what was decided about each item | `TODO.md` |
| what did we ask the operator, and what did they rule | `docs/kb/ASKS.md` |
| how will we do X (plans) | `docs/plans/` |
| what was audited, what was found | `docs/audit/` |
| what was tried and rejected — do not re-litigate | `docs/kb/CLOSED.md` |
| exact commands, environment traps | `docs/RUNBOOK.md` |
| what happened, session by session | `docs/kb/WORKLOG.md` |
| superseded history | `docs/archive/` |
| why X is the way it is (decisions) / what bit us (regressions) | `docs/RECORDS.md` |
| how to run the `goal-pipeline` loop: its steps and the rules the schema enforces | `docs/playbooks/goal-pipeline.md` |
| what the operator is actually trying to achieve, in their own words | `genome show TL-0001` |
| what is driving it, and which drives have no outlet yet | `genome find eros` / `genome view eros-unspent` |
| which work serves the telos, and what is ready to be committed | `genome view initiatives-to-commit` |
| which means are moving and which are behind | `genome view vectors-off-target` |
| what the operator has ruled on, and what is still open | `genome q list` |
| how the pipeline is run, step by step | docs/playbooks/goal-pipeline.md |

## Rules

1. One owner per question; amend the owner, never add a second.
2. Every document has a mutability class; append-only files only gain lines.
3. Nothing is deleted: superseded → `genome archive --reason`.
4. Terminal states name their evidence; numbers cite the artefact they came from.
5. Operator feedback amends its owner doc or record in the same session (`genome q rule ... --applied`).
