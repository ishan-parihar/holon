# E-EVIDENCE — what was measured, when, and what it bounds

Every figure below carries its population, its basis and how it was taken. Anything not measured
here is not claimed. Evidence classes: `[LIVE]` read from the running host, `[CODE]` read from the
working tree, `[REPRO]` produced by running the real code against a wire that models Telegram.

## 1. The two bots, and which one has a consumer `[LIVE]` 2026-11-23 07:54 IST

Measured with `getMe` + `getUpdates?offset=-1&limit=1&timeout=0` + `getWebhookInfo`, one call each
per token. **No token value is reproduced here** — the identities are public, the credentials are
not.

| | bot | display name | numeric id | long-poll consumer | webhook | pending |
|---|---|---|---|---|---|---|
| **A** | `@ip_holonc_bot` | "Holon Conversational" | 8171621231 | **none** (`ok`, not `409`) | none | 0 |
| **B** | `@ip_holon_bot` | "Holon AgenticOS" | 8332461139 | **none** (`ok`, not `409`) | none | 0 |

Basis: Telegram permits exactly **one** `getUpdates` consumer per token; a second receives
`409 Conflict`. Both tokens answer `ok`, so **neither bot has a live consumer at this instant**.
Population: the two tokens the operator's host holds — A in `~/.config/holon/telegram.json`
(mode 0600), B in `~/.operant/operant.toml` (stack B, the gateway).

**What this bounds:** it bounds *now*. It does not say the operator's session was with a dead
surface — see §2.

## 2. The dialogue the operator described was a serve running old code `[LIVE]` + `[CODE]`

The operator's report (verbatim):

> Clicking any button, removes the entire dialogue, and throws a log like: `{"work": {"id":
> "tsk_01M82XY0F2EBMRTW38JDMX7NYV", ... "stages": [...]}`

Three measurements place it:

1. **The JSON blob is `Holon.run` stdout.** `Holon.run` always passes `--json`
   (`holon_telegram.py`, `run()`), so `task show` returns a JSON object. The pre-fix `_act` tail
   was `return self.k.run("task", "show", rid)` — that exact object, unedited, handed to the wire.
   `[CODE]`
2. **The live poll offset moved at 07:24**, 0.9 h before this measurement
   (`~/holon/telegram-offset`, mtime `Nov 23 07:24`, 9 bytes). Something was consuming updates
   then. `[LIVE]`
3. **The heartbeat file does not exist** (`~/holon/telegram-heartbeat`: absent). The heartbeat is
   written on every poll by the *current* code (`_beat`, added 07:29). Its absence means the
   process that advanced the offset at 07:24 was started **before** 07:29 and therefore ran
   pre-heartbeat, pre-`_act` code. `[LIVE]`

Adapter mtimes for comparison: `holon_telegram.py` 07:29:33, `render.py` 07:34:20.

**What this bounds:** the operator's JSON dump is explained by a **stale serve**, not by a defect
in the code as it now stands. It does **not** bound the claim that the JSON paths are all closed —
two remained and are §4.

## 3. The conversational surface, inventoried `[CODE]`

Counted mechanically from `render.py` and `holon_telegram.py` (not from their docstrings):

| class | count | members |
|---|---|---|
| slash commands | 8 | `/start` `/help` `/status` `/board` `/approvals` `/digest` `/msg` `/cancel` |
| nav destinations | 9 | `home` `inbox` `approvals` `incidents` `people` `health` `back` `details` `refresh` |
| row actions | 4 | `act:approve` `act:reject` `act:show` `act:answer` |
| group actions | 1 | `open:incidents` |
| rendered screens | 7 | `home` `inbox` `incidents` `approvals` `item` `people` `health` |
| **model calls** | **0** | — |

Basis for the zero: `grep -niE 'classifier|llm|complete\(|anthropic|openai|gemini|prompt'` over
`adapters/telegram/holon_telegram.py` (1,291 lines) returns **one** line, and it is prose inside
the module docstring (`| a **Reply** button on a question | a two-step prompt, ... |`). There is
no API call, no subprocess to a model, no import.

**Where unmatched free text goes.** `poll_once`, final `else`:
`self._send(chat, "Send /help to see what I can do.", _render._nav_rows())`. That is the entire
conversational fallback.

## 4. Two paths still shipped raw kernel JSON, and are now fixed `[REPRO]`

`[REPRO]` method: the real `Bot` driven over a transport that models Telegram's actual
`editMessageText` semantics — a message **has** a keyboard, and an edit whose payload **omits**
`reply_markup` **clears** it. `FakeApi` (the test double) models no message state at all, which is
why 50 passing tests could not see the operator's "the dialogue is gone".

