# CONTEXT PACK — context-pack-2026-11-24-self-healing-graded-work

## READING CONTRACT

One message, one file: every input this round needs is below. Do not open repository files to re-read
what is already quoted here — that spends your tool calls and adds nothing.

- Cite by anchor: `# SECTION <NAME>` or `# FILE: <path> (lines a,b)`. A finding that rests on a figure
  must name its anchor and keep the figure's evidence class (`[LIVE]`, `[CERT]`, `[IN-SAMPLE]`,
  `[PRIOR]`, `[UNCONFIRMED]`). A figure with no anchor is an assumption: label it one.
- Lens families, where the pack carries them, are instruments, not vocabulary. Naming a lens earns
  nothing; the move the lens forces is the finding.
- If a number you need is absent, say which one and continue under a stated assumption. The report is
  judged on structure, arithmetic and falsifiers, not on filling gaps with plausible values.


# SECTION A-ASK

# FILE: research/audits/context-pack-2026-11-24-self-healing-graded-work/ASK.md (lines 1,25)

# ASK — the open decision

The subject is a single-user agentic OS (Holon) whose self-healing loop, grading, and breaker
mechanisms were audited on 2026-11-24. Four findings are proposed as must-fix. The operator has
settled the *direction* of each; what is open is whether the **diagnosis** is right and whether the
**prescribed fix** is the smallest one that holds.

The four:

1. **M1 — the self-healing loop routes to a department that cannot repair.** `healing.incident_dept`
   is `executive`; `ops` (chartered "keep machines and services running") is referenced by no
   mechanism. `executive` has three staff, none holding `steward`, and `steward` is what performs
   `repair`. Proposed: re-route to `ops` and staff it.
2. **M2 — the novelty counter measures a signal script-lane work cannot produce.**
   `verified_in_class` counts `kind='execute' AND verified=1`; script-lane work has no execute
   stage. Proposed: count succeeded script runs.
3. **M3 — fifty gates can never re-arm** because `[breaker] class_checks` is unset and the five
   existing `[checks.class]` entries are tree invariants, not repair probes. Proposed: one probe
   per gating class, `permission` first.
4. **M4 — 390 approvals sit above every employee ceiling** (all heads hold G1; grades minted are
   G2/G3). Proposed: fix M2, re-grade, then widen all nine heads to G2.

**What the reviewer is asked:** whether each diagnosis is *correct*, whether each fix is *sufficient*,
and — most of all — **what the four share that the audit did not name**. A single structural cause
producing four symptoms is the hypothesis; the audit asserts it and does not prove it.

# SECTION B-EVIDENCE

# FILE: research/audits/context-pack-2026-11-24-self-healing-graded-work/EVIDENCE.md (lines 1,54)

# EVIDENCE — measured on the live instance, 2026-11-24 ~03:00 IST

Every figure below is re-derivable: `sh measure.sh` in this round directory prints all of them.
Population is the live instance `HOLON_HOME=<instance root>`; basis is direct SQL against
`execution/runtime/work.db` unless marked `[LIVE]` (a running `holon doctor`).

## The four findings

| figure | value | source |
|---|---|---|
| approvals at grades nobody can sign | **390** (G2 283, G3 107) | `measure.sh` |
| — distinct parent works (double-count check) | **390** — not a double-count | `measure.sh` |
| — task class `improvement` | **319** of 390 | `measure.sh` |
| highest authority any employee holds | **G1** | `authority` table, max = 1 |
| employees holding `steward` | **8** — every department head except executive | `measure.sh` |
| executive's roster and roles | Ava `[head, planner]`, Uma `[researcher]`, Vik `[verifier]` | `measure.sh` |
| repair stages ready and unassigned | **28** (27 executive, 1 design-aesthetics) | `measure.sh` |
| `improvement` tasks done | **537** | `measure.sh` |
| `improvement` verified execute outputs | **0** | `measure.sh` |
| `improvement` execute outputs of any kind | **0** | `measure.sh` |
| `improvement` output kinds | `plan` 331, `research` 206 | `measure.sh` |
| gates with no `check_id` | **50** | `automation_gates` |
| run failure classes | `permission` 367, `command_error` 173, `no_output` 83, `missing_dependency` 23, `tools_refused` 11 | `runs` |

## Corrections already made during this audit

These were wrong when first written and are corrected here so the reviewer does not audit them.

| claim | was | is | cause |
|---|---|---|---|
| open incidents | 304 | **152** | counted work nodes *and* their child stages; both carry `task_class='incident'` |
| unstaffed stages | 10 | **28** | read `doctor --json`, which returns a 96-finding **sample**, not the total |
| `incident.guard` | ×10 | **×1,304** | same `--json` truncation |
| `graph.approval_stale` | ×10 | **×63** | same |
| `schedule.missed` | ×10 | **×75** | same |
| repair owner | "assign to eng" | **no `eng` department exists** | conflated the test fixture with the live instance |

## Other live state `[LIVE]`

- `incident.guard` **1,304** findings (incidents closed with no guard or waiver), against 3,328
  incidents ever closed.
- `graph.approval_stale` **63**; `schedule.missed` **75**; `graph.unstaffed` **28**.
- `holon-notion.service`: `failed (start-limit-hit)`, restart counter **10,340**; root cause
  `NotionError 404` on a data source not shared with the "LifeOS" integration. The dashboard has
  synced nothing for ~12 days.
- `code.dirty` (6 uncommitted changes live on next tick) and `isolation.broker_stale` (broker
  running a different tree) are both errors right now.
- Incident arrival vs closure, last 4 days: opened 32 / 50 / 34 / 84 / **248**; the loop closed 268
  on 2026-11-23, so it is keeping up on volume.

## Load assumption

One operator, one instance, a 2-minute heartbeat, ~30 employees across 11 departments, ~2,000 runs.
Not multi-tenant. Scale findings are judged against that.

# SECTION C-LAW-INTENT

# FILE: docs/INTENT.md (lines 1,100)

# Intent

Holon is an agentic operating system that runs as an organization: a self-healing,
self-evolving company of persistent AI employees, organized in departments under heads, led by a
CEO, governed by a charter and supervised by a human Chair. Every piece of work leaves the
company smarter than before. Knowledge accumulates in employees, departments and the company,
and the feedback loops between them produce intelligence no single agent has, which in turn
evolves the operating system itself.

It is **not** a task runner that hires anonymous contractor agents that do a job and vanish.
Contractors add nothing up. Employees do: they keep an identity, roles, a memory, a record,
colleagues and a manager.

## The organization

