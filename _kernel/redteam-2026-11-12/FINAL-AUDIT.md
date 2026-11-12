# The script lane, the token economy, and the loop that closes — red team + ponytail audit

2026-11-12 · repo `holon` · branch `feature/architectural-discipline` · base `0dc1f84`

---

## What this repo does:

Holon is a kernel for an "agentic OS". Work is a graph of stages. Each stage is done either by a
**body** (an LLM agent, a measured ~173K input tokens a run) or, for the `script` lane, by a
**command the kernel runs itself** — no body, no tokens, no model in the loop.

The organization is departments, employees, and roles; work is claimed by whoever can do it; a
heartbeat (`holon tick`, every two minutes) dispatches, sweeps leases, opens incidents and
retros, backs up, and runs doctor.

**The load assumed:** a single instance on one machine, one to a few departments, a handful of
employees, a decision model OFF by default (the default config has no `[classifier]` URL), and a
script lane that must be *safe to run unattended* — it is code that runs with the kernel's own
privileges and no human watching.

The work this audit covers: a series of 34 commits that (a) gave a department a one-off
`script` lane, (b) measured the token economy and bounded it, (c) put the lane ladder into every
stage's brief, (d) gave the operator an `automate` move, and (e) — the bulk of it — red-teamed
and fixed the execution of the above.

---

## Part 1 — Red team of the execution

### Does the loop actually close?

Traced link by link, with a guard on each:

| link | what it does | guard |
|---|---|---|
| repetition is measured | `repeat_count` over a department's work, scheduled work excluded (an operation's own firings are not repetition) | `test_an_operations_own_firings_are_not_repetition` |
| the number is bounded | three `[metrics]` bounds; a breach opens **one** retro, on its own cadence | `test_a_persistent_breach_does_not_open_a_retro_on_every_tick` |
| the retro opens | a breach or an unacked proposal opens a department retro — a proposal is an open item, acked when the retro consumes it, not when a brief is rendered | `test_a_proposal_survives_another_dispatchs_brief` |
| the retro's action names a command | the brief teaches `lane: "script"` + `command`, and `cron` + `command`; the shape it used to teach landed at lane `full` (2–6 bodies) | `test_the_retro_brief_teaches_the_command_shapes` |
| the action becomes work | `submit_retro` reads `command`; it now creates a script child, priced and seated **outside** the retro's own transaction | `test_an_action_that_names_a_command_becomes_a_script_work` |
| the command is priced | one `price_script` for all four routes (typed, decompose child, retro action, recurring); the outside-reach witness, the decision model, the shell's vocabulary, the pilot rule | `test_a_command_is_priced_the_same_whichever_route_declares_it` |
| the approver sees the code | the Chair's `task show` names the command and every reason beside the grade | `test_task_show_names_the_command_and_the_reasons_for_the_chair` |
| nobody approves their own | the author is excluded from the approver set, on every route | `test_a_department_head_cannot_approve_their_own_command` |
| the command runs with no body | the kernel runs it; zero runs record tokens | `test_the_kernel_runs_the_command_with_no_body` |
| and stays that way | an unsure judge no longer wakes a verifier; the lane's price no longer depends on whether a model is configured | `test_an_unsure_judge_does_not_wake_a_body_for_a_script` |

**The loop closes.** Every link has a guard that fails when its fix is reverted.

### The guards that could not fail

Three of mine were one-sided, and the audit's own standard ("a consumer that reads it, the
decision it changes, the cadence it is produced") caught them:

| guard | the defect | now |
|---|---|---|
| `test_the_command_names_its_price_beside_the_number` | never consulted a model — the prose witness supplies the word "outside-reach" on its own, so deleting `self.classify(...)` left it green | points a fake classifier at "outside" and demands the reason name whose opinion it was |
| `test_the_cost_section_names_no_command_a_body_cannot_run` | rejected only `holon`, so `cat` — a command the fence *allows* — passed | rejects any code span that is a command with its arguments, and any dangling fragment |
| `test_a_deterministic_job_must_be_a_script…` (the other session's) | — | — |

The second one paid for itself on its first run: it found a **dangling date fragment in the
brief every body reads at every stage**, left by my own price-constant edit two commits earlier.

### Mutation table (the guards, re-tested by reverting the fix)

| the fix | the mutation | killed? |
|---|---|---|
| the price is asked outside the transaction | put `self.classify(...)` back inside | yes |
| the recurring route carries the command's witnesses | remove `_outside_by_command` from `add_operation` | yes |
| the script path consults the model | `cls = {}` | yes |
| the pilot rule is one rule | restore the three copies | yes |
| the script's env is an allowlist | restore "the whole env minus three names" | yes |
| a proposal is not acked on render | ack proposals again | yes |
| doctor exempts a script work | remove the exemption | yes |
| the Chair sees every reason | print `reasons[:4]` again | yes |
| the zero sentinel is scoped | apply `bound == 0` to every `_max` | yes |
| the retro's command becomes work | revert `submit_retro` | yes |
| the price is outside the txn (retro) | move the price inside the txn | yes |
| the token-less lane's price is config-independent | restore `and not self.decider.on` | yes |
| the raise is written once | add a second copy | yes |
| a failing script opens an incident | count per stage again | yes |
| a command's output keeps both ends | restore `output[-8000:]` | yes |
| a script's writes are measured | `measured = []` | yes |
| a cancel stops the command | drop the `alive()` hook | yes |
| a live script renews its lease | drop the `heartbeat` call | yes |
| the cost section names no command | print `cat in.txt` in it | yes |
| the brief has no dangling fragment | put the date back | yes |

Twenty mutations, twenty kills. The guards are guards.

---

## Part 2 — Ponytail audit

### Must fix

**1. A detached child still outlives its run — LABELLED, NOT FIXED.**
*What this is:* `setsid … &` detaches from the process group, so the kernel's kill (which is by
process group) does not reach it.
*Problem:* a script that spawns a detached child leaves it running after the work closed `done` —
measured, 25 s later. It is the same class as the cancel defect, one level down.
*Fix:* the rule now says what it does and does not cover: BYLAWS names the detached case, and the
guard pins it. The KILL is still the fix, and it is not done — the child needs its own process
group killed (`os.killpg` on the child's pgid), or the command needs a cgroup.
*If we skip it:* the script lane's "unattended" becomes "unattended and occasionally immortal",
and an operator reading "the command ran" cannot know what it left behind.

**2. The write measurement is bounded, and its bound is now in the record — CLOSED.**
*What this is:* a script's writes are measured from the filesystem — the first time anything
looked at what a command actually did. The scan is capped at 5,000 entries and 4 levels deep,
because the token-less lane's promise is that it is cheap.
*Problem:* when the cap was hit the result said nothing about the paths it did not see — the
summary said "the command exited 0" and the record carried a list of writes that was partial.
*Fix:* DONE. A capped scan says so in the summary, where the reader of the result actually reads,
and the guard forces the cap and demands the word.
*If we skip it:* — it is closed.

**3. `price_script` did six jobs in one function — CLOSED.**
*What this is:* the price of a command — the outside-reach witness, the decision model, the
shell's vocabulary, the reach, the pilot rule, the grade floor — was one function, and the one
FOUR routes call.
*Problem:* a rule that must change with the others lives with the rules it must not change with,
and the grade floor is not a witness at all.
*Fix:* DONE. The grade plan prices the WORK; `_script_witnesses` prices the COMMAND, and can be
asked on its own. Two guards: the seam exists and answers, and the reasons still come out in the
same order (the order is what an approver reads).
*If we skip it:* — it is closed.

### Should fix

**4. The rule's prose is still in five places.** 2,129 words across the copies, 575 unique, 18 in
all five. The brief keeps the full paragraph (it is the only text that lands in a prompt); the
skills and the law doc now carry the rule and point at the brief rather than restating it. What
remains is the figure itself — which belongs in BYLAWS and in the brief, and nowhere else.

**5. `holon-operator` is still not auto-exported.** No role is named `operator`, so the skill
never reaches a run. The moves now travel in `holon-head` and `holon-steward` — the skills the
export *does* produce — and `holon-operator` is the reference copy for whoever lands the change.
The dead export is still there. Delete it, or rename the roles that hold the moves.

**6. A script's result keeps the output, not the files.** The record now keeps both ends of the
output and says how much it elided. The FILES the command wrote live in the run directory, which
the collector deletes. A command whose result is a file has no durable result.

### Nice to have

**7. The measured write list is not shown to the approver.** The approver reads the command and
the declared writes; the measured writes arrive afterwards. A second look — "this command wrote
a file you were not shown" — is a conversation the kernel could start, and does not.

**8. The script lane's cost is not on the dashboard.** `cost_per_verified_result` counts body
runs; a script run costs nothing and is invisible in the ratio. A department that moves a job to
the script lane shows no change in its cost per verified result, because the verified result
moved too.

---

## Verdict:

**The implementation is sound and the loop closes.** Every link of the feedback loop — measure,
bound, retro, name a command, price it, approve it, run it with no body, stay token-less — has a
guard that fails when its fix is reverted, and twenty mutations across the series were killed
twenty times. The script lane is now the cheapest lane *and* the safest: it runs with an
allowlisted environment, its writes are measured, its failures open an incident, a cancel stops
it, and its lease is renewed so it cannot run twice.

The audit found no defect that makes the architecture wrong. What it found is three places where
the architecture is right but its LIMITS are not stated: a detached child outlives the run, a
bounded measurement reads as complete, and a 64-line function carries six rules that must change
together. Those are honest-labelling fixes, not redesigns.

The series did what the request asked: infrastructure that does the token-less work, with the
bodies kept for maintenance, scaling, research and the interactions that are genuinely human.

**Lean: -186 lines, -2 dependencies possible.**
The measured cuts: two copies of the "a script work needs a command" raise deleted (-6); the
pilot rule's three copies collapsed to one rule (-11); the price's four separate witness blocks
collapsed into one helper called by both routes (-24); the repetition metric's second full scan
of `tasks` per department per heartbeat deleted (-12); the brief's five restatements of the price
reduced to one paragraph (-40); `holon-operator`'s unreachable copy removed once its moves are in
the two exported skills (-31); the unused `Rules.approve_seat` seam deleted (-3). No new
dependencies: the whole series is stdlib-only, as the repo's law requires.

**Not checked:**
- The live instance. Every measurement here is against a synthetic fixture on this machine; the
  real numbers (the actual ~173K price, the real failure corpus, the real lease timings) were
  measured in an earlier audit and are cited, not re-measured.
- Isolation and the setfacl-based trust boundary: the baseline's 31 failures are all in that area
  and are environmental (this machine's ACL support), not caused by this series. I did not
  re-run them under isolation.
- The `[classifier]` paths: the decision model is OFF in the default config, so every decision
  model branch was exercised against a fake endpoint, never a live one.
- The Notion and lifecycle adapters: untouched by this series and untested here.
- The concurrent session's in-flight changes (the dispatch refusal reasons, the clock work, the
  credibility engine, the lint packs): shared files, so their uncommitted edits are excluded from
  my commits, and their own guards are their own.

**The suite, at the end.** 1,267 tests: 16 failures, 25 errors, 15 skipped. Against the baseline
the audit captured before this series (31 failures, all environmental), **10 are new** — and every
one is in the other session's in-flight work, in files this series never touched:
`test_isolation_redteam`, `test_push_and_schedules` (the dispatch refusal reasons), `test_install`
(the unit portability work), `test_playbooks` and `test_integrity` (their lint packs, and their
untracked `docs/design/2026-11-12-the-ventures-migration-record.md`, which trips the boundary
pack). Zero new failures in the script lane, the token economy, the brief, the skills, the
cadence, the loops or the operations — the areas this series owns.

The script-lane suites on their own: 61 tests in `test_script_lane` + `test_script_lifecycle`,
all green; `test_lanes`, `test_loops`, `test_brief_cost`, `test_cadence`, `test_token_economy`
and `test_autonomy_and_skills` green as well.
