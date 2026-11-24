# CONTEXT PACK — context-pack-2026-11-25-architecture

## READING CONTRACT

One message, one file: every input this round needs is below. Do not open repository files to re-read
what is already quoted here — that spends your tool calls and adds nothing.

- Cite by anchor: `# SECTION <NAME>` or `# FILE: <path> (lines a,b)`. A finding that rests on a figure
  must name its anchor and keep the figure's evidence class (`[LIVE]`, `[CERT]`, `[IN-SAMPLE]`,
  `[PRIOR]`, `[UNCONFIRMED]`). A figure with no anchor is an assumption: label it one.
- Lens families, where the pack carries them, are instruments, not vocabulary. Naming a lens earns
  nothing; the move the lens forces is the finding.
- If a number you need is absent, say which one and continue under a stated assumption. The report is
  judged on structure, arithmetic and falsifiers, not on filling gaps with plausible values.


# SECTION ASK

# FILE: ASK.md (lines 1,66)

# The whole system-architecture audit

Five prior rounds covered the authority hierarchy, grading floors, the lifecycle flip, the dossier
and the breaker. Their findings were verified one by one (most refuted or already recorded). This
round is different: it asks for the **whole-architecture** verdict, not a defect list.

The owner is blind to the system and has asked for the architecture that would let a Chair run it
through a CEO and department heads without reading code. Answer as an architect, not a reviewer.

## Q1 — Bottlenecks, fragmentations, integration gaps

Rank what actually blocks work, and say what each costs. Three candidates measured in the tree:

- **Dispatch is schedule-driven, not queue-driven.** `claim` (dispatch-claim.py:520-572) takes
  `ORDER BY t.priority, t.created_at, t.rowid LIMIT 1` — one task per firing. MEASURED: 864 ready
  stages, **779 with no recurring parent**, so no clock will ever fire for them.
- **Two back-off mechanisms, two labels.** `backed_off()` (refusal-two-labels.py:5574) returns only
  the breaker's set when armed; `_gated_modes` (:4153) resolves a mode by probing the stages of a
  work's *ready* tasks, so a gate at `verify` on a work whose ready tasks are `research` resolves no
  mode. MEASURED in the live log: 13,129 refusals say "backing off", 6,946 say "circuit breaker".
- **Liveness is stamped last.** `_tick_locked` stamps `.clock/last_tick` at :4665-4678 after the
  sweeps, the dossier probe (a 30s subprocess each) and the schedule loop; `take_due` has already
  advanced every due schedule's `next_run_at` in its own transaction. A tick killed at the unit's
  default 90s consumes windows that never fire and reports `heartbeat.stale`.

What is the real top bottleneck, and what is the smallest change that removes it?

## Q2 — Redundancy to consolidate

- `max_employee_grade` exists twice: `work.py:310-341` (SQL) and `org.py:680-712` (Python).
- Four helpers answer "why did this dispatch refuse": `_gated_modes`, `_refusal_sentence`,
  `_refusal_reason`, `_claimable_for`.
- The outputs join is hand-written 15 times across work/dossier/grading/service/balance/doctor/cli.
- `Claimant.is_head` and `is_ceo` are written per claimant (`service.py:1164-1166`) and read nowhere;
  `is_ceo` costs an `org.ceo()` query on every construction.
- 81 of 103 files under `tools/` have no reader (14,832 lines), and `.audit-tmp/` is 17 tracked
  files that `.gitignore`'s own comment says should not be tracked.

What should be deleted outright, what merged, and what must be kept despite looking dead?

## Q3 — The verifiability gap (the owner's own finding)

`invariant-binding.py` shows `binding_resolves` (:1458) and `ref.guard` (:818). Seven
`tools/invariants/*.sh` are the live `[checks.class]` falsifiers for AD-001..AD-007, and their
reader is the *instance* config, not this repo — so deleting one silently disables a bound check and
**lint would not catch it**. `ref.guard` verifies a ledger row names an existing *test*; it does not
verify an AD/RG names a *runnable* check.

The owner's requirement: every AD and every RG must be **verifiable by the system's own integrity
run**, not merely documented. Design that. What exactly should lint resolve for an AD/RG, what is
the failure message, and what does it cost to run every tick?

## Q4 — Feature and operational upgrades for an agentic org

The target is an agentic org where the Chair sets missions, a CEO enforces metrics across
departments, and HODs operationalize through staff and infra — with the Chair reached only for
critical items. The chain exists (`approver-chain.py`, `resolve_approver` :717-738, HOD → CEO →
Chair) but: there is no criticality key (routing reads only grade + task_class), no escalation
(`graph.approval_stale` is a warning, and warnings never open incidents), employee approvers are
never notified, and `departments.parent_id` is written but never walked.

