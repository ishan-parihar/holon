"""Read-side diagnostics for observability phase 2: `holon trace` and `holon observe`.

Everything here is a READ over `work.db`, the runtime artifacts under
`execution/runtime/` and (for `observe`'s unit plane) `systemctl --user` when it
exists. It joins the surfaces phase 1 made honest — `runs.telemetry`,
`runs.failure_digest`, `trace_id` on runs/dispatches/events,
`.clock/tick_state.json`, `runtime/state.json`, `logs/runtime.jsonl` — into the
two answers an operator actually asks:

- `trace <id>`: the complete causal story of one unit of work, resolved from any
  id the operator might be holding (work, task, run, dispatch or event seq);
- `observe`: the live multi-dimension dashboard, one sub-view per question.

No writes, no schema, no locks beyond the read-only connection the CLI opened
(`readonly=True` commands). Every function degrades instead of raising: a
status read must never fail on a missing artifact, the same rule
`runtime_log.saturation` follows.
"""

from __future__ import annotations

import json
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from holon.core import db, vocab
from holon.core.db import event_hash


class TraceNotFound(LookupError):
    """The id named nothing the trace can resolve. Exit 1, with the candidates."""


# ── time helpers ─────────────────────────────────────────────────────────────
def _parse_ts(text) -> datetime | None:
    """An ISO timestamp (the `...Z` and `+00:00` spellings the store carries) as a
    datetime, or None. Lexical comparison of the stored strings is NOT safe — the
    estate mixes `Z` and offset spellings — so every window check parses."""
    if not text:
        return None
    try:
        dt = datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def _iso(dt: datetime) -> str:
    return db.iso(dt)


def _in_window(ts, since: datetime | None, until: datetime | None) -> bool:
    dt = _parse_ts(ts)
    if dt is None:
        return since is None and until is None
    if since is not None and dt < since:
        return False
    if until is not None and dt > until:
        return False
    return True


def _jload(text, default=None):
    try:
        return json.loads(text) if text else (default if default is not None else None)
    except (TypeError, ValueError):
        return default


def _age_h(ts, now: datetime | None = None) -> float | None:
    dt = _parse_ts(ts)
    if dt is None:
        return None
    now = now or datetime.now(timezone.utc)
    return round((now - dt).total_seconds() / 3600.0, 2)


# ── id resolution ────────────────────────────────────────────────────────────
# The entity names `work._event` writes, mapped to the table that owns the id.
# `work`/`task` are the same table (a work is the stage-NULL node); `notify`,
# `heal`, `classifier` etc. name no traceable object and resolve only through
# the event's own `trace_id`.
_EVENT_ENTITY_TABLE = {
    "run": "runs", "task": "tasks", "work": "tasks",
    "dispatch": "dispatches", "schedule": "schedules",
    "automation": "schedules", "entrypoint": "schedules",
}

_LOOKUP_TABLES = ("runs", "dispatches", "tasks", "schedules")


def _row(conn, sql, args=()) -> dict | None:
    r = conn.execute(sql, args).fetchone()
    return dict(r) if r is not None else None


def _run_trace(conn, run_row: dict) -> str | None:
    if run_row.get("trace_id"):
        return run_row["trace_id"]
    t = _row(conn, "SELECT root_id FROM tasks WHERE id=?", (run_row.get("task_id"),))
    return (t or {}).get("root_id")


def _dispatch_trace(conn, d: dict) -> str | None:
    if d.get("trace_id"):
        return d["trace_id"]
    if d.get("run_id"):
        r = _row(conn, "SELECT * FROM runs WHERE id=?", (d["run_id"],))
        if r:
            return _run_trace(conn, r)
    if d.get("schedule_id"):
        r = _row(conn, "SELECT trace_id FROM dispatches WHERE schedule_id=?"
                        " AND trace_id IS NOT NULL ORDER BY spawned_at DESC LIMIT 1",
                 (d["schedule_id"],))
        if r:
            return r.get("trace_id")
    return None


def _resolve_ref(k, ref: str, conn=None) -> dict | None:
    """One bare id → its trace, trying every table the estate's ids live in."""
    conn = conn or k.wconn
    for table in _LOOKUP_TABLES:
        row = _row(conn, f"SELECT * FROM {table} WHERE id=?", (ref,))
        if row is None:
            continue
        kind = {"runs": "run", "dispatches": "dispatch",
                "tasks": "task", "schedules": "schedule"}[table]
        trace = None
        if table == "runs":
            trace = _run_trace(conn, row)
        elif table == "dispatches":
            trace = _dispatch_trace(conn, row)
        elif table == "tasks":
            trace = row.get("root_id") or row.get("id")
        else:  # schedules: the trace is the work its dispatches belong to
            r = _row(conn, "SELECT trace_id FROM dispatches WHERE schedule_id=?"
                            " AND trace_id IS NOT NULL ORDER BY spawned_at DESC LIMIT 1",
                     (row["id"],))
            trace = (r or {}).get("trace_id")
        return {"kind": kind, "ref": ref, "trace_id": trace, "row": row}
    return None


def _resolve_entity(k, entity: str, entity_id: str, conn=None) -> dict | None:
    """An events row's (entity, entity_id) → the object it names, when it names one."""
    conn = conn or k.wconn
    table = _EVENT_ENTITY_TABLE.get(entity or "")
    if table and entity_id:
        got = _resolve_ref(k, entity_id, conn)
        if got:
            got["via_entity"] = entity
            return got
    return None


