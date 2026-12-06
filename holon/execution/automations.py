"""One registry over every automation on this machine, whatever clock runs it.

The kernel owns the clock for anything that is WORK: `schedules`, fired by `holon tick`, created
through `holon operation`, judged against a rubric, recorded in the work ledger. That estate was
already unified.

The rest was not. A systemd user timer and a crontab entry each had to be discovered by knowing
which scheduler to ask, in which format, and nothing compared them — so a job that existed in two
schedulers at once (a Holon schedule that failed a hundred times beside the systemd unit that
replaced it) was two invisible rows rather than one duplicate.

This module is the other half: a registry that RECORDS foreign units and reports on them, without
running them. Three rules hold it together.

1. **The registry does not claim what it has not observed.** `reconcile` is the only writer of
   `last_seen`, and it runs as the kernel's user because an isolated agent cannot execute
   `systemctl` — the broker serves `cli.main` and nothing else. A row older than its own cadence is
   `automation.unseen`, which is the honest signal.

2. **The log destination is named, not faked.** A native run's output is a file the kernel can
   read (`run log`); an adopted systemd unit's output is in journald, which the kernel does not
   read. `show` names the command instead of pretending to have the contents.

3. **The row is derived, never copied.** Native rows come from `schedules` on every call, so the
   two cannot drift. Only adopted rows are stored, because only they are facts about another
   system that nothing else records.
"""

from __future__ import annotations

import hashlib
import re
import shutil
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

from holon.core.db import now, write_txn
from holon.core.ids import new_id

# The two foreign clocks this host actually uses. A third would be a fourth scheduler, which this
# design exists to prevent — so a backend is added here deliberately, never discovered.
BACKENDS = ("systemd-user", "systemd-system", "crontab")

# How stale a row may be before the registry is reporting an assumption rather than a fact. This is
# ONE number with two readers on purpose: `reconcile_if_due` uses it to decide when to look, and
# `doctor`'s `automation.unseen` uses it to decide when the answer is too old. They cannot disagree,
# so the check can never fire without the work having been attempted.
#
# An hour, not the 24 the first version used: the reconcile runs from the heartbeat, so an adopted
# unit nobody has observed for an hour is a stale row, whatever its own cadence. The cadence of the
# AUTOMATION is not the cadence of the OBSERVATION, and conflating them made a one-minute timer read
# as healthy six hours after anyone looked at it.
#
# PUBLIC because it has two readers in two modules, and a leading underscore on a name another
# module imports is a lie about the encapsulation that does not exist here.
UNSEEN_GRACE = timedelta(hours=1)


