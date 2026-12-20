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
import os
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
            "last_seen, last_seen_at, notes, disposition, disposition_reason, disposition_at, "
            "disposition_by")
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
            "disposition": r[13] or "internalize-candidate",
            "disposition_reason": r[14],
            "disposition_at": r[15], "disposition_by": r[16],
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
    from holon.core import plugin_hooks as plugins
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
    same_firing: dict[tuple, list[str]] = {}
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
            # EVERY row competes for (a): an `off` twin at the same clock is still the same job
            # twice, and the deduplicator's keep/retire ranking exists precisely to retire the
            # dead half of that pair.
            same_firing.setdefault((job, clock), []).append(r["ref"])
        elif r["tier"] == "adopted":
            # A foreign unit IS its job; it has no plan to collapse behind, so it can only repeat
            # itself at the same clock.
            same_firing.setdefault((r["ref"], clock), []).append(r["ref"])
        # (b) runs on LIVE rows only: an `off` row cannot fire, so it cannot be a live duplicate —
        # measured 2026-12-09, a disabled legacy twin still grouped with its enabled canonical job
        # as a same_purpose candidate (the same false-positive family the wake-keying fix removed).
        # The row still exists for every other reader (`list`, `show`, lifecycle); it just does
        # not compete here.
        if r.get("state") == "off" or r.get("kind") == "wake":
            continue
        # A WAKE ROW HAS NO PURPOSE TO DECLARE — its title is the synthesized `wake <name>` of a
        # job whose identity IS (employee, stage), already grouped by `same_firing` above. Letting
        # it in here keyed on the name, so one employee's six stage-wakes read as "4 different
        # jobs declare the same purpose 'wake tess'" — the SAME false-positive family the
        # `same_firing` fix above removed, one rule over. A wake contributes no purpose.
        key = (r["purpose"] or r["title"] or "").strip().lower()[:60]
        if key and job:
            entry = by_purpose.setdefault(key, {"jobs": set(), "refs": []})
            entry["refs"].append(r["ref"])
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
    failed_units: list[tuple[str, str]] = []
    states: dict[str, str] = {}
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
        states[rid] = state
        if state == "unknown":
            unknown += 1
        if state == "failed":
            failed_units.append((backend, unit))
        with write_txn(k.wconn):
            k.wconn.execute("UPDATE adopted_automations SET last_seen=?, last_seen_at=? WHERE id=?",
                            (state, now(), rid))
        seen += 1
    # SILENT FAILED-UNIT ESCALATION (P2-4): an adopted unit that enters `failed` used to sit
    # in `last_seen` forever with no reader. The registry OBSERVES — the unit's own
    # Restart=/OnFailure owns the repair — but the failure is now an incident, deduplicated
    # by `_incident`'s cause key so a permanently-dead unit alerts once, not every pass.
    incidents = 0
    for backend, unit in failed_units:
        try:
            if k._incident(
                    f"adopted automation failed: {unit}",
                    f"the {backend} unit `{unit}` reports ActiveState=failed. Its own unit "
                    "owns restart policy; the registry observes and escalates, it does not "
                    "repair. Check `journalctl --user -u " + unit + "` (or --system)."):
                incidents += 1
        except Exception:
            pass
    out = {"observed": seen, "unobservable": unknown, "cron_daemon": cron_up,
           "failed_units": len(failed_units), "incidents": incidents}
    # GC rides the same pass when it is cheap: file existence + crontab text are local
    # reads, and the states this loop already paid for answer the failed half for free.
    try:
        gc = gc_stale_adoptions(k, dry_run=True, states=states)
        if gc["phantom"] or gc["dead_crons"]:
            out["stale_adoptions"] = {"phantom": len(gc["phantom"]),
                                      "dead_crons": len(gc["dead_crons"])}
    except Exception:
        pass
    return out


def _unit_file_exists(backend: str, unit: str, unit_dir: Path | None = None) -> bool:
    """Does the host still HAVE this unit? systemd-user: `$HOLON_SYSTEMD_USER_DIR` or
    `~/.config/systemd/user`; systemd-system: the standard unit dirs. A `.timer` row's
    unit may be the `.service` it activates — either file counts as present."""
    if backend == "systemd-user":
        d = unit_dir or _systemd_user_dir()
        return (d / unit).is_file() or \
            (d / unit.replace(".timer", ".service")).is_file() or \
            (d / unit.replace(".service", ".timer")).is_file()
    if backend == "systemd-system":
        for base in ("/etc/systemd/system", "/usr/lib/systemd/system", "/lib/systemd/system"):
            p = Path(base) / unit
            if p.is_file() or Path(base, unit.replace(".timer", ".service")).is_file() \
                    or Path(base, unit.replace(".service", ".timer")).is_file():
                return True
        return False
    return True   # crontab/plugin rows are judged by their own checks


def _crontab_raw() -> list[str]:
    """`crontab -l` WITH comments — `_crontab_lines` strips them, and a commented-out
    line is exactly the phantom this GC exists to name."""
    out = _run(["crontab", "-l"]) or ""
    return [ln.strip() for ln in out.splitlines() if ln.strip()]