def resolve(k, ident: str) -> dict:
    """Any supported id → `{"trace_id", "kind", "ref", "via", "row"}`.

    Accepted forms: a bare `run_…`/`dsp_…`/`tsk_…`/`sch_…` id, an `events.seq`
    number, an `entity:id` spelling an event uses (`work:tsk_…`), or an entity id
    that only exists on the audit trail. Raises `TraceNotFound` — the caller maps
    it to exit 1 — when nothing resolves, listing what was tried.
    """
    ident = str(ident or "").strip()
    if not ident:
        raise TraceNotFound("empty id")
    conn = k.wconn

    # 1. a bare event seq: the operator holding `1815` from a doctor finding.
    if ident.isdigit():
        ev = _row(conn, "SELECT seq, ts, entity, entity_id, trace_id, note"
                        " FROM events WHERE seq=?", (int(ident),))
        if ev is None:
            raise TraceNotFound(f"no event with seq {ident}")
        got = _resolve_entity(k, ev["entity"], ev["entity_id"], conn)
        trace = (got or {}).get("trace_id") or ev.get("trace_id")
        if not trace:
            raise TraceNotFound(
                f"event {ident} ({ev['entity']} {ev['entity_id']}) names no traceable "
                "object and carries no trace_id")
        return {"trace_id": trace, "kind": (got or {}).get("kind", "event"),
                "ref": (got or {}).get("ref", f"seq:{ident}"),
                "via": {"kind": "event_seq", "seq": int(ident), "event": ev},
                "row": (got or {}).get("row")}

    # 2. `entity:id` — the spelling events carry for scoped ids.
    candidates = [ident]
    if ":" in ident:
        candidates.append(ident.rsplit(":", 1)[-1])

    for cand in candidates:
        got = _resolve_ref(k, cand, conn)
        if got and got.get("trace_id"):
            return {"trace_id": got["trace_id"], "kind": got["kind"], "ref": cand,
                    "via": {"kind": "id", "input": ident}, "row": got.get("row")}
        if got:  # resolved but carries no trace (e.g. a schedule never dispatched)
            raise TraceNotFound(
                f"{cand} is a {got['kind']} with no traced runs yet — nothing to trace")

    # 3. the id may only exist on the audit trail (entity_id without a live row).
    ev = _row(conn, "SELECT seq, entity, entity_id, trace_id FROM events"
                    " WHERE entity_id=? ORDER BY seq DESC LIMIT 1", (ident,))
    if ev and ev.get("trace_id"):
        return {"trace_id": ev["trace_id"], "kind": "event_ref", "ref": ident,
                "via": {"kind": "event_entity_id", "event": ev}, "row": None}

    raise TraceNotFound(
        f"{ident!r} is not a work/task/run/dispatch/schedule id and no event names it; "
        "expected run_…, dsp_…, tsk_…, sch_… or an event seq")


# ── runtime.jsonl scanning ───────────────────────────────────────────────────
def runtime_records(home, *, since: datetime | None = None,
                    until: datetime | None = None,
                    match_trace: str | None = None,
                    match_runs: set[str] | None = None,
                    kinds: set[str] | None = None,
                    limit: int = 1000) -> list[dict]:
    """Records from `logs/runtime*.jsonl` (current + rotated), oldest→newest.

    `match_trace` keeps records whose `trace_id` equals it; `match_runs` keeps
    records naming one of those run ids (run_started/run_finished carry `run`).
    Bounded by `limit` matches; files are read line-wise so a 32 MiB log is never
    held whole. A missing log dir answers [].
    """
    from holon.execution import runtime_log
    d = runtime_log.log_dir(home)
    out: list[dict] = []
    if not d.is_dir():
        return out
    files = sorted(d.glob("runtime*.jsonl"),
                   key=lambda p: (p.stat().st_mtime if p.exists() else 0))
    for path in files:
        try:
            fh = open(path, "r", encoding="utf-8", errors="replace")
        except OSError:
            continue
        with fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(rec, dict):
                    continue
                if kinds and rec.get("kind") not in kinds:
                    continue
                if not _in_window(rec.get("ts"), since, until):
                    continue
                if match_trace is not None or match_runs:
                    hit = (match_trace is not None and rec.get("trace_id") == match_trace) \
                        or (match_runs and rec.get("run") in match_runs)
                    if not hit:
                        continue
                out.append(rec)
                if len(out) >= limit:
                    return out
    return out


# ── trace ────────────────────────────────────────────────────────────────────
def _trace_tasks(conn, trace_id: str) -> list[dict]:
    return [dict(r) for r in conn.execute(
        "SELECT * FROM tasks WHERE root_id=? OR id=? ORDER BY created_at, rowid",
        (trace_id, trace_id))]


def _trace_runs(conn, trace_id: str, task_ids: list[str]) -> list[dict]:
    marks = ",".join("?" * len(task_ids)) if task_ids else "NULL"
    rows = conn.execute(
        f"SELECT * FROM runs WHERE trace_id=? OR task_id IN ({marks})"
        " OR id IN (SELECT run_id FROM dispatches WHERE trace_id=?)"
        " ORDER BY started_at, rowid",
        (trace_id, *task_ids, trace_id)).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["telemetry"] = _jload(d.get("telemetry"))
        d["failure_digest"] = _jload(d.get("failure_digest"))
        out.append(d)
    return out


def _trace_dispatches(conn, trace_id: str, run_ids: list[str], self_id: str | None) -> list[dict]:
    conds, args = ["trace_id=?"], [trace_id]
    if run_ids:
        conds.append("run_id IN (%s)" % ",".join("?" * len(run_ids)))
        args += run_ids
    if self_id:
        conds.append("id=?")
        args.append(self_id)
    return [dict(r) for r in conn.execute(
        f"SELECT * FROM dispatches WHERE {' OR '.join(conds)} ORDER BY spawned_at, rowid",
        args)]


def _trace_events(conn, trace_id: str, entity_ids: list[str],
                  since: datetime | None, until: datetime | None,
                  limit: int) -> list[dict]:
    """The audit rows this trace owns: by `trace_id`, plus legacy rows that predate
    the column but name one of its objects (`entity_id IN …`)."""
    sql = "SELECT * FROM events WHERE trace_id=?"
    args: list = [trace_id]
    if entity_ids:
        sql += " OR entity_id IN (%s)" % ",".join("?" * len(entity_ids))
        args += entity_ids
    sql += " ORDER BY seq"
    rows = [dict(r) for r in conn.execute(sql, args)]
    rows = [e for e in rows if _in_window(e.get("ts"), since, until)]
    if limit and len(rows) > limit:
        # keep BOTH ends: the story's start and its end matter more than a silent
        # middle truncation, so trim from the centre of a long trace.
        head = limit // 2
        rows = rows[:head] + rows[-(limit - head):]
    return rows


