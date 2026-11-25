"""AD-007's minting path: `topic bind` / `topic unbind` / `topic list`.

The invariant this file exists to protect: a topic's `emp:<id>` is **minted by the kernel**. AD-007's
falsifier is "a topic whose emp:<id> was inferred from a platform-side channel id rather than minted
by the kernel" -- so the tests are mostly about what the verb must REFUSE, because every refusal
here is a case where the alternative is a conversation that answers as the wrong agent.
"""

import unittest

from tests.helpers import KernelCase, JD


class ATopicIsBoundByTheKernel(KernelCase):

    def _bind(self, chat=4242, topic=11, emp=None, **kw):
        # `emp=None` means "the default employee", so the empty-employee case passes "" explicitly.
        return self.k.org.bind_topic(chat, topic, self.ceo if emp is None else emp, **kw)

    def test_a_binding_resolves_to_its_employee(self):
        r = self._bind()
        self.assertEqual(r["employee_id"], self.ceo)
        self.assertEqual(r["minted_by"], "kernel", "the adapter must not be able to forge provenance")

    def test_the_row_records_who_minted_it(self):
        """AD-007's falsifier is detectable because the field exists. If a caller could set it, the
        audit line would answer a question it cannot."""
        r = self._bind()
        self.assertEqual(r["minted_by"], "kernel")

    def test_a_bound_topic_reads_back(self):
        self._bind(chat=4242, topic=11)
        got = self.k.org.topic_binding(4242, 11)
        self.assertEqual(got["employee_id"], self.ceo)
        self.assertEqual(got["employee_name"], "Ada", "the reader wants the name beside the id")

    def test_an_unbound_topic_reads_none_not_a_default(self):
        """None means the caller must REFUSE. A default here would make an unbound topic answer as
        somebody -- which is the exact failure AD-007 exists to prevent."""
        self.assertIsNone(self.k.org.topic_binding(4242, 11))
        self.assertIsNone(self.k.org.topic_binding(9999, 99))

    def test_the_same_topic_twice_is_refused(self):
        """A silent re-bind would hand one agent's conversation to another. Unbinding is the
        explicit way to move it, so it must be possible -- and separate."""
        self._bind()
        with self.assertRaises(ValueError) as cm:
            self._bind()
        self.assertIn("already bound", str(cm.exception))
        self.assertEqual(self.k.org.topic_binding(4242, 11)["employee_id"], self.ceo,
                         "a refused re-bind must not move the topic")

    def test_a_topic_cannot_bind_to_nobody(self):
        """An empty employee makes the topic answer as 'somebody'. Refuse, do not guess.

        Called directly rather than through `_bind`, whose `emp=None` means "use the default" --
        routing the None case through that helper tested the helper, not the guard.
        """
        for bad in ("", "   ", None):
            with self.assertRaises(ValueError):
                self.k.org.bind_topic(4242, 11, bad)

    def test_a_topic_cannot_bind_to_a_ghost(self):
        with self.assertRaises(ValueError) as cm:
            self._bind(emp="emp_does_not_exist")
        self.assertIn("no employee", str(cm.exception))

    def test_a_private_chat_cannot_be_bound(self):
        """Telegram omits the topic field in a private chat and may send 0. Binding one would make
        the Chair's own conversation resolve to an employee."""
        for bad in (0, None, -1):
            with self.assertRaises(ValueError):
                self._bind(topic=bad)

    def test_a_retired_employee_cannot_hold_a_topic(self):
        """A conversation with someone who has left should stop, not answer as them."""
        bo = [e for e in self.k.org.employees("eng") if e["name"] == "Bo"][0]["id"]
        self.k.org.fire(bo, reason="leaving")
        with self.assertRaises(ValueError) as cm:
            self._bind(emp=bo)
        self.assertIn("retired", str(cm.exception))

    def test_unbinding_is_idempotent_and_says_which(self):
        """False rather than a raise: a caller retrying a delete is not an error."""
        self._bind()
        self.assertTrue(self.k.org.unbind_topic(4242, 11))
        self.assertFalse(self.k.org.unbind_topic(4242, 11))
        self.assertIsNone(self.k.org.topic_binding(4242, 11))

    def test_two_agents_in_one_group_stay_separate(self):
        """N parallel threads: the whole point of the supergroup topology."""
        eng = [e for e in self.k.org.employees("eng")]
        a, b = eng[0]["id"], eng[-1]["id"]
        self._bind(topic=11, emp=a)
        self._bind(topic=22, emp=b)
        self.assertEqual(self.k.org.topic_binding(4242, 11)["employee_id"], a)
        self.assertEqual(self.k.org.topic_binding(4242, 22)["employee_id"], b)

    def test_the_list_carries_the_name_beside_the_id(self):
        self._bind()
        rows = self.k.org.topic_bindings()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["employee_name"], "Ada")

    def test_a_retired_employee_stops_resolving(self):
        """THE ROW IS KEPT, THE PERSON IS GONE.

        `fire()` sets `status='retired'` -- it does not delete the row -- so `ON DELETE CASCADE`
        never fires. A lookup that only checked for the row's existence would go on answering as
        someone who left. The binding is the record of what was minted; the lookup must say who
        answers NOW, which is nobody.
        """
        eng = [e for e in self.k.org.employees("eng")][0]["id"]
        self._bind(emp=eng)
        self.assertIsNotNone(self.k.org.topic_binding(4242, 11), "the binding exists before")
        self.k.org.fire(eng, reason="leaving")
        self.assertIsNone(self.k.org.topic_binding(4242, 11),
                          "a retired employee's topic still resolved")
        rows = self.k.org.topic_bindings()
        self.assertEqual(len(rows), 1, "the record of the minting must survive")
        self.assertTrue(rows[0]["retired"], "and be marked, not silently dropped")


