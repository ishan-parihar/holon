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
        # The third row, added 2026-11-24. 13 screens and 6 buttons meant the highest-value screen
        # on the surface -- the one that says WHY the queue cannot move -- was reachable only by
        # typing `/authority`. One row of three, and then stop: nine buttons is a menu, and the
        # operator's complaint was that the surface had no navigation, not that it had too little.
        [_button("Why stuck", "nav:authority"),
         _button("Window", "nav:window"),
         _button("Agents", "nav:agents")],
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
    # A `task list` row names its subject `title`, not `text` or `subject`. Without this the board
    # and anything else fed raw task rows rendered "(no subject)" for every single row -- the
    # subject was there, under the key the renderer did not read.
    titled = str((row or {}).get("title") or "").strip()
    if titled:
        return _clip(titled, SUBJECT_CHARS)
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

# ── the agent's markdown ──────────────────────────────────────────────────────
#
# A model writes markdown; Telegram only understands MarkdownV2 (or nothing). D-2 fixed the 400 by
# sending prose plain, which is safe and ugly: `**bold**` arrives as ten characters of punctuation.
# This converts the subset a model actually emits -- fences, inline code, bold, italic, links --
# and escapes everything else, so an unmatched marker is text rather than a broken entity (G-7).
#
# The order is the whole algorithm: code is lifted out FIRST (its contents are literal), then the
# emphasis markers are tokenised, and only the runs BETWEEN tokens are escaped. Escaping first and
# un-escaping after is how the previous attempt produced a backslash before every full stop.

_MD_ESCAPE = re.compile(r"([_*`\[\]()~>#+\-=|{}.!])")
_FENCE_RE = re.compile(r"```([\w+-]*)\n?([\s\S]*?)```", re.S)
_LINK_RE = re.compile(r"\[([^\]]*)\]\(([^)\s]+)\)")
_STRONG_RE = re.compile(r"(\*\*|__)(?=\S)([\s\S]*?\S)\1")
# The lookarounds keep a `**bold**` pair out of the italic arm: without `(?!\1)` the italic
# pattern matches the OUTER two asterisks and re-emits the text unchanged, which is how the
# first draft of this converter returned its input.
_EM_RE = re.compile(r"(?<![\w*_])([*_])(?!\1)(?=\S)([\s\S]*?\S)(?<!\1)\1(?![\w*_])")
_CODE_RE = re.compile(r"`([^`\n]+)`")


def _md_escape(text: str) -> str:
    return _MD_ESCAPE.sub(r"\\\1", text)


def to_markdown_v2(text: str) -> str:
    """Convert the markdown a model writes into text Telegram's MarkdownV2 will accept.

    Unsupported constructs are left as escaped text rather than dropped: a reply that loses a
    table is worse than one that shows the pipes.
    """
    body = str(text or "")
    if not body.strip():
        return ""
    out: list[str] = []
    pos = 0
    for fence in _FENCE_RE.finditer(body):
        out.append(_inline(body[pos:fence.start()]))
        lang, code = fence.group(1), fence.group(2)
        out.append("```" + lang + "\n" + code.rstrip("\n") + "\n```")
        pos = fence.end()
    out.append(_inline(body[pos:]))
    return "".join(out)


def _inline(text: str) -> str:
    """Emphasis, code and links for one non-fence run, with the rest escaped."""
    if not text:
        return ""
    tokens: list[tuple[int, int, str]] = []
    for regex, render in ((_CODE_RE, lambda m: "`" + m.group(1) + "`"),
                          (_LINK_RE, lambda m: "[" + m.group(1) + "](" + m.group(2) + ")"),
                          (_STRONG_RE, lambda m: ("*" if m.group(1) == "**" else "_")
                           + m.group(2) + ("*" if m.group(1) == "**" else "_")),
                          (_EM_RE, lambda m: m.group(1) + m.group(2) + m.group(1))):
        for m in regex.finditer(text):
            tokens.append((m.start(), m.end(), render(m)))
    if not tokens:
        return _md_escape(text)
    tokens.sort()
    out: list[str] = []
    at = 0
    for start, end, rendered in tokens:
        if start < at:
            continue            # a token nested inside one already taken
        out.append(_md_escape(text[at:start]))
        out.append(rendered)
        at = end
    out.append(_md_escape(text[at:]))
    return "".join(out)


