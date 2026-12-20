"""The Telegram renderer (adapters/telegram/render.py): state in, message out.

The renderer is the only thing between the kernel's state and a phone screen, and the
failure it exists to prevent is a silent one: a button dropped to fit, a subject too wide
for a thumb, a quiet day rendered exactly like a broken connection. These tests pin the
shapes the API promises and the two guards the surface shipped broken once before
(`tests/test_telegram_surface.py` measures the same class of defect on the digest side).
"""

import calendar
from datetime import datetime, timezone
import importlib.util
import os
from pathlib import Path
import sys
import unittest

REPO = Path(__file__).resolve().parents[1]
RENDER = REPO / "adapters" / "telegram" / "render.py"

spec = importlib.util.spec_from_file_location("holon_render", RENDER)
R = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = R
spec.loader.exec_module(R)


def _id(n: int) -> str:
    """A stable, valid-looking id; the shape is what matters, not the digits."""
    return f"tsk_01M5Q{n:04d}A7BX9C2D3E4F5G6H7J8K9L0"


def _decision(n: int, text: str | None = None) -> dict:
    return {"text": text or f"approve? Operation: notes-digest-{n} (holon plan show {_id(n)})",
            "id": _id(n), "kind": "decision", "action": f"plan show {_id(n)}"}


def _question(n: int, text: str | None = None) -> dict:
    return {"text": text or f"question on Routine: which mailbox? (holon task show {_id(n)})",
            "id": _id(n), "kind": "question", "action": f"task show {_id(n)}"}


def _incident(n: int, cls: str = "permission") -> dict:
    return {"text": f"incident: doctor reports {cls} (holon task show {_id(n)})",
            "id": _id(n), "kind": "incident", "failure_class": cls}


def _notice(n: int) -> dict:
    return {"text": f"notice: the schedule advanced (holon task show {_id(n)})",
            "id": _id(n), "kind": "notice"}


def _rows_of(*, decisions=0, questions=0, incidents=0, notices=0) -> list[dict]:
    rows: list[dict] = []
    n = 0
    for _ in range(decisions):
        n += 1
        rows.append(_decision(n))
    for _ in range(questions):
        n += 1
        rows.append(_question(n))
    for _ in range(incidents):
        n += 1
        rows.append(_incident(n))
    for _ in range(notices):
        n += 1
        rows.append(_notice(n))
    return rows


def _key_rows(rows: list[dict], buttons_per_row: int = 2) -> list[list[dict]]:
    return [[{"text": f"b{j}-{i}", "callback_data": f"act:b{j}:{_id(i)}"}
             for j in range(buttons_per_row)] for i, _ in enumerate(rows, 1)]


def _body_of(pieces) -> str:
    return "\n".join(body for body, _ in pieces)


def _keyboard_of(pieces) -> list[list[dict]]:
    out: list[list[dict]] = []
    for _body, keyboard in pieces:
        out += keyboard
    return out


class TheKeyboardIsAnArrayOfRows(unittest.TestCase):
    """Telegram's `inline_keyboard` is `[[button, ...], ...]` -- a list of ROWS.

    WHY THIS IS A GUARD AND NOT A DETAIL. The digest chunker once `extend`-ed a row's
    buttons into the flat list, so `_fit` returned `[btn, btn, btn, [nav...]]` for every
    input. A bare button dict where the API requires an array is a 400, and the message is
    rejected. No shape check existed, so every digest was refused and nothing noticed.
    """

    def test_every_keyboard_entry_is_a_row_of_buttons(self):
        rows = _rows_of(decisions=3, questions=2, incidents=4)
        text = "\n".join(f"• {_subject_of(r)}"
                         for r in rows)
        nav = [[{"text": "Status", "callback_data": "nav:home"}]]
        pieces = R.fit(text, _key_rows(rows) + nav)
        for msg_no, (_body, keyboard) in enumerate(pieces, 1):
            self.assertIsInstance(keyboard, list)
            for entry in keyboard:
                self.assertIsInstance(entry, list,
                                       f"message {msg_no}: a bare button where a row is required")
                for button in entry:
                    self.assertIsInstance(button, dict)
                    self.assertIn("text", button)
                    self.assertIn("callback_data", button)

    def test_a_row_is_never_spliced_across_pieces(self):
        rows = _rows_of(incidents=40)
        text = "\n".join("• number " + str(i) for i in range(1, 41))
        pieces = R.fit(text, _key_rows(rows, buttons_per_row=3))
        total = sum(1 for _b, kb in pieces for row in kb for b in row
                    if str(b["callback_data"]).startswith("act:"))
        self.assertEqual(120, total, "a button that could not fit must start a new piece, never vanish")


class ChunkBudgetsAreHeld(unittest.TestCase):
    """The fitter is `render.fit`: the renderer owns the budget and the split.

    It was two functions -- `render.chunk` here and `holon_telegram._fit` in the adapter --
    with only the adapter's one live. Two fitters over one budget is how a button went missing
    on one path and not the other, so the adapter's fitter moved here and the dead twin went.
    """

    def test_a_long_message_splits_into_pieces_that_all_fit(self):
        n = 45
        rows = _rows_of(decisions=n)
        # the subject is built first: a newline inside an f-string expression is a SyntaxError
        # before Python 3.12 (PEP 701), and the CI matrix runs 3.11
        subjects = ["approve? Operation: a-very-long-subject-" + str(i) * 40
                    + " (holon plan show tsk_01M5Q00A7BX9C2D3E4F5G6H7J8K9L0)"
                    for i in range(1, n + 1)]
        text = "\n".join(f"• {R.subject(s)}" for s in subjects)
        nav = [[{"text": "Status", "callback_data": "nav:home"},
                 {"text": "Inbox", "callback_data": "nav:inbox"}]]
        pieces = R.fit(text, _key_rows(rows, buttons_per_row=2) + nav)
        self.assertGreater(len(pieces), 1, "45 rows cannot fit in one message")
        for body, keyboard in pieces:
            self.assertLessEqual(len(body), R.MAX_MESSAGE_CHARS)
            self.assertLessEqual(sum(len(r) for r in keyboard), R.MAX_BUTTONS)
        action_buttons = [b for _body, kb in pieces for row in kb for b in row
                          if str(b["callback_data"]).startswith("act:")]
        self.assertEqual(2 * n, len(action_buttons), "every row's buttons survive the split")

    def test_the_nav_rows_are_counted_against_the_button_bill(self):
        """The nav is appended to every piece, so it has to be budgeted BEFORE the split.

        The budget was checked against the content rows alone and the nav rows were added
        afterwards, so a full screen shipped 90 content buttons plus its nav -- and Telegram
        refuses a keyboard over 100. The fitter now reserves room for the nav first.
        """
        # 45 rows x 2 buttons is exactly the cap; the nav's two more put it over.
        n = 45
        rows = _rows_of(incidents=n)
        text = "\n".join(f"• number {i}" for i in range(1, n + 1))
        nav = [[{"text": "Home", "callback_data": "nav:home"},
                {"text": "People", "callback_data": "nav:people"}]]
        pieces = R.fit(text, _key_rows(rows, buttons_per_row=2) + nav)
        self.assertGreater(len(pieces), 1, "45 rows plus a two-button nav cannot be one message")
        for body, keyboard in pieces:
            self.assertLessEqual(sum(len(r) for r in keyboard), R.MAX_BUTTONS,
                                 "the keyboard on the wire exceeds Telegram's cap")
        # and nothing was dropped to make it fit
        acts = [b for _b, kb in pieces for row in kb for b in row
                if str(b["callback_data"]).startswith("act:")]
        self.assertEqual(2 * n, len(acts))

    def test_a_headline_too_long_for_one_message_gets_its_own_pieces(self):
        line = "• " + "x" * (R.MAX_MESSAGE_CHARS + 400)
        rows = [_decision(1)]
        nav = [[{"text": "Home", "callback_data": "nav:home"}]]
        pieces = R.fit(line, [_key_rows(rows)[0]] + nav)
        self.assertGreater(len(pieces), 1, "an over-long line is split, never truncated")
        for body, keyboard in pieces:
            self.assertLessEqual(len(body), R.MAX_MESSAGE_CHARS)
            self.assertTrue(keyboard, "every piece still carries the nav the reader needs")

    def test_empty_input_is_one_honest_piece(self):
        nav = [[{"text": "Home", "callback_data": "nav:home"}]]
        self.assertEqual([("Nothing needs you.", nav)], R.fit("", list(nav)))
        self.assertEqual([("Nothing needs you.", [])], R.fit("", []))


