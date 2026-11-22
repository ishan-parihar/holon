# CONTEXT PACK — context-pack-2026-11-21-automation-implementation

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


# SECTION A-STATE

# FILE: research/audits/context-pack-2026-11-21-automation-implementation/A-STATE.md (lines 1,41)

# A-STATE — what is being reviewed, and what was asked for

## The question

Round 1 of this re-architecture (Hydrogen, 2026-11-21, 34,660 B pack / 25,378 B reply) recommended a
design. Five implementations have since landed. **This round asks whether the implementation honours
the recommendation** — not whether the design was right. Where the two disagree, that is the finding.

## The Chair's settled rulings the implementation must satisfy

- **R2** — every automation must execute for `[testing, production]`; unattended execution is
  `testing` until the operator reviews quality, then a status flip for full autonomy.
- **R3** — "no run ceiling and no active budget enforcement. The infrastructure for it can remain,
  but everything must be limitless, and autonomous."
- **R4** — four states; testing runs on the **real** cadence against **real** work; only the Chair
  flips `testing → production`.
- **R5** — a dossier per automation; the load-bearing pair is **what it actually wrote, measured**
  and **a twice-run regression probe**.
- **R6** — backoff retained, but its condition must distinguish an agent failure, an operational
  failure, an efficacy failure, and a rubric/validation failure.
- **R7** — the lifecycle covers operations, wake schedules and adopted units; **testing is the
  migration default**.

## The five implementations under review

| # | artefact | lines |
|---|---|---|
| 1 | `holon/execution/breaker.py` | 263 |
| 2 | `holon/execution/lifecycle.py` | 156 |
| 3 | `holon/execution/dossier.py` | 212 |
| 4 | migrations `0037_automation_gates.sql`, `0038_automation_lifecycle.sql` | — |
| 5 | `holon/execution/service.py` wiring, `holon/execution/work.py` hook, `holon/cli.py` surface | — |

Plus 1,109 lines of guards across `tests/test_breaker.py` (571), `tests/test_lifecycle.py` (172),
`tests/test_dossier.py` (194), `tests/test_unlimited.py` (172).

## What this round is not

It is not a re-litigation of the design, and it is not a request for encouragement. If the
implementation is faithful, say so and say what it still gets wrong. If it diverges from the
recommendation, name the divergence and its consequence.

# SECTION B-EVIDENCE

# FILE: research/audits/context-pack-2026-11-21-automation-implementation/B-EVIDENCE.md (lines 1,84)

# B-EVIDENCE — what the implementation does, measured, and what the live estate now looks like

All figures re-derivable by `census.json` beside this file (read-only, `immutable=1`, timestamped
inside). The heartbeat is live, so these are a snapshot at `2026-11-21T02:05Z` on repo `a787772`.

## B1 — The live estate has gone quiet, and backoff is why

| measure | value |
|---|---|
| dispatches today | 177: **173 refused, 4 dispatched** |
| dispatches all time | 17,732: 17,334 refused, 392 dispatched, 6 crashed |
| ready stages waiting | **296** (215 full, 80 script, 1 fast) |
| open works | 217 |
| runs in flight | **0** |
| runs that ended today | **0** |
| last run to end | 2026-11-20 |

Today's refusal reasons, verbatim from `dispatches.why`:

| n | reason |
|---|---|
| **112** | `the work it could claim is backing off after repeated failures` |
| 24 | `freelance-agency has used its daily attempt ceiling (40 of 40 runs started); …backing off` |
| 24 | `career-pipeline has used its daily attempt ceiling (40 of 40 runs started); …backing off` |
| 12 | `executive has delivered its allowance for the day (12 of 12 results); …backing off` |
| 1 | `community-loo's smoke checks are failing; …backing off` |

**The dominant refusal is the class-blind ladder** — the exact mechanism the breaker replaces. The
4 dispatches that did fire were all `research`; none produced a completed run.

## B2 — The lifecycle is live on the production instance

Migration 0038 has already applied to the live database:

| kind | state | rows |
|---|---|---|
| operation | **testing** | 62 |
| wake | **testing** | 26 |
| adopted | **testing** | 37 |
| any | production | **0** |

R7 verified against real data. `automation_gates` exists with **0 rows**, because
`[healing] breaker_enabled` is still `false`.

## B3 — `failure_streak` is still 0, and that is correct

| measure | value |
|---|---|
| schedules with `failure_streak <> 0` | **0** |
| schedules with ≥15 failed runs under them | 5 |

The fix writes `failure_streak` from `_close_run`. **No run has ended since 2026-11-20**, so it has
had nothing to write. This is a correct zero, not a dead one — and it is worth the reviewer checking
that the reasoning holds rather than assuming it.

## B4 — What the implementation actually changed

