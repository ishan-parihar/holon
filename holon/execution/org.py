"""The organization: departments, employees, approval authority, and evidence-based reviews.

Every org term is bound to data here (INTENT.md, law 3):
  department  -> departments row (+ memory scope dept:<slug>)
  HOD         -> departments.head_id
  employee    -> employees row (+ memory scope emp:<id>), persistent across tasks and harnesses
  hire / fire -> create / retire with reason; a successor inherits the predecessor's memory scope
  role / slot -> employees.roles (the six standard roles) filling the slots of the department's bylaws profile
  authority   -> authority rows; earned and lost from verified outcomes, never from self-report
  review      -> computed from runs, stage outputs and audit samples (no stored counters to drift)
"""

from __future__ import annotations

import json
import sqlite3
from typing import TYPE_CHECKING

from holon.core.db import log_event, now, write_txn
from holon.core.ids import new_id
from holon.core.vocab import CHAIR, EXECUTIVE
from holon.execution import autonomy
from holon.execution import bylaws

if TYPE_CHECKING:  # the type only: importing Home at runtime would be a cycle
    from holon.core.paths import Home


class OrgError(RuntimeError):
    pass


CHAIR_MAX = 4


def approver_ref(employee_id: str) -> str:
    return f"emp:{employee_id}"


def normalize_authority_subject(subject: str) -> str:
    """Canonical authority subject key: `chair` stays `chair`, employee IDs become `emp:<id>`.

    Collapses bare IDs (`emp_01M5...`) and double-prefixed forms (`emp:emp:...`) so reads,
    writes, and demotions always hit a single row per principal.
    """
    s = (subject or "").strip()
    if not s or s == CHAIR:
        return s
    if s.startswith("emp:"):
        while s.startswith("emp:"):
            s = s[4:].strip()
        if s == CHAIR:
            return CHAIR
        return approver_ref(s) if s else ""
    if ":" in s:
        return s
    return approver_ref(s)


