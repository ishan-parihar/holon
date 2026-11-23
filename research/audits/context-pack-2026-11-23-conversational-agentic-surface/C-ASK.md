# C-ASK — the four decisions that block the build

Each is a decision the Chair has not made. Each names **who owns it**, **what it unblocks**, and
**the strongest argument against the recommendation** — stated at full strength by its own holder,
because a counter-proposal without its reasoning reads as already rejected.

A reviewer's job on this section is **not** to ratify these. It is to say which one is the
bottleneck, and whether any of them is the wrong question.

---

## ASK-1 · The hermes port: port the code, or port the mechanism?

**Owner:** the Chair's engineering judgement (with the reviewer's recommendation).
**Unblocks:** the entire conversational surface.

The operator's stated intent is a **code port**:

> "I wanted this feature to be ported the code directly from
> `/home/ishanp/Documents/github/my-projects/agentic-harness/external-repos/hermes-agent/`, but
> your previous self was unable to do so and deviated."

Two readings of "deviated", and they lead to different builds:

**(a) Port the module.** Take hermes-agent's agent-selection and concurrent-thread code as-is into
`adapters/`, adapted to holon's CLI. Fast if the module is self-contained; a dependency transplant
if it is not.

**(b) Port the mechanism.** Reimplement "select agent + N parallel threads" natively against
holon's own registry (`emp list`, `emp show`, `msg send/reply/inbox/thread`) and Telegram's forum
topics. Nothing foreign lands, so law 2 is untouched by construction.

**The argument against the recommendation, at full strength, held by the operator:** *"a
reimplementation is what 'deviated' meant last time."* If the operator asked for a port twice and
got a redesign twice, then a third redesign — however clean — is the same failure wearing a new
name. A reviewer that recommends (b) without addressing that history has not answered the question.

**What the pack carries to settle it:** §E-1's measured **size** (91,674 LOC, a 505-line channel
layer) and nothing else.

> **Corrected after the reviewer refused this paragraph.** Its first draft said the pack carries
> "§E-1's dependency table and §F-6's three call sites". §E-1 carries the size and **declares the
> dependency table PENDING**; §F-4 lists **six** signatures, not three. So **ASK-1 is not
> decidable from this pack.** The one reading the pack supports: *a 91,674-LOC system whose
> channel layer is 505 lines cannot be ported wholesale into a stdlib-only kernel.* The size half
> is settled; the mechanism half is not.

---

## ASK-2 · N topics or one switch?

**Owner:** the Chair. **Their answer is recorded: one topic per agent, in a supergroup.**
**Unblocks:** the state model, and therefore every screen.

The chosen shape needs four things the adapter has zero of (measured, `measure_pack.py` §6):

| needed | occurrences in the adapter today |
|---|---|
| `message_thread_id` | **0** |
| `createForumTopic` | **0** |
| `is_topic_message` | **0** |
| `forum` | **0** |

And one thing it has that must change: **pending state is keyed by `chat` alone**, so all N topics
in one group would share a single confirmation slot — a confirm armed in the `Rook` topic would be
consumed by the next message in the `Iris` topic.

**The argument against the recommendation, at full strength:** a supergroup changes the threat
model. Every employee the bot can reach is reachable from a chat the Chair shares with the bot;
group membership, topic permissions, and who can invite whom all become part of the security
surface, and none of it is the kernel's to enforce. The single-chat switch has none of that and is
one afternoon's work. A reviewer that waves this through as "the operator chose it" has skipped
the only question here with a security consequence.

---

## ASK-3 · What does "direct answers" mean, physically?

**Owner:** the Chair's expectation; the reviewer's to price.
**Unblocks:** whether the answer layer is retrieval, a model, or both.

The operator rejected the routing card:

> "I want direct responses if I want to know about something. Why the fuck why would I wait for
> immediate answers?"

Three readings, and they cost differently:

**(a) Retrieval over the kernel.** The message is parsed into a kernel query and the kernel's own
answer is rendered. Bounded, testable, no model. Answers the questions the kernel can express.

**(b) A model over the kernel's output.** The kernel answers, a model writes the sentence. Handles
"why", "compare", "what changed" — the questions (a) cannot.

**(c) A model with retrieval.** A model that calls the kernel's 92 MCP tools itself and composes.

**The argument against the recommendation, at full strength, held by the reviewer of the prior
round:** *"adding a free-form generated-reply loop over the same privileged adapter risks violating
deterministic state transitions"* — and the stronger form is law 2: this adapter runs with the
Chair's key, outside every sandbox, and `holon/` may name no harness. A model **inside** this
process is the one placement the laws forbid outright.

**The fact that makes this answerable rather than a matter of taste:** the operator's own
question — *"does our holon cli/mcp have all the features/capabilities required for the agents to
find out everything about everything?"* — is measured in §E-2: **93 tools** at HEAD `ee68821`
(92 at `5a16d10`), out of 198 commands.

> **Corrected after the reviewer refused this paragraph.** Its first draft said §E-2 provides
> "a named list of what they cannot answer". It does not: §E-2 carries **counts only**. The named
> gap list is in a separate capability audit completed while this round was being built, and it
> was never sliced into the pack.
>
> That omission decides this ask, so the honest statement is: **the pack does not yet contain the
> evidence to price ASK-3.** What it holds is the count (93), the law that governs placement
> (Law 2), and one measured blocker (§E-13: 6 reads refused under `--mode ro`). A reviewer must
> treat ASK-3 as **not in evidence**.