| mechanism | before | after |
|---|---|---|
| breaker key | `(parent_id, stage)` — resets every firing | `(subject_key, stage)` — `template:` stable across firings |
| breaker input | `runs.status='failed'` only | `failed` **and** `timeout` |
| classification | `failure_class` only (NULL/unknown on 80%) | phase boundary (100% populated), class picks the budget |
| ceiling disarm | none — edit global + each dept override | `[budget] unlimited`, one switch, values retained |
| gate release | none | `holon lifecycle release` → one probe run |
| script lane class | none (deterministic exit → `unknown`) | `command_error` → efficacy, budget 0 |

## B5 — The guards

304 tests across the affected suites; the new modules carry 1,109 lines of guard code. Every
mutation run against the implementation is recorded in the design record, including **the three
vacuous tests the battery found** — each of the form "with the flag on, nothing is over budget",
which passes whether or not the flag is honoured when no body is in flight.

## B6 — Two defects the implementation's own verification found

1. **A gate with no release.** The breaker could gate an automation and nothing in the tree could
   un-gate one: `enter_probing` required a `check_id` no caller supplied, and no command existed. A
   deterministic script failure was a permanent silent gate — the inverse of R5's goal. Fixed with
   `holon lifecycle gates` / `holon lifecycle release`.
2. **Dead code that read as tested.** `script_spawn_cap()` was added and tested, but `_tick_locked`
   still recomputed the bound inline. The helper was never called; the tick never consulted it.

Both are in the pack because a reviewer should be able to judge whether the *class* of defect is
closed, not merely those two instances.

# SECTION D-ASK

# FILE: research/audits/context-pack-2026-11-21-automation-implementation/D-ASK.md (lines 1,58)

# D-ASK — what the reviewer is asked to decide

Five questions. Each is answerable from the pack's code slices. For each: **verdict** (faithful /
diverges / defective), **the line or lines it rests on**, **the consequence**, and **what would
change your mind**.

---

## Q1 — Does the breaker key on what actually fails?

The recommendation was to key on the SUBJECT, because recurring work gets a new `parent_id` per
firing and a work-keyed counter resets forever. `subject_key()` offers `template:`/`work:`/
`employee:`/`schedule:`; `subject_for()` maps a task to its subject by reading
`tasks.requested_by LIKE 'recurring:%'`.

Check: is there a task shape that reaches a stage but maps to the **wrong** subject — or to none?
What happens to a wake-schedule dispatch that fails before it claims work? Is `employee:` ever
actually reachable?

## Q2 — Does the phase-boundary classification cover the estate?

`disposition_for(boundary, failure_class)` maps `dispatch` → operational, `execution` + class →
agent/operational/efficacy, `contract_rubric` → rubric, `verification_efficacy` → efficacy. The
claim was that a boundary is populated on 100% of attempts while `failure_class` is NULL/unknown on
80%.

Check the claim against the code: which callers pass which boundary, and is there a failure that
arrives with **no** boundary? What happens to the 362 NULL and 253 `unknown` failures already in the
database — does anything reclassify them, or are they permanently outside the scheme?

## Q3 — Is the ceiling disarm complete, and is it safe?

`unlimited()` short-circuits `over_budget()` and `script_spawn_cap()`. The live instance declares
`max_running_per_dept = 2`, `max_results_per_dept_per_day = 12`, `max_runs_per_dept_per_day = 40`,
plus a `[budget.dept.oss-growth]` override. Values are retained.

Check: is there a **fourth** ceiling the switch does not reach? `over_budget()` also consults
`smoke_blocked()` and `backed_off()` elsewhere — does disarming budgets while a smoke check fails
produce a state where nothing runs and nothing says why?

## Q4 — Can an automation still get permanently stuck?

The release path is `enter_probing` (requires a passing `check_id`) or `release()` (Chair). `probing`
allows one run; `record_probe_failure` re-locks without refunding.

Check: name a sequence of events that leaves a subject gated with **no** operator-visible path out.
Consider: the operator who is asleep; the `check_id` that never passes; the automation whose
`stage` is not `execute`; the case where the gate row exists but the work it belongs to is gone.

## Q5 — What does this design still get wrong that its own tests cannot see?

The tests are unit and integration tests against a scratch instance. The live estate has 296 ready
stages, 217 open works, and a refusal profile dominated by backoff. Name the three highest-value
things that would still be wrong after a full test-suite pass, and for each, the observation that
would settle it.

A finding of the form "the tests do not cover X" is only useful if you also say what X would do in
production.

# SECTION E-LENSES

# FILE: research/audits/context-pack-2026-11-21-automation-implementation/E-LENSES.md (lines 1,31)

# E-LENSES — what each answer must produce

**L1 — Cite the line.** A verdict without a line number is a preference. Every claim below must name
the function it rests on, so it can be checked against the slice rather than taken on trust.

**L2 — Trace one value end to end.** Pick a single failure — a script exiting non-zero — and follow
it: where it is recorded, which class it gets, which boundary, which disposition, which gate row,
what the operator sees, and how it gets out. If any hop is missing, that is the finding.

**L3 — Separate "not covered" from "wrong".** A behaviour no test asserts may be correct. Say which
it is. "The tests do not cover X" is only useful with a statement of what X does in production.

