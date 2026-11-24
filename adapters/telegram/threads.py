"""Per-topic conversation threads: which employee a topic is bound to, and one turn at a time.

T-3 of `docs/design/2026-11-24-the-agentic-surface-after-the-rulings.md`. Three mechanisms,
ported from hermes-agent (`agentic-harness/external-repos/hermes-agent`) and rewritten for this
adapter's world. **Nothing here imports hermes, and nothing here is async** -- see the module
notes on each part for what changed and why.

The three parts, and their sources:

| part | hermes source | what changed |
|---|---|---|
| `conversation_key` | `gateway/session.py:701-770` + `session_dm_threads.py` | the key builder, ~120 lines here; hermes keys on a `SessionSource` dataclass, this keys on the two ids Telegram actually gives us |
| `TurnLease` | `gateway/turn_lease.py` (179 L) | **rewritten, not copied**: hermes is `asyncio.Lock`, and holon has no asyncio anywhere (`grep -rn asyncio holon/` -> 0 hits). Same state machine on `threading.Lock` + `Event.wait(timeout)`. |
| `Binding` / `resolve` | `gateway/profile_routing.py` (192 L) | ~40 lines: the conjunctive match and the additive specificity (`2*guild + 4*chat + 8*thread + 16*user`). Hermes routes to a *profile*; this routes to an `emp:<id>`, because holon's agent registry is `employees` + `departments.head_id`, not a profile directory. |

**AD-007 is the law this module implements.** A topic may exist per employee or HOD, but the
mapping `topic_id -> emp:<id>` is **minted by the kernel** and stored here. Nothing in this file
derives an identity from a platform-side handle: `resolve()` looks a binding up, and a topic with
no binding is `None`, never a guess. A caller that gets `None` must refuse, not default.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Callable, Optional

__all__ = [
    "Binding",
    "BindingBook",
    "TurnLease",
    "TurnLeaseTimeout",
    "conversation_key",
    "resolve",
]


# ── the conversation key ──────────────────────────────────────────────────────


def conversation_key(chat_id, topic_id=None) -> tuple:
    """The identity of one conversation: `(chat, topic)`, or `(chat, None)` for a private chat.

    Ported from `build_session_key` (hermes `gateway/session.py:723`), reduced to the two
    discriminators Telegram actually supplies. Hermes' full layout is
    `<ns>:<platform>:<chat_type>[:scope][:chat][:thread][:user]`; the platform is always Telegram
    here, the scope never varies, and the participant is *not* part of the key because a topic is
    already the per-employee conversation -- adding the sender would split one topic into one
    session per speaker, which is the opposite of what a conversation with an agent is.

    A tuple, not a string: it is a dict key in `Bot.pending` and `Bot._nav_stack`, it is
    serialised by `Bot._key_str` (JSON has no tuple keys), and comparing tuples cannot be
    defeated by a delimiter appearing inside an id.
    """
    if topic_id in (None, "", 0):
        return (int(chat_id), None)
    return (int(chat_id), int(topic_id))


# ── the binding book: AD-007's kernel-minted mapping ──────────────────────────


@dataclass(frozen=True)
class Binding:
    """One topic bound to one employee, minted by the kernel.

    `minted_by` records WHO BUILT THIS BINDING, and the honest claim is narrower than the one this
    docstring used to make. The kernel's own `topic bind` hardcodes `'kernel'`, so the database
    column can carry no other value and therefore cannot detect an inferred binding -- an inferred
    one would be stamped the same. What the field can tell you is when the ADAPTER built a binding
    itself rather than storing what the kernel minted, and the adapter never does. Law 6 blocks
    dropping the column (an edited applied migration fails lint), so the field stays and this note
    says what it is worth rather than what it is not.

    The falsifier AD-007 names -- "was this `emp:<id>` inferred from a platform-side channel id?"
    is checked in source instead: the adapter must never write to `topic_bindings`, and
    `tests/test_topics.py::test_topic_bindings_survive_the_kernel` pins the kernel as the only
    writer by reading the row back through a second connection.
    """

    chat_id: int
    topic_id: int
    employee: str
    title: str = ""
    minted_by: str = "kernel"
    created_at: float = field(default_factory=time.time)

    @property
    def key(self) -> tuple:
        return (self.chat_id, self.topic_id)


class BindingBook:
    """The topic -> employee mapping, and the only thing allowed to answer "who is this?".

    Deliberately small and deliberately **not** a cache of the org: it holds what the kernel
    minted and nothing else. Every mutation goes through `bind`, which refuses to invent an
    employee, so the book cannot become a second identity store -- which is the whole point of
    AD-007.
    """

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._by_key: dict[tuple, Binding] = {}
        self._by_employee: dict[str, list[tuple]] = {}

    def __len__(self) -> int:
        with self._lock:
            return len(self._by_key)

    def bind(self, chat_id, topic_id, employee: str, *, title: str = "",
             minted_by: str = "kernel") -> Binding:
        """Bind a topic to an employee. Refuses an empty employee rather than storing a blank.

        The refusal is the guard: a caller that has not resolved an employee yet must resolve one,
        not create a binding that renders as "somebody".
        """
        emp = (employee or "").strip()
        if not emp:
            raise ValueError("a binding needs an employee; an empty one would make the topic "
                             "answer as nobody")
        if topic_id in (None, "", 0):
            raise ValueError("a binding needs a topic; a private chat is already the Chair's")
        b = Binding(chat_id=int(chat_id), topic_id=int(topic_id), employee=emp,
                    title=title, minted_by=minted_by)
        with self._lock:
            # A topic re-pointed at another employee must leave the OLD employee's index, or the
            # old holder keeps a topic it no longer owns -- and `topics_of` would report an agent
            # holding a conversation that resolves to somebody else.
            previous = self._by_key.get(b.key)
            if previous is not None and previous.employee != emp:
                self._by_employee[previous.employee] = [
                    k for k in (self._by_employee.get(previous.employee) or []) if k != b.key]
            self._by_key[b.key] = b
            self._by_employee.setdefault(emp, [])
            if b.key not in self._by_employee[emp]:
                self._by_employee[emp].append(b.key)
        return b

    def unbind(self, chat_id, topic_id) -> Optional[Binding]:
        with self._lock:
            b = self._by_key.pop((int(chat_id), int(topic_id)), None)
            if b is not None:
                keys = self._by_employee.get(b.employee) or []
                self._by_employee[b.employee] = [k for k in keys if k != b.key]
            return b

    def get(self, chat_id, topic_id) -> Optional[Binding]:
        """The binding for a conversation, or `None`. **`None` means REFUSE, never default.**"""
        with self._lock:
            return self._by_key.get((int(chat_id), int(topic_id)))

    def employee_of(self, chat_id, topic_id) -> Optional[str]:
        b = self.get(chat_id, topic_id)
        return b.employee if b else None

    def topics_of(self, employee: str) -> list[tuple]:
        with self._lock:
            return list(self._by_employee.get(employee) or [])

    def all(self) -> list[Binding]:
        with self._lock:
            return list(self._by_key.values())


def resolve(book: BindingBook, chat_id, topic_id) -> Optional[str]:
    """Who is speaking in this conversation -- the AD-007 lookup, and nothing else.

    This is the function the adapter calls before it acts on a topic. It returns the employee the
    KERNEL bound, or `None`. A caller that turns `None` into the Chair, or into a default
    employee, has re-derived identity from the platform -- which is the falsifier AD-007 names.
    """
    if topic_id in (None, "", 0):
        # A private chat has no topic and therefore no binding; it is the Chair's own
        # conversation, and the kernel's `chair-check` already answered that.
        return None
    return book.employee_of(chat_id, topic_id)


# ── the turn lease: one turn per conversation, fail-closed ────────────────────


class TurnLeaseTimeout(TimeoutError):
    """The lease was held for the whole wait budget. **Fail closed**: do not enter the turn."""

    def __init__(self, key, *, waited: float):
        self.key = key
        self.waited = waited
        super().__init__(f"turn lease timed out after {waited:.1f}s on {key}")


class _Lease:
    """One conversation's lock. `threading`, not `asyncio` -- holon has no event loop."""

    __slots__ = ("lock", "holder", "taken_at", "waiters")

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.holder: Optional[object] = None
        self.taken_at = 0.0
        self.waiters = 0

    @property
    def idle(self) -> bool:
        """Evictable only when nobody holds it and nobody is queued for it."""
        return self.holder is None and not self.lock.locked() and self.waiters == 0


