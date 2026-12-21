# Commands

Every command the distribution registers, generated from the registry (`holon help` prints
the same table; regenerate with `python3 -m holon.tools.commands`). A command that exists and
is not in this file fails `holon lint` — so this file can never drift from the code.

**Actor classes** (law 8): every command declares who may call it.

| Class | Who |
|---|---|
| `chair` | the Chair (a `--token`, or the Chair key on a trusted path) |
| `employee` | an employee, with their own key or a run token |
| `intake` | a department's intake key: it may file work into that department, nothing else |
| `any` | anyone holding any credential, plus the kernel calling itself |
| `kernel` | the heartbeat's own calls, never a person or an agent |

**Exit codes.** Every command answers with one of these. They were real and documented nowhere -- 13 commands branch on a non-zero an agent must act on, and exactly one said so in its help.

| Code | Means |
|---|---|
| `0` | ok |
| `1` | the command ran and failed: a lookup missed, a check found something, a write was refused by a rule. The message names which |
| `2` | the invocation was wrong -- a bad flag, a missing or malformed argument, an unknown command, or no home configured. Nothing ran; the usage text names the accepted form |
| `3` | nothing to do (`claim` when no stage is ready, `dispatch --prepare` when no body is free, `operation fire` when the schedule says skip). Not a failure |
| `4` | refused by the fence: a write under `--mode ro`, a command outside this principal's reach, an actor-class mismatch, a bad intake key. The message names the rule |

**Output.** Every command answers one JSON value on stdout under `--json` -- an object, or an array of rows -- and renders the same value as text without it, so parse `--json`. The one exception is `recall`, whose payload is prose. A usage error answers `{"error": "usage", "message": …}`; a refusal answers `{"error": "<Kind>", "message": …}`.

## getting started

*what the organization is, who works in it, and who you are to it.*

| Command | Actor | What it does |
|---|---|---|
| `holon org` | any | the org chart |
| `holon hr activate` `--reason` <employee> | hod | activate an employee in your own department |
| `holon hr authority` `--reason` `--class` `--force` <employee> <grade> | chair | set an employee's approval ceiling: the grade of plan they may sign off. The authority table is the approval system's only policy store — a head with no row reads as no authority, so every approval escalates past them to the CEO and the Chair. THE TABLE IS PER-CLASS and this command was wildcard-only: `Org.authority_of` reads a `task_class` row FIRST and falls back to `*`, so a per-class grant is the only way to say 'you may sign THIS KIND of plan' — and the help text described a policy store the command could not write per key. Measured live 2026-11-26: 19 grants, `*` plus `repair`/`improvement`/`automation` rows, and no `incident`, so ops' own infrastructure repair kept naming the Chair while its head held `* G2`. |
| `holon hr fire` `--reason` `--successor` <employee> | hod | retire an employee; memory passes to the successor |
| `holon hr hire` `--name` `--title` `--dept` `--jd` `--slot` `--roles` `--driver` `--reason` `--head` `--reports-to` `--task-classes` `--skills` `--max-concurrency` `--status` `--if-not-exists` | hod | hire an employee into a slot (or roles) of a department |
| `holon hr key` `--revoke` <employee> | chair | issue an employee key for pull-mode sessions (replaces any previous key) |
| `holon hr pause` `--reason` <employee> | hod | pause an employee in your own department (heads pause their people; the Chair pauses anyone, including heads) |
| `holon hr reassign` `--slot` `--roles` `--reason` <employee> | hod | change an employee's roles: the slots it now fills, or explicit roles |
| `holon hr reroute` | chair | re-derive the approver for every ready approval from the current authority table: after granting a grade, the plans already queued still name the old approver |
| `holon hr review` <employee> | any | an employee's record, computed from evidence |
| `holon hr set-concurrency` `--reason` <employee> <n> | chair | set how many runs an employee may hold at once (1-64; the claim path reads max_concurrency and treats 0/NULL as 1). Until now this existed only at hire time -- changing it meant a direct UPDATE on employees with no audit event |
| `holon hr set-driver` `--driver` `--reason` <employee> | chair | rebind an employee to another harness driver: they keep their record, authority and memory (see `holon drivers`) |
| `holon emp card` <employee> | any | the identity card a harness injects into an employee's system prompt |
| `holon emp list` `--dept` `--all` | any | employees |
| `holon emp show` <employee> | any | one employee |
| `holon intake key` `--floor` `--task-class` `--revoke` <dept> | chair | issue (or revoke) a department's intake key: the Chair-key-free external intake, scoped to one department, one grade floor and one set of task classes |
| `holon intake list` | chair | each department's intake key: its floor and its task classes, never the key itself |
| `holon whoami` | any | who you are authenticated as, and the run you are in |
| `holon chair-channels` | any | the Chair's channel refs ([chair] channels) — a runtime that fronts a channel runs Chair commands only for these identities (H8) |
| `holon drivers` | any | available harness drivers |

## the work graph

*work flows through a fixed pipeline; these move it.*

