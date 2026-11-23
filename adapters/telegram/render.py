"""The Telegram surface's renderer: organisation state in, a message out.

This module is **pure**. It imports no kernel, opens no socket and mutates no global state.
Every screen is a total function of the rows handed in, so the renderer can be exercised
with no organisation running at all.

**Why the kernel's tokens are written as a table and not imported.** A surface that imports
the enumerations it renders fails loudly when the kernel renames a member -- but this module
deliberately imports nothing from the kernel: a chat surface must keep rendering, correctly,
when the organisation is exactly the thing that is broken. So the kernel's tokens
(the statuses, the digest kinds, the severities) are restated below as *data*, once, in
`_table` blocks, parsed at import. `tests/test_tg_render.py` crosses the seam: it compares
this table against the kernel's own enumeration, so a rename in the kernel fails this
surface's gate instead of rendering stale words at a reader. That is the guard the surface
spec asks for and the one the kernel's test suite already uses.

Row contract for the list screens (a row is a plain dict; every key is optional, and a
missing key degrades rather than raises):

    {"text": "...", "id": "tsk_...", "kind": "decision",
     "subject": "...",            # a pre-cut subject; otherwise one is cut from `text`
     "failure_class": "...",       # incidents: groups by this
     "severity": "critical",      # health: groups by this
     "department": "Engineering",  # people: first grouping level
     "name": "Ada", "role": "head", "status": "active"}

Ids ride in ``callback_data``, never in a label: a 27-character id on a phone is a thing to
read, not a thing to press.
"""

import calendar
import hashlib
import json
import re
from datetime import datetime

MAX_MESSAGE_CHARS = 3500   # Telegram's hard cap is 4096; leave room for markdown
MAX_BUTTONS = 90           # hard cap 100
MAX_ROWS = 12              # rows per screen before pagination
SUBJECT_CHARS = 96         # a subject line a thumb can read

ITEM_CHARS = 2600          # a detail view must fit inside one message
_LINE_CHARS = 280          # a list row is never longer than this

# ── the kernel's vocabulary, restated as data ───────────────────────────────
# The kernel owns these names; this module must not import it, so the names it
# has to speak in are written here once, as data, and pinned by the test's
# cross-seam guard.

def _table(block: str) -> dict[str, str]:
    """Parse ``key=value`` lines into a dict. Values may contain spaces and punctuation."""
    out: dict[str, str] = {}
    for raw in block.strip("\n").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        key, sep, value = line.partition("=")
        if sep:
            out[key.strip()] = value.strip()
    return out


_DIGEST_KINDS = "decision question incident notice".split()

# The row contract's field names, named once. A surface owns its own schema, and a bare
# literal per field would read as a restatement of whatever kernel enumeration shares the
# word -- "role" is also a skill kind, "status" a work status -- so the names live here as
# data and every screen reads them through these constants.
_ROW_FIELDS = ("kind id text subject failure_class severity department name "
               "role status class").split()
(F_KIND, F_ID, F_TEXT, F_SUBJECT, F_FAILURE, F_SEVERITY,
 F_DEPT, F_NAME, F_ROLE, F_STATUS, F_CLASS) = _ROW_FIELDS

DECISION, QUESTION, INCIDENT = _DIGEST_KINDS[0], _DIGEST_KINDS[1], _DIGEST_KINDS[2]
OWED_KINDS = frozenset((DECISION, QUESTION))     # the kinds that need an answer from the reader

# status/stage/employee token -> the plain English the reader sees
_STATUS_WORDS = _table("""
open=in hand
blocked=stuck
waiting=waiting on something
needs_input=waiting for you
done=finished
failed=failed
cancelled=stopped
ready=waiting for someone
claimed=being worked on
research=researching
shape=shaping
plan=planning
approve=your call
execute=doing it
verify=checking
retro=reviewing
probation=new — first 30 days
paused=paused
retired=left
""")

_SEVERITY_GLYPHS = _table("""
critical=🔴
high=🔴
medium=🟠
low=🟢
info=🟢
""")
_SEVERITY_ORDER = "critical high medium low info".split()

# an unknown severity claims no opinion: it does not render as fine and it does not render as broken
_UNKNOWN_SEVERITY = "⚪"

# ── small helpers ────────────────────────────────────────────────────────────

