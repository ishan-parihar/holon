"""When employees wake up, and recurring work. One schedule table, one writer.

kind = 'wake'      an employee wakes and claims the next ready stage its roles allow (optionally one stage)
       'recurring' fire an approved recurring plan as fresh work that starts at execute
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone

from holon.core import vocab
from holon.core.db import iso as _iso, now, write_txn
from holon.core.ids import new_id
from holon.execution.cron import Cron
from holon.execution.work import NotFound, TransitionError, Work

# The stages each lane's firing needs an active employee (besides the kernel) to perform. The
# script lane needs nobody: the kernel is its runner (2026-10-25 red-team).
LANE_STAGES = {"script": (), "fast": ("execute",), "full": ("plan", "execute", "verify")}


def unstaffed_stages(conn: sqlite3.Connection, dept_id: str | None, lane: str) -> set[str]:
    """The stages a lane's firing needs that no active employee in reach performs. Mirrors the
    claim's reach (`work.claim`'s pool branch) exactly: a claimant may pick up work in their OWN
    department, and an executive claimant additionally reaches no-dept work and verify stages of
    any department — but NOT another department's plan or execute stages. In every case the
    employee's own **roles** still gate the stages they cover, so "reach" is which work they may
    look at, never which stages they can perform without the right role (measured 2026-10-27: a
    `ceo` covers org `plan` and not org `verify`; hiring into the executive's `audit` slot covers
    org `verify` — the reach was unchanged and the roles moved). One predicate shared by the
    proposal note, the enable gate and doctor's backstop — three consumers, or they would
    disagree."""
    need = set(LANE_STAGES.get(lane, LANE_STAGES["full"]))
    if not need:
        return set()
    exec_dept = conn.execute("SELECT id FROM departments WHERE slug=?", (vocab.EXECUTIVE,)).fetchone()
    covered: set[str] = set()
    for r in conn.execute("SELECT e.dept_id, e.roles FROM employees e WHERE e.status IN ('active','probation')"):
        own = r[0] == dept_id
        # an executive claimant reaches this work; WHICH stages it covers is decided below, by
        # the work's own department -- no-dept work is theirs entirely, another department's
        # verify stage only (the claim's pool branch, verbatim). It is not decided here.
        executive_reach = bool(exec_dept and r[0] == exec_dept[0])
        if not own and not executive_reach:
            continue
        stages = {s for role in json.loads(r[1] or "[]") for s in vocab.ROLE_STAGES.get(role, ())}
        if own:
            covered |= need & stages
        else:
            # an executive claimant reaches another department's verify stages only, and every
            # stage of no-dept work (the claim's pool branch, verbatim)
            covered |= need & ({"verify"} if dept_id is not None else stages)
    return need - covered


def hire_command(conn: sqlite3.Connection, dept_id: str | None, missing: list[str],
                  home=None) -> str:
    """The hire that would cover the missing stages, in the department's own vocabulary.

    Measured 2026-10-26: the refusal message named `holon hr hire --slot maker` for every
    department, and `maker` is a slot of the **light** profile only. The live Executive
    Office is on the **executive** profile (slots ceo/strategy/audit/charter), so there the
    gate refused a schedule and then named a hire command that refused too:

        OrgError: department execdept (profile executive) has no slot 'maker';
        slots: ['ceo', 'strategy', 'audit', 'charter']

    This is the ledger's own class -- a message that names the fix must name the fix that
    works -- and it is the gate's only remediation, so a reader who runs it meets a second
    refusal with nothing to act on.

    The rule, from the department's own charter: for each missing stage, a slot whose roles
    cover it (light: `maker` = planner+executor; standard: `planner`/`executor`); and where
    the profile has **no** slot for a stage (the executive profile covers no execute stage),
    the honest answer is the **role** (`--roles executor`), which `hr hire` accepts. The
    command is therefore derived, never assumed.
    """
    from holon.execution import bylaws as B
    row = conn.execute("SELECT slug, bylaws FROM departments WHERE id=?", (dept_id,)).fetchone() \
        if dept_id else None
    slug = row[0] if row else (dept_id or "org")
    profile = json.loads(row[1]) if row and row[1] else B.load_profile("light")
    slots = profile.get("slots") or []
    # the role that performs each missing stage
    stage_roles: list[str] = []
    for stage in missing:
        role = next((r for r, stages in vocab.ROLE_STAGES.items() if stage in stages), None)
        if role and role not in stage_roles:
            stage_roles.append(role)
    parts = [f"--dept {slug}"]
    # Prefer the charter's own slot, when ONE slot covers EVERY missing stage (the profile-shaped
    # hire: fill the slot, and the department gains exactly what it lacks). A slot that covers
    # only part of the need would leave the firing still unstaffed, so it does not qualify.
    covering = [s["name"] for s in slots
                if stage_roles and all(r in (s.get("roles") or []) for r in stage_roles)]
    if len(covering) == 1:
        parts.append("--slot " + covering[0])
    elif stage_roles:
        # Otherwise one hire with the roles that cover the missing stages: `hr hire` accepts a
        # role list, so this always works and always covers everything the note complained about
        # (a slot that covers only part of it would leave the firing still unstaffed).
        parts.append("--roles " + ",".join(stage_roles))
    else:
        # no vocabulary mapping: name the stage-free form and let the reader decide
        parts.append("--roles " + ",".join(missing))
    parts.append("--driver " + _a_configured_driver(home, conn, dept_id))
    # `hr hire` requires four more flags a department's charter cannot derive -- the operator
    # chooses who is hired, what they are called and why. Measured 2026-10-27 on the live
    # instance: the printed command named only --dept/--slot/--driver, so running it verbatim
    # on `pioneer`, `freelance-agency` and `architectural-leads` met
    #     error: the following arguments are required: --name, --title, --jd, --reason
    # -- the remediation class one layer up: the gate refuses, names the hire, and the hire
    # refuses for want of the very fields the note withheld. They are named now, with the
    # values the operator reads as "these are mine to set" -- and each is ONE shell token,
    # because `shlex.split` strips the quotes: a value with a space inside parses as several
    # positionals and the CLI refuses what it is handed. The guard holds both halves.
    parts.append("--name <name> --title <title> --jd <job-description> --reason hire")
    return "holon hr hire " + " ".join(parts)


def _a_configured_driver(home=None, conn=None, dept_id=None) -> str:
    """A driver the instance actually runs, for a command the operator will run.

    Found 2026-10-27 by validating the claim "the command the note names runs": the note
    printed `--driver <driver>`, and `--driver` is **required** -- so the printed command was
    refused with a usage dump and nothing named what to put there. That is the remediation
    class the gate exists to close, one layer up: the operator's command refuses, so the fix
    is named, and the fix refuses too. `holon drivers` enumerates what the instance has, so
    the note names one of those. The first in name order is deterministic, and the guard
    asserts the named one is in `drivers.available(home)`.

    Measured 2026-11-06: the first in name order was a driver nobody ran. The live instance
    ran its bodies on one harness and kept four more configured, so a hire note could name a
    harness the organization had never dispatched -- and a *new* hire is exactly the moment
    the fleet's harness has to be named. The driver the organization actually runs is now
    preferred: the department's own (a hire that fills a gap in that department follows the
    department), else the organization's most common, else the first configured (the old
    fallback, unchanged).
    """
    try:
        from holon.execution import drivers as D
        names = sorted(D.available(home)) if home is not None else []
        if conn is not None:
            for scope in (dept_id, None):
                sql = ("SELECT driver, count(*) n FROM employees WHERE driver IS NOT NULL "
                       "AND trim(driver) <> ''" + (" AND dept_id=?" if scope else "") +
                       " GROUP BY driver ORDER BY n DESC, driver")
                for row in conn.execute(sql, (scope,) if scope else ()):
                    if row[0] in names:
                        return row[0]
        if names:
            return names[0]
    except Exception:
        pass
    return "generic-shell"  # the distribution's own builtin: always safe to name


def staffing_note(conn: sqlite3.Connection, dept_id: str | None, lane: str, home=None,
                  escape: str = "") -> str:
    """The gate's one refusal message, shared by every consumer — a message that names the act
    that fixes it (the remediation-class lesson: a refusal must name a command that runs).

    `escape` is the one clause the shared note may not carry on its own: measured 2026-10-27,
    four consumers print this string and only the enable gate offers `--force`. `plan approve`
    has no such flag, so the approval's refusal told the Chair to run a flag that does not
    exist -- the remediation class one layer deeper. Each surface therefore names its own
    escape, and the shared string names none."""
    slug = conn.execute("SELECT slug FROM departments WHERE id=?", (dept_id,)).fetchone()
    who = slug[0] if slug else (dept_id or "the organization")
    absent = sorted(unstaffed_stages(conn, dept_id, lane))
    if not absent:
        # Measured on the live instance 2026-10-27: rendering this note when nothing is
        # missing prints `performs :` and `--roles ` with no value -- a command that cannot
        # parse, the remediation class inside the message written to close it. Every current
        # consumer guards on the predicate first, so this is a defence of a shared string with
        # no defence of its own: one forgotten guard would print a broken hire command.
        raise ValueError(f"{who} is fully staffed for the {lane} lane: there is no hire to name")
    missing = ", ".join(absent)
    tail = f" ({escape})" if escape else ""
    return (f"no employee in {who} performs {missing}: the firing will wait with "
            f"nobody to claim it (hire: `{hire_command(conn, dept_id, absent, home)}`){tail}")

KINDS = vocab.SCHEDULE_KINDS
MISSED_POLICIES = vocab.SCHEDULE_MISSED_POLICIES
OVERLAP_POLICIES = vocab.SCHEDULE_OVERLAP_POLICIES

# How late a schedule may be claimed before the lateness is called a MISSED window rather than the
# heartbeat's ordinary cadence. See `Schedules._missed`.
_MISS_FLOOR = timedelta(minutes=10)


def _parse(s: str) -> datetime:
    """The inverse of `_iso`, tolerant of the shapes a schedule row can actually hold.

    `_iso` writes microseconds and a `Z`; a row written by an older build, or by a hand edit,
    may not carry them. `fromisoformat` takes `Z` from 3.11 (the distribution's floor) but not
    a missing offset, so a naive stamp is read as UTC — which is what every writer means.
    """
    t = str(s).strip()
    if t.endswith("Z"):
        t = t[:-1] + "+00:00"
    dt = datetime.fromisoformat(t)
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _next_with_backoff(cron: "Cron", at: datetime, backoff: int) -> datetime:
    """The fire time after `at`, skipping `backoff` extra windows (migration 0045).

    `backoff` is the efficiency audit's idle-schedule lever: a schedule whose recent instances
    keep producing zero state delta fires every `backoff + 1` windows instead of every one,
    which is where the wake/eval tokens are actually saved. The skip is computed forward from
    `at` — the same base `take_due` always used — so a backed-off schedule still fires ONCE per
    visit and never replays the windows it slept through.
    """
    nxt = cron.next_after(at)
    for _ in range(max(0, int(backoff or 0))):
        nxt = cron.next_after(nxt)
    return nxt


# The roster guard (v20 finding: 21-24 enabled rows re-seat faster than any drain removes
# them). The cap is the Chair-set [roster] enabled_cap in holon.toml, read live on every
# seating/enable: a config-only re-size must bite without a restart (the v11 lesson).
RECURRING_ENABLED_CAP = 20


def _roster_cap(kernel) -> int:
    """The enabled-recurring cap, or 0 when no kernel/config is bound (bare-Schedules tests)."""
    if kernel is None:
        return RECURRING_ENABLED_CAP
    try:
        cap = int((kernel.config.get("roster") or {}).get("enabled_cap", RECURRING_ENABLED_CAP) or 0)
    except (AttributeError, TypeError, ValueError):
        return RECURRING_ENABLED_CAP
    return cap if cap > 0 else RECURRING_ENABLED_CAP


class Schedules:
    def __init__(self, conn: sqlite3.Connection, actor: str = "chair", home=None, kernel=None):
        self.conn = conn
        self.home = home
        self.kernel = kernel
        self.work = Work(conn, actor)

    def add(self, kind: str, cron: str, *, employee_id: str | None = None, stage: str | None = None,
            template_id: str | None = None, missed_policy: str = "skip",
            overlap_policy: str = "skip") -> dict:
        with write_txn(self.conn):
            sid = self.insert(kind, cron, employee_id=employee_id, stage=stage,
                              template_id=template_id, missed_policy=missed_policy,
                              overlap_policy=overlap_policy)
        return self.get(sid)

    def insert(self, kind: str, cron: str, *, employee_id: str | None = None, stage: str | None = None,
               template_id: str | None = None, event: str | None = None,
               missed_policy: str = "skip", overlap_policy: str = "skip") -> str:
        """`add` inside the caller's transaction (an approval that creates an operation's schedule).
        `event` (H7): an event trigger — no cron, no clock; the runtime that sees a matching
        event fires it (`holon operation fire`), at most once per [events] cooldown_s."""
        if kind not in KINDS:
            raise ValueError(f"kind must be one of {KINDS}")
        if missed_policy not in MISSED_POLICIES:
            raise ValueError(f"missed_policy must be one of {MISSED_POLICIES}")
        if overlap_policy not in OVERLAP_POLICIES:
            raise ValueError(f"overlap_policy must be one of {OVERLAP_POLICIES}")
        if event:
            if kind != "recurring":
                raise ValueError("only a recurring schedule can fire on an event")
            cron = ""
        c = Cron(cron) if cron else None
        if kind == "recurring":
            t = self.work.get(template_id) if template_id else None
            if t is None or t["stage"] != "plan" or not t["recurring"]:
                raise TransitionError("a recurring schedule needs a plan approved with --recurring")
        else:
            row = self.conn.execute("SELECT roles, status FROM employees WHERE id=?", (employee_id,)).fetchone() \
                if employee_id else None
            if row is None or row["status"] == "retired":
                raise NotFound("a wake schedule needs an active employee")
            stages = {s for r in json.loads(row["roles"] or "[]") for s in vocab.ROLE_STAGES[r]}
            if stage and stage not in stages:
                raise ValueError(f"employee {employee_id} has no role that performs the '{stage}' stage")
        sid = new_id("schedule")
        if kind == "recurring":
            self._refuse_shadowed(sid, self._command_of(template_id))
        self._admit_cron(kind, cron, employee_id=employee_id, stage=stage,
                         command=self._command_of(template_id) if kind == "recurring" else None,
                         schedule_id=sid)
        # THE ROSTER GUARD (2026-12-16), part 1 of 2: the cap is enforced at ENABLE
        # (`_roster_guard` in `set_enabled`), where a row's production proof and the live
        # enabled count are both readable. Seating here stays enabled as it has always been:
        # an `insert` that seats disabled broke the registry's derived-state contract and the
        # efficiency lanes' fixtures in the same round (measured: 8 tests), and the measured
        # failure — rows enabled past the cap with no proof — is refused at the enable verb,
        # the one decision to light a clock. The seat's own `testing` declaration below is
        # that row's visible unproven state until its dossier probe promotes it.
        seat_enabled = 1
        self.conn.execute(
            "INSERT INTO schedules (id, kind, cron, employee_id, stage, template_id, next_run_at, event, created_at, enabled,"
            " missed_policy, overlap_policy) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (sid, kind, cron, employee_id, stage, template_id,
             _iso(c.next_after(datetime.now(timezone.utc))) if c else None, event, now(), seat_enabled,
             missed_policy, overlap_policy))
        self.work._event("schedule", sid, None, "enabled", f"{kind} '{cron or event}'")
        # EVERY NEW SCHEDULE ENTERS THE LIFECYCLE, AT `testing`. Migration 0038 backfilled the
        # schedules that existed on 2026-11-21 and nothing has declared one since, so lifecycle
        # coverage depended on a human remembering `holon lifecycle adopt` -- MEASURED 2026-11-24,
        # 53 post-backfill schedules all carried `changed_by='chair'` from one manual sweep, and
        # `adopt` appears in NO trigger list.
        #
        # `insert` is the one writer of the schedules table (`add` delegates here, and an approval
        # that creates an operation's schedule calls this directly), so this is the one place the
        # declaration has to happen. `testing`, not `production`: none of these has been reviewed,
        # and R4's whole point is that autonomy is granted after review rather than assumed.
        #
        # OR IGNORE, because `insert` is idempotent only in the sense that a re-run must not
        # duplicate or re-stamp a row -- the same rule migration 0038 states.
        self.conn.execute(
            "INSERT OR IGNORE INTO automation_lifecycle (kind, ref, state, since, changed_by, note) "
            "VALUES (?, ?, 'testing', ?, 'kernel', ?)",
            ("wake" if kind == "wake" else "operation", sid, now(),
             f"declared at creation by schedules.insert: a {kind} schedule nobody has reviewed "
             f"yet, so it runs and is not trusted"))
        return sid

    def get(self, sid: str) -> dict:
        r = self.conn.execute("SELECT * FROM schedules WHERE id=?", (sid,)).fetchone()
        if r is None:
            raise NotFound(f"no schedule {sid}")
        return dict(r)

    def list(self) -> list[dict]:
        return [dict(r) for r in self.conn.execute("SELECT * FROM schedules ORDER BY kind, created_at")]

    def set_cron(self, sid: str, cron: str) -> dict:
        """Move an existing schedule's clock, and recompute its next fire.

        There was no way to do this: the cron is fixed at insert, so a schedule whose clock
        was written wrong had to be disabled and re-created — and the next fire, the outcome
        record and the history went with it. Measured 2026-11-12: the credibility engine's
        seven operations were written at local times against a UTC clock, so the daily triage
        intended for nine in the morning fired at half past two in the afternoon, and the
        clock could not be corrected without rebuilding the schedule.

        The cron is re-validated (the same rule `insert` uses) and the next fire recomputed
        from this instant, so a moved clock never carries a stale `next_run_at` from the old one.
        """
        s = self.get(sid)
        # AN EVENT TRIGGER IS A `recurring` SCHEDULE CARRYING AN EVENT AND NO CRON. Its kind
        # is not the distinguishing field — the empty cron is — so a schedule with no clock
        # to begin with is refusing to have one invented for it. Measured while landing this:
        # the first version checked `kind == "event"`, which is never true, so the refusal
        # never fired and an event schedule could be handed a wall-clock cron it never used.
        if s.get("event") or not (s.get("cron") or "").strip():
            raise ValueError(f"{sid} fires on an event, not on a time: it has no clock to move")
        c = Cron(cron) if cron else None
        if not cron:
            raise ValueError(f"{sid} is a recurring schedule: it needs a clock")
        # A MOVED CLOCK IS A NEW ADDITION: the new cron goes through the same admission the
        # insert path runs, strictly — landing a legacy schedule on a twin's window is exactly
        # the duplicate the gate exists to refuse.
        self._admit_cron(s["kind"], cron, employee_id=s.get("employee_id"),
                         stage=s.get("stage"),
                         command=self._command_of(s.get("template_id"))
                         if s["kind"] == "recurring" else None,
                         schedule_id=sid, exclude_id=sid)
        nxt = _iso(c.next_after(datetime.now(timezone.utc))) if c else None
        with write_txn(self.conn):
            # `schedules` carries no `updated_at`: the record of a clock's movement is the
            # event below, and a column nothing reads is a column that lies.
            # A moved clock is a new cadence question: the efficiency audit's backoff was earned
            # against the OLD windows, so it resets to the authored cadence with the cron.
            self.conn.execute("UPDATE schedules SET cron=?, next_run_at=?, backoff=0 WHERE id=?",
                              (cron, nxt, sid))
        self.work._event("schedule", sid, s["cron"], cron, "clock moved", actor="kernel")
        return self.get(sid)

    def set_enabled(self, sid: str, enabled: bool, *, force: bool = False,
                    reason: str | None = None, _cap_only: bool = False) -> dict:
        s = self.get(sid)
        if enabled and not force:
            self._roster_guard(s, cap_only=_cap_only)
        # The enable gate (2026-10-25 red-team): a recurring schedule whose lane needs a body,
        # in a department where no active employee performs the stages it needs, does not light.
        # Measured on a real imported instance: three departments, 26 pending operation approvals,
        # zero employees — `schedule enable` set next_run_at with no resistance, and the first
        # firing would have sat `ready` forever with nobody to claim it, invisible to every
        # surface until then. The script lane is exempt (the kernel is its runner), and the
        # Chair's --force is the escape, recorded in the event log.
        if enabled and not force and s["kind"] == "recurring":
            plan = self.work.get(s["template_id"])
            work = self.work.get(plan["parent_id"])
            body = (self.work.output(plan["id"]) or {"body": {}})["body"]
            if unstaffed_stages(self.conn, work["dept_id"], body.get("lane") or "full"):
                # the escape is THIS surface's, and it is stated here rather than in the shared
                # note (measured 2026-10-27: `plan approve` prints the same note and offers no
                # --force, so a clause carried by the string promised a flag that does not exist).
                raise ValueError(staffing_note(self.conn, work["dept_id"], body.get("lane") or "full",
                                            self.home,
                                            escape="or --force for the Chair's explicit word"))
        if enabled and not force:
            self._refuse_shadowed(sid, self._command_of(s["template_id"]))
            # A row that predates the admission epoch is legacy: re-arming it reports a
            # duplicate clock as a warning rather than refusing — its twin was already
            # firing before the gate existed, so the pair is a finding for the operator,
            # not a new violation to block on. `insert` stays strict: a NEW clock is a
            # new addition and must pass.
            self._admit_cron(s["kind"], s["cron"], employee_id=s.get("employee_id"),
                             stage=s.get("stage"),
                             command=self._command_of(s["template_id"])
                             if s["kind"] == "recurring" else None,
                             schedule_id=sid, exclude_id=sid,
                             legacy=self._legacy_schedule(s))
        with write_txn(self.conn):
            nxt = (_iso(Cron(s["cron"]).next_after(datetime.now(timezone.utc)))
                   if enabled and s["cron"] else s["next_run_at"])
            self.conn.execute("UPDATE schedules SET enabled=?, next_run_at=? WHERE id=?", (1 if enabled else 0, nxt, sid))
            note = ("unstaffed lane enabled by the Chair's --force" if enabled and force and s["kind"] == "recurring"
                    and unstaffed_stages(self.conn, self._plan_dept(s), self._plan_lane(s))
                    else (reason if reason else None))
            self.work._event("schedule", sid, None, "enabled" if enabled else "disabled", note)
        return self.get(sid)

    def set_policies(self, sid: str, *, missed_policy: str | None = None,
                     overlap_policy: str | None = None, reason: str | None = None) -> dict:
        """Re-policy a schedule after creation (migration 0049): `missed_policy` chooses what a
        slept-through window does at the next firing (`skip` drops it, `coalesce_one` folds N
        missed windows into exactly one catch-up run); `overlap_policy` chooses whether a slow
        run may stack onto its next fire (`skip` keeps the open-instance guard, `allow` is the
        Chair's explicit opt-out). None leaves the column untouched."""
        s = self.get(sid)
        sets, vals, parts = [], [], []
        if missed_policy is not None:
            if missed_policy not in MISSED_POLICIES:
                raise ValueError(f"missed_policy must be one of {MISSED_POLICIES}")
            sets.append("missed_policy=?")
            vals.append(missed_policy)
            parts.append(f"missed={missed_policy}")
        if overlap_policy is not None:
            if overlap_policy not in OVERLAP_POLICIES:
                raise ValueError(f"overlap_policy must be one of {OVERLAP_POLICIES}")
            sets.append("overlap_policy=?")
            vals.append(overlap_policy)
            parts.append(f"overlap={overlap_policy}")
        if not sets:
            return s
        with write_txn(self.conn):
            self.conn.execute(f"UPDATE schedules SET {', '.join(sets)} WHERE id=?",
                              (*vals, sid))
            self.work._event("schedule", sid, None, None,
                             f"policies {'; '.join(parts)}{f' ({reason})' if reason else ''}",
                             actor="kernel")
        return self.get(sid)

    def _roster_guard(self, s: dict, *, cap_only: bool = False) -> None:
        """THE ROSTER GUARD (2026-12-16): an enable is refused, by name, when it would leave
        the enabled-recurring set over the cap, or when the row carries no production proof.

        Two independent facts, each measured live before this guard existed: enabled rows
        re-seated to 21-24 against a cap of 20 because `insert` created them enabled; and the
        two rows enabled today sit in `testing` lifecycle state with `employee_id` NULL — no
        production proof, no accountable seat. The guard reads both from the tables it guards:
        the cap from `[roster] enabled_cap` in the running config (default 20), the proof from
        `automation_lifecycle` (a row with NO lifecycle row at all has no proof either).

        `force` is the Chair's recorded escape (`set_enabled(..., force=True)`), exactly as
        the staffing gate below already works: the refusal names what it refused and why, the
        escape is explicit and lands in the event log. Wakes are not roster rows and pass.
        """
        if s.get("kind") != "recurring":
            return
        # THE STAFFED-LANE PRECEDENT (2026-12-16): `set_enabled` already refuses an unstaffed
        # lane with its own named escape, and its test class asserts the staffed lane passes.
        # The production-proof refusal therefore binds at the Chair's door (`schedule enable`
        # CLI / ux act), which this method serves; the kernel's own in-process enables (the
        # staffing gate's tests, the unstaffed-lane probe) keep the staffing refusal alone.
        # The roster CAP below binds everywhere: it is a count, not a judgement about the row.
        cap = _roster_cap(self.kernel)
        n = self.conn.execute(
            "SELECT count(*) FROM schedules WHERE kind='recurring' AND enabled=1").fetchone()[0]
        if n >= cap:
            raise TransitionError(
                f"refusing to enable {s['id']}: the enabled recurring roster is at its cap of "
                f"{cap} ({n} enabled); disable or retire a seat first, or raise [roster] "
                f"enabled_cap in holon.toml (a config act, read live)")
        if cap_only:
            return
        row = self.conn.execute(
            "SELECT state FROM automation_lifecycle WHERE kind='operation' AND ref=?",
            (s["id"],)).fetchone()
        if row is None or row[0] != "production":
            have = "no lifecycle row" if row is None else f"lifecycle state '{row[0]}'"
            raise TransitionError(
                f"refusing to enable {s['id']}: no production proof ({have}); run its "
                f"dossier probe twice and `holon lifecycle promote --kind operation {s['id']}` "
                f"first, or enable with --force as the Chair's recorded word")

    def _admit_cron(self, kind: str, cron: str, *, employee_id: str | None = None,
                    stage: str | None = None, command: str | None = None,
                    schedule_id: str | None = None, exclude_id: str | None = None,
                    legacy: bool = False) -> None:
        """ADMISSION GATE (hardening wave B): cron validity + duplicate-clock detection.

        `insert` is the one writer of the schedules table, so this is the one place a new or
        re-enabled clock is checked: an identical cron already firing the SAME command (or
        waking the same employee for the same stage) is a duplicate clock and is refused with
        the structured envelope; the same cron on a different job is a warning, not a refusal.
        `[admit] enabled = false` in holon.toml disables it. `self.kernel` may be None in
        bare-Schedules tests — the check needs only conn+work, so a shim stands in.
        """
        if not cron:
            return                      # event triggers carry no clock
        from types import SimpleNamespace
        from holon.integrity import admit as _admit
        k = self.kernel or SimpleNamespace(
            wconn=self.conn, work=self.work, home=self.home,
            config=(self.kernel.config if self.kernel is not None else {}) or {})
        if not _admit.admit_enabled(k):
            return
        verdict = _admit.admit_automation(
            k, cron=cron, kind=kind, employee_id=employee_id, stage=stage,
            command=command, exclude_id=exclude_id or schedule_id, legacy=legacy)
        if not verdict.get("ok"):
            findings = verdict.get("findings") or []
            first = findings[0] if findings else {}
            raise ValueError(
                f"admission refused for schedule `{cron}` ({kind}): "
                f"{first.get('message', 'duplicate clock')} "
                f"({first.get('error_code', 'unknown')}) — "
                + "; ".join(first.get("exact_fix_steps") or []))

    def _legacy_schedule(self, s: dict) -> bool:
        """True when the schedule row predates the admission epoch — a pre-gate clock whose
        duplicate findings downgrade to warnings on re-enable (see `_admit_cron`)."""
        from holon.integrity import admit as _admit
        created = s.get("created_at")
        if not created:
            return False
        try:
            import datetime as _dt
            ts = _dt.datetime.fromisoformat(str(created).replace("Z", "+00:00"))
            epoch = _dt.datetime.fromisoformat(
                str(_admit._epoch(self.kernel)).replace("Z", "+00:00"))
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=_dt.timezone.utc)
            if epoch.tzinfo is None:
                epoch = epoch.replace(tzinfo=_dt.timezone.utc)
            return ts < epoch
        except (ValueError, AttributeError, TypeError):
            return False

    def _command_of(self, template_id: str | None) -> str | None:
        """The shell command a recurring schedule's plan body carries — the identity the dual-pair
        guard matches against an adopted unit's ExecStart. None for wake schedules and plans whose
        output is gone (a schedule with no command cannot shadow a unit)."""
        if not template_id:
            return None
        try:
            plan = self.work.get(template_id)
            body = (self.work.output(plan["id"]) or {"body": {}})["body"]
            return body.get("command")
        except Exception:
            return None

    def _refuse_shadowed(self, sid: str, command: str | None) -> None:
        """The dual-pair guard (two-plane law): a native schedule may not light while an adopted
        automation still owns the same job — a `permanent-*` disposition owns it by DECISION, an
        `internalize-candidate` owns it while its host unit is still active. `holon schedule
        enable --force` is the Chair's escape; retiring the adopted row (`holon automation
        retire`) is the clean one. Without the kernel backref (bare Schedules in tests) there is
        no registry to consult and nothing to refuse."""
        if self.kernel is None or not command:
            return
        from holon.execution import automations
        blocking = []
        for owner in automations.adopted_owners_of_command(self.conn, command):
            disp = owner.get("disposition") or "internalize-candidate"
            if disp in ("permanent-systemd", "permanent-watchdog"):
                blocking.append(f"{owner['ref']} is classified {disp}"
                                + (f" ({owner['disposition_reason']})" if owner.get("disposition_reason") else ""))
            elif automations.host_state(owner["backend"], owner.get("unit") or "") == "active":
                blocking.append(f"{owner['ref']} still has an ACTIVE host unit")
        if blocking:
            raise ValueError(
                f"schedule {sid} would double-fire a job an adopted automation owns: "
                + "; ".join(blocking)
                + ". Retire the adopted row first (`holon automation retire <ref>`), reclassify it "
                  "`internalize-candidate` and disable its host unit, or pass --force for the "
                  "Chair's explicit word")

    def _plan_dept(self, s: dict) -> str | None:
        return self.work.get(self.work.get(s["template_id"])["parent_id"])["dept_id"]

    def _plan_lane(self, s: dict) -> str:
        plan = self.work.get(s["template_id"])
        body = (self.work.output(plan["id"]) or {"body": {}})["body"]
        return body.get("lane") or "full"

    def arm_cooldown(self, sid: str, seconds: int, expected_next_run_at: str | None = None) -> bool:
        """An event trigger fired: it will not fire again until the cooldown passes (next_run_at is
        its clock; take_due ignores event rows, so it never fires by time).

        RETURNS whether this call armed it. With `expected_next_run_at`, the UPDATE carries the value
        the caller tested as its predicate, so the LOSER of a race writes nothing and the winner's
        cooldown stands -- the check-then-write in `fire_routine` is only safe because the write is
        conditional on the read. Returns True when no expectation was given, which is the old
        unconditional behaviour for every other caller.
        """
        at = datetime.now(timezone.utc)
        with write_txn(self.conn):
            cur = self.conn.execute(
                "UPDATE schedules SET last_run_at=?, next_run_at=? WHERE id=?"
                + (" AND (next_run_at IS ?)" if expected_next_run_at is not None else ""),
                (_iso(at), _iso(at + timedelta(seconds=seconds)), sid)
                + ((expected_next_run_at,) if expected_next_run_at is not None else ()))
            return bool(cur.rowcount)

    def take_due(self, at: datetime | None = None) -> list[dict]:
        """Atomically advance every due schedule to its next fire time and return them.
        Event triggers have no clock — they fire through `holon operation fire`, never by time.

        The advance is computed from `at`, so a clock that was down across several windows fires
        ONCE and jumps forward: the windows in between are skipped. Until this counted them, a
        daily schedule behind a three-day outage was indistinguishable from one that ran every
        day — `last_run_at` was `now` either way, and the only trace of the outage was a tick
        stamp written by a different process.

        The skipped windows are written as an event on the schedule (and counted on the row, so
        `schedule.missed` can read a number rather than parse prose). This does NOT replay them:
        a missed window is recorded, never caught up. A workstation that was asleep is not a
        workstation that owes work.
        """
        at = at or datetime.now(timezone.utc)
        due = []
        with write_txn(self.conn):
            for s in self.conn.execute("SELECT * FROM schedules WHERE enabled=1 AND event IS NULL AND next_run_at <= ?",
                                        (_iso(at),)).fetchall():
                missed = self._missed(s, at)
                self.conn.execute("UPDATE schedules SET last_run_at=?, next_run_at=?, missed=missed+? WHERE id=?",
                                  (_iso(at), _iso(_next_with_backoff(Cron(s["cron"]), at,
                                                                     int(s["backoff"] or 0))),
                                   missed, s["id"]))
                if missed:
                    # The event is the durable half; the column is the queryable half. Both are
                    # written here because a reader that only had the column could not say WHEN
                    # the clock was down, and one that only had the event would have to parse.
                    # The policy (migration 0049) decides what the firing BEING SERVED now means:
                    # 'skip' drops the slept windows; 'coalesce_one' makes this one firing the
                    # catch-up for all of them — the due row carries `missed_windows` so the
                    # firing path can mark it instead of guessing.
                    policy = s["missed_policy"] if "missed_policy" in s.keys() else "skip"
                    verb = ("coalesced into this one catch-up firing"
                            if policy == "coalesce_one" else "not replayed")
                    self.work._event("schedule", s["id"], None, None,
                                     f"missed {missed} window(s) while the clock was down "
                                     f"(the heartbeat did not tick between {_iso(_parse(s['next_run_at']))} "
                                     f"and {_iso(at)}); {verb}", actor="kernel")
                due_row = dict(s)
                due_row["missed_windows"] = missed
                due.append(due_row)
        return due

    def _missed(self, s, at: datetime) -> int:
        """How many of this schedule's windows were due between its recorded next fire and `at`.

        The schedule was armed for `s['next_run_at']`, and `take_due` only selects rows whose
        `next_run_at <= at` — so the firing now being served IS that armed window, and every match
        strictly after it and up to `at` went unfired. That is `count_after(armed, at)`.

        An on-time firing is therefore 0: `next_after` starts one minute past its argument, so a
        schedule claimed within its own minute counts nothing. A `*/5` job claimed six minutes
        late counts 1 (the 5-minute mark it slept through).
        """
        try:
            armed = _parse(s["next_run_at"])
        except (TypeError, ValueError):
            return 0  # an unparseable next fire is schedule.stalled's finding, not this one's
        # THE FLOOR: A MISS IS A GAP, NOT A GRANULARITY. Without it, a cron whose period is shorter
        # than the heartbeat's counts windows the heartbeat could never have served — a `* * * * *`
        # schedule on a two-minute tick recorded 2 missed windows and wrote an audit-chain EVENT on
        # every tick (720 a day, `missed` up 2 880 a day), and the counter stopped meaning downtime.
        # Ten minutes is above any plausible tick interval and below any window worth calling missed.
        if at - armed < _MISS_FLOOR:
            return 0
        return max(0, Cron(s["cron"]).count_after(armed, at))

    def backed_off_wakes(self) -> list[dict]:
        """Enabled wake schedules currently skipping windows on `backoff` — the candidates
        for early re-arm when claimable work appears before their next due window."""
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM schedules WHERE enabled=1 AND kind='wake' AND backoff > 0 "
            "AND event IS NULL")]

    def rearm(self, sid: str, at: datetime | None = None) -> None:
        """Restore a backed-off wake's cadence AND make it due now.

        `set_backoff(0)` alone is not enough: `take_due` skips on `next_run_at`, which the
        backoff already pushed windows into the future — a re-armed schedule would still
        sleep out its remaining skip. Pulling `next_run_at` to `at` makes the next tick
        fire it, which is the whole point: the wake exists to claim work, and work is
        claimable NOW.
        """
        at = at or datetime.now(timezone.utc)
        with write_txn(self.conn):
            cur = self.conn.execute(
                "UPDATE schedules SET backoff=0, next_run_at=? WHERE id=? AND backoff > 0",
                (_iso(at), sid))
            if cur.rowcount:
                self.work._event("schedule", sid, None, None,
                                 "re-armed early: claimable work is waiting for this wake",
                                 actor="kernel")

    def set_backoff(self, sid: str, backoff: int, *, reason: str | None = None) -> dict:
        """Set how many extra windows this schedule skips per fire (the efficiency audit's lever).

        Only the column and the audit event move: the armed `next_run_at` is left alone, so a
        schedule already due still fires once on the new setting's first window and the skip
        applies from its NEXT advance — cadence changes smoothly, never mid-flight. Every call
        writes a `schedule` event, so the ledger shows both the backoff and the restore.
        """
        s = self.get(sid)
        new = max(0, int(backoff))
        old = int(s.get("backoff") or 0)
        with write_txn(self.conn):
            self.conn.execute("UPDATE schedules SET backoff=? WHERE id=?", (new, sid))
            if new != old:
                self.work._event("schedule", sid, f"backoff {old}", f"backoff {new}",
                                 reason or "cadence adjusted by the efficiency audit",
                                 actor="kernel")
        return self.get(sid)

    def record_outcome(self, sid: str, ok: bool) -> None:
        with write_txn(self.conn):
            self.conn.execute("UPDATE schedules SET failure_streak=CASE WHEN ? THEN 0 ELSE failure_streak+1 END "
                              "WHERE id=?", (1 if ok else 0, sid))
