# E-EVIDENCE — what was measured, when, and what it bounds

Every figure below is produced by `measure_pack.py` (beside this spec) and is re-derivable by
running it from the repository root. **Read-only:** every kernel call carries `--mode ro`.

Measured **2026-11-23, 19:44–20:5x IST**, against `$HOLON_HOME = /home/ishanp/holon`, re-derived at
HEAD `ee68821`. **The tree is edited live by peer sessions**, so every count below carries its HEAD
and the derivation that produces it. The two counts that moved mid-round:

| | at `5a16d10` | at `ee68821` | why |
|---|---|---|---|
| registered commands | 197 | **198** | a peer added one |
| MCP tools | 92 | **93** | derived from the registry, so it follows |

A figure here that disagrees with a fresh `measure_pack.py` run is the tree moving, not a slip —
the script is the authority.

---

## E-1 · The hermes-agent source (ASK-1's input), measured directly

`/home/ishanp/Documents/github/my-projects/agentic-harness/external-repos/hermes-agent/`, measured
2026-11-23 20:33 IST.

| measure | value |
|---|---|
| repository size | **1.5 GB** |
| `.py` files, all | **2,229** |
| `.py` files, excluding `tests/` | **91,674 LOC** |
| `tests/` | **9,147 files** |
| largest packages | `hermes_cli` 886 · `agent` 477 · `gateway` 410 · `tools` 398 · `persistence` 169 · `tui_gateway` 130 |

The candidate mechanism lives in `gateway/`, which is a per-platform **channel directory and
router**:

| file | lines | what it is |
|---|---|---|
| `gateway/channel_directory.py` | 505 | the channel registry: enumerate, alias, qualify labels, build from sessions |
| `gateway/platforms/base.py` | — | the platform adapter interface (Slack, Discord, and others) |
| `gateway/approval_actor.py` | — | whose identity an approval is attributed to |
| `gateway/authz_mixin.py` | — | the authorization check on a platform message |

The concurrency primitives (`asyncio.gather`, `ThreadPoolExecutor`) appear in
`gateway/platforms/webhook_coalesce.py`, `gateway/platforms/api_server.py` and
`gateway/active_lease_io.py` — that is, the parallelism is in the **platform layer**, not in a
conversational thread model.

**What this bounds, and what it does not.** It bounds ASK-1's *size*: a 91,674-LOC system whose
channel layer is 505 lines cannot be "ported" wholesale into a stdlib-only kernel — that is an
adoption of a platform, not a port of a feature. It does **not** yet identify the minimal
agent-selection-plus-threads core, and it does not yet give the dependency verdict per file.

> **Still pending:** the per-file dependency table (holon has it / has nothing / must live in
> `adapters/`) and the ranked top-3 portable cores. A reviewer must treat the *mechanism* half of
> ASK-1 as undecidable and say so; the *size* half is settled by the table above.

## E-2 · The kernel's surface, and how much of it the phone reaches

| measure | value | derived by |
|---|---|---|
| registered commands | **198** | `len(REGISTRY)` (197 at `5a16d10`) |
| chair-class | **93** | `c.actor == vocab.CHAIR` |
| chair-class **mutating** | **85** | `c.mutates` |
| employee-class | **16** (12 mutating) | `c.actor == "employee"` |
| command groups | **35** | `c.path[0]` |
| MCP tools exposed to agents | **93** | `len(mcp.tools())` (92 at `5a16d10`) |
| agent-visible commands | **93** | `len(mcp.agent_commands())` |
| **slash commands on the phone** | **8** | `"/approvals" "/board" "/cancel" "/digest" "/help" "/msg" "/start" "/status"` |
| **verbs reachable from the phone** | **8 of 198 = 4.0%** | ratio of the two rows above |

The 93 MCP tools and the 93 agent commands are **the same set**, derived once by
`agent_commands()` and consumed by both the MCP fence and the broker's — one derivation, so an
agent's reach does not depend on its transport (`holon/mcp.py`).

## E-3 · Who the organisation is

**29 employees, 9 heads of department, 10 departments.** The HODs, from `emp list --json`
(`is_head` is a real column):

| HOD | title | department |
|---|---|---|
| Ava | Chief Executive Officer | `dept_01M4R96` |
| CAR-lead | Head of the Route | `dept_01M5QX2` |
| LoO Lead | Community Lead | `dept_01M79F0` |
| ARC-lead | Head of the Route | `dept_01M5QY0` |
| FRE-lead | Head of the Route | `dept_01M5QXY` |
| OPP-lead | Head of the Route | `dept_01M76PT` |
| Iris | Head of OSS Growth | `dept_01M76BW` |
| Rook | Head of Platform Ops | `dept_01M76NB` |
| Tess | Head of Tools | `dept_01M4RAJ` |

Each HOD owns stages `shape / approve / retro / repair`. The board is therefore **9 doors plus the
CEO**, and the phone offers none of them as a conversation target.

## E-4 · What the organisation is doing, and its trajectory

`status --json`:

```
work: {"cancelled": 345, "done": 1678, "failed": 96, "needs_input": 12, "open": 697}
awaiting_chair: 381   employees: 29   departments: 10
ready (cap 400): approve 192 · research 111 · retro 59 · plan 37 · verify 1
```

**The backlog is the headline and the phone cannot show it honestly:** the board caps its fetch at
300 rows (`measure_pack.py` §3 reads 400 of a larger set), and `metrics` reports **757 ready
stages with an oldest age of 566.9 hours — 23.6 days.**

`metrics --days 30` returns **16 metric groups**, each pairing its counter-metric:

| metric | value | n | counter-metric |
|---|---|---|---|
| `rework_rate` | **0.964** | 112 | `first_pass_rate` |
| `rejection_rate` | **0.607** | 427 | `gate_latency_h` |
| `gate_latency_h` | **17.52** | 427 | `rejection_rate` |
| `verify_pass_rate` | **0.188** | 16 | `rework_rate` |
| `first_pass_rate` | **1.0** | 3 | `verify_pass_rate` |
| `repeat_count` | **317** | 2,607 | `first_pass_rate` |
| `research_reuse` | **0.352** | 5,594 | `first_pass_rate` |
| `agent_share` | **0.94** | 2,773 | `first_pass_rate` |
| `cost_per_verified_result` | **None** | **0** | `verify_pass_rate` |
| `rubric_agreement` | **None** | **0** | `verify_pass_rate` |
| `work_by_lane` | `fast 3 · full 2604 · script 166` | — | — |
| `cycle_time_h_by_stage` | approve 0.04 · execute 0.11 · plan 0.11 · repair 0.09 · research 0.12 · retro 0.12 · shape 0.0 | — | — |

Two `None`s with `n=0` are **blind sensors**: `cost_per_verified_result` and `rubric_agreement`
read as "free" and "in agreement" and mean "unmeasured" (`service.py` says so in its own comment).
A dashboard that renders them without the denominator would lie.

**The dashboard renders none of these 16 groups.** The 13 screens (§E-5) contain no metric.

## E-5 · What the renderer owns

**13 screens**, from `render.py`:

```
approvals board health home inbox incidents item messages people route thread window
```

`render.py` = 1,096 lines / 49,979 B. `holon_telegram.py` = 1,439 lines / 83,588 B.

## E-6 · The topic gap (ASK-2)

The adapter's total knowledge of Telegram's forum-topic API:

| term | occurrences in `holon_telegram.py` |
|---|---|
| `message_thread_id` | **0** |
| `createForumTopic` | **0** |
| `is_topic_message` | **0** |
| `forum` | **0** |

And one structural blocker:

- **pending state is keyed by `chat` alone** (`self.pending[chat]`) — so N topics in one supergroup
  would share one confirmation slot. A confirm armed in one topic is consumed by the next message
  in another.
- the chat is resolved from `msg.get("chat")` and `cb.get("message", {}).get("chat", {})` — a
  callback's chat is the message's chat, which is correct today and unchanged by topics.

## E-7 · The identity gap (ASK-2's other half)

| measure | value |
|---|---|
| adapter's `--as` occurrences | **0** |
| identity resolution path | `chair-check` only (4 call sites) |
| `vocab.ACTOR_CLASSES` | `('chair', 'employee', 'intake', 'any', 'kernel')` |

The kernel's own refusal, guarded by a test
(`TheChannelIsReachableFromTheCli.test_the_chair_naming_itself_as_an_employee_is_refused`):

> "`--as chair` from the Chair is not an employee id: it produced `emp:chair`, which no employee
> key resolves to and which every later reader would treat as a body."

**So impersonation is closed by the kernel, not by the adapter.** Whatever "change the employee I
interact with" becomes, it is a *conversation target*, and the Chair's key stays the Chair's.

## E-8 · The intervention surface the phone cannot reach

Chair-class verbs by group, none of which appears on the phone:

| group | n | verbs |
|---|---|---|
| `hr` | 8 | activate authority fire hire key pause reassign set-driver |
| `task` | 5 | answer cancel replan retry supersede |
| `lifecycle` | 5 | adopt promote release retire testing |
| `schedule` | 5 | add command cron disable enable |
| `automation` | 4 | adopt reconcile retire scan |
| `plan` | 3 | approve grade reject |
| `incident` | 1 | waive |

The operator's §1 answer selected a subset of these — the intervention verbs — and the phone
reaches **zero** of them.

## E-9 · The doctor contradiction

| check | what it reads | what it says right now |
|---|---|---|
| `telegram.buttons` | `systemctl --user is-active holon-telegram-dashboard.service` **only** | **error** — "NOTHING answers their taps: ... is 'not running'" |
| the adapter's heartbeat | the file the adapter writes **every poll** | 15 s old, `errors: 0`, live pid |

Both cannot be true. The heartbeat is written by the code that answers the taps, so **the poller
is alive and `telegram.buttons` is a false error** — or the heartbeat is stale and the error is
right. The check that a human reads is the one that disagrees with its own heartbeat.

This is not hypothetical. It is the mechanism behind the operator's 2026-11-23 report: the tap
history was incoherent because the serve was running Nov-19 code while three rounds of button
fixes shipped under it.

## E-10 · Sizes and the bound on each

| artefact | lines | bytes |
|---|---|---|
| `adapters/telegram/holon_telegram.py` | 1,439 | 83,588 |
| `adapters/telegram/render.py` | 1,096 | 49,979 |
| **this pack** | **56,984 bytes ≈ 18.9k tokens** | — |

**What this evidence does NOT bound:** it says nothing about whether a topic model is the right
one (ASK-2), nothing about hermes-agent (E-1, pending), and nothing about the operator's actual
reading experience on a phone (ASK-4 needs a device).
---

## E-4a · A trajectory does not exist, and this is a KERNEL gap, not a surface gap

**Corrected during the round, against this pack's own first draft.** §E-4 below says the kernel
"computes trajectory" and "the dashboard renders none of it". The first half is false, and the
distinction decides ASK-4.

`cycle_time_h_by_stage` is a **single `AVG()` over the whole window**, grouped by stage:

```sql
SELECT t.stage, avg((julianday(r.ended_at)-julianday(r.started_at))*24)
  FROM runs r JOIN tasks t ON t.id=r.task_id WHERE r.status='succeeded' AND {where}
 GROUP BY t.stage
```

Measured across the kernel: **zero time buckets.** No `GROUP BY date(...)`, no `strftime` bucketing,
no `_by_day` / `_by_week` / `time_series` / `bucket` anywhere in `holon/`. And `holon metrics` has
**no `--since` / `--until`** flag on the CLI (`arg("--since")` appears 0 times), even though
`Kernel.metrics()` accepts both parameters for its two internal callers (the Assay and the retro
loop).

So a **trajectory is not renderable from the kernel today**, by any surface, however good. What
exists is **N independent snapshots**, each a windowed aggregate; a trend would have to be built by
calling `metrics()` repeatedly with different `since`/`until` and diffing the results — a kernel
change (a time-bucketed query, or a CLI that takes a window), not a renderer one.

**This is the pack's most load-bearing correction.** A reviewer told "the dashboard renders none of
the 16 metric groups" would rank the dashboard first. The truth is that even a perfect dashboard
renders 16 numbers, and none of them is a trend.