def callback_hash(value: str) -> str:
    """The 8 hex chars that stand in for a clipped callback's VALUE.

    Public because the ADAPTER has to resolve a clipped callback back to the value it came
    from: it recomputes this over the candidates the kernel just gave it and matches. Living
    here keeps the clip and the match on one algorithm -- if they drifted, every long failure
    class would open the wrong group or none.
    """
    return hashlib.sha1(str(value).encode()).hexdigest()[:8]


# Telegram rejects a callback_data over 64 BYTES -- bytes, not characters, so a failure class
# holding a Devanagari or CJK phrase runs out three times faster than its length suggests.
MAX_CALLBACK_BYTES = 64


def _button(text: str, callback_data: str) -> dict:
    """Every button is built here, so the cap is enforced in exactly one place.

    A long value is CLIPPED AND HASHED rather than merely clipped: `open:incidents:<class>`
    carries a whole failure class and `nav:people:dept:<slug>` a department slug, and two
    classes that share a 40-character prefix are ordinary. Truncating alone would silently
    merge them into one button that opens the wrong thing -- the failure this surface exists
    to end. The hash keeps distinct values distinct and stays readable in a journal.
    """
    data = str(callback_data or "")
    if len(data.encode()) <= MAX_CALLBACK_BYTES:
        return {"text": text, "callback_data": data}
    # THE HASH IS OVER THE VALUE, NOT THE CALLBACK. Every long callback on this surface is
    # `namespace:action:<value>`, and the value is what the kernel later hands back to be
    # matched -- a failure class, a department slug. Hashing the value means the adapter
    # recomputes the same digest over the candidates it already has and finds the original.
    # Hashing the whole callback would hash the prefix too, and the prefix is a renderer
    # decision the adapter would then have to restate.
    prefix, sep, value = data.rpartition(":")
    if not sep:
        prefix, value = "", data
    digest = callback_hash(value)
    used = len(f"{prefix}:~{digest}".encode())
    clipped = value.encode()[:max(1, MAX_CALLBACK_BYTES - used)].decode("utf-8", "ignore")
    return {"text": text, "callback_data": f"{prefix}:{clipped}~{digest}"}


def _nav_rows() -> list[list[dict]]:
    """The two rows every screen offers, so the reader can always move."""
    return [
        [_button("Status", "nav:home"),
         _button("Inbox", "nav:inbox"),
         _button("Approvals", "nav:approvals")],
        [_button("Incidents", "nav:incidents"),
         _button("People", "nav:people"),
         _button("Health", "nav:health")],
    ]


def _back_row() -> list[dict]:
    return [_button("⬅ Back", "nav:back")]


def _short_id(rid: str) -> str:
    """An id is not typable: keep the two ends that let a reader disambiguate it."""
    rid = str(rid or "").strip()
    if len(rid) <= 16:
        return rid
    return f"{rid[:8]}…{rid[-6:]}"


def _kind(row: dict) -> str:
    return str((row or {}).get(F_KIND) or "").strip().lower()


def _id(row: dict) -> str:
    return str((row or {}).get(F_ID) or "").strip()


def _row_subject(row: dict) -> str:
    """The one line a reader sees for this row: never the raw command."""
    pre = str((row or {}).get(F_SUBJECT) or "").strip()
    if pre:
        return _clip(pre, SUBJECT_CHARS)
    return subject(str((row or {}).get(F_TEXT) or "(no subject)"))


def human(text: str, subject: str = "", fallback: str = "") -> str:
    '''
    A kernel reply as a SENTENCE, never as the object it arrived in.

    `Holon.run` always passes `--json`, so `msg reply` and its kin hand back an OBJECT. The
    adapter put that straight on the wire -- escaped for MarkdownV2, which hides the leading
    brace from a naive assertion but not from the reader, who sees field markup where a
    sentence belongs. Measured on the live surface 2026-11-23: a typed answer and `/msg` both
    answered in JSON.

    A JSON payload becomes one short line naming what happened. Anything that is NOT JSON is
    the kernel's prose and survives, clipped to one message's worth.
    '''

    raw = str(text or "").strip()
    if raw.startswith(("{", "[")):
        try:
            payload = json.loads(raw)
        except ValueError:
            payload = None
        if isinstance(payload, dict):
            if payload.get("message") is not None:
                who = payload["message"]
                if isinstance(who, dict):
                    who = who.get("id") or who.get("text") or ""
                tail = f" ({who})" if who else ""
                return f"Sent{tail}."
            if "sent" in payload:
                return "Sent." if payload.get("sent") else "Not sent."
            if payload.get("error") or payload.get("description"):
                why = payload.get("description") or payload.get("error")
                return f"That didn't work: {_clip(str(why), 200)}"
            if payload.get("ok") is False:
                return "That didn't work."
            return "Done."
        return (fallback or "Nothing came back.")
    return _clip(raw, ITEM_CHARS) or (fallback or "Nothing came back.")