def _verify_chain_window(conn, events: list[dict]) -> dict:
    """Hash-chain continuity across the traced events' seq window.

    The chain is GLOBAL (every event links to the previous row in `seq` order), so
    a trace can only be checked inside the contiguous window its events span:
    fetch every row in `[min-1, max]` and verify each link and each stored hash.
    A window wider than `_CHAIN_WINDOW_MAX` falls back to per-event checks so a
    year-old trace cannot make the command read the whole table.
    """
    seqs = sorted(int(e["seq"]) for e in events if e.get("seq") is not None)
    if not seqs:
        return {"checked": 0, "breaks": [], "window": None}
    lo, hi = seqs[0], seqs[-1]
    out = {"checked": 0, "breaks": [], "window": [lo, hi]}
    if hi - lo + 2 <= _CHAIN_WINDOW_MAX:
        rows = [dict(r) for r in conn.execute(
            "SELECT * FROM events WHERE seq BETWEEN ? AND ? ORDER BY seq",
            (max(0, lo - 1), hi))]
        prev_hash = ""
        for i, e in enumerate(rows):
            out["checked"] += 1
            expected = event_hash(e.get("prev_hash") or "", e.get("ts"), e.get("entity"),
                                  e.get("entity_id"), e.get("from_status"),
                                  e.get("to_status"), e.get("actor"), e.get("note"))
            if e.get("hash") and e["hash"] != expected:
                out["breaks"].append({"seq": e["seq"], "reason": "edited"})
            elif i > 0 and e.get("prev_hash") != prev_hash:
                out["breaks"].append({"seq": e["seq"], "reason": "re-linked"})
            prev_hash = e.get("hash") or ""
        return out
    # sparse trace over a huge window: verify each traced row's own hash and that
    # its declared predecessor exists with the hash it claims.
    for e in events:
        out["checked"] += 1
        expected = event_hash(e.get("prev_hash") or "", e.get("ts"), e.get("entity"),
                              e.get("entity_id"), e.get("from_status"),
                              e.get("to_status"), e.get("actor"), e.get("note"))
        if e.get("hash") and e["hash"] != expected:
            out["breaks"].append({"seq": e["seq"], "reason": "edited"})
            continue
        if e.get("prev_hash"):
            won = conn.execute("SELECT hash FROM events WHERE hash=? LIMIT 1",
                               (e["prev_hash"],)).fetchone()
            if won is None:
                out["breaks"].append({"seq": e["seq"], "reason": "missing-predecessor"})
    return out


_CHAIN_WINDOW_MAX = 20000


def trace(k, ident: str, *, since: str | None = None, until: str | None = None,
          include_db: bool = False, event_limit: int = 1000,
          runtime_limit: int = 500) -> dict:
    """The causal story of whatever `ident` resolves to. See `resolve`."""
    since_dt = _parse_ts(since)
    until_dt = _parse_ts(until)
    if since and since_dt is None:
        raise ValueError(f"--since is not an ISO timestamp: {since!r}")
    if until and until_dt is None:
        raise ValueError(f"--until is not an ISO timestamp: {until!r}")

    res = resolve(k, ident)
    tid = res["trace_id"]
    conn = k.wconn

    tasks = _trace_tasks(conn, tid)
    task_ids = [t["id"] for t in tasks]
    runs = _trace_runs(conn, tid, task_ids)
    run_ids = [r["id"] for r in runs]
    self_dispatch = res.get("ref") if res["kind"] == "dispatch" else None
    dispatches = _trace_dispatches(conn, tid, run_ids, self_dispatch)

    entity_ids = list(dict.fromkeys(
        [tid, *task_ids, *run_ids, *[d["id"] for d in dispatches]]))
    events = _trace_events(conn, tid, entity_ids, since_dt, until_dt, event_limit)
    chain = _verify_chain_window(conn, events)

    runtime = runtime_records(
        k.home, since=since_dt, until=until_dt, match_trace=tid,
        match_runs=set(run_ids), limit=runtime_limit)

    out = {
        "trace_id": tid,
        "resolved": {"input": ident, "kind": res["kind"], "ref": res["ref"],
                     "via": res.get("via")},
        "work": [t for t in tasks if t.get("stage") is None] or tasks[:1],
        "tasks": [{kk: t.get(kk) for kk in
                   ("id", "parent_id", "stage", "status", "outcome", "assignee",
                    "approver", "dept_id", "lane", "task_class", "title",
                    "blocked_reason", "attempt", "max_attempts", "grade",
                    "grade_floor", "priority", "risk", "created_at", "updated_at")}
                  for t in tasks],
        "runs": runs,
        "dispatches": dispatches,
        "events": events,
        "event_count": len(events),
        "chain": chain,
        "runtime": runtime,
        "runtime_count": len(runtime),
    }
    if since:
        out["since"] = since
    if until:
        out["until"] = until
    if include_db:
        try:
            from holon.execution import runtime_log
            snap = runtime_log.saturation(k.home)
            out["db"] = {"db_bytes": snap.get("db_bytes"),
                         "db_contention": snap.get("db_contention")}
        except Exception as e:
            out["db"] = {"error": f"{type(e).__name__}: {e}"}
    return out


def _fmt_bytes(n) -> str:
    try:
        n = int(n)
    except (TypeError, ValueError):
        return "?"
    for unit in ("B", "KiB", "MiB", "GiB"):
        if n < 1024 or unit == "GiB":
            return f"{n:.0f}{unit}" if unit == "B" else f"{n:.1f}{unit}"
        n /= 1024
    return "?"


def _fmt_ts(ts) -> str:
    """Render an epoch float or ISO string as ISO; pass through what we cannot read."""
    if isinstance(ts, (int, float)):
        try:
            return _iso(datetime.fromtimestamp(float(ts), timezone.utc))
        except (OverflowError, OSError, ValueError):
            return str(ts)
    return str(ts) if ts else "-"


def _fmt_age(ts) -> str:
    age = _age_h(ts)
    if age is None:
        return "-"
    if age < 1:
        return f"{int(age * 60)}m"
    if age < 48:
        return f"{age:.1f}h"
    return f"{age / 24:.1f}d"


def _telemetry_line(t: dict | None) -> str:
    if not t:
        return ""
    bits = []
    if t.get("context_chars") is not None:
        budget = t.get("context_budget")
        bits.append(f"ctx {t['context_chars']}/{budget}" if budget else f"ctx {t['context_chars']}")
    if t.get("truncated_sections"):
        bits.append("cut=" + ",".join(t["truncated_sections"][:4]))
    if t.get("kb_search_hits") is not None or t.get("kb_search_calls") is not None:
        bits.append(f"kb {t.get('kb_search_hits') or 0}/{t.get('kb_search_calls') or 0}h/c")
    if t.get("memory_recall_hits"):
        bits.append(f"mem {t['memory_recall_hits']}")
    if t.get("guard_blocks"):
        bits.append(f"guard×{t['guard_blocks']}")
    if t.get("tool_error_count"):
        bits.append(f"toolerr×{t['tool_error_count']}")
    if t.get("policy_refusals"):
        bits.append(f"refusals×{t['policy_refusals']}")
    return "  telemetry: " + "; ".join(bits) if bits else ""


def _digest_line(d: dict | None) -> str:
    if not d:
        return ""
    bits = []
    if d.get("exit_code") is not None:
        bits.append(f"exit={d['exit_code']}")
    if d.get("signal") is not None:
        bits.append(f"signal={d['signal']}")
    if d.get("failure_class"):
        bits.append(f"class={d['failure_class']}")
    tail = (d.get("log_tail") or "").strip().splitlines()
    if tail:
        bits.append("tail: " + tail[-1][:160])
    return "  digest: " + " | ".join(bits) if bits else ""


def trace_text(data: dict) -> str:
    """The compact human timeline: one line per fact, sections in causal order."""
    r = data["resolved"]
    lines = [f"trace {data['trace_id']}  (from {r['kind']} {r['ref']})"]
    if data.get("since") or data.get("until"):
        lines.append(f"window: {data.get('since') or '…'} → {data.get('until') or '…'}")

    works = data.get("work") or []
    for w in works:
        lines.append(f"work  {w['id']}  [{w.get('status')}]  {w.get('title') or ''}")
    stages = [t for t in data.get("tasks", []) if t.get("stage")]
    if stages:
        lines.append("stages:")
        for t in stages:
            line = (f"  {t['id']}  {str(t.get('stage')):<10} [{t.get('status')}]"
                    f"  {t.get('assignee') or '-'}")
            if t.get("blocked_reason"):
                line += f"  blocked: {str(t['blocked_reason'])[:80]}"
            lines.append(line)

    runs = data.get("runs") or []
    if runs:
        lines.append("runs:")
        for run in runs:
            dur = f"{run['duration_s']:.1f}s" if run.get("duration_s") is not None else "-"
            tok = (f"tok {run['tokens_in']}/{run['tokens_out']}"
                   if run.get("tokens_in") is not None or run.get("tokens_out") is not None else "")
            cost = f"cost {run['cost']}" if run.get("cost") is not None else ""
            line = (f"  {run['id']}  {run.get('started_at', '')[:19]}  "
                    f"{run.get('driver') or '-'}  [{run.get('status')}]"
                    f"  exit={run.get('exit_code')}  {dur}  {tok} {cost}".rstrip())
            if run.get("failure_class"):
                line += f"  class={run['failure_class']}"
            lines.append(line)
            tl = _telemetry_line(run.get("telemetry") if isinstance(run.get("telemetry"), dict) else None)
            if tl:
                lines.append(tl)
            dl = _digest_line(run.get("failure_digest") if isinstance(run.get("failure_digest"), dict) else None)
            if dl:
                lines.append(dl)

    dispatches = data.get("dispatches") or []
    if dispatches:
        lines.append("dispatches:")
        for d in dispatches:
            line = (f"  {d['id']}  {d.get('spawned_at', '')[:19]}  {d.get('stage') or '-'}"
                    f"  {d.get('outcome') or '-'}")
            if d.get("why"):
                line += f"  — {str(d['why'])[:120]}"
            if d.get("run_id"):
                line += f"  run={d['run_id']}"
            lines.append(line)

    events = data.get("events") or []
    ch = data.get("chain") or {}
    verdict = "ok" if not ch.get("breaks") else f"{len(ch['breaks'])} BREAK(S)"
    lines.append(f"events: {data.get('event_count', len(events))} row(s), "
                 f"chain {verdict} (checked {ch.get('checked', 0)})")
    for b in (ch.get("breaks") or [])[:10]:
        lines.append(f"  chain break at seq {b['seq']}: {b['reason']}")
    for e in events[:200]:
        note = f"  {str(e.get('note'))[:110]}" if e.get("note") else ""
        lines.append(f"  {str(e.get('ts'))[:19]}  {e.get('entity')}/{e.get('entity_id')}"
                     f"  {e.get('from_status') or '-'}→{e.get('to_status') or '-'}"
                     f"  by {e.get('actor') or '-'}{note}")
    if len(events) > 200:
        lines.append(f"  … {len(events) - 200} more event(s) (--json for all)")

    runtime = data.get("runtime") or []
    if runtime:
        lines.append(f"runtime.jsonl: {data.get('runtime_count', len(runtime))} record(s)")
        for rec in runtime[:100]:
            detail = rec.get("kind")
            if rec.get("exit_code") is not None:
                detail += f" exit={rec['exit_code']}"
            if rec.get("duration_s") is not None:
                detail += f" {rec['duration_s']}s"
            if rec.get("error"):
                detail += f" err={str(rec['error'])[:100]}"
            if rec.get("argv"):
                detail += f" {str(rec['argv'])[:100]}"
            lines.append(f"  {str(rec.get('ts'))[:23]}  {detail}")
        if len(runtime) > 100:
            lines.append(f"  … {len(runtime) - 100} more record(s) (--json for all)")

    dbsec = data.get("db")
    if dbsec:
        if "error" in dbsec:
            lines.append(f"db: {dbsec['error']}")
        else:
            sizes = dbsec.get("db_bytes") or {}
            cont = dbsec.get("db_contention") or {}
            lines.append(f"db: work.db {sizes.get('work.db')}B wal {sizes.get('work.db-wal')}B "
                         f"busy={cont.get('busy_events', 0)}")
    return "\n".join(lines)