```
CHAIR (the human) — sets the charter, approves what it reserves, steers priorities
  └── CEO (executive office: strategy, audit, charter)
        ├── Head, department A — shapes and approves its work, staffs it, reviews it
        │     ├── employee (researcher, planner, executor, verifier, steward slots)
        │     └── employee  ←→  colleagues message each other and ask other departments for work
        └── Head, department B …
```

Every department, the executive included, is a copy of the same bylaws (docs/BYLAWS.md):
six roles, a profile of slots, a pipeline, tailored skills, and an autonomy policy.

## Every word is a mechanism

| Term | What it is | Mechanism |
|---|---|---|
| Chair | the human principal; final approver; owns the charter and the Chair key | `holon init`, `holon plan approve` |
| CEO | the head of the executive department; plans and approves company-level work | `execution.org.Org.ceo` |
| Department | mission, head, profile, memory scope `dept:<slug>` | `holon dept create` |
| Head | owns a department's outcomes: shapes work, approves within authority, staffs | `execution.work.Work.submit_shape` |
| Employee | persistent identity: roles, job description, manager, memory `emp:<id>`, record | `holon hr hire`, `holon emp card` |
| Role | one of six functions, each performing pipeline stages | `core.vocab.ROLE_STAGES` |
| Work | a node in the holarchy: a pipeline of stages and/or child work | `execution.work.Work.add_work` |
| Orchestration | the multi-agent loop above turning one outcome into claimed, leased, judged and learned work: decide, claim, dispatch, judge, consolidate | `execution.service.Kernel.dispatch`, `execution.work.Work.claim`, `execution.bylaws.stages_for` |
| Delegation | a plan's decomposition into child work in any department, with order | `execution.work.Work.decide` |
| Interaction | messages and cross-department requests that become work there | `holon msg send`, `holon msg request` |
| Review | an employee's record computed from evidence, not narrative | `holon hr review` |
| Earned authority | approval rights that grow with verified results and shrink on failures | `execution.org.Org.earned_authority_change` |
| Probation | a new hire's period, ended by a confirmation their head decides | `execution.service.Kernel.triggers` |
| Collective intelligence | lessons promoted from employees to departments to the company | `capabilities.memory.Memory.promote_recurring` |
| Self-healing | leases, retries, stale-plan detection, incident work when runs keep dying or failing | `holon tick` |
| Self-evolving | retros whose actions become work that changes skills, staffing and the bylaws | `execution.work.Work.submit_retro`, `execution.service.Kernel.apply_skill_changes` |
| Integrity | artifact rubric, live-state checks, and machine checks on every result | `holon lint`, `holon doctor`, `execution.service.Kernel.run_checks` |
| Lane | how work runs, cheapest first: a script the kernel runs, one fast session for operation work, or the full pipeline. The classifier picks it; with no decision model configured, one-off work lands in `full` | `execution.work.Work.fast_track`, `execution.service.Kernel.run_script` |
| Operation | a recurring job (a cron job) in the cheapest lane that does it reliably, approved once | `holon operation add`, `execution.work.Work.instantiate_recurring` |
| Rubric | what each result of a job is judged on, by a decision model before any verifier is spent | `execution.service.Kernel.judge` |
| Gold standard | the last verified result of the same job: shown to its executor and its judge | `execution.work.Work.gold_standard` |
| Playbook | a job's protocol and rubric as a versioned department skill, refined from its own evidence after verification | `capabilities.playbooks.read`, `holon playbook show` |
| Objective | an outcome pursued over time: decomposed into work and operations, reviewed against its key results until met | `holon objective add`, `execution.service.Kernel._objective_reviews` |
| Smoke check | a command proving the infrastructure a department runs on works; a critical failure stops its agents | `holon smoke`, `execution.service.Kernel.smoke_blocked` |
| Trust boundary | agents run as their own Unix user and reach the organization only through the broker | `execution.isolation.serve_broker`, `holon isolation plan` |
| Decision model | a fast classifier with calibrated probabilities for lane choice, judging, triage and routing | `capabilities.decisions.Decider`, `holon classify` |
| Scope fence | which memory scopes an employee writes directly: own emp:/dept:, a class their department performs, their own project scopes; steering kinds in shared scopes are consolidation-or-Chair-only | `holon memory add` (employee fence), `capabilities.memory.Memory.promote_recurring` |
| Joined recall | one deterministic answer fusing memory, episodes, skills, playbooks and verified results — the pull-mode counterpart of the context bundle | `holon recall`, `capabilities.skills.Library.search` |
| Lineage | an item's provenance graph: supersedes chain, derived-from sources, links | `holon memory show` |
| Law surface | the distribution's own law docs, served read-only to every agent (distilled copies stay checked by lint) | `holon law show`, `integrity.lint.pack_drift` |
| Knowledge base | a department's own records with a lifecycle and a history: one git repository the kernel writes, one commit per write, and its wake text in the bundle | `holon kb seed`, `holon kb run`, `capabilities.kb.wake_for_dept` |

## The feedback loops

| Loop | Sensor | Actuator (always work or memory) | Mechanism |
|---|---|---|---|
| Heal (minutes) | leases, driver exits, schedule failures | stage back on the board; incident work for IT | `holon tick` |
| Rework (per work) | verdicts, decisions | `execute#n` or `plan#n` with the feedback in its context | `execution.work.Work.verify` |
| Employee (per run) | every stage's learnings and decisions | memory; record; earned authority | `capabilities.memory.Memory.consolidate` |
| Department (on failure, and periodically) | rework, failures, colleagues' proposals, metrics | a retro whose actions become department work | `holon metrics` |
| Playbook (per job, after verified runs) | judgments per criterion, verifier failures, judge/verifier disagreements | refinement work that rewrites the protocol and rubric; the next version is judged | `execution.service.Kernel._playbook_refinements` |
| Objective (per cycle of its pool) | the pool's results against the key results | new work, new operations, refinement; closing the objective | `execution.service.Kernel._objective_reviews` |
| Company (on request) | department metrics, audit samples, promoted lessons | bylaws and charter changes, approved like any work | `holon audit samples` |

## Design laws

1. **Harness-agnostic.** Employees run on any harness; the kernel names none, and harnesses plug
   in through adapters that pass `holon adapter test`.
2. **Persistent identity, portable body.** Identity and memory belong to the organization, so an
   employee can change harness and keep its career.
3. **Every word is a mechanism** (the tables above, checked by `holon lint`). A term with no
   mechanism is deleted or marked planned.
4. **Authority is explicit and authenticated.** What the Chair, the CEO and each head may approve
   is data, enforced by the pipeline, and every CLI call is authenticated.
5. **Learning is measured, not narrated.** Promotion, reviews and retros use counted evidence,
   each metric paired with a counter-metric.
6. **The organization changes itself only through its own pipeline**, under the same approvals as
   any other work.