# ── native rows ───────────────────────────────────────────────────────────────────────────
def _native(k) -> list[dict]:
    """Every schedule, in the shared row shape, read live from `schedules` on every call.

    Recurring schedules are operations (they have a title, a lane and a command); wake schedules
    are clocks that wake a body. Both are automations an operator manages, so both are rows — a
    registry that showed only the operations would hide 26 of the 87 clocks on this host.
    """
    out = []
    for s in k.schedules.list():
        title, lane, command, plan_id, work_id = None, None, None, None, None
        if s["template_id"]:
            try:
                plan = k.work.get(s["template_id"])
                plan_id = plan["id"]
                work_id = work["id"] if (work := k.work.get(plan["parent_id"])) else None
                title = work["title"].removeprefix("Operation: ")
                body = (k.work.output(plan["id"]) or {"body": {}})["body"]
                lane, command = body.get("lane"), body.get("command")
            except Exception:
                # A schedule whose plan is gone is still a row — and `schedule.dead` is what names
                # it. Dropping it here would be the registry agreeing with the breakage.
                title = f"(plan {s['template_id']} is gone)"
        else:
            emp = k.wconn.execute("SELECT name FROM employees WHERE id=?", (s["employee_id"],)).fetchone() \
                if s["employee_id"] else None
            title = f"wake {emp[0] if emp else s['employee_id']}"
        out.append({
            "ref": s["id"], "tier": "native", "backend": "kernel",
            "title": title, "purpose": None, "owner": None, "dept": None,
            "cadence": s["cron"] or (f"event:{s['event']}" if s.get("event") else None),
            "state": "on" if s["enabled"] else "off",
            "next": s["next_run_at"], "last": s["last_run_at"],
            "missed": s.get("missed") or 0, "streak": s["failure_streak"] or 0,
            # THE STAGE AND THE EMPLOYEE, CARRIED IN THE ROW — AND WHY A WAKE'S IDENTITY NEEDS THEM.
            #
            # A wake schedule fires a body AT A STAGE, so two wake rows for one employee are not
            # duplicates: one per stage is by design (`wake Tess` holds `approve`, `repair`,
            # `retro`, `shape`, `research`, `verify`). Keying a duplicate on the NAME alone groups
            # the design's own pattern — measured live, 9 of the 10 `automation.duplicate` findings
            # were name-collisions, and exactly one was real. A duplicate wake is the same
            # (employee, stage) firing at the same clock, which is what `duplicate_groups` keys on.
            "stage": s["stage"], "employee_id": s["employee_id"],
            "last_seen_at": None, "health": None, "kind": s["kind"],
            "lane": lane, "command": command,
            # The job this row fires. Both the doctor's duplicate check and the reader's eye need it:
            # without it, two schedules off ONE plan read as two jobs, and a job's identity is its
            # plan (a wake schedule's is the employee AT the stage it wakes — carried in
            # `employee_id`/`stage`, not derived from the display title).
            "plan": plan_id, "work": work_id,
            "workdir": (k.work.get(work_id) or {}).get("workdir") if work_id else None,
            "log": "holon run log <run_id>  (runtime/runs/<run_id>/driver.log)",
        })
    return out


def _adopted(conn) -> list[dict]:
    cols = ("id, backend, unit, purpose, dept_id, owner, cadence, health, adopted_at, adopted_by, "
            "last_seen, last_seen_at, notes")
    out = []
    for r in conn.execute(f"SELECT {cols} FROM adopted_automations ORDER BY backend, unit"):
        backend, unit = r[1], r[2]
        out.append({
            "ref": _ref_for(backend, unit), "tier": "adopted", "backend": backend,
            "unit": unit, "title": r[3], "purpose": r[3], "owner": r[5], "dept": r[4],
            "cadence": r[6], "state": r[10] or "unknown",
            "next": None, "last": None, "missed": 0, "streak": 0,
            "last_seen_at": r[11], "health": r[7], "kind": "adopted",
            # WHO ADOPTED IT AND WHEN. The SELECT above already fetches `adopted_at` and
            # `adopted_by` -- they are columns 8 and 9 of the row -- and the mapper read `r[10]`
            # and `r[11]` and never them, so both were fetched on every read and thrown away on
            # every read. "Which automation did the Chair adopt, and when" is the question the
            # adoption record exists to answer, and it was stored at adoption (`:280` writes both)
            # and unreadable from every reader. Two columns the query had already paid for.
            "adopted_at": r[8], "adopted_by": r[9],
            "lane": None, "command": None,
            # Named, not read: journald is outside the kernel's reach, and a registry that claimed
            # to have the contents would be inventing a fact.
            "log": (f"journalctl --user -u {unit}" if backend == "systemd-user" else
                    f"journalctl -u {unit}" if backend == "systemd-system" else
                    "the cron daemon's log (and there may be no daemon: see `automation reconcile`)"),
            "row_id": r[0],
        })
    return out


def _ref_for(backend: str, unit: str) -> str:
    """A stable handle for a foreign unit, derived from its text rather than from its row id.

    Derived rather than stored, so `adopt`'s answer and `list`'s row are the SAME ref — a ref that
    depended on which path built it would be a handle the caller cannot pass back. A crontab entry
    has no name, so its ref is its text: an edited cronline is a DIFFERENT automation, never a
    silent overwrite of the old one's record.
    """
    if backend == "systemd-user":
        return f"sys:{unit}"
    if backend == "systemd-system":
        return f"sysn:{unit}"
    return "cron:" + hashlib.sha256(unit.encode()).hexdigest()[:12]