# ── observe: shared reads ────────────────────────────────────────────────────
def _unit_states() -> dict:
    """The host-unit plane, when `systemctl --user` answers. Degrades to {} —
    a status read on a non-systemd host (tests, containers) reports 'unknown',
    never an error."""
    import shutil
    import subprocess
    if not shutil.which("systemctl"):
        return {}
    out = {}
    for unit in ("holon.service", "holon-watchdog.timer", "holon-watchdog.service",
                 "holon-web-console.service"):
        try:
            p = subprocess.run(["systemctl", "--user", "is-active", unit],
                               capture_output=True, text=True, timeout=5)
            out[unit] = p.stdout.strip() or ("unknown" if p.returncode else "unknown")
        except (OSError, subprocess.SubprocessError):
            out[unit] = "unknown"
    return out


def _notify_view(k) -> dict:
    conn = k.wconn
    seq = int(k._setting("notify_seq") or 0)
    top = conn.execute("SELECT coalesce(max(seq),0) FROM events").fetchone()[0]
    last_sent = _row(conn, "SELECT max(ts) AS ts FROM events"
                           " WHERE entity='notify' AND to_status='sent'")
    last_attempt = _row(conn, "SELECT ts, to_status, substr(note,1,200) AS note FROM events"
                              " WHERE entity='notify' ORDER BY seq DESC LIMIT 1")
    recent = [dict(r) for r in conn.execute(
        "SELECT to_status FROM events WHERE entity='notify' ORDER BY seq DESC LIMIT 20")]
    streak = 0
    for r in recent:
        if r["to_status"] == "failed":
            streak += 1
        else:
            break
    try:
        pending = len(k.pending_for_chair(seq))
    except Exception:
        pending = None
    ncfg = k.config.get("notify") or {}
    return {
        "configured": bool(ncfg.get("command")),
        "notify_seq": seq, "events_top": top, "lag": int(top) - seq,
        "pending_for_chair": pending,
        "last_sent_at": (last_sent or {}).get("ts"),
        "last_sent_age_h": _age_h((last_sent or {}).get("ts")),
        "last_attempt": last_attempt,
        "failing_streak": streak,
        "briefing_ts": k._setting("briefing_ts"),
        "briefing_ts_age_h": _age_h(k._setting("briefing_ts")),
        "thresholds": {"seq_lag_events": ncfg.get("seq_lag_events"),
                       "max_silence_h": ncfg.get("max_silence_h"),
                       "failing_streak": ncfg.get("failing_streak")},
    }


def _pool_view(k) -> dict:
    from holon.execution import runtime_log
    snap = runtime_log.saturation(k.home)
    hour_ago = _iso(datetime.fromtimestamp(time.time() - 3600, timezone.utc))
    counts: dict[str, int] = {}
    errors = 0
    try:
        for rec in runtime_records(k.home, since=_parse_ts(hour_ago), limit=5000):
            kind = rec.get("kind") or "?"
            counts[kind] = counts.get(kind, 0) + 1
            if rec.get("ok") is False or rec.get("error"):
                errors += 1
    except Exception:
        pass
    return {
        "pool": snap.get("pool") or {},
        "writer": snap.get("writer") or {},
        "db_bytes": snap.get("db_bytes") or {},
        "db_contention": snap.get("db_contention") or {},
        "tick": snap.get("tick") or {},
        "log_errors": snap.get("log_errors") or {},
        "state_age_s": _state_age_s(k.home),
        "runtime_last_hour": {"records": sum(counts.values()), "by_kind": counts,
                              "errors": errors},
    }


def _state_age_s(home) -> float | None:
    from holon.execution import runtime_log
    st = runtime_log.read_state(home)
    ts = _parse_ts(st.get("ts"))
    if ts is None:
        return None
    return round((datetime.now(timezone.utc) - ts).total_seconds(), 1)


def _tick_view(k) -> dict:
    from holon.execution import tick_state
    st = tick_state.read(k.home)
    recent = [r for r in runtime_records(k.home, kinds={"tick"}, limit=30)]
    clock = k.home.root / ".clock" / "last_tick"
    last_stamp = None
    try:
        last_stamp = int(clock.read_text().strip())
    except (OSError, ValueError):
        pass
    return {
        "tick_state": st,
        "recent_ticks": recent,
        "last_tick_stamp": last_stamp,
        "last_tick_stamp_age_s": (round(time.time() - last_stamp, 1)
                                  if isinstance(last_stamp, int) else None),
        "completed_age_s": (round(time.time() - float(st["completed_ok_at"]), 1)
                            if st.get("completed_ok_at") else None),
        "started_age_s": (round(time.time() - float(st["started_at"]), 1)
                          if st.get("started_at") else None),
    }