def gc_stale_adoptions(k, *, dry_run: bool = True,
                       states: dict[str, str] | None = None,
                       unit_dir: Path | None = None) -> dict:
    """Flag adopted rows whose host object no longer exists or is dead — P1-4.

    Three findings, all READ-ONLY by default (`dry_run=True` writes nothing):

      phantom_unit   a systemd row whose unit file is gone (the `holon-tick.timer`,
                     `holon-watchdog.timer` husks the audit found);
      dead_cron      a crontab row that survives only as a COMMENTED line or not at
                     all (`skills-sync` — adopted, then commented out, still 'live');
      failed_unit    an ACTIVE adopted unit in `failed` state — escalated to a
                     deduplicated incident when `dry_run=False` (or when the caller
                     passes the states `reconcile` already observed).

    Nothing is deleted: a phantom row is evidence, and `unadopt` stays the deliberate
    door. Returns {"rows", "phantom", "dead_crons", "failed", "incidents"}.
    """
    rows = list(k.wconn.execute(
        "SELECT id, backend, unit, last_seen FROM adopted_automations"))
    phantom: list[dict] = []
    dead_crons: list[dict] = []
    failed: list[dict] = []
    live_cron_lines: list[str] | None = None
    for rid, backend, unit, last_seen in rows:
        if backend in ("systemd-user", "systemd-system"):
            if not _unit_file_exists(backend, unit, unit_dir):
                phantom.append({"id": rid, "backend": backend, "unit": unit,
                                "last_seen": last_seen})
        elif backend == "crontab":
            if live_cron_lines is None:
                live_cron_lines = _crontab_raw()
            # Live = an UNCOMMENTED line that still contains the adopted text.
            live = any(not ln.startswith("#") and unit in ln for ln in live_cron_lines)
            commented = any(ln.startswith("#") and unit in ln for ln in live_cron_lines)
            if not live:
                dead_crons.append({"id": rid, "backend": backend, "unit": unit,
                                   "commented_out": commented,
                                   "last_seen": last_seen})
    if states is not None:
        state_map = dict(states)
    else:
        state_map = {}
        for rid, backend, unit, _ in rows:
            if backend == "systemd-user":
                state_map[rid] = _systemctl_show(unit, "ActiveState") or "unknown"
            elif backend == "systemd-system":
                state_map[rid] = _systemctl_show(unit, "ActiveState", system=True) or "unknown"
    for rid, backend, unit, last_seen in rows:
        if state_map.get(rid) == "failed":
            failed.append({"id": rid, "backend": backend, "unit": unit,
                           "last_seen": last_seen})
    incidents = 0
    if not dry_run:
        for f in failed:
            try:
                if k._incident(
                        f"adopted automation failed: {f['unit']}",
                        f"the {f['backend']} unit `{f['unit']}` reports ActiveState=failed; "
                        "its own unit owns restart policy — the registry observes and "
                        "escalates, it does not repair."):
                    incidents += 1
            except Exception:
                pass
    return {"rows": len(rows), "phantom": phantom, "dead_crons": dead_crons,
            "failed": failed, "incidents": incidents, "dry_run": dry_run}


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
    from holon.execution.cron import parse_iso
    return parse_iso(s)


# ── trust disposition (two-plane law) ─────────────────────────────────────────────────────
# An adopted row records WHAT runs on a foreign clock; `disposition` records WHICH trust plane
# owns it. The planes are not interchangeable: the native plane runs as the agent user under
# `kernel_env`, the systemd plane runs as the operator with the operator's credentials. A unit
# that needs the operator's keyring, channel ingress, or git write belongs on the systemd plane
# BY DECISION, recorded here — so `internalize` refuses it by name instead of re-litigating the
# credential argument every time someone asks "why isn't this native yet".
DISPOSITIONS = ("internalize-candidate", "permanent-systemd", "permanent-watchdog")


def classify(k, ref: str, disposition: str, *, reason: str | None = None) -> dict:
    """Set an adopted row's trust-plane disposition. `internalize-candidate` is the default and
    means 'nothing classified it yet' — the internalize preflight still guards the attempt.
    `permanent-systemd`/`permanent-watchdog` are the recorded decisions that end the question."""
    if disposition not in DISPOSITIONS:
        raise ValueError(f"disposition must be one of {DISPOSITIONS}")
    row = next((r for r in _adopted(k.wconn) if r["ref"] == ref), None)
    if row is None:
        raise ValueError(f"no adopted automation {ref!r}")
    if not (reason or "").strip():
        raise ValueError("a disposition needs --reason: the credential argument, recorded once, "
                         "is what stops the next session re-deriving it")
    with write_txn(k.wconn):
        k.wconn.execute(
            "UPDATE adopted_automations SET disposition=?, disposition_reason=?, "
            "disposition_at=?, disposition_by=? WHERE id=?",
            (disposition, reason.strip(), now(), k.actor, row["row_id"]))
    _event(k, ref, f"classified {disposition}: {reason.strip()}")
    return show(k, ref)


# ── the dual-pair and host-state probes ──────────────────────────────────────────────────
# The tokens a unit's ExecStart names that are NOT the job: interpreters and launchers (the
# payload script is the identity, never the runtime — every script-lane op shares
# `mcp-venv/bin/python`, and keying on it paired unrelated jobs), and non-executable files a
# wrapper names (lock files, env files, sockets). A real script keeps its extension or none.
_LAUNCHER_BASENAMES = {
    "python", "python2", "python3", "pypy", "pypy3", "bash", "sh", "zsh", "fish", "env",
    "flock", "systemctl", "nohup", "nice", "timeout", "stdbuf", "setsid", "runuser", "sudo",
    "doas", "uv", "pipenv", "poetry", "perl", "ruby", "node", "deno", "php", "lua", "Rscript",
    "julia", "tclsh", "expect", "screen", "tmux", "at", "batch", "crontab", "xargs", "tee",
}
_NON_SCRIPT_SUFFIXES = (
    ".lock", ".pid", ".sock", ".socket", ".env", ".toml", ".json", ".txt", ".md", ".log",
    ".db", ".sqlite", ".sqlite3", ".csv", ".yaml", ".yml", ".xml", ".html", ".css",
)