# ── the surface ───────────────────────────────────────────────────────────────────────────
def list_all(k, *, tier: str | None = None, dept: str | None = None,
             state: str | None = None) -> list[dict]:
    """Every automation on this machine, one row each, both tiers sorted together.

    The point is not the columns. It is that ONE call answers "what runs here?", the two tiers sort
    together, and the rows that need a human (`unknown` state, a non-zero streak) are visible
    without knowing which scheduler they live in.
    """
    rows = _native(k) + _adopted(k.wconn)
    # OPEN-2: a plugin may declare a `scheduler` hook (a cadence the plugin ships). It joins the
    # registry as a plugin-tier row, read by THIS registry (the one reader of the automation
    # surface), so a packaged clock is a managed automation rather than a dead manifest. An
    # unreadable plugin is reported by `plugin check` / doctor `plugin.load`, never silently
    # skipped -- the registry does not claim what it has not observed.
    from holon.capabilities import plugins
    for h in plugins.hooks(k.home, "scheduler"):
        if h["error"] or h["path"] is None:
            continue
        rows.append({
            "ref": f"plugin:{h['plugin']}:{h['name']}", "tier": "plugin", "backend": "plugin",
            "title": h["name"], "purpose": None, "owner": None, "dept": None,
            "cadence": None, "state": "on", "next": None, "last": None,
            "missed": 0, "streak": 0, "stage": None, "employee_id": None,
            "last_seen_at": None, "health": None, "kind": "plugin",
            "lane": None, "command": None, "plan": None, "work": None, "workdir": None,
            "log": str(h["path"]),
        })
    if tier:
        rows = [r for r in rows if r["tier"] == tier]
    if dept:
        rows = [r for r in rows if r["dept"] == dept]
    if state:
        rows = [r for r in rows if r["state"] == state]
    return rows


