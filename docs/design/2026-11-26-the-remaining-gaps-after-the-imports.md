---
status: proposed
date: 2026-11-26
description: "The remaining gaps after the surface hardening: the approval queue's real size, the local web console the operator asked for, and two imports that were measured rather than assumed."
tags: [audit, plan, ponytail, surface, web, imports]
---

# What is left, in the three buckets

**Status:** proposed · **Date:** 2026-11-26
**Load assumed:** one operator, one loopback console, one Chair approving a queue that is 23 deep,
not 134. Process model: one process at a time per surface, two surfaces.

## §0 Two corrections to my own earlier figures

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

---

## §1 Bottlenecks, fragmentations, integration gaps

### W-1 · The console has no HTTP surface at all

**What this is:** the kernel answers in JSON on stdout and nowhere else; the operator's only live
surfaces are two Telegram bots, one of which has cost more days than any other component.

**Problem:** a command emitting `plan queue --json` with 23 rows and four available verbs
(`plan approve`, `plan reject`, `plan grade`, `msg reply`) has no view that renders it. The data and
the write operations both exist; the renderer does not.

**Fix:** `adapters/web/` — one `ThreadingHTTPServer` copied from `holon_notion.py:904`, bound to
`127.0.0.1`, one checked-in static HTML+JS page, three panes (Approvals, Needs you, Health). Read
paths shell `holon … --json`; write paths shell the existing command with the Chair key the process
already holds. No framework, no Node, no build step.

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

### U-2 · A2UI's capability boundary, as a schema not a dependency

A2UI's real contribution is a JSON-Schema catalog of the widgets the kernel may emit, validated on
both ends. Worth having; the framework that delivers it is not (Node + Yarn 4, three protocol
versions, 0.x). **Fix:** hand-write one small schema in `adapters/web/` stating the panes, the row
shapes and the four verbs, and validate the emitted JSON against it in the same test that drives
the page.

### U-3 · Deterministic replay of the audit chain (Bernstein's named piece)

Bernstein's contribution is replay: non-determinism surfaces as a hash mismatch at the exact step.
Hand-writable in stdlib, tests first. This is an epic, not a row — it belongs on the register, not
in this plan's order.

---

## §4 Order

| # | row | why here |
|---|---|---|
| 1 | W-2 | the escalation sweep — the queue is 23 deep in one department, and the fix is smaller than the dashboard |
| 2 | W-1 | the console, once the escalation tells the operator *which* queue to look at |
| 3 | U-1, U-2 | the claims and the schema that keep the console honest |
| 4 | W-3 | re-score H11 and split the two failures |
| 5 | U-3 | the register epic, Chair-gated |

## §5 How each is proved

- W-2: a seeded approval older than its department's SLA produces a `holon doctor` finding naming
  the department and the age.
- W-1: the console's own driver — one real `--json` read, one real POST through `http.client`,
  asserted against the SQLite the command writes. No browser.
- W-3: `holon adapter test jcode` run against the live binary's version, recorded.
- U-1/U-2: the schema rejects a row whose verb names no command.