def _is_script_token(tok: str) -> bool:
    name = Path(tok).name
    if name in _LAUNCHER_BASENAMES:
        return False
    # Versioned interpreter names (`python3.11`, `pypy3.9`) — only these get the dotted-prefix
    # rule, so a real script named `env.sh` or `node-app.py` is not swallowed by its launcher.
    if any(name.startswith(b + ".") for b in ("python", "python2", "python3", "pypy", "pypy3")):
        return False
    return not tok.endswith(_NON_SCRIPT_SUFFIXES)


def _unit_invocations(backend: str, unit: str, unit_dir=None) -> list[dict]:
    """The script invocations an adopted systemd unit's ExecStart(+Pre) names.

    Each entry is `{"script": <path token>, "args": <the tokens after it, up to a shell
    operator>}`. The args are part of the invocation's identity: `job.py --check` and `job.py`
    are different jobs sharing a file (measured live 2026-12-08: a native preflight ran
    `daily_apply_digest.py --check-forge-tag` beside the timer's bare `daily_apply_digest.py` —
    script-identical, invocation-different, and NOT a double-fire)."""
    if backend == "systemd-user":
        udir = Path(unit_dir) if unit_dir else _systemd_user_dir()
    elif backend == "systemd-system":
        udir = Path(unit_dir) if unit_dir else Path("/etc/systemd/system")
    else:
        return []
    spec = _systemd_timer_spec(udir, unit)
    out = []
    for raw in spec["exec_start"] + spec["exec_start_pre"]:
        cmd = _clean_exec(raw)
        if not cmd:
            continue
        toks = cmd.split()
        for i, tok in enumerate(toks):
            if tok.startswith(("/", "~", "%h")) and _is_script_token(tok):
                out.append({"script": tok, "args": _args_after(toks, i)})
    return out


_SHELL_OPS = ("&&", "||", ";", "|")


def _args_after(toks: list[str], i: int) -> str:
    """The argument tail of the invocation whose script sits at `toks[i]`, stopping at the first
    shell operator — `cmd1 && cmd2` is two invocations, and cmd2's tokens are not cmd1's args."""
    out = []
    for t in toks[i + 1:]:
        if t in _SHELL_OPS or t.startswith(("&&", "||", ";", "|")):
            break
        out.append(t)
    return " ".join(out)


def _expand_unit_home(script: str) -> str:
    """`%h`/`~` in a unit token mean the unit user's home; for the estate that is this user's."""
    home = str(Path.home())
    if script.startswith("%h/") or script == "%h":
        return home + script[2:]
    if script.startswith("~/"):
        return home + script[1:]
    return script


def _token_names_script(tok: str, script: str) -> bool:
    """Does this command token name the script — expanded path, raw unit token, or basename as a
    whole token (never a substring: `/x/feed_bridge.py` must not match a mention of its dir)."""
    if tok in (_expand_unit_home(script), script):
        return True
    name = Path(script).name
    return tok == name or tok.endswith("/" + name)


def _command_invocation_args(command: str, script: str) -> str | None:
    """The args `command` passes THIS script, or None when the command does not name it at all.
    The first naming token wins; its tail (to the next shell operator) is the invocation."""
    if not command:
        return None
    toks = command.split()
    for i, t in enumerate(toks):
        if _token_names_script(t, script):
            return _args_after(toks, i)
    return None


def dual_pairs(k, *, unit_dir=None) -> list[dict]:
    """Native schedule <-> adopted unit pairs that run the SAME script: the double-fire shape.

    One rule, two consumers: `doctor` reports the pair and `schedule enable` refuses to light the
    native half while the adopted half still owns the job. Keyed on the script the ExecStart
    names, not on titles or purposes — two rows can share a purpose legitimately; sharing the
    script IS the same work. `same_args` separates the certain double-fire (identical
    invocation) from the review shape (same file, different flags — a `--check` preflight is a
    different job, but only a human can be sure)."""
    pairs = []
    adopted = [r for r in _adopted(k.wconn)
               if r["backend"] in ("systemd-user", "systemd-system")]
    if not adopted:
        return pairs
    # A lifecycle-RETIRED schedule cannot fire: it is the resolved shape of this very finding
    # (`lifecycle retire --why shadowed-by-systemd-permanent`), not a live hazard. The doctor's
    # duplicate check already excludes retired refs for the same reason; this guard must agree.
    _retired = ({r["ref"] for r in k.lifecycle.by_state("retired")}
                if getattr(k, "lifecycle", None) is not None else set())
    native_cmds = []
    for r in _native(k):
        if r.get("kind") == "wake" or not r.get("command") or r["ref"] in _retired:
            continue
        native_cmds.append((r["ref"], r.get("command") or "", r.get("state")))
    if not native_cmds:
        return pairs
    for a in adopted:
        try:
            invocations = _unit_invocations(a["backend"], a["unit"], unit_dir)
        except (OSError, ValueError):
            continue
        for inv in invocations:
            for nref, cmd, nstate in native_cmds:
                cargs = _command_invocation_args(cmd, inv["script"])
                if cargs is not None:
                    pairs.append({"native": nref, "adopted": a["ref"],
                                  "script": inv["script"], "native_state": nstate,
                                  "same_args": cargs == inv["args"],
                                  "unit_args": inv["args"], "native_args": cargs,
                                  "disposition": a.get("disposition")})
    return pairs


def adopted_owners_of_command(conn, command: str, *, unit_dir=None) -> list[dict]:
    """The adopted rows whose unit ExecStart runs this command's script — the ownership answer
    `schedule enable`/`insert` refuse on. Script-level, args-blind on purpose: enabling ANY
    invocation of a script an active/permanent unit owns is how a second clock gets lit, and the
    escape (`--force`, a recorded reason) exists for the rare different-mode job. Takes the bare
    connection (not the kernel) so `Schedules`, which is not the kernel, can ask it."""
    if not command:
        return []
    out = []
    for a in _adopted(conn):
        if a["backend"] not in ("systemd-user", "systemd-system"):
            continue
        try:
            invocations = _unit_invocations(a["backend"], a["unit"], unit_dir)
        except (OSError, ValueError):
            continue
        if any(_command_invocation_args(command, inv["script"]) is not None
               for inv in invocations):
            out.append(a)
    return out