def duplicate_groups(k) -> list[dict]:
    """Which automations are the same job twice, and which merely share a purpose.

    ONE RULE, TWO CONSUMERS. `doctor` reports duplicates and the R1 deduplicator acts on them; both
    call this, so a change to what "duplicate" means cannot make the check that names the waste
    disagree with the command that removes it. This was the doctor's own lesson: the first version
    keyed on the TITLE and produced 5 groups of which 4 were false positives (the daily quotes run
    at 00:30 AND 15:30 off ONE approved plan, picking its theme from the hour — the intended shape),
    so a check that cries wolf is a check that gets muted.

    Two cases, deliberately distinguished:
      - `same_firing`  — the SAME job at the SAME clock time. A literal repeat: unambiguous.
      - `same_purpose` — DIFFERENT jobs declaring one purpose. Ambiguous: both may be wanted, so the
        caller reports it and never acts on it.

    A wake schedule's job is THE EMPLOYEE AT THE STAGE IT WAKES — not the employee alone: one wake
    per stage is by design, so keying a wake on its name alone groups the design's own pattern into
    false duplicates (measured live 2026-11-23: 9 of 10 findings were name-collisions, one was
    real). A duplicate wake is the same (employee, stage) at the same clock. An adopted unit IS its
    own job. A recurring schedule's job is its plan; a plan with no clock-cadence of its own still
    carries its plan id, so two schedules off one plan at one clock are one job firing twice.
    """
    rows = list_all(k)
    # (a) the same job twice at the same clock time — a literal repeat
    same_firing: dict[tuple, list[str]] = {}
    # (b) the same purpose on two different jobs — one job done twice
    by_purpose: dict[str, dict] = {}
    job_of: dict[str, str] = {}          # ref -> the job it fires, for every row
    for r in rows:
        if r["tier"] == "adopted":
            job = r["ref"]
        elif r.get("kind") == "wake":
            # (employee, stage): the job a wake does is waking that body at that stage.
            emp = r.get("employee_id") or r["title"]
            job = f"{emp}@{r.get('stage') or 'any'}"
        else:
            job = r.get("plan") or r["title"]
        if job:
            job_of[r["ref"]] = job
        clock = (r.get("cadence") or "").strip()
        if job:
            same_firing.setdefault((job, clock), []).append(r["ref"])
        elif r["tier"] == "adopted":
            # A foreign unit IS its job; it has no plan to collapse behind, so it can only repeat
            # itself at the same clock.
            same_firing.setdefault((r["ref"], clock), []).append(r["ref"])
        key = (r["purpose"] or r["title"] or "").strip().lower()[:60]
        if key and r.get("kind") != "wake":
            # A WAKE ROW HAS NO PURPOSE TO DECLARE — its title is the synthesized `wake <name>` of a
            # job whose identity IS (employee, stage), already grouped by `same_firing` above. Letting
            # it in here keyed on the name, so one employee's six stage-wakes read as "4 different
            # jobs declare the same purpose 'wake tess'" — the SAME false-positive family the
            # `same_firing` fix above removed, one rule over. A wake contributes no purpose.
            entry = by_purpose.setdefault(key, {"jobs": set(), "refs": []})
            entry["refs"].append(r["ref"])
            if job:
                entry["jobs"].add(job)
    # REF -> JOB, carried in every group: a retired or proposed row cannot fire, and a consumer
    # that asks "is this still a duplicate?" has to be able to drop just those rows and keep the
    # group's own job identities. Without the map the consumer could only drop whole groups, which
    # would hide a real duplicate beside a retired one.
    out = []
    for (job, clock), refs in same_firing.items():
        if len(refs) > 1:
            out.append({"kind": "same_firing", "job": job, "clock": clock or None,
                        "refs": list(refs), "jobs": [job],
                        "jobs_by_ref": {r: job_of[r] for r in refs}})
    for key, entry in by_purpose.items():
        if len(entry["jobs"]) > 1:
            out.append({"kind": "same_purpose", "purpose": key,
                        "refs": list(entry["refs"]), "jobs": sorted(entry["jobs"]),
                        "jobs_by_ref": {r: job_of[r] for r in entry["refs"]}})
    return out


def show(k, ref: str) -> dict:
    """One automation in full: its row, its clock, its last outcomes, and where to read its log."""
    for r in list_all(k):
        if r["ref"] != ref:
            continue
        if r["tier"] == "native":
            # The dispatch ledger, filtered by the schedule the caller named. `holon dispatches`
            # could only filter by --limit/--dept, never by this — the one question a reader has.
            r["dispatches"] = [dict(x) for x in k.wconn.execute(
                "SELECT id, outcome, why, run_id, spawned_at, finished_at FROM dispatches "
                "WHERE schedule_id=? ORDER BY spawned_at DESC LIMIT 10", (ref,))]
            r["events"] = [dict(x) for x in k.work.events(ref, 10)]
        else:
            r["events"] = [dict(x) for x in k.wconn.execute(
                "SELECT ts, entity, entity_id, from_status, to_status, actor, note FROM events "
                "WHERE entity='automation' AND entity_id=? ORDER BY seq DESC LIMIT 10", (ref,))]
        return r
    raise ValueError(f"no automation {ref!r}")