MEASURED: 370 approvals ready, **211 on `chair`**, oldest 2026-11-22; authority rows are keyed
`(approver, task_class)` with no department column.

What is the smallest set of upgrades that makes this org run itself, and which of them are
irreversible or need the Chair's signature?

# SECTION LAW

# FILE: LAW.md (lines 1,16)

# The rules a change must keep

1. Stdlib only under `holon/`.
2. No harness named under `holon/`; harness specifics live in `adapters/`.
3. One writer per database; other capabilities open theirs read-only.
4. Status changes go through `Work._set`, which logs a hash-chained event.
5. Enumerations come from `vocab.py`; result shapes from `contract.py`.
6. Schema changes are new migration files; an edited applied migration fails lint.
7. Every org term binds to a mechanism.
8. Every command declares its actor class.
9. Tests first for any change to the graph, contract, security or drivers.
10. Two stacks, never one system: this repo is A, the production venture runtime is B. They share
    vocabulary and nothing else; a finding about one is never evidence about the other.

A recommendation that needs a schema change must say so and name the new migration. A recommendation
that removes a check must say what replaces it.

# SECTION MEASURED

# FILE: src/MEASURED.txt (lines 1,10)

MEASURED 2026-11-24T23:36:12.495716+00:00 [LIVE]
gates total=86 {'gated': 75, 'probing': 2, 'retrying': 9}
lifecycle total=195 {'retired': 5, 'testing': 190} probed=1 95
approve-stage tasks {'cancelled': 7, 'claimed': 1, 'done': 615, 'ready': 370}
approve ready by approver: chair=211, emp:emp_01M76Z7B08AESSPVZW0851EPCD=57, emp:emp_01M76Z7BDPGS2R8PSNPVJDSJD0=30, emp:emp_01M76Z7BPJ1MGAJ3HNGKWNS2KQ=23, emp:emp_01M76Z7AQ959B30E0K6RD5HQGJ=23, emp:emp_01M79F2CZ39QVKGMF9HG9D3B92=13, emp:emp_01M5DYT6K005920WY8YWRPCK93=9, emp:emp_01M779BRBFDFN867EJWSHC3NT7=4
tasks by status {'blocked': 8, 'cancelled': 2062, 'claimed': 1, 'done': 4083, 'failed': 297, 'needs_input': 14, 'open': 788, 'ready': 864, 'waiting': 6}
ready stages=864 without recurring parent=779
departments=11
employees {'active': 20, 'paused': 1, 'probation': 12}
tree HEAD=e31733f

# SECTION EVIDENCE

# FILE: src/dispatch-claim.py (lines 1,87)

--- lines 310-341 ---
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
--- lines 520-572 ---
    def claim(self, who: Claimant, stages: tuple[str, ...] | list[str] | None = None, driver: str | None = None,
              task_id: str | None = None, token_hash: str | None = None,
              exclude_depts: list[str] | None = None, max_running: int | None = None,
              exclude_tasks: list[str] | None = None, kernel: bool = False) -> tuple[dict, dict] | None:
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

# SECTION EVIDENCE

# FILE: src/tick-liveness.py (lines 1,42)

--- lines 4391-4416 ---
    def _tick_locked(self, foreground: bool = False) -> dict:
        # The body, under the lock. `_tick_locked` exists so `tick` reads as one policy (lock,
        # run, release) and the heartbeat's work stays a plain method the tests call directly.
        salvaged = self._salvage()
        # The adopted estate, observed on the same heartbeat that observes everything else. It had no
        # automatic caller at all — `reconcile` was a manual command — so every adopted row went stale
        # an hour after anyone last ran it and the doctor's `automation.unseen` fired on every tick.
        # Best-effort by contract: a probe that cannot run must not take the heartbeat with it.
        try:
            from holon.execution import automations
            automations.reconcile_if_due(self)
        except Exception:
            pass
        # THE QUALITY DOSSIER, ON THE SAME HEARTBEAT -- the third mechanism this session found with
        # no automatic caller. `dossier.build` is tested, `Lifecycle.set_dossier` is written, and the
        # only caller was `holon lifecycle dossier`, once per automation, by hand. Measured live
        # 2026-11-23: **0 of 125 automations had one.** Objective 2's whole point is that the
        # load-bearing parts of a dossier are what the automation actually WROTE, measured rather
        # than declared -- and a dossier nobody generates measures nothing.
        #
        # Bounded: a few per tick, so a 125-row estate is covered over minutes rather than in one
        # long stall, and `last_tick`'s liveness stamp is never the thing that pays for it.
        try:
            # `refresh_probed=True`: the sweep visits attached-but-UNPROVED rows as well, so a
            # dossier that could not be proved when it was attached is re-read once the automation's
            # own runs have supplied the evidence. Measured live 2026-11-23: 125 dossiers, 0 proved,
