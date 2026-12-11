"""Chair digest formatting, structured channel rows, outbound notify/deliver, and aged-approval prompts."""

from __future__ import annotations

import json
import re
import shlex
import shutil
import subprocess
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from holon.core import vocab
from holon.core.db import now, write_txn

# The exec per-argument ceiling is 128 KiB; stay well under it so an inlined
# payload can never be the reason a send dies on `[Errno 7] E2BIG`.
_ARG_SAFE = 96 * 1024
# A digest is a convenience surface, not an archive: cap rows and bytes, and let
# the tail collapse into one honest "N more" row instead of an unbounded payload.
_DIGEST_ROWS_MAX = 2000
_DIGEST_BYTES_MAX = 320 * 1024


def cadence(cron: str | None, per_day_fn=None) -> str:
    """How often an operation fires, in words a reader can act on."""
    if not cron:
        return "on demand (no cron: you fire it)"
    try:
        n = per_day_fn(cron) if per_day_fn else 1
    except Exception:
        return f"on schedule `{cron}`"
    if n <= 1:
        return "once a day"
    if n == 24:
        return "hourly"
    return f"{n} times a day"


def approve_line(k, e, *, per_day_fn=None) -> str:
    """One approval, rendered so the Chair can decide without opening it."""
    name = (e["title"] or "").removeprefix("approve: ").removeprefix("Operation: ")
    parent = k.wconn.execute("SELECT title, intent FROM tasks WHERE id=?", (e["parent_id"],)).fetchone()
    plan = k.work.plan_for_approval(e["id"])
    body = plan["output"].get("body") or {}
    apply = body.get("apply") or {}
    lane = body.get("lane") or "full"
    cls = body.get("classification") or {}
    external_p = cls.get("external_p")
    if external_p is None:
        by_name, _ = k._external_by_name(name, (parent["intent"] if parent else "") or "")
        external_p = 1.0 if by_name else 0.0
    outside = external_p >= float(k.config["lanes"]["external_p_max"])
    parts = [f"approve? operation {name}, {cadence(apply.get('cron'), per_day_fn)}, {lane} lane"]
    if outside:
        parts.append(", reaches outside the organization")
    if apply.get("starts_disabled"):
        parts.append(", starts disabled")
    parts.append(f" (holon plan approve {e['id']})")
    return "".join(parts)


def schedule_name(k, sid: str, *, per_day_fn=None) -> str:
    """A schedule, called by what it does rather than by its id."""
    s = k.wconn.execute(
        "SELECT kind, cron, stage, employee_id, template_id FROM schedules WHERE id=?",
        (sid,),
    ).fetchone()
    if not s:
        return f"the schedule {sid}"
    emp = k.org.employee(s["employee_id"]).get("name") if s["employee_id"] else None
    when = cadence(s["cron"], per_day_fn).split(" (")[0] if s["cron"] else "on demand"
    if s["kind"] == "wake" and emp:
        who = f"{emp}'s {s['stage'] or ''} wake".replace("  ", " ").strip()
    elif emp:
        who = f"{emp}'s {s['stage'] or ''} job".replace("  ", " ").strip()
    else:
        who = (s["template_id"] or "the scheduled job").replace("-", " ")
    return f"{who}, {when}"


def incident_line(wconn, e) -> str:
    """An incident, said once and with a subject."""
    t = wconn.execute("SELECT title, intent, blocked_reason FROM tasks WHERE id=?", (e["id"],)).fetchone()
    title = (t["title"] or "").removeprefix("Incident: ").strip() if t else ""
    subject = title or (e["title"] or "").removeprefix("Incident: ")
    intent = ((t["intent"] if t else "") or "").split("\n")[0].strip()
    out = f"incident: {subject}"
    if intent:
        out += f" — {intent[:220]}"
    out += f" (holon task show {e['id']})"
    return out


# The message kinds the Chair's surfaces must not hide. `question`/`request` ask
# something; `dm`/`proposal` are the organization's mail to its owner — filtering
# to the first two hid every unacked dm and proposal (21 rows measured live).
# Surfacing them cannot loop: `notify` acks this whole set on a successful send,
# so a delivered briefing never re-offers what it already carried.
CHAIR_MESSAGE_KINDS = ("question", "request", "dm", "proposal")

# The verb each kind resolves through, so the digest line names the command that
# actually answers it — `msg reply` for what asks, `msg ack` for what only needs
# acknowledging (the same split `holon/ux/views.py` publishes as resolve_verb).
_MESSAGE_RESOLVE = {"question": "msg reply", "request": "msg reply",
                    "dm": "msg ack", "proposal": "msg ack"}