class CallbackDataFitsWhatTelegramAccepts(unittest.TestCase):
    """64 BYTES, not 64 characters, or the tap is rejected before it reaches us.

    A failure class and a department slug are the two callbacks that carry real prose. Clipped
    naively, two classes sharing a prefix would collapse onto one button that opens the wrong
    group, so the renderer clips AND hashes and the adapter matches the hash back.
    """

    def test_a_short_callback_is_left_alone(self):
        self.assertEqual(R._button("Status", "nav:home")["callback_data"], "nav:home")

    def test_a_long_failure_class_still_fits_and_stays_distinct(self):
        a = "open:incidents:" + "doctor reports the telegram surface is dead " * 4 + "alpha"
        b = "open:incidents:" + "doctor reports the telegram surface is dead " * 4 + "beta"
        ba, bb = R._button("A", a), R._button("B", b)
        for button in (ba, bb):
            self.assertLessEqual(len(button["callback_data"].encode()), R.MAX_CALLBACK_BYTES)
        self.assertNotEqual(ba["callback_data"], bb["callback_data"],
                            "two classes sharing a prefix must not become one button")

    def test_multibyte_prose_is_budgeted_in_bytes(self):
        # 40 Devanagari characters are 120 bytes: a character count would let this through.
        long_slug = "वि" * 40
        button = R._button("V", f"nav:people:dept:{long_slug}")
        self.assertLessEqual(len(button["callback_data"].encode()), R.MAX_CALLBACK_BYTES)

    def test_the_hash_round_trips_through_the_adapter(self):
        """The adapter resolves a clipped callback back by recomputing the same hash."""
        import importlib.util
        import sys
        from pathlib import Path
        path = Path(__file__).resolve().parents[1] / "adapters" / "telegram" / "holon_telegram.py"
        spec = importlib.util.spec_from_file_location("_ht_roundtrip", path)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = mod
        spec.loader.exec_module(mod)
        value = "doctor reports " * 20 + "tail"
        clipped = R._button("D", f"open:incidents:{value}")["callback_data"]
        short = clipped.split(":", 2)[2]
        self.assertEqual(mod.Bot._unclip(short, {"something else", value}), value)
        # and a value that matches nothing is left as it arrived, not guessed at
        self.assertEqual(mod.Bot._unclip(short, {"unrelated"}), short)


class SubjectIsTheLineAThumbReads(unittest.TestCase):

    def test_the_trailing_command_and_id_are_stripped(self):
        line = "approve? Operation: the community facilitator cycle, 4 times a day (holon plan show tsk_01M7HKY9RHYV58KJCBX95JXZCX)"
        self.assertEqual("Operation: the community facilitator cycle, 4 times a day",
                         R.subject(line))

    def test_the_incident_shape_is_stripped_too(self):
        line = "incident: doctor reports code.dirty (holon task show tsk_01M7K6CFEAGQH2S4DHK4JDYPCG)"
        self.assertEqual("doctor reports code.dirty", R.subject(line))

    def test_a_leading_label_is_stripped_for_every_documented_kind(self):
        for label in ("approve? ", "incident: ", "failed: ", "notice: "):
            self.assertEqual("something needs you",
                             R.subject(label + "something needs you"),
                             f"the caller passes the kind; the label is not the subject")

    def test_a_long_subject_is_cut_on_a_word_boundary(self):
        line = ("approve? Operation: " + "alpha bravo charlie delta echo " * 12
                + " (holon plan show tsk_01M7HKY9RHYV58KJCBX95JXZCX)")
        out = R.subject(line)
        self.assertLessEqual(len(out), R.SUBJECT_CHARS + 1)
        self.assertTrue(out.endswith("…"))

    def test_the_subject_is_never_empty(self):
        for line in ("", "   ", "(holon plan show tsk_01M7HKY9RHYV58KJCBX95JXZCX)",
                     "approve? ", "notice: "):
            self.assertTrue(R.subject(line).strip(), f"the renderer must never print silence for {line!r}")


class StatusWordsArePlainEnglish(unittest.TestCase):

    def test_every_documented_token_maps(self):
        documented = {
            "open": "in hand", "blocked": "stuck", "waiting": "waiting on something",
            "needs_input": "waiting for you", "done": "finished", "failed": "failed",
            "cancelled": "stopped", "ready": "waiting for someone",
            "claimed": "being worked on", "research": "researching", "shape": "shaping",
            "plan": "planning", "approve": "your call", "execute": "doing it",
            "verify": "checking", "retro": "reviewing",
            "probation": "new — first 30 days", "paused": "paused", "retired": "left",
        }
        for token, expected in documented.items():
            self.assertEqual(expected, R.status_word(token), token)

    def test_an_unknown_token_passes_through_with_underscores_replaced(self):
        self.assertEqual("some weird state", R.status_word("some_weird_state"))
        self.assertEqual("quarterly review", R.status_word("quarterly_review"))

    def test_an_empty_token_renders_as_nothing(self):
        self.assertEqual("", R.status_word(""))


class SeverityAndTimeAreReaderFacing(unittest.TestCase):

    def test_severity_glyphs_group_to_three_claims(self):
        self.assertEqual("🔴", R.severity_glyph("critical"))
        self.assertEqual("🔴", R.severity_glyph("high"))
        self.assertEqual("🟠", R.severity_glyph("medium"))
        self.assertEqual("🟢", R.severity_glyph("low"))
        self.assertEqual("🟢", R.severity_glyph("info"))

    def test_an_unknown_severity_claims_nothing(self):
        self.assertEqual("⚪", R.severity_glyph("something-else"))
        self.assertEqual("⚪", R.severity_glyph(""))

    def test_relative_time_is_timezone_safe(self):
        # a naive stamp is read as UTC; the same wall clock read as local time would
        # look 5½ hours stale on this host
        naive = datetime(2026, 11, 18, 5, 0, 0)
        aware = naive.replace(tzinfo=timezone.utc)
        now = calendar.timegm(naive.timetuple()) + 180
        self.assertEqual("3 minutes ago", R.relative_time("2026-11-18T05:00:00", now=now))
        self.assertEqual(R.relative_time("2026-11-18T05:00:00+00:00", now=now),
                         R.relative_time("2026-11-18T05:00:00", now=now))
        self.assertNotIn("hours", R.relative_time("2026-11-18T05:00:00", now=now))

    def test_yesterday_and_absolute_dates(self):
        now = calendar.timegm(datetime(2026, 11, 18, 5).timetuple())
        self.assertEqual("yesterday", R.relative_time("2026-11-17T04:00:00Z", now=now))
        self.assertEqual("on 1 Sep", R.relative_time("2026-09-01T04:00:00Z", now=now))
        self.assertEqual("on 1 Sep 2020", R.relative_time("2020-09-01T04:00:00Z", now=now))

    def test_a_timestamp_from_the_future_is_just_now(self):
        now = calendar.timegm(datetime(2026, 11, 18, 5).timetuple())
        self.assertEqual("just now", R.relative_time("2026-11-18T06:00:00Z", now=now))


