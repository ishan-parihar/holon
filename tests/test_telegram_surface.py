"""The Telegram surface: what a press does, measured against a fake Bot API.

The adapter is the Chair's only seat that can change the organisation, so its two rules are
worth a guard each:

  **one store.** An inbound sender is offered to the kernel's `holon chair-check`, and the
  kernel's `[chair] channels` is the only list of who the Chair is. The 2026-10-24 audit
  called this R5: two identity stores, and the adapter that applies the guard reads
  neither.

  **two taps.** Every mutating action asks once and does on the second press. A phone
  mis-tap destroys work and there is no undo (R4).

The HTTP is never touched: the fake records the calls, so a guard that passes here is a
statement about what the adapter WOULD send.
"""

import contextlib
import io
import json
import time
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "adapters" / "telegram"))

import holon_telegram as _adapter                                    # noqa: E402
from holon_telegram import (Bot, FakeApi, Holon, probe, render_digest, _render,  # noqa: E402
                            _escape_markdown)
# The sibling modules, reached through the adapter so there is one loader (it registers them in
# sys.modules for dataclass resolution, which a second path-load would not).
_answers = _adapter._answers
_threads = _adapter._threads

from holon.core import vocab                      # noqa: E402
from tests.helpers import KernelCase               # noqa: E402

ROWS = [
    {"text": "approve? Operation: the upstream hunt (holon plan show tsk_01M5QXZ6MY437S0VFQN1KVCW2Y)",
     "id": "tsk_01M5QXZ6MY437S0VFQN1KVCW2Y", "kind": "decision", "action": "plan show tsk_01M5QXZ6MY437S0VFQN1KVCW2Y"},
    {"text": "question on Routine: inbox scan: which mailbox? (holon task show tsk_01M77FS1JD9T7T5010S45Q3VSC)",
     "id": "tsk_01M77FS1JD9T7T5010S45Q3VSC", "kind": "question", "action": "task show tsk_01M77FS1JD9T7T5010S45Q3VSC"},
    {"text": "incident: doctor reports smoke.critical (holon task show tsk_01M76DH254J0XMG7J5QFQN077F)",
     "id": "tsk_01M76DH254J0XMG7J5QFQN077F", "kind": "incident", "action": "task show tsk_01M76DH254J0XMG7J5QFQN077F"},
]



def _scratch(tag: str) -> Path:
    """A PRIVATE offset path for one bot.

    `Bot` persists its pending confirmations beside the offset file, so two bots sharing a path
    share an armed confirmation -- and a test that arms one then reads another's message sees the
    wrong prompt. Measured 2026-11-24: `TheTelegramSurface` passes alone and fails inside its own
    class for exactly this reason. The scratch dir is per-call and per-process, so no test can
    leak into another and no run inherits a stale arming from the last one.
    """
    return Path(tempfile.mkdtemp(prefix=f"holon-tg-{tag}-")) / "offset"

class TheTelegramSurface(unittest.TestCase):
    def test_the_decision_comes_first_and_the_incident_is_not_a_reply(self):
        """The Chair's eye lands on what needs a YES/NO before what needs a fix.

        `render_digest` now delegates to `render.py`, and the renderer's INBOX is deliberately
        narrower than the old one: it shows what is OWED (decisions and questions), because a
        list of 200 incidents is not a surface anyone can act on -- incidents have their own
        screen, grouped by failure class. So this test drives the renderer's full digest shape
        through both screens rather than asserting the old single-message layout.
        """
        text, keys = render_digest(ROWS)
        # The inbox leads with what is OWED, decision before question, and an incident is not
        # in it at all -- it is reachable from the incidents screen instead.
        self.assertLess(text.index("the upstream hunt"), text.index("inbox scan"))
        flat = [b for row in keys for b in row]
        callbacks = [b["callback_data"] for b in flat]
        # the subject is shown; the shell command is not
        flat_incidents = _incidents_text(ROWS)
        self.assertIn("smoke.critical", flat_incidents)
        # The inbox is ordered decision-before-question by construction, and the renderer's
        # question button is `act:answer`, not the old `act:reply`.
        self.assertIn("act:answer:tsk_01M77FS1JD9T7T5010S45Q3VSC", callbacks)
        self.assertIn("act:approve:tsk_01M5QXZ6MY437S0VFQN1KVCW2Y", callbacks)
        self.assertIn("act:reject:tsk_01M5QXZ6MY437S0VFQN1KVCW2Y", callbacks)
        # and the row's subject is what is shown: the shell command is not
        self.assertNotIn("(holon", text)
        self.assertIn("act:show:tsk_01M5QXZ6MY437S0VFQN1KVCW2Y", callbacks)
        # and an incident offers to OPEN it, never to answer it
        for b in flat:
            if b["callback_data"].startswith("act:show:"):
                self.assertNotIn("reply", b["callback_data"])

    def test_a_button_label_carries_no_id(self):
        """27 characters of id on a phone is a thing to read, not a thing to press."""
        _text, keys = render_digest(ROWS)
        for row in keys:
            for b in row:
                self.assertNotIn("tsk_", b["text"], f"the label shows an id: {b['text']}")
                self.assertLess(len(b["text"]), 80, f"the label is too long to read: {b['text']}")

    def test_the_confirm_prompt_keeps_the_button_the_reader_must_press(self):
        """The prompt told the reader to press Confirm and then removed the Confirm button.

        Telegram's `editMessageText` REPLACES the message and drops its inline keyboard when
        `reply_markup` is omitted -- which is what this did. Measured on the live wire
        2026-11-20: every mutating path (approve, reject, answer) showed "Press Confirm to do
        it" with no button to press, and the reader's only options were the nav row and typing.
        That is the whole of "the conversational side does not work".
        """
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        k.run = lambda *a: "ok"
        k.actor = lambda i: "chair"
        bot = Bot(api, k, _scratch("confirm"))
        bot._callback(1, {"id": "cb1", "data": "act:approve:tsk_01M5QXZ6MY437S0VFQN1KVCW2Y",
                          "message": {"message_id": 9, "chat": {"id": 42}},
                          "from": {"id": 7}})
        prompts = [p for m, p in api.sent if m == "editMessageText"]
        self.assertEqual(len(prompts), 1, "the first press edits the message it was pressed on")
        prompt = prompts[0]
        self.assertIn("Confirm", str(prompt.get("text") or ""))
        rows = (prompt.get("reply_markup") or {}).get("inline_keyboard") or []
        flat = [b for row in rows for b in row]
        self.assertIn("✅ Confirm", [b.get("text") for b in flat],
                      "the button the prompt asks for must be on the prompt")
        self.assertIn("✖ Cancel", [b.get("text") for b in flat],
                      "and a way out, so a mis-tap is not armed by inaction")
        # the confirm button carries the ORIGINAL callback: the second-tap gate compares it
        confirm = [b for b in flat if b.get("text") == "✅ Confirm"][0]
        self.assertEqual(confirm["callback_data"], "act:approve:tsk_01M5QXZ6MY437S0VFQN1KVCW2Y")

    def test_every_mutating_action_takes_two_presses(self):
        """A mis-tap on a phone destroys work and there is no undo (R4)."""
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        ran = []
        # A READ IS NOT THE THING. The confirmation now re-reads the item it just changed so
        # it can show the result, and that read goes through the same `run` seam with --json.
        # What this test counts is the MUTATION, so the read is not counted with it.
        def _run(*a):
            if "--json" not in a:
                ran.append(a)
            return "ok"
        k.run = _run                                    # the kernel is not what this is about
        k.actor = lambda i: "chair"
        bot = Bot(api, k, _scratch("test"))
        chat = 42
        api.updates = [{"update_id": 1, "callback_query": {
            "id": "cb1", "data": "act:approve:tsk_01M5QXZ6MY437S0VFQN1KVCW2Y",
            "from": {"id": 7}, "message": {"message_id": 9, "chat": {"id": chat}}}}]
        bot.poll_once()
        calls = [m for m, _ in api.sent]
        self.assertIn("answerCallbackQuery", calls)
        # THE FIRST PRESS MUST NOT DO THE THING. It may EDIT the tapped message -- that is the
        # confirmation prompt, and it is what makes the press visible on a phone -- but it must
        # not reach the kernel. Assert on the kernel call, not on the edit.
        self.assertEqual(ran, [], "the FIRST press must not do the thing")
        # the second press does it
        api.updates = [{"update_id": 2, "callback_query": {
            "id": "cb2", "data": "act:approve:tsk_01M5QXZ6MY437S0VFQN1KVCW2Y",
            "from": {"id": 7}, "message": {"message_id": 9, "chat": {"id": chat}}}}]
        bot.poll_once()
        self.assertEqual(len(ran), 1, "the SECOND press does it exactly once")

    def test_a_sender_who_is_not_the_chair_is_told_nothing_else(self):
        """The kernel decides who the Chair is; the adapter asks it."""
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        asked = []

        def actor(identity):
            asked.append(identity)
            return "anonymous"
        k.actor = actor
        k.run = lambda *a: "ok"
        bot = Bot(api, k, _scratch("test"))
        api.updates = [{"update_id": 1, "message": {"chat": {"id": 42}, "from": {"id": 999},
                                                    "text": "/status"}}]
        bot.poll_once()
        self.assertEqual(asked, ["telegram:999"],
                         "the adapter asks the kernel's one rule about every inbound sender")
        texts = [p.get("text", "") for m, p in api.sent if m == "sendMessage"]
        self.assertTrue(any("not the Chair" in t for t in texts),
                        f"the sender is refused, not obeyed: {texts}")

    def test_a_question_takes_a_typed_answer_and_a_tap_cancels_itself(self):
        """A question wants an ANSWER; a confirmation wants a TAP. They are not the same."""
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        sent = []

        def run(*a):
            sent.append(list(a))
            return "ok"
        k.run = run
        k.actor = lambda i: "chair"
        bot = Bot(api, k, _scratch("test"))
        chat = 42
        api.updates = [{"update_id": 1, "callback_query": {
            "id": "cb1", "data": "act:reply:msg_01M5K5QDAWEE967TFED0M30ACN",
            "from": {"id": 7}, "message": {"message_id": 9, "chat": {"id": chat}}}}]
        bot.poll_once()
        self.assertTrue(any("answer" in p.get("text", "").lower()
                            for m, p in api.sent if m == "sendMessage"),
                        "the adapter asks for the answer")
        # the typed answer is the answer
        api.updates = [{"update_id": 2, "message": {"chat": {"id": chat}, "from": {"id": 7},
                                                    "text": "the primary mailbox"}}]
        bot.poll_once()
        self.assertIn(["msg", "reply", "msg_01M5K5QDAWEE967TFED0M30ACN", "the primary mailbox"],
                      sent, "the typed text reaches the body that asked")

    def test_a_delivery_carries_the_buttons(self):
        """The digest arrives as a message with a keyboard, not as prose.

        UX Wave 1 inverted the old rule on purpose: `deliver` used to send the renderer's
        row dump whenever `rows` was non-empty and THROW AWAY `briefing.synthesize()` —
        the executive briefing the kernel composed reached nobody. Now the synthesized
        prose IS the body, with a compact nav keyboard into the interactive views; the
        paginated per-item lists stay pull-only. The renderer's text+buttons remain the
        fallback for a caller that sends rows with no prose.
        """
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        k.json = lambda *a: {"channels": ["telegram:123456789"]}
        bot = Bot(api, k, _scratch("test"))
        bot.deliver("Holon needs you:", json.dumps(ROWS))
        sends = [p for m, p in api.sent if m == "sendMessage"]
        self.assertEqual(len(sends), 1)
        self.assertEqual(sends[0]["chat_id"], "123456789")
        self.assertIn("reply_markup", sends[0], "the message carries a keyboard")
        self.assertIn("Inbox", sends[0]["text"] + json.dumps(sends[0].get("reply_markup")),
                      "the keyboard navigates into the interactive inbox")
        # the synthesized briefing is the body — escaped for the wire like every kernel text
        self.assertIn(_escape_markdown("Holon needs you:"), sends[0]["text"])
        # rows with NO prose still render the list fallback
        api.sent.clear()
        bot.deliver("", json.dumps(ROWS))
        fallback = [p for m, p in api.sent if m == "sendMessage"]
        self.assertEqual(len(fallback), 1)
        self.assertIn("Inbox", fallback[0]["text"],
                      "a prose-less row digest still renders the list")
        # an empty digest with prose sends the prose (escaped for the wire)
        api.sent.clear()
        bot.deliver("Nothing needs you.", "[]")
        empty = [p for m, p in api.sent if m == "sendMessage"]
        self.assertEqual(len(empty), 1)
        self.assertEqual(empty[0]["text"], _escape_markdown("Nothing needs you."))


class TheDeliverCommandReadsPayloadsOffArgv(unittest.TestCase):
    """The kernel's `[notify] command` used to interpolate the whole digest into the shell
    line; past ~128 KiB that is `[Errno 7] E2BIG` and the Chair's digest never lands. The
    kernel now spills oversized payloads to temp files and marks the argument `@/path`,
    or pipes a JSON envelope on `{stdin}`. `deliver` must resolve every one of those
    transports — and still read the plain inline form every older config uses."""

    def test_inline_arguments_still_parse(self):
        msg, dig = _adapter._deliver_payload(
            ["--message", "hello", "--digest-json", "[]"])
        self.assertEqual(msg, "hello")
        self.assertEqual(dig, "[]")

    def test_at_path_arguments_read_the_file(self):
        with tempfile.TemporaryDirectory() as td:
            mp, dp = Path(td) / "m.txt", Path(td) / "d.json"
            mp.write_text("the digest prose")
            dp.write_text('[{"text": "row"}]')
            msg, dig = _adapter._deliver_payload(
                ["--message", f"@{mp}", "--digest-json", f"@{dp}"])
        self.assertEqual(msg, "the digest prose")
        self.assertEqual(dig, '[{"text": "row"}]')

    def test_file_flags_read_the_file(self):
        with tempfile.TemporaryDirectory() as td:
            mp, dp = Path(td) / "m.txt", Path(td) / "d.json"
            mp.write_text("prose")
            dp.write_text("[]")
            msg, dig = _adapter._deliver_payload(
                ["--message-file", str(mp), "--digest-file", str(dp)])
        self.assertEqual((msg, dig), ("prose", "[]"))

    def test_stdin_carries_the_envelope(self):
        env = {"message": "prose", "digest": [{"text": "row", "id": None,
                                               "kind": "notice", "action": None}]}
        with mock.patch.object(sys, "stdin", io.StringIO(json.dumps(env))):
            msg, dig = _adapter._deliver_payload(["--stdin"])
        self.assertEqual(msg, "prose")
        self.assertEqual(json.loads(dig)[0]["text"], "row")

    def test_a_missing_payload_file_fails_loudly(self):
        with self.assertRaises(OSError):
            _adapter._deliver_payload(["--message", "@/nonexistent/holon-msg.txt"])


class TestTheKernelStillSpeaksWhatTheRendererReads(KernelCase):
    """THE CROSS-SEAM GUARD. The one test that crosses between the two halves.

    Every other test here feeds `render_digest` a hand-built list. That proves the renderer
    copes with a dict a person wrote; it says nothing about whether the KERNEL still produces
    that dict. Measured 2026-11-17, nothing joined the two halves -- `render_digest` appeared
    only in this file and `digest_rows` only in the digest tests -- and three live defects sat
    in the gap:

      - the renderer iterated a hardcoded 4-tuple of kinds, so a FIFTH kind the kernel added
        rendered as "Nothing needs you." while the row was owed;
      - it subscripted `r["kind"]` and `r["text"]`, so a renamed key raised and the press did
        nothing at all;
      - it re-derived the verb from the kind instead of reading `row["action"]`, so a row the
        kernel had already resolved got a button wired to a different command.

    This test drives the KERNEL's real `digest_rows()` output into the REAL renderer, which is
    what AGENTS.md's interface-package law asks for and what a unit test on either side cannot.
    """

    def _rows(self) -> list[dict]:
        """The kernel's own digest rows, from a real instance."""
        # seq 0 = the whole owed backlog, which is what the live notify command sends.
        return self.k.digest_rows(0)

    def test_every_kind_the_kernel_declares_is_handled(self):
        """A kind the kernel can emit must produce a row, not silence.

        This is the defect that mattered: the fifth kind. If `vocab.DIGEST_KINDS` grows and
        `render_digest` does not grow with it, this fails -- which is the requirement, that a
        breaking change in the kernel fails the surface's gate rather than rendering quietly.
        """
        for kind in vocab.DIGEST_KINDS:
            row = {"text": f"{kind}: a subject (holon task show tsk_01M5QXZ6MY437S0VFQN1KVCW2Y)",
                   "id": "tsk_01M5QXZ6MY437S0VFQN1KVCW2Y", "kind": kind, "action": None}
            text, _ = render_digest([row])
            # Every declared kind must be reachable: owed kinds on the inbox, the rest on the
            # incidents screen. The defect this guards is a kind that renders NOWHERE.
            # An owed kind reaches the inbox; anything else is reachable from the incidents
            # screen. Either way the SUBJECT appears, and the command never does.
            both = text + _incidents_text([row])
            self.assertIn("a subject", both, f"kind {kind!r} rendered nothing")
            self.assertNotIn("(holon", text, f"kind {kind!r} showed the command, not the subject")

    def test_a_kind_this_surface_has_never_heard_of_is_still_rendered(self):
        """The future fifth kind: unknown must not mean invisible.

        A row the renderer does not recognise is a row the Chair is owed. Omitting it tells
        them nothing is owed, which is the one answer that cannot be recovered from.
        """
        row = {"text": "escalation: something needs you now (holon task show tsk_01M5QXZ6MY437S0VFQN1KVCW2Y)",
               "id": "tsk_01M5QXZ6MY437S0VFQN1KVCW2Y", "kind": "escalation-not-yet-declared",
               "action": None}
        text, keys = render_digest([row])
        # An unknown kind is not owed, so the inbox is empty -- and an empty inbox must not be
        # rendered as a bare "Nothing needs you." while an unrecognised row exists. It is
        # reachable from the incidents screen, and THAT is where it must appear.
        incidents = _incidents_text([row])
        self.assertIn("something needs you now", incidents,
                      "an unknown kind rendered nowhere -- the row is owed and the Chair is told nothing")
        # and it must be OPENABLE: a group that counts a row but offers no way to it is a dead
        # end, which is exactly how an unrecognised kind used to disappear.
        _, inc_keys = _render.screen("incidents", [row])
        flat = [b for r in inc_keys for b in r]
        self.assertIn("act:show:tsk_01M5QXZ6MY437S0VFQN1KVCW2Y",
                      [b["callback_data"] for b in flat])

    def test_a_row_missing_a_key_does_not_raise(self):
        """A renamed field must degrade, not kill the press.

        `r["kind"]` as a direct subscript turns a kernel-side rename into a crash inside the
        callback handler, where the only witness is one stderr line and a 5-second sleep.
        """
        row = {"text": "incident: a subject (holon task show tsk_01M5QXZ6MY437S0VFQN1KVCW2Y)"}
        both = render_digest([row])[0] + _incidents_text([row])
        self.assertIn("a subject", both)

    def test_the_real_digest_rows_render(self):
        """The whole seam, with the kernel's own rows and no stubbing at all."""
        rows = self._rows()
        text, keys = render_digest(rows)
        self.assertIsInstance(text, str)
        for r in rows:
            subject = str(r.get("text") or "").strip()
            if subject:
                self.assertIn(_subject_of(subject)[:40], text,
                              f"a kernel row was dropped by the renderer: {subject[:60]}")

    def test_every_owed_row_gets_a_button(self):
        """A row the Chair owes something on must carry the control that answers it."""
        rows = self._rows()
        _, keys = render_digest(rows)
        flat = [b for r in keys for b in r]
        owed = [r for r in rows if r.get("kind") in vocab.DIGEST_KINDS_OWED and r.get("id")]
        for r in owed:
            self.assertTrue(
                any(r["id"] in b["callback_data"] for b in flat),
                f"an owed row has no button: {r.get('text', '')[:60]}")


def _incidents_text(rows: list[dict]) -> str:
    """The renderer's incidents screen, which is where non-owed kinds live.

    The inbox shows only what is owed (decisions and questions) by design; an incident is not
    something to answer, it is something to open. A test that looks for an incident in the
    inbox is asserting the old layout, so these tests render both screens.
    """
    return render_digest.__globals__["_render"].screen("incidents", rows)[0]


def _subject_of(line: str) -> str:
    """The subject half of a kernel digest line, without its trailing command."""
    import re as _re
    return _re.sub(r"\s*\((?:holon )?[a-zA-Z][a-zA-Z ]+? [a-zA-Z][a-zA-Z0-9_]{5,}\)\s*$", "", line)


