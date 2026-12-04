---
status: proposed
date: 2026-11-07
---

# The goal-pipeline genome, and the compass that does not exist yet

2026-11-07. What this record is: the answer to "does the compass/strategic layer exist in
Holon?", and the design of the knowledge base built to hold the operator's goal-pipeline.

Scope: this is the operator's own strategic intent, held as data. It is not kernel work; no
code under `holon/` changed, and no guard test is owed (AGENTS.md, "A defect found by a real
run gets a guard test" — there was no run and no defect).

## 1. The question: does a compass/strategic layer exist?

**Verdict: the seat exists, the mechanism does not.** Traced, not assumed.

| Piece | Where it is | What it is |
|---|---|---|
| the `compass` seat | `adapters/operant/import-cast.py` | an operant seat that becomes an **executive** department employee in the `strategy` slot, role `planner`, plus a weekly `strategy-review` operation |
| the executive department | `holon/execution/org.py` | a real department whose mission is "Turn the Chair's objectives into department mandates; arbitrate across departments" |
| the judgment layer | `holon/execution/service.py` | claims, scoring, triggers, metrics — the machinery that judges work against a standard |
| the direction records | `docs/decisions/`, the `records` module | AD records: a ratified direction change, immutable, superseded by a newer AD |
| the procedure layer | `holon/capabilities/playbooks.py` | a per-department playbook as a versioned skill |
| the knowledge layer | `holon/capabilities/kb.py` | the knowledge base this repo now runs |

What is **not** there, measured:

1. **No goals tree inside Holon.** The Notion adapter says so in its own words:
   `"project_ref": "the goals tree is not mirrored"`. The goals tree the operator actually has
   is the Life-OS Trajectory, in Notion — outside the kernel's mirror.
2. **No strategy skill.** `holon/skills/` carries collaboration, employee, executor, head,
   memory, operator, planner, researcher, steward, system-design and verifier. Nothing owns
   "what are we trying to achieve".
3. **No telos, no eros, no goal-tree kind.** `holon/core/vocab.py` enumerates roles, stages,
   work and stage statuses, lanes, step kinds, risk and grade names, memory kinds. The words
   do not appear, and the vocabulary is the one place an enumeration may live (law 5).
4. **Nothing maps a purpose to operations.** Work enters the kernel from the Chair through
   intake or a schedule. The kernel can judge and schedule work; it cannot say whether the
   work serves the aim.

So the compass seat, as the operant adapter describes it, is a hire that would have nothing to
read: "compass — an executive employee (planner) reading the goals tree". The tree is not in
Holon, and the strategy slot's weekly operation has no first-class input.

**The two stacks, kept apart.** `brand:eros` and `brand:agape` exist in the operator's
*production venture runtime* (stack B) as publishing cycles with a Chair gate. They are not
this repo's compass and they are not evidence about it (AGENTS.md law 10). This record builds
stack A's own strategic layer.

## 2. What was built: `goal-pipeline`

A project-genome blueprint (`genome/blueprints/goal-pipeline.toml`), checked
(`genome blueprint check`: 6 kinds, 14 relations, 29 states, 47 moves, 1 taint probe, 9 views,
108 CLI calls) and installed into this repo's genome. The kinds are in `genome/kinds/`, the
entities in `goal-pipeline/`, the procedure in `docs/playbooks/goal-pipeline.md`, and the
routing in `AGENTS.md`.

### The six kinds

| kind | holds | states |
|---|---|---|
| `telos` | the end, in the operator's words | draft → stated → current → superseded |
| `eros` | the drives that propose an end | raw → acknowledged → channeled → spent |
| `vector` | the means that make it operable | named → targeted → funded → yielding → exhausted |
| `initiative` | the work that serves it | proposed → chartered → committed → active → delivered → retired (+ `stale`, the quarantine) |
| `barrier` | what is in the way | named → assessed → addressed → cleared \| accepted |
| `finding` | what we know | draft → measured → established \| retracted |

### The four rules the schema carries

1. **The end is not the means.** A `vector` is a means; a `telos` is the end. An `eros` may
   *propose* a telos (`proposes` → `telos`), and only the operator can ratify one. The
   discipline is structural: a drive cannot become the end by accident.
2. **The pipeline has a spine.** `initiative.serves` → `telos` has `min = 1`, and
   `initiative.moves` → `vector` has `min = 1`. A row of work that serves nothing, or moves
   nothing, is refused at creation (E511) — not at the review where somebody notices.
3. **People dispose.** `human_only` gates: `telos.current`/`superseded`,
   `eros.acknowledged`/`channeled`/`spent`, `vector.targeted`, `initiative.committed`,
   `finding.established`/`retracted`, `barrier.accepted`. Agents propose; the operator signs
   (`--human <name>`), and lint (W502) warns when the history lacks the sign-off. **No
   `--human` command was run by the agent that built this.**
4. **A retraction cascades.** `initiative.evidenced-by` → `finding` carries
   `taint = ["retracted"]`, and the initiative declares `quarantine = "stale"`. A finding that
   turns out to be wrong flags every initiative resting on it (E510); each must be
   quarantined with evidence or unlinked before it can be committed or delivered again.

### The join to the operational layer

The Life-OS Trajectory owns the work; the genome owns the **why**. The join key is the
Trajectory `Key` (`traj-get-10k-cashflow-per-month`), never a database id, so nothing
environment-specific lands in the repo. The state mapping is one-to-one with the five
coordinates landed on 2026-11-07:

| pipeline | Trajectory |
|---|---|
| `proposed` | `Status = Inbox` |
| `chartered` | `Status = Backlog`, `Anchor` set, `Area` set |
| `committed` | `Status = Active`, `Cycle` set |
| `active` / `delivered` | being worked / `Status = Done` with `Closed On` |
| `retired` | `Status = Dropped` |

## 3. The seeded pipeline, and what it shows

The telos is the operator's own sentence, held at `stated` (not `current` — ratification is
Q1). The four Life-OS outcome roots are `chartered`; committing them to the telos is Q5.