def _evolution_view(k, days: int = 7) -> dict:
    conn = k.wconn
    since_dt = datetime.now(timezone.utc).timestamp() - days * 86400
    since_iso = _iso(datetime.fromtimestamp(since_dt, timezone.utc))

    heals = [dict(r) for r in conn.execute(
        "SELECT entity_id, substr(note,1,160) AS note, ts FROM events"
        " WHERE entity='heal' AND ts>=? ORDER BY seq DESC LIMIT 200", (since_iso,))]
    heal_checks: dict[str, int] = {}
    for h in heals:
        key = str(h.get("entity_id") or "?").split("|")[0]
        heal_checks[key] = heal_checks.get(key, 0) + 1

    gates = {r[0]: r[1] for r in conn.execute(
        "SELECT state, count(*) FROM automation_gates GROUP BY state")}
    probes_window = conn.execute(
        "SELECT count(*) FROM automation_gates WHERE probe_at>=?", (since_iso,)).fetchone()[0]
    auto_probes = conn.execute(
        "SELECT coalesce(sum(auto_probes),0) FROM automation_gates").fetchone()[0]

    upgrades = _jload(k._setting("eff_upgrades"), []) or []
    recent_upgrades = [u for u in upgrades if str(u.get("at") or "") >= since_iso[:10]]
    verdicts: dict[str, int] = {}
    for u in recent_upgrades:
        v = u.get("verdict") or "pending"
        verdicts[v] = verdicts.get(v, 0) + 1
    quar = _jload(k._setting("eff_quarantine"), {}) or {}

    opt = conn.execute(
        "SELECT count(*), coalesce(sum(status='done'),0) FROM tasks"
        " WHERE task_class='efficiency-optimize' AND created_at>=?",
        (since_iso,)).fetchone()
    backoff_rows = conn.execute(
        "SELECT count(*), coalesce(sum(backoff),0), coalesce(sum(backoff>0),0)"
        " FROM schedules WHERE enabled=1").fetchone()

    stagnation = {}
    for r in conn.execute("SELECT key, value FROM settings WHERE key LIKE 'stagnation:%'"):
        slug = r["key"].split(":", 1)[1]
        s = _jload(r["value"], {}) or {}
        if s.get("streak") or s.get("escalated"):
            stagnation[slug] = {"streak": s.get("streak", 0),
                                "escalated": bool(s.get("escalated")),
                                "first_seen": s.get("first_seen")}

    graduations = {"approved": 0, "rejected": 0, "pending": 0}
    try:
        from holon.execution import workspace
        for item in workspace.list_merge_audits(k.home.runtime_dir):
            if item.get("kind") != "graduation":
                continue
            decided = str(item.get("decided_at") or item.get("at") or "")
            if decided and decided[:10] < since_iso[:10]:
                continue
            status = str(item.get("status") or "").lower()
            if status in ("approved", "accepted", "done"):
                graduations["approved"] += 1
            elif status in ("rejected", "refused"):
                graduations["rejected"] += 1
            else:
                graduations["pending"] += 1
    except Exception:
        pass

    return {
        "window_days": days,
        "auto_heals": {"count": len(heals), "by_check": heal_checks,
                       "recent": heals[:20]},
        "probe_gates": {"by_state": gates, "probed_in_window": probes_window,
                        "auto_probes_total": auto_probes},
        "efficiency": {
            "upgrades_in_window": len(recent_upgrades),
            "verdicts": verdicts,
            "quarantined": len(quar) if isinstance(quar, dict) else 0,
            "optimize_tasks": {"total": opt[0], "done": opt[1]},
            "schedules_with_backoff": {"enabled": backoff_rows[0],
                                       "total_backoff": backoff_rows[1],
                                       "backed_off": backoff_rows[2]},
            "last_audit_ts": k._setting("efficiency_ts"),
        },
        "stagnation": stagnation,
        "merge_audit_graduations": graduations,
    }


def observe_summary(k) -> dict:
    """The default `holon observe` answer: every dimension, one level deep."""
    tick = _tick_view(k)
    notify = _notify_view(k)
    pool = _pool_view(k)
    try:
        from holon.execution import runtime_log
        snap = runtime_log.saturation(k.home)
    except Exception:
        snap = {}
    units = _unit_states()
    try:
        refusals = k.refusal_summary(24)
    except Exception as e:
        refusals = {"error": f"{type(e).__name__}: {e}"}
    evo = _evolution_view(k, days=7)
    svc = units.get("holon.service")
    # state.json is rewritten every supervise pass (~5s) but a tick holds the loop
    # for minutes, so freshness alone is not liveness: the unit state is, with a
    # 15-minute telemetry-freshness floor for daemons systemd does not manage.
    ages = [a for a in (pool.get("state_age_s"), tick.get("completed_age_s"))
            if isinstance(a, (int, float))]
    fresh = bool(ages) and min(ages) < 900
    managed = svc in ("active", "activating", "inactive", "failed", "deactivating")
    daemon_alive = svc in ("active", "activating") or (not managed and fresh)
    return {
        "planes": {
            "daemon": {"state_age_s": pool.get("state_age_s"),
                       "alive": daemon_alive,
                       "units": units},
            "tick": {"completed_ok_at": (tick["tick_state"] or {}).get("completed_ok_at"),
                     "completed_age_s": tick.get("completed_age_s"),
                     "error": (tick["tick_state"] or {}).get("error")},
        },
        "pool": pool,
        "notify": notify,
        "refusals_24h": refusals,
        "evolution_7d": {k2: evo[k2] for k2 in
                         ("auto_heals", "probe_gates", "efficiency",
                          "stagnation", "merge_audit_graduations")},
    }


def observe_runs(k, *, dept: str | None = None, driver: str | None = None,
                 failed_only: bool = False, limit: int = 20,
                 hours: float | None = None) -> list[dict]:
    """Recent runs joined with their telemetry and failure digest."""
    conn = k.wconn
    conds, args = ["1=1"], []
    if dept:
        conds.append("(d.slug=? OR t.dept_id=?)")
        args += [dept, dept]
    if driver:
        conds.append("r.driver=?")
        args.append(driver)
    if failed_only:
        conds.append("r.status IN ('failed','timeout','crashed','abandoned')")
    if hours:
        since = _iso(datetime.fromtimestamp(time.time() - hours * 3600, timezone.utc))
        conds.append("r.started_at>=?")
        args.append(since)
    rows = [dict(r) for r in conn.execute(
        "SELECT r.*, t.stage AS stage, t.lane AS lane, t.task_class AS task_class,"
        " t.title AS title, d.slug AS dept FROM runs r"
        " JOIN tasks t ON t.id=r.task_id"
        " LEFT JOIN departments d ON d.id=t.dept_id"
        f" WHERE {' AND '.join(conds)}"
        " ORDER BY r.started_at DESC, r.rowid DESC LIMIT ?",
        (*args, int(limit)))]
    for r in rows:
        r["telemetry"] = _jload(r.get("telemetry"))
        r["failure_digest"] = _jload(r.get("failure_digest"))
    return rows