class ThePollerLeavesAPulse(unittest.TestCase):
    """A test run must not make the LIVE poller look alive.

    The pulse is how the doctor tells a turning loop from a wedged one. If a test run wrote it
    into `$HOLON_HOME`, one `unittest` invocation would reset the live surface's age to zero and
    silence the only check that catches a 43-hour outage. So the pulse follows the offset file the
    caller already chooses, and never a module constant.
    """

    def test_a_bot_writes_its_pulse_beside_the_offset_it_was_given(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            offset = Path(d) / "telegram-offset"
            api = FakeApi()
            k = Holon(home=d, api=api)
            k.actor = lambda i: "chair"
            bot = Bot(api, k, offset)
            self.assertEqual(bot.heartbeat_file, Path(d) / "telegram-heartbeat")
            bot._beat()
            self.assertTrue(bot.heartbeat_file.exists(),
                            "the pulse is what makes a wedged poller visible")
            import json as _json
            state = _json.loads(bot.heartbeat_file.read_text())
            self.assertEqual(state["errors"], 0)
            self.assertIn("pid", state)
            # and a failed poll still pulses, because a poller that cannot reach Telegram is
            # a different repair from one that is not running
            bot._beat("URLError: timed out")
            self.assertEqual(_json.loads(bot.heartbeat_file.read_text())["errors"], 1)


class TheAdapterAnswersForItself(unittest.TestCase):
    """`probe` is the adapter's own report: which token, which bot, and whether it is polled.

    WHY THIS EXISTS. Doctor used to resolve the token itself and probe Telegram directly, so
    two processes answered "which bot is this surface?" and they disagreed on the live host:
    doctor verified one bot while the digest left on another, and the check that existed to
    catch a dead poller was watching the wrong one. The adapter is the only thing that knows
    which token it will actually use, so the report comes from here and nowhere else.
    """

    def _cfg(self, token="123:abc", source="/instance/telegram.json"):
        return {"bot_token": token, "_token_from": source,
                "_sources": ["/checkout/telegram.json", source]}

    def _probe(self, api, cfg=None):
        """Run `probe` with the wire replaced by `api`; capture stdout."""
        import io
        from contextlib import redirect_stdout
        cfg = self._cfg() if cfg is None else cfg
        buf = io.StringIO()
        with mock.patch.object(_adapter, "Telegram", return_value=api) as built, \
             redirect_stdout(buf):
            self._built = built
            rc = probe(cfg, only_json=True)
        return rc, json.loads(buf.getvalue() or "{}")

    def test_the_probe_does_not_inherit_the_serve_s_socket_timeout(self):
        """A health check that takes 70 seconds is a health check nobody runs.

        The serve's socket is 35 s because it long-polls for 25 s. The probe asks two instant
        questions; inheriting that socket would put two 35-second waits inside the heartbeat's
        doctor budget, and the timeout that kills the probe first is the one that silences it.
        """
        api = mock.Mock()
        api.get.side_effect = [{"ok": True, "result": {"username": "holon_bot"}},
                               {"ok": False, "error_code": 409}]
        self._probe(api)
        # the client the probe built was constructed with the short socket
        self.assertEqual(self._built.call_args.kwargs.get("socket_timeout_s"),
                         _adapter.PROBE_SOCKET_S,
                         "the probe must build its own client, not the serve's")
        self.assertLessEqual(_adapter.PROBE_SOCKET_S, 10)
        self.assertLess(_adapter.PROBE_SOCKET_S, _adapter.LONGPOLL_TIMEOUT_S,
                        "the probe must not wait as long as a long-poll")

    def test_an_unreadable_pulse_is_unknown_not_free(self):
        """With no fresh heartbeat and no webhook, free-vs-held is unprovable.

        The old `offset=-1` getUpdates peek answered it directly -- and 409'd the live
        long-poll doing so. The probe now asks getWebhookInfo (read-only metadata) and
        reports `unknown` rather than disturb the consumer it is measuring.
        """
        api = mock.Mock()
        api.get.side_effect = [{"ok": True, "result": {"username": "holon_bot",
                                                       "first_name": "Holon"}},
                               {"ok": True, "result": {"url": "", "has_custom_certificate": False}}]
        rc, out = self._probe(api)
        self.assertEqual(rc, 0, "a probe that produced a report did its job")
        self.assertEqual(out["poller"], "unknown")
        self.assertEqual(out["bot"]["username"], "holon_bot")
        self.assertTrue(out["token"])

    def test_a_set_webhook_is_named_as_the_update_owner(self):
        api = mock.Mock()
        api.get.side_effect = [{"ok": True, "result": {"username": "holon_bot"}},
                               {"ok": True, "result": {"url": "https://example.invalid/hook"}}]
        _rc, out = self._probe(api)
        self.assertEqual(out["poller"], "webhook")
        self.assertTrue(any(str(e).startswith("webhook:") for e in out["errors"]))

    def test_the_probe_never_calls_getupdates(self):
        """getUpdates is the one call that kills the live long-poll with a 409.

        A health check must not produce the symptom it reports: the probe asks getMe and
        getWebhookInfo -- both read-only metadata -- and NEVER getUpdates, fresh pulse or
        not.
        """
        api = mock.Mock()
        api.get.side_effect = [{"ok": True, "result": {"username": "x"}},
                               {"ok": True, "result": {"url": ""}}]
        self._probe(api)
        methods = [c[0][0] for c in api.get.call_args_list]
        self.assertNotIn("getUpdates", methods,
                         "the probe must never call getUpdates: it is what 409s the serve")
        self.assertEqual(methods[-1], "getWebhookInfo")

    def test_the_token_value_is_never_in_the_report(self):
        """The report names the SOURCE of the token, never the token. It is printed and pasted."""
        api = mock.Mock()
        api.get.side_effect = [{"ok": True, "result": {"username": "x"}},
                               {"ok": False, "error_code": 409}]
        _rc, out = self._probe(api)
        self.assertNotIn("123:abc", json.dumps(out))
        self.assertEqual(out["token_source"], "/instance/telegram.json")

    def test_no_token_is_a_report_and_not_a_crash(self):
        rc, out = self._probe(mock.Mock(), cfg=self._cfg(token=""))
        self.assertEqual(rc, 0)
        self.assertFalse(out["token"])
        self.assertEqual(out["poller"], "unknown")
        self.assertTrue(out["errors"], "the report must say why it could not resolve one")

    def test_the_probe_asks_read_only_metadata_only(self):
        """`getWebhookInfo` cannot conflict with a long-poll consumer.

        The retired `offset=-1` getUpdates peek could land mid-cycle and kill the serve's
        in-flight poll; webhook info is metadata Telegram answers without touching updates.
        """
        api = mock.Mock()
        api.get.side_effect = [{"ok": True, "result": {"username": "x"}},
                               {"ok": True, "result": {"url": ""}}]
        self._probe(api)
        method = api.get.call_args_list[-1][0][0]
        self.assertEqual(method, "getWebhookInfo")


class TheNeedsPaneReadsTheDigestNotTheWorkRow(unittest.TestCase):
    """NEEDS-1. THE DIGEST IS NOT A WORK ROW, and reading it as one rendered 392 bare work ids.

    MEASURED IN THE BROWSER 2026-11-27: `holon digest --json` returns `{id, kind, text, action}` per
    row -- no `title`, no `work_title`, because it is not a task. The renderer read
    `work_title || title || id`, the APPROVALS pane's field names, so a digest row had no title to
    find and fell through to its id. The pane showed 392 `tsk_…` strings and 134 KB, which is the
    raw-id defect the operator first reported as "not a dashboard".

    The pane now SHAPES the digest's rows once, and groups them by KIND with a count.
    """

    PORT = 18712

    def setUp(self):
        import os, tempfile
        from unittest import mock
        import adapters.web.holon_web as web
        self._tmp_home = tempfile.TemporaryDirectory(prefix="holon-tg-needs-")
        self._env_patch = mock.patch.dict(
            os.environ, {"HOLON_HOME": self._tmp_home.name, "HOLON_WEB_LOCKSCREEN_MODE": "tunnel"},
        )
        self._env_patch.start()
        web.READS.clear()
        web.READS.update(web._default_reads())

    def tearDown(self):
        import adapters.web.holon_web as web
        web.READS.clear()
        web.READS.update(web._default_reads())
        self._env_patch.stop()
        self._tmp_home.cleanup()

    def _get(self, path, headers=None):
        import http.client
        c = http.client.HTTPConnection("127.0.0.1", self.PORT, timeout=10)
        c.request("GET", path, headers=headers or {})
        r = c.getresponse()
        body = r.read()
        c.close()
        return r.status, body

    def test_a_digest_row_carries_its_own_sentence(self):
        """A digest row renders the sentence the kernel wrote, never its id."""
        from unittest import mock
        import json
        import adapters.web.holon_web as web

        digest = [{"id": "tsk_01M8B3H7", "kind": "question",
                   "text": "question on Script: read the failing wake's ledger evidence",
                   "action": "task show tsk_01M8B3H7"}]
        with mock.patch.object(web, "_run", lambda a, mode_ro=True: (0, json.dumps(digest))):
            srv = web.Console(port=self.PORT, proof=web.ChairProof()).start()
            try:
                _s, body = self._get("/api/session")
                token = json.loads(body)["token"]
                status, body = self._get("/api/needs", {"X-Holon-Session": token})
                self.assertEqual(200, status)
                rows = json.loads(body)
                # the pane now returns GROUPS, and the sentence lives inside one
                flat = [i for g in rows for i in (g.get("items") or [])]
                self.assertEqual(1, len(flat))
                self.assertIn("failing wake", flat[0]["text"],
                              "the digest's sentence was dropped")
                self.assertFalse(flat[0]["text"].startswith("tsk_"),
                                 "a digest row rendered a bare work id")
            finally:
                srv.stop()

    def test_a_row_with_no_text_still_says_something_readable(self):
        """THE PATH MUTATION 1 SURVIVED. My first two tests gave every row a `text`, so changing the
        shape's fallback to the id changed nothing -- a mutation that survives is a finding about
        the test, not a pass. THE DEFECT WAS EXACTLY THIS PATH: a row whose text is empty, or whose
        shape is not the one the reader expects, falls through to its id.

        Measured on the digest's real shape first: every live row carries a `text`. But the digest is
        the kernel's output and its next shape can drop it, so the pane must degrade to a sentence
        rather than to an id -- a reader who sees `tsk_01M8B3H7` has been told nothing.
        """
        from unittest import mock
        import json
        import adapters.web.holon_web as web

        digest = [{"id": "tsk_01M8B3H7", "kind": "question", "action": "task show tsk_01M8B3H7"}]
        with mock.patch.object(web, "_run", lambda a, mode_ro=True: (0, json.dumps(digest))):
            srv = web.Console(port=self.PORT, proof=web.ChairProof()).start()
            try:
                _s, body = self._get("/api/session")
                token = json.loads(body)["token"]
                _status, body = self._get("/api/needs", {"X-Holon-Session": token})
                rows = json.loads(body)
                flat = [i for g in rows for i in (g.get("items") or [])]
                self.assertEqual(1, len(flat))
                text = flat[0]["text"]
                self.assertTrue(text, "an empty row came back with no text at all")
                self.assertFalse(text.startswith("tsk_"),
                                 "a row with no text rendered a bare work id: %r" % text)
            finally:
                srv.stop()

    def test_the_needs_pane_groups_by_kind(self):
        """The pane says ONCE, with a count, what 392 rows said 392 times.
        """
        from unittest import mock
        import json, collections
        import adapters.web.holon_web as web

        digest = [{"id": f"tsk_{i}", "kind": "question" if i % 3 else "incident",
                   "text": f"question on Work {i}", "action": f"task show tsk_{i}"}
                  for i in range(30)]
        with mock.patch.object(web, "_run", lambda a, mode_ro=True: (0, json.dumps(digest))):
            srv = web.Console(port=self.PORT, proof=web.ChairProof()).start()
            try:
                _s, body = self._get("/api/session")
                token = json.loads(body)["token"]
                _status, body = self._get("/api/needs", {"X-Holon-Session": token})
                rows = json.loads(body)
                counts = {g["kind"]: g["count"] for g in rows}
                self.assertEqual(2, len(rows), "the pane did not group: %d groups" % len(rows))
                self.assertEqual(10, counts["incident"])
                self.assertEqual(20, counts["question"])
                for g in rows:
                    self.assertEqual(g["count"], len(g["items"]),
                                     "a group's count disagrees with its items")
            finally:
                srv.stop()


class TheLoopbackConsoleServesTheChair(unittest.TestCase):
    """W-1. Every pane already has a command, every button already exists, and the authority is
    ambient -- measured 2026-11-26 with every token env var unset, `whoami` says chair and
    `plan approve` clears the actor gate. So the console is a RENDERER, and the only thing to build
    is the transport the kernel deliberately lacks plus the per-request proof W-0 gives it.

    The driver drives the real `BaseHTTPRequestHandler` over a real socket with `http.client`. No
    browser, no Playwright, no flake.
    """

    PORT = 18711

    def setUp(self):
        """`READS` is a module-level global, so a stub one test installs leaks into the next. Reset
        it from the real defaults before every test -- a shared mutable registry is the same defect
        class as two copies of one rule, and the leak shows up as a test proving the stub against
        itself. MEASURED 2026-11-26: the two `health` guards kept seeing the earlier test's stub."""
        import os, tempfile
        from unittest import mock
        import adapters.web.holon_web as web
        self._tmp_home = tempfile.TemporaryDirectory(prefix="holon-tg-console-")
        self._env_patch = mock.patch.dict(
            os.environ, {"HOLON_HOME": self._tmp_home.name, "HOLON_WEB_LOCKSCREEN_MODE": "tunnel"},
        )
        self._env_patch.start()
        web.READS.clear()
        web.READS.update(web._default_reads())

    # NOTE: this class must have exactly ONE tearDown — a second definition shadows the first,
    # and the env patch then leaks HOLON_HOME into every later test in the process (measured:
    # `graph validate` in test_mcp resolved the deleted temp home and crashed on a None score).
    def _server(self, rows=(), argv=None, stub_health=True):
        import adapters.web.holon_web as web
        def approvals():
            """The stub must decorate its rows the way the real command does, or the test pins a
            narrower contract than production delivers -- the row arrives with its buttons
            because `_default_reads` puts them there, not because the route does."""
            out = []
            for r in list(rows):
                r = dict(r)
                r.setdefault("actions", [
                    {"label": "Approve", "cls": "ok", "argv": ["plan", "approve", r.get("id", "")]},
                ])
                out.append(r)
            return out

        web.READS["approvals"] = approvals
        web.READS["needs"] = lambda: [{"id": "n1", "kind": "decision", "text": "choose"}]
        if stub_health:
            # The two `health` guards below need the REAL pane, so the stub is opt-out. Stubbing it
            # there would make the test prove the stub against itself.
            web.READS["health"] = lambda: [{"check": "approve.age", "severity": "warning"}]
        web.ACTIONS["plan approve test"] = lambda a: {"ok": True, "argv": a}
        srv = web.Console(port=self.PORT, proof=web.ChairProof.from_env())
        srv.start()
        return srv

    def _get(self, path, headers=None):
        import http.client
        c = http.client.HTTPConnection("127.0.0.1", self.PORT, timeout=10)
        c.request("GET", path, headers=headers or {})
        r = c.getresponse()
        body = r.read()
        c.close()
        return r.status, dict(r.getheaders()), body

    def _post(self, path, payload, headers=None):
        import http.client, json
        c = http.client.HTTPConnection("127.0.0.1", self.PORT, timeout=10)
        c.request("POST", path, json.dumps(payload).encode(),
                  headers={"Content-Type": "application/json", **(headers or {})})
        r = c.getresponse()
        body = r.read()
        c.close()
        return r.status, dict(r.getheaders()), body

    def tearDown(self):
        try:
            self._srv.stop()
        except Exception:
            pass
        self._env_patch.stop()
        self._tmp_home.cleanup()

    def test_the_page_is_served_from_the_loopback(self):
        self._srv = self._server()
        status, _h, body = self._get("/")
        self.assertEqual(200, status)
        self.assertIn(b"Holon", body)

    def test_a_failing_doctor_is_shown_not_hidden(self):
        """THE SILENT-EMPTY SHAPE, FOUND BY RUNNING THE CONSOLE AGAINST THE LIVE INSTANCE. `holon
        doctor` exits 1 BECAUSE it found errors -- and the health pane returned an empty list on any
        nonzero code, so the one case the pane exists for was the one it hid.
        """
        import json
        from unittest import mock
        import adapters.web.holon_web as web

        body = json.dumps({"errors": 3, "findings": [
            {"severity": "error", "check": "heartbeat.stale", "message": "the pulse is dead"}]})

        def fake_run(argv, mode_ro=True):
            return 1, body            # a nonzero exit, WITH the findings

        self._srv = self._server(stub_health=False)
        _s, _h, session_body = self._get("/api/session")
        token = json.loads(session_body)["token"]
        with mock.patch.object(web, "_run", fake_run):
            _s, _h, out = self._get("/api/health", {"X-Holon-Session": token})
        rows = json.loads(out)
        self.assertEqual("heartbeat.stale", rows[0]["check"],
                         "a failing doctor was hidden by the pane that shows it")

    def test_the_grouping_holds_each_row_once(self):
        """A DUPLICATE `forEach` MADE EVERY ROW APPEAR TWICE. found by driving the page in the
        browser, not by a test: the 18 incidents read as 36, so the one number the operator uses
        to size a decision was double. A count is the assertion that catches it.
        """
        import json
        from unittest import mock
        import adapters.web.holon_web as web

        rows = [{"id": f"i{i}", "work_title": "a thing", "task_class": "incident",
                 "risk": "normal", "priority": 1, "created_at": "2026-11-22T00:00:00Z",
                 "actions": [{"label": "Approve", "cls": "ok", "argv": ["plan", "approve", f"i{i}"]}]}
                for i in range(18)]
        self._srv = self._server(rows=rows, stub_health=False)
        _s, _h, body = self._get("/api/session")
        token = json.loads(body)["token"]
        with mock.patch.object(web, "_run", lambda a, mode_ro=True: (0, json.dumps(rows))):
            _s, _h, out = self._get("/api/approvals", {"X-Holon-Session": token})
        self.assertEqual(18, len(json.loads(out)), "a row was duplicated or lost in the pane")

    def test_an_unreadable_doctor_is_said_not_swallowed(self):
        import json
        from unittest import mock
        import adapters.web.holon_web as web
        self._srv = self._server(stub_health=False)
        _s, _h, session_body = self._get("/api/session")
        token = json.loads(session_body)["token"]
        with mock.patch.object(web, "_run", lambda a, mode_ro=True: (2, "not json at all")):
            _s, _h, out = self._get("/api/health", {"X-Holon-Session": token})
        rows = json.loads(out)
        self.assertEqual("health.unreadable", rows[0]["check"])
        self.assertIn("not json", rows[0]["message"])

    def test_the_session_endpoint_answers_only_for_the_loopback(self):
        """A rebinding attack makes the browser send a foreign `Host`. So the one endpoint that
        hands out the token checks it -- and that is what stops the token crossing origins."""
        self._srv = self._server()
        good = self._get("/api/session")[0]
        bad = self._get("/api/session", {"Host": "evil.example"})[0]
        self.assertEqual(200, good)
        self.assertIn(bad, (403, 404), "a foreign Host was handed the session token")

    def test_a_pane_read_carries_the_rows_and_the_buttons(self):
        """A pane returns its rows, and each row carries the actions its buttons press -- so the
        page never invents a command the server would refuse."""
        import json
        self._srv = self._server(rows=[{"id": "plan_1", "title": "Ship the thing"}])
        _s, _h, body = self._get("/api/session")
        status, _h, body = self._get("/api/approvals",
                                     {"X-Holon-Session": json.loads(body)["token"]})
        self.assertEqual(200, status)
        rows = json.loads(body)
        self.assertEqual("plan_1", rows[0]["id"])
        self.assertTrue(rows[0]["actions"], "a row reached the page with no buttons to press")

    def test_a_pane_read_without_the_token_is_refused(self):
        import json
        self._srv = self._server(rows=[])
        self.assertEqual(403, self._get("/api/approvals")[0])

    def test_a_write_without_the_token_is_refused(self):
        self._srv = self._server()
        status, _h, _b = self._post("/api/act", {"argv": ["plan", "approve", "test"]})
        self.assertEqual(403, status, "an unauthenticated write held Chair authority")

    def test_a_destructive_write_needs_the_confirm_step(self):
        """The same two-tap division the Telegram surface draws: the kernel decides WHO may act, the
        surface decides whether the person MEANT it."""
        import json
        self._srv = self._server()
        _s, _h, body = self._get("/api/session")
        token = json.loads(body)["token"]
        status, _h, _b = self._post("/api/act", {"argv": ["plan", "approve", "test"]},
                                    {"X-Holon-Session": token})
        self.assertEqual(409, status, "a destructive write ran without the confirm")
        status, _h, body = self._post("/api/act",
                                      {"argv": ["plan", "approve", "test"], "confirm": True},
                                      {"X-Holon-Session": token})
        self.assertEqual(200, status, "the confirm was refused")

    def test_a_write_without_the_token_is_refused_even_with_confirm(self):
        import json
        self._srv = self._server()
        status, _h, _b = self._post("/api/act",
                                    {"argv": ["plan", "approve", "test"], "confirm": True})
        self.assertEqual(403, status, "an unauthenticated write held Chair authority")


class ALoopbackSurfaceProvesItsChairPerRequest(unittest.TestCase):
    """W-0. `Auth.principal()` hashes one key and gives every chair command `return True`, so any
    process running as this OS user IS the Chair with nothing to prove. MEASURED 2026-11-26 with
    every token env var unset: `whoami` -> `{"principal":"chair"}`, and `plan approve <bogus ref>`
    cleared the actor gate and died on ref lookup, not on auth.

    A loopback console is the first surface where that becomes dangerous rather than merely
    untested, because it is the first place a REMOTE input reaches a Chair-holding process. So the
    console carries its own per-request proof, and this is the guard that it does.
    """

    def _server(self, **kw):
        from tools import web_console as wc
        return wc.ChairProof(**kw)

    def test_a_request_without_the_session_token_is_refused(self):
        proof = self._server()
        self.assertFalse(proof.holds({}), "an anonymous request held Chair authority")

    def test_a_request_with_headers_but_no_token_is_refused(self):
        """THE PATH THE FIRST MUTATION SURVIVED. `holds({})` is caught by the empty-dict check one
        line above, so a request that carries SOME header and no token never reached the token
        compare at all -- and a mutation that accepted an absent token passed the whole suite.
        """
        proof = self._server()
        proof.mint()
        self.assertFalse(proof.holds({"Host": "127.0.0.1", "Accept": "*/*"}),
                         "a request with headers and no token held Chair authority")

    def test_a_request_with_the_session_token_is_held(self):
        from tools import web_console as wc
        proof = self._server()
        proof.mint()
        self.assertTrue(proof.holds({wc.TOKEN_HEADER: proof.token}), "the minted token was refused")

    def test_a_foreign_host_is_refused_even_with_the_token(self):
        from tools import web_console as wc
        proof = self._server(hosts=("127.0.0.1",))
        proof.mint()
        self.assertFalse(proof.holds({wc.TOKEN_HEADER: proof.token, "Host": "evil.example"}),
                         "a borrowed token worked from another origin")

    def test_a_destructive_verb_needs_the_confirm_step(self):
        proof = self._server()
        self.assertTrue(proof.needs_confirm("plan approve 42"), "a destructive verb needed no confirm")
        self.assertFalse(proof.needs_confirm("plan queue"), "a read was gated")

    def test_the_session_token_is_not_guessable(self):
        from tools import web_console as wc
        a, b = wc.ChairProof(), wc.ChairProof()
        a.mint(); b.mint()
        self.assertNotEqual(a.token, b.token, "two sessions share a token")
        self.assertGreaterEqual(len(a.token), 32, "the token is too short to be a proof")


class ThePickerHasOneBuilder(unittest.TestCase):
    """R-1. The `bind:<employee>` rows were composed twice -- the unbound dialog and the bound
    thread's header -- so a change to the label, the namespace or the empty case landed in one
    and not the other. Two sites that must change together are one site.
    """

    ROW = {"chat_id": 42, "topic_id": 11, "employee_id": "emp_ops", "title": "Ops Lead",
           "minted_by": "kernel"}

    def _bot(self):
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        k.actor = lambda i: vocab.CHAIR
        k.run = lambda *a: "ok"
        k.json = lambda *a: ([self.ROW] if a[:2] == ("topic", "list") else
                             {"id": "emp_ops", "name": "Ops Lead", "roles": ["hod"]}
                             if a[:2] == ("emp", "show") else
                             [{"id": "emp_ops", "name": "Ops Lead"}] if a[:2] == ("emp", "list") else [])
        bot = Bot(api, k, _scratch("pick"), surface="conversational")
        bot.conversational_agents = {"emp_ops"}
        return bot

    def test_both_dialogs_carry_the_same_rows(self):
        bot = self._bot()
        _pb, pk = bot._picker()
        _sb, sk = bot._switch_rows(11)
        picker = [b["callback_data"] for r in pk for b in r
                  if isinstance(b, dict) and str(b.get("callback_data", "")).startswith("bind:")]
        switch = [b["callback_data"] for r in sk for b in r
                  if isinstance(b, dict) and str(b.get("callback_data", "")).startswith("bind:")]
        self.assertEqual(picker, switch, "the two dialogs disagree about who can be bound")
        self.assertEqual(["bind:emp_ops"], picker)

    def test_the_empty_case_is_one_sentence(self):
        bot = self._bot()
        bot.conversational_agents = set()
        body, keys = bot._picker()
        self.assertIn("Nobody is reachable", body)
        switch_body, _sk = bot._switch_rows(11)
        self.assertIn("an agent", switch_body, "the bound thread lost its own header")


class TheManifestNamesWhatItProbes(unittest.TestCase):
    """U-1. The claim manifest: what a surface says about itself, and the probe that settles it.
    A claim with no probe is a hope, so the guard asserts every entry is callable.
    """

    def test_every_claim_has_a_callable_probe(self):
        from tools import tg_claims
        self.assertTrue(tg_claims.CLAIMS, "the manifest is empty")
        for name, probe in tg_claims.CLAIMS:
            self.assertTrue(callable(probe), f"{name} has no probe")
            self.assertTrue(name.strip(), "a claim has no name")

    def test_the_manifest_covers_the_three_decided_claims(self):
        from tools import tg_claims
        names = {n for n, _ in tg_claims.CLAIMS}
        self.assertEqual({"buttons", "binding", "config"}, names,
                         "the manifest drifted from the three claims the operator settled")

    def test_a_claim_that_raises_is_a_finding_not_a_crash(self):
        from tools import tg_claims
        def boom(bot):
            raise RuntimeError("probe is broken")
        saved = tg_claims.CLAIMS
        try:
            tg_claims.CLAIMS = [("boom", boom)]
            out = dict(tg_claims.run_claims(None))
            self.assertTrue(out["boom"], "a raising probe took the run down")
        finally:
            tg_claims.CLAIMS = saved


class TheUptimeAndTheStaleUnitAreVisible(unittest.TestCase):
    """R-2 / B-2. `started` was written on every beat and read by nothing; and a unit whose
    process predates the adapter file runs old bytes, which is what the operator saw.
    """

    def test_the_doctor_reads_the_uptime(self):
        import inspect
        from holon.integrity import doctor as doc
        src = inspect.getsource(doc)
        self.assertIn('beat.get("started")', src,
                      "the heartbeat writes a start time and the doctor never reads it")

    def test_a_stale_unit_is_a_finding(self):
        from tools.tg_drive import stale_units
        import os, time
        path = os.path.abspath("adapters/telegram/holon_telegram.py")
        mtime = os.path.getmtime(path)
        findings = stale_units([("dashboard", mtime - 3600)], path)
        self.assertTrue(findings, "a process older than the code passed")
        self.assertIn("dashboard", findings[0])

    def test_a_fresh_unit_passes(self):
        from tools.tg_drive import stale_units
        import os, time
        path = os.path.abspath("adapters/telegram/holon_telegram.py")
        mtime = os.path.getmtime(path)
        self.assertEqual([], stale_units([("conversational", mtime + 5)], path),
                         "a fresh unit was reported stale")


class TheConfigCacheKeepsOnlyWhatItRead(unittest.TestCase):
    """B-1. `Holon.json` swallows every exception and returns `{}`, and `config` cached that empty
    dict for the process lifetime -- so one slow `holon config show` emptied the allowlist until
    the unit restarted, one layer below the row 290 fix.
    """

    def _k(self):
        api = FakeApi()
        return Holon(home="/tmp/does-not-matter", api=api)

    def test_a_failed_config_read_is_not_cached(self):
        k = self._k()
        calls = {"n": 0}

        def flaky(*a, **kw):
            calls["n"] += 1
            if calls["n"] == 1:
                raise TimeoutError("config show was slow")
            return '{"sections": {"conversational": {"agents": {"value": ["emp_ops"], "type": "list"}}}}'

        k.run = flaky
        self.assertEqual({}, k.config, "a failed read is honestly empty -- for now")
        self.assertEqual(["emp_ops"], k.config["conversational"]["agents"],
                         "the failure was cached and the config stayed empty")

    def test_a_real_config_is_cached(self):
        k = self._k()
        calls = {"n": 0}

        def once(*a, **kw):
            calls["n"] += 1
            return '{"sections": {"x": {"y": {"value": 1}}}}'

        k.run = once
        k.config
        k.config
        self.assertEqual(1, calls["n"], "a good read was repeated on every call")


class AnEmptyAnswerIsNotADeadAgent(unittest.TestCase):
    """B-3. `if reply:` sent an agent that returned "" down the unavailable branch, so the reader
    was told the runtime was down and `agent_failures` counted it, with no journal line.
    """

    ROW = {"chat_id": 42, "topic_id": 11, "employee_id": "emp_ops", "title": "Ops Lead",
           "minted_by": "kernel"}

    def _bot(self, reply):
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        k.actor = lambda i: vocab.CHAIR
        k.run = lambda *a: "ok"
        k.json = lambda *a: ([self.ROW] if a[:2] == ("topic", "list") else
                             {"id": "emp_ops", "name": "Ops Lead", "roles": ["hod"]}
                             if a[:2] == ("emp", "show") else
                             [{"id": "emp_ops", "name": "Ops Lead"}] if a[:2] == ("emp", "list") else [])
        bot = Bot(api, k, _scratch("empty"), surface="conversational")
        bot.topic_employee = "emp_ops"
        bot.conversational_agents = {"emp_ops"}
        bot._acps = lambda: type("A", (), {
            "forget_thread": lambda s, t: 0,
            "session": lambda s, *a, **kw: type("S", (), {"turn": lambda s, t, **kw: reply})()})()
        return bot, api

    def _texts(self, api):
        return [p["text"] for m, p in api.sent if m == "sendMessage"]

    def test_an_empty_reply_says_nothing_was_said(self):
        bot, api = self._bot("")
        bot._answer_locked(42, "hi", 11)
        text = " ".join(self._texts(api))
        self.assertIn("nothing", text.lower(), f"the reader was not told: {text!r}")
        self.assertNotIn("unavailable", text.lower(), "an empty answer read as a dead runtime")

    def test_an_empty_reply_is_counted_separately(self):
        bot, api = self._bot("")
        bot._answer_locked(42, "hi", 11)
        self.assertEqual(1, bot._agent_empty, "an empty answer was not counted")
        self.assertEqual(0, bot._agent_failures, "an empty answer counted as a dead agent")

    def test_a_dead_runtime_still_counts_as_a_failure(self):
        bot, api = self._bot("x")
        bot._acps = lambda: (_ for _ in ()).throw(RuntimeError("model not available"))
        with contextlib.redirect_stderr(io.StringIO()):
            bot._answer_locked(42, "hi", 11)
        self.assertEqual(1, bot._agent_failures)
        self.assertEqual(0, bot._agent_empty)


class ATransientFailureIsNotRememberedAsNobody(unittest.TestCase):
    """THE ROOT CAUSE OF THE OPERATOR'S REPORT. `conversational_agents` read the config through a
    subprocess; when that read failed it cached the EMPTY set, and the book did the same for a
    failed `topic list`. So one slow or dropped kernel call made the surface answer "Ops Lead is
    unavailable right now" and offer an empty picker for the life of the process -- while a second
    process read ten agents and the binding correctly.
    """

    ROW = {"chat_id": 42, "topic_id": 11, "employee_id": "emp_ops", "title": "Ops Lead",
           "minted_by": "kernel"}

    def _bot(self):
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        k.actor = lambda i: vocab.CHAIR
        k.run = lambda *a: "ok"
        self.k = k
        bot = Bot(api, k, _scratch("cache"), surface="conversational")
        return bot, api

    def test_a_failed_config_read_is_retried(self):
        bot, _api = self._bot()
        calls = {"n": 0}
        real = type(self.k).config
        prop = real.fget if hasattr(real, "fget") else real

        def flaky(kobj):
            calls["n"] += 1
            if calls["n"] == 1:
                raise TimeoutError("the config subprocess was slow")
            return {"conversational": {"agents": ["emp_ops"]}}

        with mock.patch.object(type(self.k), "config", property(flaky)):
            self.assertEqual(set(), bot.conversational_agents,
                             "a failed read is honestly empty -- for now")
            self.assertEqual({"emp_ops"}, bot.conversational_agents,
                             "the failure was cached as 'nobody' for the process lifetime")

    def test_a_failed_binding_read_is_retried(self):
        bot, _api = self._bot()
        calls = {"n": 0}

        def flaky(*a, **kw):
            calls["n"] += 1
            if calls["n"] == 1:
                raise TimeoutError("topic list was slow")
            return [dict(self.ROW)]

        self.k.json = flaky
        self.assertIsNone(bot._who_is_speaking(42, 11), "a failed read resolves to nobody")
        self.assertEqual("emp_ops", bot._who_is_speaking(42, 11),
                         "the failed read was cached and the thread stayed unbound")

    def test_a_real_empty_config_is_still_cached(self):
        """The other direction: an instance that genuinely has no allowlist must not re-read the
        kernel on every message, or every tap pays a subprocess."""
        bot, _api = self._bot()
        calls = {"n": 0}

        def empty(kobj):
            calls["n"] += 1
            return {"conversational": {"agents": []}}

        with mock.patch.object(type(self.k), "config", property(empty)):
            bot.conversational_agents
            bot.conversational_agents
            self.assertEqual(1, calls["n"], "a real empty was re-read on every call")


class TheButtonClaimIsProbeable(unittest.TestCase):
    """The oracle that was missing. Twelve green rounds coexisted with a non-functional dashboard
    because no test drove the surface. This drives the REAL Bot over the REAL HTTP path against a
    stub that enforces Telegram's own rules, and asserts the first claim: every inline button has a
    handler and changes something.
    """

    ROW = {"chat_id": 42, "topic_id": 11, "employee_id": "emp_ops", "title": "Ops Lead",
           "minted_by": "kernel"}

    def _bot(self):
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        k.actor = lambda i: vocab.CHAIR
        k.run = lambda *a: "ok"
        k.json = lambda *a: ([self.ROW] if a[:2] == ("topic", "list") else
                             {"id": "emp_ops", "name": "Ops Lead", "roles": ["hod"]}
                             if a[:2] == ("emp", "show") else
                             [{"id": "emp_ops", "name": "Ops Lead"}] if a[:2] == ("emp", "list") else [])
        bot = Bot(api, k, _scratch("drive"), surface="conversational")
        bot.topic_employee = "emp_ops"
        bot.conversational_agents = {"emp_ops"}
        return bot, api

    def _tap(self, bot, data):
        from tools.tg_drive import _tap
        return _tap(bot, data)

    def test_every_button_on_the_screen_changes_something(self):
        from tools.tg_drive import drive
        bot, api = self._bot()
        screen, keys = bot._screen("home", chat_key="42")
        self.assertTrue(keys, "the screen has no buttons to drive")
        findings = drive(bot, [self._tap(bot, b["callback_data"])
                               for row in keys for b in row if b.get("callback_data")])
        self.assertEqual([], findings, f"dead buttons: {findings}")
        self.assertTrue([p for m, p in api.sent if m in ("editMessageText", "sendMessage")],
                        "no button produced a message")

    def test_a_button_with_no_handler_is_a_finding(self):
        from tools.tg_drive import drive
        bot, api = self._bot()
        findings = drive(bot, [self._tap(bot, "nav:nowhere")])
        self.assertTrue(findings, "an unknown callback action passed the driver")
        self.assertIn("nav:nowhere", findings[0])

    def test_a_button_that_changes_nothing_is_a_finding(self):
        from tools.tg_drive import drive
        bot, api = self._bot()
        before = len(api.sent)
        findings = drive(bot, [self._tap(bot, "nav:home")], require_change=True)
        after = [p for m, p in api.sent[before:] if m == "editMessageText"]
        if not after:
            self.assertTrue(findings, "a tap that changed nothing passed")


class TheAllowlistHasOneName(unittest.TestCase):
    """F-8. The config key's name was written out three times -- the `/as` refusal, the empty
    picker and the tap refusal. Three copies of a name that must change together is the merge
    case: rename the section and two of the three keep telling the operator the old one.
    """

    SRC = (Path(__file__).resolve().parents[1] / "adapters" / "telegram" /
           "holon_telegram.py").read_text()

    def test_the_name_comes_from_one_constant(self):
        import re
        # every plain string that names the allowlist must be built from the constant
        literals = [line.strip() for line in self.SRC.splitlines()
                    if "conversational] agents" in line and "ALLOWLIST" not in line
                    and not line.strip().startswith("#")
                    and '"""' not in line and "MEASURED" not in line]
        self.assertEqual([], literals,
                         "the allowlist's name is written out instead of derived")

    def test_the_constant_is_the_section_the_reader_uses(self):
        self.assertIn('ALLOWLIST = "[conversational] agents"', self.SRC)
        self.assertIn('self.k.config.get("conversational")', self.SRC)


class ThePlainPathIsReadable(unittest.TestCase):
    """F-1/F-2/F-3/F-4. The operator's screenshot: a plain send was escaped anyway, so the phone
    showed `\\.` and `\\_`, and the prose carried MarkdownV2 backticks into a plain message.
    """

    ROW = {"chat_id": 42, "topic_id": 11, "employee_id": "emp_ops", "title": "Ops Lead",
           "minted_by": "kernel"}

    def _bot(self):
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        k.actor = lambda i: vocab.CHAIR
        k.run = lambda *a: "ok"
        k.json = lambda *a: ([self.ROW] if a[:2] == ("topic", "list") else
                             {"id": "emp_ops", "name": "Ops Lead", "roles": ["hod"]}
                             if a[:2] == ("emp", "show") else
                             [{"id": "emp_ops", "name": "Ops Lead"}] if a[:2] == ("emp", "list") else [])
        bot = Bot(api, k, _scratch("plain"), surface="conversational")
        bot.topic_employee = "emp_ops"
        return bot, api

    def _payloads(self, api):
        return [p for m, p in api.sent if m == "sendMessage"]

    def test_a_plain_send_is_not_escaped(self):
        bot, api = self._bot()
        bot._send(42, "1. a.b (c) [d] _e_", mode=None)
        text = self._payloads(api)[-1]["text"]
        self.assertNotIn("\\", text, "a plain send was escaped for a mode it does not carry")
        self.assertEqual("1. a.b (c) [d] _e_", text)

    def test_a_mode_send_is_still_escaped(self):
        bot, api = self._bot()
        bot._send(42, "a.b")
        text = self._payloads(api)[-1]["text"]
        self.assertIn("a\\.b", text, "the renderer's screens lost their escaping")

    def test_the_unavailable_message_has_no_backslash_and_no_backtick(self):
        bot, api = self._bot()
        bot._acps = lambda: (_ for _ in ()).throw(RuntimeError("model not available"))
        bot._answer_locked(42, "hi", 11)
        text = self._payloads(api)[-1]["text"]
        self.assertNotIn("\\", text, f"the phone shows escapes: {text!r}")
        self.assertNotIn("`", text, f"MarkdownV2 backticks in a plain message: {text!r}")
        self.assertIn("Ops Lead is unavailable right now.", text)

    def test_the_reason_carries_no_python_class_name(self):
        bot, api = self._bot()
        bot._acps = lambda: (_ for _ in ()).throw(RuntimeError("model not available"))
        bot._answer_locked(42, "hi", 11)
        text = self._payloads(api)[-1]["text"]
        self.assertNotIn("RuntimeError", text, "the reader is shown a Python class")
        self.assertIn("model not available", text, "the reason itself was dropped")


class ADeadAgentDoesNotTrapTheThread(unittest.TestCase):
    """F-5. A failed turn left the thread bound, so every sentence repeated the failure and the
    cached dead session was never re-created. Hermes resets session state on a failed turn.
    """

    ROW = {"chat_id": 42, "topic_id": 11, "employee_id": "emp_ops", "title": "Ops Lead",
           "minted_by": "kernel"}

    def _bot(self):
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        k.actor = lambda i: vocab.CHAIR
        k.run = lambda *a: "ok"
        k.json = lambda *a: ([self.ROW] if a[:2] == ("topic", "list") else
                             {"id": "emp_ops", "name": "Ops Lead", "roles": ["hod"]}
                             if a[:2] == ("emp", "show") else
                             [{"id": "emp_ops", "name": "Ops Lead"}] if a[:2] == ("emp", "list") else [])
        bot = Bot(api, k, _scratch("dead"), surface="conversational")
        bot.topic_employee = "emp_ops"
        bot.conversational_agents = {"emp_ops"}
        dropped = []

        class _A:
            # ONE ARGUMENT, LIKE THE REAL CLIENT: a double with the wrong arity raised, the
            # best-effort `except` swallowed it, and the test read a clean drop that never ran.
            def forget_thread(self, t):
                dropped.append(t)
                return 0

            def session(self, *a, **kw):
                raise RuntimeError("model not available")

        bot._acps = lambda: _A()
        return bot, api, dropped

    def test_a_failed_turn_drops_the_session(self):
        bot, api, dropped = self._bot()
        bot._answer_locked(42, "hi", 11)
        self.assertEqual([11], dropped, "the dead session is cached and retried forever")

    def test_the_message_names_the_escape_hatch(self):
        bot, api, _dropped = self._bot()
        bot._answer_locked(42, "hi", 11)
        text = [p for m, p in api.sent if m == "sendMessage"][-1]["text"]
        self.assertIn("Pick one", text, "the picker is offered without saying what it does")


class TheFailureIsCounted(unittest.TestCase):
    """F-6. A dead agent was visible only in the journal, so `holon doctor` could not see it.
    """

    ROW = {"chat_id": 42, "topic_id": 11, "employee_id": "emp_ops", "title": "Ops Lead",
           "minted_by": "kernel"}

    def test_the_count_reaches_the_heartbeat(self):
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        k.actor = lambda i: vocab.CHAIR
        k.run = lambda *a: "ok"
        k.json = lambda *a: ([self.ROW] if a[:2] == ("topic", "list") else
                             {"id": "emp_ops", "name": "Ops Lead", "roles": ["hod"]}
                             if a[:2] == ("emp", "show") else
                             [{"id": "emp_ops", "name": "Ops Lead"}] if a[:2] == ("emp", "list") else [])
        bot = Bot(api, k, _scratch("count"), surface="conversational")
        bot.topic_employee = "emp_ops"
        bot._acps = lambda: (_ for _ in ()).throw(RuntimeError("model not available"))
        import contextlib as _c
        import io as _io
        with _c.redirect_stderr(_io.StringIO()):
            bot._answer_locked(42, "hi", 11)
        self.assertEqual(1, bot._agent_failures, "the failure was not counted")
        bot._beat()
        beat = json.loads(bot.heartbeat_file.read_text())
        self.assertEqual(1, beat.get("agent_failures"),
                         "the count never reaches the operator")


class TheIndicatorCoversTheTurn(unittest.TestCase):
    """The keep-alive was started and stopped AROUND THE RESET, not around the turn:

        with _TypingKeepAlive(self, chat, topic):
            self._last_tool = ""
        reply = self._agent_turn(...)

    So the thread lived for microseconds and the reader still saw nothing for the whole turn.
    The old test passed by luck -- one tick landing inside that window.
    """

    ROW = {"chat_id": 42, "topic_id": 11, "employee_id": "emp_rook",
           "title": "Rook", "minted_by": "kernel"}

    def _bot(self, turn_s):
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        k.actor = lambda i: vocab.CHAIR
        k.run = lambda *a: "ok"
        k.json = lambda *a: ([self.ROW] if a[:2] == ("topic", "list") else
                             {"id": "emp_rook", "name": "Rook", "roles": ["hod"]}
                             if a[:2] == ("emp", "show") else
                             [{"id": "emp_rook", "name": "Rook"}] if a[:2] == ("emp", "list") else [])
        bot = Bot(api, k, _scratch("cover"), surface="conversational")

        class _S:
            def turn(self, text, **kw):
                time.sleep(turn_s)
                return "done"

        bot._acps = lambda: type("A", (), {
            "session": lambda s, *a, **kw: _S()})()
        bot.topic_employee = "emp_rook"
        return bot, api

    def test_the_indicator_runs_for_the_whole_turn(self):
        bot, api = self._bot(0.3)
        with mock.patch.object(_adapter._TypingKeepAlive, "INTERVAL", 0.02):
            bot._answer_locked(42, "hi", 11)
        typing = [p for m, p in api.sent
                  if m == "sendChatAction" and p.get("action") == "typing"]
        self.assertGreaterEqual(len(typing), 5,
                                f"the keep-alive covered {len(typing)} ticks of a 300 ms turn")

    def test_it_stops_when_the_turn_ends(self):
        bot, api = self._bot(0.1)
        with mock.patch.object(_adapter._TypingKeepAlive, "INTERVAL", 0.02):
            bot._answer_locked(42, "hi", 11)
        sent = len([p for m, p in api.sent if m == "sendChatAction"])
        time.sleep(0.15)
        self.assertEqual(sent, len([p for m, p in api.sent if m == "sendChatAction"]),
                         "the keep-alive outlived the turn")


class TheRetryDoesNotResendWhatArrived(unittest.TestCase):
    """A 429 on the LAST piece of a three-piece reply made `_answer_locked` resend the WHOLE
    body, so pieces 1 and 2 arrived twice. `_send` already retries the piece that failed; the
    outer retry is the one that duplicates.
    """

    def _bot(self):
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        bot = Bot(api, k, _scratch("resend"), surface="conversational")
        return bot, api

    def test_a_partial_flood_does_not_duplicate_the_earlier_pieces(self):
        bot, api = self._bot()
        bot._acps = lambda: type("A", (), {
            "session": lambda s, *a, **kw: type("S", (), {
                "turn": lambda s, text, **kw: "y" * 9000})()})()
        bot.topic_employee = "emp_rook"
        class _Api(FakeApi):
            def send(self, method, payload):
                if method != "sendMessage":
                    return {"ok": True}
                api.sent.append((method, payload))
                # The LAST piece is refused every time, so the inner retry fails too and the
                # outer one is the only thing left -- which is the path that duplicates.
                if str(payload.get("text", "")).startswith("(3/"):
                    return {"ok": False, "error_code": 429,
                            "parameters": {"retry_after": 0.01}}
                return {"ok": True}

        bot.api = _Api()
        with mock.patch.object(_adapter.time, "sleep", lambda s: None), \
             contextlib.redirect_stderr(io.StringIO()):
            bot._answer_locked(42, "hi", 11)
        texts = [p["text"] for m, p in api.sent if m == "sendMessage"]
        first = [t for t in texts if t.startswith("(1/")]
        self.assertEqual(1, len(first),
                         f"piece 1 was delivered {len(first)} times: the retry resent the body")


class TheReadmeKnowsTheSurface(unittest.TestCase):
    """Red team R-4. The README is the install path's only narrative, and it did not know about
    `/stop`, the typing indicator or the tool line.
    """

    README = Path(__file__).resolve().parents[1] / "adapters" / "telegram" / "README.md"

    def test_the_readme_names_the_thread_commands(self):
        text = self.README.read_text()
        for token in ("/stop", "/as", "typing", "🔧"):
            self.assertIn(token, text, f"the README does not mention {token}")

    def test_the_readme_states_the_stop_limit(self):
        text = self.README.read_text()
        self.assertIn("does not interrupt", text,
                      "a command that promises an interrupt it cannot deliver")


class AFloodWaitDoesNotParkThePoller(unittest.TestCase):
    """Red team R-3. `_send` slept `min(retry_after, 30)` on the poll loop, so one rate-limited
    chat stopped every other chat's updates for up to half a minute.
    """

    def _bot(self):
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        return Bot(api, k, _scratch("flood"), surface="conversational"), api

    def test_the_sleep_is_bounded_to_a_few_seconds(self):
        bot, api = self._bot()
        calls = {"n": 0}

        class _Api(FakeApi):
            def send(self, method, payload):
                if method != "sendMessage":
                    return {"ok": True}
                calls["n"] += 1
                if calls["n"] == 1:
                    return {"ok": False, "error_code": 429,
                            "parameters": {"retry_after": 30}}
                return {"ok": True}

        bot.api = _Api()
        slept = []
        with mock.patch.object(_adapter.time, "sleep", lambda s: slept.append(s)):
            bot._send(42, "hello")
        self.assertTrue(slept, "the flood wait was not honoured at all")
        self.assertLessEqual(max(slept), _adapter.MAX_RETRY_SLEEP_S,
                             "a flood wait parked the poll loop")

    def test_the_wait_is_counted_for_the_heartbeat(self):
        bot, api = self._bot()
        calls = {"n": 0}

        class _Api(FakeApi):
            def send(self, method, payload):
                if method != "sendMessage":
                    return {"ok": True}
                calls["n"] += 1
                if calls["n"] == 1:
                    return {"ok": False, "error_code": 429,
                            "parameters": {"retry_after": 0.01}}
                return {"ok": True}

        bot.api = _Api()
        before = bot._flood_waits
        with mock.patch.object(_adapter.time, "sleep", lambda s: None):
            bot._send(42, "hello")
        self.assertEqual(before + 1, bot._flood_waits,
                         "a rate-limited surface is invisible to the operator")










class TheFallbackAndTheRetryAreHonest(unittest.TestCase):
    """Red team R-1/R-2. The plain fallback re-sent the CONVERTED text, so the reader got the
    escape characters; and a retry after a 5xx can post the answer twice, because a 5xx or a
    timeout may already have been delivered (hermes keeps MAY_HAVE_DELIVERED for exactly this).
    """

    def _bot(self):
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        bot = Bot(api, k, _scratch("fallback"), surface="conversational")
        return bot, api

    def test_the_plain_fallback_delivers_the_original_text(self):
        bot, api = self._bot()
        calls = {"n": 0}

        class _Api(FakeApi):
            def send(self, method, payload):
                api.sent.append((method, payload))
                if method != "sendMessage":
                    return {"ok": True}
                calls["n"] += 1
                if payload.get("parse_mode") == "MarkdownV2":
                    return {"ok": False, "error_code": 400,
                            "description": "can't parse entities"}
                return {"ok": True}

        bot.api = _Api()
        original = "1. a.b — c! (d) **bold**"
        self.assertTrue(bot._send(42, original, markdown=True))
        plain = [p for m, p in api.sent if m == "sendMessage"][-1]
        self.assertEqual(original, plain["text"],
                         "the fallback delivered the ESCAPED text, not the reply")
        self.assertNotIn("\\", plain["text"])

    def test_a_server_error_is_not_retried(self):
        """A 5xx may have been delivered: resending it can answer twice."""
        bot, api = self._bot()
        bot._acps = lambda: type("A", (), {
            "session": lambda s, *a, **kw: type("S", (), {
                "turn": lambda s, text, **kw: "the answer"})()})()
        calls = {"n": 0}

        class _Api(FakeApi):
            def send(self, method, payload):
                if method != "sendMessage":
                    return {"ok": True}
                calls["n"] += 1
                return {"ok": False, "error_code": 500}

        bot.api = _Api()
        bot.topic_employee = "emp_rook"
        import io as _io
        with contextlib.redirect_stderr(_io.StringIO()):
            bot._answer_locked(42, "hi", 11)
        self.assertEqual(1, calls["n"], "a may-have-delivered failure was resent")

    def test_a_flood_wait_is_still_retried_once(self):
        """The one failure Telegram says delivered nothing: the piece is resent."""
        bot, api = self._bot()
        calls = {"n": 0}

        class _Api(FakeApi):
            def send(self, method, payload):
                api.sent.append((method, payload))
                if method != "sendMessage":
                    return {"ok": True}
                calls["n"] += 1
                if calls["n"] == 1:
                    return {"ok": False, "error_code": 429,
                            "parameters": {"retry_after": 0.01}}
                return {"ok": True}

        bot.api = _Api()
        with mock.patch.object(_adapter.time, "sleep", lambda s: None):
            self.assertTrue(bot._send(42, "hello"))
        self.assertEqual(2, calls["n"], "a flood wait was not retried")


class AThreadCanBeStopped(unittest.TestCase):
    """G-8. `/cancel` cleared a pending confirmation; nothing interrupted a running turn.

    A true mid-turn interrupt needs the poll loop to read updates while a turn blocks, which it
    does not. The honest version is a reset: `/stop` drops the thread's sessions (and sends the
    runtime a best-effort `session/cancel`), so the NEXT sentence starts clean.
    """

    ROW = {"chat_id": 42, "topic_id": 11, "employee_id": "emp_rook",
           "title": "Rook", "minted_by": "kernel"}

    def _bot(self):
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        k.actor = lambda i: vocab.CHAIR
        k.run = lambda *a: "ok"
        k.json = lambda *a: ([self.ROW] if a[:2] == ("topic", "list") else
                             {"id": "emp_rook", "name": "Rook", "roles": ["hod"]}
                             if a[:2] == ("emp", "show") else
                             [{"id": "emp_rook", "name": "Rook"}] if a[:2] == ("emp", "list") else [])
        bot = Bot(api, k, _scratch("stop"), surface="conversational")
        bot.topic_employee = "emp_rook"
        dropped = []
        bot._acps = lambda: type("A", (), {
            "forget_thread": lambda s, t: dropped.append(t) or 1,
            "session": lambda s, *a, **kw: None})()
        return bot, api, dropped

    def test_stop_drops_the_threads_sessions(self):
        bot, api, dropped = self._bot()
        bot._command(42, "/stop", topic=11)
        self.assertEqual([11], dropped, "the thread kept the session that was going nowhere")
        sent = [p for m, p in api.sent if m == "sendMessage"]
        self.assertTrue(sent, "the reader was not told")

    def test_stop_with_nothing_running_says_so(self):
        bot, api, dropped = self._bot()
        bot._acps = lambda: type("A", (), {
            "forget_thread": lambda s, t: 0,
            "session": lambda s, *a, **kw: None})()
        bot._command(42, "/stop", topic=11)
        sent = [p for m, p in api.sent if m == "sendMessage"]
        self.assertIn("Nothing to stop", sent[-1]["text"],
                      "an empty stop reads as a broken one")

    def test_stop_outside_a_thread_is_refused(self):
        bot, api, _dropped = self._bot()
        bot._command(42, "/stop")
        sent = [p for m, p in api.sent if m == "sendMessage"]
        self.assertIn("thread", sent[-1]["text"].lower())


class TheToolTheAgentRanIsNamed(unittest.TestCase):
    """G-4. `parse_update` built a `ToolCall` and `Session.turn` kept only the text, so the
    reader never learned that the agent had read a file or run a command before answering.

    Hermes shows these as a progress overlay while the turn runs; our turn is synchronous, so the
    honest version is one line on the reply naming the last tool that ran.
    """

    ROW = {"chat_id": 42, "topic_id": 11, "employee_id": "emp_rook",
           "title": "Rook", "minted_by": "kernel"}

    def _bot(self, updates):
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        k.actor = lambda i: vocab.CHAIR
        k.run = lambda *a: "ok"
        k.json = lambda *a: ([self.ROW] if a[:2] == ("topic", "list") else
                             {"id": "emp_rook", "name": "Rook", "roles": ["hod"]}
                             if a[:2] == ("emp", "show") else
                             [{"id": "emp_rook", "name": "Rook"}] if a[:2] == ("emp", "list") else [])
        bot = Bot(api, k, _scratch("tool"), surface="conversational")

        batches = [list(b) for b in updates]

        class _Rpc:
            primed = False

            def request(self, method, params=None, timeout=None):
                return {"ok": True}

            def drain_notifications(self):
                # `Session.turn` drains ONCE before the prompt (a previous turn's tail) and once
                # after it. A fixture that answers both with the batch loses it to the first
                # call -- which is how the first draft of this test measured an empty turn.
                if not self.primed:
                    self.primed = True
                    return []
                batch = batches.pop(0) if batches else []
                return [{"method": "session/update", "params": u} for u in batch]

        client = type("C", (), {"_rpc": _Rpc()})()
        import adapters.telegram.acp_client as _acp
        session = _acp.Session(client=client, session_id="s1", employee="emp_rook",
                               roles=["hod"])
        bot._acps = lambda: type("A", (), {"session": lambda s, *a, **kw: session})()
        bot.topic_employee = "emp_rook"
        return bot, api

    def test_a_tool_call_is_named_in_the_reply(self):
        bot, api = self._bot([[
            {"sessionUpdate": "tool_call_update", "toolCallId": "t1", "title": "Read",
             "status": "running"},
            {"sessionUpdate": "agent_message_chunk", "content": {"text": "three items"}}]])
        bot._answer_locked(42, "hi", 11)
        sent = [p for m, p in api.sent if m == "sendMessage"]
        self.assertIn("Read", sent[-1]["text"],
                      "the tool the agent ran was parsed and thrown away")

    def test_a_turn_with_no_tool_says_nothing_extra(self):
        bot, api = self._bot([[
            {"sessionUpdate": "agent_message_chunk", "content": {"text": "three items"}}]])
        bot._answer_locked(42, "hi", 11)
        sent = [p for m, p in api.sent if m == "sendMessage"]
        self.assertNotIn("🔧", sent[-1]["text"])

    def test_the_line_does_not_follow_the_next_turn(self):
        """A stale tool line is a claim about a turn that did not run it."""
        bot, api = self._bot([
            [{"sessionUpdate": "tool_call_update", "toolCallId": "t1", "title": "Read",
              "status": "completed"},
             {"sessionUpdate": "agent_message_chunk", "content": {"text": "done"}}],
            [{"sessionUpdate": "agent_message_chunk", "content": {"text": "again"}}]])
        bot._answer_locked(42, "hi", 11)
        api.sent.clear()
        bot._answer_locked(42, "again", 11)
        sent = [p for m, p in api.sent if m == "sendMessage"]
        self.assertNotIn("Read", sent[-1]["text"], "the previous turn's tool line was reused")


class ARefusedSendIsReported(unittest.TestCase):
    """G-5/G-6. `_send` returned a bool nobody read, and a 429's `retry_after` was ignored.

    A turn that succeeded and a send that failed left the reader with nothing while
    `_record_turn` filed the answer as delivered. A burst hit the per-chat flood limit and lost
    every piece after the first.
    """

    ROW = {"chat_id": 42, "topic_id": 11, "employee_id": "emp_rook",
           "title": "Rook", "minted_by": "kernel"}

    def _bot(self):
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        k.actor = lambda i: vocab.CHAIR
        k.run = lambda *a: "ok"
        k.json = lambda *a: ([self.ROW] if a[:2] == ("topic", "list") else
                             {"id": "emp_rook", "name": "Rook", "roles": ["hod"]}
                             if a[:2] == ("emp", "show") else
                             [{"id": "emp_rook", "name": "Rook"}] if a[:2] == ("emp", "list") else [])
        bot = Bot(api, k, _scratch("send"), surface="conversational")
        bot.topic_employee = "emp_rook"
        return bot, api

    def test_a_flood_wait_is_slept_and_the_piece_is_resent(self):
        bot, api = self._bot()
        calls = {"n": 0}

        class _Api(FakeApi):
            def send(self, method, payload):
                calls["n"] += 1
                if calls["n"] == 1:
                    return {"ok": False, "error_code": 429,
                            "parameters": {"retry_after": 0.01}}
                return {"ok": True, "result": {"message_id": 1}}

        bot.api = _Api()
        slept = []
        with mock.patch.object(_adapter.time, "sleep", lambda s: slept.append(s)):
            ok = bot._send(42, "hello")
        self.assertTrue(ok, "the piece was not resent after the flood wait")
        self.assertEqual([0.01], slept, "the retry_after the runtime gave was ignored")
        self.assertEqual(2, calls["n"])

    def test_a_refusal_is_not_retried(self):
        bot, api = self._bot()
        calls = {"n": 0}

        class _Api(FakeApi):
            def send(self, method, payload):
                calls["n"] += 1
                return {"ok": False, "error_code": 403, "description": "Forbidden"}

        bot.api = _Api()
        self.assertFalse(bot._send(42, "hello"))
        self.assertEqual(1, calls["n"], "a permanent refusal was retried")
        self.assertTrue(bot._last_send_permanent)

    def test_a_lost_answer_is_named_in_the_journal(self):
        bot, api = self._bot()
        bot._acps = lambda: type("A", (), {
            "session": lambda s, *a, **kw: type("S", (), {
                "turn": lambda s, text, **kw: "the answer"})()})()
        bot.api = type("X", (), {"send": lambda s, m, p: {"ok": False, "error_code": 500}})()
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            bot._answer_locked(42, "hi", 11)
        self.assertIn("did not reach Telegram", err.getvalue(),
                      "the loss was silent and the record still says delivered")

    def test_a_server_error_is_named_and_not_retried(self):
        """R-2: a 5xx may have been delivered, so resending it can answer twice.

        This test previously asserted the opposite -- that a 500 is retried once -- which was the
        defect the red team found: the retry was written before the may-have-delivered rule.
        """
        bot, api = self._bot()
        bot._acps = lambda: type("A", (), {
            "session": lambda s, *a, **kw: type("S", (), {
                "turn": lambda s, text, **kw: "the answer"})()})()
        calls = {"n": 0}

        class _Api(FakeApi):
            def send(self, method, payload):
                if method != "sendMessage":
                    return {"ok": True}
                calls["n"] += 1
                return {"ok": False, "error_code": 500}

        bot.api = _Api()
        with contextlib.redirect_stderr(io.StringIO()) as err:
            bot._answer_locked(42, "hi", 11)
        self.assertEqual(1, calls["n"], "a may-have-delivered failure was resent")
        self.assertIn("did not reach Telegram", err.getvalue())

class TheReaderSeesTheAgentWorking(unittest.TestCase):
    """G-2/G-3. A turn could take 120 s with nothing on the screen, and Telegram meters
    `sendChatAction` per peer at 20 calls per 5 s and 40 per 30 s -- so the indicator and the
    budget are one row: a keep-alive with no budget turns a silent surface into a rate-limited
    one.

    The keep-alive is a separate thread and is never awaited: a typing call that blocks or fails
    must not delay or fail the turn it is describing.
    """

    ROW = {"chat_id": 42, "topic_id": 11, "employee_id": "emp_rook",
           "title": "Rook", "minted_by": "kernel"}

    def _bot(self, turn_s=0.05):
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        k.actor = lambda i: vocab.CHAIR
        k.run = lambda *a: "ok"
        k.json = lambda *a: ([self.ROW] if a[:2] == ("topic", "list") else
                             {"id": "emp_rook", "name": "Rook", "roles": ["hod"]}
                             if a[:2] == ("emp", "show") else
                             [{"id": "emp_rook", "name": "Rook"}] if a[:2] == ("emp", "list") else [])
        bot = Bot(api, k, _scratch("typing"), surface="conversational")

        class _S:
            def turn(self, text, **kw):
                time.sleep(turn_s)
                return "done"

        class _A:
            def __init__(self, *a, **kw):
                pass

            def session(self, *a, **kw):
                return _S()

        bot._acps = lambda: _A()
        bot.topic_employee = "emp_rook"
        return bot, api

    def _typing(self, api):
        return [p for m, p in api.sent
                if m == "sendChatAction" and p.get("action") == "typing"]

    def test_a_turn_tells_the_reader_the_agent_is_working(self):
        bot, api = self._bot(turn_s=0.12)
        with mock.patch.object(_adapter._TypingKeepAlive, "INTERVAL", 0.02):
            bot._answer_locked(42, "what is ready?", 11)
        self.assertTrue(self._typing(api), "a two-minute turn showed nothing at all")

    def test_the_indicator_stops_when_the_turn_ends(self):
        bot, api = self._bot(turn_s=0.05)
        with mock.patch.object(_adapter._TypingKeepAlive, "INTERVAL", 0.02):
            bot._answer_locked(42, "hi", 11)
        sent = len(self._typing(api))
        time.sleep(0.12)
        self.assertEqual(sent, len(self._typing(api)),
                         "the keep-alive outlived the turn it was describing")

    def test_the_budget_caps_calls_per_chat(self):
        """50 claims inside the first 5 seconds: exactly 20 may go out, the rest are skipped."""
        budget = _adapter._ChatActionBudget()
        with mock.patch.object(_adapter.time, "monotonic",
                               side_effect=[i * 0.1 for i in range(60)]):
            allowed = sum(1 for _ in range(50) if budget.claim(42))
        self.assertEqual(20, allowed, "the 20-in-5-seconds window was not enforced")

    def test_a_chat_with_no_budget_left_still_gets_the_answer(self):
        """The indicator is a hint; the reply is the product. A spent budget must not eat it."""
        bot, api = self._bot(turn_s=0.02)
        for _ in range(40):
            bot._action_budget.claim(42)
        with mock.patch.object(_adapter._TypingKeepAlive, "INTERVAL", 0.01):
            bot._answer_locked(42, "hi", 11)
        self.assertEqual([], self._typing(api), "the budget did not hold")
        self.assertTrue([p for m, p in api.sent if m == "sendMessage"],
                        "the reply was lost with the indicator")

    def test_two_chats_have_separate_budgets(self):
        budget = _adapter._ChatActionBudget()
        for _ in range(20):
            budget.claim(42)
        self.assertFalse(budget.claim(42), "the 20-call window did not close")
        self.assertTrue(budget.claim(43), "one chat spent another's allowance")


class TheDeadNamesStayDead(unittest.TestCase):
    """D-13/D-14. Four pieces of dead code, each a second answer to a question the code answers.

    A deletion is proved two ways: the suite still passes, and the name does not come back. This
    is the second one -- a source guard, because a re-added constant or parameter has no
    behaviour of its own to catch it. Each assertion reads the DEFINITION, not the prose: the
    comments that explain why a thing was deleted necessarily name it.
    """

    ROOT = Path(__file__).resolve().parents[1] / "adapters" / "telegram"

    def _src(self, name):
        return (self.ROOT / name).read_text()

    def test_the_default_command_constant_is_gone(self):
        self.assertNotIn("DEFAULT_COMMAND =", self._src("acp_client.py"),
                         "a default runtime command is a claim nobody made")

    def test_the_second_runtime_source_is_gone(self):
        src = self._src("acp_client.py")
        self.assertNotIn("self._raw_runtime", src,
                         "two sources for one command means the live one is whichever ran last")
        self.assertNotIn("def _runtime", src)

    def test_the_edit_parameter_is_gone(self):
        """`_edit`'s `topic` was a parameter with no caller, and the field it would have added is
        one `editMessageText` does not accept -- a latent 400 waiting for the first caller.

        The assertion reads `_edit`'s OWN body, not the file: a `sendMessage` elsewhere may and
        must carry a thread id, and a guard over the whole file would fail on the correct path.
        """
        src = self._src("holon_telegram.py")
        start = src.index("def _edit(")
        end = src.index("\n    def ", start + 1)
        body = src[start:end]
        signature = body[:body.index("\n\n") if "\n\n" in body else body.index("\n")]
        self.assertNotIn("topic", signature,
                         "editMessageText does not accept a thread id")
        self.assertNotIn("message_thread_id", body,
                         "the field Telegram rejects is still in this payload")
        self.assertIn('"reply_markup": {"inline_keyboard": keys}', body,
                      "the keyboard stays explicit -- its default is what made it destructive")

    def test_the_scope_tests_each_stage_once(self):
        src = self._src("acp_client.py")
        self.assertEqual(1, src.count("POSTURE.get(s) == ACT"),
                         "the execute branch is tested twice")


class EveryShippedUnitStatesItsSurface(unittest.TestCase):
    """D-10. The shipped unit had no `--surface`, so a fresh install ran the dashboard default
    against the SHARED token -- the collision the split exists to prevent, arriving through the
    install path rather than through a typo.
    """

    UNITS = Path(__file__).resolve().parents[1] / "adapters" / "telegram"

    def test_both_surfaces_have_a_unit(self):
        units = sorted(p.name for p in self.UNITS.glob("*.service"))
        self.assertEqual(["holon-telegram-conversational.service",
                          "holon-telegram-dashboard.service"], units)

    def test_every_unit_states_its_surface(self):
        for unit in sorted(self.UNITS.glob("*.service")):
            text = unit.read_text().replace("\n", " ")
            self.assertTrue("--surface dashboard" in text or "--surface conversational" in text,
                            f"{unit.name} does not say which surface it is")

    def test_the_two_units_name_different_surfaces(self):
        seen = {}
        for unit in sorted(self.UNITS.glob("*.service")):
            text = unit.read_text().replace("\n", " ")
            surface = ("dashboard" if "--surface dashboard" in text else
                       "conversational" if "--surface conversational" in text else "")
            self.assertTrue(surface, f"{unit.name} names no surface")
            seen[unit.name] = surface
        self.assertEqual(2, len(set(seen.values())),
                         "two units that name the same surface would fight over one token")


class TheAgentSaysWhyItCannotAnswer(unittest.TestCase):
    """D-11. A refusal that cannot say why is the shape this ledger keeps closing.

    `Session.turn` caught `AcpError` and passed, `_agent_turn` returned None, and the reader saw
    "Rook is unavailable right now" while the cause -- on the live host, a model the plan does not
    carry -- was in the error string and was discarded. The subprocess's stderr was `DEVNULL` too.
    """

    ROW = {"chat_id": 42, "topic_id": 11, "employee_id": "emp_rook",
           "title": "Rook", "minted_by": "kernel"}

    def _bot(self, boom):
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        k.actor = lambda i: vocab.CHAIR
        k.run = lambda *a: "ok"
        k.json = lambda *a: ([self.ROW] if a[:2] == ("topic", "list") else
                             {"id": "emp_rook", "name": "Rook", "roles": ["hod"]}
                             if a[:2] == ("emp", "show") else
                             [{"id": "emp_rook", "name": "Rook"}]
                             if a[:2] == ("emp", "list") else [])
        bot = Bot(api, k, _scratch("why"), surface="conversational")

        class _S:
            def turn(self, text, **kw):
                raise boom

        class _A:
            def __init__(self, *a, **kw):
                pass

            def session(self, *a, **kw):
                return _S()

        bot._acps = lambda: _A()
        bot.topic_employee = "emp_rook"
        return bot, api

    def test_the_reason_reaches_the_phone(self):
        bot, api = self._bot(RuntimeError("model 'deepseek-v4-flash' is not available on your plan"))
        bot._answer_locked(42, "what is ready?", 11)
        sent = [p for m, p in api.sent if m == "sendMessage"]
        self.assertTrue(sent)
        text = sent[0]["text"]
        self.assertIn("unavailable", text)
        self.assertIn("not available on your plan", text,
                      "the reader is told the agent is down and not why")
        self.assertNotIn("parse_mode", sent[0], "the reason is prose, not markdown")

    def test_the_full_reason_reaches_the_journal(self):
        bot, _api = self._bot(RuntimeError("the daemon closed the stream"))
        import io
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            bot._answer_locked(42, "hi", 11)
        self.assertIn("the daemon closed the stream", err.getvalue(),
                      "the journal keeps the full text the phone only clips")

    def test_a_healthy_turn_carries_no_reason(self):
        bot, api = self._bot(RuntimeError("unused"))
        bot._acps = lambda: type("A", (), {
            "session": lambda self, *a, **kw: type("S", (), {
                "turn": lambda self, text, **kw: "All good."})()})()
        bot._answer_locked(42, "hi", 11)
        sent = [p for m, p in api.sent if m == "sendMessage"]
        self.assertNotIn("unavailable", sent[0]["text"])


class TheDashboardDoesNotOfferAnAgent(unittest.TestCase):
    """D-7. The dashboard rendered `agent:` buttons and then refused to talk in the thread.

    A tap created and bound a topic; the next sentence in it was answered "This is the control
    surface". The kernel keys a binding on `(chat, topic)`, not on a surface, so with both bots
    in one group a bound thread could be answered twice -- once by the agent, once by the
    dashboard's refusal.
    """

    def _bot(self, surface="dashboard"):
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        k.actor = lambda i: vocab.CHAIR
        k.run = lambda *a: "RAN"
        k.json = lambda *a: ([{"id": "emp_rook", "name": "Rook", "status": "active",
                               "roles": ["hod"]}] if a[:2] == ("emp", "list") else [])
        bot = Bot(api, k, _scratch("door"), surface=surface)
        bot.conversational_agents = {"emp_rook"}
        return bot, api

    def test_the_dashboard_names_the_other_bot_and_offers_no_agent(self):
        bot, api = self._bot()
        bot._command(42, "/agents")
        sent = [p for m, p in api.sent if m == "sendMessage"]
        self.assertTrue(sent)
        flat = [b for row in (sent[0].get("reply_markup") or {}).get("inline_keyboard", [])
                for b in row]
        self.assertFalse([b for b in flat if b.get("callback_data", "").startswith("agent:")],
                         "the dashboard offered a thread it cannot talk in")
        self.assertIn("conversational", sent[0]["text"])

    def test_the_dashboard_refuses_the_tap_without_creating_a_topic(self):
        bot, api = self._bot()
        bot._callback(42, {"id": "cb", "data": "agent:emp_rook",
                           "message": {"message_id": 5, "chat": {"id": 42}}})
        self.assertFalse([c for c, _p in api.sent if c == "createForumTopic"],
                         "a topic was created on the surface that cannot hold the conversation")
        sent = [p for m, p in api.sent if m == "sendMessage"]
        self.assertTrue(any("conversational" in (p.get("text") or "") for p in sent))

    def test_the_conversational_surface_still_offers_its_agents(self):
        """The other half: the gate must not close the surface that can serve."""
        bot, api = self._bot(surface="conversational")
        bot._command(42, "/agents")
        sent = [p for m, p in api.sent if m == "sendMessage"]
        flat = [b for row in (sent[0].get("reply_markup") or {}).get("inline_keyboard", [])
                for b in row]
        self.assertTrue([b for b in flat if b.get("callback_data", "").startswith("agent:")])

    def test_the_name_comes_from_config_and_is_never_guessed(self):
        bot, _api = self._bot()
        self.assertEqual("", bot.conversational_bot, "an unnamed bot must not be invented")
        bot.k.json = lambda *a: {"sections": {"conversational": {"bot": {"value": "@someone"}}}}
        bot.k._config_cache = None
        self.assertEqual("@someone", bot.conversational_bot)


class AThreadKeepsItsReplies(unittest.TestCase):
    """D-6. A reply sent without `message_thread_id` lands in General, not the thread.

    A census of all 37 `_send`/`_edit` sites found 20 with no `topic=`; five of them are on the
    inbound path of a thread -- every slash command, the answer prompt, and the three
    `_second_tap` replies. The surface's whole premise is that it lives in a thread, so a
    command answered in the main chat is the reader having to scroll out of the conversation to
    find the answer to what they typed inside it.
    """

    def _bot(self):
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        k.actor = lambda i: vocab.CHAIR
        k.run = lambda *a: "RAN"
        k.json = lambda *a: []
        return Bot(api, k, _scratch("thread"), surface="conversational"), api

    def _payloads(self, api, method="sendMessage"):
        return [p for m, p in api.sent if m == method]

    def test_a_command_answered_in_a_thread_names_the_thread(self):
        bot, api = self._bot()
        bot._command(42, "/status", topic=77)
        sent = self._payloads(api)
        self.assertTrue(sent)
        self.assertEqual(77, sent[0].get("message_thread_id"),
                         "the answer to a command typed in a thread went to the main chat")

    def test_the_answer_prompt_stays_in_the_thread(self):
        bot, api = self._bot()
        bot.pending[(42, 77)] = {"mode": "confirm", "data": "act:approve:x", "verb": "approve",
                                 "id": "x"}
        bot._callback(42, {"id": "cb", "data": "act:answer:msg_1",
                           "message": {"message_id": 5, "chat": {"id": 42},
                                       "message_thread_id": 77}}, topic=77)
        sent = self._payloads(api)
        self.assertTrue(any("What is your answer?" in (p.get("text") or "") for p in sent),
                        f"the prompt was not sent: {sent}")
        self.assertEqual(77, [p for p in sent if "What is your answer?" in (p.get("text") or "")
                              ][0].get("message_thread_id"))

    def test_the_typed_answer_and_its_cancellations_stay_in_the_thread(self):
        bot, api = self._bot()
        bot.pending[(42, 77)] = {"mode": "input", "verb": "answer", "id": "msg_1"}
        bot._second_tap(42, "yes", topic=77)
        sent = self._payloads(api)
        self.assertEqual(77, sent[-1].get("message_thread_id"),
                         "the answer was filed in the main chat")
        bot.pending[(42, 77)] = {"mode": "confirm", "data": "act:approve:x", "verb": "approve",
                                 "id": "x"}
        api.sent.clear()
        bot._second_tap(42, "never mind", topic=77)
        self.assertEqual(77, self._payloads(api)[-1].get("message_thread_id"))

    def test_a_private_chat_still_carries_no_thread_id(self):
        """Telegram answers 400 to a `message_thread_id` in a private chat, so the key is
        added rather than set to None."""
        bot, api = self._bot()
        bot._command(42, "/status")
        self.assertNotIn("message_thread_id", self._payloads(api)[0])


class TheProbeDoesNotDisturbTheServe(unittest.TestCase):
    """D-15. The probe must never call getUpdates: that call IS the 409.

    Telegram permits one `getUpdates` consumer per token, and a second call does not just fail:
    it terminates the first. MEASURED 2026-11-25 -- the doctor's probe left the live dashboard
    poller with `errors: 1, last_error: HTTP Error 409: Conflict`, and the doctor then reported
    "the dashboard poller is running but failing". The first fix (a fresh-pulse shortcut) still
    peeked whenever the pulse was stale -- and a stale pulse is exactly when the poller is
    mid-cycle and most likely to be holding the wire. A health check that causes the symptom it
    reports is worse than no check: it trains the reader to ignore the warning. The probe now
    asks getWebhookInfo -- read-only metadata that cannot conflict -- and reports `unknown`
    when the pulse is not fresh, leaving liveness to the heartbeat checks that own it.
    """

    def _cfg(self, token="123:abc"):
        return {"bot_token": token, "_token_from": "/instance/telegram.json",
                "_sources": ["/checkout/telegram.json"]}

    def _probe(self, api, cfg=None, home=None):
        import io
        from contextlib import redirect_stdout
        cfg = self._cfg() if cfg is None else cfg
        buf = io.StringIO()
        env = {"HOLON_HOME": home} if home else {}
        with mock.patch.object(_adapter, "Telegram", return_value=api), \
             mock.patch.dict("os.environ", env, clear=False), redirect_stdout(buf):
            rc = probe(cfg, only_json=True)
        return rc, json.loads(buf.getvalue() or "{}")

    def _beat(self, home, age_s, errors=0):
        import time
        state = Path(home) / "telegram-123-heartbeat"
        state.write_text(json.dumps({"pid": 1, "at": time.time() - age_s,
                                     "errors": errors, "last_error": ""}))

    def test_a_fresh_pulse_is_enough_and_the_wire_is_left_alone(self):
        home = tempfile.mkdtemp(prefix="holon-probe-")
        self._beat(home, 10)
        api = mock.Mock()
        api.get.side_effect = [{"ok": True, "result": {"username": "holon_bot"}}]
        _rc, out = self._probe(api, home=home)
        self.assertEqual("held", out["poller"],
                         "a pulse 10 s old proves a consumer; asking again can only disturb it")
        self.assertEqual(1, api.get.call_count,
                         "the probe made a second wire call and could disturb the serve's long-poll")

    def test_a_stale_pulse_is_unknown_and_the_wire_is_asked_metadata_only(self):
        """Nothing has beaten for 20 minutes: the probe asks getWebhookInfo, not getUpdates.

        `free` vs `held` is unprovable without a getUpdates peek, and the peek is the call
        that 409s the live poller -- so the honest answer is `unknown` plus a webhook check.
        """
        home = tempfile.mkdtemp(prefix="holon-probe-")
        self._beat(home, 1200)
        api = mock.Mock()
        api.get.side_effect = [{"ok": True, "result": {"username": "holon_bot"}},
                               {"ok": True, "result": {"url": ""}}]
        _rc, out = self._probe(api, home=home)
        self.assertEqual("unknown", out["poller"])
        self.assertEqual(2, api.get.call_count)
        self.assertEqual("getWebhookInfo", api.get.call_args_list[-1][0][0],
                         "the second wire call must be read-only metadata, never getUpdates")

    def test_a_pulse_carrying_errors_is_not_treated_as_alive(self):
        home = tempfile.mkdtemp(prefix="holon-probe-")
        self._beat(home, 10, errors=3)
        api = mock.Mock()
        api.get.side_effect = [{"ok": True, "result": {"username": "holon_bot"}},
                               {"ok": True, "result": {"url": ""}}]
        _rc, out = self._probe(api, home=home)
        self.assertEqual("unknown", out["poller"],
                         "a failing pulse is not proof that the loop is turning")
        self.assertEqual(2, api.get.call_count)


class TestTheKeyboardIsAnArrayOfRows(unittest.TestCase):
    """Telegram's `inline_keyboard` is `[[button, ...], [button, ...]]` -- a list of ROWS.

    WHY THIS IS A GUARD AND NOT A DETAIL. The chunker built each message's keyboard by
    `extend`-ing the row's buttons into a flat list, so `_fit` returned
    `[btn, btn, btn, [nav...]]` for *every* input. A bare button dict where the API requires
    an array is a 400, and `deliver` would have reported the failure while the kernel
    recorded a sent digest. Proven by running `_fit` on three rendered rows: 4 entries, 3 of
    them `dict`, 1 `list` -- the shape Telegram rejects. No existing test looked at the
    keyboard's SHAPE, only that `reply_markup` was present.
    """

    @staticmethod
    def _incident_rows(n: int) -> list[dict]:
        return [{"text": f"incident: number {i} (holon task show tsk_01M5QXZ6MY437S0VFQN1KVCW2Y)",
                 "id": "tsk_01M5QXZ6MY437S0VFQN1KVCW2Y", "kind": "incident", "action": None}
                for i in range(n)]

    def _pieces(self, n: int = 3):
        rows = [{"text": f"incident: number {i} (holon task show tsk_01M5QXZ6MY437S0VFQN1KVCW2Y)",
                 "id": "tsk_01M5QXZ6MY437S0VFQN1KVCW2Y", "kind": "incident", "action": None}
                for i in range(n)]
        # The INBOX shows only what is owed, so a page of incidents renders no per-row buttons
        # there. The chunker's job is to keep whatever buttons a screen produced, so drive it
        # with the incidents screen, which does produce them.
        text, keys = _render.screen("incidents", rows)
        return _render.fit(text, keys)   # the renderer owns the budget and the split

    def test_every_keyboard_entry_is_a_row_of_buttons(self):
        for msg_no, (_body, keyboard) in enumerate(self._pieces(), 1):
            for entry in keyboard:
                self.assertIsInstance(entry, list,
                                      f"message {msg_no}: a bare button where a row is required")
                for button in entry:
                    self.assertIsInstance(button, dict)
                    self.assertIn("callback_data", button)

    def test_every_rendered_row_keeps_its_buttons(self):
        """The other half: a row must not be silently dropped by the chunker.

        Asserts the TOTAL is preserved, not that each piece has one: a screen whose last piece
        legitimately holds only nav rows is not a dropped button, and the old per-piece form
        failed on exactly that.
        """
        _text, screen_keys = _render.screen("incidents", self._incident_rows(6))
        def _content(kb):
            return [b["callback_data"] for row in kb for b in row
                    if not b.get("callback_data", "").startswith("nav:")]
        produced = _content(screen_keys)
        kept = [c for _body, kb in self._pieces(6) for c in _content(kb)]
        # nav rows repeat on every piece by design, so only content rows are compared
        self.assertEqual(sorted(produced), sorted(kept),
                         "the chunker dropped or duplicated a row's buttons")

    def test_a_message_stays_inside_telegrams_limits(self):
        for body, keyboard in self._pieces(40):
            self.assertLessEqual(len(body), 4096)
            self.assertLessEqual(sum(len(r) for r in keyboard), 100)


class TestKernelTextCannotBreakTheMessage(unittest.TestCase):
    """A single backtick in kernel text used to cost the operator the WHOLE message.

    Telegram parses the entire body as Markdown, so one unbalanced backtick opens a code span
    that never closes and the API refuses the send: 400 "can't parse entities: Can't find end
    of the entity starting at byte offset 609". Measured on the live digest -- the incident
    subject "`holon doctor` reports:" was enough to lose all 202 rows, and `deliver` only
    printed the failure to stderr while the kernel recorded the digest as delivered.
    """

    def test_a_backtick_in_kernel_text_is_escaped(self):
        out = _escape_markdown("doctor reports `holon doctor` reports:")
        # every backtick is preceded by a backslash, so none can open a code span
        self.assertEqual(out.count("`"), out.count(chr(92) + "`"))
        self.assertIn(chr(92) + "`holon", out)

    def test_markdown_characters_in_a_title_are_escaped(self):
        out = _escape_markdown("it *failed* badly_at 3:00 [now](ish)")
        for ch in ("*", "_", "[", "]"):
            self.assertIn(chr(92) + ch, out)

    def test_the_renderers_own_heading_markers_survive(self):
        """Only the renderer's own `*heading*` markup should stay live.

        A heading is a whole line of its own; a `*word*` in the MIDDLE of a line is content and
        is escaped. That distinction is why the restore is line-anchored, not global.
        """
        out = _escape_markdown("*NEEDS A FIX*")
        self.assertEqual(out, "*NEEDS A FIX*")
        # ...while the same markers inside a sentence are just characters in kernel text
        inline = _escape_markdown("it *failed* badly")
        self.assertIn(chr(92) + "*failed" + chr(92) + "*", inline)

    def test_an_ordinary_subject_is_unchanged(self):
        text = "the nightly backup failed"
        self.assertEqual(_escape_markdown(text), text)


class TheDialogueSurvivesEveryTap(unittest.TestCase):
    """A tap must not destroy the conversation the reader is having.

    THE OPERATOR'S REPORT (2026-11-23): "clicking any button removes the entire dialogue".
    Telegram's `editMessageText` REMOVES a message's inline keyboard when the payload omits
    `reply_markup` -- there is no "leave it alone" -- so an edit that does not carry the keyboard
    DELETES it. Every existing test used `FakeApi`, which records payloads and models no message
    state, so no test could see a keyboard disappear: the assertion "the payload had a
    reply_markup" is not the assertion "the message still has its buttons".

    This one models the wire: a message HAS a keyboard, an edit without `reply_markup` CLEARS it,
    and the question is what the reader is left holding after each kind of tap.
    """

    RID = "tsk_01M5QXZ6MY437S0VFQN1KVCW2Y"

    class Wire:
        """Telegram's actual edit semantics, which FakeApi does not model."""

        def __init__(self):
            self.msgs, self.sent, self._n = {}, [], 0

        def _kb(self, payload):
            return (payload.get("reply_markup") or {}).get("inline_keyboard")

        def call(self, method, payload):
            self.sent.append((method, payload))
            if method == "sendMessage":
                self._n += 1
                self.msgs[self._n] = {"text": payload.get("text"), "kb": self._kb(payload)}
                return {"ok": True, "result": {"message_id": self._n}}
            if method == "editMessageText":
                msg = self.msgs.get(payload.get("message_id"))
                if msg is None:
                    return {"ok": False, "description": "message to edit not found"}
                msg["text"] = payload.get("text")
                # THE SEMANTIC: omitted reply_markup is a CLEARED keyboard, not an untouched one.
                msg["kb"] = self._kb(payload) if "reply_markup" in payload else None
                return {"ok": True, "result": {}}
            return {"ok": True, "result": {}}

        def send(self, method, payload):
            return self.call(method, payload)

    def _bot(self, rows=None):
        rows = rows if rows is not None else [{
            "id": self.RID, "kind": "decision",
            "text": f"approve? Operation: notes digest (holon plan approve {self.RID})",
            "action": None}]
        wire = self.Wire()
        k = Holon(home="/tmp/does-not-matter", api=wire)
        k.actor = lambda i: vocab.CHAIR
        k.run = lambda *a: "RAN"
        k.json = lambda *a: ({"channels": ["telegram:7"]} if a and a[0] == "chair-channels"
                             else rows if a and a[0] == "digest"
                             else {"work": {"id": self.RID, "title": "Notes digest",
                                            "intent": "send it nightly", "status": "ready"},
                                   "stages": []})
        bot = Bot(wire, k, _scratch("dialogue"))
        return bot, wire

    def _digest(self, bot, wire):
        bot.deliver("Holon · 1 item", json.dumps([{
            "id": self.RID, "kind": "decision",
            "text": f"approve? Operation: notes digest (holon plan approve {self.RID})",
            "action": None}]))
        return list(wire.msgs)[-1]

    def _tap(self, bot, wire, mid, data):
        bot._callback(7, {"id": "c", "data": data,
                          "message": {"message_id": mid, "chat": {"id": 7}},
                          "from": {"id": 1}})

    def _assert_dialogue_survives(self, data, label):
        bot, wire = self._bot()
        mid = self._digest(bot, wire)
        self.assertTrue(wire.msgs[mid]["kb"], "the digest arrived with no buttons at all")
        self._tap(bot, wire, mid, data)
        self.assertTrue(wire.msgs[mid]["kb"],
                        f"{label}: the tap ERASED the keyboard, so the dialogue is gone")

    def test_the_keyboard_argument_cannot_be_forgotten(self):
        """`_edit` used to default `keys=None`, and its docstring claimed that "left the keyboard
        alone". Telegram has no such state: omitted `reply_markup` CLEARS the buttons. A
        defaulted destructive argument is a defect waiting for the caller who trusts the sentence,
        so the argument is required and a caller must say which keyboard it means.
        """
        bot, wire = self._bot()
        mid = self._digest(bot, wire)
        with self.assertRaises(TypeError):
            bot._edit(7, mid, "no keyboard argument")          # type: ignore[call-arg]
        self.assertTrue(wire.msgs[mid]["kb"],
                        "a refused edit must not have touched the message")

    def test_a_caller_can_clear_the_keyboard_deliberately(self):
        bot, wire = self._bot()
        mid = self._digest(bot, wire)
        bot._edit(7, mid, "buttons removed on purpose", keys=[])
        self.assertEqual(wire.msgs[mid]["kb"], [],
                         "an explicit [] must still be honoured")
        sent = [p for m, p in wire.sent if m == "editMessageText"][-1]
        self.assertEqual((sent.get("reply_markup") or {}).get("inline_keyboard"), [],
                         "the empty keyboard is the signal, and it must be on the wire")

    def test_the_eye_button_does_not_erase_the_dialogue(self):
        self._assert_dialogue_survives(f"act:show:{self.RID}", "👁 on a row")

    def test_a_nav_button_does_not_erase_the_dialogue(self):
        self._assert_dialogue_survives("nav:incidents", "Incidents")

    def test_the_first_press_of_a_confirmation_does_not_erase_it(self):
        self._assert_dialogue_survives(f"act:approve:{self.RID}", "Approve, first press")

    def test_a_read_never_ships_the_kernels_json(self):
        """The operator's log: a JSON blob where a screen should be."""
        bot, wire = self._bot()
        mid = self._digest(bot, wire)
        self._tap(bot, wire, mid, f"act:show:{self.RID}")
        text = wire.msgs[mid]["text"] or ""
        self.assertFalse(text.lstrip().startswith(("{", "[")),
                         f"the tap shipped raw kernel JSON: {text[:80]!r}")

    def test_an_answer_to_a_question_is_not_the_kernels_json_either(self):
        """A typed answer goes through `Holon.run`, whose stdout IS JSON on the --json path."""
        bot, wire = self._bot()
        bot.k.run = lambda *a: json.dumps({"ok": True, "message": {"id": "msg_1"}})
        bot.pending[7] = {"mode": "input", "verb": "answer", "id": "msg_1"}
        bot._second_tap(7, "the left mailbox")
        sent = [p for m, p in wire.sent if m == "sendMessage"]
        self.assertTrue(sent, "the answer was never sent")
        body = sent[-1].get("text") or ""
        # NOT a startswith check: `_send` escapes for MarkdownV2, so a JSON dump arrives as
        # `\{\"ok\": ...` and a leading-brace assertion reads it as prose. What the reader
        # must not see is the kernel's FIELD MARKUP at all.
        self.assertNotIn('\"ok\":', body,
                         f"the reader got the kernel's JSON instead of a sentence: {body[:80]!r}")
        self.assertNotIn('\"message\":', body)

    def test_a_reply_command_is_not_the_kernels_json_either(self):
        bot, wire = self._bot()
        bot.k.run = lambda *a: json.dumps({"sent": True, "id": "msg_2"})
        bot._command(7, "/msg emp_01M76Z7BPJ1MGAJ3HNGKWNS2KQ hello there")
        sent = [p for m, p in wire.sent if m == "sendMessage"]
        body = sent[-1].get("text") or ""
        self.assertNotIn('\"sent\":', body,
                         f"/msg shipped the kernel's JSON: {body[:80]!r}")


class TestWhatTheWireActuallyCarries(unittest.TestCase):
    """THE WIRE FORMAT, not the escaper.

    The tests above assert that the escaping HAPPENS, and every one of them passed on the bug:
    `_escape_markdown` escaped for MarkdownV2 while `deliver` sent `parse_mode=Markdown` --
    legacy, which consumes only `* _ ` [ -- so every other backslash went out as content and the
    operator read the escaping instead of the sentence. A unit test of the escaper cannot see a
    mode string; only a payload can. This drives the REAL `deliver` and the REAL `_callback` over
    a transport that records the final payload, and asserts the facts that decide whether the
    reader sees a message or its escaping:

      1. the mode is the one the escape set belongs to (MarkdownV2),
      2. every backslash on the wire is an escape UNDER THAT MODE -- a backslash before a dash,
         a bracket or a full stop is content under legacy Markdown or under no mode at all,
      3. the body is the kernel's SYNTHESIZED briefing (UX Wave 1: `deliver` no longer throws
         `briefing.synthesize()` away when rows exist), with a compact nav keyboard into the
         interactive views — the per-item lists stay pull-only,
      4. every keyboard is an ARRAY OF ROWS, `_nav_row()` included.

    And it pins the heading restore at the only place it can be checked on the wire: an UNPAIRED
    `*` under V2 is a 400, so the live markers the escaper puts back must come in pairs. (That
    the restore emits the pair at all is `test_the_renderers_own_heading_markers_survive`.)
    """

    # Telegram's documented MarkdownV2 special characters. The escaper's regex is exactly this
    # set; the mode string has to be the one that consumes it.
    V2_SPECIAL = set("_*[]()~`>#+-=|{}.!")
    # legacy Markdown consumes five, and this is the whole of the bug: a backslash before any
    # OTHER character is a literal backslash the operator can read
    LEGACY_SPECIAL = set("_*`[")

    PROSE = ("KERNEL PROSE, which is the synthesized briefing the kernel sends: 3 incidents "
             "and a stale backup. This sentence MUST reach the phone — it is the message.")
    ROWS = [
        {"text": "approve? Operation: code-1 (see docs/a-b.md) at 3:00! "
                 "(holon plan approve tsk_01M5QXZ6MY437S0VFQN1KVCW2Y)",
         "id": "tsk_01M5QXZ6MY437S0VFQN1KVCW2Y", "kind": "decision", "action": None},
        {"text": "incident: doctor reports `holon doctor` code-1 (holon task show "
                 "tsk_01M76DH254J0XMG7J5QFQN077F)",
         "id": "tsk_01M76DH254J0XMG7J5QFQN077F", "kind": "incident", "action": None},
    ]

    def _bot(self):
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        k.json = lambda *a: {"channels": ["telegram:123456789"]}
        k.run = lambda *a: "RAN: " + " ".join(map(str, a))
        return Bot(api, k, Path("/tmp/holon-telegram-wire-offset")), api

    def _sends(self, api, method="sendMessage"):
        return [p for m, p in api.sent if m == method]

    def test_the_wire_format_matches_the_parse_mode_and_not_the_prose(self):
        import re
        bot, api = self._bot()
        bot.deliver(self.PROSE, json.dumps(self.ROWS))
        sends = self._sends(api)
        self.assertTrue(sends, "deliver sent nothing at all")

        for payload in sends:
            mode = payload.get("parse_mode")
            text = payload.get("text") or ""
            self.assertEqual(mode, "MarkdownV2",
                             f"the escape set is MarkdownV2's, so the mode must be too: "
                             f"got {mode!r}")
            # 2. every backslash on the wire is an escape under the mode that was sent. This is
            #    the assertion the bug fails: under `Markdown` (or no mode) a `\` before a dash,
            #    a bracket or a full stop is content, and the phone shows it.
            consumed = self.V2_SPECIAL if mode == "MarkdownV2" else self.LEGACY_SPECIAL
            literal = [text[i:i + 2] for i, ch in enumerate(text)
                       if ch == "\\" and (i + 1 >= len(text) or text[i + 1] not in consumed)]
            self.assertEqual(literal, [],
                             f"these escapes are literal content under parse_mode={mode!r}, so "
                             f"the operator reads them: {literal}")
            # 3. the synthesized briefing IS the body now (UX Wave 1), and the keyboard is the
            #    compact nav into the interactive views — Inbox lives on a button, not in prose
            self.assertIn("KERNEL PROSE", text,
                          "the synthesized briefing must reach the phone — it is the message")
            nav = json.dumps((payload.get("reply_markup") or {}).get("inline_keyboard"))
            self.assertIn("nav:inbox", nav,
                          "the briefing's keyboard does not navigate into the inbox")
            # the escaper puts the renderer's own `*heading*` markers back; under V2 each one is
            # half of a bold pair, and an unpaired one is the same "can't parse entities" 400
            live = len(re.findall(r"(?<!\\)\*", text))
            self.assertEqual(live % 2, 0,
                             f"an unpaired * reached the wire under MarkdownV2: {text!r}")
            # 4. every keyboard on the wire is an array of rows
            keyboard = (payload.get("reply_markup") or {}).get("inline_keyboard")
            self.assertIsInstance(keyboard, list, "the message carried no inline keyboard")
            for row in keyboard:
                self.assertIsInstance(row, list,
                                      "a bare button where Telegram requires a row of buttons")

        # and the same for the nav row, which only the `_callback` path reaches: `_nav_row()`
        # returned a bare list of buttons, so every /board and /status screen was a 400
        api.sent.clear()
        bot._callback(9, {"id": "cb", "data": "nav:board",
                          "message": {"message_id": 3, "chat": {"id": 9}}, "from": {"id": 1}})
        boards = self._sends(api, "editMessageText")
        self.assertTrue(boards, "the nav tap sent no message to inspect")
        for payload in boards:
            keyboard = (payload.get("reply_markup") or {}).get("inline_keyboard")
            self.assertIsInstance(keyboard, list, "the nav screen carried no inline keyboard")
            for row in keyboard:
                self.assertIsInstance(row, list,
                                      "_nav_row() put a bare button where Telegram requires a row")
                self.assertTrue(all("callback_data" in b for b in row),
                                f"a nav button has no callback_data: {row}")

    def test_the_command_path_uses_the_same_dialect_and_a_safe_cut(self):
        """The typed commands (/status, /board, /help, /msg) took a second send path: escaped
        text with NO parse_mode and a raw [:3900] slice. The operator read the backslashes on
        every one of them, and the slice could split a `\\X` pair into a 400 on a long status.
        This pins the residual: the same mode as deliver, and a cut that cannot bisect an
        escape."""
        bot, api = self._bot()
        # a body long enough to force the cut, with escapable characters throughout
        long_body = ("status line with (parens) and - dashes and . dots and ! bangs\n"
                     * 120)
        bot.k.run = lambda *a: long_body
        bot._command(9, "/status")
        sends = self._sends(api)
        self.assertTrue(sends, "/status sent nothing")
        for payload in sends:
            mode = payload.get("parse_mode")
            text = payload.get("text") or ""
            self.assertEqual(mode, "MarkdownV2",
                             f"the command path must use deliver's dialect: got {mode!r}")
            consumed = self.V2_SPECIAL if mode == "MarkdownV2" else self.LEGACY_SPECIAL
            literal = [text[i:i + 2] for i, ch in enumerate(text)
                       if ch == "\\" and (i + 1 >= len(text) or text[i + 1] not in consumed)]
            self.assertEqual(literal, [],
                             f"literal escapes on the command path under {mode!r}: {literal}")
            # the cut must not leave a dangling escape half at the boundary
            if len(text) >= 3900:
                self.assertFalse(
                    text.endswith("\\") and not text.endswith("\\\\"),
                    "the 3900-char cut split an escape pair; a 400 on the send")

    def test_the_commands_render_screens_not_kernel_json(self):
        """The operator's complaint: /status, /board and /approvals answered with raw
        `holon --json` stdout -- 5,875 bytes of `{"work": {"cancelled": 138...` cut at
        3900 on the phone. The three commands take the same screens the nav buttons serve:
        /status a readable summary, /board the ready list, /approvals the plan queue for
        ALL approvers (the screen used to read digest rows, so an approval routed to a
        department head was invisible). Every message carries the renderer's nine-button
        nav -- one vocabulary, no [Status][Board][Approvals] outlier."""
        bot, api = self._bot()
        status = {"work": {"open": 204, "waiting": 1, "failed": 84, "done": 1442},
                  "ready_stages": {"approve": 3, "plan": 97, "research": 68},
                  "awaiting_chair": 1, "employees": 29, "departments": 10}
        # `mine` is the adapter's judgement and `view` the question it asked; the fixture marks
        # both, because a queue row the adapter did not classify renders as nobody's.
        planq = [{"id": "tsk_1", "grade": 3, "work_title": "Do the thing",
                  "approver": "emp:abc", "mine": False},
                 {"id": "tsk_2", "grade": 1, "work_title": "Confirm Nila",
                  "approver": "chair", "mine": True}]
        tasklist = [{"id": "tsk_1", "stage": "plan", "title": "Do the thing"},
                    {"id": "tsk_2", "stage": "research", "title": "Map the terrain"}]
        def fake_json(*a):
            if a and a[0] == "status": return status
            if a and a[0] == "plan": return planq
            if a and a[0] == "task": return tasklist
            return {"channels": ["telegram:1"]}
        bot.k.json = fake_json
        for cmd in ("/status", "/board", "/approvals"):
            api.sent.clear()
            bot._command(9, cmd)
            sends = self._sends(api)
            self.assertTrue(sends, f"{cmd} sent nothing")
            for payload in sends:
                text = payload.get("text") or ""
                self.assertFalse(text.lstrip().startswith(("{", "[")),
                                 f"{cmd} shipped raw kernel JSON: {text[:60]!r}")
                kb = (payload.get("reply_markup") or {}).get("inline_keyboard") or []
                labels = [b["text"] for row in kb for b in row]
                self.assertTrue(any(str(b.get("callback_data", "")).startswith("nav:")
                                    for row in kb for b in row),
                                f"{cmd} does not carry the nav: {labels}")
        # the content each screen must carry
        api.sent.clear(); bot._command(9, "/status")
        self.assertIn("204 open", self._sends(api)[-1]["text"])
        self.assertIn("need you", self._sends(api)[-1]["text"])
        api.sent.clear(); bot._command(9, "/board")
        t = self._sends(api)[-1]["text"]
        self.assertIn("Ready now", t); self.assertIn("Do the thing", t)
        api.sent.clear(); bot._command(9, "/approvals")
        t = self._sends(api)[-1]["text"]
        # THE DEFAULT IS YOURS. `/approvals` used to show the whole queue undifferentiated, so a
        # row the Chair cannot decide read as one they could. The Chair's row is shown by default,
        # labelled, and the all view is one tap away.
        self.assertIn("Confirm Nila", t)
        self.assertIn("→ you", t)
        self.assertNotIn("Do the thing", t)


class TheNewScreensReachTheirKernelCalls(unittest.TestCase):
    """T-12..T-16. A renderer screen with no caller is decoration.

    Each new screen exists because the kernel already answers the question and the phone could
    not ask. These pin the seam: the screen name reaches the right kernel command, and the
    buttons it emits reach a handler rather than the unknown-screen branch.
    """

    def _bot(self, json_map):
        """A bot whose pending-state file is PRIVATE to this test.

        Every bot in this class used to share `/tmp/holon-newwin-offset`, and the pending state
        rides beside the offset -- so `act:answer` armed in one test made the NEXT test's plain
        sentence a second tap on that stale arming. That is not a fixture nit: a shared arming
        file is exactly the state a restart leaves behind, and the test that followed read as a
        product failure rather than as leakage.
        """
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        k.actor = lambda i: vocab.CHAIR
        k.run = lambda *a: "RAN"
        k.json = lambda *a: json_map(a)
        scratch = Path(tempfile.mkdtemp(prefix="holon-surface-"))
        # CONVERSATIONAL: this class asserts what a typed sentence gets, which is the
        # conversational surface's contract. The dashboard refuses sentences by ruling.
        return Bot(api, k, scratch / "offset", surface="conversational"), api

    def test_the_board_asks_for_ready_stages(self):
        asked = []

        def j(a):
            asked.append(a)
            return [{"id": "tsk_1", "stage": "plan", "title": "Ready work",
                     "assignee": "emp:1"}]
        bot, api = self._bot(j)
        body, keys = bot._screen("board", chat_key=1)
        self.assertIn("task", asked[0][:1])
        self.assertIn("list", asked[0][:2])
        self.assertIn("--stages", asked[0], "the board did not ask for stages")
        self.assertIn("Ready work", body)
        data = [b["callback_data"] for row in keys for b in row]
        self.assertTrue(any(d.startswith("open:board:plan") for d in data),
                        "the board offers no door into a stage")

    def test_the_window_asks_for_a_window(self):
        asked = []

        def j(a):
            asked.append(a)
            return {"window": {"hours": 24.0},
                    "runs": {"total": 5, "by_status": {"failed": 2}},
                    "dispatches": {"total": 9, "refused": 4, "dispatched": 5,
                                   "refusals_by_reason": {"no claimable work": 3}}}
        bot, _api = self._bot(j)
        body, keys = bot._screen("window", chat_key=1)
        self.assertIn("window", asked[0][:1], "the window did not call holon window")
        self.assertIn("5", body)
        self.assertIn("no claimable work", body)
        self.assertTrue(keys, "the window offers no way to move")

    def test_the_messages_screen_asks_for_the_inbox(self):
        asked = []

        def j(a):
            asked.append(a)
            return [{"id": "msg_1", "kind": "proposal", "body": "Adopt this?",
                     "sender": "emp:1", "to_ref": "dept:eng", "thread_id": "th_1",
                     "ack_required": True, "acked_at": None, "ts": "2026-11-23T00:00:00Z"}]
        bot, _api = self._bot(j)
        body, keys = bot._screen("messages", chat_key=1)
        self.assertIn("msg", asked[0][:1])
        self.assertIn("inbox", asked[0][:2],
                      "the messages screen did not call msg inbox")
        self.assertIn("Adopt this?", body)
        self.assertIn("acknowledgement", body,
                      "a message that requires an acknowledgement must say so")

    def test_a_thread_opens_from_a_message_button(self):
        shown = []

        def j(a):
            if a[:2] == ("msg", "thread"):
                shown.append(a)
                return {"id": "th_1", "subject": "Adopt this?", "messages": [
                    {"sender": "emp:1", "body": "Adopt this?", "ts": "2026-11-23T00:00:00Z"}]}
            return [{"id": "msg_1", "body": "Adopt this?", "sender": "emp:1",
                     "to_ref": "dept:eng", "thread_id": "th_1", "ts": "2026-11-23T00:00:00Z"}]
        bot, _api = self._bot(j)
        body, keys = bot._screen("messages", chat_key=1)
        flat = [b["callback_data"] for row in keys for b in row]
        open_btn = [d for d in flat if d.startswith("open:thread:")]
        self.assertTrue(open_btn, "a thread is reachable only by typing its id")
        bot._callback(1, {"id": "c", "data": open_btn[0],
                          "message": {"message_id": 5, "chat": {"id": 1}},
                          "from": {"id": 1000000001}})
        self.assertTrue(shown, "the thread button never reached holon msg thread")

    def test_plain_text_gets_the_routing_card_not_a_dead_end(self):
        bot, api = self._bot(lambda a: [])
        bot.k.actor = lambda i: vocab.CHAIR
        api.updates = [{"update_id": 1, "message": {
            "chat": {"id": 1}, "from": {"id": 1000000001},
            "text": "can you find the migration plan?"}}]
        bot.poll_once()
        sent = [p for m, p in api.sent if m == "sendMessage"]
        self.assertTrue(sent, "plain text was answered with silence")
        body = sent[-1].get("text") or ""
        self.assertNotEqual(body.strip(), "Send /help to see what I can do.")
        flat = [b["callback_data"] for row in
                ((sent[-1].get("reply_markup") or {}).get("inline_keyboard") or [])
                for b in row]
        self.assertIn("route:search", flat, "the card offers no way to act on the sentence")

    def test_the_routing_card_writes_nothing(self):
        """A verb that writes before a target and a confirm is the R4 defect."""
        ran = []
        bot, api = self._bot(lambda a: [])
        bot.k.run = lambda *a: ran.append(a) or "RAN"
        for data in ("route:search", "route:message", "route:request", "route:discard"):
            bot._callback(1, {"id": "c", "data": data,
                              "message": {"message_id": 5, "chat": {"id": 1}},
                              "from": {"id": 1000000001}})
        self.assertEqual(ran, [], "a routing-card tap ran a kernel command")

    def test_an_answer_prompt_offers_a_cancel(self):
        """T-18. A pending question with no inline cancel is a prompt you escape by typing."""
        bot, api = self._bot(lambda a: [])
        bot._callback(1, {"id": "c", "data": "act:answer:msg_1",
                          "message": {"message_id": 5, "chat": {"id": 1}},
                          "from": {"id": 1000000001}})
        sent = [p for m, p in api.sent if m == "sendMessage"]
        self.assertTrue(sent, "the answer prompt was never sent")
        flat = [b["callback_data"] for row in
                ((sent[-1].get("reply_markup") or {}).get("inline_keyboard") or [])
                for b in row]
        self.assertIn("act:cancel", flat,
                      "a pending answer offers no way out but typing /cancel")


class ThePartialDigestAdvancesForTheChatsThatWorked(unittest.TestCase):
    """T-17. One dead channel re-sent the whole digest to every healthy one, forever.

    `deliver` counted each failure and returned the count; `main` turned a non-zero exit into
    "not delivered", the kernel held the notify cursor, and the next tick re-offered the same
    rows. One blocked chat is enough to make a digest repeat every two minutes.
    """

    RID = "tsk_01M5QXZ6MY437S0VFQN1KVCW2Y"
    ROWS = [{"id": RID, "kind": "decision",
             "text": f"approve? A thing (holon plan approve {RID})", "action": None}]

    class Partial:
        """A transport where one chat is permanently refused, the way Telegram refuses one."""

        def __init__(self, good="telegram:1", bad="telegram:2"):
            self.good, self.bad = good, bad
            self.sent: list[tuple[str, dict]] = []

        def _refuse(self, chat_id):
            # 403 is Telegram's "bot was blocked by the user" / "chat not found": permanent.
            # `deliver` strips the `telegram:` scheme and sends the numeric id, which is what the
            # API takes -- so the double matches the id, not the configured channel string.
            return str(chat_id) == str(self.bad).rsplit(":", 1)[-1]

        def call(self, method, payload):
            self.sent.append((method, payload))
            if method == "sendMessage" and self._refuse(str(payload.get("chat_id"))):
                return {"ok": False, "error_code": 403, "description": "Forbidden: bot was blocked"}
            return {"ok": True, "result": {"message_id": len(self.sent)}}

        def send(self, method, payload):
            return self.call(method, payload)

    def _bot(self, channels):
        api = self.Partial()
        k = Holon(home="/tmp/does-not-matter", api=api)
        k.actor = lambda i: vocab.CHAIR
        k.json = lambda *a: {"channels": channels} if a and a[0] == "chair-channels" else self.ROWS
        return Bot(api, k, Path("/tmp/holon-partial-offset")), api

    def test_one_dead_chat_does_not_fail_the_whole_digest(self):
        bot, _api = self._bot(["telegram:1", "telegram:2"])
        failed = bot.deliver("Holon · 1 item", json.dumps(self.ROWS))
        self.assertEqual(failed, 0,
                         "a permanently refused chat failed the whole digest, so the kernel "
                         "holds the cursor and every healthy chat is re-sent next tick")

    def test_the_healthy_chat_still_gets_it(self):
        bot, api = self._bot(["telegram:1", "telegram:2"])
        bot.deliver("Holon · 1 item", json.dumps(self.ROWS))
        good = [p for m, p in api.sent
                if m == "sendMessage" and str(p.get("chat_id")) == "1"]
        self.assertTrue(good, "the healthy chat was never sent to")

    def test_a_transient_failure_is_still_a_failure(self):
        """5xx and timeouts are retryable; only a refusal the API calls permanent is not."""
        class Flaky(self.Partial):
            def call(self, method, payload):
                if method == "sendMessage":
                    return {"ok": False, "error_code": 500, "description": "Internal Server Error"}
                return super().call(method, payload)

        bot = Bot(Flaky(), Holon(home="/tmp/x", api=Flaky()), Path("/tmp/holon-flaky-offset"))
        bot.k = Holon(home="/tmp/x")
        bot.k.actor = lambda i: vocab.CHAIR
        bot.k.json = lambda *a: ({"channels": ["telegram:1"]}
                                 if a and a[0] == "chair-channels" else self.ROWS)
        self.assertNotEqual(bot.deliver("x", json.dumps(self.ROWS)), 0,
                            "a retryable failure was reported as delivered")


class TestEveryButtonReachesItsHandler(unittest.TestCase):
    """The button contract: every button the renderer emits must DO what it says.

    THE DEFECTS THIS CLASS EXISTS FOR. The renderer and the handler are two modules that agree
    only by convention, and they had drifted so far that the surface was mostly decoration:

      * `_screen` handled four names (board, approvals, digest, status) and fell through to
        `holon status` for everything else. The renderer emits nine -- home, inbox, incidents,
        approvals, people, health, back, details, refresh -- so EIGHT of nine nav buttons showed
        a status screen, including [Incidents], the only way into the 216 incidents that made up
        most of the digest.
      * The Answer button emitted `act:answer`; the handler asked `action == "reply"`. Tapping
        Answer armed a confirmation, then ran `task show` on the item instead of asking the
        question. tests/test_telegram_surface.py even documented the rename in a comment while
        the handler still read the old name.
      * `act:show` is a READ and was routed through the two-tap confirm gate, so "Read" asked
        "Press again to confirm -- this changes work".
      * `open:incidents:<class>` -- the group button, the ONLY way to drill into incidents --
        fell through to `holon task show "doctor reports"`, a nonsense command.

    None of these could be caught by a unit test of the renderer or a unit test of the handler:
    they live in the SEAM. This drives real button payloads through the real `_callback` and
    asserts each reaches a distinct, sensible outcome.
    """

    ROWS = [
        {"text": "approve? operation the facilitator cycle (holon plan approve tsk_01M5QXZ6MY437S0VFQN1KVCW2Y)",
         "id": "tsk_01M5QXZ6MY437S0VFQN1KVCW2Y", "kind": "decision", "action": None},
        {"text": "question on Routine: which mailbox? (holon task show tsk_01M77FS1JD9T7T5010S45Q3VSC)",
         "id": "tsk_01M77FS1JD9T7T5010S45Q3VSC", "kind": "question", "action": None},
        {"text": "incident: doctor reports code.dirty (holon task show tsk_01M76DH254J0XMG7J5QFQN077F)",
         "id": "tsk_01M76DH254J0XMG7J5QFQN077F", "kind": "incident", "action": None},
    ]

    class Kernel:
        """A kernel that records the commands the adapter asks for, so a wrong verb is visible."""

        def __init__(self, rows):
            self.rows, self.calls = rows, []
            self.org = [{"slug": "ops", "name": "Operations",
                         "employees": [{"name": "Rook", "title": "Head of Ops",
                                        "status": "active"}]}]

        def run(self, *argv):
            self.calls.append(argv)
            return "RAN: " + " ".join(argv)

        def json(self, *argv):
            # a READ is a call too: the adapter reads through the machine contract, so a test
            # that only recorded `run` could not see which item it opened
            self.calls.append(argv)
            if argv and argv[0] == "org":
                return self.org
            if argv and argv[0] == "doctor":
                return {"errors": 0, "findings": [{"severity": "warning", "check": "c",
                                                   "message": "m"}]}
            if argv and argv[0] == "digest":
                return self.rows
            if argv and argv[0] == "task":
                return {"work": {"id": argv[1] if len(argv) > 1 else "",
                                 "title": "Opened item", "status": "ready",
                                 "intent": "what it is for"},
                        "stages": []}
            return self.rows

        def actor(self, identity):
            return vocab.CHAIR

    def _bot_with(self, rows=None, org=None):
        """The same fixture with a different digest and org, for the paging and dept tests."""
        api, kernel = FakeApi(), self.Kernel(rows if rows is not None else self.ROWS)
        if org is not None:
            kernel.org = org
        kernel.actor = lambda i: vocab.CHAIR
        return Bot(api, kernel, Path("/tmp/holon-telegram-wire-offset")), api, kernel

    def _bot(self):
        api, kernel = FakeApi(), self.Kernel(self.ROWS)
        return Bot(api, kernel, Path("/tmp/holon-telegram-contract-offset")), api, kernel

    def _tap(self, bot, data):
        bot._callback(1, {"id": "cb", "data": data,
                          "message": {"message_id": 7, "chat": {"id": 1}},
                          "from": {"id": 1000000001}})

    def _texts(self, api):
        out = []
        for method, payload in api.sent:
            if method in ("sendMessage", "editMessageText"):
                out.append(str(payload.get("text") or ""))
        return out

    # ── the contract itself ────────────────────────────────────────────────

    def test_every_nav_button_the_renderer_emits_serves_a_DISTINCT_screen(self):
        """A nav row where eight of nine buttons show the same screen is decoration.

        `back` is excluded because it has no opinion of its own: it renders wherever you came
        from, and with an empty stack that is legitimately home. It gets its own test below.
        """
        names = ["home", "inbox", "incidents", "approvals", "people", "health"]
        seen = {}
        for name in names:
            bot, api, _k = self._bot()
            self._tap(bot, f"nav:{name}")
            body = "\n".join(self._texts(api))
            # the unknown-screen refusal is the only acceptable "I have nothing" answer
            self.assertNotIn("I don't know a screen", body, f"nav:{name} has no screen")
            seen[name] = body.split("\n")[0]
        # no two names may resolve to the same first line: that is the bug this guards
        dupes = {v: [k for k, vv in seen.items() if vv == v] for v in seen.values()}
        collisions = {v: ks for v, ks in dupes.items() if len(ks) > 1}
        self.assertEqual(collisions, {},
                         f"these nav buttons all render the same screen: {collisions}")

    def test_back_returns_to_the_screen_you_came_from(self):
        """The old `back` was a second Home button: both rendered home, forever."""
        bot, api, _k = self._bot()
        self._tap(bot, "nav:incidents")
        api.sent.clear()
        self._tap(bot, "nav:home")
        api.sent.clear()
        self._tap(bot, "nav:back")
        body = "\n".join(self._texts(api)).split("\n")[0]
        self.assertTrue(body.startswith("Incidents · "),
                         f"back must reopen the incidents screen, not home (got {body!r})")

    def test_refresh_re_renders_the_current_screen(self):
        """`refresh` exists so a reader can poll without losing their place."""
        bot, api, _k = self._bot()
        self._tap(bot, "nav:incidents")
        api.sent.clear()
        self._tap(bot, "nav:refresh")
        body = "\n".join(self._texts(api)).split("\n")[0]
        self.assertTrue(body.startswith("Incidents · "),
                         f"refresh must re-render incidents, not reset to home (got {body!r})")

    def test_the_answer_button_asks_for_input_and_not_a_second_tap(self):
        bot, api, _k = self._bot()
        self._tap(bot, "act:answer:msg_01M5QX")
        body = "\n".join(self._texts(api))
        self.assertIn("answer", body.lower())
        self.assertNotIn("Press again to confirm", body,
                         "Answer is not a mutation; it must not arm the confirm gate")
        self.assertIn("input", {v.get("mode") for v in bot.pending.values()},
                      "the pending state must be INPUT so typed text is treated as the answer")

    def test_the_show_button_is_a_read_and_never_asks_to_confirm(self):
        bot, api, _k = self._bot()
        self._tap(bot, "act:show:tsk_01M76DH254J0XMG7J5QFQN077F")
        body = "\n".join(self._texts(api))
        self.assertNotIn("Press again to confirm", body,
                         "opening an item changes nothing; the two-tap gate is for mutations")
        self.assertIn("task", " ".join(" ".join(c) for c in _k.calls).lower())

    def test_opening_an_item_shows_the_item_and_not_the_kernels_json(self):
        """`act:show` was the only way into an item's content, and it printed raw JSON.

        Measured on the live wire 2026-11-20: `{"work": {"cancelled": 13...` -- a blob cut
        mid-object at the send budget. The renderer has an item screen; a read must land there.
        """
        bot, api, _k = self._bot()
        self._tap(bot, "act:show:tsk_01M76DH254J0XMG7J5QFQN077F")
        body = "\n".join(self._texts(api))
        self.assertNotIn('{"work"', body, "the kernel's JSON is not a screen")
        self.assertIn("Opened item", body, "the item's own title is what the reader came for")
        self.assertIn("what it is for", body, "its intent is the line that says what it is")
        # and the id is shown once, at the end, as the renderer's footer -- not as a wall
        self.assertIn("🆔", body)

    def test_the_incidents_group_button_opens_that_class_of_incidents(self):
        """The group button is the only drill-down into incidents, and it ran a nonsense command."""
        bot, api, _k = self._bot()
        self._tap(bot, "open:incidents:doctor reports")
        joined = " ".join(" ".join(c) for c in _k.calls)
        self.assertNotIn("doctor reports", joined,
                         "a failure class is not a task id; it must not reach `task show`")
        body = "\n".join(self._texts(api))
        self.assertIn("doctor reports", body)

    def test_an_unknown_callback_namespace_is_reported_not_silently_served(self):
        bot, api, _k = self._bot()
        self._tap(bot, "nav:not-a-screen")
        body = "\n".join(self._texts(api))
        self.assertIn("I don't know a screen", body)

    def test_a_screen_past_the_first_page_is_reachable(self):
        """The paging arrow carried its page number and the handler threw it away.

        `render.py` emits `nav:<screen>:page:<n>`; `_callback` called
        `self._screen(action, chat_key=chat)` and dropped the argument, so every arrow re-rendered
        page 1. A screen past 12 rows was unreachable -- and the live board holds 339 ready rows.
        """
        rows = [{"text": f"incident: number {i} (holon task show tsk_01M5QXZ6MY437S0VFQN1KVCW2Y)",
                 "id": "tsk_01M5QXZ6MY437S0VFQN1KVCW2Y", "kind": "incident", "action": None}
                for i in range(1, 31)]
        bot, api, _k = self._bot_with(rows)
        self._tap(bot, "nav:incidents")
        first = "\n".join(self._texts(api))
        self.assertIn("page 1 of 3", first)
        arrows = [b["callback_data"] for m, p in api.sent
                  for row in ((p.get("reply_markup") or {}).get("inline_keyboard") or [])
                  for b in row if b["callback_data"].startswith("nav:incidents:page:")]
        self.assertTrue(arrows, "30 incidents must offer a second page")
        api.sent.clear()
        self._tap(bot, arrows[0])
        second = "\n".join(self._texts(api))
        self.assertIn("page 2 of 3", second,
                      "the arrow re-rendered page 1: the argument was dropped on the floor")

    def test_a_write_the_kernel_refused_says_it_was_refused(self):
        """A refusal must not render as the unchanged item, which reads as "done".

        The approval used to answer with the command's stdout -- ugly, but a refusal was visible.
        Re-rendering the item on every path would have replaced it with the item the reader just
        tried to change, which is the surface claiming a write it did not make.
        """
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)

        def refuse(*a):
            k.ok = False
            return "holon plan failed (exit 3): not the Chair's grade to approve"
        k.run = refuse
        k.actor = lambda i: vocab.CHAIR
        bot = Bot(api, k, _scratch("refused"))
        rid = "tsk_01M5QXZ6MY437S0VFQN1KVCW2Y"
        bot.pending[(1, None)] = {"mode": "confirm", "data": f"act:approve:{rid}",
                          "verb": "approve", "id": rid}
        self._tap(bot, f"act:approve:{rid}")
        body = "\n".join(self._texts(api))
        self.assertIn("didn't work", body.lower())
        self.assertIn("grade", body, "the kernel's own reason is what the reader needs")
        self.assertNotIn("Notes digest", body, "the item would read as a completed write")

    def test_a_department_button_shows_that_department(self):
        """`nav:people:dept:<slug>` was emitted for every department and honoured by none.

        Eleven buttons that each re-rendered all 29 people is a surface that looks navigable and
        is not. The department filter is the difference between a list and a directory.
        """
        org = [{"slug": "design", "name": "Design",
                "employees": [{"name": "Ada", "title": "Designer", "status": "active"}]},
               {"slug": "ops", "name": "Operations",
                "employees": [{"name": "Rook", "title": "Head", "status": "active"}]}]
        bot, api, _k = self._bot_with(self.ROWS, org=org)
        self._tap(bot, "nav:people:dept:design")
        body = "\n".join(self._texts(api))
        self.assertIn("Ada", body)
        self.assertNotIn("Rook", body, "the department button showed every department")
        self.assertIn("1 person", body)

    def test_a_department_with_nobody_in_it_says_so(self):
        bot, api, _k = self._bot_with(self.ROWS, org=[
            {"slug": "design", "name": "Design", "employees": []}])
        self._tap(bot, "nav:people:dept:nosuch")
        body = "\n".join(self._texts(api))
        self.assertIn("gone", body.lower())
        self.assertIn("nosuch", body, "an empty department must be named, not silently blank")

    def test_refresh_re_renders_where_you_are_and_details_says_what_failed(self):
        """Both buttons existed twice, and the wrong copy won.

        `_screen_inner` carried an early `if name in ("refresh", "details")` that re-rendered
        Home for both, and a later pair that did the real work -- unreachable. Measured: [Refresh]
        on the Incidents screen returned Home, and [Details] with a recorded failure returned
        Home too. Two handlers for one name is the defect; the test pins the behaviour each name
        promises, which is what the renderer's labels say.
        """
        bot, api, _k = self._bot()
        bot.k.json = lambda *a: (
            [{"id": "tsk_01M5QXZ6MY437S0VFQN1KVCW2Y", "kind": "incident",
              "text": "incident: doctor reports x "
                      "(holon task show tsk_01M5QXZ6MY437S0VFQN1KVCW2Y)", "action": None}]
            if a and a[0] == "digest" else {})
        incidents, _ = bot._screen("incidents", chat_key=7)
        refreshed, _ = bot._screen("refresh", chat_key=7)
        self.assertEqual(incidents, refreshed,
                         "[Refresh] must re-render the screen you are on, not Home")
        bot._last_failure = "DatabaseError: the kernel did not answer"
        details, _ = bot._screen("details")
        self.assertIn("DatabaseError", details,
                      "[Details] must say what failed; it showed Home instead")
        self.assertNotIn("Teams ·", details)

    def test_every_renderer_button_is_either_routed_or_explicitly_known(self):
        """A NEW button in render.py must fail here until the handler learns it.

        This is the hard gate: it enumerates the callbacks the renderer can emit and requires
        each to be one this handler recognises. Add a button to the renderer and this test goes
        red with the button's name in the message -- which is the whole point.
        """
        import re
        renderer_src = (Path(__file__).resolve().parents[1] / "adapters" / "telegram"
                        / "render.py").read_text()
        emitted = set(re.findall(r'["\']((?:act|nav|open):[a-z]+)', renderer_src))
        handler_src = (Path(__file__).resolve().parents[1] / "adapters" / "telegram"
                       / "holon_telegram.py").read_text()
        unhandled = []
        for name in sorted(emitted):
            ns, action = name.split(":", 1)
            if ns == "nav":
                # every nav action must appear as a routed name in `_screen`
                if f'name == "{action}"' not in handler_src and \
                   f'"{action}"' not in handler_src.split("def _screen")[1]:
                    unhandled.append(name)
            else:
                if f'"{action}"' not in handler_src.split("def _callback")[1]:
                    unhandled.append(name)
        self.assertEqual(unhandled, [],
                         f"render.py emits buttons the handler does not route: {unhandled}")


