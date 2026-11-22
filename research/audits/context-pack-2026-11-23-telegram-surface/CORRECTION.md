# CORRECTION — three claims in this round's pack, retracted

Issued by the operator's agent after verifying the reviewer's findings against the current tree
(`3dac5dc`). `PACK-AS-SENT.md` is **not** edited: it is the record of what the reviewer saw, and
these corrections exist so a later reader does not inherit my errors.

## C1 — retracted: `A-DELTA` D5, row "A2 four send paths ship raw kernel JSON → **fixed**"

**What the pack said:** A2 is fixed, because `_command` routes `/status`, `/board` and
`/approvals` through `self._screen(...)` (`holon_telegram.py:549-557`).

**Why it is wrong:** A2 named five paths — the three slash commands **plus** "👁 on a row" and
"approve on a stale id". I checked the first three and generalised.

**What is true:** 23 `api.send` sites in the adapter; `parse_mode` is set on exactly two
(`:479` in `deliver`, `:576` in `_command`). `_act` (`:683-690`), `_second_tap` (`:677`) and
`/msg` (`:565`) still pass `Holon.run` stdout to Telegram. The claim in A-DELTA's replacement
text is: **A2 — partially fixed**; the four remaining paths ship raw kernel JSON.

## C2 — retracted by omission: `A-DELTA` D5 has no row for A1

**What the pack did:** the D5 table listed only the 2026-11-20 findings I had checked. A1 — "a
dead kernel renders as 'Nothing needs you.' on every screen" — was absent, which reads as a clean
bill.

**What is true:** A1 is **still open**. `_render.absence("kernel_down")` exists
(`render.py:433`) and has **zero callers** in `adapters/telegram/`; `Holon.json`
(`holon_telegram.py:230-234`) returns `{}` on any failure, and every screen's `{} or []` then
renders an empty organisation. A kernel outage and a quiet day are the same screen.

## C3 — retracted: `B-STATE` B3, "an **Approve** button → first tap asks, second tap runs"

**What the pack said:** the table described what `_callback` does, in the present tense.

**Why it is wrong:** it describes what the code *intends*. `:659-660` sends
`editMessageText` with `text=confirm_text` and **no `reply_markup`**, which removes the inline
keyboard from the message being edited. The prompt says "Press the same button again" about a
button that no longer exists. On the wire, the first tap ends the interaction.

**What is true:** the two-tap gate cannot complete on a live Telegram until the confirm edit
carries its keyboard back.

## What is not corrected

The measurements (E-EVIDENCE, E-MEASURED.txt) stand: they were read from the live instance and
the live provider, and each was re-derived during verification. The bot identity, the absence of
a poller on either token, the 43-hour-old offset, and the notify-event count are unaffected.