def incident_cause(title: str) -> str:
    """The cause family of an incident row, from its subject.

    One derivation for every surface that groups incidents — the briefing's
    Tier-1, the UX inbox, batch triage — so a "doctor reports" incident groups
    identically wherever it is read. Kept here (the digest's own module) rather
    than in `holon/ux/` because the kernel's briefing cannot import the façade.
    """
    subj = re.sub(r"^incident:\s*", "", str(title or ""), flags=re.I).strip()
    head = subj.split(":")[0].split("—")[0].strip().lower()
    head = re.sub(r"[^a-z0-9 ]+", " ", head).strip()
    words = [w for w in head.split() if w]
    if words and words[0] in ("the", "a", "an") and len(words) > 1:
        words = words[1:]
    return " ".join(words[:2]) or "unclassified"


def pending_messages(wconn) -> list[str]:
    """Unread mail addressed to the Chair: questions, requests, dms and proposals.

    Each line ends with the resolve verb for its kind, so a surface (or a reader)
    never has to guess whether `msg reply` or `msg ack` is the way out.
    """
    out = []
    marks = ",".join("?" * len(CHAIR_MESSAGE_KINDS))
    for m in wconn.execute(
        f"SELECT id, sender, kind, body FROM messages WHERE to_ref=? AND acked_at IS NULL "
        f"AND kind IN ({marks}) ORDER BY ts",
        (vocab.CHAIR, *CHAIR_MESSAGE_KINDS),
    ).fetchall():
        what = (m["body"] or "").strip().replace("\n", " ")
        verb = _MESSAGE_RESOLVE.get(m["kind"], "msg ack")
        out.append(f"{m['kind']} from {m['sender']}: {what[:160]} (holon {verb} {m['id']})")
    return out


def pending_for_chair(k, since_seq: int, *, per_day_fn=None) -> list[str]:
    lines = []
    for e in k.wconn.execute(
        "SELECT e.seq, e.note, t.id, t.parent_id, t.stage, t.status, t.title, t.task_class, t.approver, t.blocked_reason "
        "FROM events e JOIN tasks t ON t.id=e.entity_id WHERE e.entity='task' AND e.seq>? ORDER BY e.seq",
        (since_seq,),
    ).fetchall():
        if e["stage"] == "approve" and e["status"] == "ready" and e["approver"] == vocab.CHAIR:
            lines.append(approve_line(k, e, per_day_fn=per_day_fn))
        elif e["stage"] is None and e["status"] == "needs_input":
            lines.append(f"question on {e['title']}: {(e['blocked_reason'] or '')[:200]} (holon task show {e['id']})")
        elif e["stage"] is None and e["status"] == "failed":
            lines.append(f"failed: {e['title']} (holon task show {e['id']})")
        elif e["stage"] is None and e["status"] == "open" and e["task_class"] == "incident":
            lines.append(incident_line(k.wconn, e))
        elif e["stage"] is None and (e["note"] or "").startswith("lane breach"):
            lines.append(f"{e['note'][:200]} on {e['title']} (holon task show {e['id']})")
    down = k.wconn.execute(
        "SELECT note FROM events WHERE entity='classifier' AND to_status='failed' AND seq>? "
        "ORDER BY seq DESC LIMIT 1",
        (since_seq,),
    ).fetchone()
    if down:
        lines.append(f"{down[0][:240]}; results go to verifiers meanwhile")
    n = k.wconn.execute(
        "SELECT count(*) FROM audit_samples WHERE verdict IS NULL AND sampled_at>?",
        (k._setting("notify_ts") or "",),
    ).fetchone()[0]
    if n:
        lines.append(f"{n} delegated approvals sampled for your review (holon audit samples)")
    lines.extend(pending_messages(k.wconn))
    return list(dict.fromkeys(lines))