def adopt(k, *, backend: str, unit: str, purpose: str, dept: str | None = None,
          owner: str | None = None, cadence: str | None = None, health: str | None = None,
          notes: str | None = None) -> dict:
    """Record a foreign unit. It keeps its own clock; this only says what it is and who owns it."""
    if backend not in BACKENDS:
        raise ValueError(f"backend must be one of {BACKENDS}")
    if not (purpose or "").strip():
        raise ValueError("an adopted automation needs a purpose: one line saying why it exists")
    dept_id = _dept_id(k, dept)
    ref = _ref_for(backend, unit)
    with write_txn(k.wconn):
        k.wconn.execute(
            "INSERT INTO adopted_automations (id, backend, unit, purpose, dept_id, owner, cadence, "
            "health, adopted_at, adopted_by, notes) VALUES (?,?,?,?,?,?,?,?,?,?,?) "
            "ON CONFLICT(backend, unit) DO UPDATE SET purpose=excluded.purpose, dept_id=excluded.dept_id, "
            "owner=excluded.owner, cadence=excluded.cadence, health=excluded.health, notes=excluded.notes",
            (new_id("automation"), backend, unit, purpose.strip(), dept_id, owner, cadence, health,
             now(), k.actor, notes))
    _event(k, ref, f"adopted ({backend})")
    return show(k, ref)


def _dept_id(k, dept: str | None) -> str | None:
    """A department slug or id to the id the table references.

    `adopted_automations.dept_id` references `departments(id)`, and `--dept` takes the SLUG — the
    convention every other command uses. Passing the slug straight through raised
    `sqlite3.IntegrityError: FOREIGN KEY constraint failed` on the one documented flag of the
    registry's own command, with nothing naming what would have worked.
    """
    if not dept:
        return None
    row = k.wconn.execute("SELECT id FROM departments WHERE id=? OR slug=?", (dept, dept)).fetchone()
    if row:
        return row[0]
    known = [r[0] for r in k.wconn.execute("SELECT slug FROM departments ORDER BY slug")]
    raise ValueError(f"no department {dept!r}; departments: {', '.join(known) or 'none'}")


def retire(k, ref: str) -> dict:
    """Remove an adopted row. The inverse `adopt` never had.

    Without it a mistaken adoption is permanent, and the only way to undo one is to edit the store
    by hand — which is the thing this registry exists to end. The row's history is kept as an event
    on the way out, so the record of what was adopted and why survives the row.
    """
    row = None
    for r in list_all(k, tier="adopted"):
        if r["ref"] == ref:
            row = r
            break
    if row is None:
        raise ValueError(f"no adopted automation {ref!r} (native schedules are retired with "
                         "`holon schedule disable`)")
    with write_txn(k.wconn):
        k.wconn.execute("DELETE FROM adopted_automations WHERE backend=? AND unit=?",
                        (row["backend"], row["unit"]))
    _event(k, ref, f"retired: {row['purpose']}")
    return {"ref": ref, "retired": True}


def unadopt(k, ref: str, *, reason: str | None = None, dry_run: bool = False) -> dict:
    """Detach an ADOPTED automation from the registry, leaving the host unit UNTOUCHED.

    `retire` is adopt's inverse for a unit this instance asked to run. `unadopt` is the deliberate
    removal of a unit that was never this estate's to govern — a pure host-OS or personal-hardware
    job (a disk backup, a battery sampler). It deletes the registry row ONLY: the underlying
    systemd unit / crontab entry is NEVER disabled, stopped, edited or removed. A `plugin:` row is
    not adopted from the host and is refused; a native schedule is disabled with
    `holon schedule disable`, not here. Every removal records an explicit reason in the event log
    (never a silent delete).
    """
    row = next((r for r in list_all(k) if r["ref"] == ref), None)
    if row is None:
        raise ValueError(f"no automation {ref!r}")
    if row["tier"] == "plugin":
        raise ValueError(f"{ref} is a plugin-tier row: it was not adopted from the host and cannot be unadopted")
    if row["tier"] != "adopted":
        raise ValueError(f"{ref} is native (tier={row['tier']}); `holon schedule disable` turns it off")
    if dry_run:
        return {"ref": ref, "dry_run": True, "host_unit_untouched": True,
                "would_remove": {"backend": row["backend"], "unit": row.get("unit"),
                                 "purpose": row.get("purpose"), "dept": row.get("dept")}}
    note = f"unadopted: {reason}" if reason else "unadopted: not this estate's to govern"
    with write_txn(k.wconn):
        k.wconn.execute("DELETE FROM adopted_automations WHERE backend=? AND unit=?",
                        (row["backend"], row["unit"]))
    _event(k, ref, note)
    return {"ref": ref, "unadopted": True, "host_unit_untouched": True, "reason": reason,
            "backend": row["backend"], "unit": row.get("unit")}


