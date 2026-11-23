# Can an agent find out everything about everything? — Holon CLI/MCP coverage audit

**Read-only investigation.** Repo: `/home/ishanp/Documents/github/my-projects/holon` (HEAD `ee68821`, tree dirty with 5 modified files). Live instance read at `/home/ishanp/holon` **only** with `python3 -m holon --home /home/ishanp/holon --mode ro`. No writes, no `--mode rw`, no mutation. Snapshot taken 2026-11-23T15:11:53Z.

**Direct answer to the Chair's question: NO — not everything. Yes for a large, well-structured core; no for nine specific classes of question, four of which are structural (the data exists but no surface reads it) and three of which do not exist at all.**

Headline: the agent-facing surface is **93 MCP tools / 105 CLI commands unreachable by an agent**, and the gap is not random — it is systematically biased toward *aggregate* questions (counts, rates, current state) and against *historical* ones (trajectories, per-actor history, cost). Three of the ten questions the Chair would actually ask from a phone have **no command at all**.

---

## 1. CLI surface

### 1.1 Counts (measured, not estimated)

| Measure | Value | Command used |
|---|---|---|
| Registered commands (leaf verbs) | **198** | `python3 -c "from holon import cli; len(cli.REGISTRY)"` |
| Top-level groups | **71** | `{c.path[0] for c in cli.REGISTRY}` |
| Groups with >1 verb | **29** | group by `c.path[0]`, count >1 |
| Groups with exactly 1 verb | **42** | ditto |
| Actor `chair` | **93** | `collections.Counter(c.actor)` |
| Actor `any` | **81** | ditto |
| Actor `employee` | **16** | ditto |
| Actor `intake` | **1** | ditto (`task add`) |
| Actor `kernel` | **7** | ditto |
| `mutates=False` (ro-safe) | **83** | `sum(not c.mutates)` |
| `readonly=True` (never writes) | **1** | `sum(c.readonly)` — `doctor` only |
| Docs families in `docs/COMMANDS.md` | **15** | `grep -c '^## ' docs/COMMANDS.md` |
| Docs rows vs registry | **202 rows = 198 commands + 4 duplicates** | diff of `grep '^| \`holon'` against registry |

The 4 duplicated doc rows (`holon backup`, `holon restore`, `holon doctor`, `holon lint`, at `docs/COMMANDS.md:122-125` and `:276-281`) are a documentation defect, not a surface defect: the generator's family order lists them twice (once under "operating the instance", once under "intactness"). `holon lint` is the rule that should catch a doc that drifts from the registry (`docs/COMMANDS.md` header, `AGENTS.md` law 8) — it does not catch a row appearing twice.

### 1.2 Actor-class fence (the law that decides the phone's reach)

`holon/core/vocab.py:235` — `ACTOR_CLASSES = ("chair", "employee", "intake", "any", "kernel")`. Law 8 (`AGENTS.md`) requires every command to declare one; `holon/cli.py:134` asserts it at registration.

The read-only gate is `holon/cli.py:5034-5038`:
```python
ro = getattr(args, "mode", "rw") == "ro" or getattr(cmd, "readonly", False)
if ro and cmd.mutates:
    print(f"holon: `{' '.join(cmd.path)}` writes, so it is refused in read-only mode ...")
    return FORBIDDEN   # exit 4
```
This is **opt-in per command via the `mutates` declaration**, and it is the single most consequential design fact for the Chair's question — see §3 Q3/Q9 and §5.

### 1.3 Group table (71 groups)

