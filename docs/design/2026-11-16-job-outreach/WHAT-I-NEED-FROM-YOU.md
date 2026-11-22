# WHAT I NEED FROM YOU

**Date:** 2026-11-20
**Purpose:** the short list of things only you can do, in the order that unblocks the most.

Everything else on the outreach plan is either done or in progress on my side. These are the
items where my progress is genuinely gated on you — not "would be nice", but *cannot proceed*.

---

## 1. One supervised live submit (G1) — 30 minutes

**Why it's first.** The system has **1,103 attempts, 141 marked "submitted", and zero confirmed**.
Every one of those rows means "we clicked and nothing threw". Until one submission runs with you
watching, the confirmation probe has never been tested against a site's real response — and every
downstream number (refusal rate, apply rate, follow-up cadence) inherits that uncertainty.

**What I need:** you, present, for one application on a real posting.

**What I do:** drive the browser, fill the form, and narrate each step.

**What you do:** watch the actual site and tell me what really happened — did it submit, or did it
just look like it did?

**What we get either way:** the first confirmed submission, *or* a specific defect in the probe.
Both are progress; neither is available any other way.

**Risk:** low. This is the first real send, so we pick one posting deliberately rather than letting
the queue choose.

---

## 2. The kill-browser drill (G6) — 10 minutes

**Why it pairs with #1.** It proves the ledger records uncertainty honestly. If I kill the browser
mid-submit and the log says `sending…` rather than `submitted`, then a crash can never masquerade
as a success. If it says `submitted`, the ledger is lying and everything downstream is wrong.

**What I need:** you to kill the browser window at a specific moment I'll call out.

**What I do:** start a submit and pause at the click.

**What you do:** close the browser.

**Then I read the ledger** and we see which of the two it says.

---

## 3. The résumé extraction — 45 minutes

**Why it's the quality ceiling.** The employer-POV screen came back **0 YES / 7 MAYBE / 4 NO**, and
the cause is singular: **116 of 116 project bullets are lines-of-code and test counts.** Zero
users, zero uptime, zero revenue, zero before/after. No amount of pipeline work fixes that; it caps
every response rate.

**I cannot invent those numbers.** That's the whole point — a fabricated metric is worse than LOC,
because one failed check kills the document.

**What I need:** ~18 projects × 4 questions.

1. Who used this, and what did they do with it? *(strangers only — teammates don't count)*
2. What number moved, and from what to what?
3. What broke that you then fixed?
4. Can a stranger click something? *(repo, package, live URL)*

**"I don't have that number" is a valid answer** and produces a different bullet, not a fabricated
one. Some projects will come out thinner and more honest; that's correct.

**What we get:** a corpus that can actually earn a reply.

---

## 4. A decision on the git question — 5 minutes

`genome doctor` reports career-pipeline's `STATUS.md` as stale (last touched 2026-10-21). Now that
the instance has hourly autocommit, this will keep decaying unless something writes it.

**Two options:**

- **(a) Accept it.** Drop the staleness check for departments, on the grounds that a department's
  status file is narrative, not state.
- **(b) Make it structural.** Have the verify stage append a line to `STATUS.md` when work closes,
  so the file cannot go quiet while the department moves.

I lean **(b)** — it's the difference between a document someone remembers to update and one that
updates because the pipeline ran.

---

## 5. A decision on the judge lane — 5 minutes, and probably "do nothing"

The classifier's primary lane was rate-limited; the pool has since reset and it answers again.
Measured judge volume is **under 20 calls/day** against a 1M-token/day allowance.

**My recommendation: do nothing.** Paying for quota to solve a problem that only my own probing
created would be the wrong call. Revisit if volume grows.

**What I need from you:** confirmation that's acceptable, so I can stop treating it as open.

---

## Not blocking, for your awareness

**The evidence for all 1,103 attempts is unreachable.** I measured it: **0 of 966 evidence paths
resolve from this host.** They live on the VPS, under a `ventures/` tree that no longer exists
there either. So no row in the ledger — failures, submissions, captchas, the 99 unconfirmed — can be
inspected from here. Re-running is now the only forensic path, which is why #1 matters more than it
looks.

**A peer session broke the kernel briefly.** `holon/cli.py` had a stray `)` that made every
`python3 -m holon` invocation fail, including the smoke and the heartbeat. It was fixed by that
session within minutes. I did not touch it, and I verified my own changes independently rather than
attributing their breakage to myself — or mine to them. **Worth knowing that the launcher runs the
working tree, so any uncommitted kernel edit is live on the next 2-minute tick.**

**I finished the legacy-path cleanup.** Zero references to `/home/VPS_USER`, `organism/organism`,
`ventures/`, `foundations/` or `swarm/task-grid` remain in any live code, config, or unit file —
across 133 files, verified by grep and committed. Smoke is unchanged at **80 ok / 1 warn / 0 fail**.

I deliberately did **not** rewrite dated audit and research records under `docs/` and `research/`
that mention the old tree. Those are historical evidence of where a measurement came from; editing
them would falsify the audit trail. Say the word if you want them scrubbed too and I'll do it as a
separate, clearly-labelled pass.

---

## The shortest path to done

1. **#1 + #2 together** (40 min) — converts "we clicked" into "it submitted", and proves the
   ledger can't lie about it.
2. **#3** (45 min) — lifts the ceiling on every response rate.
3. **#4 + #5** (10 min) — two decisions, then I stop asking.

That's about **95 minutes of your time** to unblock everything on the outreach plan that needs you.