def host_state(backend: str, unit: str, *, runner=None) -> str:
    """The host's own answer for a unit: 'active' | 'inactive' | 'failed' | 'missing' | 'unknown'.

    `runner` is the subprocess seam: tests pass a stub, production passes nothing and gets
    `systemctl is-active`. 'unknown' is the honest answer when systemctl cannot be asked — the
    caller treats it as 'cannot prove it is dead', never as 'dead'."""
    flag = "--user" if backend == "systemd-user" else "--system"
    run = runner or (lambda argv: subprocess.run(argv, capture_output=True, text=True, timeout=10))
    try:
        p = run(["systemctl", flag, "is-active", unit])
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    out = (getattr(p, "stdout", "") or "").strip()
    if getattr(p, "returncode", 1) == 0:
        return "active"
    if "not-found" in out or getattr(p, "returncode", 1) == 4:
        return "missing"
    # Empty stdout with a nonzero rc is systemctl declining to answer (no user bus, a failed
    # --system probe) — 'unknown', never 'inactive': a check that cannot ask must not report dead.
    return out or "unknown"


# ── the internalize credential preflight ──────────────────────────────────────────────────
_ENV_LITERAL_RE = re.compile(r"""["']([^"']*?\.env)["']|\.config/[\w./-]+""")


def _candidate_secret_paths(spec: dict) -> list[str]:
    """Paths a systemd unit's job cannot run without: its EnvironmentFile= entries plus env-file
    literals inside the scripts ExecStart names. Best-effort by construction — it reads what the
    unit files and script sources DECLARE, which is exactly the set that killed the 2026-11-15
    native schedules (`missing --account` when the env file never reached the agent user)."""
    cands: list[str] = []
    home = str(Path.home())
    for ef in spec.get("environment_files", []):
        p = ef.strip().lstrip("-").strip()
        p = p.replace("%h", home, 1) if p.startswith("%h") else p
        if p.startswith("~"):
            p = home + p[1:]
        if p:
            cands.append(p)
    for raw in spec.get("exec_start", []) + spec.get("exec_start_pre", []):
        cmd = _clean_exec(raw)
        if not cmd:
            continue
        for tok in cmd.split():
            script = Path(tok).expanduser() if tok.startswith(("/", "~")) else None
            # Only script-shaped files are read: an ExecStart token is as often a binary
            # (`/bin/sh -c …`, `/usr/bin/python3`) as a job script, and scanning an ELF for
            # `.env` literals finds noise, not dependencies.
            if (script is None or script.suffix not in (".py", ".sh", ".bash")
                    or not script.is_file() or script.stat().st_size > (1 << 20)):
                continue
            try:
                text = script.read_text(errors="replace")
            except OSError:
                continue
            for m in _ENV_LITERAL_RE.finditer(text):
                lit = m.group(0).strip("\"'")
                if "/.config/" in lit or lit.startswith(".config/"):
                    # `Path.home() / ".config" / ...` spells the root as a bare ".config" segment
                    # in source; a literal carrying it is home-relative, never script-relative
                    tail = (lit.split("/.config/", 1)[-1] if "/.config/" in lit
                            else lit[len(".config/"):])
                    cands.append(str(Path.home() / ".config" / tail))
                elif "/" in lit or lit.startswith("."):
                    cands.append(lit if lit.startswith(("/", "~")) else str(script.parent / lit))
                else:
                    # a bare `gog.env` literal: the loaders conventionally keep env files under
                    # ~/.config/holon or ~/.config — resolve the first that exists
                    for base in (Path.home() / ".config" / "holon", Path.home() / ".config",
                                 Path(os.environ.get("HOLON_HOME", "")) if os.environ.get("HOLON_HOME") else None):
                        if base and (base / lit).exists():
                            cands.append(str(base / lit))
                            break
    return cands


def _path_class(path_str: str, reads: list[Path], secrets: list[str]) -> str:
    """'secret' | 'readable' | 'unreadable' | 'missing' for one candidate, judged against the
    boundary's OWN model — `reach(k)['reads']` is what the agent user may read, `secrets(k)` is
    what it must never read. Mode bits are not consulted: ACLs, not permissions, fence this host."""
    p = Path(path_str).expanduser()
    if not p.is_absolute():
        return "unreadable"
    try:
        rp = p.resolve()
    except OSError:
        return "missing"
    if not rp.exists():
        return "missing"
    for s in secrets:
        try:
            sp = Path(str(s)).expanduser().resolve()
        except OSError:
            continue
        if rp == sp or sp in rp.parents:
            return "secret"
    for r in reads:
        if rp == r or r in rp.parents:
            return "readable"
    return "unreadable"


