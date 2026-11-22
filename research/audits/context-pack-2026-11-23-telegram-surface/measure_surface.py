#!/usr/bin/env python3
"""Every figure in this round's E-EVIDENCE.md, re-derivable.

WHY THIS FILE EXISTS. The context-pack protocol's rule 8: a packed figure whose producer was
thrown away is a claim. Every number in `E-EVIDENCE.md` is printed by this script against the
LIVE instance, so the reviewer — and the next operator — re-derives it instead of trusting it.

WHAT IT TOUCHES. Read-only. Telegram: `getMe`, `getWebhookInfo`, and ONE `getUpdates` with an
offset beyond any real update (which returns empty but still answers 409 Conflict if another
consumer is long-polling the same token — the liveness probe). Instance: `work.db` opened
`mode=ro&immutable=1` (no WAL replay, so a concurrent writer's newest rows can be absent; every
count is therefore a lower bound and says so), plus file mtimes and the systemd unit's presence.

WHAT IT NEVER PRINTS. A bot token, a chat id, or an absolute home path: the pack is posted to a
third-party model, and none of those is evidence the reviewer needs.

Usage:  python3 measure_surface.py [--home DIR] [--json]
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

HOME = Path(os.environ.get("HOLON_HOME") or Path.home() / "holon")
CONFIG_DIR = Path.home() / ".config" / "holon"
OPERANT_ENV = Path.home() / ".operant" / ".env"

# Telegram is IPv4-only from some hosts (the adapter's own comment records the measurement), so
# the probe filters getaddrinfo the same way the adapter does.
import socket

_orig = socket.getaddrinfo
socket.getaddrinfo = lambda host, port, family=0, type=0, proto=0, flags=0: _orig(
    host, port, socket.AF_INET, type, proto, flags)


def api(token: str, method: str, payload: dict | None = None) -> dict:
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/{method}",
        data=json.dumps(payload or {}).encode(),
        headers={"Content-Type": "application/json"})
    try:
        return json.loads(urllib.request.urlopen(req, timeout=15).read())
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read())
        except Exception:
            return {"http_status": e.code}
    except Exception as e:                                  # noqa: BLE001
        return {"transport_error": f"{type(e).__name__}: {e}"}


def tokens() -> dict[str, str]:
    """The candidate tokens, in the order the adapter itself resolves them.

    `adapters/telegram/holon_telegram.py::_config`: env `TELEGRAM_BOT_TOKEN` wins, then
    `$HOLON_HOME/telegram.json`, then `~/.config/holon/telegram.json`, then the checkout's
    placeholder. The gateway (the other stack) keeps its own in `~/.operant/.env`.
    """
    out: dict[str, str] = {}
    for key, path in (("holon-conversational:~/.config/holon/telegram.json",
                       CONFIG_DIR / "telegram.json"),
                      ("holon-conversational:$HOLON_HOME/telegram.json",
                       HOME / "telegram.json")):
        try:
            out[key] = str(json.loads(path.read_text()).get("bot_token") or "")
        except (OSError, ValueError):
            out[key] = ""
    try:
        env = OPERANT_ENV.read_text()
        m = re.search(r"^TELEGRAM_BOT_TOKEN=(.*)$", env, re.M)
        out["holon-agenticos:~/.operant/.env"] = (m.group(1).strip() if m else "")
    except OSError:
        out["holon-agenticos:~/.operant/.env"] = ""
    out["environment:TELEGRAM_BOT_TOKEN"] = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    return out


def probe_bots() -> None:
    print("== bot identity and inbound liveness ==================================")
    for label, tok in tokens().items():
        if not tok:
            print(f"[{label}] no token present at that location")
            continue
        me = api(tok, "getMe").get("result") or {}
        wh = api(tok, "getWebhookInfo").get("result") or {}
        # A non-destructive poller probe: an offset past every update returns empty, and a
        # second consumer answers 409 Conflict instead. `pending` stays 0 either way.
        probe = api(tok, "getUpdates", {"offset": 2_000_000_000, "timeout": 0, "limit": 1})
        poller = ("another consumer is polling (409 Conflict)" if probe.get("error_code") == 409
                  else "NO poller (empty, no conflict)" if probe.get("ok")
                  else f"probe inconclusive: {probe.get('description') or probe}")
        print(f"[{label}]")
        # The bot's numeric id is part of the token string, so it is never printed.
        print(f"   token    : {'present' if tok else 'ABSENT'} ({len(tok)} chars, value withheld)")
        print(f"   getMe    : ok={me.get('is_bot')} @{me.get('username')} "
              f"name={me.get('first_name')!r}")
        print(f"   webhook  : url={wh.get('url')!r} pending={wh.get('pending_update_count')}")
        print(f"   inbound  : {poller}")


def probe_instance() -> None:
    print()
    print("== instance state =====================================================")
    off = HOME / "telegram-offset"
    if off.exists():
        age = datetime.now().timestamp() - off.stat().st_mtime
        print(f"[$HOLON_HOME/telegram-offset] mtime={datetime.fromtimestamp(off.stat().st_mtime):%Y-%m-%d %H:%M:%S} "
              f"value={off.read_text().strip()!r} age={age / 3600:.1f} h")
    else:
        print("[$HOLON_HOME/telegram-offset] ABSENT")

    unit = Path.home() / ".config/systemd/user/holon-telegram-dashboard.service"
    print(f"[systemd unit] {unit.name} present={unit.exists()}")

    db = HOME / "execution/runtime/work.db"
    if not db.exists():
        print("[work.db] ABSENT")
        return
    con = sqlite3.connect(f"file:{db}?mode=ro&immutable=1", uri=True)
    con.row_factory = sqlite3.Row

    def one(sql: str, *a):
        try:
            return con.execute(sql, a).fetchone()[0]
        except Exception:                                   # noqa: BLE001
            return None

    now = datetime.now(timezone.utc)
    print(f"[work.db] read-only, immutable=1 (no WAL replay; counts are lower bounds)")
    print("[tasks by status] " + ", ".join(
        f"{r['status']}={r['n']}" for r in con.execute(
            "select status,count(*) n from tasks group by status order by n desc")))
    print("[tasks ready by stage] " + ", ".join(
        f"{r['stage']}={r['n']}" for r in con.execute(
            "select stage,count(*) n from tasks where status='ready' group by stage order by n desc")))
    print(f"[departments] {one('select count(*) from departments')}  "
          f"[employees non-retired] "
          f"{one('select count(*) from employees where status != ?', 'retired')}")
    print("[messages by kind] " + ", ".join(
        f"{r['kind']}={r['n']}" for r in con.execute(
            "select kind,count(*) n from messages group by kind order by n desc")))
    print("[messages unacked by target] " + ", ".join(
        f"{r['to_ref']}={r['n']}" for r in con.execute(
            "select to_ref,count(*) n from messages where acked_at is null "
            "group by to_ref order by n desc limit 6")))
    print(f"[schedules] enabled={one('select count(*) from schedules where enabled=1')} "
          f"disabled={one('select count(*) from schedules where enabled=0')}")
    row = con.execute("select last_run_at from schedules order by last_run_at desc limit 1").fetchone()
    print(f"[schedules] newest last_run_at={row['last_run_at'] if row else None} "
          f"(now={now.isoformat(timespec='seconds')})")
    row = con.execute("select value from settings where key='notify_ts'").fetchone()
    print(f"[settings] notify_ts={row['value'] if row else None}")
    row = con.execute("select count(*) n from events where entity='notify'").fetchone()
    print(f"[events] notify rows total={row['n']} (entity='notify', entity_id='chair')")
    for r in con.execute("select ts,note from events where entity='notify' order by ts desc limit 5"):
        print(f"   {r['ts']} note={r['note']!r}")
    print("[tasks whose title mentions telegram] " + ", ".join(
        f"{r['status']}/{r['stage']}" for r in con.execute(
            "select status,stage from tasks where title like '%elegram%' order by updated_at desc limit 6")))
    con.close()


if __name__ == "__main__":
    probe_bots()
    probe_instance()