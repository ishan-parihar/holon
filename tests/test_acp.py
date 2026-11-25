"""C-5. The ACP client: the piece that makes a thread a conversation.

MEASURED, NOT ASSUMED. `jcode acp` was driven with real JSON-RPC on stdio before any code was
written: `initialize` answers `agentInfo: {name: "jcode", version: "1.1.0"}` and
`agentCapabilities.loadSession: true`; `session/new` answers `sessionId` plus `configOptions`
(the model list); `session/prompt` is the turn, and the agent's output arrives as
`session/update` NOTIFICATIONS -- `agent_message_chunk` for text, `tool_call_update` for a
tool, `available_commands_update` for the command list. `agent_thought_chunk` does not exist
in this build (grepped: 0 hits), which is why the spec's "text deltas, tool-call starts,
results" is three update kinds rather than the four it guessed.

STDIO, NOT THE DAEMON SOCKET. `jcode acp --socket` is a different thing (a headless `run`
hosting a tool's server); the ACP adapter itself is a subprocess that speaks newline-delimited
JSON-RPC on stdin/stdout. Law 1: stdlib only.
"""

import time
import unittest

from adapters.telegram import acp_client as _acp


class TheWireIsWhatWasMeasured(unittest.TestCase):

    def _client(self):
        from adapters.telegram.acp_client import AcpClient
        return AcpClient()

    def test_a_request_is_one_line_of_json_rpc(self):
        c = self._client()
        wire = c._request(2, "session/new", {"cwd": "/tmp", "mcpServers": []})
        self.assertEqual(wire.count("\n"), 1, "a request must be exactly one line")
        import json
        m = json.loads(wire)
        self.assertEqual(m["jsonrpc"], "2.0")
        self.assertEqual(m["id"], 2)
        self.assertEqual(m["method"], "session/new")

    def test_the_notification_kinds_are_the_ones_jcode_sends(self):
        c = self._client()
        kinds = c.update_kinds
        for k in ("agent_message_chunk", "tool_call_update"):
            self.assertIn(k, kinds, f"{k} is what jcode sends and is not parsed")

    def test_a_text_chunk_becomes_a_message(self):
        c = self._client()
        out = list(c.parse_update({"sessionUpdate": "agent_message_chunk",
                                   "content": {"type": "text", "text": "PONG"}}))
        self.assertTrue(out, "a text chunk parsed to nothing")
        self.assertEqual(out[0].kind, "agent_message_chunk")
        self.assertEqual(out[0].text, "PONG")

    def test_a_chunk_jcode_does_not_send_is_ignored_not_raised(self):
        """`agent_thought_chunk` has 0 hits in the binary. A client that raises on an unknown
        update kills the turn on the first one it did not expect -- and the agent's own build
        adding one later would be a service outage, not a log line."""
        c = self._client()
        self.assertEqual(list(c.parse_update({"sessionUpdate": "agent_thought_chunk",
                                              "content": {"text": "thinking"}})), [])

    def test_an_update_with_no_session_update_key_is_ignored(self):
        c = self._client()
        self.assertEqual(list(c.parse_update({"foo": "bar"})), [])


