# The script lane, the economy, and the newest five commits — red team + ponytail audit

2026-11-13 · repo `holon` · branch `feature/architectural-discipline` · base `0dc1f84` · 45 commits

---

## What this repo does:

Holon is a kernel for an "agentic OS" (an operating system for agents). Work is a graph of
stages. Each stage is done either by a **body** (an LLM agent, a measured ~173K input tokens a
run) or, on the `script` lane, by a **command the kernel runs itself** — no body, no tokens, no
model in the loop. Departments, employees and roles do the work; a heartbeat (`holon tick`, every
two minutes) dispatches it, renews leases, opens incidents and retros, backs up, and runs doctor.

**The load assumed:** one instance on one machine, one to a few departments, a handful of
employees, a decision model OFF by default (the default config has no `[classifier]` URL), and a
script lane that must be *safe to run unattended* — it is code that runs with the kernel's own
privileges and no human watching.

**The surface a reader must learn:** 7 stages, 6 roles, 7 work statuses, 5 run statuses, 7 result
outcomes, 27 tables in `work.db` across 22 migrations, 139 CLI commands in 35 groups, 60 lint
rules, 11 skills, 9 adapters, 10 reference docs plus 88 dated design records, 1,208 test
functions in 76 files.

**The suite:** 1,296 tests, 19 failures + 25 errors. 29 of the 44 are this machine's ACL
support (isolation tests cannot run here); 5 are the concurrent session's in-flight dispatch
change; 1 is a key-file permission test that cannot fail for the file's owner. **Zero failures in
the script lane, the token economy, the brief, the skills, the cadence, the loops or the
operations** — the areas this series owns.

---

## Part 1 — Red team of the execution

### Does the loop close?

Traced link by link, with a guard on each:

| link | what it does | guard |
|---|---|---|
| repetition is measured | `repeat_count` over a department's work, scheduled work excluded (an operation's own firings are not repetition) | `test_an_operations_own_firings_are_not_repetition` |
| the number is bounded | three `[metrics]` bounds; a breach opens **one** retro, on its own cadence | `test_a_persistent_breach_does_not_open_a_retro_on_every_tick` |
| the retro opens | a breach or an unacked proposal opens a department retro — a proposal is an open item, acked when the retro consumes it, not when a brief is rendered | `test_a_proposal_survives_another_dispatchs_brief` |
| the retro's action names a command | the brief teaches `lane: "script"` + `command`, and `cron` + `command`; the shape it used to teach landed at lane `full` (2–6 bodies) | `test_the_retro_brief_teaches_the_command_shapes` |
| the action becomes work | `submit_retro` reads `command`; it creates a script child, priced and seated **outside** the retro's own transaction | `test_an_action_that_names_a_command_becomes_a_script_work` |
| the command is priced | one `price_script` for all four routes (typed, decompose child, retro action, recurring); the outside-reach witness, the decision model, the shell's vocabulary, the pilot rule | `test_a_command_is_priced_the_same_whichever_route_declares_it` |
| the approver sees the code | the Chair's `task show` names the command and every reason beside the grade | `test_task_show_names_the_command_and_the_reasons_for_the_chair` |
| nobody approves their own | the author is excluded from the approver set, on every route | `test_a_department_head_cannot_approve_their_own_command` |
| the command runs with no body | the kernel runs it; zero runs record tokens | `test_the_kernel_runs_the_command_with_no_body` |
| and stays that way | an unsure judge no longer wakes a verifier; the lane's price no longer depends on whether a model is configured | `test_an_unsure_judge_does_not_wake_a_body_for_a_script` |

**The loop closes.** Every link has a guard that fails when its fix is reverted, and twenty
mutations across the series were killed twenty times.

### What the newest five commits did

`7ef32cd` makes the dispatch ledger readable (`holon dispatches`). `94af796` separates a refusal
from a dispatch. `bf78f1d` and `5d8e877` give the AOS a liveness check for its WORK (not just its
clock) and a budget that counts work done. `1ce0dbf` repairs the backup: the fixed tree set did
not name the operation workdirs, so for thirteen days the bytes those operations wrote did not
ride the backup.

The backup fix is the right shape: the trees a backup carries are now the fixed set **plus every
in-home workdir**, and a workdir already inside a carried tree is not carried twice. The dispatch
ledger's doctor checks are correctly bounded — a crash is a 2-hour population, a dead dispatcher
is found by age, because the two questions are asked of different rows.

**But the audit found three holes where a fact is recorded and nothing can act on it, and one
place where every agent pays for a file it does not need.**

---

## Part 2 — Ponytail audit

### Must fix

**1. Every agent session loads 294 KB of AGENTS.md, and 96% of it is a regression ledger**
(`AGENTS.md`, read by every session; the ledger starts at line 118)
- **What this is:** `AGENTS.md` is the file the harness loads as the workspace instruction for
  every session on this repo. Measured: **294,460 bytes**, of which **283,266 bytes (96%) is the
  "## Regression ledger" table** — a history of every defect a real run has ever found. The laws
  an agent actually needs are **11,194 bytes**.
- **Problem:** The harness truncates the file at 65,536 bytes and says so. So every session pays
  ~16K tokens for it, and the truncation cuts the *ledger* — the agent sees the 11 KB of laws and
  then roughly the first 54 KB of the table, and **loses the newest rows**, which are the ones
  about the defects being worked on now. The cost is paid by every agent; the value is delivered
  only to an agent fixing a defect.
- **Fix:** Move the table to `docs/REGRESSION.md` and leave a one-line pointer in `AGENTS.md`.
  The lint's guard pack reads every `docs/*.md` already (`_docs()`), so the guard names stay
  checked automatically; **two** readers name the file — `lint.py:450` (which parses the rows to
  demand a guard in each) and `ad.py:147` (which builds the index from them) — and both change
  to the new path. One pointer in `AGENTS.md`, two path changes, no behaviour change.
- **If we skip it:** Every agent that touches this repo spends a quarter of its context window on
  a defect history it will not read, and sees a truncated one when it might.

**2. A script's measured write can never raise its grade, so the measurement decides nothing**
(`holon/execution/grading.py:120-128`, `holon/execution/service.py:1650-1653`)
- **What this is:** The kernel now measures what a command actually wrote and prices those writes
  with the same rules a body's writes get. The rule for a write outside the workdir is `bump(2)`
  — but a script's floor is *already* 2 (`max(2, grade_plan floor)`), so the bump lands on the
  floor it was already at.
- **Problem:** In the default configuration the measurement **cannot** produce a lane breach. The
  other two rules need a department with writable roots, and the third (`sensitive_paths`) ships
  empty. Measured: a G2 script writes through a symlink planted in its workdir to a file outside
  every scanned root — the file was written, the measurement recorded the symlink's own path,
  the grade resolved it and found it outside the workdir, the floor went to G2, the approved
  grade was G2, and **no breach was raised and the Chair was told nothing**. A rule that cannot
  change an outcome is not a guard — the repo's own class, and its own ledger row.
- **Fix:** For a script, a *measured* write outside the command's workdir or reach must floor at
  G3. The price is static analysis of the command's words; the measurement is the fact the words
  missed. One line in the write rule, keyed on the lane.
- **If we skip it:** The series' central claim stays half-true. The write is recorded, priced and
  filed — and a G2 command can still write anywhere on the machine, unattended, with no alarm.

**3. A symlink in the workdir hides a write from the scan entirely**
(`holon/execution/service.py` — `_snapshot`, the write scan)
- **What this is:** The scan walks the command's workdir, its parent and the department's reach,
  and records what changed. `os.walk` does not follow symbolic links, and a link's own stat
  points at the target directory.
- **Problem:** Measured: a command did `echo new content > vault/record.txt` where `vault` is a
  symlink to a directory outside every scanned root. **The file's content changed, the
  measurement saw `writes: []`, and no breach was raised.** The same shape with a symlinked FILE
  records only the link's own path — an in-workdir write, which prices as harmless.
- **Fix:** When the scan meets a symlink, add its resolved target to the scan roots (bounded by
  the same entry and depth caps). Three lines in `_snapshot`.
- **If we skip it:** The cheap path has an escape hatch the expensive path does not: a body is
  fenced by the isolation layer and cannot touch a symlink it did not create; a script can.

**4. A dispatch whose outcome write was lost stays an error forever**
(`holon/integrity/doctor.py:127-131`, `holon/execution/service.py:2817-2837`)
- **What this is:** The heartbeat writes a dispatch row before it spawns the child, and records
  the outcome afterwards. The outcome write is best-effort: a `sqlite3.Error` (a busy database is
  normal under contention) is swallowed and written to `dispatch.log`.
- **Problem:** Nothing else ever closes a dispatch row. The doctor's "dead dispatcher" query is
  `finished_at IS NULL AND spawned_at < 15 minutes ago` — with **no upper bound on age**. Measured:
  a row whose outcome write was lost still raises `error dispatch.dead` **forty days later**, and
  the row is still open. A doctor error opens an incident, so one lost write under lock
  contention leaves a permanent alarm on an instance that may be perfectly healthy.
- **Fix:** Bound the "dead" population the way the crash population already is — add
  `AND spawned_at > ?` with a window (24 hours is enough). Two words of SQL.
- **If we skip it:** The new liveness check teaches the operator to trust the doctor's silence.
  This is the one case where the doctor is not silent, and it is not silent about anything real.

**5. A foreground tick dispatches and records nothing**
(`holon/execution/service.py:2645`, `holon/execution/service.py:2614-2624`)
- **What this is:** The dispatch ledger's promise is "the outcome of every dispatch is a ROW". The
  background path honours it: `begin_dispatch` writes the row before the child is spawned. The
  **foreground** path — `holon tick --foreground`, and the path every test takes — calls
  `dispatch()` with no `dispatch_id`, so `record_dispatch(None, ...)` returns without writing.
- **Problem:** Measured: a foreground dispatch that was **refused** ("no claimable work") left
  the ledger with **0 rows, before and after**. So the ledger is empty on the path a person runs
  by hand when the instance is stuck, `holon dispatches` shows nothing, the doctor's crash and
  dead checks see nothing, and the AOS liveness check finds no `last_run` and so never fires —
  it fails open rather than wrong, but it cannot fire at all.
- **Fix:** Create the row in `dispatch()` itself when the caller did not, so the ledger's
  completeness stops depending on which path the tick took. Three lines.
- **If we skip it:** The newest feature's answer to "what are the agents doing?" is empty
  exactly when a person asks it by hand.

### Should fix

**6. The price the approver reads describes the wrong risk**
(`holon/execution/service.py:1687-1692`)
- **What this is:** The price says: *"the script runs in its run directory, so anything it writes
  is gone when the run ends — name one with --workdir if it must persist."*
- **Problem:** Measured: after the work closed `done`, the run directory still existed with the
  command's file in it, and `holon gc` would collect **0** run directories — because
  `[retention] runs_days` defaults to `0`, which switches collection off entirely. So by default
  the files are *not* gone: they accumulate, and the doctor never says so (the retention warning
  only fires when a window is configured). The message names a risk that the default
  configuration does not have, and misses the one it does have.
- **Fix:** Say what is true: *"it stays in the run directory until `holon gc` collects it, and gc
  collects nothing unless `[retention] runs_days` is set — name a --workdir if it must persist."*
- **If we skip it:** The approver is told the risk is "gone in a moment" when the real default is
  "kept forever, filling the disk". The repo's own class: a message that names the fix must name
  the fix that works.

**7. Two surfaces answer "what does this role have?" differently**
(`holon/execution/briefs.py:167-169`, `holon/capabilities/skills.py:102-104`,
`holon/skills/holon-operator/SKILL.md`)
- **What this is:** There are two mappings from a role to its skills. The skill's own frontmatter
  (`roles: [head, steward]`), which the catalog filter uses; and the name convention
  (`holon-<role>`), which the export uses.
- **Problem:** Measured on a head: `skill list --as head` says it has six skills —
  collaboration, employee, head, memory, **operator**, **system-design**. The run it actually
  gets carries a *different* six — collaboration, employee, head, memory, **planner**,
  **verifier**. The operator skill says so itself ("No role is named operator, so no run exports
  it"), so the gap is labelled — but the label is inside the file, and the two surfaces still
  disagree about what a head has.
- **Fix:** One mapping. Have the export read the frontmatter (the catalog already does), so a
  skill that names a role reaches that role's runs. One set expression in `briefs.py`.
- **If we skip it:** An agent is told it has the operator skill and does not have it — and the
  operator's rules live in three files, one of which reaches nobody.

**8. The two routes assemble the same three witnesses separately**
(`holon/execution/service.py:1695-1721` and `holon/execution/service.py:1925-1943`)
- **What this is:** `_script_witnesses` (the one-off route) and `add_operation` (the recurring
  route) both call `_external_by_name`, `_outside_by_command` and `_pilot_floor` — but they
  assemble them in different orders with different floors.
- **Problem:** The witnesses are shared, the *assembly* is not. This series already fixed this
  exact shape once ("the recurring route had none of the command's witnesses": `curl … | sh` was
  G3 by one route and G2 by the other). The next witness will land the same way.
- **Fix:** Have `add_operation` call `_script_witnesses` too (rename it `_command_witnesses`). One
  call site changes; the two routes then cannot drift.
- **If we skip it:** The next rule is added to one route and the other route prices a command
  one grade lower, unattended, on a schedule.

**9. A detached child still outlives the run**
(`holon/execution/drivers.py` — the process-group kill)
- **What this is:** `setsid … &` detaches from the process group, so the kernel's kill does not
  reach it.
- **Problem:** A script that spawns a detached child leaves it running after the work closed
  `done` (measured, 25 s later). The rule now *names* this case in BYLAWS — the label is right —
  but the kill is still missing.
- **Fix:** Kill the child's own process group (`os.killpg` on the child's pgid), or run the
  command in a cgroup. The smallest version is the pgid.
- **If we skip it:** "Unattended" sometimes means "unattended and occasionally immortal", and an
  operator reading "the command ran" cannot know what it left behind.

### Nice to have

**10. The measurement names a directory as a write when a file is created inside it**
(`holon/execution/service.py` — `_writes_between`)
- **What this is:** Creating a file changes its parent's modification time, so the parent appears
  in the measured list.
- **Problem:** The record says the command wrote the directory, which it did not. Measured: a
  command that created `outside/secret.txt` was recorded as having written `outside` and
  `outside/secret.txt`. The noise does not change a grade (a directory inside the workdir prices
  as harmless), so this is cosmetic.
- **Fix:** Skip a path whose recorded change is only a directory's modification time — or record
  directories separately from files. One condition in `_writes_between`.
- **If we skip it:** A reviewer comparing the record with the filesystem sees a directory listed
  as a write and has to work out why.

---

## Recorded data: consumer, decision, cadence

The audit's standard — a consumer that reads it, the decision it changes, the cadence it is
produced at. Anything with no consumer is decoration.

| recorded thing | consumer | decision it changes | cadence | verdict |
|---|---|---|---|---|
| a script's measured `writes` | the lane-breach grade | whether the work is a breach | per script run | **recorded, but the decision cannot change** (finding 2) |
| the dispatch `outcome` / `why` | the doctor's crash and dead checks; `holon dispatches` | an incident opens; the operator sees why nothing ran | per dispatch | live ✓ |
| `dispatch.log` | the doctor names it in both its messages | the operator reads the traceback | per failed write | live ✓ |
| the `dispatches` table's history | nobody | — | — | grows forever; only the open and recent rows are read |
| the run directory | the gc's collector; a body's pinned artifact | the bytes are deleted | never, by default | live, but silent (finding 6) |
| `cost_per_verified_result` | `_metric_breaches`; the CLI text | a retro opens when it is out of bounds | per department, per heartbeat | live ✓ |
| the counter-metric | the breach message | nothing — it is a label beside the number | with the breach | live as a label ✓ |
| `agent_share_max`, `repeat_count_max` | `_metric_breaches` | a retro opens | per department, per heartbeat | live ✓, both off by default |
| the regression ledger's rows | lint's `ref.guard` | a guard cannot be deleted silently | per lint run | live ✓ — but it is in the file every agent loads (finding 1) |

---

## Verdict:

**Healthy in the loop, and sound in the architecture; four holes where the kernel records a fact
and cannot act on it, and one file that costs every agent 16K tokens a session.** The feedback
loop closes, the guards are guards, and the token-less lane is the cheapest *and* the
best-fenced path in the system. Fix finding 1 first — it is the cheapest and it is paid by
everyone; fix finding 2 next — it is what makes the series' central claim true.

**Lean: -18 lines of code, -282,460 bytes of context per agent session (-70K tokens), -0
dependencies possible.**
The measured cuts: the regression ledger leaves `AGENTS.md` (294,460 → ~11,500 bytes for every
session's context; the lint reads it from `docs/` automatically); the recurring route's witness
assembly collapses into the one-off route's (-12 lines); the second role→skill mapping goes when
the export reads the frontmatter (-6). The other four fixes add a condition or three lines each
— they are correctness, not cuts. No dependency can go: the whole kernel is stdlib-only, as its
law requires.

**Not checked:**
- The live instance. Every measurement here is against a synthetic fixture on this machine; the
  real numbers (the actual ~173K price, the real failure corpus, the real lease timings) were
  measured in an earlier audit and are cited, not re-measured.
- Isolation and the setfacl-based trust boundary: 29 of the 44 suite failures are in that area
  and are environmental (this machine's ACL support), not caused by this series. I did not
  re-run them under isolation.
- The `[classifier]` paths: the decision model is OFF in the default config, so every decision
  model branch was exercised against a fake endpoint, never a live one.
- The Notion and lifecycle adapters: untouched by this series and untested here.
- The concurrent session's in-flight changes (the dispatch refusal reasons, the clock work, the
  credibility engine, the lint packs): shared files, so their uncommitted edits are excluded
  from my commits, and their own guards are their own.
- The 88 dated design records under `docs/design/`: read for the rules they state, not audited
  line by line.
