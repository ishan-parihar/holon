---
status: proposed
date: 2026-11-26
description: "The remaining gaps after the surface hardening: the approval queue's real size, the local web console the operator asked for, and two imports that were measured rather than assumed."
tags: [audit, plan, ponytail, surface, web, imports]
---

# What is left, in the three buckets

**Status:** shipped · **Date:** 2026-11-26
**Load assumed:** one operator, one loopback console, one Chair approving a queue that is 23 deep,
not 134. Process model: one process at a time per surface, two surfaces.

## §0 Three corrections to my own earlier figures

**C-1. The queue is 23, not 134.** Measured 2026-11-26, three consecutive runs of
`holon plan queue --json`: 23 rows, every one at `approve`, all in ONE department, oldest
`2026-11-22T22:47`. The 134 figure was real when measured earlier the same day; 111 left since, and
the last 30 kernel events carry no approve verb, so I cannot attribute who cleared them. **Every
number in this plan rests on 23.** A single-department queue that old points at an authority or
notification gap rather than a throughput gap — which is a different and cheaper fix than a console.

**C-2. There is already a loopback HTTP server in this repo.** I said there was none.
`adapters/notion/holon_notion.py:54,904` runs a `ThreadingHTTPServer` bound to `127.0.0.1`,
answering only on a secret path with a `MAX_EVENT_BYTES` cap, `log_message` silenced. That is the
exact pattern the console needs, already in production, stdlib-only. Row W-1 copies it rather than
inventing it.

**C-3. Chair authentication is a PROCESS boundary, not a session boundary — and that is the
finding, not a footnote.** Measured with `HOLON_CHAIR_KEY`, `HOLON_KEY` and `HOLON_RUN_TOKEN` all
unset: `whoami` returns `{"principal":"chair"}` and `plan approve <bogus ref>` *clears the actor
gate* (it dies on ref lookup, not on auth). `Auth.principal()` in `holon/execution/security.py`
compares sha256(key) with `hmac.compare_digest` and `_allowed()` gives `kind=="chair"` a blanket
`return True` for every command. The Chair key is a 0600 file; only its hash is in the database.

**The consequence.** Any process running as this OS user *is* the Chair, with no per-caller proof.
The CLI takes no `--chair-key` flag. The only per-identity Chair seam is `[chair] channels` — a
chat-channel allowlist holding one Telegram identity. A loopback console is the first surface where
this becomes dangerous rather than merely untested, because a loopback page is the first place a
*remote* input (an XSS payload in the page itself) reaches a process that holds Chair authority.
LAN-bind would hand every host on the network `plan approve`, `hr fire`, `config set` and
`restore` from any unauthenticated POST.

This predates the console and is not caused by it. It is on the list because the console cannot be
built safely on top of it.

---

## §1 Bottlenecks, fragmentations, integration gaps

### W-0 · The kernel has no per-request Chair proof, so any new surface gets Chair authority for free

**What this is:** `Auth.principal()` hashes one key and every chair-kind command returns True. The
key is a file the running user can read; there is no session, no per-request credential, no scope.

**Problem:** measured — with every token env var unset, `whoami` says `chair` and `plan approve`
clears the actor gate. The CLI offers no `--chair-key` flag and the only per-identity seam is a
chat-channel allowlist. So the console in W-1 would be the first surface where an injected script
(or, if ever LAN-bound, any LAN host) holds full Chair authority with nothing to prove.

**Fix:** the console carries its own per-session proof — a random per-session token, a `Host`/
`Origin` allowlist of `127.0.0.1`, and a confirm step on the destructive verbs. Twelve lines in the
handler, not a kernel change. Recorded here rather than in the kernel because law 2 puts harness
specifics in `adapters/`.

**If we skip it:** the console is built on an authority with no boundary, and the first XSS on that
page gets `hr fire`, `config set` and `restore` for free.

### W-1 · The console has no HTTP view at all

**What this is:** the kernel answers in JSON on stdout and nowhere else; the operator's only live
surfaces are two Telegram bots, one of which has cost more days than any other component.

**Measured, so the design is not a guess:**

- **All three panes already have commands.** Approvals = `plan queue` (a 37-key row, actor `any`).
  Needs you = `status` + `digest` (chair) + `task list --status needs_input`. Health = `doctor` +
  `queues` + `metrics` + `cap graph`. Every one speaks `--json`.
- **Every button already exists** with a declared actor class: `plan approve|reject|grade`,
  `task answer|replan`, `verify` (chair); `msg reply|ack` (employee).