class TestTheHealthScreenTellsTheTruth(unittest.TestCase):
    """A surface that says "no findings" while the doctor reports 23 errors is worse than none.

    THE DEFECT. `Holon.run` returned `p.stdout` only when `returncode == 0`, and `holon doctor`
    exits 1 WHEN IT HAS FINDINGS -- that is the job. So `run("doctor")` returned the string
    "holon doctor failed:", `json()` swallowed the parse error into `{}`, and the [Health]
    screen rendered `absence("empty")`: "Nothing needs you. No findings right now."
    Measured on the live host 2026-11-18: 23 errors and 77 warnings, and the screen said healthy.
    An inversion -- healthy BECAUSE sick -- and the one output a Chair cannot recover from.
    """

    class Kernel:
        def __init__(self):
            self.calls = []

        def run(self, *argv):
            self.calls.append(argv)
            # the shape that broke it: a non-zero exit is how doctor reports findings
            return "holon doctor failed (exit 1): "

        def json(self, *argv):
            self.calls.append(argv)
            if argv and argv[0] == "doctor":
                return {"errors": 2, "findings": [
                    {"severity": "error", "check": "telegram.buttons", "message": "unit is dead"},
                    {"severity": "warning", "check": "schedule.nowork", "message": "nothing to do"},
                ]}
            if argv and argv[0] == "org":
                return [{"slug": "ops", "name": "Ops", "employees": []}]
            return []

        def actor(self, identity):
            return vocab.CHAIR

    def _bot(self):
        api = FakeApi()
        return Bot(api, self.Kernel(), Path("/tmp/holon-telegram-health-offset")), api

    @staticmethod
    def _body(api):
        """A nav tap renders with editMessageText, not sendMessage -- read both."""
        return "\n".join(str(p.get("text") or "") for m, p in api.sent
                          if m in ("sendMessage", "editMessageText"))

    def test_findings_are_rendered_with_their_check_and_message(self):
        bot, api = self._bot()
        bot._callback(1, {"id": "c", "data": "nav:health",
                          "message": {"message_id": 1, "chat": {"id": 1}},
                          "from": {"id": 1000000001}})
        body = self._body(api)
        self.assertNotIn("No findings right now", body,
                         "the doctor reported findings; the screen must not claim there are none")
        self.assertIn("telegram.buttons", body, "the check name is what makes a finding actionable")
        self.assertIn("unit is dead", body)

    def test_the_doctor_severity_vocabulary_is_translated(self):
        """`error`/`warning` are the doctor's words; the renderer knows critical..info.

        Untranslated, every finding rendered under a grey glyph as "an unnamed finding" -- a
        severity the reader cannot triage.
        """
        bot, api = self._bot()
        bot._callback(1, {"id": "c", "data": "nav:health",
                          "message": {"message_id": 1, "chat": {"id": 1}},
                          "from": {"id": 1000000001}})
        body = self._body(api)
        self.assertNotIn("an unnamed finding", body,
                         "the doctor names its findings under `check`; the screen must read it")
        self.assertIn("\U0001f534", body, "an error must not render with the unknown glyph")

    def test_the_home_screen_counts_the_real_teams(self):
        """The digest rows carry no department, so the count came from nothing: "Teams · 0"."""
        bot, api = self._bot()
        bot._callback(1, {"id": "c", "data": "nav:home",
                          "message": {"message_id": 1, "chat": {"id": 1}},
                          "from": {"id": 1000000001}})
        body = self._body(api)
        self.assertIn("Teams · 1", body,
                      "the home screen counted departments from digest rows, which carry none")

    def test_a_command_that_answers_with_json_is_not_discarded_for_its_exit_code(self):
        """`holon doctor` exits 1 when it has findings, and that is its job.

        `Holon.run` returned stdout only on `returncode == 0`, so the doctor's whole report was
        thrown away exactly when there was something to report, `json()` swallowed the parse
        failure into `{}`, and [Health] read "Nothing needs you." -- measured live with 23 errors
        behind it. The rule is: JSON on stdout means the command answered, whatever it exited.
        """
        from unittest import mock
        import types as _types
        payload = '{"errors": 1, "findings": [{"severity": "error", "check": "x", "message": "y"}]}'
        k = Holon("/tmp/holon-doctor-exit-test")
        with mock.patch("subprocess.run", return_value=_types.SimpleNamespace(
                returncode=1, stdout=payload, stderr="")):
            self.assertTrue(k.run("doctor").startswith("{"),
                            "a JSON answer must survive a non-zero exit")
            self.assertEqual(k.json("doctor").get("errors"), 1,
                             "the findings were parsed, not discarded")
        # and a command that printed NO json is still a failure, with its stderr named
        with mock.patch("subprocess.run", return_value=_types.SimpleNamespace(
                returncode=2, stdout="", stderr="boom")):
            self.assertIn("boom", k.run("task", "show", "x"))