# ── human renderers for observe ──────────────────────────────────────────────
def observe_summary_text(data: dict) -> str:
    p = data.get("planes") or {}
    pl = data.get("pool") or {}
    pool = pl.get("pool") or {}
    writer = pl.get("writer") or {}
    dbb = pl.get("db_bytes") or {}
    cont = pl.get("db_contention") or {}
    nt = data.get("notify") or {}
    tick = (p.get("tick") or {})
    units = ((p.get("daemon") or {}).get("units")) or {}
    lines = [
        f"daemon: {'alive' if (p.get('daemon') or {}).get('alive') else 'STALE/DOWN'}"
        f"  (state {(p.get('daemon') or {}).get('state_age_s')}s old)",
        "units:   " + (", ".join(f"{u.split('.')[-2] if u.count('.')>1 else u}={s}"
                                 for u, s in units.items()) or "systemctl unavailable"),
        f"tick:    completed_ok {_fmt_ts(tick.get('completed_ok_at'))}"
        + (f" ({tick.get('completed_age_s')}s ago)" if tick.get("completed_age_s") is not None else "")
        + (f"  ERROR: {str(tick.get('error'))[:90]}" if tick.get("error") else ""),
        f"pool:    {pool.get('active', '?')}/{pool.get('max_workers', '?')} active, "
        f"{pool.get('queued', '?')} queued, {pool.get('timed_out', 0)} timeouts"
        f"  writer q={writer.get('queue_depth', '?')} p95={writer.get('flush_p95_ms', '?')}ms",
        f"db:      work.db {_fmt_bytes(dbb.get('work.db'))} wal {_fmt_bytes(dbb.get('work.db-wal'))}"
        f"  busy={cont.get('busy_events', 0)}",
        f"notify:  seq {nt.get('notify_seq')} of {nt.get('events_top')} (lag {nt.get('lag')})"
        f"  last sent {_fmt_age(nt.get('last_sent_at'))} ago"
        + (f"  FAILING×{nt.get('failing_streak')}" if nt.get("failing_streak") else ""),
    ]
    ref = data.get("refusals_24h") or {}
    if ref.get("top_reasons"):
        top = ", ".join(f"{r['reason'][:48]}×{r['count']}" for r in ref["top_reasons"][:3])
        lines.append(f"refusals 24h: {ref.get('total_refusals', 0)} — {top}")
    evo = data.get("evolution_7d") or {}
    eff = evo.get("efficiency") or {}
    lines.append(
        f"evolution 7d: heals={((evo.get('auto_heals') or {}).get('count', 0))} "
        f"upgrades={eff.get('upgrades_in_window', 0)} "
        f"verdicts={eff.get('verdicts') or {}} "
        f"opt-tasks={((eff.get('optimize_tasks') or {}).get('done', 0))}/"
        f"{((eff.get('optimize_tasks') or {}).get('total', 0))} "
        f"stagnant={len(evo.get('stagnation') or {})}")
    return "\n".join(lines)


def observe_tick_text(data: dict) -> str:
    st = data.get("tick_state") or {}
    lines = [
        f"tick_state: started {_fmt_ts(st.get('started_at'))}"
        + (f" ({data.get('started_age_s')}s ago)" if data.get("started_age_s") is not None else ""),
        f"            completed_ok {_fmt_ts(st.get('completed_ok_at'))}"
        + (f" ({data.get('completed_age_s')}s ago)" if data.get("completed_age_s") is not None else ""),
        f"            duration {st.get('duration_ms', '-')}ms"
        + (f"  error: {st.get('error')}" if st.get("error") else ""),
    ]
    phases = st.get("phases") or {}
    if phases:
        lines.append("phases(ms): " + ", ".join(f"{k}={v}" for k, v in phases.items()))
    loops = st.get("loops") or {}
    if loops:
        # slowest first — the whole point of persisting all ~25 loop timings is that
        # a 500-900 s tick names its owner instead of hiding inside `loops_ms`.
        ordered = sorted(loops.items(), key=lambda kv: -(kv[1] or 0))
        lines.append("loops(ms), slowest first: "
                     + ", ".join(f"{k}={v}" for k, v in ordered))
    doctor_checks = st.get("doctor_checks") or {}
    if doctor_checks:
        # Per-section wall time of the last `doctor.run` — `doctor_ms` says how
        # long, this says which check owned it.
        ordered = sorted(doctor_checks.items(), key=lambda kv: -(kv[1] or 0))
        lines.append("doctor checks(ms), slowest first: "
                     + ", ".join(f"{k}={v}" for k, v in ordered))
    if data.get("last_tick_stamp"):
        lines.append(f".clock/last_tick: {data['last_tick_stamp']} "
                     f"({data.get('last_tick_stamp_age_s')}s ago)")
    recent = data.get("recent_ticks") or []
    if recent:
        lines.append("recent ticks (runtime.jsonl):")
        for r in recent[-15:]:
            loops = r.get("loops") or {}
            slow = sorted(loops.items(), key=lambda kv: -(kv[1] or 0))[:3]
            lines.append(f"  {str(r.get('ts'))[:23]}  ok={r.get('ok')}"
                         + (f" {r.get('duration_ms')}ms" if r.get("duration_ms") is not None else "")
                         + (f"  slow={', '.join(f'{k}:{v}' for k, v in slow)}" if slow else "")
                         + (f"  err={str(r.get('error'))[:90]}" if r.get("error") else ""))
    return "\n".join(lines)