- **Latency decides the shape.** `plan queue` 0.183s, `digest` 0.209s, `queues` 0.194s,
  `status` 0.350s — so per-keystroke CLI calls are affordable. `doctor` is **4.515s** and must be
  polled on a ~30s timer, never per render.
- **`plan queue` has no `age` field.** Derive from `created_at`, or W-2's escalation is unrenderable.
- **Reads must stay `--mode ro`**, or every read opens the write door and takes the migration path.
- The heartbeat is best read from `<instance>/.clock/last_tick` directly: `holon watchdog` *writes
  an incident* when stale and `doctor` only names a heartbeat that is already dead.

**Fix:** `adapters/web/` — one `ThreadingHTTPServer` copied from `holon_notion.py:904`, bound to
`127.0.0.1`, one checked-in static HTML+JS page, three panes. Read paths shell `holon … --json`;
write paths shell the existing command. No framework, no Node, no build step.

**If we skip it:** the 23 approvals keep waiting four days, and the only way to move them is the
Telegram surface the operator has called non-functional.

### W-2 · One department's approvals sit for four days and nothing escalates

**The case:** all 23 waiting plans are in `dept_01M4R96CA77Q0570KDAX5PN99F`, oldest 2026-11-22.
The 2026-11-25 architecture round named approve-queue starvation the top bottleneck with "no
criticality key, no parent walk, no authority scope, no notification, no escalation SLA".

**Fix:** the escalation sweep first — a row's age against its department's approver, answered by
`holon doctor` as a finding, which is the mechanism the operator already reads. One screen named
after that can come later; the escalation is the fix, and the console is only its view.

**If we skip it:** the console renders a queue that nobody is told is rotting. A dashboard that
shows a problem without escalating it is a status page.

### W-3 · The jcode runtime seam is stale in two directions

H11 scores jcode **0.99.0** at 1/5; the live runtime is **1.1.2** (pids measured 2026-11-25). And
the ACP `session/prompt` runs `deepseek-v4-flash` regardless of `--provider-profile`, failing with
`400 … not available on your plan's API access`.

**Fix:** re-score against the live binary and record the two failures separately — a stale score and
a model-routing defect are different rows.

---

## §2 Redundancy consolidation

### R-1 · One department's queue is the whole queue

Not a code finding — a *signal* finding. 23 of 23 rows in one department means the other 33
employees' departments have nothing waiting. The console's default view must therefore be
department-scoped, or the operator sees a queue that looks systemic and is local.

### R-2 · Two systems of record for one audit chain

Bernstein's HMAC chain and Holon's hash-chained trail are the same idea in two dialects. The
finding is *not* to merge them — it is to record that any Bernstein adoption must reuse Holon's
chain (law 3, one writer) rather than run a parallel ledger.

---

## §3 Feature and operational upgrades

### U-1 · The claim manifest gains a `renderer` claim

`buttons`, `binding` and `config` already pass. A console adds a fourth: **every row the pane
renders carries the verb its button claims**. The driver grows a `renderer` probe that fetches each
pane's JSON and asserts the rendered action matches a command that exists.

### U-2 · AG-UI's envelope, not any framework

All four repos measured, and none is a dependency:

| repo | what it is | verdict |
|---|---|---|
| **openmotion** | an agentic *video studio* control plane — 7 studios, 287 templates, Postgres + Redis + S3 + a render worker. **Public 2026-11-17, v0.2.1, so 9 days old.** License unverified. | Not a candidate. Drop it from the comparison. |
| **OpenUI** | "a model emits this DSL" — the whole contract requires an LLM in the loop. | Not a candidate; you would hand-author a second DSL. |
| **A2UI** | agent streams validated JSON; React/Lit/Angular renderers. Node + Yarn 4 to build, three protocol versions side by side, 0.x. | The framework is out; its **capability-boundary schema** is in (row U-1). |
| **CopilotKit** | MIT, GA, v1.90.2, 38,981 stars, active release train — but needs Node at runtime and Next.js in the quickstart. | The stack is out; its **protocol** is in. |

