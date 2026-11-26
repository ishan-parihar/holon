# The `lifeos` department — definition, mandate, and the command that creates it

> **Status: proposed, not created.** This file is the definition the department is created
> from. Nothing here has run: `holon dept create` writes the instance, which this session
> cannot reach. The operator's decision, recorded verbatim, and the command that applies
> it, are at the end.

## The mandate

> Documentation for re-architecture, and upgrade. Also operationalizing the user's vision
> through compass/ceo strategic dept.

Two halves, and they are different kinds of work:

1. **The documentation half** — the Life-OS's architecture as something that can be
   *re-architected*, which means it must first be readable. Before 2026-11-26 it was not:
   the schema lived in one gitignored file that had drifted on four of eight stores with
   no date on it, the script that produced it existed only in a scratch directory, and no
   record named the department as its owner. This half is what this KB is.
2. **The strategic half** — the Life-OS is not documentation's subject, it is the
   operating system that makes time available (initiative `traj-reactivate-my-lifeos`,
   the time leg of the telos). Its readings are what the executive's strategic work —
   `compass`, the CEO's charter — decides on. This half is the department's *output*:
   a reading the Chair can decide on, not a document.

## Its shape

**The department exists, staffed later.** The operator chose this explicitly. The precedent
is already in the register: `freelance-agency` stayed **paused rather than be staffed past
a pause** (ruling 8, 2026-11-25), and a department with a mandate and no employees is a
declared intention rather than an abandoned one. Its `bylaws` profile is `light` — three
slots, growing into `standard` as load rises — which is what every new system starts at.

The seats it will eventually hold, named so a later session does not have to invent them:

| seat | role | what it does |
|---|---|---|
| head | `lead` | owns the mandate; approves work in the department |
| keeper | `maker` | re-runs the schema import, keeps the twin map honest, catches drift |
| checker | `checker` | reads the artefacts against the live workspace and the operator's intent |

## What it owns

- **`docs/lifeos/SCHEMA.md`** — the Life-OS databases' property contract, re-derivable on
  demand by `tools/dump_schema.py`. Row counts carry the date they were taken.
- **`docs/lifeos/RELATIONS.md`** — the relation graph: which relations are dual, what each
  twin is called, which are one-way, what each points at. **Thirteen stores now, and every
  relation in it resolves** — which is how the two stores and four duplicate pairs below were
  found.
- **The twin map's honesty.** `TWINS` is hand-maintained knowledge and knowledge that is
  not checked has already drifted: the tool found `Trajectory.Logs` and `Logbook.Logs`
  stale on its first live run, which is the `Logbook.Evidences` defect class from the
  repository's own ledger, silent because nothing checked it.
- **The weekly instrument** — `scripts/lifeos_report.py`, `lifeos_capture.py`,
  `lifeos_review.py`, `lifeos_act.py`. The department keeps these true against the schema
  they read, which is how a schema change stops being invisible.

## What it does **not** own

- **The rows.** Canon ruling R5 (2026-11-20, do not re-open): the authoritative store
  splits by fact type — Logbook/Trajectory/Atlas in Notion, the stage model and genome in
  files, **no mirroring**. This KB holds contracts, never contents.
- **The three empty relations.** `Synthesis.Direction`, `Profile.Condenses Into` and the
  Atlas person fields are the operator's by the Agent Spec; the department's job is to
  keep them *visible*, not to fill them.
- **Promoting a Goal.** An agent never commits a row to `Active`.
- **The work itself.** That is `IN-003`'s, and it stays with whoever holds it.

## The command

```sh
holon dept create lifeos \
  --name "LifeOS" \
  --mission @docs/lifeos/DEPARTMENT.md \
  --profile light \
  --parent executive
```

`--parent executive` is the default and is what the strategic half needs: the Life-OS's
readings reach the Chair through the same head office that turns objectives into mandates.
After it: `holon dept roles lifeos` to see the three seats, and `holon dept set-head` once
the operator decides who leads it.

## The one thing this file cannot do

Create the department. The instance is read-only to a session in this workspace, so the
command above is the operator's to run — and until it runs, the mandate exists here as a
proposal and nowhere as an owner, which is the state that let the schema go stale for nine
days.