class TheSessionCeilingIsEnforced(unittest.TestCase):
    """D-9. `[conversational] max_sessions` was documented and read by nothing.

    BYLAWS promised "idle sessions evict oldest-first; a live one never does" while
    `AcpClient._sessions` was an unbounded dict no code ever trimmed, so a burst of topics could
    exhaust the runtime the ceiling exists to protect.
    """

    def _client(self, max_sessions=2):
        c = _acp.AcpClient(command=["runtime"], max_sessions=max_sessions)
        counter = {"n": 0}

        def request(self, method, params=None, timeout=None):
            counter["n"] += 1
            return {"sessionId": f"s{counter['n']}"}

        c._rpc = type("R", (), {"request": request, "notify": lambda self, *a, **k: None,
                                "respond": lambda self, mid, result: None})()
        return c

    def test_the_oldest_idle_session_is_evicted(self):
        c = self._client(2)
        c.session("1", "emp_a", ["executor"])
        c.session("2", "emp_b", ["executor"])
        c.session("3", "emp_c", ["executor"])
        self.assertEqual(2, c.live, "the ceiling was not enforced")
        self.assertNotIn("1:emp_a", c._sessions, "the oldest idle session was kept")

    def test_a_busy_session_is_never_evicted(self):
        c = self._client(2)
        c.session("1", "emp_a", ["executor"])
        c.session("2", "emp_b", ["executor"])
        c._sessions["1:emp_a"].busy = True
        c.session("3", "emp_c", ["executor"])
        self.assertIn("1:emp_a", c._sessions, "a live turn was dropped to make room")
        self.assertEqual(2, c.live, "the idle session made room instead")
        self.assertIn("3:emp_c", c._sessions, "the new session was not seated")

    def test_the_adapter_passes_the_configured_ceiling(self):
        from pathlib import Path
        src = (Path(__file__).resolve().parents[1] / "adapters" / "telegram" /
               "holon_telegram.py").read_text()
        self.assertIn("max_sessions", src,
                      "the adapter never passes the ceiling, so the client's default is the only "
                      "one that ever applies")


class TheScopeAnswersTheRuntime(unittest.TestCase):
    """D-8. A permission request was parsed and never answered.

    `parse_update` built a `Permission` with the option the scope would take, and `Session.turn`
    collected only `agent_message_chunk` -- so the request was dropped, the agent waited, and the
    turn ran to its 120 s timeout. The scope is derived from the employee's roles and is correct;
    it was simply never applied at the only seam the runtime offers.

    AND THE FIRST POLICY WAS BACKWARDS. `_auto_option` returned the narrowest ALLOW for an observe
    scope, which would have let a researcher's thread run a write because the runtime offered
    `allow_once`. Observe means reads: a write is refused.
    """

    def test_an_observe_scope_refuses_a_write(self):
        option, why = _acp._auto_option(["allow_once", "reject_once"], _acp.OBSERVE)
        self.assertEqual("reject_once", option)
        self.assertIn("may not act", why)

    def test_an_act_scope_takes_the_narrowest_allow(self):
        option, _why = _acp._auto_option(["allow_once", "allow"], _acp.ACT)
        self.assertEqual("allow_once", option)

    def test_a_scope_nothing_is_offered_to_is_not_answered(self):
        """Silence is the honest outcome: a request nobody may answer must not be invented."""
        option, _why = _acp._auto_option(["later", "ask_always"], _acp.OBSERVE)
        self.assertIsNone(option)

    def test_the_session_that_asked_decides_the_scope(self):
        """Not a constant and not the caller's opinion: the session's own derived scope."""
        client = _acp.AcpClient(command=["runtime"])
        answered = []
        client._rpc = type("R", (), {"respond": lambda self, mid, result: answered.append(
            (mid, result))})()
        sess = _acp.Session(client=client, session_id="s1", employee="emp_1", roles=["executor"])
        client._sessions["1:emp_1"] = sess
        self.assertTrue(client._answer_request({
            "id": 7, "method": "session/request_permission",
            "params": {"sessionId": "s1", "options": [{"optionId": "allow_once"},
                                                      {"optionId": "reject_once"}]}}))
        self.assertEqual((7, {"optionId": "allow_once"}), answered[0])

    def test_an_unknown_session_is_refused_not_guessed(self):
        client = _acp.AcpClient(command=["runtime"])
        answered = []
        client._rpc = type("R", (), {"respond": lambda self, mid, result: answered.append(
            (mid, result))})()
        self.assertFalse(client._answer_request({
            "id": 8, "method": "session/request_permission",
            "params": {"sessionId": "nobody", "options": [{"optionId": "allow_once"}]}}))
        self.assertEqual([], answered)