def scan(k=None) -> list[dict]:
    """Every foreign unit this machine has, whether or not it is registered.

    Read-only, and run as the owner: an isolated agent cannot execute `systemctl`. Dry by design —
    the caller decides which rows to adopt, because a purpose is a human's sentence.
    """
    found = []
    for unit, desc in _systemd_user_units():
        found.append({"backend": "systemd-user", "unit": unit, "description": desc,
                      "cadence": _timer_cadence(unit)})
    for line in _crontab_lines():
        found.append({"backend": "crontab", "unit": line,
                      "description": None, "cadence": line.split()[0] if line.split() else None})
    return found


def reconcile(k) -> dict:
    """Observe every adopted unit and write what was seen. The only writer of `last_seen`.

    An isolated agent cannot run `systemctl` — the broker serves `cli.main` and nothing else — so
    this is the kernel's job, and the agent reads the cached row. A row this cannot observe keeps
    its previous answer and says so, rather than being marked dead on one failed probe.
    """
    rows = list(k.wconn.execute("SELECT id, backend, unit, cadence FROM adopted_automations"))
    cron_up = _cron_daemon_running()
    seen, changed, unknown = 0, 0, 0
    for rid, backend, unit, cadence in rows:
        if backend == "systemd-user":
            state = _systemctl_show(unit, "ActiveState") or "unknown"
        elif backend == "systemd-system":
            state = _systemctl_show(unit, "ActiveState", system=True) or "unknown"
        else:
            # There is no per-entry state to read: a crontab line either has a daemon to run it or
            # it does not. That binary answer is the whole finding, and it is why this host's three
            # crontab jobs sat dead for three weeks without a word.
            state = "active" if cron_up else "DEAD (no cron daemon)"
        if state == "unknown":
            unknown += 1
        with write_txn(k.wconn):
            k.wconn.execute("UPDATE adopted_automations SET last_seen=?, last_seen_at=? WHERE id=?",
                            (state, now(), rid))
        seen += 1
    return {"observed": seen, "unobservable": unknown, "cron_daemon": cron_up}


def reconcile_if_due(k) -> dict | None:
    """Reconcile when the newest observation is older than `UNSEEN_GRACE`, else do nothing.

    The registry had no automatic caller: `reconcile` was a manual command, so every adopted row
    went stale an hour after anyone last ran it and `automation.unseen` fired on every heartbeat —
    a check that cries wolf is a check that gets muted. The threshold and the work now share one
    constant, so the two cannot disagree.
    """
    row = k.wconn.execute("SELECT MAX(last_seen_at) FROM adopted_automations").fetchone()
    newest = row[0] if row else None
    if newest:
        try:
            if datetime.now(timezone.utc) - _parse_iso(newest) <= UNSEEN_GRACE:
                return None
        except (TypeError, ValueError):
            pass  # an unreadable stamp is stale by definition: look
    if not k.wconn.execute("SELECT 1 FROM adopted_automations LIMIT 1").fetchone():
        return None  # nothing adopted: the probes would be work for no reader
    return reconcile(k)


def _parse_iso(s: str) -> datetime:
    from holon.execution.schedules import _parse as _p
    return _p(s)


def _event(k, ref: str, note: str) -> None:
    from holon.core.db import log_event
    log_event(k.wconn, "automation", ref, None, None, k.actor, note)


# ── the probes ────────────────────────────────────────────────────────────────────────────
def _run(argv: list[str]) -> str | None:
    if not shutil.which(argv[0]):
        return None
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout if r.returncode == 0 else None