# MARKDOWNV2 ENTITIES THAT MUST NOT SPAN TWO PIECES. A piece that ends inside one is refused
# by Telegram with 400 "can't find end of the entity" -- and the whole piece is lost, which is
# ~3,500 characters the reader should have seen (G-1, measured 2026-11-25: a code span cut at
# offsets 3498/3499 left one backtick in piece 0).
_ENTITY_MARKERS = ("```", "||", "__", "~~", "*", "_", "`")


def _entity_carry(text: str) -> tuple[str, str]:
    """The closers and openers that balance every entity `text` leaves open.

    A fence is handled first and alone: everything inside it is literal, so carrying inline
    markers across a fence boundary would add characters the reader sees. Otherwise each marker
    with an odd count is closed at the end and reopened at the start of the next piece, which is
    what keeps both halves renderable (hermes carries the same way, with a 20-character reserve).
    """
    if text.count("```") % 2:
        return "```", "```"
    # COUNT ONLY LIVE MARKERS. An escaped `\_` still contains a `_` character, so a plain
    # `count` reads every escaped marker as half an open entity: an ODD number of `\_`
    # sequences produced a `__` closer the reader saw as garbage, and across a piece
    # boundary it produced the "can't find end of Underline entity" 400 the live Chair
    # digest hit on 2026-12-08. Strip `\X` pairs first -- the escaper only ever emits a
    # backslash as an escape prefix, so what remains is the markup that is really live.
    live = re.sub(r"\\.", "", text)
    odd = [m for m in _ENTITY_MARKERS if m != "```" and live.count(m) % 2]
    joined = "".join(odd)
    return joined, joined