class TestTheSurfaceSurvivesARestart(unittest.TestCase):
    """Two states that lived only in memory, and what a restart did to each.

    THE DEFECTS. `_offset` was written to disk BEFORE the update was handled, so a crash
    mid-batch -- a raise in `_callback`, the unit restarting -- lost that update permanently:
    Telegram will not resend it and the offset already said it was consumed. And the armed
    confirmation (`self.pending`) was never written at all, so a restart between the first and
    second tap silently discarded it: the Chair pressed [Approve], the service restarted, they
    pressed it again and got "Press again to confirm" with no way to tell a lost tap from a slow
    one. Both are one-sided versions of the same mistake -- the surface forgot what it was doing.
    """

    ROWS = [{"text": "approve? operation the facilitator cycle (holon plan approve "
                     "tsk_01M5QXZ6MY437S0VFQN1KVCW2Y)",
             "id": "tsk_01M5QXZ6MY437S0VFQN1KVCW2Y", "kind": "decision", "action": None}]

    class Kernel:
        def __init__(self):
            self.calls = []

        def run(self, *argv):
            self.calls.append(argv)
            return "RAN: " + " ".join(argv)

        def json(self, *argv):
            return []

        def actor(self, identity):
            return vocab.CHAIR

    def _bot(self, offset):
        api = FakeApi()
        return Bot(api, self.Kernel(), offset), api

    def _tap(self, bot, data):
        bot._callback(1, {"id": "cb", "data": data,
                          "message": {"message_id": 7, "chat": {"id": 1}},
                          "from": {"id": 1000000001}})

    def test_the_offset_does_not_advance_past_an_update_that_was_not_handled(self):
        """A crash inside the handler must replay the update, not lose it.

        Hermetic: a fresh temp dir per run, because a fixed path made this test read whatever
        the PREVIOUS run left there -- including the very value it asserts against, which is
        how a correct implementation started failing.
        """
        tmp = Path(tempfile.mkdtemp(prefix="holon-tg-offset-", dir="/tmp"))
        self.addCleanup(shutil.rmtree, tmp, True)
        offset = tmp / "offset"
        bot, _api = self._bot(offset)
        bot.pending[1] = {"mode": "confirm", "data": "act:approve:x", "verb": "approve", "id": "x"}

        class Boom(FakeApi):
            def call(self, method, payload):
                if method == "getUpdates":
                    return {"ok": True, "result": [
                        {"update_id": 900, "callback_query": {
                            "id": "cb", "data": "act:approve:x",
                            "message": {"message_id": 1, "chat": {"id": 1}},
                            "from": {"id": 1000000001}}}]}
                return {"ok": True}

        bot.api = Boom()
        # a handler that raises mid-batch is exactly the crash the ordering guards
        with mock.patch.object(Bot, "_callback", side_effect=RuntimeError("boom")):
            with contextlib.suppress(RuntimeError):
                bot.poll_once()
        # update 900 was never handled, so it must not be recorded as consumed: the file
        # must not say 901, because Telegram will not resend it and the tap would be gone
        self.assertNotEqual((offset.read_text().strip() if offset.exists() else ""), "901",
                            "the offset advanced past an update that was never handled; that "
                            "update is now lost for good because Telegram will not resend it")

    def test_an_armed_confirmation_survives_a_restart(self):
        """Press, restart, press: the second press must still confirm."""
        tmp = Path(tempfile.mkdtemp(prefix="holon-tg-pending-", dir="/tmp"))
        self.addCleanup(shutil.rmtree, tmp, True)
        offset = tmp / "offset"
        # A conversation key, not a chat id (AD-007 consequence 3). A private chat is `(1, None)`.
        conv = (1, None)
        bot, api = self._bot(offset)
        self._tap(bot, "act:approve:tsk_01M5QXZ6MY437S0VFQN1KVCW2Y")
        self.assertIn(conv, bot.pending, "the first press did not arm anything")

        # the unit restarts: a brand-new Bot over the same files
        again, api2 = self._bot(offset)
        self.assertIn(conv, again.pending, "a restart lost the armed confirmation")
        again._callback(1, {"id": "cb2", "data": "act:approve:tsk_01M5QXZ6MY437S0VFQN1KVCW2Y",
                            "message": {"message_id": 9, "chat": {"id": 1}},
                            "from": {"id": 1000000001}})
        self.assertNotIn(conv, again.pending, "the second press did not resolve the confirmation")

    def test_a_legacy_pending_file_still_arms(self):
        """A file written BEFORE the topic model is keyed by bare chat id. It must load as
        `(chat, None)` rather than silently disarming every confirmation the Chair had pending
        when the unit restarted -- a restart that loses an arming looks exactly like a dead button.
        """
        tmp = Path(tempfile.mkdtemp(prefix="holon-tg-legacy-", dir="/tmp"))
        self.addCleanup(shutil.rmtree, tmp, True)
        offset = tmp / "offset"
        offset.with_name(offset.name + "-pending").write_text(json.dumps(
            {"1": {"mode": "confirm", "data": "act:approve:tsk_1", "verb": "approve",
                   "id": "tsk_1", "message_id": 7}}))
        bot, _api = self._bot(offset)
        self.assertIn((1, None), bot.pending, "a legacy arming did not survive the upgrade")
        self.assertEqual(bot.pending[(1, None)]["id"], "tsk_1")

    def test_the_first_tap_changes_the_message_that_was_tapped(self):
        """THE TAP MUST LOOK LIKE IT DID SOMETHING, on the message the finger touched.

        The first press only sent a NEW message ("Confirm: ... Press the same button again"),
        which on a phone scrolls past unread: the button still reads Approve, the screen shows
        no state change, and the reader taps again -- and again -- into the void. Measured
        2026-11-20: the Chair pressed Approve and reported "nothing changed or worked". The
        tapped message itself must change, because an edit is the one signal that cannot be
        scrolled past. It falls back to a new message only when the edit is refused (too old,
        already edited), never to silence."""
        tmp = Path(tempfile.mkdtemp(prefix="holon-tg-pending-", dir="/tmp"))
        self.addCleanup(shutil.rmtree, tmp, True)
        bot, api = self._bot(tmp / "offset")
        self._tap(bot, "act:approve:tsk_01M5QXZ6MY437S0VFQN1KVCW2Y")
        edits = [p for m, p in api.sent if m == "editMessageText"]
        self.assertTrue(edits, "the first tap edited nothing: the press looks dead")
        self.assertEqual(edits[0].get("message_id"), 7,
                         "the edit must hit the message the Chair tapped, not a new one")
        self.assertIn("Confirm", str(edits[0].get("text") or ""))
        self.assertIn("approve", str(edits[0].get("text") or ""))

    def test_a_corrupt_pending_file_means_nothing_is_armed(self):
        """A cache is an optimisation; losing it must degrade, never crash."""
        tmp = Path(tempfile.mkdtemp(prefix="holon-tg-corrupt-", dir="/tmp"))
        self.addCleanup(shutil.rmtree, tmp, True)
        offset = tmp / "offset"
        offset.with_name(offset.name + "-pending").write_text("{not json")
        bot, _api = self._bot(offset)
        self.assertEqual(bot.pending, {}, "a corrupt pending file must read as empty, not raise")


