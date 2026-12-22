"""work.db: the holarchic work graph. The only writer of tasks, task_needs, outputs and runs.

Every node is a task.
  work node   (stage IS NULL)  an outcome someone wants: blocked → open → (waiting) → done | failed | cancelled
  stage node  (stage = a role's step)  one unit of work by one role: ready → claimed → done | failed | cancelled

A work node's pipeline is the chain of its stage nodes, created one at a time as each finishes:

    research? → shape? → plan → approve → execute → verify      (retro on failure or rework)

`parent_id` is containment (the holarchy: a plan may decompose work into child work nodes, in any
department); `task_needs` is order (a node is ready only when everything it needs is done).
History is append-only: rework adds `execute#2`, a rejected plan adds `plan#2`.

Who may claim a stage (see `Claimant`): its assignee; else anyone in its department holding the
stage's role; executive members take department-less work. `approve` stages are claimable only by
their approver; `verify` never by the stage's executor. Bylaws decisions (which optional stages
run) come from `rules`, supplied by the kernel.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

from holon.core import contract, runtime_hooks, vocab
from holon.core.db import log_event, now, write_txn
from holon.execution import breaker, failure
from holon.core.ids import new_id
from holon.execution.staleness import fingerprint

TERMINAL = set(vocab.TERMINAL)
# a verify stage the kernel holds while it runs a result's machine checks and rubric judge: no verifier may
# claim it yet (that is the session the checks may save)
HELD, CHECKING = "awaiting the kernel's checks", "the kernel's checks are running"


class TransitionError(RuntimeError):
    pass


class NotFound(LookupError):
    pass


@dataclass
class Claimant:
    """Who is claiming. With no id: an unaffiliated pull-mode worker that may claim any ready stage."""
    id: str | None = None
    dept_id: str | None = None
    in_executive: bool = False
    stages: tuple[str, ...] = vocab.STAGES
    # The task classes this employee performs. None = no restriction (an unaffiliated worker, or
    # an employee whose record names none). A named list is a claim filter: the employee may
    # claim a stage whose work carries a task class, only if the class is one of theirs.
    task_classes: tuple[str, ...] | None = None

    # `is_head` and `is_ceo` WERE HERE AND NOTHING READ THEM -- a fact the kernel computed on every
    # claim (`is_ceo` cost an `org.ceo()` query) and no reader honoured. The claim's executive
    # reach is `in_executive`, a different field with a different meaning, which is why the pair
    # looked load-bearing and was not. Removed rather than wired, because wiring them would give
    # one claim two answers to "who may this body reach" -- and `in_executive` is the one the SQL
    # reads. Measured 2026-11-25: `grep -rn '(who|claimant)\.is_(head|ceo)' holon/` returns
    # nothing. `tests/test_claimant_fields.py` stops the next one.

    @property
    def ref(self) -> str | None:
        return f"emp:{self.id}" if self.id else None


class Rules:
    """Bylaws decisions the graph asks about. The kernel subclasses this with the department's
    profile and track record; the defaults run the minimal pipeline plan → approve → execute → verify."""

    def price_script(self, spec: dict) -> tuple[int, list[str]]:
        """The price of a command that runs unattended: the grade floor and the reasons for it.

        The kernel owns this. A command's price depends on the department's reach, the pilot list,
        the decision model and the command's own words — none of which the graph knows, and the
        graph is where a decompose's children are created. Without the kernel there is no price,
        and no price means no seat: the command would run on nobody's word.
        """
        raise RuntimeError("a script work must be priced by the kernel")

    def script_action_prices(self, work: dict, actions: list[dict],
                             actor: str | None) -> dict[int, tuple[int, list[str], str | None]]:
        """The price AND the seat for each of `work`'s actions that asks for a COMMAND, by index.

        The kernel owns this, and it must happen OUTSIDE the caller's transaction: the price may
        consult the decision model, and the model's own failure path opens a nested transaction —
        so asking inside `submit_retro`'s `BEGIN IMMEDIATE` destroyed the whole retro. See the note
        at the call site, and the same note at `decide`'s, which is the first copy of this defect.
        """
        raise RuntimeError("a script action must be priced by the kernel")

    def first_stage(self, work: dict) -> str:
        return "plan"

    def after_research(self, work: dict) -> str:
        return "plan"

    def after_shape(self, work: dict, research_requested: bool) -> str:
        return "research" if research_requested else "plan"

    def on_finished(self, work: dict) -> None:
        """Called (inside the transaction) when a work node reaches done, failed or cancelled."""

    def on_rework(self, work: dict, stage: dict, why: str) -> None:
        """Called when a stage's result sends work back (failed verification, rejection, failed execution)."""

    def fast_refusal(self, work: dict) -> str | None:
        """Why this work may not take the fast lane (None: it may). Without the kernel's grading, never."""
        return "the fast lane needs the kernel's grade floor"


def _lease(seconds: int) -> str:
    return (datetime.now(timezone.utc) + timedelta(seconds=seconds)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _is_index(value: Any) -> bool:
    """A list index: an int that is not a bool (True is 1, and a bool is not an edge)."""
    return isinstance(value, int) and not isinstance(value, bool)


def _row(r: sqlite3.Row | None) -> dict | None:
    return dict(r) if r is not None else None


def _dumps(v: Any) -> str | None:
    if v is None:
        return None
    return v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)