**L4 — Price the common path.** 392 dispatches succeeded all-time against 17,334 refused. Whatever
you recommend must not make the successful path slower or more fragile. Say what it costs.

**L5 — Judge against the Chair's rulings, not against your priors.** R1–R7 in A-STATE are settled.
A recommendation that contradicts one of them is a finding about the ruling, not the code — say so
explicitly if that is what you mean.

# Output contract

Five numbered sections, one per question in D-ASK, then a sixth: **the three highest-value things
this implementation still gets wrong**, ranked, each with the observation that would settle it.

Treat the pack's claims as **CLAIMS TO AUDIT, not as ground truth**. Where a claim is unsupported by
the artefacts, say so and say what evidence is missing — "not in evidence" is a valid and useful
answer.

Answer only from the pack. Every question here turns on this repository's own code and measurements;
an answer from outside would audit a system you were not sent. If you need a fact the pack does not
carry, name the fact and say what it would change.

# SECTION F1-KEY

# FILE: holon/execution/breaker.py (lines 42,94)

def subject_key(kind: str, ref: str) -> str:
    """The stable name of the thing that keeps failing.

    `template:<task_id>` for a recurring operation is the load-bearing one: two firings of one
    operation are two works and ONE subject, so the streak accumulates across them instead of
    resetting. Keying on the work is what made the old breaker inert.
    """
    if kind not in SUBJECT_KINDS:
        raise ValueError(f"{kind!r} is not a breaker subject kind; it must be one of {SUBJECT_KINDS}")
    if not ref:
        raise ValueError("a breaker subject needs the id it is about")
    return f"{kind}:{ref}"


def disposition_for(boundary: str, failure_class: str | None) -> tuple[str, int]:
    """What to do about a failure, and how many attempts it gets first.

    Returns `(mode, retry_budget)`. The boundary decides the mode; the class only picks the budget
    inside `execution`, because the class is absent on most failures and the boundary never is.

    A boundary this build does not know is refused rather than guessed: a silent default here would
    put an unknown failure mode into the breaker's rows, and a row with a mode nothing reads is a
    failure nobody sees.
    """
    if boundary not in vocab.BREAKER_BOUNDARIES:
        raise ValueError(f"{boundary!r} is not a breaker boundary; it must be one of "
                         f"{vocab.BREAKER_BOUNDARIES}")
    if boundary == "dispatch":
        return "operational", 0
    if boundary == "contract_rubric":
        return "rubric", max(0, vocab.BREAKER_THRESHOLDS["rubric"] - 1)
    if boundary == "verification_efficacy":
        return "efficacy", 0
    # execution: the class chooses the budget.
    cls = failure_class or None
    if cls in ("permission", "missing_dependency", "invalid_configuration", "tools_refused"):
        return "operational", 0
    if cls == "command_error":
        # It ran, and reported failure. A second attempt is the same command failing the same way,
        # so this is efficacy: no retry, a rework.
        return "efficacy", 0
    if cls in ("route_timeout", "deadline", "no_output"):
        return "agent", max(0, vocab.BREAKER_THRESHOLDS["agent"] - 1)
    # NULL and 'unknown': one probe, then the subject stops until a human looks at it. Not three --
    # 80% of failures arrive here, and spending three runs each on an unclassified fault is how an
    # estate turns 711 failures into two thousand.
    return "agent", 1


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")



# SECTION F2-STATE

# FILE: holon/execution/breaker.py (lines 95,200)

