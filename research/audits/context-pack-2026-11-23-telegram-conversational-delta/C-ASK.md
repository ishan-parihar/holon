# C-ASK — the decisions that are open, and who owns them

Three questions. The first is the one the operator actually asked. The other two are what the
code cannot answer without a ruling.

## ASK-1 — what is the second surface area, and where is it? (owner: the operator)

The operator's words, verbatim:

> There are supposed to be two surface areas, but I can only see the dashboard one within the
> conversational bot token, and no conversational agent capabilities.

What the code shows (EVIDENCE §1):

- One process serves one token. It is a **dashboard**: 8 slash commands, 9 nav destinations,
  4 row actions, 1 group action, 7 screens.
- **No model is called anywhere in the adapter.** `grep -niE
  'classifier|llm|complete\(|anthropic|openai|gemini'` over `holon_telegram.py` returns one hit,
  and it is prose in the docstring. There is no path from a typed sentence to a generated reply.
- Free text that is not an answer to a pending question receives exactly one sentence:
  `"Send /help to see what I can do."`

So "two surface areas" is not a wiring bug in this repository. It is either
(a) a **second bot** (the agenticos bot, stack B, a different system — law 10), or
(b) a **second mode** of this bot (a conversational loop) that was never built.

**The question for the reviewer:** which of those two is the coherent design, and what is the
smallest thing that makes the phone feel like one product rather than a form?

## ASK-2 — what does "conversational" mean here, mechanically? (owner: the operator, advised)

If the answer to ASK-1 is (b), the design question is what the loop is *for*. The candidates the
code supports today:

| candidate | what exists | what is missing |
|---|---|---|
| **answer a question about the org** ("what is blocking the migration?") | every screen is a `holon` query; the renderer can render any list | a parser from the sentence to a query, and an answer that admits when it does not know |
| **originate work** ("ask the platform team to fix X") | `holon msg send` / `msg request` exist (T-9, gated on D-T2) | preview + confirm, and a target resolver for a name typed by a human |
| **dictate a decision** ("approve the top three") | `plan approve` per id, two-tap | a batch path, and a rule for what "top" means |
| **be a person to talk to** | nothing | a model, a persona, and an answer to why a kernel dashboard needs one |

The reviewer should say which of these is worth building and which is a feature the kernel
already has a better surface for (the Notion mirror, the CLI).

## ASK-3 — is the crop a defect or a decision? (owner: the operator, advised)

Three constants crop what the reader sees:

| constant | value | where it bites |
|---|---|---|
| `SUBJECT_CHARS` | 96 | every digest row's subject, and the item screen's title |
| `_LINE_CHARS` | 280 | every list row, every item body line |
| `ITEM_CHARS` | 2600 | the item screen's body, which must fit one message |

The operator's report:

> Moreover, the lines are cropped at a hard-cap, why?

The current design's answer is "a thumb reads a short line, and the full text is one tap away".
But the tap target is unreliable: there are **four** call sites for the one action, two of them
a bare `👁` glyph (`render.py:637`, `:640`), one the row's own subject on a button
(`:699`), one the word `Open` (`:713`) — and the item they open re-cropped the same title to the
same 96 characters with the body clipped at `_LINE_CHARS`. So the design's escape hatch did not
actually exist.

**Corrected after the reviewer caught the arithmetic:** this section said "two of its three
occurrences". `E-EVIDENCE` §7 counts four sites. The four is right; the three was written from a
grep for the glyph, which misses the one whose label is computed. The corrected count is in both
files.

**The question for the reviewer:** is a 96-character subject defensible for a control surface, or
is it a number inherited from a different medium? If it is inherited, what should it be derived
from — Telegram's own 4096-character message cap, the reader's thumb, or something else?

## What is already ruled (do not re-open)

- **D-T1 (the bot split)** — ruled *pending*: the recommendation is a strict split, one bot per
  stack, permanently. The code shape landed; the precedence change waits on it.
- **D-T2 (phone-originated writes)** — ruled *pending*: yes, behind preview + confirm. T-9/T-10
  are gated on it.
- **R4 (two taps for a mutation)** — ruled and implemented.
- **Law 2** — Telegram is a harness; nothing under `holon/` may name it.