class Work:
    def __init__(self, conn: sqlite3.Connection, actor: str = vocab.CHAIR, rules: Rules | None = None):
        self.conn = conn
        self.actor = actor
        self.rules = rules or Rules()
        # kernel-applied decisions: a proposal's plan output carries {"apply": {"kind": k, ...}}; approving
        # it calls appliers[k](payload) inside the approval transaction, so decision and effect commit together
        self.appliers: dict[str, Callable[[dict], None]] = {}
        # Every ABNORMAL end of a run releases its budget reservation. The ledger lives
        # on the Kernel, which owns `$HOLON_HOME`; this layer only knows that a run
        # stopped, so the owner installs the callback and the transition stays here.
        self.run_terminated: Callable[[str], None] | None = None
        # The breaker, or None when the mechanism is off. It is injected rather than constructed
        # here because `Work` is also built by tests and tools that must not gate claims, and
        # because the heartbeat runs the working tree: switching a new gate on has to be a
        # deliberate config act, not a side effect of importing a module.
        self.breaker = None
        # Phase 8B opt-in objective binding checks (set by Kernel in multi_repo mode or
        # when [graph] validate_objective_links = true).
        self.validate_objective_links: bool = False
        self.strict_objective_binding: bool = False
        # Per-department override from `[graph.dept.<slug>] strict_objective_binding`
        # (populated by Kernel). A slug absent from the map falls back to the global flag.
        self.dept_strict_objective_binding: dict[str, bool] = {}
        self.objective_graph_loader: Callable[[], Any] | None = None
        # Sprint 4: the 4-tier approval router, installed by the Kernel. Called as
        # `fn(work, plan_body, grading) -> dict|None` inside `submit_plan`; a dict with
        # `route`/`approver`/`reason`/`policy_rule` overrides the caller's approver, and
        # `route == "policy_auto"` approves the plan on the spot (decided_by names the
        # policy, never a person). None keeps the pre-router behavior exactly.
        self.approval_router: Callable[[dict, dict, dict], dict | None] | None = None

    # ── primitives ────────────────────────────────────────────────────────
    def _event(self, entity: str, entity_id: str, frm: str | None, to: str | None, note: str | None = None,
               actor: str | None = None, trace_id: str | None = None) -> None:
        log_event(self.conn, entity, entity_id, frm, to, actor or self.actor or "kernel", note,
                  trace_id=trace_id)

    def _set(self, node_id: str, to: str, note: str | None = None, actor: str | None = None, **cols: Any) -> dict:
        node = self.get(node_id)
        allowed = vocab.STAGE_STATUSES if node["stage"] else vocab.WORK_STATUSES
        if to not in allowed:
            raise TransitionError(f"{to!r} is not a {'stage' if node['stage'] else 'work'} status")
        if node["status"] in TERMINAL and to != node["status"]:
            raise TransitionError(f"{node_id} is already {node['status']}")
        sets = "".join(f", {k}=?" for k in cols)
        self.conn.execute(f"UPDATE tasks SET status=?, updated_at=?{sets} WHERE id=?",
                          (to, now(), *cols.values(), node_id))
        self._event("task", node_id, node["status"], to, note, actor,
                    trace_id=node.get("root_id") or node_id)
        node.update(status=to, **cols)
        return node

    def _dept_id(self, ref: str | None) -> str | None:
        if not ref:
            return None
        r = self.conn.execute("SELECT id FROM departments WHERE id=? OR slug=?", (ref, ref)).fetchone()
        if r is None:
            raise NotFound(f"no department {ref}")
        return r["id"]

    def dependents(self, work_id: str) -> list[dict]:
        """What this work blocks: the tasks that name it in `task_needs` (plan 15 X3).

        `cmd_plan_show` used to run this query itself, against `k.work.conn` -- a caller reaching into
        the writer's connection to ask the writer's own question. The query is the same one `_set`
        uses to unblock dependents, so it belongs beside it rather than in a command.
        """
        return [self.get(r[0]) for r in
                self.conn.execute("SELECT task_id FROM task_needs WHERE needs_id=?", (work_id,))]

    # ── reads ─────────────────────────────────────────────────────────────
    def get(self, node_id: str) -> dict:
        t = _row(self.conn.execute("SELECT * FROM tasks WHERE id=?", (node_id,)).fetchone())
        if t is None:
            raise NotFound(f"no task {node_id}")
        return t

    get_task = get

    def work_of(self, node: dict | str) -> dict:
        node = self.get(node) if isinstance(node, str) else node
        return node if node["stage"] is None else self.get(node["parent_id"])

    def get_run(self, run_id: str) -> dict:
        r = _row(self.conn.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone())
        if r is None:
            raise NotFound(f"no run {run_id}")
        return r

    def stages(self, work_id: str, stage: str | None = None, status: str | None = None) -> list[dict]:
        q, args = "SELECT * FROM tasks WHERE parent_id=? AND stage IS NOT NULL", [work_id]
        if stage:
            q += " AND stage=?"
            args.append(stage)
        if status:
            q += " AND status=?"
            args.append(status)
        return [dict(r) for r in self.conn.execute(q + " ORDER BY created_at, rowid", args)]

    def latest(self, work_id: str, stage: str, status: str | None = None) -> dict | None:
        s = self.stages(work_id, stage, status)
        return s[-1] if s else None

    def children(self, work_id: str) -> list[dict]:
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM tasks WHERE parent_id=? AND stage IS NULL ORDER BY created_at, rowid", (work_id,))]

    def needs(self, node_id: str) -> list[str]:
        return [r[0] for r in self.conn.execute("SELECT needs_id FROM task_needs WHERE task_id=?", (node_id,))]

    def linked_stage(self, node: dict, stage: str) -> dict | None:
        """The stage `node` was opened to judge, resolved through `task_needs` first.

        Works imported before the link existed — or written by a path that never wrote it —
        carry stages with NO needs rows at all (measured live 2026-12-22: every stage of one
        work, 61 approve stages on the holding shard, hundreds across the venture shards).
        Indexing `needs(...)[0]` on those crashed a wake's verify claim with IndexError
        AFTER the run row was already open. For them the link is reconstructed by order:
        the latest DONE `stage` created before `node`. `None` when neither resolves — a
        caller refuses or skips; it never indexes an empty list."""
        needs = self.needs(node["id"])
        if needs:
            return self.get(needs[0])
        prior = [s for s in self.stages(node["parent_id"], stage, "done")
                 if s["created_at"] <= node["created_at"]]
        return prior[-1] if prior else None

    def output(self, node_id: str) -> dict | None:
        o = _row(self.conn.execute("SELECT * FROM outputs WHERE task_id=? ORDER BY created_at DESC, rowid DESC LIMIT 1",
                                   (node_id,)).fetchone())
        if o:
            o["body"] = json.loads(o["body"])
        return o

    def approved_plan(self, work_id: str) -> dict | None:
        """The latest plan stage whose approval succeeded, with its output and approval."""
        for a in reversed(self.stages(work_id, "approve", "done")):
            if a["outcome"] == "approve":
                plan = self.linked_stage(a, "plan")
                if plan is None:
                    continue
                return {**plan, "output": self.output(plan["id"]), "approval": a}
        return None

    def pending_approval(self, work_id: str) -> dict | None:
        return self.latest(work_id, "approve", "ready") or self.latest(work_id, "approve", "claimed")

    def plan_for_approval(self, approve_id: str) -> dict:
        node = self.get(approve_id)
        plan = self.linked_stage(node, "plan")
        if plan is None:
            raise NotFound(f"{approve_id} has no plan stage to review")
        return {**plan, "output": self.output(plan["id"])}

    def resolve_approval(self, ref: str) -> dict:
        """An approve stage from its own id, its plan stage's id, or its work node's id."""
        node = self.get(ref)
        if node["stage"] == "approve":
            return node
        if node["stage"] == "plan":
            r = self.conn.execute("SELECT t.* FROM task_needs n JOIN tasks t ON t.id=n.task_id "
                                  "WHERE n.needs_id=? AND t.stage='approve'", (ref,)).fetchone()
            if r:
                return dict(r)
        if node["stage"] is None:
            p = self.pending_approval(node["id"])
            if p:
                return p
        raise NotFound(f"{ref} has no pending approval")

    def last_execute_output(self, work_id: str) -> dict | None:
        for s in reversed(self.stages(work_id, "execute")):
            o = self.output(s["id"])
            if o:
                return {**o, "stage": s}
        return None

    def executor_of(self, work_id: str) -> str | None:
        r = self.conn.execute("SELECT r.employee_id FROM runs r JOIN tasks t ON t.id=r.task_id "
                              "WHERE t.parent_id=? AND t.stage='execute' ORDER BY r.started_at DESC LIMIT 1",
                              (work_id,)).fetchone()
        return r[0] if r else None

    def list(self, *, kind: str = "work", status: str | None = None, stage: str | None = None,
             dept_id: str | None = None, assignee: str | None = None, approver: str | None = None,
             parent_id: str | None = None, root_id: str | None = None, project_ref: str | None = None,
             limit: int = 50) -> list[dict]:
        q, args = "SELECT * FROM tasks WHERE 1=1", []
        if kind == "work":
            q += " AND stage IS NULL"
        elif kind == "stage":
            q += " AND stage IS NOT NULL"
        if status:
            q += " AND status IN (%s)" % ",".join("?" * len(status.split(",")))
            args += status.split(",")
        for col, val in (("stage", stage), ("dept_id", dept_id), ("assignee", assignee), ("approver", approver),
                         ("parent_id", parent_id), ("root_id", root_id), ("project_ref", project_ref)):
            if val:
                q += f" AND {col}=?"
                args.append(val)
        q += " ORDER BY priority, created_at, rowid LIMIT ?"
        return [dict(r) for r in self.conn.execute(q, [*args, limit])]

    def awaiting_approval(self, approver: str | None = vocab.CHAIR) -> list[dict]:
        q = ("SELECT a.*, w.title AS work_title FROM tasks a JOIN tasks w ON w.id=a.parent_id "
             "WHERE a.stage='approve' AND a.status IN ('ready','claimed')")
        args: list = []
        if approver:
            q += " AND a.approver=?"
            args.append(approver)
        return [dict(r) for r in self.conn.execute(q + " ORDER BY a.grade DESC, a.priority, a.created_at", args)]

    def events(self, entity_id: str | None = None, limit: int = 50) -> list[dict]:
        if entity_id:
            rows = self.conn.execute("SELECT * FROM events WHERE entity_id=? ORDER BY seq DESC LIMIT ?", (entity_id, limit))
        else:
            rows = self.conn.execute("SELECT * FROM events ORDER BY seq DESC LIMIT ?", (limit,))
        return [dict(r) for r in rows]

    def max_employee_grade(self, task_class: str | None = None) -> int:
        """The highest grade any active or probation employee can sign. -1 when nobody can sign.

        ONE DEFINITION, shared: `Work.propose` warns against this ceiling at mint time (G1(b) and
        `doctor`'s `approvals.unreachable` reports the same number, so the finding an operator reads
        and the warning a proposal emits cannot describe different worlds. Written as one constant
        on `Work` because `Work` owns this connection and holds no reference to `Org`; the SQL is
        `Org.authority_of(approver, task_class)` maxed, which prefers the per-class row and
        falls back to `*`.

        -1 rather than 0: a grade of 0 is signable by someone holding G0, and an empty roster holds
        nothing. 0 would make every proposal look signable by nobody in particular -- the quiet form
        of the exact bug this method exists to end.
        """
        # `approver_ref` is `emp:<employee_id>`, so the join is `substr(approver, 5)`, not a
        # `REPLACE`: stripping `'emp_'` leaves a leading colon and matches nobody, which reads as an
        # empty roster -- every proposal then "exceeds" a ceiling of -1 and the warning is noise.
        # Measured: that first version made all 6 guard tests wrong in the same direction at once.
        # AND `task_class` IS PASSED THROUGH, because the ceiling and the routing rule must read one
        # population. `Org.max_employee_grade` had the same hole: it read the `*` row only while
        # `authority_of` reads the per-class row first, so the CEO holding G3 `*` and G2
        # `improvement` was reported as a ceiling of 3 while 96 ready G3 approvals at that class sat
        # named to them, unsignable. Both twins take the class now; the SQL picks the per-class row
        # when one exists for that approver and falls back to `*` otherwise, exactly as
        # `authority_of` does.
        rows = self.conn.execute(
            "SELECT max(a.max_grade) FROM authority a JOIN employees e ON e.id = "
            "substr(a.approver, 5) WHERE a.approver LIKE 'emp:%' "
            "AND a.task_class = COALESCE("
            "  (SELECT a2.task_class FROM authority a2 WHERE a2.approver = a.approver "
            "   AND a2.task_class = ? LIMIT 1), '*') "
            "AND e.status IN ('active','probation')", (task_class or "*",)).fetchone()
        return rows[0] if rows and rows[0] is not None else -1


    def counts(self) -> dict[str, dict[str, int]]:
        work = {r[0]: r[1] for r in self.conn.execute(
            "SELECT status, count(*) FROM tasks WHERE stage IS NULL GROUP BY status")}
        ready = {r[0]: r[1] for r in self.conn.execute(
            "SELECT stage, count(*) FROM tasks WHERE stage IS NOT NULL AND status='ready' GROUP BY stage")}
        return {"work": work, "ready_stages": ready}

    def ancestry(self, node_id: str) -> list[dict]:
        chain, cur = [], self.work_of(node_id)
        while cur.get("parent_id"):
            cur = self.get(cur["parent_id"])
            chain.append(cur)
        return chain

    # ── intake ────────────────────────────────────────────────────────────
    def add_work(self, title: str, intent: str, **kw: Any) -> dict:
        with write_txn(self.conn):
            w = self._add_work(title, intent, **kw)
        return self.get(w["id"])

    def _add_work(self, title: str, intent: str, *, acceptance=None, project_ref=None, parent_id=None, dept=None,
                  assignee=None, requested_by=None, priority=3, source=vocab.CHAIR, task_class=None, risk="normal",
                  workdir=None, due=None, max_attempts=2, needs=None, expand=True, lane="full",
                  objective_id=None, blocked_reason=None) -> dict:
        if not title or not title.strip() or not intent or not intent.strip():
            raise ValueError("title and intent are required")
        if source not in vocab.SOURCES:
            raise ValueError(f"source must be one of {vocab.SOURCES}")
        if risk not in vocab.RISKS:
            raise ValueError(f"risk must be one of {vocab.RISKS}")
        if priority not in vocab.PRIORITIES:
            raise ValueError(f"priority must be one of {vocab.PRIORITIES}")
        if lane not in vocab.LANES:
            raise ValueError(f"lane must be one of {vocab.LANES}")
        if lane == "script" and expand:
            raise ValueError("script work comes only from an approved operation (holon operation add)")
        parent = self.get(parent_id) if parent_id else None
        if parent and parent["stage"]:
            raise TransitionError("work can only be nested under work, not under a stage")
        dept_id = self._dept_id(dept)
        if parent and not objective_id:  # work under an objective serves it, however deep
            objective_id = parent["objective_id"] or (parent["id"] if parent["task_class"] == "objective" else None)
        _exempt_classes = {"incident", "repair", "evolution", "board", "skill-refinement", "improvement"}
        _obj_warn: str | None = None
        # Per-department override: `[graph.dept.<slug>] strict_objective_binding` beats the
        # global `[graph] strict_objective_binding` for work bound to that department.
        _strict = self.strict_objective_binding
        if dept_id and self.dept_strict_objective_binding:
            _drow = self.conn.execute("SELECT slug FROM departments WHERE id=?", (dept_id,)).fetchone()
            if _drow is not None:
                _ov = self.dept_strict_objective_binding.get(_drow["slug"])
                if _ov is not None:
                    _strict = _ov
        if self.validate_objective_links and (str(task_class or "").strip().lower() not in _exempt_classes):
            _vfn = runtime_hooks.get("graph.validate_task_binding")
            if _vfn is not None:
                _graph = None
                if self.objective_graph_loader is not None:
                    try:
                        _graph = self.objective_graph_loader()
                    except Exception:
                        _graph = None
                if not objective_id:
                    if _strict:
                        raise ValueError(
                            "strict task binding requires objective_id "
                            "(bind to `<venture>:OB-xxx` or `holding:IN-xxx` via `holon graph tree`)"
                        )
                    _obj_warn = (
                        "objective_unlinked: task created without objective_id; "
                        "bind to `<venture>:OB-xxx` or `holding:IN-xxx`"
                    )
                elif _graph is not None:
                    _res = _vfn(_graph, objective_id, None, strict=False)
                    if not _res.ok:
                        _msg = "; ".join(_res.errors)
                        _rem = "; ".join(_res.remediation)
                        if _strict:
                            raise ValueError(f"{_msg}" + (f" — {_rem}" if _rem else ""))
                        _obj_warn = f"objective_unlinked: {_msg}"
        if assignee:
            emp = self.conn.execute("SELECT dept_id, status FROM employees WHERE id=?", (assignee,)).fetchone()
            if emp is None or emp["status"] == "retired":
                raise NotFound(f"no active employee {assignee}")
            dept_id = dept_id or emp["dept_id"]
        tid, ts = new_id("task"), now()
        needs = needs or []
        pending = [n for n in needs if self.get(n)["status"] != "done"]
        status = "blocked" if pending else "open"
        self.conn.execute(
            "INSERT INTO tasks (id, root_id, parent_id, depth, dept_id, assignee, requested_by, source, title, intent,"
            " acceptance, task_class, project_ref, workdir, priority, risk, status, max_attempts, due, created_at,"
            " updated_at, lane, objective_id) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (tid, parent["root_id"] if parent else tid, parent_id, (parent["depth"] + 1) if parent else 0, dept_id,
             assignee, requested_by or self.actor, source, title.strip(), intent.strip(), acceptance, task_class,
             project_ref or (parent["project_ref"] if parent else None),
             workdir or (parent["workdir"] if parent else None), priority, risk, status, max_attempts, due, ts, ts,
             lane, objective_id))
        for n in needs:
            self.conn.execute("INSERT INTO task_needs VALUES (?,?)", (tid, n))
        if blocked_reason:
            # Why this node is blocked: a stale plan, a sub-task that failed, or -- for a
            # materialized operation step -- the conditional edge it waits behind.
            self.conn.execute("UPDATE tasks SET blocked_reason=? WHERE id=?", (blocked_reason, tid))
        self._event("task", tid, None, status, f"work from {source}" + (f", blocked on {len(pending)}" if pending else ""),
                    trace_id=tid)
        if _obj_warn:
            self._event("task", tid, None, None, _obj_warn, actor="kernel", trace_id=tid)
        work = self.get(tid)
        if status == "open" and expand:
            self._expand(work)
        return work

    def _expand(self, work: dict) -> dict:
        if self._step_marker(work):
            # A materialized operation step: the kernel runs a kernel-kind step (its standing
            # plan is already approved; the execute stage is the kernel's alone), and a
            # body-kind step runs the ordinary pipeline.
            return self._expand_step(work)
        if work["lane"] == "fast":
            why = self.rules.fast_refusal(work)
            if why is None:
                return self.fast_track(work)
            self._set_lane(work, "full", f"not fast: {why}")
        return self._add_stage(work, self.rules.first_stage(work), [])

    def _expand_step(self, work: dict) -> dict:
        """A step node's own entry into work. The execute stage is created HERE, when the node
        opens -- not when it is declared: a stage created while its node waits is claimable, and
        the script lane's claim query reads the stage, not the node."""
        step = self._step_of(work) or {}
        if step.get("kind") in vocab.STEP_KINDS_KERNEL:
            if self.latest(work["id"], "execute"):
                return self.get(work["id"])
            approves = self.stages(work["id"], "approve", "done")
            if not approves:
                raise TransitionError(f"step {work['id']} has no approved plan to run")
            return self._add_stage(work, "execute", [approves[-1]["id"]], assignee=work.get("assignee"))
        return self._add_stage(work, self.rules.first_stage(work), [])

    def _set_lane(self, work: dict, lane: str, note: str) -> None:
        self.conn.execute("UPDATE tasks SET lane=?, updated_at=? WHERE id=?", (lane, now(), work["id"]))
        self._event("task", work["id"], f"lane:{work['lane']}", f"lane:{lane}", note)
        work["lane"] = lane

    def _standing_plan(self, work: dict, body: dict, note: str, decided_by: str, grade: int, **cols) -> dict:
        """A plan stage and its approval recorded as already decided (an operation's standing plan, or the fast
        lane's), so the execute stage it opens reads like any other approved work."""
        p = self._add_stage(work, "plan", [])
        self._output(p["id"], None, "plan", body, note)
        self._set(p["id"], "done", note, "kernel", outcome="plan", grade=grade, **cols)
        # THE APPROVE ROW CARRIES THE SAME DERIVATION AS THE PLAN BESIDE IT. This writer was the
        # fifth to mint a bare grade -- round 131 fixed four by hand and missed it, because the
        # defect was found by reading the live queue (227 approvals with no reasons) rather than by
        # enumerating writers. The guard `EveryApproveWriterCarriesTheDerivationCase` now reads
        # every `_add_stage(..., "approve")` call in this file and requires this keyword, so the
        # sixth cannot be added silently.
        a = self._add_stage(work, "approve", [p["id"]], approver=decided_by, grade=grade,
                            grade_floor=cols.get("grade_floor", grade),
                            grade_proposed=cols.get("grade_proposed", grade),
                            grade_reasons=cols.get("grade_reasons")
                            or _dumps([note] if note else
                                      [f"a standing plan, already decided: floor G{grade}"]))
        self._set(a["id"], "done", note, "kernel", outcome="approve", decided_by=decided_by, decided_at=now())
        return a

    def fast_track(self, work: dict) -> dict:
        """Fast lane: operation work (the kernel's grade floor is G0) gets one execute stage whose executor plans
        and acts in the same session; the result is graded again and judged before the work closes."""
        a = self._standing_plan(work, {"kind": "plan", "lane": "fast", "author": None, "writes": [],
                                       "findings": "Fast lane: operation work (grade floor G0). Plan the steps "
                                                   "yourself and act in one session.",
                                       "steps": [work["intent"]]},
                                "fast lane: operation work, no separate plan", "lane:fast", 0, grade_floor=0,
                                grade_reasons=_dumps(["fast lane: the kernel's grade floor is G0"]))
        return self._add_stage(work, "execute", [a["id"]])

    def _add_stage(self, work: dict, stage: str, needs: list[str], *, assignee: str | None = None,
                   approver: str | None = None, attempt: int = 1, **cols: Any) -> dict:
        if stage not in vocab.STAGES:
            raise ValueError(f"unknown stage {stage}")
        sid, ts = new_id("task"), now()
        n = len(self.stages(work["id"], stage)) + 1
        if assignee is None and work["assignee"] and self._performs(work["assignee"], stage):
            assignee = work["assignee"]  # the work's assignee takes every stage their roles perform
        elif assignee and not self._performs(assignee, stage):
            assignee = None  # e.g. a planner named as executor: leave it to the department
        self.conn.execute(
            "INSERT INTO tasks (id, root_id, parent_id, depth, stage, dept_id, assignee, approver, requested_by, source,"
            " title, intent, acceptance, task_class, project_ref, workdir, priority, risk, status, attempt,"
            " max_attempts, created_at, updated_at, lane) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (sid, work["root_id"], work["id"], work["depth"] + 1, stage, work["dept_id"], assignee, approver,
             work["requested_by"], "kernel", f"{stage}{'#' + str(n) if n > 1 else ''}: {work['title']}",
             work["intent"], work["acceptance"], work["task_class"], work["project_ref"], work["workdir"],
             work["priority"], work["risk"], "ready", attempt, work["max_attempts"], ts, ts, work["lane"]))
        for x in needs:
            self.conn.execute("INSERT INTO task_needs VALUES (?,?)", (sid, x))
        if cols:
            self.conn.execute(f"UPDATE tasks SET {', '.join(f'{k}=?' for k in cols)} WHERE id=?", (*cols.values(), sid))
        self._event("task", sid, None, "ready", f"{stage} stage of {work['id']}",
                    trace_id=work.get("root_id") or work["id"])
        return self.get(sid)

    def _performs(self, employee_id: str, stage: str) -> bool:
        r = self.conn.execute("SELECT roles FROM employees WHERE id=?", (employee_id,)).fetchone()
        return bool(r) and vocab.STAGE_ROLE[stage] in json.loads(r["roles"] or "[]")

    def _output(self, node_id: str, run_id: str | None, kind: str, body: dict, summary: str | None = None,
                documentation: str | None = None) -> str:
        oid = new_id("output")
        self.conn.execute("INSERT INTO outputs (id, task_id, run_id, kind, body, summary, documentation, created_at)"
                          " VALUES (?,?,?,?,?,?,?,?)",
                          (oid, node_id, run_id, kind, json.dumps(body, ensure_ascii=False), summary, documentation,
                           now()))
        return oid

    # ── claiming ──────────────────────────────────────────────────────────
    def claim(self, who: Claimant, stages: tuple[str, ...] | list[str] | None = None, driver: str | None = None,
              task_id: str | None = None, token_hash: str | None = None,
              exclude_depts: list[str] | None = None, smoke_depts: list[str] | None = None,
              max_running: int | None = None,
              exclude_tasks: list[str] | None = None, kernel: bool = False,
              max_repair_in_flight: int | None = None) -> tuple[dict, dict] | None:
        """Atomically claim the next ready stage this employee may do. A stale execute stage (its plan's
        written paths changed since approval) is cancelled and a fresh plan stage queued instead.
        `max_running`: refuse if the employee already has that many runs in flight (checked atomically).
        A script-lane execute stage is the kernel's alone (`kernel=True`): no agent ever runs a script."""
        stages = [s for s in (stages or who.stages) if s in who.stages]
        if not stages:
            return None
        while True:
            with write_txn(self.conn):
                if max_running is not None and who.id and self.conn.execute(
                        "SELECT count(*) FROM runs WHERE employee_id=? AND status='running'",
                        (who.id,)).fetchone()[0] >= max_running:
                    return None
                q = f"SELECT t.* FROM tasks t WHERE t.status='ready' AND t.stage IN ({','.join('?' * len(stages))})"
                # A stage whose WORK is closed is not work. The claim query never asked whether
                # the parent was still live, and the kernel's two incident-closure paths close a
                # work with `_set` -- which writes the work's status and touches no stage -- so a
                # closed incident left its `research` stage `ready` and claimable. Measured on the
                # live instance (2026-11-13): 746 claimable stages belonged to works that were
                # `done`, `failed` or `cancelled`, and the FIRST row this query returned (priority
                # 1, oldest first) was a stage on an incident closed eight days earlier. An agent
                # that woke spent a whole body session on work that was already over. The work's
                # own comment says it: "a stage left ready there is still claimable".
                # A retro is the one stage that CANNOT land, and exists to say so. `_finish`
                # preserves it on a `done` or `failed` work on purpose (below), so the review of a
                # failure survives the failure -- and then this guard, added by `cd8092e`, declared
                # `failed` dead and the orphan reaper cancelled the stage. Measured live
                # (2026-11-14): 8 failed works carried a retro child, every one cancelled, and zero
                # retro runs existed on any failed parent. The one stage that exists to learn from a
                # failure was the one stage that could never run. `cancelled` is still dead: that is
                # the Chair stopping the work, not a result to review.
                q += (" AND (EXISTS (SELECT 1 FROM tasks w WHERE w.id=t.parent_id AND "
                      "w.status NOT IN ('done','failed','cancelled')) OR (t.stage='retro' AND "
                      "EXISTS (SELECT 1 FROM tasks w WHERE w.id=t.parent_id AND "
                      "w.status<>'cancelled')))")
                q += " AND t.lane='script' AND t.stage='execute'" if kernel else \
                    " AND NOT (t.lane='script' AND t.stage='execute')"
                q += " AND NOT (t.stage='verify' AND coalesce(t.blocked_reason,'') IN (?,?))"
                args: list = list(stages) + [HELD, CHECKING]
                if who.id:
                    # The pool branch: work nobody is assigned to, that this employee may pick up.
                    # The task-class gate lives here and nowhere else: it narrows what an employee
                    # *chooses*, never what the Chair *directs*. A work assigned to this employee
                    # stays theirs — otherwise the gate would strand it, since no one else may
                    # claim assigned work.
                    pool = ("t.assignee IS NULL AND (t.dept_id=? OR (t.dept_id IS NULL AND ?) OR "
                            "(t.stage='verify' AND ?))")
                    if who.task_classes:
                        # the employee's record narrows them: they may pick up a stage whose work
                        # names a task class only if that class is one of theirs (work that names
                        # no class is anyone's). The filter is in the query, so the claim is atomic.
                        pool += (f" AND (t.task_class IS NULL OR t.task_class IN "
                                 f"({','.join('?' * len(who.task_classes))}))")
                    q += (" AND ((t.stage='approve' AND t.approver=?) OR (t.stage<>'approve' AND (t.assignee=? OR ("
                          + pool + "))))"
                          " AND NOT (t.stage='verify' AND EXISTS (SELECT 1 FROM task_needs n JOIN runs r"
                          "  ON r.task_id=n.needs_id WHERE n.task_id=t.id AND r.kind='execute' AND r.employee_id=?))")
                    args += [who.ref, who.id, who.dept_id, 1 if who.in_executive else 0,
                             1 if who.in_executive else 0]
                    if who.task_classes:
                        args += list(who.task_classes)
                    args += [who.id]
                else:
                    q += " AND t.stage<>'approve'"
                if task_id:
                    q += " AND (t.id=? OR t.parent_id=?)"
                    args += [task_id, task_id]
                if exclude_depts:
                    q += f" AND coalesce(t.dept_id, '') NOT IN ({','.join('?' * len(exclude_depts))})"
                    args += list(exclude_depts)
                if smoke_depts:
                    # The smoke gate seals a department whose critical checks fail -- and the
                    # checks most often fail BECAUSE the thing they measure is broken. Gating
                    # `repair`/`retro` too made that self-sealing: measured live 2026-12-05, five
                    # `unit.failed` heal works sat `ready` for days while their own departments
                    # were smoke-blocked, so nothing could ever claim the repair. Remediation is
                    # the one lane a smoke gate must never hold; budget ceilings (`exclude_depts`)
                    # still bind it, because a runaway bound is not a measurement of brokenness.
                    # A PROBING gate is the same shape one level up: the breaker's half-open
                    # probe IS the recovery run, and a smoke gate that refuses it re-locks the
                    # subject forever -- `revert_stale_probes` re-gates after 900 s of silence
                    # the gate itself caused.
                    q += (" AND (t.stage IN ('repair','retro') OR coalesce(t.dept_id, '') NOT IN "
                          f"({','.join('?' * len(smoke_depts))})"
                          " OR EXISTS (SELECT 1 FROM automation_gates g WHERE g.state='probing' AND ("
                          "g.subject_key = 'work:' || t.parent_id"
                          " OR (t.requested_by LIKE 'recurring:%'"
                          "     AND g.subject_key = 'template:' || substr(t.requested_by, 11)))))")
                    args += list(smoke_depts)
                if exclude_tasks:
                    # THE BREAKER HOLDS A SUBJECT, NOT THE REPAIR THAT CLEARS IT. A subject-level
                    # operational/efficacy gate (raised on a schedule or work) would otherwise
                    # exclude the very `repair` stage opened to fix it -- the self-sealing
                    # deadlock. The bypass is scoped to AUTHORIZED remediation: a repair work the
                    # heal pass opened, marked by its `heal key:` intent. A hand-made repair stage
                    # is held like any other work. Cordon, max_1_in_flight and the F11 oscillation
                    # guard still bind it (enforced at heal and claim time); the bounded
                    # repair-concurrency cap below keeps a failing repair from thrashing.
                    q += (f" AND (t.id NOT IN ({','.join('?' * len(exclude_tasks))})"
                          " OR (t.stage='repair' AND t.task_class='repair'"
                          " AND t.intent LIKE '%heal key:%'))")
                    args += list(exclude_tasks)
                if max_repair_in_flight is not None:
                    # BOUNDED REPAIR CONCURRENCY. An authorized repair is claimable only while
                    # fewer than `max_repair_in_flight` repair runs are going across the estate;
                    # past the cap the query skips it and picks the next eligible task, so a
                    # finding that keeps failing cannot buy unbounded bodies. 0 disables repair
                    # claiming entirely. Per-subject thrash is bounded by the breaker's re-gate on
                    # failure and the F11 oscillation guard.
                    q += (" AND (NOT (t.stage='repair' AND t.task_class='repair'"
                          " AND t.intent LIKE '%heal key:%') OR (SELECT count(*) FROM runs r"
                          " WHERE r.status='running' AND r.task_id IN (SELECT id FROM tasks"
                          " WHERE stage='repair')) < ?)")
                    args += [max_repair_in_flight]
                # A WORKDIR IS SINGLE-FLIGHT. Guardrail snapshots, writes/reads
                # fingerprints and verify baselines are per-run, but the tree is
                # shared: two bodies in one workdir cannot be told apart —
                # measured live 2026-12-21, an execute's declared report write
                # landed inside a concurrent read-only plan's snapshot window
                # and the plan was failed `result contract breach: plan run
                # modified the working directory`. The dept cap counts RUNS,
                # not trees; refuse a stage whose workdir an in-flight run
                # already occupies. NULL/empty workdirs stay unconstrained.
                q += (" AND (t.workdir IS NULL OR t.workdir='' OR t.workdir NOT IN "
                      "(SELECT t2.workdir FROM runs r JOIN tasks t2 ON t2.id=r.task_id "
                      "WHERE r.status='running' AND t2.workdir IS NOT NULL AND t2.workdir<>''))")
                # An `approve` stage sorts one priority band ahead of everything else the same
                # claimant could pick: approvals are the graph's only unblock, and measured live
                # they starved behind routine work — an approver's wake found a repair or a
                # refusal first every time. The boost is one band, not a jump to the front: a
                # genuinely urgent (priority 0/1) item still claims first, and the boost binds
                # only the approver's own queue because `approve` rows are claimed by name.
                row = self.conn.execute(
                    q + " ORDER BY max(0, t.priority - (t.stage='approve')), t.created_at,"
                        " t.rowid LIMIT 1", args).fetchone()
                if row is None:
                    return None
                node = dict(row)
                if node["stage"] == "execute" and self._stale(node):
                    work = self.get(node["parent_id"])
                    self._set(node["id"], "cancelled", "stale plan: written paths changed since approval")
                    self._add_stage(work, "plan", [node["id"]], blocked_reason="stale_plan")
                    self.rules.on_rework(work, node, "stale plan")
                    if task_id:
                        return None
                    continue
                node = self._set(node["id"], "claimed", f"claimed by {who.ref or self.actor}", actor=who.ref)
                run = self._open_run(node, who, driver, token_hash)
            return node, run

    def _stale(self, execute: dict) -> bool:
        plan = self.approved_plan(execute["parent_id"])
        if not plan or not plan["output"]:
            return False
        body = plan["output"]["body"]
        # Reads and writes are both re-hashed: a plan that reads mutable state goes stale when
        # that state moves, exactly as one that writes it does. Either fingerprint being absent
        # means that dimension is undeclared, and an undeclared dimension fails open (the
        # pre-existing contract: `writes` worked this way before reads existed at all).
        if not body.get("writes_fingerprint") and not body.get("reads_fingerprint"):
            return False
        if body.get("writes_fingerprint") and \
                fingerprint(execute["workdir"], body.get("writes") or []) != body["writes_fingerprint"]:
            return True
        return bool(body.get("reads_fingerprint")) and \
            fingerprint(execute["workdir"], body.get("reads") or []) != body["reads_fingerprint"]

    def _open_run(self, node: dict, who: Claimant, driver: str | None, token_hash: str | None) -> dict:
        rid, ts = new_id("run"), now()
        self.conn.execute(
            "INSERT INTO runs (id, task_id, kind, employee_id, driver, attempt, lease_until, heartbeat_at, started_at,"
            " token_hash, trace_id) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (rid, node["id"], node["stage"], who.id, driver, node["attempt"], _lease(vocab.LEASE_S[node["stage"]]),
             ts, ts, token_hash, node.get("root_id") or node["id"]))
        self._event("run", rid, None, "running", f"{node['stage']} {node['id']}",
                    actor=who.ref or self.actor, trace_id=node.get("root_id") or node["id"])
        return self.get_run(rid)

    def _close_run(self, run_id: str, status: str, exit_code: int | None = None, **metrics: Any) -> dict:
        run = self.get_run(run_id)
        if run["status"] != "running":
            raise TransitionError(f"run {run_id} is already '{run['status']}'")
        # THE CLASS IS READ BEFORE THE STATUS IS WRITTEN, BECAUSE THE CLASS CAN CORRECT IT.
        # `result_landed` means the harness reported that the run's result was ALREADY IN when it
        # tried to stop: the result landed, and what failed is the driver's bookkeeping. The class
        # was added for exactly that and only ever NAMED the condition -- `disposition_for` has no
        # arm for it, so it fell through the catch-all to ("agent", 3), and four such firings gated
        # the automation that had WORKED, with only the Chair's release() as an exit
        # (`enter_probing` refuses a blank `check_id`). MEASURED LIVE 2026-11-25: 154 of 969
        # failures, 15.9%.
        #
        # A BUDGET CANNOT EXPRESS "THIS IS NOT A FAILURE": `disposition_for` returns
        # `(mode, retry_budget)` and `record_failure` computes `limit = budget + 1`, so budget 0
        # means gate on the FIRST failure -- the opposite of the intent. Only the status can say it,
        # and this is the one writer of `runs.status`.
        cls = evidence = None
        if status in ("failed", "timeout"):
            cls, evidence = failure.classify_log(run.get("log_path"), driver=run.get("driver"))
            if cls == "result_landed":
                status = "succeeded"
        ended = now()
        # WALL-CLOCK DURATION ON EVERY TERMINAL CLOSE. `set_run_usage` only runs on the submit
        # path, so a run closed by the lease sweep, an abandon or a crash recorded NULL
        # `duration_s` -- measured live 2026-12-08, every recent `timeout` run was telemetry-blind.
        # started_at -> ended_at is the kernel's own clock and needs no self-report; coalesce
        # keeps a driver-measured value when one was written first.
        dur = None
        try:
            from datetime import datetime, timezone
            t0 = datetime.fromisoformat((run.get("started_at") or "").replace("Z", "+00:00"))
            t1 = datetime.fromisoformat(ended.replace("Z", "+00:00"))
            dur = max(0.0, (t1 - t0).total_seconds())
        except (TypeError, ValueError):
            dur = None
        self.conn.execute(
            "UPDATE runs SET status=?, ended_at=?, exit_code=?, tokens_in=coalesce(?, tokens_in),"
            " tokens_out=coalesce(?, tokens_out), tokens_total=coalesce(?, tokens_total),"
            " cost=coalesce(?, cost),"
            " duration_s=coalesce(duration_s, ?) WHERE id=?",
            (status, ended, exit_code, metrics.get("tokens_in"), metrics.get("tokens_out"),
             metrics.get("tokens_total"), metrics.get("cost"), dur, run_id))
        if cls is not None:
            # Why it failed, read from the harness's own log while the log is still the record of
            # the run. A run row that said only "failed" made every reader go to the log file
            # separately: the 2026-11-06 terrain audit read 362 of them by hand to find four
            # causes behind 341 failures. The class is written here, once, so the ledger, the
            # native tool and the incident all answer the same way.
            cls, evidence = failure.classify_log(run.get("log_path"), driver=run.get("driver"))
            # The evidence is kept beside the class (0030). It was discarded here — `cls, _evidence`
            # — which was survivable only while the log file survived. `gc` collects the run
            # directory of closed work, so the class outlives the log it was read from, and from
            # then on the class is an assertion nobody can check. Bounded to 2000 characters: it is
            # a diagnostic pointer, not a second transcript.
            # THE SCRIPT LANE HAD NO CLASS. `classify_log` reads a harness's log, and every class it
            # knows models a harness: a command the kernel ran with no body produced `unknown` for
            # a plain non-zero exit. Measured 2026-11-21: a script work whose command was `exit 7`
            # classified as `unknown`, and an unknown failure earns an agent's retries -- so a
            # deterministic failure was retried as if it were a flaky route.
            if cls == "unknown" and run.get("driver") == "script" and exit_code not in (0, None):
                cls = "command_error"
            self.conn.execute("UPDATE runs SET failure_class=?, failure_evidence=? WHERE id=?",
                              (cls, (evidence or "")[:2000] or None, run_id))
        # THE FAILURE DIGEST, WRITTEN WHILE THE LOG IS STILL THERE. `gc` collects the run
        # directory of closed work; without this row the class outlives the log it was read
        # from and `failure.evidence_lost` is the only answer left. Written for every terminal
        # failure status — `crashed`/`abandoned` included, which never reach the classifier —
        # and coalesced so a digest already recorded (a backfill, a re-close) is never rewritten.
        if status in ("failed", "timeout", "crashed", "abandoned"):
            try:
                node = self.get(run["task_id"])
                digest = failure.run_digest(
                    run.get("log_path"), exit_code=exit_code, stage=run.get("kind"),
                    driver=run.get("driver"), lane=node.get("lane"), ended_at=ended,
                    failure_class=cls, failure_evidence=evidence)
                self.conn.execute("UPDATE runs SET failure_digest=coalesce(failure_digest, ?)"
                                  " WHERE id=?", (_dumps(digest), run_id))
            except Exception:
                pass   # telemetry must never be the reason a close fails
        self._event("run", run_id, "running", status, actor=f"emp:{run['employee_id']}" if run["employee_id"] else None,
                    trace_id=run.get("trace_id"))
        # AFTER the class is written: `_record_automation_outcome` reads `runs.failure_class`, so
        # it has to run second.
        self._record_automation_outcome(run, status)
        # A RUN THAT NEVER SUBMITTED STILL HOLDS ITS RESERVATION. Submit reconciles;
        # a timeout, crash, abandon or contract breach released nothing, so the next
        # claim raised `BudgetUnsettled` and locked the whole department out for up to
        # 24 hours. Release on every terminal status that is not a successful hand-in.
        if status in ("failed", "timeout", "abandoned", "crashed") and self.run_terminated is not None:
            try:
                self.run_terminated(run_id)
            except Exception as e:      # the run still ended; the leak is reported, not hidden
                self._event("run", run_id, None, None,
                            f"budget release failed: {type(e).__name__}: {e}",
                            trace_id=run.get("trace_id"))
        return run

    def _record_automation_outcome(self, run: dict, status: str) -> None:
        """Tell the breaker how a run ended, and give `schedules.failure_streak` its real meaning.

        WHY THIS EXISTS. `failure_streak` was only ever written with a SCHEDULE FIRING outcome
        (`schedules.record_outcome`), so it answered "did the wake succeed?" and never "did the work
        succeed?". Measured live 2026-11-21: 711 failed runs and 47 timeouts produced
        `failure_streak=0` on all 88 schedules, while one template had 286 works and 151 failures.
        The column that is supposed to carry "this job keeps failing" was structurally blind to runs.

        A run that ended tells us two things at once: which SUBJECT keeps failing (the breaker's
        key, stable across firings), and which SCHEDULE owns it (the operator's column). Both are
        written here, in the transaction that already closed the run, so neither can drift.
        """
        # THE SCHEDULE'S COLUMN FIRST, AND UNCONDITIONALLY. This used to sit BEHIND
        # `if self.breaker is None: return`, which meant the fix for "`failure_streak` is blind to
        # run failures" only worked on an instance that had also switched on the breaker -- and
        # `breaker_enabled` defaults to false, so on the live estate the column stayed 0 through
        # every failure. Two mechanisms, one writer, no coupling: the operator's column is
        # maintained whether or not the breaker is live.
        # `template_id` is the plan task, and `requested_by = 'recurring:<template_id>'` is what
        # `_fire_recurring` writes; `_add_stage` copies it onto the child stage, so a run's own
        # task carries it too.
        row = self.conn.execute("SELECT requested_by FROM tasks WHERE id=?", (run["task_id"],)).fetchone()
        req = (row["requested_by"] if row else None) or ""
        if req.startswith("recurring:"):
            ok = status == "succeeded"
            self.conn.execute(
                "UPDATE schedules SET failure_streak=CASE WHEN ? THEN 0 ELSE failure_streak+1 END "
                "WHERE template_id=?", (1 if ok else 0, req[len("recurring:"):]))
        # THE BREAKER IS SEPARATE AND OPTIONAL.
        if self.breaker is None:
            return
        subject = breaker.subject_for(self.conn, run["task_id"])
        if subject is None:
            return
        # The class is read back rather than re-derived: `_close_run` writes it for a failed run,
        # and a second call to `classify_log` would read the log twice for one answer.
        cls = None
        if status in ("failed", "timeout"):
            r = self.conn.execute("SELECT failure_class FROM runs WHERE id=?", (run["id"],)).fetchone()
            cls = r["failure_class"] if r else None
        # The check that repairs this class, if the Chair named one: without it a gate from a run
        # failure has no `check_id`, `enter_probing` refuses a blank one, and the only way out is
        # `holon lifecycle release`. Found by the round-26 review.
        check = None
        if cls and self.rules is not None:
            getter = getattr(self.rules, "breaker_check_for", None)
            if getter:
                try:
                    check = getter(cls)
                except Exception:
                    check = None
        breaker.record_run_outcome(self.conn, run["task_id"], status, cls, check)

    def classify_failures(self) -> dict:
        """Classify the failed runs' logs and write the cause on their rows.

        The class is written when a run ends (`_close_run`), so a run that failed before the
        rule existed carries none. The Command Center's run ledger reads that column, and the
        corpus it was built to explain — 362 failed and timed out runs, every one of them
        written before the rule landed — was all of them. The column was there, and empty:
        the surface was built, the evidence was not behind it. This is the sweep that fills it,
        with the same rule and the same answer.

        Only rows with no class are touched, so the sweep never overwrites a class the kernel
        wrote when the run ended, and running it twice changes nothing.
        """
        # BOTH KINDS OF UNCLASSIFIED. `failure_class IS NULL` alone selected only the runs that
        # ended before the rule existed -- 362 of them -- and skipped every run the classifier had
        # looked at and failed to explain, because `_close_run` stores the STRING 'unknown' and
        # `'unknown' IS NOT NULL`. Measured live 2026-11-21: 253 such rows, all recent, 604 of the
        # unclassified failures still holding a non-empty log whose dominant signature was
        # `driver timed out after 3600s` -- which `_DEADLINE` matches. The evidence was there and
        # the sweep could not reach it.
        #
        # A REAL class is still never revisited: a class written at close time came from a log that
        # existed then, and `gc` may have collected it since, so re-reading could only downgrade.
        #
        # AND A SETTLED `unknown` IS NOT REVISITED EITHER. `unknown` is re-selected by its own
        # WHERE clause and the answer is written back unchanged, so the row is re-read and
        # re-written on every sweep forever -- a fixed point. Measured on a scratch instance with
        # 600 such rows: 19.2 s and 19.5 s on two consecutive calls, identical work, with the file
        # reads inside the write transaction, so a concurrent CLI write failed with
        # `database is locked` after 15.18 s (== `BUSY_TIMEOUT_MS`). The sweep runs on every
        # heartbeat (`service.py`), so this is not a command someone runs at their own pace.
        #
        # THE DISCRIMINATOR IS THE EVIDENCE, NOT THE CLASS. `classify_log` returns
        # `(class, evidence)` and `_close_run` stores both, so an `unknown` row WITH evidence is one
        # the classifier LOOKED at and could not explain -- settled. An `unknown` with NO evidence
        # has not been looked at properly and stays selected: that is the original defect this
        # module was written for, and this fix must not undo it.
        #
        # `NO_LOG_EVIDENCE` IS NOT A FINDING. A run that died before `set_run_paths` has no log, and
        # the classifier says so in the evidence slot; that is the absence of a look, so the row
        # stays selected and a log attached later is still picked up.
        # MEASURED LIVE 2026-11-25: 24 rows in the sweep's set, 15 of them already settled. The
        # population is small only because class coverage is high (977 of 1,001 runs named).
        # PHASE 1 -- FAST READ. Candidate run ids + log paths, one quick SELECT, no transaction held.
        rows = [dict(r) for r in self.conn.execute(
            "SELECT id, log_path, driver FROM runs WHERE status IN ('failed','timeout') "
            "AND (failure_class IS NULL OR (failure_class = 'unknown' "
            "AND (failure_evidence IS NULL OR failure_evidence = '' "
            "OR failure_evidence = ?)))",
            (failure.NO_LOG_EVIDENCE,)
        ).fetchall()]
        # PHASE 2 -- FILE I/O + PARSING, STRICTLY OUTSIDE ANY DB TRANSACTION. This is the whole
        # point of the split: a slow log read must never hold the write lock, or a concurrent CLI
        # write fails with `database is locked` after BUSY_TIMEOUT_MS (measured: a 600-candidate
        # scratch instance held the lock 19.2 s across the reads). The reads happen with no txn open.
        parsed: list[tuple[str, str, str | None]] = []
        for r in rows:
            cls, evidence = failure.classify_log(r["log_path"], driver=r.get("driver"))
            parsed.append((r["id"], cls, (evidence or "")[:2000] or None))
        # PHASE 3 -- SHORT BATCHED WRITES. Each batch is its own BEGIN IMMEDIATE, kept small so the
        # lock is held only long enough to flush the batch (<100 ms), never across the file reads.
        counts: dict[str, int] = {}
        batch = 100
        for start in range(0, len(parsed), batch):
            with write_txn(self.conn):
                for rid, cls, evidence in parsed[start:start + batch]:
                    self.conn.execute("UPDATE runs SET failure_class=?, failure_evidence=? WHERE id=?",
                                      (cls, evidence, rid))
                    counts[cls] = counts.get(cls, 0) + 1
        return {"classified": len(parsed), "classes": counts}

    def heartbeat(self, run_id: str) -> dict:
        run = self.get_run(run_id)
        if run["status"] != "running":
            # A beat that lands after the run went terminal is routine, not a fault: the
            # pool's beat thread can still be mid-interval when `finish_run` closes the
            # run (a self-submitted body kept beating ~13 min live — every beat a
            # TransitionError and a dispatch.log line, 170 writer errors in one window).
            # Return the row unchanged: the lease it would have renewed no longer exists.
            return run
        with write_txn(self.conn):
            self.conn.execute("UPDATE runs SET heartbeat_at=?, lease_until=? WHERE id=?",
                              (now(), _lease(vocab.LEASE_S[run["kind"]]), run_id))
        return self.get_run(run_id)

    def set_run_paths(self, run_id: str, brief_path: str, log_path: str) -> None:
        with write_txn(self.conn):
            self.conn.execute("UPDATE runs SET brief_path=?, log_path=? WHERE id=?", (brief_path, log_path, run_id))

    def set_run_telemetry(self, run_id: str, data: dict) -> None:
        """Merge per-run observability fields into `runs.telemetry` (0046).

        One JSON column, one writer: producers (`Kernel._collect_run_telemetry`, the swept-usage
        recovery) pass the fields they measured; a later call with the same keys overwrites them,
        and keys it does not name are kept — so the submit path and the sweep can each contribute
        without either erasing the other's reading.
        """
        if not data:
            return
        with write_txn(self.conn):
            row = self.conn.execute("SELECT telemetry FROM runs WHERE id=?", (run_id,)).fetchone()
            if row is None:
                return
            try:
                old = json.loads(row["telemetry"]) if row["telemetry"] else {}
            except ValueError:
                old = {}
            if not isinstance(old, dict):
                old = {}
            old.update({k: v for k, v in data.items() if v is not None})
            self.conn.execute("UPDATE runs SET telemetry=? WHERE id=?",
                              (_dumps(old), run_id))

    def set_run_usage(self, run_id: str, tokens_in: int | None, tokens_out: int | None, cost: float | None,
                      tool_calls: int | None = None, duration_s: float | None = None,
                      build: str | None = None, tokens_total: int | None = None) -> None:
        """What the harness reported a run consumed (budgets and cost per verified result read it),
        and the harness build that ran it (pass rates group by build; a regression opens incident
        work — H10). Coalesced: the first value wins, so a usage the driver measured beats the
        envelope's claim. `tokens_total` is the harness's OWN total when it reports no in/out
        split — recorded as itself, never derived from the split (0051)."""
        with write_txn(self.conn):
            self.conn.execute("UPDATE runs SET tokens_in=coalesce(?, tokens_in), tokens_out=coalesce(?, tokens_out),"
                              " tokens_total=coalesce(?, tokens_total),"
                              " cost=coalesce(?, cost), tool_calls=coalesce(?, tool_calls),"
                              " duration_s=coalesce(?, duration_s), harness_build=coalesce(?, harness_build)"
                              " WHERE id=?",
                              (tokens_in, tokens_out, tokens_total, cost, tool_calls, duration_s, build, run_id))

    def _begin_submit(self, run_id: str, stage: str, exit_code: int | None, status: str = "succeeded",
                      **metrics: Any) -> tuple[dict, dict, dict, str | None]:
        run = self.get_run(run_id)
        if run["kind"] != stage:
            raise TransitionError(f"run {run_id} is a {run['kind']} run, not {stage}")
        node = self.get(run["task_id"])
        if node["status"] != "claimed":
            raise TransitionError(f"{node['id']} is '{node['status']}', not claimed")
        self._close_run(run_id, status, exit_code, **metrics)
        actor = f"emp:{run['employee_id']}" if run["employee_id"] else None
        return run, node, self.get(node["parent_id"]), actor

    # ── stage results ─────────────────────────────────────────────────────
    def submit_research(self, run_id: str, env: dict, exit_code: int | None = 0) -> dict:
        with write_txn(self.conn):
            run, node, work, actor = self._begin_submit(run_id, "research", exit_code)
            self._output(node["id"], run_id, "research", env, env.get("summary"))
            self._set(node["id"], "done", "terrain mapped", actor, outcome="mapped")
            nxt = self._add_stage(work, self.rules.after_research(work), [node["id"]])
        return {"node": self.get(node["id"]), "work": self.get(work["id"]), "next": nxt}

    def submit_shape(self, run_id: str, env: dict, exit_code: int | None = 0) -> dict:
        with write_txn(self.conn):
            run, node, work, actor = self._begin_submit(run_id, "shape", exit_code)
            self._output(node["id"], run_id, "shape", env, env.get("note"))
            decision = env["decision"]
            self._set(node["id"], "done", f"shaped: {decision}", actor, outcome=decision)
            nxt = None
            if decision == "cancel":
                self._finish(work, "cancelled", f"cancelled when shaped: {env.get('note')}", actor)
            else:
                updates = {k: env[k] for k in ("title", "intent", "acceptance", "task_class", "risk", "priority",
                                               "assignee") if env.get(k) not in (None, "")}
                if decision == "redirect":
                    updates["dept_id"] = self._dept_id(env["dept"])
                    updates["assignee"] = None
                if updates:
                    self.conn.execute(f"UPDATE tasks SET {', '.join(f'{k}=?' for k in updates)}, updated_at=? "
                                      "WHERE id=?", (*updates.values(), now(), work["id"]))
                    self._event("task", work["id"], None, None, f"shaped: {sorted(updates)}", actor)
                work = self.get(work["id"])
                if decision == "redirect":
                    nxt = self._add_stage(work, "shape", [node["id"]])
                else:
                    nxt = self._add_stage(work, self.rules.after_shape(work, bool(env.get("research"))), [node["id"]])
        return {"node": self.get(node["id"]), "work": self.get(work["id"]), "next": nxt}

    def submit_plan(self, run_id: str, env: dict, grading: dict | None = None, approver: str = vocab.CHAIR,
                    exit_code: int | None = 0) -> dict:
        """A validated plan, decomposition or question. Plans are graded (by the caller) and an approve
        stage is routed to `approver`."""
        with write_txn(self.conn):
            run, node, work, actor = self._begin_submit(run_id, "plan", exit_code)
            if env["kind"] == "needs_input":
                self._output(node["id"], run_id, "plan", env, env["question"])
                self._set(node["id"], "done", "planner needs input", actor, outcome="needs_input")
                self._message(sender=actor or "planner", to_ref=vocab.CHAIR, kind="question", task_id=work["id"],
                              body=env["question"], ack_required=1)
                self._set(work["id"], "needs_input", "planner needs input", actor, blocked_reason=env["question"])
                return {"node": self.get(node["id"]), "work": self.get(work["id"]), "question": env["question"]}
            g = grading or {"proposed": None, "floor": 4, "grade": 4, "reasons": ["ungraded"]}
            body = {**env, "author": run["employee_id"]}
            if env["kind"] == "plan":
                body["writes_fingerprint"] = fingerprint(work["workdir"], env.get("writes") or [])
                # A plan declares the state it READS as well as the state it writes. Reads had no
                # fingerprint at all until 2026-10-24 (no `reads_fingerprint` concept existed
                # anywhere), so a plan whose declared inputs changed between approval and execution
                # claimed and ran on stale data — the exact degradation for a capability whose whole
                # point is that it changes. `_stale` below re-hashes and compares. Fail-open only
                # when a plan declares no reads, which stays true for genuinely read-free work.
                body["reads_fingerprint"] = fingerprint(work["workdir"], env.get("reads") or [])
            if env.get("acceptance") and not work["acceptance"]:
                self.conn.execute("UPDATE tasks SET acceptance=? WHERE id=?", (env["acceptance"], work["id"]))
            self._output(node["id"], run_id, "plan", body, env.get("findings") or env.get("rationale"))
            self._set(node["id"], "done", f"{env['kind']} G{g['grade']} -> {approver}", actor, outcome=env["kind"],
                      grade=g["grade"], grade_floor=g["floor"], grade_proposed=g["proposed"],
                      grade_reasons=_dumps(g["reasons"]))
            # THE APPROVAL CARRIES THE DERIVATION, NOT ONLY THE NUMBER. The plan row got
            # `grade_floor`/`grade_proposed`/`grade_reasons` and the approve row got `grade` alone --
            # measured live 2026-11-23, `holon plan queue --json` returned `"grade": 3` with all three
            # derivation fields null, while `holon task show` printed five `why:` lines because the
            # CLI reads the PLAN stage to find them. So the one surface a Chair scans to decide, and
            # every programmatic consumer, showed a grade with no reason attached; the readable
            # surface worked only by a workaround that a second reader would not know to repeat.
            # BYLAWS §10 says "the approver reads the command and the reasons" -- the approver's own
            # row is where they belong.
            #
            # SPRINT 4: the 4-tier router decides WHERE this approval goes before the stage is
            # minted. `policy_auto` never parks in `awaiting_approval`: the approve stage is
            # written already-decided with `decided_by="policy:process_autonomy"` (Law 4 — the
            # record names the policy, never a person who did not decide) and the work advances
            # straight to execute. hod/ceo/chair routes retarget `approver` to that altitude's
            # queue. A router failure or a `supervised` preset returns None and the caller's
            # approver stands — backwards compatible by construction.
            route = None
            if env["kind"] == "plan" and self.approval_router is not None:
                try:
                    route = self.approval_router(work, body, g)
                except Exception:
                    route = None
            if route and route.get("route") == "policy_auto" \
                    and env["kind"] == "plan" and not body.get("apply"):
                approval = self._add_stage(work, "approve", [node["id"]],
                                           approver="policy:process_autonomy",
                                           grade=g["grade"], grade_floor=g["floor"],
                                           grade_proposed=g["proposed"],
                                           grade_reasons=_dumps(g["reasons"]))
                note = (f"{route.get('policy_rule') or 'policy_auto'}: "
                        f"{route.get('reason') or 'routine owned-process work'}"
                        f"; writes_fingerprint={body.get('writes_fingerprint')}")[:500]
                self._set(approval["id"], "done", note, "kernel", outcome="approve",
                          decided_by="policy:process_autonomy", decided_at=now(),
                          decision_note=note)
                self._add_stage(work, "execute", [approval["id"]],
                                assignee=body.get("assignee") or work["assignee"])
                return {"node": self.get(node["id"]), "work": self.get(work["id"]),
                        "approval": self.get(approval["id"]), "route": route}
            if route and route.get("approver"):
                approver = route["approver"]
            # The route's WHY rides on the approve row while it waits: `decision_note` is
            # NULL until a decision lands (both decide paths overwrite it), so a pending
            # approval can say which router rule parked it (`chair.objective_path`,
            # `policy_auto.missing_writes_fingerprint`, …) instead of only WHO must sign.
            # `plan queue` returns `a.*`, so every surface — Telegram `/approvals`, the web
            # console, `task show` — reads the same record rather than re-deriving it.
            route_note = None
            if route and route.get("route") != "policy_auto":
                route_note = (f"{route.get('policy_rule') or route.get('route')}: "
                              f"{route.get('reason') or ''}").strip(" :")[:480] or None
            approval = self._add_stage(work, "approve", [node["id"]], approver=approver,
                                       assignee=approver[4:] if approver.startswith("emp:") else None,
                                       grade=g["grade"], grade_floor=g["floor"],
                                       grade_proposed=g["proposed"],
                                       grade_reasons=_dumps(g["reasons"]),
                                       decision_note=route_note)
        return {"node": self.get(node["id"]), "work": self.get(work["id"]), "approval": approval}

    def set_grade(self, approve_id: str, grade: int, approver: str, note: str) -> dict:
        with write_txn(self.conn):
            a = self.get(approve_id)
            if a["stage"] != "approve" or a["status"] != "ready":
                raise TransitionError(f"{approve_id} is not a pending approval")
            self.conn.execute("UPDATE tasks SET grade=?, approver=?, assignee=? WHERE id=?",
                              (grade, approver, approver[4:] if approver.startswith("emp:") else None, approve_id))
            plan = self.linked_stage(a, "plan")
            if plan is not None:
                self.conn.execute("UPDATE tasks SET grade=? WHERE id=?", (grade, plan["id"]))
            self._event("task", approve_id, f"G{a['grade']}", f"G{grade}", f"regraded -> {approver}: {note}")
        return self.get(approve_id)

    def _decider(self, approval: dict, review_run: str | None,
                 decider: str | None = None) -> str:
        policy = decider is not None
        if policy:
            # A POLICY decider is the one override: `[governance]` pre-authorizes a narrow class
            # (today: risk=low script operations), and the record must say the POLICY decided —
            # never a person who did not. The prefix is the fence: this path cannot name the
            # Chair or an employee, so it cannot impersonate a seat. The self-decision rule
            # still applies below (a policy string never equals an author id, but the check
            # stays so the rule has one home).
            if not decider.startswith("policy:"):
                raise ValueError("a decider override must name a policy (`policy:<name>`), "
                                 "not a person — person decisions go through the approver chain")
        else:
            decider = self.actor
        if review_run:
            run = self.get_run(review_run)
            if run["task_id"] != approval["id"]:
                raise TransitionError(f"run {review_run} is not a review of {approval['id']}")
            decider = f"emp:{run['employee_id']}"
            self._close_run(review_run, "succeeded")
            policy = False
        if not policy and decider != vocab.CHAIR and decider != approval["approver"]:
            raise TransitionError(f"{decider} may not decide {approval['id']} (requires {approval['approver']})")
        plan = self.linked_stage(approval, "plan")
        author = ((self.output(plan["id"]) or {"body": {}})["body"].get("author")
                  if plan is not None else None)
        if author and decider == f"emp:{author}":
            raise TransitionError("nobody decides their own plan")
        return decider

    def _script_prices(self, ref: str) -> dict[int, tuple[int, list[str], str | None]]:
        """The price of each script child in a decomposition, by its index among the children.

        Read and a call to the kernel — no transaction, no write. The kernel's price may consult
        the decision model, and that is exactly why it happens here and not inside `decide`'s
        transaction: see the note at the call site.
        """
        approval = self.resolve_approval(ref)
        body = self.plan_for_approval(approval["id"])["output"]["body"]
        if body.get("kind") != "decompose":
            return {}
        work = self.get(approval["parent_id"])
        # The SAME seam the retro's actions ask (`script_action_prices`): a decompose child and a
        # retro action are the same shape -- a title, an intent, a command, a lane, a department --
        # so one assembly of the witnesses AND THE SEAT serves two routes. The seat is what was
        # missing here: this route priced the child at G3 and then ran it on the decomposition's
        # decider, so "the Chair's call" was a number in a field on one route only.
        return self.rules.script_action_prices(work, list(body.get("children") or []),
                                               body.get("author"))

    def decide(self, ref: str, decision: str, note: str | None = None, recurring: bool = False,
               review_run: str | None = None, decider: str | None = None) -> dict:
        """Approve or reject a plan. The Chair may decide any; an employee only what is routed to them.
        A decomposition's children that carry a `cron` are operations: returned in `operations` for the kernel to
        create (it classifies them, which must not happen inside this transaction).
        `decider` is the kernel's own escape for a `[governance]` policy (`policy:<name>`): the
        record then names the policy, and the approver-chain check does not apply — the policy
        IS the pre-authorization the Chair configured."""
        if decision not in vocab.OUTCOMES["approve"]:
            raise ValueError("decision must be approve or reject")
        if decision == "reject" and not (note and note.strip()):
            raise ValueError("a rejection needs a note: it is what the planner learns from")
        children: list[str] = []
        operations: list[dict] = []
        # The price of a command is computed BEFORE the transaction opens. It may consult the
        # decision model, and a network call inside a write transaction holds the instance's
        # write lock for the round-trip — and the model's own failure path opens a NESTED
        # transaction on the same connection, which SQLite refuses. Measured: a dead model made
        # the approval raise "cannot start a transaction within a transaction", and the whole
        # decomposition rolled back — the approval left `ready` and zero children created. A
        # model being down must not cost the organization a plan.
        prices = self._script_prices(ref) if decision == "approve" else {}
        with write_txn(self.conn):
            approval = self.resolve_approval(ref)
            if approval["status"] not in ("ready", "claimed"):
                raise TransitionError(f"{approval['id']} is '{approval['status']}'")
            decider = self._decider(approval, review_run, decider)
            work = self.get(approval["parent_id"])
            plan = self.plan_for_approval(approval["id"])
            body = plan["output"]["body"]
            self._set(approval["id"], "done", note, decider, outcome=decision, decided_by=decider, decided_at=now(),
                      decision_note=note)
            if decision == "reject":
                if body.get("apply"):
                    self._finish(work, "cancelled", f"proposal rejected: {note}", decider)
                else:
                    self._add_stage(work, "plan", [approval["id"]], assignee=body.get("author"))
                    self.rules.on_rework(work, approval, f"plan rejected: {note}")
            else:
                if recurring:
                    self.conn.execute("UPDATE tasks SET recurring=1 WHERE id=?", (plan["id"],))
                if body["kind"] == "decompose":
                    self._set(work["id"], "waiting", f"split by {plan['id']}", decider)
                    for i, c in enumerate(body["children"]):
                        if c.get("cron"):
                            operations.append({**c, "dept": c.get("dept") or work["dept_id"], "parent": work["id"],
                                             "objective_id": work["objective_id"] or (
                                                 work["id"] if work["task_class"] == "objective" else None)})
                            continue
                        needs = [children[i] for i in c.get("after") or [] if isinstance(i, int) and 0 <= i < len(children)]
                        if c.get("lane") == "script":
                            # The contract declares `command` on exactly this shape (WORK_ITEM), so a
                            # decompose child may ask for the token-less lane. It used to raise here —
                            # `_add_work` refuses a script work on the ordinary expansion path — so the
                            # one declared way to ask for a script raised, and killed the whole
                            # approval. The decomposition's approval covers the command: it is in the
                            # plan the approver read.
                            # The command is priced by the SAME rules as a direct `task script`.
                            # It used to inherit the DECOMPOSITION's grade, so a command the direct
                            # route prices at G3 (the Chair) landed at G2 (a department head) and
                            # ran unattended on the head's word — a price that applied on one
                            # route and not the other was a seat waiting to be taken.
                            child_dept = c.get("dept") or work["dept_id"]
                            if i not in prices:
                                raise TransitionError(
                                    f"child {i} ({c.get('title')}) asks for the script lane and was not "
                                    f"priced: a command runs unattended, and a command with no price "
                                    f"runs on nobody's word")
                            grade, reasons, seat = prices[i]
                            # The decomposition's approval covers the child ONLY when the decider
                            # is the seat the child's own price names. Measured 2026-11-13: the
                            # child priced at G3 ("the Chair's call"), the seat that price names
                            # was the Chair, and the child's approve stage was the DEPARTMENT
                            # HEAD -- already done.
                            inherited = (decider == seat)
                            reasons = [*reasons, ("approved with the decomposition that declared it"
                                                  if inherited else
                                                  f"its own price names the {seat} as its approver, so it "
                                                  "is approved on its own seat, not on the decomposition's")]
                            child = self._script_work(
                                title=c["title"], intent=c["intent"], command=c.get("command") or "",
                                approver=seat, decided_by=decider if inherited else None,
                                grade=grade, reasons=reasons,
                                dept=child_dept, assignee=c.get("assignee"),
                                requested_by=f"emp:{body['author']}" if body.get("author") else decider,
                                priority=c.get("priority", work["priority"]), source="agent",
                                task_class=c.get("task_class", work["task_class"]),
                                risk=c.get("risk", work["risk"]), workdir=c.get("workdir"),
                                max_attempts=work["max_attempts"], needs=needs, parent_id=work["id"],
                                acceptance=c.get("acceptance"))
                            children.append(child["id"])
                            continue
                        child = self._add_work(
                            c["title"], c["intent"], acceptance=c.get("acceptance"), parent_id=work["id"],
                            dept=c.get("dept") or work["dept_id"], assignee=c.get("assignee"),
                            requested_by=f"emp:{body['author']}" if body.get("author") else decider,
                            priority=c.get("priority", work["priority"]), source="agent",
                            task_class=c.get("task_class", work["task_class"]), risk=c.get("risk", work["risk"]),
                            workdir=c.get("workdir"), max_attempts=work["max_attempts"], needs=needs,
                            lane=c.get("lane") or "full")
                        children.append(child["id"])
                elif body.get("apply"):
                    self.appliers[body["apply"]["kind"]]({**body["apply"], "_plan": plan["id"]})
                    self._finish(work, "done", "applied by the kernel on approval", decider)
                else:
                    self._add_stage(work, "execute", [approval["id"]], assignee=body.get("assignee") or work["assignee"])
        return {"approval": self.get(approval["id"]), "plan": self.get(plan["id"]), "work": self.get(work["id"]),
                "children": children, "operations": operations, "decider": decider}

    def submit_execute(self, run_id: str, env: dict, exit_code: int | None = 0, **metrics: Any) -> dict:
        with write_txn(self.conn):
            failed = env["outcome"] == "failure"
            run, node, work, actor = self._begin_submit(run_id, "execute", exit_code,
                                                        "failed" if failed else "succeeded", **metrics)
            body = {k: v for k, v in env.items() if k != "documentation"}
            self._output(node["id"], run_id, "execute", body, env["summary"], env["documentation"])
            self._set(node["id"], "failed" if failed else "done", f"result {env['outcome']}", actor,
                      outcome=env["outcome"])
            if failed:
                self._retry_or_fail(work, self.get(node["id"]), f"execution failed: {env['summary'][:200]}", actor)
            elif work["lane"] == "fast" and env["outcome"] == "noop" and env.get("blockers"):
                # the executor found the work is not operation: it goes through the full pipeline, from a plan
                self._set_lane(work, "full", "escalated by its executor: " + "; ".join(env["blockers"])[:400])
                self._add_stage(work, "plan", [node["id"]], blocked_reason="escalated from the fast lane")
            else:
                self._add_stage(work, "verify", [node["id"]])
        return {"node": self.get(node["id"]), "work": self.get(work["id"]), "run": self.get_run(run_id),
                "result": self.output(node["id"])}

    def _retry_or_fail(self, work: dict, failed_stage: dict, reason: str, actor: str | None) -> None:
        last_exec = self.latest(work["id"], "execute") or {"attempt": 1, "assignee": None}
        self.rules.on_rework(work, failed_stage, reason)
        if last_exec["attempt"] < work["max_attempts"]:
            self._add_stage(work, "execute", [failed_stage["id"]], attempt=last_exec["attempt"] + 1,
                            assignee=last_exec["assignee"] or self.executor_of(work["id"]))
        else:
            self._finish(work, "failed", reason, actor, blocked_reason=reason)

    def verify(self, ref: str, verdict: str, note: str, run_id: str | None = None) -> dict:
        if verdict not in vocab.OUTCOMES["verify"]:
            raise ValueError("verdict must be pass or fail")
        with write_txn(self.conn):
            if run_id:
                run, node, work, actor = self._begin_submit(run_id, "verify", 0)
            else:
                node = self.get(ref)
                if node["stage"] is None:
                    node = self.latest(node["id"], "verify", "ready") or self.latest(node["id"], "verify", "claimed")
                    if node is None:
                        raise TransitionError(f"{ref} has no verification pending")
                if node["stage"] != "verify" or node["status"] not in ("ready", "claimed"):
                    raise TransitionError(f"{node['id']} is not a pending verification")
                work, actor = self.get(node["parent_id"]), self.actor
            ex = self.linked_stage(node, "execute")
            if ex is None:
                raise TransitionError(f"{node['id']} has no execute stage to verify")
            executor = self.conn.execute("SELECT employee_id FROM runs WHERE task_id=? AND kind='execute' "
                                         "ORDER BY started_at DESC LIMIT 1", (ex["id"],)).fetchone()
            if actor != vocab.CHAIR and executor and executor[0] and actor == f"emp:{executor[0]}":
                raise TransitionError("an employee may not verify their own work")
            self._output(node["id"], run_id, "verify", {"verdict": verdict, "note": note}, note)
            self.conn.execute("UPDATE outputs SET verified=?, verifier_note=?, verified_by=? WHERE task_id=? "
                              "AND kind='execute'", (1 if verdict == "pass" else 0, note, actor, ex["id"]))
            self._set(node["id"], "done", note, actor, outcome=verdict)
            if verdict == "pass":
                self._finish(work, "done", f"verified: {note}", actor)
            else:
                reason = f"verification failed: {note}"
                # A verify fail AFTER the execute moved the plan's declared state
                # cannot be retried by re-executing: the plan's fingerprints no
                # longer match the tree, so the next execute stage is born stale —
                # the claim path would cancel it and mint a plan anyway. Go
                # straight to the replan, named for what actually happened
                # (measured live 2026-12-22: verify-fail -> execute -> stale_plan
                # -> plan burned a full doomed cycle on every rework).
                ex = self.latest(work["id"], "execute")
                if ex is not None and self._stale(ex):
                    self.rules.on_rework(work, self.get(node["id"]), reason)
                    self._add_stage(work, "plan", [node["id"]],
                                    blocked_reason="verify_failed_post_write_replan")
                else:
                    self._retry_or_fail(work, self.get(node["id"]), reason, actor)
        return {"node": self.get(node["id"]), "work": self.get(work["id"])}

    def skip_verification(self, work_id: str, note: str, by: str = "sampling",
                          failed: bool = False) -> dict:
        """Close work without a verifier: trusted work sampled out, or a result its rubric judge passed (`by`).
        The result stays unverified (verified IS NULL), so it never counts toward anyone's earned authority
        or trust, and never becomes a gold standard.

        `failed` closes the work as a FAILURE instead of a success. It is for the case where the
        checks -- not a verifier -- found the work unacceptable: a command that wrote more than
        its approval allowed is not "done", and the record that says otherwise is the defect.
        """
        with write_txn(self.conn):
            v = self.latest(work_id, "verify", "ready")
            if v is None:
                raise TransitionError(f"{work_id} has no verification pending")
            ex = self.linked_stage(v, "execute")
            if ex is not None:
                self.conn.execute("UPDATE outputs SET verifier_note=?, verified_by=? WHERE task_id=? "
                                  "AND kind='execute'", (note, by, ex["id"]))
            self._set(v["id"], "cancelled", note, "kernel")
            self._finish(self.get(work_id), "failed" if failed else "done", note, "kernel")
        return self.get(work_id)

    def submit_repair(self, run_id: str, env: dict, exit_code: int | None = 0) -> dict:
        """A repair's actions become new work in the department -- the twin of `submit_retro`.

        Same terminal step, different queue: `retro` asks what went wrong, `repair` asks what should
        change, and both end with actions that enter the ordinary pipeline. One body behind two
        names rather than two copies, because the expensive part -- pricing each script action
        BEFORE the transaction opens -- is where a duplicate would drift.
        """
        return self._submit_followup(run_id, env, exit_code)

    def submit_retro(self, run_id: str, env: dict, exit_code: int | None = 0) -> dict:
        """A retro's actions become new work in the department: changes to playbooks, skills, staffing or
        the bylaws go through the same pipeline as any other work."""
        return self._submit_followup(run_id, env, exit_code)

    def _submit_followup(self, run_id: str, env: dict, exit_code: int | None = 0) -> dict:
        created, operations = [], []
        actions = list(env.get("actions") or [])
        # A body says "this repeated job should be a command" and THIS is where it becomes one — the
        # terminal step of the loop the whole discipline exists to close. The price and the seat are
        # computed BEFORE the transaction opens: the kernel's price may consult the decision model,
        # and the model's own failure path opens a nested transaction on this same connection, which
        # SQLite refuses. Measured, with the ask inside the transaction: the raise rolled the whole
        # retro back, the work stayed `open`, the stage stayed `claimed`, and nothing was created.
        # The body obeyed the brief and lost its work. Same defect `decide` already had on the
        # decompose route; this is its second copy.
        run_now, node_now = self.get_run(run_id), self.get(self.get_run(run_id)["task_id"])
        stage = node_now["stage"]          # 'retro' or 'repair': the queue this body is draining
        work_now, actor_now = self.get(node_now["parent_id"]), (
            f"emp:{run_now['employee_id']}" if run_now["employee_id"] else None)
        prices = (self.rules.script_action_prices(work_now, actions, actor_now)
                  if any(p.get("lane") == "script" and not p.get("cron")
                         and (p.get("command") or "").strip() for p in actions) else {})
        with write_txn(self.conn):
            run, node, work, actor = self._begin_submit(run_id, stage, exit_code)
            objective = work["task_class"] == "objective"
            self._output(node["id"], run_id, stage, env, env.get("summary"))
            self._set(node["id"], "done", f"{stage} done", actor, outcome="done")
            for i, p in enumerate(actions):
                if p.get("cron"):  # a new operation: a proposal for its approver (a retro approves nothing)
                    operations.append({**p, "dept": p.get("dept") or work["dept_id"],
                                     "objective_id": work["id"] if objective else work["objective_id"]})
                    continue
                if p.get("lane") == "script" and (p.get("command") or "").strip():
                    if i not in prices:   # the price was dropped between the two reads: refuse
                        raise TransitionError(f"action {i} asks for a command and was not priced: "
                                              "the retro cannot create it, and the rest of the retro "
                                              "stands")
                    grade, reasons, approver = prices[i]
                    child = self._script_work(
                        title=p["title"], intent=p["intent"], command=p["command"],
                        grade=grade, reasons=reasons, approver=approver,
                        dept=p.get("dept") or work["dept_id"], workdir=p.get("workdir"),
                        task_class=p.get("task_class") or "improvement",
                        risk=p.get("risk", "normal"), acceptance=p.get("acceptance"),
                        assignee=p.get("assignee"), priority=p.get("priority", 3),
                        source="audit", requested_by=actor, parent_id=work["id"] if objective else None,
                        writes=list(p.get("writes") or []))
                    created.append(child["id"])
                    continue
                # A `lane: "script"` with no command cannot reach here -- the contract refuses it
                # where the body is written -- but if one does, the retro must not die for it:
                # dropping the lane and letting a body do the work is what the steward asked for
                # by not naming a command, and a retro that rolls back is a retro nobody gets.
                lane = p.get("lane") or "full"
                if lane == "script" and not (p.get("command") or "").strip():
                    lane = "full"
                created.append(self._add_work(
                    p["title"], p["intent"], acceptance=p.get("acceptance"), dept=p.get("dept") or work["dept_id"],
                    requested_by=actor, source="audit", task_class=p.get("task_class") or "improvement",
                    priority=p.get("priority", 3), parent_id=work["id"] if objective else None,
                    lane=lane)["id"])
            if objective and env.get("objective_met"):
                self._finish(work, "done", f"objective met: {env.get('summary', '')[:300]}", actor)
            elif work["status"] == "open" and not self._active_stages(work["id"]):
                self._finish(work, "done", "retro complete", actor)
        return {"node": self.get(node["id"]), "work": self.get(work["id"]), "created": created, "operations": operations}

    def add_repair(self, work_id: str, why: str) -> dict | None:
        """Queue a `repair` on a work node (once per reason while one is pending).

        The twin of `add_retro`, and deliberately not the same stage (G0,
        docs/design/2026-11-18-the-two-drives-in-tandem.md §3 F8). `retro` is failure analysis --
        what went WRONG, owned by the immune branch. `repair` is remediation of an identified
        deficiency -- what should CHANGE, owned by the evolution branch. One stage name served both
        until 2026-11-18, so every evolution loop read a queue it did not own and could not drain.
        """
        return self._add_followup("repair", work_id, why)

    def _add_followup(self, stage: str, work_id: str, why: str) -> dict | None:
        """One follow-up stage of this kind at a time, chained after whatever came before it.

        Shared by `add_retro` and `add_repair` because they differ only in WHICH queue they join:
        both are once-per-reason while one is pending, both chain after the node's last stage, and
        both carry the reason as the new stage's blocked_reason so the brief explains itself.
        """
        work = self.get(work_id)
        pending = [s for s in self.stages(work_id, stage) if s["status"] in ("ready", "claimed")]
        if pending:
            return None
        prev = self.stages(work_id)
        return self._add_stage(work, stage, [prev[-1]["id"]] if prev else [], blocked_reason=why[:500])

    def add_retro(self, work_id: str, why: str) -> dict | None:
        """Queue a retro on a work node (once per reason while one is pending)."""
        return self._add_followup("retro", work_id, why)

    def _active_stages(self, work_id: str) -> list[dict]:
        return [s for s in self.stages(work_id) if s["status"] in ("ready", "claimed")]

    # ── settling: completion flows up (parents) and across (dependents) ───
    def _incident_close_guarded(self, work_id: str) -> bool:
        """Whether a closed incident leaves a re-check: a registered guard or a recorded waiver.

        The same two artefacts doctor's `incident.guard` reads, asked at close time so an unguarded
        close is refused rather than warned about afterwards. The kernel's own sweep records one of
        the two for every close it makes, so this is the predicate that keeps a hand close honest.
        """
        if self.conn.execute("SELECT 1 FROM guards WHERE work_id=?", (work_id,)).fetchone():
            return True
        row = self.conn.execute("SELECT value FROM settings WHERE key=?",
                                (f"incident:{work_id}:waived",)).fetchone()
        return bool(row and row[0])

    def _finish(self, work: dict, status: str, note: str | None, actor: str | None = None, **cols: Any) -> None:
        work = self.get(work["id"])
        terminal = work["status"] in TERMINAL
        # 0.5: AN INCIDENT CLOSES ATOMICALLY GUARDED. A closed incident must leave something that
        # re-checks the fix -- a registered guard or a recorded waiver -- or the regression returns
        # silently (doctor's `incident.guard`). Enforced HERE, at the close, so no path can leave an
        # unguarded closed incident. The kernel's own sweep closes with `actor="kernel"` and records
        # the guard/waiver itself, so it is exempt; a person or agent closing by hand must have one.
        if (not terminal and status == "done" and work.get("task_class") == "incident"
                and work.get("stage") is None and actor != "kernel"
                and not self._incident_close_guarded(work["id"])):
            raise TransitionError(
                f"incident {work['id']} cannot close without a registered guard or a recorded "
                f"waiver; run `holon incident waive {work['id']} --note \"...\"` first, or fix the "
                f"result so a guard can be registered")
        if status == "cancelled":
            # A withdrawn work offers nothing: every live stage goes with it, the retro stage
            # included. It used to survive here, so a cancelled refinement left a claimable
            # retro on cancelled work — a body redoing work the Chair had withdrawn.
            # The sweep runs even when the work is already terminal (a repeat cancel, or one
            # settled by its last child): a stage left ready there is still claimable, and this
            # loop is the only thing that stops it. The kernel's own department-retro loop
            # re-opens a root while its stage still says ready, which is how one stale retro
            # survived eight cancels on the live instance.
            for s in self._active_stages(work["id"]):
                self._abandon(s, f"work {status}")
            for c in self.children(work["id"]):
                if c["status"] not in TERMINAL:
                    self._finish(c, "cancelled", "parent cancelled", actor)
            if terminal:
                return                      # already settled; this call only swept the leftovers
            if self.get(work["id"])["status"] in TERMINAL:  # settled by its last child
                return
        elif terminal:
            return
        else:
            # A work that is done or cancelled leaves nothing claimable: every live stage goes
            # with it. The sweep runs even when the work is already terminal, because a stage
            # left `ready` there is still claimable -- and doctor's `graph.stage_dead` reports
            # each one forever afterwards. Measured live 2026-11-14: 1,289 such stages (1,301
            # ready research stages, 1,289 of them under 1,214 closed incidents), which is what
            # turned doctor's error count into noise. The fix is the same sweep `cancelled`
            # already performed -- one loop, both terminal statuses.
            for s in self._active_stages(work["id"]):
                self._abandon(s, f"work {status}")
        self._set(work["id"], status, note, actor, **cols)
        work = self.get(work["id"])
        self.rules.on_finished(work)
        for dep in self.dependents(work["id"]):
            if dep is None:
                continue
            if dep["stage"] is not None or dep["status"] != "blocked":
                continue
            # A conditional edge decides first: a step behind a branch runs when the branch is
            # taken and is cancelled when it is not -- the opposite of the ordinary DAG, where
            # a dependency that did not finish cancels what waited on it.
            decision = self._branch_decision(dep, work, status)
            if decision == "cancel":
                self._finish(dep, "cancelled", f"the branch was not taken: {work['id']} {status}", actor)
                continue
            if decision == "wait":
                continue
            if decision == "release":
                self._set(dep["id"], "open", f"the branch was taken: {work['id']} {status}", actor)
                self._expand(self.get(dep["id"]))
                continue
            stopped = self._step_stop_if(work, status)
            if stopped:
                self._finish(dep, "cancelled", f"stopped by {work['id']} (stop_if {stopped})", actor)
                continue
            if status != "done":
                self._finish(dep, "cancelled", f"dependency {work['id']} {status}", actor)
            elif all(self.get(n)["status"] == "done" for n in self.needs(dep["id"])):
                self._set(dep["id"], "open", "dependencies done", actor)
                self._expand(self.get(dep["id"]))
        if work["parent_id"]:
            self._settle_parent(self.get(work["parent_id"]))

    def _settle_parent(self, parent: dict) -> None:
        if parent["status"] != "waiting" or parent["task_class"] == "objective":
            return  # an objective stays open: its review decides, when its pool has finished a cycle
        statuses = [c["status"] for c in self.children(parent["id"])]
        if any(s not in TERMINAL for s in statuses):
            return
        if "failed" in statuses:
            self._set(parent["id"], "needs_input", "a sub-task failed", blocked_reason="sub-task failed")
            self.rules.on_rework(parent, parent, "a sub-task failed")
        elif "done" in statuses:
            self._finish(parent, "done", "all sub-tasks closed")
        else:
            self._finish(parent, "cancelled", "all sub-tasks cancelled")

    def _abandon(self, stage: dict, why: str) -> None:
        for r in self.conn.execute("SELECT id FROM runs WHERE task_id=? AND status='running'", (stage["id"],)).fetchall():
            self._close_run(r["id"], "abandoned")
        self._set(stage["id"], "cancelled", why)

    # ── Chair controls ────────────────────────────────────────────────────
    def cancel(self, ref: str, note: str) -> dict:
        with write_txn(self.conn):
            work = self.work_of(ref)
            self._finish(work, "cancelled", note)
        return self.get(work["id"])

    def supersede(self, ref: str, note: str) -> dict:
        """Withdraw a finished result whose record no longer resolves (doctor's `artifacts.dangling`
        names this as the remedy): the execute output is marked superseded — the work's own
        status stays as history, only the record's standing changes — and the artifact pins the
        result made in memory go with it, retired by the kernel's memory writer (one writer per
        database, law 3). `k.memory` is unavailable to the pure Work layer, so the pins are
        retired by the caller with the returned run ids (the service and CLI pass them on).
        A work may carry more than one execute output (a cancelled retry precedes a done one, or
        the reverse), so every execute output of the work is withdrawn, not just the latest
        stage's — doctor walks them all."""
        with write_txn(self.conn):
            work = self.work_of(ref)
            outs = self.conn.execute(
                "SELECT o.id, o.task_id FROM outputs o JOIN tasks t ON t.id = o.task_id "
                "WHERE t.parent_id=? AND t.stage='execute' AND o.kind='execute' AND o.superseded=0",
                (work["id"],)).fetchall()
            if not outs:
                raise TransitionError(f"{work['id']} has no execute result to supersede")
            runs: list[str] = []
            for o in outs:
                self.conn.execute("UPDATE outputs SET superseded=1 WHERE id=?", (o["id"],))
                runs += [r["id"] for r in self.conn.execute(
                    "SELECT id FROM runs WHERE task_id=? ORDER BY started_at", (o["task_id"],)).fetchall()]
                self._event("task", o["task_id"], "execute", "superseded", note)
        return {"work": work["id"], "superseded": len(outs), "runs": runs}

    def retry(self, ref: str, note: str = "chair retry") -> dict:
        with write_txn(self.conn):
            work = self.work_of(ref)
            if work["status"] != "failed":
                raise TransitionError(f"{work['id']} is '{work['status']}', not failed")
            plan = self.approved_plan(work["id"])
            if plan is None:
                raise TransitionError("no approved plan to retry; use replan")
            last = self.latest(work["id"], "execute")
            self.conn.execute("UPDATE tasks SET max_attempts=max_attempts+1, status='open', blocked_reason=NULL "
                              "WHERE id=?", (work["id"],))
            self._event("task", work["id"], "failed", "open", note)
            work = self.get(work["id"])
            prev = self.stages(work["id"])[-1]
            self._add_stage(work, "execute", [prev["id"]], attempt=(last["attempt"] if last else 0) + 1,
                            assignee=plan["output"]["body"].get("assignee") or work["assignee"])
        return self.get(work["id"])

    def replan(self, ref: str, note: str = "chair replan") -> dict:
        with write_txn(self.conn):
            work = self.work_of(ref)
            if work["status"] not in ("open", "failed", "needs_input"):
                raise TransitionError(f"{work['id']} is '{work['status']}'")
            for s in self._active_stages(work["id"]):
                self._abandon(s, note)
            if work["status"] != "open":
                self.conn.execute("UPDATE tasks SET status='open', blocked_reason=NULL WHERE id=?", (work["id"],))
                self._event("task", work["id"], work["status"], "open", note)
            last = self.stages(work["id"])
            self._add_stage(self.get(work["id"]), "plan", [last[-1]["id"]] if last else [])
        return self.get(work["id"])

    def answer(self, ref: str, text: str) -> dict:
        with write_txn(self.conn):
            work = self.work_of(ref)
            if work["status"] != "needs_input":
                raise TransitionError(f"{work['id']} is '{work['status']}', not needs_input")
            self._message(sender=self.actor, to_ref=f"task:{work['id']}", kind="answer", task_id=work["id"], body=text)
            self.conn.execute("UPDATE messages SET acked_at=? WHERE task_id=? AND kind='question' AND acked_at IS NULL",
                              (now(), work["id"]))
            self._set(work["id"], "open", "answered", blocked_reason=None)
            last = self.stages(work["id"])
            self._add_stage(self.get(work["id"]), "plan", [last[-1]["id"]] if last else [])
        return self.get(work["id"])

    # ── kernel proposals (decisions the organization applies itself once approved) ──
    def propose(self, *, title: str, intent: str, steps: str, apply: dict, approver: str, grade: int,
                task_class: str, dept: str | None = None, author: str | None = None, reasons: list[str] | None = None,
                body: dict | None = None, **work_kw: Any) -> dict:
        """A decision for an approver that needs no executor: the kernel applies `apply` on approval.
        Returns the approve stage. Idempotent by title while one is pending."""
        if apply.get("kind") not in self.appliers:
            raise ValueError(f"no applier for {apply.get('kind')!r}")
        with write_txn(self.conn):
            r = self.conn.execute("SELECT a.id FROM tasks a JOIN tasks w ON w.id=a.parent_id WHERE w.title=? AND "
                                  "a.stage='approve' AND a.status IN ('ready','claimed')", (title,)).fetchone()
            if r:
                return self.get(r["id"])
            work = self._add_work(title, intent, acceptance=work_kw.pop("acceptance", "applied by the kernel on approval"),
                                  dept=dept, requested_by=author or self.actor, priority=2, source="kernel",
                                  task_class=task_class, expand=False, **work_kw)
            plan = self._add_stage(work, "plan", [])
            self._output(plan["id"], None, "plan", {"kind": "plan", "findings": intent, "steps": [steps],
                                                    "writes": [], **(body or {}), "apply": apply, "author": None}, intent)
            self._set(plan["id"], "done", "kernel proposal", "kernel", outcome="plan", grade=grade, grade_floor=grade,
                      grade_proposed=grade,
                      grade_reasons=_dumps(reasons or [f"{task_class}: routed by the autonomy policy"]))
            # THE APPROVE ROW CARRIES THE DERIVATION TOO. Round 122 put
            # `grade_floor`/`grade_proposed`/`grade_reasons` on the approve stage that
            # `plan_for_approval` writes -- and left this one, and the two below, writing
            # `grade` alone. MEASURED LIVE 2026-11-24: **0 of 851** approve stages carried
            # `grade_proposed`, including rows created that afternoon, because every one of
            # them came through here rather than through `plan_for_approval`. The plan stage
            # had the reasons; the row the Chair actually scans did not, and every
            # programmatic consumer read a bare number. One writer fixed is not the rule
            # fixed -- the same shape as round 105, one call site over.
            approval = self._add_stage(work, "approve", [plan["id"]], approver=approver,
                                       grade=grade, grade_floor=grade, grade_proposed=grade,
                                       grade_reasons=_dumps(
                                           reasons or [f"{task_class}: routed by the autonomy policy"]))
            # G1(b): NAME AN UNSIGNABLE GRADE AT MINT TIME, NOT AT 385. `doctor approvals.unreachable`
            # measures this the same way -- max over active/probation employees of the `*` authority
            # an approval at an unlisted task class falls back to -- and reported 385 ready approvals
            # at grades nobody can sign, climbing 339 -> 385 between two measurements in one day. The
            # queue accrues one approval at a time, so the only useful moment to say so is the moment
            # it is created. A WARNING, never a refusal: the grade is correct (the floor is right) and
            # refusing would strand the work. The event rides the work row's own hash chain, so
            # nothing new is carried and no schema changes (law 6).
            ceiling = self.max_employee_grade(work.get("task_class"))
            if grade > ceiling:
                self._event("work", work["id"], None, None,
                            f"over-grade approval: G{grade} cannot be signed by any active employee "
                            f"(highest is G{ceiling}) -- this routes to the Chair and joins a queue no "
                            "code path can clear; widen an employee's authority or lower the grading "
                            "floor")
        return approval

    def script_work(self, **kw) -> dict:
        """A SCRIPT work: the kernel runs `command` in the workdir, with NO body and NO tokens.

        This is the one-off twin of an operation's script lane. `holon operation add --command` is
        the recurring form; this is the single-run form a department writes for itself.

        The command IS the plan, so the plan stage is written and done — there is nothing for a
        body to plan. The APPROVAL is a real one: a command that runs unattended is code, and code
        is approved by a person, never by the kernel (BYLAWS §10). `decided_by` is set only where
        an approval already covers this command (a decompose child inside an approved
        decomposition); otherwise an approve stage is created and left for `approver`.

        `writes` is what the author declares the command touches. The grade floor prices a declared
        write outside the department's reach, so the approver reads the reach the author claimed.

        This owns its transaction; `_script_work` is the same thing without one, for a caller that
        already holds one (`decide`, creating a child inside an approval).
        """
        # One copy of the raise lives in `_script_work`, below, which every route goes through.
        with write_txn(self.conn):
            return self._script_work(**kw)

    def _script_work(self, *, title: str, intent: str, command: str, approver: str | None = None,
                     decided_by: str | None = None, grade: int = 2, reasons: list[str] | None = None,
                     dept: str | None = None, workdir: str | None = None, task_class: str | None = None,
                     risk: str = "normal", acceptance: str | None = None, assignee: str | None = None,
                     priority: int = 3, source: str | None = None, requested_by: str | None = None,
                     writes: list[str] | None = None, parent_id: str | None = None,
                     needs: list[str] | None = None, max_attempts: int = 2,
                     process_id: str | None = None) -> dict:
        if not (command or "").strip():
            raise ValueError("a script work needs a command: "
                             "`holon task script --command \"...\"` (the kernel runs it; no body is woken)")
        work = self._add_work(title, intent, acceptance=acceptance, dept=dept, assignee=assignee,
                              requested_by=requested_by or self.actor, priority=priority,
                              source=source or vocab.CHAIR, task_class=task_class, risk=risk,
                              workdir=workdir, lane="script", expand=False, parent_id=parent_id,
                              needs=needs, max_attempts=max_attempts)
        # The author is in the body, like every other plan path carries it: `_decider` reads it to
        # refuse "nobody decides their own plan", and a body without it leaves that rule dead for
        # exactly the work that runs unattended.
        body = {"kind": "plan", "lane": "script", "command": command, "findings": intent,
                "steps": [command], "writes": list(writes or []),
                "author": (requested_by or decided_by or self.actor).removeprefix("emp:")
                           if (requested_by or decided_by or self.actor) else None}
        # `process_id` binds the command to an owned PR-* process: under `contract_scoped` the
        # script-run gate (`plane_bridge.enforce_script_run_gate`) reads it as the owned-process
        # proof an `emp` needs for `process.execute_internal`. Without it every unbound script
        # work is refused `DENY_FOREIGN_PROCESS` — the typed route could not carry the binding
        # the hand-built plan bodies in the phase-8b tests always injected.
        proc = (process_id or "").strip()
        if proc:
            body["process_id"] = proc
        plan = self._add_stage(work, "plan", [])
        self._output(plan["id"], None, "plan", body, intent)
        self._set(plan["id"], "done", "the command is the plan", decided_by or self.actor, outcome="plan",
                  grade=grade, grade_floor=grade, grade_proposed=grade,
                  grade_reasons=_dumps(reasons or [f"a script work runs unattended: floor G{grade}"]))
        if decided_by:
            # An approval already covers this command: it runs, and the approval it inherits
            # is recorded on it.
            approval = self._add_stage(work, "approve", [plan["id"]], approver=decided_by,
                                       assignee=decided_by[4:] if decided_by.startswith("emp:") else None,
                                       grade=grade, grade_floor=grade, grade_proposed=grade,
                                       grade_reasons=_dumps(
                                           reasons or [f"a script work runs unattended: floor G{grade}"]))
            self._set(approval["id"], "done", "approved with the decomposition that declared it",
                      decided_by, outcome="approve", decided_by=decided_by, decided_at=now())
            self._add_stage(work, "execute", [approval["id"]])
        else:
            self._add_stage(work, "approve", [plan["id"]], approver=approver,
                            assignee=approver[4:] if approver.startswith("emp:") else None,
                            grade=grade, grade_floor=grade, grade_proposed=grade,
                            grade_reasons=_dumps(
                                reasons or [f"a script work runs unattended: floor G{grade}"]))
        return self.get(work["id"])

    # ── recurring work ────────────────────────────────────────────────────
    def instantiate_recurring(self, plan_id: str, label: str | None = None) -> dict:
        """One firing of a recurring plan (an operation). Its lane decides how it runs:
          script, fast   a copy of the standing plan, entering at execute (the kernel runs the command, or one
                         agent session acts); the result is judged against the operation's rubric
          full           a fresh pipeline from plan: each firing is planned and approved on its own
          (none)         plans approved before lanes existed: like fast, but always verified
        The approval a firing inherits is recorded on it."""
        plan = self.get(plan_id)
        if plan["stage"] != "plan" or not plan["recurring"]:
            raise TransitionError(f"{plan_id} is not an approved recurring plan")
        src, body = self.get(plan["parent_id"]), self.output(plan_id)["body"]
        lane = body.get("lane")
        steps = body.get("operation_steps") if isinstance(body.get("operation_steps"), list) else None
        with write_txn(self.conn):
            work = self._add_work(f"{src['title'].removeprefix('Operation: ')} — {label or now()[:16]}", src["intent"],
                                  acceptance=src["acceptance"], project_ref=src["project_ref"], dept=src["dept_id"],
                                  assignee=src["assignee"], requested_by=f"recurring:{plan_id}", priority=src["priority"],
                                  source="schedule", task_class=src["task_class"], risk=src["risk"],
                                  workdir=src["workdir"], max_attempts=src["max_attempts"],
                                  expand=(lane == "full" and not steps),
                                  lane=lane if lane in vocab.LANES else "full", objective_id=src["objective_id"])
            if steps:
                # The operation declares its own shape. The firing is the DAG, not one stage:
                # each step is a node, each edge is a `task_needs` row, and the branch decides
                # at firing time (which is the only moment it can). The standing plan carries the
                # steps, so the plan of the firing is the record of what it ran.
                body = {k: v for k, v in body.items() if k not in ("apply", "classification")}
                self._standing_plan(work, {**body, "writes_fingerprint": fingerprint(
                    work["workdir"], body.get("writes") or [])}, f"copy of recurring plan {plan_id}",
                    f"recurring:{plan_id}", plan["grade"], grade_floor=plan["grade_floor"],
                    grade_reasons=plan["grade_reasons"])
                self.materialize_steps(work, steps, note=f"steps of recurring plan {plan_id}",
                                       author=f"recurring:{plan_id}", grade=plan["grade"],
                                       grade_floor=plan["grade_floor"], grade_reasons=plan["grade_reasons"])
            elif lane != "full":
                body = {k: v for k, v in body.items() if k not in ("apply", "classification")}
                a = self._standing_plan(work, {**body, "writes_fingerprint": fingerprint(
                    work["workdir"], body.get("writes") or [])}, f"copy of recurring plan {plan_id}",
                    f"recurring:{plan_id}", plan["grade"], grade_floor=plan["grade_floor"],
                    grade_reasons=plan["grade_reasons"])
                self._add_stage(work, "execute", [a["id"]], assignee=body.get("assignee") or src["assignee"])
        return self.get(work["id"])

    # ── an operation's steps: the DAG one firing runs ────────────────────────

    def materialize_steps(self, work: dict, steps: list, *, note: str, author: str, grade: int,
                          grade_floor: int | None = None, grade_reasons: list | None = None) -> list[dict]:
        """An operation's declared steps become the task DAG of one firing.

        One step is one WORK node, never a stage: a stage with two needs breaks the
        single-predecessor assumption `approved_plan`, `plan_for_approval` and `verify` read
        (`needs[0]`), and the decompose DAG keeps its edges on work nodes for the same reason.
        The edge between two steps is a `task_needs` row -- the DAG the organization already
        polices: a node is ready only when everything it needs is done.

        The kinds (one list, `vocab.STEP_KINDS`):
          script|shell|call|sleep   the kernel runs it. The node's lane is `script`, its standing
                                    plan carries the step's OWN command, and no body is woken.
          agent                     a body is woken. The node's lane is `full` and it runs the
                                    ordinary pipeline.
          branch_one|branch_all     not a node at all: a CONDITIONAL EDGE. The step that depends
                                    on it runs only when the branch's triggers ended in the
                                    branch's outcome (`on`, default `failure`); otherwise it is
                                    cancelled and never runs.

        So the construct the 2026-10-31 outline's gate names is one list:
            [{"kind": "script", "command": "..."},
             {"kind": "branch_one", "depends_on": [0], "on": "failure"},
             {"kind": "agent", "command": "...", "depends_on": [1]}]
        The script runs for free on every firing; the body is woken only on the days the script
        came back empty. The token budget becomes a property of the work, not a discipline.

        `stop_if` is the other half of the shape: a step that ends in that outcome stops the
        steps after it (they are cancelled, so the DAG does not keep spending). A failed script
        step still NOTICES -- the kernel settles the firing as failed and opens the retro it
        always opens -- because a failure the organization cannot see is the failure this whole
        mechanism exists to avoid.
        """
        problems = contract.step_problems("steps", steps)
        if problems:
            raise ValueError("the operation's steps cannot run: " + "; ".join(problems))
        # The firing WAITS on its steps: it is settled by them (the last child settles its
        # parent), and a firing that stays open while its steps run never settles at all.
        self._set(work["id"], "waiting", f"{len([s for s in steps if isinstance(s, dict)])} declared steps", author)
        branches = {i: {"kind": s["kind"], "on": s.get("on", "failure"),
                        "triggers": [d for d in (s.get("depends_on") or []) if _is_index(d)]}
                    for i, s in enumerate(steps)
                    if isinstance(s, dict) and s.get("kind") in vocab.STEP_KINDS_BRANCH}
        nodes: dict[int, str] = {}
        created: list[dict] = []
        for i, s in enumerate(steps):
            if not isinstance(s, dict) or s.get("kind") in vocab.STEP_KINDS_BRANCH:
                continue
            needs_ids, marker = self._step_deps(i, steps, branches, nodes)
            lane = "script" if s["kind"] in vocab.STEP_KINDS_KERNEL else "full"
            cmd = self._step_command(s)
            node = self._add_work(
                f"{work['title']} — step {i + 1}: {s.get('title') or s['kind']}",
                s.get("intent") or cmd or s.get("title") or s["kind"],
                acceptance=work.get("acceptance"),
                parent_id=work["id"],
                dept=work["dept_id"],
                requested_by=author,
                source="schedule",
                task_class=work.get("task_class"),
                risk=work.get("risk") or "normal",
                workdir=work.get("workdir"),
                priority=work.get("priority", 2),
                needs=needs_ids,
                lane=lane,
                expand=False,
                max_attempts=1 + int(s.get("retry") or 0),
                blocked_reason=json.dumps({"step": i, **marker}) if marker else json.dumps({"step": i}),
            )
            nodes[i] = node["id"]
            created.append(node)
            if lane == "script":
                body = {"kind": "plan", "lane": "script", "command": cmd,
                        "steps": [cmd or s["kind"]],
                        "findings": f"step {i + 1} of {work['title']}: {s.get('title') or s['kind']}",
                        "writes": [],
                        "writes_fingerprint": fingerprint(work.get("workdir"), [])}
                self._standing_plan(node, body, note, author, grade,
                                    grade_floor=grade if grade_floor is None else grade_floor,
                                    grade_reasons=grade_reasons or [])
            if node["status"] == "open":
                # nothing waits for it: it starts now. A node that waits is opened by the
                # propagation in `_finish`, which is the only thing that may open it.
                self._expand(self.get(node["id"]))
        return created

    def _step_deps(self, index: int, steps: list, branches: dict, nodes: dict) -> tuple[list[str], dict | None]:
        """The nodes a step waits on, and the conditional edge it carries.

        A dependency on a BRANCH resolves to the branch's own triggers: the branch is not a node,
        it is the condition under which the steps after it run.
        """
        s = steps[index]
        needs: list[str] = []
        marker: dict | None = None
        for d in (s.get("depends_on") or []):
            if not _is_index(d):
                continue
            if d in branches:
                b = branches[d]
                if marker is not None and marker["on"] != b["on"]:
                    raise ValueError(f"step {index} waits on two branches with different outcomes: "
                                     "a step may wait on one branch")
                marker = {"branch": b["kind"], "on": b["on"]}
                for t in b["triggers"]:
                    if t in branches:
                        for tt in branches[t]["triggers"]:
                            if tt in nodes:
                                needs.append(nodes[tt])
                    elif t in nodes:
                        needs.append(nodes[t])
            elif d in nodes:
                needs.append(nodes[d])
        if marker is not None:
            marker["triggers"] = list(dict.fromkeys(needs))
        return list(dict.fromkeys(needs)), marker

    @staticmethod
    def _step_command(step: dict) -> str | None:
        """The command a kernel-run step executes. `sleep` waits; the wait IS the command."""
        cmd = step.get("command")
        if isinstance(cmd, str) and cmd.strip():
            return cmd.strip()
        if step.get("kind") == "sleep" and isinstance(step.get("seconds"), int):
            return f"sleep {int(step['seconds'])}"
        return None

    @staticmethod
    def _step_marker(work: dict) -> dict | None:
        """The step marker a materialized node carries, or None (it is not a step node)."""
        raw = work.get("blocked_reason")
        if not raw:
            return None
        try:
            marker = json.loads(raw)
        except (TypeError, ValueError):
            return None
        return marker if isinstance(marker, dict) and "step" in marker else None

    def _step_of(self, work: dict) -> dict | None:
        """The step a node stands for, read back from the firing's own plan."""
        marker = self._step_marker(work)
        if not marker or not work.get("parent_id"):
            return None
        plan = self.approved_plan(work["parent_id"])
        steps = ((plan or {}).get("output") or {}).get("body", {}).get("operation_steps") or []
        i = marker.get("step")
        if isinstance(steps, list) and isinstance(i, int) and 0 <= i < len(steps) and isinstance(steps[i], dict):
            return steps[i]
        return None

    def _step_stop_if(self, work: dict, status: str) -> str | None:
        """A step's `stop_if`: the outcome that stops the steps after it. A graph whose branch
        has already decided does not keep spending on the rest of itself."""
        step = self._step_of(work)
        if not step:
            return None
        stop_if = step.get("stop_if")
        if not stop_if:
            return None
        if stop_if == "always":
            return "always"
        if stop_if == "success" and status == "done":
            return "success"
        if stop_if == "failure" and status in ("failed", "cancelled", "needs_input"):
            return "failure"
        return None

    def _branch_decision(self, dep: dict, trigger: dict, status: str) -> str | None:
        """What a conditional edge does when one of its triggers ends.

        `branch_one` is decided by the FIRST trigger to end: the branch is taken when that
        trigger ended in the branch's outcome (`on`, default `failure`), and not taken
        otherwise. `branch_all` waits for every trigger and is taken only when they all ended
        in the outcome. None means the ordinary DAG applies (this node is not behind a
        branch); "wait" means the branch has not decided yet.
        """
        marker = self._step_marker(dep)
        if not marker or "branch" not in marker:
            return None
        triggers = marker.get("triggers") or []
        if trigger["id"] not in triggers:
            return None
        on = marker.get("on") or "failure"
        ended = sorted(((t, self.get(t)["status"], self.get(t)["updated_at"]) for t in triggers
                        if self.get(t)["status"] in TERMINAL), key=lambda r: r[2])
        hit = (lambda s: s == "done") if on == "success" else \
            (lambda s: s in ("failed", "cancelled", "needs_input"))
        if marker["branch"] == "branch_all":
            if len(ended) < len(triggers):
                return "wait"
            return "release" if all(hit(s) for _, s, _ in ended) else "cancel"
        if not ended:
            return "wait"
        return "release" if hit(ended[0][1]) else "cancel"

    @staticmethod
    def compact_trajectory(raw: Any, max_steps: int = 12, field_chars: int = 160) -> dict | None:
        """trajectory.json as the gold standard carries it (H4): ordered steps (thought summary, tool,
        arguments digest, outcome), trimmed and capped, plus how many steps were cut. Anything
        malformed is dropped, never fatal: the trajectory steers the next run, the result decides this one."""
        if not isinstance(raw, dict) or not isinstance(raw.get("steps"), list) or not raw["steps"]:
            return None
        steps = []
        for s in raw["steps"][:max_steps]:
            if not isinstance(s, dict):
                continue
            keep = {k: s[k].strip()[:field_chars] for k in ("thought", "tool", "args", "outcome")
                    if isinstance(s.get(k), str) and s[k].strip()}
            if keep:
                steps.append(keep)
        return {"steps": steps, "more": len(raw["steps"]) - max_steps} if steps else None

    @staticmethod
    def trajectory_text(traj: dict) -> str:
        """The compacted trajectory as briefs and the judge read it: one line per step."""
        lines = [f"{i}. " + " → ".join(s[k] for k in ("thought", "tool", "args", "outcome") if s.get(k))
                 for i, s in enumerate(traj.get("steps", []), 1)]
        if traj.get("more"):
            lines.append(f"… and {traj['more']} more steps")
        return "\n".join(lines)

    def gold_standard(self, work: dict) -> dict | None:
        """The gold standard a run of this work is held to: the last result a verifier (or the Chair) passed
        for the same operation, else for the same task class in the same department. It is what "done well"
        looked like last time, so an operation converges on its best verified trajectory instead of drifting."""
        q = ("SELECT o.*, w.id AS work_id, w.title AS work_title FROM outputs o JOIN tasks s ON s.id=o.task_id "
             "JOIN tasks w ON w.id=s.parent_id WHERE o.kind='execute' AND o.verified=1 AND w.id<>? AND ")
        r = None
        if (work.get("requested_by") or "").startswith("recurring:"):
            r = self.conn.execute(q + "w.requested_by=? ORDER BY o.created_at DESC LIMIT 1",
                                  (work["id"], work["requested_by"])).fetchone()
        if r is None and work.get("task_class"):
            r = self.conn.execute(q + "w.task_class=? AND coalesce(w.dept_id,'')=? ORDER BY o.created_at DESC LIMIT 1",
                                  (work["id"], work["task_class"], work.get("dept_id") or "")).fetchone()
        if r is None:
            return None
        o = dict(r)
        o["body"] = json.loads(o["body"])
        if isinstance(o["body"], dict) and o["body"].get("_trajectory"):
            o["trajectory_text"] = self.trajectory_text(o["body"]["_trajectory"])
        return o

    # ── trust ─────────────────────────────────────────────────────────────
    def executor_streak(self, employee_id: str, task_class: str | None) -> int:
        """Consecutive passed verifications of this executor's results in a task class, newest first."""
        streak = 0
        for r in self.conn.execute(
                "SELECT o.verified FROM outputs o JOIN runs u ON u.id=o.run_id JOIN tasks t ON t.id=o.task_id "
                "WHERE o.kind='execute' AND u.employee_id=? AND coalesce(t.task_class,'*')=? AND o.verified IS NOT NULL "
                "ORDER BY o.created_at DESC", (employee_id, task_class or "*")):
            if r[0] != 1:
                break
            streak += 1
        return streak

    def verified_in_class(self, task_class: str | None) -> int:
        # plan 15 X3: the body was identical to `grading.verified_in_class`, which is the owner --
        # grading decides what "verified in a class" means, and a second copy of the query is a
        # second place for the definition to drift. Imported here rather than at module scope because
        # `submit_plan` takes a parameter named `grading`, and a module-level import would be
        # shadowed inside it.
        from holon.execution import grading

        return grading.verified_in_class(self.conn, task_class)

    # ── self-healing ──────────────────────────────────────────────────────
    def sweep_leases(self) -> list[dict]:
        """Recover stages held by employees whose runs died: the stage is ready again; an execute stage
        counts as a failed attempt."""
        swept = []
        with write_txn(self.conn):
            for run in self.conn.execute("SELECT * FROM runs WHERE status='running' AND lease_until < ?",
                                         (now(),)).fetchall():
                run = dict(run)
                self._close_run(run["id"], "timeout")
                node = self.get(run["task_id"])
                if node["status"] == "claimed":
                    if node["stage"] == "execute":
                        self._set(node["id"], "failed", f"executor lease expired ({run['id']})")
                        self._retry_or_fail(self.get(node["parent_id"]), self.get(node["id"]),
                                            "executor lease expired", None)
                    else:
                        self._set(node["id"], "ready", f"lease expired ({run['id']})")
                swept.append({"run": run["id"], "task": node["id"], "stage": node["stage"],
                              "employee": run["employee_id"]})
        return swept

    def sweep_orphans(self) -> list[dict]:
        """Cancel a stage whose WORK is closed: nothing it produces can land.

        A work fans out into stages, and closing the work does not close the stages that had
        not run yet. They stay `ready`, so the claim query keeps offering them, a body keeps
        being dispatched, and the result has nowhere to go -- the work it feeds is `done`,
        `failed` or `cancelled`.

        Measured live 2026-11-14: **883 of the 2,106 ready stages were orphaned this way**
        (874 research, 5 retro, 4 plan) -- so 42% of the board was work that could never
        land, and the ledger's top refusal reason ("backing off after repeated failures") was
        the AOS spending its dispatches on it. The doctor has named them since `cd8092e`; this
        closes them, which is the other half of that check.

        The rule is the graph's, not a guess: a stage exists to feed its parent, and a parent
        that is closed consumes nothing. `cancelled` is the honest end state -- the work was
        not done, it was made unnecessary.

        A RETRO is the exception, and the claim guard above already carries it: a retro on a
        `done` or `failed` work is the review of that work, so it is work that CAN land. This
        reaper cancelled it anyway -- it selected every closed parent alike -- so the fix for
        "a stage that can never land" destroyed the one stage whose whole purpose is a closed
        parent. `cancelled` is the one status that IS dead for a retro too: the Chair stopped
        the work, and there is nothing to learn from a thing that was never allowed to finish.
        """
        out = []
        with write_txn(self.conn):
            rows = self.conn.execute(
                "SELECT s.id, s.stage, s.title, s.status AS stage_status, w.status AS work_status "
                "FROM tasks s "
                "JOIN tasks w ON w.id = s.parent_id "
                "WHERE s.stage IS NOT NULL AND s.status IN ('ready','claimed') "
                "AND w.status IN ('done','failed','cancelled') "
                "AND NOT (s.stage = 'retro' AND w.status <> 'cancelled')").fetchall()
            for r in rows:
                why = f"its work is {r['work_status']}: nothing this stage produces can land"
                if r["stage_status"] == "claimed":
                    # A CLAIMED stage may have a body mid-flight, and `_set` alone leaves its run
                    # `running`: the body then meets `_begin_submit`'s "not claimed" refusal and
                    # loses the session, and `sweep_leases` -- which resets nodes still `claimed` --
                    # no longer sees it, so the run is later recorded as a timeout. `_abandon` is the
                    # path that closes the run first, and it calls `_set` itself.
                    self._abandon(self.get(r["id"]), why)
                else:
                    self._set(r["id"], "cancelled", why, "kernel")
                out.append({"task": r["id"], "stage": r["stage"], "work": r["work_status"]})
        return out

    def release(self, run_id: str, status: str, note: str) -> dict:
        """A run ended without a valid result (contract breach, crash): the stage returns to ready."""
        with write_txn(self.conn):
            run = self._close_run(run_id, status)
            node = self.get(run["task_id"])
            if node["status"] == "claimed":
                self._set(node["id"], "ready", note, f"emp:{run['employee_id']}" if run["employee_id"] else None)
        return self.get(node["id"])

    def block_for_gate(self, run_id: str, note: str, *, blocked_reason: str | None = None) -> dict:
        """Close a run as failed and halt both stage (`cancelled`) and work (`blocked`) with no retry loop."""
        with write_txn(self.conn):
            run = self._close_run(run_id, "failed", exit_code=2)
            node = self.get(run["task_id"])
            if node["status"] not in TERMINAL:
                self._set(node["id"], "cancelled", note, "kernel",
                          blocked_reason=blocked_reason or note)
            work_id = node.get("parent_id")
            if work_id:
                parent = self.get(work_id)
                if parent["status"] not in TERMINAL:
                    self._set(parent["id"], "blocked", note, "kernel",
                              blocked_reason=blocked_reason or note)
        return self.get(work_id or node["id"])

    def repoint_plan(self, plan_id: str, out_id: str, body: dict, *, workdir: str | None = None,
                     workdir_provided: bool = False, note: str = "") -> None:
        """Rewrite an approved plan's output body (and its work's workdir) in one transition.

        The CLI used to do this with its own `write_txn` and two bare `execute` calls, which
        bypassed this layer's invariants (law 3/4). One writer, one transaction: a repoint
        that moved the command but not the workdir traded `schedule.dead` for
        `schedule.workdir`, so the two columns move together or not at all.
        """
        import json
        work_id = self.get(plan_id)["parent_id"]
        with write_txn(self.conn):
            if workdir_provided:
                self.conn.execute("UPDATE tasks SET workdir=? WHERE id=?", (workdir or None, work_id))
            self.conn.execute("UPDATE outputs SET body=? WHERE id=?", (json.dumps(body), out_id))
            self._event("schedule", plan_id, None, None, note)

    # ── messages ──────────────────────────────────────────────────────────
    def _message(self, sender: str, body: str, to_ref: str, kind: str = "dm", task_id: str | None = None,
                 thread_id: str | None = None, ack_required: int = 0) -> str:
        if kind not in vocab.MESSAGE_KINDS:
            raise ValueError(f"message kind must be one of {vocab.MESSAGE_KINDS}")
        mid = new_id("message")
        self.conn.execute(
            "INSERT INTO messages (id, ts, sender, to_ref, kind, task_id, thread_id, body, ack_required)"
            " VALUES (?,?,?,?,?,?,?,?,?)", (mid, now(), sender, to_ref, kind, task_id, thread_id or mid, body, ack_required))
        return mid

    def reply(self, message_id: str, sender: str, body: str, kind: str = "answer",
               ack_required: int = 0) -> str:
        """Answer a message, in the thread it belongs to.

        The reply goes to **whoever asked** — the answered message's sender, not its recipient —
        so a Chair answering a body writes to `emp:<id>` and an employee answering a colleague
        writes back to them, and the whole conversation is reachable through either party's inbox.
        The answered message also stops being owed to the Chair: a question that stays
        `acked_at IS NULL` after it has been answered is re-sent on every heartbeat until
        something else advances the cursor."""
        with write_txn(self.conn):
            asked = self.conn.execute("SELECT sender, to_ref, thread_id, task_id FROM messages WHERE id=?",
                                      (message_id,)).fetchone()
            if asked is None:
                raise ValueError(f"no message {message_id}")
            mid = self._message(sender, body, asked[0], kind, asked[3], asked[2], ack_required)
            self.conn.execute("UPDATE messages SET acked_at=? WHERE id=? AND acked_at IS NULL",
                              (now(), message_id))
            return mid

    def post_message(self, sender: str, to_ref: str, body: str, kind: str = "dm", task_id: str | None = None,
                     thread_id: str | None = None, ack_required: int = 0) -> str:
        with write_txn(self.conn):
            return self._message(sender, body, to_ref, kind, task_id, thread_id, ack_required)

    def thread(self, message_id: str) -> list[dict]:
        """The conversation a message belongs to, oldest first.

        `_message` writes `thread_id or mid`, so a message that starts a conversation carries its
        own id as its thread. That made `thread_id` a column nothing read and no path wrote: a
        reply landed in a fresh thread and the answer to a question was indistinguishable from a
        new remark about something else. `msg reply` now passes the answered message's thread, and
        this renders what that bought."""
        t = self.conn.execute("SELECT thread_id FROM messages WHERE id=?", (message_id,)).fetchone()
        if t is None:
            return []
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM messages WHERE thread_id=? ORDER BY ts, rowid", (t[0],)).fetchall()]

    def messages(self, task_id: str | None = None, to_refs: list[str] | None = None, kind: str | None = None,
                 unacked: bool = False, limit: int = 50) -> list[dict]:
        q, args = "SELECT * FROM messages WHERE 1=1", []
        if task_id:
            q += " AND task_id=?"
            args.append(task_id)
        if to_refs:
            marks = ",".join("?" * len(to_refs))
            q += f" AND (to_ref IN ({marks}) OR sender IN ({marks}))"
            args += [*to_refs, *to_refs]
        if kind:
            q += " AND kind=?"
            args.append(kind)
        if unacked:
            q += " AND acked_at IS NULL"
        order = " ORDER BY ts" if task_id else " ORDER BY ts DESC"
        return [dict(r) for r in self.conn.execute(q + order + " LIMIT ?", [*args, limit])]

    def ack(self, message_ids: list[str]) -> None:
        """Stamp `acked_at` on messages that do not have one. Idempotent by construction.

        THE FILTER IS THE POINT. Without `AND acked_at IS NULL` this re-stamped on every call, so
        "when was this read" answered "when was it last touched" -- and the callers that ack in a
        loop (the digest acks every question it sent, the context bundle acks what it folded in)
        moved the timestamp on each pass. The first acknowledgement is the fact; a second one is
        not a new fact. Any caller that needs the count filters on `acked_at IS NOT NULL` itself.
        """
        if message_ids:
            with write_txn(self.conn):
                self.conn.execute(
                    f"UPDATE messages SET acked_at=? WHERE acked_at IS NULL "
                    f"AND id IN ({','.join('?' * len(message_ids))})",
                    (now(), *message_ids))

    def unread(self, refs: list[str], limit: int = 50) -> list[dict]:
        """Messages addressed to any of `refs` that nobody has read yet, oldest first.

        The one fan-in both inbox surfaces share (`msg inbox` and the brief's unread section),
        so the pull surface and the push surface cannot drift: `Kernel.inbox` resolves an
        employee's refs (self, department, org) and calls this; `compile_context` calls it with
        the same refs at dispatch time. Oldest first because a section that shows the newest
        first hides the message that has waited longest — the one most likely to matter."""
        if not refs:
            return []
        marks = ",".join("?" * len(refs))
        return [dict(r) for r in self.conn.execute(
            f"SELECT * FROM messages WHERE to_ref IN ({marks}) AND acked_at IS NULL "
            f"ORDER BY ts, rowid LIMIT ?", (*refs, limit)).fetchall()]