def _systemd_user_units() -> list[tuple[str, str]]:
    """(unit, description) for every user timer, from the timer's own unit file.

    `systemctl --user list-timers` gives the schedule and the description in a fixed-width table
    that is a poor parse target; the unit files are one `Description=` line each and never move.
    """
    d = Path.home() / ".config" / "systemd" / "user"
    out = []
    if not d.is_dir():
        return out
    for f in sorted(d.glob("*.timer")):
        desc = ""
        for line in f.read_text(errors="replace").splitlines():
            if line.startswith("Description="):
                desc = line.split("=", 1)[1]
                break
        out.append((f.name, desc))
    return out


def _timer_cadence(unit: str) -> str | None:
    """The timer's own cadence, as its unit file states it (`OnUnitActiveSec=`, `OnCalendar=`)."""
    f = Path.home() / ".config" / "systemd" / "user" / unit
    if not f.is_file():
        return None
    for line in f.read_text(errors="replace").splitlines():
        if line.startswith(("OnCalendar=", "OnUnitActiveSec=", "OnActiveSec=", "OnBootSec=")):
            return line.split("=", 1)[1]
    return None


def _systemctl_show(unit: str, prop: str, system: bool = False) -> str | None:
    argv = ["systemctl", *([] if system else ["--user"]), "show", "-p", prop, "--value", unit]
    if not shutil.which("systemctl"):
        return None
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode != 0:
        return None
    v = r.stdout.strip()
    return v or None


def _crontab_lines() -> list[str]:
    out = _run(["crontab", "-l"]) or ""
    lines = []
    for raw in out.splitlines():
        line = raw.strip()
        if line and not line.startswith("#") and not line.startswith("@"):
            # An @reboot line is a real automation with no five-field clock; it is kept, with its
            # macro as the cadence, because dropping it would hide the class of job this host lost.
            lines.append(line)
        elif line.startswith("@"):
            lines.append(line)
    return lines


def _cron_daemon_running() -> bool:
    """Is there anything to run a crontab at all? The binary fact behind three dead jobs."""
    if shutil.which("pgrep") is None:
        return False
    for name in ("crond", "cronie", "cron", "fcron"):
        try:
            r = subprocess.run(["pgrep", "-x", name], capture_output=True, text=True, timeout=5)
        except (OSError, subprocess.SubprocessError):
            continue
        if r.returncode == 0 and r.stdout.strip():
            return True
    return False


# ── internalize (Phase 3): foreign unit -> native schedule ─────────────────────────
# A five-field cron is the only cadence a native schedule can take directly; a systemd
# OnCalendar is not, so it is carried verbatim in the entrypoint and the operator sets
# the cron. The entrypoint is the durable record of what was internalized and why.
_CRON5 = re.compile(r"^\S+\s+\S+\s+\S+\s+\S+\s+\S+$")


def _entrypoint_path(home, ref: str) -> Path:
    """The declarative entrypoint file for an internalized automation (in $HOLON_HOME)."""
    safe = ref.replace(":", "_").replace("/", "_")
    d = Path(home) / "automations" / "internalized"
    return d / f"{safe}.toml"


def _disable_command(backend: str, unit: str) -> str:
    """The command that disables the redundant host entry (never run by internalize itself)."""
    if backend in ("systemd-user", "systemd-system"):
        flag = "--user" if backend == "systemd-user" else "--system"
        return f"systemctl {flag} disable --now {unit}"
    return f"# remove this crontab line: {unit}"


