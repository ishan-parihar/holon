#!/usr/bin/env python3
"""The Holon Command Center: a loopback console that renders the kernel, nothing more.

WHAT THIS IS. The consolidation of the standalone web console and the retired
harness dashboard (the "Holon Command Center" that lived inside the dsh Web UI).
The Python half reads the kernel (`holon ... --mode ro --json`) and EMITS OpenUI
Lang (`adapters/web/emitter.py`); the browser renders it with the vendored
`@openuidev/browser-bundle` (`adapters/web/assets/`). No model is in this loop:
every statement is a pure function of kernel JSON, so the page cannot disagree
with the kernel, cannot invent a number, and cannot render a stale verdict as
fact. The dsh dashboard's ~4,400 lines of JS are gone; its surface inventory
(pages, drawers, curated actions, fenced generic console) survives here.

PAGES (the operator's loop, not the kernel's 81 families):
  inbox (the default landing) · overview · approvals · work · org · runs ·
  departments · evolution · knowledge · ops · messages · console · settings · trace
Every row with an id opens a drawer (work / plan / employee / department /
run / thread / knowledge item / schedule / command). Writes are kernel verbs
or they do not exist; the browser carries action TOKENS, never argv, and the
server resolves tokens to argv (a forged token resolves to nothing).

THE SHAPE, measured so it is not a guess:
  - Reads are `--mode ro`. A read that opens the write door takes the migration
    path and turns a 0.2-second pane into a lock holder.
  - Latency: `plan queue` 0.183s, `digest` 0.209s, `status` 0.350s; `doctor`
    4.515s, so doctor-backed reads are cached 20s and labelled with their age.
  - The heartbeat comes from `<instance>/.clock/last_tick` directly, because
    `holon watchdog` WRITES AN INCIDENT when stale.
  - Two read-only SQLite projections (runs ledger, message threads) exist only
    where the CLI cannot express the filter; both are `mode=ro` and expire the
    day the kernel grows the verb.

LAW 2. Harness specifics live in `adapters/`. This is one, and it is why the
Chair proof it carries is a surface concern rather than a kernel one: the
kernel decides WHO may act, a surface decides whether the person MEANT it.

USAGE.

    HOLON_HOME=~/holon python3 -m adapters.web.holon_web --port 8733
"""

from __future__ import annotations

import inspect
import json
import os
import re
import sqlite3
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs

if __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from holon.core.vocab import ACTOR_CLASSES, CHAIR, DIGEST_KINDS, STAGE_READY  # noqa: E402  (the path shim above)
from adapters.web.emitter import Program, emit_error_program, num, q, short  # noqa: E402
from adapters.web import exec_panes as _exec_panes  # noqa: E402
from holon.core import vocab  # noqa: E402
try:
    from adapters.web import emitter as _emitter_mod
    _TOKEN_NS = _emitter_mod.Program._ns
except Exception:  # pragma: no cover
    _TOKEN_NS = __import__("contextvars").ContextVar("holon_web_token_ns", default="")

__all__ = ["Console", "ChairProof", "READS", "ACTIONS", "PAGES", "serve", "emit_page"]

# The one header the console's own credential rides in. Same name as `tools/web_console`, because
# two names for one credential is the next session's merge conflict.
TOKEN_HEADER = "X-Holon-Session"

# READ-ONLY, ALWAYS. A read that does not pass `--mode ro` opens the write door, takes the
# migration path, and turns a 0.2-second pane into a lock holder.
_READ_FLAGS = ["--mode", "ro", "--json"]

# Page registry: name -> builder(qs) -> (program_text, actions). A page with a
# name and no builder is a hope, not a page -- the test asserts every entry callable.
PAGES: dict = {}
READS: dict = {}
ACTIONS: dict = {}

_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")
_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")

_ASSETS_DIR = Path(__file__).resolve().parent / "assets"
_ASSET_TYPES = {".js": "application/javascript; charset=utf-8",
                ".css": "text/css; charset=utf-8"}

# Depth-visit namespaces: while a page builder runs, its Program tokens are
# minted under this namespace (the emitter's ContextVar, wired above), so a
# persisted action token can never collide with another render.

# UX Wave 2: the server-side action store. A page render persists every issued
# action spec under a per-session token (`<session-id>/<program-token>`); a
# POST resolves the token HERE instead of re-running the page builder (which
# paid a full re-read per click and dropped drawer `?id=` mutations whose
# rebuild never reproduced the clicked row). Bounded LRU + TTL, cleared on
# restart (in-memory only), keyed by the Chair session token so one session
# cannot spend another's actions. Route mutations through `holon/ux/act.py`
# where a verb exists; everything else keeps the argv path.
_ACTION_TTL_S = 600.0
_ACTION_MAX = 512
_action_store: dict = {}
_action_lock = threading.Lock()
_ACTION_SEQ = [0]


def _actionsname(token: str) -> str:
    return f"a{token}" if _TOKEN_NS.get() else token


def _action_store_put(session: str, specs: dict) -> None:
    """Persist one render's specs under this session. Bounded; oldest evicted."""
    if not session or not specs:
        return
    now = time.time()
    with _action_lock:
        for key in [k for k, v in _action_store.items() if now - v[0] > _ACTION_TTL_S]:
            del _action_store[key]
        for tok, spec in specs.items():
            _ACTION_SEQ[0] += 1
            _action_store[(session, tok)] = (now, _ACTION_SEQ[0], dict(spec))
        while len(_action_store) > _ACTION_MAX:
            oldest = min(_action_store, key=lambda kk: _action_store[kk][1])
            del _action_store[oldest]


def _action_store_get(session: str, token: str):
    if not session or not token:
        return None
    now = time.time()
    with _action_lock:
        hit = _action_store.get((session, token))
        if hit is None:
            return None
        if now - hit[0] > _ACTION_TTL_S:
            del _action_store[(session, token)]
            return None
        return dict(hit[2])


def _action_store_clear(session: str) -> None:
    with _action_lock:
        for key in [k for k in _action_store if k[0] == session]:
            del _action_store[key]


# UX verbs (holon/ux/act.py) this surface routes to, keyed by the argv pair a
# button names. The kernel router is single-sourced there; this table only
# translates a web spec (argv + posted fields) into a router call.
_UX_VERBS = {
    "plan approve": "plan-approve", "plan reject": "plan-reject",
    "task answer": "task-answer", "task cancel": "task-cancel",
    "task retry": "task-retry", "task replan": "task-replan",
    "msg reply": "msg-reply", "msg ack": "msg-ack",
    "schedule enable": "schedule-enable", "schedule disable": "schedule-disable",
}

# Warm-page cache: the ux projections are the reconciled reads (pulse/inbox/
# scorecard/evolution); each costs a subprocess spawn, so a render reuses the
# last answer for a few seconds instead of paying it per tab switch. Keyed by
# (verb, args); invalidated on any successful act. Bounded, in-memory only.
_PAGE_CACHE_TTL_S = 5.0
_page_cache: dict = {}
_page_cache_lock = threading.Lock()


def _page_cache_get(key):
    now = time.time()
    with _page_cache_lock:
        hit = _page_cache.get(key)
        if hit is not None and now - hit[0] < _PAGE_CACHE_TTL_S:
            return hit[1]
        if hit is not None:
            del _page_cache[key]
    return None


def _page_cache_put(key, value) -> None:
    with _page_cache_lock:
        _page_cache[key] = (time.time(), value)
        while len(_page_cache) > 64:
            oldest = min(_page_cache, key=lambda kk: _page_cache[kk][0])
            del _page_cache[oldest]


def _page_cache_clear() -> None:
    with _page_cache_lock:
        _page_cache.clear()


class ChairProof:
    """The per-request Chair proof. Delegates to `tools/web_console` so there is ONE implementation
    of the rule, not one per surface -- the same defect class as the allowlist's three literals."""

    def __init__(self, **kw):
        from tools import web_console as wc
        if "hosts" in kw:
            self._wc = wc.ChairProof(**kw)
        else:
            self._wc = wc.ChairProof(hosts=_hosts(), **kw)
        self.token = self._wc.mint()
        # The browser payload carries `access` (the Cf-Access-Jwt-Assertion the
        # edge injected); the handler maps it onto the checks below. Held on the
        # proof so tests construct one object and drive it.
        self.access_token = ""

    @classmethod
    def from_env(cls):
        return cls()

    def holds(self, headers) -> bool:
        return self._wc.holds(headers)

    def host_ok(self, headers) -> bool:
        return self._wc.host_ok(headers)

    def access_ok(self, headers) -> bool:
        return self._wc.access_ok(headers)

    def access_configured(self) -> bool:
        return self._wc.access_configured()

    def needs_confirm(self, argv) -> bool:
        return self._wc.needs_confirm(argv)


def _hosts():
    raw = os.environ.get("HOLON_WEB_HOSTS", "127.0.0.1,localhost,[::1]")
    return tuple(h.strip() for h in raw.split(",") if h.strip())


def _web_cfg() -> dict:
    """`[web]` from `$HOLON_HOME/holon.toml` (+ env overrides) — the lockscreen
    knobs. Read at gate-check time (mtime-cached) so flipping the mode in the
    instance config applies without a restart."""
    from tools import web_console as _wc
    return _wc._instance_web_config()


def _web_num(key: str, default):
    raw = os.environ.get({"lockscreen_mode": "HOLON_WEB_LOCKSCREEN_MODE",
                          "login_rate_limit": "HOLON_WEB_LOGIN_RATE_LIMIT",
                          "login_rate_window_s": "HOLON_WEB_LOGIN_RATE_WINDOW_S",
                          "api_rate_limit_per_min": "HOLON_WEB_API_RATE_LIMIT_PER_MIN",
                          "jwt_ttl_s": "HOLON_WEB_JWT_TTL_S"}.get(key, ""), "")
    if raw.strip():
        try:
            return type(default)(raw)
        except (TypeError, ValueError):
            pass
    val = (_web_cfg() or {}).get(key)
    if val is None or val == "":
        return default
    return val


LOCKSCREEN_HTML = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Holon — locked</title>
<style>body{font-family:system-ui,sans-serif;display:grid;place-items:center;min-height:100vh;margin:0;background:#111;color:#eee}
main{width:min(320px,90vw)}input{width:100%;padding:.6em;margin:.4em 0;box-sizing:border-box}
button{width:100%;padding:.6em}label{display:block;margin-top:.6em}#err{color:#f88;min-height:1.2em}</style></head>
<body><main><h1>Holon</h1>
<form id="f"><label for="pw">Password</label>
<input id="pw" type="password" autocomplete="current-password" required>
<div id="err" role="alert"></div><button type="submit">Unlock</button></form></main>
<script>
document.getElementById('f').addEventListener('submit',async e=>{
  e.preventDefault();
  const r=await fetch('/api/auth/login',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({password:document.getElementById('pw').value})});
  if(r.ok){location.reload();}else{
    document.getElementById('err').textContent=r.status===429?'Too many attempts — try again shortly.':'Wrong password.';
  }});
