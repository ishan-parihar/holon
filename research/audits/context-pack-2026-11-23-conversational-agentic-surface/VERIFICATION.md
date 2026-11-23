# VERIFICATION — the reply's findings, checked against the current bytes

The reviewer's reply (`RESPONSE.md`, 14,366 chars, received 21:1x IST from AI Studio page 117,
`gemini-4-hydrogen` at `xhigh`) answered a **rulings** round: five rulings, four lenses, one
mandatory refusal. This sheet records what the **tree** says about each claim, in the three bins the
protocol requires and never merges.

## Subject check (that the reply is about this system)

Peer-term hits in the reply: `holon_telegram.py`, `holon doctor`, `approvals.unreachable`,
`slots.vacant`, `hr authority`, `cycle_time_h_by_stage`, `lifecycle dossier`, `self.pending`,
`_nav_stack`, `createForumTopic`, `agentic-harness`, `91,674`, `505`, `384`, `G1 Tess`,
`26,210,659`. **Subject confirmed** on both the pack and the reply.

---

## The five rulings

### R5 — SOUND AS STATED, rank 1 · **their finding, verified → ADOPT**

Their claim: 384 Chair-only approvals (of 386), 3 vacant departments, 241/249 dispatches refused,
so the bottleneck is authority and roster, not chat UX.

Verified independently, read-only:

| claim | my measurement | verdict |
|---|---|---|
| `plan queue --approver all` = 386 | 386 | ✅ |
| by grade G1:2 · G2:279 · G3:105 | identical | ✅ |
| highest active authority G1 (Tess) | `doctor approvals.unreachable` says exactly this | ✅ |
| 3 departments with unfilled slots | `slots.vacant` ×3 (executive, pioneer, ops) | ✅ |
| `doctor` reports it as an **error** | confirmed | ✅ |

**ADOPTED.** This is the round's most important output and it was already in the tree — `doctor`
had been saying it, and the pack's first draft had buried it under a surface question.

### R1 — NOT IN EVIDENCE, rank 2 · **their finding, verified → ADOPT (and it is my omission)**

Their claim: the hermes dependency audit is pending, so ASK-1 is undecidable; the size half (91,674
LOC, 505-line channel layer) settles only that a wholesale port is impossible under laws 1/2/10.

Verified: §E-1 in the pack **declares the table PENDING**, and §C-ASK's ASK-1 had claimed the pack
carries it. That was a **false cross-reference in my own pack**, and the reviewer caught it.

**ADOPTED, and the pack is repaired** (§C-ASK ASK-1 now carries a correction naming the omission).
The honest substitute the reviewer proposes — finish the four-file dependency audit, then either
import zero-coupling modules into `adapters/` or map each capability 1:1 onto Stack A's `emp`/`msg`
verbs — is the right shape, and it directly answers the operator's "why did the last session
deviate".

### R2 — WRONG QUESTION, rank 3 · **their finding, verified → ADOPT AS A CORRECTION TO THE OPERATOR, not to the code**

Their argument, at full strength: the supergroup shape is wrong, and it is wrong for a reason the
pack did not state.

Verified:

| claim | my check | verdict |
|---|---|---|
| `self.pending` keyed by chat alone → an armed confirm in one topic is consumed by a message in another | `re.search(r'self\.pending\[chat\]')` → **True** | ✅ |
| `_nav_stack` has the same shape | `setdefault(chat_key, …)` → **True** | ✅ |
| a Chair-privileged bot (85 Chair-mutating verbs) in a shared group moves membership/invites/topic permissions outside kernel enforcement | the adapter has **0** topic primitives and resolves identity from `chair-check` only | ✅ |
| `deliver` has no clean home in a per-employee topic model | `deliver` sends one message to one chat | ✅ |

**This is the sharpest finding in the reply, and it reverses an operator decision.** The operator
chose one-topic-per-agent in a supergroup. The reviewer's argument is that the *combination* is
unsafe: a chat-keyed confirmation state plus a shared group means a tap in one topic can execute a
confirmation armed in another. That is not a plumbing nit; it is a privilege bug reachable from a
group chat.

**ADOPTED as a question for the operator, not as a silent change.** The pack's §C-ASK ASK-2 must
carry it, and I will not implement either shape until they rule. The reviewer's counter-question —
*"how should the surface isolate multi-agent targeting and parallel threads from org-wide
dashboard/ops screens without placing a Chair-privileged bot inside a shared supergroup?"* — is the
one to put to them.

### R3 — WRONG QUESTION, rank 5 · **their finding, verified → ADOPT (with one correction)**

Their claim: 93 tools cannot answer arbitrary questions; the smallest thing that can is a
**read-only, non-Chair-keyed `--mode ro` LLM worker under `adapters/`**, and §E-13's six refused
reads must be fixed beneath it.

Verified, one by one:

| command | my run | rc |
|---|---|---|
| `lifecycle list --mode ro --json` | "writes, so it is refused in read-only mode" | **4** |
| `lifecycle dedup` | same | **4** |
| `lifecycle dossier <ref>` | same (rc=2 with no arg — usage, not refusal) | **4** |
| `census` | same | **4** |
| `manifest list` | same | **4** |
| `variation list` | same | **4** |

**All six verified.** The reviewer is right that "can an agent read X" has two answers depending on
the door.

**ADOPTED.** The placement (a separate non-Chair-keyed `--mode ro` worker in `adapters/`) is the
only one that satisfies law 2 and the Chair-key boundary simultaneously, and it is a better answer
than either (a) or (b) as I framed them.

### R4 — WRONG QUESTION, rank 4 · **their finding, verified → ADOPT**

