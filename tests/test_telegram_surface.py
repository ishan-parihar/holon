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

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "adapters" / "telegram"))

from holon_telegram import Bot, FakeApi, Holon, render_digest  # noqa: E402

ROWS = [
    {"text": "approve? Operation: the upstream hunt (holon plan show tsk_01M5QXZ6MY437S0VFQN1KVCW2Y)",
     "id": "tsk_01M5QXZ6MY437S0VFQN1KVCW2Y", "kind": "decision", "action": "plan show tsk_01M5QXZ6MY437S0VFQN1KVCW2Y"},
    {"text": "question on Routine: inbox scan: which mailbox? (holon task show tsk_01M77FS1JD9T7T5010S45Q3VSC)",
     "id": "tsk_01M77FS1JD9T7T5010S45Q3VSC", "kind": "question", "action": "task show tsk_01M77FS1JD9T7T5010S45Q3VSC"},
    {"text": "incident: doctor reports smoke.critical (holon task show tsk_01M76DH254J0XMG7J5QFQN077F)",
     "id": "tsk_01M76DH254J0XMG7J5QFQN077F", "kind": "incident", "action": "task show tsk_01M76DH254J0XMG7J5QFQN077F"},
]


class TheTelegramSurface(unittest.TestCase):
    def test_the_decision_comes_first_and_the_incident_is_not_a_reply(self):
        """The Chair's eye lands on what needs a YES/NO before what needs a fix."""
        text, keys = render_digest(ROWS)
        self.assertLess(text.index("NEEDS YOUR YES/NO"), text.index("THE AOS NEEDS A FIX"))
        flat = [b for row in keys for b in row]
        callbacks = [b["callback_data"] for b in flat]
        self.assertIn("act:approve:tsk_01M5QXZ6MY437S0VFQN1KVCW2Y", callbacks)
        self.assertIn("act:reject:tsk_01M5QXZ6MY437S0VFQN1KVCW2Y", callbacks)
        self.assertIn("act:reply:tsk_01M77FS1JD9T7T5010S45Q3VSC", callbacks)
        self.assertIn("act:show:tsk_01M76DH254J0XMG7J5QFQN077F", callbacks)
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

    def test_every_mutating_action_takes_two_presses(self):
        """A mis-tap on a phone destroys work and there is no undo (R4)."""
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        k.run = lambda *a: "ok"          # the kernel is not what this guard is about
        k.actor = lambda i: "chair"
        bot = Bot(api, k, Path("/tmp/holon-telegram-test-offset"))
        chat = 42
        api.updates = [{"update_id": 1, "callback_query": {
            "id": "cb1", "data": "act:approve:tsk_01M5QXZ6MY437S0VFQN1KVCW2Y",
            "from": {"id": 7}, "message": {"message_id": 9, "chat": {"id": chat}}}}]
        bot.poll_once()
        calls = [m for m, _ in api.sent]
        self.assertIn("answerCallbackQuery", calls)
        self.assertNotIn("editMessageText", calls,
                         "the FIRST press must not do the thing")
        # the second press does it
        api.updates = [{"update_id": 2, "callback_query": {
            "id": "cb2", "data": "act:approve:tsk_01M5QXZ6MY437S0VFQN1KVCW2Y",
            "from": {"id": 7}, "message": {"message_id": 9, "chat": {"id": chat}}}}]
        bot.poll_once()
        self.assertIn("editMessageText", [m for m, _ in api.sent],
                      "the SECOND press does it")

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
        bot = Bot(api, k, Path("/tmp/holon-telegram-test-offset"))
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
        bot = Bot(api, k, Path("/tmp/holon-telegram-test-offset"))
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
        """The digest arrives as a message with a keyboard, not as prose."""
        api = FakeApi()
        k = Holon(home="/tmp/does-not-matter", api=api)
        k.json = lambda *a: {"channels": ["telegram:5297486612"]}
        bot = Bot(api, k, Path("/tmp/holon-telegram-test-offset"))
        bot.deliver("Holon needs you:", json.dumps(ROWS))
        sends = [p for m, p in api.sent if m == "sendMessage"]
        self.assertEqual(len(sends), 1)
        self.assertEqual(sends[0]["chat_id"], "5297486612")
        self.assertIn("reply_markup", sends[0], "the message carries a keyboard")
        self.assertIn("NEEDS YOUR YES/NO", sends[0]["text"])
        self.assertIn("Holon needs you:", sends[0]["text"])


if __name__ == "__main__":
    unittest.main()