class AbsenceStatesSayWhatHappened(unittest.TestCase):

    def test_an_empty_inbox_is_calm_and_say_so(self):
        text, keyboard = R.absence("empty")
        self.assertIn("Nothing needs you.", text)
        self.assertTrue(keyboard and all(isinstance(r, list) for r in keyboard))

    def test_a_new_organisation_says_there_is_nothing_yet(self):
        text, keyboard = R.absence("new")
        self.assertIn("no teams and no people", text)
        self.assertTrue(keyboard)

    def test_kernel_down_is_distinguishable_from_quiet(self):
        down_text, down_keys = R.absence("kernel_down")
        empty_text, empty_keys = R.absence("empty")
        self.assertNotEqual(down_text, empty_text)
        self.assertNotEqual([b["callback_data"] for r in down_keys for b in r],
                            [b["callback_data"] for r in empty_keys for b in r])
        self.assertIn("connection", down_text)
        self.assertIn("🔄", "".join(b["text"] for r in down_keys for b in r))

    def test_an_error_says_what_failed_and_that_nothing_was_changed(self):
        text, keyboard = R.absence("error", reason="the digest could not be built")
        self.assertIn("That didn't work", text)
        self.assertIn("the digest could not be built", text)
        self.assertIn("Nothing was changed.", text)
        self.assertTrue(keyboard)

    def test_gone_and_not_chair_are_backed_by_buttons(self):
        gone_text, gone_keys = R.absence("gone", detail="the operation was cancelled")
        self.assertIn("That's gone.", gone_text)
        self.assertTrue(gone_keys)
        refusal_text, refusal_keys = R.absence("not_chair")
        self.assertTrue(refusal_text.strip() and refusal_keys)

    def test_no_absence_renders_nothing(self):
        for kind in ("empty", "new", "kernel_down", "error", "gone", "not_chair", "something-new"):
            text, keyboard = R.absence(kind)
            self.assertTrue(text.strip(), kind)
            self.assertTrue(keyboard, kind)
            for row in keyboard:
                self.assertIsInstance(row, list)
                for button in row:
                    self.assertIsInstance(button, dict)


class InboxShowsOnlyWhatNeedsAnAnswer(unittest.TestCase):

    def test_decision_and_question_rows_only(self):
        rows = _rows_of(decisions=2, questions=1, incidents=3, notices=2)
        text, keyboard = R.screen("inbox", rows)
        self.assertNotIn("incident", text.lower().split("•")[0])
        rendered = sum(1 for line in text.splitlines() if line.startswith("•"))
        self.assertEqual(3, rendered, "incidents and notices are not the inbox's job")
        actions = [b["callback_data"] for row in keyboard for b in row]
        self.assertTrue(any(a.startswith("act:approve:") for a in actions))
        self.assertTrue(any(a.startswith("act:answer:") for a in actions))

    def test_a_decision_row_offers_approve_and_reject(self):
        text, keyboard = R.screen("inbox", [_decision(1)])
        labels = [b["text"] for row in keyboard for b in row]
        self.assertIn("✅ Approve", labels)
        self.assertIn("✖ Reject", labels)

    def test_a_question_row_offers_answer(self):
        text, keyboard = R.screen("inbox", [_question(1)])
        labels = [b["text"] for row in keyboard for b in row]
        self.assertIn("💬 Answer", labels)
        self.assertNotIn("✅ Approve", labels)

    def test_inbox_with_nothing_owed_says_nothing_needs_you(self):
        text, keyboard = R.screen("inbox", _rows_of(incidents=2, notices=1))
        self.assertIn("Nothing needs you.", text)


class IncidentsAreGroupedNeverListed(unittest.TestCase):

    def test_five_incidents_in_one_class_render_as_one_group(self):
        rows = [_incident(i, "route_timeout") for i in range(1, 6)]
        text, keyboard = R.screen("incidents", rows)
        self.assertEqual(1, sum(1 for line in text.splitlines() if line.startswith("•")))
        labels = [b["text"] for row in keyboard for b in row]
        self.assertIn("Open · 5", labels)
        self.assertNotEqual(5, sum(1 for b in labels if b.startswith("Open ·")))

    def test_groups_are_counted_per_class(self):
        rows = ([_incident(i, "route_timeout") for i in range(1, 4)]
                + [_incident(i, "permission") for i in range(4, 7)]
                + [_incident(7, "no_output")])
        text, keyboard = R.screen("incidents", rows)
        self.assertIn("route timeout · 3", text)
        self.assertIn("permission · 3", text)
        self.assertIn("no output · 1", text)


class ScreensPaginateAndNavigate(unittest.TestCase):

    LIST_SCREENS = ("inbox", "incidents", "approvals", "people", "health")

    def _rows_for(self, name: str, n: int) -> list[dict]:
        if name == "inbox":
            return _rows_of(decisions=n)
        if name == "approvals":
            # The adapter marks whose row it is (`mine`); a fixture that omits it is a queue of
            # nobody's and renders the empty state.
            return [dict(r, mine=True) for r in _rows_of(decisions=n)]
        if name == "incidents":
            return [_incident(i, f"class_{i}") for i in range(n)]
        if name == "people":
            return [{"department": f"Dept {i}", "name": f"Person {i}",
                     "role": "researcher", "status": "active"} for i in range(n)]
        if name == "health":
            return [{"severity": ["critical", "high", "medium", "low"][i % 4],
                     "text": f"finding {i}"} for i in range(n)]
        raise AssertionError(name)

    def test_a_second_page_exists_past_max_rows(self):
        for name in self.LIST_SCREENS:
            n = R.MAX_ROWS * 2 + 1
            rows = self._rows_for(name, n)
            first, _ = R.screen(name, rows, 0)
            second, _ = R.screen(name, rows, 1)
            self.assertNotEqual(first, second, name)
            # the header names the page and the total; the total depends on how the
            # screen paginates (rows for lists, rendered lines for people/health)
            self.assertIn("page 1 of ", first, name)
            self.assertIn("page 2 of ", second, name)

    def test_every_piece_carries_navigation(self):
        for name in self.LIST_SCREENS:
            n = R.MAX_ROWS + 5
            rows = self._rows_for(name, n)
            for page in range(R._pages(len(rows))):
                text, keyboard = R.screen(name, rows, page)
                flat = [b for row in keyboard for b in row]
                callbacks = [b["callback_data"] for b in flat]
                self.assertTrue(any(str(c).startswith("nav:") for c in callbacks),
                                f"{name} page {page} offers no way to move")
                if page > 0:
                    self.assertTrue(any(b["text"] == "◀" for b in flat), name)

    def test_a_single_page_screen_still_carries_navigation(self):
        for name in self.LIST_SCREENS:
            rows = self._rows_for(name, 3)
            text, keyboard = R.screen(name, rows, 0)
            flat = [b for row in keyboard for b in row]
            self.assertTrue(flat, name)
            self.assertTrue(any(str(b["callback_data"]).startswith("nav:") for b in flat), name)


class ItemFitsAndNamesItsId(unittest.TestCase):

    def test_the_detail_view_carries_the_whole_body_and_the_fitter_splits_it(self):
        """THE CONTRACT THIS REPLACES. It asserted the item was CAPPED at 2600 characters.

        That cap is the defect the operator reported -- "the lines are cropped at a hard-cap,
        why?" -- and the test was holding it in place: an item is what a reader deliberately
        OPENED, so truncating it to the same budget as a scanned list row throws away the reason
        they tapped. The honest contract is: the renderer emits the whole thing, and `fit()`
        cuts it into Telegram-sized messages. So this asserts both halves.
        """
        rows = [{"text": "approve? Operation: the weekly digest routine, runs once a day, full lane (holon plan show tsk_01M7HKY9RHYV58KJCBX95JXZCX)",
                 "id": "tsk_01M7HKY9RHYV58KJCBX95JXZCX", "kind": "decision"}]
        body = "\n".join(f"line {i}: " + "detail " * 12 for i in range(120))
        text, keyboard = R.screen("item", rows, id="tsk_01M7HKY9RHYV58KJCBX95JXZCX", body=body)
        # 1. nothing was cropped: the last line is present
        self.assertIn("line 119:", text, "the item cropped its body instead of carrying it")
        self.assertNotIn("…", text.split("🆔 ")[0].split("*", 2)[-1][:2000],
                         "the body was cut with an ellipsis")
        # 2. the id is still shown once, at the end
        self.assertIn("🆔 tsk_01M7…5JXZCX", text)
        self.assertNotIn("tsk_01M7HKY9RHYV58KJCBX95JXZCX", text.split("🆔 ", 1)[0])
        # 3. and the fitter is what makes it sendable: every piece is inside the message budget
        pieces = R.fit(text, list(keyboard))
        self.assertGreater(len(pieces), 1, "a 11,000-character item cannot be one message")
        for piece, _keys in pieces:
            self.assertLessEqual(len(piece.encode()), 4096,
                                 "a piece Telegram would refuse: MarkdownV2 escapes count too")

    def test_id_is_shown_once_at_the_end(self):
        rows = [{"text": "something (holon task show tsk_01M7HKY9RHYV58KJCBX95JXZCX)",
                 "id": "tsk_01M7HKY9RHYV58KJCBX95JXZCX", "kind": "decision"}]
        text, _ = R.screen("item", rows, body="a detail")
        self.assertEqual(1, text.count("tsk_01M7…5JXZCX"))


