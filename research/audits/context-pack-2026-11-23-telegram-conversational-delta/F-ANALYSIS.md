# F-ANALYSIS — the artefacts under review

These are the slices that carry the claims the reviewer is asked to attack. They are the code
**as it stands after this session's fixes**, so the reviewer is auditing what would ship rather
than what was broken.

Read them in this order. The lens table is §G-LENSES.

---

## F-1 — the whole conversational surface, and its total vocabulary

`adapters/telegram/holon_telegram.py` is 1,291 lines. It is the only Telegram adapter in stack A.
Its complete inbound vocabulary is:

- 8 slash commands
- 9 nav destinations
- 4 row actions (`act:approve`, `act:reject`, `act:show`, `act:answer`)
- 1 group action (`open:incidents`)
- 7 rendered screens
- **0 model calls**

`render.py` is 800+ lines and holds every screen. It is pure: no kernel import, no socket, no
mutation, and it may not obtain any of the three.

## F-2 — where free text goes: the entire fallback

From `poll_once`'s dispatch tail:

```python
elif chat in self.pending:
    self._second_tap(chat, text)
else:
    # A message with nothing pending used to get NO reply at all. Say what is
    # available rather than leaving the operator typing into silence.
    self._send(chat, "Send /help to see what I can do.", _render._nav_rows())
```

That comment is the last word the code has on conversation. `_second_tap` is the only other
recipient, and it handles exactly two things: an answer to a pending question, and `/cancel`.
Anything else typed — a sentence, a name, a question, a request — produces that one line.

## F-3 — the renderer's own limits, and what each one crops

```python
MAX_ROWS = 12              # rows per screen before pagination
SUBJECT_CHARS = 96         # a subject line a thumb can read
MAX_MESSAGE_CHARS = 3500   # Telegram's hard cap is 4096; leave room for markdown
ITEM_CHARS = 2600          # a detail view must fit inside one message
_LINE_CHARS = 280          # a list row is never longer than this
MAX_BUTTONS = 90           # hard cap 100
MAX_CALLBACK_BYTES = 64    # Telegram's own cap, in bytes
```

`SUBJECT_CHARS` is the number the operator asked about. It clips:
- every digest row's subject (`subject()`, and `_list_view`'s line builder)
- the item screen's title, twice (`_row_subject` then `_clip(title, SUBJECT_CHARS)`)

`_LINE_CHARS` clips every item body line. `ITEM_CHARS` caps the item's body so the whole view is
one message.

## F-4 — the clipping is a word-boundary ellipsis, not a byte cut

```python
if len(text) <= SUBJECT_CHARS:
    return text
cut = text[:SUBJECT_CHARS]
if " " in cut:
    cut = cut[:cut.rfind(" ")]
cut = cut.rstrip(" ,;:—-")
if not cut:
    cut = text[:SUBJECT_CHARS - 1].rstrip()
return cut + "…"
```

The ellipsis is the only signal that text is missing. There is no "read more", no expand, and no
indication of how much was cut.

## F-5 — the three buttons a reader taps to get the full text

| row kind | buttons | source |
|---|---|---|
| a decision | `[✅ Approve] [✖ Reject] [👁]` | `render.py:635-637` |
| a question | `[💬 Answer] [👁]` | `render.py:639-640` |
| an incident in a small group | `[<the row's own subject, clipped to 40>]` | `render.py:699` |
| an approval | `[✅ Approve] [✖ Reject] [👁 Read]` | `render.py:711-713` |

Four call sites, four different answers to "how do I open this". Two are a bare glyph, one is the
subject the reader just read, one is a word. None says *what it opens*, and the thing it opens
(`_screen_item`) re-crops the same title to the same 96 characters and clips its body at
`_LINE_CHARS`.

## F-6 — the item screen, in full

```python
def _screen_item(rows, page, kw):
    row = rows[0] if rows else {}
    rid = str(kw.get("id") or _id(row) or "").strip()
    ...
    title = _clip(title, SUBJECT_CHARS)
    kind = _kind(row) or str(kw.get("kind") or "").strip().lower()

    body_bits = []
    for key, value in (kw.get("fields") or []):
        body_bits.append(f"{key}: {value}")
    raw_body = kw.get("body")
    ...
    if not body_bits:
        body_bits = str(row.get(F_TEXT) or row.get(F_SUBJECT) or "No detail yet.").splitlines()

    body = "\n".join(_redact_and_clip(bit, _LINE_CHARS) for bit in body_bits if bit.strip())
    head = f"*{title}*\n\n"
    foot = f"\n\n🆔 {_short_id(rid) if rid else '—'}"
    room = ITEM_CHARS - len(head) - len(foot)
    if len(body) > room:
        body = body[:max(1, room - 1)].rstrip() + "…"
    text = head + body + foot

    keyboard = []
    if kind == DECISION:
        keyboard.append([_button("✅ Approve", f"act:approve:{rid}"),
                         _button("✖ Reject", f"act:reject:{rid}")])
    keyboard.append(_back_row())
    return text, _with_nav("item", keyboard, 0, 1)
```

Two things to attack here. `text` is the kernel's one-line subject — not the work's `intent` or
`acceptance` — so an item whose real content is in its intent shows a cropped subject and, unless
the adapter supplies `body=`, the words "No detail yet."

## F-7 — the adapter's own `/help` table, and the gap between it and the code

The docstring table (quoted in B-STATE) says that tapping a row's **Show** gives "that one row
in full". The item screen does not make that true: it crops the title again and clips the body.

## F-8 — the two JSON paths that were fixed this session

Before:

```python
elif cmd == "/msg" and len(args) >= 2:
    body, keys = self.k.run("msg", "reply", args[0], " ".join(args[1:])), None
```

```python
if wait.get("mode") == "input":
    body = self.k.run("msg", "reply", wait["id"], text.strip())
    self._send(chat, body, _render._nav_rows())
```

`Holon.run` always passes `--json`, so `body` was an object. After: both go through
`_render.human()`, which turns a JSON payload into one sentence and passes non-JSON prose through.

`Holon.run` itself:

```python
cmd = [sys.executable, "-m", "holon", "--home", self.home, "--json", *map(str, argv)]
p = subprocess.run(cmd, capture_output=True, text=True, timeout=120, ...)
if p.stdout.strip().startswith(("{", "[")):
    self.ok = True
    return p.stdout
self.ok = False
return f"holon {argv[0] if argv else '?'} failed (exit {p.returncode}): ..."
```

## F-9 — the keyboard-preservation helper, and the semantic it guards

```python
def _edit(self, chat, message_id, text, keys=None, escape=True) -> bool:
    """Rewrite a message in place. `keys=None` leaves its keyboard alone.

    OMITTING `reply_markup` REMOVES a message's inline keyboard, which is why this takes the
    keyboard as an argument instead of dropping it: the first tap of a confirmation used to
    edit the message with `text=` only, so the button it told the reader to press again was
    gone. A caller that means to clear the keyboard passes `[]`.
    """
```

This docstring used to read **"`keys=None` leaves its keyboard alone."** It said that above a body
that did the opposite:

```python
    if keys is not None:
        payload["reply_markup"] = {"inline_keyboard": keys}
```

Telegram's `editMessageText` has no "unchanged" state for `reply_markup`. Omitted means cleared.
So the function documented a behaviour the API does not have, and a reader who trusted the sentence
would write a caller that silently empties the screen it just told someone to press a button on.

The fix that shipped inverts the default rather than the doc: `None` now resolves to the nav row, so
a caller that forgets leaves the reader mobile, and `[]` is the deliberate clear. All five call
sites pass a keyboard explicitly, so none of them changed behaviour — which is exactly why the
defect survived 50 passing tests: **the default was never exercised.**

The question to attack is whether redirecting the default to the nav is right, or whether the
honest fix is to make the parameter **required** so no caller can have an opinion-free opinion.

## F-10 — the measurement table this pack is tested against

| # | claim | where |
|---|---|---|
| 1 | the surface has 0 model calls | §3 |
| 2 | free text gets one sentence | F-2 |
| 3 | `👁` is unlabelled in 2 of 3 places | F-5 |
| 4 | the item screen re-crops to the same cap | F-6 |
| 5 | `_edit`'s default cleared the keyboard while its docstring said the opposite; now fixed, and untested until this round | F-9 |
| 6 | the JSON paths were real and are now closed | F-8 |
| 7 | both bots have no consumer right now | E-EVIDENCE §1 |