--- lines 4665-4678 ---
                self._spawn([sys.executable, "-m", "holon", "--home", str(self.home.root), "run-script", sid])
                spawned += 1
                fired.append({"script": sid, "spawned": True})
        # The heartbeat's liveness stamp: the last successful tick's unix seconds, at
        # .clock/last_tick — the file the gateway's clock organ and the kernel's own
        # timer both write, and the doctor's heartbeat.stale check reads. Best-effort by
        # contract (organs.rs): a tick that cannot write it still did its work.
        try:
            clock_dir = self.home.root / ".clock"
            clock_dir.mkdir(exist_ok=True)
            (clock_dir / "last_tick").write_text(str(int(datetime.now(timezone.utc).timestamp())))
        except OSError:
            pass
        return {"swept": swept, "orphaned": len(orphaned), "triggered": triggered, "fired": fired, "notified": notified, "delivered": delivered,

# SECTION EVIDENCE

# FILE: src/refusal-two-labels.py (lines 1,69)

--- lines 4153-4200 ---
    def _gated_modes(self, backed: list[str]) -> set[str]:
        """Which failure MODES the breaker is holding, from a `backed_off()` result.

        `backed_off()` unions the class-blind ladder WITH the breaker's gated subjects, so a refusal
        built from it alone cannot tell "wait longer" from "stopped". Naming the wrong cause is
        worse than naming none: it sends an operator to wait for a stop that waiting cannot lift.
        """
        # The gated SUBJECTS are named in `backed` (task ids), and their modes live on the gate
        # rows -- so the mode is read from the table, not parsed out of an id. Parsing ids is what
        # made the first version return an empty set for a subject that was plainly gated.
        modes: set[str] = set()
        if self.work.breaker is None:
            return modes
        for t in backed or []:
            t = str(t)
            # An entry may be a TASK id or a subject key. `backed_off()` emits task ids, but a
            # caller that already holds `work:w1` must not have it looked up as a task and
            # silently dropped -- that is how the first version returned an empty set for a
            # subject that was plainly gated.
            if ":" in t:
                pairs = [(t, None)]
            else:
                # A BARE ID IS A WORK ID. `backed_off()` emits task ids, but a caller holding
                # `w1` means the work -- and trying only the task lookup made the mode invisible
                # for exactly the input the refusal path passes.
                pairs = breaker.subject_keys_for(self.wconn, t) or [(f"work:{t}", None)]
            for key, _stage in pairs:
                for stg in dict.fromkeys([_stage or "execute", "execute"]):
                    row = self.work.breaker.gate(key, stg)
                    if row is not None:
                        mode = row["mode"] if "mode" in row.keys() else None
                        if mode:
                            modes.add(mode)
        return {m for m in modes if m in vocab.FAILURE_MODES} or modes

    def _refusal_sentence(self, emp: dict, employee_id: str, stage: str | None,
                          why: str) -> str:
        """Finish a refusal sentence, naming the circuit breaker ONLY IF IT HELD THIS BODY.

        `backed_off()` is the ESTATE's gated set, not this employee's, so the arm that used to
        live here fired whenever ANY subject anywhere was gated: MEASURED LIVE 2026-11-24, 37
        subjects holding 244 tasks made 336 refusals in 30 minutes all read "the only work it
        could claim is held by the circuit breaker", naming nine probation and paused employees,
        while 439 tasks were claimable once the gates were subtracted. The sentence sent an
        operator to the breaker for a refusal the breaker had not caused.

        The narrow question is the one `_claimable_for` already answers for the wake arm: is
        there a ready task in this employee's stages that is NOT held? If there is, the gate did
--- lines 5574-5592 ---
    def backed_off(self) -> list[str]:
        """Stages whose runs keep failing wait before the next try: 10 min after reaching the incident
        threshold, doubling with every further failure, at most a day. Retrying a broken harness at
        every wake fixes nothing; the incident does."""
        n0 = int(self.config["healing"]["run_failures_for_incident"])
        out = []
        # THE CLASS-AWARE BREAKER REPLACES THIS LADDER; THE LADDER IS THE FALLBACK FOR AN UNARMED
        # BREAKER. The objective this serves (clause 3) says the breaker replaces the class-blind
        # time ladder, and the two have been running side by side: the ladder computes a set and the
        # breaker computes a set, and `backed_off()` unions them.
        #
        # MEASURED LIVE 2026-11-23: the ladder returned 150 subjects and **all 150 were already in
        # the breaker's `gated_task_ids`** -- it contributed nothing a reader could not get from the
        # breaker, while carrying its own rule (10 min doubling to a day, same base for every class,
        # blind to what kind of subject it is holding). So the union was not belt-and-braces; it was
        # one mechanism's answer with a second, blinder mechanism's answer mixed in, and the refusal
        # text had to guess which produced a given id.
        #
        # The ladder is kept, not deleted, because `healing.breaker_enabled` defaults to FALSE: with

# SECTION EVIDENCE

# FILE: src/approver-chain.py (lines 1,41)

--- lines 438-446 ---
    def ceo(self) -> dict | None:
        r = self.conn.execute("SELECT head_id FROM departments WHERE slug=?", (EXECUTIVE,)).fetchone()
        return self.employee(r["head_id"]) if r and r["head_id"] else None

    def head_of(self, dept_id: str | None) -> dict | None:
        if not dept_id:
            return None
        r = self.conn.execute("SELECT head_id FROM departments WHERE id=?", (dept_id,)).fetchone()
        return self.employee(r["head_id"]) if r and r["head_id"] else None
--- lines 658-664 ---
    def authority_of(self, approver: str, task_class: str | None) -> int:
        rows = {r["task_class"]: r["max_grade"] for r in self.conn.execute(
            "SELECT task_class, max_grade FROM authority WHERE approver=? AND task_class IN (?, '*')",
            (approver, task_class or "*"))}
        if task_class and task_class in rows:
            return rows[task_class]
        return rows.get("*", -1)
--- lines 717-738 ---
    def resolve_approver(self, task: dict, grade: int, author: str | None) -> str:
        """The lowest authority in the chain (HOD → CEO → Chair) whose ceiling covers the grade.
        Nobody approves their own plan."""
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
        for emp in chain:
            if emp["id"] == author_id or "approve" not in emp["stages"]:
                continue
            if self.authority_of(approver_ref(emp["id"]), task.get("task_class")) >= grade:
                return approver_ref(emp["id"])
        return CHAIR

# SECTION EVIDENCE

# FILE: src/invariant-binding.py (lines 1,56)

--- lines 1458-1500 ---
def binding_resolves(binding: str, declared) -> bool:
    """Does a decision record's `binding` name something that enforces it?

    One rule, two readers: `pack_ad` reports `ad.binding` at lint time and `doctor`'s `ad.unbound`
    reports the same fact on the live instance. They disagreed before -- lint knew only
    `[checks.class]` entries, so an AD naming a TEST as its guard was a warning there and an error
    at the doctor, and an AD naming nothing was silent in both. MEASURED 2026-11-24: AD-007 names
    `tests/test_topics.py` (eleven cases asserting exactly its rule) and AD-008 names
    `agent-uid`, which is a check in neither place.

    A binding resolves when it is a `[checks.class]` entry the instance declares, or a test file
    present in this distribution (by path, by `test:` prefix, or dotted).
    """
    b = (binding or "").strip().strip('"').strip("'")
    if not b:
        return False
    # A record may name its binding as the bare class (`gate-closed`, what AD-001..005 use) or as
    # the TOML table path (`[checks.class.gate-closed]`, what the integrity fixtures and several
    # records use). They name the same thing, and comparing only the bare form made a bound record
    # read as unbound -- MEASURED: `test_a_bound_record_is_not_reported` failed on exactly that.
    b = _class_name(b)
    if b in (declared or {}):
        return True
    rel = b[5:] if b.startswith("test:") else b
    for cand in (rel, rel if rel.endswith(".py") else rel + ".py"):
        if (DIST / cand).is_file():
            return True
    if "." in rel and not rel.endswith(".py"):
        return (DIST / (rel.replace(".", "/") + ".py")).is_file()
    return False


def pack_ad(k, f: Findings) -> None:
    """Every AD answers its own contract: a binding or an explicit meta-invariant (F3).

    `docs/decisions/README.md` says an AD holds "a law an agent can apply without asking", and
    AD-001..AD-005 each carry `binding:` (the `[checks.class]` name the heartbeat runs),
    `subject:`, `waiver:` and `falsifier:`. AD-006 carries none of them — it is a ratified
    direction change with no mechanism, in a corpus where the others are all mechanisms.

    WHAT THE PACK REQUIRES. The shape is not uniform — AD-005 says so itself ("This record is a
    meta-invariant: it is the *rule* that the other records must be bound") and its falsifier is
    checked by doctor's `guards.empty`. So the pack accepts two honest states and refuses a
--- lines 818-828 ---
        return
    defined = set(re.findall(r"def (test_\w+)", "\n".join(p.read_text() for p in tests.glob("test_*.py"))))
    for doc in _docs():
        for name in sorted(set(re.findall(r"`(test_\w+)`", doc.read_text())) - defined):
            f.add("error", "ref.guard", _rel(doc), f"names guard test {name}, which does not exist")
    ledger = DIST / "docs" / "REGRESSION.md"
    if not ledger.exists():
        f.add("error", "ref.guard", "docs/REGRESSION.md", "the regression ledger is missing")
        return
    rows = [r for r in ledger.read_text().splitlines()
            if r.startswith("|") and not set(r) <= set("|-: ")][1:]

# SECTION EVIDENCE

# FILE: src/spawn-cap.py (lines 1,69)

--- lines 4540-4580 ---
                # row aborted `tick()` for EVERY later schedule, and `take_due` had already
                # advanced their `next_run_at` in its own transaction, so those windows were gone
                # with no row saying so. Measured while red-teaming this design: the wake branch
                # has had this guard since the dispatch ledger, and the branch above it never did.
                if spawn_cap and spawned >= spawn_cap:
                    # The window stays DUE: `take_due` advanced it, and a cap that consumed the
                    # window would silently drop the firing rather than defer it.
                    fired.append({"schedule": s["id"], "deferred": "script spawn cap"})
                    continue
                try:
                    out = self._fire_recurring(s)
                    spawned += 1
                    fired.append(out)
                except Exception as e:  # one bad row must not end the organization's heartbeat
                    self.schedules.record_outcome(s["id"], False)
                    fired.append({"schedule": s["id"], "error": str(e)})
                continue
            if foreground:
                # A WAKE WHOSE EMPLOYEE CANNOT CLAIM IS SKIPPED, NOT CRASHED INTO. The wake path
                # called `dispatch` with no check on the employee's status, and `claim` raises
                # `TransitionError` for anyone who is not active -- so every wake for a paused or
                # retired employee ended as a CRASHED dispatch. MEASURED LIVE 2026-11-24: **27
                # enabled schedules** point at employees who cannot claim (25 probation, 2 paused),
                # two of them on a 15-minute cron, so the estate was manufacturing a crash every
                # fifteen minutes and `dispatch.crashed` was an error on the doctor's board.
                #
                # A probation employee is not "inactive" for claiming -- the status means the
                # probation review has not confirmed them, and `_probation_reviews` is the loop
                # that settles it. What they may not do is what the crash was actually about, so
                # the check is the claim's own precondition: `active`. A skipped wake is recorded
                # as a refusal with the reason, which is what objective 5 asks for, rather than as
                # a crash that reads as a broken harness.
                _emp = self.wconn.execute(
                    "SELECT status FROM employees WHERE id=?", (s["employee_id"],)).fetchone()
                if _emp is not None and _emp["status"] != "active":
                    if foreground:
                        _did = self.begin_dispatch(None, s["employee_id"], s["stage"])
                        self.record_dispatch(
                            _did, "refused",
                            f"{_emp['status']}: this employee cannot claim work, so the wake "
                            f"was skipped (set them active, or disable the schedule)")
--- lines 5625-5650 ---
        a refusal still names the mode that stopped it.

        Default FALSE, and it stays false: the heartbeat imports the working tree, so a flag nobody
        tested must not start lifting ceilings on the next tick. Enabling it is a Chair act.
        """
        return self.config.get("budget", {}).get("unlimited") is True

    def script_spawn_cap(self) -> int:
        """How many script stages may be in flight at once (`[budget] script_spawn_cap`).

        0 means NO CAP -- the default, and what `unlimited` reports so the ceiling is lifted rather
        than set to a number that would still bind. A tested version of this feature once returned a
        real cap the tick never read; the guard that caught it asserts the tick consults this.
        """
        if self.unlimited():
            return 0
        # DEFAULT 8, NOT 0. `0` is the operator's explicit "unbounded", so a default of 0 would
        # mean an instance that declares nothing silently loses the bound -- the fail-open
        # direction this must not go. The default is a real number.
        cap = self.config.get("budget", {}).get("max_script_spawns_per_tick", 8)
        try:
            return max(0, int(cap))
        except (TypeError, ValueError):
            return 0

    def over_budget(self) -> list[str]:
