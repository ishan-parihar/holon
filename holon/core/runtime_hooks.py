"""Tiny L0 inversion-of-control registry for breaking upward layer edges cleanly.

Upper layers (L3 `integrity`/`planes`, L4 `cli`) register callbacks here so lower layers
(L1 `capabilities`, L2 `execution`, L3 `integrity`) can invoke optional surface or plane
capabilities without importing upward in the static module graph.

Stdlib only; thread-safe.
"""

from __future__ import annotations

import threading
from typing import Any, Callable

_LOCK = threading.RLock()
_HOOKS: dict[str, Any] = {}
_CHANNELS: dict[str, dict[str, Any]] = {}


def register(name: str, value: Any) -> None:
    """Bind a named hook/callback provider (replaces any prior binding for `name`)."""
    with _LOCK:
        _HOOKS[name] = value


def get(name: str, default: Any = None) -> Any:
    """Return the bound hook/callback provider, or `default` when none is registered."""
    with _LOCK:
        return _HOOKS.get(name, default)


def unregister(name: str) -> None:
    """Remove a hook binding (mainly for tests)."""
    with _LOCK:
        _HOOKS.pop(name, None)


def register_channel(channel_id: str, provider: dict[str, Any]) -> None:
    """Register a channel/surface provider dict under `channel_id`.

    Expected optional keys on `provider`:
      - `id`: str (defaults to `channel_id`)
      - `doctor_checks`: Callable[[k, add], None] — emits channel health findings
      - `heal_chair_checks`: iterable[str] — check names routed to the Chair
      - `heal_restart_checks`: dict[str, str] — check name -> service unit name
      - `lint_chat_anchor`: re.Pattern — anchor pattern for chat-id scrub checks
      - `notify_status`: Callable[[k], dict] — returns channel delivery/lag status
      - `scrub_terms`: iterable[str] — optional channel vocabulary notes
    """
    with _LOCK:
        entry = dict(provider)
        entry.setdefault("id", channel_id)
        _CHANNELS[channel_id] = entry


def unregister_channel(channel_id: str) -> None:
    """Remove a registered channel provider (mainly for tests)."""
    with _LOCK:
        _CHANNELS.pop(channel_id, None)


def channels() -> list[dict[str, Any]]:
    """Return registered channel providers sorted by id."""
    with _LOCK:
        return [dict(_CHANNELS[cid]) for cid in sorted(_CHANNELS)]


def clear_channels() -> None:
    """Remove all registered channel providers (mainly for tests)."""
    with _LOCK:
        _CHANNELS.clear()


def call(name: str, *args: Any, **kwargs: Any) -> Any:
    """Invoke a registered callable hook; raises LookupError if missing."""
    fn: Callable[..., Any] | None = get(name)
    if fn is None:
        raise LookupError(f"runtime hook {name!r} is not registered")
    return fn(*args, **kwargs)