class Org:
    def __init__(self, conn: sqlite3.Connection, actor: str = CHAIR, config: dict | None = None,
                 home: Home | None = None):
        self.conn = conn
        self.actor = actor
        self.config = config or {}
        self.home = home

    def policy(self, dept: str | None = None) -> dict:
        """The autonomy policy for a department (slug or id), or the organization's when None."""
        return autonomy.policy(self.config, self.dept(dept)["slug"] if dept else None)

    def classes_for(self, dept_slug: str | None) -> list[str]:
        """The task classes a department's work may carry ([classes] `org` + the department's own);
        empty = any. One definition, shared by the kernel's brief and by a hire's own record: a
        class an employee holds is one the taxonomy carries."""
        c = self.config.get("classes") or {}
        return list(dict.fromkeys([*c.get("org", []), *(c.get(dept_slug, []) if dept_slug else [])]))

    def _event(self, entity: str, entity_id: str, frm: str | None, to: str | None, note: str | None = None) -> None:
        log_event(self.conn, entity, entity_id, frm, to, self.actor, note)

    # ── bootstrap ─────────────────────────────────────────────────────────
    def bootstrap(self) -> None:
        """Every organization has an executive department and a Chair with full authority."""
        with write_txn(self.conn):
            if self.conn.execute("SELECT 1 FROM departments WHERE slug=?", (EXECUTIVE,)).fetchone() is None:
                did = new_id("dept")
                g = bylaws.load_profile(EXECUTIVE)
                self.conn.execute(
                    "INSERT INTO departments (id, slug, name, mission, profile, bylaws, created_at) VALUES (?,?,?,?,?,?,?)",
                    (did, EXECUTIVE, "Executive Office",
                     "Turn the Chair's objectives into department mandates; arbitrate across departments.",
                     g["name"], json.dumps(g), now()))
                self._event("dept", did, None, "active", "bootstrap")
            self.conn.execute(
                "INSERT OR IGNORE INTO authority (approver, task_class, max_grade, updated_at, reason) VALUES (?,?,?,?,?)",
                (CHAIR, "*", CHAIR_MAX, now(), "the Chair holds full authority"))

    # ── the hod scope ─────────────────────────────────────────────────────
    #
    # A department head's reach is their OWN department and no other. This is the whole of the
    # `hod` actor class (vocab.ACTOR_CLASSES): the class says "a head", this says "whose".
    #
    # IT LIVES HERE, NOT IN THE CLI. Law: *"a grant of authority checked at the edge is a grant
    # the next entry point forgets"* -- every caller, script and in-process path inherits the rule
    # instead of re-implementing it. The Telegram adapter is the second entry point that would
    # otherwise skip a check written in `holon/cli.py`.
    def in_department(self, actor, dept: str) -> bool:
        """May this actor act inside `dept`? The Chair may, everywhere.

        The actor arrives as `emp:<id>` (Principal.actor). A Principal object is accepted too
        rather than silently returning False: a caller passing one would otherwise be told "you
        head nothing", which reads as an authority refusal instead of the type error it is.
        """
        if actor == CHAIR:
            return True
        if not isinstance(actor, str):
            raise TypeError(f"the actor is `emp:<id>` or 'chair', not {type(actor).__name__}: "
                            f"a Principal carries it as `.actor`")
        if not actor.startswith("emp:"):
            return False
        try:
            e = self.employee(actor[4:])
        except (LookupError, KeyError):
            return False
        if e.get("status") not in ("active", "probation"):
            return False
        # THE HEADSHIP MUST BE OF *THIS* DEPARTMENT. `is_head` is "is this person a head
        # somewhere", not "are they the head here" -- reading it alone let the head of eng act in
        # executive, which is the cross-department escalation this class exists to prevent.
        if e.get("is_head"):
            return (e.get("dept") or "") == (dept or "")
        try:
            roles = json.loads(e.get("roles") or "[]")
        except (ValueError, TypeError):
            roles = []
        # THE ROLE IS THE WHOLE RULE, DEPARTMENT-SCOPED. A fallback to "same department" would
        # make every employee the head of their own department -- a maker could hire into their
        # own team. No `head` role over THIS department, no reach.
        return "head" in roles and (e.get("dept") or "") == (dept or "")

    def _require_department(self, actor, dept: str) -> None:
        """Refuse unless `actor` may act in `dept`. The one guard the write paths share.

        Deliberately not a bare `in_department`: a write must fail LOUD, and a boolean that is
        False for six different reasons produces six different wrong messages. This names the
        department and who was refused.
        """
        if self.in_department(actor, dept):
            return
        who = getattr(actor, "actor", actor) or "(nobody)"
        try:
            d = self.dept(dept)
            label = f"{d.get('name') or d['slug']} ({d['slug']})"
        except LookupError:
            label = str(dept)
        raise PermissionError(
            f"{who} may not act in {label}: a head's reach is the department they head. "
            f"The Chair may act anywhere.")

    # ── departments ───────────────────────────────────────────────────────
    def create_dept(self, slug: str, name: str, mission: str | None = None, parent: str | None = None,
                    profile: dict | None = None) -> dict:
        """`profile` is a validated bylaws profile (bylaws.load_profile); default: light."""
        parent_id = self.dept(parent)["id"] if parent else self.dept(EXECUTIVE)["id"]
        g = profile or bylaws.load_profile("light")
        did = new_id("dept")
        with write_txn(self.conn):
            self.conn.execute(
                "INSERT INTO departments (id, slug, name, mission, parent_id, profile, bylaws, created_at)"
                " VALUES (?,?,?,?,?,?,?,?)", (did, slug, name, mission, parent_id, g["name"], json.dumps(g), now()))
            self._event("dept", did, None, "active", f"created {slug} with profile {g['name']}")
        return self.dept(slug)

    def set_head(self, dept: str, employee: str, reason: str) -> dict:
        """Make an employee the head of a department. The verb the data had no way to express.

        `head_id` is written at HIRE time when the slot contains `head` (:275) and by `fire` (the
        successor, :384) -- and by nothing else. So a department that lost its head, or was created
        without one, had no way back: the Chair's decision could not be represented.

        MEASURED 2026-11-24, AND IT IS WHY THIS EXISTS: `dept list` reported
        `ops head=-` while Rook, Ada, Ves and Juno all sat in it. `pioneer` was closed by removing
        its head (`status='closed', head_id=NULL`), and `ops` was left in the same state without the
        closure. Ruled the same day: Rook heads `ops` as well as `platform-ops`.

        Refuses rather than guesses, because each of these is a case where the alternative is a
        department answering to the wrong person:

        - an employee in another department -- a head is drawn from the department's own roster;
        - a retired or probationary-free employee -- `fire()` would immediately re-vacate it;
        - an unknown id -- a fabricated head reads as a real one to every reader downstream.
        """
        try:
            emp = self.employee(employee)
        except LookupError as exc:
            raise ValueError(
                f"no employee {employee!r}: a department must have a head who exists") from exc
        d = self.dept(dept)
        if emp["dept_id"] != d["id"]:
            raise ValueError(
                f"{emp['name']} is in {emp.get('dept') or 'another department'}, not {d['slug']}: "
                f"a head is drawn from the department's own roster")
        if emp.get("status") not in ("active", "probation"):
            raise ValueError(f"{emp['name']} is {emp.get('status')!r}; a retired employee would "
                             f"leave the department headless again on the next sweep")
        with write_txn(self.conn):
            before = d.get("head_name") or "nobody"
            self.conn.execute("UPDATE departments SET head_id=? WHERE id=?", (emp["id"], d["id"]))
            self._event("dept", d["id"], before, emp["name"], reason)
        return {"dept": d["slug"], "head_id": emp["id"], "head_name": emp["name"],
                "previous": before}

    def clear_head(self, dept: str, reason: str) -> bool:
        """Vacate a headship without closing the department. False when it was already vacant."""
        d = self.dept(dept)
        if not d.get("head_id"):
            return False
        with write_txn(self.conn):
            self.conn.execute("UPDATE departments SET head_id=NULL WHERE id=?", (d["id"],))
            self._event("dept", d["id"], d.get("head_name") or "?", None, reason)
        return True

    def remove_dept(self, dept: str, reason: str, *, force: bool = False) -> dict:
        """Retire a department and everything that would otherwise be orphaned by it.

        A department is not a row: it is a head, a staff, a scope, a set of tasks and a set of
        schedules. Deleting the row alone leaves every one of those pointing at an id that no longer
        resolves, which is worse than the department -- it is the same department, minus the part
        that would have told you what it owned. So removal is a CLOSURE: it refuses unless the
        department is empty, and `force` is the Chair's explicit word that the leftovers are
        intended.

        **The gate.** This is a critical deletion, and an agent in an autonomous workflow must not
        be able to perform one on its own judgement. `force` is not a flag an agent can set for
        itself: the CLI requires the actor to be the Chair (`holon dept remove` is `chair`-only),
        and the refusal below names what would be lost. An agent that wants a department gone files
        a proposal; a person decides.

        Measured on the instance 2026-11-15: `pioneer` held 0 employees, 6 tasks (all cancelled or
        done) and no scope roots -- the shape that is safe to remove, and the shape this reports as
        empty rather than forcing the caller to check each table by hand.
        """
        d = self.dept(dept)
        if d["slug"] == EXECUTIVE:
            raise OrgError("the executive department cannot be removed")

        # what would be orphaned, counted per table
        employees = self.employees(d["slug"], include_retired=True)
        live = [e for e in employees if e.get("status") != "retired"]
        heads = self.head_of(d["id"])
        tasks = self.conn.execute("SELECT count(*) FROM tasks WHERE dept_id=?", (d["id"],)).fetchone()[0]
        open_tasks = self.conn.execute(
            "SELECT count(*) FROM tasks WHERE dept_id=? AND status NOT IN ('done','cancelled')",
            (d["id"],)).fetchone()[0]
        scheds = self.conn.execute(
            "SELECT count(*) FROM schedules WHERE template_id IN"
            " (SELECT id FROM tasks WHERE dept_id=?)", (d["id"],)).fetchone()[0]
        leftovers = {"live_employees": len(live), "head": 1 if heads else 0,
                     "tasks": tasks, "open_tasks": open_tasks, "schedules": scheds}
        # `tasks` is the one survivable leftover: a department's finished work is its history, and
        # removing the row does not orphan it -- the tasks keep their own record of what they were.
        # Named here so a caller reading "not empty: {'schedules': 2}" is not left guessing whether
        # the 40 historical tasks beside it were part of the refusal. They never are.
        survivable = {"tasks"}
        blocking = {k: v for k, v in leftovers.items() if v and k not in survivable}
        if blocking and not force:
            raise OrgError(
                f"{d['slug']} is not empty: {blocking}. A department is a head, a staff, a scope and"
                f" its work; removing the row alone would orphan them. Empty it first, or pass"
                f" --force to state that the leftovers are intended (Chair only)."
                + (f" ({leftovers['tasks']} historical task(s) are not blocking; history stays.)"
                   if leftovers["tasks"] else ""))

        # The scope is NOT removed here, and the comment used to say it was -- "the scope and the
        # fence go with it" -- while the code only read the roots into the return value. The kernel
        # does not rewrite holon.toml: that file is the operator's, and a concurrent writer can hold
        # it. What the kernel does is CLOSE the row and hand back the scope block's contents so the
        # CLI can tell the operator exactly what to delete. Measured: a removed department with a
        # surviving [scope.dept.<slug>] is a grant that outlives the thing it granted.
        with write_txn(self.conn):
            # the column's CHECK allows 'active'|'closed' only, so removal is a CLOSE with the
            # reason recorded -- not a new status value that would need a migration. The event and
            # the returned row are what say it was removed rather than merely wound down.
            self.conn.execute("UPDATE departments SET status='closed', head_id=NULL WHERE id=?", (d["id"],))
            self._event("dept", d["id"], "active", "removed",
                        f"removed {d['slug']}: {reason}" + (f" (forced; {blocking} left)" if blocking else ""))
        return {"dept": d["slug"], "removed": True, "leftovers": leftovers,
                "scope_roots": self.config.get("scope", {}).get("dept", {}).get(d["slug"], {}).get("roots", [])
                if self.config else []}

    def set_profile(self, dept: str, profile: dict, reason: str) -> dict:
        d = self.dept(dept)
        with write_txn(self.conn):
            self.conn.execute("UPDATE departments SET profile=?, bylaws=? WHERE id=?",
                              (profile["name"], json.dumps(profile), d["id"]))
            self._event("dept", d["id"], d.get("profile"), profile["name"], f"profile: {reason}")
        return self.dept(dept)

    def staffing(self, dept: str) -> dict:
        d = self.dept(dept)
        g = json.loads(d["bylaws"]) if d.get("bylaws") else bylaws.load_profile("light")
        return {"dept": d["slug"], **bylaws.staffing(g, self.employees(d["id"]))}

    def slot_roles(self, dept: str, slot: str) -> list[str]:
        st = self.staffing(dept)
        for s in st["slots"]:
            if s["slot"] == slot:
                return s["roles"]
        raise OrgError(f"department {st['dept']} (profile {st['profile']}) has no slot {slot!r}; "
                       f"slots: {[s['slot'] for s in st['slots']]}")

    def dept(self, ref: str) -> dict:
        r = self.conn.execute("SELECT * FROM departments WHERE id=? OR slug=?", (ref, ref)).fetchone()
        if r is None:
            raise LookupError(f"no department {ref}")
        return dict(r)

    def depts(self) -> list[dict]:
        return [dict(r) for r in self.conn.execute(
            "SELECT d.*, e.name AS head_name FROM departments d LEFT JOIN employees e ON e.id=d.head_id "
            "WHERE d.status='active' ORDER BY d.slug='executive' DESC, d.slug")]

    # ── employees ─────────────────────────────────────────────────────────
    def hire(self, *, name: str, title: str, dept: str, job_description: str, driver: str, reason: str,
             roles: list[str] | None = None, slot: str | None = None,
             head: bool = False, reports_to: str | None = None, task_classes: list[str] | None = None,
             skills: list[str] | None = None, max_concurrency: int = 1, employee_id: str | None = None,
             status: str = "probation", restore: bool = False,
             if_not_exists: bool = False, actor=None) -> dict:
        """Hire into a slot of the department's profile (`slot`) or into explicit `roles`. The stages an
        employee may claim follow from its roles; a slot or role list containing 'head' makes the hire the head.

        `if_not_exists` makes the call idempotent on `(dept, slot)`: a genesis applied twice is the
        same department twice, not two departments. It requires `slot` -- a roles-only hire occupies
        no slot and has no natural key to match on.
        """

        # THE SCOPE CHECK. `actor` is the acting principal (`emp:<id>` or `chair`); None means the
        # kernel itself -- a bootstrap or a migration -- which is unrestricted. A head may hire
        # into their own department and may NOT mint another head: headship is the Chair's to
        # give, because a head who can create heads can create a rival.
        if actor is not None:
            self._require_department(actor, dept)
            if head:
                me = self.employee(actor[4:] if str(actor).startswith("emp:") else actor)
                if "head" in (me.get("roles") or []):
                    raise PermissionError(
                        "a head may not mint another head: headship is the Chair's to give")

        roles = sorted(set(roles or []) | set(self.slot_roles(dept, slot) if slot else []))
        try:
            bylaws.stages_for(roles)
        except bylaws.BylawsError as e:
            raise OrgError(str(e)) from None
        if head and "head" not in roles:
            roles = sorted({*roles, "head"})
        head = "head" in roles
        if not roles:
            raise OrgError("an employee needs at least one role (give --slot or --roles)")
        if not job_description.strip():
            raise OrgError("an employee needs a job description")
        # The driver gate (2026-10-25 red-team): a hire with a driver nothing configures used to be
        # accepted and fail only at the first dispatch — after a schedule lit and a wake fired, the
        # the employee's whole first day stranded on a DriverError nobody had named at hire time. The
        # refusal is at the hire, where the act that fixes it (configure the driver, or name one that
        # exists — `holon drivers` lists them) sits beside the mistake. A restore is exempt: the
        # archive's driver names fidelity to a machine that had them, and dropping employees
        # because this machine lacks one yet would silently lose the department's shape.
        if self.home is not None and not restore:
            from holon.execution import drivers
            if driver not in drivers.available(self.home):
                raise OrgError(f"no driver {driver!r} is configured (have: "
                               f"{', '.join(sorted(drivers.available(self.home))) or 'none'}; "
                               "see `holon drivers`)")
        d = self.dept(dept)
        if task_classes:
            # A class nobody holds is a class the employee may never claim: a typo would create a
            # name the taxonomy does not carry, and the hire would be narrowed to nothing. The
            # taxonomy is [classes]: `org` plus the department's own. An empty taxonomy declares
            # no classes at all (any class is then allowed), so there is nothing to check against.
            allowed = self.classes_for(d["slug"])
            if allowed:
                unknown = [c for c in task_classes if c not in allowed]
                if unknown:
                    raise OrgError(f"task class{'es' if len(unknown) > 1 else ''} "
                                   f"{', '.join(repr(c) for c in unknown)} "
                                   f"{'are' if len(unknown) > 1 else 'is'} not one of "
                                   f"{d['slug']}'s {allowed} (see [classes] in holon.toml)")
        explicit_reports_to = reports_to
        if reports_to is None:
            if head:
                parent = self.conn.execute("SELECT head_id FROM departments WHERE id=?", (d["parent_id"],)).fetchone() \
                    if d["parent_id"] else None
                reports_to = parent["head_id"] if parent else None
            else:
                reports_to = d["head_id"]
        if explicit_reports_to is not None:
            # `reports_to` is a same-shard FK: a manager on another shard cannot be
            # named here (the 712-orphan census was exactly this class). Derived
            # values come from `head_id`, already inside this shard.
            try:
                self.employee(explicit_reports_to)
            except LookupError as exc:
                raise OrgError(
                    f"reports_to {explicit_reports_to!r} is not an employee of this shard: "
                    "a manager must live in the same department database") from exc
        eid = employee_id or new_id("employee")
        with write_txn(self.conn):
            # An idempotent hire: the same slot in the same department, asked for twice, is ONE
            # employee. A replayed genesis used to create a second body for every non-head slot, and
            # nothing could ask whether a slot was filled -- the slot was derived into roles and then
            # discarded (0036 stores it now).
            if if_not_exists and slot:
                have = self.conn.execute(
                    "SELECT id FROM employees WHERE dept_id=? AND slot=? AND status<>'retired' "
                    "ORDER BY hired_at LIMIT 1", (d["id"], slot)).fetchone()
                if have is not None:
                    return self.employee(have["id"])
            if head and d["head_id"]:
                raise OrgError(f"department {d['slug']} already has a head ({d['head_id']}); transfer or fire first")
            self.conn.execute(
                "INSERT INTO employees (id, name, title, dept_id, reports_to, job_description, roles,"
                " task_classes, skills, driver, max_concurrency, status, hired_at, hired_reason, slot)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (eid, name, title, d["id"], reports_to, job_description.strip(), json.dumps(roles),
                 json.dumps(task_classes) if task_classes else None, json.dumps(skills) if skills else None,
                 driver, max_concurrency, status, now(), reason, slot))
            if head:
                self.conn.execute("UPDATE departments SET head_id=? WHERE id=?", (eid, d["id"]))
                if d["slug"] == EXECUTIVE:
                    initial = self.policy(EXECUTIVE)["ceo_initial_max"]
                    self.conn.execute(
                        "INSERT OR REPLACE INTO authority VALUES (?,?,?,?,?)",
                        (approver_ref(eid), "*", initial, now(), "initial CEO authority"))
                    self._event("authority", f"{approver_ref(eid)}/*", None, f"G{initial}",
                                "initial CEO authority (autonomy.ceo_initial_max)")
                # department members without a manager now report to the new head
                self.conn.execute("UPDATE employees SET reports_to=? WHERE dept_id=? AND id<>? AND reports_to IS NULL",
                                  (eid, d["id"], eid))
            self._event("employee", eid, None, status, f"hired as {title} in {d['slug']}: {reason}")
        return self.employee(eid)

    def employee(self, eid: str) -> dict:
        r = self.conn.execute(
            "SELECT e.*, d.slug AS dept, (d.head_id = e.id) AS is_head FROM employees e "
            "JOIN departments d ON d.id=e.dept_id WHERE e.id=?", (eid,)).fetchone()
        if r is None:
            raise LookupError(f"no employee {eid}")
        out = dict(r)
        out["task_classes"] = json.loads(out["task_classes"]) if out["task_classes"] else None
        out["skills"] = json.loads(out["skills"]) if out["skills"] else None
        out["is_head"] = bool(out["is_head"])
        out["roles"] = json.loads(out["roles"] or "[]")
        out["stages"] = bylaws.stages_for(out["roles"])
        out.pop("key_hash", None)
        return out

    def employees(self, dept: str | None = None, include_retired: bool = False) -> list[dict]:
        q = "SELECT e.id FROM employees e JOIN departments d ON d.id=e.dept_id WHERE 1=1"
        args: list = []
        if dept:
            q += " AND (d.slug=? OR d.id=?)"
            args += [dept, dept]
        if not include_retired:
            q += " AND e.status<>'retired'"
        return [self.employee(r[0]) for r in self.conn.execute(q + " ORDER BY d.slug, e.hired_at", args)]

    def ceo(self) -> dict | None:
        r = self.conn.execute("SELECT head_id FROM departments WHERE slug=?", (EXECUTIVE,)).fetchone()
        return self.employee(r["head_id"]) if r and r["head_id"] else None

    def head_of(self, dept_id: str | None) -> dict | None:
        if not dept_id:
            return None
        r = self.conn.execute("SELECT head_id FROM departments WHERE id=?", (dept_id,)).fetchone()
        return self.employee(r["head_id"]) if r and r["head_id"] else None

    def reassign(self, eid: str, reason: str, roles: list[str] | None = None,
                 slots: list[str] | None = None, actor=None) -> dict:
        """Change an employee's roles (explicitly, or by the slots of its department's profile it now fills).
        Headship is not changed here: a head keeps 'head', and nobody else gains it (hire or fire for that)."""
        e = self.employee(eid)
        if actor is not None:
            self._require_department(actor, e.get("dept") or "")
        new = set(roles or [])
        for s in slots or []:
            new |= set(self.slot_roles(e["dept"], s))
        if e["is_head"]:
            new.add("head")
        elif "head" in new:
            raise OrgError(f"{eid} is not the head of {e['dept']}; headship changes by hire or fire")
        if not new:
            raise OrgError("give --roles or --slot")
        try:
            bylaws.stages_for(sorted(new))
        except bylaws.BylawsError as err:
            raise OrgError(str(err)) from None
        with write_txn(self.conn):
            self.conn.execute("UPDATE employees SET roles=? WHERE id=?", (json.dumps(sorted(new)), eid))
            self._event("employee", eid, ",".join(e["roles"]), ",".join(sorted(new)), f"reassigned: {reason}")
        return self.employee(eid)

    def set_driver(self, eid: str, driver: str, reason: str) -> dict:
        """Rebind an employee to a driver without firing and re-hiring them: when a harness is replaced
        the person keeps their record, their authority and their memory."""
        e = self.employee(eid)
        if self.home is not None:
            from holon.execution import drivers
            try:
                d = drivers.get(self.home, driver)
            except drivers.DriverError as err:
                raise OrgError(str(err)) from None
            missing = [s for s in e["stages"] if s not in d.stages]
            if missing:
                raise OrgError(f"driver {driver} does not serve {','.join(missing)}, which {eid}'s "
                               f"roles need")
        with write_txn(self.conn):
            self.conn.execute("UPDATE employees SET driver=? WHERE id=?", (driver, eid))
            self._event("employee", eid, e["driver"], driver, f"set-driver: {reason}")
        return self.employee(eid)

    def set_status(self, eid: str, status: str, reason: str, actor=None) -> dict:
        """Pause/activate/retire-style status write. When `actor` is given the same scope rule
        as `fire` applies: a head acts inside their own department and may never touch the
        department's HEAD — vacating a headship is the Chair's (a head who could pause their
        own replacement could rule by attrition). `actor=None` is the kernel/Chair path."""
        e = self.employee(eid)
        if actor is not None:
            self._require_department(actor, e.get("dept") or "")
            if (e.get("is_head") or "head" in (e.get("roles") or [])) \
                    and actor != CHAIR:
                raise PermissionError(
                    f"{e.get('name')} is a department head: only the Chair changes a head's status")
        with write_txn(self.conn):
            self.conn.execute("UPDATE employees SET status=? WHERE id=?", (status, eid))
            self._event("employee", eid, e["status"], status, reason)
        return self.employee(eid)

    # The claim path reads `max_concurrency` as "how many runs this employee may hold"
    # (`running >= (emp["max_concurrency"] or 1)`), so the only honest values are positive
    # integers; 0/NULL already mean 1 there. The ceiling is a sanity bound, not a policy:
    # the pool itself caps real parallelism at `[supervisor] max_workers`.
    MAX_CONCURRENCY_CEILING = 64

    def set_concurrency(self, eid: str, n: int, reason: str) -> dict:
        """Set how many runs an employee may hold at once, with the change in the audit log.

        This existed only as `hr hire --max-concurrency`: changing it afterwards meant a
        direct UPDATE on `employees`, which writes no hash-chained event -- the one table
        whose every other mutation is audited got a silent one. `n` must be an int in
        1..MAX_CONCURRENCY_CEILING; the claim path treats 0/NULL as 1, so there is no
        "unlimited" and no "zero" to express here.
        """
        e = self.employee(eid)
        try:
            n = int(n)
        except (TypeError, ValueError):
            raise OrgError(f"max_concurrency must be an integer, got {n!r}") from None
        if not 1 <= n <= self.MAX_CONCURRENCY_CEILING:
            raise OrgError(f"max_concurrency must be 1..{self.MAX_CONCURRENCY_CEILING}, got {n}")
        if e["status"] == "retired":
            raise OrgError(f"{eid} is retired; concurrency is moot")
        old = e["max_concurrency"] or 1
        with write_txn(self.conn):
            self.conn.execute("UPDATE employees SET max_concurrency=? WHERE id=?", (n, eid))
            self._event("employee", eid, str(old), str(n), f"set-concurrency: {reason}")
        return self.employee(eid)

    def fire(self, eid: str, reason: str, successor: str | None = None, actor=None) -> dict:
        """Retire an employee. Their memory scope stays and passes to the successor."""
        e = self.employee(eid)
        # A head may retire their own people. Retiring the department's HEAD is the Chair's: it
        # vacates the department, and a head who could do that could rule by attrition.
        if actor is not None:
            self._require_department(actor, e.get("dept") or "")
            if e.get("is_head") or "head" in (e.get("roles") or []):
                raise PermissionError(
                    f"{e.get('name')} is a department head: only the Chair retires a head")
        if e["status"] == "retired":
            raise OrgError(f"{eid} is already retired")
        if successor:
            self.employee(successor)
        with write_txn(self.conn):
            self.conn.execute(
                "UPDATE employees SET status='retired', retired_at=?, retired_reason=?, successor_id=? WHERE id=?",
                (now(), reason, successor, eid))
            if e["is_head"]:
                self.conn.execute("UPDATE departments SET head_id=? WHERE id=?", (successor, e["dept_id"]))
            self.conn.execute("UPDATE employees SET reports_to=? WHERE reports_to=?", (successor, eid))
            self.conn.execute("UPDATE tasks SET assignee=? WHERE assignee=? AND status IN "
                              "('blocked','open','waiting','needs_input','ready')", (successor, eid))
            self.conn.execute("UPDATE tasks SET approver=?, assignee=? WHERE approver=? AND status='ready'",
                              (approver_ref(successor) if successor else CHAIR, successor, approver_ref(eid)))
            self.conn.execute("DELETE FROM authority WHERE approver=?", (approver_ref(eid),))
            self._event("employee", eid, e["status"], "retired", f"{reason}" + (f"; successor {successor}" if successor else ""))
        return self.employee(eid)

    def predecessors(self, eid: str) -> list[str]:
        """Everyone whose role (and memory) this employee inherited, transitively."""
        out, frontier = [], [eid]
        while frontier:
            cur = frontier.pop()
            for r in self.conn.execute("SELECT id FROM employees WHERE successor_id=?", (cur,)):
                if r[0] not in out:
                    out.append(r[0])
                    frontier.append(r[0])
        return out

    # ── topic bindings (AD-007) ───────────────────────────────────────────
    #
    # A forum topic may exist per employee or HOD. The mapping is MINTED HERE, not by the adapter:
    # AD-007's invariant is that a topic's `emp:<id>` comes from the kernel, and its falsifier is
    # "a topic whose emp:<id> was inferred from a platform-side channel id rather than minted by
    # the kernel". An adapter that wrote this row would be asserting kernel provenance it does not
    # have -- the falsifier wearing the invariant's clothes.
    #
    # What the adapter does with this: reads it (`topic list`) to learn who is speaking in a topic,
    # and calls `bind_topic` when a topic is created. It never authors the employee id.

    def bind_topic(self, chat_id: int, topic_id: int, employee: str, *, title: str = "") -> dict:
        """Bind a forum topic to an employee. The kernel mints this mapping; nothing else does.

        Refuses rather than guesses, because every refusal here is a case where the alternative is
        a conversation that answers as the wrong agent:

        - an employee who does not exist: a topic bound to nobody renders as "somebody";
        - a non-positive topic id: a private chat has no topic, and binding one would make the
          Chair's own conversation resolve to an employee;
        - a re-bind: the same topic already belongs to someone, and silently moving it would hand
          one agent's conversation to another. Unbind first, explicitly.
        """
        eid = (employee or "").strip()
        if not eid:
            raise ValueError("a topic binding needs an employee; an empty one makes the topic "
                             "answer as nobody")
        try:
            emp = self.employee(eid)
        except LookupError as exc:
            raise ValueError(f"no employee {eid!r}: a topic must bind to someone who exists") from exc
        if emp.get("status") not in ("active", "probation"):
            raise ValueError(f"employee {eid} is {emp.get('status')!r}; a topic bound to a retired "
                             f"employee would answer as someone who has left")
        if not topic_id or int(topic_id) <= 0:
            raise ValueError("a topic binding needs a real topic id; a private chat is the "
                             "Chair's own conversation and binds to nobody")
        with write_txn(self.conn):
            row = self.conn.execute(
                "SELECT employee_id FROM topic_bindings WHERE chat_id=? AND topic_id=?",
                (int(chat_id), int(topic_id))).fetchone()
            if row is not None:
                raise ValueError(f"topic {topic_id} in chat {chat_id} is already bound to "
                                 f"{row[0]}; unbind it first")
            self.conn.execute(
                "INSERT INTO topic_bindings (chat_id, topic_id, employee_id, title, minted_by, "
                "created_at) VALUES (?,?,?,?,'kernel',?)",
                (int(chat_id), int(topic_id), eid, title or "", now()))
            self._event("topic", f"{chat_id}:{topic_id}", "unbound", eid,
                        "minted by the kernel (AD-007)")
        return {"chat_id": int(chat_id), "topic_id": int(topic_id), "employee_id": eid,
                "title": title or "", "minted_by": "kernel"}

    def unbind_topic(self, chat_id: int, topic_id: int) -> bool:
        """Remove a binding. False when there was none, which is not an error."""
        with write_txn(self.conn):
            cur = self.conn.execute("DELETE FROM topic_bindings WHERE chat_id=? AND topic_id=?",
                                    (int(chat_id), int(topic_id)))
            if cur.rowcount:
                self._event("topic", f"{chat_id}:{topic_id}", "bound", "unbound",
                            "unbound by the Chair")
        return bool(cur.rowcount)

    def topic_bindings(self) -> list[dict]:
        """Every binding, newest first, with the employee's name beside it.

        The adapter reads this at start (`_load_bindings`) and after each bind. A row whose
        employee has since been deleted disappears with them (`ON DELETE CASCADE`), so a stale
        binding cannot outlive the person it named.
        """
        # AN UNMIGRATED INSTANCE READS EMPTY, NOT A CRASH. `--mode ro` skips `migrate`, so a
        # read-only reader of an instance that predates migration 0041 hits "no such table". That
        # must answer "no topics are bound" -- which is true -- rather than surfacing a raw
        # `sqlite3.OperationalError` that reads as a kernel fault. Measured 2026-11-24: `topic
        # list --mode ro` on the live instance did exactly that.
        try:
            out = []
            for r in self.conn.execute(
                    "SELECT b.chat_id, b.topic_id, b.employee_id, b.title, b.minted_by, "
                    "b.created_at, e.name AS employee_name, e.status AS employee_status "
                    "FROM topic_bindings b LEFT JOIN employees e ON e.id=b.employee_id "
                    "ORDER BY b.created_at DESC"):
                d = dict(r)
                d["retired"] = d.pop("employee_status", None) not in ("active", "probation")
                out.append(d)
            return out
        except sqlite3.OperationalError as exc:
            if "no such table" in str(exc):
                return []
            raise

    def topic_binding(self, chat_id: int, topic_id: int) -> dict | None:
        """One binding, or None. None means the caller must REFUSE, never default (AD-007)."""
        # A RETIRED EMPLOYEE STOPS RESOLVING. `fire()` sets `status='retired'`; it does not delete
        # the row, so `ON DELETE CASCADE` never fires and a topic bound to someone who left would
        # go on answering as them. That is the "reaper that asks whether the row exists misses every
        # subject the law retires by status" shape: the row is still there, the person is not.
        #
        # The binding itself is KEPT -- it is the record of what was minted and to whom -- but the
        # lookup returns None, which is AD-007's "refuse, never default".
        try:
            r = self.conn.execute(
                "SELECT b.chat_id, b.topic_id, b.employee_id, b.title, b.minted_by, b.created_at, "
                "e.name AS employee_name, e.status AS employee_status "
                "FROM topic_bindings b LEFT JOIN employees e ON e.id=b.employee_id "
                "WHERE b.chat_id=? AND b.topic_id=?",
                (int(chat_id), int(topic_id))).fetchone()
        except sqlite3.OperationalError as exc:
            if "no such table" in str(exc):
                return None
            raise
        if r is None:
            return None
        out = dict(r)
        if out.pop("employee_status", None) not in ("active", "probation"):
            return None
        return out

    # ── authority ─────────────────────────────────────────────────────────
    def authority_of(self, approver: str, task_class: str | None) -> int:
        canon = normalize_authority_subject(approver)
        rows = {r["task_class"]: r["max_grade"] for r in self.conn.execute(
            "SELECT task_class, max_grade FROM authority WHERE approver=? AND task_class IN (?, '*')",
            (canon, task_class or "*"))}
        if task_class and task_class in rows:
            return rows[task_class]
        return rows.get("*", -1)

    def set_authority(self, approver: str, task_class: str, max_grade: int, reason: str,
                      requested_by: str | None = None) -> None:
        """Write authority. The widening rule lives HERE, in the primitive, so every caller inherits it.

        A widening -- a ceiling moving UP -- needs the Chair, or a department whose autonomy policy
        declares `widen_approver = "auto"`. That rule used to live in `service.Kernel.set_authority`
        and this docstring said so: *"Callers decide whether a widening needed approval
        (service.Kernel)"*. It was a rule about a state change, enforced in a different function on
        a different class, so every sibling entry point that constructed an `Org` skipped it -- and
        one already did: `integrity/conformance.py` and `integrity/supervisor_conformance.py` called
        this with a G4 `*` wildcard and no Chair route at all. A grant of authority checked at the
        edge is a grant the next entry point forgets.

        `requested_by` defaults to this Org's own actor (a Kernel passes its caller's; a bare Org
        defaults to the Chair, which is why the conformance paths read as Chair writes). It is not
        optional in effect: omitting it does not widen what the caller may do, it only says who is
        asking, and a body that omits it inherits the same rule as one that names itself.

        THE PRIMITIVE REFUSES; IT DOES NOT PROPOSE. `Org` has no `work` to route through, so the
        sanctioned alternative -- a proposal for the approver the policy names -- stays in
        `Kernel.set_authority`, which has one. That is the division that survives audit: the rule
        that cannot be bypassed lives at the write, and the convenience that can be offered lives
        above it.
        """
        canon = normalize_authority_subject(approver)
        requested_by = requested_by or self.actor
        current = self.authority_of(canon, None if task_class == "*" else task_class)
        if max_grade > current and requested_by != CHAIR:
            dept = self.employee(canon[4:])["dept"] if canon.startswith("emp:") else None
            if self.policy(dept).get("widen_approver") != "auto":
                raise OrgError(
                    f"a widening needs the Chair: {canon} on {task_class} G{current} -> "
                    f"G{max_grade}, requested by {requested_by}. Use the Kernel's set_authority, "
                    f'which routes it as a proposal; or set the department\'s policy '
                    f'`widen_approver = "auto"`.')
        with write_txn(self.conn):
            self.write_authority(canon, task_class, max_grade, reason)

    def write_authority(self, approver: str, task_class: str, max_grade: int, reason: str) -> None:
        """Inside the caller's transaction."""
        if not -1 <= max_grade <= 4:
            raise OrgError("max_grade must be between -1 and 4")
        canon = normalize_authority_subject(approver)
        before = self.authority_of(canon, None if task_class == "*" else task_class)
        self.conn.execute("INSERT OR REPLACE INTO authority VALUES (?,?,?,?,?)",
                          (canon, task_class, max_grade, now(), reason))
        self._event("authority", f"{canon}/{task_class}", f"G{before}", f"G{max_grade}", reason)

    def deduplicate_authority(self, *, dry_run: bool = False) -> list[dict]:
        """Merge duplicate/unnormalized `authority` rows onto canonical `emp:<id>` keys.

        Keeps the strictest (lowest) `max_grade`, breaking ties by newest `updated_at`.
        Idempotent and safe to run repeatedly.
        """
        rows = [dict(r) for r in self.conn.execute(
            "SELECT approver, task_class, max_grade, updated_at, reason FROM authority "
            "ORDER BY approver, task_class")]
        groups: dict[tuple[str, str], list[dict]] = {}
        for r in rows:
            canon = normalize_authority_subject(r["approver"])
            groups.setdefault((canon, r["task_class"]), []).append(r)
        actions: list[dict] = []
        for (canon, task_class), grp in sorted(groups.items()):
            needs_fix = len(grp) > 1 or any(r["approver"] != canon for r in grp)
            if not needs_fix:
                continue
            # Strictest (lowest) max_grade wins; ties broken by newest updated_at.
            min_grade = min(int(r["max_grade"]) for r in grp)
            tied = [r for r in grp if int(r["max_grade"]) == min_grade]
            chosen = max(tied, key=lambda r: r["updated_at"] or "")
            actions.append({
                "canonical": canon,
                "task_class": task_class,
                "kept_grade": int(chosen["max_grade"]),
                "kept_reason": chosen["reason"],
                "merged_from": [{"approver": r["approver"], "max_grade": int(r["max_grade"]),
                                 "updated_at": r["updated_at"]} for r in grp],
            })
            if not dry_run:
                with write_txn(self.conn):
                    for r in grp:
                        self.conn.execute("DELETE FROM authority WHERE approver=? AND task_class=?",
                                          (r["approver"], task_class))
                    self.conn.execute(
                        "INSERT OR REPLACE INTO authority (approver, task_class, max_grade, updated_at, reason) "
                        "VALUES (?,?,?,?,?)",
                        (canon, task_class, int(chosen["max_grade"]), chosen["updated_at"] or now(),
                         chosen["reason"] or "merged duplicate authority row"))
                    self._event("authority", f"{canon}/{task_class}",
                                ",".join(f"{r['approver']}:G{r['max_grade']}" for r in grp),
                                f"G{chosen['max_grade']}",
                                "deduplicated authority rows (strictest max_grade kept)")
        return actions

    def max_employee_grade(self, task_class: str | None = None) -> int:
        """The highest grade ANY active or probation employee can sign. -1 when none can sign anything.

        ONE RULE, TWO CONSUMERS -- the same discipline as `automations.duplicate_groups`:
        `doctor`'s `approvals.unreachable` reports this ceiling and `Work.propose` warns against it
        at mint time, so the count an operator reads and the warning a proposal emits cannot describe
        different worlds. `authority_of(approver, None)` is the per-employee rule (the `*`
        authority an approval at an unlisted task class falls back to), and the ceiling is its max
        over the people who could actually be asked.

        -1 rather than 0: a grade of 0 is signable by someone holding G0, and with an empty roster
        nobody holds anything. Returning 0 there would make every proposal look signable by nobody
        in particular -- the quiet form of the bug this method exists to end.
        """
        # The same ONE rule `Work.max_employee_grade` computes in SQL (which `propose` warns
        # against); computed here in Python so the identity can be asserted from a test rather than
        # trusted -- if the two ever disagree, the warning and the finding describe different worlds.
        # `task_class` IS THE WHOLE POINT AND IT WAS MISSING. This read `authority_of(ref, None)`
        # -- the `*` row only -- while `authority_of` itself reads the per-class row FIRST and falls
        # back to `*`. So the ceiling and the routing rule consulted different populations.
        #
        # MEASURED LIVE 2026-11-24: three per-class rows exist, all LOWER than their `*` row (the
        # CEO holds G3 `*` but G2 on `improvement`). The ceiling reported 3, and **96 ready G3
        # approvals sat named to the CEO at task_class=improvement** -- each one unsignable by its
        # named approver, while the warning that exists to catch exactly this stayed silent because
        # it compared the grade against the `*` row. `resolve_approver` would have sent all 96 to the
        # Chair, and the queue reads the row, so the row and the rule disagreed and only the row was
        # consulted. R2.3 of the round-149 Hydrogen review named the mismatch; the live rows are what
        # made it urgent.
        grades = [self.authority_of(approver_ref(e["id"]), task_class)
                  for e in self.conn.execute(
                      "SELECT id FROM employees WHERE status IN ('active','probation')")]
        return max(grades) if grades else -1

    def sweep_authority(self, ttl_h: float) -> list[dict]:
        """Expire earned per-class demotions older than `ttl_h`, restoring the wildcard ceiling.

        A per-class authority row SHADOWS the approver's `*` row — `authority_of` reads the
        class row first — so a demotion earned on `improvement` silently capped every grade
        above it in that class and routed the work up to the CEO/Chair. Nothing removed the
        row, so the shadow was permanent: measured live, per-class G1 rows sat under `*` G3
        wildcards for weeks while `authority.shadowed` warned and the approval queue grew.
        The demotion is meant to be a bounded signal, not a life sentence: past the TTL the
        row is deleted (the `*` ceiling applies again) and the expiry is written as an
        authority event, so `approver_track_record`'s `since` boundary stays honest — the
        demotion still counts against the approver until they re-earn.

        `updated_at` is the storage ISO format (`%Y-%m-%dT%H:%M:%S.%fZ`), fixed-width, so the
        cutoff compares as a string. `ttl_h <= 0` is off — the file's convention for an
        unnamed window.
        """
        if ttl_h <= 0:
            return []
        from datetime import datetime, timedelta, timezone
        cutoff = (datetime.now(timezone.utc) - timedelta(hours=ttl_h)).strftime(
            "%Y-%m-%dT%H:%M:%S.%fZ")
        expired = []
        with write_txn(self.conn):
            for r in self.conn.execute(
                    "SELECT approver, task_class, max_grade, updated_at, reason FROM authority "
                    "WHERE task_class != '*' AND updated_at < ?", (cutoff,)).fetchall():
                # Only EARNED demotions expire: a row the Chair set by hand says so in its
                # reason, and a hand-set ceiling is not the kernel's to lift.
                if not str(r["reason"]).startswith("demoted:"):
                    continue
                self.conn.execute("DELETE FROM authority WHERE approver=? AND task_class=?",
                                  (r["approver"], r["task_class"]))
                self._event("authority", f"{r['approver']}/{r['task_class']}",
                            f"G{r['max_grade']}", "expired",
                            f"earned demotion older than {ttl_h}h — wildcard ceiling restored")
                expired.append({"approver": r["approver"], "task_class": r["task_class"],
                                "was": r["max_grade"]})
        return expired

    def authority_table(self) -> list[dict]:
        return [dict(r) for r in self.conn.execute("SELECT * FROM authority ORDER BY approver, task_class")]

    def resolve_approver(self, task: dict, grade: int, author: str | None) -> str:
        """The lowest authority in the chain (HOD → CEO → Chair) whose ceiling covers the grade.
        Nobody approves their own plan -- with ONE exception, and it is the Chair's ruling of
        2026-11-27.

        THE EXEMPTION, AND WHY IT IS THIS SHAPE. The Chair ruled: *"We need only a single CEO and it
        must have full autonomous execution capacity for managing the aos. If something is critical
        to be gated, it must come to me through the tags of the work that needs to be approved."*

        MEASURED against the live instance before writing this (2026-11-27): `executive` is a bench
        of one. Ava is head+planner+steward and the ONLY holder of any authority row there; Uma
        (`researcher`) and Vik (`verifier`) hold none, and NEITHER reaches the `approve` stage --
        `executor`->execute, `planner`->plan, `researcher`->research, `steward`->retro/repair,
        `verifier`->verify, and only `head`->[shape, approve] does. So this walk could find nobody
        but the Chair for Ava's own work, and all 23 of the Chair's ready approvals were authored by
        her. A second approving seat was considered and REJECTED, so the fix is an exception, not a
        hire.

        THREE BOUNDS, because an unbounded exemption is a self-granted throne:

        1. **CEO-scoped.** `emp["id"] == author_id and emp is the CEO`. A second seat was refused, so
           this may not become a general "the author signs their own work" rule every employee
           inherits -- `test_another_employees_own_plan_still_falls_to_the_chair` holds that line.
        2. **Capped by her own ceiling.** `authority_of(ceo, task_class) >= grade`, so a grade above
           her grant still reaches the Chair. That is the tag gate the Chair named: `risk=irreversible`
           floors a plan at G4 (`grading.RISK_FLOOR`), G4 is the Chair's reserve, and this exemption
           cannot reach a grade she does not hold.
        3. **A fallback, never a routing rule.** It fires AFTER the loop, so any seat that can sign
           signs first -- an incident Ava diagnosed but `ops` performs is still signed by ops' head
           (the Chair's QA3a ruling), not by her.

        THE WIDENING BAR IS NOT TOUCHED. The Chair ruled it stays absolute, and it must: this
        exemption plus "nobody approves their own widening" is what stops the CEO raising her own
        ceiling to G4 and then signing everything here. The rule lives in `Org.set_authority`, a
        different method, and it is not relaxed by this change.

        OVERSIGHT IS NOT LOST. `Kernel.decide` routes a non-Chair decider's own approval into
        `audit_samples` when `should_sample` fires, so the CEO's self-signed plans are still held
        out for the Chair to re-judge in `judge_sample` -- a disagreement costs her authority through
        `_earned_authority`. The Chair traded a blocking queue for an audit holdout, deliberately.
        """
        chain = []
        hod = self.head_of(task.get("dept_id"))
        if hod and hod["status"] in ("active", "probation"):
            chain.append(hod)
        ceo = self.ceo()
        if ceo and ceo["status"] in ("active", "probation") and all(c["id"] != ceo["id"] for c in chain):
            chain.append(ceo)
        # The author may be named bare ("emp_01…") or prefixed ("emp:emp_01…") — the plan body's
        # `author` is bare, while a CLI's principal actor is prefixed. They are the SAME person, and
        # "nobody approves their own plan" has to hold for both. Comparing the strings meant the
        # prefixed form never matched, so the rule quietly stopped applying to any path that
        # passed a principal: a department head could author a command and approve it themselves.
        author_id = (author or "").removeprefix("emp:") or None
        ceo_id = ceo["id"] if ceo else None
        for emp in chain:
            if emp["id"] == author_id and emp["id"] != ceo_id:
                continue          # nobody but the CEO may sign their own work
            if "approve" not in emp["stages"]:
                continue
            if self.authority_of(approver_ref(emp["id"]), task.get("task_class")) >= grade:
                return approver_ref(emp["id"])
        # THE EXEMPTION, as the last resort rather than a routing rule: the CEO's own plan, already
        # walked past every seat that could have signed it, and still inside her own ceiling. Below
        # her ceiling it is hers; at or above G4 it is the Chair's -- which is exactly the tag gate
        # the Chair asked for, because a critical tag RAISES the grade and this comparison is the
        # only thing standing behind it.
        if ceo and ceo_id == author_id and ceo["status"] in ("active", "probation") \
                and "approve" in ceo["stages"] \
                and self.authority_of(approver_ref(ceo_id), task.get("task_class")) >= grade:
            return approver_ref(ceo_id)
        return CHAIR

    def should_sample(self, plan_id: str, dept: str | None = None) -> bool:
        """Holdout audit: a fixed share of employee approvals is re-judged by the Chair."""
        return autonomy.sampled(f"audit:{plan_id}", self.policy(dept)["audit_sample_permille"] / 1000)

    def approver_track_record(self, approver: str, task_class: str | None) -> dict:
        """Outcomes of the plans this approver signed off, in one task class, since their authority last changed."""
        key = task_class or "*"
        since = self.conn.execute(
            "SELECT coalesce(max(ts), '') FROM events WHERE entity='authority' AND entity_id IN (?, ?)",
            (f"{approver}/{key}", f"{approver}/*")).fetchone()[0]
        rows = self.conn.execute(
            "SELECT a.id, a.decided_at, (SELECT o.verified FROM tasks e JOIN outputs o ON o.task_id=e.id "
            "  WHERE e.parent_id=a.parent_id AND e.stage='execute' AND o.verified IS NOT NULL "
            "  ORDER BY o.created_at DESC LIMIT 1) AS verified "
            "FROM tasks a WHERE a.stage='approve' AND a.decided_by=? AND a.outcome='approve' "
            "AND coalesce(a.task_class,'*')=? AND a.decided_at>? ORDER BY a.decided_at", (approver, key, since)).fetchall()
        verified_ok = sum(1 for r in rows if r["verified"] == 1)
        failed = sum(1 for r in rows if r["verified"] == 0)
        disagreed = self.conn.execute(
            "SELECT count(*) FROM audit_samples a JOIN tasks t ON t.id=a.task_id "
            "WHERE a.approver=? AND a.verdict='disagree' AND coalesce(t.task_class,'*')=? AND a.judged_at>?",
            (approver, key, since)).fetchone()[0]
        return {"approved": len(rows), "verified_ok": verified_ok, "verification_failed": failed,
                "audit_disagreements": disagreed, "since": since or None}

    def earned_authority_change(self, approver: str, task_class: str | None, promote_after: int,
                                cap: int) -> dict | None:
        """What the record says the approver's authority should become: down one on any incident since the
        last change, up one after `promote_after` clean verified successes (never above `cap`). The Chair is fixed.
        Returns the proposed change; the caller applies demotions at once and routes promotions per autonomy policy."""
        approver = normalize_authority_subject(approver)
        if approver == CHAIR:
            return None
        key = task_class or "*"
        current = self.authority_of(approver, task_class)
        rec = self.approver_track_record(approver, task_class)
        # ONE FAILURE IS AN EVENT; TWO ARE A PATTERN. The rule demoted on a single failed
        # verification -- with the audit the reason string itself quotes sitting at zero -- which
        # dropped a head's per-class ceiling below their wildcard. MEASURED LIVE 2026-11-26: four
        # HODs carry exactly that demotion, and because those departments produce almost entirely
        # `improvement` work their approvals left the department and the CEO held **225 of 372**
        # ready approvals. The reason string is the measurement: it names the corroboration and
        # counts none.
        #
        # TWO INDEPENDENT SIGNALS DEMOTE, AND ONLY THOSE. An audit disagreement is the Chair
        # re-judging a plan this approver signed and finding it wrong -- that is an observer whose
        # whole job is the second opinion, so it demotes on its own and always did. What needed a
        # second voice was the verifier's failed check: one of them is an event, two are a pattern.
        # So: two failures, or any disagreement, or both. What this removes is the ONE failure with
        # the audit at zero.
        if rec["verification_failed"] >= 2 or rec["audit_disagreements"] >= 1:
            new = max(-1, current - 1)
            reason = (f"demoted: {rec['verification_failed']} failed verification(s), "
                      f"{rec['audit_disagreements']} audit disagreement(s) since last change")
        elif rec["verified_ok"] >= promote_after and current < cap:
            new = current + 1
            reason = f"promoted: {rec['verified_ok']} verified successes with no incidents"
        else:
            return None
        return {"approver": approver, "task_class": key, "from": current, "to": new, "reason": reason}

    # ── reviews (evidence, not narrative) ─────────────────────────────────
    def review(self, eid: str) -> dict:
        e = self.employee(eid)
        runs = {r["kind"]: dict(r) for r in self.conn.execute(
            "SELECT kind, count(*) AS runs, sum(status='succeeded') AS succeeded, sum(status IN ('failed','timeout'))"
            " AS failed, sum(coalesce(tokens_in,0)+coalesce(tokens_out,0)) AS tokens, max(started_at) AS last_run "
            "FROM runs WHERE employee_id=? GROUP BY kind", (eid,))}
        executed = self.conn.execute(
            "SELECT count(*), sum(o.verified=1), sum(o.verified=0) FROM runs u JOIN outputs o ON o.run_id=u.id "
            "WHERE u.employee_id=? AND o.kind='execute'", (eid,)).fetchone()
        plans = self.conn.execute(
            "SELECT (SELECT a.outcome FROM task_needs n JOIN tasks a ON a.id=n.task_id WHERE n.needs_id=p.id "
            "  AND a.stage='approve') AS decision, (SELECT count(*) FROM tasks q WHERE q.parent_id=p.parent_id "
            "  AND q.stage='plan' AND q.rowid<p.rowid) AS prior "
            "FROM tasks p JOIN runs r ON r.task_id=p.id WHERE r.employee_id=? AND p.stage='plan' AND r.status='succeeded'",
            (eid,)).fetchall()
        authored = (len(plans), sum(1 for p in plans if p["decision"] == "approve" and p["prior"] == 0),
                    sum(1 for p in plans if p["decision"] == "reject"))
        approved = self.approver_track_record(approver_ref(eid), None)
        return {
            "employee": {k: e[k] for k in ("id", "name", "title", "dept", "status", "is_head", "hired_at")},
            "runs_by_stage": runs,
            "execution": {"results": executed[0], "verified_ok": executed[1] or 0, "verified_failed": executed[2] or 0},
            "planning": {"plans": authored[0], "approved_first_try": authored[1] or 0, "rejected": authored[2] or 0},
            "approving": approved,
            "authority": [r for r in self.authority_table() if r["approver"] == approver_ref(eid)],
        }