class Breaker:
    """The gate table, read and written through one object.

    Every method is a single transaction or a single statement, because this is consulted on the
    claim path: a breaker that takes a second lock is a breaker that stops the heartbeat.
    """

    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    # ── reads ────────────────────────────────────────────────────────────────────
    def gate(self, subject: str, stage: str) -> sqlite3.Row | None:
        return self.conn.execute(
            "SELECT * FROM automation_gates WHERE subject_key=? AND stage=?", (subject, stage)).fetchone()

    def streak(self, subject: str, stage: str) -> int:
        row = self.gate(subject, stage)
        return int(row["streak"]) if row else 0

    def is_gated(self, subject: str, stage: str) -> bool:
        row = self.gate(subject, stage)
        return bool(row) and row["state"] == "gated"

    def is_probing(self, subject: str, stage: str) -> bool:
        row = self.gate(subject, stage)
        return bool(row) and row["state"] == "probing"

    def gated_subjects(self) -> list[dict]:
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM automation_gates WHERE state='gated' ORDER BY gated_at")]

    def list_gates(self) -> list[dict]:
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM automation_gates ORDER BY gated_at, subject_key")]

    # ── writes ───────────────────────────────────────────────────────────────────
    def record_failure(self, subject: str, stage: str, mode: str, *,
                       check_id: str | None = None, note: str | None = None) -> str:
        """Count a failure and gate the subject once it has spent its budget.

        Returns the resulting state: `'gated'`, `'probing'` or `'retrying'`. The streak is
        incremented on the row whether or not it gates, because the whole point is that it survives
        across firings -- that is the defect this class exists to fix.
        """
        if mode not in vocab.FAILURE_MODES:
            raise ValueError(f"{mode!r} is not a failure mode; it must be one of {vocab.FAILURE_MODES}")
        row = self.gate(subject, stage)
        n = (int(row["streak"]) if row else 0) + 1
        gated = n >= vocab.BREAKER_THRESHOLDS[mode]
        state = "gated" if gated else "retrying"
        self.conn.execute(
            "INSERT INTO automation_gates "
            "(subject_key, stage, state, mode, streak, gated_at, check_id, note) "
            "VALUES (?,?,?,?,?,?,?,?) "
            "ON CONFLICT(subject_key, stage) DO UPDATE SET "
            "state=excluded.state, mode=excluded.mode, streak=excluded.streak, "
            "gated_at=excluded.gated_at, check_id=excluded.check_id, note=excluded.note",
            (subject, stage, state, mode, n,
             _now() if gated else (row["gated_at"] if row else None), check_id, note))
        return state

    def record_success(self, subject: str, stage: str) -> None:
        """A verified success clears the subject: the gate and the streak both go."""
        self.conn.execute("DELETE FROM automation_gates WHERE subject_key=? AND stage=?", (subject, stage))

    def enter_probing(self, subject: str, stage: str, *, check_passed: bool) -> bool:
        """Half-open: release a gated subject to exactly one probe run.

        Refuses unless the subject is gated AND its bound check passed. Time is not a repair, which
        is the whole correction of the old ladder.
        """
        if not self.is_gated(subject, stage):
            return False
        if not check_passed:
            return False
        self.conn.execute(
            "UPDATE automation_gates SET state='probing', probe_at=? WHERE subject_key=? AND stage=?",
            (_now(), subject, stage))
        return True

    def release(self, subject: str, stage: str, *, by: str = "chair") -> bool:
        """An operator release: the one way a gate opens without a check passing."""
        if not self.is_gated(subject, stage):
            return False
        self.conn.execute(
            "UPDATE automation_gates SET state='probing', probe_at=?, note=coalesce(note,'')||' released by '||? "
            "WHERE subject_key=? AND stage=?", (_now(), by, subject, stage))
        return True

    def record_probe_failure(self, subject: str, stage: str) -> None:
        """A failed probe re-locks WITHOUT refunding the retries already spent.

        Handing the budget back is how a flapping automation gets three more chances every time it
        flaps. The streak is deliberately untouched.
        """
        self.conn.execute(
            "UPDATE automation_gates SET state='gated', probe_at=NULL, gated_at=? "
            "WHERE subject_key=? AND stage=?", (_now(), subject, stage))

# ── the join from a run to its subject ────────────────────────────────────────
#
# The breaker is keyed on what keeps failing, and a run does not know what that is: it knows its
# task, and the task knows its parent work, and the WORK knows whether it is a firing of a recurring
# operation. This is that join, in one place, so the claim path and the recording path cannot
# disagree about which subject a task belongs to.


# SECTION F3-JOIN

# FILE: holon/execution/breaker.py (lines 201,248)

def subject_for(conn: sqlite3.Connection, task_id: str) -> tuple[str, str] | None:
    """`(subject_key, stage)` for a task, or None when the task has no work to belong to.

    A task whose parent work was created by `_fire_recurring` carries
    `requested_by = 'recurring:<template_task_id>'`. That template id is the STABLE name of the
    operation, which is the whole fix: two firings are two works and one subject.
    """
    row = conn.execute(
        "SELECT t.stage AS stage, w.id AS work_id, w.requested_by AS requested_by "
        "FROM tasks t JOIN tasks w ON w.id = t.parent_id WHERE t.id=?", (task_id,)).fetchone()
    if row is None:
        return None
    stage = row["stage"]
    if not stage:
        return None
    req = row["requested_by"] or ""
    if req.startswith("recurring:"):
        template = req[len("recurring:"):]
        if template:
            return f"template:{template}", stage
    return f"work:{row['work_id']}", stage


def record_run_outcome(conn: sqlite3.Connection, task_id: str, status: str,
                       failure_class: str | None) -> str | None:
    """Feed a finished run to the breaker. Returns the resulting state, or None if not applicable.

    A run that SUCCEEDED clears its subject's streak for that stage -- a verified success is the
    only thing that may reset a breaker, because a run that merely completed without failing is
    exactly what a flapping automation also produces between flaps.

    A run that failed or timed out counts. Both, deliberately: a timeout is a harness stopped at its
    deadline, and the old breaker's `status='failed'` filter made 47 of them invisible.
    """
    subject = subject_for(conn, task_id)
    if subject is None:
        return None
    key, stage = subject
    b = Breaker(conn)
    if status == "succeeded":
        b.record_success(key, stage)
        return "cleared"
    if status not in ("failed", "timeout"):
        return None
    mode, _ = disposition_for("execution", failure_class)
    return b.record_failure(key, stage, mode, note=f"{status}: {failure_class or 'unclassified'}")



# SECTION F4-CLOSE

# FILE: holon/execution/work.py (lines 594,667)

    def _close_run(self, run_id: str, status: str, exit_code: int | None = None, **metrics: Any) -> dict:
        run = self.get_run(run_id)
        if run["status"] != "running":
            raise TransitionError(f"run {run_id} is already '{run['status']}'")
        self.conn.execute(
            "UPDATE runs SET status=?, ended_at=?, exit_code=?, tokens_in=coalesce(?, tokens_in),"
            " tokens_out=coalesce(?, tokens_out), cost=coalesce(?, cost) WHERE id=?",
            (status, now(), exit_code, metrics.get("tokens_in"), metrics.get("tokens_out"), metrics.get("cost"), run_id))
        if status in ("failed", "timeout"):
            # Why it failed, read from the harness's own log while the log is still the record of
            # the run. A run row that said only "failed" made every reader go to the log file
            # separately: the 2026-11-06 terrain audit read 362 of them by hand to find four
            # causes behind 341 failures. The class is written here, once, so the ledger, the
            # native tool and the incident all answer the same way.
            cls, evidence = failure.classify_log(run.get("log_path"))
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
        self._event("run", run_id, "running", status, actor=f"emp:{run['employee_id']}" if run["employee_id"] else None)
        # AFTER the class is written: this reads `runs.failure_class`, so it has to run second.
        self._record_automation_outcome(run, status)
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

        The breaker is OPTIONAL (`Work.breaker`), because the heartbeat runs the working tree: a new
        mechanism that gates claims must be switched on deliberately, not by the act of upgrading.
        """
        if self.breaker is None:
            return
        subject = breaker.subject_for(self.conn, run["task_id"])
        if subject is None:
            return
        key, _stage = subject
        # The class is read back rather than re-derived: `_close_run` writes it just below for a
        # failed run, and a second call to `classify_log` would read the log twice for one answer.
        cls = None
        if status in ("failed", "timeout"):
            row = self.conn.execute("SELECT failure_class FROM runs WHERE id=?", (run["id"],)).fetchone()
            cls = row["failure_class"] if row else None
        breaker.record_run_outcome(self.conn, run["task_id"], status, cls)
        # The owning schedule's column, which had no other reader. `template_id` is the plan task,
        # and `requested_by = 'recurring:<template_id>'` is what `_fire_recurring` writes.
        row = self.conn.execute("SELECT requested_by FROM tasks WHERE id=?", (run["task_id"],)).fetchone()
        req = (row["requested_by"] if row else None) or ""
        if not req.startswith("recurring:"):
            return
        ok = status == "succeeded"
        self.conn.execute(
            "UPDATE schedules SET failure_streak=CASE WHEN ? THEN 0 ELSE failure_streak+1 END "
            "WHERE template_id=?", (1 if ok else 0, req[len("recurring:"):]))


# SECTION F5-DISARM

# FILE: holon/execution/service.py (lines 4216,4235)

    def unlimited(self) -> bool:
        """Whether this instance has disarmed its ceilings (R3).

        One reader for every ceiling, so "is anything capped here?" has a single answer. The values
        are NOT erased -- `budget()` still returns them, and `over_budget()` still contains the whole
        three-ceiling rule -- because the infrastructure remains and re-arming one ceiling must be a
        value edit rather than a code change.
        """
        return bool((self.config.get("budget") or {}).get("unlimited"))

    def script_spawn_cap(self) -> int:
        """How many script-lane children one tick may spawn. 0 = no cap.

        Split out from the tick so the rule is testable on its own: it is a ceiling like the daily
        ones, and the disarm has to reach it rather than stopping at the department numbers.
        """
        if self.unlimited():
            return 0
        return int((self.config.get("budget") or {}).get("max_script_spawns_per_tick", 8) or 0)


# SECTION F6-LIFECYCLE

# FILE: holon/execution/lifecycle.py (lines 60,154)

class Lifecycle:
    """The lifecycle table, read and written through one object.

    Deliberately small: every rule the Chair set is one `if` in `set_state`, in the one place a
    state can change. A second writer would be a second chance to get the flip wrong.
    """

    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    # ── reads ────────────────────────────────────────────────────────────────────
    def row(self, kind: str, ref: str) -> sqlite3.Row | None:
        _check_kind(kind)
        return self.conn.execute(
            "SELECT * FROM automation_lifecycle WHERE kind=? AND ref=?", (kind, ref)).fetchone()

    def state_of(self, kind: str, ref: str) -> str | None:
        row = self.row(kind, ref)
        return row["state"] if row else None

    def is_production(self, kind: str, ref: str) -> bool:
        return self.state_of(kind, ref) == "production"

    def by_state(self, state: str) -> list[dict]:
        _check_state(state)
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM automation_lifecycle WHERE state=? ORDER BY kind, ref", (state,))]

    def all(self) -> list[dict]:
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM automation_lifecycle ORDER BY kind, ref")]

    # ── writes ───────────────────────────────────────────────────────────────────
    def declare(self, kind: str, ref: str, *, actor: str = CHAIR, note: str | None = None) -> str:
        """Record a newly-declared automation. It starts PROPOSED, never testing or production.

        Proposed rather than testing because a declaration is not evidence: until the thing has run,
        nobody knows whether it works. A caller that wants it running moves it to testing explicitly,
        which is the moment a human can see it happen.
        """
        _check_kind(kind)
        if not ref:
            raise ValueError("an automation lifecycle row needs the id it is about")
        if self.row(kind, ref) is not None:
            raise LifecycleError(f"{kind}:{ref} already has a lifecycle row")
        self.conn.execute(
            "INSERT INTO automation_lifecycle (kind, ref, state, since, changed_by, note) "
            "VALUES (?,?,?,?,?,?)",
            (kind, ref, "proposed", _now(), actor, note))
        return "proposed"

    def set_state(self, kind: str, ref: str, state: str, *, actor: str = CHAIR,
                  note: str | None = None, dossier: str | None = None) -> str:
        """Move a row to `state`, or refuse.

        The actor check for the flip lives HERE and not in the CLI: the grant of autonomy is the one
        transition worth protecting, and it must not depend on which command called this.
        """
        _check_kind(kind)
        _check_state(state)
        row = self.row(kind, ref)
        if row is None:
            raise LifecycleError(f"no lifecycle row for {kind}:{ref} -- declare it first")
        current = row["state"]
        if current == state:
            raise LifecycleError(f"{kind}:{ref} is already {state}")
        if state not in _ALLOWED.get(current, ()):
            raise LifecycleError(
                f"{current} -> {state} is not a legal transition for {kind}:{ref}; "
                f"from {current} a row may go to {', '.join(_ALLOWED.get(current, ())) or 'nowhere'}")
        # THE FLIP. Only the Chair grants autonomy. `kernel` is not the Chair: the heartbeat runs
        # unattended, and a mechanism that can grant autonomy to itself on a timer is not a
        # mechanism with an owner.
        if (current, state) == vocab.LIFECYCLE_FLIP and actor != CHAIR:
            raise LifecycleError(
                f"only the Chair may move {kind}:{ref} from testing to production (tried as {actor!r})")
        self.conn.execute(
            "UPDATE automation_lifecycle SET state=?, since=?, changed_by=?, note=COALESCE(?, note), "
            "dossier=COALESCE(?, dossier) WHERE kind=? AND ref=?",
            (state, _now(), actor, note, dossier, kind, ref))
        return state

    def set_dossier(self, kind: str, ref: str, path: str) -> None:
        """Attach the quality dossier's location, without changing state.

        Separated from `set_state` because a dossier is evidence, and evidence arriving is not a
        state change. A Chair flipping to production with no dossier attached is a decision taken
        without the evidence R5 exists to produce.
        """
        cur = self.conn.execute(
            "UPDATE automation_lifecycle SET dossier=? WHERE kind=? AND ref=?", (path, kind, ref))
        if cur.rowcount == 0:
            raise LifecycleError(f"no lifecycle row for {kind}:{ref}")



# SECTION F7-DOSSIER

# FILE: holon/execution/dossier.py (lines 53,180)

def measured_writes(k, subject: str) -> dict:
    """What this automation actually wrote, counted from `outputs`.

    `has_run` is separate from the count on purpose: "it has never run" and "it ran and wrote
    nothing" are different findings with different repairs, and a single zero collapses them.
    """
    kind, ref = _subject_parts(subject)
    conn = k.wconn
    if kind == "template":
        # A recurring operation's outputs are the outputs of every work it fired.
        rows = conn.execute(
            "SELECT o.kind AS kind, count(*) AS n FROM outputs o "
            "JOIN tasks t ON t.id = o.task_id JOIN tasks w ON w.id = t.parent_id "
            "WHERE w.requested_by = ? GROUP BY o.kind", (f"recurring:{ref}",)).fetchall()
        total_runs = conn.execute(
            "SELECT count(*) FROM runs r JOIN tasks t ON t.id = r.task_id "
            "JOIN tasks w ON w.id = t.parent_id WHERE w.requested_by = ?",
            (f"recurring:{ref}",)).fetchone()[0]
    else:
        rows = conn.execute(
            "SELECT o.kind AS kind, count(*) AS n FROM outputs o "
            "JOIN tasks t ON t.id = o.task_id WHERE t.parent_id = ? GROUP BY o.kind", (ref,)).fetchall()
        total_runs = conn.execute(
            "SELECT count(*) FROM runs r JOIN tasks t ON t.id = r.task_id "
            "WHERE t.parent_id = ?", (ref,)).fetchone()[0]
    by_kind = {r["kind"]: r["n"] for r in rows}
    return {
        "outputs": sum(by_kind.values()),
        "by_kind": by_kind,
        "has_run": bool(total_runs),
        "runs_seen": total_runs,
        # The honest answer about cost: the kernel knows what a run cost only when the harness
        # reported a usage block, and on this estate that is 6 runs in 1,074.
        "tokens": _token_summary(k, subject),
    }


def _token_summary(k, subject: str) -> dict:
    kind, ref = _subject_parts(subject)
    conn = k.wconn
    if kind == "template":
        row = conn.execute(
            "SELECT count(*) AS n, coalesce(sum(r.tokens_in),0) AS tin, coalesce(sum(r.tokens_out),0) AS tout, "
            "coalesce(sum(r.cost),0) AS cost FROM runs r JOIN tasks t ON t.id = r.task_id "
            "JOIN tasks w ON w.id = t.parent_id WHERE w.requested_by = ?", (f"recurring:{ref}",)).fetchone()
    else:
        row = conn.execute(
            "SELECT count(*) AS n, coalesce(sum(tokens_in),0) AS tin, coalesce(sum(tokens_out),0) AS tout, "
            "coalesce(sum(cost),0) AS cost FROM runs r JOIN tasks t ON t.id = r.task_id "
            "WHERE t.parent_id = ?", (ref,)).fetchone()
    return {
        "known": bool(row and row["n"]),
        "runs_with_usage": row["n"] if row else 0,
        "tokens_in": row["tin"] if row else 0,
        "tokens_out": row["tout"] if row else 0,
        "cost": row["cost"] if row else 0.0,
    }


def runs_summary(k, subject: str) -> dict:
    """The run history with failures BY CLASS -- the third item R5 names.

    Grouped by class rather than by count alone, because 711 failures that are all one mechanism is
    one repair and 711 failures spread over seven is seven.
    """
    kind, ref = _subject_parts(subject)
    conn = k.wconn
    if kind == "template":
        where, arg = "w.requested_by = ?", (f"recurring:{ref}",)
    else:
        where, arg = "t.parent_id = ?", (ref,)
    by_status = {r["status"]: r["n"] for r in conn.execute(
        f"SELECT r.status AS status, count(*) AS n FROM runs r JOIN tasks t ON t.id = r.task_id "
        f"JOIN tasks w ON w.id = t.parent_id WHERE {where} GROUP BY r.status", arg)}
    by_class = {r["failure_class"] or "(none)": r["n"] for r in conn.execute(
        f"SELECT coalesce(r.failure_class,'(none)') AS failure_class, count(*) AS n "
        f"FROM runs r JOIN tasks t ON t.id = r.task_id JOIN tasks w ON w.id = t.parent_id "
        f"WHERE {where} AND r.status IN ('failed','timeout') GROUP BY 1 ORDER BY n DESC", arg)}
    return {
        "total": sum(by_status.values()),
        "by_status": by_status,
        "failures_by_class": by_class,
        "last_run_at": (conn.execute(
            f"SELECT max(r.started_at) FROM runs r JOIN tasks t ON t.id = r.task_id "
            f"JOIN tasks w ON w.id = t.parent_id WHERE {where}", arg).fetchone()[0]),
    }


def regression_probe(k, command: str, *, times: int = 2, timeout_s: float = DEFAULT_PROBE_TIMEOUT_S,
                     workdir: str | None = None) -> dict:
    """Run `command` `times` times against one fixed input and compare the outputs.

    WHY TWICE AND NOT ONCE. A single run proves the automation still starts. The regression the name
    promises is a change in BEHAVIOUR, and that is only visible by running the same thing twice: two
    runs that differ mean the automation is not deterministic, which may be fine (a report carrying a
    timestamp) and may be a fault (a job that writes a different file each night). The probe's job is
    to say which, so the Chair can judge -- not to decide.

    A non-zero exit is REPORTED, not swallowed: a probe that cannot tell "failed" from "differed" is
    not a probe.
    """
    if times < 2:
        raise ValueError("a regression probe needs at least two runs to compare")
    outputs: list[str] = []
    codes: list[int] = []
    timed_out = False
    for _ in range(times):
        try:
            p = subprocess.run(command, shell=True, capture_output=True, text=True,
                               timeout=timeout_s, cwd=workdir)
            outputs.append(p.stdout)
            codes.append(p.returncode)
        except subprocess.TimeoutExpired:
            outputs.append("")
            codes.append(-1)
            timed_out = True
    return {
        "ran": True,
        "command": command,
        "runs": times,
        "outputs": [o[:2000] for o in outputs],
        "exit_codes": codes,
        "identical": len(set(outputs)) == 1,
        "digests": [hashlib.sha256(o.encode("utf-8", "replace")).hexdigest()[:16] for o in outputs],
        "timed_out": timed_out,
    }



# SECTION F8-SURFACE

# FILE: holon/cli.py (lines 2360,2389)

@command("lifecycle gates", "any",
         "every automation the breaker is holding back, with the mode and the reason "
         "-- a refusal nothing explains is the failure this surface exists to prevent",
         mutates=False)
def cmd_lifecycle_gates(args, k):
    from holon.execution.breaker import Breaker
    b = getattr(k.work, "breaker", None) or Breaker(k.wconn)
    rows = b.gated_subjects()
    _out(args, rows, "\n".join(
        f"{r['mode']:<12} {r['subject_key']:<28} {r['stage']:<10} "
        f"streak={r['streak']:<3} since {str(r['gated_at'])[:19]}"
        + (f"\n{'':<12} reason: {r['note']}" if r.get("note") else "")
        + (f"\n{'':<12} re-arms when: {r['check_id']} passes" if r.get("check_id") else
           f"\n{'':<12} re-arms when: the Chair releases it (`holon lifecycle release`)")
        for r in rows) or "nothing is gated")


@command("lifecycle release", "chair",
         "release a gated automation to ONE probe run: it runs once, and a failure re-locks it",
         arg("ref"), arg("--stage", default="execute", help="the stage the gate is on"))
def cmd_lifecycle_release(args, k):
    from holon.execution.breaker import Breaker
    b = getattr(k.work, "breaker", None) or Breaker(k.wconn)
    ok = b.release(args.ref, args.stage, by=vocab.CHAIR)
    if not ok:
        raise SystemExit(f"{args.ref} is not gated at {args.stage}; nothing to release")
    _out(args, {"ref": args.ref, "stage": args.stage, "state": "probing"},
         f"{args.ref} released to one probe run at {args.stage}")



# SECTION F9-MEASURED

# FILE: research/audits/context-pack-2026-11-21-automation-implementation/census.json (lines 1,124)

{
 "automation_gates": [],
 "automation_gates_count": 0,
 "automation_lifecycle": [
  {
   "changed_by": "kernel",
   "dossier": null,
   "kind": "operation",
   "note": "migration 0038: never reviewed, so it runs and is not trusted",
   "ref": "sch_01M4V0VTYFQY6JKR7136JJPZ1N",
   "since": "2026-11-21 01:23:07",
   "state": "testing"
  },
  {
   "changed_by": "kernel",
   "dossier": null,
   "kind": "operation",
   "note": "migration 0038: never reviewed, so it runs and is not trusted",
   "ref": "sch_01M4VJ7VGWK1DG5FNPVK2SQMES",
   "since": "2026-11-21 01:23:07",
   "state": "testing"
  },
  {
   "changed_by": "kernel",
   "dossier": null,
   "kind": "operation",
   "note": "migration 0038: never reviewed, so it runs and is not trusted",
   "ref": "sch_01M5FNAEN10MY83920PZXG7RXF",
   "since": "2026-11-21 01:23:07",
   "state": "testing"
  },
  {
   "changed_by": "kernel",
   "dossier": null,
   "kind": "operation",
   "note": "migration 0038: never reviewed, so it runs and is not trusted",
   "ref": "sch_01M6NG93Z3T7GCTKDAVNZ0EWRE",
   "since": "2026-11-21 01:23:07",
   "state": "testing"
  },
  {
   "changed_by": "kernel",
   "dossier": null,
   "kind": "operation",
   "note": "migration 0038: never reviewed, so it runs and is not trusted",
   "ref": "sch_01M6NG943V1H72FTSWFKA1ATYK",
   "since": "2026-11-21 01:23:07",
   "state": "testing"
  }
 ],
 "automation_lifecycle_count": 125,
 "db": "/home/ishanp/holon/execution/runtime/work.db",
 "dirty_paths": 72,
 "dispatch_outcomes": [
  {
   "n": 17334,
   "outcome": "refused"
  },
  {
   "n": 392,
   "outcome": "dispatched"
  },
  {
   "n": 6,
   "outcome": "crashed"
  }
 ],
 "failure_streak_nonzero": 0,
 "failures_by_class": [
  {
   "failure_class": "(null)",
   "n": 362
  },
  {
   "failure_class": "unknown",
   "n": 253
  },
  {
   "failure_class": "no_output",
   "n": 74
  },
  {
   "failure_class": "permission",
   "n": 69
  }
 ],
 "repo_head": "a787772",
 "runs_by_status": [
  {
   "n": 711,
   "status": "failed"
  },
  {
   "n": 319,
   "status": "succeeded"
  },
  {
   "n": 47,
   "status": "timeout"
  }
 ],
 "schedules": {
  "enabled": 50,
  "total": 88
 },
 "taken_at": "2026-11-21T02:01:34Z",
 "worst_template": [
  {
   "failed_works": 151,
   "tmpl": "recurring:tsk_01M7BV8CYTVX08XF2CRWKMDG6G",
   "works": 286
  },
  {
   "failed_works": 36,
   "tmpl": "recurring:tsk_01M5QXZ3GC4VNEX6B9SW8HPSA1",
   "works": 72
  },
  {
   "failed_works": 6,
   "tmpl": "recurring:tsk_01M5FN9M22SJQZ0JRXCNWY90ZR",
   "works": 47
  }
 ]
}