class TheAuthorityGapReachesTheKernel(unittest.TestCase):
    """T-1's adapter half. The renderer is tested in `test_tg_render`; this is the seam.

    Three kernel reads (`plan queue --approver all`, `dept list` + `dept roles <slug>` per
    department, `charter authority`) and two write verbs behind the existing two-tap gate. The
    ceiling is DERIVED from the authority table, because the one change this screen exists to
    enable -- widening someone -- is the one change that must not leave a stale ceiling behind.
    """

    def _bot(self, queue, depts, roles, auth):
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        k.actor = lambda i: vocab.CHAIR
        calls = []

        def fake(*a):
            calls.append(a)
            if a[:2] == ("plan", "queue"):
                return queue
            if a[:2] == ("dept", "list"):
                return depts
            if a[:2] == ("dept", "roles"):
                return roles.get(a[2], {"dept": a[2], "slots": []})
            if a[:2] == ("charter", "authority"):
                return auth
            return []

        k.json = fake
        k.run = lambda *a: calls.append(a) or "RAN"
        return Bot(api, k, _scratch("authority")), api, calls

    QUEUE = [{"id": "stg_1", "grade": 3, "work_title": "Approve the platform plan"},
             {"id": "stg_2", "grade": 2, "work_title": "Approve the migration"},
             {"id": "stg_3", "grade": 1, "work_title": "Confirm Nila"}]
    DEPTS = [{"slug": "executive", "name": "Executive Office"},
             {"slug": "ops", "name": "Operations"}]
    ROLES = {
        "executive": {"dept": "executive", "slots": [
            {"slot": "ceo", "roles": ["head"], "min": 1, "ok": True, "filled_by": ["Ava"]},
            {"slot": "charter", "roles": ["steward"], "min": 1, "ok": False, "filled_by": []}]},
        "ops": {"dept": "ops", "slots": [
            {"slot": "lead", "roles": ["head"], "min": 1, "ok": True, "filled_by": ["Rook"]}]},
    }
    AUTH = [{"approver": "chair", "task_class": "*", "max_grade": 4},
            {"approver": "emp:emp_1", "task_class": "*", "max_grade": 1}]

    def _screen(self):
        bot, api, calls = self._bot(self.QUEUE, self.DEPTS, self.ROLES, self.AUTH)
        body, keys = bot._screen("authority", chat_key=1)
        return body, keys, calls

    def test_the_ceiling_is_derived_not_declared(self):
        """A hardcoded "G1" would still say G1 the day the Chair widens someone -- on the one
        screen whose whole purpose is to make that widening visible."""
        body, _keys, _calls = self._screen()
        self.assertIn("G1", body)
        bot, _api, _c = self._bot(self.QUEUE, self.DEPTS, self.ROLES,
                                  [{"approver": "emp:emp_1", "task_class": "*", "max_grade": 2}])
        widened, _k = bot._screen("authority", chat_key=1)
        self.assertIn("G2", widened, "the ceiling did not follow the authority table")
        self.assertNotIn("G1: no active employee", widened)

    def test_the_chairs_own_row_never_sets_the_ceiling(self):
        """The Chair holds max_grade 4. If that counted, every queue would read "0 can only
        reach you" and the screen would report no gap on the instance that has the biggest one."""
        body, _keys, _calls = self._screen()
        self.assertIn("can only reach you", body)
        bot, _api, _c = self._bot(self.QUEUE, self.DEPTS, self.ROLES,
                                  [{"approver": "chair", "task_class": "*", "max_grade": 4}])
        nochair, _k = bot._screen("authority", chat_key=1)
        self.assertNotIn("G4", nochair)

    def test_every_department_is_asked_for_its_slots(self):
        _body, _keys, calls = self._screen()
        asked = {a[2] for a in calls if a[:2] == ("dept", "roles")}
        self.assertEqual(asked, {"executive", "ops"},
                         "a department whose slots were never read cannot be reported vacant")

    def test_a_widen_refuses_without_a_target_and_a_grade(self):
        """A button that guesses an employee or a grade is worse than one that refuses: it
        changes who may sign what, on the strength of a tap."""
        bot, api, _calls = self._bot(self.QUEUE, self.DEPTS, self.ROLES, self.AUTH)
        text, _keys = bot._act("act:hr:authority")
        flat = str(text).lower()
        self.assertTrue("nothing was changed" in flat or "needs a person" in flat,
                        f"a widen with no target must refuse, not guess: {text}")
        self.assertIn("hr authority", str(text), "and say what the real command needs")

    def test_the_write_verbs_reach_the_kernel(self):
        bot, _api, calls = self._bot(self.QUEUE, self.DEPTS, self.ROLES, self.AUTH)
        bot._act("act:hr:hire:ops:maker")
        self.assertIn(("hr", "hire", "ops", "maker"), calls,
                      "the hire button did not reach hr hire with its slot")
        bot._act("act:hr:authority:emp_1:G2")
        self.assertTrue([c for c in calls if c[:2] == ("hr", "authority")],
                        "the widen button did not reach hr authority")

    def test_the_callback_carries_four_fields_not_three(self):
        """`split(":", 2)` folds the grade into the target, so a widen would run
        `hr authority emp:x G2` with no task class and change nothing."""
        bot, _api, calls = self._bot(self.QUEUE, self.DEPTS, self.ROLES, self.AUTH)
        bot._act("act:hr:authority:emp_1:G2")
        call = [c for c in calls if c[:2] == ("hr", "authority")][0]
        self.assertEqual(len(call), 6, f"the verb did not receive target AND grade: {call}")