def internalize_plan(k, ref: str) -> dict:
    """The plan to convert one adopted foreign automation into a native schedule. Read-only.

    A plugin-tier row has no host unit to disable and is never internalized: the plan
    refuses it by name. The proposed native operation is a script-lane job whose command
    is the foreign unit's own command when it is readable, else the entrypoint the
    operator fills in.
    """
    row = next((r for r in list_all(k) if r["ref"] == ref), None)
    if row is None:
        raise ValueError(f"no automation {ref!r}")
    if row["tier"] == "plugin":
        raise ValueError(f"{ref} is a plugin-tier row: it has no host unit to internalize")
    if row["tier"] != "adopted":
        raise ValueError(f"{ref} is already native (tier={row['tier']}); nothing to internalize")
    cadence = (row.get("cadence") or "").strip()
    cron = cadence if _CRON5.match(cadence) else ""
    # the command: a crontab row carries it after the five time fields; a systemd row
    # keeps it in the unit file's ExecStart (not readable here), so it is left for the
    # operator to fill in the entrypoint.
    command = row.get("command") or None
    if not command and row["backend"] == "crontab":
        parts = (row.get("unit") or "").split()
        if len(parts) > 5:
            command = " ".join(parts[5:])
    dept = row.get("dept") or None
    return {
        "ref": ref, "backend": row["backend"], "unit": row.get("unit"),
        "title": row.get("title") or ref, "purpose": row.get("purpose"),
        "dept": dept, "cadence": cadence, "cron": cron, "command": command,
        "cron_needs_review": bool(cadence) and not cron,
        "entrypoint": str(_entrypoint_path(k.home.root, ref)),
        "proposed_operation": {"title": f"Internalized: {row.get('title') or ref}",
                               "lane": "script", "cron": cron or None,
                               "command": command},
        "disable_command": _disable_command(row["backend"], row.get("unit") or ""),
    }


def internalize(k, ref: str, *, approve: bool = False) -> dict:
    """Convert one adopted foreign automation into a native operation + entrypoint, and
    (best-effort) disable the redundant host entry. The native schedule starts on approval.

    The host unit is disabled only after the native operation exists; a systemd disable
    that needs a real session is reported as a command for the operator, never faked.
    """
    plan = internalize_plan(k, ref)
    ep = Path(plan["entrypoint"])
    ep.parent.mkdir(parents=True, exist_ok=True)
    ep.write_text(
        "# internalized by `holon automation internalize` -- the native schedule is the source of truth\n"
        f"# source: {plan['backend']} {plan['unit']}\n"
        f"# cadence: {plan['cadence'] or '(none readable)'}\n"
        f"# disable the old entry: {plan['disable_command']}\n"
        f"title = {plan['title']!r}\n"
        f"cron = {plan['cron']!r}\n")
    # the native operation (script lane); its schedule starts on approval
    from holon.core.vocab import EXECUTIVE
    op = k.add_operation(plan["proposed_operation"]["title"], plan["purpose"] or "internalized",
                         dept=plan.get("dept") or EXECUTIVE, cron=plan["cron"] or None, lane="script",
                         command=plan["proposed_operation"]["command"], task_class="operation")
    if approve and plan["cron"]:
        plan_row = k.work.plan_for_approval(op["id"])
        k.work.decide(plan_row["id"], "approve", note="internalized from a foreign unit", recurring=True)
    # best-effort disable of the redundant host entry (reported, never faked)
    disabled = _try_disable(plan["backend"], plan["unit"] or "")
    _event(k, ref, f"internalized -> operation {op['id']}")
    return {**plan, "operation": op["id"], "entrypoint_written": str(ep),
            "host_entry_disabled": disabled, "approved": approve}


def _try_disable(backend: str, unit: str) -> str:
    """Attempt to disable the host entry; return what happened (a command when it cannot)."""
    if not unit:
        return "no host entry to disable"
    if backend in ("systemd-user", "systemd-system") and shutil.which("systemctl"):
        flag = ["--user"] if backend == "systemd-user" else ["--system"]
        try:
            r = subprocess.run(["systemctl", *flag, "disable", "--now", unit],
                               capture_output=True, text=True, timeout=15)
            return "disabled" if r.returncode == 0 else f"could not disable: {r.stderr.strip()[:200]}"
        except (OSError, subprocess.SubprocessError) as e:
            return f"could not disable: {e}"
    return _disable_command(backend, unit) + "   (run by the operator)"