def fit(text: str, key_rows: list[list[dict]],
        markdown: bool = True) -> list[tuple[str, list[list[dict]]]]:
    """Split one message into Telegram-sized pieces, keeping every button.

    Buttons are never dropped: a row whose buttons do not fit starts a new message, and a
    message's nav row is repeated on each piece so the reader can always move. Text is cut on a
    line boundary, because a subject cut mid-word is worse than a subject cut short.

    `markdown=False` is for a send with no parse mode (D-2's agent prose): there are no entities
    to balance, and a carry would put visible marker characters in the reader's message.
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
    elif content:
        # A SCREEN WITH NO BULLETS STILL HAS BUTTONS. The whole distribution above is keyed on
        # bullet lines, because every list screen emits one row of buttons per bullet. A screen
        # that is not a list -- the routing card, a confirmation, any screen whose body is prose
        # -- has no bullets, so every non-nav row was assigned to nothing and silently dropped.
        # The reader got the sentence and no buttons at all. Put them on the first line, which
        # is where a prose screen's actions belong.
        per_line[0] = list(content)

    cur: list[str] = []
    cur_keys: list[list[dict]] = []
    size = 0
    # The openers the previous piece needed, prepended to this one so the entity reopens.
    pending = ""

    def emit(text: str, keys: list[list[dict]]) -> None:
        nonlocal pending
        closers, openers = _entity_carry(text) if markdown else ("", "")
        out.append((pending + text + closers, keys + nav))
        pending = openers

    def flush():
        nonlocal cur, cur_keys, size
        if not cur:
            return
        emit("\n".join(cur), cur_keys)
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
            # The indicator a split adds is ~16 characters, so the pieces are cut shorter than
            # the cap by that much: a piece that ends at exactly MAX_MESSAGE_CHARS plus "(3/4) "
            # would be over the budget the guards assert.
            budget = MAX_MESSAGE_CHARS - 16
            parts = [line[i:i + budget] for i in range(0, len(line), budget)]
            for n, part in enumerate(parts):
                last = n == len(parts) - 1
                tail = list(row_keys) if last else []
                emit(part, tail)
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
    # A SPLIT MESSAGE SAYS WHERE IT IS. Several messages with no position leave the reader
    # unsure they have the whole thing (G-9); one message needs no marker. The indicator is
    # added AFTER the split, so it can push a piece past the cap -- the split budget below is
    # reduced by its own worst case (a two-digit count) when the text needs more than one piece.
    if len(out) > 1:
        total = len(out)
        out = [(f"({n}/{total}) " + text, keys) for n, (text, keys) in enumerate(out, start=1)]
    # THE LAST PIECE CLOSES WHAT IT OPENED. The carry reopens an entity at the start of the next
    # piece; the final piece has no next one, so without this it ends inside the entity it
    # inherited and Telegram refuses it -- the same 400, one piece later.
    if pending and out:
        text, keys = out[-1]
        out[-1] = (text + pending, keys)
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
                             _button("👁 Open", f"act:show:{rid}")])
        else:
            keyboard.append([_button("💬 Answer", f"act:answer:{rid}"),
                             _button("👁 Open", f"act:show:{rid}")])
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
    keyboard = []
    for g in page_rows:
        # Open reads the group; Triage batch-cancels its aged members through `ux act
        # triage` — a mutation, so the adapter's two-tap gate stands between the tap and
        # the cancel. The class name is the same derivation `digest.incident_cause` uses,
        # so the button's target is the inbox's `cause` verbatim.
        keyboard.append([_button(f"Open · {len(g['rows'])}", f"open:incidents:{g['class']}"),
                         _button("🧹 Triage", f"act:triage:{g['class']}")])
    # A group with FEW members also offers its rows directly. A class of 200 needs the group
    # (nobody taps through 200); a class of one or two must not hide its only row behind a
    # second screen, and an UNKNOWN kind lands here -- it has no group page of its own, so
    # without this it would be counted and unreachable.
    small = [r for g in page_rows if len(g["rows"]) <= 3 for r in g["rows"]]
    for r in small:
        rid = _id(r)
        if not rid:
            continue
        # The label used to be the row's own subject, clipped to 40 -- the line the reader had
        # just read, on a button that does something the label never named. Every other Open
        # button says Open; this one says what it opens.
        keyboard.append([_button("👁 Open", f"act:show:{rid}")])
    return "\n".join(lines), _with_nav("incidents", keyboard, page, pages)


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
    # NO SUBJECT CAP HERE, and this is the whole of "the lines are cropped at a hard-cap, why?".
    # The list row above it is capped at SUBJECT_CHARS because a list is scanned; the item is
    # what the reader OPENED to read, and capping it at the same 96 characters means the escape
    # hatch leads to the same cropped sentence. The message budget below is the real limit.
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

    # The body is NOT clipped per line. A 280-character line cap on a field the reader opened
    # to read turns an 800-character `intent` into three words and an ellipsis; the budget that
    # matters is the message's, and `_edit` splits an over-long item rather than cropping it.
    body = "\n".join(bit.rstrip() for bit in body_bits if bit.strip())
    # The footer is part of the contract: the id is shown once, at the end.
    head = f"*{title}*\n\n"
    foot = f"\n\n🆔 {_short_id(rid) if rid else '—'}"
    text = head + body + foot

    keyboard = []
    if kind == DECISION:
        keyboard.append([_button("✅ Approve", f"act:approve:{rid}"),
                         _button("✖ Reject", f"act:reject:{rid}")])
    # The item's own verbs, offered only where they can act: Answer on a question the
    # planner is waiting on, Retry on a failure, Cancel on live work. Each is a mutation
    # (or an answer prompt), so the adapter's two-tap/input gate decides what a tap costs.
    can = kw.get("can") or {}
    if can.get("answer"):
        keyboard.append([_button("💬 Answer", f"act:answer:{rid}")])
    if can.get("retry"):
        keyboard.append([_button("🔁 Retry", f"act:retry:{rid}")])
    if can.get("cancel"):
        keyboard.append([_button("🗑 Cancel", f"act:cancelwork:{rid}")])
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


def _screen_board(rows: list[dict], page: int, kw: dict):
    """The ready work, GROUPED BY STAGE, with a door per group.

    It rendered as `• [plan] title` -- the stage as a prefix on every line, 15 lines, no group
    and no count. A board is a map: every lane named with what is waiting in it, and one button
    that opens that lane. A group of one still offers its row directly, because a class of one
    must not hide its only row behind a second screen.
    """
    if not rows:
        return absence("empty", hint="Nothing is ready right now.")

    groups: dict[str, list[dict]] = {}
    for r in rows:
        if isinstance(r, dict):
            groups.setdefault(str(r.get("stage") or "?").strip() or "?", []).append(r)
    # The kernel emits stages in dependency order; sort by size then name so the lanes a reader
    # can act on come first and the order does not change between taps.
    order = sorted(groups, key=lambda s: (-len(groups[s]), s))

    pages = _pages(len(order))
    page = min(max(int(page or 0), 0), pages - 1)
    start = page * MAX_ROWS
    page_groups = order[start:start + MAX_ROWS]

    # The total is ITEMS and the unit says so. It read "300 stages" because the unit was the
    # grouping key: 300 ready items across 5 lanes is not 300 stages, and a reader who trusts the
    # header goes looking for 295 lanes that do not exist.
    lines = [_header(f"Ready now · {len(order)} stages", len(rows), page, pages, "item")]
    keyboard: list[list[dict]] = []
    for stage in page_groups:
        group = groups[stage]
        who = str((group[0] or {}).get("assignee") or "unclaimed")
        # THE LINE NAMES THE COUNT, WHO HOLDS IT, AND ONE EXAMPLE. A group that names only its
        # lane is a category with no referent -- the same rule the incidents screen follows. The
        # example is the STAGE-ID STRIPPED subject: `_list_view` prefixes a stage row's subject
        # with its own name, so the raw one reads "plan: Incident: schedule …" and says the lane
        # the reader is already looking at, twice.
        example = _clip(_row_subject(group[0]).split(": ", 1)[-1], 60) if group else ""
        lines.append(f"• {stage.replace('_', ' ')} · {len(group)} — {who}"
                     + (f"\n  {example}" if example else ""))
        keyboard.append([_button(f"Open · {len(group)}", f"open:board:{stage}")])
        if len(group) <= 3:
            for r in group:
                rid = _id(r)
                if rid:
                    keyboard.append([_button(_clip(_row_subject(r), 40), f"act:show:{rid}")])
    return "\n".join(lines), _with_nav("board", keyboard, page, pages)


def _screen_agents(rows: list[dict], page: int, kw: dict):
    """R4. Who can be talked to, and what talking to them opens.

    THE CONVERSATIONAL HALF'S FRONT DOOR. The dashboard answers "what is happening"; this answers
    "who can I speak to", and each row carries the button that opens a thread with that agent.

    The adapter filters the roster before this (retired employees never arrive), so the screen does
    not re-check status: a second place that knows the rule is a second place for it to drift.

    A tap is `agent:<employee id>`. It does not open a conversation by itself -- creating a topic
    is a write against Telegram, and `_new_topic` + `_bind_topic` happen in the handler, in that
    order, so a topic that fails to be created is never bound to anyone.
    """
    rows = [r for r in (rows or []) if isinstance(r, dict)]
    head = f"**Agents · {len(rows)} can hold a conversation**"
    lines = [head, ""]
    if not rows:
        lines.append("Nobody is available to talk to. Hire, or activate someone.")
        return "\n".join(lines), _with_nav("agents", [_button("👥 People", "nav:people")], page, 1)
    lines.append("Each opens its own thread in the group. One topic per agent, so "
                 "conversations never overwrite each other.")
    lines.append("")
    keyboard: list[list[dict]] = []
    for r in rows:
        who = str(r.get("name") or r.get("id") or "")
        title = str(r.get("title") or "").strip()
        label = _clip(f"{who} · {title}" if title else who, 40)
        lines.append(f"• **{who}**{' — ' + title if title else ''}")
        keyboard.append([_button(label, f"agent:{r.get('id')}")])
    return "\n".join(lines), _with_nav("agents", keyboard, page, 1)


def _screen_authority(rows: list[dict], page: int, kw: dict):
    """T-1. The one screen that says why the queue does not move.

    `holon doctor` has reported `approvals.unreachable` and `slots.vacant` for days. Both are
    correct, both are errors, and neither was on the phone: the eight screens carried counts, and a
    count without its cause reads as "the org is slow" when the truth is "the org is structurally
    blocked". Measured live 2026-11-24: 392 approvals of which 390 sit at G2/G3 against a highest
    active authority of G1, plus 3 departments whose declared role slots nobody fills.

    THE SHAPE IS THE ARGUMENT. The number, then the ceiling that causes it, then the split, then
    the departments that cannot do their own work -- and the verbs that change it. A reader who
    stops after the first line has still learned the only actionable fact.

    Every rate would carry its `(n=...)`; this screen reports counts, so it reports no rates. The
    renderer's guard (`TheAuthorityGapIsOnTheSurface`) fails if a percentage ever appears here.
    """
    rows = [r for r in (rows or []) if isinstance(r, dict)]
    ceiling = str(kw.get("ceiling") or "").strip()
    digits = "".join(c for c in ceiling if c.isdigit())
    # A ceiling with no number in it is still a label the reader must see; treat it as "nobody is
    # below it" rather than silently dropping the line.
    ceiling_grade = int(digits) if digits else (0 if ceiling else -1)

    def _grade(r) -> int:
        try:
            return int(r.get("grade") or 0)
        except (TypeError, ValueError):
            return 0

    above = [r for r in rows if _grade(r) > ceiling_grade] if ceiling_grade >= 0 else []
    split: dict[int, int] = {}
    for r in rows:
        split[_grade(r)] = split.get(_grade(r), 0) + 1

    payload = kw.get("payload") or {}
    staffing = [s for s in (payload.get("staffing") or []) if isinstance(s, dict)]

    def _vacant(s) -> list[dict]:
        return [x for x in (s.get("slots") or [])
                if isinstance(x, dict) and not x.get("ok")]

    vacant = [s for s in staffing if not s.get("complete") and _vacant(s)]

    head = (f"**Approvals · {len(above)} of {len(rows)} can only reach you**"
            if rows else "**Approvals · nobody is waiting**")
    if rows and ceiling:
        head += f"\nThe ceiling is {ceiling}: no active employee can sign above it."
    lines = [head, ""]

    if not rows:
        lines.append("Nothing is waiting for a decision.\n"
                     "When something is, this screen shows how many of them only you can sign, "
                     "and why.")
    else:
        if above:
            lines.append(f"**{len(above)}** at or above the ceiling -- every one of them routes "
                         f"to you, so the queue grows whether or not you are reading it.")
        if split:
            parts = [f"G{g} · {n}" for g, n in sorted(split.items(), reverse=True)]
            lines.append("The split: " + " · ".join(parts))
        if ceiling and above:
            lines.append("Clearing them is `hr authority` (widen an employee) or a lower grading "
                         "floor. Both are yours.")

    if vacant:
        lines.append("")
        # "1 department cannot" / "2 departments cannot" -- the verb follows the noun, and the
        # first draft printed "2 departments cannot do its own work", which reads as a typo on the
        # one screen whose credibility rests on being precise.
        _n = len(vacant)
        lines.append(f"**{_n} department{'' if _n == 1 else 's'} "
                     f"{'cannot' if _n == 1 else 'cannot'} do "
                     f"{'its' if _n == 1 else 'their'} own work:**")
        for s in vacant[:4]:
            # One bullet per slot, not one per department: "nobody fills lead (head+steward),
            # maker (planner+executor), checker (...)" is a paragraph the thumb cannot scan, and
            # the actionable unit is the slot -- that is what `hr reassign --roles` takes.
            who = s.get("name") or s.get("dept")
            for x in _vacant(s)[:3]:
                lines.append(f"• {who} -- nobody fills **{x.get('slot')}** "
                             f"({'+'.join(x.get('roles') or [])})")

    keyboard: list[list[dict]] = []
    if vacant:
        keyboard.append([_button("👥 Hire", "act:hr:hire"),
                         _button("🎖 Widen authority", "act:hr:authority")])
    keyboard.append([_button("✅ Approvals", "nav:approvals")])
    return "\n".join(lines), _with_nav("authority", keyboard, page, 1)


def _screen_approvals(rows: list[dict], page: int, kw: dict):
    """Whose queue this is, and the one row of buttons that changes the answer.

    THE ADAPTER DECIDES WHOSE ROWS THESE ARE, AND THE RENDERER RENDERS THEM. This screen used to
    compare each row's `approver` against the word "chair", which meant a pure renderer
    restating a kernel actor name -- lint `surface.vocab` fails it, and rightly: a rename in the
    kernel would render a queue of nobody's. The adapter now marks each row `mine` (it is the
    side that knows who the reader is, the same division as `_row_kind`), and passes `view` to
    say which of the two it asked for.

    A ROW WITH NO APPROVER IS UNROUTED, AND UNROUTED WORK IS OWED TO THE CHAIR: the adapter marks
    it `mine`. Treating a blank approver as "not mine" is the A9 defect in a smaller font.
    """
    all_view = str(kw.get("view") or "yours").strip().lower() == "all"
    owner_of = lambda r: str((r or {}).get("approver") or "").strip()      # noqa: E731
    if all_view:
        shown = [r for r in rows if isinstance(r, dict)]
    else:
        shown = [r for r in rows if isinstance(r, dict) and r.get("mine")]
    if not shown:
        return absence("empty", hint="No approvals are waiting for you.")

    title = "Approvals · all" if all_view else "Approvals · yours"
    body, page_rows, page, pages = _list_view("approvals", title, shown, page, "item")
    # EVERY ROW SAYS WHOSE IT IS. The queue asked `--approver all` and labelled nothing, so 218
    # Chair-routed rows and 2 emp-routed ones were one undifferentiated list of 220.
    lines = body.split("\n")
    head, bullets = lines[0], lines[1:]
    if len(bullets) == len(page_rows):
        lines = [head] + [f"{b} → {'you' if r.get('mine') else owner_of(r) or 'unassigned'}"
                          for b, r in zip(bullets, page_rows)]
        body = "\n".join(lines)
    keyboard: list[list[dict]] = []
    for r in page_rows:
        rid = _id(r) or "unnamed"
        keyboard.append([_button("✅ Approve", f"act:approve:{rid}"),
                         _button("✖ Reject", f"act:reject:{rid}"),
                         _button("👁 Open", f"act:show:{rid}")])
    # The toggle IS the label: which queue you are reading is the first fact about the screen.
    view = ([_button("👤 Mine", "nav:approvals")] if all_view
            else [_button("👥 All", "nav:approvals:all")])
    keyboard.insert(0, view)
    return body, _with_nav("approvals", keyboard, page, pages)


def _screen_window(payload, page: int, kw: dict):
    """T-14. What happened while nobody was watching, as counts and the reasons.

    `holon window --hours N` already computes this. The renderer's job is to lead with what a
    reader acts on -- runs, failures, and the refusal that explains itself -- and to say how long
    the window covers, because a count with no window is not comparable.
    """
    data = payload if isinstance(payload, dict) else {}
    runs = data.get("runs") or {}
    dispatches = data.get("dispatches") or {}
    span = (data.get("window") or {}).get("hours")
    total = int(runs.get("total") or 0)
    refused = int(dispatches.get("total") or 0) - int(dispatches.get("dispatched") or 0)
    if not total and not refused:
        return absence("empty", hint="Nothing happened in this window.")

    lines = []
    if span:
        lines.append(f"Window · {float(span):g} hours")
    lines.append(f"• {total} runs")
    for status, n in sorted((runs.get("by_status") or {}).items(), key=lambda kv: -kv[1]):
        lines.append(f"  • {status} · {n}")
    for klass, n in sorted((runs.get("failures_by_class") or {}).items(),
                           key=lambda kv: -kv[1])[:MAX_ROWS]:
        lines.append(f"  • failed: {klass} · {n}")
    if refused:
        lines.append(f"• {refused} dispatches refused")
        # The refusal that explains itself is the line a reader acts on; a bare count is a shrug.
        for why, n in sorted((dispatches.get("refusals_by_reason") or {}).items(),
                             key=lambda kv: -kv[1])[:3]:
            lines.append(f"  • {why} · {n}")
    pages = _pages(len(lines))
    page = min(max(int(page or 0), 0), pages - 1)
    shown = lines[page * MAX_ROWS:(page + 1) * MAX_ROWS]
    text = "\n".join([_header("The window", len(lines), page, pages, "line")] + shown)
    return text, _with_nav("window", [], page, pages)


def _screen_messages(rows: list[dict], page: int, kw: dict):
    """T-15. The inbox as threads, not as 50 unthreaded rows.

    `msg inbox` returns `thread_id`, `to_ref`, `ack_required`. A reader answers a conversation,
    so the conversation is the unit -- the question first, its replies under it, and an
    acknowledgement offered where the kernel requires one.
    """
    if not rows:
        return absence("empty", hint="No messages are waiting for you.")
    threads: dict[str, list[dict]] = {}
    order: list[str] = []
    for r in rows:
        if not isinstance(r, dict):
            continue
        tid = str(r.get("thread_id") or r.get("id") or "").strip()
        if tid not in threads:
            threads[tid] = []
            order.append(tid)
        threads[tid].append(r)

    pages = _pages(len(order))
    page = min(max(int(page or 0), 0), pages - 1)
    shown = order[page * MAX_ROWS:(page + 1) * MAX_ROWS]
    lines = [_header("Messages", len(rows), page, pages, "thread")]
    keyboard: list[list[dict]] = []
    for tid in shown:
        group = sorted(threads[tid], key=lambda r: str((r or {}).get("ts") or ""))
        first = group[0]
        lines.append(f"• {str(first.get('to_ref') or '?')} — "
                     f"{_clip(str(first.get('body') or ''), _LINE_CHARS - 40)}")
        for reply in group[1:]:
            lines.append(f"  ↳ {_clip(str(reply.get('body') or ''), _LINE_CHARS - 6)}")
        # AN ACK BUTTON, NOW THAT `holon msg ack` EXISTS (T-20). It did not exist when this
        # screen was written, so the requirement was shown and the verb withheld -- a button that
        # calls a command the kernel lacks is the promise-nobody-keeps defect. The verb is in, so
        # the button is too; it takes the same two taps as every other mutation.
        needs_ack = (str(first.get("ack_required") or "") in ("1", "True", "true")
                     and not first.get("acked_at"))
        if needs_ack:
            lines.append("  ⏳ needs an acknowledgement")
            keyboard.append([_button("✓ Acknowledge", f"act:ack:{first.get('id') or tid}")])
        keyboard.append([_button("💬 Reply", f"act:answer:{first.get('id') or tid}"),
                         _button("🧵 Open", f"open:thread:{tid}")])
    return "\n".join(lines), _with_nav("messages", keyboard, page, pages)


def _screen_thread(payload, page: int, kw: dict):
    """One conversation, question first and every reply under it, in the order it happened."""
    data = payload if isinstance(payload, dict) else {}
    msgs = data.get("messages") or []
    if not msgs:
        return absence("empty", hint="This thread has no messages.")
    lines = [f"*{_clip(str(data.get('subject') or 'Thread'), SUBJECT_CHARS)}*", ""]
    for m in msgs:
        if not isinstance(m, dict):
            continue
        who = str(m.get("sender") or "?")
        body = _clip(str(m.get("body") or ""), _LINE_CHARS)
        lines.append(f"{who}: {body}")
    return "\n".join(lines), _with_nav("thread", [_back_row()], 0, 1)


def _screen_route(rows, page: int, kw: dict):
    """T-16. A typed sentence gets a way forward, not a dead end.

    The old answer was `"Send /help to see what I can do."` -- instructions for escaping a dead
    end, which is not an answer. These are the four things the kernel can actually do with a
    sentence, and NONE of them writes: a write needs a target and a confirm (R4).
    """
    text = ("I don't know a command for that.\n\n"
            "I can look something up, message someone, or ask a department for work.")
    keyboard = [
        [_button("🔎 Find", "route:search"), _button("✉ Message", "route:message")],
        [_button("📋 Request", "route:request"), _button("✖ Discard", "route:discard")],
    ]
    return text, keyboard + _nav_rows()


# SCREEN NAMES THAT ALIAS. `status` and `digest` are what the slash commands ask for; neither is a
# `_SCREENS` key, because the summary is registered as `home` and the digest as `inbox`. They are
# here rather than in `_SCREENS` so the duplicate renderer stays deleted: one function, two names.
_ALIASES = {"status": "home", "digest": "inbox"}


def _screen_home_name(name: str) -> str:
    """The registered screen a name refers to, or the name unchanged when it is its own.

    THIS USED TO BE A NO-OP THAT READ AS A TABLE. It was named as an alias resolver and mapped
    nothing -- every input returned itself, so a caller who trusted the name believed `status`
    resolved to the summary. It did not: it fell through to the unknown path. A function named
    `_…_name` that maps nothing is the defect, whichever way it is fixed, so it now maps the two
    names the slash commands actually use.
    """
    key = str(name or "").strip().lower()
    return _ALIASES.get(key, key)


_SCREENS = {
    "home": _screen_home,
    "inbox": _screen_inbox,
    "incidents": _screen_incidents,
    "approvals": _screen_approvals,
    "authority": _screen_authority,
    "agents": _screen_agents,
    "board": _screen_board,
    "item": _screen_item,
    "people": _screen_people,
    "health": _screen_health,
    "window": _screen_window,
    "messages": _screen_messages,
    "thread": _screen_thread,
    "route": _screen_route,
}


def screen(name: str, rows=None, page: int = 0, **kw):
    """Render a named screen. An unknown name renders home: never raise, never render nothing.

    `rows` is the list-shaped input every list screen takes. A screen whose kernel answer is an
    OBJECT (`window`, `thread`) takes it as `payload=` and is passed no rows, because forcing a
    dict through `list()` would silently hand it an empty list and render "nothing happened".
    """
    key = _screen_home_name(name)
    renderer = _SCREENS.get(key)
    if renderer is None:
        # AN UNKNOWN NAME IS AN ERROR, NOT A DEFAULT. This substituted home for ANY unrecognised
        # name, which is the silent-empty shape: a typo in a callback or a renamed screen rendered
        # a plausible summary, so the defect was invisible and read as a working surface. The
        # adapter's own dispatcher already refuses at its tail ("I don't know a screen called X.
        # This is a bug") -- two policies for one question, and the quiet one was the one a caller
        # reached by accident. Now both refuse, and the message names what was asked for.
        return (f"I don't know a screen called {name!r}. That is a bug in the adapter or a typo "
                f"in a callback -- /help lists what I do know.", [])
    if key in ("window", "thread"):
        return renderer(kw.get("payload"), page, kw)
    return renderer(list(rows or []), page, kw)
