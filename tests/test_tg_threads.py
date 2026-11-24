"""T-3. The conversation primitives: the key, the binding, the lease.

Three mechanisms ported from hermes-agent and rewritten for this adapter. Each test names the
hermes source it came from, because a port nobody can trace is a port nobody can review.
"""

import importlib.util
import sys
import threading
import time
import unittest
from pathlib import Path

_here = Path(__file__).resolve().parent
sys.path.insert(0, str(_here.parent / "adapters" / "telegram"))
import threads as T  # noqa: E402


class TheKeyIdentifiesOneConversation(unittest.TestCase):
    """From hermes `gateway/session.py:723` `build_session_key`, reduced to Telegram's ids."""

    def test_a_topic_and_a_private_chat_are_different_conversations(self):
        self.assertNotEqual(T.conversation_key(4242, 11), T.conversation_key(4242, None))

    def test_two_topics_of_one_group_are_different_conversations(self):
        """The whole point: one group, N agents, N independent threads."""
        self.assertNotEqual(T.conversation_key(4242, 11), T.conversation_key(4242, 22))

    def test_the_same_topic_is_the_same_conversation(self):
        self.assertEqual(T.conversation_key(4242, 11), T.conversation_key(4242, 11))

    def test_a_missing_topic_normalises_to_none_not_zero(self):
        """Telegram omits the field in a private chat and may send 0. Both mean 'no topic', and
        they must not become two different conversations."""
        self.assertEqual(T.conversation_key(4242, 0), T.conversation_key(4242, None))
        self.assertEqual(T.conversation_key(4242, ""), T.conversation_key(4242, None))

    def test_the_key_is_a_tuple_of_ints(self):
        """It is a dict key and a serialised value; a str id would compare wrong if a caller
        passed '4242' from a JSON round-trip."""
        k = T.conversation_key("4242", "11")
        self.assertEqual(k, (4242, 11))
        self.assertTrue(all(isinstance(x, int) for x in k))


class AD007TheBindingIsKernelMinted(unittest.TestCase):
    """AD-007: the topic -> employee map is minted by the kernel, never inferred here."""

    def setUp(self):
        self.book = T.BindingBook()

    def test_a_topic_with_no_binding_resolves_to_nothing(self):
        """Not to the Chair, not to a default employee. `None` means the caller must refuse."""
        self.assertIsNone(T.resolve(self.book, 4242, 11))
        self.assertIsNone(self.book.employee_of(4242, 11))

    def test_a_private_chat_has_no_binding_by_design(self):
        """A private chat is the Chair's own conversation and the kernel already said so."""
        self.book.bind(4242, 11, "emp_1")
        self.assertIsNone(T.resolve(self.book, 4242, None))

    def test_a_bound_topic_resolves_to_its_employee(self):
        self.book.bind(4242, 11, "emp_1", title="Rook")
        self.assertEqual(T.resolve(self.book, 4242, 11), "emp_1")

    def test_an_empty_employee_is_refused(self):
        """A binding that renders as 'somebody' is worse than no binding: it looks resolved."""
        with self.assertRaises(ValueError):
            self.book.bind(4242, 11, "   ")

    def test_a_private_chat_cannot_be_bound(self):
        with self.assertRaises(ValueError):
            self.book.bind(4242, None, "emp_1")

    def test_two_employees_in_one_group_stay_separate(self):
        """N agents at once, each with its own thread."""
        self.book.bind(4242, 11, "emp_1", title="Rook")
        self.book.bind(4242, 22, "emp_2", title="Iris")
        self.assertEqual(T.resolve(self.book, 4242, 11), "emp_1")
        self.assertEqual(T.resolve(self.book, 4242, 22), "emp_2")

    def test_the_topics_of_one_employee_are_listable(self):
        """The Chair needs to find every thread an agent holds."""
        self.book.bind(4242, 11, "emp_1")
        self.book.bind(5151, 33, "emp_1")
        self.book.bind(4242, 22, "emp_2")
        self.assertEqual(sorted(self.book.topics_of("emp_1")), [(4242, 11), (5151, 33)])

    def test_unbinding_removes_it_from_both_indexes(self):
        self.book.bind(4242, 11, "emp_1")
        self.book.unbind(4242, 11)
        self.assertIsNone(self.book.get(4242, 11))
        self.assertEqual(self.book.topics_of("emp_1"), [])

    def test_a_rebind_replaces_rather_than_duplicates(self):
        """A topic re-pointed at another employee must not leave the old one listed."""
        self.book.bind(4242, 11, "emp_1")
        self.book.bind(4242, 11, "emp_2")
        self.assertEqual(self.book.employee_of(4242, 11), "emp_2")
        self.assertEqual(self.book.topics_of("emp_1"), [])
        self.assertEqual(len(self.book), 1, "a rebind duplicated the topic")

    def test_a_binding_marks_itself_kernel_minted(self):
        """The fact that matters: a binding the book holds carries `kernel`.

        THIS REPLACED A TEST THAT ASSERTED A PARAMETER COULD VARY. The old version called
        `bind(..., minted_by="operator")` and read it back -- proving the argument works, which is
        a test of Python rather than of a rule. No production caller passes a value: the adapter
        reads the field back from the kernel and defaults to `kernel`, and the kernel hardcodes it,
        so nothing can vary. Keep the fact, drop the dead exercise of the parameter.
        """
        b = self.book.bind(4242, 11, "emp_1")
        self.assertEqual(b.minted_by, "kernel")
        self.assertEqual(b.employee, "emp_1")


