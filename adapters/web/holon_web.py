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
  overview · work · org · runs · knowledge · ops · messages · console · settings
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


class ChairProof:
    """The per-request Chair proof. Delegates to `tools/web_console` so there is ONE implementation
    of the rule, not one per surface -- the same defect class as the allowlist's three literals."""

    def __init__(self):
        from tools import web_console as wc
        self._wc = wc.ChairProof(hosts=_hosts())
        self.token = self._wc.mint()

    @classmethod
    def from_env(cls):
        return cls()

    def holds(self, headers) -> bool:
        return self._wc.holds(headers)

    def host_ok(self, headers) -> bool:
        return self._wc.host_ok(headers)

    def needs_confirm(self, argv) -> bool:
        return self._wc.needs_confirm(argv)


def _hosts():
    raw = os.environ.get("HOLON_WEB_HOSTS", "127.0.0.1,localhost,[::1]")
    return tuple(h.strip() for h in raw.split(",") if h.strip())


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


def _json(argv):
    """Run a read and parse JSON. Returns (payload, error_str)."""
    code, out = _run(list(argv))
    text = out.strip()
    if not text:
        return None, f"empty answer from `holon {' '.join(map(str, argv))}` (exit {code})"
    try:
        return json.loads(text), None
    except ValueError:
        return None, f"unreadable answer from `holon {' '.join(map(str, argv))}`: {text[:200]}"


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
    """What needs me, what happened: status + queues + metrics + events + doctor strip."""
    p = Program()
    kids: list[str] = []
    status, err = _json(["status"])
    if err:
        return emit_error_program(err), p.actions
    queues, _ = _json(["queues"])
    metrics, _ = _json(["metrics"])
    events, _ = _json(["events", "--limit", "12"])
    doctor, _ = _json(["doctor"])
    chair_q, _ = _json(["plan", "queue", "--approver", CHAIR])
    if isinstance(chair_q, list) and chair_q:
        rows = [{"title": short(q.get("title") or q.get("id") or "", 110),
                 "approver": short(q.get("approver") or "", 40),
                 "id": short(q.get("id") or "", 44)} for q in chair_q[:8] if isinstance(q, dict)]
        kids.append(p.card([p.table([("Plan", "title"), ("Approver", "approver"), ("Id (open in Approvals)", "id")], rows)],
                           title=f"Needs the Chair · {len(rows)} decision(s) waiting"))

    def _cnt(d, *path):
        cur = d
        for k in path:
            if not isinstance(cur, dict):
                return None
            cur = cur.get(k)
        return cur

    age = _heartbeat_age_s()
    err_n = _cnt(doctor, "summary", "errors")
    warn_n = _cnt(doctor, "summary", "warnings")
    if not isinstance(doctor, dict):
        kids.append(p.card([p.callout(
            "warning", "Doctor unread",
            "The doctor read did not answer. Health findings are on the Operations page when the kernel answers.")],
            title="Doctor"))
    elif isinstance(err_n, int) and err_n > 0:
        kids.append(p.card([p.callout(
            "error", f"Doctor: {err_n} error(s)",
            f"{warn_n if isinstance(warn_n, int) else '?'} warning(s). Findings and remedies are on the Operations page.")],
            title="Doctor"))
    awaiting = status.get('awaiting_chair', 0) if isinstance(status, dict) else '?'
    needs_in = status.get('needs_input', 0) if isinstance(status, dict) else '?'
    tags = [p.tag(f"Work awaiting a person · {needs_in}", "warning" if isinstance(needs_in, int) and needs_in else "neutral"),
            p.tag(f"Approvals waiting · {awaiting}", "danger" if isinstance(awaiting, int) and awaiting else "neutral")]
    if isinstance(err_n, int):
        tags.append(p.tag(f"Doctor errors · {err_n}", "success" if err_n == 0 else "danger"))
    kids.append(p.card(tags, title="Status", subtitle="What needs you, now"))

    work = status.get("work") if isinstance(status, dict) else {}
    ready = status.get("ready_stages") if isinstance(status, dict) else {}
    rows = []
    if isinstance(work, dict):
        rows.append({"metric": "Open work", "value": num(work.get("open")),
                     "detail": f"blocked {num(work.get('blocked'))} · waiting {num(work.get('waiting'))} · needs input {num(work.get('needs_input'))}"})
    if isinstance(ready, dict) and ready:
        top = sorted(ready.items(), key=lambda kv: -int(kv[1] or 0))[:6]
        rows.append({"metric": "Ready stages", "value": num(sum(int(v or 0) for v in ready.values())),
                     "detail": " · ".join(f"{k} {num(v)}" for k, v in top)})
    pulse_kids = [p.table([("Metric", "metric"), ("Value", "value"), ("Detail", "detail")], rows)] if rows else []
    if isinstance(ready, dict) and ready:
        top = sorted(ready.items(), key=lambda kv: -int(kv[1] or 0))[:6]
        pulse_kids.append(p.divider())
        pulse_kids.append(p.text("Ready stages by stage", 120))
        pulse_kids.append(p.hbar([f"{k} · {num(v)}" for k, v in top], [int(v or 0) for _, v in top], STAGE_READY))
    kids.append(p.card(pulse_kids,
                       title="Organization pulse", subtitle="Open work and ready stages, live"))

    if isinstance(metrics, dict):
        mrows = []
        for key, row in metrics.items():
            if not isinstance(row, dict) or ("value" not in row and "n" not in row):
                continue
            mrows.append({"metric": key, "value": num(row.get("value")),
                          "n": num(row.get("n")), "counter": short(row.get("counter") or "", 40)})
        if mrows:
            kids.append(p.card([p.table([("Metric", "metric"), ("Value", "value"), ("n", "n"), ("Counter-metric", "counter")],
                                        mrows[:24])], title="Feedback-loop metrics",
                               subtitle="Every sensor the kernel publishes, with its counter-metric"))

    if isinstance(events, list) and events:
        erows = [{"seq": num(e.get("seq")), "entity": short(e.get("entity") or "", 30),
                  "change": short(f"{e.get('from_status') or ''} -> {e.get('to_status') or ''}", 60),
                  "note": short(e.get("note") or "", 220)} for e in events[:12]]
        kids.append(p.card([p.table([("Seq", "seq"), ("Entity", "entity"), ("Change", "change"), ("Note", "note")], erows)],
                           title="Recent activity", subtitle="Hash-chained kernel events, newest first"))
    else:
        kids.append(p.card([p.text("No recent events.")], title="Recent activity"))

    if isinstance(queues, dict):
        ch = queues.get("chokepoints") or {}
        krows = [{"chokepoint": k, "waiting": num(v)} for k, v in ch.items() if v is not None]
        if krows:
            kids.append(p.card([p.hbar([f"{k} · {num(v)}" for k, v in ch.items()],
                                       [int(v or 0) for v in ch.values()], "waiting")],
                               title="Queues at the chokepoints", subtitle="Where work is waiting, by chokepoint (count in label)"))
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
            "id": short(r.get("id") or "", 40)})
    ordered = sorted(groups.items(), key=lambda kv: -len(kv[1]))
    blocked_n = sum(1 for g in groups.values() for r in g if r["status"] == "blocked")
    kids.append(p.card([p.tag(f"{len(rows)} row(s)", "info"),
                        p.tag(f"{len(groups)} stage(s)", "neutral"),
                        p.tag(f"{blocked_n} blocked", "warning" if blocked_n else "neutral")],
                       title="Work graph", subtitle="Grouped by stage — open a row's id here or on Trace"))
    kids.append(p.divider())
    for stage, grows in ordered:
        kids.append(p.card([p.table([("Title", "title"), ("Status", "status"), ("Priority", "priority"), ("Risk", "risk")],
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
             "cause": short(r.get("failure_class") or r.get("why") or "", 60)} for r in runs if isinstance(r, dict)]
    kids.append(p.card([p.table([("Run (open ?run=)", "run"), ("Kind", "kind"), ("Driver", "driver"),
                                 ("Status", "status"), ("Duration s", "duration"), ("Tokens in", "tokens"), ("Cause", "cause")], rows)],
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
    """Recall + memory + skills + playbooks + capabilities, each a card of rows."""
    p = Program()
    kids: list[str] = []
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
    kids.append(p.card([p.text("Ask the Console page for `recall <query>` to join memory, episodes, skills and playbooks in one answer.")],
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
                 "missed": num(s.get("missed")), "streak": num(s.get("failure_streak"))}
                for s in scheds[:60] if isinstance(s, dict)]
        kids.append(p.card([p.table([("Schedule", "schedule"), ("Cron", "cron"), ("Enabled", "enabled"),
                                     ("Stage", "stage"), ("Missed", "missed"), ("Fail streak", "streak")], rows)],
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
    """The Chair's inbox: messages with thread ids; reply via drawer action."""
    p = Program()
    msgs, err = _json(["msg", "inbox"])
    if err:
        return emit_error_program(err), p.actions
    if not isinstance(msgs, list):
        return emit_error_program("the inbox read answered " + type(msgs).__name__ + ", not a list"), p.actions
    kids: list[str] = []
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
             "body": short(m.get("body") or "", 120), "thread": short(m.get("thread_id") or m.get("id") or "", 44)}
            for m in msgs[:40] if isinstance(m, dict)]
    kids.append(p.card([p.table([("From", "from"), ("Kind", "kind"), ("Body", "body"), ("Thread (open ?id=)", "thread")], rows)],
                       title=f"Messages · {len(msgs)}"))
    args = parse_qs(qs)
    tid = _id(args, "id")
    if tid:
        thread, _ = _json(["msg", "thread", tid])
        items = thread if isinstance(thread, list) else (thread.get("messages") if isinstance(thread, dict) else None)
        if isinstance(items, list):
            trows = [{"from": short(m.get("sender") or "", 44), "body": short(m.get("body") or "", 140)}
                     for m in items if isinstance(m, dict)]
            kids.append(p.card([p.table([("From", "from"), ("Body", "body")], trows)], title=f"Thread {tid}"))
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


def _default_pages() -> dict:
    return {"overview": _page_overview, "approvals": _page_approvals, "work": _page_work, "org": _page_org,
            "runs": _page_runs, "knowledge": _page_knowledge, "ops": _page_ops,
            "messages": _page_messages, "console": _page_console,
            "settings": _page_settings, "trace": _page_trace}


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
const PAGES=[['overview','Overview'],['approvals','Approvals'],['work','Work'],['org','Organization'],['runs','Runs'],['knowledge','Knowledge'],['ops','Operations'],['messages','Messages'],['console','Console'],['settings','Settings'],['trace','Trace']];
const params=new URLSearchParams(location.search);
let DEPT=params.get('dept')||'';
const deepLinkPage=params.has('cmd')?'console':(params.has('run')?'runs':(params.has('emp')?'org':'overview'));
let PAGE=deepLinkPage;
function toast(m){const e=$('#toast');e.textContent=m;e.style.opacity=1;setTimeout(()=>e.style.opacity=0,2600);}
function setLoading(on){const b=$('#loadingbar');if(b)b.classList.toggle('on',!!on);}
async function session(){const r=await fetch('/api/session');const j=await r.json();TOKEN=j.token;}
function tabs(){const t=$('#tabs');t.innerHTML='';for(const[k,label]of PAGES){const b=document.createElement('button');b.textContent=label;b.setAttribute('aria-selected',String(k===PAGE));b.onclick=()=>{PAGE=k;render();};t.append(b);}}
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

    def _json(self, code: int, payload) -> None:
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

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
        self.send_header("Cache-Control", "public, max-age=86400")
        self.end_headers()
        self.wfile.write(data)
        return True

    def do_GET(self) -> None:  # noqa: N802
        srv = self.server
        path = self.path.split("?", 1)[0]
        if path in ("/", "/index.html"):
            body = PAGE.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
            return
        if path.startswith("/assets/"):
            if self._static(path[len("/assets/"):]):
                return
            return self._json(404, {"error": "no such asset"})
        if path == "/api/session":
            if not srv.proof.host_ok({"Host": self.headers.get("Host")}):
                return self._json(403, {"error": "loopback only"})
            return self._json(200, {"token": srv.proof.token})
        if path.startswith("/api/page/"):
            name = path[len("/api/page/"):]
            if not srv.proof.holds(self.headers):
                return self._json(403, {"error": "no session proof"})
            fn = PAGES.get(name)
            if fn is None:
                return self._json(404, {"error": f"no such page: {name}"})
            qs = self.path.split("?", 1)[1] if "?" in self.path else ""
            try:
                program, actions = fn(qs)
            except Exception as exc:  # a builder fault renders its error, never a stack page
                program, actions = emit_error_program(f"{type(exc).__name__}: {exc}"), {}
            payload = {"program": program, "actions": actions,
                       "page": name, "as_of": time.strftime("%H:%M:%S")}
            if name == "overview":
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
        srv = self.server
        if self.path != "/api/act":
            return self._json(404, {"error": "not found"})
        if not srv.proof.holds(self.headers):
            return self._json(403, {"error": "no session proof"})
        payload = self._body()
        # THE DIRECT-ARGV CONTRACT. The first console and its tests post {"argv": [...]} —
        # the token/page path below is the OpenUI rewrite's addition, and it must not have
        # retired the direct form: `tests/test_telegram_surface.py` drives exactly this.
        direct = payload.get("argv")
        if isinstance(direct, list) and direct:
            argv = [str(a) for a in direct]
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
        # Resolve the action by REBUILDING the exact page the operator saw:
        # argv comes from the server's own builder, never from the browser.
        # Plain buttons deliver only their label; fielded buttons deliver
        # their Form name (the token) plus formState. Both resolve here.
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
        spec = actions.get(form_name) if form_name else None
        if spec is None and token:
            spec = actions.get(token)
        if spec is None and label:
            matches = [s for s in actions.values() if s.get("label") == label]
            if len(matches) == 1 and not matches[0].get("fields"):
                spec = matches[0]
        if spec is None:
            return self._json(404, {"error": "that action is unknown or expired; the page re-rendered"})
        argv = list(spec.get("argv") or [])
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
        result = handler(argv)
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