class PeopleAndHealthAndHomeRender(unittest.TestCase):

    def test_people_shows_departments_then_employees(self):
        rows = [{"department": "Engineering", "name": "Ada", "role": "head", "status": "active"},
                {"department": "Engineering", "name": "Bo", "role": "researcher", "status": "probation"},
                {"department": "Operations", "name": "Cy", "role": "steward", "status": "paused"}]
        text, keyboard = R.screen("people", rows)
        eng = text.index("👥 Engineering")
        ops = text.index("👥 Operations")
        self.assertLess(eng, ops)
        self.assertIn("Ada — head · active", text)
        self.assertIn("Bo — researcher · new — first 30 days", text)

    def test_health_groups_findings_by_severity(self):
        rows = [{"severity": "critical", "text": "the database is read-only"},
                {"severity": "high", "text": "backups are stale"},
                {"severity": "medium", "text": "three drives are slow"},
                {"severity": "low", "text": "an old log rotation"}]
        text, keyboard = R.screen("health", rows)
        self.assertIn("🔴 critical", text)
        self.assertIn("🟠 medium", text)
        self.assertIn("🟢 low", text)

    def test_home_renders_five_summary_lines(self):
        rows = _rows_of(decisions=2, incidents=1)
        text, keyboard = R.screen("home", rows, teams=6, needs_you=2, in_flight=9,
                                  attention=1, heartbeat="2026-11-18T05:00:00Z")
        lines = [line for line in text.splitlines() if line.strip()]
        self.assertEqual(5, len(lines))
        for label in ("Teams", "Needs you", "In flight", "Attention", "Last heartbeat"):
            self.assertTrue(any(line.startswith(label) for line in lines), label)
        flat = [b for row in keyboard for b in row]
        # Three rows since 2026-11-24 (Why stuck / Window / Agents). The count moved because the
        # nav listed 6 of 13 screens; the row-width guard in `TheNavReachesTheScreensThatExist`
        # is what keeps a third row from becoming a menu.
        self.assertEqual(3, len(keyboard), "home offers exactly the three-row nav")
        self.assertTrue(flat)

    def test_an_unknown_screen_is_refused_not_rendered_as_home(self):
        """THIS TEST USED TO ASSERT THE DEFECT.

        It pinned `screen("no-such-screen")` rendering the org summary, which was the silent-empty
        shape: a typo in a callback or a renamed screen produced a plausible screen rather than an
        error, so the defect was invisible. The adapter's own dispatcher refuses at its tail;
        now both do. See `AnUnknownScreenNameRefuses` for the full argument.
        """
        rows = _rows_of(decisions=1)
        text, keyboard = R.screen("no-such-screen", rows, teams=1)
        self.assertNotIn("Teams", text)
        self.assertIn("no-such-screen", text, "the refusal must name what was asked for")


class PathsNeverLeakWhereTheHostRuns(unittest.TestCase):

    def test_an_absolute_home_path_is_redacted(self):
        home = os.sep.join(["", "home", "operator", "holon", "state", "run.db"])
        redacted = R.redact_paths(f"the run failed at {home}")
        self.assertNotIn("/home", redacted)
        self.assertNotIn("operator", redacted)
        self.assertIn("the instance's", redacted)

    def test_a_path_outside_the_instance_is_still_unnamed(self):
        elsewhere = os.sep.join(["", "home", "operator", "anything", "x.db"])
        self.assertNotIn("/home", R.redact_paths(elsewhere))

    def test_plain_prose_is_untouched(self):
        self.assertEqual("no paths here", R.redact_paths("no paths here"))


class TheBoardIsGroupedByStage(unittest.TestCase):
    """T-12. A flat list of 339 ready rows is a wall; a board is a map.

    The board rendered `task list --stages --status ready` as `• [plan] title` -- the stage as a
    PREFIX on every line, 15 lines max, no group, no count, no way to reach the other 324. A
    reader asks "what is waiting in each lane", and the screen answers "here are fifteen things".
    """

    ROWS = ([{"id": f"tsk_{i}", "stage": "plan", "title": f"Plan the thing {i}",
              "assignee": None} for i in range(9)]
            + [{"id": f"tsk_{i}", "stage": "research", "title": f"Research the thing {i}",
                "assignee": "emp:1"} for i in range(4)]
            + [{"id": "tsk_x", "stage": "execute", "title": "Do the thing",
                "assignee": "emp:2"}])

    def test_every_stage_on_the_board_is_named_with_its_count(self):
        text, _ = R.screen("board", self.ROWS)
        for stage, n in (("plan", 9), ("research", 4), ("execute", 1)):
            self.assertIn(stage, text, f"{stage} is missing from the board")
            self.assertRegex(text, rf"{stage}\s*·\s*{n}\b",
                             f"{stage} does not carry its count: a group with no count is a "
                             f"category nobody can judge")

    def test_a_group_opens_only_its_own_stage(self):
        """The point of a group is that it is a door, not a label."""
        _text, keyboard = R.screen("board", self.ROWS)
        groups = [b["callback_data"] for row in keyboard for b in row
                  if str(b["callback_data"]).startswith("open:board:")]
        self.assertEqual(len(groups), 3, "one button per stage, not one per row")
        for stage in ("plan", "research", "execute"):
            self.assertIn(f"open:board:{stage}", groups)

    def test_a_one_row_stage_is_still_reachable_without_a_second_tap(self):
        """A class of one must not hide its only row behind a screen."""
        _text, keyboard = R.screen("board", self.ROWS)
        flats = [b["callback_data"] for row in keyboard for b in row]
        self.assertIn("act:show:tsk_x",
                      flats,
                      "the only execute row is hidden behind its group button")

    def test_the_board_paginates_its_groups(self):
        rows = [{"id": f"tsk_{i}", "stage": f"stage_{i % 20}", "title": f"t{i}",
                 "assignee": None} for i in range(40)]
        first, _ = R.screen("board", rows, 0)
        second, _ = R.screen("board", rows, 1)
        self.assertNotEqual(first, second, "twenty stages must paginate")
        self.assertIn("page 1 of ", first)

    def test_an_empty_board_says_so(self):
        text, _ = R.screen("board", [])
        self.assertIn("Nothing is ready", text)