def _internalize_preflight(k, spec: dict) -> list[str]:
    """Inputs the internalized schedule would need that the agent user cannot have. Each entry
    names the path and the verdict; an empty list means the unit's declared inputs all resolve
    inside the read reach (or are absent, which is the unit's own problem, not ours)."""
    from holon.execution import isolation
    try:
        reads = [Path(p).resolve() for p in isolation.reach(k)["reads"]]
    except Exception:
        reads = []
    try:
        secrets = [str(s) for s in isolation.secrets(k)]
    except Exception:
        secrets = []
    blocks = []
    seen = set()
    for cand in _candidate_secret_paths(spec):
        if cand in seen:
            continue
        seen.add(cand)
        verdict = _path_class(cand, reads, secrets)
        if verdict == "secret":
            blocks.append(f"{cand} is a declared kernel secret: the FILE is never agent-readable — "
                          "route the value through [secrets.dept.<slug>] and have the job read the "
                          "env var, or classify the unit permanent-systemd")
        elif verdict == "unreadable":
            blocks.append(f"{cand} exists but is outside the agent user's read reach: internalizing "
                          "reproduces the missing-env failure class — classify the unit "
                          "permanent-systemd, narrow [secrets.dept], or widen reads on purpose")
        # 'readable' and 'missing' pass: readable is agent-safe, missing is the unit's own defect
    return blocks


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
# A five-field cron is the only cadence a native schedule can take directly. A systemd
# OnCalendar/OnUnitActiveSec IS translatable for the common forms (see _oncalendar_to_cron and
# _interval_to_cron below); an exotic one is carried verbatim in the entrypoint and the operator
# sets the cron with --cron, and the command likewise with --command when ExecStart cannot be
# read cleanly. The entrypoint is the durable record of what was internalized and why.
_CRON5 = re.compile(r"^\S+\s+\S+\s+\S+\s+\S+\s+\S+$")

_MONTHS = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
           "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12}
_DAYS = {"sun": 0, "mon": 1, "tue": 2, "wed": 3, "thu": 4, "fri": 5, "sat": 6}
_NAMED_CALENDARS = {
    "minutely": "* * * * *", "hourly": "0 * * * *", "daily": "0 0 * * *",
    "weekly": "0 0 * * 0", "monthly": "0 0 1 * *", "quarterly": "0 0 1 */3 *",
    "semiannually": "0 0 1 */6 *", "yearly": "0 0 1 1 *", "annually": "0 0 1 1 *",
}


def _systemd_user_dir() -> Path:
    # HOLON_SYSTEMD_USER_DIR is the test/ops override: the real dir is the kernel user's, which a
    # test fixture cannot write, and a host with units elsewhere should not need a code edit.
    return Path(os.environ.get("HOLON_SYSTEMD_USER_DIR") or
                (Path.home() / ".config" / "systemd" / "user"))


def _read_unit(path: Path) -> dict[str, list[str]]:
    """A systemd unit file as {directive: [values]}, sections flattened (this kernel only needs
    the [Timer]/[Service] keys, which are unique per file). Handles `\\` continuations and `#`/`;`
    comment lines; an inline `#` is part of the value, as systemd reads it."""
    out: dict[str, list[str]] = {}
    if not path.is_file():
        return out
    logical = ""
    for raw in path.read_text(errors="replace").splitlines():
        line = raw.strip()
        if not line or line.startswith(("#", ";")):
            continue
        if logical:
            line = logical + " " + line.lstrip("\\").strip()
        if line.endswith("\\") and not line.endswith("\\\\"):
            logical = line[:-1].rstrip()
            continue
        logical = ""
        if "=" not in line:
            continue
        key, _, val = line.partition("=")
        out.setdefault(key.strip(), []).append(val.strip())
    return out


def _cal_field(spec: str, lo: int, hi: int, names: dict[str, int] | None = None,
               dow: bool = False) -> str | None:
    """One systemd calendar component -> one cron field, or None when it cannot be expressed.

    systemd allows `*`, numbers, names, `a..b`/`a-b` ranges, `,` lists and `/n` repetition on a
    range or `*`. cron has no year field and no `..`; a restricted year or an unparseable piece
    returns None so the caller falls back to --cron rather than guessing a cadence.
    """
    spec = spec.strip().lower()
    if spec in ("*", "?"):
        return "*"
    items = [i.strip() for i in spec.split(",")]
    if any(not i for i in items) or (len(items) > 1 and "*" in items):
        return None  # `*` cannot mix with a list, in systemd or cron
    parts = []
    for item in items:
        step = None
        if "/" in item:
            item, s = item.split("/", 1)
            if not s.isdigit() or int(s) < 1:
                return None
            step = int(s)
        if ".." in item:
            a, b = item.split("..", 1)
        elif "-" in item and not item.startswith("-"):
            a, b = item.split("-", 1)
        else:
            a = b = item

        def _v(x: str, is_a: bool) -> int | None:
            x = x.strip()
            if x == "*":
                return lo if is_a else hi
            if names and x in names:
                return names[x]
            if x.isdigit():
                return int(x)
            return None
        va, vb = _v(a, True), _v(b, False)
        if va is None or vb is None:
            return None
        if step is not None and a != "*" and b == a and ".." not in item and "-" not in item:
            # `a/n` -> `a-hi/n` (systemd's bare-start repetition); `*/n` already spans lo-hi
            vb = hi
        if va < lo or vb > hi or va > vb:
            return None
        if step is not None:
            parts.append(f"{va}-{vb}/{step}" if vb != va or step != 1 else str(va))
        elif item == "*":
            parts.append("*")
        else:
            parts.append(str(va) if va == vb else f"{va}-{vb}")
    return ",".join(parts)


def _time_to_cron(spec: str) -> tuple[str, str, str] | None:
    """`H:M[:S]` -> (minute, hour, second) cron fields; seconds must be 0 for cron's minute
    granularity, else None."""
    parts = spec.split(":")
    if not 2 <= len(parts) <= 3:
        return None
    vals = []
    bounds = [(0, 23), (0, 59), (0, 59)]
    for i, p in enumerate(parts):
        lo, hi = bounds[i]
        f = _cal_field(p, lo, hi)
        if f is None:
            return None
        vals.append(f)
    while len(vals) < 3:
        vals.append("0")
    if vals[2] != "0" and vals[2] != "*":
        return None  # a non-zero or ranged seconds field has no cron expression
    if vals[2] == "*":
        return None  # `*` seconds fires every second; cron cannot say that
    return vals[1], vals[0], vals[2]