**The one thing worth stealing, from the one that matters.** AG-UI's event envelope plus the
snapshot/delta state pair: `BaseEvent{type, timestamp, metadata, raw_event}`, a `STATE_SNAPSHOT` on
connect, then `STATE_DELTA` events that are RFC-6902 JSON Patch operations. That is ~40 lines of
stdlib Python (`json` + an `http.server` streaming response) and turns the console into a dumb
renderer over one flat envelope — the same envelope also carries the run's progress events, so the
kernel and the view agree on one wire shape. Quote taken verbatim from the generated schema freeze
at `ag-ui-protocol/ag-ui` `spec/1.0/proto-freeze.txt`.

### U-3 · Deterministic replay of the audit chain (Bernstein's named piece)

Bernstein's contribution is replay: non-determinism surfaces as a hash mismatch at the exact step.
Hand-writable in stdlib, tests first. This is an epic, not a row — it belongs on the register, not
in this plan's order.

### U-4 · The three imports, measured

| system | verdict | why |
|---|---|---|
| **openbot = OpenClaw** | **Do not adopt — law 10** | it *is* Stack B: the deployed container, the live `openclaw_gateway`. Importing its identity imports B. The lawful shape is `adapters/zeroclaw`, which exists. |
| **omnigent** | **Do not adopt** | harness-shaped, Python 3.12+ with a dependency tree; law 2 confines it to `adapters/`. Its real value (harness portability, multi-device collaboration) serves a many-user product. |
| **bernstein** | **Adopt a named piece** | its overlap is near-total (nodes/deps/phases ≈ the work graph, phase roles ≈ bylaws, approval gates ≈ the approve stage, HMAC ≈ the audit chain). Wholesale import crosses laws 1, 3 and 5. Adopt replay and run receipts, hand-written. |

---

## §4 Order

| # | row | why here |
|---|---|---|
| 1 | W-0 | the per-session Chair proof — the console cannot be built safely without it |
| 2 | W-2 | the escalation sweep — the queue is 23 deep in one department, and the fix is smaller than the dashboard |
| 3 | W-1 | the console, once the escalation tells the operator *which* queue to look at |
| 4 | U-1, U-2 | the claims and the envelope that keep the console honest |
| 5 | W-3 | re-score H11 and split the two failures |
| 6 | U-3 | the register epic, Chair-gated |

## §5 How each is proved

- W-0: a request with no per-session token is refused; a request with a foreign `Host` is refused;
  a destructive verb without the confirm step is refused. Each is a driver case, not a reading.
- W-2: a seeded approval older than its department's SLA produces a `holon doctor` finding naming
  the department and the age.
- W-1: the console's own driver — one real `--json` read, one real POST through `http.client`,
  asserted against the SQLite the command writes. No browser.
- W-3: `holon adapter test jcode` run against the live binary's version, recorded.
- U-1/U-2: the schema rejects a row whose verb names no command; the envelope's patch applier turns
  a `STATE_DELTA` into the same document a `STATE_SNAPSHOT` produced.

---

## §6 Execution record

| row | commit | ledger | what changed |
|---|---|---|---|
| W-0 | `9779369` | 299 | `tools/web_console.py` — the per-session Chair proof: token, Host allowlist, confirm |
| W-2 | `b798c37` | 300 | `_approve_age` in the doctor, gated on `[work] approve_sla_hours`, documented in BYLAWS §6 |
| W-1 | `3ae7bb2` | 301, 302 | `adapters/web/holon_web.py` — the loopback console, plus its README |

**Two defects found while building W-1, both now guarded.**

- **Every POST hung forever.** `do_POST` called `self._body()` twice, and the second call blocked on
  `rfile.read(Content-Length)` with the body already consumed. A hang, not an error, and one only the
  write path reaches — so every GET was green while every POST died. Read the body once.
- **The pane carried its own literal `chair`.** It is the kernel's first actor class, so the surface
  held a copy of a word the kernel owns; `surface.vocab` refused it and the fix imports
  `ACTOR_CLASSES`.

**A process failure worth recording.** While mutation-verifying the pane guard I restored the mutated
file with `git checkout` — on a file git had never tracked, so the command did nothing — and the
next test run read the mutant as a clean failure. The restore had never happened. The right move is
a `cp` from a backup taken before the mutation, and the backups are now explicit.

**Verified after the last commit:** 421 adapter tests green (the two failures are the pre-existing
live-schema pair, reproduced on a clean tree), `tests-first: ok`, strict lint **0 errors**, and the
console booted for real on a scratch port: page 200, session 200, and the four mutation probes all
fail as they should.

**What is NOT yet proved:** the console has not been driven against the live instance, and its Health
pane's 4.5-second `doctor` poll has not been measured in the browser. Both are ours to run next.