| path | before | after |
|---|---|---|
| `act:show:<id>` (the 👁 button) | `Holon.run` stdout — the JSON dump | `render.screen("item", ...)` — title, status, risk, source, intent, id once |
| `/msg <id> <text>` | `{"sent": true, "id": "msg_2"}` on the wire | `Sent (msg_2).` |
| a typed answer to a question | `{"ok": true, "message": {"id": "msg_1"}}` | `Sent (msg_1).` |

Note on why the earlier assertion missed it: `_send` escapes for MarkdownV2, so a JSON dump arrives
as `\{` and a `startswith("{")` test reads it as prose. The guard asserts on the **field markup**
(`'"ok":'`), not the leading brace.

## 5. The keyboard now survives every tap `[REPRO]`

Driven over the same wire model. Seven taps on one digest message:

| tap | keyboard after | text |
|---|---|---|
| 👁 on a row | **KEPT** | `*Notes digest*` … |
| Incidents | **KEPT** | `Incidents · 1 incident` … |
| People | **KEPT** | `This organisation is brand new` … |
| Answer | **KEPT** | (prompt) |
| Approve, 1st press | **KEPT** | `Confirm: approve tsk\_01M5…` |
| Approve, 2nd press | **KEPT** | `*Notes digest*` … |
| Cancel | **KEPT** | `Cancelled.` |

Guarded by `tests/test_telegram_surface.py::TheDialogueSurvivesEveryTap` (6 tests).

## 6. The crop, measured `[CODE]`

| constant | value | what it clips | where |
|---|---|---|---|
| `SUBJECT_CHARS` | 96 | every digest row's subject; the item screen's title | `render.py:193`, `:727` |
| `_LINE_CHARS` | 280 | every list row; every item body line | `render.py:595`, `:741`, `:781`, `:823` |
| `ITEM_CHARS` | 2600 | the item body, so the item fits one message | `render.py:746` |
| `MAX_ROWS` | 12 | rows per screen before pagination | `render.py:251` |
| `MAX_MESSAGE_CHARS` | 3500 | the send budget (cap 4096) | `render.py:36` |

The clipping is a **word-boundary** clip with an ellipsis, not a byte cut
(`subject()`, `render.py:333-347`). A subject of 200 characters renders as 96 characters ending in
`…`.

## 7. The four ways a row opens its item `[CODE]`

Population: every `_button(..., "act:show:…")` call site in `render.py`. There are **four**, not
three — a count taken by grepping the label misses the one whose label is computed.

| site | label | file:line |
|---|---|---|
| inbox, decision row | `👁` (bare glyph) | `render.py:637` |
| inbox, question row | `👁` (bare glyph) | `render.py:640` |
| incidents, a small group's row | `_clip(_row_subject(r), 40)` — the row's own subject, clipped to 40 | `render.py:699` |
| approvals, item row | `👁 Read` | `render.py:713` |

Two of four carry no word at all. The third repeats the subject of the row directly above it,
which spends a button on a label the reader has already read. The fourth is the only one that says
what it does.

## 8. The doctor's verdict on the live surface `[LIVE]` 2026-11-23 07:1x IST

Running the new `_telegram_surface` against `~/holon` read-only:

```
[error] telegram.poller: NOTHING is consuming the Chair's inbox: the dashboard's own
        getUpdates answered normally for @ip_holonc_bot (from ~/.config/holon/telegram.json)
[error] telegram.buttons: messages still reach the Chair but NOTHING answers their taps:
        holon-telegram-dashboard.service is 'not running'
```

Both were **invisible before T-0**: every token branch used to `return`, and the token check was
the one that fired first.

## 9. What is NOT in evidence

- **Why the serve stopped.** `systemctl --user` is unreachable from the agent's sandbox (no user
  bus: `Failed to connect to user scope bus via local transport`). The unit declares
  `Restart=always` + `RestartSec=15`, so a crash would have restarted it; a *stop* would not. Which
  happened is not in evidence.
- **Whether the operator's taps reached this adapter at all.** No consumer exists now (§1), so
  there is no log of what answered them. The JSON in their report matches this adapter's pre-fix
  `_act` byte for byte in shape, which is strong but not conclusive.
- **Any model's behaviour.** No model is called (§3), so nothing about answer quality is measurable.
- **Telegram's own rendering of a 96-character subject on the operator's actual device.** The cap
  is measured in the code; how it reads on a phone is the operator's to say.