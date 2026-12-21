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

# Canonical Phase 8B inversion slots allowing L2 (`holon.execution`) to invoke
# L1 (`holon.graph`) and L3 (`holon.planes`) capabilities without upward imports.
PLANE_HOOK_NAMES: tuple[str, ...] = (
    "governance.authorize",
    "governance.enqueue_gate",
    "graph.validate_task_binding",
    "immune.record_failure",
    "immune.allocate_slots",
    "evolution.record_op",
    "evolution.record_sub_review",
    "evolution.record_review_completed",
    # Phase 16A: the declarative child-service registry — L2 (`cli/supervisor`)
    # asks for enabled `service.toml` ChildSpecs without importing L3 `planes`.
    "services.child_specs",
    "services.status_rows",
    # Phase 17A: the live KPI-* probe runner — L3 (`planes.evolution.cycle`) and
    # any L2 scheduler reach `holon.graph.kpi_runner` through this slot.
    "graph.run_kpi_probes",
)


def plane_hooks_installed() -> bool:
    """Return True when all canonical Phase 8B plane hooks are currently bound."""
    with _LOCK:
        return all(_HOOKS.get(name) is not None for name in PLANE_HOOK_NAMES)


def clear_plane_hooks() -> None:
    """Unregister all canonical Phase 8B plane hooks (mainly for tests)."""
    with _LOCK:
        for name in PLANE_HOOK_NAMES:
            _HOOKS.pop(name, None)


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