def _date_to_cron(spec: str) -> tuple[str, str, str] | None:
    """`Y-M-D` -> (month, day, year-ok) cron fields. Year must be `*`/`?`: cron has no year."""
    parts = spec.split("-")
    if len(parts) != 3:
        return None
    y, m, d = parts
    if y.strip() not in ("*", "?"):
        return None
    mf = _cal_field(m, 1, 12, _MONTHS)
    df = _cal_field(d, 1, 31)
    if mf is None or df is None:
        return None
    return mf, df, y


def _oncalendar_to_cron(expr: str) -> str | None:
    """One systemd OnCalendar expression -> a 5-field cron, or None when it cannot be expressed
    unambiguously (cron has no year field and minute granularity only)."""
    expr = expr.strip()
    if not expr:
        return None
    low = expr.lower()
    if low in _NAMED_CALENDARS:
        return _NAMED_CALENDARS[low]
    tokens = expr.split()
    dow = dom = mon = None
    minute = hour = None
    seen_time = seen_date = seen_dow = False
    for tok in tokens:
        tl = tok.lower()
        if ":" in tok:
            if seen_time:
                return None
            t = _time_to_cron(tok)
            if t is None:
                return None
            minute, hour, _sec = t
            seen_time = True
        elif "-" in tok or tok in ("*", "?") or any(c.isdigit() for c in tok) \
                or any(w in tl for w in _DAYS) or any(mn in tl for mn in _MONTHS):
            # a date (Y-M-D), a weekday component, or a bare `*`/`?` date wildcard; systemd's
            # order is [DayOfWeek] [Year-Month-Day] [Time], so each may appear once, dow first
            is_dow_tok = (tl in _DAYS or "," in tl or ".." in tl
                          or tl.split("-")[0] in _DAYS or tl.split("..")[0] in _DAYS)
            if is_dow_tok and not seen_dow:
                wf = _cal_field(tl, 0, 7, _DAYS, dow=True)
                if wf is None:
                    return None
                dow = wf
                seen_dow = True
            elif not seen_date and not is_dow_tok:
                dt = _date_to_cron(tok)
                if dt is None:
                    return None
                mon, dom, _y = dt
                seen_date = True
            else:
                return None
        else:
            return None
    # defaults: time 00:00:00, date *, weekday *
    minute = minute if minute is not None else "0"
    hour = hour if hour is not None else "0"
    dom = dom if dom is not None else "*"
    mon = mon if mon is not None else "*"
    dow = dow if dow is not None else "*"
    # cron dom/dow both restricted = OR semantics (matches systemd's AND? systemd: both
    # restricted -> AND? Actually systemd calendar: day-of-month AND day-of-week both
    # restricted fires when EITHER matches? systemd docs: "if both are specified, a match on
    # either triggers" -- same as cron. Good, semantics align.)
    return f"{minute} {hour} {dom} {mon} {dow}"


def _interval_seconds(spec: str) -> int | None:
    """A systemd timespan (`5min`, `1h 30min`, `90s`, `2d`) -> seconds, or None."""
    total = 0
    ok = False
    for m in re.finditer(r"(\d+)\s*(usec|msec|ms|us|µs|s|sec|secs|second|seconds|min|mins|minute|"
                         r"minutes|h|hr|hrs|hour|hours|d|day|days|w|week|weeks)\b", spec):
        n = int(m.group(1))
        u = m.group(2)
        mult = {"usec": 1e-6, "us": 1e-6, "µs": 1e-6, "msec": 1e-3, "ms": 1e-3,
                "s": 1, "sec": 1, "secs": 1, "second": 1, "seconds": 1,
                "min": 60, "mins": 60, "minute": 60, "minutes": 60,
                "h": 3600, "hr": 3600, "hrs": 3600, "hour": 3600, "hours": 3600,
                "d": 86400, "day": 86400, "days": 86400,
                "w": 604800, "week": 604800, "weeks": 604800}[u]
        total += n * mult
        ok = True
    return int(total) if ok and total > 0 else None


def _interval_to_cron(spec: str) -> str | None:
    """`OnUnitActiveSec=5min` -> `*/5 * * * *`. Only intervals that land on cron's minute
    grid AND divide a day/hour/minute boundary cleanly translate; the rest return None."""
    sec = _interval_seconds(spec)
    if sec is None or sec % 60:
        return None
    m = sec // 60
    if m < 60 and 60 % m == 0:
        return f"*/{m} * * * *" if m != 1 else "* * * * *"
    if m % 60 == 0:
        h = m // 60
        if h < 24 and 24 % h == 0:
            return f"0 */{h} * * *" if h != 1 else "0 * * * *"
        if h % 24 == 0:
            d = h // 24
            if d == 1:
                return "0 0 * * *"
            if d == 7:
                return "0 0 * * 0"   # a week is weekly, not "every 7th day-of-month"
            return None            # 2w/3w... have no cron expression
    return None


def _systemd_timer_spec(unit_dir: Path, unit: str) -> dict:
    """The timer's cadence directives + the service it activates, from the unit files."""
    t = _read_unit(unit_dir / unit)
    spec = {"calendars": list(t.get("OnCalendar", [])),
            "intervals": {k: v for k, v in
                          ((d, t[d][0]) for d in ("OnUnitActiveSec", "OnBootSec", "OnActiveSec",
                                                  "OnUnitInactiveSec") if t.get(d))},
            "service": (t.get("Unit", [None])[0] if t.get("Unit") else
                        (unit[:-6] + ".service" if unit.endswith(".timer") else unit + ".service"))}
    svc_path = unit_dir / spec["service"]
    s = _read_unit(svc_path)
    spec["service_found"] = svc_path.is_file()
    spec["exec_start"] = s.get("ExecStart", [])
    spec["exec_start_pre"] = s.get("ExecStartPre", [])
    spec["working_directory"] = (s.get("WorkingDirectory") or [None])[0]
    spec["environment_files"] = list(s.get("EnvironmentFile", []))
    spec["description"] = (s.get("Description") or [None])[0]
    return spec