class TheVerbDeclaresItself(unittest.TestCase):
    """Law 8: every command declares its actor class. A topic binds a conversation to an agent's
    authority, so it is the Chair's, not an employee's."""

    def test_bind_is_chair_only(self):
        from holon.cli import REGISTRY
        cmd = [c for c in REGISTRY if tuple(c.path) == ("topic", "bind")]
        self.assertEqual(len(cmd), 1, "the verb is not registered")
        from holon.core import vocab
        self.assertEqual(cmd[0].actor, vocab.CHAIR)

    def test_list_is_a_read(self):
        from holon.cli import REGISTRY
        cmd = [c for c in REGISTRY if tuple(c.path) == ("topic", "list")]
        self.assertEqual(len(cmd), 1)
        self.assertFalse(cmd[0].mutates, "the adapter must read this without a write door")


class AnUnmigratedInstanceReadsEmpty(unittest.TestCase):
    """`--mode ro` skips `migrate`, so a read-only reader of a pre-0041 instance hits "no such
    table". That must answer "nothing bound", not crash with a raw OperationalError that reads as a
    kernel fault. Measured 2026-11-24 on the live instance."""

    def test_a_missing_table_reads_empty(self):
        import sqlite3
        from holon.execution.org import Org
        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        conn.execute("CREATE TABLE employees (id TEXT, name TEXT)")
        org = Org.__new__(Org)
        org.conn = conn
        self.assertEqual(org.topic_bindings(), [])
        self.assertIsNone(org.topic_binding(1, 2))


class ABindingIsInTheKernelNotInTheProcess(unittest.TestCase):
    """Round 148. A PEER SESSION RAN `git reset` AND ERASED 1,000+ LINES OF UNCOMMITTED WORK.

    What survived was what the KERNEL held, not what a process held. That is the whole argument
    for AD-007 putting the binding in `work.db` rather than in a JSON file beside the adapter's
    offset: a file is lost with the tree, a row is not.

    This test drives the property that mattered on the day: a binding written through the kernel
    reads back through a SECOND `Org` on the same database, with nothing shared but the file.
    """

    def test_topic_bindings_survive_the_kernel(self):
        import sqlite3
        import tempfile
        from pathlib import Path

        from holon.core import db as core_db
        from holon.core.paths import Home
        from holon.execution.org import Org

        # `Home` re-roots into the runtime's own tmp, so the instance root is `home.root` and not
        # the directory handed to it -- deriving the db path from the argument instead is how the
        # first version opened a database that could not exist.
        home = Home(Path(tempfile.mkdtemp(prefix="holon-binding-")))
        home.work_db.parent.mkdir(parents=True, exist_ok=True)
        conn = core_db.connect(home.work_db)
        core_db.migrate(conn, "work")
        conn.row_factory = sqlite3.Row
        org = Org(conn, "chair")
        org.bootstrap()

        emp = org.hire(name="Rook", title="Head", dept="executive", job_description="x",
                       slot="ceo", driver="fake", reason="test", status="active")["id"]
        org.bind_topic(4242, 11, emp, title="Rook")

        # a second connection, nothing shared but the database file
        conn.close()
        conn2 = core_db.connect(home.work_db)
        conn2.row_factory = sqlite3.Row
        again = Org(conn2, "chair")
        got = again.topic_binding(4242, 11)
        self.assertIsNotNone(got, "the binding did not survive a new connection")
        self.assertEqual(got["employee_id"], emp)
        self.assertEqual(got["minted_by"], "kernel")



if __name__ == "__main__":
    unittest.main()
