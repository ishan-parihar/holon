# A-DELTA — what the Chair decided, and what landed since the last round

**Round:** `context-pack-2026-11-23-conversational-agentic-surface`
**Prior round on this subject:** `context-pack-2026-11-23-telegram-conversational-delta` — **sent and answered**
(`RESPONSE.md`, 24,987 B). Its rulings sheet is
[`../context-pack-2026-11-23-telegram-conversational-delta/VERIFICATION.md`](../context-pack-2026-11-23-telegram-conversational-delta/VERIFICATION.md).

This is a delta round: it carries the **operator's own decisions**, taken in an interview on
2026-11-23, plus the code that landed after the last pack. It does not re-ask anything the prior
round settled.

---

## 1. The operator's answers, verbatim where they redefine the question

The last round asked *"what is the second surface?"* and offered three readings. **The operator
rejected all three.** Their answer, verbatim:

> "The conversational bot must be able to change its employee or HOD that I want to interact with,
> along with having multiple parallel threads, so that I can interact with multiple agents at once.
> I wanted this feature to be ported the code directly from
> `/home/ishanp/Documents/github/my-projects/agentic-harness/external-repos/hermes-agent/`, but
> your previous self was unable to do so and deviated. The dashboard bot, need to provide the
> complete surface area for understanding what is happening in the agentic-os, and what has
> happened. Basically a complete dashboard for previewing the operational status and trajectory of
> the core os, and its departments."

So there are **two** surfaces, and they are two different products:

| surface | what it is | state today |
|---|---|---|
| **conversational** | a multi-agent chat client: the Chair picks an employee or HOD, holds **N parallel threads**, talks to several agents at once | **single-identity, single-thread.** 1 chat, no topics, `--as` never used |
| **dashboard** | the complete operational picture: status **and trajectory** of the core OS and its departments | **status only.** 13 screens, zero with history |

On free text, verbatim:

> "This is the reason, I want direct responses if I want to know about something. Why the fuck why
> would I wait for immediate answers? Moreover, does our holon cli/mcp have all the
> features/capabilities required for the agents to find out everything about everything?"

That rejects the routing card shipped in the last round (T-16). The card is a menu; the operator
wants an answer. **This pack treats T-16 as superseded**, not as a shipped improvement.

On scope, verbatim:

> "Both features are equally important. Also, it is not just about conversation, but about manual
> ops, engineering, and architecting, in case the ops are not working as intended."

So the surface is not only read-and-talk. It is the **intervention** surface — the thing the Chair
reaches for when a loop is misbehaving.

## 2. The three choices the operator did make

| question | answer | what it binds |
|---|---|---|
| parallel threads | **one topic per agent, in a supergroup** | the adapter must learn `message_thread_id`, `createForumTopic`, and per-thread state |
| who can be reached | **any employee or HOD, as the Chair** | not impersonation: `emp:chair` is refused by the kernel, guarded by a test |
| intervention | **the intervention verbs** — task cancel/retry/replan, hr pause/reassign, schedule disable/cron, plan approve/reject, lifecycle release | ~26 Chair mutating verbs, all behind the existing two-tap confirm |

## 3. What landed in the code since the last pack

The previous execution's rows, with the guard that holds each. **All committed** (HEAD `5a16d10`).

| row | landed | guard |
|---|---|---|
| T-12 | the board is a map: every stage with its count, a door per group | `TheBoardIsGroupedByStage` |
| T-13 | approvals default to the Chair's queue, every row labelled `→ you` / `→ emp:…` | `TheApprovalsScreenSaysWhoseQueueItIs` |
| T-14 | a `window` screen — runs, failures, the refusals that explain themselves | `TheWindowScreenAnswersWhatHappened` |
| T-15 | messages as threads, `msg inbox` / `msg thread` | `ThePhoneCanReadAMessageThread` |
| T-16 | **a routing card — since rejected by the operator, see §1** | `PlainTextGetsAWayForward` |
| T-17 | a 403 no longer holds the notify cursor for every chat | `ThePartialDigestAdvancesForTheChatsThatWorked` |
| T-18 | `[✖ Cancel]` inline on a pending answer | `test_an_answer_prompt_offers_a_cancel` |
| T-20 | **`holon msg ack`** — the sixth `msg` verb; `ack_required` had no setter | `AnAcknowledgementHasAVerb` |
| T-21 | `Work.ack` is idempotent (filters `acked_at IS NULL`) | `test_acking_twice_is_not_a_second_ack` |

Three defects the execution itself found, recorded so they are not re-discovered:

1. **The fitter dropped every non-nav button on a screen with no bullets.** `fit()` distributes
   button rows by *bullet line*; a prose screen has none, so all its buttons vanished. It affected
   every non-list screen that ever shipped a keyboard.
2. **`_row_subject` never read `title`** — any screen fed raw `task list` rows rendered
   `(no subject)` for every row.
3. **Ownership was a word.** The approvals screen compared `approver` against `"chair"`, restating a
   kernel actor name in a pure renderer (`lint surface.vocab` refuses it). The adapter now marks
   each row `mine`.

## 4. What this round is asked that the last one was not

The last round asked *"is the surface sound?"* and answered it. This round asks a different
question, because the operator changed it:

> **The kernel is 5% reachable. Rank the work that closes the gap between a 198-command operating
> system and a phone that offers eight of them — and say which of the operator's three decisions
> is the bottleneck.**

The pack carries the measurements (§E), the code under review (§F), and the four decisions that
block the build (§C).