def _clean_exec(argv_spec: str) -> str | None:
    """One ExecStart= value -> the command string, or None if it is not a plain command.

    systemd prefixes (`-` ignore-failure, `@` argv0 override, `+`/`!` privilege) are stripped;
    a value with no executable token returns None."""
    v = argv_spec.strip()
    while v and v[0] in "@+-!":
        v = v[1:].lstrip()
    return v or None


def _timer_cron(spec: dict) -> tuple[str | None, list[str]]:
    """Translate a timer spec to cron. Returns (cron|None, warnings)."""
    warns = []
    calendars = [c for c in spec["calendars"] if c.strip()]
    iv = spec["intervals"]
    periodic = []
    if "OnUnitActiveSec" in iv:
        periodic.append(("OnUnitActiveSec", iv["OnUnitActiveSec"]))
    if "OnUnitInactiveSec" in iv:
        warns.append("OnUnitInactiveSec is relative to the service going INACTIVE; it is not "
                     "translated -- review the cadence by hand")
    for one_shot in ("OnBootSec", "OnActiveSec"):
        if one_shot in iv:
            warns.append(f"{one_shot}={iv[one_shot]} is a one-shot offset, not a periodic cadence; "
                         "it has no cron expression and is recorded in the entrypoint only")
    cands = []
    for c in calendars:
        cron = _oncalendar_to_cron(c)
        cands.append((f"OnCalendar={c}", cron))
    for name, val in periodic:
        cands.append((name, _interval_to_cron(val)))
    if not cands:
        return None, warns + ["the timer declares no OnCalendar/OnUnitActiveSec cadence"]
    # multiple DISTINCT periodic specs fire on whichever comes first -- cron cannot say that
    good = {c for _n, c in cands if c}
    if len(good) > 1:
        return None, warns + ["the timer declares more than one distinct cadence "
                              f"({', '.join(sorted(good))}); pass --cron to choose"]
    if not good:
        return None, warns + ["no cadence could be translated to cron; pass --cron"]
    if len(calendars) > 1:
        warns.append(f"{len(calendars)} OnCalendar= lines; the first translatable one was used")
    return good.pop(), warns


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


_CRON_MACROS = {"@yearly": "0 0 1 1 *", "@annually": "0 0 1 1 *",
                "@monthly": "0 0 1 * *", "@weekly": "0 0 * * 0",
                "@daily": "0 0 * * *", "@midnight": "0 0 * * *",
                "@hourly": "0 * * * *"}


def _validate_cron(expr: str) -> str:
    """A --cron override must be a cron the kernel's own parser accepts, or the plan refuses it
    before anything is written."""
    from holon.execution import cron as _cron
    try:
        _cron.Cron(expr)
    except _cron.CronError as e:
        raise ValueError(f"--cron {expr!r} is not a valid 5-field cron: {e}") from None
    return expr


def internalize_plan(k, ref: str, *, cron: str | None = None,
                     command: str | None = None, unit_dir=None) -> dict:
    """The plan to convert one adopted foreign automation into a native schedule. Read-only.

    A plugin-tier row has no host unit to disable and is never internalized: the plan
    refuses it by name. For a `systemd-*` row the timer's `OnCalendar=`/`OnUnitActiveSec=` is
    translated to cron and the service's `ExecStart=` becomes the command, both read from the
    unit files under `unit_dir` (default: the real user/system unit dir); `--cron`/`--command`
    overrides win over anything parsed, and `warnings` names what internalizing would drop
    (`ExecStartPre=` guards, `EnvironmentFile=`, sibling-unit `systemctl` checks).
    """
    row = next((r for r in list_all(k) if r["ref"] == ref), None)
    if row is None:
        raise ValueError(f"no automation {ref!r}")
    if row["tier"] == "plugin":
        raise ValueError(f"{ref} is a plugin-tier row: it has no host unit to internalize")
    if row["tier"] != "adopted":
        raise ValueError(f"{ref} is already native (tier={row['tier']}); nothing to internalize")
    disposition = row.get("disposition") or "internalize-candidate"
    if disposition in ("permanent-systemd", "permanent-watchdog"):
        raise ValueError(
            f"{ref} is classified {disposition}"
            + (f" ({row.get('disposition_reason')})" if row.get("disposition_reason") else "")
            + ": the two-plane law keeps it on the operator plane — internalizing it would move "
              "operator-credential work into the agent user's reach. Revisit with `holon automation "
              f"classify {ref} --disposition internalize-candidate --reason '<why>'` only if the "
              "credential argument changed")
    backend = row["backend"]
    cadence = (row.get("cadence") or "").strip()
    warnings: list[str] = []
    workdir = None
    cron_out = ""
    command_out = row.get("command") or None
    raw_cadence = cadence

    if backend == "crontab":
        preflight_blocks = []
        if _CRON5.match(cadence):
            cron_out = cadence
        elif cadence in _CRON_MACROS:
            cron_out = _CRON_MACROS[cadence]
        if not command_out:
            parts = (row.get("unit") or "").split()
            if len(parts) > 5:
                command_out = " ".join(parts[5:])
    elif backend in ("systemd-user", "systemd-system"):
        if unit_dir is not None:
            udir = Path(unit_dir)
        elif backend == "systemd-user":
            udir = _systemd_user_dir()
        else:
            udir = Path("/etc/systemd/system")
        unit = row.get("unit") or ""
        spec = _systemd_timer_spec(udir, unit)
        if spec["calendars"] or spec["intervals"]:
            raw_cadence = raw_cadence or "; ".join(
                [f"OnCalendar={c}" for c in spec["calendars"]] +
                [f"{k}={v}" for k, v in spec["intervals"].items()])
        cron_out, tw = _timer_cron(spec)
        cron_out = cron_out or ""
        warnings += tw
        if not spec["service_found"]:
            warnings.append(f"service unit {spec['service']!r} not found under {udir}; "
                            "pass --command with the job's command")
        if not command_out:
            execs = [c for c in (_clean_exec(e) for e in spec["exec_start"]) if c]
            if len(execs) == 1:
                command_out = execs[0]
            elif len(execs) > 1:
                warnings.append(f"{len(execs)} ExecStart= lines (a oneshot); only the first is "
                                "carried -- fold the rest into --command if the job needs them")
                command_out = execs[0]
        for pre in spec["exec_start_pre"]:
            warnings.append(f"ExecStartPre= {pre!r}: a guard or setup step the native schedule "
                            "will NOT run -- fold it into --command if the job depends on it")
        for ef in spec["environment_files"]:
            warnings.append(f"EnvironmentFile={ef!r} is not carried into the operation; "
                            "export what the job needs inside --command")
        all_cmd = " ".join(spec["exec_start"] + spec["exec_start_pre"]).lower()
        if "systemctl" in all_cmd:
            warnings.append("the unit shells out to systemctl (a sibling-unit guard); internalizing "
                            "drops that check -- verify the dependency is handled another way")
        workdir = spec["working_directory"] or None
        preflight_blocks = _internalize_preflight(k, spec)
    else:
        warnings.append(f"backend {backend!r} is not a timer/crontab source; review by hand")
        preflight_blocks = []

    if cron:
        cron_out = _validate_cron(cron)
    if command:
        command_out = command
    return {
        "ref": ref, "backend": backend, "unit": row.get("unit"),
        "title": row.get("title") or ref, "purpose": row.get("purpose"),
        "dept": row.get("dept") or None, "cadence": raw_cadence, "cron": cron_out,
        "command": command_out, "workdir": workdir, "warnings": warnings,
        "cron_needs_review": bool(cadence or backend.startswith("systemd")) and not cron_out,
        "preflight_blocks": preflight_blocks,
        "entrypoint": str(_entrypoint_path(k.home.root, ref)),
        "proposed_operation": {"title": f"Internalized: {row.get('title') or ref}",
                               "lane": "script", "cron": cron_out or None,
                               "command": command_out, "workdir": workdir},
        "disable_command": _disable_command(backend, row.get("unit") or ""),
    }