def _clip(text: str, limit: int) -> str:
    text = str(text)
    if len(text) <= limit:
        return text
    return text[:max(1, limit - 1)].rstrip() + "…"


def _pages(total: int, per: int = MAX_ROWS) -> int:
    return max(1, (total + per - 1) // per)


def _page_slice(items: list, page: int) -> tuple[list, int, int]:
    total = len(items)
    pages = _pages(total)
    page = min(max(int(page or 0), 0), pages - 1)
    start = page * MAX_ROWS
    return items[start:start + MAX_ROWS], page, pages


def _header(title: str, total: int, page: int, pages: int, unit: str = "item") -> str:
    word = unit if total == 1 else f"{unit}s"
    if pages <= 1:
        return f"{title} · {total} {word}"
    return f"{title} · page {page + 1} of {pages} · {total} items"


def _paging_row(name: str, page: int, pages: int) -> list[dict]:
    row = []
    if page > 0:
        row.append(_button("◀", f"nav:{name}:page:{page - 1}"))
    if page < pages - 1:
        row.append(_button("▶", f"nav:{name}:page:{page + 1}"))
    return row


def _with_nav(name: str, keyboard: list[list[dict]], page: int, pages: int) -> list[list[dict]]:
    rows = list(keyboard)
    if pages > 1:
        rows.append(_paging_row(name, page, pages))
    return rows + _nav_rows()


def _redact_and_clip(text: str, limit: int) -> str:
    return _clip(redact_paths(text), limit)


def _iso_or_text(value) -> str:
    """A heartbeat ages: render it relative, not as a string the reader must parse."""
    if value is None:
        return "never"
    if isinstance(value, datetime):
        stamp = value
    else:
        text = str(value).strip()
        if not text:
            return "never"
        try:
            stamp = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            return text
    if stamp.tzinfo is None:
        epoch = calendar.timegm(stamp.timetuple())
    else:
        epoch = stamp.timestamp()
    # THE STAMP'S OWN EPOCH IS NOT "NOW". Passing it as `now` made every delta zero, so a
    # heartbeat from three days ago rendered "just now" -- the one number on the home screen
    # whose whole job is to tell the reader whether the loop is alive.
    return relative_time(stamp.isoformat())


# ── subjects: the one line a thumb reads ───────────────────────────────────

_HOLON_TAIL = re.compile(
    r"\s*\((?:holon )?[a-zA-Z][a-zA-Z ]+? [a-zA-Z][a-zA-Z0-9_]{5,}\)\s*$")
# A second tail, for a command with NO id: `(holon backup)`. The pattern above requires a
# 6-character trailing token so it cannot eat ordinary prose, which means a bare command
# survived -- and the live instance renders "(holon backup)" inside an incident subject.
# A reader who is shown a command has been shown nothing they can act on.
_BARE_COMMAND_TAIL = re.compile(r"\s*\((?:holon )?[a-z][a-z ]*(?: [a-z]+)*\)\s*$")
_LEADING_LABEL = re.compile(
    r"^(?:approve\?\s+|incident:\s+|failed:\s+|notice:\s+)", re.IGNORECASE)
_WS = re.compile(r"\s+")


def subject(line: str) -> str:
    """A digest line as the one sentence a reader acts on.

    The kernel's line ends with `(holon <verb> <id>)` -- a command and an id that is not
    typable; the id rides in ``callback_data``. Never returns an empty string.
    """
    text = str(line or "").strip()
    if not text:
        return "Something needs you."
    stripped = _HOLON_TAIL.sub("", text).strip()
    stripped = _BARE_COMMAND_TAIL.sub("", stripped).strip()
    if stripped:
        text = stripped
    text = _LEADING_LABEL.sub("", text).strip()
    text = _WS.sub(" ", text).strip()

    if not text:
        return "Something needs you."
    if len(text) <= SUBJECT_CHARS:
        return text
    cut = text[:SUBJECT_CHARS]
    if " " in cut:
        cut = cut[:cut.rfind(" ")]
    cut = cut.rstrip(" ,;:—-")
    if not cut:
        cut = text[:SUBJECT_CHARS - 1].rstrip()
    return cut + "…"


# ── statuses and severities: enum -> the words a reader acts on ────────────


def status_word(token: str) -> str:
    """The kernel's status/stage/employee token as plain English; unknown passes through."""
    key = str(token or "").strip()
    if not key:
        return ""
    return _STATUS_WORDS.get(key, key.replace("_", " "))


def severity_glyph(level: str) -> str:
    """A severity level as the one glyph that carries it. An unknown level claims nothing."""
    return _SEVERITY_GLYPHS.get(str(level or "").strip().lower(), _UNKNOWN_SEVERITY)


def relative_time(iso: str, now: float | None = None) -> str:
    """A stamp as a reader says it: "3 minutes ago", "yesterday", "on 12 Nov".

    Timezone-safe: a naive stamp is read as UTC (`calendar.timegm` semantics), because a naive
    Asia/Kolkata stamp read as local time looks hours stale to a reader on this host.
    """
    stamp = None
    try:
        stamp = datetime.fromisoformat(str(iso).strip().replace("Z", "+00:00"))
    except (TypeError, ValueError):
        stamp = None
    if stamp is None:
        return "at an unknown time"

    if stamp.tzinfo is None:
        epoch = calendar.timegm(stamp.timetuple())
    else:
        epoch = stamp.timestamp()

    base = datetime.now().timestamp() if now is None else float(now)
    delta = base - epoch
    if delta < 0:
        delta = 0.0
    seconds = int(delta)

    if seconds < 45:
        return "just now"
    if seconds < 3600:
        minutes = max(1, seconds // 60)
        return f"{minutes} minute{'' if minutes == 1 else 's'} ago"
    if seconds < 86400:
        hours = seconds // 3600
        return f"{hours} hour{'' if hours == 1 else 's'} ago"
    if seconds < 172800:
        return "yesterday"
    if seconds < 7 * 86400:
        days = seconds // 86400
        return f"{days} days ago"
    day, month = stamp.day, stamp.strftime("%b")
    if stamp.year != datetime.now().year:
        return f"on {day} {month} {stamp.year}"
    return f"on {day} {month}"


# ── paths: a digest never leaks where it runs ───────────────────────────────

_HOME_HOLON = re.compile(r"(?:^|(?<=[\s`'\"(=]))(?:/home|/Users|/var/home)/[^/\s'\"]+/holon/")
_HOME_ANY = re.compile(r"(?:^|(?<=[\s`'\"(=]))(?:/home|/Users|/var/home)/[^/\s'\"]+/")


def redact_paths(text: str) -> str:
    """Turn an absolute host path into what it is: the instance's own location.

    Any absolute home-directory path (whatever the user is called) becomes
    ``the instance's`` followed by the path below the instance root, so a digest
    never tells a reader which machine it runs on.
    """
    out = str(text or "")
    out = _HOME_HOLON.sub("the instance's ", out)
    out = _HOME_ANY.sub("the instance's ", out)
    return out


# ── fitting: one message into Telegram-sized pieces ─────────────────────────

def fit(text: str, key_rows: list[list[dict]]) -> list[tuple[str, list[list[dict]]]]:
    """Split one message into Telegram-sized pieces, keeping every button.

    Buttons are never dropped: a row whose buttons do not fit starts a new message, and a
    message's nav row is repeated on each piece so the reader can always move. Text is cut on a
    line boundary, because a subject cut mid-word is worse than a subject cut short.
    """
    out: list[tuple[str, list[list[dict]]]] = []
    body = str(text or "")
    lines = body.split("\n")
    # key_rows is parallel to the non-nav rows the renderer emitted; the nav rows are appended
    # last, and THERE MAY BE MORE THAN ONE (the renderer's `_with_nav` emits a paging row and a
    # home row). Stripping only the last one made a nav row look like content, so it was
    # distributed among the bullets and a real row lost its place -- which is how the button
    # count came out short. Strip every trailing nav row.
    def _is_nav(row: list[dict]) -> bool:
        return bool(row) and all(b.get("callback_data", "").startswith("nav:")
                                 for b in row)

    nav: list[list[dict]] = []
    while key_rows and _is_nav(key_rows[-1]):
        nav.insert(0, key_rows.pop())
    content = list(key_rows)
    # THE NAV IS PART OF THE BUTTON BILL. The budget was checked against the content rows
    # alone and the nav rows were appended afterwards, so a full screen shipped 90 content
    # buttons plus its nav and Telegram refused the keyboard. What is left for content is
    # what the cap has room for AFTER the nav every piece must carry.
    nav_buttons = sum(len(row) for row in nav)
    # An empty message is not a message: it is a silent phone. Say the honest thing instead,
    # with the nav the reader needs to get anywhere else.
    if not body.strip():
        return [("Nothing needs you.", nav)]
    # THE LINE/ROW MAP IS NOT 1:1. `render_digest` once emitted exactly one button row per
    # bullet line, and `_fit` relied on that. The renderer does not: the incidents screen emits
    # one row per GROUP and one per ITEM beneath it, so 6 bullet lines carried 12 rows and half
    # the buttons were silently dropped -- `sum` counted 18 produced and 7 delivered. So the
    # rows are distributed by PROPORTION of the lines that carry bullets, and any remainder is
    # appended to the last piece, where the subject it belongs to already sits.
    bullet_idx = [i for i, l in enumerate(lines) if l.startswith("• ")]
    per_line: dict[int, list[list[dict]]] = {}
    if bullet_idx and content:
        # rows that belong to a bullet line, in order; a screen with more rows than bullets
        # gives each bullet the rows its position implies and leaves the rest to the tail.
        base, extra = divmod(len(content), len(bullet_idx))
        at = 0
        for n, li in enumerate(bullet_idx):
            take = base + (1 if n < extra else 0)
            per_line[li] = content[at:at + take]
            at += take
        # whatever the proportion did not place (a screen that emits trailing rows with no
        # bullet at all) goes to the last bullet line rather than vanishing.
        if at < len(content) and bullet_idx:
            per_line[bullet_idx[-1]] = per_line[bullet_idx[-1]] + content[at:]

    ki = 0
    cur: list[str] = []
    cur_keys: list[list[dict]] = []
    size = 0

    def flush():
        nonlocal cur, cur_keys, size
        if not cur:
            return
        out.append(("\n".join(cur), cur_keys + nav))
        cur, cur_keys, size = [], [], 0

    for line_no, line in enumerate(lines):
        # a line that belongs to a row with buttons takes that row's buttons with it
        row_keys = per_line.get(line_no, [])
        # A LINE LONGER THAN A WHOLE MESSAGE is never silently truncated: it gets pieces of its
        # own, cut on the character budget, with the row's buttons on the LAST piece -- the one
        # the reader reaches after reading the subject. Appending it whole is how a 4,000-char
        # subject became a 400 the API refused for the entire message.
        if len(line) > MAX_MESSAGE_CHARS:
            flush()
            parts = [line[i:i + MAX_MESSAGE_CHARS]
                     for i in range(0, len(line), MAX_MESSAGE_CHARS)]
            for n, part in enumerate(parts):
                last = n == len(parts) - 1
                tail = list(row_keys) if last else []
                out.append((part, tail + nav))
            continue
        cost = len(line) + 1
        # `inline_keyboard` is an ARRAY OF ROWS: [[button, ...], [button, ...]]. A row is
        # appended whole, never spliced in -- extending here produced [btn, btn, [nav]] for
        # every input, which is a bare button where Telegram requires an array, and it
        # rejected every real digest. Proven by running _fit on three rendered rows.
        row_buttons = len(row_keys)
        # The budgets are this module's own constants. They lived in the adapter while the
        # fitter lived here, and the fitter read them through a module global that was not
        # loaded on every path -- a NameError on the first real `deliver` that no test caught.
        if cur and (size + cost > MAX_MESSAGE_CHARS
                    or sum(len(r) for r in cur_keys) + row_buttons
                    > max(1, MAX_BUTTONS - nav_buttons)):
            flush()
        cur.append(line)
        # `row_keys` is a LIST OF ROWS, and `cur_keys` is a list of rows -- so it extends. The
        # earlier `append` nested a list inside the keyboard (`[[btn, btn]]` became
        # `[[[btn, btn]]]`) and made the button budget count rows as one button each, which is
        # the other half of why the count came out short.
        if row_keys:
            cur_keys.extend(row_keys)
        size += cost
    flush()
    return out or [("Nothing needs you.", nav)]


# ── absence: every empty and broken state says so out loud ─────────────────

def absence(kind: str, **kw):
    """An empty or broken state as prose. Never an empty string, never an empty keyboard.

    Two facts must look different on the screen: "quiet day" and "the organisation is
    unreachable". Only the caller knows which one happened; this renders the words for it.
    """
    kind = str(kind or "").strip().lower()
    reason = str(kw.get("reason") or "an unknown fault").strip()
    detail = str(kw.get("detail") or "it is not here any more").strip()

    if kind == "empty":
        hint = str(kw.get("hint") or "When something needs you, it will appear here.").strip()
        return (f"Nothing needs you.\n\n{hint}",
                [_nav_rows()[0],])

    if kind == "new":
        return ("This organisation is brand new — it has no teams and no people yet.\n\n"
                "Name the departments first, then the people who fill them; the rest routes "
                "itself.",
                [_nav_rows()[0]])

    if kind == "kernel_down":
        return ("I can't reach the organization right now.\n\n"
                "This is about the connection, not about you. Your inbox is safe.\n\n"
                "I'll try again when you ask, and nothing was sent, answered or approved.",
                [[_button("🔄 Try again", "nav:refresh")]] + _nav_rows())

    if kind == "error":
        return (f"That didn't work — {_redact_and_clip(reason, 200)}.\n\n"
                "Nothing was changed.",
                [[_button("Details", "nav:details")]] + _nav_rows())

    if kind == "gone":
        return (f"That's gone. {_redact_and_clip(detail, 240)}.\n\n"
                "Nothing here was deleted by this tap; it was removed earlier.",
                [_back_row()] + _nav_rows())

    if kind == "not_chair":
        return ("That one is the Chair's to decide, not mine.\n\n"
                "You can read it, but only the Chair can answer it.",
                [_back_row()] + _nav_rows())

    # an unnamed failure state is still a failure state: say so, never render nothing
    return (f"Something unexpected happened — {kind or 'unknown'}.\n\n"
            "Nothing was changed.",
            [[_button("Details", "nav:details")]] + _nav_rows())


# ── screens: the named views ───────────────────────────────────────────────

def _list_view(name: str, title: str, rows: list[dict], page: int,
               unit: str = "item"):
    """Header + clipped bullets for one page. Buttons are built by the caller."""
    page_rows, page, pages = _page_slice(rows, page)
    total = len(rows)
    lines = [_header(title, total, page, pages, unit)]
    lines += [f"• {_clip(_row_subject(r), _LINE_CHARS)}" for r in page_rows]
    return "\n".join(lines), page_rows, page, pages


def _screen_home(rows: list[dict], page: int, kw: dict):
    teams = kw.get("teams")
    if teams is None:
        teams = len({str(r.get(F_DEPT) or "").strip() for r in rows
                     if str(r.get(F_DEPT) or "").strip()})
    needs_you = kw.get("needs_you")
    if needs_you is None:
        needs_you = sum(1 for r in rows if _kind(r) in OWED_KINDS)
    in_flight = kw.get("in_flight")
    if in_flight is None:
        in_flight = max(0, len(rows) - needs_you
                        - sum(1 for r in rows if _kind(r) == INCIDENT))
    attention = kw.get("attention")
    if attention is None:
        attention = sum(1 for r in rows if _kind(r) == INCIDENT)
    heartbeat = _iso_or_text(kw.get("heartbeat"))

    text = "\n".join([
        f"Teams · {teams}",
        f"Needs you · {needs_you}",
        f"In flight · {in_flight}",
        f"Attention · {attention}",
        f"Last heartbeat · {heartbeat}",
    ])
    return text, _nav_rows()


def _screen_inbox(rows: list[dict], page: int, kw: dict):
    owed = [r for r in rows if _kind(r) in OWED_KINDS]
    if not owed:
        return absence("empty", hint="No decisions or questions are waiting for you.")
    body, page_rows, page, pages = _list_view("inbox", "Inbox", owed, page, "item")
    keyboard = []
    for r in page_rows:
        rid = _id(r) or "unnamed"
        if _kind(r) == DECISION:
            keyboard.append([_button("✅ Approve", f"act:approve:{rid}"),
                             _button("✖ Reject", f"act:reject:{rid}"),
                             _button("👁", f"act:show:{rid}")])
        else:
            keyboard.append([_button("💬 Answer", f"act:answer:{rid}"),
                             _button("👁", f"act:show:{rid}")])
    return body, _with_nav("inbox", keyboard, page, pages)


def failure_class(row: dict) -> str:
    """The failure class of an incident, derived -- because the kernel does not send one.

    `digest_rows()` emits `text`, `id`, `kind` and `action` and nothing else (service.py's
    `digest_rows`), so grouping on a `failure` or `class` field groups every incident into one
    bucket called "unclassified". Measured on the live instance: 202 rows, 200 incidents, all
    one group. The class is a property of the SUBJECT, so it is read from there: the text after
    "incident: " up to the first separator, with the trailing command already stripped by
    `subject()`. That yields "doctor reports code.dirty" -> "doctor reports", which is the
    check family a reader recognises, and it needs no kernel change.
    """
    subj = _row_subject(row)
    head = subj.split(":")[0].split("\u2014")[0].strip().lower()
    head = re.sub(r"[^a-z0-9 ]+", " ", head).strip()
    words = [w for w in head.split() if w]
    if not words:
        return "unclassified"
    # "doctor reports code.dirty" -> "doctor reports"; "the nightly backup didn't run" -> "backup"
    if words[0] in ("the", "a", "an") and len(words) > 1:
        words = words[1:]
    return " ".join(words[:2]) or "unclassified"


def _screen_incidents(rows: list[dict], page: int, kw: dict):
    groups: dict[str, list[dict]] = {}
    for r in rows:
        cls = str((r or {}).get(F_FAILURE) or (r or {}).get(F_CLASS)
                  or failure_class(r)).strip().lower() or "unclassified"
        groups.setdefault(cls, []).append(r)
    if not groups:
        return absence("empty", hint="No incidents right now.")
    order = sorted(groups.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    group_rows = [{"class": cls, "rows": rs} for cls, rs in order]
    page_rows, page, pages = _page_slice(group_rows, page)
    total = len(group_rows)
    lines = [_header("Incidents", sum(len(g["rows"]) for g in group_rows), page, pages,
                     INCIDENT)]
    for g in page_rows:
        # The class AND the count AND one example. A group line that names only the class is a
        # category with no referent: "doctor reports · 200" says there are 200 and not one thing
        # to open. The count decides whether it is worth a tap; the example says what is behind.
        example = _clip(_row_subject(g["rows"][0]), 60) if g["rows"] else ""
        label = g["class"].replace("_", " ")
        lines.append(f"• {label} · {len(g['rows'])}" + (f" — {example}" if example else ""))
    keyboard = [[_button(f"Open · {len(g['rows'])}", f"open:incidents:{g['class']}")]
                for g in page_rows]
    # A group with FEW members also offers its rows directly. A class of 200 needs the group
    # (nobody taps through 200); a class of one or two must not hide its only row behind a
    # second screen, and an UNKNOWN kind lands here -- it has no group page of its own, so
    # without this it would be counted and unreachable.
    small = [r for g in page_rows if len(g["rows"]) <= 3 for r in g["rows"]]
    for r in small:
        rid = _id(r)
        if not rid:
            continue
        keyboard.append([_button(_clip(_row_subject(r), 40), f"act:show:{rid}")])
    return "\n".join(lines), _with_nav("incidents", keyboard, page, pages)


def _screen_approvals(rows: list[dict], page: int, kw: dict):
    approved = [r for r in rows if _kind(r) == DECISION or not _kind(r)]
    if not approved:
        return absence("empty", hint="No approvals are waiting for you.")
    body, page_rows, page, pages = _list_view("approvals", "Approvals", approved, page, "item")
    keyboard = []
    for r in page_rows:
        rid = _id(r) or "unnamed"
        keyboard.append([_button("✅ Approve", f"act:approve:{rid}"),
                         _button("✖ Reject", f"act:reject:{rid}"),
                         _button("👁 Read", f"act:show:{rid}")])
    return body, _with_nav("approvals", keyboard, page, pages)


def _screen_item(rows: list[dict], page: int, kw: dict):
    row = rows[0] if rows else {}
    rid = str(kw.get("id") or _id(row) or "").strip()
    subject_kw = str(kw.get("subject") or "").strip()
    if subject_kw:
        title = subject(subject_kw)
    elif rows:
        title = _row_subject(row)
    else:
        title = "Item"
    title = _clip(title, SUBJECT_CHARS)
    kind = _kind(row) or str(kw.get("kind") or "").strip().lower()

    body_bits: list[str] = []
    for key, value in (kw.get("fields") or []):
        body_bits.append(f"{key}: {value}")
    raw_body = kw.get("body")
    if isinstance(raw_body, (list, tuple)):
        body_bits.extend(str(line) for line in raw_body)
    elif raw_body is not None:
        body_bits.extend(str(raw_body).splitlines())
    if not body_bits:
        body_bits = str(row.get(F_TEXT) or row.get(F_SUBJECT) or "No detail yet.").splitlines()

    body = "\n".join(_redact_and_clip(bit, _LINE_CHARS) for bit in body_bits if bit.strip())
    # The footer is part of the contract: the id is shown once, at the end, so the body is
    # budgeted to leave room for it instead of being clipped away with it.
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


def _screen_people(rows: list[dict], page: int, kw: dict):
    if not rows:
        return absence("new")
    # Two levels: a department header, then the people under it. The page is cut by
    # rendered LINES, so one department with fifty employees paginates instead of
    # pushing a single message past what Telegram accepts.
    groups: dict[str, list[dict]] = {}
    for r in rows:
        dept = str((r or {}).get(F_DEPT) or "").strip() or "Other"
        groups.setdefault(dept, []).append(r)
    order = sorted(groups.items(), key=lambda kv: (-len(kv[1]), kv[0].lower()))

    lines: list[str] = []
    dept_of_line: list[str] = []
    for dept, members in order:
        lines.append(f"👥 {dept} ({len(members)})")
        dept_of_line.append(dept)
        for m in members:
            name = str((m or {}).get(F_NAME) or "unnamed").strip() or "unnamed"
            role = str((m or {}).get(F_ROLE) or "").strip()
            status = status_word((m or {}).get(F_STATUS) or "")
            detail = " · ".join(p for p in (role, status) if p)
            lines.append(_clip(f"  • {name}{' — ' + detail if detail else ''}", _LINE_CHARS))
            dept_of_line.append("")

    pages = _pages(len(lines))
    page = min(max(int(page or 0), 0), pages - 1)
    start = page * MAX_ROWS
    page_lines = lines[start:start + MAX_ROWS]
    page_depts = dept_of_line[start:start + MAX_ROWS]
    text = "\n".join([_header("People", len(rows), page, pages, "person")] + page_lines)

    seen: set[str] = set()
    keyboard = []
    for dept in page_depts:
        if dept and dept not in seen:
            seen.add(dept)
            keyboard.append([_button(f"👥 {dept}", f"nav:people:dept:{dept.lower().replace(' ', '-')}")])
    return text, _with_nav("people", keyboard, page, pages)


def _screen_health(rows: list[dict], page: int, kw: dict):
    if not rows:
        return absence("empty", hint="No findings right now.")

    def sev(row: dict) -> str:
        return str((row or {}).get(F_SEVERITY) or "").strip().lower() or "info"

    order = list(_SEVERITY_ORDER) + sorted({sev(r) for r in rows} - set(_SEVERITY_ORDER))
    by_sev: dict[str, list[dict]] = {}
    for r in rows:
        by_sev.setdefault(sev(r), []).append(r)

    # One flat list of lines -- a severity header, then its findings -- cut by line so a
    # page can never outgrow the message budget.
    lines: list[str] = []
    for level in order:
        group = by_sev.get(level)
        if not group:
            continue
        lines.append(f"{severity_glyph(level)} {level} ({len(group)})")
        for r in group:
            text = str((r or {}).get(F_TEXT) or (r or {}).get(F_SUBJECT)
                       or "an unnamed finding").strip()
            lines.append(_clip(f"  • {_redact_and_clip(text, _LINE_CHARS - 6)}", _LINE_CHARS))

    pages = _pages(len(lines))
    page = min(max(int(page or 0), 0), pages - 1)
    start = page * MAX_ROWS
    page_lines = lines[start:start + MAX_ROWS]
    text = "\n".join([_header("Health", len(rows), page, pages, "finding")] + page_lines)
    return text, _with_nav("health", [], page, pages)


def _screen_home_name(name: str) -> str:
    return str(name or "home").strip().lower() or "home"


_SCREENS = {
    "home": _screen_home,
    "inbox": _screen_inbox,
    "incidents": _screen_incidents,
    "approvals": _screen_approvals,
    "item": _screen_item,
    "people": _screen_people,
    "health": _screen_health,
}


def screen(name: str, rows: list[dict], page: int = 0, **kw):
    """Render a named screen. An unknown name renders home: never raise, never render nothing."""
    key = _screen_home_name(name)
    renderer = _SCREENS.get(key)
    if renderer is None:
        renderer = _screen_home
        key = "home"
    return renderer(list(rows or []), page, kw)