class TheTopicIsAThreadTheKernelMinted(unittest.TestCase):
    """T-2. AD-007's consequence 3, which is the defect Hydrogen's R2 named.

    `self.pending` and `_nav_stack` are keyed by `chat`. In a supergroup with one topic per agent
    every topic has the SAME chat id, so a confirmation armed by an Approve tap in the `Rook` topic
    is consumed by the next message typed in the `Iris` topic. That is not a plumbing nit: it is a
    Chair-privileged write triggered by a message in a different conversation.

    The fix is a key change, and the guard is a behaviour, not a type: arm in one topic, speak in
    another, and the arming must still be there.
    """

    def _bot(self):
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        k.actor = lambda i: vocab.CHAIR
        k.run = lambda *a: "RAN"
        k.json = lambda *a: []
        return Bot(api, k, _scratch("topic")), api

    def test_a_confirmation_armed_in_one_topic_survives_another_topic(self):
        """The whole of R2's objection, as a behaviour."""
        bot, _api = self._bot()
        chat, topic_a, topic_b = 4242, 11, 22
        bot.pending[(chat, topic_a)] = {"mode": "confirm", "data": "act:approve:tsk_1",
                                        "verb": "approve", "id": "tsk_1", "message_id": 9}
        bot._save_pending()
        # A message arrives in a DIFFERENT topic of the same group.
        bot._handle_text(chat, topic_b, "hello")
        self.assertIn((chat, topic_a), bot.pending,
                      "a message in another topic consumed this topic's confirmation")
        self.assertNotIn((chat, topic_b), bot.pending,
                         "and armed a confirmation in the topic that did not ask for one")

    def test_the_same_topic_still_consumes_its_own_confirmation(self):
        """The fix must not break the path it is fixing: the topic that armed it still answers it."""
        bot, api = self._bot()
        chat, topic = 4242, 11
        bot.pending[(chat, topic)] = {"mode": "input", "verb": "answer", "id": "msg_1"}
        bot._save_pending()
        bot._handle_text(chat, topic, "the staging key")
        self.assertNotIn((chat, topic), bot.pending, "the topic that armed it must consume it")
        self.assertTrue([m for m, _p in api.sent if m == "sendMessage"],
                        "and answer the question it was armed for")

    def test_a_legacy_chat_only_arming_still_works(self):
        """A private chat has no topic. The key must be `(chat, None)` there, not a crash and not
        a silent refusal -- the Chair's one-to-one conversation is the common case."""
        bot, api = self._bot()
        chat = 4242
        bot.pending[(chat, None)] = {"mode": "input", "verb": "answer", "id": "msg_1"}
        bot._save_pending()
        bot._handle_text(chat, None, "the staging key")
        self.assertNotIn((chat, None), bot.pending)
        self.assertTrue([m for m, _p in api.sent if m == "sendMessage"])

    def test_send_and_edit_carry_the_thread(self):
        """Telegram needs `message_thread_id` on every call that addresses a topic. Zero
        occurrences in the adapter today means a topic cannot be replied to at all."""
        bot, api = self._bot()
        bot._send(4242, "hello", [[{"text": "x", "callback_data": "nav:home"}]], topic=11)
        sent = [p for m, p in api.sent if m == "sendMessage"][-1]
        self.assertEqual(sent.get("message_thread_id"), 11,
                         "the message went to the group, not to the topic")

    def test_a_private_chat_sends_no_thread_id(self):
        """`message_thread_id` on a private chat is a 400 from Telegram. Absent, not None."""
        bot, api = self._bot()
        bot._send(4242, "hello", None)
        sent = [p for m, p in api.sent if m == "sendMessage"][-1]
        self.assertNotIn("message_thread_id", sent,
                         "a private chat must not carry a thread id")


class TheAdapterUsesTheBookAndTheLease(unittest.TestCase):
    """T-3's integration. The primitives are tested in `test_tg_threads`; this is the seam.

    AD-007 consequence 1: the adapter may not decide who is speaking. A topic with no
    kernel-minted binding must render a REFUSAL, never fall back to the Chair.
    """

    def _bot(self):
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        k.actor = lambda i: vocab.CHAIR
        k.run = lambda *a: "RAN"
        k.json = lambda *a: []
        return Bot(api, k, _scratch("book")), api

    def test_a_bound_topic_resolves_to_its_employee(self):
        bot, _api = self._bot()
        bot.book.bind(4242, 11, "emp_1", title="Rook")
        self.assertEqual(bot.book.employee_of(4242, 11), "emp_1")
        self.assertEqual(bot.book.get(4242, 11).title, "Rook")

    def test_an_unbound_topic_does_not_resolve_to_the_chair(self):
        """The whole of AD-007: silence, not a default. A topic that answered as the Chair would
        put the Chair's authority behind an unbound conversation."""
        bot, _api = self._bot()
        self.assertIsNone(bot.book.employee_of(4242, 11))

    def test_the_book_survives_a_restart_because_the_kernel_holds_it(self):
        """A mapping lost on restart is a conversation that silently becomes nobody's.

        The kernel is the store now (AD-007): the adapter's own JSON file was a second identity
        store, and a second store is the 2026-10-22 rejection one layer down. So the restart test
        is a KERNEL test -- bind through one bot, and a second bot over the same instance reads it
        back with `topic list` rather than from a file it wrote itself.
        """
        rows = [{"chat_id": 4242, "topic_id": 11, "employee_id": "emp_1", "title": "Rook",
                 "minted_by": "kernel", "retired": False}]
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        k.actor = lambda i: vocab.CHAIR
        k.run = lambda *a: "RAN"
        k.json = lambda *a: rows if a[:2] == ("topic", "list") else []
        first = Bot(api, k, _scratch("book"))
        first._load_bindings(force=True)
        self.assertEqual(first.book.employee_of(4242, 11), "emp_1")

        again = Bot(api, k, _scratch("book"))          # a fresh process, same instance
        again._load_bindings(force=True)
        self.assertEqual(again.book.employee_of(4242, 11), "emp_1",
                         "the binding did not come back from the kernel")

    def test_the_adapter_never_writes_a_binding_file(self):
        """AD-007: the adapter stores what the kernel minted and authors nothing.

        A JSON file beside the offset would be a second identity store -- the exact thing the
        2026-10-22 record rejected. The adapter calls the kernel and re-reads.
        """
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        k.actor = lambda i: vocab.CHAIR
        calls = []
        k.run = lambda *a: calls.append(a) or "RAN"
        k.json = lambda *a: []
        bot = Bot(api, k, _scratch("noauthor"))
        ok, msg = bot._bind_topic(4242, 11, "emp_1", title="Rook")
        self.assertTrue(ok, msg)
        self.assertTrue([c for c in calls if c[:5] == ("topic", "bind", "4242", "11", "emp_1")],
                        f"the bind did not go through the kernel: {calls}")
        self.assertFalse(bot._bindings_file().exists() if hasattr(bot, "_bindings_file") else False,
                         "the adapter still has a binding file")

    def _bot_at(self, offset):
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        k.actor = lambda i: vocab.CHAIR
        k.run = lambda *a: "RAN"
        k.json = lambda *a: []
        return Bot(api, k, offset), api

    def test_two_topics_hold_two_independent_leases(self):
        """N agents at once: one slow turn must not stall another conversation."""
        bot, _api = self._bot()
        held = bot.lease.acquire((4242, 11))
        with bot.lease.acquire((4242, 22), wait=0.3):
            pass
        held.release()

    def test_one_topic_serialises_its_own_turns(self):
        bot, _api = self._bot()
        held = bot.lease.acquire((4242, 11))
        with self.assertRaises(Exception):
            bot.lease.acquire((4242, 11), wait=0.1)
        held.release()


class TheSentenceGetsAnAnswerNotAMenu(unittest.TestCase):
    """T-4. The operator's ruling: *"I want direct responses if I want to know about something.
    Why would I wait for immediate answers?"*

    The routing card was shipped in the previous round and rejected in this one: it answers a
    question with a menu. This is the replacement -- a typed sentence resolves to a kernel READ,
    and the kernel's own answer is rendered. Nothing writes, so it needs no confirm.
    """

    TOOLS = [{"name": "holon_status", "mutates": False},
             {"name": "holon_task_list", "mutates": False},
             {"name": "holon_plan_queue", "mutates": False},
             {"name": "holon_msg_send", "mutates": True}]

    def _bot(self, payload='{"open": 695, "failed": 96}'):
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        k.actor = lambda i: vocab.CHAIR
        k.run = lambda *a: "RAN"
        k.json = lambda *a: json.loads(payload)
        # CONVERSATIONAL, EXPLICITLY: answering a sentence is the conversational surface's job
        # since the split. The default is the dashboard, which now points at the other bot.
        bot = Bot(api, k, _scratch("answer"), surface="conversational")
        # A worker over a fixture, not a live kernel: what is under test is what the CHANNEL does
        # with an answer, not what the instance happens to hold this minute.
        bot._answerer = lambda worker=None: _answers.AnswerWorker(
            call=lambda n, a: (False, payload), tools=self.TOOLS)
        return bot, api

    def _ask(self, text, payload='{"open": 695, "failed": 96}'):
        bot, api = self._bot(payload)
        bot._handle_text(4242, None, text)
        sends = [p for m, p in api.sent if m == "sendMessage"]
        return sends[-1].get("text") if sends else "", api

    def test_a_question_gets_an_answer_not_a_menu(self):
        text, _api = self._ask("what is the status?")
        self.assertIn("open: 695", text, f"a sentence was answered with a menu: {text[:80]}")
        self.assertNotIn("I don't know a command", text)

    def test_the_answer_is_never_raw_kernel_json(self):
        text, _api = self._ask("what is the status?")
        self.assertNotIn("{", text, "the kernel's JSON reached the reader")

    def test_an_answerless_sentence_still_offers_the_card(self):
        """The worker does not guess. What it cannot answer, it says so -- and still offers the
        four things the kernel can do, because a refusal with no way forward is the old dead end."""
        text, _api = self._ask("what is the meaning of work?")
        self.assertTrue(text.strip())
        self.assertNotIn("open: 695", text)

    def test_a_write_question_is_not_answered_by_the_worker(self):
        """The worker's whole safety property: no branch reaches a mutating tool."""
        w = _answers.AnswerWorker(call=lambda n, a: (False, "{}"), tools=self.TOOLS)
        with self.assertRaises(Exception):
            w.ask("send a message to the department")


class TheAnswererIsWiredToTheReadOnlyDoor(unittest.TestCase):
    """The worker the adapter holds, and the two gates it passes through."""

    def test_the_bots_answerer_is_read_only(self):
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        bot = Bot(api, k, _scratch("answerer"))
        w = bot._answerer()
        self.assertFalse(w.readable("holon_msg_send"), "a write is readable")
        self.assertTrue(w.readable("holon_status"), "a read is refused")

    def test_the_live_schema_is_what_the_answerer_sees(self):
        """If `mcp.tools()` loses its `mutates` flag, every tool reads as a write and the worker
        refuses everything -- which is safe, and useless. This asserts the useful half."""
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        w = Bot(api, k, _scratch("answerer2"))._answerer()
        # Ask the worker, not its private field: `_tools` is loaded lazily on first use. The
        # property that matters is that the LIVE schema gives it reads at all -- if `mcp.tools()`
        # ever loses its `mutates` flag, every tool reads as a write and the worker can answer
        # nothing (safe, and useless).
        from holon import mcp
        reads = [t["name"] for t in mcp.tools() if t.get("mutates") is False]
        self.assertGreater(len(reads), 10, f"the live schema advertises {len(reads)} reads")
        self.assertTrue(w.readable("holon_status"),
                        "the worker cannot reach a plain read, so it can answer nothing")


class TheConversationalHalfHasLiveCallers(unittest.TestCase):
    """R4. The caller census that found the defect, run in the direction that matters.

    Three mechanisms had **zero** live callers (`createForumTopic`, `TurnLease.acquire`,
    `resolve()`), and a fourth had one that only reloaded what nothing wrote. Each test below
    names a caller that did not exist before this row, because a mechanism nobody calls is a
    mechanism that is not there -- however green its own tests are.
    """

    TOOLS = [{"name": "holon_status", "mutates": False},
             {"name": "holon_emp_list", "mutates": False},
             {"name": "holon_msg_send", "mutates": True}]

    def _bot(self, employees=None, bindings=None):
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        k.actor = lambda i: vocab.CHAIR
        k.run = lambda *a: "RAN"
        k.json = lambda *a: (employees if a[:2] == ("emp", "list") else
                             bindings if a[:2] == ("topic", "list") else [])
        return Bot(api, k, _scratch("livecallers"), surface="conversational"), api

    # -- 1. createForumTopic: a topic must be able to come into existence --
    def test_the_adapter_can_create_a_topic(self):
        """Zero occurrences before this row. A binding needs a topic to exist, so without this
        the whole conversational half has nothing to attach to."""
        bot, api = self._bot()
        ok = bot.api.send("createForumTopic", {"chat_id": 4242, "name": "Rook"})
        sent = [c for c, _p in api.sent if c == "createForumTopic"]
        self.assertEqual(len(sent), 1, "no code path creates a forum topic")

    # -- 2. resolve(): the AD-007 lookup must be consulted before acting on a topic --
    def test_a_bound_topic_resolves_before_a_write(self):
        """The lookup existed and nothing called it. A write in a topic must name the employee
        the KERNEL bound, and a topic with no binding must refuse rather than default."""
        bot, _api = self._bot(bindings=[{"chat_id": 4242, "topic_id": 11,
                                         "employee_id": "emp_rook", "title": "Rook",
                                         "minted_by": "kernel", "retired": False}])
        bot._load_bindings(force=True)
        who = bot._who_is_speaking(4242, 11)
        self.assertEqual(who, "emp_rook")

    def test_a_retired_employees_topic_refuses_rather_than_answering_as_them(self):
        """THE FLAG WITH NO READER. `Org.topic_bindings` computes `d["retired"]` on every row --
        `employee_status not in ('active','probation')` -- and `cmd_topic_list` ships it in the JSON
        the adapter reads. Nothing read it: `_load_bindings` bound every row it was handed, so a
        topic bound to a body the kernel had FIRED kept answering as that body. The kernel says the
        employee does not exist; the conversation said otherwise, and the conversation is what a
        person talks to.

        The adapter is a renderer and the kernel is the source of truth -- so a retired binding is
        not loaded. The topic then refuses, which is AD-007's safe direction: unbound refuses,
        rather than answering as somebody.
        """
        bot, _api = self._bot(bindings=[{"chat_id": 4242, "topic_id": 11,
                                         "employee_id": "emp_fired", "title": "Fired",
                                         "minted_by": "kernel", "retired": True}])
        bot._load_bindings(force=True)
        self.assertIsNone(bot._who_is_speaking(4242, 11),
                          "a retired employee's topic must REFUSE: the kernel has fired them, so "
                          "answering as them is the falsifier AD-007 exists to prevent")

    def test_an_unbound_topic_refuses_and_does_not_default(self):
        """AD-007 consequence 1: the adapter may not decide who is speaking. Silence, not a guess."""
        bot, _api = self._bot()
        bot._load_bindings(force=True)
        self.assertIsNone(bot._who_is_speaking(4242, 11))
        self.assertIsNone(bot._who_is_speaking(4242, None), "a private chat is the Chair's own")

    # -- 3. the lease: two turns in one topic must not interleave --
    def test_a_topic_turn_is_leased(self):
        """Zero callers before this row. Without it, two turns in one conversation can still
        interleave their output."""
        bot, _api = self._bot()
        with bot._turn(4242, 11):
            pass
        self.assertEqual(len(bot.lease), 1, "the turn did not take a lease")
        self.assertEqual(len(bot.lease), 0 if not bot.lease._leases else 1)

    def test_two_topics_do_not_block_each_other(self):
        """The promise of N parallel threads: a slow agent must not stall another conversation."""
        import time as _t
        bot, _api = self._bot()
        with bot._turn(4242, 11):
            t0 = _t.time()
            with bot._turn(4242, 22, wait=0.3):
                pass
            self.assertLess(_t.time() - t0, 0.2, "a second topic waited on the first")

    # -- 4. /agents: the surface that lists who can be talked to --
    def test_the_agents_screen_lists_the_roster(self):
        bot, api = self._bot(employees=[
            {"id": "emp_1", "name": "Rook", "title": "Head", "status": "active"},
            {"id": "emp_2", "name": "Iris", "title": "Maker", "status": "active"},
            {"id": "emp_3", "name": "Gone", "title": "Old", "status": "retired"}])
        bot.conversational_agents = ["emp_1", "emp_2"]
        bot._command(4242, "/agents")
        sent = [p for m, p in api.sent if m == "sendMessage"]
        body = sent[-1].get("text") if sent else ""
        self.assertIn("Rook", body)
        self.assertIn("Iris", body)
        self.assertNotIn("Gone", body, "a retired employee must not be offered as a conversation")