class TheApprovalsScreenSaysWhoseQueueItIs(unittest.TestCase):
    """T-13. 218 Chair-routed rows and 2 emp-routed ones rendered as one list of 220.

    The screen asked `--approver all` and labelled nothing, so a reader could not tell which
    approvals were theirs to make. Measured read-only on the live instance 2026-11-23.
    """

    ROWS = [
        # `mine` is the ADAPTER'S judgement (it knows who the reader is); the renderer renders it.
        # A renderer that compared `approver` against the word "chair" would restate a kernel actor
        # name, which `lint surface.vocab` refuses.
        {"id": "stg_chair", "grade": 3, "mine": True,
         "text": "G3 · Approve the platform plan", "approver": "chair"},
        {"id": "stg_head", "grade": 2, "mine": False,
         "text": "G2 · Approve the design change",
         "approver": "emp:emp_01M76Z7AQ959B30E0K6RD5HQGJ"},
    ]

    def test_every_row_names_its_owner(self):
        """In the ALL view, because that is the only view where both owners coexist."""
        text, _ = R.screen("approvals", self.ROWS, view="all")
        self.assertIn("Approve the platform plan", text)
        self.assertIn("you", text.lower(),
                      "the Chair's own row must read as theirs")
        self.assertIn("emp:", text,
                      "the emp-routed row must name the owner it routes to")

    def test_the_default_view_is_the_chairs_own(self):
        text, _ = R.screen("approvals", self.ROWS, view="yours")
        self.assertNotIn("emp:", text,
                         "the default view showed rows the Chair cannot decide")
        self.assertIn("Approvals · yours", text,
                      "the default view must say whose queue it is")

    def test_the_all_view_shows_both_and_says_so(self):
        text, _ = R.screen("approvals", self.ROWS, view="all")
        self.assertIn("emp:", text)
        self.assertIn("all", text.lower())

    def test_a_toggle_exists_between_the_two_views(self):
        _text, keyboard = R.screen("approvals", self.ROWS, view="yours")
        data = [b["callback_data"] for row in keyboard for b in row]
        self.assertIn("nav:approvals:all", data,
                      "the default view offers no way to see the whole queue")
        _text, keyboard = R.screen("approvals", self.ROWS, view="all")
        data = [b["callback_data"] for row in keyboard for b in row]
        self.assertIn("nav:approvals", data,
                      "the all view offers no way back to the Chair's own queue")


class TheWindowScreenAnswersWhatHappened(unittest.TestCase):
    """T-14. `holon window --hours N` already computes it; the phone could not ask.

    "What happened while I was away" is the first question a Chair asks, and `_SCREENS` had no
    entry for it. The kernel's answer is a run/dispatch census with the refusals that explain
    themselves -- which is exactly the shape a reader acts on.
    """

    PAYLOAD = {
        "window": {"hours": 24.0, "since": "2026-11-22T04:06:25Z"},
        "runs": {"total": 491, "by_status": {"succeeded": 412, "failed": 78, "timeout": 1},
                 "failures_by_class": {"result_landed": 56, "permission": 15}},
        "dispatches": {"total": 3440, "refused": 2947, "dispatched": 491,
                       "refusals_by_reason": {"no claimable work": 13}},
    }

    def test_the_census_is_rendered_as_counts_not_json(self):
        text, _ = R.screen("window", payload=self.PAYLOAD)
        self.assertIn("491", text, "the run total is the headline")
        self.assertIn("78", text, "failures are what a reader acts on")
        self.assertNotIn('"by_status"', text, "the screen shipped the kernel's JSON")

    def test_the_failure_classes_are_named(self):
        text, _ = R.screen("window", payload=self.PAYLOAD)
        self.assertIn("result_landed", text.replace("_", "_"),
                      "a class is the handle a reader takes to the incident")
        self.assertIn("permission", text)

    def test_the_window_says_how_long_it_covers(self):
        text, _ = R.screen("window", payload=self.PAYLOAD)
        self.assertIn("24", text, "a count with no window is not comparable")

    def test_the_top_refusal_is_shown_because_it_is_the_explanation(self):
        text, _ = R.screen("window", payload=self.PAYLOAD)
        self.assertIn("no claimable work", text)

    def test_an_empty_window_says_so_rather_than_showing_zeroes(self):
        text, _ = R.screen("window", payload={"window": {"hours": 24.0},
                                      "runs": {"total": 0, "by_status": {}},
                                      "dispatches": {"total": 0, "refused": 0}})
        self.assertIn("Nothing", text)


class ThePhoneCanReadAMessageThread(unittest.TestCase):
    """T-15. The kernel has five `msg` verbs; the phone used one, by id.

    `msg inbox` returns rows carrying `thread_id`, `to_ref` and `ack_required`. A reader cannot
    reply to a thread they cannot see.
    """

    ROWS = [
        {"id": "msg_1", "kind": "proposal", "body": "Should we adopt the new policy?",
         "sender": "emp:emp_01M76Z7BPJ1MGAJ3HNGKWNS2KQ", "to_ref": "dept:engineering",
         "thread_id": "th_1", "ack_required": True, "acked_at": None,
         "ts": "2026-11-23T00:47:10Z", "task_id": None},
        {"id": "msg_2", "kind": "reply", "body": "Yes, with a caveat.",
         "sender": "emp:emp_01M76Z7B08AESSPVZW0851EPCD", "to_ref": "dept:engineering",
         "thread_id": "th_1", "ack_required": False, "acked_at": "2026-11-23T01:00:00Z",
         "ts": "2026-11-23T01:00:00Z", "task_id": None},
    ]

    def test_the_inbox_names_the_target_and_the_sender(self):
        text, _ = R.screen("messages", self.ROWS)
        self.assertIn("Should we adopt", text, "the body is what the reader came for")
        self.assertIn("dept:engineering", text, "a message with no target cannot be answered")

    def test_a_reply_is_shown_under_its_thread_not_as_a_second_message(self):
        text, _ = R.screen("messages", self.ROWS)
        self.assertIn("Yes, with a caveat", text)
        self.assertLess(text.index("Should we adopt"), text.index("Yes, with a caveat"),
                        "a reply rendered before its question reads as a new topic")

    def test_a_required_acknowledgement_is_named_and_offered(self):
        """`holon msg ack` exists (T-20), so the button that calls it can exist too.

        It did not when this screen was written: the requirement was shown and the verb withheld,
        because a button that calls a command the kernel lacks is a promise nobody keeps. The verb
        is in, so the button is too -- and it is a mutation, so it takes two taps.
        """
        text, keyboard = R.screen("messages", self.ROWS)
        data = [b["callback_data"] for row in keyboard for b in row]
        self.assertIn("act:ack:msg_1", data,
                      "a message that requires an acknowledgement offers none")
        self.assertIn("acknowledgement", text, "and the requirement is named in the body")

    def test_a_message_nobody_asked_to_ack_offers_no_ack_button(self):
        rows = [{"id": "msg_9", "kind": "dm", "body": "FYI", "sender": "emp:1",
                 "to_ref": "dept:eng", "thread_id": "th_9", "ts": "2026-11-23T00:00:00Z"}]
        _text, keyboard = R.screen("messages", rows)
        data = [b["callback_data"] for row in keyboard for b in row]
        self.assertFalse([d for d in data if d.startswith("act:ack")],
                         "a message with no ack requirement must not offer one")

    def test_a_thread_opens_as_one_screen(self):
        """`msg thread <id>` exists; the screen must show it as one conversation."""
        text, _ = R.screen("thread", payload={"id": "th_1", "subject": "Should we adopt the new policy?",
                                      "messages": [
                                          {"sender": "emp:a", "body": "Should we adopt?",
                                           "ts": "2026-11-23T00:47:10Z"},
                                          {"sender": "emp:b", "body": "Yes.",
                                           "ts": "2026-11-23T01:00:00Z"}]})
        self.assertIn("emp:a", text)
        self.assertIn("emp:b", text)
        self.assertIn("Yes.", text)
        self.assertLess(text.index("Should we adopt?"), text.index("Yes."),
                        "the thread must read in order")


class PlainTextGetsAWayForward(unittest.TestCase):
    """T-16. Every unmatched sentence answered "Send /help to see what I can do."

    That is a dead end with instructions for escaping it, which is not an answer. A card that
    offers the four things the kernel can actually do with a sentence is.
    """

    def test_the_card_offers_the_verbs_that_exist(self):
        text, keyboard = R.screen("route", {})
        flat = [b["callback_data"] for row in keyboard for b in row]
        for verb in ("route:message", "route:request", "route:search"):
            self.assertIn(verb, flat, f"the card does not offer {verb}")
        self.assertIn("route:discard", flat, "and a way to say no")

    def test_the_card_makes_no_promise_it_cannot_keep(self):
        """It performs no write. A button that writes before a confirm is the R4 defect."""
        _text, keyboard = R.screen("route", {})
        for row in keyboard:
            for b in row:
                self.assertNotIn(b["callback_data"].split(":")[0], ("act", "open"),
                                 "the routing card must not mutate anything")

    def test_the_card_does_not_offer_a_verb_the_kernel_lacks(self):
        _text, keyboard = R.screen("route", {})
        flat = [b["callback_data"] for row in keyboard for b in row]
        self.assertFalse([d for d in flat if d.startswith("route:") and
                          d.split(":")[1] not in ("message", "request", "search", "discard")],
                         "a verb with no kernel command behind it is a promise nobody keeps")