7. **Two stacks, never one system.** Holon is a *whole* organization, not a component of someone
   else's. It does not run, embed, extend or depend on any other agent runtime: the Chair's
   production venture runtime (its own scheduler, its own agent org, its own delivery channels) is
   a **separate program**. They use the same words — "departments", "operations", "employees",
   "ventures" — and that shared vocabulary is not shared infrastructure. **A finding about one is
   never evidence about the other**, a gap in Holon is Holon's to close, and Holon's work never
   waits on the other program's state. Where a document describes Holon as the operating system
   *for* another system's ventures, that is a **proposal awaiting a decision**, never a fact about
   what is running today. The scope statement and the A-side gap list sit in the operator's
   own overlay as `docs/design/` records kept outside every distribution, because the law above is
   the part every distribution carries.

# SECTION D-LAW-BREAKER

# FILE: docs/BYLAWS.md (lines 124,239)

## 6. `holon.toml` reference

| Section | Key | Default | Meaning |
|---|---|---|---|
| `[context]` | `budget_chars` | 24000 | size of a stage's context bundle |
| `[context]` | `recall_floor_chars` | 3600 | chars of the bundle budget reserved for cross-scope recall (KB-1): sections render in priority order and the recall family is not crowded out by large stage material |
| `[context]` | `unread_cap` | 3 | how many unread messages an employee's brief carries (M1, 2026-10-24): the section renders right after `Your role`, acks on render, and the rest is a count plus the `msg inbox` pointer; 0 turns the join off (and then it acks nothing) |
| `[planner]` | `enforce_read_only` | true | fail observe-stage runs that change the working directory |
| `[planner]` | `trust_harness_read_only` | false | skip that check for drivers declaring `read_only_enforced` |
| `[planner]` | `guard_ignore` | [] | paths (globs relative to the workdir, `dir/**` for a tree) that other processes write, which the read-only check skips; commits by another process never count |
| `[grading]` | `novelty_min_verified`, `default_proposed`, `sensitive_paths` | 3, 2, [] | grade floors (see the planner skill's grading reference) |
| `[autonomy]` | `mode` and the keys above; `[autonomy.dept.<slug>]` per department | supervised | §5 |
| `[dept.<slug>]` | `entrypoints`, `undeclared` | `{}` | what a department RUNS, the other half of its reach (`holon scope`). `entrypoints` maps a name to a script the department declares; `holon dept run <slug> <name>` executes it with the department's alignment context injected and refuses a path outside the department's `[scope.dept.<slug>]` roots -- a declaration is configuration, not a grant. `undeclared` marks an entry point the operator knows is still ad hoc. A department whose scripts are all undeclared is invisible to `holon dept entrypoints`, which is the point: the section is how a department becomes addressable rather than merely described |
| `[pipeline]` | `research`, `shape`, `retro` | auto | §3 |
| `[memory]` | `promotion_threshold` | 2 | colleagues who must learn a lesson before it is promoted |
| `[memory]` | `review_days` | 0 (off) | days a `fact` or an `open_question` may live before it is due for review (M-7); written into `items.review_by` at write time, and `0` leaves the field empty. A lesson or a decision is ratified when it is written and never decays. **Off by default** — the window is a judgment about how fast this organization's world moves, so the machinery ships and the Chair names the number |
| `[memory]` | `steering_slots` | 25 | the reachability budget: how many constraint/decision/preference items one brief's "follow these" section may carry (M-5). Selection is the only thing that increments `uses`, so ordering that section by popularity alone locks it: measured 2026-11-16, the 25th executive item had 150 uses against 268 steering items, and every item written after it was mute. The slots are spent in order — ratified, then task-relevant, then never-surfaced, then the incumbents |
| `[memory]` | `expire_days` | 0 (keep) | days before the heartbeat quarantines aged decaying memory items (`fact`, `open_question`) that are unpinned and have never been recalled. 0 = keep everything. Quarantine, never deletion: the item is superseded and `Memory.restore` lifts it. Ratified kinds (lesson, decision, constraint, preference) are never expired |
| `[memory]` | `novelty_slots` | 2 | of `steering_slots`, how many are reserved for items selection has never surfaced (M-5). This is the exploration term: without it any ranking that reads `uses` converges to a monoculture, and an item that was never surfaced is not evidence either way. Set to 0 to restore the pure-popularity ordering |
| `[memory]` | `steering_chars` | 6000 | characters the whole "Constraints, decisions, preferences" section may render (R1). `steering_slots` alone is not a budget: a live item renders at ~445 chars with its `mem:` provenance, so 25 slots is ~11,100 chars — 46% of a 24,000-char bundle — and reserving that size starved the plan, the knowledge bases and the gold standard while memory was truncated anyway. Ratified (pinned) items are exempt from the cap; `0` restores the slots-only behaviour |
| `[memory]` | `rules_enabled` | false | whether stage/path/playbook-scoped rules are appended to a brief's constraints (G5); off by default because it changes what every brief says |
| `[dream]` | `enabled` | false | whether the heartbeat runs the offline hindsight pass at all (0/false = off, the convention every ceiling uses) |
| `[dream]` | `auto_commit` | false | whether an approved-pass may commit without a reader; separate from `enabled` because an unattended write to memory is the thing the pass exists to avoid |
| `[dream]` | `limit` | 200 | most runs one pass will read, newest watermark first |
| `[dream]` | `lease_s` | 900 | how long a pass holds its scope. A pass that dies is reclaimed after this, so a crash costs one interval instead of the mechanism; it is about CONCURRENCY, not approval -- holding the scope while proposals wait on a reader would make the dream hostage to approval latency |
| `[healing]` | `incident_dept` | *(none)* | department that receives incident work, and the one excluded from smoke-incident routing; a value that names no department is a lint error (`config.name`), never a silent substitution. Empty means no spare -- every department is eligible, which is what the old default `"it"` accidentally did, because no department is called `it` |
| `[healing]` | `lease_expiries_for_incident` | 2 | expired runs of one stage before an incident opens |
| `[healing]` | `schedule_failures_for_incident` | 3 | consecutive schedule failures before an incident opens |
| `[healing]` | `doctor_every_min` | 30 | how often the heartbeat runs `holon doctor`; each failing check opens an incident (0 = never) |
| `[healing]` | `backup_every_h` | 24 | how often the heartbeat takes `holon backup` (0 = never); a failure opens an incident |
| `[healing]` | `backup_to` | `$HOLON_HOME/backups` | where scheduled backups go; point it at another disk or a synced mount, or a dead disk takes the backups too |
| `[healing]` | `keys_gc_every_h` | 0 | how often the heartbeat runs `holon keys gc` (0 = never). `holon keys gc` existed with no automatic caller, so the live instance accumulated 127 orphan Chair key files — one per scratch instance ever stood up — and nothing swept them. The sweep QUARANTINES to `keys.quarantine/` (never unlinks: a recovery is a `mv`, and a deleted key a live instance still uses would lock the Chair out), and it keeps what it cannot prove is dead. Off by default: a fresh install has no orphans and needs no sweep; the interval is the Chair's call |
| `[census]` | `config_backups_keep` | 3 | how many `holon.toml.*` backups to keep beside the live config when `holon census --scope instance --prune` runs. The live `holon.toml` is never a candidate. The instance root carried 15 of them on 2026-11-18, in two naming families, and no gate counted either |
| `[healing]` | `lint_every_min` | 30 | how often the heartbeat runs the rubric (`holon lint`) and opens one incident per failing RULE; 0 = off. The rubric was a gate someone remembered to run, not a sensor -- three defects sat in the tree while the heartbeat ran clean. Same cadence shape as `doctor_every_min` |
| `[healing]` | `dossier_per_tick` | 2 | how many automations the heartbeat gives a quality dossier on each tick; 0 = off (dossiers are only built when the Chair runs `holon lifecycle dossier`). A dossier is BUILT from the database -- measured writes, run history, the twice-run regression probe -- so it means nothing unless something keeps it current: measured live 2026-11-23, `dossier.build` and `Lifecycle.set_dossier` both existed and **0 of 125** automations had one, because the only caller was the manual command. Bounded per tick so a whole estate is covered over minutes rather than in one long stall. The sweep visits dossier-less rows, and -- since round 90 -- also rows that are attached but UNPROVED (`probed=0`), because the only producer of `probed=1` was `holon lifecycle dossier --probe`, which nothing calls: measured 2026-11-23, 125 dossiers and **0 proved**, so no automation could ever be flipped to production. A proved row and a retired one are the Chair's to refresh and are left alone |
| `[healing]` | `incident_repeat_threshold` | 3 | how many times ONE cause may open an incident before the recurrence itself becomes work: the next occurrence opens a `repair` in the department it keeps happening in, instead of another incident saying the same thing. 0 = off. This is the edge that turns an integrity finding into evolution work |
| `[healing]` | `promotion_successes` | 3 | how many **independent** successes a variation needs before it may be grafted **past the skill rung** of the promotion ladder (skill → playbook → bylaw → law). A success is a distinct experiment `work_id` with a complete, improving Assay, so three attempts of one work are one success and three works are three. The count is derived from the assays and never stored. Reaching it also needs `[cadence] evolution_retry_days`, which is off by default -- until an operator sets a retry window the gate refuses, honestly, for want of successes rather than for a structural reason |
| `[healing]` | `build_regression_samples`, `build_regression_drop` | 10, 0.25 | judgments a harness build needs (per department) before its pass rate counts, and the drop from the previous build that opens incident work; 0 turns the check off (H10) |
| `[retention]` | `runs_days` | 0 (keep) | days after a work closes before `holon gc` collects its run directories; a gold standard's or a judged run's `result.json` and `trajectory.json` are kept (H-14) |
| `[retention]` | `messages_days` | 0 (keep) | days before `holon gc` prunes old messages |
| `[retention]` | `dispatches_days` | 0 (keep) | days before `holon gc` prunes the dispatch ledger — the rows that say what every wake did and why it refused. **Off by default** (0). The window is a whole number of days, so **one day is the smallest it can express** — and one day covers the doctor's 2-hour crash window, so the liveness check never loses the evidence it reads |
| `[retention]` | `episodes_days` | 0 (keep) | days before `holon gc` prunes `episodes` — the rows behind "earlier runs of this work" (M-4). Off by default, like every window here: memory's own logs grew on every run with no collection policy, and at the measured rate that is ~1,500 rows a month |
| `[retention]` | `recall_log_days` | 0 (keep) | days before `holon gc` prunes `recall_log` — the recall sensor (M-2). Keep this long enough to see a stretch of zero-hit recalls; that stretch is the ranking defect's only symptom |
| `[retention]` | `context_log_days` | 0 (keep) | days before `holon gc` prunes `context_log` — one row per compiled bundle, carrying the sections kept and what was degraded |
| `[retention]` | `usage_log_days` | 0 (keep) | days before `holon gc` prunes `usage_log` — the item→reader edge written by migration 0007 (M-5's evidence, and the only thing that makes a ranking change measurable). Keep it at least as long as `context_log_days`: a reader edge whose query is gone explains nothing |
| `[retention]` | `backup_max_age_days` | 7 | `holon gc --apply` refuses without a backup newer than this; `--force` overrides |
| `[retention]` | `backup_keep` | 3 | backups kept past `gc --apply`; the heartbeat prunes the rest, so the newest three survive a failure run |
| `[pilot]` | `depts` | [] | pilot departments: anything the grade floor puts at G3 (outside reach) floors at G4 instead — the Chair approves each job, one by one; imported outside-reach operations also start disabled (I1) |
| `[secrets.dept.<slug>]` | `<ENV VAR>` = path | (none) | a department's secrets (G8): each key names an environment variable and points at a 0600 key file, resolved into the run's environment at claim — the value never lives in config; a key file that cannot be read refuses the run, never runs it with an empty string |
| `[intake.dept.<slug>]` | `grade_floor`, `task_classes` | G1, any | G4, the Chair-key-free external intake: a department's intake key may file work into **that department only**, at or below `grade_floor` (G0–G4) and only in the named `task_classes`. The key is issued by `holon intake key <dept>` and lives with the scanner; only its hash is stored. It can file and nothing else: it never approves, never decides, and reaches no other command |
| `[breaker]` | `class_checks.<failure_class>` | *(unset)* | the `[checks.class]` entry whose passing re-arms a gate for that failure class. `enter_probing` refuses a row with a blank `check_id`, and a gate a RUN failure creates has none, so without this every operational gate could only be cleared by `holon lifecycle release` — which makes R3's "a gate opens when a repair is verified, never because time passed" unreachable for the classes that actually gate (`permission`, `missing_dependency`, `invalid_configuration`, `tools_refused`, `command_error`). The name must resolve to a `[checks.class]` entry that EXISTS: the heartbeat runs it, and a name nothing runs would leave the gate un-re-armable again. An unset class binds nothing and keeps the Chair's release as the path |
| `[healing]` | `allow_unisolated_exec` | `false` | whether machine checks may run when the isolation boundary is **absent**. A `[checks]` command in an agent-authored workdir otherwise executes with the kernel's own privileges -- the escalation the trust boundary exists to prevent -- so the kernel refuses rather than degrading silently, and an operator who genuinely wants unisolated checks (a scratch home, a test fixture) says so here. The posture is also named by `doctor`, so a silent fallback cannot be what ships. Off by default, and the default holds |
| `[healing]` | `breaker_enabled` | `false` | whether the per-subject circuit breaker is live. It keys on the SUBJECT (`template:`/`work:`/`employee:`/`schedule:`) rather than on the work, because recurring work gets a new work id on every firing — measured live 2026-11-21, one template had 286 works and 151 failed runs while its schedule read `failure_streak=0`, so a breaker keyed on the work could never engage. Off by default because the heartbeat imports the working tree: a gate that starts refusing claims on upgrade is a gate nobody tested. Thresholds live in `vocab.BREAKER_THRESHOLDS` (law 5), not here |
| `[healing]` | `run_failures_for_incident` | 3 | runs of one stage that ended without a valid result before an incident opens; past it the stage waits 10 min before the next try, doubling per failure (at most a day) |
| `[cadence]` | `dept_retro_days` | 7 | how often a department retro may run over pending proposals |
| `[cadence]` | `dept_retro_min_proposals` | 1 | proposals needed before a department retro is due |
| `[metrics]` | `min_samples` | 5 | samples a rate needs before its bound counts |
| `[metrics]` | `verify_pass_rate_min`, `rework_rate_max`, `rejection_rate_max` | 0.5 each | a rate past its bound makes the department retro due (every `dept_retro_days`) without proposals, and the retro is told which; `_min = 0` / `_max = 1` turns a bound off. A rate's own maximum is 1.0, so `_max = 1` is off for a rate; `_max = 0` is the REAL bound "none allowed", not an off switch |
| `[metrics]` | `agent_share_max` | 1.0 (off) | the share of a department's work **in a body-waking lane**. The kernel does not know what a department is FOR: a department whose work is judgement work legitimately runs near 1.0, and a work that was proposed but never ran still counts. So the bound is **off by default** (`_max = 1` — a rate cannot exceed 1) and is the operator's dial; the metric is measured and shown either way |
| `[metrics]` | `cost_per_verified_result_max` | 0 (no cap) | the cost of one verified result: every run's cost in the window over the verified results. **Off by default** — the kernel does not know the price of a body run on this instance's model, so it cannot pick a ceiling for the operator. `0` is the repo's "no cap" value for a maximum, as in `[budget]`; set it to the price this organization will not exceed. Note the population: the numerator is every run (a full-lane work is three: plan, execute, verify) and the denominator is one verified result |
| `[metrics]` | `repeat_count_max` | 30 | how many times the department did its **single most frequent body-waking kind of job**. That repetition is the signal that the job is a command, not a judgement — the retro it opens is told the task class, so the steward can draft it (`holon bylaws draft`). An operation's own firings do not count: they share the operation's task class by construction, and the answer to an operation that fires all day is to move ITS lane to script |
| `[cadence]` | `dept_retro_breach_days` | 1 | days that must pass after a department retro before a **metric breach** may open another one. A breach opens a retro without waiting for the weekly `dept_retro_days` — a department out of bounds is reviewed within the day — but it is rate-limited on its own clock: a breach that persists would otherwise open a retro on every heartbeat, and a retro is work with a body behind it |
| `[cadence]` | `evolution_retry_days` | 0 (off) | days after a failed experiment before the Branch E intake may open another against the **same stated shortfall**. 0 = one experiment per shortfall, which is the default because a retry opens a body and the operator has not said a shortfall is worth three; setting it is what makes `promotion_successes` reachable. The intake also refuses while the department has a live `repair`/`retro`/`incident` work, so exploration happens where repair load is low |
| `[cadence]` | `evolution_intake_every_min` | 0 (off) | how often the Branch E intake reads its sources (a metric breach, a repeated manual workaround, a proposal a body routed to its steward, a stalled objective, a recurring incident cause), records them in the variation ledger, and opens an experiment where none is in flight. **0 = off, the only default in this table that is not on**: every other cadence here buys a reading, and this one buys bodies. The ledger, the Assay and the three retention gates work with it off -- set it once an operator has read a few assays and decided the spend is worth it how often the Branch E intake reads its sources (a metric breach, a repeated manual workaround, a proposal a body routed to its steward, a stalled objective, a recurring incident cause) and records them in the variation ledger. 0 = off. It is a cadence rather than a per-tick run because every source except the incident count costs a `metrics()` pass per department, and `_department_retros` already pays that every tick; the ledger stays readable at any time with `holon variation list`, so the cadence costs freshness and nothing else|
| `[cadence]` | `probation_days` | 14 | days before a new hire's confirmation goes to their head |
| `[budget]` | `unlimited` | `false` | **disarm every ceiling at once** (R3, 2026-11-21). The Chair's ruling was that nothing may be capped: the infrastructure can remain, but everything must be limitless and autonomous. `0` already means no cap for each ceiling, so an instance that declares nothing is already unlimited — but a real instance declares NUMBERS, and disarming it meant editing the global block AND every `[budget.dept.<slug>]` override. This one flag reaches all of them: `over_budget()` returns nothing and `max_script_spawns_per_tick` reads as 0, while every declared value is left in place so re-arming a single ceiling is still a value edit rather than a code change. Off by default, because a kernel upgrade must not silently disarm a ceiling the Chair set |
| `[budget]` | `max_running_per_dept` | 0 (no cap) | runs a department may have in flight; `[budget.dept.<slug>]` overrides |
| `[notify]` | `command` | "" (off) | run on each heartbeat that finds something new for the Chair; `{message}` is the text (an adapter fills this in, e.g. a chat CLI) |
| `[notify]` | `dropped_marker` | "" (off) | text the command prints when it had nowhere to deliver. Exit 0 is the contract's proof of delivery, but a command that treats "nothing is configured" as a successful no-op exits 0 having delivered nothing. Name that text here and the heartbeat records a failed send and retries the digest instead of advancing its cursor. |
| `[events]` | `cooldown_s` | 300 | an event operation (`operation add --on event:<pattern>`) fires at most once per this many seconds; the runtime that saw a matching event calls `holon operation fire` |
| `[chair]` | `channels` | [] | `<platform>:<user id>` refs whose channel messages are the Chair's (H8); a runtime that fronts a channel may run Chair commands only for one of these — the broker still forbids agents every Chair command |
| `[budget]` | `max_runs_per_dept_per_day` | 0 (no cap) | runs a department may START in 24 hours; its stages wait on the board beyond it. This is the runaway bound: a department in a failure loop cannot spin for ever |
| `[budget]` | `max_results_per_dept_per_day` | 0 (falls back to `max_runs_per_dept_per_day`) | runs a department may DELIVER in 24 hours — only runs that produced a result count. This is the budget of work, and it is separate from the attempt ceiling above because the two answer different questions. Measured live 2026-11-12: `oss-growth` had 5 runs and 0 results in 24h (4 crashed, 1 timed out) while its seven scheduled operations could not start, because the failures had spent the allowance the operations needed. A body that ran and REPORTED a failure did its job; a body that died produced nothing and must not be charged for work nobody received |
| `[budget]` | `results_cap_blocks` | `true` | whether the **results** ceiling stops work. `true` is the behaviour every instance had before the key existed. `false` keeps the ceiling as a thing to REPORT and takes it out of `over_budget()`, so a department that has delivered its allowance keeps working; the concurrency and attempt ceilings are unaffected either way, because those are runaway bounds and the results ceiling is not. Measured live 2026-11-16: `executive` sat at 12 of 12 delivered with **109 ready stages waiting**, and `community-loo` at 40 of 12 with 52 — two departments shut out of their own work by their own success |
| `[budget]` | `tokens_per_run` | 0 (no cap) | per-run token cap compiled into `policy.json` (H5); `[budget.dept.<slug>]` then `[budget.employee.<id>]` override, last wins. **It binds only where the driver declares a `usage_line`** — that regex is the only thing that records `tokens_in`/`tokens_out` on a run, and `drivers.execute` expects a harness that ran out of budget to be killed with the reason on stderr. On a driver with no `usage_line` nothing measures the tokens, so the cap cannot stop anything and this dial is advisory. Measured live 2026-11-16: 781 runs across the four drivers in use, **not one carrying a cost**, while the one adapter that does declare it was not in use. `holon lint` reports `adapters.usage_line` for any adapter that neither declares it nor says why not |
| `[budget]` | `cost_per_run` | 0.0 (no cap) | per-run cost cap in the invoice currency. Same overrides, and **a stronger precondition than `tokens_per_run`**: reporting *tokens* is not enough -- the harness must also print a cost figure (`total_cost_usd` or `cost` in its JSON summary) for the kernel to record. `usage_from_lines`, the per-call path a driver's `usage_line` takes, always yields `cost = None`, so a driver that reports tokens through a usage line still records no cost. Measured live 2026-11-16: `execute` and `verify` runs carry 218K and 474K tokens between them and **not one row in the table has a cost** -- the harnesses in use write `learnings`/`summary`/`proposals` in `result.json` and no cost field at all. Until one does, this dial cannot bind and is advisory |
| `[scope]` | `roots` | [] | paths every employee may work in beyond its work's workdir; `[scope.dept.<slug>]` adds a department's own (§8) |
| `[scope]` | `commands` | [] | extra shell commands every stage may use (a sandboxing harness grants them) |
| `[scope]` | `act_commands` | [] | extra commands for the execute stage only |
| `[checks]` | `commands` | [] | commands the kernel runs in the workdir after every execute; `[checks.dept.<slug>]` and `[checks.class.<task_class>]` add their own (§9) |
| `[checks]` | `timeout_s` | 600 | per check command |
| `[lanes]` | `fast` | true | allow the fast lane (§10); off sends all work through the full pipeline |
| `[lanes]` | `script_timeout_s` | 600 | how long the kernel lets a script operation run |
| `[lanes]` | `max_body_firings_per_day` | 4 | how many times a day an operation may fire before a body-waking lane is refused. A body on every firing is the most expensive mistake the system can make: a `*/5` job is 288 sessions a day. The bound is the arithmetic, not the classifier's opinion, so it holds whether or not a decision model is configured; `--why` is the escape |
| `[lanes]` | `external_p_max` | 0.5 | the decision model's probability that a job reaches outside the organization above which intake runs it full and an operation is floored at G3 |
| `[classifier]` | `url`, `model`, `key_file` | "" (off) | the decision endpoint, the model for choice and yes/no questions, and the 0600 file its key is read from (§10) |
| `[classifier]` | `noul_model` | "" | an optional cheaper yes/no-only model, used when every question is yes/no (the rubric judge) |
| `[classifier]` | `key_var` | "" | the variable name to read from a key file that holds MANY pairs, so an unrelated provider's token is not sent: the one named pair wins, and a single-pair file is taken as itself |
| `[classifier]` | `timeout_s` | 15 | per decision call; a timeout is "no opinion" and takes the safe default |
| `[classifier]` | `min_confidence` | 0.8 | below it, a lane or routing choice falls back to the safe default (full, or the executive) |
| `[classifier]` | `pass_p` | 0.85 | the probability every rubric criterion must reach for a result to close without a verifier |
| `[classifier]` | `pass_p_by_model` | {} | per-model thresholds, consulted instead of `pass_p` when the model that ANSWERED is a key here (exact id, or the stem if the id carries a tag). Two models' probabilities are not on one scale (the live instance pins pplx-flash-v13-q4 at 0.62 and d3-nano at 0.5) — so reusing the primary's bar moves every boundary on the day the fallback starts serving. Unknown model takes `pass_p`; a judge that raises closes no work, so an unresolvable threshold must not become a second outage |
| `[metrics]` | `rubric_agreement_min` | 0.8 | the share of rubric-passed results a sampled verifier also passes; below it the department retro is due |
| `[isolation]` | `agent_user` | "" (off) | the Unix user agents run as (§11); off, they run as the kernel's user and `holon doctor` warns |
| `[isolation]` | `broker`, `runner` | `@holon-broker-<instance>`, `@holon-runner-<instance>` | the abstract Unix socket names of the broker and the runner |
| `[isolation]` | `grants` | [] | trees the agent user may write beyond the departments' `[scope]` roots (workdirs, harness homes) |
| `[isolation]` | `reads` | [] | trees it may only read (beyond the kernel distribution and the drivers' binaries) |
| `[classifier]` | `fallback_url`, `fallback_model`, `fallback_key_file`, `fallback_timeout_s` | "", "", "", 330 | a second decision endpoint for decisions that can wait (the rubric judge, inside a dispatch), tried when the first fails; never on the Chair's terminal or the heartbeat |
| `[smoke]` | `checks` | [] | `[[smoke.checks]]` tables (`name`, `cmd`, `critical`, `timeout`, `reason`) for everyone; `[[smoke.dept.<slug>.checks]]`, or `[smoke.dept.<slug>] file` (a TOML file of `[[checks]]` kept with the department's code), per department (§13) |
| `[smoke]` | `every_min` | 30 | how long smoke results stay fresh; `holon doctor` re-runs them after that |
| `[smoke]` | `timeout_s` | 60 | per check, unless it sets `timeout` |
| `[playbooks]` | `refine_after` | 5 | runs on one playbook version before its refinement is due anyway (§12) |
| `[playbooks]` | `min_judged` | 2 | judged results a criterion needs before a low average makes refinement due |
| `[playbooks]` | `class_after` | 3 | verified results in a department's task class before its first playbook is written |
| `[objectives]` | `review_every_days` | 7 | an objective is reviewed when its pool finishes a cycle, and at least this often while anything moves |
| `[classes]` | `org`, `<dept slug>` | (any) | the task classes work may carry, organization-wide and per department; agents proposing work with another class breach the contract, `holon doctor` warns about open work outside it. Track records (novelty floors, earned authority, sampling) accrue per class, so a small shared taxonomy is what lets trust grow |

**Reading and changing it.** `holon config show` publishes every key above with its effective
value and whether `holon.toml` sets it or the kernel's default applies, plus the keys the file
carries that the kernel does not read (a typo, or a setting from another version).
`holon config set SECTION KEY VALUE` changes one: the value is typed by the value already in
force (so `budget_chars` cannot become a string), the file's comments and every other key survive,
and a change that would not parse is refused rather than written. Nested tables
(`[scope.dept.<slug>]`, `[budget.employee.<id>]`) are read but not set here: they travel with a
department's archive (`holon dept export`/`import`).


# SECTION E-AUDIT

# FILE: docs/design/2026-11-24-self-healing-and-graded-work-audit.md (lines 1,211)

---
status: proposed
date: 2026-11-24
description: "Post-grill audit: the self-healing loop is wired to a department that cannot repair, incidents are a role backlog rather than an authority one, the novelty counter measures a structurally impossible signal, and fifty gates can never re-arm. Ranked must/should/nice with a ponytail lean pass."
tags: [audit, ponytail, self-healing, incidents, breaker, grading, lean]
---

# Outline plan — the self-healing loop, graded work, and gate re-arm (2026-11-24)

**Provenance.** Produced after a `/grill-me` interview (21 questions, 19 settled) that set out to
decide eleven Chair rows and instead found the queue was not eleven decisions but one structural
fault with eleven symptoms. Every figure below was measured on the live instance at 2026-11-24
~03:00 IST (`holon doctor --json`, direct SQL against `work.db`, `git grep` over `holon/`).

**Load assumed.** One operator, one instance, a 2-minute heartbeat, ~30 employees across 11
departments, ~2,000 runs. Not a multi-tenant service. Scale findings are judged against that.

---

## 0. Corrections to claims made earlier in this work

Recorded first because two of them changed a decision the Chair had already taken.

| claim | was | is | why it matters |
|---|---|---|---|
| open incidents | 304 | **152** | my query counted work nodes *and* their child stages (both carry `task_class='incident'`). 152 nodes + 152 stages = 304. The Chair's Q23 answer ("re-home all open incidents to ops") stands, but on half the volume stated. |
| unstaffed stages | 10 | **28** | `doctor` truncates its own finding list ("18 more not shown"). The real count is 28. |
| repair owner | "assign to eng" | **no `eng` exists** | I conflated the test fixture (`tests/helpers.py` creates an `eng`) with the live instance. Live departments: career-pipeline, community-loo, design-aesthetics, executive, freelance-agency, opportunity-recon, ops, oss-growth, pioneer, platform-ops, tools. |
| `incident.guard` | ×10 | **×1,304** | I read `doctor --json`, which returns a 96-finding **sample**; the text surface reports true totals. Same error for `schedule.missed` (×10 → **×75**) and `graph.approval_stale` (×10 → **×63**). Any count taken from `--json` is a floor, not a total. |
| Q2 cost | "set five config keys" | **five probe scripts** | `class_checks.<class>` must name a `[checks.class]` entry *that exists*, because the heartbeat runs it. The five existing entries are tree invariants, not repair probes. |

The 390-approval figure is **not** a double-count: 390 approve-stage rows map to 390 distinct
parent works. It stands.

---

## 1. What the system does

A single-user agentic OS. `holon tick` runs every 2 minutes from a systemd timer and drives a
pipeline of `research → shape → plan → approve → execute → verify → retro` over work nodes.
`isolation.py` runs agent bodies as a separate Unix user behind a broker; `doctor.py` checks live
state; `grading.py` prices each plan's risk into a grade 0–4; `breaker.py` gates a subject after
repeated failure; `service.py` is the kernel that wires all of it.

---

## 2. Must fix

### M1 — the self-healing loop is wired to a department that cannot repair

**What this is.** `_incident()` (service.py:6463) opens every self-healing incident into
`healing.incident_dept`. Live value: **`executive`**. `grep -rn "'ops'"` across `service.py`,
`autonomy.py`, `org.py`, `doctor.py` and `holon/bylaws/*.toml` returns **nothing** — no mechanism
in the OS references the `ops` department at all, despite its charter being *"keep machines and
services running."*

**Problem, with the case.** `executive` has three employees: Ava (`head`, `planner`), Uma
(`researcher`), Vik (`verifier`). **None holds `steward`** — and `ROLE_STAGES` binds `retro` and
`repair` to `steward`. Every other department head has `["head", "steward"]`. So when the healing
loop opens an incident needing repair, it lands in a department structurally unable to perform it.
That is the mechanism behind all **28** unstaffed stages — every one of them `repair`, 27 in
executive and 1 in design-aesthetics — and behind the 152 open incidents.

**Fix.** Two edits, both Chair-ratified in interview: point `healing.incident_dept` at `ops`, and
staff `ops` with the roles its own charter already declares (lead = `head`+`steward`, maker =
`planner`+`executor`). Then re-home the open incidents (Q23: **152**, not 304).

**If we skip it.** Every future host-layer fault opens into a department that cannot close it. The
incident count grows without bound and the self-healing loop becomes a queue nobody drains — the
exact state that produced this audit.

### M2 — the novelty counter measures a signal script-lane work cannot produce

**What this is.** `grading.verified_in_class()` (grading.py:27) counts `outputs` with
`kind='execute' AND verified=1`. grading.py:201 raises the floor to G2 when that count is under
`novelty_min_verified` (3).

**Problem, with the case.** `improvement` — the contract's catch-all proposal class — has **537
`done` tasks and 0 verified execute outputs**. Its outputs are `plan` (331) and `research` (206).
Script-lane work has no execute stage, so the count is structurally, permanently zero. Every
script class is therefore "novel" forever, and 319 of the 390 stuck approvals are that one class.

**Fix.** Count a succeeded script run as a success too: `runs.status='succeeded'` joined on
`task_id` for the class. The script lane records outcomes; the counter just doesn't read them.

**If we skip it.** Every new script class is permanently G2, so the approval queue regrows at the
rate the organisation generates proposals. Widening authority alone would clear today's 390 and
refill tomorrow.

### M3 — fifty automation gates can never re-arm

**What this is.** `breaker.py` re-arms a gated subject when a named check passes. The mapping lives
in `[breaker] class_checks.<failure_class>` → a `[checks.class]` entry. Live: **UNSET**, so
`check_id` is NULL on all 50 gates and `enter_probing` refuses them; the only exit is a manual
`holon lifecycle release`.

**Problem, with the case.** `doctor breaker.unreleasable`: *"50 automation gate(s) have no bound
check … the only exit is `holon lifecycle release`."* The 50 are schedule/work/template subjects in
`operational`, `agent` and `efficacy` modes. Failure-class volume across runs: `permission` 367,
`command_error` 173, `no_output` 83, `missing_dependency` 23, `tools_refused` 11.

**Fix.** One probe script per gating class (a command that exits 0 only once that failure's repair
has held), then the binding. **`permission` first** — it is the dominant class, and one
probe-plus-binding proves the whole pattern end to end before multiplying effort.

**If we skip it.** Every gate stays a manual release, forever. The breaker's whole premise — *"a
gate opens when a repair is verified, never because time passed"* — is unreachable for the classes
that actually gate.

### M4 — 390 approvals sit above every employee's authority

**What this is.** `resolve_approver` walks HOD → CEO → Chair and picks the lowest ceiling that
covers the grade. All nine department heads hold `max_grade=1`; the grades being minted are G2
(283) and G3 (107).

**Problem, with the case.** Two floors stack: script-lane work floors at G2, and the novelty
surcharge (M2) adds another G2. The planner proposes G0 and the floor raises it. So routine
operational work — *"Read-only shell syntax check on the department's shell entry points"*,
*"Refresh the metrics ledger daily via a script-lane cron"* — arrives at G2, above every head, and
routes to the Chair. Measured growth: 339 → 387 → **390** in one day.

**Fix, in order.** (1) Fix M2 so the novelty surcharge stops firing on a structurally impossible
test. (2) **Re-grade the 283** against the fixed rule — some drop to their real floor with no
authority grant at all. (3) Then widen **all nine department heads to G2**, following the principle
already written into the authority table's own reason strings: *"the department head signs its own
grade-1 work."* (4) The 107 G3 rows — out-of-reach paths, external effects, pooled-unit writes —
stay with the Chair, delivered as a **weekly digest** rather than ad hoc.

**If we skip it.** The queue grows without bound and no code path can clear it. This is the single
largest driver of the "approvals are piling up and I can't see them" experience.

---

## 3. Should fix

### S1 — the dashboard has been dark for twelve days
`holon-notion.service` is `failed (start-limit-hit)` with a restart counter of **10,340**.
Root cause in the journal: `NotionError 404: Could not find data_source with ID
8a626a66-… Make sure the relevant pages and databases are shared with your integration "LifeOS"`.
The mirror crashes every pass, hits the restart limit, and stops. **Fix:** re-share the data source
with the integration, then restart. Until then `doctor`/`status` are the only surface — which is
precisely why a 390-row queue accumulated unseen.

### S2 — `incident.guard` ×**1,304**: incidents closed with nothing that re-checks them
Each names a work closed without a `guard` field or a waiver. A closed incident with no guard is a
fix nobody re-tests. **1,304** of them, against 3,328 incidents ever closed — so roughly two in
five closed incidents left nothing behind that would catch a regression. **Fix:** backfill guards or
waive, per incident; at this volume a bulk waiver with a reason is the honest first move.

### S3 — `graph.approval_stale` ×**63**: six-hour waits on the Chair
Each names an approval that waited 6+ hours. With M4 fixed these mostly disappear; the residue is
genuinely senior work.

### S4 — `schedule.missed` ×**75**: schedules that did not fire
Each names a schedule that missed its window. Worth reading as a set — 75 missed windows is either
a wake problem or a set of schedules nobody wants.

### S5 — `code.dirty` + `isolation.broker_stale` are both errors right now
Six uncommitted changes are live on the next tick, and the broker is running a different tree than
the one on disk. **Fix:** commit, restart the broker. (House rule: the operator commits; an agent
does not commit another session's in-flight files.)

### S6 — two departments are chartered but cannot perform any stage
`pioneer` and `ops` declare profiles demanding lead + maker + checker and nobody fills them.
`pioneer` has no work at all → **remove it** (Chair's call). `ops` has a live defect queued → staff
it (M1).

---

## 4. Nice to have

- **L1 — lean: `service.py` is 7,318 lines and `cli.py` is 5,104.** Not a defect by itself, but
  the kernel file is where every mechanism lands, and the audit above found three separate faults
  in it. A split by job (triggers / housekeeping / dispatch / grading-adjacent) would make the next
  audit cheaper. Do not split by line count.
- **L2 — `metrics.unpriced` ×9.** Every department's runs carry no cost, so
  `cost_per_verified_result` has no sample and its bound cannot fire. Either the harness reports
  usage or the driver does not; decide which and fix the seam, or silence the check honestly.
- **L3 — 190 operator-owned lint warnings** (117 `record.status`, 64 `scrub.home`,
  32 `record.topic`). A dated-records backlog, not kernel work.
- **L4 — `automation.mis-tiered` ×5.** Automations whose tier no longer matches their state.

---

## 5. Explicitly NOT gaps (accepted states — do not reopen)

1. **`audit.chain` stays red by design.** Event 1815 was attested by the Chair (event 3584);
   `doctor` deliberately keeps it an error and says the rows after the break are accepted.
2. **The full suite's 18 F / 8 E** are pre-existing or ordering artifacts; every suspect passes in
   isolation or fails identically without this work's changes.
3. **The `record.*` / `scrub.*` lint backlog** is the operator's, not the kernel's.
4. **N-2 (observe/act UID split)** — real, valuable, and deliberately **deferred** (Chair's call,
   Q19): isolation already reports `secrets=0` and dead dispatches 0, and a half-done change to the
   trust boundary is worse than none. It gets its own record when scheduled.

---

## 6. Recommended order

1. **M2** (novelty counter) — tests first; it is the root of M4 and cheap.
2. **M4** (re-grade, then widen heads to G2) — depends on M2.
3. **M1** (route incidents to `ops`, staff it, remove `pioneer`, re-home 152 incidents).
4. **M3** (`permission` probe first, then the rest).
5. **S1** (dashboard) — restores the visibility that made 1–4 invisible.
6. **S2/S3/S4**, then the nice-to-haves.

## 7. Exit criteria

Every must-fix row closed with a guard test and live evidence (`doctor` clean for its check), every
should-fix row either closed or re-assigned with a reason, and the `ops` department either staffed
and receiving incidents or removed with its charter retired.