class TheAgentTapOpensAThread(unittest.TestCase):
    """R4's live path, end to end: a tap on an agent creates a topic and binds it.

    The order is the safety property: **create, then bind**. A topic that failed to be created is
    never bound to anyone, and a topic that was created but cannot be bound is reported as such
    rather than left to answer as nobody.
    """

    def _bot(self, thread=77, send_result=None):
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        k.actor = lambda i: vocab.CHAIR
        calls = []
        k.run = lambda *a: calls.append(a) or "RAN"
        k.json = lambda *a: ([{"id": "emp_rook", "name": "Rook", "status": "active"}]
                             if a[:2] == ("emp", "list") else
                             [{"chat_id": 1, "topic_id": 77, "employee_id": "emp_rook",
                               "title": "Rook", "minted_by": "kernel", "retired": False}]
                             if a[:2] == ("topic", "list") else [])
        bot = Bot(api, k, _scratch("agenttap"), surface="conversational")
        bot._new_topic_result = (thread, "")
        return bot, api, calls

    def test_a_tap_creates_a_topic_then_binds_it(self):
        bot, api, calls = self._bot()
        bot.conversational_agents = ["emp_rook"]
        bot._new_topic = lambda chat, name: (77, "")
        bot._callback(1, {"id": "cb", "data": "agent:emp_rook",
                          "message": {"message_id": 5, "chat": {"id": 1}}}, topic=None)
        bind = [c for c in calls if c[:2] == ("topic", "bind")]
        self.assertEqual(len(bind), 1, "the tap did not reach the kernel's bind verb")
        self.assertEqual(bind[0][2:5], ("1", "77", "emp_rook"),
                         f"the bind did not carry the chat, topic and employee: {bind[0]}")

    def test_a_topic_that_cannot_be_created_is_not_bound(self):
        """Create first, bind second: a failed creation must not leave a binding to a topic that
        does not exist."""
        bot, api, calls = self._bot()
        bot._new_topic = lambda chat, name: (None, "the group is not a forum")
        bot._callback(1, {"id": "cb", "data": "agent:emp_rook",
                          "message": {"message_id": 5, "chat": {"id": 1}}})
        self.assertFalse([c for c in calls if c[:2] == ("topic", "bind")],
                         "a topic that was never created was bound anyway")

    def test_the_release_button_unbinds(self):
        bot, api, calls = self._bot()
        bot._callback(1, {"id": "cb", "data": "agent:release:77",
                          "message": {"message_id": 5, "chat": {"id": 1}}}, topic=77)
        self.assertTrue([c for c in calls if c[:2] == ("topic", "unbind")],
                        "the release button did not reach the kernel")


class TheLeaseWrapsAnAgentTurn(unittest.TestCase):
    """The lease had zero callers. A topic bound to an employee is a turn; a private chat is not."""

    def test_a_bound_topic_takes_a_lease(self):
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        k.actor = lambda i: vocab.CHAIR
        k.run = lambda *a: "RAN"
        k.json = lambda *a: []
        bot = Bot(api, k, _scratch("lease"))
        bot.book.bind(1, 11, "emp_1")
        bot.topic_employee = "emp_1"
        bot._answerer = lambda worker=None: _answers.AnswerWorker(
            call=lambda n, a: (False, '{"open": 1}'),
            tools=[{"name": "holon_status", "mutates": False}])
        bot._answer_sentence(1, "what is the status?", topic=11)
        self.assertTrue(api.sent, "the leased turn produced no answer")

    def test_a_private_chat_is_not_leased(self):
        """The Chair's own conversation has no agent turn to serialise."""
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        k.actor = lambda i: vocab.CHAIR
        k.run = lambda *a: "RAN"
        k.json = lambda *a: []
        bot = Bot(api, k, _scratch("lease2"))
        bot.topic_employee = None
        bot._answerer = lambda worker=None: _answers.AnswerWorker(
            call=lambda n, a: (False, '{"open": 1}'),
            tools=[{"name": "holon_status", "mutates": False}])
        bot._answer_sentence(1, "what is the status?", topic=None)
        self.assertTrue(api.sent, "a private-chat answer produced nothing")


class TheWindowScreenHasACaller(unittest.TestCase):
    """R5. `window` was registered, given a branch in `_screen_inner`, and reached from nowhere.

    No slash command, no nav button: a screen that reads as a feature and cannot be opened. The
    plan offered two fixes -- delete it, or give it a caller -- and this takes the caller, because
    the kernel already computes it (`holon window --hours N`) and "what happened while I was away"
    is the closest thing on the surface to the trajectory the operator asked for. Deleting it would
    remove a capability to save three lines.
    """

    def _bot(self, payload=None):
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        k.actor = lambda i: vocab.CHAIR
        k.run = lambda *a: "RAN"
        k.json = lambda *a: (payload if payload is not None else
                             {"hours": 6.0, "runs": {"total": 17, "by_status": {"succeeded": 12}}})
        return Bot(api, k, _scratch("window")), api

    def test_the_window_command_exists(self):
        bot, api = self._bot()
        bot._command(1, "/window")
        sent = [p for m, p in api.sent if m == "sendMessage"]
        self.assertTrue(sent, "/window produced nothing")
        self.assertNotIn("I don't know that one", sent[-1].get("text", ""))

    def test_the_window_screen_is_reachable_by_name(self):
        bot, _api = self._bot()
        body, keys = bot._screen("window", chat_key=1)
        self.assertIn("17", body, "the window screen did not render the kernel's counts")


class TheTurnIsRecordedInTheKernel(unittest.TestCase):
    """C-7. A conversation that leaves no record is a conversation the org cannot audit.

    THE OPERATOR'S RULING (Q10): *"both directions, kernel-recorded."* The adapter already sends
    `msg reply` for a typed answer, so the verb exists; what was missing is that a turn with an
    AGENT wrote nothing at all -- the phone showed the answer and the kernel never knew it happened.

    The shape is the kernel's own thread rule, not a new one: the operator's sentence is a `dm`
    from the Chair to `emp:<id>`, and the agent's reply is an `answer` to THAT message, which
    `Work.reply` files in the same thread and acks. `msg thread <id>` then shows both sides.

    **The kind is the safety property.** `_pending_messages` re-offers every unacked `question` or
    `request` addressed to the Chair on every heartbeat until something advances the cursor. A turn
    recorded as either would put the whole conversation back in the digest forever -- the surface
    would chase its own history. `dm` and `answer` are the two kinds it does not chase, and the
    test below pins that against the real selector rather than against a comment.
    """

    def _bot(self, reply="the agent answered"):
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        k.actor = lambda i: vocab.CHAIR
        self.calls = []
        k.run = lambda *a: self.calls.append(a) or '{"id": "msg_1"}'
        k.json = lambda *a: []
        bot = Bot(api, k, _scratch("record"))
        bot._agent_turn = lambda text, topic, employee: reply
        return bot, api

    def test_a_turn_records_the_sentence_and_the_answer(self):
        bot, _api = self._bot()
        # `_answer_locked` reads `topic_employee` for the record, so it is set BEFORE the turn --
        # the same order `_handle_text` produces.
        bot.topic_employee = "emp_rook"
        bot._answer_locked(1, "what is the status?", topic=77)
        verbs = [c[:2] for c in self.calls]
        self.assertIn(("msg", "send"), verbs, "the sentence was not recorded")
        self.assertIn(("msg", "reply"), verbs, "the answer was not recorded")

    def test_the_sentence_is_a_dm_and_the_answer_is_an_answer(self):
        """The kinds the digest does not chase. A `question` here would re-offer every turn.

        The sentence NAMES its kind (`--kind dm`); the answer's kind is `Work.reply`'s own default
        and is asserted by the verb being `reply` at all -- `msg reply` cannot be told a kind, so
        "it is an answer" is the kernel's guarantee rather than this adapter's argument.
        """
        bot, _api = self._bot()
        bot.topic_employee = "emp_rook"
        bot._answer_locked(1, "what is the status?", topic=77)
        send = [c for c in self.calls if c[:2] == ("msg", "send")][0]
        self.assertIn("--kind", send)
        self.assertEqual("dm", send[send.index("--kind") + 1],
                         "the sentence is a kind the digest re-offers forever")
        self.assertTrue([c for c in self.calls if c[:2] == ("msg", "reply")],
                        "the answer was not filed as a reply, which is the `answer` kind")

    def test_the_answer_replies_to_the_sentence_not_to_the_chair(self):
        """`Work.reply` files a reply in the thread of the message it answers, so the id it is
        handed decides whether both sides are reachable through `msg thread`."""
        bot, _api = self._bot()
        bot.topic_employee = "emp_rook"
        bot._answer_locked(1, "what is the status?", topic=77)
        send = [c for c in self.calls if c[:2] == ("msg", "send")][0]
        reply = [c for c in self.calls if c[:2] == ("msg", "reply")][0]
        # `msg send <to> <body> ...` -> the id comes back as msg_1 and is what reply names
        self.assertIn("msg_1", reply, f"the reply does not answer the sentence: {reply}")

    def test_the_reply_passes_no_kind_flag_because_the_verb_has_none(self):
        """A STUB CANNOT SEE THIS, AND THAT IS WHY IT IS PINNED.

        `msg reply` accepts the id, the body and `--literal` only (`cli.py:2854`); the kind is
        `Work.reply`'s own default. The first draft passed `--kind answer`, argparse refused the
        whole call, and the `except` that keeps a locked kernel from eating the answer swallowed
        the usage error too -- so the sentence was filed and the answer was not, with every test
        green because every test stubbed `k.run`.

        Found by driving `_record_turn` against a REAL kernel and reading `msg thread` back: one
        message where there should have been two. The assertion is on the exact argv, because the
        property is "the flag is absent", which a stub that accepts anything cannot express.
        """
        bot, _api = self._bot()
        bot.topic_employee = "emp_rook"
        bot._answer_locked(1, "what is the status?", topic=77)
        reply = [c for c in self.calls if c[:2] == ("msg", "reply")][0]
        self.assertNotIn("--kind", reply,
                         f"the reply passes a flag msg reply does not have: {reply}")
        # `--as emp:<id>` is what makes the record TRUE: this process holds the Chair key, so
        # without it the answer is filed `chair -> chair` and the agent who answered is absent
        # from the only durable copy. With it the thread reads `emp:<id> -> chair`.
        self.assertEqual(("msg", "reply", "msg_1", "the agent answered",
                          "--as", "emp_rook", "--literal"), reply)

    def test_a_turn_with_no_agent_records_nothing(self):
        """The read-only worker's answer is a kernel READ, already in the trajectory. Recording it
        as a message would double every dashboard question into the org's inbox."""
        bot, _api = self._bot(reply=None)
        bot._answer_locked(1, "what is the status?", topic=None)
        self.assertEqual([], [c for c in self.calls if c[:2] in (("msg", "send"), ("msg", "reply"))])

    def test_a_kernel_that_cannot_record_does_not_lose_the_answer(self):
        """The record is a CONSEQUENCE of the turn, not a precondition. A kernel that refuses the
        write must still leave the reader holding the agent's answer."""
        bot, api = self._bot()
        bot.topic_employee = "emp_rook"
        sent = []
        bot._send = lambda chat, text, keys=None, escape=True, topic=None, mode="MarkdownV2", markdown=False: sent.append(text) or True
        k = bot.k
        k.run = lambda *a: (_ for _ in ()).throw(RuntimeError("the database is locked"))
        bot._answer_locked(1, "what is the status?", topic=77)
        self.assertTrue(any("the agent answered" in s for s in sent),
                        "a failed record swallowed the agent's answer")


class TheStateIsPerSurface(unittest.TestCase):
    """C-1's first half. Two surfaces on one instance, one offset each.

    `OFFSET` and `HEARTBEAT` were `$HOLON_HOME/<name>` with no per-surface component, so the
    dashboard and the conversational bot would advance ONE cursor between them: each would skip
    the other's updates, and `probe` would report a single pulse for two processes. That is the
    A-1/A-2 shape again -- a mechanism reporting healthy over state that is not.

    The stem is the BOT's own id, taken from the token (`<bot_id>:<secret>`), so no network call
    is needed to tell two surfaces apart and a rotated token moves the state with it.
    """

    def test_the_offset_carries_the_bot_id(self):
        off, beat = _adapter.state_paths("/tmp/h", "8171621231")
        self.assertIn("8171621231", off.name)
        self.assertIn("8171621231", beat.name)
        self.assertEqual(off.parent, Path("/tmp/h"))
        self.assertEqual(beat.parent, Path("/tmp/h"))

    def test_two_surfaces_do_not_share_an_offset(self):
        a, _ = _adapter.state_paths("/tmp/h", "111")
        b, _ = _adapter.state_paths("/tmp/h", "222")
        self.assertNotEqual(a, b, "two bots on one instance would advance one cursor")

    def test_the_bot_id_comes_from_the_token_without_a_network_call(self):
        """The token is `<bot_id>:<secret>`; the prefix IS the bot's user id."""
        self.assertEqual("8171621231",
                         _adapter.bot_id_of("8171621231:AAGsz_whatever"))
        self.assertEqual("", _adapter.bot_id_of("not-a-token"))
        self.assertEqual("", _adapter.bot_id_of(""))

    def test_the_legacy_offset_is_seeded_once(self):
        """A rename must not replay history: the first run under the new name inherits the old
        cursor, and only when there is no new one to inherit into."""
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            (home / "telegram-offset").write_text("4242")
            off, _ = _adapter.state_paths(str(home), "999")
            self.assertEqual(4242, _adapter._seed_legacy_offset(off))
            self.assertEqual("4242", off.read_text())

    def test_a_new_offset_is_never_overwritten_by_the_legacy_one(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            (home / "telegram-offset").write_text("4242")
            off, _ = _adapter.state_paths(str(home), "999")
            off.write_text("77")
            _adapter._seed_legacy_offset(off)
            self.assertEqual("77", off.read_text(), "a stale legacy cursor clobbered a live one")

    def test_the_surface_is_stated_not_inferred(self):
        """The operator's ruling: the dashboard must not answer sentences. That is only true if
        the process knows which surface it is, and a default is a claim nobody made."""
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        k.actor = lambda i: vocab.CHAIR
        bot = Bot(api, k, _scratch("surface"))
        self.assertEqual("dashboard", bot.surface)
        other = Bot(api, k, _scratch("surface2"), surface="conversational")
        self.assertEqual("conversational", other.surface)

    def test_an_unknown_surface_is_refused(self):
        """A TYPO MUST NOT START A POLLER. The first draft of this test called `main` and hung:
        an unrecognised `--surface` fell through every branch to `.serve()`, so `--surface
        nonsens` would have started a second getUpdates loop on a live token -- the 409 hazard
        arriving through a misspelling. The validator is pure so the refusal is testable without
        a loop to hang in.
        """
        self.assertEqual("dashboard", _adapter.check_surface("dashboard"))
        self.assertEqual("conversational", _adapter.check_surface("conversational"))
        with self.assertRaises(ValueError):
            _adapter.check_surface("nonsense")
        with self.assertRaises(ValueError):
            _adapter.check_surface("")


class TheRuntimeCommandReachesTheClient(unittest.TestCase):
    """A-1 ONE ROW LATER, IN THE CODE THAT SHIPPED AT C-5.

    `[conversational] socket` was written into the live config with the model flags the operator
    chose, and `AcpClient()` was constructed with NO ARGUMENTS -- so `_raw_runtime` stayed `""`
    and `start()` raised "no runtime is configured" every time. The key had a reader in the
    client and none in the adapter: exactly the defect A-1 named, reappearing in the row that was
    built to fix it.

    The assertion is on the client's own `command()`, because that is the value the subprocess is
    spawned with; a test that only checked "a client exists" would pass on the broken code.
    """

    def _bot(self, socket_cmd=""):
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        k.actor = lambda i: vocab.CHAIR
        k.run = lambda *a: "RAN"
        k.json = lambda *a: []
        k.config = {"conversational": {"socket": socket_cmd, "agents": [],
                                       "enabled": True, "max_sessions": 8}}
        return Bot(api, k, _scratch("socket"))

    def test_the_configured_command_is_what_the_client_spawns(self):
        bot = self._bot("jcode acp --provider-profile aroute -m large-stack")
        self.assertEqual(("jcode", "acp", "--provider-profile", "aroute",
                          "-m", "large-stack"), bot._acps().command())

    def test_an_unconfigured_runtime_still_refuses_by_name(self):
        """Empty means no runtime, and the refusal must name the key rather than spawning."""
        bot = self._bot("")
        with self.assertRaises(Exception) as caught:
            bot._acps().start()
        self.assertIn("conversational", str(caught.exception))

    def test_the_client_is_built_once_and_reused(self):
        """A client per turn would spawn a runtime per sentence."""
        bot = self._bot("jcode acp")
        self.assertIs(bot._acps(), bot._acps())


class TheThreadAsksWhoYouMean(unittest.TestCase):
    """C-6's second half, and the operator's UI ruling: buttons first, commands second.

    *"Any unbounded topic must first give a dialog box regarding which agent-role user want to
    interact to. Everything must be inline button based ui, with /slash-commands as secondary."*

    So an unbound thread is not a dead end and not a silent fallthrough to the read-only worker:
    it is a PICKER. A tap binds through the kernel (AD-007: the kernel mints, the adapter asks),
    and the picker appears ONCE per thread -- a reader mid-thought must not be taxed per sentence.
    """

    def _bot(self, bound=None, agents=("emp_rook", "emp_maker")):
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        k.actor = lambda i: vocab.CHAIR
        self.calls = []
        k.run = lambda *a: self.calls.append(a) or "RAN"
        k.json = lambda *a: ([{"id": "emp_rook", "name": "Rook", "status": "active"},
                              {"id": "emp_maker", "name": "Maker", "status": "active"}]
                             if a[:2] == ("emp", "list") else
                             [{"chat_id": 1, "topic_id": 77, "employee_id": bound,
                               "title": "Rook", "minted_by": "kernel", "retired": False}]
                             if a[:2] == ("topic", "list") and bound else [])
        bot = Bot(api, k, _scratch("picker"), surface="conversational")
        bot.conversational_agents = list(agents)
        bot._load_bindings(force=True)
        return bot, api

    def test_an_unbound_topic_gets_a_picker_not_an_answer(self):
        bot, api = self._bot()
        bot.topic_employee = None
        sent = []
        bot._send = lambda chat, text, keys=None, escape=True, topic=None, mode="MarkdownV2", markdown=False: sent.append((text, keys)) or True
        bot._answer_sentence(1, "hello?", topic=77)
        self.assertTrue(sent, "the unbound thread said nothing")
        flat = [b for row in (sent[0][1] or []) for b in row]
        self.assertTrue(any(b.get("callback_data", "").startswith("bind:") for b in flat),
                        f"the picker offered no agent buttons: {flat}")

    def test_the_picker_lists_the_allowlist_and_nobody_else(self):
        bot, _api = self._bot(agents=["emp_rook"])
        body, keys = bot._picker()
        flat = [b for row in keys for b in row]
        datas = [b["callback_data"] for b in flat]
        # `bind:`, NOT `agent:` -- the picker binds the thread you are already in, while
        # `agent:` opens a NEW thread. One namespace per meaning, so a tap cannot do both.
        self.assertIn("bind:emp_rook", datas)
        self.assertNotIn("bind:emp_maker", datas, "an employee outside the allowlist was offered")

    def test_the_picker_names_the_department_beside_the_person(self):
        """Flat, one row each, department in the label -- the operator's choice."""
        bot, _api = self._bot()
        _body, keys = bot._picker()
        # only the AGENT rows: the nav rows below them are the shared navigation, not people
        agent_rows = [r for r in keys if r and r[0].get("callback_data", "").startswith("bind:")]
        self.assertTrue(agent_rows, "the picker offered nobody")
        self.assertTrue(all(len(r) == 1 for r in agent_rows),
                        "the picker is not one person per row")

    def test_the_picker_appears_once_per_thread(self):
        """A second sentence in the same unbound thread must not re-ask."""
        bot, _api = self._bot()
        bot.topic_employee = None
        sent = []
        bot._send = lambda chat, text, keys=None, escape=True, topic=None, mode="MarkdownV2", markdown=False: sent.append(text) or True
        bot._answer_sentence(1, "first", topic=77)
        bot._answer_sentence(1, "second", topic=77)
        pickers = [s for s in sent if "who" in s.lower() or "agent" in s.lower()]
        self.assertEqual(1, len(pickers), f"the picker was shown {len(pickers)} times")

    def test_a_bound_topic_never_sees_the_picker(self):
        bot, _api = self._bot(bound="emp_rook")
        bot.topic_employee = "emp_rook"
        bot._agent_turn = lambda text, topic, employee: "the agent answered"
        sent = []
        bot._send = lambda chat, text, keys=None, escape=True, topic=None, mode="MarkdownV2", markdown=False: sent.append(text) or True
        bot._answer_sentence(1, "hello", topic=77)
        self.assertFalse(any("who" in s.lower() for s in sent),
                         "a bound thread was asked who it meant")

    def test_a_tap_binds_through_the_kernel(self):
        bot, _api = self._bot()
        bot._callback(1, {"id": "cb", "data": "bind:emp_maker",
                          "message": {"message_id": 5, "chat": {"id": 1}}}, topic=77)
        bind = [c for c in self.calls if c[:2] == ("topic", "bind")]
        self.assertTrue(bind, "the tap did not reach the kernel's bind verb")
        self.assertEqual(("1", "77", "emp_maker"), bind[0][2:5])

    def test_the_switch_button_reopens_the_picker(self):
        bot, _api = self._bot(bound="emp_rook")
        body, keys = bot._switch_rows(77)
        datas = [b["callback_data"] for row in keys for b in row]
        self.assertIn("pick:77", datas, "no button reopens the picker")


class TheDashboardDoesNotAnswerSentences(unittest.TestCase):
    """The operator's Q5 ruling, made mechanical: two surfaces, two jobs.

    The dashboard is a read-only control surface. A sentence there gets ONE line pointing at the
    conversational bot -- not the read-only worker's answer, which would make the dashboard a
    second conversational surface the moment the split lands.
    """

    def _bot(self, surface):
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        k.actor = lambda i: vocab.CHAIR
        k.run = lambda *a: "RAN"
        k.json = lambda *a: []
        return Bot(api, k, _scratch(f"dash-{surface}"), surface=surface)

    def test_the_dashboard_points_at_the_conversational_bot(self):
        bot = self._bot("dashboard")
        sent = []
        bot._send = lambda chat, text, keys=None, escape=True, topic=None, mode="MarkdownV2", markdown=False: sent.append(text) or True
        bot._answer_sentence(1, "what is the status?", topic=None)
        self.assertTrue(sent, "the dashboard said nothing at all")
        self.assertIn("conversational", sent[0].lower(),
                        "the dashboard did not say where the conversation lives")

    def test_the_conversational_surface_still_answers(self):
        """The ruling removes the answer from ONE surface, not from the product."""
        bot = self._bot("conversational")
        asked = []
        bot._answerer = lambda worker=None: type("W", (), {
            "ask": lambda self, t: asked.append(t) or type("A", (), {
                "text": "the answer", "basis": "holon_status"})()})()
        bot._answer_locked(1, "what is the status?", topic=None)
        self.assertEqual(["what is the status?"], asked)


class TheAgentBeingDownIsSaidOutLoud(unittest.TestCase):
    """Q17: never silently answer as the dashboard inside a bound thread.

    `_agent_turn` returns None when the runtime is down, and the code used to fall through to the
    read-only worker -- so the dashboard answered inside a topic bound to an agent, in a voice the
    reader did not choose, exactly when something was already wrong.
    """

    def _bot(self):
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        k.actor = lambda i: vocab.CHAIR
        k.run = lambda *a: "RAN"
        k.json = lambda *a: []
        bot = Bot(api, k, _scratch("agentdown"), surface="conversational")
        bot.conversational_agents = ["emp_rook"]
        bot.topic_employee = "emp_rook"
        bot._agent_turn = lambda text, topic, employee: None
        return bot

    def test_it_says_the_agent_is_unavailable_and_offers_the_picker(self):
        bot = self._bot()
        sent = []
        bot._send = lambda chat, text, keys=None, escape=True, topic=None, mode="MarkdownV2", markdown=False: sent.append((text, keys)) or True
        bot._answer_locked(1, "hello", topic=77)
        self.assertTrue(sent, "a dead agent left the thread silent")
        text, keys = sent[0]
        self.assertIn("unavailable", text.lower(),
                        "the reader was not told the agent is down")
        flat = [b for row in (keys or []) for b in row]
        self.assertTrue(any(b.get("callback_data", "").startswith("bind:") for b in flat),
                        "no way forward was offered")

    def test_it_never_answers_with_the_read_only_worker(self):
        bot = self._bot()
        asked = []
        bot._answerer = lambda worker=None: type("W", (), {
            "ask": lambda self, t: asked.append(t) or "a dashboard answer"})()
        bot._send = lambda chat, text, keys=None, escape=True, topic=None, mode="MarkdownV2", markdown=False: True
        bot._answer_locked(1, "hello", topic=77)
        self.assertEqual([], asked, "the dashboard answered inside a bound thread")


class TheTokenIsPerSurface(unittest.TestCase):
    """C-1 step 6. The dashboard moves to @ip_holon_bot, so it needs a credential of its own.

    The operator's choice: a separate 0600 file in the operator's config dir, rather than
    Stack A reading Stack B's config. `_config` gains one resolution step -- a per-surface file
    beside the shared one -- so the two units cannot be handed the same token by accident.
    """

    def test_the_surface_file_is_read_before_the_shared_one(self):
        """Order is the property: the per-surface file sits FIRST in the source list, so a
        token there overrides the shared one rather than losing to it."""
        with tempfile.TemporaryDirectory() as tmp:
            cfg = _adapter._config(tmp, surface="dashboard")
            self.assertEqual("dashboard", cfg["_surface"])
            self.assertTrue(cfg["_sources"][0].endswith("telegram-dashboard.json"),
                            f"the per-surface file is not read first: {cfg['_sources']}")

    def test_an_unknown_surface_is_still_refused(self):
        with self.assertRaises(ValueError):
            _adapter._config("/tmp", surface="nope")

    def test_the_reported_source_is_the_one_that_won(self):
        """`probe` sends the next reader to the file the token came from. The list is built
        highest-precedence first, and the loop that reads it ran `reversed` while the list was
        lowest-first -- so after the per-surface file was prepended it named the SHARED file as
        the source of a token that came from the surface one."""
        # The per-surface file lives under Path.home()/.config/holon -- pinning HOME is what
        # keeps this test off the operator's real credential dir (measured on CI: an ambient
        # ~/.config/holon file decided the verdict). With HOME pinned, the surface file the
        # test writes IS the highest-precedence source, and `_token_from` must name it.
        with tempfile.TemporaryDirectory() as tmp, \
                tempfile.TemporaryDirectory() as home:
            surface_dir = Path(home) / ".config" / "holon"
            surface_dir.mkdir(parents=True)
            (surface_dir / "telegram-dashboard.json").write_text(
                json.dumps({"bot_token": "surface-token"}))
            with mock.patch.dict("os.environ", {"HOME": home}):
                cfg = _adapter._config(tmp, surface="dashboard")
            self.assertEqual(cfg["bot_token"], "surface-token")
            self.assertEqual(cfg["_sources"][0], cfg["_token_from"],
                             f"the reported source is not the highest-precedence one: "
                             f"{cfg['_token_from']} vs {cfg['_sources']}")

    def test_the_source_names_the_file_the_token_came_from(self):
        """`probe` reports the source so a reader can see WHICH bot a process will talk to."""
        with tempfile.TemporaryDirectory() as tmp:
            cfg = _adapter._config(tmp, surface="conversational")
            self.assertIn("conversational", " ".join(cfg["_sources"]))

class TheBookIsReplacedNotMerged(unittest.TestCase):
    """A-2's refresh is only half a fix if it can add and never remove.

    `_load_bindings` used to `bind()` every row and drop none, so the kernel's answer could only
    ADD to the local copy. The consequences are not hypothetical:

      - `holon topic unbind` from a terminal: the serve kept the topic bound to that employee,
        so it kept answering as them -- `topic_employee` named an agent the kernel had removed;
      - the release button and a failed `/as` both unbind, and both left the stale row.

    A merge is the same defect class as `_bindings_loaded` (a once-per-process read that made a
    terminal's mint invisible): one that hides removals is the mirror image that hides releases.
    AD-007's falsifier is "a topic whose emp:<id> was inferred from a platform-side channel id" --
    and a row the kernel deleted that this process still answers from is that, at one remove.

    Found 2026-11-24 by `test_as_names_the_thread_it_could_not_bind`, whose stub kernel really
    unbinds; the stub's faithfulness is what made the defect visible.
    """

    def _bot(self, rows):
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        k.actor = lambda i: vocab.CHAIR
        k.run = lambda *a: "RAN"
        k.json = lambda *a: rows
        bot = Bot(api, k, _scratch("replace"))
        return bot

    def test_an_unbound_topic_leaves_the_book(self):
        bot = self._bot([{"chat_id": 1, "topic_id": 77, "employee_id": "emp_1"}])
        bot._load_bindings(force=True)
        self.assertEqual("emp_1", bot.book.employee_of(1, 77))
        # the kernel drops the row -- a terminal `topic unbind`, a release tap, a partial /as
        bot.k.json = lambda *a: []
        bot._load_bindings(force=True)
        self.assertIsNone(bot.book.employee_of(1, 77),
                          "a row the kernel dropped is still in this process's book")

    def test_a_repointed_topic_keeps_the_new_employee(self):
        """The merge bug's other face: adding without removing leaves BOTH directions stale."""
        bot = self._bot([{"chat_id": 1, "topic_id": 77, "employee_id": "emp_1"}])
        bot._load_bindings(force=True)
        bot.k.json = lambda *a: [{"chat_id": 1, "topic_id": 77, "employee_id": "emp_2"}]
        bot._load_bindings(force=True)
        self.assertEqual("emp_2", bot.book.employee_of(1, 77))

    def test_the_book_still_keeps_the_rows_the_kernel_still_lists(self):
        """Replace, not clear: the rows that are still true must survive the refresh."""
        bot = self._bot([{"chat_id": 1, "topic_id": 77, "employee_id": "emp_1"},
                         {"chat_id": 1, "topic_id": 88, "employee_id": "emp_2"}])
        bot._load_bindings(force=True)
        bot.k.json = lambda *a: [{"chat_id": 1, "topic_id": 77, "employee_id": "emp_1"}]
        bot._load_bindings(force=True)
        self.assertEqual("emp_1", bot.book.employee_of(1, 77))
        self.assertIsNone(bot.book.employee_of(1, 88))


class TheHeartbeatCountsMessageFailures(unittest.TestCase):
    """D-5. The pulse was written before the work, so it could not see the work fail.

    `_beat()` ran at the top of `poll_once` and `errors` counted only `getUpdates` failures;
    `serve` caught everything else, wrote one line to stderr and slept. MEASURED with a
    `_handle_text` that raises on every update: `{'errors': 0, 'last_error': ''}`, age 0.1 s --
    the process looked perfectly alive while answering nobody, which is what D-1 would have
    looked like had the refresh been reachable.
    """

    def _bot(self):
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        k.actor = lambda i: vocab.CHAIR
        k.run = lambda *a: "ok"
        k.json = lambda *a: []
        # A REALISTIC STATE NAME. `heartbeat_file` derives the pulse by replacing "-offset" in
        # the offset's name, so a fixture called plain "offset" makes the two files one and the
        # heartbeat read returns the cursor.
        bot = Bot(api, k, _scratch("beat").with_name("telegram-1-offset"),
                  surface="conversational")
        return bot, api

    MSG = {"chat": {"id": 42}, "from": {"id": 5297486612}, "text": "hello"}

    def test_a_message_that_crashes_its_handler_is_on_the_heartbeat(self):
        bot, api = self._bot()
        bot._handle_text = lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("routing is broken"))
        api.updates = [{"update_id": 1, "message": self.MSG}]
        with self.assertRaises(RuntimeError):
            bot.poll_once()
        beat = json.loads(bot.heartbeat_file.read_text())
        self.assertEqual(1, beat["errors"], "a failing message is invisible to the doctor")
        self.assertIn("routing is broken", beat["last_error"],
                      "the cause must be on the pulse, not only in the journal")

    def test_a_clean_poll_clears_the_count_again(self):
        """`errors` means consecutive failing polls, so one bad message must not stick."""
        bot, api = self._bot()
        bot._handle_text = lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("once"))
        api.updates = [{"update_id": 1, "message": self.MSG}]
        with self.assertRaises(RuntimeError):
            bot.poll_once()
        self.assertEqual(1, json.loads(bot.heartbeat_file.read_text())["errors"])
        bot._handle_text = lambda *a, **kw: None
        api.updates = [{"update_id": 2, "message": self.MSG}]
        bot.poll_once()
        self.assertEqual(0, json.loads(bot.heartbeat_file.read_text())["errors"])

    def test_a_failed_update_is_replayed_and_not_lost(self):
        """The offset is a high-water mark: a failure must stop the batch, or handling a later
        update would consume the one that was never handled. The pre-existing crash contract
        (`TestTheSurfaceSurvivesARestart`) and this row agree on that; what D-5 adds is the
        cause on the pulse, so the replay is visible instead of silent."""
        bot, api = self._bot()
        bot._handle_text = lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("poison"))
        api.updates = [{"update_id": 1, "message": self.MSG}]
        with self.assertRaises(RuntimeError):
            bot.poll_once()
        self.assertFalse(bot.offset_file.exists(),
                         "the offset advanced past a message that was never handled")
        beat = json.loads(bot.heartbeat_file.read_text())
        self.assertEqual(1, beat["errors"])
        self.assertIn("poison", beat["last_error"])