</script></body></html>"""


def _run(argv) -> tuple[int, str]:
    """Shell the real CLI read-only, exactly as an operator does.

    One positional argument on purpose: a read takes no write flags at all,
    so there is nothing to refuse. Writes go through `_write` below, which is
    also the only place tokens resolve to argv.
    """
    proc = subprocess.run([_python(), "-m", "holon", *_READ_FLAGS,
                           *[str(a) for a in argv]],
                          capture_output=True, text=True, timeout=120, cwd=_root(),
                          env=_cli_env())
    return proc.returncode, proc.stdout


def _write(argv) -> tuple[int, str]:
    """Run a write verb. Only the action dispatcher may call this."""
    proc = subprocess.run([_python(), "-m", "holon", "--json",
                           *[str(a) for a in argv]],
                          capture_output=True, text=True, timeout=300, cwd=_root(),
                          env=_cli_env())
    return proc.returncode, proc.stdout


def _python() -> str:
    """The console runs under the instance venv in production; `python3 -m holon`
    only resolves in the checkout venv. Prefer the checkout's own interp when it
    exists (tests), else the running interpreter."""
    return sys.executable


def _cli_env() -> dict:
    env = dict(os.environ)
    home = _home()
    if home and os.path.isdir(home):
        env.setdefault("HOLON_HOME", home)
    return env


def _root() -> str:
    return str(Path(__file__).resolve().parents[2])


def _home() -> str:
    return os.environ.get("HOLON_HOME", str(Path.home() / "holon"))


def _json(argv, ttl: float = 0.0):
    """Run a read and parse JSON. Returns (payload, error_str).

    `ttl` > 0 caches the parsed payload briefly (the ux projections): a tab
    switch re-renders in milliseconds instead of re-spawning the CLI, and an
    act clears the cache so the next render is truthful."""
    key = ("json", tuple(str(a) for a in argv))
    if ttl > 0:
        hit = _page_cache_get(key)
        if hit is not None:
            return hit, None
    payload, err = _json_run(list(argv))
    if ttl > 0 and err is None:
        _page_cache_put(key, payload)
    return payload, err


def _json_run(argv):
    code, out = _run(list(argv))
    text = out.strip()
    if not text:
        return None, f"empty answer from `holon {' '.join(map(str, argv))}` (exit {code})"
    try:
        return json.loads(text), None
    except ValueError:
        return None, f"unreadable answer from `holon {' '.join(map(str, argv))}`: {text[:200]}"


def _ux_json(verb_args, ttl: float = 5.0):
    """One ux projection read (`ux pulse` / `ux inbox` / …), warm-cached."""
    return _json(["ux", *verb_args], ttl=ttl)


def _ux_act_run(verb: str, target: str = "", text: str = "", note: str = "",
                confirm: bool = False, apply: bool = False) -> dict:
    """Route one mutation through `holon ux act` (the audited router)."""
    argv = ["ux", "act", verb]
    if target:
        argv.append(target)
    if text:
        argv.append(text)
    if note:
        argv += ["--note", note]
    if confirm:
        argv.append("--confirm")
    if apply:
        argv.append("--apply")
    code, out = _write(argv)
    try:
        payload = json.loads(out) if out.strip() else {"ok": not code}
    except ValueError:
        payload = {"ok": not code, "note": out[-400:]}
    if not isinstance(payload, dict):
        payload = {"ok": not code, "result": payload}
    if code and "error" not in payload:
        payload["error"] = payload.get("note") or f"ux act {verb} refused (exit {code})"
    return payload


def _action_label(argv: list[str]) -> str:
    """A button names its action: the verb pair is the part that means anything."""
    if len(argv) < 2:
        return " ".join(argv) or "run"
    head = " ".join(argv[:2])
    return head if not argv[2:] else f"{head} …"


def _call_read(fn, qs: str):
    """Invoke a pane reader with the query string it declares, or none.

    The registry mixes two shapes: `board(qs)`/`trace(qs)` take the raw query and
    `health()`/`tick()` take nothing. Calling `fn(qs)` unconditionally raised
    TypeError inside the handler, which dropped the connection without a response
    (`RemoteDisconnected` in tests/test_telegram_surface.py). The signature, not a
    name list, decides — a stubbed `lambda:` in a test and a real zero-arg reader
    are the same shape.
    """
    try:
        params = inspect.signature(fn).parameters.values()
    except (TypeError, ValueError):
        params = ()
    takes_qs = any(p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD,
                              p.VAR_POSITIONAL) for p in params)
    return fn(qs) if takes_qs else fn()


def _needs(argv) -> list:
    """The read that backs a pane name, or [] when it has none.

    A pane name may carry a query string (`/api/trace?id=run_…`): the part
    before `?` selects the pane and the query goes to the pane's function.
    """
    name, _, qs = str(argv).partition("?")
    fn = READS.get(name)
    if fn is None:
        return []
    if qs:
        return _call_read(fn, qs)
    return fn() if callable(fn) else []


def _slug(qs_args: dict) -> str | None:
    slug = (qs_args.get("dept") or [""])[0].strip()
    if not slug or not _SLUG_RE.match(slug):
        return None
    return slug


def _id(qs_args: dict, key: str = "id") -> str | None:
    raw = (qs_args.get(key) or [""])[0].strip()
    # Option-shaped values (`--stages`, `-x`) are refused outright: an id that
    # starts with a dash would become an option the moment it reaches argv.
    if not raw or raw.startswith("-") or not _ID_RE.match(raw):
        return None
    return raw


def _heartbeat_age_s() -> float | None:
    try:
        stamp = float((_home_path() / ".clock" / "last_tick").read_text().strip())
        return round(time.time() - stamp, 1)
    except (OSError, ValueError):
        return None


def _home_path() -> Path:
    return Path(os.environ.get("HOLON_HOME", str(Path.home() / "holon")))


# ---------------------------------------------------------------------------
# Page builders. Each returns (program_text, actions-dict). `qs` is the raw
# query string; builders parse it themselves (the trace guard's pattern).
# ---------------------------------------------------------------------------

def _page_overview(qs: str = ""):
    """What needs me, now: the reconciled `ux pulse` (one needs-you number every
    surface agrees on), the cached doctor verdict (never a fresh 30s pass, never
    `Doctor None errors`), and the recent activity strip. Five serial CLI reads
    became one cached projection."""
    p = Program()
    kids: list[str] = []
    pulse, err = _ux_json(["pulse"])
    if err or not isinstance(pulse, dict):
        pulse, err2 = _json(["status"])
        if not isinstance(pulse, dict):
            return emit_error_program(err or err2 or "the pulse read did not answer"), p.actions
        ny = {"approvals_ready": pulse.get("awaiting_chair", 0),
              "questions_pending": pulse.get("needs_input", 0),
              "chair_messages_unacked": 0, "critical_alerts": 0,
              "total": (pulse.get("awaiting_chair", 0) or 0) + (pulse.get("needs_input", 0) or 0)}
        pulse = {"needs_you": ny, "doctor": {}, "notify": {}, "planes": {}}
    ny = pulse.get("needs_you") or {}
    total = ny.get("total")
    tags = [p.tag(f"Needs you · {num(total)}", "danger" if isinstance(total, int) and total else "neutral"),
            p.tag(f"Approvals · {num(ny.get('approvals_ready'))}", "warning" if ny.get("approvals_ready") else "neutral"),
            p.tag(f"Questions · {num(ny.get('questions_pending'))}", "warning" if ny.get("questions_pending") else "neutral"),
            p.tag(f"Messages · {num(ny.get('chair_messages_unacked'))}", "warning" if ny.get("chair_messages_unacked") else "neutral"),
            p.tag(f"Critical · {num(ny.get('critical_alerts'))}", "danger" if ny.get("critical_alerts") else "neutral")]
    doc = pulse.get("doctor") or {}
    if isinstance(doc.get("errors"), int):
        doc_tag = (f"Doctor {doc['errors']}e/{doc.get('warnings', 0)}w"
                   + (" cached" if doc.get("cached") else ""))
        tags.append(p.tag(doc_tag, "success" if doc["errors"] == 0 else "danger"))
    notify = pulse.get("notify") or {}
    if isinstance(notify.get("lag"), (int, float)):
        tags.append(p.tag(f"Notify lag · {num(notify['lag'])}",
                          "warning" if notify["lag"] else "neutral"))
    tick = (pulse.get("planes") or {}).get("tick") or {}
    if tick.get("completed_age_s") is not None:
        tags.append(p.tag(f"Tick · {_ago(float(tick['completed_age_s']))} ago", "neutral"))
    kids.append(p.card(tags, title="Status", subtitle="What needs you, now — the reconciled pulse"))
    if isinstance(doc.get("errors"), int) and doc["errors"] > 0:
        checks = ", ".join(str(c) for c in (doc.get("checks") or [])[:6])
        kids.append(p.card([p.callout(
            "error", f"Doctor: {doc['errors']} error(s), {doc.get('warnings', '?')} warning(s)",
            (f"Failing checks: {checks}. " if checks else "")
            + "Findings and remedies are on the Operations page.")], title="Doctor"))
    elif isinstance(doc.get("errors"), int):
        kids.append(p.card([p.callout("success", "Doctor clean",
                                      f"0 errors, {doc.get('warnings', 0)} warning(s)"
                                      + (" (cached summary)" if doc.get("cached") else ".")
                                      )], title="Doctor"))
    chair_n = ny.get("approvals_chair")
    if isinstance(chair_n, int) and chair_n:
        kids.append(p.card([p.text(f"{chair_n} approval(s) are routed to the Chair by grade. "
                                   "Decide them from the Inbox (the default landing) or Approvals.")],
                           title="Chair approvals"))
    kids.append(p.card([p.text("The Inbox tab is the decision queue: approvals, questions, chair "
                               "messages, incidents, stagnation and merge audits, each with its "
                               "working action. Departments and Evolution carry the trend views.")],
                       title="Decide from the Inbox"))
    events, _ = _json(["events", "--limit", "12"], ttl=5.0)
    if isinstance(events, list) and events:
        erows = [{"seq": num(e.get("seq")), "entity": short(e.get("entity") or "", 30),
                  "change": short(f"{e.get('from_status') or ''} -> {e.get('to_status') or ''}", 60),
                  "note": short(e.get("note") or "", 220)} for e in events[:12] if isinstance(e, dict)]
        kids.append(p.card([p.table([("Seq", "seq"), ("Entity", "entity"), ("Change", "change"), ("Note", "note")], erows)],
                           title="Recent activity", subtitle="Hash-chained kernel events, newest first"))
    return p.render(kids), p.actions

def _ago(seconds: float) -> str:
    if seconds < 60:
        return f"{int(seconds)}s"
    if seconds < 3600:
        return f"{int(seconds // 60)}m"
    if seconds < 86400:
        return f"{seconds / 3600:.1f}h"
    return f"{seconds / 86400:.1f}d"


def _page_approvals(qs: str = ""):
    """The decision queue: plans awaiting a signature, with the plan drawer.

    Mirrors the DSH overview's Needs-the-Chair card + work-detail plan actions:
    approve (optional note), reject (required note), regrade (grade + why).
    The queue read is `--approver chair` (this seat signs); the full pending
    list stays one CLI call away (`plan queue --approver all`).
    """
    args = parse_qs(qs)
    pid = _id(args)
    if pid:
        return _plan_drawer(pid)
    p = Program()
    rows, err = _json(["plan", "queue", "--approver", CHAIR])
    if err:
        return emit_error_program(err), p.actions
    if not isinstance(rows, list):
        return emit_error_program("the plan queue answered " + type(rows).__name__ + ", not a list"), p.actions
    kids: list[str] = []
    if not rows:
        kids.append(p.card([p.callout("success", "Nothing is waiting on the Chair",
                                      "Plans awaiting an employee signature live in `holon plan queue --approver all` (CLI), not here.")],
                           title="Needs the Chair"))
        return p.render(kids), p.actions
    _slug(args) or None  # the lens is accepted but the queue is estate-wide
    trows = [{"title": short(q.get("title") or q.get("id") or "", 110),
              "grade": short(q.get("grade_floor") or q.get("grade") or "", 12),
              "requested_by": short(q.get("requested_by") or "", 44),
              "id": short(q.get("id") or "", 44)} for q in rows[:12] if isinstance(q, dict)]
    kids.append(p.card([p.table([("Plan", "title"), ("Grade floor", "grade"),
                                 ("Requested by", "requested_by"), ("Id (open ?id=)", "id")], trows)],
                       title=f"Needs the Chair · {len(trows)} decision(s)"))
    kids.append(p.card([p.text("Open a plan with ?id=<plan id> here to approve, reject or regrade it.")],
                       title="How to decide", subtitle="Approve, reject, or regrade — with the reason recorded"))
    return p.render(kids), p.actions


def _plan_drawer(pid: str):
    p = Program()
    plan, err = _json(["plan", "show", pid])
    if err:
        return emit_error_program(err), p.actions
    if not isinstance(plan, dict):
        return emit_error_program(f"plan {pid} answered without a row"), p.actions
    kids: list[str] = []
    kids.append(p.card([p.text(plan.get("title") or pid, 200),
                        p.text(f"Status {plan.get('status') or '?'} · grade "
                               f"{plan.get('grade_floor') or plan.get('grade') or '?'} · "
                               f"approver {short(plan.get('approver') or '', 44)} · "
                               f"requested by {short(plan.get('requested_by') or '', 44)}")],
                       title="Plan"))
    for label, key in (("Intent", "intent"), ("Acceptance", "acceptance")):
        val = plan.get(key)
        if val:
            kids.append(p.card([p.text(str(val), 1600)], title=label))
    pending = (plan.get("status") or "") in ("awaiting_approval", "pending", "approve", "awaiting")
    if pending:
        kids.append(p.card([p.field_button("Approve", ["plan", "approve", pid],
                                           [{"name": "note", "label": "Note (optional)", "flag": "--note",
                                             "kind": "string", "at": 3, "positional": False}])],
                           title="Approve"))
        kids.append(p.card([p.field_button("Reject", ["plan", "reject", pid],
                                           [{"name": "note", "label": "What must change", "flag": "--note",
                                             "kind": "string", "required": True, "at": 3, "positional": False}], confirm=True)],
                           title="Reject"))
        kids.append(p.card([p.field_button("Regrade", ["plan", "grade", pid],
                                           [{"name": "grade", "label": "Grade (0-4 or g0-g4)", "flag": "",
                                             "kind": "string", "required": True, "at": 3, "positional": True},
                                            {"name": "note", "label": "Why", "flag": "--note",
                                             "kind": "string", "required": True, "at": 4, "positional": False}])],
                           title="Regrade"))
    return p.render(kids), p.actions


def _page_work(qs: str = ""):
    """The work graph: stage board grouped by stage, or one work drawer when ?id=."""
    args = parse_qs(qs)
    wid = _id(args)
    if wid:
        return _work_drawer(wid)
    p = Program()
    slug = _slug(args)
    argv = ["task", "list", "--stages", "--limit", "400"]
    if slug:
        argv += ["--dept", slug]
    rows, err = _json(argv)
    if err:
        return emit_error_program(err), p.actions
    if not isinstance(rows, list):
        return emit_error_program("the work read answered " + type(rows).__name__ + ", not a list"), p.actions
    kids: list[str] = []
    title = f"Stage board{(' · ' + slug) if slug else ''} · {len(rows)} rows (limit 400)"
    if not rows:
        kids.append(p.card([p.callout("info", "No open stage work.",
                                      "Nothing is ready to claim" + ("." if slug else " — name a department with ?dept= to scope the board."))],
                           title=title))
        return p.render(kids), p.actions
    groups: dict[str, list] = {}
    for r in rows:
        stage = str(r.get("stage") or "(work)")
        groups.setdefault(stage, []).append({
            "title": short(r.get("title") or r.get("id") or "", 110),
            "status": short(r.get("status") or "", 30),
            "priority": num(r.get("priority")),
            "risk": short(r.get("risk") or "", 20),
            "id": short(r.get("id") or "", 40),
            "dept": short(r.get("dept") or r.get("dept_id") or "", 30)})
    ordered = sorted(groups.items(), key=lambda kv: -len(kv[1]))
    blocked_n = sum(1 for g in groups.values() for r in g if r["status"] == "blocked")
    kids.append(p.card([p.tag(f"{len(rows)} row(s)", "info"),
                        p.tag(f"{len(groups)} stage(s)", "neutral"),
                        p.tag(f"{blocked_n} blocked", "warning" if blocked_n else "neutral")],
                       title="Work graph", subtitle="Grouped by stage — open a row's id here or on Trace"))
    kids.append(p.divider())
    for stage, grows in ordered:
        kids.append(p.card([p.table([("Title", "title"), ("Status", "status"), ("Priority", "priority"), ("Risk", "risk"),
                                     ("Id (opens here)", "id")],
                                    grows[:8])], title=f"{stage} · {len(grows)}"))
    kids.append(p.card([p.text("Open any row's work id in the Trace page, or append ?id=<task id> here, to see its stages, runs and plan.")],
                       title="How to drill in", subtitle="Every row is a door — stages, runs, and the causal story sit behind it"))
    return p.render(kids), p.actions


def _work_drawer(wid: str):
    p = Program()
    payload, err = _json(["task", "show", wid])
    if err:
        return emit_error_program(err), p.actions
    work = payload.get("work") if isinstance(payload, dict) else None
    if not isinstance(work, dict):
        return emit_error_program(f"work {wid} answered without a work row"), p.actions
    kids: list[str] = []
    kids.append(p.card([p.text(work.get("title") or wid, 200),
                        p.text(f"Stage {work.get('stage') or '(work)'} · status {work.get('status') or '?'} · "
                               f"priority {num(work.get('priority'))} · risk {short(work.get('risk') or '', 20)}")],
                       title="Work"))
    for label, key in (("Why this exists (intent)", "intent"), ("What accepted means", "acceptance"),
                       ("What is blocking it", "blocked_reason")):
        val = work.get(key)
        if val:
            kids.append(p.card([p.text(str(val), 1200)], title=label))
    if work.get("blocked_reason"):
        kids.insert(1, p.card([p.callout("warning", "This work is blocked",
                                         short(work.get("blocked_reason"), 300))],
                              title="Blocker"))
    specs = []
    if work.get("status") in ("open", STAGE_READY, "waiting", "blocked"):
        specs.append((f"Cancel {wid}", ["task", "cancel", wid, "--note", "cancelled from command center"], True))
        specs.append((f"Replan {wid}", ["task", "replan", wid], True))
    if specs:
        kids.append(p.card([p.buttons(specs)], title="Actions on this work",
                           subtitle="Destructive verbs ask once more before they run"))
    tree, _ = _json(["task", "tree", wid])
    if isinstance(tree, dict) and tree.get("root"):
        kids.append(p.card([p.text(f"Root work {tree.get('root')}", 200)], title="Tree"))
    kids.append(p.card([p.text(f"Trace everything about this work at the Trace page with id {wid}.")],
                       title="Causal story"))
    return p.render(kids), p.actions


def _page_org(qs: str = ""):
    """Departments and people: dept cards, then employees with driver + actions."""
    args = parse_qs(qs)
    eid = _id(args, "emp")
    if eid:
        return _employee_drawer(eid)
    p = Program()
    depts, err = _json(["dept", "list"])
    emps, _ = _json(["emp", "list"])
    if err:
        return emit_error_program(err), p.actions
    kids: list[str] = []
    paused_n = sum(1 for e in (emps or []) if isinstance(e, dict) and e.get("status") == "paused")
    active_n = sum(1 for e in (emps or []) if isinstance(e, dict) and e.get("status") == "active")
    if isinstance(depts, list) and depts:
        kids.append(p.card([p.tag(f"{len(depts)} department(s)", "info"),
                            p.tag(f"{active_n} active employee(s)", "success"),
                            p.tag(f"{paused_n} paused", "warning" if paused_n else "neutral")],
                           title="Organization", subtitle="Roster shape — drill into a department or employee below"))
        kids.append(p.divider())
    if isinstance(depts, list) and depts:
        head_of = {str(e.get("id")): e.get("name") for e in (emps or []) if isinstance(e, dict)}
        rows = [{"department": short(d.get("name") or d.get("slug") or "", 60),
                 "slug": short(d.get("slug") or "", 30),
                 "head": short(head_of.get(str(d.get("head_id") or "")) or (d.get("head_id") or "vacant"), 40),
                 "status": short(d.get("status") or "", 20),
                 "mission": short(d.get("mission") or "", 90)} for d in depts if isinstance(d, dict)]
        kids.append(p.card([p.table([("Department", "department"), ("Slug", "slug"), ("Head", "head"), ("Status", "status"), ("Mission", "mission")], rows)],
                           title=f"Departments · {len(rows)}"))
    if isinstance(emps, list) and emps:
        rows = [{"employee": short(e.get("name") or "", 40), "title": short(e.get("title") or "", 50),
                 "driver": short(e.get("driver") or "?", 20), "status": short(e.get("status") or "", 20),
                 "id": short(e.get("id") or "", 44)} for e in emps if isinstance(e, dict)]
        kids.append(p.card([p.table([("Employee", "employee"), ("Title", "title"), ("Driver", "driver"), ("Status", "status"), ("Id (open ?emp=)", "id")], rows)],
                           title=f"Employees · {len(rows)}"))
    return p.render(kids), p.actions


def _employee_drawer(eid: str):
    p = Program()
    emp, err = _json(["emp", "show", eid])
    if err:
        return emit_error_program(err), p.actions
    if not isinstance(emp, dict):
        return emit_error_program(f"employee {eid} answered without a row"), p.actions
    kids = [p.card([p.text(emp.get("name") or eid, 120),
                    p.text(f"{emp.get('title') or ''} · driver {emp.get('driver') or '?'} · status {emp.get('status') or '?'}")],
                   title="Employee")]
    if emp.get("job_description"):
        kids.append(p.card([p.text(str(emp["job_description"]), 1800)], title="Job description"))
    specs = []
    if emp.get("status") == "active":
        specs.append((f"Pause {emp.get('name') or eid}", ["hr", "pause", eid], True))
    elif emp.get("status") == "paused":
        specs.append((f"Activate {emp.get('name') or eid}", ["hr", "activate", eid], False))
    for drv in ("jcode", "claude-code", "operant", "generic-shell"):
        if drv != emp.get("driver"):
            specs.append((f"Rebind driver to {drv}", ["hr", "set-driver", eid, "--driver", drv,
                                                      "--reason", "command center"], True))
    if specs:
        kids.append(p.card([p.buttons(specs)], title="Actions on this employee"))
    return p.render(kids), p.actions


def _page_runs(qs: str = ""):
    """The execution ledger: recent runs with the cause of every failure."""
    args = parse_qs(qs)
    rid = _id(args, "run")
    if rid:
        return _run_drawer(rid)
    p = Program()
    payload, err = _json(["observe", "runs", "--limit", "60"])
    if err:
        return emit_error_program(err), p.actions
    runs = payload.get("runs") if isinstance(payload, dict) else None
    if not isinstance(runs, list):
        return emit_error_program("the runs read answered without a runs list"), p.actions
    kids: list[str] = []
    def _run_tag(r):
        st = str(r.get("status") or "").lower()
        variant = ("success" if st in ("succeeded", "success", "ok", "done") else
                   "danger" if st in ("failed", "error", "refused", "timed_out", "timeout") else
                   "warning" if st in ("running", "queued", "pending") else "neutral")
        return p.tag(f"{r.get('status') or '?'}", variant)
    failed = [r for r in runs if isinstance(r, dict) and str(r.get("status") or "").lower() in ("failed", "error", "refused", "timed_out", "timeout")]
    kids.append(p.card([p.tag(f"{len(runs)} run(s)", "info"),
                        _run_tag(runs[0]) if runs else p.tag("no runs", "neutral"),
                        p.tag(f"{len(failed)} failed", "danger" if failed else "success")],
                       title="Execution ledger", subtitle="Recent runs — open ?run=<id> for the causal story"))
    if failed:
        kids.append(p.card([p.callout("error", f"{len(failed)} recent failure(s)",
                                      short(failed[0].get("failure_class") or failed[0].get("why") or "see Runs table for the cause", 300))],
                           title="Latest failure"))
        kids.append(p.divider())
    rows = [{"run": short(r.get("id") or "", 44), "kind": short(r.get("kind") or "", 20),
             "driver": short(r.get("driver") or "?", 16), "status": short(r.get("status") or "", 16),
             "duration": num(r.get("duration_s")), "tokens": num(r.get("tokens_in")),
             "cause": short(r.get("failure_class") or r.get("why") or "", 60),
             "work": short(r.get("task_id") or "", 44)} for r in runs if isinstance(r, dict)]
    kids.append(p.card([p.table([("Run (open ?run=)", "run"), ("Kind", "kind"), ("Driver", "driver"),
                                 ("Status", "status"), ("Duration s", "duration"), ("Tokens in", "tokens"),
                                 ("Cause", "cause"), ("Work", "work")], rows)],
                       title=f"Runs · {len(rows)}"))
    disp, _ = _json(["dispatches"])
    dlist = disp if isinstance(disp, list) else (disp.get("dispatches") if isinstance(disp, dict) else None)
    if isinstance(dlist, list) and dlist:
        drows = [{"dispatch": short(d.get("id") or "", 40), "employee": short(d.get("employee") or d.get("employee_id") or "", 40),
                  "outcome": short(d.get("outcome") or "", 20), "why": short(d.get("why") or "", 80)} for d in dlist[:15] if isinstance(d, dict)]
        kids.append(p.card([p.table([("Dispatch", "dispatch"), ("Employee", "employee"), ("Outcome", "outcome"), ("Why", "why")], drows)],
                           title="Recent dispatches", subtitle="Refusals are named, not hidden"))
    return p.render(kids), p.actions


def _run_drawer(rid: str):
    p = Program()
    payload, err = _json(["run", "show", rid])
    if err:
        return emit_error_program(err), p.actions
    run = payload.get("run") if isinstance(payload, dict) else None
    if not isinstance(run, dict):
        return emit_error_program(f"run {rid} answered without a run row"), p.actions
    kids = [p.card([p.text(rid, 120),
                    p.text(f"{run.get('kind') or ''} · driver {run.get('driver') or '?'} · status {run.get('status') or '?'} · "
                           f"{num(run.get('duration_s'))}s · tokens {num(run.get('tokens_in'))}/{num(run.get('tokens_out'))}")],
                   title="Run")]
    if run.get("failure_class"):
        kids.insert(1, p.card([p.callout("error", "This run failed", short(run.get("failure_class"), 300))],
                              title="Outcome"))
    for label, key in (("Failure class", "failure_class"), ("Failure evidence", "failure_evidence")):
        if run.get(key):
            kids.append(p.card([p.text(str(run[key]), 900)], title=label))
    log_tail = run.get("log_tail") or run.get("stdout_tail") or ""
    if log_tail:
        kids.append(p.card([p.text(str(log_tail)[-2000:], 2000)], title="Driver log (tail)"))
    else:
        kids.append(p.card([p.text("Open the Trace page with this run id for the causal story, brief and artifacts.")],
                           title="Evidence"))
    return p.render(kids), p.actions


def _page_knowledge(qs: str = ""):
    """Recall + memory + skills + playbooks + capabilities, each a card of rows.

    A live search rides at the top: `?q=<query>` runs `memory search` (and the
    joined recall family names the same query) so the page answers a question
    instead of only listing what exists."""
    p = Program()
    kids: list[str] = []
    q_args = parse_qs(qs)
    query = (q_args.get("q") or [""])[0].strip()
    if query and not query.startswith("-"):
        kids.append(p.card([p.text(f"Search: {short(query, 120)}")], title="Knowledge search"))
        mem, merr = _json(["memory", "search", query], ttl=5.0)
        if isinstance(mem, list) and mem:
            rows = [{"id": short(m.get("id") or "", 44),
                     "kind": short(m.get("kind") or "", 20),
                     "text": short(m.get("text") or m.get("body") or m.get("content") or "", 160)}
                    for m in mem[:30] if isinstance(m, dict)]
            kids.append(p.card([p.table([("Id", "id"), ("Kind", "kind"), ("Text", "text")], rows)],
                               title=f"Memory hits · {len(mem)}"))
        elif merr:
            kids.append(p.card([p.callout("warning", "Memory search did not answer", short(merr, 300))],
                               title="Memory hits"))
        else:
            kids.append(p.card([p.callout("info", "No memory hits", "Nothing in institutional memory matches that query.")],
                               title="Memory hits"))
    skills, err = _json(["skill", "list"])
    if isinstance(skills, list) and skills:
        rows = [{"skill": short(s.get("name") or "", 50), "description": short(s.get("description") or "", 110)}
                for s in skills[:40] if isinstance(s, dict)]
        kids.append(p.card([p.table([("Skill", "skill"), ("Description", "description")], rows)],
                           title=f"Skills · {len(skills)}"))
    elif err:
        kids.append(p.card([p.text(f"Skills read failed: {err}", 300)], title="Skills"))
    mem, _ = _json(["memory", "search", ""])
    if isinstance(mem, list) and mem:
        rows = [{"id": short(m.get("id") or "", 44), "text": short(m.get("text") or m.get("body") or "", 120)}
                for m in mem[:30] if isinstance(m, dict)]
        kids.append(p.card([p.table([("Memory", "id"), ("Text", "text")], rows)], title=f"Memory · {len(mem)}"))
    plays, _ = _json(["playbook", "list"])
    if isinstance(plays, list) and plays:
        rows = [{"playbook": short(x.get("name") or x.get("id") or "", 60)} for x in plays[:30] if isinstance(x, dict)]
        kids.append(p.card([p.table([("Playbook", "playbook")], rows)], title=f"Playbooks · {len(plays)}"))
    caps, _ = _json(["capability", "list"])
    if isinstance(caps, list) and caps:
        rows = [{"capability": short(c.get("name") or c.get("id") or "", 60)} for c in caps[:30] if isinstance(c, dict)]
        kids.append(p.card([p.table([("Capability", "capability")], rows)], title=f"Capabilities · {len(caps)}"))
    if not query:
        kids.append(p.card([p.text("Search this page with ?q=<query> (e.g. /api/page/knowledge?q=deadline) "
                                   "to run a live memory search. The Console page's `recall <query>` "
                                   "joins memory, episodes, skills and playbooks in one answer.")],
                           title="Joined recall", subtitle="One query across every knowledge surface"))
    return p.render(kids), p.actions


def _page_ops(qs: str = ""):
    """Schedules, doctor findings with remedies, audit, guards, lifecycle, scopes."""
    p = Program()
    kids: list[str] = []
    scheds, _ = _json(["schedule", "list"])
    if isinstance(scheds, list):
        enabled_n = sum(1 for s in scheds if isinstance(s, dict) and s.get("enabled"))
        streaks = [(str(s.get("id") or ""), int(s.get("failure_streak") or 0))
                   for s in scheds if isinstance(s, dict) and int(s.get("failure_streak") or 0) > 0]
        streaks.sort(key=lambda kv: -kv[1])
        kids.append(p.card([p.tag(f"{len(scheds)} schedule(s)", "info"),
                            p.tag(f"{enabled_n} enabled", "success"),
                            p.tag(f"{len(streaks)} failing", "danger" if streaks else "success")],
                           title="Operations", subtitle="Schedules, doctor, guards, audit — maintenance actions below"))
        if streaks:
            kids.append(p.card([p.callout("warning", f"{len(streaks)} schedule(s) in failure backoff",
                                          f"Worst: {streaks[0][0]} · streak {streaks[0][1]}. Remedies stay in the kernel; this page names them.")],
                               title="Schedules needing attention"))
        kids.append(p.divider())
        rows = [{"schedule": short(s.get("id") or "", 40), "cron": short(s.get("cron") or "", 24),
                 "enabled": num(s.get("enabled")), "stage": short(s.get("stage") or "", 20),
                 "missed": num(s.get("missed")), "streak": num(s.get("failure_streak")),
                 "employee": short(s.get("employee_id") or s.get("employee") or "", 40)}
                for s in scheds[:60] if isinstance(s, dict)]
        kids.append(p.card([p.table([("Schedule", "schedule"), ("Cron", "cron"), ("Enabled", "enabled"),
                                     ("Stage", "stage"), ("Missed", "missed"), ("Fail streak", "streak"),
                                     ("Employee", "employee")], rows)],
                           title=f"Schedules · {len(scheds)}"))
    doctor, _ = _json(["doctor"])
    findings = doctor.get("findings") if isinstance(doctor, dict) else None
    if isinstance(findings, list) and findings:
        errs = [f for f in findings if isinstance(f, dict) and str(f.get("severity") or "").lower() in ("error", "critical")]
        if errs:
            kids.append(p.card([p.callout("error", f"Doctor: {len(errs)} error finding(s)",
                                          short(errs[0].get("message") or errs[0].get("check") or "", 300))],
                               title="Doctor"))
        rows = [{"check": short(f.get("check") or "", 50), "severity": short(f.get("severity") or "", 16),
                 "message": short(f.get("message") or "", 110)} for f in findings[:40] if isinstance(f, dict)]
        kids.append(p.card([p.table([("Check", "check"), ("Severity", "severity"), ("Message", "message")], rows)],
                           title="Doctor findings", subtitle="Remedies run from Maintenance below"))
    else:
        kids.append(p.card([p.callout("success", "No doctor findings", "The doctor read reported no findings.")],
                           title="Doctor findings"))
    audit, _ = _json(["audit", "walk"])
    if audit is not None:
        kids.append(p.card([p.text(_summarise(audit), 600)], title="Audit chain"))
    guards, _ = _json(["guards"])
    if isinstance(guards, list) and guards:
        rows = [{"guard": short(g.get("id") or g.get("name") or "", 50),
                 "check": short(g.get("check") or "", 40)} for g in guards[:30] if isinstance(g, dict)]
        kids.append(p.card([p.table([("Guard", "guard"), ("Re-checks", "check")], rows)], title=f"Incident guards · {len(guards)}"))
    specs = [("Run a tick", ["tick"], False), ("Re-run smoke", ["smoke"], False),
             ("Run doctor", ["doctor"], False), ("Verify the audit chain", ["audit", "walk"], False)]
    kids.append(p.card([p.buttons(specs)], title="Maintenance", subtitle="Kernel verbs — results name their own refusal or success"))
    return p.render(kids), p.actions


def _summarise(payload) -> str:
    if isinstance(payload, dict):
        bits = [f"{k}: {num(v)}" for k, v in list(payload.items())[:6] if isinstance(v, (int, float, str, bool))]
        return " · ".join(bits) or "answered"
    return str(payload)[:600]


def _page_messages(qs: str = ""):
    """The Chair's inbox: messages with thread ids, and working Reply/Ack.

    Unacked rows addressed to the Chair carry their actions inline (reply asks
    for text, ack is one click); the thread drawer repeats them per message."""
    p = Program()
    msgs, err = _json(["msg", "inbox"], ttl=5.0)
    if err:
        return emit_error_program(err), p.actions
    if not isinstance(msgs, list):
        return emit_error_program("the inbox read answered " + type(msgs).__name__ + ", not a list"), p.actions
    kids: list[str] = []
    args = parse_qs(qs)
    tid = _id(args, "id")
    if tid:
        thread, _ = _json(["msg", "thread", tid])
        items = thread if isinstance(thread, list) else (thread.get("messages") if isinstance(thread, dict) else None)
        if isinstance(items, list):
            trows = [{"from": short(m.get("sender") or "", 44), "kind": short(m.get("kind") or "", 16),
                      "body": short(m.get("body") or "", 140), "id": short(m.get("id") or "", 44)}
                     for m in items if isinstance(m, dict)]
            kids.append(p.card([p.table([("From", "from"), ("Kind", "kind"), ("Body", "body"), ("Id", "id")], trows)],
                               title=f"Thread {tid}"))
            cards: list[str] = []
            for m in items:
                if not isinstance(m, dict) or m.get("acked_at"):
                    continue
                mid = str(m.get("id") or "")
                if not mid:
                    continue
                lab = f"Reply {short(m.get('sender') or mid, 24)}"
                cards.append(p.field_button(lab, ["msg", "reply", mid],
                                            [{"name": "text", "label": "Reply text", "flag": "",
                                              "kind": "string", "required": True, "at": 3, "positional": True}]))
                cards.append(p.button(f"Ack {short(m.get('sender') or mid, 24)}", ["msg", "ack", mid]))
            if cards:
                kids.append(p.card(cards, title="Answer in this thread"))
        else:
            kids.append(p.card([p.callout("warning", "Thread unread", f"Thread {tid} did not answer with messages.")],
                               title=f"Thread {tid}"))
    if not msgs:
        kids.append(p.card([p.callout("success", "Inbox empty", "Nothing is unacknowledged. New items land here first.")],
                           title="Messages · 0"))
        return p.render(kids), p.actions
    senders = {str(m.get("sender") or "") for m in msgs if isinstance(m, dict)}
    kinds = {str(m.get("kind") or "?") for m in msgs if isinstance(m, dict)}
    kids.append(p.card([p.tag(f"{len(msgs)} message(s)", "info"),
                        p.tag(f"{len(senders)} sender(s)", "neutral"),
                        p.tag(", ".join(sorted(kinds))[:40], "neutral")],
                       title="Inbox", subtitle="Open a thread with ?id=<thread id>"))
    rows = [{"from": short(m.get("sender") or "", 44), "kind": short(m.get("kind") or "", 16),
             "body": short(m.get("body") or "", 120), "thread": short(m.get("thread_id") or m.get("id") or "", 44),
             "id": short(m.get("id") or "", 44)}
            for m in msgs[:40] if isinstance(m, dict)]
    kids.append(p.card([p.table([("From", "from"), ("Kind", "kind"), ("Body", "body"), ("Thread (open ?id=)", "thread"), ("Id", "id")], rows)],
                       title=f"Messages · {len(msgs)}"))
    cards = []
    for m in msgs:
        if not isinstance(m, dict) or m.get("acked_at"):
            continue
        mid = str(m.get("id") or "")
        if not mid:
            continue
        who = short(m.get("sender") or mid, 24)
        cards.append(p.field_button(f"Reply to {who}", ["msg", "reply", mid],
                                    [{"name": "text", "label": "Reply text", "flag": "",
                                      "kind": "string", "required": True, "at": 3, "positional": True}]))
        cards.append(p.button(f"Ack {who}", ["msg", "ack", mid]))
    if cards:
        kids.append(p.card(cards, title="Reply / Ack",
                           subtitle="Unacknowledged messages addressed to the Chair"))
    return p.render(kids), p.actions

_GLOBAL_FLAGS = {"--home", "--token", "--json", "--compact", "--full",
                 "--mode", "--command-id", "--supersedes", "-h", "--help"}
_SAFE_VALUE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_./:+-]*$")


def _console_field_specs(cmd: str, spec) -> tuple[list[dict], list[str]]:
    """Build fillable field declarations from one catalogue command schema.

    The manifest owns the fence: path/shell args are never fillable, global
    flags are infrastructure, booleans are not posted as values, and any args
    beyond the server-known command prefix are refused in the form. Returns
    (fields, notes). Each field carries its slot name (FormControl Input
    name), argv flag, insertion point, requiredness, and help text.
    """
    if not isinstance(spec, list):
        return [], [f"holon {cmd}: no full schema returned."]
    row = next((x for x in spec if isinstance(x, dict)
                and x.get("command") == cmd), None)
    if row is None:
        return [], [f"holon {cmd}: command is not in the full catalogue."]

    notes: list[str] = []
    if not row.get("offerable", True):
        notes.append(
            "This command is marked non-offerable in the kernel catalogue, "
            "so the browser console does not offer it a run form.")
    if row.get("freeform"):
        notes.append(
            "This command has a free-form tail; the tail is not offered in "
            "the browser. Run the fixed arguments from the CLI if needed.")
    if row.get("mutates"):
        notes.append("This command mutates instance state.")

    base_argv = cmd.split()
    fields: list[dict] = []
    positional_at = len(base_argv)
    for arg in row.get("args") or []:
        if not isinstance(arg, dict):
            continue
        name = str(arg.get("name") or "").strip()
        flag = str(arg.get("flag") or "").strip()
        if not name or name in {"home", "token", "json", "compact", "full",
                                "mode", "command-id", "supersedes"}:
            continue
        if flag in _GLOBAL_FLAGS:
            continue
        if arg.get("path") or arg.get("shell"):
            notes.append(f"{name}: fenced ({'path' if arg.get('path') else 'shell'}); never fillable.")
            continue
        if arg.get("freeform"):
            notes.append(f"{name}: free-form tail; not offered in the browser form.")
            continue
        if arg.get("kind") == "boolean":
            notes.append(f"{name}: boolean flag; omitted from this form.")
            continue
        # Browser forms are for typed values, not unbounded shell text.
        if arg.get("kind") not in (None, "string", "integer", "number"):
            notes.append(f"{name}: unsupported kind {arg.get('kind')}; not offered in this form.")
            continue
        required = bool(arg.get("required"))
        if arg.get("positional"):
            fields.append({"name": name, "label": name,
                           "flag": "", "kind": str(arg.get("kind") or "string"),
                           "required": required, "at": positional_at,
                           "positional": True,
                           "help": str(arg.get("help") or "")})
            positional_at += 1
        else:
            if not flag.startswith("--"):
                notes.append(f"{name}: option flag is not browser-safe; not offered.")
                continue
            fields.append({"name": name, "label": name,
                           "flag": flag, "kind": str(arg.get("kind") or "string"),
                           "required": required, "at": len(base_argv),
                           "positional": False,
                           "help": str(arg.get("help") or "")})
        choices = arg.get("choices")
        if isinstance(choices, list) and choices:
            notes.append(f"{name}: choices {', '.join(str(c) for c in choices[:12])}.")

    if not row.get("offerable", True):
        return [], notes
    return fields, notes


def _console_command_id(raw: str) -> tuple[str | None, str | None]:
    cmd = " ".join((raw or "").strip().split())
    if not cmd:
        return None, "Choose a command."
    if cmd.startswith("-"):
        return None, "Command ids may not start with a dash."
    if len(cmd) > 120 or not _SAFE_VALUE_RE.match(cmd.replace(" ", "_")):
        return None, "Command id is not browser-safe."
    return cmd, None


def _validate_console_fields(fields: list[dict], values) -> tuple[list[str], str | None]:
    """Validate browser-submitted form values against server declarations.

    Returns (argv_pieces_in_insertion_order, error). This function intentionally
    does not know the fixed argv prefix: /api/act inserts pieces at each
    field's declared `at` index. Required is enforced there too.
    """
    if values is None:
        values = {}
    if not isinstance(values, dict):
        return [], "fields must be an object"
    pieces: list[str] = []
    for f in fields:
        slot = str(f.get("slot") or "")
        name = str(f.get("name") or "")
        raw = values.get(slot, values.get(name))
        if isinstance(raw, dict):
            raw = raw.get("value")
        if raw is None or str(raw).strip() == "":
            if f.get("required"):
                return [], f"{name} is required"
            continue
        val = str(raw)
        if val.startswith("-"):
            return [], f"{name} may not start with a dash"
        if "\n" in val or "\r" in val or "\x00" in val:
            return [], f"{name} may not contain line breaks"
        kind = str(f.get("kind") or "string")
        if kind == "integer":
            try:
                val = str(int(val))
            except ValueError:
                return [], f"{name} must be an integer"
        elif kind == "number":
            try:
                float(val)
            except ValueError:
                return [], f"{name} must be a number"
        flag = str(f.get("flag") or "")
        pieces.append(f"{flag}={val}" if flag else val)
    return pieces, None


def _page_console(qs: str = ""):
    """Every kernel family as a searchable list; ?cmd=<command> renders its form.

    Forms are built from the catalogue's own arg schemas (lazy: one
    `holon help --json --command-id <cmd> --full` per opened command).
    Arguments typed path/shell are fenced: listed as never fillable, never
    offered as fields, and never sent. The run button is tokenized exactly
    like every other write: the browser posts the token plus typed field
    values; the server rebuilds argv from the catalogue declaration.
    """
    p = Program()
    args = parse_qs(qs)
    raw_cmd = (args.get("cmd") or [""])[0]
    cmd, cmd_err = _console_command_id(raw_cmd) if raw_cmd else (None, None)
    families, err = _json(["help", "--json"])
    kids: list[str] = []
    fam_list = []
    if isinstance(families, dict):
        fam_list = families.get("families") or []
    if cmd_err:
        kids.append(p.card([p.text(cmd_err)], title="Console"))
    elif cmd:
        spec, serr = _json(["help", "--json", "--command-id", cmd, "--full"])
        if serr:
            return emit_error_program(serr), p.actions
        fields, notes = _console_field_specs(cmd, spec)
        form_kids: list[str] = []
        if notes:
            form_kids.append(p.text(" ".join(notes), 1200))
        if fields:
            form_kids.append(p.field_button(
                f"Run {cmd}", cmd.split(), fields))
        else:
            form_kids.append(p.text(
                "No browser-safe fillable arguments are offered for this "
                "command. Fenced/global/boolean/free-form arguments are "
                "never sent from the browser.", 800))
        kids.append(p.card(form_kids, title=f"holon {cmd}"))
        kids.append(p.card([p.text("Fill only the fields the kernel schema declares. Path/shell arguments are fenced and never sent; the server rebuilds argv on submit.")],
                           title="How this form works"))
    if isinstance(fam_list, list):
        rows = [{"command": short(f.get("line") or "", 60), "actor": short(f.get("actor") or "", 16),
                 "open": short(f.get("line") or "", 60)} for f in fam_list if isinstance(f, dict)]
        kids.append(p.card([p.table([("Command", "command"), ("Actor", "actor"), ("Open with ?cmd=", "open")], rows)],
                           title=f"Command catalogue · {len(rows)} families"))
    if not kids:
        kids.append(p.card([p.text("The command catalogue could not be read.")], title="Console"))
    return p.render(kids), p.actions


def _page_settings(qs: str = ""):
    """Configuration truth: effective values, whether the file sets them, identity."""
    p = Program()
    kids: list[str] = []
    who, _ = _json(["whoami"])
    cfg, _ = _json(["config", "show"])
    drivers, _ = _json(["drivers"])
    sections = cfg.get("sections") if isinstance(cfg, dict) else None
    sec_n = len(sections) if isinstance(sections, dict) else 0
    drv_n = len(drivers) if isinstance(drivers, dict) else 0
    tags = []
    if isinstance(who, dict):
        tags.append(p.tag(str(who.get("principal") or "principal"), "info"))
    if sec_n:
        tags.append(p.tag(f"{sec_n} config section(s)", "neutral"))
    if drv_n:
        tags.append(p.tag(f"{drv_n} driver(s)", "success"))
    if tags:
        kids.append(p.card(tags, title="Settings",
                           subtitle="Effective configuration — the file's say and the fallback are both shown"))
        kids.append(p.divider())
    if isinstance(who, dict):
        kids.append(p.card([p.text(f"Principal {who.get('principal') or '?'} · home {who.get('home') or '?'}")],
                           title="Identity", subtitle="This console acts as the Chair process"))
    if isinstance(sections, dict):
        srows = []
        for sec, keys in list(sections.items())[:40]:
            if isinstance(keys, dict):
                for k, v in list(keys.items())[:12]:
                    if isinstance(v, dict):
                        srows.append({"section": short(sec, 30), "key": short(k, 40),
                                      "value": short(v.get("value"), 50), "source": short(v.get("source") or "", 20)})
        kids.append(p.card([p.table([("Section", "section"), ("Key", "key"), ("Effective value", "value"), ("Set by", "source")], srows)],
                           title="Configuration keys", subtitle="Effective value · whether the file sets them"))
    if isinstance(drivers, dict) and drivers:
        rows = [{"driver": short(name, 40), "stages": short(", ".join(info.get("stages") or []), 90)}
                for name, info in drivers.items() if isinstance(info, dict)]
        kids.append(p.card([p.table([("Driver", "driver"), ("Stages", "stages")], rows)], title="Drivers"))
    return p.render(kids), p.actions


def _page_trace(qs: str = ""):
    """The causal story of one id (kept from the old console's trace pane)."""
    args = parse_qs(qs)
    tid = _id(args, "id")
    p = Program()
    kids: list[str] = []
    if not tid:
        kids.append(p.card([p.callout("info", "Name an id to trace",
                                      "?id=<work|run|task|dispatch|schedule id or event seq> in this page's URL. The causal story renders here, named, never guessed.")],
                           title="Trace"))
        return p.render(kids), p.actions
    payload, err = _json(["trace", tid])
    if err:
        return emit_error_program(err), p.actions
    kids.append(p.card([p.tag(f"tracing {tid}", "info"),
                        p.text(_summarise(payload), 1200)],
                       title=f"Trace · {tid}", subtitle="The kernel's causal story for this id"))
    return p.render(kids), p.actions


def _page_inbox(qs: str = ""):
    """The default landing: the reconciled pulse strip over the six decision
    queues (`holon ux pulse` + `holon ux inbox`) — approvals, questions, chair
    messages, cause-grouped incidents, stagnation, merge audits — each item
    carrying its working action (approve, answer, reply/ack, retry/cancel,
    batch-triage preview). One cached projection pair, not five serial reads."""
    p = Program()
    kids: list[str] = []
    pulse, _perr = _ux_json(["pulse"])
    inbox, ierr = _ux_json(["inbox"])
    if not isinstance(inbox, dict):
        return emit_error_program(ierr or "the inbox read did not answer with the ux projection"), p.actions
    groups = inbox.get("groups") or {}
    totals = inbox.get("totals") or {}
    if isinstance(pulse, dict):
        ny = pulse.get("needs_you") or {}
        tags = [p.tag(f"Needs you · {num(ny.get('total'))}", "danger" if ny.get("total") else "neutral"),
                p.tag(f"Approvals · {num(ny.get('approvals_ready'))}", "warning" if ny.get("approvals_ready") else "neutral"),
                p.tag(f"Questions · {num(ny.get('questions_pending'))}", "warning" if ny.get("questions_pending") else "neutral"),
                p.tag(f"Messages · {num(ny.get('chair_messages_unacked'))}", "warning" if ny.get("chair_messages_unacked") else "neutral"),
                p.tag(f"Critical · {num(ny.get('critical_alerts'))}", "danger" if ny.get("critical_alerts") else "neutral")]
        doc = pulse.get("doctor") or {}
        if isinstance(doc.get("errors"), int):
            tags.append(p.tag(f"Doctor {doc['errors']}e/{doc.get('warnings', 0)}w",
                              "success" if doc["errors"] == 0 else "danger"))
        notify = pulse.get("notify") or {}
        if isinstance(notify.get("lag"), (int, float)):
            tags.append(p.tag(f"Notify lag · {num(notify['lag'])}", "warning" if notify["lag"] else "neutral"))
        kids.append(p.card(tags, title="Needs you", subtitle="The reconciled pulse — one number, every queue named"))
    else:
        kids.append(p.card([p.callout("warning", "Pulse unread", "The inbox below is live; the pulse strip did not answer.")],
                           title="Needs you"))

    approvals = groups.get("approvals") or []
    if approvals:
        rows = [{"title": short(a.get("title") or a.get("id") or "", 90),
                 "grade": short(a.get("grade") or "", 8), "risk": short(a.get("risk") or "", 14),
                 "dept": short(a.get("dept") or "", 24), "age_h": num(a.get("age_h")),
                 "id": short(a.get("id") or "", 44), "work": short(a.get("work_id") or "", 44)}
                for a in approvals[:12] if isinstance(a, dict)]
        kids.append(p.card([p.table([("Plan", "title"), ("Grade", "grade"), ("Risk", "risk"),
                                     ("Dept", "dept"), ("Age h", "age_h"), ("Approve id", "id"), ("Work", "work")], rows)],
                           title=f"Approvals · {totals.get('approvals', len(approvals))}"))
        cards = []
        for a in approvals[:12]:
            if not isinstance(a, dict):
                continue
            aid = str(a.get("id") or "")
            if not aid:
                continue
            lab = short(a.get("title") or aid, 40)
            cards.append(p.field_button(f"Approve {lab}", ["plan", "approve", aid],
                                        [{"name": "note", "label": "Note (optional)", "flag": "--note",
                                          "kind": "string", "at": 3, "positional": False}]))
            cards.append(p.field_button(f"Reject {lab}", ["plan", "reject", aid],
                                        [{"name": "note", "label": "What must change", "flag": "--note",
                                          "kind": "string", "required": True, "at": 3, "positional": False}],
                                        confirm=True))
        if cards:
            kids.append(p.card(cards, title="Decide an approval"))
    else:
        kids.append(p.card([p.callout("success", "No approvals waiting", "Nothing sits at the approve stage.")],
                           title="Approvals · 0"))

    questions = groups.get("questions") or []
    if questions:
        rows = [{"title": short(q.get("title") or q.get("id") or "", 90),
                 "dept": short(q.get("dept") or "", 24), "age_h": num(q.get("age_h")),
                 "snippet": short(q.get("snippet") or q.get("blocked_reason") or "", 140),
                 "id": short(q.get("id") or "", 44)}
                for q in questions[:12] if isinstance(q, dict)]
        kids.append(p.card([p.table([("Question", "title"), ("Dept", "dept"), ("Age h", "age_h"),
                                     ("Blocked on", "snippet"), ("Work id", "id")], rows)],
                           title=f"Questions · {totals.get('questions', len(questions))}"))
        cards = []
        for q in questions[:12]:
            if not isinstance(q, dict):
                continue
            qid = str(q.get("id") or "")
            if not qid:
                continue
            cards.append(p.field_button(f"Answer {short(q.get('title') or qid, 40)}",
                                        ["task", "answer", qid],
                                        [{"name": "text", "label": "Answer", "flag": "",
                                          "kind": "string", "required": True, "at": 3, "positional": True}]))
        if cards:
            kids.append(p.card(cards, title="Answer a question"))
    else:
        kids.append(p.card([p.callout("success", "No questions waiting", "No work is needs_input.")],
                           title="Questions · 0"))

    messages = groups.get("messages") or []
    if messages:
        rows = [{"from": short(m.get("sender") or "", 36), "kind": short(m.get("kind") or "", 14),
                 "snippet": short(m.get("snippet") or "", 140), "age_h": num(m.get("age_h")),
                 "id": short(m.get("id") or "", 44)}
                for m in messages[:20] if isinstance(m, dict)]
        kids.append(p.card([p.table([("From", "from"), ("Kind", "kind"), ("Body", "snippet"),
                                     ("Age h", "age_h"), ("Message id", "id")], rows)],
                           title=f"Chair messages · {totals.get('messages', len(messages))}"))
        cards = []
        for m in messages[:20]:
            if not isinstance(m, dict):
                continue
            mid = str(m.get("id") or "")
            if not mid:
                continue
            who = short(m.get("sender") or mid, 24)
            # The inbox projection already resolved each message kind to its
            # verb (`resolve_verb`); honor it instead of restating the kinds.
            if str(m.get("resolve_verb") or "") == "msg reply":
                cards.append(p.field_button(f"Reply to {who}", ["msg", "reply", mid],
                                            [{"name": "text", "label": "Reply text", "flag": "",
                                              "kind": "string", "required": True, "at": 3, "positional": True}]))
            else:
                cards.append(p.button(f"Ack {who}", ["msg", "ack", mid]))
        if cards:
            kids.append(p.card(cards, title="Reply / Ack a chair message"))
    else:
        kids.append(p.card([p.callout("success", "No unacked chair messages", "The Chair inbox is acknowledged up to date.")],
                           title="Chair messages · 0"))

    incidents = groups.get("incidents") or []
    if incidents:
        rows = [{"cause": short(g.get("cause") or "", 60), "count": num(g.get("count")),
                 "oldest_h": num(g.get("oldest_h")), "dept": short(g.get("dept") or "", 24),
                 "sample": short(g.get("sample") or "", 110)}
                for g in incidents[:15] if isinstance(g, dict)]
        kids.append(p.card([p.table([("Cause", "cause"), ("Open", "count"), ("Oldest h", "oldest_h"),
                                     ("Dept", "dept"), ("Sample", "sample")], rows)],
                           title=f"Incidents by cause · {totals.get('incidents', sum(int(g.get('count') or 0) for g in incidents if isinstance(g, dict)))} open"))
        cards = []
        for g in incidents[:8]:
            if not isinstance(g, dict):
                continue
            cause = str(g.get("cause") or "")
            ids = [str(x) for x in (g.get("ids") or []) if x]
            if not cause:
                continue
            cards.append(p.field_button(f"Show {short(cause, 36)}", ["task", "show", ids[0] if ids else cause],
                                        [{"name": "note", "label": "Note (ignored, keeps the form honest)", "flag": "--note",
                                          "kind": "string", "at": 4, "positional": False}]) if ids else
                           p.text(f"{cause}: {g.get('count')} open", 120))
            if ids:
                cards.append(p.button(f"Retry {short(cause, 36)}", ["task", "retry", ids[0]]))
                cards.append(p.button(f"Cancel {short(cause, 36)}", ["task", "cancel", ids[0],
                                                                      "--note", "cancelled from inbox"],
                                      confirm=True))
            cards.append(p.field_button(f"Triage preview {short(cause, 28)}", ["ux", "triage", cause],
                                        [{"name": "hours", "label": "Older than (hours)", "flag": "--older-than-hours",
                                          "kind": "number", "at": 3, "positional": False}]))
        if cards:
            kids.append(p.card(cards, title="Incident causes — show / retry / cancel / triage preview"))
    else:
        kids.append(p.card([p.callout("success", "No open incidents", "No incident work is open.")],
                           title="Incidents · 0"))

    stagnation = groups.get("stagnation") or []
    if stagnation:
        rows = [{"dept": short(s.get("id") or s.get("cause") or "", 36),
                 "streak": num(s.get("streak")), "escalated": num(bool(s.get("escalated")))}
                for s in stagnation[:12] if isinstance(s, dict)]
        kids.append(p.card([p.table([("Department", "dept"), ("Streak", "streak"), ("Escalated", "escalated")], rows)],
                           title=f"Stagnation · {totals.get('stagnation', len(stagnation))}"))
    else:
        kids.append(p.card([p.callout("success", "No stagnation streaks", "No department is on an escalated stagnation streak.")],
                           title="Stagnation · 0"))

    audits = groups.get("merge_audits") or []
    if audits:
        rows = [{"id": short(a.get("id") or "", 44), "kind": short(a.get("kind") or "", 20),
                 "title": short(a.get("title") or "", 90), "age_h": num(a.get("age_h"))}
                for a in audits[:12] if isinstance(a, dict)]
        kids.append(p.card([p.table([("Id", "id"), ("Kind", "kind"), ("Title", "title"), ("Age h", "age_h")], rows)],
                           title=f"Merge audits · {totals.get('merge_audits', len(audits))}"))
    else:
        kids.append(p.card([p.callout("success", "No pending merge audits", "No graduation merge is awaiting review.")],
                           title="Merge audits · 0"))
    return p.render(kids), p.actions


def _page_departments(qs: str = ""):
    """Per-department outcome cards from `ux dept-scorecard`: 7d open/done/
    failed, failure rate, tokens/cost with unpriced runs named honestly,
    schedule/backoff health, objectives — plus the dept lens drill-down."""
    p = Program()
    kids: list[str] = []
    args = parse_qs(qs)
    slug = _slug(args)
    argv = ["dept-scorecard"] + (["--dept", slug] if slug else [])
    data, err = _ux_json(argv)
    if err or not isinstance(data, dict):
        return emit_error_program(err or "the dept scorecard did not answer"), p.actions
    depts = data.get("departments") or []
    if not depts:
        kids.append(p.card([p.callout("info", "No departments", "The scorecard answered with no departments.")],
                           title="Departments"))
        return p.render(kids), p.actions
    rows = []
    for d in depts:
        if not isinstance(d, dict):
            continue
        w = d.get("works") or {}
        r = d.get("runs_7d") or {}
        sch = d.get("schedules") or {}
        obj = d.get("objectives") or {}
        fr = d.get("failure_rate_7d")
        cost = f"${float(r.get('cost') or 0):.2f}" if r.get("cost") else "unpriced"
        if r.get("unpriced"):
            cost += f" ({num(r.get('unpriced'))} runs unpriced)"
        rows.append({
            "department": short(d.get("name") or d.get("dept") or "", 44),
            "slug": short(d.get("dept") or "", 30),
            "status": short(d.get("status") or "", 16),
            "open_7d": num(w.get("open")), "done_7d": num(w.get("done")), "failed_7d": num(w.get("failed")),
            "fail_rate": (f"{fr:.0%}" if isinstance(fr, (int, float)) else "—"),
            "runs_7d": num(r.get("total")),
            "tokens": f"{num(r.get('tokens_in'))}/{num(r.get('tokens_out'))}",
            "cost": cost,
            "schedules": f"{num(sch.get('enabled'))}/{num(sch.get('total'))} on, {num(sch.get('backed_off'))} backed off",
            "objectives": f"{num(obj.get('done'))}/{num(obj.get('total'))}",
        })
    kids.append(p.card([p.table([
        ("Department", "department"), ("Slug", "slug"), ("Status", "status"),
        ("Open 7d", "open_7d"), ("Done 7d", "done_7d"), ("Failed 7d", "failed_7d"),
        ("Fail rate", "fail_rate"), ("Runs 7d", "runs_7d"), ("Tokens in/out", "tokens"),
        ("Cost", "cost"), ("Schedules", "schedules"), ("Objectives", "objectives")], rows)],
        title=f"Departments · {len(rows)} (last {data.get('window_days', 7)}d)",
        subtitle="Unpriced runs are named, never read as free. Drill into Work with the department lens above."))
    return p.render(kids), p.actions


def _page_evolution(qs: str = ""):
    """Autonomous ROI from `ux evolution`: auto-heals by check, probe gates,
    efficiency verdicts, schedule backoffs, stagnation streaks, graduations."""
    p = Program()
    kids: list[str] = []
    data, err = _ux_json(["evolution"])
    if err or not isinstance(data, dict):
        return emit_error_program(err or "the evolution read did not answer"), p.actions

    def _rows(mapping, key_name="check"):
        if not isinstance(mapping, dict):
            return []
        out = []
        for k, v in sorted(mapping.items(), key=lambda kv: -int(kv[1] or 0) if str(kv[1] or "").replace(".", "").isdigit() else 0):
            val = v if isinstance(v, dict) else {}
            out.append({key_name: short(str(k), 60),
                        "n": num(val.get("count", v)),
                        "detail": short(val.get("detail") or val.get("cause") or val.get("verdict") or "", 110)})
        return out

    def _card(mapping, title, key_name="check"):
        rows = _rows(mapping, key_name)
        if rows:
            kids.append(p.card([p.table([(title.split(" ·")[0], key_name), ("Count", "n"), ("Detail", "detail")], rows[:20])],
                               title=title))
        return bool(rows)

    if not _card(data.get("auto_heals"), "Auto-heals by check · 7d"):
        kids.append(p.card([p.callout("info", "No auto-heals in the window", "The doctor heal pass applied nothing in the last 7 days.")],
                           title="Auto-heals by check · 7d"))
    if not _card(data.get("probe_gates"), "Probe gates (breaker) · 7d", "gate"):
        kids.append(p.card([p.callout("info", "No probe-gate activity", "No breaker gate probed, gated or retried in the window.")],
                           title="Probe gates · 7d"))
    eff = data.get("efficiency") or {}
    if isinstance(eff, dict) and eff:
        erows = []
        for k, v in sorted(eff.items()):
            val = v if isinstance(v, dict) else {}
            erows.append({"item": short(str(k), 56),
                          "value": short(val.get("verdict") or val.get("count") or v, 60),
                          "detail": short(val.get("detail") or val.get("note") or "", 110)})
        kids.append(p.card([p.table([("Efficiency", "item"), ("Verdict", "value"), ("Detail", "detail")], erows[:20])],
                           title="Efficiency upgrades & verdicts · 7d"))
    stag = data.get("stagnation") or {}
    if isinstance(stag, dict) and stag:
        srows = [{"dept": short(str(k), 44),
                  "streak": num(v.get("streak") if isinstance(v, dict) else v),
                  "detail": short((v.get("detail") or "") if isinstance(v, dict) else "", 110)}
                 for k, v in sorted(stag.items())]
        kids.append(p.card([p.table([("Department", "dept"), ("Streak", "streak"), ("Detail", "detail")], srows[:20])],
                           title="Stagnation streaks · 7d"))
    grads = data.get("merge_audit_graduations") or {}
    if isinstance(grads, dict) and grads:
        grows = [{"kind": short(str(k), 56),
                  "n": num(v.get("count", v) if isinstance(v, dict) else v),
                  "detail": short((v.get("detail") or "") if isinstance(v, dict) else "", 110)}
                 for k, v in sorted(grads.items())]
        kids.append(p.card([p.table([("Graduation", "kind"), ("Count", "n"), ("Detail", "detail")], grows[:20])],
                           title="Graduations · 7d"))
    if kids:
        kids.insert(0, p.card([p.tag(f"Window · {num(data.get('window_days'))}d", "info")],
                              title="Evolution", subtitle="Autonomous ROI — heals, gates, efficiency, graduations"))
    else:
        kids.append(p.card([p.callout("info", "No evolution activity", "Nothing autonomous fired in the window.")],
                           title="Evolution · 7d"))
    return p.render(kids), p.actions


def _default_pages() -> dict:
    return {"inbox": _page_inbox, "overview": _page_overview, "approvals": _page_approvals, "work": _page_work,
            "org": _page_org, "runs": _page_runs, "departments": _page_departments,
            "evolution": _page_evolution, "knowledge": _page_knowledge, "ops": _page_ops,
            "messages": _page_messages, "console": _page_console,
            "settings": _page_settings, "trace": _page_trace,
            **{name: (lambda qs="", _n=name: _exec_page(_n, qs)[:2]) for name in _exec_panes.EXEC_PAGE_NAMES}}


def _exec_page(name: str, qs: str = ""):
    home = _home_path()
    cache_key = ("exec", name, str(home), qs)
    hit = _page_cache_get(cache_key)
    if hit is not None:
        return hit
    builder = _exec_panes.EXEC_BUILDERS[name]
    out = builder(home, qs)
    _page_cache_put(cache_key, out)
    return out


# ---------------------------------------------------------------------------
# Reads registry (kept for the dept panes + tests): each is a kernel command.
# ---------------------------------------------------------------------------

_KIND_HEADING = dict(zip(
    DIGEST_KINDS,
    ("Decisions waiting on you", "Waiting on a person", "Incidents", "Notices"),
))


def _default_reads() -> dict:
    """The dept-scoped reads, kept: each is the command that already produces its rows."""

    def board(qs: str = ""):
        slug = (parse_qs(qs).get("dept") or [""])[0].strip()
        if not _SLUG_RE.match(slug):
            return {"error": "board needs ?dept=<department slug>"}
        rows, err = _json(["task", "list", "--dept", slug, "--stages", "--limit", "400"])
        if err:
            return {"error": err}
        if not isinstance(rows, list):
            return {"error": "the board read answered " + type(rows).__name__ + ", not a list"}
        groups: dict = {}
        for r in rows:
            stage = str(r.get("stage") or "(work)") or "(work)"
            groups.setdefault(stage, []).append({
                "id": r.get("id") or "", "title": r.get("title") or r.get("id") or "",
                "status": r.get("status") or "", "priority": r.get("priority"),
                "risk": r.get("risk") or "", "assignee": r.get("assignee") or "",
                "created_at": r.get("created_at") or ""})
        return {"dept": slug,
                "groups": [{"stage": s, "count": len(v), "rows": v[:8]}
                           for s, v in sorted(groups.items(), key=lambda kv: -len(kv[1]))]}

    def sessions(qs: str = ""):
        slug = (parse_qs(qs).get("dept") or [""])[0].strip()
        if not _SLUG_RE.match(slug):
            return {"error": "sessions needs ?dept=<department slug>"}
        emps, _ = _json(["emp", "list"])
        mine = {str(e.get("id")) for e in (emps or []) if isinstance(e, dict) and str(e.get("dept") or "") == slug}
        payload, err = _json(["observe", "runs", "--limit", "80"])
        runs = payload.get("runs") if isinstance(payload, dict) else None
        if not isinstance(runs, list):
            return {"error": "the runs read answered without a runs list"}
        keep = [{k: r.get(k) for k in
                 ("id", "task_id", "kind", "employee_id", "driver", "status",
                  "started_at", "ended_at", "duration_s", "tokens_in",
                  "tokens_out", "exit_code", "failure_class")}
                for r in runs if isinstance(r, dict) and str(r.get("employee_id") or "") in mine]
        return {"dept": slug, "count": len(keep), "runs": keep[:30]}

    def schedules(qs: str = ""):
        slug = (parse_qs(qs).get("dept") or [""])[0].strip()
        if not _SLUG_RE.match(slug):
            return {"error": "schedules needs ?dept=<department slug>"}
        rows, err = _json(["schedule", "list"])
        if err:
            return {"error": err}
        if not isinstance(rows, list):
            return {"error": "the schedule read answered " + type(rows).__name__ + ", not a list"}
        emps, _ = _json(["emp", "list"])
        mine = {str(e.get("id")) for e in (emps or []) if isinstance(e, dict) and str(e.get("dept") or "") == slug}
        keep = [{k: r.get(k) for k in
                 ("id", "name", "cron", "enabled", "last_run_at", "missed",
                  "failure_streak", "stage", "employee_id", "next_run_at")}
                for r in rows if isinstance(r, dict) and str(r.get("employee_id") or "") in mine]
        return {"dept": slug, "count": len(keep), "schedules": keep[:60]}

    def approvals():
        code, out = _run(["plan", "queue", "--approver", ACTOR_CLASSES[0]])
        rows = json.loads(out) if out.strip().startswith("[") else []
        _RANK = {"critical": 0, "high": 0, "normal": 1, "low": 2}
        rows.sort(key=lambda r: (_RANK.get(str(r.get("risk") or "normal"), 1),
                                 int(r.get("priority") or 9),
                                 str(r.get("created_at") or "")))
        for r in rows:
            what = r.get("work_title") or r.get("title") or r.get("id") or "this plan"
            r.setdefault("actions", [
                {"label": "Approve", "cls": "ok",
                 "argv": ["plan", "approve", r.get("id", "")]},
                {"label": "Reject with a note", "cls": "no",
                 "argv": ["plan", "reject", "--note", "", r.get("id", "")]},
            ])
            r["_what"] = what
        return rows

    def needs():
        code, out = _run(["digest"])
        try:
            rows = json.loads(out) if out.strip() else []
        except ValueError:
            return [{"id": "", "kind": "error",
                     "text": "the digest answered something that is not JSON: " + out.strip()[:200]}]
        if not isinstance(rows, list):
            return [{"id": "", "kind": "error",
                     "text": "the digest answered " + type(rows).__name__ + ", not a list"}]
        by_kind: dict = {}
        for r in rows:
            kind = str(r.get("kind") or "") or "unlabelled"
            argv = [a for a in str(r.get("action") or "").split() if a]
            text = str(r.get("text") or "").strip()
            if not text:
                text = f"{kind or 'item'} from the digest, with no detail text"
            by_kind.setdefault(kind, []).append({
                "id": r.get("id") or "", "kind": kind, "text": text,
                "actions": ([{"label": _action_label(argv), "cls": "ok", "argv": argv}]
                            if argv else []),
            })
        return [{"id": "", "kind": k, "text": _KIND_HEADING.get(k, k), "count": len(v),
                 "items": v} for k, v in sorted(by_kind.items(), key=lambda kv: -len(kv[1]))]

    def health():
        _code, out = _run(["doctor"])
        try:
            payload = json.loads(out) if out.strip() else {}
        except ValueError:
            return [{"severity": "error", "check": "health.unreadable",
                     "message": "the doctor answered something that is not JSON: "
                                + out.strip()[:200]}]
        rows = payload.get("findings") if isinstance(payload, dict) else None
        if not rows:
            return [{"severity": "error", "check": "health.unreadable",
                     "message": "the doctor reported no findings: " + str(out).strip()[:200]}]
        out_rows = [dict(r) for r in rows]
        for r in out_rows:
            remedy = _HEALTH_REMEDY.get(str(r.get("check") or ""))
            if remedy:
                label, cls, argv = remedy
                r["actions"] = [{"label": label, "cls": cls, "argv": argv}]
        return out_rows

    def _observe_json(*argv_):
        code, out = _run(list(argv_))
        try:
            return json.loads(out) if out.strip() else {"error": "empty answer", "exit": code}
        except ValueError:
            return {"error": "unreadable answer", "exit": code, "body": out.strip()[:300]}

    def runtime():
        payload = _observe_json("supervisor", "status")
        if isinstance(payload, dict):
            return {"runtime": payload.get("runtime"), "pool": payload.get("pool"),
                    "writer": payload.get("writer"), "tick": payload.get("tick"),
                    "db_bytes": payload.get("db_bytes")}
        return payload

    def tick():
        return _observe_json("observe", "tick")

    def notify():
        return _observe_json("observe", "notify")

    def pool():
        return _observe_json("observe", "pool")

    def evolution():
        return _observe_json("observe", "evolution")

    def runs():
        return _observe_json("observe", "runs", "--limit", "30")

    def trace(qs: str = ""):
        tid = (parse_qs(qs).get("id") or [""])[0].strip()
        if not tid or tid.startswith("-") or not _ID_RE.match(tid):
            return {"error": "trace needs ?id=<work|run|task|dispatch id or event seq>"}
        return _observe_json("trace", tid)

    return {"board": board, "sessions": sessions, "schedules": schedules,
            "approvals": approvals, "needs": needs, "health": health,
            "runtime": runtime, "tick": tick, "notify": notify, "pool": pool,
            "evolution": evolution, "runs": runs, "trace": trace}


_HEALTH_REMEDY = {
    "heartbeat.stale": ("Run a tick", "ok", ["tick"]),
    "smoke.critical": ("Re-run smoke", "ok", ["smoke"]),
    "smoke.verdicts": ("Re-run smoke", "ok", ["smoke"]),
    "unit.down": ("Re-run smoke", "ok", ["smoke"]),
    "surface.down": ("Re-run smoke", "ok", ["smoke"]),
    "bylaws.stale": ("Sync the manifests", "ok", ["bylaws", "sync"]),
    "bylaws.registry": ("Sync the manifests", "ok", ["bylaws", "sync"]),
    "isolation.off": ("Show the plan", "ok", ["isolation", "plan"]),
    "isolation.reach": ("Show the plan", "ok", ["isolation", "plan"]),
    "isolation.broker": ("Show the plan", "ok", ["isolation", "plan"]),
    "isolation.runner": ("Show the plan", "ok", ["isolation", "plan"]),
    "audit.chain": ("Verify the chain", "ok", ["audit", "walk"]),
    "artifacts.dangling": ("Collect garbage", "no", ["gc", "--apply"]),
}


def _default_actions() -> dict:
    """Every verb a button can press, keyed by the command pair a POST names."""

    def act(argv):
        code, out = _write(list(argv))
        try:
            return json.loads(out) if out.strip() else {"ok": not code}
        except ValueError:
            return {"ok": not code, "note": out[-400:]}

    return {"plan approve": act, "plan reject": act, "plan grade": act,
            "task add": act, "task answer": act, "task cancel": act,
            "task retry": act, "task replan": act, "task supersede": act,
            "objective add": act,
            "hr pause": act, "hr activate": act, "hr set-driver": act, "hr set-concurrency": act,
            "dept create": act, "schedule add": act, "schedule enable": act, "schedule disable": act,
            "msg send": act, "msg reply": act, "msg ack": act,
            "tick": act, "smoke": act, "doctor": act, "bylaws sync": act,
            "isolation plan": act, "audit walk": act, "gc --apply": act,
            "backup": act, "incident waive": act, "config set": act}


# ---------------------------------------------------------------------------
# The page shell (static HTML host for the OpenUI renderer).
# ---------------------------------------------------------------------------

PAGE = """<!doctype html>
<html lang="en" data-openui-theme="dark"><head><meta charset="utf-8">
<title>Holon Command Center</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="stylesheet" href="/assets/openui-styles.css">
<style>
/* Holon Command Center design system.
   Layer 1: shell tokens (this app). Layer 2: OpenUI component tokens —
   the bundle scopes its dark theme on [data-openui-theme="dark"], so we
   override the --openui-* variables there to match the shell exactly. */
:root{--bg:#0c0e12;--bg2:#10131a;--panel:#141822;--panel2:#1a1f2b;--panel3:#202635;--line:#262d3d;--line2:#323b4f;
--fg:#e8ebf2;--dim:#a9b2c4;--faint:#8b93a3;--ok:#46b97c;--warn:#e0a83e;--bad:#d4655f;--accent:#7aa2ff;--accent2:#4cc2ff;
--radius:12px;--radius-s:8px;--shadow:0 10px 30px rgba(0,0,0,.35)}
[data-openui-theme="dark"]{
--openui-background:#0c0e12;--openui-foreground:#141822;--openui-card:#141822;--openui-popover:#1a1f2b;
--openui-border:#262d3d;--openui-input:#101319;--openui-ring:#7aa2ff;
--openui-text-neutral-primary:#e8ebf2;--openui-text-neutral-secondary:#a9b2c4;--openui-text-neutral-tertiary:#8b93a3;
--openui-text-accent-primary:#a9c6ff;
--openui-interactive-accent-default:#33549e;--openui-interactive-accent-hover:#3d63b8;
--openui-success:#46b97c;--openui-warning:#e0a83e;--openui-danger:#d4655f;--openui-info:#4cc2ff;
--openui-font-sans:"Inter",ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif}
*{box-sizing:border-box}
html{scrollbar-color:#3b4356 var(--bg)}
body{margin:0;background:radial-gradient(1200px 600px at 70% -10%,#141b2a 0%,var(--bg) 55%);color:var(--fg);
font:14px/1.55 "Inter",ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif;-webkit-font-smoothing:antialiased}
header{display:flex;align-items:center;gap:14px;padding:12px 20px;border-bottom:1px solid var(--line);
position:sticky;top:0;background:rgba(12,14,18,.88);backdrop-filter:blur(10px);z-index:6;flex-wrap:wrap}
header h1{font-size:16px;margin:0;font-weight:700;letter-spacing:.01em}
header .strip{color:var(--dim);font-size:12.5px;display:inline-flex;align-items:center;gap:6px}
header .strip::before{content:"";width:8px;height:8px;border-radius:50%;background:var(--ok);box-shadow:0 0 8px var(--ok)}
.deptbar span{color:var(--dim)}
nav.tabs{display:flex;gap:6px;flex-wrap:nowrap;overflow-x:auto;margin-left:auto;align-items:center;scrollbar-width:none}
nav.tabs::-webkit-scrollbar{display:none}
nav.tabs button{background:transparent;color:var(--dim);border:1px solid transparent;border-radius:8px;padding:8px 12px;min-height:36px;cursor:pointer;font:inherit;font-size:13px;transition:background .15s,color .15s,border-color .15s}
nav.tabs button:hover{color:#fff;background:var(--panel2)}
nav.tabs button[aria-selected=true]{color:#fff;background:var(--panel2);border-color:var(--line2);box-shadow:inset 0 -2px 0 var(--accent),0 4px 14px rgba(0,0,0,.3)}
nav.tabs button:focus-visible,.deptbar select:focus-visible,.refreshbtn:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
main{padding:20px;max-width:1560px;margin:0 auto;position:relative}
/* Wide-safe grid: the root Card's direct children become columns. Cards keep
   natural height (no stretch), so a two-column tier never leaves a void run. */
main > div{display:block}
/* Grid anatomy (verified DOM 2026-12-11): #main > div.grid > div > Card(flex
   column) > [card, card, ...]. The root Card's children ARE the page cards,
   so the grid targets them: headline spans full width, separator spans too,
   the rest flow two-up. */
main > div > div > .openui-card{display:grid!important;grid-template-columns:repeat(2,minmax(0,1fr))!important;gap:18px;align-items:start}
main > div > div > .openui-card > *:first-child{grid-column:1/-1}
main > div > div > .openui-card > *:has(> .openui-separator){grid-column:1/-1}
/* Odd trailing card spans full width instead of leaving a half-row void. */
main > div > div > .openui-card > *:last-child:nth-child(odd){grid-column:1/-1}
main .openui-card{border:1px solid var(--line);border-radius:var(--radius);background:linear-gradient(180deg,var(--panel2),var(--panel));box-shadow:var(--shadow)}
main .openui-card .openui-card{border-color:var(--line);background:rgba(255,255,255,.015);box-shadow:none}
main table th{color:var(--dim);font-weight:650;letter-spacing:.02em;text-transform:none}
main table td{color:var(--fg)}
/* Bundle tables size columns tight and truncate long cells. Keep short
   identity columns (seq/entity) on one line; let the LAST column (the note /
   detail) wrap instead of ellipsizing, and never break a token mid-word. */
main table td,main table th{white-space:nowrap}
main table td:last-child{white-space:normal!important;overflow-wrap:break-word!important;word-break:normal!important}
#toast{position:fixed;left:50%;bottom:24px;transform:translateX(-50%);background:#1f2430;border:1px solid var(--line2);border-radius:10px;padding:10px 16px;opacity:0;transition:opacity .2s;z-index:9;max-width:min(90vw,640px);box-shadow:var(--shadow)}
.deptbar{display:flex;gap:8px;align-items:center;padding:8px 20px;border-bottom:1px solid var(--line);color:var(--dim);font-size:12.5px;flex-wrap:wrap;background:rgba(16,19,26,.6)}
.deptbar select{background:var(--panel2);color:var(--fg);border:1px solid var(--line2);border-radius:8px;padding:6px 8px;min-height:32px}
.refreshbtn{background:var(--panel2);color:var(--fg);border:1px solid var(--line2);border-radius:8px;padding:6px 12px;min-height:32px;cursor:pointer;font:inherit;transition:border-color .15s,background .15s}
.refreshbtn:hover{border-color:var(--accent);background:var(--panel3)}
#loadingbar{position:fixed;left:0;right:0;top:0;height:3px;background:transparent;z-index:20;pointer-events:none}
#loadingbar.on{background:linear-gradient(90deg,var(--accent),var(--accent2),transparent);animation:ccslide 1s ease-in-out infinite alternate}
@keyframes ccslide{from{opacity:.35}to{opacity:1}}
.openui-input,.openui-textarea{background:#101319!important;color:var(--fg)!important;border-color:var(--line2)!important;border-radius:8px!important}
.openui-button-base{transition:filter .15s,transform .05s}
.openui-button-base:hover{filter:brightness(1.15)}
.openui-button-base:active{transform:translateY(1px)}
/* Tag pills render as full-width block rows in the vendored bundle;
   constrain them to an inline pill so a status strip reads as pills. */
main [class*="tag" i]{display:inline-flex!important;width:auto!important;max-width:100%;margin:2px 6px 2px 0;vertical-align:middle}
/* The vendored chart colors are fixed Material blues; align the single-series
   bars the console emits with the shell accent. */
main .openui-horizontal-bar-chart-bar{fill:var(--accent2)!important}
main .openui-horizontal-bar-chart-bar-rect{fill:var(--accent2)!important}
@media (max-width:1100px){
  main{max-width:1180px}
}
@media (max-width:760px){
  main > div > div > .openui-card{grid-template-columns:1fr!important}
  header{align-items:flex-start}
  nav.tabs{margin-left:0;width:100%;overflow-x:auto;flex-wrap:nowrap;padding-bottom:2px}
  nav.tabs button{white-space:nowrap}
  main{padding:12px}
  .deptbar{padding:8px 12px}
}
</style></head><body>
<div id="loadingbar"></div>
<header><h1>Holon Command Center</h1><span class="strip" id="strip">loading estate status…</span>
<nav class="tabs" id="tabs"></nav></header>
<div class="deptbar"><label for="deptsel">Department lens</label><select id="deptsel"><option value="">whole estate</option></select><button class="refreshbtn" id="refreshbtn" type="button">Refresh</button><span id="asof"></span></div>
<main id="main"><p>Loading…</p></main>
<div id="toast"></div>
<script src="/assets/openui-bundle.min.js"></script>
<script>
const $=(s)=>document.querySelector(s);
let TOKEN=null, ACTTOK=null, EPOCH=0, RENDER_ROOT=null, LAST_QS='';
const PAGES=[['inbox','Inbox'],['board','Board'],['objectives','Objectives'],['permits','Permits'],['leverage','Leverage'],['topology','Topology'],['overview','Overview'],['approvals','Approvals'],['work','Work'],['org','Organization'],['runs','Runs'],['departments','Departments'],['evolution','Evolution'],['knowledge','Knowledge'],['ops','Operations'],['messages','Messages'],['console','Console'],['settings','Settings'],['trace','Trace']];
const params=new URLSearchParams(location.search);
let DEPT=params.get('dept')||'';
const _dId=params.get('id')||'';
const _idRx=/^[A-Za-z0-9][A-Za-z0-9_-]*$/;
let PAGE=(function(){
  if(params.has('cmd'))return 'console';
  if(params.has('emp'))return 'org';
  if(params.has('run'))return 'runs';
  if(_dId&&_idRx.test(_dId)){
    if(_dId.startsWith('plan_'))return 'approvals';
    if(_dId.startsWith('msg_')||_dId.startsWith('thr'))return 'messages';
    if(_dId.startsWith('run'))return 'runs';
    if(_dId.startsWith('emp'))return 'org';
    return 'work';
  }
  if(params.has('dept'))return 'work';
  return 'inbox';
})();
function toast(m){const e=$('#toast');e.textContent=m;e.style.opacity=1;setTimeout(()=>e.style.opacity=0,2600);}
function setLoading(on){const b=$('#loadingbar');if(b)b.classList.toggle('on',!!on);}
async function session(){const r=await fetch('/api/session');const j=await r.json();TOKEN=j.token;}
function tabs(){const t=$('#tabs');t.innerHTML='';for(const[k,label]of PAGES){const b=document.createElement('button');b.textContent=label;b.setAttribute('aria-selected',String(k===PAGE));b.onclick=()=>{PAGE=k;const u=new URL(location);u.searchParams.set('page',k);history.replaceState(null,'',u);render();};t.append(b);}}
async function render(opts){
  const myEpoch=++EPOCH;
  setLoading(true);
  try{
  if(!TOKEN)await session();
  if(myEpoch!==EPOCH)return;
  tabs();
  const sel=$('#deptsel');
  if(sel.value!==DEPT)sel.value=DEPT;
  const qs=new URLSearchParams();
  if(DEPT)qs.set('dept',DEPT);
  /* Deep-link params belong to ONE page only. Sending ?id= to every page made
     Work/Approvals open random drawers, and ?cmd= leaked into non-Console
     pages. Gate each key to its owner page; ?dept= stays global. */
  if(PAGE==='console'&&params.has('cmd'))qs.set('cmd',params.get('cmd'));
  else if(PAGE==='org'&&params.has('emp'))qs.set('emp',params.get('emp'));
  else if(PAGE==='runs'&&params.has('run'))qs.set('run',params.get('run'));
  else if(['approvals','work','messages','trace'].includes(PAGE)&&params.has('id'))qs.set('id',params.get('id'));
  else if(PAGE==='knowledge'&&params.has('q'))qs.set('q',params.get('q'));
  LAST_QS=qs.toString();
  const url='/api/page/'+PAGE+(LAST_QS?('?'+LAST_QS):'');
  let j;
  try{const r=await fetch(url,{headers:{'X-Holon-Session':TOKEN}});
    if(myEpoch!==EPOCH)return;
    if(r.status===403){await session();if(myEpoch===EPOCH)return render(opts);return;}
    j=await r.json();}catch(e){if(myEpoch===EPOCH)$('#main').innerHTML='<p>Could not reach the console server.</p>';return;}
  if(myEpoch!==EPOCH)return;
  if(j.error){$('#main').innerHTML='<p>'+String(j.error).replace(/</g,'&lt;')+'</p>';return;}
  $('#asof').textContent=j.as_of?('as of '+j.as_of+(j.stale?' · STALE':'') ):'';
  const strip=$('#strip');
  if(j.strip)strip.textContent=j.strip;
  const actions=j.actions||{};
  const pageForAct=PAGE, qsForAct=LAST_QS;
  const ensureUI=()=>window.__OpenUI;
  let ui=ensureUI();
  for(let i=0;i<20&&!ui;i++){await new Promise(r=>setTimeout(r,150));ui=ensureUI();}
  if(myEpoch!==EPOCH)return;
  if(!ui){$('#main').innerHTML='<p>Renderer failed to load.</p>';return;}
  const {React,createRoot,Renderer,openuiChatLibrary}=ui;
  const rootEl=$('#main'); rootEl.innerHTML='';
  if(RENDER_ROOT){try{RENDER_ROOT.unmount();}catch(e){} RENDER_ROOT=null;}
  RENDER_ROOT=createRoot(rootEl);
  RENDER_ROOT.render(React.createElement(Renderer,{
    response:j.program, library:openuiChatLibrary, isStreaming:false,
    onAction:async(ev)=>{
      const label=ev.humanFriendlyMessage||'';
      const formName=ev.formName||'';
      const formState=ev.formState||{};
      let tok=formName||null, spec=tok?actions[tok]:null;
      if(!spec&&label){
        const matches=Object.entries(actions).filter(([k,s])=>s.label===label&&!s.fields);
        if(matches.length===1){tok=matches[0][0];spec=matches[0][1];}
      }
      if(!spec){toast('That action is no longer available — the page refreshed.');render();return;}
      if(spec.confirm && !confirm('Confirm: '+spec.label+'?'))return;
      const fields=(formName&&formState[formName])?formState[formName]:{};
      try{const r=await fetch('/api/act',{method:'POST',headers:{'Content-Type':'application/json','X-Holon-Session':TOKEN},
        body:JSON.stringify({token:tok,formName:formName,label:label,page:pageForAct,qs:qsForAct,formState:formState,fields:fields,confirm:spec.confirm||false})});
        const out=await r.json().catch(()=>({}));
        if(r.status===409){
          if(confirm((out.error||'Confirm required')+': run anyway?')){
            const r2=await fetch('/api/act',{method:'POST',headers:{'Content-Type':'application/json','X-Holon-Session':TOKEN},
              body:JSON.stringify({token:tok,formName:formName,label:label,page:pageForAct,qs:qsForAct,formState:formState,fields:fields,confirm:true})});
            const out2=await r2.json().catch(()=>({}));
            toast(r2.ok?'Carried out.':('Refused: '+(out2.error||r2.status)));
          }
        }else{
          toast(r.ok?'Carried out.':('Refused: '+(out.error||r.status)));
        }
        render();
      }catch(e){toast('Could not reach the console server.');}
    }
  }));
  }finally{
    if(myEpoch===EPOCH)setLoading(false);
  }
}
/* Clickable ids: a bare id cell navigates to its drawer (the server also
   names the deep-link in the column header). Delegated at #main. */
const _ID_RX=/^(tsk_|plan_|emp_|run_|msg_|dsp_|sch_|wrk_)[A-Za-z0-9_-]+$/;
$('#main').addEventListener('click',e=>{
  const t=e.target; if(!t||!t.textContent)return;
  const txt=t.textContent.trim(); if(!_ID_RX.test(txt))return;
  let p=null;
  if(txt.startsWith('plan_'))p='approvals?id='+encodeURIComponent(txt);
  else if(txt.startsWith('msg_'))p='messages?id='+encodeURIComponent(txt);
  else if(txt.startsWith('run'))p='runs?run='+encodeURIComponent(txt);
  else if(txt.startsWith('emp'))p='org?emp='+encodeURIComponent(txt);
  else p='work?id='+encodeURIComponent(txt);
  history.replaceState(null,'',location.pathname+'?'+p);
  PAGE=p.split('?')[0]; params.set('id',txt); render();
});
$('#refreshbtn')?.addEventListener('click',()=>render({force:true}));
$('#deptsel').addEventListener('change',e=>{DEPT=e.target.value;const u=new URL(location);DEPT?u.searchParams.set('dept',DEPT):u.searchParams.delete('dept');history.replaceState(null,'',u);render();});
(async()=>{await session();
  /* dept options from the org read */
  try{const r=await fetch('/api/org',{headers:{'X-Holon-Session':TOKEN}});const j=await r.json();
    const rows=Array.isArray(j)?j:(j.departments||[]);
    const sel=$('#deptsel');
    for(const d of rows){if(!d.slug)continue;const o=document.createElement('option');o.value=d.slug;o.textContent=d.name||d.slug;sel.append(o);}
    sel.value=DEPT;
  }catch(e){}
  render();
})();
</script></body></html>"""


class Handler(BaseHTTPRequestHandler):
    """One console. `log_message` is silenced: an access log full of 127.0.0.1 lines is noise."""

    server_version = "HolonCommandCenter/1.0"

    # -- lockscreen gate (UX Wave 3) ----------------------------------------
    def _peer_ip(self) -> str:
        try:
            return str(self.client_address[0]) if self.client_address else ""
        except Exception:
            return ""

    def _client_ip(self) -> str:
        from tools import web_console as _wc
        return _wc.client_ip(self.headers, self._peer_ip())

    def _auth(self):
        srv = self.server
        auth = getattr(srv, "webauth_obj", None)
        if auth is None:
            from tools import web_console as _wc
            auth = _wc.WebAuth(ttl_s=int(_web_num("jwt_ttl_s", 28800) or 28800))
            srv.webauth_obj = auth
            if not hasattr(srv, "ratelimit_obj"):
                srv.ratelimit_obj = _wc.RateLimiter(
                    login_max=int(_web_num("login_rate_limit", 5) or 5),
                    login_window_s=float(_web_num("login_rate_window_s", 300) or 300),
                    api_per_min=int(_web_num("api_rate_limit_per_min", 180) or 180))
        return auth

    def _ratelimit(self):
        self._auth()
        return self.server.ratelimit_obj

    def _lockscreen_required(self) -> bool:
        """Is the JWT lockscreen in force for THIS request? Mode `tunnel`
        (default): only non-loopback Hosts. Mode `always`: every Host,
        loopback included (the live instance). Loopback DEV/unit tests run
        in `tunnel` mode and are unaffected.

        A server with Cloudflare Access configured keeps the Wave-2
        contract (`holds`/`host_ok` carry the gate): the lockscreen only
        engages when it would not — or when explicitly forced to `always`.
        With neither configured, `tunnel` mode still applies (fail closed
        for non-loopback: the 503 path names the missing credential)."""
        mode = str(os.environ.get("HOLON_WEB_LOCKSCREEN_MODE")
                   or (_web_cfg() or {}).get("lockscreen_mode") or "tunnel").strip().lower()
        if mode == "always":
            return True
        if mode == "off":
            return False
        # Access-configured servers delegate to the Access gate (Wave 2
        # contract); an unconfigured non-loopback Host still fails closed —
        # 503 with the credential to provision, never an open shell.
        srv = self.server
        proof = getattr(srv, "proof", None)
        if proof is not None and proof.access_configured():
            return False
        host = ""
        try:
            host = str(self.headers.get("Host") or "")
        except Exception:
            host = ""
        from tools import web_console as _wc
        return not _wc.is_loopback_host(host)

    def _jwt_authed(self, cookie: str | None = None) -> bool:
        cookie = cookie if cookie is not None else self._cookie_jwt()
        if not cookie:
            return False
        auth = self._auth()
        return bool(auth.configured() and auth.verify(cookie))

    def _host_allowed_without_lockscreen(self) -> bool:
        """Wave-2 semantics for the mode=off case: loopback passes, non-loopback
        passes only on a verified Access identity — never open."""
        from tools import web_console as _wc
        host = ""
        try:
            host = str(self.headers.get("Host") or "")
        except Exception:
            host = ""
        if _wc.is_loopback_host(host):
            return True
        srv = self.server
        proof = getattr(srv, "proof", None)
        return bool(proof and proof.host_ok(self.headers))

    def _cookie_jwt(self) -> str:
        try:
            raw = str(self.headers.get("Cookie") or "")
        except Exception:
            return ""
        for part in raw.split(";"):
            part = part.strip()
            if part.startswith("holon_session="):
                return part.split("=", 1)[1].strip()
        return ""

    def _authenticated(self) -> bool:
        """Verified app JWT (cookie) OR verified Cloudflare Access identity
        (additive layer, when configured). Lockscreen mode off = open."""
        if not self._lockscreen_required():
            return True
        auth = self._auth()
        if auth.configured() and auth.verify(self._cookie_jwt()):
            return True
        srv = self.server
        return bool(getattr(srv, "proof", None) and srv.proof.access_ok(self.headers))

    def _headers(self) -> None:
        from tools import web_console as _wc
        for k, v in _wc.SECURITY_HEADERS:
            self.send_header(k, v)

    def _sec_headers(self):
        self._headers()

    def _json(self, code: int, payload, extra_headers=None) -> None:
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self._headers()
        for k, v in (extra_headers or []):
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _deny401(self):
        return self._json(401, {"error": "locked; authenticate first"})

    def _auth_login(self) -> None:
        ip = self._client_ip()
        rl = self._ratelimit()
        retry = rl.login_retry_after(ip)
        if retry > 0:
            return self._json(429, {"error": "too many failed attempts"},
                              [("Retry-After", str(int(retry) + 1))])
        auth = self._auth()
        if not auth.configured():
            return self._json(503, {"error": "authentication not configured; run `holon web set-password`"})
        payload = self._body()
        password = str(payload.get("password") or "")
        if not auth.check_password(password):
            rl.login_failed(ip)
            retry = rl.login_retry_after(ip)
            extra = [("Retry-After", str(int(retry) + 1))] if retry > 0 else []
            code = 429 if retry > 0 else 401
            return self._json(code, {"error": "invalid password"}, extra)
        rl.login_ok(ip)
        token = auth.issue(vocab.CHAIR)
        from tools import web_console as _wc
        host = str(self.headers.get("Host") or "")
        secure = ("; Secure" if (str(self.headers.get("X-Forwarded-Proto") or "") == "https"
                                 or not _wc.is_loopback_host(host)) else "")
        cookie = (f"holon_session={token}; Path=/; HttpOnly; SameSite=Strict{secure}")
        return self._json(200, {"authenticated": True},
                          [("Set-Cookie", cookie)])

    def _auth_logout(self) -> None:
        from tools import web_console as _wc
        auth = self._auth()
        if auth.configured():
            auth.revoke(self._cookie_jwt())
        host = str(self.headers.get("Host") or "")
        secure = ("; Secure" if (str(self.headers.get("X-Forwarded-Proto") or "") == "https"
                                 or not _wc.is_loopback_host(host)) else "")
        cookie = ("holon_session=; Path=/; HttpOnly; SameSite=Strict; "
                  f"Max-Age=0{secure}")
        return self._json(200, {"authenticated": False},
                          [("Set-Cookie", cookie)])

    def _body(self) -> dict:
        try:
            size = int(self.headers.get("Content-Length") or 0)
            return json.loads(self.rfile.read(size) or b"{}")
        except (ValueError, TypeError):
            return {}

    def _static(self, name: str) -> bool:
        path = (_ASSETS_DIR / name)
        if path.parent != _ASSETS_DIR or not path.is_file():
            return False
        data = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", _ASSET_TYPES.get(path.suffix, "application/octet-stream"))
        self.send_header("Content-Length", str(len(data)))
        self._headers()
        if self._lockscreen_required() and not (self._auth().configured() and self._auth().verify(self._cookie_jwt())):
            pass  # unreachable: do_GET gates assets before _static runs
        self.end_headers()
        self.wfile.write(data)
        return True

    def do_GET(self) -> None:  # noqa: N802
        srv = self.server
        path = self.path.split("?", 1)[0]
        # API rate cap (proxy-aware IP; skipped for the lockscreen's own
        # status probe so a locked-out client can still read its state).
        if path.startswith("/api/") and path != "/api/auth/status":
            if not self._ratelimit().api_ok(self._client_ip()):
                return self._json(429, {"error": "rate limited"}, [("Retry-After", "60")])
        if path in ("/", "/index.html"):
            if self._lockscreen_required() and not self._authenticated():
                auth = self._auth()
                if not auth.configured():
                    return self._json(503, {"error": "authentication not configured; run `holon web set-password`"})
                body = LOCKSCREEN_HTML.encode()
                self.send_response(401)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self._headers()
                self.end_headers()
                self.wfile.write(body)
                return
            body = PAGE.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self._headers()
            self.end_headers()
            self.wfile.write(body)
            return
        if path.startswith("/assets/"):
            if self._lockscreen_required() and not self._authenticated():
                return self._deny401()
            if self._static(path[len("/assets/"):]):
                return
            return self._json(404, {"error": "no such asset"})
        if path == "/api/auth/status":
            if not self._lockscreen_required():
                return self._json(200, {"authenticated": True, "lockscreen": False})
            auth = self._auth()
            if not auth.configured():
                return self._json(503, {"error": "authentication not configured"})
            return self._json(200, {"authenticated": bool(self._authenticated()),
                                    "lockscreen": True})
        # Global gate: every remaining GET route (session, pages, panes) needs
        # a verified identity when the lockscreen is in force. When the mode
        # disables it, a non-loopback Host still must clear the Access gate —
        # otherwise a misconfigured instance would fail OPEN. Loopback keeps
        # the developer/test contract only when the mode allows it.
        if not self._lockscreen_required():
            if not self._host_allowed_without_lockscreen():
                return self._json(403, {"error": "loopback or verified Cloudflare Access only"})
        elif not self._authenticated():
            auth = self._auth()
            if not auth.configured():
                # Nothing to authenticate against yet: closed.
                # (Wave-2 contract: unconfigured tunnel answers 403.)
                return self._json(403, {"error": "authentication not configured; run `holon web set-password`"})
            return self._deny401()
        if path == "/api/session":
            # Mint rule: loopback Host, verified Access identity, OR a verified
            # lockscreen JWT cookie (the tunneled browser: JWT-authenticated,
            # its next POST carries this token as the CSRF proof).
            if not (srv.proof.host_ok(self.headers) or self._authenticated()):
                return self._json(403, {"error": "loopback or verified identity only"})
            if not srv.proof.host_ok(self.headers):
                # JWT-cookie mint on a non-loopback Host: rotate the session
                # token so a loopback-minted one cannot be replayed here.
                srv.proof.token = srv.proof._wc.mint()
                srv.jwt_session_token = srv.proof.token
            elif self._jwt_authed():
                srv.jwt_session_token = srv.proof.token
            return self._json(200, {"token": srv.proof.token})
        if path.startswith("/api/page/"):
            name = path[len("/api/page/"):]
            _jwt_ok = self._jwt_authed() and str(self.headers.get("X-Holon-Session") or "") \
                == getattr(srv, "jwt_session_token", None)
            if not (_jwt_ok or srv.proof.holds(self.headers)):
                return self._json(403, {"error": "no session proof"})
            fn = PAGES.get(name)
            if fn is None:
                return self._json(404, {"error": f"no such page: {name}"})
            qs = self.path.split("?", 1)[1] if "?" in self.path else ""
            # Namespaced tokens: this render's specs persist under a render id
            # so a POST resolves without rebuilding the page (the drawer bug).
            # The browser payload drops argv entirely; the store holds it.
            _ACTION_SEQ[0] += 1
            Program.set_namespace(f"r{_ACTION_SEQ[0]}")
            exec_data = None
            try:
                if name in _exec_panes.EXEC_PAGE_NAMES:
                    program, actions, exec_data = _exec_page(name, qs)
                else:
                    program, actions = fn(qs)
            except Exception as exc:  # a builder fault renders its error, never a stack page
                program, actions = emit_error_program(f"{type(exc).__name__}: {exc}"), {}
            finally:
                Program.set_namespace("")
            _action_store_put(srv.proof.token, actions)
            payload = {"program": program,
                       "actions": {k: {"label": v.get("label"),
                                       "confirm": bool(v.get("confirm")),
                                       "fields": v.get("fields") or []}
                                   for k, v in actions.items()},
                       "page": name, "as_of": time.strftime("%H:%M:%S")}
            if exec_data is not None:
                payload["data"] = exec_data
            if name in ("overview", "inbox"):
                payload["strip"] = _strip_line()
            return self._json(200, payload)
        if path.startswith("/api/"):
            pane = path[len("/api/"):]
            if pane == "org":
                if not srv.proof.holds(self.headers):
                    return self._json(403, {"error": "no session proof"})
                depts, err = _json(["dept", "list"])
                return self._json(200, depts if isinstance(depts, list) else [])
            if not srv.proof.holds(self.headers):
                return self._json(403, {"error": "no session proof"})
            if pane not in READS:
                return self._json(404, {"error": f"no such pane: {pane}"})
            qs = self.path.split("?", 1)[1] if "?" in self.path else ""
            try:
                return self._json(200, _call_read(READS[pane], qs))
            except Exception as exc:
                # A pane fault is an answer, not a dropped connection: the handler
                # used to let it escape, and the client saw RemoteDisconnected.
                return self._json(500, {"error": f"{type(exc).__name__}: {exc}"})
        return self._json(404, {"error": "not found"})

    def do_POST(self) -> None:  # noqa: N802
        try:
            return self._do_POST()
        except Exception as exc:  # a handler fault is an answer, never a dropped socket
            return self._json(500, {"error": f"{type(exc).__name__}: {exc}"})

    def _do_POST(self) -> None:
        srv = self.server
        path = self.path.split("?", 1)[0]
        # --- lockscreen auth endpoints (open to unauthenticated callers) --
        if path == "/api/auth/status":
            return self.do_GET()
        if path == "/api/auth/login":
            return self._auth_login()
        if path == "/api/auth/logout":
            return self._auth_logout()
        if path != "/api/act":
            return self._json(404, {"error": "not found"})
        if self._lockscreen_required():
            if not self._authenticated():
                auth = self._auth()
                if not auth.configured():
                    return self._json(503, {"error": "authentication not configured; run `holon web set-password`"})
                return self._deny401()
        elif not self._host_allowed_without_lockscreen():
            return self._json(403, {"error": "loopback or verified Cloudflare Access only"})
        # CSRF: a cookie-authenticated mutation must carry the session token
        # (double-submit). Header-less cookie posts (plain cross-site forms)
        # are refused; loopback header clients are unaffected.
        _cookie = self._cookie_jwt()
        if _cookie and self._auth().configured() and self._auth().verify(_cookie):
            _given = str(self.headers.get("X-Holon-Session") or "")
            _minted = getattr(self.server, "jwt_session_token", None)
            _ok_csrf = (_given == srv.proof.token) or (_minted and _given == _minted)
            if not _ok_csrf:
                return self._json(403, {"error": "missing or invalid CSRF token"})
        # JWT-authed mutation: the CSRF check above (header == JWT-minted token)
        # IS the session proof. holds() alone would refuse it (the server token
        # rotated away) — so only the non-JWT path falls through to holds().
        if self._jwt_authed(_cookie):
            if str(self.headers.get("X-Holon-Session") or "") != getattr(self.server, "jwt_session_token", None):
                return self._json(403, {"error": "missing or invalid CSRF token"})
        else:
            if not srv.proof.holds(self.headers):
                return self._json(403, {"error": "no session proof"})
        payload = self._body()
        # THE DIRECT-ARGV CONTRACT. The first console and its tests post {"argv": [...]} —
        # the token/page path below is the OpenUI rewrite's addition, and it must not have
        # retired the direct form: `tests/test_telegram_surface.py` drives exactly this.
        direct = payload.get("argv")
        if isinstance(direct, list) and direct:
            argv = [str(a) for a in direct]
            if len(argv) >= 2 and f"{argv[0]} {argv[1]}" in ("board decide", "permit revoke", "board pack", "janitor scan"):
                code, out = _exec_panes.dispatch_exec_action(
                    _home_path(), argv,
                    confirm=bool(payload.get("confirm")),
                    note=str(payload.get("note") or ""),
                )
                if code == 200:
                    _page_cache_clear()
                return self._json(code, out)
            if srv.proof.needs_confirm(argv) and not payload.get("confirm"):
                return self._json(409, {"error": "confirm required", "argv": argv})
            handler = (ACTIONS.get(" ".join(argv))
                       or ACTIONS.get(" ".join(argv[:2]))
                       or ACTIONS.get(argv[0]))
            if handler is None:
                return self._json(404, {"error": "no such action", "argv": argv})
            return self._json(200, handler(argv))
        page_name = str(payload.get("page") or "")
        page_qs = str(payload.get("qs") or "")
        # Resolve from the server-side store FIRST: the render that issued the
        # token persisted its spec, so a drawer action (`?id=`/`?emp=`) runs
        # the exact mutation it was drawn for — no rebuild, no re-read, no 404.
        # The legacy rebuild survives only for direct API clients that never
        # rendered (tests posting a label against a fresh server).
        _stored_token = str(payload.get("token") or payload.get("formName") or "")
        spec = _action_store_get(srv.proof.token, _stored_token) if _stored_token else None
        actions: dict = {}
        if spec is None:
            fn = PAGES.get(page_name)
            if fn is None:
                return self._json(400, {"error": "act needs a known page"})
            try:
                _program, actions = fn(page_qs)
            except Exception:
                return self._json(500, {"error": "could not resolve that action"})
        token = str(payload.get("token") or "")
        form_name = str(payload.get("formName") or "")
        label = str(payload.get("label") or "")
        if spec is None:
            spec = actions.get(form_name) if form_name else None
        if spec is None and token:
            spec = actions.get(token)
        if spec is None and label:
            matches = [s2 for s2 in actions.values() if s2.get("label") == label]
            if len(matches) == 1 and not matches[0].get("fields"):
                spec = matches[0]
        if spec is None:
            return self._json(404, {"error": "unknown or expired action; the page re-rendered"})
        argv = list(spec.get("argv") or [])
        if len(argv) >= 2 and f"{argv[0]} {argv[1]}" in ("board decide", "permit revoke", "board pack", "janitor scan"):
            code, out = _exec_panes.dispatch_exec_action(
                _home_path(), [str(a) for a in argv],
                confirm=bool(payload.get("confirm")),
                note=str(payload.get("note") or ""),
            )
            if code == 200:
                _page_cache_clear()
            return self._json(code, out)
        # Generic Console commands are catalogue-declared and may mutate.
        # Curated verbs keep their explicit handlers; a generic command with
        # no curated handler still runs through _write after the same field
        # validation and confirmation gate below.
        handler = ACTIONS.get(" ".join(str(a) for a in argv[:2]))
        # Console-form fields: values arrive under the Form name in
        # formState[formName][slot] = {value}. Validate against the server's
        # OWN declaration and splice each piece at its declared index.
        fields = spec.get("fields") or []
        if fields:
            values = payload.get("fields")
            if values is None:
                form_state = payload.get("formState") or {}
                values = form_state.get(form_name) or {}
            if not isinstance(values, dict):
                return self._json(400, {"error": "fields must be an object"})
            # Positional values belong immediately after the fixed command
            # prefix, in schema order; options follow them. Insert options
            # first (at the prefix), then positionals in reverse order, so
            # optional flags can never precede a positional the kernel
            # expects first (plan approve --note=x tsk_… is a usage error).
            ordered = sorted(fields, key=lambda x: (0 if x.get("positional") else 1,
                                                    int(x.get("at") or 0)))
            for f in sorted(ordered, key=lambda x: (0 if not x.get("positional") else 1,
                                                    -(int(x.get("at") or 0)))):
                name = str(f.get("name") or "")
                slot = str(f.get("slot") or name)
                raw = values.get(slot, values.get(name))
                if isinstance(raw, dict):
                    raw = raw.get("value")
                if raw is None or str(raw).strip() == "":
                    if f.get("required"):
                        return self._json(400, {"error": f"{name} is required"})
                    continue
                val = str(raw)
                if val.startswith("-") or "\n" in val or "\r" in val or "\x00" in val:
                    return self._json(400, {"error": f"{name} is not a safe value"})
                kind = str(f.get("kind") or "string")
                if kind == "integer":
                    try:
                        val = str(int(val))
                    except ValueError:
                        return self._json(400, {"error": f"{name} must be an integer"})
                elif kind == "number":
                    try:
                        float(val)
                    except ValueError:
                        return self._json(400, {"error": f"{name} must be a number"})
                flag = str(f.get("flag") or "")
                piece = f"{flag}={val}" if flag else val
                at = int(f.get("at") or len(argv))
                argv.insert(max(0, min(at, len(argv))), piece)
        if srv.proof.needs_confirm(argv) and not payload.get("confirm"):
            return self._json(409, {"error": "confirm required", "argv": argv})
        if handler is None:
            # Generic catalogue command: still only the server-declared argv
            # (plus validated fields above) may run, through the same write
            # seam as curated verbs.
            def handler(argv):  # noqa: F811 - intentional local fallback
                code, out = _write(list(argv))
                try:
                    return json.loads(out) if out.strip() else {"ok": not code}
                except ValueError:
                    return {"ok": not code, "note": out[-400:]}
        # Route through the audited ux router where a verb exists; the
        # surface's confirm gate above already enforced the destructive set,
        # and the router re-checks it (`task-cancel`/`plan-reject`/`triage`).
        # ux verbs route even without fielded inputs (a plain Ack button is
        # still `ux act msg-ack`), so the router sees what the surface meant.
        _ux_verb = _UX_VERBS.get(" ".join(str(a) for a in argv[:2]))
        if _ux_verb:
            _vals = payload.get("fields")
            if _vals is None:
                _vals = (payload.get("formState") or {}).get(form_name) or {}
            def _field_val(*names):
                # Posted keys are `<slot>` (= f_<token>_<name>) or the plain
                # field name; accept either, slot first (exact), then suffix.
                if not isinstance(_vals, dict):
                    return ""
                for _n in names:
                    keys = [k for k in _vals if k == _n or (isinstance(k, str) and k.endswith("_" + _n))]
                    for _k in keys:
                        _v = _vals.get(_k)
                        if isinstance(_v, dict):
                            _v = _v.get("value")
                        if _v not in (None, ""):
                            return str(_v)
                return ""
            _pair = " ".join(str(a) for a in argv[:2])
            _target = str(argv[2]) if len(argv) > 2 else ""
            _bare = [str(a) for a in argv[3:]]
            _text = _note = ""
            _apply = False
            _field_val_ = lambda *names: _field_val(*names) if isinstance(_vals, dict) else ""
            if _pair == "task answer":
                _text = _field_val_("text", "answer") or (_bare[0] if _bare else "")
            elif _pair == "msg reply":
                _text = _field_val_("text", "body") or (_bare[0] if _bare else "")
            elif _pair == "plan approve":
                _note = _field_val_("note")
            elif _pair == "plan reject":
                _note = _field_val_("note") or (_bare[0] if _bare else "")
            elif _pair == "task cancel":
                _note = _field_val_("note") or "cancelled from the web command center"
            elif _pair == "ux triage":
                _apply = bool(payload.get("confirm") and payload.get("apply"))
            elif _pair == "msg ack":
                pass
            elif _pair == "task retry" or _pair == "task replan":
                pass
            elif _pair == "schedule enable" or _pair == "schedule disable":
                _note = _field_val_("note")
            # A plain (fielded-less) button with no parseable tail keeps its argv target only.
            _result = _ux_act_run(_ux_verb, _target, _text, note=_note,
                                  confirm=bool(payload.get("confirm")), apply=_apply)
            if _result.get("error") and "applied" not in _result:
                return self._json(409 if "confirm" in str(_result.get("error")) else 400,
                                  {"error": str(_result["error"])})
            _page_cache_clear()
            return self._json(200, _result)
        result = handler(argv)
        _page_cache_clear()
        return self._json(200, result)

    def log_message(self, fmt, *args) -> None:  # noqa: A003
        return


def _strip_line() -> str:
    age = _heartbeat_age_s()
    return f"Heartbeat {'never' if age is None else _ago(age)} ago"


class Console(ThreadingHTTPServer):
    """The console. `start()` runs it in a daemon thread, so a test can drive it and drop it."""

    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, port: int = 8731, proof=None, host: str = "127.0.0.1"):
        self.proof = proof or ChairProof()
        super().__init__((host, port), Handler)

    def start(self) -> "Console":
        self._t = threading.Thread(target=self.serve_forever, daemon=True)
        self._t.start()
        return self

    def stop(self) -> None:
        self.shutdown()
        self.server_close()


def emit_page(name: str, qs: str = ""):
    """Build one page's (program, actions) — the seam tests drive."""
    fn = PAGES.get(name)
    if fn is None:
        raise KeyError(f"no such page: {name}")
    return fn(qs)


PAGES.update(_default_pages())
READS.update(_default_reads())
ACTIONS.update(_default_actions())


def serve(port: int = 8731) -> int:
    import argparse

    ap = argparse.ArgumentParser(description="the Chair's loopback console")
    ap.add_argument("--port", type=int, default=port)
    ap.add_argument("--host", default="127.0.0.1")
    a = ap.parse_args()
    srv = Console(a.port, host=a.host)
    print(f"holon-web: listening on http://{a.host}:{a.port} — Ctrl-C to stop", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(serve())