def internalize(k, ref: str, *, approve: bool = False, cron: str | None = None,
                command: str | None = None, unit_dir=None) -> dict:
    """Convert one adopted foreign automation into a native operation + entrypoint, and
    (best-effort) disable the redundant host entry. The native schedule starts on approval.

    The host unit is disabled only after the native operation exists; a systemd disable
    that needs a real session is reported as a command for the operator, never faked.
    NOTHING is written when no cron can be resolved: an internalized schedule with no cadence
    is a silent dead job, so the plan refuses it and names --cron instead.
    """
    plan = internalize_plan(k, ref, cron=cron, command=command, unit_dir=unit_dir)
    if plan["preflight_blocks"]:
        raise ValueError(
            f"{ref}: the credential preflight refuses this internalization — the job's declared "
            "inputs are outside the agent user's reach, so the native schedule would die the "
            "2026-11-15 way (missing env, exit before work):\n  - "
            + "\n  - ".join(plan["preflight_blocks"])
            + "\nRemediation: `holon automation classify " + ref + " --disposition permanent-systemd "
              "--reason '<why>'`, bind a narrow [secrets.dept.<slug>] and rewrite the job to read "
              "the env var, or widen [isolation] reads on purpose. --dry-run shows the same blocks.")
    if not plan["cron"]:
        raise ValueError(
            f"{ref}: no cron could be resolved from {plan['backend']} {plan['unit']!r} "
            f"(cadence {plan['cadence'] or '(none)'!r}); pass --cron '<5 fields>' "
            "--command '<cmd>' and re-run")
    ep = Path(plan["entrypoint"])
    ep.parent.mkdir(parents=True, exist_ok=True)
    warn_lines = "".join(f"# WARNING: {w}\n" for w in plan["warnings"])
    ep.write_text(
        "# internalized by `holon automation internalize` -- the native schedule is the source of truth\n"
        f"# source: {plan['backend']} {plan['unit']}\n"
        f"# cadence: {plan['cadence'] or '(none readable)'}\n"
        + (f"# command: {plan['command']}\n" if plan.get("command") else "")
        + (f"# workdir: {plan['workdir']}\n" if plan.get("workdir") else "")
        + warn_lines
        + f"# disable the old entry: {plan['disable_command']}\n"
        f"title = {plan['title']!r}\n"
        f"cron = {plan['cron']!r}\n")
    # the native operation (script lane); its schedule starts on approval
    from holon.core.vocab import EXECUTIVE
    op = k.add_operation(plan["proposed_operation"]["title"], plan["purpose"] or "internalized",
                         dept=plan.get("dept") or EXECUTIVE, cron=plan["cron"] or None, lane="script",
                         command=plan["proposed_operation"]["command"],
                         workdir=plan.get("workdir"), task_class="operation")
    # the redundant host entry is disabled BEFORE the native schedule starts: the dual-pair guard
    # on `schedule enable` reads the host's own state, so approving first would refuse the very
    # schedule this call exists to create
    disabled = _try_disable(plan["backend"], plan["unit"] or "")
    if approve and plan["cron"]:
        plan_row = k.work.plan_for_approval(op["id"])
        k.work.decide(plan_row["id"], "approve", note="internalized from a foreign unit", recurring=True)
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