class EveryScreenFitsOneMessage(unittest.TestCase):
    """A page that outgrows Telegram's cap is rejected, and the rejection looks like silence.

    The dense cases are the ones that bite: one department with sixty employees, forty
    findings each carrying a long line. Paginating by GROUPS instead of by rendered lines
    let a single department push a page past the cap -- found by reading the builders, and
    pinned here so the fix cannot be undone by a refactor.
    """

    def _cases(self):
        return {
            "inbox": _rows_of(decisions=40),
            "approvals": _rows_of(decisions=40),
            "incidents": [_incident(i, f"class_{i}") for i in range(40)],
            "people": [{"department": "Engineering", "name": f"Person {i}",
                        "role": "researcher", "status": "active"} for i in range(60)],
            "health": [{"severity": ["critical", "high", "medium", "low"][i % 4],
                        "text": f"finding {i} " + "detail " * 20} for i in range(40)],
        }

    def test_no_screen_page_outgrows_the_message_budget(self):
        for name, rows in self._cases().items():
            for page in range(12):
                text, keyboard = R.screen(name, rows, page)
                self.assertLessEqual(len(text), R.MAX_MESSAGE_CHARS,
                                     f"{name} page {page} is {len(text)} chars")
                self.assertTrue(keyboard, f"{name} page {page} offers no controls")
                for row in keyboard:
                    self.assertIsInstance(row, list)
                    for button in row:
                        self.assertIsInstance(button, dict)

    def test_a_single_department_of_sixty_still_paginates(self):
        rows = [{"department": "Engineering", "name": f"Person {i}",
                 "role": "researcher", "status": "active"} for i in range(60)]
        seen = set()
        for page in range(12):
            text, _keyboard = R.screen("people", rows, page)
            seen.add(text)
            self.assertLessEqual(len(text), R.MAX_MESSAGE_CHARS)
        self.assertGreater(len(seen), 1, "sixty people in one department must paginate")


class EveryPieceSaysWhereItIs(unittest.TestCase):
    """G-9. A long reply arrives as several messages with no position: the reader cannot tell
    whether they have the whole thing. Hermes appends `(N/M)` to each piece.
    """

    def test_a_split_message_numbers_its_pieces(self):
        pieces = R.fit("x" * 9000, [])
        self.assertGreater(len(pieces), 1)
        for n, (text, _keys) in enumerate(pieces, start=1):
            self.assertIn(f"({n}/{len(pieces)})", text,
                          f"piece {n} does not say where it is")

    def test_one_message_carries_no_indicator(self):
        text, _keys = R.fit("short", [])[0]
        self.assertNotIn("(1/1)", text, "a single message does not need a position")

    def test_the_indicator_does_not_consume_the_budget(self):
        """A piece that gains an indicator must still fit: the reserve is part of the split."""
        pieces = R.fit("y" * 9000, [])
        for text, _keys in pieces:
            self.assertLessEqual(len(text.encode()), 4096,
                                 "a piece grew past Telegram's cap")


class TheAgentsMarkdownReachesThePhone(unittest.TestCase):
    """G-7. D-2 sends prose plain, so `**bold**` and `` `code` `` arrived as literal characters.
    The agent's markdown is now converted to MarkdownV2, and a reply Telegram refuses falls back
    to plain rather than being lost.
    """

    def test_bold_italic_and_code_become_entities(self):
        out = R.to_markdown_v2("**bold** and *it* and `x`")
        self.assertIn("*bold*", out)
        self.assertIn("*it*", out)
        self.assertIn("`x`", out)
        for marker in ("*", "_", "`"):
            self.assertEqual(0, out.count(marker) % 2, f"unbalanced {marker}: {out!r}")

    def test_a_link_keeps_its_label_and_target(self):
        out = R.to_markdown_v2("see [the docs](https://example.test/a_b)")
        self.assertIn("[the docs](https://example.test/a_b)", out)

    def test_prose_specials_are_escaped(self):
        out = R.to_markdown_v2("1. a.b — c! (d)")
        self.assertIn("1\\. a\\.b", out)
        self.assertIn("\\!", out)

    def test_a_lone_marker_does_not_break_the_message(self):
        """A model writes `2 * 3` and an unmatched backtick; both must survive as text.

        Only an UNESCAPED marker needs a partner: `\\*` is a literal asterisk and is balanced by
        itself, so the guard strips escapes before counting.
        """
        import re as _re
        for text in ("2 * 3", "a ` b", "**unclosed", "snake_case_name"):
            out = R.to_markdown_v2(text)
            bare = _re.sub(r"\\(.)", "", out)
            for marker in ("*", "`", "_"):
                self.assertEqual(0, bare.count(marker) % 2,
                                 f"{text!r} left {marker} unbalanced: {out!r}")

    def test_a_fence_is_preserved_verbatim(self):
        out = R.to_markdown_v2("```python\nx = 1\n```")
        self.assertIn("```python", out)
        self.assertIn("x = 1", out)

    def test_a_refused_format_falls_back_to_plain(self):
        import sys
        import tempfile
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "adapters" / "telegram"))
        from holon_telegram import Bot, FakeApi, Holon
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        bot = Bot(api, k, Path(tempfile.mkdtemp()) / "telegram-1-offset", surface="conversational")
        calls = {"n": 0}

        class _Api(FakeApi):
            def send(self, method, payload):
                api.sent.append((method, payload))   # the test reads the original recorder
                if method != "sendMessage":
                    return {"ok": True}
                calls["n"] += 1
                if payload.get("parse_mode") == "MarkdownV2":
                    return {"ok": False, "error_code": 400,
                            "description": "Bad Request: can't parse entities"}
                return {"ok": True}

        bot.api = _Api()
        ok = bot._send(42, "**bold**", markdown=True)
        self.assertTrue(ok, "the fallback did not deliver the reply")
        self.assertEqual(2, calls["n"], "the formatted send was not retried as plain")
        self.assertNotIn("parse_mode", api.sent[-1][1],
                         "the fallback must not carry the mode that was refused")

    def test_a_plain_send_is_untouched(self):
        import sys
        import tempfile
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "adapters" / "telegram"))
        from holon_telegram import Bot, FakeApi, Holon
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        bot = Bot(api, k, Path(tempfile.mkdtemp()) / "telegram-1-offset", surface="conversational")
        bot._send(42, "**bold**", mode=None)
        self.assertNotIn("parse_mode", [p for m, p in api.sent if m == "sendMessage"][0])


