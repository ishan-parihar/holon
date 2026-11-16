# Playbook — goal-pipeline

one telos the operator owns, the eros that propose it, the vectors that make it operable, the initiatives that serve it, the barriers in the way, and the findings that keep it honest

_From blueprint `goal-pipeline` v1; edit freely, `genome init` never overwrites it._

**What this is.** The operator's strategic intent, held as data rather than as prose, so that
it can be read, questioned and revised without a second document drifting from the first. The
pipeline has one end (the `telos`), the drives that propose it (the `eros`), the means that make
it operable (the `vector`s), the work that serves it (the `initiative`s), the obstacles (the
`barrier`s) and what we know (the `finding`s).

**Who decides.** The operator is the only authority on their own telos, their own drives, their
targets, and what counts as established. Agents propose; people dispose. Every state marked
human-only in the schema (`current` and `superseded` on a telos, `acknowledged`/`channeled`/
`spent` on an eros, `targeted` on a vector, `committed` on an initiative, `established` on a
finding, `accepted` on a barrier) is entered with `--human <name>`, and lint warns when the
history lacks the sign-off. **Never run a `--human` command yourself: it is a record, not
authentication, and the sign-off is the operator's to give.**

**The end is not the means.** A `vector` is a means — capital, reach, leverage, time. A `telos`
is the end. An `eros` is a drive, not an end: it may be *proposed as* a telos, and only the
operator can ratify that. If the pipeline ever runs a vector as though it were the telos, the
tell is that a `finding` about impact is hard to produce while a `finding` about revenue is
easy — write the numbers, not the story.

**The loop.**
1. `genome wake`. The QUEUE lists the eros with no outlet, the initiatives chartered but not
   committed, the vectors behind, the barriers assessed, and any finding retracted.
2. `genome ask "<the question>"` to find the owner of an answer, rather than reading files.
3. Record in one call: `genome new initiative --title "…" --set lifeos_key=traj-… --link
   serves=TL-0001 --link moves=VC-001`. An initiative must serve the telos and move a vector;
   the schema refuses it otherwise (E511).
4. `genome move <ID> <state> --evidence <path | entity id | URL>` carries it through the
   lifecycle. `chartered` needs the Life-OS row; `committed` needs the operator's sign-off;
   `delivered` needs the artefact that shows it happened.
5. `genome close` emits the zones, lints, and prints the judgement items.

**The lifecycle, and where the Life-OS meets it.**

| pipeline state | what it means | the Life-OS row |
|---|---|---|
| `proposed` | captured, not yet shaped | Trajectory `Status = Inbox` |
| `chartered` | shaped: it has an Anchor and an Area, and it serves the telos | Trajectory `Status = Backlog`, `Anchor` set |
| `committed` | in a period: it has a Cycle | Trajectory `Status = Active`, `Cycle` set |
| `active` | being worked now | the same row, being worked |
| `delivered` | done, with the evidence | Trajectory `Status = Done`, `Closed On` set |
| `retired` | dropped, not deleted | Trajectory `Status = Dropped` |

The Life-OS Trajectory owns the work; this genome owns the *why*. `lifeos_key` is the join
key — the Trajectory `Key`, never a database id, so nothing environment-specific lands here.

**What a review is.** A dated design record under `docs/design` (the genome's `audits` role),
not an entity: it is frozen the day it is written, and the *state* of the pipeline lives in the
kinds. A review moves a vector's `standing`, opens or closes a barrier, promotes an eros, and
proposes a new initiative — each as a `move` on an entity, so the change is attributable.

**Retractions cascade.** A `finding` that turns out to be wrong goes to `retracted` (the
operator's call). Lint then flags every initiative that rests on it (E510); those initiatives
must be quarantined (`--evidence` the retracted finding) or the link removed before the
initiative can be committed or delivered. One hop per review, each hop a reviewed step.

**The numbers.** A vector's `current` is a number, and its `standing` is derived at review time
from `current` against `target` — never written on the spot. A number without an artefact
behind it is a guess; the artefact is the `--evidence` of the `yielding` move, and it is a path,
an entity id, a commit or a URL. Never retype a figure that lives somewhere else: cite it.

**What is out of scope.** This genome does not decide how the work gets done (the Skills
database and the Life-OS protocols own that), and it does not decide what the organization is
for (the Chair's directives and the AD records own that). It holds the operator's own strategic
intent, and the evidence that keeps it honest.