def observe_runs_text(rows: list[dict]) -> str:
    if not rows:
        return "no runs in the window"
    lines = []
    for r in rows:
        t = r.get("telemetry") or {}
        tel = ""
        if t:
            tel = (f"  ctx={t.get('context_chars')}/{t.get('context_budget')}"
                   f" cut={len(t.get('truncated_sections') or [])}"
                   f" kb={t.get('kb_search_hits')}/{t.get('kb_search_calls')}"
                   f" guard={t.get('guard_blocks') or 0}"
                   f" refusals={t.get('policy_refusals') or 0}")
        line = (f"{r['id']}  {str(r.get('started_at'))[:19]}  {r.get('stage') or '-'}"
                f"  {r.get('driver') or '-'}  [{r.get('status')}]"
                f"  tok={r.get('tokens_in')}/{r.get('tokens_out')}"
                f"  dur={r.get('duration_s')}s")
        if r.get("failure_class"):
            line += f"  class={r['failure_class']}"
        lines.append(line + tel)
    return "\n".join(lines)


def observe_notify_text(data: dict) -> str:
    lines = [
        f"notify command: {'configured' if data.get('configured') else 'NONE (silent by contract)'}",
        f"notify_seq {data.get('notify_seq')} of events.seq {data.get('events_top')}"
        f"  lag={data.get('lag')}",
        f"pending for Chair: {data.get('pending_for_chair')}",
        f"last sent: {data.get('last_sent_at') or 'never'}"
        + (f" ({data.get('last_sent_age_h')}h ago)" if data.get("last_sent_age_h") is not None else ""),
        f"last attempt: {((data.get('last_attempt') or {}).get('ts') or '-')}"
        f" -> {((data.get('last_attempt') or {}).get('to_status') or '-')}",
        f"consecutive failures: {data.get('failing_streak')}",
        f"briefing_ts: {data.get('briefing_ts') or '-'}"
        + (f" ({data.get('briefing_ts_age_h')}h ago)" if data.get("briefing_ts_age_h") is not None else ""),
        f"thresholds: {data.get('thresholds')}",
    ]
    return "\n".join(lines)


def observe_pool_text(data: dict) -> str:
    pool = data.get("pool") or {}
    writer = data.get("writer") or {}
    dbb = data.get("db_bytes") or {}
    cont = data.get("db_contention") or {}
    rh = data.get("runtime_last_hour") or {}
    lines = [
        f"state.json age: {data.get('state_age_s')}s",
        f"pool: active {pool.get('active', '?')}/{pool.get('max_workers', '?')}  "
        f"queued {pool.get('queued', '?')}  submitted {pool.get('submitted', '?')}  "
        f"completed {pool.get('completed', '?')}  failed {pool.get('failed', '?')}  "
        f"timed_out {pool.get('timed_out', '?')}  max_active {pool.get('max_active', '?')}",
        f"writer: queue_depth {writer.get('queue_depth', '?')}  processed {writer.get('processed', '?')}"
        f"  errors {writer.get('errors', '?')}  flush p50/p95/max "
        f"{writer.get('flush_p50_ms')}/{writer.get('flush_p95_ms')}/{writer.get('flush_max_ms')}ms",
        f"db: work.db {_fmt_bytes(dbb.get('work.db'))}  wal {_fmt_bytes(dbb.get('work.db-wal'))}"
        f"  shm {_fmt_bytes(dbb.get('work.db-shm'))}",
        f"contention: busy_events {cont.get('busy_events', 0)}  "
        f"max_wait {cont.get('max_wait_ms', 0)}ms  total_wait {cont.get('total_wait_ms', 0)}ms",
        f"runtime last hour: {rh.get('records', 0)} record(s) "
        f"{rh.get('by_kind') or {}}  errors={rh.get('errors', 0)}",
    ]
    le = data.get("log_errors") or {}
    if le.get("total"):
        lines.append(f"log write errors (swallowed, counted): {le}")
    tick = data.get("tick") or {}
    phases = (tick.get("phases") or {})
    if tick.get("completed_ok_at") or phases:
        lines.append(f"tick: completed_ok {_fmt_ts(tick.get('completed_ok_at'))}  "
                     f"duration {tick.get('duration_ms')}ms  phases {phases}")
    return "\n".join(lines)


def observe_evolution_text(data: dict) -> str:
    ah = data.get("auto_heals") or {}
    pg = data.get("probe_gates") or {}
    eff = data.get("efficiency") or {}
    ot = eff.get("optimize_tasks") or {}
    sb = eff.get("schedules_with_backoff") or {}
    stag = data.get("stagnation") or {}
    gm = data.get("merge_audit_graduations") or {}
    lines = [
        f"window: {data.get('window_days')}d",
        f"auto-heals: {ah.get('count', 0)}  by check {ah.get('by_check') or {}}",
        f"gates: {pg.get('by_state') or {}}  probed in window {pg.get('probed_in_window', 0)}"
        f"  auto_probes {pg.get('auto_probes_total', 0)}",
        f"upgrades: {eff.get('upgrades_in_window', 0)}  verdicts {eff.get('verdicts') or {}}"
        f"  quarantined {eff.get('quarantined', 0)}",
        f"efficiency-optimize tasks: {ot.get('done', 0)}/{ot.get('total', 0)} done"
        f"  (last audit {eff.get('last_audit_ts') or '-'})",
        f"schedule backoff: {sb.get('backed_off', 0)}/{sb.get('enabled', 0)} enabled schedules"
        f" backed off (total {sb.get('total_backoff', 0)})",
        f"stagnation findings: {len(stag)}" +
        ("  " + ", ".join(f"{s}(x{s2['streak']}{'!' if s2['escalated'] else ''})"
                         for s, s2 in list(stag.items())[:8]) if stag else ""),
        f"merge-audit graduations: approved {gm.get('approved', 0)}"
        f" rejected {gm.get('rejected', 0)} pending {gm.get('pending', 0)}",
    ]
    return "\n".join(lines)