class AnEntityNeverSpansTwoPieces(unittest.TestCase):
    """G-1. A long line was cut by characters, so a code span or a bold pair could straddle the
    boundary -- and Telegram refuses a piece with an unclosed entity (400 "can't find end of the
    entity"), losing ~3,500 characters the reader should have seen.

    MEASURED before the fix: `"a"*3498 + "`x`" + "b"*200` split with ONE backtick in piece 0, at
    offsets 3498 and 3499 for both a code span and a `**bold**` pair. The sweep below is the guard:
    it tries every offset around the boundary rather than one chosen one, because the defect only
    appears at the offsets where the cut lands inside the marker.
    """

    def _pieces(self, text, markdown=True):
        return R.fit(text, [], markdown=markdown)

    @staticmethod
    def _bare(pieces):
        """The pieces with the `(N/M)` indicator removed, so a content guard measures content."""
        import re as _re
        return [_re.sub(r"\(\d+/\d+\) ", "", text) for text, _keys in pieces]

    def test_a_code_span_cut_at_the_boundary_is_balanced_in_both_pieces(self):
        for pad in range(3490, 3510):
            text = "a" * pad + "`x`" + "b" * 200
            pieces = self._pieces(text)
            self.assertGreater(len(pieces), 1, f"no split at {pad}")
            for n, (piece, _keys) in enumerate(pieces):
                self.assertEqual(0, piece.count("`") % 2,
                                 f"piece {n} at offset {pad} ends inside a code span: "
                                 f"{piece[-20:]!r}")

    def test_a_bold_pair_cut_at_the_boundary_is_balanced(self):
        for pad in range(3490, 3510):
            text = "a" * pad + "**x**" + "b" * 200
            for n, (piece, _keys) in enumerate(self._pieces(text)):
                self.assertEqual(0, piece.count("*") % 2,
                                 f"piece {n} at offset {pad} ends inside a bold pair")

    def test_the_pieces_still_carry_the_whole_text(self):
        """Balance must not cost content: the reader still gets every character, once."""
        text = "a" * 3498 + "`x`" + "b" * 200
        joined = "".join(self._bare(self._pieces(text)))
        # the closers and openers are the only additions, so stripping them restores the input
        stripped = joined.replace("`", "")
        self.assertEqual(text.replace("`", ""), stripped)

    def test_escaped_markers_do_not_count_as_open_entities(self):
        """An escaped `\\_` still contains a `_` character, and counting it as an open entity
        appended a `__` closer the reader saw as garbage -- and, paired across a piece
        boundary, as an entity Telegram refused (400 "can't find end of Underline entity",
        measured live on the Chair digest 2026-12-08)."""
        closers, openers = R._entity_carry(r"one \_escaped underscore and \(parens\)")
        self.assertEqual(("", ""), (closers, openers))
        # and through the fitter: no marker characters are added to plain escaped text
        text = r"a subject with \_underscores\_ and \(parens\)" * 3
        joined = "".join(p for p, _k in self._pieces(text))
        self.assertNotIn("__", joined.replace(r"\_", ""))

    def test_plain_text_is_not_padded_with_markers(self):
        """A mode-less send has no entities to balance, so a carry would be visible rubbish."""
        text = "a" * 3498 + "`x`" + "b" * 200
        joined = "".join(self._bare(self._pieces(text, markdown=False)))
        self.assertEqual(text, joined, "plain text gained marker characters")

    def test_a_fence_is_closed_and_reopened_with_its_language(self):
        text = "```python\n" + "x = 1\n" * 900 + "```\n"
        pieces = self._pieces(text)
        self.assertGreater(len(pieces), 1)
        for n, (piece, _keys) in enumerate(pieces[:-1]):
            self.assertEqual(0, piece.count("```") % 2,
                             f"piece {n} leaves a fence open")


class TheSurfaceAgreesWithTheKernel(unittest.TestCase):
    """The cross-seam guard: this pure module restates the kernel's tokens as data.

    A rename in the kernel must fail here, not render stale words at a reader — so the
    table is checked against the kernel's enumeration instead of trusting memory.
    """

    def test_statuses_rendered_here_are_kernel_statuses(self):
        from holon.core import vocab
        kernel_tokens = set()
        for name in ("WORK_STATUSES", "STAGE_STATUSES", "STAGES", "EMPLOYEE_STATUSES"):
            kernel_tokens |= set(getattr(vocab, name))
        missing = set(R._STATUS_WORDS) - kernel_tokens
        self.assertEqual(set(), missing,
                         f"the renderer restates statuses the kernel no longer declares: {missing}")

    def test_owed_kinds_agree_with_the_kernel(self):
        from holon.core import vocab
        self.assertEqual(set(vocab.DIGEST_KINDS_OWED), set(R.OWED_KINDS))

    def test_every_digest_kind_the_kernel_declares_renders_somewhere(self):
        """A NEW KIND IN THE KERNEL MUST NOT RENDER AS SILENCE.

        The renderer restates kernel enums as data (it cannot import `holon`), so a kind the
        kernel adds and the renderer does not know is a kind the Chair is never shown. The inbox
        renders only OWED kinds and the incidents screen renders the rest, so the check is
        reachable-ness across both -- not a name comparison, which would pass for a kind that is
        declared and then dropped. `tests/test_telegram_surface.py` drives the real
        `digest_rows()` for the same reason from the other side.
        """
        from holon.core import vocab
        for kind in vocab.DIGEST_KINDS:
            row = {"text": f"{kind}: something happened (holon task show "
                           f"tsk_01M5QXZ6MY437S0VFQN1KVCW2Y)",
                   "id": "tsk_01M5QXZ6MY437S0VFQN1KVCW2Y", "kind": kind}
            inbox = R.screen("inbox", [row])[0]
            incidents = R.screen("incidents", [row])[0]
            # An OWED kind belongs on the inbox; anything else belongs on the incidents screen.
            # Each must be reachable on the screen that owns it, and must NOT be silently empty
            # there -- "Nothing needs you." with a row owed is the one unrecoverable output.
            if kind in R.OWED_KINDS:
                self.assertNotIn("Nothing needs you.", inbox,
                                 f"a {kind!r} row is owed and the inbox said nothing was")
                self.assertIn("something happened", inbox,
                              f"kind {kind!r} is owed and rendered nowhere on the inbox")
            else:
                self.assertIn("something happened", incidents,
                              f"kind {kind!r} is not owed and rendered nowhere on the incidents "
                              "screen -- the Chair can never open it")


def _subject_of(row: dict) -> str:
    import re as _re
    return _re.sub(r"\s*\((?:holon )?[a-zA-Z][a-zA-Z ]+? [a-zA-Z][a-zA-Z0-9_]{5,}\)\s*$",
                  "", str(row.get("text") or "")).strip()


def _nav_rows() -> list[list[dict]]:
    return R._nav_rows()


class TestIncidentsGroupByFailureClass(unittest.TestCase):
    """200 incidents are not a list; they are a handful of numbers.

    THE DEFECT THIS PINS. `_screen_incidents` first grouped on a `failure` or `class` field.
    The kernel's `digest_rows()` emits `text`, `id`, `kind`, `action` and NOTHING else, so every
    row fell through to the literal "unclassified" and the live instance's 200 incidents
    rendered as one line: "\u2022 unclassified \u00b7 200". A screen whose entire content is one
    bucket is not a summary. The class is now derived from the subject, so no kernel change is
    needed and the grouping survives the row contract staying narrow.
    """

    ROWS = ([{"text": f"incident: doctor reports code.dirty (holon task show tsk_a{i})",
              "id": f"tsk_a{i}", "kind": "incident"} for i in range(5)]
            + [{"text": f"incident: the nightly backup failed (holon task show tsk_b{i})",
                "id": f"tsk_b{i}", "kind": "incident"} for i in range(3)])

    def test_incidents_split_into_more_than_one_group(self):
        text, _keys = R.screen("incidents", self.ROWS)
        self.assertIn("doctor reports", text)
        self.assertIn("nightly backup", text)
        self.assertNotIn("unclassified", text)

    def test_each_group_carries_its_count(self):
        text, keys = R.screen("incidents", self.ROWS)
        self.assertIn("5", text)
        self.assertIn("3", text)
        # a group is a button that opens it, carrying the same count
        flat = [b["callback_data"] for row in keys for b in row]
        self.assertTrue(any(c.startswith("open:incidents:") for c in flat))

    def test_an_unclassifiable_subject_still_renders(self):
        rows = [{"text": "incident: \u2014 (holon task show tsk_x)", "id": "tsk_x", "kind": "incident"}]
        text, keys = R.screen("incidents", rows)
        self.assertIn("unclassified", text)
        self.assertTrue(keys)