If the gap is small, (a) is enough. If it is large, (a) cannot satisfy "direct answers" and the
choice is (b) or (c) — a much bigger decision than this round has treated it as.

---

## ASK-4 · What is the dashboard's "complete"?

**Owner:** the Chair. **Their words:** *"a complete dashboard for previewing the operational
status and trajectory of the core os, and its departments."*
**Unblocks:** the dashboard's screen list, and whether it is a renderer or a different artifact.

> **CORRECTED BEFORE THIS ROUND WAS SENT.** This section's first draft said *"the kernel already
> computes trajectory"*. That is false and the pack now says so in §E-4a: there are **zero time
> buckets in the kernel**, `cycle_time_h_by_stage` is a single `AVG()`, and `holon metrics` has no
> `--since`/`--until`. **A trajectory cannot be rendered from any surface today.** The question is
> therefore no longer "which metrics does the dashboard show" but *"where does a time series get
> built, and by whom"*.
>
> That correction changes ASK-4 from a renderer question into a **kernel** one, and it is the
> single most likely thing in this pack to be wrong about.

What exists is **16 windowed snapshot groups**, each carrying its counter-metric:

```
agent_share  backlog  budget  cost_per_verified_result  cycle_time_h_by_stage
first_pass_rate  gate_latency_h  rejection_rate  repeat_count  research_reuse
rework_rate  rubric_agreement  verify_pass_rate  work_by_lane
```

The dashboard renders **none of them**. The live values a dashboard would show today:

| metric | value | n | counter-metric |
|---|---|---|---|
| `rework_rate` | **0.964** | 112 | `first_pass_rate` |
| `rejection_rate` | **0.606** | 426 | `gate_latency_h` |
| `gate_latency_h` | **17.56** | 426 | `rejection_rate` |
| `verify_pass_rate` | **0.188** | 16 | `rework_rate` |
| `backlog` | **758 ready, oldest 566.7 h** | — | — |
| `agent_share` | **0.94** | 2,769 | `first_pass_rate` |

**The argument against the recommendation, at full strength:** a *trajectory* is not a set of
numbers, it is a set of **differences** — this week against last, this department against that. A
dashboard that shows a single windowed snapshot with no comparison renders "what", never
"trajectory", and the operator would be right to call it incomplete again.

**And the correction makes that warning concrete rather than rhetorical:** the prior window does
not exist, so *building the dashboard cannot satisfy this ask*. Either the kernel grows a
time-bucketed query (a migration-free change to `metrics()`, plus a CLI flag), or the dashboard
calls `metrics()` N times with different windows and diffs — and the second is a lie waiting to be
caught, because it re-runs the same aggregation rather than reading a series.

**The candidate to attack is the question, not the plan:** should ASK-4 be *"what does the
dashboard show"*, or is the real first decision *"does this kernel keep history at all"*? Every
other ask on this page is cheaper than that, and if the answer is "no history", the dashboard is
blocked behind a kernel change the pack has not scoped.

---

## What is explicitly NOT in this section

The bot split (D-T1), the BotFather display-name change (D-T3), and the 96-character list cap
(D-T4) are all still open from the prior round. They are **not re-asked here**: D-T1 and D-T3 are
one operator action each and were never in doubt, and D-T4 needs a reading on the device, not a
review.
---

## ASK-5 · Is the bottleneck even on this page?

**Owner:** the reviewer, to rule on. **Unblocks:** the ranking of ASK-1 through ASK-4.

The pack's four asks all assume the constraint is the surface. §E-11 measures a different
constraint, and `holon doctor` reports it as an **error** rather than a warning:

| fact | value |
|---|---|
| approvals only the Chair can sign | **384** (G2: 279 · G3: 105) |
| highest authority any active employee holds | **G1** — Tess |
| active employees | 20 of 29 |
| departments with unfilled role slots | **3** — executive, pioneer, ops |
| ready stages | **768**, oldest **567.8 h** (23.7 days) |
| dispatches refused in the last hour | **241 of 249** — *"the only work it could claim is held by the circuit breaker"* |

The operator's own framing invites this reading: *"in case the ops are not working as intended."*
They are not. And no amount of conversational surface changes that — it changes how fast the Chair
can act on a queue that **structurally cannot drain**, because the grading floors that produce G2/G3
sit above every employee's authority, and three departments have nobody in them at all.

**The strongest argument against putting this on the same page as the four asks:** it is not a
surface question at all. It is `hr authority` and hiring. A reviewer who ranks it first is answering
a question the pack's four asks did not pose — and may be right to.

**The strongest argument for it:** every one of the four asks is *downstream* of it. A conversational
surface built for an org whose queue cannot drain is a faster way to watch the same blockage. If the
reviewer names ASK-5 the bottleneck, the honest build order is: surface that **reports the authority
gap** first (cheap, and it is the thing the Chair cannot see), then the conversation.

**The pack takes no position.** The reviewer is asked to rule on it in R5.