class TheLeaseSerialisesOneConversation(unittest.TestCase):
    """From hermes `gateway/turn_lease.py`, rewritten on `threading` (holon has no asyncio)."""

    def test_two_conversations_do_not_block_each_other(self):
        """The promise of parallel threads: one slow agent must not stall the others."""
        lease = T.TurnLease()
        held_a = lease.acquire((1, 11))
        started = time.time()
        held_b = lease.acquire((1, 22), wait=0.5)   # would raise if it had to wait
        self.assertLess(time.time() - started, 0.3)
        held_a.release()
        held_b.release()

    def test_the_same_conversation_serialises(self):
        lease = T.TurnLease()
        held = lease.acquire((1, 11))
        out = []

        def second():
            try:
                lease.acquire((1, 11), wait=0.2)
                out.append("acquired")
            except T.TurnLeaseTimeout:
                out.append("timed out")

        t = threading.Thread(target=second)
        t.start()
        t.join()
        self.assertEqual(out, ["timed out"], "two turns ran at once in one topic")
        held.release()

    def test_a_timed_out_waiter_fails_closed(self):
        """Barging in on timeout would interleave the two turns the lease exists to separate."""
        lease = T.TurnLease()
        held = lease.acquire((1, 11))
        with self.assertRaises(T.TurnLeaseTimeout):
            lease.acquire((1, 11), wait=0.1)
        held.release()

    def test_release_is_idempotent(self):
        lease = T.TurnLease()
        held = lease.acquire((1, 11))
        self.assertTrue(held.release())
        self.assertTrue(held.release(), "a second release must not raise or double-release")

    def test_a_stale_token_cannot_release_someone_elses_lease(self):
        """The identity check hermes makes: a holder that lost the lease must not free the new
        holder's turn, or two turns would run at once."""
        lease = T.TurnLease()
        first = lease.acquire((1, 11), token="a")
        self.assertTrue(lease.release((1, 11), first._inner, "a"))
        second = lease.acquire((1, 11), token="b")
        self.assertFalse(lease.release((1, 11), first._inner, "a"),
                         "a stale token released the new holder's lease")
        second.release()

    def test_the_with_form_releases_on_exception(self):
        lease = T.TurnLease()
        with self.assertRaises(RuntimeError):
            with lease.acquire((1, 11)):
                raise RuntimeError("a turn that raised")
        # re-acquiring must not time out: the lease was freed
        with lease.acquire((1, 11), wait=0.2):
            pass

    def test_the_cap_never_evicts_a_live_lease(self):
        """Evicting a held lease would let a second turn into a live conversation."""
        lease = T.TurnLease(max_entries=2)
        held = lease.acquire((1, 1))
        lease.acquire((1, 2))
        lease.acquire((1, 3))
        # the first is still held, so it must still be exclusive
        with self.assertRaises(T.TurnLeaseTimeout):
            lease.acquire((1, 1), wait=0.1)
        held.release()

    def test_idle_entries_evict_so_the_book_cannot_grow_without_bound(self):
        lease = T.TurnLease(max_entries=4)
        for i in range(20):
            with lease.acquire((1, i), wait=0.1):
                pass
        self.assertLessEqual(len(lease), 4)


if __name__ == "__main__":
    unittest.main()