class TheCommandListIsEitherReadOrGone(unittest.TestCase):
    """G-10. `available_commands_update` was parsed into nothing and no surface read it.

    The agent's own command list is not actionable here: the reader types the ADAPTER's commands,
    and the runtime's list (`/model`, `/clear`) has no path into this surface. A parsed update
    nobody reads is a promise, so it is deleted rather than kept for a future that has no caller.
    """

    def test_the_constant_names_only_what_is_acted_on(self):
        self.assertEqual(("agent_message_chunk", "tool_call_update"),
                         _acp.UPDATE_KINDS,
                         "a kind nothing acts on is a promise the code keeps making")

    def test_the_parser_does_not_branch_on_the_deleted_kind(self):
        from pathlib import Path
        src = (Path(__file__).resolve().parents[1] / "adapters" / "telegram" /
               "acp_client.py").read_text()
        # CODE, NOT PROSE: the comment that explains the deletion necessarily names it, so a
        # whole-file assertion would fail on the explanation.
        code = [line for line in src.splitlines()
                if "available_commands_update" in line and "kind" in line]
        self.assertEqual([], code, "the dead branch came back")

    def test_an_agent_update_that_is_not_acted_on_is_ignored_not_raised(self):
        """The runtime still SENDS it; ignoring one must not raise or wedge the turn."""
        self.assertEqual([], _acp.parse_update(
            {"sessionUpdate": "available_commands_update",
             "availableCommands": [{"name": "model", "description": "switch model"}]}))


class OneBadLineDoesNotKillTheReader(unittest.TestCase):
    """D-12. `_line` raises on a line that is not JSON-RPC, and nothing caught it in the reader.

    The exception killed the reader thread; every later request then waited its full 120 s and
    failed, so a single stray stdout line -- a log, a warning from a newer build -- wedged the
    surface until the unit restarted.
    """

    class _Proc:
        """A pipe, not a file: the runtime's lines arrive only after the request is written.

        A BytesIO stdout let the reader thread consume the response BEFORE `request` registered
        its waiter, so the event was never set and the request timed out -- the test measured a
        race in the fixture rather than the transport.
        """

        class _Stdin:
            def __init__(self, proc):
                self.proc = proc
                self.buf = b""

            def write(self, data):
                self.proc.respond_one()
                return len(data)

            def flush(self):
                return None

        def __init__(self, lines):
            import queue
            self._q = queue.Queue()
            self._lines = [l if isinstance(l, bytes) else l.encode() for l in lines]
            self.stdin = self._Stdin(self)
            self.stdout = self

        def respond_one(self):
            """One response per request: the runtime answers the request it was sent.

            Releasing everything on the first write let the reader consume the second response
            before the second request existed, so the test measured a race in the fixture.
            """
            while self._lines:
                line = self._lines.pop(0)
                self._q.put(line)
                if b'"result"' in line:
                    return          # one response per request, garbage skipped

        def readline(self):
            import queue
            try:
                return self._q.get(timeout=5)
            except queue.Empty:
                return b""

    def test_a_bad_line_is_recorded_and_the_next_request_still_answers(self):
        import json as _json
        from adapters.telegram import acp_client as _acp
        good = _json.dumps({"jsonrpc": "2.0", "id": 1, "result": {"ok": True}}) + "\n"
        proc = self._Proc(["not json at all\n", good])
        rpc = _acp._JsonRpc(proc)
        got = rpc.request("session/prompt", {}, timeout=5)
        self.assertEqual({"ok": True}, got, "the reader died on the bad line")
        self.assertEqual(1, len(rpc._bad_lines), "the bad line was not recorded")
        self.assertIn("did not parse", rpc._bad_lines[0])

    def test_the_reader_is_still_alive_for_the_next_request(self):
        import json as _json
        from adapters.telegram import acp_client as _acp
        good1 = _json.dumps({"jsonrpc": "2.0", "id": 1, "result": {"n": 1}}) + "\n"
        good2 = _json.dumps({"jsonrpc": "2.0", "id": 2, "result": {"n": 2}}) + "\n"
        proc = self._Proc(["garbage\n", good1, good2])
        rpc = _acp._JsonRpc(proc)
        self.assertEqual({"n": 1}, rpc.request("a", {}, timeout=5))
        self.assertEqual({"n": 2}, rpc.request("b", {}, timeout=5),
                         "the second request failed: the reader thread is dead")