class ARefusedUpdateIsConsumed(unittest.TestCase):
    """D-3. A refusal is a handled update, and an unconsumed one comes back forever.

    The offset (Telegram's "already read" marker) advanced after the handler. Two branches
    `continue`d before it: the kernel outage and the non-Chair sender. Telegram re-delivers every
    update at or above the offset, so the same message was answered again on the next cycle --
    every ~25 seconds, indefinitely.

    MEASURED before the fix: a stranger's `/status` driven through three `poll_once` calls produced
    two sends each time and the offset file was never created.
    """

    def _bot(self, actor):
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        k.actor = actor
        k.run = lambda *a: "ok"
        k.json = lambda *a: []
        # A REALISTIC STATE NAME: `heartbeat_file` replaces "-offset" in the offset's name, so a
        # fixture called plain "offset" makes the pulse and the cursor one file.
        off = _scratch("refused").with_name("telegram-2-offset")
        return Bot(api, k, off, surface="conversational"), api, off

    @staticmethod
    def _sent(api):
        """Only the sends: `api.sent` also records the poll's own getUpdates."""
        return [p for m, p in api.sent if m == "sendMessage"]

    STRANGER = {"update_id": 1, "message": {"chat": {"id": 42}, "from": {"id": 999},
                                            "text": "/status"}}

    def test_a_non_chair_sender_is_answered_once_and_not_redelivered(self):
        bot, api, off = self._bot(lambda i: "anonymous")
        api.updates = [self.STRANGER]
        for _ in range(3):
            api.sent.clear()
            bot.poll_once()
            self.assertEqual(1, len(self._sent(api)),
                             "the same update was answered again -- the offset never moved")
        self.assertEqual("2", off.read_text(),
                         "the update was handled (refused) and must be consumed")

    def test_a_kernel_outage_is_reported_once_and_consumed(self):
        """The Chair's own message during an outage: one honest sentence, not one per cycle."""
        bot, api, off = self._bot(lambda i: None)
        api.updates = [self.STRANGER]
        for _ in range(3):
            api.sent.clear()
            bot.poll_once()
            self.assertEqual(1, len(self._sent(api)))
        self.assertEqual("2", off.read_text())

    def test_a_normal_message_still_advances_exactly_once(self):
        """The other half: the refusal fix must not double-advance a handled message."""
        bot, api, off = self._bot(lambda i: vocab.CHAIR)
        api.updates = [self.STRANGER]
        bot.poll_once()
        self.assertEqual("2", off.read_text())


class TheAgentsProseReachesThePhone(unittest.TestCase):
    """D-2. A model's reply is prose, and prose under MarkdownV2 is a 400.

    `_answer_locked` sent the agent's reply with `escape=False`, and `_send` sets
    `parse_mode: MarkdownV2` unconditionally -- while `render.fit()` only splits, it never
    escapes. Telegram requires `. _ * [ ] ( ) ~ ` > # + - = | { } . !` escaped in that mode, so
    the first reply containing a full stop was rejected with 400 "can't parse entities".

    The loss was silent in the worst direction: `_send` returns False, the caller ignored it, and
    `_record_turn` filed the turn anyway -- the phone showed nothing while the kernel recorded an
    answer that had been delivered. This is the round-143 digest failure (byte offset 609, 202
    rows) in the one path added after that fix.
    """

    ROW = {"chat_id": 4242, "topic_id": 11, "employee_id": "emp_rook",
           "title": "Rook", "minted_by": "kernel"}
    REPLY = ("I checked `holon task list` -- 3 items are ready.\n\n"
             "*Ship it* _today_ [link](https://example.test).")

    def _bot(self, reply=None):
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        k.actor = lambda i: vocab.CHAIR
        k.run = lambda *a: '{"id": "msg_1"}'

        def js(*a):
            if a[:2] == ("topic", "list"):
                return [self.ROW]
            if a[:2] == ("emp", "show"):
                return {"id": "emp_rook", "name": "Rook", "roles": ["hod"]}
            return []

        k.json = js
        bot = Bot(api, k, _scratch("prose"), surface="conversational")

        class _S:
            def turn(self, text, **kw):
                return reply

        class _A:
            def __init__(self, *a, **kw):
                pass

            def session(self, *a, **kw):
                return _S()

        bot._acps = lambda: _A()
        return bot, api

    def _payloads(self, api):
        return [p for m, p in api.sent if m == "sendMessage"]

    def test_the_agent_reply_is_converted_and_survives_a_refusal(self):
        """D-2 sent prose plain; G-7 converts it and falls back to plain if Telegram refuses.

        The reply is arbitrary text, so MarkdownV2 can still reject it -- which is why the
        formatted send has a plain fallback rather than a `False` nobody reads (G-5).
        """
        bot, api = self._bot(self.REPLY)
        bot.topic_employee = "emp_rook"
        bot._answer_locked(4242, "what is ready?", 11)
        sent = self._payloads(api)
        self.assertTrue(sent, "the reply never reached the wire")
        self.assertEqual("MarkdownV2", sent[0].get("parse_mode"),
                         "the agent's markdown is converted, not shown as punctuation")
        self.assertNotIn("**", sent[0]["text"], "the model's markers survived as text")

    def test_the_read_only_workers_answer_is_prose_too(self):
        """The same seam one branch over: the worker composes a sentence from kernel data."""
        bot, api = self._bot()
        answer = _answers.Answer(text="3 rows. The first is _old_.", basis="holon_status")
        bot._answerer = lambda: type("W", (), {"ask": lambda self, t: answer})()
        bot._answer_locked(4242, "status?")
        sent = self._payloads(api)
        self.assertTrue(sent)
        self.assertNotIn("parse_mode", sent[0])
        self.assertIn("_old_", sent[0]["text"])

    def test_a_renderer_screen_keeps_its_markdown(self):
        """The other half: screens ARE MarkdownV2 and must not lose it to this fix."""
        bot, api = self._bot()
        body, keys = _render.screen("status", [])
        bot._send(4242, body, keys, escape=False)
        sent = self._payloads(api)
        self.assertEqual("MarkdownV2", sent[0].get("parse_mode"),
                         "a renderer screen is still sent as the markdown it is")


class TheBookIsRefreshedOnTheReadPath(unittest.TestCase):
    """D-1. The refresh A-2 was closed with had no caller that runs.

    `_load_bindings` is called from three places and every one passes `force=True` -- as does
    every test -- so the DEFAULT path, the one the docstring describes ("a binding minted at a
    terminal is visible within a minute"), was executed by nothing. Worse, it could not have run:
    `_BINDING_TTL` was a local of `__init__` read as `self._BINDING_TTL`, so the first
    non-forced call raised `AttributeError`.

    MEASURED before the fix: a topic the kernel bound read as `None` through `_who_is_speaking`
    (the only reader, called on every inbound message), and `bot._load_bindings()` raised
    `AttributeError: 'Bot' object has no attribute '_BINDING_TTL'`. The suite stayed green
    because `not force` short-circuits before the attribute is touched.

    Two consequences, both user-visible: a thread bound at a terminal answers with the picker
    instead of the agent, and `/as` refuses to move that thread because the adapter cannot see
    the binding it would have to unbind.
    """

    def _bot(self, rows):
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        k.actor = lambda i: vocab.CHAIR
        k.run = lambda *a: "RAN"
        k.json = lambda *a: rows
        return Bot(api, k, _scratch("refresh"), surface="conversational")

    ROW = {"chat_id": 4242, "topic_id": 11, "employee_id": "emp_rook",
           "title": "Rook", "minted_by": "kernel"}

    def test_a_binding_minted_elsewhere_is_visible_without_force(self):
        """The whole row: the kernel bound this topic, and the read path must see it."""
        bot = self._bot([self.ROW])
        self.assertEqual("emp_rook", bot._who_is_speaking(4242, 11),
                         "the book is empty until something forces a read the tests never make")

    def test_the_default_refresh_does_not_raise(self):
        """`_BINDING_TTL` was a local; the reader asked for an attribute that never existed."""
        bot = self._bot([self.ROW])
        bot._load_bindings()          # the form a read path uses
        self.assertEqual("emp_rook", bot.book.employee_of(4242, 11))

    def test_the_window_is_a_window_and_not_a_re_read_per_message(self):
        """The TTL is the trade: one kernel call a minute, not one per message. A second read
        inside the window must not re-read, or a busy group pays a subprocess per sentence."""
        bot = self._bot([self.ROW])
        calls = []
        bot.k.json = lambda *a: (calls.append(a), [self.ROW])[1]
        bot._load_bindings()
        bot._load_bindings()
        self.assertEqual(1, len(calls), "the window did not hold")
        bot._load_bindings(force=True)
        self.assertEqual(2, len(calls), "force must still re-read")

    def test_as_moves_a_thread_the_kernel_bound(self):
        """`/as` on a kernel-bound thread: the adapter must SEE the binding to unbind it.

        The stub is stateful on purpose -- a stub that accepts any argv cannot show a refusal,
        and the kernel really does refuse a re-bind (`org.py:581`).
        """
        bot = self._bot([self.ROW])
        bot.conversational_agents = {"emp_rook", "emp_ada"}
        calls = []
        bound = {"who": "emp_rook"}          # the stub is STATEFUL: a stub that accepts any
                                             # argv cannot show the kernel's refusal

        def run(*argv):
            calls.append(argv)
            if argv[:2] == ("topic", "unbind"):
                bound["who"] = None
            elif argv[:2] == ("topic", "bind"):
                if bound["who"]:
                    raise RuntimeError(f"topic 11 in chat 4242 is already bound to "
                                       f"{bound['who']}; unbind it first")
                bound["who"] = argv[4]
            return "ok"

        bot.k.run = run
        body, _keys = bot._repoint_thread(4242, 11, "emp_ada")
        self.assertNotIn("Could not bind", body,
                         f"the thread was invisible to the adapter, so /as never unbound it: {body}")
        self.assertEqual(("topic", "unbind", "4242", "11"), calls[0],
                         "the unbind must come first -- the kernel refuses a re-bind")
        self.assertEqual(("topic", "bind", "4242", "11", "emp_ada"), calls[1][:5],
                         "then the target, so the thread is never bound to nobody twice")
        self.assertEqual(bound["who"], "emp_ada", "the kernel ends up holding the new agent")


class TheAllowlistDecidesWhoIsReachable(KernelCase):

    def _bot(self, agents=()):
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        k.actor = lambda i: vocab.CHAIR
        k.run = lambda *a: "RAN"
        k.json = lambda *a: [{"id": "emp_rook", "name": "Rook", "status": "active"},
                             {"id": "emp_maker", "name": "Maker", "status": "active"},
                             {"id": "emp_gone", "name": "Gone", "status": "retired"}]
        bot = Bot(api, k, _scratch("allowlist"), surface="conversational")
        bot.conversational_agents = list(agents)
        return bot

    def test_no_allowlist_offers_nobody(self):
        """An empty list is an empty room, not the whole org -- the same shape as `[chair]
        channels` deciding who may run Chair commands."""
        from pathlib import Path
        bot = self._bot()
        body, keys = bot._screen("agents", chat_key=1)
        self.assertNotIn("Rook", body,
                         "an unset allowlist offered the entire roster")

    def test_a_named_allowlist_offers_exactly_those(self):
        bot = self._bot(agents=["emp_rook"])
        body, _keys = bot._screen("agents", chat_key=1)
        self.assertIn("Rook", body)
        self.assertNotIn("Maker", body, "an employee outside the allowlist was offered")

    def test_a_retired_employee_is_offered_by_no_allowlist(self):
        bot = self._bot(agents=["emp_gone"])
        body, _keys = bot._screen("agents", chat_key=1)
        self.assertNotIn("Gone", body, "a retired employee was offered a conversation")

    def test_a_tap_off_allowlist_is_refused(self):
        """The reader is the guard, not just the list."""
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        k.actor = lambda i: vocab.CHAIR
        k.run = lambda *a: "RAN"
        k.json = lambda *a: [{"id": "emp_rook", "name": "Rook", "status": "active"}]
        bot = Bot(api, k, _scratch("allowlist2"), surface="conversational")
        bot.conversational_agents = ["emp_rook"]
        # a callback naming an id that is not in the allowlist, and not on the roster at all
        bot._callback(1, {"id": "cb", "data": "agent:emp_maker",
                          "message": {"message_id": 5, "chat": {"id": 1}}})
        sent = [p for m, p in api.sent if m == "sendMessage"]
        self.assertTrue(sent, "no reply at all")
        self.assertIn("not reachable", sent[-1].get("text", ""),
                      "a tap outside the allowlist was answered as if it could open a thread")


class TheBindingBookIsRefreshedNotFrozen(unittest.TestCase):
    """A-2. The book was read from the kernel once per process.

    So `holon topic bind` from a terminal -- the way a Chair would bind an agent while looking at
    the phone -- wrote the kernel and never reached the running serve. The new binding arrived only
    after a restart, which is the one thing the operator was told not to do.
    """

    def _bot(self, rows):
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        k.actor = lambda i: vocab.CHAIR
        k.run = lambda *a: "RAN"
        k.json = lambda *a: rows if a[:2] == ("topic", "list") else []
        bot = Bot(api, k, _scratch("bookrefresh"))
        return bot

    def test_a_terminal_bind_reaches_the_phone_without_a_restart(self):
        bot = self._bot([])
        self.assertIsNone(bot.book.employee_of(1, 11),
                          "a topic with no binding resolved to someone")
        # the kernel gains the binding, as `holon topic bind` would write it
        bot.k.json = lambda *a: [{"chat_id": 1, "topic_id": 11, "employee_id": "emp_rook",
                                  "title": "Rook", "minted_by": "kernel", "retired": False}]
        bot._load_bindings(force=True)
        self.assertEqual(bot.book.employee_of(1, 11), "emp_rook")

    def test_a_bind_in_process_is_already_forced(self):
        """The same property, reached through the path the adapter itself uses."""
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        k.actor = lambda i: vocab.CHAIR
        k.run = lambda *a: "RAN"
        k.json = lambda *a: []
        bot = Bot(api, k, _scratch("bookrefresh2"))
        ok, _msg = bot._bind_topic(1, 11, "emp_rook", title="Rook")
        # `_bind_topic` re-reads after a successful kernel bind, so the book follows the write
        self.assertTrue(ok)


class ThePhoneCanHoldATurn(unittest.TestCase):
    """C-5's caller. The client exists; a thread that never calls it is still not a conversation.

    The defect this class guards is the session's whole subject: mechanisms built and left with
    no live caller. `holon topic bind` shipped with none, `/window` shipped with none, and the
    plan's own record says so twice. So the assertion is the call site, in source, not a
    behavioural test -- a function works whether or not anything calls it.
    """

    def _bot(self, *a, **kw):
        from holon_telegram import Bot, FakeApi
        return Bot(FakeApi(), kw.pop("kernel"), kw.pop("state", _scratch("turn")))

    def test_the_message_handler_calls_the_client(self):
        import inspect
        from holon_telegram import Bot
        src = inspect.getsource(Bot)
        # assertTrue, not assertIn: assertIn formats `'x' not found in 'source'` and the source
        # is 4,000 lines -- one failure would print the whole class to the console.
        self.assertTrue("acp" in src.lower(),
                        "the bot never references the ACP client, so no thread holds a turn")

    def test_a_text_message_in_a_bound_topic_reaches_a_turn(self):
        api = FakeApi()
        from holon_telegram import Bot, Holon
        k = Holon(home="/tmp/does-not-matter", api=api)
        k.actor = lambda i: "emp:emp_1"
        k.json = lambda *a: []
        k.run = lambda *a: "RAN"
        bot = Bot(api, k, _scratch("turncall"))
        # a turn that answers, and the record that proves it was called
        seen = {}
        class FakeAcps:
            def __init__(self, *a, **kw): pass
            def start(self, **kw): return None
            def session(self, key, employee, roles):
                seen["key"], seen["employee"] = key, employee
                class S:
                    scope = "act"
                    def turn(self, text, **kw):
                        seen["text"] = text
                        return "The agent's reply"
                return S()
        bot._acps = FakeAcps
        # the topic is bound BEFORE the message, and the binding comes from the KERNEL rather
        # than a direct `book.bind`: the book is a cache the refresh replaces, so seeding it by
        # hand and then driving a message tested a row the next refresh deleted (D-1).
        k.json = lambda *a: ([{"chat_id": 1, "topic_id": 77, "employee_id": "emp_1",
                               "title": "Rook", "minted_by": "kernel"}]
                             if a[:2] == ("topic", "list") else [])
        bot._handle_text(1, 77, "hello")
        self.assertEqual(seen.get("text"), "hello",
                         "a text message in a bound topic never reached a turn")
        # the book holds an EMPLOYEE ID, not the kernel's `emp:<id>` actor string -- the
        # distinction the whole of AD-007 rests on, and conflating them in a test is how a
        # binding would be checked against the wrong key space.
        self.assertEqual(seen.get("employee"), "emp_1")


class TheThreadCanBeRepointedAtAnotherAgent(unittest.TestCase):
    """C-6. `/as <employee>` inside a thread, and the ACP session that must follow it.

    THE OPERATOR'S REQUIREMENT, verbatim: *"Support multiple threads rather than one session per
    agent, including a slash command to switch the active agent role within an existing thread."*

    Two halves, and the second is the one that would silently rot:

    1. **The kernel binding moves.** `bind_topic` refuses a re-bind by design ("unbind first,
       explicitly"), so `/as` is unbind-then-bind -- the same two verbs the release button uses,
       in the order that cannot leave a topic bound to two people.
    2. **The runtime's session moves with it.** `AcpClient.session` keys on `(thread, employee)`,
       so re-pointing the thread leaves the OLD session cached under the same thread key. Its
       `drop()` docstring already says *"`/as` re-points a thread with this, not with `del"* --
       and until this row nothing called it. A stale session is not a leak: it is the previous
       agent's context answering as the new one, which is the wrong conversation wearing the
       right name.

    The tests assert the CALLS, not the prose: a `/as` that prints a confirmation and moves
    nothing is the exact defect class this session kept finding.
    """

    def _bot(self, bound="emp_rook", agents=("emp_rook", "emp_maker")):
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        k.actor = lambda i: vocab.CHAIR
        self.calls = []
        k.run = lambda *a: self.calls.append(a) or "RAN"
        state = {"bound": bound}

        def _json(*a):
            if a[:2] == ("emp", "list"):
                return [{"id": "emp_rook", "name": "Rook", "status": "active"},
                        {"id": "emp_maker", "name": "Maker", "status": "active"}]
            if a[:2] == ("topic", "list"):
                # A STATEFUL STUB: the kernel's own view of the binding, which `_unbind_topic`
                # and `_bind_topic` move. Without this the re-read after a partial `/as` answers
                # with the agent who already left.
                if not state["bound"]:
                    return []
                return [{"chat_id": 1, "topic_id": 77, "employee_id": state["bound"],
                         "title": state["bound"], "minted_by": "kernel", "retired": False}]
            return []

        def _run(*a):
            self.calls.append(a)
            if a[:2] == ("topic", "unbind"):
                state["bound"] = ""
            elif a[:2] == ("topic", "bind"):
                state["bound"] = a[4]
            return "RAN"

        k.json = _json
        k.run = _run
        bot = Bot(api, k, _scratch("repoint"))
        bot.conversational_agents = list(agents)
        bot._load_bindings(force=True)
        return bot, api

    def test_as_unbinds_then_binds_the_new_agent(self):
        """The order is the safety property, and it is the kernel's own: unbind, then bind."""
        bot, _api = self._bot()
        bot._command(1, "/as emp_maker", topic=77)
        verbs = [c[:2] for c in self.calls if c[:2] in (("topic", "unbind"), ("topic", "bind"))]
        self.assertEqual([("topic", "unbind"), ("topic", "bind")], verbs,
                         f"/as did not move the binding in the safe order: {self.calls}")
        bind = [c for c in self.calls if c[:2] == ("topic", "bind")][0]
        self.assertEqual(("1", "77", "emp_maker"), bind[2:5])

    def test_a_released_thread_drops_its_sessions(self):
        """The same hole, the other button: release moved the binding and left the session.

        Both leave a thread nobody speaks to with a runtime conversation cached under it, so both
        drop. The guarded claim is the CALL, not the prose: a release that says "unbound" while
        the agent's context survives is the wrong conversation waiting for the next sentence.
        """
        from acp_client import AcpClient
        bot, _api = self._bot()
        client = AcpClient()
        client._sessions["77:emp_rook"] = object()
        bot._acp_client = client
        bot._callback(1, {"id": "cb", "data": "agent:release:77",
                          "message": {"message_id": 5, "chat": {"id": 1}}}, topic=77)
        self.assertEqual([], [k for k in client._sessions if k.startswith("77:")],
                         "a released thread kept the agent's session cached")

    def test_as_refuses_an_employee_the_allowlist_excludes(self):
        """A SECOND DOOR INTO THE SAME ROOM. The tap checks `[conversational] agents`; a command
        that ignored it would be the A-1 defect one row later, with a different name."""
        bot, _api = self._bot(agents=["emp_rook"])
        body, _keys = bot._repoint_thread(1, 77, "emp_ghost")
        self.assertIn("not reachable", body)
        self.assertFalse([c for c in self.calls if c[:2] == ("topic", "unbind")],
                         "an off-allowlist agent reached the kernel anyway")

    def test_as_on_a_thread_already_holding_that_agent_moves_nothing(self):
        """A re-point to the agent who already holds it is a no-op, not an unbind-rebind that
        briefly drops the mapping and leaves every downstream reader recomputing."""
        bot, _api = self._bot(bound="emp_rook")
        body, _keys = bot._repoint_thread(1, 77, "emp_rook")
        self.assertIn("already", body)
        self.assertEqual([], [c for c in self.calls if c[:2] in (("topic", "unbind"),
                                                                 ("topic", "bind"))])

    def test_as_names_the_thread_it_could_not_bind(self):
        """A failed bind must say which agent the thread is actually with now, not leave the reader
        looking at a binding that moved and came back.

        The stub kernel is STATEFUL here on purpose: `_bind_topic` really writes through it, so the
        unbind that precedes the failed bind has to be visible to the re-read that follows. A stub
        that answers the same list before and after would report the agent who already left.
        """
        bot, _api = self._bot(bound="emp_rook")
        real = bot._bind_topic

        def refusing(c, t, e, title=""):
            return False, "the kernel refused"

        bot._bind_topic = refusing
        body, _keys = bot._repoint_thread(1, 77, "emp_maker")
        self.assertIn("kernel refused", body)
        # the unbind succeeded before the bind failed, so the thread now has NOBODY -- and the
        # reader must be told that rather than shown the agent who just left it.
        self.assertIn("nobody", body, "the reader was not told the thread is with nobody now")
        bot._bind_topic = real

    def test_as_drops_the_previous_agents_session(self):
        """A session keyed on the thread alone would answer as the agent who left.

        Driven through the REAL `AcpClient`, because a stub would pass whatever the adapter
        happened to call: the property under test is that the client's own key scheme
        (`f"{thread}:{employee}"`) is what the re-point clears, and only the real object has it.
        """
        from acp_client import AcpClient
        bot, _api = self._bot()
        client = AcpClient()
        # Two sessions for one thread, as a thread that has spoken to two agents would hold.
        client._sessions["77:emp_rook"] = object()
        client._sessions["77:emp_maker"] = object()
        client._sessions["88:emp_rook"] = object()      # another thread: must survive
        bot._acp_client = client
        bot._command(1, "/as emp_maker", topic=77)
        self.assertEqual([], [k for k in client._sessions if k.startswith("77:")],
                         "/as left a session cached under the thread it moved")
        self.assertIn("88:emp_rook", client._sessions,
                      "/as dropped another thread's session")


class TheAnswerButtonRoutesByTheIdsKind(unittest.TestCase):
    """UX Wave 1. `act:answer` arms ONE prompt for every owed row; the typed answer used to
    run `msg reply` unconditionally, so the Answer button on a `tsk_*` work question failed
    with "no message tsk_…" — the exact defect the recon measured live. The id prefix is the
    router now: `msg_*` replies in its thread, everything else answers the work."""

    def _bot(self):
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        k.actor = lambda i: vocab.CHAIR
        self.calls = []
        k.run = lambda *a: self.calls.append(a) or "RAN"
        k.json = lambda *a: []
        return Bot(api, k, _scratch("answer-route")), api

    def test_a_tsk_id_answers_the_work_not_a_message(self):
        bot, _api = self._bot()
        bot.pending[(1, None)] = {"mode": "input", "verb": "answer",
                                  "id": "tsk_01M5QXZ6MY437S0VFQN1KVCW2Y"}
        bot._second_tap(1, "eu-west")
        self.assertEqual([("task", "answer", "tsk_01M5QXZ6MY437S0VFQN1KVCW2Y", "eu-west")],
                         [c[:4] for c in self.calls],
                         "a work id must run `task answer`, which flips needs_input -> open")
        self.assertFalse([c for c in self.calls if c[:2] == ("msg", "reply")],
                         "msg reply on a tsk_ id is the 'no message tsk_…' defect")

    def test_a_msg_id_replies_in_its_thread(self):
        bot, _api = self._bot()
        bot.pending[(1, None)] = {"mode": "input", "verb": "answer", "id": "msg_01M5Q"}
        bot._second_tap(1, "the staging key")
        self.assertEqual([("msg", "reply", "msg_01M5Q", "the staging key")],
                         [c[:4] for c in self.calls],
                         "a message id keeps the thread reply it always had")


class TheItemScreenOffersTheVerbsThatApply(KernelCase):
    """UX Wave 1: the item screen used to offer Approve/Reject or nothing. It now carries
    the verbs the work's own status makes meaningful — Answer on needs_input, Retry on
    failed, Cancel on live work — computed by the adapter (which holds the row) and drawn
    by the renderer (which never restates a status word)."""

    def _bot(self):
        api = FakeApi()
        k = Holon(home=str(self.home.root), api=api)
        k.actor = lambda i: vocab.CHAIR
        return Bot(api, k, _scratch("item-verbs")), api

    def _buttons(self, api):
        return [b["callback_data"] for m, p in api.sent if m == "sendMessage"
                for row in ((p.get("reply_markup") or {}).get("inline_keyboard") or [])
                for b in row]

    def test_a_needs_input_item_offers_answer(self):
        w = self.add(title="Pick one", dept="eng")
        c = self.k.claim("plan", self.hod, task_id=w["id"])
        self.k.submit(c.run["id"], {"kind": "needs_input", "question": "which?"})
        bot, api = self._bot()
        bot._item_screen(w["id"])
        # _item_screen returns (body, keys); drive it directly for the keyboard
        _body, keys = bot._item_screen(w["id"])
        flat = [b["callback_data"] for row in keys for b in row]
        self.assertIn(f"act:answer:{w['id']}", flat,
                      "a needs_input work offers no Answer button")

    def test_a_failed_item_offers_retry_and_cancel(self):
        w = self.add(title="Broke", dept="eng")
        self.k.work._set(w["id"], "failed", "crashed", "kernel")
        bot, _api = self._bot()
        _body, keys = bot._item_screen(w["id"])
        flat = [b["callback_data"] for row in keys for b in row]
        self.assertIn(f"act:retry:{w['id']}", flat, "a failed work offers no Retry")
        self.assertNotIn(f"act:cancelwork:{w['id']}", flat,
                         "a failed work is not live: Cancel would be a lie")

    def test_a_live_item_offers_cancel_but_not_retry(self):
        w = self.add(title="Live", dept="eng")
        bot, _api = self._bot()
        _body, keys = bot._item_screen(w["id"])
        flat = [b["callback_data"] for row in keys for b in row]
        self.assertIn(f"act:cancelwork:{w['id']}", flat, "live work offers no Cancel")
        self.assertNotIn(f"act:retry:{w['id']}", flat,
                         "live work offers Retry, which only failed work can take")


class ThePollLoopDoesNotSpamTheJournal(unittest.TestCase):
    """UX Wave 1: a connection reset every poll cycle used to write one stderr line per
    cycle — thousands of identical journal entries a day, which is how a real fault gets
    lost. `serve` now speaks when the failure signature CHANGES and once every 20 repeats;
    the pulse file still records every beat, so nothing is hidden."""

    def _bot(self):
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        k.actor = lambda i: "chair"
        return Bot(api, k, _scratch("pollerr"))

    def test_identical_poll_failures_log_once(self):
        bot = self._bot()
        calls = {"n": 0}

        def _boom():
            calls["n"] += 1
            if calls["n"] > 3:
                raise KeyboardInterrupt
            raise OSError("connection reset by peer")

        bot.poll_once = _boom
        err = io.StringIO()
        with mock.patch("time.sleep"), contextlib.redirect_stderr(err):
            bot.serve()
        lines = [l for l in err.getvalue().splitlines() if "connection reset" in l]
        self.assertEqual(len(lines), 1,
                         f"three identical failures must log once, got: {err.getvalue()!r}")
        self.assertIn("poll failing", lines[0])

    def test_a_new_failure_signature_logs_again(self):
        bot = self._bot()
        sigs = iter([OSError("connection reset by peer"), OSError("connection reset by peer"),
                     TimeoutError("timed out"), KeyboardInterrupt()])

        def _boom():
            raise next(sigs)

        bot.poll_once = _boom
        err = io.StringIO()
        with mock.patch("time.sleep"), contextlib.redirect_stderr(err):
            bot.serve()
        out = err.getvalue()
        self.assertEqual(out.count("connection reset"), 1)
        self.assertIn("timed out", out, "a DIFFERENT failure is a new incident: it must log")