| Group | Verbs | Actor classes | What it can answer |
|---|---|---|---|
| `init` | (top) | chair | mints the instance + Chair key |
| `status` | (top) | any | what needs you; work counts by status; ready stages by stage; balance (4 measures) |
| `chair-channels` | (top) | any | the Chair's channel refs |
| `digest` | (top) | **chair** | what needs the Chair now, as typed rows |
| `chair-check` | (top) | **chair** | is this channel identity the Chair |
| `org` | (top) | any | org chart |
| `dept` | 10 | any, chair, employee | create/remove/list/export/import/roles/profile/profiles/entrypoints/run |
| `venture` | 1 | chair | import |
| `hr` | 9 | any, chair | hire/reassign/fire/set-driver/authority/pause/activate/review/key |
| `intake` | 2 | chair | key, list |
| `emp` | 3 | any | list, show, card |
| `task` | 10 | any, chair, employee, intake | add/script/list/show/tree/cancel/supersede/retry/replan/answer |
| `plan` | 5 | any, chair | queue, show, approve, reject, grade |
| `claim` | (top) | employee | next ready stage |
| `submit` | (top) | employee | hand in a run result |
| `whoami` | (top) | any | who you are, your run |
| `run` | 5 | any, chair, employee, kernel | show, log, heartbeat, classify, finish |
| `automation` | 6 | any, chair | list, show, adopt, scan, retire, reconcile |
| `verify` | (top) | **chair** | sign off a result yourself |
| `dispatch` | (top) | **kernel** | claim + run a harness |
| `dispatches` | (top) | any | the dispatch ledger, with reasons |
| `tick` | (top) | **kernel** | self-healing sweep |
| `schedule` | 7 | any, chair | add/list/show/enable/cron/command/disable |
| `operation` | 4 | any, chair, kernel | add, fire, import, list |
| `smoke` | (top) | **chair** | run the smoke checks |
| `objective` | 2 | any, chair | add, show |
| `playbook` | 2 | any | list, show |
| `classify` | (top) | employee | ask the model which lane |
| `post-execute` | (top) | **kernel** | checks + judge |
| `run-script` | (top) | **kernel** | script-lane stage |
| `window` | (top) | any | silent failures + human interventions over N hours |
| `lifecycle` | 9 | any, chair | list/show/promote/retire/testing/adopt/dossier/gates/release/**dedup** |
| `msg` | 6 | employee | send/inbox/reply/ack/thread/request |
| `migrate` | (top) | chair | schema migrations |
| `memory` | 16 | any, chair, employee | add/search/episodes/review/pin/unpin/retire/restore/promote/state/rules/rule/history/revert/show/context |
| `census` | (top) | any | the tree read as classes |
| `manifest` | 5 | any, chair | list/declare/set-expiry/set-supersedes/review |
| `variation` | 5 | any, chair | list/assay/retain/promote/revert |
| `dream` | 5 | any, chair | run/report/approve/reject/revert |
| `recall` | (top) | any | one joined prose answer over memory+episodes+skills+playbooks |
| `law` | (top) | any | intent/bylaws/contract |
| `charter` | 2 | any | authority, autonomy |
| `skill` | 8 | any, chair | list/show/path/invoke/fork/new/check/export |
| `config` | 2 | chair | show, set |
| `contract` | (top) | any | schemas |
| `audit` | 5 | any, chair | samples/judge/walk/attest/truncate |
| `events` | (top) | any | the hash-chained audit trail |
| `drivers` | (top) | any | available harness drivers |
| `scope` | (top) | any | what each department may reach |
| `route` | (top) | any | which department owns a path |
| `metrics` | (top) | any | the sensors, each with its counter-metric |
| `lint` | (top) | any | distribution/instance artifacts |
| `queues` | (top) | any | 5 chokepoints + outcomes by department |
| `doctor` | (top) | any | live-state checks |
| `watchdog` | (top) | any | out-of-tick liveness |
| `backup` | (top) | chair | instance copy |
| `gc` | (top) | chair | retention sweep |
| `keys` | 3 | chair | list, secure, gc |
| `incident` | (top) | chair | waive |
| `guards` | (top) | chair | registered incident guards |
| `cap` | 6 | any | graph/audit/store/fetch/impact/integrity |
| `bylaws` | 4 | chair, employee | sync/emit/draft/promote |
| `capability` | 3 | any | list/show/doctor |
| `restore` | (top) | chair | restore |
| `adapter` | (top) | chair | conformance suite |
| `broker` | (top) | **kernel** | serve the org to isolated agents |
| `isolation` | 2 | chair | plan, apply |
| `mcp` | (top) | any | serve the org as MCP tools |
| `help` | (top) | any | the registry |
| `ad` | 3 | any, chair | index/find/show |
| `kb` | 6 | any, chair, employee | seed/list/run + blueprint draft/check/promote |

---

## 2. MCP surface

### 2.1 Counts

| Measure | Value | Source |
|---|---|---|
| MCP tools published | **93** | `len(mcp.tools())` |
| of which MCP-only (`holon_whoami`, `holon_submit`) | **2** | `holon/mcp.py:209-217` |
| of which derived from the CLI registry | **91** | `mcp.agent_commands()` → 93, deduped to 91 |
| `agent_commands()` (actor `any`/`employee`, minus blocklist) | **93** | `holon/mcp.py:66-76` |
| Agent-reachable commands (`any` 77 + `employee` 16) | **93** | same |
| **Unreachable by an agent** | **105** = chair 93 + kernel 7 + intake 1 + any 4 | `set(REGISTRY) - agent_commands()` |
| MCP tools that open the **WRITE** door (`mutates=True`) | **23** | `mcp.call` → `_run_cli(..., readonly=not cmd.mutates)` |
| MCP tools that are ro-safe | **70** | ditto |
| `AGENT_BLOCKLIST` (`mcp.py:52`) | `mcp`, `lint`, `skill check`, `contract schemas` | all four present in registry, all unreachable |
| `AGENT_ALWAYS` (`mcp.py:63`) | `whoami`, `submit`, `help` | restores reach over the blocklist |

**The derivation is the design's strongest point.** `holon/mcp.py:28-34` says the list is derived from the registry's own actor class rather than hand-listed, because a hand-maintained tuple had silently drifted (23 `any` commands unreachable, including `task list`). Verified: the four `any` commands not reachable are exactly the four in `AGENT_BLOCKLIST`, and no `any`/`employee` command is missing from the tool list by accident.

### 2.2 Every tool

| # | MCP tool | actor | door | inputs (`*`=required) | answers |
|---|---|---|---|---|---|
| 1 | `holon_whoami` | — | — | — | who you are, your employee id, your run |
| 2 | `holon_submit` | employee | WRITE | `result`*, `run_id` | hands in this run's result envelope |
| 3 | `holon_ad_find` | any | ro | `query`* | search findings/decisions/design records by topic |
| 4 | `holon_ad_show` | any | ro | `id`* | one finding, decision or design record by id |
| 5 | `holon_audit_samples` | any | ro | `all` | employee approvals sampled for the Chair |
| 6 | `holon_audit_walk` | any | ro | — | walk the hash chain, every break |
| 7 | `holon_automation_list` | any | ro | `tier`, `dept`, `state` | every automation, one row each |
| 8 | `holon_automation_show` | any | ro | `ref`* | one automation in full + event tail |
| 9 | `holon_bylaws_draft` | employee | WRITE | `slug`*, `charter`*, `service`*, `command`*, … | propose a unit manifest |
| 10 | `holon_cap_audit` | any | ro | `days` | which bricks were exercised/redundant/missing/unused |
| 11 | `holon_cap_fetch` | any | ro | `unit`* | a capability + its transitive closure |
| 12 | `holon_cap_graph` | any | ro | `unit`, `format` | the capability graph |
| 13 | `holon_cap_impact` | any | ro | `unit`* | what a change touches |
| 14 | `holon_cap_integrity` | any | ro | `unit` | AD/RG coupling: HOLDS/VIOLATED/UNBOUND/… |
| 15 | `holon_cap_store` | any | ro | `unit`* | where a capability's data lives |
| 16 | `holon_capability_doctor` | any | ro | — | capability-layer integrity |
| 17 | `holon_capability_list` | any | ro | `kind`,`function`,`utility`,`unit`,`owner`,`effect`,`dept`,`text`,`sort` | search the capability registry |
| 18 | `holon_capability_show` | any | ro | `id`* | one capability in full |
| 19 | `holon_census` | any | **WRITE** | `scope`, `check`, `prune` | the tree read as classes |
| 20 | `holon_chair_channels` | any | ro | — | the Chair's channel refs |
| 21 | `holon_charter_authority` | any | ro | `set_for`,`task_class`,`max_grade`,`reason` | who may approve which grade |
| 22 | `holon_charter_autonomy` | any | ro | — | effective autonomy policy per department |
| 23 | `holon_claim` | employee | WRITE | `stage`,`driver`,`task` | claim the next ready stage |
| 24 | `holon_classify` | employee | ro | `title`*,`intent`*,`command` | which lane a job needs |
| 25 | `holon_dept_entrypoints` | any | ro | `slug` | what a department RUNS (declared) |
| 26 | `holon_dept_list` | any | ro | — | departments |
| 27 | `holon_dept_profiles` | any | ro | — | bylaws profiles |
| 28 | `holon_dept_roles` | any | ro | `slug`* | role slots and who fills them |
| 29 | `holon_dept_run` | employee | WRITE | `slug`*,`name`*,`args`,`reason` | run a declared entry point |
| 30 | `holon_dispatches` | any | ro | `limit`,`dept` | dispatch ledger + why each refused |
| 31 | `holon_doctor` | any | ro | `cold_start` | live-state checks |
| 32 | `holon_dream_report` | any | **WRITE** | `run_id`* | one dream pass |
| 33 | `holon_drivers` | any | ro | — | available harness drivers |
| 34 | `holon_emp_card` | any | ro | `employee`* | the identity card |
| 35 | `holon_emp_list` | any | ro | `dept`,`all` | employees |
| 36 | `holon_emp_show` | any | ro | `employee`* | one employee |
| 37 | `holon_events` | any | ro | `id`,`limit` | the audit trail |
| 38 | `holon_help` | any | ro | — | the registry |
| 39 | `holon_hr_review` | any | ro | `employee`* | an employee's record, from evidence |
| 40 | `holon_kb_blueprint_check` | employee | ro | `name`* | blueprint check |
| 41 | `holon_kb_blueprint_draft` | employee | WRITE | `name`*,`base`* | draft a blueprint |
| 42 | `holon_kb_list` | any | ro | — | knowledge bases you can see |
| 43 | `holon_kb_run` | any | **WRITE** | `slug`*,`verb`*,`tokens` | one genome verb in a KB |
| 44 | `holon_law_show` | any | ro | `doc`* | intent/bylaws/contract |
| 45 | `holon_lifecycle_dedup` | any | **WRITE** | `apply` | automations that are the same job twice |
| 46 | `holon_lifecycle_dossier` | any | **WRITE** | `ref`*,`probe`,`runs` | what an automation wrote, runs by failure class, cost |
| 47 | `holon_lifecycle_gates` | any | ro | — | every automation the breaker is holding, with reason |
| 48 | `holon_lifecycle_list` | any | **WRITE** | — | every automation + lifecycle state |
| 49 | `holon_lifecycle_show` | any | ro | `ref`* | one lifecycle row |
| 50 | `holon_manifest_list` | any | **WRITE** | `owed` | the record manifest |
| 51 | `holon_memory_add` | employee | WRITE | `scope`*,`kind`*,`content`*,`provenance`,`confidence`,`pin`,`literal` | add to memory |
| 52 | `holon_memory_context` | any | ro | `task_id`*,`budget` | preview the context bundle |
| 53 | `holon_memory_episodes` | any | ro | `query`*,`scope`,`limit` | search past run digests |
| 54 | `holon_memory_history` | any | ro | `item_id`* | every version, who changed it and why |
| 55 | `holon_memory_rules` | any | ro | — | scoped rules |
| 56 | `holon_memory_search` | any | ro | `query`*,`scope`,`limit` | search memory |
| 57 | `holon_memory_show` | any | ro | `item_id`* | an item: content, weight, **provenance graph** |
| 58 | `holon_metrics` | any | ro | `dept`,`days` | the sensors, each with its counter-metric |
| 59 | `holon_msg_ack` | employee | WRITE | `message`* | acknowledge |
| 60 | `holon_msg_inbox` | employee | ro | — | your messages |
| 61 | `holon_msg_reply` | employee | WRITE | `message`*,`body`*,`literal` | reply in thread |
| 62 | `holon_msg_request` | employee | WRITE | `dept`*,`title`*,`intent`*,`acceptance`,`service`,`priority` | ask another dept for work |
| 63 | `holon_msg_send` | employee | WRITE | `to`*,`body`*,`task`,`kind`,`literal` | message a colleague/dept/org/Chair |
| 64 | `holon_msg_thread` | employee | ro | `message`* | the conversation |
| 65 | `holon_objective_show` | any | ro | `objective_id`* | key results, work, operations, playbooks |
| 66 | `holon_operation_list` | any | ro | — | operations: lane, schedule, firings, outcomes |
| 67 | `holon_org` | any | ro | — | the org chart |
| 68 | `holon_plan_queue` | any | ro | `approver` | plans awaiting approval |
| 69 | `holon_plan_show` | any | ro | `ref`* | a plan awaiting or past approval |
| 70 | `holon_playbook_list` | any | ro | `dept` | protocols and rubrics |
| 71 | `holon_playbook_show` | any | ro | `name`*,`dept`* | one playbook + its evidence |
| 72 | `holon_queues` | any | ro | — | 5 chokepoints + outcomes by department |
| 73 | `holon_recall` | any | ro | `question`*,`limit`,`dept` | one joined prose answer |
| 74 | `holon_route` | any | ro | `path`* | which department owns a path |
| 75 | `holon_run_heartbeat` | employee | WRITE | `run_id`* | extend a lease |
| 76 | `holon_run_log` | any | ro | `run_id`*,`tail`,`head` | a run's own log, head+tail |
| 77 | `holon_run_show` | any | ro | `run_id`* | a run and its stage |
| 78 | `holon_schedule_list` | any | ro | — | schedules |
| 79 | `holon_schedule_show` | any | ro | `schedule_id`*,`dispatches` | one schedule + its last outcomes |
| 80 | `holon_scope` | any | ro | `dept` | what each dept may reach |
| 81 | `holon_skill_invoke` | any | **WRITE** | `name`*,`file`,`dept` | render a skill, record the use |
| 82 | `holon_skill_list` | any | ro | `dept`,`role` | skills available |
| 83 | `holon_skill_path` | any | ro | `name`*,`file`,`dept` | where a skill resolves |
| 84 | `holon_skill_show` | any | ro | `name`*,`file`,`dept` | print a skill file |
| 85 | `holon_status` | any | ro | — | what needs you + how the org is doing |
| 86 | `holon_task_list` | any | ro | `status`,`project`,`dept`,`assignee`,`stage`,`stages`,`limit` | work nodes, or stages |
| 87 | `holon_task_script` | employee | WRITE | `title`*,`intent`*,`command`,`dept`*,`workdir`,`task_class`,`risk`,`acceptance`,`write` | a one-off script work |
| 88 | `holon_task_show` | any | ro | `task_id`* | one work node: pipeline, outputs, children, conversation |
| 89 | `holon_task_tree` | any | ro | `task_id`* | the holarchy under a node |
| 90 | `holon_variation_assay` | any | **WRITE** | `id`*,`metric`,`days` | fitness before/after a variation |
| 91 | `holon_variation_list` | any | **WRITE** | `shortfall`,`state`,`limit` | Branch E's ledger |
| 92 | `holon_watchdog` | any | **WRITE** | — | out-of-tick liveness |
| 93 | `holon_window` | any | ro | `hours` | silent failures + human interventions over a window |

**Note the 23 WRITE-door tools.** `mcp.call` (`holon/mcp.py:324`) passes `readonly=not cmd.mutates`. So every MCP tool whose command declares `mutates=True` runs its CLI call **without `--mode ro`**, i.e. it opens the instance read-write. Six of those 23 are *reads* in substance — `lifecycle list`, `lifecycle dedup`, `lifecycle dossier`, `census`, `manifest list`, `variation list` — and they are refused under `--mode ro` for exactly that reason. That is the whole of §3 Q3/Q9's difficulty, and it is a declaration defect, not a missing feature: the data is one `mutates=False` away.

---

## 3. The ten questions

Actor column: **A** = any credential (`any`), **E** = employee key or run token, **C** = chair only.

| # | Question | Answered by | Actor | Data source |
|---|---|---|---|---|
| 1 | **why did department X fail today / failure history?** | **PARTIAL.** `holon metrics --dept X --days N` gives `rework_rate`, `verify_pass_rate`, `gate_latency_h`, `rejection_rate` — **but not failure counts and not failure classes**. `holon queues` gives per-dept *run counts by status*, all-time, no reasons. `holon window --hours 24` gives `failures_by_class` **org-wide only, never per dept**. `holon dispatches --dept X` gives per-dept *dispatch refusals with reasons* (the dispatch layer, not the run layer). `holon lifecycle dossier <ref> --runs` gives runs by failure class for **one automation**. | A | `runs.failure_class`, `runs.failure_evidence`, `runs.status`, `runs.task_id` → `tasks.dept_id`; `holon/execution/dossier.py:126-149`; `holon/execution/window.py:135` |
| 2 | **which employee is overloaded, and what have they shipped?** | **PARTIAL.** "Shipped" = **YES**: `holon hr review <emp>` returns `runs_by_stage` (runs/succeeded/failed/tokens/last_run), `execution.results/verified_ok/verified_failed`, `planning.plans/approved_first_try/rejected`, `approving.*` (`holon/execution/org.py:501-525`). "Overloaded" = **NO**: no command reports current load. `max_concurrency` is stored per employee (`employees.max_concurrency`, `holon/execution/org.py:197`) but **no surface reads it back beside the value**; `budget_usage` (`service.py:5025-5057`) is per **department**, not per employee. `holon task list --assignee E` works but **only with `--stages`** — without it the default `kind="work"` filter (`work.py:274-280`) returns work nodes, and work rows carry `assignee` on **2 of ~2,700** rows (measured). | A | `runs.employee_id`, `employees.max_concurrency`, `tasks.assignee`, `outputs.verified` |
| 3 | **trajectory of stage Y over 30 days (throughput, latency, success rate)?** | **NO — this is the clearest gap.** `holon metrics --days N` returns **one aggregate per metric for the whole window**: `cycle_time_h_by_stage` is `AVG(...)` grouped by stage (`service.py:7019-7021`), i.e. a single mean, not a series. `verify_pass_rate`/`first_pass_rate`/`rework_rate` are single ratios with an `n`. There is **no time bucket anywhere in the kernel** — grep for `strftime('%Y-%m-%d'` / `GROUP BY … day` / `date_trunc` across `holon/` returns nothing (only the word "bucket" in prose). `holon window --hours N` gives counts, not rates, and only org-wide. `holon metrics` has **no `--since`/`--until` flag on the CLI** (the kernel function accepts them, `service.py:6985`, but only the Assay passes them) — verified: `holon metrics --since x` → `unrecognized arguments`. | A | `runs.started_at`, `runs.ended_at`, `runs.status`, `tasks.stage`, `tasks.outcome`. **All present**; only the bucketing query is missing. |
| 4 | **what work is stuck, since when, and what is blocking it?** | **PARTIAL, and better than expected.** `holon task list --status needs_input` returns `blocked_reason` (a full prose paragraph) + `created_at` + `updated_at` — live: 12 rows, each with a named blocker. `holon task show <id>` returns `needs` (the `task_needs` edges) = what it waits for, plus children + messages + last 20 events. `holon window` reports `silent.stuck_schedules` (0 live) and `human.awaiting_chair` (384). **But `holon task list --status blocked` returns `[]`** — the `blocked` status exists in `WORK_STATUSES` (`vocab.py:43`) and is essentially unused (0 rows live); work that is stuck sits in `needs_input` (12) or in `ready` for days (`metrics.backlog.oldest_age_h` = **567.7 h**). There is no command that says "this stage has been ready since T"; you must diff `task list --stages` `created_at` against now yourself. | A | `tasks.status`, `tasks.blocked_reason`, `tasks.created_at`, `task_needs`, `runs.lease_until`, `schedules.failure_streak` |
| 5 | **what has the Chair myself approved/rejected, and when?** | **PARTIAL.** Per-item: **YES** — `holon plan show <ref>` returns `decided_by`, `decided_at`, `outcome`, `decision_note` (full prose). Aggregate: **NO**. There is **no `--actor`/`--decided-by` filter on any read**. `holon events --limit N` returns the trail with `actor` on every row but **no `--actor` and no `--since`** (verified: `--since` → unrecognized). `holon plan queue --approver chair` filters by *approver*, not *decider*. `org.approver_track_record(approver, task_class)` (`org.py:458-476`) computes approved/verified_ok/verification_failed/audit_disagreements/since — but it is **reachable only through `holon hr review <employee>`, and `earned_authority_change` returns `None` for `approver == CHAIR`** (`org.py:487-489`). Live: `tasks.decided_by='chair'` has **63** rows; the top deciders are employees (133 and 125) and `recurring:*` (45+12+9+9+9+6+6). | A (per item) / **NONE** (aggregate) | `tasks.decided_by`, `tasks.decided_at`, `tasks.outcome`, `tasks.decision_note`, `events.actor` |
| 6 | **what does a specific department currently own / owe / have in flight?** | **YES, split across ~6 commands.** Own: `holon dept list` (mission, head, profile, bylaws slots), `dept roles <slug>` (slots + filled_by + ok), `dept entrypoints <slug>` (declared scripts — live `tools` returns `[]`), `holon scope --dept X`, `capability list --dept X`, `automation list --dept X`. Owe: `manifest review` (owed expiry conditions — **but ro-refused**), `queues.chokepoints`, `objective show`. In flight: `task list --dept X --stages` (live: tools 47, career-pipeline 40, executive 178 open stages), `metrics --dept X` (budget + backlog). No single "department dashboard" command. | A | `departments`, `employees`, `tasks`, `authority`, `scope`, `record_manifest`, `automation_lifecycle` |
| 7 | **what changed in the organisation in the last hour?** | **PARTIAL.** `holon window --hours 1` — live: 11 runs (5 succeeded, 6 failed: 3 `command_error`, 3 `permission`), 249 dispatches (241 refused, all with one reason: *"the only work it could claim is held by the circuit breaker (agent, efficacy, operational)"*), 0 unexplained runs, 0 unexplained refusals, 0 stuck schedules, 384 awaiting the Chair, 34 gated. `holon events --limit N` gives the tail with `ts` — but **no time filter**, so "last hour" is `limit`-guessing over a 40,806-row table. | A | `runs`, `dispatches`, `events`, `tasks`, `schedules` |
| 8 | **cost of a run / a department / a day?** | **NO — and the number does not exist.** `holon run show <id>` returns the run row, which has `cost`, `tokens_in`, `tokens_out` columns — but on the live instance **0 of 1,975 runs carry a cost** and only **22 carry tokens**. `holon metrics --dept X` → `cost_per_verified_result.value = null`, `unpriced_runs = 602` (executive), 1,923 org-wide. `holon metrics` org-wide reports `tokens: 26,210,659` with `n: 0` — the tokens are summed, the cost is not. **Per-day: nothing.** The columns exist because `contract.py:53-58` declares a `usage` block and `drivers.py:412-422` parses it *if the harness prints one* — it does not. `doctor` raises this as 9 × `metrics.unpriced`. | A | `runs.cost`, `runs.tokens_in`, `runs.tokens_out` — **present, unpopulated** |
| 9 | **did a specific automation ever succeed, and what did it produce?** | **PARTIAL, and ro-blocked.** `holon automation show <ref>` → `state`, `last`, `next`, `missed`, `streak`, `dispatches[]`, `events[]`, `log` pointer. Live example `sch_01M6NG948Z1E13GVHAQPVKX78P` (company-kb-regrade): `state on`, `last 2026-11-23T07:41:17Z`, `missed 0`, `streak 0`, `dispatches []`, events show 3 consecutive `skipped: … from the last firing is open`. **What it produced** is `dossier.measured_writes` — `outputs` rows by kind (`dossier.py:45-81`) — and **runs by failure class** (`dossier.py:126-149`). Both are behind `holon lifecycle dossier`, which is **refused under `--mode ro`** because it writes the dossier pointer back (`cli.py:2615`, `lc.set_dossier`). Via MCP it is reachable (WRITE door). | A (MCP only) | `outputs`, `runs`, `events`, `adopted_automations`, `automation_lifecycle` |
| 10 | **provenance of a number (where did this figure come from)?** | **PARTIAL.** Strong for memory: `holon memory show <id>` returns `provenance` (e.g. `terrain:tsk_01M673MM2DTG5MEWHKCPY141SE holon_recall question=…`) and `holon memory history <id>` returns every version with `actor`, `rationale`, `prev_sha256`/`next_sha256`. Strong for AD: `holon ad show/find` (`capabilities/ad.py:14` — "each row carries the file and sha it was derived from"). Strong for assays: `variation assay` states its metric and window. **Weak for metrics**: `holon metrics` returns `value` + `n` + `counter` but **no provenance string, no source SQL, no as-of timestamp**. `holon status` → `balance.measures.*.basis` is the exception — it carries a full prose basis and a `state: measured|unmeasured`. So: a metric's provenance is reconstructible only by reading `service.py:6985-7085`. | A | `memory.provenance`, `memory history` table, `differentia`, `assays`, `tasks`, `runs` |

---

## 4. The gaps, with their data source

| Gap | Data the answer would come from | Does it exist? | Nearest existing surface |
|---|---|---|---|
| **G1. Time series / trajectory** (Q3, part of Q1/Q7) | `runs.started_at`, `runs.ended_at`, `runs.status`, `tasks.stage`, `tasks.outcome` — enough for `GROUP BY date(started_at), stage`. | **Yes, fully.** 1,975 runs over 41 days. | `metrics` aggregates; `window` counts. No bucketing anywhere in `holon/` (verified by grep). |
| **G2. Cost** (Q8) | `runs.cost`, `runs.tokens_in`, `runs.tokens_out`; written by `drivers.py:412-422` from the harness's `{"usage": {...}}` block; declared in `contract.py:53-58`. | **Columns exist; values do not.** 0/1,975 priced, 22/1,975 with tokens. | `metrics.cost_per_verified_result` honestly returns `null` + `unpriced_runs` — the kernel refuses to invent a zero. `doctor` raises 9 × `metrics.unpriced`. |
| **G3. Per-department failure history with classes** (Q1) | `runs.failure_class` joined to `tasks.dept_id`. **901 failed/timeout runs, 0 with NULL class** — the classification is complete. | **Yes, fully.** | `window` computes it org-wide (`window.py:135`); `dossier.runs_summary` computes it per *automation* (`dossier.py:126`). Nobody computes it per *department*. |
| **G4. Per-employee load / queue** (Q2) | `runs.employee_id` + `runs.status='running'` + `runs.lease_until`; `tasks.assignee`; `employees.max_concurrency`. | **Yes** — 29 distinct `employee_id`s, live run counts per employee measured (top: 92 runs/24h). | `budget_usage` is per-department only (`service.py:5025`). `emp show` shows `max_concurrency` but no current value. |
| **G5. Actor-filtered history** (Q5, Q7) | `events.actor` (40,806 rows), `tasks.decided_by` (63 chair rows live). | **Yes, fully.** | `events` has `--id`/`--limit` only; `plan queue` filters `approver`, not `decided_by`. `approver_track_record` exists (`org.py:458`) but is unreachable for the Chair (`org.py:487` returns `None`). |
| **G6. "Stuck since when"** (Q4) | `tasks.created_at` + `tasks.status` + `tasks.stage`. | **Yes.** | `metrics.backlog.oldest_age_h` (567.7 h) is the only age reading; per-item age is left to the caller. `blocked` status is unused (0 rows). |
| **G7. Automation "what did it produce"** (Q9) | `outputs` (1,631 rows, 999 runs with ≥1 output), `runs.status`. | **Yes, fully.** | `dossier.measured_writes` computes it — but `lifecycle dossier` is `mutates=True`, so `--mode ro` refuses it. |
| **G8. Read-only reach for six pure reads** | — | — | `lifecycle list`, `lifecycle dedup`, `lifecycle dossier`, `census`, `manifest list`, `variation list`, `watchdog`, `manifest review` are all `mutates=True` and therefore **rc=4 under `--mode ro`** (verified individually). Five of the eight have no write in their body (verified by source inspection: no INSERT/UPDATE/DELETE/commit). |
| **G9. Notion mirror is dead** | `adapters/notion/` + the mirror log. | Log exists; mirror stopped 2026-11-12. | `doctor` → `notion.mirror` error: "20 errors in its last 20 log rows, newest 15884 minutes ago (2026-11-12T13:48:58) — this is the log of a STOPPED mirror". The Chair's dashboard is not live. |
| **G10. Per-unit outcomes** | Nothing. | **No table links a run to a unit.** | `queues.not_visible` says it itself: *"per-unit outcomes: no table links a run to a unit (runs reach tasks, tasks reach departments); the 32 declared units have 64 services and no invocation counter"*. `run_capabilities` (15,796 rows) records the *closure offered* to a run, not invocations. |
| **G11. Broker request path** | Nothing. | **Not persisted by design.** | `queues.chokepoints.broker_requests = null` with the comment "not persisted: served and forgotten by design". What an agent asked the broker is unrecoverable. |

---

## 5. Facts most likely to change a plan built on this

**1. The read-only door is opt-in per command, so the "safe read" set is smaller than it looks — and the MCP door silently opens the write side for 23 tools.**
`holon/cli.py:5034` refuses a command under `--mode ro` iff that command's own `mutates` flag is true. Six commands that are *reads in substance* are declared `mutates=True` — `lifecycle list` (cli.py:2361), `lifecycle dedup` (:2447), `lifecycle dossier` (:2615), `census`, `manifest list`, `variation list` — plus `manifest review` and `watchdog`. Each returns rc=4 under `--mode ro` (measured). Consequence: **any phone/chat plan that says "an agent can answer read-only" must name the transport.** An agent through the broker or MCP gets those six (the MCP path computes `readonly=not cmd.mutates`, `mcp.py:324`, so they run with the **write** door open), while the same agent with `--mode ro` on a shell is refused. The honest statement is: *the same question has a different answer depending on which door you came through.*

**2. `cost_per_verified_result` is `null` on this instance and will read as "free" to anyone who does not read `unpriced_runs`.**
`holon metrics --days 30` returns `{"value": null, "tokens": 26210659, "n": 0, "unpriced_runs": 1923}`. `holon metrics --dept executive` → `null`, `unpriced_runs: 602`, and `doctor` says *"dept:executive has 602 run(s) and not one carries a cost"*. Live table check: **0 of 1,975 runs priced; 22 with tokens.** Any plan whose business case includes a cost line — a department budget, a per-day burn, an automation's ROI — is being built on a column that is 0% populated. The tokens figure (26.2 M) is real; the dollars are not measured at all.

**3. The Chair's approval queue is growing without bound because of a *staffing* gap, not a throughput gap — and the agent surface cannot tell the difference.**
Live: **384** ready approvals awaiting the Chair (up from 369 earlier in this same session — the queue grows ~15 while you read), `doctor` error `approvals.unreachable`: *"381 ready approval(s) sit at a grade no employee can sign (G2: 278, G3: 103), so every one routes to the Chair: the highest authority any active employee holds is G1 (Tess)"*. Meanwhile 241 of 249 dispatches in the last hour were **refused** with the single reason *"the only work it could claim is held by the circuit breaker"*, and `gate_latency_h` is **17.5 h** with a **0.61 rejection rate**. So: capacity is idle, work is not moving, and the reason is that nobody below the Chair holds authority above G1. A plan that says "add throughput" or "add agents" is wrong; the plan is "raise employee authority" (`holon hr authority`) or "lower the grade floors". Note also `doctor` → `slots.vacant` (3 departments with unfilled steward slots: `executive` cannot perform repair/retro; `pioneer` and `ops` cannot perform **any** stage) — those are permanent black holes for whole stage types.

**Bonus, for the phone specifically:** `whoami` returned `"principal": "chair"` for **every** invocation in this session, with no token and no key in the environment — because `security.py:266-271` falls back to reading `~/.config/holon/keys/<instance>.chair` when no credential is supplied, and this shell runs as the file's owner. So on the host, *the Chair is whoever can read that file*, not whoever authenticates. The file is `0600`, the directory `keys/` is `0700`, and the parent `~/.config/holon/` is `0770` with a default ACL granting `holon-agent-…:rwx` — so the isolation boundary rests entirely on `keys/` being `0700` while the agent user has `rwx` on its parent (it cannot traverse into `keys/`, so it cannot read the key; but `keys.quarantine/` is `0770` **with the same default ACL**, and holds **454** quarantined `.chair` keys at `0600`). `holon keys secure` exists for exactly this and reports the same class of finding.

---

### Appendix — commands that exist and were run for this report

`status`, `queues`, `window --hours 1`, `window --hours 2`, `window --hours 168`, `metrics`, `metrics --days 7`, `metrics --days 30`, `metrics --days 90`, `metrics --dept executive --days 30`, `doctor`, `audit walk`, `task list --status blocked`, `task list --status needs_input`, `task list --stages --stage approve`, `task list --assignee … --stages`, `task list --dept … --stages`, `emp list`, `dept list`, `dept roles tools`, `dept entrypoints tools`, `hr review emp_…`, `events --limit 5`, `events --id …`, `dispatches --limit 200 --dept tools`, `automation list`, `automation show …`, `lifecycle gates`, `lifecycle list` (refused, ro), `lifecycle dedup` (refused, ro), `lifecycle dossier` (refused, ro), `census` (refused, ro), `manifest list` (refused, ro), `manifest review` (refused, ro), `variation list` (refused, ro), `watchdog` (refused, ro), `cap graph`, `cap audit`, `capability list`, `kb list`, `charter authority`, `charter autonomy`, `audit samples`, `guards`, `memory search`, `memory show`, `memory history`, `recall`, `ad find`, `scope`, `keys list`, `whoami`, `plan show`, `plan queue`, `run show`, `help`.