## E-11 · The finding that reframes the whole round: the Chair is the only signer

`holon doctor` reports this itself, and it is not a surface defect. Verbatim:

> **ERRO `approvals.unreachable`** — 384 ready approval(s) sit at a grade no employee can sign
> (G2: 279, G3: 105), so every one routes to the Chair: **the highest authority any active employee
> holds is G1** (Tess), and the grading floors that produce these grades — script-lane work and
> novel task classes among them — sit above it. The queue grows without bound and **no code path
> can clear it**. Either widen an employee's authority (`holon hr authority <emp> <class> <grade>
> <reason>`) or lower the floors; both are the Chair's.

Verified independently, read-only:

| measure | value |
|---|---|
| `plan queue --approver all` | **386** rows |
| by grade | **G1: 2 · G2: 279 · G3: 105** |
| active employees | 20 (of 29) |
| highest active authority | **G1** — Tess |
| the Chair's own queue | **384** — every row above G1 |

And three departments are **roster-incomplete**, so their ready work is unclaimable forever
(`slots.vacant` ×3, verbatim):

- **executive** — cannot perform `repair`, `retro`; its profile declares `charter (steward, needs 1)` and nobody fills it.
- **pioneer** — cannot perform `approve, execute, plan, repair, research, retro, verify`; declares `lead / maker / checker`, nobody fills them.
- **ops** — cannot perform `approve, execute, plan, repair, research, retro, verify`; same three unfilled roles.

**What this bounds.** The operator's complaint is *"it is not just about conversation, but about
manual ops, engineering, and architecting, in case the ops are not working as intended."* The ops
are not working as intended **because of the org chart, not the phone**: 384 items have exactly one
possible signer, and 3 departments have nobody in them. A perfect conversational surface would let
the Chair clear the queue faster, one tap at a time — and the queue would still grow, because the
grading floors sit above every employee.

**A surface that reports this is worth more than a surface that reports counts.** The dashboard's
first screen should arguably be the one that says *"384 items can only ever reach you, and here is
the authority gap that causes it"* — because that is the fact the Chair cannot see from the current
eight screens, and it is the one that turns "the org is slow" into "the org is structurally
blocked".

## E-12 · The cost column is empty, so any cost line in a plan is built on nothing

| measure | value |
|---|---|
| `cost_per_verified_result` | **None** |
| `n` | **0** |
| tokens (30 d) | **26,210,659** |
| `doctor` `metrics.unpriced` | **9 occurrences** |

Tokens are real; dollars are not measured at all. `metrics` returns `null` plus an `unpriced_runs`
count as the honest denominator's other half (`service.py` says so in its own comment). A dashboard
that renders `cost_per_verified_result` without that denominator reads as "free" and means
"unmeasured".

## E-13 · The read-only door is opt-in per command, so "can an agent read this" has two answers

`holon/cli.py` decides `--mode ro` per command. Six reads-in-substance declare `mutates=True` and
therefore return **rc=4 under `--mode ro`**:

```
lifecycle list · lifecycle dedup · lifecycle dossier · census · manifest list · variation list
```

Source inspection finds no `INSERT`/`UPDATE`/`DELETE` in their bodies. So the same question gets a
different answer depending on the door: an agent over MCP/broker reaches them on the **write** door,
and a `--mode ro` caller cannot reach them at all. **Any phone plan has to name its transport**,
because "the phone can read X" is true or false depending on which door it uses.

## E-14 · The Chair is whoever can read a key file

`whoami` returned `"principal": "chair"` on **every** call with no token and no key in the
environment: `security.py` falls back to `~/.config/holon/keys/<instance>.chair`, and this shell
owns that file. The file is 0600 and `keys/` is 0700, but the parent `~/.config/holon/` is 0770 with
a default ACL granting the agent user `rwx`, and `keys.quarantine/` holds **454** quarantined
`.chair` keys under the same ACL. `holon keys secure` exists for exactly this. **Reported as a fact,
not as a finding for this round** — it is a security matter with its own owner, and it bounds any
claim that "the Chair" is an authenticated identity on this host rather than a file.