class TurnLease:
    """Serialises the turns of one conversation; conversations never block each other.

    Ported from hermes `gateway/turn_lease.py`, rewritten on `threading` because that module is
    built on `asyncio.Lock` and this repository contains no asyncio at all (measured:
    `grep -rn "import asyncio" holon/` -> 0 hits). The state machine is the same one, and it is
    the same for the same reason:

    **The transcript is per conversation, so the lock must be too.** Two turns in one topic
    interleave their output if they run together. Two turns in *different* topics must not
    serialise against each other, or one slow agent blocks every other conversation the Chair is
    holding -- which is the whole promise of "N parallel threads".

    A timed-out waiter **fails closed**: the caller is told to drop the turn rather than barge
    in. A lease that let a waiter through on timeout would interleave the two turns it exists to
    separate.
    """

    def __init__(self, max_entries: int = 512, default_wait: float = 5.0) -> None:
        self._lock = threading.Lock()
        self._leases: dict[tuple, _Lease] = {}
        self._max = max(1, int(max_entries))
        self._default_wait = float(default_wait)

    def __len__(self) -> int:
        with self._lock:
            return len(self._leases)

    def _get(self, key) -> _Lease:
        with self._lock:
            lease = self._leases.get(key)
            if lease is None:
                lease = _Lease()
                # Only idle entries evict; a live one never does, so a burst of distinct
                # conversations may transiently exceed the cap rather than break serialisation.
                if len(self._leases) >= self._max:
                    for k in [k for k, v in self._leases.items() if v.idle]:
                        del self._leases[k]
                        if len(self._leases) < self._max:
                            break
                self._leases[key] = lease
            return lease

    def acquire(self, key, *, wait: float | None = None, token=None) -> "_Held":
        """Take the lease for `key`, or raise `TurnLeaseTimeout`.

        `token` is checked on release so a stale holder cannot release a lease that has since been
        re-taken -- the same identity check hermes makes, and the same bug it closes.
        """
        lease = self._get(key)
        budget = self._default_wait if wait is None else float(wait)
        lease.waiters += 1
        try:
            if not lease.lock.acquire(timeout=budget):
                raise TurnLeaseTimeout(key, waited=budget)
        finally:
            lease.waiters -= 1
        lease.holder = token
        lease.taken_at = time.time()
        return _Held(self, key, lease, token)

    def release(self, key, lease: _Lease, token) -> bool:
        """Release if `token` still holds it. False means someone else does -- a bug upstream."""
        with self._lock:
            if lease.holder is not token:
                return False
            lease.holder = None
        lease.lock.release()
        return True


class _Held:
    """A held lease. `release()` is idempotent; the `with` form is the safe one."""

    def __init__(self, lease: TurnLease, key, _lease: _Lease, token):
        self._lease, self._key, self._inner, self._token = lease, key, _lease, token
        self._released = False

    def release(self) -> bool:
        if self._released:
            return True
        self._released = True
        return self._lease.release(self._key, self._inner, self._token)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.release()
        return False