| Command | Actor | What it does |
|---|---|---|
| `holon task add` `--intent` `--acceptance` `--project` `--parent` `--after` `--dept` `--assign` `--priority` `--task-class` `--risk` `--workdir` `--due` `--max-attempts` `--lane` `--intake-key` <title> | intake | add work (a root, or nested under --parent). The Chair acts directly; an intake key (G4) files into its own department only, at its floor |
| `holon task answer` <task_id> <text> | chair | answer a planner's question |
| `holon task cancel` `--note` <task_id> | chair | cancel work and its open stages and children |
| `holon task delegate` `--to` `--intent` `--objective` `--process` `--risk` <title> | hod | delegate work to another shard (holding -> venture/service/plugin): the origin scope keeps a tracking stub and the target scope gets the executable child; the stub settles when the child finishes or escalates. Chair or a department head (hod) only |
| `holon task list` `--status` `--project` `--dept` `--assignee` `--stage` `--stages` `--limit` | any | work nodes (or stages with --stages) |
| `holon task replan` `--note` <task_id> | chair | queue a fresh plan stage |
| `holon task retry` <task_id> | chair | give failed work another execution attempt |
| `holon task script` `--intent` `--command` `--dept` `--workdir` `--task-class` `--risk` `--acceptance` `--process` `--write` <title> | employee | a one-off script work: the kernel runs the command, with no body and no tokens; the approver its grade names must approve it before it runs |
| `holon task show` <task_id> | any | one work node: its pipeline, outputs, children and conversation |
| `holon task supersede` `--note` <task_id> | chair | withdraw a finished result whose record no longer resolves (the remedy doctor's artifacts.dangling names: the work's history stays, its standing changes, its artifact pins are retired) |
| `holon task tree` <task_id> | any | the holarchy under a work node |
| `holon plan approve` `--note` `--recurring` <ref> | chair | approve a plan (approval, plan or work id) |
| `holon plan grade` `--note` <ref> <grade> | chair | regrade a pending plan (reroutes it) |
| `holon plan queue` `--approver` | any | plans awaiting approval |
| `holon plan reject` `--note` <ref> | chair | reject a plan with what must change |
| `holon plan show` <ref> | any | a plan awaiting (or past) approval: by approval, plan or work id |
| `holon approval close-moot` `--scope` `--max-age-days` `--apply` `--format` | any | dry-run by default: classify every starved approval wait into moot_terminal_parent / moot_stale_lint / moot_aged_routine / kept_for_chair / unknown. --apply (CHAIR ONLY) cancels the provably-moot rows with hash-chained moot:<category> events and writes the reversal manifest under var/reports/triage/ — kept_for_chair and unknown are NEVER touched |
| `holon approval expire-stale` `--older-than-hours` `--apply` | chair | expire DELEGATED approvals that have waited past --older-than-hours: the approve row is cancelled with a recorded reason and its work moves to needs_input for a fresh plan. Approvals waiting on the Chair are NEVER expired, and a claimed approval (a body is on it) is left alone. Dry run by default; --apply writes. The [graph] approval_stale_ttl_h sweep runs the same rule on a cadence |
| `holon approval reroute-legacy` `--scope` `--apply` `--format` | any | re-run the Sprint-4 approval router read-only over every starved approval wait (holding + venture/service shards) and bucket what each plan's approval SHOULD route to today: reroute_policy_auto / reroute_hod / reroute_ceo / stay_chair / unknown. Dry run by default and always writes the reversal manifest under var/reports/triage/; --apply (CHAIR ONLY) retargets READY approve stages — claimed approvals and works with no live approval are never touched |
| `holon approval triage` `--scope` `--write-manifest` `--format` | any | read-only triage of the approval.starvation backlog: classifies every needs_input approval wait across holding + venture/service shards into archive_stale_candidate / policy_eligible / chair_decision / unknown_needs_review. NEVER mutates task state; --write-manifest persists the full classification under var/reports/triage/ |
| `holon claim` `--as` `--stage` `--driver` `--task` | employee | claim the next ready stage you may do (exit 3 if none) |
| `holon submit` `--file` <run_id> | employee | hand in a run's result (result.json, or --file) |
| `holon run classify` | chair | classify the failed runs' logs and write the cause on their rows (the Command Center's run ledger reads it) |
| `holon run finish` `--exit` <run_id> | kernel | a supervisor hands a finished body in: salvage result.json, submit it, run the checks and the judge (CONTRACT §12) |
| `holon run heartbeat` <run_id> | employee | extend a run's lease on long work |
| `holon run log` `--tail` `--head` <run_id> | any | a run's own log, head and tail with the elision named: the read that answers 'what actually happened?' without leaving the kernel |
| `holon run show` <run_id> | any | a run and its stage |
| `holon run-script` <stage_id> | kernel | run a ready script-lane stage (the heartbeat spawns this) |
| `holon verify` `--note` <task_id> <verdict> | chair | verify a result yourself |
| `holon dispatch` `--as` `--stage` `--task` `--schedule` `--dispatch-id` `--prepare` `--runs-as-agent-user` | kernel | claim a stage for an employee and run its harness driver |
| `holon process report` `--scope` `--format` `--write` <process_id> | any | standardized process-level report for one PR-*/P-* process (read-only; --write persists JSON+Markdown under var/reports/processes/<scope>/) |
| `holon enter` `--altitude` `--dept` `--process` `--scope` `--budget` `--workdir` `--cwd` `--dry-run` `--print-brief` <driver> <extra> | any | launch a governed, logged interactive session in a harness driver (brief + policy.json + HOLON_* env + guardrail wall; spec lives in adapters/<driver>/driver.toml [interactive]) |
| `holon dispatches` `--limit` `--dept` | any | the dispatch ledger: what every dispatch did, and why it refused |
| `holon post-execute` <work_id> | kernel | run a handed-in result's machine checks and rubric judge (the heartbeat spawns this) |
| `holon audit attest` `--note` | chair | sign, with the Chair key, that the chain's break at seq N has been seen and the rows that follow are accepted (G2): the honest act for a chain that cannot be healed, recorded as a hash-chained event so it cannot be denied later |
| `holon audit judge` `--note` <ref> <verdict> | chair | re-judge a sampled approval |
| `holon audit receipt` `--work-id` `--run-id` `--verify` | any | emit or verify a deterministic, timing-excluded offline run receipt over the hash-chained audit trail |
| `holon audit samples` `--all` | any | employee approvals sampled for the Chair to re-judge |
| `holon audit truncate` `--through` `--force` `--note` | chair | withdraw the events past a break the Chair cannot accept (the destructive half of G2): refuses without --force, and the refusal is written into the trail before it is honoured |
| `holon audit walk` | any | walk the audit trail's hash chain and report EVERY break, not just the first: which event, why it fails, and whether the tail was rewritten (G2) |
| `holon merge-audit approve` `--note` <audit_id> | chair | accept a queued critical merge (the auditor's merge) |
| `holon merge-audit list` `--status` | chair | critical diffs waiting for an independent merge auditor before they may advance the integration branch |
| `holon merge-audit reject` `--note` <audit_id> | chair | reject a queued critical merge and fail its work |

## a system (department)

*a department is one holon: a mission, staff, reach and checks.*

| Command | Actor | What it does |
|---|---|---|
| `holon dept clear-head` `--reason` <dept> | chair | vacate a department's headship without closing the department |
| `holon dept create` `--name` `--mission` `--parent` `--profile` <slug> | chair | create a department from a bylaws profile |
| `holon dept entrypoints` <slug> | any | what a department RUNS, as declared in [dept.<slug>] -- the other half of a department beside its reach (`holon scope`). A department whose scripts are undeclared is invisible here, which is the point: `holon lint` fails on the gap |
| `holon dept export` `--to` <slug> | chair | write a department's archive: its profile, its people (never their keys), its reach, its checks, its secret PATHS, its operations and its knowledge bases (G12) |
| `holon dept import` <archive> | chair | create a department from an archive (G12). The archive's checksums are verified first: a tampered archive is refused, and nothing is created. Every operation lands unapproved: an import is not an approval |
| `holon dept list` | any | departments |
| `holon dept profile` `--reason` <slug> <profile> | chair | change a department's bylaws profile |
| `holon dept profiles` | any | available bylaws profiles |
| `holon dept remove` `--reason` `--force` <dept> | chair | retire a department and everything it owns. A CRITICAL deletion: it closes the department, its head and its staff, and it refuses when the department still holds live people, a head, open work or schedules -- pass --force only when the leftovers are intended. Chair-only: an agent under an autonomous workflow cannot remove a department on its own judgement, and the refusal names what would be lost |
| `holon dept report` `--format` `--write` <slug> | any | department rollup report: every process report + DeptQA findings for a dept/venture/service (read-only; --write persists under var/reports/processes/<scope>/) |
| `holon dept roles` <slug> | any | the department's role slots and who fills them |
| `holon dept run` `--reason` <slug> <name> <args> | employee | run a declared entry point of a department, with the department's alignment context injected. The script still obeys its own scope: this is an address for work the department already declares, not a grant to run anything |
| `holon dept set-head` `--reason` <dept> <employee> | chair | make an employee the head of a department (bylaws maps HOD to departments.head_id; without this verb a department that lost its head had no way back) |
| `holon topic bind` `--title` <chat_id> <topic_id> <employee> | chair | bind a forum topic to an employee: the kernel mints the mapping (AD-007) |
| `holon topic list` | any | every topic bound to an employee, newest first (what the adapter reads) |
| `holon topic unbind` <chat_id> <topic_id> | chair | remove a topic binding; the topic stops resolving to that employee |
| `holon venture import` `--dept` `--apply` <path> | chair | read a venture's four artifacts (_org.yaml, cron-jobs/, smoke.yaml, scripts/) and make them a department. A dry run unless --apply; every operation lands unapproved, because an import is not an approval |
| `holon workspace backup` `--apply` `--keep` `--min-free-pct` `--force` | chair | checkpoint sharded SQLite DBs under var/db/ into var/backups/<stamp>/ |
| `holon workspace init` `--name` `--no-git` | chair | initialize the multi-repo Hybrid Holding-Company skeleton under $HOLON_HOME |
| `holon workspace new-service` `--no-git` <slug> | chair | scaffold a new shared service repo under $HOLON_HOME/services/<slug>/ |
| `holon workspace new-venture` `--subscribe` `--no-git` <slug> | chair | scaffold a new isolated venture repo under $HOLON_HOME/ventures/<slug>/ |
| `holon workspace status` | any | show workspace layout mode, repos, and sharded SQLite DBs (read-only) |
| `holon workspace sync` `--apply` `--push` `--max-blob-mb` `--message` `--force` | chair | inspect or commit clean changes across all multi-repo workspace repos |
| `holon bylaws draft` `--charter` `--service` `--command` `--accepts` `--returns` `--note` `--args` `--health` `--pool-of` `--owner` <slug> | employee | propose a unit manifest from a capability your department keeps running ad hoc (A10): it lands in bylaws/drafts/ and changes nothing until the Chair promotes it |
| `holon bylaws emit` | chair | derive bylaws/registry.md from the synced units (U3): the unit tree, the services each offers, and the consumption graph |
| `holon bylaws promote` <slug> | chair | move a draft unit into bylaws/units/ after validation (A10): the ruling that makes a proposed capability part of the organization |
| `holon bylaws sync` | chair | regenerate the units tables from $HOLON_HOME/bylaws/units/*.toml (the only writer; refuses on a manifest that does not parse) |
| `holon scope` `--dept` | any | what each department's employees may reach beyond their work's workdir ([scope]) |
| `holon smoke` `--dept` `--cached` | chair | RUN the smoke checks: the infrastructure each department runs on ([smoke]); a critical failure blocks that department's agents. This re-runs them and writes the cache (~50s), so reach for it when you need a fresh reading -- `holon doctor` reports the same verdicts from the cache in under a second, and is the better answer to 'is this instance healthy' |

## operating the instance

| Command | Actor | What it does |
|---|---|---|
| `holon migrate` `--to` `--yes` | chair | apply pending schema migrations explicitly, snapshotting first |
| `holon backup` `--to` `--with-runs` `--allow-same-device` `--no-secrets` `--backup-mode` | chair | a consistent copy of this instance (databases, config, skills, bylaws, and the credential stores under secrets/ at 0700/0600 — age/gpg-encrypted when HOLON_BACKUP_SECRETS_RECIPIENT is set). Refuses a destination inside $HOLON_HOME or on the instance's own device — a same-disk copy does not survive the disk it protects; --allow-same-device overrides |
| `holon backup-r2` `--dry-run` `--status` `--restore-latest` `--tier` | any | off-device backup to Cloudflare R2's free tier (pure-stdlib SigV4; zero git duplication — SQLite snapshots + an ENCRYPTED secrets bundle + a manifest, capped at 8 GiB of the 10 GB tier). Credentials come from the environment or ~/.config/holon/r2.env (0600); secrets upload is REFUSED without an age/gpg recipient. Mutating runs are chair/kernel only |
| `holon restore` `--force` `--verify-only` <path> | chair | restore a backup into this instance (verifies its checksums first) |
| `holon doctor` `--cold-start` `--detail` | any | check the instance's live state: integrity, invariants, audit chain, security, and the operationalization backstops (schedule.unstaffed, schedule.workdir, schedule.nowake, artifacts.dangling). It REPORTS the smoke verdicts, so it answers 'is this instance healthy' without re-running them; `holon smoke` re-runs them (and writes the cache), which is worth its ~50s only when you need a fresh reading rather than the last one. Under `--mode ro` a `smoke.verdicts` finding names when they were measured |
| `holon lint` `--pack` `--scope` `--dept` `--strict` `--owner` | any | check the distribution and instance artifacts: schema, references, bindings, depth, redundancy, agnosticism, tables. With --scope/--dept, compile and run department lint for one repo (genome findings + checks.toml + ADR guards + live snapshot) |
| `holon admit` `--kind` `--command` `--cron` `--dept` `--smoke-cmd` `--timeout` `--skip-smoke` `--force-new` <path> | any | the universal pre-activation gate: run the admission battery on a script, plugin manifest, unit manifest, skill, automation, department or command before it may go active. Refusals carry a structured repair envelope (error_code, file:line, invariant, fix steps, copy-paste command) |
| `holon web auth-status` | any | report whether the Web Command Center lockscreen credential store is configured (never prints the secret or the password verifier) |
| `holon web rotate-jwt-secret` | chair | rotate the Web Command Center JWT signing secret (invalidates every outstanding lockscreen session cookie; the password is unchanged) |
| `holon web set-password` <password> | chair | set the Web Command Center lockscreen password (stored as a salted PBKDF2 verifier in $HOLON_HOME/web_auth.json, 0600; also rotates the JWT secret — every open browser session is signed out). With no PASSWORD argument the password is prompted for twice, hidden. |

## capabilities

| Command | Actor | What it does |
|---|---|---|
| `holon capability doctor` | any | [bylaws unit_services alias; prefer `holon cap list` for $HOLON_HOME/capabilities/] the capability layer's integrity check: every declared route that resolves, every pooled unit with a closed fence, and every first-party capability that nothing declares (the same finding lint reports, as a command a fleet can run) |
| `holon capability list` `--kind` `--function` `--utility` `--unit` `--owner` `--effect` `--dept` `--text` `--sort` | any | [bylaws unit_services alias; prefer `holon cap list` for $HOLON_HOME/capabilities/] search the capability registry: every route this organization owns, by kind, function, utility, owner, unit or free text. The dimension an agentic loop sorts on (holon capability list --function publish --utility core) |
| `holon capability show` <id> | any | [bylaws unit_services alias; prefer `holon cap list` for $HOLON_HOME/capabilities/] one capability in full: its route, its contract, its taxonomy, and the note that says which to prefer |
| `holon cap audit` `--days` | any | the daily infrastructure audit: which bricks were exercised, which look redundant, which are missing, and which nobody has used -- each with the decision it implies |
| `holon cap fetch` <unit> | any | a capability and everything it depends on: the unit, its services, and its transitive closure, each with its version and whether it is pooled by a department |
| `holon cap graduate` `--scan` `--emit` | chair | scan the instance for department capabilities that are general enough to graduate into the universal kernel, score them by real execution telemetry, scrub host paths, and queue clean proposals into `merge-audit list` (the single intake) |
| `holon cap graph` `--unit` `--format` | any | the capability graph: every unit, its services, and its consumes/pool edges (the registry as a graph rather than a directory) |
| `holon cap impact` <unit> | any | what a change to a capability touches: everything that transitively consumes it |
| `holon cap inspect` <name> | any | inspect one $HOLON_HOME/capabilities/<name>/ folder and its scripts |
| `holon cap integrity` `--unit` | any | the AD/RG coupling: every decision and regression record resolved to the check that falsifies it. Reports HOLDS / VIOLATED / UNBOUND / DRIFTED / PROSE / UNDECLARED, and the one number that matters -- how many records the system actually enforces |
| `holon cap invoke` `--arg` <name> <entrypoint> | employee | invoke a discovered script inside $HOLON_HOME/capabilities/<name>/ |
| `holon cap list` `--dept` | any | list capability folders under $HOLON_HOME/capabilities/ (optional --dept filter) |
| `holon cap store` <unit> | any | where a capability's data lives (its `store` sibling, beside the brick the manifest names) -- the one rule that makes a brick relocatable: code in the distribution, data in the instance |

## capabilities

| Command | Actor | What it does |
|---|---|---|
| `holon plugin add` <source> | chair | install a plugin from a directory carrying holon.plugin.toml |
| `holon plugin call` `--arg` <id> <action> | employee | invoke a declared action, script, or `health` on an installed plugin |
| `holon plugin check` | any | every installed plugin against its manifest's contract |
| `holon plugin consolidate` | chair | duplicate hooks across skills, units and automations, grouped |
| `holon plugin decompose` | chair | the plugins past the monolith thresholds, named for splitting |
| `holon plugin inspect` <id> | any | inspect one installed plugin's skills, scripts, hooks, and panes |
| `holon plugin list` | any | the plugins installed here, and what each one hooks |
| `holon plugin remove` `--keep` <id> | chair | remove a plugin; keep its directory rather than deleting it |
| `holon plugin upgrade` <id> <source> | chair | upgrade a plugin from a directory carrying holon.plugin.toml |

## knowledge

*what the organization has learned, and the rules it operates from.*

| Command | Actor | What it does |
|---|---|---|
| `holon kb blueprint check` <name> | employee | genome blueprint check on a draft or a catalog blueprint |
| `holon kb blueprint draft` `--base` <name> | employee | draft a blueprint from a base; it seeds nothing until the Chair promotes it |
| `holon kb blueprint promote` <name> | chair | promote a passing draft into the catalog: the Chair's ruling |
| `holon kb list` | any | the knowledge bases you can see |
| `holon kb run` <slug> <verb> <tokens> | any | one genome verb in a knowledge base: kb run SLUG VERB [ARGS...] |
| `holon kb seed` `--dept` <blueprint> <slug> | chair | create a knowledge base from a blueprint, bound to a department or to the organization |
| `holon memory add` `--as` `--scope` `--kind` `--content` `--provenance` `--confidence` `--pin` `--literal` | employee | add to institutional memory |
| `holon memory context` `--as` `--budget` <task_id> | any | preview the context bundle a stage would receive |
| `holon memory episodes` `--scope` `--limit` <query> | any | search past run digests for problems like this |
| `holon memory history` <item_id> | any | every version of an item, oldest first: who changed it and why |
| `holon memory migrate-to-v2` `--dry-run` `--apply` | chair | move memory.db to its canonical v2 shard (var/db/memory/memory.db) via an online .backup(), verified table-by-table; the legacy capabilities/memory/memory.db is NEVER deleted — it stays as the quarantine copy until you retire it. Dry run by default; --apply performs the copy |
| `holon memory pin` <item_id> | chair | pin an item (every run in its scope sees it) |
| `holon memory promote` `--to` <item_id> | chair | promote an item to a wider scope |
| `holon memory restore` <item_id> | chair | lift an EXPIRY quarantine: the undo for the heartbeat sweep |
| `holon memory retire` <item_id> | chair | retire an item |
| `holon memory revert` `--reason` <version_id> | chair | undo one recorded change: restores the content that version replaced |
| `holon memory review` `--limit` | chair | what memory is due for review: decaying items past their review date |
| `holon memory reword` `--content` `--reason` <item_id> | chair | rewrite an item's content: the clean path for a false-positive or stale wording; goes through the same secret door as a write |
| `holon memory rule` `--stage` `--path` `--playbook` `--priority` <item_id> | chair | scope an item to some briefs: --stage/--path/--playbook, repeatable |
| `holon memory rules` | any | scoped rules: which briefs each one reaches |
| `holon memory search` `--scope` `--limit` <query> | any | search institutional memory |
| `holon memory show` <item_id> | any | an item: its content, weight, and its provenance graph |
| `holon memory state` `--summary` `--focus` `--next` <scope> | chair | read or set a project's checkpoint |
| `holon memory unpin` <item_id> | chair | unpin an item |
| `holon dream approve` `--mutation` <run_id> | chair | commit one proposal, or every proposal in a pass |
| `holon dream reject` `--mutation` <run_id> | chair | refuse one proposal, or every proposal in a pass |
| `holon dream report` <run_id> | any | one dream pass: what it read and what it proposed |
| `holon dream revert` <run_id> | chair | undo a committed pass: retire the items it created |
| `holon dream run` `--auto-commit` `--limit` | chair | an offline hindsight pass over runs nobody re-read |
| `holon recall` `--limit` `--dept` <question> | any | one joined answer from the organization's knowledge: memory, episodes, skills, playbooks. Answers a markdown STRING -- a `markdown` key holding the whole answer as prose, not rows -- the one command whose payload is prose, because the answer is prose; every other --json command returns an object or an array of rows |
| `holon law show` <doc> | any | the distribution's law docs (read-only): intent, bylaws, contract |
| `holon ad find` <query> | any | search the organization's findings, decisions and design records by topic |
| `holon ad index` | chair | rebuild the architecture index from the corpus (the ledger, the design records, the decisions): refuses to complete while a ledger row names a test the suite does not carry |
| `holon ad show` <id> | any | one finding, decision or design record by id |
| `holon playbook list` `--dept` | any | playbooks: each operation's and task class's protocol and rubric, with its version |
| `holon playbook show` `--dept` <name> | any | a playbook: its protocol, rubric, and the evidence its next refinement will read |
| `holon graph check-adr` `--path` `--fix` | any | check ADR frontmatter casing drift and waiver hygiene (read-only unless --fix) |
| `holon graph critical-path` `--venture` `--all` `--format` | any | longest dependency chain across the federated objective DAG (read-only) |
| `holon graph dag` `--venture` `--all` `--format` | any | cross-repo DAG view: cycles, depth, critical path, bottlenecks, frontier, attainment (read-only) |
| `holon graph decompose` `--id` `--title` `--model` `--priority` `--weight` `--dry-run` <repo> | hod | scaffold a draft child objective under a parent OB (always state=draft) |
| `holon graph impact` `--venture` `--all` `--format` <id> | any | reverse-BFS blast radius of a node change across the federated DAG (read-only) |
| `holon graph probe` `--scope` `--apply` `--record` `--dry-run` `--include-paused` | any | evaluate live KPI-* probes (dry-run by default; --record appends telemetry, --apply also rewrites probe frontmatter) |
| `holon graph qa` `--venture` `--all` `--format` | any | generate deterministic QA Audit & Process-Level Report (read-only) |
| `holon graph scaffold-objective` `--venture` `--title` `--level` `--horizon` `--dry-run` | hod | scaffold a new draft SMART objective markdown file (never auto-approved) |
| `holon graph tree` `--venture` `--all` | any | render the holding/venture objective hierarchy (IN/OB -> P -> {AD, G, KPI, RK}) read-only |
| `holon graph validate` `--venture` `--all` `--format` `--strict` | any | validate SMART objectives, processes, ADRs, guards, and orphan scripts (read-only) |

## skills

*the standard skills library: list, read, tailor, extend and export.*

| Command | Actor | What it does |
|---|---|---|
| `holon skill audit` | any | the distillation queue: skills tailored in more than one department, and whether the organization layer already carries them (the redundancy `cap audit` cannot see) |
| `holon skill check` `--dept` | any | validate every skill (frontmatter, links, roles) |
| `holon skill evidence` `--dept` <name> | any | what the runs that loaded a skill show: runs, verify failures, rework |
| `holon skill export` `--to` `--name` `--dept` | chair | write resolved, rendered skills to a directory a harness loads skills from |
| `holon skill fork` `--file` `--dept` <name> | chair | copy a skill (or one file) into the instance or --dept layer to tailor it |
| `holon skill invoke` `--as` `--dept` <name> <file> | any | render a skill for an employee and record the use |
| `holon skill list` `--as` `--dept` `--role` | any | skills available (an employee's own with --as) |
| `holon skill new` `--kind` `--description` `--roles` `--dept` <name> | chair | scaffold a new skill in the instance (or --dept) layer |
| `holon skill path` `--as` `--dept` <name> <file> | any | where a skill file resolves |
| `holon skill promote` `--dept` `--force` <name> | chair | distill a department's own skill into the organization layer, where every department resolves it (the upward half of `skill fork`) |
| `holon skill show` `--as` `--dept` <name> <file> | any | print a skill file |

## recurring work and objectives

*work that repeats on a clock, and work that owns an outcome.*

| Command | Actor | What it does |
|---|---|---|
| `holon schedule add` `--as` `--kind` `--cron` `--stage` `--plan` | chair | when an employee wakes (wake) or a recurring plan fires (recurring): a wake schedule is what dispatches a body at all |
| `holon schedule command` `--command` `--workdir` <schedule_id> | chair | repoint a schedule's command: the fix `schedule.dead` tells you to make, which no verb could make — the command lives in the approved plan's output body, so a script that moved left the clock firing at a path that no longer exists |
| `holon schedule cron` <schedule_id> <cron> | chair | move a schedule's clock (5-field cron, UTC): recomputes the next fire from now. A schedule whose clock was wrong had no way to be corrected — the cron was fixed at insert, so the only fix was to disable and re-create the schedule, losing its history |
| `holon schedule disable` `--reason` <schedule_id> | chair | disable a schedule |
| `holon schedule enable` `--force` <schedule_id> | chair | enable a schedule (refuses an unstaffed lane unless --force; the refusal names the hire that works in that department's charter) |
| `holon schedule list` | any | schedules |
| `holon schedule show` `--dispatches` <schedule_id> | any | one HOLON SCHEDULE in full -- its row, its next fire, its last fire, and the last outcomes it produced: the single-target read that 'why didn't my job run?' needs. Restricted to Holon's own schedule table; `holon automation show` covers adopted systemd and timer units too, for the same ref |
| `holon operation add` `--intent` `--dept` `--cron` `--on` `--lane` `--command` `--entrypoint` `--steps` `--rubric` `--why` `--deliver` `--workdir` `--task-class` `--risk` `--project` <title> | chair | a recurring job, in the cheapest lane that does it reliably (script, fast, full); the classifier enforces the lane, and with no decision model configured the lane is full and the approver reads why; the operation goes to its approver |
| `holon operation fire` `--payload` `--payload-file` <schedule_id> | kernel | fire an event operation: the runtime that saw a matching event calls this (once per cooldown, with the payload on the work) |
| `holon operation import` `--dept` `--apply` <files> | chair | propose operations from legacy cron-job protocols (cron-jobs/*.md); a dry run unless --apply |
| `holon operation list` | any | operations: lane, schedule, firings and outcomes |
| `holon automation adopt` `--backend` `--unit` `--purpose` `--dept` `--owner` `--cadence` `--health` | chair | record a foreign automation (a systemd timer or a crontab entry) so the registry can see it, report on it, and disable it — it keeps its own clock |
| `holon automation classify` `--disposition` `--reason` <ref> | chair | set an adopted automation's TRUST-PLANE disposition — the two-plane law's recorded decision about which side of the isolation boundary owns the job. permanent-systemd: it needs the operator's credentials, channel ingress or git/keyring access and must never be internalized; permanent-watchdog: the N-1 survivor outside holon.service by design; internalize-candidate: agent-safe, the internalize preflight still guards the attempt. --reason is required: the credential argument, recorded once, is what stops the next session re-deriving it |
| `holon automation internalize` `--all` `--dry-run` `--approve` `--cron` `--command` `--systemd-dir` <name> | chair | convert an adopted foreign automation (a systemd-user / systemd-system / crontab entry) into a NATIVE operation + a declarative entrypoint in $HOLON_HOME, and disable the redundant host entry. The native schedule starts on approval. Plugin-tier rows are never touched. For systemd timers the OnCalendar=/OnUnitActiveSec= is translated to cron and ExecStart= becomes the command; --cron/--command override what cannot be translated, and ExecStartPre=/EnvironmentFile=/systemctl guards are named as warnings. Rows classified permanent-systemd/permanent-watchdog are refused by name, and the credential preflight refuses a unit whose declared inputs sit outside the agent user's reach. --dry-run prints the plan and changes nothing |
| `holon automation list` `--tier` `--dept` `--state` | any | every automation on this machine, one row each, the native and the adopted tiers sorted together — the one call that answers 'what runs here?' |
| `holon automation reconcile` | chair | observe every adopted unit and write what was seen: the only writer of last_seen, because an agent cannot run systemctl and the registry must not claim what it has not looked at |
| `holon automation retire` <ref> | chair | remove an adopted row: the inverse `adopt` never had, so a mistaken adoption was permanent and only a hand edit of the store could undo it |
| `holon automation scan` | chair | every foreign unit this machine has, registered or not: a dry run, because a purpose is a human's sentence |
| `holon automation show` <ref> | any | one AUTOMATION in full, native or adopted: every row the estate records -- Holon schedules AND adopted systemd/timer units -- with its clock, its last outcomes, its event tail and where its log is read from. Use this when the thing that runs may not be a Holon schedule at all; `holon schedule show` is the same read restricted to Holon's own table, and takes the same ref |
| `holon automation unadopt` `--reason` `--apply` <ref> | chair | detach an adopted automation from the registry WITHOUT touching the host's systemd/cron unit (for pure host-OS or personal-hardware jobs this estate should not govern). Refuses plugin-tier rows; a native schedule is disabled with `holon schedule disable`. Dry run by default; --apply removes the registry row |
| `holon objective add` `--intent` `--dept` `--key-result` `--project` `--workdir` <title> | chair | an objective: decomposed into work and operations, reviewed against its key results until they are met |
| `holon objective show` <objective_id> | any | an objective's dashboard: key results, its work, its operations and their playbooks |
| `holon lifecycle adopt` `--apply` `--then-testing` `--prune-orphans` | chair | declare every automation the kernel runs that has no lifecycle row, and report the rows whose subject no longer exists. Dry-run unless --apply: declaring starts an automation at proposed, and a proposed automation does not fire |
| `holon lifecycle dedup` `--apply` | any | automations that are the same job twice: reports the redundant extras and, with --apply, retires them (Chair only). The ambiguous same-purpose case is reported and never auto-retired |
| `holon lifecycle dossier` `--probe` `--runs` `--timeout` <ref> | any | one automation's quality dossier: what it actually wrote (measured), its runs by failure class, and how long it ran the last --run |
| `holon lifecycle gates` | any | every automation the breaker is holding back, with the mode and the reason -- a refusal nothing explains is the failure this surface exists to prevent |
| `holon lifecycle list` | any | every automation and its lifecycle state (proposed, testing, production, retired) and whether its quality dossier is proved -- a TESTING row with a proved dossier is one the Chair may flip |
| `holon lifecycle promote` `--kind` `--dossier` <ref> | chair | flip an automation from testing to production: grant it full autonomy (Chair only) |
| `holon lifecycle release` `--stage` `--orphan-gates` <ref> | chair | release a gated automation to ONE probe run: it runs once, and a failure re-locks it. --orphan-gates bulk-releases every gate that names no check (the unreleasable legacy backlog) |
| `holon lifecycle retire` `--kind` `--why` <ref> | chair | take an automation out of service, with a reason |
| `holon lifecycle show` <ref> | any | one automation's lifecycle row, including its dossier and its note |
| `holon lifecycle testing` `--kind` <ref> | chair | declare an automation, or move it back to testing (which withdraws autonomy) |
| `holon service disable` <service_id> | chair | disable a discovered service (writes enabled=false; the daemon stops supervising it on its next discovery — the child is NOT killed, drain it via restart of holon.service) |
| `holon service enable` <service_id> | chair | enable a discovered service (writes enabled=true into config/services.toml) |
| `holon service gc-stale` `--apply` `--format` | chair | flag adopted_automations rows whose host unit/crontab line no longer exists (dry-run unless --apply; never deletes rows — `unadopt` stays the door) |
| `holon service list` | any | list every discovered service.toml child + its live supervised state (read-only) |
| `holon service restart` <service_id> | chair | ask the running supervisor to restart a child now (request file; next poll honours it) |
| `holon service status` `--json-full` <service_id> | any | one service's full state, or all when no id is given (read-only) |

## the two drives' ledger

| Command | Actor | What it does |
|---|---|---|
| `holon manifest declare` `--carrier` `--owner` `--consumer` `--surface` `--fitness` <class_name> | chair | declare an artifact class (Branch E's move): the birth creates Agape's surveillance for it |
| `holon manifest list` `--owed` | any | the record manifest: one row per artifact class, and what each is owed |
| `holon manifest review` `--limit` | chair | what the manifest is still owed: classes with no expiry condition |
| `holon manifest set-expiry` `--condition` <class_name> | chair | Branch I's move: the condition under which this class is retired (blank to withdraw it and return the class to Branch I's queue) |
| `holon manifest set-supersedes` `--replaces` <class_name> | chair | Branch I's other move: the class this one replaces (blank to withdraw the supersession) |
| `holon census` `--scope` `--check` `--prune` | any | the tree and the instance read as CLASSES, with what each holds |
| `holon variation assay` `--metric` `--days` <id> | any | measure fitness before and after one variation (the Assay) |
| `holon variation list` `--shortfall` `--state` `--limit` | any | Branch E's ledger: stated shortfalls, and what was tried against them |
| `holon variation promote` `--revert` <id> <rung> | chair | graft a retained variation onto the ladder (gates: N successes past a skill, and a reversal) |
| `holon variation reading` `--limit` | any | what the ledger holds and what the intake could not read (the sensor's own failure modes) |
| `holon variation retain` `--class` `--carrier` `--consumer` `--owner` `--surface` <id> | chair | retain a variation (gate: nothing is retained without a complete assay) |
| `holon variation retire` `--why` <key> | chair | retire a stated shortfall: its breach is fixed, so it is no longer exploration debt |
| `holon variation revert` <id> | chair | undo a graft, using the reversal it recorded |

## the Chair's surface

| Command | Actor | What it does |
|---|---|---|
| `holon digest` `--all` | chair | what needs the Chair now, as structured rows: one per item, with the kind (decision/question/incident/notice), the id and the verb that resolves it. A channel renders these; it does not have to parse prose |
| `holon chair-check` <identity> | chair | is this channel identity the Chair? the seam an inbound channel adapter resolves a sender through (H8) |
| `holon window` `--hours` | any | what happened while nobody was watching: silent failures and human interventions over a window, with the refusals that explain themselves |
| `holon ux act` `--note` `--confirm` `--apply` `--force` `--stage` `--older-than-hours` `--class` <verb> <target> <text> | chair | the audited command router: one verb per canonical action, resolved by the surface and executed through the kernel's own methods. Verbs: plan-approve, plan-reject (--note), task-answer <text>, task-cancel, task-retry, task-replan, msg-reply <text>, msg-ack, schedule-enable, schedule-disable, breaker-release [--stage], triage (batch incident causes; dry-run unless --apply). Destructive/batch verbs need --confirm. |
| `holon ux dept-scorecard` `--dept` `--days` | any | per-department outcomes over a window: works by status, failure rate, run token/cost summary (unpriced runs named, never read as free), routine/schedule health, objectives and pooled genome units |
| `holon ux evolution` `--days` | any | autonomous ROI over a window: auto-heals by class, policy-decided approvals, efficiency upgrades/verdicts/rollbacks, schedule backoffs, stagnation findings and graduations |
| `holon ux inbox` | any | the unified decision & attention queue: pending approvals, needs_input questions, unacked chair messages (dm/proposal/question/request), cause-grouped open incidents, stagnation findings and merge audits — every item carries its resolve_verb and id |
| `holon ux pulse` `--fresh-doctor` | any | the reconciled operator pulse: the needs-you breakdown (approvals, questions, unacked chair messages, criticals), daemon/tick/notify health, and a TTL-cached doctor summary ([ux] doctor_cache_ttl_s) |
| `holon ux trace` `--since` `--until` `--db` `--limit` <id> | any | the causal story of one unit of work — a thin delegate over `holon trace` so every surface resolves ids identically |
| `holon board decide` `--format` <pack_id> <item_id> <decision> <note> | chair | record a Chair/Board decision on a pack decision item (approve, defer, reject, or amend) |
| `holon board list` `--format` | any | list generated Boardroom Packs (newest first, read-only) |
| `holon board pack` `--pack-id` `--budget` `--format` | any | compile an immutable Boardroom Pack snapshot under holding/board/packs/<BP-YYYY-WNN>/ |
| `holon board promote-objective` `--to` `--format` <objective_ref> | chair | promote a draft OB-* objective to approved or active after the SMART/first-principles/inversion gate passes; writes board_approval_ref + a History ledger entry, commits the record and emits a hash-chained event (Chair ONLY — employee/hod/ceo principals get exit 4) |
| `holon board prompt` `--minutes-tail` <pack_id> | any | render the cold-start Boardroom session prompt for one pack (read-only) |
| `holon board show` `--format` <pack_id> | any | show one immutable Boardroom Pack (read-only) |
| `holon brief` `--auto-detect-cwd` `--altitude` `--scope` `--dept` `--process` `--budget` `--task-hint` `--format` | any | compile a budgeted cold-start brief v2 for ceo, hod (--dept), or employee (--process) (read-only; --format md\|json) |

## communication

*asking a colleague, and reaching another department.*

| Command | Actor | What it does |
|---|---|---|
| `holon msg ack` `--as` <message> | employee | acknowledge a message: `acked_at` is stamped and the heartbeat stops re-offering it |
| `holon msg inbox` `--as` | employee | your messages (and your department's) |
| `holon msg reply` `--as` `--literal` <message> <body> | employee | answer a message, in the thread it belongs to |
| `holon msg request` `--as` `--intent` `--acceptance` `--service` `--priority` <dept> <title> | employee | ask another department for work (it becomes work there) |
| `holon msg send` `--as` `--task` `--kind` `--literal` <to> <body> | employee | message a colleague, a department, the organization or the Chair |
| `holon msg thread` `--as` <message> | employee | read a conversation: the message and every reply to it |

## intactness

*checks that watch the live instance, and the housekeeping they trigger.*

| Command | Actor | What it does |
|---|---|---|
| `holon lint` `--pack` `--scope` `--dept` `--strict` `--owner` | any | check the distribution and instance artifacts: schema, references, bindings, depth, redundancy, agnosticism, tables. With --scope/--dept, compile and run department lint for one repo (genome findings + checks.toml + ADR guards + live snapshot) |
| `holon doctor` `--cold-start` `--detail` | any | check the instance's live state: integrity, invariants, audit chain, security, and the operationalization backstops (schedule.unstaffed, schedule.workdir, schedule.nowake, artifacts.dangling). It REPORTS the smoke verdicts, so it answers 'is this instance healthy' without re-running them; `holon smoke` re-runs them (and writes the cache), which is worth its ~50s only when you need a fresh reading rather than the last one. Under `--mode ro` a `smoke.verdicts` finding names when they were measured |
| `holon watchdog` | any | an OUT-OF-TICK liveness check: if the heartbeat's clock (.clock/last_tick) has stopped, open an incident the dead tick could not open for itself. Meant to run on its OWN timer, independent of `holon tick`, so a wedged or crash-looping heartbeat still reaches the Chair. Silent and exit 0 when the clock is fresh; exit 1 when it opened an incident |
| `holon supervisor cutover` `--apply` `--dry-run` | chair | plan (or, with --apply, perform) the transition off the legacy fragmented holon-* units onto the single holon.service: disable the legacy units once the daemon is enabled. holon-watchdog is the N-1 survivor and is KEPT, never disabled. Default is a dry-run plan; plugin-tier rows are never touched |
| `holon supervisor install` `--dry-run` `--systemd-dir` | chair | install the single host unit (adapters/systemd/holon.service) idempotently; keep holon-watchdog as the N-1 backstop. --dry-run prints what would be written |
| `holon supervisor run` `--max-seconds` | kernel | run the single long-lived daemon that supervises the kernel's background services and a bounded dispatch pool (the one host unit that replaces the per-tick oneshots and the per-automation units); SIGTERM/SIGINT drains and stops cleanly |
| `holon supervisor status` | any | the supervisor's host-unit state: is holon.service installed/enabled, is the holon-watchdog N-1 survivor present, which supervised child subsystems the daemon runs, and which legacy/adapter holon-* units remain -- the reversible read-back with zero blind spots |
| `holon gc` `--apply` `--force` | chair | collect what [retention] says is expired: run directories of closed work (a gold standard's and a judged run's result.json and trajectory.json are kept) and old messages. Dry run by default; --apply refuses without a recent backup |
| `holon backup` `--to` `--with-runs` `--allow-same-device` `--no-secrets` `--backup-mode` | chair | a consistent copy of this instance (databases, config, skills, bylaws, and the credential stores under secrets/ at 0700/0600 — age/gpg-encrypted when HOLON_BACKUP_SECRETS_RECIPIENT is set). Refuses a destination inside $HOLON_HOME or on the instance's own device — a same-disk copy does not survive the disk it protects; --allow-same-device overrides |
| `holon restore` `--force` `--verify-only` <path> | chair | restore a backup into this instance (verifies its checksums first) |
| `holon keys gc` `--keep` `--apply` `--force` | chair | collect Chair key files no live instance claims (a key whose own instance database is still here is live, wherever the sweep runs from): they move to keys.quarantine/, so a recovery is a mv |
| `holon keys list` `--orphans` | chair | the Chair key files in the default key dir, and which belong to this instance -- a scratch instance's key outlives it; deletion is yours, by hand |
| `holon keys secure` `--apply` | chair | enforce the key dir's invariant: dir 0700, every key 0600, no extended ACL -- measured live 2026-11-23, the dir was 0770 with a DEFAULT ACL granting the agent user rwx, so a chmod alone lasted until the next key is minted. Dry run unless --apply |
| `holon guards` | chair | the registered incident guards (K-2): what re-checks a fixed defect on every heartbeat, and the incident each came from |
| `holon incident waive` `--note` <work_id> | chair | record why a closed incident's fix carries no guard (a deliberate decision, not an omission; `holon doctor` checks for it) |
| `holon incident waive-legacy` | chair | record a waiver for every closed incident that has neither a guard nor a waiver (the legacy backlog; `holon doctor` checks for it) |
| `holon observe evolution` `--days` | any | self-healing & self-evolution ROI: auto-heals, breaker probe recoveries, efficiency backoffs + optimize tasks, skill/playbook upgrades (measured/reverted/quarantined), merge-audit graduations and stagnation findings |
| `holon observe notify` | any | notification health: notify_seq vs max(events.seq), lag, last-send age, consecutive-failure streak, pending-for-Chair count and briefing timestamps |
| `holon observe pool` | any | runtime saturation: WorkerPool occupancy, KernelWriter queue + flush latency, SQLITE_BUSY contention, work.db/WAL sizes, and runtime.jsonl event counts |
| `holon observe runs` `--dept` `--driver` `--failed-only` `--hours` `--limit` | any | recent runs joined with runs.telemetry (context budget/truncation, KB + memory hits, guard blocks, policy refusals) and runs.failure_digest |
| `holon observe summary` `--days` | any | live observability dashboard: two-plane health, tick liveness, pool/DB saturation, notify health, top refusal causes and the evolution ROI summary — one call, every dimension |
| `holon observe tick` | any | tick liveness in detail: tick_state.json (started vs completed_ok, per-phase ms, last error), the .clock stamp, and recent runtime.jsonl tick records |
| `holon trace` `--since` `--until` `--db` `--limit` <id> | any | the causal story of one unit of work, resolved from any id: a work/task (tsk_…), run (run_…), dispatch (dsp_…), schedule (sch_…) or event seq — stages, runs with telemetry + failure digests, dispatches, audit events with hash-chain verification, and matching runtime.jsonl records |
| `holon evolve brief` `--altitude` `--scope` `--cold-start` `--max-chars` `--format` | any | compile a deterministic ($0) fresh-init evolution brief (read-only) |
| `holon evolve crystallize` `--format` <action> | any | show crystallization trials or rank candidates (read-only) |
| `holon evolve due` `--altitude` `--format` | any | list due N-ops, staleness, and interrupt evolution reviews (read-only) |
| `holon evolve incidents` `--status` `--repo` `--format` | any | list fingerprinted immune_incidents and cross-venture clusters (read-only) |
| `holon evolve intake` `--scope` `--dry-run` `--format` | any | run the deterministic ($0) N-ops evolution intake: compile emp/hod/ceo fresh-init briefs, materialize HOD missing-process PR-* proposals, and apply the agentic-dispatch daily caps (default: briefs only, zero LLM) |
| `holon evolve kernel-gate` `--format` <action> | any | show CEO Constitutional Kernel Mutation Gate history (read-only) |
| `holon evolve kernel-mutate` `--id` `--repo` `--patch-file` `--apply-cmd` `--test-cmd` `--allow-self-amend` `--adr-ref` `--promote` `--format` | chair | run CEO Constitutional Kernel Gate in isolated git worktree |
| `holon evolve status` `--format` | any | show Phase 5 immune, evolution ledger, crystallization & kernel-gate summary (read-only) |
| `holon janitor apply` `--repo` `--max-blob-mb` `--batch-id` `--apply` `--format` | chair | quarantine movable janitor findings reversibly (dry-run unless --apply is passed) |
| `holon janitor categorize` `--repo` `--dir` `--max-flat-files` `--batch-id` `--apply` `--format` | employee | group oversized flat markdown dir into YYYY-MM/ or topic buckets (dry-run unless --apply) |
| `holon janitor docs` `--repo` `--action` `--apply` `--dry-run` `--rollback` `--format` | employee | delegate typology doc operations to vendored genome 2026.12.20-1 |
| `holon janitor register-dir` `--repo` `--path` `--purpose` `--doc-class` `--owner-role` `--altitude` `--scope` `--linked-objective` `--linked-process` `--max-flat-files` `--max-chars` `--ttl-days` `--retention` `--override-reason` `--format` | employee | register a directory in repo layout.toml with scope & anti-redundancy enforcement |
| `holon janitor rollback` `--format` <batch_id> | chair | restore every file quarantined under a janitor batch ID with SHA-256 verification |
| `holon janitor safe-apply` `--repo` `--max-blob-mb` `--batch-id` `--apply` `--format` | chair | quarantine safe-tier candidates only; requires [janitor] safe_auto_quarantine=true in holon.toml |
| `holon janitor safe-scan` `--repo` `--max-blob-mb` `--format` | any | list opt-in safe-tier auto-quarantine candidates (untracked zero-ref ephemera only) |
| `holon janitor scan` `--repo` `--max-blob-mb` `--format` | any | scan holding, ventures, services, and plugins for layout drift (strictly read-only) |
| `holon janitor tidy` `--repo` `--path` `--altitude` `--max-blob-mb` `--batch-id` `--apply` `--format` | employee | role-scoped reversible cleanup inside owned process or repo (dry-run unless --apply) |

## isolation: the trust boundary

*the Chair's boundary between agents and credentials.*

| Command | Actor | What it does |
|---|---|---|
| `holon isolation apply` `--force` | chair | apply the isolation ACLs (agents reach only their trees, run directories and binaries; every other entry on the way is denied to them) |
| `holon isolation plan` `--write` | chair | the one-time setup that runs agents as [isolation] agent_user: a script for root and the ACLs this user applies |
| `holon broker` | kernel | serve the organization to agents running as [isolation] agent_user (a user service) |
| `holon mcp` `--all-tools` | any | serve the organization as MCP tools over stdio (for MCP-capable harnesses); default publishes the core tier, --all-tools the full agent surface |
| `holon adapter test` `--workdir` `--clauses` `--timeout` `--supervisor` <driver> | chair | run the harness conformance suite against a driver, or the supervisor conformance suite against a supervisor command (CONTRACT §12) |
| `holon permit audit` `--venture` `--all` `--key-file` `--format` `--strict` | any | cross-audit active processes against external_actions.contract.toml (read-only) |
| `holon permit queue` `--status` `--format` | any | list deduplicated Board gate requests (read-only) |
| `holon permit revoke` `--venture` `--clause` `--reason` | chair | emergency kill-switch: revoke an external-action clause immediately |
| `holon permit sign` `--venture` `--clause` `--entry` `--key-file` `--allow-spend` `--expires-at` | chair | compute live entry SHA-256 and HMAC-sign an external-action clause (Chair only) |
| `holon permit status` `--venture` `--all` `--format` | any | show external-action contract and clause status across workspace repos (read-only) |
| `holon permit verify` `--venture` `--process` `--channel` `--clause` `--entry` `--spend` `--guards-json` `--key-file` `--consume` `--enqueue` | any | verify an external action against its signed repo contract (fail-closed dry-run by default) |
| `holon harness install-shims` `--target` `--all` `--altitude` `--scope` `--dry-run` `--format` | chair | idempotently install marker-wrapped AGENTS.md and delegating adapter instruction shims |
| `holon harness status` `--format` | any | probe configured adapters dynamically from adapters/*/driver.toml (read-only) |
| `holon policy check-staged` `--repo` `--altitude` | any | guardrail wall for git: check the staged diff against the altitude's denied-write globs (HOLON_ACTOR_ALTITUDE or --altitude; unset/chair = allow). Exit 4 with the violated rule on a breach — the pre-commit hook calls this |
| `holon policy install-hook` <repo> | any | install the holon guardrail pre-commit hook into a repo (opt-in; writes <repo>/.git/hooks/pre-commit) |

## the harness contract

*how a harness proves it speaks the contract.*

| Command | Actor | What it does |
|---|---|---|
| `holon contract propose` `--scope` `--id` `--channel` `--entrypoint` `--processes` `--max-per-day` `--name` | hod | propose a DRAFT external-action clause (never self-signs; max_spend_usd is always 0.0 — spend needs a Chair override at sign time) |
| `holon contract schemas` `--write` `--stage` | any | the result contract as JSON Schemas (--write DIR to publish) |
| `holon contract status` `--scope` `--format` | any | external-action contract dashboard: every clause's status, live entry_sha256 drift check, daily usage vs cap, and spend cap |
| `holon classify` `--intent` `--command` <title> | employee | ask the decision model which lane a job needs (script, fast, full) |
| `holon route` <path> | any | which department's reach owns a path ([scope] roots; the deepest root wins) |

## the instance

*the machine the organization runs on.*

| Command | Actor | What it does |
|---|---|---|
| `holon init` `--rotate-chair-key` | chair | create the instance, the executive department and the Chair key |
| `holon status` | any | what needs you, and how the organization is doing |
| `holon tick` `--foreground` `--shard` | kernel | self-healing sweep, feedback-loop triggers, due schedules (call from any timer) |
| `holon events` `--id` `--limit` | any | the audit trail |
| `holon charter authority` `--set-for` `--task-class` `--max-grade` `--reason` | any | who may approve which grade (--set-for: Chair only) |
| `holon charter autonomy` | any | effective autonomy policy per department (holon.toml [autonomy]) |
| `holon metrics` `--dept` `--days` | any | the feedback loops' sensors, each with its counter-metric |
| `holon queues` | any | read-only depth at the five chokepoints, plus outcomes by department: the denominators every other ranking needs. It COUNTS and never writes -- an empty instance reads zero, not an error, because a chokepoint that cannot be measured is the finding |
| `holon config set` <section> <key> <value> | chair | set one configuration key in holon.toml (the value is typed by the value already in force, and the file is re-parsed before the change is accepted) |
| `holon config show` | chair | the effective configuration: every key, its value, and whether holon.toml sets it or the kernel's default applies |
| `holon guide` | any | a compact cold-start orientation: what Holon is, the task groups, and the common workflows -- the fewest tokens to become useful (--json for the structured form) |
| `holon help` `--all` | any | this command registry: the default answer is the CORE family index (--all adds every tier; --full: every command's full schema and help) |