def digest_rows(k, since_seq: int, *, per_day_fn=None) -> list[dict]:
    """Structured rows derived from `pending_for_chair`, aligned with `vocab.DIGEST_KINDS`."""
    assert set(vocab.DIGEST_VERBS) == set(vocab.DIGEST_KINDS), "every digest kind needs a verb a surface can call"
    rows = []
    for line in k.pending_for_chair(since_seq):
        row = {"text": line, "id": None, "kind": vocab.DIGEST_NOTICE, "action": None}
        assert row["kind"] in vocab.DIGEST_KINDS
        m = re.search(r"\((?:holon )?([a-zA-Z][a-zA-Z ]+?) ([a-zA-Z][a-zA-Z0-9_]{5,})\)$", line.strip())
        if m:
            row["id"] = m.group(2)
            row["action"] = " ".join(x for x in (m.group(1).strip(), m.group(2)) if x)
            if line.startswith("approve?"):
                row["kind"] = "decision"
            elif line.startswith("question on") or re.match(
                    r"^(question|request|dm|proposal) from ", line):
                row["kind"] = "question"
            elif line.startswith("sampled"):
                row["kind"] = "notice"
            else:
                row["kind"] = "incident"
        elif line.startswith("approve?"):
            row["kind"] = "decision"
        elif line.startswith("sampled"):
            row["kind"] = "notice"
        elif line.startswith("question on") or re.match(
                r"^(question|request|dm|proposal) from ", line):
            row["kind"] = "question"
        elif line.startswith(("incident:", "lane breach")):
            row["kind"] = "incident"
        assert row["kind"] in vocab.DIGEST_KINDS
        rows.append(row)
    return _cap_digest_rows(rows)