Their claim: a kernel change is required before any dashboard can show a trend, and the pack never
audited whether the other 15 metric groups retain timestamps at all.

Verified: `cycle_time_h_by_stage` is one `AVG()` `GROUP BY t.stage`; **zero** date-bucketed queries
anywhere in `holon/`; `holon metrics` has **no `--since`/`--until`** (`arg("--since")` → 0).

**ADOPTED, and their secondary point is a real gap in my analysis:** I asserted "the 16 metric
groups exist" without checking which of them are point-in-time snapshots (`backlog` plainly is)
versus which could be series. That is exactly the question R4 needs answered and the pack does not.

---

## The four lenses

### L1 coverage · **their finding, verified → ADOPT**

"Intervene is the #1 blocked capability class, and the **phone** lacks it — not the kernel."

Verified: 0 of 31 Chair-class intervention verbs appear on the phone (hr 8, task 5, lifecycle 5,
schedule 5, automation 4, plan 3, incident 1); all are present in the kernel and `actor == "chair"`.
The phone reaches 4 mutating verbs total (approve, reject, msg reply, msg ack) out of 85
Chair-mutating and 12 employee-mutating.

### L2 seam · **their finding, verified → ADOPT**

"`poll_once` does four jobs" (Chair auth, update parsing, pending/callback routing, free-text
fallback) and "`_send`/`_edit` mix transport addressing with rendering".

Verified against the code: `poll_once` contains all four; `_send(chat, text, keys, escape)` and
`_edit(chat, message_id, text, keys, escape)` carry addressing and presentation in one signature.
Their recommendation — separate `(chat_id, thread_id, surface_role, target_agent)` addressing state
from raw `chat: int` **before** threading any feature through `poll_once` — is a real architectural
instruction, and it is the one thing on this page I would do before writing feature code.

### L3 contradiction · **their finding, verified → ADOPT (it is the best finding in the reply)**

"The costliest thing to discover from a phone: believing the org is healthy/cheap from
`cost_per_verified_result = None` and `first_pass_rate = 1.0` while burning 26.2M unpriced tokens
at 96.4% rework behind 384 unapprovable tasks."

Verified: `cost_per_verified_result` None with n=0; tokens 26,210,659; `metrics.unpriced` ×9;
`rework_rate` 0.964 (n=112); `verify_pass_rate` 0.188 (n=16); `first_pass_rate` 1.0 (**n=3**);
768 ready stages; 384 Chair-only approvals.

**ADOPTED in full.** The `first_pass_rate = 1.0 (n=3)` beside `rework_rate = 0.964 (n=112)` is the
single most misleading pair on the surface, and the honest rendering is `(n=…)` on every rate.

### L4 dependency · **their finding, verified → ADOPT**

Their graph: R5 upstream of both branches; R1 → R2 → R3; R5 → kernel history → R4 → R3.

Verified as consistent with the code. Their "cheapest wrong build" — *a native single-chat switch
plus a 16-metric single-window snapshot on the current kernel* — is precisely what a naive reading
of the operator's answers would produce.

---

## The mandatory refusal — five claims refused, and I withdraw four

The reviewer refused five pack claims. **Four are correct and I withdraw them:**

1. **"Three of the four asks are not blocked by the kernel" / "ASK-4's trajectory is blocked by
   zero lines".** Refuted by §E-4a, which was in the same pack. My synthesis was written before the
   correction and never reconciled. **WITHDRAWN** — `F-ANALYSIS` now carries a withdrawal block and
   a rewritten synthesis.
2. **ASK-3's "a named list of what they cannot answer".** §E-2 carries counts only. **WITHDRAWN** —
   the named gap list was in a separate audit that was never sliced in.
3. **ASK-1's "§E-1's dependency table and §F-6's three call sites".** Both false: E-1 is PENDING,
   F-4 lists six. **WITHDRAWN.**
4. **`telegram.buttons` as evidence of liveness.** A `systemctl --user is-active` reading cannot
   establish liveness when the heartbeat says otherwise, and the `except` branch makes an
   unreachable bus indistinguishable from a dead serve. **WITHDRAWN as evidence** — §F-5 already
   named the mechanism; the reply is right that no conclusion should rest on it.

**One refusal I do not withdraw:** their fifth item is not a refusal of mine but a restatement —
that the truncated backlog and unmeasured-metric illusion is the costliest phone-discoverable
contradiction. That is L3, and it stands.

## Net adopted

| # | change | where |
|---|---|---|
| 1 | ASK-1/ASK-3/ASK-4 corrected to state what the pack does *not* carry | `C-ASK.md` |
| 2 | F-ANALYSIS synthesis withdrawn and rewritten | `F-ANALYSIS.md` |
| 3 | ASK-5 added to the ask section and R5 to the prompt | `C-ASK.md`, `REVIEWER-PROMPT.md` |
| 4 | §E-4a, §E-11, §E-12, §E-13, §E-14 added to the evidence | `E-EVIDENCE.md` |
| 5 | counts re-derived at HEAD `ee68821` (198 / 93 / 4.0%) | `E-EVIDENCE.md`, `G-LENSES.md`, `A-DELTA.md`, `B-STATE.md` |

## Net rejected

Nothing. The reply's five rulings and four lenses all survive verification; the two corrections I
would have argued with (R2's reversal of an operator choice, R3's "wrong question") are both
better-founded than my framing.

## Not in evidence, and what would close it

- **R1's mechanism half** — the four-file hermes dependency audit. Still running.
- **Which of the 16 metric groups retain timestamps** (R4's secondary point) — unmeasured.
- **R2's shape** — needs the operator, not a reviewer.
- **The phone reading experience** at 96 characters — still needs a device.