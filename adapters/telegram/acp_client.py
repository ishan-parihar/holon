"""C-5. The ACP client: the part that makes a thread a conversation.

WHAT THIS IS FOR. The conversational half of the phone renders the organisation and routes a
message; it cannot hold a conversation because nothing spoke to an agent runtime. This is that
bridge. The model lives behind ACP, in the daemon -- law 2, and the stronger reason: this
process holds the Chair's authority outside every sandbox, so no model runs in it.

MEASURED BEFORE WRITTEN. `jcode acp` (v1.1.0) was driven with real JSON-RPC on stdio before a line
of this existed:

- `initialize` → `agentInfo: {name: "jcode", version: "1.1.0"}`, `agentCapabilities.loadSession: true`
- `session/new` → `sessionId` plus `configOptions` (the model list -- a `session/prompt` on the
  default model fails with *"No tokens/providers left"*, so the operator's credential decides which
  model a turn actually runs on, not this file)
- `session/prompt` → the turn, and the agent's output arrives as **`session/update`
  notifications**, not as the result: `agent_message_chunk` (text), `tool_call_update` (a tool
  call, with its arguments and result). `available_commands_update` also arrives and is ignored.
- `agent_thought_chunk` is **not sent by this build** (grepped the binary: 0 hits), which is why
  `UPDATE_KINDS` has three entries and not the four the design record guessed.

STDIO, NOT THE DAEMON SOCKET. `jcode acp` is itself the subprocess; `--socket` on that command is
a different thing (a tool's own server on a one-off socket). So the client spawns the command and
speaks newline-delimited JSON-RPC on its stdin/stdout. `[conversational] socket` therefore names a
command to spawn, not a socket to dial -- and the empty default means no runtime, where every
thread refuses rather than answering from nowhere.

SCOPE IS DERIVED, NOT CONFIGURED. One function over `ROLE_STAGES` + `POSTURE` -- the same enums
the work graph reads -- so the phone and the graph cannot disagree about what an agent may do.
`execute` is the only `act` stage; a `researcher` is observe and so is the CEO (`head+planner`).
An empty or unknown role list is **observe**, because the fail-closed direction is the one that
costs a refused turn rather than an obeyed one.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from holon.core.vocab import CHAIR, POSTURE, ROLE_STAGES

# The update kinds jcode 1.1.0 actually emits. A kind outside this set is IGNORED rather than
# raised on: an unknown update from a newer build is a log line, not a dead conversation.
UPDATE_KINDS = ("agent_message_chunk", "tool_call_update")

# The scope a role grants. `execute` is the only stage whose posture is `act` (vocab.POSTURE).
ACT = "act"
OBSERVE = "observe"

class AcpError(RuntimeError):
    """The runtime is missing, died, or answered something unusable.

    Named rather than generic because a missing binary and a broken protocol are different
    operator actions, and a caller that catches `Exception` repairs neither.
    """


class AcpTransportError(AcpError):
    """The runtime answered but the line did not parse."""


def scope_for(roles) -> str:
    """May an agent with these roles change the world? Derived, never configured.

    The rule is `POSTURE`: `execute` is the only `act` stage, and a role grants act if ANY of the
    stages it holds does. So `head+planner` observes, exactly like any HOD, because the CEO is an
    orchestration surface rather than a privileged one -- and an `executor` acts because `execute`
    is in its stages.

    FAILURE MODES, IN THE ORDER THEY WOULD BITE:
    - **None or empty → observe.** An employee with no roles yet (a probation hire before its
      first reassign) must not silently inherit act.
    - **Unknown role → observe.** A role the vocabulary does not know is not an error here: the
      caller has already been vetted by `Org`, and this is not the place to relitigate it.
    - **`chair` → act.** The Chair is the one seat that reaches `act` outside a role's stages.
    """
    if roles is None:
        roles = ()
    if isinstance(roles, str):
        roles = [r.strip() for r in roles.split(",") if r.strip()]
    if CHAIR in roles:
        return ACT
    for role in roles:
        stages = ROLE_STAGES.get(role, ())
        if any(POSTURE.get(s) == ACT for s in stages):
            return ACT
    return OBSERVE


@dataclass(frozen=True)
class Chunk:
    """One thing the agent said. `kind` is the update's own name, so a client can log the
    original rather than a translation of it."""
    kind: str
    text: str = ""


@dataclass(frozen=True)
class ToolCall:
    """A tool the agent is calling, with its arguments and (when it has returned) its result.

    Kept as a mutable record rather than a value because a `tool_call_update` carries the
    *increments*: the first has title and arguments, a later one has status and content. Two
    updates are one call, and the client that treats them as two sees a tool called twice.
    """
    tool_call_id: str
    title: str = ""
    args: dict = field(default_factory=dict)
    status: str = ""
    content: list = field(default_factory=list)

    @property
    def done(self) -> bool:
        return bool(self.status)


@dataclass(frozen=True)
class Permission:
    """A request to do something the scope would refuse. The tap answers it.

    `option_ids` are whatever the runtime offered -- parsed rather than assumed, because the
    option list IS the tool's vocabulary (`allow_once` / `allow_always` / `reject_*` are what this
    build's agent emits, and a runtime that offers `allow_session` is not a protocol error).
    """
    tool_call_id: str
    title: str
    option_ids: tuple = ()
    # The option the scope picks when nobody taps: `_auto_option`'s result. `None` means the
    # runtime offered nothing this scope can answer.
    allowed: str | None = None
    reason: str = ""

    @property
    def auto_allowed(self) -> bool:
        return self.allowed is not None


def wire_line(mid: int, method: str, params: dict | None = None) -> str:
    """One JSON-RPC request as exactly one line, newline included.

    A function rather than a method because the wire shape is a protocol fact, and a test that
    has to build a client to check that a request is one line is testing the transport through
    the wrong door.
    """
    return json.dumps({"jsonrpc": "2.0", "id": mid, "method": method,
                       "params": params or {}}) + "\n"


def parse_update(params: dict) -> list:
    """Turn one `session/update` payload into zero or more client events.

    A PURE FUNCTION: a payload in, events out, no client state. Kept module-level because the
    turn loop holds the client and the tests drive the parse without a runtime -- a parse that
    needed a live session could not be tested at all.

    A KIND THIS CLIENT KNOWS becomes an event; anything else is dropped. That is deliberate:
    `agent_thought_chunk` is not in this build (0 hits in the binary), and a client that raised
    on an unknown update would die on the first one it did not foresee -- including one a NEWER
    build starts sending, which turns a log line into an outage.
    """
    if not isinstance(params, dict):
        return []
    kind = params.get("sessionUpdate") or params.get("session_update")
    if kind in (None, ""):
        # `available_commands_update` arrives (the agent's own command list) and is ignored: the
        # reader types THIS surface's commands, and the runtime's list has no path into it. It is
        # deliberately absent from UPDATE_KINDS rather than parsed for a caller that never came.
        return []
    upd = params.get("update") or params
    if kind == "agent_message_chunk":
        content = upd.get("content")
        txt = content.get("text") if isinstance(content, dict) else upd.get("text")
        return [Chunk(kind=kind, text=str(txt))] if txt else []
    if kind == "tool_call_update":
        tc = upd.get("toolCall") or upd
        cid = tc.get("toolCallId") or tc.get("id") or ""
        if not cid:
            return []
        return [ToolCall(tool_call_id=str(cid),
                         title=str(tc.get("title") or ""),
                         args=tc.get("input") or tc.get("args") or {},
                         status=str(tc.get("status") or ""),
                         content=tc.get("content") or [])]
    if kind in ("request_permission", "session/request_permission"):
        tc = upd.get("toolCall") or upd
        cid = tc.get("toolCallId") or tc.get("id") or ""
        if not cid:
            return []
        opts = []
        for o in (upd.get("options") or tc.get("options") or []):
            oid = o.get("optionId") if isinstance(o, dict) else None
            if oid:
                opts.append(str(oid))
        allowed, reason = _auto_option(opts)
        return [Permission(tool_call_id=str(cid), title=str(tc.get("title") or ""),
                           option_ids=tuple(opts), allowed=allowed, reason=reason)]
    return []


def _auto_option(option_ids, scope: str = OBSERVE) -> tuple:
    """Which offered option a turn takes, and why. The scope decides, and it is derived.

    OBSERVE MEANS READS, SO A WRITE IS REFUSED. The first draft returned the narrowest ALLOW for
    an observe scope, which is the opposite of what observe means -- it would have let a
    researcher's thread run a write because the runtime offered `allow_once`. An `act` scope
    takes the narrowest allow; an observe scope takes the narrowest reject.

    `None` means the runtime offered nothing this scope may answer, and the turn must refuse
    rather than pick: a request nobody answers times out, which is the honest outcome.
    """
    ids = list(option_ids or [])
    allows = ("allow_once", "allow")
    rejects = ("reject_once", "reject")
    if scope == ACT:
        for oid in allows:
            if oid in ids:
                return oid, "act scope: allowed once, per turn"
        return None, "act scope: the runtime offered no allow"
    for oid in rejects:
        if oid in ids:
            return oid, "observe scope: refused, this role may not act"
    return None, "observe scope: nothing offered that can be answered"


class _JsonRpc:
    """Newline-delimited JSON-RPC over a subprocess's stdio. The whole transport.

    A thread reads stdout and routes by `id`; a request writes and waits on its own `Event`. The
    id counter is shared, so a `notification` (no id) can never be mistaken for a response.
    """

    def __init__(self, proc: subprocess.Popen, on_request=None):
        self.proc = proc
        # A REQUEST FROM THE RUNTIME (an id and a method, no result) is answered here rather
        # than queued: the agent is BLOCKED waiting for the answer, so a drain after the turn
        # would always be too late (D-8).
        self._on_request = on_request
        self._write_lock = threading.Lock()
        self._next = 1
        self._pending: dict[int, threading.Event] = {}
        self._responses: dict[int, dict] = {}
        self._notifications: list[dict] = []
        # Lines that did not parse. Kept for the operator: a runtime that prints a warning to
        # stdout is a real thing, and the surface must survive it and say it happened.
        self._bad_lines: list[str] = []
        self._lock = threading.Lock()
        self._reader = threading.Thread(target=self._read, daemon=True)
        self._reader.start()

    def _read(self) -> None:
        buf = b""
        while True:
            line = self.proc.stdout.readline()
            if not line:
                break
            buf += line
            if not buf.endswith(b"\n"):
                continue
            try:
                self._line(buf)
            except AcpTransportError as e:
                # ONE BAD LINE IS NOT A DEAD TRANSPORT (D-12). `_line` raises on a line that is
                # not JSON-RPC, and this used to let that kill the reader thread: every later
                # request then waited its full timeout and failed, so a single stray log line on
                # stdout wedged the surface until the unit restarted. The line is recorded and
                # the reader carries on -- a request that was waiting for a response it will now
                # never get still times out with its own message, which is honest.
                self._bad_lines.append(str(e))
            buf = b""
        # stdout closed: wake every waiter. A runtime that exited mid-request must unblock it,
        # or the turn hangs on an Event nobody sets.
        with self._lock:
            for ev in self._pending.values():
                ev.set()

    def _line(self, raw: bytes) -> None:
        try:
            msg = json.loads(raw.decode("utf-8", "replace").strip())
        except (ValueError, TypeError) as e:
            raise AcpTransportError(f"line did not parse: {raw[:160]!r}") from e
        if not isinstance(msg, dict) or "jsonrpc" not in msg:
            raise AcpTransportError(f"not a JSON-RPC message: {raw[:160]!r}")
        with self._lock:
            if "id" in msg and ("result" in msg or "error" in msg):
                self._responses[msg["id"]] = msg
                ev = self._pending.pop(msg["id"], None)
                if ev:
                    ev.set()
            elif "id" in msg and "method" in msg and self._answer(msg):
                return          # answered in place; it is not a notification
            else:
                self._notifications.append(msg)

    def _answer(self, msg: dict) -> bool:
        """Answer a runtime request if the policy has an answer. False leaves it queued."""
        if self._on_request is None:
            return False
        try:
            return self._on_request(msg) is True
        except Exception:
            return False

    def respond(self, mid, result: dict) -> None:
        """One JSON-RPC response, written under the lock so it cannot interleave a request."""
        line = json.dumps({"jsonrpc": "2.0", "id": mid, "result": result}) + "\n"
        with self._write_lock:
            self.proc.stdin.write(line.encode("utf-8"))
            self.proc.stdin.flush()

    def request(self, method: str, params: dict | None = None, timeout: float = 120.0) -> dict:
        with self._lock:
            mid = self._next
            self._next += 1
            ev = threading.Event()
            self._pending[mid] = ev
        try:
            self.proc.stdin.write(wire_line(mid, method, params).encode("utf-8"))
            self.proc.stdin.flush()
        except (BrokenPipeError, ValueError) as e:
            raise AcpError(f"the runtime stopped accepting input: {e}") from e
        if not ev.wait(timeout):
            raise AcpError(f"{method} timed out after {timeout:.0f}s")
        with self._lock:
            got = self._responses.pop(mid, None)
        if got is None:
            raise AcpError(f"{method}: the runtime closed the stream before replying")
        if "error" in got:
            raise AcpError(f"{method} failed: {got['error'].get('message', '?')}")
        return got.get("result", {})

    def notify(self, method: str, params: dict | None = None) -> None:
        try:
            self.proc.stdin.write(
                json.dumps({"jsonrpc": "2.0", "method": method,
                            "params": params or {}}).encode("utf-8") + b"\n")
            self.proc.stdin.flush()
        except (BrokenPipeError, ValueError) as e:
            raise AcpError(f"the runtime stopped accepting input: {e}") from e

    def drain_notifications(self) -> list[dict]:
        with self._lock:
            out = self._notifications
            self._notifications = []
        return out


@dataclass
class SessionContext:
    """The `holon enter` governance surface, carried to one ACP session (Wave-3 B.2).

    A conversational `/as` turn used to reach the runtime with NOTHING: no brief, no
    policy, no altitude, no record — the same capability `holon enter` wraps a driver
    launch in, minus every layer that makes it governed. This is the payload the
    adapter's mediator compiles per `(thread, employee)`; the client persists it,
    injects it as the session's first-prompt context, and enforces the guardrail
    wall around every turn.

    `HOLON_*` env CANNOT ride here: one ACP runtime is one subprocess for every
    session, so per-session env does not exist on this transport. The values travel
    inside the injected context block and `policy.json` instead — the enforcement
    layers that matter (the `_auto_option` permission gate and the guardrail wall)
    do not read env.
    """
    session_id: str
    employee: str
    altitude: str
    scope: str = ""
    dept: str = ""
    process_id: str = ""
    driver: str = "telegram_acp"
    surface: str = "telegram_acp"
    brief_markdown: str = ""
    brief_payload: dict = field(default_factory=dict)
    policy: dict = field(default_factory=dict)
    session_dir: str = ""
    workdir: str = ""
    guard_roots: list = field(default_factory=list)
    home: str = ""
    started_at: str = ""


class AcpClient:
    """One agent runtime, and the conversations it holds.

    NOT a session per object: a `Session` is one `(thread, employee)` pair, and a client is one
    runtime. The two are separate so a reused thread (`/as` re-pointing a conversation at another
    agent) closes the old session and opens a new one without re-spawning the binary.

    `mediator` is an optional callable `(employee, roles, key) -> SessionContext|None`:
    the adapter's bridge to the same brief/policy/guardrail surface `holon enter`
    compiles. A mediator that raises or returns None leaves the session unmediated —
    the conversation still works, it just carries no governance context (the same
    fail-open the surface had before; the permission gate still applies).
    """

    def __init__(self, command=None, cwd: str = "/tmp", max_sessions: int = 8,
                 mediator=None, home: str | None = None):
        # A STRING IS A COMMAND LINE, NOT A SEQUENCE OF CHARACTERS. `tuple("jcode acp")` is
        # `('j','c','o','d','e',...)`, so a caller passing the config value straight through got a
        # spawn of the single character `j`. Measured 2026-11-24: the adapter's first wiring of
        # `[conversational] socket` produced exactly that tuple.
        if isinstance(command, str):
            command = tuple(p for p in command.split() if p)
        self._command = tuple(command or ())
        self._cwd = cwd
        self._rpc: _JsonRpc | None = None
        self._proc: subprocess.Popen | None = None
        self._sessions: dict[str, "Session"] = {}
        # THE DOCUMENTED CEILING, NOW ENFORCED (D-9). `[conversational] max_sessions` promised
        # "idle sessions evict oldest-first; a live one never does" while `_sessions` was an
        # unbounded dict no code ever trimmed. A burst of topics could exhaust the runtime.
        self._max_sessions = max(1, int(max_sessions or 1))
        self._mediator = mediator
        self._home = str(home) if home else ""

    # ── the wire ──────────────────────────────────────────────────────────
    # Both are the protocol, not the client's state, so they live at module level and are
    # exposed here for the caller that holds a client: a turn loop reads a notification and
    # needs to know what it said without reaching into the transport.
    _request = staticmethod(wire_line)
    parse_update = staticmethod(parse_update)
    update_kinds = UPDATE_KINDS

    # ── lifecycle ─────────────────────────────────────────────────────────
    def command(self) -> tuple:
        """The command to spawn. `[conversational] socket` carries a string; a list is honoured so
        a caller can name a runtime by path.

        EMPTY REFUSES, RATHER THAN FALLING BACK TO A DEFAULT. The fallback meant an unconfigured
        instance spawned `jcode acp` anyway and failed later with the daemon's error, while this
        docstring and `start()`'s own refusal both promised "no runtime is configured". A default
        that fires when the operator configured nothing is a claim nobody made.

        ONE SOURCE. A `_raw_runtime` class attribute was a second source for the same value that
        nothing ever set -- only a test did -- so `command()` had two answers and the live one was
        always the constructor's.
        """
        return self._command

    def start(self, timeout: float = 30.0) -> None:
        """Spawn the runtime and complete the handshake. Raises `AcpError` if it cannot."""
        if self._rpc is not None:
            return
        argv = self.command()
        if not argv or not all(str(a) for a in argv):
            raise AcpError("no runtime is configured: set `[conversational] socket`")
        if not shutil.which(str(argv[0])):
            raise AcpError(f"there is no `{argv[0]}` on this PATH -- the conversational surface "
                           f"needs an agent runtime (the ACP client, the model lives there)")
        try:
            self._proc = subprocess.Popen(
                list(argv), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, cwd=self._cwd,
            )
        except OSError as e:
            raise AcpError(f"there is no runtime is {e}") from e
        self._rpc = _JsonRpc(self._proc, on_request=self._answer_request)
        info = self._rpc.request("initialize", {
            "protocolVersion": 1,
            "clientCapabilities": {},
        }, timeout=timeout)
        if "agentInfo" not in info:
            # A handshake that answers without naming itself is not the protocol this client
            # speaks: refuse rather than send a turn into the dark.
            raise AcpError("the runtime answered initialize without `agentInfo`")

    def _answer_request(self, msg: dict) -> bool:
        """The scope's answer to a permission request, sent while the agent waits (D-8).

        The request carries the session id, so the scope is the one derived from that session's
        employee roles -- never a constant, and never the caller's opinion.
        """
        if str(msg.get("method") or "") not in ("session/request_permission",
                                                "session/requestPermission"):
            return False
        params = msg.get("params") or {}
        sid = str(params.get("sessionId") or "")
        scope = OBSERVE
        for s in self._sessions.values():
            if s.session_id == sid:
                scope = s.scope
                break
        opts = [str(o.get("optionId")) for o in (params.get("options") or [])
                if isinstance(o, dict) and o.get("optionId")]
        option, _why = _auto_option(opts, scope)
        if not option or self._rpc is None:
            return False
        self._rpc.respond(msg["id"], {"optionId": option})
        return True

    def close(self) -> None:
        for s in self._sessions.values():
            try:
                s.close()
            except Exception:
                pass
        self._sessions.clear()
        p = self._proc
        self._rpc = None
        self._proc = None
        if p is not None and p.poll() is None:
            try:
                p.terminate()
                p.wait(timeout=5)
            except Exception:
                try:
                    p.kill()
                except Exception:
                    pass

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, *exc):
        self.close()

    # ── sessions ──────────────────────────────────────────────────────────
    def session(self, key: str, employee: str, roles) -> "Session":
        """One conversation, cached per `(thread, employee)`. Two threads with the same agent are
        two conversations -- that is `resolve`'s own key shape, so a topic and a DM are distinct
        by construction."""
        k = f"{key}:{employee}"
        got = self._sessions.get(k)
        if got is not None:
            return got
        if self._rpc is None:
            self.start()
        med = self._mediate(key, employee, roles)
        # THE SESSION'S OWN WORKDIR. `session/new` takes a cwd, so a mediated session opens
        # in the scope repo the brief was compiled for rather than the client's default.
        cwd = (med.workdir if med is not None and med.workdir else self._cwd)
        res = self._rpc.request("session/new", {"cwd": cwd, "mcpServers": []})
        sid = res.get("sessionId")
        if not sid:
            raise AcpError("the runtime answered session/new with no sessionId")
        s = Session(client=self, session_id=sid, employee=employee, roles=roles)
        s.context = med
        if med is not None:
            self._open_guard(s)
        self._evict_one()
        self._sessions[k] = s
        return s

    # ── mediation (Wave-3 B.2): the `holon enter` surface for `/as` ──────
    def _mediate(self, key: str, employee: str, roles) -> "SessionContext | None":
        """Ask the adapter for this session's governance context. Never raises: a
        mediation failure must not cost the reader their conversation — it costs the
        context, and the permission gate still stands behind it."""
        if self._mediator is None:
            return None
        try:
            med = self._mediator(employee, roles, key)
        except Exception as e:
            print(f"acp_client: mediation for {employee} failed: {e}", file=sys.stderr)
            return None
        if med is None:
            return None
        if not med.home:
            med.home = self._home
        self._persist_context(med)
        self._log_session(med, "start")
        return med

    def _persist_context(self, med: "SessionContext") -> None:
        """BRIEF.md / brief.json / policy.json / session.json under var/sessions/<id>/ —
        the same artifacts `holon enter` leaves, in the same place, so `holon` readers
        (the Sessions tab, `sessions.jsonl` tailers) see one shape."""
        try:
            sdir = Path(med.session_dir)
            if not str(med.session_dir):
                return
            sdir.mkdir(parents=True, exist_ok=True)
            if med.brief_markdown:
                (sdir / "BRIEF.md").write_text(med.brief_markdown, encoding="utf-8")
            if med.brief_payload:
                (sdir / "brief.json").write_text(
                    json.dumps(med.brief_payload, indent=2, sort_keys=True, default=str),
                    encoding="utf-8")
            (sdir / "policy.json").write_text(
                json.dumps(med.policy, indent=2, sort_keys=True, default=str),
                encoding="utf-8")
            (sdir / "session.json").write_text(json.dumps({
                "session_id": med.session_id, "driver": med.driver,
                "surface": med.surface, "employee": med.employee,
                "altitude": med.altitude, "scope": med.scope,
                "workdir": med.workdir, "started_at": med.started_at,
                "ended_at": None, "exit_code": None, "duration_s": None,
                "guardrail_breaches": [],
            }, indent=2), encoding="utf-8")
        except OSError as e:
            print(f"acp_client: could not persist session context: {e}", file=sys.stderr)

    def _open_guard(self, s: "Session") -> None:
        """Arm the guardrail wall for a mediated session: preimage + baseline snapshot
        of every denied-glob file under the guard roots, exactly the pair
        `execute_enter` takes around a driver launch. Armature failure disarms
        honestly — `s.guard` stays None and no wall is pretended."""
        med = s.context
        if med is None or med.altitude in ("", "chair") or not med.guard_roots:
            return
        try:
            from holon.execution import policy as pol
            from holon.execution.kernel_lib import _snapshot
            roots = [Path(r) for r in med.guard_roots]
            sdir = Path(med.session_dir)
            pre_dir = sdir / "preimage"
            pol.guardrail_preimage(roots, med.altitude, pre_dir)
            match = pol.surface_matcher(med.altitude)
            pre, _capped = _snapshot(roots, interesting=match, followlinks=False)
            s.guard = {"roots": roots, "pre": pre, "match": match,
                       "preimage_dir": pre_dir,
                       "quarantine_dir": sdir / "quarantine",
                       "workdir": Path(med.workdir) if med.workdir else (roots[0] if roots else None)}
        except Exception as e:
            print(f"acp_client: guardrail armature failed for {med.session_id}: {e}",
                  file=sys.stderr)
            s.guard = None

    def _enforce_guard(self, s: "Session") -> list:
        """The post-turn wall: diff the guarded roots, revert+quarantine denied-path
        writes, and return the violations (empty when clean or unarmed). Runs after
        EVERY turn — a mediated session is long-lived, so the window is per-turn,
        not per-launch."""
        g = getattr(s, "guard", None)
        med = getattr(s, "context", None)
        if not g or med is None:
            return []
        try:
            from holon.execution import policy as pol
            from holon.execution.kernel_lib import _snapshot
            post, _capped = _snapshot(g["roots"], interesting=g["match"], followlinks=False)
            breach = pol.enforce_guardrail_snapshot(
                med.session_id, med.altitude, g["pre"], post,
                g["workdir"] or g["roots"][0], g["quarantine_dir"],
                roots=g["roots"], preimage_dir=g["preimage_dir"])
            # The baseline re-anchors to the POST-ENFORCEMENT tree, not to `post`:
            # `post` was taken before the wall reverted and quarantined, so anchoring
            # to it would re-report the same tamper every turn (a restored file's
            # mtime is the preimage's, which `post` never saw).
            g["pre"], _capped = _snapshot(g["roots"], interesting=g["match"],
                                          followlinks=False)
            if not breach:
                return []
            return list(breach.get("violations") or [])
        except Exception as e:
            print(f"acp_client: guardrail check failed for {med.session_id}: {e}",
                  file=sys.stderr)
            return [{"path": "<snapshot>", "rule": "guardrail:error", "reason": str(e)}]

    def _log_session(self, med: "SessionContext", event: str, **extra) -> None:
        """One line per lifecycle event on `$HOLON_HOME/var/sessions/sessions.jsonl`,
        tagged `surface="telegram_acp"` — the same ledger `holon enter` writes, so the
        Sessions tab sees conversational sessions beside launched ones."""
        if not med.home:
            return
        try:
            log = Path(med.home) / "var" / "sessions" / "sessions.jsonl"
            log.parent.mkdir(parents=True, exist_ok=True)
            rec = {"session_id": med.session_id, "driver": med.driver,
                   "surface": med.surface, "event": event,
                   "employee": med.employee, "altitude": med.altitude,
                   "scope": med.scope, "dept": med.dept, "process": med.process_id,
                   "workdir": med.workdir, "ts": time.strftime(
                       "%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
            rec.update(extra)
            with open(log, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, sort_keys=True, default=str) + "\n")
        except OSError as e:
            print(f"acp_client: session log write failed: {e}", file=sys.stderr)

    def _evict_one(self) -> int:
        """Drop the oldest session nobody is using. A busy session is never dropped.

        Returns how many were evicted. If every session is mid-turn the cap is exceeded rather
        than a live turn broken -- the comment in `threads.TurnLease` says the same thing about
        its own cap, and for the same reason.
        """
        while len(self._sessions) >= self._max_sessions:
            idle = [(v.last_used, k, v) for k, v in self._sessions.items() if not v.busy]
            if not idle:
                return 0
            _when, _k, victim = min(idle, key=lambda row: row[0])
            self.drop(victim)          # `drop` removes every key this session is cached under
        return 1

    def drop(self, session: "Session") -> None:
        """Close and forget. `/as` re-points a thread with this, not with `del`."""
        for k, v in list(self._sessions.items()):
            if v is session:
                del self._sessions[k]
        try:
            session.close()
        except Exception:
            pass

    def forget_thread(self, thread) -> int:
        """Close and forget EVERY session this thread holds. `/as` and release are its callers.

        The key scheme is `f"{thread}:{employee}"`, so one thread can hold several sessions --
        one per agent it has spoken to over its life -- and `drop` alone cannot reach them because
        it takes a session the caller does not have. A thread that is re-pointed or released must
        leave none behind: a cached session is the previous agent's context still resolving under
        a thread that no longer belongs to them, so the next sentence would resume the wrong
        conversation.

        Returns how many were dropped, so a caller can say so and a test can assert it without
        reaching into `_sessions` -- the private this exists so nobody reads.
        """
        prefix = f"{str(thread).strip()}:"
        victims = [(k, v) for k, v in list(self._sessions.items()) if k.startswith(prefix)]
        for _k, v in victims:
            self.drop(v)
        return len(victims)

    @property
    def live(self) -> int:
        return len(self._sessions)


class Session:
    """One conversation with one employee.

    The turn is serialised by `threads.TurnLease`, the same lease the adapter's own turn takes:
    two mechanisms that each serialise a conversation drift the moment a third appears, and a
    lease that is not the one the bot holds is a second lock nobody respects.
    """

    def __init__(self, client: AcpClient, session_id: str, employee: str, roles):
        self.client = client
        self.session_id = session_id
        self.employee = employee
        self.roles = tuple(roles or ())
        self.scope = scope_for(roles)
        self.busy = False
        self.last_used = time.time()
        # Mediation (Wave-3 B.2): set by `AcpClient.session` when the adapter supplied a
        # SessionContext; None means the session runs exactly as it always has.
        self.context = None
        self.guard = None
        self._context_sent = False
        self.turns = 0
        self.guardrail_breaches: list = []
        self._started = time.time()

    def turn(self, text: str, timeout: float = 120.0) -> str:
        """One turn: the sentence in, the agent's own reply out.

        The reply is the CONCATENATION of the `agent_message_chunk` texts, not the prompt result:
        on this runtime the output arrives as notifications while the result is an envelope. A
        client that read only the result would return an empty string for a successful turn, which
        is the silent-empty shape -- a turn that ran and said nothing.
        """
        rpc = self.client._rpc
        if rpc is None:
            raise AcpError("no runtime: start() was not called")
        self.last_used = time.time()
        # drain what arrived before this prompt (a previous turn's tail, or the opening command
        # list) so it is not attributed to this turn
        rpc.drain_notifications()
        # A REQUEST, NOT A NOTIFICATION. `session/prompt` is answered with a result, so it must
        # carry an id; the id-less form is silently dropped by the runtime. MEASURED 2026-11-25:
        # a session was created and `available_commands_update` arrived, then ONE notification in
        # 240 seconds and no text -- the prompt had never been processed. Every test passed
        # because every test stubbed the transport, and a stub accepts either form.
        #
        # The reader thread queues notifications while this blocks, so draining AFTER the result
        # yields everything the turn produced, in order, with no polling loop to race.
        # THE MEDIATED FIRST TURN CARRIES THE BRIEF. `session/new` has no system-prompt
        # channel on this runtime, so the governance context rides the first prompt —
        # once per session, never per turn. The block names the policy artifact and the
        # HOLON_* values the env cannot carry (one runtime process, many sessions).
        prompt_text = text
        if self.context is not None and not self._context_sent:
            self._context_sent = True
            prompt_text = self._context_block() + "\n\n" + text
        self.busy = True
        try:
            rpc.request("session/prompt", {
                "sessionId": self.session_id,
                "prompt": [{"type": "text", "text": prompt_text}],
            }, timeout=timeout)
        except AcpError:
            # A runtime that died mid-turn must not lose the text it already streamed; the
            # chunks below are the honest partial answer, and the caller decides what to do.
            pass
        self.turns += 1
        texts: list[str] = []
        self.last_tool = ""
        for m in rpc.drain_notifications():
            if m.get("method") != "session/update":
                continue
            for ev in parse_update(m.get("params") or {}):
                if getattr(ev, "kind", None) == "agent_message_chunk" and ev.text:
                    texts.append(ev.text)
                elif isinstance(ev, ToolCall):
                    # G-4: the reader learns what the agent did before it answered. Kept as the
                    # LAST tool of the turn rather than a stream -- one line is the whole value,
                    # and a per-call message would spend the flood budget on decoration.
                    if getattr(ev, "title", ""):
                        self.last_tool = str(ev.title)
        self.busy = False
        reply = "".join(texts).strip()
        enforce = getattr(self.client, "_enforce_guard", None)
        breaches = enforce(self) if enforce else []
        if breaches:
            self.guardrail_breaches.extend(breaches)
            names = ", ".join(sorted({str(b.get("rel") or b.get("path") or "?")
                                      for b in breaches})[:4])
            reply += (f"\n\n_Guardrail: a write under a denied path was reverted"
                      f" ({names}). The attempt is on the record._")
        return reply

    def _context_block(self) -> str:
        """The first-prompt governance block: who this session is, its altitude and
        denied globs, where its policy artifact lives, and the compiled brief v2."""
        med = self.context
        pol = med.policy or {}
        lines = [
            "[Holon session context — read before answering]",
            f"You are `{med.employee}` at altitude `{med.altitude}`, scope `{med.scope or 'holding'}`"
            + (f", department `{med.dept}`" if med.dept else "")
            + (f", owned process `{med.process_id}`" if med.process_id else "")
            + f". Session `{med.session_id}` (surface: Telegram `/as`).",
            f"Policy artifact: {pol.get('policy_path') or '(none)'} — denied write globs: "
            + ", ".join(f"`{g}`" for g in (pol.get("denied_write_globs") or [])[:12] or ["(see policy.json)"]),
            "HOLON_SESSION_ID=" + med.session_id,
            "HOLON_ACTOR_ALTITUDE=" + str(med.altitude),
            "HOLON_DEPT=" + str(med.dept or ""),
            "HOLON_PROCESS=" + str(med.process_id or ""),
        ]
        if med.brief_markdown:
            lines += ["", med.brief_markdown]
        return "\n".join(lines)

    def close(self) -> None:
        med = getattr(self, "context", None)
        if med is not None:
            # One last wall pass: a turn's tail can write after its reply was read.
            enforce = getattr(self.client, "_enforce_guard", None)
            breaches = enforce(self) if enforce else []
            if breaches:
                self.guardrail_breaches.extend(breaches)
            log = getattr(self.client, "_log_session", None)
            if log is not None:
                log(med, "end", ended_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    duration_s=round(time.time() - self._started, 3), turns=self.turns,
                    guardrail_breaches=self.guardrail_breaches[:20])
            try:
                sdir = Path(med.session_dir)
                rec_path = sdir / "session.json"
                if rec_path.is_file():
                    rec = json.loads(rec_path.read_text(encoding="utf-8"))
                    rec.update({"ended_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                                "duration_s": round(time.time() - self._started, 3),
                                "turns": self.turns,
                                "guardrail_breaches": self.guardrail_breaches[:20]})
                    rec_path.write_text(json.dumps(rec, indent=2, default=str),
                                        encoding="utf-8")
            except Exception:
                pass
        if self.client._rpc is None:
            return
        try:
            self.client._rpc.notify("session/close", {"sessionId": self.session_id})
        except AcpError:
            pass