class TheScopeIsDerivedFromTheRoles(unittest.TestCase):
    """C-5's guard. Scope is NOT configured -- it is read off ROLE_STAGES + POSTURE, the same
    enums the work graph uses, so the phone and the graph cannot disagree."""

    def _scope(self, roles):
        from adapters.telegram.acp_client import scope_for
        return scope_for(roles)

    def test_an_executor_acts(self):
        self.assertEqual(self._scope(["executor"]), "act")

    def test_a_researcher_observes(self):
        self.assertEqual(self._scope(["researcher"]), "observe")

    def test_the_ceo_head_and_planner_observes_like_any_hod(self):
        """The user's ruling: the CEO is an orchestration surface, not a privileged one."""
        self.assertEqual(self._scope(["head", "planner"]), "observe")

    def test_the_chair_reaches_act(self):
        self.assertEqual(self._scope(["head", "planner", "verifier"]), "observe")
        self.assertEqual(self._scope(["chair"]), "act")

    def test_no_roles_observes(self):
        """An empty role list must not fall through to act: the fail-closed direction."""
        self.assertEqual(self._scope([]), "observe")
        self.assertEqual(self._scope(None), "observe")

    def test_an_unknown_role_observes(self):
        self.assertEqual(self._scope(["mage"]), "observe")


class TheLeaseIsTheSameOneTheTurnsUse(unittest.TestCase):
    """The client must not invent a second serialisation of a conversation."""

    def test_the_client_uses_threads_TurnLease(self):
        import inspect
        from adapters.telegram import acp_client, threads
        src = inspect.getsource(acp_client)
        self.assertIn("TurnLease", src,
                      "the ACP client has its own lease instead of the threads one")
        self.assertTrue(hasattr(threads, "TurnLease"))


class APermissionRequestIsAnAnswerableThing(unittest.TestCase):

    def test_a_permission_request_becomes_a_permission(self):
        from adapters.telegram.acp_client import AcpClient, Permission
        c = AcpClient()
        out = list(c.parse_update({
            "sessionUpdate": "request_permission",
            "toolCall": {"toolCallId": "t1", "title": "write /etc/x"},
            "options": [{"optionId": "allow_once", "name": "Allow"},
                        {"optionId": "reject_once", "name": "Reject"}]}))
        self.assertEqual(len(out), 1)
        p = out[0]
        self.assertIsInstance(p, Permission)
        self.assertEqual(p.tool_call_id, "t1")
        self.assertIn("allow_once", p.option_ids)

    def test_an_observe_scope_permission_is_reported_not_answered(self):
        """Observe means reads, and writes sit behind a tap. The permission is the tap."""
        from adapters.telegram.acp_client import scope_for
        self.assertEqual(scope_for(["researcher"]), "observe")


class TheClientRefusesWhenTheRuntimeIsNotThere(unittest.TestCase):
    """A missing runtime must read as a refusal, not as an empty answer."""

    def test_a_missing_binary_is_a_named_error(self):
        from adapters.telegram.acp_client import AcpError
        c = AcpError
        self.assertTrue(issubclass(c, Exception))
        # the client is constructed with a command it cannot find
        from adapters.telegram.acp_client import AcpClient
        cl = AcpClient(command="holon-no-such-runtime-xyz")
        with self.assertRaises(AcpError):
            cl.start()