class TheAuthorityGapIsOnTheSurface(unittest.TestCase):
    """T-1, and the first row of the 2026-11-24 plan.

    Measured live 2026-11-24: **392 approvals, of which 390 are G2/G3** against a highest active
    employee authority of **G1**, plus **3 departments** whose declared role slots nobody fills.
    `holon doctor` had been reporting all of it as `approvals.unreachable` and `slots.vacant`
    errors for days, and the phone showed none of it: the eight screens carry counts, never the
    one fact that explains them.

    The screen exists because a count without its cause reads as "the org is slow" when the truth
    is "the org is structurally blocked" — and only the second is actionable.
    """

    QUEUE = [
        {"id": "stg_a", "grade": 3, "work_title": "Approve the platform plan", "approver": "chair"},
        {"id": "stg_b", "grade": 3, "work_title": "Approve the design change", "approver": "chair"},
        {"id": "stg_c", "grade": 2, "work_title": "Approve the migration", "approver": "chair"},
        {"id": "stg_d", "grade": 1, "work_title": "Confirm Nila", "approver": "chair"},
    ]
    STAFFING = [
        {"dept": "executive", "name": "Executive Office", "complete": False,
         "slots": [{"slot": "charter", "roles": ["steward"], "min": 1, "ok": False,
                    "filled_by": []}]},
        {"dept": "ops", "name": "Operations", "complete": True,
         "slots": [{"slot": "lead", "roles": ["head"], "min": 1, "ok": True,
                    "filled_by": ["Rook (emp_1)"]}]},
    ]

    def _screen(self, queue=None, staffing=None, **kw):
        return R.screen("authority", rows=queue if queue is not None else self.QUEUE,
                        payload={"staffing": staffing if staffing is not None else self.STAFFING},
                        ceiling="G1", **kw)

    def test_the_screen_names_the_number_and_the_ceiling(self):
        """The headline is the count only the Chair can sign, beside the ceiling that causes it.

        The fixture is four rows at G3, G3, G2 and G1, so THREE sit above the G1 ceiling -- and the
        number is derived from the rows, never typed: the live figure moves while the reviewer
        reads (392 -> 390 -> 384 across three measurements on 2026-11-23/24).
        """
        text, _kb = self._screen()
        above = len([r for r in self.QUEUE if int(r["grade"]) > 1])
        self.assertIn(str(above), text, "the Chair-only count must be stated")
        self.assertIn("G1", text, "and the authority ceiling beside it")
        self.assertIn("4", text, "the queue's own total is not hidden")

    def test_the_grade_split_is_visible(self):
        """A count alone cannot be acted on; the split says WHERE the blockage is."""
        text, _kb = self._screen()
        self.assertIn("G3", text)
        self.assertIn("G2", text)

    def test_every_rate_carries_its_n(self):
        """L3 from the rulings round: `first_pass_rate = 1.0 (n=3)` beside `rework_rate = 0.964`
        is the most misleading pair on the surface. A rate without its denominator is a claim."""
        text, _kb = self._screen()
        self.assertNotRegex(text, r"\d+\.\d+%?(?!\s*\(n=)", "a rate with no (n=…) is a claim")

    def test_a_vacant_slot_is_named_with_its_department(self):
        text, _kb = self._screen()
        self.assertIn("Executive Office", text, "the department that cannot do its work")
        self.assertIn("charter", text, "and the slot nobody fills")

    def test_a_complete_department_is_not_listed_as_vacant(self):
        text, _kb = self._screen()
        self.assertNotIn("Operations", text,
                         "a complete department listed as vacant is a false alarm")

    def test_the_intervention_verbs_are_offered(self):
        """T-1's whole point: the screen must offer the verbs that change the number."""
        _text, kb = self._screen()
        data = [b["callback_data"] for row in kb for b in row]
        self.assertTrue([d for d in data if d.startswith("act:hr:")],
                        f"no hr verb is reachable from the screen that reports the gap: {data}")

    def test_an_empty_queue_reads_as_absence_not_as_zero(self):
        """A fresh instance has no gap. "390 can only reach you" over an empty queue is a lie,
        and "0" reads as a measurement when it is a state."""
        text, _kb = self._screen(queue=[], staffing=[])
        self.assertNotIn("390", text)
        self.assertTrue(text.strip(), "an empty queue still renders something")


class AnUnknownScreenNameRefuses(unittest.TestCase):
    """R5. `render.screen` substituted home for ANY unregistered name.

    The docstring called it a deliberate default ("never raise, never render nothing"), and the
    adapter's own dispatcher has the opposite policy at its tail: *"An UNKNOWN screen name is
    reported, not silently served as status. A screen that does not exist is a bug in the renderer
    or a typo in a callback, and both are real findings -- rendering status here is how eight of
    nine buttons went unnoticed."*

    Two policies for one question, and the quiet one was the one a caller reached by accident. A
    name that resolves to a plausible screen instead of an error is the silent-empty shape: the
    reader sees a working surface and the defect is invisible.
    """

    def test_a_screen_that_does_not_exist_is_refused(self):
        body, _keys = R.screen("no-such-screen")
        self.assertIn("no-such-screen", body, "the refusal must name what was asked for")
        self.assertNotIn("Teams ·", body, "an unknown name rendered the org summary")

    def test_an_empty_name_is_refused_not_defaulted(self):
        """`screen("")` used to render home. An empty name is a bug upstream, not a request for
        the summary."""
        body, _keys = R.screen("")
        self.assertNotIn("Teams ·", body)

    def test_every_registered_name_still_renders(self):
        """The refusal must not take the real screens with it."""
        for name in R._SCREENS:
            body, _keys = R.screen(name, rows=[], payload={})
            self.assertTrue(body.strip(), f"{name} rendered nothing")

    def test_the_refusal_is_not_a_kernels_json_dump(self):
        body, _keys = R.screen("bogus")
        self.assertNotIn("{", body)


class TheAliasResolverEitherResolvesOrSaysSo(unittest.TestCase):
    """`_screen_home_name` is named as an alias resolver and resolves no aliases.

    Every input returns itself: `"status"` -> `"status"`, `"board"` -> `"board"`. Only case and
    whitespace are normalised. A reader who trusts the name believes `status` maps to `home`; it
    does not -- it falls through to the "unknown" path. A function named `_…_name` that maps
    nothing is the defect, whichever way it is fixed.
    """

    def test_the_names_that_must_alias_do_alias(self):
        """`status` and `digest` are what the slash commands ask for, and neither is a _SCREENS
        key. If they are to keep working they must resolve; if not, the caller must change."""
        self.assertEqual(R._screen_home_name(" Status "), "home",
                         "the status screen name does not resolve to the screen that renders it")

    def test_a_name_with_no_alias_is_returned_unchanged(self):
        self.assertEqual(R._screen_home_name("board"), "board")
        self.assertEqual(R._screen_home_name("AUTHORITY"), "authority")


class TheNavReachesTheScreensThatExist(unittest.TestCase):
    """R5. 13 screens, 6 nav buttons.

    `/authority` -- the highest-value screen on the surface, the one that answers "why does the
    queue not move" -- was reachable only by typing the command. `window`, `messages` and `agents`
    were the same. The nav is the phone's table of contents and it listed half the book.

    The counter-argument, at full strength: a nav row is a promise about what the phone is *for*,
    and nine buttons across three rows is a menu. That is why this adds ONE row of three and stops
    there rather than adding all four: the screen that changes a number the Chair can act on, the
    one that shows what happened, and the conversational front door. Messages stay slash-only
    because `Inbox` already leads to it.
    """

    def test_the_nav_names_the_authority_screen(self):
        data = [b["callback_data"] for row in R._nav_rows() for b in row]
        self.assertIn("nav:authority", data,
                      "the screen that says why the queue cannot move is not reachable by button")

    def test_the_nav_names_the_window_screen(self):
        data = [b["callback_data"] for row in R._nav_rows() for b in row]
        self.assertIn("nav:window", data, "what happened is not reachable by button")

    def test_no_row_is_too_wide_for_a_phone(self):
        """Telegram wraps buttons, but a row wider than the 96-character phone the operator uses
        scrolls its own label out of view."""
        for row in R._nav_rows():
            width = sum(len(b["text"]) + 4 for b in row)
            self.assertLessEqual(width, 60, f"a nav row renders {width} characters wide: {row}")

    def test_every_nav_target_is_a_real_screen(self):
        """A button that names a screen the renderer does not have is the silent-fallback bug one
        layer out: it would render the refusal instead of the screen."""
        for row in R._nav_rows():
            for b in row:
                name = b["callback_data"].split(":", 1)[1]
                body, _keys = R.screen(name, rows=[], payload={})
                self.assertNotIn("I don't know a screen", body,
                                 f"{name} is not a screen the renderer has")



if __name__ == "__main__":
    unittest.main()