| initiative | vector | Life-OS row |
|---|---|---|
| Get 10k Cashflow per month | Capital | `traj-get-10k-cashflow-per-month` |
| Launch my personal brand, services and platform | Reach | `traj-launch-my-personal-brand-services-and-platform` |
| Reactivate my LifeOS | Time | `traj-reactivate-my-lifeos` |
| Create an actual relationship with the audience | Reach | `traj-create-an-actual-relationship-with-the-audience-based-on` |
| Systemic and societal change — the impact leg | Leverage | **none — this is the finding** |

**The finding: the telos's impact leg has no row in the Life-OS.** The Trajectory has four
outcome roots — cashflow, brand, self, audience — and they cover the means. "Real social and
systemic impact, including the political revamping of societal systems" has no outcome root,
and the Area that would carry it (`Governance, Policy and Systems`) currently charters to
`Reactivate my LifeOS`, which is a means, not the end. The area's charter cannot be re-pointed
until the root exists and is named, so that is Q2, not an edit.

The four drives are seeded at `raw`: Wealth, Power, Impact, Understanding. The Profile already
carries the same material as Values and a Gap — Survival, Sovereignty, Service, LifeOS, and
the `Power Accumulation` gap — which is the map the eros were drawn from; acknowledging them
is the operator's act (Q3).

The vectors are seeded `named` with their metrics and no numbers: Capital is net worth (INR),
and the Logbook spine measures cashflow, not net worth — so Capital's `current` is unknown
until the operator supplies it (Q4).

## 4. What the compass seat would read, once this exists

The strategy slot's weekly review operation has a first-class input now:

- `genome wake` — the queue: initiatives chartered but not committed, drives with no outlet,
  means behind target, barriers assessed, findings retracted;
- `genome find initiative` — the work that serves the telos, each with its Life-OS key;
- the Life-OS Trajectory — the tree itself, with its Anchor and Charter maps.

The missing mechanical piece is a **bridge**: the operant adapter's `compass` operation reads a
goals tree that Holon does not hold. Making the compass seat read *this* genome is a change to
the adapter's cast and to the strategy slot's operation body — a kernel change (a real one),
and it is left for the Chair because it touches the executive department's mandate.

## 5. Open for the Chair

| # | question | the command that answers it |
|---|---|---|
| Q1 | ratify the telos | `genome move TL-0001 current --human <name>` |
| Q2 | name the impact outcome root | then the Life-OS Area's charter can be re-pointed |
| Q3 | acknowledge the four drives | `genome move ER-001,ER-002,ER-003,ER-004 acknowledged --human <name>` |
| Q4 | set the means' targets | `genome move VC-001..VC-004 targeted --human <name>` |
| Q5 | commit the four roots to the telos | `genome move IN-001..IN-004 committed --human <name>` |

Plus two that are not this genome's to answer: the campaigns engine still writes no `Link`,
`Channel`, `Closed On`, `Area` or `Parent` (so 55 published pieces are unanchored and 53 are
Done without evidence), and forge still writes screened-out leads as rows.

## 6. What this record does not claim

- It does not claim the Life-OS should gain a fifth outcome root; it claims the impact leg has
  no home there today, and that naming it is the operator's act.
- It does not claim the kernel needs a compass *capability*. It claims the kernel has no
  goals tree and no telos, and that this repo now holds both — in the operator's overlay, not
  in the distribution (AGENTS.md, "Nothing personal lands in this repo", and the
  `docs/STATUS.md` / overlay roles in `genome.toml`).
- It does not treat the ventures' `brand:eros` cycle as a compass. Different stack, different
  gate, no shared mechanism.