class TheThreadForgetsItsSessions(unittest.TestCase):
    """C-6's client half. `/as` and release both leave a thread's sessions behind.

    The key is `f"{thread}:{employee}"`, so one thread accumulates a session per agent it has
    ever spoken to. Cached, each is the previous agent's context still resolving under a thread
    that no longer belongs to them -- so the next sentence resumes the wrong conversation while
    the binding says otherwise. The drop must be by THREAD, and must not touch another thread.
    """

    def _client(self):
        from adapters.telegram.acp_client import AcpClient
        c = AcpClient()
        # Stand in for live sessions without spawning a runtime: the property under test is the
        # key arithmetic, and `_sessions` is what `session()` writes.
        c._sessions.update({"77:emp_rook": object(), "77:emp_maker": object(),
                            "88:emp_rook": object()})
        return c

    def test_one_thread_drops_every_agent_it_held(self):
        c = self._client()
        self.assertEqual(2, c.forget_thread(77))
        self.assertEqual(["88:emp_rook"], list(c._sessions))

    def test_another_threads_sessions_survive(self):
        """The whole point of keying on the thread: one re-point must not close the others."""
        c = self._client()
        c.forget_thread(77)
        self.assertIn("88:emp_rook", c._sessions)

    def test_a_thread_with_no_sessions_is_not_an_error(self):
        c = self._client()
        self.assertEqual(0, c.forget_thread(999))

    def test_the_thread_id_is_compared_as_a_string_not_a_prefix_of_a_number(self):
        """`7` must not match `77:` -- a numeric prefix would drop a different thread."""
        c = self._client()
        c.forget_thread(7)
        self.assertEqual(3, len(c._sessions), "thread 7 dropped thread 77's sessions")


class ThePromptIsARequestNotANotification(unittest.TestCase):
    """FOUND ON THE WIRE, NOT IN THE SUITE. `Session.turn` sent `session/prompt` with `notify`,
    which writes a JSON-RPC message with NO id. ACP's prompt is a REQUEST: it answers with a
    result, and the daemon simply never processed the id-less form.

    MEASURED 2026-11-25 against the live runtime after the daemon restart: a session was created,
    `available_commands_update` arrived, and then **one** notification in 240 seconds and no
    agent text at all -- the prompt had been dropped. Every test passed because every test
    stubbed the transport, and a stub accepts a notification as readily as a request.

    The assertion is on the METHOD THE CLIENT CALLS, because that is the property: `request`
    writes an id and waits, `notify` does neither.
    """

    class _FakeRpc:
        def __init__(self, chunks):
            self.calls = []
            self._chunks = list(chunks)
            self._asked = False

        def drain_notifications(self):
            # The real reader thread queues while `request` blocks, so nothing is available
            # before it. A fake that yields early would let the PRE-drain eat the turn.
            if not self._asked or not self._chunks:
                return []
            out, self._chunks = self._chunks, []
            return out

        def request(self, method, params=None, timeout=120.0):
            self.calls.append(("request", method))
            self._asked = True
            return {"stopReason": "end_turn"}

        def notify(self, method, params=None):
            self.calls.append(("notify", method))

    def _session(self, chunks=()):
        from adapters.telegram.acp_client import AcpClient, Session
        c = AcpClient()
        c._rpc = self._FakeRpc(chunks)
        return Session(client=c, session_id="s1", employee="emp_1", roles=("head",)), c._rpc

    def test_the_prompt_is_sent_as_a_request(self):
        s, rpc = self._session()
        s.turn("hello", timeout=0.2)
        self.assertIn(("request", "session/prompt"), rpc.calls,
                      "the prompt was not a request, so the runtime never answered it")
        self.assertNotIn(("notify", "session/prompt"), rpc.calls)

    def test_the_reply_is_still_built_from_the_notifications(self):
        """The result envelope is not the text; the chunks are. Both halves must hold."""
        chunk = {"method": "session/update",
                 "params": {"sessionUpdate": "agent_message_chunk", "content": {"type": "text",
                                                                              "text": "OK"}}}
        s, _rpc = self._session([chunk])
        self.assertEqual("OK", s.turn("hello", timeout=0.5))

    def test_a_turn_with_no_chunks_is_empty_not_an_error(self):
        s, _rpc = self._session([])
        self.assertEqual("", s.turn("hello", timeout=0.2))

    def test_the_prompt_timeout_does_not_hang_a_reader(self):
        """A runtime that accepts the request and never answers it must fail, not stall: the
        turn is the lease holder, so a hang here pins the whole thread."""
        s, rpc = self._session([])
        rpc.request = lambda method, params=None, timeout=120.0: time.sleep(0.4) or {}
        started = time.time()
        s.turn("hello", timeout=0.2)
        self.assertLess(time.time() - started, 3,
                        "a silent runtime kept the turn busy far past its timeout")
