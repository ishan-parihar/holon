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
        text = "\n".join(f"• {R.subject('approve? Operation: a-very-long-subject-' + str(i) * 40
                                         + ' (holon plan show tsk_01M5Q00A7BX9C2D3E4F5G6H7J8K9L0)')}"
                         for i in range(1, n + 1))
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
            return _rows_of(decisions=n)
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
        self.assertEqual(2, len(keyboard), "home offers exactly the two-row nav")
        self.assertTrue(flat)

    def test_an_unknown_screen_renders_home(self):
        rows = _rows_of(decisions=1)
        text, keyboard = R.screen("no-such-screen", rows, teams=1)
        self.assertIn("Teams", text)
        self.assertEqual(_nav_rows(), keyboard)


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


if __name__ == "__main__":
    unittest.main()