def _cap_digest_rows(rows: list[dict]) -> list[dict]:
    """Bound the structured digest so one heartbeat can never emit an unbounded payload.

    Rows past the caps collapse into a single `notice` row that says how many were
    left out — the Chair sees the shape of the backlog, and `holon digest`/`task show`
    remain the complete record. The byte budget is verified against the real
    serialization, not an estimate.
    """
    if (len(rows) <= _DIGEST_ROWS_MAX
            and len(json.dumps(rows, default=str)) <= _DIGEST_BYTES_MAX):
        return rows
    marker = {"text": "… digest truncated — the rest is on `holon digest`",
              "id": None, "kind": vocab.DIGEST_NOTICE, "action": None}
    budget = _DIGEST_BYTES_MAX - len(json.dumps([marker], default=str)) - 64
    # Estimate the fitting prefix from a sample, then verify — one serialization per
    # shrink step, never one per row.
    sample = rows[:64] or rows
    per_row = max(1, len(json.dumps(sample, default=str)) // max(1, len(sample)))
    keep = min(len(rows), _DIGEST_ROWS_MAX - 1, max(0, budget // per_row))
    while keep > 0 and len(json.dumps(rows[:keep] + [marker], default=str)) > _DIGEST_BYTES_MAX:
        keep = keep * 3 // 4
    dropped = len(rows) - keep
    out = list(rows[:keep])
    out.append({**marker, "text": f"… {dropped} more item(s) not shown — `holon digest` has them"})
    return out


def _render_command(command: str, payloads: dict[str, tuple[str, str]],
                    stdin_obj=None) -> tuple[str, str | None, str | None]:
    """Substitute `{placeholders}` without ever putting a large payload on the command line.

    `payloads` maps a placeholder (`{message}`, `{digest_json}`) to
    ``(text, filename)``. Text that fits the exec argument budget is inlined exactly as
    before; anything larger is written to a temp file and the placeholder becomes an
    `@/path/to/file` argument — the `@` convention a receiver (the Telegram adapter, a
    test double) resolves by reading the file. `{stdin}` anywhere in the command
    switches delivery to a JSON envelope piped to the child's stdin.

    Returns ``(command, stdin_text, tmpdir)``; the caller removes `tmpdir` when done.
    """
    tmpdir = None
    stdin_text = None
    if "{stdin}" in command:
        command = command.replace("{stdin}", " ")
        stdin_text = json.dumps(stdin_obj if stdin_obj is not None else {}, default=str)
    for token, (text, name) in payloads.items():
        if token not in command:
            continue
        if len(text.encode("utf-8", "replace")) <= _ARG_SAFE:
            command = command.replace(token, shlex.quote(text))
            continue
        if tmpdir is None:
            tmpdir = tempfile.mkdtemp(prefix="holon-notify-")
        path = Path(tmpdir) / name
        path.write_text(text, encoding="utf-8")
        # `@` + a quoted path: the shell hands the receiver one word, `@/tmp/...`.
        command = command.replace(token, "@" + shlex.quote(str(path)))
    return command, stdin_text, tmpdir


def notify(k, *, run_fn=subprocess.run) -> dict | None:
    """Run `[notify]` command with `{message}` and `{digest_json}` once per heartbeat when items exist.

    Two-tier synthesized briefings (Pillar 3): Tier-1 critical interrupts send immediately;
    everything else batches into ONE executive digest on `[notify] briefing_every_h`. The
    `notify_seq` cursor advances only on a successful send, so a frozen pre-upgrade cursor
    produces a single synthesized baseline briefing — never a replay of the backlog.
    """
    from holon.execution import briefing
    command = (k.config.get("notify") or {}).get("command")
    if not command:
        return None
    last = int(k._setting("notify_seq") or 0)
    top = k.wconn.execute("SELECT coalesce(max(seq), 0) FROM events").fetchone()[0]
    lines = k.pending_for_chair(last)
    p0 = briefing.tier1(k)
    tier2_due = briefing.due(k)
    with write_txn(k.wconn):
        k.wconn.execute("INSERT OR REPLACE INTO settings VALUES ('notify_ts', ?)", (now(),))
    if not lines and not p0:
        with write_txn(k.wconn):
            k.wconn.execute("INSERT OR REPLACE INTO settings VALUES ('notify_seq', ?)", (str(top),))
        return None
    if not p0 and not tier2_due:
        # Nothing critical and the digest is not owed: hold the cursor. The items accumulate
        # into the next synthesized briefing instead of paging the Chair per heartbeat.
        return {"items": len(lines), "sent": False, "held": "briefing cadence"}
    message = briefing.synthesize(k, lines, p0)
    dropped = (k.config.get("notify") or {}).get("dropped_marker")
    rows = k.digest_rows(last)
    cmd, stdin_text, tmpdir = _render_command(
        command,
        {"{message}": (message, "message.txt"),
         "{digest_json}": (json.dumps(rows, default=str), "digest.json")},
        stdin_obj={"message": message, "digest": rows},
    )
    try:
        kwargs = {"shell": True, "capture_output": True, "text": True, "timeout": 60}
        if stdin_text is not None:
            kwargs["input"] = stdin_text
        p = run_fn(cmd, **kwargs)
        overlap = (p.stderr or "") + (p.stdout or "")
        ok, detail = p.returncode == 0 and not (dropped and dropped in overlap), overlap[-300:]
    except (OSError, subprocess.TimeoutExpired) as e:
        ok, detail = False, str(e)
    finally:
        if tmpdir:
            shutil.rmtree(tmpdir, ignore_errors=True)
    ack = []
    with write_txn(k.wconn):
        if ok:
            k.wconn.execute("INSERT OR REPLACE INTO settings VALUES ('notify_seq', ?)", (str(top),))
            if lines or tier2_due:
                briefing.mark_sent(k)
            marks = ",".join("?" * len(CHAIR_MESSAGE_KINDS))
            ack = [
                m[0]
                for m in k.wconn.execute(
                    f"SELECT id FROM messages WHERE to_ref=? AND acked_at IS NULL "
                    f"AND kind IN ({marks})",
                    (vocab.CHAIR, *CHAIR_MESSAGE_KINDS),
                ).fetchall()
            ]
        k.work._event(
            "notify",
            "chair",
            None,
            "sent" if ok else "failed",
            f"{len(lines)} items" + ("" if ok else f": {detail}"),
            actor="kernel",
        )
    if ack:
        k.work.ack(ack)
    return {"items": len(lines), "sent": ok}


def deliver(k, *, run_fn=subprocess.run) -> list[str]:
    """Send outputs for `deliver`-enabled recurring operations through `[notify]`."""
    command = (k.config.get("notify") or {}).get("command")
    if not command:
        return []
    since = (datetime.now(timezone.utc) - timedelta(days=2)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    out = []
    for w in k.wconn.execute(
        "SELECT * FROM tasks WHERE stage IS NULL AND status IN ('done','failed') AND requested_by LIKE "
        "'recurring:%' AND updated_at>? AND id NOT IN (SELECT entity_id FROM events WHERE entity='delivery' "
        "AND to_status='sent') ORDER BY updated_at",
        (since,),
    ).fetchall():
        body = (k.work.output(w["requested_by"][10:]) or {"body": {}})["body"]
        if not body.get("deliver"):
            continue
        ex = k.work.last_execute_output(w["id"]) or {}
        text = f"{w['title']} [{w['status']}]\n{ex.get('summary') or ''}\n\n{(ex.get('documentation') or '')[:3000]}"
        cmd, stdin_text, tmpdir = _render_command(command, {"{message}": (text, "message.txt")},
                                                  stdin_obj={"message": text})
        try:
            kwargs = {"shell": True, "capture_output": True, "text": True, "timeout": 60}
            if stdin_text is not None:
                kwargs["input"] = stdin_text
            p = run_fn(cmd, **kwargs)
            ok = p.returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            ok = False
        finally:
            if tmpdir:
                shutil.rmtree(tmpdir, ignore_errors=True)
        with write_txn(k.wconn):
            k.work._event("delivery", w["id"], None, "sent" if ok else "failed", None, actor="kernel")
        if ok:
            out.append(w["id"])
    return out


def aged_approvals(k) -> list[dict]:
    """Escalate approvals waiting past `healing.approval_stale_hours` to `needs_input`."""
    hours = int((k.config.get("healing") or {}).get("approval_stale_hours", 6) or 6)
    rows = [
        dict(r)
        for r in k.wconn.execute(
            "SELECT a.id AS appr, w.id AS work, w.status AS wstatus, a.approver, a.grade, "
            "       w.requested_by, a.created_at, w.title "
            "FROM tasks a JOIN tasks w ON w.id=a.parent_id "
            "WHERE a.stage='approve' AND a.status='ready' AND a.created_at < "
            "      strftime('%Y-%m-%dT%H:%M:%SZ', 'now', ?)",
            (f"-{hours} hours",),
        )
    ]
    asked = []
    for r in rows:
        if r["wstatus"] in ("done", "cancelled", "needs_input"):
            continue
        k.work._set(
            r["work"],
            "needs_input",
            f"an approval has waited {hours}h+ for {r['approver']}",
            "kernel",
            blocked_reason=(
                f"an approval has waited {hours}h+ for {r['approver']} "
                f"(G{r['grade']}, raised by {r['requested_by'] or 'nobody'}); "
                f"nobody approves their own plan, so this reaches {r['approver']} "
                f"by rule and no autonomous path can finish it"
            ),
        )
        asked.append({"approval": r["appr"], "work": r["work"], "approver": r["approver"], "grade": r["grade"]})
    return asked


def expire_stale_approvals(k, older_than_hours: float, *, dry_run: bool = False) -> dict:
    """Expire DELEGATED approvals that have waited past `older_than_hours`.

    `aged_approvals` escalates a stale approval's WORK to `needs_input`; the approval row
    itself stays `ready` forever — the rot `graph.approval_stale` keeps reporting and
    `plan queue` keeps listing. This sweep retires the row: the approve stage is cancelled
    with an explicit reason (the hash-chained event and `decision_note`, never a silent
    delete) and a work that is not already terminal or `needs_input` is moved there, where
    the Chair's `answer`/`replan` gives it a fresh plan stage.

    STRICTLY DELEGATED: only approvals routed to an employee (`emp:`) are eligible, and
    only while `ready` — a `claimed` approval has a body on it. An approval waiting on the
    Chair is NEVER expired: `awaiting_chair` is the Chair's own queue, and ageing there is
    a fact to report, not rot to clear.
    """
    hours = float(older_than_hours)
    if hours <= 0:
        raise ValueError("older_than_hours must be positive")
    rows = [
        dict(r)
        for r in k.wconn.execute(
            "SELECT a.id AS appr, a.approver, a.grade, a.created_at, w.id AS work, w.status AS wstatus, "
            "       w.title FROM tasks a JOIN tasks w ON w.id=a.parent_id "
            "WHERE a.stage='approve' AND a.status='ready' AND a.approver LIKE 'emp:%' AND a.created_at < "
            "      strftime('%Y-%m-%dT%H:%M:%SZ', 'now', ?)",
            (f"-{hours} hours",),
        )
    ]
    terminal = set(vocab.TERMINAL)
    out = {"older_than_hours": hours, "dry_run": dry_run, "expired": [], "candidates": rows}
    if dry_run:
        return out
    for r in rows:
        reason = (f"expired: a delegated approval waited {hours:g}h+ for {r['approver']} "
                  f"(G{r['grade']}); the seat never decided, so the plan returns to needs_input")
        with write_txn(k.wconn):
            k.work._set(r["appr"], "cancelled", reason, "kernel",
                        decided_by="kernel", decided_at=now(), decision_note=reason)
            if r["wstatus"] not in terminal and r["wstatus"] != "needs_input":
                k.work._set(r["work"], "needs_input", reason, "kernel", blocked_reason=reason)
        out["expired"].append({"approval": r["appr"], "work": r["work"],
                               "approver": r["approver"], "grade": r["grade"]})
    return out
