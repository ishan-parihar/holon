# REVIEWER PROMPT — rank the work, name the bottleneck

You are auditing a **planning pack**, not continuing anyone's work. You have no session history.
Everything you need is in the pack; everything in the pack is a **CLAIM TO AUDIT, not ground
truth**. Where the pack asserts something its own tables do not support, say so. Where the pack
asks a question its evidence cannot answer, answer: **not in evidence.**

This pack must be answered **from the pack alone**. Do not search the web, do not assume a
technology that is not named here. If a question needs something outside these sections, that is
the finding.

## The system, in one paragraph

Holon is a two-stack agent operating system. **Stack A** is this repository: a stdlib-only Python
kernel (197 registered commands, 35 groups) with a long-running **Telegram adapter** that puts the
Chair's organisation on a phone. **Stack B** is the operator's separate production runtime;
hermes-agent — the operator's named source for the port they want — lives under Stack B's tree.
Law 10 of the pack's §D-LAW says the two stacks share vocabulary and nothing else, and a finding
about one is never evidence about the other.

The phone currently exposes **8 slash commands out of 198 (4.0%)** and **13 screens**. The
operator's complaint that opened this round: *"there is no interactivity, and I have never felt
whole and complete in using this surface area to understand and navigate our aos."*

## The five rulings I need

These are not evenly weighted. Answer them in this order and **rank them** — I need to know which
one is the bottleneck, because building the wrong one first is the expensive mistake here.

**R5 — ASK-5: is the bottleneck on this page at all?** §E-11 measures **384 approvals only the Chair
can sign**, a **G1** ceiling on every active employee, **3 departments with unfilled role slots**,
and **241 of 249 dispatches refused in the last hour**. The pack takes no position on whether that
belongs beside the four surface asks. Rule on it, and if it is the bottleneck, say what the surface
should do about it — because a conversational surface over a queue that cannot drain is a faster way
to watch the same blockage.

**R1 — ASK-1: port the code, or port the mechanism?** The operator asked twice for the hermes
multi-agent chat feature to be *"ported the code directly"* and twice got a redesign, which they
call *"deviated"*. §E-1 measures the source at **91,674 LOC** with a **505-line** channel layer.
Is "port the code" achievable at all, or is the operator asking for something that cannot be done
as stated? If it cannot, **say so plainly and say what the honest substitute is** — and address
the history, because a third redesign is the failure they already named.

**R2 — ASK-2: is one-topic-per-agent the right shape?** The operator chose a supergroup with one
forum topic per agent. §F-2 shows the concrete cost: `self.pending` is keyed by chat id alone, so
all topics would share one confirmation slot. Is that a day's refactor, or is the *shape* wrong?
Name the security consequence of a shared group, if there is one.

**R3 — ASK-3: what can "direct answers" physically be?** The operator rejected a menu with
*"I want direct responses if I want to know about something."* §E-2 says the kernel exposes **92
MCP tools**. Is 92 tools enough to answer arbitrary questions **without a model**? If not, name
the smallest thing that is. Law 2 forbids a model inside `holon/` or this adapter — say whether
that law permits the alternative you propose, and where the alternative would have to live.

**R4 — ASK-4: is a windowed snapshot a "trajectory"?** This ask was **corrected before sending**
and the correction is the point. The pack's first draft said the kernel computes trajectory; §E-4a
now shows there are **zero time buckets in the kernel**, `cycle_time_h_by_stage` is one `AVG()`, and
`holon metrics` has no `--since`/`--until`. So: is a *kernel* change required before any dashboard
can show a trend, and if so is that the real first decision? Do not answer the version of this
question the first draft asked.

## The lenses (§G-LENSES) are mandatory, not decorative

Apply all four and report each by name:

- **L1 coverage** — name the capability class whose absence most blocks "run the organisation
  from the phone", and whether the kernel or the phone is missing it.
- **L2 seam** — §F-ANALYSIS names six signatures a thread model must enter. Name the one place
  this design is wrong in a way that adding the feature will not fix.
- **L3 contradiction** — the pack contains at least four places where a claim and a measurement
  disagree. Name the one that would cost the operator most to discover from a phone, and give the
  honest rendering.
- **L4 dependency** — draw the dependency graph among R1–R4, name the bottleneck, and state the
  answer to R1 that would make the cheapest build the wrong one.

## What I will do with your answer

I will verify each finding against the tree before adopting it, the way the prior round's
`VERIFICATION.md` did — which retracted two of my own claims and kept the reviewer's. A finding
that is wrong will be recorded as wrong. A finding that is **not in evidence** will stay open
rather than be quietly dropped.

## Output contract

For each of R1–R5, exactly these four lines:

```
R<n> VERDICT: <one of: SOUND AS STATED | WRONG QUESTION | NOT IN EVIDENCE | DEPENDS ON R<m>>
R<n> RANK: <1..4, where 1 is the bottleneck>
R<n> REASON: <three sentences maximum, naming the section and the figure you used>
R<n> IF WRONG: <the question I should have asked, in one sentence>
```

Then the four lenses, each with one finding and the section it came from.

**And one thing I need you to refuse.** This pack contains at least one place where a claim and a
measurement disagree — §E-4 said the kernel computes trajectory, and §E-4a says it does not. If you
find another, name it and **stop relying on it**. Do not average the two sides.

Then a closing block:

```
BOTTLENECK: R<n>
CHEAPEST WRONG BUILD: <the one-line version>
WHAT I WOULD BUILD FIRST: <one sentence>
```

No preamble, no summary of the pack back to me, no encouragement.

---

**Length.** 56,984 bytes ≈ 18.2k tokens, well inside the window. You have room to think; use it
on R1 and R4, which are the two where the pack's evidence is thinnest.