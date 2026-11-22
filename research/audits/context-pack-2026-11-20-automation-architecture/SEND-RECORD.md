# SEND-RECORD — what was actually posted, and what this directory can and cannot prove

**This file exists because the round's own pack record was damaged after the send, by me.** Read it
before trusting any file here called a pack.

## The facts of the send

| fact | value | source |
|---|---|---|
| venue | `aistudio` — `gemini-4-hydrogen` at `xhigh` thinking | `SEND.log`, `DISPATCH.json` |
| page | 329 | `SEND.log` |
| account slot | 0 (Google Account, verified by the adapter) | `SEND.log` |
| pack bytes posted | **51,777 B** | `DISPATCH.json.pack_bytes` |
| pack sha256 | `4f048dbbbe37d0b2…` | `SEND.log`, "pack verified … matches a fresh rebuild from the spec" |
| prompt | `REVIEWER-PROMPT.md`, 4,790 B | `DISPATCH.json.prompt_bytes` |
| transport | inline in the message body (56,365 B with the sentinel) | `SEND.log` |
| sent at | 2026-11-20 21:04:46 IST | `SEND.log` |
| reply | 40,000 B captured (transport read cap), 39,881 chars | `RESPONSE.md`, `DISPATCH.json` |
| subject check | passed — 51 `Holon` hits pack / 34 reply; 0 foreign-domain hits | `VERIFICATION.md` |

The send itself verified the pack: `send` re-derived it from `pack.spec` and byte-compared it with
the file on disk before posting. That check passed, so **the pack that was posted is the pack the
spec produced at 21:04**.

## What happened to the pack file afterwards

`PACK-AS-SENT.md` was overwritten at 23:43 by a `build` I ran **after** the fixes landed, while
trying to check that the round's sources still reproduced the sent bytes. They cannot: eight of the
pack's sections are **code slices** of `holon/execution/service.py` and `holon/integrity/doctor.py`,
and both files changed when the round's findings were fixed. So the rebuild is a *different* pack.

The exact sent bytes are **not recoverable from this checkout**. No copy exists on disk (searched),
and the AI Studio conversation was not retained at a URL this directory records.

## What is here instead

| file | what it is |
|---|---|
| `PACK-REBUILT-AFTER-FIXES.md` | a rebuild from today's sources — **not** what the reviewer saw. Useful only as a diff reference |
| `RESPONSE.md` | the reviewer's reply, verbatim (truncated at the 40,000-char read cap; Q5–Q7 are missing) |
| `RAW-PAGE.md` | the page scrape that produced it |
| `B-ASK.md`, `D-EVIDENCE.md` | the section sources, **as corrected after the send** (see `VERIFICATION.md` P1–P3) |
| `pack.spec` | the build input, unchanged since the send |
| `census_automation.py` | every packed figure's producer |
| `VERIFICATION.md` | the findings, the verdicts, the fixes, and the mutation evidence |

## The lesson, stated so the next round does not repeat it

A sent pack is a **record**, and its filename is a promise. Rebuilding into that path destroys the
record while every gate stays green: the drift gate excludes a round with a `SEND.log` precisely
because its sources are expected to move, so nothing was watching. The rule for the next round:
**build to a scratch path, compare, and only then decide** — never let `build` write over
`PACK-AS-SENT.md`.
