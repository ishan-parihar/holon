# What each move owes

The skill's table says which command performs a move. This says what has to be true for the move to
be safe. A move performed without these is a preference with a command on it.

## measure and name, before any move

- **Measure the capability layer, not only the org.** `$holon cap graph` is every unit, its
  services and what consumes it; `$holon cap impact <slug>` is everything a change to that unit
  touches transitively; `$holon capability show <slug>` is one unit in full -- route, contract,
  taxonomy; `$holon cap audit --days 7` is the operational view (what ran, what is redundant, what
  nobody used); `$holon cap store <slug>` says where a capability's data lives.
  `$holon capability doctor` is the STATIC pass/fail a fleet can run on every tick, and
  `$holon cap integrity` is the AD/RG corpus behind it. The two answer different questions and
  neither is complete alone.
- **Name the record that owns the change.** `$holon ad find <term>` searches findings, decisions
  and design records; `$holon ad show <id>` reads one; `$holon ad index` rebuilds the index after
  a bulk change to the corpus. A change proposed without the record that governs it is a change
  somebody will reverse.

## add

- **A mission only it owns.** Two departments with the same sentence are one department with a
  naming problem; merge rather than split.
- **Its reach before its staff.** `[scope.dept.<slug>]` roots, its checks, its secrets' **paths**
  (never values). A department hired before its reach is a person with no access.
- **Its staff before its operations are lit.** A operation's lane names who it needs: `fast` needs an
  executor, `full` needs a planner, an executor and a verifier, and `script` needs nobody (the
  kernel runs it). The proposal, the approval, `$holon schedule enable` and `$holon doctor` all
  enforce this (the enable refuses, `--force` is the Chair's word, doctor's `schedule.unstaffed`
  is the backstop) — so an unstaffed enable is never an oversight the organization discovers
  when a firing strands. Stage architecture ahead of staffing if the Chair asks; never *light*
  it ahead of staffing. A driver nothing configures is refused at `$holon hr hire` itself.
- **A wake path before its staff sit idle.** A `wake` schedule is what dispatches a body at all:
  an employee with no enabled wake schedule is an employee who cannot work, and doctor's
  `schedule.nowake` (an error) names the two states it can prove — **no employee on the
  instance** has a live wake schedule (nothing wakes anyone), and an employee whose wake
  schedule is **dead** (disabled, or naming a stage `$holon hr reassign` dropped out from under
  it). A lone clock-less body is not by itself defective: the kernel claims ready stages
  itself, so an instance where one body is woken is healthy. An instance with no schedules at
  all is **pre-clock**, not broken-clock — arming the first one is the Chair's act, and a
  operation's staffing and an employee's wake path are two halves of the same question.
- **A refusal that names the fix must name a fix that runs.** The staffing refusal names a hire
  drawn from the department's own charter (its profile's slots, or the roles it lacks), the driver
  from the drivers the instance configures (`$holon drivers`), and never a placeholder for you to
  fill — a required flag with `<value>` printed is a second refusal waiting. A *force* escape is
  named only by the surface that has one: the enable gate's `--force`, not the approval's. Read
  the command that comes back at you before you paste it; if it would refuse, the refusal was
  wrong.
- **Its outcome measure.** What `$holon metrics --dept <slug>` shows when it is working. If that
  cannot be stated, the boundary is wrong.
- **A candidate from outside lands unapproved.** An import is not an approval: `$holon venture
  import` puts every operation in the unapproved set, and the department's work does not consult them
  until the Chair or a pipeline approves.

## remove

- **`$holon dept remove <slug>` is the move; the three below are what it owes.** The row in
  `SKILL.md` named only the export and the cancellations, so an agent that followed it did every
  prerequisite and never retired the department. It is a CRITICAL deletion -- it closes the
  department, its head and its staff -- and it refuses while live people, a head, open work or
  schedules remain, so the refusal names what would be lost. `--force` only when the leftovers are
  intended.
- **Export first.** `$holon dept export <slug> --to <dir>` takes the profile, the people, the
  reach, the checks, the secret paths, the operations and the knowledge bases. Retiring a system
  without this loses everything the organization learned inside it.
- **Its employees retire with successors named**, so memory passes to the successor rather than
  dying with the department.
- **Its live work is cancelled with reasons** naming what replaced it. Work left claimable after
  its department is gone is work nobody can ever close.

## refactor

- **Change the person, not the body.** A harness is a body, not an identity (INTENT law 2).
  `$holon hr set-driver <emp> --driver <d>` rebinds an employee and keeps their record, their
  authority and their memory. Removing and re-hiring to change a harness loses all three, so it is
  never the answer.
- **A profile change is checked against the employee already in the department**, not against a
  fresh hire: a narrower profile can strand a specialist or leave a slot nobody in reach fills, and
  `$holon dept roles <slug>` after the change is the confirmation.

## expand and condense

- **Both on evidence.** Expand on a slot `$holon dept roles <slug>` shows vacant, a backlog the
  metrics show growing, a capability retros keep asking for. Condense on a profile heavier than the
  work needs, a slot nobody claims, a scope root nothing reads.
- **A department that stopped moving is a candidate to pause**, not to delete; its memory is the
  organization's only record of what it learned there.
- **`$holon gc --apply` collects what retention has already expired.** It collects only what
  policy already decided, but it is *not* unapprovable: without a backup newer than
  `[retention] backup_max_age_days` it is refused with `not allowed: no backup newer than 7 days`,
  and `--force` is the Chair's call to collect anyway. Run `holon backup` first, or name the force
  deliberately.

## heal

- **A fixed defect with nothing that re-checks it is a defect that comes back.** The kernel runs
  registered guards on every heartbeat and reopens the incident when one fails.
- **Closing an incident without a guard is a decision**: `$holon incident waive <work id> --note
  "…"` records why. The note is what a future reader weighs against the defect returning.
- **The guard names a `[checks.class]` entry the Chair authored**, never a command the fixer typed.
  A guard that runs an arbitrary command is a path from an employee's result to the kernel's user.

## evolve

- **The narrowest layer that fixes it.** One department's fork for a local fix; a proposal upward
  for one every department needs; the approver its autonomy names for a shared bylaws profile.
  Skills resolve department → organization → standard library, so the wrong layer puts one
  department's reflex in everyone's way.
- **A playbook change lands as a version, through verification.** The refinement runs as work, its
  executor returns the changed files as `skill_changes`, and the change is held until verified —
  an edit that goes straight to the playbook skips both the version and the gate.
- **The loop is closed by evidence, not by intent.** A retro that only describes changes nothing:
  its action is planned work, and the next retro reads what that work produced.

## automate

- **The job, not the rule, is what gets automated.** A repeated job becomes a command:
  `$holon task script "<title>" --intent "<what it does>" --command "<cmd>" --dept <slug>` for one
  run, `$holon operation add "<title>" --intent "<what each firing does>" --dept <slug> --command
  "<cmd>"` for a recurring one. The kernel is the worker and no body is woken, so the job costs
  nothing per firing. A job that still needs judgment stays a body, and says why with `--why`.
  Every stage's brief states the rule in full — this is the summary, not the second copy.

- **A capability several departments keep running is a unit, not a copy.** `$holon bylaws draft
  <slug> --charter "<what it is for>" --service "<what it runs>" --command "<cmd>"` proposes it; it lands in `bylaws/drafts/` and seeds
  nothing until `$holon bylaws promote <slug>` (Chair) and `$holon bylaws sync` loads it. The draft
  is the employee's; the promotion is the Chair's.
- **Its lane is priced, and its staffing follows from it.** The classifier picks the cheapest lane
  and `--why` is what buys a costlier one; a `script` operation needs nobody, so the staffing
  `## add` names does not change.
- **An unattended command needs a check and a way back.** A command the kernel runs unattended is
  invisible debt: name its check (`--health` on the unit, `--rubric` on the operation), and name the
  way back — `$holon schedule disable <schedule_id>` stops the firing.
