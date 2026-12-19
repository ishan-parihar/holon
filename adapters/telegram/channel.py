"""Telegram channel plugin provider for the Holon kernel (Phase 1 `"channel"` hook).

Moves Telegram-specific doctor probes (`telegram.token`, `telegram.poller`, `telegram.unit`,
`telegram.serve`, `telegram.contract`, `telegram.agent`, `telegram.flood`, `telegram.uptime`,
`telegram.unreachable`), heal classifications, restart unit mappings, and chat-id scrub anchor out
of core `holon/`.

Register explicitly via `register()` (or via the `"channel"` plugin hook). When unregistered,
the core kernel runs cleanly with zero Telegram assumptions.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

CHANNEL_ID = "telegram"

HEAL_REPORT_CHECKS = (
    "telegram.agent",
    "telegram.flood",
    "telegram.poller",
    "telegram.token",
    "telegram.unit",
    "telegram.unreachable",
    "telegram.uptime",
)

HEAL_AGENT_CHECKS = (
    "telegram.serve",
    "telegram.contract",
)

CHAT_ANCHOR = re.compile(r"(telegram:|chat_id|getChat|channels\s*=)", re.I)


def _distribution_root() -> Path:
    return Path(__file__).resolve().parents[2]


def restart_units(check: str, k=None) -> list[str]:
    """Map Telegram check names to systemd user units."""
    if check != "telegram.serve":
        return []
    units = ["holon-telegram-dashboard.service"]
    try:
        cfg = (k.config.get("conversational") or {}) if k is not None else {}
    except Exception:
        cfg = {}
    if cfg.get("enabled"):
        units.append("holon-telegram-conversational.service")
    return units


def doctor_checks(k, add) -> None:
    """Every configured Telegram surface: messages arrive, buttons work, renderer agrees."""
    root = _distribution_root()
    adapter = root / "adapters" / "telegram" / "holon_telegram.py"
    if not adapter.exists():
        return

    surfaces = [("dashboard", "holon-telegram-dashboard.service")]
    try:
        conv = (k.config.get("conversational") or {})
    except Exception:
        conv = {}
    if conv.get("enabled"):
        surfaces.append(("conversational", "holon-telegram-conversational.service"))

    for surface, unit in surfaces:
        _one_surface(k, add, surface, unit, adapter)

    if not (root / "tests" / "test_tg_render.py").exists():
        add("error", "telegram.contract",
            "the renderer's cross-seam test is missing (tests/test_tg_render.py), so a kernel "
            "vocabulary change can leave the surface rendering stale words with no gate")
        return
    try:
        r = subprocess.run(
            ["python3", "-m", "unittest", "tests.test_tg_render"],
            cwd=str(root),
            capture_output=True,
            text=True,
            timeout=300,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        )
        if r.returncode:
            tail = (r.stderr or r.stdout or "").strip().splitlines()
            add("error", "telegram.contract",
                "the renderer no longer agrees with the kernel — a digest kind, a status word or a "
                "budget changed and the surface now renders stale or wrong text: "
                + (tail[-1] if tail else "the cross-seam test failed"))
    except (OSError, subprocess.SubprocessError):
        pass


def _one_surface(k, add, surface: str, unit: str, adapter: Path) -> None:
    """Probe one Telegram surface's token, poller, unit state, and running code freshness."""
    probe_home = ""
    for attr in ("root", "home"):
        val = getattr(k, attr, None)
        if val is not None:
            probe_home = str(getattr(val, "root", val))
            break
    probe = None
    try:
        env = {**os.environ}
        if probe_home:
            env["HOLON_HOME"] = probe_home
        r = subprocess.run(
            [sys.executable, str(adapter), "--surface", surface, "probe", "--json"],
            capture_output=True,
            text=True,
            timeout=30,
            env=env,
        )
        parsed = json.loads((r.stdout or "").strip() or "{}")
        if not isinstance(parsed, dict):
            raise ValueError(f"probe returned {type(parsed).__name__}, not an object")
        probe = parsed
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        add("warning", "telegram.unreachable",
            f"the {surface} surface's own probe could not be run: {type(e).__name__}: {e}")

    if probe is not None:
        who = (probe.get("bot") or {}).get("username") or ""
        source = probe.get("token_source") or "—"
        beat = probe.get("heartbeat") or {}
        age = beat.get("age_s")
        if not probe.get("token"):
            add("error", "telegram.token",
                f"the {surface} surface has no bot token — the adapter resolved none, so every "
                "send fails and the reader receives nothing. It looks in, in order: "
                "$TELEGRAM_BOT_TOKEN, the per-surface file, the checkout's placeholder, "
                "~/.config/holon/telegram.json, $HOLON_HOME/telegram.json")
        else:
            for line in (probe.get("errors") or []):
                if str(line).startswith("getMe"):
                    add("error", "telegram.token",
                        f"Telegram rejected the {surface} surface's token ({source}): "
                        f"{str(line).split(':', 1)[-1].strip()[:160]}")
                elif str(line).startswith("getUpdates"):
                    add("warning", "telegram.unreachable",
                        f"the {surface} surface's inbox could not be read: "
                        f"{str(line).split(':', 1)[-1].strip()[:160]}"
                        + (f" (this surface's own pid is {beat.get('pid') or 'unknown'}, so "
                           f"another process holds the token's one allowed long-poll)"
                           if "Conflict" in str(line) or "409" in str(line) else ""))
                elif str(line).startswith("getWebhookInfo"):
                    add("warning", "telegram.unreachable",
                        f"the {surface} surface's webhook state could not be read: "
                        f"{str(line).split(':', 1)[-1].strip()[:160]}")
                elif str(line).startswith("webhook"):
                    add("warning", "telegram.poller",
                        f"the {surface} surface's token has a webhook URL set "
                        f"({str(line).split(':', 1)[-1].strip()[:160]}): updates go to the "
                        "webhook, not the long-poll serve")
        if probe.get("token") and age is not None and age > 180:
            add("error", "telegram.poller",
                f"the {surface} poller is WEDGED: it last beat {age:g}s ago (pid "
                f"{beat.get('pid') or 'unknown'}, {beat.get('errors') or 0} consecutive errors)"
                + (f", last error: {str(beat.get('last_error'))[:160]}" if beat.get("last_error")
                   else "")
                + f". Nothing is reading {surface}'s updates. Restart it: `systemctl --user "
                  f"restart {unit}`")
        elif beat.get("errors"):
            add("warning", "telegram.poller",
                f"the {surface} poller is running but failing: {beat.get('errors')} consecutive "
                f"errors, last: {str(beat.get('last_error'))[:160]}")
        _started = float(beat.get("started") or 0)
        _up = (time.time() - _started) / 3600.0 if _started else 0.0
        if _up >= 6:
            add("warning", "telegram.uptime",
                f"the {surface} poller has been up {_up:.1f}h; if the adapter changed since, it "
                f"is running old bytes -- restart it (`systemctl --user restart {unit}`)")
        _failed = int(beat.get("agent_failures") or 0)
        if _failed:
            add("warning", "telegram.agent",
                f"the {surface} surface lost {_failed} agent turn(s) since it started: the reader "
                f"was offered the picker instead of an answer. The reason is in the unit's journal "
                f"(`journalctl --user -u {unit}`)")
        _flood = int(beat.get("flood_waits") or 0)
        if _flood:
            add("warning", "telegram.flood",
                f"the {surface} surface has been rate-limited {_flood} time(s) since it started: "
                f"Telegram refused pieces and the adapter waited and resent them")
        _alive = age is not None and age <= 180 and not beat.get("errors")
        if probe.get("poller") == "free" and not _alive:
            add("error", "telegram.poller",
                f"NOTHING is consuming {surface}'s inbox: the surface's own getUpdates answered "
                f"normally for @{who or 'this token'} (from {source}), so no process holds its one "
                "allowed long-poll. Messages reach Telegram and are never read. Check "
                f"`systemctl --user status {unit}` and its journal.")

    try:
        r = subprocess.run(["systemctl", "--user", "is-active", unit],
                           capture_output=True, text=True, timeout=15)
        state = (r.stdout or "").strip()
    except (OSError, subprocess.SubprocessError):
        state = ""
    if state != "active":
        add("error", "telegram.unit",
            f"the {surface} surface is DOWN: {unit} is '{state or 'not running'}'. "
            + ("Messages still reach the Chair but NOTHING answers their taps: [notify] is a "
               "separate process, so every button silently does nothing. " if surface == "dashboard"
               else "Nothing answers a sentence in a thread: the conversation is gone while the "
                    "dashboard keeps working. ")
            + f"Start it: `systemctl --user start {unit}`")

    try:
        r = subprocess.run(["systemctl", "--user", "show", unit, "-p", "MainPID", "--value"],
                           capture_output=True, text=True, timeout=15)
        pid = (r.stdout or "").strip()
        if pid.isdigit():
            with open(f"/proc/{pid}/stat") as f:
                fields = f.read().rsplit(") ", 1)[-1].split()
            start_ticks = int(fields[19])
            with open("/proc/uptime") as f:
                uptime_s = float(f.read().split()[0])
            hz = os.sysconf("SC_CLK_TCK")
            started = time.time() - uptime_s + start_ticks / hz
            modules = sorted(adapter.parent.glob("*.py"))
            newer = [p.name for p in modules if p.exists() and p.stat().st_mtime > started]
            if newer:
                add("error", "telegram.serve",
                    f"the {surface} serve is running STALE code: the process started before "
                    f"{' and '.join(newer)} was last modified, so every fix since is live for the "
                    "`deliver` process and NOT for this one. Restart it: `systemctl --user "
                    f"restart {unit}`")
    except (OSError, ValueError, subprocess.SubprocessError):
        pass


def notify_status(k) -> dict[str, Any]:
    """Read-only summary of configured Telegram surfaces."""
    conv = False
    try:
        conv = bool((k.config.get("conversational") or {}).get("enabled"))
    except Exception:
        pass
    return {"channel": CHANNEL_ID, "surfaces": ["dashboard"] + (["conversational"] if conv else [])}


def provider() -> dict[str, Any]:
    """Return the kernel `"channel"` hook provider descriptor."""
    return {
        "id": CHANNEL_ID,
        "doctor_checks": doctor_checks,
        "heal_report_checks": HEAL_REPORT_CHECKS,
        "heal_agent_checks": HEAL_AGENT_CHECKS,
        "heal_restart_checks": {"telegram.serve": restart_units},
        "lint_chat_anchor": CHAT_ANCHOR,
        "notify_status": notify_status,
    }


def register() -> dict[str, Any]:
    """Register Telegram's channel hook with `holon.core.runtime_hooks`."""
    from holon.core import runtime_hooks
    desc = provider()
    runtime_hooks.register_channel(CHANNEL_ID, desc)
    return desc
