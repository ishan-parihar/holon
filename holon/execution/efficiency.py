"""The proactive efficiency audit: healthy automations that waste tokens or over-poll (2026-12-08).

The kernel already evolves reactively — `_playbook_refinements` and `_skill_refinements` open
work when evidence says an artifact is FAILING. Nothing looked at the healthy side: a recurring
operation that succeeds every time while burning twice its baseline tokens, or a schedule that
fires cleanly into zero state delta every five minutes forever. This module is that missing
sensor, run on `[cadence] efficiency_audit_every_h`:

1. **Token outliers** — a recurring schedule whose recent done instances cost more than
   `token_outlier_mult` x its own baseline opens ONE bounded `efficiency-optimize` task per
   cycle (`max_tasks_per_cycle` caps the optimizer's own spend).
2. **Idle backoff** — `idle_runs` consecutive zero-delta instances raise the schedule's
   `backoff` column by `backoff_step` (capped at `backoff_max`); the first instance that writes
   anything resets it to 0. `take_due` does the skipping; every change is a schedule event.
3. **Upgrade guard** — every verified skill/playbook change `apply_skill_changes` lands is
   recorded with its previous contents. Once `upgrade_measure_h` has passed, runs that used the
   artifact are compared before/after: a regression in failure/rework rate, or a token-cost rise
   with no verification gain, reverts the files, re-bumps the playbook version, quarantines the
   artifact against further refinement, and cools down for `quarantine_h`.

Nothing here auto-merges, auto-approves, or touches the Chair's boundaries: optimization is a
proposal through the normal work pipeline, cadence is a bounded column, and a bad upgrade is
undone by the same writer that applied it.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from holon.core.db import write_txn

_UPGRADES_KEY = "eff_upgrades"
_QUAR_KEY = "eff_quarantine"
_BAD_RUN = ("failed", "timeout", "abandoned")


def _iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _parse(ts) -> datetime | None:
    try:
        dt = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _cfg(k) -> dict:
    return k.config.get("efficiency") or {}


def _setting(k, key: str):
    row = k.wconn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return row[0] if row else None


def _put_setting(k, key: str, value) -> None:
    with write_txn(k.wconn):
        k.wconn.execute("INSERT OR REPLACE INTO settings VALUES (?, ?)",
                        (key, json.dumps(value, sort_keys=True)))


def _load_json(k, key: str, default):
    raw = _setting(k, key)
    try:
        got = json.loads(raw) if raw else default
    except (TypeError, ValueError):
        got = default
    return got


# ── recurring-instance readers ─────────────────────────────────────────────────

def _instances(k, template_id: str, limit: int) -> list[dict]:
    """The newest `limit` work instances one recurring template has fired."""
    return [dict(r) for r in k.wconn.execute(
        "SELECT id, status, created_at FROM tasks WHERE stage IS NULL AND requested_by=? "
        "ORDER BY created_at DESC, rowid DESC LIMIT ?", (f"recurring:{template_id}", limit))]


def _instance_tokens(k, work_id: str) -> int:
    """Total tokens every run under this instance burned (0 when it never ran)."""
    row = k.wconn.execute(
        "SELECT COALESCE(SUM(r.tokens_in + r.tokens_out), 0) FROM runs r "
        "JOIN tasks st ON st.id = r.task_id WHERE st.parent_id=? AND st.stage IS NOT NULL",
        (work_id,)).fetchone()
    return int(row[0] or 0)


def _zero_delta(k, work_id: str) -> bool:
    """True when a done instance's execute stage wrote nothing — the no-op wake signature.

    `writes` is the declared/measured write set the execute contract records; an absent or
    empty list means the firing changed no state. An instance with no execute output at all
    (a plan that produced nothing to run) is zero-delta by the same reading.
    """
    ex = k.work.last_execute_output(work_id)
    if not ex:
        return True
    body = ex.get("body") or {}
    return not (body.get("writes") or [])


def _recurring_schedules(k) -> list[dict]:
    return [dict(r) for r in k.wconn.execute(
        "SELECT * FROM schedules WHERE enabled=1 AND kind='recurring' AND event IS NULL "
        "AND cron != '' AND template_id IS NOT NULL ORDER BY created_at")]


# ── 1. token-cost outliers -> bounded optimization tasks ───────────────────────

def _token_outliers(k, cfg: dict, now: datetime, budget: list[int]) -> list[dict]:
    recent_n = max(1, int(cfg.get("token_recent_runs", 3) or 3))
    baseline_n = max(recent_n + 1, int(cfg.get("token_baseline_runs", 12) or 12))
    mult = float(cfg.get("token_outlier_mult", 2.0) or 2.0)
    min_base = max(2, baseline_n // 3)
    out = []
    for s in _recurring_schedules(k):
        if budget[0] <= 0:
            break
        done = [w for w in _instances(k, s["template_id"], baseline_n + recent_n)
                if w["status"] == "done"]
        if len(done) < recent_n + min_base:
            continue
        recent = done[:recent_n]
        baseline = done[recent_n:recent_n + baseline_n]
        rt = [_instance_tokens(k, w["id"]) for w in recent]
        bt = [_instance_tokens(k, w["id"]) for w in baseline]
        if not bt or sum(bt) == 0:
            continue
        rmean, bmean = sum(rt) / len(rt), sum(bt) / len(bt)
        if rmean <= bmean * mult:
            continue
        try:
            plan = k.work.get(s["template_id"])
            parent = k.work.get(plan["parent_id"])
            slug = k._dept_slug(parent.get("dept_id"))
        except Exception:
            slug = None
        title = f"Efficiency: {plan.get('title') or s['id']}"
        # Dedupe on the WORK title, not `_incident_open` — that one only sees task_class
        # 'incident', and this task is 'efficiency-optimize'. Without it every audit cycle
        # would open another copy of the same optimization while the first still runs.
        if getattr(k, "_incident_open_title", None) and k._incident_open_title(title):
            continue
        intent = (
            f"Recurring schedule `{s['id']}` is healthy but expensive: its last {len(recent)} "
            f"completed instances averaged {rmean:.0f} tokens against a baseline of "
            f"{bmean:.0f} ({rmean / bmean:.1f}x, threshold {mult}x).\n\n"
            "Audit the operation's recent runs (`holon task show`, `holon runs`) for the token "
            "driver — an over-long prompt or brief, an unbounded read, a step that re-fetches "
            "what a previous step already produced — and either compact the prompt/skill it "
            "loads or distil the repeatable part into a deterministic script the schedule can "
            "run token-free. Keep the acceptance identical: this is an efficiency change, not "
            "a behaviour change, and the upgrade guard will revert it if verification or cost "
            "regresses.")
        try:
            w = k.work.add_work(title, intent, dept=slug, source="kernel",
                                requested_by="kernel", priority=3,
                                task_class="efficiency-optimize",
                                acceptance="the recurring operation's per-fire token cost trends "
                                           "back toward its baseline with verification unchanged")
        except Exception:
            continue
        budget[0] -= 1
        out.append({"schedule": s["id"], "work": w["id"], "tokens_recent": round(rmean),
                    "tokens_baseline": round(bmean)})
    return out


# ── 2. zero-delta idle detection -> bounded cadence backoff ────────────────────

def _idle_backoffs(k, cfg: dict, now: datetime) -> list[dict]:
    idle_n = max(1, int(cfg.get("idle_runs", 3) or 3))
    step = max(0, int(cfg.get("backoff_step", 1) or 0))
    cap = max(0, int(cfg.get("backoff_max", 12) or 0))
    out = []
    for s in _recurring_schedules(k):
        inst = _instances(k, s["template_id"], idle_n)
        if len(inst) < idle_n:
            continue
        if any(w["status"] != "done" for w in inst):
            continue  # a failure is the breaker's story, not the idle story
        deltas = [_zero_delta(k, w["id"]) for w in inst]
        backoff = int(s.get("backoff") or 0)
        if all(deltas):
            new = min(cap, backoff + step)
            if new > backoff:
                k.schedules.set_backoff(
                    s["id"], new,
                    reason=f"{idle_n} consecutive zero-delta firings; cadence backed off "
                           f"to every {new + 1} window(s)")
                out.append({"schedule": s["id"], "backoff": new, "idle": True})
        elif not deltas[0] and backoff:
            # The NEWEST instance wrote something: real work arrived, cadence is earned back.
            k.schedules.set_backoff(s["id"], 0, reason="real work resumed; cadence restored")
            out.append({"schedule": s["id"], "backoff": 0, "restored": True})
    return out


# ── 3. upgrade record + before/after regression guard ──────────────────────────

def record_upgrade(k, work: dict, slug: str, changes: list[dict], before: dict,
                   versions: dict[str, int] | None = None) -> None:
    """Remember a verified skill/playbook change well enough to judge and revert it later.

    Called from `Kernel.apply_skill_changes` only on the `applied` path. `before` maps each
    written path to its previous text (None = the file did not exist); contents larger than
    `upgrade_content_max` are recorded as unrevertible rather than dropped, so the guard can
    still judge the change and say why it could not undo it.
    """
    cap = int(_cfg(k).get("upgrade_content_max", 32768) or 32768)
    files = []
    for c in changes:
        p = k.skills.instance / f"@{slug}" / c["skill"] / c["file"]
        prev = before.get(p)
        entry = {"skill": c["skill"], "file": c["file"], "why": (c.get("why") or "")[:300]}
        if prev is None:
            entry["prev"] = None
            entry["existed"] = False
        elif len(prev) <= cap:
            entry["prev"] = prev
            entry["existed"] = True
        else:
            entry["prev"] = None
            entry["existed"] = True
            entry["unrevertible"] = True
        files.append(entry)
    upgrades = _load_json(k, _UPGRADES_KEY, [])
    upgrades.append({"at": _iso(datetime.now(timezone.utc)), "work": work["id"], "dept": slug,
                     "files": files, "versions": versions or {}, "judged": False})
    _put_setting(k, _UPGRADES_KEY, upgrades[-100:])


def _quarantined(k, slug: str, name: str) -> bool:
    """Is this artifact inside its post-revert cooldown? Read by the refinement loops."""
    quar = _load_json(k, _QUAR_KEY, {})
    ent = quar.get(f"{slug}/{name}")
    if not ent:
        return False
    until = _parse(ent.get("until"))
    return bool(until and until > datetime.now(timezone.utc))


def _artifact_metrics(k, slug: str, name: str, is_playbook: bool,
                      t0: datetime, t1: datetime) -> dict:
    """Failure/rework rate, token cost and verification rate for runs that used `name`.

    Playbooks attribute through the WORK (`tasks.playbook`/`playbook_version`, execute outputs
    carry `verified`); plain skills attribute through `run_skills` at compile time. Both reduce
    to the same counters so the regression rule reads one shape.
    """
    iso0, iso1 = _iso(t0), _iso(t1)
    runs: list[tuple] = []
    works: list[str] = []
    verified = None
    if is_playbook:
        dept_id = None
        try:
            dept_id = k.org.dept(slug)["id"] if hasattr(k, "org") else None
        except Exception:
            dept_id = None
        q = ("SELECT w.id FROM tasks w WHERE w.stage IS NULL AND w.playbook=? "
             "AND w.created_at>=? AND w.created_at<?")
        args: list = [name, iso0, iso1]
        if dept_id:
            q += " AND w.dept_id=?"
            args.append(dept_id)
        works = [r[0] for r in k.wconn.execute(q + " LIMIT 500", args)]
        if works:
            ph = ",".join("?" * len(works))
            for r in k.wconn.execute(
                    "SELECT r.status, r.attempt, r.tokens_in + r.tokens_out FROM runs r "
                    "JOIN tasks st ON st.id=r.task_id WHERE st.parent_id IN (%s) "
                    "AND st.stage IS NOT NULL" % ph, works):
                runs.append((r[0], r[1], r[2]))
            vd = k.wconn.execute(
                "SELECT count(DISTINCT o.task_id) FROM outputs o JOIN tasks st ON st.id=o.task_id "
                "WHERE st.parent_id IN (%s) AND o.kind='execute' AND o.verified=1" % ph,
                works).fetchone()[0]
            done = k.wconn.execute(
                "SELECT count(*) FROM tasks WHERE id IN (%s) AND status='done'" % ph,
                works).fetchone()[0]
            verified = (vd / done) if done else None
    else:
        for r in k.wconn.execute(
                "SELECT r.status, r.attempt, r.tokens_in + r.tokens_out FROM runs r "
                "JOIN run_skills rs ON rs.run_id = r.id WHERE rs.skill=? "
                "AND r.started_at>=? AND r.started_at<?", (name, iso0, iso1)):
            runs.append((r[0], r[1], r[2]))
    n = len(runs)
    bad = sum(1 for st, att, _ in runs if st in _BAD_RUN or (att or 1) > 1)
    toks = sum(t or 0 for _, _, t in runs)
    return {"runs": n, "bad": bad, "tokens": toks, "verified": verified}


def _rate(m: dict) -> float:
    return (m["bad"] / m["runs"]) if m["runs"] else 0.0


def _judge_upgrade(k, cfg: dict, entry: dict, now: datetime) -> str | None:
    """None while evidence is still gathering; 'kept' | 'reverted' | 'insufficient' after."""
    at = _parse(entry.get("at"))
    if not at:
        return "insufficient"
    measure_h = float(cfg.get("upgrade_measure_h", 24) or 24)
    window_h = float(cfg.get("upgrade_window_h", 72) or 72)
    min_runs = int(cfg.get("upgrade_min_runs", 6) or 6)
    age_h = (now - at).total_seconds() / 3600
    if age_h < measure_h:
        return None
    t0, t1 = at - timedelta(hours=window_h), now
    skills = {f["skill"] for f in entry.get("files", [])}
    after = {name: _zeros() for name in skills}
    before = {name: _zeros() for name in skills}
    pb_names = set(entry.get("versions") or {})
    for name in skills:
        is_pb = name in pb_names or _is_playbook(k, entry.get("dept"), name)
        after[name] = _artifact_metrics(k, entry.get("dept"), name, is_pb, at, t1)
        before[name] = _artifact_metrics(k, entry.get("dept"), name, is_pb, t0, at)
    total_after = sum(m["runs"] for m in after.values())
    if total_after < min_runs:
        return "insufficient" if age_h > measure_h + window_h else None
    slack = float(cfg.get("fail_rate_slack", 0.10) or 0.10)
    cost_mult = float(cfg.get("token_cost_mult", 1.5) or 1.5)
    regressed = []
    for name, a in after.items():
        b = before[name]
        if a["runs"] < min_runs:
            continue
        if _rate(a) > _rate(b) + slack:
            regressed.append(f"{name}: failure/rework {_rate(b):.2f} -> {_rate(a):.2f}")
            continue
        bt = b["tokens"] / b["runs"] if b["runs"] else 0
        at_ = a["tokens"] / a["runs"] if a["runs"] else 0
        gain = (a["verified"] is not None and b["verified"] is not None
                and a["verified"] > b["verified"])
        no_gain = a["verified"] is None or b["verified"] is None or a["verified"] <= b["verified"]
        if bt > 0 and at_ > bt * cost_mult and no_gain:
            regressed.append(f"{name}: tokens/run {bt:.0f} -> {at_:.0f} with no verification gain")
    if not regressed:
        return "kept"
    _revert_upgrade(k, cfg, entry, regressed, now)
    return "reverted"


def _zeros() -> dict:
    return {"runs": 0, "bad": 0, "tokens": 0, "verified": None}


def _is_playbook(k, slug: str | None, name: str) -> bool:
    if not slug:
        return False
    try:
        from holon.capabilities import playbooks
        return playbooks.read(k.skills, slug, name) is not None
    except Exception:
        return False


def _revert_upgrade(k, cfg: dict, entry: dict, regressed: list[str], now: datetime) -> None:
    """Undo a regressed upgrade: restore previous file contents, re-bump, quarantine, cool down."""
    slug, name_keys = entry.get("dept"), set()
    reverted, unrevertible = [], []
    for f in entry.get("files", []):
        name_keys.add(f["skill"])
        p = k.skills.instance / f"@{slug}" / f["skill"] / f["file"]
        if f.get("unrevertible"):
            unrevertible.append(f"{f['skill']}/{f['file']}")
            continue
        try:
            if f.get("existed") and f.get("prev") is not None:
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(f["prev"])
                reverted.append(f"{f['skill']}/{f['file']}")
            elif not f.get("existed"):
                p.unlink(missing_ok=True)
                reverted.append(f"{f['skill']}/{f['file']}")
        except OSError:
            unrevertible.append(f"{f['skill']}/{f['file']}")
    # Playbook versions stay monotonic: bump once past the recorded bad version so the
    # reverted content lands under a NEW number and judgments never mix the two contents.
    from holon.capabilities import playbooks
    for name, ver in (entry.get("versions") or {}).items():
        try:
            pb = playbooks.read(k.skills, slug, name)
            if pb:
                playbooks.bump(k.skills, slug, name, int(ver))
        except Exception:
            pass
    try:
        k.refresh_skill_exports()
    except Exception:
        pass
    quarantine_h = float(cfg.get("quarantine_h", 72) or 72)
    until = _iso(now + timedelta(hours=quarantine_h))
    quar = _load_json(k, _QUAR_KEY, {})
    fires_limit = int((k.config.get("healing") or {}).get("oscillation_fires", 3) or 0)
    for name in name_keys:
        key = f"{slug}/{name}"
        ent = quar.get(key) or {}
        fires = int(ent.get("fires") or 0) + 1
        quar[key] = {"until": until, "fires": fires,
                     "reason": "; ".join(regressed)[:400]}
        if fires_limit and fires >= fires_limit:
            try:
                k._incident(
                    f"Incident: upgrade of {name} keeps regressing",
                    f"The efficiency guard has now reverted `{name}` {fires} time(s): each "
                    f"verified change made its runs worse ({'; '.join(regressed)}). Auto-revert "
                    "is holding, but the artifact itself needs a human or body decision — "
                    "quarantine is in force for "
                    f"{quarantine_h}h per fire.")
            except Exception:
                pass
    _put_setting(k, _QUAR_KEY, quar)
    try:
        k.work._event("skill", f"@{slug}", None, "reverted",
                      f"efficiency guard: {'; '.join(regressed)[:300]}", actor="kernel")
    except Exception:
        pass


def _upgrade_guard(k, cfg: dict, now: datetime) -> list[dict]:
    upgrades = _load_json(k, _UPGRADES_KEY, [])
    if not upgrades:
        return []
    out = []
    changed = False
    for entry in upgrades:
        if entry.get("judged"):
            continue
        verdict = _judge_upgrade(k, cfg, entry, now)
        if verdict is None:
            continue
        entry["judged"] = True
        entry["verdict"] = verdict
        changed = True
        if verdict == "reverted":
            out.append({"upgrade": entry.get("work"), "dept": entry.get("dept"),
                        "verdict": "reverted"})
        elif verdict == "kept":
            out.append({"upgrade": entry.get("work"), "dept": entry.get("dept"),
                        "verdict": "kept"})
    if changed:
        _put_setting(k, _UPGRADES_KEY, upgrades)
    return out


# ── the sweep the heartbeat calls ──────────────────────────────────────────────

def audit(k, *, now: datetime | None = None) -> dict:
    """One efficiency pass. Bounded on every axis: at most `max_tasks_per_cycle` optimization
    tasks, `backoff_max` skipped windows, `quarantine_h` cooldowns, `[-100:]` recorded upgrades.
    """
    now = now or datetime.now(timezone.utc)
    cfg = _cfg(k)
    cap = int(cfg.get("max_tasks_per_cycle", 2) or 2)
    budget = [cap]
    return {"outliers": _token_outliers(k, cfg, now, budget),
            "idle": _idle_backoffs(k, cfg, now),
            "upgrades": _upgrade_guard(k, cfg, now)}


def graduate_sweep(k) -> dict:
    """The `[cadence] graduate_sweep_every_h` pass: scan + queue into merge-audit (never merge)."""
    from holon.execution import graduation
    return graduation.sweep(k)


# ── Unreflective-loop / stagnation sensor (Pillar 4) ────────────────────────────
# A department is STAGNANT when its recurring work keeps firing but produces zero
# artifact-verified progress across consecutive scans — the loop is running, nothing is
# compounding. "Verified progress" is deliberately artifact-level, never prose: a work
# counts only when an execute-stage output carries `verified=1`. Telemetry the drivers
# record (tokens, tool calls) is a secondary signal; the probe here needs none of it, so
# the sensor works even where run telemetry is sparse.

_STAGNATION_WINDOW_D = 7


def _dept_progress(k, dept_id: str, since_iso: str) -> tuple[int, int]:
    """(verified outputs, total execute outputs) for a department inside the window."""
    row = k.wconn.execute(
        "SELECT count(*), coalesce(sum(o.verified=1),0) FROM outputs o "
        "JOIN tasks t ON t.id=o.task_id WHERE t.dept_id=? AND t.stage='execute' "
        "AND o.created_at>=?", (dept_id, since_iso)).fetchone()
    return (int(row[1] or 0), int(row[0] or 0))


def _dept_firings(k, dept_id: str, since_iso: str) -> int:
    """Recurring schedule firings inside the window — the 'still running' half of the signal."""
    return int(k.wconn.execute(
        "SELECT count(*) FROM tasks WHERE dept_id=? AND requested_by LIKE 'recurring:%' "
        "AND created_at>=?", (dept_id, since_iso)).fetchone()[0])


def _dept_declares_objectives(k, dept: dict) -> bool:
    """Whether the department named objectives the kernel can check ([dept.<slug>] objectives)."""
    slug = dept.get("slug") or ""
    objs = ((k.config.get("dept") or {}).get(slug) or {}).get("objectives")
    return bool(objs)


def stagnation_scan(k, *, now: datetime | None = None) -> dict:
    """One sensor pass over `[cadence] stagnation_every_h`.

    Per department with declared objectives: recurring firings in the window with ZERO
    verified outputs is an unreflective loop. Two consecutive stagnant scans escalate:
    a cross-department synthesis work opens (the lesson-distillation task) and a Tier-1
    briefing row queues — one interrupt, deduped by the briefing layer's cooldown.
    Departments without declared objectives are skipped: the kernel does not know what a
    department is FOR, and an unmeasured loop is not evidence of a stuck one.
    """
    from datetime import timedelta
    from holon.execution import briefing
    now = now or datetime.now(timezone.utc)
    since = _iso(now - timedelta(days=_STAGNATION_WINDOW_D))
    out = {"scanned": 0, "stagnant": [], "escalated": []}
    for dept in k.org.depts():
        if dept.get("status") not in (None, "active"):
            continue
        if not _dept_declares_objectives(k, dept):
            continue
        out["scanned"] += 1
        slug = dept.get("slug") or dept["id"]
        verified, total = _dept_progress(k, dept["id"], since)
        firings = _dept_firings(k, dept["id"], since)
        key = f"stagnation:{slug}"
        state = _load_json(k, key, {})
        if firings >= 3 and verified == 0:
            streak = int(state.get("streak") or 0) + 1
            _put_setting(k, key, {"streak": streak, "first_seen": state.get("first_seen") or _iso(now),
                                  "firings": firings, "outputs": total, "verified": verified,
                                  "last_scan": _iso(now)})
            out["stagnant"].append({"dept": slug, "streak": streak, "firings": firings})
            if streak >= 2 and not state.get("escalated"):
                _put_setting(k, key, {**_load_json(k, key, {}), "escalated": True})
                title = (f"{dept.get('name') or slug}: recurring work firing with zero "
                         f"verified progress ({firings} runs, {total} outputs, 0 verified "
                         f"in {_STAGNATION_WINDOW_D}d)")
                try:
                    k.work.add_work(
                        f"Cross-department synthesis: {slug} stagnation",
                        f"Department `{slug}` is in an unreflective loop: {firings} recurring "
                        f"firings and {total} outputs in the last {_STAGNATION_WINDOW_D} days "
                        "produced ZERO artifact-verified results. Distil what failed across "
                        "departments, write the structured lesson into the org knowledge base, "
                        "and recommend the exact strategic adjustment (retire the loop, change "
                        "its lane, or re-scope the objective).",
                        dept=dept["id"], source="kernel", task_class="improvement",
                        requested_by="kernel:stagnation")
                except Exception:
                    pass
                briefing.push_p0(k, key, title,
                                 detail="Unreflective loop detected — synthesis task opened",
                                 command=f"holon work list --dept {slug}")
                out["escalated"].append(slug)
        elif verified > 0 or firings < 3:
            # progress observed (or the loop stopped firing): the streak resets
            if state:
                _put_setting(k, key, {"streak": 0, "verified": verified, "firings": firings,
                                      "last_scan": _iso(now)})
    return out
